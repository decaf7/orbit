"""One remote control for whatever is playing: a video in the browser, or a player app.

Four ways, the surest first: the app's own commands, the page's own media element, the player's buttons
through Accessibility, and only then keys. Keys go out only when the state is known (a play/pause key
toggles) and never while a text field has the cursor, because there "k" would be a letter in a comment.
"""
from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass

import actions as A
import keyboards
from clips import BUTTONS as CLIPS
from routines import Refused


class Late(Exception):
    """It was asked and did not answer in time."""


ACTIONS = ("status", "play", "pause", "seek_by", "seek_to", "subtitles", "fullscreen", "next", "previous", "speed", "skip", "auto_next")
SCRIPTED = ("Spotify", "Music", "TV", "QuickTime Player")
JS_OFF_FOR = 300.0
_js_off: dict[str, float] = {}   # browser -> when it last said that scripts from outside are switched off


@dataclass
class Where:
    app: str
    pid: int
    url: str = ""
    hers: bool = False           # on Orbit's own screen: only ways that name the app by pid

    @property
    def site(self) -> str:
        host = re.sub(r"^https?://(www\.)?", "", self.url).split("/")[0]
        return next((s for s in ("youtube", "netflix", "shahid", "twitch") if s in host), "")


# ---- values -----------------------------------------------------------------------------------------------------
def seconds(value) -> float:
    """90, "1:30", "1:02:03", "2m", "1h5m", "-30"."""
    v = str(value).strip().lower().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    sign, v = (-1 if v.startswith("-") else 1), v.lstrip("+-")
    if re.fullmatch(r"\d+(:\d{1,2}){1,2}(\.\d+)?", v):
        out = 0.0
        for p in v.split(":"):
            out = out * 60 + float(p)
        return sign * out
    if m := re.fullmatch(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?\s*(?:(\d+(?:\.\d+)?)\s*s?(?:ec)?)?", v):
        if any(m.groups()):
            return sign * (int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + float(m[3] or 0))
    raise Refused(f"I don't understand the time {value!r}: use seconds or 1:30.", "ما فهمت الوقت.")


def clock(s: float) -> str:
    s = int(max(0, s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _on(value) -> bool | None:
    v = str(value).strip().lower()
    return True if v in ("on", "true", "1", "yes") else False if v in ("off", "false", "0", "no") else None


# ---- the page's own media element ------------------------------------------------------------------------------------
# Runs in the page and only touches one video or sound, one that plays before the largest, and the player's own buttons.
JS = r"""(function(act, val){
  var all = Array.from(document.querySelectorAll('video,audio'));
  document.querySelectorAll('iframe').forEach(function(f){ try { all = all.concat(Array.from(f.contentDocument.querySelectorAll('video,audio'))); } catch (e) {} });
  var area = function(m){ var r = m.getBoundingClientRect(); return r.width * r.height + (m.paused ? 0 : 1e7) + (m.readyState ? 1 : 0); };
  var m = all.sort(function(a, b){ return area(b) - area(a); })[0];
  if (!m) return JSON.stringify({none: true});
  var hit = function(list){ for (var i = 0; i < list.length; i++) { var b = document.querySelector(list[i]);
    if (b && !b.disabled && b.getClientRects().length) { b.click(); return true; } } return false; };
  var ok = true, how = 'page', live = !isFinite(m.duration);
  var go = function(t){ if (/netflix\./.test(location.hostname) || live && !m.seekable.length) return false;
    var end = live ? m.seekable.end(m.seekable.length - 1) : m.duration - 0.5; m.currentTime = Math.max(0, Math.min(t, end)); return true; };
  if (act === 'play') { var p = m.play(); if (p && p.catch) p.catch(function(){}); }
  else if (act === 'pause') m.pause();
  else if (act === 'seek_by') ok = go(m.currentTime + val);
  else if (act === 'seek_to') ok = go(val);
  else if (act === 'speed') { m.playbackRate = val; ok = Math.abs(m.playbackRate - val) < 0.01; }
  else if (act === 'loop') { ok = val || m.loop; m.loop = val; ok = ok && m.loop === val; }
  else if (act === 'next') ok = hit(['.ytp-next-button', '[data-uia="next-episode-seamless-button"]', '[data-uia="control-next"]']);
  else if (act === 'previous') ok = hit(['.ytp-prev-button']);
  else if (act === 'skip') ok = hit(['[data-uia="player-skip-intro"]', '[data-uia="player-skip-recap"]', '.ytp-skip-ad-button', '.ytp-ad-skip-button-modern']);
  else if (act === 'subtitles') {
    var b = document.querySelector('.ytp-subtitles-button');
    if (b && b.getClientRects().length) { if ((b.getAttribute('aria-pressed') === 'true') !== val) b.click(); }
    else { var t = Array.from(m.textTracks || []).filter(function(x){ return x.kind === 'subtitles' || x.kind === 'captions'; });
      ok = t.length > 0; t.forEach(function(x, i){ x.mode = val && i === 0 ? 'showing' : 'disabled'; }); } }
  else if (act !== 'status') ok = false;
  return JSON.stringify({ok: ok, how: how, paused: m.paused, at: m.currentTime, of: live ? 0 : m.duration, rate: m.playbackRate, live: live,
    full: !!document.fullscreenElement, title: document.title.slice(0, 120)});
})(%s, %s)"""


def _script(app: str, act: str, value) -> str:
    code = json.dumps(JS % (json.dumps(act), json.dumps(value)))  # JSON escapes are AppleScript's too, for this plain text
    if app == "Safari":
        return f'tell application "Safari" to do JavaScript {code} in current tab of front window'
    return f'tell application "{app}" to execute active tab of front window javascript {code}'


def page(w: Where, act: str, value=None) -> dict | None:
    """What the page's player says after doing it; None when the page can't be reached."""
    if w.hers or w.app not in A.CHROMIUM | {"Safari"} or time.monotonic() - _js_off.get(w.app, -1e9) < JS_OFF_FOR:
        return None
    ok, out = A._osa(_script(w.app, act, value))
    if not ok and A.late(out) and act != "status":      # no answer in time: a second way could do it twice
        raise Late(f"{act} was sent to the page in {w.app}; no answer yet. Look before you say so or do it again.")
    if not ok:
        if re.search("JavaScript", out):  # the user's choice in the browser's menu; it is never switched on from here
            _js_off[w.app] = time.monotonic()
        return None
    try:
        got = json.loads(out)
    except ValueError:
        return None
    return got if isinstance(got, dict) and not got.get("none") else None


# ---- apps with commands of their own ------------------------------------------------------------------------------------
def _scripted(app: str, act: str, v) -> str | None:
    """None = this app has no command for it."""
    q = app == "QuickTime Player"
    pos = "current time of front document" if q else "player position"
    if act == "status":
        body = (f'return ((playing of front document) as text) & "|" & ({pos}) & "|" & (name of front document)' if q else
                'return (player state as text) & "|" & (player position) & "|" & (name of current track)')
    elif act in ("play", "pause"):
        body = f"{act} front document" if q else act
    elif act == "seek_to":
        body = f"set {pos} to {max(0, v):.1f}"
    elif act == "seek_by":
        body = f"set p to ({pos}) + ({v:.1f})\nif p < 0 then set p to 0\nset {pos} to p"
    elif act in ("next", "previous") and not q:
        body = f"{act} track"
    elif act == "speed" and q:
        body = f"set rate of front document to {v:g}"
    elif act == "fullscreen" and app in ("TV", "QuickTime Player"):
        what = "presenting of front document" if q else "full screen"
        body = f"set {what} to " + (f"not ({what})" if v is None else "true" if v else "false")
    else:
        return None
    ok, out = A._osa(f'tell application "{app}"\n{body}\nend tell')
    if not ok and A.late(out) and act != "status":
        raise Late(f"{act} was sent to {app}; no answer yet. Look before you say so or do it again.")
    if not ok:
        raise Refused(f"{app} didn't do it: {out[-140:]}", f"{app} ما سواها.")
    if act == "status":
        state, at, title = (out.split("|", 2) + ["", ""])[:3]
        state = {"true": "playing", "false": "paused"}.get(state, state)
        return f"{app}: {state}, at {clock(float(at.replace(',', '.') or 0))}, {title}"
    return "OK"


# ---- the player's buttons ------------------------------------------------------------------------------------------------
_KEYHINT = r"( ?\([^)]{1,12}\))?"  # YouTube writes the key behind the name: "Pause (k)"
BUTTONS = {
    "play": r"play|resume|play video|تشغيل|استئناف", "pause": r"pause|pause video|إيقاف مؤقت|ايقاف مؤقت|إيقاف",
    "full": r"full ?screen|enter full ?screen|theat(er|re) full ?screen|ملء الشاشة|وضع ملء الشاشة|شاشة كاملة",
    "unfull": r"exit full ?screen|exit full ?screen mode|الخروج من (وضع )?ملء الشاشة",
    "next": rf"{CLIPS['next']}|next|next video|next episode|play next episode|التالي|الحلقة التالية", "previous": rf"{CLIPS['previous']}|previous|replay|السابق",
    "skip": r"skip intro|skip recap|skip credits|skip|skip ads?|تخطي المقدمة|تخطي|تخطي الإعلانات?",
    "subs": r"subtitles/closed captions|subtitles|closed captions|captions|cc|الترجمة|الترجمة والشرح|الترجمة/الشرح",
}


def _buttons(w: Where) -> dict:
    """The player's buttons that can be seen now, by what they do. Only buttons: a video called "Play" is a link."""
    import ax_tree
    _, items = ax_tree.scan(pid=w.pid, budget=0.8, menus=False, far=False)
    out = {}
    for it in items:
        if it.role in ("Button", "CheckBox", "MenuButton", "PopUpButton") and it.enabled:
            label = " ".join(it.label.lower().split())
            for what, pattern in BUTTONS.items():
                if what not in out and re.fullmatch(f"({pattern}){_KEYHINT}", label):
                    out[what] = it
    return out


def _press(it) -> bool:
    import ax_tree
    return ax_tree.press_item(it) == "pressed"


# ---- keys, last ------------------------------------------------------------------------------------------------------------
# What each player itself lists as its keys. "" = players in general (Stremio, plain pages).
KEYS = {
    "youtube": {"toggle": "k", "full": "f", "subs": "c", "next": "shift+n", "previous": "shift+p", "jump": {10: ("j", "l"), 5: ("left", "right")}},
    "netflix": {"toggle": "space", "full": "f", "skip": "s", "jump": {10: ("left", "right")}},
    "twitch": {"toggle": "space", "full": "f"},
    "shahid": {"toggle": "space", "jump": {10: ("left", "right")}},
    "Stremio": {"toggle": "space", "full": "f", "jump": {10: ("left", "right")}},
    "": {"toggle": "space", "jump": {5: ("left", "right")}},
}


def _typing(w: Where) -> bool:
    import ax_tree
    _, role, _ = ax_tree.focused(w.pid)
    return str(role).removeprefix("AX") in ("TextField", "TextArea", "SearchField", "ComboBox")


def _send(w: Where, chord: str, times: int = 1) -> None:
    if _typing(w):
        raise Refused("A text field has the cursor there, so I sent no keys. Click on the video first, then again.",
                      "المؤشر في خانة كتابة، فما ضغطت شي. اضغط على الفيديو أول.")
    if not w.hers and not A._bring(w.pid):
        raise Refused(f"{w.app} doesn't come to the front.", f"{w.app} ما يطلع قدام.")
    *mods, key = chord.split("+")
    code, up = keyboards.place(key, "cmd" in mods) or (A.KEYCODES[key], False)
    flags = sum(A.MODS[m] for m in {*mods, *(["shift"] if up else [])})
    for _ in range(times):
        for down in (True, False):
            ev = A.Quartz.CGEventCreateKeyboardEvent(None, code, down)
            A.Quartz.CGEventSetFlags(ev, flags)
            A._post(ev, w.pid if w.hers else 0)
            time.sleep(0.012)
        time.sleep(0.05)


# ---- which player ------------------------------------------------------------------------------------------------------------
def _url(app: str) -> str:
    tab = "current tab" if app == "Safari" else "active tab"
    ok, out = A._osa(f'tell application "{app}" to get URL of {tab} of front window')
    return out if ok else ""


def where(app: str = "") -> Where:
    """The app named; else the one Orbit has on her own screen; else the one in front if it can play; else the one that is making sound."""
    hers = False
    try:
        import virtual_display
        hers = virtual_display.active()
    except Exception as e:  # her own screen is an extra: without it the user's screen is the only one
        print(f"[player] own screen: {e}", file=sys.stderr, flush=True)
    if hers and not app:
        name, pid = virtual_display.current()
        if pid:
            return Where(A._name(pid) or name, pid, hers=True)
    if app:
        t = A.resolve(app, ("app",))
        pid = A._pid_of(t) if t else None
        if not pid:
            raise Refused(f"{app} isn't open.", f"{app} مو مفتوح.")
        name = t.name
    else:
        pid = A.front_pid()
        name = A._name(pid)
        if name not in A.PLAYERS:
            name = next(iter(A.playing() or []), "")
            t = A.resolve(name, ("app",)) if name else None
            pid = A._pid_of(t) if t else None
    if not pid:
        raise Refused("I don't see anything that plays. Open it first, or name the app.", "ما أشوف شي يشتغل. افتحه أول أو قل اسم التطبيق.")
    return Where(name, pid, _url(name) if name in A.CHROMIUM | {"Safari"} else "")


# ---- the one entry --------------------------------------------------------------------------------------------------------------
def _said(w: Where, got: dict) -> str:
    state = "paused" if got["paused"] else "playing"
    at = "live" if got["live"] else f"{clock(got['at'])} of {clock(got['of'] or 0)}"
    speed = f", speed {got['rate']:g}" if got["rate"] != 1 else ""
    return f"{w.app}: {state}, {at}{speed}, {got['title']}"


def control(action: str, value="", app: str = "") -> str:
    try:
        return _control(action, value, app)
    except Late as e:
        return str(e)


def _control(action: str, value="", app: str = "") -> str:
    act = {"full_screen": "fullscreen", "seek": "seek_by", "skip_intro": "skip", "captions": "subtitles", "resume": "play",
           "stop": "pause", "back": "seek_by"}.get(action, action)
    if act not in ACTIONS:
        raise Refused(f"I know: {', '.join(ACTIONS)}.", "ما أعرف هالأمر.")
    if act == "auto_next" or act in CLIPS and not app:
        import clips
        if act == "auto_next":
            return ("From now on the next clip comes by itself when one has ended, until he says stop. Your part is done: don't watch or scroll." if clips.follow()
                    else "No short clip with a progress bar is open: nothing follows by itself.")
        if (pid := clips.place(sure=True)) and clips.step(pid, act):
            return f"{act}: pressed the page's own button."
    v = None
    if act in ("seek_by", "seek_to"):
        v = seconds(value if str(value).strip() else 10)
        v = -abs(v) if action == "back" else v
    elif act == "speed":
        v = min(4.0, max(0.25, float(re.sub(r"[x×]", "", str(value) or "1"))))
    elif act == "subtitles":
        v = _on(value) is not False
    elif act == "fullscreen":
        v = _on(value)
        v = True if v is None else v
    w = where(app)
    if w.app in SCRIPTED:
        if (out := _scripted(w.app, act, v)) is not None:
            return out if act == "status" else f"{act} in {w.app}: done."
    if act != "fullscreen":  # a page may only fill the screen after a real press of its own button
        got = page(w, act, v)
        if got and got["ok"]:
            if act in ("play", "pause", "next", "previous", "skip"):  # starting takes a moment: look again
                time.sleep(0.25)
                got = page(w, "status") or got
                if act in ("play", "pause") and got["paused"] != (act == "pause"):
                    got = None
            if got:
                return _said(w, got)
    return _by_hand(w, act, v)


def _playing_app(song: bool) -> Where:
    """What "this song" means while a page is in front: the player app that sounds. Else the same as where()."""
    return where(next((n for n in A.playing() or [] if n in ("Spotify", "Music")), "") if song else "")


def left(song: bool = False) -> float | None:
    """Seconds until it is over; None when it does not say so, or when something else is heard."""
    w = _playing_app(song)
    if w.app in SCRIPTED:
        doc = "duration of front document) - (current time of front document" if w.app == "QuickTime Player" else f"duration of current track{' / 1000' if w.app == 'Spotify' else ''}) - (player position"
        ok, out = A._osa(f'tell application "{w.app}" to return ({doc}) as text')
        return max(0.0, float(out.replace(",", "."))) if ok and re.fullmatch(r"-?\d+([.,]\d+)?(E[+-]?\d+)?", out) else None
    got = page(w, "status")
    if not got or got["live"] or not got["of"] or got["paused"] and [n for n in A.playing() or [] if n != w.app]:
        return None
    return max(0.0, got["of"] - got["at"])


# (what is set, what must be read back) per app; Spotify has no word for one song over and over, only for the whole list
_MODES = {("Spotify", "shuffle"): ("shuffling", "true", "false"), ("Music", "shuffle"): ("shuffle enabled", "true", "false"), ("Spotify", "repeat"): ("repeating", "", "false"), ("Music", "repeat"): ("song repeat", "one", "off")}


def mode(what: str, on: bool, song: bool = True) -> str:
    """Shuffle, or the same thing over and over: set, and read back. Raises Refused when this player can't, and nothing is pressed then."""
    w = _playing_app(song)
    no = Refused(f"{w.app or 'This player'} has no command for that. Nothing was changed.", "المشغل ما عنده هالأمر.")
    if (w.app, what) in _MODES:
        name, yes, off = _MODES[w.app, what]
        if not (want := yes if on else off):
            raise no
        ok, was = A._osa(f'tell application "{w.app}" to return ({name}) as text')
        if not ok or what == "repeat" and not on and was.strip() in ("off", "false"):
            raise no                                     # nothing repeats, or only the one song in Spotify, which it does not tell: then something else is meant
        ok, now = A._osa(f'tell application "{w.app}"\nset {name} to {want}\nreturn ({name}) as text\nend tell')
        if not ok or now.strip() != want:
            raise Refused(f"{w.app} was told, and still says {name} {now.strip()[:40]!r}.", f"{w.app} ما سواها.")
        return f"{what} {'on' if on else 'off'} in {w.app}"
    got = page(w, "loop", on) if what == "repeat" and w.app not in SCRIPTED else None
    if not got or not got["ok"]:
        raise no
    return f"{what} {'on' if on else 'off'} on the page in {w.app}"


def _heard(w: Where, on: bool, secs: float = 2.0) -> str:
    """Pressed is not playing: listen whether this app's sound really starts or stops."""
    end = time.monotonic() + secs
    while (sound := A.playing()) is not None:
        if (w.app in sound) == on:
            return " Its sound is on: it plays." if on else " Its sound has stopped."
        if time.monotonic() > end:
            return " NOT confirmed: no sound comes from it. Look before you say that it plays." if on else " NOT confirmed: it still has the loudspeaker. Look before you say that it stopped."
        time.sleep(0.1)
    return " Look before you say so."


def _by_hand(w: Where, act: str, v) -> str:
    b = _buttons(w)
    keys = KEYS.get(w.site or w.app, KEYS[""])
    sound = A.playing()
    runs = True if "pause" in b else False if "play" in b else None if sound is None else w.app in sound
    if act == "status":
        return f"{w.app}: " + {True: "playing", False: "paused", None: "I can't tell if it plays"}[runs] + (f", {w.url}" if w.url else "")
    if act in ("play", "pause"):
        if runs is None:
            raise Refused("I can't tell whether it is playing. Take a screenshot and press the button you see.", "ما أعرف إذا شغال أو لا.")
        if runs == (act == "play"):
            return f"It was {'playing' if runs else 'paused'} already."
        if act in b and _press(b[act]):
            return f"{act} in {w.app}: pressed its button." + _heard(w, act == "play")
        _send(w, keys["toggle"])
        return f"{act} in {w.app}: sent its key." + _heard(w, act == "play")
    if act == "fullscreen":
        want, other = ("full", "unfull") if v else ("unfull", "full")
        if other in b and want not in b:
            return "It is that way already."
        if want in b and _press(b[want]):
            return "Pressed the full screen button. Check with a screenshot."
        if "full" in keys and v:
            _send(w, keys["full"])
        elif not v:
            _send(w, "escape")
        else:
            raise Refused("I found no full screen button. Use window(op='fullscreen'), or move over the video and look.", "ما لقيت زر ملء الشاشة.")
        return "Sent the full screen key. Check with a screenshot."
    if act in ("next", "previous", "skip"):
        if act in b and _press(b[act]):
            return f"{act} in {w.app}: pressed “{b[act].label}”."
        if act in keys:
            _send(w, keys[act])
            return f"{act} in {w.app}: sent its key. Check with a screenshot."
        raise Refused(f"There's no {act} button to see now. Move the pointer over the video, then look again.", "ما أشوف الزر الحين.")
    if act == "seek_by" and "jump" in keys:
        step = max((s for s in keys["jump"] if s <= abs(v)), default=min(keys["jump"]))
        n = min(60, max(1, round(abs(v) / step)))
        _send(w, keys["jump"][step][v > 0], n)
        return f"Went {'on' if v > 0 else 'back'} about {n * step} seconds in {w.app}, by its keys."
    if act == "subtitles":
        if "subs" in b and _press(b["subs"]):
            return "Pressed the subtitles button; it switches or opens a list. Look before you say it is done."
        if "subs" in keys:
            _send(w, keys["subs"])
            return "Sent the subtitles key; it switches them. Look before you say it is done."
    raise Refused(f"I can't do {act} there directly. In {w.app}, take a screenshot and use the player's own controls.",
                  "ما أقدر عليها مباشرة، بستخدم أزرار المشغل.")
