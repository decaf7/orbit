"""Her hands. They are not there until he asks: "wave", "point at it", "hold it". (Her drawn mouth was taken off on Dev's order.)

They grow out of her and are of one piece with her (face_bones.py has the bones, face_flesh.py the body), and run back into her when
they are done. A hand is a handful of numbers (where, which way, how far each finger is out), and each number rides on a spring, so
any pose runs into any other.
"""

from __future__ import annotations

import math

import Quartz as Q

import face_bones
from face_flesh import Flesh
from face_body import color
from face_motion import Spring, approach, clamp, smooth

#        seconds; "talk" stays as long as she speaks
LASTS = {"thumbs_down": 2.6, "wave": 2.7, "point": 4.2, "thumbs_up": 2.6, "clap": 2.4, "shrug": 2.0, "look": 2.6, "hold": 6.0, "hands": 3.6,
         "reach": 4.0}
ELBOW = {"clap": (2.05, 1.75), "hold": (2.25, 2.0), "look": (2.15, 0.35)}       # where an arm bends that cannot come straight
OPEN, POINT, THUMB = (0.9, 1, 1, 1, 1), (0.2, 1.12, 0.05, 0.05, 0.05), (1.15, 0.05, 0.05, 0.05, 0.05)      # thumb, then four fingers
SIZE = 0.66                                        # a hand, against her


def f(digits: str) -> tuple:
    """Thumb to little finger, 0 = folded, 9 = straight out."""
    return tuple(0.05 + int(c) / 9 * 0.97 for c in digits)


