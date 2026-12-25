"""What an action changed, and the moment it did.

Apps announce through Accessibility that a window opened, the cursor moved or a value changed. Notices
listens to one app while her hands are busy, so a step can go on the moment something happens instead of
after a fixed pause. look() is a cheap reading of what matters; difference() puts two of them in words.
"""
from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass

import ApplicationServices as AX
import objc
import Quartz as Q

import ax_tree
from ax_tree import _attr, _clean, _many

NAMES = ("AXFocusedWindowChanged", "AXFocusedUIElementChanged", "AXWindowCreated", "AXSheetCreated", "AXMenuOpened",
         "AXMenuClosed", "AXTitleChanged", "AXValueChanged", "AXCreated", "AXUIElementDestroyed", "AXLayoutChanged",
         "AXSelectedTextChanged", "AXSelectedChildrenChanged", "AXLoadComplete")


class Notices:
    """Listens to one app at a time. Without permission, or for an app that refuses, `on` stays False and
    every wait simply lasts its full time, as if it were a plain pause."""

    def __init__(self) -> None:
        self._bell = threading.Condition()
        self.count, self.last, self.names = 0, 0.0, []
        self.pid, self.on = 0, False
        self._obs = self._loop = None

    def _run(self, ready: threading.Event) -> None:
        self._loop = Q.CFRunLoopGetCurrent()
        # A run loop with nothing in it ends at once; this timer only keeps it alive.
        Q.CFRunLoopAddTimer(self._loop, Q.CFRunLoopTimerCreate(None, 0, 3600, 0, 0, lambda *_: None, None),
                            Q.kCFRunLoopDefaultMode)
        ready.set()
        Q.CFRunLoopRun()

    def heard(self, name: str) -> None:
        with self._bell:
            self.count, self.last = self.count + 1, time.monotonic()
            self.names = (self.names + [str(name)])[-40:]
            self._bell.notify_all()

    def follow(self, pid: int) -> None:
        if pid == self.pid:
            return
        self.leave()
        if self._loop is None:
            ready = threading.Event()
            threading.Thread(target=self._run, args=(ready,), name="ax-notices", daemon=True).start()
            ready.wait(1.0)
        err, obs = AX.AXObserverCreate(pid, _callback, None)
        self.pid = pid
        if err or obs is None:
            print(f"[hands] no notices from app {pid} ({err}); comparing pictures instead", file=sys.stderr, flush=True)
            return
        root = AX.AXUIElementCreateApplication(pid)
        taken = [AX.AXObserverAddNotification(obs, root, n, None) == 0 for n in NAMES]
        Q.CFRunLoopAddSource(self._loop, AX.AXObserverGetRunLoopSource(obs), Q.kCFRunLoopDefaultMode)
        Q.CFRunLoopWakeUp(self._loop)
        self._obs, self.on = obs, any(taken)

    def leave(self) -> None:
        """Stop listening: a busy web page announces something many times a second."""
        if self._obs is not None:
            Q.CFRunLoopRemoveSource(self._loop, AX.AXObserverGetRunLoopSource(self._obs), Q.kCFRunLoopDefaultMode)
        self._obs, self.pid, self.on = None, 0, False

    def wait(self, since: int, seconds: float) -> bool:
        """Until something was announced after `since` (a value of .count), or the time is up."""
        with self._bell:
            return self._bell.wait_for(lambda: self.count > since, seconds)

    def quiet_for(self) -> float:
        return time.monotonic() - self.last


notices = Notices()


@objc.callbackFor(AX.AXObserverCreate)
def _callback(_obs, _el, name, _ref):
    notices.heard(name)


# ---- what is there now ---------------------------------------------------------------------------------------
@dataclass
class Look:
    app: str = ""
    pid: int = 0
    window: object = None
    title: str = ""
    dialog: bool = False
    sheet: str | None = None        # the name of an open sheet; None = there is none
    box: object = None              # the sheet, or the alert, that has to be answered before anything else in the app
    windows: int = 0
    focus: object = None
    focus_name: str = ""
    field: bool = False
    own: str | None = None          # the pressed control: its value, or its name when it has none


def look(pid: int | None = None, el=None) -> Look:
    pid = pid or ax_tree.front_pid()
    win, focus, every = _many(AX.AXUIElementCreateApplication(pid), ["AXFocusedWindow", "AXFocusedUIElement", "AXWindows"])
    out = Look(ax_tree._app_name(pid), pid, win, windows=len(every or []), focus=focus)
    if win is not None:
        title, sub, modal, kids = _many(win, ["AXTitle", "AXSubrole", "AXModal", "AXChildren"])
        out.box = win if modal or sub == "AXSystemDialog" else None
        out.title, out.dialog = _clean(title), sub in ("AXDialog", "AXSystemDialog")
        for k in list(kids or [])[:60]:
            if _attr(k, "AXRole") == "AXSheet":
                out.box = k
                out.sheet = ax_tree._inner_text(_attr(k, "AXChildren")) or ""
                break
    if focus is not None:
        role, title, desc = _many(focus, ["AXRole", "AXTitle", "AXDescription"])
        out.field = role in ax_tree.FIELDS
        out.focus_name = _clean(title) or _clean(desc) or (ax_tree._field(focus, role, "")[0] if out.field else "")
    if el is not None:
        out.own = ax_tree.state(el)
    return out


def inside(box, seconds: float = 0.25) -> tuple[str, list]:
    """(its words in one line, the controls in it) of a dialog."""
    items, _ = ax_tree._walk(box, time.monotonic() + seconds)
    says = _clean(_attr(box, "AXTitle"))
    for it in items:
        if it.role in ("StaticText", "Heading") and it.label not in says and len(says) < 160:
            says = f"{says} {it.label}".strip()
    return says[:200], items


def _named(kind: str, name: str) -> str:
    return f"{kind} “{name[:50]}”" if name else kind


def difference(a: Look, b: Look, heard: list[str] = ()) -> str:
    """What is different, most important first, in a few words. Empty when nothing is."""
    if a.pid != b.pid:
        return f"{b.app} is in front now"
    if a.sheet is None and b.sheet is not None:
        return _named("a dialog", b.sheet) + " opened"
    if b.sheet is None and a.sheet is not None:
        return "the dialog closed"
    if a.window != b.window:
        kind = "a dialog" if b.dialog else "the window"
        if b.windows > a.windows:
            return _named(kind if b.dialog else "a window", b.title) + " opened"
        if b.windows < a.windows:
            return _named("a dialog" if a.dialog else "the window", a.title) + " closed"
        if b.window is not None:
            return _named(kind, b.title) + " is in front now"
    if b.windows != a.windows:
        return "a window opened" if b.windows > a.windows else "a window closed"
    if a.title != b.title and b.title:
        return f"the window is now “{b.title[:60]}”"
    opened = [n for n in heard if n in ("AXMenuOpened", "AXMenuClosed")]
    if opened:
        return "a menu opened" if opened[-1] == "AXMenuOpened" else "the menu closed"
    if a.own != b.own and b.own is not None:
        if {a.own, b.own} == {"0", "1"}:
            return "it is on now" if b.own == "1" else "it is off now"
        return "it is selected now" if b.own == f"{a.own}*" else f"it now says “{b.own.rstrip('*')[:50]}”"
    if a.focus != b.focus and b.focus is not None:
        return _named("the cursor is in", b.focus_name or "a field") if b.field else \
            _named("the focus is on", b.focus_name) if b.focus_name else "the focus moved"
    return ""
