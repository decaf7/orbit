"""Simple commands in English and Saudi Arabic, understood without any AI call.

match() turns "okay can you open Safari and make it full screen" or "افتح يوتيوب وبعدين كبر الشاشة" into Steps for actions.run(), or returns None.
None is the safe answer, because a wrong instant action is far worse than a slower right one. Each clause must match a whole pattern, names must be
apps, sites or folders that exist, and one clause that is not understood sends the whole sentence to Claude. No pattern deletes a file, sends, buys or
posts anything, or turns the Mac off."""
from __future__ import annotations

import re
import urllib.parse
from typing import Any

import actions
import music
import quick_answers
from actions import Step, norm

MAX_CHARS = 140
# apps whose name is also an everyday word: "open home" may mean something else
NEEDS_APP_WORD = {"Home", "Games", "Tips", "Phone", "News", "TV", "Preview", "Journal", "Magnifier", "Stats"}
# "show me my calendar" asks what is in it, only "open my calendar" asks for the app
ASKS_FOR_CONTENT = {"Weather", "Stocks", "Calendar", "Reminders", "Mail", "Messages", "Clock", "Contacts", "Notes",
                    "Photos", "Maps", "Calculator", "Google", "Google Maps", "Google Translate", "Gmail", "Activity Monitor"}

# here "move it to the left" is about a shape or an object on the page
CANVAS = {"Blender", "Keynote", "Freeform", "Unity", "GarageBand", "Pages", "Figma", "Microsoft PowerPoint", "Microsoft Word", "Preview"}

# ---- cleaning up speech ----
_HEARD = [(re.compile(p), r) for p, r in (
    (r"\bfull[- ]?(?:screen|scream|green|screens)\b", "full screen"),
    (r"\b(?:scrolled|stroll|scrawl|scroll)[- ](?:down|town|dawn)\b", "scroll down"),
    (r"\b(?:scrolled|stroll|scrawl)[- ]up\b", "scroll up"),
    (r"\b(close|open|quit|hide|minimize|open up|go to) what'?s up\b", r"\1 whatsapp"),       # "WhatsApp", misheard
    (r"^((?:now |okay |ok )?)(close|open|quit|hide|minimize) (the |my )?\2 (?=\S)", r"\1\2 "),       # "close the close the Twitch": a false start
    (r"\bودي (?=\S+(?: \S+)? (?:علي )?(?:ال)?(?:يمين|يسار)\b)", "حطي "),                      # "ودي" also means "I'd like to", and _LEAD would drop it
    (r"\bmake it for the screen\b", "make it full screen"),
    (r"\b(next|previous|new|close|this|the) (?:tap|tub)\b", r"\1 tab"),
    (r"\b(up|down) (?:\1 ?)(right|left)\b", r"\1 \2"), (r"\bscreen[- ]shot\b", "screenshot"), (r"\bun[- ]mute\b", "unmute"),
    (r"(?<=\w) dot (?=(?:com|net|org|sa|io|dev|app|ai|co|tv|me)\b)", "."),
    (r"\b(?:per cent|percent)\b|%", " percent"),
    (r"\b(?:فل|فول|الفل|الفول) ?سكرين\b", "ملء الشاشه"), (r"\bملي? الشاشه\b", "ملء الشاشه"),
    (r"\b(?:التاب|تاب)\b", "التبويب"), (r"\b(لل|هال)تاب\b", r"\1تبويب"), (r"\bسكرين ?شوت\b", "سكرينشوت"))]
# only the sound of somebody looking for the word, never the name of a song, an app or a page
HUMS = re.compile(r"(?i)(?:(?:[ue]+[hrm]+|[ae]+r*h+m*|h*m+|mhm+|ا?[هح]?م{2,}|[اآأ]+ه+م*|[اإ]ه+م+|ه+م{2,}|يعني|like|you know)\s*)+")
_NAME = r"(?:hey |hi |ok |okay |yo )?(?:orbit|orbits|orbet|orbitt|or bit)|(?:يا )?(?:اوربت|اوربيت|اوربيته|اوربتي)"
_LEAD = re.compile(
    r"(?:" + _NAME + r"|ok|okay|okey|so|um+|uh+|hmm+|er|well|alright|all right|right(?! (?:mouse )?(?:click|tap|button))|now|just|also|please|pls|hey|yeah|yes|yep"
    r"|and|then|and then|quickly|real quick|go ahead and|(?:can|could|would|will) you|can we|let'?s|let us|kindly"
    r"|i (?:want|need|would like) (?:you )?to|i'?d like (?:you )?to|i wanna|you can|maybe|be a dear and"
    r"|لو سمحتي?|من فضلك|ممكن|تقدر(?:ي|ين)?|اب(?:غا|ي)ك(?: ان)?|ابغي|ابي|ودي|طيب|طب|اوكي?|اوكيه|يلا|يالله|بس|الحين|الان"
    r"|هلا|معليش|ياليت|يا ليت|يعني|اه|ايه|ايوه|تكف(?:ي|ين)|بعدين|وبعدين|ثم|بالله|عفوا) ")
_TAIL = re.compile(
    r" (?:" + _NAME + r"|please|pls|for me|now|(?<!the )right now|real quick|quickly|thanks|thank you|okay|ok|dear|then|too|as well"
    r"|(?:let me|i want to|so i can) see|(?:will|would|can|could) you|if you (?:can|could|don'?t mind)|(?<!do it )(?<!do that )again"
    r"|لو سمحتي?|من فضلك|الله يعافيك|الله يسعدك|شكرا|الحين|الان|بسرعه|تكف(?:ي|ين)|طيب|لي|بالله|(?<!سوها )(?<!عيدها )مره ثانيه|يلا)$")


# Buttons with "again" in their name: "click try again" is no "click try", once more.
_AGAIN_NAME = r"(?:try|play|start|watch|load|connect|check|ask|run|sign in|log in) again|(?:حاول|المحاوله|اعد المحاوله) مره (?:ثانيه|اخري)"
_PRESS_AGAIN = re.compile(rf"(?:(?:click|press|tap|hit|push)(?: on)?(?: the)?|(?:اضغطي?|دوسي?|كبسي|انقري?)(?: (?:علي|ع))?(?: زر)?) (?:{_AGAIN_NAME})")


def _strip(s: str) -> str:
    """Drops politeness, fillers and her name from both ends, however many there are."""
    while m := _LEAD.match(s):
        s = s[m.end():]
    while (m := _TAIL.search(s)) and not _PRESS_AGAIN.fullmatch(s):
        s = s[:m.start()]
    return s.strip()


_AR_VERBS = (r"(?:ا?فتح|تفتح|شغل|سكر|قفل|اقفل|اغلق|ا?كبر|صغر|خل|حط|ود[هي]|انقل|حرك|انزل|نزل|اطلع|طلع|ارفع|زود|وط|اخفض|خفض"
             r"|اكتم|وقف|كمل|خذ|صور|اخف|خف|روح|ارجع|رجع|حدث|انسخ|الصق|احفظ|حدد|بعدين|ثم|عل[يه])")
_SPLIT = re.compile(r"\s*,\s*(?:and then |and |then )?|\s+(?:and then|and after that|after that|and also|and|then)\s+"
                    r"|\s+و?(?:بعدين|بعدها|بعد كذا|ثم)\s+|\s+و\s?(?=" + _AR_VERBS + ")")


def _clauses(text: str) -> list[str] | None:
    s = norm(text)
    for rx, to in _HEARD:
        s = rx.sub(to, s)
    # a full stop or question mark ends a clause, a dot inside example.com doesn't
    s = re.sub(r"[.!?؟؛;…]+(?=\s|$)", " , ", s.replace("،", " , ").replace("“", "").replace("”", "").replace('"', ""))
    s = " ".join(s.strip(" ,").split())
    if re.search(r"[^\w\s.,'/+\-:&\[\]=]", s):
        return None
    parts, out = _SPLIT.split(s), []
    for p in parts:
        bare = _strip(p.strip(" ,"))
        if bare and bare != "يا" and not re.fullmatch(_LEAD.pattern[:-1], bare):
            out.append(bare)
    return out if 0 < len(out) <= 5 else None


# ---- numbers and amounts ----
_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_AR_NUM = {"صفر": 0, "واحد": 1, "ثنين": 2, "اثنين": 2, "ثلاثه": 3, "ثلاث": 3, "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5,
           "سته": 6, "ست": 6, "سبعه": 7, "سبع": 7, "ثمانيه": 8, "ثمان": 8, "تسعه": 9, "تسع": 9, "عشره": 10, "عشر": 10,
           "عشرين": 20, "ثلاثين": 30, "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "ثمانين": 80, "تسعين": 90, "ميه": 100,
           "مييه": 100, "مايه": 100}
for _n, _formal, _said in ((11, "احد عشر", "احدعش"), (12, "اثنا عشر", "اثنعش"), (13, "ثلاثه عشر", "ثلطعش"), (14, "اربعه عشر", "اربعطعش"), (15, "خمسه عشر", "خمسطعش"),
                           (16, "سته عشر", "ستطعش"), (17, "سبعه عشر", "سبعطعش"), (18, "ثمانيه عشر", "ثمنطعش"), (19, "تسعه عشر", "تسعطعش")):
    _AR_NUM |= {_formal: _n, _said: _n, _said + "ر": _n}
_LEVEL = {"max": 100, "maximum": 100, "the max": 100, "full": 100, "a hundred": 100, "one hundred": 100, "hundred": 100,
          "half": 50, "halfway": 50, "minimum": 0, "the minimum": 0,
          "النص": 50, "نص": 50, "النصف": 50, "الاخر": 100, "اعلي شي": 100, "كامل": 100, "الماكس": 100}
_ORDINAL = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth".split(), 1)} | {
    w: i for i, w in enumerate("الاول الثاني الثالث الرابع الخامس السادس السابع الثامن التاسع".split(), 1)}


def _number(s: str) -> int | None:
    s = s.removesuffix(" percent").removesuffix(" بالميه").strip().replace("-", " ")
    if re.fullmatch(r"\d{1,3}", s):
        return int(s)
    for table in (_LEVEL, _ONES, _TENS, _AR_NUM):
        if s in table:
            return table[s]
    a, _, b = s.partition(" ")
    if a in _TENS and _ONES.get(b, 99) < 10:
        return _TENS[a] + _ONES[b]
    b, _, a = s.partition(" و")  # خمسه وعشرين
    return _AR_NUM[a] + _AR_NUM[b] if a in _AR_NUM and b in _AR_NUM and _AR_NUM[a] >= 20 > _AR_NUM[b] else None


_LITTLE = r"(?:just )?(?:a )?(?:little bit|tiny bit|little|bit|tad|touch)(?: more)?|slightly|شوي(?:ه|ات)?|قليل|شوي بس|بس شوي"
_LOT = r"(?:a )?(?:whole )?lot(?: more)?|way|much|كثير|مره|واجد|بقوه"
_AMOUNT = rf"(?:{_LITTLE}|{_LOT}|more|some more|اكثر|زياده|كمان)"


def _size(amount: str | None, little: float, normal: float, lot: float) -> float:
    if amount and re.fullmatch(_LITTLE, amount):
        return little
    return lot if amount and re.fullmatch(_LOT, amount) else normal


# ---- what we know while reading the sentence ----
class _State:
    """Carries "it" from one clause to the next."""

    def __init__(self, lang: str, ctx: dict[str, Any]) -> None:
        self.ar = lang == "ar"
        self.front: str = ctx.get("front_app") or ""
        steps = list(ctx.get("last_steps") or [])
        age = ctx.get("last_age")
        if age is None:
            age = actions.since_last()
        # "again" means what just happened, not something from ten minutes ago
        self.last: Step | None = steps[-1] if steps and (age is None or age < 45) else None
        self.age = age
        self.app = ""       # opened earlier in this sentence: "it" means this
        self.opened = False
        if (r := actions.recent_open()) and r != self.front:
            self.app = r    # opened a moment ago and still starting: "make it full screen" is about that one
        self.site = False
        self.repeated = False
        self.alone = bool(ctx.get("alone"))             # no Claude to ask
        self.perhaps = None                            # a step for when no other rule knows the words
        self.away = self.alone or bool(ctx.get("offline"))
        last = getattr(steps[-1], "op", "") if steps else ""
        self.sound = bool(ctx.get("sound"))
        self.between = bool(ctx.get("between"))         # she waits for an answer, or is at work
        self.asked_music = last in ("song", "media", "video")
        self.on_video = last in ("media", "video", "scroll") and self.sound     # "next" is the next of what plays, never a song she picks
        # "another one" is about music
        self.tune = self.asked_music and (self.sound or self.last is not None) or self.front in ("Spotify", "Music")

    def step(self, kind: str, /, **args) -> Step:
        if self.ar:
            args["lang"] = "ar"
        return Step(kind, args)

    def on_front(self, kind: str, /, **args) -> Step | None:
        """A step for the app in front. After "open X and ..." it waits until X is that app."""
        if self.site:
            return None  # a page that is still loading would ignore it
        if self.opened:
            args["app"] = self.app
        return self.step(kind, **args)

    def window(self, op: str, app: str = "", **args) -> Step:
        if not app and self.app:
            app = self.app
            args["wait"] = 3
        return self.step("window", op=op, **({"app": app} if app else {}), **args)

    def in_browser(self) -> bool:
        app = self.app if self.opened else self.front
        return not app or app in actions.BROWSERS


def _last_op(st: _State, *ops: str) -> bool:
    return st.last is not None and st.last.op in ops


# ---- names ----
_DOMAIN = re.compile(r"(?:https?://)?((?:[a-z0-9-]+\.)+(?:com|net|org|sa|io|dev|app|ai|co|tv|me|gov|edu)(?:/[\w./-]*)?)")
_KIND = re.compile(r"(.+?) (app|application|program|browser|website|site|web site|page|folder)")
_AR_KIND = re.compile(r"(تطبيق|برنامج|متصفح|المتصفح|موقع|صفحه|مجلد) (.+)")
_KINDS = {"app": ("app",), "browser": ("app",), "متصفح": ("app",), "المتصفح": ("app",), "application": ("app",), "program": ("app",), "website": ("site",), "site": ("site",),
          "web site": ("site",), "page": ("site",), "folder": ("folder",),
          "تطبيق": ("app",), "برنامج": ("app",), "موقع": ("site",), "صفحه": ("site",), "مجلد": ("folder",)}


# words that are an app's name too, said as the thing itself: the arrow on the screen, a cake, a watch, "run the numbers"
A_THING = re.compile(r"(?i)\b(?:the|my|this|that) cursor\b(?! (?:app|window|editor))|\brun (?:the|some|these|those|my) numbers\b|\bzoom (?:in|out|way|back|closer|all)\b|(?:^|\s)(?:[اأ]ب[يغ]\w*|ودي|سوي?) (?:ب|لي )?(?:كيك|ساع[ةه])(?=\s|$)")


def _target(name: str) -> tuple[actions.Target | None, bool]:
    """What a spoken name is, and whether its kind was said too ("the Home app")."""
    if A_THING.fullmatch(name.strip()):
        return None, False
    name = re.sub(r"^(?:up |the |my )+", "", name.strip())
    if m := _DOMAIN.fullmatch(name):
        return actions.Target("site", m[1].split("/")[0].removeprefix("www."), "https://" + m[1]), True
    if (m := _KIND.fullmatch(name)) and (t := actions.resolve(m[1], _KINDS[m[2]])):
        return t, True  # otherwise "app" may belong to the name: "what's app"
    if m := _AR_KIND.fullmatch(name):
        return actions.resolve(m[2], _KINDS[m[1]]), True
    return actions.resolve(name), False


def _open(st: _State, name: str, verb: str = "open", plain: bool = False) -> Step | None:
    """plain: the verb was open, launch or start. "Bring up the numbers" and "go to the edge" don't name a missing app."""
    t, sure = _target(name)
    if t is None and plain:
        bare = re.sub(r" (?:app|application|program|browser)$|^(?:the |my )+|^(?:تطبيق|برنامج|متصفح) ", "", name.strip())
        t = actions.heard(bare)
        # a real app that isn't here: she says so, or finds it in an unusual place
        if t is None and (bare == name.strip() or _KIND.fullmatch(name) or _AR_KIND.fullmatch(name)) and (known := actions.missing(bare)):
            st.opened, st.site, st.app = True, False, known
            return st.step("open", name=known, known=True)
    if t is None or (not sure and t.name in NEEDS_APP_WORD):
        return None
    if verb == "show" and (t.name in ASKS_FOR_CONTENT or t.kind == "site" or t.name == "Desktop"):
        return None
    if verb == "run" and ((t.kind != "app" and t.name != "YouTube") or (t.name in ("Music", "Podcasts") and not sure)):
        return None  # "start the music" wants to hear it, not to see the app
    st.site, st.opened = t.kind == "site", True
    st.app = {"app": t.name, "folder": "Finder"}.get(t.kind) or actions.browser_name()
    if t.kind == "site":
        return st.step("open", name=t.name, url=t.where)
    return st.step("open", name=t.name)


def _app(name: str) -> str | None:
    """The app a window command names, or None. "it", "this" and "the window" are handled before this."""
    name = re.sub(r"^(?:all of |(?:the |my )?(?:whole|entire) )(?=\S)| (?:كله|كلها|كامل|كامله|بالكامل)$", "", name)       # "close the whole Google"
    if re.fullmatch(r"(?:the )?(?:google|chrome)(?: thing| window)?|(?:ال)?(?:قوقل|جوجل|كروم)", name) and (t := actions.resolve("google chrome", ("app",))):
        return t.name                                    # no window is called Google: the browser is meant
    if (bare := re.sub(r" (?:window|app)$", "", name)) != name:
        bare = re.sub(r"^(?:(?:the|my) )+", "", bare)    # "the cursor app" is the app, "the cursor" alone is the arrow (A_THING)
    t, _ = _target(bare)
    return t.name if t and t.kind == "app" else None


_NOT_A_SEARCH = re.compile(
    r"\b(?:and|my|then|tell|send|book|buy|open|reply|summari[sz]e|i|yesterday|last|earlier)\b"
    r"|\bو(?:قل|رسل|ارسل|احجز|اشتر|افتح|اعط|عط|خبر|شوف|لخص|رد)|\b(?:رحلتي|ايميلي|طلبي|حجزي|موعدي|حق[يت]\w*)\b")


def _site(name: str, said_tab: bool = False) -> str | None:
    """The site whose tab is meant. "Close X" and "close Google" could be anything, so for these two the word tab has to be said."""
    t = actions.resolve(re.sub(r"^(?:the |my )+", "", name.strip()), ("site",))
    return t.name if t and t.name in actions.SITES and (said_tab or t.name not in ("X", "Google") or name.strip() in ("تويتر", "twitter")) else None


_POINTERS = {"it", "this", "that", "him", "her", "them", "me", "هذا", "هذي"}


def _search(st: _State, where: str, what: str) -> Step | None:
    # only a plain phrase to look up: "my flight" or "... and tell me" wants an answer, not a results page
    if len(what.split()) > 8 or _NOT_A_SEARCH.search(what) or what in _POINTERS:
        return None
    q = urllib.parse.quote_plus(what)
    st.site, st.opened, st.app = True, True, actions.browser_name()
    if where == "YouTube":
        return st.step("open", name="YouTube", url="https://www.youtube.com/results?search_query=" + q)
    return st.step("open", name="Google", url="https://www.google.com/search?q=" + q)


# ---- the grammar ----
# a rule: a pattern for a whole clause, and a function that gives one Step, a list of them, or None
_RULES: dict[str, list[tuple[re.Pattern, Any]]] = {"en": [], "ar": []}


def _rule(lang: str, *patterns: str):
    def add(fn):
        _RULES[lang] += [(re.compile(p), fn) for p in patterns]
        return fn
    return add


_IT = r"(?:it|this|that|(?:the |this |that |my |current )*window|(?:the |this |that )app)"
_SCREENS = r"(?:screen|display|monitor)"


def _which(name: str | None) -> tuple[bool, str]:
    """(understood, app name). The name is "" for "it" and "the window", else an app that must exist."""
    if not name or re.fullmatch(_IT + "|page", name):
        return True, ""
    app = _app(name)
    return app is not None, app or ""


def _just_opened(st: _State) -> str:
    """The app she opened a moment ago: "close it" means that one, also while the window from before is still in front."""
    if st.app or st.opened or not st.last or st.last.op != "open" or st.age is None or st.age > 15:
        return ""
    app = _app(str(st.last.args.get("name") or st.last.args.get("app") or "")) or ""
    return "" if app in actions.BROWSERS or app == st.front else app


def _tab_just_made(st: _State) -> bool:
    """A new tab was asked for a moment ago and nothing else since: "close it" is that tab, not the window with all the others."""
    return bool(not st.app and not st.opened and _last_op(st, "tab") and st.last.args.get("act") == "new" and st.age is not None and st.age <= 15 and st.in_browser())


def _win(op: str, who: str | None, st: _State) -> Step | None:
    ok, app = _which(who)
    return st.window(op, app) if ok else None


# the clock, the date, the battery
@_rule("en", r"(?:(?:tell me |do you know |you know )?(?P<t>what time (?:is it|it is)|(?:what's |what is )?the time|what's the time|what is the time)|"
             r"(?:tell me )?(?P<d>what day (?:is it|is today|it is)|(?:what's|what is) (?:the date|today's date|today|the day)|what date is it)|"
             r"(?P<b>(?:what's|what is|how's|how is|check) (?:my |the )?battery(?: level| percentage| percent| at| like)?|battery(?: level| percentage)?|"
             r"how much (?:battery|charge)(?: (?:do (?:i|we|you) have|is there|is|have i got))?(?: left)?|"
             r"(?:is|are) (?:my |the )?(?:mac|macbook|laptop|battery|computer) (?:charging|plugged in)|am i (?:charging|plugged in)))(?: today| left)?")
def _tell(m, st):
    return st.step("tell", what="time" if m["t"] else "date" if m["d"] else "battery")


@_rule("ar", r"(?P<t>كم (?:صارت )?الساعه|الساعه كم|وش الوقت|كم الوقت)|(?P<d>(?:وش|ايش|اي) (?:يوم )?(?:اليوم|التاريخ|تاريخ اليوم)|اليوم (?:وش|ايش|كم)|كم التاريخ|كم تاريخ اليوم)|"
             r"(?P<b>كم (?:صارت )?(?:البطاريه|الشحن|شحن الماك|بطاريه الماك)|(?:البطاريه|الشحن) كم|كم باقي (?:في |ب)?(?:البطاريه|الشحن|شحن))(?: اليوم)?")
def _ar_tell(m, st):
    return st.step("tell", what="time" if m["t"] else "date" if m["d"] else "battery")


_N = r"(?:\d{1,4}(?:\.\d+)?|half an|an?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty five)"
_FOR_TIME = re.compile(r"(?i)\b(?:timer|countdown|remind|alarm)\b|مؤقت|موقت|تايمر|منبه|ذكرن|ذكرين|نبهن|نبهين")
_IN_TIME = re.compile(r"(?i)^\W*(?:please )?(?:let me know in|give me)\s+(?P<n>[\w-]+ (?:seconds?|minutes?|hours?))(?: on the clock)?\W*$")
_HALF = re.compile(r"(?i)\b(?P<n>an?|one|two|three|\d{1,3}) (?:(?P<u>hour|minute)s? and a half|and a half (?P<v>hour|minute)s?)\b|(?<!\w)(?P<a>ساع[ةه]|دقيق[ةه]) و ?نص(?!\w)")
_BETWEEN = re.compile(r"(?i)\b(number (?:between|from) \w+) and (?=\w+\W*$)(\b)")


_WORDY = re.compile(rf"(?i)\b(?:(?:{'|'.join(_TENS)})[ -](?:{'|'.join(list(_ONES)[1:10])})|{'|'.join(sorted([*_TENS, *_ONES], key=len, reverse=True))})\b")
_WORDY_LONG = re.compile(_WORDY.pattern + r"(?=(?: and a half)?[ -](?:seconds?|secs?|minutes?|mins?|hours?)\b)")       # not "call one of them"
_SUM_WORDS = re.compile(rf"(?i)^\W*(?:what'?s|what is|how much is|calculate)\s+{_WORDY.pattern[4:]}\s+(?:times|plus|minus|divided by|multiplied by)\s+{_WORDY.pattern[4:]}\W*$")


def _said_number(w: str) -> int:
    return sum(_TENS.get(x) or _ONES[x] for x in re.split(r"[ -]", w.lower()))


def _whole_minutes(m) -> str:
    """"an hour and a half" -> "90 minutes"."""
    if m["a"]:
        return "90 دقيقة" if m["a"].startswith("س") else "90 ثانية"
    n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}.get(m["n"].lower()) or int(m["n"])
    return f"{n * 60 + 30} {'minutes' if (m['u'] or m['v']).lower() == 'hour' else 'seconds'}"


_LONG = rf"(?P<n>{_N})[ -]?(?P<u>seconds?|secs?|minutes?|mins?|hours?)"
_AR_LONG = r"(?P<n>\d{1,4}|نص|ربع|خمس|عشر)? ?(?P<u>ثانيه|ثواني|دقيقتين|دقيقه|دقايق|دقائق|ساعتين|ساعه|ساعات)"


def _later(st, m, about: str = ""):
    long = quick_answers.minutes(m["n"], m["u"])
    about = (about or "").strip(" .,")
    if not long or not 0.15 <= long <= 24 * 60 or st.opened or re.search(r"\b(?:and|then|every|each|also|if|when|unless)\b|كل |واذا| لما ", about):
        return None
    if about and st.ar and not st.away:
        return None                                     # it would have to be said back in other words: "أكلم أمي" -> "تكلم أمك"
    return st.step("tell", what="timer", minutes=round(long, 3), **({"about": about} if about else {}))


@_rule("en", rf"(?:(?:set|start|put|make|give|i need|i want)(?: me)?(?: on)? (?:a |an |the )?)?(?:timer|alarm|countdown) (?:for |of |in )?{_LONG}(?: from now)?", rf"(?:set|start|put|make)(?: me)?(?: on)? (?:a |an )?{_LONG}(?:'s)? (?:timer|countdown)", rf"(?:wake|remind) me in {_LONG}")
def _timer(m, st):
    return _later(st, m)


@_rule("en", r"(?:cancel|stop|kill|clear|delete|turn off|end|forget) (?:the |my |that )?(?:timer|countdown)|(?P<left>how (?:much time|long|many minutes)(?: is| do i have)?(?: left| remaining) (?:on|in|for) (?:the |my )?(?:timer|countdown)|(?:what's|what is|check|how's|how is) (?:the |my )?timer(?: at)?)")
def _timer_now(m, st):
    return st.step("tell", what="timer_left" if m["left"] else "timer_off") if not st.opened else None


@_rule("ar", r"(?:الغي?|وقفي?|شيلي?|كنسلي?|سكري?|طفي?) (?:ال)?(?:مؤقت|موقت|تايمر)|(?P<left>كم (?:باقي|بقي|بقى) (?:على |علي |في |ب)?(?:ال)?(?:مؤقت|موقت|تايمر))")
def _ar_timer_now(m, st):
    return st.step("tell", what="timer_left" if m["left"] else "timer_off") if not st.opened else None


@_rule("en", rf"remind me in {_LONG} (?:to|about|that) (?P<w>.+)", rf"remind me (?:to|about|that) (?P<w>.+) in {_LONG}")
def _remind(m, st):
    return _later(st, m, m["w"])


@_rule("ar", rf"(?:(?:حط|حطي|شغل|شغلي|سو|سوي)(?: لي)? )?(?:مؤقت|موقت|تايمر|منبه) (?:ل|بعد )?{_AR_LONG}")
def _ar_timer(m, st):
    return _later(st, m)


@_rule("ar", rf"(?:ذكرني|ذكريني|نبهني|نبهيني) بعد {_AR_LONG}(?: (?P<w>.+))?")
def _ar_remind(m, st):
    return _later(st, m, m["w"] or "")


# Reminders at a time of the clock, and the calendar. While Claude can be asked, only a sentence that leaves nothing open is done here: what has a
# second reading ("the meeting at 5", "call her at 5", a five that may be morning) is Claude's.
_LEFT_OPEN = re.compile(r"\b(?:it|its|this|that|these|those|them|they|him|his|her|he|she|there|here|someone|something|anything|everything|stuff|things?|ones?|today|tomorrow|tonight|yesterday|before|after|until|till|or|but|about|again|instead|next|last|"
                        r"week|weeks|weekend|month|morning|afternoon|evening|night|at|by|from|every\w*|because|so|please|also|am|pm|hours?|minutes?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|remind|remember|actually|wait|sorry|no|not|don't|never|which|what|who|how|why|where)\b"
                        r"|(?:^| )(?:هذا|هذي|هذه|ذاك|ذيك|هناك|هنا|شي|شيء|اشياء|اليوم|بكره|بكرا|امس|قبل|بعد|بعدين|لين|او|بس|لكن|عن|مره|الاسبوع|الشهر|الصبح|الظهر|العصر|المغرب|العشا|الليل|بالليل|الساعه|لو|وش|كيف|ليش|لا|مو|كل|اله|لها|له|معه|معها|عليه|عليها|فيه|فيها|منه|منها|ذكريني|والله|اقصد|انتظري?|يوم)(?= |$)")
# "to watch the match at 9": at nine, or before it?
_HAPPENS = re.compile(r"\b(?:meeting|flight|show|game|match|appointment|dentist|doctor|class|interview|lesson|party|dinner|lunch|breakfast|movie|film|train|bus|concert|exam|test|reservation|event|session|webinar|zoom|pick|be|leave|go|catch|join|attend|watch|meet|see|prayer|wedding|call with|deadline)\b")
_NEEDS_MORE = re.compile(r"(?:.* )?(?:to|the|a|an|and|with|of|for|my|your|in|on|و|في|على|علي|مع|ال|من|الي|ان)|(?:call|buy|send|check|ask|pay|get|take|bring|text|email|book|order|tell|give|pick|finish|open|close|write|read|see|fix|make|do|put|اتصل|اشتري|ارسل|اسال|ادفع|اجيب|اخذ|اكلم|اقول|احجز|اطلب|افتح|اكتب|اسوي)")


def _clear_time(at: str, g: dict, about: str, said: str) -> bool:
    """While Claude is there: is this one time and one thing, however it is read?"""
    if about and (_LEFT_OPEN.search(about) or _NEEDS_MORE.fullmatch(about) or len(about.split()) > 12) or "about" in g.get("by", ""):
        return False
    if about and g.get("late") and _HAPPENS.search(about):
        return False
    if g.get("p") or g["h"] in ("noon", "midnight") or re.match(r"(?:0|1[3-9]|2\d)", g["h"]):
        return True                                      # the half of the day was said
    hour = int(at[11:13])
    if not about:
        return bool(re.match(r"wake|صح|قوم", said)) and 4 <= hour <= 11     # "set an alarm for 7" may be tonight
    return 8 <= hour <= 17 and hour != 12 if g.get("d") or g.get("d2") else at[:10] == quick_answers.dt.datetime.now().strftime("%Y-%m-%d")


