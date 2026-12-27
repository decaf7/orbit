"""What she does with the things on this Mac without Claude: notes, finding a file by its name, and asking back when a word is missing ("open", "remind me at five").
orbit.py asks here at the point where the sentence would go to Claude. While Claude can be asked, only a sentence that leaves nothing open is done here, she asks back
only when nothing else can be the missing word (clear), and whatever does not work out goes to Claude as before.

Notes go into the Notes app through direct_actions.py; there is no second place. Nothing is ever deleted, moved or sent.
A sentence that leaves anything open (what "this" is, a text she would have to make up) is not done here: it gets the usual words about Claude."""
from __future__ import annotations

import os
import re
import time

import ears
import instant
from actions import Step

NOT_NOW = "not possible now: "      # can_do.BLOCKED: the user hears the reason, and nobody looks for another way
LEAD = re.compile(r"(?i)^\W*(?:(?:hey|ok|okay|please|now|so|and|orbit|can you|could you|would you|will you|i want you to|i need you to|just|طيب|يلا|الحين|ممكن|لو سمحتي?|ابيك|أبيك|ابغاك|أبغاك|[اأ]وربت)[\s,،]+)*")
TAIL = re.compile(r"(?i)[\s,،]+(?:please|for me|now|orbit|thanks|thank you|لو سمحتي?|الحين|بليز|شكرا)$")
MANY = {w: n for n, ws in enumerate(("one واحد", "two ثنتين", "three ثلاث", "four اربع أربع", "five خمس"), 1) for w in ws.split()}
# Not a text, but something the user points at, or one that she would have to write herself.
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
    """The order without the small words around it; the words themselves stay as they were said."""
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


# ---- a file by its name --------------------------------------------------------------------------------------------------
KINDS = {"file": "", "files": "", "pdf": "pdf", "picture": "image", "photo": "image", "image": "image", "video": "video", "movie": "video", "recording": "audio", "document": "document", "doc": "document",
         "presentation": "presentation", "slides": "presentation", "spreadsheet": "spreadsheet", "folder": "folder", "ملف": "", "صوره": "image", "مستند": "document", "مجلد": "folder", "فيديو": "video", "عرض": "presentation"}
_KIND = r"(?P<k>file|pdf|picture|photo|image|video|movie|recording|document|doc|presentation|slides|spreadsheet|folder)"
_AR_KIND = r"(?P<k>ملف|صور[ةه]|مستند|مجلد|فيديو|عرض)"
_FIND = r"(?:find(?: me)?|look for|search for|locate|where(?:'s|’s| is| are))"
_PAPERS = r"resume|résumé|cv|cover letter"                    # nobody means anything but a file with these
_AR_PAPERS = r"السير[ةه] الذاتي[ةه]"
_HERE = r"(?: (?:on|in) (?:my|this|the) (?:mac|computer|laptop))?"
FINDS = [re.compile(r, re.I) for r in (
    rf"(?P<v>{_FIND}|open(?: up)?) (?:the |my |a |an )?{_KIND} (?:called|named) (?P<n>.+?){_HERE}",
    rf"(?P<v>{_FIND}|open(?: up)?) (?:the |my ){_KIND} (?P<n>\S.*?){_HERE}",
    rf"(?P<v>{_FIND}|open(?: up)?) (?:the |my )(?P<n>\S.*?) {_KIND}{_HERE}",
    rf"(?P<v>{_FIND}) (?:the |my )?(?P<n>\S.*?) (?:on|in) (?:my|this|the) (?:mac|computer|laptop)",
    rf"(?P<v>{_FIND}|open(?: up)?) (?:the |my )?(?P<n>\S+(?: \S+){{0,3}}?\.(?:pdf|docx?|xlsx?|pptx?|txt|csv|pages|numbers|key|png|jpe?g)){_HERE}",      # its ending says that it is a file
    rf"(?P<v>{_FIND}|open(?: up)?) (?:the |my )(?P<n>{_PAPERS}){_HERE}",
    rf"(?P<v>(?:دوري?|[اأ]بحثي?|لقي)(?: لي)?(?: على| عن)?|وين|[اأ]?فتحي?(?: لي)?) (?P<n>{_AR_PAPERS})",
    rf"(?P<v>(?:دوري?|[اأ]بحثي?|لقي)(?: لي)?(?: على| عن)?|وين|[اأ]?فتحي?(?: لي)?) (?:ال)?{_AR_KIND} (?:[اإ]سمه[اا]? |باسم )?(?P<n>.+?)(?: (?:في|على|ب) ?(?:ال)?(?:ماك|جهاز|كمبيوتر))?")]
