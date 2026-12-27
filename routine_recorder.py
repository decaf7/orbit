"""Watch me once: the user does a job, she notes what was pressed, opened and written, and it becomes a routine she repeats without any AI call.

Only when asked, never longer than ten minutes, with a note on the screen the whole time. Controls are kept by their names, not
by places on the screen. Typing is never read key by key: the field is read once, when the user leaves it, and never a password
field, a card or a code. Presses that send, buy, delete or post stay the user's to do, and never become a step."""
from __future__ import annotations

import queue
import re
import threading
import time

import keyboards
import routines
from memory import is_secret

MOST = 600.0                   # seconds; then it ends by itself
KEYS = {36: "return", 76: "return", 48: "tab", 53: "escape"}      # the only plain keys that are told apart
FIELDS = ("AXTextField", "AXTextArea", "AXSearchField", "AXComboBox")
BROWSERS = ("Safari", "Google Chrome", "Arc", "Brave Browser", "Microsoft Edge")
OWN = re.compile(r"orbit|python", re.I)


class Notes:
    """What the user did, as steps. Nothing here touches the Mac: tests feed it by hand."""

    def __init__(self) -> None:
        self.steps: list[dict] = []
        self.his: list[str] = []            # what stays the user's to do
        self.unclear: list[str] = []
        self.app = ""

    def _add(self, step: dict) -> None:
        try:
            step = routines.clean(step)
        except routines.Refused:
            self.his.append(routines.in_words({"op": step["op"], "args": {k: v for k, v in step.items() if k != "op"}}))
            return
        if self.steps[-1:] != [step] or step["op"] in ("press", "tab"):
            self.steps.append(step)

    def front(self, app: str, url: str = "") -> None:
        if not app or OWN.search(app) or app == self.app and not url:
            return
        self.app = app
        self._add({"op": "open", "url": url} if url else {"op": "open", "name": app})

    def press(self, name: str, role: str) -> None:
        name = " ".join(name.split())
        if not name or len(name) > 80 or is_secret(name):
            self.unclear.append(f"a press in {self.app} on something without a name")
        else:
            self._add({"op": "push", "name": name, "role": role.removeprefix("AX"), "app": self.app})

    def chord(self, keys: str) -> None:
        self._add({"op": "press", "keys": keys})

    def wrote(self, text: str | None, field: str) -> None:
        if text is None or is_secret(text):
            self.his.append(f"what he typed into {field or 'a private field'}")
        elif text.strip():
            if len(text) > 600:
                self.unclear.append(f"a long text in {field or self.app}")
            elif self.steps and self.steps[-1]["op"] == "write" and self.steps[-1]["args"].get("field", "") == field:
                self.steps[-1]["args"]["text"] = text
            else:
                self._add({"op": "write", "text": text, "field": field, "app": self.app})

    def tell(self) -> str:
        out = [f"{i}. {routines.in_words(s)}" for i, s in enumerate(self.steps, 1)] or ["Nothing I could note."]
        if self.his:
            out.append("Stays his own to do, not in the routine: " + "; ".join(dict.fromkeys(self.his)))
        if self.unclear:
            out.append("Not clear, ask him: " + "; ".join(dict.fromkeys(self.unclear)))
        return "\n".join(out)


