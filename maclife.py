"""His day and his Mac: calendar, reminders, contacts, music, Shortcuts, files, weather, and "this".

Calendar, reminders and contacts go through Apple's own frameworks when macOS allows it. macOS kills a
process that asks for them without a usage text in its app, so that part always runs in a short-lived
child. When the app has no such text, the Calendar, Reminders and Contacts apps are asked instead,
hidden, which needs only the permission to control them. A "no" from Dev is final: there is no way
around it here, only a sentence saying where he can change it.
Every call has a hard time limit. What can't be answered raises Refused with a plain reason.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import difflib
import json
import os
import plistlib
import re
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

if __name__ == "__main__":  # the child runs with -I, which leaves this folder out
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from actions import Result, Step, norm  # noqa: E402
from routines import Refused  # noqa: E402

LIMIT = 3.5     # nobody waits longer than this for an answer
APPS = {"calendar": ("Calendar", "com.apple.iCal", "NSCalendarsFullAccessUsageDescription", "التقويم", "Calendars"),
        "reminders": ("Reminders", "com.apple.reminders", "NSRemindersFullAccessUsageDescription", "التذكيرات", "Reminders"),
        "contacts": ("Contacts", "com.apple.AddressBook", "NSContactsUsageDescription", "جهات الاتصال", "Contacts")}
UNDECIDED, DENIED, FULL, ADD_ONLY = 0, 2, 3, 4
THROUGH = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "through_apps.json"      # what macOS last said about using these apps


def log(msg: str) -> None:
    print(f"·  [maclife] {msg}", flush=True)


def _run(args: list[str], timeout: float = LIMIT, text: str | None = None) -> str:
    """Output of a command. Failing and hanging both become a sentence."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=text)
    except subprocess.TimeoutExpired:
        raise Refused("That took too long, so I stopped.", "طولت، فوقفتها.") from None
    if r.returncode:
        log(f"{os.path.basename(args[0])}: {r.returncode} {r.stderr.strip()[-200:]}")
        if "-1743" in r.stderr:
            raise Refused("macOS doesn't let me control that app. Allow it in System Settings, Privacy & Security, Automation.",
                          "الماك ما يسمح لي أتحكم بهالتطبيق. اسمح لي من الإعدادات، الخصوصية والأمان، الأتمتة.")
        raise Refused("That didn't work.", "ما ضبطت.")
    return r.stdout.strip()


_cache: dict[str, tuple[float, Any]] = {}
_working: dict[str, threading.Thread] = {}


def _patient(key: str, work: Callable[[], Any], keep: float = 60.0, wait: float = LIMIT) -> Any:
    """work()'s answer, or "ask me again in a moment" while it goes on in the background. Big calendars
    take an app many seconds; the second time he asks, the answer is ready."""
    got = _cache.get(key)
    if got and time.monotonic() - got[0] < keep and not isinstance(got[1], Refused):
        return got[1]

    def go():
        try:
            out = work()
        except Refused as e:
            out = e
        except Exception as e:
            log(f"{key}: {type(e).__name__}: {e}")
            out = Refused("That didn't work.", "ما ضبطت.")
        _cache[key] = (time.monotonic(), out)
    t = _working.get(key)
    if t is None or not t.is_alive():
        _cache.pop(key, None)
        t = _working[key] = threading.Thread(target=go, daemon=True)
        t.start()
    t.join(wait)
    if t.is_alive() or key not in _cache:
        raise Refused("It's still loading, ask me again in a few seconds.", "لسه يحمل، اسألني بعد ثواني.")
    if isinstance(out := _cache[key][1], Refused):
        raise out
    return out


# ---- may she? ---------------------------------------------------------------------------------------------
def _child(op: str, **args: Any) -> Any:
    """Ask Apple's frameworks in a process of its own (see the end of this file)."""
    return json.loads(_run([sys.executable, "-I", os.path.abspath(__file__), op, json.dumps(args)], LIMIT) or "null")


def _asking_app() -> dict:
    """Info.plist of the app macOS holds responsible for this process (Orbit, or Terminal in a test)."""
    try:
        pid = ctypes.CDLL(None).responsibility_get_pid_responsible_for_pid(os.getpid())
        buf = ctypes.create_string_buffer(4096)
        ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(pid, buf, 4096)
        with open(Path(buf.value.decode()).parents[1] / "Info.plist", "rb") as f:
            return plistlib.load(f)
    except (OSError, AttributeError, IndexError, ValueError):
        return {}


def automation(bundle: str) -> int:
    """May we control this app? 0 yes, -1743 no, -1744 not decided yet, -600 it isn't running. Never asks him."""
    class Desc(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint32), ("data", ctypes.c_void_p)]
    code = lambda s: struct.unpack(">I", s.encode())[0]
    cs, d, raw = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices"), Desc(), bundle.encode()
    cs.AECreateDesc(code("bund"), raw, len(raw), ctypes.byref(d))
    return ctypes.c_int32(cs.AEDeterminePermissionToAutomateTarget(ctypes.byref(d), code("****"), code("****"), 0)).value


def _asks(kind: str) -> Refused:
    app, ar = APPS[kind][0], APPS[kind][3]
    return Refused(f"macOS is asking whether I may use {app}. Click Allow, then ask me again.",
                   f"الماك يسألك إذا أقدر أستخدم {ar}. اضغط سماح واسألني مرة ثانية.")


