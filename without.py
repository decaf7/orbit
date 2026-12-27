"""What she does with the things on this Mac while Claude can't be asked (no internet, or nobody signed in): notes. Only then: orbit.py asks here in the
place where the sentence would go to Claude, so nothing in here can change what happens while he is there.

Notes are written with the one way she has for them (direct.py), into the Notes app; there is no second place. Nothing is ever deleted, moved or sent.
A sentence that leaves anything open (what "this" is, a text she would have to make up) is nobody's here: it gets the usual words about Claude."""
from __future__ import annotations

import re

import instant
from actions import Step

NOT_NOW = "not possible now: "      # can.BLOCKED: he hears the reason, and nobody looks for another way
LEAD = re.compile(r"(?i)^\W*(?:(?:hey|ok|okay|please|now|so|and|orbit|can you|could you|would you|will you|i want you to|i need you to|just|طيب|يلا|الحين|ممكن|لو سمحتي?|ابيك|أبيك|ابغاك|أبغاك|[اأ]وربت)[\s,،]+)*")
TAIL = re.compile(r"(?i)[\s,،]+(?:please|for me|now|orbit|thanks|thank you|لو سمحتي?|الحين|بليز|شكرا)$")
MANY = {w: n for n, ws in enumerate(("one واحد", "two ثنتين", "three ثلاث", "four اربع أربع", "five خمس"), 1) for w in ws.split()}
# Not a text he said, but something he points at, or one that she would have to write herself.
OPEN = re.compile(r"(?i)^(?:this|that|here|it|these|those|them|what|everything|all|something|anything|about|for|on|in|with|of|from|and|or|if|when|who|how|why)\b|^(?:هذا|هذي|هذه|كل|عن|اللي|الي|له|لها|شي|شيء|وش|كيف|متى|لو|[اإ]ذا)(?=\s|$)")
MORE = re.compile(r"(?i)\b(?:and|then) (?:then |also )?(?:open|close|play|send|remind|set|turn|read|show|delete|search|find|call|text|email)\b|(?:^|\s)و(?:افتح|سكر|شغل|ارسل|أرسل|ذكر|اقر|دور|احذف|اتصلي)\S*(?=\s|$)")

_NOTE = r"(?:quick |new |short )?notes?"
_AR_NOTE = r"(?:ملاحظ[ةه]|نوت[ةه]?)(?: جديد[ةه])?"
_LIST = r"(?P<l>(?:[\w'-]+ ){1,3}?list)"
_AR_LIST = r"(?:ال)?(?P<l>قا[ئي]م[ةه] \S+(?: \S+)?)"
WRITES = [re.compile(r, re.I | re.S) for r in (
    r"(?:make|create|start|write) (?:me )?(?:a |another )" + _NOTE + r" (?:called|named) (?P<n>[^:,]{1,60}?)(?: with| saying| that says|[:,]) *(?P<t>.+)",
    r"(?:make|take|write|create|add)(?: me)?(?: down)? (?:a |another )" + _NOTE + r"(?: down)?(?::| that says| saying| that| to myself|,| to)? *(?P<t>.+)",
    r"note(?: down| that| this down[:,]|[:,]) *(?P<t>.+)",
    r"(?:write|jot)(?: this)? down[:,]? (?:that )?(?P<t>.+)",
    r"(?:write|add|put|save) (?P<t>.+?) (?:in|to|into|on) my notes",
    r"(?:add|put|write) (?P<t>.+?) (?:to|on|in) (?:my |the |our )" + _LIST,
    r"(?:[اأ]كتبي?|سجلي?|دوني?|سوي?|حطي?|[أا]?ضيفي?)(?: لي| عندك)? " + _AR_NOTE + r"(?: [اإأ]ن[هي]?)?[:،]? *(?P<t>.+)",
    r"(?:سجلي?|دوني?|[اأ]كتبي?) عندك(?: [اإأ]ن[هي]?)?[:،]? *(?P<t>.+)",
    r"(?:سجلي?|دوني?|[اأ]كتبي?|[أا]?ضيفي?|حطي?) (?P<t>.+?) (?:في|ب|على|إلى|الى) ?(?:ملاحظاتي|الملاحظات|النوت[ةه]?)",
    r"(?:[أا]?ضيفي?|حطي?|زيدي?|سجلي?|[اأ]كتبي?) (?P<t>.+?) (?:في |على |إلى |الى |ل|لل)" + _AR_LIST)]
