"""Marks the time spent looking whether something worked: her face says so once it takes long enough to be seen, and facts.jsonl counts it (check).
No thread and no timer: the loops that look anyway tell it the time."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar

AFTER = 1.0                      # seconds: what is over sooner, like most apps that open, would only flicker
SHOW = None                      # who tells her face, SHOW(on): app.py, and mac_mcp.py for the tools (another process)
_here, _lock, _shown = threading.local(), threading.Lock(), [0]
_spent: ContextVar[list | None] = ContextVar("spent", default=None)            # a list, so that a tool's own thread adds to the same one


@contextmanager
def counted():
    """Around one step or tool: [ms spent looking whether it worked]."""
    was, box = _spent.get(), [0]
    mark = _spent.set(box)
    try:
        yield box
    finally:
        _spent.reset(mark)
        if was is not None:
            was[0] += box[0]


def _tell(by: int) -> None:
    with _lock:                  # steps may run side by side: the last one that looks switches it off
        was, _shown[0] = _shown[0] > 0, _shown[0] + by
        now = _shown[0] > 0
        if SHOW and now != was:
            try:
                SHOW(now)
            except Exception as e:  # noqa: BLE001 - a face that is gone must not cost him the step
                print(f"[checking: {type(e).__name__}: {e}]", flush=True)


class Look:
    """Around one look at the result. One inside another belongs to it. real=False: this wait comes before the step, so it checks nothing."""

    def __init__(self, real: bool = True) -> None:
        self.real, self.on, self.outer = real, False, False

    def __enter__(self):
        self.t0, self.outer = time.monotonic(), getattr(_here, "look", None)
        if self.outer is None:
            _here.look = self
        return self

    def __exit__(self, *_) -> None:
        if self.outer is None:
            _here.look = None
            if self.real and (box := _spent.get()) is not None:
                box[0] += round((time.monotonic() - self.t0) * 1000)
            if self.on:
                self.on = False
                _tell(-1)


def tick() -> None:
    """From inside a loop that waits; outside of a look it does nothing."""
    look = getattr(_here, "look", None)
    if look is not None and look.real and not look.on and time.monotonic() - look.t0 >= AFTER:
        look.on = True
        _tell(1)
