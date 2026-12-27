"""The list of protected actions, for the user to read: when, what kind, whether Orbit asked, the answer and what came of it. One line each in
~/.orbit/guarded.jsonl, which only the user's account can open; when it is full the older half goes. It holds no command, text, address, name
or spoken word: the kind comes from the closed list below, anything else is written as "something else". The program itself never reads it,
and it is sent nowhere. "guard_list": false in settings.json switches it off (Orbit can't write there herself).
.venv/bin/python -I guarded.py [how many]     shows it"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
FILE, MOST = "guarded.jsonl", 200_000         # about 1,500 lines
PAYS, SENDS, RUNS, TYPED, RULE, ASKED, ADDRESS, HIS_OWN = ("pays, or can't be taken back", "sends something", "opens a file that runs", "types a command in Terminal", "a new standing rule", "asks him first", "tells a website something", "runs one of your Shortcuts")
KINDS = {PAYS, SENDS, RUNS, TYPED, RULE, ASKED, ADDRESS, HIS_OWN, "removes or moves files", "changes who may do what", "writes to a disk directly", "ends programs or the session", "runs by itself later",
         "reaches somebody else", "writes to a file outside this folder", "downloads something and runs a program", "removes files from inside a script", "sends data to a website",
         "hides what it does", "runs something that can't be seen here", "removes files or changes the Mac from inside a script", "runs a new script too long to look through", "too long to be checked",
         "deletes what is stored in a database", "switches off something that protects this Mac", "replaces parts of Orbit itself", "publishes or changes something online", "installs a program from an address",
         "puts a password or a key into an address", "puts what I know about you into an address", "puts a whole text into an address",
         "touches keys or sign-ins", "changes settings that protect you", "tells the Mac to do something", "git or defaults", "could not be read"}       # from "removes or moves files" on these are the words of safety.why
WENT = {"done", "no change seen", "not done", "stopped", "not known"}
_open: dict = {}                              # the action that is going on; there is never more than one


def kind(why: str) -> str:
    """The reason safety.why gave, without its brackets: the name of a program would say more than the kind."""
    bare = re.sub(r"\s*\(.*$", "", why, flags=re.S)
    bare = "tells the Mac to do something" if bare.startswith("tells the Mac to") else "git or defaults" if re.match(r"(?:git|defaults) \w+$", bare) else bare
    return bare if bare in KINDS else "something else"


def on() -> bool:
    try:
        return json.loads((HOME / "settings.json").read_text()).get("guard_list") is not False
    except (OSError, ValueError, AttributeError):
        return True


def write(what: str, asked: bool, answer: str, went: str) -> None:
    """Doesn't raise when the file can't be written: the action itself matters more than this list."""
    try:
        if not on():
            return
        row = {"t": round(time.time()), "kind": what if what in KINDS else "something else", "asked": bool(asked), "answer": answer if answer in ("allowed", "refused", "none") else "none",
               "went": went if went in WENT else "not known"}
        fd = os.open(HOME / FILE, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a+") as f:
            os.fchmod(fd, 0o600)
            f.write(json.dumps(row) + "\n")
            f.flush()
            if f.tell() > MOST:
                f.seek(0)
                rows = f.read().splitlines()
                f.truncate(0)
                f.write("\n".join(rows[len(rows) // 2:]) + "\n")
    except (OSError, ValueError) as e:
        print(f"[guarded: {type(e).__name__}]", file=sys.stderr, flush=True)


def begin(what: str, asked: bool) -> None:
    """A protected action starts. Its line is written once it is known what came of it."""
    close()
    _open.update(what=what, asked=asked, answer="none" if asked else "allowed")


def answered(yes: bool) -> bool:
    if _open:
        _open["answer"] = "allowed" if yes else "refused"
        if not yes:
            close("not done")
    return yes


def close(went: str = "not known") -> None:
    if _open:
        write(_open["what"], _open["asked"], _open["answer"], went)
        _open.clear()


def show(most: int = 40, folder: Path = HOME) -> list[str]:
    rows = []
    for line in (folder / FILE).read_text().splitlines()[-max(1, most):]:
        try:
            r = json.loads(line)
            said = {"allowed": "you allowed it", "refused": "not allowed", "none": "no answer"}[r["answer"]] if r["asked"] else "no question"
            rows.append(f"{time.strftime('%d %b %H:%M', time.localtime(r['t']))}  {r['kind']:42} {said:15} {r['went']}")
        except (ValueError, KeyError, TypeError):
            continue
    return rows


if __name__ == "__main__":
    n = (sys.argv[1:] or ["40"])[0]
    print(*(show(int(n) if n.isdigit() else 40) if (HOME / FILE).exists() else ["Nothing yet."]), sep="\n")