# With one of these it is no name of a file, or only Claude knows which one it is.
NO_NAME = re.compile(r"(?i)\b(?:and|then|that|which|with|from|about|for|in|on|at|to|of|who|i|he|she|you|if|or|it|this|these|those|new|next|previous|other|another|same|first|second|third|online|internet|web|youtube|google|menu|tab|"
                     r"button|size|icon|name|phone|keys?|current|selected|good|best|some|any|is|are|was|were)\b|(?:^|\s)(?:و\S+|اللي|الي|في|من|عن|على|هذا|هذي|هذه|جديد[ةه]?|الثاني[ةه]?|الأول[ىه]?|الاول[ىه]?|اليوتيوب|النت)(?=\s|$)")
NEWEST = re.compile(r"(?i)^(?:last|latest|newest|most recent)$|^(?:[اآ]خر|الأخير[ةه]?|الاخير[ةه]?)$")
RUNS = {".app", ".pkg", ".mpkg", ".sh", ".py", ".scpt", ".applescript", ".exe", ".dmg", ".action", ".webloc", ".prefpane", ".saver", ".plugin", ".shortcut"}       # with safety.OPENS: shown in the Finder, never started from a name she only heard
SHOWN, ANSWER_FOR = 3, 45.0          # how many she names; seconds she waits for "the second one"
offered: dict = {"t": -1e9, "paths": []}
now = time.monotonic


def find(text: str) -> Step | None:
    said = plain(text).rstrip("?؟! .")
    for rx in FINDS:
        if m := rx.fullmatch(said):
            g = m.groupdict()
            name = re.sub(r"(?i)^(?:called|named|my|the) ", "", g["n"].strip(" \"“”«»'"))
            kind = KINDS[(g.get("k") or "file").lower().replace("صورة", "صوره")]
            if NEWEST.match(name):
                name = ""
            elif NO_NAME.search(name) or len(name.split()) > 5 or not re.search(r"\w\w", name):
                return None
            if not name and not kind:
                return None
            return _step(text, "files", name=re.sub(r"(?<!\S)ال(?=\S{3})", "", name), kind=kind, open=int(bool(re.match(r"(?i)open|[اأ]?فتح", g["v"]))))
    return None


_ORDER = {w: i for i, ws in enumerate(("first one 1 1st الاول الاولى اول", "second two 2 2nd الثاني الثانيه ثاني", "third three 3 3rd الثالث الثالثه ثالث")) for w in ws.split()}
_PICK = re.compile(r"(?:(?:open|i want|i mean|show me|take|it s|its|no|yes|yeah|افتحي?|ابي|ابغي|ابغا) )*(?:the |number |رقم )?(?P<w>\S+)(?: one| file| واحد)?")
_YES = re.compile(r"(?:yes|yeah|yep|yup|sure|ok|okay|please|do it|do|go ahead|open|it|that one|that|this one|ايه|اي|نعم|ايوه|اوكي|تمام|يلا|افتحيه|افتحيها|افتحه|افتحها|افتحي)(?: (?:yes|sure|please|do it|do|open|it|that one|go ahead|افتحيه|افتحيها))*")
_NO = re.compile(r"(?:(?:oh|ah|no|actually|well|لا|طيب|اوه) )*(?:stop|cancel|cancel (?:that|it)|وقفي?|الغي(?:ه|ها)?|no|nothing|nope|nah|none|none of them|neither|never ?mind|forget it|no thanks|no thank you|not now|leave it|لا|لا شكرا|ولا واحد|ولا شي|خلاص|انسي(?:ه|ها)?|بلاش|هونت|ما ابي(?: شي)?|مو الحين|مو لازم)(?: (?:thanks|شكرا|خلاص))?")


