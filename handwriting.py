"""Orbit's handwriting: words set in a pen font, each letter split along its own middle line into the strokes a hand would make, in the
order it would make them (Arabic from the right, dots after the word). face_brush.py lets them appear under her brush."""

from __future__ import annotations

import math

import numpy as np

FONTS = {"hand": ("BradleyHandITCTT-Bold", "Farah", 1.0), "elegant": ("SnellRoundhand-Bold", "DiwanThuluth", 1.12),
         "chalk": ("Chalkduster", "Waseem", 0.86), "neat": ("Noteworthy-Bold", "Waseem", 0.95)}
SUNSET = ((1.0, 0.60, 0.47), (0.86, 0.47, 0.90), (0.52, 0.60, 1.0))          # her own colours, from the first letter to the last
PACE, SHORTEST, LONGEST = 620.0, 0.07, 0.75         # points a second along a letter; seconds for one stroke
MOST_LETTERS, ALL = 220, 16.0


def arabic(text: str) -> bool:
    return any("\u0600" <= c <= "\u06ff" or "\ufb50" <= c <= "\ufefc" for c in text)


def _thin(a: np.ndarray) -> np.ndarray:
    """The middle line of a shape, one pixel wide (Zhang and Suen)."""
    a = np.pad(a.astype(np.uint8), 1)
    while True:
        gone = 0
        for first in (True, False):
            n = [a[:-2, 1:-1], a[:-2, 2:], a[1:-1, 2:], a[2:, 2:], a[2:, 1:-1], a[2:, :-2], a[1:-1, :-2], a[:-2, :-2]]
            many = sum(n)
            turns = sum((n[i] == 0) & (n[(i + 1) % 8] == 1) for i in range(8))
            if first:
                free = (n[0] * n[2] * n[4] == 0) & (n[2] * n[4] * n[6] == 0)
            else:
                free = (n[0] * n[2] * n[6] == 0) & (n[0] * n[4] * n[6] == 0)
            off = (a[1:-1, 1:-1] == 1) & (many >= 2) & (many <= 6) & (turns == 1) & free
            a[1:-1, 1:-1][off] = 0
            gone += int(off.sum())
        if not gone:
            return a[1:-1, 1:-1].astype(bool)


def _walk(line: np.ndarray, rtl: bool) -> list[np.ndarray]:
    """One letter's middle line as pen movements: from an open end, straight on at a crossing, until nothing is left."""
    left = set(map(tuple, np.argwhere(line)))
    around = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
    near = lambda p: [(p[0] + dy, p[1] + dx) for dy, dx in around if (p[0] + dy, p[1] + dx) in left]
    out, last = [], None
    while left:
        ends = [p for p in left if len(near(p)) <= 1] or list(left)
        if last is None:
            p = min(ends, key=lambda q: (-q[1] if rtl else q[1]) + 0.55 * q[0])
        else:
            p = min(ends, key=lambda q: math.hypot(q[0] - last[0], q[1] - last[1]))
        path = [p]
        left.discard(p)
        while True:
            q = near(path[-1])
            if not q:
                break
            back = path[max(0, len(path) - 7)]
            vy, vx = path[-1][0] - back[0], path[-1][1] - back[1]
            q = max(q, key=lambda c: (vy * (c[0] - path[-1][0]) + vx * (c[1] - path[-1][1])) / math.hypot(c[0] - path[-1][0], c[1] - path[-1][1]))
            for other in near(path[-1]):                # the pixels beside a step belong to it
                if other != q and max(abs(other[0] - q[0]), abs(other[1] - q[1])) <= 1 and len(near(other)) <= 2:
                    left.discard(other)
            left.discard(q)
            path.append(q)
        last = path[-1]
        out.append(np.array(path, float))
    return out


def _smooth(p: np.ndarray) -> np.ndarray:
    if len(p) < 5:
        return p
    q = np.pad(p, ((3, 3), (0, 0)), mode="edge")
    p2 = sum(q[i:len(q) - 6 + i] for i in range(7)) / 7
    p2[0], p2[-1] = p[0], p[-1]
    return p2


