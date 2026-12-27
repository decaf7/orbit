"""Her spare mind: what she can still say when Claude isn't there, because nobody signed in, or because the internet is gone.

First come her own ready words for what people say most: their name, a greeting, thanks, who she is (English and Arabic, on every Mac). For other talk in
English she asks Apple's own small language model, where the Mac has it (macOS 26 with Apple Intelligence on). It runs on the Mac, costs nothing, and has no
tools. It may only talk: whatever needs his screen, his files, the web or her hands is Claude's, and she says so instead of making something up."""
from __future__ import annotations

import json
import random
import re
import subprocess
import threading
import time
from pathlib import Path

import options

HELPER = Path(__file__).with_name("native") / "orbit-chat"
WAIT = 7.0               # seconds for an answer; the first one after a while takes longest
WORDS = 40
ABOUT = ("You are Orbit, a cheerful voice assistant who lives on this Mac. Meshal made you. You are an AI and say so when asked. You are talking out loud with your friend{who}. "
         "Reply to exactly what they say, in one or two short everyday sentences. If they ask for a joke, an idea, a recipe, a sum or a fact, give it right away. If they are sad, be kind.")

# Never the small model's business, however it sorts the sentence: what changes from day to day, what is his, and work.
NOT_TALK = re.compile(
    r"(?i)\b(?:my|the|this|that|these|any|new|unread) (?:\w+ )?(?:screen|page|file|folder|e?mails?|messages?|chats?|calendar|notes?|photos?|code|project|document|pdf|app|website|site|tab|window|text|downloads?|reminders?|meetings?|schedule)\b|"
    r"\b(?:weather|forecast|temperature|news|headlines|price|stock|bitcoin|score|traffic|exchange rate|latest|yesterday|tomorrow|today'?s|right now|currently|open now|near me|this week|who won|online)\b|"
    r"\b(?:remember|remind|write|send|book|order|buy|fix|install|download|search|google|look up|translate|summari[sz]e|email|call|text|post|delete|create|build|turn (?:on|off))\b|"
    r"\b(?:do|finish|handle) (?:it|this|that|these|those)\b|\b(?:what|who) (?:did|does|do) \w+ (?:send|say|want|write)\b")

# Plain talk and lasting facts, even when the model sorts them under work or looking up.
SURELY = re.compile(r"(?i)^(?:i'?m|i am|i feel|i got|i miss|i had|i want to learn)\b|\b(?:an? |some )?(?:\w+ )?ideas?\b|^(?:what(?:'s| is)|and) (?:the capital of|\d)|^who (?:was|were|invented|discovered|wrote|painted)\b|"
                    r"^how (?:many|long|far|tall|big|old|deep) .*\b(?:year|month|week|day|hour|minute|leap|earth|moon|sun|world|planets?|continents?|meters?|miles?|kilometers?|feet|inch(?:es)?)\b")

JOKES = {"en": ("Why did the computer go to the doctor? It caught a virus.", "I told my Mac I needed a break. Now it won't stop showing me beaches.",
                "Why was the math book sad? It had too many problems.", "What do you call a fish without eyes? A fsh."),
         "ar": ("واحد قال للدكتور: كل ما أشرب شاي توجعني عيني. قال له: شيل الملعقة من الكوب.", "المدرس قال: ليش متأخر؟ قال: مكتوب برا «مدرسة، خفف السرعة».",
                "واحد اشترى ساعة ما تدخلها الموية. فتحها يشوف، لقى فيها موية ما تطلع.")}
