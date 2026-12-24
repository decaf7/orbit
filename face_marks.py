"""Things she draws on the screen: teaching marks (circle, arrow, box, note), click ripples, her pointer.

Marks draw themselves on in about a quarter of a second, look placed by hand but stay sharp, keep off the
thing they point at, and fade. Each is a coloured line over a thin dark one, so it reads on any page.
"""

from __future__ import annotations

import math

import Quartz as Q

from face_body import color
from face_brush import Brushwork
from face_motion import clamp, ease_out, is_rtl, smooth
from face_text import Look, clean

DRAW = 0.26            # seconds a mark takes to draw itself
FADE = 0.35
CLEAR = 6.0            # a mark keeps this far from its target
COLORS = {
    "yellow": (1.00, 0.78, 0.14), "red": (1.00, 0.31, 0.30), "green": (0.24, 0.86, 0.48),
    "blue": (0.30, 0.61, 1.00), "purple": (0.70, 0.48, 1.00), "pink": (1.00, 0.44, 0.72),
    "white": (1.00, 1.00, 1.00),
}


def ring_path(x: float, y: float, r: float):
    """A circle as a hand draws it: it starts at the upper left and its end passes the start, a little
    further out."""
    p, n, start = Q.CGPathCreateMutable(), 72, math.radians(-128)
    for i in range(n + 1):
        t = i / n
        a = start + t * math.radians(388)
        rr = r * (1 - 0.012 * math.sin(a * 2 + 0.6)) + CLEAR * 0.5 + max(5.0, r * 0.12) * t ** 5
        px, py = x + rr * math.cos(a) * 1.015, y + rr * math.sin(a)
        (Q.CGPathMoveToPoint if i == 0 else Q.CGPathAddLineToPoint)(p, None, px, py)
    return p


def arrow_path(x: float, y: float, x2: float, y2: float):
    """A slightly bent arrow that stops short of what it points at. Returns (shaft, head)."""
    d = math.hypot(x2 - x, y2 - y) or 1.0
    ux, uy = (x2 - x) / d, (y2 - y) / d
    stop = min(CLEAR + 2, d * 0.3)
    ex, ey = x2 - ux * stop, y2 - uy * stop
    bend = min(26.0, d * 0.10) * (1 if ux >= 0 else -1)
    mx, my = (x + ex) / 2 + uy * bend, (y + ey) / 2 - ux * bend
    shaft, head = Q.CGPathCreateMutable(), Q.CGPathCreateMutable()
    Q.CGPathMoveToPoint(shaft, None, x, y)
    Q.CGPathAddQuadCurveToPoint(shaft, None, mx, my, ex, ey)
    a, n = math.atan2(ey - my, ex - mx), min(17.0, 6 + d * 0.12)
    for i, side in enumerate((2.62, -2.62)):
        hx, hy = ex + n * math.cos(a + side), ey + n * math.sin(a + side)
        if i == 0:
            Q.CGPathMoveToPoint(head, None, hx, hy)
            Q.CGPathAddLineToPoint(head, None, ex, ey)
        else:
            Q.CGPathAddLineToPoint(head, None, hx, hy)
    return shaft, head


def box_path(x: float, y: float, w: float, h: float):
    """A rounded frame just outside the target, drawn from its top left corner."""
    o = CLEAR * 0.7
    x, y, w, h = x - o, y - o, w + 2 * o, h + 2 * o
    r = min(9.0, w / 2, h / 2)
    p = Q.CGPathCreateMutable()
    Q.CGPathMoveToPoint(p, None, x + r, y)
    for (ax, ay), (bx, by) in (((x + w, y), (x + w, y + h)), ((x + w, y + h), (x, y + h)),
                               ((x, y + h), (x, y)), ((x, y), (x + w, y))):
        Q.CGPathAddArcToPoint(p, None, ax, ay, bx, by, r)
    Q.CGPathCloseSubpath(p)
    return p


