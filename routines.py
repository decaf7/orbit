"""Things Dev taught her once and she repeats without any AI call.

A routine is a name, a few ways to say it (both languages) and steps in order. match() is strict on
purpose: doing the wrong routine is worse than asking, so anything left over in the sentence, a
question or a "don't" means None. Steps that send, buy, delete or post cannot be saved at all: the
list below says what is allowed, and everything else is refused.

Several processes use the same file (main.py, her tools), so every change happens under a lock.
"""
from __future__ import annotations

import contextlib
import copy
import difflib
import fcntl
import json
import os
import queue
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import urlsplit

from actions import Result, Step, norm

FOLDER = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "routines"
MOST, MOST_STEPS, MOST_WAYS = 100, 30, 10
STEP_LIMIT = 20.0        # no step may keep a routine hanging longer than this
LATE = 15 * 60           # a routine for 8:00 still starts at 8:14 (the Mac was asleep), not at noon


def log(msg: str) -> None:
    print(f"·  [routines] {msg}", flush=True)


class Refused(ValueError):
    """Why something can't be done, in both languages."""

    def __init__(self, en: str, ar: str):
        super().__init__(en)
        self.ar = ar

    def text(self, lang: str = "en") -> str:
        return self.ar if lang == "ar" else str(self)


# ---- a small private file that several processes may change ----------------------------------------
class JsonFile:
    def __init__(self, path: Path, empty: Any):
        self.path, self.empty, self._seen = Path(path), empty, (None, None)

    def _stamp(self):
        try:
            s = self.path.stat()
            return s.st_mtime_ns, s.st_ino, s.st_size
        except OSError:
            return None

    def read(self, strict: bool = False) -> Any:
        """What is in the file. Treat it as read-only: it is cached until the file changes."""
        stamp = self._stamp()
        if stamp is None:
            return copy.deepcopy(self.empty)
        if stamp != self._seen[0]:
            try:
                data = json.loads(self.path.read_text())
                if type(data) is not type(self.empty):
                    raise ValueError(f"expected {type(self.empty).__name__}")
            except (OSError, ValueError) as e:
                log(f"can't read {self.path.name}: {e}")
                if strict and isinstance(e, OSError):  # saving now would write an empty list over a good one
                    raise Refused("I can't read my own list right now.", "ما أقدر أقرأ قائمتي الحين.") from e
                if isinstance(e, ValueError):  # keep the damaged file for repair instead of writing over it
                    with contextlib.suppress(OSError):
                        os.replace(self.path, self.path.with_suffix(f".broken-{int(time.time())}"))
                return copy.deepcopy(self.empty)
            self._seen = (stamp, data)
        return self._seen[1]

    @contextlib.contextmanager
    def change(self) -> Iterator[Any]:
        """Change the data in place; it is saved in one move when the block ends without an error."""
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(self.path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            end = time.monotonic() + 2.0
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > end:
                        raise Refused("My list is busy, try that again.", "القائمة مشغولة، جرب مرة ثانية.") from None
                    time.sleep(0.01)
            data = copy.deepcopy(self.read(strict=True))
            yield data
            tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.{threading.get_ident()}")
            try:
                with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                    json.dump(data, f, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            except BaseException:               # a full disk: every process and thread would leave its own half file behind
                tmp.unlink(missing_ok=True)
                raise
        finally:
            os.close(fd)


# ---- what a routine may do -------------------------------------------------------------------------
_ONE_OF = {  # op -> (argument, the values it may have)
    "window": ("op", {"focus", "close", "minimize", "restore", "fullscreen", "exit_fullscreen", "maximize", "left",
                      "right", "top", "bottom", "center", "next_display", "move"}),
    "tab": ("act", {"new", "close", "reopen", "next", "previous", "last", "go"}),
    "page": ("act", {"back", "forward", "reload"}),
    "scroll": ("dir", {"up", "down"}),
    "zoom": ("dir", {"in", "out", "reset"}),
    "edit": ("what", {"copy", "select_all", "save", "find", "undo", "redo"}),  # no paste: nobody knows what is in it
    "media": ("act", {"play", "pause", "next", "previous"}),
    "appearance": ("mode", {"dark", "light", "toggle"}),
}
_ANY_OF = {"open": ("name", "url", "path"), "volume": ("to", "by", "mute"), "brightness": ("to", "by"),
           "hide": (), "quit": (), "screenshot": (), "lock": (), "press": ("keys",), "say": ("text",),
           "wait": ("seconds", "app", "text"), "play": ("playlist", "uri"),
           "push": ("name",), "write": ("text",)}       # a control and a field by their names, as he showed them (watch_me.py)
# A control with one of these words on it stays his to press.
_HIS = re.compile(r"(?i)\b(?:send|reply|post|publish|tweet|share|submit|buy|pay|order|checkout|check out|purchase|subscribe|unsubscribe|donate|transfer|delete|remove|"
                  r"erase|trash|discard|empty|reset|confirm|apply now|hand in|turn in|finish|log ?out|sign ?out|call|accept|agree|install|allow|erase)\b"
                  r"|ارسال|إرسال|أرسل|ارسل|نشر|انشر|شراء|اشتر|ادفع|دفع|طلب|تأكيد|حذف|احذف|مسح|إزالة|تسليم|خروج|اتصال|اتصل|موافق|تثبيت|سماح|مشاركة|تحويل|اشتراك")
# By name she asks about more of them (by_name.CAREFUL). Those count here too, but for the few that undo nothing and that he may well want in a routine.
_FINE = {"start", "record", "clear", "answer", "end", "quit", "restart", "format", "like", "love", "react", "heart", "upvote", "downvote", "rate", "follow", "unfollow", "place", "tip", "shut", "leave", "book", "join", "apply", "report",
         "اعجاب", "اعجبني", "لايك", "رد", "انضم", "تسجيل", "انهاء", "مغادره"}
_BOOKS = re.compile(r"(?i)\bplace (?:my |your |the |an? )?(?:bid|order|bet)\b|^\W*book\b(?=\W*$| (?:now|it|this|a|an|the|my|your|flight|room|ticket|table|appointment)\b)|\bleave (?:group|chat|channel|server|team|page)\b|\breport (?:abuse|spam|junk|user|post|message|account)\b")


def his_to_press(name: str) -> bool:
    """A button that sends, buys, deletes, agrees or ends something: a routine never presses it for him."""
    import ax_tree
    import by_name
    plain = ax_tree.norm(name)
    return bool(_HIS.search(name) or _HIS.search(plain) or _BOOKS.search(name) or any(m[0].lower() not in _FINE for m in by_name.CAREFUL.finditer(plain)))


# Return and space press whatever button has the focus, and these chords send, delete or paste.
_ACTING_KEYS = {"return", "enter", "space", "delete", "backspace", "forwarddelete"}
_ACTING_CHORDS = {"cmd+shift+d", "cmd+d", "cmd+v", "cmd+shift+v", "ctrl+d"}
_ACTING_LINKS = {"send", "buy", "buynow", "checkout", "pay", "payment", "purchase", "order", "delete", "remove",
                 "unsubscribe", "logout", "publish"}
_RUNS = {".command", ".sh", ".zsh", ".tool", ".workflow", ".scpt", ".scptd", ".applescript", ".app", ".pkg", ".py",
         ".terminal", ".jar", ".shortcut", ".action", ".mobileconfig"}


def _risky(what: str) -> Refused:
    return Refused(f"I can't put that in a routine: {what}. Sending, buying, deleting and posting only happen when you "
                   "ask for them right then.", f"ما أقدر أحط هذا في روتين: {what}. الإرسال والشراء والحذف والنشر بس لما "
                   "تطلبها بنفسك وقتها.")


def clean(step: Any) -> dict:
    """One step as {"op", "args"}, checked now so that it can't fail for a silly reason later."""
    if isinstance(step, Step):
        step = asdict(step)
    if not isinstance(step, dict) or not isinstance(step.get("op"), str):
        raise Refused(f"That step isn't clear: {str(step)[:80]}", "هالخطوة مو واضحة.")
    op = step["op"]
    args = step["args"] if isinstance(step.get("args"), dict) else {k: v for k, v in step.items() if k not in ("op", "args")}
    args = {k: v for k, v in args.items() if k != "lang" and v not in (None, "")}
    if op in _ONE_OF:
        key, values = _ONE_OF[op]
        if op == "window" and "how" in args:  # "op" twice in one flat step would be impossible to write
            args["op"] = args.pop("how")
        if args.get(key) not in values:
            raise Refused(f"{op} needs {key}: one of {', '.join(sorted(values))}.", f"خطوة {op} ناقصها {key}.")
        if op == "tab" and args["act"] == "go" and not str(args.get("n", "")).isdigit():
            raise Refused("Which tab number?", "أي رقم تبويب؟")
    elif op in _ANY_OF:
        if _ANY_OF[op] and not any(k in args for k in _ANY_OF[op]):
            raise Refused(f"{op} needs {' or '.join(_ANY_OF[op])}.", f"خطوة {op} ناقصها تفاصيل.")
    else:
        raise _risky(op)
    if op == "press":
        parts = [p.strip().lower().replace("super", "cmd").replace("command", "cmd") for p in str(args["keys"]).split("+")]
        chord = "+".join(sorted(parts[:-1])) + "+" + parts[-1]
        if parts[-1] in _ACTING_KEYS or chord in _ACTING_CHORDS:
            raise _risky(f"pressing {args['keys']}")
    if op == "push" and (not str(args["name"]).strip() or his_to_press(str(args["name"]))):
        raise _risky(f"pressing “{args['name']}”")
    if op == "write":
        from memory import is_secret
        args["text"] = str(args["text"])
        if is_secret(args["text"]) or re.search(r"(?i)password|passcode|pin\b|cvv|card number|كلمة (?:السر|المرور)|رمز", str(args.get("field", ""))):
            raise _risky("a password or a code")
        if len(args["text"]) > 600 or re.search(r"[\r\n]", args["text"]):      # in a chat a new line would send it
            raise _risky("writing several lines or a very long text")
    if url := args.get("url") if op == "open" else None:
        # "mailto:x" has a scheme of its own; "localhost:3000" does not
        u = urlsplit(str(url) if re.match(r"[a-zA-Z][\w+.-]*:(?!\d)", str(url)) else f"https://{url}")
        if u.scheme not in ("http", "https") or not u.hostname:
            raise _risky(f"opening {u.scheme} links")
        if bad := _ACTING_LINKS & {w.lower() for w in re.split(r"[/=&?]", u.path + "?" + u.query)}:
            raise _risky(f"a {bad.pop()} link")
        args["url"] = u.geturl()
    if path := args.get("path") if op == "open" else None:
        p = Path(str(path)).expanduser()
        if not p.exists():
            raise Refused(f"There is no {p.name} there.", f"ما فيه {p.name} هناك.")
        if p.suffix.lower() in _RUNS or (p.is_file() and not p.suffix and os.access(p, os.X_OK)):
            raise _risky(f"running {p.name}")
        args["path"] = str(p)
    if op == "play" and not str(args.get("uri", "spotify:")).startswith("spotify:"):
        raise Refused("That isn't a Spotify link.", "هذا مو رابط سبوتيفاي.")
    if op == "wait":
        args["seconds"] = max(0.1, min(float(args.get("seconds", 15)), 60.0))
    return {"op": op, "args": args}


def in_words(step: dict, lang: str = "en") -> str:
    """A step the way she would list it."""
    op, a, ar = step["op"], step["args"], lang == "ar"
    what = str(a.get("name") or a.get("app") or a.get("playlist") or a.get("path", "").rsplit("/", 1)[-1]
               or a.get("url") or a.get("uri") or "")
    detail = str(a.get("op") or a.get("act") or a.get("dir") or a.get("what") or a.get("mode") or a.get("keys") or "")
    if op == "say":
        return f"أقول «{a['text']}»" if ar else f"say “{a['text']}”"
    if op == "push":
        return f"أضغط «{a['name']}»" if ar else f"press “{a['name']}”"
    if op == "write":
        where = a.get("field")
        return (f"أكتب «{a['text'][:60]}»" + (f" في {where}" if where else "")) if ar else f"write “{a['text'][:60]}”" + (f" in {where}" if where else "")
    if op == "wait":
        until = what or a.get("text")
        if ar:
            return f"أنتظر {until}" if until else f"أنتظر {a['seconds']:g} ثواني"
        return f"wait for {until}" if until else f"wait {a['seconds']:g} s"
    if op in ("volume", "brightness"):
        level = a.get("to", f"{a['by']:+}" if "by" in a else ("off" if a.get("mute") else "on"))
        name = {"volume": "الصوت", "brightness": "الإضاءة"}[op] if ar else op
        return f"{name} {level}"
    verb = {"open": "أفتح", "play": "أشغل", "quit": "أسكر", "hide": "أخفي", "window": "نافذة", "tab": "تبويب",
            "page": "صفحة", "scroll": "أنزل الصفحة", "zoom": "تكبير", "press": "أضغط", "edit": "تحرير", "media": "التشغيل",
            "screenshot": "أصور الشاشة", "lock": "أقفل الشاشة", "appearance": "المظهر"}[op] if ar else op
    return " ".join(x for x in (verb, what, detail.replace("_", " ")) if x)


# ---- understanding which one he means ----------------------------------------------------------------
_POLITE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|so|and|now|please|orbit|can you|could you|would you|will you|i want you to|lets|let us|"
    r"يا|هي|اوربت|طيب|لو سمحت|لو سمحتي|من فضلك|ممكن|الله يعافيك|تكفين|الحين|ابيك|ابغاك)\s+)+"
    r"|(?:\s+(?:please|now|orbit|for me|thanks|thank you|يا اوربت|اوربت|لو سمحت|لو سمحتي|من فضلك|الله يعافيك|تكفين|الحين))+$")
_RUN = re.compile(r"(?:do|run|start|begin|launch|play)(?: (?:my|the|our))? (?P<x>.+)"
                  r"|(?:سو|سوي|شغل|شغلي|ابدا|ابدي|نفذ|نفذي|طبق|طبقي)(?: لي| لنا)? (?P<y>.+)")
_NOUN = re.compile(r"(?P<x>.+?) (?P<n>routine|thing|things|stuff|setup)"
                   r"|(?P<m>روتين|شغله|اشياء|طقوس) (?P<y>.+?)(?: (?:حقي|حقتي|حقت|تبعي|المعتاد|المعتاده))?")
# Said a hundred times a day, or already the way to stop her: never the name of a routine.
_TAKEN = {"yes", "no", "ok", "okay", "stop", "wait", "continue", "skip", "start", "wake up", "pause", "orbit", "hey",
          "hello", "hi", "thanks", "thank you", "cancel", "back", "next", "again", "sleep", "never mind", "what", "why",
          "نعم", "لا", "ايه", "تمام", "طيب", "وقف", "قف", "اسكت", "اسكتي", "كمل", "كملي", "شكرا", "هلا", "اوربت", "خلاص",
          "الغ", "استني", "انتظر", "رجع", "وش", "ليش", "السلام عليكم", "صح"}


def words(text: str) -> str:
    """The sentence as bare words: no punctuation, one spelling, Arabic words without their ال."""
    out = re.findall(r"\w+", norm(text).replace("'", ""))
    return " ".join(w[2:] if w.startswith("ال") and len(w) > 4 else w for w in out)


def _plain(text: str) -> str:
    s = " ".join(re.findall(r"\w+", norm(text).replace("'", "")))
    while (t := _POLITE.sub("", s).strip()) != s and t:
        s = t
    return s


def _core(key: str) -> str:
    """"good morning" and "morning mode" are both his morning thing, once he clearly asks for a routine."""
    return " ".join(w for w in key.split() if w not in ("good", "my", "the", "mode", "time", "خير", "وقت", "وضع")) or key


def _ways(text: str) -> list[tuple[str, bool]]:
    """What he may have called it: (words, did he clearly ask to run something?)."""
    whole = _plain(text)
    out = [(words(text), False), (words(whole), False)]
    m = _RUN.fullmatch(whole)
    ran = (m["x"] or m["y"]) if m else ""
    for part, asked in ((ran, True), (whole, False)):
        if n := _NOUN.fullmatch(part):
            sure = asked or (n["n"] or n["m"]) in ("routine", "روتين")
            out.append((words(n["x"] or n["y"]).removeprefix("my "), sure))
    if ran:
        out.append((words(ran), True))
    return out


def _near(a: str, b: str) -> bool:
    """The same words, one of them misheard a little. Short words and numbers must be exact: on/off, 1/2."""
    x, y = a.split(), b.split()
    if len(x) != len(y):
        return False
    off = [(p, q) for p, q in zip(x, y) if p != q]
    return len(off) == 1 and all(min(len(p), len(q)) >= 5 and p[0] == q[0] and not (p + q).isdigit()
                                 and difflib.SequenceMatcher(None, p, q).ratio() >= 0.88 for p, q in off)


@dataclass
class Routine:
    name: str
    say: list[str]
    steps: list[dict]
    at: str = ""                                    # "HH:MM" = starts by itself
    days: list[int] = field(default_factory=list)   # 0 = Monday; empty = every day
    lang: str = "en"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    made: float = field(default_factory=time.time)
    ran: float = 0.0
    auto: str = ""                                  # the last day it started by itself

    def line(self, lang: str = "en") -> str:
        when = ""
        if self.at:
            names = ["الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد".split(), "Mon Tue Wed Thu Fri Sat Sun".split()][lang != "ar"]
            when = f" ({' '.join(names[d] for d in self.days) + ' ' if self.days else ''}{self.at})"
        ways = " / ".join(f"“{s}”" for s in self.say)
        return f"{self.name}{when}: {ways} → " + ("، " if lang == "ar" else ", ").join(in_words(s, lang) for s in self.steps)


_DAYS = {w: i for i, group in enumerate((
    "mon monday اثنين", "tue tuesday ثلاثاء ثلاثا", "wed wednesday اربعاء اربعا", "thu thursday خميس",
    "fri friday جمعه", "sat saturday سبت", "sun sunday احد")) for w in group.split()}


def days_of(value: Any) -> list[int]:
    """[0..6], "sun, mon", "weekdays" (Sunday to Thursday, as in Saudi Arabia), "weekend", "every day"."""
    if isinstance(value, (list, tuple)):
        value = " ".join(str(v) for v in value)
    got: set[int] = set()
    for w in re.findall(r"\w+", norm(str(value or ""))):
        w = w.removeprefix("ال")
        if w in ("weekday", "weekdays", "workdays", "دوام"):
            got |= {6, 0, 1, 2, 3}
        elif w in ("weekend", "weekends", "ويكند"):
            got |= {4, 5}
        elif w.isdigit() and int(w) < 7:
            got.add(int(w))
        elif w in _DAYS or w.rstrip("s") in _DAYS:
            got.add(_DAYS.get(w, _DAYS.get(w.rstrip("s"), 0)))
        elif w not in ("every", "day", "daily", "all", "and", "on", "كل", "يوم", "يوميا"):
            raise Refused(f"I don't know the day “{w}”.", f"ما أعرف يوم «{w}».")
    return sorted(got) if len(got) < 7 else []


def clock(at: str) -> str:
    """"7:30 pm", "19:30", "8" -> "HH:MM"; "" stays ""."""
    s = norm(at)
    if not s:
        return ""
    m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.|ص|م)?", s)
    h, mi = (int(m[1]), int(m[2] or 0)) if m else (99, 0)
    if m and m[3]:
        h = h % 12 + (12 if m[3][0] in "pم" else 0) if h <= 12 else 99
    if h > 23 or mi > 59:
        raise Refused(f"“{at}” isn't a time I understand; say it like 19:30.", f"ما فهمت الوقت «{at}»، قله مثل 19:30.")
    return f"{h:02d}:{mi:02d}"