def _denied(kind: str, pane: str, pane_ar: str) -> Refused:
    app, ar = APPS[kind][0], APPS[kind][3]
    return Refused(f"I'm not allowed to use {app}. You can change that in System Settings, Privacy & Security, {pane}.",
                   f"ما عندي إذن لـ{ar}. تقدر تغيره من الإعدادات، الخصوصية والأمان، {pane_ar}.")


def _awake(bundle: str) -> int:
    """automation(), with the app running: hidden, in the background."""
    if (may := automation(bundle)) == -600:
        subprocess.run(["open", "-gj", "-b", bundle], capture_output=True, timeout=LIMIT)
        end = time.monotonic() + 2
        while (may := automation(bundle)) == -600 and time.monotonic() < end:
            time.sleep(0.1)
    return may


def allowed(kind: str) -> str:
    """"yes", "no", "no, the app" (switched off under Automation) or "not asked". Opens nothing and asks nothing.
    An app file without the sentence that says what it wants them for is refused by macOS without a question; that one goes through the app itself."""
    state = _child("status")[kind]
    if state in (FULL, ADD_ONLY):
        return "yes"
    if state != UNDECIDED:
        return "no"
    if _asking_app().get(APPS[kind][2]):
        return "not asked"
    may = automation(APPS[kind][1])
    if may == -600:                                     # only an app that runs can be looked up: what it said last time counts
        return _said_before().get(kind, "not asked")
    answer = {0: "yes", -1743: "no, the app"}.get(may, "not asked")
    if _said_before().get(kind, "not asked") != answer:
        try:
            THROUGH.write_text(json.dumps(_said_before() | {kind: answer}))
        except OSError:
            pass
    return answer


def _said_before() -> dict:
    try:
        d = json.loads(THROUGH.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ask_him(kind: str) -> None:
    """Makes macOS show its question. Which one depends on the app file: for the framework, or for using the app. It must not be cut off while he reads."""
    app, bundle, usage = APPS[kind][:3]
    if _asking_app().get(usage):
        cmd = [sys.executable, "-I", os.path.abspath(__file__), "ask", json.dumps({"kind": kind})]
    else:
        _awake(bundle)
        cmd = ["osascript", "-l", "JavaScript", "-e", f"Application('{app}').{'calendars' if kind == 'calendar' else 'lists' if kind == 'reminders' else 'groups'}.length"]

    def go() -> None:
        try:
            subprocess.run(cmd, capture_output=True, timeout=90)
        except (OSError, subprocess.SubprocessError):
            pass
    threading.Thread(target=go, daemon=True, name="ask-" + kind).start()


def route(kind: str, adding: bool = False) -> str:
    """"kit" (Apple's framework) or "app" (through the app itself). Refused when Dev said no or must say yes first."""
    app, bundle, usage, ar, pane = APPS[kind]
    state = _patient("status", lambda: _child("status"), keep=20)[kind]
    if state == FULL or state == ADD_ONLY and adding:
        return "kit"
    if state != UNDECIDED:  # denied, blocked, or add-only while he wants to read
        raise _denied(kind, pane, ar)
    if _asking_app().get(usage):
        ask_him(kind)
        raise _asks(kind)
    if (may := _awake(bundle)) == -1743:
        raise _denied(kind, "Automation", "الأتمتة")
    if may == -1744:    # the first real call makes macOS ask him; it must not be cut off while he reads
        ask_him(kind)
        raise _asks(kind)
    return "app"


def _js(body: str, timeout: float = 45.0, **args: Any) -> Any:
    """Run JavaScript for Automation. Values travel as an argument, never as part of the script."""
    src = "function run(argv) { const a = JSON.parse(argv[0]); const day = d => d ? d.getTime() / 1000 : null;\n" + body + "\n}"
    return json.loads(_run(["osascript", "-l", "JavaScript", "-e", src, json.dumps(args)], timeout) or "null")


# ---- calendar ------------------------------------------------------------------------------------------------
_EVENTS_JS = """const c = Application('Calendar').calendars, names = c.name(), e = c.events;
const s = e.startDate(), n = e.endDate(), t = e.summary(), l = e.location(), d = e.alldayEvent(), r = e.recurrence(), out = [];
names.forEach((name, i) => (s[i] || []).forEach((x, j) => { const b = day(x), f = day(n[i][j]);
  if (b < a.to && (f > a.from || r[i][j])) out.push({title: t[i][j], start: b, end: f, allday: d[i][j], where: l[i][j], calendar: name, rule: r[i][j]}); }));
return JSON.stringify(out);"""


def expand(events: list[dict], start: float, end: float) -> list[dict]:
    """The Calendar app only knows the first time of a repeating event; work out the ones in this range."""
    out = []
    for e in events:
        if not (rule := e.pop("rule", None)):
            out.append(e)
            continue
        first, length = dt.datetime.fromtimestamp(e["start"]), (e["end"] or e["start"]) - e["start"]
        try:
            from dateutil.rrule import rrulestr
            times = rrulestr(re.sub(r"(UNTIL=\d{8}T\d{6})Z", r"\1", rule.removeprefix("RRULE:")), dtstart=first)
            for at in times.between(dt.datetime.fromtimestamp(start - length), dt.datetime.fromtimestamp(end), inc=True):
                out.append({**e, "start": at.timestamp(), "end": at.timestamp() + length})
        except (ValueError, TypeError, ImportError) as x:
            log(f"a repeating event was left out: {x}")
    return sorted((e for e in out if e["start"] < end and max(e["end"] or 0, e["start"] + 1) > start), key=lambda e: e["start"])


def events(start: float, end: float) -> list[dict]:
    """[{"title","start","end","allday","where","calendar"}] in time order."""
    key = f"events {start:.0f} {end:.0f}"
    if route("calendar") == "kit":
        return _patient(key, lambda: _child("events", start=start, end=end), keep=15)
    return _patient(key, lambda: expand(_js(_EVENTS_JS, **{"from": start, "to": end}), start, end), keep=120)


def when(text: str, now: dt.datetime | None = None) -> dt.datetime:
    """"2027-01-05 17:00", "17:00", "tomorrow 9:30", "today", "2027-01-05". A clock time that passed means tomorrow."""
    from routines import clock
    now, s = now or dt.datetime.now(), norm(text)
    day, given = now.date(), False
    for word, plus in (("day after tomorrow", 2), ("بعد بكره", 2), ("tomorrow", 1), ("بكره", 1), ("today", 0), ("اليوم", 0)):
        if s.startswith(word):
            day, given, s = day + dt.timedelta(plus), True, s[len(word):].strip()
            break
    if m := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})[t ]?", s):
        try:
            day, given, s = dt.date(int(m[1]), int(m[2]), int(m[3])), True, s[m.end():].strip()
        except ValueError:
            raise Refused(f"There is no day {m[0].strip()}.", f"ما فيه يوم {m[0].strip()}.") from None
    hh, mm = map(int, (clock(re.sub(r"^(at|الساعه)\s+|(?<=\d:\d\d):\d\d$", "", s)) or "00:00").split(":"))
    if not s and not given:
        raise Refused("When?", "متى؟")
    out = dt.datetime.combine(day, dt.time(hh, mm))
    return out + dt.timedelta(1) if not given and out <= now else out


