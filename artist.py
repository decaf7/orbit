"""How a painter gets from a picture in the head to the canvas: big soft shapes first, then the forms, then edges, eyes and light.

plan() turns a picture into strokes: each follows the form (across the steepest change of light), is as long as its colour holds, and is
set only where the painting is still wrong. Numbers only, no layer; the brush itself is face_brush.paint."""
from __future__ import annotations

import math
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# (width of the brush as a part of the picture's longer side, how wrong a spot must be, longest stroke in widths, kind, opacity)
PASSES = ((1 / 17, 0.10, 6, "oil", 1.0), (1 / 34, 0.06, 7, "oil", 1.0), (1 / 70, 0.035, 9, "blend", 0.9), (1 / 140, 0.026, 11, "blend", 0.9), (1 / 260, 0.026, 12, "fine", 0.95),
          (1 / 420, 0.030, 12, "fine", 0.95))
MOST = (400, 700, 1500, 2400, 2600, 2600)       # strokes of each pass
WORK = 768                              # pixels of the longer side while planning


def _blur(a: np.ndarray, r: float) -> np.ndarray:
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255


def _within(a: np.ndarray, inside: np.ndarray, r: float) -> np.ndarray:
    """Softened, without the background bleeding into the edge of the thing."""
    m = (inside > 0.9).astype(np.float32)
    w = _blur(m, r)[..., None]
    far = _blur(m, r * 5 + 4)[..., None]
    close, wide = _blur(a * m[..., None], r) / np.maximum(w, 1e-3), _blur(a * m[..., None], r * 5 + 4) / np.maximum(far, 1e-3)
    return np.where(w > 0.08, close, wide).clip(0, 1)


