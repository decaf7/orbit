"""Opens an app before it is needed. Early starts the app of Claude's first step while the rest of the plan is still being written; Warm loads an app
that the user names while they still talk. Only installed apps: a web page would open twice. The tool call that follows finds the app there
or waits for its window."""
from __future__ import annotations

import re
import subprocess
import threading
from pathlib import Path

TOOL = "mcp__mac__do_steps"
FIRST = re.compile(r'^\s*\{\s*"steps"\s*:\s*\[\s*\{\s*"open"\s*:\s*"([^"\\]{2,40})"\s*[,}]')


def _app(name: str) -> str:
    """The app's path, or "" when it isn't clearly an app or Orbit works on her own screen."""
    import actions
    import virtual_display
    if "://" in name or "/" in name or virtual_display.active():
        return ""
    t = actions.resolve(name, ("app",))
    return t.where if t else ""


def _open(where: str) -> None:
    """Asks for the app only if nobody has yet. The tool call that follows sees the mark of open_app_wait.py and only waits."""
    import actions
    import open_app_wait
    app = actions.Target("app", Path(where).stem, where)
    pid = lambda: actions._pid_of(app)
    if not open_app_wait.claim(app.name, pid()):
        return
    # watched so that the mark goes when the app is there or gone; told does nothing, because Claude's tool reports how it went
    if new := open_app_wait.asked(app.name) > 0:
        open_app_wait.watch(app.name, pid, actions.front_pid, path=where, told=lambda e: None)
    try:
        r = subprocess.run(["open", where] if where.startswith("/") else ["open", "-a", where], capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:                   # the order went out, this Mac only takes long to say so
        return
    if r.returncode and new:
        open_app_wait.forget(app.name)


class Early:
    """Stands in the place of the live brush and passes everything on to it."""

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
            if where and n == self.off:                 # no "stop" since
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
    """Loads an app named in a request behind the windows, while the user is still talking. It never comes to the front by this, and a running app
    is left alone. Nothing of what was said is kept."""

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
        except Exception as e:
            print(f"[warm: {type(e).__name__}: {e}]", flush=True)


COMMON = ("Spotify", "Discord", "WhatsApp", "Notes", "Google Chrome", "Safari", "Krita", "TextEdit", "Telegram", "Calendar", "Mail", "Freeform", "Finder")
_known: dict = {}


def _names() -> dict:
    """Spoken name -> (app, path), in both languages, for the installed apps of COMMON. Names that are also everyday words are left out."""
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
    """It is open or on its way. Asked by bundle id, because without a run loop NSWorkspace's own list never changes in this process."""
    import actions
    import open_app_wait
    name = Path(where).stem
    return bool(actions._pid_of(actions.Target("app", name, where))) or open_app_wait.coming(name)


def _load(where: str) -> None:
    subprocess.run(["open", "-g", "-j", where], capture_output=True, timeout=10)