def _load(raw: Any) -> Routine | None:
    """A saved entry; one that is damaged, or was written by a newer version, must not break the others."""
    try:
        return Routine(**{k: copy.deepcopy(v) for k, v in raw.items() if k in Routine.__dataclass_fields__})
    except (TypeError, AttributeError) as e:
        log(f"skipped a damaged entry: {e}")
        return None


def _today(at: str) -> str:
    """Today's date when `at` has already passed: a routine set at 8:05 for 8:00 starts tomorrow, not now."""
    return time.strftime("%Y-%m-%d") if at and at <= time.strftime("%H:%M") else ""


# ---- the list ------------------------------------------------------------------------------------------
class Routines:
    def __init__(self, folder: Path = FOLDER):
        self.folder = Path(folder)
        self._all = JsonFile(self.folder / "routines.json", [])
        self._trash = JsonFile(self.folder / "trash.json", [])
        self.stop_file = self.folder / "stop"

    def list(self) -> list[Routine]:
        return [r for r in map(_load, self._all.read()) if r]

    def match(self, text: str, lang: str = "en") -> Routine | None:
        """The one routine this sentence asks for, or None. Both languages always count, whatever `lang` says."""
        if not text or len(text) > 200:
            return None
        ways, everyone = _ways(text), self.list()
        for same in (str.__eq__, _near):
            hits = {r.id: r for r in everyone for said, asked in ways if said
                    for key in (*r.say, *([r.name] if asked else ()))
                    if same(said, words(key)) or asked and same(_core(said), _core(words(key)))}
            if hits:
                return next(iter(hits.values())) if len(hits) == 1 else None
        return None

    def get(self, name: str) -> Routine:
        """The routine with this name, id or way of saying it."""
        everyone, key = self.list(), words(name)
        for r in everyone:
            if name.strip() == r.id or key in (words(r.name), *map(words, r.say)):
                return r
        if got := self.match(name) or self.match(f"do my {name}"):
            return got
        have = ", ".join(r.name for r in everyone)
        raise Refused(f"I don't have a routine called {name}." + (f" I have: {have}." if have else ""),
                      f"ما عندي روتين اسمه {name}." + (f" عندي: {have}." if have else ""))

    @staticmethod
    def _checked(r: Routine, others: list[Routine]) -> Routine:
        r.name = " ".join(str(r.name).split())[:60]
        r.say = list(dict.fromkeys(" ".join(str(s).split())[:80] for s in r.say if str(s).strip()))[:MOST_WAYS]
        if not words(r.name):
            raise Refused("It needs a name.", "لازم له اسم.")
        if not r.steps or len(r.steps) > MOST_STEPS:
            raise Refused(f"It needs 1 to {MOST_STEPS} steps.", f"لازم له من خطوة إلى {MOST_STEPS}.")
        r.steps, r.at, r.days = [clean(s) for s in r.steps], clock(r.at), days_of(r.days)
        for s in r.say:
            key = words(s)
            if len(key) < 3 or key in {words(t) for t in _TAKEN}:
                raise Refused(f"“{s}” is something you say all the time; pick other words.", f"«{s}» تنقال كثير، اختر كلام ثاني.")
        mine = {words(s) for s in (r.name, *r.say)}
        for o in others:
            if o.id != r.id and (both := mine & {words(s) for s in (o.name, *o.say)}):
                raise Refused(f"“{both.pop()}” already belongs to {o.name}.", f"«{o.name}» ينقال له كذا من قبل.")
        return r

    def _change(self, change: Callable[[list[Routine]], Routine]) -> Routine:
        with self._all.change() as raw:
            everyone = [r for r in map(_load, raw) if r]
            damaged = [x for x in raw if _load(x) is None]
            r = change(everyone)
            raw[:] = [asdict(x) for x in everyone] + damaged
        return r

    def add(self, name: str, say: list[str], steps: list, at: str = "", days: Any = (), lang: str = "en") -> Routine:
        def put(everyone):
            if len(everyone) >= MOST:
                raise Refused("That's a lot of routines already; delete one first.", "الروتينات كثيرة، احذف واحد أول.")
            r = self._checked(Routine(name, [*say] or [name], [*steps], at, days, lang), everyone)
            r.auto = _today(r.at)
            everyone.append(r)
            return r
        return self._change(put)

    def edit(self, name: str, /, **new: Any) -> Routine:
        """Change name, say, steps, at or days; what is not given stays."""
        rid = self.get(name).id

        def put(everyone):
            i = next((i for i, r in enumerate(everyone) if r.id == rid), None)
            if i is None:
                raise Refused(f"{name} is gone.", f"{name} انحذف.")
            r = copy.deepcopy(everyone[i])
            for k, v in new.items():
                if k not in ("name", "say", "steps", "at", "days"):
                    raise Refused(f"A routine has no {k}.", f"الروتين ما فيه {k}.")
                setattr(r, k, v)
            was, everyone[i] = everyone[i].at, self._checked(r, everyone)
            if r.at != was:
                r.auto = _today(r.at)
            return r
        return self._change(put)

    def rename(self, name: str, new: str) -> Routine:
        old = self.get(name)
        say = [new if words(s) == words(old.name) else s for s in old.say]
        return self.edit(old.id, name=new, say=say)

    def delete(self, name: str) -> Routine:
        gone = self.get(name)
        with self._trash.change() as t:  # into the trash first: a crash in between loses nothing
            t.append({**asdict(gone), "deleted": time.time()})
            del t[:-50]
        with self._all.change() as raw:
            raw[:] = [r for r in raw if r["id"] != gone.id]
        return gone

    def restore(self, name: str) -> Routine:
        old = next((r for r in reversed(self._trash.read()) if words(name) in (words(r["name"]), *map(words, r["say"]))), None)
        if old is None:
            raise Refused(f"{name} isn't in the trash.", f"{name} مو في المحذوفات.")
        back = self.add(old["name"], old["say"], old["steps"], old["at"], old["days"], old["lang"])
        with self._trash.change() as t:
            t[:] = [r for r in t if r["id"] != old["id"]]
        return back

    def due(self, now: float | None = None) -> list[Routine]:
        """Routines whose time has come. Each is handed out once a day, whoever asks."""
        t = time.localtime(now)
        today, minute = time.strftime("%Y-%m-%d", t), t.tm_hour * 60 + t.tm_min

        def is_due(at: str, days: list[int], auto: str) -> bool:
            if not at or auto == today or (days and t.tm_wday not in days):
                return False
            h, m = at.split(":")
            return 0 <= minute - int(h) * 60 - int(m) < LATE / 60
        if not any(is_due(r.at, r.days, r.auto) for r in self.list()):
            return []
        out = []
        with self._all.change() as raw:  # asked again under the lock, so two processes can't both start it
            for r in raw:
                if is_due(r["at"], r["days"], r["auto"]):
                    r["auto"] = today
                    out.append(Routine(**copy.deepcopy(r)))
        return out

    def start(self, which: Routine | str, lang: str = "", **kw: Any) -> "Run":
        r = which if isinstance(which, Routine) else self.get(which)
        with contextlib.suppress(Refused), self._all.change() as raw:
            for x in raw:
                if x["id"] == r.id:
                    x["ran"] = time.time()
        return Run(r, lang or r.lang, self.stop_file, **kw)

    def stop_all(self) -> None:
        """Stop every running routine, also one that another process started."""
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.stop_file.write_text(str(time.time()))


