"""The talk between Orbit and Claude Code while they work together, so Dev can follow it: a small chat beside her orb.

It is drawn once for each new line and then stands still, so it costs the graphics chip nothing. Only while one of them is at it three small
dots change, three times a second.
It is also the working mode: as long as the two are at work it stays, says so, and has her voice and her ears on two buttons.
He drags it by its body, its x closes it until they speak again, and it goes by itself when the work is over and they have been quiet for a while."""
from __future__ import annotations

import time

import Quartz
from AppKit import NSEvent, NSMakeRect, NSPointInRect

from face_body import color, let_go, many
from face_cards import Card, Flat, _tall, gray, label, symbol, x_button
from face_motion import is_rtl
from face_stage import main_height, usable
from face_words import EDGE, GAP, PAD_X

W, PAD, SIZE, MOST_LINES = 324.0, 12.0, 13.0, 7
TALL, STAY = 460.0, 40.0                      # the highest it gets; seconds it stays after the last word
WHO = {"Orbit": (0.80, 0.68, 1.0), "Claude Code": (1.0, 0.70, 0.52), "Dev": (0.60, 0.80, 1.0)}


def shown(who: str) -> str:
    """"Dev" stands for whoever this Mac belongs to; on the screen it is that person's own name."""
    from options import owner
    return who if who != "Dev" else owner() or "You"


CLIP = 260                                    # letters of one line on the card: the rest is in crew.jsonl
OLDER = 90                                    # and of the lines before the last two: two long ones used to push the whole talk off the card


def clip(text: str, most: int = CLIP) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " …"


def dots(x: float, y: float, tone, still: bool) -> Flat:
    """Somebody is at it: three dots that light up one after the other. In steps, not gliding: three pictures a second, not sixty."""
    v = Flat.alloc().initWithFrame_(NSMakeRect(x, y, 24, 8))
    v.setWantsLayer_(True)
    for i in range(3):
        d = Quartz.CALayer.layer()
        d.setFrame_(((i * 8, 1), (5, 5)))
        d.setCornerRadius_(2.5)
        d.setBackgroundColor_(color(*tone, 1.0))
        d.setOpacity_(0.8)
        if not still:
            a = Quartz.CAKeyframeAnimation.animationWithKeyPath_("opacity")
            a.setValues_(many([1.0 if k == i else 0.3 for k in range(3)]))
            a.setKeyTimes_(many([0.0, 1 / 3, 2 / 3, 1.0]))
            a.setCalculationMode_("discrete")
            a.setDuration_(1.0)
            a.setRepeatCount_(1e9)
            a.setRemovedOnCompletion_(False)
            d.addAnimation_forKey_(a, "at it")
        v.layer().addSublayer_(d)
    return v


