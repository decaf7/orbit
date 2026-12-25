"""Her local mind: a small language model on this Mac that knows one thing very well, what he wants done with the Mac.

The order of things for a sentence: the quick rules (instant.py) -> this -> Claude. It is only asked when the rules did not know the sentence and it would
go to Claude, and it answers in about 50 ms. It never acts. It names commands from a closed list; every name in them must really stand in his sentence (or be
what the last command was about); then the command is read by the same quick rules as his own words, so there is one way to act and one set of checks.
Whatever does not pass is Claude's, exactly as before. Without a model, without memory for it, or when it is slow, nothing changes for him.

install.py brings it (`BRAIN`). Without it, she works by her quick rules and Claude."""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

import actions
import hardware
import instant
from actions import Step

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "localmind"
WAIT = 0.35              # seconds: a slower answer is no help, Claude gets the sentence
SURE = 0.5               # how likely its own words must be, set from the test below
ROOMY = 12.0             # GB in the Mac from which the bigger copy is used
MIN_MEMORY = 7.5         # GB in the Mac; under that she leaves it out
IDLE = 1800.0            # seconds without a question: the memory goes back to the Mac
WORDS = 18
SOON = 12.0              # seconds in which "no, not that" is about what she just did
STRIKES = 2              # wrong this often since she started: that command is Claude's again
NO = re.compile(r"(?i)^(?:(?:hey|oh|oops|orbit|اوه|يا)[ ,]+)*(?:no+\b|nope|wrong|not (?:that|this|what)|that'?s (?:wrong|not)|i (?:didn'?t|did not) (?:say|ask|mean|want)|undo|لا\b|لالا|غلط|مو (?:هذا|هذي|كذا)|ما (?:قلت|ابي|أبي|ابغى|أبغى|طلبت))")

# ---- its small language ---------------------------------------------------------------------------------------
# command -> the plain sentence the quick rules read. {it} = the window meant: "it" right after an app was opened in the same breath.
SAY = {"close": "close the window", "left": "move {it} to the left", "right": "move {it} to the right", "top": "move {it} to the top half", "bottom": "move {it} to the bottom half", "center": "move {it} to the center",
       "fullscreen": "make {it} full screen", "exit_fullscreen": "exit full screen", "maximize": "maximize {it}", "minimize": "minimize {it}", "next_display": "move {it} to the other screen",
       "restore": "restore the window", "volume up": "volume up", "volume down": "volume down", "mute": "mute", "unmute": "unmute", "brightness up": "brightness up", "brightness down": "brightness down",
       "dark": "dark mode", "light": "light mode", "play": "resume the music", "pause": "pause the music", "next": "next song", "previous": "previous song", "scroll up": "scroll up", "scroll down": "scroll down",
       "scroll top": "scroll to the top", "scroll bottom": "scroll to the bottom", "zoom in": "zoom in", "zoom out": "zoom out", "newtab": "new tab", "closetab": "close this tab", "reopentab": "reopen the last tab",
       "nexttab": "next tab", "previoustab": "previous tab", "reload": "reload the page", "back": "go back", "forward": "go forward", "copy": "copy", "paste": "paste", "undo": "undo", "redo": "redo", "save": "save",
       "selectall": "select all", "screenshot": "take a screenshot", "lock": "lock the screen", "tell time": "what time is it", "tell date": "what day is it today", "tell battery": "how much battery is left"}
MOVES = ("left", "right", "top", "bottom", "center", "fullscreen", "maximize", "minimize", "next_display")
NAMED = re.compile(rf"(open|quit|hide|{'|'.join(MOVES)}) (.{{1,40}})")
LEVEL = re.compile(r"(volume|brightness) (\d{1,3})")

