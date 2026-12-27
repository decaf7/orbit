// Her spare mind: Apple's own small language model, which comes with macOS 26 and Apple Intelligence. Without a Claude account she can still talk with
// somebody. spare_mind.py starts it and writes one line of JSON for each sentence; one line comes back:
//   {"id": 2, "text": "...", "about": "..."}  ->  {"id": 2, "talk": true, "sort": "talk", "text": "..."}       a reply, and whether talking is all it takes
// It has no tools and reads nothing. When the sentence asks for more than talk, its reply is thrown away. Nothing leaves the Mac.
import Foundation
import FoundationModels

func out(_ d: [String: Any]) {
    if let j = try? JSONSerialization.data(withJSONObject: d) { FileHandle.standardOutput.write(j + Data([10])) }
}

@Generable enum Sort: String { case talk, action, lookup }
@Generable struct Kind {
    @Guide(description: "talk: feelings, greetings, names, thanks, jokes, opinions, ideas, advice, recipes, sums, and facts that never change such as capitals, science and history, and anything about the assistant itself. action: they want something done on the Mac or for them: write, send, open, change, fix, book, remember, remind, summarize. lookup: it needs today's news, weather, prices, results, or their own screen, files, messages, calendar.")
    var sort: Sort
}

@main struct Chat {
    static func main() async {
        let model = SystemLanguageModel.default
        guard model.isAvailable else { return out(["ev": "no", "why": "\(model.availability)"]) }
        var chat: LanguageModelSession?, turns = 0, about = ""          // one talk; a new one after a few turns, so the window never fills up
        LanguageModelSession().prewarm()
        out(["ready": true])
        while let line = readLine() {
            guard let d = line.data(using: .utf8), let q = try? JSONSerialization.jsonObject(with: d) as? [String: Any], let id = q["id"] as? Int else { continue }
            do {
                guard let text = q["text"] as? String else { continue }
                async let sort = LanguageModelSession(instructions: "Sort what somebody says to the voice assistant on their Mac.")
                    .respond(to: text, generating: Kind.self, options: GenerationOptions(sampling: .greedy)).content.sort
                let rules = q["about"] as? String ?? ""
                if chat == nil || turns >= 6 || rules != about { (chat, turns, about) = (LanguageModelSession(instructions: rules), 0, rules) }
                async let reply = chat!.respond(to: text, options: GenerationOptions(temperature: 0.6, maximumResponseTokens: 120)).content
                let kind = (try? await sort) ?? .action                   // not sorted: then it counts as work, and what she made up is thrown away
                let words = try await reply
                turns += 1
                if kind != .talk { chat = nil }                         // what she would have said was not said: it must not stay in the talk
                out(["id": id, "talk": kind == .talk, "sort": kind.rawValue, "text": words])
            } catch { chat = nil; out(["id": id, "talk": false, "error": String("\(error)".prefix(160))]) }
        }
    }
}
