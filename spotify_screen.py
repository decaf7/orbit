"""Spotify by eye: when its window is open but gives her nothing to read, she looks at the search page as Dev does, finds the right row
and clicks play there. Her pick is the same as always (spotify.pick); only where the rows come from is different."""
from __future__ import annotations

import difflib
import re
import time

import Quartz

KINDS = {"song": "track", "track": "track", "playlist": "playlist", "album": "album", "single": "album", "ep": "album", "artist": "artist",
         "اغنيه": "track", "أغنية": "track", "قائمة تشغيل": "playlist", "ألبوم": "album", "فنان": "artist"}
_KIND = re.compile(rf"^(?:E\s+)?({'|'.join(KINDS)})\s*(?:[•·.\-]\s*(.*))?$", re.I)


def window() -> tuple[int, tuple[float, float, float, float], int] | None:
    """(window number, its place on the screen, process) of Spotify's main window, in front or not."""
    best = None
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0) or []:
        b = w.get("kCGWindowBounds") or {}
        if w.get("kCGWindowOwnerName") == "Spotify" and w.get("kCGWindowIsOnscreen") and w.get("kCGWindowLayer") == 0 and b.get("Width", 0) > 500 and b.get("Height", 0) > 350:
            if best is None or b["Width"] > best[1][2]:
                best = int(w["kCGWindowNumber"]), (b["X"], b["Y"], b["Width"], b["Height"]), int(w["kCGWindowOwnerPID"])
    return best


def picture(number: int):
    return Quartz.CGWindowListCreateImage(Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, number, Quartz.kCGWindowImageBoundsIgnoreFraming)


def words(image, size, arabic: bool = False) -> list[tuple[str, float, float, float]]:
    """[(text, left, middle, height)] in points of the window."""
    import objc
    with objc.autorelease_pool():                       # see ocr._read
        return _words(image, size, arabic)


def _words(image, size, arabic: bool) -> list[tuple[str, float, float, float]]:
    import Foundation
    import Vision
    from ocr import native
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(0)
    req.setUsesLanguageCorrection_(False)
    req.setRecognitionLanguages_(native(["ar-SA", "en-US"] if arabic else ["en-US", "ar-SA"]))     # the first one decides how letters are read
    Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None).performRequests_error_(Foundation.NSArray.arrayWithObject_(req), None)
    out = []
    for o in req.results() or []:
        if c := o.topCandidates_(1):
            b = o.boundingBox()
            out.append((str(c[0].string()).strip(), b.origin.x * size[0], (1 - b.origin.y - b.size.height / 2) * size[1], b.size.height * size[1]))
    return sorted(out, key=lambda r: (r[2], r[1]))


def rows(found: list[tuple[str, float, float, float]], size) -> tuple[str, list[tuple[str, str, str]]]:
    """(what stands in the search field, the rows as spotify.pick wants them). A row's id is its place: "left,middle"."""
    w, h = size
    asked = " ".join(t for t, x, y, _ in found if y < 60 and w * 0.25 < x < w * 0.7)
    middle = [r for r in found if 90 < r[2] < h - 90 and w * 0.06 < r[1] < w * 0.74]
    tags = [(KINDS[t.lower()], x, y) for t, x, y, _ in middle if t.lower() in KINDS and x > w * 0.4]
    out, used = [], set()
    for i, (title, x, y, tall) in enumerate(middle):
        if i in used or x > w * 0.4 or title.lower() in KINDS:
            continue
        under = [(j, r) for j, r in enumerate(middle) if j > i and 8 < r[2] - y < 34 and r[1] - x < 60 and abs(r[1] - x) < 60]
        if not under:
            continue
        used |= {j for j, _ in under}
        sub = " ".join(r[0] for _, r in under)
        kind = next((k for k, _, ty in tags if y - 14 < ty < y + 34), "")
        by = re.sub(r"^[Ee]\s+", "", sub)
        if m := _KIND.match(by):
            kind, by = kind or KINDS[m[1].lower()], m[2] or ""
        place = f"{x:.0f},{(y + under[0][1][2]) / 2:.0f}"
        title = re.sub(r"^[AE][Il1] (?=[A-Z])", lambda m: m[0][0] + "l ", title)      # "Al Amaken" is read as "AI Amaken"
        out.append((title, kind or "track", place))
        out += [(a.strip(), "artist", "") for a in by.split(",") if a.strip()][:4] if kind != "artist" else []
    return asked, out


def look(arabic: bool = False) -> tuple[str, list[tuple[str, str, str]]]:
    w = window()
    image = picture(w[0]) if w else None
    return rows(words(image, w[1][2:], arabic), w[1][2:]) if image is not None else ("", [])


