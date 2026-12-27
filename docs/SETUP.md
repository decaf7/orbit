# Setup

How Orbit gets onto your Mac, what she needs, how to update her and how to work on her code. The short version is in the [README](../README.md#quick-start).

[Two ways](#two-ways-to-install) · [Step by step](#step-by-step) · [What is downloaded](#what-is-downloaded) · [The first start](#the-first-start) · [Switches](#switches) · [Extras](#extras) · [Without a Claude account](#without-a-claude-account) · [Updating](#updating) · [Looking for a fault](#looking-for-a-fault) · [Removing Orbit](#removing-orbit) · [What has been tested](#what-has-been-tested) · [For developers](#for-developers)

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

## Two ways to install

**Install Orbit.app**, the setup window, puts Orbit in `~/.orbit-app` and runs `setup.sh` there, so everything below is true for both. It needs nothing on the Mac beforehand: Orbit's own Python goes into `~/.orbit/python`, and the helpers are already built inside the window.

**From a git copy,** `./setup.sh` does the same and builds the helpers with Apple's Command Line Tools. If they are missing, macOS opens its own installer.

- **The app** is `Orbit.app` in Applications. It is made on your Mac for the folder you installed from, so keep that folder where it is, or run `./setup.sh` again after moving it.
- **Another Orbit is never replaced.** If one from a different folder is in Applications, the new one goes into the Applications folder in your home folder.
- **From Terminal,** `./run.sh` starts Orbit too, and shows what she is doing.

## Step by step

You answer everything at the beginning. After that you can leave it alone. If it stops halfway, run it again: finished parts stay, and half finished downloads continue. What each step said is in `setup.log`, in Orbit's folder; while an update isn't finished, in `~/.orbit-app.new`.

| Step | What happens | Where it goes |
|---|---|---|
| 1. A look | Chip, macOS and free space. If another setup is running, it stops here and says so. If Orbit is open, it asks whether it may close her | Nothing is changed yet |
| 2. Python | Orbit's own copy, 0.1 GB. Your Mac's Python isn't touched | `~/.orbit/python` |
| 3. A copy of your data | Only with an Orbit from before: settings, memory, notes, routines and reminders. The newest three copies stay | `~/.orbit/backups` |
| 4. Claude Code | If it is missing, the official installer of Anthropic. If it is older than 2.1.295, setup says so, because Orbit's safety check needs that version; in Terminal it offers the update | Its own place, `~/.local/bin` |
| 5. The sound cable | For voice messages and calls. The only moment your Mac asks for its password, so it comes while you are still there | macOS's folder for sound drivers |
| 6. Orbit's parts | Python packages, the tool for sound and video, and the small microphone helpers | Orbit's folder: `~/.orbit-app`, or the one you cloned |
| 7. A first try | Does the new code start on this Mac? If not, setup stops here, and an Orbit from before is still in her place | Nothing is changed |
| 8. Voices and models | The two engines, one for speaking and one for listening, and the models below. The voices are made smaller on your Mac, then the big originals are deleted. The quick brain has to answer once; if it can't, the one before comes back | `~/.orbit`, and the cache of Hugging Face |
| 9. The change | Only an update from the setup window: the new folder takes the place of the old one, in one step | `~/.orbit-app`, the old one in `~/.orbit-app.before` |
| 10. The app | It is made and signed on your Mac, for your folder | Applications |
| 11. What you chose | Pictures, Claude Code, Obsidian. If one of them fails, the rest is still ready, and you see what was left out | |
| 12. A last look | Is every part there, and does it answer? If not, it says which. This takes up to a minute | |

**How it keeps your Mac safe:**

- **Every model is checked.** Each one is fetched in exactly the version I tested. Its checksum must be right, or it isn't used.
- **New beside old.** A new voice or engine is made beside the old one and takes its place when it is whole.
- **It stays in its places:** the folders in the table and Applications. It changes no setting of your Mac. If you choose Claude Code, Obsidian or voice messages, it also adds Orbit to Claude Code's settings, a folder to your vault, or the sound driver.
- **Only the sound driver needs your Mac's password,** and macOS itself asks for it.

## What is downloaded

About 8 GB, or 10 GB with the Arabic voice. About 7.2 or 8.3 GB stay. The installer asks for 12 or 15 GB free, because the voices are converted on your Mac and the originals are deleted afterwards.

| Part | Download | What for |
|---|---:|---|
| English voice | 3.0 GB, 2.1 GB stay | Speaking |
| Careful listener | 2.6 GB. With 12, 16 or 18 GB of memory 0.6 GB more, for a small one beside it. With 8 GB only the small one | What the live listener is unsure of |
| Voice shape | 0.5 GB | Lets the voices sound like Orbit |
| Quick brain | 0.6 GB, or 0.3 GB with less than 12 GB of memory. None with less than 8 GB | Orders in your own words, also offline |
| Memory search | 0.2 GB | Finding by meaning, not only by word |
| Speech detector, end of sentence | under 0.1 GB | When you speak, and when you are finished |
| Arabic voice, if you want it | 2.1 GB | The Saudi voice |
| Picture maker, if you want it | 16 GB, 9 GB stay | Pictures from a description, and the painted things on your screen |

The live listener is part of macOS. If its files for a language are missing, macOS gets them from Apple.

**Both voices** are the ones my own Orbit speaks with. They follow two short clips in `voices/`, invented voices and nobody's recordings. You can replace `~/.orbit/voices/saudi/ref-ar.wav` with a voice you have permission to use, and setup leaves yours alone.

## The first start

1. Choose your Claude account. If Claude Code is already signed in on your Mac, you see that account. If not, you sign in through Claude Code itself, or go on without. Orbit never sees your password.
2. A short page says how Orbit remembers.
3. macOS asks for the microphone. Everything else is in Orbit's own list: what is ready, and what is missing. Click one, and that page of System Settings opens. She needs your screen, the keyboard, and control of your Mac.
4. Orbit waves, says hello and asks your name. To change it, just say so.

Control of your Mac has a different name in every macOS: **Accessibility** in macOS 26, **Device Control and Data Access** in 27.0 to 27.2, and **System & App Protection Override** from 27.3 on. In 27.3 macOS warns you in strong words before you allow it. That is fair: with it, Orbit can click and type everywhere, and that is how she works for you.

## Switches

| Command | What it does |
|---|---|
| `./setup.sh` | Sets up or updates everything |
| `./setup.sh --english` | Without the Arabic voice. Orbit still understands Arabic, and speaks it with the Mac's own voice, Majed |
| `./setup.sh --arabic` | With the Arabic voice, also later |
| `./setup.sh --obsidian` | Memory and brain in Obsidian |
| `./setup.sh --voice-notes` | The sound cable for voice messages and calls |
| `./setup.sh --claude` | Connects Claude Code |
| `./setup.sh --pictures` | The picture maker |
| `./run.sh` | Starts Orbit and shows what she is doing |
| `.venv/bin/python install.py --back` | Brings the quick brain from before back |
| `./uninstall.sh` | Takes Orbit off your Mac, into the Trash |

## Extras

**Voice messages.** Orbit records them in her own voice, with the chat app's own microphone button. That needs [BlackHole](https://existential.audio/blackhole/), a free sound cable, so that other people hear Orbit and not your room. `cable.py` gets exactly one version from its makers and checks its checksum and signature. If you close the question for the password, setup goes on without it. If Orbit still says the cable is missing, restart your Mac once. For WhatsApp, link it with your phone first. Then open a chat and say: *"Send a voice message that I'll be there in ten minutes."* Orbit records it, leaves it paused, and asks before sending. Without the cable, or in an app whose microphone button she can't find, she makes an audio file instead.

**Memory in Obsidian.** [Obsidian](https://obsidian.md) is a free app for notes that are plain files on your Mac. You don't need it. If you want it, setup installs it if it is missing, uses the vault you have or makes one called `Orbit Brain`, and puts four notes in its `Orbit` folder:

| Note | What it is for |
|---|---|
| Start here | Links to the other three |
| What Orbit remembers | What you asked her to keep, and your people |
| How you like things | What you told her to do "from now on" |
| Who Orbit is | Her character |

Tell Orbit something, and she writes the note. Change the note, and she follows it the next time she starts. If the vault is deleted, she goes on with the copy from her last start. If you sync the vault, these notes are synced too.

**Without Obsidian,** setup makes `~/.orbit/learned.md`, the note Orbit remembers with, and `~/.orbit/memory`, the folder her search works in. They start empty. What is sent and what is kept: [PRIVACY.md](PRIVACY.md).

**Claude Code and Orbit together.** `./setup.sh --claude` adds Orbit to your own Claude Code settings. `.venv/bin/python connect.py --remove` takes her out.

**Pictures from a description** use FLUX.2 klein 4B. Setup asks for 30 GB of free space for it. Doodles, marks and handwriting work without it.

**Without the quick brain:** put `"local_mind": false` in `~/.orbit/settings.json`.

## Without a Claude account

| Works | Needs Claude |
|---|---|
| Orders for apps, windows, music, sound, brightness and browser tabs, also in your own words; weather, timers and sums | Writing texts, messages and code |
| Notes, reminders, your calendar, finding a file by its name, and searching inside some apps | Reading your screen and working in apps and websites for you |
| Your name, greetings, jokes and what Orbit can do, in English and Arabic | Real conversation in Arabic |
| A bit of conversation in English, through Apple's own small AI. It needs Apple Intelligence turned on, and can be wrong about facts | Everything that has to be looked up |

When something needs Claude, Orbit says so and shows a card to sign in.

## Updating

Download the setup window again and open it, or run `git pull` and `./setup.sh`. You don't have to clean up or quit Orbit by hand.

**Only what changed is downloaded.** Setup compares what is on your Mac with what this version wants (`model_versions.py` lists every model with its exact version). While a new voice or engine is made, it needs the space twice: 2.1 GB for the English voice, about 1 GB for each of the others.

**An open Orbit** is closed the way her own menu does it, after asking. Helpers that were left running after a crash are ended, but only those that are proven to be Orbit's by their exact path.

**Permissions:** when `Orbit.app` itself did not have to change, setup leaves it exactly as it is. When it did, macOS treats it as a new app and asks for the microphone, the screen and the keys again. Setup says so in Terminal.

**If an update from the setup window fails,** the Orbit you had stays. The new version is made in a folder of its own, `~/.orbit-app.new`, and setup tries whether it starts. Only then do the two change places. If setup stops before that, open *Install Orbit* again to go on. If it is stopped right after that, before the new one is ready, the old one is put back. The old one then waits in `~/.orbit-app.before`, with its own Python packages. If the new one doesn't start, or ends badly two times before it has done anything you asked, the old one comes back by itself, opens, and tells you in one sentence. From the first thing the new one has done for you, it stays.

**Back to the version before, by hand:**

```
cd ~/.orbit-app
~/.orbit/python/bin/python3 update.py back       the version before comes back; the same again brings the newer one
~/.orbit/python/bin/python3 update.py restore    puts the newest copy of your data back (Orbit must be closed)
```

Only the last version that worked is kept, until the next update. For an older one, open *Install Orbit* of that version from the [releases](https://github.com/decaf7/orbit/releases). A git copy has no second folder: run `git checkout v0.3.0` (or whichever you had) and `./setup.sh`. Voices, models and your data stay each time.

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
| The new version doesn't work for you | From the setup window: `~/.orbit/python/bin/python3 update.py back` in `~/.orbit-app` brings the version before back. [More](#updating) |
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

## Looking for a fault

None of these changes anything. Start with the first one.

- *"Check yourself"*, or *Check my setup* in the menu: permissions, accounts and apps.
- `.venv/bin/python install.py --check`: every voice, model and engine, with its version and checksum. It names what is missing, damaged or too old. It doesn't look at the Python packages, ffmpeg, the microphone helpers, the app and the picture maker.
- `.venv/bin/python update.py check`: the same, and also the app, your settings, your memory, whether an old part is still running, and whether voice and quick brain really answer. For those two, quit Orbit first.
- `~/.orbit/python/bin/python3 update.py look`: what of Orbit is on this Mac.

Whatever it is, `./setup.sh` gets it again and leaves the rest alone.

## Removing Orbit

`./uninstall.sh` shows what goes and asks first. It moves everything to the Trash, also the version before, and leaves another Orbit on the same Mac alone. Then it asks whether Orbit should also forget you. The shared downloads stay in `~/.cache/huggingface`, because other programs may use them. BlackHole stays too; to remove it, follow [its maker's steps](https://github.com/ExistentialAudio/BlackHole/wiki/Uninstallation).

## What has been tested

On 24 December 2026, on a Mac with an M4 Pro and macOS 27.3, `./setup.sh` ran from start to finish in empty folders, with every download made for real:

- **With the Arabic voice:** about 5 minutes on a fast connection, 7.6 GB in place.
- **English only, connected to Claude Code:** the voice engine then spoke both languages, Arabic with the Mac's own voice.
- **The picture maker:** 6 minutes, and it made a picture.
- **The smaller English voice:** its sound was compared with the original, sample by sample, in eight sentences. It is identical.

**On 25 December 2026,** on the same Mac, for version 0.3.0: all of Orbit's own tests (they are not in this repository), and 149 real requests answered by Claude with pretend apps. The setup window was tried from its first page to its last with a pretend installation: no internet, stop and go on, a part that was left out, no Terminal. The real installation also ran from start to finish in an empty home folder, with real downloads and both voices, but without the window itself, the sound cable, pictures and Obsidian. That was before version 0.3.1.

**On 27 December 2026,** the new way to update, with pretend Orbits and the real `setup.sh`, but pretend downloads: an open Orbit, a part that hangs, a stop at every step while the app is exchanged, damaged settings, two Orbits on one Mac, and a second run. Orbit's own tests ran on the code of 0.3.1 too: 325 passed and none failed. Seven more open windows of their own and were left out of that run. The installation of 0.3.1 also ran from start to finish in an empty home folder, with real downloads, the exact package versions and both voices. Only the quick brain was put there beforehand, because it was not public yet.

**Not tried yet:** a real update from 0.3.0, a full installation through the setup window, a brand-new Mac, other M chips, the BlackHole installation itself, and this version on a real Mac with 16 or 8 GB of memory. Everything said here about such Macs is calculated, or simulated on the one with 24 GB.

## For developers

There is one folder with all the code, and no build step for the Python part. Orbit.app runs the code in the folder you installed from, so a change counts as soon as you quit Orbit and open it again.

```
git clone https://github.com/decaf7/orbit && cd orbit
./setup.sh                                everything Orbit needs, and the app. Needs Apple's Command Line Tools
./run.sh                                  starts Orbit from here and shows what she does. Quit the other one first
.venv/bin/python app/helpers.py           builds the helpers again, after a change in native/
.venv/bin/python app/make_setup.py        builds the setup window: dist/Install-Orbit.zip and "1. Install Orbit.app"
```

`make_setup.py` packs what is in git and stops when it finds a file that isn't, so that no note of yours goes out by accident.

**Where is what?** [MAP.md](MAP.md) has a line for every file, says who starts whom, and which files must never move.

**Tests.** My own tests are in a folder that is not published, so from this repository you can't run them, and you have to take my word for what I write about them. These look at the code without doing anything on your Mac:

```
.venv/bin/python -c 'import instant; print(instant.match("put Safari on the left", "en", {}))'
                                          what the quick rules make of a sentence. [] or None: they leave it to somebody else
.venv/bin/python -I can_do.py             every kind of order: what it needs, and how bad a mistake is
.venv/bin/python -I capabilities.py tab   everything Orbit can do that has "tab" in it, and who does it
.venv/bin/python -I hardware.py           what Orbit thinks of this Mac
.venv/bin/python -I timeline.py           your last wishes, step by step, with times. Also puts a text file on the Desktop
.venv/bin/python -I report.py             how fast Orbit is on this Mac. Also puts a text file on the Desktop
```

Then try your change by hand, with Orbit open, and write in the pull request on which Mac you did that.

**What Orbit is built from.** `requirements.txt` has the Python packages with their exact versions. `install.py` has those of the two engines (`ROOMS`) and of the picture maker (`PAINTER`), and `model_versions.py` every model. `constraints.txt` and `constraints-voice.txt` have the exact versions of the packages that these bring along.
