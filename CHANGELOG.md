# Changelog

What changed in Orbit, in the words of somebody who uses her. The newest version is at the top.

## 0.3.6

### Faster

- When the last step of a task has worked, she says so at once instead of asking Claude once more only for the words. Measured with pretend apps: about half a second less for each request that needs her hands, with as many right as before.
- More plain orders are done on the Mac itself, without Claude: said politely, said twice, corrected in the same breath ("close Notes, no, open Mail"), or with a reason behind them ("close Discord, I have a call").
- A window comes to the front without waiting a second for an app that answers slowly.
- A long scroll takes 0.6 seconds at most.

### Fixed

- Text with an emoji is typed once. In Discord she took ":wave:" for something else and could write it again.
- Voice messages in Discord: a menu that is open already is used, not closed again, and a button that was drawn anew is found again.
- When the internet was gone for less than two minutes, she does what you asked for last by herself. Never when it sends, pays or takes something away.
- Half a sentence is no longer acted on, and talk about her no longer wakes her up.
- Her own question said back to her counts as an answer.
- "Click try again" presses the button called Try again.
- "Later", "tomorrow", "never mind" and "don't" at the end of an order are heard: nothing is done now.

### Safer

- A button that takes something of yours away, like "Clear history" or "Delete chat", is pressed when you asked for it. When she got there by herself, she asks first.
- The small model on the Mac and the quick rules have to come to the very same step before small words around an order are ignored.

### Added

- Her own check after each session lists more: wrong quick moves, corrections, misheard answers, orders that got only silence, and plain orders that waited for Claude.

## 0.3.5

### Faster

- She no longer stands still in front of a page for up to 30 seconds because words she waits for never come. She gives up after about 4 seconds when nothing changes, and after 12 when the page has loaded and only a film keeps moving. While an app or a page is still loading she goes on waiting.
- A button or field that isn't there is given up after about 2.5 seconds instead of 5, when nothing in the window happens any more.
- A pause without words ends after 10 seconds at most, a row of steps after 40.
- A terminal command that only sleeps is refused. She waits for what she needs, or lets it run in the background and stays with you.
- "Txtdata" and "TXT data", or "Logout" and "Log out", count as the same words.

### Added

- When one of her tools takes longer than 12 seconds, it is written into her log, and her own check after each session counts it.

## 0.3.4

### Faster

- In a browser she waits until the page itself says that it has loaded, then looks once. Before, she often looked too early and had to ask Claude again, only to wait and look a second time.
- On a page with a film, "wait" ends after about three seconds once the page is there, not after the full time.
- Closing an app that is closed already no longer stops the steps after it.
- When only the Mac's menu bar has a longer name like the one she looks for, she waits for the page's own menu instead of stopping.

### Fixed

- Setup no longer stops with "not well-formed" when some app on the Mac has a damaged information file. It goes past that app.
- "Keep working", "fast" and "you still didn't do it" while she works no longer reach the task as one more thing to do, which made it longer.
- "Don't listen to anything" while she works closes her ears and the task goes on. Before, it ended the task.
- "Just type" in the middle of a task is about the typing. It no longer turns her voice off.
- Stremio opens and closes at once also when it was heard as "stream", "streaming" or "OpenStream". With Steam on the Mac too, "stream" alone is not taken for Stremio.
- "Type Interstellar in the search bar" with Stremio in front, and "open Stremio and search Interstellar", are done without Claude.
- "Click on the movie" no longer presses the tab called Movies.

## 0.3.3

### Changed

- Moving the mouse while she works no longer ends the task: she waits until your hand is still and goes on. A click, "stop" and Esc twice still end everything at once.

### Fixed

- Voice messages in Discord: she finds the recorder behind the plus, speaks into it, stops it and waits for your yes. If Discord listens to one fixed microphone, she says so instead of leaving you an empty recording.
- "Next" on TikTok, Shorts and Reels presses their own button, also while you work in another window. It no longer puts on a song, and "scroll down" no longer scrolls the window next to it.
- "When it's done, scroll" and "keep scrolling" bring the next clip each time one ends, until you say "stop scrolling".
- "Yes" and "yeah" count as your answer, also when she said one more sentence after her question.
- "Open touch" is TikTok.
- "Stop listening" counts at once, also at the end of other talk or with a video in between. Before, she could miss it twice.
- After you called her by name and she said yes, she no longer stays silent when she didn't get your next sentence: she asks.
- With the words on the screen off she says once, after about five seconds of silent work, that she is at it.
- With "Words on screen" off nothing is written while you two talk. Only when her voice is off too do you still see her answer.

## 0.3.2

### Changed