def label_spot(size: tuple[float, float], target: tuple[float, float, float, float], area: tuple,
               taken: list[tuple], prefer: str = "below") -> tuple[float, float]:
    """Top left corner for a label next to a target: on screen, off the target, off other labels."""
    w, h = size
    x, y, tw, th = target
    gap, cx, cy = 10.0, x + tw / 2, y + th / 2
    spots = {"below": (cx - w / 2, y + th + gap), "above": (cx - w / 2, y - gap - h),
             "right": (x + tw + gap, cy - h / 2), "left": (x - gap - w, cy - h / 2)}
    ax, ay, aw, ah = area
    best, score = None, None
    for i, name in enumerate([prefer] + [k for k in spots if k != prefer]):
        sx = min(max(spots[name][0], ax + 8), ax + aw - w - 8)
        sy = min(max(spots[name][1], ay + 8), ay + ah - h - 8)
        hit = 0.0
        for j, (bx, by, bw, bh) in enumerate([target] + taken):
            ox = min(sx + w, bx + bw) - max(sx, bx)
            oy = min(sy + h, by + bh) - max(sy, by)
            if ox > 0 and oy > 0:
                hit += ox * oy * (4 if j == 0 else 1)
        if score is None or hit + i * 0.5 < score:
            best, score = (sx, sy), hit + i * 0.5
    return round(best[0] * 2) / 2, round(best[1] * 2) / 2


def stroke(path, rgb: tuple, width: float) -> list:
    """The two layers of a drawn line: a dark one under a coloured one."""
    out = []
    for c, w in ((color(0.04, 0.03, 0.07, 0.42), width + 1.8), (color(*rgb), width)):
        lay = Q.CAShapeLayer.layer()
        lay.setPath_(path)
        lay.setFillColor_(None)
        lay.setStrokeColor_(c)
        lay.setLineWidth_(w)
        lay.setLineCap_("round")
        lay.setLineJoin_("round")
        lay.setStrokeEnd_(0.0)
        out.append(lay)
    return out


