# Setup

**Install Orbit.app**, the setup window, puts Orbit in `~/.orbit-app` and runs `setup.sh` there, so everything below is true for both. It needs nothing on the Mac beforehand: Orbit's own Python goes into `~/.orbit/python`, and the helpers are already built inside the window. From a git copy, `setup.sh` builds them with Apple's Command Line Tools. To build it yourself: `.venv/bin/python app/make_setup.py`.

`./setup.sh` installs everything and opens Orbit: Python packages, the audio helpers, the voices, the speech models and the app. If it stops halfway, run it again; finished parts are kept. What each step said is in `setup.log`, in Orbit's folder; while an update isn't finished, in `~/.orbit-app.new`.

**After an update,** setup compares what is on your Mac with what this version of Orbit wants (`model_versions.py` lists every model with its exact version), and gets only what is older, damaged or half finished. A new voice or engine is made beside the old one and takes its place when it is whole. For that moment it needs the space twice: 2.1 GB for the English voice, about 1 GB for each of the others. Then the old one goes. If something goes wrong, the old one is still there.

**An Orbit from before** is no reason to clean up by hand. Setup asks before it closes an open Orbit, and closes it the way its own menu does. Helpers that an Orbit left running when it crashed are ended, but only those that are proven to be Orbit's by their exact path. Then it copies what is yours (settings, memory, notes, routines, reminders) into `~/.orbit/backups`; the newest three copies stay. At the end it looks at everything once more and says of each thing whether it is ok, not ok, or can't be told from outside.

```
cd ~/.orbit-app                                  or the folder you installed from
~/.orbit/python/bin/python3 update.py look       what of Orbit is on this Mac; changes nothing
.venv/bin/python update.py check                 the look at the end of setup, at any time
~/.orbit/python/bin/python3 update.py restore    puts the newest copy of your data back (Orbit must be closed)
```

**Permissions:** when `Orbit.app` itself did not have to change, setup leaves it exactly as it is. When it did, macOS treats it as a new app and asks for the microphone, the screen and the keys again. Setup says so in Terminal. It can't take permissions along.

**If an update fails,** the Orbit you had stays. *Install Orbit* gets the new version ready in a folder of its own, `~/.orbit-app.new`, and tries whether it starts. Only then do the two change places, in one step, so a power cut never leaves half an Orbit. If setup stops before that, the old one is still in its place and opens as always; open *Install Orbit* again to go on. The old one then waits in `~/.orbit-app.before`, with its own Python packages. If the new one doesn't start, or ends badly two times before it has done anything you asked, the old one comes back by itself, opens, and tells you in one sentence. From the first thing the new one has done for you, it stays. A new voice or model that is there already is not taken back: the old version uses it, or gets its own again when you run `./setup.sh`.

**Back to the version before, by hand:** Orbit asks whether it may close first.

```
cd ~/.orbit-app
~/.orbit/python/bin/python3 update.py back       the version before comes back; the same again brings the newer one
```

