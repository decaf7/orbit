// The setup window: Orbit installs itself without Terminal. make_setup.py builds "Install Orbit.app" from this file and puts Orbit's code
// inside it. The work itself is done by setup.sh, the same script that people run from Terminal; this only asks, starts it and shows it.
import AppKit
import Combine
import SwiftUI

let folder = URL(fileURLWithPath: ProcessInfo.processInfo.environment["ORBIT_FOLDER"] ?? NSHomeDirectory() + "/.orbit-app")
let mark = ".orbit-folder"          // only a folder with this file in it is ever cleared for a new version
let payload = Bundle.main.resourceURL!.appendingPathComponent("orbit.zip")
let data = ProcessInfo.processInfo.environment["ORBIT_HOME"] ?? NSHomeDirectory() + "/.orbit"

struct Need: Equatable { var chip = "", macos = 0, claude = false, account = false, obsidian = false, free = 0, here = 0        // here: GB that an earlier try already fetched
    var fits: Bool { chip == "arm64" && macos >= 26 }        // the only thing setup can't bring itself
}
struct Step: Identifiable, Equatable { let id = UUID(); var name: String; var note = ""; var done = false; var skipped = false; let began = Date(); var secs = 0 }
enum Page { case hello, needs, choose, work, account, ready, trouble }

@MainActor final class Setup: ObservableObject {
    @Published var page = Page.hello
    @Published var need = Need()
    @Published var steps: [Step] = []
    @Published var trouble = ""
    @Published var arabic = false
    @Published var pictures = false
    @Published var brain = false
    @Published var notes = false
    @Published var team = true
    @Published var signing = false
    @Published var copied = false
    var app = "", elsewhere = false, job: Process?, looking = false, finishing = false

    var space: Int { max(1, (arabic ? 15 : 12) - need.here) + (pictures ? 30 : 0) }
    var download: Int { (arabic ? 10 : 8) + (pictures ? 16 : 0) }

