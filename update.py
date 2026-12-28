"""A new version over an old one: looks what is there, closes the old Orbit, keeps a copy of what belongs to the person, and checks the result.
setup.sh runs it; running it again changes nothing. Only what is proven to be Orbit's by its exact path is ever touched.

python update.py look            what of Orbit is on this Mac. Changes nothing
python update.py before          closes an open Orbit (asks first), ends helpers whose Orbit is gone, copies the person's data, clears marks nobody owns
python update.py close           only the closing.  --yes: he was asked already.  --folder <folder>: the Orbit in that folder
python update.py app             builds Orbit.app if it has to be a new one, and prints where it is
python update.py check           is everything whole, and does it answer?
python update.py restore [name]  puts a copy of the data back, the newest if none is named
python update.py back            the code before comes back, while it is kept. For Orbits from the setup window; a git copy has git for that
python update.py starts, take    for setup.sh: does the new code start at all? Then it takes its place

Orbit never had anything else that starts by itself or lies somewhere else: no LaunchAgents, LaunchDaemons, Containers or Preferences, so nobody looks for them here.
"""
from __future__ import annotations

import contextlib
import ctypes
import errno
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
PLACE = HERE.with_name(HERE.name.removesuffix(".new")) if (HERE / ".orbit-folder").exists() else HERE      # the setup window prepares a new version beside its place, see "the code before"
DATA = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
PLACES = (Path("/Applications"), Path.home() / "Applications")      # the same as in app/make_app.py
TRASH = "/usr/bin/trash"
WINDOW = os.environ.get("ORBIT_WINDOW") == "1"
OPEN = "Orbit is open. Quit it from its menu, then run setup again."



def tell(text: str, exactly: str = "") -> None:
    """Said to the user, and logged with the exact paths and numbers. A run without work leaves no line."""
    print("  " + text)
    with contextlib.suppress(OSError), open(DATA / "updates.log", "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}{' ' + exactly if exactly else ''}\n")


def code(folder: Path = HERE) -> str:
    """A mark of the code itself, because the number in the app only changes with the app."""
    h = hashlib.sha256()
    for f in sorted([*folder.glob("*.py"), *folder.glob("*.sh")]):
        h.update(f.name.encode() + f.read_bytes())
    return h.hexdigest()[:8]


# ---- the programs ------------------------------------------------------------------------------------------------------
PARTS = "overlay|mouth_server|listener_server|second_server|local_server|mac_mcp|call_sharing|share|crew_mcp|crew_hook"       # none of these is of use without the program that started it
OWN = ("orbit-ear", "orbit-hear", "orbit-chat")
PATIENCE = {"open": 25.0, "after": 5.0, "helper": 6.0}      # seconds. An Orbit that is told to go is gone after four, whatever hangs


class Proc(NamedTuple):
    pid: int
    parent: int
    start: str
    command: str
    what: str = ""             # app, main, a part, or "busy": something of Orbit's that works on its own, a film for instance
    folder: str = ""


def table() -> dict[int, Proc]:
    out = subprocess.run(["/bin/ps", "-Axww", "-o", "pid=,ppid=,lstart=,command="], capture_output=True, text=True, errors="replace", env={"LC_ALL": "C"}, timeout=10).stdout
    rows = (line.split(None, 7) for line in out.split("\n"))
    return {int(r[0]): Proc(int(r[0]), int(r[1]), " ".join(r[2:7]), r[7]) for r in rows if len(r) == 8}