def _his_words(step: Step, text: str) -> Step:
    """Puts the words of a reminder, or of a search on a page, back as they were said: the rules read them in small letters and with simplified Arabic."""
    key = "text" if step.op == "short" else "about"
    about, words = step.args.get(key), text.split()
    if step.op not in ("tell", "short") or not about:
        return step
    n = len(about.split())
    for i in range(len(words) - n, -1, -1):
        if norm(own := " ".join(words[i:i + n]).strip(" .,،!?؟")) == about:
            return Step(step.op, {**step.args, key: own})
    return step


_AT = r"(?P<h>\d{1,2}(?:[:.]\d{2})?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midnight)(?: o'?clock)?(?: ?(?P<p>a\.?m\.?|p\.?m\.?|in the (?:morning|afternoon|evening)|at night|tonight|this (?:morning|afternoon|evening)))?"
_DAY = r"(?P<d>today|tomorrow|tonight)"
_AR_AT = r"(?:(?P<d>اليوم|بكره|بكرا) )?الساعه (?P<h>\d{1,2}(?:[:.]\d{2})?|وحده|واحده|ثنتين|ثلاث|اربع|خمس|ست|سبع|ثمان|تسع|عشر|احدعش|اثنعش)(?:ه|يه)?(?P<q> ونص| و نص| وربع| و ربع| الا ربع)?(?: (?P<p>الصبح|صباحا|الفجر|الظهر|العصر|المغرب|العشا|المسا|مساء|بالليل|الليل))?(?: (?P<d2>اليوم|بكره|بكرا))?"


def _at_clock(st, m, wake: bool = False) -> Step | None:
    g = m.groupdict()
    about = (g.get("w") or "").strip(" .,")
    if st.opened or re.search(r"\b(?:and|then|every|each|also|if|when|unless|not)\b|كل |واذا| لما |(?:^| )لا ", about):
        return None
    at = quick_answers.at_clock(g["h"], g.get("p") or "", " ".join(filter(None, (g.get("d"), g.get("d2")))), g.get("q") or "", wake)
    if at and not st.away:
        late = bool(about) and m.end("w") < m.end("h")   # the time comes after the thing
        if not _clear_time(at, {**g, "late": late, "by": m[0][:m.start("w")].split()[-1] if about and not st.ar else ""}, about, m[0]):
            return None
        if about and st.ar:
            return st.step("tell", what="at", at=at, about=about, quote=True)
    return st.step("tell", what="at", at=at, **({"about": about} if about else {})) if at else None


@_rule("en", rf"remind me (?:{_DAY} )?at {_AT}(?: (?P<d2>today|tomorrow))? (?:to|about|that) (?P<w>.+)", rf"remind me (?:(?P<d2>today|tomorrow) )?(?:to|about|that) (?P<w>.+?) (?:{_DAY} )?at {_AT}", rf"remind me (?:to|about|that) (?P<w>.+?) at {_AT} {_DAY}")
def _remind_at(m, st):
    return _at_clock(st, m)


@_rule("en", rf"(?:wake me(?: up)?|(?:set|put|make)(?: me)? (?:an?|the|my) alarm) (?:{_DAY} )?(?:at|for) {_AT}(?: (?P<d2>today|tomorrow))?", rf"wake me(?: up)? at {_AT} {_DAY}")
def _wake_at(m, st):
    return _at_clock(st, m, wake=True)


@_rule("ar", rf"(?:ذكرني|ذكريني|نبهني|نبهيني) {_AR_AT} (?P<w>.+)")
def _ar_remind_at(m, st):
    return _at_clock(st, m)


@_rule("ar", rf"(?:صحني|صحيني|قومني|قوميني|(?:حط|حطي|سو|سوي)(?: لي)? منبه) (?:على )?{_AR_AT}")
def _ar_wake_at(m, st):
    return _at_clock(st, m, wake=True)


@_rule("en", r"(?:what's|what is|show me what's|tell me what's) (?:on|in) my (?:calendar|schedule)(?: for)?(?: (?P<d>today|tomorrow))?", r"(?:what do i have|do i have (?:anything|something|any (?:meetings|appointments)))(?: (?:on|planned|scheduled))? (?P<d>today|tomorrow)", r"what(?:'s| is) my (?:calendar|schedule)(?: like)?(?: for)?(?: (?P<d>today|tomorrow))?")
def _agenda(m, st):
    return st.step("tell", what="agenda", day=m["d"] or "today") if not st.opened else None


@_rule("ar", r"وش (?:عندي|في تقويمي|في التقويم)(?: (?P<d>اليوم|بكره|بكرا))", r"(?:عندي شي|عندي مواعيد|وش مواعيدي) (?P<d>اليوم|بكره|بكرا)")
def _ar_agenda(m, st):
    return st.step("tell", what="agenda", day="today" if m["d"] == "اليوم" else "tomorrow") if not st.opened else None


# ---- small answers: the time in a city, days and dates, one measure in another ----
@_rule("en", r"what time is it(?: (?:right )?now)? in (?P<c>[a-z]+(?: [a-z]+){0,2}?)(?: (?:right )?now)?|what(?:'s| is) the time(?: (?:right )?now)? in (?P<c2>[a-z]+(?: [a-z]+){0,2}?)(?: (?:right )?now)?")
@_rule("ar", r"(?:كم الساعه|الساعه كم)(?: الحين)? (?:في |ب)(?P<c>\S+(?: \S+)?)(?P<c2>)")
def _time_there(m, st):
    city = re.sub(r" الحين$", "", m["c"] or m["c2"])
    return st.step("tell", what="city", zone=z, city=city) if not st.opened and (z := quick_answers.zone(city)) else None


_MONTH = "|".join(sorted(quick_answers._MONTHS, key=len, reverse=True))
_DATE = rf"(?:(?P<m>{_MONTH}) (?:the )?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?|(?:the )?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<m2>{_MONTH}))(?:,? (?P<y>20\d\d))?"


@_rule("en", rf"how many days (?:(?:are )?(?:left )?(?:until|till|to|before)|(?:are )?left (?:until|till|to)) {_DATE}(?P<k>)", rf"(?:what|which) (?:day|weekday|day of the week) (?:is|falls on) {_DATE}|what day of the week is {_DATE.replace('?P<', '?P<x')}")
@_rule("ar", rf"كم (?:يوم )?باقي (?:علي |ل|الي |لين )?(?:يوم )?{_DATE}(?P<k>)", rf"(?:وش|اي) يوم (?:يصير |يوافق )?{_DATE}")
def _that_day(m, st):
    g = {k.lstrip("x"): v for k, v in m.groupdict().items() if v is not None}
    day = quick_answers.day_named(g.get("m") or g.get("m2") or "", g.get("d") or g.get("d2") or "0", g.get("y") or "")
    return st.step("tell", what="day", day=day, **({"count": True} if "k" in g else {})) if day and not st.opened and (day >= quick_answers.dt.datetime.now().strftime("%Y-%m-%d") or "k" not in g) else None


_MEASURE = "|".join(sorted((re.escape(u) for u in quick_answers.MEASURES), key=len, reverse=True))
_SO_MANY = r"(?P<x>\d{1,7}(?:\.\d{1,4})?)"


@_rule("en", rf"(?:(?:what(?:'s| is)|convert|how much is) )?{_SO_MANY} (?:degrees )?(?P<a>{_MEASURE}) (?:in|to|into) (?:degrees )?(?P<b>{_MEASURE})", rf"how many (?P<b>{_MEASURE}) (?:is|are|are in|in) {_SO_MANY} (?:degrees )?(?P<a>{_MEASURE})")
@_rule("ar", rf"(?:(?:حولي?|كم) )?{_SO_MANY} (?:درجه )?(?P<a>{_MEASURE}) (?:ل|الي |ب|كم |كم يطلع )(?:ال)?(?P<b>{_MEASURE})", rf"كم (?P<b>{_MEASURE}) (?:في |ب|ال)?{_SO_MANY} (?:درجه )?(?P<a>{_MEASURE})")
def _other_measure(m, st):
    return st.step("tell", **{"what": "unit", "x": float(m["x"]), "from": m["a"], "to": m["b"]}) if not st.opened and quick_answers.turned(float(m["x"]), m["a"], m["b"]) is not None else None


_NOW = r"(?: (?:right now|now|today|outside|like|out there|please))*"


@_rule("en", rf"(?:(?:tell me |check )?(?:what's|what is|how's|how is|whats) the (?:weather|temperature)|(?:check |tell me |show me )?the weather|weather)(?: like)?(?P<d> tomorrow)?(?: (?:in|for) (?P<c>(?!the\b|my\b|here)[a-z' -]{{3,30}}?))?(?P<d2> tomorrow)?{_NOW}", rf"how (?:hot|cold|warm) is it(?: in (?P<c>(?!the\b|my\b|here)[a-z' -]{{3,30}}?))?{_NOW}")
def _weather(m, st):
    g = m.groupdict()
    return st.step("tell", what="weather", **({"day": "tomorrow"} if g.get("d") or g.get("d2") else {}), **({"city": g["c"].strip()} if g.get("c") else {}))


@_rule("en", r"(?:will|is) it (?:going to |gonna )?rain(?:ing)?(?: (?P<d>tomorrow|today))?|do i need an umbrella(?: (?P<d2>tomorrow|today))?")
def _rain(m, st):
    return st.step("tell", what="rain", **({"day": "tomorrow"} if "tomorrow" in (m["d"], m["d2"]) else {}))


@_rule("ar", r"(?:كيف|وش|شلون|كم) (?:ال)?(?:جو|طقس|حراره|درجه الحراره)(?: (?:برا|الحين|اليوم))*(?P<d> بكره?)?", r"(?:ال)?(?:جو|طقس)(?: (?:اليوم|الحين))?(?P<d> بكره?)?", r"(?P<r>(?:بيجي |فيه |بتمطر|هل ستمطر|تمطر)(?:مطر)?)(?: اليوم)?(?P<d> بكره?)?")
def _ar_weather(m, st):
    g = m.groupdict()
    return st.step("tell", what="rain" if g.get("r") else "weather", **({"day": "tomorrow"} if g.get("d") else {}))


@_rule("en", r"what (?:song|track|music) is (?:this|that|playing|it)(?: called)?(?: (?:right )?now)?|(?:what's|what is) (?:this song|that song|playing|this song called|the name of (?:this|the) song|the song)(?: (?:right )?now)?|who (?:sings|is singing|made) (?:this|that|it)(?: song)?|who is this (?:song )?by|(?:what's|what is) (?:the )?(?:song )?name of this song")
def _what_song(m, st):
    return st.step("tell", what="playing") if not st.opened else None


@_rule("ar", r"(?:وش|ايش|ما) (?:اسم )?(?:هال|هذي ال|ال)\s?اغنيه(?: هذي)?|(?:مين|من) (?:يغني|المغني)(?: هذي)?|وش (?:شغال|اسم الاغنيه)(?: الحين)?")
def _ar_what_song(m, st):
    return st.step("tell", what="playing") if not st.opened else None


@_rule("en", r"how much (?:storage|space|disk space|free space)(?: (?:do i have|is|have i got|is there))?(?: (?:left|free|available))?(?: on (?:my|the|this) (?:mac|disk|laptop|computer))?|(?:check|what's|what is) my (?:storage|disk space|free space)")
def _space(m, st):
    return st.step("tell", what="space")


@_rule("ar", r"كم (?:باقي |فاضي )?(?:لي |عندي )?(?:مساحه|من المساحه|المساحه)(?: (?:باقيه|فاضيه|بالماك|في الماك|عندي))*")
def _ar_space(m, st):
    return st.step("tell", what="space")


_WIFI = r"(?:the |my )?(?:wifi|wi-fi|wi fi)"


@_rule("en", rf"(?:turn|switch) (?P<a>on|off) {_WIFI}", rf"(?:turn|switch) {_WIFI} (?P<a>on|off)", rf"(?:disable|disconnect)(?: from)? (?P<off>{_WIFI})", rf"enable (?P<on>{_WIFI})", rf"is {_WIFI} (?:on|off|connected|working)")
def _wifi(m, st):
    g = m.groupdict()
    want = True if g.get("on") or g.get("a") == "on" else False if g.get("off") or g.get("a") == "off" else None
    return st.step("tell", what="wifi", **({} if want is None else {"on": want}))


@_rule("ar", r"(?P<on>شغل|شغلي|افتح|افتحي) (?:ال)?واي ?فاي", r"(?P<off>طف|طفي|سكر|سكري|اقفل|اقفلي) (?:ال)?واي ?فاي", r"(?:ال)?واي ?فاي (?:شغال|طافي|شابك)")
def _ar_wifi(m, st):
    g = m.groupdict()
    return st.step("tell", what="wifi", **({"on": True} if g.get("on") else {"on": False} if g.get("off") else {}))


_ASK = r"(?:what's |what is |whats |how much is |calculate |tell me )?"
_NUM = r"(-?\d{1,12}(?:,\d{3})*(?:\.\d+)?)"


@_rule("en", rf"{_ASK}{_NUM} ?(?P<o>times|x|\*|multiplied by|plus|\+|minus|-|divided by|over|/) ?{_NUM}", rf"{_ASK}{_NUM} ?(?:%|percent|per cent) (?P<p>of|off) {_NUM}", rf"(?:what's |what is )?half (?P<h>of) {_NUM}")
def _sum(m, st):
    g, nums = m.groupdict(), [float(x.replace(",", "")) for x in re.findall(r"(?<![\d.])-?\d[\d,]*(?:\.\d+)?", re.sub(r"(?<=\d) ?- ?(?=\d)", " minus ", m[0]))]
    if g.get("h") and len(nums) == 1:
        return st.step("tell", what="sum", of=m[0], **{"is": nums[0] / 2})
    if len(nums) != 2:
        return None
    a, b = nums
    if g.get("p"):
        return st.step("tell", what="sum", of=m[0], **{"is": a * b / 100 if g["p"] == "of" else b - a * b / 100})
    o = g["o"]
    if o in ("over", "/") and (not re.match(r"what|how much|calc", m[0]) or b == 0) or o == "divided by" and b == 0 or o == "-":
        return None                                     # "24/7", "9-11"
    return st.step("tell", what="sum", of=m[0], **{"is": a * b if o in ("times", "x", "*", "multiplied by") else a + b if o in ("plus", "+") else a - b if o in ("minus", "-") else a / b})


@_rule("ar", r"كم (?:يساوي |يطلع )?(?P<a>\d{1,9}) ?(?P<o>ضرب|في|زايد|زائد|جمع|ناقص|تقسيم|على|علي|قسمه) ?(?P<b>\d{1,9})")
def _ar_sum(m, st):
    a, b, o = int(m["a"]), int(m["b"]), m["o"]
    if o in ("تقسيم", "على", "علي", "قسمه") and not b:
        return None
    return st.step("tell", what="sum", of=m[0], **{"is": a * b if o in ("ضرب", "في") else a + b if o in ("زايد", "زائد", "جمع") else a - b if o == "ناقص" else a / b})


@_rule("en", r"(?:flip|toss) a coin(?: for me)?|heads or tails|(?P<r>roll (?:a |the )?(?:dice|die))(?: for me)?|(?:pick|give me|choose|say) a (?:random )?number (?:between|from) (?P<a>\d{1,6}) (?:and|to) (?P<b>\d{1,6})")
def _dice(m, st):
    if m["a"]:
        a, b = sorted((int(m["a"]), int(m["b"])))
        return st.step("tell", what="number", low=a, high=b)
    return st.step("tell", what="number", low=1, high=6) if m["r"] else st.step("tell", what="coin")


_PANE = {"wi-fi": "wifi", "wi fi": "wifi", "wifi": "wifi", "network": "wifi", "bluetooth": "bluetooth", "sound": "sound", "audio": "sound", "display": "display", "screen": "display", "battery": "battery",
         "notification": "notification", "notifications": "notification", "keyboard": "keyboard", "wallpaper": "wallpaper", "privacy": "privacy", "focus": "focus", "accessibility": "accessibility",
         "do not disturb": "focus", "camera": "camera", "microphone": "microphone", "mic": "microphone", "screen recording": "recording"}


@_rule("en", rf"(?:open|show|go to)(?: me)? (?:the |my )?(?P<p>{'|'.join(_PANE)}) (?:settings|preferences)")
def _open_pane(m, st):
    return st.step("pane", name=_PANE[m["p"]])


@_rule("ar", r"(?:افتح|افتحي)(?: لي)? (?:اعدادات|ضبط) (?:ال)?(?P<p>واي ?فاي|بلوتوث|صوت|شاشه|بطاريه|كيبورد|خلفيه|خصوصيه|تركيز|كاميرا|مايك|ما?يكروفون|تسجيل (?:ال)?شاشه|اشعارات|تنبيهات|تسهيلات(?: الاستخدام)?|عدم الازعاج)")
def _ar_open_pane(m, st):
    more = {"تسجيل": "recording", "تسهيلات": "accessibility", "عدم": "focus", "اشعارات": "notification", "تنبيهات": "notification", "كاميرا": "camera", "مايك": "microphone", "مايكروفون": "microphone", "ميكروفون": "microphone"}
    return st.step("pane", name=more.get(m["p"].split()[0]) or {"بلوتوث": "bluetooth", "صوت": "sound", "شاشه": "display", "بطاريه": "battery", "كيبورد": "keyboard", "خلفيه": "wallpaper", "خصوصيه": "privacy", "تركيز": "focus"}.get(m["p"], "wifi"))


# windows
@_rule("en", r"(?:(?:make|put|get|turn|set|take|show|open)(?: (?P<w>.+?))? )?(?:to |into |in |on |go |go to |be )?(?:a )?full screen(?: mode)?",
       r"(?:go |go to |go into |enter |switch to )(?:full screen)(?: mode)?", r"full screen(?: mode)? (?P<w>.+)",
       r"expand (?P<w>.+?) to full screen")
def _fullscreen(m, st):
    who = m.groupdict().get("w")
    if who and m.group(0).startswith("open") and _app(who):
        return [_open(st, who), st.window("fullscreen")]
    return _win("fullscreen", who, st)


@_rule("en", r"(?:exit|leave|get out of|close|stop|end|quit|turn off|out of|no|no more|not|cancel|go out of)(?: the)? full screen(?: mode)?",
       r"(?:take|get|bring) (?P<w>.+?) out of full screen(?: mode)?", r"make (?P<w>.+?) not full screen", r"un ?full screen(?: (?P<w>.+))?")
def _exit_full(m, st):
    return _win("exit_fullscreen", m.groupdict().get("w"), st)


@_rule("en", r"(?:maximi[sz]e|max out)(?: (?P<w>.+))?", r"make (?P<w>it|this|the window|this window) (?:big|as big as possible|fill the (?:whole )?screen)",
       r"fill the (?:whole )?screen(?: with (?P<w>.+))?")
def _maximize(m, st):
    return _win("maximize", m.groupdict().get("w"), st)


@_rule("en", r"minimi[sz]e(?: (?P<w>.+))?")
def _minimize(m, st):
    return _win("minimize", m["w"], st)


@_rule("en", r"(?:un ?minimi[sz]e|restore) (?P<w>.+)", r"bring back (?P<w>.+)", r"bring (?P<w>.+?) back(?: up)?")
def _restore(m, st):
    if m.group(0).startswith("bring") and re.fullmatch(_IT, m["w"]) and not (
            _last_op(st, "window") and st.last.args.get("op") == "minimize"):
        return None  # "bring it back" is only clear right after something was minimized
    if m["w"] in ("page", "the page"):
        return None
    return _win("restore", m["w"], st)


@_rule("en", rf"(?P<v>put|move|snap|send|tile|push|throw|stick|place)(?: (?P<w>.+?))? (?:(?:to|on|onto|over to|at|in|into) )?(?:the )?"
             rf"(?P<s>left|right|top|bottom|center|centre|middle)(?P<h>(?: hand)?(?: half| side)?(?: of (?:the |my )?{_SCREENS})?)",
       r"(?P<s>center|centre) (?P<w>it|this|that|the window|this window)", r"(?P<s>left|right|top|bottom) half")
def _tile(m, st):
    g = m.groupdict()
    if g.get("w") in ("this", "that") and not ("half" in (g.get("h") or "") and st.front not in CANVAS) or (g.get("w") in ("it", None) and st.front in CANVAS and not st.app):
        return None  # in a drawing app that is a shape, not a window
    if not g.get("h") and g.get("v") and (m["s"] in ("top", "bottom") or (not g["w"] and g["v"] not in ("snap", "tile"))):
        return None  # "put it on top", "move left"
    side = {"centre": "center", "middle": "center"}.get(m["s"], m["s"])
    return _win(side, m.groupdict().get("w"), st)


@_rule("en", rf"(?:put|move|send|push|throw|bring) (?P<w>.+?) (?:to|on|onto|over to) (?:the |my )?(?:other|next|second|external|big) {_SCREENS}")
def _display(m, st):
    return _win("next_display", m["w"], st)


def _goes_on(st: _State, name: str | None) -> bool:
    """"It" is the window only when she has just done something with it; otherwise the window or its app has to be named."""
    return bool(name and name not in ("it", "that", "this")) or _last_op(st, "window")


@_rule("en", rf"(?:move|push|shift|slide|nudge|bring|pull) (?P<n>it|that|this|the window|this window|(?:the |my )?\w+ window) (?:(?P<a>{_AMOUNT}) )?(?:to the )?(?P<d>left|right|up|down)(?: (?P<b>{_AMOUNT}))?",
       rf"(?:(?P<a>{_AMOUNT}) )?(?:to the )?(?:more )?(?P<d>left|right|up|down)(?: (?P<b>{_AMOUNT}))?")
def _nudge_window(m, st):
    g = m.groupdict()
    amount, name = g["a"] or g["b"], g.get("n")
    if not _goes_on(st, name) or not (amount or g["d"] in ("up", "down")) or name in (None, "it", "that", "this") and st.front in CANVAS:
        return None                                  # "move it left" without "a bit" is the left half (_tile)
    ok, app = _which(name)
    return st.window("nudge_" + g["d"], app, by=_size(amount, 0.08, 0.15, 0.35)) if ok else None


@_rule("en", rf"make (?P<n>it|that|this|the window|this window|(?:the |my )?\w+ window) (?:(?P<a>{_AMOUNT}) )?(?P<d>bigger|larger|smaller)(?: (?P<b>{_AMOUNT}))?")
def _resize_window(m, st):
    if not _goes_on(st, m["n"]):
        return None
    ok, app = _which(m["n"])
    return st.window("shrink" if m["d"] == "smaller" else "grow", app, by=_size(m["a"] or m["b"], 0.1, 0.2, 0.5)) if ok else None


@_rule("en", r"(?:do|go in|move in|move like|go around in) (?:like )?(?:a|one) (?:big |large |small |little |full )?circle")
def _round(m, st):
    return st.window("circle") if _last_op(st, "window") else None


@_rule("ar", rf"(?:حرك|حركي|ود|ودي|ادفع|ادفعي|جيب|جيبي)(?P<n>ه|ها| النافذه)(?: (?P<a>{_AMOUNT}))? (?:على |ع |لل|لل?)?(?:ال)?(?P<d>يمين|يسار|فوق|تحت)(?: (?P<b>{_AMOUNT}))?")
def _ar_nudge_window(m, st):
    amount = m["a"] or m["b"]
    if not amount or m["n"].strip() != "النافذه" and (not _last_op(st, "window") or st.front in CANVAS):
        return None
    way = {"يمين": "right", "يسار": "left", "فوق": "up", "تحت": "down"}[m["d"]]
    return st.window("nudge_" + way, by=_size(amount, 0.08, 0.15, 0.35))


@_rule("ar", rf"صغر(?:ي)?(?:ها|ه| النافذه) (?P<a>{_AMOUNT})", r"صغر(?:ي)?(?P<a>)(?:ها|ه)", rf"(?P<up>كبر)(?:ي)?(?:ها|ه| النافذه) (?P<a>{_AMOUNT})")
def _ar_resize_window(m, st):
    if "النافذه" not in m.group(0) and (not _last_op(st, "window") or st.front in CANVAS):
        return None
    return st.window("grow" if m.groupdict().get("up") else "shrink", by=_size(m["a"], 0.1, 0.2, 0.5))


@_rule("ar", r"(?P<w>هز|رج|نطط|لف|دور)(?:ي)?(?:ها|ه| النافذه)(?: دايره| داير(?:ه)? كبيره)?")
def _ar_shake(m, st):
    if "النافذه" not in m.group(0) and not _last_op(st, "window"):
        return None
    return st.window({"هز": "shake", "رج": "shake", "نطط": "bounce"}.get(m["w"], "circle"))


# tabs and pages. "last tab" is left out: to some it means the previous one, to others the rightmost
@_rule("en", r"(?:(?:open|make|create|start|add|give me|get me) )?(?:(?:up )?(?:a|another|one more) )?new tab", r"(?:open|give me) another tab")
def _new_tab(m, st):
    return st.on_front("tab", act="new")


@_rule("en", r"(?:(?:open|make|give me) )?(?:a )?new window")
def _new_window(m, st):
    # elsewhere the same keys make a new mail, note or project
    return st.step("press", keys="cmd+n") if st.front in actions.BROWSERS | {"Finder", "Terminal", "iTerm"} and not st.opened else None


_CHATS = {"WhatsApp", "Messages", "Claude", "ChatGPT", "Telegram"}         # cmd+n begins a conversation there


@_rule("en", r"(?:(?:open|make|start|begin|create|give me) )?(?:a |another )?(?:new|fresh) (?:chat|conversation)")
def _new_chat(m, st):
    return st.step("press", keys="cmd+n") if st.front in _CHATS and not st.opened else None


@_rule("en", r"(?:close|shut)(?: (?:this|the|that|current|the current))? tab")
def _close_tab(m, st):
    return st.on_front("tab", act="close") if st.in_browser() or st.front in actions.TABBED else None


@_rule("en", r"(?:close|shut) (?:all |every )?(?:of )?(?:the |my )?other (?:browser )?tabs?", r"(?:close|shut) (?:all|every)(?: of)?(?: the| my)? tabs? (?:but|except)(?: for)? this(?: one| tab)?")
@_rule("ar", r"(?:سكر|قفل|غلق)ي? (?:باقي|بقيه) (?:ال)?(?:تبويبات|تابات)", r"(?:سكر|قفل|غلق)ي? (?:كل )?(?:ال)?(?:تبويبات|تابات) (?:الثانيه|الباقيه|الاخري)")
def _other_tabs(m, st):
    return st.on_front("tab", act="others") if st.in_browser() else None


@_rule("en", r"(?P<v>close|shut|go to|go back to|switch to|switch back to|jump to|show me|show|bring up|focus on)(?: the| my| that)? (?P<n>.+?) (?:browser )?(?:tab|page)")
def _site_tab(m, st):
    name = _site(m["n"], True)
    return st.step("site_tab", act="close" if m["v"] in ("close", "shut") else "show", name=name) if name else None


@_rule("en", r"(?:reopen|re-open|bring back|restore|undo)(?: (?:the|that|my|last|closed|closing|close|a))* tab(?: i (?:just )?closed)?")
def _reopen(m, st):
    return st.on_front("tab", act="reopen") if st.in_browser() else None


@_rule("en", r"(?:(?:go|switch|move|jump|skip|change) )?(?:to )?(?:the )?(?P<d>next|previous|prev) (?:browser )?tab(?: over)?",
       r"(?:go |move )?(?:one |a )tab (?:to the )?(?P<d>right|left|forward|back)", r"(?:go )?(?P<d>back|forward) (?:one|a) tab")
def _step_tab(m, st):
    return st.on_front("tab", act="next" if m["d"] in ("next", "right", "forward") else "previous")


@_rule("en", r"(?:(?:go|switch|move|jump|change)(?: over)? to |open |show me )?(?:the )?tab (?:number )?(?P<n>\w+)",
       r"(?:(?:go|switch|move|jump|change)(?: over)? to |open |show me )?(?:the )?(?P<n>first|second|third|fourth|fifth|sixth|seventh|eighth|ninth) tab")
def _tab_number(m, st):
    n = _ORDINAL.get(m["n"]) or _number(m["n"])
    return st.on_front("tab", act="number", n=n) if n and n <= 50 else None


@_rule("en", r"(?:(?:go|take me|get) )?(?P<d>back|forward)(?: (?:a|one|1|to the (?:previous|last)) page)?(?P<t> twice| two pages)?",
       r"(?:go to )?(?:the )?(?P<d>previous|next) page")
def _history(m, st):
    d, t = m["d"], m.groupdict().get("t")
    if d == "next" or not (st.in_browser() or (st.front == "Finder" and not st.opened)) or not (st.front or st.opened):
        return None  # "next page" is usually a button inside the page, not the browser's forward
    return st.on_front("page", act="forward" if d == "forward" else "back", **({"n": 2} if t else {}))


@_rule("en", r"(?:reload|refresh)(?: (?:it|this|that|the page|this page|the tab|this tab|the website|the site))?")
def _reload(m, st):
    return st.on_front("page", act="reload") if st.in_browser() else None


@_rule("en", r"(?:go to |click |select |focus )?(?:the )?(?:address|url) bar")
def _address(m, st):
    return st.step("press", keys="cmd+l") if st.front in actions.BROWSERS and not st.opened else None


# scrolling and zoom
_PAGES = r"(?:(?P<half>half a page|half page)|(?P<n>a|one|two|three|four|five|\d) (?:full |whole )?(?:page|screen)s?)"


def _scroll(st: _State, direction: str, g: dict) -> Step | None:
    pages = _size(g.get("a"), 0.25, 0.6, 2.0)
    if g.get("half"):
        pages = 0.5
    elif n := g.get("n"):
        pages = float(1 if n == "a" else _number(n) or 0)
    if t := g.get("times"):
        pages *= {"twice": 2}.get(t) or _number(t.split()[0]) or 0
    return st.on_front("scroll", dir=direction, pages=pages) if 0 < pages <= 10 else None


@_rule("en", rf"scroll(?: (?:the page|it|this))? (?P<end>all the way )?(?:over )?(?:to the )?(?P<d>left|right)(?: (?:by )?(?:(?P<a>{_AMOUNT})|{_PAGES}))?")
@_rule("ar", r"(?:(?:سكرول|مرر)ي?(?: الصفحه)?|حركي? الصفحه) (?:علي |الي |لل|ل)?(?:ال)?(?P<d>يمين|يسار)(?: (?P<a>شوي|كثير))?")
def _scroll_across(m, st):
    g, way = m.groupdict(), {"يمين": "right", "يسار": "left"}.get(m["d"], m["d"])
    if m[0] == "scroll left":
        return None                                      # these two words alone are left to Claude (tests/test_instant.py)
    return st.on_front("scroll", dir=way, to_end=True) if g.get("end") else _scroll(st, way, g)


_ON = r"(?:until|till|til) i (?:tell|say|ask)(?: (?:you|to|so|stop))*|non ?stop|without stopping"
_EVENLY = r"slowly|smoothly|slow|smooth|softly|gently|fast|quickly"


