"""Where her hands go when they really do something on the screen: writing and painting with a brush, holding a window, carrying it.

She flies along beside the work and her arm reaches the last bit; the hand itself is exactly at the tip of the brush, or on the
edge of the window, in every picture."""

from __future__ import annotations

import math

import Quartz as Q

import carry
from face_bones import brush
from face_limbs import f
from face_motion import clamp, smooth

HOLD_S = 90.0                    # she lets go of a window by herself after this
LOOK_S = 0.05                    # how often she looks where the window she holds is


def bounds(wid: int) -> tuple | None:
    """Where a window is now; None when it is gone."""
    for w in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionIncludingWindow, wid) or []:
        if w.get("kCGWindowIsOnscreen"):
            b = w["kCGWindowBounds"]
            return b["X"], b["Y"], b["Width"], b["Height"]
    return None


class Reach:
    def __init__(self, limbs):
        self.limbs = limbs
        self.side, self.tip_t = -1, -1e9
        self.grip: dict | None = None
        self.started, self.work, self.rtl = 0.0, None, None

    # ---- a window ------------------------------------------------------------------------------
    def take(self, m: dict, now: float, wall: float) -> None:
        """m: at [x, y, w, h], to [x, y], t0 (wall clock), secs, way, wid, hold (seconds to keep it)."""
        at = tuple(float(v) for v in m["at"][:4])
        go = m.get("to")
        self.grip = {"at": at, "to": tuple(float(v) for v in go[:2]) if go else at[:2], "t0": now + float(m.get("t0", wall)) - wall, "secs": max(0.05, float(m.get("secs") or 0.05)),
                     "way": m.get("way") if m.get("way") in carry.WAYS else "go", "wid": int(m.get("wid") or 0), "born": self.grip["born"] if self.grip else now,
                     "until": now + min(HOLD_S, float(m.get("hold") or 0)), "looked": 0.0, "live": None}

    def let_go(self) -> None:
        self.grip = None

    def _window(self, now: float, area: tuple) -> tuple | None:
        g = self.grip
        if g is None:
            return None
        end = g["t0"] + g["secs"]
        if now > max(end + 0.22, g["until"]):
            self.grip = None
            return None
        x, y = carry.spot(g["way"], g["at"], g["to"], (now - g["t0"]) / g["secs"], area)
        if now > end + 0.15 and g["wid"]:                  # only held: he may move it himself, and her hands stay on it
            if now - g["looked"] > LOOK_S:
                g["looked"], g["live"] = now, bounds(g["wid"])
                if g["live"] is None:
                    self.grip = None
                    return None
            x, y = g["live"][:2]
            return (x, y, *g["live"][2:])
        return (x, y, *g["at"][2:])

    # ---- every picture -------------------------------------------------------------------------
    def busy(self) -> bool:
        return self.grip is not None or bool(self.limbs.doing)

    def step(self, now: float, dt: float, body, tip: tuple | None, area: tuple) -> bool:
        """Where she flies to. True while she is at it. tip: (x, y, (r, g, b), from right to left?) of the brush."""
        r, self.work = body.r, None
        win = self._window(now, area) if tip is None else None
        if tip is None and win is None:
            self.limbs.doing, self.rtl = None, None
            self.limbs.tool = []
            self.started = 0.0
            return False
        if not self.started:
            self.started = now
        if tip and tip[3] != self.rtl:                         # Arabic: she stands on the left, where nothing is written yet
            self.rtl, self.side = tip[3], 1 if tip[3] else -1
        come = smooth(clamp((now - self.started) / carry.GRAB))
        m = r * 1.25 + 4
        ax, ay, aw, ah = area
        if tip:
            x, y, rgb, _ = tip
            # she stays below and beside her hand, so that what she writes is never behind her
            if x + 3.7 * r > ax + aw and self.side < 0:
                self.side = 1
            elif x - 3.7 * r < ax and self.side > 0:
                self.side = -1
            gx, gy = x - self.side * 2.70 * r, y + 0.80 * r
            if gy > ay + ah - m:
                gy = y - 1.7 * r
            self._follow(body, min(max(gx, ax + m), ax + aw - m), min(max(gy, ay + m), ay + ah - m), 0.34)
            self.work = tip, come
        else:
            x, y, w, h = win
            mid = min(max(x + w / 2, ax + m), ax + aw - m)
            going = now < self.grip["t0"] + self.grip["secs"] + 0.1
            self._follow(body, mid, max(y - 0.62 * r, ay + m), 0.045 if going and come >= 1 else 0.20)
            self.work = (mid, y, w), come
        return True

    def place(self, dt: float, body) -> None:
        """Her hands, once she herself has moved in this picture: exactly on the work."""
        if self.work is None:
            return
        (what, come), r = self.work, body.r
        if len(what) == 4:
            x, y, rgb, _ = what
            px, py = (x - body.at[0]) / r, (y - body.at[1]) / r
            hx, hy = -self.side * 0.50, -0.866                       # which way the stick leans from its tip
            # as one holds a pen: it leans back towards her, along her first finger, and the hand follows below it
            lean = (-self.side * 0.50, 0.60, 0.62)
            tip_ = (px, py, 0.02)
            m = math.sqrt(sum(v * v for v in lean))
            grip = tuple(u + v / m * 0.40 for u, v in zip(tip_, lean))
            grip = (grip[0], grip[1] - 0.03, grip[2] + 0.07)
            home = (self.side * 0.9, 0.0, 0.3)
            hands = {self.side: ((abs(grip[0]), grip[1], math.radians(42), f("76432"), 0.0, -0.70, 0.15), tuple(u + (v - u) * come for u, v in zip(home, grip)))}
            self.limbs.tool, self.limbs.paint = brush(tip_, lean) if come > 0.55 else [], rgb
        else:
            self.limbs.tool = []
            mid, y, w = what
            wide = min(2.15 * r, w / 2 - 8)
            hands = {}
            for side in (1, -1):                                    # her fingers over its upper edge, their backs to him
                x_, y_ = (mid + side * wide - body.at[0]) / r * side, (y - body.at[1]) / r - 0.10
                hands[side] = (0.8 + (x_ - 0.8) * come, 0.1 + (y_ - 0.1) * come, math.pi - 0.12, f("36666"), 0.15, math.pi, 0.35), None
        self.limbs.doing = hands

    @staticmethod
    def _follow(body, x: float, y: float, response: float) -> None:
        body.x.response = body.y.response = response
        body.x.target, body.y.target = x, y
