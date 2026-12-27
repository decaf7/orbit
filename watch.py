""""Tell me when...": waits for something on this Mac and says so, once.

Her tools add watches to a small file; one Watcher (in main.py) looks after them, so they survive a
restart of either side. A check is always something cheap and local: a file, a process, a window, the
text in a window, a page, the battery, the clock. No AI call. Between checks the thread sleeps, and a
check that turns out to be slow is simply done less often, so waiting costs next to nothing.
"""
from __future__ import annotations

import ctypes
import fcntl
import hashlib
import html.parser
import os
import re
import select
import struct
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from actions import norm
from routines import JsonFile, Refused

FOLDER = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "watch"
MOST, HOURS, MOST_HOURS = 20, 6.0, 72.0
SHARE = 60          # a check may use at most 1/60 of the time; a slow one is repeated less often
LONGEST_NAP = 20.0  # timers stand still while the Mac sleeps, so she looks at the clock again this often

Found = dict[str, Any] | None  # what a check returns: None = not yet, else the words for the sentence


def log(msg: str) -> None:
    print(f"·  [watch] {msg}", flush=True)


# ---- files --------------------------------------------------------------------------------------------
PARTIAL = (".crdownload", ".download", ".part", ".partial", ".opdownload")
_libproc = ctypes.CDLL("/usr/lib/libproc.dylib")


def _no_folder(p: Path) -> Refused:
    return Refused(f"macOS doesn't let me look in {p.name}. Allow it in System Settings, Privacy & Security, Files and Folders.",
                   f"الماك ما يسمح لي أشوف {p.name}. اسمح لي من الإعدادات، الخصوصية والأمان، الملفات والمجلدات.")


def _inode(p: Path) -> int:
    """The file behind a partial download. It keeps its number when the browser gives it its real name.
    Safari's .download is a folder with the growing file inside."""
    if p.is_dir():
        inner = [e.stat() for e in os.scandir(p) if e.is_file() and not e.name.endswith(".plist")]
        return max(inner, key=lambda s: s.st_size).st_ino if inner else 0
    return p.stat().st_ino


def start_download(a: dict) -> dict:
    folder = Path(a.get("folder") or "~/Downloads").expanduser()
    try:
        parts = [Path(e.path) for e in os.scandir(folder) if e.name.endswith(PARTIAL)]
    except OSError:
        raise _no_folder(folder) from None
    if want := norm(a.get("name", "")):
        parts = [p for p in parts if want in norm(p.name)]
    if not parts:
        raise Refused("Nothing is downloading there right now.", "ما فيه شي يتحمل الحين.")
    return {"folder": str(folder), "parts": [[str(p), _inode(p)] for p in parts], "gone": 0}


def check_download(a: dict, s: dict) -> Found:
    names, lost = [], 0
    for part in s["parts"]:
        if os.path.exists(part[0]):
            return None
        now = next((e for e in os.scandir(s["folder"]) if e.inode() == part[1]), None)
        if now is None:
            lost += 1
        elif now.name.endswith(PARTIAL):  # renamed while still loading
            part[0] = now.path
            return None
        else:
            names.append(now.name)
    s["gone"] += 1
    if lost and s["gone"] < 2:  # between the two names there can be a moment with neither
        return None
    return {"name": ", ".join(names)} if names else {"failed": ("The download stopped before it finished.", "التحميل وقف قبل ما يخلص.")}


def _stamp(p: Path) -> list | None:
    try:
        if not p.is_dir():
            st = p.stat()
            return [st.st_size, st.st_mtime] if st.st_size else None
        stats = [e.stat() for e, _ in zip(os.scandir(p), range(5000))]  # a render into a folder of pictures
        return [sum(x.st_size for x in stats), max(x.st_mtime for x in stats), len(stats)] if stats else None
    except OSError:
        return None