@_rule("en", rf"(?:keep|start|continue) (?:on )?scrolling(?: (?:the page|it|this))?(?: (?P<d>up|down))?(?: (?P<how>{_EVENLY}))?(?: (?:{_ON}))?",
       rf"(?:scroll|go|move)(?: (?:the page|it|this))? (?P<d>up|down)(?: (?P<how>{_EVENLY}))?(?: and)?(?: (?:{_ON}))",
       rf"(?:(?P<how>{_EVENLY}) )?scroll(?: (?P<d>up|down))?(?: (?P<how2>{_EVENLY}))")
def _scroll_on(m, st):
    """Scrolls like the credits of a film until "stop"."""
    g = m.groupdict()
    if "scroll" not in m.group(0) and not _last_op(st, "scroll"):
        return None
    if g["d"] is None and _last_op(st, "scroll"):
        g["d"] = st.last.args.get("dir")
    how = g.get("how") or g.get("how2") or ""
    return st.on_front("scroll", dir=g["d"] or "down", glide="slow" if how in ("slowly", "slow", "softly", "gently") else "fast" if how in ("fast", "quickly") else "even")


_ENDS = (r"(?:when|once|after|whenever|every time) (?:it|this|that|they|(?:the|this|that|each|every|a)(?: (?:one|video|clip|tiktok|reel|short))?)(?:'?s| is|'?re| are)? "
         r"(?:done|over|finished|finishes|finish|ends|ended|end)")
_ONWARD = r"(?:(?:keep )?scroll(?:ing)?(?: down)?|swipe(?: up)?|(?:go|move|skip|scroll)(?: on)? to the next(?: (?:one|video|clip))?|(?:play|show me) the next(?: (?:one|video|clip))?|next)"


_AR_ENDS = (r"(?:لما|اذا|كل ما|بعد ما|يوم) (?:يخلص|خلص|ينتهي|انتهي)(?: (?:المقطع|الفيديو|واحد|هذا))? (?:انزلي?|نزلي?|مرري?|اسحبي?|كملي?|(?:حطي?|جيبي?|شغلي?) اللي بعده)")
_WHEN_OVER = re.compile(rf"{_ENDS}(?: just| then)? {_ONWARD}|{_ONWARD} {_ENDS}|(?:auto ?-?scroll|scroll (?:automatically|by itself|on its own))(?: for me)?|{_AR_ENDS}")


def _when_over(text: str, lang: str) -> list[Step] | None:
    """"When it's done, scroll": the only "when" that is an order for now, because clips.py sees the end of a clip."""
    if len(text) > 90 or not _WHEN_OVER.fullmatch(_strip(norm(re.sub(r"[,،.!]+(?=\s|$)", " ", text)))):
        return None
    return [Step("scroll", {"dir": "down", "ended": True, **({"lang": "ar"} if lang == "ar" else {})})]


@_rule("en", r"(?:stop|quit|no more|don'?t) (?:the )?(?:auto ?-?)?scroll(?:ing)?(?: (?:it|now|anymore))?")
def _no_scroll(m, st):
    return st.step("scroll", dir="down", stop=True)


@_rule("ar", r"(?:وقفي?|خلاص|بس) (?:ال)?(?:تنزيل|سكرول|تمرير)|لا (?:تنزلين?|تمررين?)")
def _ar_no_scroll(m, st):
    return st.step("scroll", dir="down", stop=True)


@_rule("en", rf"(?:keep )?scroll(?:ing)?(?: (?:the page|it|this))?(?: (?P<d>up|down))?(?: (?:by )?(?:(?P<a>{_AMOUNT})|{_PAGES}|(?P<times>twice|\w+ times)))?",
       r"page (?P<d>up|down)", rf"(?:go|move) (?P<d>up|down)(?: (?:(?P<a>{_LITTLE}|{_LOT})|{_PAGES}))?", r"(?P<d>up|down) (?P<a>a (?:little|bit|little bit))")
def _scroll_by(m, st):
    g = m.groupdict()
    if _last_op(st, "volume", "brightness") and "scroll" not in m.group(0) and "page" not in m.group(0):
        return None  # after "volume up", a bare "down a bit" is about the sound
    if m.group(0) in ("go up", "go down", "move up", "move down") and not _last_op(st, "scroll"):
        return None
    if m.group(0).startswith("page"):
        g["n"] = "one"
    return _scroll(st, g["d"] or "down", g)


@_rule("en", r"(?:scroll|go|jump|take me|get me|move)(?: back)?(?: all the way)?(?: (?:up|down))?(?: to)?(?: the)?(?: very)? (?P<e>top|bottom|end)(?: of (?:the |this )?page)?",
       r"scroll all the way (?P<e>up|down)", r"(?:back )?to the (?P<e>top|bottom)(?: of the page)?")
def _scroll_end(m, st):
    return st.on_front("scroll", dir="up" if m["e"] in ("top", "up") else "down", to_end=True)


@_rule("en", rf"zoom (?P<d>in|out)(?: (?P<a>{_AMOUNT}))?", r"make the (?:text|font|page|letters|writing) (?P<d>bigger|larger|smaller)",
       r"(?:increase|decrease) the (?:text|font)(?: size)?")
def _zoom(m, st):
    d = m.groupdict().get("d") or m.group(0).split()[0]
    if not m.group(0).startswith("zoom") and not (st.in_browser() and st.front):
        return None  # in a document this would mean the font itself
    n = round(_size(m.groupdict().get("a"), 1, 1, 3))
    return st.on_front("zoom", dir="in" if d in ("in", "bigger", "larger", "increase") else "out", n=n)


@_rule("en", r"(?:reset(?: the)? zoom|zoom reset|(?:normal|actual|original) (?:size|zoom)|(?:reset )?zoom (?:to|back to) (?:normal|(?:100|one hundred) percent))",
       r"(?:set|put|bring|get|change|turn) (?:the )?(?:page )?zoom (?:back )?to (?:normal|(?:100|one hundred) percent|(?:its |the )?(?:normal|actual|original|default) (?:size|level))")
def _zoom_reset(m, st):
    return st.on_front("zoom", dir="reset")


# editing and keys
@_rule("en", r"(?P<e>undo|redo)(?: (?P<o>that|it|this|the last thing))?(?: (?P<t>twice|\w+ times))?",
       r"(?P<e>copy)(?: (?:it|that|this|(?:the )?selection|(?:the )?selected text|(?:what(?:ever)?|the (?:text|part|words?|bit)(?: that)?) (?:i|i've|i have|is|i just) (?:just )?(?:selected|highlighted|marked)))?", r"(?P<e>paste)(?: (?:it|that|this))?(?: (?:here|there|in))?",
       r"(?P<e>select) (?:all|everything|all of it)", r"(?P<e>save)(?: (?:it|this|that|(?:the|this) (?:file|document|page)))?",
       r"(?P<e>find) (?:in|on) (?:the |this )?page")
def _edit(m, st):
    what = {"select": "select_all"}.get(m["e"], m["e"])
    if what in ("undo", "redo") and m.groupdict().get("o") and st.last and st.last.op not in ("edit", "press") and st.last.args.get("what") != "delete_word":
        return None  # after she moved a window "undo that" is about the window (_take_back), not the user's writing
    if t := m.groupdict().get("t"):
        n = 2 if t == "twice" else _number(t.split()[0])
        return st.on_front("edit", what=what, n=n) if n and n <= 10 else None
    return st.on_front("edit", what=what)


_UPDOWN = r"(?P<v>top|up|upper|bottom|down|lower)[ -]?(?P<h>left|right)(?: corner)?(?: of (?:the |my )?screen)?"


@_rule("en", rf"(?:move|put|send|bring|place|drag|push|shift|slide) (?P<n>.+?) (?:(?:to|in|into|at|on|towards) )?(?:the )?{_UPDOWN}", rf"(?:(?:to|in) )?(?:the )?{_UPDOWN}(?: for (?P<w>it|this|(?:the|this|my) window))?")
def _corner(m, st):
    name = m.groupdict().get("n")
    if name is None and not m.groupdict().get("w") and not (st.last and st.last.op == "window"):
        return None                                  # "down right" alone only goes on with a window she has just moved
    ok, app = _which(name)
    op = ("top" if m["v"] in ("top", "up", "upper") else "bottom") + "_" + m["h"]
    return st.window(op, app) if ok else None


@_rule("ar", r"(?:(?P<do>حط|حطي|ود|ودي|حرك|حركي|انقل|انقلي|خل|خلي)(?:ه|ها| النافذه| هذا| هذي)? )?(?:على |في )?(?P<v>فوق|اعلى|تحت|اسفل) (?:على |ع )?(?:ال)?(?P<h>يمين|يسار)")
def _ar_corner(m, st):
    if not m["do"] and not (st.last and st.last.op == "window"):
        return None
    return st.window(("top" if m["v"] in ("فوق", "اعلى") else "bottom") + ("_right" if m["h"] == "يمين" else "_left"))


@_rule("en", r"(?P<w>shake|wiggle|jiggle|bounce|circle|spin) (?P<n>it|that|this|the window|this window|(?:the |my )?\w+(?: window)?)(?: around)?(?: for me)?",
       r"(?:now )?(?:move|carry|swing) (?P<n>it|that|the window|(?:the |my )?\w+(?: window)?) (?:around )?in (?:a|one) (?:big |large |small )?(?P<w>circle)")
def _shake(m, st):
    ok, app = _which(m["n"])
    if not ok or m["n"] in ("it", "that", "this") and not (st.last and st.last.op == "window"):
        return None                                  # "shake it" goes on with the window she has just moved
    return st.window({"jiggle": "wiggle", "spin": "circle"}.get(m["w"], m["w"]), app)


_KEEP = r"(?:keep (?:on )?(?:moving|sliding|dragging)|move|slide)"


@_rule("en", rf"(?:.*?\b(?:i (?:told|asked) you to|i said|listen|see|okay|now) )?{_KEEP} (?P<n>it|that|this|the window|this window|(?:the |my )?\w+(?: window)?)(?: around)?(?: and don'?t stop)? (?:until|till|til) i (?:tell|say|told|said)(?: you)?(?: to)? stop",
       r"keep (?:on )?moving (?P<n>it|the window|this window)(?: around)?", r"move (?P<n>it|the window|this window) (?:around )?(?:non ?stop|without stopping|forever)")
def _keep_moving(m, st):
    ok, app = _which(m["n"])
    return st.window("roam", app) if ok else None


@_rule("ar", r"(?:خليها|خليه|خلي النافذه|النافذه)? ?(?:حركيها|حركيه|حركي النافذه|تتحرك|يتحرك) (?:لين|الين|حتى|الى ان) (?:اقول|اقولك|اقول لك) (?:وقفي|ستوب|خلاص|بس)")
def _ar_keep_moving(m, st):
    return st.window("roam")


@_rule("en", r"(?:now )?(?:bring|put|move|get|set|return) (?P<n>it|that|the window|this window)(?: back)? (?:to )?(?:how|where|the way|the place|as) it (?:was|were)(?: before)?(?: originally)?(?: before)?",
       r"(?:put|move|bring) (?P<n>it|the window) back(?: (?:where it was|to its place|to normal))?(?: before)?")
def _as_before(m, st):
    if st.last and st.last.op in ("volume", "brightness", "appearance"):
        return None
    ok, app = _which(m["n"])
    return st.window("back", app) if ok and actions.was_moved(st.front or "") else None


def _take_back(m, st):
    """Only what she has just changed herself, not the user's writing."""
    return st.step("undo_last") if st.last and st.last.op in actions.CHANGES | {"undo_last"} else None


_rule("en", r"(?:undo|reverse|revert)(?: (?:that|it|this|the last thing|what you (?:just )?did))?", r"(?:take|change|put|set) (?:that|it|this) back(?: (?:how|the way) it was)?")(_take_back)
_rule("ar", r"(?:رجعي|رجع|الغي)(?:ه|ها)(?: زي (?:ما كانت?|اول|قبل))?", r"(?:رجعي|رجع) زي (?:ما كانت?|اول|قبل)", r"تراجع(?:ي)?(?: عنها| عن هذا)?")(_take_back)


_KEYS = {"escape": "escape", "esc": "escape", "tab": "tab", "space": "space", "spacebar": "space", "space bar": "space",
         "page up": "pageup", "page down": "pagedown", "home": "home", "end": "end"} | {
    f"{a}{d}{b}": d for d in ("up", "down", "left", "right") for a, b in (("", ""), ("", " arrow"), ("arrow ", ""))} | {
    f"f{i}": f"f{i}" for i in range(1, 13)}
_AR_KEYS = {"سبيس": "space", "مسافه": "space", "المسافه": "space", "زر المسافه": "space", "مفتاح المسافه": "space", "اسكيب": "escape", "سكيب": "escape", "هروب": "escape"}
# these send, delete or could be two things: Claude's
_AR_NOT_KEYS = {"انتر", "اينتر", "ادخال", "ريترن", "ديليت", "دليت", "باك سبيس", "التبويب"}
_NO_NAME = re.compile(r"(?:the |a |ال)?(?:button|link|icon|key|checkbox|switch|thing|زر|رابط|ايقونه|كلمه)|(?:it|that|this|here|there|them|these|those|on it|something|anything|(?:the )?(?:first|second|third|fourth|fifth|last|next|previous|other|same|right|left|top|bottom|red|blue|green|big|small)\b.*"
                      r"|.*\b(?:until|when|if|then|and|or|with|times?|again|if you|in the|on the|at the|of the|from)\b.*|هنا|هناك|هذا|هذي|عليه|عليها|الاول|الثاني|الثالث|الاخير|.* (?:لما|اذا|في|من|اللي) .*)", re.I)


def _named(m):
    n = " ".join((m["n"] or "").split()).strip(" .,!?\"'“”")
    return n if 1 < len(n) <= 40 and len(n.split()) <= 4 and re.search(r"[a-z\u0621-\u064a]{2}", n, re.I) and (not _NO_NAME.fullmatch(n) or re.fullmatch(_AGAIN_NAME, n)) else ""


# Not one plain press: the other button, twice, held down, keys together. Taken for a plain press it would open what only needed a menu.
_OTHER_PRESS = re.compile(r"\b(?:twice|thrice)\b|\b(?:right|double|triple|long)[ -]?(?:click|tap|press)|(?:^|\s)(?:ب?ال)?(?:يمين|ايمن|كليك|دبل|مرتين|مرتان|مرات|نقرتين|ضغطتين|كليكين|مطول\w*|باستمرار|كوماند|كومند|كنترول|كونترول|شفت|اوبشن)(?=\s|$)")


# "Click on the movie" means the one on the screen. As a name it would press the tab that is called Movies.
_THE_THING = re.compile(r"\b(?:the|that|this) (?:movie|film|video|show|series|episode|song|track|result|picture|photo|image|post)\b\W*$", re.I)


def _touch(m, st):
    """"Click Settings": by its name in the window in front (button_names.py). Keys ("press tab") were tried before this."""
    import button_names
    n = _named(m)
    if _THE_THING.search(m[0]):
        return None
    if _OTHER_PRESS.search(m[0]) or re.split(r"[ +-]", n)[0] in _MODS or n.removesuffix(" key") in {*_KEYS, "enter", "return", "delete", "backspace"}:
        return None
    if _number(re.sub(r"^(?:ال)?(?:number|رقم) ", "", n)) is not None or n in _AR_KEYS or n in _AR_NOT_KEYS:
        return None                                      # a number or a key that was no order for her a moment ago is no button's name either
    return st.step("touch", name=n) if n and not st.opened and not button_names.careful(n) else None


def _where(m, st):
    n = _named(m)
    return st.step("point", name=n) if n and not st.opened else None


_MODS = {"command": "cmd", "cmd": "cmd", "control": "ctrl", "ctrl": "ctrl", "shift": "shift", "option": "alt", "alt": "alt"}
# only shortcuts that open, move or edit; Return, delete, quit and send are left to Claude
_CHORDS = {f"cmd+{k}" for k in "acvzfstnwrlgop0123456789-=[],"} | {
    "cmd+shift+z", "cmd+shift+t", "cmd+shift+n", "cmd+shift+[", "cmd+shift+]", "ctrl+tab", "ctrl+shift+tab", "cmd+up", "cmd+down",
    "shift+tab", "cmd+left", "cmd+right", "cmd+`", "cmd+k"}
_TERMINALS = {"Terminal", "iTerm", "iTerm2", "Warp", "Ghostty", "kitty", "Alacritty", "WezTerm"}


def _harmless(chord: str, st) -> bool:
    """Command K opens a search or a link field, but in a terminal it wipes what is on the screen."""
    return chord in _CHORDS and not (chord == "cmd+k" and st.front in _TERMINALS)


@_rule("en", r"(?:show|show me|put|turn on|give me)(?: me)? (?:the )?(?:numbers|button numbers)(?: on(?: (?:the |all the |every )?(?:buttons?|screen|page|everything))?)?|number (?:the |all the |every )?buttons?|numbers on")
def _numbers_on(m, st):
    return st.step("numbers", on=True) if not st.opened else None


@_rule("en", r"(?:hide|remove|clear|turn off|take away) (?:the )?(?:button )?numbers|numbers off")
def _numbers_off(m, st):
    return st.step("numbers", on=False)


@_rule("en", r"(?:(?:click|press|tap|hit|choose|pick|open)(?: on)?(?: the)?(?: button)? )?(?:number )?(?P<n>\d{1,2}|[a-z]+(?:[ -][a-z]+)?)")
def _pick_number(m, st):
    """Only while numbers are on the screen."""
    import button_numbers
    if not button_numbers.active() or m["n"] in _LEVEL or (n := _number(m["n"])) is None or not 0 < n <= button_numbers.MOST:
        return None
    return st.step("pick", n=n)


_rule("ar", r"(?:اظهر|طلع|ور|حط|شغل)(?:ي|يني|ني)?(?: لي)? (?:ال)?ارقام(?: علي (?:الازرار|الشاشه))?|رقمي? الازرار")(_numbers_on)
_rule("ar", r"(?:اخف|شيل|امسح|طف|سكر)(?:ي)? (?:ال)?ارقام")(_numbers_off)
_rule("ar", r"(?:(?:اضغط|اختار|افتح|دوس)(?:ي)?(?: علي)? )?(?:ال)?(?:رقم )?(?P<n>\d{1,2}|[\u0621-\u064a]+(?: [\u0621-\u064a]+)?)")(_pick_number)


@_rule("en", r"(?:press|hit|push|tap)(?: the)? (?P<k>.+?)(?: (?:key|button))?(?: (?P<t>once|twice|\w+ times))?")
@_rule("en", r"(?:do |do a |use )?(?P<k>(?:command|cmd)(?: |\+| \+ )k)(?P<t>)")
def _press(m, st):
    times = {"once": 1, "twice": 2}.get(m["t"] or "once") or _number(m["t"].split()[0])
    words = re.sub(r"\s*\+\s*", " ", m["k"]).split()
    mods = []
    while len(words) > 1 and words[0] in _MODS:
        mods.append(_MODS[words.pop(0)])
    key = " ".join(words)
    chord = "+".join([m_ for m_ in ("cmd", "ctrl", "alt", "shift") if m_ in mods] + [_KEYS.get(key, key)])
    if key in ("home", "end") and " key" not in m.group(0):
        return None  # more likely a button with that name on the page
    if not times or times > 20 or (not _harmless(chord, st) if mods else key not in _KEYS) or st.opened:
        return None
    return st.step("press", keys=chord, **({"n": times} if times > 1 else {}))


@_rule("ar", r"(?:اضغط|دوس|كبس|انقر)ي?(?: علي| ع)?(?: زر| مفتاح)? (?P<k>.+)")
def _ar_press(m, st):
    return st.step("press", keys=_AR_KEYS[m["k"]]) if m["k"] in _AR_KEYS and not st.opened else None


# ---- one shortcut (actions.SHORT) ----
def _shorts(lang: str, what: str, *patterns: str, only=None):
    def go(m, st):
        return st.step("short", what=what) if not st.opened and (only is None or st.front in only) else None
    _rule(lang, *patterns)(go)


_PAGE = r"(?:page|site|website|web page|tab|article)"
_AR_THIS = r"(?:هذا|هذي|هذه|هال|ال)"
for _what, _en, _ar, _only in (
        ("previous_app", r"(?:(?:go|switch|take me|get me|bring me)(?: back)? to )?(?:the |my )?(?:previous|last) app(?:lication)?|(?:go|switch) back to the (?:other|last|previous) app(?:lication)?", r"(?:(?:ارجع|رجع|روح)(?:ي|يني|ني)? (?:لل|علي ال|الي ال|ل))?(?:ال)?(?:تطبيق|برنامج) (?:السابق|اللي قبل|الي قبل|الاخير)", None),
        ("next_window", r"(?:(?:go|switch|move on) to |show(?: me)? )?(?:the )?(?:next|other) window(?: of this app)?|switch windows?", r"(?:(?:روح|انتقل|بدل|ور|حول)(?:ي|يني|ني)? (?:لل|علي ال|الي ال))?(?:ال)?(?:نافذه|شباك) (?:التاليه|الثانيه|اللي بعدها|اللي بعد|الجايه)", None),
        ("all_windows", r"(?:show(?: me)?|open) (?:all (?:of )?(?:the |my )?(?:open )?windows|mission control)|mission control", r"(?:ور|اعرض|طلع)(?:ي|يني|ني)?(?: لي)? كل (?:النوافذ|الشبابيك)(?: المفتوحه)?", None),
        ("private", r"(?:open|start|make|give me|launch)(?: me)? (?:a |an )?(?:new )?(?:private|incognito)(?: browsing| browser)? (?:window|tab)|new (?:private|incognito) (?:window|tab)|go incognito", r"افتحي?(?: لي)? (?:نافذه|صفحه|تبويب|متصفح) (?:خاصه?|خفيه?|متخفيه?|انكوقنيتو|برايفت)(?: جديده?)?", None),
        ("bookmark", rf"(?:bookmark|favorite) (?:this|the)(?: current)? {_PAGE}|bookmark this|(?:add|save) (?:this|the)(?: current)? {_PAGE} (?:to|in) (?:my |the )?(?:bookmarks|favou?rites)", rf"(?:احفظ|اضف|ضيف|حط)(?:ي)? {_AR_THIS} ?(?:ال)?(?:صفحه|موقع) (?:في |ب|علي )(?:ال)?(?:مفضله|مفضلات|مفضلتي)", None),
        ("duplicate_tab", r"duplicate (?:this|the)(?: current)? tab", rf"(?:كرر|انسخ|ضاعف)ي? {_AR_THIS} ?(?:ال)?(?:تاب|تبويب)", actions.BROWSERS),
        ("tab_to_window", r"(?:move|put|open) (?:this|the)(?: current)? tab (?:in|into|to) (?:a |its own |an own )?(?:new |separate |own )?window", rf"(?:انقل|حط|ود|افتح)ي? {_AR_THIS} ?(?:ال)?(?:تاب|تبويب) (?:في |ل|الي |ب)(?:نافذه|شباك) (?:جديده?|لحاله?|لوحده?)", actions.BROWSERS),
        ("pin_tab", r"pin (?:(?:this|the)(?: current)? )?tab", rf"ثبتي? {_AR_THIS} ?(?:ال)?(?:تاب|تبويب)", actions.CHROMIUM | {"Safari"}),
        ("unpin_tab", r"unpin (?:(?:this|the)(?: current)? )?tab", rf"(?:فك|الغ|شيل)ي? تثبيت {_AR_THIS} ?(?:ال)?(?:تاب|تبويب)", actions.CHROMIUM | {"Safari"}),
        ("mute_tab", r"(?:mute|silence) (?:the sound of )?(?:(?:this|the)(?: current)? )?tab", rf"(?:اكتم|اسكت|سكت)ي? (?:صوت )?{_AR_THIS} ?(?:ال)?(?:تاب|تبويب)", actions.CHROMIUM | {"Safari"}),
        ("unmute_tab", r"unmute (?:(?:this|the)(?: current)? )?tab", rf"(?:(?:رجع|شغل|افتح)ي? صوت|(?:فك|الغ|شيل)ي? كتم) {_AR_THIS} ?(?:ال)?(?:تاب|تبويب)", actions.CHROMIUM | {"Safari"}),
        ("reader_on", r"(?:(?:turn on|switch on|open|show|start|use|enter|enable)(?: the)?|(?:go|switch) (?:in)?to) reader(?: mode| view)?|(?:turn|switch) reader (?:mode |view )?on|reader (?:mode|view)(?: on)?", r"(?:(?:شغل|افتح|حط|فعل)ي? )?وضع (?:القراءه|القار[ئي])", {"Safari"}),
        ("reader_off", r"(?:turn off|switch off|close|hide|exit|leave|disable)(?: the)? reader(?: mode| view)?|(?:turn|switch) reader (?:mode |view )?off|reader (?:mode|view) off", r"(?:(?:طف|سكر|قفل|الغ)ي?|اطلعي? من) وضع (?:القراءه|القار[ئي])", {"Safari"}),
        ("print", r"print (?:this|the)(?: current)?(?: (?:page|document|file|email|note|pdf|sheet|web page|article))?(?: out)?|print (?:this|it) out", rf"اطبعي?(?: لي)? {_AR_THIS} ?(?:ال)?(?:صفحه|ملف|مستند|ورقه|ملاحظه)", None),
        ("history", r"(?:show|open)(?: me)? (?:my |the )?(?:browser |browsing |web |search )?history", r"(?:افتح|ور|طلع)(?:ي|يني|ني)?(?: لي)? (?:ال)?(?:سجل|هستوري)(?: (?:ال)?(?:تصفح|متصفح|المواقع))?", actions.BROWSERS),
        ("bookmarks", r"(?:show|open)(?: me)? (?:my |the )?(?:bookmarks|favou?rites)", r"(?:افتح|ور|طلع)(?:ي|يني|ني)?(?: لي)? (?:ال)?(?:مفضله|مفضلات|مفضلتي)", actions.BROWSERS),
        ("new_line", r"(?:(?:start|insert|add|make|begin|go to) (?:a |the )?)?(?:new|next) line", r"(?:(?:انزل|ابد|حط|روح)(?:ي)? (?:ل|علي |ب)?)?سطر (?:جديد|ثاني)", None),
        ("cut", r"cut (?:this|the)(?: (?:selected |highlighted )?(?:text|part|sentence|paragraph|line)| selection)?", r"قصي? (?:هال|هذا ال|ال)(?:نص|كلام|جمله|سطر|محدد)", None),
        ("delete_word", r"(?:delete|erase|remove|backspace|scratch) (?:(?:the |my )?last word(?: i (?:just )?(?:typed|wrote))?|(?:the )?word i just (?:typed|wrote))", r"(?:امسح|احذف|شيل)(?:ي)?(?: لي)? (?:اخر كلمه|الكلمه الاخيره)(?: (?:اللي )?كتبتها)?", None),
        ("paste_plain", r"paste (?:it |this |that )?(?:without|with no) (?:the |any )?(?:formatting|format|style|styles)|paste (?:it |this |that )?as (?:plain|normal) text", r"(?:الصق|لصق)(?:ي|يه|ه|يها)? (?:بدون|من غير|بلا) (?:ال)?(?:تنسيق|فورمات)|(?:الصق|لصق)(?:ي|يه|ه)? كنص عادي", None),
        ("next_field", r"(?:(?:go|jump|move|skip) to )?(?:the )?next (?:field|text field|text box|input)", r"(?:(?:روح|انتقل|نط)(?:ي)? (?:لل|علي ال|الي ال))?(?:خانه|حقل|خانة) (?:التاليه?|اللي بعدها?|الجايه?)|(?:الخانه|الحقل) (?:التاليه?|اللي بعدها?|الجايه?)", None),
        ("previous_field", r"(?:(?:go|jump|move)(?: back)? to )?(?:the )?previous (?:field|text field|text box|input)", r"(?:(?:ارجع|روح)(?:ي)? لل|ال)(?:خانه|حقل) (?:السابقه?|اللي قبلها?)", None),
        ("new_folder", r"(?:(?:create|make|add)(?: me)? (?:a )?)?new folder(?: here)?|(?:create|make|add)(?: me)? a folder(?: here)?", r"(?:(?:سو|انشئ|انشي|حط|افتح|اضف)(?:ي)?(?: لي)? )?(?:مجلد|فولدر) جديد(?: هنا)?", {"Finder"}),
        ("new_note", r"(?:create|start|open|add)(?: me)? (?:a |another )?new note", r"(?:سو|انشئ|انشي|افتح|اضف)(?:ي)?(?: لي)? (?:ملاحظه|نوته?) جديده?", {"Notes"}),
        ("new_document", r"(?:create|make|start|open)(?: me)? (?:a |another )?(?:new|blank|empty|new blank|new empty) (?:document|doc|file)", r"(?:سو|انشئ|انشي|افتح)(?:ي)?(?: لي)? (?:مستند|ملف|دوكيومنت) (?:جديد|فاضي)", actions._DOCS),
        ("spotlight", r"(?:open|show|launch)(?: me)? (?:the )?spotlight(?: search)?", r"(?:افتح|شغل)(?:ي)?(?: لي)? (?:ال)?(?:سبوتلايت|سبوت لايت)", None),
        ("emoji", r"(?:open|show)(?: me)? (?:the )?(?:emojis?|emoji (?:picker|keyboard|panel|menu|window|list))", r"(?:افتح|طلع|ور)(?:ي|يني|ني)?(?: لي)? (?:ال)?(?:ايموجي|ايموجيات|سمايلات|فيسات)", None),
        ("shot_window", r"(?:take|grab|get|make|do)(?: me)? (?:a )?(?:screenshot|screen shot|picture|photo) of (?:this|the|the current|the front)(?: app)? window|screenshot (?:this|the)(?: current)? window", r"(?:صور|خذ|سو)(?:ي)?(?: لي)?(?: (?:لقطه|صوره|سكرين ?شوت) ل)? ?(?:هال|هذي ال|لل|ال|ل)?(?:نافذه|شباك)(?: هذي| بس)?", None),
        ("shot_part", r"(?:take|grab|get|make|do)(?: me)? (?:a )?(?:screenshot|screen shot) of (?:a |an )?(?:part|area|piece|section|region|selection)(?: of (?:the|my) screen)?|screenshot (?:a )?part of (?:the|my) screen", r"(?:صور|خذ)(?:ي)?(?: لي)?(?: (?:لقطه|صوره) ل)? ?جزء من (?:ال)?شاشه", None)):
    _shorts("en", _what, _en, only=_only)
    _shorts("ar", _what, _ar, only=_only)


@_rule("en", r"(?:find|search for|look for) (?:the )?words? (?P<w>(?!(?:for|that|which|of|he|she|i|they|it|with|in|on)\b)\S+(?: \S+){0,3}) (?:on|in) (?:this|the) (?:web ?page|page|site|website|article)")
@_rule("ar", r"(?:دور|ابحث|لق)ي?(?: لي)? (?:علي |عن )?كلمه (?P<w>(?!(?:اللي|ل|عن)(?: |$))\S+(?: \S+){0,2}) (?:في |ب)(?:هال|هذي ال|ال)?(?:صفحه|موقع|مقال)")
def _word_on_page(m, st):
    """Only "the word ...": to find "the price" or "mistakes" on a page somebody has to read it."""
    return st.step("short", what="find_word", text=m["w"]) if st.front in actions.BROWSERS and not st.opened else None


