"""An app that needs its time. The order to open it was given and macOS took it; from then on it is only watched, never given again:
    asked  ->  running (its process is there)  ->  ready (it is in front)
           ->  gone (it was there and went away again) or never (macOS took the order and nothing came)
A slow start is no failure: a Mac that is short of memory can need half a minute for a browser. Only "gone" and "never" are, and only those are told."""
from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Callable

LONGEST = 60.0          # seconds until an app of which nothing was seen counts as not started
SHOWS = 20.0            # it runs, but he looks at something else: then it is fine where it is
GONE = 3.0              # this long without its process: gone. One that restarts itself (an update, a helper handing over) is back sooner
EVERY, LATER = 0.25, 0.5        # how often it is looked at: in the first five seconds, and after them

tell: Callable[[dict], None] = lambda e: None        # app.py puts her core here: {"ev": "started", "name", "state", "secs", "ar"}
_lock, _going = threading.Lock(), {}                 # name -> when it was asked
_trace: dict[str, dict] = {}                         # name -> numbers for the trace: when macOS took the order, when the process was there, which wish it was
_where: dict[str, tuple[str, float]] = {}            # name -> (its place on the disk, when it was asked by the clock on the wall): to find out why, if it fails


def _mark(name: str) -> Path:
    """Her tools run in another process: an empty file for each app that is on its way tells the other one. Its age is all that is read."""
    return Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "starting" / hashlib.sha256(name.encode()).hexdigest()[:16]


def share(name: str, on: bool = True) -> None:
    try:
        m = _mark(name)
        if on:
            m.parent.mkdir(parents=True, exist_ok=True)
            m.touch()
        else:
            m.unlink(missing_ok=True)
    except OSError:
        pass                                         # then the other process only does what it always did


def asked(name: str) -> float:
    """Seconds since either of her two processes asked for it; 0 when it isn't on its way, or so long ago that the order may have been lost."""
    try:
        secs = time.time() - _mark(name).stat().st_mtime
    except OSError:
        secs = 0.0
    return max(age(name), secs if 0 < secs < LONGEST else 0.0)


def going(name: str) -> bool:
    """It was asked to start a moment ago and is still on its way."""
    with _lock:
        return name in _going


def _reason(state: str, path: str, since: float) -> str:
    """Why it did not start, as a key of broken_start.SAY; "" when nothing can be seen. Only asked after a real failure."""
    if state == "ready" or not path:
        return ""
    try:
        import broken_start
        import hardware
        said = hardware._sysctl("kern.memorystatus_vm_pressure_level")[0]
        return broken_start.why(path, state, since, int(said) if said.isdigit() else 1)
    except Exception:  # noqa: BLE001 - without a reason she still says that it didn't start
        return ""


def done(name: str, state: str, ar: bool = False) -> None:
    share(name, False)
    with _lock:
        t, (path, since), at = _going.pop(name, None), _where.pop(name, ("", 0.0)), _trace.pop(name, {})
    if t is not None:
        secs = round(time.monotonic() - at.pop("t0", t), 1)
        try:
            tell({"ev": "started", "name": name, "state": state, "secs": secs, "ar": ar, "why": _reason(state, path, since), "at": at})
        except Exception:  # noqa: BLE001 - a report that gets lost must not end anything
            pass


def age(name: str) -> float:
    """Seconds since it was asked to start; 0 when it isn't on its way."""
    with _lock:
        return time.monotonic() - _going[name] if name in _going else 0.0


off: Callable[[], bool] = lambda: False              # he said stop to what her hands are doing (orbit.py): then nothing waits on


def forget(name: str) -> None:
    """He closes it himself: that it goes away is no news then."""
    share(name, False)
    with _lock:
        _going.pop(name, None)
        _where.pop(name, None)
        _trace.pop(name, None)


def watch(name: str, pid: Callable[[], int | None], front: Callable[[], int | None], ar: bool = False, sleep=time.sleep, now=time.monotonic, path: str = "", at: dict | None = None) -> threading.Thread | None:
    """Follows it to its end in a thread of its own. Never more than one for an app. at: what is known for the trace so far (_trace)."""
    with _lock:
        if name in _going:
            return None
        _going[name] = now()
        _where[name] = (path, time.time())
        _trace[name] = at = dict(at or {})
    share(name)

    def follow() -> None:
        seen, lost, t0 = 0.0, 0.0, now()
        while going(name):
            try:
                p = pid()
            except Exception:  # noqa: BLE001 - one question without an answer: ask again
                p = None
            t = now()
            if p:
                "t0" in at and at.setdefault("there", round(t - at["t0"], 2))
                seen, lost = seen or t, 0.0
                try:
                    there = front() == p
                except Exception:  # noqa: BLE001
                    there = False
                if there or t - seen > SHOWS:
                    return done(name, "ready", ar)
            elif seen:
                lost = lost or t
                if t - lost >= GONE:
                    return done(name, "gone", ar)
            elif t - t0 > LONGEST:
                return done(name, "never", ar)
            sleep(EVERY if t - t0 < 5 else LATER)
    th = threading.Thread(target=follow, daemon=True, name=f"starting {name}")
    th.start()
    return th