- She draws everything by hand now, stroke by stroke. The picture maker, an extra download of 16 GB, is gone: it filled the graphics chip for about 15 seconds a picture. If you had it, you can put the folder `~/.orbit/art` in the Trash and get 9 GB back.
- A page and a greeting card in her handwriting stay, as a tool of their own.
- Videos use your own pictures and clips, or colours with big words.

### Fixed

- "Open home" presses the Home button of the page at once.
- "Close the whole Google", "close all of Chrome" and the like close the app at once.
- When you touched the mouse while an app was closing, she could say it was still open although it had closed.

## 0.3.1

Everything since version 0.3.0. Every time and every amount of memory here was measured on one Mac, an M4 Pro with 24 GB, each change by itself. Don't add them up. How the whole version compares is under [Performance and limits](docs/PERFORMANCE.md#speed-and-memory). This version has not run on a real Mac with 8, 12, 16 or 18 GB.

### Added

**How she talks**

- She sounds more like a person. The short things she says by herself, a greeting, thanks, "the internet is back", come in several ways, and none twice in a row while there is another. She no longer greets you with "What can I do for you?".
- What Claude is told about her got a part on being real: particular, with a mood that lasts through a talk, free to change her mind, and honest about what she only half remembers.

**Windows, pages and tabs, without Claude**

- "Put Safari and Notes side by side."
- When an order lacks its most important word, she asks at once: "open" gets "Open what?", and your answer completes it. Before, that only worked without internet.
- "Duplicate this tab", "open a private window", "find the word price on this page", "scroll right", and a right-click or double-click where the pointer is.
- "Close the other tabs" (with several of them Orbit asks first), "pin this tab", "mute this tab", and "reader mode" in Safari.
- "Close all windows of Notes" stops when one of them asks something, and with several browser windows Orbit asks first. "Minimize all windows" clears the screen.
- "Delete the last word", only behind the last word of a text Orbit can read, and "press Command K", except in a terminal.
- More shortcuts by name: history, bookmarks, Spotlight, emoji, a new folder in Finder, a screenshot of one window or a part.

**Your Mac, without Claude**

- "What is eating my memory?", "which apps are open?", "what's on my clipboard?", "what is left of this video?"
- "Clear the clipboard", "copy the link" and "read me the link".
- "Keep my Mac awake for an hour", "sleep in 20 minutes", "turn the screen off", and a stopwatch.
- The time in another city, the days until a date, sums and conversions.

**Searches that go straight there**

- "Search for a good movie in Stremio" is done with the app's own link.
- Searches on Wikipedia, GitHub, Pinterest, Maps, Netflix, LinkedIn, Twitch and Amazon open on the site itself. Amazon is the shop of the country your Mac is set to. A search on Amazon has not been tried for real yet.

**Without internet**

- Notes can be written, added to and read back.
- Files are found and opened by name.
- Reminders at a clock time and your calendar work too. The real Notes app has not been tried yet.

**In a conversation**

- "No, the other way", "this one too" and "undo that" go on with the last thing that happened, also when Claude did it.
- "Chrome, open it": the name can come first.
- If a word is missing, Orbit asks for it.

**Setup and updates**

- An update from the setup window is made beside the Orbit that works. If the new one doesn't start, the old one comes back.
- Setup closes an open Orbit properly after asking, copies your data first, and looks at everything at the end.
- `update.py` shows what of Orbit is on the Mac, brings back your data, or brings back the version before.
- `docs/MAP.md` says what every file is for.

### Faster

- The quick brain answers in 21 ms instead of 29 and is ready about 0.3 s after its start.
- Of 317 everyday examples, 111 are left to Claude. Before the last two steps it was 145.
- A search field in Chrome is found in 7 ms instead of 164, in Finder in 7 instead of 63.
- Typing over old words in Stremio takes under 0.2 s instead of a full second.
- Looking for a word reads only the window, not the whole screen: 0.40 s instead of 0.52 with a large window.
- Waiting ends when the thing is there. If it was there from the start, that is about 2 s instead of 8.
- Quitting Orbit takes 0.2 s instead of 4.
- A short pause no longer starts the conversation with Claude anew.

**Less memory**

- Reading the screen no longer fills the memory: 205 MB after 500 readings. In 0.3.0 it was 1,065 MB after 30.
- Looking at the buttons and fields of an app leaves nothing behind.
- The voice needs 2.4 GB at its highest moment instead of 3.0, with the same sound.
- The quick brain and the careful listener need less too, with the same answers and the same words.
- When memory is tight, parts are no longer thrown out and fetched again all the time.

### Fixed

**Apps**

