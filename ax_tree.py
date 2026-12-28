"""Reads the real controls of the app in front through macOS Accessibility, as VoiceOver does.

elements() lists buttons, links, fields, menus, tabs and labels with their exact screen frames, so nobody
has to guess from pixels. press() and press_item() trigger one directly (AXPress): no pointer, even when
the control is half-hidden.

Every read is a trip to the other app, so each control is read in one batched call, and what is scrolled
out of sight is skipped until nothing on screen matches.
"""

from __future__ import annotations

import difflib
import functools
import re
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass

import ApplicationServices as AX
import objc

AX.AXUIElementGetPid            # loaded now: two threads asking for it first at the same moment is a KeyError
from AppKit import NSRunningApplication, NSWorkspace

FIELDS = {"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"}
ACTIONABLE = FIELDS | {"AXButton", "AXLink", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton",
                       "AXMenuItem", "AXMenuBarItem", "AXTab", "AXDisclosureTriangle", "AXSlider",
                       "AXIncrementor", "AXCell", "AXRow", "AXImage"}
TEXTY = {"AXStaticText", "AXHeading"}
STATED = {"AXCheckBox", "AXRadioButton", "AXSlider", "AXIncrementor", "AXPopUpButton"}   # what they are set to is given with their name
MENUS = {"AXPopUpButton", "AXMenuButton"}  # pressing one holds the call until its menu closes
TIMEOUT = 1.0           # seconds an app that hangs may hold one call (macOS waits 6)
PRESS_MIN = 0.55        # a weaker match than this is only suggested, never pressed
_NODE = ["AXRole", "AXTitle", "AXDescription", "AXPosition", "AXSize", "AXEnabled", "AXChildren", "AXSubrole"]
_CANNOT_COMPLETE, _GONE = -25204, -25202
BOOK = 20_000           # letters: a field with more is never read whole


@dataclass
class Item:
    role: str                                  # without the "AX"
    label: str
    frame: tuple[float, float, float, float]   # screen points; all zero for a closed menu's items
    el: object
    visible: bool = True
    enabled: bool = True
    focused: bool = False
    value: str = ""                            # what a field says now, or what a switch or slider is set to
    score: float = 0.0
    page: bool = False                         # in the web page itself, not in the browser around it
    sub: str = ""                              # the subrole as macOS says it: "AXSearchField"

    @property
    def center(self) -> tuple[float, float]:
        x, y, w, h = self.frame
        return x + w / 2, y + h / 2


_last: dict[int, Item] = {}   # id -> control, from the most recent elements() call
_sleepy: dict[int, int] = {}  # how often an app was asked before it took the question
_awake: set[int] = set()      # apps already asked to show their web content
_woke_at: dict[int, float] = {}       # when an app was first asked: its content appears a while after
AX.AXUIElementSetMessagingTimeout(AX.AXUIElementCreateSystemWide(), TIMEOUT)  # for the whole process


asked = [0]                   # questions to other apps so far, for search_stats.py: each one waits for the app's answer
looked = {"win": True, "seen": 0, "late": False}      # the last scan: was there a window, how many controls did it show, did the time run out


# ---- single reads ----------------------------------------------------------------------------------
def _attr(el, name):
    asked[0] += 1
    err, val = AX.AXUIElementCopyAttributeValue(el, name, None)
    return val if err == 0 else None


def _rect(pos, size):
    if pos is None or size is None:
        return None
    ok1, p = AX.AXValueGetValue(pos, AX.kAXValueCGPointType, None)
    ok2, s = AX.AXValueGetValue(size, AX.kAXValueCGSizeType, None)
    if not (ok1 and ok2) or s.width < 2 or s.height < 2:
        return None
    return p.x, p.y, s.width, s.height


def _frame(el):
    return _rect(_attr(el, "AXPosition"), _attr(el, "AXSize"))


late = [False]              # did the last question run into its time limit (kAXErrorCannotComplete)? Then nothing is known about what it asked


def _many(el, names: list[str]) -> list:
    """Several attributes in one trip; a missing one comes back as None."""
    asked[0] += 1
    err, vals = AX.AXUIElementCopyMultipleAttributeValues(el, names, 0, None)
    late[0] = err == -25204
    if err or not vals:
        return [None] * len(names)
    return [None if isinstance(v, AX.AXValueRef) and n not in ("AXPosition", "AXSize", "AXVisibleCharacterRange") else v
            for n, v in zip(names, vals)]


_UNSEEN = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")       # the last ones are letters nobody sees


def _clean(v) -> str:
    # WhatsApp begins every name with an unseen direction mark. Left in, "Pause" is not found and "Send" passes the check before sending.
    return " ".join(_UNSEEN.sub("", v).split())[:80] if isinstance(v, str) else ""


def _late_label(el, role: str, kids) -> str:
    """A name for a control that has no title: its value, its hint, or the text inside it."""
    for v in _many(el, ["AXValue", "AXPlaceholderValue", "AXHelp"]):
        if s := _clean(v):
            return s
    return _inner_text(kids) if role not in TEXTY else ""


def state(el, role: str = "") -> str | None:
    """A switch, slider, menu or label as text. None when it is gone or says nothing."""
    if (role or _attr(el, "AXRole")) == "AXTextArea":
        return None                             # that can be a whole book
    value, title, sel = _many(el, ["AXValue", "AXTitle", "AXSelected"])
    if isinstance(value, (bool, int, float)):
        return str(int(value)) if float(value).is_integer() else f"{float(value):.2f}"
    said = _clean(value) or _clean(title)
    return said + ("*" if sel is True else "") if said else None


def _set_to(el, role: str, label: str) -> str:
    """What a switch, slider or pop-up menu is set to, in words; "" when it doesn't say."""
    now = (state(el, role) or "").rstrip("*")
    if role in ("AXCheckBox", "AXRadioButton"):
        now = {"0": "off", "1": "on", "2": "partly on"}.get(now, "")
    return now if now != label else ""


def _span(v) -> tuple[int, int] | None:
    """(start, length) of a range that an app gave."""
    try:
        ok, r = AX.AXValueGetValue(v, AX.kAXValueCFRangeType, None)
        return (int(r[0]), int(r[1])) if ok else None
    except Exception:  # noqa: BLE001 - no range at all
        return None


def part(el, start: int, much: int) -> str | None:
    """These letters of a text, without reading the rest. None when the app can't do that."""
    if much <= 0:
        return ""
    err, v = AX.AXUIElementCopyParameterizedAttributeValue(el, "AXStringForRange", AX.AXValueCreate(AX.kAXValueCFRangeType, (start, much)), None)
    return v if err == 0 and isinstance(v, str) else None


def ending(el) -> str | None:
    """The last words of a text too long to be read whole; None for any other field, and for a password."""
    sub, count = _many(el, ["AXSubrole", "AXNumberOfCharacters"])
    if sub == "AXSecureTextField" or not isinstance(count, int) or count <= BOOK:
        return None
    return part(el, count - 6000, 6000)