# ---- what is never its business, whatever it says -------------------------------------------------------------
NOT = re.compile(r"(?i)\b(?:do ?n[o']?t|never|without|didn'?t|won'?t|shouldn'?t|wouldn'?t)\b|(?:^|\s)(?:لا|ولا)\s*ت\w+|(?:^|\s)(?:مو|بدون|من غير)\s")
OTHERS = re.compile(     # about somebody else: "she wants to close it but she can't", "I told him to open Safari", "أمي تبي تفتح". Not an order to her
    r"(?i)\b(?:he|she|they|people|someone|somebody|everyone|everybody|nobody)(?:'?(?:s|d|re|ll))? (?:\w+ )?(?:wants?|wanted|needs?|needed|tr(?:y|ies|ied|ying)|likes?|asks?|asked|told|tells|says?|said|thinks?|can(?:'?t)?|could\w*|is|was|are|were|has|have|had|keeps?|always|used)\b|"
    r"\bmy (?:\w+ )?\w+ (?:wants?|wanted|asks?|asked|told|tells|says?|said|tried|tries|thinks?|likes?)\b|"
    r"\b(?:tell|told|ask|asked|made|helped?|let|wants?|wanted|saw|heard|watched) (?:him|her|them|someone|somebody|everyone|people|my (?!mac\b|computer\b)\w+)\b|"
    r"(?:^|\s)(?:قلت|طلبت|خليت|علمت|ساعدت|قال|قالت|قالوا|يقول|تقول)\s*(?:له|لها|لهم|لي|منه|منها|منهم|ه|ها)(?:\s|$)|"
    r"(?:^|\s)(?:هو|هي|هم|[اأ]مي|[اأ]بوي|[اأ]خوي|[اأ]ختي|خويي|صديقي|صاحبي)\s+(?:ي|ت|قال|طلب|حاول|راح|كان)\w*")
# The other way round is safer than any list of traps: it may only act on what BEGINS like an order. "I forgot to…", "is it bad to…",
# "let me … myself", "ما أبيك…" and every wording nobody thought of are then Claude's. 
SOFT = re.compile(r"(?i)^(?:(?:please|pls|okay|ok|orbit|hey|hi|now|just|alright|all right|right(?=,)|yeah|yes|yep|so|u+m+|u+h+|quickly|quick|and|then|also|oh|well|hmm+|sorry|actually|wait|perfect|great|good|nice|cool|thanks|thank you|"
    r"can you|could you|would you|will you|can i|could i|may i|can we|let'?s|go ahead and|do me a favou?r and|i (?:want|need) you to|i'?d like you to|you can|"
    r"لو سمحتي?|من فضلك|بليز|يلا|طيب|[أا]وربت|الحين|ممكن|بس|تكفين|[اأ]وكي|[اأ]يه|تمام|زين|حلو|شكرا|يا|و|نروح|تقدرين|[اأ]بيك|[اأ]بغاك|عاد)(?:[\s,،.!?؟-]+|$))+")
