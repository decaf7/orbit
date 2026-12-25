# Setup

**Install Orbit.app**, the setup window, puts Orbit in `~/.orbit-app` and runs `setup.sh` there, so everything below is true for both. It needs nothing on the Mac beforehand: Orbit's own Python goes into `~/.orbit/python`, and the helpers are already built inside the window. From a git copy, `setup.sh` builds them with Apple's Command Line Tools. To build it yourself: `.venv/bin/python app/make_setup.py`.

`./setup.sh` installs everything and opens Orbit: Python packages, the audio helpers, the voices, the speech models and the app. If it stops halfway, run it again; finished parts are kept. What each step said is in `setup.log`.

**After an update,** setup compares what is on your Mac with what this version of Orbit wants (`made_of.py` lists every model with its exact version), and gets only what is older, damaged or half finished. A new voice or engine is made beside the old one and takes its place when it is whole. For that moment it needs the space twice: 2.1 GB for the English voice, about 1 GB for each of the others. Then the old one goes. If something goes wrong, the old one is still there.

- **The app** is `Orbit.app` in Applications. It is made on your Mac for the folder you installed from, so keep that folder where it is, or run `./setup.sh` again after moving it. An Orbit.app from another folder is never replaced.
- **From Terminal:** `./run.sh` starts Orbit too, and shows what it is doing.

- **Space:** about 8 GB to download and 7.2 GB in place, or 10 GB and 8.3 GB with the Arabic voice. The installer asks for 12 or 15 GB free, because the voices are converted on your Mac and the originals are deleted afterwards.
- **Without the Arabic voice:** `./setup.sh --english`. Orbit still understands Arabic, and speaks it with the Mac's own voice, Majed. `./setup.sh --arabic` adds the better voice later.
- **A Mac with less than 16 GB of memory** gets a lighter listener, about 2 GB less to download.
- **Pictures from a description:** `./setup.sh --pictures` gets FLUX.2 klein 4B (16 GB to download, 30 GB free while installing, 9 GB in place).
- **Claude Code and Orbit together:** `./setup.sh --claude` adds Orbit to your own Claude Code settings. `.venv/bin/python connect.py --remove` takes it out.
- **What is missing?** `.venv/bin/python install.py --check` looks at the files. For everything else, say *"check yourself"* or choose *Check my setup* in the menu.
- **Memory:** setup makes `~/.orbit/learned.md`, the note Orbit remembers with, and `~/.orbit/memory`, the folder its search works in. They start empty.
- **Orbit's data and models** are in `~/.orbit`. Models from Hugging Face are in its usual cache.
- **Both voices** are the ones my own Orbit speaks with. They follow two short clips in `voices/`, invented voices and nobody's recordings. An earlier setup made the Arabic clip with the Mac's own voice, Majed; running setup again puts the right one in place. You can replace `~/.orbit/voices/saudi/ref-ar.wav` with a voice you have permission to use, and setup leaves yours alone.
- **Quick brain:** a small AI in `~/.orbit/localmind` that understands orders in your own words. 0.6 GB, or half of that on a Mac with less than 12 GB of memory. To go without it, put `"local_mind": false` in `~/.orbit/settings.json`.
- **Voice messages:** `./setup.sh --voice-notes` adds BlackHole, the sound cable Orbit needs to record in WhatsApp and other chat apps. From the setup window your Mac asks for its password, then it is ready; from Terminal it comes through Homebrew, and you restart your Mac once afterwards. To remove it: `brew uninstall --cask blackhole-2ch`, or, if it came from the setup window, the way [its maker describes](https://github.com/ExistentialAudio/BlackHole/wiki/Uninstallation).
- **Removing Orbit:** `./uninstall.sh` asks first, moves everything to the Trash, and leaves another Orbit on the same Mac alone.
- **Voice lock:** recognising only your voice needs an extra model that is not installed automatically yet.

## What has been tested

On 24 December 2026, on a Mac with an M4 Pro and macOS 27.3, `./setup.sh` ran from start to finish in empty folders, with every download made for real:

- **With the Arabic voice:** about 5 minutes on a fast connection, 7.6 GB in place.
- **English only, connected to Claude Code:** the voice engine then spoke both languages, Arabic with the Mac's own voice.
- **The picture maker:** 6 minutes, and it made a picture.
- **The smaller English voice:** its sound was compared with the original, sample by sample, in eight sentences. It is identical.

**On 25 December 2026,** on the same Mac: all of Orbit's own tests, and 149 real requests answered by Claude with pretend apps. The setup window was tried from its first page to its last with a pretend installation: no internet, stop and go on, a part that was left out, no Terminal. The real installation from start to finish was not repeated after the latest changes.

Not tried yet: a full installation through the setup window, a brand-new Mac, other M chips, a Mac with 8 GB of memory (so the lighter listener has not been installed on one), and the BlackHole installation itself.