class TalkCard(Card):
    def __init__(self, sharing: int, solid: bool):
        super().__init__(W, 80, sharing, solid, 18)
        self.panel.setMovableByWindowBackground_(True)
        self.panel.setTitle_("Orbit and Claude Code")
        self.lines: list[dict] = []           # {who, text}; an empty text = still thinking of it
        self.until, self.set = 0.0, False     # set: he dragged it somewhere, and there it stays
        self.put, self.lift = None, 0.0       # where place() left it on the screen: anywhere else means that he moved it
        self.team, self.host = False, None    # they are at work together; the overlay, for the two switches
        self.keep: list = []
        self.body = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, W, 80))
        self.glass.addSubview_(self.body)

    def say(self, who: str, text: str, area, now: float, doing: str = "") -> None:
        """One more line. The same speaker's "…" becomes what is said; nothing said takes the "…" away."""
        who, text = who if who in WHO else "Claude Code", clip(text)
        waiting = next((x for x in self.lines if x["who"] == who and not x["text"]), None)
        if waiting is not None and not text and waiting.get("doing") == doing:
            self.until = now + STAY
            return                             # nothing new to draw
        if waiting is not None:
            self.lines.remove(waiting)
        lines = [*self.lines, {"who": who, "text": text, "doing": doing}]
        self.lines = [*(x for x in lines if x["text"]), *(x for x in lines if not x["text"])][-MOST_LINES:]      # who is still at it stands last
        self.until = now + STAY + len(text) / 14
        self.draw(area)
        self.open(True)

    def work(self, on: bool, area, now: float) -> None:
        """The work begins or is over. Nothing said yet: the card is there all the same."""
        if on == self.team:
            return
        self.team, self.until = on, now + STAY
        if on or self.lines:
            self.draw(area)
        self.open(on or bool(self.lines) and self.is_open())

    def _beside_her(self, area) -> None:
        """Never on top of her: where they would meet, the card goes to the side of her that has more room."""
        if self.host is None:
            return
        (hx, hy), r = self.host.face.home, self.host.face.body.r * 1.7 + 12
        if self.x < hx + r and self.x + W > hx - r and self.y < hy + r and self.y + self.h > hy - r:
            left, right = hx - r - W, hx + r
            self.x = left if left >= area[0] + 8 and (hx - area[0] >= area[0] + area[2] - hx or right + W > area[0] + area[2] - 8) else right

    def refresh(self) -> None:
        """A switch was flipped, here or in the menu."""
        if self.is_open() and self.host:
            self.draw(self.host.face.main_area)

    def flip(self, key: str) -> None:
        h = self.host
        if h is None:
            return
        if key == "silent":
            return h.toggle_silent()
        if key == "terminal":
            return h.emit(ev="toggle", key="terminal", value=True)
        h.menu.chose("work")
        h.cfg["work"] = not h.cfg["work"]     # shown at once; the app confirms a moment later
        h.flipped["work"] = h.cfg["work"], time.time() + 1.0
        h.apply_config()

    def quiet(self, who: str, area) -> None:
        self.lines = [x for x in self.lines if x["text"] or x["who"] != who]
        self.draw(area) if self.lines or self.team else self.open(False)

    def close(self) -> None:
        self.lines = []
        self.open(False)

    def next_change(self, now: float) -> float | None:
        return max(self.until, now + 0.2) if self.is_open() and not self.team else None

    def update(self, now: float) -> None:
        if self.is_open() and not self.set and self.host and self.put:
            self.where()
            if not self.set and self._next_to_her(self.host.face.main_area):      # she was moved: it goes with her
                self.place(self.x, self.y)
        if self.is_open() and not self.team and now >= self.until:
            if NSPointInRect(NSEvent.mouseLocation(), self.panel.frame()):
                self.until = now + 3.0         # he is still reading
            else:
                self.close()

    def where(self) -> None:
        """He may have dragged it: it stays where he put it. Before, the few points it is lifted while it fades were read back as its
        place, on every frame, so it climbed until the top of the screen cut it off. Only a place that isn't ours counts."""
        if self.put is None or not self.panel.isVisible():
            return
        x, y = self._stands()
        if abs(x - self.put[0]) > 1.5 or abs(y - self.put[1]) > 1.5:
            self.x, self.y, self.set, self.put = x, y - self.lift, True, (x, y)

    def _stands(self) -> tuple[float, float]:
        f = self.panel.frame()
        return float(f.origin.x), main_height() - float(f.origin.y) - float(f.size.height)

    def place(self, x: float, y: float) -> None:
        super().place(x, y)
        self.put = self._stands()
        self.lift = self.put[1] - y

    def _next_to_her(self, area) -> bool:
        """At the side where her words don't open, its middle at hers, all of it on the screen. True if that is another place than now."""
        ax, ay, aw, ah = area
        if self.host is None:
            x, y = ax + aw - W - 16, ay + 60
        else:
            (hx, hy), r = self.host.face.home, self.host.face.body.r * 1.7 + 12
            w = self.host.face.words
            right, left = ax + aw - EDGE - hx - GAP * w.k, hx - GAP * w.k - ax - EDGE
            theirs = right < w.max_w + 2 * PAD_X and left > right       # her words open on her left (the same rule as in face_words)
            if hx + r + W <= ax + aw - 8 if theirs else hx - r - W >= ax + 8:
                x, y = hx + r if theirs else hx - r - W, hy - self.h / 2
            else:                                                # only one side has room: the words there, the card under them
                x = hx - r - W if theirs else hx + r
                y = hy + r if hy + r + TALL <= ay + ah - 8 else hy - r - self.h
        x, y = max(ax + 8, min(x, ax + aw - W - 8)), max(ay + 8, min(y, ay + ah - self.h - 8))
        moved = abs(x - self.x) > 0.5 or abs(y - self.y) > 0.5
        self.x, self.y = x, y
        return moved

    def step(self, dt: float) -> bool:
        if self.show.moving():
            self.where()
        return super().step(dt)

    def _buttons(self) -> None:
        """Made once and never taken away again: only their pictures change."""
        c = self.host.cfg if self.host else {}
        if not self.keep:
            for x, key in ((W - 125, "terminal"), (W - 94, "silent"), (W - 63, "work")):
                self.keep.append(x_button(NSMakeRect(x, 5, 26, 26), key, lambda key=key: self.flip(key), "xmark", 12.5))
            self.keep.append(x_button(NSMakeRect(W - 32, 6, 24, 24), "Close this talk", self.close))
            for b in self.keep:
                self.body.addSubview_(b)
        away, mute, deaf = c.get("terminal") == "hidden", c.get("silent"), c.get("work")
        for b, off, pic, says in ((self.keep[0], away, "macwindow", "Bring the Terminal back" if away else "Minimize the Terminal"),
                                  (self.keep[1], mute, "speaker.slash.fill" if mute else "speaker.wave.2.fill", "Her voice is off: turn it on" if mute else "Mute her: she goes on working"),
                                  (self.keep[2], deaf, "mic.slash.fill" if deaf else "mic.fill", "She doesn't listen: turn listening on" if deaf else "Don't listen: she goes on working")):
            b.setImage_(symbol(pic, 12.5, 0.4, says))
            b.setToolTip_(says)
            b.setAccessibilityLabel_(says)
            b.setContentTintColor_(_ink((1.0, 0.72, 0.25)) if off else gray(1, 0.7))
        self.keep[0].setHidden_(not c.get("terminal"))

    # ---- how it looks ------------------------------------------------------------------------
    def draw(self, area) -> None:
        self.where()
        for v in list(self.body.subviews()):
            if v not in self.keep:             # a button that goes while his finger is on it loses the click
                let_go(v)
        most, rows, h, last = W - 2 * PAD - 34, [], 38.0, ""
        said = [x for x in self.lines if x["text"]]
        for x in reversed(self.lines):          # from the newest up, as many as fit
            text = (x["text"] if any(x is y for y in said[-2:]) else clip(x["text"], OLDER)) if x["text"] else x.get("doing") or ""
            tall = _tall(text, most - 22, SIZE)
            need = tall + 14 + 6 + 17
            if rows and h + need > TALL:
                break
            rows.insert(0, (x, text, tall))
            h += need
        y = 36.0
        head = label("●  Working together" if self.team else "Orbit and Claude Code", NSMakeRect(PAD + 3, 10, W - 145, 16), 11, 0.95 if self.team else 0.6, 0.3)
        if self.team:
            head.setTextColor_(_ink(WHO["Orbit"]))
        self.body.addSubview_(head)
        self._buttons()
        for x, text, tall in rows:
            mine, tone = x["who"] == "Orbit", WHO[x["who"]]
            if x["who"] != last:
                y += 2
                name = label(shown(x["who"]), NSMakeRect(PAD + 10, y, W - 2 * PAD - 20, 14), 10.5, 1.0, 0.4)
                name.setTextColor_(_ink(tone))
                if mine:
                    name.setAlignment_(2 if not is_rtl(shown(x["who"])) else 0)
                self.body.addSubview_(name)
                y += 16
            last = x["who"]
            one = _wide(text)
            w = min(most, one + 24) if x["text"] else min(most, one + 30 + 24) if text else 46
            b = Flat.alloc().initWithFrame_(NSMakeRect(W - PAD - w if mine else PAD, y, w, tall + 12))
            b.setWantsLayer_(True)
            b.layer().setCornerRadius_(13)
            b.layer().setCornerCurve_("continuous")
            b.layer().setBackgroundColor_(color(*tone, 0.24 if mine else 0.13))
            b.addSubview_(label(text, NSMakeRect(11, 6, w - 20, tall), SIZE, 0.96 if x["text"] else 0.62, 0.0, 0))
            b.setAccessibilityElement_(True)
            b.setAccessibilityRole_("AXStaticText")
            b.setAccessibilityLabel_(f"{x['who']}: {text or '…'}")
            if not x["text"]:
                b.addSubview_(dots(w - 35, (tall + 12) / 2 - 4, tone, self.still))
            self.body.addSubview_(b)
            y += tall + 12 + 6
        self.h = round(y + 6)
        if self.set:
            on = self.panel.screen() if self.panel.isVisible() else None         # he may have put it on another display
            _, ay, _, ah = usable(on) if on else area
            self.y = max(ay + 8, min(self.y, ay + ah - self.h - 8))
            self._beside_her(area)
        else:
            self._next_to_her(area)
        self.panel.setContentSize_((W, self.h))
        self.body.setFrame_(NSMakeRect(0, 0, W, self.h))
        self.place(self.x, self.y)


def _ink(tone):
    from AppKit import NSColor
    return NSColor.colorWithSRGBRed_green_blue_alpha_(*tone, 0.95)


def _wide(text: str) -> float:
    from AppKit import NSFont, NSFontAttributeName, NSString
    return float(NSString.stringWithString_(text).sizeWithAttributes_({NSFontAttributeName: NSFont.systemFontOfSize_(SIZE)}).width) + 2
