"""A short word in writing that comes out of the orb.

A drop of what she is made of runs out of her and opens into a small card that stays joined to her by a liquid neck: it is
always a part of her. A thin ring round the sign is the time to read; then she draws the card back in. It hangs below her
(above, when she lives at the bottom), clear of the words beside her, and waits
inside her while she is away working. She never says these.
"""

from __future__ import annotations

import Quartz as Q
from AppKit import (NSAttributedString, NSColor, NSEvent, NSFont, NSFontAttributeName, NSForegroundColorAttributeName,
                    NSMutableParagraphStyle, NSParagraphStyleAttributeName, NSPointInRect)
from Foundation import NSMakeRect

from face_body import color, many
from face_cards import CardPanel, Flat
from face_controls import symbol
from face_motion import Spring, clamp, is_rtl, smooth
from face_stage import rect_up

TEXT_W, NOTES, GAP, SIZE = 200.0, 3, 6.0, 12.0
DUE_LEFT, AWAY = 45.0, 60.0             # a reminder: seconds it stays once he is at the Mac; and after how long without a touch he is not
LINES, STAY = 9, 6.0                   # of a panel; and how long a finished plan is still seen
COLOR = {"problem": (1.0, 0.64, 0.26), "good": (0.40, 0.90, 0.58), "info": (0.60, 0.74, 1.0), "due": (0.60, 0.74, 1.0),
         "done": (0.40, 0.90, 0.58), "running": (0.86, 0.72, 1.0), "waiting": (0.62, 0.62, 0.74), "stuck": (1.0, 0.64, 0.26), "item": (0.80, 0.70, 1.0)}
SIGN = {"problem": "exclamationmark", "good": "checkmark", "info": "sparkle", "due": "sparkle", "done": "checkmark", "stuck": "exclamationmark"}
DROP, SIGN_W, PAD_X, PAD_Y = 22.0, 18.0, 9.0, 7.0
CORNER, NECK = 16.0, 5.0               # NECK: half as wide as the neck is at rest
ROUND = 0.62                           # a corner that starts earlier and turns softer than a circle's


def styled(text: str, kind: str):
    rtl, st = is_rtl(text), NSMutableParagraphStyle.alloc().init()
    st.setBaseWritingDirection_(1 if rtl else 0)
    st.setAlignment_(2 if rtl else 0)
    st.setLineSpacing_(1.0)
    return NSAttributedString.alloc().initWithString_attributes_(text, {
        NSFontAttributeName: NSFont.systemFontOfSize_weight_(SIZE - (kind == "head"), 0.4 if kind == "head" else 0.2), NSParagraphStyleAttributeName: st,
        NSForegroundColorAttributeName: NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, {"head": 0.66, "waiting": 0.55, "done": 0.72}.get(kind, 0.97))}), rtl


def untouched() -> float:
    """Seconds since he last touched the mouse or the keyboard."""
    return float(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, Q.kCGAnyInputEventType))


def reading(text: str, secs: float = 0.0) -> float:
    """Long enough to read it, never longer: it comes, is read and goes."""
    return min(secs, 9.0) if secs > 0 else min(9.0, max(4.5, 2.0 + len(text) / 16))


def outline(x: float, y: float, w: float, h: float, r: float, join: float, peak: float, neck: float, up: bool):
    """The card, with its upper edge drawn out towards her: peak = how far, neck = half as wide as that is at its tip.
    up: the whole thing upside down."""
    p, r = Q.CGPathCreateMutable(), min(r, w / 2, h / 2)
    s = -1.0 if up else 1.0
    r2 = min(r * 1.22, w / 2, h / 2)
    k = r2 * (1 - ROUND)

    def to(a, b):
        Q.CGPathAddLineToPoint(p, None, a, s * b)

    def curve(a, b, c, d, e, f):
        Q.CGPathAddCurveToPoint(p, None, a, s * b, c, s * d, e, s * f)
    X, Y = x + w, y + h
    foot = min(neck + 9 + 0.35 * abs(peak), w / 2 - r2 * 0.6)
    tip, join = join, clamp(join, x + r2 * 0.6 + foot, max(x + r2 * 0.6 + foot, X - r2 * 0.6 - foot))
    left, right = max(x + r2, join - foot), min(X - r2, join + foot)
    Q.CGPathMoveToPoint(p, None, x + r2, s * y)
    to(left, y)
    curve(left + (tip - neck - left) * 0.66, y, tip - neck, y - peak * 0.22, tip - neck, y - peak)      # a waist, its tip just inside her edge
    to(tip + neck, y - peak)
    curve(tip + neck, y - peak * 0.22, right - (right - tip - neck) * 0.66, y, right, y)
    to(X - r2, y)
    curve(X - k, y, X, y + k, X, y + r2)
    to(X, Y - r2)
    curve(X, Y - k, X - k, Y, X - r2, Y)
    to(x + r2, Y)
    curve(x + k, Y, x, Y - k, x, Y - r2)
    to(x, y + r2)
    curve(x, y + k, x + k, y, x + r2, y)
    Q.CGPathCloseSubpath(p)
    return p


