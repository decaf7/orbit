"""An app that needs its time. The order to open it was given and macOS took it; from then on it is only watched, never given again:
    asked  ->  running (its process is there)  ->  launched (it says so itself)  ->  window (its first one)  ->  ready (it is in front)
           ->  gone (it was there and went away again) or never (macOS took the order and nothing came)
A slow start is no failure: a Mac that is short of memory can need half a minute for a browser. Only "gone" and "never" are, and only those are told.

Six ways lead to an app: his quick word, a search by link, the head start while Claude still writes (open_app_early.py), and Claude's hand by name, by path or by link. Each asks claim()
first, so the order goes out once, whichever is first and in whichever of her two processes.

It is looked at a few times a second, on purpose. macOS has notices for this (NSWorkspace), but they come through the loop of the main thread, and neither of her processes
runs one: there none arrives, and an app object that is kept never changes. Asked anew each time, the answer is fresh and costs 0.05 ms (measured 27 Dec 2026)."""
from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Callable

LONGEST = 60.0          # seconds until an app of which nothing was seen counts as not started
SHOWS = 20.0            # it has launched, but he looks at something else: then it is fine where it is
LATEST = 180.0          # its process is there and it never says that it has launched (a few never do): from here on it counts as there
CLOSED = "started, but closed again right away"         # what Claude reads then, and what a search looks for in it (search_in_app.py)
BARE, LOADS = 5.0, 30.0         # in front, and still no window: some have none. So long it is waited for all the same: when it has launched, and while it is still loading
GONE = 3.0              # this long without its process: gone. One that restarts itself (an update, a helper handing over) is back sooner
EVERY, LATER = 0.25, 0.5        # how often it is looked at: in the first five seconds, and after them

tell: Callable[[dict], None] = lambda e: None        # app.py puts her core here: {"ev": "started", "name", "state", "secs", "ar"}
_lock, _going = threading.Lock(), {}                 # name -> when it was asked
_trace: dict[str, dict] = {}                         # name -> numbers for the trace: when macOS took the order, when the process was there, which wish it was
_told: dict[str, Callable[[dict], None]] = {}        # name -> who hears how it ended, when that isn't `tell`: Claude's own openings are no news for him
_old: set[str] = set()                               # these ran already when he asked: their order only brings them forward
_where: dict[str, tuple[str, float]] = {}            # name -> (its place on the disk, when it was asked by the clock on the wall): to find out why, if it fails


def _mark(name: str) -> Path:
    """Her tools run in another process: a file for each app that is on its way tells the other one. Its age is read, and whether it is still empty: something in it means that its process was there."""
    return Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "starting" / hashlib.sha256(name.casefold().encode()).hexdigest()[:16]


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


def _was_there(name: str, note: bool = False) -> bool:
    """Its process has been seen since it was asked for. note: write that down, without making the mark any younger."""
    try:
        m = _mark(name)
        s = m.stat()
        if note and not s.st_size:
            with open(m, "r+b") as f:
                f.write(b"1")
            os.utime(m, ns=(s.st_atime_ns, s.st_mtime_ns))
        return note or s.st_size > 0
    except OSError:
        return False


def _launched(name: str, note: bool = False) -> float:
    """Seconds since it said that it has launched; 0 when that isn't known. note: it says so now."""
    try:
        m = _mark(name)
        s = m.stat()
        if note and s.st_size < 2:
            m.write_text(f"1 {time.time()}")
            os.utime(m, ns=(s.st_atime_ns, s.st_mtime_ns))
        return max(0.0, time.time() - float(m.read_text().split()[1]))
    except (OSError, ValueError, IndexError):
        return 0.0


def look(pid: int) -> tuple[bool, int] | None:
    """(it says that it has launched, how many windows it shows); None when macOS doesn't know this process as an app."""
    try:
        import objc
        import Quartz
        from AppKit import NSRunningApplication
        with objc.autorelease_pool():               # this thread has no run loop: nobody else would clear up after it
            a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
            if a is None:
                return None
            size = lambda w: w.get("kCGWindowBounds") or {}
            shown = [w for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
                     if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0 and size(w).get("Width", 0) >= 100 and size(w).get("Height", 0) >= 60]
            return bool(a.isFinishedLaunching()), len(shown)
    except Exception:  # noqa: BLE001 - then it is followed by its process and by what is in front, as before
        return None


def coming(name: str, pid: int | None = None) -> bool:
    """It was asked for and isn't there yet: then nobody asks again. pid: its process, if there is one. One that was there and has gone is not coming: asking again is a new order."""
    secs = asked(name, LATEST)
    if not secs:
        return False
    if not pid:
        return secs < LONGEST and not _was_there(name)
    with _lock:
        if name in _old:
            return False
    now = look(pid)
    if now is None:
        return secs < LONGEST
    # Launched and no window yet: a moment later there is one, on a slow Mac after a longer one. If not, it may stand there closed or minimized, and his word is a
    # new order that brings it up.
    since = _launched(name)
    return not now[0] or not now[1] and since <= max(BARE, (secs - since) / 2)