WHO = {"en": "I'm Orbit. I live on this Mac, and I'm here to help you with it.", "ar": "أنا أوربت، عايشة في هالماك وموجودة أساعدك فيه."}
MADE = {"en": "Meshal made me.", "ar": "مشعل هو اللي سواني."}
YOU_MADE = {"en": "You did. You're Meshal, you made me.", "ar": "أنت سويتني، أنت مشعل."}         # to the one who did (options.is_maker)
NOT_YOU = {"en": "No, Meshal made me. But I'm yours to work with.", "ar": "لا، مشعل هو اللي سواني، بس أنا هنا أساعدك."}
AI = {"en": "I'm an AI, yes. A friendly one, on your Mac.", "ar": "إيه، أنا ذكاء اصطناعي، بس لطيفة."}
CAN = {"en": "I can open and close your apps, play music, move windows, change the sound and the brightness, and chat a bit. With a Claude account I also write, read your screen and work on websites for you.",
       "ar": "أفتح التطبيقات وأسكرها، وأشغل الأغاني، وأحرك النوافذ، وأضبط الصوت والسطوع. ومع حساب كلود أكتب لك، وأقرأ شاشتك، وأشتغل على المواقع."}

_HI = r"(?:hi+|hey+|hello+|yo|hiya|good (?:morning|afternoon|evening)|هلا(?: والله| وغلا)?|مرحبا|اهلا|أهلا|هاي|صباح الخير|مساء الخير|السلام عليكم(?: ورحمة الله(?: وبركاته)?)?)"
_YOU = r"(?:[\s,،.!]+(?:there|orbit|again|اوربت|أوربت|يا أوربت|يا اوربت))?"
SMALL = (           # (what he says, all of it; what she says in English, in Arabic). The first that fits.
    (r"السلام عليكم.*", None, ("وعليكم السلام، هلا فيك.",)),
    (r"good morning|صباح الخير|صباح النور", ("Good morning! What are we doing first?",), ("صباح النور! وش نبدأ فيه؟",)),
    (r"good (?:afternoon|evening)|مساء الخير|مساء النور", ("Good evening! What can I do for you?",), ("مساء النور! وش تحتاج؟",)),
    (r"(?:good ?night|sleep well|تصبحين على خير|تصبح على خير)", ("Good night. Sleep well.",), ("وأنت من أهل الخير.",)),
    (_HI, ("Hey! What can I do for you?", "Hi! Good to hear you."), ("هلا! وش تحتاج؟", "هلا والله!")),
    (r"(?:how are you|how(?:'s| is) it going|how(?:'re| are) you doing|what'?s up|how do you feel)(?: (?:today|doing|orbit))?|(?:كيف حالك|كيفك|شلونك|وش أخبارك|وش اخبارك|كيف الحال|أخبارك|اخبارك)(?: اليوم)?",
     ("I'm good, thanks! How about you?", "Really good. And you?"), ("بخير الحمد لله، وأنت؟", "تمام الحمد لله! وأنت كيفك؟")),
    (r"(?:thanks?(?: you)?|thank you|thx)(?: (?:so|very) much| a lot)?|you'?re the best|شكرا|شكراً|مشكورة|يعطيك العافية|تسلمين|الله يعافيك", ("You're welcome!", "Any time."), ("العفو!", "ولو، حاضرة.")),
    (r"(?:good)?bye(?: bye)?|see you(?: later)?|talk to you later|مع السلامة|باي|اشوفك بعدين|أشوفك بعدين", ("See you!",), ("مع السلامة!",)),
    (r"(?:who|what) are you|what(?:'s| is) your name|introduce yourself|(?:مين|من|وش) (?:أنت|انت|انتي|أنتي)|(?:وش|شنو) اسمك|عرفيني (?:بنفسك|على نفسك)", (WHO["en"],), (WHO["ar"],)),
    (r"(?:did|have) i (?:make|made|build|built|create|created) you|(?:أنا|انا) (?:اللي )?سويتك", (NOT_YOU["en"],), (NOT_YOU["ar"],)),
    (r"(?:do you know )?who (?:made|built|created) you|who(?:'s| is) (?:your (?:maker|creator)|meshal)|(?:مين|من) مشعل|(?:مين|من) (?:سواك|صنعك|برمجك|اللي سواك)", (MADE["en"],), (MADE["ar"],)),
    (r"are you (?:an? )?(?:robot|ai|real|human|person)|(?:أنت|انت|انتي) (?:روبوت|حقيقية|انسانة|إنسانة|ذكاء اصطناعي)", (AI["en"],), (AI["ar"],)),
    (r"what can you do(?: for me)?|help(?: me)?|what do you do|how can you help(?: me)?|(?:وش|ايش|شنو) (?:تقدرين|تعرفين) (?:تسوين|تسوي)(?: لي)?|ساعديني", (CAN["en"],), (CAN["ar"],)),
    (r"(?:tell me|say|give me)?\s*(?:a|another|one more) joke(?: please)?|make me laugh|(?:قولي|عطيني|قولي لي|عطني)?\s*نكت[ةه](?: ثانية)?|ضحكيني", JOKES["en"], JOKES["ar"]),
    (r"i love you|i like you|أحبك|احبك", ("Aww. I like you too.",), ("يا بعدي، وأنا بعد.",)),
    (r"(?:i'?m|i am|i feel)(?: (?:so|very|really|a bit|a little))? (?:sad|down|upset|lonely)(?: today)?|(?:أنا|انا) (?:زعلان[ةه]?|حزين[ةه]?|متضايق[ةه]?|ضايق[ةه]?)(?: اليوم)?",
     ("I'm sorry to hear that. I'm here. Want some music, or a joke?",), ("سلامة قلبك. أنا هنا. تبي أشغل لك شي، ولا أقول لك نكتة؟",)),
    (r"(?:i'?m|i am) (?:so )?bored|(?:أنا|انا)?\s*(?:طفشان[ةه]?|زهقان[ةه]?|مليت)", ("Then let's do something. A song, or a joke?",), ("يلا نسوي شي. أغنية ولا نكتة؟",)),
    (r"(?:(?:i'?m|i am) )?(?:good|fine|great|okay|not bad|all good|doing (?:good|well|great))(?:,? (?:thanks|thank you|and you|how about you|what about you))*|(?:الحمد ?لله|بخير|طيب|تمام|زين|كويس)(?:[ ,،]+(?:الحمد ?لله|بخير|طيب|طيبة|تمام|زين|وانت|وأنت|وانتي|وأنتي|كيفك))*",
     ("Good to hear! What are we doing?", "Nice. I'm all yours."), ("دوم يا رب! وش نسوي؟", "الحمد لله. آمرني.")),
    (r"what are you (?:doing|up to)(?: (?:now|today))?|(?:ش|شو |وش |ايش )(?:مسوي[ةه]?|تسوي|تسوين|قاعد[ةه] تسوين)(?: (?:الحين|اليوم))?", ("Waiting for you. What do you need?", "Just hanging around on your Mac."), ("جالسة أنتظرك، وش تحتاج؟", "ولا شي، معك. آمرني.")),
    (r"(?:are you (?:there|here|awake|listening)|can you hear me|do you hear me|where are you)(?: orbit)?|(?:انتي|أنتي|انت) (?:هنا|معي)|تسمعيني|تسمعني|وينك", ("I'm here. I hear you.",), ("معك، أسمعك.",)),
    (r"(?:can|do) you (?:speak|talk|know|understand) (?:arabic|english)|(?:تتكلمين|تعرفين|تقدرين تتكلمين) (?:عربي|انجليزي|إنجليزي)", ("I do, both Arabic and English. Just say: speak Arabic.",), ("إيه، عربي وإنجليزي. قل لي: تكلمي إنجليزي.",)),
    (r"(?:talk|speak) to me|say something|tell me something|سولفي(?: علي| معي)?|كلميني|قولي شي", ("Sure. How's your day going?", "Okay! What's on your mind?"), ("يلا. كيف يومك؟", "أبشر، وش في بالك؟")),
    (r"tell me (?:something )?about (?:you|yourself)", (WHO["en"] + " " + MADE["en"],), (WHO["ar"] + " " + MADE["ar"],)),
    (r"(?:good job|well done|nice(?: one| job)?|awesome|amazing|perfect|cool|wow)|كفو|ممتاز[ةه]?|حلو|رهيب[ةه]?|احسنتي|أحسنتي|ما قصرتي", ("Thank you!", "Happy to help."), ("تسلم!", "من ذوقك.")),
    (r"(?:i'?m )?sorry|my bad|آسف|اسف|معليش", ("No worries.",), ("ولا يهمك.",)),
    (r"(?:i'?m|i am) (?:so |very |really )?(?:tired|sleepy|exhausted)|(?:أنا |انا )?(?:تعبان[ةه]?|نعسان[ةه]?|مرهق[ةه]?)(?: اليوم)?", ("Then take a break. Want some calm music?",), ("ارتاح شوي. تبي أشغل لك شي هادي؟",)),
    (r"(?:i'?m|i am) (?:so |very |really )?(?:happy|excited)|(?:أنا |انا )?(?:مبسوط[ةه]?|فرحان[ةه]?)(?: اليوم)?", ("I love that! What happened?",), ("دوم الفرح! وش صار؟",)),
)
SMALL = tuple((re.compile(rf"(?i)(?:{rx})"), en, ar) for rx, en, ar in SMALL)
LEAD = re.compile(rf"(?i)^{_HI}{_YOU}[\s,،.!]+(?=\S)")
CALL = re.compile(r"(?i)^\W*(?:(?:hey|ok|okay|يا)\s+)?(?:orbit|[أا]وربت)[\s,،.!]+(?=\S)|[\s,،]+(?:orbit|[أا]وربت)\W*$")
MET = {"en": ("Nice to meet you, {}!", "Hi {}, good to meet you!"), "ar": ("تشرفت فيك يا {}!", "هلا {}، تشرفت!")}
NEXT = {"en": " Try me: say “open Safari” or “play some music”.", "ar": " قل مثلا «افتحي سفاري» أو «شغلي أغنية»."}
IM = re.compile(r"(?:^|[,.!]\s*)(?:I'?m|I am|It'?s|This is|They call me)\s+(?P<en>[A-Z][\w'\u2019-]+(?: [A-Z][\w'\u2019-]+)?)(?=\s*(?:[,.!]|$|and\b|nice\b))|^(?:أنا|انا|معك)\s+(?P<ar>[\u0621-\u064a]{2,})\s*[.!]?$")
ONLY = re.compile(r"^(?P<en>[A-Z][\w'\u2019-]+(?: [A-Z][\w'\u2019-]+)?)\s*[.!]?$|^(?P<ar>[\u0621-\u064a]{2,}(?: [\u0621-\u064a]{2,})?)\s*[.!]?$")
NOBODY = set("""orbit hello hi hey yes no okay ok thanks thank good great nothing nobody none later stop wait what why who how sorry never fine well sure please maybe siri claude mac here back home ready done
sad tired bored happy hungry sick busy lost late
نعم لا ايه إيه اي طيب هلا مرحبا شكرا بعدين ليش وش مين ما مو تمام اوكي أوكي هنا جاهز جاهزة تعبان تعبانة زعلان زعلانة طفشان طفشانة جوعان جوعانة مشغول مشغولة خلاص بس انت أنت كيف وين متى كم انتظر انتظري وقف وقفي""".split())