OPENS = re.compile(
    r"(?i)^\W*(?:(?:re)?open|fire up|launch|start|run|load|put|set|make|get|bring|pull|go|move|switch|swap|turn|crank|pump|raise|lower|drop|reduce|increase|decrease|bump|dim|brighten|darken|close|shut|quit|exit|kill|terminate|end|leave|hide|minimi[sz]e|maximi[sz]e|"
    r"let (?:this|that|the|it)\b|tuck|snap|slide|shift|throw|stick|push|drag|dock|cent(?:er|re)|expand|enlarge|shrink|blow|fill|copy|cut|paste|duplicate|save|select|highlight|undo|redo|take|grab|capture|snapshot|screenshot|screen ?shot|lock|sleep|mute|unmute|silence|hush|pause|unpause|freeze|"
    r"play|resume|continue|keep|skip|jump|hop|flip|scroll|zoom|page|refresh|reload|show|give|pop|bye|goodbye|hit|use|ditch|dismiss|clear|restore|unhide|return|step|cycle|visit|check|tell|do (?:that|it|a|the|another|this)|"
    r"stop(?! \w+ing\b)|"                                              # "stop trying to…" is no order for the Mac
    r"next|previous|prev|last|first|back|forward|even|another|other|new|full|half|left|right|middle|top|bottom|up|down|more|less|louder|quieter|softer|brighter|dimmer|darker|bigger|smaller|higher|faster|again|once more|one more|a (?:bit|little|tad|touch|new|tiny|lot|screenshot)|"
    r"volume|brightness|sound|audio|music|screen|window|tab|battery|dark|light|max(?:imum)?|min(?:imum)?|too|way too|much|all|as (?:loud|bright|big|dark|low|high|far)|still too|"
    r"the (?:other|next|previous|last|first|new|same|volume|sound|audio|music|song|track|brightness|light|screen|display|window|tab|page|browser|time|date|battery|app|text|font|left|right|top|bottom|mac)|"
    r"my (?:ears?|eyes?|volume|sound|screen|battery|mac|window|browser|music)|(?:it|that|this)(?:'?s| is) (?:\w+ )?(?:too|so|very|loud|quiet|low|dark|bright|dim|small|tiny|big|deafening|blinding)|"
    r"i (?:want|need|wanna)\b|i'?d (?:like|love)\b|you got the time|night mode|no sound\b|i(?:'?m| am) (?:all |so )?(?:done|finished|through|bored|tired|sick)\b|i (?:can'?t|cannot|can ?(?:barely|hardly|not)) (?:hear|see|read)\b|"
    r"what'?s (?:the|today'?s|my) (?:time|date|day|battery)|what (?:time|day|date)|how(?:'?s| is) (?:the|my) battery|how much (?:battery|charge|power|juice)|someone|"
    r"(?:[اأ]ب[يغ]\w*|ودي|[اأ]حتاج)(?=\s)|ما (?=[اأ](?:سمع|شوف)|عاد|له|[اأ]ب[يغ]\w* .*خلاص)|"
    r"(?![اأ](?:مي|بوي|خوي|ختي)\b|لي\b|اللي\b|خويي\b|صديقي\b|صاحبي\b|يعني\b)\w{2,}ي(?:ه|ها|ني|نا|هم|لي)?(?=[\s,،.!؟]|$)|"      # what is said to her ends in ي: افتحي، سكريها، ودني
    r"(?:افتح|سكر|قفل|اقفل|شغل|وقف|ارفع|نزل|طلع|كبر|صغر|رجع|ارجع|حط|خل|خلها|روح|زيد|زد|قلل|خفف|انسخ|الصق|احفظ|حدد|حدث|اكتم|انقل|اخفي|خذ|صور|الغ|الغي|تراجع|كمل|بدل|غير|ود|جيب|هات|فك|انزل|اطلع|ادخل|ودني|خلينا|لقط|سيف)(?:ه|ها)?(?=[\s,،.!؟]|$)|"
    r"ت\w+ين(?:ها|ه|ي|لي)?(?=\s|$)|"
    r"ال(?:تبويب|تاب|صفح[ةه]|صوت|سطوع|[اإ]ضاء[ةه]|نور|شاش[ةه]|بطاري[ةه]|ساع[ةه]|وقت|[اأ]غني[ةه]|موسيق[ىا]|طرف|ناف[ذد][ةه]|تالي|سابق|وضع|ثاني|يوم|تاريخ|ماك|جه[ةه]|كلام)|"
    r"(?:تبويب|تاب|شاش[ةه]|صوت|سطوع|فوق|تحت|يمين|يسار|على|شوي|بعد|مر[ةه]|[اأ]كثر|[اأ]قل|[اأ]على|[اأ]وطى|نص|ملء|فل|دارك|لايت|سكرين|ريفرش|نكست|سكب|بوز|صامت|بسرع[ةه]|قدام|ورا|كم|راسي|[اأ]ذني|عيوني|عيني|خلاص|خلصت|خلصنا|مليت|ملينا|عندي|في[هة]|جديد[ةه]?|ثاني[ةه]?|كبيره?|مظلم|غامق|عالي|واطي)(?=\s|[,،.!؟]|$))")
