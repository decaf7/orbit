"""Fast Mac actions, done without any AI call.

instant.py turns a sentence into Steps; run() does one Step and says what really happened.
Accessibility and scripting come first: they act on one exact app, window or menu item and can be checked
afterwards. Keys and wheel events are the last resort, and only go out once the right app is in front.
Nothing here may hang: every script has a hard time limit.
"""
from __future__ import annotations

import ctypes
import difflib
import functools
import json
import os
import random
import math
import re
import struct
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import ApplicationServices as AX
import Quartz

import checking
import keyboards
import open_app_wait
import window_moves
from ax_tree import _LETTERS, _attr, _frame
from options import hurrying

SCRIPT_TIMEOUT = 2.0
AX_TIMEOUT = 0.6  # a busy app must not freeze Orbit


@dataclass(frozen=True)
class Step:
    op: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class Result:
    ok: bool
    say: str = ""
    detail: str = ""
    sure: bool = True           # False: the key went out, but nobody could see whether it worked


# ---- words ------------------------------------------------------------------------------------
_MARKS = re.compile(r"[\u064b-\u065f\u0670\u0640\u200e\u200f]")

FACTS = None              # app.py puts its Facts here


def norm(text: str) -> str:
    """One spelling for matching: lower case, no accents or tashkeel, أإآ->ا, ة->ه, ى->ي, plain digits."""
    s = unicodedata.normalize("NFKD", text.replace("’", "'")) if text.isascii() else _MARKS.sub("", text)
    return " ".join(s.translate(_LETTERS).lower().split())


def _squash(text: str) -> str:
    return re.sub(r"[^\w]", "", norm(text))


_last_line: dict[str, str] = {}
LINES = {
    "open": (["Here's {x}.", "{x} is up.", "{x}, there you go."], ["هذا {x}.", "فتحت لك {x}.", "تفضل، {x}."]),
    "quit": (["{x} is closed.", "Closed {x}."], ["سكرت {x}.", "قفلت لك {x}."]),
    "hide": (["{x} is out of the way.", "Hid {x}."], ["خفيت {x}.", "أخفيت لك {x}."]),
    "volume": (["Volume's at {x}.", "It's at {x} now."], ["الصوت على {x}.", "خليته على {x}."]),
    "bright": (["Brightness is at {x}.", "It's at {x} percent."], ["الإضاءة على {x}.", "خليت الإضاءة {x}."]),
    "muted": (["Muted.", "Sound's off."], ["كتمته.", "سكت الصوت."]),
    "unmuted": (["Sound's back.", "It's back on."], ["رجع الصوت.", "شغلت الصوت."]),
    "shot": (["Got it, it's on your desktop.", "Screenshot's on the desktop."],
             ["صورتها، على سطح المكتب.", "الصورة على سطح المكتب."]),
    "dark": (["Dark mode's on.", "There, dark."], ["شغلت الوضع الداكن.", "صار داكن."]),
    "light": (["Light mode's on.", "There, light."], ["شغلت الوضع الفاتح.", "صار فاتح."]),
}


def _line(kind: str, ar: bool, x: object = "") -> str:
    """One of a few ways to say it, never the same one twice in a row."""
    options = LINES[kind][1 if ar else 0]
    pick = random.choice([o for o in options if o != _last_line.get(kind)] or options)
    _last_line[kind] = pick
    return pick.format(x=x)


def _no(ar: bool, en: str, arabic: str, detail: str = "") -> Result:
    return Result(False, arabic if ar else en, detail or en)


# ---- scripts ------------------------------------------------------------------------------------
def _post(ev, pid: int = 0) -> None:
    """Every key and wheel event of Orbit's is signed, so takeover.py never takes it for the user's."""
    import takeover
    takeover.mark(ev)
    if pid:
        Quartz.CGEventPostToPid(pid, ev)
    else:
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def _cmd(args: list[str], timeout: float = SCRIPT_TIMEOUT) -> tuple[bool, str]:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout:g}s"
    except OSError as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip()


def _osa(script: str, timeout: float = SCRIPT_TIMEOUT) -> tuple[bool, str]:
    return _cmd(["osascript", "-e", script], timeout)


def late(out: str) -> bool:
    """The app did not answer in time. The order went out and may still happen: sending it again could do it twice."""
    return out.startswith("timed out") or "-1712" in out


def _wait(test: Callable[[], Any], seconds: float, every: float = 0.03) -> Any:
    """The first truthy answer of test() within `seconds`, else its last answer."""
    end = time.monotonic() + seconds
    with checking.Look():
        while not (got := test()) and time.monotonic() < end:
            checking.tick()
            time.sleep(every)
    return got


# ---- what "open X" can mean -----------------------------------------------------------------------
APP_DIRS = ["/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities",
            str(Path.home() / "Applications"), str(Path.home() / "Applications/Chrome Apps.localized")]
FINDER = "/System/Library/CoreServices/Finder.app"
CHROMIUM = {"Google Chrome", "Brave Browser", "Microsoft Edge", "Vivaldi", "Arc", "Chromium"}
BROWSERS = CHROMIUM | {"Safari", "Firefox", "Tor Browser"}
TABBED = BROWSERS | {"Terminal", "iTerm", "Finder", "Xcode", "Obsidian", "Visual Studio Code", "Cursor"}

# real app name -> other ways people say it, what speech recognition makes of it, and Arabic
ALIASES = {
    "Google Chrome": "chrome, google crome, crome, كروم, قوقل كروم, جوجل كروم, الكروم, المتصفح, browser, the browser, my browser",
    "Safari": "safary, سفاري, السفاري, سافاري",
    "Stremio": "stream you, streamio, stream io, stream eo, streamyo, stremeo, streaming oh, stream yo, ستريميو, ستريمو, سترميو",
    "Spotify": "spotty fi, spot if i, spotifi, سبوتيفاي, سبوتفاي, سبوتيفي",
    "Apps": "launchpad, launch pad, لانش باد, اللانش باد",              # its name since macOS 26
    "Notes": "apple notes, my notes, notes app, الملاحظات, ملاحظات, النوتس, نوتس, النوت, نوت",
    "WhatsApp": "whats app, what's app, what sapp, واتساب, الواتساب, واتس اب, الواتس, واتس",
    "Terminal": "the terminal, تيرمنال, الترمنال, ترمنال, الطرفيه",
    "iTerm": "i term, iterm2",
    "Finder": "الفايندر, فايندر, الملفات",
    "System Settings": "settings, the settings, system preferences, system prefs, sys prefs, mac settings, الاعدادات, اعدادات, الضبط, ضبط, اعدادات النظام",
    "Calendar": "my calendar, calender, التقويم, تقويم, الكالندر, كالندر",
    "Mail": "apple mail, my mail, البريد, بريد, الايميل, الميل, ميل",
    "Messages": "my messages, imessage, i message, الرسايل, الرسائل, رسايل",
    "Photos": "my photos, الصور, صور",
    "Music": "apple music, الموسيقي, موسيقي, ابل ميوزك",
    "Maps": "apple maps, الخرايط, الخرائط, خرائط",
    "Calculator": "calc, الحاسبه, حاسبه, الاله الحاسبه",
    "Reminders": "my reminders, التذكيرات, تذكيرات",
    "Clock": "الساعه, ساعه",
    "Weather": "الطقس, طقس",
    "Contacts": "my contacts, جهات الاتصال, الاسماء",
    "FaceTime": "face time, فيس تايم, فيستايم",
    "App Store": "the app store, آب ستور, اب ستور, متجر التطبيقات",
    "Preview": "بريفيو, المعاينه",
    "Discord": "this cord, disc cord, ديسكورد, دسكورد",
    "Obsidian": "ob sidian, obsidion, اوبسيديان, اوبسديان",
    "ChatGPT": "chat gpt, chat g p t, chatgbt, شات جي بي تي",
    "Microsoft Word": "word, ms word, وورد, الوورد, الورد",
    "Microsoft Excel": "excel, ms excel, اكسل, الاكسل, اكسيل",
    "Microsoft PowerPoint": "powerpoint, power point, بوربوينت, باوربوينت",
    "Microsoft Outlook": "outlook, out look, اوتلوك, اوت لوك",
    "Microsoft Teams": "teams, تيمز, التيمز",
    "Microsoft OneNote": "onenote, one note, ون نوت",
    "Xcode": "x code, ex code, اكس كود",
    "Visual Studio Code": "vs code, v s code, vscode",
    "Blender": "بلندر",
    "Krita": "كريتا, كرتا",
    "Keynote": "كينوت, كي نوت",
    "Claude": "كلود",
    "Podcasts": "podcast, البودكاست, بودكاست",
    "Activity Monitor": "مراقب النشاط",
    "VoiceMemos": "voice memos, voice memo, المذكرات الصوتيه",
    "FindMy": "find my",
    "QuickTime Player": "quicktime, quick time",
    "Freeform": "free form, فري فورم",
    "Unzip - RAR ZIP 7Z Unarchiver": "unarchiver",
}
_AMAZONS = {"SA": "sa", "AE": "ae", "EG": "eg", "TR": "com.tr", "GB": "co.uk", "IE": "ie", "DE": "de", "AT": "de", "FR": "fr", "IT": "it", "ES": "es", "NL": "nl", "BE": "com.be", "SE": "se", "PL": "pl",
            "CA": "ca", "MX": "com.mx", "BR": "com.br", "IN": "in", "JP": "co.jp", "SG": "sg", "AU": "com.au", "ZA": "co.za"}
_LIVES = {"Asia/Riyadh": "SA", "Asia/Dubai": "AE", "Africa/Cairo": "EG"}


def _amazon() -> str:
    """The shop of this Mac's country. The time zone goes before the region, because many people here keep the region on United States."""
    try:
        from Foundation import NSLocale, NSTimeZone
        land = _LIVES.get(str(NSTimeZone.localTimeZone().name())) or str(NSLocale.currentLocale().objectForKey_("kCFLocaleCountryCodeKey") or "")
    except Exception:  # noqa: BLE001 - then the one for everybody else
        land = ""
    return "https://www.amazon." + _AMAZONS.get(land, "com")


AMAZON = _amazon()
SITES = {
    "YouTube": ("https://www.youtube.com", "youtube, you tube, u tube, yt, يوتيوب, اليوتيوب, اليوتوب, يوتوب"),
    "Google": ("https://www.google.com", "google, قوقل, جوجل, غوغل"),
    "Gmail": ("https://mail.google.com", "gmail, g mail, جيميل, الجيميل, جي ميل"),
    "X": ("https://x.com", "x, twitter, x.com, تويتر, تويتر اكس, منصه اكس, اكس"),
    "Instagram": ("https://www.instagram.com", "instagram, insta gram, insta, انستقرام, انستغرام, الانستقرام, انستا"),
    "TikTok": ("https://www.tiktok.com", "tiktok, tik tok, تيك توك, التيك توك"),
    "Snapchat": ("https://web.snapchat.com", "snapchat, snap chat, سناب, سناب شات, السناب"),
    "Facebook": ("https://www.facebook.com", "facebook, face book, fb, فيسبوك, فيس بوك"),
    "LinkedIn": ("https://www.linkedin.com", "linkedin, linked in, لينكدان, لينكد ان"),
    "Reddit": ("https://www.reddit.com", "reddit, read it dot com, ريديت, ريدت"),
    "GitHub": ("https://github.com", "github, git hub, قيت هب, جيت هب"),
    "Netflix": ("https://www.netflix.com", "netflix, net flix, نتفلكس, نتفليكس"),
    "Shahid": ("https://shahid.mbc.net", "shahid, شاهد"),
    "Twitch": ("https://www.twitch.tv", "twitch, تويتش"),
    "Kick": ("https://kick.com", "kick, kick.com, كيك"),
    "Amazon": (AMAZON, "amazon, امازون"),
    "Noon": ("https://www.noon.com", "noon.com, موقع نون"),
    "Wikipedia": ("https://www.wikipedia.org", "wikipedia, ويكيبيديا"),
    "Google Maps": ("https://maps.google.com", "google maps, gmaps, g maps, قوقل ماب, قوقل مابس, خرايط قوقل"),
    "Google Drive": ("https://drive.google.com", "google drive, g drive, gdrive, قوقل درايف"),
    "Google Translate": ("https://translate.google.com", "google translate, ترجمه قوقل, مترجم قوقل"),
    "ChatGPT": ("https://chatgpt.com", "chatgpt, chat gpt, chat g p t, شات جي بي تي"),
    "WhatsApp": ("https://web.whatsapp.com", "whatsapp web, واتساب ويب"),
    "Vercel": ("https://vercel.com/dashboard", "vercel, فيرسل"),
    "Supabase": ("https://supabase.com/dashboard", "supabase, super base, supa base"),
    "Figma": ("https://www.figma.com", "figma, فيقما, فيجما"),
    "Pinterest": ("https://www.pinterest.com", "pinterest, بنترست"),
    "Hacker News": ("https://news.ycombinator.com", "hacker news"),
}
# Each site's own page of results. Only addresses that were tried and kept the word; a site without a line here is Claude's to search.
SEARCH_AT = {"Wikipedia": "https://en.wikipedia.org/w/index.php?search=", "GitHub": "https://github.com/search?q=", "Pinterest": "https://www.pinterest.com/search/pins/?q=",
             "Google Maps": "https://www.google.com/maps/search/", "Netflix": "https://www.netflix.com/search?q=", "LinkedIn": "https://www.linkedin.com/search/results/all/?keywords=",
             "Twitch": "https://www.twitch.tv/search?term=",
             "Amazon": AMAZON + "/s?k="}         # not tried: the shop turns scripts away
FOLDERS = {
    "Downloads": ("~/Downloads", "downloads, download, التنزيلات, تنزيلات, التحميلات, الداونلود, الداونلودز"),
    "Documents": ("~/Documents", "documents, المستندات, مستندات, الدوكيومنتس"),
    "Desktop": ("~/Desktop", "desktop, سطح المكتب"),
    "Pictures": ("~/Pictures", "pictures"),
    "Movies": ("~/Movies", "movies"),
    "Applications": ("/Applications", "applications, التطبيقات, البرامج"),
    "Home": ("~", "home folder, my home folder, المجلد الرييسي"),
    "iCloud Drive": ("~/Library/Mobile Documents/com~apple~CloudDocs", "icloud drive, icloud, i cloud drive, ايكلاود"),
}


def search_at(site: str, words: str) -> str:
    """Where this site shows what it has for these words, or ""."""
    base = SEARCH_AT.get(site, "")
    if site == "Wikipedia" and re.search("[\u0621-\u064a]", words):
        base = base.replace("//en.", "//ar.")
    return base and base + (urllib.parse.quote(words, safe="") if base.endswith("/") else urllib.parse.quote_plus(words))


@dataclass(frozen=True)
class Target:
    kind: str   # "app" | "site" | "folder"
    name: str
    where: str  # bundle path, address or folder


_index: tuple[float, dict[str, Target], dict[str, Target]] = (0.0, {}, {})


_MAKER = re.compile(r"(?i)^(?:adobe|microsoft|google|affinity|jetbrains|autodesk|blackmagic)\s+")
_YEAR = re.compile(r"\s+(?:20\d\d|v?\d+(?:\.\d+)*|CC|Pro \d\d?|(?:IDEA )?(?:CE|Community Edition)|IDEA|Classic|\d+ Suite)$|\.us$")      # "zoom.us" is the name of Zoom's own file


def _shorter(name: str) -> tuple[str, str]:
    """"Affinity Designer 2" -> "affinitydesigner", "designer"."""
    plain = _YEAR.sub("", name)
    return _squash(plain), _squash(_MAKER.sub("", plain))


def set_apps(apps: dict[str, str]) -> None:
    """Use exactly these apps (name -> path): _apps() after a scan, and the tests."""
    global _index
    found, spoken = {}, {}
    for name, path in apps.items():
        found[_squash(name)] = Target("app", name, path)
    for table, kind in ((SITES, "site"), (FOLDERS, "folder")):
        for name, (where, words) in table.items():
            for w in words.split(","):
                spoken[_squash(w)] = Target(kind, name, where)
    for name, app in list(found.items()):                 # "Adobe Photoshop 2026" is also Photoshop, unless something else has that name
        for short in _shorter(app.name):
            if len(short) >= 4 and short != name and short not in found and short not in spoken:
                spoken[short] = app
    for name, words in ALIASES.items():  # an installed app wins over the site of the same name
        if app := found.get(_squash(name)):
            for w in words.split(","):
                spoken[_squash(w)] = app
    for word, name in KNOWN.items():     # "brave", "السلاك": short names count for closing and hiding too
        if (app := found.get(_squash(name)) or spoken.get(_squash(name))) and app.kind == "app":
            spoken.setdefault(word, app)
    _index = (time.monotonic(), {**spoken, **found}, found)