@_rule("en", r"(?:close|dismiss|cancel|get rid of) (?:this|the|that) (?:dialog(?: box| window)?|pop[ -]?up(?: window)?)")
@_rule("ar", r"(?:سكر|قفل|اقفل|اغلق|شيل)ي? (?:(?:هال|هذا ال|ال)(?:بوب ?اب|نافذه المنبثقه|مربع حوار|رساله المنبثقه)|(?:هال)?مربع (?:ال)?حوار)")
def _leave_dialog(m, st):
    return st.step("short", what="leave_dialog") if not st.opened and not st.between else None


@_rule("en", r"(?:search|look)(?: on| in)? (?P<a>\S+(?: \S+)?) for (?P<q>.+)", r"(?:search for|search|look for|look up) (?P<q>.+) on (?P<a>\S+(?: \S+)?)")
@_rule("ar", r"(?:ابحث|دور)ي?(?: لي)? (?:في |ب|علي )(?P<a>\S+) (?:عن |علي )(?P<q>.+)", r"(?:ابحث|دور)ي?(?: لي)? (?:عن |علي )(?P<q>.+) (?:في |علي |ب)(?P<a>\S+)")
def _search_shop(m, st):
    """A search on Amazon: the quick brain has not learned its page of results. Buying there is left to Claude."""
    t = actions.resolve(m["a"], ("site",))
    if not t or t.name != "Amazon" or st.opened or len(m["q"].split()) > 8 or _NO_TITLE.search(m["q"]) or m["q"] in _POINTERS or re.search(r"\b(?:cheap|best|good|my order|under|less than|reviews?)\w*\b|ارخص|احسن|افضل|اقل من|طلب", m["q"]):
        return None
    return st.step("open", name=t.name, url=actions.search_at(t.name, m["q"]))


@_rule("en", r"(?:put|place|arrange|tile|line up|set|show) (?:these|those|the|both|my|both of the|these two|the two|both of these) (?:two )?windows (?:side by side|next to each other|beside each other)", r"tile (?:these|the|both|my) (?:two )?windows",
       r"(?P<s>swap (?:these|those|the|both|my) (?:two )?windows(?: around)?|switch (?:these|the) two windows(?: around)?)")
@_rule("ar", r"(?:حط|رتب|خل)ي? (?:هال|ال)?(?:نافذتين|شباكين) (?:جنب|جمب|بجنب) بعض(?:هم)?", r"(?P<s>(?:بدل|اعكس)ي? (?:(?:اماكن|مكان|مواقع|بين) )?(?:هال|ال)?(?:نافذتين|شباكين))")
def _two_windows(m, st):
    return st.window("swap" if m.groupdict().get("s") else "pair") if not st.opened else None


@_rule("en", r"(?:make|set|resize) (?:this|the)(?: current)? window (?:to )?(?:take (?:up )?|fill )?two[ -]thirds(?: of (?:the|my) (?:screen|display))?(?: wide)?")
@_rule("ar", r"(?:خل|كبر|صغر|سو)ي? (?:هال|هذي ال|ال)(?:نافذه|شباك) (?:علي |ل|الي )?ثلثين(?: (?:ال)?شاشه)?")
def _two_thirds(m, st):
    return st.window("two_thirds") if not st.opened else None


@_rule("en", r"(?:what|which) (?:apps|programs|applications) (?:do i have|have i got)(?: installed)?(?: on (?:my|this|the) (?:mac|computer|laptop))?", r"(?:what|which) (?:apps|programs|applications) are installed(?: on (?:my|this|the) (?:mac|computer|laptop))?", r"how many (?:apps|programs) (?:do i have|are)(?: installed)?(?: on (?:my|this|the) (?:mac|computer|laptop))?")
@_rule("ar", r"(?:وش|ايش) (?:ال)?(?:تطبيقات|برامج) (?:اللي )?(?:عندي|المثبته|مثبته)(?: (?:علي |في |ب)?(?:ال)?(?:ماك|جهاز))?", r"كم (?:تطبيق|برنامج) عندي(?: (?:علي |في |ب)?(?:ال)?(?:ماك|جهاز))?")
def _his_apps(m, st):
    return st.step("tell", what="apps") if not st.opened else None


# the letters in "كوماند سي" as they are said, only those that can't be two ("بي" is B and P)
_AR_MODS = {"كوماند": "cmd", "كومند": "cmd", "كنترول": "ctrl", "كونترول": "ctrl", "شفت": "shift", "اوبشن": "alt", "خيار": "alt"}
_AR_LETTERS = {"اي": "a", "ايه": "a", "سي": "c", "كي": "k", "كيه": "k", "في": "v", "اكس": "x", "زد": "z", "زي": "z", "اس": "s", "تي": "t", "ان": "n", "دبليو": "w", "ار": "r", "اف": "f", "ال": "l", "او": "o", "التبويب": "tab", "زائد": "=", "ناقص": "-"}


@_rule("ar", rf"(?:(?:اضغط|دوس|كبس|سو|انقر)ي?(?: علي| ع)?(?: زر)? )?(?P<k>(?:{'|'.join(_AR_MODS)})(?: (?:و|مع |و ?ال)?\S+){{1,3}})")
def _ar_chord(m, st):
    words = [w for w in m["k"].replace("+", " ").split() if w not in ("و", "مع")]
    mods, key = [_AR_MODS.get(w.removeprefix("و")) for w in words[:-1]], words[-1]
    chord = "+".join([x for x in ("cmd", "ctrl", "alt", "shift") if x in mods] + [_AR_LETTERS.get(key, key)])
    return st.step("press", keys=chord) if all(mods) and mods and _harmless(chord, st) and not st.opened else None


# ---- how it is now ----
for _what, _en, _ar in (
        ("volume", r"(?:what(?:'s| is) (?:the |my )?(?:volume|sound level|volume level)(?: (?:at|on|set to|level))?|(?:what|how high|how loud) is the volume(?: (?:at|on|set to|right now))?|how loud is (?:it|the (?:mac|sound))(?: set)?|what volume (?:is it|are we)(?: (?:at|on))?)(?: right now)?", r"(?:كم|وش) (?:مستوي )?(?:ال)?صوت(?: (?:الحين|عليه|واصل))?|(?:ال)?صوت (?:علي )?كم"),
        ("brightness", r"(?:what(?:'s| is) (?:the |my )?(?:screen )?brightness(?: level)?(?: (?:at|on|set to))?|how bright is (?:the|my) screen)(?: right now)?", r"كم (?:مستوي )?(?:ال)?(?:اضاءه|سطوع)(?: (?:الشاشه|الحين))*|(?:ال)?(?:اضاءه|سطوع) (?:علي )?كم"),
        ("memory", r"how much (?:memory|ram) (?:is (?:free|left|available)|do i have (?:free|left|available))|how much free (?:memory|ram)(?: (?:is there|do i have|is left))?|what(?:'s| is) (?:the |my )?free (?:memory|ram)", r"(?:كم|وش) (?:باقي |بقي )?(?:من )?(?:ال)?(?:ذاكره|رام)(?: (?:ال)?(?:فاضي|فاضيه|متاحه|باقيه|المتبقيه))"),
        ("tabs", r"how many tabs (?:do i have|have i got|are)(?: (?:open|there))?(?: open)?(?: right now)?|(?:number of|count my) (?:open )?tabs", r"كم (?:التبويب|تبويب|تاب)(?: (?:عندي|فاتح|مفتوح|مفتوحه))+"),
        ("clipboard", r"what(?:'s| is) (?:on|in) (?:my |the )?clipboard|read(?: me)?(?: out)? (?:my |the )?clipboard|what did i (?:just )?copy|show(?: me)? (?:my |the )?clipboard", r"وش (?:في |علي |ب)(?:ال)?(?:حافظه|كليب ?بورد)|وش (?:نسخت|اللي نسخته|اخر شي نسخته)|اقر(?:ي|اي|ا)?(?: لي)? (?:ال)?حافظه"),
        ("this_app", r"(?:what|which) (?:app|application|program) is (?:this|open now|in front)|what app am i (?:in|on|using)", r"(?:وش|ايش|اي) (?:هال|هذا ال)(?:تطبيق|برنامج)|وش (?:ال)?(?:تطبيق|برنامج) (?:هذا|اللي قدامي|اللي فاتحه)")):
    for _lang, _rx in (("en", _en), ("ar", _ar)):
        _rule(_lang, _rx)(lambda m, st, what=_what: st.step("tell", what=what) if not st.opened else None)


# sound, light, media
_TURN = r"(?:turn|put|bring|crank|take|pull|get)"
_SOUND = r"(?:the |my |its |mac |system )*(?:volume|sound|audio)"
_LIGHT = r"(?:the |my )*(?:screen |display )?brightness"


def _level(st: _State, op: str, up: bool, amount: str | None, exact: str | None = None) -> Step | None:
    if exact:
        n = _number(exact)
        return st.step(op, by=n if up else -n) if n and n <= 100 else None
    size = round(_size(amount, 6, 12, 30))
    return st.step(op, by=size if up else -size)


def _by(op: str, thing: str):
    patterns = (rf"{_TURN} (?:{thing}|(?P<it>it)) (?P<d>up|down)(?: (?:(?P<a>{_AMOUNT})|by (?P<n>[\w -]+)))?",
                rf"{_TURN} (?P<d>up|down) (?:{thing}|(?P<it>it))(?: (?:(?P<a>{_AMOUNT})|by (?P<n>[\w -]+)))?",
                rf"(?P<d>increase|raise|lower|decrease|reduce) {thing}(?: (?:(?P<a>{_AMOUNT})|by (?P<n>[\w -]+)))?",
                rf"{thing} (?P<d>up|down)(?: (?:(?P<a>{_AMOUNT})|by (?P<n>[\w -]+)))?")

    @_rule("en", *patterns)
    def change(m, st):
        g = m.groupdict()
        if g.get("it") and (st.last is None or st.last.op not in ("volume", "brightness", "media")
                            or (st.last.op == "brightness") != (op == "brightness")):
            # "turn it up" alone is about the sound; brightness has to be the topic
            if op == "brightness" or (st.last and st.last.op == "brightness"):
                return None
        return _level(st, op, g["d"] in ("up", "increase", "raise"), g.get("a"), g.get("n"))

    @_rule("en", rf"(?:(?:set|put|turn|change|make|bring|get|crank) )?{thing}(?: up| down)?(?: (?:to|at|all the way to|on))? (?P<n>[\w -]+)",
           rf"(?P<n>max|maximum|full|half|minimum) {thing}",
           rf"(?:turn|crank) (?:{thing}|(?P<it>it)) (?:all the way (?P<e>up|down)|(?:up|down) to (?P<k>[\w -]+))")
    def exact(m, st):
        g = m.groupdict()
        if g.get("n") == "one" and not re.search(r"\b(?:to|at|on|set|put|make|turn)\b", m[0]):
            return None                                  # "the music one, what's it called": a thing, not a number
        n = {"up": 100, "down": 0}[g["e"]] if g.get("e") else _number(g.get("n") or g.get("k") or "")
        if n is None or n > 100 or (g.get("it") and op == "brightness" and not _last_op(st, "brightness")) or (
                g.get("it") and op == "volume" and _last_op(st, "brightness")):
            return None
        return st.step(op, to=n)
    return change, exact


_by("volume", rf"(?:{_SOUND}|(?:the |my )?music)")
_by("brightness", _LIGHT)


@_rule("en", r"(?:make it |go |turn it )?(?:(?P<a>a (?:little bit|little|bit|lot)|much|way) )?(?P<d>louder|quieter|softer)")
def _louder(m, st):
    return _level(st, "volume", m["d"] == "louder", m["a"])


@_rule("en", rf"(?:make )?(?:the |my )?{_SCREENS} (?:(?P<a>a (?:little bit|little|bit|lot)|much|way) )?(?P<d>brighter|darker|dimmer)",
       rf"(?P<d>dim|brighten) (?:the |my )?{_SCREENS}(?: (?P<a>{_AMOUNT}))?")
def _brighter(m, st):
    return _level(st, "brightness", m["d"].startswith("bright"), m["a"])


@_rule("en", rf"(?:kill|cut) {_SOUND}", rf"mute(?: (?:it|{_SOUND}|the mac|my mac|the computer|everything))?", rf"(?:turn|switch) off {_SOUND}", rf"(?:turn|switch) {_SOUND} off",
       rf"{_SOUND} off")
def _mute(m, st):
    return st.step("volume", mute=True)


@_rule("en", rf"unmute(?: (?:it|{_SOUND}|the mac|my mac|the computer|everything))?", rf"(?:turn|switch) (?:back )?on {_SOUND}",
       rf"(?:turn|switch) {_SOUND} (?:back )?on", rf"{_SOUND} (?:back )?on")
def _unmute(m, st):
    return st.step("volume", mute=False)


_TUNE = r"(?:the |this |that |my )?(?:music|video|song|track|movie|film|show|podcast|audio|playback|media|episode)"


_CONNECT = {"claude": "claude", "claude code": "claude", "spotify": "spotify", "whatsapp": "whatsapp", "calendar": "calendar", "contacts": "contacts", "microphone": "mic", "mic": "mic",
         "كلود": "claude", "كلاود": "claude", "سبوتيفاي": "spotify", "واتساب": "whatsapp", "الواتساب": "whatsapp", "التقويم": "calendar", "جهات الاتصال": "contacts", "المايك": "mic"}


@_rule("en", r"(?:check|test) (?:yourself|your (?:setup|connections|permissions)|my setup)", r"is everything (?:connected|set up|installed)(?: right| correctly| properly)?",
       r"(?:open|show)(?: me)? (?:your|my|the orbit) (?:setup|connections|permissions)", r"(?:check|see) (?:if|that|whether) everything (?:is|'s) (?:connected|installed|set up)(?: right| correctly| properly)?",
       r"(?:connect|link|sign in to|log in to|sign into|log into)(?: to)? (?:my |your )?(?P<w>claude(?: code)?|spotify|whatsapp|calendar|contacts|microphone|mic)(?: account)?")
def _check_setup(m, st):
    w = m.groupdict().get("w")
    return st.step("setup", **({"key": _CONNECT[w]} if w else {})) if not st.opened else None


@_rule("ar", r"(?:افحص|افحصي|شيك|شيكي|تشيكين)(?: علي)? نفسك", r"(?:هل )?كل شي (?:شابك|موصل|مثبت|مركب)(?: صح)?", r"(?:شوفي|شوف|تاكدي|تاكد)(?: ان| اذا)? كل شي (?:شابك|موصل|مثبت)(?: صح)?",
       r"(?:وصلي|وصل|اربطي|اربط|شبكي|سجلي دخول|سجل دخول)(?: علي| في)? ?(?:حساب )?(?P<w>كلود|كلاود|سبوتيفاي|واتساب|الواتساب|التقويم|جهات الاتصال|المايك)(?: حقي| حقك)?")
def _ar_check_setup(m, st):
    w = m.groupdict().get("w")
    return st.step("setup", **({"key": _CONNECT[w]} if w else {})) if not st.opened else None


@_rule("en", r"(?:play|put on|start) (?:me )?(?:(?:a|some|any) (?:song|songs|music|tunes?|track)|something)(?: on spotify)?", r"play (?:me )?music(?: on spotify)?")
def _any_song(m, st):
    return st.step("song", what="", any=True)


_MUSIC = r"(?:songs?|music|tracks?|tunes?)"


@_rule("en", rf"(?:open|play|put on|start|give me|pick|choose|put)(?: me)?(?: a| any| some| the)?(?: (?:good|nice|random|cool|great))? {_MUSIC}(?: on)?(?: (?:that is|that'?s|which is|what'?s|what is|that))?(?: (?:on|in|from) (?:your|ur) (?:mind|head|choice|taste)| (?:that )?you (?:like|love|want|feel like|think of|have (?:on|in) (?:your|ur) (?:mind|head))(?: (?:most|best|right now|now))?| of your choice| for me)",
       rf"(?:open|play|put on|start)(?: me)? (?:(?:your|ur) (?:favou?rite|best|own)(?: {_MUSIC}| one)?|something (?:that )?you (?:like|love)|(?:a |any |some )?(?:random|good|nice|great|cool) {_MUSIC}|(?:whatever|anything) you (?:like|want))",
       rf"surprise me with (?:a |some )?{_MUSIC}", rf"(?:pick|choose|open|start) (?:a|any|some) {_MUSIC}")
def _her_song(m, st):
    return st.step("song", what="", mine=True) if not st.opened else None


@_rule("ar", r"(?:شغل|شغلي|حط|حطي|افتح|افتحي|سمعني|سمعيني|اختار|اختاري)(?: لي)?(?: اي)? (?:اغنيه|شي|موسيقي)(?: حلوه| حلو)?(?: (?:علي|من) (?:ذوقك|كيفك|بالك|مزاجك)| (?:في )?ببالك| في بالك| تحبينها| تحبها| تحبين| تعجبك)",
       r"(?:شغل|شغلي|حط|حطي|سمعني|سمعيني)(?: لي)? (?:اغنيتك المفضله|علي ذوقك|علي كيفك|اغنيه حلوه)", r"(?:افتح|افتحي|اختار|اختاري)(?: لي)? (?:اغنيه|موسيقي)")
def _ar_her_song(m, st):
    return st.step("song", what="", mine=True) if not st.opened else None


@_rule("en", rf"(?:change|swap|switch|replace)(?: up)?(?: (?:the|this|that|my))? {_MUSIC}(?: (?:for me|to (?:another|a different|something else|a new)(?: (?:one|{_MUSIC}))?))?",
       rf"(?:(?:play|put on|give me|start|i want|open|find)(?: me)? )?(?:another|a different|a new|some other|different|new) {_MUSIC}", rf"i (?:don'?t|do not) (?:like|want) (?:this|that|the) {_MUSIC}", rf"i hate this {_MUSIC}", rf"not this {_MUSIC}",
       rf"skip (?:the|that) {_MUSIC}")
def _swap_song(m, st):
    if "music" in m[0] and not st.tune and not st.sound:
        return None                                     # it may be the music of a film she is making
    return st.step("song", what="", swap=True) if not st.opened else None


@_rule("en", r"(?:next|skip)(?: one)?|(?:skip|swap|change|switch) (?:it|this|that)(?: one)?|(?:play |put on |give me )?(?:another|a different|the next) one|another|(?:play|put on) something else|put something else on|not this(?: one)?|i (?:don'?t|do not) like (?:it|this|that)(?: one)?")
def _swap_it(m, st):
    if m[0].split()[0] in ("next", "skip") and st.on_video and not st.opened:
        return st.step("media", act="next")
    if m[0] in ("next", "skip") and not (st.sound and st.asked_music):
        return None                                     # alone it may be her own words that are to be skipped, or the next thing on a list
    return st.step("song", what="", swap=True) if st.tune and not st.opened else None


@_rule("ar", r"(?:غير|غيري|بدل|بدلي|تخطي|سكب|سكبي)(?: لي)?(?: هال| ال| هذي ال| هالا?)?\s?(?:اغنيه|موسيقي)(?: هذي)?", r"(?:(?:شغل|شغلي|حط|حطي|ابي|ابغي|عطني|عطيني)(?: لي)? )?اغنيه (?:ثانيه|غيرها|غير|جديده)",
       r"(?:ما عجبتني|ما احب|ما ابي|مو حلوه)(?: هال| ال| هذي ال)?\s?اغنيه")
def _ar_swap_song(m, st):
    return st.step("song", what="", swap=True) if not st.opened else None


@_rule("ar", r"(?:غيرها|غيريها|بدلها|بدليها|التالي|التاليه|اللي بعدها|ما عجبتني|مو هذي|(?:(?:شغل|شغلي|حط|حطي|عطني|عطيني)(?: لي)? )?(?:غيرها|وحده ثانيه|شي ثاني))")
def _ar_swap_it(m, st):
    return st.step("song", what="", swap=True) if st.tune and not st.opened else None


@_rule("en", rf"(?:go back to|play|put on)(?: the)? (?:last|previous|one before)(?: {_MUSIC})?(?: again)?", r"(?:go back to|play|put on)(?: the)? (?:song|track) (?:right |just )?before(?: (?:this|that)(?: one| song)?)?")
def _song_before(m, st):
    return st.step("media", act="previous") if not st.opened and (st.tune or re.search(_MUSIC, m[0])) else None


@_rule("ar", r"(?:رجع|رجعي)(?: لي)? (?:ال)?اغنيه(?: اللي (?:قبل|قبلها|راحت))?")
def _ar_song_before(m, st):                             # alone it may also mean "go on with the song"
    return st.step("media", act="previous") if not st.opened and "اللي" in m[0] else None


@_rule("en", rf"(?:play|put on|start)(?: me)?(?: some)? (?P<w>{music.MOODS}(?: {music.MOODS})?) (?:songs|music|tunes|vibes|playlist)", rf"(?:play|put on)(?: me)? something (?P<w>{music.MOODS})")
def _mood(m, st):
    return st.step("song", what=m["w"] + " music", kind="playlist") if not st.opened else None


def _song(st, what: str, sure: bool, kind: str = "", only: bool = False):
    """By name: at once when it is surely music (said so, a known artist, or played before). Everything else is for Claude."""
    import spotify
    what = what.strip()
    if re.search(r"\b(?:youtube|video|movie|film|show|series|episode|netflix|twitch|game|trailer|clip|stream|apple music|soundcloud|anghami|stremio|podcast)\b|يوتيوب|مقطع|فيديو|فلم|فيلم|مسلسل|حلقه|انغامي", what):
        return None
    if re.match(r"(?:before|after) (?:this|that)\b", what) or re.search(r"\S when (?:the|my|our|i|we|they|he|she|you)\b", what):
        return None                                     # "the song after this one", "some jazz when the guests arrive": no name, and not now
    if re.match(r"(?:about|for when|that (?:you|makes|fits)|you |عن |تناسب|تحبين|انت[يى]? |من ذوقك|علي ذوقك|علي كيفك|حلوه?$|حزين|رايق|هادي|حماسي)", what):
        return None                                     # what it should be like, not what it is called: searched as a name it takes 9 seconds and finds nothing
    # "open YouTube and play X" means there; "open Discord and play X" is two things
    where = st.opened and (st.site or st.app in (actions.PLAYERS | actions.BROWSERS) - {"Spotify"})
    sure = sure or what in music.ARTISTS
    if where or not what or re.fullmatch(r"(?:it|this|that|me|something|anything|a|some|any|another|the|my|شي|اي|لي|ثاني|ثانيه|علي ذوقك)(?: .*)?", what):
        return None
    if HUMS.fullmatch(what.strip()):
        return None
    got = st.step("song", what=what, **({"kind": kind} if kind else {}), **({"only": True} if only else {}))
    if sure or spotify.known(what):
        return got
    st.perhaps = got if st.alone else None               # without Claude: a song, when no other rule knows these words ("حطي" is said of everything)
    return None


@_rule("en", r"(?:play|put on)(?: me)?(?: the)? (?P<k>song|album|artist|playlist) (?P<w>.+?)(?: (?:on|in|from) spotify)?", r"(?:play|put on)(?: me)? (?P<w>.+?)(?P<s> (?:on|in|from) spotify)",
       r"(?:play|put on)(?: me)? (?P<w>.+ by .+)", r"(?:play|put on)(?: me)? some (?P<k2>(?P<w>(?!of\b|more\b|video|movie|youtube|game).+))", r"(?:play|put on)(?: me)? (?P<w>.+)")
def _play_song(m, st):
    g = m.groupdict()
    return _song(st, m["w"], bool(g.get("k") or g.get("k2") or g.get("s") or " by " in m["w"]), g.get("k") or "", bool(g.get("s")) or m[0].endswith("spotify"))


@_rule("ar", r"(?:شغل|شغلي|حط|حطي|سمعني|سمعيني)(?: لي)? (?:اغنيه|اغاني|موسيقي|موسيقا|اي اغنيه)(?: (?:في|ب|علي) ?سبوتي?فاي)?")
def _ar_any_song(m, st):
    return st.step("song", what="", any=True)


@_rule("ar", r"(?:شغل|شغلي|حط|حطي|سمعني|سمعيني)(?: لي)? (?P<k>اغنيه|اغاني|البوم) (?P<w>.+?)(?: (?:في|ب|علي) ?سبوتي?فاي)?", r"(?:شغل|شغلي|حط|حطي|سمعني|سمعيني)(?: لي)? (?P<w>.+?) (?P<s>(?:في|ب|علي) ?سبوتي?فاي)", r"(?:شغل|شغلي|حط|حطي|سمعني|سمعيني)(?: لي)? (?P<w>.+)")
def _ar_play_song(m, st):
    g = m.groupdict()
    if re.search(r"يوتيوب|مقطع|فيديو", m["w"]):
        return None
    return _song(st, m["w"], bool(g.get("k") or g.get("s")), "album" if g.get("k") == "البوم" else "artist" if g.get("k") == "اغاني" else "")


@_rule("en", r"(?:play|put on|show|open)(?: me)? (?:an? |some )?(?P<w>(?:funny|cute|cool|short|relaxing|scary|cat|dog|car|cooking|football|soccer|nature|space|science|magic|baby|animal)(?: \w+)?) (?:videos?|clips?)(?: on youtube)?")
def _some_video(m, st):
    return st.step("video", what=m["w"] + " videos") if not st.opened else None


@_rule("en", r"(?:play|put on)(?: me)? (?P<w>.+) (?:on|in|from) youtube", r"play (?P<w>(?!youtube).+) youtube video")
def _play_video(m, st):
    return None if st.opened or len(m["w"].split()) > 10 or re.fullmatch(r"(?:it|this|that|something|anything|(?:the|a|some|any|another|my) .*(?:video|one|song|music|thing)s?)", m["w"]) else st.step("video", what=m["w"])


@_rule("ar", r"(?:شغل|شغلي|حط|حطي)(?: لي)? (?:(?:مقطع|فيديو) )?(?P<w>.+?) (?:في |علي |ب)(?:ال)?يوتيوب")
def _ar_play_video(m, st):
    return None if st.opened or re.match(r"(?:شي|اي|ال?مقطع|ال?فيديو|هذا|هذي|ثاني)\b", m["w"]) else st.step("video", what=m["w"])


# The video or song that is on: jump, speed, subtitles, skip the intro (player.py does it, and says how sure it is).
_THING = r"(?: (?:in|on|of) (?:the |this )?(?:video|movie|song|show|episode|film|clip|podcast))?"
_AR_FAR = r"(?:(?P<n>\d{1,4}|[\u0621-\u064a]+(?: [\u0621-\u064a]+)?) )?(?P<u>ثانيه|ثواني|دقيقتين|دقيقه|دقايق|دقائق)"
_AR_THING = r"(?: (?:في |ب)?(?:ال|ه?ال)?(?:فيديو|مقطع|فلم|فيلم|اغنيه|حلقه|مسلسل))?"


def _jump(m, st):
    g = m.groupdict()
    long = 1 / 6
    if u := g.get("u"):
        n = _number(g["n"]) if g.get("n") and g["n"] not in _LEVEL else None      # "نص دقيقه" is half of one; 50 is what "half" means for the volume
        long = quick_answers.minutes(str(n) if n is not None else g.get("n") or "", u)
    if st.opened or not long or long > 180:
        return None
    return st.step("player", act="seek_by", value=round(long * 60) * (-1 if g.get("back") else 1))


_rule("en", rf"(?:skip|jump|go|seek|move|fast forward)(?: ahead| forward| forwards)?(?: by)? {_LONG}(?: ahead| forward| forwards)?{_THING}", rf"(?:skip|jump) (?:ahead|forward)(?: a (?:bit|little))?{_THING}", rf"fast forward(?: a (?:bit|little))?{_THING}",
      rf"(?P<back>(?:go|jump|skip|seek|move) back(?:ward|wards)?|rewind)(?: (?:the )?(?:video|movie|song|it))?(?: by)? {_LONG}{_THING}", r"(?P<back>rewind)(?: (?:it|(?:the )?(?:video|movie|song)))?(?: a (?:bit|little))?")(_jump)
_rule("ar", rf"(?:قدم|قدمي|قدميه|قدميها|مشي|طوف|طوفي|نط|نطي){_AR_THING} {_AR_FAR}{_AR_THING}", r"(?:قدم|قدمي) (?:ال)?(?:فيديو|مقطع|فلم|حلقه)(?: شوي)?",
      rf"(?P<back>ارجع|ارجعي|رجع|رجعي|رجعيه|رجعيها){_AR_THING} {_AR_FAR}(?: (?:ورا|لورا))?{_AR_THING}")(_jump)


@_rule("en", r"(?:(?:play|set|put|make|run|watch)(?: (?:it|this|(?:the )?(?:video|movie|speed|playback speed)))?(?: (?:at|to|in|on))? )?(?P<s>double|normal|half|regular|\d(?:\.\d{1,2})?)(?: ?x| times)?(?: (?:the )?speed)",
       r"(?:speed (?:it|the video|this)(?: up)?|(?:play|set|put)(?: (?:it|this|the video|the speed))?) (?:at|to) (?P<s>\d(?:\.\d{1,2})?)(?: ?x| times)?")
def _speed(m, st):
    v = {"double": 2.0, "normal": 1.0, "regular": 1.0, "half": 0.5}.get(m["s"]) or float(m["s"])
    return st.step("player", act="speed", value=v) if not st.opened and 0.25 <= v <= 4 else None


@_rule("ar", r"(?:(?:خل|خلي|حط|حطي|شغل|شغلي)(?:ه|ها)?(?: الفيديو)? (?:علي )?)?(?:ال)?(?:سرع[هة]) (?:ال)?(?P<s>عاديه|مضاعفه|دبل|\d(?:\.\d{1,2})?)")
def _ar_speed(m, st):
    v = {"عاديه": 1.0, "مضاعفه": 2.0, "دبل": 2.0}.get(m["s"]) or float(m["s"])
    return st.step("player", act="speed", value=v) if not st.opened and 0.25 <= v <= 4 else None


@_rule("en", r"(?:turn|switch|put) (?P<v>on|off) (?:the )?(?:subtitles?|captions?)", r"(?:turn|switch|put) (?:the )?(?:subtitles?|captions?) (?P<v>on|off)", r"(?:the )?(?:subtitles?|captions?) (?P<v>on|off)|(?P<w>show|hide|remove) (?:the )?(?:subtitles?|captions?)")
def _subtitles(m, st):
    g = m.groupdict()
    return st.step("player", act="subtitles", value="off" if (g.get("v") or g.get("w")) in ("off", "hide", "remove") else "on") if not st.opened else None


@_rule("ar", r"(?P<w>شغل|شغلي|حط|حطي|طلع|طلعي|طف|طفي|شيل|شيلي|سكر|سكري) (?:ال)?(?:ترجمه|سبتايتل)")
def _ar_subtitles(m, st):
    return st.step("player", act="subtitles", value="off" if m["w"].rstrip("ي") in ("طف", "شيل", "سكر") else "on") if not st.opened else None


