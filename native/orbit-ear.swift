// The microphone with macOS voice processing: whatever the Mac itself plays (Orbit's voice, music, videos)
// is removed by the system before it gets here, so only people in the room remain.
//
// stdout: float32 16 kHz mono, continuous.   stderr: one JSON line per event.
//   {"ev":"mic","mode":"voice"|"plain","rate":..,"device":".."}   {"ev":"mic_users","apps":["com.apple.FaceTime"]}   {"ev":"error","why":".."}
//   {"ev":"mic_off"}   {"ev":"mic_on"}   {"ev":"change","why":".."}
// stdin:  "off" lets go of the microphone (her ears are closed: no light, no work, the Mac may sleep), "on" takes it again;
//         "voice" | "plain" switches the mode; "device <uid>" stays on that microphone, "device" follows the Mac again; end of input quits.
import AVFoundation
import CoreAudio
import Foundation

func say(_ d: [String: Any]) {
    if let j = try? JSONSerialization.data(withJSONObject: d) { FileHandle.standardError.write(j + Data([10])) }
}

/// Audio thread -> writer thread. The audio thread only copies and never waits.
final class Ring {
    private var buf: [Float], w = 0, r = 0
    private let lock = NSLock(), ready = DispatchSemaphore(value: 0)
    init(_ n: Int) { buf = .init(repeating: 0, count: n) }
    func push(_ p: UnsafePointer<Float>, _ n: Int) {
        guard lock.try() else { return }
        for i in 0..<n { buf[(w + i) % buf.count] = p[i] }
        w += n
        if w - r > buf.count { r = w - buf.count }
        lock.unlock(); ready.signal()
    }
    func pull() -> [Float] {
        ready.wait(); lock.lock(); defer { lock.unlock() }
        let out = (r..<w).map { buf[$0 % buf.count] }
        r = w
        return out
    }
}