class Watcher:
    """Looks on through a listen-only tap: it can't change or hold back anything the user does."""

    def __init__(self, show=lambda text: None) -> None:
        self.show, self.notes, self.on = show, Notes(), False
        self._q: queue.Queue = queue.Queue()
        self._loop = None
        self._field = None              # (element, its name): where the user is typing now

    def start(self) -> str:
        if self.on:
            return "I'm already watching."
        self.notes, self._field, self._q = Notes(), None, queue.Queue()
        ready: queue.Queue = queue.Queue()
        self.on = True
        threading.Thread(target=self._listen, args=(ready,), daemon=True, name="watch-me").start()
        try:
            ok = ready.get(timeout=3)
        except queue.Empty:
            ok = False
        if not ok:
            self.stop()
            from connections import HANDS
            return f"Error: macOS doesn't let me see what he does (System Settings, Privacy & Security, {HANDS[0]})."
        self._work = threading.Thread(target=self._note, daemon=True, name="watch-me-notes")
        self._work.start()
        self.show("Watching what you do. Say “done” when you're finished.")
        return "Watching. Tell him in a few words to do it once and say done."

    def stop(self) -> None:
        if not self.on:
            return
        self.on = False
        self._q.put(None)
        if self._loop is not None:
            import Quartz as Q
            Q.CFRunLoopStop(self._loop)
        work = getattr(self, "_work", None)
        if work and work is not threading.current_thread():
            work.join(5)
        self.show("")

    def _listen(self, ready) -> None:
        import Quartz as Q
        from takeover import TAG
        CMD, SHIFT, ALT, CTRL = Q.kCGEventFlagMaskCommand, Q.kCGEventFlagMaskShift, Q.kCGEventFlagMaskAlternate, Q.kCGEventFlagMaskControl

        def seen(_p, kind, ev, _r):
            if Q.CGEventGetIntegerValueField(ev, Q.kCGEventSourceUserData) == TAG:
                return ev
            if kind == Q.kCGEventLeftMouseDown:
                p = Q.CGEventGetLocation(ev)
                self._q.put(("press", p.x, p.y))
            elif kind == Q.kCGEventKeyDown:
                flags = Q.CGEventGetFlags(ev)
                code = Q.CGEventGetIntegerValueField(ev, Q.kCGKeyboardEventKeycode)
                if flags & (CMD | CTRL):                    # a shortcut, not writing
                    self._q.put(("chord", code, [n for m, n in ((CMD, "cmd"), (CTRL, "ctrl"), (ALT, "alt"), (SHIFT, "shift")) if flags & m]))
                else:                                       # which letter it was is not looked at
                    self._q.put(("key", KEYS.get(code, "")))
            elif kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                Q.CGEventTapEnable(tap, True)
            return ev
        mask = Q.CGEventMaskBit(Q.kCGEventLeftMouseDown) | Q.CGEventMaskBit(Q.kCGEventKeyDown)
        tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGTailAppendEventTap, Q.kCGEventTapOptionListenOnly, mask, seen, None)
        if tap is None:
            return ready.put(False)
        self._loop = Q.CFRunLoopGetCurrent()
        Q.CFRunLoopAddSource(self._loop, Q.CFMachPortCreateRunLoopSource(None, tap, 0), Q.kCFRunLoopCommonModes)
        ready.put(True)
        Q.CFRunLoopRun()
        Q.CGEventTapEnable(tap, False)
        Q.CFMachPortInvalidate(tap)

    def _note(self) -> None:
        end = time.monotonic() + MOST
        while True:
            try:
                ev = self._q.get(timeout=max(0.1, end - time.monotonic()))
            except queue.Empty:
                ev = None
            try:
                if ev is None:
                    self._leave_field()
                    break
                self._one(*ev)
            except Exception as e:  # noqa: BLE001 - one unreadable control must not end the rest
                print(f"[watch me: {type(e).__name__}: {e}]", flush=True)
                self.notes.unclear.append(f"something in {self.notes.app}")
        if self.on:                                         # the time was up
            self.stop()

    def _one(self, kind: str, *a) -> None:
        import ax_tree
        if kind == "press":
            el, role, pid = ax_tree.at(*a)
            name = ax_tree._label(el) if el is not None else ""
            self._leave_field()
            app = ax_tree._app_name(pid) if pid else ""
            if OWN.search(app):
                return
            if app == "Dock":
                return self.notes.front(name) if name else None
            self._front(app)
            if role in FIELDS or el is None and ax_tree.focused(pid)[1] in FIELDS:
                return None                                 # writing there names the field
            self.notes.press(name, role)
        elif kind == "chord":
            self._leave_field()
            name = _letter(a[0])
            if name and not (name == "space" or name == "tab" and "cmd" in a[1]):      # app switching shows as the app itself
                self._front()
                self.notes.chord("+".join([*a[1], name]))
        elif a[0] == "return":
            self._leave_field()
            if self.notes.app in BROWSERS:                  # a search or an address: the page it led to is the step
                import player
                time.sleep(1.5)
                try:
                    if (url := player._url(self.notes.app) or "").startswith("http"):
                        if self.notes.steps and self.notes.steps[-1]["op"] == "write":
                            self.notes.steps.pop()
                        return self.notes.front(self.notes.app, url)
                except Exception as e:  # noqa: BLE001 - then the Return itself is noted
                    print(f"[watch me: no address, {e}]", flush=True)
            self.notes.chord("return")
        elif a[0]:
            self._leave_field()
        elif self._field is None:
            self._front()
            el, role, value = ax_tree.focused()
            self._field = (el, ax_tree._field(el, role, "")[0] if role in FIELDS else "", value is None)

    def _leave_field(self) -> None:
        import ax_tree
        if self._field is None:
            return
        (el, name, private), self._field = self._field, None
        value = None if private or el is None else ax_tree._attr(el, "AXValue")
        self.notes.wrote(value if isinstance(value, str) else None, " ".join((name or "").split())[:80])

    def _front(self, app: str = "") -> None:
        import ax_tree
        self.notes.front(app or ax_tree._app_name(ax_tree.front_pid()))


def _letter(code: int) -> str:
    """The key of a shortcut: by the active keyboard, else by its place on an American one, which is the same on an Arabic one."""
    table = {0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v", 11: "b", 12: "q", 13: "w", 14: "e", 15: "r", 16: "y",
             17: "t", 18: "1", 19: "2", 20: "3", 21: "4", 22: "6", 23: "5", 25: "9", 26: "7", 28: "8", 29: "0", 31: "o", 32: "u", 34: "i", 35: "p",
             36: "return", 37: "l", 38: "j", 40: "k", 45: "n", 46: "m", 48: "tab", 49: "space", 51: "delete", 123: "left", 124: "right", 125: "down", 126: "up"}
    name = table.get(code, "")
    if not name.isdigit() and (c := keyboards.written(code)):      # the figures stay where they are, whatever is printed above them
        return c if c.isascii() and c.isalpha() else name if len(name) > 1 else ""
    return name
