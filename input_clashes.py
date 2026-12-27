"""Counts how often two of Orbit's processes use the mouse or keyboard at the same moment. Her quick orders and Claude's tools run in separate processes without a
common lock; these numbers show whether one is needed. Nothing waits here and nothing is held back.

Each process writes the time of its latest event into its own place in a small file and looks at the others. "mixed" is mine, theirs, mine again within a moment: a real
clash. "close" is theirs just before my first one, most likely a harmless change of hands. What was typed or where was clicked is never written."""
from __future__ import annotations

import os
import struct
import threading
import time

PLACES, ROW = 16, struct.Struct("<qdq")       # process, time (monotonic, the same for all processes), 1 = mouse 0 = key
NEAR, AGO, QUIET = 0.4, 1.5, 2.0              # s: theirs this close to mine; my own one before it; between two lines in the log
_lock, _fd, _mine, _told = threading.Lock(), [None, 0], [-1e9], [-1e9]
note = None                                   # (kind, **numbers), for tests; else facts.jsonl


def _open() -> int | None:
    if _fd[0] is None or _fd[1] != os.getpid():
        from options import WORKDIR
        _fd[:] = [os.open(WORKDIR / "hands.at", os.O_RDWR | os.O_CREAT, 0o600), os.getpid()]
    return _fd[0]


def _tell(**numbers) -> None:
    if note:
        return note("clash", **numbers)
    from facts import Facts
    from options import WORKDIR
    Facts(WORKDIR, log=lambda *_: None).note("clash", **numbers)


def acted(mouse: bool) -> None:
    """Called for every event just before it goes out. Never raises, never waits for another process."""
    try:
        with _lock:
            fd, me, now = _open(), os.getpid(), time.monotonic()
            raw, theirs = os.pread(fd, PLACES * ROW.size, 0).ljust(PLACES * ROW.size, b"\0"), None
            os.pwrite(fd, ROW.pack(me, now, int(mouse)), me % PLACES * ROW.size)
            for pid, at, kind in ROW.iter_unpack(raw):
                if pid and pid != me and 0 <= now - at < NEAR and (theirs is None or at > theirs[0]):
                    theirs = at, kind
            before, _mine[0] = _mine[0], now
            if theirs is None or now - _told[0] < QUIET:
                return
            _told[0] = now
        mixed = now - AGO < before < theirs[0]
        _tell(how="mixed" if mixed else "close", ms=round((now - theirs[0]) * 1000), mine="mouse" if mouse else "key", theirs="mouse" if theirs[1] else "key")
    except Exception:  # noqa: BLE001 - a number that is missing must never cost a click
        pass