def _clean_rim(a: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """Along the edge the background shines into the colour, above all between hairs: there it takes the colour from further in."""
    out = 1 - (inside > 0.5).astype(np.float32)
    back = np.median(a[out > 0.5], 0) if out.any() else np.ones(3)
    back = np.array([1.0, 1.0, 1.0], np.float32) if back.min() < 0.7 else back
    reach = max(a.shape[:2]) / 60
    band = np.clip(_blur(out, reach) * 6, 0, 1)
    deep = _within(a, np.where(band < 0.35, inside, 0), reach * 1.2)
    here, there = np.abs(a - back).sum(2), np.abs(deep - back).sum(2)
    pale = np.clip((there * 0.72 - here) / np.maximum(there * 0.25, 0.05), 0, 1) * (band > 0.02)
    pale = _blur(pale.astype(np.float32), 1.0)[..., None]
    return a * (1 - pale) + deep * pale


def _loose_end(inside: np.ndarray, rnd) -> np.ndarray:
    """Where the picture ends in the middle of the subject (a shoulder), the painting runs out in loose strokes instead of a straight cut."""
    h, w = inside.shape
    out = inside.copy()
    for side in ("bottom", "left", "right"):
        m = out[::-1] if side == "bottom" else out.T if side == "left" else out.T[::-1]
        n = m.shape[1]
        if (m[:3].mean(0) > 0.5).mean() < 0.06:
            continue
        deep = max(h, w) * (0.10 if side == "bottom" else 0.05)
        wave = np.interp(np.arange(n), np.linspace(0, n, 60), np.convolve(rnd.uniform(0.0, 1.0, 62), [0.25, 0.5, 0.25], "valid")) * deep
        fine = np.interp(np.arange(n), np.linspace(0, n, 140), rnd.uniform(-0.18, 0.18, 140)) * deep
        run = np.arange(m.shape[0], dtype=np.float32)[:, None]
        m *= np.clip((run - (wave + fine)[None, :]) / (deep * 0.40) + 0.3, 0, 1)
    return out


def _flow(light: np.ndarray, r: float) -> tuple[np.ndarray, np.ndarray]:
    """Which way the form runs, agreed on by the neighbourhood: hair is painted along the hair. (gx, gy) across it, as long as it is clear."""
    gy, gx = np.gradient(light)
    from scipy.ndimage import gaussian_filter
    lo = lambda v: gaussian_filter(v, max(1.5, r), truncate=2.5)      # noqa: E731
    xx, yy, xy = lo(gx * gx), lo(gy * gy), lo(gx * gy)
    turn, much = 0.5 * np.arctan2(2 * xy, xx - yy), np.sqrt(np.maximum(xx + yy, 0))
    return np.cos(turn) * much, np.sin(turn) * much


def subject(a: np.ndarray, near: float = 0.10) -> np.ndarray:
    """1 where the thing itself is: what hangs together with the edge of the picture and has its colour is background."""
    h, w = a.shape[:2]
    rim = np.concatenate([a[:4].reshape(-1, 3), a[: h // 2, :4].reshape(-1, 3), a[: h // 2, -4:].reshape(-1, 3)])
    back = np.median(rim, 0)
    like = np.abs(a - back).max(2) < near
    seen = np.zeros((h, w), bool)
    seen[0], seen[:, 0], seen[:, -1] = like[0], like[:, 0], like[:, -1]
    while True:                                          # it spreads along rows and columns, many pixels a turn
        was = seen.sum()
        for axis in (0, 1):
            for back_ in (False, True):
                s, l = (seen, like) if axis == 0 else (seen.T, like.T)
                s, l = (s[::-1], l[::-1]) if back_ else (s, l)
                for y in range(1, len(s)):
                    s[y] |= s[y - 1] & l[y]
        if seen.sum() - was < 4:
            break
    # gaps between loose hairs: the colour of the background, and close to the outside; then what is thinner than a hair goes too
    beside = np.asarray(Image.fromarray((seen * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(h, w) / 34)), np.float32) > 12
    seen |= beside & (np.abs(a - back).max(2) < near * 1.1)
    m = Image.fromarray((~seen * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    return np.asarray(m.filter(ImageFilter.GaussianBlur(1.0)), np.float32) / 255


def _stroke(x: float, y: float, ref: np.ndarray, now: np.ndarray, gx: np.ndarray, gy: np.ndarray, inside: np.ndarray, r: float, longest: int) -> list | None:
    h, w = inside.shape
    c, pts, dx, dy, px, py = ref[int(y), int(x)], [(x, y)], 0.0, 0.0, x, y
    step = max(1.5, r)
    for i in range(int(longest * 2 * r / step)):
        a, b = float(gx[int(py), int(px)]), float(gy[int(py), int(px)])
        n = math.hypot(a, b)
        if n < 0.0015:
            nx, ny = (dx, dy) if dx or dy else (0.8, 0.6)       # flat: straight on, or the hand's own slant
        else:
            nx, ny = -b / n, a / n
        if dx * nx + dy * ny < 0:
            nx, ny = -nx, -ny
        nx, ny = 0.6 * nx + 0.4 * dx, 0.6 * ny + 0.4 * dy
        n = math.hypot(nx, ny) or 1.0
        dx, dy = nx / n, ny / n
        qx, qy = px + dx * step, py + dy * step
        if not (0 <= qx < w and 0 <= qy < h) or inside[int(qy), int(qx)] < 0.5:
            break
        there = ref[int(qy), int(qx)]
        if i > 1 and np.abs(there - now[int(qy), int(qx)]).sum() < np.abs(there - c).sum():
            break
        px, py = qx, qy
        pts.append((px, py))
    if len(pts) < 2:
        pts.append((x + dx * r * 0.7 + 0.5, y + dy * r * 0.7))
    return pts


def plan(pic: Image.Image, seed: int = 1, passes=PASSES, most=MOST, scene: bool = False) -> tuple[list[dict], np.ndarray, tuple[int, int]]:
    """([{pts, width, rgb, kind, opacity, pass}], the subject's shape 0..1, (w, h)), all in pixels of the planning size."""
    rnd = np.random.default_rng(seed)
    pic = pic.convert("RGB")
    k = WORK / max(pic.size)
    pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.LANCZOS)
    a = np.asarray(pic, np.float32) / 255
    h, w = a.shape[:2]
    inside = np.ones((h, w), np.float32) if scene else subject(a)      # a whole scene has no background to leave out
    own = _within(a, inside, 1.2)
    own = a * inside[..., None] + own * (1 - inside[..., None])
    if not scene:
        own, inside = _clean_rim(own, inside), _loose_end(inside, rnd)
        a = own
    canvas = Image.new("RGB", (w, h), (128, 122, 116))
    draw, out = ImageDraw.Draw(canvas), []
    empty = np.ones((h, w), bool)
    for i, ((part, wrong, longest, kind, opacity), top) in enumerate(zip(passes, most)):
        wide = part * WORK
        r = wide / 2
        ref = _within(a, inside, r * 0.4) if r > 1.5 else own
        light = _blur(own, max(0.8, r * 0.3)) @ np.array([0.30, 0.59, 0.11], np.float32)
        gx, gy = _flow(light, r * (1.6 if i < 3 else 0.8))
        now = np.asarray(canvas, np.float32) / 255
        off = np.abs(ref - now).mean(2)
        off[empty] = 1.0                                   # bare canvas always comes first
        off = off * (inside > 0.6)
        g = max(2, round(r * (1.05 if i < 2 else 1.25)))
        spots = []
        for y in range(0, h, g):
            for x in range(0, w, g):
                cell = off[y:y + g, x:x + g]
                if cell.size and cell.mean() > wrong:
                    j = int(cell.argmax())
                    spots.append((float(cell.mean()) + float(rnd.random()) * 1e-3, x + j % cell.shape[1], y + j // cell.shape[1]))
        spots.sort(reverse=True)
        some = []
        for _, x, y in spots[:top]:
            pts = _stroke(float(x), float(y), ref, now, gx, gy, inside, r, longest)
            c = np.clip(ref[int(y), int(x)] + rnd.normal(0, 0.012 if i < 3 else 0.0, 3), 0, 1)
            some.append({"pts": pts, "width": wide * (1.0 if i < 2 else float(rnd.uniform(0.8, 1.1))), "rgb": [float(v) for v in c], "kind": kind, "opacity": opacity, "pass": i})
        for s in some:
            col = tuple(int(v * 255) for v in s["rgb"])
            draw.line(s["pts"], fill=col, width=max(1, round(s["width"] * 0.85)), joint="curve")
            for x, y in (s["pts"][0], s["pts"][-1]):
                q = s["width"] * 0.42
                draw.ellipse((x - q, y - q, x + q, y + q), fill=col)
        filled = Image.new("1", (w, h))
        d2 = ImageDraw.Draw(filled)
        for s in some:
            d2.line(s["pts"], fill=1, width=max(1, round(s["width"] * 0.85)))
        empty &= ~np.asarray(filled)
        out += _in_order(some, 5 * wide)
    return out, inside, (w, h)


def _in_order(some: list[dict], cell: float) -> list[dict]:
    """As a hand goes: one region after the other, top to bottom, back and forth."""
    def key(s):
        x, y = s["pts"][0]
        row = int(y // cell)
        return row, (x if row % 2 == 0 else -x) // (cell / 2), y
    return sorted(some, key=key)


# ---- painting it, in a process of its own (python -I artist.py job.json): the orb's own process only shows what is finished ----
BATCH = (14, 28, 70, 130, 170, 200)        # so many strokes go on together: a quick hand, not a printer
SECS = (0.30, 0.26, 0.22, 0.20, 0.18, 0.18)


def batches(strokes: list[dict]) -> list[list[dict]]:
    out: list[list[dict]] = []
    for s in strokes:
        if not out or out[-1][0]["pass"] != s["pass"] or len(out[-1]) >= BATCH[s["pass"]]:
            out.append([])
        out[-1].append(s)
    return out


def paper(w: int, h: int, sc: float, tone=(0.975, 0.955, 0.915), folded: bool = False) -> np.ndarray:
    """A sheet with a little grain and a soft shadow, premultiplied; a card has a fold and rounder corners."""
    rnd, m = np.random.default_rng(3), round(14 * sc)
    shape = Image.new("L", (w, h))
    ImageDraw.Draw(shape).rounded_rectangle((m, m, w - m - 1, h - m - 1), round((10 if folded else 3) * sc), fill=255)
    on = np.asarray(shape, np.float32)[..., None] / 255
    under = np.asarray(shape.filter(ImageFilter.GaussianBlur(6 * sc)), np.float32) / 255
    under = np.roll(under, round(4 * sc), 0)[..., None] * 0.34 * (1 - on)
    grain = np.asarray(Image.fromarray((rnd.random((h // 2 + 1, w // 2 + 1)) * 255).astype(np.uint8)).resize((w, h)), np.float32)[..., None] / 255 - 0.5
    rgb = np.array(tone, np.float32) * (1 + grain * 0.022)
    if folded:
        at = np.abs(np.arange(w, dtype=np.float32) - m - 9 * sc)[None, :, None]
        rgb = rgb * (1 - 0.10 * np.exp(-(at / (2.2 * sc)) ** 2))
    return np.concatenate([np.clip(rgb, 0, 1) * on, on + under], 2).astype(np.float32)


def main(job: dict) -> None:
    """job: folder, save, scale, box [x, y, w, h] in points; on (screen, page, card), picture and its spot in the box, words
    [{text, x, y, size, wide}], color. One line of JSON for each batch, the moment it is ready."""
    import json
    import os

    import face_brush
    ox, oy, bw, bh = job["box"]
    sc = float(job["scale"])
    W, H = round(bw * sc), round(bh * sc)
    whole, count = np.zeros((H, W, 4), np.float32), 0

    def show(one: np.ndarray, x0: int, y0: int, lines: list, width: float, rgb, secs: float) -> None:
        nonlocal count
        h, w = one.shape[:2]
        under = whole[y0:y0 + h, x0:x0 + w]
        under[:] = one + under * (1 - one[..., 3:])
        name = os.path.join(job["folder"], f"{count:04d}.raw")
        with open(name, "wb") as f:
            f.write((np.clip(one, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())
        count += 1
        print(json.dumps({"file": name, "size": [w, h], "at": [ox + x0 / sc, oy + y0 / sc, w / sc, h / sc], "lines": lines, "width": round(width, 1),
                          "rgb": [round(float(c), 3) for c in rgb], "secs": secs, "fade": width < 7 and len(lines) > 20}), flush=True)

    def lay(spots: list, clip=None):
        """Pictures of strokes at their pixels in the box -> one picture, cut to the box."""
        x0, y0 = max(0, min(s[0] for s in spots)), max(0, min(s[1] for s in spots))
        x1, y1 = min(W, max(s[0] + s[2].shape[1] for s in spots)), min(H, max(s[1] + s[2].shape[0] for s in spots))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return None
        one = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
        for x, y, q in spots:
            a0, b0, a1, b1 = max(x, x0), max(y, y0), min(x + q.shape[1], x1), min(y + q.shape[0], y1)
            if a1 > a0 and b1 > b0:
                part = q[b0 - y:b1 - y, a0 - x:a1 - x].astype(np.float32) / 255
                d = one[b0 - y0:b1 - y0, a0 - x0:a1 - x0]
                d[:] = part + d * (1 - part[..., 3:])
        return one, x0, y0

    if job.get("on", "screen") != "screen":
        show(paper(W, H, sc, folded=job["on"] == "card"), 0, 0, [[[ox + bw / 2, oy], [ox + bw / 2, oy + bh]]], bw, (0.96, 0.94, 0.9), 0.5)
    n = 0
    if job.get("picture"):
        t0 = time.monotonic()
        while not os.path.exists(job["picture"]):        # she is still picturing it; the paper lies there already
            if os.getppid() == 1 or time.monotonic() - t0 > 300:
                return
            time.sleep(0.05)
        px, py, pw, ph = job["spot"]                     # points inside the box
        strokes, inside, (w, h) = plan(Image.open(job["picture"]), scene=bool(job.get("scene")))
        n, k = len(strokes), min(pw / w, ph / h)
        px, py = px + (pw - w * k) / 2, py + (ph - h * k) * (1.0 if job.get("words") or job.get("on", "screen") == "screen" else 0.5)
        edge = np.zeros((H, W), np.float32)
        e = Image.fromarray((np.clip(_blur(inside, 2.0) * 3, 0, 1) * 255).astype(np.uint8)).resize((round(w * k * sc), round(h * k * sc)))
        ex, ey = round(px * sc), round(py * sc)
        e = np.asarray(e, np.float32)[:H - ey, :W - ex] / 255
        edge[ey:ey + e.shape[0], ex:ex + e.shape[1]] = e
        for some in batches(strokes):
            made = []
            for i, s in enumerate(some):
                p = face_brush.curve(np.array([[px + x * k, py + y * k, s["width"] * k] for x, y in s["pts"]], float))
                if len(p) < 2:
                    continue
                a = np.linspace(0, 1, len(p))
                p[:, 2] *= np.clip(np.minimum(a, 1 - a) * 5 + 0.55, 0, 1)
                pic, x, y, ks = face_brush.paint({"pts": p.tolist(), "rgb": s["rgb"], "kind": s["kind"], "opacity": s["opacity"]}, sc, count * 200 + i)
                if abs(ks - sc) > 1e-6:
                    pic = np.asarray(Image.fromarray(pic).resize((round(pic.shape[1] * sc / ks), round(pic.shape[0] * sc / ks))))
                made.append((p, round(x * sc), round(y * sc), pic))
            if made and (got := lay([m[1:] for m in made])):
                one, x0, y0 = got
                one *= edge[y0:y0 + one.shape[0], x0:x0 + one.shape[1], None]
                show(one, x0, y0, [[[round(ox + float(a), 1), round(oy + float(b), 1)] for a, b, _ in p[::max(1, len(p) // 6)]] for p, *_ in made],
                     max(float(p[:, 2].max()) for p, *_ in made), some[0]["rgb"], SECS[some[0]["pass"]])
    for t in job.get("words") or []:
        import handwriting
        for s in handwriting.write(t["text"], t["x"], t["y"], t["size"], [face_brush.rgb(job.get("color") or "#3a2c28")], t.get("font", "hand"), t["wide"], sc):
            x, y, w, h = s["at"]
            pic = np.asarray(Image.fromarray(s["pic"]).resize((max(2, round(w * sc)), max(2, round(h * sc))))) if s["pic"].shape[:2] != (round(h * sc), round(w * sc)) else s["pic"]
            if got := lay([(round(x * sc), round(y * sc), pic)]):
                show(*got, [[[ox + float(p[0]), oy + float(p[1])] for p in s["pts"]]], max(float(p[2]) for p in s["pts"]) * 1.4 + 3, s["rgb"], float(s["secs"]) * 0.6)
    a = np.maximum(whole[..., 3:], 1e-4)
    Image.fromarray((np.concatenate([np.clip(whole[..., :3] / a, 0, 1), whole[..., 3:]], 2) * 255 + 0.5).astype(np.uint8), "RGBA").save(job["save"])
    print(json.dumps({"saved": job["save"], "strokes": n}), flush=True)


# ---- from her tool -----------------------------------------------------------------------------------------------------------------
def wish(what: str, style: str, scene: bool) -> str:
    end = ("A whole scene that fills the picture to its edges." if scene else
           "One subject, complete, large and centred, clean outline, isolated on a plain flat pure white background, no cast shadow.")
    return f"{what.strip().rstrip('.')}. {style.strip().rstrip('.')}, masterful, true proportions, expressive light. {end} No text, no frame, no signature."


def layout(on: str, wide: bool, drawn: bool, words: str, screen: tuple, at: tuple | None = None, high: float | None = None) -> tuple[list, list, list]:
    """(box on the screen, the picture's spot in the box, the words with their places in the box), all in points."""
    import handwriting
    sw, sh = screen
    shape = 704 / 576 if wide else 576 / 704
    if on != "screen":
        shape = 1.38 if wide else 0.74
    h = min(max(float(high or sh * 0.78), 160.0), sh - 60)
    w = h * shape
    if w > sw - 40:
        w, h = sw - 40, (sw - 40) / shape
    x, y = at or ((sw - w) / 2, (sh - h) / 2)
    box = [round(min(max(x, 10), sw - w - 10), 1), round(min(max(y, 30), sh - h - 10), 1), round(w, 1), round(h, 1)]
    if on == "screen":
        return box, [0, 0, box[2], box[3]], []
    side, texts, foot = w * 0.11, [], h * 0.08
    if words:
        words, size = words[:handwriting.MOST_LETTERS], h * (0.085 if drawn else 0.12)
        room = h * (0.24 if drawn else 0.6) * (1.6 if drawn and len(words) > 90 else 1)
        while size > 5:
            tw, th = handwriting.measure(words, size, "hand", w - 2 * side)
            if th <= room and tw <= w - 2 * side + 2:
                break
            size *= 0.92
        foot += th + h * 0.02 if drawn else 0
        texts = [{"text": words, "x": (w - tw) / 2, "y": h - h * 0.075 - th if drawn else (h - th) / 2, "size": size, "wide": w - 2 * side}]
    return box, [side, h * 0.08, w - 2 * side, h - h * 0.08 - foot], texts


def run(job: dict, about: str, keep, change: bool, ov, stop, wait: bool = True) -> str:
    """Paper first, then she pictures it, then paints: "done" or "stopped". ov: the overlay; keep: where her last picture stays, for a change."""
    import json
    import os
    import pathlib
    import queue
    import shutil
    import subprocess
    import sys
    import tempfile
    import threading

    import face_brush
    import options
    import pictures
    keep.mkdir(parents=True, exist_ok=True)
    folder = pathlib.Path(tempfile.mkdtemp(prefix="orbit-artist-"))
    seen, lines = folder / "seen.png", queue.Queue()
    job = {**job, "folder": str(folder), **({"picture": str(seen)} if about else {})}
    p = subprocess.Popen(["/usr/bin/nice", "-n", "8", sys.executable, "-I", __file__, json.dumps(job)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    threading.Thread(target=lambda: ([lines.put(x) for x in p.stdout], lines.put(None)), daemon=True).start()
    trouble: list = []

    def imagine():
        try:
            made = pictures.make(about, "lying" if job["wide"] else "sitting", str(keep / "seen.png") if change else "", str(folder / "made.png"), stop, options.talking)
            shutil.copy(made, keep / "new.png")
            os.replace(keep / "new.png", keep / "seen.png")
            (keep / "job.json").write_text(json.dumps({k: job[k] for k in ("on", "wide", "scene", "said", "what", "box")}, ensure_ascii=False))
            os.replace(made, seen)
        except Exception as e:                           # told by the loop below
            trouble.append(e)
    if about:
        threading.Thread(target=imagine, daemon=True).start()
    first, left, end, painting = True, True, 0.0, False
    try:
        while left:
            if stop():
                return "stopped"
            if trouble:
                raise trouble[0]
            try:
                line = lines.get(timeout=0.05)
            except queue.Empty:
                if about and not painting and seen.exists():
                    painting = True
                    ov.status("acting", "Painting")
                continue
            if line is None:
                if p.wait(5):
                    raise ValueError("the painting broke off: " + (p.stderr.read().strip().splitlines() or ["?"])[-1][:200])
                left = False
                ov.send(op="picture", items=[], last=True)
                break
            b = json.loads(line)
            if "file" in b:
                ov.send(op="picture", items=[b], first=first)
                now = time.monotonic()
                end, first = max(end, now) + b["secs"] + face_brush.GAP + 0.03, False
        while wait and time.monotonic() < end:                    # she is at it until the last stroke lies there
            if stop():
                return "stopped"
            time.sleep(0.05)
        return "done"
    finally:
        if p.poll() is None:
            p.kill()
        threading.Timer(8.0, lambda: shutil.rmtree(folder, ignore_errors=True)).start()


if __name__ == "__main__":
    import json
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    main(json.loads(sys.argv[1]))
