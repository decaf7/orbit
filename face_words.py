"""The words beside her: his while he talks (quiet), then hers in step with her voice.

There is one place for words. His sentence dissolves upward as hers begins, in the same soft backing, so
nothing blinks off and on again. The first line sits level with the orb and lines are added below it. The
backing always lives on the same side of her, whatever the language: Arabic starts at its right edge.
"""

from __future__ import annotations

import re

import Quartz as Q

from face_body import color
from face_motion import STRONG, Glide, Spring, clamp, is_rtl, smooth
from face_text import Flow, Look, clean

GAP = 40.0               # from the orb's centre to the backing, at size 1.0
PAD_X, PAD_Y = 13.0, 7.0
EDGE = 12.0              # never closer than this to the edge of the screen
CALM = 42.0              # silent mode: characters a second as they appear
CUT_HOLD = 1.6           # how long the words of a cut-off reply stay
LEAVE = 0.22             # words that go, go in this long
READ = 21.0              # characters a second when he has to read instead of listen
ASK_HOLD = 45.0          # a question waits for its answer, but not for ever


def same_words(a: str, b: str) -> bool:
    """Is b what is already on screen? (Pieces and the full reply differ only in spaces and signs.)"""
    x, y = (re.sub(r"[\W_]+", "", clean(t)).lower() for t in (a, b))
    return bool(y) and (x == y or (len(y) > 12 and (x.endswith(y) or y.startswith(x) and len(x) > 0.9 * len(y))))


class Pane:
    """The soft backing behind words. It belongs to one side of the orb; the other side gets a new one."""

    def __init__(self, left: bool):
        self.left = left
        self.w, self.h = Spring(0, 0.34, eps=0.1), Spring(0, 0.34, eps=0.1)
        self.alpha = Spring(0, 0.26, eps=0.004)
        self.layer = Q.CALayer.layer()
        self.layer.setAnchorPoint_((0, 0))
        self.layer.setBorderWidth_(0.75)
        self.fresh = True
        self.rect = (0.0, 0.0, 0.0, 0.0, 0.0)        # x, y, w, h, radius

    def dress(self, style: str, solid: bool, contrast: bool) -> None:
        light, a = style == "light", 0.96 if solid or contrast else 0.56
        if style == "none" and not solid and not contrast:
            self.layer.setBackgroundColor_(None)
            self.layer.setBorderColor_(None)
            return
        edge = 0.9 if contrast else 0.16
        self.layer.setBackgroundColor_(color(1, 1, 1, max(a, 0.78)) if light else color(0.055, 0.05, 0.085, a))
        self.layer.setBorderColor_(color(0, 0, 0, edge * 0.7) if light else color(1, 1, 1, edge))

    def step(self, dt: float, still: bool) -> bool:
        if still:
            self.w.jump(self.w.target)
            self.h.jump(self.h.target)
        return self.w.step(dt) | self.h.step(dt) | self.alpha.step(dt)

    def put(self, home: tuple[float, float], off: float, y: float) -> None:
        w, h = self.w.value, self.h.value
        x = home[0] - off - w if self.left else home[0] + off
        r = min(h / 2, 19.5)
        self.rect = (x, y, w, h, r)
        self.layer.setFrame_(((x, y), (w, h)))
        self.layer.setCornerRadius_(r)
        self.layer.setOpacity_(clamp(self.alpha.value))


DOING = {"opening": "أفتح", "pressing": "أضغط", "typing": "أكتب", "scrolling": "أنزّل الصفحة", "dragging": "أسحب", "clicking": "أضغط", "painting": "أرسم",
         "drawing": "أرسم", "choosing": "أختار", "looking": "أشوف الشاشة", "reading": "أقرأ", "zooming": "أقرّب", "arranging": "أرتب النوافذ",
         "filling": "أعبّي النموذج", "waiting": "أنتظر", "showing": "أوريك", "selecting": "أحدد", "checking": "أتأكد إنها ضبطت"}
CHECKING = "Checking that it worked"
NAMED = {"opening", "pressing", "choosing"}             # these say of what


