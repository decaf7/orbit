"""A small language model on this Mac that turns a sentence into commands for the Mac.

A sentence goes to the quick rules (instant.py) first, then here, then to Claude. The model answers in about 50 ms and never acts. It names commands from a
closed list, and every name in them must stand in the user's sentence or be what the last command was about. The quick rules then read the command like the
user's own words, so there is one way to act and one set of checks. What does not pass goes to Claude, and so does everything when there is no model, no memory
for it or no answer in time.

install.py brings it (`BRAIN`)."""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import actions
import hardware
import instant
import quick_answers
from actions import Step

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "localmind"
PATIENT = 1.5            # seconds to wait when there is no Claude to give the sentence to
SETTLED = 300.0          # seconds in memory after which an answer in time shows that this Mac can do it
WAIT = 0.35              # seconds; after that Claude gets the sentence
WAIT_SLOW = 0.7          # on a chip that is slower with every answer; Claude would take seconds
SURE = 0.5               # how likely its words must be
ROOMY = 12.0             # GB in the Mac from which the bigger copy is used
MIN_MEMORY = 7.5         # GB in the Mac; with less there is no local model
BEFORE = ".before"       # install.py keeps the previous model under this name
TRUST, TRUSTED = 3 * 86400.0, 10        # seconds the previous model is kept, and right ideas in a row without a "no", before it is deleted
IDLE = 1800.0            # seconds without a question before the memory is given back
STUCK = 90.0            # seconds after which a start counts as hung
WORDS = 18
SOON = 12.0              # seconds in which "no, not that" is about what she just did
STRIKES = 2              # wrong this often since she started: the command goes to Claude
NO = re.compile(r"(?i)^(?:(?:hey|oh|oops|orbit|اوه|يا)[ ,]+)*(?:no+\b|nope|wrong|not (?:that|this|what)|that'?s (?:wrong|not)|i (?:didn'?t|did not) (?:say|ask|mean|want)|undo|لا\b|لالا|غلط|مو (?:هذا|هذي|كذا)|ما (?:قلت|ابي|أبي|ابغى|أبغى|طلبت))")

# "No, a bit more" and "not that much" ask for another amount of the right thing. They don't count as a wrong answer.
_AMOUNT = r"(?:more|less|louder|quieter|softer|lower|higher|brighter|darker|further|bigger|smaller|faster|slower|[اأ]كثر|[اأ]قل|[اأ]على|[اأ]وطى|كمان|زياد[ةه])"
ONLY_LESS = re.compile(rf"(?i)^\W*(?:(?:hey|oh|orbit|no+|nope|لا)\W+)*(?:not (?:that|so|too|quite) (?:much|far|loud|quiet|low|high|bright|dark|big|small|fast|slow)|(?:(?:even|still|just|much|way|a|little|bit|touch|tad|lot|شوي) )*{_AMOUNT}(?: (?:than that|again|still|please|now|شوي|بعد))*)\W*$")

# ---- its commands ----
# command -> the plain sentence the quick rules read. {it} is the window meant: "it" right after an app was opened in the same breath.
SAY = {"close": "close the window", "left": "move {it} to the left", "right": "move {it} to the right", "top": "move {it} to the top half", "bottom": "move {it} to the bottom half", "center": "move {it} to the center",
       "fullscreen": "make {it} full screen", "exit_fullscreen": "exit full screen", "maximize": "maximize {it}", "minimize": "minimize {it}", "next_display": "move {it} to the other screen",
       "restore": "restore the window", "volume up": "volume up", "volume down": "volume down", "mute": "mute", "unmute": "unmute", "brightness up": "brightness up", "brightness down": "brightness down",
       "dark": "dark mode", "light": "light mode", "play": "resume the music", "pause": "pause the music", "next": "next song", "previous": "previous song", "scroll up": "scroll up", "scroll down": "scroll down",
       "scroll top": "scroll to the top", "scroll bottom": "scroll to the bottom", "zoom in": "zoom in", "zoom out": "zoom out", "newtab": "new tab", "closetab": "close this tab", "reopentab": "reopen the last tab",
       "nexttab": "next tab", "previoustab": "previous tab", "reload": "reload the page", "back": "go back", "forward": "go forward", "copy": "copy", "paste": "paste", "undo": "undo", "redo": "redo", "save": "save",
       "selectall": "select all", "screenshot": "take a screenshot", "lock": "lock the screen", "tell time": "what time is it", "tell date": "what day is it today", "tell battery": "how much battery is left",
       "tell weather": "what's the weather", "tell rain": "will it rain today", "tell song": "what song is this", "tell space": "how much space is left", "song any": "play a song",
       "wifi on": "turn wifi on", "wifi off": "turn wifi off", "numbers on": "show numbers", "numbers off": "hide numbers",
       "topleft": "move {it} to the top left corner", "topright": "move {it} to the top right corner", "bottomleft": "move {it} to the bottom left corner", "bottomright": "move {it} to the bottom right corner",
       "bigger": "make {it} bigger", "smaller": "make {it} smaller", "nudge left": "move {it} left a little", "nudge right": "move {it} right a little", "nudge up": "move {it} up a little", "nudge down": "move {it} down a little",
       "desktop": "show the desktop", "newwindow": "new window", "addressbar": "address bar", "findbar": "find on this page", "zoom reset": "reset the zoom", "another song": "play a different song", "coin": "flip a coin", "dice": "roll a dice",
       "subtitles on": "turn on the subtitles", "subtitles off": "turn off the subtitles", "skip intro": "skip the intro", "sleep mac": "put the mac to sleep", "check setup": "check your setup",
       "shake": "shake {it}", "wiggle": "wiggle {it}", "bounce": "bounce {it}", "circle": "spin {it}", "roam": "keep moving {it}", "takeback": "take that back", "lasttab": "go to the last tab", "her song": "play your favorite song",
       "tell weather tomorrow": "what's the weather tomorrow", "tell rain tomorrow": "will it rain tomorrow", "scroll slow down": "keep scrolling down slowly", "scroll slow up": "keep scrolling up slowly", "scroll on": "keep scrolling"}
KEYS = {"escape": r"esc|اسكيب|هروب", "space": r"\bspace|سبيس|مساف", "tab": r"\btab|تاب", "up": r"\bup\b|فوق", "down": r"\bdown\b|تحت", "left": r"\bleft\b|يسار", "right": r"\bright\b|يمين", "page up": r"page up|بيج اب", "page down": r"page down|بيج داون"}
SAY |= {f"key {k}": f"press {k}" for k in KEYS}
# how much of it: "a bit louder", "much louder"
SAY |= {f"{k} {a}": f"{v} a {a}" for k, v in {"volume up": "turn it up", "volume down": "turn it down", "brightness up": "brightness up", "brightness down": "brightness down", "scroll up": "scroll up", "scroll down": "scroll down"}.items() for a in ("little", "lot")}
MUCH = {"little": re.compile(r"(?i)\b(?:little|bit|tad|touch|slightly|smidge|hair|notch|tiny)\b|شوي|قليل|بسيط"), "lot": re.compile(r"(?i)\blot\b|\bmuch\b|\bway\b|\bfar\b|really|كثير|واجد|مر[ةه]|بقو[ةه]")}
MOVES = ("left", "right", "top", "bottom", "center", "fullscreen", "maximize", "minimize", "next_display")
NAMED = re.compile(rf"(open|quit|hide|{'|'.join(MOVES)}) (.{{1,40}})")
LEVEL = re.compile(r"(volume|brightness) (\d{1,3})")
TAB, PANE, AGAIN = re.compile(r"tab ([1-9])"), re.compile(r"settings (\w+)"), re.compile(r"restart (.{1,40})")
TIMER = re.compile(r"timer (\d{1,4})([smh])(?:: (.{1,80}))?")
# Commands that carry the user's own words: a song, a search, the name of a button, text to type. The model may repeat them but not add any.
CARRY = re.compile(r"(song|video|google|youtube|press|type|where|calc|weather): (.{1,120})")
BY = re.compile(r"(volume|brightness) ([+-]\d{1,2})")                              # "up by ten"
SEEK, SPEED, SITETAB, PICK = re.compile(r"seek (-?\d{1,4})"), re.compile(r"speed (\d(?:\.\d{1,2})?)"), re.compile(r"(showtab|closetab) (.{1,40})"), re.compile(r"pick (\d{1,2})")

# ---- what is never its business ----
NOT = re.compile(r"(?i)\b(?:mind|you|please|to) not\b|\b(?:would|do) you mind (?:the|an?|my|this|that|if)\b|\b(?:do ?n[o']?t|never|without|didn'?t|won'?t|shouldn'?t|wouldn'?t)\b|(?:^|\s)(?:لا|ولا)\s*ت\w+|(?:^|\s)(?:مو|بدون|من غير)\s")
OTHERS = re.compile(     # about somebody else: "she wants to close it but she can't", "I told him to open Safari", "أمي تبي تفتح"
    r"(?i)\b(?:he|she|they|people|someone|somebody|everyone|everybody|nobody)(?:'(?:s|d|re|ll)|s|d)? (?:\w+ )?(?:wants?|wanted|needs?|needed|tr(?:y|ies|ied|ying)|likes?|asks?|asked|told|tells|says?|said|thinks?|can(?:'?t)?|could\w*|is|was|are|were|has|have|had|keeps?|always|used)\b|"
    r"\bmy (?:\w+ )?\w+ (?:wants?|wanted|asks?|asked|told|tells|says?|said|tried|tries|thinks?|likes?)\b|"
    r"\b(?:tell|told|ask|asked|made|helped?|let|wants?|wanted|saw|heard|watched) (?:him|her|them|someone|somebody|everyone|people|my (?!mac\b|computer\b)\w+)\b|"
    r"(?:^|\s)(?:قلت|طلبت|خليت|علمت|ساعدت|قال|قالت|قالوا|يقول|تقول)\s*(?:له|لها|لهم|لي|منه|منها|منهم|ه|ها)(?:\s|$)|"
    r"(?:^|\s)(?:هو|هي|هم|[اأ]مي|[اأ]بوي|[اأ]خوي|[اأ]ختي|خويي|صديقي|صاحبي)\s+(?:ي|ت|قال|طلب|حاول|راح|كان)\w*")
# Only what begins like an order may act. That is safer than a list of traps: "I forgot to…", "is it bad to…", "let me … myself", "ما أبيك…" and wordings nobody
# thought of go to Claude.
SOFT = re.compile(r"(?i)^(?:(?:please|pls|okay|ok|orbit|hey|hi|now|just|alright|all right|right(?=,)|yeah|yes|yep|so|u+m+|u+h+|quickly|quick|and|then|also|oh|well|hmm+|sorry|actually|wait|perfect|great|good|nice|cool|thanks|thank you|"
    r"can you|could you|would you|will you|can i|could i|may i|can we|let'?s|go ahead and|do me a favou?r and|i (?:want|need) you to|i'?d like you to|you can|"
    r"[اإ]ذا ما عليك [اأ]مر|لو سمحتي?|من فضلك|والحين|بليز|يلا|طيب|[أا]وربت|الحين|ممكن|بس|تكفين|[اأ]وكي|[اأ]يه|تمام|زين|حلو|شكرا|يا|و|نروح|تقدرين|[اأ]بيك|[اأ]بغاك|عاد)(?:[\s,،.!?؟-]+|$))+")
OPENS = re.compile(
    r"(?i)^\W*(?:(?:re)?open|fire up|launch|start|run|load|put|set|make|get|bring|pull|go|move|switch|swap|turn|crank|pump|raise|lower|drop|reduce|increase|decrease|bump|dim|brighten|darken|close|shut|quit|exit|kill|terminate|end|leave|hide|minimi[sz]e|maximi[sz]e|"
    r"let (?:this|that|the|it)\b|tuck|snap|slide|shift|throw|stick|push|drag|dock|cent(?:er|re)|expand|enlarge|shrink|blow|fill|copy|cut|paste|duplicate|save|select|highlight|undo|redo|take|grab|capture|snapshot|screenshot|screen ?shot|lock|sleep|mute|unmute|silence|hush|pause|unpause|freeze|"
    r"play|resume|continue|keep|skip|jump|hop|flip|scroll|zoom|page|refresh|reload|show|give|pop|bye|goodbye|hit|use|ditch|dismiss|clear|restore|unhide|return|step|cycle|visit|check|tell|do (?:that|it|a|the|another|this)|"
    r"stop(?! \w+ing\b)|"                                              # "stop trying to…" is no order for the Mac
    r"next|previous|prev|last|first|back|forward|even|another|other|new|full|half|left|right|middle|top|bottom|up|down|more|less|louder|quieter|softer|brighter|dimmer|darker|bigger|smaller|higher|faster|again|once more|one more|a (?:bit|little|tad|touch|smidge|hair|notch|new|tiny|lot|screenshot)|"
    r"change|reverse|cancel|further|escape|look at your|drop|where(?:'?s| is| are)? (?:the |that )?(?:[\w'-]+ ){0,3}(?:button|icon|menu|field|box|bar|tab|switch|slider|checkbox|arrow|link)\b|how about|no more (?=\S+(?: \S+)? for (?:now|today)\b)|could we|i'?m in the mood for|"
    r"وينه? (?:ال)?(?:زر|[اأ]يقون|خيار|خان|قائم|شريط)|(?:ال)?[اإ]عدادات|لقط[ةه]|سكرين ?شوت|سلاك|و?(?:هذا|هذي) بعد|لا[ ،,]+(?:لا[ ،,]+)*(?=\S+ي)|لسا|"
    r"nudge|knock|scoot|shove|toss|slow|speed up|lose the|back to|get past|way (?:louder|quieter|brighter|darker|dimmer|bigger|smaller|up|down)|can (?:this|the) (?:window|screen|text|page|volume|sound|font)|heads or tails|(?:upper|lower)|captions|"
    r"volume|brightness|sound|audio|music|screen|window|tab|battery|dark|light|max(?:imum)?|min(?:imum)?|too|way too|much|all|as (?:loud|bright|big|dark|low|high|far)|still too|"
    r"the (?:other|next|previous|last|first|new|same|volume|sound|audio|music|song|track|brightness|light|screen|display|window|tab|page|browser|time|date|battery|app|text|font|left|right|top|bottom|mac)|"
    r"my (?:ears?|eyes?|volume|sound|screen|battery|mac|window|browser|music)|(?:it|that|this)(?:'?s| is) (?:\w+ )?(?:too|so|very|loud|quiet|low|dark|bright|dim|small|tiny|big|deafening|blinding)|"
    r"the (?:second|third|fourth|fifth|sixth|seventh|eighth|ninth|\d) tab|search|google|look (?:up|for)\b|find|type|write|click|press|tap|choose|remind|watch|listen to|restart|relaunch|timer|countdown|weather|wi-?fi|settings|rewind|fast forward|shake|wiggle|jiggle|bounce|spin|circle|reset|address|surprise|undo|revert|speed|double speed|normal speed|half speed|subtitles?|captions?|flip|roll|where'?s? (?:is )?the \w+(?: \w+)? button|what(?:'?s| is) (?:\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|a hundred|half)\b)|how much is \d|calculate|where do i (?:find|click|press|tap)|put|number|show|will it (?:rain|be)|is it (?:going to|gonna) rain|"
    r"(?:how(?:'?s| is) (?:it|the weather)(?: looking| like)? (?:out|in)|what(?:'?s| is) it like (?:out|in)|what will the weather|(?:tomorrow'?s|today'?s) weather|any rain|(?:what'?s|how'?s) the (?:temperature|forecast))|(?:كيف|وش|شلون) (?:ال)?(?:جو|طقس|حرار)|(?:ب?تمطر|بيمطر|يمطر)|فيه مطر|وين (?:زر|ال?زر|خان[ةه]|صندوق)|رقم(?=\s)|كم (?:\d|\w+ (?:ضرب|زايد|زائد|ناقص|تقسيم|في|على)\b)|"
    r"what'?s (?:the )?(?:weather|playing|this song)|what song|(?:who|what) is (?:singing|playing)|how(?:'?s| is) the weather|how (?:hot|cold)|how much (?:space|room|storage)|"
    r"i (?:just )?(?:want|need|wanna)\b|i'?d (?:like|love|prefer|rather have)\b|you got the time|night mode|no sound\b|i(?:'?m| am) (?:all |so )?(?:done|finished|through|bored|tired|sick)\b|i (?:can'?t|cannot|can ?(?:barely|hardly|not)) (?:hear|see|read)\b|"
    r"what'?s (?:the|today'?s|my) (?:time|date|day|battery)|what (?:time|day|date)|how(?:'?s| is) (?:the|my) battery|how much (?:battery|charge|power|juice)|someone|"
    r"(?:[اأ]ب[يغ]\w*|ودي|[اأ]حتاج|محتاج[ةه]?)(?=\s)|ما (?=[اأ](?:سمع|شوف)|عاد|له|[اأ]ب[يغ]\w* .*خلاص)|"
    r"(?![اأ](?:مي|بوي|خوي|ختي)\b|لي\b|اللي\b|خويي\b|صديقي\b|صاحبي\b|يعني\b)\w{2,}ي(?:ه|ها|ني|نا|هم|لي)?(?=[\s,،.!؟]|$)|"      # an order to her ends in ي: افتحي، سكريها، ودني
    r"(?:افتح|سكر|قفل|اقفل|شغل|وقف|ارفع|نزل|طلع|كبر|صغر|رجع|ارجع|حط|خل|خلها|روح|زيد|زد|قلل|خفف|انسخ|الصق|احفظ|حدد|حدث|اكتم|انقل|اخفي|خذ|صور|الغ|الغي|تراجع|كمل|بدل|غير|ود|جيب|هات|ابحث|دور|اكتب|قدم|تخط|نوم|طوف|سو|شيل|احسب|هز|رج|نطط|لف|حرك|صفر|اضغط|دوس|اختار|سمع|فك|انزل|اطلع|ادخل|ودني|خلينا|لقط|سيف)(?:ه|ها)?(?=[\s,،.!؟]|$)|"
    r"ت\w+ين(?:ها|ه|ي|لي)?(?=\s|$)|"
    r"ال(?:تبويب|تاب|صفح[ةه]|صوت|سطوع|[اإ]ضاء[ةه]|نور|شاش[ةه]|بطاري[ةه]|ساع[ةه]|وقت|[اأ]غني[ةه]|موسيق[ىا]|طرف|ناف[ذد][ةه]|تالي|سابق|وضع|ثاني|يوم|تاريخ|ماك|جه[ةه]|كلام)|"
    r"(?:تبويب|تاب|شاش[ةه]|صوت|سطوع|فوق|تحت|يمين|يسار|على|شوي|بعد|مر[ةه]|[اأ]كثر|[اأ]قل|[اأ]على|[اأ]وطى|نص|ملء|فل|دارك|لايت|سكرين|ريفرش|نكست|سكب|بوز|صامت|بسرع[ةه]|قدام|ورا|كم|راسي|[اأ]ذني|عيوني|عيني|خلاص|خلصت|خلصنا|مليت|ملينا|عندي|في[هة]|جديد[ةه]?|ثاني[ةه]?|كبيره?|مظلم|غامق|عالي|واطي)(?=\s|[,،.!؟]|$))")
