"""Her own sheet of paper and her cards: they lie on the screen, with words in her handwriting, and she can draw on them with screen_brush.

Drawn in a program of its own (python -I paper.py JOB), so that the orb never waits for it."""
from __future__ import annotations

import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def paper(w: int, h: int, sc: float, tone=(0.975, 0.955, 0.915), folded: bool = False) -> np.ndarray:
    """A sheet with a little grain and a soft shadow, premultiplied. A card also has a fold and rounder corners."""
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
    """job: folder, save, scale, box [x, y, w, h] in points; on (page or card), words [{text, x, y, size, wide}], color. Prints one line of
    JSON for each part as soon as it is ready."""
    import json
    import os

    import face_brush
    import handwriting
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

    def lay(spots: list):
        """Puts pictures of strokes, given with their pixels in the box, into one picture that is cut to the box."""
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

    show(paper(W, H, sc, folded=job["on"] == "card"), 0, 0, [[[ox + bw / 2, oy], [ox + bw / 2, oy + bh]]], bw, (0.96, 0.94, 0.9), 0.5)
    for t in job.get("words") or []:
        for s in handwriting.write(t["text"], t["x"], t["y"], t["size"], [face_brush.rgb(job.get("color") or "#3a2c28")], t.get("font", "hand"), t["wide"], sc):
            x, y, w, h = s["at"]
            pic = np.asarray(Image.fromarray(s["pic"]).resize((max(2, round(w * sc)), max(2, round(h * sc))))) if s["pic"].shape[:2] != (round(h * sc), round(w * sc)) else s["pic"]
            if got := lay([(round(x * sc), round(y * sc), pic)]):
                show(*got, [[[ox + float(p[0]), oy + float(p[1])] for p in s["pts"]]], max(float(p[2]) for p in s["pts"]) * 1.4 + 3, s["rgb"], float(s["secs"]) * 0.6)
    a = np.maximum(whole[..., 3:], 1e-4)
    Image.fromarray((np.concatenate([np.clip(whole[..., :3] / a, 0, 1), whole[..., 3:]], 2) * 255 + 0.5).astype(np.uint8), "RGBA").save(job["save"])


def layout(on: str, wide: bool, words: str, screen: tuple, at: tuple | None = None, high: float | None = None) -> tuple[list, list]:
    """(box on the screen, the words with their places in the box), all in points."""
    import handwriting
    sw, sh = screen
    shape = 1.38 if wide else 0.74
    h = min(max(float(high or sh * 0.78), 160.0), sh - 60)
    w = h * shape
    if w > sw - 40:
        w, h = sw - 40, (sw - 40) / shape
    x, y = at or ((sw - w) / 2, (sh - h) / 2)
    box = [round(min(max(x, 10), sw - w - 10), 1), round(min(max(y, 30), sh - h - 10), 1), round(w, 1), round(h, 1)]
    if not words:
        return box, []
    side, words, size = w * 0.11, words[:handwriting.MOST_LETTERS], h * 0.12
    while size > 5:
        tw, th = handwriting.measure(words, size, "hand", w - 2 * side)
        if th <= h * 0.6 and tw <= w - 2 * side + 2:
            break
        size *= 0.92
    return box, [{"text": words, "x": (w - tw) / 2, "y": (h - th) / 2, "size": size, "wide": w - 2 * side}]


def run(job: dict, ov, stop) -> str:
    """Lays the sheet on the screen and writes on it: "done" or "stopped". ov: the overlay."""
    import json
    import pathlib
    import queue
    import shutil
    import subprocess
    import sys
    import tempfile
    import threading

    import face_brush
    folder, lines = pathlib.Path(tempfile.mkdtemp(prefix="orbit-paper-")), queue.Queue()
    p = subprocess.Popen(["/usr/bin/nice", "-n", "8", sys.executable, "-I", __file__, json.dumps({**job, "folder": str(folder)})], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    threading.Thread(target=lambda: ([lines.put(x) for x in p.stdout], lines.put(None)), daemon=True).start()
    first, end = True, 0.0
    try:
        while True:
            if stop():
                return "stopped"
            try:
                line = lines.get(timeout=0.05)
            except queue.Empty:
                continue
            if line is None:
                if p.wait(5):
                    raise ValueError("the sheet could not be made: " + (p.stderr.read().strip().splitlines() or ["?"])[-1][:200])
                ov.send(op="picture", items=[], last=True)
                break
            b = json.loads(line)
            ov.send(op="picture", items=[b], first=first)
            end, first = max(end, time.monotonic()) + b["secs"] + face_brush.GAP + 0.03, False
        while time.monotonic() < end:                    # done only when the last word is on the screen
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