# ---- a word is missing ------------------------------------------------------------------------------------------------------
# (the order, what she asks, the whole order with the answer in it: the first that is an order counts). None: the answer is the text of a note.
_CLOCK = r"(?:(?:today |tomorrow |tonight )?at .+|(?:today|tomorrow|tonight))"
_NOT_WHEN = r"(?!.*\b(?:at|in|on|every|when|if|after|before|until|tomorrow|today|tonight|next|again|how|why|who|what|where|that i|which)\b)"
_AR_NOT_WHEN = r"(?!(?:.*\s)?(?:الساع[ةه]|بعد|قبل|كل|[اإ]ذا|لما|لو|يوم|بكر[ةه]|اليوم|الليل[ةه]|وش|ليش|كيف|متى|مين|مره|مرة|بعدين|[اإ]ن[هي]?)(?=\s|$))"
MISSING = [(re.compile(rx, re.I), ask, to) for rx, ask, to in (
    (r"(?:open|launch)(?: up)?", "Open what?", ("open {}",)), (r"(?:close|quit)", "Close what?", ("close {}",)), (r"play", "Play what?", ("play {}",)),
    (r"remind me", "Remind you of what, and when?", ("remind me {}", "remind me to {}")),
    (rf"remind me (?P<w>{_CLOCK})", "Remind you of what?", ("remind me {w} to {}",)),
    (rf"remind me (?P<w>(?:to|about) {_NOT_WHEN}.+)", "When?", ("remind me {w} {}", "remind me {} {w}", "remind me {w} at {}", "remind me {w} in {}")),
    (r"(?:set|start|put on)(?: a| the| my)? timer", "For how long?", ("set a timer for {}",)),
    (r"(?:set|put)(?: an| the| my)? alarm|wake me(?: up)?", "For what time?", ("wake me up {}", "wake me up at {}")),
    (r"(?:set|put)(?: an| the| my)? alarm (?:for )?(?P<w>tomorrow)|wake me(?: up)? (?P<v>tomorrow)", "At what time?", ("wake me up tomorrow {}", "wake me up tomorrow at {}")),
    (r"(?:make|take|write|create|add)(?: me)?(?: down)? (?:a |another )" + _NOTE + "|note(?: this)? down|write (?:this|something) down", "What should I write?", None),
    (r"(?:find|look for|search for)(?: me)? (?:a|the|my) file", "What is it called?", ("find the file called {}",)),
    (r"[اأ]?فتحي?(?: لي)?", "وش أفتح؟", ("افتحي {}",)), (r"(?:سكري?|قفلي?)", "وش أسكر؟", ("سكري {}",)), (r"شغلي?(?: لي)?", "وش أشغل؟", ("شغلي {}",)),
    (r"ذكريني|ذكرني", "أذكرك بإيش، ومتى؟", ("ذكريني {}",)),
    (r"(?:ذكريني|ذكرني) (?P<w>(?:(?:اليوم|بكر[ةه]) )?الساع[ةه] \S+(?: (?:و ?نص|و ?ربع|[اإ]لا ربع))?(?: (?:الصبح|الفجر|الظهر|العصر|المغرب|العشا|المسا|بالليل))?)", "أذكرك بإيش؟", ("ذكريني {w} {}",)),
    (rf"(?:ذكريني|ذكرني) {_AR_NOT_WHEN}(?P<w>.+)", "متى؟", ("ذكريني {} {w}", "ذكريني الساعة {} {w}", "ذكريني بعد {} {w}")),
    (r"(?:حطي?|سوي?|شغلي?)(?: لي)? (?:مؤقت|تايمر)", "كم المدة؟", ("حطي مؤقت {}",)),
    (r"(?:حطي?|سوي?)(?: لي)? منبه|صحيني|صحني|قوميني|قومني", "الساعة كم؟", ("صحيني {}", "صحيني الساعة {}")),
    (r"(?:[اأ]كتبي?|سجلي?|سوي?)(?: لي)? " + _AR_NOTE, "وش أكتب؟", None),
    (r"(?:دوري?|[اأ]بحثي?)(?: لي)?(?: على| عن)? ملف", "وش اسمه؟", ("دوري ملف {}",)))]
