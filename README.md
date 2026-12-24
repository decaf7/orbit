<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/hero-dark.webp">
  <img src="docs/hero-light.webp" width="100%" alt="Orbit. Talk to your Mac. Orbit gets it done. The orb listens, works and answers, first in English and then in Arabic.">
</picture>

**Orbit is an AI voice assistant for macOS, inspired by Skydive, but with a voice.** It is a Mac agent you talk to, built on Claude Code. Speak English or Arabic, and Orbit does the work in your apps: it clicks, types, fills in forms, draws, waves with its own hands, and looks after longer jobs while you carry on. You can interrupt, change your mind halfway through, or simply chat.

**Play a song or a video and keep talking.** Orbit takes the sound your Mac is playing out of the microphone, so it listens to you and not to YouTube.

مساعدة صوتية تعيش في جهازك، تسولف معك وتنجز لك.

Created by **Meshal (Dev)**, [decaf7](https://github.com/decaf7) on GitHub, with the help of Claude Code. Dev wanted a voice on the Mac that feels alive, speaks Arabic as naturally as English, and really does the work.

[Try saying](#try-saying) · [What Orbit can do](#what-orbit-can-do) · [Memory](#how-orbit-remembers) · [Hands and pace](#hands-and-pace) · [With Claude Code](#working-with-claude-code) · [Install](#install) · [Fixes](#when-something-goes-wrong) · [How it works](#how-it-works) · [Under the hood](#under-the-hood) · [Privacy and safety](#privacy-and-safety)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" width="100%" alt="0.3 ms to understand a simple command, 3 ms to read the buttons of the app in front, 28 ms to take a picture of the screen, 0.2 s to read every word on it. Reading controls instead of screenshots cuts an app task from 9.1 to 6.7 seconds and its tokens from 27,918 to 11,909.">
</picture>

<sub>Measured on one Mac with an M4 Pro. [All numbers, and how they were measured](#speed)</sub>

> [!NOTE]
> **Beta.** Orbit uses your real mouse and keyboard, so stay nearby while it works.
>
> **A note from me:** I'm sorry if Orbit sometimes lags or you run into problems. [These fixes](#when-something-goes-wrong) solve most of them. And sorry if the Arabic voice sounds a bit funny: I looked everywhere, and I think it's the best free one there is. 👍

## Try saying

**Instant.** Simple commands run straight away, without asking Claude.

| Say | أو قل | What happens |
|---|---:|---|
| "Open Safari and make it full screen" | «افتح سفاري وكبر الشاشة» | Does both, in order |
| "Pause the music" | «وقف الموسيقى» | Pauses whatever is playing |
| "Next song" | «الأغنية اللي بعدها» | Skips to it |
| "Turn the volume down" | «قصر الصوت» | Changes the volume |
| "Show numbers" | «طلعي الأرقام» | Numbers every button, so you can pick one by voice |
| "Where is the save button?" | «وين زر الحفظ؟» | Points it out on your screen |
| "Take a screenshot" | «صور الشاشة» | Takes one |
| "Wave to my friend" | «لوحي بيدك» | Two hands grow out of the orb, and it waves |

**With a little thought.** Anything else goes to Claude, which uses Orbit's tools to do it.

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

**While Orbit works or talks:** say "stop", "wait" or "no, the other one". Hold <kbd>Right ⌥</kbd> to talk, or press <kbd>Esc</kbd> twice to stop.

## What Orbit can do

| Area | What it covers |
|---|---|
| **Conversation** | Shows your words live and answers out loud. Tells your voice from the music or video your Mac is playing. Tells a pause from a finished sentence, stops when you talk over it, and interprets between two people. |
| **Your Mac** | Opens, moves and closes apps and windows. Reads real buttons and fields, then clicks, types and scrolls. You choose the pace: careful, normal or fast. |
| **Everyday life** | Calendar, Reminders, Contacts, Notes and weather. Spoken reminders, and "tell me when…" for pages, files and apps. |
| **Writing and messages** | Rewrites or translates the text you selected, fills in long forms, prepares WhatsApp and Discord messages, records voice messages. |
| **Research and files** | Searches the web, finds and downloads files, installs apps that macOS trusts, turns recordings into text. |
| **Music, video and games** | Plays YouTube and Spotify, controls what is playing, remembers your taste, plays board, card and puzzle games. |
| **Its own hands** | Waves, claps, points at things, gives a thumbs up, makes a heart, dances, counts on its fingers, holds a window, and makes up new moves. They appear when you ask, and when it meets you for the first time. |
| **Drawing and making** | Marks and handwriting on top of your screen, pencil drawings, painting in Krita, short videos with voice and captions. |
| **Memory and routines** | Remembers what you ask it to, and the names of the people in your life. Forgets when you say so. Learns routines you describe or demonstrate. |
| **Bigger jobs** | Works in the background, checks its own results, and works alongside Claude Code in your terminal. |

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
| `waiting_for` | Show or cancel what Orbit is waiting for |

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
| `play_song` | Play music in Spotify |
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
| `remember` | Save what you ask it to |
| `search_memory` | Find something it saved |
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

### What the orb tells you

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/states-dark.png">
  <img src="docs/states-light.png" width="100%" alt="The orb when Orbit is ready, listening, thinking, working, speaking, muted, and when there is a problem">
</picture>

## Working with Claude Code

Claude Code writes the code. Orbit has the hands, eyes and voice. Connected, they work like two people on one job: Claude Code asks Orbit to open the app, click through it and say what really happened, then fixes what Orbit found.

<p align="center"><img src="docs/together.png" width="620" alt="The orb beside a chat called Working together. Claude Code: The sign-up form is ready on localhost:3000. Can you try it like a person would? Orbit: I filled it in and pressed Create account. Nothing happened. Claude Code: Good catch. The button never sent the form. Fixed, try once more? Orbit: Now it works. The page says: Welcome, Sam. Claude Code: Perfect. I'll write a test for it, so it stays fixed."></p>
<p align="center"><sub>The card you see while they work, with an example conversation.</sub></p>

| You want | Say |
|---|---|
| Claude Code to use Orbit | In Claude Code: *"Build the form, then ask Orbit to test it in Safari."* |
| Orbit to use Claude Code | To Orbit: *"Tell Claude to make the button blue."* |
| To follow a longer job | *"Work on this together and keep a list."* Both tick off the same list beside the orb. |
| To hear when it is over | *"Tell me when you two are finished."* |
| Something else first | Just ask. Orbit offers to stop, or to do yours right after. |

Claude Code's word is not yours: for buying, deleting, sending to people and passwords, Orbit is told to ask you.

Setup offers to connect them. To do it later, run `./setup.sh --claude`, then start a new Claude Code session. To undo it: `.venv/bin/python connect.py --remove`.

## How Orbit remembers

Setup makes the memory for you, empty and on your own Mac. Every person's Orbit has its own.

| You say | What happens |
|---|---|
| "Remember that I park on level 3" | It is saved, and Orbit still knows it tomorrow |
| "My brother is Fahad" | The names of the people in your life are kept |
| "Where do I park?" | Orbit answers from its memory |
| "Forget that" | It is removed |

- **Only what you ask for.** Other things you say are not saved to its memory. If you ask about them another day, Orbit says that it doesn't know, and offers to save them.
- **You can read it.** It is a plain text file, `~/.orbit/learned.md`. Change it or delete a line whenever you like.
- **It can live in Obsidian.** See below.
- **Not for secrets.** Orbit is made to refuse passwords, codes and card numbers.
- **Claude reads it.** What is saved is given to Claude when Orbit thinks, through your own account. It goes to no one else.

### Its brain in Obsidian

**What for:** to see and change what Orbit knows, like any other note. [Obsidian](https://obsidian.md) is a free app for notes that are plain files on your Mac. You don't need it; without it, Orbit remembers just as well.

**How it works:** setup asks whether you want it. If you say yes, it

1. installs Obsidian if it is missing: the official download, used only if its checksum is right and macOS trusts the app;
2. uses the vault you have, or makes a new one called `Orbit Brain`;
3. puts four notes in its `Orbit` folder:

| Note | What it is for |
|---|---|
| Start here | Links to the other three |
| What Orbit remembers | What you asked it to keep, and your people |
| How you like things | What you told it to do "from now on" |
| Who Orbit is | Its character |

Tell Orbit something, and it writes the note. Change the note, and Orbit follows it the next time it starts. If the vault is deleted, Orbit goes on with the copy it made at its last start. If you sync the vault, these notes are synced too.

To add it later: `./setup.sh --obsidian`.

## Hands and pace

**Hands.** Two hands grow out of the orb when you ask, and go back in by themselves. They are for showing: Orbit waves when it meets you, points at the button you are looking for, counts on its fingers or claps when something works out. Say *"wave"*, *"clap"*, *"make a heart"*, or describe a move and Orbit makes it up. Clicking and typing don't need them.

**Pace.** How fast Orbit moves the pointer, types and goes from step to step. Choose it in Orbit's menu, or say *"work carefully"*.

| Pace | For | A long pointer move |
|---|---|---:|
| Careful | Watching every step, with time to say "stop" | 0.32 s, and 0.6 s of waiting before each step |
| Normal | Every day | 0.20 s |
| Fast | When you know what it does | 0.15 s |

## Install

**With a window, no Terminal:**

1. Download **Install-Orbit.zip** from [Releases](https://github.com/decaf7/orbit/releases) and open it, then open **Install Orbit**.
   Or choose **Code > Download ZIP** at the top of this page: in the folder you get, open the first item, **1. Install Orbit**.
2. The first time, macOS says it can't check the app, because it isn't registered with Apple. Go to System Settings > Privacy & Security, scroll down, and choose **Open Anyway**.
3. The window does the rest:

| Page | What it is for |
|---|---|
| A quick look | Checks your Mac, Apple's tools, Python and Claude Code. What is missing gets a button, or is installed for you. |
| What would you like? | Arabic voice, memory in Obsidian, working with Claude Code, voice messages, pictures. It shows how much there is to download. |
| Setting up | Every step with a tick, while a short text says how Orbit remembers. If something stops, **Try again** goes on from there. |
| I'm ready | Opens Orbit. |

It runs the same `setup.sh` as the way through Terminal, and puts Orbit's code in `~/.orbit-app`.

If you sign in to Claude for the first time, that one step opens Claude Code's own sign-in in Terminal.

**Or from Terminal:**

```sh
git clone https://github.com/decaf7/orbit && ./orbit/setup.sh
```

Setup asks its questions first, then works on its own and opens Orbit when it is ready:

```text
  Orbit
  Talk to your Mac. Orbit gets it done.

  ✓ macOS 27.3 on Apple M4 Pro
  ✓ Python 3.14.7
  ✓ Claude Code
  ✓ Python packages
  ✓ Sound and video tool (ffmpeg)
  ✓ Microphone and speech helpers
  ✓ Voices and speech models
  ✓ Orbit app

  Orbit is ready. From now on, open it like any app.
```

**Your Mac:** any Mac with an M chip, from the first M1 on, with macOS 26 or later and 15 GB of free space (12 GB without the Arabic voice). 16 GB of memory is comfortable. Orbit has been tested on an M4 Pro; if you try it on another Mac, please tell me how it goes.

**Your Claude account, which is a must:** a paid Claude plan that includes [Claude Code](https://claude.com/claude-code), or a Claude Console account with credit. Claude is Orbit's brain: it understands what you ask, decides what to do and writes the answers. Orbit itself is free, and its ears, voice and hands run on your Mac. Only simple commands, like "open Safari", don't need Claude.

**Everything else comes with setup:**

| What | Why | How it gets there |
|---|---|---|
| Apple's Command Line Tools | Git, and building the microphone helpers | macOS opens its own installer if they are missing |
| Python 3.11 or later | Orbit is written in it | Setup installs it with Homebrew, or opens the download page |
| Claude Code | The thinking | Setup offers to install it |
| Python packages and ffmpeg | Screen, sound and video | Always, in Orbit's own folders |
| English voice, speech models, memory search | Talking, listening, remembering | Always |
| Arabic voice | A natural Saudi voice | **You choose.** 2 GB more to download. Without it, Orbit speaks Arabic with the Mac's own simpler voice |
| Picture maker | New pictures from a description | **You choose.** 16 GB more to download, 9 GB stay |
| BlackHole, WhatsApp | Voice messages in chat apps | **You choose** |
| Obsidian | Orbit's memory and brain as notes you can read | **You choose** |
| Connection to Claude Code | [Working together](#working-with-claude-code) | **You choose** |

The download is about 7 GB, or 9 GB with the Arabic voice, and takes 6.5 or 7.6 GB on your Mac. If something stops, run `setup.sh` again and it continues. You can add what you left out at any time: `./setup.sh --arabic`, `--pictures`, `--obsidian`, `--voice-notes` or `--claude`.

**The first time Orbit opens:**

1. Choose your Claude account. If Claude Code is already signed in on your Mac, you see that account; if not, you sign in through Claude Code itself. Orbit never sees your password.
2. A short page says how Orbit remembers.
3. macOS asks what Orbit may use: microphone, speech recognition, screen, keyboard and Accessibility.
4. Orbit waves, says hello and asks your name. It is saved on your Mac, and Orbit calls you by it from then on. To change it, just say so.

**To update:** download the setup window again, or run `git pull` and `./setup.sh`. **To remove it:** delete Orbit from Applications, its folder (`~/.orbit-app`, or the one you cloned), and `~/.orbit`, which holds its memory and models. If you connected Claude Code, run `.venv/bin/python connect.py --remove` in its folder first. The shared downloads are in `~/.cache/huggingface`.

### Optional: voice messages in WhatsApp

Orbit can record a voice message in its own voice with the chat app's own microphone button. That needs a silent sound cable, so other people hear Orbit and not your room. Setup offers to install it, or you can add it at any time:

```sh
./setup.sh --voice-notes
```

This installs [BlackHole](https://existential.audio/blackhole/), a free audio driver, with [Homebrew](https://brew.sh), and offers to install WhatsApp if you don't have it. macOS may ask for your password. Restart your Mac once afterwards, and link WhatsApp with your phone.

Then open a chat and say: *"Send a voice message that I'll be there in ten minutes."* Orbit records it, leaves it paused, and asks before sending. Without the cable, or in an app whose microphone button it can't find, it makes an audio file instead.

### Other extras

| For | You need |
|---|---|
| WhatsApp, Discord, Spotify, Krita | That app, and an account where it asks for one |
| Making pictures from a description | `./setup.sh --pictures` |

More help, and what has been tested so far: [docs/SETUP.md](docs/SETUP.md).

## When something goes wrong

**First, try this:** quit Orbit and open it again. That fixes most things. Orbit keeps what you asked it to remember.

| What happens | What to do |
|---|---|
| Setup stops halfway | Choose **Try again**, or run `./setup.sh` again. It continues where it stopped. The details are in `setup.log`. |
| Orbit doesn't open, or closes at once | Run `./run.sh` in the Orbit folder. It says what is wrong. If you moved the folder, run `./setup.sh` again. |
| "Orbit needs permission" | System Settings > Privacy & Security. Turn Orbit on in the list it names, then open it again. If it is already on, turn it off and on. |
| Orbit doesn't hear you | Check Orbit under Privacy & Security > Microphone and Speech Recognition, and the input in Sound settings. Then open Orbit again. You can type to it meanwhile. |
| Orbit hears you wrong | Move closer, or use a headset. In a loud room, say "Orbit" first. |
| No voice | Say or type "use your voice", and check the volume. The first sentence after opening can take a few seconds. |
| The Arabic voice says a word strangely | Ask it to say that again. If you left the Arabic voice out, `./setup.sh --arabic` adds the better one. |
| Orbit clicks the wrong thing | Say "stop", or just take the mouse: Orbit lets go. Then say it with the exact name on the button. |
| Orbit is slow, or your Mac is | Close big apps. Bigger jobs also depend on your internet and on Claude. |
| "No internet", or Claude doesn't answer | Check the connection and your Claude limit. Run `claude` in Terminal to see if you are signed in. |
| Claude Code can't reach Orbit | Orbit must be open. Run `./setup.sh --claude`, then start a new Claude Code session. |
| Something is missing | `.venv/bin/python install.py --check` names it, and `./setup.sh` gets it. |

Still broken? [Open an issue](https://github.com/decaf7/orbit/issues) with your Mac, your macOS version and what you said. Orbit's log is `~/.orbit/agent.log`. It contains your own words, so read it before you share any of it.

## How it works

```mermaid
flowchart LR
    You([You]) -->|voice| Ears[Ears<br/>speech to text]
    Ears --> Dialogue{Dialogue<br/>what should happen?}
    Dialogue -->|simple command| Instant[Instant actions<br/>no AI call]
    Dialogue -->|anything else| Mind[Mind<br/>Claude Code]
    Mind <--> Memory[(Local memory)]
    Mind --> Hands[Hands<br/>Mac tools over MCP]
    Mind --> Jobs[Background jobs]
    Instant --> Mac[Your Mac]
    Hands --> Mac
    Mind --> Mouth[Mouth<br/>text to speech]
    Mouth -->|voice| You
```

1. **Hear.** A Swift helper captures the microphone and removes what the Mac itself is playing: songs, videos and Orbit's own voice. A second check compares anything left over with the sound that was played, and when in doubt it takes it for you. A TV or a phone in the room is not removed. Words appear live in both languages.
2. **Wait for the right moment.** A small model listens to the melody of your voice to tell a pause from a finished sentence.
3. **Decide.** Simple commands run at once, without AI. If any part of the sentence isn't understood, all of it goes to Claude.
4. **Act.** Claude uses Orbit's 89 tools. It reads an app's real controls first and only takes a picture when it needs one.
5. **Speak.** Each sentence is spoken while the next is still being written.

## Under the hood

### The stack

| Part | Technology | Runs |
|---|---|---|
| Microphone and echo removal | `AVAudioEngine` with Apple voice processing, in Swift | On your Mac |
| Live words | Apple `SpeechAnalyzer`, English and Arabic side by side | On your Mac |
| Is someone speaking? | Silero VAD, ONNX, 16 kHz in 32 ms blocks | On your Mac |
| Has the sentence ended? | Smart Turn v3.2, ONNX | On your Mac |
| Second listener for unclear words | Cohere Transcribe, 8-bit, on MLX | On your Mac |
| Thinking | Claude Opus 5.6 or Sonnet 5.6 through Claude Code | Claude |
| English voice | Chatterbox Turbo on MLX | On your Mac |
| Arabic voice | NAMAA Saudi TTS on MLX | On your Mac |
| Memory search | SQLite full text and EmbeddingGemma 300M, 4-bit | On your Mac |
| Seeing and pressing controls | macOS Accessibility, Vision text recognition, Quartz events | On your Mac |
| Orb and drawings | AppKit and Core Graphics through PyObjC | On your Mac |

### Processes

Slow or fragile work has a process of its own, so a stuck model can't freeze the conversation.

| Process | Job | Talks through |
|---|---|---|
| `app.py` | Conversation, ears and decisions | – |
| `native/orbit-ear`, `native/orbit-hear` | Sound capture and live words | Pipes |
| `overlay.py` | The orb, words, cards and drawings | JSON lines on stdin and a Unix socket |
| `mouth_server.py` | Voices, in their own Python environment | Framed messages on stdin and stdout |
| `second_server.py` | Second listener, in its own Python environment | JSON lines and raw audio |
| `claude` | One long-lived Claude Code session that can be steered or stopped mid-task | `stream-json` |
| `mac_mcp.py` | Orbit's tools, started by Claude Code | MCP over stdin and stdout |

### Design choices

- **Controls before pixels.** Reading an app through Accessibility is faster than a screenshot and uses fewer tokens. Screenshots and text recognition are the fallback.
- **Many steps, one call.** `do_steps` runs up to 14 actions, checks each one, and stops at the first that goes wrong.
- **Your hands come first.** A listen-only event tap notices that you touched the mouse or keyboard, and Orbit lets go. The tap records that there was input and when, never which key.
- **Every sound is accounted for.** Each time speech starts, it ends as one turn or as one dropped event with a reason, which makes mistakes traceable.
- **Two languages, one memory.** The search model shares one space for English and Arabic, so an Arabic question can find an English memory. In a test with 57 bilingual pairs, the right memory came first 91% of the time.
- **Routines without AI.** A routine you taught Orbit replays directly. Steps that send, buy, delete or post can't be saved.

### Settings

Settings are in `~/.orbit/settings.json`. You can change most of them by asking Orbit or from its menu.

| Key | Values | Meaning |
|---|---|---|
| `model` | `"sonnet"`, `"opus"` | Which Claude model Orbit thinks with |
| `speed` | `"careful"`, `"balanced"`, `"fast"` | How fast Orbit works on your screen |
| `silent` | `true`, `false` | Write instead of speaking |
| `obsidian` | `"auto"` or a path | Your Obsidian vault, if you use one |
| `ask_before_risky` | `true`, `false` | Ask before risky shell commands. On unless you turn it off |

### Source map

| Path | What is there |
|---|---|
| `app.py`, `orbit.py`, `dialogue.py`, `instant.py` | Start-up, behaviour, conversation decisions, instant commands |
| `ears.py`, `vad.py`, `turn.py`, `second.py`, `native/` | Hearing and turn-taking |
| `mouth.py`, `mouth_server.py` | Streaming speech |
| `mind.py`, `jobs.py`, `memory.py`, `routines.py` | Claude Code sessions, background jobs, memory, routines |
| `brain.py` | The notes it remembers with, in its own folder or in Obsidian |
| `app/Setup.swift`, `app/make_setup.py`, `first_run.py` | The setup window, how it is built, the welcome window |
| `mac_mcp.py`, `ax_tree.py`, `computer.py`, `actions.py` | Tools that see and control the Mac |
| `overlay.py`, `orb.py`, `face_*.py` | The orb and everything drawn on screen |
| `safety.py`, `confirm_hook.py`, `typing_guard.py`, `takeover.py` | Safety checks |
| `abilities/` | 20 guides Orbit reads for particular kinds of work |

More detail is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Speed

Measured on one Mac with an M4 Pro.

| What | Typical | Range | How it was measured |
|---|---:|---:|---|
| Is someone speaking? | 0.09 ms | 0.09–0.10 ms | 300 blocks of sound |
| Understanding a simple command | 0.3 ms | 0.3–0.5 ms | 200 runs |
| Reading the buttons of the app in front | 3 ms | 3–12 ms | 10 runs, one app; big pages take longer |
| Listing open windows | 27 ms | 24–28 ms | 8 runs |
| Has the sentence ended? | 28 ms | 28–29 ms | 30 runs |
| Taking a picture of the screen | 28 ms | 26–31 ms | 15 runs |
| Finding files | 43 ms | 42–45 ms | 8 searches for PDFs |
| Reading all text on the screen | 0.21 s | 0.20–0.22 s | 8 runs |
| First sound of Orbit's voice | 0.27 s | 0.24–0.58 s | 115 sentences in everyday use |
| **First spoken word after you stop talking** | **4.0 s** | 2.4–9.7 s | 83 answers in everyday use, thinking included |

For the last two rows, the range leaves out the fastest and slowest tenth. The wait before the first word is mostly Claude thinking, and it is the part that most needs work.

**Reading controls instead of screenshots,** over 12 simulated app tasks: 6.7 s instead of 9.1 s, and 11,909 tokens instead of 27,918.

## Privacy and safety

- **Hearing and speaking happen on your Mac.** Your voice is not sent anywhere.
- **Thinking happens at Claude.** Your request goes there through your own Claude account, with the screen text, screenshots and memory it needs.
- **Memory and settings are stored on your Mac,** in `~/.orbit`, a folder only your own user account can open. Orbit has no server and collects no usage data.
- **Your account is yours.** The welcome window asks Claude Code on your Mac who is signed in, shows that, and saves it nowhere. No account, name or key of anybody is in this repository.
- **Some features use the internet:** Hugging Face and GitHub for models, Open-Meteo for weather, Homebrew's app list, YouTube, web search and the pages you ask for.
- **Risky shell commands ask first.** Deleting files, for example, opens a window where Cancel is the default. This catches the usual cases, not every one, so keep backups.

## Contributing

Bug reports and small pull requests are welcome.

## License

Copyright © 2026 Meshal (Dev). [GNU AGPL v3](LICENSE), except `orb.py`, which has [its own terms](licenses/CHATCN-NOTICE.md). Please keep the credit and give your fork its own name. Details: [NOTICE.md](NOTICE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