_s, _c = math.sin, math.cos
_beat = lambda t, v=8.0: abs(_s(t * v / 2))
_up = lambda t, v=0.35: smooth(clamp(t / v))
# name: seconds, (right hand, left hand) at time t, where the arms bend, in front of her?, what the mouth does.
# A hand is x, y in her radii (y down; x away from her middle), turn (0 = fingers up, + = outwards), fingers, how far they spread.
MORE = {
    "peace": (3.0, lambda t: ((1.80, -0.35, 0.12 + 0.10 * _s(t * 5), f("09900"), 1.3), None), None, False, "smile"),
    "rock": (2.8, lambda t: ((1.80, -0.40, 0.10 + 0.22 * _s(t * 11), f("09009"), 0.8), None), None, False, "smile"),
    "call": (2.8, lambda t: ((1.45, -0.05, -0.75 + 0.10 * _s(t * 12), f("90009"), 0.9), None), (2.2, 1.0), False, ""),
    "stop": (2.6, lambda t: ((1.70 + 0.12 * _up(t), 0.05, 0.0, f("79999"), 0.25), None), None, False, ""),
    "come": (3.0, lambda t: ((1.80, 0.10, 0.25, f("5") + (0.45 + 0.50 * _s(t * 8),) * 4, 0.2), None), None, False, "smile"),
    "high_five": (2.4, lambda t: ((1.55 + 0.45 * _s(clamp(t / 0.5) * math.pi), -0.75, 0.10, f("99999"), 0.6), None), None, False, "smile"),
    "fist_bump": (2.2, lambda t: ((1.70 + 0.45 * _s(clamp((t - 0.35) / 0.5) * math.pi), 0.30, 1.45, f("20000"), 0.0), None), None, False, "smile"),
    "salute": (2.6, lambda t: ((0.92, -0.62, -0.85 + 0.9 * _up(t - 1.7, 0.3), f("59999"), 0.0), None), (2.1, 0.35), True, ""),
    "think": (4.0, lambda t: ((0.42, 0.98 + 0.03 * _s(t * 3), -0.35, f("49" + "000") if int(t * 2.2) % 2 else f("47000"), 0.0), None), (1.9, 1.7), True, ""),
    "shy": (3.0, lambda t: ((0.40, 0.02 + 0.03 * _s(t * 3), -0.22, f("59999"), 0.15 + 0.5 * _up(t - 1.4)), (0.40, 0.02 + 0.03 * _s(t * 3), -0.22, f("59999"), 0.15 + 0.5 * _up(t - 1.4))), (1.9, 1.2), True, ""),
    "facepalm": (2.8, lambda t: ((0.10, -0.10 + 0.05 * _s(t * 4), -0.55, f("69999"), 0.15), None), (1.9, 0.9), True, ""),
    "kiss": (3.0, lambda t: ((0.20 + 1.60 * _up(t - 0.8, 0.6), 0.55 - 0.45 * _up(t - 0.8, 0.6), -0.30 + 0.9 * _up(t - 0.8, 0.6), f("79999"), 0.3 * _up(t - 0.8)), None), (1.9, 1.3), True, "mouth"),
    "cheer": (3.0, lambda t: ((1.35, -1.25 - 0.18 * _beat(t, 14), 0.22 + 0.15 * _s(t * 9), f("99999"), 0.9), (1.35, -1.25 - 0.18 * _beat(t + 0.2, 14), 0.22 - 0.15 * _s(t * 9), f("99999"), 0.9)), None, False, "mouth"),
    "dance": (6.0, lambda t: ((1.70, -0.45 + 0.75 * _s(t * 5.4), 0.25 + 0.45 * _s(t * 5.4 + 0.8), f("99999"), 0.7), (1.70, -0.45 - 0.75 * _s(t * 5.4), 0.25 - 0.45 * _s(t * 5.4 + 0.8), f("99999"), 0.7)), None, False, "smile"),
    "thanks": (2.8, lambda t: ((0.12, 1.55 + 0.06 * _s(t * 3), -0.10, f("69999"), 0.0), (0.12, 1.55 + 0.06 * _s(t * 3), -0.10, f("69999"), 0.0)), (2.0, 2.0), False, "smile"),
    "hug": (3.0, lambda t: ((1.85 - 1.15 * _up(t - 0.7, 0.5), 0.55 + 0.35 * _up(t - 0.7, 0.5), 0.75 - 1.95 * _up(t - 0.7, 0.5), f("89999"), 0.5), (1.85 - 1.15 * _up(t - 0.7, 0.5), 0.75 + 0.35 * _up(t - 0.7, 0.5), 0.75 - 1.95 * _up(t - 0.7, 0.5), f("89999"), 0.5)), (2.1, 1.1), True, "smile"),
    "type": (4.0, lambda t: ((0.62, 1.78 + 0.06 * _s(t * 21), -0.12, tuple(0.55 + 0.35 * _s(t * 17 + i * 1.9) for i in range(5)), 0.4), (0.62, 1.78 + 0.06 * _s(t * 19 + 1), -0.12, tuple(0.55 + 0.35 * _s(t * 15 + i * 2.3) for i in range(5)), 0.4)), (2.0, 1.9), False, ""),
    "drums": (4.0, lambda t: ((0.85, 1.65 - 0.40 * max(0.0, _s(t * 13)), -0.45, f("49000"), 0.0), (0.85, 1.65 - 0.40 * max(0.0, -_s(t * 13)), -0.45, f("49000"), 0.0)), (2.1, 1.7), False, "smile"),
    "conduct": (5.0, lambda t: ((1.60 + 0.35 * _s(t * 3.2), -0.45 + 0.40 * _s(t * 6.4), 0.35 * _s(t * 3.2), f("69" + "333"), 0.2), (1.60 + 0.35 * _s(t * 3.2), -0.45 + 0.40 * _s(t * 6.4), 0.35 * _s(t * 3.2), f("79999"), 0.4)), None, False, ""),
    "strong": (2.8, lambda t: ((1.45, -0.55 - 0.10 * _beat(t, 7), -0.35, f("20000"), 0.0), (1.45, -0.55 - 0.10 * _beat(t, 7), -0.35, f("20000"), 0.0)), (2.5, 0.75), False, "smile"),
    "no": (2.6, lambda t: ((1.75, -0.15, 0.10 + 0.38 * _s(t * 10), f("29000"), 0.0), None), None, False, ""),
    "listen": (3.0, lambda t: ((1.12, -0.05, -0.15 + 0.05 * _s(t * 4), f("89999"), 0.1), None), (2.2, 0.8), True, ""),
    "stretch": (3.4, lambda t: ((0.55 + 0.9 * _up(t - 1.6, 0.8), -1.50 + 0.9 * _up(t - 1.6, 0.8), -0.15 + 0.7 * _up(t - 1.6, 0.8), f("99999"), 0.5), (0.55 + 0.9 * _up(t - 1.6, 0.8), -1.50 + 0.9 * _up(t - 1.6, 0.8), -0.15 + 0.7 * _up(t - 1.6, 0.8), f("99999"), 0.5)), (1.9, -0.3), False, "mouth"),
    "present": (3.2, lambda t: ((1.80, 0.25, 1.05, f("89999"), 0.3), (1.80, 0.25, 1.05, f("89999"), 0.3)), None, False, "smile"),
    # a big heart over her head: her two arms are its two sides, her fingers meet in the dip
    "love": (4.0, lambda t: ((0.40, -1.62 + 0.04 * _s(t * 5), -2.45, f("49999"), 0.0), (0.40, -1.62 + 0.04 * _s(t * 5), -2.45, f("49999"), 0.0)), (2.55, -3.10), False, "smile"),
} | {str(n): (3.0, lambda t, n=n: ((1.80, -0.30, 0.10, f(("9" if n == 5 else "0") + "9" * min(n, 4) + "0" * (4 - min(n, 4))), 0.8), None), None, False, "") for n in range(1, 6)}
LASTS |= {k: v[0] for k, v in MORE.items()} | {"custom": 0.0}
# how a hand lies in space: rolled round itself (pi = we see its back), tilted
LEAN = {"hold": (math.pi, 0.0), "salute": (0.5, 0.0), "point": (0.35, 0.0), "come": (0.0, -0.25), "type": (math.pi, 0.5), "drums": (math.pi, 0.3), "stop": (0.0, 0.15)}
ELBOW |= {k: v[2] for k, v in MORE.items() if v[2]}
FRONT = {"look"} | {k for k, v in MORE.items() if v[3]}


