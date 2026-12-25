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
import little
from actions import Step

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "localmind"
PATIENT = 1.5            # ... unless there is no Claude to give it to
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
# Commands that carry something he said: a song, what to look up, the name of a button, words to type. It may only repeat his own words, never add one.
CARRY = re.compile(r"(song|video|google|youtube|press|type|where|calc|weather): (.{1,120})")
BY = re.compile(r"(volume|brightness) ([+-]\d{1,2})")                              # "up by ten"
SEEK, SPEED, SITETAB, PICK = re.compile(r"seek (-?\d{1,4})"), re.compile(r"speed (\d(?:\.\d{1,2})?)"), re.compile(r"(showtab|closetab) (.{1,40})"), re.compile(r"pick (\d{1,2})")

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
    r"next|previous|prev|last|first|back|forward|even|another|other|new|full|half|left|right|middle|top|bottom|up|down|more|less|louder|quieter|softer|brighter|dimmer|darker|bigger|smaller|higher|faster|again|once more|one more|a (?:bit|little|tad|touch|smidge|hair|notch|new|tiny|lot|screenshot)|"
    r"nudge|knock|scoot|shove|toss|slow|speed up|lose the|back to|get past|way (?:louder|quieter|brighter|darker|dimmer|bigger|smaller|up|down)|can (?:this|the) (?:window|screen|text|page|volume|sound|font)|heads or tails|(?:upper|lower)|captions|"
    r"volume|brightness|sound|audio|music|screen|window|tab|battery|dark|light|max(?:imum)?|min(?:imum)?|too|way too|much|all|as (?:loud|bright|big|dark|low|high|far)|still too|"
    r"the (?:other|next|previous|last|first|new|same|volume|sound|audio|music|song|track|brightness|light|screen|display|window|tab|page|browser|time|date|battery|app|text|font|left|right|top|bottom|mac)|"
    r"my (?:ears?|eyes?|volume|sound|screen|battery|mac|window|browser|music)|(?:it|that|this)(?:'?s| is) (?:\w+ )?(?:too|so|very|loud|quiet|low|dark|bright|dim|small|tiny|big|deafening|blinding)|"
    r"the (?:second|third|fourth|fifth|sixth|seventh|eighth|ninth|\d) tab|search|google|look (?:up|for)\b|find|type|write|click|press|tap|choose|remind|watch|listen to|restart|relaunch|timer|countdown|weather|wi-?fi|settings|rewind|fast forward|shake|wiggle|jiggle|bounce|spin|circle|reset|address|surprise|undo|revert|speed|double speed|normal speed|half speed|subtitles?|captions?|flip|roll|where'?s? (?:is )?the \w+(?: \w+)? button|what(?:'?s| is) (?:\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|a hundred|half)\b)|how much is \d|calculate|where do i (?:find|click|press|tap)|put|number|show|will it (?:rain|be)|is it (?:going to|gonna) rain|"
    r"(?:how(?:'?s| is) (?:it|the weather)(?: looking| like)? (?:out|in)|what(?:'?s| is) it like (?:out|in)|what will the weather|(?:tomorrow'?s|today'?s) weather|any rain|(?:what'?s|how'?s) the (?:temperature|forecast))|(?:كيف|وش|شلون) (?:ال)?(?:جو|طقس|حرار)|(?:ب?تمطر|بيمطر|يمطر)|فيه مطر|وين (?:زر|ال?زر|خان[ةه]|صندوق)|رقم(?=\s)|كم (?:\d|\w+ (?:ضرب|زايد|زائد|ناقص|تقسيم|في|على)\b)|"
    r"what'?s (?:the )?(?:weather|playing|this song)|what song|(?:who|what) is (?:singing|playing)|how(?:'?s| is) the weather|how (?:hot|cold)|how much (?:space|room|storage)|"
    r"i (?:want|need|wanna)\b|i'?d (?:like|love)\b|you got the time|night mode|no sound\b|i(?:'?m| am) (?:all |so )?(?:done|finished|through|bored|tired|sick)\b|i (?:can'?t|cannot|can ?(?:barely|hardly|not)) (?:hear|see|read)\b|"
    r"what'?s (?:the|today'?s|my) (?:time|date|day|battery)|what (?:time|day|date)|how(?:'?s| is) (?:the|my) battery|how much (?:battery|charge|power|juice)|someone|"
    r"(?:[اأ]ب[يغ]\w*|ودي|[اأ]حتاج)(?=\s)|ما (?=[اأ](?:سمع|شوف)|عاد|له|[اأ]ب[يغ]\w* .*خلاص)|"
    r"(?![اأ](?:مي|بوي|خوي|ختي)\b|لي\b|اللي\b|خويي\b|صديقي\b|صاحبي\b|يعني\b)\w{2,}ي(?:ه|ها|ني|نا|هم|لي)?(?=[\s,،.!؟]|$)|"      # what is said to her ends in ي: افتحي، سكريها، ودني
    r"(?:افتح|سكر|قفل|اقفل|شغل|وقف|ارفع|نزل|طلع|كبر|صغر|رجع|ارجع|حط|خل|خلها|روح|زيد|زد|قلل|خفف|انسخ|الصق|احفظ|حدد|حدث|اكتم|انقل|اخفي|خذ|صور|الغ|الغي|تراجع|كمل|بدل|غير|ود|جيب|هات|ابحث|دور|اكتب|قدم|تخط|نوم|طوف|سو|شيل|احسب|هز|رج|نطط|لف|حرك|صفر|اضغط|دوس|اختار|سمع|فك|انزل|اطلع|ادخل|ودني|خلينا|لقط|سيف)(?:ه|ها)?(?=[\s,،.!؟]|$)|"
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
    "newtab": r"\btab|تبويب|تاب", "reopentab": r"^(?=.*(?:\btab|تبويب|تاب))(?=.*(?:\bback\b|\bre-?open|\brestore|\bclosed|\bundo|رجع|استرجع|سكرت|قفلت))", "nexttab": r"\btab|تبويب|تاب", "previoustab": r"\btab|تبويب|تاب",
    "reload": r"\b(?:re)?load|\brefresh|ريفرش|تحديث|حدث|تحميل", "back": r"\bback\b|\bprevious|ارجع|رجع|ورا|السابق", "forward": r"\bforward|قدام|بعدها",
    "copy": r"\bcop(?:y|ied)|انسخ|نسخ|كوبي", "paste": r"\bpaste|الصق|لصق|بيست", "undo": r"\bundo|\btake back|تراجع|الغ", "redo": r"\bredo|اعيد|أعيد", "save": r"\bsave|احفظ|حفظ|سيف", "selectall": r"\bselect|\bhighlight|\bcopy|حدد|ظلل|انسخ",
    "screenshot": r"\bscreen ?shot|\bcapture|\bpicture|\bgrab|صوري|سكرين ?شوت|screenshot|لقط|صوره|صورة", "lock": r"\block|قفل|اقفل|لوك|لوق",
    "close": r"\bwindow|\bthis|\bthat|\bit\b|نافذ|شباك|هذ|سكرها|سكريها|سكره|سكريه|قفليها|قفلها", "left": r"\bleft\b|\bother side|\bopposite|يسار|الثاني", "right": r"\bright\b(?! now| here| there| away)|\bother side|\bopposite|يمين|الثاني",
    "top": r"\btop\b|فوق", "bottom": r"\bbottom\b|تحت", "center": r"\bcent(?:er|re)|\bmiddle|وسط|النص", "fullscreen": r"\bfull|\bwhole|\bcover|\bfill|\bentire|فل|ملء|تملى|تملي|ملي|كامل|كل",
    "exit_fullscreen": r"\bfull|\bnormal window|فل|ملء|كامل", "maximize": r"\bmaxim|\bbig\w*|\blarge|كبر", "minimize": r"\bminimi|\bdock|\bhide|\bput (?:it|this) (?:down|away)|صغر|دوك|نزل", "next_display": r"\bscreen|\bmonitor|\bdisplay|شاش",
    "restore": r"\bwindow|نافذ",
    "song": r"\b(?:play\w*|(?:put|throw) on|listen|hear|song|music|track|album|spotify)\b|شغل|حط|اغني|أغني|سمع|موسيق", "video": r"\b(?:videos?|youtube|watch|clips?)\b|مقطع|مقاطع|فيديو|يوتيوب",
    "google": r"\b(?:search\w*|google|look (?:up|for)|find)\b|ابحث|بحث|دور|قوقل|جوجل", "youtube": r"\byoutube|يوتيوب",
    "press": r"\b(?:open|click|press|tap|hit|go|choose|select|pick|take me)\b|فتح|اضغط|ضغط|دوس|اختار|روح|ادخل|كبس", "type": r"\b(?:type|write)\b|اكتب",
    "timer": r"\b(?:timer|countdown|remind|alert|tell me|wake)\b|مؤقت|موقت|تايمر|ذكر|نبه", "settings": r"\b(?:settings?|preferences)\b|اعداد|إعداد|ضبط",
    "restart": r"\b(?:restart|relaunch|re-?open|again)\b|شغلي?ه? من جديد|اعيد|أعيد|ريستارت|رستر", "wifi": r"\bwi-?fi\b|واي ?فاي", "numbers": r"\bnumbers?\b|ارقام|أرقام",
    "topleft": r"(?=.*(?:top|upper|فوق))(?=.*(?:left|يسار))", "topright": r"(?=.*(?:top|upper|فوق))(?=.*(?:right|يمين))", "bottomleft": r"(?=.*(?:bottom|lower|تحت))(?=.*(?:left|يسار))", "bottomright": r"(?=.*(?:bottom|lower|تحت))(?=.*(?:right|يمين))",
    "bigger": r"\b(?:bigger|larger|wider|grow|enlarge|expand)\b|كبر|اكبر|أكبر|وسع", "smaller": r"\b(?:smaller|shrink|narrower)\b|صغر|اصغر|أصغر", "nudge": r"\b(?:left|right|up|down)\b|يمين|يسار|فوق|تحت|ارفع|نزل",
    "shake": r"\bshak|\bjiggle|هز|رج", "wiggle": r"\bwiggl|\bjiggl|هز", "bounce": r"\bbounc|\bjump|نطط", "circle": r"\bcircle|\bspin|\bround|لف|دور|دائر|داير", "roam": r"\b(?:keep|non ?stop|around|moving)\b|حرك|استمر|كمل",
    "takeback": r"\b(?:back|undo|revert|reverse|was|before|cancel)\b|رجع|الغ|تراجع|زي ما|مثل ما|قبل", "lasttab": r"\blast tab|اخر (?:تاب|تبويب)|آخر (?:تاب|تبويب)", "her": r"\byour?\b|surprise|ذوقك|كيفك|بالك|مزاجك|تحبي|المفضل",
    "key": r"\b(?:press|hit|push|key|button|tap)\b|اضغط|دوس|زر|كبس", "pick": r"\d|\bnumber|رقم", "desktop": r"\bdesktop|\bhide (?:everything|all)|\bminimi[sz]e (?:everything|all)|سطح المكتب|كل شي|كل النوافذ", "newwindow": r"\bwindow|نافذ", "addressbar": r"address|url|عنوان|الرابط", "findbar": r"\bfind\b|search|ابحث|بحث|دور",
    "another": r"\b(?:another|other|different|else|change|switch)\b|ثاني|غير|بدل", "coin": r"\b(?:flip|toss)\b|\bheads or tails|عمل[ةه]|قرع[ةه]", "dice": r"\bdic?e\b|نرد|زهر", "subtitles": r"subtitle|caption|ترجم|سبتايتل", "skip": r"\b(?:intro|opening|recap|ads?|advert\w*|commercials?)\b|مقدم|انترو|اعلان|إعلان",
    "sleep": r"\b(?:mac\w*|computer|laptop|machine)\b|ماك|جهاز|لابتوب|كمبيوتر", "check": r"set ?up|missing|connected|install|ناقص|جاهز|الاعداد|الربط", "where": r"\bwhere|\bfind\b|\bpoint\b|\bshow\b|وين|فين",
    "calc": r"\d|plus|minus|times|divided|percent|زائد|ناقص|ضرب|تقسيم|بالمي[ةه]|في", "weather": r"weather|rain|hot|cold|temperature|outside|الجو|طقس|حر|برد", "seek": r"\b(?:skip|jump|go|back|forward|rewind|ahead|move)\b|قدم|رجع|ارجع|طوف|نط",
    "speed": r"\bspeed|\bfaster|\bslower|\d ?x\b|سرع", "showtab": r"\btab|تاب|تبويب", "closetab": r"\btab|\bpage|تبويب|تاب|صفح"}.items()}