_FROM = re.compile(r"(?i)^(?:(?:to|about|for|that|it's|it is|called|named) |(?:اسمه|[اإ]ن[هي]?) )")
_TALK = re.compile(r"(?i)^(?:what|who|where|why|how|is|are|do|does|did|can|could|would|will|i don'?t|i'm|wait|hold on|hey|hi|hello|thanks|وش|ايش|مين|وين|ليش|كيف|هل|لحظ[ةه]|هلا|شكرا)\b")
wanted: dict = {"t": -1e9, "to": (), "w": "", "said": "", "ask": "", "clear": False}
# Claude can tell without asking: "close" means the window in front, a reminder may do without a time, and "the file", "my alarm" or "this" was named before.
_CLAUDE_KNOWS = {"Close what?", "When?", "وش أسكر؟", "متى؟"}
_KNOWN = re.compile(r"(?i)\b(?:the|my|this)\b|^\W*(?:and|so|now|و)\b|^\s*/")
_CUT_OFF = re.compile(r"(?:\.\.|…|[,،:;–-])\s*$")
_HOUR = r"at (?:\d{1,2}(?::\d\d)?|noon|midnight|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: ?(?:[ap]\.?m\.?|o'?clock))?"
_WHEN = re.compile(rf"(?i)(?:(?:today|tomorrow|tonight)(?: {_HOUR})?|{_HOUR}(?: (?:today|tomorrow|tonight|in the (?:morning|afternoon|evening)))?)|\D*الساع[ةه] .+")
_CAN_YOU = re.compile(r"(?i)^\W*(?:(?:hey|ok|okay|orbit|[اأ]وربت)\W+)*(?:(?:can|could|would|will) you|ممكن)\s")
# After her question: these may begin the answer or a new wish, and Claude can tell which.
_EITHER = re.compile(r"(?i)^(?:show|tell|give|play|open|close|find|search|look|turn|make|let'?s|let me|actually|sorry|i|you|your|this|that|these|those|it|never|not|good (?:morning|evening|night)|the (?:same|one|other)|وري|قولي|عطي|شوفي|هذا|هذي|نفس|[اأ]نا|لا|مو)(?=\W|ني|يني|$)")
_ORDER_WORD = re.compile(r"(?i)^(?:call|text|send|write|email|book|translate|summari[sz]e|remind|set|read|add|put|start|go)\b|^(?:اتصلي?|ارسلي?|أرسلي?|اكتبي?|ترجمي?|لخصي?|احجزي?|ذكري?ني)(?=\s)")
_ANOTHER_TIME = re.compile(r"(?i)\b(?:instead|tomorrow|tonight|at \d+|in \d+|\d+ ?[ap]m)\b|(?:^|\s)(?:بكر[ةه]|بدال|الساع[ةه])(?=\s|$)")
_ANY_WORDS = ("remind me {w} to {}", "ذكريني {w} {}", "find the file called {}", "دوري ملف {}", "note")         # whatever is said would fit in here


def missing(text: str, clear: bool = False) -> str:
    """The one short question for an order that lacks a word, or "". The next sentence is then the answer (answer). clear: Claude can be asked, so only a finished order
    that points at nothing Claude may know."""
    said = plain(text).rstrip("?؟!… .")
    if clear and (_CUT_OFF.search(text) or _KNOWN.search(text) or text.rstrip().endswith(("?", "؟")) and (len(said.split()) < 2 or not _CAN_YOU.match(text))):
        return ""
    for rx, ask, to in MISSING:
        if (m := rx.fullmatch(said)) and not (clear and ask in _CLAUDE_KNOWS):
            g = m.groupdict()
            if clear and to and to[0] in _ANY_WORDS and g.get("w") and not _WHEN.fullmatch(g["w"]):
                return ""                               # "remind me at 5 to call her": nothing is missing
            wanted.update(t=now(), to=to, w=g.get("w") or "", said=said, ask=ask, clear=clear)
            return ask
    return ""