    func shell(_ args: [String], in place: URL) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/zsh")
        p.arguments = ["-f", place.appendingPathComponent("setup.sh").path] + args
        var env = ProcessInfo.processInfo.environment
        env["ORBIT_WINDOW"] = "1"
        env["PATH"] = "\(NSHomeDirectory())/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        p.environment = env
        p.standardInput = FileHandle.nullDevice
        return p
    }

    func look() {
        guard !looking else { return }
        looking = true
        let p = shell(["--look"], in: folder), out = Pipe()
        p.standardOutput = out; p.standardError = FileHandle.nullDevice
        DispatchQueue.global().async {
            do { try p.run() } catch { DispatchQueue.main.async { self.looking = false; self.stop("Setup could not start: \(error.localizedDescription)") }; return }
            let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
            var n = Need()
            for pair in text.split(whereSeparator: \.isWhitespace) {
                let kv = pair.split(separator: "=").map(String.init)
                guard kv.count == 2 else { continue }
                switch kv[0] {
                case "chip": n.chip = kv[1]
                case "macos": n.macos = Int(kv[1]) ?? 0
                case "claude": n.claude = kv[1] == "1"
                case "account": n.account = kv[1] == "1"
                case "obsidian": n.obsidian = kv[1] == "1"
                case "free": n.free = Int(kv[1]) ?? 0
                case "here": n.here = Int(kv[1]) ?? 0
                default: break
                }
            }
            DispatchQueue.main.async {
                self.looking = false
                if !n.chip.isEmpty { self.need = n }
                if self.finishing { self.finishing = false; self.page = n.account ? .ready : .account }       // whatever the answer, it goes on
                else if self.page == .account, n.account { self.page = .ready }
                else if self.page == .needs, n.chip.isEmpty { self.stop("I could not look at this Mac. Try again, or download Install Orbit again.") }
            }
        }
    }

    /// Orbit's code goes into its own folder. What an earlier setup made there (.venv) stays.
    func unpack() throws {
        let fm = FileManager.default
        let open = Process()                // an open Orbit would lose the files it has not read yet, and go on with the old ones
        open.executableURL = URL(fileURLWithPath: "/usr/bin/pgrep"); open.arguments = ["-qf", folder.path + "/(overlay|mouth_server)\\.py"]
        try open.run(); open.waitUntilExit()
        guard open.terminationStatus != 0 else {
            throw NSError(domain: "Orbit", code: 3, userInfo: [NSLocalizedDescriptionKey: "Orbit is open. Quit it from its menu, then try again."])
        }
        if fm.fileExists(atPath: folder.path) {
            let old = try fm.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            guard old.isEmpty || fm.fileExists(atPath: folder.appendingPathComponent(mark).path) else {
                throw NSError(domain: "Orbit", code: 1, userInfo: [NSLocalizedDescriptionKey: "There is already something else in \(folder.path). Move it away, then try again."])
            }
            for f in old where ![".venv", mark].contains(f.lastPathComponent) { try fm.removeItem(at: f) }
        } else { try fm.createDirectory(at: folder, withIntermediateDirectories: true) }
        fm.createFile(atPath: folder.appendingPathComponent(mark).path, contents: Data())
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
        p.arguments = ["--noqtn", "-x", "-k", payload.path, folder.path]       // without the mark of a download, or macOS stops the helpers
        try p.run(); p.waitUntilExit()
        guard p.terminationStatus == 0 else {
            throw NSError(domain: "Orbit", code: 2, userInfo: [NSLocalizedDescriptionKey: "Orbit could not be unpacked. Download Install Orbit again."])
        }
    }

    func begin() {
        do { try unpack() } catch { trouble = error.localizedDescription; page = .trouble; return }
        page = .needs
        look()
    }

    func install() {
        steps = []; trouble = ""; app = ""; page = .work
        var args = [arabic ? "--arabic" : "--english"]
        if pictures { args.append("--pictures") }
        if brain { args.append("--obsidian") }
        if notes { args.append("--voice-notes") }
        if team { args.append("--claude") }
        let p = shell(args, in: folder), out = Pipe()
        p.standardOutput = out; p.standardError = out
        job = p
        DispatchQueue.global().async {
            do { try p.run() } catch { DispatchQueue.main.async { self.stop("Setup could not start: \(error.localizedDescription)") }; return }
            var rest = Data()
            while case let more = out.fileHandleForReading.availableData, !more.isEmpty {
                rest.append(more)
                while let end = rest.firstIndex(of: 10) {
                    let line = String(decoding: rest[rest.startIndex..<end], as: UTF8.self)
                    rest = Data(rest[rest.index(after: end)...])
                    DispatchQueue.main.async { self.heard(line) }
                }
            }
            p.waitUntilExit()
            DispatchQueue.main.async { self.ended(p.terminationStatus) }
        }
    }

    func heard(_ raw: String) {
        let line = raw.trimmingCharacters(in: .whitespaces)
        if line.hasPrefix("@start ") { finish(); steps.append(Step(name: String(line.dropFirst(7)))) }
        else if line.hasPrefix("@fail ") { trouble = String(line.dropFirst(6)) }
        else if line.hasPrefix("@app ") { finish(); app = String(line.dropFirst(5)); elsewhere = !app.hasPrefix("/Applications/") }
        else if !steps.isEmpty, !line.isEmpty, !line.hasPrefix("✓") {
            if line.hasPrefix("!") { steps[steps.count - 1].skipped = true }
            steps[steps.count - 1].note = line.hasPrefix("!") ? String(line.dropFirst(2)) : line
        }
    }
    func finish() { if let i = steps.indices.last, !steps[i].done { steps[i].done = true; steps[i].secs = Int(-steps[i].began.timeIntervalSinceNow) } }
    func stop(_ why: String) { trouble = why; copied = false; page = .trouble }
    /// What went wrong, for whoever helps: the steps, the reason and the end of the log, without the name of the home folder.
    func copyReport() {
        let log = ((try? String(contentsOf: folder.appendingPathComponent("setup.log"), encoding: .utf8)) ?? "").split(separator: "\n").suffix(60).joined(separator: "\n")
        let done = steps.map { "\($0.done ? "done" : "STOPPED") \($0.name) \($0.secs) s" }.joined(separator: "\n")
        let text = "Orbit setup \(Bundle.main.infoDictionary?["OrbitCode"] as? String ?? "?"), macOS \(ProcessInfo.processInfo.operatingSystemVersionString), \(ProcessInfo.processInfo.physicalMemory >> 30) GB memory, \(need.free) GB free\n\(trouble)\n\n\(done)\n\n\(log)"
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text.replacingOccurrences(of: NSHomeDirectory(), with: "~"), forType: .string)
        copied = true
    }
    func ended(_ code: Int32) {
        job = nil
        if code == 0, !app.isEmpty {
            FileManager.default.createFile(atPath: data + "/memory-explained", contents: Data())       // it was told here, while the voices came
            FileManager.default.createFile(atPath: data + "/obsidian-asked", contents: Data())
            finishing = true            // is an account signed in? Asked now, because Claude Code may only just have come
            looking = false
            look()
        } else { stop(trouble.isEmpty ? "Setup stopped before it was finished. Try again; it goes on from there." : trouble) }
    }
    /// Claude Code's own sign-in, in Terminal. The window looks again and again until it worked.
    func signIn() {
        let p = shell(["--sign-in"], in: folder)
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
        do { try p.run(); signing = true } catch { stop("The sign-in could not be opened: \(error.localizedDescription)") }
    }
    /// No account is fine. Orbit isn't to ask the same question again when it opens; it offers the sign-in once it needs it.
    func goWithout() {
        FileManager.default.createFile(atPath: data + "/account-chosen", contents: Data())
        page = .ready
    }
    func openOrbit() {
        NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: app), configuration: .init()) { _, _ in DispatchQueue.main.async { NSApp.terminate(nil) } }
    }
}