BARE = re.compile(r"(?i)^\W*(?:pause|stop|wait|وقفي?|انتظري?|خلاص)\W*$")           # said to her, not to the music: the talk part knows
WANTS = re.compile(r"(?:(?:طيب|يلا|ممكن|الحين|لو سمحتي?|أوربت|اوربت|بس)[،,]? )*(?:ابي|أبي|ابغى|أبغى|ابغي|أبغي|ودي)(?: (?:افتح|أفتح|ادخل|أدخل|اروح|أروح))?(?: على| ل)? ?(?:ب(?=سبوت|سفاري|يوتيوب))?(\S+?(?: \S+?)?)(?: (?:الحين|بسرعة|طيب|لو سمحتي?))*[.!؟]?")
THAT_ONE = re.compile(r"(?:^|\s)(?:نزلي?|طلعي?|ارفعي?)ها(?:\s|$)")                      # "نزليها" moves a thing, not the page
LATER = re.compile(r"(?i)\b(?:if|when|whenever|once|after|before|until|till|later|tomorrow|tonight|yesterday|earlier|in (?:a|an|\w+) (?:second|minute|hour|bit)s?|every|remind|timer|alarm)\b|(?:^|\s)(?:اذا|إذا|لو(?! سمح)|لما|بعد (?!شوي$)\w+|قبل|بكره|بكرة|امس|أمس|ذكر\w+|كل ما|لين|بعدين (?:نـ?|ا))")
ASKS = re.compile(r"(?i)^\W*(?:(?:so|and|but|hey|okay|ok|wait|orbit)\W+)*(?:why|how (?!much|low|dark|bright)|who|where|did|does|was|were|should|which|have you|are you|is (?!my|the (?:mac|battery))|what(?!'?s? (?:time|day|is|the|my|'s)\b)|لي[هش]|كيف|مين|وين|متى|هل)\b")
HER = re.compile(r"(?i)\b(?:yourself|your|you'?re|youre|u r)\b|نفسك|صوتك|يدك|يدينك|شكلك|مكانك|وجهك|لونك|حجمك")                       # "mute yourself", "رجعي مكانك": that is about her
# Work that only Claude can do. Together with an order, all of it is Claude's: half a wish is no help.
CLAUDES = re.compile(r"(?i)\b(?:send|write|search|find|text (?:my|him|her|\w+ that)|reply|call|draw|delete|remind|message (?:my|him|her)|post|buy|type|click|press|explain|translate|summari[sz]e)\b|ارسل|أرسل|اكتب|أكتب|ابحث|دوري|ردي|كلمي|ارسم|احذف|امسح|قولي|اضغط|ترجم|لخص|اقري")
TALKS = re.compile(r"(?i)\bcan you (?:still )?(?:see|hear|listen|feel|tell|believe|talk|speak|imagine)|\bI(?:'?m| am) (?:gonna|going to|about to|just)|\bI (?:just|already|was|almost|used|will|had|have)\b|(?:^|\s)(?:شو|وش|ايش|إيش|ليش|ليه|كيف|مين|وين|يعني|راح|كنت|كان|كانت)(?:\s|$)")
# The words an order must have. The model may know better what he means, but he has to have said something of it.
PROOF = {k: re.compile("(?i)" + v) for k, v in {
    "volume": r"\b(?:sound|volume|loud\w*|quiet\w*|hear|noise|noisy|ears?|audio|turn (?:it|this|that) (?:up|down)|crank|soft\w*)\b|صوت|سمع|عالي|واطي|وطي|قصر|علي(?:ه|ها)|طول|اذني",
    "mute": r"\b(?:un)?mute|sound|silen\w*|audio|quiet|صوت|ميوت|اكتم|كتم|صامت|سكت",
    "brightness": r"\bbright\w*|\bdim\w*|\bdark\w*|\bscreen|\blight|\bdisplay|\beyes?\b|سطوع|اضاء|إضاء|شاش|نور|ظلام|مظلم",
    "dark": r"\bdark|\bblack|\bnight|دارك|داكن|غامق|ليلي|اسود|أسود", "light": r"\blight|\bwhite|\bdark mode|لايت|فاتح|ابيض|أبيض|نهاري",
    "play": r"\b(?:play|resume|unpause|continue|start|go on)\b.*|كمل|شغل", "pause": r"\b(?:pause|stop|hold|freeze)\b|وقف|بوز|pause|سكت",
    "next": r"\b(?:next|skip|another|change|different|bored|hate)\b|التالي|بعده|غير|سكب|نكست|طوف|ملي", "previous": r"\b(?:previous|last|before|again|back)\b|السابق|قبل|رجع|ارجع",
    "scroll": r"\b(?:scroll\w*|down|up|top|bottom|below|lower|higher|end|beginning|further)\b|تحت|فوق|نزل|انزل|اطلع|طلع|صفح|سكرول|اخر|لاول|بداي",
    "zoom": r"\bzoom\w*|\btext|\bletters?|\bfont|\bpage|\bread\b|(?:^|\s|ال)زوم|الخط|خط\b|الكلام|صفح|^\W*(?:قربي|بعدي)\W*$",
    "newtab": r"\btab|تبويب|تاب", "closetab": r"\btab|\bpage|تبويب|تاب|صفح", "reopentab": r"^(?=.*(?:\btab|تبويب|تاب))(?=.*(?:\bback\b|\bre-?open|\brestore|\bclosed|\bundo|رجع|استرجع|سكرت|قفلت))", "nexttab": r"\btab|تبويب|تاب", "previoustab": r"\btab|تبويب|تاب",
    "reload": r"\b(?:re)?load|\brefresh|ريفرش|تحديث|حدث|تحميل", "back": r"\bback\b|\bprevious|ارجع|رجع|ورا|السابق", "forward": r"\bforward|قدام|بعدها",
    "copy": r"\bcop(?:y|ied)|انسخ|نسخ|كوبي", "paste": r"\bpaste|الصق|لصق|بيست", "undo": r"\bundo|\btake back|تراجع|الغ", "redo": r"\bredo|اعيد|أعيد", "save": r"\bsave|احفظ|حفظ|سيف", "selectall": r"\bselect|\bhighlight|\bcopy|حدد|ظلل|انسخ",
    "screenshot": r"\bscreen ?shot|\bcapture|\bpicture|\bgrab|صوري|سكرين ?شوت|screenshot|لقط|صوره|صورة", "lock": r"\block|قفل|اقفل|لوك|لوق",
    "close": r"\bwindow|\bthis|\bthat|\bit\b|نافذ|شباك|هذ|سكرها|سكريها|سكره|سكريه|قفليها|قفلها", "left": r"\bleft\b|\bother side|\bopposite|يسار|الثاني", "right": r"\bright\b(?! now| here| there| away)|\bother side|\bopposite|يمين|الثاني",
    "top": r"\btop\b|فوق", "bottom": r"\bbottom\b|تحت", "center": r"\bcent(?:er|re)|\bmiddle|وسط|النص", "fullscreen": r"\bfull|\bwhole|\bcover|\bfill|\bentire|فل|ملء|تملى|تملي|ملي|كامل|كل",
    "exit_fullscreen": r"\bfull|\bnormal window|فل|ملء|كامل", "maximize": r"\bmaxim|\bbig\w*|\blarge|كبر", "minimize": r"\bminimi|\bdock|\bhide|\bput (?:it|this) (?:down|away)|صغر|دوك|نزل", "next_display": r"\bscreen|\bmonitor|\bdisplay|شاش",
    "restore": r"\bwindow|نافذ"}.items()}