def _in_use(p: Path) -> bool:
    """Does another process have this file open? (0.1 s, so it is only asked once a file looks finished.)"""
    buf = (ctypes.c_int * 64)()
    n = _libproc.proc_listpidspath(1, 0, str(p).encode(), 2, buf, ctypes.sizeof(buf))  # all pids, not mere watchers
    return any(buf[i] != os.getpid() for i in range(max(0, n) // 4))


def start_file(a: dict) -> dict:
    p = Path(a.get("path", "")).expanduser()
    if not a.get("path") or not p.parent.is_dir():
        raise Refused("I need the path of the file.", "أحتاج مسار الملف.")
    now = _stamp(p)
    if now and time.time() - now[1] > 60 and not _in_use(p):
        raise Refused(f"{p.name} already looks finished: it hasn't changed for a minute.", f"{p.name} شكله خالص، ما تغير من دقيقة.")
    return {"path": str(p)}


def check_file(a: dict, s: dict) -> Found:
    p = Path(s["path"])
    now = _stamp(p)
    if now is None or now != s.get("_last"):
        s["_last"], s["_since"] = now, time.time()
        return None
    still = time.time() - max(s["_since"], now[1])
    # An encoder can pause between frames, but it keeps the file open; a player may keep it open for good.
    if still < (25 if len(now) == 3 else 8) or still < 90 and _in_use(p):
        return None
    return {"name": p.name}


# ---- processes and apps ---------------------------------------------------------------------------------
def _started(pid: int) -> list[int] | None:
    """When this process began: a number macOS gave to another process later must not count as the same."""
    b = ctypes.create_string_buffer(136)  # struct proc_bsdinfo; its last two fields are the start time
    return list(struct.unpack_from("QQ", b.raw, 120)) if _libproc.proc_pidinfo(pid, 3, 0, b, 136) == 136 else None


def _paths() -> dict[int, str]:
    """pid -> program, for everything that runs (1-3 ms, no subprocess)."""
    pids = (ctypes.c_int * 8192)()
    n = _libproc.proc_listallpids(pids, ctypes.sizeof(pids))
    out, buf = {}, ctypes.create_string_buffer(4096)
    for pid in pids[:max(0, n)]:
        if _libproc.proc_pidpath(pid, buf, 4096) > 0:
            out[pid] = buf.value.decode(errors="ignore")
    return out


def _app_pids(app: str) -> list[int]:
    end = f"/{app.lower()}.app/contents/macos/"
    return [pid for pid, path in _paths().items() if end in path.lower() and path.lower().count(".app/") == 1]


def _app_name(name: str) -> str:
    """The app's real name for what he called it ("كروم", "what's app")."""
    import actions
    if not name:
        return actions._name(actions.front_pid())
    t = actions.resolve(name, ("app",))
    return t.name if t else name


def start_process(a: dict) -> dict:
    if str(a.get("pid", "")).isdigit():
        pids = [int(a["pid"])]
    else:
        want = str(a.get("name", "")).lower().strip()
        if len(want) < 2:
            raise Refused("Which program?", "أي برنامج؟")
        mine = {os.getpid(), os.getppid()}
        rows = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=4).stdout.splitlines()
        rows = [(int(r.split(None, 1)[0]), r.split(None, 1)[-1]) for r in rows if r.strip()]
        pids = [p for p, c in rows if os.path.basename(c.split(" -")[0]).lower() == want or c.split("/")[-1].split()[0:1] == [want]]
        # Only then anywhere in the command, so "render.py" finds "python render.py"
        pids = [p for p in pids or [p for p, c in rows if want in c.lower()] if p not in mine]
    seen = [[p, st] for p in pids if (st := _started(p))]
    if not seen:
        raise Refused(f"{a.get('name') or 'That'} isn't running right now.", f"{a.get('name') or 'هذا'} مو شغال الحين.")
    if len(seen) > 12:
        raise Refused(f"{len(seen)} programs match that; which one exactly?", f"فيه {len(seen)} برامج بهالاسم، أي واحد بالضبط؟")
    return {"pids": seen}


def check_process(a: dict, s: dict) -> Found:
    return None if any(_started(p) == st for p, st in s["pids"]) else {"name": a.get("name") or "That"}


def start_app_opens(a: dict) -> dict:
    a["app"] = _app_name(a.get("app", ""))
    if _app_pids(a["app"]):
        raise Refused(f"{a['app']} is already open.", f"{a['app']} مفتوح أصلا.")
    return {}


def check_app_opens(a: dict, s: dict) -> Found:
    return {"name": a["app"]} if _app_pids(a["app"]) else None


def start_app_quits(a: dict) -> dict:
    a["app"] = _app_name(a.get("app", ""))
    if not _app_pids(a["app"]):
        raise Refused(f"{a['app']} isn't open.", f"{a['app']} مو مفتوح.")
    return {}


def check_app_quits(a: dict, s: dict) -> Found:
    return None if _app_pids(a["app"]) else {"name": a["app"]}


# ---- windows ---------------------------------------------------------------------------------------------
def windows(app: str = "", title: str = "") -> list[dict]:
    """Real windows on every space, minimised ones too: {"id", "pid", "app", "title"}."""
    import Quartz
    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID) or []:
        b, name = w.get("kCGWindowBounds") or {}, w.get("kCGWindowName") or ""
        if w.get("kCGWindowLayer") or b.get("Width", 0) < 80 or b.get("Height", 0) < 60 or not name:
            continue  # nameless ones are the invisible helpers every app has
        own = w.get("kCGWindowOwnerName") or ""
        if (not app or norm(app) == norm(own)) and norm(title) in norm(name):
            out.append({"id": int(w["kCGWindowNumber"]), "pid": int(w["kCGWindowOwnerPID"]), "app": str(own), "title": str(name)})
    return out


