// The setup window: Orbit installs itself without Terminal. make_setup.py builds "Install Orbit.app" from this file and puts Orbit's code
// inside it. The work is done by setup.sh, which also runs from Terminal; this only asks, starts it and shows it.
import AppKit
import Combine
import Network
import SwiftUI

// ---- what it knows ---------------------------------------------------------------------------------------
// No window and no program is started from here to the next line like this one: tests/test_setup.py builds this part alone and tries it.

/// "a=1 b=2", as setup.sh answers.
func pairs(_ text: String) -> [String: String] {
    Dictionary(text.split(whereSeparator: \.isWhitespace).compactMap { p in
        let kv = p.split(separator: "=", maxSplits: 1).map(String.init)
        return kv.count == 2 ? (kv[0], kv[1]) : nil
    }, uniquingKeysWith: { $1 })
}

struct Need: Equatable { var chip = "", macos = 0, claude = false, account = false, obsidian = false, free = 0, here = 0        // here: GB that an earlier try already fetched
    var fits: Bool { chip == "arm64" && macos >= 26 }        // the only thing setup can't bring itself
    static func read(_ text: String) -> Need {
        var n = Need()
        for (key, value) in pairs(text) {
            switch key {
            case "chip": n.chip = value
            case "macos": n.macos = Int(value) ?? 0
            case "claude": n.claude = value == "1"
            case "account": n.account = value == "1"
            case "obsidian": n.obsidian = value == "1"
            case "free": n.free = Int(value) ?? 0
            case "here": n.here = Int(value) ?? 0
            default: break
            }
        }
        return n
    }
}

/// What somebody chose. Written down when the work starts, so that the window still knows it after it was closed.
struct Choices: Equatable {
    var arabic = false, pictures = false, brain = false, notes = true, team = true
    var args: [String] {
        [arabic ? "--arabic" : "--english"] + (pictures ? ["--pictures"] : []) + (brain ? ["--obsidian"] : []) + (notes ? ["--voice-notes"] : []) + (team ? ["--claude"] : [])
    }
    /// GB that have to be free. What an earlier try fetched is already on the disk.
    func space(here: Int) -> Int { max(1, (arabic ? 15 : 12) - here) + (pictures ? 30 : 0) }
    var download: Int { (arabic ? 10 : 8) + (pictures ? 16 : 0) }
    func saved(finished: Bool) -> String { ([finished ? "finished" : "unfinished"] + args).joined(separator: "\n") + "\n" }
    static func read(_ text: String) -> (was: Choices, finished: Bool)? {
        let all = text.split(separator: "\n").map(String.init)
        guard let first = all.first, ["finished", "unfinished"].contains(first) else { return nil }
        return (Choices(arabic: all.contains("--arabic"), pictures: all.contains("--pictures"), brain: all.contains("--obsidian"),
                        notes: all.contains("--voice-notes"), team: all.contains("--claude")), first == "finished")
    }
}

/// The steps of setup.sh in their order, by the names it gives them, and what the window calls them.
let names = [("Python", "Python"), ("Claude Code", "Claude Code"), ("Voice messages", "Voice messages"), ("Python packages", "The parts I'm built from"), ("Sound and video tool (ffmpeg)", "Sound and video"),
             ("Microphone and speech helpers", "Microphone"), ("A first try of the new code", "A first try"), ("Voices and speech models", "My voice and my hearing"), ("Orbit app", "The Orbit app"), ("Picture maker", "Pictures"),
             ("Connection to Claude Code", "Working with Claude Code"), ("Memory and brain in Obsidian", "My memory in Obsidian")]

struct Step: Identifiable, Equatable {
    enum State { case next, now, done, skipped }
    let name: String
    var note = "", state = State.next, began = Date.distantPast, secs = 0
    var id: String { name }
    var title: String { names.first { $0.0 == name }?.1 ?? name }
}

/// What setup.sh has said so far.
struct Story: Equatable {
    var steps: [Step] = [], app = "", trouble = "", have = 0.0, all = 0.0, moved = Date.distantPast
    var now: Step? { steps.first { $0.state == .now } }
    var skipped: [Step] { steps.filter { $0.state == .skipped } }

    init() {}
    init(_ c: Choices, claude: Bool) {
        let out = [claude ? "Claude Code" : "", c.pictures ? "" : "Picture maker", c.team ? "" : "Connection to Claude Code", c.brain ? "" : "Memory and brain in Obsidian", c.notes ? "" : "Voice messages"]
        steps = names.filter { !out.contains($0.0) }.map { Step(name: $0.0) }
    }

    mutating func hear(_ raw: String, at time: Date = Date()) {
        let line = raw.trimmingCharacters(in: .whitespaces)
        if line.hasPrefix("@start ") {
            close(at: time)
            let name = String(line.dropFirst(7))
            if let i = steps.firstIndex(where: { $0.name == name && $0.state != .next }) { steps[i] = Step(name: name, state: .now, began: time) }        // once more
            else if let i = steps.firstIndex(where: { $0.name == name }) {
                let kept = steps[..<i].filter { $0.state != .next }           // what was there already is never started
                steps = kept + steps[i...]
                steps[kept.count].state = .now; steps[kept.count].began = time
            } else {
                let i = steps.firstIndex { $0.state == .next } ?? steps.count
                steps.insert(Step(name: name, state: .now, began: time), at: i)
            }
        }
        else if line.hasPrefix("@fail ") { trouble = String(line.dropFirst(6)) }
        else if line.hasPrefix("@app ") { close(at: time); steps.removeAll { $0.state == .next }; app = String(line.dropFirst(5)) }
        else if line.hasPrefix("@gb ") {
            let n = line.dropFirst(4).split(separator: " ").compactMap { Double($0) }
            guard n.count == 2, n[1] > 0 else { return }
            if n[0] > have || all == 0 { moved = time }
            (have, all) = (max(have, min(n[0], n[1])), n[1])
        }
        else if app.isEmpty, !line.isEmpty, !line.hasPrefix("✓"), !line.hasPrefix("@"), let i = steps.firstIndex(where: { $0.state == .now }) {
            if line.hasPrefix("! ") {
                if !steps[i].note.hasPrefix("! ") { steps[i].note = line }         // the first one says why; what follows only says it again
            } else if !steps[i].note.hasPrefix("! ") { steps[i].note = line.prefix(1).uppercased() + line.dropFirst() }
        }
    }
    mutating func close(at time: Date) {
        guard let i = steps.firstIndex(where: { $0.state == .now }) else { return }
        let left = steps[i].note.hasPrefix("! ")
        steps[i].state = left ? .skipped : .done
        steps[i].note = left ? String(steps[i].note.dropFirst(2)) : steps[i].name == "Voice messages" ? steps[i].note : ""
        steps[i].secs = max(0, Int(time.timeIntervalSince(steps[i].began)))
    }
    /// Minutes without anything new while something is being fetched. Big pieces reach the disk a minute apart, so it counts from three on.
    func quiet(at time: Date) -> Int {
        guard all > 0, have < all, let n = now, n.note.hasPrefix("Getting") else { return 0 }
        let m = Int(time.timeIntervalSince(max(moved, n.began)) / 60)
        return m >= 3 ? m : 0
    }
}