def in_arabic(text: str) -> str:
    word, _, rest = text.partition(" ")
    ar = DOING.get(word.lower())
    return text if ar is None else f"{ar} {rest}".strip() if word.lower() in NAMED else ar


class Words:
    def __init__(self, scale: float = 2.0):
        self.look = Look(scale=scale)
        self.arabic = False                   # the language he spoke last
        self.max_w, self.visible, self.k = 460.0, 2, 1.0
        self.style = "dark"                      # dark, light or none (the backing)
        self.still = self.contrast = self.solid = False
        self.hidden = False                      # the user switched text off
        self.looks = False                       # she is checking whether it worked
        self.reading = False                     # nothing is spoken: he reads
        self.home = (400.0, 200.0)
        self.hx, self.hy = Glide(400.0, eps=0.05), Glide(200.0, eps=0.05)    # the way there, side by side with the orb
        self.area = (0.0, 0.0, 1728.0, 1117.0)   # the usable part of the screen: x, y, w, h
        self.flow: Flow | None = None
        self.kind = ""                           # heard, said or note
        self.leaving: list[tuple[Flow, float, float, float, float]] = []
        self.speaking = False
        self.until: float | None = None          # when the words may go
        self.later: tuple[str, bool, float] | None = None   # his words that came while she was speaking
        self.grow = True                         # the words run away from her: the backing widens without moving one
        self.lift = Spring(0, 0.3, eps=0.05)     # the first line's top, seen from her centre
        self.below = 0.0                         # how far the typing bar pushes it down
        self.now = 0.0
        self.drop = Spring(0, 0.3, eps=0.05)
        self.pane: Pane | None = None
        self.panes: list[Pane] = []              # this one and any that is fading out
        self.layer = Q.CALayer.layer()

    def dress(self) -> None:
        old = self.look
        self.look = Look(old.size, old.rgb, old.weight, old.scale, shadow=self.style == "none")
        for p in self.panes:
            p.dress(self.style, self.solid, self.contrast)

    @property
    def glass(self) -> list[tuple[float, float, float, float, float, float]]:
        """Where frosted glass belongs: x, y, w, h, radius, alpha."""
        if self.style == "none" or self.solid or self.contrast:
            return []
        return [(*p.rect, clamp(p.alpha.value)) for p in self.panes if p.alpha.value > 0.01]

    # ---- what is said ------------------------------------------------------------------------
    def heard(self, text: str, final: bool, now: float) -> None:
        """His words, live. final = he has stopped; they stay a moment, or until she answers. Empty and
        final = they were not for her: they fade."""
        text = clean(text)
        if text:
            self.arabic = is_rtl(text)
        if not text:
            self.later = None
            if final and self.kind == "heard":
                self.clear(now)
            return
        if self.hidden:
            return
        if self.speaking and self.kind == "said":       # an "mm-hm" while she talks must not wipe her words
            self.later = (text, final, now)
            return
        f = self.flow
        if self.kind != "heard" or f is None:
            self._open("heard", is_rtl(text), now)
        elif is_rtl(text) != f.rtl and STRONG.search(text) and (final or len(f.words) < 3):
            self._open("heard", not f.rtl, now)         # the first guess was the other language: the box turns too
        self.flow.replace(text, now)
        self.until = now + (2.6 if final else 6.0)      # if the ears go quiet, the words do not stay for ever

    def said(self, text: str, now: float, first: bool = False, last: bool = False,
             secs: float | None = None, starts: list[float] | None = None) -> None:
        """A piece of her reply, as its sound starts. A piece without a reply around it opens one.
        secs = how long it sounds; None = not known (the old wiring): her usual pace."""
        text = clean(text)
        if self.hidden:
            return
        if text:
            self.later = None
        fresh = first or self.kind != "said" or self.flow is None
        if fresh and text:
            pace = self.flow.cps if self.flow is not None and self.kind == "said" else None
            self._open("said", is_rtl(text), now)
            self.flow.cps = pace or self.flow.cps
        if self.flow is None or self.kind != "said":
            return
        self.flow.add(text, now, last, None, secs, starts)
        quiet = self.reading and not self.speaking and not secs
        if text and (quiet or secs == 0 and self.flow.lines > self.visible):     # he reads: at his pace
            self._read_pace(now)
        self._hold(now)

    def said_time(self, secs: float, now: float) -> None:
        """The piece that sounds now will last this long after all."""
        if self.kind == "said" and self.flow is not None and self.flow._mark:
            self.flow.retime(self.flow._mark[0] + secs, now)
            self._hold(now)

    def cut(self, now: float) -> None:
        """He spoke over her: nothing more appears. What is there stays a moment, then fades."""
        if self.kind == "said" and self.flow is not None:
            self.flow.stop(now)
            self.until = now + CUT_HOLD

    def reply(self, text: str, now: float) -> None:
        """A whole reply at once (typed, silent, or from the old wiring). If its words are already here
        it changes nothing: they must not go and come back."""
        if self.kind == "said" and self.flow is not None and same_words(self.flow.text, text):
            return self._hold(now)
        self.said(text, now, first=True, last=True)

    def note(self, text: str, now: float, seconds: float = 2.6) -> None:
        """A short remark that is not speech ("Paused")."""
        if self.hidden or not clean(text):
            return
        if self.flow is None or self.kind != "note" or self.flow.text != clean(text):
            self._open("note", is_rtl(text), now)
            self.flow.add(text, now, True, pace=120)
        self.until = now + seconds

    def doing(self, text: str, now: float) -> None:
        """What her hands are doing, live ("Opening Safari"). It never covers his words or hers."""
        if self.hidden or self.speaking or self.flow is not None and self.kind != "note" and (self.until is None or now < self.until):
            return
        self.note(in_arabic(text) if self.arabic else text, now, 1.8)

    def checking(self, on: bool, now: float) -> None:
        """She looks whether it worked: it stands there until she knows. His words and hers come first, then it takes their place (step)."""
        self.looks = on
        if on:
            self.doing(CHECKING, now)
        elif self.kind == "note" and self.flow is not None and self.flow.text in (CHECKING, in_arabic(CHECKING)):
            self.until = now + 0.5                   # no blink when she knew it a moment later

    def voice(self, on: bool, now: float, cut: bool = False) -> None:
        """Her voice began or ended. cut = he spoke over her: words she did not get to are not shown."""
        if on == self.speaking:
            return
        self.speaking = on
        if not on and not cut and self.until is not None and self.flow is not None and self.flow.cut:
            return                                      # already ending
        if not on and self.kind == "said" and self.flow is not None:
            (self.flow.stop if cut else self.flow.hurry)(now)
        if not (self.flow is not None and self.flow.cut):
            self._hold(now)
        if not on and self.later:
            text, final, t = self.later
            self.later = None
            if now - t < 2.5:
                self.heard(text, final, now)

    def clear(self, now: float) -> None:
        self._leave(now)
        self.kind = ""

    def _hold(self, now: float) -> None:
        """The last words stay readable for a moment after her voice ends."""
        f = self.flow
        if f is None or self.kind != "said":
            return
        if self.speaking:
            self.until = now + 40.0                     # her voice stopped without saying so: let go anyway
            return
        shown = " ".join(w.text for w in f.words if w.line >= f.lines - self.visible)
        ask = f.text.rstrip().endswith(("?", "؟"))
        stay = ASK_HOLD if ask else 2.6 + (0.055 if self.reading else 0.02) * len(shown)
        self.until = max(now, f.cursor) + stay

    def _read_pace(self, now: float) -> None:
        """Silent mode: the first lines come at once; each further line waits until one was read."""
        f, t, seen, line = self.flow, now, 0, 0
        ends: dict[int, int] = {}
        for w in f.words:
            seen += len(w.text) + 1
            ends[w.line] = seen
        for w in f.words:
            if w.line != line and w.line >= self.visible:
                t = max(t, now + ends[w.line - self.visible] / READ)
            line = w.line
            w.t0, t = t, t + (len(w.text) + 1) / CALM
        f.cursor, f._begun = t, 0

    # ---- where it is -------------------------------------------------------------------------
    def move(self, x: float, y: float, jump: bool, response: float) -> None:
        """Her home is somewhere else now: words and box travel with her, as one."""
        same, self.home = (x, y) == self.home, (x, y)
        for s, v in ((self.hx, x), (self.hy, y)):
            s.response, s.target = response, v
            if jump:
                s.jump(v)
        if same or self.flow is None:
            return
        if self._room(self.pane.left) < self.flow.max_w + 2 * PAD_X:
            self._turn()
        else:
            self._level(self.flow.look)

    def _room(self, left: bool) -> float:
        x, _, w, _ = self.area
        off = GAP * self.k
        return self.home[0] - off - (x + EDGE) if left else x + w - EDGE - (self.home[0] + off)

    def _turn(self) -> None:
        """No room on this side in the new place: the same words, at the same moment, on the other side."""
        f, until, now = self.flow, self.until, self.now
        self._open(self.kind, bool(f.rtl), now)
        n, self.until = self.flow, until
        if self.kind == "heard":
            return n.replace(f.text, now)
        n.words = n._lay([n._fit(w) for w in f.text.split()])
        for w, old in zip(n.words, f.words):
            w.t0 = old.t0
        n.text, n.cursor, n.cps, n.cut, n.closed, n._mark = f.text, f.cursor, f.cps, f.cut, f.closed, f._mark
        if f.cut:
            n.used = n.max_w
        n.scroll.jump(float(max(0, n.started(now) - n.visible)))

    # ---- opening and leaving -----------------------------------------------------------------
    def _open(self, kind: str, rtl: bool, now: float) -> None:
        self._leave(now, 0.16)                   # her first word is due now: make room for it
        self.kind, self.until = kind, None
        right, left = self._room(False), self._room(True)
        full = self.max_w + 2 * PAD_X
        side = right < full and left > right     # True = left of her; only when there is no room on the right
        if self.pane is None or self.pane.left != side or self.pane.alpha.target == 0.0:
            old = next((p for p in self.panes if p.left == side), None)
            for p in self.panes:
                p.alpha.target = 0.0             # it does not slide through her: one fades, one opens
            self.pane = old or Pane(side)
            if old is None:
                self.panes.append(self.pane)
                self.pane.dress(self.style, self.solid, self.contrast)
                self.layer.insertSublayer_atIndex_(self.pane.layer, 0)
            self.pane.alpha.target = 1.0
        self.grow = side == rtl
        look = self.look
        if kind != "said":
            look = Look(max(11.0, look.size - 1), look.rgb, look.weight - 0.1, look.scale, look.shadow)
        self.flow = Flow(look, max_w=min(self.max_w, max(120.0, (left if side else right) - 2 * PAD_X)),
                         visible=self.visible, still=self.still, rtl=rtl, live=kind == "heard")
        self.pane.w.response = self.pane.h.response = 0.15 if kind == "heard" else 0.3
        self.flow.layer.setOpacity_(0.0)
        self.flow.pane = self.pane
        self.flow.clip = Q.CALayer.layer()       # nothing is ever drawn outside the box
        self.flow.clip.setMasksToBounds_(True)
        self.flow.clip.addSublayer_(self.flow.layer)
        self.layer.addSublayer_(self.flow.clip)
        self._level(look)

    def _level(self, look: Look) -> None:
        """The first line is level with the orb, unless the screen ends below it."""
        one = look.line + 2 * PAD_Y
        lowest = self.area[1] + self.area[3] - EDGE - one - look.line * (self.visible - 1)
        self.lift.target = min(max(self.home[1] - one / 2, self.area[1] + 4), lowest) - self.home[1]
        if not (self.hx.moving() or self.hy.moving()):
            self.lift.jump(self.lift.target)

    def _leave(self, now: float, secs: float = LEAVE) -> None:
        if self.flow is not None:
            at = self.flow.layer.position().y - self.drop.value
            self.flow.left = (self.hx.value, self.hy.value, self.flow.layer.position().x)
            self.leaving.append((self.flow, now, at, self.flow.layer.opacity(), secs))
        self.flow, self.until = None, None

    # ---- time --------------------------------------------------------------------------------
    def next_change(self) -> float | None:
        """When something will happen by itself, for a caller that wants to sleep until then."""
        return self.until if self.flow is not None else None

    def step(self, now: float, dt: float) -> bool:
        if self.flow is not None and self.until is not None and now >= self.until:
            if self.looks and not self.speaking and not self.hidden:
                self.doing(CHECKING, now)
            else:
                self.clear(now)
        self.now = now
        f, p, busy = self.flow, self.pane, self.hx.step(dt) | self.hy.step(dt) | self.lift.step(dt)
        if f is not None:
            busy = f.step(now, dt) or busy
            wide, rows = f.shown()
            p.w.target = round(wide) + 2 * PAD_X
            p.h.target = rows * f.look.line + 2 * PAD_Y
            if p.fresh:                          # it is there in its right size at once, and only fades in
                p.w.jump(p.w.target)
                p.h.jump(p.h.target)
                p.fresh = False
        elif p is not None:
            p.alpha.target = 0.0
        self.drop.target = self.below
        busy = self.drop.step(dt) or busy
        off, y = GAP * self.k, self.hy.value + self.lift.value + self.drop.value
        for q in self.panes[:]:
            busy = q.step(dt, self.still) or busy
            q.put((self.hx.value, self.hy.value), off, y)
            if q.alpha.target == 0.0 and not q.alpha.moving():
                q.layer.removeFromSuperlayer()
                self.panes.remove(q)
                if q is self.pane:
                    self.pane = None
        if f is not None:
            f.layer.setPosition_((self._edge(f), y + PAD_Y + f.layer.position().y))
            f.box = (p.rect[0], p.rect[1] - self.drop.value, *p.rect[2:4])
            self._clip(f)
            clear = min((smooth((now - t0) / secs) for _, t0, _, _, secs in self.leaving), default=1.0)
            f.layer.setOpacity_(clear ** 2 * clamp(p.alpha.value) * (0.70 if self.kind == "heard" and not self.contrast else 1.0))
        for item in self.leaving[:]:
            flow, t0, at, a, secs = item
            q = smooth((now - t0) / secs)
            dx, dy = self.hx.value - flow.left[0], self.hy.value - flow.left[1]     # they travel with her too
            flow.layer.setPosition_((flow.left[2] + dx, at + dy + self.drop.value - (0.0 if self.still else 7 * q)))
            flow.layer.setOpacity_(a * (1 - q))
            self._clip(flow, dx, dy)
            busy = True
            if now - t0 >= secs:
                flow.clip.removeFromSuperlayer()
                self.leaving.remove(item)
        return busy

    def _clip(self, flow: Flow, dx: float = 0.0, dy: float = 0.0) -> None:
        x, y, w, h = getattr(flow, "box", (0.0, 0.0, 0.0, 0.0))
        x, y = x + dx, y + dy + self.drop.value
        if flow is not self.flow and flow.pane is self.pane and self.pane is not None:      # the box is smaller by now
            px, py, pw, ph, _ = self.pane.rect
            x2, y2 = min(x + w, px + pw), min(y + h, py + ph)
            x, y = max(x, px), max(y, py)
            w, h = max(0.0, x2 - x), max(0.0, y2 - y)
        r = ((x, y), (w, h))
        flow.clip.setBounds_(r)                  # the same coordinates inside as outside
        flow.clip.setPosition_((x + w / 2, y + h / 2))

    def _edge(self, flow: Flow) -> float:
        """Where the text starts: at her side when it runs away from her, else at the far edge of the backing."""
        off, wide = GAP * self.k + PAD_X, 0.0 if self.grow else self.pane.w.value - 2 * PAD_X
        if self.pane.left:
            return self.hx.value - off - (0.0 if flow.rtl else wide)
        return self.hx.value + off + (wide if flow.rtl else 0.0)
