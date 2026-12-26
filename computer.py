"""Her eyes and hands at the lowest level: pictures of the main screen, the pointer and the keyboard.

Three sizes of the same screen meet here. The camera sees every Retina pixel, the mind gets a picture at most
SHOT_LONG_EDGE wide and names positions in it, and macOS wants points. to_logical() and to_shot() are the only
places where one becomes the other.

The pointer never jumps: it glides along one smooth curve (Glide), a new target bends the running
curve, and an `abort` event stops it where it is. All input leaves through Events, which signs it as
hers (takeover.py) and is the one thing tests replace.
"""

from __future__ import annotations

import contextlib
import random
import re
import threading
import time
import unicodedata
from typing import Callable

import mss

import keyboards
import mss.darwin  # its picture option is switched for sharp looks
import Quartz as Q
from PIL import Image

import takeover
from options import pace

SHOT_LONG_EDGE = 1280  # wide enough to read, small enough to be quick
JPEG_QUALITY = 70
FRAME = 1 / 120        # one pointer or scroll step per screen refresh
WHEEL = 120            # pixels per "wheel click", about three lines
BY_HAND = 600          # up to here she types letter by letter when it is writing, not a search
TYPED_MAX = 60         # longer text is pasted: instant, and editors don't re-indent it

# Other names a key goes by -> its name in CODES
_ALSO = {"return": "enter kp_enter", "esc": "escape", "command": "super cmd meta win", "option": "alt", "ctrl": "control",
         "pageup": "page_up prior pgup", "pagedown": "page_down next pgdn", "capslock": "caps_lock",
         "up": "arrowup", "down": "arrowdown", "left": "arrowleft", "right": "arrowright",
         "+": "plus", "-": "minus", ",": "comma", ".": "period", "/": "slash"}
KEY_MAP = {other: name for name, others in _ALSO.items() for other in others.split()}
# Key positions on an American keyboard, and with Cmd on an Arabic one. Where a French or German one has its letters: keyboards.place().
CODES = {c: i for i, c in enumerate("asdfhgzxcv\0bqweryt123465=97-80]ou[ip\0lj'k;\\,/nm.") if c != "\0"} | {
    "return": 36, "tab": 48, "space": 49, "`": 50, "backspace": 51, "esc": 53, "command": 55, "shift": 56,
    "capslock": 57, "option": 58, "ctrl": 59, "fn": 63, "volumeup": 72, "volumedown": 73, "volumemute": 74,
    "help": 114, "home": 115, "pageup": 116, "delete": 117, "end": 119, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126, "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96,
    "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111, "f13": 105, "f14": 107,
    "f15": 113, "f16": 106, "f17": 64, "f18": 79, "f19": 80, "f20": 90}
SHIFTED = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./"))
MODS = {"command": Q.kCGEventFlagMaskCommand, "shift": Q.kCGEventFlagMaskShift,
        "option": Q.kCGEventFlagMaskAlternate, "ctrl": Q.kCGEventFlagMaskControl,
        "fn": Q.kCGEventFlagMaskSecondaryFn}
BUTTONS = {"left": (Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp, Q.kCGMouseButtonLeft),
           "right": (Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp, Q.kCGMouseButtonRight),
           "middle": (Q.kCGEventOtherMouseDown, Q.kCGEventOtherMouseUp, Q.kCGMouseButtonCenter)}


def _key(name: str) -> str:
    """One key's name as CODES has it. A single letter keeps its case: "T" is not "t"."""
    name = name.strip()
    if len(name) > 1:
        name = name.lower()
    return KEY_MAP.get(name, name)


def _combo(chord: str | None) -> list[str]:
    """The keys of a chord, in order: 'super+shift+t' is command, shift and t. A plus at the very end is the plus key."""
    chord = chord or ""
    last = ["+"] if chord == "+" or chord.endswith("++") else []
    if last:
        chord = chord[:-1]
    return [_key(part) for part in chord.split("+") if part.strip()] + last


def _fit(w: float, h: float, whole=int) -> tuple[int, int]:
    """The same shape, no side longer than SHOT_LONG_EDGE; never made bigger."""
    k = min(1.0, SHOT_LONG_EDGE / max(w, h))
    return whole(w * k), whole(h * k)


def _main_size() -> tuple[int, int] | None:
    """The main display in points; None when there is none."""
    main = Q.CGDisplayBounds(Q.CGMainDisplayID()).size
    return (int(main.width), int(main.height)) if main.width >= 1 and main.height >= 1 else None