def works_in(pids: list[int]) -> dict[int, str]:
    """The folder each of them works in, because Orbit itself is started as "main.py", without a path."""
    if not pids:
        return {}
    out = subprocess.run(["/usr/sbin/lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(map(str, pids))], capture_output=True, text=True, timeout=20).stdout
    found, pid = {}, 0
    for line in out.splitlines():
        if line[:1] == "p":
            pid = int(line[1:])
        elif line[:1] == "n":
            found[pid] = line[1:]
    return found


def holder() -> int:
    """The program that has the lock every open Orbit holds on this data; 0 = nobody, -1 = somebody who can't be named."""
    try:
        with open(DATA / "agent.lock") as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return 0
    except FileNotFoundError:
        return 0
    except OSError:
        out = subprocess.run(["/usr/sbin/lsof", "-t", DATA / "agent.lock"], capture_output=True, text=True, timeout=20).stdout.split()
        return int(out[0]) if out else -1


def says(app: Path, key: str) -> str:
    try:
        return str(plistlib.loads((app / "Contents/Info.plist").read_bytes()).get(key, ""))
    except Exception:  # noqa: BLE001 - a damaged file raises the XML reader's own error, which is no ValueError
        return ""


def apps() -> dict[Path, str]:
    """Every app that was made for an Orbit, whatever it is called now, and its folder."""
    return {a: f for p in PLACES if p.is_dir() for a in sorted(p.glob("*.app")) if (f := says(a, "OrbitFolder"))}


def gone(folder: str) -> bool:
    """Moved or deleted. A disk that is only not plugged in doesn't count."""
    return bool(folder) and not folder.startswith("/Volumes/") and not Path(folder, "main.py").exists()


def folders(mine: Path, made: dict[Path, str]) -> list[str]:
    every = [str(mine), *made.values(), str(Path.home() / ".orbit-app")]
    return list(dict.fromkeys([*every, *(os.path.realpath(f) for f in every)]))


PYTHON = r"(?P<py>/.*?/[Pp]ython[\d.]*)(?: -\S+)* "       # a real one, looked at below: "vim /x/overlay.py" is no Orbit
MAIN = re.compile(r"(?:.*/)?[Pp]ython[\d.]*(?: -\S+)* main\.py(?: |$)")


def name(p: Proc, where: list[str], made: dict[Path, str]) -> Proc:
    """What of Orbit is it? By its exact path, never by a word in its name."""
    for app, folder in made.items():
        if p.command == f"{app}/Contents/MacOS/Orbit":
            return p._replace(what="app", folder=folder)
    for f in where:
        if any(p.command == f"{f}/native/{n}" or p.command.startswith(f"{f}/native/{n} ") for n in OWN):
            return p._replace(what="ears", folder=f)
        if f"/{Path(f).name}/" not in p.command:
            continue
        if (m := re.match(PYTHON + re.escape(f) + r"/(\w+)\.py(?: |$)", p.command[:900])) and os.path.isfile(m["py"]):
            return p._replace(what="main" if m[2] == "main" else m[2] if re.fullmatch(PARTS, m[2]) else "busy", folder=f)
        if p.parent == 1 and f'"{f}/mac_mcp.py"' in p.command and " --input-format stream-json " in p.command:
            return p._replace(what="mind", folder=f)            # her own Claude Code, which stayed behind
    # Its folder is gone, but it runs with the Python that setup made for the voice or the ears
    if (m := re.match(re.escape(str(DATA)) + r"/(?:tts|ears)-venv/bin/python(?: -\S+)* (/.*?)/(?:mouth|listener|second|local)_server\.py(?: |$)", p.command)) and gone(m[1]):
        return p._replace(what="helper", folder=m[1])
    return p


class Seen(NamedTuple):
    open: list[Proc]           # an Orbit somebody uses, that works with this folder or this data
    others: list[Proc]         # one with a folder and data of its own: it disturbs nobody
    left: list[Proc]           # parts whose Orbit is gone
    busy: list[Proc]
    all: dict[int, Proc]


def seen(mine: Path = PLACE) -> Seen:
    made = apps()
    where, lock = folders(mine, made), holder()
    now = {k: name(p, where, made) if k != os.getpid() else p for k, p in table().items()}
    bare = [k for k, p in now.items() if not p.what and (k == lock or MAIN.match(p.command[:900]))]
    for k, cwd in works_in(bare).items():
        if k == lock or cwd in where:
            now[k] = now[k]._replace(what="main", folder=cwd)

    def above(p: Proc) -> list[Proc]:
        way = [p]
        while (up := now.get(way[-1].parent)) and up.pid > 1 and up not in way:
            way.append(up)
        return way
    mains = [p for p in now.values() if p.what == "main"]
    alone = [p for p in now.values() if p.what == "app" and not any(m.parent == p.pid for m in mains)]       # just starting
    ours = {str(mine), os.path.realpath(mine)}
    used = [p for p in mains + alone if p.folder in ours or p.pid == lock]
    left, busy = [], []
    for p in now.values():
        way = above(p) if p.what not in ("", "main", "app") else []
        if way and way[-1].what == "busy":
            busy += [way[-1]] if way[-1] not in busy and way[-1].folder in ours else []
        elif way and way[-1].parent == 1 and all(w.what and w.what not in ("main", "app") for w in way):
            left.append(p)
    if lock == -1 and not used:
        used = [Proc(-1, 1, "", "?", "main", "")]
    return Seen(used, [p for p in mains + alone if p not in used], left, busy, now)


def still(of: list[Proc]) -> list[Proc]:
    """Those still running. macOS gives a number away again, so start and command must be the same."""
    now = table()
    return [p for p in of if (q := now.get(p.pid)) and (q.start, q.command) == (p.start, p.command)]


def end(p: Proc, sig: int) -> None:
    if p.pid > 1 and still([p]):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(p.pid, sig)


def wait(of: list[Proc], secs: float) -> list[Proc]:
    """Those that are still there after so many seconds."""
    until = time.monotonic() + secs
    while (rest := still(of)) and time.monotonic() < until:
        time.sleep(0.2)
    return rest


def under(top: list[Proc], all_: dict[int, Proc]) -> list[Proc]:
    out = list(top)
    for p in out:
        out += [c for c in all_.values() if c.parent == p.pid and c not in out]
    return out


def asked() -> bool:
    if "--yes" in sys.argv:
        return True
    if WINDOW or not sys.stdin.isatty():
        return False
    print("  Orbit is open. Close it now? What it is doing stops. [Y/n] ", end="", flush=True)
    return sys.stdin.readline().lower() in ("\n", "y\n", "yes\n")        # no line at all is a no


def close(mine: Path = PLACE, may=asked) -> None:
    """The open Orbit goes the way its own menu ends it, and only if the user agrees. Then the parts nobody owns, by their number, checked again right before."""
    s = seen(mine)
    if s.busy:
        raise SystemExit(f"Orbit is still at work on something ({re.search(r'(\w+)[.]py', s.busy[0].command)[1]}). Let it finish, then run setup again.")
    if s.open:
        if s.open[0].pid < 0 or not may():
            raise SystemExit(OPEN)
        family = [p for p in under(s.open, s.all) if p.what]
        for p in s.open:
            up = s.all.get(p.parent)
            # The app hands SIGTERM on as the same signal its menu uses; without the app Orbit gets that one itself.
            end(up, signal.SIGTERM) if up and up.what == "app" else end(p, signal.SIGTERM if p.what == "app" else signal.SIGINT)
        tops = [*s.open, *(s.all[p.parent] for p in s.open if p.parent in s.all and s.all[p.parent].what == "app")]
        if wait(tops, PATIENCE["open"]):
            raise SystemExit("Orbit is open and does not close. If it shows a message, answer it. Else restart your Mac. Then run setup again.")
        wait(family, PATIENCE["after"])
        tell("Orbit is closed.", ", ".join(f"{p.folder} number {p.pid}" for p in s.open))
        s = seen(mine)
    if s.left:
        for sig in (signal.SIGTERM, signal.SIGKILL):          # one that hangs too deep to hear SIGTERM would hold up every setup after this
            for p in (rest := still(s.left)):
                end(p, sig)
            if not wait(rest, PATIENCE["helper"]):
                break
        tell(f"{len(s.left)} part{'s' * (len(s.left) > 1)} of an Orbit that is gone {'were' if len(s.left) > 1 else 'was'} still running. Ended.", ", ".join(f"{p.folder}/{p.what} number {p.pid}" for p in s.left))
    if (s := seen(mine)).open or s.left:
        raise SystemExit(OPEN if s.open else "A part of an old Orbit does not end. Restart your Mac, then run setup again.")


# ---- what nobody owns any more --------------------------------------------------------------------------------------------
# Marks an open Orbit leaves for its own other programs. They hold nothing. Lock files stay: the lock itself goes with its program, and an empty file locks nobody
# out. "mic_was" stays too: with it the next Orbit gives the user's own microphone back.
MARKS = ("crew.sock", "halt", "asked", "talking", "hurry", "interpret", "may_install", "request.now", "hands.alive", "hands.at", "hands.off", "hung", "song.on", "clips.on", "voice_note", "ear_kept")


def stale() -> list[Path]:
    """Only asked while no Orbit uses this data."""
    out = [DATA / m for m in MARKS if (DATA / m).exists()]
    now = table()
    for door in Path(tempfile.gettempdir()).glob("orbit-*.sock"):
        m = re.fullmatch(r"orbit-(?:face|jobs)-(\d+)\.sock", door.name)
        if m and int(m[1]) not in now:
            out.append(door)
    return out


def trash(*what: Path) -> bool:
    try:
        return subprocess.run([TRASH, "-s", *what], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---- a copy of what belongs to the person --------------------------------------------------------------------------------
KEPT = DATA / "backups"
NOT = {"voices", "localmind", "tts-venv", "ears-venv", "python", "python.part", "turn", "vad", "art", "logs", "acks", "backups", *MARKS}       # can be had again, or say nothing about the user
MOST = 200_000_000            # bytes: a single file above this is named instead of copied


def his() -> tuple[dict[str, Path], dict[str, str], list[str]]:
    """Everything in the folder that isn't on the list above, so that something new is never forgotten: (name: file, name: where a link leads, left out)."""
    files, links, out = {}, {}, []
    for top, inside, names in os.walk(DATA):
        rel = Path(top).relative_to(DATA)
        if rel == Path("."):
            inside[:] = [d for d in inside if d not in NOT and (d[0] != "." or d == ".claude")]
            names = [n for n in names if n not in NOT]
        for d in [d for d in inside if Path(top, d).is_symlink()]:
            links[str(rel / d)] = os.readlink(Path(top, d))
        for n in names:
            f = Path(top, n)
            if n.endswith((".log", ".sock", ".lock", ".part", "-shm")) or n in ("memory.copy.db", ".DS_Store"):
                continue
            if f.is_symlink():
                links[str(rel / n)] = os.readlink(f)            # the user's own note, in Obsidian for instance: its text is copied, the link stays
            if not f.is_file():
                continue
            if f.stat().st_size > MOST:
                out.append(str(rel / n))
            else:
                files[str(rel / n)] = f
    return files, links, out


def copies() -> list[Path]:
    """Finished copies, oldest first."""
    return sorted(d for d in KEPT.glob("20*") if (d / "what.json").is_file())


def digest(f: Path) -> str:
    with f.open("rb") as s:
        return hashlib.file_digest(s, "sha256").hexdigest()


def back_up() -> Path | None:
    """None: there is nothing to copy yet, or the newest copy says the same already. A copy is there whole or not at all."""
    files, links, left_out = his()
    if not files:
        return None
    was = {n: digest(f) for n, f in files.items()}
    if (old := copies()) and json.loads((old[-1] / "what.json").read_text()).get("files") == was:
        return None
    KEPT.mkdir(mode=0o700, exist_ok=True)
    KEPT.chmod(0o700)
    part, at = KEPT / ".part", KEPT / time.strftime("%Y-%m-%d-%H%M%S")
    while at.exists():                                     # two in one second
        at = at.with_name(at.name + "+")
    shutil.rmtree(part, ignore_errors=True)
    try:
        part.mkdir(mode=0o700)
        for n, f in files.items():
            to = part / n
            to.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(f, to)
            to.chmod(0o600)
            if digest(to) != was[n]:
                raise SystemExit("The copy of your data did not come out right, so nothing was changed. Run setup again.")
        if (part / "memory/memory.db-wal").exists():            # an Orbit that crashed left its last pages beside the memory: in the copy they go in
            with contextlib.suppress(sqlite3.Error), contextlib.closing(sqlite3.connect(part / "memory/memory.db")) as c:
                c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        (part / "what.json").write_text(json.dumps({"files": was, "links": links, "left out": left_out}, indent=1, ensure_ascii=False))
        part.rename(at)
    except OSError as e:
        why = "There is no space left for a copy of your data" if e.errno in (errno.ENOSPC, errno.EDQUOT) else f"Your data could not be copied ({e.strerror}: {Path(e.filename or '').name})"
        raise SystemExit(f"{why}, so nothing was changed.")
    finally:
        shutil.rmtree(part, ignore_errors=True)
    for d in copies()[:-3]:
        trash(d)
    for n in left_out:
        print(f"  {n} is too big to be copied. It stays where it is.")
    return at


def restore(which: str = "") -> None:
    at = next((d for d in reversed(copies()) if which in ("", d.name)), None)
    if not at:
        raise SystemExit("There is no such copy. These are here: " + (", ".join(d.name for d in copies()) or "none"))
    if seen().open:
        raise SystemExit("Orbit is open. Quit it from its menu first.")
    names = json.loads((at / "what.json").read_text())["files"]
    files = {n: at / n for n in names if (at / n).is_file()}
    if copy := back_up():
        print(f"  How it was until now is kept in {copy}")
    for f in (DATA / "memory").glob("memory.db-*"):         # they belong to the memory that goes now
        f.unlink()
    for n, f in files.items():
        to = (DATA / n).resolve()                               # through a link, into the user's own note
        to.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        new = to.with_name(to.name + ".part")
        shutil.copyfile(f, new)
        new.chmod(0o600)
        new.replace(to)
    print(f"  {len(files)} files are back as they were in {at.name}.")


def before() -> None:
    close()
    if DATA.is_dir() and (copy := back_up()):
        tell(f"Your settings, memory and notes are copied: {copy}")
    old = stale()
    for f in old:
        with contextlib.suppress(OSError):
            f.unlink()
    if old:
        tell(f"{len(old)} mark{'s' * (len(old) > 1)} of an earlier Orbit cleared away.", ", ".join(map(str, old)))


# ---- the code before ----------------------------------------------------------------------------------------------------
# The setup window puts a new version in "<folder>.new" and sets everything up there, with its own copy of the Python packages. The working Orbit stays
# untouched in its place all that time. When the new one is whole and has been tried, the two change places in one step of the file system: whenever the Mac
# goes off, a whole Orbit is in its place. The old one waits in "<folder>.before". A new one that does not start is put aside for it (main.py), until it has answered once.
NEW, BEFORE = PLACE.with_name(PLACE.name + ".new"), PLACE.with_name(PLACE.name + ".before")
TRYING = ".orbit-trying"        # lies in a version that has not answered yet. In it: how many starts in a row failed


def good(folder: Path) -> bool:
    """An Orbit that was set up to its end and has worked."""
    return (folder / ".orbit-folder").exists() and (folder / "main.py").exists() and os.access(folder / ".venv/bin/python", os.X_OK) and not (folder / TRYING).exists()


def swap(a: Path, b: Path) -> None:
    """Two folders change their names in one step (RENAME_SWAP)."""
    if ctypes.CDLL(None, use_errno=True).renamex_np(os.fsencode(a), os.fsencode(b), 2):
        raise OSError(n := ctypes.get_errno(), os.strerror(n), str(a))


def clear(folder: Path) -> None:
    if folder.exists():
        trash(folder) or shutil.rmtree(folder)


def starts() -> None:
    """Every file can be read, and everything the start needs is there. Nothing opens: app.py only starts Orbit when it is the main program."""
    for f in HERE.glob("*.py"):
        compile(f.read_bytes(), str(f), "exec")
    subprocess.run([sys.executable, "-I", "-B", "-c", "import runpy, sys; sys.path.insert(0, sys.argv[1]); runpy.run_path(sys.argv[1] + '/app.py', run_name='trial')", HERE], check=True, timeout=300)


def at_home() -> None:
    """The programs in .venv/bin (yt-dlp, pip) name their Python by its full path, and that was the folder they were made in."""
    for f in (NEW / ".venv/bin").iterdir():
        if f.is_file() and not f.is_symlink() and os.fsencode(NEW) in (text := f.read_bytes()):
            f.write_bytes(text.replace(os.fsencode(NEW), os.fsencode(PLACE)))


def take() -> None:
    """The new one goes to its place, and the place is printed. The last version that has worked is kept, never one that nobody has seen working."""
    if HERE == NEW:
        (NEW / TRYING).write_text("0")
        at_home()
        if not good(BEFORE):
            (PLACE / TRYING).unlink(missing_ok=True)            # nobody has seen that one working, but there is no better one
        os.sync()                                               # all of it is on the disk before anything depends on it
        if good(PLACE):
            clear(BEFORE)                                       # the one from two versions ago
            NEW.rename(BEFORE)
            swap(PLACE, BEFORE)
        elif PLACE.exists():
            if not good(BEFORE):
                (NEW / TRYING).unlink()                         # nothing to go back to
            swap(PLACE, NEW)
            clear(NEW)
        else:
            (NEW / TRYING).unlink()
            NEW.rename(PLACE)
    print(PLACE)


def back() -> bool:
    """False: there is none. The one that goes is put where the other was, so nothing is lost."""
    if not good(BEFORE):
        return False
    swap(PLACE, BEFORE)
    with contextlib.suppress(OSError):
        shutil.copyfile(BEFORE / "setup.log", PLACE / "setup.log")          # why it went back is in there
    tell("The Orbit from before is back.", f"code {code(PLACE)}, the other one, {code(BEFORE)}, is in {BEFORE}")
    return True


def being_set_up() -> bool:
    try:
        with open(DATA / "setup.lock", "r+") as f:
            fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)       # the kind zsh uses
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def instead() -> None:
    """For main.py: this new version did not start. The one before takes its place and starts now, as the same program, so that Orbit.app goes on watching it.
    Comes back only when there is none, or when an Orbit is open or being set up."""
    if being_set_up() or holder() or not back():               # never under an Orbit that is open
        return
    said = 'display alert "The new Orbit did not start" message "The one you had before is back and opens now. Nothing is lost."'
    with contextlib.suppress(OSError):
        subprocess.Popen(["/usr/bin/osascript", "-e", said], stdin=subprocess.DEVNULL)
    os.chdir(PLACE)                                             # this program still stood in the folder that went
    py = str(PLACE / ".venv/bin/python")
    os.execv(py, [py, "main.py", *sys.argv[1:]])


# ---- the app ------------------------------------------------------------------------------------------------------------
# Never change app/make_app.py, not by a letter: its own text is part of what decides whether an app is still the right one, and a new app has no permissions.
def mend(place: Path) -> None:
    """After the Mac went off while an app was changed: whichever is whole takes the place."""
    app, old = place / "Orbit.app", place / ".orbit-old/Orbit.app"
    if old.exists() and not app.exists():
        old.rename(app)
    if old.exists():
        trash(old) or shutil.rmtree(old)                        # it can be built again at any time
    for d in place.glob(".orbit-*"):                            # also what an earlier setup left half built
        if d.name in (".orbit-old", ".orbit-new") or {f.name for f in d.iterdir()} <= {"Orbit.app"}:
            shutil.rmtree(d)


def put(app: Path, build) -> None:
    """The new one is built and checked beside the old one. The old one steps aside, the new one goes in, and only then the old one goes."""
    new, old = app.parent / ".orbit-new/Orbit.app", app.parent / ".orbit-old/Orbit.app"
    try:
        new.parent.mkdir()
        build(new)
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", new], check=True, capture_output=True)
        if app.exists():
            old.parent.mkdir()
            app.rename(old)
        new.rename(app)
    finally:
        mend(app.parent)


def fits(app: Path, make) -> bool:
    """The question make_app.py asks itself before it builds."""
    return (app / "Contents/MacOS/Orbit").exists() and make.owner(app) == str(HERE) and make.says(app, "OrbitMade") == make.version()


def app() -> None:
    sys.path.insert(0, str(HERE / "app"))
    import make_app as make
    for p in PLACES:
        if os.access(p, os.W_OK):
            mend(p)
    where = make.place(PLACES)
    was = where.exists()
    if not (same := fits(where, make)):
        put(where, make.build)
    print("same" if same else "changed" if was else "first")
    print(where)


# ---- looking and checking --------------------------------------------------------------------------------------------------
def entry() -> str:
    """The folder of the Orbit that Claude Code calls, "" when it knows none."""
    with contextlib.suppress(OSError, ValueError, AttributeError, TypeError, IndexError):
        place = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"
        return str(Path(json.loads(place.read_text())["mcpServers"]["orbit"]["args"][-1]).parent) if "crew_mcp.py" in place.read_text() else ""
    return ""


def settings() -> dict | None:
    """None: there, but it can't be read."""
    try:
        s = json.loads((DATA / "settings.json").read_text())
        return s if isinstance(s, dict) else None
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None


def version(p: Proc, all_: dict[int, Proc]) -> str:
    """Of an open Orbit: the number of the app it was started with, or of the app made for its folder, and the mark of its code, both as they are on the disk now."""
    if not p.folder:
        return ""
    own = next((Path(q.command.removesuffix("/Contents/MacOS/Orbit")) for q in (p, all_.get(p.parent)) if q and q.what == "app"), None)
    app = own or next((a for a, f in apps().items() if f == p.folder), None)
    number = says(app, "CFBundleShortVersionString") if app else ""
    return (f", version {number}" if number else "") + (f", code {code(Path(p.folder))}" if Path(p.folder, "main.py").exists() else "")


def look() -> None:
    s, line = seen(), lambda a, b: print(f"  {a:9} {b}")
    for a, f in apps().items():
        line("app", f"{a}, {says(a, 'CFBundleIdentifier')}, version {says(a, 'CFBundleShortVersionString')} built {says(a, 'OrbitMade') or 'before 0.2'}, for {f}" + (" (this folder)" if f == str(PLACE) else " (that folder is gone)" if gone(f) else ""))
    for p in s.open:
        line("open", f"{p.folder or 'an Orbit I cannot place'}, number {p.pid}{version(p, s.all)}")
    for p in s.others:
        line("open", f"{p.folder}, number {p.pid}{version(p, s.all)}: another Orbit with its own data. It is left alone")
    for p in s.busy:
        line("at work", f"{p.command[-80:]}, number {p.pid}")
    for p in s.left:
        line("left over", f"{p.what} from {p.folder}, number {p.pid}, since {p.start}")
    for p in s.all.values():
        if p.what in ("crew_mcp", "crew_hook") and p not in s.left:
            line("Claude", f"a Claude Code that is open uses {p.what}.py from {p.folder}. It gets the new one when it is opened again")
    if not s.open:
        for f in stale():
            line("mark", f"{f}: its Orbit is gone")
    if (HERE / "main.py").exists():
        line("code", f"{HERE}, {code()}")
    if good(BEFORE):
        line("before", f"{BEFORE}, {code(BEFORE)}. It can come back: update.py back")
    if (db := DATA / "memory/memory.db").exists():
        line("memory", f"version {pragma(db, 'user_version')}, {'whole' if sound(db) else 'damaged'}. It stays")
    if have := [n for n in ("voices", "localmind", "turn", "vad", "art", "tts-venv", "ears-venv", "python") if (DATA / n).exists()]:
        line("models", f"{', '.join(have)} in {DATA}. They stay; install.py replaces only what is older or damaged")
    if (conf := settings()) is None:
        line("settings", "can't be read")
    elif conf.get("open_at_login"):
        line("login", "Orbit opens by itself, as its settings say. The list macOS keeps is in System Settings > General > Login Items")
    if f := entry():
        line("Claude", f"Claude Code calls the Orbit in {f}" + (": that folder is gone" if gone(f) else ""))
    for d in copies():
        line("copy", str(d))


def pragma(db: Path, what: str) -> str:
    """Read only. Without open pages beside it nothing else is even created. "" = it can't be read."""
    how = "mode=ro" if db.with_name(db.name + "-wal").exists() else "immutable=1"
    try:
        with contextlib.closing(sqlite3.connect(f"{db.resolve().as_uri()}?{how}", uri=True)) as c:
            return str(c.execute(f"PRAGMA {what}").fetchone()[0])
    except sqlite3.Error:
        return ""


def sound(db: Path) -> bool:
    return pragma(db, "quick_check") == "ok"


def quick() -> tuple[bool | None, str]:
    """The same trial install.py gives a new quick brain."""
    if (settings() or {}).get("local_mind") is False:
        return True, "switched off in the settings"
    import install
    if not install.BRAIN[0]:
        return True, "none on this Mac: it has too little memory for one"
    wrong = install.trial(DATA / "localmind" / install.BRAIN[2])
    return (None, "it can't be tried right now") if wrong is None else (not wrong, wrong or "it understands easy orders")


def voice() -> tuple[bool | None, str]:
    """One word becomes a sound file. Nothing is heard."""
    import film
    with tempfile.TemporaryDirectory(prefix="orbit-check-") as t:
        try:
            film.speak([("Ready.", "en", Path(t) / "a.wav")], stop=lambda: False, voices={"en": {"": {"path": ""}}})
        except Exception as e:  # noqa: BLE001 - whatever it is, it did not speak
            return False, f"it did not speak ({e})"
    return True, "it speaks"


def check() -> int:
    """How many things are not right. That nobody is signed in to Claude Code is told, but doesn't count: that is the user's choice."""
    bad: list[str] = []

    def line(good: bool | None, what: str, counts: bool = True) -> None:
        bad.extend([what] * (good is False and counts))
        print(f"  {'ok        ' if good else 'not ok    ' if good is False else 'can’t tell'}  {what}", flush=True)
    sys.path[:0] = [str(HERE), str(HERE / "app")]
    import make_app as make
    s, all_ = seen(), apps()
    mine = [a for a, f in all_.items() if f == str(HERE)]
    line(len(mine) == 1 and fits(mine[0], make) and subprocess.run(["/usr/bin/codesign", "--verify", "--strict", mine[0]], capture_output=True).returncode == 0,
         f"Orbit.app: {mine[0]}" if len(mine) == 1 else f"Orbit.app: {len(mine)} are made for this folder")
    if other := [a for a in all_ if a not in mine]:
        line(False, "another Orbit is on this Mac: " + ", ".join(f"{a} for {all_[a]}" for a in other) + ". Only one of them should be open", counts=False)
    line(not s.left and len(s.open) < 2, "no old part is running" if not s.left and len(s.open) < 2 else f"still running: {len(s.left)} old parts, {len(s.open)} Orbits")
    part = lambda p: p.command.removeprefix(p.folder + "/native/").split()[0] if p.what == "ears" else p.what
    parts = [part(p) for p in s.all.values() if p.what and p not in s.left]
    each = [[part(p) for p in under([o], s.all) if p.what] for o in s.open + s.others]        # one Orbit with two listeners counts, also while the other Orbit has none
    twice = [w for w in ("orbit-ear", "orbit-hear", "listener_server", "local_server", "mouth_server") if parts.count(w) > max(1, len(s.open) + len(s.others)) or any(o.count(w) > 1 for o in each)]
    line(not twice, "nothing runs twice" if not twice else "running twice: " + ", ".join(twice))
    r = subprocess.run([sys.executable, HERE / "install.py", "--check"], capture_output=True, text=True, env=os.environ | {"ORBIT_HOME": str(DATA)})
    line(r.returncode == 0, "voices and models are whole and in their places" if r.returncode == 0 else "voices and models: missing or damaged: " + ", ".join((r.stdout or r.stderr).split("\n")[:6]).strip(", "))
    line(settings() is not None, "the settings can be read" if settings() is not None else f"{DATA / 'settings.json'} can't be read. Orbit keeps it aside and starts without: choose again, or put a copy back")
    db = DATA / "memory/memory.db"
    line(sound(db) if db.exists() else True, ("the memory is whole" if sound(db) else "the memory is damaged. Orbit repairs it from its own copy when it opens") if db.exists() else "the memory is empty: it begins with the first talk")
    for what, trial in (("the quick brain", quick), ("the voice", voice)):
        try:
            good, said = (None, "Orbit is open and uses it") if s.open else trial()
        except Exception as e:  # noqa: BLE001
            good, said = False, f"{type(e).__name__}: {e}"
        line(good, f"{what}: {said}")
    said = subprocess.run(["/bin/zsh", "-f", HERE / "setup.sh", "--account"], capture_output=True, text=True).stdout
    here, account = "claude=1" in said, "account=1" in said
    line(here and account if said else None, "Claude Code is there and signed in" if account else "Claude Code is there, nobody is signed in" if here else "Claude Code is not there", counts=False)
    if f := entry():
        line(not gone(f), "Claude Code calls this Orbit" if f == str(HERE) else f"Claude Code calls the Orbit in {f}" + (": that folder is gone" if gone(f) else ""), counts=gone(f))
    line(None, "what macOS allows Orbit: only Orbit itself can see that. It shows what is missing when it opens")
    if bad:
        print("  To go back to the version before: docs/SETUP.md, “Back to the version before”." if not WINDOW else f"! {bad[0]}")
    return len(bad)


def main() -> None:
    what, *more = [a for a in sys.argv[1:] if not a.startswith("--")] or ["look"]
    if what == "close":
        return close(Path(more[0]).resolve() if "--folder" in sys.argv else PLACE)
    if what == "stray":                     # for setup.sh: does Claude Code call an Orbit whose folder is gone?
        raise SystemExit(not gone(entry()))
    if what == "restore":
        return restore(*more[:1])
    if what == "back":
        if "--quiet" not in sys.argv:                           # setup.sh has closed it already
            close()
        if not back():
            raise SystemExit("There is no version before this one here. In a git copy: git checkout the one you had, then ./setup.sh")
        return None
    if what == "done":                      # the last thing setup.sh does
        with contextlib.redirect_stdout(None):
            return tell(f"setup finished, code {code()}, " + ("not everything is right, see setup.log" if more else "everything is right"), str(HERE))
    if what == "check":
        raise SystemExit(bool(check()))
    {"look": look, "before": before, "app": app, "starts": starts, "take": take}.get(what, lambda: sys.exit(__doc__))()


if __name__ == "__main__":
    main()