def claim(name: str, pid: int | None = None) -> bool:
    """May this caller give the order? False: it is on its way already, only wait for it. True: give it now, and forget() it if macOS refuses.
    An app that runs gets no mark: its order only brings it forward."""
    m = _mark(name)
    before = m.exists()
    if coming(name, pid):
        return False
    if pid and ((now := look(pid)) is None or now[0]):
        return True
    with _lock:
        for d in (_going, _where, _trace, _told):       # what was followed until now has gone: this is a new start
            d.pop(name, None)
    try:
        m.parent.mkdir(parents=True, exist_ok=True)
        if before:
            m.unlink(missing_ok=True)
        os.close(os.open(m, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:                             # the other one was a moment faster
        return False
    except OSError:
        pass
    return True


def asked(name: str, most: float = LONGEST) -> float:
    """Seconds since either of her two processes asked for it; 0 when it isn't on its way, or so long ago that the order may have been lost."""
    try:
        secs = time.time() - _mark(name).stat().st_mtime
    except OSError:
        secs = 0.0
    return max(age(name), secs if 0 < secs < most else 0.0)


def going(name: str) -> bool:
    """It was asked to start a moment ago and is still on its way."""
    with _lock:
        return name in _going


def _reason(state: str, path: str, since: float) -> str:
    """Why it did not start, as a key of open_app_failed.SAY; "" when nothing can be seen. Only asked after a real failure."""
    if state == "ready" or not path:
        return ""
    try:
        import hardware
        import open_app_failed
        said = hardware._sysctl("kern.memorystatus_vm_pressure_level")[0]
        return open_app_failed.why(path, state, since, int(said) if said.isdigit() else 1)
    except Exception:  # noqa: BLE001 - without a reason she still says that it didn't start
        return ""


def done(name: str, state: str, ar: bool = False) -> None:
    share(name, False)
    with _lock:
        t, (path, since), at, to = _going.pop(name, None), _where.pop(name, ("", 0.0)), _trace.pop(name, {}), _told.pop(name, None) or tell
        _old.discard(name)
    if t is not None:
        secs = round(time.monotonic() - at.pop("t0", t), 1)
        try:
            to({"ev": "started", "name": name, "state": state, "secs": secs, "ar": ar, "why": _reason(state, path, since), "at": at})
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
        _told.pop(name, None)
        _old.discard(name)


def watch(name: str, pid: Callable[[], int | None], front: Callable[[], int | None], ar: bool = False, sleep=time.sleep, now=time.monotonic, path: str = "", at: dict | None = None,
          told: Callable[[dict], None] | None = None, old: bool = False) -> threading.Thread | None:
    """Follows it to its end in a thread of its own. Never more than one for an app. at: what is known for the trace so far (_trace).
    told: who hears how it ended, instead of `tell`. old: it ran before he asked."""
    ago = asked(name)                                   # the order may have gone out a while ago, from her other process too: its time counts from there
    with _lock:
        if name in _going:
            if told is None:                            # he asked for it himself now: then he hears it
                _told.pop(name, None)
            elif name in _told:                         # Claude waits for it once more
                _told[name] = told
            return None
        _going[name] = now() - ago
        if told:
            _told[name] = told
        (_old.add if old else _old.discard)(name)
        _where[name] = (path, time.time())
        _trace[name] = at = dict(at or {})
    if not old and not ago:
        share(name)

    def follow() -> None:
        seen, lost, up, front_t, window, t0 = 0.0, 0.0, 0.0, 0.0, False, now() - ago
        while going(name) and _trace.get(name) is at:   # else it was asked for anew, and that one is followed by another
            try:
                p = pid()
            except Exception:  # noqa: BLE001 - one question without an answer: ask again
                p = None
            t = now()
            if p:
                "t0" in at and at.setdefault("there", round(t - at["t0"], 2))
                seen or _was_there(name, note=True)
                seen, lost = seen or t, 0.0
                try:
                    there = front() == p
                except Exception:  # noqa: BLE001
                    there = False
                if not (up and window):
                    is_ = look(p)
                    if is_ is None or is_[0]:
                        up or _launched(name, note=True)
                        up = up or t
                        is_ and "t0" in at and at.setdefault("launched", round(t - at["t0"], 2))
                    window = is_ is None or is_[1] > 0
                    is_ and window and "t0" in at and at.setdefault("window", round(t - at["t0"], 2))
                front_t = (front_t or t) if there else 0.0
                if there and (window or t - max(front_t, up) > (BARE if up else LOADS)) or up and t - up > SHOWS or t - t0 > LATEST:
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