class ActionError(Exception):
    """This can't be done as asked. The words go to the mind, so they say what would work."""


class HandsOff(ActionError):
    """Stopped part way: Dev took over, or the request was called off."""


# ---- motion ------------------------------------------------------------------------------------------
def glide_time(distance: float) -> float:
    """Seconds for one glide: 0.12 for a nudge, 0.2 at 900 points, a little more across the screen.
    Shorter or longer with the pace he chose; still one calm curve."""
    return min(0.24, 0.12 + distance * 0.00009) * pace()


def bow(dx: float, dy: float, rnd=random) -> tuple[float, float]:
    """How far a hand swings out half way: a few percent of the distance to one side, never on a short hop."""
    far = (dx * dx + dy * dy) ** 0.5
    if far < 120:
        return 0.0, 0.0
    out = min(42.0, far * rnd.uniform(0.035, 0.065)) * (1 if rnd.random() < 0.7 else -1) * (1 if dx >= 0 else -1)
    return -dy / far * out, dx / far * out


class Glide:
    """The calmest path to a target (minimum jerk): it starts and ends at rest, without overshoot.

    aim() may be called at any moment. The new path starts with the speed and acceleration of the old
    one, so a changed target bends the movement instead of stopping and restarting it."""

    def __init__(self, x: float, y: float) -> None:
        self.target = (x, y)
        self._c = [(x, 0.0, 0.0, 0.0, 0.0, 0.0), (y, 0.0, 0.0, 0.0, 0.0, 0.0)]
        self._t, self._T = 0.0, 0.0

    def state(self, t: float | None = None) -> list[tuple[float, float, float]]:
        """(position, speed, acceleration) for x and y."""
        t = self._t if t is None else min(t, self._T)
        return [(c0 + t * (c1 + t * (c2 + t * (c3 + t * (c4 + t * c5)))),
                 c1 + t * (2 * c2 + t * (3 * c3 + t * (4 * c4 + t * 5 * c5))),
                 2 * c2 + t * (6 * c3 + t * (12 * c4 + t * 20 * c5))) for c0, c1, c2, c3, c4, c5 in self._c]

    def aim(self, x: float, y: float, seconds: float | None = None) -> None:
        now = self.state()
        dx, dy = x - now[0][0], y - now[1][0]
        far = (dx * dx + dy * dy) ** 0.5
        T, best = seconds or glide_time(far), None
        # Already moving that way? Then some durations would sail past and come back, or nearly stop and
        # start again. Take the longest one that does neither, else the one that comes closest.
        for _ in range(12):
            c = [self._curve(p, v, a, end, T) for (p, v, a), end in zip(now, (x, y))]
            flaw = self._flaw(c, T, dx, dy, far)
            if best is None or flaw < best[0] - 0.5:
                best = flaw, c, T
            if flaw <= 1.0 or T <= 0.05:
                break
            T *= 0.85
        _, c, T = best
        self.target, self._c, self._t, self._T = (x, y), c, 0.0, T

    @staticmethod
    def _curve(p: float, v: float, a: float, end: float, T: float) -> tuple[float, ...]:
        d = end - p
        return (p, v, a / 2,
                (20 * d - 12 * v * T - 3 * a * T * T) / (2 * T ** 3),
                (-30 * d + 16 * v * T + 3 * a * T * T) / (2 * T ** 4),
                (12 * d - 6 * v * T - a * T * T) / (2 * T ** 5))

    @staticmethod
    def _flaw(c: list, T: float, dx: float, dy: float, far: float) -> float:
        """Points past the target, plus how much the speed (per frame) picks up again after a dip."""
        if far < 1e-6 or c[0][1] * dx + c[1][1] * dy <= 0:
            return 0.0  # from rest, or a real turn back: nothing to spoil
        at = [sum(d * (t * (k[1] + t * (k[2] + t * (k[3] + t * (k[4] + t * k[5]))))) for k, d in zip(c, (dx, dy))) / far
              for t in (T * i / 24 for i in range(25))]
        speed = [(b - a) * 24 * FRAME / T for a, b in zip(at, at[1:])]
        top = speed.index(max(speed))
        dip = max((max(speed[i:]) - speed[i] for i in range(top)), default=0.0) if min(speed[:top + 1]) < speed[0] else 0.0
        low, rebound = speed[top], 0.0
        for v in speed[top:]:
            low = min(low, v)
            rebound = max(rebound, v - low)
        return max(0.0, max(at) - far) + max(dip, rebound)

    def step(self, dt: float) -> tuple[float, float]:
        # A late frame must not become a leap: time in the curve never runs faster than 1.5 frames.
        self._t = min(self._t + min(dt, 1.5 * FRAME), self._T)
        if self.done:
            return self.target
        (x, *_), (y, *_) = self.state()
        return x, y

    @property
    def done(self) -> bool:
        return self._t >= self._T - 1e-9