LISTEN = re.compile(r"^(\W*(?:(?:[أا]وربت|طيب|يلا|يا)[\s،,]+)*)[اأ]?سمعي?[\s،,]+(?=\S+\s+\S)(?!(?:ال)?(?:[اأ]غني|موسيق|سور|قر[اآ]ن|بودكاست))")        # "listen, ..." opens a sentence and asks for no music
BARE = re.compile(r"(?i)^\W*(?:pause|stop|wait|وقفي?|انتظري?|خلاص)\W*$")           # said to her, not to the music; the dialogue handles it
WANTS = re.compile(r"(?:(?:طيب|يلا|ممكن|الحين|لو سمحتي?|أوربت|اوربت|بس)[،,]? )*(?:ابي|أبي|ابغى|أبغى|ابغي|أبغي|ودي)(?: (?:افتح|أفتح|ادخل|أدخل|اروح|أروح))?(?: على| ل)? ?(?:ب(?=سبوت|سفاري|يوتيوب))?(\S+?(?: \S+?)?)(?: (?:الحين|بسرعة|طيب|لو سمحتي?))*[.!؟]?")
THAT_ONE = re.compile(r"(?:^|\s)(?:نزلي?|طلعي?|ارفعي?)ها(?:\s|$)")                      # "نزليها" moves a thing, not the page
LATER = re.compile(r"(?i)\b(?:as soon as|if|when|whenever|once|after|before|until|till|later|tomorrow|tonight|yesterday|earlier|at (?:noon|midnight|(?:\d{1,2}|[a-z]+)(?: ?o'?clock| ?[ap]m|:\d\d))|in (?:a|an|\w+) (?:second|minute|hour|bit)s?|every|remind|timer|alarm)\b|(?:^|\s)(?:اذا(?!ن)|إذا|لو(?! سمح|ك)|لما|بعد (?!شوي$)\w+|قبل|بكره|بكرة|امس|أمس|ذكر\w+|كل ما|لين(?!ك)|بعدين (?:نـ?|ا))")
ASKS = re.compile(r"(?i)^\W*(?:(?:so|and|but|hey|okay|ok|wait|orbit)\W+)*(?:why|how (?!much|low|dark|bright)|who|where|did|does|was|were|should|which|have you|are you|is (?!my|the (?:mac|battery))|what(?!'?s? (?:time|day|is|the|my|'s)\b)|لي[هش]|كيف|مين|وين|متى|هل)\b")
HER = re.compile(r"(?i)\b(?:yourself|your|you'?re|youre|u r)\b|نفسك|صوتك|يدك|يدينك|شكلك|مكانك|وجهك|لونك|حجمك")                       # "mute yourself", "رجعي مكانك"
# Work only Claude can do. When it stands beside an order, Claude gets the whole sentence.
CLAUDES = re.compile(r"(?i)\btell me (?:about|more|why)\b|\b(?:send|write|search|find|text (?:my|him|her|\w+ that)|reply|call|draw|delete|remind|message (?:my|him|her)|post|buy|type|click|press|explain|translate|summari[sz]e)\b|ارسل|أرسل|اكتب|أكتب|ابحث|دوري|ردي|كلمي|ارسم|احذف|امسح|قولي|اضغط|ترجم|لخص|اقري|انشري|اشتري|ادفعي|وافقي|حولي (?:ال)?(?:فلوس|مبلغ)")
TALKS = re.compile(r"(?i)\bcan you (?:still )?(?:see|hear|listen|feel|tell|believe|talk|speak|imagine)|\bI(?:'?m| am) (?:gonna|going to|about to|just)|\bI (?:just(?! (?:want|need)\b)|already|was(?! (?:on|at|in|reading)\W*$)|almost|used|will|had|have)\b|(?:^|\s)(?:شو|وش|ايش|إيش|ليش|ليه|كيف|مين|وين|يعني|راح|كنت|كان|كانت)(?:\s|$)")
# The words an order must have. The model may guess, but something of the command must have been said.
PROOF = {k: re.compile("(?i)" + v) for k, v in {
    "volume": r"\b(?:sound|volume|loud\w*|quiet\w*|hear|noise|noisy|ears?|audio|turn (?:it|this|that) (?:up|down)|(?:music|song|video) (?:\w+ )?(?:up|down)|crank|soft\w*)\b|صوت|سمع|عالي|واطي|وطي|قصر|علي(?:ه|ها)|(?<!على )(?<!علي )طول|اذني",
    "mute": r"\b(?:un)?mute|sound|silen\w*|audio|quiet|صوت|ميوت|اكتم|كتم|صامت|سكت",
    "brightness": r"\bbright\w*|\bdim\w*|\bdark\w*|\bscreen|\blight|\bdisplay|\beyes?\b|سطوع|اضاء|إضاء|شاش|نور|ظلام|مظلم",
    "dark": r"\bdark|\bblack|\bnight|دارك|داكن|غامق|ليلي|اسود|أسود", "light": r"\blight|\bwhite|\bdark mode|لايت|فاتح|ابيض|أبيض|نهاري",
    "play": r"\b(?:play|resume|unpause|continue|start|go on)\b.*|كمل|(?<!ال)(?<!من )(?<!في )(?<!حفظي )شغل", "pause": r"\b(?:pause|stop|hold|freeze)\b|وقف|بوز|pause|سكت",
    "next": r"\b(?:next|skip|another(?! (?:city|country|day|time|house|job|way|place|person|man|woman|look|coffee|cup)\b)|change|different|bored|hate)\b|\b(?:sick|tired|enough) of (?:this|that) (?:song|track|tune|music|one)\b|التالي|بعده|(?<!ص)غير|سكب|نكست|طوف|تخط|(?:(?<!ك)ملي|زهقت|طفشت)\w*\b(?! من (?!ه?ال(?:[اأ]غني|موسيق|song)|هذ))", "previous": r"\b(?:previous|last|before|again|back)\b|السابق|قبل|رجع|ارجع",
    "scroll": r"\b(?:scroll\w*|down|up|top|bottom|below|lower|higher|end|beginning|further|start of (?:the|this) (?:page|article|site|document))\b|تحت|فوق|نزل|انزل|اطلع|طلع|صفح|سكرول|اخر|لاول|بداي",
    "zoom": r"\bzoom\w*|\btext|\bletters?|\bfont|\bpage\b|\bread\b|(?:^|\s|ال|لل)زوم|الخط|خط\b|الكلام|صفح|^\W*(?:قربي|بعدي)\W*$",
    "newtab": r"\btab|تبويب|تاب", "reopentab": r"^(?=.*(?:\btab|تبويب|تاب))(?=.*(?:\bback\b|\bre-?open|\brestore|\bclosed|\bundo|رجع|استرجع|سكرت|قفلت))", "nexttab": r"\btab|تبويب|تاب", "previoustab": r"\btab|تبويب|تاب",
    "reload": r"\b(?:re)?load|\brefresh|ريفرش|تحديث|حدث|تحميل", "back": r"\bback\b(?! then)|\bprevious|ارجع|رجع|(?<!\w)(?:ال|لل?)?ورا(?!\w)|السابق", "forward": r"\bforward|قدام|بعدها",
    "copy": r"\bcop(?:y|ied)|انسخ|نسخ|كوبي", "paste": r"\bpaste|الصق|لصق|بيست", "undo": r"\bundo\b|\btake back|تراجع|(?<!\w)و?[اإ]?الغ(?:[يى](?:ه|ها)?|ا|اء|ه)?(?!\w)", "redo": r"\bredo|[اأ]عيد(?!ي? (?:تشغيل|تحميل))", "save": r"\bsave|احفظ|حفظ|سيف", "selectall": r"\bselect|\bhighlight|\bcopy|حدد|ظلل|انسخ",
    "screenshot": r"\bscreen ?shot|\bcapture|\bpicture|\bgrab|صوري|سكرين ?شوت|screenshot|لقط|صوره|صورة", "lock": r"\block|قفل|اقفل|(?<!\w)(?:ال)?لو[كق](?!\w)",
    "close": r"\bwindow|\bthis|\bthat|\bit\b|نافذ|شباك|هذ|سكرها|سكريها|سكره|سكريه|قفليها|قفلها", "left": r"\bleft\b|\bother side|\bopposite|يسار|الثاني", "right": r"\bright\b(?! now| here| there| away)|\bother side|\bopposite|يمين|الثاني",
    "top": r"\btop\b|\bupper half|فوق", "bottom": r"\bbottom\b|\blower half|تحت", "center": r"\bcent(?:er|re)|\bmiddle|وسط|النص", "fullscreen": r"\bfull|\bwhole|\bcover|\bfill|\bentire|فل|ملء|تملى|تملي|ملي|كامل|كل",
    "exit_fullscreen": r"\bfull|\bnormal window|فل|ملء|كامل", "maximize": r"\bmaxim|\bbig\w*|\blarge|كبر", "minimize": r"\bminimi|\bdock|\bhide|\bput (?:it|this) (?:down|away)|\bout of (?:my|the) (?:way|face)|[اأ]?بعدي|وخر|صغر|دوك|نزل", "next_display": r"\bscreen|\bmonitor|\bdisplay|شاش",
    "restore": r"\bwindow|نافذ",
    "song": r"\b(?:play\w*|(?:put|throw) on|listen|hear|song|music|track|album|spotify)\b|(?<!ال)(?<!من )(?<!في )(?<!حفظي )شغل|حط|اغني|أغني|سمع|موسيق", "video": r"\b(?:videos?|youtube|watch|clips?)\b|مقطع|مقاطع|فيديو|يوتيوب",
    "google": r"\b(?:search\w*|google|look (?:up|for)|find)\b|ابحث|بحث|(?<!ال)دور|قوقل|جوجل", "youtube": r"\byoutube|يوتيوب",
    "press": r"\b(?:open|click|press|tap|hit|go|choose|select|pick|take me)\b|فتح|اضغط|ضغط|دوس|اختار|روح|ادخل|كبس", "type": r"\b(?:type|write)\b|[اأت]كتب",
    "timer": r"\b(?:timer|countdown|remind|alert|tell me|wake)\b|مؤقت|موقت|تايمر|ذكر|نبه", "settings": r"\b(?:settings?|preferences)\b|اعداد|إعداد|ضبط",
    "restart": r"\bopen (?:it|that) (?:back(?: up)?|up again|again)\b|رجعي [اأ]?فتحي?|\b(?:restart|relaunch|re-?open|again)\b|شغلي?ه? من جديد|(?<!\w)ت?[اأ]?عيد|اعيد|أعيد|عاد[ةه] تشغيل|ريستارت|رستر", "wifi": r"\bwi-?fi\b|واي ?فاي", "numbers": r"\bnumbers?\b|ارقام|أرقام|رقمي",
    "topleft": r"(?=.*(?:top|upper|فوق))(?=.*(?:left|يسار))", "topright": r"(?=.*(?:top|upper|فوق))(?=.*(?:right|يمين))", "bottomleft": r"(?=.*(?:bottom|lower|تحت))(?=.*(?:left|يسار))", "bottomright": r"(?=.*(?:bottom|lower|تحت))(?=.*(?:right|يمين))",
    "bigger": r"\b(?:bigger|larger|wider|grow|enlarge|expand)\b|كبر|اكبر|أكبر|وسع", "smaller": r"\b(?:smaller|shrink|narrower)\b|صغر|اصغر|أصغر", "nudge": r"\b(?:left|right|up|down)\b|يمين|يسار|فوق|تحت|ارفع|نزل",
    "shake": r"\bshak|\bjiggle|هز|رج", "wiggle": r"\bwiggl|\bjiggl|هز", "bounce": r"\bbounc|\bjump|نطط", "circle": r"\bcircle|\bspin|\bround|لف|دور|دائر|داير", "roam": r"\b(?:keep|non ?stop|around|moving)\b|حرك|استمر|كمل",
    "takeback": r"\b(?:back|undo|revert|reverse|was|before|cancel)\b|رجع|(?<!\w)و?[اإ]?الغ[يى]?(?:ه|ها)?(?!\w)|تراجع|زي ما|مثل ما|(?<!\w)قبل", "lasttab": r"\blast tab|اخر (?:تاب|تبويب)|آخر (?:تاب|تبويب)", "her": r"\byour?\b|surprise|ذوقك|كيفك|بالك|مزاجك|تحبي|المفضل",
    "key": r"\b(?:press|hit|push|key|button|tap)\b|اضغط|دوس|زر|كبس", "pick": r"\d|\bnumber|رقم", "desktop": r"\bdesktop|\bhide (?:everything|all)|\bminimi[sz]e (?:everything|all)|سطح المكتب|كل شي|كل النوافذ", "newwindow": r"\bwindow|نافذ", "addressbar": r"address|url|عنوان|الرابط", "findbar": r"\bfind\b|search|ابحث|بحث|(?<!ال)دور",
    "another": r"\b(?:another(?! (?:city|country|day|time|house|job|way|place|person|man|woman|look|coffee|cup)\b)|other|different|else|change|switch)\b|ثاني|غير|بدل", "coin": r"\b(?:flip|toss)\b|\bheads or tails|عمل[ةه]|قرع[ةه]", "dice": r"\bdic?e\b|نرد|زهر", "subtitles": r"subtitle|caption|ترجم|سبتايتل", "skip": r"\b(?:intro|opening|recap|ads?|advert\w*|commercials?)\b|مقدم|انترو|اعلان|إعلان",
    "sleep": r"\b(?:mac\w*|computer|laptop|machine)\b|ماك|جهاز|لابتوب|كمبيوتر", "check": r"set ?up|missing|connected|install|ناقص|جاهز|الاعداد|الربط", "where": r"\bwhere|\bfind\b|\bpoint\b|\bshow\b|(?<!\w)و?[وف]ين",
    "calc": r"\d|plus|minus|times|divided|percent|زائد|ناقص|ضرب|تقسيم|بالمي[ةه]|(?<!\w)في(?!\w)", "weather": r"weather|\brain|\bhot\b|\bcold\b|temperature|outside|الجو(?!\w)|طقس|(?<!\w)(?:ال)?(?:حرار|بارد|(?:حر|برد)(?!\w))", "seek": r"\b(?:skip|jump|go|back|forward|rewind|ahead|move)\b|قدم|رجع|ارجع|طوف|نط",
    "speed": r"\bspeed|\bfaster|\bslower|\d ?x\b|سرع", "showtab": r"\btab|تاب|تبويب", "closetab": r"\btab|\bpage\b|تبويب|تاب|صفح"}.items()}
# Which way was meant: what must have been said for it, and what speaks against it.
WAYS = {k: (re.compile("(?i)" + a), re.compile("(?i)" + b) if b else None) for k, (a, b) in {
    "quit": (r"\b(?:clos\w*|quit\w*|kill\w*|shut\w*|exit|end|done|finished|rid|stop|off|no more|(?:don'?t|do not) (?:need|want)(?! (?:any\w+|him|her|them|people|my \w+) to)|can go|terminate)\b|سكر|قفل|طف|غلق|خلصت|(?:ما|مو) (?:عاد )?(?:ابي|ابغى|احتاج)|طلع(?:ي|ني|يني)? (?:من|برا)(?!\w)|شيل|فكي|فكني|وخر|close|quit", ""),
    "open": (r"\bhave\b(?=.*\bup\b)|\b(?:open\w*|launch|start|show|go|going|switch|need|want|wanna|get|give|let|let's|bring|pull|put|load|take|jump|back|fire|pop|hop|use|run\w*|see|look|throw|please|have \S+(?: \S+)? in front of me)\b|فتح|شغل|ابي|ابغ|محتاج|وري|وريني|طلع|روح|نروح|ود|جيب|(?:هاتي?|عطيني)(?=\s+\S+(?:\s+(?:الحين|بسرع[ةه]|لو سمحتي?|شوي))?\W*$)|خل|ادخل|دخل|احتاج|حول|رجع|ارجع|هات|عطي|اشوف|اوبن|أوبن|open", ""),
    "volume up": (r"\b(?:up|louder|raise|hear|quiet|low|more|increase|crank|pump|boost|bump)\b|رفع|زيد|علي|طول|كبر|واطي|ضعيف|قصير|سمع", r"\btoo loud|\bhear (?:myself|my own|you)\b|\bdown\b|\blower\b|\bquieter|\bless\b|قصري|نزل|وطي\b|خفف|اخفض|عالي|مرتفع"),
    "volume down": (r"نقص|\b(?:down|lower|drop|knock|cut|loud|quieter|soft\w*|less|reduce|hurts?|hurting|ringing|deaf\w*|blasting)\b|قصر|نزل|وطي|خفف|اخفض|عالي|مرتفع|قوي|مزعج|توجع", r"\blouder|\bturn (?:it|this|that) up|\braise|too quiet|رفع|زيد|واطي|ضعيف|قصير"),
    "brightness up": (r"\b(?:up|bump|bright(?:er|en|ness)|more|raise|dim|dark|barely)\b|رفع|زيد|علي|نور|ظلام|مظلم", r"\btoo bright|\bdown\b|\bdarker|\blower|\bless\b|\bhurt|نزل|خفف|قصر|وطي|قوي|تعمي|[تي]عور|توجع|تحرق"),
    "brightness down": (r"نقص|\b(?:down|drop|knock|cut|dim\w*|darker|lower|less|hurts?|blind\w*|burn\w*|too bright)\b|نزل|خفف|قصر|وطي|قوي|تعمي", r"\bbrighter|\btoo (?:dim|dark)|\bup\b|رفع|زيد|ظلام|مظلم")}.items()}
# A level that was not said as a number must stand there in words: "all the way up", "half". "A little" is never one of these.
ENDS = {0: re.compile(r"(?i)all the way down|\b(?:zero|off|silent|nothing|lowest|min(?:imum)?|as (?:low|quiet|dark|dim) as)\b|صفر|ادنى|أدنى|[اأ]قل شي|[اأ]وطى شي|على الاخير تحت"), 50: re.compile(r"(?i)\b(?:half\w*|mid\w*)\b|نص|وسط"),
        100: re.compile(r"(?i)all the way(?! down)|\b(?:max\w*|full\w*|hundred|loudest|brightest|highest|top|as (?:loud|high|bright) as)\b|[اأ]على شي|[اأ]قصى|ا?ل[اآ]خر|كامل|ماكس|مي[ةه]")}
WINDOWS = {"left", "right", "top", "bottom", "center", "fullscreen", "exit_fullscreen", "maximize", "minimize", "next_display", "restore", "topleft", "topright", "bottomleft", "bottomright", "bigger", "smaller", "nudge", "shake", "wiggle", "bounce", "circle", "roam"}
A_WINDOW = re.compile(r"(?i)\bwindow|\bfull ?screen|\b(?:other|second|external|whole|entire) (?:screen|monitor|display)|\bmonitor|\bdock\b|\bmaximi|\bminimi|نافذ|شباك|فل سكرين|full screen|الشاشه|الشاشة")
MOVED = {"open", "window"}
_CLOSING = r"\b(?:close|closing|quit|kill|shut|exit|(?<!the )end|done|finished|rid|stop|off|no more|(?:don'?t|do not) (?:need|want)(?! (?:any\w+|him|her|them|people|my \w+) to)|can go|terminate|dismiss|ditch|lose|bye|goodbye|leave)\b|سكر|قفل|طف|غلق|خلصت|طلع(?:ي|ني|يني)? (?:من|برا)(?!\w)|شيل|فك|(?:ما|مو) (?:عاد )?(?:ابي|ابغى|احتاج)"
_HIDING = r"\b(?:hid\w*|tuck|away|out of (?:sight|(?:my|the) (?:way|face))|put down)\b|اخف|أخف|خف|خبي|وخر|بعدي|من (?:قدامي|وجهي)"
_OPENING = r"\b(?:re-?)?open\b|\blaunch|\bstart\b|\bbring\b|\bback up\b|فتح|شغل|رجع|طلع(?!(?:ي|ني|يني)? (?:من|برا)(?!\w))"
_DARK, _LIGHT = r"dark|black|night|دارك|داكن|غامق|ليلي|[اأ]سود|سودا|مظلم", r"light|white|bright|لايت|فاتح|[اأ]بيض|بيضا|نهاري"
_LOOKS = r"mode|theme|look|version|appearance|interface|colou?rs?|side"
_NO_THING = rf"(?!\s+(?!(?:{_LOOKS}|please|pls|now|again|at|on|for|in|and|then|today|tonight|instead|everywhere|all|with|it|this|the|my|because|so|if|orbit|thanks|thank|one|or|system|desktop|screen|back|on|off)\b)[a-z]{{3,}})"        # "I want dark chocolate"
_OFF = r"\boff\b|disable|\bout of\b|\bexit|\bleave|no more|\bstop\b|get rid|\bend\b|طف|الغ|سكر|اطلع|شيل"
_SET = r"\b(?:go|make|turn|switch|set|want|put|use|change|get|back|give|mac|everything)\b|حط|خل|حول|غير|رجع|سو|شغل|[اأ]ب[يغ]"
_SOUND_ON = r"\bun-?mute|\b(?:sound|audio|volume)\b.*\b(?:back(?: on)?|on)(?=\W*$|\W+(?:again|please|now|for me)\b)|\b(?:bring|turn|switch|put|get)\b.*\b(?:back|on)\b.*\b(?:sound|audio|volume)\b|(?:رجع|شغل|افتح|طلع)\w* (?:ال)?صوت|(?:الغ|شيل|فك|طف)\w* (?:ال)?(?:كتم|ميوت|صامت)|(?:فك|شيل)\w* .*(?:كتم|ميوت)"
# The same for commands with an opposite: what one part of the sentence must say, and what in it means the other one.
TURNS = {k: (re.compile("(?i)" + a), re.compile("(?i)" + b) if b else None) for k, (a, b) in {
    "close": (_CLOSING, r"\bnew window|\b(?:shake|call|take) (?:it|this|that) off"), "hide": (_HIDING, ""), "mute": ("", _SOUND_ON + r"|\b(?:it|this|that)(?:'?s| is) (?:\w+ ){0,2}quiet\b|^\W*(?:[اأ]?سكتي?|[اأ]نطمي?)\W*$"),        # "اسكتي" alone is said to her
    "save": ("", r"\bsave (?:me|us|him|her|them|money|time)\b"), "restore": (r"\brestore|\bback\b|\bnormal|\bbring\b|\bbefore\b|رجع|طلع|عادي|زي ما|مثل ما", ""),
    "next_display": (r"\b(?:move|put|send|throw|toss|drag|shift|push|bring|chuck|get|other|second|next|external|another|big)\b|(?<!\w)ودي?|حط|انقل|حرك|جيب|الثاني", ""),
    "song any": (r"\b(?:play\w*|put on|start|hear|listen|want|need|give|some|music please)\b|(?<!ال)(?<!من )(?<!في )(?<!حفظي )شغل|حط|سمع|[اأ]ب[يغ]|ودي", ""), "unmute": (_SOUND_ON, r"\b(?:turn|switch) (?:it|the \w+) off"),
    "dark": (rf"(?:{_DARK})\w*\W+(?:{_LOOKS})\b|(?:{_SET}).*(?<!\w)(?:ال)?(?:{_DARK})(?!\w){_NO_THING}|(?:{_OFF}).*(?:\blight\b|فاتح|نهاري)|(?:دارك|داكن|غامق|ليلي)|^\W*dark\W*(?:please\W*)?$", rf"(?:{_OFF}).*(?:{_DARK})|\b(?:dark|night) (?:\w+ )?off\b"),
    "light": (rf"\b(?:light|white|bright)\W+(?:{_LOOKS})\b|(?:{_SET}).*(?<!\w)(?:ال)?(?:{_LIGHT})(?!\w){_NO_THING}|(?:{_OFF}).*(?:{_DARK})|(?:{_DARK}).*\boff\b|لايت|فاتح|نهاري|^\W*light\W*(?:please\W*)?$", rf"\b(?:turn|switch|put) (?:on|off) (?:the |a |my )?lights?(?! {_LOOKS[:4]})|\blights\b|(?:{_OFF}).*\blight (?:{_LOOKS})"),
    "zoom in": (r"\binn?\b|bigger|larger|enlarge|closer|small|tiny|can'?t (?:read|see)|magnif|قرب|كبر|صغير", r"\bzoom\w* (?:it |this |the page )?(?:back )?out|smaller|\btoo (?:big|large|huge)|\bhuge\b|(?<!\w)[اأ]?بعد[يه]?|صغري?(?:ها|ه)?(?!\w)"),
    "zoom out": (r"\bout\b|smaller|shrink|too (?:big|large|huge|close)|\bhuge\b|بعد|صغر|كبير", r"\bzoom\w* (?:it |this |the page )?(?:back )?in\b|bigger|larger|too (?:small|tiny)|قرب|كبري?(?:ها|ه)?(?!\w)|\b(?:back to|normal|reset)\b"),
    "zoom reset": (r"normal|reset|100|hundred|actual|original|default|usual|regular|عادي|طبيعي|[اأ]صل|مي[ةه] ب|زي [اأ]ول", ""),
    "scroll up": (r"\bup\b|higher|above|back|فوق|اطلع|طلع|ارفع|ارجع|رجع", r"\bdown\b|\blower\b|تحت|نزل|انزل"),
    "scroll down": (r"\bdown\b|lower|below|further|more|keep|next (?:page|screen)|تحت|نزل|انزل|كمل", r"\bup\b|\bhigher\b|فوق|اطلع|ارفع"),
    "scroll top": (r"\btop\b|beginning|start|\bfirst\b|all the way up|فوق|[اأ]ول|بداي|[اأ]على", r"\bbottom\b|\bend\b|تحت|[اأآ]خر|نهاي"),
    "scroll bottom": (r"\bbottom\b|\bend\b|\blast\b|all the way down|تحت|[اأآ]خر|نهاي|[اأ]سفل", r"\btop\b|beginning|فوق|بداي"),
    "scroll on": (r"\bkeep|\bcontinue|\bcarry on|\bgo(?:ing)? on\b|\bnon ?stop|كمل|استمر|خليك", ""),
    "wifi off": ("", r"\b(?:went|goes|going|is|was|been|keeps?) (?:\w+ )?off\b|طافي|طفى"), "wifi on": ("", r"\b(?:came|comes|is|was|been) (?:back )?on\b|شغال|اشتغل"),
    "sleep mac": (r"\bsleep\b|\bnap\b|\brest\b|(?<!\w)و?(?:ت|ي)?نا?[وي]?م(?:ي?(?:ه|ها)?)(?!\w)|سكون|سليب", ""),
    "seek": (r"\b(?:skip|jump|rewind|fast|forward|ahead|back)\b|\b(?:second|sec|minute|min|hour)s?\b|قدم|تقدم|رجع|ارجع|طوف|نط|ثاني[ةه]|ثواني|دقيق|دقاي|دقائ", ""),
    "nudge up": (r"\b(?:up|higher|top)\b|فوق|ارفع|طلع", ""), "nudge down": (r"\b(?:down|lower|bottom)\b|تحت|نزل", ""), "nudge left": (r"\bleft\b|يسار", r"\bfrom the left\b.*\bright\b"), "nudge right": (r"\bright\b|يمين", r"\bfrom the right\b.*\bleft\b"),
    "left": ("", r"\bfrom the left\b.*\bright\b|\b(?:top|upper|bottom|lower)\W+left\b|(?:فوق|تحت)\W+(?:على |ال)*يسار|يسار\W+(?:فوق|تحت)"),
    "right": ("", r"\bfrom the right\b.*\bleft\b|\b(?:top|upper|bottom|lower)\W+right\b|(?:فوق|تحت)\W+(?:على |ال)*يمين|يمين\W+(?:فوق|تحت)"),
    "fullscreen": ("", r"(?:شيل|الغ|اطلع|سكر|وقف)\w* |\b(?:close|shut|exit|leave|out of|quit|stop|end|no|not|off|normal|smaller)\b|اطلع|الغ|صغر|سكر|شيل"),
    "subtitles off": (r"\b(?:off|hid\w*|remove|no|no more|without|stop|disable|rid|kill|lose|clear|drop|done|(?:don'?t|do not) (?:need|want)|close(?!d captions?))\b|طف|شيل|وقف|سكر|[اأ]?خف|بدون|بلا|الغ|ما [اأ]ب|مابي", ""),
    "exit_fullscreen": (r"\b(?:exit|leave|out of|quit|stop|end|no|no more|off|normal|smaller|undo|close|cancel)\b|اطلع|الغ|صغر|رجع|سكر|شيل|اخرج", ""),
    "maximize": ("", r"\bminimi|small|صغر"), "minimize": ("", r"\bmaximi|\bbig|\blarge|كبر|\bshrink|صغر.* شوي"),      # "a bit smaller" is no minimizing
    "newtab": (r"\b(?:new|open|another|add|fresh|extra|more|start|blank)\b|جديد|فتح|ثاني|ضيف", r"\b(?:clos\w*|shut|kill|re-?open)\b|سكر|قفل|\bon my tab"),
    "closetab": (_CLOSING + r"|\bdrop\b", r"\bre-?open|\b(?:open|bring|new)\b|رجع|فتح|جديد"), "reopentab": ("", r"\bnew tab|جديد"),
    "nexttab": (r"\bnext\b|\bright\b|after|over|forward|along|\banother\b|\bother\b|بعد|التالي|الثاني|الجاي|يمين", r"previous|before|\bback\b|السابق|قبل"),
    "previoustab": (r"previous|before|\bback\b|\bleft\b|\blast\b|السابق|قبل|رجع|ارجع|يسار", r"\bnext\b|التالي|بعده"),
    "play": ("", r"\bplay(?:ing)? with\b"), "next": ("", r"\bnext to\b|\bprevious|\bbefore\b|السابق|قبل"), "previous": ("", r"\bnext\b|\bskip\b|التالي|بعده"),
    "numbers on": (r"رقمي|\b(?:show|on|put|give|turn|see|display|want|need|label|bring|get|back|number)\b|اظهر|أظهر|طلع|ور|حط|شغل|[اأ]ب[يغ]", r"\b(?:off|hide|remove|clear|away|no more|rid|without)\b|اخف|أخف|خفي|شيل|امسح|طف"),
    "numbers off": (r"\b(?:off|hid\w*|remove|clear|away|no more|rid|lose|without|done|don'?t need)\b|اخف|أخف|خف|شيل|امسح|طف|سكر", ""),
    "her song": (r"\b(?:play\w*|songs?|music|put on|hear|listen|track|tune|surprise)\b|شغل|[اأ]غني|سمع|موسيق|حط|اختار", ""),
    "volume up": ("", r"\bvolume of (?!the (?:mac|music|sound|video|song|laptop|computer|speakers?))"), "volume down": ("", r"\bvolume of (?!the (?:mac|music|sound|video|song|laptop|computer|speakers?))"),
    "brightness up": ("", r"\b(?:kill|off)\b|سكر|طف|قفل"), "newwindow": (r"\b(?:second|new|open|another|more|fresh|extra)\b|جديد|فتح|ثاني", r"\bclos"),
}.items()}
# What a verb is said about. "Lock the front door", "mute the neighbours", "dim sum": a word there that is nothing on a Mac makes it no order.
_SMALL = (r"(?:the|this|that|these|those|my|our|a|an|all|of|whole|entire|current|front|damn|stupid|back|up|down|away|out|off|just|"
          r"ال|هذا|هذي|هذه|كل|لي|لنا|علي|على|لل|حق|حقت|حقي|ل|في|من|اللي|whatever(?:'?s| is)?|what(?:'?s| is))")