def _apps() -> dict[str, Target]:
    # A scan takes a few ms, so it is cached; a new app is found within five minutes.
    if not _index[1] or 0 < _index[0] < time.monotonic() - 300:
        apps = {"Finder": FINDER}
        inside = []
        for d in APP_DIRS:
            try:
                for e in os.scandir(d):
                    if e.name.endswith(".app") and not e.name.startswith("."):
                        apps.setdefault(e.name[:-4], e.path)
                    elif d in APP_DIRS[:1] and not e.name.startswith(".") and e.name != "Utilities" and e.is_dir():
                        inside.append(e.path)            # "/Applications/Adobe Photoshop 2026/Adobe Photoshop 2026.app", "/Applications/Setapp/..."
            except OSError:
                continue
        for d in inside[:200]:
            try:
                for e in os.scandir(d):
                    if e.name.endswith(".app") and not re.search(r"(?i)uninstall|updater?\b|helper|crash", e.name):
                        apps.setdefault(e.name[:-4], e.path)
            except OSError:
                continue
        set_apps(apps)
    return _index[1]


def resolve(name: str, kinds: tuple[str, ...] = ("app", "site", "folder")) -> Target | None:
    """The app, site or folder meant by `name`, or None when it is not clearly one of them."""
    names, key = _apps(), _squash(name)
    if not key:
        return None
    for k in (key, key.removeprefix("ال"), "ال" + key if key != "ورد" else ""):       # "ورد" without the article are flowers
        if (t := names.get(k)) and t.kind in kinds:
            return t
    if len(key) < 5 or key.removeprefix("ال") in _OTHER_WORDS:
        return None  # short words are too easy to mistake for each other
    # Only a different ending makes another word, not a mishearing: "the message" is not the Messages app, "الصورة" is not الصور.
    # The article is left out of the likeness: with it "الاكل", the food, would be Excel and "العميل", the client, Mail.
    stem = key.removeprefix("ال")
    scored = sorted(((difflib.SequenceMatcher(None, stem, x).ratio(), k) for k in names
                     if (x := k.removeprefix("ال")) and abs(len(x) - len(stem)) <= 2 and x[0] == stem[:1] and names[k].kind in kinds
                     and not x.startswith(stem) and not stem.startswith(x)), reverse=True)
    if not scored or scored[0][0] < 0.86 or a_word(key):      # "open world", "close the contract": said on purpose
        return None
    best = names[scored[0][1]]
    rival = next((r for r, k in scored if names[k] != best), 0.0)
    return best if scored[0][0] - rival > 0.05 else None


# Real words the ears write for an app's name. They only count after "open" and its like, and only while no app is really called that.
# Names that are no word at all are found by their sound, in heard().
MISHEARD = {"Google Chrome": ("corn", "chrom", "chroma", "grome", "crow me", "chromes", "groom", "crumb", "krome", "khrome"), "Safari": ("so far e", "sef ari", "suffer e"),
            "Spotify": ("spot a fly", "sporty fi", "spot the fi"), "Discord": ("this chord", "discard", "disc chord"), "Finder": ("fine there",),
            "WhatsApp": ("what sup", "whats up", "what's up"), "Notes": ("nodes",), "Calendar": ("calender", "colander"),
            "Microsoft Word": ("world",), "Messages": ("massages",), "Reminders": ("remainders",), "System Settings": ("sittings",), "Stremio": ("streamer", "stream", "streams", "streaming", "stream it", "stream yeah"), "Logic Pro": ("logic",), "Snapchat": ("snap",),
            "Claude": ("cloud", "clod", "claud", "clawed"),
            "TikTok": ("touch", "tick tock", "tic toc", "tick talk", "tic tac", "tech talk", "tick tuck", "tic tock")}
_SOUNDS = ((r"ph", "f"), (r"ght", "t"), (r"ch(?=[rl])|ck|q|kh|c(?![eihy])|ch$", "k"), (r"c(?=[eiy])|z", "s"), (r"x", "ks"), (r"wh", "w"), (r"y$", "i"), (r"e$", ""), (r"(.)\1", r"\1"))


def _sound(word: str) -> str:
    for a, b in _SOUNDS:
        word = re.sub(a, b, word)
    return word


# Arabic has no word list on the Mac. These words look like the name of an app: programme, headphones, analyses, counters...
_OTHER_WORDS = frozenset("برنامج سماعه سابعه تحليلات عدادات اعتمادات طقوس جميل مولفات مخلفات مغلفات مكلفات ملفقات مسندات سنجاب شواهد سلامك سلاحك توتر سفري ساري بندر تيليجراف تيليغراف".split())


@functools.lru_cache(maxsize=1)
def _english() -> str:
    """The word list of every Mac: what stands in it was said on purpose. Read once, when a name was not found. One text, because a set took 25 MB."""
    try:
        return "\n" + Path("/usr/share/dict/words").read_text().lower() + "\n"
    except OSError:
        return ""


@functools.lru_cache(maxsize=512)
def a_word(word: str) -> bool:
    """An English word, or its plural."""
    return word.isascii() and any(f"\n{w}\n" in _english() for w in {word, word.rstrip("s")})


def heard(name: str) -> Target | None:
    """The app a misheard name sounds like ("krome", "sofari"), when it is exactly one. Only for opening, which does no harm."""
    said = " ".join(norm(name).split())
    for app, words in MISHEARD.items():
        if said in words and (t := resolve(app, ("app", "site"))):
            # "stream" may be Stremio or Steam: with both on the Mac it is no clear order
            return None if any(o.kind == "app" and o.name != t.name and difflib.SequenceMatcher(None, _squash(o.name), said).ratio() > 0.86 for o in set(_apps().values())) else t
    key = _squash(name)
    if len(key) < 5 or not key.isascii() or not key.isalpha() or not _english() or a_word(key) or a_word(said):
        return None
    s, bare = _sound(key), lambda x: re.sub(r"[aeiouy]", "", x)
    if len(bare(s)) < 3:
        return None
    near = {t.name: t for k, t in _apps().items() if t.kind == "app" and k.isascii() and bare(_sound(k)) == bare(s) and difflib.SequenceMatcher(None, _sound(k), s).ratio() >= 0.75}
    return next(iter(near.values())) if len(near) == 1 else None


# Apps people ask for by name. When one is not on this Mac, that is the answer at once, without a long search by Claude.
KNOWN = {_squash(n): n for n in ("Arc", "Firefox", "Brave Browser", "Microsoft Edge", "Opera", "Vivaldi", "Photoshop", "Illustrator", "Premiere Pro", "After Effects", "Lightroom", "InDesign",
         "Final Cut Pro", "Logic Pro", "GarageBand", "iMovie", "DaVinci Resolve", "Blender", "Sketch", "Affinity Designer", "Affinity Photo", "Slack", "Telegram", "Signal", "Zoom", "Skype",
         "Discord", "WhatsApp", "Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint", "Microsoft Outlook", "Microsoft Teams", "Microsoft OneNote", "Obsidian", "Evernote", "Notion", "Todoist",
         "Spotify", "VLC", "Stremio", "Steam", "Minecraft", "Roblox", "OBS", "Visual Studio Code", "Cursor", "Xcode", "PyCharm", "IntelliJ", "Android Studio", "Docker", "Postman", "iTerm", "Warp",
         "Raycast", "Alfred", "1Password", "Google Chrome", "Pages", "Numbers", "Keynote", "AutoCAD", "Unity", "Audacity", "Ableton Live", "CapCut", "TeamViewer", "AnyDesk")}
KNOWN |= {_squash(w): n for w, n in (("chrome", "Google Chrome"), ("word", "Microsoft Word"), ("excel", "Microsoft Excel"), ("powerpoint", "Microsoft PowerPoint"), ("outlook", "Microsoft Outlook"),
         ("teams", "Microsoft Teams"), ("edge", "Microsoft Edge"), ("brave", "Brave Browser"), ("vs code", "Visual Studio Code"), ("premiere", "Premiere Pro"), ("davinci", "DaVinci Resolve"),
         ("فوتوشوب", "Photoshop"), ("الفوتوشوب", "Photoshop"), ("تيليجرام", "Telegram"), ("تلقرام", "Telegram"), ("التلقرام", "Telegram"), ("سلاك", "Slack"), ("زوم", "Zoom"), ("فايرفوكس", "Firefox"),
         ("تيليقرام", "Telegram"), ("تليجرام", "Telegram"), ("تليقرام", "Telegram"), ("تلغرام", "Telegram"), ("تيليغرام", "Telegram"), ("نوشن", "Notion"), ("ستيم", "Steam"), ("visual studio", "Visual Studio Code"),
         ("في اس كود", "Visual Studio Code"), ("فيجوال ستوديو", "Visual Studio Code"), ("كيرسر", "Cursor"), ("بريمير", "Premiere Pro"), ("final cut", "Final Cut Pro"), ("فاينل كت", "Final Cut Pro"))}


def missing(name: str) -> str:
    """The real app meant, which is not on this Mac, or ""."""
    key = _squash(name)
    return "" if resolve(name) else KNOWN.get(key) or KNOWN.get(key.removeprefix("ال")) or ""


WEB = {"Slack": "https://app.slack.com", "Zoom": "https://app.zoom.us/wc", "Notion": "https://www.notion.so", "Telegram": "https://web.telegram.org", "Discord": "https://discord.com/app",
       "WhatsApp": "https://web.whatsapp.com", "Spotify": "https://open.spotify.com", "Todoist": "https://app.todoist.com", "Visual Studio Code": "https://vscode.dev",
       "Microsoft Word": "https://www.office.com", "Microsoft Excel": "https://www.office.com", "Microsoft PowerPoint": "https://www.office.com",
       "Microsoft Outlook": "https://outlook.office.com", "Microsoft Teams": "https://teams.microsoft.com"}       # the same thing in the browser: offered, never opened by itself


def elsewhere(name: str) -> Target | None:
    """An app outside the usual folders. Spotlight knows it in about 30 ms; asked only when the name was not found."""
    if not re.fullmatch(r"[\w .&+-]{2,40}", name):
        return None
    ok, out = _cmd(["mdfind", "-onlyin", "/", f"kMDItemContentType == 'com.apple.application-bundle' && kMDItemDisplayName == '*{name}*'cd"], 1.0)
    want = _squash(name)
    for path in out.splitlines() if ok else ():
        stem = Path(path).stem
        if path.count(".app") == 1 and not re.search(r"/(?:\.Trash|Library|node_modules|DerivedData)/", path) and not path.startswith("/Volumes/") \
                and want in (_squash(stem), *_shorter(stem)):
            t = Target("app", stem, path)
            _apps()[_squash(stem)] = _index[2][_squash(stem)] = t      # so that "close it" and "quit it" know it too
            return t
    return None


# ---- apps that are running --------------------------------------------------------------------------
def _app(pid: int):
    from AppKit import NSRunningApplication
    return NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)


def _bundle_id(path: str) -> str:
    from Foundation import NSBundle
    b = NSBundle.bundleWithPath_(path)
    return str(b.bundleIdentifier() or "") if b is not None else ""


def _pid_of(t: Target) -> int | None:
    # Asked by bundle id, which is always fresh: NSWorkspace's own list never updates in a process without a run loop.
    from AppKit import NSRunningApplication
    bid = _bundle_id(t.where)
    for a in (NSRunningApplication.runningApplicationsWithBundleIdentifier_(bid) or []) if bid else []:
        if not a.isTerminated():
            return int(a.processIdentifier())
    return None


def running(name: str) -> bool:
    """Whether this app is open now."""
    t = resolve(name, ("app",))
    return bool(t and _pid_of(t))


def _ax(pid: int):
    el = AX.AXUIElementCreateApplication(pid)
    AX.AXUIElementSetMessagingTimeout(el, AX_TIMEOUT)
    return el


def _set(el, name: str, value) -> bool:
    return AX.AXUIElementSetAttributeValue(el, name, value) == 0


def _press(el) -> bool:
    return AX.AXUIElementPerformAction(el, "AXPress") == 0


class _Serial(ctypes.Structure):
    _fields_ = [("high", ctypes.c_uint32), ("low", ctypes.c_uint32)]


def _front_direct() -> int | None:
    """Asked from macOS itself: 0.05 ms, where lsappinfo is two programs to start (11 to 16 ms). An old call, so None when a macOS no longer has it."""
    try:
        app, pid = _Serial(), ctypes.c_int32()
        if _AS.GetFrontProcess(ctypes.byref(app)) == 0 and _AS.GetProcessPID(ctypes.byref(app), ctypes.byref(pid)) == 0 and pid.value > 0:
            return pid.value
    except AttributeError:
        pass
    return None


_AS = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")


def front_pid() -> int | None:
    """Process id of the app in front, fresh even without a run loop."""
    if pid := _front_direct():
        return pid
    ok, asn = _cmd(["lsappinfo", "front"], 0.5)
    if ok and asn:
        ok, out = _cmd(["lsappinfo", "info", "-only", "pid", asn], 0.5)
        if m := re.search(r'"?pid"?\s*=\s*(\d+)', out):
            return int(m[1])
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []:
        if w.get("kCGWindowLayer") == 0:
            return int(w["kCGWindowOwnerPID"])
    return None


def _name(pid: int | None) -> str:
    """The app's file name ("Google Chrome"), the same in every system language."""
    a = _app(pid) if pid else None
    if a is None:
        return ""
    url = a.bundleURL()
    return Path(str(url.path())).stem if url is not None else str(a.localizedName() or "")


def _bring(pid: int, seconds: float = 0.7) -> bool:
    """Put this app in front, and check that it really is."""
    if front_pid() == pid:
        return True
    a, t0 = _app(pid), time.monotonic()
    if a is None:
        return False
    if a.isHidden():
        a.unhide()
    _set(_ax(pid), "AXFrontmost", True)
    a.activateWithOptions_(2)  # 2 = also when another app is active
    there = bool(_wait(lambda: front_pid() == pid, seconds, 0.04))
    _mine.focus = getattr(_mine, "focus", 0.0) + time.monotonic() - t0
    return there


# ---- keys and menu shortcuts --------------------------------------------------------------------------
KEYCODES = {"return": 36, "tab": 48, "space": 49, "delete": 51, "escape": 53, "left": 123, "right": 124,
            "down": 125, "up": 126, "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
            "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101,
            "f10": 109, "f11": 103, "f12": 111}