# Arrows, page and function keys carry "Fn" by nature. No other key may: a new event takes over what is held down at that moment, and with
# somebody's finger on Fn every e, d and f she typed opened emoji, dictation or full screen, and Cmd+A and Cmd+V did nothing.
BY_NATURE = {123, 124, 125, 126, 115, 116, 117, 119, 121, 114, 122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90}


# ---- input ---------------------------------------------------------------------------------------------
class Events:
    """Posts real input. Every event is signed as hers; its modifiers are exactly the ones given, so a
    key Dev happens to be holding never slips into her shortcut."""

    def _post(self, ev, flags: int | None) -> None:
        if flags is not None:
            code = Q.CGEventGetIntegerValueField(ev, Q.kCGKeyboardEventKeycode) if Q.CGEventGetType(ev) in (Q.kCGEventKeyDown, Q.kCGEventKeyUp) else -1
            keep = Q.CGEventGetFlags(ev) & (Q.kCGEventFlagMaskNumericPad | Q.kCGEventFlagMaskSecondaryFn) if code in BY_NATURE else 0
            Q.CGEventSetFlags(ev, keep | flags)
        takeover.mark(ev)
        Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def where(self) -> tuple[float, float]:
        p = Q.CGEventGetLocation(Q.CGEventCreate(None))
        return p.x, p.y

    def mouse(self, kind: int, x: float, y: float, button: int = 0, clicks: int = 1, flags: int = 0) -> None:
        ev = Q.CGEventCreateMouseEvent(None, kind, (x, y), button)
        if kind not in takeover.MOVES:
            Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventClickState, clicks)
        self._post(ev, flags)

    def wheel(self, dy: int, dx: int, flags: int = 0) -> None:
        self._post(Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 2, dy, dx), flags)

    def key(self, code: int, down: bool, flags: int = 0) -> None:
        self._post(Q.CGEventCreateKeyboardEvent(None, code, down), flags)

    def text(self, chunk: str, code: int = 0, flags: int = 0) -> None:
        for down in (True, False):
            ev = Q.CGEventCreateKeyboardEvent(None, code, down)
            Q.CGEventKeyboardSetUnicodeString(ev, len(chunk.encode("utf-16-le")) // 2, chunk)
            self._post(ev, flags)


# ---- the pasteboard ---------------------------------------------------------------------------------------
# Clipboard managers skip what carries these marks, so her text never shows up in his history.
PASSING = ("org.nspasteboard.TransientType", "org.nspasteboard.AutoGeneratedType")
SAVE_MAX = 64_000_000  # bytes; more than that is not copied back and forth for one line of text


def pasteboard_save(pb) -> list[dict[str, object]] | None:
    """Everything on the pasteboard, every item in every form (text, images, files). None when it can't
    be saved whole, or when reading it would make macOS ask Dev for permission."""
    if hasattr(pb, "accessBehavior") and pb.accessBehavior() in (1, 3):  # ask, always deny
        return None
    items, size = [], 0
    for it in pb.pasteboardItems() or []:
        forms = {}
        for t in it.types() or []:
            data = it.dataForType_(t)
            if data is not None:
                forms[str(t)] = data
                size += data.length()
        if not forms or size > SAVE_MAX:
            return None
        items.append(forms)
    return items


def pasteboard_put(pb, items: list[dict[str, object]]) -> int:
    """Replace the contents; returns the change number, to notice when someone copies after us."""
    from AppKit import NSPasteboardItem
    made = []
    for forms in items:
        it = NSPasteboardItem.alloc().init()
        for t, data in forms.items():
            it.setData_forType_(data, t)
        made.append(it)
    pb.clearContents()
    if made:
        pb.writeObjects_(made)
    return int(pb.changeCount())


def _field_text() -> str | None:
    """What the focused field says now, or None when it can't be read."""
    try:
        import ax_tree
        return ax_tree.focused()[2]
    except Exception:
        return None


TERMINALS = re.compile(r"^(?:i?term(?:inal|2)?|warp|ghostty|kitty|alacritty|wezterm)$", re.I)
_TERMINAL_ID = re.compile(r"\b(?:com\.apple\.terminal|com\.googlecode\.iterm2|dev\.warp\.\S+|com\.mitchellh\.ghostty|net\.kovidgoyal\.kitty|org\.alacritty|com\.github\.wez\.wezterm)$", re.I)      # an Arabic Mac calls it الوحدة الطرفية


def _in_terminal() -> bool:
    try:
        import ax_tree
        pid = ax_tree.front_pid()
        return bool(TERMINALS.match(ax_tree._app_name(pid).strip()) or _TERMINAL_ID.search(ax_tree.who(pid)))
    except Exception:
        return False


class Computer:
    def __init__(self, events: Events | None = None, pasteboard=None,
                 field_text: Callable[[], str | None] = _field_text,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        self._cam, self._measured = threading.Lock(), 0.0
        self.logical_w, self.logical_h = _main_size() or (1440, 900)          # no display yet: until one is there
        self.shot_w, self.shot_h = _fit(self.logical_w, self.logical_h, round)
        self._grabber = mss.mss()
        self.ev = events or Events()
        self._pb, self._field_text = pasteboard, field_text
        self._clock, self._sleep = clock, sleep
        self.boards, self.curved = keyboards.Keyboards(), True
        keyboards.warm()
        self._path: Glide | None = None  # the glide that is running, so a new target can bend it
        self._path_lock = threading.Lock()

    def _measure(self) -> None:
        """Another display was connected, or he chose another resolution: from now on everything is measured on that one. Costs 0.05 ms."""
        self._measured, size = time.monotonic(), _main_size()
        if size and size != (self.logical_w, self.logical_h):
            self.logical_w, self.logical_h = size
            self.shot_w, self.shot_h = _fit(*size, round)
            old, self._grabber = self._grabber, mss.mss()                     # it keeps the displays it found when it was made
            old.close()

    def _current(self) -> None:
        """The same for places, of which there can be hundreds in a list: once a second is enough."""
        if time.monotonic() - self._measured > 1.0:
            with self._cam:
                self._measure()

    # ---- from the picture to the screen and back ----
    def to_logical(self, spot) -> tuple[float, float]:
        """A position in the picture as a point on the screen. Outside the picture means its nearest edge."""
        try:
            px, py = (float(v) for v in spot)
        except (TypeError, ValueError):
            raise ActionError(f"a position is two numbers, [x, y]; this was {spot!r}") from None
        self._current()
        inside = lambda v, size: sorted((0.0, v, size - 1.0))[1]
        return (inside(px, self.shot_w) / self.shot_w * self.logical_w,
                inside(py, self.shot_h) / self.shot_h * self.logical_h)

    def to_shot(self, x: float, y: float) -> tuple[int, int]:
        self._current()
        return round(x / self.logical_w * self.shot_w), round(y / self.logical_h * self.shot_h)

    # ---- looking ----
    def _capture(self, sharp: bool = False, part: tuple[int, int, int, int] | None = None) -> Image.Image:
        """The main screen. sharp = every Retina pixel, for reading small text. part: only this piece (x, y, w, h in screen points), on whichever display."""
        with self._cam:  # tools run in several threads; the capture option is a global of mss
            self._measure()
            if len(self._grabber.monitors) < 2:
                raise ActionError("no display is connected to this Mac, so there is nothing to see")
            normal = mss.darwin.IMAGE_OPTIONS
            try:
                if sharp:
                    mss.darwin.IMAGE_OPTIONS = normal & ~mss.darwin.kCGWindowImageNominalResolution
                shot = self._grabber.grab(dict(zip(("left", "top", "width", "height"), part)) if part else self._grabber.monitors[1])      # 0 is all displays together, 1 the main one
            finally:
                mss.darwin.IMAGE_OPTIONS = normal
        return Image.frombytes("RGB", shot.size, shot.rgb)

    def screenshot_image(self) -> Image.Image:
        """The whole screen in the size in which positions are given."""
        screen = self._capture()
        size = self.shot_w, self.shot_h
        return screen if screen.size == size else screen.resize(size, resample=Image.Resampling.BILINEAR)

    def settle(self, most: float = 0.6, least: float = 0.1) -> float:
        """Wait until the screen has stopped changing (two looks alike), instead of a fixed pause.
        Gives up after `most`: a video never stops. Returns the seconds waited."""
        start = self._clock()
        self._sleep(least)
        before = None
        while self._clock() - start < most:
            now = self._capture().resize((160, 100), Image.BOX).convert("L").tobytes()
            if before is not None and sum(abs(a - b) > 6 for a, b in zip(now, before)) < 24:
                break
            before = now
            self._sleep(0.05)
        return self._clock() - start

    def zoom_image(self, region) -> Image.Image:
        """A part of the screen with every pixel it has. The corners may come in any order."""
        try:
            ax, ay, bx, by = (float(v) for v in region)
        except (TypeError, ValueError):
            raise ActionError(f"a region is four numbers, [x0, y0, x1, y1]; this was {region!r}") from None
        whole = self._capture(sharp=True)
        across, down = whole.width / self.shot_w, whole.height / self.shot_h
        (left, right), (top, bottom) = sorted((ax, bx)), sorted((ay, by))
        part = whole.crop((int(left * across), int(top * down), int(right * across), int(bottom * down)))
        if min(part.size) < 2:
            raise ActionError("there is nothing in that region: its corners are too close together")
        size = _fit(*part.size)
        return part if size == part.size else part.resize(size, Image.BILINEAR)

    # ---- pointer -------------------------------------------------------------
    def _check(self, abort) -> None:
        if abort is not None and abort.is_set():
            raise HandsOff("stopped")

    def glide(self, x: float, y: float, abort=None, seconds: float | None = None, held: bool = False,
              flags: int = 0, track: Callable[[], tuple[float, float] | None] | None = None) -> tuple[float, float]:
        """Move the pointer to (x, y) in screen points along one calm curve; returns where it ended.
        Called while another glide is running, it bends that one. `track` is asked once, half way, where
        the target is by then. Raises HandsOff, with the pointer left where it was, when stopped."""
        self._check(abort)
        with self._path_lock:
            path = self._path
            if path is not None and not path.done:
                path.aim(x, y, seconds)
                mine = False
            else:
                path, mine = Glide(*self.ev.where()), True
                if abs(path.target[0] - x) < 1 and abs(path.target[1] - y) < 1:
                    return path.target  # already there: not even a twitch
                path.aim(x, y, seconds)
                self._path = path
        goal = path.target
        if not mine:  # the thread that started the movement carries it on
            while self._path is path:
                self._check(abort)
                self._sleep(FRAME / 2)
            if path.target != goal or not path.done:
                raise HandsOff("the pointer was needed elsewhere")
            return goal
        kind = Q.kCGEventLeftMouseDragged if held else Q.kCGEventMouseMoved
        (x0, *_), (y0, *_) = path.state()
        side, first, ox, oy = (0.0, 0.0) if held or not self.curved else bow(goal[0] - x0, goal[1] - y0), goal, 0.0, 0.0
        try:
            last = self._clock()
            while not path.done:
                self._sleep(FRAME)
                self._check(abort)
                now = self._clock()
                if track is not None and path._t >= path._T / 2:
                    spot, track = track(), None
                    if spot and path.target == goal and abs(spot[0] - goal[0]) + abs(spot[1] - goal[1]) > 2:
                        path.aim(*spot, max(path._T - path._t, 0.08))
                        goal = spot
                with self._path_lock:
                    px, py = path.step(now - last)
                last = now
                if path.done:
                    ox = oy = 0.0
                elif path.target == first:          # out and back again, slow at both ends
                    p = path._t / path._T
                    out = 16 * p * p * (1 - p) ** 2
                    ox, oy = side[0] * out, side[1] * out
                else:                               # the target moved: the swing dies away instead of jumping
                    ox, oy = ox * 0.8, oy * 0.8
                self.ev.mouse(kind, px + ox, py + oy, flags=flags)
        finally:
            self._path = None
        return path.target

    @contextlib.contextmanager
    def _holding(self, combo: str | None):
        """The modifier keys of `combo` are down inside the with block, which gets their flags. They always come up again."""
        down, flags = [], 0
        try:
            for name in filter(MODS.__contains__, _combo(combo)):
                down.append(name)
                flags |= MODS[name]
                self.ev.key(CODES[name], True, flags)
                self._sleep(0.008)
            yield flags
        finally:
            while down:
                name = down.pop()
                flags &= ~MODS[name]
                self.ev.key(CODES[name], False, flags)

    def _click(self, inp: dict, button: str = "left", clicks: int = 1, abort=None) -> None:
        down, up, btn = BUTTONS[button]

        def go(flags: int) -> None:
            spot = inp.get("coordinate")
            x, y = self.ev.where() if spot is None else self.glide(*self.to_logical(spot), abort, track=inp.get("track"))
            self._sleep(0.02)  # hover styles and menus notice the pointer first
            self._check(abort)
            for n in range(1, clicks + 1):
                self.ev.mouse(down, x, y, btn, n, flags)
                try:
                    self._sleep(0.03)
                finally:  # a button never stays down
                    self.ev.mouse(up, x, y, btn, n, flags)
                self._sleep(0.03)
        with self._holding(inp.get("text")) as held:
            go(held)

    def _drag(self, inp: dict, abort=None) -> None:
        (sx, sy), (ex, ey) = (self.to_logical(inp.get(end)) for end in ("start_coordinate", "coordinate"))
        down, up, btn = BUTTONS["left"]

        def go(flags: int) -> None:
            self.glide(sx, sy, abort)
            self._sleep(0.03)
            self._check(abort)
            self.ev.mouse(down, sx, sy, btn, 1, flags)
            try:
                self._sleep(0.06)  # apps start a drag only after the press has settled
                far = ((ex - sx) ** 2 + (ey - sy) ** 2) ** 0.5
                self.glide(ex, ey, abort, seconds=max(0.25, 2 * glide_time(far)), held=True, flags=flags)
                self._sleep(0.06)
            finally:
                self.ev.mouse(up, *self.ev.where(), btn, 1, flags)
        with self._holding(inp.get("text")) as held:
            go(held)

    def _scroll(self, direction: str, amount: float, abort=None, flags: int = 0) -> None:
        """Roll the page smoothly: small pixel steps that speed up and slow down, never a line jump."""
        total = max(1.0, float(amount)) * WHEEL
        T = min(1.1, 0.22 + total / 1500)              # "you keep jumping, do it smoothly"
        sign = 1 if direction in ("up", "left") else -1
        sent, t, last = 0, 0.0, self._clock()
        while sent < total:
            self._sleep(FRAME)
            self._check(abort)
            now = self._clock()
            t, last = min(T, t + min(now - last, 1.5 * FRAME)), now
            s = t / T
            due = round(total * s ** 3 * (10 - 15 * s + 6 * s * s))
            if due > sent:
                step = sign * (due - sent)
                self.ev.wheel(*((step, 0) if direction in ("up", "down") else (0, step)), flags)
                sent = due

    # ---- drawing with the pointer ----
    def stroke(self, points, step=4.0, delay=0.004, abort=None) -> None:
        """One line drawn by hand: down at the first point, along all the others, up. Curves keep their small steps; along a straight
        line the drawing app needs no more than a point now and then, and to a stroke that starts right here the hand need not travel.
        (Drawing used to be the longest of all her work.)"""
        if len(points) < 2:
            raise ActionError("a line needs a beginning and an end: two points or more")
        corners = [self.to_logical(p) for p in points]
        dense = corners[:1]
        for goal in corners[1:]:
            begin = dense[-1]
            dx, dy = goal[0] - begin[0], goal[1] - begin[1]
            far = (dx * dx + dy * dy) ** 0.5
            parts = max(1, int(far / (12.0 if far > 24 else step)))
            dense.extend((begin[0] + dx * k / parts, begin[1] + dy * k / parts) for k in range(1, parts))
            dense.append(goal)
        down, up, btn = BUTTONS["left"]
        here = self.ev.where()
        if here and ((here[0] - dense[0][0]) ** 2 + (here[1] - dense[0][1]) ** 2) ** 0.5 <= 16:
            self._check(abort)
            self.ev.mouse(Q.kCGEventMouseMoved, *dense[0], btn)
            self._sleep(0.008)
        else:
            self.glide(*dense[0], abort)
        self._sleep(0.012)
        at = dense[0]
        self.ev.mouse(down, *at, btn)
        try:
            self._sleep(0.012)
            for at in dense[1:]:
                self._check(abort)
                self.ev.mouse(Q.kCGEventLeftMouseDragged, *at, btn)
                self._sleep(delay)
        finally:
            self.ev.mouse(up, *at, btn)
        self._sleep(0.012)

    # ---- keyboard ------------------------------------------------------------
    def _press(self, keys: list[str]) -> None:
        *mods, key = keys
        flags = 0
        for m in mods:
            if m not in MODS:
                raise ActionError(f"unknown modifier {m!r}")
            flags |= MODS[m]
        if key == "delete" and "command" in mods:
            key = "backspace"  # what every Mac menu means by Cmd+Delete
        try:
            own = keyboards.place(key.lower() if mods else key, "command" in mods) if len(key) == 1 else None
        except keyboards.Unknown as e:
            raise ActionError(str(e)) from None
        if own and own[1] and "shift" not in mods:
            mods, flags = [*mods, "shift"], flags | MODS["shift"]
        if len(key) == 1 and key not in CODES and not own:
            if key in SHIFTED:
                key, mods, flags = SHIFTED[key], [*mods, "shift"], flags | MODS["shift"]
            elif key.lower() in CODES:  # 'super+T' is Cmd+T, a lone 'T' is a capital
                if not mods:
                    mods, flags = ["shift"], MODS["shift"]
                key = key.lower()
            elif not mods:
                return self.ev.text(key)  # a letter of another alphabet
        if own:
            code = own[0]
        elif key in MODS:
            code, flags = CODES[key], flags | MODS[key]
        elif (code := CODES.get(key)) is None:
            raise ActionError(f"unknown key {key!r}")

        def go(_flags: int) -> None:
            self.ev.key(code, True, flags)
            try:
                self._sleep(0.012)
            finally:
                self.ev.key(code, False, flags if key not in MODS else flags & ~MODS[key])
            self._sleep(0.008)
        with self._holding("+".join(dict.fromkeys(mods))) as held:
            go(held)

    def _write(self, text: str, abort=None, size: int = 0) -> None:
        """Type by sending the characters themselves, so any layout and any alphabet comes out right. size: letters in one key event."""
        size = size or (1 if len(text) <= TYPED_MAX else 16)
        for n, line in enumerate(text.replace("\r\n", "\n").split("\n")):
            if n:
                self._press(["return"])
            for m, part in enumerate(line.split("\t")):
                if m:
                    self._press(["tab"])
                i = 0
                while i < len(part):
                    self._check(abort)
                    j = i + size
                    while j < len(part) and (unicodedata.combining(part[j]) or part[j] in "\u200d\ufe0f"
                                             or part[j - 1] == "\u200d"):
                        j += 1  # never split a letter from its marks, or a joined emoji
                    self.ev.text(part[i:j])
                    i = j
                    self._sleep(0.006)

    def by_hand(self, text: str, abort=None, quick: bool = False, careful: bool = False) -> None:
        """Type like a person: the right keyboard for each language, a living rhythm, a breath after a word and a longer one after a
        sentence. A long text goes faster, so that nobody waits more than about three seconds; quick: about one, the answers of a form;
        careful: slow enough to follow every word."""
        rnd, n = random.Random(), max(1, len(text))
        beat = min(0.018 if quick else 0.045, max(0.005, (1.0 if quick else 2.6) / n / 1.35)) * (max(1.6, pace(0.4)) if careful else pace(0.4))
        drift, before = 1.0, ""
        try:
            for lang, words in keyboards.pieces(text):
                self.boards.use(lang)
                i = 0
                while i < len(words):
                    self._check(abort)
                    j = i + 1
                    while j < len(words) and (unicodedata.combining(words[j]) or words[j] in "\u200d\ufe0f" or words[j - 1] == "\u200d"):
                        j += 1
                    c, i = words[i:j], j
                    if c in "\n\t":
                        self._press(["return" if c == "\n" else "tab"])
                    else:
                        k = self.boards.key(lang, c)
                        self.ev.text(c, *((k[0], MODS["shift"] if k[1] else 0) if k else (0, 0)))
                    drift += (1 - drift) * 0.2 + rnd.uniform(-0.12, 0.12)
                    wait = beat * drift * rnd.uniform(0.7, 1.3)
                    wait *= 0.6 if c == before else 2.6 if c in ".!?؟\n" else 1.9 if c in ",،:;؛" else 1.45 if c == " " else 1.0
                    self._sleep(max(0.004, wait))
                    before = c
        finally:
            self.boards.back()

    def _type(self, text: str, abort=None, hand: bool | str = False, way: str = "") -> None:
        """way: clipboard, batched or single, chosen by insert.py; without it by the length of the text."""
        self._check(abort)
        if hand and len(text) <= BY_HAND:
            return self.by_hand(text, abort, hand == "quick", hand == "careful")
        if way in ("batched", "single"):
            return self._write(text, abort, 16 if way == "batched" else 1)
        if way != "clipboard" and "\n" not in text and (len(text) <= TYPED_MAX or _in_terminal()):
            return self._write(text, abort)          # Claude Code in the Terminal takes every typed word and no Cmd+V at all
        pb = self._pb
        if pb is None:
            from AppKit import NSPasteboard
            pb = NSPasteboard.generalPasteboard()
        saved = pasteboard_save(pb)
        if saved is None:  # can't be put back afterwards, so his clipboard is left alone
            return self._write(text, abort)
        from Foundation import NSData, NSString
        utf8 = text.encode()
        mine = pasteboard_put(pb, [{"public.utf8-plain-text": NSData.dataWithBytes_length_(utf8, len(utf8)),
                                    **{t: NSData.data() for t in PASSING}}])
        try:
            before = self._field_text()
            self._press(["command", "v"])
            self._pasted(before, text)
        finally:
            if pb.changeCount() == mine:  # unless something was copied meanwhile: that is newer
                pasteboard_put(pb, saved)

    def _pasted(self, before: str | None, text: str) -> None:
        """Wait until the app has really taken the text: putting the old contents back too early would
        paste those instead. A field that can't be read gets a fixed, generous moment."""
        start, tail = self._clock(), "".join(text.split())[-24:]
        while (waited := self._clock() - start) < (0.4 if before is None else 2.5):
            self._sleep(0.02)
            now = self._field_text() if before is not None else None
            if now is not None and now != before and tail in "".join(now.split()):
                return
            if waited > 1.0 and now is not None and now != before:
                return  # it changed, only not letter for letter (smart quotes, a rich editor)

    # ---- one door for all of it ----
    def run(self, name: str, inp: dict, abort) -> str:
        """Do one action by its name. Returns what there is to say about it, mostly just "OK"."""
        do = getattr(self, f"_do_{name}", None)
        if do is None:
            raise ActionError(f"there is no action called {name!r}")
        return do(inp, abort) or "OK"

    def _go_if_told(self, inp: dict, abort) -> None:
        if (spot := inp.get("coordinate")) is not None:
            self.glide(*self.to_logical(spot), abort)

    def _do_left_click(self, inp, abort): self._click(inp, "left", 1, abort)
    def _do_right_click(self, inp, abort): self._click(inp, "right", 1, abort)
    def _do_middle_click(self, inp, abort): self._click(inp, "middle", 1, abort)
    def _do_double_click(self, inp, abort): self._click(inp, "left", 2, abort)
    def _do_triple_click(self, inp, abort): self._click(inp, "left", 3, abort)
    def _do_left_click_drag(self, inp, abort): self._drag(inp, abort)

    def _do_mouse_move(self, inp, abort):
        self.glide(*self.to_logical(inp.get("coordinate")), abort)

    def _do_left_mouse_down(self, inp, abort): self._button(0)
    def _do_left_mouse_up(self, inp, abort): self._button(1)

    def _button(self, which: int) -> None:
        self.ev.mouse(BUTTONS["left"][which], *self.ev.where(), BUTTONS["left"][2])

    def _do_cursor_position(self, inp, abort):
        return "X={}, Y={}".format(*self.to_shot(*self.ev.where()))

    def _do_scroll(self, inp, abort):
        way = inp.get("scroll_direction", "down")
        if way not in {"up", "down", "left", "right"}:
            raise ActionError(f"scrolling goes up, down, left or right, not {way!r}")
        self._go_if_told(inp, abort)
        with self._holding(inp.get("text")) as flags:
            self._scroll(way, inp.get("scroll_amount", 3), abort, flags)

    def _do_type(self, inp, abort):
        words = inp.get("text")
        if not isinstance(words, str):
            raise ActionError("typing needs the words, as text")
        self._type(words, abort, inp.get("hand") or False, str(inp.get("way") or ""))

    def _do_key(self, inp, abort):
        keys = _combo(inp.get("text"))
        if not keys:
            raise ActionError("name the key to press, like 'Return' or 'super+t'")
        times = int(inp.get("repeat", 1))
        for _ in range(min(max(times, 1), 100)):
            self._check(abort)
            self._press(keys)

    def _do_hold_key(self, inp, abort):
        keys = _combo(inp.get("text"))
        cmd = "command" in keys
        codes = [own[0] if (own := keyboards.place(k, cmd)) and not own[1] else CODES[k] for k in keys if k in CODES]
        flags = sum(MODS[k] for k in set(keys) if k in MODS)
        for c in codes:
            self.ev.key(c, True, flags)
        try:
            self._do_wait(inp, abort)
        finally:
            for c in reversed(codes):
                self.ev.key(c, False, 0)

    def _do_wait(self, inp, abort):
        secs = float(inp.get("duration", 1))
        abort.wait(secs if secs < 300 else 300)
