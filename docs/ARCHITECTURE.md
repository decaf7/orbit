# How Orbit works

From your sentence to her answer, and the parts behind it. [MAP.md](MAP.md) has a line for every file.

```mermaid
flowchart TB
    You([You speak or type]) --> Hear["Orbit listens<br/>on your Mac, in English and Arabic"]
    Hear --> Turn{"Finished talking?"}
    Turn -->|"not yet"| Hear
    Turn -->|"yes"| Simple{"A simple order?"}
    Simple -->|"yes"| Do["Done at once<br/>on your Mac"]
    Simple -->|"said in a free way"| Local["Quick brain<br/>works out which order you mean"]
    Local -->|"sure"| Do
    Local -->|"not sure"| Claude["Claude thinks<br/>through your own account"]
    Simple -->|"anything bigger"| Claude
    Memory[("Memory<br/>on your Mac")] --> Claude
    Claude --> Hands["Orbit works in your apps<br/>opens, clicks, types, reads"]
    Claude --> Jobs["Longer jobs<br/>in the background"]
    Do --> Check["Looks whether it worked"]
    Hands --> Check
    Jobs --> Check
    Check --> Answer(["Orbit answers, aloud and in writing"])
```

1. **She listens.** Your words appear while you talk. What your Mac plays is taken out first. When she isn't sure, a second, more careful listener hears the same sentence. If the two disagree, she may ask: *"Did you say close Google?"*
2. **She waits for you to finish.** She checks the melody of your voice after 0.2, 0.35, 0.5 and 0.75 seconds of silence. A pause to think is not the end of a sentence.
3. **She decides who does it.** Simple orders are done on your Mac. Everything else, and everything unclear, goes to Claude. Several wishes in one sentence are taken apart.
4. **She works.** Claude uses Orbit's 88 tools in the apps you already have. Move the mouse, and she waits; click, and she stops.
5. **She checks.** After opening, moving, playing or typing something, she looks whether it happened, and says so if it didn't. Some things can't be checked, like scrolling or pressing a key. Then she doesn't claim more than she knows.
6. **She answers.** She starts to speak while the rest of the answer is still being written.

## The parts, one by one

**Hearing.** The live listener is part of macOS and hears both languages at the same time. A small detector listens for speech, not for loudness. She knows the names of your apps and your people. "Mm-hm", talk with somebody else or a word in a film is left alone. In quiet mode she needs her name.

**Understanding.** The rules only take a sentence they understand completely. The quick brain gets what they didn't know and has about a third of a second. It can only name orders from a fixed list, and every app and name in its answer must stand in your sentence. If it gets the same kind of order wrong twice, Claude does that kind until you open Orbit again.

**Seeing.** She reads buttons, links and fields the way VoiceOver does. Text in pictures, videos and games is read with macOS's own text recognition. What of this goes to Claude is under [Privacy](PRIVACY.md). A place on the screen counts only while the screen is still what she saw.

**Working.** First the app's own commands, then its buttons, then pointer and keys. Text goes into a field in one go and is read back. If an app ignores that, she pastes, and puts your clipboard back. She notices that you touched the mouse or the keyboard, never which key.

**Speaking.** Each sentence is spoken as soon as it is written. After about half a second of your voice she stops. If it was only a noise, she goes on. Late in the evening she is softer.

**Learning.** If you ask for the same two things one after the other three times, she may offer the second one. Routines you teach her are repeated without Claude. A step that sends, buys or deletes still asks.

**Resting.** When nobody talks, she doesn't use the graphics chip and hardly uses the processor. After half an hour without talk, the voice and the quick brain leave the memory, on a full Mac sooner. They come back when you start to speak.

**When something breaks.** Voice, listener, quick brain and orb run as separate programs. If one stops, the others go on and it is started again. An unfinished task is written down step by step, and she knows for 24 hours how far she got. Without internet, simple orders, both voices, notes, reminders and your calendar go on.


## The main files

Orbit is written in Python, with small helpers in Swift. All program files lie in one folder. These are the main ones; [docs/MAP.md](MAP.md) has a line for every file and says who starts whom.

| File or folder | What it is for |
|---|---|
| `main.py`, `app.py` | Start Orbit and connect her parts |
| `orbit.py`, `dialogue.py` | The conversation: what happens with each sentence |
| `ears.py`, `listener.py` | The microphone, the live listener and the careful one |
| `mouth.py`, `mouth_server.py` | The voices |
| `instant.py`, `actions.py` | Simple orders: understood, then done and checked |
| `local_mind.py`, `local_server.py` | The quick brain, and the check of its answers |
| `mind.py`, `jobs.py` | Claude, and longer jobs in the background |
| `mac_mcp.py`, `life_tools.py`, `self_tools.py`, `ability_tools.py`, `media_tools.py`, `draw_tools.py` | The tools that Claude uses |
| `ax_tree.py`, `ocr.py`, `computer.py` | Reading buttons and text on the screen, pointer and keyboard |
| `search_in_app.py`, `insert_text.py`, `forms.py` | Searching, typing and filling in forms |
| `safety.py`, `confirm_hook.py`, `owner_asked.py` | The questions before risky steps |
| `memory.py`, `options.py`, `routines.py` | What she remembers, your settings and routines |
| `model_keeper.py`, `hardware.py` | Which parts stay in the memory of the Mac |
| `overlay.py`, `orb.py`, `face.py` | The orb, words, cards and menu on the screen |
| `setup.sh`, `install.py`, `model_versions.py`, `update.py` | Setup, the exact version of every model, and updates |
| `capabilities.py`, `can_do.py` | Everything she can do, read from the code itself |
| `abilities/` | The 20 guides |
| `native/`, `app/` | The Swift helpers, and what builds Orbit.app and the setup window |
