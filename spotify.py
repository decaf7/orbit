"""Plays what he asks for in Spotify, in one step. Before, for one album she clicked through Spotify like a person, 13 steps and 36 seconds.
Spotify's own search page is opened behind his windows, its links are read, the best one is played by its address, and the player is asked
whether it really plays. Nothing is clicked, no account key is needed."""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

from listener_choice import fold, near

LINK = re.compile(r"/(track|album|artist|playlist)/([A-Za-z0-9]{22})")
KINDS = {"song": "track", "track": "track", "album": "album", "artist": "artist", "playlist": "playlist"}
SMALL = {"the", "a", "an", "by", "of", "song", "album", "play", "من", "اغنيه", "البوم", "شغلي", "شغل"}


def _words(t: str) -> list[str]:
    return [w for w in fold(t).split() if w not in SMALL] or fold(t).split()


_BONES = dict(zip("بتثجحخدذرزسشصضطظغفقكلمنهپگچڤ", "bttjhkddrzsssdtzgfqklmnhpgcf"))
# Only until she closes: app.py calls forget() at every start and end. She keeps nothing by herself that he did not tell her to keep.
KNOWN = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "songs-now.json"


def forget() -> None:
    KNOWN.unlink(missing_ok=True)



def bones(w: str) -> str:
    """What stays of a word when it is written in other letters: "صقر", "Saqer" and "squr" are all sqr."""
    if re.search(r"[\u0621-\u064a]", w):
        w = "".join(_BONES.get(c, "") for c in w)
    else:
        for a, b in (("kh", "k"), ("gh", "g"), ("sh", "s"), ("th", "t"), ("dh", "d"), ("ph", "f"), ("ck", "k"), ("c", "k")):
            w = w.replace(a, b)
        w = re.sub(r"[^bdfghjklmnpqrstvxz]", "", w)
    w = re.sub(r"(.)\1+", r"\1", w)
    return w[:-1] if len(w) > 2 and w[-1] == "h" else w           # عبده and Abdu


def like(a: str, b: str) -> float:
    """1 the same word, 0.85 it only sounds the same (other letters or heard badly), 0 another word."""
    if near(a, b) > 0.8:
        return 1.0
    x, y = bones(a), bones(b)
    if len(x) < 2 or len(y) < 2:
        return 0.0
    other = bool(re.search(r"[\u0621-\u064a]", a)) != bool(re.search(r"[\u0621-\u064a]", b))
    if other:
        return 1.0 if x == y else 0.85 if min(len(x), len(y)) >= 4 and near(x, y) >= 0.88 else 0.0
    return 0.85 if x == y and near(a, b) >= 0.6 else 0.0


def _songs() -> list[dict]:
    try:
        return json.loads(KNOWN.read_text())
    except (OSError, ValueError):
        return []


def known(what: str, kind: str = "") -> dict | None:
    """Something she has played for him before: it needs no search. Asked for again at once, the first pick was wrong, so search anew."""
    want = _words(what)
    for s in reversed(_songs()):
        if kind and s["kind"] != kind or time.time() - s.get("t", 0) < 90:
            continue
        for name in (s["what"], s["title"], f"{s['title']} {s['by']}"):
            has = _words(name)
            sure = len(want) > 1 or any(like(want[0], x) == 1 for x in has)        # one word that only sounds alike is not enough: Blonde is not "blind"
            if sure and len(has) == len(want) and all(any(like(w, x) for x in has) for w in want) and all(any(like(w, x) for w in want) for x in has):
                return s
    return None


def _keep(what: str, title: str, kind: str, ident: str, by: str) -> None:
    rows = [s for s in _songs() if fold(s["what"]) != fold(what)][-299:]
    rows.append({"what": what, "title": title, "kind": kind, "id": ident, "by": by, "t": int(time.time())})
    try:
        tmp = KNOWN.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False))
        tmp.chmod(0o600)
        tmp.replace(KNOWN)
    except OSError:
        pass                                            # it plays all the same


def _root():
    import ApplicationServices as AX
    r = subprocess.run(["pgrep", "-x", "Spotify"], capture_output=True, text=True, timeout=3).stdout.split()
    if not r:
        return None
    app = AX.AXUIElementCreateApplication(int(r[0]))
    AX.AXUIElementSetAttributeValue(app, "AXManualAccessibility", True)
    AX.AXUIElementSetMessagingTimeout(app, 1.0)
    return app


def page() -> tuple[str, list[tuple[str, str, str]]]:
    """(what its search field says, [(title, kind, id)] in the order of the page)."""
    import ApplicationServices as AX
    app = _root()
    if app is None:
        return "", []
    get = lambda e, k: AX.AXUIElementCopyAttributeValue(e, k, None)[1]                              # noqa: E731
    asked, out, todo, end = "", [], [app], time.monotonic() + 1.5
    while todo and time.monotonic() < end:              # in the order it is read, so an artist follows the song
        e = todo.pop()
        role = get(e, "AXRole")
        if role == "AXComboBox":
            asked += " " + str(get(e, "AXValue") or "")  # there are others too, like "List"
        elif role == "AXLink" and (m := LINK.search(str(get(e, "AXURL") or ""))):
            out.append((str(get(e, "AXTitle") or get(e, "AXDescription") or ""), m[1], m[2]))
        if role != "AXMenuBar":
            todo += reversed(get(e, "AXChildren") or [])
    return asked, out