_AT_REST = (r"(?:it|that|this|one|now|please|pls|for|me(?! from)|again|too|quickly|quick|real|right|here|there|to|on|in|at|with|and|so|while|because|before|then|as|i|i'?m|okay|ok|orbit|everything|if|"
            r"a|an|لو|سمحتي?|الحين|بليز|تكفين|طيب|يلا|بسرع[ةه]|شوي|وال\w+|كله?ا?|عشان|لاني|اذا|بعد|مر[ةه]|كمان|زياد[ةه]|[اأ]كثر|[اأ]بطلع|هنا|خلاص|دقيق[ةه])")
_ON_MAC = (r"subtitles?|captions?|ترجم[ةه]|screens?|displays?|monitor|mac\w*|computer|laptop|machine|device|desktop|windows?|widow|apps?|application|program|tabs?|pages?|browser|sound|volume|audio|music|songs?|songes|tracks?|videos?|movies?|film|show|episode|podcast|speakers?|noise|media|playback|playing|"
           r"text|words?|letters?|font|files?|documents?|doc|work|changes?|notes?|brightness|lights?|mode|theme|dock|corner|side|half|top|bottom|middle|left|right|end|beginning|numbers?|buttons?|selection|selected|line|paragraph|sentence|link|picture|image|"
           r"شاش[ةه]?ا?|ماك|جهاز|كمبيوتر|لابتوب|صوت|موسيق\w*|[اأ]غاني|[اأ]غني[ةه]?ا?|مقطع|فيديو|فلم|فيلم|حلق[ةه]|ناف[ذد][ةه]|نوافذ|شباك|ويندو|تاب|تبويب|صفح[ةه]|تطبيق|برنامج|نص|كلام|خط|ملف|مستند|شغل|شغال[ةه]?|تعديل|سويته|كتبته|محدد|سطوع|[اإ]ضاء[ةه]|نور|وضع|شي|كتم|ميوت")
_MAC_WORD = re.compile(rf"(?i)(?:و|ب|ل|لل|ف|ه)?(?:ال|ل)?(?:{_ON_MAC})(?:ي|ه|ها|ك|'s)?")
_VERB = {k: re.compile(rf"(?i)(?:{v})\W+(?:{_SMALL}\W+)*(\S+)") for k, v in {
    "lock": r"\block\b|(?<!\w)[اأ]?قفل[يه]?(?!\w)", "close": r"\b(?:close|shut|kill|end|rid of|done with|finished with)\b|(?<!\w)(?:سكري?|[اأ]?قفلي?)(?!\w)", "mute": r"\b(?:mute|silence|hush|quiet)\b|(?<!\w)(?:[اأ]كتمي?|سكتي?)(?!\w)",
    "unmute": r"\bunmute\b", "save": r"\bsave\b|(?<!\w)[اأ]?حفظي?(?!\w)", "selectall": r"\b(?:select|highlight|copy)\b|(?<!\w)(?:حددي?|ظللي?|انسخي?)(?!\w)", "copy": r"\bcopy\b|(?<!\w)انسخي?(?!\w)", "paste": r"\bpaste\b",
    "screenshot": r"\b(?:picture|photo|capture|grab|shot|screenshot)\b|(?<!\w)صوري?(?!\w)", "play": r"\b(?:play|resume|continue|start)\b|(?<!\w)(?:شغلي?|كملي?)(?!\w)", "pause": r"\b(?:pause|stop|hold|freeze)\b|(?<!\w)وقفي?(?!\w)",
    "next": r"\bnext\b", "previous": r"\bprevious\b", "back": r"\bback\b", "undo": r"\bundo\b|(?<!\w)و?[اأ]?لغي?(?=\s+ال(?!لي))", "closetab": r"\b(?:close|shut|kill)\b", "newwindow": r"\bnew window\b", "brightness": r"\b(?:dim|brighten)\b"}.items()}
_PLACE = re.compile(r"(?i)\b(?:at|in|of|from|on|onto|to|into|under|behind) (?:the|my|our|his|her|their|a|an) (?!same\b|hundred\b|way\b|moment\b|(?:background|foreground|dark|meantime|back|very|current|previous|last|top|bottom|upper|lower|left|right|other|next|first|whole|max\w*|min\w*|point|start|web|internet|second|third|fourth|fifth|one|two|size|usual|normal|regular|original)\b)([\w']+)")
# "The brightness of the sun is incredible", "it is dark outside": how something is. Only a complaint says what to do about it.
_IS = re.compile(r"(?i)\b(?:is(?! playing\b)|are|(?<!\bi )was|were|has|have|had|sounds|looks|cost|earn)\b(?!.*\b(?:too|so|very|way|really|loud\w*|quiet\w*|soft|low|high|dark|bright|dim|small|tiny|big|huge|slow|stuck|frozen|hurt\w*|blind\w*|killing|annoying|boring|done|finished|over|up|down|open|full|fine|enough)\b)")
ONE_LEFT = re.compile(r"(?i)\b(?:next|that|this|other|last) one\b|^\W*(?:and |now )*one more\b|الثاني[ةه]?|هذي بعد|هذا بعد")
# "Up", "a bit lower", "back up": only a direction. It applies to what was done a moment ago, or to nothing.
ONLY_WAY = re.compile(r"(?i)^\W*(?:(?:okay|ok|now|and|then|no|just|even|go|a|the|little|bit|lot|tad|touch|more|some|back|way|much|all|please|orbit)\W+)*(?:up|down|higher|lower)(?:\W+(?:a|little|bit|lot|tad|touch|more|again|please|now|still|too|further|again))*\W*$")
# "شغليه", "غيريه": "it", without saying what it is.
ONLY_IT = re.compile(r"^\W*(?:(?:طيب|يلا|الحين|بس|اوربت|أوربت)[\s،,]+)*(?:شغل|وقف|غير|كمل|بدل|سكت|طف|سكر|قفل|افتح|رجع|ود|حط)ي?ه?ا?\W*$")
_PARTS = re.compile(r"(?i)[,،.;!?؟]+(?=\s|$)|\s+(?:and|then|but|so|because|cause)\s+|\s+(?:ثم|بعدين|لان|لأن|عشان)\s+|\s+و(?=" + instant._AR_VERBS + ")")


def _pieces(text: str) -> list[str]:
    return [x for p in _PARTS.split(text) if p and (x := p.strip())] or [text]


def _odd(kind: str, piece: str) -> bool:
    """The verb of this command stands with something that is not on a Mac, or is somewhere else."""
    if (rx := _VERB.get(kind)) and (m := rx.search(piece)):
        w = m[1].strip(" .,!?؟،\"'")
        if w and not re.fullmatch(rf"(?i){_AT_REST}|{_SMALL}", w) and not _MAC_WORD.fullmatch(w) and not actions.resolve(w) and not re.fullmatch(r"[\d\W]+", w):
            return True
    return any(not _MAC_WORD.fullmatch(m[1]) and not actions.resolve(m[1]) for m in _PLACE.finditer(piece))


def says(p: str, text: str, goes_on: bool = False) -> bool:
    """One part of the sentence asks for this and not for its opposite, is about something on the Mac, and does not only tell how things are. goes_on: it was
    done a moment ago, so it needn't be named again."""
    p = p.replace("scroll slow ", "scroll ")
    words = p.split()
    way = TURNS.get(p) or TURNS.get(" ".join(words[:2])) or TURNS.get(words[0])
    if not way and words[0] not in _VERB:
        return True
    kind = words[0]
    must = way[0] if way and way[0].pattern != "(?i)" else None if goes_on else PROOF.get(kind)
    return any((not must or must.search(x)) and not (way and way[1] and way[1].search(x)) and not _odd(kind, x) and not _IS.search(x) for x in _pieces(text))


# "I'm done with Preview, get me Pages": the second name has a verb of its own. In Arabic nothing need stand between the two orders.
_NOT_WANTED = re.compile(r"(?<!\w)(?:ما|ماني|مانيب|منيب|مو|موب|مب|محد|لست)\s+(?:(?:عاد|عدت|صرت|انا)\s+)?(?:محتاج\w*|[اأ]حتاج\w*|[اأ]ب[يغ]\w*|يب[يغ]\w*|ودي)")
_OPENS_IT = re.compile(r"فتح|شغل|ور[يّ]|طلعي|هات|جيب|عطي")
_HERE_IT_IS = r"^\W*(?:get|give|bring|show) me |^\W*(?:و|ف)?(?:ور[يّ]\w*|هاتي|جيبي|عطيني) |^\W*(?:و|ف)?(?:[اأ]ب[يغ]\w*|[اأ]حتاج) \S+\W*$"        # wanted, so neither closed nor hidden
_BRINGS = r"^\W*(?:get|give|bring|show|switch|go|i (?:want|need)) |^\W*(?:و|ف)?(?:ور[يّ]\w*|هاتي|جيبي|عطيني|روحي|[اأ]ب[يغ]\w*|[اأ]حتاج) "
_ONE_MORE = re.compile(r"(?<!ما)(?<!مو)(?<!لا)(?<!عاد)(?<!ماني)(?<!مب)(?<!موب)(?<!محد)(?<!^)\s+(?=(?:و|ف)?(?:[اأ]فتحي|سكري|[اأ]?قفلي|ور[يّ]ني|ور[يّ] لي|هاتي|جيبي|عطيني|[اأ]ب[يغ]\w*|[اأ]حتاج) )")


def verb_for(name: str, text: str) -> str:
    """The part of the sentence this app stands in. A second name without a verb of its own ("close Safari and Chrome") gets the part before it as well."""
    out, any_verb = "", re.compile(f"(?i){_CLOSING}|{_OPENING}|{_HIDING}|{_BRINGS}")
    for x in (y for p in _pieces(text) for y in _ONE_MORE.split(p) if y.strip()):
        out = x if any_verb.search(x) or not out else out + " " + x
        if stands(name, x, {}):
            return out
    return text


_PLAY_ON = re.compile(r"(?i)(?:\b(?:play|put on)|(?:^|\s)(?:شغلي?|سمعيني|سمعني))\s+\S.*?\s(?:on|from|على|علي|في|من)\s+(?P<n>\S+)")


def _against(p: str, text: str) -> bool:
    """What is said with this name is something else: open for close, close for open, hide for open."""
    if not (m := re.fullmatch(r"(open|quit|hide) (.+)", p)):
        return False
    near = verb_for(m[2], text)
    if m[1] == "open" and any(_same(x["n"], m[2]) for x in _PLAY_ON.finditer(near)):
        return True                                      # "play Adele on Spotify": opening Spotify alone is not enough
    if m[1] == "open" and _NOT_WANTED.search(near) and not _OPENS_IT.search(near):
        return True                                      # "ماني محتاج البريد": what is not needed is not opened
    opens, closes, hides = (bool(re.search("(?i)" + x, near)) for x in (_OPENING + "|" + _HERE_IT_IS, _CLOSING, _HIDING))
    return {"open": (closes or hides) and not opens, "quit": opens and not closes or hides and not closes, "hide": opens and not hides}[m[1]]
TELLS = {"time": re.compile(r"(?i)time|clock|الساع|وقت"), "date": re.compile(r"(?i)\b(?:what|which) day\b|\bdate\b|تاريخ|(?:وش|ايش|كم|اي) اليوم|اليوم (?:وش|ايش|كم)"), "battery": re.compile(r"(?i)batter|charg|juice|plug|power|بطاري|شحن|شاحن"),
         "weather": re.compile(r"(?i)weather|outside|\b(?:hot|cold)\b|temperature|degrees|(?<!\w)(?:ال)?(?:جو|حر|حار|برد|برا)(?!\w)|طقس|حرار|بارد"), "rain": re.compile(r"(?i)\brain|umbrella(?! \w+ for)|مطر|تمطر|يمطر|(?:مظل[ةه]|شمسي[ةه]) (?:اليوم|بكر[ةه]|معي|الحين)"),
         "song": re.compile(r"(?i)\bsong|playing|singing|sings|track|اغني|أغني|يغني|شغال"), "space": re.compile(r"(?i)space|storage|room|مساح|تخزين|ذاكر")}


def spoken(step: Step) -> str:
    """A step in the model's own words: what the last command was."""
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
    if o == "tab":                                        # the names the model was trained on; without them it took "one more" for anything
        return {"new": "newtab", "close": "closetab", "reopen": "reopentab", "next": "nexttab", "previous": "previoustab", "number": f"tab {a.get('n')}", "last": "lasttab"}.get(str(a.get("act")), "")
    return f"{o} {a.get('dir')}" if o in ("scroll", "zoom") else ""


def numbers(text: str) -> set[int]:
    """Every number in the sentence, in digits or in words, in both languages."""
    words = [w.rstrip(".,!?؟،") for w in instant.norm(text).split()]
    return {n for k in (1, 2, 3) for i in range(len(words) - k + 1) if (n := instant._number(" ".join(words[i:i + k]).removesuffix("%"))) is not None}


def digits(text: str) -> str:
    """"eighteen percent of two hundred" -> "18 percent of 200"."""
    words, out = text.split(), []
    while words:
        k = next((k for k in (3, 2, 1) if len(words) >= k and instant._number(" ".join(words[:k])) is not None), 0)
        out.append(str(instant._number(" ".join(words[:k]))) if k else words[0])
        del words[:k or 1]
    return " ".join(out)


def question(text: str, ctx: dict) -> str:
    last = [w for s in (ctx.get("last_steps") or []) if hasattr(s, "args") and (w := spoken(s))] if float(ctx.get("last_age") or 0) < 90 else []
    return f"front app: {ctx.get('front_app') or 'Finder'}\nlast command: {last[-1] if last else 'none'}\nhe says: {' '.join(text.split())}"


def _same(a: str, b: str) -> bool:
    x, y = actions.resolve(a), actions.resolve(b)
    return bool(x and y and x.name == y.name)


def stands(name: str, text: str, ctx: dict) -> bool:
    """This name is really in the sentence, or the last command was about it. The model can make names up."""
    words = re.findall(r"[\w'.]+", text)
    for n in (1, 2, 3, 4):                               # "شات جي بي تي" is four
        for i in range(len(words) - n + 1):
            part = " ".join(words[i:i + n])
            if n == 1 and instant.A_THING.search(" ".join(words[max(0, i - 2):i + 2])):
                continue                                 # "hide the cursor", "ابي كيك": the thing, not the app of that name
            if _same(part, name) or n == 1 and part[:1] in "وفبل" and len(part) > 3 and _same(part[1:], name) or n == 1 and part.startswith("لل") and _same("ال" + part[2:], name):
                return True
    if float(ctx.get("last_age") or 0) < 90:
        return any(_same(str(s.args.get("app") or s.args.get("name") or ""), name) for s in ctx.get("last_steps") or [] if hasattr(s, "args"))
    return False


def _missing(name: str, text: str) -> str:
    """The app the user wants opened, by the name they said, when it is not on this Mac."""
    known, words = actions.missing(name), re.findall(r"[\w'.]+", text)
    if not known or re.search(f"(?i){_CLOSING}|{_HIDING}", text) or instant.A_THING.search(text) or _IN_THE_APP.search(text):
        return ""
    said = next((x for n in (1, 2, 3) for i in range(len(words) - n + 1) if actions.missing(x := " ".join(words[i:i + n])) == known), "")
    if said and actions.a_word(said.lower()) and not (re.search(r"(?i)\b(?:open|launch|start)\b|فتح", text) or re.search(rf"\S \W*{said.capitalize()}\b", text) or re.search(rf"(?i)\b(?:get|bring|pull|put) {said} (?:up|on|running|going)\b", text)):
        return ""                                        # "get a better signal", "go to warp speed": ordinary words
    return known if said else ""


def proved(p: str, text: str, ctx: dict) -> bool:
    """Something of this was said, or the sentence goes on with what was done a moment ago ("more", "the other side")."""
    word = p.split()[0].rstrip(":")
    recent = [s for s in ctx.get("last_steps") or [] if hasattr(s, "op")] if float(ctx.get("last_age") or 0) < 90 else []
    if not says(p, text, word in ("volume", "brightness") and any(s.op == word for s in recent)) or _against(p, text):
        return False
    if word in WINDOWS and (" " not in p or word == "nudge") and not A_WINDOW.search(text) and not any(s.op in MOVED for s in recent):
        return False                                     # "move to the right" may be about her, or about a drawing
    if p in {w for s in recent if (w := spoken(s))} and len(text.split()) <= 6 and not ((way := WAYS.get(" ".join(p.split()[:2]))) and way[1] and way[1].search(text)):
        return True                                      # "too quiet now" after "volume down" does not repeat it
    if word in ("volume", "brightness") and any(s.op == word for s in recent) and len(text.split()) <= 6 and (way := WAYS.get(" ".join(p.split()[:2]))) and way[0].search(text) and not way[1].search(text):
        return True
    if way := WAYS.get(p) or WAYS.get(" ".join(p.split()[:2])) or WAYS.get(word):
        bare = re.sub(r"(?i)لو سمحت\w*|بليز|تكفين|الحين|please|now|for me|[^\w\s]", " ", SOFT.sub("", text.strip()))
        only = word == "open" and len(bare.split()) <= 2 and _same(bare, p[5:])      # "سفاري لو سمحتي": the name says it all. "سقي الورد" is a name and another word
        if not only and not way[0].search(text) or way[1] and way[1].search(text):
            return False
    return word not in PROOF or bool(PROOF[word].search(text))


