# Setup

**Install Orbit.app**, the setup window, puts Orbit in `~/.orbit-app` and runs `setup.sh` there, so everything below is true for both. It needs nothing on the Mac beforehand: Orbit's own Python goes into `~/.orbit/python`, and the helpers are already built inside the window. From a git copy, `setup.sh` builds them with Apple's Command Line Tools. To build it yourself: `.venv/bin/python app/make_setup.py`.

`./setup.sh` installs everything and opens Orbit: Python packages, the audio helpers, the voices, the speech models and the app. If it stops halfway, run it again; finished parts are kept. What each step said is in `setup.log`.

**After an update,** setup compares what is on your Mac with what this version of Orbit wants (`made_of.py` lists every model with its exact version), and gets only what is older, damaged or half finished. A new voice or engine is made beside the old one and takes its place when it is whole. For that moment it needs the space twice: 2.1 GB for the English voice, about 1 GB for each of the others. Then the old one goes. If something goes wrong, the old one is still there.

**An Orbit from before** is no reason to clean up by hand. Setup asks before it closes an open Orbit, and closes it the way its own menu does. Helpers that an Orbit left running when it crashed are ended, but only those that are proven to be Orbit's by their exact path. Then it copies what is yours (settings, memory, notes, routines, reminders) into `~/.orbit/backups`; the newest three copies stay. At the end it looks at everything once more and says of each thing whether it is ok, not ok, or can't be told from outside.

```
cd ~/.orbit-app                                  or the folder you installed from
~/.orbit/python/bin/python3 update.py look       what of Orbit is on this Mac; changes nothing
.venv/bin/python update.py check                 the look at the end of setup, at any time
~/.orbit/python/bin/python3 update.py restore    puts the newest copy of your data back (Orbit must be closed)
```

**Permissions:** when `Orbit.app` itself did not have to change, setup leaves it exactly as it is. When it did, macOS treats it as a new app and asks for the microphone, the screen and the keys again. Setup says so in Terminal. It can't take permissions along.

**Back to the version before:** open *Install Orbit* of that version from the [releases](https://github.com/decaf7/orbit/releases), or in a git copy run `git checkout v0.3.0` (or whichever you had) and `./setup.sh`. It takes the place of the newer one; voices, models and your data stay. If your data needs to go back too, run `update.py restore` before that.

- **The app** is `Orbit.app` in Applications. It is made on your Mac for the folder you installed from, so keep that folder where it is, or run `./setup.sh` again after moving it. An Orbit.app from another folder is never replaced.
- **From Terminal:** `./run.sh` starts Orbit too, and shows what it is doing.

- **Space:** about 8 GB to download and 7.2 GB in place, or 10 GB and 8.3 GB with the Arabic voice. The installer asks for 12 or 15 GB free, because the voices are converted on your Mac and the originals are deleted afterwards.
- **Without the Arabic voice:** `./setup.sh --english`. Orbit still understands Arabic, and speaks it with the Mac's own voice, Majed. `./setup.sh --arabic` adds the better voice later.
- **A Mac with 8 GB of memory** gets a smaller listener, about 2 GB less to download. It hears less well, above all Arabic and in a noisy room, and Orbit tells you so once. **With 12, 16 or 18 GB** both are there: the big one listens, and the small one only while macOS itself says that memory is critical. Orbit tells you when that happens and when it is over.
- **Pictures from a description:** `./setup.sh --pictures` gets FLUX.2 klein 4B (16 GB to download, 30 GB free while installing, 9 GB in place).
- **Claude Code and Orbit together:** `./setup.sh --claude` adds Orbit to your own Claude Code settings. `.venv/bin/python connect.py --remove` takes it out.
- **What is missing?** `.venv/bin/python install.py --check` looks at the files. For everything else, say *"check yourself"* or choose *Check my setup* in the menu.
- **Memory:** setup makes `~/.orbit/learned.md`, the note Orbit remembers with, and `~/.orbit/memory`, the folder its search works in. They start empty.
- **Orbit's data and models** are in `~/.orbit`. Models from Hugging Face are in its usual cache.
- **Both voices** are the ones my own Orbit speaks with. They follow two short clips in `voices/`, invented voices and nobody's recordings. An earlier setup made the Arabic clip with the Mac's own voice, Majed; running setup again puts the right one in place. You can replace `~/.orbit/voices/saudi/ref-ar.wav` with a voice you have permission to use, and setup leaves yours alone.
- **Quick brain:** a small AI in `~/.orbit/localmind` that understands orders in your own words. 0.6 GB, or half of that on a Mac with less than 12 GB of memory. To go without it, put `"local_mind": false` in `~/.orbit/settings.json`.
- **Voice messages:** BlackHole, the sound cable Orbit needs to record in WhatsApp and other chat apps, and to be heard in calls. `cable.py` gets exactly one version from its makers, checks its checksum and signature, and macOS asks for the Mac's password once, at the start of setup. `./setup.sh --voice-notes` adds it later. To remove it, follow [its maker's steps](https://github.com/ExistentialAudio/BlackHole/wiki/Uninstallation).
- **Removing Orbit:** `./uninstall.sh` asks first, moves everything to the Trash, and leaves another Orbit on the same Mac alone.

## What has been tested

On 24 December 2026, on a Mac with an M4 Pro and macOS 27.3, `./setup.sh` ran from start to finish in empty folders, with every download made for real:

- **With the Arabic voice:** about 5 minutes on a fast connection, 7.6 GB in place.
- **English only, connected to Claude Code:** the voice engine then spoke both languages, Arabic with the Mac's own voice.
- **The picture maker:** 6 minutes, and it made a picture.
- **The smaller English voice:** its sound was compared with the original, sample by sample, in eight sentences. It is identical.

**On 25 December 2026,** on the same Mac, for version 0.3.0: all of Orbit's own tests, and 149 real requests answered by Claude with pretend apps. The setup window was tried from its first page to its last with a pretend installation: no internet, stop and go on, a part that was left out, no Terminal. The real installation also ran from start to finish in an empty home folder, with real downloads and both voices, but without the window itself, the sound cable, pictures and Obsidian. Small changes came after that.

Not tried yet: a full installation through the setup window, a brand-new Mac, other M chips, a Mac with 8 GB of memory (so the lighter listener has not been installed on one), and the BlackHole installation itself.
