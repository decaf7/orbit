"""Motion for her face: springs that can be redirected at any moment, and small easing helpers.

Pure maths, no drawing and no clock of its own: every step gets its dt from the caller, so the same
code runs on the display link and, frame by frame, in the tests.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass


@dataclass(slots=True)
class Spring:
    """One value that moves to `target`. A new target keeps the current position AND speed, so nothing
    ever jumps or stops dead. response = seconds it roughly takes, damping 1 = no overshoot."""

    value: float = 0.0
    response: float = 0.35
    damping: float = 1.0
    target: float = 0.0
    speed: float = 0.0
    eps: float = 0.01      # closer than this (and as slow) counts as arrived

    def __post_init__(self) -> None:
        self.target = self.value

    def jump(self, v: float) -> None:
        self.value = self.target = v
        self.speed = 0.0

    def moving(self) -> bool:
        return self.value != self.target or self.speed != 0.0

    def step(self, dt: float) -> bool:
        """Exact solution of the spring, so a late frame can never make it explode. True while moving."""
        if not self.moving():
            return False
        w = 2 * math.pi / max(0.01, self.response)
        x, v = self.value - self.target, self.speed
        if self.damping >= 1:
            e, c = math.exp(-w * dt), v + w * x
            x, v = (x + c * dt) * e, (v - w * c * dt) * e
        else:
            wd = w * math.sqrt(1 - self.damping ** 2)
            e, s, c = math.exp(-self.damping * w * dt), math.sin(wd * dt), math.cos(wd * dt)
            b = (v + self.damping * w * x) / wd
            x, v = e * (x * c + b * s), e * (v * c - (self.damping * w * v + w * w * x) / wd * s)
        self.value, self.speed = self.target + x, v
        if abs(x) < self.eps and abs(v) < self.eps * 12:
            self.value, self.speed = self.target, 0.0
        return self.moving()


def approach(cur: float, target: float, rate: float, dt: float) -> float:
    return cur + (target - cur) * (1 - math.exp(-rate * dt))


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def smooth(p: float) -> float:
    p = clamp(p)
    return p * p * (3 - 2 * p)


def ease_out(p: float) -> float:
    return 1 - (1 - clamp(p)) ** 4


STRONG_RTL = re.compile(r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]")
STRONG = re.compile(r"[A-Za-z\u00c0-\u024f\u0370-\u052f\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]")


def is_rtl(text: str) -> bool:
    """Which way a sentence runs. Words vote, not letters, so a long app name inside an Arabic sentence
    ('افتح Safari') does not flip it. A tie goes to the first word."""
    words = [bool(STRONG_RTL.search(w)) for w in text.split() if STRONG.search(w)]
    if not words:
        return False
    rtl = sum(words)
    return words[0] if rtl * 2 == len(words) else rtl * 2 > len(words)


class Glide(Spring):
    """A spring that also sets off gently: what it chases moves to the target first, within ~50 ms.
    A plain spring starts with its full pull, which on a long way reads as a kick."""

    def __init__(self, value: float, response: float = 0.4, lead: float = 20.0, eps: float = 0.01):
        super().__init__(value, response, eps=eps)
        self.aim, self.lead = float(value), lead

    def jump(self, value: float) -> None:
        super().jump(value)
        self.aim = float(value)

    def moving(self) -> bool:
        return super().moving() or abs(self.aim - self.target) > self.eps

    def step(self, dt: float) -> bool:
        goal = self.target
        self.aim += (goal - self.aim) * (1 - math.exp(-self.lead * dt))
        if abs(goal - self.aim) < self.eps:
            self.aim = goal
        self.target = self.aim
        super().step(dt)
        self.target = goal
        return self.moving()