WHY = re.compile(r"(?i)^(?:i (?:hate|closed|love|like)|not feeling|letters?|heading|(?:the|this|that|these|those) \w+|my \w+|too|it'?s|i'?m|we'?re|(?:ال|هال)\w+|ما (?:[اأ]حتاج|[اأ]حب|عجبت\w+))\b(?!.*\b(?:said|says|told|asked|asks|called|named|means?|forgot|tried|if|when|whether)\b)")


NEARLY = {"display": r"display|screen|شاش", "sound": r"sound|audio|صوت", "wifi": r"wi-?fi|network|واي ?فاي|شبك", "bluetooth": r"bluetooth|بلوتوث", "battery": r"batter|بطاري", "keyboard": r"keyboard|كيبورد|لوح",
          "notification": r"notif|اشعار|إشعار|تنبيه", "wallpaper": r"wallpaper|background|خلفي"}
NTH = {1: r"first|one|1st|اول|أول|واحد", 2: r"second|2nd|ثاني", 3: r"third|3rd|ثالث", 4: r"fourth|4th|رابع", 5: r"fifth|5th|خامس", 6: r"sixth|سادس", 7: r"seventh|سابع", 8: r"eighth|ثامن", 9: r"ninth|تاسع"}
# What may stand around the carried words without being a second wish: "play X for me on Spotify".
AROUND = re.compile(r"(?i)^(?:a|an|the|for|on|in|of|to|me|my|us|it|this|that|some|please|pls|now|okay|ok|orbit|hey|can|could|would|will|you|i|i'?d|i'?m|want|wanna|need|like|love|just|so|then|and|let'?s|let|with|by|up|quick\w*|real|right|yeah|yes|um+|uh+|"
                    r"play\w*|put|listen|hear|songs?|music|track|album|spotify|videos?|youtube|watch|clips?|search\w*|google|web|internet|look|find|about|open|click|press|tap|hit|go|choose|select|pick|take|button|link|page|tab|channel|type|write|word|words|text|"
                    r"weather|how|what|is|'?s|like|today|outside|where|calculate|الجو|الطقس|كيف|وش|وين|اليوم|برا|set|start|timer|countdown|remind|reminder|minutes?|mins?|seconds?|secs?|hours?|half|quarter|from|after|"
                    r"لي|يا|لو|سمحتي?|الحين|بليز|تكفين|طيب|يلا|ممكن|اوربت|أوربت|بسرع[ةه]|شوي|على|علي|في|عن|من|ال|و|[اأ]ب[يغ]\w*|ودي|[اأ]سمع|سمعيني|شغلي?|حطي?|[اأ]غني[ةه]|[اأ]غاني|موسيق\w*|مقطع|فيديو|اليوتيوب|يوتيوب|باليوتيوب|سبوتيفاي|قوقل|جوجل|بقوقل|[اأ]بحثي?|دوري?|"
                    r"افتحي?|اضغطي?|دوسي?|اختاري?|روحي?|ادخلي?|زر|رابط|صفح[ةه]|قنا[ةه]|[اأ]كتبي?|تكتبين?|هنا|out|كلم[ةه]|مؤقت|تايمر|ذكريني|ذكرني|نبهيني|بعد|دقيق[ةه]|دقايق|دقائق|دقيقتين|ساع[ةه]|ساعتين|ساعات|ثواني|ثاني[ةه]|نص|ربع|\d+)$")


def given(value: str, text: str) -> str:
    """The run of words in the sentence that this is, as it was said, or "". Words added, left out in the middle or turned round don't count."""
    words = re.findall(r"[^\W_]+", value)
    if not words or instant.HUMS.fullmatch(" ".join(words)):          # "play me ummm": still looking for the name
        return ""
    join = r"[\W_]+".join(map(re.escape, words))
    m = re.search(rf"(?i)(?<![^\W_]){join}(?![^\W_])", text) or re.search(rf"(?:^|\s)(?:[ولبف]|لل|بال)({join})(?![^\W_])", text)
    return " ".join((m[1] if m.re.groups else m[0]).split()) if m else ""


def durations(text: str) -> set[float]:
    """Every length of time in the sentence, in minutes."""
    t = " " + instant.norm(text) + " "
    out = {quick_answers.minutes(m[1], m[2]) for m in re.finditer(r"(?=\s([\w.]+)[ -]([^\W\d_]+)\s)", t)}
    out |= {quick_answers.minutes("", u) for u in ("دقيقتين", "ساعتين") if u in t}
    out |= {n for rx, n in ((r"half (?:an )?hour|نص ساعه", 30.0), (r"quarter (?:of an )?hour|ربع ساعه", 15.0), (r"\b(?:an|one) hour and a half|hour and a half|ساعه ونص", 90.0), (r"(?:\ban|\bone|\ba) hour(?! and a half)|(?<!نص )(?<!ربع )\bساعه(?! ونص)", 60.0),
                          (r"\ba minute|\bدقيقه", 1.0), (r"half a minute|نص دقيقه", 0.5)) if re.search(rx, t)}
    for word, n in {**instant._ONES, **instant._TENS, **instant._AR_NUM}.items():
        for m in re.finditer(rf"\s{re.escape(word)}\s([^\W\d_]+)", t):
            out.add(quick_answers.minutes(str(n), m[1]))
    return {round(x, 3) for x in out if x}


_THERE = (r"(?:(?<![^\W_])(?:in|on|at|inside|using|through|via|from|within)\s+(?:the\s+|my\s+|an?\s+)?|(?<![^\W_])(?:في|على|علي|من|داخل)\s+|(?<![^\W_])(?:بال|في ال|ب)(?=\w{3}))")
_LOOKS_IN = re.compile(r"(?i)" + _THERE + r"(?=(?P<a>[^\W_][\w.']*(?:\s+[^\W_][\w.']*){0,2}))")
_LOOKS_THROUGH = re.compile(r"(?i)\b(?:search|check|browse)\s+(?:the\s+|my\s+)?(?P<a>[^\W_][\w.']*(?:\s+[^\W_][\w.']*){0,2}?)\s+for\b|\b(?:open|go to|launch)\s+(?:the\s+|my\s+)?(?P<b>[^\W_][\w.']*(?:\s+[^\W_][\w.']*){0,2}?)\s*,?\s+(?:and|then)\b"
                             r"|(?:افتحي?|روحي?|ادخلي?)\s+(?:على\s+|ل)?(?P<c>[^\W_]+(?:\s+[^\W_]+)??)\s+و(?=\w{3})")
_THE_WEB = re.compile(r"(?i)(?:web|internet|net|browser|google|online|it|there|here|this|that|me|a|new|another|tab|computer|mac|النت|الانترنت|الإنترنت|انترنت|نت|الويب|المتصفح|متصفح|قوقل|جوجل|غوغل|هنا|هناك|لي|فضلك|جديد)")
_A_QUESTION = re.compile(r"(?i)\W*(?:how|why|what|when|who|where|which|is|are|can|does|do|كيف|ليش|ليه|وش|متى|مين|وين|هل|طريقة|طريقه)\b")
_HOMES = {"google": {"Google"}, "youtube": {"YouTube"}, "video": {"YouTube"}, "song": {"Spotify"}}
_PLAYS = re.compile(r"(?i)sound ?cloud|anghami|deezer|tidal|انغامي|أنغامي|ساوند ?كلاود")
_SHOPS = re.compile(r"(?i)noon|نون")                     # by itself the word is a time of day; "on noon" is the shop
_TAIL = re.compile(r"(?i)\s+(?P<how>in|on|at|for|from|near|under|within|في|من|على|تحت|قريب من)\s+(?P<what>(?:(?:the|my|an?)\s+)?[^\W_][\w.'%$-]*(?:\s+[^\W_][\w.'%$-]*){0,2}?)(?:[\s,،]*(?:please|pls|for me|now|لو سمحتي?|من فضلك|بليز|تكفين|الحين))*\W*")


def elsewhere(kind: str, his: str, text: str) -> str:
    """The app or site to look in, when this order would search somewhere else: "search for a good movie in Stremio" is not for Google. A place inside the
    carried words counts only when it is a name she knows ("in Maps", not "in Jeddah"), and never in a question ("how to post on Instagram" is one for Google)."""
    own, hers = _HOMES[kind] | {actions.browser_name()}, {w.lower() for w in re.findall(r"[^\W_]+", his)}
    asks = bool(_A_QUESTION.match(his))
    for rx in (_LOOKS_THROUGH, _LOOKS_IN):
        for m in rx.finditer(text):
            words = next(x for x in m.groups() if x).split()
            if inside := {w.lower() for w in re.findall(r"[^\W_]+", words[0])} <= hers:
                if asks:
                    continue
            for n in range(len(words), 0, -1):
                t = actions.resolve(" ".join(words[:n]), ("app", "site"))
                if t:
                    if t.name not in own:
                        return t.name
                    break
            else:
                bare = kind != "song" and m[0].endswith((" ", "\u00a0")) and not _THE_WEB.fullmatch(words[0]) and not AROUND.match(words[0])
                if not inside and (bare or _PLAYS.match(words[0])):
                    return words[0]
    return ""


def whole(p: str, text: str) -> str:
    """Puts the end of a search back that the model left out ("iphone price" for "iphone price in Saudi Arabia"), unless it says where to look."""
    m = CARRY.fullmatch(p)
    if not m or m[1] not in ("google", "youtube") or not (his := given(m[2], text)) or (at := text.lower().rfind(his.lower())) < 0:
        return p
    t = _TAIL.fullmatch(text[at + len(his):])
    if not t or re.search(r"(?i)\b(?:and|then|or)\b|(?:^|\s)و\w{3}", t["what"]):
        return p
    words = re.sub(r"(?i)^(?:the|my|an?)\s+", "", t["what"]).split()
    if _THE_WEB.fullmatch(words[0]) or _SHOPS.fullmatch(words[0]) or any(actions.resolve(" ".join(words[:n]), ("app", "site")) for n in range(1, len(words) + 1)):
        return p
    return f"{m[1]}: {his} {t['how']} {t['what']}"


def there(site: str, his: str, step: Step | None) -> Step | None:
    """The same search on the named site, when she knows its page of results. None: Claude looks there."""
    words = his.split()
    for n in range(1, min(4, len(words) - 1)):                   # "cats on Pinterest": the place is no part of the search
        if re.fullmatch(r"(?i)in|on|at|في|على|علي", words[-n - 1]) and (t := actions.resolve(" ".join(words[-n:]), ("app", "site"))) and t.name == site:
            words = words[:-n - 1]
            break
    if step and words and actions.finds_in(site) == site:           # an app with its own link for a search
        return Step("open", {**{k: v for k, v in step.args.items() if k != "url"}, "name": site, "find": " ".join(words)})
    url = actions.search_at(site, " ".join(words)) if step and words else ""
    return Step("open", {**step.args, "name": site, "url": url}) if url else None


_SMALL_WORD = r"(?:the|an?|my|your|his|her|our|to|for|of|on|in|at|from|with|about|and|me|please|now|اللي|في|على|علي|عن|من|لي|يلا|طيب|[اأ]وكي|تكفين|بليز|الحين)"
_ONLY_SMALL, _CUT = re.compile(rf"(?i)(?:{_SMALL_WORD}\W*)+"), re.compile(r"(?i)\b(?:the|an?|my|your|his|our|of|and)$|(?:^|\s)(?:اللي|في|على|عن|من)$")


def _torn(kind: str, his: str, text: str) -> bool:
    """The word for the order was taken into the name ("song: play nice"), or only a piece of the name came back ("song: a walk in the")."""
    if (at := text.lower().rfind(his.lower())) < 0:
        return False
    before, after = text[:at], text[at + len(his):]
    return bool(_ONLY_SMALL.fullmatch(his) or _CUT.search(his) and re.match(r"\s+\w", after) or kind != "calc" and not PROOF[kind].search(before + " " + after)
                or not SOFT.sub("", before.strip()).strip(" ,.،") and (SOFT.match(his) or OPENS.match(his)))


_HERE = (r"(?:mac|macbook|computer|laptop|disk|files?|folders?|documents?|downloads|desktop|e?mails?|inbox|messages|chats?|contacts|photos|page|tab|text|sheet|calendar)")
_IN_HERE = re.compile(rf"(?i)\b(?:on|in|through|inside) (?:my|the|this) {_HERE}\b|\b(?:search|check|look through|go through) (?:my|the|this) {_HERE}\b|\bthe (?:file|folder|document)s?\b|"
                      r"(?:^|\s)(?:في |ب)(?:ال|هال)?(?:ماك|جهاز|كمبيوتر|ملفات|مجلد|صفح[ةه]|[اإ]يميل|رسايل|رسائل|صور|مستند)\w*|(?:^|\s)(?:ال)?(?:ملف|مجلد)\s")


# "شغلي نور الغرفة": the same word starts a song and switches on a light. "نور العين" is a song.
_ROOM_LIGHT = re.compile(r"(?:ال)?(?:نور|انوار|لمبه|لمبات|اضاءه|اضاءات|ضو|مكيف)(?: (?:(?:ال)?(?:غرفه|صاله|مطبخ|حمام|بيت|مجلس|حوش|مكتب|ممر|درج|سقف|سياره)|غرفتي|بيتي|مكتبي)(?: .*)?)?|(?:(?:all|the|my|living|bed|bath|room|bedroom|bathroom|kitchen|desk|hall|hallway|office|ceiling|garage) )*(?:lights?|lamps?|air con(?:ditioner)?|heater)")


def carried(kind: str, value: str, text: str, st) -> Step | None:
    """A command with the user's own words in it, through the same checks as in the quick rules. None: not their words, or nothing to do at once."""
    import button_names
    his = given(value, text)
    if len(his) < 2 or not PROOF[kind].search(text) or _torn(kind, his, text):
        return None
    if kind in ("google", "youtube") and _IN_HERE.search(text) and not re.search(r"(?i)\bgoogle|youtube|\bweb\b|internet|online|قوقل|جوجل|يوتيوب|النت", text) and not _A_QUESTION.match(his):
        return None
    plain = instant.norm(his)
    if kind == "song":
        if (m := re.fullmatch(r"by (.+)", plain)) and re.search(rf"\b(?:something|anything|songs?|music|tracks?|stuff|one|some) {re.escape(plain)}\b", instant.norm(text)):
            plain = m[1]                                 # "play something by Fairuz": the singer; "play By the Way" is a song
        return None if _ROOM_LIGHT.fullmatch(plain) else instant._song(st, plain, True)
    if kind == "video":
        return None if len(plain.split()) > 10 or plain in instant._POINTERS else st.step("video", what=plain)
    if kind in ("google", "youtube"):
        return instant._search(st, "YouTube" if kind == "youtube" else "Google", plain)
    if kind == "weather":
        got = instant.match("what's the weather in " + his, "en", {"front_app": st.front}) or instant.match("كيف الجو في " + his, "ar", {"front_app": st.front})
        return got[0] if got and got[0].op == "tell" else None
    if kind == "calc":
        got = instant.match("what is " + (plain := digits(plain)), "en", {"front_app": st.front}) or instant.match("كم " + plain, "ar", {"front_app": st.front})
        return got[0] if got and got[0].args.get("what") == "sum" else None
    if kind == "where":
        return st.step("point", name=his) if len(his) <= 40 and len(his.split()) <= 4 and not instant._NO_NAME.fullmatch(plain) else None
    if kind == "type":
        return None if len(his.split()) > 12 or instant._NOT_DICTATED.search(his) or re.search(r"(?i)\s(?:(?:and|then) (?:then )?(?:press|hit|click|send|submit|tap)\b|و(?:اضغطي?|دوسي?|[اأ]?رسلي?ه?ا?)(?!\w))", his) else st.step("type", text=his)
    if len(his) > 40 or len(his.split()) > 4 or instant._NO_NAME.fullmatch(plain) or button_names.careful(his) or actions.resolve(his):
        return None
    return st.step("touch", name=his)


# What has been done, what somebody is doing, and "closer", which is no closing. An order never begins like this.
DONE = re.compile(r"(?i)^\W*(?:(?:re)?open(?:ed|ers?|s(?! (?:the |my )?\w+\W*$))|clos(?:ed(?! captions?)|er|es)|quitt(?:ed|er)|(?:un)?mut(?:ed|es)|(?:un)?lock(?:ed|er|s)|paus(?:ed|es)|play(?:ed|ers?|s)|hid(?:den)?|switch(?:ed|es)|mov(?:ed|es)|start(?:ed|s)|launch(?:ed|es)|sav(?:ed|es)|cop(?:ied|ies)|"
                  r"past(?:ed|es)|turn(?:ed|s)|shuts|kill(?:ed|er|s)|restart(?:ed|s)|(?:mini|maxi)mi[sz]e(?:d|s)|skipp(?:ed|er)|stopp(?:ed|er)|search(?:ed|es)|typed|wrote|clicked|pressed)\b|"
                  r"^\W*(?:opening|closing|quitting|muting|locking|pausing|hiding|switching|moving|starting|saving|copying|turning|shutting|killing|stopping|typing|clicking|pressing)\b(?!\W+(?P<n>\w+(?: \w+)?)\W*(?:please|now)?\W*$)")
AS_IT_IS = re.compile(r"(?i)\b(?:leave|keep)\b.*\b(?:open|running|as it is|where it is|alone|like (?:this|that|it is))\b|(?:^|\s)خل\w* .*(?:مفتوح|شغال|مكان)\w*|\bstop \w+ (?:\w+ )?from\b|\bis what\b|\b(?:is|are|was|were) called\b")
# "Discord is broken", "Spotify can go bankrupt": a sentence that begins with a name tells something about it, unless only small words, a place or an order
# follow.
AFTER_NAME = re.compile(r"(?i)^\W*(?:$|(?:up|on|to|in|at|over|down|out|off|away|left|right|full|goes|side|back|please|pls|now|for|and|then|next|with|also|too|as|"
                        r"على|علي|في|لو|الحين|بس|يمين|يسار|ملء|كامل|كامله|برا|بليز|تكفين|بسرع[ةه]|فوق|تحت|جنب|و\w+)\b|(?:needs? to|has to|should|must|can) (?:go|close|open|move|leave|be (?:on|in|closed|open))\b(?! \w+rupt)|(?:\S+\s+){0,4}(?:needs|could use|يبي ?له|يبيلها|يحتاج|محتاج) (?:an? )?(?:restart|fresh start|ر[يى]?ستارت|[اإ]عاد[ةه] تشغيل)\W*$)")


def _tells(rest: str) -> bool:
    """This sentence only says something about the app it begins with."""
    if re.match(r"(?i)\W*zoom (?:way|it|this|the|everything)\b", rest):
        return False                                     # an order, even on a Mac that has the app Zoom
    first = _pieces(rest)[0]
    words = first.split()
    k = next((k for k in (3, 2, 1) if len(words) >= k and instant._target(" ".join(words[:k]).strip(" ,.!،"))[0]), 0)
    tail = " ".join(words[k:])
    return bool(k and tail) and not AFTER_NAME.match(tail) and (DONE.match(tail) is not None or not OPENS.match(tail)) and len(_pieces(rest)) < 2


_COMPARED = re.compile(r"(?i)^\W*(?:(?:the|a|this|that|is|are|was|much|even|way|so|lot|\w+) ){0,2}(?:louder|quieter|brighter|darker|bigger|smaller|higher|lower|more|less|better|worse|faster|slower) than (?!this|that|it|now|before|usual)|^\W*[اأ](?:على|كثر|قل|حلى|حسن|كبر|صغر|سرع|بط[أا]) من (?!كذا|كذه|هذا|هالشي|الحين|قبل)|"
                       r"^\W*(?:(?:much|way|a lot|so|that's|it's) )*(?:better|nicer|perfect|great)(?: (?:now|already|like this|this way))?\W*$")

_SOMEONE = re.compile(r"^\W*(?:جار(?:ي|نا|تي)|ولدي|بنتي|زوجتي|زوجي|عمي|عمتي|خالي|خالتي|جدي|جدتي|مديري|المدير|ال[اأ]ستاذ|الدكتور)\s+\w")      # "my neighbour raised his voice"


def _no_order(text: str) -> bool:
    """A no, talk about somebody else, or a sentence that does not begin like an order. An app's name can begin one: "Safari, please"."""
    text = re.sub(r"(?i)\bnever ?mind\b|\b(?:the way|how|like) (?:they|it|things) (?:was|were)(?: before)?\b", "back", text)
    if NOT.search(text) or instant.TO_SOMEBODY.match(text) or OTHERS.search(text) or AS_IT_IS.search(text):
        return True
    if _COMPARED.match(text) or _SOMEONE.match(text):
        return True
    rest = SOFT.sub("", text.strip()).strip(" ,.!?،؟")
    if WHY.match(rest) and (last := SOFT.sub("", re.split(r"[,،.!]\s+", rest)[-1].strip())) != rest:
        rest = last                 # "I hate this song, next one": the reason, then the order
    if DONE.match(rest) or _tells(rest):
        return True
    return bool(rest) and not OPENS.match(rest) and not any(instant._target(" ".join(rest.split()[:k]).strip(" ,.!،"))[0] for k in (1, 2, 3))