@_rule("en", r"skip (?:the |this )?(?:intro|opening|recap|ad|ads|advert|commercial)")
@_rule("ar", r"(?:تخط|تخطي|سكب|طوف|طوفي|عد|عدي) (?:ال)?(?:مقدمه|انترو|اعلان|الاعلان|الاعلانات|اعلانات)")
def _skip_intro(m, st):
    return st.step("player", act="skip") if not st.opened else None


@_rule("en", r"(?:put|send) (?:the |my |this )?(?:mac|computer|laptop|macbook) (?:to|in|into) sleep(?: mode)?", r"(?:sleep|suspend) (?:the |my |this )?(?:mac|computer|laptop|macbook)")
@_rule("ar", r"(?:نوم|نومي|سو سليب|سوي سليب|حط سليب|حطي سليب)(?: ل)? ?(?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر)")
def _mac_sleeps(m, st):
    return st.step("sleep")


def _while(m) -> float:
    return quick_answers.minutes(m["n"], m["u"]) or 0


@_rule("en", rf"(?:(?:put|send) (?:the |my |this )?(?:mac|computer|laptop|macbook) (?:to|in|into) sleep|sleep (?:the |my |this )?(?:mac|computer|laptop|macbook)|sleep) in {_LONG}", r"(?P<no>cancel (?:the |my )?(?:mac's |mac )?sleep(?: timer)?)")
@_rule("ar", rf"(?:نوم|نومي) (?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر) بعد {_AR_LONG}", r"(?P<no>(?:الغ|كنسل)ي? نوم (?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر))")
def _mac_sleeps_later(m, st):
    if st.opened or not m.groupdict().get("no") and not 1 <= _while(m) <= 12 * 60:
        return None
    return st.step("tell", what="sleep_in", **({} if m.groupdict().get("no") else {"minutes": _while(m)}))


@_rule("en", rf"keep (?:the |my |this )?(?:mac|computer|laptop|macbook|screen) (?:awake|on)(?: for {_LONG})?", r"(?P<no>(?:stop keeping|(?:do not|don't) keep) (?:the |my |this )?(?:mac|computer|laptop|macbook|screen) (?:awake|on)(?: anymore)?)")
@_rule("ar", rf"خلي? (?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر|شاشه) (?:صاحيه?|شغاله?)(?: لمده {_AR_LONG})?", r"(?P<no>(?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر) عادي ينام|خلي? (?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر) ينام عادي)")
def _keep_awake(m, st):
    g = m.groupdict()
    long = _while(m) if g.get("u") else 0
    if st.opened or long and not 1 <= long <= 12 * 60:
        return None
    return st.step("tell", what="stay_up", on=not g.get("no"), **({"minutes": long} if long else {}))


@_rule("en", r"(?:what|which app|what app|which program)(?:'s| is) (?:using|eating|taking)(?: up)?(?: all| most| the most)?(?: of)?(?: my| the)? (?:(?P<m>memory|ram)|cpu|processor)(?: right now)?", r"(?:what|which app|what app|which program) (?:uses|takes|eats) (?:the )?most (?:(?P<m>memory|ram)|cpu)(?: right now)?")
@_rule("ar", r"(?:وش|ايش|اي (?:تطبيق|برنامج)|وش (?:التطبيق|البرنامج)) (?:اللي )?(?:ماكل|ياكل|يستهلك|مستهلك|ماخذ|ياخذ) (?:اكثر )?(?:ال)?(?:(?P<m>رام|ذاكره)|معالج)(?: الحين)?")
def _most_hungry(m, st):
    return st.step("tell", what="hungry", of="memory" if m["m"] else "cpu") if not st.opened else None


@_rule("en", r"(?P<a>start|begin) (?:a |the |my )?(?:new )?stop ?watch", r"(?P<a>stop|end) (?:the |my )?stop ?watch", r"(?:how (?:much|long) is (?:on )?the stop ?watch(?: (?:at|on))?|(?:check|read) the stop ?watch|what does the stop ?watch say)(?P<a>)")
@_rule("ar", r"(?P<a>شغل|ابد|حط)ي? (?:(?:ال)?ساعه (?:ال)?ايقاف|(?:ال)?ستوب ?ووتش)", r"(?P<a>وقف)ي? (?:(?:ال)?ساعه (?:ال)?ايقاف|(?:ال)?ستوب ?ووتش)", r"كم (?:صارت |في )?(?:(?:ال)?ساعه (?:ال)?ايقاف|(?:ال)?ستوب ?ووتش)(?P<a>)")
def _stop_watch(m, st):
    return st.step("tell", what="stopwatch", act="read" if not m["a"] else "stop" if m["a"] in ("stop", "end", "وقف") else "start") if not st.opened else None


@_rule("en", rf"(?:turn|switch) off (?:the |my |this )?{_SCREENS}", rf"(?:turn|switch) (?:the |my |this )?{_SCREENS} off", rf"put (?:the |my )?{_SCREENS} to sleep", r"screen off")
@_rule("ar", r"(?:اطف|طف)ي? (?:الشاشه|شاشه (?:الماك|الجهاز|اللابتوب))")
def _screen_off(m, st):
    return st.step("sleep", screen=True) if not st.opened else None


# A bare "pause" or "stop" is about her, not the music: the dialogue part decides that one.
@_rule("en", rf"(?:pause|stop|hold|turn off) {_TUNE}(?: playing)?", r"pause (?:it|this|that|(?P<p>.+))", rf"stop playing(?: {_TUNE})?")
def _pause(m, st):
    p = m.groupdict().get("p")
    if p and not re.fullmatch(_TUNE, p) and _target(p)[0] is None:
        return None
    if p and (t := _target(p)[0]) and t.name not in actions.PLAYERS | {"YouTube", "Netflix", "Shahid", "Twitch"}:
        return None
    return st.step("media", act="pause")


@_rule("en", r"let me (?:see|look at|have a look at) (?:my |the )?(?P<n>[\w ]+?)(?: app)?")
def _let_me_see(m, st):
    app = _app(m["n"])
    return st.step("open", name=app) if app else None    # "let me see my photos"; "let me see" alone is nothing


@_rule("en", r"hold (?:the |this )?(?:music|song|track|video|movie|film|podcast)(?: (?:for|just) (?:a|one) (?:sec|second|moment|minute|bit))?")
def _hold(m, st):
    return st.step("media", act="pause")


@_rule("en", r"(?:go |take me |scroll )?(?:all the way |right )?(?:down |up )?to the (?:very )?(?P<e>bottom|top)(?: of (?:the|this) page)?")
def _all_the_way(m, st):
    return st.on_front("scroll", dir="up" if m["e"] == "top" else "down", to_end=True)


@_rule("en", rf"(?:resume|unpause|continue|keep playing|start playing|carry on with)(?: {_TUNE}| playing)", r"play (?:it|this|(?:the|this|that) (?:music|video|song|track|movie|film|show|podcast|episode))(?: again)?",
       r"unpause(?: it)?", r"(?:press|hit) (?:the )?play(?: button)?", r"resume playback")
def _play(m, st):
    return st.step("media", act="play") if not st.opened else None


@_rule("en", r"(?:(?:play|go to|skip to) )?(?:the )?next (?:song|track|video|one|episode)", r"skip (?:this |the |that )?(?:song|track|one|video)", r"next song please")
def _next(m, st):
    if m.group(0).endswith("one") and _last_op(st, "tab") and st.last.args.get("act") in ("next", "previous", "number"):
        return st.on_front("tab", act="next")
    if m.group(0).endswith("one") and not _last_op(st, "media"):
        return None
    return st.step("media", act="next") if not st.opened else None


@_rule("en", r"(?:(?:play|go to|go back to|skip to|skip back to) )?(?:the )?previous (?:song|track|video|episode)", r"(?:go )?back (?:a|one) (?:song|track)")
def _previous(m, st):
    return st.step("media", act="previous") if not st.opened else None


# the Mac itself
@_rule("en", rf"(?:(?:take|grab|get|capture|make|snap) (?:me )?)?(?:(?:a|another|one) )?screenshot(?: of (?:the |my |this )?(?:whole |entire )?{_SCREENS})?",
       rf"(?:capture|screenshot) (?:the |my |this )?(?:whole |entire )?{_SCREENS}")
def _shot(m, st):
    return st.step("screenshot")


@_rule("en", r"lock (?:the |my |this )?(?:screen|mac|computer|laptop|macbook)")
def _lock(m, st):
    return st.step("lock")


@_rule("en", r"(?:(?:turn on|switch to|switch on|enable|go to|go|use|activate|put on|change to|set) )?(?:the )?(?P<d>dark|light|night) mode(?: on)?",
       r"(?:turn|switch) (?:the )?(?P<d>dark|light) mode on", r"(?:turn off|switch off|disable|exit|leave|get out of) (?:the )?(?P<off>dark|light) mode",
       r"(?:turn|switch) (?:the )?(?P<off>dark|light) mode off", r"(?P<t>toggle) (?:the )?(?:dark|light) mode")
def _look(m, st):
    g = m.groupdict()
    if g.get("t"):
        return st.step("appearance", mode="toggle")
    on = g.get("d") or {"dark": "light", "light": "dark"}[g["off"]]
    return st.step("appearance", mode="light" if on == "light" else "dark")


# once more
def _again(st: _State, factor: float) -> Step | None:
    if st.repeated:
        return None  # "again and again" is a way of speaking, not two commands
    st.repeated = True
    s = actions.scaled(st.last, factor) if st.last and not st.opened else None
    return Step(s.op, {**{k: v for k, v in s.args.items() if k not in ("lang", "app")}, **({"lang": "ar"} if st.ar else {})}) if s else None


@_rule("en", r"again|once more|one more time|(?:do|did) (?:it|that|this) (?:again|once more|one more time)|same (?:thing )?again|another one|one more|more|some more|keep going")
def _repeat(m, st):
    if m.group(0) == "keep going" and not _last_op(st, "scroll"):
        return None  # otherwise it is said to her, about her work
    return _again(st, 1)


@_rule("en", r"(?:just )?(?:a )?(?:little|little bit|tiny bit|bit|tad|touch) (?P<d>more|less|further)|(?P<l>less|a lot more|much more|way more)")
def _nudge(m, st):
    if m["l"]:
        return _again(st, -0.5 if m["l"] == "less" else 2)
    return _again(st, -0.5 if m["d"] == "less" else 0.5)


# "Open home" on a web page is its Home button. Where there is not exactly one, button_names.press says so and Claude looks.
@_rule("en", r"(?:open|open up|click|click on|tap|hit|go to|go back to|take me to|take me back to) (?:the |my )?home(?: ?page| button| tab)?")
@_rule("ar", r"(?:افتحي?|روحي?|ارجعي?|اضغطي?|وديني)(?: لي)? ?(?:على |الي |لل?)?(?:ال)?(?:صفحه )?(?:ال)?ر[ئي]يسيه")
def _home_button(m, st):
    return st.step("touch", name="home") if st.front in actions.BROWSERS and not st.opened else None


# opening, hiding, quitting: last, because a name can be anything
@_rule("en", r"(?:open|open up|launch|bring up|pull up|switch to|switch over to|switch back to|switch me to|jump to|go to|go back to|go into|go on|take me to|take me back to|bring me to|focus on|focus|get me to) (?P<n>.+)",
       r"(?P<v>start|start up|run|fire up|boot up) (?P<n>.+)", r"(?P<s>show|show me|get|get me|give me) (?P<n>.+)", r"bring (?P<n>.+?) (?:to the front|up|forward|to front)")
def _open_en(m, st):
    g = m.groupdict()
    if A_THING.fullmatch(m.group(0)):
        return None
    return _open(st, g["n"], "run" if g.get("v") else "show" if g.get("s") else "open", bool(re.match(r"(?:open|launch|start|fire up|boot up)\b", m.group(0))))


@_rule("en", r"(?:turn off|shut down|get rid of|close out of|(?:i am|i'?m|we'?re) (?:all )?(?:done|finished) with) (?P<n>.+)", r"(?:close|shut|turn) (?P<n>.+) (?:down|off)", r"(?P<n>.+?) can go(?: now| away)?")
def _done_with(m, st):
    """More ways to say close. Only with the exact name of an app: "turn off the lights" and "I'm done with this" are something else."""
    if re.fullmatch(r"(?:this|the|that|current|my|\s)*tab", m["n"]):
        return st.on_front("tab", act="close") if m.group(0).startswith("get rid") and st.in_browser() else None
    app = _app(m["n"]) if not m["n"].endswith(" window") else None
    if app == "TV" or re.fullmatch(r"turn .+ down", m[0]):
        return None                                      # "turn the TV down" is about the one in the room
    return st.step("quit", app=app) if app else None


@_rule("en", r"put (?P<n>.+) away")
def _put_away(m, st):
    app = _app(m["n"])
    return st.step("hide", app=app) if app else None


@_rule("en", r"get (?:me )?(?P<n>.+?)(?: up| open| running| going)", r"get me (?P<n>.+)", r"i (?:need|want) (?P<n>.+?)(?: open| up)?", r"(?:show me|let me see) (?P<n>.+)")
def _want_en(m, st):
    n = re.sub(r"^(?:to (?:open|see|use) )", "", m["n"])
    if re.fullmatch(r"(?:a |another |one more )?(?:new )?tab", n):
        return st.on_front("tab", act="new")
    t, sure = _target(n)
    if not t or t.name == "Desktop" or t.kind != "folder" and not sure and t.name in (NEEDS_APP_WORD | ASKS_FOR_CONTENT) - {"Calculator"} and not re.search(r" (?:up|open|running)$", m.group(0)) or t.kind == "folder" and not re.search(r"^(?:my|the)\b|folder", n):
        return None                                      # "I need photos", "show me notes about Riyadh": that is about what is in them
    return _open(st, n)


@_rule("en", r"i (?:need|want) (?P<n>.+?) (?:on|to) the (?P<s>left|right)(?: side| half)?")
def _want_side(m, st):
    app = _app(m["n"])
    return st.window(m["s"], app) if app else None


@_rule("en", rf"(?:(?:even|and|a) )*(?:(?P<a>{_AMOUNT}) )?(?:back )?(?P<d>up|down|higher|lower)(?: (?P<b>{_AMOUNT}))?(?: still)?")
def _further(m, st):
    """"Up a bit more", "now back up": the same thing as a moment ago, that way. Alone it could be the volume, a page or a list."""
    up, amount = m["d"] in ("up", "higher"), m["a"] or m["b"]
    if _last_op(st, "volume", "brightness") and not st.opened:
        return _level(st, st.last.op, up, amount)
    return st.on_front("scroll", dir="up" if up else "down", pages=_size(amount, 0.3, 0.6, 1.5)) if _last_op(st, "scroll") else None


@_rule("en", r"(?:go|move) (?P<d>up|down)")
def _go_up(m, st):
    return st.on_front("scroll", dir=m["d"], pages=0.6) if _last_op(st, "scroll") else None      # alone it could be the volume, a page or a list


@_rule("en", r"take me back(?: to the (?:page before|last page|previous page|page i was on))?")
def _take_me_back(m, st):
    return st.on_front("page", act="back") if st.in_browser() else None


@_rule("en", r"(?P<m>dark|light) mode on")
def _mode_on(m, st):
    return st.step("appearance", mode=m["m"])


@_rule("en", r"skip (?:this|that)(?: one)?", r"(?P<r>resume)")
def _skip_one(m, st):
    return st.step("media", act="play" if m.groupdict().get("r") else "next") if (st.front in actions.PLAYERS - actions.BROWSERS or _last_op(st, "media")) and not st.opened else None


@_rule("en", r"(?:re)?open (?:the|that|my)(?: last)? tab (?:that )?i (?:just )?closed(?: again)?")
def _open_closed(m, st):
    return st.on_front("tab", act="reopen") if st.in_browser() else None


@_rule("en", r"(?:go |scroll )?all the way (?:back )?(?P<d>up|down)")
def _all_the_way_there(m, st):
    return st.on_front("scroll", dir=m["d"], to_end=True)


_GOOGLE_DID = re.compile(r"(?!(?:how|what|who|why|when|where|which|whose) |(?:is|are|was|were|can|could|does|do|did|has|have|will|would|should) (?:it|there|he|she|they|you|we|i|my|this|that) )(?:\S+ )?(?<!that )(?<!which )(?<!who )(?:is|isn'?t|was|wasn'?t|were|are|has|hasn'?t|had|have|does|doesn'?t|did|didn'?t|can|can'?t|could|will|won'?t|would|should|might|may|must)(?: |$)"
                        r"|(?:just|also|already|never|always|really|still|knows?|pays?|owns?|says?|said|wants?|makes?|made|bought|launched|released|announced|changed|killed|closed|opened|fired|hired|keeps|gives|gave|got|lost|works|crashed|plus)(?: |$)")


@_rule("en", r"(?:search|look up|look)(?: on| in)? (?P<w>google|youtube|you tube) for (?P<q>.+)", r"(?P<w>google) (?P<q>.+)",
       r"(?:search for|search|look up) (?P<q>.+) on (?P<w>google|youtube|you tube)")
def _search_en(m, st):
    if m.group(0).startswith("google ") and _GOOGLE_DID.match(m["q"]):
        return None                                      # "Google was founded in 1998" is about the company
    if m.group(0).startswith("google ") and _target(m.group(0))[0]:
        return None  # "google maps" is a name, not a search for maps
    return _search(st, "Google" if m["w"] == "google" else "YouTube", m["q"])


# In an app that has its own link for it. What she should choose ("something good") and what belongs to a bigger wish is left to Claude.
_NO_TITLE = re.compile(r"\b(?:then|tell|send|book|buy|reply|summari[sz]e|my|yesterday|something|anything|everything|whatever|what|which|how|where|why)\b"
                       r"|\bو(?:قل|رسل|ارسل|احجز|اشتر|افتح|عط|خبر|شوف|لخص|شغل)|\b(?:شي|اي شي|حقي|وش|ايش|كيف|وين)\b")


def _in_app(st: _State, app: str, what: str) -> Step | None:
    app, what = actions.finds_in(app.strip()), re.sub(r"^(?:for|عن|علي) ", "", what.strip())
    if not app or not what or len(what.split()) > 8 or _NO_TITLE.search(what) or what in _POINTERS:
        return None
    st.app, st.opened, st.site = app, True, False
    return st.step("open", name=app, find=what)


def _just_there(st: _State, what: str) -> str:
    """No app named: the one opened in this sentence, or just before and still in front. Being in front is not enough: "search for cheap flights" is no
    word for the film that is on. With a place in it ("cats on Pinterest") it isn't meant for that app."""
    if re.search(r"\b(?:in|on|at|from)\b|(?:^|\s)(?:في|علي|من) ", what):
        return ""
    if st.opened:
        return st.app
    return st.front if st.last and st.last.op == "open" and not st.last.args.get("url") and st.front and st.last.args.get("name") == st.front else ""


@_rule("en", r"(?:search for|search|look for|look up|find(?! (?:me|us)\b)) (?P<q>.+) (?:in|on) (?:the )?(?P<a>\S+(?: \S+){0,2}?)(?: app)?", r"(?:search|look)(?: in| on)? (?:the )?(?P<a>\S+(?: \S+){0,2}?)(?: app)? for (?P<q>.+)",
       r"search (?:for )?(?P<q>.+)")
def _search_app(m, st):
    a = m.groupdict().get("a") or _just_there(st, m["q"])
    return _in_app(st, a, m["q"]) if a else None


@_rule("ar", r"(?:ابحث|ابحثي|دور|دوري)(?: لي)? (?:عن |علي )?(?P<q>.+) (?:في |علي )(?:تطبيق )?(?P<a>\S+(?: \S+){0,2}?)", r"(?:ابحث|ابحثي|دور|دوري)(?: لي)? (?:في |ب|علي )(?:تطبيق )?(?P<a>\S+) (?:عن |علي )(?P<q>.+)",
       r"(?:ابحث|ابحثي)(?: لي)? عن (?P<q>.+)")
def _ar_search_app(m, st):
    a = m.groupdict().get("a") or _just_there(st, m["q"])
    return _in_app(st, a, m["q"]) if a else None


@_rule("en", r"(?:type|write|put|enter|search)(?: in| for)? (?P<q>.+?) (?:in|into|on) (?:the |that |its )?search(?: ?(?:bar|field|box))?")
def _in_its_search(m, st):
    a = st.app if st.opened else st.front
    return _in_app(st, a, m["q"]) if a and not re.match(r"(?:an?|any|some|the) (?:\w+ )?(?:name|title|movie|film|show|series|word|thing)\b", m["q"]) else None


@_rule("en", r"close")
def _close(m, st):
    """The bare word counts only right after she opened something."""
    if app := _just_opened(st):
        return st.window("close", app)
    return st.on_front("tab", act="close") if _tab_just_made(st) else None


@_rule("en", r"(?:close|shut) (?:all|every)(?: of)?(?: the| my)?(?: open)? windows? (?:of|in|from) (?P<n>.+)", r"(?:close|shut) (?:all|every)(?: of)?(?: the| my)? (?P<n>.+?)(?:'s?)? windows?")
@_rule("ar", r"(?:سكر|قفل|غلق)ي? (?:كل|جميع) (?:ال)?(?:نوافذ|شبابيك) (?:تطبيق |برنامج )?(?P<n>.+)", r"(?:سكر|قفل|غلق)ي? (?:نوافذ|شبابيك) (?:تطبيق |برنامج )?(?P<n>.+) (?:كلها|كلهم)")
def _close_all(m, st):
    """Only of an app that is named: every window of the Mac is too much to lose."""
    app = _app(m["n"])
    return st.window("close_all", app) if app and not st.opened else None


def _app_or_tab(n: str, name: str | None, st: _State) -> Step | None:
    """Some sites have an app of the same name with "Desktop" behind it. The one he just opened or has in front is meant; with that app open behind a browser it can be either, so Claude looks."""
    if not name:
        return None
    if app := _app(re.sub(r"^(?:the |my )", "", n) + " desktop") or _app(name + " desktop"):
        if app in (st.app, st.front, _just_opened(st)) or actions.running(app) and st.front not in actions.BROWSERS:
            return st.step("quit", app=app)
        if actions.running(app):
            return None
    return st.step("site_tab", act="close", name=name)


@_rule("en", r"(?:quit|exit|close|close down|kill|shut) (?P<n>.+)")
def _quit(m, st):
    if re.fullmatch(r"(?:the |this |that |my |current )*window|it|this|that", m["n"]) and not m.group(0).startswith(("kill", "shut")):
        if m.group(0).startswith("close"):
            if m["n"] in ("it", "this", "that") and (app := _just_opened(st)):       # "this window" is the one in front
                return st.window("close", app)
            if m["n"] in ("it", "this", "that") and _tab_just_made(st):
                return st.on_front("tab", act="close")
            if m["n"] in ("it", "this", "that") and not st.app and st.front in actions.BROWSERS | {""}:
                return None  # the tab, a popup or the window with all the tabs? too much to lose
            return st.window("close")
        return st.step("quit", **({"app": st.app} if st.app else {})) if m["n"] == "it" and (st.app or st.front) else None
    if re.fullmatch(r"(?:the|this|that) (?:app|application|program)", m["n"]):
        return st.step("quit", **({"app": st.app} if st.app else {}))
    if m["n"].endswith(" window"):
        app = _app(m["n"])
        return st.window("close", app) if app else None
    if app := _app(m["n"]):
        return st.step("quit", app=app)
    if (t := actions.heard(m["n"])) and t.kind == "app" and t.name == (st.app or st.front):      # "close streaming" with Stremio in front
        return st.step("quit", app=t.name)
    site = _site(re.sub(r" (?:site|website)$", "", m["n"])) if m.group(0).startswith("close") else None
    if site and re.search(r" (?:site|website)$", m["n"]):
        return st.step("site_tab", act="close", name=site)
    return _app_or_tab(m["n"], site, st)


@_rule("en", r"(?:reopen|restart|relaunch) (?:the )?(?P<n>.+?)(?: app)?", r"(?:close|quit) (?P<n>.+?)(?: and then| and| then)? (?:reopen it|open it again|open it back up|restart it|relaunch it)",
       r"(?:close|quit) and reopen (?P<n>.+)")
def _restart_app(m, st):
    app = _app(m["n"])                                  # "restart the Mac" and "reopen the tab" are something else
    return st.step("reopen", app=app) if app and not st.opened else None


@_rule("ar", r"(?:سكر|سكري|قفل|قفلي) (?P<n>.+?) و ?(?:افتحه|افتحيه|افتحها|افتحيها|ارجع افتحه|ارجعي افتحيه)(?: مره ثانيه| من جديد)?", r"(?:اعد|اعيدي|عيدي|عيد) (?:تشغيل|فتح) (?P<n>.+)")
def _ar_restart_app(m, st):
    app = _app(m["n"])
    return st.step("reopen", app=app) if app and not st.opened else None


@_rule("en", r"(?:show me (?:the |my )?|show (?:the |my )|go to (?:the |my )?)desktop", r"hide (?:everything|all(?: the)? (?:windows|apps))", r"minimi[sz]e (?:all|every)(?: of)?(?: the| my)?(?: open)? windows?")
def _desktop(m, st):
    return st.step("desktop") if not st.opened else None


@_rule("ar", r"(?:وريني|ورني|اعرض|اعرضي|طلع|طلعي)(?: لي)? سطح المكتب", r"(?:خف|خفي|اخف|اخفي) (?:كل شي|كل النوافذ|كل التطبيقات)", r"(?:صغر|نزل)ي? (?:لي )?(?:كل|جميع) (?:النوافذ|الشبابيك)(?: المفتوحه)?")
def _ar_desktop(m, st):
    return st.step("desktop") if not st.opened else None


@_rule("en", r"find(?: something)? (?:in|on) (?:this|the) page", r"open (?:the )?find(?: bar)?")
def _find_bar(m, st):
    return st.step("press", keys="cmd+f") if st.front in actions.BROWSERS and not st.opened else None


@_rule("en", r"hide (?P<n>.+)")
def _hide(m, st):
    ok, app = _which(m["n"])
    app = app or st.app or m["n"] in ("it", "this", "that") and _just_opened(st)
    return st.step("hide", **({"app": app} if app else {})) if ok else None


# ---- Arabic (spelling evened out by norm: ا for أإآ, ه for ة, ي for ى) ----
def _v(*stems: str) -> str:
    """Imperatives as people say them: افتح / افتحي / افتح لي / تفتح / تفتحين."""
    return r"(?:ت|ا)?(?:" + "|".join(stems) + r")(?:ي|ين|لي)?(?: لي| لنا)?"


_AR_LITTLE = r"(?:شوي(?:ه|تين|ات)?|قليل|شوي بس|بس شوي|كمان شوي|شوي كمان|شوي زياده|زياده شوي)"
_AR_LOT = r"(?:كثير|واجد|بقوه|مره|مره كثير)"
_AR_AMOUNT = rf"(?:{_AR_LITTLE}|{_AR_LOT}|اكثر|زياده|كمان|بعد)"
_AR_WIN = r"(?:النافذه|الشباك|الويندو|هالنافذه|هذي النافذه)"
_AR_FULL = r"(?:ملء الشاشه|شاشه كامله|الشاشه كامله|كامل الشاشه|علي كامل الشاشه|علي الشاشه كامله|ملء شاشه)"


def _ar_size(amount: str | None, little: float, normal: float, lot: float) -> float:
    if amount and re.fullmatch(_AR_LITTLE, amount):
        return little
    return lot if amount and re.fullmatch(_AR_LOT, amount) else normal


def _ar_app(name: str | None) -> tuple[bool, str]:
    if not name or re.fullmatch(_AR_WIN + r"|التطبيق|البرنامج|ه|ها", name):
        return True, ""
    app = _app(name)
    return app is not None, app or ""


@_rule("ar", rf"{_v('كبر')} الشاشه", rf"كبر(?:ه|ها)? {_AR_FULL}", rf"(?:خل|حط|سو)(?:ي)?(?:ه|ها)? (?:علي )?{_AR_FULL}", _AR_FULL,
       rf"(?:خل|خلي|حط) (?P<w>.+?) (?:علي )?{_AR_FULL}")
def _ar_full(m, st):
    ok, app = _ar_app(m.groupdict().get("w"))
    return st.window("fullscreen", app) if ok else None


@_rule("ar", rf"(?:اطلع|طلع|اخرج|طلعني|طلعيني|اطلعي|اخرجي)(?:ه|ها)? من (?:ال)?{_AR_FULL}", rf"(?:سكر|الغ|الغي|وقف|شيل) {_AR_FULL}", r"صغر(?:ي)? الشاشه", r"رجع(?:ي)? الشاشه(?: زي (?:ما كانت|اول))?")
def _ar_exit_full(m, st):
    # "صغر الشاشة" is only clear when the window was just made big
    if m.group(0).startswith(("صغر", "رجع")) and not (_last_op(st, "window") and st.last.args.get("op") in ("fullscreen", "maximize")):
        return None
    return st.window("exit_fullscreen")


@_rule("ar", rf"{_v('كبر')}(?: ?(?:ه|ها)| {_AR_WIN})", r"(?:كبره|كبرها|كبريه|كبريها)")
def _ar_max(m, st):
    return st.window("maximize")


@_rule("ar", rf"صغر(?:ي)? {_AR_WIN}", r"(?:صغره|صغرها)", rf"نزل(?:ي)? {_AR_WIN}(?: تحت)?")
def _ar_min(m, st):
    if m.group(0) in ("صغره", "صغرها"):
        return st.window("exit_fullscreen") if _last_op(st, "window") and st.last.args.get("op") == "fullscreen" else None
    return st.window("minimize")


_SIDES = {"يمين": "right", "اليمين": "right", "يسار": "left", "اليسار": "left", "الوسط": "center", "النص": "center", "وسط": "center", "بالوسط": "center",
          "بالنص": "center", "نص الشاشه": "center", "وسط الشاشه": "center"}


@_rule("ar", rf"(?:خل|حط|ود|انقل|حرك|جيب)(?:ي)?(?:ه|ها|يه|يها| {_AR_WIN}| (?P<w>.+?)) (?:علي |في |ل|الي )?(?P<s>{'|'.join(_SIDES)})(?: الشاشه)?")
def _ar_tile(m, st):
    side = _SIDES.get(m["s"]) or _SIDES.get("ا" + m["s"])
    ok, app = _ar_app(m["w"])
    return st.window(side, app) if ok and side and not (st.front in CANVAS and not app and not st.app) else None


@_rule("ar", rf"(?:ود|انقل|حط|حرك|خل)(?:ي)?(?:ه|ها|يه|يها| {_AR_WIN}| (?P<w>.+?)) (?:علي |لل|ل|الي )?(?:ال)?شاشه (?:الثانيه|الاخري|الكبيره)")
def _ar_display(m, st):
    ok, app = _ar_app(m["w"])
    return st.window("next_display", app) if ok else None


@_rule("ar", rf"(?:(?:{_v('فتح', 'ضيف', 'سوي')}) )?(?:ال)?تبويب جديد(?:ه)?", rf"{_v('فتح')} تبويب(?: ثاني)?")
def _ar_new_tab(m, st):
    return st.on_front("tab", act="new")