def _no_window(a: dict) -> Refused:
    what = a.get("title") or a.get("app") or ""
    return Refused(f"I can't see a window for {what}.", f"ما أشوف نافذة لـ {what}.")


def start_window_opens(a: dict) -> dict:
    if a.get("app"):
        a["app"] = _app_name(a["app"])
    elif not a.get("title"):
        raise Refused("Which window?", "أي نافذة؟")
    return {"had": [w["id"] for w in windows(a.get("app", ""), a.get("title", ""))]}


def check_window_opens(a: dict, s: dict) -> Found:
    new = [w for w in windows(a.get("app", ""), a.get("title", "")) if w["id"] not in s["had"]]
    return {"name": new[0]["title"]} if new else None


def start_window_closes(a: dict) -> dict:
    if a.get("app") or not a.get("title"):
        a["app"] = _app_name(a.get("app", ""))
    if not (now := windows(a.get("app", ""), a.get("title", ""))):
        raise _no_window(a)
    return {"id": now[0]["id"], "title": now[0]["title"]}


def check_window_closes(a: dict, s: dict) -> Found:
    return None if any(w["id"] == s["id"] for w in windows()) else {"name": s["title"]}


def check_title_changes(a: dict, s: dict) -> Found:
    now = next((w["title"] for w in windows() if w["id"] == s["id"]), None)
    if now is None:
        return {"failed": (f"The window “{s['title']}” was closed.", f"النافذة «{s['title']}» تسكرت.")}
    if now == s["title"] or now != s.get("_new"):  # must be the same new title twice: some titles flicker
        s["_new"] = now
        return None
    return {"name": now}


# ---- the text in a window ----------------------------------------------------------------------------------
_TEXTS = ["AXTitle", "AXDescription", "AXValue", "AXSubrole", "AXChildren"]


@dataclass
class Node:
    own: list[str]
    kids: list["Node"] = field(default_factory=list)

    def lines(self) -> list[str]:
        return self.own + [t for k in self.kids for t in k.lines()]


def _read(root, budget: float) -> Node:
    """Everything an app says about a window, as a tree of texts. Read-only; password fields are left out."""
    import ApplicationServices as AX
    top, end, seen = Node([]), time.monotonic() + budget, 0
    todo = [(root, top)]
    while todo and seen < 4000 and time.monotonic() < end:
        el, into = todo.pop()
        seen += 1
        err, v = AX.AXUIElementCopyMultipleAttributeValues(el, _TEXTS, 0, None)
        if err or not v:
            continue
        if v[3] != "AXSecureTextField":
            into.own = [" ".join(t.split())[-2000:] for t in v[:3] if isinstance(t, str) and t.strip()]
        kids = list(v[4]) if hasattr(v[4], "count") and not isinstance(v[4], str) else []
        into.kids = [Node([]) for _ in kids]
        todo += reversed(list(zip(kids, into.kids)))
    return top


def read_windows(app: str, title: str = "", budget: float = 1.5) -> Node | None:
    """The texts in an app's windows, or None when it has none that can be read."""
    import ApplicationServices as AX
    pids = list(dict.fromkeys(w["pid"] for w in windows(app))) or _app_pids(app)
    top = Node([])
    for pid in pids[:3]:
        root = AX.AXUIElementCreateApplication(pid)
        AX.AXUIElementSetMessagingTimeout(root, 0.4)
        # Browsers and Electron apps only describe their pages to someone who asks for it.
        AX.AXUIElementSetAttributeValue(root, "AXManualAccessibility", True)
        err, wins = AX.AXUIElementCopyAttributeValue(root, "AXWindows", None)
        for w in list(wins or [])[:6] if err == 0 else []:
            node = _read(w, budget)
            if norm(title) in norm(" ".join(node.own)):
                top.kids.append(node)
    return top if top.kids else None


def _ocr(app: str, title: str = "") -> list[str] | None:
    """The same through a picture of the window, for apps that describe nothing (games, remote screens)."""
    import Quartz
    wins = windows(app, title)
    if not wins or not Quartz.CGPreflightScreenCaptureAccess():
        return None
    import ocr
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="orbit-") as d:
        shot = os.path.join(d, "w.png")
        subprocess.run(["screencapture", "-x", "-o", f"-l{wins[0]['id']}", shot], capture_output=True, timeout=4)
        if not os.path.exists(shot):
            return None
        im = Image.open(shot).convert("RGB")
    return [t for t, _, _ in ocr.read_text(SimpleNamespace(_capture=lambda: im, shot_w=im.width, shot_h=im.height))]