KEYCODES |= {c: i for i, c in enumerate("asdfhgzxcv\0bqweryt123465=97-80]ou[ip") if c != "\0"}
KEYCODES |= {"l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50, "plus": 24}
MODS = {"cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift,
        "alt": Quartz.kCGEventFlagMaskAlternate, "ctrl": Quartz.kCGEventFlagMaskControl}
_MENU_BITS = {"shift": 1, "alt": 2, "ctrl": 4}  # Accessibility's own numbering; Cmd is implied, 8 = no Cmd
_MENU_ATTRS = ["AXMenuItemCmdChar", "AXMenuItemCmdModifiers", "AXEnabled", "AXChildren"]


def _post_key(chord: str) -> bool:
    """One real key press to whatever is in front; callers make sure what that is."""
    *mods, key = chord.split("+")
    code = KEYCODES.get(key)
    if code is None or any(m not in MODS for m in mods):
        return False
    try:
        own = keyboards.place({"plus": "+"}.get(key, key), "cmd" in mods)
    except keyboards.Unknown:
        return False
    if own:
        code, mods = own[0], [*mods, "shift"] if own[1] else mods
    flags = 0
    for m in mods:
        flags |= MODS[m]
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(ev, flags)
        _post(ev)
        time.sleep(0.008)
    return True


def _menu_item(pid: int, chord: str, budget: float = 0.35):
    """The menu item with this shortcut, whatever language the app is in: (item, enabled) or None."""
    *mods, key = chord.split("+")
    if "cmd" not in mods:
        return None
    want = sum(_MENU_BITS[m] for m in mods if m != "cmd")
    key = {"plus": "+"}.get(key, key)
    bar = _attr(_ax(pid), "AXMenuBar")
    # Never in the Apple menu, the first one: no editing or tab shortcut lives there.
    queue = list(_attr(bar, "AXChildren") or [])[1:] if bar is not None else []
    end = time.monotonic() + budget
    while queue and time.monotonic() < end:
        el = queue.pop(0)
        err, vals = AX.AXUIElementCopyMultipleAttributeValues(el, _MENU_ATTRS, 0, None)
        if err or not vals:
            continue
        char, bits, enabled, kids = vals
        if isinstance(char, str) and char.lower() == key and bits == want:
            return el, enabled is not False and enabled != 0
        if isinstance(kids, (list, tuple)) or hasattr(kids, "count"):
            queue.extend(k for k in kids or [])
    return None


def shortcut(pid: int, *chords: str) -> str:
    """Do what a menu shortcut does in this app: press its menu item, or the keys if there is none.
    Returns how it was done, "" when it was not. An item can look disabled until its menu is opened; then the
    keys go out and the app decides."""
    how = "keys"
    for chord in reversed(chords):  # the last one is how menus spell it, the first how keys do
        item = _menu_item(pid, chord)
        if item and item[1] and _press(item[0]):
            return "menu"
        if item and not item[1]:
            how = "keys, the menu item looked disabled"
    return how if _bring(pid) and _post_key(chords[0]) else ""


# ---- displays -------------------------------------------------------------------------------------------
_HER_SCREEN = (0x3A1B, 0x5A4D)  # virtual_display.py's private display: the user's windows never go there


def displays() -> list[tuple[float, float, float, float]]:
    """The usable area (without menu bar and Dock) of each of the user's displays, left to right."""
    from AppKit import NSScreen
    insets = {}
    for s in NSScreen.screens() or []:
        f, v = s.frame(), s.visibleFrame()
        insets[int(s.deviceDescription()["NSScreenNumber"])] = (
            v.origin.x - f.origin.x, f.origin.y + f.size.height - v.origin.y - v.size.height,
            f.size.width - v.size.width, f.size.height - v.size.height)
    out = []
    err, ids, n = Quartz.CGGetActiveDisplayList(16, None, None)
    for d in list(ids or [])[:n] if not err else []:
        if (Quartz.CGDisplayVendorNumber(d), Quartz.CGDisplayModelNumber(d)) == _HER_SCREEN:
            continue
        b = Quartz.CGDisplayBounds(d)
        left, top, dw, dh = insets.get(int(d), (0, 33, 0, 33))
        out.append((b.origin.x + left, b.origin.y + top, b.size.width - dw, b.size.height - dh))
    return sorted(out)


def _display_of(fr: tuple[float, float, float, float], screens: list) -> int:
    """Which display holds most of this frame."""
    def shared(s):
        return (max(0, min(fr[0] + fr[2], s[0] + s[2]) - max(fr[0], s[0]))
                * max(0, min(fr[1] + fr[3], s[1] + s[3]) - max(fr[1], s[1])))
    return max(range(len(screens)), key=lambda i: shared(screens[i]))


def layout(op: str, area: tuple, fr: tuple, kw: dict | None = None) -> tuple[float, float, float, float] | None:
    """Where a window goes inside a display's usable area (x, y, w, h), top-left origin."""
    x, y, w, h = area
    if op == "center":
        ww, hh = min(fr[2], w), min(fr[3], h)
        return x + (w - ww) / 2, y + (h - hh) / 2, ww, hh
    if op.startswith("nudge_"):                               # a step that way, never off the screen
        by, way = float((kw or {}).get("by") or 0.15), op[6:]
        nx = fr[0] + w * by * {"left": -1, "right": 1}.get(way, 0)
        ny = fr[1] + h * by * {"up": -1, "down": 1}.get(way, 0)
        return min(max(nx, min(x, fr[0])), max(x + w - fr[2], fr[0])), min(max(ny, min(y, fr[1])), max(y + h - fr[3], fr[1])), fr[2], fr[3]
    if op in ("grow", "shrink"):                              # around its middle
        k = 1 + float((kw or {}).get("by") or 0.2)
        k = k if op == "grow" else 1 / k
        ww, hh = max(min(fr[2] * k, w), min(480, fr[2])), max(min(fr[3] * k, h), min(320, fr[3]))
        return (min(max(fr[0] + (fr[2] - ww) / 2, x), max(x, x + w - ww)), min(max(fr[1] + (fr[3] - hh) / 2, y), max(y, y + h - hh)), ww, hh)
    if op in ("shake", "wiggle", "bounce", "circle"):         # it ends where it began
        return fr
    if op == "move":
        kw = kw or {}
        return tuple(float(v if v is not None else d) for v, d in zip((kw.get(k) for k in "xywh"), fr))
    if op in ("top_left", "top_right", "bottom_left", "bottom_right"):      # keeps its size
        ww, hh = min(fr[2], w), min(fr[3], h)
        return x + (w - ww if op.endswith("right") else 0), y + (h - hh if op.startswith("bottom") else 0), ww, hh
    if op == "two_thirds":                                    # on the side where it mostly stands
        return x + (w / 3 if fr[0] + fr[2] / 2 > x + w / 2 else 0), y, w * 2 / 3, h
    return {"maximize": (x, y, w, h), "left": (x, y, w / 2, h), "right": (x + w / 2, y, w / 2, h),
            "top": (x, y, w, h / 2), "bottom": (x, y + h / 2, w, h / 2)}.get(op)


# ---- windows ---------------------------------------------------------------------------------------------
_hi = None


def _window_id(win) -> int:
    """The window server's number for an Accessibility window, so both lists talk about the same one."""
    global _hi
    try:
        import objc
        if _hi is None:
            _hi = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/Frameworks/"
                              "HIServices.framework/HIServices")
        n = ctypes.c_uint32()
        return n.value if _hi._AXUIElementGetWindow(ctypes.c_void_p(objc.pyobjc_id(win)), ctypes.byref(n)) == 0 else 0
    except (OSError, AttributeError):
        return 0


def _app_windows(pid: int) -> list:
    """This app's real windows, front one first (no panels, popovers or desktop)."""
    return [w for w in _attr(_ax(pid), "AXWindows") or []
            if _attr(w, "AXSubrole") in ("AXStandardWindow", "AXDialog", "AXFullScreenWindow", None)]


def _describe(win, pid: int, app: str, front: bool) -> dict:
    x, y, w, h = _frame(win) or (0, 0, 0, 0)
    return {"id": _window_id(win), "app": app, "pid": pid, "title": str(_attr(win, "AXTitle") or ""),
            "x": round(x), "y": round(y), "w": round(w), "h": round(h), "front": front,
            "minimized": bool(_attr(win, "AXMinimized")), "fullscreen": bool(_attr(win, "AXFullScreen"))}


def windows() -> list[dict]:
    """Every window of every normal app, the front app's first. Windows on another Space that Accessibility
    does not list come from the window server, if they have a title."""
    listed = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionAll | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
    listed = [w for w in listed if w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0]
    front, out, seen = front_pid(), [], set()
    pids = dict.fromkeys([front] if front else [])
    pids |= dict.fromkeys(int(w["kCGWindowOwnerPID"]) for w in listed)
    regular = {p for p in pids if (a := _app(p)) is not None and a.activationPolicy() == 0}
    for pid in (p for p in pids if p in regular):
        focused = _attr(_ax(pid), "AXFocusedWindow") if pid == front else None
        for win in _app_windows(pid):
            row = _describe(win, pid, _name(pid), focused is not None and win == focused)
            seen.add(row["id"])
            out.append(row)
    for w in listed:
        b, pid = w["kCGWindowBounds"], int(w["kCGWindowOwnerPID"])
        # Apps keep invisible helper windows; only named, window-sized ones are real.
        if (pid in regular and w["kCGWindowNumber"] not in seen and w.get("kCGWindowName")
                and b["Width"] >= 200 and b["Height"] >= 150 and not w.get("kCGWindowIsOnscreen")):
            full = any(abs(b["Width"] - d[2]) < 2 and b["Height"] >= d[3] for d in displays())
            out.append({"id": int(w["kCGWindowNumber"]), "app": _name(pid), "pid": pid, "title": str(w["kCGWindowName"]),
                        "x": round(b["X"]), "y": round(b["Y"]), "w": round(b["Width"]), "h": round(b["Height"]),
                        "front": False, "minimized": False, "fullscreen": full})
    return out


NO_WINDOW = ("There's no window to do that to.", "ما فيه نافذة أسوي لها كذا.")


def _find_window(app: str, title: str, wait: float, minimized: bool = False):
    """(window, pid, app name) of the app named, else of the one in front."""
    target = resolve(app, ("app",)) if app else None
    end = time.monotonic() + wait

    def look():
        pid = (_pid_of(target) if target else None) if app else front_pid()
        if app and pid is None and (row := next((w for w in windows() if _squash(w["app"]) == _squash(app)), None)):
            pid = row["pid"]
        if pid is None:
            return None
        wins = _app_windows(pid)
        focused = _attr(_ax(pid), "AXFocusedWindow")
        if focused is not None and focused in wins:
            wins = [focused] + [w for w in wins if w != focused]
        if title:
            wins = [w for w in wins if norm(title) in norm(str(_attr(w, "AXTitle") or ""))]
        # Minimized ones only count when nothing else is there, or when one is wanted back.
        wins.sort(key=lambda w: bool(_attr(w, "AXMinimized")) != minimized)
        return (wins[0], pid, _name(pid)) if wins else None

    # An app that is still starting on a slow Mac shows its window later: wait for it up to SLOW_STEP more.
    while not (got := look()) and (time.monotonic() < end or wait and target and open_app_wait.going(target.name) and time.monotonic() < end + SLOW_STEP and not open_app_wait.off()):
        time.sleep(0.08)
    return got


RAISE = 0.15             # seconds a window may take to answer. The order has arrived all the same, and only the look afterwards counts


def _raise(win, pid: int) -> bool | None:
    """Bring this window of this app to the front. True: the app itself says so. False: the app isn't in front. None: it is, with another window."""
    def told(how: Callable[[], Any]) -> None:
        AX.AXUIElementSetMessagingTimeout(win, RAISE)       # some apps answer only after the second that macOS waits for them
        how()
        AX.AXUIElementSetMessagingTimeout(win, 0)
    told(lambda: AX.AXUIElementPerformAction(win, "AXRaise"))
    if not _bring(pid):
        return False
    mine = lambda: any(_attr(_ax(pid), x) == win for x in ("AXFocusedWindow", "AXMainWindow"))     # noqa: E731
    if _wait(mine, 0.3):
        return True
    told(lambda: _set(win, "AXMain", True))
    return True if _wait(mine, 0.4) else None


def _full(win, on: bool) -> bool:
    """Enter or leave full screen. The animation takes about a second, the state flips early in it."""
    if bool(_attr(win, "AXFullScreen")) == on:
        return True
    _set(win, "AXFullScreen", on)
    return bool(_wait(lambda: bool(_attr(win, "AXFullScreen")) == on, 1.5))


def _put(win, pid: int, to: tuple[float, float, float, float]) -> bool:
    """Move and size a window; True when its corner landed there. The app may keep another size."""
    app = _ax(pid)
    # With this flag on (screen readers set it) browsers animate every resize and land in the wrong place.
    enhanced = _attr(app, "AXEnhancedUserInterface")
    if enhanced:
        _set(app, "AXEnhancedUserInterface", False)
    pos = AX.AXValueCreate(AX.kAXValueCGPointType, Quartz.CGPoint(to[0], to[1]))
    size = AX.AXValueCreate(AX.kAXValueCGSizeType, Quartz.CGSize(to[2], to[3]))
    # Size, place, size: macOS first trims a window to the display it is still on.
    _set(win, "AXSize", size)
    moved = _set(win, "AXPosition", pos)
    _set(win, "AXSize", size)
    if enhanced:
        _set(app, "AXEnhancedUserInterface", True)

    def there():
        f = _frame(win)
        return f is not None and abs(f[0] - to[0]) < 12 and abs(f[1] - to[1]) < 12
    return moved and bool(_wait(there, 0.4))


CARRY: Callable[[dict], None] | None = None           # shows on her face what her hands do with a window (set in app.py, mac_mcp.py, self_tools.py)


def _still() -> bool:
    """The user asked the Mac for less motion."""
    try:
        from AppKit import NSWorkspace
        return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
    except Exception:
        return False


def _carry(win, pid: int, fr: tuple, to: tuple, way: str, area: tuple) -> None:
    """Orbit's hands take the window by its upper edge and carry it. The exact end is set afterwards."""
    if CARRY is None or hurrying() or _still():
        return
    secs = window_moves.seconds(way, fr, to)
    t0 = time.time() + window_moves.GRAB
    CARRY({"at": list(fr), "to": list(to[:2]), "t0": t0, "secs": secs, "way": way, "wid": _window_id(win)})
    app = _ax(pid)
    enhanced = _attr(app, "AXEnhancedUserInterface")
    if enhanced:
        _set(app, "AXEnhancedUserInterface", False)
    time.sleep(max(0.0, t0 - time.time()))
    slow = 0
    while (p := (time.time() - t0) / secs) < 1.0:
        a = time.perf_counter()
        x, y = window_moves.spot(way, fr, to, p, area)
        if not _set(win, "AXPosition", AX.AXValueCreate(AX.kAXValueCGPointType, Quartz.CGPoint(x, y))):
            break
        took = time.perf_counter() - a
        slow += took > 0.08
        if slow > 3:                                       # an app that answers this slowly would only jerk along
            break
        time.sleep(max(0.0, 1 / 90 - took))
    if enhanced:
        _set(app, "AXEnhancedUserInterface", True)


def grip(app: str = "", title: str = "") -> Result:
    """Orbit takes hold of the real window and keeps it for up to a minute."""
    got = _find_window(app, title, 0)
    if not got:
        return _no(False, *NO_WINDOW, detail=f"no window for hold {app}".strip())
    win, pid, name = got
    fr = _frame(win)
    if fr is None or CARRY is None:
        return _no(False, *NO_WINDOW, detail="window has no frame")
    _bring(pid)
    CARRY({"at": list(fr), "wid": _window_id(win), "t0": time.time(), "secs": 0.05, "hold": 60})
    return Result(True, "", f"holding {name}")


# ---- where a window stood ("bring it back to how it was before") -----------------------------------------------------
# On disk, because Claude's tools run in a new process every few minutes.
SAME_GO, KEEP_PLACE, ROAM_MAX = 120.0, 1800.0, 60.0


def _places() -> dict:
    from options import WORKDIR
    try:
        got = json.loads((WORKDIR / "places.json").read_text())
        return {k: v for k, v in got.items() if time.time() - v["t"] < KEEP_PLACE}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _keep_place(name: str, fr) -> None:
    """Remember where a window stood before it was moved. Several moves in a row count as one: the place before the first is kept."""
    from options import WORKDIR
    all_, now = _places(), time.time()
    old = all_.get(name)
    all_[name] = {"t": now, "fr": old["fr"] if old and now - old["t"] < SAME_GO else [float(x) for x in fr]}
    try:
        tmp = WORKDIR / f"places.{os.getpid()}.{threading.get_ident()}"
        tmp.write_text(json.dumps(all_, ensure_ascii=False))
        os.replace(tmp, WORKDIR / "places.json")
    except OSError:
        pass


def was_moved(app: str = "") -> bool:
    return bool(_places().get(app)) if app else bool(_places())


def _roam(win, pid: int, fr, area, seconds: float, stop=None) -> tuple:
    """Keep it moving, turning at the edges, until "stop", a touch of the mouse, or `seconds` are over. Returns where it is then."""
    from options import halted
    from takeover import mouse_idle
    begun, t0 = time.time(), time.monotonic()
    x, y, w, h = fr
    room = [max(0.0, area[2] - w), max(0.0, area[3] - h)]
    if room[0] < 60 and room[1] < 60:                      # it fills the screen: no movement would show
        w, h = area[2] * 0.6, area[3] * 0.6
        _put(win, pid, (area[0] + area[2] * 0.2, area[1] + area[3] * 0.2, w, h))
        x, y, room = area[0] + area[2] * 0.2, area[1] + area[3] * 0.2, [area[2] - w, area[3] - h]
    vx, vy, last = 260.0 if room[0] > 4 else 0.0, 150.0 if room[1] > 4 else 0.0, t0
    while (now := time.monotonic()) - t0 < seconds:
        if halted(begun) or stop is not None and stop() or now - t0 > 0.6 and mouse_idle() < 0.3:
            break
        dt, last = min(0.1, now - last), now
        x, y = x + vx * dt, y + vy * dt
        if not area[0] <= x <= area[0] + room[0]:
            x, vx = min(max(x, area[0]), area[0] + room[0]), -vx
        if not area[1] <= y <= area[1] + room[1]:
            y, vy = min(max(y, area[1]), area[1] + room[1]), -vy
        if not _set(win, "AXPosition", AX.AXValueCreate(AX.kAXValueCGPointType, Quartz.CGPoint(x, y))):
            break
        time.sleep(1 / 40)
    return _frame(win) or (x, y, w, h)