# The reason first, then the order: "White screens at midnight are awful, go dark mode". Only a plain statement is a reason.
A_WHY = re.compile(r"(?i)^\W*(?:i|i'?m|i'?ve|i'?ll|we|we'?re|it|it'?s|that'?s|this|that|these|those|the|my|our|he|there|there'?s|everything|everyone|nothing|not|so|too|\w+(?: \w+){0,4} (?:is|are|hurts?|feels?|looks?|keeps?))\b")
NO_WHY = re.compile(r"(?i)\b(?:want|need|wanna|should|would|could|can you|will you|please|asked|told|says?|said|tells?|yell\w*|shout\w*|call(?:ed|s)|named|means?|if|or|but|remember|forgot|tried|might|maybe|was going to|used to)\b|"
                    r"(?:^|\s)(?:قال\w*|[تي]قول\w*|قلت\w*|طلب\w*|اذا|إذا|لو|لما|كل ما|يمكن|كنت|كان\w*|نسيت|لا|هل|متى|مين|يبي|تبي|يبغى|تبغى)(?=\s|$)")
_HER_VERB = r"(?:[اأ]?فتحي|سكري|[اأ]?قفلي|وطي|[اأ]رفعي|نزلي|زيدي|قصري|كبري|صغري|حطي|شغلي|وقفي|رجعي|[اأ]رجعي|سوي|خذي|[اأ]كتمي|خففي|غيري|بدلي|حولي|طفي|خفي|حدثي|علي|نوري|[اأ]بعدي(?:ها|ه)?|وخري(?:ها|ه)?|شيلي(?:ها|ه)|[اأ]خفي(?:ها|ه)?|سكري(?:ها|ه)|[اأ]?عيدي تشغيل(?:ه|ها)?|رستري(?:ه|ها)?|[اأ]?فتحي(?:ها|ه)|[اأ]?قفلي(?:ها|ه)|طوفي(?:ها|ه)?|حطي(?:ها|ه))"
_IN_A_WHY = {"quit", "open", "hide", "reopen", "window", "volume", "brightness", "media", "page", "tab", "site_tab", "scroll", "zoom", "appearance", "song", "video", "player", "tell", "lock", "screenshot", "desktop"}


# A house has windows too: "it's freezing in here, close the window".
OUTDOORS = re.compile(r"(?i)\b(?:stuffy|stale|suffocat\w*|fresh air|ventilat\w*|air (?:it|this) out|cold|freezing|chilly|hot|warm|wind(?:y|s)?|rain\w*|dust\w*|smoke|smell\w*|mosquito\w*|flies|birds?|outside|in here|the room|draft|breeze|street|neighbou?rs?|air)\b|(?:^|\s)(?:ال)?(?:خنق[ةه]|كتم[ةه]|مكتوم|جو|برد|بارد[ةه]?|حر|حار|هوا\w*|غبار|مطر|ريح[ةه]?|دخان|ذبان|بعوض|شارع|غرف[ةه]|برا|جيران)(?=\s|[،,.]|$)")


_IT = re.compile(r"(?i)\b(?:it|this|that|one|them|there)\b|(?<!\w)له[ا]?(?!\w)|(?<=\w\w)(?:يه|يها|ها|ه)(?=\s|$|\W)")


def _why_first(text: str) -> tuple[str, str] | None:
    """(reason, order) of "I can't follow the accent, put the subtitles on". The reason must be a plain statement: no wish, no "no", no question, no time and
    nobody else in it."""
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    cuts = [m.span() for m in re.finditer(r"\s*[,،.;!]+\s+", text)][-1:]
    if arabic and not cuts:
        cuts = [(m.start(), m.start()) for m in re.finditer(rf"(?<=\s)(?<!من )(?<!في )(?<!عن )(?<!كل )(?:و|ف)?{_HER_VERB}(?=\s|$)", text)][:1]
    if not cuts:
        return None
    why, order = text[:cuts[0][0]].strip(), text[cuts[0][1]:].strip()
    plain = SOFT.sub("", why).strip()
    if len(plain.split()) < 2 or len(SOFT.sub("", order).split()) < 1 or "?" in text or "؟" in text or re.search(r"[,،.;!]\s", plain):
        return None
    if (NO_WHY.search(plain) and not re.match(r"(?i)\W*(?:i (?:think |guess |suppose )?)?i(?:'?ll| will| might|'?m going to|'?m gonna) need (?!you\b)|\W*i (?:want|need)(?:ed)? to (?:see|look|type|search|go|read|find|write|check|watch)\b|\W*(?:[اأ]ب[يغ]\w*|بشوف|ودي) |\W*(?:i forgot my \w+$|نسيت نظار\w+$|i do(?:n'?t| not) (?:want|need)|i can'?t|i (?:was|used)|(?:that|this|it|the \w+)(?:'?s| is| was)? .*\b(?:want|need|before)\b|i liked|كان |هذا الزر|ما )", plain) or OTHERS.search(plain) or HER.search(plain)
            or NOT.search(order) or LATER.search(order) or NOT.search(plain) and not re.search(r"(?i)\b(?:can'?t|won'?t|do(?:n'?t| not) (?:want|like|need|know|show|understand))\b|\bdidn'?t (?:catch|hear|mean|like)\b|(?:^|\s)(?:ما|مو) ", plain)
            or re.search(r"(?i)\b(?:when|while|after|until|once|tomorrow|tonight|later|every|if|asked|told|said|says)\b|as soon as\b|بكر[ةه]|\bلما\b|اذا|إذا|(?:^|\s)بعد\s", plain) or AS_IT_IS.search(text)
            or not arabic and not OPENS.match(SOFT.sub("", order)) or DONE.match(SOFT.sub("", order))):
        return None
    if arabic and re.search(rf"(?:^|\s){_HER_VERB}(?=\s|$)", plain) or OPENS_EN.match(plain):
        return None                                      # the first half is an order too
    return plain, order


# Two readers have to agree: the model has read the whole sentence and is sure, and the order inside it, read alone, passes the whole check with that very answer.
# Then it does not matter which words stand around it: "okay, stop. Close TikTok", "no, first close Google".
AGREED = 0.85
_BEGINS = (r"(?:open|launch|close|quit|hide|play|pause|resume|skip|mute|unmute|turn|put|set|make|move|bring|show|go|switch|scroll|zoom|copy|paste|save|undo|redo|select|type|click|press|minimi[sz]e|maximi[sz]e|refresh|reload|restart)\b")
_ORDER_IN = re.compile(rf"(?i)(?<![\w'’-]){_BEGINS}|(?:^|(?<=\s)){_HER_VERB}(?=\s|$)")
_HOLD_ON = re.compile(r"(?i)^\W*(?:(?:no|nope|okay|ok|stop|stop it|wait|hold on|listen|look|look here|first|now|please|yeah|yes|so|and|then|again|orbit|i said|i told you(?: to)?|i'?m saying|i was saying|لا|طيب|يلا|اسمعي|أول|الحين|بس|خلاص)\b[\s,،.!]*)*$")


def agreed(out: str, order: str, lang: str, ctx: dict) -> list[Step] | None:
    """What both readers take the order for: her quick rules make the same steps of the order and of the model's answer said plainly. Where they know neither, the whole check decides with the order alone."""
    got = instant.match(order, lang, ctx)
    if not got:
        return judge(out, order, lang, ctx)[0]
    plain = []
    for part in out.strip().strip(".").split(", "):
        verb, _, name = part.partition(" ")
        plain += instant.match(SAY[part].replace("{it}", "the window") if part in SAY else f"close {name}" if verb in ("quit", "closetab") and name else part.replace(": ", " ", 1), "en", ctx) or [None]
    alike = lambda s: s and (s.op, {k: v for k, v in s.args.items() if k != "lang"})
    return got if [alike(s) for s in plain] == [alike(s) for s in got] else None


def order_inside(text: str) -> str:
    """The one order in a sentence that has more around it, or "". Only small words may stand before it."""
    if "?" in text or "؟" in text or NOT.search(text) or OTHERS.search(text) or LATER.search(text) or ASKS.search(text) or AS_IT_IS.search(text) or instant.not_hers(text) or instant.TO_SOMEBODY.match(text) \
            or instant.TAKES_BACK.search(re.sub(r"(?i)^\W*(?:(?:no|nope|لا)\b[\s,.!،]*)+", "", text)):
        return ""
    spots = [m.start() for m in _ORDER_IN.finditer(text)]
    if not spots:
        return ""
    before, order = text[:spots[0]], text[spots[0]:].strip(" ,،.!")
    same = {" ".join(re.findall(r"\w+", x.lower())) for x in re.split(r"[,،.!;]\s*", order) if x.strip()}
    if len(same) == 1:                                   # "go down, go down": once is meant
        order = re.split(r"[,،.!;]", order)[0]
    return order if _HOLD_ON.match(before) else ""


# What an order of its own begins with. "The ..." and "it's too ..." are in OPENS as well, but they only tell.
OPENS_EN = re.compile(r"(?i)^\W*(?:open|launch|start|close|quit|kill|exit|hide|play|pause|stop|resume|skip|mute|unmute|turn|put|set|make|move|bring|send|delete|write|type|search|find|call|text|email|message|remind|tell|show|go|switch|scroll|zoom|copy|paste|save|undo|redo|lock|take|buy|book|order|print|download|draw|translate|read|explain|record)\b(?! (?:is|was|are|keeps?|looks?|feels?|sounds?)\b)")


def because(text: str, ctx: dict) -> list[Step] | None:
    """The order at the end of a sentence that begins with the reason for it, when the quick rules know that order whole and nothing else in it is a wish."""
    if instant.ONCE_THAT.search(text) or instant.TO_SOMEBODY.match(text) or instant.not_hers(text) or instant.TAKES_BACK.search(instant._bare(text)) or _NOT_NOW.search(text):
        return None
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    text = re.sub(r"(?<=\s)(خلصت|انهيت|عندي|من|في|عن|كل) شغلي(?=\s)", r"\1 الشغل", " " + text).strip()      # "my work", not "play"
    cuts = [m.span() for m in re.finditer(r"\s*[,،.;!]+\s+", text)][-1:]
    if arabic and not cuts:                              # speech recognition puts no comma in Arabic: the verb said to her begins the order
        cuts = [(m.start(), m.start()) for m in re.finditer(rf"(?<=\s)(?:و)?{_HER_VERB}(?=\s)", text)][:1]
    if not cuts:
        return None
    why, order = text[:cuts[0][0]].strip(), text[cuts[0][1]:].strip()
    plain = SOFT.sub("", why).strip()
    if (len(plain.split()) < 2 or not arabic and not A_WHY.match(plain) or arabic and re.search(rf"(?:^|\s){_HER_VERB}(?=\s|$)", plain) or "?" in text or "؟" in text or re.search(r"[,،.;!]\s", why)
            or ELSEWHERE.search(plain) or NO_WHY.search(plain) or NOT.search(order) or NOT.search(plain) and not re.search(r"(?i)\bcan'?t\b", plain) or OTHERS.search(plain) or HER.search(plain) or ASKS.search(plain) or LATER.search(order)
            or re.search(r"(?i)\b(?:when|while|after|before|until|once|tomorrow|tonight|later|every)\b|بعد|قبل|بكر[ةه]", plain) or re.match(r"(?i)(?:\W*(?:please|and|then)\W+)*(?:tell|" + CLAUDES.pattern.removeprefix("(?i)") + ")", plain)
            or re.search(r"(?:^|\s)(?:[اأ]رسلي|[اأ]كتبي|[اأ]بحثي|دوري|ردي|كلمي|[اأ]رسمي|[اأ]حذفي|[اأ]مسحي|قولي|ترجمي|لخصي|ذكريني)(?=\s|$)", plain) or instant.match(why, "ar" if arabic else "en", ctx)):
        return None
    got = instant.match(order, "ar" if arabic else "en", ctx)
    if not got and ctx.get("last_steps"):
        import dialogue
        got = dialogue.follow(order, "ar" if arabic else "en", ctx, instant.match)       # "went past it, back one": about what was done a moment ago
    if not got or len(got) > 2 or not all(s.op in _IN_A_WHY for s in got):
        return None
    if re.search(r"(?i)\b(?:it|this|that|one|them)\b|(?<=\w)(?:يه|يها|ها|ه)(?=\s|$)", order) and not all(s.op in ("volume", "brightness") and PROOF[s.op].search(plain) or s.op in ("volume", "media") and PROOF["song"].search(plain) for s in got):
        return None                                      # "the door is open, close it": "it" is what the reason was about
    if any(s.op == "window" for s in got) and OUTDOORS.search(plain):
        return None
    return got


def plan(out: str, text: str, lang: str, ctx: dict) -> list[Step] | None:
    """What the model said -> steps the quick rules stand for, or None for Claude."""
    return judge(out, text, lang, ctx)[0]


AFTER_WORDS = re.compile(r"volume|mute|unmute|brightness|dark$|light$|timer|tell |song any$|wifi on$|coin$|dice$|calc|weather")      # what works with any window in front and before a page has loaded
BEFORE_WORDS = re.compile(AFTER_WORDS.pattern + r"|quit |hide |pause$")


_SKY = re.compile(r"(?i)\b(?:outside|out there|sky|sun|sunset|winter)\b|(?:^|\s)(?:برا|السما|الشمس|الجو)(?=\s|$)")
_SCREEN = re.compile(r"(?i)\b(?:screen|display|mac\w*|laptop|monitor|bright(?:ness|en)|see|read|turn|dim)\b|شاش|سطوع|اشوف|أشوف|ارفع|نزل|زيد|خفف|قلل")
# "the right side of my face", "الجهة الثانية من الشارع": a side of something that is no window
_SIDE_OF = re.compile(r"(?i)\b(?:left|right|other|top|bottom|upper|lower)(?: hand)?(?: side| half)? of (?!(?:the |my |this |that )?(?:screen|display|monitor|window|desktop|mac|laptop)\b)|(?:جهة|جهه|ناحية|ناحيه|يمين|يسار|طرف)(?: \S+)? من (?!(?:ال)?(?:شاش|نافذ|نافذه|ديسكتوب|ماك))")


_ANOTHER_TAB = re.compile(r"(?i)\b(?:close|shut|kill)\b.*\b(?:and|then)\s+(?:then |please )?(?:open|get|give|make|start)\b(?: me)? (?:up )?(?:a |another )?(?:new|fresh|blank)\b|(?:سكري|قفلي)\s.*\s(?:و|بعدين |وبعدين )(?:[اأ]فتحي|طلعي|سوي|عطيني|هاتي)(?: لي)? .*جديد")


def _contrary(parts: list[str], text: str, ctx: dict) -> str:
    """Both ways at once ("mute unmute"), or not what was being done ("up a bit more" after the volume is no scrolling)."""
    for a, b in (("mute", "unmute"), ("dark", "light"), ("volume up", "volume down"), ("brightness up", "brightness down"), ("play", "pause"), ("next", "previous"), ("zoom in", "zoom out"), ("newtab", "closetab"),
                 ("numbers on", "numbers off"), ("fullscreen", "exit_fullscreen"), ("left", "right"), ("top", "bottom"), ("maximize", "minimize"), ("wifi on", "wifi off"), ("subtitles on", "subtitles off"), ("scroll up", "scroll down")):
        if (a, b) == ("newtab", "closetab") and _ANOTHER_TAB.search(text):
            continue                                     # "close this tab and open a new one" is both, one after the other
        if {a, b} <= {" ".join(p.split()[:len(a.split())]) if p not in ("scroll on",) else p for p in parts if not NAMED.fullmatch(p)}:
            return "both ways"
    names = [{m[2] for p in parts if (m := re.fullmatch(rf"({v}) (.+)", p))} for v in ("open", "quit")]
    if names[0] & names[1] or len(re.findall(r"(?i)\bun-?mute\b", text)) and re.search(r"(?i)(?<!un)(?<!un-)\bmute\b", text):
        return "both ways"
    if len(parts) == 1 and re.match(r"open |quit ", parts[0]) and any(re.search(r"(?i)\bopen\b", x) and re.search(r"(?i)\b(?:close|quit)\b", x) for x in _pieces(text)):
        return "both ways"
    if {"close", "restore", "newwindow"} & set(parts) and OUTDOORS.search(text):
        return "which window?"
    if any(p.startswith("brightness") for p in parts) and _SKY.search(text) and not _SCREEN.search(text):
        return "not on the Mac"                          # "it's getting dark outside"
    if {p.split()[0] for p in parts if p} & {"left", "right", "top", "bottom", "swap"} and _SIDE_OF.search(text):
        return "not on the Mac"
    last = ([s for s in ctx.get("last_steps") or [] if hasattr(s, "op")] or [None])[-1] if float(ctx.get("last_age") or 0) < 90 else None
    ops = {{"nudge": "window", "volume": "volume", "brightness": "brightness", "scroll": "scroll", "zoom": "zoom"}.get(p.split()[0], "window" if p.split()[0] in WINDOWS else p) for p in parts}
    if ONLY_WAY.match(text) and (not last or ops != {last.op}):
        return "which one?"
    if last and last.op in ("tab", "site_tab") and ONE_LEFT.search(text) and not any("tab" in p for p in parts):
        return "which one?"                              # after a tab "that one" is a tab, not the window or the song
    if not last and ONLY_IT.match(text) and not all(re.match("open |quit |hide |restart ", p) for p in parts) and not ctx.get("sound") and ctx.get("front_app") not in actions.PLAYERS - actions.BROWSERS:
        return "which one?"
    return ""


# Asked for something the list has no command for, though one of its words stands in the sentence: off, erased or reset is not "sleep", "that one" is no song.
_POWER_OFF = re.compile(r"(?i)\bshut\w*(?: \w+){0,3} down\b|\bshut ?down|\b(?:turn|switch|power)\w* (?:\w+ ){0,3}off\b|\bpower off\b|\bformat\b|\bfactory\b|\berase\b|\bwipe\b|"
                  r"طف[يّ]\w*|[اإ]طف\w*|فورمات|مصنع|شت ?داون|امسح\w*")
_THAT = re.compile(r"(?i)\b(?:that thing|the other one|wallpaper|voice|language|theme|font)\b|هذاك|الخلفي[ةه]|صوتك|حقك")
_ALL = re.compile(r"(?i)\b(?:everything|every (?:\w+)|both|all (?:of|my|the|these|those|open|windows|tabs|apps|programs))\b(?! way)|(?<!\w)(?:كل|كلها|كلهم|جميع|الثنتين)(?!\w)")
_CLOCK = re.compile(r"(?i)الساع[ةه]\s+\S+")


def _other_thing(kind: str, text: str) -> bool:
    if kind in ("sleep mac", "lock"):
        return bool(_POWER_OFF.search(text) or _CLOCK.search(text))
    if kind.startswith("scroll"):
        return bool(re.search(r"(?i)\bshut\w*\b", text))
    if re.match(r"(?:close|quit|hide|minimize|closetab|reopentab)\b", kind) and _ALL.search(text):
        return True                                      # "close all my windows" is not one window
    return kind in ("another song", "next", "previous") and bool(_THAT.search(text))


# What is named, and which commands are about it. "Turn the sound down" is no scrolling, "undo that last change" no song.
_THINGS = {k: re.compile("(?i)" + v) for k, v in {
    "tab": r"\btabs?\b|(?<!\w)(?:ال|لل|ل)?(?:تاب|تبويب)", "window": r"\bwindows?\b|نافذ|نوافذ|شباك|ويندو", "sound": r"\b(?:sound|volume|audio|loud\w*|quiet\w*|hear|un-?mute|mute)\b|صوت", "light": r"\bbright\w*|\bblinding|\bdim\w*|\bdark\w*|\bglare|سطوع|[اإ]ضاء[ةه]|(?<!\w)(?:ال)?نور|ظلام|مظلم", "text": r"\b(?:text|font|letters?|words?)\b|(?<!\w)(?:ال)?(?:خط|كلام)(?!\w)",
    "wifi": r"\bwi-?fi\b|واي ?فاي", "subtitles": r"\b(?:subtitles?|captions?)\b|(?:ال)?ترجم[ةه](?!\w)", "song": r"\b(?:songs?|music|tracks?|tunes?|videos?|movie|episode|show|podcast|playlist|intro)\b|[اأ]غني|[اأ]غاني|موسيق|مقطع|فيديو|حلق[ةه]|فيلم|فلم",
    "page": r"\bpages?\b|\bscroll\w*|\bzoom\w*|صفح|سكرول|(?<!\w)(?:ال)?زوم", "typed": r"\b(?:undo|redo|typed|wrote)\b|\b(?:change|edit|typo)\b(?=\W*$)|كتبت", "timer": r"\btimer\b|تايمر|مؤقت"}.items()}
_ABOUT_IT = {**dict.fromkeys(("next", "previous", "another", "song", "her", "seek", "skip"), {"song"}), **dict.fromkeys(("play", "pause", "volume", "mute", "unmute"), {"song", "sound"}), **dict.fromkeys(("scroll", "back", "forward"), {"page"}), "zoom": {"page", "text"}, "reload": {"page", "tab"},
             "brightness": {"light"}, "close": {"window"}, "nudge": {"window"}, "undo": {"typed"}, "redo": {"typed"}}
_WHOSE_TAB = re.compile(r"(?i)\b(?:the|my|this|that|(?<!\w)ال) ?(?P<a>[\w.]+) tab\b|(?:^|\s)(?:تبويب|تاب) (?:ال)?(?P<b>[\w.]+)")


def _named_other(parts: list[str], text: str) -> bool:
    """One of these commands is about a thing that was not named, and a thing was named that none of them is about."""
    named = {k for k, rx in _THINGS.items() if rx.search(text)}
    about = [_ABOUT_IT.get(p.split()[0], set()) for p in parts if p.strip() and ":" not in p]
    left = named - {"text"} - set().union(*about) - {k for k in named if any(k in p for p in parts)}
    return bool(left) and any(a and not a & named for a in about)