# Which way he meant: what he must have said for it, and what speaks against it.
WAYS = {k: (re.compile("(?i)" + a), re.compile("(?i)" + b) if b else None) for k, (a, b) in {
    "quit": (r"\b(?:clos\w*|quit\w*|kill\w*|shut\w*|exit|end|done|finished|rid|stop|off|no more|(?:don'?t|do not) (?:need|want)|can go|terminate)\b|سكر|قفل|طف|غلق|خلصت|(?:ما|مو) (?:عاد )?(?:ابي|ابغى|احتاج)|اطلعي من|شيل|فكي|فكني|وخر|close|quit", ""),
    "open": (r"\b(?:open\w*|launch|start|show|go|going|switch|need|want|wanna|get|give|let|let's|bring|pull|put|load|take|jump|back|fire|pop|hop|use|run\w*|see|look|throw|please)\b|فتح|شغل|ابي|ابغ|وري|وريني|طلع|روح|نروح|ود|جيب|خل|ادخل|دخل|احتاج|حول|رجع|ارجع|اشوف|اوبن|أوبن|open", ""),
    "volume up": (r"\b(?:up|louder|raise|hear|quiet|low|more|increase|crank|pump|boost)\b|رفع|زيد|علي|طول|كبر|واطي|ضعيف|قصير|سمع", r"\btoo loud|\bdown\b|\blower\b|\bquieter|\bless\b|قصري|نزل|وطي\b|خفف|اخفض|عالي|مرتفع"),
    "volume down": (r"\b(?:down|lower|loud|quieter|soft\w*|less|reduce|hurts?|blasting)\b|قصر|نزل|وطي|خفف|اخفض|عالي|مرتفع|قوي|مزعج|توجع", r"\blouder|\bturn (?:it|this|that) up|\braise|too quiet|رفع|زيد|واطي|ضعيف|قصير"),
    "brightness up": (r"\b(?:up|bright(?:er|en|ness)|more|raise|dim|dark|barely)\b|رفع|زيد|علي|نور|ظلام|مظلم", r"\btoo bright|\bdown\b|\bdarker|\blower|\bless\b|\bhurt|نزل|خفف|قصر|وطي|قوي|تعمي"),
    "brightness down": (r"\b(?:down|dim\w*|darker|lower|less|hurts?|blind\w*|burn\w*|too bright)\b|نزل|خفف|قصر|وطي|قوي|تعمي", r"\bbrighter|\btoo (?:dim|dark)|\bup\b|رفع|زيد|ظلام|مظلم")}.items()}
WINDOWS = {"left", "right", "top", "bottom", "center", "fullscreen", "exit_fullscreen", "maximize", "minimize", "next_display", "restore"}
A_WINDOW = re.compile(r"(?i)\bwindow|\bfull ?screen|\b(?:other|second|external|whole|entire) (?:screen|monitor|display)|\bmonitor|\bdock\b|\bmaximi|\bminimi|نافذ|شباك|فل سكرين|full screen|الشاشه|الشاشة")
MOVED = {"open", "window"}
TELLS = {"time": re.compile(r"(?i)time|clock|الساع|وقت"), "date": re.compile(r"(?i)\b(?:what|which) day\b|\bdate\b|تاريخ|(?:وش|ايش|كم|اي) اليوم|اليوم (?:وش|ايش|كم)"), "battery": re.compile(r"(?i)batter|charg|juice|plug|power|بطاري|شحن|شاحن")}