def add_event(title: str, start: dt.datetime, minutes: float = 60, where: str = "", allday: bool = False) -> str:
    if not title.strip():
        raise Refused("What should I call it?", "وش أسميه؟")
    args = {"title": title.strip()[:200], "start": start.timestamp(), "end": start.timestamp() + max(1, minutes) * 60, "where": where, "allday": allday}
    if route("calendar", adding=True) == "kit":
        cal = _child("add_event", **args)
    else:
        cal = _js("""const app = Application('Calendar'), c = app.calendars().find(x => x.writable());
c.events.push(app.Event({summary: a.title, startDate: new Date(a.start * 1000), endDate: new Date(a.end * 1000), location: a.where, alldayEvent: a.allday}));
return JSON.stringify(c.name());""", LIMIT, **args)
    for k in [k for k in _cache if k.startswith("events")]:
        del _cache[k]
    return str(cal)


# ---- reminders ------------------------------------------------------------------------------------------------------
_REMINDERS_JS = """const r = Application('Reminders').lists.reminders.whose({completed: false}), n = Application('Reminders').lists.name();
const t = r.name(), d = r.dueDate(), id = r.id(), out = [];
n.forEach((l, i) => (t[i] || []).forEach((x, j) => out.push({id: id[i][j], title: x, due: day(d[i][j]), list: l})));
return JSON.stringify(out);"""


def reminders() -> list[dict]:
    """Open ones from the Reminders app: [{"id","title","due","list"}], what is due first."""
    how = route("reminders")
    rows = _patient("reminders", lambda: _child("reminders") if how == "kit" else _js(_REMINDERS_JS), keep=20)
    return sorted(rows, key=lambda r: (r["due"] is None, r["due"] or 0))


def add_reminder(title: str, due: dt.datetime | None = None) -> str:
    if not title.strip():
        raise Refused("Remind you of what?", "أذكرك بوش؟")
    args = {"title": title.strip()[:300], "due": due.timestamp() if due else None}
    if route("reminders") == "kit":
        name = _child("add_reminder", **args)
    else:
        name = _js("""const app = Application('Reminders'), l = app.defaultList(), p = {name: a.title};
if (a.due) p.remindMeDate = new Date(a.due * 1000);
l.reminders.push(app.Reminder(p)); return JSON.stringify(l.name());""", LIMIT, **args)
    _cache.pop("reminders", None)
    return str(name)


def complete_reminder(title: str) -> str:
    """Tick off the one he means; with two that fit, ask."""
    want, rows = norm(title), reminders()
    hits = [r for r in rows if norm(r["title"]) == want] or [r for r in rows if want and want in norm(r["title"])]
    if len(hits) != 1:
        some = ", ".join(r["title"] for r in hits[:4])
        raise Refused(f"Which one: {some}?" if hits else f"There is no open reminder like “{title}”.",
                      f"أي واحد: {some}؟" if hits else f"ما فيه تذكير مثل «{title}».")
    if route("reminders") == "kit":
        _child("complete", id=hits[0]["id"])
    else:
        _js("Application('Reminders').reminders.byId(a.id).completed = true; return 'true'", LIMIT, id=hits[0]["id"])
    _cache.pop("reminders", None)
    return hits[0]["title"]