def steps_of(raw) -> list[tuple]:
    """Moves she makes up herself: [{"right": [x, y, turn in degrees, "99999", spread], "left": ..., "secs": 0.5}, ...].
    What is out of reach is brought back into it; what makes no sense is left out."""
    out = []
    for s in list(raw or [])[:24]:
        two = []
        for hand in ("right", "left"):
            try:
                x, y, turn, fingers, spread = (list(s[hand]) + [0, "99999", 0.4][max(0, len(s[hand]) - 2):])[:5]
                fingers = "".join(c for c in str(fingers) if c.isdigit())[:5].ljust(5, "9")
                two.append((clamp(float(x), 0.0, 2.4), clamp(float(y), -2.0, 2.3), math.radians(clamp(float(turn), -180, 180)), f(fingers), clamp(float(spread), 0, 1.3)))
            except (KeyError, TypeError, ValueError):
                two.append(None)
        try:
            secs = clamp(float(s.get("secs", 0.5)), 0.12, 4.0)
        except (TypeError, ValueError, AttributeError):
            secs = 0.5
        if any(two):
            out.append((secs, *two))
    return out


def limb(kind: str, t: float, side: int, way: tuple[float, float]) -> tuple | None:
    """Pose of the hand on this side (1 right, -1 left): x, y in her radii, turn, fingers, spread. None = not in this one."""
    s = math.sin
    if kind in MORE:
        return MORE[kind][1](t)[0 if side == 1 else 1]
    if kind == "wave":
        return (1.85, -0.70, 0.16 + 0.42 * s(t * 9.5), OPEN, 0.9) if side == 1 else None
    if kind == "point":
        dx, dy = way
        if (dx >= 0) != (side == 1):
            return None
        far = 1.95 + 0.14 * s(t * 6.5) * math.exp(-t * 0.5)
        return dx * far * side, dy * far, math.atan2(dx, -dy) * side, POINT, 0.0
    if kind == "thumbs_up":
        return (1.85, 0.05 - 0.16 * s(min(t, 0.5) * math.pi * 2), 0.80, THUMB, 0.0) if side == 1 else None
    if kind == "thumbs_down":
        return (1.85, 0.25 + 0.16 * s(min(t, 0.5) * math.pi * 2), 0.80 - math.pi, THUMB, 0.0) if side == 1 else None
    if kind == "clap":
        return 0.40 + 0.46 * abs(math.cos(t * 7.2)), 1.62, -0.42, OPEN, 0.1
    if kind == "shrug":
        up = s(clamp(t / 1.7) * math.pi)
        return 1.80, 0.50 - 0.42 * up, 0.70 + 0.40 * up, OPEN, 0.7
    if kind == "look":
        return (1.05 + 0.05 * s(t * 3), -0.80, -1.10, OPEN, 0.0) if side == 1 else None
    if kind == "hold":
        return 1.10, 1.95 + 0.05 * s(t * 2.4), -0.50, (0.8, 0.9, 0.9, 0.9, 0.9), 0.1
    if kind == "hands":
        return 1.80, -0.25, 0.20, tuple(v * (0.82 + 0.18 * s(t * 7 + i * 1.1)) for i, v in enumerate(OPEN)), 1.0
    return None