def spoken(step: Step) -> str:
    """A step in its small language: what the last command was."""
    a, o = step.args, step.op
    app = a.get("app") or a.get("name") or ""
    if o in ("open", "quit", "hide"):
        return f"{o} {app}".strip()
    if o == "window":
        return str(a.get("op", ""))
    if o in ("volume", "brightness"):
        return "mute" if a.get("mute") else f"{o} {'down' if (a.get('by') or 0) < 0 else 'up'}" if a.get("by") else o + " up"
    if o in ("media", "page"):
        return str(a.get("act", ""))
    return f"{o} {a.get('dir')}" if o in ("scroll", "zoom") else ""


def numbers(text: str) -> set[int]:
    """Every number he said, in digits or in words, in both languages."""
    words = instant.norm(text).split()
    return {n for k in (1, 2, 3) for i in range(len(words) - k + 1) if (n := instant._number(" ".join(words[i:i + k]).removesuffix("%"))) is not None}


def question(text: str, ctx: dict) -> str:
    last = [w for s in (ctx.get("last_steps") or []) if hasattr(s, "args") and (w := spoken(s))] if float(ctx.get("last_age") or 0) < 90 else []
    return f"front app: {ctx.get('front_app') or 'Finder'}\nlast command: {last[-1] if last else 'none'}\nhe says: {' '.join(text.split())}"


def _same(a: str, b: str) -> bool:
    x, y = actions.resolve(a), actions.resolve(b)
    return bool(x and y and x.name == y.name)


def stands(name: str, text: str, ctx: dict) -> bool:
    """This name is really in his sentence, or it is what the last command was about. A name the model made up is worth nothing."""
    words = re.findall(r"[\w'.]+", text)
    for n in (1, 2, 3):
        for i in range(len(words) - n + 1):
            part = " ".join(words[i:i + n])
            if _same(part, name) or n == 1 and part[:1] in "وفبل" and len(part) > 3 and _same(part[1:], name) or n == 1 and part.startswith("لل") and _same("ال" + part[2:], name):
                return True
    if float(ctx.get("last_age") or 0) < 90:
        return any(_same(str(s.args.get("app") or s.args.get("name") or ""), name) for s in ctx.get("last_steps") or [] if hasattr(s, "args"))
    return False


def proved(p: str, text: str, ctx: dict) -> bool:
    """He said something of this himself, or he goes on with what was done a moment ago ("more", "the other side")."""
    word = p.split()[0]
    recent = [s for s in ctx.get("last_steps") or [] if hasattr(s, "op")] if float(ctx.get("last_age") or 0) < 90 else []
    if word in WINDOWS and " " not in p and not A_WINDOW.search(text) and not any(s.op in MOVED for s in recent):
        return False                                     # "move to the right" may be about her, or about a drawing
    if p in {w for s in recent if (w := spoken(s))} and len(text.split()) <= 6:
        return True
    if way := WAYS.get(p) or WAYS.get(word):
        only = word == "open" and len(re.sub(r"(?i)لو سمحت\w*|بليز|تكفين|الحين|please|now|for me|[^\w\s]", " ", text).split()) <= 2      # "سفاري لو سمحتي": the name says it all
        if not only and not way[0].search(text) or way[1] and way[1].search(text):
            return False
    return word not in PROOF or bool(PROOF[word].search(text))


WHY = re.compile(r"(?i)^(?:i (?:hate|closed|love|like)|not feeling|letters?|heading|(?:the|this|that|these|those) \w+|my \w+|too|it'?s|i'?m|we'?re|(?:ال|هال)\w+|ما (?:[اأ]حتاج|[اأ]حب|عجبت\w+))\b(?!.*\b(?:said|says|told|asked|asks|called|named|means?|forgot|tried|if|when|whether)\b)")


def _no_order(text: str) -> bool:
    """A no, talk about somebody else, or a sentence that does not begin like an order (an app's name begins one too: "Safari, please")."""
    if NOT.search(text) or OTHERS.search(text):
        return True
    rest = SOFT.sub("", text.strip()).strip(" ,.!?،؟")
    if WHY.match(rest) and (last := SOFT.sub("", re.split(r"[,،.!]\s+", rest)[-1].strip())) != rest:
        rest = last                 # "I hate this song, next one": why he wants it, then the order itself
    return bool(rest) and not OPENS.match(rest) and not any(instant._target(" ".join(rest.split()[:k]).strip(" ,.!،"))[0] for k in (1, 2, 3))


