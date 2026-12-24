"""A real brush on the see-through layer over his screen: strokes with changing width, bristles, grain and soft edges.

A stroke is painted whole on a second thread and then uncovered along its own path, so it seems to be drawn now and moves
smoothly however big it is. What is finished is laid together into one picture. The first half is plain numbers and is used by her tool too."""
from __future__ import annotations

import math
import queue
import re
import sys
import threading

import numpy as np

# The paint lies straight on what is on the screen: no canvas and no box behind it, and always the look of old oil, never a clean digital line.
KINDS = ("brush", "ink", "chalk", "soft")
NAMED = {"yellow": "ffc724", "red": "ff4f4d", "green": "3ddb7a", "blue": "4d9cff", "purple": "b37aff", "pink": "ff70b8", "white": "ffffff",
         "black": "141216", "orange": "ff8a2b", "brown": "8a5a35", "gold": "d9a441", "grey": "8d9099", "gray": "8d9099"}
MOST, POINTS = 240, 300          # strokes in one call (60 was too few for a real drawing); points sent for one stroke
SPEED, GAP, ALL = 1500.0, 0.05, 20.0   # points a second, the breath between two strokes, the longest a whole call may take
PIXELS = 4.0e6                   # one stroke never gets more than this
FADE = 0.35


# ---- from her words to strokes ----------------------------------------------------------------------------------------
def rgb(c) -> tuple[float, float, float]:
    h = NAMED.get(str(c).strip().lower(), str(c).strip().lstrip("#"))
    if re.fullmatch(r"[0-9a-fA-F]{3}", h):
        h = "".join(x * 2 for x in h)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError(f"colour {c!r}: use #rrggbb or {', '.join(NAMED)}")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _number(s: dict, key: str, usual: float, lo: float, hi: float) -> float:
    v = s.get(key, usual)
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = math.nan
    if not math.isfinite(v):
        raise ValueError(f"{key} must be a number, got {s.get(key)!r}")
    return min(max(v, lo), hi)


def curve(pts: np.ndarray, closed: bool = False) -> np.ndarray:
    """A soft line through every point; what else a point carries (its pressure) goes along."""
    keep = [0] + [i for i in range(1, len(pts)) if math.dist(pts[i, :2], pts[i - 1, :2]) > 1e-6]
    pts = pts[keep]
    if closed and len(pts) > 2 and math.dist(pts[0, :2], pts[-1, :2]) < 1e-6:
        pts = pts[:-1]
    n = len(pts)
    if n < 3:
        return pts
    get = (lambda i: pts[i % n]) if closed else (lambda i: pts[min(max(i, 0), n - 1)])
    out = [pts[:1]]
    for i in range(n if closed else n - 1):
        a, b, c, d = get(i - 1), get(i), get(i + 1), get(i + 2)
        t = np.linspace(0, 1, max(3, min(60, int(math.dist(b[:2], c[:2]) / 4))) + 1)[1:, None]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.concatenate(out)


def _along(p: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))])