func propData<T>(_ id: AudioObjectID, _ sel: AudioObjectPropertySelector, _ zero: T) -> [T] {
    var a = AudioObjectPropertyAddress(mSelector: sel, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(id, &a, 0, nil, &size) == noErr, size > 0 else { return [] }
    var out = [T](repeating: zero, count: Int(size) / MemoryLayout<T>.stride)
    return AudioObjectGetPropertyData(id, &a, 0, nil, &size, &out) == noErr ? out : []
}
func propString(_ id: AudioObjectID, _ sel: AudioObjectPropertySelector) -> String {
    var a = AudioObjectPropertyAddress(mSelector: sel, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var s: Unmanaged<CFString>?, size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
    guard AudioObjectGetPropertyData(id, &a, 0, nil, &size, &s) == noErr, let s else { return "" }
    return s.takeRetainedValue() as String
}
/// Other programs using a microphone right now (a call, a recording).
func micUsers() -> [String] {
    let me = getpid(), sys = AudioObjectID(kAudioObjectSystemObject)
    return propData(sys, kAudioHardwarePropertyProcessObjectList, AudioObjectID(0)).compactMap { p in
        guard propData(p, kAudioProcessPropertyIsRunningInput, UInt32(0)).first == 1,
              let pid = propData(p, kAudioProcessPropertyPID, pid_t(0)).first, pid != me else { return nil }
        let b = propString(p, kAudioProcessPropertyBundleID)
        return b.isEmpty ? "pid \(pid)" : b
    }.sorted()
}

final class Mic {
    let ring = Ring(48000 * 2)
    private var engine: AVAudioEngine?, rate = 48000.0, voice: Bool, starting = false, pinned = "", off = false
    private var used = AudioObjectID(0), again: [Date] = [], pending = false
    private let q = DispatchQueue(label: "mic")
    init(voice: Bool) {
        self.voice = voice
        NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: nil, queue: nil) { [weak self] n in
            guard let self, (n.object as? AVAudioEngine) === self.engine, !self.starting else { return }
            self.q.async { self.changed() }
        }
        let t = Thread { [ring] in self.write(ring) }
        t.qualityOfService = .userInteractive; t.start()
    }
    func set(voice v: Bool) { q.async { if v != self.voice { self.voice = v; self.start() } } }
    func pin(_ uid: String) { q.async { if uid != self.pinned { self.pinned = uid; self.start() } } }
    func begin() { q.async { self.start() } }
    /// Paused, not taken apart: it is back much sooner than a new one.
    func close(_ on: Bool) {
        q.async {
            if on == self.off { return }
            self.off = on
            if on { self.engine?.pause(); say(["ev": "mic_off"]); return }
            if let e = self.engine, self.pinned.isEmpty, self.device() == self.used, (try? e.start()) != nil { say(["ev": "mic_on"]); return }
            self.start()
        }
    }

    private func device() -> AudioObjectID { propData(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultInputDevice, AudioObjectID(0)).first ?? 0 }

    /// The Mac says that its sound setup changed. Her own start says so too, and building a new engine says it again, which can go round for 20 seconds
    /// without any sound. So many reports count as one, sound that still flows is left alone, and a stopped engine is only started again. A new one is built
    /// when the microphone is another one or nothing else helped, each time after a longer wait.
    private func changed() {
        if pending { return }
        pending = true
        again = again.filter { $0.timeIntervalSinceNow > -12 }
        q.asyncAfter(deadline: .now() + min(0.3 * pow(2, Double(again.count)), 3)) {
            self.pending = false
            guard let e = self.engine, !self.off else { return }
            let same = !self.pinned.isEmpty || self.device() == self.used
            if same, e.isRunning { return }
            self.again.append(Date())
            let f = e.inputNode.outputFormat(forBus: 0)
            if same, f.sampleRate == self.rate, self.again.count < 3 {
                e.prepare()
                if (try? e.start()) != nil { say(["ev": "change", "why": "same microphone, started again"]); return }
            }
            say(["ev": "change", "why": same ? "same microphone at \(Int(f.sampleRate)) Hz, built new" : "another microphone, built new"])
            self.start()
        }
    }

    private func start() {
        starting = true; defer { starting = false }
        engine?.stop(); engine = nil
        if off { return }                      // built when her ears open
        let e = AVAudioEngine(), input = e.inputNode
        do {
            if voice {
                try input.setVoiceProcessingEnabled(true)
                // Leaves the user's music as loud as it is; and no automatic gain, which lifts the leftovers of her voice.
                input.voiceProcessingOtherAudioDuckingConfiguration = .init(enableAdvancedDucking: false, duckingLevel: .min)
                input.isVoiceProcessingAGCEnabled = false
            }
            var dev = device()
            if !pinned.isEmpty, let own = propData(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDevices, AudioObjectID(0))
                .first(where: { propString($0, kAudioDevicePropertyDeviceUID) == pinned }), let unit = input.audioUnit {
                dev = own
                let err = AudioUnitSetProperty(unit, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 0, &dev, UInt32(MemoryLayout<AudioObjectID>.size))
                if err != noErr { throw NSError(domain: "this microphone can't be chosen", code: Int(err)) }
            }
            let f = input.outputFormat(forBus: 0)
            guard f.sampleRate > 0, f.channelCount > 0 else { throw NSError(domain: "no microphone", code: 1) }
            rate = f.sampleRate
            let ring = self.ring
            let sink = AVAudioSinkNode { _, n, abl in
                let l = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: abl))
                if let p = l.first?.mData?.assumingMemoryBound(to: Float.self) { ring.push(p, Int(n)) }   // channel 0 is the voice
                return noErr
            }
            e.attach(sink); e.connect(input, to: sink, format: f)
            e.prepare(); try e.start()
            engine = e; used = dev
            say(["ev": "mic", "mode": voice ? "voice" : "plain", "rate": rate, "device": propString(dev, kAudioObjectPropertyName)])
        } catch {
            say(["ev": "error", "why": "\(error)"])
            q.asyncAfter(deadline: .now() + 1.5) { if self.engine == nil, !self.off { self.start() } }
        }
    }

    private func write(_ ring: Ring) {
        let dst = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false)!
        var conv: AVAudioConverter?, src: AVAudioFormat?
        while true {
            let x = ring.pull()
            if x.isEmpty { continue }
            if src?.sampleRate != rate {
                src = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: rate, channels: 1, interleaved: false)
                conv = AVAudioConverter(from: src!, to: dst)
            }
            guard let conv, let src, let b = AVAudioPCMBuffer(pcmFormat: src, frameCapacity: AVAudioFrameCount(x.count)),
                  let o = AVAudioPCMBuffer(pcmFormat: dst, frameCapacity: AVAudioFrameCount(Double(x.count) * 16000 / rate) + 32) else { continue }
            b.frameLength = AVAudioFrameCount(x.count)
            x.withUnsafeBufferPointer { b.floatChannelData![0].update(from: $0.baseAddress!, count: x.count) }
            var fed = false, err: NSError?
            conv.convert(to: o, error: &err) { _, st in
                if fed { st.pointee = .noDataNow; return nil }
                fed = true; st.pointee = .haveData; return b
            }
            if o.frameLength > 0 { FileHandle.standardOutput.write(Data(bytes: o.floatChannelData![0], count: Int(o.frameLength) * 4)) }
        }
    }
}

signal(SIGPIPE, SIG_DFL)   // the app is gone: go too
let mic = Mic(voice: !CommandLine.arguments.contains("plain"))
mic.begin()
Thread {
    while let l = readLine() { if l.hasPrefix("device") { mic.pin(String(l.dropFirst(7))) }; if l == "voice" || l == "plain" { mic.set(voice: l == "voice") }; if l == "off" || l == "on" { mic.close(l == "off") } }
    exit(0)
}.start()
var last: [String] = []
Timer.scheduledTimer(withTimeInterval: 1.5, repeats: true) { _ in
    let u = micUsers()
    if u != last { last = u; say(["ev": "mic_users", "apps": u]) }
}
RunLoop.main.run()