def plan(out: str, text: str, lang: str, ctx: dict) -> list[Step] | None:
    """What the model said -> steps the quick rules stand for, or None: then it is Claude's."""
    out = out.strip().strip(".")
    if not out or out == "mind" or len(text.split()) > WORDS or _no_order(text) or LATER.search(text):
        return None
    parts = [p.strip() for p in out.split(",")]
    if BARE.search(text) or THAT_ONE.search(text) and any(p.startswith("scroll") for p in parts):
        return None
    if len(parts) > 4 or len(set(parts)) < len(parts):
        return None
    if not all(p.startswith("tell ") for p in parts) and (ASKS.search(text) or HER.search(text) or TALKS.search(text) or CLAUDES.search(text)):
        return None
    said, app = [], ""
    for p in parts:
        if not (app and p in WINDOWS) and not proved(p, text, ctx) or app and p in WINDOWS and not PROOF[p].search(text):
            return None
        if p.startswith("tell ") and not ((rx := TELLS.get(p[5:])) and rx.search(text)):
            return None
        if m := LEVEL.fullmatch(p):
            n = int(m[2])
            if n > 100 or not (n in numbers(text) or n in (0, 50, 100)):
                return None
            said.append(f"{m[1]} {n}")
        elif p in SAY:
            said.append(SAY[p].replace("{it}", "it" if app else "the window"))
        elif m := NAMED.fullmatch(p):
            if not stands(m[2], text, ctx) or not (t := actions.resolve(m[2])):
                return None
            if m[1] in ("open", "quit", "hide"):
                said.append(f"{m[1]} {t.name}")
                app = t.name if m[1] == "open" else app
            else:
                said.append(SAY[m[1]].replace("{it}", t.name))
        else:
            return None
    steps = instant.match(" and then ".join(said), "en", ctx)
    if not steps:
        return None
    if lang == "ar":
        steps = [Step(s.op, {**s.args, "lang": "ar"}) for s in steps]
    return steps


# ---- the process ------------------------------------------------------------------------------------------------
def fits(mac: hardware.Mac | None = None) -> str:
    """"" when this Mac can carry it, else why not."""
    mac = mac or hardware.this()
    if not mac.silicon:
        return "not Apple Silicon"
    if mac.memory < MIN_MEMORY:
        return f"only {mac.memory:.0f} GB of memory"
    return ""


def model_for(mac: hardware.Mac | None = None) -> Path:
    """The same model in two sizes: 640 MB, or 340 MB on a Mac with little memory (a little less sure of itself)."""
    mac = mac or hardware.this()
    small, whole = HOME / "model-small", HOME / "model"
    return small if small.is_dir() and (mac.memory < ROOMY or not whole.is_dir()) else whole


def _kind(s: Step) -> str:
    return " ".join(str(x) for x in (s.op, s.args.get("op") or s.args.get("act") or s.args.get("what")) if x)


