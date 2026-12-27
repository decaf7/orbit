# Privacy and safety

What Orbit sends, what she keeps, what never leaves your Mac, and when she asks you first. The short version is in the [README](../README.md#privacy-and-safety).

## What stays on your Mac

- **Your voice.** Live words come from macOS's own speech recognition, on the Mac. The careful listener, the voices and the quick brain run in programs of their own that are told not to use the internet.
- **Orders that Orbit does herself.** They send nothing to Claude at that moment. The next sentence that goes to Claude carries a line or two about what she did since, the last six things at most.
- **Everything in `~/.orbit`,** except the parts named below. Only your own user account can open that folder.

Orbit has no server and collects no usage data. The welcome window asks Claude Code on your Mac who is signed in, shows that, and doesn't save it.

## What goes to Claude

It goes through Claude Code, with your own account, and to nobody else.

**With a sentence that goes to Claude:**

| What | How much |
|---|---|
| Your words, as they were understood | All of them. In a new conversation also a short version of the last exchanges, up to 16 from the last 12 hours |
| Text of the window in front, when your sentence is about the screen | Up to 2,600 letters, read with text recognition |
| Text of the window in front, with other sentences | Up to 900 letters: names of buttons and fields, and words of the page. Up to 1,500 when you want something done there, or talk to her while she works |
| Selected text | Up to 1,500 letters |
| Where you are | The app in front, up to five other open apps, the title of the window, the address of the page, and the names of files you selected in Finder |
| A picture of the main screen | About 1,000 pixels wide, taken when you start to speak, and only when the screen changed since the last one |
| The time | Your local time |

**While she works on a task,** Claude sees what its tools return: the buttons and text she reads, pictures of the screen when words can't tell what happened, and the files, pages, notes or calendar entries the task is about.

**At the start of a conversation:** what you told her to remember (`learned.md`, up to about 6,000 letters), your standing wishes, your name, the names of your installed apps, and up to four names you play or watch a lot. If her memory is in an Obsidian vault with an index file, the names of those notes too.

**What is left out:**

| | Text | Title and address | Picture |
|---|---|---|---|
| A password app in front | stays out | stays out | stays out, also when it is only behind another window |
| What stands in a password field | stays out | | shown as dots, as on your screen |
| A private browser window | stays out | stays out | stays out, also when it is only behind another window |

Orbit knows a private window by its title, and in Safari by the sign in its toolbar. If the browser doesn't answer in time, the window counts as private. If you ask about such a page, or let her work in it, she reads it for that. No picture goes along either while a password app has a window open anywhere on the screen.

**`"eyes": false`** in the settings switches off only the pictures that go along by themselves. The text still goes, and Claude can still take a picture when a task needs one.

**Claude Code keeps its own record.** It saves its conversations on your Mac, in `~/.claude/projects`, as it does for everything you do with it. That includes the text and pictures it was sent. Orbit doesn't clear it.

### If you turn on memory all

By default, what you say in passing is not kept as a fact. With `"memory": "all"` in the settings, this changes:

| What | How much | How often |
|---|---|---|
| Your sentences and her answers are saved on your Mac | Up to 2,000 letters each | Always |
| New sentences go to a small Claude model, which looks for facts worth keeping. Known facts go along, so nothing is saved twice | Up to 120 lines and 9,000 letters, and up to 80 known facts | At most twice a day, at least six hours apart, when you haven't talked for five minutes |
| Old lines that fit what you say go along with it | Up to five | With sentences that go to Claude |
| Moments that went wrong go to Claude, which makes at most three short lessons of them | Up to 60, each up to 240 letters | Once a day, in the evening |

## What she keeps, and for how long

All of it is in `~/.orbit`, unless another place is named.

| What | Saved when | Kept |
|---|---|---|
| Facts you asked her to remember, and your people | You say so, or name someone in your life | Until you say "forget that" |
| Standing wishes | You say "from now on" | Until you change them |
| Your name, settings, look and pace | You choose them | Until you change them |
| Routines | You teach one | Until you remove it |
| Reminders, and "tell me when…" | You ask | Until they are done or cancelled |
| Pinned cards | You pin one | Until you close it |
| Your taste in music and videos | You play something for a while. Private windows are left out | 400 days. Say "forget my taste" or ask her to stop keeping it |
| The recent conversation | You talk | Used for 12 hours, so she can pick up where you stopped. The next conversation replaces it |
| An unfinished task | A task is running | 24 hours |
| Short requests, to learn what you usually want next | A request was carried out | The last 400, in `habits.json` |
| Moments that went wrong, to do better | You correct or repeat something | The newest 60, in `slips.jsonl`. They stay on your Mac, unless you chose `"memory": "all"`. Then a few short lessons about how she works stay too |
| Her log, with what she heard | Always, to find mistakes | Two weeks, then the Trash; the last five sessions always stay. Logs from before this rule stay until you put `"old_logs": true` in `~/.orbit/settings.json` |
| What Orbit and Claude Code say to each other | They work together | Until you delete `crew.jsonl` |
| Bigger jobs: what you asked for and what came out | You start one | Until you delete the `jobs` folder |
| Speed, memory and tokens, in numbers. Never your words | Always | The newest ones, in `facts.jsonl` and `tokens.jsonl` |
| What was protected: when, what kind of thing, whether she asked, your answer and what came of it. Never your words, a text, a name or an address | Something is sent, paid for, deleted or run | The newest 900 to 1,800, in `guarded.jsonl`, for your eyes only. Read it with `.venv/bin/python -I guarded.py`. `"guard_list": false` in `settings.json` switches it off |
| Your last yes to installing an app, in your words | You ask for an app, or agree to one | Until the next one, or until you say no, in `may_install` |
| The piece of your screen her hands held up last | You ask her to hold a window | Until she holds the next one, in `held.png` |
| Small notes about how she works: which app you like for what, where your sites are, names she should listen for, tools that failed, texts she typed for Claude Code (only a fingerprint of them) | While you use her | Until you delete them: `tools.json`, `places.json`, `names.txt`, `faults.log`, `to_claude.json` |
| A copy of what is yours: settings, memory, notes, routines, reminders | Setup finds an Orbit from before | The newest three, in `backups`. Something you told Orbit to forget can still be in an older copy; delete the folder if you mind |
| Your name once more, and a settings file that could not be read | You tell your name; somebody made a mistake in the file | Until you delete them: `person.json`, `settings.broken-…` |
| How setup and her last sessions went, in numbers and fixed words. Not what you said | Setup runs; Orbit closes | `updates.log` until you delete it, `aftercare.jsonl` for the last 60 sessions |
| Pages, cards and Krita paintings she made | You ask for one | Until you delete them, in Pictures/Orbit |
| Sound of sentences she wasn't sure about | Only if you put `"keep_clips": true` in the settings | 14 days, 300 at most, in `replay/clips` |
| Every talk with you | Only if you put `"memory": "all"` in the settings | Until you delete the `memory` folder |

- **You can read and change it.** What she remembers is a plain text file, `learned.md`. To clear anything else, quit Orbit and delete its file.
- **Not for secrets.** Orbit is made to refuse passwords, codes and card numbers.

## Other services

| Service | For what | What it gets |
|---|---|---|
| Hugging Face, GitHub, Python's package index, Anthropic, Existential Audio | Setup and updates | The request for a file |
| Apple | Is the internet there? And the speech recognition of macOS, if it isn't on your Mac yet | The request for a page or a file |
| Open-Meteo | Weather | The name of the city, its place on the map, and the language |
| Homebrew's app list | Installing an app you ask for | The request for the list |
| YouTube, DuckDuckGo | Videos and web searches | What you search for |
| The sites and apps you name | What you ask for | What you want done there |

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