func clock(_ secs: Int) -> String {
    secs < 3600 ? String(format: "%d:%02d", secs / 60, secs % 60) : String(format: "%d:%02d:%02d", secs / 3600, secs / 60 % 60, secs % 60)
}
func gb(_ have: Double, _ all: Double) -> String { String(format: "%.1f of about %.1f GB", have, all) }

/// What went wrong: what happened, what to do, and which button does it. `said` is only for the report.
struct Trouble: Error, Equatable {
    enum Kind { case offline, line, space, open, busy, damaged, taken, silent, paused, other }
    var kind: Kind, said = "", step = ""

    /// The words are those of setup.sh, update.py, install.py, curl and pip.
    static func from(_ said: String, step: String) -> Trouble {
        let s = said.lowercased(), has = { (words: [String]) in words.contains { s.contains($0) } }
        let kind: Kind = has(["can't reach the internet"]) ? .offline
            : has(["gb are free", "no space left"]) ? .space
            : has(["orbit is open"]) ? .open
            : has(["already being set up"]) ? .busy
            : has(["timed out", "timeout", "too slow", "connection", "could not resolve", "line broke", "arrive whole", "not the file", "curl: (", "max retries", "incomplete", "ssl"]) ? .line : .other
        return Trouble(kind: kind, said: said, step: step)
    }
    var title: String {
        switch kind {
        case .offline: "There is no internet"
        case .line: "The connection broke"
        case .space: "Your Mac needs more room"
        case .open: "Orbit is open"
        case .busy: "Setup is already running"
        case .damaged: "This download is damaged"
        case .taken: "The folder is in use"
        case .silent: "I couldn't look at this Mac"
        case .paused: "Setup is paused"
        case .other: "That didn't work"
        }
    }
    var text: String {
        let kept = "What is finished stays on your Mac."
        switch kind {
        case .offline: return "This Mac can't reach the internet. Check the Wi-Fi, then try again. \(kept)"
        case .line: return "The download stopped on the way. Try again and it goes on from there. \(kept)"
        case .space:
            let n = said.matches(of: #/(\d+) GB/#).compactMap { Int($0.1) }
            return (n.count > 1 ? "I need \(n[0]) GB of free space, and \(n[n.count - 1]) GB are free." : "There is no free space left.") + " Delete what you don't need, then try again. \(kept)"
        case .open: return "I can't change my own parts while I'm running. Right-click the orb and choose Quit Orbit, then try again. Or let me do it: what Orbit is working on stops then."
        case .busy: return "Another setup is still at work on this Mac. Wait until it is finished, then try again."
        case .damaged: return "Something in it is missing. Download Install Orbit again and open the new one."
        case .taken: return "\(said) has files in it that aren't mine, so I left them alone. Move that folder somewhere else, then try again."
        case .silent: return "I didn't get an answer. Try again. If it happens twice, restart your Mac."
        case .paused: return "\(kept) Go on now, or close this window and open it again later."
        case .other:
            let what = names.first { $0.0 == step }?.1 ?? step
            return (what.isEmpty ? "Setup stopped before it was finished." : "Setup stopped at “\(what)”.") + " Try again and it goes on from there. If it stops at the same place again, copy the report and ask for help."
        }
    }
}

/// The sign-in happens in Terminal and in the browser. The window only sees whether it is still open there.
struct SignIn: Equatable {
    enum State { case none, opening, going, closed, failed }
    var state = State.none, since = Date.distantPast
    var watching: Bool { state != .none && state != .failed }
    mutating func open(at time: Date = Date()) { state = .opening; since = time }
    mutating func saw(running: Bool, at time: Date = Date()) {
        switch state {
        case .opening where running, .closed where running: state = .going
        case .going where !running: state = .closed
        case .opening where time.timeIntervalSince(since) > 25: state = .failed
        default: break
        }
    }
}

/// What macOS has to allow. Orbit shows them in its list (app.py, first_look), and a click there opens the right page.
func asks(macos v: (Int, Int)) -> [(pic: String, name: String, why: String)] {
    [("rectangle.dashed.badge.record", "Screen & System Audio Recording", "to see what you see"),
     ("keyboard", "Input Monitoring", "for the talk key, and Esc twice to stop me"),
     ("cursorarrow.click.2", v >= (27, 3) ? "System & App Protection Override" : v >= (27, 0) ? "Device Control and Data Access" : "Accessibility", "to click and type for you"),
     ("mic", "Microphone", "to hear you")]
}

/// The window that has done its work goes to the Trash by itself.
enum Leaving {
    /// Where the app really lies: macOS often runs a downloaded one from a hidden copy that can't be moved.
    static func place(of app: URL) -> URL {
        guard app.path.contains("/AppTranslocation/"), let lib = dlopen("/System/Library/Frameworks/Security.framework/Security", RTLD_LAZY),
              let f = dlsym(lib, "SecTranslocateCreateOriginalPathForURL") else { return app }
        typealias Original = @convention(c) (CFURL, UnsafeMutablePointer<Unmanaged<CFError>?>?) -> Unmanaged<CFURL>?
        return unsafeBitCast(f, to: Original.self)(app as CFURL, nil)?.takeRetainedValue() as URL? ?? app
    }
    /// Only this window itself, never one that lies in a project somebody works on, and only when nothing was left out.
    static func may(_ app: URL, skipped: Bool) -> Bool {
        app.pathExtension == "app" && app.lastPathComponent.contains("Install Orbit") && !skipped && !app.path.contains("/AppTranslocation/")
            && !FileManager.default.fileExists(atPath: app.deletingLastPathComponent().appendingPathComponent(".git").path)
    }
    /// It stays where it is when macOS says no: that is no reason for a message.
    @discardableResult static func toTrash(_ app: URL, skipped: Bool) -> URL? {
        let real = place(of: app); var there: NSURL?
        guard may(real, skipped: skipped), (try? FileManager.default.trashItem(at: real, resultingItemURL: &there)) != nil else { return nil }
        return there as URL?
    }
}

// ---- the work --------------------------------------------------------------------------------------------
let folder = URL(fileURLWithPath: ProcessInfo.processInfo.environment["ORBIT_FOLDER"] ?? NSHomeDirectory() + "/.orbit-app")
let coming = folder.appendingPathExtension("new")      // a new version is made whole in here, beside the one that works; setup.sh lets them change places
let mark = ".orbit-folder"          // only a folder with this file in it is ever cleared for a new version
let data = URL(fileURLWithPath: ProcessInfo.processInfo.environment["ORBIT_HOME"] ?? NSHomeDirectory() + "/.orbit")
let choicesFile = data.appendingPathComponent("setup-choices")
var code: URL { FileManager.default.fileExists(atPath: coming.appendingPathComponent("setup.sh").path) ? coming : folder }
var log: URL { code.appendingPathComponent("setup.log") }
let pages = "https://github.com/decaf7/orbit/"

func shell(_ args: [String]) -> Process {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/bin/zsh")
    p.arguments = ["-f", code.appendingPathComponent("setup.sh").path] + args
    var env = ProcessInfo.processInfo.environment
    env["ORBIT_WINDOW"] = "1"
    env["PATH"] = "\(NSHomeDirectory())/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    p.environment = env
    p.standardInput = FileHandle.nullDevice
    return p
}

/// A short question to setup.sh, away from the window. nil = it could not be started or said no; after `limit` seconds it is stopped.
func answer(_ args: [String], limit: Double = 40) async -> String? {
    await withCheckedContinuation { go in
        DispatchQueue.global(qos: .userInitiated).async {
            let p = shell(args), out = Pipe()
            p.standardOutput = out; p.standardError = FileHandle.nullDevice
            do { try p.run() } catch { return go.resume(returning: nil) }
            DispatchQueue.global().asyncAfter(deadline: .now() + limit) { if p.isRunning { p.terminate() } }
            let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
            p.waitUntilExit()
            go.resume(returning: p.terminationStatus == 0 ? text : nil)
        }
    }
}

func runs(_ pattern: String) throws -> Bool {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/pgrep"); p.arguments = ["-qf", NSRegularExpression.escapedPattern(for: folder.path) + pattern]
    try p.run(); p.waitUntilExit()
    return p.terminationStatus == 0
}

/// The new code, still in its box, ends what a crashed Orbit left running. closing: the open Orbit too, the way its own menu does it, because the button for that was pressed.
func makeRoom(_ new: URL, closing: Bool) {
    let p = Process()
    p.executableURL = data.appendingPathComponent("python/bin/python3")            // not there: then no Orbit was ever set up here
    p.arguments = ["-I", new.appendingPathComponent("update.py").path, "close", "--folder", folder.path] + (closing ? ["--yes"] : [])
    p.standardInput = FileHandle.nullDevice; p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
    if (try? p.run()) != nil { p.waitUntilExit() }
}

/// The new code goes into a folder of its own beside Orbit's, with a copy of the Python packages that are there (on this disk a copy takes no space until it changes).
/// The Orbit that works stays as it is until setup.sh has everything ready. The packages an unfinished setup left there are used again.
/// Takes a second or two, so never on the main thread.
func unpack(closing: Bool = false) throws {
    let fm = FileManager.default
    if try runs("(\\.new)?/setup\\.sh --(arabic|english)") { throw Trouble(kind: .busy) }          // it would lose the files it has not read yet
    for place in [folder, coming] where fm.fileExists(atPath: place.path) {
        guard try fm.contentsOfDirectory(atPath: place.path).isEmpty || fm.fileExists(atPath: place.appendingPathComponent(mark).path) else {
            throw Trouble(kind: .taken, said: (place.path as NSString).abbreviatingWithTildeInPath)
        }
    }
    try fm.createDirectory(at: coming, withIntermediateDirectories: true)
    fm.createFile(atPath: coming.appendingPathComponent(mark).path, contents: Data())
    let new = coming.appendingPathComponent(".orbit-new")
    try? fm.removeItem(at: new)
    defer { try? fm.removeItem(at: new) }
    guard let box = Bundle.main.url(forResource: "orbit", withExtension: "zip") else { throw Trouble(kind: .damaged) }
    let p = Process(), said = Pipe()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
    p.arguments = ["--noqtn", "-x", "-k", box.path, new.path]       // without the mark of a download, or macOS stops the helpers
    p.standardError = said
    try p.run()
    let why = String(decoding: said.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
    p.waitUntilExit()
    guard p.terminationStatus == 0 else { throw why.contains("No space left") ? Trouble(kind: .space, said: why) : Trouble(kind: .damaged, said: why) }
    makeRoom(new, closing: closing)
    if try runs("/(overlay|mouth_server)\\.py") { throw Trouble(kind: .open) }            // an open Orbit would lose the files it has not read yet, and go on with the old ones
    for f in try fm.contentsOfDirectory(at: coming, includingPropertiesForKeys: nil) where ![".venv", mark, new.lastPathComponent, "setup.log"].contains(f.lastPathComponent) { try fm.removeItem(at: f) }
    for f in try fm.contentsOfDirectory(at: new, includingPropertiesForKeys: nil) {
        let to = coming.appendingPathComponent(f.lastPathComponent)
        try? fm.removeItem(at: to)
        try fm.moveItem(at: f, to: to)
    }
    let packages = coming.appendingPathComponent(".venv"), had = folder.appendingPathComponent(".venv"), part = coming.appendingPathComponent(".venv.part")
    if !fm.fileExists(atPath: packages.path), fm.fileExists(atPath: had.path) {
        try fm.copyItem(at: had, to: part)          // whole or not at all: .venv.part goes with the next try
        try fm.moveItem(at: part, to: packages)
    }
}

enum Page { case hello, needs, choose, work, account, ready, trouble }

@MainActor final class Setup: ObservableObject {
    static let shared = Setup()         // not the window's: it outlives it
    enum Before { case nothing, unfinished, there }

    @Published var page = Page.hello
    @Published var need = Need()
    @Published var pick = Choices()
    @Published var story = Story()
    @Published var trouble = Trouble(kind: .other)
    @Published var signIn = SignIn()
    @Published var busy = false             // a button was pressed and the answer is on its way
    @Published var stopping = false
    @Published var asking = false           // "Stop setting up?"
    @Published var copied = false
    @Published var closed = false           // Orbit.app did not open
    @Published var online = true
    @Published var costly = false           // a phone's hotspot
    private(set) var before = Before.nothing
    private var job: Process?, looking = false, again: (() -> Void)?, quits = false, toQuit = false, closeOrbit = false
    private let net = NWPathMonitor()

    var working: Bool { job != nil }
    var elsewhere: Bool { !story.app.hasPrefix("/Applications/") && FileManager.default.fileExists(atPath: "/Applications/Orbit.app") }
    var short: Bool { need.free < pick.space(here: need.here) }
    /// Until setup.sh lets the two change places, the Orbit that was there is untouched; a step that fails after that puts it back.
    var still: String { !story.steps.contains { $0.name == "Orbit app" && $0.state != .next } && [.offline, .line, .space, .paused, .other].contains(trouble.kind) && FileManager.default.fileExists(atPath: folder.appendingPathComponent("main.py").path) ? " The Orbit you had is still in its place." : "" }
    var hasLog: Bool { !story.steps.isEmpty && FileManager.default.fileExists(atPath: log.path) }

    init() {
        if let text = try? String(contentsOf: choicesFile, encoding: .utf8), let old = Choices.read(text) {
            pick = old.was
            before = old.finished ? .there : .unfinished
        }
        if before == .there || before == .nothing {
            before = FileManager.default.fileExists(atPath: folder.appendingPathComponent(".venv").path) && FileManager.default.fileExists(atPath: folder.appendingPathComponent(mark).path) ? .there : .nothing
        }
        net.pathUpdateHandler = { path in
            let on = path.status != .unsatisfied, costs = path.isExpensive
            DispatchQueue.main.async { MainActor.assumeIsolated { Setup.shared.online = on; Setup.shared.costly = costs } }
        }
        net.start(queue: .global(qos: .utility))
    }

    // ---- looking ----
    func begin() { prepare { self.page = .needs; self.look() } }

    private func prepare(then: @escaping @MainActor () -> Void) {
        guard !busy, job == nil else { return }
        busy = true
        let closing = closeOrbit
        closeOrbit = false
        Task {
            let wrong: Trouble? = await Task.detached(priority: .userInitiated) {
                do { try unpack(closing: closing); return nil }
                catch let t as Trouble { return t }
                catch let e as CocoaError where e.code == .fileWriteOutOfSpace { return Trouble(kind: .space, said: e.localizedDescription) }
                catch { return Trouble(kind: .other, said: error.localizedDescription) }
            }.value
            busy = false
            if let wrong { again = { self.prepare(then: then) }; stop(wrong) } else { then() }
        }
    }

    func look() {
        guard !looking else { return }
        looking = true
        Task {
            let n = Need.read(await answer(["--look"]) ?? "")
            looking = false
            guard page == .needs || page == .choose else { return }
            if !n.chip.isEmpty {
                need = n
                if page == .needs, before == .unfinished, n.fits { page = .choose }        // this page was seen before
            } else if need.chip.isEmpty { again = { self.begin() }; stop(Trouble(kind: .silent)) }
        }
    }
    /// The user was in System Settings or in the browser, and something may be different now.
    func back() {
        if page == .needs || page == .choose { look() }
        if page == .account { lookAtAccount() }
    }

    // ---- installing ----
    func install() {
        guard job == nil else { return }
        story = Story(pick, claude: need.claude); copied = false; stopping = false; page = .work
        try? FileManager.default.createDirectory(at: data, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try? pick.saved(finished: false).write(to: choicesFile, atomically: true, encoding: .utf8)
        again = { self.prepare { self.install() } }
        let p = shell(pick.args), out = Pipe()
        p.standardOutput = out; p.standardError = out
        do { try p.run() } catch { return stop(Trouble(kind: .other, said: error.localizedDescription)) }
        job = p
        DispatchQueue.global(qos: .userInitiated).async {
            var rest = Data()
            while case let more = out.fileHandleForReading.availableData, !more.isEmpty {
                rest.append(more)
                while let end = rest.firstIndex(of: 10) {
                    let line = String(decoding: rest[rest.startIndex..<end], as: UTF8.self)
                    rest = Data(rest[rest.index(after: end)...])
                    DispatchQueue.main.async { MainActor.assumeIsolated { self.heard(line, from: p) } }
                }
            }
            p.waitUntilExit()
            DispatchQueue.main.async { MainActor.assumeIsolated { self.ended(p) } }
        }
    }

    private func heard(_ line: String, from p: Process) {
        guard p === job else { return }
        story.hear(line)
        if line.contains("asks for its password") { NSApp.requestUserAttention(.criticalRequest) }
    }

    private func ended(_ p: Process) {
        guard p === job else { return }
        job = nil; asking = false
        if quits { NSApp.terminate(nil); return }
        if stopping { return stop(Trouble(kind: .paused)) }
        guard p.terminationReason == .exit, p.terminationStatus == 0, !story.app.isEmpty else { return stop(.from(story.trouble, step: story.now?.name ?? "")) }
        try? pick.saved(finished: true).write(to: choicesFile, atomically: true, encoding: .utf8)
        for told in ["memory-explained", "obsidian-asked"] {            // it was told and asked here, so Orbit doesn't do it again when it opens
            FileManager.default.createFile(atPath: data.appendingPathComponent(told).path, contents: Data())
        }
        Task {                              // is an account signed in? Asked now, because Claude Code may only just have come
            busy = true
            await account()
            busy = false
            page = need.account ? .ready : .account
            NSApp.requestUserAttention(.informationalRequest)
        }
    }

    /// Asked first. What the job started stops with it (setup.sh sees to that); if it still runs after 8 seconds, it is ended.
    func stopNow() {
        guard let p = job else { return }
        stopping = true
        p.terminate()
        DispatchQueue.main.asyncAfter(deadline: .now() + 8) { MainActor.assumeIsolated {
            guard p === self.job else { return }
            if p.isRunning { kill(p.processIdentifier, SIGKILL) }
            self.ended(p)
        } }
    }
    /// The window is to close or the Mac to shut down. True: nothing is lost, go.
    func mayQuit() -> Bool {
        guard job != nil else { return true }
        if stopping { quits = true } else { toQuit = true; asking = true }
        return false
    }
    func yesStop() { quits = toQuit; if job != nil { stopNow() } else if quits { NSApp.terminate(nil) } }
    func askStop() { toQuit = false; asking = true }

    private func stop(_ why: Trouble) {
        trouble = why; copied = false; stopping = false; page = .trouble
        if why.kind != .paused { NSApp.requestUserAttention(.informationalRequest) }
    }
    func closeAndRetry() { closeOrbit = true; retry() }
    func retry() { if let again { again() } else { begin() } }

    /// What went wrong, for whoever helps: the steps, the reason and the end of the log, without the name of the home folder.
    func copyReport() {
        let end = ((try? String(contentsOf: log, encoding: .utf8)) ?? "").split(separator: "\n").filter { !$0.hasPrefix("@gb") }.suffix(60).joined(separator: "\n")
        let done = story.steps.filter { $0.state != .next }.map { "\($0.state == .now ? "STOPPED" : "\($0.state)") \($0.name) \($0.secs) s" }.joined(separator: "\n")
        let text = "Orbit setup \(Bundle.main.infoDictionary?["OrbitCode"] as? String ?? "?"), macOS \(ProcessInfo.processInfo.operatingSystemVersionString), \(ProcessInfo.processInfo.physicalMemory >> 30) GB memory, \(need.free) GB free\n\(trouble.title). \(trouble.said)\n\n\(done)\n\n\(end)"
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text.replacingOccurrences(of: NSHomeDirectory(), with: "~"), forType: .string)
        copied = true
    }

    // ---- the account ----
    private func account() async {
        guard let text = await answer(["--account"], limit: 20) else { return }
        let said = pairs(text)
        need.claude = said["claude"] == "1"; need.account = said["account"] == "1"
        signIn.saw(running: said["signing"] == "1")
    }
    func lookAtAccount() {
        guard page == .account, !looking, !busy else { return }
        looking = true
        Task {
            await account()
            looking = false
            if page == .account, need.account { page = .ready; NSApp.activate() }
        }
    }
    /// Claude Code's own sign-in, in Terminal. The window looks again and again until it worked.
    func openSignIn() {
        guard !busy else { return }
        busy = true
        Task {
            let opened = await answer(["--sign-in"], limit: 20) != nil
            busy = false
            if opened { signIn.open() } else { signIn.state = .failed }
        }
    }
    /// No account is fine. Orbit isn't to ask the same question again when it opens; it offers the sign-in once it needs it.
    func goWithout() {
        FileManager.default.createFile(atPath: data.appendingPathComponent("account-chosen").path, contents: Data())
        page = .ready
    }

    /// The work is done, so this window goes to the Trash however it is left: with the button, the red dot or cmd-Q. It stays when a part was left out. Signing in can wait, Orbit offers it itself.
    @discardableResult func leave() -> URL? {
        guard page == .ready || page == .account else { return nil }
        let skipped = !story.skipped.isEmpty, done = DispatchSemaphore(value: 0)
        nonisolated(unsafe) var there: URL?
        DispatchQueue.global(qos: .userInitiated).async { there = Leaving.toTrash(Bundle.main.bundleURL, skipped: skipped); done.signal() }
        return done.wait(timeout: .now() + 60) == .success ? there : nil        // macOS may ask about the folder: nobody has to answer
    }

    func openOrbit() {
        guard !busy else { return }
        busy = true; closed = false
        NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: story.app), configuration: .init()) { _, wrong in
            DispatchQueue.main.async { MainActor.assumeIsolated {
                self.busy = false
                guard wrong == nil else { self.closed = true; return }
                NSApp.windows.forEach { $0.orderOut(nil) }
                NSApp.terminate(nil)
            } }
        }
    }
}