def window_lines(app: str, title: str = "") -> list[str] | None:
    node = read_windows(app, title)
    lines = [t for k in node.kids for c in k.kids for t in c.lines()] if node else []  # not the title itself
    return lines if sum(map(len, lines)) > 40 else _ocr(app, title) or lines or None


def text_there(text: str, app: str = "", title: str = "") -> bool | None:
    """Is this text in the app's window? None = the window can't be read now."""
    lines = window_lines(_app_name(app), title)
    return None if lines is None else norm(text) in norm(" ".join(lines))


def _start_text(a: dict, there: bool) -> dict:
    if not str(a.get("text", "")).strip():
        raise Refused("Which words?", "أي كلام؟")
    a["app"] = _app_name(a.get("app", ""))
    now = text_there(a["text"], a["app"], a.get("title", ""))
    if now is None:
        raise Refused(f"I can't read {a['app']}'s window.", f"ما أقدر أقرأ نافذة {a['app']}.")
    if now == there:
        raise Refused(f"“{a['text']}” is {'already' if there else 'not'} there.",
                      f"«{a['text']}» {'موجود أصلا' if there else 'مو موجود'}.")
    return {}


def check_text_appears(a: dict, s: dict) -> Found:
    return {"name": a["text"], "app": a["app"]} if text_there(a["text"], a["app"], a.get("title", "")) else None


def check_text_gone(a: dict, s: dict) -> Found:
    return {"name": a["text"], "app": a["app"]} if text_there(a["text"], a["app"], a.get("title", "")) is False else None


# ---- "when Fahad replies" -------------------------------------------------------------------------------------
CHATS = ("WhatsApp", "Messages", "Telegram", "Slack", "Microsoft Teams", "Discord", "Mail", "Microsoft Outlook")
# How chat apps mark his own last message, and lines that are about a person but are not a message.
_OWN = re.compile(r"(?:^|[\s,،])(?:you:|you sent|your message|sent to|انت:|أنت:|رسالتك|تم الارسال|تم الإرسال)", re.I)
_IDLE = re.compile(r"typing|online|last seen|يكتب|متصل|اخر ظهور|آخر ظهور|missed|draft|مسودة", re.I)
_CLOCK = re.compile(r"\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s*(?:[ap]\.?m\.?|ص|م)?|\b(?:yesterday|today|now|امس|أمس|اليوم|الان|الآن)\b"
                    r"|\b\d+\s*(?:s|m|h|d|min|mins|minutes?|hours?|days?|seconds?)\b(?:\s*ago)?|منذ \S+(?: \S+)?", re.I)


def about(node: Node, who: str, up: int = 3) -> set[str]:
    """The small pieces of a window that are about `who`: his row in a chat list, a banner with his name."""
    want, out = norm(who), set()

    def walk(n: Node, parents: list[Node]) -> None:
        if any(want in norm(t) for t in n.own):
            piece = n.lines()
            for p in reversed(parents[-up:]):  # the name alone says nothing: take the row it stands in
                bigger = p.lines()
                if len(" ".join(bigger)) > 500:
                    break
                piece = bigger
            out.add(" ".join(_CLOCK.sub(" ", " | ".join(dict.fromkeys(piece))).split()))
        for k in n.kids:
            walk(k, [*parents, n])
    walk(node, [])
    return {p for p in out if norm(p.replace("|", " ")) != want}


def _banner() -> Node | None:
    """The notification on screen now. Looking for its window is cheap; reading it only happens when it is there."""
    import ApplicationServices as AX
    import Quartz
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        if w.get("kCGWindowOwnerName") in ("Notification Center", "NotificationCenter", "مركز الإشعارات"):
            root = AX.AXUIElementCreateApplication(int(w["kCGWindowOwnerPID"]))
            AX.AXUIElementSetMessagingTimeout(root, 0.4)
            return _read(root, 0.5)
    return None


def _about_him(a: dict) -> dict[str, set[str]]:
    here = {w["app"] for w in windows()}
    out = {app: about(node, a["who"]) for app in ([a["app"]] if a.get("app") else [c for c in CHATS if c in here])
           if (node := read_windows(app, budget=0.8))}
    if banner := _banner():
        out[""] = about(banner, a["who"])
    return out