def no_window() -> bool:
    """Spotify runs, but its window is closed: a search then has no page to come up on (9 s of waiting)."""
    import ApplicationServices as AX
    app = _root()
    return app is not None and not AX.AXUIElementCopyAttributeValue(app, "AXWindows", None)[1]


def _how() -> str:
    """How far Spotify is: "" (no process), "starting" (its process is there and has not launched yet) or "there"."""
    import open_app_wait
    p = subprocess.run(["pgrep", "-x", "Spotify"], capture_output=True, text=True, timeout=3).stdout.split()
    return "" if not p else "starting" if (now := open_app_wait.look(int(p[0]))) is not None and not now[0] else "there"


SLOWEST = 60.0          # so long a Spotify that is still starting is waited for. On a Mac short of memory the 14 s were over before it had a window, and he got YouTube instead


def _window() -> None:
    subprocess.run(["open", "-g", "-a", "Spotify"], capture_output=True, timeout=8)      # what a click in the Dock does, without coming to the front


def blind() -> bool:
    """Its window is there but gives nothing to read, only an empty shell: so it is after its window was closed and made anew (
    the right song stood on top of the page, and she waited 9 s for it). Then she reads the page by eye (spotify_screen.py)."""
    import ApplicationServices as AX
    app = _root()
    if app is None:
        return False
    AX.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True)
    get = lambda e, k: AX.AXUIElementCopyAttributeValue(e, k, None)[1]                              # noqa: E731
    todo, n = list(get(app, "AXWindows") or []), 0
    if not todo:
        return False
    while todo and n < 400:
        e = todo.pop()
        n += 1
        if get(e, "AXRole") in ("AXWebArea", "AXLink", "AXComboBox"):
            return False
        todo += get(e, "AXChildren") or []
    return n < 400


def pick(what: str, kind: str, links: list[tuple[str, str, str]]) -> tuple[str, str, str, str] | None:
    """The link that fits best: (title, kind, id, by whom). None when nothing on the page is what he asked for."""
    want, best, top = _words(what), None, 0.0
    for i, (title, k, ident) in enumerate(links):
        if not title or kind and k != kind:
            continue
        by = []
        for t, k2, _ in links[i + 1:i + 5]:
            if k2 != "artist":
                break
            by.append(t)
        has, mine = _words(title), _words(" ".join([title, *by]))
        both = lambda ws: ws + [a + b for a, b in zip(ws, ws[1:]) if a in ("al", "el")]                        # noqa: E731  الأماكن is "Al Amaken" there
        mine = both(mine)
        hit = sum(max((like(w, x) for x in mine), default=0.0) for w in want) / max(1, len(want))
        extra = sum(not any(like(x, w) for w in want) and not (x in ("al", "el") or i2 and has[i2 - 1] in ("al", "el") and any(like(has[i2 - 1] + x, w) for w in want))
                    for i2, x in enumerate(has)) / max(1, len(has))
        own = any(like(x, w) for x in both(has) for w in want)
        score = hit - 0.4 * extra - 0.004 * min(i, 25) + (0.02 if k in ("track", "album") else 0.0)
        if own and score > top and (k != "artist" or hit >= 0.85):      # half of the words are the artist's name: that is not what he asked for
            best, top = (title, k, ident, " & ".join(dict.fromkeys(by))), score
    return best if top >= 0.7 else None


def _tell(script: str, *a: str) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script, *a], capture_output=True, text=True, timeout=6)
    except subprocess.TimeoutExpired:                   # still starting
        return ""
    return r.stdout.strip() if not r.returncode else ""


def now() -> dict:
    t = _tell('tell application "Spotify" to return (player state as text) & linefeed & (name of current track) & linefeed & (artist of current track) & linefeed & (album of current track)').split("\n")
    return dict(zip(("state", "track", "artist", "album"), t)) if len(t) >= 4 else {}