@_rule("ar", rf"{_v('سكر', 'قفل', 'غلق')} (?:هال|هذا ال|ال)تبويب(?: هذا)?")
def _ar_close_tab(m, st):
    return st.on_front("tab", act="close") if st.in_browser() or st.front in actions.TABBED else None


@_rule("ar", r"(?:رجع|رجعي|افتح|ارجع فتح)(?: لي)? التبويب (?:اللي (?:سكرته|تسكر|قفلته|سكرناه)|المسكر|المقفل|الاخير المقفل)")
def _ar_reopen(m, st):
    return st.on_front("tab", act="reopen") if st.in_browser() else None


_TO = r"(?:(?:روح|ارجع|انتقل|حول|غير|بدل|افتح|ودني)(?: لي)? )?(?:علي |الي |ل)?"


@_rule("ar", rf"{_TO}(?:ال|ل)?تبويب (?:(?P<n>التالي|الثاني اللي بعده|اللي بعده|الجاي|القادم)|(?P<p>السابق|اللي قبله|اللي قبل))")
def _ar_step_tab(m, st):
    return st.on_front("tab", act="next" if m["n"] else "previous")


@_rule("ar", rf"{_TO}(?:ال|ل)?تبويب (?:رقم )?(?P<n>[\w ]+)")
def _ar_tab_number(m, st):
    n = _ORDINAL.get(m["n"]) or _number(m["n"])
    return st.on_front("tab", act="number", n=n) if n and n <= 50 else None


@_rule("ar", r"(?:ارجع|رجع|ارجعي|رجعني)(?: (?:ورا|لورا|وراء|خلف|للخلف|(?:لل|ال)صفحه (?:السابقه|اللي قبل|اللي قبلها)))?", r"(?P<f>قدام|تقدم|روح قدام|للامام)(?: صفحه)?")
def _ar_history(m, st):
    if not (st.in_browser() or st.front == "Finder") or not (st.front or st.opened):
        return None
    return st.on_front("page", act="forward" if m.groupdict().get("f") else "back")


@_rule("ar", r"(?:حدث|حدثي|اعد تحميل|عيد تحميل|سو ريفرش|سوي ريفرش|ريفرش|رفرش)(?: ل)?(?: ?(?:ال|لل)صفحه|ها)?")
def _ar_reload(m, st):
    return st.on_front("page", act="reload") if st.in_browser() else None


_AR_DOWN = r"(?:انزل|انزلي|نزل|نزلي|تنزل|سكرول|سكرولي)"
_AR_UP = r"(?:اطلع|اطلعي|طلع|ارفع|ارفعي|سكرول)"


@_rule("ar", rf"{_AR_DOWN}(?: الصفحه| بالصفحه)?(?P<b> تحت| لتحت)?(?: (?P<a>{_AR_AMOUNT}))?(?: (?P<n>صفحه|صفحتين|نص صفحه))?",
       rf"(?P<u>{_AR_UP})(?: الصفحه| بالصفحه)?(?P<c> فوق| لفوق)?(?: (?P<a>{_AR_AMOUNT}))?(?: (?P<n>صفحه|صفحتين|نص صفحه))?")
def _ar_scroll(m, st):
    g, s = m.groupdict(), m.group(0)
    up = bool(g.get("u"))
    clear = g.get("b") or g.get("c") or g.get("n") or "الصفحه" in s
    if not clear and (up or not s.startswith(("انزل", "سكرول")) or _last_op(st, "volume", "brightness")):
        return None  # "ارفع" and "نزل" alone may be about the sound, or a download
    pages = {"صفحه": 1.0, "صفحتين": 2.0, "نص صفحه": 0.5}.get(g.get("n")) or _ar_size(g.get("a"), 0.25, 0.6, 2.0)
    return st.on_front("scroll", dir="up" if up else "down", pages=pages)


@_rule("ar", rf"(?:{_AR_DOWN}|روح|ودني) (?:لا|ل|الي )?(?:اخر|نهايه|لاخر) (?:الصفحه|شي|تحت)", rf"(?P<u>{_AR_UP}|روح|ودني|ارجع) (?:لا|ل|الي )?(?:اول|بدايه|اعلي|لاول|فوق) (?:الصفحه|شي|مره|خالص)")
def _ar_scroll_end(m, st):
    return st.on_front("scroll", dir="up" if m.groupdict().get("u") else "down", to_end=True)


@_rule("ar", rf"(?:سو زوم|زوم|قرب)(?: ان)?(?: (?P<a>{_AR_AMOUNT}))?", rf"(?P<o>زوم اوت|بعد الزوم|ابعد)(?: (?P<a>{_AR_AMOUNT}))?",
       rf"(?P<t>كبر|كبري|صغر|صغري) (?:الخط|النص|الكلام|الكتابه)(?: (?P<a>{_AR_AMOUNT}))?")
def _ar_zoom(m, st):
    g = m.groupdict()
    if g.get("t") and not (st.in_browser() and st.front):
        return None
    out = bool(g.get("o")) or (g.get("t") or "").startswith("صغر")
    return st.on_front("zoom", dir="out" if out else "in", n=round(_ar_size(g.get("a"), 1, 1, 3)))


@_rule("ar", r"(?P<e>تراجع|انسخ|الصق|احفظ|حدد)(?:ي)?(?:ه|ها| هذا| هالنص| الملف| الكل| كل شي)?", r"(?P<e>سو (?:كوبي|نسخ|بيست|لصق))")
def _ar_edit(m, st):
    e, s = m["e"], m.group(0)
    if e == "حدد" and not s.endswith(("الكل", "كل شي")):
        return None
    what = {"تراجع": "undo", "انسخ": "copy", "الصق": "paste", "احفظ": "save", "حدد": "select_all",
            "سو كوبي": "copy", "سو نسخ": "copy", "سو بيست": "paste", "سو لصق": "paste"}[e]
    return st.on_front("edit", what=what)


_AR_SOUND = r"(?:ال|هال)?صوت"
_AR_LIGHT = r"(?:ال)?(?:اضاءه|سطوع|نور)(?: الشاشه)?"
_UPS = r"(?:ارفع|ارفعي|رفع|علي|عل|عال|زود|زودي|زيدي?|كبر|كبري)"
_DOWNS = r"(?:وطي|وط|نزل|نزلي|خفض|اخفض|خفف|خففي|قصر|قصري|نقص|نقصي|هدي|قللي?|انزل)"


def _ar_by(op: str, thing: str):
    @_rule("ar", rf"(?:(?P<u>{_UPS})|(?P<d>{_DOWNS}))(?: لي)? {thing}(?: (?P<a>{_AR_AMOUNT}))?(?: (?P<x>علي|ل|الي) ?(?P<n>.+))?",
           rf"{thing} (?:(?P<u>اعلي|اكثر)|(?P<d>اقل|اوطي|اخف))(?: (?P<a>{_AR_AMOUNT}))?")
    def change(m, st):
        g = m.groupdict()
        if g.get("n"):
            n = _number(g["n"])
            return st.step(op, to=n) if n is not None and n <= 100 else None
        size = round(_ar_size(g.get("a"), 6, 12, 30))
        return st.step(op, by=size if g.get("u") else -size)

    @_rule("ar", rf"(?:(?:خل|خلي|حط|حطي|سو|سوي) )?{thing}(?: (?:علي|ل|الي))? ?(?P<n>.+)", rf"{_UPS} {thing} (?P<n>للاخر|لاخر شي|علي الاخر)",
           rf"{_DOWNS} {thing} (?P<z>للاخر|لاخر شي|علي الاخر)")
    def exact(m, st):
        g = m.groupdict()
        n = 0 if g.get("z") else 100 if g["n"] in ("للاخر", "لاخر شي", "علي الاخر") else _number(g["n"])
        return st.step(op, to=n) if n is not None and n <= 100 else None
    return change, exact


_ar_by("volume", _AR_SOUND)
_ar_by("brightness", _AR_LIGHT)


@_rule("ar", rf"(?:اكتم|اكتمي|كتم|سكت|سكتي|اقطع|طف|طفي) {_AR_SOUND}", r"(?:اكتم|اكتمه|ميوت|سو ميوت)")
def _ar_mute(m, st):
    return st.step("volume", mute=True)


@_rule("ar", rf"(?:رجع|رجعي|شغل|شغلي|افتح) {_AR_SOUND}", r"(?:الغ|الغي|فك|شيل|شل) (?:الكتم|كتم الصوت|الميوت)")
def _ar_unmute(m, st):
    return st.step("volume", mute=False)


_AR_TUNE = r"(?:(?:ال|هال|هذي ال|هذا ال)(?:اغنيه|موسيقي|فيديو|مقطع|اغاني|فلم|فيلم|مسلسل|حلقه|بودكاست|موسيقه))"


@_rule("ar", rf"(?:وقف|وقفي|توقف|اوقف|طف|طفي|سكت) (?:لي )?{_AR_TUNE}")
def _ar_pause(m, st):
    return st.step("media", act="pause")


@_rule("ar", rf"(?:كمل|كملي|شغل|شغلي) (?:لي )?{_AR_TUNE}")
def _ar_play(m, st):
    return st.step("media", act="play") if not st.opened else None


@_rule("ar", rf"(?:(?:شغل|حط|روح)(?: لي)? )?(?:علي |ل)?{_AR_TUNE} (?:(?P<n>التاليه|التالي|الجايه|الجاي|اللي بعدها|اللي بعده)|(?P<p>السابقه|السابق|اللي قبلها|اللي قبله|اللي قبل))",
       r"(?:غير|بدل|تخط|تخطي|طوف) (?P<n>الاغنيه|هالاغنيه|المقطع)")
def _ar_skip(m, st):
    return st.step("media", act="next" if m["n"] else "previous") if not st.opened else None


@_rule("ar", r"(?:صور|صوري)(?: لي)? (?:ال|هال)شاشه", r"(?:(?:خذ|خذي|سو|سوي|اخذ|تاخذ)(?: لي)? )?(?:سكرينشوت|لقطه شاشه|لقطه للشاشه|صوره للشاشه)")
def _ar_shot(m, st):
    return st.step("screenshot")


@_rule("ar", rf"{_v('قفل')} (?:الشاشه|شاشه الماك|شاشتي)")
def _ar_lock(m, st):
    return st.step("lock")


@_rule("ar", r"(?:(?:شغل|شغلي|فعل|حط|خل|حول|غير)(?: لي| علي| ل| الي)? )?(?:ال|لل)?وضع (?:ال)?(?:(?P<d>داكن|ليلي|مظلم|غامق|اسود)|(?P<l>فاتح|نهاري|ابيض))",
       r"(?:طف|طفي|سكر|الغ|الغي|وقف) الوضع (?:(?P<l>الداكن|الليلي|المظلم)|(?P<d>الفاتح|النهاري))", r"(?:شغل |حط )?(?:ال)?(?P<d>دارك مود)", r"(?:شغل |حط )?(?:ال)?(?P<l>لايت مود)")
def _ar_look(m, st):
    return st.step("appearance", mode="dark" if m.groupdict().get("d") else "light")


@_rule("ar", r"(?P<s>مره ثانيه|مره اخري|كمان مره|كمان|بعد مره|عيدها|اعدها|سوها مره ثانيه|نفس الشي|زياده|اكثر|زود)", r"(?P<l>كمان شوي|شوي كمان|زياده شوي|شوي زياده|اكثر شوي|شوي اكثر|زود شوي|زوده شوي)", r"(?P<m>اقل شوي|شوي اقل|اقل|نقص شوي|خفف شوي)")
def _ar_repeat(m, st):
    g = m.groupdict()
    return _again(st, 1 if g.get("s") else 0.5 if g.get("l") else -0.5)


@_rule("ar", rf"{_v('فتح')} (?P<n>.+)", r"(?P<r>شغل|شغلي|تشغل|تشغلي|تشغلين)(?: لي)? (?P<n>.+)", r"(?P<s>وريني|ورني|طلع لي|جيب لي|جب لي) (?P<n>.+)",
       r"(?P<g>روح|روحي|ودني|وديني|ارجع|رجعني|(?:ارجعي|رجعيني|رجعي)(?= ل| علي )|انتقل|انتقلي|حول|حولي|ادخل|ادخلي|خش)(?: لي)? (?:علي |الي |ل)?(?P<n>.+)")
def _ar_open(m, st):
    g, n = m.groupdict(), m["n"]
    verb = "run" if g.get("r") else "show" if g.get("s") else "open"
    if g.get("g") and n.startswith("ل") and _target(n)[0] is None:
        n = "ا" + n  # لليوتيوب -> اليوتيوب
    return _open(st, n, verb, verb == "open" and not g.get("g"))


@_rule("ar", rf"(?:{_v('بحث')}|دور|دوري)(?: لي)? (?:في |ب|علي )?(?P<w>قوقل|جوجل|غوغل|اليوتيوب|يوتيوب) (?:عن |علي )(?P<q>.+)", r"(?:ابحث|دور|دوري)(?: لي)? (?:عن |علي )(?P<q>.+) (?:في |ب|علي )(?P<w>قوقل|جوجل|غوغل|اليوتيوب|يوتيوب)")
def _ar_search(m, st):
    return _search(st, "YouTube" if "يوتيوب" in m["w"] else "Google", m["q"])


@_rule("ar", rf"(?:{_v('سكر', 'قفل', 'غلق')}|(?:اطلع|اخرج) من) ?(?P<n>.+)")
def _ar_quit(m, st):
    n = m["n"]
    if re.fullmatch(_AR_WIN, n):
        return st.window("close")
    if n in ("ه", "ها", "هذا", "هذي", "ه هذا", "ها هذي"):       # as careful as "close it": never the browser with all its tabs
        if app := _just_opened(st):
            return st.window("close", app)
        if _tab_just_made(st):
            return st.on_front("tab", act="close")
        return st.window("close") if st.app or st.front not in actions.BROWSERS | {""} else None
    if n in ("التطبيق", "البرنامج", "هالتطبيق", "هالبرنامج"):
        return st.step("quit", **({"app": st.app} if st.app else {}))
    said = re.sub(r"^(?:ال)?(?:تبويب|صفحه) ", "", n)
    if said == n and (app := _app(n)):
        return st.step("quit", app=app)
    site = _site(said, said != n)
    return st.step("site_tab", act="close", name=site) if site and said != n else _app_or_tab(n, site, st)


@_rule("ar", r"(?:روحي?|ارجعي?|وديني|بدلي?|انتقلي?)(?: لي)? (?:لل?|الي |علي )(?:ال)?(?:تبويب|صفحه) (?P<n>.+)")
def _ar_site_tab(m, st):
    name = _site(m["n"], True)
    return st.step("site_tab", act="show", name=name) if name else None


# more everyday ways to say the same
@_rule("ar", r"(?:طفي?|فكيني من|فكني من|خلصت من|انتهيت من|تسكرين|تقفلين|تطفين)(?: لي)? (?P<n>.+)")
def _ar_done_with(m, st):
    app = _app(m["n"])
    return st.step("quit", app=app) if app else None


@_rule("ar", r"(?:كتمي?|اقطعي?) الصوت", r"الصوت كتم")
def _ar_hush(m, st):
    return st.step("volume", mute=True)


@_rule("ar", rf"كبريها {_AR_FULL}")
def _ar_big(m, st):
    return st.window("fullscreen")


@_rule("ar", r"(?P<d>كبر|صغر)ي? الصفحه")
def _ar_page_size(m, st):
    return st.on_front("zoom", dir="in" if m["d"] == "كبر" else "out", n=1) if st.in_browser() else None


@_rule("ar", r"(?:جيبي?|طلعي?|جهزي?|ابدي)(?: لي)? (?P<n>.+)")
def _ar_get(m, st):
    app = _app(m["n"])
    return _open(st, app) if app else None


@_rule("ar", r"(?:ارجعي?|رجعي|رجعيني|روحي) لل?(?:ال)?تبويب (?:السابق|اللي قبله?|الاول اللي قبل)")
def _ar_tab_back(m, st):
    return st.on_front("tab", act="previous")


@_rule("ar", rf"(?:رجع|رجعي|ارجعي?)(?: لي)?(?: ل| الي| علي)? ?(?:{_AR_TUNE}|لاغنيه|للاغنيه) (?:السابقه|السابق|اللي قبلها|اللي قبله|اللي قبل|اللي راحت)")
def _ar_song_back(m, st):
    return st.step("media", act="previous") if not st.opened else None


@_rule("ar", r"صغري? (?P<n>.+)", r"نزلي? (?P<n>.+) (?:للدوك|في الدوك|بالدوك)")
def _ar_small_app(m, st):
    app = _app(m["n"])
    return st.window("minimize", app) if app else None


@_rule("ar", r"(?:ما|مو) (?:عاد )?(?:ابي|ابغي|احتاج|محتاجه?) (?P<n>.+?)(?: خلاص| بعد)?")
def _ar_not_needed(m, st):
    app = _app(m["n"]) if "عاد" in m.group(0) or m.group(0).endswith("خلاص") else None     # "ما أبي سبوتيفاي" alone may be an answer to her
    return st.step("quit", app=app) if app else None


@_rule("en", r"i (?:don'?t|do not) need (?P<n>.+?) any ?more", r"i no longer need (?P<n>.+)")
def _not_needed(m, st):
    app = _app(m["n"])
    return st.step("quit", app=app) if app else None


@_rule("en", r"(?:go|switch|move|jump|take me)(?: over)? to (?:the |my )?(?:very )?last (?:browser )?tab")
def _last_tab(m, st):
    return st.on_front("tab", act="last")


@_rule("en", r"play the (?:one|song|track) before(?: (?:this|that|it))?")
def _one_before(m, st):
    return st.step("media", act="previous") if st.front in actions.PLAYERS or _last_op(st, "media") else None


@_rule("ar", r"(?:شغل|حط|جيب)ي? (?:(?P<n>اللي بعده?ا?)|(?P<p>اللي قبله?ا?))")
def _ar_the_next(m, st):
    return st.step("media", act="next" if m["n"] else "previous") if st.front in actions.PLAYERS or _last_op(st, "media") else None


@_rule("ar", r"(?:ال)?صوت (?:مره |واجد |كثير )?(?:(?P<hi>عالي|مرتفع)|واطي|منخفض)(?: (?:مره|واجد|كثير))?(?: (?:وطيه|وطي|قصريه|نزليه|خففيه|عليه|ارفعيه|زيديه))")
def _ar_too_loud(m, st):
    down = re.search(r"وطيه|وطي$|قصريه|نزليه|خففيه", m.group(0))
    return st.step("volume", by=-12 if down else 12) if bool(down) == bool(m["hi"]) else None


@_rule("ar", r"انسخي? (?:اللي|الي|الكلام اللي|النص اللي) (?:حددته|محدد|ظللته|معلم عليه|علمته)")
def _ar_copy_marked(m, st):
    return st.on_front("edit", what="copy")


@_rule("ar", r"سوي? (?:(?P<c>نسخ|كوبي)|(?P<p>لصق|بيست))")
def _ar_do_copy(m, st):
    return st.on_front("edit", what="copy" if m["c"] else "paste")


@_rule("en", r"keep (?:it |on )?playing")
def _keep_playing(m, st):
    return st.step("media", act="play") if st.front in actions.PLAYERS or _last_op(st, "media") else None


@_rule("ar", r"(?:خف|خفي|اخف|اخفي)(?:ه|ها| (?P<n>.+))")
def _ar_hide(m, st):
    ok, app = _ar_app(m["n"])
    app = app or st.app or not m["n"] and _just_opened(st)
    return st.step("hide", **({"app": app} if app else {})) if ok else None


# ---- more words for what she can do ----
_PLAYS = r"(?:the |this |that |my )?(?:video|movie|song|film|episode|show|track|clip|podcast)"
_AR_PLAYS = r"(?:(?:ال|هال|هذا ال|هذي ال)(?:فيديو|مقطع|فلم|فيلم|اغنيه|حلقه|مسلسل|بودكاست))"


def _it_plays(st) -> bool:
    """"It" is what plays: something sounds, or she has just started it."""
    return st.sound or st.front in actions.PLAYERS - actions.BROWSERS or _last_op(st, "video", "song", "player", "media")


def _seconds_at(m) -> int | None:
    """"minute 12", "12:30", "1:02:03" -> where that is, in seconds."""
    g = m.groupdict()
    if c := g.get("c") or (g["n"] if ":" in (g.get("n") or "") else ""):
        out = 0
        for x in c.split(":"):
            out = out * 60 + int(x)
        return out
    n = _number(g.get("n") or "") if g.get("n") not in _LEVEL else None
    return n * 60 if n is not None and n <= 300 else None


@_rule("en", rf"(?:go|jump|skip|seek|move|fast forward|take me)(?: (?:it|{_PLAYS}))?(?: back| ahead| forward)? to (?:the )?(?:minute (?P<n>\d{{1,3}}:\d\d|[\w-]+(?: \w+)?)|(?P<c>\d{{1,2}}:\d\d(?::\d\d)?)(?P<t>{_THING}))(?:{_THING})", r"(?P<j>jump|skip|seek) (?:back |ahead |forward )?to (?P<c>\d{1,2}:\d\d(?::\d\d)?)")
@_rule("ar", r"(?:روحي?|قدمي?|قدميه|قدميها|حطيه|حطيها|ارجعي?|رجعي?|رجعيه|رجعيها|انتقلي?|نطي?)(?: ال(?:فيديو|مقطع|فلم|فيلم|حلقه))? (?:لل|علي ال|الي ال|عند ال)دقيقه (?P<n>\d{1,3}:\d\d|\w+(?: \w+)?)")
def _to_minute(m, st):
    g, at = m.groupdict(), _seconds_at(m)
    if at is None or st.opened or g.get("c") and not (g.get("t") or g.get("j")):
        return None                                      # "go to 12:30" may be a time in the calendar
    return st.step("player", act="seek_to", value=at)


@_rule("en", rf"(?P<v>start|play|watch|run|begin|restart|put|take|go)(?: (?:(?P<it>it)|{_PLAYS}))(?: back)?(?: again| over)? (?:from|at|to) the (?:very )?(?:beginning|start)", rf"(?P<v>go|jump|skip|rewind)(?: back)? to the (?:very )?(?:beginning|start) of {_PLAYS}", rf"(?P<v>restart|rewind) {_PLAYS}(?: to the (?:beginning|start))?",
       rf"(?P<v>start) {_PLAYS} over")
@_rule("ar", rf"(?P<v>شغلي?|ابدي?|عيدي?|اعيدي?|رجعي?|ارجعي?)(?:(?P<it>ه|ها)| {_AR_PLAYS}) (?:من |لل?)(?:ال)?(?:بدايه|اول|بدايته|بدايتها|اوله|اولها)")
def _from_the_start(m, st):
    g = m.groupdict()
    if st.opened or g.get("it") and not _it_plays(st) or m[0] in ("restart the show", "restart show"):
        return None
    back = st.step("player", act="seek_to", value=0)
    return [back, st.step("player", act="play")] if re.match(r"start|play|watch|run|begin|restart|شغل|ابد|عيد|اعيد", g["v"]) else back


_BIT = r"(?: (?:just )?(?P<a>a (?:little bit|tiny bit|little|bit|lot)|slightly|much))?"


@_rule("en", rf"(?:make|play|run|put) (?:(?P<it>it)|{_PLAYS}){_BIT} (?P<d>faster|slower|quicker)", rf"(?P<d>speed|slow) (?:up|down) {_PLAYS}{_BIT}", rf"(?P<d>speed|slow) {_PLAYS} (?:up|down){_BIT}")
@_rule("ar", rf"(?:خلي?) {_AR_PLAYS} (?P<d>اسرع|ابطا|ابطي)(?: (?P<a>شوي|كثير|بكثير))?", rf"(?P<d>سرعي?|بطيي?|بطي) {_AR_PLAYS}(?: (?P<a>شوي|كثير))?")
def _faster(m, st):
    g = m.groupdict()
    if st.opened or g.get("it") and not _it_plays(st):
        return None                                      # "make it faster" is about her work
    by = 0.5 if (g["a"] or "") in ("a lot", "much", "كثير", "بكثير") else 0.25
    return st.step("player", act="speed_by", value=by if g["d"] in ("faster", "quicker", "speed", "اسرع", "سرع", "سرعي") else -by)


def _is_song(said: str) -> dict:
    return {"song": True} if re.search(r"song|track|music|playlist|album|اغني|اغاني|قايم|موسيقي|بلاي", said) else {}


@_rule("en", rf"how (?:much(?: time| longer)?|long|many minutes) (?:is |are )?(?:still )?left (?:of|in|on) {_PLAYS}", rf"how much of {_PLAYS} is (?:still )?left", rf"how much longer (?:is|does) {_PLAYS}(?: (?:go(?:ing)?(?: on| for)?|run|last))?")
@_rule("ar", rf"كم (?:دقيقه )?(?:باقي|بقي) (?:من |في |ب|لل?|علي (?:نهايه |اخر ))(?:ال|هال|هذا ال|هذي ال)?(?:فيديو|مقطع|فلم|فيلم|اغنيه|حلقه|بودكاست)", rf"كم (?:دقيقه )?باقي (?:و|لين |علي ما |عشان )(?:يخلص|تخلص|ينتهي|تنتهي) {_AR_PLAYS}")
def _how_much_left(m, st):
    return st.step("tell", what="left", **_is_song(m[0])) if not st.opened else None


# Only while something plays: "shuffle" is also what one does with cards, and "repeat this" is about her words.
@_rule("en", rf"(?:repeat|loop) {_PLAYS}", rf"(?:put|play|keep) {_PLAYS} on (?:repeat|loop)", r"(?:turn|switch) (?:on repeat|repeat on)", rf"(?P<no>stop repeating|stop looping)(?: {_PLAYS})?", rf"(?P<no2>(?:turn|switch) (?:off repeat|repeat off)|(?:do not|don't) repeat {_PLAYS}(?: anymore)?)")
@_rule("ar", rf"(?:كرر|كرري) {_AR_PLAYS}|(?:شغل|شغلي) (?:ال)?تكرار", r"(?P<no>(?:وقف|وقفي|طف|طفي|الغ|الغي) (?:ال)?(?:تكرار|اعاده))")
def _over_and_over(m, st):
    g = m.groupdict()
    return st.step("player", act="repeat", value=not (g.get("no") or g.get("no2")), **_is_song(m[0])) if not st.opened and _it_plays(st) else None


@_rule("en", r"shuffle(?: (?:my |the |this |these )?(?:songs?|music|playlist|album|queue|tracks))?", r"(?:turn|switch) (?:on shuffle|shuffle on)|shuffle on", r"(?P<no>(?:turn|switch) (?:off shuffle|shuffle off)|shuffle off|(?:stop|no more) (?:shuffling|shuffle)(?: (?:my |the |this )?(?:songs?|music|playlist|album))?)")
@_rule("ar", r"(?:شغل|شغلي|حط|حطي) (?:ال)?(?:شفل|عشوايي|تشغيل العشوايي|وضع العشوايي)|(?:شغل|شغلي) (?:الاغاني|القايمه|البلاي ?ليست) (?:عشوايي|بشكل عشوايي|شفل)|(?:خربط|خربطي|لخبط|لخبطي) (?:الاغاني|القايمه)", r"(?P<no>(?:طف|طفي|وقف|وقفي|شيل|شيلي) (?:ال)?(?:شفل|عشوايي|تشغيل العشوايي|وضع العشوايي))")
def _mixed(m, st):
    return st.step("player", act="shuffle", value=not m.groupdict().get("no"), song=True) if not st.opened and (st.sound or st.front in ("Spotify", "Music")) else None


@_rule("en", r"(?:what are|show me|tell me|list|read(?: me)?|read out) (?:all )?(?:of )?my (?:reminders|(?P<k>alarms))", r"(?:what|which) (?:reminders|(?P<k>alarms)) (?:do i have|have i (?:got|set)|are (?:set|on))(?: set)?", r"do i have any (?:reminders|(?P<k>alarms))(?: set)?")
@_rule("ar", r"(?:(?:وش|ايش)(?: هي)?|وريني|ورني|قولي? لي|اقري?(?: لي)?|عطيني) (?:تذكيراتي|(?P<k>منبهاتي)|(?:ال)?تذكيرات(?: اللي)? عندي)", r"(?:وش )?عندي (?:تذكيرات|(?P<k>منبهات))")
def _my_reminders(m, st):
    return st.step("tell", what="reminders", **({"kind": "alarm"} if m["k"] else {})) if not st.opened else None


@_rule("en", r"(?:cancel|delete|remove|drop|forget|turn off) (?:my |the |that |this )(?:reminder|(?P<k>alarm))(?: (?:to|about|for|at) (?P<w>.+))?")
@_rule("ar", r"(?:الغي?|شيلي?|كنسلي?|احذفي?|طفي?) (?:ال)?(?:تذكير|(?P<k>منبه))ي?(?: (?:حق|عن|اللي عن|ان|حق الساعه|الساعه) (?P<w>.+))?")
def _reminder_gone(m, st):
    w = m["w"] or ""
    if st.opened or re.search(r"\b(?:all|every|both|app|app's|and|or|if|when|until|sound)\b|(?:^|\s)كل", w):
        return None
    return st.step("tell", what="reminder_off", **({"kind": "alarm"} if m["k"] else {}), **({"about": w} if w else {}))


@_rule("en", r"(?:when(?:'s| is)|what time is|what(?:'s| is)) my next (?:meeting|appointment|event)", r"what(?:'s| is) next (?:on|in) my (?:calendar|schedule)")
@_rule("ar", r"(?:متي|الساعه كم) (?:اجتماعي|موعدي)(?: (?:الجاي|القادم))?|وش (?:اجتماعي|موعدي) (?:الجاي|القادم)")
def _next_meeting(m, st):
    return st.step("tell", what="next_event") if not st.opened else None


@_rule("en", r"what(?:'s| is) (?:being )?download(?:ing|ed)(?: right now)?", r"is (?:anything|something) (?:still )?downloading(?: right now)?", r"is my download (?:finished|done|ready|complete)(?: yet)?", r"how(?:'s| is| far is) my download(?: (?:going|doing))?")
@_rule("ar", r"وش (?:قاعد |جالس )?(?:يتحمل|يتنزل|ينزل)", r"(?:هل )?(?:خلص|انتهي|اكتمل) (?:التحميل|التنزيل)|(?:التحميل|التنزيل) خلص|كم باقي (?:علي |في )?(?:التحميل|التنزيل)")
def _downloading(m, st):
    return st.step("tell", what="downloads") if not st.opened else None


@_rule("en", r"(?:cancel|stop|abort) (?:my |the |this |that )?download")
@_rule("ar", r"(?:الغي?|وقفي?|كنسلي?) (?:ال|هال)?(?:تحميل|تنزيل)")
def _download_gone(m, st):
    return st.step("tell", what="download_off") if not st.opened else None


@_rule("en", r"open (?:my |the )(?:last|latest|newest|most recent) download(?:ed file)?", r"open (?:the (?:file|thing) i|what i) just downloaded")
@_rule("ar", r"افتحي?(?: لي)? اخر (?:تحميل|تنزيل|ملف (?:حملته|نزلته))")
def _newest_download(m, st):
    return st.step("tell", what="last_download") if not st.opened else None