def prepare(comp, strokes) -> list[dict]:
    """Strokes in screenshot pixels -> what the layer draws, in screen points: {pts: [[x, y, width]], rgb, opacity, kind}.
    Raises ValueError with a sentence she can act on."""
    import sketch
    if not isinstance(strokes, list):
        raise ValueError("strokes must be a list")
    k, out = comp.logical_w / comp.shot_w, []
    for i, s in enumerate(strokes, 1):
        try:
            if not isinstance(s, dict):
                raise ValueError("it must be an object with points or d")
            kind = str(s.get("kind", "brush"))
            if kind not in KINDS:
                raise ValueError(f"kind is one of {', '.join(KINDS)}")
            width = _number(s, "width", 14, 1, 300) * k
            look = {"rgb": rgb(s.get("color", "yellow")), "opacity": _number(s, "opacity", 1, 0.03, 1), "kind": kind}
            if s.get("d"):
                lines = [(np.array(l, float), False) for l in
                         sketch.svg_path(str(s["d"]), _number(s, "x", 0, -1e5, 1e5), _number(s, "y", 0, -1e5, 1e5), _number(s, "scale", 1, 0.01, 100))]
            else:
                raw = s.get("points")
                if not isinstance(raw, list) or not raw or any(not isinstance(p, (list, tuple)) or len(p) not in (2, 3) for p in raw):
                    raise ValueError("it needs points [[x, y], ...] (a third number is the pressure, 0 to 1) or d")
                if len({len(p) for p in raw}) > 1:
                    raise ValueError("give the pressure for every point of a stroke or for none")
                lines = [(np.array(raw, float), s.get("smooth", True) is not False)]
            for line, soft in lines:
                if not np.isfinite(line).all():
                    raise ValueError("a point is not a number")
                closed = bool(s.get("closed"))
                if closed and len(line) > 2 and not soft:
                    line = np.concatenate([line, line[:1]])
                line = curve(line, closed) if soft else line
                if len(line) == 1 or _along(line)[-1] < 0.5:             # one touch of the brush
                    line = np.concatenate([line[:1], line[:1]])
                    line[1, 0] += 0.6
                at = _along(line)
                if len(line) > POINTS:
                    want = np.linspace(0, at[-1], POINTS)
                    line = np.stack([np.interp(want, at, line[:, j]) for j in range(line.shape[1])], 1)
                    at = want
                t = at / at[-1]
                if line.shape[1] == 3:
                    press = 0.12 + 0.88 * np.clip(line[:, 2], 0, 1)
                elif s.get("taper", True) is False or closed or at[-1] < 3:
                    press = np.ones(len(line))
                else:                                                    # it lands, leans in and lifts off
                    ease = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
                    press = (0.4 + 0.6 * ease(t / 0.14)) * (0.15 + 0.85 * ease((1 - t) / 0.34))
                    if kind == "brush":                                  # a broad brush lifts off dry, not pointed
                        press = 0.45 + 0.55 * press
                    if kind == "soft":                                   # a small dab at the end of a cloud looks like a mistake
                        press = 0.8 + 0.2 * press
                xy = np.clip(line[:, :2] * k, (-200, -200), (comp.logical_w + 200, comp.logical_h + 200))
                out.append({**look, "pts": np.column_stack([xy, press * width]).round(1).tolist()})
        except (ValueError, TypeError) as e:
            raise ValueError(f"stroke {i}: {e}") from None
    if len(out) > MOST:
        raise ValueError(f"{len(out)} strokes are too many for one call; at most {MOST}, then call again with clear_first=false")
    return out


def timing(strokes: list[dict]) -> list[float]:
    """Seconds each stroke takes to appear: long ones move faster, and all of it fits into ALL."""
    secs = [min(max(_along(np.array(s["pts"], float))[-1] / SPEED, 0.1), 1.1) for s in strokes]
    return [x * min(1.0, (ALL - GAP * len(secs)) / sum(secs)) for x in secs] if secs else []


def rest(a, b) -> float:
    """The breath between two strokes: longer when her hand has further to go."""
    return GAP + min(0.22, math.hypot(b[0] - a[0], b[1] - a[1]) / 2600)


def lasts(strokes: list[dict], secs: list[float]) -> float:
    """How long all of it takes to appear."""
    return sum(secs) + sum(rest(a["pts"][-1], b["pts"][0]) for a, b in zip(strokes, strokes[1:]))


# ---- the brush ----------------------------------------------------------------------------------------------------------
def _soft_noise(rnd, n: int, cells: int) -> np.ndarray:
    return np.interp(np.linspace(0, cells, n), np.arange(cells + 1), rnd.random(cells + 1))