def _unsure(said: str) -> bool:
    """Where any words would fit in, these may as well be a new wish, or need Claude to be understood."""
    to = (wanted["to"] or ("note",))[0]
    if to not in _ANY_WORDS:
        return False
    more = _POINTS if to == "note" else _ANOTHER_TIME if wanted["w"] else _ORDER_WORD
    return bool(_EITHER.match(said) or more.search(said))


def asked_back() -> str:
    """What Claude has to know when the sentence after her question goes to him; "" when she asked nothing."""
    return f"[Just before he said “{wanted['said']}”, and “{wanted['ask']}” is what was missing. If this answers it, do that order. If he wants something else now, do only that.]" if now() - wanted["t"] < ANSWER_FOR else ""


_BUTTON = {"Open what?": r"open|فتح|افتح", "Play what?": r"play|resume|watch|listen|تشغيل|شغل"}


def filled(text: str, seen: str) -> bool:
    """The screen may say the missing word: something is selected, a button has that name, a player stands still. True as well when that can't be told.
    seen: the names of what is on the screen (window_text.Glance)."""
    import actions
    import ax_tree
    line = ax_tree.context_line()
    if not line or re.search(r"\bselected (?:text|files): ", line):
        return True
    said = plain(text).rstrip("!.")
    ask = next((en for rx, ask, _ in MISSING for en, ar in (("Open what?", "وش أفتح؟"), ("Play what?", "وش أشغل؟")) if ask in (en, ar) and rx.fullmatch(said)), "")
    if not ask:
        return False
    if not seen or re.search(rf"(?i)\w “(?:{_BUTTON[ask]})(?=\W)", seen):
        return True
    if ask == "Open what?":
        return False
    if actions._name(actions.front_pid()) in actions.PLAYERS or any(actions.running(a) for a in actions.PLAYERS - actions.BROWSERS):
        return True
    import maclife
    return maclife.now_playing() is not None            # a video that was paused in a tab behind


def _complete(text: str, match) -> list[Step] | None:
    """The order the user began, with what is said now."""
    said = plain(text).rstrip("?؟! .")
    if not said or match(text) or orders(text) or missing_only(said):      # an order of its own
        return None
    if _NO.fullmatch(" ".join(ears.norm(said))):
        return [_step(text, "leave")]
    if _TALK.match(said) or wanted["clear"] and _unsure(said):
        return None
    if wanted["to"] is None:
        if re.match(r"(?i)(?:make|take|write|note|jot)\b|(?:[اأ]كتب|سجل|دون)ي?(?=\s|$)", said):
            return None                                 # still about the note, not what stands in it
        return orders(("اكتبي ملاحظة: " if re.search(r"[\u0621-\u064a]", said) else "make a note: ") + said)
    for rest in dict.fromkeys((said, _FROM.sub("", said))):
        for whole in wanted["to"]:
            whole = whole.replace("{w}", wanted["w"]).replace("{}", rest)
            if steps := match(whole) or orders(whole):
                return steps
    return None


def missing_only(said: str) -> bool:
    return any(rx.fullmatch(said) for rx, *_ in MISSING)


def answer(text: str, match=lambda t: None) -> list[Step] | None:
    """The user's answer to the question she just asked. None without a question, or when it is about something else: then the sentence goes its usual way. match: what her rules make of a sentence."""
    if now() - wanted["t"] < ANSWER_FOR:
        return _complete(text, match)
    paths = offered["paths"] if now() - offered["t"] < ANSWER_FOR else []
    said = " ".join(ears.norm(plain(text)))
    if not paths or not said:
        return None
    if _NO.fullmatch(said):
        return [_step(text, "leave")]
    if _YES.fullmatch(said) and len(paths) == 1:
        return [_step(text, "file", path=paths[0])]
    if said in ("last", "the last", "the last one", "last one", "الاخير", "الاخيره", "اخر واحد"):
        return [_step(text, "file", path=paths[-1])]
    if (m := _PICK.fullmatch(said)) and (i := _ORDER.get(m["w"], 99)) < len(paths):
        return [_step(text, "file", path=paths[i])]
    words = [w for w in said.split() if w not in ("open", "the", "one", "file", "called", "in", "from", "my", "folder", "please", "افتحي", "افتح", "اللي", "الي", "في", "ملف")]
    fits = [p for p in paths if words and all(w in ears.norm(p.replace("_", " ").replace("/", " ").replace("-", " ").replace(".", " ")) for w in words)]
    return [_step(text, "file", path=fits[0])] if len(fits) == 1 else None


