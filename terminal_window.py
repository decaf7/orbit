"""The Terminal window Claude Code works in: out of the way while the two of them work, back when they are done.

Only that one window of Apple's Terminal, found by the line (tty) its Claude Code runs on; an editor or another terminal app is left
alone. Never while he types. Each time their card opens it goes down if it isn't yet; only his click on the card's button keeps it up."""
from __future__ import annotations

import subprocess
import threading
import time

IDLE = 3.0               # he has pressed no key for so long: he isn't in the middle of a line
PATIENCE = 90.0          # and after so long of waiting for that it stays as it is
AGAIN = 1800.0           # he brought it back: not hidden again for so long
FIND = '''on run {t, what}
tell application "Terminal"
repeat with w in windows
try
repeat with b in tabs of w
if tty of b is t then
if what is "hide" then set miniaturized of w to true
if what is "show" then
set miniaturized of w to false
set index of w to 1
end if
return miniaturized of w as text
end if
end repeat
end try
end repeat
end tell
return "none"
end run'''


def line_of(pid: int, ps=None) -> str | None:
    """The tty of the Claude Code that this process belongs to, if it runs in Apple's Terminal."""
    ps = ps or (lambda p: subprocess.run(["ps", "-o", "ppid=,tty=,comm=", "-p", str(p)], capture_output=True, text=True, timeout=3).stdout.split(None, 2))
    tty = None
    for _ in range(14):
        row = ps(pid)
        if len(row) < 3:
            return None
        if row[1].startswith("ttys"):
            tty = tty or "/dev/" + row[1]
        if "/Terminal.app/Contents/MacOS/" in row[2]:
            return tty
        if "/Contents/MacOS/" in row[2] and "/Python.app/" not in row[2] and tty:        # another app's terminal
            return None
        pid = int(row[0])
        if pid <= 1:
            return None
    return None


def tell(tty: str, what: str) -> str:
    r = subprocess.run(["osascript", "-e", FIND, tty, what], capture_output=True, text=True, timeout=8)
    return r.stdout.strip() if r.returncode == 0 else "error: " + r.stderr.strip()[:160]


class TerminalWindow:
    """changed(state): "" = not known, "shown", "hidden", for the button on the card."""

    def __init__(self, changed=lambda s: None, log=print, idle=None, tell=tell, line_of=line_of, now=time.monotonic, sleep=time.sleep) -> None:
        self.changed, self.log, self.tell, self.line_of, self.now, self.sleep = changed, log, tell, line_of, now, sleep
        self.idle = idle or _idle
        self.tty, self.state, self.ours, self.kept, self.asked = "", "", False, -1e9, 0
        self.on = False                      # they are at work together
        self.lock = threading.Lock()

    def seen(self, pid: int) -> None:
        """Claude Code said something: from which window?"""
        if tty := self.line_of(pid):
            if tty != self.tty:
                self.tty, self.kept, self.ours = tty, -1e9, False
                self._now("shown")
                if self.on:                  # another window than before, in the middle of it: this one goes down too
                    threading.Thread(target=self.together, daemon=True, name="terminal").start()

    def _now(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.changed(state)

    def _do(self, what: str) -> bool:
        with self.lock:
            got, want = self.tell(self.tty, what), "true" if what == "hide" else "false"
            for _ in range(8):               # the window is still on its way: Terminal says the old state for a moment
                if got == want or got not in ("true", "false"):
                    break
                self.sleep(0.25)
                got = self.tell(self.tty, "look")
        ok = got == want
        if ok:
            self._now("hidden" if what == "hide" else "shown")
        else:
            self.log(f"[terminal: could not {what} it: {got}]")
        return ok

    def together(self) -> None:
        """They begin: away with it, as soon as he isn't typing."""
        self.on = True
        self.asked += 1
        mine, end = self.asked, self.now() + PATIENCE
        while self.idle() < IDLE:
            if self.now() > end or mine != self.asked:
                return
            self.sleep(0.5)
        if mine != self.asked or not self.tty or self.now() - self.kept < AGAIN:
            return
        if self.tell(self.tty, "look") == "true":       # down already, by her or by him
            return self._now("hidden")
        self.ours = self._do("hide") or self.ours

    def done(self) -> None:
        """The work is over: what he wants to read next is in there."""
        self.on = False
        self.asked += 1
        if self.ours and self.tty:
            self.ours = not self._do("show")

    def gone(self) -> None:
        """Claude Code was closed. If only that, and its window is still down in the Dock, it comes back; then there is none to know."""
        tty = self.tty
        self.done()
        if self.tty == tty:                  # not a new one meanwhile
            self.tty, self.ours = "", False
            self._now("")

    def flip(self) -> None:
        """His click on the card's button."""
        self.asked += 1
        if self.tty:
            hidden = self.tell(self.tty, "look") == "true"
            if self._do("show" if hidden else "hide"):
                self.ours, self.kept = not hidden, self.now() if hidden else -1e9


def _idle() -> float:
    """Seconds since a key was pressed. The mouse doesn't count: moving it is not writing."""
    import Quartz as Q
    return float(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, Q.kCGEventKeyDown))