# ---- doing it --------------------------------------------------------------------------------------------
_busy = threading.Lock()  # two routines at once would fight over the same windows


@dataclass
class Outcome:
    status: str                                     # "done" | "failed" | "cancelled"
    done: int
    total: int
    say: str = ""                                   # why it stopped, in his language; "" when all went well
    spoken: list[str] = field(default_factory=list)  # say steps nobody could speak (no voice in this process)

    @property
    def ok(self) -> bool:
        return self.status == "done"


def _do(step: dict, lang: str) -> Result:
    """One step for real. Everything the Mac can do lives in actions.py; here are only the extra kinds."""
    import actions
    op, a = step["op"], step["args"]
    if op == "open" and a.get("path"):
        ok, err = actions._cmd(["open", a["path"]], 4.0)
        return Result(ok, "" if ok else (f"{Path(a['path']).name} ما فتح." if lang == "ar" else f"{Path(a['path']).name} wouldn't open."), err)
    if op == "play":
        import maclife
        return maclife.play_playlist(a.get("playlist", ""), a.get("uri", ""), lang)
    if op in ("push", "write"):
        ok, why = by_name(op, a)
        return Result(ok, "" if ok else (f"ما لقيت «{a.get('name') or a.get('field') or 'الخانة'}»." if lang == "ar" else why), why)
    if op == "window":  # its first argument is called op too
        return actions.window(a["op"], a.get("app", ""), a.get("title", ""), lang=lang,
                              **{k: v for k, v in a.items() if k not in ("op", "app", "title")})
    return actions.run(Step(op, {**a, "lang": lang}))