# Which way he meant: what he must have said for it, and what speaks against it.
WAYS = {k: (re.compile("(?i)" + a), re.compile("(?i)" + b) if b else None) for k, (a, b) in {
    "quit": (r"\b(?:clos\w*|quit\w*|kill\w*|shut\w*|exit|end|done|finished|rid|stop|off|no more|(?:don'?t|do not) (?:need|want)|can go|terminate)\b|سكر|قفل|طف|غلق|خلصت|(?:ما|مو) (?:عاد )?(?:ابي|ابغى|احتاج)|اطلعي من|شيل|فكي|فكني|وخر|close|quit", ""),
    "open": (r"\b(?:open\w*|launch|start|show|go|going|switch|need|want|wanna|get|give|let|let's|bring|pull|put|load|take|jump|back|fire|pop|hop|use|run\w*|see|look|throw|please)\b|فتح|شغل|ابي|ابغ|وري|وريني|طلع|روح|نروح|ود|جيب|خل|ادخل|دخل|احتاج|حول|رجع|ارجع|اشوف|اوبن|أوبن|open", ""),
    "volume up": (r"\b(?:up|louder|raise|hear|quiet|low|more|increase|crank|pump|boost|bump)\b|رفع|زيد|علي|طول|كبر|واطي|ضعيف|قصير|سمع", r"\btoo loud|\bdown\b|\blower\b|\bquieter|\bless\b|قصري|نزل|وطي\b|خفف|اخفض|عالي|مرتفع"),
    "volume down": (r"\b(?:down|lower|drop|knock|cut|loud|quieter|soft\w*|less|reduce|hurts?|blasting)\b|قصر|نزل|وطي|خفف|اخفض|عالي|مرتفع|قوي|مزعج|توجع", r"\blouder|\bturn (?:it|this|that) up|\braise|too quiet|رفع|زيد|واطي|ضعيف|قصير"),
    "brightness up": (r"\b(?:up|bump|bright(?:er|en|ness)|more|raise|dim|dark|barely)\b|رفع|زيد|علي|نور|ظلام|مظلم", r"\btoo bright|\bdown\b|\bdarker|\blower|\bless\b|\bhurt|نزل|خفف|قصر|وطي|قوي|تعمي"),
    "brightness down": (r"\b(?:down|drop|knock|cut|dim\w*|darker|lower|less|hurts?|blind\w*|burn\w*|too bright)\b|نزل|خفف|قصر|وطي|قوي|تعمي", r"\bbrighter|\btoo (?:dim|dark)|\bup\b|رفع|زيد|ظلام|مظلم")}.items()}