- An app that starts slowly is waited for and asked to open only once. If it doesn't start, you hear why.
- The next order waits for the window of the app. Spotify gets up to 60 seconds before YouTube plays instead.
- An app that asks about unsaved work isn't told to quit again and again.
- More names for apps are understood, short ones too. If you don't have an app, Orbit says so at once.
- An app that is open without a window shows one when you ask for it again.

**Searching, clicking and typing**

- A search field is found by what it is, not only by its name. Nothing is typed before it has the keyboard.
- "Not there", "hidden", "the app didn't answer" and "the text didn't arrive" are different answers now.
- A word inside a line is clicked where it stands: 30 of 30 in my drawn test pictures, before 13.
- After a search you hear what was found, not the names of buttons.
- An amount that arrives wrong, 1050 instead of 10.50, no longer counts as typed.
- "Reply" is pressed once.
- After scrolling, Orbit looks at the scroll bar where the app has one, and says when nothing moved or the page was at its end. A box or a tab that is pressed by its name or its number is read again too.

**Understanding**

- A new quick brain: of 330 harder sentences 248 end right, before 236, and 3 wrong, before 4.
- "Play me ummm" plays nothing, "close the contract" closes no app, and a statement is not taken for an order.
- If you chose only English at setup and then speak Arabic, Orbit understands that. Single English words come out right more often.
- Offline, an unclear sentence is no longer answered with made-up talk.

**Listening, speaking and stopping**

- "Stop" is heard in games, by the music player, while an app quits, and when Claude hangs.
- An odd event or a helper that stands still no longer ends her hearing.
- A voice or a quick brain that hangs while loading is started again after 90 seconds.
- No order ends in silence. A question you didn't answer is not taken as a no.
- Films use Orbit's own voice on every Mac. No real film has been made with it yet.

**Files and setup**

- Settings aren't lost when two parts of Orbit save at the same moment.
- The log up to a crash is kept. Old logs go to the Trash.
- Setup installs every Python package in the version Orbit was tested with. I tried it on a pretended empty Mac, with the real downloads, not on a brand-new one.

### Safer

- Orbit asks before every button that ends in paying, deleting for good, giving rights away or publishing, in English and Arabic.
- She asks before emptying a database, throwing away unsaved code, switching off protection, running a script with something risky in it, and installing from an unknown address. On my own lists, 41 of 60 risky commands and 35 of 55 risky buttons passed without a question before. Now none do.
- She no longer asks at harmless things that only sound risky: a note with the word "delete" in it, choosing how to pay, a help page called "Delete a repository", a product called "Finish", or deleting a `node_modules` folder.
- If the safety check itself breaks, the answer is no. This needs Claude Code 2.1.295 or newer, and setup tells you.
- She leaves password fields to you.
- Text goes to the app you meant or nowhere, also when another app jumps to the front.
- A text on a page can't change her rules or her memory, or start a Shortcut without a question. In my tests, none of 81 planted orders got through. They were pretended, not read by the real Claude.
- Sign-ins, messages and notes are not read quietly and not put into web addresses.
- The window title of a password app no longer goes to Claude. Nothing of a private browser window goes along by itself anymore, neither its title, address and text nor a picture.
- A place without a name is read before it is clicked. A pay button that is only a picture can still slip through.
- Other programs can no longer read the key that protects the sound of your Mac on its way to Orbit.

### Changed

**What got slower, or asks more often**

- More questions: of 944 everyday commands and buttons, 122 were asked about or refused at the last count, before 93.
- Some unclear orders go to Claude instead of being guessed, for example "close Spotify, keep Safari". They come out right, but take seconds.
- A click on a place without a name takes 75 ms, because the words there are read first.
- If Spotify never comes, YouTube starts after up to 60 seconds, before 14.
- Routines stop at a button that needs your yes.
- Live words can come back up to a minute later, if their helper failed about 20 times.
- One of 150 sentences that are no order gets a short reading of the Mac as an answer.

**Memory and smaller Macs**

- From 12 GB on, every Mac has the big listener. The small one steps in only when macOS has called memory critical for a minute, and Orbit says so.
- With 12 GB, setup gets 2.6 GB more. With other programs open, Orbit is slower there than 0.3.0. This is calculated.
- On a very full Mac with 16 GB, short waits come more often and long ones get shorter. This is calculated too.
- The part that decides what stays in memory holds 60 to 180 MB more. The careful listener takes 4 ms longer for a sentence.

**For developers**

- Many files have new names that say what they do.
- Lists that stood in two files stand in one, and code that nothing used is gone.

## 0.3.0

25 December 2026. See the [release](https://github.com/decaf7/orbit/releases/tag/v0.3.0).
