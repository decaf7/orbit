"""What he wants to keep in sight: a note or a picture that stays on the screen, on every Space, until he closes it.

He drags it anywhere by its body and closes it with its x. Pins are kept in pins.json, so they are there again tomorrow.
"""
from __future__ import annotations

import json
import os
import uuid

from AppKit import NSFont, NSFontAttributeName, NSImage, NSImageView, NSMakeRect, NSMakeSize, NSString

from face_cards import CardPanel, Flat, label, x_button
from face_controls import glass_panel
from face_stage import main_height, rect_up

FILE = os.path.join(os.environ.get("ORBIT_HOME") or os.path.expanduser("~/.orbit"), "pins.json")
WIDE, TALL, SIZE = 280.0, 420.0, 14.0
MOST = 12


def _height(text: str, w: float, size: float) -> float:
    box = NSString.stringWithString_(text).boundingRectWithSize_options_attributes_(
        NSMakeSize(w, 10000), 1 | 2, {NSFontAttributeName: NSFont.systemFontOfSize_(size)})
    return float(box.size.height) + 4


class Pin:
    def __init__(self, d: dict, sharing: int, solid: bool, closed):
        self.d = d
        w, top = WIDE, 34.0
        text, pic = str(d.get("text") or ""), None
        if d.get("image"):
            pic = NSImage.alloc().initWithContentsOfFile_(d["image"])
        ph = 0.0
        if pic is not None and pic.size().width > 0:
            k = min((w - 24) / pic.size().width, 300.0 / pic.size().height, 1.0)
            pw, ph = pic.size().width * k, pic.size().height * k
        th = min(_height(text, w - 32, SIZE), TALL) if text else 0.0
        h = top + (ph + 10 if ph else 0) + (th + 12 if th else 0)
        self.w, self.h = w, h
        self.panel, glass = glass_panel(CardPanel, w, h, 16, sharing, solid)
        self.panel.setMovableByWindowBackground_(True)
        self.panel.setTitle_(str(d.get("title") or "Pinned"))
        body = Flat.alloc().initWithFrame_(NSMakeRect(0, 0, w, h))
        body.addSubview_(label(str(d.get("title") or "Pinned"), NSMakeRect(16, 10, w - 56, 17), 12, 0.6, 0.3))
        body.addSubview_(x_button(NSMakeRect(w - 34, 6, 24, 24), "Close this pin", lambda: closed(d["id"])))
        if ph:
            v = NSImageView.alloc().initWithFrame_(NSMakeRect((w - pw) / 2, top, pw, ph))
            v.setImage_(pic)
            v.setImageScaling_(3)
            body.addSubview_(v)
        if th:
            f = label(text, NSMakeRect(16, top + (ph + 10 if ph else 0), w - 32, th), SIZE, 0.96, 0.0, 0)
            f.setSelectable_(True)                   # he can copy from it
            body.addSubview_(f)
        glass.addSubview_(body)

    def show(self) -> None:
        self.panel.setFrame_display_(rect_up(self.d["x"], self.d["y"], self.w, self.h), True)
        self.panel.orderFrontRegardless()

    def spot(self) -> tuple[float, float]:
        f = self.panel.frame()
        return float(f.origin.x), main_height() - float(f.origin.y) - float(f.size.height)


class Pins:
    def __init__(self, sharing: int, solid, area, file: str = FILE):
        """solid() and area() are asked when a pin is made: they may have changed since."""
        self.sharing, self.solid, self.area, self.file = sharing, solid, area, file
        self.all: dict[str, Pin] = {}
        try:
            with open(file) as f:
                saved = [d for d in json.load(f) if isinstance(d, dict) and d.get("id")]
        except (OSError, ValueError):
            saved = []
        for d in saved[:MOST]:
            self._make(d)

    def _make(self, d: dict) -> None:
        ax, ay, aw, ah = self.area()
        p = Pin(d, self.sharing, self.solid(), self.close)
        if d.get("x") is None or d.get("y") is None:      # the right edge, under the ones that are there
            y = ay + 16 + sum(q.h + 12 for q in self.all.values() if q.spot()[0] > ax + aw - WIDE - 40)
            d["x"], d["y"] = ax + aw - p.w - 16, y if y + p.h < ay + ah else ay + 16
        d["x"] = min(max(float(d["x"]), ax), ax + aw - p.w)
        d["y"] = min(max(float(d["y"]), ay), max(ay, ay + ah - p.h))
        self.all[d["id"]] = p
        p.show()

    def add(self, text: str = "", image: str = "", title: str = "", x=None, y=None) -> None:
        old = next((i for i, p in self.all.items() if title and p.d.get("title") == title), None)
        if old:                                            # the same title again: it is updated where it is
            x, y = self.all[old].spot()
            self._drop(old)
        while len(self.all) >= MOST:
            self._drop(next(iter(self.all)))
        self._make({"id": uuid.uuid4().hex[:8], "text": text[:2000], "image": image, "title": title, "x": x, "y": y})
        self.save()

    def _drop(self, i: str) -> None:
        p = self.all.pop(i, None)
        if p is not None:
            p.panel.orderOut_(None)

    def close(self, i: str) -> None:
        self._drop(i)
        self.save()

    def remove(self, title: str = "") -> None:
        """The ones whose title or text has these words; nothing said = all."""
        t = title.strip().lower()
        for i in [i for i, p in self.all.items() if not t or t in f"{p.d.get('title')} {p.d.get('text')}".lower()]:
            self._drop(i)
        self.save()

    def save(self) -> None:
        for p in self.all.values():
            p.d["x"], p.d["y"] = p.spot()
        tmp = self.file + ".new"
        with open(tmp, "w") as f:
            json.dump([p.d for p in self.all.values()], f, ensure_ascii=False)
        os.replace(tmp, self.file)