WINDOWS = {"left", "right", "top", "bottom", "center", "fullscreen", "exit_fullscreen", "maximize", "minimize", "next_display", "restore", "topleft", "topright", "bottomleft", "bottomright", "bigger", "smaller", "nudge", "shake", "wiggle", "bounce", "circle", "roam"}
A_WINDOW = re.compile(r"(?i)\bwindow|\bfull ?screen|\b(?:other|second|external|whole|entire) (?:screen|monitor|display)|\bmonitor|\bdock\b|\bmaximi|\bminimi|نافذ|شباك|فل سكرين|full screen|الشاشه|الشاشة")
MOVED = {"open", "window"}
TELLS = {"time": re.compile(r"(?i)time|clock|الساع|وقت"), "date": re.compile(r"(?i)\b(?:what|which) day\b|\bdate\b|تاريخ|(?:وش|ايش|كم|اي) اليوم|اليوم (?:وش|ايش|كم)"), "battery": re.compile(r"(?i)batter|charg|juice|plug|power|بطاري|شحن|شاحن"),
         "weather": re.compile(r"(?i)weather|outside|\b(?:hot|cold)\b|temperature|degrees|الجو|جو\b|طقس|حر|برد|برا"), "rain": re.compile(r"(?i)\brain|umbrella|مطر|تمطر|يمطر"),
         "song": re.compile(r"(?i)\bsong|playing|singing|sings|track|اغني|أغني|يغني|شغال"), "space": re.compile(r"(?i)space|storage|room|مساح|تخزين|ذاكر")}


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
    word = p.split()[0].rstrip(":")
    recent = [s for s in ctx.get("last_steps") or [] if hasattr(s, "op")] if float(ctx.get("last_age") or 0) < 90 else []
    if word in WINDOWS and " " not in p and not A_WINDOW.search(text) and not any(s.op in MOVED for s in recent):
        return False                                     # "move to the right" may be about her, or about a drawing
    if p in {w for s in recent if (w := spoken(s))} and len(text.split()) <= 6:
        return True
    if word in ("volume", "brightness") and any(s.op == word for s in recent) and len(text.split()) <= 6 and (way := WAYS.get(" ".join(p.split()[:2]))) and way[0].search(text) and not way[1].search(text):
        return True
    if way := WAYS.get(p) or WAYS.get(" ".join(p.split()[:2])) or WAYS.get(word):
        only = word == "open" and len(re.sub(r"(?i)لو سمحت\w*|بليز|تكفين|الحين|please|now|for me|[^\w\s]", " ", text).split()) <= 2      # "سفاري لو سمحتي": the name says it all
        if not only and not way[0].search(text) or way[1] and way[1].search(text):
            return False
    return word not in PROOF or bool(PROOF[word].search(text))