@_rule("en", r"(?:what|which) (?:wifi|wi-fi|wi fi)(?: network)? (?:am i|are we|is (?:this|my|the) (?:mac|computer|laptop)) (?:on|connected to|using)", rf"what(?:'s| is) the name of {_WIFI}(?: network)?", rf"what(?:'s| is) {_WIFI}(?: network)? (?:name|called)")
@_rule("ar", r"(?:وش|ايش) اسم (?:ال)?(?:واي ?فاي|شبكه)(?: (?:حقي|حقتي|اللي (?:انا )?(?:عليها?|شابك عليها?)))?", r"(?:علي )?(?:اي|وش) (?:واي ?فاي|شبكه) (?:انا )?(?:شابك|شابك عليها?|عليها|متصل)")
def _which_wifi(m, st):
    return st.step("tell", what="network") if not st.opened else None


@_rule("en", r"(?:what(?:'s| is)|tell me|show me|give me) (?:(?:my|this mac's|my mac's|my computer's) (?:local |private )?|(?:the |my )?local )ip(?: address)?", r"(?:what(?:'s| is)) the ip(?: address)? of (?:this|my) (?:mac|computer|laptop)")
@_rule("ar", r"(?:وش|ايش|كم|عطيني|قولي? لي)(?: هو)? (?:عنوان )?(?:ال)? ?(?:اي ?بي|ip)(?: ادرس)? (?:حقي|حق (?:الماك|الجهاز|جهازي|اللابتوب)|عندي)")
def _my_ip(m, st):
    return st.step("tell", what="ip") if not st.opened else None


@_rule("en", r"(?:am i|are we) (?:online|connected to the internet)(?: right now)?", r"do (?:i|we) have (?:an )?internet(?: connection)?(?: right now)?", r"is (?:the|my) internet (?:connection )?(?:working|up|on|connected)(?: right now)?")
@_rule("ar", r"هل (?:انا )?(?:متصل|شابك) (?:بالنت|بالانترنت|علي النت|علي الانترنت)", r"(?:هل )?(?:النت|الانترنت) شغال", r"(?:هل )?فيه (?:نت|انترنت)|هل عندي (?:نت|انترنت)")
def _online(m, st):
    return st.step("tell", what="online") if not st.opened else None


@_rule("en", r"(?:show(?: me)?|open(?: up)?|let me see|pull up|bring up) (?:my |the )(?:newest|latest|last|most recent) (?:screenshot|screen shot)(?: (?:i|you) (?:just )?(?:took|made))?")
@_rule("ar", r"(?:ور|افتح|طلع|اعرض)(?:ي|يني|ني)?(?: لي)? (?:اخر (?:لقطه(?: شاشه)?|سكرينشوت|صوره شاشه)|السكرينشوت الاخيره?|اللقطه الاخيره)(?: (?:اخذتها|اخذتيها|صورتها|سويتها))?")
def _newest_shot(m, st):
    return st.step("tell", what="last_shot") if not st.opened else None


@_rule("en", r"how long has (?:the|my|this) (?:mac|macbook|computer|laptop) been (?:on|running|up|awake)")
@_rule("ar", r"(?:من متي|كم صار له|كم له) (?:ال)?(?:ماك|جهاز|لابتوب|كمبيوتر) شغال")
def _how_long_on(m, st):
    return st.step("tell", what="uptime") if not st.opened else None


_ALSO_A_WORD = NEEDS_APP_WORD | ASKS_FOR_CONTENT | {"Music", "Podcasts", "Books", "Chess", "Passwords", "Shortcuts", "Pages", "Numbers", "Signal", "Sketch", "Cursor", "Zoom", "Arc", "Microsoft Edge", "Microsoft Word", "Microsoft Teams",
                                                    "Notion", "Unity", "Warp", "Steam", "Opera", "Slack", "Blender", "Docker", "Microsoft Outlook"}


def _this_app(name: str) -> tuple[str, bool]:
    """(the app that is called exactly so, whether the word app was said too). "" when it is none: for a question nothing is guessed."""
    bare = re.sub(r"^(?:the |my |ال)?(?:app |application |تطبيق |برنامج )|^(?:the|my) | (?:app|application|program)$", "", name.strip())
    t = actions._apps().get(actions._squash(bare))
    return (t.name if t and t.kind == "app" else ""), bare != re.sub(r"^(?:the|my) ", "", name.strip())


@_rule("en", r"is (?P<n>.+?) (?:still )?(?:open|running)(?: right now)?")
@_rule("ar", r"(?:هل )?(?P<n>\S+(?: \S+)?) (?:للحين )?(?:مفتوحه?|شغال)")
def _is_it_open(m, st):
    app, sure = _this_app(m["n"])
    app = app or actions.KNOWN.get(actions._squash(m["n"]), "")         # a real app that is not on this Mac: it surely isn't open
    return st.step("tell", what="open_now", name=app) if app and not st.opened and (sure or app not in _ALSO_A_WORD - {"Calculator", "Notes", "Activity Monitor", "Microsoft Word", "Blender"}) else None


@_rule("en", r"(?:what|which) (?:apps|programs|(?P<w>windows)) (?:are|do i have) (?:still )?(?:open|running)(?: right now)?", r"how many (?P<w>windows) (?:are|do i have) open")
@_rule("ar", r"(?:وش|ايش|اي) (?:التطبيقات|البرامج|(?P<w>النوافذ|الشبابيك)) (?:المفتوحه|الشغاله|اللي مفتوحه|اللي شغاله|مفتوحه)")
def _what_is_open(m, st):
    return st.step("tell", what="open_now", **({"windows": True} if m["w"] else {})) if not st.opened else None


@_rule("en", r"(?:do i have|have i got) (?P<n>.+?)(?P<i> installed)?(?P<i2> on (?:my|this|the) (?:mac|macbook|computer|laptop))?", r"is (?P<n>.+?) (?P<i>installed)(?P<i2> on (?:my|this|the) (?:mac|macbook|computer|laptop))?")
@_rule("ar", r"(?:هل )?عندي (?P<n>(?:تطبيق |برنامج )?\S+(?: \S+)?)(?P<i> (?:مثبت|علي الماك|بالماك|علي الجهاز))?(?P<i2>)", r"(?:هل )?(?P<n>\S+(?: \S+)?) (?P<i>مثبت|منزل)(?P<i2> عندي)?")
def _do_i_have(m, st):
    if st.ar and not m[0].startswith("هل ") and not m["i"]:
        return None                                      # "عندي واتساب" is no question
    app, sure = _this_app(m["n"])
    app = app or actions.KNOWN.get(actions._squash(re.sub(r"^(?:the |my )|^(?:تطبيق|برنامج) | (?:app|application)$", "", m["n"])), "")
    return st.step("tell", what="have", name=app) if app and not st.opened and (sure or m["i"] or m["i2"] or app not in _ALSO_A_WORD) else None


_THIS_PAGE = r"(?:this|the) (?:page|site|website|web page|tab|video|article)"


@_rule("en", rf"copy (?:me )?(?:the |this )?(?:link|url|address) (?:of|to|for) {_THIS_PAGE}", r"copy (?:the |this )?(?:page|video|site|tab)(?:'s)? (?:link|url|address)", r"copy the url", rf"(?P<say>what(?:'s| is)) the (?:link|url|address|web address) (?:of|for) {_THIS_PAGE}", r"(?P<say>what(?:'s| is)) the url")
@_rule("ar", r"انسخي?(?: لي)? (?:رابط|لينك|عنوان) (?:هال|هذي ال|هذا ال|ال)(?:صفحه|موقع|فيديو|مقطع|مقال)", r"(?P<say>وش|ايش) (?:رابط|عنوان) (?:هال|هذي ال|هذا ال|ال)(?:صفحه|موقع)")
def _page_link(m, st):
    return st.step("tell", what="page_link", **({} if m.groupdict().get("say") else {"copy": True})) if st.front in actions.CHROMIUM | {"Safari"} and not st.opened else None


@_rule("en", r"copy (?:me )?(?:the )?link", rf"(?P<say>read)(?: me)?(?: out)? (?:(?:the |this )?(?:(?:page|site)(?:'s)? )?(?:link|url|web address)|(?:the |this )?(?:page|site)(?:'s)? address|the address (?:of|for) {_THIS_PAGE})(?: out)?(?: loud)?")
@_rule("ar", r"انسخي?(?: لي)? (?:الرابط|اللينك)", r"(?P<say>اقر(?:ي|اي|ا)?)(?: لي)? (?:الرابط|اللينك|(?:رابط|لينك|عنوان) (?:هال|هذي ال|هذا ال|ال)(?:صفحه|موقع))")
def _the_link(m, st):
    """No page is named, so she says which link she copied: it could have been one in a message."""
    return st.step("tell", what="page_link", **({} if m.groupdict().get("say") else {"copy": True, "bare": True})) if st.front in actions.CHROMIUM | {"Safari"} and not st.opened else None


@_rule("en", r"(?:clear|empty|wipe|erase)(?: out)? (?:my |the )?clipboard", r"(?:clear|erase|delete|remove|wipe) (?:what's|what is|everything|whatever's|whatever is) (?:on|in) (?:my |the )?clipboard")
@_rule("ar", r"(?:امسح|فض|فرغ|نظف)ي? (?:لي )?(?:ال)?(?:حافظه|كليب ?بورد)", r"(?:امسح|شيل|احذف)ي? (?:اللي|كل شي) (?:في |ب)(?:ال)?(?:حافظه|كليب ?بورد)")
def _clear_clipboard(m, st):
    return st.step("tell", what="clipboard_off") if not st.opened else None


@_rule("en", r"(?:run|start|use|launch) (?:my |the )?shortcut (?:called |named )?(?P<n>.+)", r"run (?:my |the )(?P<n>.+?) shortcut")
@_rule("ar", r"(?:شغلي?|سوي?) (?:ال)?اختصار (?P<n>.+)")
def _his_shortcut(m, st):
    n = m["n"]
    return st.step("tell", what="shortcut", name=n) if not st.opened and len(n.split()) <= 5 and not re.search(r"\b(?:keyboard|for|with|to|on|if|when|and)\b", n) else None


_NOBODY = r"(?:it|he|she|that|this|there|here|who|what|today|tomorrow|god|let)"


@_rule("en", rf"what(?:'s| is) (?P<n>(?!{_NOBODY}\b)[a-z]+(?: [a-z]+)?)'s? (?:phone |mobile |cell )?number", rf"what(?:'s| is) the (?:phone|mobile|cell) number (?:of|for) (?P<n>(?!{_NOBODY}\b|my\b|the\b|a\b|this\b)[a-z]+(?: [a-z]+)?)")
@_rule("ar", r"(?:وش|ايش|كم|عطيني|قولي? لي) رقم (?:جوال|تلفون|هاتف) (?P<n>(?!ال)\S+(?: \S+)?)")
def _whose_number(m, st):
    return st.step("tell", what="number_of", who=m["n"]) if not st.opened else None


@_rule("en", r"(?:what|which) routines (?:do i have|have i taught you|do you know)|(?:show me|list|what are) my routines|(?P<w>what are you (?:watching|looking out) for(?: for me)?)")
@_rule("ar", r"(?:وش|ايش|وريني)(?: هي)? روتيناتي|وش الروتينات اللي عندي|(?P<w>وش (?:تراقبين|قاعده تراقبين)(?: لي)?)")
def _her_lists(m, st):
    return st.step("tell", what="list_of", of="watches" if m["w"] else "routines") if not st.opened else None


@_rule("en", r"(?:what|which) (?:background )?jobs (?:are|do you have) (?:still )?(?:running|going|open)(?: right now)?|(?:show me|list) (?:your|the) (?:running |background )jobs")
@_rule("ar", r"(?:وش|ايش) (?:المهام|الشغلات) (?:الشغاله|اللي شغاله|اللي تشتغل)(?: الحين| بالخلفيه)?|(?:وش|ايش) (?:اللي )?شغال (?:بالخلفيه|في الخلفيه)")
def _her_work(m, st):
    return st.step("tell", what="list_of", of="jobs") if not st.opened else None


# ---- the whole sentence ----
_rule("en", r"(?:click|press|tap)(?: on)?(?: the)? (?P<n>.+?)(?: (?:button|link|checkbox|switch|icon|tab))?", r"(?:hit|push)(?: the)? (?P<n>.+?) button")(_touch)
_rule("ar", r"(?:اضغطي|اضغط|دوسي|دوس|كبسي|انقري|انقر)(?: (?:علي|ع))?(?: (?:زر|كلمه|رابط))? (?P<n>.+)")(_touch)
_rule("en", r"(?:where(?: is|'s| s)|show me|find|point (?:to|at)|highlight)(?: the| me the)? (?P<n>.+?) (?:button|link|checkbox|icon)", r"point (?:to|at)(?: the)? (?P<n>.+)")(_where)
_rule("ar", r"(?:وين|فين|وريني|ورني)(?: مكان)? (?:زر|رابط|ايقونه) (?P<n>.+)")(_where)


def _one(clause: str, st: _State, first: bool) -> list[Step] | None:
    st.perhaps = None
    for rx, fn in _RULES["ar" if re.search(r"[\u0621-\u064a]", clause) else "en"]:
        if (m := rx.fullmatch(clause)) and (got := fn(m, st)):
            return got if isinstance(got, list) else [got]
    if not first and st.last and st.last.op == "quit" and st.last.args.get("app") and clause not in _POINTERS and (app := _app(clause)):
        return [st.step("quit", app=app)]                # "close Discord and Spotify"
    if not first and st.opened:  # "open Safari and Spotify"
        t, sure = _target(clause)
        if t and t.kind != "folder" and (sure or t.name not in NEEDS_APP_WORD) and (s := _open(st, clause)):
            return [s]
    return [st.perhaps] if st.perhaps else None


_AGAIN = re.compile(r"(?i)\b(?:reopen|open it again|open it back up|restart it|relaunch it)\b|و ?(?:ارجعي? )?افتحي?ه")


def _whole(text: str, ctx) -> list[Step] | None:
    if len(text) > 70 or not _AGAIN.search(text):
        return None
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    said = " ".join(re.sub(r"[,،.!?؟]", " ", norm(text)).split())
    said = re.sub(r"^(?:(?:ok|okay|now|please|orbit|hey|طيب|يلا|الحين|اوربت) )+|(?: (?:please|now|الحين))+$", "", said)
    for rx, fn in _RULES["ar" if arabic else "en"]:
        if fn in (_restart_app, _ar_restart_app) and (m := rx.fullmatch(said)) and (s := fn(m, _State("ar" if arabic else "en", ctx or {}))):
            return [s]
    return None


_DONE_WITH = re.compile(r"(?:i am|i'?m|we'?re) (?:all )?(?:done|finished) with (?P<n>.+)|i (?:hate|don'?t like|do not like|don'?t want|do not want) (?:this|that|the) (?:song|track|one|music)")
_SAME_AGAIN = re.compile(r"(?:just |so |then |please )*(?:close|quit|kill|exit|shut|get rid of|skip|change|swap|next)(?: (?:it|this|that|the)(?: (?:song|track|one|app|down))?)?(?: please| now| for me)*")


def _once(clauses: list[str]) -> list[str]:
    """"Close, close Notes" is said twice and meant once. Only for opening and closing: "scroll down, scroll down" is meant twice."""
    out: list[str] = []
    if len(clauses) >= 2 and (_DONE_WITH.fullmatch(clauses[0]) and _SAME_AGAIN.fullmatch(clauses[1])
                              or (m := re.match(r"(close|quit|skip|hide|minimize) .", clauses[0])) and re.fullmatch(m[1] + r" (?:it|this|that)", clauses[1])):
        return clauses[:1] + _once(clauses[2:])         # "I'm done with Discord, close it" is one wish: the second would close the window behind it
    for i, c in enumerate(clauses):
        if re.match(r"(?:open|close|quit|افتح|افتحي|سكر|سكري|قفل|قفلي)\b", c):
            if c in out or " " not in c and i + 1 < len(clauses) and clauses[i + 1].startswith(c + " "):
                continue
        out.append(c)
    return out


_SIDE = r"(?:on |to |at )?(?:the |my )?(left|right)(?: (?:hand )?(?:side|half))?"
_PUT = r"(?:put|place|open|have|show|snap|tile|set|arrange|line up|get|make)"
_TWO = re.compile(rf"{_PUT} (?:up )?(?P<a>.+?) (?:and|with|next to|beside) (?P<b>.+?) (?:side by side|side to side|next to each other|beside each other|split screen|in split screen)", re.I)
_TWO_SIDES = re.compile(rf"{_PUT} (?P<a>.+?) {_SIDE}(?: and| ,|,)+ (?:{_PUT} )?(?P<b>.+?) {_SIDE}", re.I)
_AR_PUT = r"(?:حط|خل|افتح|رتب|ود|جيب)(?:ي)?(?: لي)?"
_AR_TWO = re.compile(rf"{_AR_PUT} (?P<a>.+?) و ?(?P<b>\S.*?) (?:جنب بعض|جنب بعضهم|جنب بعضهن|بجنب بعض|جمب بعض)")
_AR_TWO_SIDES = re.compile(rf"{_AR_PUT} (?P<a>.+?) (?:علي |في |ع)?(?:ال)?(يمين|يسار) و ?(?P<b>\S.*?) (?:علي |في |ع)?(?:ال)?(يمين|يسار)")
_AR_BOTH = re.compile(r"(?P<v>سكر|سكري|قفل|قفلي|افتح|افتحي) (?P<a>.+?) و ?(?P<b>\S.*)")
_POINTS_BACK = re.compile(r"(?i)\b(?:it|that|this|them|one|too|also|either|first|instead)\b(?! (?:window|page|tab|song|app|screen|video)\b)|\w{2,}ي(?:ه|ها)(?=\s|$)|^(?:بعد|بعدها|كمان|[اأ]ول)(?=\s|$)")
_CORRECTED = re.compile(r"(?<!\bthen)(?<!\band)(?:\s*[,،.…]+\s*|\s+)(?:(?:no|nope|sorry|wait|i mean|i meant|make it|make that|actually|rather)[\s,،.…]+)+|(?:\s*[,،.…]+\s*|\s+)(?:(?:لا|اقصد|قصدي|اسفه?|لحظه)[\s,،.…]+)+", re.I)


def _both(text: str, ctx) -> list[Step] | None:
    """Two apps in one wish: next to each other, or in Arabic also both opened or both closed. Only when both are surely apps on this Mac."""
    said = " ".join(re.sub(r"[.!?؟]+(?=\s|$)", " ", norm(text)).split())
    said = re.sub(r"^(?:(?:ok|okay|now|please|orbit|hey|can you|could you|طيب|يلا|الحين|اوربت|ممكن) )+|(?: (?:please|now|for me|الحين|لو سمحتي))+$", "", said)
    arabic = bool(re.search(r"[\u0621-\u064a]", said))
    st = _State("ar" if arabic else "en", ctx or {})
    name = lambda n: _app(re.sub(r"^(?:my|the) ", "", n.strip(" ,")))                  # noqa: E731
    sides = {"left": "left", "right": "right", "يسار": "left", "يمين": "right"}
    if m := (_AR_TWO_SIDES if arabic else _TWO_SIDES).fullmatch(said):
        a, b, one, two = name(m["a"]), name(m["b"]), sides[m[2]], sides[m[4]]
    elif m := (_AR_TWO if arabic else _TWO).fullmatch(said):
        a, b, one, two = name(m["a"]), name(m["b"]), "left", "right"
    else:
        m = _AR_BOTH.fullmatch(said) if arabic else None
        if m and name(m["a"]) and name(m["b"]) and name(m["a"]) != name(m["b"]):
            first, st2 = _one(f"{m['v']} {m['a']}", st, True), _State("ar", ctx or {})
            second = _one(f"{m['v']} {m['b']}", st2, True)
            if first and second and all(s.op in ("open", "quit") for s in first + second):
                return first + second
        return None
    if not a or not b or a == b or one == two:
        return None
    return [s for app, side in ((a, one), (b, two)) for s in (st.step("open", name=app), st.step("window", op=side, app=app, wait=4))]


def _mended(text: str, lang: str, ctx) -> list[Step] | None:
    """"Set the volume to 50, no, 20": only the last value counts, and "close Notes, no, open Mail" is about Mail alone. What is put right has to be an order as well,
    and the new one has to say by itself what it is about, else Claude decides."""
    if not (parts := corrected(text)):
        return None
    was = match(parts[0], lang, ctx)
    if not was or len(was) != 1:
        return None
    now = match(parts[1], lang, ctx)
    if now is None and "by" in was[0].args and (way := _FLIP.get(parts[1].strip(" .!").lower())):
        now = [Step(was[0].op, {**was[0].args, "by": way * abs(was[0].args["by"])})]      # "volume up, I mean down"
    if now is None and was[0].op == "open":
        now = match(("افتحي " if was[0].args.get("lang") == "ar" else "open ") + parts[1], lang, ctx)
    if now is None and "to" in was[0].args and (n := _number(parts[1].removeprefix("to ").strip())) is not None and 0 <= n <= 100:
        now = [Step(was[0].op, {**was[0].args, "to": n})]
    if not now or len(now) != 1:
        return None
    return now if now[0].op == was[0].op or stands_alone(parts[1]) else None


def corrected(text: str) -> list[str]:
    """[what he takes back, what he says instead], or []."""
    parts = [p.strip(" ,،.…") for p in _CORRECTED.split(text)]
    return parts if len(parts) == 2 and all(parts) else []


def stands_alone(order: str) -> bool:
    """It says by itself what it is about: "close it" does not."""
    return len(order.split()) > 1 and not _POINTS_BACK.search(order) and not re.match(r"(?i)(?:not|only|just|مو|مهوب|بس)\s", order)


# "Type hello" is dictation: those very words, into the field that has the keyboard. "Type a message to Mom", "type it in Arabic" and "type
# hello and send it" are for Claude. English "write" is never here: "write a poem" and "write hello" can't be told apart.
_TYPE = re.compile(r"\W*(?:(?:ok|okay|now|please|hey|orbit|can you|could you|just)[ ,]+)*type(?: in)?[ :,]+[\"“']?(?P<t>\S.*?)[\"”']?[.\s]*", re.I)
_AR_TYPE = re.compile(r"\W*(?:(?:طيب|يلا|الحين|اوربت|أوربت|ممكن)[ ،]+)*(?:اكتب|أكتب|اكتبي|أكتبي) (?:لي )?كلمة [\"“']?(?P<t>\S+)[\"”']?[.\s]*")
_NOT_DICTATED = re.compile(r"(?i)\b(?:sudo|mkfs|killall|shutdown)\b|\brm (?:-|minus |dash )|"          # what a Terminal would obey is not typed without a look
                           r"^(?:an?|the|my|your|his|her|their|our|me|him|them|us|it|its|this|that|these|those|some|something|anything|whatever|what|which|out|up|down|of|to|for|on|over|with|like|"
                           r"faster|slower|again|more|there|here|everything|all|both|password|and|or|is|was|errors?|\w+er)\b"
                           r"|\b(?:and|then|to|into|in|on|for|send|press|enter|return|hit|search|submit|until|if|instead|wait|sorry|actually|i mean)\b|[.!?]\s+\S")


def _typed(text: str) -> list[Step] | None:
    m = _TYPE.fullmatch(text) or _AR_TYPE.fullmatch(text)
    t = " ".join(m["t"].split()) if m else ""
    return [Step("type", {"text": t})] if t and len(t.split()) <= 10 and re.search(r"\w", t) and not _NOT_DICTATED.search(t) else None


# A click where the pointer stands. Only these words and nothing else: "click OK" is a button, and "click?" is a question.
_CLICK = re.compile(r"\W*(?:(?:ok|okay|now|please|just|hey|orbit|can you|could you|طيب|يلا|الحين|اوربت|أوربت|ممكن)[ ,،]+)*(?:"
                    r"(?P<right>right[ -]?click|(?:(?:اضغط|انقر|سو|دوس)ي? )?(?:كليك|كلك) (?:يمين|ايمن|أيمن)|رايت (?:كليك|كلك)|(?:اضغط|انقر|دوس)ي? بالزر (?:اليمين|الايمن|الأيمن))|"
                    r"(?P<double>double[ -]?click|(?:(?:اضغط|انقر|سو|دوس)ي? )?(?:(?:دبل|دوبل) (?:كليك|كلك)|(?:كليك|كلك) مرتين)|(?:اضغط|انقر|دوس)ي? مرتين)|"
                    r"click|(?:اضغط|انقر|دوس)ي?(?= هنا| هني)|انقري?|(?:سوي? )?(?:كليك|كلك))"
                    r"(?: (?:right )?here| هنا| هني)?(?:[ ,،]+(?:please|now|for me|thanks|orbit|لو سمحتي?|الحين|تكفين))*[\s.!]*", re.I)


def _clicked(text: str, ctx: dict[str, Any] | None) -> list[Step] | None:
    """While she waits for an answer or is at work herself, a bare "click" is about that."""
    m = _CLICK.fullmatch(text) if not (ctx or {}).get("between") else None
    return [Step("click", {"how": m.lastgroup or "left", **({"lang": "ar"} if re.search(r"[\u0621-\u064a]", text) else {})})] if m else None


# Small words around an order: "No, no, close this.", "Open WhatsApp for me? Go.", "Close Discord. Thanks." Left to Claude they cost three seconds each.
_NO_FIRST = re.compile(r"(?i)^\W*(?:(?:no|nope|nah)\b[\s,.!،]*){2,}|^\W*(?:no|nope|nah)\s*[,.!]+\s*")
_NO_FIRST_AR = re.compile(r"^\W*(?:(?:لا\s*[,.!،]+\s*)+|(?:لا[\s,.!،]+){2,})(?![\sت])")          # "لا تسكر" is "don't close": there the no stays
_GO_LAST = re.compile(r"(?i)[\s,.!?؟،]+(?:go(?: go)*|go on|come on|thanks|thank you|good girl|do it|quickly|quick|hurry(?: up)?|please|yalla|يلا|شكرا|شكراً|بسرعة|تكفين)\W*$")


# "Don't": a no and a verb that begins with ت. With a comma between them ("لا، تفتحين الثاني") it is a no and then a wish, which is left to Claude too.
AR_DONT = re.compile(r"(?:^|[\s،,.])و?لا[\s،,]+(?:عاد )?ت[\u0621-\u064a]{2,}")


# What only makes an order kinder. It says neither what nor when: "when you get a second" is not a time.
_KIND_LAST = re.compile(r"(?i)[\s,،]+(?:when(?:ever)? you (?:get|have|'?ve got) (?:a|one) (?:sec|second|minute|moment|chance)|if you (?:can|could|don'?t mind|would)(?: please)?|if that'?s (?:ok|okay|alright)|before i (?:forget|lose (?:it|this|that|track))|"
                        r"(?:would|will|could|can) you(?: please)?|for me|يا (?:شيخ[ةه]|حلو[ةه]|قمر|عسل|بنت|قلبي|روحي|حياتي|عمري|عيوني|[اأ]وربت)|الله (?:يعافي\w*|يخلي\w*|يسعد\w*|يرضى علي\w*)|[اإ]ذا (?:ممكن|تقدرين|ما عليك [اأ]مر)|لا هنتي?|بالله|لو تكرمتي?|لو سمحتي?|تكفين)\W*$")
_KIND_FIRST = re.compile(r"(?i)^\W*(?:(?:hey|ok|okay|alright|so|um|uh|listen|orbit|طيب|يلا|هلا)\W+)*(?:(?:could|can|would|will) you (?:maybe|possibly|just|quickly|please|kindly) (?:please )?|go ahead and |do me a favou?r and |be a dear and |لو ما عليك [اأ]مر\W+|بالله\W+|الله يعافيك\W+|ياليت (?=ت))")


def _bare(text: str) -> str:
    """The order alone. Only what stands apart is taken off: "let it go" and "make it quick" keep their words."""
    text = _KIND_FIRST.sub("", text)
    while (m := _KIND_LAST.search(text)) and len(text[:m.start()].split()) > 1:
        text = text[:m.start()]
    text = (_NO_FIRST_AR if re.search(r"[\u0621-\u064a]", text) else _NO_FIRST).sub("", text)
    while (m := _GO_LAST.search(text)) and re.search(r"[,.!?؟،]", m[0][:len(m[0]) - len(m[0].lstrip(" ,.!?؟،"))]):
        text = text[:m.start()]
    return text.strip()


# "Or open Safari", "to close Discord": a short word the ears put before the order. Only right before one with a name.
_STRAY = re.compile(r"(?i)^(\W*(?:(?:ok|okay|now|please|hey|orbit|so|and|then)[\s,]+)*)(?:or|to|in|you|at|of|a)\s+(?=(?:open|close|quit)\s+\S)")


# Taken back before the sentence is over: "lock the screen, hold on, not yet". Only a new value for the same thing is still an order.
TAKES_BACK = re.compile(r"(?i)\w\W*[,،.…!;]\s*(?:(?:oh|um|uh|ah)\s+)?(?:no(?! more\b| problem\b| rush\b| hurry\b)|nope|nah|wait|hold on|hang on|actually|never ?mind|not yet|scratch that|forget (?:it|that)|i mean|i meant|(?:just )?kidding|leave it|let it (?:play|be))\b"
                        r"|\S\s*[,،.…!]\s*(?:و?لا [اأ]?قول|[اأ]قول|لا لا|لا(?=\s*[,،.]|$)|لحظ[ةه]|[اأ]?قصدي|[اأ]قصد|خلاص لا|مو الحين|(?:[اأ]و )?(?:تدرين |تدري )?(?:خلاص )?بلاش)(?!\w)|\S\s+خلي?[هي]ا? كذا(?!\w)")
# All of it taken back at the end, whatever was said before. Without a comma too: the ears put none in Arabic.
_NOT_AT_ALL = re.compile(r"(?i)\w\W*[,.…!;]\s*(?:(?:oh|um|uh|no|nah|wait|actually)[\s,]+)*(?:don'?t(?: do (?:it|that))?|never ?mind|(?:just )?kidding|scratch that|forget (?:it|that|about it)|not yet|not now|leave it)\W*$|"
                         r"\S[\s،,.]+(?:بلاش|لا خلاص|خلاص لا|لا خلي?(?:ه|ها)|لا لا|(?:و?لا )[اأ]?قولك|هونت|لا هونت|مو الحين|[اأ]?نسي(?:ه|ها)?|لا تسوين\w*)\W*$")