def start_reply(a: dict) -> dict:
    if len(norm(a.get("who", ""))) < 2:
        raise Refused("Whose reply?", "رد مين؟")
    if a.get("app"):
        a["app"] = _app_name(a["app"])
    return {"had": sorted({digest(p) for pieces in _about_him(a).values() for p in pieces})}


def check_reply(a: dict, s: dict) -> Found:
    for app, pieces in _about_him(a).items():
        for p in pieces:
            if (d := digest(p)) in s["had"]:
                continue
            s["had"] = [*s["had"], d][-400:]
            if not _OWN.search(p) and not _IDLE.search(p):
                where = app or next((c for c in CHATS if norm(c) in norm(p)), "")
                return {"name": a["who"], "app": where}
    return None


# ---- a web page --------------------------------------------------------------------------------------------------
_NOISE = re.compile(r"\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]m)?|\d+\s+(?:seconds?|minutes?|mins?|hours?|days?)\s+ago|منذ \S+ \S+"
                    r"|[\d.,]+\s*[kKmM]?\s+(?:views|likes|online|watching|reads|users|visitors|مشاهدة)")


def digest(line: str) -> str:
    return hashlib.blake2b(line.encode(), digest_size=6).hexdigest()


class _Visible(html.parser.HTMLParser):
    HIDDEN = {"script", "style", "noscript", "template", "svg", "head", "iframe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self._deep = [], 0

    def handle_starttag(self, tag, attrs):
        # The closing tag of <head> may be left out, so the body always starts visible.
        self._deep = 0 if tag == "body" else self._deep + (tag in self.HIDDEN)

    def handle_endtag(self, tag):
        self._deep = max(0, self._deep - (tag in self.HIDDEN))

    def handle_data(self, data):
        if not self._deep and len(t := " ".join(data.split())) > 1:
            self.lines.append(t)


def page_lines(body: str) -> list[str]:
    """What a reader sees, without what changes by itself (clocks, "5 minutes ago", view counters)."""
    p = _Visible()
    p.feed(body)
    return [t for line in p.lines[:4000] if len(t := " ".join(_NOISE.sub("#", line).split())) > 1]


def fetch(url: str, tags: dict) -> list[str] | None:
    """The page's lines, or None when the server says it hasn't changed. No cookies, nothing about him is sent."""
    head = {"User-Agent": "Mozilla/5.0 (page watcher)", "Accept": "text/html,*/*;q=0.5"}
    head |= {k: v for k, v in (("If-None-Match", tags.get("etag")), ("If-Modified-Since", tags.get("date"))) if v}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=4) as r:
            body = r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
            tags.update(etag=r.headers.get("ETag"), date=r.headers.get("Last-Modified"))
            return page_lines(body)
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None
        raise


def start_page(a: dict) -> dict:
    if not a.get("url"):
        import maclife
        a["url"] = maclife.front_page()
    url = str(a["url"] or "")
    a["url"] = url if "://" in url else f"https://{url}"
    if not url or not re.match(r"https?://[^/\s]+", a["url"]):
        raise Refused("I need the address of the page.", "أحتاج رابط الصفحة.")
    tags: dict = {}
    try:
        lines = fetch(a["url"], tags) or []
    except (OSError, ValueError) as e:  # HTTPError and timeouts are OSErrors
        log(f"page: {e}")
        lines = []
    if sum(map(len, lines)) < 80:  # a page behind a login, or one that is built by scripts
        raise Refused("I can't read that page from outside your browser.", "ما أقدر أقرأ هالصفحة من برا المتصفح.")
    return {"lines": sorted({digest(t) for t in lines}), "tags": tags}


def check_page(a: dict, s: dict) -> Found:
    lines = fetch(a["url"], s["tags"])
    if lines is None:
        s.pop("_maybe", None)
        return None
    now, had = {digest(t): t for t in lines}, set(s["lines"])
    if now.keys() == had or len(lines) < 3:  # an almost empty answer is a server in trouble, not news
        s.pop("_maybe", None)
        return None
    maybe, s["_maybe"] = s.get("_maybe"), list(now)
    s["tags"] = {}      # ask for the whole page again
    if maybe is None:   # look twice: what is different every time is an advert, not a change
        s["_soon"] = 20
        return None
    fresh = [t for d, t in now.items() if d not in had and d in maybe]
    if not fresh and set(maybe) != now.keys():
        return None
    return {"name": re.sub(r"^https?://(www\.)?|/.*$", "", a["url"]), "new": max(fresh, key=len)[:90] if fresh else ""}


# ---- battery and clock ------------------------------------------------------------------------------------------------
def battery() -> tuple[int, bool, bool] | None:
    """(percent, plugged in, full), or None on a Mac without a battery."""
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=4).stdout
    m = re.search(r"(\d+)%;\s*([^;]+);", out)
    return (int(m[1]), "AC Power" in out, m[2].strip() == "charged" or m[1] == "100") if m else None


