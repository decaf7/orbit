// Live words from macOS's own on-device recognisers, English and Arabic side by side.
// They run on the Neural Engine, so they never compete with her voice for the GPU.
//
// stdin:  frames of [uint32 n][n float32 samples, 16 kHz mono]. n = 0 means "the user finished: finalise now".
// stdout: one JSON line per event:
//   {"ev":"ready"}  {"ev":"installing"}  {"ev":"error","lang":..,"why":..}
//   {"ev":"part"|"final","lang":"en"|"ar","text":..,"conf":0..1,"a":sec,"b":sec}   a/b: position in the audio sent so far
//   {"ev":"flushed","n":k,"at":sec}   the k-th finalise is complete, no more results before `at`
import AVFoundation
import CoreMedia
import Foundation
import Speech

let outLock = NSLock()
func out(_ d: [String: Any]) {
    guard let j = try? JSONSerialization.data(withJSONObject: d) else { return }
    outLock.lock(); FileHandle.standardOutput.write(j + Data([10])); outLock.unlock()
}

func readExactly(_ n: Int) -> Data? {
    var d = Data()
    while d.count < n {
        let c = FileHandle.standardInput.readData(ofLength: n - d.count)
        if c.isEmpty { return nil }
        d.append(c)
    }
    return d
}

func report(_ text: AttributedString, final: Bool, lang: String) {
    var conf = 0.0, chars = 0, a = Double.infinity, b = 0.0
    for r in text.runs {
        let n = text[r.range].characters.count
        if let c = r.transcriptionConfidence { conf += c * Double(n); chars += n }
        if let t = r.audioTimeRange { a = min(a, t.start.seconds); b = max(b, t.end.seconds) }
    }
    var d: [String: Any] = ["ev": final ? "final" : "part", "lang": lang, "text": String(text.characters)]
    if chars > 0 { d["conf"] = conf / Double(chars) }
    if a.isFinite { d["a"] = a; d["b"] = b }
    out(d)
}

@main struct Hear {
    static func main() async {
        do {
            let en = SpeechTranscriber(locale: Locale(identifier: "en-US"), transcriptionOptions: [],
                                       reportingOptions: [.volatileResults, .fastResults],
                                       attributeOptions: [.transcriptionConfidence, .audioTimeRange])
            let ar = DictationTranscriber(locale: Locale(identifier: "ar-SA"), contentHints: [], transcriptionOptions: [],
                                          reportingOptions: [.volatileResults, .frequentFinalization],
                                          attributeOptions: [.transcriptionConfidence, .audioTimeRange])
            if let r = try await AssetInventory.assetInstallationRequest(supporting: [en, ar]) {
                out(["ev": "installing"]); try await r.downloadAndInstall()
            }
            guard let fmt = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [en, ar]) else {
                out(["ev": "error", "why": "no audio format"]); exit(2)
            }
            // Names and words she must not mishear.
            let ctx = AnalysisContext()
            if CommandLine.arguments.count > 1 { ctx.contextualStrings[.general] = Array(CommandLine.arguments.dropFirst()) }
            let (stream, feed) = AsyncStream<AnalyzerInput>.makeStream()
            let an = SpeechAnalyzer(modules: [en, ar], options: .init(priority: .userInitiated, modelRetention: .processLifetime))
            try await an.setContext(ctx)
            try await an.prepareToAnalyze(in: fmt)
            Task.detached {
                do { for try await r in en.results { report(r.text, final: r.isFinal, lang: "en") } }
                catch { out(["ev": "error", "lang": "en", "why": "\(error)"]) }
            }
            Task.detached {
                do { for try await r in ar.results { report(r.text, final: r.isFinal, lang: "ar") } }
                catch { out(["ev": "error", "lang": "ar", "why": "\(error)"]) }
            }
            try await an.start(inputSequence: stream)
            out(["ev": "ready"])

            let src = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false)!
            guard let conv = AVAudioConverter(from: src, to: fmt) else { out(["ev": "error", "why": "no converter"]); exit(2) }
            // Blocking reads live on their own thread: on the main actor they would hold back every result.
            let reader = Thread {
                var sent: Int64 = 0, flushes = 0
                while let h = readExactly(4) {
                    let n = Int(h.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) })
                    if n == 0 {
                        flushes += 1
                        let k = flushes, at = CMTime(value: sent, timescale: 16000)
                        Task.detached {
                            do { try await an.finalize(through: nil) } catch { out(["ev": "error", "why": "finalise: \(error)"]) }
                            out(["ev": "flushed", "n": k, "at": at.seconds])
                        }
                        continue
                    }
                    guard n < 1 << 22, let d = readExactly(n * 4) else { break }
                    let b = AVAudioPCMBuffer(pcmFormat: src, frameCapacity: AVAudioFrameCount(n))!
                    b.frameLength = AVAudioFrameCount(n)
                    d.withUnsafeBytes { p in _ = memcpy(b.floatChannelData![0], p.baseAddress!, n * 4) }
                    let o = AVAudioPCMBuffer(pcmFormat: fmt, frameCapacity: AVAudioFrameCount(Double(n) * fmt.sampleRate / 16000) + 16)!
                    var fed = false; var e: NSError?
                    conv.convert(to: o, error: &e) { _, st in
                        if fed { st.pointee = .noDataNow; return nil }
                        fed = true; st.pointee = .haveData; return b
                    }
                    if e == nil { feed.yield(AnalyzerInput(buffer: o)) }
                    sent += Int64(n)
                }
                exit(0)  // the app closed our input: nothing left to listen for
            }
            reader.qualityOfService = .userInteractive
            reader.start()
            while true { try await Task.sleep(for: .seconds(3600)) }
        } catch { out(["ev": "error", "why": "\(error)"]); exit(1) }
    }
}