class Hand:
    """One arm: a few numbers, each on a spring, so that any pose runs into any other."""

    def __init__(self, side: int):
        self.side = side
        self.out = Spring(0.0, 0.42, 0.76, eps=0.004)
        self.x, self.y = Spring(0.6, 0.30, 0.78, eps=0.004), Spring(0.0, 0.30, 0.78, eps=0.004)
        self.turn, self.spread = Spring(0.0, 0.22, 0.80, eps=0.004), Spring(0.0, 0.25, eps=0.01)
        self.roll, self.tilt = Spring(0.0, 0.26, 0.85, eps=0.004), Spring(0.0, 0.26, 0.85, eps=0.004)
        self.bend, self.elbow, self.touch = Spring(0.0, 0.25, eps=0.01), (2.0, 1.5), None
        # no two fingers of a real hand move at the same moment
        self.fingers = [Spring(0.2, t, 0.80, eps=0.01) for t in (0.24, 0.18, 0.205, 0.235, 0.27)]

    def pose(self, p: tuple | None, elbow: tuple | None = None, touch: tuple | None = None) -> None:
        """p: x, y, turn, fingers, spread, and if wanted roll and tilt. touch: her first finger is exactly there (face_bones.arm)."""
        if p is None:
            self.out.target, self.x.target, self.y.target = 0.0, 0.5, 0.1
            self.touch = None
            for s in self.fingers:
                s.target = 0.35
            return
        self.bend.target, self.elbow = float(elbow is not None), elbow or self.elbow
        x, y, turn, fingers, spread, roll, tilt = (*p, 0.0, 0.0)[:7]
        if self.out.value < 0.03:                                  # it starts inside her, already on the right side
            self.x.jump(x * 0.35)
            self.y.jump(y * 0.35)
            for s, v in ((self.turn, turn), (self.roll, roll), (self.tilt, tilt), (self.bend, self.bend.target)):
                s.jump(v)
        self.touch = touch
        for s, v in zip((self.out, self.x, self.y, self.turn, self.spread, self.roll, self.tilt, *self.fingers), (1.0, x, y, turn, spread, roll, tilt, *fingers)):
            s.target = v

    @property
    def shown(self) -> bool:
        return self.out.value >= 0.03

    def at(self, x: float, y: float) -> None:
        """Her hand is at work: it is where the work is, now."""
        self.x.jump(x)
        self.y.jump(y)

    def step(self, dt: float) -> bool:
        moved = False
        for s in (self.out, self.x, self.y, self.turn, self.spread, self.roll, self.tilt, self.bend, *self.fingers):
            moved = s.step(dt) or moved
        return moved or self.touch is not None

    def cones(self, now: float) -> list:
        out = self.out.value
        if out < 0.03:
            return []
        # never quite still, and the wrist trails a little behind the arm
        live = math.sin(now * 1.7 + self.side)
        turn = self.turn.value + 0.025 * live - clamp(self.x.speed * 0.030, -0.35, 0.35)
        fingers = [s.value + 0.018 * math.sin(now * 2.3 + i * 0.9) for i, s in enumerate(self.fingers)]
        y = self.y.value + (0 if self.touch else 0.015 * live)
        return face_bones.arm(self.side, self.x.value, y, turn, fingers, self.spread.value, SIZE, out, self.roll.value, self.tilt.value, self.elbow, self.bend.value, self.touch)


