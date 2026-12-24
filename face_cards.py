"""Small cards near the orb: notes about problems, background jobs, and the guided voice learning. None takes the keyboard."""

from __future__ import annotations

import Quartz
from AppKit import NSEvent, NSButton, NSFont, NSFontAttributeName, NSPanel, NSTextField, NSTrackingArea, NSView
from Foundation import NSMakeRect, NSString

from face_body import SAT_COLOR, color
from face_controls import glass_panel, gray, symbol
from face_motion import Spring, clamp, is_rtl
from face_stage import rect_up

ROW, CARD_W, PEEK_S = 46.0, 292.0, 6.0
ENROLL_W, ENROLL_H, BARS = 440.0, 176.0, 40


class CardPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return False


def label(text: str, frame, size: float, alpha: float = 0.96, weight: float = 0.0, lines: int = 1):
    f = NSTextField.labelWithString_(text)
    f.setFrame_(frame)
    f.setFont_(NSFont.systemFontOfSize_weight_(size, weight))
    f.setTextColor_(gray(1, alpha))
    f.setMaximumNumberOfLines_(lines)
    f.cell().setLineBreakMode_(4 if lines == 1 else 0)       # one line ends in "…", more lines wrap
    rtl = is_rtl(text)
    f.setBaseWritingDirection_(1 if rtl else 0)
    f.setAlignment_(2 if rtl else 0)
    return f


def _tall(text: str, w: float, size: float) -> float:
    """How high this text is when it wraps at w."""
    r = NSString.stringWithString_(text).boundingRectWithSize_options_attributes_((w, 10000), 1 | 2, {NSFontAttributeName: NSFont.systemFontOfSize_(size)})
    return float(r.size.height) + 3


class Flat(NSView):
    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, _):
        return True


class Row(Flat):
    """One job. The whole row opens its result."""

    def mouseUp_(self, event):
        p = self.convertPoint_fromView_(event.locationInWindow(), None)
        if Quartz.CGRectContainsPoint(self.bounds(), p):
            self.pressed()

    def accessibilityPerformPress(self):
        self.pressed()
        return True


class XButton(NSButton):
    def acceptsFirstMouse_(self, _):
        return True

    def mouseDown_(self, _):
        self.setAlphaValue_(0.5)           # answers on the way down
        self.down = NSEvent.mouseLocation()

    def mouseUp_(self, event):
        self.setAlphaValue_(1.0)
        p, now, was = self.convertPoint_fromView_(event.locationInWindow(), None), NSEvent.mouseLocation(), getattr(self, "down", None)
        still = was is not None and abs(now.x - was.x) < 6 and abs(now.y - was.y) < 6      # the card grew under a finger that never moved
        self.down = None
        if still or Quartz.CGRectContainsPoint(self.bounds(), p):
            self.pressed()

    def accessibilityPerformPress(self):
        self.pressed()
        return True


def x_button(frame, says: str, act, pic: str = "xmark", size: float = 10):
    b = XButton.alloc().initWithFrame_(frame)
    b.setImage_(symbol(pic, size, 0.4, says))
    b.setBordered_(False)
    b.setContentTintColor_(gray(1, 0.7))
    b.setToolTip_(says)
    b.setAccessibilityLabel_(says)
    b.pressed = act
    return b


class Card:
    """A panel that fades and settles a few points, from where it is now."""

    def __init__(self, w: float, h: float, sharing: int, solid: bool, radius: float = 16):
        self.panel, self.glass = glass_panel(CardPanel, w, h, radius, sharing, solid)
        self.w, self.h, self.x, self.y = w, h, 0.0, 0.0
        self.show = Spring(0.0, 0.26, eps=0.004)
        self.still = False
        self.panel.setAlphaValue_(0.0)

    def open(self, on: bool) -> None:
        self.show.target = 1.0 if on else 0.0
        if on and not self.panel.isVisible():
            self.panel.orderFrontRegardless()

    def is_open(self) -> bool:
        return self.show.target > 0

    def place(self, x: float, y: float) -> None:
        self.x, self.y = x, y
        lift = 0.0 if self.still else -6 * (1 - clamp(self.show.value))
        self.panel.setFrame_display_(rect_up(round(x), y + lift, self.w, self.h), True)

    def step(self, dt: float) -> bool:
        if not self.show.step(dt):
            if self.show.value == 0.0 and self.panel.isVisible():
                self.panel.orderOut_(None)
            return False
        self.panel.setAlphaValue_(clamp(self.show.value))
        self.place(self.x, self.y)
        return True