_fingers = None


def by_name(op: str, a: dict, seconds: float = 6.0) -> tuple[bool, str]:
    """Press a control, or write into a field, found by its name in the app he showed it in. Nothing is guessed: no control with
    exactly that name, or several, and the routine stops there and says so."""
    global _fingers
    import actions
    import ax_tree
    from computer import Computer
    want, role = ax_tree.norm(str(a.get("name") or a.get("field") or "")), str(a.get("role", ""))
    end, why = time.monotonic() + seconds, ""
    if a.get("app") and norm(a["app"]) not in norm(actions._name(actions.front_pid())):
        r = actions.run(Step("open", {"name": a["app"]}))
        if not r.ok:
            return False, f"{a['app']} isn't open."
    while time.monotonic() < end:
        if a.get("app") and norm(a["app"]) not in norm(actions._name(actions.front_pid())):
            why = f"{a['app']} didn't come to the front."
        elif op == "write" and not want:
            el, kind, now = ax_tree.focused()
            if kind in ax_tree.FIELDS and now is not None:
                break
            why = "There is no field to write in."
        else:
            same = [i for i in ax_tree.scan(want, menus=op == "push")[1] if ax_tree.norm(i.label) == want and i.enabled]
            same = [i for i in same if ("AX" + i.role in ax_tree.FIELDS) == (op == "write")]
            same = [i for i in same if i.role == role] or same
            if len(same) == 1:
                it, how = same[0], ax_tree.press_item(same[0])
                if how in ("disabled", "gone"):
                    why = f"“{it.label}” can't be pressed now."
                    time.sleep(0.2)
                    continue
                if how == "click":
                    _fingers = _fingers or Computer()
                    _fingers.run("left_click", {"coordinate": _fingers.to_shot(*it.center)}, None)
                if op == "push":
                    return True, ""
                el, kind, now = ax_tree.focused()
                if now is None:
                    return False, "That field is private; he writes there himself."
                break
            why = f"There are several “{a.get('name') or a.get('field')}”." if same else f"I can't find “{a.get('name') or a.get('field')}”."
        time.sleep(0.15)
    else:
        return False, why
    _fingers = _fingers or Computer()
    if now and kind != "AXTextArea":
        _fingers.run("key", {"text": "super+a"}, None)      # what stood there is replaced; in a long text hers is added
    _fingers.run("type", {"text": a["text"]}, None)
    for _ in range(40):
        if a["text"].strip() in (ax_tree.focused()[2] or ""):
            return True, ""
        time.sleep(0.03)
    return False, "The words did not arrive in the field."


