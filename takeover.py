"""Notices when Dev himself uses the mouse or keyboard, so her hands let go at once.

A listen-only event tap: it can see that there was input, never change or block it. It keeps two
facts only, that there was input and when. Key codes, characters and positions are never read.

Her own events are recognised in two ways: everything computer.py posts carries TAG, and macOS notes
the sending process on every made-up event, so keys sent by another part of her (actions.py in the
main process) count as hers too. Real hardware has no sending process.

While she is not acting the tap is switched off (a mouse moves up to 1000 times a second), and
since_user() asks macOS how long the Mac has been idle instead.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from collections import deque
from typing import Callable

import Quartz as Q

TAG = 0x0B17  # in kCGEventSourceUserData of every event her hands post

NUDGE = 6.0          # points: a bumped desk is not a hand on the mouse
NUDGE_WINDOW = 0.35  # seconds in which the small movements add up

MOVES = (Q.kCGEventMouseMoved, Q.kCGEventLeftMouseDragged, Q.kCGEventRightMouseDragged, Q.kCGEventOtherMouseDragged)
# No modifier keys here: holding one is how he starts talking to her, not how he takes the Mac back.
PRESSES = (Q.kCGEventLeftMouseDown, Q.kCGEventRightMouseDown, Q.kCGEventOtherMouseDown, Q.kCGEventKeyDown)
_OFF = (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput)

_last_post = 0.0  # when her hands last posted something (monotonic)


def mark(event) -> None:
    """Sign an event as hers. Everything that posts events calls this just before posting."""
    global _last_post
    Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, TAG)
    _last_post = time.monotonic()
    import input_clashes
    input_clashes.acted(Q.CGEventGetType(event) not in (Q.kCGEventKeyDown, Q.kCGEventKeyUp, Q.kCGEventFlagsChanged))


def _program(pid: int) -> str:
    buf = ctypes.create_string_buffer(4096)
    n = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(int(pid), buf, len(buf))
    return buf.value.decode(errors="replace") if n > 0 else ""


_MOUSE = (*MOVES, Q.kCGEventLeftMouseDown, Q.kCGEventRightMouseDown, Q.kCGEventOtherMouseDown, Q.kCGEventScrollWheel)


def mouse_idle() -> float:
    """Seconds since his hand was on the mouse or trackpad; very large when the last movement was hers."""
    s = min(float(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, t)) for t in _MOUSE)
    return s if s < (time.monotonic() - _last_post) - 0.05 else float("inf")


def _idle() -> float:
    return float(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, Q.kCGAnyInputEventType))


class Takeover:
    def __init__(self, on_takeover: Callable[[], None], log: Callable[[str], None] | None = None,
                 clock: Callable[[], float] = time.monotonic, idle: Callable[[], float] = _idle) -> None:
        self.on_takeover = on_takeover
        self._log = log or (lambda s: print(s, file=sys.stderr, flush=True))
        self._clock, self._idle = clock, idle
        self.on = False            # is the tap really listening?
        self._acting = False
        self.by = ""               # what he used: "mouse" (the trackpad too) or "keys"
        self._told = False         # one takeover per stretch of acting, not one per event
        self._last = float("-inf")
        self._moves: deque[tuple[float, float]] = deque()
        self._family: dict[int, bool] = {}  # sending pid -> is it one of her own processes?
        self._tap = self._loop = None
        self._lock = threading.Lock()

    # ---- what the rest of her uses -----------------------------------------------------------
    def start(self) -> "Takeover":
        """Start listening. Without the permission it is simply off, and says so once."""
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), name="takeover", daemon=True).start()
        if not ready.wait(2.0):
            self._log("[takeover] the input watcher did not start in time; going on without it")
        return self

    def stop(self) -> None:
        self.on = self._acting = False
        if self._loop is not None:
            Q.CFRunLoopStop(self._loop)
            self._loop = None

    def acting(self, on: bool) -> None:
        """She is (not) using his screen now. Only between True and False can he take over."""
        if on and not self._acting:
            self._last = max(self._last, self._clock() - self.since_user())  # what happened while the tap was off
            self._moves.clear()
            self._told = False
        self._acting = bool(on)
        if self._tap is not None:
            Q.CGEventTapEnable(self._tap, self._acting)

    def since_user(self) -> float:
        """Seconds since his last real input; a very large number when the watcher is off."""
        if not self.on:
            return float("inf")
        now = self._clock()
        seen = now - self._last
        if self._acting:
            return seen
        # The tap is asleep. macOS counts her events as activity too, so its answer is only about him
        # when it is newer than the last thing she posted.
        idle = self._idle()
        return min(seen, idle) if idle < (now - _last_post) - 0.05 else seen

    # ---- events ---------------------------------------------------------------------------------
    def hers(self, tag: int, pid: int) -> bool:
        if tag == TAG or pid == os.getpid():
            return True
        if pid <= 0:
            return False  # hardware
        if pid not in self._family:
            self._family[pid] = _program(pid) == _program(os.getpid())
        return self._family[pid]

    def saw(self, kind: str, distance: float = 0.0, tag: int = 0, pid: int = 0) -> None:
        """One event. kind: move | press | scroll | key. Split from the tap so tests need no real input."""
        if self.hers(tag, pid):
            return
        now = self._clock()
        if kind == "move":
            self._moves.append((now, distance))
            while self._moves and now - self._moves[0][0] > NUDGE_WINDOW:
                self._moves.popleft()
            if sum(d for _, d in self._moves) < NUDGE:
                return
        self._last = now
        with self._lock:
            by = "keys" if kind == "key" else "mouse"
            tell = self._acting and (not self._told or by == "mouse" and self.by == "keys")     # the mouse says more
            self._told = self._told or tell
            self.by = by if tell else self.by
        if tell:
            try:
                self.on_takeover()
            except Exception as e:  # a bad handler must not end the watching
                self._log(f"[takeover] handler failed: {e}")

    def rearm(self) -> None:
        """His hands are still again and she goes on: the next touch counts as a new takeover."""
        self._told = False

    def _callback(self, _proxy, etype, event, _ref):
        if etype in _OFF:
            if self._acting and self._tap is not None:
                Q.CGEventTapEnable(self._tap, True)
            return event
        get = Q.CGEventGetIntegerValueField
        tag, pid = get(event, Q.kCGEventSourceUserData), get(event, Q.kCGEventSourceUnixProcessID)
        if etype in MOVES:
            self.saw("move", abs(get(event, Q.kCGMouseEventDeltaX)) + abs(get(event, Q.kCGMouseEventDeltaY)), tag, pid)
        elif etype == Q.kCGEventScrollWheel:
            if not get(event, Q.kCGScrollWheelEventMomentumPhase):  # the page rolling on after his swipe
                self.saw("scroll", 0, tag, pid)
        else:
            self.saw("key" if etype == Q.kCGEventKeyDown else "press", 0, tag, pid)
        return event

    def _run(self, ready: threading.Event) -> None:
        mask = 0
        for t in (*MOVES, *PRESSES, Q.kCGEventScrollWheel):
            mask |= Q.CGEventMaskBit(t)
        try:
            # Asking first: creating a tap without the permission would make macOS show a dialog.
            tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap, Q.kCGEventTapOptionListenOnly,
                                     mask, self._callback, None) if Q.CGPreflightListenEventAccess() else None
        except Exception as e:
            self._log(f"[takeover] {e}")
            tap = None
        if tap is None:
            self._log("[takeover] off: no Input Monitoring permission, so she can't notice the user's mouse")
            ready.set()
            return
        self._loop = Q.CFRunLoopGetCurrent()
        Q.CFRunLoopAddSource(self._loop, Q.CFMachPortCreateRunLoopSource(None, tap, 0), Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(tap, self._acting)
        self._tap, self.on = tap, True
        ready.set()
        Q.CFRunLoopRun()
        Q.CGEventTapEnable(tap, False)
        self._tap, self.on = None, False
