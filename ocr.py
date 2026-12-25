"""Read every piece of text on screen with macOS's own text recognition (Vision), Arabic included.

Works where Accessibility can't see: images, videos, games, PDFs, remote desktops. Returns lines
with their positions in screenshot pixels, so the agent can read and click them.
"""

from __future__ import annotations

import Quartz
import Vision


def _cg(img):
    """PIL image -> CGImage, straight from memory (writing a PNG first took most of the time)."""
    raw = img.convert("RGB").tobytes()
    return Quartz.CGImageCreate(img.width, img.height, 8, 24, img.width * 3, Quartz.CGColorSpaceCreateDeviceRGB(),
                                Quartz.kCGImageAlphaNone,
                                Quartz.CGDataProviderCreateWithCFData(raw), None, False, 0)


def read_text(comp, query: str = "", fast: bool = False, image=None, size: tuple[int, int] | None = None):
    """[(text, x, y), ...] in reading order. By default the main screen; `image` reads another picture,
    with positions in a space of `size`."""
    from ax_tree import match, norm
    # Every Retina pixel: small text reads far better than from the 1280 px screenshot.
    img = image if image is not None else comp._capture(sharp=not fast)
    w, h = size or (comp.shot_w, comp.shot_h)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(1 if fast else 0)  # 0 = accurate
    req.setUsesLanguageCorrection_(True)
    req.setRecognitionLanguages_(["ar-SA", "en-US"])       # with English first macOS leaves every Arabic line out; this way it reads both
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(_cg(img), None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise RuntimeError(f"text recognition failed: {err}")
    q, rows = norm(query), []
    for obs in req.results() or []:
        cand = obs.topCandidates_(1)
        if not cand:
            continue
        text = str(cand[0].string())
        if query.strip() and not (q and q in norm(text)) and match(query, text) < 0.55:
            continue
        b = obs.boundingBox()  # normalized, origin bottom-left
        rows.append((text, int((b.origin.x + b.size.width / 2) * w), int((1 - b.origin.y - b.size.height / 2) * h)))
    rows.sort(key=lambda r: (r[2] // 12, r[1]))  # reading order: top to bottom, left to right
    return rows