# ---- contacts --------------------------------------------------------------------------------------------------------
_CONTACTS_JS = """const p = Application('Contacts').people, n = p.name(), k = p.nickname(), o = p.organization(), f = p.phones.value(), m = p.emails.value();
return JSON.stringify(n.map((x, i) => ({name: x, nick: k[i] || '', org: o[i] || '', phones: f[i], emails: m[i]})));"""
_LATIN = {"ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "th", "ر": "r", "ز": "z", "س": "s", "ش": "sh",
          "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "غ": "gh", "ف": "f", "ق": "k", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "w",
          "ي": "y", "ا": "a", "ع": "a", "ء": "", "پ": "b", "چ": "j", "ڤ": "f"}


def sound(word: str) -> str:
    """How a name sounds without its vowels, the same for both alphabets: فهد = Fahad, محمد = Mohammed."""
    w = norm(word)
    w = "".join(_LATIN.get(c, c) for c in (w[:-1] if len(w) > 3 and w[-1] == "ه" else w))
    for a, b in (("sch", "sh"), ("ph", "f"), ("dh", "th"), ("ck", "k"), ("q", "k"), ("c", "k"), ("p", "b"), ("v", "f")):
        w = w.replace(a, b)
    w = w.rstrip("h") if not re.search(r"(s|t|k|g)h$", w) else w
    w = w[:1].translate(str.maketrans("eiou", "aaaa")) + re.sub(r"[aeiouwy']", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", w)


def match_people(name: str, people: list[dict]) -> list[dict]:
    """Best fits first; more than one means it isn't certain."""
    want, ws = norm(name), [w for w in norm(name).split() if w]
    scored = []
    for p in people:
        full = norm(f"{p['name']} {p['nick']}")
        have = full.split() or norm(p["org"]).split()
        if not want or not have:
            continue
        total = 0.0
        for w in ws:  # every word he said must fit some word of the name
            best = max(1.0 if w == h else 0.9 if sound(w) and sound(w) == sound(h) else
                       0.85 * r if (r := difflib.SequenceMatcher(None, w, h).ratio()) >= 0.8 else 0.0 for h in have)
            if not best:
                break
            total += best
        else:
            scored.append((total / len(ws) + (0.05 if want == norm(p["name"]) else 0), p))
    if not scored:
        return []
    top = max(s for s, _ in scored)
    return [p for s, p in sorted(scored, key=lambda x: -x[0]) if s > top - 0.04]


def contacts(name: str) -> list[dict]:
    """[{"name","phones","emails",...}] for a name in either alphabet, near spellings too."""
    how = route("contacts")
    return match_people(name, _patient("contacts", lambda: _child("contacts") if how == "kit" else _js(_CONTACTS_JS), keep=600))[:6]


# ---- music and Shortcuts ------------------------------------------------------------------------------------------------
# Only programs that belong to macOS may read what is playing; osascript is one, and it covers every player, browsers too.
_PLAYING_JS = """$.NSBundle.bundleWithPath('/System/Library/PrivateFrameworks/MediaRemote.framework/').load;
const R = $.NSClassFromString('MRNowPlayingRequest'), p = R.localNowPlayingPlayerPath, i = R.localNowPlayingItem;
if (p.isNil() || i.isNil()) return 'null';
const g = k => { const v = i.nowPlayingInfo.valueForKey('kMRMediaRemoteNowPlayingInfo' + k); return v.isNil() ? '' : String(ObjC.unwrap(v)); };
return JSON.stringify({app: ObjC.unwrap(p.client.displayName), title: g('Title'), artist: g('Artist'), album: g('Album'), playing: Boolean(R.localIsPlaying)});"""


def now_playing() -> dict | None:
    """{"app","title","artist","album","playing"}, or None when no player has anything."""
    got = _js(_PLAYING_JS, 2.0)
    return got if got and got["title"] else None


def media(act: str, lang: str = "en") -> Result:
    import actions
    return actions.run(Step("media", {"act": act, "lang": lang}))


def play_playlist(name: str, uri: str = "", lang: str = "en") -> Result:
    """A playlist by name in Music, or by its link in Spotify. Neither app comes to the front."""
    script = ('on run a\ntell application "Spotify" to play track (item 1 of a)\nend run' if uri else
              'on run a\ntell application "Music" to play playlist (item 1 of a)\nend run')
    try:
        _run(["osascript", "-e", script, uri or name], 8.0)
        return Result(True, "", f"playing {name or uri}")
    except Refused as e:
        why = f"ما قدرت أشغل {name}." if lang == "ar" else f"I couldn't play {name or 'that playlist'}."
        return Result(False, e.text(lang) if "macOS" in str(e) else why, str(e))


def shortcuts() -> list[str]:
    return _run(["shortcuts", "list"]).splitlines()


def run_shortcut(name: str, text: str = "") -> str:
    have = shortcuts()
    real = next((s for s in have if norm(s) == norm(name)), None) or next(iter(difflib.get_close_matches(name, have, 1, 0.85)), None)
    if real is None:
        raise Refused(f"You have no shortcut called {name}.", f"ما عندك اختصار اسمه {name}.")
    args = ["shortcuts", "run", real, "--output-path", "-"] + (["--input-path", "-"] if text else [])
    # A shortcut may ask him something, so it goes on in the background when it takes longer.
    key = f"shortcut {real}"
    try:
        return _patient(key, lambda: _run(args, 60, text or None), keep=0) or f"{real} ran."
    except Refused:
        if _working[key].is_alive():
            return f"{real} is still running."
        raise


# ---- files ------------------------------------------------------------------------------------------------------------------
FILE_KINDS = {"pdf": "com.adobe.pdf", "image": "public.image", "video": "public.movie", "audio": "public.audio", "folder": "public.folder",
              "text": "public.text", "presentation": "public.presentation", "spreadsheet": "public.spreadsheet", "archive": "public.archive",
              "app": "com.apple.application-bundle"}


def file_query(name: str = "", kind: str = "", days: float = 0) -> str:
    parts = []
    for w in re.findall(r"[^\s\"'*\\]+", name)[:6]:
        parts.append(f'kMDItemFSName == "*{w}*"cd')
    if kind == "document":
        parts.append('(kMDItemContentTypeTree == "public.composite-content" || kMDItemContentTypeTree == "public.text")')
    elif kind:
        if kind not in FILE_KINDS:
            raise Refused(f"Kinds I know: document, {', '.join(FILE_KINDS)}.", "ما أعرف هالنوع من الملفات.")
        parts.append(f'kMDItemContentTypeTree == "{FILE_KINDS[kind]}"')
    if days or not parts:
        since = f"$time.now(-{int((days or 7) * 86400)})"
        # What he opened. "Changed" or "added" would be every log and cache on the Mac, and take seconds.
        parts.append(f"kMDItemLastUsedDate >= {since}")
    return " && ".join(parts)


def find_files(name: str = "", kind: str = "", days: float = 0, most: int = 15, folder: str = "~") -> list[dict]:
    """Spotlight, newest first: [{"path","changed","size"}]. Library folders and code dependencies are left out."""
    home, out, query = str(Path(folder).expanduser()), [], file_query(name, kind, days)
    paths = _run(["mdfind", "-onlyin", home, query]).splitlines()
    if folder == "~" and "LastUsedDate" in query:  # new ones he hasn't opened yet: only where new files land
        new = query.replace("LastUsedDate", "DateAdded")
        paths += _run(["mdfind", "-onlyin", f"{home}/Downloads", "-onlyin", f"{home}/Desktop", new]).splitlines()
    for path in list(dict.fromkeys(paths))[:3000]:
        if re.search(r"/(Library|node_modules|\.[^/]+|site-packages|__pycache__)(/|$)", path.removeprefix(home)):
            continue
        try:
            st = os.stat(path)
        except OSError:
            continue
        out.append({"path": path, "changed": st.st_mtime, "size": st.st_size})
    return sorted(out, key=lambda f: -f["changed"])[:most]


# ---- the Mac, the weather ------------------------------------------------------------------------------------------------------
def facts() -> dict:
    """{"battery","plugged","wifi","signal","free_gb","total_gb","days_up"}; a value is None when macOS doesn't say."""
    import objc
    from Foundation import NSURL
    from watch import battery
    b = battery()
    out = {"battery": b and b[0], "plugged": b and b[1], "wifi": None, "signal": None}
    try:
        g: dict = {}
        objc.loadBundle("CoreWLAN", g, bundle_path="/System/Library/Frameworks/CoreWLAN.framework", scan_classes=False)
        w = objc.lookUpClass("CWWiFiClient").sharedWiFiClient().interface()
        if w is not None:  # the network's name needs the location permission; that it is connected does not
            out |= {"wifi": bool(w.powerOn() and w.transmitRate() > 0), "signal": int(w.rssiValue()) or None}
    except Exception as e:
        log(f"Wi-Fi: {e}")
    vals, _ = NSURL.fileURLWithPath_(str(Path.home())).resourceValuesForKeys_error_(
        ["NSURLVolumeAvailableCapacityForImportantUsageKey", "NSURLVolumeTotalCapacityKey"], None)
    free, total = (vals or {}).get("NSURLVolumeAvailableCapacityForImportantUsageKey"), (vals or {}).get("NSURLVolumeTotalCapacityKey")
    m = re.search(r"sec = (\d+)", _run(["sysctl", "-n", "kern.boottime"]))
    return out | {"free_gb": free and round(free / 1e9), "total_gb": total and round(total / 1e9),
                  "days_up": round((time.time() - int(m[1])) / 86400, 1) if m else None}


SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "fog", 51: "drizzle", 53: "drizzle", 55: "drizzle", 61: "light rain",
       63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow", 75: "heavy snow", 80: "showers", 81: "showers", 82: "heavy showers", 95: "thunderstorm"}


def _get(url: str, **q: Any) -> dict:
    try:
        with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(q)}", timeout=2.5) as r:
            return json.loads(r.read(500_000))
    except (OSError, ValueError) as e:
        log(f"weather: {e}")
        raise Refused("I can't reach the weather service.", "ما أقدر أوصل لخدمة الطقس.") from None