# A time or a condition at the end, which "press X" and "play X" would take for a part of the name.
_AT_THE_END = re.compile(r"(?i)(?:(?<!\bwatch)(?<!\bfor)(?<!\bread)(?<!\bask)(?<!\bme)(?<!\bmaybe)(?<!\bagain)(?<!\binstall)(?<!\bupdate)(?<!\bit)(?<!\byou)\s+later|\blater (?:today|on)|"      # "Watch later" and "Save for later" are buttons
                         r"\s(?:in (?:a|an|\w+(?:-\w+)?|half an) (?:seconds?|minutes?|hours?)|tomorrow(?: \w+)?|tonight|(?:when|once|after|if|until|as soon as) (?:the|my|i|we|he|she|it|they|this|that|you)\b.+|"
                         r"بعدين|بعد \S+ (?:ثاني[ةه]|ثواني|دقيق[ةه]|دقايق|دقائق|ساع[ةه]|ساعات)|بعد (?:دقيق[ةه]|دقيقتين|ساع[ةه]|ساعتين|شوي)|بكر[ةه](?: \S+)?|(?:لما|[اإ]ذا|لين|لو(?! سمح)|بعد ما|قبل ما)\s.+))\W*$")
_NAMES_IT = {"touch", "point", "pick", "song", "video", "site_tab", "click"}
# Said to somebody in the room: "Sara, turn the volume down, I'm on a call". Claude hears it with what went on before and decides.
TO_SOMEBODY = re.compile(r"\W*(?:(?i:hey|hi|yo|يا)\s+)?(?:(?i:mom|mum|mama|dad|baba|bro|honey|babe|habibi|habibti|guys|kids|boys|girls)|La[iy]la|Sarah?|Nour|Noura|Nora|Fatima|Maryam|Mariam|Aisha|Huda|Reem|Lama|Dana|Hessa|Maha|Hind|Amal"
                         r"|Ahmed|Ahmad|Mohammed|Muhammad|Mohamed|Khaled|Khalid|Omar|Ali|Fahad|Fahd|Saud|Saad|Faisal|Abdullah|Abdulaziz|Turki|Sultan|Nasser|Yousef|Youssef|Hassan|Hussein|Ibrahim|John|James|Mike|Michael|David|Tom|Emma|Anna|Maria|Lisa|Kate"
                         r"|ماما|بابا|يمه|يبه|حبيبي|حبيبتي|ليلى|ساره|سارة|نورة|نوره|فاطمة|مريم|عايشة|هدى|ريم|لمى|دانة|حصة|مها|هند|أحمد|احمد|محمد|خالد|عمر|فهد|سعود|سعد|فيصل|عبدالله|تركي|سلطان|ناصر|يوسف|حسن|إبراهيم)\s*[,،]\s*\S")
ONCE_THAT = re.compile(r"(?i)\bthe (?:second|moment|minute|instant) (?:this|that|it|he|she|they|i|we|my|the)\b|(?<!\w)(?:[اأ]ول ما|وقت ما)(?!\w)")
# First a time or an "if", then the order: "give it ten minutes and then mute", "إن خلصت الأغنية وقفي". Nothing of it is for now.
_FIRST_WAIT = re.compile(r"(?i)^\W*(?:(?:and|then|ok|okay)\W+)?(?:at|by|around|after) (?:\d{1,2}(?::\d\d)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midnight)(?: ?[ap]\.?m\.?| o'?clock)?\s*,\s*\w|"
                         r"^\W*(?:على |ع )?الساع[ةه] (?:\d{1,2}|وحد[ةه]|واحد[ةه]|ثنتين|ثلاث[ةه]?|[اأ]ربع[ةه]?|خمس[ةه]?|ست[ةه]?|سبع[ةه]?|ثمان\w*|تسع[ةه]?|عشر[ةه]?|حدعش|[اإ]حدعش|اثنعش)\s*[,،]?\s+\w{2,}ي(?:ه|ها)?\s|"
                         r"\b(?:give|leave|let) (?:it|him|her|them|this|that|me|us)(?: \w+){1,4} (?:seconds?|secs?|minutes?|mins?|hours?)\b\W*(?:and|then|before)\b|\bwait(?: for)?(?: \w+){1,3} (?:seconds?|secs?|minutes?|mins?|hours?)\b\W*(?:and|then|before)\b"
                         r"|^\W*(?:(?:طيب|يلا|بس|[اأ]وربت)\W+)*و?(?:إن (?!شاء)|ان (?=\w{2,}ت\b(?! شاء)))\S|(?:^|\s)(?:انتظري?|اصبري?|استني?)\s(?:\S+\s){0,3}(?:ثاني[ةه]|ثواني|دقيق[ةه]|دقيقتين|دقايق|دقائق|ساع[ةه])\W*(?:و|ثم|بعدين)")
# Spoken to somebody by what they are: "waiter, turn the music down a little, please".
_TO_A_ROLE = re.compile(r"(?i)^\W*(?:(?:hey|hi|excuse me|sorry|pardon|يا|لو سمحت|عفوا)[\s,،]+)*(?:waiter|waitress|sir|ma'?am|madam|driver|doctor|nurse|teacher|professor|officer|uncle|aunt(?:ie|y)?|grandma|grandpa|(?:يا )?(?:سواق|دكتور[ةه]?|[اأ]ستاذ[ةه]?|عمي|عمتي|خالي|خالتي|جدي|جدتي|ولد))\s*[,،]\s*\S")
# Words of a song, a sign or a book are nobody's order.
_READ_OUT = re.compile(r"(?i)\b(?:chorus|lyrics?|verse|refrain|slogan|headline|sign|poster|proverb|saying|poem|label|t-?shirt)\b(?: \w+){0,3} (?:goes|go|says?|said|reads?|is|are|was)\b|\b(?:it|song|line) goes\s*(?:like\b|[,:])|(?:^|\s)(?:كلمات|الكورس|اللافت[ةه]|القصيد[ةه])(?=\s)")


# Another helper in the room is called: "hey Google, turn it up", "يا سيري افتحي سفاري". "Okay, Google cheap flights" is hers.
_ANOTHER_HELPER = re.compile(r"(?i)^\W*(?:hey\W+(?:google|siri|alexa|cortana|bixby)|(?:ok|okay) google\s*,|(?:hey\W+)?(?:siri|alexa|cortana|bixby)\b|يا (?:سيري|قوقل|جوجل|[اأ]ليكسا)|(?:سيري|[اأ]ليكسا)(?!\w))")


# Said all the time, and no order in it.
_SAYING = re.compile(r"(?i)^\W*(?:(?:and|now|so|okay|ok|oh)\W+)*(?:the bottom line\b|copy that\W+(?:over|roger)\b|play (?:nice|fair|ball)\b(?=\W*$| with)|up next\b\W+\w|(?:move|turn) over\b|step back\b|back to you\b|now playing\b|back in (?:my|the) days?\b|previously\b|hit me\b|light\W+camera\b|lock and load\b|stop it\W+(?:that|you|it) \w|give (?:it|this|that|them) back to\b)")


def not_hers(text: str) -> str:
    """Why nothing in this sentence is an order to her for now, whatever verb stands in it, or "" when it may be one. Claude decides then."""
    return "later" if _FIRST_WAIT.search(text) else "somebody else" if _TO_A_ROLE.match(text) or _ANOTHER_HELPER.match(text) else "read out" if _READ_OUT.search(text) else "a saying" if _SAYING.match(text) else ""


# Things with a sound or a light of their own that are not this Mac.
_NOT_THE_MAC = re.compile(r"(?i)\b(?:pass me|the remote|tv|telly|television|radio|alarm clock|lamps?|kitchen|bedroom|living room|bathroom|upstairs|downstairs)\b|(?:^|\s)(?:و|ب|ل)?(?:ال|لل)?(?:تلفزيون|تلفاز|راديو|مطبخ|صال[ةه]|لمب[ةه])(?=\s|$|[،,.؟!])")
_ABOUT_LIGHT = re.compile(r"(?i)\b(?:bright\w*|dark|dim|display|glare|blinding|screen)\b")
_ABOUT_SOUND = re.compile(r"(?i)\b(?:loud\w*|quiet\w*|hear|sound|volume|music|song|noise|noisy|audio)\b")
_IT_UP = re.compile(r"(?i)\b(?:turn|bring|crank|put|take) it (?:up|down)\b|\b(?:turn|bring|crank) (?:up|down) it\b")
_FLIP = {"up": 1, "higher": 1, "louder": 1, "brighter": 1, "down": -1, "lower": -1, "quieter": -1, "darker": -1}


def _said_in(piece: str) -> set[int]:
    """The number that this piece of the sentence ends with, if it does."""
    words = piece.split()
    return next(({n} for k in (3, 2, 1) if len(words) >= k and (n := _number(" ".join(words[-k:]))) is not None), set())


def _sense(text: str, got: list[Step] | None) -> list[Step] | None:
    """What the rest of the sentence says about it: "it's too bright, crank it down" is the light, "where did Podcasts go, bring it up" is no sound at all."""
    if not got:
        return got
    if len(got) == 2 and got[0] == got[1] and got[0].op == "song" and got[0].args.get("swap"):
        return got[:1]                                   # "ما عجبتني، اللي بعدها": the reason and the wish
    if got[0].args.get("what") == "sleep_in" and not re.search(r"(?i)\b(?:mac|macbook|computer|laptop|timer)\b|[\u0621-\u064a]|^\W*(?:(?:ok|okay|please|hey|orbit|now)\W+)*(?:sleep|cancel)\b", text):
        return None                                      # "I want to sleep in 30 minutes" is about the user, "can you sleep" about her
    if all(s.op in ("volume", "brightness") for s in got) and _NOT_THE_MAC.search(text):
        return None                                      # "the radio in the kitchen is too loud, turn it down"
    if len(got) == 1 and got[0].op in ("volume", "brightness") and "to" in got[0].args and (said := [n for x in re.split(r"[,،.;!]", text) for n in _said_in(norm(x))]) and len(set(said)) > 1 and got[0].args["to"] != said[-1]:
        return None                                      # "الصوت ستين، كثير، خليه خمسين": the number taken is not the last one said
    if len(got) == 1 and got[0].op == "volume" and "by" in got[0].args and (m := _IT_UP.search(text)) and not _ABOUT_SOUND.search(text):
        rest = text[:m.start()] + text[m.end():]
        if _ABOUT_LIGHT.search(rest) and "phone" not in rest.lower():
            return [Step("brightness", dict(got[0].args))]
        if re.search(r"(?i)\bwhere\b|\b(?:app|window|page|tab|file|folder)\b", rest):
            return None
    return got


def match(text: str, lang: str, ctx: dict[str, Any] | None = None) -> list[Step] | None:
    """The steps this sentence asks for, or None when it needs thinking. Tried as it was said, then without the small words around it."""
    if not isinstance(text, str):
        return _matched(text, lang, ctx)
    if over := _when_over(text, lang):
        return over
    if ONCE_THAT.search(text) or TO_SOMEBODY.match(text) or not_hers(text):
        return None                                      # "the second this song ends, lock the screen"
    if _NOT_AT_ALL.search(text):
        return None
    if len(text) <= MAX_CHARS and TAKES_BACK.search(_bare(text)):
        return _mended(text, lang, ctx) or _typed(text)
    got = _sense(text, _matched(text, lang, ctx))
    if got and (at := _AT_THE_END.search(text)) and len(text[:at.start()].split()) > 1 and not re.search(r"(?i)\s(?:by|من غناء)\s+\S", text) and any(s.op in _NAMES_IT or s.args.get("what") == "shortcut" for s in got):
        return None
    return got


# The name first: "Chrome, open it", "كروم افتحيه". Only the whole name of an app that is here, and nothing else in the sentence.
_NAME_FIRST = re.compile(r"(?P<n>\S+(?: \S+){0,3}?) (?:(?:open|launch)(?: it)?(?: up)?|ا?فتحي?(?:ه|ها)?)")


def _name_first(text: str, ctx) -> list[Step] | None:
    m = _NAME_FIRST.fullmatch(_strip(norm(re.sub(r"[,،.!]+(?=\s|$)", " ", text))))
    t = actions.resolve(m["n"], ("app",)) if m else None
    return _match("open " + t.name, "en", ctx) if t and actions._apps().get(actions._squash(m["n"])) == t else None


_GLUED = re.compile(r"^(\W*(?:(?:ok|okay|now|then)\W+)?)(open|close)(?=[A-Z][a-z])", re.I)      # the ears write "OpenStream" as one word


# Said once more, or put as something she was told: "I said close TikTok", "I told you to close Stream, didn't I?", "أقولك افتحي سفاري". Behind it stands the order
# itself, and the quick rules decide whether it is one. "Stop" and "mute" alone are not here: with those words he means her.
_SAID = re.compile(r"(?i)^\W*(?:(?:ok|okay|no|nope|hey|orbit|but|and|so|please|well|طيب|يلا|لا|[اأ]وربت)[\s,.!،]+)*(?:i(?:'?m| am)? (?:just |already |literally )?(?:said|saying|say|told you|telling you|asked you|asking you|meant)(?: (?:to|that you|you should))?[\s,:]+[\"“']?"
                   r"(?!(?:please )?(?:(?:stop|mute|quiet|pause)\W*$|be |shut up|don'?t|not|no|so|that|it|this|what|something|nothing|hi|hello)\b)(?=\w)"
                   r"|(?:[اأ]نا )?(?:(?:قد )?قلت(?: ?لك)?|[اأ]قول ?ل?ك)[\s,:،]+(?=(?!وقفي\W*$|[اأ]سكتي)\w{2,}ي(?:ه|ها|ني|لي)?(?:\W|$)))")
_DIDNT_I = re.compile(r"(?i)(?:[\s,]+(?:did ?n'?t i|remember|already)|\s*[,.]\s*(?:right|okay|ok))\W*$")


def said_again(text: str) -> str:
    """The order in a sentence that only says that he gave it, or ""."""
    m = _SAID.match(text)
    return _DIDNT_I.sub("", text[m.end():]).strip(" \"“”'") if m else ""


# Polite ways to ask: "is there any chance you could skip this", "اللي ابيه منك تسكرين سفاري". The order behind them is judged as if only that was said. It has
# to begin with something done on a Mac: "any chance you could help me" stays as it is.
_DOES = ("open launch start run pull bring get show put close quit exit kill shut hide minimize minimise maximize maximise move make turn switch set raise lower increase reduce drop dim brighten mute "
         "unmute pause stop play resume skip go scroll zoom refresh reload restart relaunch take lock copy paste save undo redo select give "
         "click press tap type search find print bookmark check cancel clear delete empty spin shake wiggle bounce flip roll shuffle repeat rewind jump duplicate pin unpin center snap swap tile split "
         "restore nudge reopen unhide wake sleep keep leave enter speed slow count connect cut").split()
_DOING = {(v + v[-1] if re.search(r"^(?:un)?[^aeiou]*[aeiou][^aeiouwxy]$", v) or v == "quit" else v if v.endswith("ee") else v.removesuffix("e")) + "ing": v for v in _DOES} | {"cancelling": "cancel", "centring": "center"}
_AR_DOES = (r"ت?(?:ا?فتح|سكر|ا?قفل|ا?غلق|وط|ا?رفع|نزل|زيد|زود|قصر|كبر|صغر|حط|خل|شغل|وقف|ا?رجع|سو|ا?خذ|ا?كتم|خفف|خفض|غير|بدل|حول|طف|ا?خف|حدث|عل|نور|ا?نقل|تخط|طوف|صور|ا?حفظ|ا?نسخ|جيب|ور|روح|ود|شيل|ا?طلع)(?:ين|تي|ي)(?:ه|ها|لي|هم|نا|ني)?(?=\s|$)")
_NICELY = re.compile(
    r"(?i)^\W*(?:(?:okay|ok|alright|all right|so|hey|hi|listen|orbit|well|oh|um+|uh+|please|now|right|you know what|honestly|maybe|basically|go on|i (?:think|guess|suppose|figure)|i was (?:just )?(?:thinking|wondering)(?: if)?)\W+(?:that\s+)?)*"
    r"(?:(?:if|when(?:ever)?) (?:it'?s not too much (?:trouble|bother|to ask)|it isn'?t too much (?:trouble|bother|to ask)|you(?: have|'?ve got| get| got) (?:a |the )?(?:free )?(?:second|sec|minute|moment|chance|time)|you'?re free)\W+(?:(?:can|could|would|will) you\s+)?|"
    r"(?:if|when(?:ever)?) you (?:can|could|don'?t mind|wouldn'?t mind)(?:\s*,\s*(?:(?:can|could|would|will) you\s+)?|\s+(?:can|could|would|will) you\s+|\s+(?=please\b))|"
    r"(?:is there |there'?s )?any (?:chance|way) (?:that )?(?:(?:you|we) (?:could|can|might|would)|of)\s+|would it be (?:possible|okay|ok|too much trouble)(?: for you)? to\s+|"
    r"(?:(?:would|do) you )?mind\s+(?=\w+ing\b)|would you be (?:so kind|kind enough|so good|able)(?: as)? to\s+|(?:i'?d|i would) (?:really )?(?:appreciate it|be (?:grateful|thankful)|love it) if you (?:could|would|can)\s+|"
    r"it(?:'?d| would) be (?:really )?(?:great|nice|lovely|good|cool|perfect|awesome) if you (?:could|would|can)\s+|i(?:'?d| would)? (?:really )?(?:like|love|prefer|want|need) (?:for )?you to\s+|"
    r"what i(?:'?d| would)? (?:really )?(?:need|want|like|love)(?: from you)?(?: right now| now)? is (?:for you )?to\s+|be a (?:dear|star|darling|doll|pal|sweetheart|angel)(?:\s+and|\s*,)\s+|"
    r"do me an? (?:\w+ )?(?:favou?r|solid)(?:\s+and|\s*,)\s+|feel free to\s+|it'?s (?:about )?time (?:for you )?to\s+|(?:maybe |perhaps )?(?:we|you) (?:could|might|can)(?: as well)?\s+)"
    r"(?:(?:please|just|maybe|perhaps|possibly|kindly|quickly|go ahead and)\s+)*(?P<v>(?:" + "|".join(_DOES + list(_DOING)) + r")\b)|"
    r"^\W*(?:(?:طيب|يلا|[اأ]وربت|بليز|[اأ]نا|خلاص|الحين|بس|لو سمحتي)[\s،,]+)*(?:(?:لو|[اإ]ذا) (?:تكرمتي|ما في[هة]ا? (?:كلاف[ةه]|[اإ]زعاج|تعب)(?: عليك)?|ما عليك (?:[اأ]مر|كلاف[ةه])|فضيتي|تقدرين|ما تمانعين)|ما عليك [اأ]مر|"
    r"اللي [اأ]ب[يغ]\w*(?: منك)?(?: [اإ]نك| هو)?|يا ?ليتك?|ليتك|في[هة]? مجال|ممكن تتكرمين|معليش|عادي(?: لو)?|[اأ]كون شاكر[ةه]? لك لو|(?:الله )?يعطيك العافي[ةه](?: بس)?|الله (?:يعافيك|يسعدك|يخليك)|[اأ]قول)[\s،,]+(?:(?:ممكن|بس|لو سمحتي)\s+)*(?:و|ف)?(?=" + _AR_DOES + ")")


def asked_nicely(text: str) -> str:
    """"Would you mind closing Mail" -> "close Mail"."""
    text = said_again(text) or text
    if not (m := _NICELY.match(text)):
        return text
    return (_DOING.get(m["v"].lower(), m["v"]) if m["v"] else "") + text[m.end():]

# "ممكن تفتحين", "أبيك تورّيني": you do it -> do it. Some of these verbs begin with ا when it is an order (افتحي) and some don't (سكري).
_YOU_DO = re.compile(r"^\W*(?:(?:طيب|يلا|[اأ]وربت|بليز|الحين|بس|لو سمحتي|ممكن|هل|تقدرين|[اأ]ب[يغ]\w*ك|[اأإ]يه)[\s،,]+)*ت[اأ]?(?P<v>[\u0621-\u064a]{1,6}?)(?:ين(?P<it>ه|ها|لي|هم|نا|ني)?|ي(?P<me>ني|لي|ه|ها))(?=\s|$)")
_BEGINS_WITH_A = re.compile(r"فتح|رفع|رجع|كتم|حفظ|نسخ|نقل|طلع|لصق|طبع|ضغط|بحث|كتب|لغ$|قطع|مسح|سحب|دخل|خف$|نزل لآخر|لعب|قفل")


def _you_do(text: str, begins_with_a: bool | None = None) -> str:
    if m := _YOU_DO.match(text):
        a = bool(_BEGINS_WITH_A.match(m["v"])) if begins_with_a is None else begins_with_a
        text = ("ا" if a else "") + m["v"] + "ي" + (m["it"] or m["me"] or "") + text[m.end():]
    return text


def order_alone(text: str) -> str:
    """What the model is asked. It was trained on almost no polite wordings (two lines in 14 200) but knows the order in them: "لو تكرمتي تفتحين التقويم" ->
    "افتحي التقويم". Only for verbs of the Mac: "تمرين" is no verb at all."""
    text = asked_nicely(text)
    return _you_do(text) if (m := _YOU_DO.match(text)) and re.match(_AR_DOES, text[m.start("v") - 1:].removeprefix("ا")) else text


def _read_plain(text: str, lang: str, ctx, tried=()) -> list[Step] | None:
    """The quick rules on the order alone, in every way that it may have been put. tried: what they have read already."""
    done = set(tried)
    for order in (x for t in map(asked_nicely, (text, _bare(text))) for x in (_you_do(t, True), _you_do(t, False))):
        for one in (order.rstrip(" ?؟") if order != text else order, _bare(order)):
            if one and one not in done and (got := _match(one, lang, ctx)):
                return got
            done.add(one)
    return None


# Why he wants it, said after the order: "close Discord, I have a call", "وطي الصوت لأني مشغول". A second wish ("I need to see my calendar") is no reason.
_STATES = r"(?:i'?m|i am|i have|i'?ve got|i can'?t|we'?re|we have|it'?s (?!(?:the|in|on|at|under|near|next|called|named)\b)|there'?s|(?:the|my) \w+ (?:is|are|hurts?|has)|everyone|everybody|nobody|i (?:have|need|want) to (?!" + "|".join(_DOES) + r"|see|look|check|find|read|type|write|search|send|call|watch|listen|hear|know|ask|tell|buy|book)\w)"
_REASON_LAST = re.compile(rf"(?i)(?<=\w)(?:\s*[,.;]\s*(?:and |because |so )?(?={_STATES})|\s*,?\s+(?:because|'?cause|cuz|so (?:that )?(?:i|we|nobody|no one) can)\s).{{3,60}}$|"
                          r"(?<=[\u0621-\u064a\w])[\s،,.]+(?<!اللي )(?<!من )(?<!\sكل )(?<!في )(?:(?:لأن|لان|عشان|علشان)\w*|عندي|عندنا|[اأ]نا|[اإ]ني|[اأ]?حنا)\s+(?!\w+ي(?:ه|ها)?\s)\S.{1,60}$")
_NO_REASON = re.compile(r"(?i)[?؟]|\b(?:and|then|but|or|if|when|instead|except|said|told|asked)\b|(?:^|\s)(?:و?ت\w+ين|بس|لو|[اإ]ذا|لما|بعدين|قال\w*)(?=\s|$)|(?:^|\s)و\w+ي(?:ه|ها)?(?=\s|$)")
_TWICE = re.compile(r"(?i)^(?P<a>\S+(?: \S+)+?)(?: (?:يلا|please|and|now|come on|طيب))? (?P=a)$")
_ADDS_UP = {"scroll", "volume", "brightness", "zoom", "page", "edit", "press", "undo_last", "media", "player"}      # said twice, these are meant twice


def _plain_reason(text: str) -> str:
    """The sentence without the reason at its end, or ""."""
    m = _REASON_LAST.search(text)
    return text[:m.start()].strip(" ,،.") if m and not _NO_REASON.search(text[m.start():]) else ""


def _tail_off(text: str, lang: str, ctx) -> list[Step] | None:
    """An order with a reason behind it, or said twice in one breath, when the quick rules know what is left. First, because "play X" and "press X" would take the
    rest for a name."""
    if order := _plain_reason(text):
        return _read_plain(order, lang, ctx)
    if m := _TWICE.match(" ".join(re.sub(r"[,،.!]+(?=\s|$)", " ", text).split())):
        got = _read_plain(m["a"], lang, ctx)
        return got * 2 if got and all(s.op in _ADDS_UP or str(s.args.get("op", s.args.get("act", ""))).startswith(("nudge", "next", "previous")) for s in got) else got
    return None


def _matched(text: str, lang: str, ctx: dict[str, Any] | None = None) -> list[Step] | None:
    if isinstance(text, str) and (m := _GLUED.match(text)) and text[m.end()].isupper():
        text = text[:m.end()] + " " + text[m.end():]
    if isinstance(text, str) and AR_DONT.search(text):  # "لا تفتحين الواتساب" must not open WhatsApp
        return None
    short = isinstance(text, str) and len(text) <= MAX_CHARS and "\n" not in text
    if short and not _TYPE.fullmatch(text) and (got := _tail_off(text, lang, ctx)):
        return got
    if (got := _match(text, lang, ctx)) or not short:
        return got
    bare = _bare(text)
    got = _match(bare, lang, ctx) if bare and bare != text.strip() else None
    if not got and "?" not in text and len(text.split()) <= 7 and (m := _STRAY.match(text)):
        got = _match(m[1] + text[m.end():], lang, ctx)
        if got and not all(s.op in ("open", "quit") and (s.args.get("name") or s.args.get("app")) for s in got):
            got = None                                   # "you close it", "in open water"
    if not got and "?" not in text and "؟" not in text and len(text.split()) <= 7:
        got = _name_first(text, ctx)
    if not got and not ((said := said_again(text)) and "?" in said):
        got = _read_plain(text, lang, ctx, (text, text.strip(), bare))
        if said and got and got == (ctx or {}).get("last_steps"):
            return None                                  # she did just that, and he says it again: it did not work, so think
    if got and got == (ctx or {}).get("last_steps") and re.match(r"(?i)\W*(?:no|nope|nah|لا)\b", text):
        return None                                      # "no, open Kick" right after that very step: it went wrong, so think
    return got


def _match(text: str, lang: str, ctx: dict[str, Any] | None = None) -> list[Step] | None:
    """The steps this sentence asks for, or None when it needs thinking.

    ctx: front_app (name), last_steps (what ran before, newest last), last_age (seconds since then; without it actions.since_last() is asked), and what
    _State reads besides."""
    if not isinstance(text, str) or not 0 < len(text) <= MAX_CHARS or "\n" in text.strip():
        return None
    # "Open, um, open Notes": somebody looks for the word, and means it once
    text = re.sub(r"(?i)\b((?:open|close|play|put|move|go to|show)(?: the| my)?)(?:[ ,]+(?:uh+|um+|er+|أه))*[ ,]+\1\b", r"\1", text)
    # "Okay, now scroll down. Let me see." is one wish; after a scroll "No, go up." is the next one. Left to Claude they take 2 s each.
    text = re.sub(r"(?i)(\w)[.,]+ (?:let me (?:see|look|check)|so i can see)\W*$", r"\1", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = _IN_TIME.sub(r"set a timer for \g<n>", text)
    if (time := _FOR_TIME.search(text)) or _SUM_WORDS.search(text):
        text = (_WORDY_LONG if time else _WORDY).sub(lambda m: str(_said_number(m[0])), text)          # "twelve minutes", "nineteen times six"
    text = _HALF.sub(_whole_minutes, text) if _FOR_TIME.search(text) else _BETWEEN.sub(r"\1 to \2", text)      # an "and" inside a number parts nothing
    if (ctx or {}).get("last_steps") and getattr(ctx["last_steps"][-1], "op", "") == "scroll":
        text = re.sub(r"(?i)^\W*(?:no+\W+)+(?=(?:scroll|go|move) (?:up|down|to the)\b)", "", text)
    # "Move it left. No, keep moving it.": the last one counts
    if re.search(r"(?i)\bmov", text) and (m := re.search(r"(?i).*[.,!?]\s+((?:keep moving|move|slide)\s[^.,!?]*\b(?:until|till|til) i (?:tell|say)\b[^.,!?]*\bstop)\W*$", text)):
        text = m[1]
    if typed := _typed(text) or _clicked(text, ctx):
        return typed
    if whole := _whole(text, ctx):                 # "close Discord then reopen it" is one job, not two sentences
        return whole
    if two := _both(text, ctx) or _mended(text, lang, ctx):
        return two
    clauses = _once(_clauses(text) or [])
    if not clauses:
        return None
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    st = _State("ar" if arabic or (lang == "ar" and not re.search(r"[a-zA-Z]", text)) else "en", ctx or {})
    steps: list[Step] = []
    for i, clause in enumerate(clauses):
        got = _one(clause, st, i == 0) or (_clicked(clause, ctx) if len(clauses) > 1 and " " in clause else None)
        if got is None:
            return None  # one part needs the mind, so the mind gets everything and keeps the order
        if i + 1 < len(clauses) and any(s.op == "tell" and s.args.get("about") for s in got):
            return None  # "remind me in an hour to call mom and close Discord": the rest is for in an hour too
        steps += [_his_words(x, text) for x in got]
        st.last = got[-1]
    return steps


# ---- while the user is still talking ----
GENTLE = {"open", "scroll", "volume", "brightness", "zoom", "appearance"}         # harmless, and easily put back
GENTLE_WINDOW = {"left", "right", "top", "bottom", "center", "maximize", "fullscreen", "exit_fullscreen", "top_left", "top_right", "bottom_left",
                 "bottom_right", "next_display", "focus", "restore", "grow", "shrink", "shake", "wiggle", "bounce", "circle"}
# what follows may take it back or put it off: then nothing happens before the sentence is over
_WAITS = re.compile(r"(?:no|not|nope|don'?t|never ?mind|wait|actually|or|but|unless|if|when|after|before|once|later|tomorrow|tonight|at|in \w+ (?:minutes?|hours?)|"
                    r"لا|مو|او|بس|لو|اذا|لما|بعد|قبل|بكره|بعدين|انتظر|لحظه|الساعه)\b")


def begun(text: str, lang: str, ctx: dict[str, Any] | None = None) -> list[Step]:
    """The steps she can already do while the user is still speaking: whole commands at the start of the sentence, with more words behind them ("open
    Safari and then ..."). Only gentle ones, and nothing when the next words could change their meaning."""
    parts = _clauses(text) if isinstance(text, str) and len(text) <= MAX_CHARS else None
    if not parts or len(parts) < 2 or TO_SOMEBODY.match(text) or not_hers(text) or any(_WAITS.match(x) for x in parts[1:]) or len(parts[-1].split()) < 2 and len(parts) == 2:
        return []
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    st = _State("ar" if arabic else "en", ctx or {})
    out: list[Step] = []
    for i, clause in enumerate(parts[:-1]):
        got = _one(clause, st, i == 0)
        if not got or any(s.op not in GENTLE and not (s.op == "window" and (s.args.get("op") in GENTLE_WINDOW or str(s.args.get("op")).startswith("nudge_"))) for s in got):
            break
        out += got
        st.last = got[-1]
    return out


def whole(text: str, lang: str) -> bool:
    """A finished order that needs no longer pause. A name may still be going on: "click Save" ... "as"."""
    steps = _match(text, lang, {}) if isinstance(text, str) else None     # not match(): "open WhatsApp, go" may go on with "to my chat"
    return bool(steps) and not any(s.op in ("touch", "click", "point", "pick", "type", "tell") or s.args.get("screen") for s in steps)