def _glyphs(text: str, size: float, font: str, wide: float):
    """[(path, x, baseline y, word number, line number)] in reading order, the width and the height. y goes down."""
    import CoreText as CT
    import Foundation as NS
    latin, arab, much = FONTS.get(font, FONTS["hand"])
    ar = arabic(text)
    f = CT.CTFontCreateWithName(arab if ar else latin, size * (1.15 if ar else much), None)
    rows, y, out, word = [], 0.0, [], 0
    for part in text.split("\n"):
        s = NS.NSAttributedString.alloc().initWithString_attributes_(part, {CT.kCTFontAttributeName: f})
        setter, at, n = CT.CTTypesetterCreateWithAttributedString(s), 0, s.length()
        while at < n:
            took = max(1, CT.CTTypesetterSuggestLineBreak(setter, at, wide))
            line = CT.CTTypesetterCreateLine(setter, (at, took))
            w, up, down, _ = CT.CTLineGetTypographicBounds(line, None, None, None)
            rows.append((line, w - CT.CTLineGetTrailingWhitespaceWidth(line), up, down, part))
            at += took
    full = max((r[1] for r in rows), default=0.0)
    for k, (line, w, up, down, part) in enumerate(rows):
        y += up
        off, some = (full - w if ar else 0.0), []
        for run in CT.CTLineGetGlyphRuns(line):
            n = CT.CTRunGetGlyphCount(run)
            own = CT.CTRunGetAttributes(run)[CT.kCTFontAttributeName]
            gs, ps, idx = (g(run, (0, n), None) for g in (CT.CTRunGetGlyphs, CT.CTRunGetPositions, CT.CTRunGetStringIndices))
            for g, p, i in zip(gs, ps, idx):
                path = CT.CTFontCreatePathForGlyph(own, g, None)
                if path is not None:
                    some.append((i, path, p.x + off, y - p.y))
        units = part.encode("utf-16-le")
        for i, path, x, base in sorted(some, key=lambda a: a[0]):
            before = units[:2 * i].decode("utf-16-le", "ignore")
            out.append((path, x, base, word + len(before.split()) - (0 if before[-1:].isspace() or not before else 1), k))
        word += len(part.split()) + 1
        y += down + size * 0.12
    return out, full, y


def _raster(path, x: float, y: float, scale: float):
    """A letter as coverage 0 to 1, and its top left corner in pixels."""
    import Quartz as Q
    b = Q.CGPathGetPathBoundingBox(path)
    if not (0 < b.size.width < 1e5 and 0 < b.size.height < 1e5):
        return None
    x0, y0 = math.floor((x + b.origin.x) * scale) - 2, math.floor((y - b.origin.y - b.size.height) * scale) - 2
    W, H = math.ceil(b.size.width * scale) + 5, math.ceil(b.size.height * scale) + 5
    row = (W + 15) // 16 * 16
    buf = bytearray(row * H)
    ctx = Q.CGBitmapContextCreate(buf, W, H, 8, row, Q.CGColorSpaceCreateDeviceGray(), Q.kCGImageAlphaNone)
    Q.CGContextTranslateCTM(ctx, x * scale - x0, H - (y * scale - y0))
    Q.CGContextScaleCTM(ctx, scale, scale)
    Q.CGContextAddPath(ctx, path)
    Q.CGContextSetGrayFillColor(ctx, 1, 1)
    Q.CGContextFillPath(ctx)
    del ctx
    return np.frombuffer(bytes(buf), np.uint8).reshape(H, row)[:, :W].astype(np.float32) / 255, x0, y0


def measure(text: str, size: float, font: str = "hand", wide: float = 1e5) -> tuple[float, float]:
    _, w, h = _glyphs(text[:MOST_LETTERS], size, font, wide)
    return w, h