def power() -> tuple[int, str] | None:
    """(percent, "charging" | "full" | "held" | "battery"). Plugged in is not the same as charging: macOS often holds it at 80 %."""
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=4).stdout
    m = re.search(r"(\d+)%;\s*([^;]+);", out)
    if not m:
        return None
    n, s = int(m[1]), m[2].strip().lower()
    return n, "battery" if "AC Power" not in out else "charging" if s in ("charging", "finishing charge") else "full" if s == "charged" or n == 100 else "held"


def start_battery(a: dict) -> dict:
    now, want = battery(), max(1, min(int(a.get("level") or 100), 100))
    if now is None:
        raise Refused("This Mac has no battery.", "هالماك ما فيه بطارية.")
    if now[0] == want or want == 100 and now[2]:
        raise Refused(f"The battery is already at {now[0]} percent.", f"البطارية أصلا {now[0]} بالمية.")
    return {"level": want, "up": want > now[0]}


def check_battery(a: dict, s: dict) -> Found:
    if (now := battery()) is None:
        return None
    level, _, full = now
    hit = (level >= s["level"] or s["level"] == 100 and full) if s["up"] else level <= s["level"]
    return {"name": str(level), "full": level == 100 or s["level"] == 100} if hit else None


def start_time(a: dict) -> dict:
    due = float(a.get("due") or time.time() + float(a.get("minutes") or 0) * 60)
    if due <= time.time():
        raise Refused("In how many minutes?", "بعد كم دقيقة؟")
    return {"due": due}


def check_time(a: dict, s: dict) -> Found:
    return {"name": f"{float(a.get('minutes') or 0):g}"} if time.time() >= s["due"] else None


# ---- what she can wait for ------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Kind:
    every: float                                    # seconds between two checks
    start: Callable[[dict], dict]                   # looks at how things are now; Refused = pointless or impossible
    check: Callable[[dict, dict], Found]
    en: str                                         # what she says; {name}, {app}, {new} come from the check
    ar: str
    title: tuple[str, str]                          # how she calls this watch in a list
    slow: bool = False                              # may take seconds: runs beside the others


KINDS: dict[str, Kind] = {
    "download": Kind(3, start_download, check_download, "Your download is done: {name}.", "خلص التحميل: {name}.", ("the download", "التحميل")),
    "file": Kind(3, start_file, check_file, "{name} is ready.", "{name} جاهز.", ("the file {path}", "الملف {path}")),
    "process": Kind(2, start_process, check_process, "{name} has finished.", "{name} خلص.", ("{name} finishing", "{name} يخلص")),
    "app_opens": Kind(3, start_app_opens, check_app_opens, "{name} just opened.", "{name} انفتح.", ("{app} opening", "{app} ينفتح")),
    "app_quits": Kind(3, start_app_quits, check_app_quits, "{name} has closed.", "{name} تسكر.", ("{app} closing", "{app} يتسكر")),
    "window_opens": Kind(3, start_window_opens, check_window_opens, "A window opened: {name}.", "انفتحت نافذة: {name}.",
                         ("a window {title} {app}", "نافذة {title} {app}")),
    "window_closes": Kind(3, start_window_closes, check_window_closes, "“{name}” was closed.", "«{name}» تسكرت.",
                          ("the window {title} {app} closing", "نافذة {title} {app} تتسكر")),
    "title_changes": Kind(3, start_window_closes, check_title_changes, "It now says “{name}”.", "صار مكتوب «{name}».",
                          ("the title of {title} {app}", "عنوان {title} {app}")),
    "text_appears": Kind(4, lambda a: _start_text(a, True), check_text_appears, "“{name}” just showed up in {app}.", "طلع «{name}» في {app}.",
                         ("“{text}” in {app}", "«{text}» في {app}"), True),
    "text_gone": Kind(4, lambda a: _start_text(a, False), check_text_gone, "“{name}” is gone from {app}.", "راح «{name}» من {app}.",
                      ("“{text}” leaving {app}", "«{text}» يروح من {app}"), True),
    "reply": Kind(4, start_reply, check_reply, "{name} replied in {app}.", "{name} رد عليك في {app}.", ("{who} replying", "رد {who}"), True),
    "page": Kind(60, start_page, check_page, "{name} changed. There's something new: “{new}”.", "{name} تغير، فيه شي جديد: «{new}».",
                 ("changes on {url}", "تغير {url}"), True),
    "battery": Kind(60, start_battery, check_battery, "The battery is at {name} percent.", "البطارية وصلت {name} بالمية.",
                    ("the battery at {level}", "البطارية توصل {level}")),
    "time": Kind(3600, start_time, check_time, "Time's up, that was {name} minutes.", "خلص الوقت، مرت {name} دقيقة.",
                 ("{minutes} minutes", "{minutes} دقيقة")),
}