_N = r"(?: (?P<k>\d|two|three|four|five|ثلاث|[اأ]ربع|خمس))?"
READS = [re.compile(r, re.I) for r in (
    rf"(?:read|tell)(?: me)?(?: back)? (?:my |the )(?:last|latest|newest|most recent){_N} (?P<s>notes?)(?: back)?(?: to me)?",
    r"read(?: me)?(?: back)? my (?P<s>notes)(?: back)?(?: to me)?",
    rf"what(?:'s|’s| is| was| are| were) (?:my |the )(?:last|latest|newest|most recent){_N} (?P<s>notes?)",
    r"what did i (?:note|write)(?: down)?(?P<s> last)?",
    r"(?:what(?:'s|’s| is) (?:on|in)|read(?: me)?) (?:my |the |our )" + _LIST,
    rf"(?:[اأ]قر[يأئا]?ي?|قولي?)(?: لي)? [اآ]خر{_N} (?P<s>ملاحظ[ةه]|ملاحظاتي|ملاحظات|نوت[ةه]?)(?: كتبتها)?",
    r"[اأ]قر[يأئا]?ي?(?: لي)? (?P<s>ملاحظاتي)",
    rf"(?:وش|ايش|إيش)(?: هي)? [اآ]خر{_N} (?P<s>ملاحظ[ةه]|ملاحظاتي|ملاحظات|نوت[ةه]?)(?: كتبتها)?",
    r"(?:(?:وش|ايش|إيش) (?:في|فيه في|على)|[اأ]قر[يأئا]?ي?(?: لي)?) " + _AR_LIST)]


def plain(text: str) -> str:
    """His order without the small words around it; the words themselves stay as he said them."""
    text = LEAD.sub("", " ".join(text.split())).strip(" .,،")
    while (m := TAIL.search(text)) and len(text[:m.start()].split()) > 1:
        text = text[:m.start()].rstrip(" .,،")
    return text


def _step(text: str, what: str, /, **args) -> Step:
    return Step("tell", {"what": what, **args, **({"lang": "ar"} if re.search(r"[\u0621-\u064a]", text) else {})})


def note(text: str) -> Step | None:
    said = plain(text)
    for rx in WRITES:
        if m := rx.fullmatch(said.rstrip("!")):
            g = m.groupdict()
            t = g["t"].strip(" .,،:«»“”\"")
            if not re.search(r"\w", t) or OPEN.match(t) or MORE.search(t) or len(t) > 1000:
                return None
            if g.get("l"):
                return _step(text, "note", text=t, title=g["l"], add=True)
            return _step(text, "note", text=t[:1].upper() + t[1:], **({"title": g["n"].strip()} if g.get("n") else {}))
    for rx in READS:
        if m := rx.fullmatch(said.rstrip("?؟! ")):
            g = m.groupdict()
            if g.get("l"):
                return _step(text, "notes", title=g["l"])
            many = MANY.get(g.get("k") or "") or int(g.get("k") or 0)
            return _step(text, "notes", n=min(5, many or (3 if (g["s"] or "").strip() in ("notes", "ملاحظاتي", "ملاحظات") else 1)))
    return None


def orders(text: str) -> list[Step] | None:
    """The step for a sentence that would now go to Claude, or None."""
    if not text or "\n" in text.strip() or instant.TAKES_BACK.search(text) or instant.TO_SOMEBODY.match(text) or instant.not_hers(text):
        return None
    step = note(text)
    return [step] if step else None


