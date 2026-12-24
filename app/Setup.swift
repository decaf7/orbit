// The setup window: Orbit installs itself without Terminal. make_setup.py builds "Install Orbit.app" from this file and puts Orbit's code
// inside it. The work itself is done by setup.sh, the same script that people run from Terminal; this only asks, starts it and shows it.
import AppKit
import Combine
import SwiftUI

let folder = URL(fileURLWithPath: ProcessInfo.processInfo.environment["ORBIT_FOLDER"] ?? NSHomeDirectory() + "/.orbit-app")
let mark = ".orbit-folder"          // only a folder with this file in it is ever cleared for a new version
let payload = Bundle.main.resourceURL!.appendingPathComponent("orbit.zip")
let data = ProcessInfo.processInfo.environment["ORBIT_HOME"] ?? NSHomeDirectory() + "/.orbit"

struct Need: Equatable { var chip = "", macos = 0, tools = false, python = false, claude = false, brew = false, obsidian = false, free = 0
    var fits: Bool { chip == "arm64" && macos >= 26 }
    var ready: Bool { fits && tools && (python || brew) }
}
struct Step: Identifiable, Equatable { let id = UUID(); var name: String; var note = ""; var done = false; var skipped = false; let began = Date(); var secs = 0 }
enum Page { case hello, needs, choose, work, ready, trouble }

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
    var app = "", elsewhere = false, job: Process?, looking = false

    var space: Int { (arabic ? 15 : 12) + (pictures ? 30 : 0) }
    var download: Int { (arabic ? 9 : 7) + (pictures ? 16 : 0) }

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
            try? p.run()
            let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
            var n = Need()
            for pair in text.split(whereSeparator: \.isWhitespace) {
                let kv = pair.split(separator: "=").map(String.init)
                guard kv.count == 2 else { continue }
                switch kv[0] {
                case "chip": n.chip = kv[1]
                case "macos": n.macos = Int(kv[1]) ?? 0
                case "tools": n.tools = kv[1] == "1"
                case "python": n.python = kv[1] == "1"
                case "claude": n.claude = kv[1] == "1"
                case "brew": n.brew = kv[1] == "1"
                case "obsidian": n.obsidian = kv[1] == "1"
                case "free": n.free = Int(kv[1]) ?? 0
                default: break
                }
            }
            DispatchQueue.main.async { self.looking = false; self.need = n }
        }
    }

    /// Orbit's code goes into its own folder. What an earlier setup made there (.venv) stays.
    func unpack() throws {
        let fm = FileManager.default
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
        p.arguments = ["-x", "-k", payload.path, folder.path]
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
    func stop(_ why: String) { trouble = why; page = .trouble }
    func ended(_ code: Int32) {
        job = nil
        if code == 0, !app.isEmpty {
            FileManager.default.createFile(atPath: data + "/memory-explained", contents: Data())       // it was told here, while the voices came
            FileManager.default.createFile(atPath: data + "/obsidian-asked", contents: Data())
            page = .ready
        } else { stop(trouble.isEmpty ? "Setup stopped before it was finished. Try again; it goes on from there." : trouble) }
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
        .background(LinearGradient(colors: [Color(red: 0.075, green: 0.065, blue: 0.13), Color(red: 0.03, green: 0.03, blue: 0.055)], startPoint: .top, endPoint: .bottom))
        .preferredColorScheme(.dark).tint(violet)
        .onReceive(again) { _ in if s.page == .needs { s.look() } }
        .onAppear { Setup.now = s }
    }

    var big: Bool { s.page == .hello || s.page == .ready }
    var title: String {
        switch s.page {
        case .hello: "Hi, I'm Orbit"
        case .needs: s.need.ready ? "Your Mac is ready" : "First, a quick look"
        case .choose: "What would you like?"
        case .work: "Setting up"
        case .ready: "I'm ready"
        case .trouble: "That didn't work"
        }
    }
    var text: String {
        switch s.page {
        case .hello: "You talk, and I do it on your Mac. Let me set myself up."
        case .needs: "What I need before I can start."
        case .choose: "You can add or change these later."
        case .work: "You can leave this open and do something else. Your Mac stays awake."
        case .ready: s.elsewhere ? "Another Orbit is in your Applications folder. I left it as it is. Quit it before you open this one." : "macOS will ask what I may use. Then just talk to me."
        case .trouble: s.trouble
        }
    }

    @ViewBuilder var middle: some View {
        switch s.page {
        case .hello, .trouble: EmptyView()
        case .ready: remember
        case .needs:
            Sheet {
                Row(title: "Mac with an M chip and macOS 26", note: s.need.chip.isEmpty ? "Looking…" : s.need.fits ? "macOS \(s.need.macos)" : "This Mac can't run Orbit yet.") { sign(s.need.fits) }
                Rule()
                Row(title: "Apple's Command Line Tools", note: s.need.tools ? "Installed" : "Free, from Apple. Its own window opens.") {
                    if s.need.tools || !s.need.fits { sign(s.need.tools) } else {
                        Button("Get them") { let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select"); p.arguments = ["--install"]; try? p.run() }
                    }
                }
                Rule()
                Row(title: "Python", note: s.need.python ? "Installed" : s.need.brew ? "I'll install it for you." : !s.need.tools ? "Next, after Apple's tools." : "Free, from python.org. Install it, and I'll notice.") {
                    if s.need.python || s.need.brew || !s.need.tools { sign(s.need.python || (s.need.tools && s.need.brew)) } else {
                        Button("Get it") { NSWorkspace.shared.open(URL(string: "https://www.python.org/downloads/macos/")!) }
                    }
                }
                Rule()
                Row(title: "Claude Code", note: s.need.claude ? "Installed. It is how I think." : "It is how I think. I'll install it; you need a paid Claude plan.") { sign(s.need.claude || s.need.fits) }
            }
        case .choose:
            Sheet {
                choice("Arabic voice", "A natural Saudi voice. 2 GB more. Without it I use the Mac's own.", $s.arabic); Rule()
                choice("Keep my memory and brain in Obsidian", s.need.obsidian ? "As notes you can read and change, in your own vault." : "As notes you can read and change. I'll install Obsidian, free, and make a vault.", $s.brain); Rule()
                choice("Work with Claude Code", "It can ask me to open, click and test things on your screen.", $s.team); Rule()
                choice("Voice messages", "Recorded in my voice in WhatsApp. Adds BlackHole, a free audio driver.", $s.notes); Rule()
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
        case .needs: Button("Continue") { s.page = .choose }.buttonStyle(Main()).keyboardShortcut(.defaultAction).disabled(!s.need.ready)
        case .choose:
            VStack(spacing: 10) {
                Text(s.need.free < s.space ? "This needs \(s.space) GB of free space; you have \(s.need.free) GB." : "About \(s.download) GB to download. \(s.need.free) GB are free.")
                    .font(.system(size: 12)).foregroundStyle(s.need.free < s.space ? .orange : .white.opacity(0.6))
                Button("Install") { s.install() }.buttonStyle(Main()).keyboardShortcut(.defaultAction).disabled(s.need.free < s.space)
            }
        case .work: EmptyView()
        case .ready: Button("Open Orbit") { s.openOrbit() }.buttonStyle(Main()).keyboardShortcut(.defaultAction)
        case .trouble:
            VStack(spacing: 12) {
                Button("Try again") { s.begin() }.buttonStyle(Main()).keyboardShortcut(.defaultAction)
                Button("Show the details") { NSWorkspace.shared.open(folder.appendingPathComponent("setup.log")) }.buttonStyle(.plain).foregroundStyle(.white.opacity(0.75))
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