def window(op: str, app: str = "", title: str = "", **kw) -> Result:
    """One window action. `wait` (seconds) gives an app that was just opened time to show its window."""
    ar, wait = kw.get("lang") == "ar", float(kw.get("wait") or 0)
    if app and op != "restore" and (t := resolve(app, ("app",))) and _pid_of(t) is None and not (wait and since_last() is not None and since_last() < 3):
        if op in ("close", "minimize", "focus") or op.startswith("nudge"):
            return _no(ar, f"{t.name} isn't open.", f"{t.name} مو مفتوح.")
        got = _open({"name": t.name}, ar)                # "put Notes on the left" also means a Notes that is closed
        if not got.ok:
            return got
        wait = max(wait, 4.0)
    got = _find_window(app, title, wait, minimized=op == "restore")
    if not got:
        if open_app_wait.off():
            return Result(False, "", "cancelled")
        return _no(ar, *NO_WINDOW, detail=f"no window for {op} {app} {title}".strip())
    win, pid, name = got
    where = f"{op}: {name}"
    if op == "focus":
        if _attr(win, "AXMinimized"):
            _set(win, "AXMinimized", False)
        up = _raise(win, pid)
        return Result(True, "", where, sure=up is True) if up is not False else _no(ar, f"{name} wouldn't come to the front.", f"{name} ما طلع قدام.")
    if op == "close":
        button = _attr(win, "AXCloseButton")
        if button is None or not _press(button):
            return _no(ar, "That window can't be closed.", "هالنافذة ما تتسكر.")
        gone = _wait(lambda: _attr(win, "AXRole") is None or win not in _app_windows(pid), 0.7)
        return Result(True, "", where) if gone else _no(ar, "It's asking you something before it closes.", "تسألك شي قبل ما تتسكر.")
    if op in ("minimize", "restore"):
        want = op == "minimize"
        if want and _attr(win, "AXFullScreen"):
            _full(win, False)
            time.sleep(0.5)  # macOS ignores minimize while the full screen animation runs
        if not want and not _attr(win, "AXMinimized"):
            return Result(True, "", where + " (already up)") if _bring(pid) else _no(ar, *NO_WINDOW)
        _set(win, "AXMinimized", want)
        done = lambda: bool(_attr(win, "AXMinimized")) == want                                     # noqa: E731
        if want and not _wait(done, 0.35):              # some video windows refuse the attribute: press the yellow button
            button = _attr(win, "AXMinimizeButton")
            button is not None and _press(button)
        if not _wait(done, 0.6):
            if want and _hide({"app": name}, ar).ok:                     # can't be minimized: hiding the app also gets it out of sight
                return Result(True, "", f"hidden instead: {name}")
            return _no(ar, "That window wouldn't budge.", "النافذة ما رضت.")
        if not want:
            _bring(pid)
        return Result(True, "", where)
    if op in ("fullscreen", "exit_fullscreen"):
        on = op == "fullscreen"
        _bring(pid)
        if _full(win, on):
            return Result(True, "", where)
        if not on:
            return _no(ar, "It's still full screen.", "للحين ملء الشاشة.")
        op, where = "maximize", where + " (no full screen, filled the display instead)"
    screens = displays()
    fr = _frame(win)
    if op == "back" and fr is not None:
        old = _places().get(name)
        if not old:
            return _no(ar, "I haven't moved that window lately.", "ما حركت هالنافذة قريب.", detail=f"no earlier place kept for {name}")
        if _attr(win, "AXFullScreen"):
            _full(win, False)
            time.sleep(0.6)
        _bring(pid)
        done = _put(win, pid, tuple(old["fr"]))
        done and _can_undo(lambda: _put(win, pid, fr))
        return Result(True, "", f"{name} is back where it stood before") if done else _no(ar, "I couldn't put it back.", "ما قدرت أرجعها.")
    if not screens or fr is None:
        return _no(ar, *NO_WINDOW, detail="window has no frame")
    here = _display_of(fr, screens)
    if op == "roam":
        if _attr(win, "AXFullScreen"):
            _full(win, False)
            time.sleep(0.6)
            fr = _frame(win) or fr
        _bring(pid)
        _keep_place(name, fr)
        _roam(win, pid, fr, screens[here], min(float(kw.get("seconds") or ROAM_MAX), ROAM_MAX), kw.get("stop"))
        _can_undo(lambda: (_bring(pid), _put(win, pid, fr))[1])
        return Result(True, "", f"{name} moved around until it was stopped. Where it stood before is kept: op back")
    if op == "next_display":
        if len(screens) < 2:
            return _no(ar, "There's only one screen here.", "ما فيه إلا شاشة وحدة.")
        a, b = screens[here], screens[(here + 1) % len(screens)]
        w, h = min(fr[2], b[2]), min(fr[3], b[3])
        spot = [b[i] + (fr[i] - a[i]) / max(1, a[i + 2]) * b[i + 2] for i in (0, 1)]
        to = (min(max(spot[0], b[0]), b[0] + b[2] - w), min(max(spot[1], b[1]), b[1] + b[3] - h), w, h)
    else:
        to = layout(op, screens[here], fr, kw)
    if to is None:
        return _no(ar, "I don't know that window move.", "ما أعرف هالحركة.", detail=f"unknown window op {op}")
    if _attr(win, "AXFullScreen"):
        _full(win, False)
        time.sleep(0.6)  # a window still flying out of full screen snaps back to its old frame
    if _attr(win, "AXMinimized"):
        _set(win, "AXMinimized", False)
    _bring(pid)
    if op in window_moves.WAYS or abs(to[2] - fr[2]) < 3 and abs(to[3] - fr[3]) < 3 and math.hypot(to[0] - fr[0], to[1] - fr[1]) > 24:
        _carry(win, pid, fr, to, op if op in window_moves.WAYS else "go", screens[here])
    if _put(win, pid, to):
        if op not in window_moves.WAYS:
            _keep_place(name, fr)
        _can_undo(lambda: (_bring(pid), _put(win, pid, fr))[1])
        return Result(True, "", where)
    return _no(ar, "That window wouldn't move.", "النافذة ما تحركت.")


# ---- opening, hiding, quitting ----------------------------------------------------------------------------
Handler = Callable[[dict[str, Any], bool], Result]  # (args, speak Arabic?) -> Result


NOT_HERE = "not possible now: "          # the same words as can_do.BLOCKED: nobody looks for another way, the user hears the reason


def finds_in(name: str) -> str:
    """The app of this name, when it can be searched by its own link, else ""."""
    import search_in_app
    t = resolve(name, ("app",))
    return t.name if t and search_in_app.by_link(t.where) else ""


FIND_HOLD = 20.0         # seconds a search may hold up the next order. Over about 30 s the user would be told that nothing came of it (orbit.py, _check_owed)


def _find_in(a: dict, ar: bool) -> Result:
    """"Search for a good movie in Stremio": the app's own link, then a look until the words and their results are there.
    What can't be seen goes to Claude."""
    import ax_tree
    import search_in_app
    from options import halted
    t, since = resolve(str(a["name"]), ("app",)), time.time()
    if t is None:
        return _no(ar, f"I can't find {a['name']}.", f"ما لقيت {a['name']}.")

    class Stop:
        is_set = staticmethod(lambda: halted(since))

        @staticmethod
        def wait(s: float) -> bool:
            time.sleep(s)
            return halted(since)

    class Eyes:                                          # what search_in_app.py needs of the tools when nothing is typed
        _app_path, _desk, _pid = staticmethod(lambda n: t.where), staticmethod(lambda: ""), staticmethod(lambda: None)

        @staticmethod
        def _do_open(link: str, stop) -> tuple[bool, str]:
            mine = open_app_wait.claim(t.name, _pid_of(t))    # the link starts the app too, when it is closed
            ok, err = _cmd(["open", link])
            if not ok and not late(err):
                mine and open_app_wait.forget(t.name)
                return False, err
            if open_app_wait.asked(t.name):
                open_app_wait.watch(t.name, lambda: _pid_of(t), front_pid, ar, path=t.where)
            return True, ""
    Eyes.ax_tree, Eyes._key = ax_tree, staticmethod(lambda key, times, stop: _post_key(key.lower()))
    f = search_in_app.search(Eyes, str(a["find"]), t.name, Stop, link_only=True, hold=FIND_HOLD)
    if halted(since):
        return Result(False, "", "cancelled")
    if f.stage == "starting":                            # the app has the search and shows it once it is there: a slow start is no failure
        return Result(True, f"{t.name} لسه يفتح." if ar else f"{t.name} is still starting.", f.said, sure=False)
    if f.stage == "gone":                                # open_app_wait.py tells the user and offers another try, so Claude must not open it too
        return Result(True, "", f.said, sure=False)
    if f.ok:
        return Result(True, f"هذا اللي طلع في {t.name}." if ar else f"Here's what {t.name} has.", f.said)
    if f.stage == "results":                             # the words are in the field, but no result was seen: she says exactly that
        return Result(True, f"بحثت في {t.name}، بس ما أشوف نتايج للحين." if ar else f"I searched {t.name}, but I don't see any results yet.", f.said, sure=False)
    return Result(False, "", f.said)


def _open(a: dict, ar: bool) -> Result:
    if a.get("find"):
        return _find_in(a, ar)
    if url := a.get("url"):
        if not re.match(r"https?://", url):
            return _no(ar, "That's not a web address.", "هذا مو رابط.", detail=url[:80])
        t = Target("site", a.get("name") or urllib.parse.urlsplit(url).netloc.removeprefix("www."), url)
    else:
        t = resolve(str(a.get("name", "")))
        if t is None and (t := elsewhere(str(a.get("name", "")))) is None and a.get("known"):
            web = WEB.get(a["name"], "")
            return _no(ar, f"{a['name']} isn't on this Mac." + (" Want its website instead?" if web else ""), f"{a['name']} مو موجود على هذا الماك." + (" تبي أفتح موقعه؟" if web else ""),
                       detail=f"{NOT_HERE}{a['name']} isn't on this Mac" + (f"; you offered its website, {web}" if web else ""))
    if t is None:
        return _no(ar, f"I can't find {a.get('name')}.", f"ما لقيت {a.get('name')}.")
    where = os.path.expanduser(t.where)
    if t.kind == "folder" and not os.path.isdir(where):
        return _no(ar, f"There's no {t.name} folder.", f"ما فيه مجلد {t.name}.")
    running = _pid_of(t) if t.kind == "app" else None
    app = t if t.kind == "app" else Target("app", "Finder", FINDER)
    follow = lambda **more: open_app_wait.watch(t.name, lambda: _pid_of(app), front_pid, ar, path=where if t.kind == "app" else "", **more)
    if t.kind == "app" and not open_app_wait.claim(t.name, running):       # asked twice while it is still coming up: once is enough
        follow()                         # whoever asked first, the user wants to know if it doesn't come
        return Result(True, f"{t.name} لسه يفتح." if ar else f"{t.name} is still starting.", f"{t.name} was asked to start a moment ago", sure=False)
    t0, at = time.monotonic(), {}        # for the trace: when macOS took the order, when the process was there
    ok, err = _cmd(["open", where])  # for a running app this also brings back a window if it has none
    at["took"] = round(time.monotonic() - t0, 2)
    if not ok and not late(err):
        t.kind == "app" and open_app_wait.forget(t.name)
        return _no(ar, f"{t.name} wouldn't open.", f"{t.name} ما فتح.", detail=err[:200])
    if t.kind == "site":
        return Result(True, _line("open", ar, t.name), f"sent {t.where} to the browser", sure=False)

    def up():
        pid = _pid_of(app)
        if pid is not None:
            at.setdefault("there", round(time.monotonic() - t0, 2))
        return pid is not None and front_pid() == pid
    if _wait(up, 0.6 if running or t.kind == "folder" else 2.0, 0.05) or ((pid := _pid_of(app)) and _bring(pid)):
        if t.kind == "app" and not running and (is_ := open_app_wait.look(_pid_of(app))) is not None and not is_[1]:
            follow(at={**at, "t0": t0})      # in front, and its first window is still to come: the user hears "open" now, the next step waits for the window (_ready)
            return Result(True, _line("open", ar, t.name), f"opened {t.name}, its first window is still to come")
        open_app_wait.done(t.name, "ready")
        if FACTS and t.kind == "app" and not running:
            FACTS.note("started", how="ready", s=round(time.monotonic() - t0, 2), **at)
        return Result(True, _line("open", ar, t.name), f"opened {t.name}")
    # macOS took the order, so this is no failure, however long this Mac needs: Claude would only do it a second time.
    # open_app_wait.py watches whether it comes, without holding up the next order.
    follow(old=t.kind != "app" or not open_app_wait.asked(t.name), at={**at, "t0": t0, **({"id": wish} if (wish := getattr(FACTS, "wish", str)()) else {})})
    return Result(True, f"{t.name} لسه يفتح." if ar else f"{t.name} is still starting.",
                  f"{t.name} launched, not in front yet" if _pid_of(app) else f"{t.name} was asked to start, not seen yet", sure=False)


NOT_OPEN = "isn't open."


def _running(a: dict, ar: bool) -> tuple[int, str] | Result:
    """The app a step names, or the one in front."""
    if name := a.get("app"):
        t = resolve(name, ("app",))
        pid = _pid_of(t) if t else None
        if pid is None:
            shown = t.name if t else name
            return _no(ar, f"{shown} {NOT_OPEN}", f"{shown} مو مفتوح.")
        return pid, t.name
    pid = front_pid()
    return (pid, _name(pid)) if pid else _no(ar, "Nothing is in front.", "ما فيه شي قدامك.")


def _hide(a: dict, ar: bool) -> Result:
    got = _running(a, ar)
    if isinstance(got, Result):
        return got
    pid, name = got
    el, app = _ax(pid), _app(pid)
    if app is not None:
        app.hide()
    if not _wait(lambda: _attr(el, "AXHidden"), 0.3):
        _set(el, "AXHidden", True)
    if _wait(lambda: _attr(el, "AXHidden"), 0.4):
        _can_undo(lambda: bool(_bring(pid)))
        return Result(True, _line("hide", ar, name), f"hid {name}")
    return _no(ar, f"{name} wouldn't hide.", f"{name} ما اختفى.")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _quit(a: dict, ar: bool) -> Result:
    if (t := resolve(str(a.get("app") or ""), ("app",))) and open_app_wait.going(t.name) and _pid_of(t) is None:      # "close it" before the app was even there
        _wait(lambda: open_app_wait.off() or _pid_of(t) is not None, 15.0, 0.15)
    got = _running(a, ar)
    if isinstance(got, Result):
        return got
    pid, name = got
    app = _app(pid)
    if name == "Finder" or pid in (os.getpid(), os.getppid()) or app is None:
        return _no(ar, f"{name or 'That'} has to stay open.", "هذا لازم يبقى مفتوح.")
    open_app_wait.forget(name)
    there = lambda: all(open_app_wait.look(pid) or (False,))     # launched and showing a window: only then does it hear a quit, and one is enough
    heard = there()
    app.terminate()  # a polite quit: the app still asks about unsaved work, never forced
    if _wait(lambda: open_app_wait.off() or not _alive(pid), 1.5, 0.05) and not _alive(pid):
        return Result(True, _line("quit", ar, name), f"quit {name}")
    born = getattr(app, "launchDate", lambda: None)()
    if born is not None and -born.timeIntervalSinceNow() < 40:       # still starting up: it hears a quit only when it is there
        for _ in range(8):
            if open_app_wait.off():                          # "stop" ends the asking
                break
            if not heard:                               # a second quit would disturb the question about unsaved work
                heard = there()
                app.terminate()
            if _wait(lambda: open_app_wait.off() or not _alive(pid), 1.0, 0.05) and not _alive(pid):
                return Result(True, _line("quit", ar, name), f"quit {name}")
    if open_app_wait.off():
        return Result(False, "", "cancelled")
    return _no(ar, f"{name} is still open. It may be asking you something.", f"{name} للحين مفتوح، يمكن يسألك شي.")


def newest(within: float) -> str:
    """The app started last, no longer ago than this many seconds; "" when none was."""
    from AppKit import NSWorkspace
    best = ("", within)
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.activationPolicy() == 0 and app.processIdentifier() != os.getpid() and app.launchDate() is not None:
            age = -app.launchDate().timeIntervalSinceNow()
            if age < best[1] and (app.localizedName() or "") not in ("", "Orbit"):
                best = (str(app.localizedName()), age)
    return best[0].strip("\u200e\u200f")


def _reopen(a: dict, ar: bool) -> Result:
    """Closed and opened again. When it does not close (unsaved work), it stays as it is."""
    got = _running(a, ar)
    if isinstance(got, Result):
        return _open({"name": a.get("app", "")}, ar)    # it was not open: opening it is what is wanted
    r = _quit(a, ar)
    if not r.ok:
        if open_app_wait.off() or not _alive(got[0]) or not _wait(lambda: open_app_wait.off() or not _alive(got[0]), 4.0, 0.05) or open_app_wait.off():
            return r
    return _open({"name": got[1]}, ar)