WHY = re.compile(r"(?i)^(?:i (?:hate|closed|love|like)|not feeling|letters?|heading|(?:the|this|that|these|those) \w+|my \w+|too|it'?s|i'?m|we'?re|(?:ال|هال)\w+|ما (?:[اأ]حتاج|[اأ]حب|عجبت\w+))\b(?!.*\b(?:said|says|told|asked|asks|called|named|means?|forgot|tried|if|when|whether)\b)")


NEARLY = {"display": r"display|screen|شاش", "sound": r"sound|audio|صوت", "wifi": r"wi-?fi|network|واي ?فاي|شبك", "bluetooth": r"bluetooth|بلوتوث", "battery": r"batter|بطاري", "keyboard": r"keyboard|كيبورد|لوح",
          "notification": r"notif|اشعار|إشعار|تنبيه", "wallpaper": r"wallpaper|background|خلفي"}
NTH = {1: r"first|one|1st|اول|أول|واحد", 2: r"second|2nd|ثاني", 3: r"third|3rd|ثالث", 4: r"fourth|4th|رابع", 5: r"fifth|5th|خامس", 6: r"sixth|سادس", 7: r"seventh|سابع", 8: r"eighth|ثامن", 9: r"ninth|تاسع"}
# What may stand around the words he gave without being a second wish: "play X for me on Spotify".
AROUND = re.compile(r"(?i)^(?:a|an|the|for|on|in|of|to|me|my|us|it|this|that|some|please|pls|now|okay|ok|orbit|hey|can|could|would|will|you|i|i'?d|i'?m|want|wanna|need|like|love|just|so|then|and|let'?s|let|with|by|up|quick\w*|real|right|yeah|yes|um+|uh+|"
                    r"play\w*|put|listen|hear|songs?|music|track|album|spotify|videos?|youtube|watch|clips?|search\w*|google|web|internet|look|find|about|open|click|press|tap|hit|go|choose|select|pick|take|button|link|page|tab|channel|type|write|word|words|text|"
                    r"weather|how|what|is|'?s|like|today|outside|where|calculate|الجو|الطقس|كيف|وش|وين|اليوم|برا|set|start|timer|countdown|remind|reminder|minutes?|mins?|seconds?|secs?|hours?|half|quarter|from|after|"
                    r"لي|يا|لو|سمحتي?|الحين|بليز|تكفين|طيب|يلا|ممكن|اوربت|أوربت|بسرع[ةه]|شوي|على|علي|في|عن|من|ال|و|[اأ]ب[يغ]\w*|ودي|[اأ]سمع|سمعيني|شغلي?|حطي?|[اأ]غني[ةه]|[اأ]غاني|موسيق\w*|مقطع|فيديو|اليوتيوب|يوتيوب|باليوتيوب|سبوتيفاي|قوقل|جوجل|بقوقل|[اأ]بحثي?|دوري?|"
                    r"افتحي?|اضغطي?|دوسي?|اختاري?|روحي?|ادخلي?|زر|رابط|صفح[ةه]|قنا[ةه]|اكتبي?|كلم[ةه]|مؤقت|تايمر|ذكريني|ذكرني|نبهيني|بعد|دقيق[ةه]|دقايق|دقائق|دقيقتين|ساع[ةه]|ساعتين|ساعات|ثواني|ثاني[ةه]|نص|ربع|\d+)$")


