"""Read every piece of text on screen with macOS's own text recognition (Vision), Arabic included.

Works where Accessibility can't see: images, videos, games, PDFs, remote desktops. Returns lines
with their positions in screenshot pixels, so the agent can read and click them.
"""

from __future__ import annotations

import json
import re

import Foundation
import objc
import Quartz
import Vision


def native(plain):
    """A list of words as macOS's own objects. A Python list would only be lent: Vision copies it on its own threads, which calls back into
    Python, and that crashed when the program was just quitting (25 Dec)."""
    raw = json.dumps(plain).encode()
    return Foundation.NSJSONSerialization.JSONObjectWithData_options_error_(Foundation.NSData.dataWithBytes_length_(raw, len(raw)), 0, None)[0]


def _pixels(img):
    """PIL image -> a pixel buffer of our own, straight from memory (writing a PNG first took most of the time). Not a CGImage: from one of those Vision makes
    a shared copy at every reading that is never taken down again. macOS empties it, but after 450 readings 6 GB of such shells hung on this process."""
    wide, high = img.size
    err, buf = Quartz.CVPixelBufferCreate(None, wide, high, Quartz.kCVPixelFormatType_32BGRA, None, None)
    if err or buf is None:
        raise RuntimeError(f"no room for the picture ({err})")
    raw = img.convert("RGBA").tobytes("raw", "BGRA")
    Quartz.CVPixelBufferLockBaseAddress(buf, 0)
    try:
        row, line = Quartz.CVPixelBufferGetBytesPerRow(buf), wide * 4
        to = memoryview(Quartz.CVPixelBufferGetBaseAddress(buf).as_buffer(row * high)).cast("B")
        if row == line:
            to[:len(raw)] = raw
        else:
            for y in range(high):
                to[y * row:y * row + line] = raw[y * line:(y + 1) * line]
        del to
    finally:
        Quartz.CVPixelBufferUnlockBaseAddress(buf, 0)
    return buf


_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufefc]")
AR, EN = ["ar-SA", "en-US"], ["en-US", "ar-SA"]


def _read(img, orders: list, fast: bool = False, query: str = "") -> list[list[tuple]]:
    """[(text, (left, bottom, w, h)), ...] for each order of languages, all from one picture; the box is normalized, origin bottom-left.
    query: where these words stand in a line, the box is only theirs."""
    with objc.autorelease_pool():       # a tool's thread has no run loop: without a pool every reading left some 50 MB behind until the thread
        return _recognize(img, orders, fast, query)            # ended, and a long row of steps that waits for words grew to 7 GB (25 Dec)


def place_of(query: str, line: str) -> tuple[int, int] | None:
    """(start, length) of the words asked for in a line as it was read: whole words first, and Arabic however it is written. None: not as such in it."""
    from ax_tree import norm
    want, flat, at = "".join(norm(query).split()), "", []
    for i, c in enumerate(line):
        n = "".join(norm(c).split())
        flat, at = flat + n, at + [i] * len(n)
    best, i = None, flat.find(want) if want else -1
    while i >= 0:
        a, b = at[i], at[i + len(want) - 1] + 1
        if (a == 0 or not line[a - 1].isalnum()) and (b == len(line) or not line[b].isalnum()):
            return a, b - a
        best, i = best or (a, b - a), flat.find(want, i + 1)
    return best


def _box(cand, obs, query: str):
    """The box of the words asked for, not of the whole line: "Settings" in "Home Library Settings" was clicked in the middle, on Library."""
    if query.strip() and (at := place_of(query, line := str(cand.string()))):
        u16 = lambda t: len(t.encode("utf-16-le")) // 2
        got, _ = cand.boundingBoxForRange_error_((u16(line[:at[0]]), u16(line[at[0]:at[0] + at[1]])), None)
        if got is not None and (b := got.boundingBox()).size.width > 0:
            return b
    return obs.boundingBox()


def _recognize(img, orders: list, fast: bool, query: str = "") -> list[list[tuple]]:
    reqs = Foundation.NSMutableArray.array()
    for langs in orders:
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(1 if fast else 0)  # 0 = accurate
        req.setUsesLanguageCorrection_(True)
        req.setRecognitionLanguages_(native(langs))
        reqs.addObject_(req)
    handler = Vision.VNImageRequestHandler.alloc().initWithCVPixelBuffer_options_(_pixels(img), None)
    ok, err = handler.performRequests_error_(reqs, None)
    if not ok:
        raise RuntimeError(f"text recognition failed: {err}")
    out = []
    for req in reqs:
        rows = []
        for obs in req.results() or []:
            if cand := obs.topCandidates_(1):
                b = _box(cand[0], obs, query)
                rows.append((str(cand[0].string()), (b.origin.x, b.origin.y, b.size.width, b.size.height)))
        out.append(rows)
    return out


def _same_place(a: tuple, b: tuple) -> bool:
    return (a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
            and abs(a[1] + a[3] / 2 - b[1] - b[3] / 2) < min(a[3], b[3]) / 2)


def _together(ar: list[tuple], en: list[tuple]) -> list[tuple]:
    """Lines with Arabic from the reading that knows Arabic, all others from the English one."""
    out = [r for r in ar if _ARABIC.search(r[0])]
    out += [r for r in en if not any(_same_place(r[1], o[1]) for o in out)]
    return out + [r for r in ar if not any(_same_place(r[1], o[1]) for o in out)]


def read_text(comp, query: str = "", fast: bool = False, image=None, size: tuple[int, int] | None = None):
    """[(text, x, y), ...] in reading order. By default the main screen; `image` reads another picture,
    with positions in a space of `size`.

    macOS leaves every Arabic line out when English comes first, and reads code and signs worse when Arabic does (6 % of the letters wrong
    instead of 2). So all the text is read both ways, 0.1 s more; looking for words needs the English way only when the Arabic one finds nothing."""
    from ax_tree import match, norm
    # Every Retina pixel: small text reads far better than from the 1280 px screenshot.
    img = image if image is not None else comp._capture(sharp=not fast)
    w, h = size or (comp.shot_w, comp.shot_h)
    q = norm(query)

    def wanted(text: str) -> bool:
        return not query.strip() or bool(q and q in norm(text)) or match(query, text) >= 0.55
    if fast:                                    # the quick reading knows no Arabic at all
        found = _read(img, [EN], True, query)[0]
    elif not query.strip():
        found = _together(*_read(img, [AR, EN]))
    else:
        found = [r for r in _read(img, [AR], False, query)[0] if wanted(r[0])] or _read(img, [EN], False, query)[0]
    rows = [(text, int((x + bw / 2) * w), int((1 - y - bh / 2) * h)) for text, (x, y, bw, bh) in found if wanted(text)]
    rows.sort(key=lambda r: (r[2] // 12, r[1]))  # reading order: top to bottom, left to right
    return rows