class _Words(dict):
    def __missing__(self, key):
        return ""


def _fill(pattern: str, values: dict) -> str:
    return " ".join(pattern.format_map(_Words({k: f"{v:g}" if isinstance(v, float) else v for k, v in values.items() if v is not None})).split())


def title(w: dict, lang: str = "") -> str:
    values = {**w["args"], "level": w["state"].get("level", ""), "path": Path(str(w["args"].get("path", ""))).name}
    return _fill(KINDS[w["kind"]].title[(lang or w["lang"]) == "ar"], values)


def sentence(w: dict, found: dict) -> str:
    """What she says when it happened: her own words if she chose some, else a plain sentence."""
    kind, ar = KINDS[w["kind"]], w["lang"] == "ar"
    if fail := found.get("failed"):
        return fail[ar]
    if w["text"]:
        return w["text"]
    if w["kind"] == "battery" and found.get("full"):
        return "البطارية فل." if ar else "The battery is full."
    if w["kind"] == "page" and not found.get("new"):
        return f"{found['name']} تغير." if ar else f"{found['name']} changed."
    if w["kind"] == "time" and found["name"] == "0":
        return "حان الوقت." if ar else "It's time."
    if w["kind"] == "reply" and not found.get("app"):
        return f"{found['name']} رد عليك." if ar else f"{found['name']} replied."
    return _fill(kind.ar if ar else kind.en, found)


# ---- the list (any process) ---------------------------------------------------------------------------------------------------
class Watches:
    def __init__(self, folder: Path = FOLDER):
        self.folder = Path(folder)
        self.file = JsonFile(self.folder / "watches.json", [])

    def list(self) -> list[dict]:
        return [w for w in self.file.read() if isinstance(w, dict) and w.get("kind") in KINDS]

    def add(self, kind: str, lang: str = "en", say: str = "", hours: float = HOURS, **args: Any) -> dict:
        """Start waiting; `say` = her own words for when it happens. Raises Refused when it is already so,
        or can't be watched."""
        if kind not in KINDS:
            raise Refused(f"I can wait for: {', '.join(KINDS)}.", "ما أقدر أنتظر هالشي.")
        if len(self.list()) >= MOST:
            raise Refused(f"I'm already waiting for {MOST} things; cancel one first.", f"أنتظر {MOST} أشياء، ألغ واحد أول.")
        args = {k: v for k, v in args.items() if v not in (None, "")}
        state, now = KINDS[kind].start(args), time.time()
        until = now + max(0.02, min(float(hours or HOURS), MOST_HOURS)) * 3600
        w = {"id": uuid.uuid4().hex[:6], "kind": kind, "args": args, "state": state, "lang": "ar" if lang == "ar" else "en",
             "text": " ".join(say.split())[:300], "made": now, "until": max(until, state.get("due", 0) + 60)}
        with self.file.change() as all_:
            for old in all_:
                if (old.get("kind"), old.get("args")) == (kind, args):
                    raise Refused(f"I'm already waiting for {title(w)}.", f"أنا أصلا أنتظر {title(w, 'ar')}.")
            if len(all_) >= MOST:  # counted again: another process may have added one meanwhile
                raise Refused(f"I'm already waiting for {MOST} things.", f"أنتظر {MOST} أشياء.")
            all_.append(w)
        return w

    def cancel(self, which: str) -> list[dict]:
        """By id, by words from its title, or "all"."""
        want = norm(which)

        def meant(w: dict) -> bool:
            return want in ("all", "everything", "كل", "الكل", "كلها") or which.strip() == w["id"] or bool(want) and want in norm(
                " ".join((title(w, "en"), title(w, "ar"), w["text"], w["kind"], *map(str, w["args"].values()))))
        with self.file.change() as all_:
            gone = [w for w in all_ if w.get("kind") in KINDS and meant(w)]
            all_[:] = [w for w in all_ if w not in gone]
        return gone

    def claim(self, wid: str) -> bool:
        """Take a watch off the list. Only the one who gets True may announce it, so it is said once."""
        with self.file.change() as all_:
            n = len(all_)
            all_[:] = [w for w in all_ if w.get("id") != wid]
            return len(all_) < n