def weather(city: str = "", lang: str = "") -> dict:
    """Now, today and tomorrow from open-meteo.com (free, no key). Only the city's name leaves the Mac."""
    # Without a city: the one the Mac's own time zone is named after.
    city = city.strip() or os.path.realpath("/etc/localtime").rsplit("/", 1)[-1].replace("_", " ")
    lang = lang or ("en" if city.isascii() else "ar")
    hit = (_patient(f"city {city} {lang}", lambda: _get("https://geocoding-api.open-meteo.com/v1/search", name=city, count=1, language=lang), keep=86400)
           .get("results") or [None])[0]
    if not hit:
        raise Refused(f"I don't know a city called {city}.", f"ما أعرف مدينة اسمها {city}.")
    w = _patient(f"weather {city}", lambda: _get("https://api.open-meteo.com/v1/forecast", latitude=hit["latitude"], longitude=hit["longitude"],
                                                 current="temperature_2m,apparent_temperature,weather_code,wind_speed_10m", timezone="auto", forecast_days=2,
                                                 daily="temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"), keep=600)
    c, d = w["current"], w["daily"]
    days = [{"high": round(d["temperature_2m_max"][i]), "low": round(d["temperature_2m_min"][i]), "rain": d["precipitation_probability_max"][i],
             "sky": SKY.get(d["weather_code"][i], "mixed")} for i in range(2)]
    return {"city": hit["name"], "now": round(c["temperature_2m"]), "feels": round(c["apparent_temperature"]), "wind": round(c["wind_speed_10m"]),
            "sky": SKY.get(c["weather_code"], "mixed"), "today": days[0], "tomorrow": days[1]}


