"""Orders that are carried out even while her hands are busy: a move of her own hands, wiping her drawing off the screen, her voice on or off.
Without this, "wave goodbye" waits until she has finished painting."""
from __future__ import annotations

import re

_SO = r"(?:(?:ok|okay|alright|so|and|then|now|please|orbit|hey|just|go ahead|can you|could you|will you|i want you to|i need you to|you can|use your hands?(?: and| to)?|with your hands?|anytime|yes|yeah) )*"
_END = r"(?: (?:now|please|for me|again|okay|do it|go|once more|one more time|right now))*"
_WHO = r"(?: (?:hi|hello|hey|bye|bye bye|goodbye|your hands?))?(?: (?:to|at|for) (?:(?:my|the|our) )?\w+(?: and \w+)?)?"
_MOVES = [("wave", rf"(?:wave|say (?:hi|hello|bye|goodbye) with your hands?){_WHO}"), ("dance", rf"(?:dance|do a dance|show (?:us|me|them) a dance){_WHO}"),
          ("clap", rf"(?:clap|clap your hands|applaud){_WHO}"), ("thumbs_up", r"(?:thumbs up|(?:give|show) (?:us|me|them|\w+) (?:a )?thumbs up)"),
          ("stretch", r"stretch(?: your (?:arms?|hands?))?(?: so (?:hard|much|far))?"), ("love", r"(?:make|do|show (?:us|me|them)) (?:a |your )?heart(?: with your (?:hands?|arms?))?")]
_AR = r"(?:(?:طيب|اوكي|يلا|الحين|اوربت|أوربت|ممكن|و|ابيك|ابغاك|تقدرين) )*"
_MOVES_AR = [("wave", r"(?:لوحي|لوحيلها|لوحي لها|سلمي بيدك|لوحي بيدك)(?: (?:ل|على |حق )?\w+)?"), ("dance", r"(?:ارقصي|ارقصيلنا|ارقصي لنا)"), ("clap", r"(?:صفقي|صفقي لها|صفقي لنا)")]
MOVES = [(k, re.compile(_SO + p + _END)) for k, p in _MOVES] + [(k, re.compile(_AR + p + r"(?: الحين| يلا| مرة ثانية)*")) for k, p in _MOVES_AR]
_IT = r"(?:it all|all of it|it|that|this|everything|all|them all|them|(?:the|your|this|that|these|those|all(?: of)?(?: the| your)?) (?:drawings?|paintings?|strokes?|marks?|sketch|doodles?|rose|flower|art|picture)s?)"
WIPE = re.compile(_SO + rf"(?:(?:remove|clear|erase|delete|wipe|clean|take|get rid of) {_IT}(?: off| away| down)?|(?:wipe|clean|clear) (?:off )?(?:the|my) screen)(?: (?:from|off) (?:the|my) screen)?" + _END
                  + "|" + _AR + r"(?:امسحي|امسح|شيلي|شيل|نظفي|احذفي)(?: (?:الرسمة|الرسمه|الرسم|كل شي|كله|كلها|الشاشة|اللي رسمتيه))(?: كلها| كله)?(?: من الشاشة)?(?: الحين)?")


VOICE_ON = re.compile(_SO + r"(?:use your voice|(?:talk|speak)(?: to (?:me|us))? (?:again|out loud|aloud|with your voice)|(?:you can |now )?(?:talk|speak) now|turn (?:on your voice|your voice on)|voice on|unmute(?: yourself)?|(?:come )?back to voice)" + _END
                      + "|" + _AR + r"(?:اشتغلي|تكلمي|احكي|ردي|شغلي) ?(?:ب)?(?:صوتك|صوت)(?: الحين| يلا)?")
VOICE_OFF = re.compile(_SO + r"(?:(?:you )?(?:just|only) (?:actually )?type(?: only)?(?: (?:you )?(?:dont|do not) (?:speak|talk))?|type only|text only|(?:dont|do not) (?:speak|talk) just type|voice off|turn (?:off your voice|your voice off)|mute your voice|no voice just text)" + _END
                       + "|" + _AR + r"(?:اكتبي بس(?: لا تتكلمين)?|بس اكتبي(?: لا تتكلمين)?|بدون صوت)")


def voice(text: str) -> bool | None:
    """True: her voice on. False: only writing. None: the sentence is about something else."""
    t = _plain(text)
    return True if VOICE_ON.fullmatch(t) else False if VOICE_OFF.fullmatch(t) else None


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower().replace("\u2019", "'").replace("'", "")).split())


def move(text: str) -> str:
    t = _plain(text)
    return next((k for k, p in MOVES if p.fullmatch(t)), "")


def wipe(text: str) -> bool:
    """Only means something while a drawing of hers is on the screen; the caller checks that."""
    return bool(WIPE.fullmatch(_plain(text)))