/// Places in System Settings and on the web that a button leads to.
enum Way: String {
    case wifi = "x-apple.systempreferences:com.apple.wifi-settings-extension", storage = "x-apple.systempreferences:com.apple.settings.Storage"
    case update = "x-apple.systempreferences:com.apple.Software-Update-Settings.extension", releases = "releases", issues = "issues"
    func open() { if let url = URL(string: rawValue.contains(":") ? rawValue : pages + rawValue) { NSWorkspace.shared.open(url) } }
}

// ---- how it looks ----------------------------------------------------------------------------------------
let violet = Color(red: 0.52, green: 0.33, blue: 0.94), rose = Color(red: 0.76, green: 0.24, blue: 0.53)

/// The real orb, drawn by Orbit's own code while the app is built (make_setup.py). It turns, over and over.
final class Turning: NSView {
    private var frames: [CGImage] = [], n = 0, timer: Timer?, watch: NSObjectProtocol?
    private let source = Bundle.main.url(forResource: "orb", withExtension: "webp").flatMap { CGImageSourceCreateWithURL($0 as CFURL, nil) }

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.contentsGravity = .resizeAspect
        if let source { layer?.contents = CGImageSourceCreateImageAtIndex(source, 0, nil) }        // the others are read away from the window, or it would open late
    }
    required init?(coder: NSCoder) { nil }

    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        if let watch { NSWorkspace.shared.notificationCenter.removeObserver(watch); self.watch = nil }
        guard window != nil else { timer?.invalidate(); timer = nil; return }
        watch = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.turn() }
        }
        turn()
    }
    private func turn() {
        timer?.invalidate(); timer = nil
        guard window != nil, !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, let source else { return }
        guard !frames.isEmpty else {
            Task { [weak self] in
                let all = await Task.detached(priority: .utility) {
                    (0..<CGImageSourceGetCount(source)).compactMap { CGImageSourceCreateImageAtIndex(source, $0, [kCGImageSourceShouldCacheImmediately: true] as CFDictionary) }
                }.value
                if let self, all.count > 1 { self.frames = all; self.turn() }
            }
            return
        }
        timer = Timer.scheduledTimer(withTimeInterval: 1 / 30, repeats: true) { [weak self] t in
            MainActor.assumeIsolated {
                guard let self else { return t.invalidate() }
                guard self.window?.occlusionState.contains(.visible) == true else { return }        // nobody sees it
                self.n = (self.n + 1) % self.frames.count
                self.layer?.contents = self.frames[self.n]
            }
        }
    }
}
struct Orb: NSViewRepresentable {
    func makeNSView(context: Context) -> Turning { Turning(frame: .zero) }
    func updateNSView(_ v: Turning, context: Context) {}
}