def _desktop(a: dict, ar: bool) -> Result:
    """Everything out of the way; "undo that" brings the same apps back, the front one last."""
    from AppKit import NSWorkspace
    mine, front = (os.getpid(), os.getppid()), front_pid()
    was = [x for x in NSWorkspace.sharedWorkspace().runningApplications()
           if x.activationPolicy() == 0 and not x.isHidden() and x.processIdentifier() not in mine and x.bundleIdentifier() not in ("com.apple.finder", "local.orbit")]
    for x in was:
        x.hide()

    def back() -> bool:
        for x in was:
            x.unhide()
        return bool(_bring(front)) if front else True
    _can_undo(back)
    return Result(True, "", f"hid {len(was)} apps", sure=bool(_wait(lambda: all(x.isHidden() for x in was), 0.5)))


def _in_sight() -> list[tuple[int, int, tuple]]:
    """(pid, window number, frame) of the windows on the screen, front first. With more than two, those wholly behind another don't count."""
    every, seen = [], []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []:
        b, pid = w["kCGWindowBounds"], int(w["kCGWindowOwnerPID"])
        x, y, ww, hh = b["X"], b["Y"], b["Width"], b["Height"]
        if w.get("kCGWindowLayer") or w.get("kCGWindowAlpha", 1) <= 0 or ww < 200 or hh < 150 or (a := _app(pid)) is None or a.activationPolicy() != 0:
            continue
        if not any(f[0] <= x + 2 and f[1] <= y + 2 and f[0] + f[2] >= x + ww - 2 and f[1] + f[3] >= y + hh - 2 for _, _, f in every):
            seen.append((pid, int(w["kCGWindowNumber"]), (x, y, ww, hh)))
        every.append((pid, int(w["kCGWindowNumber"]), (x, y, ww, hh)))
    return every if len(every) == 2 else seen


def _two_windows(op: str, ar: bool) -> Result:
    """Next to each other, or each in the other's place. Only when exactly two are in sight: else nobody knows which two are meant."""
    rows = _in_sight()
    wins = [next((w for w in _app_windows(pid) if _window_id(w) == n), None) for pid, n, _ in rows] if len(rows) == 2 else []
    if len(wins) != 2 or any(w is None or _attr(w, "AXFullScreen") for w in wins):
        return Result(False, "", f"{len(rows)} windows are in sight, and it takes two that can be moved")
    was = [fr for _, _, fr in rows]
    if op == "swap":
        to = was[::-1]
    else:
        screens = displays()
        area = screens[_display_of(was[0], screens)]
        to = [layout(side, area, was[0]) for side in (("left", "right") if was[0][0] + was[0][2] / 2 <= was[1][0] + was[1][2] / 2 else ("right", "left"))]
    put = lambda frames: all([_put(w, pid, fr) for w, (pid, _, _), fr in zip(wins, rows, frames)])          # noqa: E731 - both, also when the first one won't
    if not put(to):
        put(was)
        return _no(ar, "Those windows wouldn't move.", "النوافذ ما تحركت.")
    _can_undo(lambda: put(was))
    return Result(True, "", f"{op}: {' and '.join(_name(pid) for pid, _, _ in rows)}")


def _close_all(app: str, ar: bool) -> Result:
    """Every window of one app by its own close button. Stops at the first that asks something; of a browser nothing is closed, because each window may hold many tabs."""
    t = resolve(app, ("app",))
    if t is None or (pid := _pid_of(t)) is None:
        return _no(ar, f"{app} isn't open.", f"{app} مو مفتوح.")
    wins = _app_windows(pid)
    if not wins:
        return _no(ar, *NO_WINDOW, detail=f"{t.name} shows no window")
    if t.name in BROWSERS and len(wins) > 1:
        return _no(ar, f"{t.name} has {len(wins)} windows open. All of them?", f"{t.name} فيه {len(wins)} نوافذ. كلها؟", detail=f"{len(wins)} windows, nothing closed")
    for i, win in enumerate(wins):
        button = _attr(win, "AXCloseButton")
        if button is None or not _press(button):
            return _no(ar, "One of the windows can't be closed.", "فيه نافذة ما تتسكر.", detail=f"closed {i} of {len(wins)} windows of {t.name}")
        if not _wait(lambda w=win: _attr(w, "AXRole") is None or w not in _app_windows(pid), 1.5):          # a full Mac takes a moment
            return _no(ar, "One of them is asking you something before it closes.", "وحدة منها تسألك شي قبل ما تتسكر.", detail=f"closed {i} of {len(wins)} windows of {t.name}")
    return Result(True, "", f"closed {len(wins)} windows of {t.name}; windows on another desktop are not seen")


def _window_step(a: dict, ar: bool) -> Result:
    if a["op"] in ("pair", "swap"):
        return _two_windows(a["op"], ar)
    if a["op"] == "close_all":
        return _close_all(a["app"], ar)
    kw = {k: v for k, v in a.items() if k not in ("op", "app", "title", "lang")}
    return window(a["op"], a.get("app", ""), a.get("title", ""), lang="ar" if ar else "en", **kw)


# ---- browser tabs and pages ----------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def browser_name() -> str:
    """The default browser's name, asked once: it almost never changes and matching must stay instant."""
    return default_browser().name


def default_browser() -> Target:
    from AppKit import NSURL, NSWorkspace
    url = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.URLWithString_("https://example.com"))
    path = str(url.path()) if url is not None else "/Applications/Safari.app"
    return Target("app", Path(path).stem, path)


def _tab_script(app: str, body: str) -> str:
    """AppleScript with i = current tab, n = tab count, w = front window; body may change `k`, the tab to show."""
    safari = app == "Safari"
    get = "index of current tab of w" if safari else "active tab index of w"
    put = "set current tab of w to tab k of w" if safari else "set active tab index of w to k"
    return (f'tell application "{app}"\nif (count of windows) is 0 then return "none"\nset w to front window\n'
            f'set n to count of tabs of w\nset i to {get}\nset k to i\n{body}\n'
            f'if k < 1 or k > n then return "only " & n\n{put}\nreturn "" & ({get}) & "/" & n\nend tell')


def _tab(a: dict, ar: bool) -> Result:
    act, pid = a["act"], front_pid()
    name = _name(pid)
    if act == "new" and name not in TABBED:
        b = default_browser()
        pid, name = _pid_of(b), b.name
        if pid is None:  # not running yet: starting it already gives a fresh tab
            return _open({"name": b.name}, ar)
        _bring(pid)
    if pid is None or name not in TABBED:
        return _no(ar, "There are no tabs in front.", "ما فيه تبويبات قدامك.", detail=f"front app is {name}")
    scripted = name in CHROMIUM or name == "Safari"
    if act == "others":
        return _other_tabs(name, ar) if scripted else Result(False, "", f"{name} can't be asked for its tabs")
    if act == "new":
        done = shortcut(pid, "cmd+t")
    elif act == "reopen":
        if name not in BROWSERS:
            return _no(ar, "I can only bring back a browser tab.", "أقدر أرجع تبويب المتصفح بس.")
        every = f'tell application "{name}"\nset n to 0\nrepeat with w in windows\nset n to n + (count of tabs of w)\nend repeat\nreturn n\nend tell'
        had = _osa(every) if scripted else (False, "")
        done = shortcut(pid, "cmd+shift+t")
        if done and had[0] and had[1].strip().isdigit():
            if _wait(lambda: (x := _osa(every))[0] and x[1].strip().isdigit() and int(x[1]) > int(had[1]), 1.5, 0.1):
                return Result(True, "", f"brought back a tab in {name}")
            return _no(ar, "There was no tab to bring back.", "ما فيه تبويب أرجعه.")
    elif act == "close":
        if _attr(_ax(pid), "AXFocusedWindow") is not None and scripted:       # the menu item takes milliseconds, the browser's own script up to three seconds the first time
            title = lambda: str(_attr(_attr(_ax(pid), "AXFocusedWindow"), "AXTitle") or "")          # noqa: E731
            was = title()
            if done := shortcut(pid, "cmd+w"):
                changed = _wait(lambda: title() != was, 0.5, 0.03)
                if str(_attr(_attr(_ax(pid), "AXFocusedWindow"), "AXSubrole") or "") in ("AXDialog", "AXSystemDialog"):      # "Leave this site?"
                    return _no(ar, "The tab is still there. It is asking you something.", "التبويب للحين موجود، يسألك شي.")
                return Result(True, "", f"closed a tab in {name}", sure=bool(changed))       # the next tab may have the same title, so an unchanged one is only "not sure"
        if scripted:
            what = "current tab" if name == "Safari" else "active tab"
            count = f'tell application "{name}"\nset n to 0\nrepeat with w in windows\nset n to n + (count of tabs of w)\nend repeat\nreturn n\nend tell'
            had = _osa(count)
            ok, out = _osa(f'tell application "{name}" to close {what} of front window')
            if ok and had[0] and had[1].strip().isdigit():          # a page may ask "leave this site?" and stay
                left = lambda: (x := _osa(count))[0] and x[1].strip().isdigit() and int(x[1]) < int(had[1])          # noqa: E731
                if not _wait(left, 1.0, 0.1):
                    return _no(ar, "The tab is still there. It may be asking you something.", "التبويب للحين موجود، يمكن يسألك شي.")
            return Result(True, "", f"closed a tab in {name}") if ok else _no(ar, "That tab wouldn't close.", "التبويب ما تسكر.", detail=out[:200])
        done = shortcut(pid, "cmd+w")
    elif scripted:
        body = {"next": "set k to (i mod n) + 1", "previous": "set k to i - 1\nif k < 1 then set k to n",
                "last": "set k to n"}.get(act) or f"set k to {int(a['n'])}"
        ok, out = _osa(_tab_script(name, body))
        if ok and out.startswith("only "):
            return _no(ar, f"There are only {out[5:]} tabs.", f"ما فيه إلا {out[5:]} تبويبات.")
        if ok and out != "none":
            return Result(True, "", f"{name}: tab {out}")
        return _no(ar, "I couldn't switch tabs.", "ما قدرت أبدل التبويب.", detail=out[:200])
    else:
        key = {"next": "ctrl+tab", "previous": "ctrl+shift+tab", "last": "cmd+9"}.get(act) or f"cmd+{int(a['n'])}"
        if act not in ("next", "previous", "last") and not 1 <= int(a["n"]) <= 8:
            return _no(ar, "I can't reach that tab.", "ما أوصل لهالتبويب.")
        done = "keys" if _bring(pid) and _post_key(key) else ""
    return Result(True, "", f"{act} tab in {name} ({done})", sure=False) if done else _no(ar, "That didn't go through.", "ما ضبطت.")


# ---- one site's tab, by its name ("close the Twitch", "go to the YouTube tab") ---------------------------------
_ALSO_AT = {"X": ("twitter.com",), "Amazon": ("amazon.com", *(f"amazon.{x}" for x in _AMAZONS.values())), "Google Maps": ("google.com/maps",), "Noon": ("noon.com",)}
_ONLY_AT = {"Google", "GitHub"}                 # mail.google.com is Gmail, not Google


def _at_site(url: str, name: str) -> bool:
    """Whether this page belongs to the site named. Its host and path count, never a word elsewhere in the address."""
    u = urllib.parse.urlsplit(url if "://" in url else "")
    host, path = (u.hostname or "").removeprefix("www."), u.path
    if name == "Google" and path.startswith("/maps"):
        return False
    for place in (urllib.parse.urlsplit(SITES[name][0]).hostname or "", *_ALSO_AT.get(name, ())):
        want, _, under = place.removeprefix("www.").partition("/")
        if (host == want or name not in _ONLY_AT and host.endswith("." + want)) and (not under or path.startswith("/" + under)):
            return True
    return False


def _tabs_of(app: str) -> list[tuple[str, int, bool, str]]:
    """(window id, place, is it the one showing, address) of every tab in one browser. Only the addresses are read."""
    now = "index of current tab of w" if app == "Safari" else "active tab index of w"
    ok, out = _osa(f'tell application "{app}"\nset r to ""\nrepeat with w in windows\ntry\nset i to {now}\nset u to URL of tabs of w\n'
                   f'repeat with k from 1 to count of u\nset r to r & (id of w) & " " & k & " " & (k = i) & " " & (item k of u) & linefeed\n'
                   f'end repeat\nend try\nend repeat\nreturn r\nend tell')
    rows = [line.split(" ", 3) for line in out.splitlines()] if ok else []
    return [(w, int(k), on == "true", url) for w, k, on, url in (r for r in rows if len(r) == 4) if k.isdigit() and w.isdigit()]


def _other_tabs(app: str, ar: bool) -> Result:
    """All tabs of the front window but the one showing. With several of them nothing is closed: the user says so first."""
    ok, front = _osa(f'tell application "{app}" to return id of front window')
    rows = [t for t in _tabs_of(app) if ok and t[0] == front.strip()]
    others = [t for t in rows if not t[2]]
    if len(rows) - len(others) != 1:
        return Result(False, "", f"{app} did not say which tab is showing; nothing was closed")
    if not others:
        return _no(ar, "This is the only tab.", "ما فيه إلا هالتبويب.")
    if len(others) > 1:
        return _no(ar, f"There are {len(others)} other tabs. Close all of them?", f"فيه {len(others)} تبويبات ثانية. أسكرها كلها؟", detail=f"{len(others)} other tabs, nothing closed")
    w, k, _, url = others[0]
    tab, want = f"tab {k} of window id {w}", url.replace("\\", "\\\\").replace('"', '\\"')
    ok, out = _osa(f'tell application "{app}"\nif URL of {tab} is not "{want}" then return "moved"\nclose {tab}\nend tell')
    if ok and out != "moved" and _wait(lambda: sum(t[0] == w for t in _tabs_of(app)) == len(rows) - 1, 1.0, 0.1):
        return Result(True, "", f"closed the other tab in {app}")
    return _no(ar, "The other tab is still there. It may be asking you something.", "التبويب الثاني للحين موجود، يمكن يسألك شي.", detail=out[:200])


def _site_tab(a: dict, ar: bool) -> Result:
    """Close or show the tab of one site. With several of them open nothing is closed: the user says which."""
    name, act = a["name"], a["act"]
    front = _name(front_pid())
    apps = [n for n in sorted(CHROMIUM | {"Safari"}, key=lambda n: (n != front, n))
            if (t := resolve(n, ("app",))) and t.name == n and _pid_of(t)]
    found = [(app, *t) for app in apps for t in _tabs_of(app) if _at_site(t[3], name)]
    shown = [f for f in found if f[3] and f[0] == front] or [f for f in found if f[3]]
    if not found:
        if act == "show":
            return _open({"name": name, "url": SITES[name][0]}, ar)
        return _no(ar, f"There's no {name} tab open.", f"ما فيه تبويب {name} مفتوح.")
    if act == "close" and len(found) > 1:
        return _no(ar, f"There are {len(found)} {name} tabs open. All of them?", f"فيه {len(found)} تبويبات {name}. كلها؟", detail="nothing closed")
    app, w, k, _, url = (shown or found)[0]
    tab = f"tab {k} of window id {w}"
    want = url.replace("\\", "\\\\").replace('"', '\\"')
    same = f'if URL of {tab} is not "{want}" then return "moved"\n'        # the tabs may have changed since they were read
    if act == "close":
        ok, out = _osa(f'tell application "{app}"\n{same}close {tab}\nend tell')
        if ok and out != "moved" and _wait(lambda: not any(t[3] == url for t in _tabs_of(app)), 1.0, 0.1):
            return Result(True, "", f"closed the {name} tab in {app}")
        return _no(ar, f"The {name} tab is still there.", f"تبويب {name} للحين موجود.", detail=out[:200])
    put = f"set current tab of window id {w} to {tab}" if app == "Safari" else f"set active tab index of window id {w} to {k}"
    ok, out = _osa(f'tell application "{app}"\n{same}{put}\nset index of window id {w} to 1\nend tell')
    pid = _pid_of(resolve(app, ("app",)))
    if ok and out != "moved" and pid and _bring(pid):
        return Result(True, "", f"showing the {name} tab in {app}")
    return _no(ar, "I couldn't switch tabs.", "ما قدرت أبدل التبويب.", detail=out[:200])


def _page(a: dict, ar: bool) -> Result:
    act, pid = a["act"], front_pid()
    name = _name(pid)
    if name not in BROWSERS and not (name == "Finder" and act != "reload"):
        return _no(ar, "There's no page in front.", "ما فيه صفحة قدامك.", detail=f"front app is {name}")
    for i in range(max(1, min(int(a.get("n", 1)), 5))):
        if name in CHROMIUM:
            verb = {"back": "go back", "forward": "go forward", "reload": "reload"}[act]
            where = f'tell application "{name}" to return URL of active tab of front window'
            was = _osa(where) if act != "reload" else (False, "")
            ok, out = _osa(f'tell application "{name}" to tell active tab of front window to {verb}')
            if ok and was[0] and not _wait(lambda: (x := _osa(where))[0] and x[1] != was[1], 1.2, 0.1):
                if _osa(f'tell application "{name}" to return loading of active tab of front window')[1] == "true":
                    return Result(True, "", f"{act} in {name}, still loading", sure=False)
                return _no(ar, "There's no page to go to that way." if act == "forward" else "The page didn't go back.", "الصفحة ما تحركت.", detail=f"still at the same address after {act}" + (f"; it had gone {act} {i} times before that" if i else ""))
        else:
            out = shortcut(pid, {"back": "cmd+[", "forward": "cmd+]", "reload": "cmd+r"}[act])
            ok = bool(out)
        if not ok:
            return _no(ar, "The page didn't move.", "الصفحة ما تحركت.", detail=out[:200])
    return Result(True, "", f"{act} in {name}", sure=name in CHROMIUM and act != "reload")