class LocalMind:
    """think() never raises and never takes longer than WAIT."""

    def __init__(self, log=print, model: Path | None = None, python: Path | None = None, cmd: list[str] | None = None) -> None:
        self.log, self.model, self.python = log, model or model_for(), python or HOME.parent / "tts-venv/bin/python"
        self.cmd = cmd or [str(self.python), "-I", str(Path(__file__).with_name("local_server.py")), str(self.model)]
        self.p: subprocess.Popen | None = None
        self.ready, self.n, self.used, self.slow, self.began = False, 0, time.monotonic(), 0, -1e9
        self.idle = IDLE if hardware.this().memory > 18 else 300           # it is loaded again while he speaks, so on a smaller Mac it needn't wait in the memory
        self.box: queue.Queue = queue.Queue()
        self.lock, self.off = threading.Lock(), ""
        self.asked = self.did = 0
        self.last: tuple | None = None                    # (his words, command, when) of its last idea; only in memory, gone when she closes
        self.refused: set[str] = set()
        self.strikes: dict[str, int] = {}

    def start(self) -> bool:
        if self.p and self.p.poll() is None:
            return True
        self.off = fits() or ("" if self.model.is_dir() and self.python.exists() or self.cmd[0] != str(self.python) else "no model here")
        if not self.off and hardware.pressure() >= 4:         # only getting tight is no reason: without it every small order takes seconds (keeper.py weighs that)
            self.off = "the Mac is short of memory"
        if self.off:
            self.log(f"[local mind] off: {self.off}")
            return False
        self.ready, self.box, self.began = False, queue.Queue(), time.monotonic()
        try:
            self.p = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
        except OSError as e:
            self.off = type(e).__name__
            return False
        threading.Thread(target=self._read, args=(self.p, self.box), daemon=True).start()
        self.used = time.monotonic()
        return True

    def _read(self, p, box) -> None:
        for line in p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("ready"):
                self.ready = True
                self.log(f"[local mind] ready in {d.get('s')}s, {d.get('mb')} MB")
            else:
                box.put(d)
        if self.p is p:
            self.ready = False

    def stop(self) -> None:
        p, self.p, self.ready = self.p, None, False
        if p and p.poll() is None:
            try:
                p.stdin.close()
                p.wait(1.5)
            except Exception:
                p.kill()

    def look_after(self) -> None:
        """Every half minute or so: give the memory back when the Mac has none left or nobody asks. His next word brings it back."""
        if self.p and (hardware.pressure() >= 4 or time.monotonic() - self.used > self.idle):
            self.log("[local mind] resting: " + ("the Mac needs the memory" if time.monotonic() - self.used <= self.idle else "not needed for a while"))
            self.stop()

    def wake(self) -> None:
        """He has begun to talk: by the time he has finished it is there."""
        if self.off != "no model here" and not (self.p and self.p.poll() is None):
            threading.Thread(target=self.start, daemon=True).start()

    def ask(self, text: str, ctx: dict) -> tuple[str, float]:
        """Its raw words and how sure they are; ("", 0) when there is no answer in time."""
        with self.lock:
            self.used = time.monotonic()
            if not self.p or self.p.poll() is not None:
                if self.off != "no model here":
                    threading.Thread(target=self.start, daemon=True).start()      # ready for the next sentence
                return "", 0.0
            while not self.ready and self.p and self.p.poll() is None and time.monotonic() - self.began < 3.0 and time.monotonic() - self.used < 0.6:
                time.sleep(0.01)                          # nearly loaded: half a second here is less than the seconds Claude takes
            if not self.ready:
                return "", 0.0
            self.n += 1
            n, end = self.n, time.monotonic() + WAIT
            try:
                self.p.stdin.write(json.dumps({"id": n, "ask": question(text, ctx)}, ensure_ascii=False) + "\n")
                self.p.stdin.flush()
                while (left := end - time.monotonic()) > 0:
                    d = self.box.get(timeout=left)
                    if d.get("id") == n:
                        self.slow = 0
                        return str(d.get("out", "")), float(d.get("p") or 0)
            except queue.Empty:
                pass
            except (OSError, ValueError):
                self.ready = False
                return "", 0.0
            self.slow += 1
            if self.slow >= 3:                            # this Mac is too busy for it now: stop asking, so that he never waits for nothing
                self.log("[local mind] too slow three times in a row: resting")
                threading.Thread(target=self.stop, daemon=True).start()
                self.slow = 0
            return "", 0.0

    def heard(self, text: str) -> bool:
        """Every sentence of his. A "no" right after her own idea counts against it: that sentence goes to Claude from now on, and so does a command
        that was wrong twice. What really happened decides, not how sure the model says it is."""
        last, self.last = self.last, None
        if not last or time.monotonic() - last[2] > SOON or not NO.search(text.strip()):
            return False
        self.refused.add(last[0])
        self.strikes[last[1]] = n = self.strikes.get(last[1], 0) + 1
        self.log(f"[local mind] that was wrong for him: {last[1]} ({n}x)" + (", left to Claude from now on" if n >= STRIKES else ""))
        return True

    def think(self, text: str, lang: str, ctx: dict) -> list[Step] | None:
        try:
            if (said := " ".join(re.findall(r"\w+", text.lower()))) in self.refused:
                return None
            if len(text.split()) > WORDS or _no_order(text) or LATER.search(text):
                return None
            if (w := WANTS.fullmatch(text.strip())) and (got := instant.match("افتحي " + w[1], "ar", ctx)) and [s.op for s in got] == ["open"]:
                self.last = (said, "open", time.monotonic())            # "I want Spotify" is no question for a model: it once said quit
                return got
            out, p = self.ask(text, ctx)
            steps = plan(out, text, lang, ctx) if out and p >= SURE else None
            self.asked += 1
            if steps and any(self.strikes.get(k, 0) >= STRIKES for k in map(_kind, steps)):
                return None
            self.did += bool(steps)
            if steps:
                self.last = (said, _kind(steps[0]), time.monotonic())
            return steps
        except Exception as e:
            self.log(f"[local mind] {type(e).__name__}: {e}")
            return None