def write(text: str, x: float, y: float, size: float, colors=None, font: str = "hand", wide: float = 1e5, scale: float = 2.0) -> list[dict]:
    """[{pts: [[x, y, width]], secs, rgb, pic, at: (x, y, w, h)}] in screen points; pic is premultiplied RGBA. x, y: top left corner."""
    from scipy.ndimage import distance_transform_edt, label
    text, colors = text[:MOST_LETTERS], [tuple(c) for c in (colors or SUNSET)]
    rtl = arabic(text)
    glyphs, full, _ = _glyphs(text, size, font, wide)
    main, dots = [], []
    stops = np.linspace(0, 1, len(colors)) if len(colors) > 1 else np.array([0.0])
    shades = np.array(colors, float)
    rnd = np.random.default_rng(7)
    grain = rnd.random((97, 211)).astype(np.float32)
    for n, (path, gx, gy, word, row) in enumerate(glyphs):
        got = _raster(path, x + gx, y + gy, scale)
        if got is None:
            continue
        ink, x0, y0 = got
        solid = ink > 0.45
        parts, count = label(solid, np.ones((3, 3)))
        sizes = [int((parts == i).sum()) for i in range(1, count + 1)]
        strokes = []
        for i in range(1, count + 1):
            me = parts == i
            if sizes[i - 1] < 3:
                continue
            thick = distance_transform_edt(np.pad(me, 1))[1:-1, 1:-1]
            halve = 1 if thick.max() < 5 else 2         # a coarser look is enough for the line, and four times quicker
            small = me[::halve, ::halve]
            lines = _walk(_thin(small), rtl)
            lines = [l * halve for l in lines]
            keep = [l for l in lines if len(l) * halve > 1.1 * thick.max()] or [max(lines, key=len)] if lines else [np.argwhere(me)[:1].astype(float)]
            small_part = sizes[i - 1] < 0.30 * max(sizes) and len(glyphs) > 1
            for l in keep:
                l = _smooth(l)
                r = thick[np.clip(l[:, 0].round().astype(int), 0, thick.shape[0] - 1), np.clip(l[:, 1].round().astype(int), 0, thick.shape[1] - 1)]
                strokes.append((l, np.maximum(r, 1.0), small_part))
        if not strokes:
            continue
        owner = np.zeros(ink.shape, np.int32)
        for i, (l, _, _) in enumerate(strokes, 1):
            for a, b in zip(l, np.roll(l, -1, 0)[:-1] if len(l) > 1 else l):
                for t in np.linspace(0, 1, max(2, int(math.hypot(*(b - a))) + 1)):
                    p = a + (b - a) * t
                    owner[min(max(int(round(p[0])), 0), ink.shape[0] - 1), min(max(int(round(p[1])), 0), ink.shape[1] - 1)] = i
        far, (iy, ix) = distance_transform_edt(owner == 0, return_indices=True)
        owner = owner[iy, ix]
        # paint: thicker in the middle, a light from the top left, hairs along the letters
        deep = np.minimum(distance_transform_edt(ink > 0.3), 6 * scale / 2)
        gy_, gx_ = np.gradient(deep)
        H, W = ink.shape
        yy, xx = np.mgrid[0:H, 0:W]
        hairs = grain[(yy + y0) % 97, ((xx + x0) // 3) % 211] * 0.5 + grain[((yy + y0) // 2) % 97, ((xx + x0) // 9) % 211] * 0.5
        light = np.clip((gy_ + gx_) * 0.16, -0.20, 0.26) + (hairs - 0.5) * 0.20
        along = np.clip(((xx + x0) / scale - x) / max(1.0, full), 0, 1)
        along = 1 - along if rtl else along
        c = np.stack([np.interp(along, stops, shades[:, j]) if len(stops) > 1 else np.full(along.shape, shades[0, j]) for j in range(3)], -1)
        c = np.where(light[..., None] > 0, c + (1 - c) * light[..., None], c * (1 + light[..., None]))
        for i, (l, r, small_part) in enumerate(strokes, 1):
            a = ink * (owner == i)
            ys, xs = np.nonzero(a)
            if not len(ys):
                continue
            t, b, lft, rgt = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            pic = np.zeros((b - t, rgt - lft, 4), np.uint8)
            cut = a[t:b, lft:rgt, None]
            pic[..., :3] = np.clip(c[t:b, lft:rgt] * cut, 0, 1) * 255 + 0.5
            pic[..., 3:] = cut * 255 + 0.5
            pts = np.column_stack([(l[:, 1] + x0 + 0.5) / scale, (l[:, 0] + y0 + 0.5) / scale, 2 * r / scale])
            if len(pts) == 1:
                pts = np.concatenate([pts, pts + [[0.6, 0, 0]]])
            pts = pts[np.unique(np.linspace(0, len(pts) - 1, min(len(pts), 90)).round().astype(int))]
            way = float(np.hypot(*np.diff(pts[:, :2], axis=0).T).sum())
            one = {"pts": pts.round(1).tolist(), "secs": min(LONGEST, max(SHORTEST, way / PACE)), "rgb": c[l[len(l) // 2][0].astype(int), l[len(l) // 2][1].astype(int)].tolist(),
                   "pic": pic, "at": ((lft + x0) / scale, (t + y0) / scale, (rgt - lft) / scale, (b - t) / scale), "key": (row, word)}
            (dots if small_part else main).append((n, one))
    # a word first, then its dots
    out = [o for _, o in sorted(main + dots, key=lambda a: a[1]["key"])]
    order = {id(o): (o["key"], 0, n) for n, o in main} | {id(o): (o["key"], 1, n) for n, o in dots}
    out.sort(key=lambda o: order[id(o)])
    total = sum(o["secs"] for o in out) + 0.03 * len(out)
    if total > ALL:
        for o in out:
            o["secs"] *= max(0.1, (ALL - 0.03 * len(out)) / (total - 0.03 * len(out)))
    return out
