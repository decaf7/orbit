"""Checks a click before it goes out: a place on the screen counts only while the screen is still what Claude saw when choosing it."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

OLD = 90.0              # seconds: a picture this old is no reason to click anywhere, however alike it looks
AGAIN = 20.0            # seconds: a film or a game never stands still, so the second try at the same place, from a new picture, goes through
NEAR = 60
HERS, SPOT = 15.0, 12   # seconds and points: just after her own click there, the look may have changed (a month, a cursor, a line), the name may not
PART, WIDE = (45, 16), (110, 60)        # what is compared around the place; more of it when another window came to the front


@dataclass
class Look:
    pic: object                                             # the picture in the size in which places are given
    pid: int = 0
    window: tuple | None = None                             # where its front window was
    names: list[tuple[tuple, str]] = field(default_factory=list)      # (frame in the picture, words on it), the small ones first
    t: float = field(default_factory=time.monotonic)
    own: bool = False                                       # a picture of Orbit's own screen says nothing about the user's, and the other way round
    board: float = 0.0                                      # when a game last showed its board (ability_tools._turn)
    off: list[tuple] = field(default_factory=list)           # frames of the buttons that were grey then: typing may switch them on

    def names_at(self, x: float, y: float) -> list[str]:
        """What was read at this place, the smallest first: the word on a button, then the button itself."""
        return [n for (l, t, w, h), n in self.names if l <= x <= l + w and t <= y <= t + h][:4]

    def was_off(self, x: float, y: float) -> bool:
        return any(l <= x <= l + w and t <= y <= t + h for l, t, w, h in self.off)


def names_of(items, to_shot) -> list[tuple[tuple, str]]:
    """The controls of a look, as places in the picture."""
    out = []
    for it in items:
        if it.visible and it.label and it.frame[2] and it.frame[3]:
            (l, t), (r, b) = to_shot(it.frame[0], it.frame[1]), to_shot(it.frame[0] + it.frame[2], it.frame[1] + it.frame[3])
            out.append(((l, t, r - l, b - t), it.label))
    return sorted(out, key=lambda x: x[0][2] * x[0][3])


def same_name(a: str, b: str) -> bool:
    """The same control? A clock, a counter or a longer spelling is; "Delete" where "Reply" was is not."""
    a, b = (" ".join(re.sub(r"[\d٠-٩:.,%]+|[^\w\s]", " ", s.casefold()).split()) for s in (a, b))
    return not a or not b or a in b or b in a or len(a) > 40 and a[:40] == b[:40]        # long names are cut in a list


def differs(was, now, x: float, y: float, wide: bool = False) -> bool:
    """Do the pixels around the place look different?"""
    import numpy as np
    dx, dy = WIDE if wide else PART
    w, h = now.size
    box = (max(0, int(x) - dx), max(0, int(y) - dy), min(w, int(x) + dx), min(h, int(y) + dy))
    if was.size != now.size or box[2] <= box[0] or box[3] <= box[1]:
        return was.size != now.size
    a, b = (np.asarray(im.crop(box).convert("L"), dtype="int16") for im in (was, now))
    ink = max(float((abs(im - np.median(im)) > 40).mean()) for im in (a, b))       # how much of the place is writing or drawing at all
    return float((abs(a - b) > 40).mean()) > min(0.18, max(0.02, 0.5 * ink))        # words are thin: other words change little of the place