Only the last version that worked is kept, until the next update. For an older one, open *Install Orbit* of that version from the [releases](https://github.com/decaf7/orbit/releases). A git copy has no second folder: run `git checkout v0.3.0` (or whichever you had) and `./setup.sh`. Voices, models and your data stay each time. If your data needs to go back too, run `update.py restore`.

- **The app** is `Orbit.app` in Applications. It is made on your Mac for the folder you installed from, so keep that folder where it is, or run `./setup.sh` again after moving it. An Orbit.app from another folder is never replaced.
- **From Terminal:** `./run.sh` starts Orbit too, and shows what it is doing.

- **Space:** about 8 GB to download and 7.2 GB in place, or 10 GB and 8.3 GB with the Arabic voice. The installer asks for 12 or 15 GB free, because the voices are converted on your Mac and the originals are deleted afterwards.
- **Without the Arabic voice:** `./setup.sh --english`. Orbit still understands Arabic, and speaks it with the Mac's own voice, Majed. `./setup.sh --arabic` adds the better voice later.
- **A Mac with 8 GB of memory** gets a smaller listener, about 2 GB less to download. It hears less well, above all Arabic and in a noisy room, and Orbit tells you so once. **With 12, 16 or 18 GB** both are there: the big one listens, and the small one only while macOS itself says that memory is critical. Orbit tells you when that happens and when it is over.
- **Pictures from a description:** `./setup.sh --pictures` gets FLUX.2 klein 4B (16 GB to download, 30 GB free while installing, 9 GB in place).
- **Claude Code and Orbit together:** `./setup.sh --claude` adds Orbit to your own Claude Code settings. `.venv/bin/python connect.py --remove` takes it out.
- **What is missing?** Three ways to look, none of them changes anything:
  - *"Check yourself"*, or *Check my setup* in the menu: permissions, accounts and apps. Start with this one.
  - `.venv/bin/python install.py --check`: every voice, model and engine, with its version and checksum. It names what is missing, damaged or too old, or says that everything is here. It doesn't look at the Python packages, ffmpeg, the microphone helpers, the app and the picture maker.
  - `.venv/bin/python update.py check`: the same, and also the app, your settings, your memory, whether an old part is still running, and whether voice and quick brain really answer. For those two, quit Orbit first.

  Whatever it is, `./setup.sh` gets it again and leaves the rest alone.
- **Memory:** setup makes `~/.orbit/learned.md`, the note Orbit remembers with, and `~/.orbit/memory`, the folder its search works in. They start empty.
- **Orbit's data and models** are in `~/.orbit`. Models from Hugging Face are in its usual cache.
- **Both voices** are the ones my own Orbit speaks with. They follow two short clips in `voices/`, invented voices and nobody's recordings. An earlier setup made the Arabic clip with the Mac's own voice, Majed; running setup again puts the right one in place. You can replace `~/.orbit/voices/saudi/ref-ar.wav` with a voice you have permission to use, and setup leaves yours alone.
- **Quick brain:** a small AI in `~/.orbit/localmind` that understands orders in your own words. 0.6 GB, or half of that on a Mac with less than 12 GB of memory, and none with less than 8 GB. To go without it, put `"local_mind": false` in `~/.orbit/settings.json`.
- **Voice messages:** BlackHole, the sound cable Orbit needs to record in WhatsApp and other chat apps, and to be heard in calls. `cable.py` gets exactly one version from its makers, checks its checksum and signature, and macOS asks for the Mac's password once, at the start of setup. `./setup.sh --voice-notes` adds it later. To remove it, follow [its maker's steps](https://github.com/ExistentialAudio/BlackHole/wiki/Uninstallation).
- **Removing Orbit:** `./uninstall.sh` asks first, moves everything to the Trash, also the version before, and leaves another Orbit on the same Mac alone.

## What has been tested

On 24 December 2026, on a Mac with an M4 Pro and macOS 27.3, `./setup.sh` ran from start to finish in empty folders, with every download made for real:

- **With the Arabic voice:** about 5 minutes on a fast connection, 7.6 GB in place.
- **English only, connected to Claude Code:** the voice engine then spoke both languages, Arabic with the Mac's own voice.
- **The picture maker:** 6 minutes, and it made a picture.
- **The smaller English voice:** its sound was compared with the original, sample by sample, in eight sentences. It is identical.

**On 25 December 2026,** on the same Mac, for version 0.3.0: all of Orbit's own tests (they are not in this repository), and 149 real requests answered by Claude with pretend apps. The setup window was tried from its first page to its last with a pretend installation: no internet, stop and go on, a part that was left out, no Terminal. The real installation also ran from start to finish in an empty home folder, with real downloads and both voices, but without the window itself, the sound cable, pictures and Obsidian. A lot has changed since.

**On 27 December 2026,** the new way to update, with pretend Orbits and the real `setup.sh`, but pretend downloads: an open Orbit, a part that hangs, a stop at every step while the app is exchanged, damaged settings, two Orbits on one Mac, and a second run.

**Not tried yet:** a real update from 0.3.0, a full installation through the setup window, a brand-new Mac, other M chips, the BlackHole installation itself, and this version on a real Mac with 16 or 8 GB of memory. Everything said here about such Macs is calculated, or simulated on the one with 24 GB.

## For developers

There is one folder with all the code, and no build step for the Python part. Orbit.app runs the code in the folder you installed from, so a change counts as soon as you quit Orbit and open it again.

```
git clone https://github.com/decaf7/orbit && cd orbit
./setup.sh                                everything Orbit needs, and the app. Needs Apple's Command Line Tools
./run.sh                                  starts Orbit from here and shows what it does. Quit the other one first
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

**What Orbit is built from.** `requirements.txt` has the Python packages with their exact versions. `install.py` has those of the two engines (`ROOMS`) and of the picture maker (`PAINTER`), and `model_versions.py` every model. Packages that these bring along are not pinned.
