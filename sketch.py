"""Lines for the pencil: smooth curves, SVG paths and hatching, as plain points in screenshot pixels."""
from __future__ import annotations

import math
import re

_TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
NEEDS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}
_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_ARC = re.compile(rf"({_NUM})[\s,]*({_NUM})[\s,]*({_NUM})[\s,]+([01])[\s,]*([01])[\s,]*({_NUM})[\s,]*({_NUM})")      # the two flags may be glued to what follows
MOST = 20_000   # points in one shape


NEED = {"circle": ("x", "y", "radius"), "path": (), **{k: ("x", "y", "x2", "y2") for k in ("ellipse", "rectangle", "triangle", "diamond", "line", "arrow")}}
SAME = {"rect": "rectangle", "oval": "ellipse", "polygon": "path", "curve": "path", "polyline": "path"}


def plain_shape(s: dict) -> dict:
    """One way to say where a shape is, whatever way was used (middle and radius, corner and size, x1 y1). What is missing is
    an error, or the shape would land in the corner and spoil the picture."""
    named = s.get("type") or s.get("shape") or ("path" if s.get("points") or s.get("d") else None)
    s = {**s, "type": SAME.get(named, named)}
    if s["type"] in ("triangle", "diamond", "line", "rectangle") and (s.get("points") or "x3" in s):      # its corners were given
        corners = s.get("points") or [[s[f"x{i}"], s[f"y{i}"]] for i in (1, 2, 3, 4) if f"x{i}" in s and f"y{i}" in s]
        s.update(points=[*corners, corners[0]] if s["type"] != "line" else corners, smooth=False, type="path")
    kind = s["type"]
    if kind not in NEED:
        raise ValueError(f"unknown shape {kind!r}; there are: {', '.join(NEED)}")
    if kind == "path":
        if not s.get("points") and not s.get("d"):
            raise ValueError("a path needs points or d")
        return s
    if "x1" in s and "y1" in s:
        s["x"], s["y"] = s["x1"], s["y1"]
    cx, cy = s.get("cx", s.get("x")), s.get("cy", s.get("y"))
    if kind == "circle":
        s["x"], s["y"] = cx, cy
        s["radius"] = s.get("radius", s.get("r"))
        if s["radius"] is None and None not in (cx, cy, s.get("x2"), s.get("y2")):
            s["x"], s["y"] = (cx + s["x2"]) / 2, (cy + s["y2"]) / 2
            s["radius"] = min(abs(s["x2"] - cx), abs(s["y2"] - cy)) / 2
    elif s.get("x2") is None or s.get("y2") is None:
        rx, ry = s.get("rx", s.get("radius", s.get("r"))), s.get("ry", s.get("radius", s.get("r")))
        w, h = s.get("w", s.get("width")), s.get("h", s.get("height"))
        if kind == "ellipse" and None not in (cx, cy, rx, ry):
            s.update(x=cx - rx, y=cy - ry, x2=cx + rx, y2=cy + ry)
        elif None not in (s.get("x"), s.get("y"), w, h):
            s.update(x2=s["x"] + w, y2=s["y"] + h)
    if lost := [k for k in NEED[kind] if s.get(k) is None]:
        raise ValueError(f"a {kind} needs {', '.join(NEED[kind])}; missing: {', '.join(lost)}")
    return s


def smooth(pts: list, closed: bool = False, gap: float = 4.0) -> list[list[float]]:
    """A soft curve through every point (Catmull-Rom), so a few well placed points look drawn and not cut."""
    pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
    if closed and len(pts) > 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    if n < 3:
        return [list(p) for p in pts]
    at = (lambda i: pts[i % n]) if closed else (lambda i: pts[min(max(i, 0), n - 1)])
    out = [list(pts[0])]
    for i in range(n if closed else n - 1):
        a, b, c, d = at(i - 1), at(i), at(i + 1), at(i + 2)
        steps = min(max(2, int(math.dist(b, c) / gap)), 200)
        for k in range(1, steps + 1):
            t = k / steps
            out.append([0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                               + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in (0, 1)])
    return out


def _bezier(ctrl: list, gap: float = 4.0) -> list[list[float]]:
    steps = min(max(4, int(sum(math.dist(a, b) for a, b in zip(ctrl, ctrl[1:])) / gap)), 300)
    out = []
    for k in range(1, steps + 1):
        t, row = k / steps, ctrl
        while len(row) > 1:
            row = [[a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] for a, b in zip(row, row[1:])]
        out.append(row[0])
    return out


