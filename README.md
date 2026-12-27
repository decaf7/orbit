<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/hero-dark.webp">
  <img src="docs/hero-light.webp" width="100%" alt="Orbit. Talk to your Mac. Orbit gets it done. The orb listens, works and answers, first in English and then in Arabic.">
</picture>

[![Release](https://img.shields.io/github/v/release/decaf7/orbit?label=release)](https://github.com/decaf7/orbit/releases)
[![macOS 26 or later, Apple silicon](https://img.shields.io/badge/macOS-26%20or%20later%2C%20Apple%20silicon-555)](#requirements)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL%20v3-blue)](#license-and-thanks)

**Orbit is a voice assistant for the Mac that works in your own apps.** You speak English or Arabic. She opens and arranges apps, clicks, types, searches, plays music, fills in forms, draws, and answers aloud.

She listens and speaks on your Mac. Simple orders are done there too. Everything that needs thinking goes to Claude, through your own account.

مساعدة صوتية تعيش في جهازك، تسولف معك وتنجز لك.

> [!NOTE]
> **Orbit is a beta.** She uses your real mouse and keyboard, so stay nearby while she works. This version has been tested on one Mac, an M4 Pro with 24 GB, and not yet on a real Mac with 16 or 8 GB. Read the [known limits](#known-limits) before you install her.

## Contents

[Features](#features) · [Quick start](#quick-start) · [Requirements](#requirements) · [New in 0.3.1](#new-in-031) · [Everything she can do](#everything-she-can-do) · [How it works](#how-it-works) · [Speed and memory](#speed-and-memory) · [Menu and keys](#menu-and-keys) · [Settings](#settings) · [Privacy](#privacy) · [Safety](#safety) · [Updating and removing](#updating-and-removing) · [Troubleshooting](#troubleshooting) · [Project structure](#project-structure) · [Development](#development) · [Known limits](#known-limits) · [License and thanks](#license-and-thanks)

## Features

- **Orders without waiting.** 34 kinds of simple orders are done on your Mac, without Claude: apps, windows, tabs, music, sound, notes, files, timers and more.
- **Real work in real apps.** For the rest, Claude works with Orbit's 89 tools: she reads the buttons and fields of an app, clicks, types, and looks whether it worked.
- **A conversation, not a command line.** You can say several things in one sentence, interrupt her, correct her, or just talk.
- **She hears you over your music.** The sound your Mac plays is taken out of the microphone.
- **English and Arabic,** understood side by side, with an English and a Saudi voice made on your Mac.
- **Memory when you ask for it.** She keeps what you tell her to keep, in a text file you can read and change.
- **Questions before risky steps.** Paying, deleting for good and risky commands need your click.
- **Longer jobs in the background,** and work together with Claude Code in your terminal.

## Quick start

**With the setup window:**

1. Download **Install-Orbit.zip** from [Releases](https://github.com/decaf7/orbit/releases), open it, then open **Install Orbit**.
2. macOS says it can't check the app, because it isn't registered with Apple. Go to System Settings > Privacy & Security, scroll down, and choose **Open Anyway**.
3. Choose what you want. The window installs everything and opens Orbit.

**Or from Terminal:**

```sh
git clone https://github.com/decaf7/orbit && ./orbit/setup.sh
```

The first time she opens, Orbit waves and asks your name. macOS asks for the microphone, and Orbit's own list shows the other permissions she needs: the screen, the keyboard, and control of your Mac. Then try one of these:

| Say | أو قل |
|---|---:|
| "Open Safari and make it full screen" | «افتح سفاري وكبر الشاشة» |
| "Play Blinding Lights on Spotify" | «شغلي أغنية محمد عبده الأماكن» |
| "What time is it?" | «كم الساعة؟» |

Every page of the window, every step, all switches and what is downloaded: [docs/SETUP.md](docs/SETUP.md).

## Requirements

| | |
|---|---|
| **Mac** | Apple silicon, M1 or newer. Intel Macs don't work |
| **macOS** | 26 or later |
| **Memory** | Tested with 24 GB. 16 GB should be enough by my calculation. With 8 GB, Orbit and macOS fill the Mac completely, so expect it to be slow |
| **Free space** | 12 GB, or 15 GB with the Arabic voice. About 7.2 or 8.3 GB stay. The picture maker needs 30 GB while it installs |
| **Download** | About 8 GB, or 10 GB with the Arabic voice |
| **Claude** | A paid Claude plan that includes [Claude Code](https://claude.com/claude-code), or a Claude Console account with credit. What Orbit asks counts towards your own limit |
| **From Terminal** | Also Apple's Command Line Tools. The setup window doesn't need them |

Setup brings everything else, also Python and Claude Code. Which parts you get depends on the memory of your Mac:

| Memory | Careful listener | Quick brain |
|---|---|---|
| 24 GB or more | The big one | The big one |
| 12, 16 or 18 GB | The big one, and a small one that steps in when macOS has called memory critical for a minute. Orbit tells you | The big one |
| 8 GB | The small one. It hears less well, above all Arabic and in a noisy room | A small one |

**Without a Claude account** she still installs, opens and does the simple orders, notes, reminders, your calendar, files by name and searches in some apps. Where Apple Intelligence is turned on, a small AI of Apple's can talk a little in English. It can be wrong about facts.

## New in 0.3.1

The ten changes you will notice most. All of them are in the [changelog](CHANGELOG.md).

- **More without Claude.** *"Put Safari and Notes side by side."* *"Find the word price on this page."* *"What time is it in Tokyo?"* *"What is eating my memory?"* *"Keep my Mac awake for an hour."* All of these are done at once.
- **Your words go where you meant them.** If another app jumps to the front while Orbit types, the text goes to the right app or nowhere.
- **Notes and files without internet.** *"Make a note: buy milk and eggs"*, *"open my resume"*.
- **Search fields are found by what they are,** not only by their name. She types only when the field has the keyboard, and tells you what was found.
- **Slow apps are waited for,** and asked to open only once. If an app doesn't start, you hear why.
- **A new quick brain.** Of 330 harder sentences, 248 ended right instead of 236, and 3 ended wrong instead of 4.
- **Less memory.** The voice, the quick brain and the careful listener need less, and reading the screen no longer fills the memory. [Numbers](#speed-and-memory)
- **More questions before risky steps,** in English and Arabic. She also asks more often about harmless things.
- **"Stop" is heard in more places:** in games, while an app closes, and when Claude hangs.
- **Safer updates.** The new version is made beside the old one. If it doesn't start, the old one comes back.

I tested most of this with pretend apps. Searching and typing were also tried in the real Stremio, Chrome, Safari, TextEdit, Finder and System Settings.

## Everything she can do

### Orders she does herself

**Instant.** These are done on your Mac, without asking Claude.

| Say | أو قل | What happens |
|---|---:|---|
| "Open Discord, play a song and open YouTube" | «افتحي ديسكورد وشغلي أغنية وافتحي يوتيوب» | Does all three, in order |
| "Open Safari and make it full screen" | «افتح سفاري وكبر الشاشة» | Does both, in order |
| "Put Safari on the left" | «حطي سفاري على اليسار» | Moves the window there |
| "Play Blinding Lights on Spotify" | «شغلي أغنية محمد عبده الأماكن» | Finds the song and plays it |
| "Pause the music" | «وقف الموسيقى» | Pauses whatever is playing |
| "Next song" | «الأغنية اللي بعدها» | Skips to it |
| "Turn the volume down" | «قصر الصوت» | Changes the volume |
| "What time is it?" | «كم الساعة؟» | Tells you |
| "Check yourself" | «افحصي نفسك» | Shows what is connected and what is missing |
| "Show numbers" | «طلعي الأرقام» | Numbers every button, so you can pick one by voice |
| "Where is the save button?" | «وين زر الحفظ؟» | Points it out on your screen |
| "Take a screenshot" | «صور الشاشة» | Takes one |
| "Wave goodbye" | «لوحي» | Two hands grow out of the orb, and she waves |

<details>
<summary><b>Everything she does straight away: 34 kinds of orders</b></summary>

Each of them in many wordings, in English and Arabic, and several in one sentence.

| Area | Commands |
|---|---|
| **Apps** | Open, quit, reopen or hide an app; open a site or a folder; search inside some apps; the previous app; Spotlight; a new folder in Finder; clear the desktop |
| **Windows** | Move left or right, two side by side or swapped, resize, minimize one or all, full screen, close one or all of an app |
| **Browser** | New, close, next, last and reopened tabs; close or show the tab of one site; close the other tabs; duplicate, pin or mute a tab; Safari's reader; a private window; bookmark or print; back, forward, reload |
| **On the page** | Scroll, zoom, find a word, history and bookmarks, click something by its name, right-click or double-click where the pointer is, show numbers and click one, point at something |
| **Text and keys** | Type what you say, press a key, delete the last word, a new line, the next field, emoji, copy, cut, paste (also without its looks), undo, redo, save, select all |
| **Sound and screen** | Volume, mute, brightness, dark or light mode, a screenshot of the screen, one window or a part, lock the screen, turn the screen off, put the Mac to sleep, now or in a while, or keep it awake |
| **Music and video** | Play, pause, next, previous; a song by name, one she picks, or "another one", on Spotify or, without it, on YouTube; a video by name; skip ahead or back in a video, its speed, subtitles, skip the intro; shuffle, one song over and over |
| **Little things** | Weather, the link of the page, read or copied, how many tabs are open, your newest screenshot, how loud and how bright it is, timers, a stopwatch and reminders, sums and conversions, what song is on and how much of it is left, free space and memory, which apps are open and what takes the most memory, Wi-Fi, the address in your network, what is on the clipboard, and clearing it, your downloads and Orbit's running jobs, your Shortcuts, your next meeting, a phone number |
| **Notes and files** | Write a note, add to a list, read it back; find or open a file by its name |
| **Small questions** | Time, also in another city, date, how many days until a day and which weekday it is, battery |
| **System Settings** | Opens the page you name |
| **Orbit** | Check the setup and connect things, undo what she just did, wave and other gestures |

</details>

**In your own words.** If the fixed rules don't know a sentence, the quick brain, a small AI on your Mac, works out which of these orders you mean. The rules then check its answer. When it isn't sure, the sentence goes to Claude.

### Work with Claude

Anything else goes to Claude, which uses Orbit's tools to do it.

| Say | What Orbit does |
|---|---|
| "Remind me in 20 minutes to call my dad" | Tells you out loud when it is time |
| "Tell me when the download is done" | Keeps watch, even after a restart |
| "Make this shorter and more polite" | Rewrites the text you selected, in place |
| "Fill in this form with my details" | Reads every question, answers and checks |
| "Find three flights to Jeddah on Friday and pin them" | Searches, then leaves a card on your screen |
| "Send a voice message that I'm on my way" | Records it in Orbit's voice and asks before sending |
| "Translate between us" | Interprets between you and someone else |
| "Watch how I do this" | Learns the steps, so next time you just ask |

<details>
<summary><b>What this covers, by area</b></summary>

| Area | What it covers |
|---|---|
| **Conversation** | Shows your words live and answers out loud. Tells your voice from the music or video your Mac is playing. Tells a pause from a finished sentence, stops when you talk over her, takes corrections while she works, and interprets between two people. |
| **Your Mac** | Opens, moves and closes apps and windows, several in one sentence. Reads real buttons and fields, then clicks, types and scrolls. You choose the pace: careful, normal or fast. |
| **Everyday life** | Calendar, Reminders, Contacts, Notes and weather. Spoken reminders, and "tell me when…" for pages, files and apps. |
| **Writing and messages** | Rewrites or translates the text you selected, fills in long forms, prepares WhatsApp and Discord messages, records voice messages. |
| **Research and files** | Searches the web, finds and downloads files, installs apps that macOS trusts, turns recordings into text. |
| **Music, video and games** | Plays YouTube and Spotify, controls what is playing, remembers your taste, plays board, card and puzzle games. |
| **Her own hands** | Waves, claps, points at things, gives a thumbs up, makes a heart, dances, counts on her fingers, holds a window, and makes up new moves. They appear when you ask, and when she meets you for the first time. |
| **Drawing and making** | Marks and handwriting on top of your screen, pencil drawings, painting in Krita, short videos with voice and captions. |
| **Memory and routines** | Remembers what you ask her to, and the names of the people in your life. Forgets when you say so. Learns routines you describe or demonstrate. |
| **Calls and screen sharing** | The orb is left out of what you share, unless you turn on *Unhide on screen share* in the menu. With a free sound cable, the others can hear Orbit too. |
| **Looks after herself** | Checks what is connected, says what is missing, goes on with an unfinished task after a restart, and frees memory when she rests. |
| **Bigger jobs** | Works in the background, checks her own results, and works alongside Claude Code in your terminal. |

</details>

<details>
<summary><b>See all 89 tools</b></summary>

**See and understand the screen**

| Tool | What it does |
|---|---|
| `screenshot` | See the whole screen |
| `read_screen` | Read all text on it, English and Arabic |
| `elements` | List the real buttons, links and fields |
| `zoom` | Look closely at small details |
| `this` | Know what you mean by "this" or "here" |

**Work in your apps**

| Tool | What it does |
|---|---|
| `click` | Click |
| `drag` | Drag and drop |
| `scroll` | Scroll |
| `move_mouse` | Hover over something |
| `type_text` | Type like a person |
| `key` | Press keys and shortcuts |
| `press` | Press a control from the list |
| `press_text` | Press a button by its words |
| `do_steps` | Do many steps in one go |
| `wait` | Wait until something has loaded |
| `windows` | List open windows |
| `window` | Focus, resize, minimize or close them |

**Web, files and apps**

| Tool | What it does |
|---|---|
| `open_page` | Find a site and open it |
| `find_files` | Find files on your Mac |
| `download` | Download a file |
| `downloads` | Follow or cancel downloads |
| `get_app` | Find an app's official download |
| `install_app` | Check and install it |
| `best_tool` | Suggest the best app for a job |
| `shortcut` | Run your Shortcuts |
| `mac_facts` | Battery, Wi-Fi and free space |
| `followers` | Compare your Instagram follower lists |

**Everyday life**

| Tool | What it does |
|---|---|
| `calendar` | Read your calendar |
| `add_to_calendar` | Add an event |
| `reminders_app` | Use the Reminders app |
| `remind_me` | Remind you out loud |
| `contact` | Find a contact |
| `weather` | Today's and tomorrow's weather |
| `tell_me_when` | Tell you when something happens |
| `waiting_for` | Show or cancel what she is waiting for |

**Writing, forms and messages**

| Tool | What it does |
|---|---|
| `write_note` | Write in Apple Notes |
| `replace_selection` | Rewrite or translate selected text |
| `read_form` | Read every question in a form |
| `fill_form` | Fill in the answers |
| `open_chat` | Open a WhatsApp or Discord chat with your text ready |
| `voice_note` | Record a voice message in Orbit's voice |
| `interpret` | Interpret between two people |

**Music, video and games**

| Tool | What it does |
|---|---|
| `play_song` | Play music in Spotify, or on YouTube without it |
| `play_video` | Play a YouTube video |
| `player` | Control the open player |
| `now_playing` | Say what is playing, pause or skip |
| `taste` | Remember what you like |
| `transcribe` | Turn a video or recording into text |
| `play_turn` | Play board, card and puzzle games |
| `react_keys` | Play simple fast games |
| `hold_keys` | Hold down game keys |

**Drawing and making**

| Tool | What it does |
|---|---|
| `annotate` | Mark things on your screen |
| `write_on_screen` | Handwriting on your screen |
| `screen_brush` | Paint over your screen |
| `artist` | Paint faces, animals and objects |
| `pencil` | Draw in drawing apps |
| `paint` | Paint in Krita |
| `make_picture` | Make a picture from a description |
| `make_video` | Make a video with voice, captions and music |
| `video_state` | Follow the videos being made |

**Memory and routines**

| Tool | What it does |
|---|---|
| `remember` | Save what you ask her to |
| `search_memory` | Find something she saved |
| `forget` | Forget it again |
| `from_now_on` | Keep your standing wishes |
| `call_me` | Learn your name |
| `teach_routine` | Learn a routine |
| `watch_me` | Learn by watching you |
| `routines` | List your routines |
| `run_routine` | Run one |
| `change_routine` | Change or remove one |

**Bigger jobs and teamwork**

| Tool | What it does |
|---|---|
| `start_background_job` | Work in the background |
| `list_background_jobs` | Show running jobs |
| `cancel_background_job` | Stop one |
| `plan` | Show the plan, step by step |
| `prove` | Check that the work is really done |
| `how_to` | Read the built-in guides |
| `tell_claude_code` | Talk to Claude Code in your terminal |
| `team_board` | Share a job list with it |

**Orbit itself**

| Tool | What it does |
|---|---|
| `gesture` | Wave, point, clap and more, with Orbit's own hands |
| `move_orb` | Move and gesture with the orb |
| `move_text_box` | Move the text box |
| `change_my_look` | Change colours and size |
| `my_voice` | Mute or unmute the voice |
| `choose_model` | Switch between Claude models |
| `action_speed` | Set the pace: careful, normal or fast |
| `pin` | Pin a card to your screen |
| `unpin` | Take it off |
| `show_panel` | Show results on a small card |
| `confirm_with_user` | Ask you yes or no |

</details>

**Guides.** 20 built-in guides tell her how to do things well: browsing, documents, downloads, drawing, files, forms, games, images and PDFs, mail and chat, game mods, music, notes, research with sources, System Settings, social media, code, hard questions, videos, films and writing.

### What the orb tells you

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/states-dark.png">
  <img src="docs/states-light.png" width="100%" alt="The orb when Orbit is ready, listening, thinking, working, speaking, muted, and when there is a problem">
</picture>

### Working with Claude Code

Claude Code writes the code. Orbit has the hands, eyes and voice. Connected, Claude Code can ask her to open the app, click through it and say what happened, then fix what she found.

<p align="center"><img src="docs/together.png" width="620" alt="The orb beside a chat called Working together. Claude Code: The sign-up form is ready on localhost:3000. Can you try it like a person would? Orbit: I filled it in and pressed Create account. Nothing happened. Claude Code: Good catch. The button never sent the form. Fixed, try once more? Orbit: Now it works. The page says: Welcome, Sam. Claude Code: Perfect. I'll write a test for it, so it stays fixed."></p>
<p align="center"><sub>The card you see while they work, with an example conversation.</sub></p>

| You want | Say |
|---|---|
| Claude Code to use Orbit | In Claude Code: *"Build the form, then ask Orbit to test it in Safari."* |
| Orbit to use Claude Code | To Orbit: *"Tell Claude to make the button blue."* |
| To follow a longer job | *"Work on this together and keep a list."* Both tick off the same list beside the orb |
| To hear when it is over | *"Tell me when you two are finished."* |

Claude Code's word is not yours: for buying, deleting, sending to people and passwords, Orbit is told to ask you. Setup offers to connect them. Later: `./setup.sh --claude`, then start a new Claude Code session. To undo it: `.venv/bin/python connect.py --remove`.

### What she remembers

| You say | What happens |
|---|---|
| "Remember that I park on level 3" | It is saved, and she still knows it tomorrow |
| "My brother is Fahad" | The names of the people in your life are kept |
| "Where do I park?" | She answers from her memory, in either language |
| "From now on, keep your answers short" | A standing wish, followed every time |
| "Call me Sam" | Your name |
| "Watch how I do this" | A routine she can repeat |
| "Remind me every Sunday at 9" | Kept until she has really told you, also after a restart |
| "Forget that" | It is removed |

What you say in passing is not kept as a fact about you. She is made to refuse passwords, codes and card numbers. Her memory is a plain text file, `~/.orbit/learned.md`. With `./setup.sh --obsidian` it becomes notes in [Obsidian](https://obsidian.md) that you can read and change.

## How it works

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
4. **She works.** Claude uses Orbit's 89 tools in the apps you already have. Touch the mouse, and she lets go.
5. **She checks.** After opening, moving, playing or typing something, she looks whether it happened, and says so if it didn't. Some things can't be checked, like scrolling or pressing a key. Then she doesn't claim more than she knows.
6. **She answers.** She starts to speak while the rest of the answer is still being written.

<details>
<summary><b>The parts, one by one</b></summary>

**Hearing.** The live listener is part of macOS and hears both languages at the same time. A small detector listens for speech, not for loudness. She knows the names of your apps and your people. "Mm-hm", talk with somebody else or a word in a film is left alone. In quiet mode she needs her name.

**Understanding.** The rules only take a sentence they understand completely. The quick brain gets what they didn't know and has about a third of a second. It can only name orders from a fixed list, and every app and name in its answer must stand in your sentence. If it gets the same kind of order wrong twice, Claude does that kind until you open Orbit again.

**Seeing.** She reads buttons, links and fields the way VoiceOver does. Text in pictures, videos and games is read with macOS's own text recognition. What of this goes to Claude is under [Privacy](#privacy). A place on the screen counts only while the screen is still what she saw.

**Working.** First the app's own commands, then its buttons, then pointer and keys. Text goes into a field in one go and is read back. If an app ignores that, she pastes, and puts your clipboard back. She notices that you touched the mouse or the keyboard, never which key.

**Speaking.** Each sentence is spoken as soon as it is written. After about half a second of your voice she stops. If it was only a noise, she goes on. Late in the evening she is softer.

**Learning.** If you ask for the same two things one after the other three times, she may offer the second one. Routines you teach her are repeated without Claude. A step that sends, buys or deletes still asks.

**Resting.** When nobody talks, she doesn't use the graphics chip and hardly uses the processor. After half an hour without talk, the voice and the quick brain leave the memory, on a full Mac sooner. They come back when you start to speak.

**When something breaks.** Voice, listener, quick brain and orb run as separate programs. If one stops, the others go on and it is started again. An unfinished task is written down step by step, and she knows for 24 hours how far she got. Without internet, simple orders, both voices, notes, reminders and your calendar go on.

</details>

## Speed and memory

> [!IMPORTANT]
> `[NUMBER: …]` marks a value that is still to be measured for this version.

Everything here is from one Mac: M4 Pro, 24 GB, macOS 27.3. Both versions do the same work in turns, with the real voice, listener and quick brain, but without real apps, a microphone or Claude.

| What | 0.3.0 | 0.3.1 |
|---|---:|---:|
| First sound of the voice | [NUMBER: first sound, 0.3.0] | [NUMBER: first sound, 0.3.1] |
| Answer of the quick brain, typical | [NUMBER: quick brain, 0.3.0] | [NUMBER: quick brain, 0.3.1] |
| Careful listener, one sentence, typical | [NUMBER: listener, 0.3.0] | [NUMBER: listener, 0.3.1] |
| Hearing, deciding and the first sound together | [NUMBER: whole turn without Claude, 0.3.0] | [NUMBER: whole turn without Claude, 0.3.1] |
| English voice ready after opening | [NUMBER: start, 0.3.0] | [NUMBER: start, 0.3.1] |
| Memory of the voice, both languages, at rest and at its highest | [NUMBER: voice memory, 0.3.0] | [NUMBER: voice memory, 0.3.1] |
| Memory of the quick brain | [NUMBER: quick brain memory, 0.3.0] | [NUMBER: quick brain memory, 0.3.1] |
| Memory of the careful listener | [NUMBER: listener memory, 0.3.0] | [NUMBER: listener memory, 0.3.1] |
| All three together, when nobody talks | [NUMBER: resting memory, 0.3.0] | [NUMBER: resting memory, 0.3.1] |
| All three together, while you two talk | [NUMBER: talking memory, 0.3.0] | [NUMBER: talking memory, 0.3.1] |
| Processor, when nobody talks and while you two talk | [NUMBER: processor, 0.3.0] | [NUMBER: processor, 0.3.1] |
| Graphics chip, when nobody talks and while you two talk | [NUMBER: graphics chip, 0.3.0] | [NUMBER: graphics chip, 0.3.1] |
| The rest of Orbit, without these three | [NUMBER: rest of Orbit, 0.3.0] | [NUMBER: rest of Orbit, 0.3.1] |

**Other Macs are calculated, not measured.** On an M1, the voice needs about [NUMBER: calculated first sound on an M1] to begin. On a full Mac with 16 GB, a sentence waits [NUMBER: calculated wait with 16 GB, 0.3.0 and 0.3.1] for parts that had left the memory.

**How many orders end right.** Typed sentences and pretend apps, on 27 December 2026:

| Set | Ended right | Went to Claude | Done wrong |
|---|---:|---:|---:|
| 300 everyday sentences, some of them no order | 272 | 27 | 1 |
| 330 harder ones: hints, misheard words, several steps, things she must not do | 248 | 79 | 3 |

In the first set, one sentence that was no order still did something.

<details>
<summary><b>Older measurements with the real Claude, not repeated for this version</b></summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" width="100%" alt="Measured before version 0.3.1: less than 1 ms to understand a simple command, 0.2 s to the first sound of the voice, 0.9 s to the first reaction and 1.1 s until a typical request is done. Everyday orders done without Claude: 98%. Real requests done right: 146 of 149.">
</picture>

Measured early on 25 December 2026, before version 0.3.0 was finished. The apps were pretended, the answers came from the real Claude Sonnet 5.6. The quick brain was not used.

| 149 requests of all kinds | Result |
|---|---:|
| Right | 146 of 149 |
| First reaction (a nod, a word or the first step), typical | 0.9 s |
| First reaction within 1 second | 93% |
| Done, typical | 1.1 s |
| Done within 4 seconds | 95% |
| Slowest, finding one web page | 16.6 s |

| Simple orders without Claude | Result |
|---|---:|
| Everyday orders done at once | 5,971 of 6,101 (98%) |
| The wrong thing done | 0 |
| Trick sentences she should not act on, but did | 0 of 4,836 |
| Time to understand one | under 1 ms |

These numbers leave out the time you speak, the short wait until she is sure you have finished, and real apps that load slowly. In everyday use of an earlier build, the first spoken word came typically 4.0 seconds after people stopped talking, and between 2.4 and 9.7 seconds in most cases. I have not measured that again.

</details>

To see the times on your own Mac, run `.venv/bin/python -I report.py` in Orbit's folder. It puts a text file on your Desktop, with numbers and without your words.

## Menu and keys

**Right-click the orb** (or Control-click it) for her menu. One click turns her voice off or on, a double-click opens a line to type in, and you can drag her anywhere. The small stars in the menu bar open a second menu with most of the same choices, and with **Open at Login**.

| Key | What it does |
|---|---|
| Hold <kbd>Right ⌥</kbd> | Talk while you hold it |
| <kbd>Left ⌥</kbd> <kbd>Space</kbd> | Type instead of talking |
| <kbd>Esc</kbd> <kbd>Esc</kbd> | Stop |

<details>
<summary><b>Everything in the menu</b></summary>

| Menu | What it does |
|---|---|
| Stop | Stops what she is doing. Only there while she works |
| Type | Write to Orbit instead of talking |
| Voice | Off: she writes her answers and stays quiet |
| Listening | Off: the microphone is off, and she goes on with her work |
| Quiet mode (movies) | She only answers when you say "Orbit" |
| Words on screen | Shows or hides the text beside the orb |
| Small sounds | The little sounds she makes |
| Unhide on screen share | Lets others see the orb. Off again at every start |
| Think deeper | Slower, for harder questions |
| Model | Claude Sonnet, which is quicker, or Opus |
| Pace | Careful, normal or fast |
| Clear pins | Removes the cards you pinned |
| Check my setup | Shows what is connected, and connects what is missing |
| Back to the top, Quit Orbit | Sends the orb to its place at the top, or closes Orbit |

</details>

**Languages.** She understands English and Arabic at any time. Say *"speak Arabic"* or *"تكلمي إنجليزي"* to choose the one she answers in.

**Pace.** How fast she moves the pointer and goes from step to step. Choose it in the menu, or say *"work carefully"*.

| Pace | For | A long pointer move |
|---|---|---:|
| Careful | Watching every step, with time to say "stop". She also types letter by letter | 0.32 s, and 0.6 s of waiting before each step |
| Normal | Every day | 0.20 s |
| Fast | When you know what she does | 0.15 s |

## Settings

Settings are in `~/.orbit/settings.json`. You can change most of them by asking Orbit or from her menu.

| Key | Values | Meaning |
|---|---|---|
| `model` | `"sonnet"`, `"opus"` | Which Claude model Orbit thinks with |
| `speed` | `"careful"`, `"balanced"`, `"fast"` | How fast Orbit works on your screen |
| `effort` | `"low"`, `"medium"` | How long she thinks. The menu calls it *Think deeper* |
| `silent` | `true`, `false` | Write instead of speaking |
| `obsidian` | `"auto"` or a path | Your Obsidian vault, if you use one |
| `ask_before_risky` | `true`, `false` | Ask before risky commands, before files that run something, and before Shortcuts you didn't ask for. On unless you turn it off |
| `eyes` | `true`, `false` | Send a small picture of the screen along when it changed. On unless you turn it off. It doesn't switch off the text of the window, which goes along too |
| `guard_list` | `true`, `false` | Keep the private list of protected actions. On unless you turn it off |
| `local_mind` | `true`, `false` | Use the quick brain. On unless you turn it off |
| `typing` | `"fast"`, `"normal"`, `"careful"` | How she types: all at once, or letter by letter |
| `open_at_login` | `true`, `false` | Only remembers what you chose under *Open at Login*. Changing it here changes nothing in macOS |
| `memory` | leave it out, or `"all"` | Normally Orbit keeps only what you tell her to remember, and names. With `"all"` she also keeps your talks on your Mac and can search them. **Parts of them then go to Claude:** at most twice a day to find facts in them, once a day the moments that went wrong, and lines that fit your question. [Exactly what](docs/PRIVACY.md#if-you-turn-on-memory-all) |
| `keep_clips` | `true`, `false` | Keep the sound of sentences she wasn't sure about, on your Mac only. Off unless you turn it on |

<details>
<summary><b>Settings you rarely need to touch</b></summary>

| Key | Values | Meaning |
|---|---|---|
| `sounds` | `true`, `false` | *Small sounds* in the menu. On unless you turn it off |
| `ears_closed` | `true`, `false` | *Listening* is off. It stays off after a restart, until you turn it on again |
| `owner`, `owner_ar` | a name | Your name, and how it is written in Arabic. Just say *"call me Sam"* |
| `pronoun` | `"he"`, `"she"`, `"they"` | How Orbit speaks about you. `"they"` when she doesn't know |
| `voice_en`, `voice_ar` | `{"path": "…", "text": "…"}` | Another sound file for a voice to follow, and the words that are said in it. Only use a voice you have permission for. Read when Orbit opens |
| `old_logs` | `true` | Also clears logs from before the two-week rule |
| `plan_told` | | Orbit's own note: which warning about your Claude limit you have had |
| `own_screen` | | Has no effect at the moment. It belongs to something that isn't finished |
| `maker` | `true` | Only for my own Mac: Orbit then talks to me as the one who made her. It unlocks nothing |

</details>

A value that makes no sense counts as not set. If the whole file can't be read, Orbit keeps it beside the new one and starts without it.

## Privacy

**Your voice stays on your Mac.** Listening and speaking happen there. An order that Orbit does herself sends nothing to Claude at that moment.

**When a sentence goes to Claude, this goes along,** through your own Claude account:

| What | How much |
|---|---|
| Your words | As they were understood, and the last exchanges of the conversation. Also what she did herself since the last time, in a line or two |
| Text of the window in front | With most sentences a short excerpt, up to about 900 letters. Up to 1,500 when you want something done there. Up to 2,600 when your sentence is about the screen, like "what does this say" |
| Where you are | The app in front, up to five other open apps, the title of the window, the address of the page, the files you selected in Finder, and up to 1,500 letters of selected text |
| A picture of your main screen | Small, and only when the screen looks different from last time. While she works, more of them when words can't tell what happened |
| Your Mac and your taste | The names of your installed apps, and up to four names you play or watch a lot |
| Her memory | What you told her to remember, up to about 6,000 letters, at the start of each conversation, and your standing wishes |

So text from your screen goes to Claude even when your sentence has nothing to do with the screen. Version 0.3.0 did the same.

- **`"eyes": false` switches off only the pictures** that go along by themselves. The text still goes. Claude can still take a picture when a task needs one. There is no setting that switches off the text.
- **What stays out:** what stands in password fields, and everything in a password app that is in front. The same for a private browser window: none of it goes along by itself, and there is no picture while one can be seen anywhere on the screen. If you ask about such a page, or let her work in it, she reads it for that.
- **Orbit saves none of these pictures.** But she thinks through Claude Code, and Claude Code keeps its own record of every conversation in `~/.claude/projects`, with what was sent. Orbit doesn't clear it.
- **With `"memory": "all"`** she also keeps your talks on your Mac, and parts of them go to Claude. By default she doesn't. [What is sent, and how often](docs/PRIVACY.md#if-you-turn-on-memory-all)
- **Orbit has no server and collects no usage data.** What she keeps is in `~/.orbit`, a folder only your own account can open.

Everything she keeps and for how long, and every other service she talks to: [docs/PRIVACY.md](docs/PRIVACY.md).

## Safety

These are locks in Orbit's own code, not only instructions to Claude:

| Before she | What happens |
|---|---|
| Presses a button that pays, buys, deletes for good, gives somebody rights, publishes a site or can't be taken back in another way | A window asks you. This can't be switched off |
| Presses *Continue* or a button with a price, on a page where one pays | The same |
| Runs a command that deletes or moves files, empties a database, throws away unsaved code, touches keys or sign-ins, sends data away or publishes it, changes who may do what, switches off what protects your Mac or Orbit, ends programs, or runs something she just downloaded or can't look into | A window asks you and says why. Cancel is the default. You can switch this off in the settings |
| Opens a file that would run something, or runs a Shortcut you didn't ask for | A window asks you. You can switch this off in the settings |
| Comes to a password field | She doesn't type there. You do that yourself |
| Keeps a rule for good that sends things, or stops her from asking | You see the rule and decide |
| Presses Send | She says so, and you have two seconds to say "stop" |
| Sends a voice message | She waits for your yes |
| Closes something, but isn't sure she heard you right | She asks "Did you say …?" |

**If the check itself breaks, the answer is no.** That needs Claude Code 2.1.295 or newer. With an older one, a command can run when its check fails. Setup tells you, and in Terminal it offers the update.

**What these locks can't do.** They go by what a button says and what a command does, so they catch the usual cases, not every one. A pay button that is only a picture, without any words, can slip through. A web page or a mail can contain text that tries to give Orbit orders. She is told not to follow it, and the locks stop much of what it could lead to, but not everything. So stay nearby, and keep backups.

## Updating and removing

**To update:** download the setup window again and open it, or run `git pull` and `./setup.sh`. If Orbit is open, setup asks before it closes her. Your settings, memory, notes and routines are copied first, and only what changed is downloaded. The update to 0.3.1 fetches the new quick brain (0.6 GB, or 0.3 GB with 8 GB of memory), and on a Mac with 12 GB also the big listener (2.6 GB).

With the setup window, the new version is made beside the old one and tried. Only then do the two change places. If the new one doesn't start, the old one comes back by itself. A git copy has no such way back. By hand: [docs/SETUP.md](docs/SETUP.md#updating).

**To remove her:** run `./uninstall.sh` in her folder (`~/.orbit-app`, or the one you cloned). It shows what goes and asks first. Then it asks whether Orbit should also forget you. Everything goes to the Trash. The shared downloads stay in `~/.cache/huggingface`, because other programs may use them. If you connected Claude Code, that connection is taken out. BlackHole, Claude Code and Obsidian stay.

## Troubleshooting

**First, try this:** say *"check yourself"*, or choose *Check my setup* in the menu. The card shows what is missing, with a button to fix it. If that doesn't help, quit Orbit and open her again.

| What happens | What to do |
|---|---|
| Setup stops halfway | Choose **Try again**, or run `./setup.sh` again. It continues where it stopped. The details are in `setup.log`, in Orbit's folder, or in `~/.orbit-app.new` while an update isn't finished. |
| Orbit doesn't open, or closes at once | Run `./run.sh` in the Orbit folder. It says what is wrong. If you moved the folder, run `./setup.sh` again. |
| A card says something is missing | Press its button. For a permission, macOS opens the right list: turn Orbit on there. If it is already on, turn it off and on. If only Privacy & Security opens, the card names the list to look for. |
| Orbit doesn't hear you | Check Orbit under Privacy & Security > Microphone, and the input in Sound settings. Then open Orbit again. You can type to her meanwhile. |
| Orbit hears you wrong | Move closer, or use a headset. In a loud room, say "Orbit" first. If she asks "Did you say …?", just say yes or no. |
| Orbit asks too often before commands | Turn it off with `"ask_before_risky": false` in `settings.json`. She still asks before a button that pays, deletes for good or gives rights away. |
| The new version doesn't work for you | From the setup window: `~/.orbit/python/bin/python3 update.py back` in `~/.orbit-app` brings the version before back. [More](docs/SETUP.md#updating) |
| No voice | Say or type "use your voice", and check the volume. After opening, or after a long rest, the first sentence can take a few seconds. |
| Friends in a call see Orbit but don't hear her | That needs the sound cable: `./setup.sh --voice-notes`. |
| The Arabic voice says a word strangely | Ask her to say that again. If you left the Arabic voice out, `./setup.sh --arabic` adds the better one. |
| Orbit clicks the wrong thing | Say "stop", or just take the mouse: she lets go. Then say it with the exact name on the button. |
| Orbit is slow, or your Mac is | Close big apps. Bigger jobs also depend on your internet and on Claude. `.venv/bin/python -I timeline.py` in the Orbit folder shows where the time of your last wishes went, and `report.py` how fast she is in general. Both put a small text file on your Desktop, with numbers and without your words. |
| "This Mac can't look up website addresses" | The internet is there, but DNS isn't. Turn Wi-Fi off and on, or look at the DNS servers in System Settings, Wi-Fi, Details. |
| "No internet", or Claude doesn't answer | Check the connection and your Claude limit. If you are signed out, Orbit shows a card to sign in again. |
| Claude Code can't reach Orbit | Orbit must be open. Run `./setup.sh --claude`, then start a new Claude Code session. |
| Something is missing | `./setup.sh` looks at every part and gets what isn't there. `.venv/bin/python install.py --check` only names a voice, a model or an engine that is missing, damaged or too old. It doesn't look at the Python packages, the microphone helpers and the app; `.venv/bin/python update.py check` also looks at the app. |
| A newer quick brain is worse than the one before | Setup tries it and goes back by itself when it doesn't work. For some days the old one stays (0.3 to 0.6 GB): `.venv/bin/python install.py --back` in the Orbit folder brings it back. Then quit Orbit and open it again. |

Still broken? [Open an issue](https://github.com/decaf7/orbit/issues) with your Mac, your macOS version and what you said. Orbit's log is `~/.orbit/agent.log`. It contains your own words, so read it before you share any of it.

## Project structure

Orbit is written in Python, with small helpers in Swift. All program files lie in one folder. These are the main ones; [docs/MAP.md](docs/MAP.md) has a line for every file and says who starts whom.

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

## Development

Bug reports and small pull requests are welcome.

1. **Get it running:** `git clone https://github.com/decaf7/orbit`, then `./setup.sh`.
2. **Find your way:** [docs/MAP.md](docs/MAP.md). A new file gets a line there.
3. **Change something:** quit Orbit and start her with `./run.sh`. It shows what she is doing while you try your change.
4. **Tell me how you tried it:** on which Mac, with which macOS, what you said and what happened.

What you can run to look into the code is in [docs/SETUP.md](docs/SETUP.md#for-developers).

**How Orbit is tested.** I have more than 300 test programs. They are not in this repository, so you can't run them and have to take my word for it. They use pretend apps, pretend sound and pretend memory pressure, and compare what Orbit did with what she should have done. Some use the real voice, listener and quick brain. Separate sets of sentences, kept away from the work on the code, measure how many orders end right. A few things were tried in real apps. On the code of this version, [NUMBER: tests passed, and what did not pass, in the final run].

## Known limits

| Limit | What I know |
|---|---|
| **Only one Mac** | Everything was measured on an M4 Pro with 24 GB. This version has never run on a real Mac with 16 or 8 GB, nor on an M1. What I say about them is calculated, or simulated on my Mac |
| **Updating from 0.3.0** | Tested with pretend installations and pretend downloads. A real update has not been done yet |
| **The setup window** | Its steps are tested, but nobody has set up a brand-new Mac with it yet |
| **She asks more often** | In my list of 944 everyday commands and buttons, [NUMBER: count again on the final code; 178 at the last count] are asked about or refused, in 0.3.0 93. Deleting a `node_modules` folder is one of them |
| **She can misunderstand you** | In my test with 149 real requests, 3 went wrong. Asked to write a birthday wish "here", she answered with the wish and didn't type it |
| **Words that sound alike** | "Close" and "plus", or "close it" and «خلاص». Two listeners help, but not every time |
| **Other voices in the room** | A TV, a phone or another person can be taken for you. Only the sound of your own Mac is removed |
| **Loud, long noise** | A noise that comes exactly when she wants to speak can hold her answer back. This happened in 4 of 2,400 simulated conversations. Say it again |
| **Some tasks are slow** | In my test of 25 December, sending a chat message or circling something took 8 to 10 seconds, and finding one exact web page 17 |
| **The first sentence after a rest** | The voice leaves the memory when it isn't used and needs [NUMBER: voice back after a rest] to come back |
| **The Arabic voice** | It sometimes says a word strangely. I looked everywhere, and I think it is the best free one there is |
| **Apps and sites change** | After an update she may click the wrong thing or not find a button. Say "stop" and use the name on the button |
| **Not tried for real** | Searching in Notes and Mail, a search on Amazon, and being heard in a real call |

<details>
<summary><b>Quick answers</b></summary>

| Question | Answer |
|---|---|
| **What does she cost?** | Orbit is free. Claude is not: for the full Orbit you need a paid plan or credit, and what Orbit asks Claude counts towards your own limit. |
| **Does she work without internet?** | Simple orders, listening, both voices, notes, reminders, your calendar and a bit of conversation do. Everything that needs Claude, the web or streaming doesn't. |
| **Is my voice sent anywhere?** | No. It is turned into words on your Mac. The words go to Claude when she can't do it herself. [What goes along](#privacy) |
| **Will she send things by herself?** | She is told to send only what you asked for, to say to whom first, and to check the name. Before she presses Send you have two seconds to say "stop". Voice messages always wait for your yes. |
| **Will she buy something or move money?** | She is told never to do that, and to leave that step to you. If she is about to press a button that says pay or buy, a window asks you first, always. |
| **Can she delete my files?** | When you ask. They go to the Trash, and a risky shell command opens a window first. |
| **Can others see her when I share my screen?** | Not unless you turn on *Unhide on screen share*. |
| **Does she slow down my Mac?** | She rests when nobody talks. What she takes is under [Speed and memory](#speed-and-memory). When memory gets tight, she gives back the parts you will miss least. |
| **Does she run on Intel Macs, Windows or iPhone?** | No, only on Macs with an M chip and macOS 26 or later. |
| **Which languages?** | English and Arabic, with a Saudi voice. |

"Told" means an instruction that Claude follows, not a lock.

</details>

## License and thanks

Copyright © 2026 Meshal. [GNU AGPL v3](LICENSE), except `orb.py`, which has [its own terms](licenses/CHATCN-NOTICE.md). Please keep the credit and give your fork its own name. Details: [NOTICE.md](NOTICE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Thanks to the people whose work Orbit stands on: Aaditya Chowdhury for the chatcn Voice Orb, Jean-Marc Valin and others for SpeexDSP, Existential Audio for BlackHole, OpenBMB for VoxCPM2, and everybody who publishes the free voices and speech models that setup downloads. Orbit was inspired by Skydive, with a voice of her own.
