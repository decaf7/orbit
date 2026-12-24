"""The voice orb: a sphere of fine contour lines whose shape, motion and light say what she is doing.

Started from chatcn's Voice Orb (https://chatcn.dev/docs/components/voice-orb), changed and rewritten in Python for Orbit.
chatcn: © 2026 Aaditya Chowdhury. Free for personal and commercial use. It is not open source, and this file is not under
Orbit's AGPL: the chatcn License applies (https://chatcn.dev/docs/license). See licenses/CHATCN-NOTICE.md. Keep this notice.

- idle: calm, facing you
- listening: the sphere turns its top to you, like an ear, and rings run INWARD with your voice
- thinking: smaller, turning, a band of light sweeping down it
- working: leans forward and turns fast, blue
- speaking: the lines part like lips and open with each syllable of her voice
- muted (mic off): dotted lines, faint and still
- error: split in two, red
A state is only a list of target numbers. All of them ride on one spring, so any state can turn into any
other at any moment without a jump, and the voice is added on top so it is never late.
"""

from __future__ import annotations

import math
import time
from array import array

import numpy as np

KEYS = ("scale", "flow", "stir", "wave", "travel", "turn", "breathe", "ink", "back", "dots", "split",
        "squash", "shimmer", "tilt", "roll", "hear", "mouth", "glow", "r", "g", "b", "tint")
IDX = {k: i for i, k in enumerate(KEYS)}


def _f(**kw: float) -> dict[str, float]:
    base = dict.fromkeys(KEYS, 0.0) | dict(scale=0.92, ink=1.0, back=0.2, tilt=0.36, glow=0.3, r=1.0, g=1.0, b=1.0)
    return base | kw


FORMS = {
    "idle": _f(flow=0.022),
    "listening": _f(scale=0.95, flow=0.03, stir=0.7, wave=0.02, travel=-1.1, turn=0.15, breathe=0.012,
                    tilt=1.02, hear=1, glow=0.6, tint=0.12),
    "thinking": _f(scale=0.84, flow=0.07, stir=1.3, turn=0.7, breathe=0.014, shimmer=1, glow=0.45,
                   r=0.80, g=0.66, b=1.0, tint=0.45),
    "working": _f(scale=0.80, flow=0.03, stir=0.9, turn=0.9, breathe=0.0, shimmer=0.6, tilt=0.52, roll=-0.2,
                  glow=0.6, r=0.36, g=0.66, b=1.0, tint=0.62),
    "speaking": _f(flow=0.03, stir=0.9, wave=0.012, travel=1.5, turn=0.16, breathe=0.012, tilt=0.13,
                   mouth=1, glow=0.6),
    "muted": _f(scale=0.86, ink=0.75, back=0.06, dots=1, glow=0.0, tint=0.35),
    "call": _f(scale=0.66, ink=0.7, back=0.08, glow=0.0, r=0.8, g=0.8, b=0.86, tint=0.45),   # small, out of the way
    "error": _f(scale=0.86, back=0.1, split=1, glow=0.4, r=1.0, g=0.36, b=0.32, tint=0.75),
}
TARGETS = {k: np.array([v[key] for key in KEYS]) for k, v in FORMS.items()}
BREATH = {"listening": 3.4, "thinking": 2.6}
RESPONSE = {"listening": 0.34, "speaking": 0.34}   # how fast a state takes over; the rest use 0.5
CANVAS = 1.5     # half the picture's side, in orb radii: room for waves and an open mouth


def approach(cur: float, target: float, rate: float, dt: float) -> float:
    return cur + (target - cur) * (1 - math.exp(-rate * dt))


def _hash(n: float, seed: float) -> float:
    x = math.sin(n * 12.9898 + seed * 78.233) * 43758.5453
    return x - math.floor(x)