# ---- the one who looks (main.py) --------------------------------------------------------------------------------------------------
class Watcher:
    """Looks after every watch and emits {"ev":"watch","id","text","lang"} exactly once for each."""

    def __init__(self, emit: Callable[[dict], Any], folder: Path = FOLDER):
        self.watches, self._emit = Watches(folder), emit
        self._live: dict[str, dict] = {}  # id -> {"state", "next", "busy", "fails"}
        self._thread: threading.Thread | None = None
        self._stop, self._guard = threading.Event(), None
        self._bell_r, self._bell_w = os.pipe()

    def start(self) -> bool:
        """False when another process already does this; two would announce at the same time."""
        folder = self.watches.folder
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._guard = open(folder / "watcher.lock", "w")
        try:
            fcntl.flock(self._guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._guard.close()
            log("another process is already watching")
            return False
        self._thread = threading.Thread(target=self._go, name="watcher", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        os.write(self._bell_w, b"x")
        if self._thread:
            self._thread.join(2)
        if self._guard:
            self._guard.close()

    def _go(self) -> None:
        # Sleep until the next check, or until the list changes: its folder tells us, nobody has to ask.
        folder = os.open(self.watches.folder, os.O_RDONLY)
        kq = select.kqueue()
        kq.control([select.kevent(folder, select.KQ_FILTER_VNODE, select.KQ_EV_ADD | select.KQ_EV_CLEAR, select.KQ_NOTE_WRITE),
                    select.kevent(self._bell_r, select.KQ_FILTER_READ, select.KQ_EV_ADD)], 0)
        while not self._stop.is_set():
            try:
                nap = self.tick()
            except Exception as e:  # whatever happens to one round, the others must still come
                log(f"{type(e).__name__}: {e}")
                nap = 5.0
            if any(e.ident == self._bell_r for e in kq.control(None, 4, max(0.05, min(nap, LONGEST_NAP)))):
                os.read(self._bell_r, 64)
        kq.close()
        os.close(folder)

    def tick(self, inline: bool = False) -> float:
        """Check what is due; returns the seconds until the next one."""
        everything = self.watches.list()
        for gone in self._live.keys() - {w["id"] for w in everything}:
            del self._live[gone]
        now, soonest = time.time(), LONGEST_NAP
        for w in everything:
            live = self._live.setdefault(w["id"], {"state": {**w["state"]}, "next": 0.0, "busy": False, "fails": 0})
            if live["busy"]:
                continue
            if w["state"].get("due"):   # a timer knows its moment
                live["next"] = w["state"]["due"]
            if now >= live["next"]:
                live["busy"] = True
                if KINDS[w["kind"]].slow and not inline:
                    threading.Thread(target=self._check, args=(w, live, True), daemon=True).start()
                    continue
                self._check(w, live)
            soonest = min(soonest, live["next"] - time.time())
        return max(0.0, soonest)

    def _check(self, w: dict, live: dict, ring: bool = False) -> None:
        kind, t0, found = KINDS[w["kind"]], time.monotonic(), None
        try:
            found = kind.check(w["args"], live["state"])
            live["fails"] = 0
        except Exception as e:
            live["fails"] += 1
            if live["fails"] in (1, 20):
                log(f"{title(w, 'en')}: {type(e).__name__}: {e}")
        took = time.monotonic() - t0
        every = live["state"].pop("_soon", 0) or kind.every * min(2 ** live["fails"], 16)
        live["next"] = time.time() + max(every, took * SHARE)
        if found is None and time.time() >= w["until"]:
            hours = round((w["until"] - w["made"]) / 3600, 1)
            found = {"failed": (f"I stopped waiting for {title(w, 'en')}; it didn't happen in {hours:g} hours.",
                                f"وقفت أنتظر {title(w, 'ar')}، ما صار شي خلال {hours:g} ساعات.")}
        try:
            if found is not None:
                self._announce(w, found)
        except Refused as e:  # the list was locked: it stays on it, and the next round says it
            log(f"{w['id']}: {e}")
        finally:
            live["busy"] = False
            if ring:  # it ran beside the main thread, which has to know when the next check is
                os.write(self._bell_w, b"x")

    def _announce(self, w: dict, found: dict) -> None:
        text = sentence(w, found)
        if self.watches.claim(w["id"]):
            log(f"{w['id']} {w['kind']}: happened after {time.time() - w['made']:.0f}s")
            self._emit({"ev": "watch", "id": w["id"], "text": text, "lang": w["lang"]})


class Watch(Watcher):
    """The Watcher as main.py uses it: it works from the moment it exists."""

    def __init__(self, emit: Callable[[dict], Any], folder: Path = FOLDER):
        super().__init__(emit, folder)
        self.start()