def over() -> None:
    offered.update(t=-1e9, paths=[])
    wanted.update(t=-1e9)


# ---- while Claude can be asked ---------------------------------------------------------------------------------------------
# Something the user points at, a text she would have to make up, a wish with a second half.
_POINTS = re.compile(r"(?i)\b(?:it|this|these|those|them|him|her|the (?:screen|page|same|above|whole|email|mail|chat|call|conversation|video|article|link|address)|you|your|yours|we|us|summary|summar\w+|about|above|below|remind|reminder|tomorrow's|everything|anything|something|"
                     r"ingredients|stuff|things?|items?|ones?|what|whatever|which|who|how|why|when|if|actually|never ?mind|wait|sorry|instead|again|also|translate\w*|list of|don'?t|not)\b|https?:|(?:^|\s)(?:هذا|هذي|هذه|ذي|ذا|ذاك|اللي|الي|انت[يه]?|لك|قلتي\S*|الشاش[ةه]|الصفح[ةه]|"
                     r"الرابط|ملخص|لخصي\S*|عن|عنه|عنها|كل شي|شي|اشياء|أشياء|وش|كيف|ليش|لما|لو|[اإ]ذا|بدال|انتظري?|لا|مو|ذكريني|نفس\S*)(?=\s|$)")
_DANGLES = re.compile(r"(?i)(?:^|.*\s)(?:to|the|a|an|and|with|of|for|my|in|on|at|from|is|are|و|في|على|مع|من|[اإأ]ن|الى|إلى)$")
_SAYS_IT = re.compile(r"(?i)note(?:s)?(?: down)?(?::| that says| saying| that| to myself,?|,| to(?= [a-z]))|^note down\b|^(?:write|jot)(?: this)? down\b|^(?:write|add|put|save) .+ my notes$|(?:called|named) |(?:ملاحظ|نوت)\S*(?: جديد[ةه])?(?:[:،]| [اإأ]ن)|^(?:سجلي?|دوني?|[اأ]كتبي?) عندك|(?:ملاحظاتي|الملاحظات)$")
_TO_ONE = re.compile(r"notes? to (?:[A-Z]|(?:my|the|a|an|mom|dad|everyone|someone)\b)")
_DOES = re.compile(r"(?i)(?:make|take|write|create|add)(?: me)? (?:a|another) (?:quick |new |short )?note (?:buy|call|pay|send|book|ask|check|pick up|bring|fix|order|renew|cancel|finish|clean|wash|return|water|charge|print|visit) \S")
_LISTS = re.compile(r"(?i)(?:shopping|grocery|groceries|to-?do|to do|packing|gift|wish) list|قا[ئي]م[ةه] (?:المشتريات|التسوق|المقاضي|مقاضي|الأغراض|الاغراض|أغراض|اغراض|المهام|مهامي|السفر)")
_NO_FILE = re.compile(r"(?i)\b(?:last|latest|newest|recent|old|older|big|biggest|large|largest|right|wrong|correct|main|sent|sends|made|wrote|saved|opened|downloaded|got|shared|attached|created|worked|we|my|his|her|your|their|our|settings?|system|download|downloads|editor|viewer|app)\b|"
                      r"'s?\b|(?:^|\s)(?:[اآ]خر|القديم\S*|الكبير\S*|الصحيح|حق\S*|التنزيلات|الإعدادات|الاعدادات|ارسل\S*|أرسل\S*|حفظت\S*|نزلت\S*)(?=\s|$)")