# ---- scrolling, zoom, keys -----------------------------------------------------------------------------------
PAGE = 0.85  # a page leaves a little of the old text on screen, so the eye keeps its place


def _wheel(pid: int, x: float, y: float, dy: int, under_pointer: bool, across: bool = False) -> None:
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, *((2, 0, dy) if across else (1, dy)))
    if under_pointer:
        _post(ev)
    else:  # the pointer is somewhere else: give the wheel to that app without moving the pointer
        Quartz.CGEventSetLocation(ev, (x, y))
        _post(ev, pid)


def _ease(roll, total: float, secs: float) -> None:
    """Roll this many pixels in this time, by the clock: a quick start and a soft landing, like a finger on the trackpad."""
    t0, sent = time.monotonic(), 0
    while sent < round(total):
        time.sleep(1 / 90)
        p = min(1.0, (time.monotonic() - t0) / secs)
        due = round(total * (1 - (1 - p) ** 3))
        if due > sent:
            roll(due - sent)
            sent = due


def _glide(roll, speed: float, most: float = 90.0) -> None:
    """Keep the page running evenly until "stop", a touch of the mouse, or `most` seconds."""
    from options import halted
    from takeover import mouse_idle
    begun, t0, sent = time.time(), time.monotonic(), 0
    while (t := time.monotonic() - t0) < most and not halted(begun) and not (t > 0.6 and mouse_idle() < 0.3):
        due = round(speed * (t - 0.25 * (1 - math.exp(-t / 0.25))))          # gathers speed without a jerk
        if due > sent:
            roll(due - sent)
            sent = due
        time.sleep(1 / 90)


BARS_S = 0.05               # seconds: looking for the scroll bars may not hold the order up longer


def _bars(pid: int, x: float, y: float, across: bool) -> tuple[list, bool]:
    """(the scroll bars that tell how far the thing at this point is scrolled, the innermost first; is it a web page?). No bars where the app has none to read."""
    end, bars, web = time.monotonic() + BARS_S, [], False
    try:
        err, el = AX.AXUIElementCopyElementAtPosition(_ax(pid), x, y, None)
        for _ in range(40):
            if err or el is None or time.monotonic() > end:
                break
            role = _attr(el, "AXRole")
            web = web or role == "AXWebArea"
            if role == "AXScrollArea":
                bar = _attr(el, "AXHorizontalScrollBar" if across else "AXVerticalScrollBar")
                if bar is not None and isinstance(_attr(bar, "AXValue"), (int, float)):
                    bars.append(bar)
            el = _attr(el, "AXParent")
    except Exception:  # noqa: BLE001 - looking is never worth a broken order
        return [], web
    return bars, web


def _scrolled(bars: list, was: list, web: bool, a: dict, name: str, ar: bool) -> Result:
    """Did a bar move? At the end nothing moves and nothing is wrong. In a web page a part of it can scroll that has no bar to read, so a still bar says nothing there."""
    where = f"scrolled {a['dir']} in {name}"
    if not bars:
        return Result(True, "", where, sure=False)      # not sure: nothing here tells whether it moved
    now = lambda: [_attr(b, "AXValue") for b in bars]          # noqa: E731
    ahead = a["dir"] in ("down", "right")
    ended = all(v >= 0.999 if ahead else v <= 0.001 for v in was)
    if _wait(lambda: now() != was, 0.1 if ended else 0.4 if web else 0.8, 0.02):
        return Result(True, "", where, sure=all(v is not None for v in now()))
    if web:
        return Result(True, "", where, sure=False)
    if not ended:
        return _no(ar, "It didn't move.", "ما تحركت.", detail=f"{where}, but its scroll bar stands where it was")
    says = {"down": ("That's already the bottom.", "هذا آخرها."), "up": ("That's already the top.", "هذا أولها.")}.get(a["dir"], ("That's as far as it goes.", "هذا آخر حد."))
    return Result(True, says[ar], f"nothing to scroll: {name} is at the end already")


def _clip(a: dict, ar: bool) -> Result | None:
    """On a page of short clips "scroll down" is the next clip, and "keep scrolling" the next one whenever one ends. None: no such page is meant."""
    import clips
    if (pid := clips.place(sure=bool(a.get("ended")))) is None:
        return _no(ar, "I don't see a clip that I could follow.", "ما أشوف مقطع أتابعه.") if a.get("ended") else None
    if not a.get("ended") and not clips.step(pid, "next" if a["dir"] == "down" else "previous"):
        return None
    if a.get("ended") or a.get("glide") and a["dir"] == "down":
        if clips.follow():
            return Result(True, "أبشر، كل ما خلص واحد أجيب اللي بعده." if ar else "Okay, the next one comes when it ends.", f"following the clips in {_name(pid)}")
        if a.get("ended"):
            return _no(ar, "I can't see when this one ends.", "ما أقدر أشوف متى يخلص.")
    return Result(True, "", f"{'next' if a['dir'] == 'down' else 'previous'} clip in {_name(pid)}")


def _scroll(a: dict, ar: bool) -> Result:
    if a.get("stop"):
        import clips
        clips.stop()
        return Result(True, "", "no more scrolling by itself")
    if a["dir"] in ("down", "up") and not a.get("to_end") and (done := _clip(a, ar)):
        return done
    pid = front_pid()
    win = _attr(_ax(pid), "AXFocusedWindow") if pid else None
    fr = _frame(win) if win is not None else None
    if fr is None:
        return _no(ar, "There's nothing to scroll.", "ما فيه شي أنزل فيه.")
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    inside = fr[0] <= p.x < fr[0] + fr[2] and fr[1] <= p.y < fr[1] + fr[3]
    sign, across = -1 if a["dir"] in ("down", "right") else 1, a["dir"] in ("left", "right")
    bars, web = ([], False) if a.get("glide") else _bars(pid, *((p.x, p.y) if inside else (fr[0] + fr[2] / 2, fr[1] + fr[3] / 2)), across)
    was = [_attr(b, "AXValue") for b in bars]
    if a.get("glide"):
        _glide(lambda dy: _wheel(pid, fr[0] + fr[2] / 2, fr[1] + fr[3] / 2, sign * dy, inside, across), {"slow": 170.0, "fast": 900.0}.get(a["glide"], 380.0))
        return Result(True, "", f"scrolled {a['dir']} in {_name(pid)} until he said stop", sure=False)
    if a.get("to_end"):
        steps, pause = [sign * 40000] * 5, 0.02
    else:
        total = max(30.0, float(a.get("pages", 0.6)) * fr[2 if across else 3] * PAGE)
        _ease(lambda dy: _wheel(pid, fr[0] + fr[2] / 2, fr[1] + fr[3] / 2, sign * dy, inside, across), total, min(0.7, 0.25 + total / 2500))
        return _scrolled(bars, was, web, a, _name(pid), ar)
    for dy in steps:
        _wheel(pid, fr[0] + fr[2] / 2, fr[1] + fr[3] / 2, dy, inside, across)
        time.sleep(pause)
    return _scrolled(bars, was, web, a, _name(pid), ar)


def _zoom(a: dict, ar: bool) -> Result:
    pid = front_pid()
    chords = {"in": ("cmd+=", "cmd+plus"), "out": ("cmd+-",), "reset": ("cmd+0",)}[a["dir"]]
    for _ in range(max(1, min(int(a.get("n", 1)), 6))):
        how = shortcut(pid, *chords) if pid else ""
        if not how:
            return _no(ar, "I couldn't zoom here.", "ما قدرت أكبر هنا.")
    return Result(True, "", f"zoom {a['dir']} in {_name(pid)} ({how})", sure=how == "menu")


EDIT = {"undo": "cmd+z", "redo": "cmd+shift+z", "copy": "cmd+c", "paste": "cmd+v", "select_all": "cmd+a",
        "save": "cmd+s", "find": "cmd+f"}


def _copied() -> int:
    from AppKit import NSPasteboard
    return NSPasteboard.generalPasteboard().changeCount()


def _edit(a: dict, ar: bool) -> Result:
    pid, what = front_pid(), a["what"]
    how, had = "", _copied() if what == "copy" else None
    for _ in range(max(1, min(int(a.get("n", 1)), 10))):
        how = shortcut(pid, EDIT[what]) if pid else ""
    if how and had is not None and not _wait(lambda: _copied() != had, 0.8, 0.03):
        return _no(ar, "Nothing was copied. Is something selected?", "ما انتسخ شي، فيه شي محدد؟", detail="the clipboard did not change")
    return Result(True, "", f"{what} in {_name(pid)} ({how})", sure=what == "copy") if how else _no(ar, "That didn't go through.", "ما ضبطت.")


def _press_keys(a: dict, ar: bool) -> Result:
    pid = _running(a, ar)
    if isinstance(pid, Result):
        return pid
    if not _bring(pid[0]):
        return _no(ar, f"{pid[1]} wouldn't come to the front.", f"{pid[1]} ما طلع قدام.")
    for _ in range(max(1, min(int(a.get("n", 1)), 20))):
        if not _post_key(a["keys"]):
            return _no(ar, "I don't know that key.", "ما أعرف هالزر.", detail=str(a["keys"]))
    return Result(True, "", f"pressed {a['keys']} in {pid[1]}", sure=False)


# ---- one shortcut --------------------------------------------------------------------------------------------------
# what: ({browser: its chord, "": everybody else's}, the apps it is for). Only where the chord surely means this: cmd+P prints in Preview and is something else in an editor.
# Anything unsure goes to Claude. Nothing here sends or answers a dialog, and the only thing deleted is the last word of a field she can read.
_PAPER = {"Preview", "TextEdit", "Pages", "Numbers", "Keynote", "Notes", "Mail", "Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint"}
_DOCS = {"TextEdit", "Pages", "Numbers", "Keynote", "Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint"}
_WRITES = {"TextEdit", "Notes", "Pages", "Mail", "Microsoft Word", "WhatsApp", "Discord", "Slack"}         # shift+return is a new line here, and never "send"
SHORT = {"private": ({"Firefox": "cmd+shift+p", "": "cmd+shift+n"}, BROWSERS), "bookmark": ({"": "cmd+d"}, BROWSERS), "history": ({"Firefox": "cmd+shift+h", "": "cmd+y"}, BROWSERS),
         "bookmarks": ({"Firefox": "cmd+shift+o", "": "cmd+alt+b"}, BROWSERS), "print": ({"": "cmd+p"}, BROWSERS | _PAPER), "new_folder": ({"": "cmd+shift+n"}, {"Finder"}),
         "new_note": ({"": "cmd+n"}, {"Notes"}), "new_document": ({"": "cmd+n"}, _DOCS)}
_TAB_MENU = {"duplicate_tab": "Duplicate Tab", "tab_to_window": "Move Tab to New Window"}      # no keys for these; in a browser of another language Claude does it
# what: (the menu's name while it is off, its name while it is on). Safari changes the name, Chrome keeps it and puts a tick beside it; Chrome mutes the whole site.
_PIN, _MUTE, _READER = (("Pin Tab",), ("Unpin Tab",)), (("Mute This Tab", "Mute Tab", "Mute Site"), ("Unmute This Tab", "Unmute Tab", "Unmute Site")), (("Show Reader",), ("Hide Reader",))
_SWITCH = {"pin_tab": (_PIN, True, "It's already pinned.", "مثبت من أول."), "unpin_tab": (_PIN, False, "It isn't pinned.", "مو مثبت أصلا."),
           "mute_tab": (_MUTE, True, "It's already muted.", "مكتوم من أول."), "unmute_tab": (_MUTE, False, "It isn't muted.", "مو مكتوم أصلا."),
           "reader_on": (_READER, True, "The reader's already open.", "وضع القراءة شغال من أول."), "reader_off": (_READER, False, "The reader isn't open.", "وضع القراءة مو شغال أصلا.")}
_FIELDS = {"AXTextField", "AXComboBox", "AXSecureTextField"}


def _focused_role(pid: int) -> str:
    el = _attr(_ax(pid), "AXFocusedUIElement")
    return str(_attr(el, "AXRole") or "") if el is not None else ""


def _app_before(front: int | None) -> int | None:
    """The app that was in front before this one: the next one from front to back."""
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []:
        pid = int(w["kCGWindowOwnerPID"])
        if w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0 and pid != front and (a := _app(pid)) is not None and a.activationPolicy() == 0:
            return pid
    return None


def _spotlight_on() -> bool:
    """Whether Cmd+Space opens Spotlight: that can be switched off or moved to other keys."""
    import CoreFoundation
    keys = CoreFoundation.CFPreferencesCopyAppValue("AppleSymbolicHotKeys", "com.apple.symbolichotkeys") or {}
    row = keys.get("64") or {}
    held = (row.get("value") or {}).get("parameters")
    return bool(row.get("enabled", 1)) and (held is None or [int(x) for x in held[1:]] == [49, 1048576])


def _menu_named(pid: int, *titles: str):
    """The menu item with one of these names if it can be chosen now, else None. The Apple menu is left out."""
    bar = _attr(_ax(pid), "AXMenuBar")
    for top in list(_attr(bar, "AXChildren") or [])[1:] if bar is not None else []:
        for menu in _attr(top, "AXChildren") or []:
            for item in _attr(menu, "AXChildren") or []:
                if _attr(item, "AXTitle") in titles:
                    return item if _attr(item, "AXEnabled") else None
    return None


def _switch(what: str, pid: int, name: str, ar: bool) -> Result:
    """Something the browser has one menu item for, on or off. The item itself says how it is now."""
    (off, on), want, already, already_ar = _SWITCH[what]
    item = _menu_named(pid, *off, *on) if name in CHROMIUM | {"Safari"} else None
    if item is None:
        return Result(False, "", f"{name} does not offer “{off[0]}” now")

    def state() -> bool | None:
        title = _attr(item, "AXTitle")
        return None if title not in off + on else title in on or bool(_attr(item, "AXMenuItemMarkChar"))
    if state() is want:
        return Result(True, already_ar if ar else already, "it was so already")
    if not _press(item):
        return Result(False, "", f"the menu item in {name} did not react")
    # an app looks at its menu at most once a second, so the new state can come that late
    return Result(True, "", f"{what} in {name}", sure=bool(_wait(lambda: state() is want, 1.6, 0.2)))


def _delete_word(pid: int, name: str, ar: bool) -> Result:
    """Option+Delete, only with the cursor behind the last word of a text she can read: anywhere else it would take another word."""
    import ax_tree
    import insert_text
    from computer import _in_terminal
    el, role, was = ax_tree.focused(pid)
    if role not in ax_tree.FIELDS or not (was or "").strip() or _in_terminal():
        return Result(False, "", f"no text she can read has the keys in {name} ({role or 'nothing'}); nothing was deleted")
    if insert_text._range(el) != (insert_text.units(was), 0):
        return Result(False, "", "the cursor is not behind the last word; nothing was deleted")
    if not _bring(pid) or not _post_key("alt+delete"):
        return Result(False, "", "the key did not go out")
    if not _wait(lambda: (now := ax_tree.focused(pid)[2]) is not None and now != was and was.startswith(now), 0.6, 0.02):
        return _no(ar, "The last word is still there.", "آخر كلمة للحين موجودة.", detail=f"Option+Delete changed nothing in {name}")
    return Result(True, "", f"deleted the last word in {name}")


def _asks_something(win) -> bool:
    """Is this window a dialog, or does one hang on it?"""
    if win is not None and str(_attr(win, "AXSubrole") or "") == "AXUnknown" and _attr(win, "AXTitle") and _name(front_pid()) in CHROMIUM:
        return True                                      # Chrome's window for a question of the page ("This page says") is of an unknown kind
    return win is not None and (str(_attr(win, "AXSubrole") or "") in ("AXDialog", "AXSystemDialog") or any(_attr(k, "AXRole") == "AXSheet" for k in _attr(win, "AXChildren") or []))