TAIL = 240              # letters of a long text that Claude gets: about three lines of a Terminal


def _newest(el, count, seen) -> tuple[str, str]:
    """(the first words, the last ones in sight) of a text area. A Terminal's first words are its oldest."""
    first = part(el, 0, 80)
    if not isinstance(count, int):
        return _clean(first), _clean(first)
    if first is None:                           # an app without ranges
        whole = _attr(el, "AXValue") if count <= BOOK else None
        first = whole if isinstance(whole, str) else ""
        count, seen, last = len(first), None, first
    else:
        at, much = _span(seen) or (0, 0)
        end = min(at + much, count) if much > 0 else count
        last = first if count <= 80 else part(el, max(0, end - 2000), min(end, 2000)) or ""
        if not last.strip() and end < count:
            last = part(el, max(0, count - 2000), min(count, 2000)) or ""
    words = " ".join(_UNSEEN.sub("", last).split())
    cut = len(words) > TAIL or count > 2000
    return _clean(first), ("…" + words[-TAIL:].lstrip() if cut and words else words)


def _field(el, role: str, name: str) -> tuple[str, str]:
    """(name, what it says now) of a text field. The name stays the same once something is typed in it."""
    more = ["AXNumberOfCharacters", "AXVisibleCharacterRange"] if role == "AXTextArea" else []
    hint, help_, sub, title, *size = _many(el, ["AXPlaceholderValue", "AXHelp", "AXSubrole", "AXTitleUIElement", *more])
    name = name or _clean(hint) or (_clean(_attr(title, "AXValue")) if title is not None else "") or _clean(help_)
    if sub == "AXSecureTextField":
        return name or "password", ""  # never read
    if role == "AXTextArea":  # its value can be a whole book: ask for a few words only
        first, value = _newest(el, *size)
        return (name, value) if name else (first, value if norm(value) != norm(first) else "")
    value = _clean(_attr(el, "AXValue"))
    return (name, value) if name else (value, "")


def _inner_text(kids, depth: int = 3) -> str:
    """The words inside a row, cell or icon button that has no name of its own."""
    for k in list(kids or [])[:4]:
        title, desc, value, inner = _many(k, ["AXTitle", "AXDescription", "AXValue", "AXChildren"])
        if s := _clean(title) or _clean(desc) or _clean(value) or (_inner_text(inner, depth - 1) if depth > 1 else ""):
            return s
    return ""


def _label(el) -> str:
    title, desc, role, kids = _many(el, ["AXTitle", "AXDescription", "AXRole", "AXChildren"])
    name = _clean(title) or _clean(desc)
    return _field(el, role, name)[0] if role in FIELDS else name or _late_label(el, role or "", kids)


# ---- which app ---------------------------------------------------------------------------------------
def front_pid() -> int:
    """The app in front, asked fresh: NSWorkspace's answer can go stale in a process without a run loop."""
    for _ in range(2):  # the very first call after start-up fails
        el = _attr(AX.AXUIElementCreateSystemWide(), "AXFocusedApplication")
        if el is not None:
            err, pid = AX.AXUIElementGetPid(el, None)
            if err == 0:
                if _herself(int(pid)) and (under := _top_pid()):
                    return under        # Orbit's own chat card can have the focus, and what is wanted is the page under it
                return int(pid)
    # An app that is still starting doesn't answer Accessibility, and NSWorkspace can go on naming the app that was in front when this process
    # began. The window server knows whose window is on top. While macOS moves to another desktop, that is for a quarter of a second still
    # the app being left, so an app that isn't active doesn't count.
    top = _top_pid()
    return top if top and _active(top) else _active_pid() or top or int(NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier())


_hers: dict[int, bool] = {}


def _herself(pid: int) -> bool:
    """Is this the process that draws Orbit? Her own card, bar and menu are never worked on."""
    if pid not in _hers:
        import subprocess
        try:
            said = subprocess.run(["/bin/ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=1).stdout
        except (OSError, subprocess.SubprocessError):
            return False
        _hers[pid] = bool(re.search(r"(?:^|[ /])overlay\.py\b", said))
    return _hers[pid]


def _active(pid: int) -> bool:
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)        # made anew, so its answer is fresh without a run loop
    return bool(app is not None and app.isActive())


def _active_pid() -> int:
    """The app macOS calls active, among those with a window anywhere, also on another desktop. 0: none, or Orbit herself."""
    import Quartz
    with objc.autorelease_pool():
        everywhere = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListExcludeDesktopElements, 0) or []
        pids = dict.fromkeys(int(w["kCGWindowOwnerPID"]) for w in everywhere if w.get("kCGWindowLayer") == 0)
        return next((p for p in pids if _active(p) and not _herself(p)), 0)


def _top_pid() -> int:
    import Quartz
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []:
        b = w.get("kCGWindowBounds") or {}
        if w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0 and b.get("Width", 0) >= 200 and b.get("Height", 0) >= 100:
            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(w["kCGWindowOwnerPID"]))
            if app is not None and app.activationPolicy() == 0:
                return int(w["kCGWindowOwnerPID"])
    return 0


def _root(pid: int):
    return AX.AXUIElementCreateApplication(pid)


def front_app():
    pid = front_pid()
    return NSRunningApplication.runningApplicationWithProcessIdentifier_(pid), _root(pid)


def _app_name(pid: int) -> str:
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return str(app.localizedName() or "") if app is not None else ""


def who(app) -> str:
    """An app's name and its id: the name follows the Mac's language ("Passwörter", "كلمات السر"), com.apple.Passwords does not. app: a pid, or the app itself."""
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(app) if isinstance(app, int) else app
    return f"{app.localizedName() or ''} {app.bundleIdentifier() or ''}".strip() if app is not None else ""


_CHROMIUM = re.compile(r"com\.google\.chrome|chromium|com\.brave|com\.microsoft\.edgemac|com\.vivaldi|com\.operasoftware|company\.thebrowser", re.I)
_written: dict[int, float] = {}       # when a Chromium browser was last asked
QUIET = 2.5           # seconds it is left alone: Chromium's source switches on 2 s after the LAST time it was asked


def _wake(root, pid: int) -> bool:
    """Chrome and Electron apps only show their web content to Accessibility when asked. Once per app; one that is
    still starting doesn't hear it and is asked again at the next looks."""
    if pid in _awake or time.monotonic() - _written.get(pid, -1e9) < QUIET:
        return False
    if _CHROMIUM.search(who(pid)):
        _written[pid] = time.monotonic()
    _attr(root, "AXRole")       # by Chromium's source, this reading alone switches its accessibility on
    took = AX.AXUIElementSetAttributeValue(root, "AXManualAccessibility", True) == 0
    _sleepy[pid] = _sleepy.get(pid, 0) + 1
    if took or _sleepy[pid] >= 40:
        _awake.add(pid)
    if not took:
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if not str(app.bundleIdentifier() or "" if app is not None else "").startswith("com.apple."):
            # Not for Apple's own apps: they need no waking, and this makes their windows move oddly.
            if AX.AXUIElementSetAttributeValue(root, "AXEnhancedUserInterface", True) == 0:
                _awake.add(pid)
        else:
            _awake.add(pid)
    if _sleepy[pid] == 1:
        _woke_at[pid] = time.monotonic()
    return took or _sleepy[pid] == 1