class Limbs:
    def __init__(self, parent, scale: float = 2.0):
        self.parent, self.doing = parent, None                      # doing: {side: pose} while her hands really work (face_reach.py)
        self.room = {1: 6.0, -1: 6.0}                              # how far she can reach to each side, in her radii
        self.held = 1.35, 1.35                                     # how large the thing in her hands is, in her radii
        self.now_doing: list[tuple[str, float]] = []               # hands: one at a time, in order
        self.steps: list[tuple] = []
        self.way, self.swap, self.still = (0.8, 0.6), False, False
        self.right, self.left = Hand(1), Hand(-1)
        self.thing = Q.CALayer.layer()
        self.thing.setOpacity_(0.0)
        self.thing.setContentsGravity_("resizeAspect")
        self.flesh, self.tool, self.paint = Flesh(scale), [], (1.0, 1.0, 1.0)      # tool: what lies in her hand (face_bones.brush)
        self.flesh.layer.setZPosition_(4)
        parent.addSublayer_(self.flesh.layer)
        self.thing.setZPosition_(3.5)                             # her hands lie over its edges
        parent.addSublayer_(self.thing)

    def make_up(self, raw, times: int, now: float) -> bool:
        """Play moves of her own, once or over and over."""
        self.steps = steps_of(raw)
        if not self.steps:
            return False
        LASTS["custom"] = min(30.0, sum(s[0] for s in self.steps) * max(1, min(20, times))) + 0.25
        self.now_doing = [("custom", now)]
        return True

    def _own(self, t: float, side: int) -> tuple | None:
        t %= sum(s[0] for s in self.steps)
        for secs, right, left in self.steps:
            if t < secs:
                break
            t -= secs
        return right if side == 1 else left

    def ask(self, kind: str, now: float, way: tuple | None = None, picture=None) -> bool:
        """True if this is something for the hands."""
        if kind == "rest":
            self.now_doing = []
            return True
        if kind not in LASTS:
            return False
        if way and math.hypot(*way) > 1:
            d = math.hypot(*way)
            self.way = (way[0] / d, way[1] / d)
        if kind == "hold" and picture is not None:
            picture, w, h = picture if isinstance(picture, tuple) else (picture, 1.0, 1.0)
            k = min(4.2 / w, 2.6 / h) if w / h > 1.2 or h / w > 1.2 else 1.9 / max(w, h)
            self.held = w * k, h * k
            self.thing.setContents_(picture)
        start = self.now_doing[-1][1] + LASTS[self.now_doing[-1][0]] - 0.25 if self.now_doing else now
        self.now_doing = (self.now_doing + [(kind, max(now, start))])[-8:]
        return True

    def busy(self) -> bool:
        return bool(self.doing or self.now_doing or self.right.out.value or self.left.out.value)

    def step(self, dt: float, now: float, r: float, level: float, speaking: bool, tones: list) -> bool:
        if not self.busy():
            return False
        while self.now_doing and now > self.now_doing[0][1] + LASTS[self.now_doing[0][0]]:
            self.now_doing.pop(0)
        kind, t0 = self.now_doing[0] if self.now_doing and now >= self.now_doing[0][1] else (None, now)
        t = 0.6 if self.still else now - t0                        # Reduce Motion: the pose without the waving
        moved = False
        for h in (self.right, self.left):
            side = -h.side if self.swap and kind != "point" else h.side
            if self.doing:
                pose, touch = self.doing.get(h.side, (None, None))
                h.pose(pose, None, touch)
                if pose:
                    h.at(*pose[:2])
            elif kind == "reach":
                e = 0.5 - 0.5 * math.cos(clamp(t / 0.9) * math.pi)
                h.pose((1.2 + (self.room[h.side] - 1.2) * e, 0.10 * math.sin(t * 5), 1.35, OPEN, 0.7))
            else:
                pose = (self._own(t, side) if kind == "custom" else limb(kind, t, side, self.way)) if kind else None
                if kind == "hold" and pose:                        # at the two sides of it, however wide it is
                    pose = (self.held[0] / 2 + 0.30, 1.30 + self.held[1] / 2 + pose[1] - 1.95, *pose[2:])
                if pose and len(pose) < 6:
                    pose = (*pose, *LEAN.get(kind, (0.0, 0.0)))
                h.pose(pose, (max(2.25, self.held[0] / 2 + 1.3), 2.0) if kind == "hold" else ELBOW.get(kind))
            moved = h.step(dt) or moved
        if moved or self.tool:
            cones = self.right.cones(now) + self.left.cones(now)
            self.flesh.draw(cones + (self.tool if cones else []), r, tones, self.paint)
        held = min(self.right.out.value, self.left.out.value) if kind == "hold" and self.thing.contents() is not None else 0.0
        self.thing.setOpacity_(approach(self.thing.opacity(), clamp(held), 14, dt))
        self.thing.setBounds_(((0, 0), (r * self.held[0], r * self.held[1])))
        self.thing.setPosition_((0, r * (1.30 + self.held[1] / 2)))
        return True