/// The red button and ⌘W ask like Quit does. Closed by itself, the window would be gone while the work goes on.
struct Door: NSViewRepresentable {
    final class Frame: NSView {
        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            window?.isMovableByWindowBackground = true
            if let red = window?.standardWindowButton(.closeButton) { red.target = NSApp; red.action = #selector(NSApplication.terminate(_:)) }
        }
    }
    func makeNSView(context: Context) -> Frame { Frame() }
    func updateNSView(_ v: Frame, context: Context) {}
}

struct Main: ButtonStyle {
    @Environment(\.isEnabled) var on
    func makeBody(configuration c: Configuration) -> some View {
        c.label.font(.system(size: 15, weight: .semibold)).foregroundStyle(.white.opacity(on ? 1 : 0.6)).frame(maxWidth: .infinity).frame(height: 46)
            .background(on ? AnyShapeStyle(LinearGradient(colors: [violet, rose], startPoint: .leading, endPoint: .trailing)) : AnyShapeStyle(.white.opacity(0.1)), in: .rect(cornerRadius: 14))
            .overlay { RoundedRectangle(cornerRadius: 14).fill(.black.opacity(c.isPressed ? 0.2 : 0)) }
            .contentShape(.rect(cornerRadius: 14)).contentShape(.focusEffect, .rect(cornerRadius: 14))
    }
}
struct Quiet: ButtonStyle {
    @State private var over = false
    func makeBody(configuration c: Configuration) -> some View {
        c.label.font(.system(size: 13)).soft(over ? 1 : 0.8).padding(.horizontal, 10).padding(.vertical, 5)
            .background(.white.opacity(c.isPressed ? 0.16 : over ? 0.08 : 0), in: .rect(cornerRadius: 8))
            .contentShape(.rect(cornerRadius: 8)).contentShape(.focusEffect, .rect(cornerRadius: 8)).onHover { over = $0 }
    }
}