def given(value: str, text: str) -> str:
    """The run of words in his sentence that this is, as he said it, or "". What it adds, leaves out in the middle or turns round is not his."""
    words = re.findall(r"[^\W_]+", value)
    if not words:
        return ""
    join = r"[\W_]+".join(map(re.escape, words))
    m = re.search(rf"(?i)(?<![^\W_]){join}(?![^\W_])", text) or re.search(rf"(?:^|\s)(?:[ولبف]|لل|بال)({join})(?![^\W_])", text)
    return " ".join((m[1] if m.re.groups else m[0]).split()) if m else ""


def durations(text: str) -> set[float]:
    """Every length of time he named, in minutes."""
    t = " " + instant.norm(text) + " "
    out = {little.minutes(m[1], m[2]) for m in re.finditer(r"(?=\s([\w.]+)[ -]([^\W\d_]+)\s)", t)}
    out |= {little.minutes("", u) for u in ("دقيقتين", "ساعتين") if u in t}
    out |= {n for rx, n in ((r"half (?:an )?hour|نص ساعه", 30.0), (r"quarter (?:of an )?hour|ربع ساعه", 15.0), (r"\b(?:an|one) hour and a half|hour and a half|ساعه ونص", 90.0), (r"(?:\ban|\bone|\ba) hour(?! and a half)|(?<!نص )(?<!ربع )\bساعه(?! ونص)", 60.0),
                          (r"\ba minute|\bدقيقه", 1.0), (r"half a minute|نص دقيقه", 0.5)) if re.search(rx, t)}
    for word, n in {**instant._ONES, **instant._TENS, **instant._AR_NUM}.items():
        for m in re.finditer(rf"\s{re.escape(word)}\s([^\W\d_]+)", t):
            out.add(little.minutes(str(n), m[1]))
    return {round(x, 3) for x in out if x}