def _clean(text: str) -> str:
    return CALL.sub("", " ".join(text.split())).strip(" ,،.!?؟")


def name_said(text: str, meeting: bool) -> str:
    """The name in "my name is …" and "I'm Sara"; just after she asked for it, also a name on its own."""
    if name := options.name_in(text):
        return name
    said = CALL.sub("", " ".join(text.split())).strip()
    m = IM.search(said) or (ONLY.match(LEAD.sub("", said)) if meeting else None)
    name = (m["en"] or m["ar"] or "") if m else ""
    return "" if not name or any(w.lower() in NOBODY for w in name.split()) else name


def small(text: str, lang: str, meeting: bool = False) -> str:
    """Her own ready words for it, or "". A new person's name is saved here; the name she already works with changes only on "call me …"."""
    if name := name_said(text, meeting):
        known = options.owner()
        if not known or re.search(r"(?i)\bcall me\b|(?:^|\s)(?:نادني|ناديني|سمني|سميني)\s", text):
            options.save_person(name)
        return random.choice(MET[lang]).format(name) + (NEXT[lang] if not known else "")
    said = _clean(text)
    for part in (said, _clean(LEAD.sub("", said))):          # "Hi Orbit, how are you?": what comes after the greeting is what he asks
        for rx, en, ar in SMALL:
            if rx.fullmatch(part):
                if en and en[0] in (MADE["en"], NOT_YOU["en"]) and options.is_maker():
                    return YOU_MADE["ar" if lang == "ar" else "en"]
                return random.choice((ar if lang == "ar" else en) or ar or en)
    return ""