/// White on the dark ground, nearly white when somebody asked macOS for more contrast.
struct Soft: ViewModifier {
    @Environment(\.colorSchemeContrast) var contrast
    let much: Double
    func body(content: Content) -> some View { content.foregroundStyle(.white.opacity(contrast == .increased ? max(much, 0.95) : much)) }
}
extension View { func soft(_ much: Double = 0.72) -> some View { modifier(Soft(much: much)) } }

struct Sheet<Inside: View>: View {
    @Environment(\.colorSchemeContrast) var contrast
    @Environment(\.accessibilityReduceTransparency) var solid
    @ViewBuilder let inside: Inside
    var body: some View {
        VStack(alignment: .leading, spacing: 0) { inside }.frame(maxWidth: .infinity, alignment: .leading)
            .background(solid ? Color(red: 0.13, green: 0.12, blue: 0.18) : .white.opacity(0.07), in: .rect(cornerRadius: 14))
            .overlay { if contrast == .increased { RoundedRectangle(cornerRadius: 14).strokeBorder(.white.opacity(0.5)) } }
    }
}
struct Rule: View { var body: some View { Rectangle().fill(.white.opacity(0.09)).frame(height: 1).padding(.leading, 16) } }

struct Lines: View {
    let title: String, note: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.system(size: 14, weight: .medium)).foregroundStyle(.white)
            Text(note).font(.system(size: 12)).soft()
        }.fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct Pages: View {
    @ObservedObject var s = Setup.shared
    @Environment(\.accessibilityReduceMotion) var still
    @AccessibilityFocusState private var atTitle: Bool
    private let again = Timer.publish(every: 3, on: .main, in: .common).autoconnect()

    var body: some View {
        VStack(spacing: 0) {
            Orb().frame(width: side, height: side).padding(.top, big ? 16 : 0).accessibilityHidden(true)
            Text(title).font(.system(size: 24, weight: .semibold)).foregroundStyle(.white).padding(.top, 8).accessibilityAddTraits(.isHeader).accessibilityFocused($atTitle)
            Text(text).font(.system(size: 14)).lineSpacing(2).soft(0.78).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: 400).padding(.top, 6)
            if full {
                ScrollView { middle.padding(.vertical, 16) }.scrollBounceBehavior(.basedOnSize)
            } else { Spacer(minLength: 16) }
            bottom.disabled(s.busy)
        }
        .padding(.horizontal, 40).padding(.bottom, 24).frame(width: 540).frame(minHeight: 500, idealHeight: 670, maxHeight: 670)
        .overlay(alignment: .bottomTrailing) {
            Text(Bundle.main.infoDictionary?["OrbitCode"] as? String ?? "").font(.system(size: 10)).soft(0.5).padding(8).accessibilityLabel("Version")
                .accessibilityValue(Bundle.main.infoDictionary?["OrbitCode"] as? String ?? "")
        }
        .background { Door() }
        .background(LinearGradient(colors: [Color(red: 0.075, green: 0.065, blue: 0.13), Color(red: 0.03, green: 0.03, blue: 0.055)], startPoint: .top, endPoint: .bottom))
        .preferredColorScheme(.dark).tint(violet)
        .animation(still ? nil : .smooth(duration: 0.3), value: s.page)
        .onReceive(again) { _ in if s.signIn.watching { s.lookAtAccount() } }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in s.back() }
        .onChange(of: s.page) { atTitle = true }
        .onChange(of: s.signIn.state) { atTitle = true }
        .alert("Stop setting up Orbit?", isPresented: $s.asking) {
            Button("Keep going", role: .cancel) {}
            Button("Stop", role: .destructive) { s.yesStop() }
        } message: { Text("What is finished stays on your Mac. You can go on later.") }
    }

    var big: Bool { [.hello, .account, .trouble].contains(s.page) }
    var side: CGFloat { big ? 220 : 96 }
    var full: Bool { ![.hello, .account, .trouble].contains(s.page) }

    var title: String {
        switch s.page {
        case .hello: s.before == .nothing ? "Hi, I'm Orbit" : "Welcome back"
        case .needs: s.need.chip.isEmpty ? "A quick look at your Mac" : s.need.fits ? "Your Mac is ready" : s.need.chip != "arm64" ? "I can't run on this Mac" : "Your Mac needs an update first"
        case .choose: "What would you like?"
        case .work: s.stopping ? "Stopping" : "Setting up"
        case .account: s.signIn.state == .failed ? "Terminal didn't open" : s.signIn.state == .closed ? "You're not signed in yet" : s.signIn.watching ? "Finish in Terminal" : s.need.claude ? "Sign in to Claude" : "Claude Code is missing"
        case .ready: "I'm ready"
        case .trouble: s.trouble.title
        }
    }
    var text: String {
        switch s.page {
        case .hello:
            switch s.before {
            case .nothing: "You talk, and I do it on your Mac. First I set myself up. You only choose what you want."
            case .unfinished: "Setup isn't finished yet. What was done is still here, so I go on from there."
            case .there: "I'm already on this Mac. I can bring myself up to date. What I remember and your settings stay."
            }
        case .needs: s.need.chip.isEmpty ? "This takes a few seconds." : s.need.fits ? "What is missing, I bring myself." : s.need.chip != "arm64" ? "I need a Mac with an Apple chip: M1 or newer. Nothing was installed." : "I need macOS 26 or newer. Update your Mac, then open this window again."
        case .choose: s.before == .unfinished ? "This is what you chose last time. You can change it." : "You can add the rest later: just open this window again."
        case .work: s.stopping ? "One moment. I'm putting my tools away." : "This takes a while. You can use your Mac meanwhile. Leave this window open, and the lid too."
        case .account:
            switch s.signIn.state {
            case .opening, .going: "Sign in there and in your browser. I notice when you're done. I never see your password."
            case .closed: "The sign-in ended before it was finished. Try it again, or go on without Claude."
            case .failed: "Try it again. You can also go on without Claude and sign in later."
            case .none where !s.need.claude: "I think with Claude Code, but it could not be installed just now. I can try again in Terminal, and then you sign in."
            case .none: "With a paid Claude plan I can think: answer, plan and do bigger things. Without it I still open apps, play music and do other simple things."
            }
        case .ready:
            s.elsewhere ? "Another Orbit is in your Applications folder. I left it alone. Quit it before you open this one." : s.need.account ? "Open me, answer what macOS asks, and talk." : "Open me, answer what macOS asks, and talk. You can sign in to Claude any time."
        case .trouble: s.trouble.text + s.still
        }
    }

    // ---- the middle ----
    @ViewBuilder var middle: some View {
        switch s.page {
        case .hello, .trouble, .account: EmptyView()
        case .needs: if s.need.chip.isEmpty { ProgressView().controlSize(.small).padding(.top, 40).accessibilityLabel("Looking at your Mac") } else { found }
        case .choose:
            Sheet {
                choice("Arabic voice", "A natural Saudi voice. 2 GB more. Without it I speak Arabic with the Mac's own voice.", $s.pick.arabic); Rule()
                choice("My memory in Obsidian", s.need.obsidian ? "As notes in your own vault, for you to read and change." : "As notes for you to read and change. I install Obsidian, which is free.", $s.pick.brain); Rule()
                choice("Work with Claude Code", "It can ask me to open, click and test things on your screen.", $s.pick.team); Rule()
                choice("Voice messages", "In WhatsApp, in my voice, and heard in your calls. Your Mac asks for its password once, right at the start.", $s.pick.notes); Rule()
                choice("Make pictures", "From your description. 16 GB more to download; 9 GB stay on your Mac.", $s.pick.pictures)
            }
        case .work: VStack(spacing: 14) { Sheet { steps.padding(.vertical, 10) }; remember }
        case .ready: VStack(spacing: 12) { left; say; allow }
        }
    }

    var found: some View {
        Sheet {
            fact("Your Mac", s.need.fits ? "Apple chip, macOS \(s.need.macos)" : s.need.chip != "arm64" ? "It has an Intel chip." : "It has macOS \(s.need.macos).", s.need.fits ? .ok : .no); Rule()
            fact("Everything I run on", "My voice, my hearing and my tools, in a folder of their own.", .comes); Rule()
            fact("Claude Code", s.need.claude ? "It is here. I think with it." : "I think with it.", s.need.claude ? .ok : .comes); Rule()
            fact("Your Claude account", s.need.account ? "You're signed in." : "You can sign in at the end, or go on without it.", s.need.account ? .ok : .later)
        }
    }
    enum Mark { case ok, no, comes, later }
    func fact(_ title: String, _ note: String, _ m: Mark) -> some View {
        HStack(spacing: 14) {
            Lines(title: title, note: note)
            switch m {
            case .ok: Image(systemName: "checkmark.circle.fill").font(.system(size: 17)).foregroundStyle(.green).accessibilityLabel("ready")
            case .no: Image(systemName: "xmark.circle.fill").font(.system(size: 17)).foregroundStyle(.orange).accessibilityLabel("doesn't fit")
            case .comes: Text("I install it").font(.system(size: 12)).soft().fixedSize()
            case .later: Text("Later").font(.system(size: 12)).soft().fixedSize()
            }
        }.padding(.horizontal, 16).padding(.vertical, 11).accessibilityElement(children: .combine)
    }
    func choice(_ title: String, _ note: String, _ on: Binding<Bool>) -> some View {
        Toggle(isOn: on) { Lines(title: title, note: note) }.toggleStyle(.switch).padding(.horizontal, 16).padding(.vertical, 10)
    }

    var steps: some View {
        TimelineView(.periodic(from: .now, by: 1)) { t in
            VStack(alignment: .leading, spacing: 8) { ForEach(s.story.steps) { line($0, t.date) } }.padding(.horizontal, 16)
        }
    }
    func line(_ st: Step, _ time: Date) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Group {
                switch st.state {
                case .next: Image(systemName: "circle").soft(0.5).accessibilityLabel("still to do")
                case .now: Image(systemName: "circle.dotted").foregroundStyle(.white).symbolEffect(.rotate, isActive: !still).accessibilityLabel("working on it")
                case .done: Image(systemName: "checkmark").foregroundStyle(.green).accessibilityLabel("done")
                case .skipped: Image(systemName: "exclamationmark.circle").foregroundStyle(.orange).accessibilityLabel("left out")
                }
            }.font(.system(size: 13)).frame(width: 18)
            VStack(alignment: .leading, spacing: 4) {
                Text(st.title).font(.system(size: 13.5, weight: st.state == .now ? .medium : .regular)).soft(st.state == .next ? 0.6 : 1)
                if st.state == .now, s.story.all > 0, st.name == "Voices and speech models" {
                    ProgressView(value: s.story.have, total: s.story.all).progressViewStyle(.linear).accessibilityLabel("Downloaded")
                    Text(gb(s.story.have, s.story.all)).font(.system(size: 12)).monospacedDigit().soft()
                }
                if let n = note(st, time) { Text(n).font(.system(size: 12)).soft().fixedSize(horizontal: false, vertical: true) }
            }
            Spacer(minLength: 8)
            if st.state == .now || st.state == .done {
                Text(clock(st.state == .now ? max(0, Int(time.timeIntervalSince(st.began))) : st.secs)).font(.system(size: 12)).monospacedDigit().soft(0.6)
            }
        }.accessibilityElement(children: .combine)
    }
    func note(_ st: Step, _ time: Date) -> String? {
        guard st.state == .now else { return st.note.isEmpty ? nil : st.note }
        if !s.online { return "There is no internet right now." }
        let m = s.story.quiet(at: time)
        if m > 0 { return "Nothing new for \(m) minutes. The connection may be slow. I keep trying." }
        return st.note.isEmpty ? nil : st.note
    }
    var remember: some View {
        Sheet {
            VStack(alignment: .leading, spacing: 5) {
                Text("How I remember").font(.system(size: 13.5, weight: .medium)).foregroundStyle(.white)
                Text("I keep what you ask me to, like “Remember that I park on level 3”, and the names of the people in your life. “Forget that” removes it.").font(.system(size: 12)).lineSpacing(1).soft()
                Text((s.pick.brain ? "They are notes in your Obsidian, on this Mac." : "It is a file on this Mac.") + " Claude reads \(s.pick.brain ? "them" : "it") when I think.").font(.system(size: 12)).soft()
            }.fixedSize(horizontal: false, vertical: true).padding(.horizontal, 16).padding(.vertical, 12)
        }
    }

    @ViewBuilder var left: some View {
        let out = s.story.skipped.filter { $0.name != "Claude Code" }          // that one has a page of its own
        if !out.isEmpty {
            Sheet {
                ForEach(out) { st in
                    HStack(alignment: .firstTextBaseline, spacing: 10) {
                        Image(systemName: "exclamationmark.circle").font(.system(size: 13)).foregroundStyle(.orange).frame(width: 18).accessibilityHidden(true)
                        Lines(title: "Left out: \(st.title)", note: st.note)
                    }.padding(.horizontal, 16).padding(.vertical, 10)
                }
            }
        }
    }
    func head(_ t: String) -> some View { Text(t).font(.system(size: 12, weight: .medium)).soft().padding(.horizontal, 16).padding(.top, 12).padding(.bottom, 4).accessibilityAddTraits(.isHeader) }
    var say: some View {
        Sheet {
            head("Say this first")
            ForEach([("What time is it?", "كم الساعة؟"), ("Open Safari", "افتح سفاري"), ("Turn the volume down", "قصر الصوت")], id: \.0) { en, ar in
                HStack { Text("“\(en)”"); Spacer(minLength: 12); if s.pick.arabic { Text("\u{2067}«\(ar)»\u{2069}") } }
                    .font(.system(size: 14)).foregroundStyle(.white).padding(.horizontal, 16).padding(.vertical, 4)
            }
            Color.clear.frame(height: 8)
        }
    }
    var allow: some View {
        let v = ProcessInfo.processInfo.operatingSystemVersion
        return Sheet {
            head("Then allow these in my list, one click each")
            ForEach(asks(macos: (v.majorVersion, v.minorVersion)), id: \.name) { a in
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    Image(systemName: a.pic).font(.system(size: 13)).soft().frame(width: 20).accessibilityHidden(true)
                    Text("\(Text(a.name).foregroundStyle(.white))  \(a.why)").font(.system(size: 13)).soft().fixedSize(horizontal: false, vertical: true)
                }.padding(.horizontal, 16).padding(.vertical, 3.5)
            }
            Text("A click opens the right page. Turn on Orbit there." + (v.majorVersion > 27 || v.majorVersion == 27 && v.minorVersion >= 3 ? " For the third, choose Override System Protections; macOS warns you clearly, because I can then control your whole Mac." : "") + " If one is missing later, say “check yourself” and I open the right place.").font(.system(size: 12)).soft()
                .fixedSize(horizontal: false, vertical: true).padding(.horizontal, 16).padding(.top, 6).padding(.bottom, 12)
        }
    }

    // ---- the buttons ----
    func main(_ words: String, _ busy: String = "One moment…", _ act: @escaping () -> Void) -> some View {
        Button { act() } label: { if s.busy { HStack(spacing: 8) { ProgressView().controlSize(.small); Text(busy) } } else { Text(words) } }
            .buttonStyle(Main()).keyboardShortcut(.defaultAction)
    }
    @ViewBuilder var bottom: some View {
        switch s.page {
        case .hello: main(s.before == .nothing ? "Set up Orbit" : s.before == .unfinished ? "Go on" : "Update Orbit", "Unpacking…") { s.begin() }
        case .needs:
            if s.need.chip.isEmpty { EmptyView() }
            else if s.need.fits { main("Next") { s.page = .choose } }
            else if s.need.chip != "arm64" { main("Close") { NSApp.terminate(nil) } }
            else { main("Open Software Update") { Way.update.open() } }
        case .choose:
            VStack(spacing: 8) {
                room
                main("Install") { s.install() }.disabled(s.short || !s.online)
                Button("Back") { s.page = .needs }.buttonStyle(Quiet()).keyboardShortcut(.cancelAction)
            }
        case .work:
            if s.busy { Text("Nearly there. Looking for your Claude account…").font(.system(size: 12)).soft().frame(height: 26) }
            else { Button("Stop") { s.askStop() }.buttonStyle(Quiet()).keyboardShortcut(.cancelAction).disabled(s.stopping) }
        case .account:
            VStack(spacing: 8) {
                main(s.signIn.state == .none ? (s.need.claude ? "Sign in" : "Install it and sign in") : "Open the sign-in again") { s.openSignIn() }
                Button("Go on without Claude") { s.goWithout() }.buttonStyle(Quiet())
            }
        case .ready:
            VStack(spacing: 8) {
                if s.closed { Text("Orbit didn't open. Try again, or open it from \(s.story.app.hasPrefix("/Applications/") ? "your Applications folder" : "the Applications folder in your home folder").").font(.system(size: 12)).foregroundStyle(.orange).multilineTextAlignment(.center) }
                main("Open Orbit", "Opening…") { s.openOrbit() }
                Text(s.story.skipped.isEmpty ? "This window then goes to the Trash. You don't need it any more." : "This window stays, so you can open it again for what was left out.").font(.caption).foregroundStyle(.secondary)
            }
        case .trouble:
            VStack(spacing: 8) {
                switch s.trouble.kind {
                case .damaged: main("Open the download page") { Way.releases.open() }
                case .paused: main("Go on") { s.retry() }
                default: main("Try again") { s.retry() }
                }
                more
            }
        }
    }
    /// One line on what it costs, or what is in the way and the button that helps.
    @ViewBuilder var room: some View {
        let need = s.pick.space(here: s.need.here)
        if !s.online {
            HStack(spacing: 4) { warning("There is no internet, and I need it now."); Button("Open Wi-Fi settings") { Way.wifi.open() }.buttonStyle(Quiet()) }
        } else if s.short {
            HStack(spacing: 4) {
                warning("I need \(need) GB of free space; \(s.need.free) GB are free." + (s.pick.pictures && s.need.free >= need - 30 ? " Without pictures it fits." : ""))
                Button("Open Storage") { Way.storage.open() }.buttonStyle(Quiet())
            }
        } else {
            Text((s.need.here > 0 ? "Up to \(s.pick.download) GB to download. \(s.need.here) GB are here already." : "About \(s.pick.download) GB to download. \(s.need.free) GB are free.") + (s.costly ? " You seem to be on a phone's internet." : ""))
                .font(.system(size: 12)).soft()
        }
    }
    func warning(_ t: String) -> some View { Text(t).font(.system(size: 12)).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }

    @ViewBuilder var more: some View {
        HStack(spacing: 6) {
            switch s.trouble.kind {
            case .offline: Button("Open Wi-Fi settings") { Way.wifi.open() }
            case .line:
                Button("Open Wi-Fi settings") { Way.wifi.open() }
                Button(s.copied ? "Copied" : "Copy the report") { s.copyReport() }
            case .space: Button("Open Storage") { Way.storage.open() }
            case .taken: Button("Show the folder") { NSWorkspace.shared.activateFileViewerSelecting([folder]) }
            case .damaged: Button("Try again") { s.retry() }
            case .paused: Button("Close") { NSApp.terminate(nil) }
            case .other, .silent:
                Button(s.copied ? "Copied" : "Copy the report") { s.copyReport() }
                if s.hasLog { Button("Show the details") { NSWorkspace.shared.open(log) } }
                Button("Ask for help") { Way.issues.open() }
            case .open: Button("Quit Orbit for me") { s.closeAndRetry() }
            case .busy: EmptyView()
            }
        }.buttonStyle(Quiet())
    }
}

final class Keeper: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    @MainActor func applicationWillTerminate(_ note: Notification) { Setup.shared.leave() }
    @MainActor func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        if Setup.shared.mayQuit() { return .terminateNow }
        app.activate()
        app.windows.first { $0.canBecomeMain }?.makeKeyAndOrderFront(nil)          // the question is asked there
        return .terminateCancel
    }
}

@main struct InstallOrbit: App {
    @NSApplicationDelegateAdaptor(Keeper.self) var keeper
    var body: some Scene {
        Window("Install Orbit", id: "setup") { Pages() }
            .windowStyle(.hiddenTitleBar).windowResizability(.contentSize)
            .commands {
                CommandGroup(replacing: .newItem) {}
                CommandGroup(replacing: .saveItem) { Button("Close") { NSApp.terminate(nil) }.keyboardShortcut("w") }
            }
    }
}
