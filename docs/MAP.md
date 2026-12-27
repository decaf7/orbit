# Where everything is

For anyone who opens the code. Every program file lies in this one folder; this page says which is which. `*` = also started by itself, as a process or by hand.

## Who starts whom

```
Orbit.app
└─ main.py > app.py            the conversation: orbit.py, dialogue.py, instant.py and the rest
   ├─ overlay.py               the face: orb, words, drawings, menu
   ├─ mouth_server.py          the voice engine, with a Python of its own
   ├─ mouth.py --player        plays the sound
   ├─ native/orbit-ear         the microphone
   ├─ native/orbit-hear        live words, from macOS
   ├─ listener_server.py       the careful listener, with a Python of its own
   ├─ local_server.py          the quick brain
   ├─ native/orbit-chat        a bit of talk through Apple's own small AI, when Claude isn't there
   └─ claude                   Claude Code, signed in as you
      ├─ mac_mcp.py            the tools: see, click, type, open, remember, draw
      ├─ confirm_hook.py       asks you before a risky command
      └─ typing_guard.py       no home-made typing scripts
```

## Three rules

1. A new file gets a line here.
2. `main.py`, `crew_mcp.py`, `crew_hook.py`, `connect.py`, `install.py` and `cable.py` never move: the app, Claude Code's settings and the installer know them by their place.
3. No two files import each other at the top. What closes a circle is imported where it is used.

## Start, setup and what she needs

| File | What it is for |
|---|---|
| `main.py` * | What Orbit.app starts. |
| `app.py` * | Starts Orbit and connects her parts. |
| `install.py` * | Fetches what Orbit needs besides her own code: voices, listeners and memory search. |
| `update.py` * | A new Orbit over an old one: closes the old one, copies your data, exchanges the app safely, checks everything at the end. Called by setup.sh, uninstall.sh and the setup window; `update.py look`, `check` and `restore` also work alone. |
| `model_versions.py` | The models she is made of, each in exactly the version she was tested with. |
| `cable.py` * | Puts BlackHole on the Mac, the free sound cable that voice messages and her voice in calls need. |
| `connect.py` * | Lets Claude Code and Orbit work together: Claude Code gets the tools in crew_mcp.py (ask Orbit, talk to her, share a job list), and what is asked in Orbit's own folder shows up in their shared chat (crew_hook.py). |
| `first_run.py` | The first time Orbit starts: a window where a person chooses the Claude account she thinks with. |
| `connections.py` | What she needs, whether it is really there, and the shortest way to connect it. |
| `app_installer.py` | Puts an app you asked for into Applications, but only one that macOS itself would trust. |
| `capabilities.py` | Everything she can do, in one list that is read from the code itself, so it can never be out of date. |
| `can_do.py` | Can she do this now? One answer for every kind of order, from the code itself and from the Mac as it is this moment. |
| `options.py` | Your choices, and where everything of Orbit's lies. The lowest file: it imports nothing else of Orbit. |
| `hardware.py` | What this Mac is and how it is doing this moment: chip, memory and how tight it is. |
| `health.py` | How the Mac itself is doing: hot, out of memory, low on battery or on space. |
| `net.py` | Is Claude reachable? |
| `allowance.py` | How much of your Claude plan is used: written notes at 80 % and 95 %, and a warning before a big job that may not finish. |
| `dock_icon.py` | One app, one icon: keeps the other Python programs out of the Dock. |

## The conversation (one process, no AI)

| File | What it is for |
|---|---|
| `orbit.py` | Orbit herself: joins ears, mind, mouth, hands, memory and face into one conversation. |
| `dialogue.py` | What should happen with what was just said? Pure logic: a turn and the state of things in, one decision out. |
| `instant.py` | Simple commands in English and Saudi Arabic, understood without any AI call. |
| `local_mind.py` | The quick brain: a small language model on this Mac that knows one thing well, what is wanted from the Mac. Every answer is checked here. |
| `local_server.py` * | The quick brain's own process. |
| `wish_split.py` | Several wishes in one breath: "open Discord, play a song and write my teacher". |
| `open_app_early.py` | An app she is going to open starts opening while she is still writing the rest of her plan (each step runs as it is written). |
| `button_names.py` | Buttons you name: "click Settings", "where is the save button". |
| `next_step.py` | One step ahead: what usually comes next. |
| `stopped_steps.py` | A row of steps you stopped in the middle: what was done, what was under way, what never began. |
| `instant_moves.py` | Two things nobody should wait for, not even while her hands are busy: a move of her own hands, and taking her drawing off your screen. |
| `promises.py` | What she promised to tell you at a time: kept in a file until she has really said it. |
| `unfinished.py` | The task she is in the middle of, on disk: after a crash, a restart or a lost connection she knows what it was and how far she got. |
| `offline.py` | What still works while Claude can't be asked: notes, finding a file by its name. Also asks back when a word is missing. |
| `quick_answers.py` | Little answers and jobs that need no thinking: weather, timers, reminders, sums, what is playing, Wi-Fi, free space. |
| `night.py` | Late in the evening she is softer: the orb dimmer, the voice lower and calmer. |
| `turn_end.py` | Have you finished, or are you only pausing to think? |
| `wish_log.py` | One number for each wish, so that a single one can be followed from the last word to the end. |