class JobsCard(Card):
    """The jobs when he points at the satellites; only the finished one when a job ends."""

    def __init__(self, emit, sharing: int, solid: bool):
        super().__init__(CARD_W, ROW + 12, sharing, solid)
        self.emit, self.jobs, self.shown = emit, [], None
        self.pointing = self.over = False
        self.peek: dict[str, float] = {}   # finished job -> until when it is shown
        self.body = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, CARD_W, ROW + 12))
        self.glass.addSubview_(self.body)

    def set_jobs(self, jobs: list[dict], now: float) -> None:
        was = {str(j.get("id")): j.get("state") for j in self.jobs}
        for j in jobs:
            key = str(j.get("id"))
            if was.get(key) == "running" and j.get("state") in ("done", "failed"):
                self.peek[key] = now + PEEK_S
        self.jobs = [dict(j) for j in jobs if isinstance(j, dict)]
        self.update(now)

    def point(self, on: bool, now: float) -> None:
        """The pointer is on the orb. Leaving gives him time to reach the card."""
        self.pointing = on
        self.away = now + 0.35
        self.update(now)

    def rows(self, now: float) -> list[dict]:
        live = [j for j in self.jobs if j.get("state", "running") == "running" or self.peek.get(str(j.get("id")), 0) > now]
        if self.pointing or self.over or (self.is_open() and now < getattr(self, "away", 0)):
            return live[:5]
        return [j for j in live if self.peek.get(str(j.get("id")), 0) > now][:3]

    def next_change(self, now: float) -> float | None:
        t = [v for v in self.peek.values() if v > now] + [v for v in [getattr(self, "away", 0)] if v > now]
        return min(t) if t else None

    def update(self, now: float) -> None:
        rows = self.rows(now)
        self.open(bool(rows))
        key = [(j.get("id"), j.get("title"), j.get("state"), j.get("note")) for j in rows]
        if not rows or key == self.shown:
            return                         # closing keeps its last rows, so it does not empty while it fades
        self.shown = key
        self.h = len(rows) * ROW + 12
        self.panel.setContentSize_((CARD_W, self.h))
        self.body.setFrame_(NSMakeRect(0, 0, CARD_W, self.h))
        for v in list(self.body.subviews()):
            v.removeFromSuperview()
        for i, j in enumerate(rows):
            self.body.addSubview_(self._row(j, i))
        self.place(self.x, self.y)

    def _row(self, j: dict, i: int):
        job, state = str(j.get("id")), j.get("state", "running")
        title, note = str(j.get("title") or "Job"), str(j.get("note") or {"running": "Working on it"}.get(state, state))
        r = Row.alloc().initWithFrame_(NSMakeRect(0, 6 + i * ROW, CARD_W, ROW))
        r.setWantsLayer_(True)
        dot = Quartz.CALayer.layer()
        dot.setFrame_(((16, 15), (7, 7)))
        dot.setCornerRadius_(3.5)
        dot.setBackgroundColor_(color(*SAT_COLOR.get(state, SAT_COLOR["running"])))
        r.layer().addSublayer_(dot)
        r.addSubview_(label(title, NSMakeRect(32, 6, CARD_W - 72, 18), 13, 0.96, 0.23))
        r.addSubview_(label(note, NSMakeRect(32, 24, CARD_W - 72, 16), 11.5, 0.68))
        r.pressed = lambda: self.emit(ev="job_open", id=job)
        r.setAccessibilityElement_(True)
        r.setAccessibilityRole_("AXButton")
        r.setAccessibilityLabel_(f"{title}, {state}. {note}")
        if state == "running":
            r.addSubview_(x_button(NSMakeRect(CARD_W - 36, 11, 24, 24), f"Cancel {title}",
                                   lambda: self.emit(ev="job_cancel", id=job)))
        return r