def _there(a: dict) -> bool:
    """Is what a wait step waits for on screen?"""
    import actions
    if a.get("text"):
        import watch
        return watch.text_there(a["text"], a.get("app", ""))
    return any(norm(a["app"]) in norm(w["app"]) and norm(str(a.get("title", ""))) in norm(w["title"]) for w in actions.windows())


class Run:
    """A routine being done, in its own thread. cancel() returns at once and no further step starts."""

    def __init__(self, routine: Routine, lang: str, stop_file: Path, say: Callable[[str], Any] | None = None,
                 do: Callable[[dict, str], Result] = _do, there: Callable[[dict], bool] = _there,
                 done: Callable[[Outcome], Any] | None = None):
        self.routine, self.lang, self.outcome = routine, lang, Outcome("cancelled", 0, len(routine.steps))
        self._say, self._do, self._there, self._done = say, do, there, done
        self._stop_file, self._stop, self._began = stop_file, threading.Event(), time.time()
        self._thread = threading.Thread(target=self._go, name=f"routine-{routine.id}", daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._stop.set()

    def alive(self) -> bool:
        return self._thread.is_alive()

    def wait(self, timeout: float | None = None) -> Outcome:
        self._thread.join(timeout)
        return self.outcome

    def _stopped(self) -> bool:
        if not self._stop.is_set():
            with contextlib.suppress(OSError):  # "stop" said in another process
                if self._stop_file.stat().st_mtime > self._began:
                    self._stop.set()
        return self._stop.is_set()

    def _bounded(self, work: Callable[[], Result]) -> Result | None:
        """The result of one step, or None as soon as he says stop. The step itself runs beside this
        thread, so even one that hangs can't hold "stop" back."""
        box: queue.SimpleQueue = queue.SimpleQueue()

        def call():
            try:
                box.put(work())
            except Exception as e:
                box.put(Result(False, "", f"{type(e).__name__}: {e}"))
        threading.Thread(target=call, daemon=True).start()
        end = time.monotonic() + STEP_LIMIT
        while not self._stopped():
            try:
                return box.get(timeout=0.04)
            except queue.Empty:
                if time.monotonic() > end:
                    return Result(False, "", f"no answer in {STEP_LIMIT:g} s")
        return None

    def _wait_step(self, a: dict) -> Result | None:
        end, waits_for = time.monotonic() + a["seconds"], a.get("app") or a.get("text")
        while not self._stopped():
            if waits_for:
                r = self._bounded(lambda: Result(bool(self._there(a))))
                if r is None or r.ok:
                    return r
            left = end - time.monotonic()
            if left <= 0:
                return Result(not waits_for, "" if not waits_for else f"ما طلع {waits_for} في الوقت."
                              if self.lang == "ar" else f"{waits_for} didn't show up in time.")
            self._stop.wait(min(left, 0.25 if waits_for else 0.05))
        return None

    def _one(self, step: dict) -> Result | None:
        if step["op"] == "wait":
            return self._wait_step(step["args"])
        if step["op"] == "say":
            if self._say is None:
                self.outcome.spoken.append(step["args"]["text"])
                return Result(True)
            return self._bounded(lambda: Result(self._say(step["args"]["text"]) is not False))
        return self._bounded(lambda: self._do(step, self.lang))

    def _go(self) -> None:
        o, ar = self.outcome, self.lang == "ar"
        if not _busy.acquire(blocking=False):
            o.status, o.say = "failed", "لسه أسوي روتين ثاني." if ar else "I'm still in the middle of another routine."
        else:
            try:
                for step in self.routine.steps:
                    r = None if self._stopped() else self._one(clean(step))  # checked again: the file can be edited by hand
                    if r is None:
                        break
                    if not r.ok:
                        why = r.say or (f"ما ضبطت خطوة «{in_words(step, 'ar')}»." if ar else f"“{in_words(step)}” didn't work.")
                        o.status, o.say = "failed", f"{why} " + (f"وقفت هنا، سويت {o.done} من {o.total}." if ar else
                                                                 f"I stopped there, {o.done} of {o.total} steps done.")
                        break
                    o.done += 1
                else:
                    o.status = "done"
            except Refused as e:
                o.status, o.say = "failed", e.text(self.lang)
            finally:
                _busy.release()
        log(f"{self.routine.name}: {o.status}, {o.done}/{o.total} in {time.time() - self._began:.1f}s {o.say}")
        if self._done:
            self._done(o)


# ---- "when I say X, do Y" ----------------------------------------------------------------------------------
_LEARN = re.compile(r"^\W*(?:(?:hey |ok )?orbit\W+|يا اوربت\W+|اوربت\W+)?(?:learn(?: this)?|remember this|from now on|"
                    r"تعلم(?:ي)?(?: هذا| هذي| هالشي)?|احفظ(?:ي)?(?: هذا| هذي)?|من اليوم)\s*[:,،.]?\s*", re.I)
_WHEN = re.compile(r"^(?:when(?:ever)?|if|every time) i (?:say|tell you|type|write)\s+(?P<rest>.+)$"
                   r"|^(?:اذا|إذا|لما|لمن|متى ما|كل ما)\s+(?:قلت|اقول|أقول|كتبت|اكتب|أكتب)(?: لك)?\s+(?P<ar>.+)$", re.I | re.S)
_CUT = re.compile(r"\s*(?:[:،,;]|\bthen\b|\bi want you to\b)\s*(?:then |you |please )?", re.I)


def parse_teach(text: str, lang: str, to_steps: Callable[[str, str], list | None]) -> tuple[str, list[dict]] | None:
    """"When I say X: do Y" -> (X, steps), when every part of Y is a simple command. to_steps is
    instant.match without its context. None = the mind has to turn it into steps."""
    m = _WHEN.match(_LEARN.sub("", text.strip()))
    if not m:
        return None
    rest = (m["rest"] or m["ar"]).strip()
    cuts = [(c.start(), c.end()) for c in _CUT.finditer(rest)] or [(c.start(), c.end()) for c in re.finditer(r"\s+", rest)]
    for a, b in cuts:  # speech often has no comma: then the first place where the rest is a full command
        way, job = rest[:a].strip(" \"'“”«»"), rest[b:].strip(" .\"'“”«»")
        if way and job and (steps := to_steps(job, lang)):
            try:
                return way, [clean(s) for s in steps]
            except Refused as e:
                log(f"not taught: {e}")
                return None
    return None