## Claude: her mind, jobs and guards

| File | What it is for |
|---|---|
| `mind.py` | Her mind: one long-lived headless Claude Code process on your own login. |
| `jobs.py` * | Background jobs: more minds working at the same time, each reporting back when it is done. |
| `brain_notes.py` | Where the notes lie: what Orbit remembers, how you like things, and who Orbit is. |
| `spare_mind.py` | Her spare mind: what she can still say when Claude isn't there, because nobody signed in, or because the internet is gone. |
| `tokens.py` * | What each answer of hers costs, one line per answer, so that a leak shows the same day and not after a week. |
| `safety.py` | Which shell commands wait for your yes, and the window that asks for it. |
| `confirm_hook.py` * | Claude Code runs this before each shell command and each page it fetches (PreToolUse). |
| `typing_guard.py` * | PreToolUse hook: no home-made typing scripts. |
| `guarded.py` * | What was protected, for you to read: when, what kind of thing, whether she asked, what you said, what came of it. |
| `owner_asked.py` | Did you ask for this yourself, or did a text on a page? The big model reads both alike; here only what you said or typed counts. |
| `crew.py` | Orbit and Claude Code working together: they ask each other for things and answer, like two people on one job. |
| `crew_mcp.py` * | What Claude Code gets to work with Orbit: ask her, wait for her, hear her, stop her. |
| `crew_hook.py` * | Claude Code hooks: what Orbit asks in a Terminal window, and the answer, also stand in their shared chat. |
| `terminal_window.py` | The Terminal window Claude Code works in: out of the way while the two of them work, back when they are done. |

## Ears

| File | What it is for |
|---|---|
| `ears.py` | Orbit's ears: the microphone in, what was said and when it ended out. |
| `vad.py` | Speech detector (Silero VAD, MIT licence, runs locally on CPU in ~0.1 ms per block). |
| `listener_choice.py` | Two listeners heard the same sentence: which words count, and what else it may have been. |
| `listener.py` | The careful listener: starts it, asks it, lets it go. |
| `listener_server.py` * | The careful listener's own process (started by listener.py, runs in ~/.orbit/ears-venv). |
| `own_voice.py` | What she says herself, as it leaves the speakers: the reference her ears need to take her voice out of a plain microphone. |
| `sysaudio.py` | Hears what the Mac itself is playing (videos, music, her own voice) so she can tell a video talking from a person talking to her. |
| `aec.py` | Echo cancellation: removes what the Mac itself is playing (music, videos, her own voice) from the microphone, so only people in the room remain. |
| `call_sharing.py` | Whether others on a call see and hear Orbit. Every start begins hidden. |

## Voice

| File | What it is for |
|---|---|
| `mouth.py` * | Her voice: speaks while the words are still arriving. |
| `mouth_server.py` * | Her voice engine: turns sentences into sound (own process, runs in ~/.orbit/tts-venv). |
| `sounds.py` | Three small sounds: she starts, she is done, something went wrong. |
| `voice_message.py` | A real voice message in her own voice: the app's own microphone button hears her. |

## Memory and habits

| File | What it is for |
|---|---|
| `memory.py` | What she remembers: people, plans, past talk, and which of it helps right now. |
| `model_keeper.py` | Who may stay in the memory: the voices, the careful listener, the quick brain. |
| `tastes.py` | What you play and watch, so that she knows your taste after a while. |
| `mistakes.py` | Notes what went wrong. Only with `"memory": "all"`, Claude makes at most three short lessons of it once in the evening. |
| `routines.py` | Things you taught her once and she repeats without any AI call. |
| `routine_recorder.py` | Watch me once: you do a job, she notes what you pressed, opened and wrote, and it becomes a routine she repeats without any AI call. |
| `watch.py` | "Tell me when...": waits for something on this Mac and says so, once. |
| `followers.py` | Who came and who went on your own Instagram: two lists compared. |