def _short(a: dict, ar: bool) -> Result:
    what, pid = a["what"], front_pid()
    name = _name(pid)
    mind = lambda why: Result(False, "", why)            # noqa: E731 - not surely this: her mind takes it
    if what == "all_windows":
        ok, err = _cmd(["open", "-a", "Mission Control"], 3.0)
        return Result(True, "", "Mission Control", sure=False) if ok else mind(err[:200])
    if what == "spotlight":
        return Result(True, "", "Spotlight", sure=False) if _spotlight_on() and _post_key("cmd+space") else mind("Cmd+Space is not Spotlight's here")
    if pid is None:
        return mind("no app is in front")
    if what == "previous_app":
        other = _app_before(pid)
        return Result(True, "", f"from {name} back to {_name(other)}") if other and _bring(other) else mind("no other app has a window here")
    if what == "next_window":
        if len(_app_windows(pid)) < 2:
            return _no(ar, f"{name} has only this one window.", f"{name} ما له إلا هالنافذة.")
        return Result(True, "", f"the next window of {name}", sure=False) if shortcut(pid, "cmd+`") else mind("the key did not go out")
    if what == "shot_window":
        win = next(iter(_app_windows(pid)), None)
        path = Path.home() / "Desktop" / time.strftime("Screenshot %Y-%m-%d at %H.%M.%S.png")
        if win is None or not (n := _window_id(win)):
            return mind(f"{name} has no window that can be photographed")
        _cmd(["screencapture", "-x", "-o", f"-l{n}", str(path)], 4.0)
        return Result(True, _line("shot", ar), str(path)) if path.exists() and path.stat().st_size > 0 else _no(ar, "The screenshot didn't work.", "ما ضبطت الصورة.")
    if what == "shot_part":
        return Result(True, "اسحب على الجزء اللي تبيه." if ar else "Drag over the part you want.", "the cross to choose a part", sure=False) if _post_key("cmd+shift+4") else mind("the key did not go out")
    if what == "emoji":
        return Result(True, "", "the emoji window", sure=False) if _post_key("ctrl+cmd+space") else mind("the key did not go out")
    if what == "cut":
        had = _copied()
        if not shortcut(pid, "cmd+x"):
            return mind("the key did not go out")
        return Result(True, "", f"cut in {name}") if _wait(lambda: _copied() != had, 0.8, 0.03) else _no(ar, "Nothing was cut. Is something selected?", "ما انقص شي، فيه شي محدد؟", detail="the clipboard did not change")
    if what in _SWITCH:
        return _switch(what, pid, name, ar)
    if title := _TAB_MENU.get(what):
        had = _tabs_of(name) if name in CHROMIUM | {"Safari"} else []
        item = _menu_named(pid, title) if had else None
        if item is None or not _press(item):
            return mind(f"{name} does not offer “{title}” now")
        count = lambda rows: len(rows) if what == "duplicate_tab" else len({r[0] for r in rows})          # noqa: E731
        return Result(True, "", f"{title} in {name}", sure=bool(_wait(lambda: count(_tabs_of(name)) > count(had), 2.0, 0.15)))
    if what == "find_word":
        at = lambda: _attr(_ax(pid), "AXFocusedUIElement")          # noqa: E731
        was = at()
        # typed only into a field that was not there before: else the word would go into the user's form
        if name not in BROWSERS or not shortcut(pid, "cmd+f") or not _wait(lambda: (el := at()) is not None and el != was and _attr(el, "AXRole") in ("AXTextField", "AXComboBox"), 1.0):
            return mind(f"no new find field took the keys in {name}")
        got = _type({"text": a["text"]}, ar)
        return Result(True, "", f"looks for “{a['text']}” on the page in {name}", sure=got.sure) if got.ok else got
    if what == "leave_dialog":                           # Escape only, never a button: it means Cancel everywhere
        import button_names
        win = lambda: _attr(_ax(pid), "AXFocusedWindow")          # noqa: E731
        w = win()
        if button_names.his_question(name) or not _asks_something(w):
            return mind("no dialog that surely takes Escape is in front")
        if not _post_key("escape") or not _wait(lambda: win() != w or not _asks_something(win()), 1.0):
            return mind("Escape did not close it")
        return Result(True, "", f"left a dialog in {name} with Escape")
    if what == "paste_plain":                            # only where the app has a menu item for it: the bare keys may mean anything
        for chord in ("cmd+alt+shift+v", "cmd+shift+v"):
            item = _menu_item(pid, chord)
            if item and item[1] and _press(item[0]):
                return Result(True, "", f"pasted without its looks in {name}", sure=False)
        return mind(f"{name} has no menu for pasting without the looks")
    if what == "delete_word":
        return _delete_word(pid, name, ar)
    role = _focused_role(pid)
    if what in ("next_field", "previous_field"):
        if role not in _FIELDS:
            return mind(f"no field has the keys in {name} ({role or 'nothing'})")
        return Result(True, "", f"{what} in {name}", sure=False) if _post_key("tab" if what == "next_field" else "shift+tab") else mind("the key did not go out")
    if what == "new_line":
        if role != "AXTextArea" or name not in _WRITES:
            return mind(f"no text of several lines has the keys in {name} ({role or 'nothing'})")
        return Result(True, "", f"a new line in {name}", sure=False) if _post_key("shift+return") else mind("the key did not go out")
    chords, where = SHORT[what]
    if name not in where:
        return mind(f"{name} is in front, that is not where this belongs")
    titles = lambda: [str(_attr(w, "AXTitle") or "") for w in _app_windows(pid)] if what == "new_document" else []          # noqa: E731
    had = titles()
    if not (how := shortcut(pid, chords.get(name, chords[""]))):
        return _no(ar, "That didn't go through.", "ما ضبطت.")
    say = ("The print window is open." if not ar else "فتحت لك نافذة الطباعة.") if what == "print" else ""
    return Result(True, say, f"{what} in {name} ({how})", sure=what == "new_document" and bool(_wait(lambda: titles() != had, 1.5, 0.05)))


# ---- taking it back ------------------------------------------------------------------------------------------
_mine = threading.local()                                     # kept: did this very step say how to take it back? focus: its seconds in _bring. Per thread, because steps may run side by side
_back: list[tuple[float, Callable[[], bool] | None]] = []     # the newest last; None = this one can't be taken back
BACK_S = 600.0
CHANGES = {"reopen", "window", "volume", "brightness", "appearance", "hide", "quit"}


def _can_undo(fn: Callable[[], bool]) -> None:
    _back.append((time.monotonic(), fn))
    _mine.kept = True
    del _back[:-12]


def _undo_last(a: dict, ar: bool) -> Result:
    """The last change goes back to how it was, one more each time this is asked."""
    when, fn = _back.pop() if _back else (-1e9, None)
    if fn is None or time.monotonic() - when > BACK_S:
        return _no(ar, "I can't take that one back.", "هذي ما أقدر أرجعها.", detail="nothing that can be undone")
    if fn():
        return Result(True, "رجعتها." if ar else "Back how it was.", "undone")
    return _no(ar, "I couldn't put it back.", "ما قدرت أرجعها.")


# ---- sound ------------------------------------------------------------------------------------------------------
def _volume(a: dict, ar: bool) -> Result:
    if "to" in a:
        change = f"set volume output volume {max(0, min(int(a['to']), 100))} without output muted"
    elif "by" in a:
        change = (f"set v to (output volume of (get volume settings)) + ({int(a['by'])})\n"
                  "if v > 100 then set v to 100\nif v < 0 then set v to 0\nset volume output volume v"
                  + (" without output muted" if a["by"] > 0 else ""))
    else:
        change = f"set volume {'with' if a['mute'] else 'without'} output muted"
    ok, out = _osa("set b to (get volume settings)\n" + change + "\nset s to (get volume settings)\nreturn (output volume of s as text) & \",\" & (output muted of s)"
                   ' & "|" & (output volume of b as text) & "," & (output muted of b)')
    out, _, before = out.partition("|")
    level, _, muted = out.partition(",")
    old, _, hush = before.partition(",")
    if ok and old.strip().isdigit():
        _can_undo(lambda: _osa(f"set volume output volume {int(old)}\nset volume {'with' if hush.strip() == 'true' else 'without'} output muted")[0])
    if not ok or not level.strip().isdigit():  # HDMI and some USB speakers have no volume of their own
        return _no(ar, "I can't change the volume of these speakers.", "ما أقدر أغير صوت هالسماعات.", detail=out[:200])
    if "mute" in a:
        good = (muted.strip() == "true") == bool(a["mute"])
        return Result(good, _line("muted" if a["mute"] else "unmuted", ar) if good else "", out)
    # A step up or down can be heard; only a number that was asked for is worth saying.
    return Result(True, _line("volume", ar, level.strip()) if "to" in a else "", f"volume {level.strip()}")


class _Addr(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


PLAYERS = BROWSERS | {"Spotify", "Music", "TV", "Podcasts", "Stremio", "VLC", "IINA", "QuickTime Player", "Plex"}


def playing() -> list[str] | None:
    """Apps sending sound to the speakers right now, straight from the audio system. None = can't tell."""
    try:
        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib")

        def get(obj: int, code: str) -> bytes:
            ad = _Addr(struct.unpack(">I", code.encode())[0], struct.unpack(">I", b"glob")[0], 0)
            size = ctypes.c_uint32()
            if ca.AudioObjectGetPropertyDataSize(obj, ctypes.byref(ad), 0, None, ctypes.byref(size)):
                return b""
            buf = ctypes.create_string_buffer(size.value or 1)
            err = ca.AudioObjectGetPropertyData(obj, ctypes.byref(ad), 0, None, ctypes.byref(size), buf)
            return b"" if err else buf.raw[:size.value]

        raw, out = get(1, "prs#"), []
        for obj in struct.unpack(f"{len(raw) // 4}I", raw):
            if get(obj, "piro")[:1] == b"\1":
                path = ctypes.create_string_buffer(4096)
                libproc.proc_pidpath(struct.unpack("i", get(obj, "ppid"))[0], path, 4096)
                # A browser plays through a helper deep inside its bundle: the first .app is the real one.
                if (m := re.search(r"/([^/]+)\.app/", path.value.decode(errors="ignore"))) and m[1] in PLAYERS:
                    out.append(m[1])
        return list(dict.fromkeys(out)) if raw else None
    except (OSError, struct.error, AttributeError):
        return None


def _media_key(code: int) -> None:
    """The play/next/previous key of a Mac keyboard: macOS gives it to whatever is playing."""
    from AppKit import NSEvent
    for state in (0xA, 0xB):  # down, up
        ev = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            14, (0, 0), state << 8, 0, 0, None, 8, (code << 16) | (state << 8), -1)
        _post(ev.CGEvent())


def _sounding() -> bool | None:
    """Does the player itself say that it plays? None = it doesn't tell."""
    try:
        import maclife
        p = maclife.now_playing()
        return bool(p["playing"]) if p else None
    except Exception:  # noqa: BLE001
        return None


def _on_page(act: str, app: str) -> bool | None:
    """A video in a browser that macOS doesn't know as a player: the page's own player does it. True = it worked,
    False = it did not, None = can't be reached from here (its tab is behind another one, say)."""
    try:
        import player
        w = player.where(app)
        if (got := player.page(w, "status")) and act in ("play", "pause"):
            if got["paused"] == (act == "pause"):
                return None                             # this page is not the one that sounds
            player.page(w, act)
            time.sleep(0.2)
            got = player.page(w, "status")
            return bool(got) and got["paused"] == (act == "pause")
        b = player._buttons(w).get(act)
        if b is None or not player._press(b):
            return None
        if act not in ("play", "pause"):
            return True
        return _wait(lambda: (app in (playing() or [])) == (act == "play"), 2.0, 0.1)
    except Exception as e:  # noqa: BLE001
        print(f"[media] {app}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return None


def _player_app() -> str | None:
    """The app macOS would give the play key to. "" = nobody: then the key opens Apple Music. None = can't tell."""
    try:
        import maclife
        p = maclife.now_playing()
        return p["app"] if p else ""
    except Exception:  # noqa: BLE001
        return None


_paused_app = ""  # what Orbit paused last, so "play" brings back that and not something else


def _media(a: dict, ar: bool) -> Result:
    global _paused_app
    act, now = a["act"], playing()
    if act == "pause" and now == []:
        return _no(ar, "Nothing's playing right now.", "ما فيه شي شغال الحين.")
    if act == "play" and now:
        return Result(True, "شغال أصلا." if ar else "It's already playing.", f"playing: {now}")
    scripted = {"Spotify", "Music"}
    app = next((n for n in now or [] if n in scripted), "")
    if not app and act == "play" and (_paused_app or _name(front_pid())) in scripted:
        app = _paused_app or _name(front_pid())
    if app:  # these two take an exact order, so nothing can toggle the wrong way
        verb = {"next": "next track", "previous": "previous track"}.get(act, act)
        ok, out = _osa(f'tell application "{app}"\n{verb}\ndelay 0.05\nreturn player state as text\nend tell')
        if ok or late(out):
            _paused_app = app if act == "pause" else ""
            return Result(True, "", f"{act} in {app}: {out}", sure=ok and (act not in ("play", "pause") or out.strip().startswith("play" if act == "play" else "paus")))
    if act == "play" and now is None:
        return _no(ar, "I can't tell what's playing.", "ما أقدر أعرف وش شغال.")
    if act in ("next", "previous") and not app:
        import clips
        if (pid := clips.place(sure=True)) and clips.step(pid, act):
            return Result(True, "", f"{act} clip in {_name(pid)}")
    web = next((n for n in now or [] if n in BROWSERS), "") or (_paused_app if act == "play" and _paused_app in BROWSERS else "")
    if web and (takes := _player_app()) is not None and takes != web:   # the key would go to another app, or open Apple Music
        done = _on_page(act, web)
        if done:
            _paused_app = web if act == "pause" else ""
            return Result(True, "", f"{act} in {web}, on the page", sure=act in ("play", "pause"))
        return _no(ar, f"I can't reach the player in {web}. Bring its tab to the front and tell me again.", "ما أقدر أوصل للمشغل. طلع صفحته قدام وقل لي مرة ثانية.",
                   detail=f"nothing was pressed blindly: macOS would have given the key to {takes or 'Apple Music'}. The {act} did not happen in {web}")
    _media_key({"play": 16, "pause": 16, "next": 17, "previous": 18}[act])
    _paused_app = (now or [""])[0] if act == "pause" else ""
    if act in ("play", "pause"):
        want, seen = act == "play", []
        _wait(lambda: seen.append(_sounding()) or seen[-1] in (want, None), 1.2, 0.1)
        if seen and seen[-1] is not None and seen[-1] != want:
            return _no(ar, "It's still playing." if act == "pause" else "It didn't start.", "للحين شغال." if act == "pause" else "ما اشتغل.",
                       detail=f"the {act} key was pressed once and the player still says the opposite: use its own button, never the same key again blindly")
        return Result(True, "", f"{act} key sent" + (f" (playing: {now})" if now else ""), sure=bool(seen) and seen[-1] == want)
    return Result(True, "", f"{act} key sent" + (f" (playing: {now})" if now else ""), sure=False)


# ---- the Mac itself ---------------------------------------------------------------------------------------------
def _private(name: str):
    return ctypes.CDLL(f"/System/Library/PrivateFrameworks/{name}.framework/{name}")


def _brightness(a: dict, ar: bool) -> Result:
    sorry = ("I can't change this screen's brightness.", "ما أقدر أغير إضاءة هالشاشة.")
    try:
        ds, did, now = _private("DisplayServices"), ctypes.c_uint32(Quartz.CGMainDisplayID()), ctypes.c_float()
        if not ds.DisplayServicesCanChangeBrightness(did) or ds.DisplayServicesGetBrightness(did, ctypes.byref(now)):
            return _no(ar, *sorry)
        want = a["to"] / 100 if "to" in a else now.value + a["by"] / 100
        want = max(0.05, min(want, 1.0))  # never fully black: the user could not see to undo it
        old = now.value
        ds.DisplayServicesSetBrightness(did, ctypes.c_float(want))
        _can_undo(lambda: ds.DisplayServicesSetBrightness(did, ctypes.c_float(old)) in (0, None))
        ds.DisplayServicesGetBrightness(did, ctypes.byref(now))
    except (OSError, AttributeError) as e:
        return _no(ar, *sorry, detail=str(e))
    if abs(now.value - want) > 0.08:
        return _no(ar, *sorry, detail=f"wanted {want:.2f}, got {now.value:.2f}")
    return Result(True, _line("bright", ar, round(want * 100)) if "to" in a else "", f"brightness {want:.2f}")


def _screenshot(a: dict, ar: bool) -> Result:
    path = Path.home() / "Desktop" / time.strftime("Screenshot %Y-%m-%d at %H.%M.%S.png")
    ok, err = _cmd(["screencapture", "-x", str(path)], 4.0)
    if ok and path.exists() and path.stat().st_size > 0:
        return Result(True, _line("shot", ar), str(path))
    return _no(ar, "The screenshot didn't work.", "ما ضبطت الصورة.", detail=err[:200])


def screen_locked() -> bool | None:
    """What macOS says. None = it doesn't say."""
    try:
        import Quartz
        d = Quartz.CGSessionCopyCurrentDictionary()
        return None if d is None else bool(d.get("CGSSessionScreenIsLocked", 0))
    except Exception:  # noqa: BLE001 - no answer is an answer here
        return None


def _lock(a: dict, ar: bool) -> Result:
    """Lock it and look; if it isn't locked, try the keyboard's way and look again."""
    def is_so(secs: float = 1.5) -> bool | None:
        end = time.monotonic() + secs
        while (now := screen_locked()) is False and time.monotonic() < end:
            time.sleep(0.05)
        return now
    try:
        done = _private("login").SACLockScreenImmediate() == 0
    except (OSError, AttributeError):
        done = False
    seen = is_so() if done else False
    if not seen and not (done and seen is None):
        done = _post_key("ctrl+cmd+q")
        seen = is_so() if done else False
    return Result(True, "", "locked") if done and seen is not False else _no(ar, "The screen didn't lock.", "الشاشة ما تقفلت.")


def _appearance(a: dict, ar: bool) -> Result:
    try:
        sl = _private("SkyLight")
        dark = (not sl.SLSGetAppearanceThemeLegacy()) if a["mode"] == "toggle" else a["mode"] == "dark"
        sl.SLSSetAppearanceThemeLegacy(ctypes.c_int(int(dark)))
        good = bool(_wait(lambda: bool(sl.SLSGetAppearanceThemeLegacy()) == dark, 0.5))
    except (OSError, AttributeError):
        dark, good = a["mode"] != "light", False
    if not good:
        good, _ = _osa('tell application "System Events" to tell appearance preferences to set dark mode to '
                       + ("true" if dark else "false"))
    if good:
        _can_undo(lambda: _appearance({"mode": "light" if dark else "dark"}, False).ok and bool(_back and _back.pop()))
    return Result(True, _line("dark" if dark else "light", ar), "dark" if dark else "light") if good else \
        _no(ar, "I couldn't change the look.", "ما قدرت أغير المظهر.")


# ---- running a step ----------------------------------------------------------------------------------------------
def _song(a: dict, ar: bool) -> Result:
    """Music: by name, one of Orbit's choice, or another one. When Spotify has nothing that fits a name, Claude looks at it."""
    import music
    import spotify
    import os
    import options
    def mark() -> float:                                # the file that "stop" touches
        try:
            return os.stat(options.HALT).st_mtime
        except OSError:
            return 0.0
    was = mark()
    stop = lambda: mark() != was                        # noqa: E731
    lang = "ar" if ar else "en"
    if a.get("swap") and (now := playing()) and all(n in BROWSERS for n in now) and not music.SONG.exists():
        return _media({"act": "next"}, ar)              # a video plays, no song of hers: "another one" is another video
    if a.get("swap"):
        ok, said = music.swap(stop, lang)
    elif a.get("mine"):
        ok, said = music.choose(stop, lang)
    elif a.get("any"):
        ok, said = spotify.anything(stop) if music.here() else (False, "")
        if not ok and said != "Stopped.":               # nothing paused and no music of the user's own: one of Orbit's choice
            ok, said = music.swap(stop, lang)
    else:
        ok, said = music.play(a["what"], a.get("kind", ""), stop, only=bool(a.get("only")))
    return Result(ok, "", "cancelled" if said == "Stopped." else said, sure=said.startswith("Playing"))


def _video(a: dict, ar: bool) -> Result:
    import direct_actions
    ok, said = direct_actions.play_video(a["what"])
    return Result(ok, "", said, sure=False)


def _touch(a: dict, ar: bool) -> Result:
    import button_names
    ok, sure, what = button_names.press(str(a["name"]))
    return Result(ok, "", what, sure)


def _click(a: dict, ar: bool) -> Result:
    """A click where the pointer stands. What could send, pay or delete there, and what has no name, goes to Claude, whose click asks first."""
    import button_names
    from computer import Computer, HandsOff
    from options import halted
    from takeover import mouse_idle
    since, how, where = time.time(), a["how"], lambda: Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))      # noqa: E731
    if not _wait(lambda: mouse_idle() > 0.15, 1.0):
        return Result(False, "", "nothing was clicked: his hand is still moving the mouse")
    p = where()
    if why := button_names.not_here(p.x, p.y, how):
        return Result(False, "", f"nothing was clicked: {why}")
    _fingers or _fingers.append(Computer())

    class Off:
        is_set = staticmethod(lambda: halted(since) or abs(where().x - p.x) + abs(where().y - p.y) > 3)      # the pointer moved: what lies there now was not looked at
    try:
        _fingers[0].run(f"{how}_click", {}, Off)
    except HandsOff:
        return Result(False, "", "cancelled" if halted(since) else "nothing was clicked: his pointer moved on")
    return Result(True, "", f"{how} click where his pointer stands, in {_name(front_pid())}", sure=False)


