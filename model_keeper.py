"""Who may stay in the memory. Her voice, the careful listener, the Arabic voice and the local mind each take up to a few GB. As long as macOS says there is
room, nobody has to go. When it gets tight, this gives back the part that he will miss least, and never one that is in use.

There is no fixed order. For each part it is weighed, with what is true at that moment:
    what he gets   the MB it really holds (graphics memory included)
    what it costs  the seconds until it is back  x  how likely he needs it soon (when he used it last)  x  how much he would notice
Everything comes back by itself when he starts to talk, so what is loaded again while he speaks and she thinks is not felt.

The signs: macOS's own word for it (pressure), the free share, and memory that is being put on the disk right now. Swap that is only left over from
yesterday is no trouble, and neither is squeezed memory by itself."""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

import hardware

EVERY = 5.0             # seconds between two looks
GROWS = 0.3             # GB more on the disk within a minute: the Mac is writing memory out while he works
REST = {1: 60.0, 2: 6.0}            # tight / critical: how long a part must have been unused
WANT = {1: 900.0, 2: 2500.0}        # MB to give back in one go
LASTS = 15.0            # tight must hold this long before anybody goes: on 25 Dec 2026 it came and went within half a minute, and a model went at each blip. Critical acts at once
AGAIN = {1: 45.0, 2: 10.0}          # seconds until the next go: macOS needs a moment to notice
REGRET = 1200.0         # a part that is back within this time was given away for nothing: it cost him the wait and the disk 0.6 to 2.5 GB
MOST = 16               # so each time it must have been unused for twice as long before it goes again, up to this many times (tight: a quarter of an hour)


@dataclass
class Part:
    name: str
    mb: Callable[[], float]                 # what it holds now; 0 = it isn't loaded
    used: Callable[[], float]               # time.monotonic() of the last use
    release: Callable[[], object]
    back: float                             # seconds until it is there again, measured
    felt: float = 1.0                       # how much he would notice: her voice more than a command that takes a second longer
    busy: Callable[[], bool] = lambda: False
    often: float = 1.0                      # learned: it came back too soon, so it must have been unused for this many times as long
    gone: float | None = None               # when it was given back
    last: Callable[[], bool] = lambda: False            # goes only when macOS says critical, and nobody else has anything left to give

    def cost(self, now: float) -> float:
        idle = now - self.used()
        soon = 0.9 if idle < 60 else 0.5 if idle < 180 else 0.2 if idle < 900 else 0.08
        return self.back * self.felt * soon


def level(m: hardware.Memory, grown: float) -> int:
    """0 there is room, 1 tight, 2 critical."""
    if m.pressure >= 4:
        return 2
    return int(m.pressure >= 2 or m.free < 8 or grown >= GROWS and m.free < 30)


def choose(parts: list[Part], how: int, now: float) -> list[Part]:
    """Whom to let go, in this order, until enough is free."""
    able, held = [], []
    for p in parts:
        mb, idle = p.mb(), now - p.used()
        if mb >= 50 and not p.busy() and idle >= REST[how]:
            (able if idle >= REST[how] * p.often else held).append((mb / max(0.01, p.cost(now)), mb, p))
    # A part that is only held back because it came back too soon has its turn soon. Until then nothing goes whose return costs him more than twice as much:
    # on a full Mac the quick brain stayed and her voice went in its place, and his first word after a pause waited 2 s for it.
    most = 2 * min((p.back * p.felt for _, _, p in held if not p.last()), default=float("inf"))
    able = [a for a in able if a[2].back * a[2].felt <= most and (how == 2 or not a[2].last())]
    able = [a for a in able if not a[2].last()] or able            # who goes last waits for the next look, 10 s later: by then it may be over
    out, got = [], 0.0
    for _, mb, p in sorted(able, key=lambda a: (a[2].last(), -a[0])):
        if got >= WANT[how]:
            break
        out.append(p)
        got += mb
    return out


def learn(parts: list[Part], now: float) -> None:
    """While it stays tight, everything went a minute after his last word and came back with his next one: simulated for a full 16 GB Mac, 15 times an
    hour for her voice and 28 for the local mind. What comes back soon stays longer; what is really not needed any more goes as quickly as before."""
    for p in parts:
        if p.gone is None:
            continue
        if now - p.gone > REGRET:
            p.often, p.gone = 1.0, None
        elif p.mb() >= 50:
            p.often, p.gone = min(MOST, p.often * 2), None


class Keeper:
    def __init__(self, parts: list[Part], log=print, note=None, look=hardware.memory, now=time.monotonic, talking=lambda: False) -> None:
        self.parts, self.log, self.note, self.look, self.now, self.talking = parts, log, note, look, now, talking
        self.swaps: deque[tuple[float, float]] = deque()
        self.level, self.last, self.since, self.stop = 0, -1e9, None, threading.Event()
        self.bare = False       # critical, and nobody has anything left to give, except who goes last

    def turn(self) -> list[str]:
        """One look, and what had to go."""
        m, now = self.look(), self.now()
        self.swaps.append((now, m.swap))
        while now - self.swaps[0][0] > 60:
            self.swaps.popleft()
        self.level = level(m, m.swap - min(s for _, s in self.swaps))
        learn(self.parts, now)
        self.since = None if not self.level else now if self.since is None else self.since
        # One that only waits because it came back too soon, or because its way back is long, still has something to give: no reason for the small listener.
        self.bare = self.level == 2 and all(p.last() for p in self.parts if p.mb() >= 50 and not p.busy() and now - p.used() >= REST[2])
        if self.level == 1 and now - self.since < LASTS:
            return []
        if not self.level or now - self.last < AGAIN[self.level] or self.talking() and self.level < 2:
            return []
        gone = []
        for p in choose(self.parts, self.level, now):
            mb, idle = p.mb(), now - p.used()
            try:
                p.release()
            except Exception as e:  # noqa: BLE001 - the others must still get their turn
                self.log(f"✗ [memory: {p.name} did not go: {type(e).__name__}: {e}]")
                continue
            gone.append(p.name)
            self.last = p.gone = now
            self.log(f"[memory: {'critical' if self.level == 2 else 'tight'} ({m.free}% free, {m.swap:.1f} GB on the disk): {p.name} gives back {mb:.0f} MB, "
                     f"unused for {min(idle, 86400):.0f} s; it is back in about {p.back:.0f} s]")
            if self.note:
                self.note("gave", what=p.name, mb=mb, pressure=m.pressure, free=m.free, swap=m.swap)
        return gone

    def run(self) -> None:
        while not self.stop.wait(EVERY):
            try:
                self.turn()
            except Exception as e:  # noqa: BLE001 - it must survive anything
                self.log(f"✗ [memory: {type(e).__name__}: {e}]")

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True, name="keeper").start()