# ---- "this" ---------------------------------------------------------------------------------------------------------------------
GLANCE = 0.075  # seconds for the whole look; what isn't known by then is left out
_LOOK = ["AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue", "AXURL", "AXParent", "AXSelectedText"]


class _Glance:
    """Reads elements with one deadline for all of them, so a busy app can't hold her up."""

    def __init__(self, seconds: float):
        import ApplicationServices as AX
        self.AX, self.end = AX, time.perf_counter() + seconds

    def left(self) -> float:
        return self.end - time.perf_counter()

    def app(self, pid: int):
        return self._ready(self.AX.AXUIElementCreateApplication(pid))

    def _ready(self, el):
        self.AX.AXUIElementSetMessagingTimeout(el, max(0.005, self.left()))  # only for this element, not the whole process
        return el

    def get(self, el, name: str) -> Any:
        if el is None or self.left() <= 0:
            return None
        err, v = self.AX.AXUIElementCopyAttributeValue(self._ready(el), name, None)
        return v if err == 0 else None

    def look(self, el) -> dict:
        if el is None or self.left() <= 0:
            return {}
        err, v = self.AX.AXUIElementCopyMultipleAttributeValues(self._ready(el), _LOOK, 0, None)
        if err or not v:
            return {}
        got = {k: x for k, x in zip(_LOOK, v) if not type(x).__name__.startswith("AXValue")}  # AXValue = an error in disguise
        if got.get("AXSubrole") == "AXSecureTextField":
            got = {"AXRole": "AXTextField", "AXDescription": "password field"}
        return got


def _text(v: Any, most: int) -> str:
    return " ".join(v.split())[:most] if isinstance(v, str) else ""


def _address(v: Any) -> str:
    s = str(v.absoluteString()) if hasattr(v, "absoluteString") else v if isinstance(v, str) else ""
    return "" if s.startswith(("data:", "blob:")) else s[:2000]


def _window_at(x: float, y: float) -> dict | None:
    import Quartz
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        b = w["kCGWindowBounds"]
        # Normal windows, the menu bar and open menus; her own overlay and the Dock's invisible sheet are higher or between.
        if w["kCGWindowLayer"] in (0, 24, 25, 101) and b["X"] <= x < b["X"] + b["Width"] and b["Y"] <= y < b["Y"] + b["Height"] and w.get("kCGWindowAlpha", 1):
            return {"app": str(w.get("kCGWindowOwnerName") or ""), "window": str(w.get("kCGWindowName") or ""), "pid": int(w["kCGWindowOwnerPID"])}
    return None


def under_pointer(at: tuple[float, float] | None = None) -> dict:
    """What the pointer is on: {"app","window","kind","text","link","image","page"}; only what is known. Read-only."""
    import Quartz
    g = _Glance(GLANCE)
    if at is None:
        p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        at = (p.x, p.y)
    if (w := _window_at(*at)) is None:
        return {}
    out = {"app": w["app"], "window": w["window"]}
    err, el = g.AX.AXUIElementCopyElementAtPosition(g.app(w["pid"]), at[0], at[1], None)
    for depth in range(14):
        if err or el is None or not (e := g.look(el)):
            break
        role, url = str(e.get("AXRole") or ""), _address(e.get("AXURL"))
        words = next((t for k in ("AXTitle", "AXDescription", "AXValue") if (t := _text(e.get(k), 600))), "")
        if depth == 0:
            out["kind"] = role.removeprefix("AX")
        if role == "AXWindow":
            out["window"] = out["window"] or words
            break
        if role == "AXWebArea":
            out["page"] = url
        elif url:
            out.setdefault("image" if role == "AXImage" else "link", url)
        if words and depth < 4 and role != "AXWebArea":
            out.setdefault("text", words)
        el = e.get("AXParent")
    return {k: v for k, v in out.items() if v}