## Hands and eyes: the lowest level

| File | What it is for |
|---|---|
| `actions.py` | Fast Mac actions, done without any AI call. instant.py turns a sentence into Steps; run() does one Step and says honestly what happened. |
| `computer.py` | Her eyes and hands at the lowest level: pictures of the main screen, the pointer and the keyboard. |
| `ax_tree.py` | Read the real controls of the app in front through macOS Accessibility (like VoiceOver does). |
| `ax_watch.py` | What an action changed, and the moment it did. |
| `search_field.py` | A search field or an address bar asked for as a KIND of control, and why something was not found. |
| `insert_text.py` | Text into the field that has the keyboard, by the quickest way that really works there, and read back every time. |
| `keyboards.py` | The keyboards of this Mac: which key makes which letter, and switching between Arabic and English like a person does. |
| `takeover.py` | Notices when you use the mouse or keyboard, so her hands let go at once. |
| `input_clashes.py` | Counts, and only counts: do two of her programs ever use the mouse or keyboard at the same moment? |
| `window_moves.py` | How she carries a window: the same few sums for the window (actions.py moves it) and for her hands (face_reach.py), so they stay together. |
| `open_app_wait.py` | Follows an app that needs its time, until it is really there. |
| `open_app_failed.py` | Why an app did not start. Only looked at after it really failed. |
| `virtual_display.py` | Her own screen: a private virtual display where she works while you keep using your Mac. |
| `ocr.py` | Read every piece of text on screen with macOS's own text recognition (Vision), Arabic included. |
| `window_picture.py` | A picture of the window in front for sentences that are about what is on the screen. |

## Hands and eyes: whole jobs on top of it

| File | What it is for |
|---|---|
| `search_in_app.py` | From "search for this in that app" to words that surely stand in the field and results that surely came, without a thought of Claude in between. |
| `search_stats.py` | One search on the screen, in numbers. |
| `window_text.py` | What is on the screen, in words, read before she has to look. It goes to Claude along with the sentence: more of it when the sentence is about the screen, a short excerpt with the others. |
| `aim.py` | What she aims with. |
| `checking.py` | While she looks whether something worked: her face says so, once it takes long enough to be seen, and the time counts (facts.jsonl: check). |
| `check_done.py` | Proof that something is really done: cheap looks at the Mac itself, no AI and no picture. |
| `button_numbers.py` | Numbers on the buttons: "show numbers", then "click 7". |
| `chat.py` | One person's chat in one step, with the words written in its box. |
| `forms.py` | Forms: every question of a page, a PDF or a window with what it says now, all answers in one go, each one read back. |
| `games.py` | Playing: one turn on a board, keys held down, and a small fast loop that reacts without the mind. |
| `player.py` | One remote control for whatever is playing: a video in the browser, or a player app. |
| `music.py` | Music without thinking: a song she chooses, another one than this, one by name. |
| `spotify.py` | Plays what was asked for in Spotify, in one step. |
| `spotify_screen.py` | Spotify by eye: when its window is open but gives her nothing to read, she looks at the search page as you do, finds the right row and clicks play there. |
| `direct_actions.py` | Whole jobs in one step, without looking and clicking: a YouTube video, the right web page, a note. |
| `maclife.py` | Your day and your Mac: calendar, reminders, contacts, music, Shortcuts, files, weather, and "this". |

## Tools offered to Claude (MCP)

| File | What it is for |
|---|---|
| `mac_mcp.py` * | Her tools: what the mind can see and do on this Mac, offered to Claude Code as an MCP server. |
| `life_tools.py` | The tools for your day and your Mac: routines, "tell me when", calendar, contacts, music, files, "this". |
| `ability_tools.py` | What she can do beyond pointing and typing: know-how when she needs it, downloads, installs, players, games. |
| `media_tools.py` | Tools for keeping things in sight, turning video into text, your taste, and who follows you. |
| `app_choice.py` | Which app or site is best for a job on this Mac: what is installed, what is free, how she drives it, and what comes next if it fails. |
| `app_catalog.py` | An app you named that is not on your Mac: which one it is, and where its maker gives it out. |
| `downloader.py` | Downloads that go on by themselves: started by a tool, done by a small process of their own. |
| `media_text.py` | Turns a video or a recording into text on this Mac: the subtitles its maker wrote when there are some, else by listening. |
| `self_tools.py` | The tools for herself: memory, rules, reminders, voice and look, background jobs. |
| `draw_tools.py` | The tools for drawing: the pencil in any app, Krita, marks and a brush on the see-through layer, whole pictures, handwriting. |