# A verb and a name are not yet an order. When, unless, except, instead: LATER knows only some of them.
_NUM = r"(?:\d{1,2}(?::\d\d)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty)"
_AT = re.compile(rf"(?i)\bat (?:{_NUM}|night)\b|\b(?:by|in) (?:{_NUM}|noon|midnight)\b(?! (?:tabs?|windows?|apps?))")
_NOT_NOW = re.compile(r"(?i)\b(?:on|next|this|every) (?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\bnext (?:week|month|year|time)\b|\b(?:during|(?<!for a )(?<!a little )while(?! i (?:read|eat|write|cook|watch|listen|look)\b| i'?m (?:gone|away|out)\W*$)|unless|except|apart from|other than|instead of|rather than|in case|whether|how to)\b|"
                      r"\bfor (?:prayers?|the meeting|the call)\b|\b(?:all|every\w*|any\w*)(?: \w+)? but\b|\b(?:show|tell|teach) me (?:how|when)\b(?! (?:much|many|long|hot|cold|is|the|it|full)\b)|"
                      r"\b(?:assuming|otherwise|provided|suppos(?:e|ing)|depending|as long as|eventually|sooner or later|at some point|some ?day|one day|first thing|from now on|starting (?:from|on|next|tomorrow|today)|on my (?:signal|mark|word|count|go)|(?:at|on|in|during) the next (?!tab|page|window|song|track|screen|monitor|display)\w+|the last thing i|far from|"
                      r"no (?:need|reason|point)|better not|hold off|refuse|avoid|rather (?:not|you|we)|supposed to)\b|"
                      r"(?:^|\s)(?:عقب|[اأ]?ستني|لين|المر[ةه] الجاي[ةه]|[اأ]?فرضي|بشرط|حسب|(?:ما له|مال[هة]|ما في[هة]?|بدون) داعي|(?:مو|موب|مهوب|ما هو) لازم|من اليوم ورايح|(?:[اآأ]خر|نص|طول) الليل)(?=\s|$|[،,.؟!])|"
                      r"(?:^|\s)(?:[اإ]لا (?!ربع|ثلث)|(?<!الماك )(?<!الجهاز )(?<!اللابتوب )الليل[ةه]|الساع[ةه] (?!الحين)\S|يوم ال|وقت ال|[اأ]ثناء|قبل|بدل ال?\w+ ?$)")
# Taken back, or another name put in its place: "quit Spotify... no, Discord".
_TAKES_BACK = re.compile(r"(?i)\w\W*[,.…!;]\s*(?:no(?! more\b)|nope|wait|actually|sorry|(?:just )?kidding|forget it)\b|\w\W+(?:i mean|i meant|no wait|wait no|(?:actually )?forget (?:it|that)|scratch that|never ?mind)\b|\bleave (?:it|them|this|that)\b|"
                         r"\S\s+لا(?=\s|$)|\S\s+(?:قصدي|[اأ]قصد)(?=\s)")
_MANY = re.compile(r"(?i)\b(?:all|every|each|both|other|rest of)\b (?:the |my |of |these |those |open |other )*(?:tabs?|windows?|apps?)\b|(?:كل|باقي|بقي[ةه]) (?:ال)?(?:تبويبات|تابات|نوافذ|شي)")
# Things with a sound, a light, a lock or a door that are not this Mac.
ELSEWHERE = re.compile(r"(?i)\b(?:tv|telly|television|radio|iphone|ipad|(?<!on the )(?<!on my )(?:phone|mobile)|a/?c|air ?con\w*|heat(?:er|ing)?|(?<!there's a )(?<!there is a )fan|lamp|candle|oven|stove|fridge|freezer|microwave|washing machine|dishwasher|(?<!at the )(?<!at my )(?:doors?|gate)|garage|curtains?|blinds|car|bike|truck)\b|"
                       r"(?:^|\s)(?:و|ب|ل)?(?:ال|لل)?(?:تلفزيون|تلفاز|راديو|جوال|جوالي|موبايل|مكيف|دفاي[ةه]|مروح[ةه]|لمب[ةه]|فرن|ثلاج[ةه]|غسال[ةه]|باب|سيار[ةه]|ستار[ةه])(?=\s|$|[،,.؟!])")
_ONLY_SOME = re.compile(r"(?i)\bnotifications?\b|\bmute (?:me|us|him|her|them)\b|\b(?:this|the|that) (?:tab|chat|group|call|channel)\b|[اإ]شعار|قروب|محادث")
_MADE_TO = re.compile(r"(?i)\b(?P<v>tell|ask|remind|get|have|make|let|want|need|help) (?P<n>\w+) (?:to )?(?:open|close|quit|shut|lock|mute|unmute|turn|play|pause|stop|hide|restart|switch|put|take|scroll|save|copy|type|press|click)\b|(?:^|\s)خلي? (?P<a>\S+) ي\w+")
_SAYS = re.compile(r"(?i)\b(\w+) (?:says?|said)\b|(?:^|\s)(\S+) (?:[يت]قول|قالت?)(?=\s)")
_ABOUT = re.compile(r"(?i)^\W*(?:the|my|our|this|that) (\w+) (?:is|are|was|looks|sounds)\b")
_ITS_PLACE = re.compile(r"(?i)\b(?:in|on|at|from|for|inside|via|using|(?<!rid )(?<!out )(?<!sick )(?<!tired )of|about)\s+(?:the |my )?$|(?:^|\s)(?:في|على|علي|حق|حقت)\s+$")
_GOES_ON = re.compile(r"(?i)^(?:\W*$|\s*[,،.;!?؟…]|(?:'s)?\s+(?:app|application|program|windows?|and|then|please|pls|now|right|real|quick\w*|for (?:me|now|good)|too|also|as well|down|up|away|out|off(?=\W*$| (?:my|the) (?:screen|desktop|mac)| completely| entirely| now| please)|for an? (?:bit|while|moment|minute|second|sec)|a fresh start|again|completely|entirely|fully|gone|closed|hidden|"
                      r"is|it'?s|because|cause|cuz|since|so|before|i|i'?m|we'?re|from (?:my|the|this) (?:screen|view|sight|desktop)|needs|has|should|must|any ?more|disappear|a (?:restart|rest|break)|immediately|asap|orbit|thanks|thank|aside|behind|can (?:go|close|leave|be closed)(?=\W*$| away| now| please)|"
                      r"اليوم|لليوم|[اأ]ب[يغ]\w*|[اأ]حتاج|[اأ]?فتحي|شغلي|حطي|عطيني|هاتي|جيبي|ور[يّ]ني|خلصت|يروح|تروح|يختفي|تطبيق|بليز|لو|معلق\w*|ثقل\w*|علق\w*|خرب\w*|الله|نها[يئ]\w*|عن (?:الشاش[ةه]|وجهي)|رستر\S*|الحين|تكفين|طيب|و\S*|بسرع[ةه]|خلاص|كامل|مر[ةه]|شوي|عشان|لان\w*|يا|ثم|بعدين|كمان|عني|من (?:الشاش[ةه]|قدامي)|ما|(?:سكر|[اأ]?قفل|شيل|[اأ]?خف|طف|خب|وخر)\S*)(?!\w))")


_HIS = re.compile(r"((?:hide|quit|close|restart)\s+)حقت?\s+$")                 # "سوي hide حق Safari"
_FINISHED = re.compile(r"(?:^|\s)(?:و|ف)?خلصت\s")      # "my work in Reminders is done, close it"


_APP_SAID = re.compile(r"(?i)\b(\w+) (?:app|application|program)\b|(?:تطبيق|برنامج) (\w+)")
_IN_THE_APP = re.compile(r"(?i)\W+(?:of|that|which)\b|\W+(?:i|you|he|she|we|they)(?:'ve)? (?:just )?(?:sent|took|made|wrote|saved|got|downloaded|shared|showed|gave|copied|had|was|were|edited|mentioned)\b|\s+(?:اللي|الي|حق(?!ي|نا)\w*)(?!\w)")
_WHOSE = re.compile(r"(?i)\b(?:the|my|our|his|her|their|those|these)\s+$")
_GET_MY = re.compile(r"(?i)\W*(?:please |can you |could you |orbit |hey )*(?:get|give|show)(?: me)? (?:the|my) (.+?)(?: (?:for me|please|now))*\W*")

_FROM_IT = re.compile(r"(?i)(?:^|\s)(?:عطي?ني|هاتي?|جيبي?|ور[يّ]ني|طلعي?|get|give|bring|show|find|read)\s+(?:me\s+|لي\s+)?(\S.*?)\s+(?:من|في|from|in|out of)\s+(?:the\s+|my\s+)?(?:google\s+|microsoft\s+)?$")


def _from_it(before: str) -> bool:
    """"give me Ali's number from ...", "عطيني رقم علي من ...": another thing is wanted, whatever word the sentence begins with. In "get me back in ..." nothing
    is."""
    m = _FROM_IT.search(before)
    return bool(m) and not all(re.fullmatch(rf"(?i){_AT_REST}|{_SMALL}|over|inside", w) for w in re.findall(r"[^\W_]+", m[1]))


def _something_in(name: str, text: str) -> bool:
    """Something in the app is wanted, not the app: "the photos I sent you", "رسايل ابوي", "get my mail". The name has to stand there like that everywhere in
    the sentence."""
    if (m := _GET_MY.fullmatch(text)) and name in instant.ASKS_FOR_CONTENT and _same(m[1], name):
        return True                                      # the quick rules leave it to Claude for the same reason
    words, found = list(re.finditer(r"[\w'.]+", text)), False
    asked = bool(re.search(r"(?i)\b(?:open|launch)\b|فتح", text))
    for w in words:
        inside = w[0][0] == "ب" and _same(w[0][1:], name)          # "بالنوتس"
        if not inside and not _same(w[0].rstrip("."), name):
            continue
        rest = text[w.end():]
        if not asked and _from_it(text[:w.start()] + "في " * inside):
            found = True
            continue
        if _WHOSE.search(text[:w.start()]) and _IN_THE_APP.match(rest) or re.match(r"[\u0621-\u064a]", w[0]) and (
                _IN_THE_APP.match(rest) or name in instant.ASKS_FOR_CONTENT and not w[0].startswith("ال") and re.match(r"\s+[\u0621-\u064a]", rest) and not _GOES_ON.match(rest) and not AFTER_NAME.match(rest) and not re.match(r"\s+(?:قدام\w*|هنا)(?!\w)", rest)):
            found = True
        else:
            return False
    return found


def _meant(name: str, text: str) -> bool:
    """This app itself is to be closed or hidden, not something in it ("the poll in WhatsApp", "Discord notifications"). A name that was not said again is the
    one from before."""
    words, there = list(re.finditer(r"[\w'.]+", text)), False
    for n in (4, 3, 2, 1):
        for i in range(len(words) - n + 1):
            a, b = words[i].start(), words[i + n - 1].end()
            part = text[a:b].rstrip(".")
            if _same(part, name) or n == 1 and part[:1] in "وفبل" and len(part) > 3 and _same(part[1:], name):
                there = True
                if not text[:a].strip(" ,.") and _HAS_A_FAULT.match(text[a + len(part):]):
                    return True                          # "Safari froze again, restart it"
                before = _HIS.sub(r"\1", text[:a])
                if (not _ITS_PLACE.search(before) or _FINISHED.search(before)) and _GOES_ON.match(text[a + len(part):]):
                    return True
    return not there


_NOT_THIS = re.compile(r"(?i)(?:\b(?:not|except|instead of|rather than|these|those)|(?:^|\s)(?:مو|موب|مهوب|بدال|بدل|[اإ]لا))\s+(?:the |my )?(?:ال|ل)?$")
_STAYS = re.compile(r"(?i)(?:\b(?:keep|leave)|(?:^|\s)و?خلي)\s+(?:the |my )?$")
_COMES_FROM, _BESIDE_IT = re.compile(r"(?i)\bfrom\s+(?:the |my )?$"), re.compile(r"(?i)\bnext to\s+(?:the |my )?$")


def _set_aside(verb: str, name: str, text: str, alone: bool) -> bool:
    """Wherever this app stands in the sentence, it is the one that is not meant."""
    words, hits = list(re.finditer(r"[\w'.]+", text)), []
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            if _same(text[words[i].start():words[i + n - 1].end()].rstrip("."), name):
                before = text[:words[i].start()]
                hits.append(bool(_NOT_THIS.search(before) or verb in ("quit", "hide", "restart", "minimize") and _STAYS.search(before) or verb == "open" and (_COMES_FROM.search(before) or alone and _BESIDE_IT.search(before))))
    return bool(hits) and all(hits)


_NEXT_WHAT = re.compile(r"(?i)\b(?:next|previous) (?!songs?\b|tracks?\b|one\b|tunes?\b|video\b|episode\b|please\b|thing\b|now\b|again\b|music\b|short\b|reel\b|clip\b|and\b|then\b|in\b|on\b|for\b)\w+")
_HAS_A_FAULT = re.compile(r"(?i)^(?:'s)?\s+(?:is |has |was |isn'?t |doesn'?t |won'?t )?(?:just |been |all |totally |completely )*(?:responding|respond|frozen|froze|freezes|freezing|crash\w*|hangs?|hanging|hung|stuck|stopped|stops|died|dead|broke|broken|acting|not (?:responding|working)|slow|laggy|lagging)\b.*\bit\b")
_LESS = re.compile(r"(?i)\b(?:minus|negative) \w+|(?<!\S)-\d|(?<!\w)(?:سالب|ناقص)(?!\w)")
_ROW = re.compile(r"(?i)(?:please )?(?:open|close|quit|shut|lock|mute|play|pause|hide|minimi[sz]e|restart)(?: \S|$)|(?:افتحي|سكري|اقفلي|شغلي|وقفي|خبي)(?!\w)")
_SHUTS, _STARTS = re.compile(r"(?i)\b(?:shut|close|quit|kill|exit)\b|(?<!\w)(?:سكر|اقفل|قفل)"), re.compile(r"(?i)re-?(?:start|open|launch)|\b(?:open|start|launch|fresh)\b|(?<!\w)(?:افتح|شغل|رستر|جديد|ارجع)|\bback\b")
_INTO_FULL = re.compile(r"(?i)رجع\w*\s+(?:ل|الى |على )?(?:full|فل)")
_FULL_IS_BAD = re.compile(r"(?i)\bfull ?-?screen(?: mode)?(?:'s|\s+is|\s+keeps)?\s+(?:(?:really|just|so|too|kind of|always|only)\s+)*(?:annoy|bother|bugg|distract|confus|kill|driv|hurt|sucks?|bad|awful|horrible|terrible|stuck|too much)")
_BESIDE = re.compile(r"(?i)\b(?:next to|beside|alongside) (?:each other|one another)\b|\bside by side\b|\bsplit (?:the )?screen\b|(?:جنب|جمب|بجنب|بجانب) بعض")
_OF_WINDOW = {"fullscreen", "exit_fullscreen", "maximize", "minimize", "left", "right", "topleft", "topright", "bottomleft", "bottomright", "center", "close"}


_OPENS = re.compile(r"(?i)^\W*(?:(?:can|could|would|will) you |please |just |now )*(?:open|launch|start)\b|^\W*(?:ممكن )?(?:ا?فتح\w*|شغل\w*)")
_ON_IT = re.compile(r"(?i)\b(?:page|section|button|menu|link|tab|icon|item|result|option|setting|dropdown|picture|video|one|first|second|third|last|email|mail|message|chat|file|folder)s?\b|صفح|قسم|زر|قائم|القائمة|رابط|اول|أول|ثاني|ثالث|اخر|آخر|رسال|ايميل|ملف|مجلد|محادث|صور|فيديو|مقطع|خيار")
_TABS = re.compile(r"(?i)\b(?:tabs?|windows?|apps?|door)\b|تبويب|تاب|نوافذ|نافذ|صفح|برنامج|برامج|تطبيق")


def _not_so(out: str, text: str, ctx: dict) -> str:
    """Why this sentence is no order for now, for her, or for this whole thing, although verb and name stand in it."""
    parts = [" ".join(p.split()) for p in out.strip().strip(".").lower().split(", ")]
    if any(TIMER.fullmatch(p) for p in parts) and _LESS.search(text):
        return "not his number"                          # "in minus five minutes"
    if any(p.startswith("press") for p in parts) and _OPENS.search(text) and not _ON_IT.search(text):
        return "an app she doesn't know"                # "open sef ari" is no button of that name; Claude can guess what is meant
    if any(CARRY.fullmatch(p) for p in parts):
        mine = text                                      # without the carried words: a song may be called "Next Friday"
        for p in out.strip().strip(".").split(", "):
            if (m := CARRY.fullmatch(" ".join(p.split()))) and (his := given(m[2], text)):
                mine = mine.replace(his, " ", 1)
        if _NOT_NOW.search(mine):
            return "not now, or not all of it"
    acts = [p for p in parts if not CARRY.fullmatch(p) and not TIMER.fullmatch(p) and not p.startswith("tell ")]
    if not acts:
        return ""
    if _NOT_NOW.search(re.sub(r"(?i)\bbefore\b|قبل", " ", text)) or _AT.search(text) and not all(re.match(r"volume|brightness|speed|seek|tab |pick ", p) for p in acts):
        return "not now, or not all of it"
    if instant.ONCE_THAT.search(text):
        return "later"
    if instant.TAKES_BACK.search(instant._bare(SOFT.sub("", text.strip()))) or _TAKES_BACK.search(re.sub(r"(?i)^\W*(?:(?:no|nope|wait|لا)\W+)+|\bone i mean(?:t)?\b", "", SOFT.sub("", text.strip()))):
        return "taken back"
    if why := instant.not_hers(text):
        return why
    if ELSEWHERE.search(text) or "close" in acts and re.match(r"(?i)\W*(?:excuse me|pardon)\b", text):
        return "not on the Mac"
    for m in _MADE_TO.finditer(text):
        w = m["n"] or m["a"]
        if m["v"] and m["v"].lower() in ("tell", "ask", "remind") or not re.fullmatch(rf"(?i)you|me|us|to|things?|everything|all|{_AT_REST}|{_SMALL}", w) and not _MAC_WORD.fullmatch(w) and not actions.resolve(w) and not actions.missing(w):
            return "somebody else"
    if any((m[1] or m[2]).lower() not in ("i", "just", "already", "انا", "أنا") for m in _SAYS.finditer(text)):
        return "somebody else"
    if len([x for x in re.split(r"(?i)\s*[,،;]\s*(?:and |then |و)?|\s+and\s+(?:then\s+)?", text.strip()) if _ROW.match(x)]) > max(2, len(parts)):
        return "more than that"                          # five orders in a row, and only three came back
    if len(acts) == len(parts) and not any(re.match(r"showtab |closetab |settings ", p) for p in acts) and _left_out(acts, text):
        return "more than that"
    if any(p in ("next", "previous") for p in acts) and _NEXT_WHAT.search(text):
        return "something else"                          # "go to the next top"
    if re.match(r"right(?! half| side)\b", acts[0]) and re.match(r"(?i)\W*right\s*[,.]", text) and len(re.findall(r"(?i)\bright\b", text)) == 1:
        return "not in his words"                        # "Right, uh, Discord please"
    if any(p.startswith("restart ") for p in acts) and _SHUTS.search(text) and not _STARTS.search(text):
        return "something else"                          # "shut it again"
    if "exit_fullscreen" in acts and _INTO_FULL.search(text) or "fullscreen" in acts and _FULL_IS_BAD.search(text):
        return "the other way round"
    if all(p.startswith("open ") for p in parts) and _BESIDE.search(text):
        return "more than that"                          # "I want both Safari and Notes next to each other": opening them is only half of it
    if any(p in _OF_WINDOW for p in acts) and not any(p.startswith("open ") for p in acts) and (front := actions.resolve(str(ctx.get("front_app") or "")) or ctx.get("front_app")) \
            and any((a := actions.resolve(w)) and a != front for w in re.findall(r"(?<=\s)[A-Z][\w.]+", text)):
        return "not that window"                         # "I want Notes to fill the screen", and another app is in front
    ends = [p for p in acts if re.match(r"(?:quit|hide|restart) |(?:close|closetab|mute|unmute|lock)\b", p)]
    if ends and re.search(r"(?i)\w\W+or\b", text):
        return "one or the other"
    if any(p in ("close", "closetab") for p in ends) and _MANY.search(text) or any(p in ("mute", "unmute") for p in ends) and _ONLY_SOME.search(text):
        return "not all of it"
    if any(p in ("lock", "close", "save", "undo") for p in acts) and len(said := _pieces(text)) > 1 and _IT.search(said[-1]) and (m := _ABOUT.match(said[0])) \
            and not re.fullmatch(r"(?i)thing|one|stuff", m[1]) and not any(_MAC_WORD.fullmatch(w) or actions.resolve(w) for w in re.findall(r"\w+", said[0])):
        return "which one?"                              # "the game is over, close it"
    if any(p.startswith("open ") and (t := actions.resolve(p[5:])) and _something_in(t.name, text) for p in acts):
        return "something in it"
    if any((m := re.fullmatch(r"(open|quit|hide|restart|minimize) (.+)", p)) and _set_aside(m[1], m[2], text, len(parts) == 1) for p in acts):
        return "not that one"
    if any(re.search(rf"(?i)\bnot (?:the |my |this )?(?:whole )?{w}\b|(?:^|\s)(?:مو|موب) (?:ال|هال)?(?:{ar})", text) for p, w, ar in (("close", "window", "نافذ|شباك"), ("closetab", "tab", "تبويب|تاب")) if p in acts):
        return "not that one"                           # "close this tab, not the window"
    if any((m := re.fullmatch(r"(?:quit|hide|restart) (.+)", p)) and not _meant(m[1], text) for p in acts):
        return "something in it"
    if _named_other(acts, text):
        return "something else"
    if "closetab" in acts and any(actions.resolve(m["a"] or m["b"]) for m in _WHOSE_TAB.finditer(text)):
        return "not that tab"                           # "close the Spotify tab" is not the one in front
    if "lock" in acts and _TABS.search(text) and not ("close" in acts and re.search(r"(?i)\block (?:the|my|this) (?:screen|mac|computer|laptop)\b|[اأ]?قفلي? (?:ال)?(?:شاش[ةه]|ماك|جهاز)", text)):
        return "something else"                         # "close all the tabs": the Arabic word for it is also the one for locking
    return ""


# A complaint that can mean only one command: "this text is way too small". The whole sentence has to be this and nothing more ("the letters from the bank are
# too small" is not). What is easily taken back is done at once (_plain_complaint), the rest only when the model names it too.
_VERY = r"(?:(?:just|really|so|too|way|far|a bit|a little|kind of|kinda|super|pretty|still|all|very|much|completely|totally|getting|become|gotten)\s+)*"
_CANT = r"i can(?:'?t|not)(?: even| really| hardly)? (?:read|see|make out)(?: (?:it|them|this|a thing|anything|a word))?"
_AROUND_HERE = (rf"(?:\W+(?:for me|for my eyes|to read|in here|here|now|right now|again|today|tonight|at (?:night|this hour|this time of night)|please|honestly|man|and|so|that|it hurts|it'?s hard to read|{_CANT}|my eyes (?:hurt|are (?:watering|burning|hurting))|"
         r"it (?:never|won'?t|doesn'?t|didn'?t|hasn'?t) (?:finish(?:ed)? )?load(?:ed|ing)?(?: properly)?))*")