def _focus(g: _Glance, pid: int | None = None) -> tuple[Any, int | None]:
    import actions
    pid = pid or actions.front_pid()
    return (g.get(g.app(pid), "AXFocusedUIElement"), pid) if pid else (None, None)


def selection() -> dict:
    """What is selected in the app in front: {"app","text"} or {"app","files"}; {} when nothing is."""
    import actions
    g = _Glance(GLANCE)
    el, pid = _focus(g)
    e = g.look(el)
    text = e.get("AXSelectedText")
    if not (isinstance(text, str) and text.strip()) and e and e.get("AXDescription") != "password field":
        if (marks := g.get(el, "AXSelectedTextMarkerRange")) is not None and g.left() > 0:  # web pages count in their own way
            err, text = g.AX.AXUIElementCopyParameterizedAttributeValue(el, "AXStringForTextMarkerRange", marks, None)
    if isinstance(text, str) and text.strip():
        return {"app": actions._name(pid), "text": text[:20000]}
    files = []
    for k in list(g.get(el, "AXSelectedChildren") or g.get(el, "AXSelectedRows") or [])[:20]:
        url = _address(g.get(k, "AXURL"))
        if url.startswith("file:"):
            files.append(urllib.parse.unquote(urllib.parse.urlsplit(url).path))
    return {"app": actions._name(pid), "files": files} if files else {}


def front_page() -> str:
    """The address of the page in front, or ""."""
    import actions
    name = actions._name(actions.front_pid())
    if name in actions.CHROMIUM or name == "Safari":
        ok, out = actions._osa(f'tell application "{name}" to get URL of {"current" if name == "Safari" else "active"} tab of front window')
        return out if ok and out.startswith("http") else ""
    return ""


def _paste(text: str, pid: int, board=None, press: Callable[[], Any] | None = None, settle: float = 0.45) -> bool:
    """Put text in through the clipboard, then give him his own clipboard back, pictures and files included."""
    import actions
    from AppKit import NSPasteboard, NSPasteboardItem
    board = board or NSPasteboard.generalPasteboard()
    saved = []
    for item in board.pasteboardItems() or []:
        copy = NSPasteboardItem.alloc().init()
        for t in item.types():
            if (data := item.dataForType_(t)) is not None:
                copy.setData_forType_(data, t)
        saved.append(copy)
    board.clearContents()
    mine = NSPasteboardItem.alloc().init()
    mine.setString_forType_(text, "public.utf8-plain-text")
    mine.setString_forType_("", "org.nspasteboard.TransientType")  # clipboard managers skip what carries this
    board.writeObjects_([mine])
    count = board.changeCount()
    try:
        return bool((press or (lambda: actions.shortcut(pid, "cmd+v")))())
    finally:
        time.sleep(settle)                 # the app reads the clipboard a moment after the key
        if board.changeCount() == count:   # unless he copied something himself meanwhile
            board.clearContents()
            if saved:
                board.writeObjects_(saved)


def replace_selection(text: str) -> str:
    """Put `text` where the selected text is now. Returns the text that was there, so it can be put back."""
    was = selection().get("text", "")
    if not was:
        raise Refused("Nothing is selected.", "ما فيه شي محدد.")
    g = _Glance(1.0)
    el, pid = _focus(g)
    before = g.get(el, "AXValue")
    ok, can = g.AX.AXUIElementIsAttributeSettable(el, "AXSelectedText", None) if el is not None else (1, False)
    if ok == 0 and can and isinstance(before, str):
        g.AX.AXUIElementSetAttributeValue(el, "AXSelectedText", text)
        time.sleep(0.03)
        # Some apps say yes and do nothing. Only a text that really changed counts, or it would go in twice.
        if g.get(el, "AXValue") != before or text == was:
            return was
    if not _paste(text, pid):
        raise Refused("I couldn't put the text in there.", "ما قدرت أحط النص هناك.")
    return was