def _clear(text: str, step: Step) -> bool:
    """Nothing left over in the sentence, and nothing in it that could mean something else."""
    a, said = step.args, plain(text)
    if a["what"] == "note":
        t = a["text"]
        if _POINTS.search(t) or _DANGLES.match(t) or len(t.split()) > 30 or not re.match(r"[\w\"“«]", t):
            return False
        if a.get("add"):
            return bool(_LISTS.fullmatch(a["title"]))
        return (len(t.split()) >= 2 or ":" in said) and bool(_SAYS_IT.search(said) or _DOES.match(said)) and not _TO_ONE.search(said) and not re.match(r"(?i)note that\b", said)
    if a["what"] == "notes":
        return bool(_LISTS.fullmatch(a["title"])) if a.get("title") else not re.search(r"(?i)\bdid i\b", said)
    if a["what"] == "files":
        name = a["name"]
        named = re.search(r"(?i) (?:called|named) | [اإ]سم[هاة]+ | باسم |\.\w{2,4}\b", said) or a["kind"] in ("", "pdf", "document", "presentation", "spreadsheet", "folder") and re.search(rf"(?i)\b{_KIND}\b|(?:^|\s)(?:ال)?{_AR_KIND.replace('?P<k>', '?:')}(?=\s|$)", said)
        named = named or re.search(rf"(?i) (?:{_PAPERS}|{_AR_PAPERS})(?=$|{_HERE[:-1]})", said)
        return bool(name and named) and len(name.split()) <= 4 and not _NO_FILE.search(name)
    return False


# When nothing was written or found, Claude may know another way. What macOS forbids and what may be half written is said as it is.
_AS_IT_IS = re.compile(r"locked|doesn't let me|can't tell|doesn't look right")
_EMPTY = ("no file", "no such note", "no notes")


def asked_which(said: str) -> bool:
    """Her last words were the question about the files she found: "the second one" answers that."""
    return bool(offered["paths"]) and now() - offered["t"] < ANSWER_FOR and os.path.basename(offered["paths"][0]) in said


def orders(text: str, clear: bool = False) -> list[Step] | None:
    """The step for a sentence that would now go to Claude, or None. clear: Claude can be asked, so only what leaves nothing open."""
    if not text or "\n" in text.strip() or instant.TAKES_BACK.search(text) or instant.TO_SOMEBODY.match(text) or instant.not_hers(text):
        return None
    step = note(text) or find(text)
    if clear and step:
        if not _clear(text, step):
            return None
        step.args["or_mind"] = True
    return [step] if step else None


# ---- doing it -------------------------------------------------------------------------------------------------------
def short(text: str, ar: bool, most: int = 300) -> str:
    text = re.sub(r"\s*\n+\s*", "، " if ar else ", ", text.strip())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + ("، وفيها زيادة" if ar else ", and it goes on")


def _refuse(en: str, ar_: str, ar: bool) -> tuple[bool, str, str]:
    return False, ar_ if ar else en, NOT_NOW + en


def _why(told: str, ar: bool, writing: bool) -> tuple[bool, str, str]:
    """What the Notes app answered instead of doing it, in words for the user."""
    if "-1743" in told:
        return _refuse("macOS doesn't let me control Notes. Allow it in System Settings, Privacy & Security, Automation.", "الماك ما يسمح لي أتحكم بالملاحظات. اسمح لي من الإعدادات، الخصوصية والأمان، الأتمتة.", ar)
    if "timed out" in told:
        return _refuse("Notes didn't answer in time." + (" I can't tell whether it is written, so have a look." if writing else ""), "الملاحظات ما ردت." + (" ما أدري إذا انكتبت، شيك عليها." if writing else ""), ar)
    return _refuse("Notes didn't do it.", "الملاحظات ما ضبطت معي.", ar)


def _write(a: dict, ar: bool) -> tuple[bool, str, str]:
    import direct_actions
    text, title, add = a["text"], a.get("title", ""), bool(a.get("add"))
    ok, told = direct_actions.write_note(text, title, add, show=False)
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
    import direct_actions
    title = a.get("title", "")
    try:
        got = direct_actions.read_notes(int(a.get("n") or 1), title)
    except (OSError, ValueError, direct_actions.subprocess.TimeoutExpired) as e:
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