// ---- how it looks ----------------------------------------------------------------------------------------
let violet = Color(red: 0.52, green: 0.33, blue: 0.94), rose = Color(red: 0.80, green: 0.27, blue: 0.56)

/// The real orb, drawn by Orbit's own code while the app is built (make_setup.py). It turns, over and over.
final class Turning: NSView {
    var frames: [CGImage] = [], n = 0, timer: Timer?
    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.contentsGravity = .resizeAspect
        if let url = Bundle.main.url(forResource: "orb", withExtension: "webp"), let s = CGImageSourceCreateWithURL(url as CFURL, nil) {
            frames = (0..<CGImageSourceGetCount(s)).compactMap { CGImageSourceCreateImageAtIndex(s, $0, [kCGImageSourceShouldCacheImmediately: true] as CFDictionary) }
        }
        let still = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        layer?.contents = frames.isEmpty ? nil : frames[0]
        if !still, frames.count > 1 { timer = Timer.scheduledTimer(withTimeInterval: 1 / 30, repeats: true) { [weak self] _ in self?.next() } }
    }
    required init?(coder: NSCoder) { nil }
    func next() {
        n = (n + 1) % frames.count
        layer?.contents = frames[n]
    }
}
struct Orb: NSViewRepresentable {
    func makeNSView(context: Context) -> Turning { Turning(frame: .zero) }
    func updateNSView(_ v: Turning, context: Context) {}
}

struct Main: ButtonStyle {
    @Environment(\.isEnabled) var on
    func makeBody(configuration c: Configuration) -> some View {
        c.label.font(.system(size: 16, weight: .semibold)).foregroundStyle(.white).frame(maxWidth: .infinity).frame(height: 50)
            .background(LinearGradient(colors: [violet, rose], startPoint: .leading, endPoint: .trailing), in: .rect(cornerRadius: 16))
            .opacity(on ? (c.isPressed ? 0.8 : 1) : 0.4).contentShape(.rect(cornerRadius: 16))
    }
}

struct Row<Right: View>: View {
    let title: String, note: String
    @ViewBuilder let right: Right
    var body: some View {
        HStack(spacing: 14) {
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.system(size: 14, weight: .medium)).foregroundStyle(.white)
                Text(note).font(.system(size: 12)).foregroundStyle(.white.opacity(0.65)).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 8)
            right
        }.padding(.horizontal, 16).padding(.vertical, 11)
    }
}

struct Sheet<Inside: View>: View {
    @ViewBuilder let inside: Inside
    var body: some View { VStack(spacing: 0) { inside }.background(.white.opacity(0.07), in: .rect(cornerRadius: 16)) }
}
struct Rule: View { var body: some View { Rectangle().fill(.white.opacity(0.08)).frame(height: 1).padding(.leading, 16) } }

struct Window: View {
    @StateObject var s = Setup()
    let again = Timer.publish(every: 2.5, on: .main, in: .common).autoconnect()

