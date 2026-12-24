"""Where her brain lives: what she remembers, how her person likes things, and who she is, as notes a person can read and change.

    start()       at every start: the notes are there; without Obsidian they are plain files in Orbit's own folder
    move(vault)   the notes go into an Obsidian vault; Orbit's own files then point there, so everything else works as before
    set_up()      for the installer: gets Obsidian if it is missing, makes a vault if there is none, and moves the brain in
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import options

FOLDER = "Orbit"
NOTE = """# What Orbit remembers

Only what you ask it to remember, and the names of the people in your life. This file is on your Mac,
and Claude reads it when Orbit thinks. You can read it, change it, or delete a line. "Forget that" works too.
"""
RULES = "# How you like things\n\nWhat you told Orbit to do from now on, one line each.\n"
HOME = """# Orbit's brain

- [[What Orbit remembers]]: what you asked it to keep, and your people
- [[How you like things]]: what you told it to do from now on
- [[Who Orbit is]]: its character; change it and Orbit changes with it

Orbit reads these notes when it starts and writes in the first two when you tell it to. To undo that, move the notes back or
delete this folder: Orbit then goes on with its own copy.
"""


def parts() -> tuple[tuple[Path, str, str], ...]:
    """Her file, its name in the vault, and what stands in it at first."""
    return ((options.LEARNED, "What Orbit remembers.md", NOTE), (options.RULES, "How you like things.md", RULES),
            (options.PERSONALITY_FILE, "Who Orbit is.md", options.theirs(options.PERSONALITY) + "\n"))


def _write(file: Path, text: str) -> None:
    file.write_text(text)
    file.chmod(0o600)


def _spare(file: Path) -> Path:
    return file.with_suffix(".backup.md")


def start() -> bool:
    """Ready before her first word. True when her memory was made just now. What is there stays."""
    options.WORKDIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    options.WORKDIR.chmod(0o700)
    (options.WORKDIR / "memory").mkdir(mode=0o700, exist_ok=True)
    new = False
    for file, _, first in parts():
        if file.exists():
            if file.is_symlink():
                _write(_spare(file), file.read_text())
            continue
        if file.is_symlink():           # the vault is gone or was moved: it comes home, as it was at the last start
            file.unlink()
            if _spare(file).exists():
                _spare(file).replace(file)
                continue
        _write(file, first)
        new = new or file == options.LEARNED
    return new


def move(vault: Path) -> bool:
    """A note that is already in the vault (another Mac, an earlier Orbit) is kept, and lines she has here are added to it."""
    start()
    try:
        place = vault / FOLDER
        place.mkdir(exist_ok=True)
        if not (place / "Start here.md").exists():
            (place / "Start here.md").write_text(HOME)
        for file, name, _ in parts():
            there = place / name
            if file.is_symlink():
                continue
            mine = file.read_text()
            if not there.exists():
                there.write_text(mine)
            elif file != options.PERSONALITY_FILE:
                old = there.read_text()
                lines = [x for x in mine.splitlines() if x.startswith("- ") and x not in old]
                if lines:
                    head = "\n\n## Learned" if file == options.LEARNED and "## Learned" not in old else ""
                    there.write_text(old.rstrip() + head + "\n" + "\n".join(lines) + "\n")
            _write(_spare(file), there.read_text())
            link = file.with_suffix(".link")
            link.unlink(missing_ok=True)
            link.symlink_to(there)
            os.replace(link, file)
        return True
    except OSError:
        return False                    # what was not moved stays where it was


def moved() -> bool:
    return options.LEARNED.is_symlink()


# ---- for the installer -------------------------------------------------------------------------------
def app() -> Path | None:
    return next((p for p in (Path("/Applications/Obsidian.app"), Path.home() / "Applications/Obsidian.app") if p.exists()), None)


def get_obsidian(say=print) -> None:
    """From its makers, only the exact file Homebrew's public list names, and only when macOS itself trusts the app."""
    import hashlib

    import catalog
    import installer
    it = catalog.find("Obsidian")
    if not it["sha256"]:
        raise OSError("the list has no checksum for Obsidian")
    say(f"getting Obsidian {it['version']} from its makers")
    with tempfile.TemporaryDirectory() as t:
        file = Path(t) / "Obsidian.dmg"
        with urllib.request.urlopen(it["url"], timeout=60) as source, file.open("wb") as out:
            while piece := source.read(1 << 20):
                out.write(piece)
        with file.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != it["sha256"]:
                raise OSError("the download is not the file it should be")
        to = Path("/Applications") if os.access("/Applications", os.W_OK) else Path.home() / "Applications"
        to.mkdir(exist_ok=True)
        installer.install(str(file), "Obsidian", to=to)


def new_vault(path: Path, running=None) -> Path:
    """A folder is all a vault is. It is also put on Obsidian's own list, so that it opens there at once; never while Obsidian runs,
    because it would write over that list. Without the list: in Obsidian, "Open folder as vault"."""
    path.mkdir(parents=True, exist_ok=True)
    (path / ".obsidian").mkdir(exist_ok=True)
    if running is None:
        running = subprocess.run(["/usr/bin/pgrep", "-x", "Obsidian"], capture_output=True).returncode == 0
    file = options.OBSIDIAN_CONFIG
    try:
        d = json.loads(file.read_text()) if file.exists() else {}
        if not running and isinstance(d, dict) and not d.get("vaults"):
            d["vaults"] = {secrets.token_hex(8): {"path": str(path), "ts": int(time.time() * 1000), "open": True}}
            file.parent.mkdir(parents=True, exist_ok=True)
            part = file.with_suffix(".part")
            part.write_text(json.dumps(d))
            part.replace(file)
    except (OSError, ValueError):
        pass
    return path


def set_up(say=print, get=get_obsidian, have=app) -> bool:
    start()
    if not have():
        try:
            get(say)
        except Exception as e:
            say(f"Obsidian could not be installed ({e}). Your memory is in Orbit's own folder; try again later with ./setup.sh --obsidian")
            return False
    vault = options.find_vault(options.load_settings().get("obsidian", "auto"))
    if vault is None:
        vault = new_vault(Path.home() / "Orbit Brain")
        options.SETTINGS.write_text(json.dumps(options.load_settings() | {"obsidian": str(vault)}, ensure_ascii=False, indent=2))
        options.SETTINGS.chmod(0o600)
        say(f"made a vault: {vault}")
    if not move(vault):
        say("the vault can't be written to, so the memory stays in Orbit's own folder")
        return False
    say(f"Orbit's memory and brain are in {vault.name}/{FOLDER}")
    return True