def _grain(h: int, w: int, scale: float) -> np.ndarray:
    """The paper: the same everywhere, so strokes over each other catch on the same spots."""
    from PIL import Image
    rnd = np.random.default_rng(5)
    a = rnd.random((256, 256), np.float32)
    a = 0.55 * a + 0.45 * np.asarray(Image.fromarray(rnd.random((96, 96), np.float32)).resize((256, 256), Image.BICUBIC))
    size = max(256, int(256 * scale))
    a = np.asarray(Image.fromarray(a).resize((size, size), Image.BICUBIC))
    return np.tile(a, (h // size + 1, w // size + 1))[:h, :w]


def _strands(rnd, across: int, along: int) -> np.ndarray:
    """What the bristles leave: fine from side to side, slow along the way. Rows run along the stroke. 0 to 1, evenly spread."""
    fine = rnd.random((along, across), np.float32)
    slow = np.stack([_soft_noise(rnd, across, max(3, across // 6)) for _ in range(along)]).astype(np.float32)
    own = rnd.random(across, np.float32)[None, :]                                # each hair carries its own load
    a = 0.30 * fine + 0.42 * own + 0.28 * slow
    return (np.argsort(np.argsort(a, axis=None)).reshape(a.shape) / (a.size - 1)).astype(np.float32)


def _look_up(tab: np.ndarray, row: np.ndarray, col: np.ndarray) -> np.ndarray:
    row, col = np.clip(row, 0, tab.shape[0] - 1.001), np.clip(col, 0, tab.shape[1] - 1.001)
    i, j = row.astype(np.int32), col.astype(np.int32)
    f, g = row - i, col - j
    f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g)
    return (tab[i, j] * (1 - g) + tab[i, j + 1] * g) * (1 - f) + (tab[i + 1, j] * (1 - g) + tab[i + 1, j + 1] * g) * f


# how each kind lays its paint: soft edge, ragged edge, how dry at the start and at the end, how much paper shows, how thick, how uneven the colour
LAY = {"brush": (0.10, 0.20, 0.05, 0.62, 0.55, 1.00, 0.36), "ink": (0.12, 0.15, -0.10, 0.42, 0.40, 0.30, 0.14),
       "chalk": (0.25, 0.22, 0.12, 0.40, 1.50, 0.35, 0.16), "soft": (1.00, 0.10, -0.05, 0.25, 0.80, 0.25, 0.14),
       "oil": (0.30, 0.16, -0.10, 0.35, 0.40, 0.60, 0.22), "blend": (0.60, 0.10, -0.20, 0.15, 0.30, 0.28, 0.09), "fine": (0.45, 0.05, -0.35, 0.00, 0.20, 0.10, 0.03)}   # the last three: artist.py


def paint(stroke: dict, scale: float = 2.0, seed: int = 0) -> tuple[np.ndarray, float, float, float]:
    """One stroke of old oil paint as a picture (premultiplied RGBA, first row on top, nothing at all around the paint), its top left
    corner and its pixels per point. First every pixel learns where under the brush it lies, then the paint is laid there."""
    p, kind = np.array(stroke["pts"], float), stroke["kind"]
    rnd = np.random.default_rng(seed)
    edge, ragged, dry0, dry1, tooth, thick, uneven = LAY[kind]
    pad = p[:, 2].max() * (0.75 if kind != "soft" else 0.9) + 2
    x0, y0 = np.floor(p[:, 0].min() - pad), np.floor(p[:, 1].min() - pad)
    wide, high = p[:, 0].max() + pad - x0, p[:, 1].max() + pad - y0
    scale = min(scale, math.sqrt(PIXELS / (wide * high)))
    W, H = max(2, math.ceil(wide * scale)), max(2, math.ceil(high * scale))
    q = np.column_stack([(p[:, 0] - x0) * scale, (p[:, 1] - y0) * scale, np.maximum(p[:, 2] * scale / 2, 0.8)])
    if kind == "soft":
        q[:, 2] *= 1.6
    at = _along(q)
    fine = np.linspace(0, at[-1], max(2, int(at[-1]) + 1))
    r = np.interp(fine, at, q[:, 2])
    beats = np.concatenate([[0.0], np.cumsum(np.diff(fine) / np.maximum(0.5, 0.14 * r[1:]))])
    spots = np.interp(np.arange(0, beats[-1] + 1e-9), beats, fine)          # closer together where the brush is thin
    X, Y, R = (np.interp(spots, at, q[:, j]) for j in range(3))
    ahead = np.maximum(1.0, R * 0.5)
    ex, ey = (np.interp(np.minimum(spots + ahead, at[-1]), at, q[:, j]) - np.interp(np.maximum(spots - ahead, 0), at, q[:, j]) for j in (0, 1))
    turn = np.arctan2(ey, ex)
    near, side, way = np.full((H, W), 9, np.float32), np.zeros((H, W), np.float32), np.zeros((H, W), np.float32)
    for x, y, r, a, s in zip(X, Y, R, turn, spots):
        reach = r + 1.5
        xa, xb, ya, yb = max(0, int(x - reach)), min(W, int(x + reach) + 2), max(0, int(y - reach)), min(H, int(y + reach) + 2)
        if xa >= xb or ya >= yb:
            continue
        dx = np.arange(xa, xb, dtype=np.float32)[None, :] - np.float32(x)
        dy = np.arange(ya, yb, dtype=np.float32)[:, None] - np.float32(y)
        d = np.sqrt(dx * dx + dy * dy) / np.float32(r)
        c, n = np.float32(math.cos(a)), np.float32(math.sin(a))
        won = d < near[ya:yb, xa:xb]
        near[ya:yb, xa:xb][won] = d[won]
        side[ya:yb, xa:xb][won] = ((dy * c - dx * n) / np.float32(r))[won]
        way[ya:yb, xa:xb][won] = (dx * c + dy * n + np.float32(s))[won]
    on = near < 1.0 + 1.5 / max(1.0, R.min())
    d, v, s = near[on], np.clip(side[on], -1, 1), way[on]
    big, length = float(R.max()), max(at[-1], 1.0)
    thin = np.float32(np.clip(big / scale / 4, 0.25, 1))                         # a hairline has no room for bristles
    across = int(np.clip(2 * big / scale / 1.5, 5, 110)) + 2
    along = int(np.clip(length / max(8 * scale, big * 1.6), 2, 60)) + 3
    hairs = _strands(rnd, across, along)
    col, row = (v * 0.5 + 0.5) * (across - 1), (s + big) / (length + 2 * big) * (along - 1)
    b = _look_up(hairs, row, col)
    paper = _grain(H, W, scale / 2)[on]
    rag = _look_up(rnd.random((max(4, int(length / (3 * scale)) + 4), 9), np.float32), (s + big) / (3 * scale), (v + 1) * 4)
    # the edge: hairs reach out unevenly, and lift off the paper one by one at both ends
    out = 1 - d - np.float32(ragged) * thin * (0.6 * rag + 0.4 * (1 - b))
    alpha = np.clip(out / np.float32(max(edge, 1.2 / big)), 0, 1)
    if kind == "soft":
        alpha = alpha * alpha * (3 - 2 * alpha)
    else:
        lift = _look_up(rnd.random((2, across), np.float32), (s > length / 2).astype(np.float32), col)
        over = np.maximum(-s, s - length) / big + np.float32(0.9 if length > 3 * big else 0.35) * lift      # a dab stays a dab
        alpha *= np.clip((0.95 - over) * 5, 0, 1)
    # the paint runs out: first the hairs with little on them, first on the low spots of the paper
    t = np.clip(s / length, 0, 1)
    long = np.float32(np.clip(length / (6 * big), 0.25, 1))
    dry = (dry0 + (dry1 - dry0) * long * t ** 1.8) * thin + 0.10 * (d > 0.8)
    cover = np.clip((b + np.float32(tooth) * (paper - 0.5) - dry) * (5 if kind != "soft" else 1.6) + (0.5 if kind != "soft" else 0.75), 0, 1)
    alpha *= cover if kind != "soft" else 0.35 + 0.65 * cover
    # thick paint: ridges between the hairs, a rim pushed to the sides, and a light from the top left
    rim = np.exp(-((np.abs(v) - 0.86) / 0.09) ** 2) * (0.35 + 0.65 * rag)
    high_ = np.zeros((H, W), np.float32)
    high_[on] = (0.75 * b + 0.45 * rim + 0.35 * paper) * alpha
    lit = np.zeros((H, W), np.float32)
    lit[1:-1, 1:-1] = (high_[2:, 1:-1] - high_[:-2, 1:-1]) * 0.75 + (high_[1:-1, 2:] - high_[1:-1, :-2]) * 0.65
    lit = np.clip(lit[on] * np.float32(thick * min(scale, 2.0) * 0.62), -0.30, 0.34) * thin
    # the colour was never quite mixed: lighter, darker and a little warmer hairs
    tone = 1 + np.float32(uneven) * (_look_up(_strands(rnd, across, along), row, col) - 0.55) + 0.10 * (paper - 0.5)
    base = np.array(stroke["rgb"], np.float32)
    base = base * 0.93 + np.array([0.045, 0.032, 0.012], np.float32)             # old varnish
    c3 = base[None, :] * tone[:, None]
    c3 = np.where(lit[:, None] > 0, c3 + (1 - c3) * lit[:, None], c3 * (1 + lit[:, None]))
    alpha = np.clip(alpha, 0, 1) * np.float32(stroke["opacity"])
    pic = np.zeros((H, W, 4), np.uint8)
    pic[on] = np.column_stack([np.clip(c3, 0, 1) * alpha[:, None], alpha]) * 255 + 0.5
    return pic, float(x0), float(y0), scale


# ---- on the layer -------------------------------------------------------------------------------------------------------
def _image(pic: np.ndarray):
    import Quartz as Q
    h, w = pic.shape[:2]
    data = Q.CFDataCreate(None, pic.tobytes(), pic.nbytes)
    return Q.CGImageCreate(w, h, 8, 32, w * 4, Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB), Q.kCGImageAlphaPremultipliedLast,
                           Q.CGDataProviderCreateWithCFData(data), None, False, Q.kCGRenderingIntentDefault)


class Stroke:
    def __init__(self, what: dict, secs: float, seed: int) -> None:
        self.what, self.secs, self.seed = what, secs, seed
        self.asked, self.made, self.failed = False, None, False       # made: (picture, x, y, width, height)
        self.layer = self.mask = self.t0 = None
        pts = np.array(what["pts"], float)
        self.at = _along(pts)
        self.xy = pts[:, :2]

    def where(self, e: float) -> tuple[float, float]:
        """The point of its line at e, 0 to 1."""
        d = e * self.at[-1]
        return float(np.interp(d, self.at, self.xy[:, 0])), float(np.interp(d, self.at, self.xy[:, 1]))


class Sheet:
    """One drawing: its strokes in order, and one picture of those that are finished."""
    AHEAD, TOGETHER = 4, 10                     # painted in advance; so many finished ones are laid together

    def __init__(self, area: tuple, scale: float) -> None:
        import Quartz as Q
        self.area, self.scale = area, min(scale, 2.0)
        self.layer, self.base = Q.CALayer.layer(), Q.CALayer.layer()
        self.layer.addSublayer_(self.base)
        self.wait: list[Stroke] = []
        self.now: Stroke | None = None
        self.done: list[Stroke] = []
        self.joining, self.joined, self.under = [], None, None
        self.lift = 0.0
        self.next_t, self.secs, self.ends, self.left = 0.0, 0.0, None, None
        self.fed = 0.0                                # artist.py: when the last strokes came
        self.open = False                             # she is still writing it: more strokes follow (live_brush.py)
        self.coming, self.last = 0, None              # writing that is still being prepared; where the brush was last

    def busy(self) -> bool:
        return bool(self.coming or self.wait or self.now or self.joining or self.open)


class Brushwork:
    def __init__(self) -> None:
        import Quartz as Q
        self.layer = Q.CALayer.layer()
        self.sheets: list[Sheet] = []
        self.jobs: queue.Queue = queue.Queue()
        self.hand: threading.Thread | None = None
        self.n = 0
        self.live: dict | None = None                    # the drawing that comes stroke by stroke: its sheet, its strokes so far, gone = wiped meanwhile
        self.tip: tuple | None = None                                  # where the brush is: x, y, colour, from right to left?

    def _sheet(self, area: tuple, scale: float) -> Sheet:
        sheet = next((s for s in self.sheets if s.left is None), None)
        if sheet is None:
            sheet = self._new(area, scale)
        return sheet

    def _hire(self) -> None:
        if self.hand is None or not self.hand.is_alive():
            self.hand = threading.Thread(target=self._work, daemon=True, name="brush")
            self.hand.start()

    def write(self, what: dict, now: float, seconds: float, clear: bool, area: tuple, scale: float) -> None:
        """Words in her handwriting. what: text, x, y, size, colors, font, wide (handwriting.write)."""
        if clear:
            self.clear(now)
        sheet = self._sheet(area, scale)
        sheet.coming += 1
        sheet.secs, sheet.ends = max(0.0, seconds), None

        def prepare_():
            try:
                import handwriting
                made = []
                for s in handwriting.write(what["text"], what["x"], what["y"], what["size"], what.get("colors"), what.get("font", "hand"), what.get("wide", 1e5), sheet.scale):
                    self.n += 1
                    st = Stroke({"pts": s["pts"], "rgb": s["rgb"], "kind": "pen", "rtl": handwriting.arabic(what["text"])}, s["secs"], self.n)
                    st.asked, st.made = True, (_image(s["pic"]), *s["at"])
                    made.append(st)
                if sheet.left is None:
                    sheet.wait.extend(made)
            finally:
                sheet.coming -= 1
        self.jobs.put(prepare_)
        self._hire()

    def picture(self, some: list, now: float, area: tuple, scale: float, first: bool = False, last: bool = False) -> None:
        """Strokes that artist.py has painted already, a handful together. They come while she is still painting the next ones."""
        if first:
            self.clear(now)
            self.canvas = self._new(area, scale)
            self.canvas.open = True
        sheet = getattr(self, "canvas", None)
        if sheet is None or sheet.left is not None:
            return                                       # wiped meanwhile
        sheet.fed = now
        for b in some:
            w, h = (int(v) for v in b["size"])
            st = Stroke({"pts": [[x, y, float(b["width"])] for l in b["lines"] for x, y in l], "lines": b["lines"], "rgb": b["rgb"], "kind": "oil", "fade": bool(b.get("fade"))}, float(b["secs"]), 0)
            st.asked = True

            def load(st=st, b=b, w=w, h=h):
                try:
                    with open(b["file"], "rb") as f:
                        raw = np.frombuffer(f.read(), np.uint8)
                    st.made = (_image(raw.reshape(h, w, 4)), *b["at"])
                except (OSError, ValueError):
                    st.failed = True
            self.jobs.put(load)
            sheet.wait.append(st)
        if last:
            sheet.open = False
        self._hire()

    def add(self, strokes: list, now: float, seconds: float, clear: bool | None, area: tuple, scale: float, live: str = "") -> None:
        """live: "first", then "more" for each stroke as she writes it, "drop" when he stops her. The whole drawing then comes once more
        without it: only what is missing is added. clear=None: it isn't known yet whether the old drawing goes."""
        good = []
        for s in strokes[:MOST]:
            p = np.array(s["pts"], float)
            if p.ndim != 2 or p.shape[1] != 3 or len(p) < 2 or not np.isfinite(p).all() or s["kind"] not in KINDS:
                raise ValueError("a stroke that can't be painted")
            good.append({"pts": s["pts"], "rgb": [float(c) for c in s["rgb"]][:3], "opacity": float(s["opacity"]), "kind": s["kind"]})
        l = self.live
        if live == "drop" or live == "first" and l:
            self._shut(now)
            if live == "drop":
                return
        if live == "more" and (not l or l["gone"]):
            return
        if not live and l:
            same = good[:len(l["strokes"])] == l["strokes"]
            self.live, l["sheet"].open = None, False
            if same and l["gone"]:
                return                                   # he had it wiped while she was still at it
            if same:
                if clear:
                    for s in self.sheets:
                        if s is not l["sheet"] and s.left is None:
                            s.left, s.wait = now, []
                good = good[len(l["strokes"]):]
                l["sheet"].secs, l["sheet"].ends = max(0.0, seconds), None
                clear = False
            elif l["fresh"]:
                l["sheet"].left, l["sheet"].wait = now, []
        if clear and live != "more":
            self.clear(now)
        if not good:
            return
        if live == "more":
            sheet = l["sheet"]
        elif not live and l and l["sheet"].left is None:
            sheet = l["sheet"]
        else:
            sheet = self._new(area, scale) if live and clear is None else self._sheet(area, scale)
        if live == "first":
            l = self.live = {"sheet": sheet, "strokes": [], "gone": False, "fresh": clear is not False}
        if live:
            l["strokes"] += good
            sheet.open, l["t"] = True, now
        for s, secs in zip(good, timing(good)):
            self.n += 1
            sheet.wait.append(Stroke(s, secs, self.n))
        sheet.secs, sheet.ends = max(0.0, seconds), None
        self._hire()

    def _new(self, area: tuple, scale: float) -> Sheet:
        sheet = Sheet(area, scale)
        self.sheets.append(sheet)
        self.layer.addSublayer_(sheet.layer)
        return sheet

    def _shut(self, now: float) -> None:
        """No more strokes of the drawing that was on its way."""
        if l := self.live:
            self.live, l["sheet"].open, l["sheet"].wait = None, False, []

    def clear(self, now: float) -> None:
        if self.live:
            self.live["gone"], self.live["sheet"].open = True, False
        for s in self.sheets:
            if s.left is None:
                s.left, s.wait = now, []

    def next_change(self) -> float | None:
        ends = [s.ends for s in self.sheets if s.ends is not None and s.left is None]
        return min(ends) if ends else None

    # the second thread: numbers and pictures only, never a layer
    def _work(self) -> None:
        while True:
            job = self.jobs.get()
            try:
                job()
            except Exception as e:                       # one bad stroke must not end the drawing
                print(f"[brush: {type(e).__name__} {e}]", file=sys.stderr, flush=True)

    def _paint(self, st: Stroke, scale: float) -> None:
        try:
            pic, x, y, k = paint(st.what, scale, st.seed)
            st.made = (_image(pic), x, y, pic.shape[1] / k, pic.shape[0] / k)
        except Exception:
            st.failed = True
            raise

    @staticmethod
    def _join(sheet: Sheet, some: list[Stroke]) -> None:
        import Quartz as Q
        ax, ay, w, h = sheet.area
        W, H = round(w * sheet.scale), round(h * sheet.scale)
        try:
            ctx = Q.CGBitmapContextCreate(None, W, H, 8, 0, Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB), Q.kCGImageAlphaPremultipliedLast)
            if sheet.under is not None:
                Q.CGContextDrawImage(ctx, ((0, 0), (W, H)), sheet.under)
            Q.CGContextScaleCTM(ctx, sheet.scale, sheet.scale)
            for st in some:
                img, x, y, sw, sh = st.made
                Q.CGContextDrawImage(ctx, ((x - ax, h - (y - ay) - sh), (sw, sh)), img)
            sheet.joined = Q.CGBitmapContextCreateImage(ctx)
        except Exception:
            sheet.joined = False                         # then they simply stay as they are
            raise

    def _begin(self, sheet: Sheet, st: Stroke, now: float, still: bool) -> None:
        import Quartz as Q
        img, x, y, w, h = st.made
        st.layer, st.t0 = Q.CALayer.layer(), now
        st.layer.setFrame_(((x, y), (w, h)))
        st.layer.setContents_(img)
        if still or st.what.get("fade"):                 # a hundred hairlines at once: they come up together, which costs nothing
            st.layer.setOpacity_(0.0)
        else:
            pts = st.what["pts"]
            path = Q.CGPathCreateMutable()
            for line in st.what.get("lines") or [pts]:
                for i, p in enumerate(line):
                    (Q.CGPathMoveToPoint if i == 0 else Q.CGPathAddLineToPoint)(path, None, p[0] - x, p[1] - y)
            st.mask = Q.CAShapeLayer.layer()
            st.mask.setFrame_(((0, 0), (w, h)))
            st.mask.setPath_(path)
            st.mask.setFillColor_(None)
            st.mask.setStrokeColor_(Q.CGColorCreateGenericRGB(0, 0, 0, 1))
            st.mask.setLineWidth_(max(p[2] for p in pts) * (1.9 if st.what["kind"] == "soft" else 1.35) + 4)
            st.mask.setLineCap_("round")
            st.mask.setLineJoin_("round")
            st.mask.setStrokeEnd_(0.0)
            st.layer.setMask_(st.mask)
        sheet.layer.addSublayer_(st.layer)

    def step(self, now: float, still: bool = False) -> bool:
        busy, self.tip = False, None
        if self.live and now - self.live["t"] > 25:         # the end of it never came
            self._shut(now)
        for sheet in self.sheets[:]:
            if sheet.open and sheet.fed and now - sheet.fed > 30:     # whoever painted it is gone
                sheet.open = False
            if sheet.left is None and sheet.ends is not None and now >= sheet.ends:
                self.clear(now)
            if sheet.left is not None:
                gone = (now - sheet.left) / FADE
                if gone >= 1:
                    sheet.layer.removeFromSuperlayer()
                    self.sheets.remove(sheet)
                else:
                    sheet.layer.setOpacity_(1 - gone)
                busy = True
                continue
            self._draw(sheet, now, still)
            if not sheet.busy() and sheet.secs and sheet.ends is None:
                sheet.ends = now + sheet.secs
            busy = busy or sheet.busy()
        return busy

    def _draw(self, sheet: Sheet, now: float, still: bool) -> None:
        for st in sheet.wait[:sheet.AHEAD]:
            if not st.asked:
                st.asked = True
                self.jobs.put(lambda st=st, k=sheet.scale: st in sheet.wait and self._paint(st, k))
        while sheet.wait and sheet.wait[0].failed:
            sheet.wait.pop(0)
        if st := sheet.now:
            p = (now - st.t0) / (0.2 if still else st.secs)
            if still:
                st.layer.setOpacity_(min(1.0, p))
            elif st.what.get("fade"):
                st.layer.setOpacity_(min(1.0, p))
                e = min(1.0, p)
                sheet.last = (*st.where(e), tuple(st.what["rgb"]))
                self.tip = (*sheet.last, False)
            else:
                e = min(1.0, 0.45 * p + 0.55 * p * p * (3 - 2 * p)) if p < 1 else 1.0
                st.mask.setStrokeEnd_(e)
                sheet.last = (*st.where(e), tuple(st.what["rgb"]))
                self.tip = (*sheet.last, st.what.get("rtl", False))
            if p >= 1:
                st.layer.setMask_(None)
                sheet.now, sheet.next_t = None, now + (0.0 if still else 0.02 if st.what.get("lines") else rest(sheet.last, sheet.wait[0].xy[0]) if sheet.wait else GAP)
                sheet.lift = now
                sheet.done.append(st)
        elif sheet.wait and sheet.wait[0].made and now >= sheet.next_t:
            sheet.now = sheet.wait.pop(0)
            self._begin(sheet, sheet.now, now, still)
            if not still:
                self.tip = (*sheet.now.xy[0].tolist(), tuple(sheet.now.what["rgb"]), sheet.now.what.get("rtl", False))
        elif sheet.wait and sheet.last and not still:                  # lifted, and on its way to the next stroke
            (x, y, rgb), (nx, ny) = sheet.last, sheet.wait[0].xy[0]
            e = min(1.0, max(0.0, (now - sheet.lift) / max(0.01, sheet.next_t - sheet.lift)))
            e = e * e * (3 - 2 * e)
            self.tip = x + (nx - x) * e, y + (ny - y) * e - 5 * math.sin(math.pi * e), tuple(sheet.wait[0].what["rgb"]), sheet.wait[0].what.get("rtl", False)
        elif sheet.open and sheet.last and not still:                   # she is thinking where the next one goes: the brush waits above the paper
            x, y, rgb = sheet.last
            self.tip = x, y - 5 * min(1.0, max(0.0, (now - sheet.lift) / 0.25)), rgb, False
        if sheet.joined is not None:
            if sheet.joined is not False:
                ax, ay, w, h = sheet.area
                sheet.base.setFrame_(((ax, ay), (w, h)))
                sheet.base.setContents_(sheet.joined)
                sheet.under = sheet.joined
                for st in sheet.joining:
                    st.layer.removeFromSuperlayer()
            sheet.joining, sheet.joined = [], None
        if not sheet.joining and sheet.done and (len(sheet.done) >= sheet.TOGETHER or not sheet.wait and not sheet.now and not sheet.open):
            sheet.joining, sheet.done = sheet.done, []
            self.jobs.put(lambda some=sheet.joining: self._join(sheet, some))