## Drawing, pictures, film

| File | What it is for |
|---|---|
| `artist.py` | How a painter gets from a picture in the head to the canvas: big soft shapes first, then the forms, then edges, eyes and light. |
| `sketch.py` | Lines for the pencil: smooth curves, SVG paths and hatching, as plain points in screenshot pixels. |
| `handwriting.py` | Her handwriting: words set in a pen font, each letter split along its own middle line into the strokes a hand would make, in the order it would make them (Arabic from the right, dots after the word). |
| `live_brush.py` | Her brush touches the screen while she is still thinking of the next stroke. |
| `krita_painting.py` | Painting in Krita with its own brushes: her strokes go to the small add-on (krita_addon) that paints them while you watch. |
| `pictures.py` | Pictures made on this Mac from a description (FLUX.2 klein), in a program of their own: nothing is loaded until one is asked for. |
| `picture_run.py` * | Runs the picture maker (with its own Python) in small steps. |
| `film.py` | Small films on this Mac: scenes with pictures or clips, her voice, moving shots, captions and music, put together into one file. |

## Her face (own process)

| File | What it is for |
|---|---|
| `overlay.py` * | Her face on the screen (run as its own process): the orb, words, drawings, typing bar, cards and menu. |
| `overlay_client.py` | The way to her face. |
| `orb.py` | The voice orb: a sphere of fine contour lines whose shape, motion and light say what she is doing. |
| `face.py` | Her face as one thing: body, words and marks, told what happens and stepped by a clock. |
| `face_body.py` | Her body on screen: the orb, its light, where it is, and the small satellites that stand for jobs. |
| `face_bones.py` | The bones of her arms and hands: from a few numbers (where, which way, how far each finger is out) to round cones in space. |
| `face_brush.py` | A real brush on the see-through layer over your screen: strokes with changing width, bristles, grain and soft edges. |
| `face_cards.py` | Small cards near the orb: notes about problems and background jobs. |
| `face_controls.py` | What can be pressed: the typing bar and the settings menu. |
| `face_flesh.py` | The substance of her arms and hands: one soft solid body, drawn by the graphics chip. |
| `face_hands.py` | Her hands. |
| `face_marks.py` | Things she draws on the screen: teaching marks (circle, arrow, box, note), click ripples, her pointer. |
| `face_menu.py` | Her menu, from a right-click on her: a slim sheet of glass with one line per thing. |
| `face_motion.py` | Motion for her face: springs that can be redirected at any moment, and small easing helpers. |
| `face_connections.py` | The card with which she connects something (connections.py says what): one thing with one clear button, or the list of everything with its real state. |
| `face_notes.py` | A short word in writing that comes out of the orb. |
| `face_pins.py` | What you want to keep in sight: a note or a picture that stays on the screen, on every Space, until you close it. |
| `face_reach.py` | Where her hands go when they really do something on the screen: writing and painting with a brush, holding a window, carrying it. |
| `face_stage.py` | The see-through windows her face is drawn in: one per display, layers only, every click passes through. |
| `face_crew.py` | The talk between Orbit and Claude Code while they work together, so you can follow it: a small chat beside her orb. |
| `face_text.py` | Words on screen: they arrive in step with a voice, and a word that is shown never moves again. |
| `face_words.py` | The words beside her: yours while you talk (quiet), then hers in step with her voice. |

## Numbers and reports

| File | What it is for |
|---|---|
| `facts.py` | What really happens while you use her, in numbers: first word, tasks, mistakes, GPU and memory of her own parts. |
| `timeline.py` * | The last things you asked for, one after the other, with what each of them did and how long every part took. |
| `report.py` * | One page about how fast she is on this Mac and what takes the time: numbers only, never a word you said, and nothing is sent anywhere. |
| `aftercare.py` * | When she closes she reads her own log and writes down what went wrong while you really used her: slow answers and where the time went, cutting herself off, things that broke, wishes you had to repeat. |

## Folders

| Folder | What is in it |
|---|---|
| `abilities/` | Know-how per kind of app, read when a job needs it |
| `app/` | Builds Orbit.app and the setup window |
| `bin/` | Small helpers for the command line |
| `docs/` | This page, the guide, how she works, setup, privacy and safety, performance and limits, pictures |
| `krita_addon/` | The add-on that paints in Krita |
| `licenses/` | Licences of what comes with Orbit |
| `native/` | The Swift helpers: microphone, live words, screen, chat |
| `voices/` | The voice samples |