class Mark:
    """One teaching mark: its lines, its label, and the time it lives."""

    def __init__(self, sh: dict, t0: float, ttl: float, area: tuple, taken: list[tuple], scale: float, still: bool):
        self.t0, self.ttl, self.still, self.drawn = t0, ttl, still, False
        rgb = COLORS.get(sh.get("color", "yellow"), COLORS["yellow"])
        self.layer = Q.CALayer.layer()
        self.lines: list[tuple[list, float, float]] = []     # (layers, begins, ends) as parts of DRAW
        x, y = float(sh["x"]), float(sh["y"])
        kind, prefer = sh["type"], "below"
        if kind == "circle":
            r = float(sh.get("r", 30))
            self.lines.append((stroke(ring_path(x, y, r), rgb, 3.2), 0.0, 1.0))
            self.target = (x - r - CLEAR, y - r - CLEAR, 2 * (r + CLEAR), 2 * (r + CLEAR))
        elif kind == "arrow":
            x2, y2 = float(sh["x2"]), float(sh["y2"])
            shaft, head = arrow_path(x, y, x2, y2)
            self.lines += [(stroke(shaft, rgb, 3.4), 0.0, 0.8), (stroke(head, rgb, 3.4), 0.68, 1.0)]
            self.target = (x - 4, y - 4, 8, 8)               # the label sits at its tail, away from the tip
            dx, dy = x2 - x, y2 - y
            prefer = ("left" if dx > 0 else "right") if abs(dx) > abs(dy) else ("above" if dy > 0 else "below")
            taken = taken + [(min(x, x2), min(y, y2), abs(dx), abs(dy)), (x2 - 14, y2 - 14, 28, 28)]
        elif kind == "box":
            x2, y2 = float(sh["x2"]), float(sh["y2"])
            bx, by, bw, bh = min(x, x2), min(y, y2), abs(x2 - x), abs(y2 - y)
            self.lines.append((stroke(box_path(bx, by, bw, bh), rgb, 3.0), 0.0, 1.0))
            self.target = (bx - CLEAR, by - CLEAR, bw + 2 * CLEAR, bh + 2 * CLEAR)
        else:
            self.target = (x, y, 0, 0)
        for layers, *_ in self.lines:
            for lay in layers:
                self.layer.addSublayer_(lay)
        self.label, self.spot = None, None
        text = clean(str(sh.get("text", ""))) or ("•" if kind == "text" else "")
        if text:
            self._label(text, kind, rgb, area, taken, prefer, scale)

    def _label(self, text: str, kind: str, rgb: tuple, area: tuple, taken: list, prefer: str, scale: float) -> None:
        from face_text import Flow
        look = Look(15.0 if kind == "text" else 14.0, weight=0.3, scale=scale)
        self.flow = Flow(look, max_w=260.0, visible=4, still=True, rtl=is_rtl(text))
        self.flow.add(text, 0.0, True, pace=1e6)
        w, h = round(self.flow.widest) + 24.0, self.flow.lines * look.line + 13
        if kind == "text":
            x, y = self.target[:2]
            ax, ay, aw, ah = area
            self.spot = (min(max(x, ax + 8), ax + aw - w - 8), min(max(y, ay + 8), ay + ah - h - 8), w, h)
        else:
            self.spot = (*label_spot((w, h), self.target, area, taken, prefer), w, h)
        self.label = Q.CALayer.layer()
        self.label.setFrame_(((self.spot[0], self.spot[1]), (w, h)))
        self.label.setBackgroundColor_(color(0.06, 0.05, 0.09, 0.93))
        self.label.setCornerRadius_(min(h / 2, 11))
        self.label.setCornerCurve_("continuous")
        self.label.setBorderWidth_(1.25)
        self.label.setBorderColor_(color(*rgb, 0.9))
        self.label.setShadowOpacity_(0.35)
        self.label.setShadowRadius_(7)
        self.label.setShadowOffset_((0, 2))
        self.label.addSublayer_(self.flow.layer)
        self.flow.step(9.0, 1.0)
        self.flow.layer.setPosition_((w - 12 if self.flow.rtl else 12, 6.5))
        self.layer.addSublayer_(self.label)

    def step(self, now: float) -> bool | None:
        """True while it moves, False while it just stands there, None when it is over."""
        t = now - self.t0
        if t > self.ttl + FADE:
            return None
        if self.drawn and t < self.ttl:
            return False
        p = 1.0 if self.still else clamp(t / DRAW)
        for layers, a, b in self.lines:
            e = clamp((ease_out(p) * 0.5 + p * 0.5 - a) / (b - a))
            for lay in layers:
                lay.setStrokeEnd_(e)
                lay.setOpacity_(1.0 if e > 0 else 0.0)
        if self.label is not None:
            q = clamp((t - (0 if self.still or not self.lines else DRAW * 0.6)) / 0.16)
            self.label.setOpacity_(smooth(q))
            s = 1.0 if self.still else 0.94 + 0.06 * ease_out(q)
            self.label.setTransform_(Q.CATransform3DMakeScale(s, s, 1))
        self.layer.setOpacity_(clamp(t / 0.1) if self.still and t < self.ttl else 1 - clamp((t - self.ttl) / FADE))
        self.drawn = t > DRAW * 0.6 + 0.2
        return True


class Badge:
    """A small number on a button. All of them come at once and stand still: nothing to draw again until they go."""
    lines: list = []
    label = None

    def __init__(self, n: int, x: float, y: float, t0: float, ttl: float, scale: float) -> None:
        self.t0, self.ttl, self.drawn = t0, ttl, False
        w, h = 17.0 if n < 10 else 23.0, 17.0
        self.spot = self.target = (x - w / 2, y - h / 2, w, h)
        self.layer = Q.CALayer.layer()
        self.layer.setFrame_(((x - w / 2, y - h / 2), (w, h)))
        self.layer.setBackgroundColor_(color(*COLORS["yellow"]))
        self.layer.setCornerRadius_(5)
        self.layer.setBorderWidth_(1)
        self.layer.setBorderColor_(color(0.04, 0.03, 0.07, 0.75))
        t = Q.CATextLayer.layer()
        t.setString_(str(n))
        t.setFont_("HelveticaNeue-Bold")
        t.setFontSize_(12)
        t.setAlignmentMode_("center")
        t.setForegroundColor_(color(0.05, 0.04, 0.08))
        t.setContentsScale_(scale)
        t.setFrame_(((0, 1), (w, h - 1)))
        self.layer.addSublayer_(t)

    def step(self, now: float) -> bool | None:
        t = now - self.t0
        if t > self.ttl + 0.15:
            return None
        if self.drawn and t < self.ttl:
            return False
        self.layer.setOpacity_(clamp(t / 0.1) if t < self.ttl else 1 - clamp((t - self.ttl) / 0.15))
        self.drawn = t >= 0.1
        return True


