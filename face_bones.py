"""The bones of her arms and hands: from a few numbers (where, which way, how far each finger is out) to round cones in space."""

from __future__ import annotations

import math

from face_motion import clamp

# where it starts (x, y), how long, how thick; first finger to little finger, thumb side is negative x, fingers point up (negative y)
FINGERS = ((-0.345, -0.28, 0.72, 0.158), (-0.115, -0.34, 0.80, 0.164), (0.125, -0.32, 0.75, 0.158), (0.350, -0.22, 0.60, 0.142))
BONES = (0.44, 0.31, 0.25)
CURL = (1.42, 1.72, 1.05)         # how far each joint bends in a fist


def _turned(v, turn: float, roll: float, tilt: float):
    """A point of the hand, rolled round its own long axis, tilted towards the user, then turned in the picture."""
    x, y, z = v
    c, s = math.cos(roll), math.sin(roll)
    x, z = x * c + z * s, -x * s + z * c
    c, s = math.cos(tilt), math.sin(tilt)
    y, z = y * c + z * s, -y * s + z * c
    c, s = math.cos(turn), math.sin(turn)
    return x * c - y * s, x * s + y * c, z


def hand(fingers, spread: float) -> list:
    """The cones of a hand on its own: (a, ra, b, rb, part)."""
    out = []
    wrist = (0.0, 0.50, 0.0)
    for (x, y, _, w) in FINGERS:
        out.append(((x * 0.42, 0.40, -0.01), 0.165, (x * 0.98, y + 0.04, 0.0), w + 0.035, 1))
    out.append((wrist, 0.160, (0.0, 0.20, 0.0), 0.20, 1))
    out.append(((-0.13, 0.32, 0.04), 0.150, (-0.27, 0.04, 0.07), 0.125, 1))                 # the ball of the thumb
    for i, ((x, y, long, w), out_) in enumerate(zip(FINGERS, fingers[1:])):
        shut = clamp(1.0 - out_, 0.0, 1.0)
        side = (i - 1.5) * (0.19 * spread + 0.035) * (1 - 0.8 * shut)
        long *= max(1.0, out_)
        p, bend, r = (x, y, 0.0), 0.06 * (1 - shut), w
        for j, (share, most) in enumerate(zip(BONES, CURL)):
            bend += most * shut * (1.0 if j else 0.95) + 0.05 * (1 - shut)
            n = long * share
            q = (p[0] + math.sin(side) * n * math.cos(bend), p[1] - math.cos(side) * n * math.cos(bend), p[2] + math.sin(bend) * n)
            out.append((p, r, q, r * (0.97 if j < 2 else 0.90), 2 + i))
            p, r = q, r * (0.97 if j < 2 else 0.90)
    e = clamp(fingers[0], 0.0, 1.15)
    a = (-0.27, 0.06, 0.07)
    mix = lambda u, v: u + (v - u) * clamp(e)
    d1, d2 = (mix(0.10, -0.74), mix(-0.62, -0.60), mix(0.72, 0.16)), (mix(0.86, -0.50), mix(-0.30, -0.85), mix(0.30, 0.06))
    for d, n, r1, r2 in ((d1, 0.36, 0.165, 0.155), (d2, 0.27 * max(1.0, e), 0.155, 0.138)):
        m = math.sqrt(sum(v * v for v in d))
        b = tuple(u + v / m * n for u, v in zip(a, d))
        out.append((a, r1, b, r2, 6))
        a = b
    return out


def brush(tip: tuple, to: tuple) -> list:
    """Her paint brush, from its tip along a direction: hair, metal, wood."""
    m = math.sqrt(sum(v * v for v in to))
    at = lambda n: tuple(p + v / m * n for p, v in zip(tip, to))
    rows = ((0.0, 0.012, 0.10, 0.052, 22), (0.10, 0.052, 0.22, 0.050, 22), (0.22, 0.054, 0.40, 0.050, 21), (0.40, 0.050, 0.72, 0.062, 20), (0.72, 0.062, 1.75, 0.022, 20))
    return [(*at(a), ra, *at(b), rb, 0, part, 0.0, 0.0) for a, ra, b, rb, part in rows]


def arm(side: int, x: float, y: float, turn: float, fingers, spread: float, size: float, out: float, roll: float = 0.0, tilt: float = 0.0,
        elbow: tuple | None = None, bend: float = 0.0, touch: tuple | None = None) -> list:
    """One arm from her side to its fingertips. x is counted outwards on this side. touch: where the end of the first finger is
    (x, y, z; x as on the screen), exactly, instead of the middle of the hand at x, y."""
    k, number = size * (0.25 + 0.75 * clamp(out, 0, 1.1)), 0 if side == 1 else 1
    own, z = hand(fingers, spread), 0.28
    if touch:
        a, b, c = _turned(next(q[2] for q in reversed(own) if q[4] == 2), turn, roll, tilt)
        x, y, z = touch[0] * side - a * k, touch[1] - b * k, touch[2] - c * k
    else:                                                         # a hand before her face lies in front of it
        for q in own:
            a, b, c = _turned(q[2], turn, roll, tilt)
            flat = (x + a * k) ** 2 + (y + b * k) ** 2
            if flat < 1.0:
                z = max(z, math.sqrt(1.0 - flat) + 0.10 + q[3] * k - c * k)

    def put(p):
        a, b, c = _turned(p, turn, roll, tilt)
        return (x + a * k) * side, y + b * k, z + c * k
    w = put((0.0, 0.52, 0.0))
    far = math.hypot(w[0], w[1]) or 1.0
    # it leaves her where a shoulder would be: on the side of the hand, a little towards it
    ax, ay = side * 0.62 * math.cos(math.asin(clamp(w[1] / max(far, 1.0), -0.85, 0.85))), clamp(w[1] / far, -0.85, 0.85) * 0.55 + 0.06
    s = (ax, ay, 0.05)
    lead = put((0.0, 0.52 + 0.85, 0.0))                           # the arm comes into the hand from behind it
    m = (lead[0], lead[1], (s[2] + w[2]) / 2 - 0.05)
    if bend and elbow:
        m = tuple(u + (v - u) * bend for u, v in zip(m, (elbow[0] * side, elbow[1], max(0.15, z * 0.6))))
    n, line = 12, []
    for i in range(n + 1):
        u = i / n
        line.append(tuple((1 - u) ** 2 * a + 2 * u * (1 - u) * b + u * u * c for a, b, c in zip(s, m, w)))
    ways = [0.0]
    for a, b in zip(line, line[1:]):
        ways.append(ways[-1] + math.dist(a, b))
    length, first = ways[-1], {}
    cones = []
    for a, ra, b, rb, part in own:
        if part == 1:                                             # the palm goes on where the arm ends
            lane = length + (0.52 - a[1]) * k, length + (0.52 - b[1]) * k
        else:
            start = length + (0.52 - a[1]) * k if first.get(part) is None else first[part]
            first[part] = start + math.dist(a, b) * k
            lane = start, first[part]
        cones.append((*put(a), ra * k, *put(b), rb * k, number, part, *lane))
    thick = 0.165 * k
    for i in range(n):
        ra, rb = (thick + 0.135 * (1 - j / n) ** 2.2 * min(1.0, out) for j in (i, i + 1))
        cones.append((*line[i], ra, *line[i + 1], rb, number, 0, ways[i], ways[i + 1]))
    return cones
