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
AGAIN = {1: 45.0, 2: 10.0}          # seconds until the next go: macOS needs a moment to notice


@dataclass
class Part:
    name: str
    mb: Callable[[], float]                 # what it holds now; 0 = it isn't loaded
    used: Callable[[], float]               # time.monotonic() of the last use
    release: Callable[[], object]
    back: float                             # seconds until it is there again, measured
    felt: float = 1.0                       # how much he would notice: her voice more than a command that takes a second longer
    busy: Callable[[], bool] = lambda: False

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
    able = []
    for p in parts:
        mb = p.mb()
        if mb >= 50 and not p.busy() and now - p.used() >= REST[how]:
            able.append((mb / max(0.01, p.cost(now)), mb, p))
    out, got = [], 0.0
    for _, mb, p in sorted(able, key=lambda a: -a[0]):
        if got >= WANT[how]:
            break
        out.append(p)
        got += mb
    return out


class Keeper:
    def __init__(self, parts: list[Part], log=print, note=None, look=hardware.memory, now=time.monotonic, talking=lambda: False) -> None:
        self.parts, self.log, self.note, self.look, self.now, self.talking = parts, log, note, look, now, talking
        self.swaps: deque[tuple[float, float]] = deque()
        self.level, self.last, self.stop = 0, -1e9, threading.Event()

    def turn(self) -> list[str]:
        """One look, and what had to go."""
        m, now = self.look(), self.now()
        self.swaps.append((now, m.swap))
        while now - self.swaps[0][0] > 60:
            self.swaps.popleft()
        self.level = level(m, m.swap - min(s for _, s in self.swaps))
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
            self.last = now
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