class Spare:
    """ask() never blocks and never raises; its answer comes through `told`: the words, or "" when it is nothing for the small model."""

    def __init__(self, log=print, cmd: list[str] | None = None) -> None:
        self.log, self.cmd = log, cmd or [str(HELPER)]
        self.p: subprocess.Popen | None = None
        self.lock, self.n, self.off = threading.Lock(), 0, "" if cmd or HELPER.exists() else "not built here"
        self.small = small

    def talks(self, text: str, lang: str) -> bool:
        """Is this for the small model at all? It speaks no good Arabic, and it never gets work, or a question about today or about his things."""
        from dialogue import tasky
        return not self.off and lang == "en" and not re.search(r"[\u0621-\u064a]", text) and len(text.split()) <= WORDS and not NOT_TALK.search(text) and not tasky(text)

    def ask(self, text: str, told) -> None:
        threading.Thread(target=lambda: told(self._answer(text)), daemon=True, name="spare").start()

    def warm(self) -> None:
        with self.lock:
            self._up()

    def _up(self) -> bool:
        if self.off:
            return False
        if self.p and self.p.poll() is None:
            return True
        try:
            self.p = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
            first = json.loads(self._line(20) or "{}")
        except (OSError, ValueError) as e:
            first = {"why": type(e).__name__}
        if not first.get("ready"):
            self.off = str(first.get("why") or "no answer")      # Apple Intelligence is off or not on this Mac: her own words are left
            self.log(f"[spare mind] only her own words: {self.off}")
            self.stop()
            return False
        return True

    def _line(self, wait: float) -> str:
        """One line of the helper, or "" when it takes too long: then it is ended, so that a late answer is never taken for the next one."""
        p = self.p
        stuck = threading.Timer(wait, p.kill)
        stuck.start()
        try:
            return p.stdout.readline()
        finally:
            stuck.cancel()

    def _answer(self, text: str) -> str:
        with self.lock:
            try:
                if not self._up():
                    return ""
                self.n += 1
                t, who = time.monotonic(), options.owner()
                self.p.stdin.write(json.dumps({"id": self.n, "text": text, "about": ABOUT.format(who=f" {who}" if who else "") + (" Your friend is Meshal, the one who made you." if options.is_maker() else "")}, ensure_ascii=False) + "\n")
                self.p.stdin.flush()
                d = json.loads(self._line(WAIT) or "{}")
                self.log(f"[spare mind] {d.get('sort') or d.get('error') or 'no answer'} in {time.monotonic() - t:.1f} s")
                talk = d.get("talk") or d.get("text") and SURELY.search(_clean(text))
                return re.sub(r"\s*[\u2014\u2013]\s*", ", ", " ".join(str(d.get("text") or "").split())) if d.get("id") == self.n and talk else ""
            except (OSError, ValueError) as e:
                self.log(f"[spare mind] {type(e).__name__}: {e}")
                return ""

    def stop(self) -> None:
        p, self.p = self.p, None
        if p and p.poll() is None:
            p.kill()