def _where(path: str, ar: bool) -> str:
    folder = os.path.dirname(path)
    known = {"Downloads": "التنزيلات", "Desktop": "سطح المكتب", "Documents": "المستندات"}
    name = "" if folder == os.path.expanduser("~") else os.path.basename(folder)
    return (f" في {known.get(name, name)}" if ar else f" in {name}") if name else ""


def _files(a: dict, ar: bool) -> tuple[bool, str, str]:
    import maclife
    name, kind = a.get("name", ""), a.get("kind", "")
    try:
        got = [f["path"] for f in maclife.find_files(name, kind, 0 if name else 90)]
    except maclife.Refused as e:
        return _refuse(str(e), e.ar, ar)
    if name:                                    # an exact name comes before one that only contains it
        got.sort(key=lambda p: ears.norm(os.path.splitext(os.path.basename(p))[0]) != ears.norm(name))
    if not got:
        return True, "ما لقيت ملف بهالاسم على الماك." if ar else "I found nothing by that name on this Mac.", "no file"
    same = [p for p in got if name and ears.norm(os.path.splitext(os.path.basename(p))[0]) == ears.norm(name) or os.path.basename(p).lower() == name.lower()]
    if a.get("open") and (a.get("or_mind") and len(same) == 1):
        return _open({"path": same[0]}, ar)             # while Claude is there, only an exact name is opened without asking
    if a.get("open") and not a.get("or_mind") and (len(got) == 1 or not name):
        return _open({"path": got[0]}, ar)
    offered.update(t=now(), paths=got[:SHOWN])
    each = [os.path.basename(p) + _where(p, ar) for p in got[:SHOWN]]
    if len(got) == 1:
        return True, f"لقيت {each[0]}. أفتحه؟" if ar else f"I found {each[0]}. Open it?", "1 file"
    more = len(got) - len(each)
    head = (f"لقيت {len(got)}، أحدثها: " if more else "لقيت: ") if ar else f"I found {'at least ' if len(got) >= 15 else ''}{len(got)}" + (", first: " if more else ": ")
    return True, head + ("، " if ar else ", ").join(each) + (". أي واحد؟" if ar else ". Which one?"), f"{len(got)} files"


def _open(a: dict, ar: bool) -> tuple[bool, str, str]:
    import maclife
    import safety
    path = a["path"]
    over()
    name, end = os.path.basename(path), os.path.splitext(path)[1].lower()
    if not os.path.exists(path):
        return _refuse(f"{name} isn't there any more.", f"{name} ما عاد موجود.", ar)
    starts = end in RUNS or end in safety.OPENS or not end and os.path.isfile(path) and os.access(path, os.X_OK)
    try:
        maclife._run(["open", *(["-R"] if starts else []), path])
    except maclife.Refused:
        return _refuse(f"{name} wouldn't open.", f"{name} ما فتح.", ar)
    if starts:
        return True, f"{name} يشتغل كبرنامج، فوريتك إياه في الفايندر بس." if ar else f"{name} is something that runs, so I only show it in the Finder.", "shown in the Finder"
    return True, f"أفتح لك {name}." if ar else f"Opening {name}.", "sent to macOS to open"


def _leave(a: dict, ar: bool) -> tuple[bool, str, str]:
    over()
    return True, "تمام." if ar else "Okay.", "he wants none"


def do(a: dict, ar: bool) -> tuple[bool, str, str]:
    """For quick_answers.tell: (worked, what she says, what the log gets: never a word of what stands in the notes)."""
    import actions
    if actions.screen_locked():
        return _refuse("The screen is locked.", "الشاشة مقفلة.", ar)
    ok, says, detail = DO[a["what"]](a, ar)
    if a.get("or_mind") and (detail in _EMPTY or not ok and not _AS_IT_IS.search(detail)):
        return False, "", detail.removeprefix(NOT_NOW)   # to Claude, who may know another way
    return ok, says, detail


DO = {"note": _write, "notes": _read, "files": _files, "file": _open, "leave": _leave}