class EnrollCard(Card):
    """One line to read at a time, with a live picture of his voice and how far he is."""

    def __init__(self, emit, sharing: int, solid: bool):
        super().__init__(ENROLL_W, ENROLL_H, sharing, solid, 22)
        self.until: float | None = None
        b = self.body = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, ENROLL_W, ENROLL_H))
        b.setWantsLayer_(True)
        self.glass.addSubview_(b)
        self.head = label("", NSMakeRect(24, 18, ENROLL_W - 80, 16), 12, 0.7, 0.23)
        self.line = label("", NSMakeRect(24, 42, ENROLL_W - 48, 60), 20, 0.98, 0.3, lines=2)
        b.addSubview_(self.head)
        b.addSubview_(self.line)
        self.x_btn = x_button(NSMakeRect(ENROLL_W - 42, 14, 26, 26), "Cancel", lambda: (self.open(False), emit(ev="enroll_cancel")))
        b.addSubview_(self.x_btn)
        self.level = 0.0
        self.trace = [Spring(0.0, 0.16, eps=0.004) for _ in range(BARS)]
        self.bars = []
        for i in range(BARS):
            lay = Quartz.CALayer.layer()
            t = i / (BARS - 1)
            lay.setBackgroundColor_(color(1.0 - 0.55 * t, 0.45 + 0.17 * t, 0.62 + 0.38 * t))
            lay.setCornerRadius_(1.5)
            b.layer().addSublayer_(lay)
            self.bars.append(lay)
        self.done = Spring(0.0, 0.5, eps=0.002)
        self.rail, self.fill = Quartz.CALayer.layer(), Quartz.CALayer.layer()
        for lay, c in ((self.rail, color(1, 1, 1, 0.16)), (self.fill, color(1, 1, 1, 0.92))):
            lay.setCornerRadius_(1.5)
            lay.setBackgroundColor_(c)
            b.layer().addSublayer_(lay)
        self.rail.setFrame_(((24, ENROLL_H - 24), (ENROLL_W - 48, 3)))
        self.next_bar = 0.0
        self.draw()

    def show_step(self, step, line: str, progress: float, level: float, now: float, head: str = "") -> None:
        """step: a number (which line), "done", or "close"."""
        if step in ("close", "cancel", None) or (not line and step != "done"):
            self.open(False)
            return
        ar = is_rtl(line or str(self.line.stringValue()))
        if step == "done":
            line = line or ("تمام، حفظت صوتك" if ar else "Got it. I know your voice now.")
            progress, self.until = 1.0, now + 2.4
        else:
            self.until = None
        head = head if head and step != "done" else ("أتعلّم صوتك، اقرأ بصوت عالٍ" if ar else "Learning your voice. Read this aloud") if step != "done" else ("شكراً" if ar else "Thank you")
        for f, text in ((self.head, head), (self.line, line)):
            if str(f.stringValue()) != text:
                f.setStringValue_(text)
                f.setBaseWritingDirection_(1 if ar else 0)
                f.setAlignment_(2 if ar else 0)
        self.head.setFrameOrigin_((56 if ar else 24, 18))
        self.x_btn.setFrameOrigin_((16 if ar else ENROLL_W - 42, 14))
        self.rtl = ar
        self.done.target = clamp(float(progress or 0))
        self.level = clamp(float(level or 0))
        self.open(True)

    def step(self, dt: float, now: float = 0.0) -> bool:
        busy = super().step(dt)
        if not self.is_open():
            return busy
        if self.until is not None and now >= self.until:
            self.until = None
            self.open(False)
        if now >= self.next_bar:           # the voice runs through the picture, 20 steps a second
            self.next_bar = now + 0.05
            for a, b in zip(self.trace[:-1], self.trace[1:]):
                a.target = b.target
            self.trace[-1].target = self.level
        for s in self.trace:
            s.step(dt)
        self.done.step(dt)
        self.draw()
        return True

    def draw(self) -> None:
        gap = (ENROLL_W - 48) / BARS
        for i, (s, lay) in enumerate(zip(self.trace, self.bars)):
            h = 3 + 25 * clamp(s.value)
            lay.setFrame_(((24 + i * gap + (gap - 3) / 2, 126 - h / 2), (3, h)))
            lay.setOpacity_(0.35 + 0.65 * clamp(s.value * 2.5))
        w = (ENROLL_W - 48) * clamp(self.done.value)
        self.fill.setFrame_(((ENROLL_W - 24 - w if getattr(self, "rtl", False) else 24, ENROLL_H - 24), (w, 3)))
