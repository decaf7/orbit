"""The card with which she connects something (connections.py says what): one thing with one clear button, or the list of everything with its real state.
A green check is only drawn for the state "ok". It never takes the keyboard, and it is not on a shared screen."""
from __future__ import annotations

import Quartz
from AppKit import NSAttributedString, NSColor, NSFont, NSFontAttributeName, NSForegroundColorAttributeName, NSImageView
from Foundation import NSMakeRect

from face_body import color, let_go, many
from face_cards import Card, Flat, XButton, _tall, label, x_button
from face_controls import gray, symbol
from face_motion import is_rtl

W, LIST_W = 348.0, 372.0
EDGE, TILE, ROW = 20.0, 46.0, 44.0
GREEN = (0.24, 0.78, 0.47)


class Pill(XButton):
    """A button with a filled shape. Darker while it is held, as one expects."""


def pill(frame, text: str, act, fill=(1, 1, 1, 0.96), ink: float = 0.08, size: float = 13.0, on: bool = True):
    b = Pill.alloc().initWithFrame_(frame)
    b.setBordered_(False)
    b.setWantsLayer_(True)
    b.layer().setCornerRadius_(frame.size.height / 2)
    b.layer().setBackgroundColor_(color(*fill))
    b.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
        text, {NSFontAttributeName: NSFont.systemFontOfSize_weight_(size, 0.3), NSForegroundColorAttributeName: gray(ink, 1.0 if on else 0.6)}))
    b.setAccessibilityLabel_(text)
    b.pressed = act
    b.setEnabled_(on)
    return b


def tile(frame, pic: str, tint, size: float):
    """The coloured square with the picture of the thing."""
    v = Flat.alloc().initWithFrame_(frame)
    v.setWantsLayer_(True)
    g, side = Quartz.CAGradientLayer.layer(), frame.size.width
    g.setFrame_(((0, 0), (side, side)))
    g.setCornerRadius_(side * 0.27)
    g.setCornerCurve_("continuous")
    g.setColors_(many([color(*(min(1.0, c + 0.16) for c in tint)), color(*(c * 0.82 for c in tint))]))
    g.setStartPoint_((0, 0))
    g.setEndPoint_((1, 1))
    v.layer().addSublayer_(g)
    i = NSImageView.alloc().initWithFrame_(NSMakeRect(0, 0, side, side))
    i.setImage_(symbol(pic, size, 0.4, ""))
    i.setContentTintColor_(gray(1, 0.98))
    v.addSubview_(i)
    return v