def _arc(a: list, b: list, rx: float, ry: float, turn: float, large: bool, sweep: bool, gap: float = 4.0) -> list[list[float]]:
    """A piece of an ellipse from a to b, as SVG means it."""
    rx, ry = abs(rx), abs(ry)
    if a == b or not rx or not ry:
        return [list(b)]
    f = math.radians(turn); c, s = math.cos(f), math.sin(f)
    dx, dy = (a[0] - b[0]) / 2, (a[1] - b[1]) / 2
    u, v = c * dx + s * dy, -s * dx + c * dy
    big = (u / rx) ** 2 + (v / ry) ** 2
    if big > 1:                                 # too small to reach: it grows until it does
        rx, ry = rx * math.sqrt(big), ry * math.sqrt(big)
    k = math.sqrt(max(0.0, (rx * ry) ** 2 / ((rx * v) ** 2 + (ry * u) ** 2) - 1)) * (-1 if large == sweep else 1)
    cu, cv = k * rx * v / ry, -k * ry * u / rx
    mx, my = c * cu - s * cv + (a[0] + b[0]) / 2, s * cu + c * cv + (a[1] + b[1]) / 2
    t0, t1 = math.atan2((v - cv) / ry, (u - cu) / rx), math.atan2((-v - cv) / ry, (-u - cu) / rx)
    way = (t1 - t0) % (2 * math.pi) - (0 if sweep else 2 * math.pi)
    n = min(max(6, int(abs(way) * max(rx, ry) / gap)), 300)
    out = [[mx + c * rx * math.cos(t) - s * ry * math.sin(t), my + s * rx * math.cos(t) + c * ry * math.sin(t)] for t in (t0 + way * i / n for i in range(1, n))]
    return [*out, list(b)]


def svg_path(d: str, x: float = 0, y: float = 0, scale: float = 1) -> list[list[list[float]]]:
    """The strokes of an SVG path (M L H V C S Q T A Z, big and small letters), scaled first and then moved by x, y."""
    d = re.sub(r"[aA][^a-zA-Z]*", lambda m: m[0][0] + _ARC.sub(r"\1 \2 \3 \4 \5 \6 \7 ", m[0][1:]), d)
    toks = _TOKEN.findall(d)
    i, cmd, at, start, ctrl, last = 0, "", [0.0, 0.0], [0.0, 0.0], None, ""
    strokes: list[list[list[float]]] = []
    while i < len(toks):
        if toks[i].isalpha():
            cmd, i = toks[i], i + 1
            if cmd.upper() == "Z":
                if strokes:
                    strokes[-1].append(list(start))
                at, last = list(start), "Z"
                continue
        kind = cmd.upper()
        if kind not in NEEDS:
            raise ValueError(f"path letter {cmd or toks[i]!r} is not known here; use M L H V C S Q T A Z")
        raw = toks[i:i + NEEDS[kind]]
        if len(raw) < NEEDS[kind] or any(t.isalpha() for t in raw):
            raise ValueError(f"path letter {cmd!r} needs {NEEDS[kind]} numbers")
        i += NEEDS[kind]
        n, rel = [float(t) for t in raw], cmd.islower()
        if kind == "A":
            to = [n[5] + (at[0] if rel else 0), n[6] + (at[1] if rel else 0)]
            if not strokes or last == "Z":
                strokes.append([list(at)])
            strokes[-1] += _arc(at, to, n[0], n[1], n[2], bool(n[3]), bool(n[4]), 4.0 / max(scale, 0.01))
            at, last = to, "A"
            if sum(map(len, strokes)) > MOST:
                raise ValueError("this path has too many points; split it up")
            continue
        if kind == "H":
            p = [[n[0] + (at[0] if rel else 0), at[1]]]
        elif kind == "V":
            p = [[at[0], n[0] + (at[1] if rel else 0)]]
        else:
            p = [[n[k] + (at[0] if rel else 0), n[k + 1] + (at[1] if rel else 0)] for k in range(0, len(n), 2)]
        if kind == "M":
            strokes.append([p[0]])
            start, cmd = list(p[0]), "l" if rel else "L"
        else:
            if not strokes or last == "Z":
                strokes.append([list(at)])
            if kind in "ST":        # the handle mirrors the one before
                same = last in ("CS" if kind == "S" else "QT")
                p.insert(0, [2 * at[0] - ctrl[0], 2 * at[1] - ctrl[1]] if same and ctrl else list(at))
            if len(p) > 1:
                strokes[-1] += _bezier([list(at), *p], 4.0 / max(scale, 0.01))
                ctrl = p[-2]
            else:
                strokes[-1].append(p[0])
        at, last = list(p[-1]), kind
        if sum(map(len, strokes)) > MOST:
            raise ValueError("this path has too many points; split it up")
    return [[[x + a * scale, y + b * scale] for a, b in s] for s in strokes if len(s) > 1]


def hatch(poly: list, gap: float = 8.0, angle: float = 45.0) -> list[list[list[float]]]:
    """Parallel shading lines inside a closed outline, there and back like a hand does it."""
    r = math.radians(angle)
    c, s = math.cos(r), math.sin(r)
    turned = [[p[0] * c + p[1] * s, -p[0] * s + p[1] * c] for p in poly]
    lo, hi = min(p[1] for p in turned), max(p[1] for p in turned)
    out, v = [], lo + gap / 2
    while v < hi:
        xs = sorted(a[0] + (v - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                    for a, b in zip(turned, turned[1:] + turned[:1]) if (a[1] <= v < b[1]) or (b[1] <= v < a[1]))
        for l, h in zip(xs[::2], xs[1::2]):
            if h - l > 1:
                line = [[l * c - v * s, l * s + v * c], [h * c - v * s, h * s + v * c]]
                out.append(line[::-1] if len(out) % 2 else line)
        v += gap
    return out