_THIS, _IS_SO = r"(?:the|this|that|these|those|my|all (?:the|this|these))", rf"(?:'s|'re| is| are| looks?| seems?| got) {_VERY}"
_WRITING = r"(?:text|letters?|words?|font|writing|print|page|website|site|article)(?: here)?(?: (?:on|in) (?:this|the|my) (?:page|screen|site|window|article|website))?"
_THE_SCREEN, _TUNE, _PAGE = r"(?:screen|display|monitor)", r"(?:song|track|tune|music)", r"(?:page|site|website|tab)"
_LOAD = r"(?:never|won'?t|doesn'?t|didn'?t|hasn'?t|isn'?t|not) (?:finish(?:ed)? |even )?(?:load(?:ed|ing)?|open(?:ing)?)"
_GONE = r"(?:\s+(?:while|when) i'?m (?:gone|away|out|not here))?"
_AR_VERY = (r"(?:\s+(?:مر[ةه]|جدا|حيل|واجد|كثير|بزياد[ةه]|زياد[ةه]|علي|عن اللزوم|شوي|صاير[ةه]?|الحين|هنا|هذا|هذي|و?ما (?:[اأ]قدر|[اأ]عرف|قدرت) [اأ](?:قرا|شوف)\w*|و?ما (?:ينقر[ايى]|يبان|ينشاف)(?: شي)?|مو واضح[ةه]?))*")
_AR_WRITING, _AR_SCREEN = rf"(?:ال|هال)(?:خط|كلام|كتاب[ةه]|حروف|نص|صفح[ةه])(?: (?:اللي هنا|بالصفح[ةه]|في الصفح[ةه]))?{_AR_VERY}", rf"(?:ال|هال)شاش[ةه]{_AR_VERY}"
_AR_TUNE, _AR_HURTS = r"(?:ال|هال)(?:[اأ]غني[ةه]|موسيق[ىا])(?: هذي)?", r"(?:[تي]?(?:وجع|عور|حرق|صدع|عمي)(?:ني|تني)?|صدع|تعبت|تعبان[ةه]|ت?عورتني)"
_NEEDS = [(a, re.compile(rf"(?i)(?:{b})\W*")) for a, b in (
    (r"zoom in", rf"{_THIS} {_WRITING}{_IS_SO}(?:small|tiny|little|microscopic|unreadable|hard to read){_AROUND_HERE}|{_AR_WRITING} (?:صغير|ناعم|دقيق)[ةه]?{_AR_VERY}(?: من صغره)?|(?:ال|هال)(?:خط|كلام|كتاب[ةه]) ما ينقر[ايى](?: من صغره\w?)?|ما [اأ]قدر [اأ]قر[اى] (?:هال|ال)(?:خط|كلام|كتاب[ةه])(?: الصغير[ةه]?)?"),
    (r"zoom out", rf"(?:everything on (?:this|the) (?:page|site)|{_THIS} {_WRITING}){_IS_SO}(?:big|huge|enormous|gigantic|giant|massive){_AROUND_HERE}|{_AR_WRITING} (?:كبير|ضخم)[ةه]?{_AR_VERY}"),
    (r"volume down(?: little| lot)?|mute", rf"it{_IS_SO}(?:loud|noisy){_AROUND_HERE}|{_THIS} (?:sound|video|volume|{_TUNE}){_IS_SO}(?:loud|deafening|blasting|killing (?:me|my ears)|hurting my (?:ears|head)|giving me a headache|blowing my (?:head|ears) off){_AROUND_HERE}|my (?:ears|head) hurts? from (?:this|the|that) (?:sound|{_TUNE})|"
                                           rf"(?:راسي|[اأ]ذ[ان]\w*) {_AR_HURTS} من (?:هال|ال)(?:صوت|[اأ]غني[ةه]|موسيق[ىا])(?: العالي[ةه]?)?|(?:{_AR_TUNE}|(?:ال|هال)صوت) {_AR_HURTS} (?:ال)?(?:راس|راسي|[اأ]ذني|[اأ]ذاني)(?: من علوه?ا?)?"),
    (r"mute|pause", r"[اأ]ب[يغ]\w* (?:شوي[ةه]? )?هدوء(?: شوي[ةه]?)?(?: (?:الحين|دقيق[ةه]))?"),
    (r"volume up(?: little| lot)?|unmute", rf"it{_IS_SO}(?:quiet|low|faint){_AROUND_HERE}|i can(?:'?t|not| barely| hardly)(?: even| really)? (?:hear|make out) (?:a word|anything|a thing|what|half of what)(?: of)?(?: what)?(?: (?:he|she|they|it)(?:'?s|'?re| is| are)? (?:say(?:s|ing)?|singing|talking about))?|"
                                           r"(?:ما|مو قادر) (?:[اأ]قدر )?(?:[اأ]سمع|سمعت|[اأ]سمعه)(?: شي| ولا شي| ولا كلم[ةه]| زين)?(?: من)?(?: (?:اللي|وش) [يت]قول(?:ه|ون|ونه)?)?(?: (?:و?الصوت|صوته) (?:واطي|ضعيف|قصير))?"),
    (r"brightness down(?: little| lot)?|dark", rf"{_THIS} {_THE_SCREEN}{_IS_SO}(?:bright|blinding(?: me)?|glaring|(?:hurting|burning|killing) my eyes){_AROUND_HERE}|my eyes (?:hurt|are (?:burning|hurting|watering|killing me)) from (?:this|the|my) {_THE_SCREEN}|"
                                               rf"(?:عيوني|عيني|عيون) {_AR_HURTS} من (?:هال|ال|(?:نور|ضو|قو[ةه]) (?:هال|ال))شاش[ةه]{_AR_VERY}|{_AR_SCREEN} {_AR_HURTS} (?:ال)?(?:عين|عيون|عيوني|عيني){_AR_VERY}"),
    (r"brightness up(?: little| lot)?", rf"{_THIS} {_THE_SCREEN}{_IS_SO}(?:dark|dim|black|hard to see){_AROUND_HERE}|(?:ما [اأ]شوف (?:شي|زين)\s+)?ال?شاش[ةه]{_AR_VERY} (?:مظلم|غامق|معتم|خافت|طافي)[ةه]?{_AR_VERY}(?: ما [اأ]شوف (?:شي|زين))?"),
    (r"reload", rf"{_THIS} {_PAGE}(?: is| looks| seems| got| has| just| still| all| came up| comes up| it'?s)* (?:stuck|frozen|froze|broken|blank|empty|white|half loaded|hangs?(?: there)?(?: half loaded)?|{_LOAD}){_AROUND_HERE}|"
                r"(?:هال|ال)(?:صفح[ةه]|موقع) (?:معلق[ةه]?|علقت?|واقف[ةه]?|طلعت? (?:بيضا|[اأ]بيض|فاضي[ةه]?)|ما [يت]?(?:حمل|فتح)\w*|ما (?:اكتملت|رضت? [يت]فتح))(?:\s+(?:و?ما [يت](?:حمل|فتح)|علي|مر[ةه]|من زمان))*"),
    (r"reopentab", r"i (?:didn'?t mean to (?:close|shut)|(?:accidentally |just )*(?:closed|shut|killed)) (?:that|the|this|my|a|the wrong) (?:last |wrong )?tab(?: (?:by (?:accident|mistake)|accidentally))?\W+(?:(?:and|but|so) )?(?:i (?:want|need|needed)|can i (?:have|get)|get|bring|give) (?:it|that)(?: me)?(?: back)?(?: please)?|"
                   r"i (?:(?:closed|shut|killed) (?:that|the|this|my|a|the wrong) (?:last |wrong )?tab (?:by (?:accident|mistake)|accidentally)|accidentally (?:closed|shut) (?:that|the|this|my|a) (?:last )?tab|(?:closed|shut) the wrong tab)|i needed that tab(?: i just (?:closed|shut))?|(?:سكرت|قفلت) (?:ال|هال)(?:تاب|تبويب)[ةه]? (?:بال|ال)غلط"),
    (r"next|another song", rf"(?:this|that) {_TUNE}{_IS_SO}(?:old|boring|annoying|awful|terrible|bad|stale|repetitive|not (?:good|it)){_AROUND_HERE}|i'?(?:m|ve)(?: had| got)? {_VERY}(?:over|bored (?:of|with)|sick of|tired of|fed up with|enough of|done with) (?:this|that) {_TUNE}|i'?ve heard (?:this|that) (?:song|track|tune|one) (?:a (?:hundred|thousand|million)|too many|so many|enough) times|"
                           rf"i'?m not (?:in the mood for|feeling) (?:this|that) {_TUNE}|{_AR_TUNE} (?:ممل[ةه]|طفشت\w*|زهقت\w*|تطفش|شين[ةه]|ما عجبتني|سمعتها (?:كثير|واجد|مي[ةه] مر[ةه])){_AR_VERY}|(?:طفشت|زهقت|مليت|شبعت) من (?:هال|ال)(?:[اأ]غني[ةه]|موسيق[ىا])"),
    (r"previous", rf"the (?:one|{_TUNE}) before(?: (?:this|that|it))? was {_VERY}(?:nicer|better)|(?:ال[اأ]غني[ةه] )?اللي قبل(?:ها)? (?:كانت )?[اأ](?:حلى|حسن|زين)"),
    (r"bigger|maximize", rf"(?:the|this|my) window{_IS_SO}(?:small|tiny|narrow|cramped){_AROUND_HERE}|(?:هال|ال)ناف[ذد][ةه]{_AR_VERY} (?:صغير|ضيق)[ةه]{_AR_VERY}"),
    (r"minimize|hide", r"(?:the|this|that) window(?:'?s| is| keeps getting| gets| keeps being)(?: always| just)? in (?:my|the) way|(?:هال|ال)ناف[ذد][ةه] (?:مضايقتني|ساد[ةه] (?:علي )?(?:ال)?(?:شاش[ةه]|كل شي)|بوجهي|بطريقي|مزعج[ةه])"),
    (r"scroll bottom|scroll down(?: little| lot)?", r"there'?s (?:something|more)(?: further)?(?: down)? (?:at|near|on|down) (?:the (?:bottom|end) of )?(?:this|the) (?:page|article|site|list|document)(?: (?:that )?i (?:want|need|have) to (?:see|read|check|look at))?|في[هة]? شي تحت (?:بال|في ال|ب?هال)صفح[ةه](?: [اأ]ب[يغ]\w* [اأ]شوف\w*)?"),
    (r"lock", rf"(?:i'?m (?:leaving|heading out|going out|stepping (?:out|away)|off to \w+(?: \w+)?)(?: for a (?:bit|while|minute|moment)| now)?\W+(?:and |so )?)?(?:make sure (?:that )?)?(?:nobody|no one)(?: else)? (?:should|can|gets?|may|is allowed to|could)?\s*(?:get into|gets into|use|uses|touch|touches|open|see) (?:this|my) (?:mac|computer|laptop|screen){_GONE}|"
              r"(?:(?:[اأ]نا )?(?:طالع[ةه]?|بطلع|بقوم|بروح)(?: [اأ]صلي| شوي| برا)?\s+)?و?(?:ما [اأ]ب[يغ]\w* [اأ]حد|محد|لا [اأ]حد) (?:يفتح|يدخل|يستخدم|يلمس|يشوف)(?: على)? (?:جهازي|الجهاز|الماك|ماكي|اللابتوب|لابتوبي|شاشتي|كمبيوتري)"),
    (r"tell time", r"i (?:wonder|have no idea|don'?t know|forgot) what time it is(?: now| right now| already)?|i'?(?:ve)? ?lost track of (?:the )?time|(?:ما [اأ]دري كم الساع[ةه]|ضيعت الوقت)(?: كم صارت?)?"),
    (r"tell battery", r"i (?:wonder|have no idea|don'?t know|forgot) how much (?:battery|charge|juice|power) (?:i'?ve got|i have|is|there is|we'?ve got|my mac has|this mac has|the mac has)(?: left)?(?: on (?:this|my|the) (?:mac|laptop|computer))?"),
    (r"tell rain", r"i wonder (?:if|whether) it(?:'?ll| will|'?s going to|'?s gonna| is going to) rain(?: today)?|(?:ما [اأ]دري|يا ترى) (?:ب?تمطر|بيمطر)(?: اليوم)?"),
    (r"song any", r"(?:some|a (?:bit|little) of) (?:nice |good |background |soft )*music would be (?:really )?(?:nice|lovely|great|good|perfect)|ناقصنا موسيق[ىا]"),
    (r"quit @|hide @", r"i'?ve had (?:quite )?enough of (?P<a>\S+(?: (?!for\b|today\b|now\b)\S+)?)(?: (?:for|today)(?: (?:one|a) day| today| now)?)|(?P<b>\S+(?: \S+)?) can go(?: away)?(?: now)?(?:\W+i'?m (?:done|finished)(?: (?:there|here|with it))?)?|شبعت من (?:ال)?(?P<c>\S+)(?: (?:اليوم|خلاص))?"),
    (r"restart @", r"(?P<a>\S+(?: \S+)?) (?:is|has been|'s been|got|keeps?)? ?(?:frozen|stuck|hanging|freezing|broken|acting up)(?: again| for (?:ages|a while|minutes|hours))?(?:\W+(?:and |so )?it (?:really )?(?:needs|wants|could use) an? (?:restart|fresh start))|(?P<b>\S+) (?:مجمد|معلق|خربان|علق)(?: من (?:ساع[ةه]|زمان|اول))?(?: و?(?:يبي ?له|يحتاج) (?:ر[يى]?ستارت|restart|[اإ]عاد[ةه] تشغيل|تشغيل(?: من)? جديد))"),
)]
_SIGH = re.compile(r"(?i)^(?:(?:ugh|argh|oh no|oh god|oh man|man|damn|honestly|i think|i feel like|it seems|seems like|والله|[اأ]وف+|يا ربي|يا الله|[اأ]حس(?: [اأ]ن)?|شكل)[\s,،.!]+)+")


def _needs(text: str) -> re.Pattern | None:
    """The command this complaint can mean, or None when it is no such complaint."""
    plain = SOFT.sub("", _SIGH.sub("", SOFT.sub("", text.strip()))).strip(" ,.!?،؟")
    for cmds, whole_ in _NEEDS:
        if m := whole_.fullmatch(plain):
            app = next((x for x in m.groupdict().values() if x), "") if "@" in cmds else ""
            if "@" not in cmds or (app := actions.resolve(app)):
                return re.compile(cmds.replace("@", re.escape(app.name)) if app else cmds)
    return None


_ON_A_NAME = re.compile(r"(?i)\b(?:open|launch|close|shut|quit|kill|hide)\s+(?:up |down )?(?:the |my )?(?:app |browser )?(?=[^\W\d_])|(?<!\w)(?:و|ف)?(?:[اأ]?فتحي|سكري|[اأ]?قفلي|[اأ]خفي)\s+(?:لي |عني )?(?:متصفح |تطبيق |برنامج )?(?=\w)")
_AND_ONE_MORE = re.compile(r"(?i)\s*,\s*(?:and |و)?|\s+and\s+(?:the |my )?|\s+و\s?")


def _left_out(parts: list[str], text: str) -> bool:
    """An app was named with an order of its own, or in a row with others ("close Mail, Messages and Discord"), and the model left it out."""
    def named(at: int):
        for n in (2, 1):
            if (m := re.compile(rf"[\w'.]+(?:\s+[\w'.]+){{{n - 1}}}").match(text, at)) and not _MAC_WORD.fullmatch(w := m[0].rstrip(".")) and (t := actions.resolve(w)):
                return t.name, at + len(w)
        return None
    done = " ".join(parts).lower()
    for m in _ON_A_NAME.finditer(text):
        at = m.end()
        while got := named(at):
            if got[0].lower() not in done:
                return True
            if not (more := _AND_ONE_MORE.match(text, got[1])):
                break
            at = more.end()
    return False


_NEVER_ALONE = re.compile(r"lock|reload|quit|restart|song|minimize")


def _plain_complaint(text: str, lang: str, ctx: dict) -> list[Step] | None:
    """The first meaning of a complaint, done without the model, but only what one word takes back. Closing, locking and loading again need the model's word as
    well."""
    if not (need := _needs(plainer(text))) or _NEVER_ALONE.match(need.pattern):
        return None
    return judge(re.sub(r"\(.*?\)\?", "", need.pattern).split("|")[0], text, lang, ctx)[0]


def _held(text: str) -> str:
    if _no_order(text):
        return "no order"
    return "later" if LATER.search(text) and not PROOF["timer"].search(text) and not (PROOF["takeback"].search(text) and not LATER.search(re.sub(r"(?i)\bbefore\b|قبل", " ", text))) and not (re.search(r"(?i)tomorrow|بكر[ةه]", text) and (TELLS["weather"].search(text) or TELLS["rain"].search(text))) else ""


def no_ask(text: str) -> str:
    """Why this sentence is not for the model at all: nothing is asked, or not for now. A reason in front of the order is allowed."""
    text = plainer(text)
    if _needs(text):
        return ""
    why = _held(text)
    return "" if why and (two := _why_first(text)) and not _held(two[1]) else why


def judge(out: str, text: str, lang: str, ctx: dict) -> tuple[list[Step] | None, str]:
    """(steps, "") or (None, why not). The reason goes into her numbers and shows what the model should learn next."""
    text = plainer(text)
    if _other_thing(out.strip().strip(".").lower(), text):
        return None, "something else"
    cmd = out.strip().strip(".")
    if (need := _needs(text)) and need.fullmatch(cmd) and (ctx.get("sound") or not re.match("volume|mute|unmute|pause|next|another|previous", cmd)):
        if got := instant.match(SAY[cmd].replace("{it}", "the window") if cmd in SAY else cmd, "en", ctx):
            return [Step(s.op, {**s.args, "lang": "ar"}) for s in got] if lang == "ar" else got, ""
    if why := _not_so(out, text, ctx):
        return None, why
    if (m := re.fullmatch(r"((?:top|bottom)?(?:left|right)|top|bottom|center|maximize|fullscreen) (.+)", out.strip().strip("."))) and _OPENS.search(text):
        out = f"open {m[2]}, {out.strip().strip('.')}"   # "open Notes on the right": both, not only the place
    got, why = _judge(out, text, lang, ctx)
    if got is None and why in ("no order", "more than that", "part of it is Claude's", "not in his words", "later") and (two := _why_first(text)):
        bare, order = two
        why = "after a reason: "
        got, no = _judge(out, order, lang, ctx)          # the order alone has to carry it
        if got is None and no in ("not in his words", "not his app", "which one?") and _IT.search(order) and not OUTDOORS.search(bare):
            got, no = _judge(out, order, lang, ctx, proof=text)       # "that tab is of no use, close it": what "it" is was said before
        why += no
    return got, "" if got is not None else why


_POLITE = re.compile(r"[\s،,]*[اإ]ذا ما عليك [اأ]مر")
# Polite ways to ask: "is there any chance you could skip this", "اللي ابيه منك تسكرين سفاري". The order behind them is judged as if only that was said. It has
# to begin with something done on a Mac: "any chance you could help me" stays as it is.
_DOES = ("open launch start run pull bring get show put close quit exit kill shut hide minimize minimise maximize maximise move make turn switch set raise lower increase reduce drop dim brighten mute "
         "unmute pause stop play resume skip go scroll zoom refresh reload restart relaunch take lock copy paste save undo redo select give").split()
_DOING = {(v + v[-1] if v in ("run", "get", "put", "quit", "shut", "set", "drop", "dim", "stop", "skip") else v.removesuffix("e")) + "ing": v for v in _DOES}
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


def _asked_nicely(text: str) -> str:
    """"Would you mind closing Mail" -> "close Mail"."""
    text = instant.said_again(text) or text
    if not (m := _NICELY.match(text)):
        return text
    return (_DOING.get(m["v"].lower(), m["v"]) if m["v"] else "") + text[m.end():]
_MORE = re.compile(r"^(\W*(?:(?:[أا]وربت|طيب|يلا)[\s،,]+)*)بعد\s+(?=\S+ي(?:ه|ها)?\W*$)")          # "بعد كبري": bigger still, not "after"


_YOU_DO = re.compile(r"^\W*(?:(?:طيب|يلا|[اأ]وربت|بليز|الحين|لو سمحتي|ممكن|تقدرين|[اأ]ب[يغ]\w*ك)[\s،,]+)*(?=ت)(?=" + _AR_DOES + r")ت[اأ]?(\w+?)ين(ه|ها|لي|هم|نا|ني)?(?=\s|$)")
_BEGINS_WITH_A = re.compile(r"فتح|رفع|رجع|كتم|حفظ|نسخ|نقل|طلع")


def _order_alone(text: str) -> str:
    """What the model is asked. It was trained on almost no polite wordings (two lines in 14 200) but knows the order in them: "لو تكرمتي تفتحين التقويم" ->
    "افتحي التقويم"."""
    text = _asked_nicely(text)
    if m := _YOU_DO.match(text):
        text = ("ا" if _BEGINS_WITH_A.match(m[1]) else "") + m[1].removeprefix("ت") + "ي" + (m[2] or "") + text[m.end():]
    return text


def plainer(text: str) -> str:
    """Without the words that only open a sentence or are polite, which the checks would take for something else."""
    return re.sub(r"(?i)\bonce(?=\W*(?:please\W*)?$)", "", _MORE.sub(r"\1", _asked_nicely(_POLITE.sub("", LISTEN.sub(r"\1", text)))))


_A_BIT = re.compile(r"(?i)\b(?:a|just a) (?:tiny |little )?(?:bit|little|tad|touch)\b|\bslightly\b|(?<!\w)شوي[ةه]?(?!\w)")