def _point(a: dict, ar: bool) -> Result:                # app.py draws the ring; here there is nothing to show it on
    return Result(False, "", "no overlay here to point with")


def _setup(a: dict, ar: bool) -> Result:                # app.py opens the cards
    return Result(False, "", "no overlay here to show it on")


def _numbers(a: dict, ar: bool) -> Result:              # app.py draws them
    return Result(False, "", "no overlay here to draw numbers on")


def _pick(a: dict, ar: bool) -> Result:
    import button_numbers
    ok, sure, what = button_numbers.pick(int(a["n"]))
    return Result(ok, "", what, sure)


_fingers: list = []


def _type(a: dict, ar: bool) -> Result:
    """Exactly the words said, into the field that has the keyboard. Never Return, never a private field."""
    import ax_tree
    from computer import Computer, HandsOff
    from options import halted
    el, role, was = ax_tree.focused()
    long = was is None and role in ax_tree.FIELDS and (was := ax_tree.ending(el)) is not None      # a Terminal with hours of work in it: its end is enough
    if role not in ax_tree.FIELDS or was is None:
        return Result(False, "", "no readable text field has the keyboard; nothing was typed")
    _fingers or _fingers.append(Computer())
    since = time.time()

    class Off:
        is_set = staticmethod(lambda: halted(since))
    import insert_text
    from computer import _in_terminal
    from options import typing_mode
    mode, app = typing_mode(), insert_text.app_of()
    plain = lambda s: "".join(ch for ch in (s or "").casefold() if ch.isalnum())      # noqa: E731
    reads = lambda: ax_tree.ending(el) if long else ax_tree.focused()[2]      # noqa: E731
    arrived = lambda: (now := reads()) is not None and now != was and plain(now).count(t := plain(a["text"])) > plain(was).count(t)      # noqa: E731
    there = False
    try:
        for way in insert_text.order(a["text"], el, role, *app, _in_terminal(), not long, long) if mode == "fast" else [mode]:
            if way == insert_text.DIRECT:
                got = "no" if halted(since) else insert_text.direct(el, a["text"])
                there = got == "yes" or got == "odd" and arrived()
            else:
                _fingers[0].run("type", {"text": a["text"], **({"way": way} if mode == "fast" else {"hand": way})}, Off)
                there = _wait(arrived, 0.8, 0.02)
            if there and mode == "fast":
                insert_text.learned(app[0], a["text"], way)
            if there or way != insert_text.DIRECT or reads() != was:
                break                                       # the text is there, or may be: trying again could write it twice
        if not there and mode == "fast" and way == insert_text.BATCH:
            insert_text.learned(app[0], a["text"], insert_text.SINGLE)          # this app seems to miss batches: letter by letter the next time
    except HandsOff:
        return Result(False, "", "cancelled")
    return Result(True, "", f"typed “{a['text']}”" + ("" if there else " (not seen in the field)"), sure=bool(there))


def _tell(a: dict, ar: bool) -> Result:
    """The time, the date and the battery are read from the Mac; everything else is quick_answers.py's."""
    now, what = time.localtime(), a["what"]
    if what == "time":
        t = f"{now.tm_hour % 12 or 12}:{now.tm_min:02d}"
        return Result(True, f"الساعة {t}." if ar else f"It's {t}.", f"the clock says {time.strftime('%H:%M', now)}")
    if what == "date":
        day = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")[now.tm_wday]
        month = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")[now.tm_mon - 1]
        return Result(True, f"اليوم {day}، {now.tm_mday} {month}." if ar else time.strftime("It's %A, %B ", now) + f"{now.tm_mday}.", time.strftime("%Y-%m-%d", now))
    if what != "battery":
        import quick_answers
        try:
            return Result(*quick_answers.tell(a, ar))
        except Exception as e:  # noqa: BLE001 - no internet, say: her mind may know another way
            return Result(False, "", f"{type(e).__name__}: {e}"[:200])
    from watch import power
    if (p := power()) is None:
        return _no(ar, "I can't read a battery on this Mac.", "ما أقدر أقرأ البطارية.", "no battery found")
    n, state = p
    if ar:
        says = f"البطارية {n} بالمية، " + {"charging": "وتشحن.", "full": "وعلى الشاحن.", "held": "على الشاحن بس ما تشحن الحين.", "battery": "ومو على الشاحن."}[state]
    else:
        says = f"{n} percent, " + {"charging": "and charging.", "full": "and plugged in.", "held": "plugged in, but not charging right now.", "battery": "not plugged in."}[state]
    return Result(True, says, f"battery {n}%, {state}")


def _pane(a: dict, ar: bool) -> Result:
    import quick_answers
    ok = quick_answers.pane(a["name"])
    return Result(ok, "", f"the {a['name']} settings are open" if ok else "System Settings did not open", sure=bool(ok and _wait(lambda: _name(front_pid()) == "System Settings", 0.6)))


def _player(a: dict, ar: bool) -> Result:
    """What is playing now: a jump, the speed, subtitles, past the intro. player.py's words say how sure it is."""
    import player
    act, value = a["act"], a.get("value", "")
    try:
        if act == "speed_by":                            # "a bit faster" counts from the speed now, which only a page's own player tells
            now = player.page(player.where(), "status")
            if not now or now.get("live") or not now.get("rate"):
                return Result(False, "", "the player doesn't say how fast it runs now")
            act, value = "speed", min(4.0, max(0.25, float(now["rate"]) + float(value)))
        if act in ("repeat", "shuffle"):
            return Result(True, "", player.mode(act, bool(value), bool(a.get("song"))))
        out = player.control(act, value)
    except player.Refused as e:
        return Result(False, "", str(e))
    return Result("NOT confirmed" not in out, "", out, not re.search(r"(?i)\b(?:check|look) |: done\.$|by its keys|pressed “|no answer yet", out))


def _sleep(a: dict, ar: bool) -> Result:
    if a.get("screen"):                                  # any key or the mouse brings it back
        _cmd(["pmset", "displaysleepnow"], 3.0)
        return Result(True, "", "the screen is off") if _wait(lambda: Quartz.CGDisplayIsAsleep(Quartz.CGMainDisplayID()), 2.0, 0.1) else _no(ar, "The screen stays on.", "الشاشة ما طفت.")
    ok, out = _cmd(["pmset", "sleepnow"], 3.0)
    return Result(True, "", "the Mac goes to sleep") if ok else _no(ar, "It won't go to sleep.", "ما رضى ينام.", detail=out[:200])


OPS: dict[str, Handler] = {
    "player": _player, "sleep": _sleep,
    "pane": _pane,
    "tell": _tell,
    "numbers": _numbers, "pick": _pick, "type": _type, "short": _short,
    "touch": _touch, "click": _click, "point": _point, "setup": _setup,
    "reopen": _reopen, "desktop": _desktop,
    "video": _video,
    "song": _song,
    "open": _open, "hide": _hide, "quit": _quit, "window": _window_step, "tab": _tab, "site_tab": _site_tab, "page": _page,
    "scroll": _scroll, "zoom": _zoom, "press": _press_keys, "edit": _edit, "volume": _volume,
    "brightness": _brightness, "media": _media, "screenshot": _screenshot, "lock": _lock, "appearance": _appearance,
    "undo_last": _undo_last}


# ---- what just happened (instant.py asks, so "it" and "again" mean the right thing) ----------------------------
_opened: tuple[str, float] = ("", -1e9)
_ran_at: float | None = None


def recent_open(seconds: float = 12.0) -> str:
    """The app opened in the last few seconds that was still starting then, "" if none."""
    name, at = _opened
    return name if name and (time.monotonic() - at < seconds or open_app_wait.going(name)) else ""      # a slow one is "it" until it has come


def since_last() -> float | None:
    """Seconds since the last step ran, None if none ran in this process."""
    return None if _ran_at is None else time.monotonic() - _ran_at


SLOW_STEP = 30.0            # seconds a next step waits for an app that is still coming up
NEEDS_FRONT = {"tab", "page", "scroll", "zoom", "edit"}


def _ready(step: Step, ar: bool) -> Result | None:
    """For a step that names its app: wait until that app is in front, or say that it is not."""
    if step.op not in NEEDS_FRONT or not (name := step.args.get("app")):
        return None
    t = resolve(name, ("app",))
    with checking.Look(real=False):
        def up():
            return (pid := _pid_of(t)) is not None and front_pid() == pid and _app_windows(pid)
        if t and _wait(up, 3.0, 0.08):
            return None
        if t and open_app_wait.going(t.name):                 # "open Chrome and a new tab" on a slow Mac: wait, instead of giving the whole order to Claude
            _wait(lambda: open_app_wait.off() or up() or not open_app_wait.going(t.name), SLOW_STEP, 0.15)
            if open_app_wait.off():
                return Result(False, "", "cancelled")
            if _wait(up, 3.0, 0.08):
                return None
    return _no(ar, f"{name} isn't ready yet.", f"{name} للحين ما جهز.")


def run(step: Step) -> Result:
    """Do one step. Never raises: whatever goes wrong comes back as ok=False with a reason."""
    global _opened, _ran_at
    ar, t0 = step.args.get("lang") == "ar", time.monotonic()
    do = OPS.get(step.op)
    if do is None:
        return _no(ar, "I don't know how to do that one.", "ما أعرف أسوي هذا.", detail=f"unknown op {step.op}")
    try:
        # "open Notes and paste": the keys must not land in the app that was there before.
        _mine.kept, _mine.focus = False, 0.0
        with checking.counted() as spent:
            r = _ready(step, ar) or do(step.args, ar)
        if r.ok and step.op in CHANGES and not _mine.kept:
            _back.append((time.monotonic(), None))      # so that "undo that" never undoes an older change instead
    except Exception as e:
        r = _no(ar, "That didn't work.", "ما ضبطت.", detail=f"{type(e).__name__}: {e}")
    _ran_at = time.monotonic()
    if step.op == "open" and r.ok and step.args.get("name"):
        t = resolve(str(step.args["name"])) if "url" not in step.args else None
        # Once it is in front, "it" means the front app; only one that is still starting needs a note.
        _opened = (t.name if t and t.kind == "app" and ("not in front yet" in r.detail or "asked to start" in r.detail) else "", _ran_at)
    elif step.op != "window" and not threading.current_thread().name.startswith("hands-"):      # one that runs beside an "open" (wish_split.py) changes nothing about it
        _opened = ("", _ran_at)
    if FACTS:
        FACTS.note("step", what=step.op[:24], ms=round((time.monotonic() - t0) * 1000), ok=int(bool(r.ok)), **({"check": spent[0]} if spent[0] else {}), **({"focus_ms": round(1000 * _mine.focus)} if _mine.focus else {}))
    print(f"·  [{step.op} {'ok' if r.ok else 'FAILED'} {(time.monotonic() - t0) * 1000:.0f} ms] {r.detail}", flush=True)
    return r


def scaled(step: Step, factor: float) -> Step | None:
    """The same step again, bigger or smaller; a negative factor goes the other way ("a little less").
    None when doing it again makes no sense."""
    a = dict(step.args)
    back = {"down": "up", "up": "down", "left": "right", "right": "left", "in": "out", "out": "in"}
    if step.op == "scroll" and not a.get("to_end") and not (a.get("glide") and factor > 0) or step.op == "zoom" and a["dir"] != "reset":
        if factor < 0:
            a["dir"] = back[a["dir"]]
        if step.op == "scroll":
            a["pages"] = round(a.get("pages", 0.6) * abs(factor), 3)
        elif abs(factor) < 1:
            a["n"] = 1
        return Step(step.op, a)
    if step.op in ("volume", "brightness") and "by" in a:
        a["by"] = round(a["by"] * factor) or (1 if factor > 0 else -1)
        return Step(step.op, a)
    if factor != 1:
        return None
    if (step.op == "tab" and a["act"] in ("next", "previous", "reopen", "new")
            or step.op == "media" and a["act"] in ("next", "previous")
            or step.op == "edit" and a["what"] in ("undo", "redo", "paste")
            or step.op == "window" and a["op"] == "next_display"
            or step.op in ("page", "press")):
        return step
    return None

