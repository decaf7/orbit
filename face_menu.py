"""Orbit's menu, from a right-click on her: a slim sheet of glass with one line per thing.

Rows light up under the pointer, switches slide, and what is chosen changes at once. A click elsewhere, Esc or a second
right-click puts it away.
"""
from __future__ import annotations

from pathlib import Path
import os
import Quartz
from AppKit import NSImageView, NSPanel, NSTrackingArea, NSView
from Foundation import NSMakeRect

from face_cards import Flat, label
from face_body import let_go, many
from face_controls import glass_panel, gray, symbol
from face_motion import clamp
from face_words import CHECKING
from face_stage import rect_up
from orb import CANVAS, Orb

W, EDGE, ROW_H, HEAD_H = 272.0, 6.0, 32.0, 58.0
SHORT = {"opus": "Opus", "sonnet": "Sonnet", "careful": "Careful", "balanced": "Normal", "fast": "Fast"}
WARM, COOL = (0.98, 0.45, 0.62, 1.0), (0.58, 0.46, 1.0, 1.0)      # her own two colours


def paint(r, g, b, a=1.0):
    return Quartz.CGColorCreateSRGB(r, g, b, a)


class SheetPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return True                          # for Esc only

    def cancelOperation_(self, _):
        self.close_it()


def shape(x, y, w, h, radius, colour):
    lay = Quartz.CALayer.layer()
    lay.setFrame_(((x, y), (w, h)))
    lay.setCornerRadius_(radius)
    lay.setCornerCurve_("continuous")
    lay.setBackgroundColor_(colour)
    return lay


class SheetRow(NSView):
    """One line. `act(x)` gets the place of the click across the row."""

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, _):
        return True

    def mouseEntered_(self, _):
        self.glow_(0.09)

    def mouseExited_(self, _):
        self.glow_(0.0)

    def mouseDown_(self, _):
        self.glow_(0.16)

    def mouseUp_(self, event):
        p = self.convertPoint_fromView_(event.locationInWindow(), None)
        inside = Quartz.CGRectContainsPoint(self.bounds(), p)
        self.glow_(0.09 if inside else 0.0)
        if inside:
            self.act(p.x)

    def accessibilityPerformPress(self):
        self.act(None)
        return True

    def glow_(self, a: float) -> None:
        if self.lights:
            self.layer().setBackgroundColor_(paint(1, 1, 1, a))


class Switch:
    """A small slider in her colours."""
    WIDE, HIGH = 32.0, 19.0

    def __init__(self, row, on: bool):
        x, y = row.frame().size.width - 10 - self.WIDE, (ROW_H - self.HIGH) / 2
        self.track = shape(x, y, self.WIDE, self.HIGH, self.HIGH / 2, paint(1, 1, 1, 0.20))
        self.fill = Quartz.CAGradientLayer.layer()
        self.fill.setFrame_(((0, 0), (self.WIDE, self.HIGH)))
        self.fill.setCornerRadius_(self.HIGH / 2)
        self.fill.setColors_(many([paint(*COOL), paint(*WARM)]))
        self.fill.setStartPoint_((0, 0.5))
        self.fill.setEndPoint_((1, 0.5))
        self.knob = shape(2, 2, 15, 15, 7.5, paint(1, 1, 1))
        self.knob.setShadowOpacity_(0.3)
        self.knob.setShadowRadius_(1.5)
        self.knob.setShadowOffset_((0, 1))
        self.track.addSublayer_(self.fill)
        self.track.addSublayer_(self.knob)
        row.layer().addSublayer_(self.track)
        self.set(on, False)

    def set(self, on: bool, slide: bool = True) -> None:
        Quartz.CATransaction.begin()
        Quartz.CATransaction.setDisableActions_(not slide)
        Quartz.CATransaction.setAnimationDuration_(0.16)
        self.fill.setOpacity_(1.0 if on else 0.0)
        self.knob.setFrame_(((self.WIDE - 17 if on else 2, 2), (15, 15)))
        Quartz.CATransaction.commit()


AWAY = {"offline": "Offline: quick things only", "claude": "Claude is away: quick things only", "portal": "Wi-Fi wants its sign-in first", "dns": "Addresses fail: quick things only",
        "alone": "No Claude account: quick things"}         # she still listens, and these say how far she gets


