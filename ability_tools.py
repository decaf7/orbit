"""What she can do beyond pointing and typing: know-how when she needs it, downloads, installs, players, games.

register(mcp, hands) adds them to her tool server; NAMES lists them. The work is in downloader.py, app_installer.py,
player.py and games.py, the know-how in abilities/*.md (read only when asked for, so her prompt stays small).
"""
from __future__ import annotations

import difflib
import functools
import inspect
import io
import os
import re
import shutil
import threading
import time
from contextlib import nullcontext
from pathlib import Path

import anyio

import app_installer
import downloader
import games
import options
import player as players
from actions import norm
from routines import Refused

NAMES = ("how_to", "download", "downloads", "install_app", "get_app", "player", "play_turn", "hold_keys", "react_keys")
ABILITIES = Path(__file__).resolve().parent / "abilities"
_hands = None  # mac_mcp's, set by register(): one pair of hands for every tool
_allowed = None  # its questions before a click, a key or a word that pays, sends or runs something
_board = None  # and its look at the window of a game, before a click


# ---- know-how ---------------------------------------------------------------------------------------------------
_ONLY_IF = re.compile(r"(?ms)^\[if ([^\]\n]+)\]\n(.*?)^\[end\]\n?")      # lines in a note that count only on a Mac that has this file, app or command
_PLACES = os.pathsep.join((os.environ.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin"))


def _here(what: str) -> bool:
    return Path(what).expanduser().exists() if "/" in what else shutil.which(what, path=_PLACES) is not None


def _topics() -> dict[str, tuple[str, set[str], str]]:
    """file name -> (title, its words, text without the word line)."""
    out = {}
    for p in sorted(ABILITIES.glob("*.md")):
        head, words, text = (p.read_text() + "\n\n").split("\n", 2)
        keys = {norm(w) for w in words.removeprefix("words:").split(",")} | {norm(p.stem)}
        text = _ONLY_IF.sub(lambda m: m[2] if _here(m[1]) else "", text)
        out[p.stem] = (head.lstrip("# "), keys - {""}, f"{head}\n{text.strip()}")
    return out


def _bare(w: str) -> str:
    """Without the small Arabic words that stick to the front, and without a plural s."""
    w = re.sub(r"^(وال|بال|لل|ال)(?=\S{3})", "", w)
    return w[:-1] if len(w) > 3 and w.endswith("s") and w.isascii() else w


COMMON = {"file", "ملف", "page", "صفحة", "run", "app", "تطبيق"}  # they turn up in every kind of request


def _score(asked: str, keys: set[str]) -> float:
    words, best = [_bare(w) for w in asked.split()], 0.0
    for k in keys:
        ks = [_bare(w) for w in k.split()]
        if len(ks) > 1:
            best += 3.0 * (" ".join(ks) in " ".join(words))
        elif ks[0] in words:
            best += 1.0 if ks[0] in COMMON else 2.0
        elif len(ks[0]) > 4:  # "downloading", "سبوتيفاي" with a letter off
            near = any(len(w) > 3 and (w.startswith(ks[0][:5]) and w.isascii() or difflib.SequenceMatcher(None, w, ks[0]).ratio() > 0.82)
                       for w in words)
            best += 1.5 * near
    return best


def how_to(topic: str = "") -> str:
    """Your own notes on doing something well on this Mac: the quickest reliable route, exact commands and links, how to
    check it worked. Read them BEFORE a task you haven't done in this conversation: browsing, downloading, watching,
    music, writing songs and texts, social media, game mods, hard questions, files, documents and sheets, images and PDFs, mail and chat, settings, notes, terminal, drawing, games.
    topic: a few words, English or Arabic ("watch netflix", "حمل برنامج"). Empty = the list."""
    all_ = _topics()
    menu = "I have notes on: " + "; ".join(f"{k} ({t})" for k, (t, _, _) in all_.items()) + "."
    asked = norm(topic)
    if not asked:
        return menu
    ranked = sorted(((_score(asked, keys), k) for k, (_, keys, _) in all_.items()), reverse=True)
    if not ranked or ranked[0][0] <= 0:
        return f"Nothing on that. {menu}"
    also = [k for s, k in ranked[1:3] if s >= 2 and s >= ranked[0][0] * 0.6]
    return all_[ranked[0][1]][2] + (f"\n\n(See also: {', '.join(also)})" if also else "")


# ---- downloads ------------------------------------------------------------------------------------------------------
def _state(s: dict) -> str:
    name, got, total = s["name"] or s["url"][:80], downloader.size(s["got"]) if s["got"] else "0", s["total"]
    if s["state"] == "done":
        return f"{name}: done, {got}, at {s['path']}" + (f" (careful: {s['note']})" if s["note"] else "")
    how = f"{got} of {downloader.size(total)}, {s['got'] * 100 // total}%" if total else got
    return f"{name}: {s['state']}, {how}" + (f", {s['note']}" if s["note"] else "") + f" (id {s['id']})"


def download(url: str, name: str = "", open_after: bool = False, lang: str = "en", sha256: str = "") -> str:
    """Download a file from its direct http(s) address into Dev's Downloads. Runs by itself, goes on after a broken line,
    checks what arrived, and you tell him by yourself when it is there: don't wait for it, go on talking. The address
    must be the file, not a page about it. Only official sources. The same address again continues one that broke off.
    name: what to call it (the ending is added). open_after: open it when done, only for documents, pictures, music and
    video. lang: ar or en, for what you say then. sha256: the maker's checksum, if the page gives one. It never runs or
    installs anything; for an app, install_app comes after, if Dev asked for that app."""
    import safety
    if safety.tells(url) and not safety.ask_user(safety.ask_address(url)):
        return "Not downloaded: that address carries something of his, and he did not allow it. Don't fetch it another way."
    s = downloader.start(url, name, open_after, lang, sha256)
    if s["state"] == "failed":
        return f"It didn't work: {s['note']}"
    if s["state"] == "done":
        return f"It is there already. {_state(s)}"
    if not s["name"]:
        return f"Started; the site is slow to answer (id {s['id']}). You will tell the user when it's done."
    big = f", {downloader.size(s['total'])}" if s["total"] else ""
    no = " It won't open by itself: that kind of file the user opens." if open_after and Path(s["name"]).suffix.lower() not in downloader.OPENABLE else ""
    return f"Downloading {s['name']}{big} (id {s['id']}). You will tell the user by yourself when it's done.{no}"


def downloads(cancel: str = "") -> str:
    """What is downloading now, also in Safari and Chrome, with how far it is, and the newest finished files with their
    paths. cancel: an id, part of the name, or "all", for downloads you started."""
    head = ""
    if cancel:
        gone = downloader.cancel(cancel)
        head = f"Cancelled: {', '.join(s['name'] or s['url'] for s in gone)}.\n" if gone else "None of mine is called that.\n"
        time.sleep(1.0 if gone else 0)
    mine = downloader.states()
    parts, done = downloader.folder_now()
    own = {Path(s["part"]).stem for s in mine if s["part"]}
    now = [_state(s) for s in mine if s["state"] in ("running", "installing", "broken off")]
    now += [f"{n}: in the browser, {downloader.size(g) if g else 'just started'}" + (f" of {downloader.size(t)}, {g * 100 // t}%" if t else "")
            for n, g, t in parts if n not in own]
    bad = [_state(s) for s in mine if s["state"] == "failed" and time.time() - s["updated"] < 86400][:3]
    fresh = [f"{p.name}" + ("" if p.is_dir() else f", {downloader.size(p.stat().st_size)}") + time.strftime(", %a %H:%M", time.localtime(p.stat().st_ctime))
             for p in done]
    return head + "Now: " + ("; ".join(now) or "nothing") + (f"\nFailed: {'; '.join(bad)}" if bad else "") + \
        f"\nNewest in {downloader.INTO}: " + ("; ".join(fresh) or "nothing")


def install_app(path: str, name: str = "", replace: bool = False) -> str:
    """Install an app from a .dmg or .zip (or a loose .app) into Applications. Only when Dev asked for that app. It checks
    the maker's signature and that Apple has checked it, and refuses otherwise: then tell Dev why and stop, never look for
    a way round. name: which app, if there are several. replace: update one that is there (the old one goes to the Trash).
    A .pkg is only opened for Dev, because it needs his password. Check that the maker in the answer is the real one."""
    if not options.may_install(name or Path(path).stem):
        return "Nothing was installed: he didn't ask for that. Ask him whether you should install it, and do it only on his yes."
    return app_installer.install(path, name, replace)


def get_app(name: str, install: bool = False, lang: str = "en") -> str:
    """An app Dev named that isn't on his Mac: finds the maker's own download in one step. name: its full name in Latin letters. install=false
    only looks it up: tell him it isn't there and offer to install it. install=true only after his yes to exactly that question, or when "install X" was his order; "open X" and "do it" are none. It is
    downloaded, checked and put into Applications by itself, and you tell him by yourself when it's done. Don't wait for it, go on with
    whatever he wants; downloads() says how far it is. lang: ar or en, for what you say then."""
    import actions
    import app_catalog
    if (t := actions.resolve(name, ("app",))) and _same_app(name, t.name):
        return f"{t.name} is on his Mac already. Open it."
    c = app_catalog.find(name)
    if c["app"] and (app_installer.APPS / f"{c['app']}.app").exists():
        return f"{c['name']} is on his Mac already, as “{c['app']}”. Open it."
    about = f"{c['name']} {c['version']}, from {c['site']}: {c['what']}"
    if install and not options.may_install(name):
        return (f"Nothing was installed: he didn't ask for that. {about}. Say in one short sentence that it isn't on his Mac and ask whether you should install it. "
                "Only on his yes to exactly that: get_app again with install=true.")
    if not install:
        return f"Not on his Mac. {about}. Say in one short sentence that it isn't there and offer to install it. On his yes: get_app again with install=true."
    s = downloader.start(c["url"], "" if Path(c["url"].split("?")[0]).suffix.lower() in (".dmg", ".zip", ".pkg") else c["name"], False, lang, c["sha256"],
                    install={"app": c["app"], "name": c["name"]})
    if s["state"] == "failed":
        return f"It didn't work: {s['note']}"
    big = f", {downloader.size(s['total'])}" if s["total"] else ""
    return (f"{about}. Downloading now{big}, then it installs by itself (id {s['id']})." + (" At the end its installer asks for the user's password." if c["pkg"] else "")
            + " You will tell him by yourself when it's done: one short word now, then go on with other things.")


def _same_app(said: str, name: str) -> bool:
    a, b = (re.sub(r"[^a-z0-9\u0621-\u064a]+", "", x.lower().replace(" app", "")) for x in (said, name))
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() > 0.9 or not re.search(r"[a-z]", a)


# ---- players and games --------------------------------------------------------------------------------------------------
def player(action: str, value: str = "", app: str = "") -> str:
    """Remote control for the video or music that is open: YouTube, Netflix and others in the browser, Stremio, TV, Spotify,
    Music, QuickTime. action: status | play | pause | seek_by (value: seconds, or -30, "1m") | seek_to ("12:30") |
    subtitles (on/off) | fullscreen (on/off) | next | previous | speed ("1.5") | skip (intro or a skippable ad).
    app: only when it isn't the one in front. The answer says how it was done; "check" means look before you say so."""
    with _hands() if _hands else nullcontext():
        return players.control(action, value, app)


class Stop:
    """Called off by his word: the tool call is dropped, and the thread sees it at its next look."""

    def __init__(self) -> None:
        self.cancel, self.since = threading.Event(), time.time()

    def is_set(self) -> bool:
        from options import halted
        if halted(self.since):
            self.cancel.set()
        return self.cancel.is_set()

    def wait(self, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while not self.is_set() and (left := end - time.monotonic()) > 0:
            self.cancel.wait(min(left, 0.03))
        return self.is_set()


class Screen:
    """The screen she works on: a quick look at a piece of it, clicks in screenshot pixels, keys for its app."""

    def __init__(self, opponent: str = "") -> None:
        import mss
        import virtual_display
        self.sct = getattr(mss, "MSS", mss.mss)()
        self.desk = virtual_display if virtual_display.active() else None
        if self.desk:
            self.app, self.pid = virtual_display.current()
            url = title = ""
        else:
            from computer import Computer
            self.comp, self.pid = Computer(), games.A.front_pid()
            self.app = games.A._name(self.pid)
            url = players._url(self.app) if self.app in games.A.CHROMIUM | {"Safari"} else ""
            title = next((w["title"] for w in games.A.windows() if w["front"]), "")
        if not self.pid:
            raise Refused("There's no game open.", "ما فيه لعبة مفتوحة.")
        games.allowed(self.app, url, title, opponent)

    def points(self, x: float, y: float) -> tuple[float, float]:
        return self.desk.to_global(x, y) if self.desk else self.comp.to_logical((x, y))

    def look(self, box):
        """A function that takes a picture (rows, columns, RGB) of this box, and points per screenshot pixel."""
        import numpy as np
        (x0, y0), (x1, y1) = self.points(box[0], box[1]), self.points(box[2], box[3])
        area = {"left": int(x0), "top": int(y0), "width": max(1, int(x1 - x0)), "height": max(1, int(y1 - y0))}

        def grab():
            raw = self.sct.grab(area)
            return np.frombuffer(raw.bgra, np.uint8).reshape(raw.size.height, raw.size.width, 4)[:, :, 2::-1]
        return grab, (x1 - x0) / max(1.0, box[2] - box[0])

    def there(self) -> bool:
        return bool(self.desk) or games.A.front_pid() == self.pid

    def send(self, code: int, down: bool) -> None:
        ev = games.A.Quartz.CGEventCreateKeyboardEvent(None, code, down)
        games.A._post(ev, self.pid if self.desk else 0)

    def do(self, move: tuple, stop) -> None:
        kind, *at = move
        if self.desk:
            if kind == "drag":
                raise Refused("On my own screen I can only click, not drag. Click the two squares.", "على شاشتي أقدر أضغط بس.")
            {"click": lambda: self.desk.click(*at[0]), "key": lambda: self.desk.key(at[0]), "type": lambda: self.desk.type_text(at[0])}[kind]()
        elif kind == "click":
            self.comp.run("left_click", {"coordinate": at[0]}, stop)
        elif kind == "drag":
            self.comp.run("left_click_drag", {"start_coordinate": at[0], "coordinate": at[1]}, stop)
        else:
            self.comp.run(kind, {"text": at[0]}, stop)


def _turn(raw, region, grid, black, opponent, wait, stop, screen=Screen):
    from mcp.server.mcpserver import Image
    from PIL import Image as Pil
    m = re.fullmatch(r"\s*(\d{1,2})\s*[x×*]\s*(\d{1,2})\s*", grid or "1x1")
    if not m or len(region) != 4:
        raise Refused("region is [x0, y0, x1, y1] and grid is columns x rows, like 8x8.", "أحتاج مكان اللوح وعدد مربعاته.")
    board = games.Board(*map(float, region), int(m[1]), int(m[2]), black)
    todo = games.moves(raw, board if grid else None) if raw else []
    with _hands(stop) if _hands else nullcontext():
        s = screen(opponent)
        grab, _ = s.look(region)
        first = grab()
        first_click = True
        for step in todo:
            if stop.is_set() or not s.there():
                raise Refused("Stopped before the turn was finished; another app is in front or it was called off.", "وقفت قبل أخلص الدور.")
            if _board and step[0] in ("click", "drag"):         # an old picture opens nothing here either
                _board(first=first_click)
                first_click = False
            if _allowed and step[0] != "drag":
                _allowed(*step, stop)
            s.do(step, stop)
            stop.wait(0.12)
        # Mine first, then the answer: a slow opponent leaves the board still in between.
        mine, moved = games.settle(grab, first, 3.0 if todo else 0.1, stop)
        after, answered = games.settle(grab, mine, max(0.0, min(float(wait), 45.0)), stop) if wait else (mine, False)
        if _board:
            _board(seen=True)
    say = []
    if todo:
        a = board.changed(first, mine)
        say.append(("After your move these changed: " + ", ".join(a[:16])) if a else
                   "Something moved a little." if moved else "Nothing changed after your move: it was not accepted, or not seen.")
    if wait:
        b = board.changed(mine, after)
        say.append(("Then: " + ", ".join(b[:16])) if b else "No answer yet; call again without moves to go on waiting." if not answered else "Then a small change.")
    buf = io.BytesIO()
    pic = Pil.fromarray(after)
    pic.thumbnail((900, 900))
    pic.save(buf, "JPEG", quality=75)
    return [" ".join(say) or "The board now.", Image(data=buf.getvalue(), format="jpeg")]


async def _off_thread(fn, *a):
    """In a thread that lets go when he says stop, so the mind is never stuck behind a game."""
    stop = Stop()
    try:
        return await anyio.to_thread.run_sync(functools.partial(fn, *a, stop), abandon_on_cancel=True)
    finally:
        stop.cancel.set()


async def play_turn(region: list[float], moves: list | None = None, grid: str = "", black: bool = False, opponent: str = "", wait: float = 0) -> list:
    """One turn in a board, card, word or puzzle game: make the moves, wait for the board to stand still (and for the
    other side's answer), and get a picture of the board with the squares that changed. region: the board in screenshot
    pixels [x0, y0, x1, y1]; take a screenshot once to find it. grid: columns x rows ("8x8"). moves, in order:
    "e2e4" (chess; black=true when black is at the bottom), [column, row] or "c4" (one click, counted from 1, top left),
    {"from": [2,1], "to": [5,3], "drag": true}, {"key": "left", "repeat": 2}, {"type": "crane"}. wait: seconds for the
    answer (0 = none, up to 45). No moves = only look. Against the computer or alone, never against people online;
    opponent="computer" where that isn't plain."""
    return await _off_thread(_turn, moves or [], region, grid, black, opponent, wait)


def _may_press(keys: str, stop) -> None:
    """Return and space also press buttons. Once before the game begins: in the middle of it there is no time."""
    for k in ("return", "enter", "space"):
        if _allowed and re.search(rf"(?i)\b{k}\b", keys):
            _allowed("key", k, stop)


def _hold(keys, seconds, stop, screen=Screen) -> str:
    steps = games.plan(keys, seconds)
    with _hands(stop) if _hands else nullcontext():
        s = screen()
        _may_press(str(keys), stop)
        return games.play_keys(steps, games.Keys(s.send, s.there), stop)


async def hold_keys(keys: str, seconds: float = 0.5) -> str:
    """Hold game keys down, one after the other: "right 1.2, right+space 0.3, wait 0.5, left" (number = seconds, else
    `seconds`). A key that stays from one to the next is not let go in between. At most 60 s in all. All keys come up at the
    end, when he says stop, or when another app comes to the front. Casual and offline games only."""
    return await _off_thread(_hold, keys, seconds)


def _react(raw, seconds, end_still, start_key, stop, screen=Screen) -> str:
    box, _ = games.rules(raw)  # wrong rules show before anything is touched
    with _hands(stop) if _hands else nullcontext():
        s = screen()
        _may_press(" ".join([str(start_key), *(str(r.get("key")) for r in raw)]), stop)
        grab, scale = s.look(box)
        _, rs = games.rules(raw, scale)
        keys = games.Keys(s.send, s.there)
        if start_key:
            games.play_keys(games.plan(start_key, 0.06), keys, stop)
        p = games.react(grab, rs, keys, max(1.0, float(seconds)), stop, end_still)
    hits = ", ".join(f"rule {n + 1}: {h} times" for n, h in enumerate(p.hits))
    return f"Played {p.seconds:.0f} s until {p.why}. {hits}. {p.looks} looks, the slowest {p.slowest * 1000:.0f} ms. Take a screenshot to see the score."


async def react_keys(rules: list[dict], seconds: float = 20, end_still: float = 1.5, start_key: str = "") -> str:
    """Play a simple fast game (jump over obstacles, tap in time) by rules you set once: a loop watches spots on the screen
    and presses keys within about 30 ms, without you. Each rule: {"region": [x0,y0,x1,y1] in screenshot pixels, "when":
    "dark" | "light" | "color" | "no_color" | "change" (differs from the start), "color": "#ff3300", "tolerance": 60,
    "share": 0.08 (part of the spot that must match), "key": "space" or "left+up", "hold": 0.05, "rest": 0.12 (pause
    before it may press again)}. Put the spot a little ahead of the player. start_key: pressed first, to start the game.
    It ends after `seconds` (at most 60), when nothing moved for end_still seconds, or when another app comes to the
    front. Then look at the score, move the spot or change the numbers, and play again. Never against people online."""
    return await _off_thread(_react, rules, seconds, end_still, start_key)


# ---- registration ------------------------------------------------------------------------------------------------------------
def _plain(fn):
    """Why something can't be done is an answer, not a crash."""
    from computer import ActionError

    def said(e):
        return "This was called off before it was finished." if type(e).__name__ == "HandsOff" else str(e)
    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def run(*a, **kw):
            try:
                return await fn(*a, **kw)
            except (Refused, ActionError) as e:
                return [said(e)] if fn is play_turn else said(e)
    else:
        @functools.wraps(fn)
        def run(*a, **kw):
            try:
                return fn(*a, **kw)
            except (Refused, ActionError) as e:
                return said(e)
    return run


def register(mcp, hands=None, board=None, allowed=None) -> tuple[str, ...]:
    """hands: mac_mcp's _hands, held while keys and clicks go out so they don't mix with other tools'. board: its _board, asked before a click in a game.
    allowed: its _play_gate, the questions that every other click and key goes through too."""
    global _hands, _board, _allowed
    _hands, _board, _allowed = hands, board, allowed
    for name in NAMES:
        mcp.tool()(_plain(globals()[name]))
    return NAMES
