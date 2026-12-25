"""Her face as one thing: body, words and marks, told what happens and stepped by a clock.

No windows and no timers in here. `tick(now)` advances everything, updates the layers and says whether
another frame is needed, or until when it may sleep. The window part (overlay.py) hosts the two layers.
"""

from __future__ import annotations

import math
import re

import Quartz as Q

from face_limbs import Limbs
from face_body import AMBER, MOON, Body
from face_marks import Marks
from face_reach import Reach
from face_words import Words

BUSY = ("thinking", "transcribing", "acting")
LIVE = ("listening", *BUSY)
TAGS = re.compile(r"\s*\[(?:laugh|chuckle|sigh|gasp|happy|sarcastic|surprised|whispering|groan|"
                  r"clear throat|dramatic|nod|shake|bounce|hop|droop|wiggle|spin)\]\s*")
QUOTED = re.compile(r"^[“\"](.*)[”\"]$", re.S)
ERROR_S = 2.4            # how long the orb shows a problem: a short sign, then it is over
VISIT_S = 25.0           # with no new place to be for this long, she goes home


class Face:
    def __init__(self, scale: float = 2.0):
        self.body, self.words, self.marks = Body(scale), Words(scale), Marks(scale)
        self.limbs = Limbs(self.body.layer, scale)            # hands, only when he asks
        self.layer = Q.CALayer.layer()          # words and orb, in desktop points
        self.layer.addSublayer_(self.words.layer)
        self.layer.addSublayer_(self.body.layer)
        self.reach = Reach(self.limbs)                # her hands at work: the brush, a window
        self.home = (864.0, 200.0)
        self.area = self.main_area = (0.0, 0.0, 1728.0, 1117.0)   # her screen, and the main one
        self.state, self.state_t = "idle", 0.0
        self.flags: dict[str, bool] | None = None                 # None = the old wiring, which sends states
        self.problem_t = -1e9
        self.speaking, self.silent, self.listening = False, False, True
        self.deaf = False                                # her ears are closed, and she works on
        self.mic, self.voice = (0.0, 0.0), (0.0, 0.0)             # (level, when)
        self.visit: tuple[float, float] | None = None
        self.visit_t = 0.0
        self.home_at: float | None = None       # when to float home after work
        self.follow = True
        self.dragging = self.quick = False
        self.last = 0.0
        self.set_home(*self.home, jump=True)

    # ---- where she is ------------------------------------------------------------------------
    def set_home(self, x: float, y: float, jump: bool = False) -> None:
        ax, ay, aw, ah = self.area
        m = self.body.r * 1.25 + 4                               # the whole orb stays on the screen
        x, y = min(max(x, ax + m), ax + aw - m), min(max(y, ay + m), ay + ah - m)
        self.home, self.words.area = (x, y), self.area
        if self.visit is None:
            if jump:
                self.body.x.jump(x)
                self.body.y.jump(y)
            self.body.go(x, y)
        self.words.move(x, y, jump, self.body.x.response)

    def visit_point(self, x: float, y: float, now: float) -> None:
        """Go and work there: beside the point, never on it. Small steps nearby do not make her hop."""
        self.visit_t, self.home_at = now, None
        if not self.follow or self.dragging:
            return
        ax, ay, aw, ah = self.main_area
        r, b = self.body.r, self.body
        near = math.hypot(b.x.target - x, b.y.target - y)
        if self.visit is not None and r + 16 < near < 150:
            return
        side = 1 if x + 3.2 * r < ax + aw else -1
        up = -1 if y - 2.6 * r > ay else 1
        m = r * 1.25 + 4
        tx = min(max(x + side * (r + 22), ax + m), ax + aw - m)
        ty = min(max(y + up * (r + 14), ay + m), ay + ah - m)
        self.visit = (x, y)
        if b.still:                       # Reduce Motion: no flight, she fades in where she is needed
            b.x.jump(tx)
            b.y.jump(ty)
            b.alpha.value = 0.0
        b.go(tx, ty)

    def go_home(self) -> None:
        if self.visit is None:
            return
        if self.reach.started:                           # she finishes the stroke, or lets go, first
            self.home_at = self.last + 0.5
            return
        self.visit = None
        if self.body.still:
            self.body.alpha.value = 0.0
        self.set_home(*self.home, jump=self.body.still)

    # ---- what happens ------------------------------------------------------------------------
    def set_state(self, state: str, now: float) -> None:
        self.state, self.state_t = state, now
        if state in ("done", "error", "stopped", "idle"):
            self.go_home()

    def flag(self, what: str, on: bool, now: float) -> None:
        """What is true right now, one fact at a time; several can be on. Repeating one changes nothing."""
        flags = self.flags = self.flags or {}
        was, flags[what] = flags.get(what, False), bool(on)
        if what == "problem":
            flags[what] = False                    # it clears itself
            if on and now - self.problem_t > ERROR_S:
                self.problem_t = now
        elif was == bool(on):
            return
        elif what == "speaking":
            self.set_speaking(bool(on), now)
        elif what == "checking":
            self.words.checking(bool(on), now)
        elif what == "working" and not on:
            self.flag("checking", False, now)          # her tools' process may have ended in the middle of a look
            self.home_at = now + 0.6               # the next step may follow at once: no running to and fro
        elif what in ("working", "in_call", "paused") and on:
            self.home_at = None
            if what != "working":
                self.go_home()

    def gesture(self, kind: str, now: float, at: float | None = None, way: tuple | None = None, picture=None) -> None:
        if self.limbs.ask(kind, now if at is None else at, way, picture):
            return
        talking = self.look_state(now) == "listening"
        self.body.gesture(kind, now if at is None else at, now, 0.55 if talking and kind == "nod" else 1.0)

    def status(self, state: str, text: str | None, now: float) -> None:
        """The old message for everything. Its texts are sorted into his words, her reply and remarks."""
        text = TAGS.sub(" ", text or "").strip()
        self.set_state(state, now)
        quoted = QUOTED.match(text)
        if state == "listening":
            if text:
                self.words.heard(re.sub(r"\s*…$", "", text), False, now)
            elif self.words.flow is not None and self.words.kind != "heard" and not self.speaking:
                self.words.until = min(self.words.until or now + 0.7, now + 0.7)   # make room, softly
        elif state in ("thinking", "transcribing"):
            if quoted:
                self.words.heard(quoted.group(1), True, now)
        elif state == "acting":
            if text and not self.speaking:
                self.words.doing(text, now)
        elif state in ("done", "error"):
            if text:
                self.words.reply(text, now)
            elif state == "done" and not self.speaking:
                self.words.clear(now)
        elif state in ("stopped", "idle"):
            if text:
                self.words.note(text, now)
            elif state == "stopped" or not self.speaking:
                self.words.clear(now)

    def end(self, now: float) -> None:
        if self.state in LIVE:
            self.set_state("idle", now)

    def set_speaking(self, on: bool, now: float) -> None:
        self.speaking = on
        if on:
            self.voice = (0.0, self.voice[1])
        self.words.voice(on, now, cut=self.state == "listening" or bool(self.flags and self.flags.get("hearing")))

    def look_state(self, now: float) -> str:
        """The orb's shape for this moment. Her voice wins, then his, then what her hands are doing."""
        if self.flags is not None:
            f = self.flags.get
            for on, look in ((self.speaking, "speaking"), (now - self.problem_t < ERROR_S, "error"),
                             (f("hearing"), "listening"), (f("working"), "working"), (f("thinking"), "thinking"),
                             (f("in_call"), "call"), (f("paused") or f("film") or not self.listening, "muted")):
                if on:
                    return look
            return "idle"
        if self.state == "error" and now - self.state_t < ERROR_S:
            return "error"
        if self.speaking:
            return "speaking"
        if self.state == "listening":
            return "listening"
        if self.state == "acting":
            return "working"
        if self.state in BUSY:
            return "thinking"
        return "idle" if self.listening else "muted"

    # ---- time --------------------------------------------------------------------------------
    def tick(self, now: float) -> tuple[bool, float | None]:
        """One frame. (needs another frame now, otherwise when to look again)."""
        dt = now - self.last
        if not 0 < dt < 0.25:              # first frame after a sleep
            dt = 1 / 120
        dt = min(dt, 0.05)
        self.last = now
        if self.visit is not None and (now - self.visit_t > VISIT_S or self.home_at and now >= self.home_at):
            self.home_at = None
            self.go_home()
        state = self.look_state(now)
        lvl, at = self.voice if state == "speaking" else self.mic
        fresh = now - at < 0.35
        if state == "speaking" and now - at < 1.5:
            lvl = max(lvl if fresh else 0.0, 1e-4)       # a real meter, in a pause: the mouth is closed
        elif not fresh:
            lvl = 0.0                                    # no meter: the orb makes up its own syllables
        b = self.body
        b.alpha.target = 0.6 if state == "call" else 0.62 if self.flags and self.flags.get("night") and state in ("idle", "muted") else 0.8 if self.flags and self.flags.get("night") else 1.0
        quiet = bool(self.flags and (self.flags.get("film") or self.flags.get("paused")))
        b.mix.target = 1.0 if quiet or self.silent or self.deaf else 0.0
        if quiet or self.silent or self.deaf:
            b.mode = MOON if quiet else AMBER
        moves = self.marks.step(now, dt)                 # first: her hand has to be where the brush is now
        working = False
        if self.follow and not self.dragging and not b.still:
            working = self.reach.step(now, dt, b, self.marks.brush.tip, self.main_area)
            if working:
                self.visit, self.visit_t, self.home_at = b.at, now, now + 0.45
        busy = b.step(state, lvl, now, dt) or working or self.reach.busy()
        self.reach.place(dt, b)
        b.layer.setPosition_(b.at)
        self.limbs.room = {1: max(2.0, (self.main_area[0] + self.main_area[2] - b.at[0]) / b.r - 0.7), -1: max(2.0, (b.at[0] - self.main_area[0]) / b.r - 0.7)}
        limbs = self.limbs.busy()
        if limbs:
            self.limbs.swap = any(p.alpha.target > 0 and not p.left for p in self.words.panes)     # not over her words
            self.limbs.still = b.still
            limbs = self.limbs.step(dt, now, b.r, b.orb.level, state == "speaking", [b.orb.tone(t, b.dye, b.mix.value) for t in (0.1, 0.5, 0.95)])
        busy = busy or limbs
        self.words.k = b.k
        moves = self.words.step(now, dt) | moves
        # Things that travel want every picture the display can show; a turning thought does not.
        self.quick = moves or limbs or b.x.moving() or b.y.moving() or bool(b.gestures) or state == "speaking" or self.dragging
        busy = busy or moves
        wake = [t for t in (self.words.next_change(), self.marks.next_change(), b.next_change(),
                            self.problem_t + ERROR_S if now - self.problem_t < ERROR_S else None,
                            self.home_at if self.visit is not None else None,
                            self.state_t + ERROR_S if self.state == "error" and state == "error" else None,
                            self.visit_t + VISIT_S if self.visit is not None else None) if t is not None]
        return busy, min(wake) if wake else None

    def access(self, still: bool, solid: bool, contrast: bool) -> None:
        """Reduce Motion, Reduce Transparency, Increase Contrast."""
        self.body.wake()
        self.body.still = self.words.still = self.marks.still = still
        self.body.contrast = self.words.contrast = contrast
        self.words.solid = solid
        self.body.dress()
        self.words.dress()
        for s in self.body.sats:
            s.r = 0.0
