<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/hero-dark.webp">
  <img src="docs/hero-light.webp" width="100%" alt="Orbit. Talk to your Mac. Orbit gets it done. The orb listens, works and answers, first in English and then in Arabic.">
</picture>

[![Release](https://img.shields.io/github/v/release/decaf7/orbit?label=release)](https://github.com/decaf7/orbit/releases)
[![macOS 26 or later, Apple silicon](https://img.shields.io/badge/macOS-26%20or%20later%2C%20Apple%20silicon-555)](#requirements)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL%20v3-blue)](#license)

**A voice assistant for the Mac that works in your own apps.** You speak English or Arabic. Orbit opens apps, clicks, types, searches, plays music and fills in forms, then answers aloud. She listens and speaks on your Mac. What needs thinking goes to Claude, through your own account.

مساعدة صوتية تعيش في جهازك، تسولف معك وتنجز لك.

**[Download](https://github.com/decaf7/orbit/releases)** · [Guide](docs/GUIDE.md) · [Setup](docs/SETUP.md) · [How it works](docs/ARCHITECTURE.md) · [Privacy and safety](docs/PRIVACY.md) · [Performance and limits](docs/PERFORMANCE.md) · [Changelog](CHANGELOG.md)

> [!NOTE]
> **Orbit is a beta.** She uses your real mouse and keyboard, so stay nearby while she works. This version has been tested on one Mac, an M4 Pro with 24 GB, and not yet on a real Mac with 16 or 8 GB.

## Features

- **Simple orders at once.** 34 kinds of orders are done on your Mac, without Claude: apps, windows, tabs, music, notes, files, timers and more.
- **Real work in real apps.** For the rest, Claude uses Orbit's 88 tools. She reads the buttons and fields of an app, clicks, types, and checks whether it worked.
- **A conversation.** Say several things in one sentence, interrupt her, correct her, or just talk.
- **English and Arabic** side by side, with an English and a Saudi voice made on your Mac.
- **Hears you over your music.** What your Mac plays is taken out of the microphone.
- **Draws by hand on your screen,** stroke by stroke, and writes in real handwriting, English or Arabic.
- **Asks before risky steps,** like paying or deleting for good.
- **Works without internet** for simple orders, notes, reminders and your calendar.
- **Works with Claude Code.** It writes the code, and Orbit tries it out in the real app.

## Quick start

1. Download **Install-Orbit.zip** from [Releases](https://github.com/decaf7/orbit/releases), open it, then open **Install Orbit**.
2. macOS says it can't check the app, because it isn't registered with Apple. Go to System Settings > Privacy & Security and choose **Open Anyway**.
3. Choose what you want. The window installs everything and opens Orbit.

Or from Terminal:

```sh
git clone https://github.com/decaf7/orbit && ./orbit/setup.sh
```

Then try one of these:

| Say | أو قل |
|---|---:|
| "Open Safari and make it full screen" | «افتح سفاري وكبر الشاشة» |
| "Play Blinding Lights on Spotify" | «شغلي أغنية محمد عبده الأماكن» |
| "Put Safari and Notes side by side" | «حطي سفاري والملاحظات جنب بعض» |
| "What time is it?" | «كم الساعة؟» |

To stop her, say "stop", press <kbd>Esc</kbd> twice, or click anywhere. If you only move the mouse, she waits and then goes on. Everything else she can do is in the [guide](docs/GUIDE.md).

## Requirements

| | |
|---|---|
| **Mac** | Apple silicon, M1 or newer, with macOS 26 or later |
| **Memory** | Tested with 24 GB. 16 GB should be enough by my calculation. With 8 GB, expect it to be slow |
| **Free space** | 12 GB, or 15 GB with the Arabic voice |
| **Claude** | A paid plan that includes [Claude Code](https://claude.com/claude-code), or a Claude Console account with credit. Without one, only the simple orders work |

[What each Mac gets, and every step of the installation](docs/SETUP.md#requirements)

## How it works

```mermaid
flowchart LR
    You([You speak]) --> Hear["Listener<br/>on your Mac"]
    Hear --> Rules{"Clear order?"}
    Rules -->|yes| Do["Orbit works<br/>in your apps"]
    Rules -->|"said freely"| Brain["Quick brain<br/>on your Mac"]
    Brain -->|sure| Do
    Brain -->|"not sure"| Claude["Claude<br/>your account"]
    Rules -->|"bigger task"| Claude
    Claude --> Do
    Do --> Check["Did it work?"]
    Check --> Voice([Orbit answers])
```

The fastest part that can do the job does it. Before anything risky, a window asks you. [The whole path, part by part](docs/ARCHITECTURE.md)

## Performance

What happens on the Mac itself, measured with 0.3.1 on an M4 Pro with 24 GB, in one round, without real apps, a microphone or Claude. 0.3.2 and 0.3.3 changed nothing in these parts:

| | 0.3.0 | 0.3.1 |
|---|---:|---:|
| Hearing, deciding and the first sound together | 0.47 s | **0.44 s** |
| English voice ready after opening | 2.7 s | **1.6 s** |
| Answer of the quick brain, typical | 47 ms | **34 ms** |
| Memory of voice, listener and quick brain at rest | 5.4 GB | **5.0 GB** |

**Real talk takes longer.** In one real session of 14 answers, the first word usually came after about 3 seconds, because most of them went to Claude. Simple orders took about 1 second or less.

[All numbers, what got worse, and how I measured](docs/PERFORMANCE.md)

## Privacy and safety

- **Your voice stays on your Mac.** It is turned into words there. An order that Orbit does herself sends nothing at that moment.
- **When a sentence goes to Claude, text of the window in front goes along,** even when your sentence has nothing to do with the screen. A small picture of the screen goes along when it has changed. You can switch off the picture, not the text.
- **Password fields, password apps and private browser windows stay out,** unless you ask her about such a private page.
- **Orbit has no server and collects no usage data.**
- **Before she pays, buys or deletes for good, a window asks you.** This catches the usual cases, not every one: a pay button without any words can slip through.

[Exactly what is sent, what is kept, and when she asks](docs/PRIVACY.md)

## Known limits

- Everything was measured on one Mac. What I say about others is calculated.
- When something goes to Claude, you wait a few seconds.
- She draws by hand, so drawings are simple. She can't make photos or AI pictures.
- A real update from an older version with the setup window has not been done yet.
- She can misunderstand you, above all with words that sound alike or with other voices in the room.
- She asks more often than 0.3.0, sometimes about harmless things.

[The full list](docs/PERFORMANCE.md#known-limits)

## Help

Say *"check yourself"*, or right-click the orb and choose *Check my setup*. If that doesn't help, look at [Troubleshooting](docs/SETUP.md#troubleshooting), or [open an issue](https://github.com/decaf7/orbit/issues).

To update, download the setup window again, or run `git pull` and `./setup.sh`. To remove her, run `./uninstall.sh`. [More about both](docs/SETUP.md#updating)

## Contributing

Bug reports and small pull requests are welcome.

1. Install Orbit from a git copy, then find your way with [docs/MAP.md](docs/MAP.md). A new file gets a line there.
2. Quit Orbit and start her with `./run.sh`. It shows what she is doing while you try your change.
3. Tell me how you tried it: on which Mac, with which macOS, what you said and what happened.

## License

Copyright © 2026 Meshal. [GNU AGPL v3](LICENSE), except `orb.py`, which has [its own terms](licenses/CHATCN-NOTICE.md). Please keep the credit and give your fork its own name. Details: [NOTICE.md](NOTICE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