# ---- the child: Apple's frameworks -------------------------------------------------------------------------------------------------
def _kit(op: str, a: dict) -> Any:
    """Runs only in a process of its own. Everything except "ask" needs a permission that is already there."""
    import objc
    from Foundation import NSURL, NSDate, NSRunLoop
    for name in ("EventKit", "Contacts"):
        objc.loadBundle(name, {}, bundle_path=f"/System/Library/Frameworks/{name}.framework", scan_classes=False)
    block = lambda *types: {"callable": {"retval": {"type": b"v"}, "arguments": {i: {"type": t} for i, t in enumerate((b"^v", *types))}}}
    for cls, sel, where, types in (
            (b"EKEventStore", b"requestFullAccessToEventsWithCompletion:", 2, (b"Z", b"@")),
            (b"EKEventStore", b"requestFullAccessToRemindersWithCompletion:", 2, (b"Z", b"@")),
            (b"EKEventStore", b"fetchRemindersMatchingPredicate:completion:", 3, (b"@",)),
            (b"CNContactStore", b"requestAccessForEntityType:completionHandler:", 3, (b"Z", b"@")),
            (b"CNContactStore", b"enumerateContactsWithFetchRequest:error:usingBlock:", 4, (b"@", b"^Z"))):
        objc.registerMetaDataForSelector(cls, sel, {"arguments": {where: block(*types)}})
    for sel, out in ((b"saveEvent:span:commit:error:", 5), (b"saveReminder:commit:error:", 4)):
        objc.registerMetaDataForSelector(b"EKEventStore", sel, {"arguments": {out: {"type_modifier": b"o"}}})
    EK, CN = objc.lookUpClass("EKEventStore"), objc.lookUpClass("CNContactStore")
    if op == "status":
        return {"calendar": int(EK.authorizationStatusForEntityType_(0)), "reminders": int(EK.authorizationStatusForEntityType_(1)),
                "contacts": int(CN.authorizationStatusForEntityType_(0))}
    got: list = []

    def wait(seconds: float) -> None:
        end = time.monotonic() + seconds
        while not got and time.monotonic() < end:
            NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.02))
    date = NSDate.dateWithTimeIntervalSince1970_
    if op == "ask":
        store = (CN if a["kind"] == "contacts" else EK).alloc().init()
        answer = lambda yes, err: got.append(bool(yes))
        if a["kind"] == "contacts":
            store.requestAccessForEntityType_completionHandler_(0, answer)
        elif a["kind"] == "calendar":
            store.requestFullAccessToEventsWithCompletion_(answer)
        else:
            store.requestFullAccessToRemindersWithCompletion_(answer)
        wait(80)
        return bool(got and got[0])
    if op == "contacts":
        keys = ["givenName", "middleName", "familyName", "nickname", "organizationName", "phoneNumbers", "emailAddresses"]
        req, people = objc.lookUpClass("CNContactFetchRequest").alloc().initWithKeysToFetch_(keys), []

        def one(c, stop):
            people.append({"name": " ".join(str(x) for x in (c.givenName(), c.middleName(), c.familyName()) if x), "nick": str(c.nickname() or ""),
                           "org": str(c.organizationName() or ""), "phones": [str(v.value().stringValue()) for v in c.phoneNumbers()],
                           "emails": [str(v.value()) for v in c.emailAddresses()]})
        CN.alloc().init().enumerateContactsWithFetchRequest_error_usingBlock_(req, None, one)
        return people
    store = EK.alloc().init()
    if op == "events":
        found = store.eventsMatchingPredicate_(store.predicateForEventsWithStartDate_endDate_calendars_(date(a["start"]), date(a["end"]), None))
        rows = [{"title": str(e.title() or ""), "start": e.startDate().timeIntervalSince1970(), "end": e.endDate().timeIntervalSince1970(),
                 "allday": bool(e.isAllDay()), "where": str(e.location() or ""), "calendar": str(e.calendar().title())} for e in found or []]
        return sorted(rows, key=lambda e: e["start"])
    if op == "add_event":
        e = objc.lookUpClass("EKEvent").eventWithEventStore_(store)
        e.setTitle_(a["title"]), e.setStartDate_(date(a["start"])), e.setEndDate_(date(a["end"])), e.setAllDay_(a["allday"])
        e.setLocation_(a["where"] or None), e.setCalendar_(store.defaultCalendarForNewEvents())
        done, err = store.saveEvent_span_commit_error_(e, 0, True, None)
        name = e.calendar() and str(e.calendar().title())
    elif op == "reminders":
        cal = objc.lookUpClass("NSCalendar").currentCalendar()
        store.fetchRemindersMatchingPredicate_completion_(
            store.predicateForIncompleteRemindersWithDueDateStarting_ending_calendars_(None, None, None), lambda rows: got.append([
                {"id": str(r.calendarItemIdentifier()), "title": str(r.title() or ""), "list": str(r.calendar().title()),
                 "due": cal.dateFromComponents_(d).timeIntervalSince1970() if (d := r.dueDateComponents()) is not None else None} for r in rows or []]))
        wait(3)
        return got[0] if got else sys.exit("no answer")
    elif op == "add_reminder":
        r = objc.lookUpClass("EKReminder").reminderWithEventStore_(store)
        r.setTitle_(a["title"]), r.setCalendar_(store.defaultCalendarForNewReminders())
        if a["due"]:
            cal = objc.lookUpClass("NSCalendar").currentCalendar()
            r.setDueDateComponents_(cal.components_fromDate_(4 | 8 | 16 | 32 | 64, date(a["due"])))  # year to minute
            r.addAlarm_(objc.lookUpClass("EKAlarm").alarmWithAbsoluteDate_(date(a["due"])))
        done, err = store.saveReminder_commit_error_(r, True, None)
        name = str(r.calendar().title()) if r.calendar() else ""
    elif op == "complete":
        r = store.calendarItemWithIdentifier_(a["id"])
        if r is None:
            sys.exit("that reminder is gone")
        r.setCompleted_(True)
        done, err = store.saveReminder_commit_error_(r, True, None)
        name = str(r.title())
    else:
        sys.exit(f"unknown: {op}")
    return name if done else sys.exit(f"not saved: {err}")


if __name__ == "__main__":
    print(json.dumps(_kit(sys.argv[1], json.loads(sys.argv[2] if len(sys.argv) > 2 else "{}")), ensure_ascii=False))