class SpeechLevel:
    """A speech-like level (syllables, word gaps, phrase contour) for when there is no real meter."""

    def __init__(self, seed=7, rate=4.2, loud=0.85, floor=0.02):
        self.seed, self.rate, self.loud, self.floor = seed, rate, loud, floor
        self.env, self.phase, self.last = floor, 0.0, 0.0

    def get(self, now: float) -> float:
        dt = min(0.1, now - self.last) if self.last else 1 / 60
        self.last = now
        self.phase += dt * self.rate * (0.8 + 0.4 * _hash(math.floor(self.phase) * 3.1, self.seed))
        k = math.floor(self.phase)
        u = self.phase - k   # 0..1 within the current syllable
        amp = 0.45 + 0.55 * _hash(k, self.seed)
        if _hash(k * 1.7 + 3, self.seed) < 0.17:
            amp *= 0.08
        shape = (u / 0.22) ** 0.7 if u < 0.22 else (1 - (u - 0.22) / 0.78) ** 1.5
        goal = self.loud * (0.78 + 0.22 * math.sin(now * 0.55 + self.seed * 2)) * (0.12 + 0.88 * amp * shape)
        self.env = approach(self.env, goal, 28 if goal > self.env else 9, dt)
        return self.env


class Orb:
    PALETTE = [(1.0, 0.50, 0.36), (1.0, 0.33, 0.62), (0.66, 0.40, 1.0), (0.33, 0.60, 1.0)]  # coral, pink, violet, blue

    def __init__(self, lines: int = 9, samples: int = 56):
        self.lines, self.samples = lines, samples
        self.vec = TARGETS["idle"].copy()
        self.aim = self.vec.copy()
        self.speed = np.zeros(len(KEYS))
        self.response = 0.5
        self.phase = dict(flow=1.3, wave=2.2, turn=0.6, breath=0.0, sweep=0.4)
        self.level, self.rise, self.last, self.state = 0.0, 0.0, 0.0, "idle"
        self.speech = SpeechLevel()
        self.palette: list | None = None   # the user's chosen colours, or None for the app-icon colours
        self.style = "lines"               # lines, mesh (globe), dots, rings
        a = np.linspace(0, 2 * np.pi, samples, endpoint=False)
        self.cos_a, self.sin_a = np.cos(a), np.sin(a)
        self._ctx = None
        self._ctx_px = 0

    @property
    def form(self) -> dict[str, float]:
        return dict(zip(KEYS, self.vec.tolist()))

    def step(self, state: str, raw_level: float = 0.0, now: float | None = None) -> None:
        now = time.time() if now is None else now
        dt = min(0.05, max(0.0, now - self.last)) if self.last else 1 / 60
        self.last, self.state = now, state
        if state == "speaking" and raw_level <= 0:
            raw_level = self.speech.get(now)
        raw = raw_level if state in ("listening", "speaking") else 0.0
        # A spring here too: the meter comes in ~20 steps a second, and only a spring hides the steps.
        # Up quickly (a syllable is ~80 ms), down softer.
        w = 34.0 if raw > self.level else 13.0
        x, c = self.level - raw, self.rise + w * (self.level - raw)
        e = math.exp(-w * dt)
        self.level, self.rise = raw + (x + c * dt) * e, (self.rise - w * c * dt) * e
        if self.level < 1e-3 and raw <= 0:
            self.level = self.rise = 0.0
        target = TARGETS.get(state, TARGETS["idle"])
        w = 2 * math.pi / RESPONSE.get(state, 0.5)
        self.aim += (target - self.aim) * (1 - math.exp(-22 * dt))      # sets off gently, then the spring
        x, v = self.vec - self.aim, self.speed
        e, c = math.exp(-w * dt), v + w * x
        self.vec, self.speed = self.aim + (x + c * dt) * e, (v - w * c * dt) * e
        f, p = self.vec, self.phase
        p["flow"] += dt * f[IDX["stir"]]
        p["wave"] += dt * (f[IDX["travel"]] * 6 - 13 * self.level * f[IDX["hear"]] + 8 * self.level * f[IDX["mouth"]])
        p["turn"] += dt * f[IDX["turn"]]
        p["breath"] += dt * 2 * math.pi / BREATH.get(state, 3.6)
        p["sweep"] = (p["sweep"] + dt / 1.8) % 1

    def settled(self) -> bool:
        """True when the shape has arrived and no voice is moving it (idle and muted can then rest)."""
        gap = np.abs(self.vec - TARGETS.get(self.state, TARGETS["idle"])).max()
        return self.level == 0.0 and gap < 2e-3 and np.abs(self.speed).max() < 1e-2

    # ---- geometry ----------------------------------------------------------------------------
    def _rings(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Unit-sphere points of every line: latitude circles, plus great circles for the globe style."""
        n = 5 if self.style == "rings" else self.lines
        lat = -math.pi / 2 + math.pi * (np.arange(n) + 1) / (n + 1)
        cl, sl = np.cos(lat)[:, None], np.sin(lat)[:, None]
        ux, uy, uz = cl * self.cos_a, np.repeat(sl, self.samples, 1), cl * self.sin_a
        if self.style == "mesh":
            lon = np.pi * np.arange(3)[:, None] / 3
            ux = np.vstack((ux, np.cos(lon) * self.cos_a))
            uy = np.vstack((uy, np.repeat(self.sin_a[None], 3, 0)))
            uz = np.vstack((uz, np.sin(lon) * self.cos_a))
        return ux, uy, uz

    def points(self, cx: float, cy: float, r: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Every line as screen points (y down) and their depth (-1 far side .. 1 nearest)."""
        f, p, lv = self.form, self.phase, self.level
        hear, talk = lv * f["hear"], lv * f["mouth"]
        ux, uy, uz = self._rings()
        ct, st = math.cos(p["turn"]), math.sin(p["turn"])
        fx, fz = ux * ct - uz * st, ux * st + uz * ct
        tilt = f["tilt"]
        vy, vz = uy * math.cos(tilt) - uz * math.sin(tilt), uy * math.sin(tilt) + uz * math.cos(tilt)
        flow = (0.5 * np.sin(2.3 * fx + 1.4 * uy + p["flow"])
                + 0.3 * np.sin(3.1 * uy - 1.9 * fz - p["flow"] * 1.27 + 1.1)
                + 0.2 * np.sin(4.3 * fz + 2.6 * fx + p["flow"] * 0.71 + 2.4))
        front = np.maximum(vz, 0)
        wave = np.sin(np.arccos(np.clip(vz, -1, 1)) * 8 - p["wave"]) * front
        calm = 0.35 if self.style == "rings" else 1.0
        amp = f["wave"] + 0.085 * hear + 0.02 * talk
        radius = r * (f["scale"] + 0.13 * hear + 0.05 * talk) * (1 + f["breathe"] * math.sin(p["breath"]))
        rr = radius * (1 + calm * ((f["flow"] + 0.05 * hear + 0.02 * talk) * flow + amp * wave))
        sq = f["squash"] - 0.10 * talk                     # a loud syllable makes the head a little taller
        x = ux * rr * (1 + sq * 0.6)
        y = vy * rr * (1 - sq) + amp * wave * radius * 0.5
        # Lips: near lines move away from the middle, most at the centre, not at all at the corners.
        gap = radius * talk * 0.40 * (0.85 + 0.15 * math.sin(p["flow"] * 2.1))
        y = y + np.tanh(vy / 0.10) * np.exp(-(vy / 0.62) ** 2) * np.maximum(0, 1 - (ux * 1.12) ** 2) * front * gap
        cr, sr = math.cos(f["roll"]), math.sin(f["roll"])
        return cx + x * cr + y * sr, cy - (y * cr - x * sr), vz

    # ---- colour ------------------------------------------------------------------------------
    def tone(self, t: float, rgb: tuple = (1.0, 0.66, 0.12), mix: float = 0.0) -> list[float]:
        """Colour at height t (0 = top, 1 = bottom): her palette, tinted by the state, then by `mix`.
        rgb: one colour, or six numbers for a run from the top to the bottom."""
        if len(rgb) == 6:
            u = min(1.0, max(0.0, t))
            rgb = [rgb[j] + (rgb[j + 3] - rgb[j]) * u for j in range(3)]
        pal = self.palette or self.PALETTE
        k = min(1.0, max(0.0, t)) * (len(pal) - 1)
        a, b = pal[int(k)], pal[min(int(k) + 1, len(pal) - 1)]
        v = self.vec
        ti = min(1.0, max(0.0, v[IDX["tint"]]))
        out = []
        for i in range(3):
            c = a[i] + (b[i] - a[i]) * (k - int(k))
            c += (1 - c) * 0.16                                   # a touch lighter, so it glows
            c += (float(v[IDX["r"] + i]) - c) * ti
            out.append(c + (rgb[i] - c) * mix)
        return out

    def colour(self, i: int, tint: tuple, mix: float) -> list[float]:
        return self.tone(i / max(1, self.lines - 1), tint, mix)

    # ---- drawing -----------------------------------------------------------------------------
    def paint(self, ctx, cx: float, cy: float, r: float, weight: float = 1.5,
              rgb: tuple = (1.0, 0.66, 0.12), mix: float = 0.0) -> None:
        """Draw into a y-down Core Graphics context. The lines are one filled shape under one gradient:
        ribbons that are thick where the sphere is near and thin out at its edge. That is a few calls a
        frame instead of a hundred strokes, and there are no joints where line pieces used to meet."""
        import Quartz as Q
        f = self.form
        x, y, z = self.points(cx, cy, r)
        k = weight * r / 24.0 if weight else 1.5
        ink, back, dots = f["ink"], f["back"], min(1.0, max(0.0, f["dots"] if self.style != "dots" else 1.0))
        n = self.samples
        gap = f["split"] * r * 0.13
        halves = [(0.0, None)] if gap < 0.02 else [(-gap, (cx - r * 1.5, cy - r * 1.5, r * 3, r * 1.5)),
                                                   (gap, (cx - r * 1.5, cy, r * 3, r * 1.5))]
        closed = np.concatenate((np.arange(n), [0]))
        loops = np.stack((x[:, closed], y[:, closed]), 2)
        # Ribbon edges: half the width to each side of the line, along its normal.
        dx, dy = np.roll(x, -1, 1) - np.roll(x, 1, 1), np.roll(y, -1, 1) - np.roll(y, 1, 1)
        ln = np.maximum(np.hypot(dx, dy), 1e-6)
        s = np.clip((z + 0.06) / 0.75, 0, 1)
        wide = 1.5 if self.style == "rings" else 1.0
        w = k * wide * (0.16 * (z > -0.06) + 0.70 * s * (2 - s)) * np.clip((z + 0.06) / 0.1, 0, 1)
        nx, ny = -dy / ln * w, dx / ln * w
        outer = np.stack((x + nx, y + ny), 2)[:, closed]
        inner = np.stack((x - nx, y - ny), 2)[:, closed[::-1]]
        reach = r * 1.12
        stops = 11
        for off, clip in halves:
            Q.CGContextSaveGState(ctx)
            Q.CGContextTranslateCTM(ctx, 0, off)
            if clip:
                Q.CGContextClipToRect(ctx, Q.CGRectMake(*clip))
            if back * ink > 0.01:                                  # the far side, faint, for depth
                for p in loops:
                    Q.CGContextAddLines(ctx, array("d", p.tobytes()), n + 1)
                Q.CGContextSetLineWidth(ctx, k * 0.55)
                Q.CGContextSetRGBStrokeColor(ctx, *self.tone(0.55, rgb, mix), back * ink)
                Q.CGContextStrokePath(ctx)
            for part in ("ribbon", "dots"):
                a = ink * ((1 - dots) if part == "ribbon" else dots)
                if a < 0.01:
                    continue
                Q.CGContextSaveGState(ctx)
                if part == "ribbon":
                    for p, q in zip(outer, inner):
                        Q.CGContextAddLines(ctx, array("d", p.tobytes()), n + 1)
                        Q.CGContextAddLines(ctx, array("d", q.tobytes()), n + 1)
                else:                                              # round dots along the near side
                    big = 2.6 if self.style == "dots" else 1.7
                    Q.CGContextSetLineWidth(ctx, k * big)
                    Q.CGContextSetLineCap(ctx, Q.kCGLineCapRound)
                    Q.CGContextSetLineDash(ctx, 0, [0, k * big * 1.75], 2)
                    for px, py, pz in zip(x, y, z):
                        near = np.flatnonzero(pz > 0.02)
                        if len(near) < 2:
                            continue
                        cut = np.flatnonzero(np.diff(near) > 1)     # start after the hidden stretch
                        near = np.roll(near, -int(cut[0]) - 1) if len(cut) else near
                        run = np.stack((px[near], py[near]), 1)
                        Q.CGContextAddLines(ctx, array("d", run.tobytes()), len(near))
                    Q.CGContextReplacePathWithStrokedPath(ctx)
                Q.CGContextClip(ctx)
                comps = array("d")
                for i in range(stops):
                    t = i / (stops - 1)
                    d = (t - (self.phase["sweep"] * 1.5 - 0.25)) / 0.2
                    lit = 1 - f["shimmer"] * 0.36 * (1 - math.exp(-d * d))
                    c = self.tone(t, rgb, mix)
                    glow = f["shimmer"] * 0.35 * math.exp(-d * d)
                    comps.extend([v + (1 - v) * glow for v in c] + [a * lit])
                grad = Q.CGGradientCreateWithColorComponents(_space(), comps, None, stops)
                Q.CGContextDrawLinearGradient(ctx, grad, (cx, cy - reach), (cx, cy + reach), 3)
                Q.CGContextRestoreGState(ctx)
            Q.CGContextRestoreGState(ctx)

    def draw(self, cx: float, cy: float, r: float, weight: float = 1.0, rgb: tuple = (1.0, 1.0, 1.0),
             mix: float = 0.0) -> None:
        """Draw into the current (flipped) NSGraphicsContext."""
        from AppKit import NSGraphicsContext
        self.paint(NSGraphicsContext.currentContext().CGContext(), cx, cy, r, weight, rgb, mix)

    def image(self, r: float, scale: float = 2.0, weight: float = 1.5, rgb: tuple = (1.0, 0.66, 0.12),
              mix: float = 0.0):
        """One frame as a CGImage, CANVAS * 2 * r points on a side, reusing the same memory every time."""
        import Quartz as Q
        px = max(2, round(CANVAS * 2 * r * scale))
        if self._ctx is None or self._ctx_px != px:
            self._ctx = Q.CGBitmapContextCreate(None, px, px, 8, 0, _space(),
                                                Q.kCGImageAlphaPremultipliedFirst | Q.kCGBitmapByteOrder32Little)
            Q.CGContextTranslateCTM(self._ctx, 0, px)
            Q.CGContextScaleCTM(self._ctx, px / (CANVAS * 2 * r), -px / (CANVAS * 2 * r))
            self._ctx_px = px
        side = CANVAS * 2 * r
        Q.CGContextClearRect(self._ctx, Q.CGRectMake(0, 0, side, side))
        self.paint(self._ctx, side / 2, side / 2, r, weight, rgb, mix)
        return Q.CGBitmapContextCreateImage(self._ctx)


_SPACE = None


def _space():
    global _SPACE
    if _SPACE is None:
        import Quartz as Q
        _SPACE = Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB)
    return _SPACE
