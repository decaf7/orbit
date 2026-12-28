"""What should happen with what the user just said?

Pure logic: a turn and the state of things in, one decision out. No sound, no screen, no AI, so any
situation can be replayed in a test. The main kinds:

    ignore     not for her, or only "mm-hm": she carries on
    yes        the user only called her name
    hush       be quiet (work goes on)          stop_work   stop the work and be quiet
    resume     go on from where she was cut     skip        leave that, say the rest     repeat   say it again
    pause      stop listening until called      wake        listen again
    instant    simple commands, done without AI (Decision.steps)
    ask        a new request                    extend      the rest of the sentence just started
    steer      something more for the running task; it goes on
    redirect   a change of mind: stop what's running, do this instead
    aside      small talk or a question while she works: answered at once, the work goes on
    asks       a word is missing, and nothing says which: one short question (orbit.py decides this one)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ears import HANGING, like, norm
from instant import AR_DONT


@dataclass
class State:
    speaking: bool = False
    said: str = ""                 # what the user heard of her current (or just cut) reply
    current: str = ""              # the piece that was cut
    rest: str = ""                 # what she had not said yet
    cut_ago: float = 1e9           # seconds since the user cut her off
    spoke_ago: float = 1e9         # seconds since she last made a sound
    asked: bool = False            # her last reply ended with a question
    busy: bool = False             # Claude is running
    acting: bool = False           # ...and already using the Mac
    paused: bool = False
    in_call: bool = False
    media: bool = False            # the Mac is playing something
    ask_text: str = ""             # the last request sent to Claude
    ask_gap: float = 1e9           # silence between that request and this one
    answered: bool = True          # she has started answering it
    talked_ago: float = 1e9        # since the last real exchange
    ctx: dict = field(default_factory=dict)   # for instant.match


@dataclass
class Decision:
    kind: str
    text: str = ""
    ack: str = ""                  # sound to make at once: yes, ok, on_it, listening, stopped
    note: str = ""                 # what Claude should know about the situation
    steps: list | None = None
    why: str = ""                  # for the log


def _norm(text: str) -> list[str]:
    """norm() plus one spelling for the Arabic word ending ة / ه, and her name written as two words."""
    return norm(re.sub(r"\bor bit\b", "orbit", text, flags=re.I).replace("ة", "ه"))


def _set(*phrases: str) -> set[str]:
    return {" ".join(_norm(p)) for p in phrases}


def _made_of(words: list[str], *sets: set[str]) -> list[set[str]] | None:
    """Is the whole sentence built from these small phrases ("no no stop", "yeah yeah")? Which ones, or None."""
    out, i = [], 0
    while i < len(words):
        for n in range(min(5, len(words) - i), 0, -1):
            piece = " ".join(words[i:i + n])
            if hit := next((x for x in sets if piece in x), None):
                out.append(hit)
                i += n
                break
        else:
            return None
    return out


NAMES = ("orbit", "orbits", "orbet", "اوربت", "اوربيت", "اربت", "اوربيتا")
POLITE = _set("hey", "hi", "ok", "okay", "please", "now", "so", "well", "just", "oh", "um", "uh", "girl", "يا", "طيب", "لو سمحتي",
              "لو سمحت", "بليز", "الحين", "اوكي", "هاي", "هلا")
QUIET = _set("quiet", "you stop talking", "لا تكلمي", "لا تكلمين", "ستوب توكينق", "be quiet", "shh", "shhh", "sh", "hush", "shut up", "stop talking", "enough", "that's enough", "okay enough",
             "enough talking", "zip it", "silence", "اسكتي", "اسكت", "بس", "بس خلاص", "خلاص", "خلاص بس", "كافي", "يكفي", "اص", "اش", "هش",
             "لا تتكلمين", "وقفي كلام", "بس كذا", "stop speaking", "be silent", "keep quiet",
             "don't speak", "don't talk", "do not speak", "do not talk", "no talking", "stay quiet", "stay silent", "not a word", "لا تتكلمي", "لا تحكين", "ولا كلمه")
STOP = _set("stop", "ستوب", "ستب", "ستوبي", "ستوب ستوب", "stop stop", "stop it", "stop that", "stop now", "stop this", "cancel", "cancel that", "cancel it", "abort", "halt",
            "never mind", "nevermind", "forget it", "forget that", "leave it", "drop it", "freeze", "hold it", "وقف", "وقفي", "توقفي", "توقف",
            "stop what you're doing", "stop working", "stop working on that", "stop working on it", "stop everything", "stop the task", "وقفي شغل",
            "الغي", "الغيه", "الغيها", "انسي", "انسيها", "انسي الموضوع", "خليها", "خليه", "كنسلي", "كنسل", "اوقفي", "لا خلاص")
_DOING = r"(?:draw|paint|sketch|mov|click|typ|writ|scroll|go|do|work|runn)ing"
# Said before, or it is seen to still go on: always a stop, busy or not.
ENOUGH = re.compile(
    r"^\W*(?:(?:no+|but|hey|okay|ok|orbit|please|and|why)\W+)*(?:"
    r"i (?:just |already )?(?:told|said|asked)(?: you)?(?: to)? (?:just )?(?:\w+ing )?stop\b(?! (?:the|at|by|when|in)\b).{0,20}"
    r"|(?:you(?:'re|\u2019re| are)|it(?:'s|\u2019s| is)|are you) still (?:\w+ing )??" + _DOING + r"(?: it| that| this)?"
    r"|(?:(?:you )?(?:didn'?t|did not|won'?t|haven'?t)|you don'?t|can'?t you) stop(?:ped)?"
    r"|(?:just )?stop (?:\w+ing )??" + _DOING + r"(?: it| that| this| now| please)*"
    r"|(?:قلت|اقول|أقول) ?لك (?:وقفي|توقفي|خلاص|بس)(?: (?!(?:ال|هال)?(?:موسيق|[اأ]غني|[اأ]غاني|صوت|فيديو|مقطع|فلم|فيلم))\w+)?"
    r"|(?:للحين|لسا|لسه|لساتك|ما زلتي|مازلتي) (?:قاعده |قاعدة )?(?:ترسمين|تكتبين|تتحركين|تشتغلين|تحركين)(?: \w+)?"
    r"|وقفي (?:الرسم|رسم|الكتابه|الكتابة|كتابة)"
    r")\W*$", re.I)
HOLD = _set("wait", "wait wait", "hold on", "hang on", "one second", "one sec", "just a second", "a second", "listen", "listen to me",
            "hear me first", "hear me out", "let me talk", "let me finish", "لحظه", "ثانيه", "شوي", "دقيقه", "اصبري", "انتظري", "اسمعي",
            "اسمعيني", "خليني اتكلم", "استني", "wait a minute", "wait a second", "a minute", "a moment", "one moment", "one minute", "give me a second",
            "give me a sec", "give me a minute", "just a sec", "a sec", "just a minute", "sec", "moment", "second", "ثواني", "دقايق", "لحظات", "استنى")
GLUE = _set("no", "yes", "yeah", "ok", "okay", "please", "thank you", "thanks", "i said", "can you", "could you", "would you", "will you", "just", "now",
            "right now", "orbit", "hey", "for", "لا", "قلت لك", "قلت", "ممكن", "شوي", "شكرا", "طيب", "ايه", "يا", "الحين")
GO_ON = _set("continue", "go on", "carry on", "keep going", "go ahead", "resume", "continue please", "you can continue", "keep talking",
             "finish", "finish it", "كملي", "كمل", "اكملي", "تابعي", "تابع", "كملي كلامك", "وبعدين", "ايه كملي", "استمري")
# Said while she works, these only push her on. Handed to Claude they would be one more thing to do, and the task would take longer.
PUSHES = GO_ON | _set("keep working", "keep working on it", "keep work", "keep go", "keep it going", "keep at it", "keep doing it", "keep trying", "go on working", "continue working", "carry on working",
                      "work", "do your work", "كملي شغلك", "كملي شغل", "اشتغلي", "خليك تشتغلين")
NOTHING_YET = re.compile(r"(?:(?:ok|okay|but|and|no|orbit) )*(?:(?:you|it|she) still (?:did ?n'?t|have ?n'?t|has ?n'?t|did not|have not)(?: (?:even|really))*(?: (?:do|did|done|open|opened|happen|happened|finish|finished|start|started|work|worked|move|moved))?(?: (?:it|that|this|anything))?"
                         r"|(?:still )?nothing(?: (?:is happening|happened|happens|yet))?|not yet|still not(?: (?:done|there|open|working))?|للحين ما (?:سويتي|صار|فتح|فتحتي)\w*(?: شي)?|ما صار شي)(?: (?:shit|so far|yet|at all|still|man|للحين))*")
DEAF_WORK = re.compile(r"(?:(?:please|ok|okay|now|and|just|orbit) )*(?:do ?n'?t|do not|stop) listen(?:ing)?(?: to)? (?:anything|anybody|anyone|nothing|everything|everybody|everyone|us|them|the others)(?: (?:else|now|here|please|okay|ok|we say|i say|they say))*")
JUST_THE_TYPING = re.compile(r"(?:(?:please|ok|okay|no|now) )*(?:just|only) type(?: (?:now|please))?")
SKIP = _set("skip", "skip it", "skip that", "skip this", "next", "next one", "move on", "yeah skip", "عدي", "عديها", "عديه", "تخطي",
            "تخطيه", "تخطيها", "اللي بعده", "التالي", "غيره")
AGAIN = _set("what", "what was that", "what did you say", "say that again", "say it again", "repeat", "repeat that", "come again", "again", "can you repeat that", "could you repeat that", "can you say that again", "say that one more time", "repeat what you said", "what did you just say", "عيدي كلامك", "اعيدي كلامك", "عيدي اللي قلتيه", "وش قلتي قبل شوي",
             "sorry what", "huh", "pardon", "i didn't hear you", "وش قلتي", "ايش قلتي", "وشو", "عيدي", "اعيدي", "عيديها", "ما سمعت", "كيف")
SLEEP = _set("pause", "go to sleep", "sleep", "stop listening", "don't listen", "take a break", "نامي", "لا تسمعين",
             "وقفي سمع", "لا تسمعي", "ارتاحي", "خذي بريك")
# "Be quiet until I say so": a real pause, not a polite silence.
_TILL = r"(?:un)?till? i (?:tell|say|call|ask|need|want)(?: (?:you|so|start|your name|for you|to you))*"
ASLEEP = re.compile(rf"(?:(?:i|want|need|told|you|to|can|could|will|just|and|then|now|please|ok|okay|no|hey|said) )*"
                    rf"(?:(?:mute yourself|go to sleep|stop (?:talking (?:and|or) )?listening|do ?n[o']?t listen)(?: to me| to us| to this)?(?: (?:and|or) (?:talking|speaking))?(?: and)?(?: (?:wait|stay (?:quiet|silent|muted)|be quiet))?(?: {_TILL})?"
                    rf"|(?:wait|be quiet|stay quiet|stay silent|stay muted|quiet|do ?n[o']?t (?:talk|speak|answer|say anything)) {_TILL})"
                    rf"(?: (?:right|now|please|for now|okay|ok|for a (?:while|bit|minute)))*"
                    r"|(?:(?:طيب|خلاص|الحين|ابيك|ابغاك|يلا) )*(?:(?:اكتمي|كتمي|سكري) (?:نفسك|صوتك|المايك)|(?:اسكتي|انتظري|لا تتكلمين|لا تسمعين|لا تردين|اكتمي نفسك) (?:لين|لما|الين|حتى|الى ان) (?:اقولك|اقول لك|اناديك|اكلمك|اقول))(?: الحين)?")
# "Just do the job, don't listen to me": hands and Claude go on, ears and voice are off.
_NOEAR = r"(?:do ?n[o']?t|stop|without|no) listen(?:ing)?(?: to (?:me|us|anyone))?(?: anymore)?"
_JUST = r"(?:just |only |keep )+(?:work(?:ing)?|do(?:ing)? (?:the |your |that )?(?:job|work|task)|(?:finish(?:ing)?) (?:the |your )?(?:job|work|task))"
JUST_WORK = re.compile(rf"(?:(?:please|ok|okay|orbit|now|and|you|can|mute yourself|be quiet|i want you to) )*(?:{_JUST}(?: and| but)? {_NOEAR}|{_NOEAR}(?: and| but)? {_JUST}|(?:turn on |start |go (?:in)?to |switch to )?(?:just )?work mode(?: on)?|mute yourself(?: and| but) {_JUST})"
                       r"(?: (?:please|now|okay|ok))*|(?:(?:طيب|الحين|يلا) )*(?:بس )?(?:اشتغلي|كملي شغلك)(?: بس)? (?:و ?)?(?:لا تسمعين|لا تسمعيني|لا تسمعي)(?: لي)?")
# "Just work and tell me at the end": the same, and at the end she comes back and says so.
_MATES = re.compile(r"\b(?:work|working|go|continue|carry on|finish it) (?:on (?:it|this|that) )?(?:together|with (?:him|it|each other|claude|cloud|claude code|cloud code|your (?:team ?mate|friend|partner)))\b|\byou (?:two|guys|both) (?:just )?(?:work|go|continue|finish)\b"
                    r"|(?:اشتغلوا|اشتغلي معه|اشتغلي مع كلود|كملي معه|كملوا)")
_EARS_OFF = re.compile(r"\b(?:no need (?:to|for you to)|you don'?t (?:need|have) to|do ?n'?t|dont|stop|without) listen(?:ing)?\b|لا تسمعين|لا تسمعون|لا تسمعي|ما يحتاج تسمع")
# "Mute yourself" is about her voice: she still hears and works on. "... until I tell you" is a real pause, see ASLEEP.
MUTE = re.compile(r"(?:(?:please|ok|okay|no|now|listen|hey|and|just|can|could|you|i|want|need|to|told|said|orbit|alright|then) )*(?:mute (?:yourself|your voice|your sound)|turn (?:off your voice|your voice off))(?: (?:please|now|right|okay|ok|for|a|bit|while))*"
                  r"|(?:(?:طيب|خلاص|الحين|يلا) )*(?:اكتمي|كتمي|طفي|سكري) صوتك(?: (?:الحين|شوي|خلاص))*")
def whole(text: str, lang: str) -> bool:
    """A whole order about herself ("mute yourself", "show me your hand"): nothing more is coming, so no waiting for it.
    One word alone may be only a beginning."""
    if len(text.split()) < 2:
        return False
    d = decide(text, lang, State())
    return d.kind in ("voice", "pause", "work", "body")


# "Shut yourself down": answered here, because Claude would look for a command in the Terminal.
OFF = re.compile(r"(?:(?:oh|no|now|you|just|please|ok|okay|and|can|could|i|want|need|to|said|then|orbit|alright) )*"
                 r"(?:(?:shut|turn|switch|power) (?:yourself (?:down|off)|(?:down|off) yourself)|(?:close|quit|exit|kill) (?:yourself|orbit|the orbit app)|shut ?down orbit|(?:turn|switch) (?:off orbit|orbit off))"
                 r"(?: down)?(?: and (?:go (?:back )?to sleep|stay (?:off|closed)))?(?: (?:please|now|completely|fully|okay|ok|bye))*"
                 r"|(?:(?:خلاص|طيب|الحين|يلا|لا) )*(?:سكري|قفلي|اقفلي|طفي|اطفي) نفسك(?: (?:الحين|خلاص))*")
# "No voice, just text": her voice goes, her ears stay.
_WRITE = r"(?:just |only |keep |start )*(?:type|typing|write|writing|text|texting|chat)(?: only)?(?: (?:now|please|instead|from now on|to me|with me|in (?:the )?(?:chat|text)|okay|ok))*"
TYPE_ONLY = re.compile(rf"(?:.{{0,60}}\b(?:mute (?:yourself|your voice)|do ?n[o']?t (?:talk|speak)|stop (?:talking|speaking)|never talk|no (?:voice|talking|sound)|(?:not|n't) (?:gonna|going to) (?:talk|speak)(?: out loud)?)\b.{{0,30}}? {_WRITE}"
                       r"|(?:please |okay |ok )?(?:just|only) (?:type|text)(?: (?:now|please|from now on|to me|in (?:the )?chat))*"
                       r"|(?:please )?(?:mute|turn off|switch off) your voice(?: please| now)?|(?:switch|change|go)(?: back)? to (?:chat|text|typing)(?: mode)?(?: please| now)?"
                       r"|.{0,30}(?:لا تتكلمين|لا تكلمين|لا تحكين|اسكتي|اكتمي صوتك|كتمي صوتك|بدون صوت|بلا صوت).{0,25}(?:اكتبي|كتابه|الشات)(?: لي)?(?: في الشات| بالشات| الحين| بس)*"
                       r"|(?:بس|فقط) (?:اكتبي|كتابه)(?: لي)?(?: في الشات| بالشات| الحين)*|(?:اكتمي|كتمي|طفي) صوتك(?: الحين)?|(?:حولي|حول) (?:على |ل)?(?:ال)?(?:شات|كتابه))")
VOICE_ON = re.compile(r"(?:(?:please|okay|ok|now|you can|can you) )*(?:unmute (?:yourself|your voice)|use your voice|(?:turn|switch) (?:on your voice|your voice (?:back )?on)|start talking"
                      r"|(?:talk|speak)(?: to me)? (?:again|out loud|aloud)|(?:go|switch|change)(?: back)? to voice(?: mode)?)(?: (?:again|now|please))*"
                      r"|(?:(?:خلاص|الحين|يلا|طيب) )*(?:ارجعي )?(?:تكلمي|كلميني|احكي) (?:بصوتك|بصوت|مره ثانيه|من جديد|عادي)(?: الحين)?|(?:شغلي|رجعي|افتحي) صوتك(?: الحين)?|فكي الكتم")
# Quiet mode, for a film or a pause: she says nothing until she is called.
_QUIET = r"(?:movie|film|cinema|quiet|pause) mode"
_WHO = r"(?:them|everyone|everybody|people|others|the others|my friends?|the guys|the boys|the call|discord|(?:the |my )?(?:screen ?share|stream))"
SHARES = [(re.compile(r"^(?:(?:please|okay|ok|now|can you|could you|you can|orbit|and|hey|so|then|يلا|ممكن|الحين|طيب) )*(?:" + en + "|" + ar + r")(?: (?:please|now|again|too|on discord|in discord|on the call|on the screen ?share|in the screen ?share|on my screen ?share|الحين|لو سمحتي|في ديسكورد|بالديسكورد))*$", re.I), what) for what, en, ar in (
    ("both", rf"join (?:us|{_WHO}|the discord|the discord call)|(?:show yourself|be visible|let them see you) and (?:talk|speak)(?: (?:to|with) {_WHO})?|let {_WHO} see and hear you", r"ادخلي معنا|انضمي لنا|خليهم يشوفونك ويسمعونك"),
    ("hide both", rf"leave (?:us|the call|discord|the discord call)|(?:do not|don't|dont) let {_WHO} (?:see or hear|see and hear|hear or see) you", r"اطلعي من المكالمه|لا يشوفونك ولا يسمعونك"),
    ("see", rf"show yourself(?: (?:to|on|in) {_WHO})?|(?:let|make) {_WHO} see you|(?:be|make yourself|become|stay) visible(?: (?:to|on|in) {_WHO})?|{_WHO} can see you", r"اظهري(?: لهم)?|خليهم يشوفونك|وريهم نفسك"),
    ("hide", rf"(?:hide yourself|hide)(?: from {_WHO})?|(?:be|go|make yourself|become|stay) invisible(?: (?:to|on|in) {_WHO})?|(?:do not|don't|dont) (?:let {_WHO} see you|be visible|show yourself(?: (?:to|on|in) {_WHO})?)", r"اختفي(?: عنهم)?|لا يشوفونك|لا تخلينهم يشوفونك|لا تظهرين(?: لهم)?"),
    ("hear", rf"(?:talk|speak) (?:to|with) {_WHO}|(?:let|make) {_WHO} hear you", r"كلميهم|تكلمي معهم|سولفي معهم|خليهم يسمعونك"),
    ("unheard", rf"(?:stop|no more) (?:talking|speaking) (?:to|with) {_WHO}|(?:do not|don't|dont) (?:(?:talk|speak) (?:to|with) {_WHO}|let {_WHO} hear you)|mute yourself (?:to|for|on|in) {_WHO}", r"لا تكلمينهم|لا يسمعونك|لا تخلينهم يسمعونك|وقفي كلام معهم"))]
# "Tell them who you are": a line for the others, so they have to hear it.
TO_THEM = re.compile(rf"\b(?:tell|ask|greet|thank|answer) {_WHO}\b|\b(?:say|introduce yourself|explain|sing|read|show)\b.{{0,80}}\bto {_WHO}\b|(?:^|\s)(?:قولي|احكي|اشرحي|غني|عرفي بنفسك) لهم\b|(?:^|\s)(?:سلمي عليهم|اساليهم|ردي عليهم|قوليلهم)\b", re.I)


def shares(text: str) -> str:
    """What is wanted of her among the others: see, hide, hear, unheard, both, hide both, or ""."""
    said = " ".join(re.sub(r"[^\w\s']", " ", text.lower().replace("\u2019", "'")).split())
    said = " ".join(w for w in said.split() if w not in NAMES)
    said = said.translate(str.maketrans("أإآىة", "اااىه"))
    return next((what for rx, what in SHARES if rx.fullmatch(said)), "")


QUIET_ON = re.compile(rf"(?:(?:no|please|okay|ok|can|could|you|do|go|to|into|in|the|your|me|show|turn|switch|put|set|start|enable|activate|use|on|be) )*{_QUIET}(?: (?:on|please|now))*"
                      r"|(?:(?:شغلي|فعلي|حولي|على|ادخلي|وريني) )*وضع (?:ال)?(?:فلم|فيلم|سينما|هدوء|هادي|صامت)(?: (?:الحين|لو سمحتي))?")
QUIET_OFF = re.compile(rf"(?:(?:please|okay|ok|can|you|turn|switch) )*(?:(?:off|exit|leave|end|stop|disable|close|quit) (?:the |your )?{_QUIET}|{_QUIET} off)(?: (?:please|now))*"
                       r"|(?:طفي|وقفي|اطلعي من|سكري) وضع (?:ال)?(?:فلم|فيلم|سينما|هدوء|هادي|صامت)")
CALLED = re.compile(r"^(\W*(?:hi|hey|hello|yo)\W+)(?:robert|herbert|orbert|hubert|norbert|orbot|or but|or bit)\b", re.I)     # her name, as the ears hear it
CALLED_FIRST = re.compile(r"^(\W*)(?:corporate|orpeth|orbeth|or bet|or but)(?=\s*[,.!?]|\s*$)", re.I)     # another word that sounds like her name
CALLED_LAST = re.compile(r"((?:\b(?:you|it|that|this|me|thanks|okay|ok|no|yes|please|now|up|here|there))[,.]? )(?:robert|herbert|orbert|hubert|norbert|orbot|or but|or bit)(\W*)$", re.I)     # her name at the end, misheard
# About the task that is running; without one, the words go to Claude.
FASTER = re.compile(r"(?:(?:please|okay|ok|come on|can you|could you|do it|do that|go|work|be|make it|a (?:bit|little)|much|way|no|yalla|fast) )*(?:faster|fast|quicker|quickly|hurry(?: up)?|speed (?:it |this )?up)(?: (?:please|now|come on))*"
                    r"|(?:(?:يلا|طيب|سويها|سويه|خليك|خليها|ابيك|ابيها|شوي) )*(?:اسرع|بسرعه|استعجلي|عجلي|اسرعي)(?: (?:يلا|شوي|لو سمحتي|الحين|اكثر))*")
NIGHT = re.compile(r"(?:(?:please|okay|ok|turn|switch|go|put|set|start|enable|activate|disable|stop|on|off|to|into|in|the|your|be in) )*night mode(?: (?:on|off|please|now))*"
                   r"|(?:(?:شغلي|فعلي|طفي|وقفي|حولي|على) )*(?:وضع الليل|وضعك الليلي)(?: (?:الحين|لو سمحتي))?")
_NIGHT_OFF = re.compile(r"\b(?:off|disable|stop|طفي|وقفي)\b")
# Her hands, in plain words. Pointing at a thing needs eyes, so that one goes to Claude.
_NICE = r"(?:(?:please|now|okay|ok|hey|can you|could you|give me|show me|let me see|do|make) )*"
_TAIL = r"(?: (?:please|now|again|for me|at me|to me|to (?:him|her|them|us|everyone)|to the camera))*"
_ILA = r"(?:(?:الحين|يلا|طيب|ممكن|تقدرين|وريني|خليني اشوف|سوي|سوي لي|عطيني) )*"
_ILT = r"(?: (?:لي|لنا|لهم|له|لها|الحين|مره ثانيه|بيدك|شوي))*"
BODY = [(re.compile(f"{_NICE}(?:{en}){_TAIL}|{_ILA}(?:{ar}){_ILT}"), what) for what, en, ar in (
    ("wave", r"(?:a )?wave(?: (?:your hand|hello|hi|bye|goodbye))?|(?:say )?(?:hi|hello|bye) with your hand", r"لوحي|لوحيلي|سلمي بيدك|باي بيدك"),
    ("smile", r"(?:a |me a |your )?(?:big )?smile", r"ابتسمي|ابتسامه|ابتسامتك"),
    ("clap", r"clap(?: your hands)?|applause", r"صفقي|تصفيق"),
    ("thumbs_down", r"(?:a |me a )?thumbs? down", r"ابهامك تحت"),
    ("thumbs_up", r"(?:a |me a )?thumbs? up", r"ارفعي ابهامك|ابهامك"),
    ("shrug", r"(?:a )?shrug(?: your shoulders)?", r"هزي كتوفك|هزي كتفك"),
    ("hands", r"(?:(?:show )?(?:me |her |him |them |us )?your hands?|hands?(?: hands?)*)", r"(?:(?:ورينا|وريها|وريه|وريهم) )?(?:يدينك|يديك|يدك|ايدينك|ايديك)|هاند(?: هاند)*"),
    ("peace", r"(?:a |the )?peace(?: sign)?", r"علامه السلام"),
    ("dance", r"(?:a )?dance(?: more)?(?: dance(?: more)?)*(?: for me)?(?: (?:using|with) your hands?)?", r"ارقصي(?: ارقصي)*"),
    ("high_five", r"(?:a |me a )?high five", r"كفك|هاي فايف"),
    ("love", r"(?:a |me a )?heart(?: with your hands)?", r"قلب بيدك|قلب"),
    ("kiss", r"(?:a |me a )?(?:blow (?:me )?a )?kiss", r"بوسه"),
    ("salute", r"(?:a )?salute", r"تحيه عسكريه"),
    ("cheer", r"cheer(?: up high)?", r"شجعي|احتفلي"),
    ("hug", r"(?:(?:give )?(?:me |her |him |them |us )?a )?(?:big )?hug(?: (?:me|her|him|them|us))?", r"(?:عطيها |عطيه |عطينا )?(?:حضن|ضم[هة])(?: (?:حضن|ضم[هة]))*|احضنيني|احضنيها|احضنيه|ضميني|ضميها|ضميه|ضمينا"),
    ("facepalm", r"(?:a )?face ?palm", r"اضربي جبهتك"),
    ("rest", r"(?:hide|put away|close|remove) your hands?(?: away)?", r"(?:خبي|شيلي|سكري|اخفي) (?:يدينك|يديك|يدك)"))]
WAKE = _set("start", "wake up", "resume", "come back", "i'm back", "start listening", "listen", "you there", "are you there", "unpause", "unmute yourself",
            "اصحي", "قومي", "ارجعي", "رجعت", "ابداي", "اسمعيني", "انا رجعت", "وينك")
NOD = _set("mm", "mhm", "mm hm", "mmhm", "mm hmm", "uh huh", "hm", "hmm", "yeah", "yep", "yup", "right", "sure", "i see", "ok", "okay", "nice",
           "cool", "wow", "really", "oh", "ah", "aha", "haha", "true", "good", "great", "got it", "alright", "yes", "ايه", "اها", "اي", "طيب", "تمام",
           "صح", "حلو", "والله", "ممتاز", "زين", "اوكي", "ماشي", "نعم", "no way", "lol", "ما شاء الله", "ماشاء الله", "لا والله", "يا سلام", "exactly",
           "makes sense", "of course")
LAUGH = re.compile(r"^(?:(?:ha|he){2,}h?|a?haha\w*|ه{2,})$")
HELLO = _set("hi", "hey", "hello", "bye", "goodbye", "good night", "good morning", "هلا", "هاي", "مرحبا", "مع السلامة", "باي", "السلام عليكم")
FILLER = _set("the", "a", "i", "it", "is", "that", "this", "and", "but", "so", "you", "to", "uh", "um", "hmm", "hm", "mm", "ah", "oh", "well",
              "like", "of", "in", "و", "يعني", "اه", "امم", "thank you", "thanks for watching", "bye", "you")

TURNS = re.compile(     # a change of mind: what comes after is the new request
    r"^\W*(?:(?:no+|nope|nah|wait|stop|actually|instead|scratch that|forget (?:it|that)|never ?mind|cancel(?: that| it)?|hold on|not that|"
    r"i mean(?:t)?|sorry)\b|(?:لا+|لأ|مو هذا|مو كذا|مب كذا|اقصد|أقصد|قصدي|بدل(?: كذا| هذا)?|وقفي|خلاص|انسي|لحظة|اصبري)(?=[\s,،.!]|$))[\s,،.!-]*", re.I)
CANCELS = re.compile(r"^\W*(?:cancel|stop) (?:the|my) \w", re.I)      # "cancel the timer": the verb of an order, not a change of mind
DONT = re.compile(r"^\W*(?:do not|don'?t|لا ت\w+|without the)\b", re.I)
KIND = re.compile(    # friendly words that only look like a correction or an order
    r"^\W*(?:no (?:worries|problem|rush|hurry|need|stress)|take your time|don'?t (?:worry|rush|stress|hurry)|no,? (?:thanks|thank you)|"
    r"لا (?:تستعجل|تشيل|تهتم|تقلق|تحاتي)\w*|لا عادي|عادي|على راحتك|خذي راحتك|براحتك|ما عليك|لا بأس)", re.I)
KEEP = re.compile(r"^\W*(?:don'?t forget|لا تنس\w*|forget (?:the|about)|skip the)\b", re.I)          # an addition, not a "don't"
SMALL = re.compile(   # talk about the user, her or the moment, not about the task
    r"^\W*(?:i'?m|i am|i (?:love|like|hate|feel|think|had|just|was|can'?t|miss)|you'?re|you are|that'?s|that is|it'?s|this is|thank|thanks|my|we|he|she|they|"
    r"good|great|nice|wow|so|hi|hey|hello|by the way|guess what|oh|انا|أنا|انتي|انت|الله|شكرا|مشكور\w*|يعطيك|والله|تعبان\w*|احبك|أحبك|اليوم|هلا|بكرة|بكره|حلو)\b", re.I)
SOFT = re.compile(r"^\W*(?:sorry|خلاص|actually|wait|hold on|لحظة|اصبري)\b", re.I)      # openers that need a real change behind them
WRONG = _set("no", "nope", "wrong", "wrong one", "not that", "not that one", "not this", "not this one", "the other one", "لا", "لا لا", "no no", "مو هذا", "مو هذي",
             "غلط", "الثاني", "الثانيه", "that's wrong")
REQUEST = re.compile(r"^\W*(?:(?:and|also|oh)\W+)?(?:can|could|would|will) (?:you|u)\b|^\W*ممكن\b", re.I)
ADDS = re.compile(r"^\W*(?:and|also|then|plus|after that|one more|oh and|as well|و|وبعدين|بعدين|بعدها|كمان|وكمان|برضو|ثم|بعد)\b", re.I)
PRONOUN = re.compile(r"\b(?:it|that|this|them|those|there|him|her)\b|(?:^|\s)(?:هذا|هذي|هذاك|عليه|عليها|فيه|فيها|معه)(?=\s|$)|"
                     r"(?:^|\s)(?:كبر|صغر|سكر|قفل|شغل|وقف|افتح|حط|جيب)ي?(?:ه|ها)(?=\s|$)", re.I)
# Said while she works at something else, these mean the Mac and not her task: "turn it down a little", "what time is it", "close this window".
OWN_IT = re.compile(r"(?i)\b(?:turn|crank|bring) (?:it|that|this) (?:down|up)\b|\bwhat(?:'s| is)? (?:the )?(?:time|day|date)\b|\b(?:louder|quieter|brighter|darker|too loud|too quiet)\b")
THIS_WINDOW = re.compile(r"(?i)^\W*(?:(?:okay|ok|please|now|just|can you|could you)[ ,]+)*(?:close|minimi[sz]e|hide) (?:this|the|that|my) window\b|^\W*(?:please )?minimi[sz]e this\W*$")
QUESTION = re.compile(r"^\W*(?:what|who|when|where|why|how|which|is|are|was|were|do|does|did|can you tell|tell me|have you|should|would|will|"
                      r"وش|ايش|إيش|مين|متى|وين|ليش|كيف|كم|هل|شنو|تعرفين|تدرين|قولي)\b|[?؟]\s*$", re.I)
ACTION = re.compile(r"\b(?:open|play|draw|search|close|show|delete|make|create|write|type|click|find|take|start|render|paint|colou?r|put|move|"
                    r"scroll|read|send|book|add|save|rename|download|install|email|message|text|call|copy|paste|set|turn|change|fix|build|"
                    r"organi[sz]e|clean|sort|summari[sz]e|translate|schedule|remind|check|look|go|switch|run|upload|reply|post|sketch|design|record|fill|edit|finish|solve|compose|update|remove|quit|prepare|plan|compare|watch|research)\b|"
                    r"(?:^|\s)(?:و|ف)?(?:افتح|شغل|سكر|قفل|اكتب|ارسل|دور|ابحث|سوي|حط|احذف|امسح|جيب|ورني|وريني|ترجم|لخص|ذكر|اقرا|اقرئ|رتب|"
                    r"انقل|غير|كبر|صغر|نزل|ارفع|احجز|ضيف|اضف|شوف|كلم|رد|ارسم|لون|سجل|عبي|عب|صمم|حل|اشتر|قارن|جهز|عدل|حمل|ركب)\w*", re.I)


def core(text: str) -> tuple[list[str], bool]:
    """The words without her name and politeness, and whether her name was said."""
    w = _norm(text)
    named = any(x in NAMES or (len(x) > 3 and like(x, "orbit")) for x in w)
    w = [x for x in w if x not in NAMES and not (len(x) > 3 and like(x, "orbit"))]
    while w and (w[0] in POLITE or " ".join(w[:2]) in POLITE):
        w = w[2:] if " ".join(w[:2]) in POLITE and w[0] not in POLITE else w[1:]
    while w and w[-1] in POLITE:
        w = w[:-1]
    return w, named


# "Say yes and I'll book it.": she waits for an answer, though no question mark ends it.
INVITES = re.compile(r"\b(?:(?:just |only )?say (?:yes|yeah|ok|okay|go|the word|no|so|when)\b|give me (?:a|the) (?:yes|go|ok|okay)|(?:shall|should) i\b[^.!]*\?|(?:do you )?want me to\b[^.!]*\?|"
                     r"tell me (?:yes|no|if|when|which|to go)\b|is that ok(?:ay)?\b|yes or no\b|waiting for your (?:yes|word|ok))"
                     r"|(?:قل|قول|قولي|قلي|قل لي) (?:لي )?(?:نعم|اي|إي|ايه|إيه|تمام|اوكي|أوكي|لا)|عطني (?:الموافقة|الاوكي|اوكي)|(?:تبيني|تبغاني|تبغيني) [^.!]*[؟?]", re.I)


PLAIN_YES = {"yes", "yeah", "yep", "yes yes", "yeah yeah", "yes please", "نعم", "ايه", "اي", "ايوه", "ايه نعم"}
MAYBE_YES = "[If this answers something you left open or offered, act on it now, without asking again. If he is only following along, answer [silent].]"


def sleeps(text: str) -> bool:
    """Does it end with "stop listening" as a sentence of its own? Then that counts, whatever was said or played before it, except for an order."""
    told = [" ".join(re.sub(r"[^\w\s']+", " ", p).lower().split()) for p in re.split(r"(?<=[.!?؟…])\s+", text) if re.search(r"\w", p)]
    ends = [bool(ASLEEP.fullmatch(p) or p in SLEEP and p not in ("pause", "sleep")) for p in told]
    return len(told) > 1 and ends[-1] and (ends[-2] or not any(_BEGINS.match(p) for p in told[:-1]))


def waits(text: str) -> bool:
    """Did she just leave something to answer? Then "yes" is an answer and no nodding along."""
    told = [p for p in re.split(r"(?<=[.!?؟…])\s+", re.sub(r"\[\w+\]", " ", text).strip()) if re.search(r"\w", p)]
    # "Was that a yes? I'm holding it until I know.": a question counts though one more short sentence follows it.
    return any(p.endswith(("?", "؟")) for p in told[-1:]) or len(told) > 1 and told[-2].endswith(("?", "؟")) and len(told[-1].split()) <= 14 or bool(INVITES.search(text))


ASKS = re.compile(r"^\W*(?:(?:and|so|but|okay|ok|well|hey|orbit)\W+)*(?:what|who|when|where|why|how|which|is|are|am|was|were|do|does|did|have|has|you'?re|you are|i'?m|i am|"
                  r"وش|ايش|إيش|مين|متى|وين|ليش|كيف|كم|هل|شنو)\b", re.I)


_ANY = re.compile(r"(?:it|that|this|them|one|first|both|again|then|هذا|هذي|اول|الاول|اولا)")


def _stem(w: str) -> str:
    """"شغليها", "أشغله" and "شغل" are one verb."""
    return re.sub(r"(?:يها|يه|ها|ه|ي)$", "", re.sub(r"^[اأإآن](?=..)", "", w)) if re.match(r"[\u0621-\u064a]", w) else w


def answers(text: str, hers: str) -> bool:
    """She asked "Send it, or play it first?" and he says "Play it": that is her word given back, and "it" is what she asked about. As an order of its own it would start the music."""
    w = [x for x in core(text)[0] if not _ANY.fullmatch(x)]
    asks = [p for p in re.split(r"(?<=[.!?؟…])\s+", hers.strip()) if re.search(r"\w", p)][-2:]
    return len(w) == 1 and _stem(w[0]) in {_stem(x) for p in asks for x in _norm(p)}


# A sentence that begins like this is an order: "Open Safari. Then stop listening." is both.
_BEGINS = re.compile(rf"(?:(?:hey|orbit|please|okay|ok|and|now|then|so|can you|could you|يا|اوربت|طيب|الحين|ممكن) )*(?:{ACTION.pattern})", re.I)


def for_later(text: str) -> bool:
    """Something new for her hands, said while they are busy. "Take your time" and "did you send it?" are not."""
    return tasky(text) and not KIND.match(text) and not DONT.match(text) and not ASKS.match(text)


def tasky(text: str) -> bool:
    return bool(ACTION.search(text))


# ---- what only makes sense with what was done a moment ago ----------------------------------------------------
# "No, the other way", "this one too", "bring it back", "لا الثانية": short, and nothing else in it. It becomes the plain order the quick rules
# read, always about the last step, so there is still one way to act. What is not whole and clear here goes on to the quick brain and to Claude.
FRESH = 45.0                   # seconds, the same as "again" in instant.py
_LEAD = re.compile(r"^(?:(?:no|nope|nah|wait|oops|oh|sorry|actually|ok|okay|now|then|just|i mean|i meant|لا|لالا|طيب|الحين|والحين|يلا|بس|قصدي|اقصد) )+(?=\S)")
_NO_THEN = re.compile(r"(?i)^\W*(?:orbit\W+)?(?:(?:no+|nope|nah|لا+)\s*[,،.!]|(?:sorry|i mean|i meant|قصدي|[اأ]قصد)\b)")          # "no, light" is a correction, "no light" may be a complaint
_TAIL_ = re.compile(r" (?:please|now|instead|i mean|i meant|لو سمحتي|الحين|طيب)$")
_LITTLE_ = r"(?:just |only )?(?:a )?(?:little bit|tiny bit|little|bit|touch|tad)|شوي|شويه|قليل"
_SIZED = re.compile(rf"^(?:(?P<a>{_LITTLE_}) )?(?P<x>.+?)(?: (?P<b>{_LITTLE_}))?$")
_OTHER = re.compile(r"(?:the )?(?:(?:other|opposite|wrong) (?:way|direction)(?: around)?|opposite)|ب?العكس|(?:ال)?اتجاه الثاني")
_OTHER_SIDE = re.compile(_OTHER.pattern + r"|(?:to |on )?(?:the )?(?:other|opposite|wrong) side|(?:علي )?(?:ال)?(?:جهه|ناحيه|طرف) الثاني(?:ه)?")
_TOO = re.compile(r"(?:thats |its )?(?:(?:way |a bit |a little )?too (?:much|far)|not (?:that|so) (?:much|far))|(?:مره |واجد )?كثير(?: كذا| مره)?|زياده عن اللزوم")
_MORE_ = re.compile(r"(?:still |thats )?not enough|(?:even |still )?(?:more|further)(?: more| than that| again)?|again|once more|one more time|(?:زيدي?|كمان|زياده|اكثر)(?: بعد)?|(?:لسا )?ما يكفي|مو كافي")
_EVEN = r"(?:(?:even|still|much|go|make it|a lot|further) ){0,2}"
_PAST = r"(?: than that| again| still| more| بعد| كمان)?"
# last step -> its two ways: (how it is said, the order), and the one that stands against it
_TWO = {k: [(re.compile(_EVEN + f"(?:{said})" + _PAST), order) for said, order in v] for k, v in {
    "volume": [(r"up|louder|higher|ارفعيه?|عليه|اعلي|زيدي?ه", "turn it up"), (r"down|lower|quieter|softer|نزلي?ه?|وطي?ه?|قصري?ه?|خففي?ه?|اقل|اوطي", "turn it down")],
    "brightness": [(r"up|brighter|higher|ارفعيه?|زيدي?ه|اعلي", "brightness up"), (r"down|darker|dimmer|lower|نزلي?ه?|خففي?ه?|قللي?ه?|اقل", "brightness down")],
    "scroll": [(r"(?:back )?up|higher|(?:ارجعي |اطلعي )?فوق", "scroll up"), (r"(?:back )?down|lower|(?:انزلي )?تحت", "scroll down")],
    "zoom": [(r"(?:back )?in|closer|bigger|larger|قربي|كبري?ه?ا?", "zoom in"), (r"(?:back )?out|smaller|ابعدي|صغري?ه?ا?", "zoom out")],
    "size": [(r"bigger|larger|wider|كبري?ها", "make the window bigger"), (r"smaller|narrower|صغري?ها", "make the window smaller")]}.items()}
# "too quiet now", "still too bright": what is wrong with it says which way
_WRONG_WITH = {"volume": (r"quiet|low|soft|واطي", r"loud|high|عالي|مزعج"), "brightness": (r"dark|dim|مظلم|ظلام", r"bright|ساطع|قوي"), "zoom": (r"small|tiny|صغير", r"big|large|huge|كبير"), "size": (r"small|tiny|narrow|صغيره?", r"big|large|wide|huge|كبيره?")}
_STILL_ = r"(?:(?:its|thats|now|still|just|way|a bit|a little|much|too|لسا|صار|صارت|مره) )*(?:too|still|لسا|صار|صارت) (?:مره )?"
_SIDES = {"left": "right", "right": "left", "top": "bottom", "bottom": "top", "top_left": "top_right", "top_right": "top_left", "bottom_left": "bottom_right", "bottom_right": "bottom_left"}
_SIDE = re.compile(r"(?P<p>(?:to |on |in |at )?(?:the )?)(?P<w>left|right|top|bottom|middle|cent(?:er|re))(?P<h> side| half)?|(?P<q>علي |في |ع )?(?:ال)?(?P<x>يمين|يسار|فوق|تحت|نص|وسط)")
_WHERE_ = {"يمين": "right", "يسار": "left", "فوق": "top", "تحت": "bottom", "نص": "center", "وسط": "center", "middle": "center", "centre": "center"}
_AGAIN_IT = re.compile(r"(?:(?:bring|get|put|give me|open|show) (?:it|that|that one|this one)(?: back(?: up)?(?: again)?| again)|re ?open (?:it|that|that one|this one)|undo that|(?:رجعي?|استرجعي?)(?:ه|ها)(?: (?:مره ثانيه|من جديد|زي اول|زي ما كانت?))?|افتحي?(?:ه|ها) (?:مره ثانيه|من جديد))")
_CLOSE_IT = re.compile(r"(?:close|shut) (?:it|this|that|this one|that one)(?: again| too| as well)?|(?:سكر|قفل|اقفل)ي?(?:ه|ها)(?: بعد| كمان)?")
_THIS_TOO = re.compile(r"(?:and )?(?:close )?this(?: one)? (?:too|also|as well)|and (?:this|that) one|و?هذا (?:بعد|كمان|برضو)(?: سكريه)?|وهذا (?:ال)?(?:تاب|تبويب)")
_NEXT_ONE = re.compile(r"(?:and )?(?:the )?next one|(?:و)?اللي بعد(?:ه|ها)")
_ONE_BACK = re.compile(r"(?:and )?(?:(?:go )?(?:back )?(?:to )?the (?:one before|previous one)|(?:go )?back to the last one|previous one|(?:go )?back one|one (?:more )?back)|(?:و)?اللي قبل(?:ه|ها)|(?:ارجعي|رجعي) واحده?")
_PLAY_ON = re.compile(r"(?:turn it |put it )?back on|play it again|(?:كملي?|رجعي?|شغلي?)(?:ه|ها)")          # "go on" may be meant for a person the music was stopped for
_NTH = re.compile(r"(?:tab )?(?:the )?(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)(?: one)?|(?:number )?(\d|one|two|three|four|five|six|seven|eight|nine)")
_NOT_IT = re.compile(r"^(?:(?:no|nope|nah|oops|sorry|wait|i mean|i meant|not (?:that|this)(?: one)?|wrong one|لا|لالا|مو هذا|مو هذي|قصدي|اقصد) )+(?P<n>\S+(?: \S+){0,2})$")
_ALSO_A_WORD = re.compile(r"(?i)music|messages|photos|books|numbers|pages|maps|mail|clock|weather|notes|contacts|reminders|calendar|(?:ال)?(?:موسيق[يى]|رسائل|صور|كتب|[اأ]رقام|صفحات|خرا[ئي]ط|بريد|ساع[ةه]|طقس|تقويم)")          # "no music"
_AND_IT = re.compile(r"^(?:(?:and|also|plus) (?P<a>\S+(?: \S+){0,2}?)|و ?(?P<b>\S+(?: \S+)??)|(?P<c>\S+(?: \S+){0,2}?))(?P<t> too| as well| also| بعد| كمان| برضو)?$")


# A word about it first, then the order: "I don't need this one, close it", "that was the wrong one, get it back", "عديتيه ارجعي واحد". Only words that name no other thing.
_IT_ = r"(?:this|that|it)(?: one)?"
_WHY_IT = {k: re.compile(v) for k, v in {
    "shut": rf"i (?:dont|do not) (?:need|want|like) {_IT_}(?: any ?more)?|(?:im |i am )?(?:done|finished) with {_IT_}|(?:ive |i have |i )?(?:already )?(?:read|seen) {_IT_}(?: already)?|(?:(?:its|thats|this is) )?the wrong one|(?:هذا )?ما (?:احتاجه|ابيه|ابغاه|ابيها|احتاجها)|(?:هذا )?خلصت منه|قريته",
    "back": rf"i (?:still )?(?:need|needed|want|wanted) {_IT_}|i wasnt (?:finished|done)(?: with {_IT_})?|(?:(?:that|it) was )?(?:the )?wrong one|not that one|my mistake|by mistake|hang on|لحظه|(?:لحظه )?كنت (?:اقراه|احتاجه|ابيه|اقراها|احتاجها|ابيها)|غلط|بالغلط",
    "": rf"(?:you |that |we )?went (?:too far|past it)|(?:thats |that was )?(?:too (?:far|much)|not enough|not it|enough)|you (?:missed|passed|skipped) it|not {_IT_}|not quite|nearly(?: there)?|almost(?: there)?|(?:thats |that was )?(?:the )?wrong (?:way|one|side)|i (?:dont|do not) like {_IT_}|"
        r"عديتيه|عديتيها|فاتني|مو هذا|مو هذي|بعيد|مره كثير|ما عجبني(?: كذا)?|ما عجبتني(?: كذا)?"}.items()}


def follow(text: str, lang: str, ctx: dict, match) -> list | None:
    """The steps of a short sentence that goes on with the last step, or None."""
    if got := _goes_on(text, lang, ctx, match):
        return got
    words = text.split()
    if ctx.get("told") or not ctx.get("last_steps") or not 3 <= len(words) <= 12:
        return None
    for i in range(1, len(words)):
        why = " ".join(_norm(" ".join(words[:i])))
        why = re.sub(r"^(?:hang on|hold on|لحظه) (?=\S)", "", _LEAD.sub("", why))
        if not (words[i - 1][-1] in ",،.!;" or re.search(r"[\u0621-\u064a]", words[i])) or not any(rx.fullmatch(why) for rx in _WHY_IT.values()):
            continue
        order = " ".join(words[i:])
        got = _goes_on(order, lang, ctx, match) or float(ctx.get("last_age") or 0) <= FRESH and "?" not in text and "؟" not in text and match(order, lang, ctx) or None
        last, one = ctx["last_steps"][-1], got[0] if got and len(got) == 1 else None
        if not one or getattr(last, "op", "") not in (one.op, "quit", "hide") or one.op not in (getattr(last, "op", ""), "open"):
            continue
        kind = "shut" if one.args.get("act") == "close" else "back" if one.args.get("act") == "reopen" or one.op == "open" else ""
        if _WHY_IT[kind].fullmatch(why):
            return got
    return None


def _goes_on(text: str, lang: str, ctx: dict, match) -> list | None:
    last = (ctx.get("last_steps") or [None])[-1]
    if not last or not hasattr(last, "op") or ctx.get("told") or float(ctx.get("last_age") or 0) > FRESH or re.search(r"[?؟]", text) or AR_DONT.search(text):
        return None
    whole = " ".join(w for w in _norm(text) if w not in NAMES)
    if not whole or len(whole.split()) > 8 or re.search(r"\bright now$", whole):
        return None
    said, no, corrects = _LEAD.sub("", whole), bool(re.match(r"(?:no|nope|nah|i mean|i meant|لا|لالا|قصدي|اقصد)\b", whole)), bool(_NO_THEN.match(text))
    while (cut := _TAIL_.sub("", said)) != said:
        said = cut
    op, a, order = last.op, last.args, ""
    m = _SIZED.match(said)
    size, bare = " a little" if m["a"] or m["b"] else "", m["x"]
    act = str(a.get("act") or a.get("op") or "")
    front = str(ctx.get("front_app") or "")
    here = not a.get("app") or a["app"] == front          # the window meant is the one in front

    def two(kind: str, now: int) -> str:
        """More of it, the other way, too much of it, or the way that was named."""
        ways = _TWO[kind]
        if (w := next((i for i, x in enumerate(_WRONG_WITH.get(kind, ())) if re.fullmatch(_STILL_ + f"(?:{x})(?: now| still| مره)?", " ".join(_norm(text)))), None)) is not None:
            return ways[w][1] + ("" if w == now else " a little")
        if (named := next((order for rx, order in ways if rx.fullmatch(bare)), "")) and (no or bare not in ("in", "out")) and not (no and not corrects and named == ways[now][1]):          # "no louder" after "louder": enough
            return named + size
        if _MORE_.fullmatch(bare) and not no:
            return ways[now][1] + size
        if _OTHER.fullmatch(bare):
            return ways[1 - now][1]
        return ways[1 - now][1] + " a little" if _TOO.fullmatch(said) and (said != "كثير" or no) or bare == "less than that" else ""          # "كثير" alone is also "a lot"

    if op == "volume" and a.get("mute") and re.fullmatch(r"(?:(?:turn |put )?(?:the )?(?:sound|it) )?(?:back on|on again)", said):
        order = "unmute"
    elif op in ("volume", "brightness") and "by" in a:
        order = two(op, int(a["by"] < 0))
    elif op == "scroll" and not a.get("to_end") and a.get("dir") in ("up", "down"):
        order = two(op, int(a["dir"] == "down"))
    elif op == "zoom" and a.get("dir") in ("in", "out"):
        order = two(op, int(a["dir"] == "out"))
    elif op == "window" and act in ("grow", "shrink") and here:
        order = two("size", int(act == "shrink")).replace("the window bigger a little", "the window a little bigger").replace("the window smaller a little", "the window a little smaller")
    elif op == "window" and act.startswith("nudge_") and here and (_MORE_.fullmatch(bare) and not no or _OTHER.fullmatch(bare)):
        way = act[6:]
        order = f"move the window {way if _MORE_.fullmatch(bare) else {'left': 'right', 'right': 'left', 'up': 'down', 'down': 'up'}[way]} a little"
    elif op in ("window", "open") and (m := _SIDE.fullmatch(said)) and act not in ("minimize", "restore"):
        # "right" alone is a yes, and so is "okay, right": it takes a no, a now, a side, or where to. "On top" and "to the top" may be other things
        way, side = (m["p"] or m["q"] or "").strip(), _WHERE_.get(m["w"] or m["x"], m["w"])
        led = no or whole.startswith(("now ", "and now ", "الحين ", "والحين ")) or whole.endswith((" instead", " i mean", " i meant"))
        if (led or m["h"] or way not in ("", "the")) and (led or m["h"] or m["x"] or side not in ("top", "bottom")) and (op == "window" or way not in ("", "the") and m["x"] != "نص"):
            order = f"move {a.get('app') or a.get('name') or 'the window'} to the {side}" + (" half" if side in ("top", "bottom") else "")
    elif op == "window" and act in _SIDES and _OTHER_SIDE.fullmatch(said) or op == "window" and act in ("left", "right") and re.fullmatch(r"(?:ال)?ثاني(?:ه)?", said) and no:
        order = f"move {a.get('app') or 'the window'} to the {_SIDES[act].replace('_', ' ')}" + (" half" if act in ("top", "bottom") else " corner" if "_" in act else "")
    elif op == "window" and act == "fullscreen" and here and re.fullmatch(r"exit(?: it)?|(?:get )?out of (?:it|that)|exit that|اطلعي منه(?:ا)?", said):
        order = "exit full screen"
    elif op == "window" and act == "minimize" and here and _AGAIN_IT.fullmatch(said):
        order = "restore the window"
    elif op == "tab":
        if act == "close":
            order = "reopen the last tab" if _AGAIN_IT.fullmatch(re.sub(r"\b(?:the|that) tab\b", "it", said)) else "close this tab" if _THIS_TOO.fullmatch(said) else ""
        elif _CLOSE_IT.fullmatch(said):
            order = "close this tab"
        elif act in ("next", "previous", "number", "last"):
            order = "next tab" if _NEXT_ONE.fullmatch(said) else "previous tab" if _ONE_BACK.fullmatch(said) else ""
            if not order and act in ("next", "previous") and _OTHER.fullmatch(said):
                order = "previous tab" if act == "next" else "next tab"
            if not order and act == "number" and corrects and (m := _NTH.fullmatch(said)):
                order = f"go to tab {m[1] or m[2]}" if m[2] else f"go to the {m[1]} tab"
    elif op == "media" and act in ("next", "previous") or op == "song":
        order = "previous song" if op == "media" and _ONE_BACK.fullmatch(said) else "next song" if act == "next" and re.fullmatch(r"not (?:this|that)(?: one)? either|skip (?:this|that)(?: one)? too", said) else ""
    elif op == "media" and act == "pause" and _PLAY_ON.fullmatch(said):
        order = "resume the music"
    elif op == "page" and act == "back" and re.fullmatch(r"(?:even )?further(?: back)?", said):
        order = "go back"
    elif op == "appearance" and corrects and said in ("light", "dark", "فاتح", "غامق"):
        order = {"فاتح": "light", "غامق": "dark"}.get(said, said) + " mode"
    if said in ("undo", "undo it", "take it back", "تراجعي") and op in ("window", "volume", "brightness", "appearance", "hide", "quit", "reopen") and float(ctx.get("last_age") or 0) <= 15:
        order = "undo that"                              # her last change, not the writing in the app in front
    if not order and op in ("quit", "hide") and (name := str(a.get("app") or "")) and _AGAIN_IT.fullmatch(said):
        order = "open " + name
    if order:
        got = match(order, "en", ctx)
        return [type(s)(s.op, {**s.args, "lang": "ar"}) for s in got] if got and lang == "ar" else got
    # another name in its place, or one more: "no, Discord", "and Notes too". A name that is no app here is no order.
    verb = {"open": ("open", "افتحي"), "quit": ("close", "سكري"), "hide": ("hide", "اخفي")}.get(op)
    if not verb:
        return None
    if m := _NOT_IT.match(whole):
        name = m["n"] if op == "open" and (corrects or whole.startswith("لا") and not _ALSO_A_WORD.fullmatch(m["n"]) or not re.match(r"(?:no|nope|nah|لا|لالا) (?!not|i mean|wrong|مو)", whole)) else ""            # the wrong app is gone already, and which one to close instead is asked, not guessed
    elif m := _AND_IT.match(_LEAD.sub("", whole)):
        name = (m["a"] or m["b"] or m["c"]) if m["a"] or m["b"] or m["t"] else ""
    else:
        name = ""
    if not name:
        return None
    arabic = bool(re.search(r"[\u0621-\u064a]", name))
    got = match(f"{verb[arabic]} {name}", "ar" if arabic else "en", {**ctx, "last_steps": []})
    was = a.get("name") or a.get("app")
    return got if got and len(got) == 1 and got[0].op == op and (got[0].args.get("name") or got[0].args.get("app")) not in (None, "", was) else None


_JUST_MORE = re.compile(r"(?:(?:and|just|no|a|one|some|little|bit|once) )*(?:more|another one|another|again|less)(?: please| time)*|كمان(?: (?:شوي|واحد|واحده|وحده))?|اكثر|زياده|غيره|غيرها")


def decide(text: str, lang: str, s: State, named: bool = False, over_her: bool = False, conf: float = 1.0,
           match=None) -> Decision:
    """`match` is instant.match (or None)."""
    if not s.paused:                                   # "Hi, Robert": in a film there may really be one
        text = CALLED.sub(r"\1Orbit", text)
        text = CALLED_FIRST.sub(r"\1Orbit", text)
        text = CALLED_LAST.sub(r"\1Orbit\2", text)
    words, called = core(text)
    named = named or called
    said = " ".join(words)
    raw = " ".join(_norm(text))
    text = re.sub(r"\bor bit\b", "Orbit", text, flags=re.I)
    fresh_cut = s.cut_ago < 120 and bool(s.current or s.rest)
    talking = s.speaking or s.spoke_ago < 1.5 or fresh_cut and s.cut_ago < 15

    if s.spoke_ago < s.ctx.get("last_age", 0):
        s.ctx = {**s.ctx, "told": True}                 # she has said something since the last step: "the other one" may be about that
    if QUIET_OFF.fullmatch(" ".join(w for w in raw.split() if w not in NAMES)):
        return Decision("loud")
    if named and (s.paused or s.in_call) and core(text)[1]:             # typed words count without her name
        text = spoken_to(text)
        if not text:
            return Decision("ignore", why="paused" if s.paused else "he is on a call")
        words, _ = core(text)
        said, raw = " ".join(words), " ".join(_norm(text))
    if s.paused:
        hit = next((p for p in sorted(WAKE, key=len, reverse=True) if said == p or (named and said.startswith(p + " "))), None)
        if not named and said not in WAKE:
            return Decision("ignore", why="paused")
        rest = _after(text, hit) if hit else _unnamed(text)
        return Decision("wake", rest if len(norm(rest)) >= 2 else "", ack="yes")
    if s.in_call and not named:                        # on a call too: while she talks or works, "stop" is for her
        made = (talking or s.busy) and _made_of(words, STOP, QUIET, GLUE)
        if not made or not (STOP in made or QUIET in made):
            return Decision("ignore", why="he is on a call")

    if not words:
        if named and not _made_of([w for w in raw.split() if w not in NAMES], HELLO - {"hey", "hi"}):
            return Decision("yes", ack="yes")
        if raw in HELLO or "?" in text or "؟" in text or s.asked and raw in NOD:
            return Decision("aside" if s.busy else "ask", text, note=_cut_note(s))
        return Decision("ignore", why="only a filler")

    if said in HELLO:
        return Decision("aside" if s.busy else "ask", text, note=_cut_note(s))
    # "No, stop.", "be quiet": small control phrases, in any order and number.
    said = " ".join(words)
    if said not in QUIET | STOP | HOLD | NOD and (made := _made_of(words, STOP, QUIET, HOLD, GLUE)):
        said = "stop" if STOP in made else "quiet" if QUIET in made else "wait" if HOLD in made else said
    nodding = bool(_made_of([w for w in words if not LAUGH.match(w)], NOD) or _made_of(raw.split(), NOD) or all(LAUGH.match(w) for w in words)) and not (
        s.asked and s.spoke_ago < 90)

    if s.spoke_ago < s.ctx.get("last_age", 0) and _JUST_MORE.fullmatch(said):          # more of what she told since, not of the volume before it
        s.ctx = {**s.ctx, "last_steps": []}
    # A film or song is on and she is silent: these words are for the player.
    if s.media and match and not talking and not s.busy and (said in STOP or said == "pause" or words in (["وقف"], ["وقفي"])):
        if st := match("pause the music", lang, s.ctx) or match("pause", lang, s.ctx):
            return Decision("instant", text, steps=st)
    if match and re.match(r"stop (?:the|this) (?:music|song|video|movie|film)$", said) and (st := match("pause " + said[5:], lang, s.ctx) or match("pause the music", lang, s.ctx)):
        return Decision("instant", text, steps=st)

    if what := shares(text):
        return Decision("share", what)

    if ENOUGH.match(text):      # she may think that she has stopped: the user can see whether that is true
        return Decision("hush", text) if talking and not s.busy else Decision("stop_work", ack="stopped")

    plainly = " ".join(w for w in raw.split() if w not in NAMES)
    if len(words) <= 16 and VOICE_ON.fullmatch(plainly):
        return Decision("voice", "on")
    if len(words) <= 12 and QUIET_ON.fullmatch(plainly):
        return Decision("pause")
    if s.busy and len(words) <= 8 and FASTER.fullmatch(plainly):
        return Decision("faster")
    if len(words) <= 8 and NIGHT.fullmatch(plainly):
        return Decision("night", "off" if _NIGHT_OFF.search(plainly) else "on")
    if len(words) <= 9 and (does := next((what for rx, what in BODY if rx.fullmatch(plainly)), None)):
        return Decision("body", does)
    if len(words) <= 45 and _MATES.search(plainly) and _EARS_OFF.search(plainly):
        return Decision("work", text)
    if len(words) <= 16 and JUST_WORK.fullmatch(" ".join(re.sub(r"[^\w\s']+", " ", plainly).split())):
        return Decision("work")
    if len(words) <= 9 and DEAF_WORK.fullmatch(plainly):       # talk in the room, not the task: that goes on
        return Decision("work" if s.busy else "pause", ack="" if s.busy else "ok")
    if s.busy and JUST_THE_TYPING.fullmatch(plainly):          # she is at something: it is about that, not about her voice
        return Decision("steer", text, ack="ok", note="[He wants the words he asked for typed now. Nothing about your voice.]", why="the typing")
    if s.busy and not talking and _made_of(words, PUSHES, GLUE) and any(" ".join(words[i:j]) in PUSHES for i in range(len(words)) for j in range(i + 1, len(words) + 1)):
        return Decision("ignore", why="already going on")
    if s.busy and len(words) <= 12 and NOTHING_YET.fullmatch(plainly):
        return Decision("aside", text)
    if len(words) <= 22 and TYPE_ONLY.fullmatch(plainly):
        return Decision("voice", "off")

    # One or a few words that steer the conversation itself.
    if len(words) <= 16 and OFF.fullmatch(" ".join(re.sub(r"[^\w\s']+", " ", plainly).split())):
        return Decision("off")
    if len(words) <= 14 and MUTE.fullmatch(" ".join(re.sub(r"[^\w\s']+", " ", plainly).split())):
        return Decision("voice", "off")
    if ASLEEP.fullmatch(" ".join(w for w in raw.split() if w not in NAMES)):
        return Decision("pause", ack="ok")
    if said in SLEEP and not (said == "pause" and (s.media or s.busy or talking)) or sleeps(text):
        return Decision("pause", ack="ok")
    if said in QUIET:
        if s.busy and not talking and words[0] not in ("quiet", "shh", "hush") and not {"quiet", "talking", "speaking", "تتكلمين", "كلام"} & set(words):   # she is silent, so the work is meant
            return Decision("stop_work", ack="stopped")
        return Decision("hush", text) if talking or s.busy else Decision("ignore", why="already quiet")
    if said in STOP:
        if s.busy:
            return Decision("stop_work", ack="stopped")
        if talking:
            return Decision("hush")
        return Decision("ignore", why="nothing to stop")
    if said in HOLD:
        return Decision("hush", ack="listening" if not s.speaking else "")
    if match and not s.busy and not talking and not s.asked and (st := follow(text, lang, s.ctx, match)):
        return Decision("instant", text, steps=st)
    if said in GO_ON and (fresh_cut or not s.busy and s.spoke_ago < 60):
        return Decision("resume" if fresh_cut else "ask", text)
    if said in GO_ON and s.busy:
        return Decision("ignore", why="already going on")
    if said in SKIP and (s.speaking or fresh_cut) and not (s.media and not s.speaking and not s.rest):
        return Decision("skip")
    if said in AGAIN and s.said and not nodding and (s.speaking or s.spoke_ago < 90 or fresh_cut) and not (said == "again" and s.ctx.get("last_steps")
                                                                                         and s.ctx.get("last_age", 0) < s.spoke_ago):
        return Decision("repeat")
    if nodding and said in PLAIN_YES and not over_her and not talking and not s.busy and s.spoke_ago < 25:     # to something she left open without a question mark
        return Decision("ask", text, note=MAYBE_YES)
    if nodding:                  # "mm-hm", "yeah": the user follows; she just goes on
        return Decision("ignore", why="he is only nodding along")
    if "?" not in text and "؟" not in text and set(words) <= FILLER or all(re.fullmatch(r"[uh]*m+|ا+م+|ه?م+|ا+ه+", w) for w in words) or (len(words) == 1 and len(words[0]) == 1):
        return Decision("ignore", why="only a filler")
    if conf < 0.3 and not named and not over_her and s.talked_ago > 40 and not s.asked:
        return Decision("ignore", why=f"too unsure ({conf:.2f}) and not talking to her")

    # The rest of a sentence she took for finished ("open the..." - "...second email").
    if s.ask_text and s.ask_gap < 1.6 and not s.answered and not s.acting and not TURNS.match(text) and not (
            match and not HANGING.search(s.ask_text) and match(text, lang, s.ctx)):
        both = f"{s.ask_text.rstrip(' .,،…')} {text}"
        steps = match(both, lang, s.ctx) if match and not s.busy else None
        return Decision("instant", both, steps=steps) if steps else Decision("extend", both)

    if s.busy and KIND.match(text):
        return Decision("aside", text)
    if s.busy and KEEP.match(text):
        return Decision("steer", text, ack="ok", note="[He says this about the running task. Take it into account and go on.]")
    if match and (s.busy or CANCELS.match(text)) and TURNS.match(text) and not PRONOUN.search(text) and (st := match(text, lang, s.ctx)):
        return Decision("instant", text, steps=st)         # "stop the music" is about the music
    if s.busy and said in WRONG:
        return Decision("redirect", text, ack="ok", note="[That was wrong for him. Stop, and fix it; ask in a few words only if you can't tell what he meant.]")

    turned = None if AR_DONT.search(text) else TURNS.match(text)          # "لا تفتحين الواتساب": that no belongs to the verb. Cut off, it would open WhatsApp
    rest = text[turned.end():].strip() if turned else text
    if turned and s.busy and (QUESTION.search(rest) and not REQUEST.match(rest) or SMALL.match(rest)
                              or SOFT.match(text) and _norm(text)[0] == "خلاص" and not tasky(rest)):
        return Decision("aside", rest if len(norm(rest)) >= 2 else text)
    if turned and s.busy and norm(rest):
        note = "[He changed his mind while you were working. Drop what he no longer wants and do this instead.]"
        steps = match(rest, lang, s.ctx) if match and not PRONOUN.search(rest) else None
        return Decision("redirect", rest if steps else text, ack="ok", note=note, steps=steps)
    if s.busy and DONT.match(text):
        return Decision("redirect", text, ack="ok", note="[He tells you what NOT to do in the running task. Stop that part, keep the rest.]")
    if s.busy and re.match(r"^\W*(?:not|مو|مب)\s", text, re.I):
        return Decision("redirect", text, ack="ok", note="[He corrects the running task. Do it the way he says now.]")

    if match and not HANGING.search(text) and not AR_DONT.search(text) and not (s.asked and answers(text, s.said)):
        body = rest if turned and len(norm(rest)) >= 2 else text
        its = s.busy and (s.acting or tasky(s.ask_text)) and PRONOUN.search(body)       # "make it full screen" belongs to what she is opening
        if not its or OWN_IT.search(body) or THIS_WINDOW.search(body):
            steps = match(body, lang, s.ctx) or (match(text, lang, s.ctx) if turned and not s.busy else None)
            if steps and (not its or THIS_WINDOW.search(body) or all(getattr(x, "op", "") in ("volume", "brightness", "tell") for x in steps)):
                return Decision("instant", body, steps=steps)

    if s.busy:
        body = ADDS.sub("", text).strip()
        chat = (QUESTION.search(body) and not REQUEST.match(text)) or SMALL.match(body)
        # A piece that is neither a question nor small talk ("for two people", "business class") is about the task.
        if (REQUEST.match(text) and tasky(text)) or not chat:
            return Decision("steer", text, ack="ok", note="[He added this while you were working. Finish both; no need to repeat yourself.]")
        return Decision("aside", text)
    return Decision("ask", text, ack="on_it" if tasky(text) and not QUESTION.search(text) else "", note=_cut_note(s))


_ABOUT_HER = _set("is", "isn't", "was", "wasn't", "does", "doesn't", "did", "didn't", "has", "had", "will", "won't", "would", "can't", "keeps", "still", "almost")
_BEFORE_NAME = POLITE | HELLO | _set("no", "yes", "yeah", "wait", "listen", "and", "but", "لا", "ايه", "اسمعي", "لحظه")


def spoken_to(text: str) -> str:
    """While she is to be quiet, or he is on a call: is she spoken to, or only spoken about? "The orbit thing is nearly done" is about her.
    What she was called with, without the talk before it; "" when nobody called her."""
    parts = [p for p in re.split(r"(?<=[.!?؟…])\s+", re.sub(r"\bor bit\b", "orbit", text, flags=re.I)) if re.search(r"\w", p)]
    for i, p in enumerate(parts):
        w = p.split()
        flat = [" ".join(_norm(x)) for x in w]
        at = next((k for k, x in enumerate(flat) if x in NAMES or len(x) > 3 and like(x, "orbit")), None)
        if at is None:
            continue
        comma = at > 0 and w[at - 1][-1:] in ",،"
        first = all(x in _BEFORE_NAME or not x for x in flat[:at])
        if first and (at + 1 == len(w) or flat[at + 1] not in _ABOUT_HER or w[at][-1:] in ",،" or p.rstrip()[-1:] in "?؟") \
                or comma and (at + 1 == len(w) or w[at][-1:] in ",،") \
                or at + 1 == len(w) and len(w) <= 7 and (_BEGINS.match(p) or {"you", "your"} & set(flat) or any(" ".join(flat[:at]).endswith(x) for x in WAKE)):
            return " ".join(parts[i:])
    return ""


def _cut_note(s: State) -> str:
    if s.cut_ago < 90 and (s.current or s.rest):
        return (f"[He cut you off. He heard: “{(s.said + ' ' + s.current).strip()[-240:]}”. He did not hear: “{s.rest[:240]}”. "
                "Answer what he says now; don't start over or repeat yourself.]")
    return ""


def _unnamed(text: str) -> str:
    out = [w for w in text.split() if not any(x in NAMES or (len(x) > 3 and like(x, "orbit")) for x in norm(w))]
    while out and (not norm(out[0]) or norm(out[0])[0] in POLITE):
        out = out[1:]
    return " ".join(out).strip(" ,.،")


def _after(text: str, phrase: str) -> str:
    """What follows a wake phrase: "wake up, open Safari" -> "open Safari"."""
    left = _unnamed(text).split()
    return " ".join(left[len(phrase.split()):]).strip(" ,.،")
