<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/hero-dark.webp">
  <img src="docs/hero-light.webp" width="100%" alt="Orbit. Talk to your Mac. Orbit gets it done. The orb listens, works and answers, first in English and then in Arabic.">
</picture>

**Orbit is a voice assistant for macOS that does the work, not only the talking.** Say what you want in English or Arabic, and Orbit does it in your own apps: it opens and arranges them, clicks, types, fills in forms, plays your music, prepares messages, finds things on the web, draws, and looks after longer jobs while you carry on. You can say several things in one sentence, interrupt, change your mind halfway through, or simply chat.

Listening and speaking happen on your Mac. The thinking is done by Claude, through your own account. Inspired by Skydive, but with a voice of its own.

**Play a song or a video and keep talking.** Orbit takes the sound your Mac is playing out of the microphone, so it listens to you and not to YouTube.

مساعدة صوتية تعيش في جهازك، تسولف معك وتنجز لك.


**[Install Orbit](#install)** · free, for Macs with an M chip and macOS 26 or later

[Try saying](#try-saying) · [New](#new-since-version-030) · [What Orbit can do](#what-orbit-can-do) · [How it works](#how-it-works) · [Memory](#what-orbit-remembers) · [Menu and keys](#menu-and-keys) · [With Claude Code](#working-with-claude-code) · [Install](#install) · [How setup works](#how-setup-works) · [Fixes](#when-something-goes-wrong) · [Known problems](#known-problems) · [Quick answers](#quick-answers) · [Numbers](#numbers) · [Privacy and safety](#privacy-and-safety) · [When it asks first](#when-it-asks-first) · [Settings](#settings) · [Taking part](#taking-part)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" width="100%" alt="Less than 1 ms to understand a simple command, 0.2 s to the first sound of the voice, 0.9 s to the first reaction and 1.1 s until a typical request is done. Everyday orders done without Claude: 98%. Real requests done right: 146 of 149.">
</picture>

<sub>Measured in tests on one Mac with an M4 Pro, with pretend apps and without a microphone. [What was measured, and what was not](#numbers)</sub>

> [!NOTE]
> **Beta.** Orbit uses your real mouse and keyboard, so stay nearby while it works.
>
> **A note from me:** I'm sorry if Orbit sometimes lags or you run into problems. [These fixes](#when-something-goes-wrong) solve most of them, and [this list](#known-problems) says what I already know about. And sorry if the Arabic voice sounds a bit funny: I looked everywhere, and I think it's the best free one there is. 👍

## Try saying

**Instant.** Simple commands run straight away, without asking Claude.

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
| "Wave goodbye" | «لوحي» | Two hands grow out of the orb, and it waves |

<details>
<summary><b>Everything it does straight away: 34 kinds of orders</b></summary>

Each of them in many wordings, in English and Arabic, and several in one sentence.

| Area | Commands |
|---|---|
| **Apps** | Open, quit, reopen or hide an app; open a site or a folder; search inside some apps; clear the desktop |
| **Windows** | Move left or right, two side by side or swapped, resize, minimize, full screen, close |
| **Browser** | New, close, next, last and reopened tabs; close or show the tab of one site; duplicate a tab; a private window; bookmark or print; back, forward, reload |
| **On the page** | Scroll, zoom, find a word, click something by its name, right-click or double-click where the pointer is, show numbers and click one, point at something |
| **Text and keys** | Type what you say, press a key, copy, cut, paste (also without its looks), undo, redo, save, select all |
| **Sound and screen** | Volume, mute, brightness, dark or light mode, screenshot, lock the screen, turn the screen off, put the Mac to sleep, now or in a while, or keep it awake |
| **Music and video** | Play, pause, next, previous; a song by name, one Orbit picks, or "another one", on Spotify or, without it, on YouTube; a video by name; skip ahead or back in a video, its speed, subtitles, skip the intro; shuffle, one song over and over |
| **Little things** | Weather, timers, a stopwatch and reminders, sums and conversions, what song is on and how much of it is left, free space and memory, which apps are open and what takes the most memory, Wi-Fi, what is on the clipboard, your next meeting, a phone number |
| **Notes and files** | Write a note, add to a list, read it back; find or open a file by its name |
| **Small questions** | Time, also in another city, date, how many days until a day, battery |
| **System Settings** | Opens the page you name |
| **Orbit** | Check the setup and connect things, undo what it just did, wave and other gestures |

</details>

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

## New since version 0.3.0

Everything here came after the last release:

- **More without Claude.** *"Put Safari and Notes side by side."* *"Find the word price on this page."* *"What time is it in Tokyo?"* *"What is eating my memory?"* *"Keep my Mac awake for an hour."* All of these are done at once.
- **Notes and files, too.** *"Make a note: buy milk and eggs"*, *"add socks to my packing list"*, *"open my resume"*. They also work without internet.
- **A new quick brain.** With the harder set of 330 sentences, it brought 248 to the right end instead of 236, and 3 to a wrong one instead of 4. [Numbers](#numbers)
- **Searching inside an app.** *"Search for a good movie in Stremio."* Orbit looks for the real search field, and types only when that field has the keyboard.
- **Your words go where you meant them.** If another app jumps to the front while Orbit types, the text goes to the right app or nowhere.
- **"Yes, but" is understood better.** *"No, the other way"*, *"this one too"* and *"undo that"* are about the last thing that happened.
- **It asks before more things:** deleting for good, giving somebody rights, publishing, emptying a database, throwing away unsaved code. And while it works for you, it leaves every password field to you. [The whole list](#when-it-asks-first)
- **It says why.** If an app doesn't start, you hear whether it was moved, is damaged, is too new for your Mac or crashed. "Not found" and "the app didn't answer" are no longer the same answer.
- **"Stop" is heard in more places,** also in games and while an app is closing.
- **It needs less memory,** and reading the screen again and again no longer fills it up. [Numbers](#numbers)
- **Better ears for Macs with 12 to 18 GB.** With 12 GB the big listener is new. With 16 and 18 GB the small one only steps in while memory is critical, and Orbit tells you. This is calculated and simulated, not tried on such a Mac.
- **Safer updates.** Setup closes the old Orbit properly, copies what is yours first, and looks at every part at the end.

I tested most of this with pretend apps. In your own apps it can still surprise both of us.

## What Orbit can do

| Area | What it covers |
|---|---|
| **Conversation** | Shows your words live and answers out loud. Tells your voice from the music or video your Mac is playing. Tells a pause from a finished sentence, stops when you talk over it, takes corrections while it works, and interprets between two people. |
| **Your Mac** | Opens, moves and closes apps and windows, several in one sentence. Reads real buttons and fields, then clicks, types and scrolls. You choose the pace: careful, normal or fast. |
| **Everyday life** | Calendar, Reminders, Contacts, Notes and weather. Spoken reminders, and "tell me when…" for pages, files and apps. |
| **Writing and messages** | Rewrites or translates the text you selected, fills in long forms, prepares WhatsApp and Discord messages, records voice messages. |
| **Research and files** | Searches the web, finds and downloads files, installs apps that macOS trusts, turns recordings into text. |
| **Music, video and games** | Plays YouTube and Spotify, controls what is playing, remembers your taste, plays board, card and puzzle games. |
| **Its own hands** | Waves, claps, points at things, gives a thumbs up, makes a heart, dances, counts on its fingers, holds a window, and makes up new moves. They appear when you ask, and when it meets you for the first time. |
| **Drawing and making** | Marks and handwriting on top of your screen, pencil drawings, painting in Krita, short videos with voice and captions. |
| **Memory and routines** | Remembers what you ask it to, and the names of the people in your life. Forgets when you say so. Learns routines you describe or demonstrate. |
| **Calls and screen sharing** | The orb is left out of what you share, unless you turn on *Unhide on screen share* in the menu. With a free sound cable, the others can hear Orbit too. |
| **Looks after itself** | Checks what is connected, says what is missing, goes on with an unfinished task after a restart, and frees memory when it rests. |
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

**It also knows how to do things well.** 20 built-in guides help with browsing, documents, downloads, drawing, files, forms, games, images and PDFs, mail and chat, game mods, music, notes, research with sources, System Settings, social media, code, hard questions, videos, films and writing.

### What the orb tells you

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/states-dark.png">
  <img src="docs/states-light.png" width="100%" alt="The orb when Orbit is ready, listening, thinking, working, speaking, muted, and when there is a problem">
</picture>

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
    Memory[("Memory<br/>on your Mac")] <--> Claude
    Claude --> Hands["Orbit works in your apps<br/>opens, clicks, types, reads"]
    Claude --> Jobs["Longer jobs<br/>in the background"]
    Do --> Check["Looks whether it worked"]
    Hands --> Check
    Jobs --> Check
    Check --> Answer(["Orbit answers, aloud and in writing"])
```

1. **It listens.** Your words appear on the screen while you talk, in both languages. What your Mac itself is playing is taken out first. When it isn't sure what you said, a second, more careful listener hears the same sentence. If the two heard something different, the one that heard you well counts, or Orbit asks: *"Did you say close Google?"*
2. **It waits for you to finish.** A pause to think is not the end of a sentence, so it doesn't jump in.
3. **It decides who does it.** The quickest part that is sure takes it, and nothing is done by half:
   - **Simple orders** happen straight away on your Mac, in under a millisecond of thinking.
   - **Simple orders in your own words** can be understood by the quick brain, a small AI on your Mac. It never acts by itself: it only says which order it thinks you mean, and that is checked against what you really said.
   - **Everything else**, and everything that is unclear, goes to Claude.
4. **It works.** Claude uses Orbit's 89 tools in the apps you already have, with the pointer and keyboard you can see. Touch the mouse, and it lets go.
5. **It checks.** After opening, moving, playing or typing something, it looks whether that really happened, and says so if it didn't. For a few things there is nothing to look at, like scrolling, zooming or pressing a key; then it doesn't claim more than it knows.
6. **It answers.** It starts speaking while the rest of the answer is still being written. You can cut in at any time.

> [!NOTE]
> **The quick brain comes with the download,** unless your Mac has less than 8 GB of memory. It turns orders in your own words into commands on your Mac, also without internet. It answers in less than a tenth of a second and needs about 1 GB of memory, for moments 1.3. The numbers for real requests and simple orders [below](#numbers) were measured without it.

| On your Mac | At Claude, through your account |
|---|---|
| Listening, and turning speech into words | Understanding everything that isn't a simple order |
| Both voices | Planning the steps of a task |
| Simple orders | Writing texts and answers |
| Memory, settings and reminders | Looking at your screen: its text, and a small picture when it changed |
| Moving the pointer, typing, opening apps | |

### One sentence, from start to finish

Say *"Open Safari, and tell me what this page is about."*

| When | What happens |
|---|---|
| You start to speak | The orb shows that it listens. Your words appear while you talk. In the same moment Orbit looks which app is in front |
| You stop | It listens to the melody of your voice: is that an end, or are you only thinking? It checks after 0.2, 0.35, 0.5 and 0.75 seconds of silence |
| At once | "Open Safari" is a simple order. It is done on your Mac, without Claude |
| Side by side | The rest needs thinking, so it goes to Claude, together with what is in front of you |
| Within about a second | If Claude needs longer, Orbit nods, or says a word, so you know it heard you |
| While Claude still writes | The first finished sentence is spoken already, about a quarter of a second after it is there |
| Afterwards | It looks whether Safari is really open, and is ready for the next thing |

### The parts, one by one

<details>
<summary><b>Hearing:</b> how it tells you from everything else</summary>

- **Only what comes from the room.** macOS takes out what your Mac itself plays: music, videos and Orbit's own voice.
- **Is that a person?** A small detector listens for speech, not for loudness. So you can speak quietly, and a door that slams is no order.
- **Two listeners.** The first one writes along live, in English and Arabic at the same time. When it is unsure, the second, more careful one hears the same sentence again.
- **Names.** It knows the names of your apps and your people, and puts them right when they were heard wrong.
- **Is it for Orbit?** "Mm-hm", talk with somebody else, or a word in a film is left alone. In quiet mode it needs its name.

</details>

<details>
<summary><b>Understanding:</b> who does what, and why some things are instant</summary>

1. **The rules.** Simple orders in English and Arabic, in many wordings, understood in under a millisecond. They only take a sentence they understand completely. A wrong quick action is worse than a slower right one.
2. **The quick brain.** It gets what the rules didn't know, and has about a third of a second. It can only name orders from a fixed list. Every app and name in its answer must really stand in your sentence, and the rules then read it again. What doesn't pass goes to Claude.
3. **Claude.** Everything else: questions, texts, plans, and anything on your screen.

Several wishes in one sentence are taken apart. What is clear is done at once, things that don't disturb each other run side by side, and only the rest goes to Claude. If the quick brain gets the same kind of order wrong twice, Claude does that kind until you open Orbit again.

</details>

<details>
<summary><b>Seeing:</b> how it knows what is on your screen</summary>

- **Real buttons.** It reads the buttons, links and fields the way VoiceOver does, with their exact names and places. So it doesn't have to guess from a picture.
- **Text in pictures.** Videos, games, PDFs and remote desktops are read with macOS's own text recognition, on your Mac.
- **A small picture.** When a sentence goes to Claude and your screen looks different from last time, a small picture of it goes along. That is how it can answer "what is this?" without a detour. The picture is never saved by Orbit. `"eyes": false` in `settings.json` switches it off; then Claude gets a picture only when a task needs one.
- **Never an old place.** A spot on the screen counts only while the screen still is what Orbit saw. If it changed, it looks again before it clicks.

</details>

<details>
<summary><b>Working:</b> clicking, typing and checking</summary>

- **The surest way first.** The app's own commands, then its real buttons, then pointer and keys.
- **Typing.** The words go into the field in one go and are read back. If an app ignores that, Orbit pastes, and puts your clipboard back as it was. Only where nothing else works it types letter by letter.
- **Checking.** Is the app open, the window there, the text in the field, the song playing? If not, it says so. If it can't tell, it says that too.
- **Your hands come first.** When you touch the mouse or the keyboard while it works, it lets go. It only notices *that* you did, never which key.
- **Big tasks** show their plan on a small card and tick it off. Longer ones can run in the background while you talk about something else.

</details>

<details>
<summary><b>Speaking:</b> why it answers so soon</summary>

- **Sentence by sentence.** It doesn't wait for the whole answer. Each sentence is spoken as soon as it is written, and the next one is made meanwhile.
- **Two voices,** English and a Saudi Arabic one, both made on your Mac.
- **You can cut in.** After about half a second of your voice it stops. If it was only a noise or an "mm-hm", it goes on.
- **It fits the moment.** Late in the evening it is softer. With the voice off, it writes.

</details>

<details>
<summary><b>Remembering and learning</b></summary>

- **Memory** is searched by words and by meaning, in both languages, on your Mac. Only what fits your sentence goes to Claude.
- **Habits.** If you ask for the same two things one after the other three times, Orbit may offer the second one. It never does it by itself.
- **Mistakes.** It notes when you had to correct or repeat something. Once a day, one small request to Claude turns that into at most three short lessons about how it works. A lesson can never give it more freedom: anything about sending, paying, deleting or not asking is thrown away.
- **Routines** you teach it are repeated without Claude. A step that sends, buys or deletes still asks.

</details>

<details>
<summary><b>Staying light:</b> memory, heat and battery</summary>

- **When nobody talks, it rests:** no graphics chip, and next to no processor.
- **It gives memory back.** After half an hour without talk, the voice and the quick brain leave the memory; on a full Mac sooner. They come back when you start to speak.
- **When your Mac is full,** the part you will miss least goes first, and never one that is in use.
- **It tells you once** when your Mac is hot, or low on memory, battery or space.

</details>

<details>
<summary><b>When something goes wrong:</b> no internet, a crash, a restart</summary>

- **No internet:** it says so once. Simple orders, both voices and a bit of talk go on. When the connection is back, it tells you.
- **Separate programs.** Voice, listener, quick brain and the orb each run on their own. If one stops, the others go on and it is started again.
- **An unfinished task** is written down step by step. After a crash or a restart Orbit knows how far it got, for 24 hours.
- **Reminders** leave the list only when it has really told you.

</details>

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

## What Orbit remembers

Setup makes the memory for you, empty and on your own Mac. Every person's Orbit has its own.

| You say | What happens |
|---|---|
| "Remember that I park on level 3" | It is saved, and Orbit still knows it tomorrow |
| "My brother is Fahad" | The names of the people in your life are kept |
| "Where do I park?" | Orbit answers from its memory, whichever of the two languages you saved it in |
| "From now on, keep your answers short" | A standing wish, followed every time |
| "Call me Sam" | Your name |
| "Watch how I do this" | A routine it can repeat |
| "Remind me every Sunday at 9" | Kept until it has really told you, also after a restart |
| "Forget that" | It is removed |

**Everything it keeps, and for how long.** All of it is in `~/.orbit`, a folder only your own account can open.

| What | Saved when | Kept |
|---|---|---|
| Facts you asked it to remember, and your people | You say so, or name someone in your life | Until you say "forget that" |
| Standing wishes | You say "from now on" | Until you change them |
| Your name, settings, look and pace | You choose them | Until you change them |
| Routines | You teach one | Until you remove it |
| Reminders, and "tell me when…" | You ask | Until they are done or cancelled |
| Pinned cards | You pin one | Until you close it |
| Your taste in music and videos | You play something for a while. Private windows are left out | 400 days. Say "forget my taste" or ask it to stop keeping it |
| The recent conversation | You talk | Used for 12 hours, so it can pick up where you stopped. The next conversation replaces it |
| An unfinished task | A task is running | 24 hours |
| Short requests, to learn what you usually want next | A request was carried out | The last 400, in `habits.json` |
| Moments that went wrong, to do better | You correct or repeat something | Until its next evening review, 60 at most, in `slips.jsonl`. A few short lessons about how it works stay |
| Its log, with what it heard | Always, to find mistakes | Two weeks, then the Trash; the last five sessions always stay. Logs from before this rule stay until you put `"old_logs": true` in `~/.orbit/settings.json` |
| What Orbit and Claude Code say to each other | They work together | Until you delete `crew.jsonl` |
| Bigger jobs: what you asked for and what came out | You start one | Until you delete the `jobs` folder |
| Speed, memory and tokens, in numbers. Never your words | Always | The newest ones, in `facts.jsonl` and `tokens.jsonl` |
| What was protected: when, what kind of thing, whether it asked, your answer and what came of it. Never your words, a text, a name or an address | Something is sent, paid for, deleted or run | The newest 900 to 1,800, in `guarded.jsonl`, for your eyes only. Read it with `.venv/bin/python -I guarded.py`. `"guard_list": false` in `settings.json` switches it off |
| Your last yes to installing an app, in your words | You ask for an app, or agree to one | Until the next one, or until you say no, in `may_install` |
| The piece of your screen its hands held up last | You ask it to hold a window | Until it holds the next one, in `held.png` |
| Small notes about how it works: which app you like for what, where your sites are, names it should listen for, tools that failed, texts it typed for Claude Code (only a fingerprint of them) | While you use it | Until you delete them: `tools.json`, `places.json`, `names.txt`, `faults.log`, `to_claude.json` |
| A copy of what is yours: settings, memory, notes, routines, reminders | Setup finds an Orbit from before | The newest three, in `backups`. Something you told Orbit to forget can still be in an older copy; delete the folder if you mind |
| Your name once more, and a settings file that could not be read | You tell your name; somebody made a mistake in the file | Until you delete them: `person.json`, `settings.broken-…` |
| How setup and its last sessions went, in numbers and fixed words. Not what you said | Setup runs; Orbit closes | `updates.log` until you delete it, `aftercare.jsonl` for the last 60 sessions |
| Pictures and drawings it made | You ask for one | Until you delete them, in Pictures/Orbit |
| Sound of sentences it wasn't sure about | Only if you put `"keep_clips": true` in the settings | 14 days, 300 at most, in `replay/clips` |

- **Claude Code keeps its own record.** Orbit thinks through Claude Code, and that saves its conversations on your Mac, in `~/.claude/projects`, as it does for everything you do with it. Orbit doesn't clear them.
- **Your conversations are not its memory.** What you say in passing is not turned into facts about you. If you ask another day, Orbit says that it doesn't know, and offers to save it.
- **You can read and change it.** What it remembers is a plain text file, `~/.orbit/learned.md`. To clear anything else, quit Orbit and delete its file.
- **Not for secrets.** Orbit is made to refuse passwords, codes and card numbers.
- **Claude reads what it needs.** When Orbit thinks, the parts of its memory that help go to Claude through your own account. They go to no one else.
- **It can live in Obsidian.** See below.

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

**Pace.** How fast Orbit moves the pointer and goes from step to step. With Careful it also types letter by letter, so you can follow; otherwise text appears at once. Choose it in Orbit's menu, or say *"work carefully"*.

| Pace | For | A long pointer move |
|---|---|---:|
| Careful | Watching every step, with time to say "stop" | 0.32 s, and 0.6 s of waiting before each step |
| Normal | Every day | 0.20 s |
| Fast | When you know what it does | 0.15 s |

## Menu and keys

**Right-click the orb** (or Control-click it) for its menu. One click turns its voice off or on, a double-click opens a line to type in, and you can drag it anywhere. The small stars in the menu bar open a second menu with most of the same choices, and with **Open at Login**. The three dots beside the line to type in open it too.

| Menu | What it does |
|---|---|
| Stop | Stops what it is doing. Only there while it works |
| Type | Write to Orbit instead of talking |
| Voice | Off: it writes its answers and stays quiet |
| Listening | Off: the microphone is off, and Orbit goes on with its work |
| Quiet mode (movies) | It only answers when you say "Orbit" |
| Words on screen | Shows or hides the text beside the orb |
| Small sounds | The little sounds it makes |
| Unhide on screen share | Lets others see the orb. Off again at every start |
| Think deeper | Slower, for harder questions |
| Model | Claude Sonnet, which is quicker, or Opus |
| Pace | Careful, normal or fast |
| Clear pins | Removes the cards you pinned |
| Check my setup | Shows what is connected, and connects what is missing |
| Back to the top, Quit Orbit | Sends the orb home, or closes Orbit |

| Key | What it does |
|---|---|
| Hold <kbd>Right ⌥</kbd> | Talk while you hold it |
| <kbd>Left ⌥</kbd> <kbd>Space</kbd> | Type instead of talking |
| <kbd>Esc</kbd> <kbd>Esc</kbd> | Stop |

**Languages.** Orbit understands English and Arabic at any time. Say *"speak Arabic"* or *"تكلمي إنجليزي"* to choose the one it answers in; it stays with that until you ask for the other.

## Install

**With a window, no Terminal:**

1. Download **Install-Orbit.zip** from [Releases](https://github.com/decaf7/orbit/releases) and open it, then open **Install Orbit**.
   Or choose **Code > Download ZIP** at the top of this page: in the folder you get, open the first item, **1. Install Orbit**.
2. The first time, macOS says it can't check the app, because it isn't registered with Apple. Go to System Settings > Privacy & Security, scroll down, and choose **Open Anyway**.
3. The window does the rest:

| Page | What it is for |
|---|---|
| A quick look | Checks your Mac, and whether Claude Code is there and signed in. What is missing is installed for you. |
| What would you like? | Arabic voice, memory in Obsidian, working with Claude Code, voice messages, pictures. It shows how much there is to download. |
| Setting up | Every step with its time, and how much has arrived, like "3.1 of about 9.3 GB". You can use your Mac meanwhile. **Stop** asks first, and what is finished stays. |
| Sign in to Claude | Only if no account is signed in. It opens Claude Code's own sign-in in Terminal, and the window goes on when you're done. Or go on without Claude. |
| I'm ready | Three things to say first, what to allow in Orbit's list, and anything that was left out. Then it opens Orbit, and the setup window moves itself to the Trash, also when you only close it. If something was left out, it stays, so you can try again. macOS may ask whether it may use the folder it lies in. |

If something is in the way, like no internet, too little space or an Orbit that is still open, the window says which, and has the button that helps. **Try again** goes on where it stopped, with the same choices, also after you closed the window.

It runs the same `setup.sh` as the way through Terminal, and puts Orbit's code in `~/.orbit-app`.

**Or from Terminal:**

```sh
git clone https://github.com/decaf7/orbit && ./orbit/setup.sh
```

Setup asks its questions first, then works on its own and opens Orbit when it is ready:

```text
  Orbit
  Talk to your Mac. Orbit gets it done.

  ✓ macOS 27.3 on Apple M4 Pro
  ✓ Python
  ✓ Claude Code, signed in
  ✓ Voice messages
  ✓ Python packages
  ✓ Sound and video tool (ffmpeg)
  ✓ Microphone and speech helpers
  ✓ Voices and speech models
  ✓ Orbit app

  Orbit is ready. From now on, open it like any app.
```

**Your Mac:** any Mac with an M chip, from the first M1 on, with macOS 26 or later and 15 GB of free space (12 GB without the Arabic voice). Everything of Orbit together takes about 7 GB of memory while you talk, so 24 GB leaves plenty for your other apps and 16 GB should be enough. With 12, 16 or 18 GB setup brings a second, smaller listener. It only listens while macOS says that memory is critical, and Orbit tells you. With 8 GB it is the only one, and the quick brain is a smaller one, too. By my calculation, Orbit and macOS together fill an 8 GB Mac completely, so expect it to be slow there. So far Orbit has only been tested on an M4 Pro with 24 GB; for the others I calculated it. If you try it on another Mac, please tell me how it goes.

**Your Claude account:** for the full Orbit, a paid Claude plan that includes [Claude Code](https://claude.com/claude-code), or a Claude Console account with credit. Claude is Orbit's brain: it understands what you ask, decides what to do and writes the answers. Orbit itself is free, and its ears, voice and hands run on your Mac. [Without an account](#without-a-claude-account) Orbit still installs, opens and does a good part of it.

### How setup works

The window and `./setup.sh` do the same, in this order. You answer everything at the beginning; after that you can leave it alone.

| Step | What happens | Where it goes |
|---|---|---|
| 1. A look | Chip, macOS and free space. If another setup is running, it stops here and says so. If Orbit is open, it asks whether it may close it | Nothing is changed yet |
| 2. Python | Orbit's own copy, 0.1 GB. Your Mac's Python isn't touched | `~/.orbit/python` |
| | Only with an Orbit from before: what is yours (settings, memory, notes, routines) is copied first. The last three copies stay | `~/.orbit/backups` |
| 3. Claude Code | Only if it is missing: the official installer of Anthropic | Its own place, `~/.local/bin` |
| 4. The sound cable | For voice messages and calls. The only moment your Mac asks for its password, so it comes while you are still there | macOS's folder for sound drivers |
| 5. Orbit's parts | Python packages, the tool for sound and video, and the small microphone helpers | In Orbit's folder: `~/.orbit-app`, or the one you cloned |
| 6. Two engines | One for the voices, one for listening. Each has its own room, so a crash in one never takes the other along | `~/.orbit/tts-venv`, `~/.orbit/ears-venv` |
| 7. Voices and hearing | The models in the table below. The voices are made smaller on your Mac, then the big originals are deleted | `~/.orbit`, and the cache of Hugging Face |
| 8. A trial | The quick brain has to answer once. If it can't, the one before comes back | |
| 9. The app | It is made and signed on your Mac, for your folder | Applications |
| 10. What you chose | Pictures, Claude Code, Obsidian. If one of them fails, the rest is still ready, and you see what was left out | |
| 11. A last look | Is every part there, and does it answer? If not, it says which | `~/.orbit-app/setup.log` |

**What is downloaded:**

| Part | Download | What for |
|---|---:|---|
| English voice | 3.0 GB, 2.1 GB stay | Speaking |
| Careful listener | 2.6 GB, and 0.6 GB more on a Mac with 12, 16 or 18 GB of memory, which gets a small one too. 0.6 GB alone on a Mac with 8 GB | What the live listener is unsure of |
| Voice shape | 0.5 GB | Lets the voices sound like Orbit |
| Quick brain | 0.6 GB, or 0.3 GB for less than 12 GB of memory. None for less than 8 GB | Orders in your own words |
| Memory search | 0.2 GB | Finding by meaning, not only by word |
| Speech detector, end of sentence | under 0.1 GB | When you speak, and when you are finished |
| Arabic voice, if you want it | 2.1 GB | The Saudi voice |
| Picture maker, if you want it | 16 GB, 9 GB stay | Pictures from a description, and the painted faces, animals and things on your screen |

The live listener is part of macOS and needs no download from here.

**How it keeps you safe:**

- **Everything is checked.** Each model is fetched in exactly the version I tested. Its checksum must be right, or it isn't used.
- **It goes on where it stopped.** Finished parts stay, half finished downloads continue, damaged ones are fetched again. If the line breaks, the window tries twice more by itself.
- **New beside old.** In an update, a new voice or engine is made next to the old one and takes its place only when it is whole.
- **It stays in its places.** The folders in the table, Applications, and the shared cache. It changes no setting of your Mac. If you choose Claude Code, Obsidian or voice messages, it also adds Orbit to Claude Code's settings, a folder to your vault, or the sound driver.
- **It never replaces another Orbit.** If one from a different folder is in Applications, the new one goes into the Applications folder in your home folder.
- **No password for Orbit.** Only the sound driver needs your Mac's password, and macOS itself asks for it.

**The switches, for Terminal:**

| Command | What it does |
|---|---|
| `./setup.sh` | Sets up or updates everything |
| `./setup.sh --english` | Without the Arabic voice |
| `./setup.sh --arabic` | With the Arabic voice, also later |
| `./setup.sh --obsidian` | Memory and brain in Obsidian |
| `./setup.sh --voice-notes` | The sound cable for voice messages |
| `./setup.sh --claude` | Connects Claude Code |
| `./setup.sh --pictures` | The picture maker |
| `./run.sh` | Starts Orbit and shows what it is doing |
| `.venv/bin/python install.py --check` | Names each voice, model and engine that is missing, damaged or too old. Changes nothing |
| `.venv/bin/python update.py check` | Looks at everything once more, as setup does at its end |
| `.venv/bin/python install.py --back` | Brings the quick brain from before back |
| `./uninstall.sh` | Takes Orbit off your Mac, into the Trash |

### Without a Claude account

| Works | Needs Claude |
|---|---|
| Orders for apps, windows, music, sound, brightness and browser tabs, also in your own words; weather, timers and sums | Writing texts, messages and code |
| Notes, reminders, your calendar, finding a file by its name, and searching inside some apps |  |
| Your name, greetings, jokes and what Orbit can do, in English and Arabic | Reading your screen and working in apps and websites for you |
| A bit of conversation in English, through Apple's own small AI. It needs Apple Intelligence turned on | Real conversation in Arabic, and everything that has to be looked up |

The small AI can be wrong about facts. When something needs Claude, Orbit says so and shows a card to sign in.

**Everything else comes with setup:**

| What | Why | How it gets there |
|---|---|---|
| Python | Orbit is written in it | Always, in Orbit's own folder. Your Mac's own Python isn't touched |
| Microphone helpers and echo filter | Hearing you, also in a call | Already inside the setup window. From Terminal, setup builds them, which needs Apple's Command Line Tools; macOS opens its own installer if they are missing |
| Claude Code | The thinking | Setup installs it. You sign in with your own account |
| Python packages and ffmpeg | Screen, sound and video | Always, in Orbit's own folders |
| English voice, speech models, memory search | Talking, listening, remembering | Always |
| Quick brain | Orders in your own words, also offline | Always, unless the Mac has less than 8 GB of memory |
| Arabic voice | A natural Saudi voice | **You choose.** 2 GB more to download. Without it, Orbit speaks Arabic with the Mac's own simpler voice |
| Picture maker | New pictures from a description, and painting on your screen. Doodles, marks and handwriting work without it | **You choose.** 16 GB more to download, 9 GB stay |
| BlackHole | Voice messages in chat apps, and Orbit's voice in your calls | **You choose.** Setup installs it, and your Mac asks for its password |
| Obsidian | Orbit's memory and brain as notes you can read | **You choose** |
| Connection to Claude Code | [Working together](#working-with-claude-code) | **You choose** |

The download is about 8 GB, or 10 GB with the Arabic voice, and takes about 7.2 or 8.3 GB on your Mac. With 8 GB of memory it is about 2 GB less, with 12, 16 or 18 GB about half a GB more. If something stops, run `setup.sh` again and it continues. You can add what you left out at any time: `./setup.sh --arabic`, `--pictures`, `--obsidian`, `--voice-notes` or `--claude`.

**The first time Orbit opens:**

1. Choose your Claude account. If Claude Code is already signed in on your Mac, you see that account; if not, you sign in through Claude Code itself, or go on without. Orbit never sees your password.
2. A short page says how Orbit remembers.
3. macOS asks for the microphone. Everything else stands in Orbit's own list: what is ready, and what is missing. Nothing opens by itself. Click one, and exactly that page of System Settings opens; the list makes room and comes back with a check mark. It needs your screen, the keyboard, and control of your Mac. The last one has a different name in every macOS: **Accessibility** in macOS 26, **Device Control and Data Access** in 27.0 to 27.2, and **System & App Protection Override** from 27.3 on. In 27.3 macOS warns you in strong words before you allow it. That is fair: with it, Orbit can click and type everywhere, and that is how it works for you.
4. Orbit waves, says hello and asks your name. It is saved on your Mac, and Orbit calls you by it from then on. To change it, just say so.

**To update:** download the setup window again, or run `git pull` and `./setup.sh`. If Orbit is open, setup asks before it closes it. Only what changed is downloaded, and the old voice stays until the new one is whole.

**To remove it:** run `./uninstall.sh` in its folder (`~/.orbit-app`, or the one you cloned). If Orbit is open, it asks before it closes it. It shows you what goes and asks first. Then it asks whether Orbit should also forget you. Everything goes to the Trash, so you can still change your mind. The shared downloads stay in `~/.cache/huggingface`, because other programs may use them.

### Optional: voice messages in WhatsApp

Orbit can record a voice message in its own voice with the chat app's own microphone button. That needs a silent sound cable, so other people hear Orbit and not your room. Setup brings it along unless you switch it off, or you can add it at any time:

```sh
./setup.sh --voice-notes
```

This installs [BlackHole](https://existential.audio/blackhole/), a free sound driver, straight from its makers. A driver needs your Mac's password, so macOS asks for it once, right at the start of setup, and not later in the middle of the download. No web page opens. A restart shouldn't be needed; if Orbit still says the cable is missing, restart your Mac once. If you close that question, or nobody answers, setup goes on without it. For WhatsApp, link it with your phone first.

Then open a chat and say: *"Send a voice message that I'll be there in ten minutes."* Orbit records it, leaves it paused, and asks before sending. Without the cable, or in an app whose microphone button it can't find, it makes an audio file instead.

### Other extras

| For | You need |
|---|---|
| WhatsApp, Discord, Spotify, Krita | That app, and an account where it asks for one |
| Making pictures from a description | `./setup.sh --pictures` |

More help, and what has been tested so far: [docs/SETUP.md](docs/SETUP.md).

## When something goes wrong

**First, try this:** say *"check yourself"*, or choose *Check my setup* in the menu. The card shows what is missing, with a button to fix it. If that doesn't help, quit Orbit and open it again. That fixes most things, and Orbit keeps what you asked it to remember.

| What happens | What to do |
|---|---|
| Setup stops halfway | Choose **Try again**, or run `./setup.sh` again. It continues where it stopped. The details are in `setup.log`. |
| Orbit doesn't open, or closes at once | Run `./run.sh` in the Orbit folder. It says what is wrong. If you moved the folder, run `./setup.sh` again. |
| A card says something is missing | Press its button. For a permission, macOS opens the right list: turn Orbit on there. If it is already on, turn it off and on. If only Privacy & Security opens, the card names the list to look for. |
| Orbit doesn't hear you | Check Orbit under Privacy & Security > Microphone, and the input in Sound settings. Then open Orbit again. You can type to it meanwhile. |
| Orbit hears you wrong | Move closer, or use a headset. In a loud room, say "Orbit" first. If it asks "Did you say …?", just say yes or no. |
| Orbit asks too often before commands | Turn it off with `"ask_before_risky": false` in `settings.json`. It still asks before a button that pays. |
| No voice | Say or type "use your voice", and check the volume. After opening, or after a long rest, the first sentence can take a few seconds. |
| Friends in a call see Orbit but don't hear it | That needs the sound cable: `./setup.sh --voice-notes`. |
| The Arabic voice says a word strangely | Ask it to say that again. If you left the Arabic voice out, `./setup.sh --arabic` adds the better one. |
| Orbit clicks the wrong thing | Say "stop", or just take the mouse: Orbit lets go. Then say it with the exact name on the button. |
| Orbit is slow, or your Mac is | Close big apps. Bigger jobs also depend on your internet and on Claude. `.venv/bin/python timeline.py` in the Orbit folder shows where the time of your last wishes went, and `report.py` how fast it is in general. Both put a small text file on your Desktop, with numbers and without your words. |
| "This Mac can't look up website addresses" | The internet is there, but DNS isn't. Turn Wi-Fi off and on, or look at the DNS servers in System Settings, Wi-Fi, Details. |
| "No internet", or Claude doesn't answer | Check the connection and your Claude limit. If you are signed out, Orbit shows a card to sign in again. |
| Claude Code can't reach Orbit | Orbit must be open. Run `./setup.sh --claude`, then start a new Claude Code session. |
| Something is missing | `./setup.sh` looks at every part and gets what isn't there. `.venv/bin/python install.py --check` only names a voice, a model or an engine that is missing, damaged or too old. It doesn't look at the Python packages, the microphone helpers and the app; `.venv/bin/python update.py check` also looks at the app. |
| A newer quick brain is worse than the one before | Setup tries it and goes back by itself when it doesn't work. For some days the old one stays (0.3 to 0.6 GB): `.venv/bin/python install.py --back` in the Orbit folder brings it back. Then quit Orbit and open it again. |

Still broken? [Open an issue](https://github.com/decaf7/orbit/issues) with your Mac, your macOS version and what you said. Orbit's log is `~/.orbit/agent.log`. It contains your own words, so read it before you share any of it.

## Known problems

Orbit is a beta. These things can happen:

| Problem | What I know |
|---|---|
| **It can misunderstand you** | In my test with 149 real requests, 3 went wrong. For example, asked to write a birthday wish "here", it answered with the wish instead of typing it. |
| **Words that sound alike** | "Close" and "plus", or "close it" and «خلاص». Two listeners help, but not every time. |
| **Loud, long noise** | A noise that comes exactly when Orbit wants to speak can hold its answer back. This happened in 4 of 2,400 simulated conversations. Say it again. |
| **Other voices in the room** | A TV, a phone or another person can be taken for you. Only the sound of your own Mac is removed. |
| **Some tasks are slow** | Sending a chat message or circling something takes 8 to 10 seconds, and finding one exact web page took 17. |
| **The first sentence after a rest** | The voice goes to sleep when unused and needs 2 to 3 seconds to come back. |
| **The Arabic voice** | It sometimes says a word strangely. |
| **Apps and sites change** | After an update, Orbit may click the wrong thing or not find a button. Say "stop" and use the name on the button. |
| **Other Macs** | Everything was measured on one M4 Pro with 24 GB. This version has never run on a real Mac with 16 or 8 GB, nor on an M1. What I say about smaller Macs is calculated, or tried with pretended memory pressure on my big one. By my calculation, the voice needs about 1.3 seconds to begin on an M1, not 0.2, and longer when the Mac is hot. |
| **The setup window** | It is new. Its steps are tested, but nobody has set up a brand-new Mac with it yet. |
| **Updating from 0.3.0** | The new way to update was tested with pretend Orbits and pretend downloads. A real update from 0.3.0 has not been done yet. |
| **Not tried in a real call yet** | The new messages about being heard in calls were tested with a simulated call. |

## Quick answers

| Question | Answer |
|---|---|
| **What does it cost?** | Orbit is free. Claude is not: for the full Orbit you need a paid plan or credit, and what Orbit asks Claude counts towards your own limit. |
| **Does it work without internet?** | Orders, listening, both voices and a bit of conversation do. Everything that needs Claude, the web or streaming doesn't. |
| **Is my voice sent anywhere?** | No. It is turned into words on your Mac. The words go to Claude when the request needs it. |
| **Will it send things by itself?** | It is told to send only what you asked for, to say to whom first, and to check the name. Before it presses Send you have two seconds to say "stop". Voice messages always wait for your yes. |
| **Will it buy something or move money?** | It is told never to do that, and to leave that step to you. If it is about to press a button that says pay or buy, a window asks you first, always. |
| **Can it delete my files?** | When you ask. They go to the Trash, and a risky shell command opens a window first. |
| **Can others see it when I share my screen?** | Not unless you turn on *Unhide on screen share*. |
| **Does it slow down my Mac?** | It rests when nobody talks. While it talks, the voice needs about 2 GB of memory, for moments up to 2.8. On my 24 GB Mac, the voice, the listener and the quick brain together took 5.4 to 5.7 GB, for moments up to 7. The rest of Orbit adds about 1.4. |
| **Does it run on Intel Macs, Windows or iPhone?** | No, only on Macs with an M chip and macOS 26 or later. |
| **Which languages?** | English and Arabic, with a Saudi voice. |

"Told" means an instruction that Claude follows, not a lock. Stay nearby when it matters.

## Settings

Settings are in `~/.orbit/settings.json`. You can change most of them by asking Orbit or from its menu.

| Key | Values | Meaning |
|---|---|---|
| `model` | `"sonnet"`, `"opus"` | Which Claude model Orbit thinks with |
| `speed` | `"careful"`, `"balanced"`, `"fast"` | How fast Orbit works on your screen |
| `effort` | `"low"`, `"medium"` | How long it thinks. The menu calls it *Think deeper* |
| `silent` | `true`, `false` | Write instead of speaking |
| `obsidian` | `"auto"` or a path | Your Obsidian vault, if you use one |
| `ask_before_risky` | `true`, `false` | Ask before risky shell commands. On unless you turn it off |
| `eyes` | `true`, `false` | Send a small picture of the screen along when it changed. On unless you turn it off |
| `guard_list` | `true`, `false` | Keep the private list of protected actions. On unless you turn it off |
| `local_mind` | `true`, `false` | Use the quick brain. On unless you turn it off |
| `typing` | `"fast"`, `"normal"`, `"careful"` | How it types: all at once, or letter by letter |
| `open_at_login` | `true`, `false` | Only remembers what you chose under *Open at Login*. Changing it here changes nothing in macOS |
| `memory` | leave it out, or `"all"` | Normally Orbit keeps only what you tell it to remember, and names. With `"all"` it also keeps your talks and can search them. They stay on your Mac |
| `keep_clips` | `true`, `false` | Keep the sound of sentences it wasn't sure about, on your Mac only. Off unless you turn it on |

These are there too, but you rarely need to touch them:

| Key | Values | Meaning |
|---|---|---|
| `sounds` | `true`, `false` | *Small sounds* in the menu. On unless you turn it off |
| `ears_closed` | `true`, `false` | *Listening* is off. It stays off after a restart, until you turn it on again |
| `owner`, `owner_ar` | a name | Your name, and how it is written in Arabic. Just say *"call me Sam"* |
| `pronoun` | `"he"`, `"she"`, `"they"` | How Orbit speaks about you. `"they"` when it doesn't know |
| `voice_en`, `voice_ar` | `{"path": "…", "text": "…"}` | Another sound file for a voice to follow, and the words that are said in it. Only use a voice you have permission for. Read when Orbit opens |
| `old_logs` | `true` | Also clears logs from before the two-week rule |
| `plan_told` | | Orbit's own note: which warning about your Claude limit you have had |
| `own_screen` | | Has no effect at the moment. It belongs to something that isn't finished |
| `maker` | `true` | Only for my own Mac: Orbit then talks to me as the one who made it. It unlocks nothing |

A value that makes no sense counts as not set. If the whole file can't be read, Orbit keeps it beside the new one and starts without it.

## Numbers

Unless another day is named, everything here was measured on 25 December 2026, on one Mac with an M4 Pro, 24 GB of memory and macOS 27.3. Your Mac, your internet and Claude's speed change them. The real requests and the simple orders were measured early that day. Orbit has changed since, and I have not repeated them yet.

**Real requests to Claude.** 149 requests of all kinds, answered by the real Claude Sonnet 5.6, with pretend apps instead of a real screen:

| What | Result |
|---|---:|
| Right | 146 of 149 |
| First reaction (a nod, a word or the first step), typical | 0.9 s |
| First reaction within 1 second | 93% |
| Done, typical | 1.1 s |
| Done within 4 seconds | 95% |
| Slowest | 16.6 s, finding one web page |

**Simple orders, without Claude:**

| What | Result |
|---|---:|
| Everyday orders done straight away | 5,971 of 6,101 (98%) |
| The wrong thing done | 0 |
| Trick sentences it should not act on, but did | 0 of 4,836 |
| Time to understand one | under 1 ms |

The other 2% go to Claude, so they are slower but not lost. These are orders said in a usual way. A later, harder test had 400 new sentences in free words, with slips and traps, and used the quick brain: about 8 in 10 ended right, most of the others went to Claude, and 1 was done wrong. The hardest test had 300 sentences Orbit had never seen, half of them no order for it, like "give it ten minutes and then mute". At first 9 of them led to a wrong action, all small ones like the volume. I fixed those kinds of mistakes and now it is 0, but new sentences can still surprise it. Of the 150 real orders in it, 58 were done without Claude.

On 27 December I tried two other sets, kept apart for testing. The sentences were typed, not spoken, and again no real app was used:

| Set | Ended right | Went to Claude | Done wrong |
|---|---:|---:|---:|
| 300 everyday sentences, some of them no order | 272 | 27 | 1 |
| 330 harder ones: hints, misheard words, several steps, things it must not do | 248 | 79 | 3 |

In the first set, one sentence that was no order still did something.


**Voice, memory and long runs:**

| What | Result |
|---|---:|
| First sound of the voice | 0.2 s |
| Memory of the voice, both languages | 1.8 to 2.1 GB, for moments 2.8 |
| Memory of the voice, English only | 1.3 GB, for moments 2.5 |
| Growth in 40 hours of simulated talk, without the voice, on my own copy | from 44 to 52 MB |

On 27 December the voice needed less at its highest moment: 2.4 GB with both languages, where the version before needed 3.0 in the same test. The voice, the listener and the quick brain together held about 5.2 GB, before 5.4. Other work was running on the Mac at the same time.

**What Orbit asks of your Mac.** The voice, the listener and the quick brain together, typical values of three rounds:

| While | Processor | Graphics chip | Memory |
|---|---:|---:|---:|
| Nobody talks | 0% | 0% | 5.4 GB |
| It listens to you | 3% | 4% | 5.4 GB |
| You two are talking | 14% | 17% | 5.4 GB |
| It speaks without a break | 18% | 20% | 5.6 GB |

The processor is counted in percent of one core; this Mac has more than ten. When Orbit makes its voice, the graphics chip works hard for a moment, up to 99%, typically for a fifth of a second, and then rests again. That is normal: the sound is made faster than it is spoken. In my tests the voice never broke off, another app beside it stayed smooth, and the Mac didn't get hot. A heavy game beside it is not tested yet.

After opening, the English voice is ready in about 2 seconds, the Arabic one in 3.

**What these numbers leave out:** the time you speak, the short wait until Orbit is sure you have finished, and real apps that load slowly. In everyday use of an earlier build, the first spoken word came typically 4.0 seconds after people stopped talking, and between 2.4 and 9.7 seconds in most cases. It should be quicker now, but I have not measured that in everyday use yet.

## Privacy and safety

- **Hearing and speaking happen on your Mac.** Your voice is not sent anywhere.
- **Thinking happens at Claude.** Your request goes there through your own Claude account, with the screen text and memory it needs, and a small picture of your screen when that has changed. Orbit saves no such picture. `"eyes": false` in the [settings](#settings) keeps it to the pictures a task needs.
- **Memory and settings are stored on your Mac,** in `~/.orbit`, a folder only your own user account can open. [Here is everything it keeps](#what-orbit-remembers). Orbit has no server and collects no usage data.
- **Your account is yours.** The welcome window asks Claude Code on your Mac who is signed in, shows that, and saves it nowhere. No account, name or key of anybody is in this repository.
- **Some features use the internet:** Hugging Face, GitHub, Python's package index, Anthropic and the makers of BlackHole for setup, Apple's test page to see whether the internet is there, Open-Meteo for weather, Homebrew's app list, YouTube, web search (DuckDuckGo) and the pages you ask for.

### When it asks first

These are locks in Orbit's own code, not only instructions to Claude:

| Before it | What happens |
|---|---|
| Presses a button that pays, buys, deletes for good, gives somebody rights or can't be taken back in another way | A window asks you. This can't be switched off |
| Presses *Continue* or a button with a price, on a page where one pays | The same |
| Runs a command that deletes or moves files, empties a database, throws away unsaved code, touches keys or sign-ins, sends data away or publishes it, changes who may do what, switches off what protects your Mac or Orbit, ends programs, or runs something it just downloaded or can't look into | A window asks you and says why. Cancel is the default. You can switch this off in the settings |
| Opens a file that would run something | A window asks you. You can switch this off in the settings |
| Comes to a password field while it works on a task | It doesn't type there. You do that yourself |
| Keeps a rule for good that sends things, or stops it from asking | You see the rule and decide |
| Presses Send | It says so, and you have two seconds to say "stop" |
| Sends a voice message | It waits for your yes |
| Closes something, but isn't sure it heard you right | It asks "Did you say …?" |

**What these locks can't do.** They go by what a button says and what a command does, so they catch the usual cases, not every one. A pay button that is only a picture, without any words, can slip through. A web page or a mail can also contain text that tries to give Orbit orders. It is told not to follow such text, and the locks above stop much of what it could lead to, but not everything. So stay nearby, and keep backups.

## Taking part

Bug reports and small pull requests are welcome.

1. **Get it running:** `git clone https://github.com/decaf7/orbit`, then `./setup.sh`. From a git copy it needs Apple's Command Line Tools.
2. **Find your way:** [docs/MAP.md](docs/MAP.md) says in one line what each file is for. A new file gets a line there.
3. **Change something:** quit Orbit and start it with `./run.sh`. It shows what it is doing while you try your change.
4. **Tell me how you tried it:** on which Mac, with which macOS, what you said and what happened.

**About the tests:** the tests I write about on this page are not in this repository, so you can't run or check them yourself. What you can run without them is in [docs/SETUP.md](docs/SETUP.md#for-developers).

## License

Copyright © 2026 Meshal. [GNU AGPL v3](LICENSE), except `orb.py`, which has [its own terms](licenses/CHATCN-NOTICE.md). Please keep the credit and give your fork its own name. Details: [NOTICE.md](NOTICE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