# ---- doing it -------------------------------------------------------------------------------------------------------
def short(text: str, ar: bool, most: int = 300) -> str:
    text = re.sub(r"\s*\n+\s*", "، " if ar else ", ", text.strip())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + ("، وفيها زيادة" if ar else ", and it goes on")


def _refuse(en: str, ar_: str, ar: bool) -> tuple[bool, str, str]:
    return False, ar_ if ar else en, NOT_NOW + en


def _why(told: str, ar: bool, writing: bool) -> tuple[bool, str, str]:
    """What the Notes app answered instead of doing it, in words for him."""
    if "-1743" in told:
        return _refuse("macOS doesn't let me control Notes. Allow it in System Settings, Privacy & Security, Automation.", "الماك ما يسمح لي أتحكم بالملاحظات. اسمح لي من الإعدادات، الخصوصية والأمان، الأتمتة.", ar)
    if "timed out" in told:
        return _refuse("Notes didn't answer in time." + (" I can't tell whether it is written, so have a look." if writing else ""), "الملاحظات ما ردت." + (" ما أدري إذا انكتبت، شيك عليها." if writing else ""), ar)
    return _refuse("Notes didn't do it.", "الملاحظات ما ضبطت معي.", ar)


def _write(a: dict, ar: bool) -> tuple[bool, str, str]:
    import direct
    text, title, add = a["text"], a.get("title", ""), bool(a.get("add"))
    ok, told = direct.write_note(text, title, add, show=False)
    if ok:
        where = (f"في {title}" if ar else f"on your {title}") if add else "في الملاحظات" if ar else "in Notes"
        return True, f"كتبتها {where}: {short(text, ar, 120)}." if ar else f"Written down {where}: {short(text, ar, 120)}.", f"wrote {len(text)} letters into Notes and read them back"
    if "no note is called" in told:
        return _refuse(f"You have no note called {title}, so I wrote nothing.", f"ما عندك ملاحظة اسمها {title}، فما كتبت شي.", ar)
    if "Several notes" in told:
        return _refuse(f"More than one note is called {title}, so I wrote nothing.", f"عندك أكثر من ملاحظة اسمها {title}، فما كتبت شي.", ar)
    if "does not hold exactly" in told:
        return _refuse("I wrote it in Notes, but it doesn't look right there. Have a look.", "كتبتها في الملاحظات، بس شكلها مو مضبوط. شيك عليها.", ar)
    return _why(told, ar, True)


def _read(a: dict, ar: bool) -> tuple[bool, str, str]:
    import direct
    title = a.get("title", "")
    try:
        got = direct.read_notes(int(a.get("n") or 1), title)
    except (OSError, ValueError, direct.subprocess.TimeoutExpired) as e:
        return _why(str(e), ar, False)
    if not got:
        if title:
            return True, f"ما عندك ملاحظة اسمها {title}." if ar else f"You have no note called {title}.", "no such note"
        return True, "ما عندك ملاحظات." if ar else "You have no notes.", "no notes"

    def one(x: dict, most: int) -> str:
        if x.get("locked"):
            return f"{x['name']}، وهي مقفلة" if ar else f"{x['name']}, which is locked"
        return short(x["text"] or x["name"], ar, most)
    if len(got) == 1:
        return True, one(got[0], 400).rstrip(".") + ".", "read 1 note"
    order = ("الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة") if ar else ("First", "Second", "Third", "Fourth", "Fifth")
    return True, " ".join(f"{w}: {one(x, 110).rstrip('.')}." for w, x in zip(order, got)), f"read {len(got)} notes"


def do(a: dict, ar: bool) -> tuple[bool, str, str]:
    """For little.tell: (worked, what she says, what the log gets: never a word of what stands in his notes)."""
    import actions
    if actions.screen_locked():
        return _refuse("The screen is locked.", "الشاشة مقفلة.", ar)
    return {"note": _write, "notes": _read}[a["what"]](a, ar)