def button(place: str) -> tuple[float, float] | None:
    """Where to click for this row, in screen points: the green play button when it stands there, else the cover, on which it appears."""
    w = window()
    if not w:
        return None
    left, mid = map(float, place.split(","))
    (wx, wy, ww, wh), image = w[1], picture(w[0])
    data, step, px, py = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(image)), Quartz.CGImageGetBytesPerRow(image), Quartz.CGImageGetWidth(image) / ww, Quartz.CGImageGetHeight(image) / wh
    green = []
    for x in range(int(ww * 0.4), int(ww * 0.76), 2):
        o = int(mid * py) * step + int(x * px) * 4
        b, g, r = data[o], data[o + 1], data[o + 2]
        if g > 150 and g - r > 60 and g - b > 50:            # Spotify's green, also as a wide-colour screen gives it
            green.append(x)
    if len(green) >= 6:                                 # the little green tick of a saved song is much smaller
        return wx + (green[0] + green[-1]) / 2 if green[-1] - green[0] < 70 else wx + green[-1] - 24, wy + mid
    return wx + left - 45, wy + mid


def click(at: tuple[float, float], times: int = 1) -> None:
    def send(kind, n=0):
        e = Quartz.CGEventCreateMouseEvent(None, kind, at, Quartz.kCGMouseButtonLeft)
        n and Quartz.CGEventSetIntegerValueField(e, Quartz.kCGMouseEventClickState, n)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, e)
    send(Quartz.kCGEventMouseMoved)
    time.sleep(0.2)                                     # the play sign appears under the pointer
    for n in range(1, times + 1):
        send(Quartz.kCGEventLeftMouseDown, n)
        time.sleep(0.04)
        send(Quartz.kCGEventLeftMouseUp, n)
        time.sleep(0.05)


def play(query: str, kind: str, pick, state, stop=lambda: False, see=look, press=None, clock=time.monotonic, sleep=time.sleep) -> tuple[str, str] | None:
    """The whole way by eye, once the search is on its way: (title, by) when it plays. None: nothing on the page fits, or it didn't start.
    The search field has to show his words, so that the page of the last search is never taken for this one."""
    from spotify import _words
    arabic = bool(re.search(r"[\u0621-\u064a]", query))
    end, last, was, tried = clock() + 6, None, state(), False
    while clock() < end and not stop():
        asked, found = see()
        # An Arabic field is read badly; there the pick alone has to fit, and it does not fit the page of another search.
        mine = arabic or difflib.SequenceMatcher(None, "".join(_words(query)), "".join(_words(re.sub(r"^\W*[QO]?\s", "", asked).replace("+", " ")))).ratio() > 0.75
        best = pick(query, kind, found) if mine and found and found == last else None
        if arabic and best is None and found and found == last and not tried and see is look:
            tried = True                                # titles in Arabic letters: read once more for those (slow the first time)
            found = see(True)[1]
            best, found = pick(query, kind, found), last
        if best and not best[2]:                        # the artist's name under a title has no place of its own: the first row by him has
            i = next(n for n, r in enumerate(found) if r[0] == best[0])
            best = next((r[0], r[1], r[2], best[0]) for r in reversed(found[:i]) if r[2])
        last = found
        if best:
            return (best[0], best[3]) if (press or _press)(best[2], state, was, stop) else None
        sleep(0.1)
    return None


def _press(place: str, state, was: dict, stop) -> bool:
    """Spotify in front, one click on the row's play button, and seen that it plays; then the app he was in comes back."""
    from AppKit import NSRunningApplication
    from ax_tree import front_pid
    w, his = window(), front_pid()
    if not w:
        return False
    bring = lambda pid: (a := NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)) is not None and a.activateWithOptions_(2)      # noqa: E731
    pointer = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    if his != w[2]:
        import subprocess
        subprocess.run(["open", "-a", "Spotify"], capture_output=True, timeout=8)
        end = time.monotonic() + 2
        while front_pid() != w[2] and time.monotonic() < end:
            time.sleep(0.05)
        time.sleep(0.15)
    fresh = lambda: (n := state()).get("state") == "playing" and (n != was or was.get("state") != "playing")                                # noqa: E731
    done = False
    for _ in range(2):
        at = button(place)
        if stop() or at is None or front_pid() != w[2]:      # he went elsewhere: that click is not for his window
            break
        click(at)
        end = time.monotonic() + 1.8
        while not (done := fresh()) and time.monotonic() < end:
            time.sleep(0.1)
        if done:
            break
    Quartz.CGWarpMouseCursorPosition(pointer)
    if his != w[2]:
        bring(his)
    return done