def play(what: str, kind: str = "", stop=lambda: False, look=page, opened=None, closed=no_window, window=_window, shell=blind, eyes=None, tell=_tell, state=now, clock=time.monotonic, sleep=time.sleep, how=None) -> tuple[bool, str]:
    how = how or (_how if look is page else lambda: "there")
    kind = KINDS.get(kind.strip().lower(), "")
    query = " ".join(what.split())
    if not query:
        return False, "Say what to play."
    if old := known(query, kind):
        ok, said = _start(old["title"], old["kind"], old["id"], old["by"], stop, tell, state, clock, sleep, how)
        if ok:
            _keep(old["what"], old["title"], old["kind"], old["id"], old["by"])
            return ok, said
    uri = "spotify:search:" + urllib.parse.quote(query, safe="")
    go = opened or (lambda u: subprocess.run(["open", "-g", u], capture_output=True, timeout=8))
    cold = how() != "there"                             # it has to start first
    if not cold and closed():
        window()
        until = clock() + 4
        while closed() and clock() < until and not stop():
            sleep(0.1)
    go(uri)
    began = clock()
    end, last, found, again, see, read = began + (14 if cold else 9), [], None, began + 2.5, began + 0.9, False
    while clock() < min(end, began + SLOWEST):          # the page fills itself: enough once two looks agree
        if stop():
            return False, "Stopped."
        asked, links = look()
        if cold and not read:
            if read := bool(asked.strip() or links):
                end = max(end, clock() + 5)
            elif (far := how()) != "there":             # it has the search already and shows it when it is up: asking again only gives it more to do
                again, end = clock() + 3.5, max(end, clock() + 9) if far == "starting" else end
            if not read and not shell():                # and a window that is only just being filled is empty for a moment too
                see = clock() + 3
        if "".join(_words(query)) in "".join(_words(asked.replace("+", " "))):
            found = pick(query, kind, links)
            if found and links == last:
                break
            last = links
        elif not asked.strip() and not links and clock() > see and shell():
            import spotify_screen
            got = (eyes or spotify_screen.play)(query, kind, pick, state, stop)
            if not got:
                return False, "Stopped." if stop() else f"Spotify's page shows nothing that surely fits “{query}”, or it did not start. Look at it: its search is open."
            n = state()                                 # next time it needs no search at all
            if ident := tell('tell application "Spotify" to return id of current track') or "":
                if kind in ("", "track") and ident.startswith("spotify:track:"):
                    _keep(query, got[0], "track", ident.rsplit(":", 1)[-1], got[1])
            return True, f"Playing “{got[0]}”" + (f" by {got[1]}" if got[1] else "") + f". On now: {n.get('track', '')} by {n.get('artist', '')}."
        elif clock() > again:                           # a window that was still being built has missed the search
            again = clock() + 3.5
            go(uri)
        sleep(0.15)
    if not found:
        titles = list(dict.fromkeys(f"{t} ({k})" for t, k, _ in last))[:8]
        return False, f"Spotify shows nothing that fits “{query}”" + (f". It shows: {', '.join(titles)}." if titles else ". Its search page did not come up.")
    title, k, ident, by = found
    ok, said = _start(title, k, ident, by, stop, tell, state, clock, sleep, how)
    if ok:
        _keep(query, title, k, ident, by)
    return ok, said


def anything(stop=lambda: False, tell=_tell, state=now, clock=time.monotonic, sleep=time.sleep, dice=random.choice) -> tuple[bool, str]:
    """"Play a song", no name: go on with the one that is paused, else one he has asked for before. With neither, her mind chooses."""
    n = state()
    if n.get("state") == "playing":
        return False, f"Something is playing already: {n.get('track', '')} by {n.get('artist', '')}. He may want another one."
    if n.get("state") == "paused" and n.get("track"):
        tell('tell application "Spotify" to play')
        end = clock() + 2
        while clock() < end and not stop():
            if (n := state()).get("state") == "playing":
                return True, f"Playing {n.get('track', '')} by {n.get('artist', '')}."
            sleep(0.1)
        return False, "Stopped." if stop() else "Spotify was told to go on, but it isn't playing."
    if not (mine := [s for s in _songs() if s.get("kind") == "track"][-20:]):
        return False, "He has no songs of his own here yet: choose one that fits him."
    s = dice(mine)
    return _start(s["title"], s["kind"], s["id"], s["by"], stop, tell, state, clock, sleep, _how if state is now else lambda: "there")


def _start(title: str, k: str, ident: str, by: str, stop, tell, state, clock, sleep, how=lambda: "there") -> tuple[bool, str]:
    before = state()
    tell("on run a\ntell application \"Spotify\" to play track (item 1 of a)\nend run", f"spotify:{k}:{ident}")
    name, end = f"“{title}”" + (f" by {by}" if by and k != "artist" else "") + f" ({'song' if k == 'track' else k})", clock() + (3 if before else 8)      # nothing in it yet: it may still be starting
    most, late = clock() + SLOWEST, False

    def more() -> bool:                                 # the time is over: while it is still starting there is more of it, and once more when it has just launched
        nonlocal end, late
        was, late = late, clock() < most and how() == "starting"
        end = clock() + 5 if was or late else end
        return was or late
    while clock() < end or more():
        n = state()
        if k == "track" and n.get("track") and not (fold(title) in fold(n["track"]) or len(fold(n["track"])) > 3 and fold(n["track"]) in fold(title) or like(title, n["track"]) > 0.6):
            sleep(0.15)                                 # still the old one, or what came after it: not what he asked for
            continue
        if n.get("state") == "playing" and (n != before or before.get("state") == "playing" and fold(title) in fold(" ".join(n.values()))):
            return True, f"Playing {name}. On now: {n['track']} by {n['artist']}."
        sleep(0.15)
    return False, f"Found {name} and told Spotify to play it, but it isn't playing."
