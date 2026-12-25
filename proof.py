"""Proof that something is really done: cheap looks at the Mac itself, no AI and no picture. Each look answers yes, no, or can't tell."""
from __future__ import annotations

import time
from pathlib import Path

import checking

WAIT = 2.5          # a window or a page may need a moment


def _file(c: dict) -> tuple[bool | None, str]:
    p = Path(str(c["file"])).expanduser()
    if not p.exists():
        return False, f"there is no {p}"
    size = sum(f.stat().st_size for f in list(p.rglob("*"))[:2000] if f.is_file()) if p.is_dir() else p.stat().st_size
    if not size:
        return False, f"{p.name} is empty"
    if c.get("minutes") and time.time() - p.stat().st_mtime > 60 * float(c["minutes"]):
        return False, f"{p.name} is older than {c['minutes']} minutes"
    if c.get("says"):
        try:
            if str(c["says"]) not in p.read_text(errors="strict"):
                return False, f"{p.name} does not say that"
        except (UnicodeDecodeError, OSError):
            return None, f"{p.name} is there ({size} bytes), its text can't be read here"
    return True, f"{p.name}, {size} bytes"


def _text(c: dict) -> tuple[bool | None, str]:
    import watch
    there = watch.text_there(str(c["text"]), str(c.get("app", "")))
    if there is None:
        return None, "the window can't be read"
    return there, "it is on the screen" if there else "it is not on the screen"


def _gone(c: dict) -> tuple[bool | None, str]:
    if str(c["gone"]).startswith(("/", "~")):
        there = Path(str(c["gone"])).expanduser().exists()
    else:
        there = _text({"text": c["gone"], "app": c.get("app", "")})[0]
    return (None, "can't be read") if there is None else (not there, "still there" if there else "gone")


def _app(c: dict) -> tuple[bool | None, str]:
    import actions
    from actions import norm
    want, title = norm(str(c["app"])), norm(str(c.get("window", "")))
    wins = [w for w in actions.windows() if want in norm(w["app"]) and title in norm(w["title"] or "")]
    return bool(wins), f"“{wins[0]['title'][:60]}”" if wins else "no such window"


KINDS = (("file", _file), ("gone", _gone), ("text", _text), ("app", _app))


def one(check: dict, wait: float = WAIT) -> tuple[bool | None, str]:
    look = next((f for k, f in KINDS if check.get(k)), None)
    if look is None:
        return None, "I don't know this kind of check"
    end = time.monotonic() + wait
    while True:
        checking.tick()
        try:
            got = look(check)
        except Exception as e:  # noqa: BLE001 - a look that fails proves nothing either way
            got = None, f"{type(e).__name__}: {e}"
        if got[0] or time.monotonic() > end:
            return got
        time.sleep(0.2)


def prove(checks: list[dict]) -> tuple[bool, str]:
    rows, end = [], time.monotonic() + 6
    with checking.Look():
        for c in checks[:8]:
            ok, why = one(c, min(WAIT, max(0.0, end - time.monotonic())))
            rows.append((ok, f"{'TRUE' if ok else 'NOT TRUE' if ok is False else 'CANT TELL'}: {next(iter(c.values()), '')} ({why})"))
    good = bool(rows) and all(ok for ok, _ in rows)
    tail = "" if good else "\nNot proven. Look at what is missing, put it right, or tell him honestly what did not work."
    return good, "\n".join(r for _, r in rows) + tail
