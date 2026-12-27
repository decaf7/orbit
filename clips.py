"""Short clips in a browser (TikTok, Shorts, Reels): the next one, the one before, and the next one by itself whenever a clip has ended.

Their pages listen to neither the media keys nor a wheel that turns over another window. Their own button works, also while another app is in front.
"""
from __future__ import annotations

import re
import threading
import time

import actions as A
from options import WORKDIR, halted

PAGES = re.compile(r"(?i)//(?:[\w-]+\.)*(?:tiktok\.com|youtube\.com/shorts|instagram\.com/(?:[\w.]+/)?reels?|facebook\.com/reels?|snapchat\.com/spotlight)(?=[/?#]|$)")
BUTTONS = {"next": r"(?:(?:go|navigate|skip) to (?:the )?)?next (?:video|clip|reel|short)|(?:الانتقال إلى )?(?:الفيديو|المقطع) التالي",
           "previous": r"(?:(?:go|navigate|back) to (?:the )?)?previous (?:video|clip|reel|short)|(?:الانتقال إلى )?(?:الفيديو|المقطع) السابق"}
BAR = re.compile(r"(?i)progress|\bseek|تقدم|تقديم")
ON = WORKDIR / "clips.on"       # whose turn it is to watch the clips. Her tools run in another process, so it stands in a file
RECENT = 180.0                  # seconds: "scroll down" still means the clips, though the user works in another window beside them
STILL, MOST = 8.0, 3600.0       # a clip that stands this long was paused; nobody watches longer than this without a word
_last = -1e9


def _window(pid: int):
    return next((w for k in ("AXFocusedWindow", "AXMainWindow") if (w := A._attr(A._ax(pid), k)) is not None), None)


def place(sure: bool = False) -> int | None:
    """The browser whose window shows clips, when they are what the user means: it is in front, its clip was moved on a moment ago, or the
    pointer is on it. sure: he spoke of a clip, so the one that sounds will do."""
    front = A.front_pid()
    pids = [front] if front and A._name(front) in A.BROWSERS else []
    for name in A.playing() or []:
        if name in A.BROWSERS and (t := A.resolve(name, ("app",))) and (pid := A._pid_of(t)) and pid not in pids:
            pids.append(pid)
    for pid in pids:
        win = _window(pid)
        if win is None or not PAGES.search(str(A._attr(win, "AXDocument") or "")):
            continue
        if sure or pid == front or time.monotonic() - _last < RECENT:
            return pid
        p, fr = A.Quartz.CGEventGetLocation(A.Quartz.CGEventCreate(None)), A._frame(win)
        if fr and fr[0] <= p.x < fr[0] + fr[2] and fr[1] <= p.y < fr[1] + fr[3]:
            return pid
    return None


def _items(pid: int) -> list:
    import ax_tree
    return ax_tree.scan(pid=pid, budget=1.2, menus=False, far=False)[1]


def step(pid: int, way: str = "next") -> bool:
    """Press the page's own button for the next clip or the one before."""
    import ax_tree
    global _last
    for it in _items(pid):
        if it.role in ("Button", "Link") and it.enabled and re.fullmatch(BUTTONS[way], " ".join(it.label.lower().split())):
            if ax_tree.press_item(it) == "pressed":
                _last = time.monotonic()
                return True
            return False
    return False


def _how_far(bar) -> float | None:
    """0 to 1. None: that clip is gone."""
    v, most = A._attr(bar, "AXValue"), A._attr(bar, "AXMaxValue")
    return v / most if isinstance(v, (int, float)) and isinstance(most, (int, float)) and most > 0 else None


def ends(far, on, now=time.monotonic, sleep=time.sleep) -> str:
    """Wait for the end of a clip. "ended", "gone" (the user moved on alone), "still" (paused) or "off"."""
    was, first, moved = None, None, now()
    while on():
        v, t = far(), now()
        if v is None:
            return "gone"
        if was is not None and v < was - 0.3:
            return "ended" if was > 0.6 else "gone"             # it began again, or he went back in it
        if v != was:
            first, was, moved = first or (v, t), v, t
        elif t - moved > STILL:
            return "still"
        pace = (v - first[0]) / (moved - first[1]) if moved - first[1] > 1.5 else 0.0
        if v + pace * (t - moved + 0.25) >= 1.0:                # over before the next look
            return "ended"
        sleep(0.25)
    return "off"


def follow() -> bool:
    """From now on the next clip comes when one has ended, until "stop scrolling", "stop", a pause, or another page."""
    pid = place(sure=True)
    if pid is None or not any(i.role == "Slider" and BAR.search(i.label) for i in _items(pid)):
        return False
    begun, mine = time.time(), str(time.time_ns())
    ON.write_text(mine)

    def on() -> bool:
        try:
            return ON.read_text() == mine and not halted(begun) and time.time() - begun < MOST
        except OSError:
            return False

    def watch() -> None:
        misses = 0
        try:
            while on() and misses < 4:
                pid = place(sure=True)
                bar = next((i.el for i in _items(pid) if i.role == "Slider" and BAR.search(i.label)), None) if pid else None
                if bar is None:                                 # the next one still loads, or it is a picture without a bar
                    misses += 1
                    time.sleep(1.5)
                    continue
                how = ends(lambda: _how_far(bar), on)
                if how in ("still", "off") or how == "ended" and not step(pid):
                    break
                misses = 0
                time.sleep(0.8)
        except Exception as e:  # noqa: BLE001
            print(f"[clips] {type(e).__name__}: {e}", flush=True)
        finally:
            if on():
                stop()
    threading.Thread(target=watch, name="clips", daemon=True).start()
    return True


def stop() -> None:
    ON.unlink(missing_ok=True)