def pointer() -> tuple[float, float]:
    p = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return p.x, p.y


class Trail:
    """The soft light behind the pointer while she moves it: bright at the pointer, thin and gone a moment later."""
    TAIL, LOOK, PARTS = 0.26, 0.9, 5                      # seconds it hangs back; how long after her click began it is watched

    def __init__(self, where=pointer) -> None:
        self.where, self.until, self.pts = where, 0.0, []
        self.layer = Q.CALayer.layer()
        self.parts = []
        for i in range(self.PARTS):
            lay, k = Q.CAShapeLayer.layer(), (i + 1) / self.PARTS       # the last one is the newest piece
            lay.setFillColor_(None)
            lay.setStrokeColor_(color(*COLORS["blue"], 0.12 + 0.5 * k * k))
            lay.setLineWidth_(1.5 + 4.5 * k)
            lay.setLineCap_("round")
            lay.setLineJoin_("round")
            lay.setShadowColor_(color(*COLORS["blue"]))
            lay.setShadowOpacity_(0.5 * k)
            lay.setShadowRadius_(6)
            lay.setShadowOffset_((0, 0))
            self.layer.addSublayer_(lay)
            self.parts.append(lay)

    def begin(self, now: float) -> None:
        self.until = now + self.LOOK

    def step(self, now: float) -> bool:
        if now > self.until and not self.pts:
            return False
        if now <= self.until:
            x, y = self.where()
            if not self.pts or math.hypot(x - self.pts[-1][0], y - self.pts[-1][1]) > 0.5:
                self.pts.append((x, y, now))
        self.pts = [p for p in self.pts if now - p[2] < self.TAIL]
        for i, lay in enumerate(self.parts):
            old, new = self.TAIL * (1 - i / self.PARTS), self.TAIL * (1 - (i + 1) / self.PARTS)
            some = [k for k, p in enumerate(self.pts) if new <= now - p[2] < old]
            if not some or some[0] == some[-1] == 0:
                lay.setPath_(None)
                continue
            path = Q.CGPathCreateMutable()
            for n, k in enumerate(range(max(0, some[0] - 1), some[-1] + 1)):       # from the end of the older piece: no gaps
                (Q.CGPathMoveToPoint if n == 0 else Q.CGPathAddLineToPoint)(path, None, *self.pts[k][:2])
            lay.setPath_(path)
        return True