    var body: some View {
        VStack(spacing: 0) {
            Orb().frame(width: big ? 250 : 130, height: big ? 250 : 130).padding(.top, big ? 40 : 18).accessibilityHidden(true)
            Text(title).font(.system(size: 26, weight: .semibold)).foregroundStyle(.white).padding(.top, 10).accessibilityAddTraits(.isHeader)
            Text(text).font(.system(size: 14)).foregroundStyle(.white.opacity(0.7)).multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true).padding(.top, 6).padding(.horizontal, 20)
            Spacer(minLength: 16)
            middle
            Spacer(minLength: 16)
            bottom
        }
        .padding(.horizontal, 40).padding(.bottom, 30).frame(width: 540, height: 680)
        .overlay(alignment: .bottomTrailing) { Text(Bundle.main.infoDictionary?["OrbitCode"] as? String ?? "").font(.system(size: 10)).foregroundStyle(.white.opacity(0.35)).padding(8) }
        .background(LinearGradient(colors: [Color(red: 0.075, green: 0.065, blue: 0.13), Color(red: 0.03, green: 0.03, blue: 0.055)], startPoint: .top, endPoint: .bottom))
        .preferredColorScheme(.dark).tint(violet)
        .onReceive(again) { _ in if s.page == .account { s.look() } }
        .onAppear { Setup.now = s }
    }

    var big: Bool { s.page == .hello || s.page == .ready || s.page == .account }
    var title: String {
        switch s.page {
        case .hello: "Hi, I'm Orbit"
        case .needs: s.need.fits ? "Your Mac is ready" : "First, a quick look"
        case .choose: "What would you like?"
        case .work: "Setting up"
        case .account: "Sign in to Claude"
        case .ready: "I'm ready"
        case .trouble: "That didn't work"
        }
    }
    var text: String {
        switch s.page {
        case .hello: "You talk, and I do it on your Mac. Let me set myself up."
        case .needs: "What is missing, I bring myself."
        case .choose: "You can add or change these later."
        case .work: "You can leave this open and do something else. Your Mac stays awake."
        case .account: s.signing ? "Finish in Terminal and in your browser. I'll notice when you're done." : "With a paid Claude plan I can think: answer, plan and do bigger things. Without one I still open apps, play music and do other simple things."
        case .ready: s.elsewhere ? "Another Orbit is in your Applications folder. I left it as it is. Quit it before you open this one." : "macOS will ask what I may use. Then just talk to me."
        case .trouble: s.trouble
        }
    }

    @ViewBuilder var middle: some View {
        switch s.page {
        case .hello, .trouble, .account: EmptyView()
        case .ready: remember
        case .needs:
            Sheet {
                Row(title: "Mac with an M chip and macOS 26", note: s.need.chip.isEmpty ? "Looking…" : s.need.fits ? "macOS \(s.need.macos)" : s.need.chip != "arm64" ? "This Mac has an Intel chip. I need an M chip." : "This Mac has macOS \(s.need.macos). Update it in System Settings, then come back.") { sign(s.need.fits) }
                Rule()
                Row(title: "Everything I run on", note: "Python, my ears and my voice. I'll install it all, in a folder of my own.") { coming }
                Rule()
                Row(title: "Claude Code", note: s.need.claude ? "Installed. It is how I think." : "It is how I think. I'll install it.") { if s.need.claude { sign(true) } else { coming } }
                Rule()
                Row(title: "Your Claude account", note: s.need.account ? "Signed in" : "Not signed in. You can do that at the end, or go on without it.") { sign(s.need.account) }
            }
        case .choose:
            Sheet {
                choice("Arabic voice", "A natural Saudi voice. 2 GB more. Without it I use the Mac's own.", $s.arabic); Rule()
                choice("Keep my memory and brain in Obsidian", s.need.obsidian ? "As notes you can read and change, in your own vault." : "As notes you can read and change. I'll install Obsidian, free, and make a vault.", $s.brain); Rule()
                choice("Work with Claude Code", "It can ask me to open, click and test things on your screen.", $s.team); Rule()
                choice("Voice messages", "Recorded in my voice in WhatsApp. I'll install BlackHole, a free audio driver; your Mac asks for its password.", $s.notes); Rule()
                choice("Make pictures", "From a description. 16 GB more to download, 9 GB stay.", $s.pictures)
            }
        case .work:
            VStack(spacing: 14) {
                ScrollViewReader { r in
                    ScrollView { VStack(alignment: .leading, spacing: 9) { ForEach(s.steps) { line($0).id($0.id) } }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 4) }
                        .frame(height: 178).onChange(of: s.steps.count) { if let l = s.steps.last { r.scrollTo(l.id) } }
                }
                remember
            }
        }
    }

    func choice(_ t: String, _ n: String, _ on: Binding<Bool>) -> some View { Row(title: t, note: n) { Toggle(t, isOn: on).labelsHidden().toggleStyle(.switch) } }
    @ViewBuilder func sign(_ ok: Bool) -> some View {
        Image(systemName: ok ? "checkmark.circle.fill" : "circle.dotted").font(.system(size: 18)).foregroundStyle(ok ? Color.green : .white.opacity(0.4)).accessibilityLabel(ok ? "ready" : "not yet")
    }
    var coming: some View { Text("Installs next").font(.system(size: 12)).foregroundStyle(.white.opacity(0.65)).fixedSize() }
    func line(_ st: Step) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            if st.done { Image(systemName: st.skipped ? "exclamationmark.circle" : "checkmark").foregroundStyle(st.skipped ? .orange : .green).frame(width: 18) } else { ProgressView().controlSize(.small).frame(width: 18) }
            VStack(alignment: .leading, spacing: 2) {
                Text(st.name).foregroundStyle(.white)
                if !st.note.isEmpty, !st.done || st.skipped || st.name == "Voice messages" { Text(st.note).font(.system(size: 12)).foregroundStyle(.white.opacity(0.65)).lineLimit(3) }
            }
            Spacer()
            if st.done { Text("\(st.secs) s").font(.system(size: 12)).monospacedDigit().foregroundStyle(.white.opacity(0.5)) }
        }.font(.system(size: 14))
    }
    var remember: some View {
        Sheet {
            VStack(alignment: .leading, spacing: 6) {
                Label("How I remember", systemImage: "brain").font(.system(size: 14, weight: .semibold)).foregroundStyle(.white)
                Text("I keep what you ask me to, like “Remember that I park on level 3”, and the names of the people in your life. “Forget that” removes it.")
                Text("It is a file on this Mac, made for you now, or a note in Obsidian if you chose that. Claude reads it when I think.")
            }.font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.75)).fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading).padding(16)
        }
    }

    @ViewBuilder var bottom: some View {
        switch s.page {
        case .hello: Button("Set up Orbit") { s.begin() }.buttonStyle(Main()).keyboardShortcut(.defaultAction)
        case .needs: Button("Next: choose and install") { s.page = .choose }.buttonStyle(Main()).keyboardShortcut(.defaultAction).disabled(!s.need.fits)
        case .choose:
            VStack(spacing: 10) {
                Text(s.need.free < s.space ? "This needs \(s.space) GB of free space; you have \(s.need.free) GB." : "About \(s.download) GB to download. \(s.need.free) GB are free.")
                    .font(.system(size: 12)).foregroundStyle(s.need.free < s.space ? .orange : .white.opacity(0.6))
                Button("Install") { s.install() }.buttonStyle(Main()).keyboardShortcut(.defaultAction).disabled(s.need.free < s.space)
            }
        case .work: EmptyView()
        case .account:
            VStack(spacing: 12) {
                Button(s.signing ? "Open the sign-in again" : "Sign in") { s.signIn() }.buttonStyle(Main()).keyboardShortcut(.defaultAction)
                Button("Go on without Claude") { s.goWithout() }.buttonStyle(.plain).foregroundStyle(.white.opacity(0.75))
            }
        case .ready: Button("Open Orbit") { s.openOrbit() }.buttonStyle(Main()).keyboardShortcut(.defaultAction)
        case .trouble:
            VStack(spacing: 12) {
                Button("Try again") { s.begin() }.buttonStyle(Main()).keyboardShortcut(.defaultAction)
                HStack(spacing: 28) {
                    Button(s.copied ? "Copied. Paste it in a message." : "Copy the report") { s.copyReport() }
                    Button("Show the details") { NSWorkspace.shared.open(folder.appendingPathComponent("setup.log")) }
                }.buttonStyle(.plain).foregroundStyle(.white.opacity(0.75))
            }
        }
    }
}
extension Setup { static weak var now: Setup? }

final class Keeper: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    @MainActor func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        guard let job = Setup.now?.job, job.isRunning else { return .terminateNow }
        let ask = NSAlert()
        ask.messageText = "Stop setting up Orbit?"
        ask.informativeText = "What is finished is kept. Open this again to go on."
        ask.addButton(withTitle: "Keep going"); ask.addButton(withTitle: "Stop")
        if ask.runModal() == .alertFirstButtonReturn { return .terminateCancel }
        job.terminate()
        return .terminateNow
    }
}

@main struct InstallOrbit: App {
    @NSApplicationDelegateAdaptor(Keeper.self) var keeper
    var body: some Scene {
        SwiftUI.Window("Install Orbit", id: "setup") { Window() }
            .windowStyle(.hiddenTitleBar).windowResizability(.contentSize)
            .commands { CommandGroup(replacing: .newItem) {} }
    }
}