# ---- matching words ------------------------------------------------------------------------------------
_MARKS = re.compile(r"[\u064b-\u065f\u0670\u0640\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_LETTERS = str.maketrans("أإآٱىةؤئ٠١٢٣٤٥٦٧٨٩", "اااايهوي0123456789")
_KIND = re.compile(r"\b(button|link|tab|field|box|icon|menu|checkbox|the)\b|\b(زر|رابط|خانه|حقل|تبويب|قائمه)\b")
# The same button in the other language: the user may say one while the app shows the other.
_SAME = [{"save", "حفظ"}, {"send", "ارسال", "ارسل"}, {"search", "بحث", "ابحث"}, {"next", "التالي"},
         {"back", "رجوع", "السابق", "previous"}, {"cancel", "الغاء"}, {"ok", "okay", "موافق", "حسنا"},
         {"done", "تم"}, {"close", "اغلاق"}, {"open", "فتح"}, {"delete", "حذف"}, {"edit", "تعديل", "تحرير"},
         {"new", "جديد"}, {"add", "اضافه"}, {"share", "مشاركه"}, {"settings", "الاعدادات", "اعدادات", "preferences"},
         {"sign in", "log in", "login", "تسجيل الدخول"}, {"sign out", "log out", "تسجيل الخروج"},
         {"continue", "متابعه", "استمرار"}, {"download", "تنزيل", "تحميل"}, {"play", "تشغيل"}, {"pause", "ايقاف مؤقت"},
         {"copy", "نسخ"}, {"paste", "لصق"}, {"accept", "قبول", "agree"}, {"home", "الرئيسيه"}, {"reply", "رد"}]


def norm(text: str) -> str:
    """One spelling for matching: lower case, no accents, tashkeel or punctuation, أإآ->ا, ة->ه, ى->ي."""
    s = _MARKS.sub("", text).translate(_LETTERS)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w+#@%]", " ", s.lower()).split())


def norm_digits(text: str) -> str:
    """٠١٢ -> 012, and the rest as it is, points and commas too."""
    return text.translate(_LETTERS).replace("\u066b", ".").replace("\u066c", ",").strip()


# A button that does the opposite is never "nearly" the right one: "Play voice message" is very like "Pause voice message".
_AGAINST = [(re.compile(rf"\b(?:{a})\b"), re.compile(rf"\b(?:{b})\b")) for a, b in (
    ("play", "pause"), ("mute", "unmute"), ("on", "off"), ("show", "hide"), ("start", "stop|end"), ("open", "close"), ("follow", "unfollow"), ("like", "unlike|dislike"),
    ("archive", "unarchive"), ("pin", "unpin"), ("block", "unblock"), ("accept|allow", "decline|reject|deny|don t allow"), ("expand", "collapse"), ("subscribe", "unsubscribe"),
    ("install", "uninstall"), ("enable", "disable"), ("lock", "unlock"), ("شغل|تشغيل", "ايقاف|وقف"), ("اظهار", "اخفاء"), ("فتح", "اغلاق"), ("قبول", "رفض"))]


def opposite(a: str, b: str) -> bool:
    """One says "play", the other "pause", and neither says both."""
    for x, y in _AGAINST:
        ax, ay, bx, by = bool(x.search(a)), bool(y.search(a)), bool(x.search(b)), bool(y.search(b))
        if ax and not ay and by and not bx or ay and not ax and bx and not by:
            return True
    return False


def two_sided(label: str) -> bool:
    """A button that turns into its opposite when it is pressed: Play and Pause, Mute and Unmute."""
    a = norm(label)
    return any(bool(x.search(a)) != bool(y.search(a)) for x, y in _AGAINST)


def says_now(el, was: str, wait: float = 0.5) -> str:
    """What such a button says after the press; "" when it is gone."""
    end = time.monotonic() + wait
    while True:
        now = _clean(_attr(el, "AXTitle")) or _clean(_attr(el, "AXDescription")) if _attr(el, "AXRole") else ""
        if not now or norm(now) != norm(was) or time.monotonic() > end:
            return now
        time.sleep(0.03)


def match(query: str, label: str) -> float:
    """How surely `label` is what `query` means: 1 the same, PRESS_MIN and up good enough to press."""
    a, b = norm(query), norm(label)
    if not a or not b:
        return 1.0 if query.strip() and query.strip() == label.strip() else 0.0
    if a == b:
        return 1.0
    if opposite(a, b):
        return 0.0
    if len(a) >= 5 and a.replace(" ", "") == b.replace(" ", ""):      # "Txtdata" and "TXT data", "Logout" and "Log out"
        return 0.95
    bare = " ".join(_KIND.sub(" ", a).split())
    if bare and bare != a and (m := match(bare, label)) >= 0.8:
        return m - 0.02
    wa, wb = set(a.split()), set(b.split())
    if b.startswith(a + " "):
        return 0.9
    if wa <= wb:
        return 0.8
    if any(a in s and b in s for s in _SAME):
        return 0.75
    if a in b:
        return (0.7 if b.startswith(a) else 0.6) if len(a) >= 3 else 0.3
    if len(b) >= 3 and f" {b} " in f" {a} ":
        return 0.5  # more was said than the button's name
    if any(a in s and wb & s for s in _SAME):
        return 0.6
    if len(a) < 4 or re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return 0.0  # "row 12" is never nearly "row 13"
    near = max([difflib.SequenceMatcher(None, a, b).ratio()]
               + [difflib.SequenceMatcher(None, a, w).ratio() for w in wb if " " not in a and len(w) > 3])
    return 0.3 + 0.3 * near if near >= 0.75 else 0.0


def _let_go(look):
    """A look at a web page leaves 2 to 3 MB behind in a thread without a run loop, where the tools run. This gives it back at once."""
    @functools.wraps(look)
    def run(*a, **kw):
        with objc.autorelease_pool():
            return look(*a, **kw)
    return run


# "email box", "name input", "شريط الرسالة": a kind of control and a name. A menu bar, a check box and the like are not fields.
_BOXED = re.compile(r"(?:the )?(?P<name>.+?) (?:text ?field|text ?box|field|box|bar|input)")
_BOXED_AR = re.compile(r"(?:ال)?(?:شريط|خانه|حقل|مربع|صندوق) (?P<name>.+)")
_NOT_BOXED = re.compile(r"\b(?:menu|tab|tool|side|scroll|progress|status|title|nav|navigation|activity|bookmarks|favorites) bar$"
                        r"|\b(?:check|combo|list|drop ?down|dialog|tick|radio) box$"
                        r"|(?:ال)?شريط (?:ال)?(?:قوايم|تبويب|تبويبات|ادوات|جانبي|تمرير|تقدم|حاله|تنقل)|(?:ال)?مربع (?:ال)?(?:اختيار|حوار)")


def field_name(query: str) -> str | None:
    """The name in "<name> field", or None when the words don't ask for a field."""
    q = norm(query)
    if _NOT_BOXED.search(q):
        return None
    m = _BOXED.fullmatch(q) or _BOXED_AR.fullmatch(q)
    return m["name"] if m else None


def _fields_first(items: list[Item], query: str) -> None:
    """Asked for a field: one that takes text and has that name beats a button or a caption that says the same."""
    import search_field
    name = field_name(query)
    if not name or search_field.kind(query):        # a search field and an address bar have their own rules
        return
    bare = lambda t: re.sub(r"\bال", "", norm(t))
    named = []
    for it in items:
        if "AX" + it.role in FIELDS and (score := max(match(name, it.label), 0.98 * match(bare(name), bare(it.label)))) >= 0.7:
            it.score = max(it.score, score)
            named.append(it)
    if named:
        for it in items:
            if "AX" + it.role not in FIELDS and norm(it.label) != norm(query):     # one called exactly so stays
                it.score = 0.0


# ---- walking the tree ------------------------------------------------------------------------------------
def _inside(fr, clip) -> bool:
    return (fr[0] < clip[0] + clip[2] and fr[0] + fr[2] > clip[0]
            and fr[1] < clip[1] + clip[3] and fr[1] + fr[3] > clip[1])


def _cut(fr, clip):
    x, y = max(fr[0], clip[0]), max(fr[1], clip[1])
    return x, y, min(fr[0] + fr[2], clip[0] + clip[2]) - x, min(fr[1] + fr[3], clip[1] + clip[3]) - y


def _walk(start, end: float, everything: bool = False, menu: bool = False, note: dict | None = None) -> tuple[list[Item], bool]:
    """Controls under `start`, and whether some big part of it was empty (web content still waking up)."""
    out: list[Item] = []
    hollow, seen, i = False, 0, 0
    queue = [(start, None, False)]
    while i < len(queue) and time.monotonic() < end and seen < 8000:
        el, clip, page = queue[i]
        i, seen = i + 1, seen + 1
        role, title, desc, pos, size, enabled, kids, subrole = _many(el, _NODE)
        if role == "AXWebArea" and kids and note is not None:
            note["web"] = True
        if note is not None and (page or role == "AXWebArea"):
            note["pages"], note["inside"] = True, note.get("inside", 0) + page
        if role is None and note is not None:
            note["silent"] = note.get("silent", 0) + 1
            note["late"] = note.get("late", False) or late[0]
        fr = _rect(pos, size)
        shown = fr is not None and (clip is None or _inside(fr, clip))
        if fr and clip and not shown and not everything:
            continue  # scrolled out of sight, and so is all that is in it
        if role in ACTIONABLE or role in TEXTY:
            label, value = _clean(title) or _clean(desc), ""
            if fr or menu:
                if role in FIELDS:
                    label, value = _field(el, role, label)
                elif role in STATED and label:
                    value = _set_to(el, role, label)
                label = label or (_late_label(el, role, kids) if role not in FIELDS else "")
                if label or role in FIELDS:
                    out.append(Item(role.removeprefix("AX"), label, fr or (0, 0, 0, 0), el,
                                    shown and not menu, enabled is not False and enabled != 0, value=value, page=page, sub=subrole or ""))
        if role in ("AXWindow", "AXScrollArea", "AXWebArea", "AXSheet", "AXPopover") and fr:
            clip = _cut(fr, clip) if clip and shown else (clip or fr)
        if not kids and (role == "AXWebArea" or (role == "AXGroup" and fr and fr[2] * fr[3] > 90_000)):
            hollow = True
        page = page or role == "AXWebArea"
        queue.extend((k, clip, page) for k in kids or [])
    if note is not None:
        note["n"] = note.get("n", 0) + seen
        note["cut"] = note.get("cut", False) or i < len(queue)
        note["hollow"] = note.get("hollow", False) or hollow
    return out, hollow


def _tidy(items: list[Item], focus) -> list[Item]:
    """Drop the text inside a control that already says the same, and mark the focused control."""
    named: dict[str, list] = {}
    for it in items:
        if it.role != "StaticText":
            named.setdefault(it.label, []).append(it.frame)
    out = [it for it in items if it.role != "StaticText"
           or not any(_inside(it.frame, fr) for fr in named.get(it.label, ()))]
    if focus is not None:
        it = next((it for it in out if it.el == focus), None)
        if it is None and (_attr(focus, "AXRole") or "") in FIELDS and (fr := _frame(focus)):
            it = Item(_attr(focus, "AXRole").removeprefix("AX"), _label(focus), fr, focus)
            out.append(it)
        if it is not None:
            it.focused = True
    return out


def _rank(items: list[Item], query: str) -> list[Item]:
    if not query:  # the focused one, then in reading order
        return sorted(items, key=lambda r: (not r.focused, round(r.frame[1] / 14), r.frame[0]))
    for it in items:
        it.score = max(match(query, it.label), 0.9 * match(query, it.value) if it.value and "AX" + it.role in FIELDS else 0.0)     # "off" is no name of a switch
    _fields_first(items, query)
    bonus = lambda r: (0.12 * r.visible + 0.05 * r.enabled + 0.06 * ("AX" + r.role in ACTIONABLE) + 0.04 * r.focused)
    return sorted((r for r in items if r.score), key=lambda r: (-r.score - bonus(r), r.frame[1], r.frame[0]))


@_let_go
def scan(query: str = "", pid: int | None = None, budget: float = 1.5, menus: bool = True,
         far: bool = True, want: str = "", seen: dict | None = None) -> tuple[str, list[Item]]:
    """(app name, controls best first). `menus`: also look in the menu bar when nothing matches exactly; `far`: also at
    what is scrolled out of sight and in the app's other windows, when nothing is good enough to press. Both take
    longer. `want`: the role asked for; `seen`: filled with how complete the look was."""
    import search_field
    kinded = search_field.kind(query)
    page = bool(kinded) and kinded[0] == "search" and search_field.browser(pid or front_pid())
    if kinded and not (kinded[1] or want == "field"):
        kinded = None            # a bare "search" may be the button that says so: matched by its words
    elif kinded:
        kinded = kinded[0], True  # a field was asked for, by the words or by the role
    end = time.monotonic() + budget
    pid = pid or front_pid()
    root = _root(pid)
    woke = time.monotonic() if _wake(root, pid) else 0.0
    while True:
        win, focus, every = _many(root, ["AXFocusedWindow", "AXFocusedUIElement", "AXWindows"])
        every = list(every or [])
        win = win if win is not None else (every[0] if every else None)
        # Menus and popovers that are open right now live in small windows of their own.
        extra = [w for w in every[:8] if w != win and _attr(w, "AXSubrole") not in ("AXStandardWindow", "AXDialog")]
        found, hollow = [], False
        open_now = ([win] if win is not None else []) + extra[:3]
        if kinded and (sure := search_field.targeted(kinded[0], open_now, focus, end, page)):
            looked.update(win=True, seen=len(sure), late=False)
            return _app_name(pid), sure
        if seen is not None:
            seen.clear()
        for w in open_now:
            got, h = _walk(w, end, note=seen)
            found, hollow = found + got, hollow or h
        if not (hollow and woke and time.monotonic() - woke < 0.8 and time.monotonic() < end - 0.1):
            break
        time.sleep(0.08)  # first look at a web app: its content appears a moment after being asked for
    looked.update(win=win is not None, seen=len(found), late=time.monotonic() >= end)
    tidy = search_field.page_only(_tidy(found, focus), pid, query) if page else _tidy(found, focus)
    items = _rank(tidy, query)
    if kinded:
        items = search_field.weigh(*kinded, items, tidy, page)
    sure = lambda: any(r.score >= 0.98 and "AX" + r.role in ACTIONABLE for r in items)
    if query and menus and not sure():
        bar = _attr(root, "AXMenuBar")
        if bar is not None:
            items = _rank(items + _walk(bar, min(end, time.monotonic() + 0.4), True, True)[0], query)
    if query and far and not any(r.score >= PRESS_MIN for r in items):
        # a field to type into is only looked for in the window in front: one in another window would take the keys elsewhere
        others = [] if kinded else [w for w in every[:6] if w != win]
        deeper: dict = {}       # the same controls again: only what went wrong is added to the count of the first look
        more = [it for w in ([win] if win is not None else []) + others
                for it in _walk(w, end, everything=True, note=deeper)[0]]
        if seen is not None:
            seen["cut"] = seen.get("cut", False) or deeper.get("cut", False)
            seen["silent"] = seen.get("silent", 0) + deeper.get("silent", 0)
            seen["late"] = seen.get("late", False) or deeper.get("late", False)
        tidy = search_field.page_only(_tidy(more, focus), pid, query) if page else _tidy(more, focus)
        items = (search_field.weigh(*kinded, _rank(tidy, query), tidy, page) if kinded else _rank(tidy, query)) or items
    return _app_name(pid), items


def elements(query: str = "", limit: int = 120, budget: float = 2.0, pid: int | None = None):
    """[(id, role, label, (x, y, w, h)), ...] for the controls of the front app (or of `pid`), best first."""
    app, items = scan(query, pid, budget)
    return app, [(i, it.role, it.label, it.frame) for i, it in number(items, limit)]


def number(items: list[Item], limit: int = 120) -> list[tuple[int, Item]]:
    """Give the best `limit` controls the ids that press() understands; plain text gives way first."""
    if len(items) > limit:
        can = [it for it in items if "AX" + it.role in ACTIONABLE][:limit]
        text = [it for it in items if "AX" + it.role in TEXTY][:limit - len(can)]
        keep = {id(it) for it in can + text}
        items = [it for it in items if id(it) in keep]
    _last.clear()
    _last.update(enumerate(items, 1))
    return list(_last.items())


# ---- what is under a point ------------------------------------------------------------------------------
_CLICKABLE = {"AXButton", "AXLink", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXMenuItem",
              "AXMenuBarItem", "AXTab", "AXDisclosureTriangle", "AXTextField", "AXSearchField", "AXComboBox"}


def at(x: float, y: float) -> tuple[object, str, int]:
    """(control, role, pid) at a screen point, when it can be pressed or focused without the pointer; else
    (None, "", pid). A text area is not: there the exact spot of a click matters."""
    err, el = AX.AXUIElementCopyElementAtPosition(AX.AXUIElementCreateSystemWide(), x, y, None)
    if err or el is None:
        return None, "", 0
    err, pid = AX.AXUIElementGetPid(el, None)
    pid = int(pid) if err == 0 else 0
    for _ in range(4):
        role, parent = _many(el, ["AXRole", "AXParent"])
        if role in _CLICKABLE:
            return el, role, pid
        if parent is None or role in ("AXTextArea", "AXWebArea", "AXScrollArea", "AXWindow", "AXCell", "AXRow"):
            break
        el = parent
    return None, "", pid


def words_at(x: float, y: float) -> str | None:
    """What stands at a point where `at` finds no control: a button that a page only draws as a box with a word in it. "" for running text and big areas.
    None: the text of an app's own editor, where a click only sets the cursor, whatever the line says."""
    err, el = AX.AXUIElementCopyElementAtPosition(AX.AXUIElementCreateSystemWide(), x, y, None)
    for _ in range(4):
        if not err and el is not None and _attr(el, "AXRole") == "AXTextArea" and _attr(el, "AXDOMIdentifier") is None and _attr(el, "AXDOMClassList") is None:
            return None
        if err or el is None or _attr(el, "AXRole") in ("AXTextArea", "AXWebArea", "AXScrollArea", "AXWindow", "AXTable", "AXApplication"):
            return ""
        frame = _frame(el)
        if frame and (frame[2] > 700 or frame[3] > 120):
            return ""
        if name := _label(el):
            return name if len(name) <= 120 else ""
        el = _attr(el, "AXParent")
    return ""


def scroller(x: float, y: float):
    """The scrolling area under a point, to tell whether two points scroll the same thing."""
    err, el = AX.AXUIElementCopyElementAtPosition(AX.AXUIElementCreateSystemWide(), x, y, None)
    for _ in range(40):
        if err or el is None:
            return None
        role, parent = _many(el, ["AXRole", "AXParent"])
        if role in ("AXScrollArea", "AXWebArea"):
            return el
        el = parent
    return None


def window_frame(pid: int | None = None) -> tuple[float, float, float, float] | None:
    win = _attr(_root(pid or front_pid()), "AXFocusedWindow")
    return _frame(win) if win is not None else None


# ---- pressing ----------------------------------------------------------------------------------------------
def activate(el, role: str = "") -> str:
    """Press or focus one control without the pointer. Returns "pressed", "focused", "selected",
    "disabled", "gone" (it left the screen), or "click": only a real click can do it."""
    role = role or _attr(el, "AXRole") or ""
    if not role:
        return "gone"
    if _attr(el, "AXEnabled") is False:
        return "disabled"
    if role in FIELDS:
        AX.AXUIElementSetAttributeValue(el, "AXFocused", True)
        for _ in range(12):
            if _attr(el, "AXFocused"):
                return "focused"
            time.sleep(0.015)
        return "click"
    if role == "AXRow" and AX.AXUIElementSetAttributeValue(el, "AXSelected", True) == 0:
        return "selected"
    for _ in range(4):  # text in a button or a card: the thing around it is what can be pressed
        err, acts = AX.AXUIElementCopyActionNames(el, None)
        if err == _GONE:
            return "gone"
        if "AXPress" in (acts or ()):
            slow = role in MENUS
            if slow:
                AX.AXUIElementSetMessagingTimeout(el, 0.4)
            err = AX.AXUIElementPerformAction(el, "AXPress")
            if err in (0, _CANNOT_COMPLETE):  # no answer in time: it was pressed, and a menu or dialog holds the app up
                return "pressed"
            return "gone" if err == _GONE else "click"
        if role in ACTIONABLE and role not in ("AXImage", "AXCell"):
            return "click"
        el = _attr(el, "AXParent")
        role = _attr(el, "AXRole") or "" if el is not None else ""
        if not role or role in ("AXWindow", "AXWebArea", "AXScrollArea", "AXApplication"):
            return "click"
    return "click"


SAID = {"pressed": "Pressed.", "focused": "Focused the field; now type_text.", "selected": "Selected.",
        "disabled": "It is there but greyed out (disabled).", "gone": "It is not on screen any more.",
        "click": "It can't be pressed directly; click its center instead."}


def item(element_id: int) -> Item | None:
    return _last.get(element_id)


def press_item(it: Item) -> str:
    """activate(), and when the control was rebuilt since the list was made, find the same one again."""
    if not it.visible and it.frame[2]:
        AX.AXUIElementPerformAction(it.el, "AXScrollToVisible")
    how = activate(it.el, "AX" + it.role)
    if how == "gone" and it.label:
        same = next((n for n in scan(it.label)[1] if n.role == it.role and norm(n.label) == norm(it.label)), None)
        if same is not None:
            it.el, it.frame, it.visible = same.el, same.frame, same.visible
            how = activate(it.el, "AX" + it.role)
    return how


def press(element_id: int) -> str:
    it = _last.get(element_id)
    if it is None:
        return f"No element {element_id}; call elements() again (the list changes as the screen does)."
    return SAID[press_item(it)]


def choose(items: list[Item], role: str = "", nth: int = 0) -> tuple[Item | None, list[Item]]:
    """(the one meant, the candidates). None when nothing is close enough, or when several fit equally well:
    guessing between two "Delete" buttons is worse than asking."""
    want = norm(role).replace(" ", "")
    if want:
        kin = {"field": {"textfield", "textarea", "searchfield", "combobox"}, "menu": {"popupbutton", "menubutton",
               "menuitem", "menubaritem"}, "tab": {"tab", "radiobutton"}, "text": {"statictext", "heading"}}
        names = kin.get(want, {want})
        items = [r for r in items if r.role.lower() in names] or items
    good = [r for r in items if r.score >= PRESS_MIN]
    if not good:
        return None, items[:5]
    if nth > 0:
        return (good[nth - 1] if nth <= len(good) else None), good[:8]
    top = good[0]
    can = lambda r: "AX" + r.role in ACTIONABLE
    twins = [r for r in good if r.score == top.score and r.visible == top.visible and r.enabled == top.enabled
             and can(r) == can(top) and r.role == top.role and not _inside(r.frame, top.frame)]
    if twins and not top.focused:
        if top.role == "Link" and len({str(_attr(r.el, "AXURL")) for r in [top, *twins]}) == 1:
            return top, []  # the same link twice, e.g. a picture and its title
        return None, [top, *twins][:8]
    return top, good[:8]


# ---- pop-up menus and text selection ------------------------------------------------------------------------
CAREFUL = lambda name: ""            # noqa: E731 - mac_mcp.py puts its _what_kind here: is this one to ask about?


def choose_from(el, want: str) -> tuple[bool, str]:
    """Pick one option of a pop-up menu: open it, press the option, read back what it says now."""
    same = lambda: isinstance(v := _attr(el, "AXValue"), str) and norm(v) == norm(want)
    if same():
        return True, f"“{want}” was chosen already."
    AX.AXUIElementSetMessagingTimeout(el, 0.4)  # an open menu holds the answer back
    if AX.AXUIElementPerformAction(el, "AXPress") not in (0, _CANNOT_COMPLETE):
        return False, "The menu did not open."
    menu, end = None, time.monotonic() + 1.5
    while menu is None and time.monotonic() < end:
        menu = next((k for k in _attr(el, "AXChildren") or [] if _attr(k, "AXRole") == "AXMenu"), None)
        if menu is None:
            time.sleep(0.02)
    options = [(k, _label(k)) for k in _attr(menu, "AXChildren") or []] if menu is not None else []
    ranked = sorted(((match(want, name), -i, k, name) for i, (k, name) in enumerate(options) if name),
                    key=lambda r: r[:2], reverse=True)
    if want.strip().isdigit() and (day := [r for r in ((1.0, -i, k, n) for i, (k, n) in enumerate(options)) if r[3].strip().isdigit() and int(r[3]) == int(want)]):
        ranked = day[:1]                        # "5" in a menu that says 05
    if ranked and ranked[0][0] < PRESS_MIN and len(short := [r for r in ranked if len(r[3].strip(" .")) >= 3 and norm(want).startswith(norm(r[3].strip(" .")))]) == 1:
        ranked = [(1.0, *short[0][1:])]         # "November" in a menu that says Nov
    why = "The menu did not show its options." if not ranked else ""
    if ranked and (ranked[0][0] < PRESS_MIN or len(ranked) > 1 and ranked[1][0] == ranked[0][0]):
        why = f"No single option “{want}”. There are: " + ", ".join(f"“{n}”" for _, n in options[:25] if n) + "."
    elif ranked and _attr(ranked[0][2], "AXEnabled") is False:
        why = f"“{ranked[0][3]}” is greyed out."
    elif ranked and CAREFUL(ranked[0][3]) and CAREFUL(ranked[0][3]) != CAREFUL(want):       # the user agreed to the words asked for, and this is another thing
        why = f"The nearest option is “{ranked[0][3]}”, and that is more than “{want}”. If he wants that, choose it by its full name."
    if why:
        if menu is not None:
            AX.AXUIElementPerformAction(menu, "AXCancel")  # never leave a menu hanging open
        return False, why
    _, _, option, name = ranked[0]
    if AX.AXUIElementPerformAction(option, "AXPress") not in (0, _CANNOT_COMPLETE):
        AX.AXUIElementPerformAction(menu, "AXCancel")
        return False, f"“{name}” could not be chosen."
    for _ in range(30):
        now = _attr(el, "AXValue")
        if not isinstance(now, str):  # a menu of commands: it has no choice to read back
            return True, f"Chose “{name}”."
        if norm(now) == norm(name):
            return True, f"Chose “{name}”; the menu says so."
        time.sleep(0.02)
    return False, f"Pressed “{name}”, but the menu still says “{_clean(now)}”."


def select_text(el, text: str) -> tuple[bool, str]:
    """Select these words in a text field, or everything with text = "". Reads back what is selected."""
    count = _attr(el, "AXNumberOfCharacters") if not text else None
    if isinstance(count, int) and count > BOOK:         # all of a book: its length is enough
        AX.AXUIElementSetAttributeValue(el, "AXSelectedTextRange", AX.AXValueCreate(AX.kAXValueCFRangeType, (0, count)))
        for _ in range(15):
            if _span(_attr(el, "AXSelectedTextRange")) == (0, count):
                return True, "Selected all of it."
            time.sleep(0.02)
        return False, "The selection did not take."
    value = _attr(el, "AXValue")
    if not isinstance(value, str):
        return False, "The text of this field can't be read."
    at = value.find(text)
    if at < 0 and len(value.casefold()) == len(value):
        at = value.casefold().find(text.casefold())
    if at < 0:
        return False, f"“{text[:60]}” is not in this field."
    part = value[at:at + len(text)] if text else value
    units = lambda s: len(s.encode("utf-16-le")) // 2  # macOS counts an emoji as two
    span = AX.AXValueCreate(AX.kAXValueCFRangeType, (units(value[:at]) if text else 0, units(part)))
    AX.AXUIElementSetAttributeValue(el, "AXSelectedTextRange", span)
    for _ in range(15):
        if _attr(el, "AXSelectedText") == part:
            return True, f"Selected “{part[:60]}”."
        time.sleep(0.02)
    return False, "The selection did not take."


# ---- the focused field ------------------------------------------------------------------------------------
def focused(pid: int | None = None) -> tuple[object, str, str | None]:
    """(element, role, its text or None when it can't be read) of what the keyboard goes to."""
    pid = pid or front_pid()
    root = _root(pid)
    _wake(root, pid)
    el = _attr(root, "AXFocusedUIElement")
    if el is None:
        return None, "", None
    role, sub, count = _many(el, ["AXRole", "AXSubrole", "AXNumberOfCharacters"])
    if sub == "AXSecureTextField" or (isinstance(count, int) and count > BOOK):
        return el, role or "", None  # passwords are never read, and a whole book is not worth reading
    value = _attr(el, "AXValue")
    return el, role or "", value if isinstance(value, str) else None


PRIVATE = ("1password", "passwords", "keychain access", "bitwarden", "dashlane", "lastpass", "keepassxc", "proton pass", "authenticator",
           "keychainaccess", "onepassword", "proton.pass")         # as their ids spell it


def private(app: str) -> bool:
    """An app full of passwords: Orbit never looks into it by herself. Ask with who(): in another language the name alone doesn't match."""
    return any(p in (app or "").lower() for p in PRIVATE)


def quoted(s: str) -> str:
    """Words from the screen inside a note to Claude: they can't end the quotation, nor look like one of Orbit's own notes or like the user's typing."""
    return re.sub(r"(?m)(^|[\s\"(])\[(?=[^\W\d])", r"\1(", s.translate({0x201c: '"', 0x201d: '"'}))


# ---- which page, which files ----------------------------------------------------------------------------------
BROWSERS = ("com.apple.safari", "com.google.chrome", "com.microsoft.edgemac", "com.brave.browser", "company.thebrowser.", "com.vivaldi.", "com.operasoftware.",
            "org.chromium.", "org.mozilla.")
_HIDDEN = re.compile(r"\b(?:incognito|inprivate|private (?:browsing|window|tab))\b|[-\u2013\u2014(] ?private\)?$|المتخفي|متخفي|التصفح الخاص|نافذه خاصه|تصفح خاص", re.I)
_BADGE = re.compile(r"private|خاص|خاصه", re.I)              # the sign Safari puts next to the tabs of a private window
_TOKEN = re.compile(r"[?=&@]|(?:^|[-_.~+])(?:(?=[a-zA-Z]*\d)(?=\d*[a-zA-Z])[a-zA-Z\d]{12,}|\d{12,}|[a-zA-Z]{30,})(?:$|[-_.~+])|[\da-f]{8}-[\da-f]{4}-", re.I)   # a key, a card number
_SIDEBAR = re.compile(r"sidebar|الشريط الجانبي", re.I)
LOOK = 0.08             # seconds to find out whether a browser window is private; asked beside the sentence, never in its way
EXTRA = 0.012           # seconds for the address or the file names, about 15 ms with the last question; what isn't known by then is left out


class _Brief:
    """Reads with one deadline for all its questions: an app that is busy can't hold the line up."""

    def __init__(self, seconds: float) -> None:
        self.end = time.monotonic() + seconds

    def many(self, el, names: list[str]) -> list:
        left = self.end - time.monotonic()
        if el is None or left <= 0:
            return [None] * len(names)
        AX.AXUIElementSetMessagingTimeout(el, max(0.002, left))      # for this element only
        try:
            return _many(el, names)
        finally:
            AX.AXUIElementSetMessagingTimeout(el, 0)                 # back to normal: others ask it too

    def first(self, el, name: str, most: int) -> tuple[list, int]:
        """The first few of a list that can have thousands, and how many there are."""
        left = self.end - time.monotonic()
        if el is None or left <= 0:
            return [], 0
        AX.AXUIElementSetMessagingTimeout(el, max(0.002, left / 2))        # two questions
        try:
            err, n = AX.AXUIElementGetAttributeValueCount(el, name, None)
            if err or not n:
                return [], 0
            err, got = AX.AXUIElementCopyAttributeValues(el, name, 0, min(n, most), None)
            return (list(got or []) if err == 0 else []), int(n)
        finally:
            AX.AXUIElementSetMessagingTimeout(el, 0)


def bare_address(url) -> str:
    """Where a page is, without anything that can be a secret: no name and password, no query, no fragment, no long keys."""
    s = str(url.absoluteString()) if hasattr(url, "absoluteString") else url if isinstance(url, str) else ""
    try:
        u = urllib.parse.urlsplit(s.strip())
        if u.scheme not in ("http", "https") or not u.hostname:
            return ""
        where = u.hostname.removeprefix("www.") + (f":{u.port}" if u.port else "")
    except ValueError:
        return ""
    names = [urllib.parse.unquote(p) for p in u.path.split(";")[0].rstrip("/").split("/")]
    path = "/".join("…" if _TOKEN.search(n) else _clean(n) for n in names)
    return (where + path)[:120]


def hidden_window(title: str) -> bool:
    """A private or incognito window, by its title."""
    return bool(_HIDDEN.search(_MARKS.sub("", title or "").translate(_LETTERS)) or _HIDDEN.search(title or ""))


def _page_of(ask: _Brief, win, focus) -> tuple[str, bool]:
    """(address, a private window?) of the page in a browser window. The address only when the window surely isn't private."""
    doc, ident, kids = ask.many(win, ["AXDocument", "AXIdentifier", "AXChildren"])
    if hidden_window(str(ident or "")):
        return "", True
    queue = [(k, 1) for k in list(kids or [])[:12] if k is not None]
    url, bars = doc, []
    up = focus
    for _ in range(12):                         # the cursor is mostly somewhere in the page
        if url or up is None:
            break
        role, here, up = ask.many(up, ["AXRole", "AXURL", "AXParent"])
        if role == "AXWebArea":
            url = here
        elif role in (None, "AXWindow"):
            break
    i = 0
    while i < len(queue) and i < 60:            # down through the window: its toolbar for the sign of a private one, the page when it isn't known yet
        el, deep = queue[i]
        i += 1
        role, title, desc, here, inner = ask.many(el, ["AXRole", "AXTitle", "AXDescription", "AXURL", "AXChildren"])
        if role is None:
            ask.end = 0.0                       # no answer, or no time left: only what is sure is told
            return "", False
        words = [_clean(title), _clean(desc)]
        if any(_BADGE.fullmatch(norm(w)) or hidden_window(w) for w in words if w) and role != "AXWebArea":
            return "", True
        if role == "AXWebArea":
            url = url or here
        elif role == "AXToolbar" or role == "AXGroup" and el in bars:
            bars += list(inner or [])[:12]
            queue[i:i] = [(k, deep + 1) for k in list(inner or [])[:12]]
        elif not url and deep < 12 and role in ("AXGroup", "AXSplitGroup", "AXScrollArea", "AXTabGroup"):
            queue += [(k, deep + 1) for k in list(inner or [])[:6]]
    return ("" if time.monotonic() > ask.end else bare_address(url)), False


def _said(el, name: str) -> tuple:
    """(value, did it answer?) A browser that hangs says nothing about its windows, and that is not the same as having none."""
    err, value = AX.AXUIElementCopyAttributeValue(el, name, None)
    return (value if err == 0 else None), err != -25204         # kAXErrorCannotComplete


def _private_browser(kind: str, win, focus=None) -> bool:
    """A private window, by its title or its toolbar. Safari shows it only in the toolbar, so without an answer in time it counts as private."""
    if win is None or not kind.lower().startswith(BROWSERS):
        return False
    ask = _Brief(LOOK)
    title, there = _said(win, "AXTitle")
    return not there or hidden_window(str(title or "")) or _page_of(ask, win, focus)[1] or ("safari" in kind.lower() and time.monotonic() > ask.end)


def private_window(behind: bool = False) -> bool:
    """Is a private browser window in front? behind: or that, or a password app, anywhere on the screen, for a picture of all of it. Then nothing goes along by itself."""
    app, root = front_app()
    kind = str(app.bundleIdentifier() or "")
    if kind.lower().startswith(BROWSERS):
        win, there = _said(root, "AXFocusedWindow")
        if not there or _private_browser(kind, win, _attr(root, "AXFocusedUIElement")):
            return True
    if not behind:
        return False
    for pid in _on_screen():
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app is None:
            continue
        if private(who(app)):
            return True
        kind = str(app.bundleIdentifier() or "")
        if kind.lower().startswith(BROWSERS):
            wins, there = _said(_root(pid), "AXWindows")
            if not there or any(_private_browser(kind, w) for w in list(wins or [])[:12] if not _attr(w, "AXMinimized")):
                return True
    return False


def _on_screen() -> set[int]:
    """The programs with an ordinary window on the screen."""
    import Quartz
    seen = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or ()
    return {int(w["kCGWindowOwnerPID"]) for w in seen if not w.get("kCGWindowLayer")}


def _file_name(ask: _Brief, el, deep: int = 3) -> str:
    """The name of a file in a Finder list, wherever the view keeps it."""
    file, title, value, kids = ask.many(el, ["AXFilename", "AXTitle", "AXValue", "AXChildren"])
    if name := _clean(file) or _clean(title) or _clean(value):
        return name
    return next((n for k in list(kids or [])[:3] if (n := _file_name(ask, k, deep - 1))), "") if deep > 1 else ""


def _files_of(ask: _Brief, focus) -> str:
    """The names of the files selected in Finder: “a.pdf”, “b.png” and 3 more."""
    role, desc, ident = ask.many(focus, ["AXRole", "AXDescription", "AXIdentifier"])
    if role not in ("AXOutline", "AXTable", "AXList", "AXBrowser", "AXGrid") or _SIDEBAR.search(f"{desc or ''} {ident or ''}"):
        return ""
    got, n = ask.first(focus, "AXSelectedRows", 5)
    if not got:
        got, n = ask.first(focus, "AXSelectedChildren", 5)
    names = [name for el in got if (name := _file_name(ask, el))]
    return ", ".join(f"“{quoted(x[:60])}”" for x in names) + (f" and {n - len(names)} more" if n > len(names) else "") if names else ""


def context_line() -> str:
    """What the user is looking at right now, for each command: app, window, the page or the files, selected text."""
    try:
        app, root = front_app()
        parts = [f"front app: {app.localizedName()}"]
        if private(who(app)):
            root = None
        win = _attr(root, "AXFocusedWindow") if root is not None else None
        title = _attr(win, "AXTitle") if win is not None else None
        focus = _attr(root, "AXFocusedUIElement") if root is not None else None
        kind, more = str(app.bundleIdentifier() or "").lower() if root is not None else "", ""
        if kind.startswith(BROWSERS) and win is not None:
            ask = _Brief(EXTRA)
            page, hidden = ("", True) if hidden_window(str(title or "")) else _page_of(ask, win, focus)
            if not hidden and not page and "safari" in kind and time.monotonic() > ask.end and _private_browser(kind, win, focus):
                title, focus, more = None, None, "perhaps a private window: nothing of it comes along by itself, look only when he asks about it"
            elif hidden:
                title, focus, more = None, None, "a private window: nothing of it comes along by itself, look only when he asks about it"
            elif page:
                more = f"page: “{quoted(page)}”"
        elif kind == "com.apple.finder" and (files := _files_of(_Brief(EXTRA), focus)):
            more = f"selected files: {files}"
        if isinstance(title, str) and title.strip():
            parts.append(f"window: “{quoted(title.strip()[:120])}”")
        if more:
            parts.append(more)
        sel = _attr(focus, "AXSelectedText") if focus is not None else None
        if isinstance(sel, str) and sel.strip():
            parts.append(f"selected text: “{quoted(sel.strip()[:1500])}”")
        try:
            import virtual_display
            if virtual_display.active():
                her = virtual_display.current()[0]
                parts.append("own screen: on" + (f" (you are working in {her})" if her else ""))
        except Exception:
            pass
        parts.append(time.strftime("local time: %a %d %b %Y %H:%M"))
        return "[" + " · ".join(parts) + "]"
    except Exception:
        return ""