def _judge(out: str, text: str, lang: str, ctx: dict, proof: str = "") -> tuple[list[Step] | None, str]:
    out = out.strip().strip(".")
    if not out or out == "mind":
        return None, "its own no"
    if len(text.split()) > WORDS:
        return None, "long"
    parts = [whole(" ".join(p.split()), text) for p in out.split(", ")]
    if not all(parts):
        return None, "no such command"
    bags = [m for p in parts if (m := CARRY.fullmatch(p))]
    timers = [m for p in parts if (m := TIMER.fullmatch(p))]
    if _no_order(text):
        return None, "no order"
    if LATER.search(text) and not (parts == ["takeback"] and not LATER.search(re.sub(r"(?i)\bbefore\b|قبل", " ", text))) and not (all(p.endswith(" tomorrow") and p in SAY for p in parts) and re.search(r"(?i)tomorrow|بكر[ةه]", text)) and not (timers and not LATER.search(re.sub(r"(?i)\b(?:remind|timer|in (?:a|an|half an|\w+) (?:second|minute|hour)s?)\b|ذكر\w+|بعد \w+", " ", text))):
        return None, "later"
    if BARE.search(text) or THAT_ONE.search(text) and any(p.startswith("scroll") for p in parts):
        return None, "her or a thing"
    if len(parts) > 4 or len(set(parts)) < len(parts):
        return None, "too many"
    if why := _contrary(parts, text, ctx):
        return None, why
    if {"findbar"} & set(parts) or any(m[1] in ("where", "calc") for m in bags):
        text_ = re.sub(r"(?i)\bfind\b|\bwhere\b|\bwhat\b|دور\w*|ابحث\w*|وين", " ", text)
    else:
        text_ = text
    rest = text_                                         # what is left without the carried words and the word for the order
    for m in bags + timers:
        if v := m[m.re.groups]:
            his = given(v, text)
            if not his:
                return None, "not his words"
            rest = re.sub(r"[\W_]+".join(map(re.escape, re.findall(r"[^\W_]+", his))), " ", rest, count=1, flags=re.I)
    if (bags or timers) and sum(not AROUND.match(w) for w in re.findall(r"[^\W_]+(?:'\w+)?", rest)) > (0 if any(m[1] == "type" for m in bags) else 2 + 3 * (len(parts) - 1)):
        return None, "more than that"
    rest = re.sub(r"(?i)\b(?:room|space|place|somewhere|something) to (?:type|write|work)\b|,\s*i(?:'?ve| have)? (?:had enough(?: of (?:it|that|this|them))?|(?:have|got) (?:the|my|what) \w+(?: \w+)?(?: now| already)?)\W*$", " ", rest)      # what for, or why
    for kind in {m[1] for m in bags} | ({"timer"} if timers else set()):
        rest = re.sub({"google": r"(?i)\b(?:search|find)\b|[اأ]بحثي?|دوري?", "youtube": r"(?i)\b(?:search|find)\b|[اأ]بحثي?|دوري?", "video": r"(?i)\bfind\b|دوري?", "press": r"(?i)\b(?:click|press)\b|اضغطي?", "type": r"(?i)\b(?:type|write)\b|[اأ]كتبي?",
                       "timer": r"(?i)\bremind\b"}.get(kind, r"(?!)"), " ", rest, count=1)
    for word, off in (("another song", r"(?i)\bfind\b"), ("findbar", r"(?i)\bsearch\b"), ("subtitles on", r"(?:ال)?ترجم[ةه](?!\w)"), ("subtitles off", r"(?:ال)?ترجم[ةه](?!\w)"), ("takeback", r"(?:زي|مثل) ما كان\w*")):
        if word in parts:
            rest = re.sub(off, " ", rest)
    if any(p.startswith("tell ") for p in parts):        # "... and tell me how the weather is", "وقولي لي كيف الجو": the asking is part of that order
        rest = re.sub(r"(?i)(?<!\w)و?(?:قولي|عطيني|علميني)(?: لي)?(?=\s+(?:كيف|كم|وش|شلون)\s)|(?<!\w)و?(?:كيف|وش|شلون)(?=\s+(?:ال)?(?:جو|طقس|ساع[ةه]|وقت|يوم)(?!\w))", " ", rest)
    if any(m[1] in ("weather", "where", "calc") for m in bags):
        rest = re.sub(r"كيف|وين|وش|شلون", " ", rest)
    if any(re.search(r" (?:google translate|find ?my)$", p, re.I) for p in parts):        # there the verb is part of the name
        rest = re.sub(r"(?i)\b(?:google translate|find my)\b|(?:مترجم|ترجم[ةه]) (?:قوقل|جوجل)", " ", rest, count=1)
    if any(p.startswith(("key ", "pick ")) for p in parts):
        rest = re.sub(r"(?i)\b(?:press|click)\b|اضغطي?", " ", rest, count=1)
    if not all(p.startswith("tell ") for p in parts) and (ASKS.search(rest) and not any(m[1] in ("where", "calc", "weather") for m in bags) or HER.search(rest) and parts != ["her song"] or TALKS.search(rest) or CLAUDES.search(rest)):
        return None, "part of it is Claude's"
    steps: list[Step] = []
    said, app, carry = [], "", False

    def read() -> bool:
        """The quick rules read what has gathered so far, in one breath."""
        got = instant.match(" and then ".join(said), "en", ctx) if said else []
        said.clear()
        steps.extend(got or [])
        return got is not None
    for k, p in enumerate(parts):
        if m := CARRY.fullmatch(p):
            if any(not BEFORE_WORDS.match(q) and not (m[1] == "song" and q == "open Spotify") for q in parts[:k]) or not read():
                return None, "not ready for it"
            st = carried(m[1], m[2], text, instant._State("en", ctx))
            if m[1] in _HOMES and (place := elsewhere(m[1], his := given(m[2], text), text)) and not (m[1] == "google" and (st := there(place, his, st))):
                return None, "in another place"
            if not st:
                return None, f"no {m[1]}"
            steps.append(st)
            carry = True
            continue
        if carry and not AFTER_WORDS.match(p):
            return None, "not ready for it"
        if not (app and p in WINDOWS) and not proved(p, proof or text, ctx) or app and p in WINDOWS and not PROOF[p].search(text):
            return None, "not in his words"
        if p.startswith("tell ") and not ((rx := TELLS.get(p[5:].removesuffix(" tomorrow"))) and rx.search(text)):
            return None, "not in his words"
        if m := LEVEL.fullmatch(p):
            n, says_it = int(m[2]), re.sub(r"(?i)\bfull ?screen", " ", text)
            if n > 100 or not (n in numbers(says_it) or n in ENDS and ENDS[n].search(says_it) and not MUCH["little"].search(text)):
                return None, "not his number"
            said.append(f"{m[1]} {n}")
        elif m := TIMER.fullmatch(p):
            long = round(int(m[1]) * {"s": 1 / 60, "m": 1, "h": 60}[m[2]], 3)
            about = given(m[3], text) if m[3] else ""
            if about and k + 1 < len(parts):
                return None, "more than that"            # "... to call mom and close Discord": that is for later as well
            if long not in durations(text):
                return None, "not his number"
            if re.search(r"[\u0621-\u064a]", about) or re.search(r"(?i)\bremind|ذكر", text) and not about and re.search(r"(?i)\bto \w", text):
                return None, "no timer"
            unit = {"s": "seconds", "m": "minutes", "h": "hours"}[m[2]]
            if not read() or not (got := instant.match(f"remind me in {m[1]} {unit} to {about}" if about else f"set a timer for {m[1]} {unit}", "en", ctx)):
                return None, "no timer"
            steps.extend(got)
        elif m := TAB.fullmatch(p):
            if int(m[1]) not in numbers(text) and not re.search(rf"(?i)(?:{NTH[int(m[1])]})", text) or not re.search(r"(?i)\btab|تاب|تبويب", text):
                return None, "not his number"
            said.append(f"go to tab {m[1]}")
        elif m := PANE.fullmatch(p):
            if m[1] not in NEARLY or not re.search("(?i)" + NEARLY[m[1]], text):
                return None, "not in his words"
            said.append(f"open {m[1]} settings")
        elif m := BY.fullmatch(p):
            if abs(int(m[2])) not in numbers(text) or not (way := WAYS[f"{m[1]} {'up' if m[2][0] == '+' else 'down'}"])[0].search(text) or way[1].search(re.sub(r"(?i)\bbright\w*", " ", text)):
                return None, "not his number"
            said.append(f"turn the {m[1]} {'up' if m[2][0] == '+' else 'down'} by {m[2][1:]}")
        elif m := SEEK.fullmatch(p):
            n = int(m[1])
            if n and (abs(n) != 10 and round(abs(n) / 60, 3) not in durations(text)) or not n or (n < 0) != bool(re.search(r"(?i)\bback|\brewind|رجع|ارجع|ورا", text)):
                return None, "not his number"
            steps_ = Step("player", {"act": "seek_by", "value": n})
            if not read():
                return None, "the rules say no"
            steps.append(steps_)
        elif m := SPEED.fullmatch(p):
            v = float(m[1])
            words = {2.0: r"double|twice|دبل|مضاعف|مرتين", 1.5: r"one and a half|مر[ةه] ونص|واحد ونص", 1.0: r"normal|regular|عادي", 0.5: r"half|نص"}.get(v, r"(?!)")
            if not 0.25 <= v <= 4 or not re.search(rf"(?<![\d.]){re.escape(m[1])}(?![\d.])|(?i:{words})", text) or not read():
                return None, "not his number"
            steps.append(Step("player", {"act": "speed", "value": v}))
        elif m := PICK.fullmatch(p):
            if int(m[1]) not in numbers(text):
                return None, "not his number"
            said.append(f"click number {m[1]}")          # the rules only take it while numbers stand on the screen
        elif p.startswith("key ") and p in SAY:
            if not re.search("(?i)" + KEYS[p[4:]], text):
                return None, "not in his words"
            said.append(SAY[p])
        elif m := SITETAB.fullmatch(p):
            if not stands(m[2], text, ctx):
                return None, "not his app"
            said.append(f"{'go to' if m[1] == 'showtab' else 'close'} the {m[2]} tab")
        elif p in SAY:
            if p.startswith("subtitles ") and bool(re.search(r"(?i)\boff\b|remove|hide|lose|no more|without|\b(?:rid of|stop|disable|kill)\W+(?:the |these |those |my )*(?:sub|cap)|طف|سكر|شيل|اخف|(?:الغي?|وقفي?)\s+(?:ال|هال)?ترجم", text)) != (p == "subtitles off"):
                return None, "the other way"
            if (much := MUCH.get(p.split()[-1])) and not much.search(text):
                p = p.rsplit(" ", 1)[0]                     # the size was not in the sentence: the plain command then
            elif f"{p} little" in SAY and any(PROOF[p.split()[0]].search(x) and WAYS.get(p, TURNS.get(p))[0].search(x) and _A_BIT.search(x) for x in _pieces(text)):
                p += " little"                              # the model left "a bit" out
            if p.startswith("wifi ") and bool(re.search(r"(?i)\boff\b|\bkill|disable|disconnect|\b(?:shut|cut|stop)\W+(?:down |off )?(?:the |my )?wi-?fi|طف|سكر|قفل|افصل|(?:الغي?|وقفي?)\s+(?:ال)?واي", text)) != (p == "wifi off"):
                return None, "the other way"
            said.append(SAY[p].replace("{it}", "it" if app else "the window"))
        elif m := AGAIN.fullmatch(p):
            if not stands(m[1], proof or text, ctx) or not (t := actions.resolve(m[1])):
                return None, "not his app"
            said.append(f"restart {t.name}")
        elif len(parts) == 1 and (m := re.fullmatch(r"open (.+)", p)) and (known := _missing(m[1], text)):
            said.append(f"open {known}")                 # "get Telegram up here", and it isn't on this Mac: she says so at once, as after "open Telegram"
        elif m := NAMED.fullmatch(p):
            if not stands(m[2], proof or text, ctx) or not (t := actions.resolve(m[2])):
                return None, "not his app"
            if m[1] in ("open", "quit", "hide"):
                with_app = m[1] == "open" and t.name in instant.NEEDS_APP_WORD and any(actions.resolve(x[1] or x[2]) == t for x in _APP_SAID.finditer(text))
                said.append(f"{m[1]} {t.name}" + " app" * with_app)      # "the Home app": the rules want that word, and it was said
                app = t.name if m[1] == "open" else app
            else:
                said.append(SAY[m[1]].replace("{it}", t.name))
        else:
            return None, "no such command"
    if not read() or not steps:
        return None, "the rules say no"
    if lang == "ar":
        steps = [Step(s.op, {**s.args, "lang": "ar"}) for s in steps]
    return steps, ""


# ---- the process ----
def fits(mac: hardware.Mac | None = None) -> str:
    """"" when this Mac can carry it, else why not."""
    mac = mac or hardware.this()
    if not mac.silicon:
        return "not Apple Silicon"
    if mac.memory < MIN_MEMORY:
        return f"only {mac.memory:.0f} GB of memory"
    return ""


def model_for(mac: hardware.Mac | None = None) -> Path:
    """The same model in two sizes: 640 MB, or 340 MB for a Mac with little memory (a little less sure of itself)."""
    mac = mac or hardware.this()
    small, whole = HOME / "model-small", HOME / "model"
    return small if small.is_dir() and (mac.memory < ROOMY or not whole.is_dir()) else whole


def _kind(s: Step) -> str:
    return " ".join(str(x) for x in (s.op, s.args.get("op") or s.args.get("act") or s.args.get("what")) if x)


class LocalMind:
    """think() never raises. It waits WAIT to WAIT_SLOW for an answer, PATIENT when there is no Claude, and up to 0.6 s more while the model is still loading."""

    def __init__(self, log=print, model: Path | None = None, python: Path | None = None, cmd: list[str] | None = None) -> None:
        self.log, self.model, self.python = log, model or model_for(), python or HOME.parent / "tts-venv/bin/python"
        self.cmd = cmd or [str(self.python), "-I", str(Path(__file__).with_name("local_server.py")), str(self.model)]
        self.p: subprocess.Popen | None = None
        self.gate = threading.Lock()
        self.ready, self.n, self.used, self.slow, self.began = False, 0, time.monotonic(), 0, -1e9
        self.tired, self.rests = 0, -1e9                  # how often it was too slow soon after loading, and until when it is left alone
        self.weighed = False                              # set by app.py: the keeper decides when it leaves, not the model itself
        self.idle = IDLE if hardware.this().memory > 18 else 300           # it loads again while the user speaks, so on a smaller Mac it needn't stay in memory
        self.box: queue.Queue = queue.Queue()
        self.lock, self.off = threading.Lock(), ""
        self.asked = self.did = 0
        self.room = (0, 0, 0)                             # MB of its last answer: held after it, at the highest during it, and the highest of all since it was loaded
        self.usual = 0.03                                 # seconds this Mac takes for an answer, learned from all of them, late ones too
        self.why = ""                                     # why the last sentence was not its business; orbit.py writes it into her numbers
        self.miss = "not there"
        self.last: tuple | None = None                    # (sentence, command, when) of its last idea, kept in memory only
        self.refused: set[str] = set()
        self.strikes: dict[str, int] = {}

    def start(self) -> bool:
        with self.gate:                                   # the first sound and the first words both wake it: one model, not two
            return self._start()

    def _start(self) -> bool:
        if self.p and self.p.poll() is None:
            return True
        self.off = fits() or ("" if self.model.is_dir() and self.python.exists() or self.cmd[0] != str(self.python) else "no model here")
        if not self.off and hardware.pressure() >= 4:         # at 4, not earlier: without the model every small order takes seconds, and model_keeper.py weighs that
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
        with self.gate:
            p, self.p, self.ready = self.p, None, False
            room, self.room = self.room, (0, 0, 0)
        if room[2]:
            self.log(f"[local mind] memory: {room[0]} MB held, {room[1]} MB at the highest of the last answer, {room[2]} MB at the highest of all")
        if p and p.poll() is None:
            try:
                p.stdin.close()
                p.wait(1.5)
            except Exception:
                p.kill()

    def look_after(self) -> None:
        """Called every half minute: gives the memory back when the Mac has none left or nobody asks. The user's next word loads the model again."""
        if self.p and not self.ready and self.began > 0 and self.p.poll() is None and time.monotonic() - self.began > STUCK:       # alive but never ready: every small order would go to Claude until she is started again
            self.tired += 1
            rest = 0 if self.tired < 2 else min(1800, 60 * 2 ** (self.tired - 2))
            self.rests = time.monotonic() + rest
            self.log(f"[local mind] not ready after {STUCK:.0f} s: ended, his next word starts a new one" + (f", in {rest} s at the earliest" if rest else ""))
            return self.stop()
        if self.p and (not self.weighed and hardware.pressure() >= 4 or time.monotonic() - self.used > self.idle):
            self.log("[local mind] resting: " + ("the Mac needs the memory" if time.monotonic() - self.used <= self.idle else "not needed for a while"))
            self.stop()
        if self.did >= TRUSTED and not self.strikes:
            self.did, before = 0, self.model.with_name(self.model.name + BEFORE)          # counted anew, so the disk is looked at only now and then
            if before.is_dir() and time.time() - before.stat().st_mtime > TRUST:
                self.log("[local mind] the new model works: the one before goes")
                threading.Thread(target=shutil.rmtree, args=(before, True), daemon=True).start()

    def wake(self) -> None:
        """The user has begun to talk: by the end of the sentence the model is there."""
        if self.off != "no model here" and time.monotonic() >= self.rests and not (self.p and self.p.poll() is None):
            threading.Thread(target=self.start, daemon=True).start()

    def ask(self, text: str, ctx: dict) -> tuple[str, float]:
        """The model's raw words and how sure they are; ("", 0) when there is no answer in time (self.miss says why)."""
        with self.lock:
            self.used, self.miss = time.monotonic(), "not loaded"
            if not self.p or self.p.poll() is not None:
                if self.off != "no model here" and (time.monotonic() >= self.rests or ctx.get("offline") or ctx.get("alone")):
                    threading.Thread(target=self.start, daemon=True).start()      # ready for the next sentence
                return "", 0.0
            while not self.ready and self.p and self.p.poll() is None and time.monotonic() - self.began < 3.0 and time.monotonic() - self.used < 0.6:
                time.sleep(0.01)                          # nearly loaded: half a second here is less than Claude takes
            if not self.ready:
                return "", 0.0
            while not self.box.empty():                   # late answers still tell how fast this Mac is
                self._learn(self.box.get_nowait())
            self.n += 1
            self.miss = "too late"
            n, end = self.n, time.monotonic() + (PATIENT if ctx.get("offline") or ctx.get("alone") else min(WAIT_SLOW, max(WAIT, 3 * self.usual)))
            try:
                self.p.stdin.write(json.dumps({"id": n, "ask": question(text, ctx)}, ensure_ascii=False) + "\n")
                self.p.stdin.flush()
                while (left := end - time.monotonic()) > 0:
                    d = self.box.get(timeout=left)
                    self._learn(d)
                    if d.get("id") == n:
                        self.slow = 0
                        if time.monotonic() - self.began > SETTLED:
                            self.tired = 0
                        return str(d.get("out", "")), float(d.get("p") or 0)
            except queue.Empty:
                pass
            except (OSError, ValueError):
                self.ready = False
                return "", 0.0
            self.slow += 1
            if self.slow >= 3:                            # the Mac is too busy: stop asking, so that nobody waits for nothing
                self.tired += 1                           # once is a busy moment and the next word loads it again; again right after loading means a slow Mac
                rest = 0 if self.tired < 2 else min(1800, 60 * 2 ** (self.tired - 2))
                self.rests = time.monotonic() + rest
                self.log("[local mind] too slow three times in a row: resting" + (f" for {rest} s" if rest else ""))
                threading.Thread(target=self.stop, daemon=True).start()
                self.slow = 0
            return "", 0.0

    def _learn(self, d: dict) -> None:
        if isinstance(d.get("ms"), (int, float)):
            took = min(1.0, d["ms"] / 1000)
            self.usual += (0.4 if took > self.usual else 0.15) * (took - self.usual)
        if isinstance(d.get("top"), int) and isinstance(d.get("mb"), int):
            self.room = (d["mb"], d["top"], max(d["top"], self.room[2]))

    def heard(self, text: str) -> bool:
        """Gets every sentence of the user. A "no" right after the model's own idea counts against it: that sentence goes to Claude from now on, and so does a
        command that was wrong twice."""
        last, self.last = self.last, None
        if not last or time.monotonic() - last[2] > SOON or not NO.search(text.strip()) or ONLY_LESS.search(text):
            return False
        self.refused.add(last[0])
        self.strikes[last[1]] = n = self.strikes.get(last[1], 0) + 1
        self.log(f"[local mind] that was wrong for him: {last[1]} ({n}x)" + (", left to Claude from now on" if n >= STRIKES else ""))
        return True

    def think(self, text: str, lang: str, ctx: dict) -> list[Step] | None:
        self.why = ""
        try:
            if (said := " ".join(re.findall(r"\w+", text.lower()))) in self.refused:
                self.why = "he said no to it"
            elif len(text.split()) > WORDS:
                self.why = "long"
            else:
                self.why = instant.not_hers(text) or no_ask(text)
                if self.why == "no order" and order_inside(text):
                    self.why = ""
            if (not self.why or self.why in ("no order", "later")) and len(text) <= instant.MAX_CHARS and (got := because(text, ctx)):
                if not any(self.strikes.get(k, 0) >= STRIKES for k in map(_kind, got)):
                    self.why, self.last = "", (said, _kind(got[0]), time.monotonic())
                    return got
            if self.why:
                return None
            if (w := WANTS.fullmatch(text.strip())) and not instant.A_THING.search(text) and (got := instant.match("افتحي " + w[1], "ar", ctx)) and [s.op for s in got] == ["open"]:
                self.last = (said, "open", time.monotonic())            # "I want Spotify" is no question for a model: one answered "quit"
                return got
            if got := _plain_complaint(text, lang, ctx):
                self.last = (said, _kind(got[0]), time.monotonic())
                return got
            out, p = self.ask(_order_alone(text), ctx)
            if not out or p < SURE:
                self.why = "not sure" if out else self.miss       # two different troubles on a small Mac: no room for it, or too busy to answer
                self.asked += bool(out)
                return None
            steps, self.why = judge(out, text, lang, ctx)
            if not steps and p >= AGREED and self.why in ("no order", "more than that", "the rules say no", "not his app", "not in his words") and (order := order_inside(text)) and order != text:
                steps = agreed(out, order, lang, ctx)
                self.why = "" if steps else self.why
            self.asked += 1
            if steps and steps == ctx.get("last_steps") and instant.said_again(text):
                self.why = "it did not work"
                return None
            if steps and any(self.strikes.get(k, 0) >= STRIKES for k in map(_kind, steps)):
                self.why = "wrong before"
                return None
            self.did += bool(steps)
            if steps:
                self.last = (said, _kind(steps[0]), time.monotonic())
            return steps
        except Exception as e:
            self.why = type(e).__name__
            self.log(f"[local mind] {type(e).__name__}: {e}")
            return None