class Choice:
    """Two or three words side by side; a light pill slides to the chosen one."""

    def __init__(self, row, keys, now, each: float):
        self.keys, self.each = keys, each
        self.x = row.frame().size.width - 8 - each * len(keys)
        self.track = shape(self.x, 5, each * len(keys), 22, 7, paint(1, 1, 1, 0.08))
        self.pill = shape(1.5, 1.5, each - 3, 19, 5.5, paint(1, 1, 1, 0.22))
        self.track.addSublayer_(self.pill)
        row.layer().addSublayer_(self.track)
        self.words = []
        for i, k in enumerate(keys):
            t = label(SHORT[k], NSMakeRect(self.x + i * each, 8.5, each, 15), 11.5, 0.6)
            t.setAlignment_(1)
            row.addSubview_(t)
            self.words.append(t)
        self.set(now, False)

    def at(self, x):
        """The word under a click; from VoiceOver (no place) the next one."""
        if x is None:
            return self.keys[(self.keys.index(self.now) + 1) % len(self.keys)] if self.now in self.keys else self.keys[0]
        return self.keys[int((x - self.x) // self.each)] if x >= self.x and x < self.x + self.each * len(self.keys) else None

    def set(self, now, slide: bool = True) -> None:
        self.now = now
        i = self.keys.index(now) if now in self.keys else 0
        Quartz.CATransaction.begin()
        Quartz.CATransaction.setDisableActions_(not slide)
        Quartz.CATransaction.setAnimationDuration_(0.18)
        self.pill.setOpacity_(1.0 if now in self.keys else 0.0)
        self.pill.setFrame_(((1.5 + i * self.each, 1.5), (self.each - 3, 19)))
        Quartz.CATransaction.commit()
        for k, t in zip(self.keys, self.words):
            t.setTextColor_(gray(1, 0.98 if k == now else 0.58))


class Sheet:
    def __init__(self, host, sharing: int):
        self.host, self.sharing, self.panel = host, sharing, None

    # ---- its lines ---------------------------------------------------------------------------------------------
    def _row(self, y: float, pic: str, title: str, act, role: str = "AXButton", lights: bool = True):
        r = SheetRow.alloc().initWithFrame_(NSMakeRect(EDGE, y, W - 2 * EDGE, ROW_H))
        r.setWantsLayer_(True)
        r.layer().setCornerRadius_(9)
        r.layer().setCornerCurve_("continuous")
        r.act, r.lights = act, lights
        im = NSImageView.alloc().initWithFrame_(NSMakeRect(9, 6, 20, 20))
        im.setImage_(symbol(pic, 13.5, 0.0))
        im.setContentTintColor_(gray(1, 0.72))
        r.addSubview_(im)
        r.addSubview_(label(title, NSMakeRect(38, 7.5, 150, 17), 13, 0.95))
        r.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(r.bounds(), 0x01 | 0x80 | 0x200, r, None))
        r.setAccessibilityElement_(True)
        r.setAccessibilityRole_(role)
        r.setAccessibilityLabel_(title)
        self.body.addSubview_(r)
        return r

    def _line(self, y: float) -> float:
        self.body.layer().addSublayer_(shape(EDGE + 9, y + 5, W - 2 * EDGE - 18, 0.5, 0, paint(1, 1, 1, 0.14)))
        return y + 11

    def _switch(self, y, pic, title, on, flip) -> float:
        r = self._row(y, pic, title, None, "AXCheckBox")
        s, state = Switch(r, on), [bool(on)]
        r.setAccessibilityValue_(int(state[0]))

        def act(_x):
            state[0] = not state[0]
            s.set(state[0])
            r.setAccessibilityValue_(int(state[0]))
            flip(state[0])
        r.act = act
        return y + ROW_H

    def _choose(self, y, pic, title, keys, now, each) -> float:
        r = self._row(y, pic, title, None, "AXRadioGroup", lights=False)
        c = Choice(r, keys, now, each)
        r.setAccessibilityValue_(SHORT.get(now, ""))

        def act(x):
            k = c.at(x)
            if k is not None and k != c.now:
                c.set(k)
                r.setAccessibilityValue_(SHORT[k])
                self.host.menu.chose(k)
        r.act = act
        return y + ROW_H

    def _status(self) -> str:
        c, f = self.host.cfg, self.host.face.flags or {}
        if self.host.quiet_mode():
            return "Quiet mode: say Orbit"
        if not c["mic"] and not c["work"]:
            return "No microphone"
        if c["work"]:
            return "Just working, not listening" if c["silent"] else "Talking, not listening"
        if not f.get("working") and not f.get("thinking") and not f.get("checking") and c.get("net") in AWAY:
            return AWAY[c["net"]]
        return CHECKING if f.get("checking") else "Working…" if f.get("working") else "Thinking…" if f.get("thinking") else "Muted, still listening" if c["silent"] else "Listening"

    def build(self) -> None:
        h, c, do = self.host, self.host.cfg, self.host.menu.chose
        old, f = getattr(self, "body", None), self.host.face.flags
        self.body = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, W, 10))
        self.body.setWantsLayer_(True)
        orb, side = Orb(), CANVAS * 2 * 15.0
        pic = Quartz.CALayer.layer()
        pic.setFrame_(((32 - side / 2, HEAD_H / 2 + 1 - side / 2), (side, side)))
        pic.setContents_(orb.image(15.0, 3.0, 1.1))
        pic.setTransform_(Quartz.CATransform3DMakeScale(1, -1, 1) if self.body.layer().isGeometryFlipped() else Quartz.CATransform3DIdentity)
        self.body.layer().addSublayer_(pic)
        self.body.addSubview_(label(Path(os.environ.get("ORBIT_APP") or "Orbit").stem, NSMakeRect(58, 13, 150, 18), 14.5, 0.98, 0.4))
        self.status = label(self._status(), NSMakeRect(58, 31, 190, 15), 11.5, 0.58)
        self.body.addSubview_(self.status)
        y = self._line(HEAD_H - 4) - 1

        def voice(on):
            if c["silent"] == on:
                h.toggle_silent()
            self.status.setStringValue_(self._status())

        def quiet(on):
            if h.quiet_mode() != on:
                do("quiet")
            c["listening"] = not on                 # shown at once; the app confirms a moment later
            for k in ("film", "paused"):
                if not on and f:
                    f[k] = False
            self.status.setStringValue_(self._status())

        def think(on):
            c["effort"] = "medium" if on else "low"
            do(c["effort"])
        if h.busy():
            self._row(y, "stop.fill", "Stop", lambda _x: self._then("stop"))
            y += ROW_H
        self._row(y, "keyboard", "Type", lambda _x: self._then("bar"))
        y = self._line(y + ROW_H)
        y = self._switch(y, "speaker.wave.2", "Voice", not c["silent"], voice)
        def work(on):
            do("work")
            c["work"] = on                          # shown at once
            self.status.setStringValue_(self._status())
        y = self._switch(y, "ear", "Listening", not c["work"], lambda on: work(not on))
        y = self._switch(y, "moon", "Quiet mode (movies)", h.quiet_mode(), quiet)
        y = self._switch(y, "captions.bubble", "Words on screen", not h.style["text_hidden"], lambda _on: do("text"))
        y = self._switch(y, "bell", "Small sounds", c["sounds"], lambda _on: do("sounds"))
        y = self._switch(y, "eye", "Unhide on screen share", c["seen"], lambda _on: do("seen"))
        y = self._switch(y, "brain", "Think deeper", c["effort"] != "low", think)
        y = self._line(y)
        if c["model"] is not None:
            y = self._choose(y, "cpu", "Model", ["opus", "sonnet"], c["model"], 62.0)
        if c["speed"] is not None:
            y = self._choose(y, "gauge.with.needle", "Pace", ["careful", "balanced", "fast"], c["speed"], 54.0)
        y = self._line(y)
        if h.pins.all:
            self._row(y, "pin.slash", "Clear pins", lambda _x: self._then("pins"))
            y += ROW_H
        for pic_, title, key in (("checklist", "Check my setup", "setup"), ("arrow.up.to.line", "Back to the top", "home"), ("power", "Quit Orbit", "quit")):
            self._row(y, pic_, title, lambda _x, key=key: self._then(key))
            y += ROW_H
        self.h = y + EDGE
        self.body.setFrame_(NSMakeRect(0, 0, W, self.h))
        if self.panel is None:
            self.panel, self.glass = glass_panel(SheetPanel, W, self.h, 16, self.sharing, h.solid())
            self.panel.setTitle_("Orbit")
            self.panel.close_it = self.hide
        elif old is not None:
            let_go(old)
        self.place()
        self.glass.addSubview_(self.body)

    def _then(self, key: str) -> None:
        self.hide()
        self.host.pins.remove() if key == "pins" else self.host.menu.chose(key)

    # ---- coming and going ----------------------------------------------------------------------------------------
    def place(self) -> None:
        """Beside her, whole on the screen, never over her."""
        f = self.host.face
        (ax, ay, aw, ah), (x, y), r = f.area, f.home, f.body.r
        left = x + r + 12 if x + r + 12 + W < ax + aw - 8 else x - r - 12 - W
        top = clamp(y - HEAD_H / 2, ay + 8, max(ay + 8, ay + ah - self.h - 8))
        self.panel.setFrame_display_(rect_up(round(clamp(left, ax + 8, ax + aw - W - 8)), round(top), W, self.h), True)

    def visible(self) -> bool:
        return self.panel is not None and bool(self.panel.isVisible())

    def show(self) -> None:
        self.build()
        self.panel.makeKeyAndOrderFront_(None)

    def again(self) -> None:
        """Something changed while it is open."""
        if self.visible():
            self.build()

    def hide(self) -> None:
        if self.visible():
            self.panel.orderOut_(None)

    def toggle(self) -> None:
        self.hide() if self.visible() else self.show()
