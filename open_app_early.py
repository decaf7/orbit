"""An app she is going to open starts opening while she is still writing the rest of her plan (each step runs as it
is written). Only the first step, and only an app that is installed: a web page would come twice.
The tool call that follows finds the app in front, or waits for its window."""
from __future__ import annotations

import re
import subprocess
import threading
from pathlib import Path

TOOL = "mcp__mac__do_steps"
FIRST = re.compile(r'^\s*\{\s*"steps"\s*:\s*\[\s*\{\s*"open"\s*:\s*"([^"\\]{2,40})"\s*[,}]')


def _app(name: str) -> str:
    """The real name of the app, or "" when it is not clearly one, or when she works on her own screen."""
    import actions
    import virtual_display
    if "://" in name or "/" in name or virtual_display.active():
        return ""
    t = actions.resolve(name, ("app",))
    return t.where if t else ""


def _open(where: str) -> None:
    """Asked for once: if it is on its way already nothing is sent, and the tool call that follows finds the mark and only waits (open_app_wait.py)."""
    import actions
    import open_app_wait
    app = actions.Target("app", Path(where).stem, where)
    pid = lambda: actions._pid_of(app)
    if not open_app_wait.claim(app.name, pid()):
        return
    if new := open_app_wait.asked(app.name) > 0:             # followed so that the mark goes when it is there, or gone. Claude's tool says how it went, so nobody else does
        open_app_wait.watch(app.name, pid, actions.front_pid, path=where, told=lambda e: None)
    try:
        r = subprocess.run(["open", where] if where.startswith("/") else ["open", "-a", where], capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:                   # the order went out: this Mac only needs long to say so
        return
    if r.returncode and new:
        open_app_wait.forget(app.name)


class Early:
    """Stands where the live brush stood and passes everything on to it."""

    def __init__(self, brush=None, app=_app, go=_open) -> None:
        self.brush, self.app, self.go, self.on, self.buf, self.off = brush, app, go, False, "", 0

    def start(self, tool: str) -> None:
        self.on, self.buf = tool == TOOL, ""
        if self.brush:
            self.brush.start(tool)

    def feed(self, piece: str) -> None:
        if self.brush:
            self.brush.feed(piece)
        if not self.on:
            return
        self.buf += piece
        if m := FIRST.match(self.buf):
            self.on, n = False, self.off
            threading.Thread(target=self._run, args=(m[1], n), daemon=True, name="early-open").start()
        elif len(self.buf) > 120:                       # the first step is something else
            self.on = False

    def _run(self, name: str, n: int) -> None:
        try:
            where = self.app(name)
            if where and n == self.off:                 # he has not said stop meanwhile
                self.go(where)
                print(f"[early: {name} is opening while she writes the rest]", flush=True)
        except Exception as e:                          # only a head start: the tool call opens it anyway
            print(f"[early: {name}: {type(e).__name__}: {e}]", flush=True)

    def stop(self) -> None:
        self.on = False
        if self.brush:
            self.brush.stop()

    def drop(self) -> None:
        self.on, self.off = False, self.off + 1
        if self.brush:
            self.brush.drop()


ASKS = re.compile(r"(?i)\b(?:open|go to|launch|start|play|put on|write|type|send|message|reply|answer|text|draw|search|find|check|look (?:at|in|on)|show me|make|create|add|call|read|use)\b"
                  r"|(?:افتح|روح|شغل|حط|اكتب|ارسل|أرسل|رد |ارسم|ابحث|دور|شوف|ورني|وريني|سو |سوي|ضيف|اضف|كلم|اقر)")
NOT = re.compile(r"(?i)\b(?:close|quit|don'?t|do not|never|not|without|stop|delete|uninstall|was|were|yesterday)\b|(?:سكر|قفل|لا |مو |بدون|احذف|امس|أمس|كنت)")


class Warm:
    """An app he names in a request is loaded behind his windows while he is still talking, so it is there when she needs it. It never comes to
    the front by this and an app that runs already is left alone. Nothing is kept of what he said."""

    def __init__(self, apps=None, running=None, go=None, clock=None) -> None:
        import time
        self.apps, self.running, self.go, self.clock = apps or _names, running or _runs, go or _load, clock or time.monotonic
        self.done: dict[str, float] = {}

    def __call__(self, text: str) -> None:
        if len(text) > 220 or not (ask := ASKS.search(text)) or NOT.search(text):
            return
        threading.Thread(target=self._run, args=(text[ask.start():],), daemon=True, name="warm").start()

    def _run(self, text: str) -> None:
        try:
            words = " " + re.sub(r"[^\w']+", " ", text.casefold()) + " "
            for said, (name, where) in self.apps().items():
                if f" {said} " in words and self.clock() - self.done.get(where, -1e9) > 60:
                    self.done[where] = self.clock()
                    if not self.running(where):
                        self.go(where)
                        print(f"[warm: {name} is loading while he talks]", flush=True)
                    return
        except Exception as e:                          # only a head start
            print(f"[warm: {type(e).__name__}: {e}]", flush=True)


COMMON = ("Spotify", "Discord", "WhatsApp", "Notes", "Google Chrome", "Safari", "Krita", "TextEdit", "Telegram", "Calendar", "Mail", "Freeform", "Finder")
_known: dict = {}


def _names() -> dict:
    """The spoken names, both languages, of the apps she works in most and that are installed. Words that mean other things too are left out."""
    if not _known:
        import actions
        for app in COMMON:
            t = actions.resolve(app, ("app",))
            if t:
                for said in [app, *str(actions.ALIASES.get(app, "")).split(",")]:
                    said = " ".join(re.sub(r"[^\w']+", " ", said.casefold()).split())
                    if said and said not in ("notes", "mail", "calendar", "safari park"):
                        _known[said] = (app, t.where)
    return _known


def _runs(where: str) -> bool:
    """It is open, or was asked for and is on its way. NSWorkspace's own list never changes in this process (no run loop), so its bundle id is asked."""
    import actions
    import open_app_wait
    name = Path(where).stem
    return bool(actions._pid_of(actions.Target("app", name, where))) or open_app_wait.coming(name)


def _load(where: str) -> None:
    subprocess.run(["open", "-g", "-j", where], capture_output=True, timeout=10)