class NeedCard(Card):
    def __init__(self, emit, sharing: int, solid: bool):
        super().__init__(W, 180, sharing, solid, 22)
        self.emit, self.said, self.shown = emit, None, []
        self.body = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, W, 180))
        self.glass.addSubview_(self.body)
        self.panel.setTitle_("Orbit setup")

    def set(self, m: dict | None) -> None:
        if not m or not m.get("items"):
            self.said = None
            self.open(False)
            return
        if m != self.said:
            self.said = m
            self.draw(m)
        self.open(True)

    def clicked_away(self) -> None:
        """A click anywhere else closes the list. Not while something in it is being connected: that click may be his "Allow", or the window where he signs in."""
        m = self.said
        if m and m.get("mode") != "one" and self.is_open() and not any(d.get("state") == "wait" for d in m["items"]):
            self._away()

    def _away(self) -> None:
        self.open(False)
        self.said = None
        self.emit(ev="need_close")

    def _start(self, w: float, h: float):
        old = self.body
        self.body = b = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, w, h))
        b.setWantsLayer_(True)
        top = self.y
        self.w, self.h = w, h
        if self.panel.isVisible():
            self.place(self.x, top)
        else:
            self.panel.setContentSize_((w, h))
        let_go(old)
        self.glass.addSubview_(b)
        return b

    def draw(self, m: dict) -> None:
        self.one(m["items"][0]) if m.get("mode") == "one" else self.all(m)

    def one(self, d: dict) -> None:
        rtl, ok, waits = is_rtl(d["title"]), d["state"] == "ok", d["state"] == "wait"
        inner = W - 2 * EDGE
        tall = 0.0 if ok else _tall(d["why"], inner, 13)
        h = EDGE + TILE + (EDGE if ok else 14 + tall + 18 + 36 + EDGE)
        b = self._start(W, h)
        x = lambda left, w: W - left - w if rtl else left           # noqa: E731 - everything mirrored for Arabic
        b.addSubview_(tile(NSMakeRect(x(EDGE, TILE), EDGE, TILE, TILE), "checkmark" if ok else d["pic"], GREEN if ok else d["tint"], 21))
        wide = W - (EDGE + TILE + 14) - 46
        b.addSubview_(label(d["title"], NSMakeRect(x(EDGE + TILE + 14, wide), EDGE + 3, wide, 21), 16, 0.98, 0.4))
        b.addSubview_(label(d["note"], NSMakeRect(x(EDGE + TILE + 14, wide), EDGE + 25, wide, 16), 12, 0.6))
        b.addSubview_(x_button(NSMakeRect(x(W - 38, 26), 12, 26, 26), "Close", self._away))
        self.shown = [d["key"]]
        if ok:
            return
        y = EDGE + TILE + 14
        b.addSubview_(label(d["why"], NSMakeRect(x(EDGE, inner), y, inner, tall), 13, 0.78, lines=0))
        y += tall + 18
        later = 92.0
        if waits:
            self._dots(b, x(EDGE, 40), y + 15)
        else:
            b.addSubview_(pill(NSMakeRect(x(EDGE, inner - later - 8), y, inner - later - 8, 36), d["button"], lambda: self.emit(ev="need_fix", key=d["key"])))
        b.addSubview_(pill(NSMakeRect(x(W - EDGE - later, later), y, later, 36), d["later"], self._away, (1, 1, 1, 0.12), 1.0))

    def _dots(self, b, x: float, y: float) -> None:
        for i in range(3):
            d = Quartz.CALayer.layer()
            d.setFrame_(((x + i * 13, y), (6, 6)))
            d.setCornerRadius_(3)
            d.setBackgroundColor_(color(1, 1, 1, 0.9))
            if not self.still:
                a = Quartz.CAKeyframeAnimation.animationWithKeyPath_("opacity")
                a.setValues_(many([1.0 if k == i else 0.3 for k in range(3)]))
                a.setCalculationMode_("discrete")
                a.setDuration_(1.2)
                a.setRepeatCount_(1e9)
                a.setRemovedOnCompletion_(False)
                d.addAnimation_forKey_(a, "wait")
            b.layer().addSublayer_(d)

    def all(self, m: dict) -> None:
        rtl = m.get("lang") == "ar"
        items = sorted(m["items"], key=lambda d: not d["must"])
        must = sum(d["must"] for d in items)
        h = 62 + len(items) * ROW + 30 + 14
        b = self._start(LIST_W, h)
        x = lambda left, w: LIST_W - left - w if rtl else left      # noqa: E731
        b.addSubview_(label(m["head"], NSMakeRect(x(EDGE, LIST_W - 80), 20, LIST_W - 80, 22), 16, 0.98, 0.4))
        b.addSubview_(x_button(NSMakeRect(x(LIST_W - 40, 26), 16, 26, 26), "Close", self._away))
        y, self.shown = 58.0, []
        for i, d in enumerate(items):
            if i == must:
                line = Quartz.CALayer.layer()
                line.setFrame_(((EDGE, y + 5), (LIST_W - 2 * EDGE, 0.75)))
                line.setBackgroundColor_(color(1, 1, 1, 0.14))
                b.layer().addSublayer_(line)
                b.addSubview_(label("إذا تبيها" if rtl else "Only if you want them", NSMakeRect(x(EDGE, 240), y + 11, 240, 15), 11, 0.5))
                y += 30
            self._item(b, d, y, x)
            self.shown.append(d["key"])
            y += ROW

    def _item(self, b, d: dict, y: float, x) -> None:
        ok, st = d["state"] == "ok", d["state"]
        b.addSubview_(tile(NSMakeRect(x(EDGE, 30), y + 7, 30, 30), d["pic"], d["tint"], 13.5))
        wide = LIST_W - EDGE - 42 - 122
        b.addSubview_(label(d["name"], NSMakeRect(x(EDGE + 42, wide), y + 6, wide, 17), 13, 0.96, 0.23))
        b.addSubview_(label(d["note"], NSMakeRect(x(EDGE + 42, wide), y + 23, wide, 15), 11, 0.55))
        if ok:
            i = NSImageView.alloc().initWithFrame_(NSMakeRect(x(LIST_W - EDGE - 24, 24), y + 10, 24, 24))
            i.setImage_(symbol("checkmark.circle.fill", 17, 0.3, "Ready"))
            i.setContentTintColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(*GREEN, 1.0))
            b.addSubview_(i)
        elif st == "wait":
            self._dots(b, x(LIST_W - EDGE - 40, 32), y + 19)
        elif st in ("off", "unknown") and not (st == "unknown" and not d["must"]):
            f = NSFont.systemFontOfSize_weight_(11.5, 0.3)
            w = min(116.0, float(NSAttributedString.alloc().initWithString_attributes_(d["button"], {NSFontAttributeName: f}).size().width) + 24)
            b.addSubview_(pill(NSMakeRect(x(LIST_W - EDGE - w, w), y + 9, w, 26), d["button"], lambda key=d["key"]: self.emit(ev="need_fix", key=key), size=11.5))
