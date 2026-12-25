"""Playing: one turn on a board, keys held down, and a small fast loop that reacts without the mind.

The mind needs a second or more to look and decide. That is fine for a turn and far too slow for a jump, so
for those she sets a few rules ("when this spot turns dark, press space") and the loop here follows them,
looking about 60 times a second. Every key that went down comes up again, whatever happens; and the
loop ends by itself when another app comes to the front, so no key ever lands in Dev's work.

Offline and casual games only. In games against other people such help is cheating, so those are refused.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import numpy as np

import actions as A
import keyboards
from routines import Refused

LONGEST = 60.0
CODES = A.KEYCODES | {"shift": 56, "ctrl": 59, "alt": 58, "enter": 36, "esc": 53}
_CHEAT = re.compile(r"counter.?strike|\bcs2\b|valorant|fortnite|league of legends|dota|overwatch|apex legends|call of duty|pubg|"
                    r"rainbow six|rocket league|roblox|world of warcraft|destiny 2|genshin|among us|hearthstone|pokerstars|poker|casino|"
                    r"betting|kamelna|كملنا", re.I)
_LIVE = re.compile(r"chess\.com/(game/live|play/online|live|game/daily|tournament|puzzles?/(rush|battle))|lichess\.org/(tournament|racer|storm)|"
                   r"krunker\.io|agar\.io|slither\.io|boardgamearena\.com", re.I)
_LICHESS_GAME = re.compile(r"lichess\.org/(?!training|analysis|practice)[A-Za-z0-9]{8}([A-Za-z0-9]{4})?(/|$|#|\?)")


def allowed(app: str, url: str = "", title: str = "", opponent: str = "") -> None:
    if opponent and not re.search(r"computer|bot|nobody|alone|dev|solo", opponent, re.I) \
            or _CHEAT.search(f"{app} {title}") or _LIVE.search(url) or _LICHESS_GAME.search(url) and not opponent:
        raise Refused("That is a game against other people, or for money. Playing it with my help is cheating there, so I don't. "
                      "Against the computer, or alone, any time. (On lichess against the computer, say opponent='computer'.)",
                      "هذي لعبة ضد ناس أو بفلوس، ومساعدتي فيها غش، فما ألعبها. ضد الكمبيوتر أو لحالك، أبشر.")


# ---- the board ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Board:
    """A grid on the screen, in screenshot pixels. Cells count from the top left, from 1: [column, row]."""
    x0: float
    y0: float
    x1: float
    y1: float
    cols: int
    rows: int
    flip: bool = False   # chess with black at the bottom

    def cell(self, at) -> tuple[int, int]:
        if isinstance(at, str):
            m = re.fullmatch(r"([a-z])(\d{1,2})", at.strip().lower())
            if not m:
                raise Refused(f"I don't know the square {at!r}.", "ما أعرف هالمربع.")
            c, r = ord(m[1]) - 96, self.rows + 1 - int(m[2])
            c, r = (self.cols + 1 - c, self.rows + 1 - r) if self.flip else (c, r)
        else:
            c, r = int(at[0]), int(at[1])
        if not (1 <= c <= self.cols and 1 <= r <= self.rows):
            raise Refused(f"{at} is outside the board of {self.cols} by {self.rows}.", "هذا برا اللوح.")
        return c, r

    def center(self, at) -> tuple[float, float]:
        c, r = self.cell(at)
        return self.x0 + (c - 0.5) * (self.x1 - self.x0) / self.cols, self.y0 + (r - 0.5) * (self.y1 - self.y0) / self.rows

    def name(self, c: int, r: int) -> str:
        if self.cols == self.rows == 8:
            cc, rr = (9 - c, r) if self.flip else (c, 9 - r)
            return f"{chr(96 + cc)}{rr}"
        return f"[{c},{r}]"

    def changed(self, a: np.ndarray, b: np.ndarray, least: float = 9.0) -> list[str]:
        """Which cells look different between two pictures of the board."""
        d = np.abs(a.astype(np.int16) - b.astype(np.int16)).mean(axis=2)
        h, w = d.shape
        out = []
        for r in range(self.rows):
            for c in range(self.cols):
                part = d[r * h // self.rows:(r + 1) * h // self.rows, c * w // self.cols:(c + 1) * w // self.cols]
                if part.size and part.mean() > least:
                    out.append(self.name(c + 1, r + 1))
        return out


def moves(raw, board: Board | None) -> list[tuple]:
    """What to do, checked before anything is touched: ("click", xy) | ("drag", xy, xy) | ("key", name) | ("type", text)."""
    out = []
    for m in raw if isinstance(raw, list) else [raw]:
        if isinstance(m, str):
            two = re.fullmatch(r"([a-z]\d{1,2})[-x ]?([a-z]\d{1,2})([qrbn])?", m.strip().lower())
            m = {"from": two[1], "to": two[2]} if two else {"click": m}
        if not isinstance(m, dict) or not m:
            raise Refused(f"I don't understand the move {m!r}.", "ما فهمت الحركة.")
        if "key" in m:
            chord(m["key"])
            out += [("key", m["key"])] * max(1, min(int(m.get("repeat", 1)), 50))
        elif "type" in m:
            out.append(("type", str(m["type"])))
        elif board is None:
            raise Refused("For squares I need the board: region and grid.", "أحتاج مكان اللوح.")
        elif "from" in m:
            a, b = board.center(m["from"]), board.center(m["to"])
            out += [("drag", a, b)] if m.get("drag") else [("click", a), ("click", b)]
        else:
            out.append(("click", board.center(m["click"])))
    if len(out) > 60:
        raise Refused("That's too much for one turn.", "هذا كثير على دور واحد.")
    return out


def settle(grab, before: np.ndarray, seconds: float, stop, still: float = 0.45, clock=time.monotonic, sleep=time.sleep) -> tuple[np.ndarray, bool]:
    """Wait until the board has changed and then stands still. (picture, did it change)"""
    end, last, since, changed = clock() + seconds, before, clock(), False
    while clock() < end and not stop.is_set():
        now = grab()
        if float(np.abs(now.astype(np.int16) - last.astype(np.int16)).mean()) > 0.25:
            changed, since = True, clock()
        elif changed and clock() - since >= still:
            return now, True
        last = now
        sleep(0.05)
    return last, changed


# ---- keys ------------------------------------------------------------------------------------------------------------
def chord(text: str) -> list[int]:
    """"right+space" -> key codes. Never Cmd: a held Cmd turns a game key into a menu command."""
    names = [{"arrowleft": "left", "arrowright": "right", "arrowup": "up", "arrowdown": "down", " ": "space", "option": "alt",
              "control": "ctrl"}.get(k, k) for k in str(text).lower().split("+") if k]
    if not names or any(n not in CODES for n in names):
        raise Refused(f"I don't know the key {text!r}. Letters, digits, arrows, space, return, shift.", "ما أعرف هالزر.")
    own = [keyboards.place(n, False) for n in names]          # a key that needs shift there (a French 1) is meant by its place
    return [k[0] if k and not k[1] else CODES[n] for k, n in zip(own, names)]


def plan(keys: str, seconds: float = 0.5) -> list[tuple[list[int], float]]:
    """"right 1.2, right+space 0.3, left" -> what to hold one after the other; no number = `seconds`."""
    out = []
    for p in filter(None, (p.strip() for p in str(keys).split(","))):
        m = re.fullmatch(r"(\S+)(?:\s+(\d+(?:\.\d+)?)\s*s?)?", p)
        if not m:
            raise Refused(f"I don't understand {p!r}. Like this: right 1.2, right+space 0.3", "ما فهمت الأزرار.")
        out.append(([] if m[1].lower() in ("wait", "none") else chord(m[1]), float(m[2] or seconds)))
    if not out or sum(s for _, s in out) > LONGEST:
        raise Refused(f"Between one key and {LONGEST:.0f} seconds in all.", "المدة طويلة.")
    return out


class Keys:
    """Keys that are down now. A key two holds share stays down between them, so running and jumping is smooth."""

    def __init__(self, send, still_there=lambda: True) -> None:
        self.send, self.ok, self.down = send, still_there, []

    def hold(self, codes: list[int]) -> None:
        for c in [c for c in self.down if c not in codes]:
            self.send(c, False)
            self.down.remove(c)
        for c in codes:
            if c not in self.down:
                self.send(c, True)
                self.down.append(c)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.hold([])


def play_keys(steps, keys: Keys, stop, clock=time.monotonic, sleep=time.sleep) -> str:
    with keys:
        for n, (codes, secs) in enumerate(steps):
            keys.hold(codes)
            end, look = clock() + secs, 0.0
            while (left := end - clock()) > 0:
                if stop.is_set():
                    return "Stopped, all keys are up."
                if clock() >= look:  # asking costs a few ms, so not at every beat
                    if not keys.ok():
                        return f"Another app came to the front, so I let go after {n} of {len(steps)}."
                    look = clock() + 0.25
                sleep(min(left, 0.01))
    return "OK"


# ---- the loop that reacts -----------------------------------------------------------------------------------------------
@dataclass
class Rule:
    box: tuple[int, int, int, int]   # inside the picture the loop takes
    when: str
    codes: list[int]
    color: np.ndarray | None = None
    near: float = 60.0
    share: float = 0.08
    hold: float = 0.05
    rest: float = 0.12
    ref: np.ndarray | None = None
    until: float = 0.0               # the key is down until then
    ready: float = 0.0               # and may go down again from then on
    hits: int = 0

    def true(self, img: np.ndarray) -> bool:
        x0, y0, x1, y1 = self.box
        part = img[y0:y1, x0:x1].astype(np.int16)
        if self.when in ("color", "no_color"):
            share = float((np.abs(part - self.color).sum(axis=2) <= self.near).mean())
            return share >= self.share if self.when == "color" else share < self.share
        if self.when in ("dark", "light"):
            grey = part.mean(axis=2)
            return float(((grey < 90) if self.when == "dark" else (grey > 170)).mean()) >= self.share
        if self.ref is None:         # "change": different from how the spot looked at the start
            self.ref = part
            return False
        return float((np.abs(part - self.ref).sum(axis=2) > self.near).mean()) >= self.share


def rules(raw: list[dict], scale: float = 1.0) -> tuple[tuple[int, int, int, int], list[Rule]]:
    """(the piece of screen that holds all the spots, in screenshot pixels; the rules inside its picture)."""
    if not raw or len(raw) > 8:
        raise Refused("One to eight rules.", "من قاعدة إلى ثمان.")
    boxes = []
    for r in raw:
        b = [float(x) for x in r.get("region") or []]
        if len(b) != 4 or b[2] - b[0] < 2 or b[3] - b[1] < 2:
            raise Refused("Each rule needs a region [x0, y0, x1, y1].", "كل قاعدة تحتاج مكان.")
        boxes.append(b)
    X, Y = min(b[0] for b in boxes), min(b[1] for b in boxes)
    out = []
    for r, b in zip(raw, boxes):
        when = str(r.get("when", "change"))
        if when not in ("color", "no_color", "dark", "light", "change"):
            raise Refused("when is color, no_color, dark, light or change.", "ما أعرف هالشرط.")
        color = None
        if "color" in when:
            if not (m := re.fullmatch(r"#?([0-9a-fA-F]{6})", str(r.get("color", "")))):
                raise Refused("That rule needs a color like #ff3300.", "القاعدة تحتاج لون.")
            color = np.array([int(m[1][i:i + 2], 16) for i in (0, 2, 4)], np.int16)
        lo = [int((b[0] - X) * scale), int((b[1] - Y) * scale)]
        hi = [max(lo[0] + 1, int((b[2] - X) * scale)), max(lo[1] + 1, int((b[3] - Y) * scale))]
        out.append(Rule((*lo, *hi), when, chord(r.get("key", "space")), color, float(r.get("tolerance", 60)), float(r.get("share", 0.08)),
                        min(5.0, float(r.get("hold", 0.05))), float(r.get("rest", 0.12))))
    return (int(X), int(Y), int(max(b[2] for b in boxes)), int(max(b[3] for b in boxes))), out


@dataclass
class Played:
    why: str = "time is up"
    looks: int = 0
    seconds: float = 0.0
    slowest: float = 0.0
    hits: list[int] = field(default_factory=list)


def react(grab, rs: list[Rule], keys: Keys, seconds: float, stop, end_still: float = 0.0, clock=time.monotonic, sleep=time.sleep) -> Played:
    """Look, press, look again. end_still: stop when nothing moved for that long (game over)."""
    out, start = Played(), clock()
    end, look, last, moved = start + min(seconds, LONGEST), start + 0.25, None, start
    with keys:
        while (t := clock()) < end:
            if stop.is_set():
                out.why = "stopped"
                break
            if t >= look:
                if not keys.ok():
                    out.why = "another app came to the front"
                    break
                look = t + 0.25
            img = grab()
            for r in rs:
                if clock() >= r.ready and r.true(img):
                    r.until = clock() + r.hold
                    r.ready = r.until + r.rest
                    r.hits += 1
            now = clock()
            keys.hold(list(dict.fromkeys(c for r in rs if r.until > now for c in r.codes)))
            if end_still:
                if last is None or np.abs(img.astype(np.int16) - last).mean() > 0.2:
                    moved = now
                elif now - moved > end_still:
                    out.why = "nothing moves any more"
                    break
                last = img.astype(np.int16)
            out.looks += 1
            out.slowest = max(out.slowest, clock() - t)
            if (left := 0.008 - (clock() - t)) > 0:
                sleep(left)
    out.seconds, out.hits = clock() - start, [r.hits for r in rs]
    return out