class Press(Flat):
    """Catches a click on the note: seen, away with it."""

    def mouseDown_(self, _):
        pass

    def mouseUp_(self, e):
        p = self.convertPoint_fromView_(e.locationInWindow(), None)
        self.at(self.bounds().size.height - p.y)           # from the top

    def accessibilityPerformPress(self):
        self.pressed()
        return True


class NoteCard:
    def __init__(self, sharing: int, solid: bool):
        self.notes: dict[str, dict] = {}
        self.solid, self.still, self.on, self.up = solid, False, False, False
        self.show = Spring(0.0, 0.70, 0.74, eps=0.002)                          # out of her
        self.w, self.h = Spring(0.0, 0.42, 0.72, eps=0.2), Spring(0.0, 0.42, 0.72, eps=0.2)
        self.neck = Spring(0.0, 0.46, 0.42, eps=0.03)                           # it thins as it is pulled, then settles
        self.seen = Spring(0.0, 0.30, eps=0.004)                                # the words
        self.shown, self.signs = None, []
        self.at, self.r, self.scale, self.top, self.x0 = (0.0, 0.0), 24.0, 2.0, 40.0, 0.0
        self.tones = [(0.95, 0.5, 0.75), (0.65, 0.5, 1.0), (0.45, 0.65, 1.0)]
        self.changed = lambda: None               # a note was clicked away: draw again
        self.push = lambda much: None             # she feels it leave and come back
        self.layer, self.shade, self.stuff = Q.CALayer.layer(), Q.CALayer.layer(), Q.CAGradientLayer.layer()
        self.layer.setZPosition_(-10)             # behind her: it comes out of her, not over her
        self.shade.setShadowColor_(color(0.02, 0.0, 0.06))
        self.shade.setShadowRadius_(12)
        self.shade.setShadowOffset_((0, 5))
        self.shade.setShadowOpacity_(0.34)
        self.stuff.setStartPoint_((0.5, 0.0))
        self.stuff.setEndPoint_((0.5, 1.0))
        self.cut, self.rim, self.rim_cut = Q.CAShapeLayer.layer(), Q.CAGradientLayer.layer(), Q.CAShapeLayer.layer()
        self.stuff.setMask_(self.cut)
        self.rim_cut.setFillColor_(None)
        self.rim_cut.setStrokeColor_(color(1, 1, 1))
        self.rim_cut.setLineWidth_(1.0)
        self.rim.setMask_(self.rim_cut)
        self.rim.setStartPoint_((0.5, 0.0))
        self.rim.setEndPoint_((0.5, 1.0))
        self.words = Q.CALayer.layer()
        self.stuff.addSublayer_(self.words)       # inside what it is made of: nothing ever sticks out
        for lay in (self.shade, self.stuff, self.rim):
            self.layer.addSublayer_(lay)
        self.layer.setHidden_(True)
        # a clear panel over it, only to be clicked and read out
        p = self.panel = CardPanel.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, 60, 60), 1 << 7, 2, True)
        p.setReleasedWhenClosed_(False)
        p.setOpaque_(False)
        p.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(0, 0, 0, 0.004))
        p.setHasShadow_(False)
        p.setLevel_(1001)
        p.setHidesOnDeactivate_(False)
        p.setSharingType_(sharing)
        p.setCollectionBehavior_(1 | 1 << 8)
        self.body = Press.alloc().initWithFrame_(NSMakeRect(0, 0, 60, 60))
        self.body.pressed, self.body.at = self.hide_all, self.hide_at
        self.body.setToolTip_("Click to hide")
        self.spans, self.idle = [], untouched     # (key, where its lines end), from the top
        self.body.setAccessibilityElement_(True)
        self.body.setAccessibilityRole_("AXButton")
        p.setContentView_(self.body)

    # ---- what it says ------------------------------------------------------------------------
    def set(self, key: str, text: str, kind: str, secs: float, now: float) -> None:
        """No text takes the note away. The time runs only while he can see it."""
        self.notes.pop(key, None)
        if text:
            secs = DUE_LEFT if kind == "due" else reading(text, secs)
            self.notes[key] = {"text": text, "kind": kind if kind in COLOR else "info", "left": secs, "secs": secs, "until": None}
        self.update(now)

    def panel_set(self, key: str, title: str, rows: list[dict], secs: float, now: float) -> None:
        """A small panel: a plan whose steps tick themselves off, or a few lines of a result. No rows takes it away. A plan stays until
        its last step is over; the rest goes after `secs`, or the time it takes to read."""
        old = self.notes.pop(key, None)
        rows = [(str(r.get("text") or "")[:90], str(r.get("state")) if r.get("state") in COLOR else "item") for r in rows if isinstance(r, dict) and r.get("text")][:LINES]
        if rows:
            stay = any(k in ("running", "waiting") for _, k in rows)
            plan = any(k != "item" for _, k in rows)
            whole = " ".join([title, *(t for t, _ in rows)])
            secs = STAY if plan and not secs else clamp(secs, 3, 120) if secs else clamp(3 + len(whole) / 14, 6, 20)
            self.notes[key] = {"text": title[:60], "kind": "head", "rows": rows, "stay": stay, "left": secs, "secs": secs, "until": None,
                               "was": dict(old["rows"]) if old and "rows" in old else {}}
        self.update(now)

    def hide_all(self) -> None:
        self.notes.clear()
        self.open(False)

    def hide_at(self, y: float) -> None:
        """The note he clicked goes; the others stay and close up."""
        key = next((k for k, end in self.spans if y <= end), self.spans[-1][0] if self.spans else None)
        self.notes.pop(key, None)
        if not self.notes:
            self.open(False)
        self.changed()

    def is_open(self) -> bool:
        return bool(self.notes)

    def asleep(self) -> bool:
        return not (self.notes or self.on or self.show.moving())

    def next_change(self, now: float) -> float | None:
        ends = [n["until"] for n in self.notes.values() if n["until"] and n["until"] > now]
        if any(n["kind"] == "due" and n["until"] is None for n in self.notes.values()):
            ends.append(now + 1.0)                             # look again whether he is back
        return min(ends, default=None)

    def pointed_at(self) -> bool:
        return bool(self.panel.isVisible() and NSPointInRect(NSEvent.mouseLocation(), self.panel.frame()))

    def update(self, now: float) -> None:
        over = [n for n in self.notes.values() if n["until"] and n["until"] <= now]
        if over and self.pointed_at():
            for n in over:
                n["until"] = now + 1.5                         # he is still reading
        self.notes = {k: n for k, n in self.notes.items() if not n["until"] or n["until"] > now}
        if not self.notes:
            self.open(False)

    def open(self, on: bool) -> None:
        if on == self.on:
            return
        self.on = on
        self.show.response, self.show.damping = (0.70, 0.74) if on else (0.46, 1.0)
        self.show.target = float(on)
        self.seen.response = 0.30 if on else 0.14
        if on:
            self.push(-4.5)
        else:
            self.seen.target = 0.0

    # ---- where it goes -----------------------------------------------------------------------
    def settle(self, at, r: float, area, taken: list, here: bool, now: float) -> None:
        """at: her middle. taken: (top, bottom) of the words and the bar beside her. here: she is at home, not off working."""
        ax, ay, aw, ah = area
        if at != self.at:
            self.at = at
            self.layer.setPosition_(at)
        self.r = r
        if self.notes and here:
            if self.key() != self.shown:
                self.write()
            self.open(True)
            for (_, n), ring in zip(list(self.notes.items())[-NOTES:], self.signs):
                if n["until"] is None and not n.get("stay") and not (n["kind"] == "due" and self.idle() > AWAY):
                    n["until"] = now + n["left"]
                    if ring is not None:
                        self.run_down(ring, n["left"], n["left"] / n["secs"])
        elif self.on:                                          # she leaves: back into her first
            for n in self.notes.values():
                if n["until"]:
                    n["left"], n["until"] = max(2.5, n["until"] - now), None
            self.shown = None
            self.open(False)
        if self.show.value < 0.02:
            self.up = at[1] > ay + ah * 0.6
        clear = r + 9
        for a, b in taken:
            clear = max(clear, (at[1] - a if self.up else b - at[1]) + 12)
        self.top = clear
        w = self.w.target
        self.x0 = clamp(-w / 2, ax + 12 - at[0], max(ax + 12 - at[0], ax + aw - 12 - w - at[0]))

    def key(self) -> list:
        return [(k, n["text"], n["kind"], tuple(n.get("rows", ()))) for k, n in list(self.notes.items())[-NOTES:]]

    def run_down(self, ring, secs: float, part: float) -> None:
        """The window server draws the ring down: nothing runs here meanwhile."""
        m = Q.CABasicAnimation.animationWithKeyPath_("strokeEnd")
        m.setFromValue_(clamp(part))
        m.setToValue_(0.0)
        m.setDuration_(max(0.1, secs))
        ring.setStrokeEnd_(0.0)
        ring.addAnimation_forKey_(m, "time")

    # ---- the words ---------------------------------------------------------------------------
    def write(self) -> None:
        self.shown, fresh = self.key(), self.show.value < 0.05
        if not fresh and not self.still:                        # another note joins or goes: the words melt over, the card grows with them
            fade = Q.CATransition.animation()
            fade.setType_("fade")
            fade.setDuration_(0.24)
            self.words.addAnimation_forKey_(fade, "melt")
        for lay in list(self.words.sublayers() or []):
            lay.removeFromSuperlayer()
        self.signs, rows, wide, flat = [], [], 0.0, []
        for key, text, kind, more in self.shown:
            if kind != "head" or text:
                flat.append((key, text, kind))
            flat += [(key, t, k) for t, k in more]
        for key, text, kind in flat:
            s, rtl = styled(text, kind)
            b = s.boundingRectWithSize_options_((TEXT_W, 1000), 1 | 2).size
            rows.append((s, kind, rtl, float(b.height) + 2, key, text))
            wide = max(wide, float(b.width) + 6)
        W = min(TEXT_W + 6, max(60.0, wide)) + SIGN_W + 7 + 2 * PAD_X + 3
        y, ends = PAD_Y, {}
        for s, kind, rtl, tall, key, text in rows:
            box = max(tall, SIGN_W) if kind != "head" else tall
            head = kind == "head"
            t = Q.CATextLayer.layer()
            t.setString_(s)
            t.setWrapped_(True)
            t.setAlignmentMode_("right" if rtl else "left")
            t.setContentsScale_(self.scale)
            t.setFrame_(((PAD_X + 2 if rtl or head else PAD_X + SIGN_W + 7, y + (box - tall) / 2), (W - 2 * PAD_X - (4 if head else SIGN_W + 9), tall)))
            self.words.addSublayer_(t)
            if not head:
                was = self.notes.get(key, {}).get("was", {}).get(text)
                self._sign(kind, W - PAD_X - SIGN_W if rtl else PAD_X, y + (box - SIGN_W) / 2, bool(was) and was != kind)
            y += box + GAP - (2 if self.notes.get(key, {}).get("rows") else 0)
            ends[key] = y - GAP / 2
        H, self.spans = y - GAP + PAD_Y, list(ends.items())
        self.words.setBounds_(((0, 0), (W, H)))
        self.w.target, self.h.target = W, H
        if fresh:
            self.w.jump(W)
            self.h.jump(H)
        first, per = {}, iter(self.signs)                       # one ring for each note, to run down; a panel has none
        for key, _, kind in flat:
            ring = next(per) if kind != "head" else None
            first.setdefault(key, None if self.notes.get(key, {}).get("rows") else ring)
        self.signs = [first[k] for k, *_ in self.shown]
        self.body.setAccessibilityLabel_(". ".join(t + (", " + k if k in ("done", "running", "waiting", "stuck") else "") for _, t, k in flat if t))
        self.dress()

    def _sign(self, kind: str, x: float, y: float, new: bool = False) -> None:
        c, m, disc, ring = COLOR[kind], SIGN_W / 2, Q.CALayer.layer(), Q.CAShapeLayer.layer()
        disc.setFrame_(((x + 2.5, y + 2.5), (SIGN_W - 5, SIGN_W - 5)))
        disc.setCornerRadius_(m - 2.5)
        disc.setBackgroundColor_(color(*c, 0.22))
        ring.setFrame_(((x, y), (SIGN_W, SIGN_W)))
        path = Q.CGPathCreateMutable()
        Q.CGPathAddArc(path, None, m, m, m - 1, -1.5708, 4.7124, False)
        ring.setPath_(path)
        ring.setFillColor_(None)
        ring.setStrokeColor_(color(*c, 0.95))
        ring.setLineWidth_(1.4)
        ring.setLineCap_("round")
        if kind in ("running", "waiting", "item"):
            for lay in (disc, ring):
                self.words.addSublayer_(lay)
            self.signs.append(ring)
            if kind == "item":                                  # a plain line: a small dot of her colour
                disc.setFrame_(((x + m - 2.5, y + m - 2.5), (5, 5)))
                disc.setCornerRadius_(2.5)
                disc.setBackgroundColor_(color(*c, 0.9))
                ring.setHidden_(True)
            elif kind == "waiting":
                ring.setStrokeColor_(color(*c, 0.45))
                disc.setHidden_(True)
            else:                                               # at it: an open ring that goes round
                ring.setStrokeEnd_(0.68)
                if not self.still:
                    a = Q.CABasicAnimation.animationWithKeyPath_("transform.rotation.z")
                    a.setFromValue_(0.0)
                    a.setToValue_(6.2832)
                    a.setDuration_(1.15)
                    a.setRepeatCount_(1e6)
                    ring.addAnimation_forKey_(a, "round")
            return
        img = symbol(SIGN[kind], 8, 0.6)
        iw, ih = img.size().width, img.size().height
        mark, fill = Q.CALayer.layer(), Q.CALayer.layer()
        fill.setFrame_(((0, 0), (iw, ih)))
        fill.setContents_(img.layerContentsForContentsScale_(self.scale))
        mark.setMask_(fill)
        mark.setBackgroundColor_(color(*(0.4 + 0.6 * v for v in c)))
        mark.setFrame_(((x + m - iw / 2, y + m - ih / 2), (iw, ih)))
        for lay in (disc, ring, mark):
            self.words.addSublayer_(lay)
        self.signs.append(ring)
        if new and not self.still:                              # ticked off this moment: the ring closes, the mark springs in
            a = Q.CABasicAnimation.animationWithKeyPath_("strokeEnd")
            a.setFromValue_(0.0)
            a.setToValue_(1.0)
            a.setDuration_(0.38)
            a.setTimingFunction_(Q.CAMediaTimingFunction.functionWithControlPoints____(0.2, 0.8, 0.2, 1.0))
            ring.addAnimation_forKey_(a, "close")
            b = Q.CASpringAnimation.animationWithKeyPath_("transform.scale")
            b.setFromValue_(0.2)
            b.setToValue_(1.0)
            b.setStiffness_(420)
            b.setDamping_(19)
            b.setDuration_(b.settlingDuration())
            mark.addAnimation_forKey_(b, "pop")

    def dress(self) -> None:
        """Her own dark glass, with her colour in it nearest to her."""
        _, b, c = self.tones
        deep = lambda t, k, al: color(*(base * (1 - k) + x * k for base, x in zip((0.075, 0.065, 0.115), t)), 1.0 if self.solid else al)
        self.stuff.setColors_(many([deep(b, 0.42, 0.97), deep(b, 0.17, 0.95), deep(c, 0.06, 0.94)]))
        self.rim.setColors_(many([color(*b, 0.0), color(*b, 0.75), color(*(0.5 + 0.5 * v for v in c), 0.9 if self.solid else 0.20)]))

    # ---- one frame ---------------------------------------------------------------------------
    def rect(self) -> tuple[float, float, float, float]:
        """The card from her middle at this moment, as if below her: x, y, w, h."""
        p = 1.0 if self.still else max(0.0, self.show.value)
        W, H = self.w.value, self.h.value
        fall, grow = min(p * 1.45, max(1.0, p)), max(0.0, (p - 0.22) / 0.78)
        lean = 0.0 if self.still else clamp(self.show.speed / 5, -1, 1) * 0.10      # while it spreads it is flatter
        w = DROP + (W - DROP) * grow
        h = DROP + (H - DROP) * grow * (1 - lean)
        y = -DROP / 2 + (self.top + DROP / 2) * fall
        mid = (self.x0 + W / 2) * grow                          # it always spreads from under her
        return mid - w / 2, y, w, h

    def draw(self) -> None:
        x, y, w, h = self.rect()
        peak, pulled = max(0.0, y - self.r * 0.80), clamp(y / max(1.0, self.top))
        neck = max(2.0, 10.0 + (NECK - 10.0) * pulled + (0.0 if self.still else self.neck.value))
        path = outline(x, y, w, h, CORNER, 0.0, peak, neck, self.up)
        bx, bw, high = x - 3, w + 6, max(0.0, peak, y) + h + 8
        by = -(y + h) - 3 if self.up else y + h + 3 - high
        self.shade.setShadowPath_(path)
        for lay, mask in ((self.stuff, self.cut), (self.rim, self.rim_cut)):
            lay.setFrame_(((bx, by), (bw, high)))
            mask.setFrame_(((-bx, -by), (1, 1)))
            mask.setPath_(path)
        near, far = clamp((high - h - 8) / high), 1.0
        for lay in (self.stuff, self.rim):                      # her colour at the edge nearest to her
            lay.setLocations_(many([0.0, clamp(near + 0.02 if lay is self.rim else near + 0.45 * (1 - near)), far]))
            lay.setStartPoint_((0.5, 1.0 if self.up else 0.0))
            lay.setEndPoint_((0.5, 0.0 if self.up else 1.0))
        q = self.seen.value
        W, H = self.words.bounds().size.width, self.words.bounds().size.height
        cy = -(y + h / 2) if self.up else y + h / 2
        k = 1.0 if self.still else 0.94 + 0.06 * q
        self.words.setPosition_((x + w / 2 - bx, cy - by + (0 if self.still else (1 - q) * (6 if self.up else -6))))
        self.words.setTransform_(Q.CATransform3DMakeScale(k, k, 1))
        self.words.setOpacity_(clamp(q))

    def bottom(self) -> float:
        """How far from her middle the next card may start."""
        return self.top + self.h.target + 10 if self.is_open() else 0.0

    def step(self, dt: float) -> bool:
        was, p = self.show.value, self.show
        moved = p.step(dt) | self.w.step(dt) | self.h.step(dt) | self.neck.step(dt)
        if self.on and was < 0.6 <= p.value:
            self.neck.speed = -34.0                             # stretched thin for a moment, then it fills again
        if self.on and self.rect()[2] > self.w.value * 0.90:   # there is room for them
            self.seen.target = 1.0
        moved = self.seen.step(dt) or moved
        if not self.on and p.value < 0.10 <= was:
            self.push(5.5)                                      # and she swallows it
        if not self.on and not p.moving():
            if not self.layer.isHidden():
                self.layer.setHidden_(True)
                self.shown = None
        elif moved:
            self.layer.setHidden_(False)
            self.layer.setOpacity_(clamp(p.value if self.still else p.value * 12))
            self.draw()
        if self.on and not moved:                               # at rest: now it can be clicked
            x, y, w, h = self.rect()
            want = rect_up(round(self.at[0] + x), round(self.at[1] + (-y - h if self.up else y)), round(w), round(h))
            if not self.panel.isVisible() or self.panel.frame() != want:
                self.draw()
                self.panel.setFrame_display_(want, True)
                self.panel.orderFrontRegardless()
        elif not self.on and self.panel.isVisible():
            self.panel.orderOut_(None)
        return moved