def carried(kind: str, value: str, text: str, st) -> Step | None:
    """A command with his own words in it, through the same doors as when the quick rules hear it. None: not his words, or not hers to do at once."""
    import by_name
    his = given(value, text)
    if len(his) < 2 or not PROOF[kind].search(text):
        return None
    plain = instant.norm(his)
    if kind == "song":
        return instant._song(st, plain, True)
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
        return None if len(his.split()) > 12 or instant._NOT_DICTATED.search(his) else st.step("type", text=his)
    if len(his) > 40 or len(his.split()) > 4 or instant._NO_NAME.fullmatch(plain) or by_name.careful(his) or actions.resolve(his):
        return None
    return st.step("touch", name=his)


def _no_order(text: str) -> bool:
    """A no, talk about somebody else, or a sentence that does not begin like an order (an app's name begins one too: "Safari, please")."""
    text = re.sub(r"(?i)\bnever ?mind\b|\b(?:the way|how|like) (?:they|it|things) (?:was|were)(?: before)?\b", "back", text)
    if NOT.search(text) or OTHERS.search(text):
        return True
    rest = SOFT.sub("", text.strip()).strip(" ,.!?،؟")
    if WHY.match(rest) and (last := SOFT.sub("", re.split(r"[,،.!]\s+", rest)[-1].strip())) != rest:
        rest = last                 # "I hate this song, next one": why he wants it, then the order itself
    return bool(rest) and not OPENS.match(rest) and not any(instant._target(" ".join(rest.split()[:k]).strip(" ,.!،"))[0] for k in (1, 2, 3))


def plan(out: str, text: str, lang: str, ctx: dict) -> list[Step] | None:
    """What the model said -> steps the quick rules stand for, or None: then it is Claude's."""
    return judge(out, text, lang, ctx)[0]