class Marks:
    """Everything on the drawing layer of the main screen."""

    def __init__(self, scale: float = 2.0):
        self.scale, self.still = scale, False
        self.area = (0.0, 0.0, 1728.0, 1117.0)
        self.layer = Q.CALayer.layer()
        self.marks: list[Mark] = []
        self.ripples: list[tuple[object, float]] = []
        self.brush = Brushwork()               # her brush strokes, under everything else she marks
        self.layer.addSublayer_(self.brush.layer)
        self.trail = Trail()
        self.layer.addSublayer_(self.trail.layer)
        self.cursor = None                    # [layer, x spring, y spring, since]

    def annotate(self, shapes: list, now: float, seconds: float = 20.0, clear: bool = True) -> None:
        if clear:
            self.clear(now, brush=not shapes)     # new arrows leave her drawing alone; an empty list wipes it all
        taken = [m.spot for m in self.marks if m.spot]
        taken += [m.target for m in self.marks if m.lines]
        good = [s for s in shapes if isinstance(s, dict) and s.get("type") in ("circle", "arrow", "box", "text")]
        for i, sh in enumerate(good):
            try:
                m = Mark(sh, now + (0.0 if self.still else 0.12 * i), seconds, self.area, list(taken), self.scale, self.still)
            except (KeyError, TypeError, ValueError) as e:
                print(f"[mark skipped: {type(e).__name__} {e}]", flush=True, file=__import__("sys").stderr)
                continue
            m.layer.setOpacity_(0.0)
            self.layer.addSublayer_(m.layer)
            self.marks.append(m)
            taken += [m.target] + ([m.spot] if m.spot else [])

    def numbers(self, items: list, now: float, seconds: float = 25.0) -> None:
        for m in self.marks:
            if isinstance(m, Badge):
                m.ttl = min(m.ttl, max(0.0, now - m.t0))
        for it in items[:99]:
            try:
                b = Badge(int(it["n"]), float(it["x"]), float(it["y"]), now, seconds, self.scale)
            except (KeyError, TypeError, ValueError):
                continue
            b.layer.setOpacity_(0.0)
            self.layer.addSublayer_(b.layer)
            self.marks.append(b)

    def picture(self, some: list, now: float, first: bool, last: bool) -> None:
        self.brush.picture(some, now, self.area, self.scale, first, last)

    def paint(self, strokes: list, now: float, seconds: float = 0.0, clear: bool | None = True, live: str = "") -> None:
        self.brush.add(strokes, now, seconds, clear, self.area, self.scale, live)

    def write(self, what: dict, now: float, seconds: float = 0.0, clear: bool = True) -> None:
        self.brush.write(what, now, seconds, clear, self.area, self.scale)

    def clear(self, now: float, brush: bool = True) -> None:
        if brush:
            self.brush.clear(now)
        for m in self.marks:                  # they fade, also when told to go early
            m.ttl = min(m.ttl, max(0.0, now - m.t0))

    def click(self, x: float, y: float, now: float, ripple: bool = True) -> None:
        if self.cursor is None:
            from face_motion import Spring
            lay = Q.CALayer.layer()
            lay.setBounds_(((0, 0), (26, 26)))
            for d, w, fill in ((26, 2.0, 0.14), (6, 0.0, 1.0)):
                c = Q.CALayer.layer()
                c.setFrame_((((26 - d) / 2, (26 - d) / 2), (d, d)))
                c.setCornerRadius_(d / 2)
                c.setBackgroundColor_(color(*COLORS["blue"], fill))
                c.setBorderWidth_(w)
                c.setBorderColor_(color(*COLORS["blue"]))
                lay.addSublayer_(c)
            lay.setShadowOpacity_(0.4)
            lay.setShadowRadius_(3)
            lay.setShadowOffset_((0, 0))
            self.layer.addSublayer_(lay)
            self.cursor = [lay, Spring(x, 0.22, eps=0.05), Spring(y, 0.22, eps=0.05), now]
        lay, sx, sy, _ = self.cursor
        if self.still or lay.opacity() < 0.05:
            sx.jump(x)
            sy.jump(y)
        sx.target, sy.target, self.cursor[3] = x, y, now
        if ripple:
            if not self.still:
                self.trail.begin(now)
            ring = Q.CALayer.layer()
            ring.setBounds_(((0, 0), (72, 72)))
            ring.setPosition_((x, y))
            ring.setCornerRadius_(36)
            ring.setBorderColor_(color(*COLORS["blue"]))
            ring.setBorderWidth_(3.0)
            self.layer.addSublayer_(ring)
            self.ripples.append((ring, now))

    def next_change(self) -> float | None:
        ends = [m.t0 + m.ttl for m in self.marks] + ([self.cursor[3] + 1.5] if self.cursor else [])
        ends += [t for t in (self.brush.next_change(),) if t is not None]
        return min(ends) if ends else None

    def step(self, now: float, dt: float) -> bool:
        busy = self.trail.step(now) | self.brush.step(now, self.still)
        for m in self.marks[:]:
            state = m.step(now)
            if state is None:
                m.layer.removeFromSuperlayer()
                self.marks.remove(m)
            busy = busy or state is not False
        for item in self.ripples[:]:
            ring, t0 = item
            p = (now - t0) / 0.5
            if p >= 1:
                ring.removeFromSuperlayer()
                self.ripples.remove(item)
            s = 1.0 if self.still else 0.2 + 0.8 * ease_out(p)
            ring.setTransform_(Q.CATransform3DMakeScale(s, s, 1))
            ring.setOpacity_(1 - smooth(p))
            busy = True
        if self.cursor:
            lay, sx, sy, since = self.cursor
            moving = sx.step(dt) | sy.step(dt)
            fade = clamp((now - since - 1.5) / 0.4)
            lay.setPosition_((sx.value, sy.value))
            lay.setOpacity_(1 - fade)
            if fade >= 1:
                lay.removeFromSuperlayer()
                self.cursor = None
            busy = busy or moving or fade > 0
        return busy