AFTER_WORDS = re.compile(r"volume|mute|unmute|brightness|dark$|light$|timer|tell |song any$|wifi on$|coin$|dice$|calc|weather")      # what doesn't care which window is in front, or whether a page has loaded
BEFORE_WORDS = re.compile(AFTER_WORDS.pattern + r"|quit |hide |pause$")


def judge(out: str, text: str, lang: str, ctx: dict) -> tuple[list[Step] | None, str]:
    """(steps, "") or (None, why not). The why goes into her numbers, so that what the model should learn next is seen and not guessed."""
    out = out.strip().strip(".")
    if not out or out == "mind":
        return None, "its own no"
    if len(text.split()) > WORDS:
        return None, "long"
    parts = [" ".join(p.split()) for p in out.split(", ")]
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
    if {"findbar"} & set(parts) or any(m[1] in ("where", "calc") for m in bags):
        text_ = re.sub(r"(?i)\bfind\b|\bwhere\b|\bwhat\b|دور\w*|ابحث\w*|وين", " ", text)
    else:
        text_ = text
    rest = text_                                         # what is left when his own words and the word for the order are taken out
    for m in bags + timers:
        if v := m[m.re.groups]:
            his = given(v, text)
            if not his:
                return None, "not his words"
            rest = re.sub(r"[\W_]+".join(map(re.escape, re.findall(r"[^\W_]+", his))), " ", rest, count=1, flags=re.I)
    if (bags or timers) and sum(not AROUND.match(w) for w in re.findall(r"[^\W_]+(?:'\w+)?", rest)) > (0 if any(m[1] == "type" for m in bags) else 2 + 3 * (len(parts) - 1)):
        return None, "more than that"
    for kind in {m[1] for m in bags} | ({"timer"} if timers else set()):
        rest = re.sub({"google": r"(?i)\b(?:search|find)\b|[اأ]بحثي?|دوري?", "youtube": r"(?i)\b(?:search|find)\b|[اأ]بحثي?|دوري?", "video": r"(?i)\bfind\b|دوري?", "press": r"(?i)\b(?:click|press)\b|اضغطي?", "type": r"(?i)\b(?:type|write)\b|[اأ]كتبي?",
                       "timer": r"(?i)\bremind\b"}.get(kind, r"(?!)"), " ", rest, count=1)
    for word, off in (("another song", r"(?i)\bfind\b"), ("findbar", r"(?i)\bsearch\b"), ("subtitles on", r"(?:ال)?ترجم[ةه](?!\w)"), ("subtitles off", r"(?:ال)?ترجم[ةه](?!\w)"), ("takeback", r"(?:زي|مثل) ما كان\w*")):
        if word in parts:
            rest = re.sub(off, " ", rest)
    if any(m[1] in ("weather", "where", "calc") for m in bags):
        rest = re.sub(r"كيف|وين|وش|شلون", " ", rest)
    if any(p.startswith(("key ", "pick ")) for p in parts):
        rest = re.sub(r"(?i)\b(?:press|click)\b|اضغطي?", " ", rest, count=1)
    if not all(p.startswith("tell ") for p in parts) and (ASKS.search(rest) and not any(m[1] in ("where", "calc", "weather") for m in bags) or HER.search(rest) and parts != ["her song"] or TALKS.search(rest) or CLAUDES.search(rest)):
        return None, "part of it is Claude's"
    steps: list[Step] = []
    said, app, carry = [], "", False

    def read() -> bool:
        """What has gathered so far is read by the quick rules, in one breath."""
        got = instant.match(" and then ".join(said), "en", ctx) if said else []
        said.clear()
        steps.extend(got or [])
        return got is not None
    for k, p in enumerate(parts):
        if m := CARRY.fullmatch(p):
            if any(not BEFORE_WORDS.match(q) and not (m[1] == "song" and q == "open Spotify") for q in parts[:k]) or not read():
                return None, "not ready for it"
            st = carried(m[1], m[2], text, instant._State("en", ctx))
            if not st:
                return None, f"no {m[1]}"
            steps.append(st)
            carry = True
            continue
        if carry and not AFTER_WORDS.match(p):
            return None, "not ready for it"
        if not (app and p in WINDOWS) and not proved(p, text, ctx) or app and p in WINDOWS and not PROOF[p].search(text):
            return None, "not in his words"
        if p.startswith("tell ") and not ((rx := TELLS.get(p[5:].removesuffix(" tomorrow"))) and rx.search(text)):
            return None, "not in his words"
        if m := LEVEL.fullmatch(p):
            n = int(m[2])
            if n > 100 or not (n in numbers(text) or n in (0, 50, 100)):
                return None, "not his number"
            said.append(f"{m[1]} {n}")
        elif m := TIMER.fullmatch(p):
            long = round(int(m[1]) * {"s": 1 / 60, "m": 1, "h": 60}[m[2]], 3)
            about = given(m[3], text) if m[3] else ""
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
            if p.startswith("subtitles ") and bool(re.search(r"(?i)\boff\b|remove|hide|lose|no more|without|طف|سكر|شيل|اخف", text)) != (p == "subtitles off"):
                return None, "the other way"
            if (much := MUCH.get(p.split()[-1])) and not much.search(text):
                p = p.rsplit(" ", 1)[0]                     # the size was its own idea: the plain one then
            if p.startswith("wifi ") and bool(re.search(r"(?i)\boff\b|\bkill|disable|disconnect|طف|سكر|قفل|افصل", text)) != (p == "wifi off"):
                return None, "the other way"
            said.append(SAY[p].replace("{it}", "it" if app else "the window"))
        elif m := AGAIN.fullmatch(p):
            if not stands(m[1], text, ctx) or not (t := actions.resolve(m[1])):
                return None, "not his app"
            said.append(f"restart {t.name}")
        elif m := NAMED.fullmatch(p):
            if not stands(m[2], text, ctx) or not (t := actions.resolve(m[2])):
                return None, "not his app"
            if m[1] in ("open", "quit", "hide"):
                said.append(f"{m[1]} {t.name}")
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
        self.gate = threading.Lock()
        self.ready, self.n, self.used, self.slow, self.began = False, 0, time.monotonic(), 0, -1e9
        self.idle = IDLE if hardware.this().memory > 18 else 300           # it is loaded again while he speaks, so on a smaller Mac it needn't wait in the memory
        self.box: queue.Queue = queue.Queue()
        self.lock, self.off = threading.Lock(), ""
        self.asked = self.did = 0
        self.why = ""                                     # why the last sentence was not its business; orbit.py writes it into her numbers
        self.last: tuple | None = None                    # (his words, command, when) of its last idea; only in memory, gone when she closes
        self.refused: set[str] = set()
        self.strikes: dict[str, int] = {}

    def start(self) -> bool:
        with self.gate:                                   # his first sound and his first words both wake it: one model, not two
            return self._start()

    def _start(self) -> bool:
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
        with self.gate:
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
            n, end = self.n, time.monotonic() + (PATIENT if ctx.get("offline") or ctx.get("alone") else WAIT)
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
        self.why = ""
        try:
            if (said := " ".join(re.findall(r"\w+", text.lower()))) in self.refused:
                self.why = "he said no to it"
            elif len(text.split()) > WORDS:
                self.why = "long"
            elif _no_order(text):
                self.why = "no order"
            elif LATER.search(text) and not PROOF["timer"].search(text) and not (PROOF["takeback"].search(text) and not LATER.search(re.sub(r"(?i)\bbefore\b|قبل", " ", text))) and not (re.search(r"(?i)tomorrow|بكر[ةه]", text) and (TELLS["weather"].search(text) or TELLS["rain"].search(text))):
                self.why = "later"
            if self.why:
                return None
            if (w := WANTS.fullmatch(text.strip())) and (got := instant.match("افتحي " + w[1], "ar", ctx)) and [s.op for s in got] == ["open"]:
                self.last = (said, "open", time.monotonic())            # "I want Spotify" is no question for a model: it once said quit
                return got
            out, p = self.ask(text, ctx)
            if not out or p < SURE:
                self.why = "not sure" if out else "not there"
                self.asked += bool(out)
                return None
            steps, self.why = judge(out, text, lang, ctx)
            self.asked += 1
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
