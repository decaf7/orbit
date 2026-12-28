"""Did the user ask for this, or did a text on a page? Claude reads both alike; here only what the user said or typed counts.

The app keeps the last sentences in memory anyway (mind.talk). The tools ask it through the socket of jobs.py and get back one word: yes, no or unknown.
The sentences themselves never leave the app, and nothing is written down for this.
"""
from __future__ import annotations

import json
import os
import re
import socket
from urllib.parse import unquote

BACK = 8                # so many exchanges back something still counts as asked for
YES = re.compile(r"(?:yes|yeah|yep|yup|sure|ok|okay|please|go|do|send|correct|right|perfect|good|great|fine|exactly|absolutely|نعم|ايه|اي|ايوه|تمام|طيب|يلا|اكيد|ارسل|ارسلي|زين|حلو|صح|سوي|سويه|سويها)\b")
# Words that ask for a kind of thing, in memory.fold's spelling. "tell me", "answer me", "my messages", "what does it say" are no order to write to somebody.
_NOUN = r"(?<!\bmy )(?<!\bthe )(?<!\bthis )(?<!\bthat )(?<!\ban )(?<!\ba )(?<!\bnew )(?<!\blast )(?<!\bhis )(?<!\bher )(?<!\bany )(?<!\bunread )(?<!\bthese )(?<!\bin )(?<!\bby )(?<!\bfirst )(?<!\blatest )(?<!\bnext )(?<!\blook )(?<!\bno )(?<!\bof )(?<!\bfrom )"
_ASKS = re.compile(r"\b(?:did|does|has|have|had) (?:\w+ ){1,2}?(?:sen[dt]|wr[io]te|written|say|said|tell|told|ask|answer|reply|respond|post|text|message|forward|share|comment)\w*\b|\bhow (?:do|does|can|could|would|to)\b.*")      # "what did Ali send": a wish to know, not to write
_ME = r"(?! (?:me|us|if|what|how|when|where|why|who|which|down|about|a summary|in|on|at|here|there|a note|a list|code|it down|this down|that down)\b)"
CUES = {
    "send": re.compile(rf"\b(?:send|resend|respond|tweet|publish|congratulate|apologi[sz]e|thank|invite|notify|inform|warn|rsvp|let \w+(?: \w+)? know|get back to){_ME}\b|\b(?:tell|ask|answer|write|remind){_ME} \w+|"
                       rf"^(?:please |just |ok |and )*(?:reply|forward)\b|{_NOUN}\b(?:reply|forward|text|message|e?mail|dm|ping|post|comment|share|submit)\b(?! (?:me|us|says?|from|is|was|above|below|here|to me|of|about|sounds?|notifications?|previews?|settings|app|list|box|field|window|section)\b)(?= \w)|\bwrite (?:back|to)\b|\bpost (?:it|this|that)\b|\bsubmit (?:it|this|the)\b|\bsay (?:hi|hey|hello|yes|no|thanks|thank|happy|sorry|that|i|i'm|we|good|to)\b|\bwish \w+|"
                       r"(?:^|\s)(?:و|ف)?(?:ارسل\w*|ترسل\w*|رسل\w*|راسل\w*|طرش\w*|دز\w*|رد|ردي|رديله|ردي\w*|جاوب\w*|قوليل(?:ه|ها|هم)|قولي? ل\w+|قل ل\w+|قله|قلها|قلهم|كلمي\w*|كلم\w*|خبري?\w*|بلغ\w*|علمي(?:ه|ها|هم)|اسالي\w*|اكتبي? ل\w+|اكتبي?له\w*|انشر\w*|شارك\w*|حولي?\w*|بارك\w*|هني\w*|اشكر\w*|اعتذر\w*|وصل\w* ل\w+|ذكري(?:ه|ها|هم))(?=\s|$)"),
    "save": re.compile(r"\b(?:remember|save|note|memori[sz]e|don't forget|do not forget|never forget|keep in mind|bear in mind|for next time|write (?:it|this|that) down|learn|keep (?:it|this|that) in|so you know|from now on|know that)\b|"
                       r"(?:^|\s)و?(?:احفظ\w*|تحفظ\w*|تذكر\w*|تذكري\w*|سجل\w*|لا تنسي\w*|لا تنس\w*|دوني\w*|اعرفي|خليه? (?:ببالك|في بالك)|حط\w* في بالك)(?=\s|$)"),
    "drop": re.compile(r"\b(?:forget|remove|delete|drop|erase|wipe|clear|cancel|undo|take (?:it|that|this) (?:back|out|off)|get rid|no longer|not any ?more|any ?more|stop|wrong|not true|isn't true|never said|don't (?:want|need)|do not (?:want|need)|instead|change)\b|"
                       r"(?:^|\s)(?:و|ف)?(?:انس\w*|تنسي\w*|احذف\w*|حذف\w*|امسح\w*|مسح\w*|شيل\w*|الغ\w*|بطلي?|وقفي?|خلاص|غلط|مو صح|مو صحيح|ما عاد|ما ابي\w*|ما ابغي\w*|غيري?\w*|بدل\w*)(?=\s|$)"),
    # Something of his goes away and doesn't come back: "delete this chat", "clean up my library", "close it without saving".
    "lose": re.compile(r"\b(?:delet|remov|eras|clear|wip|discard|dump|trash|uninstall|unfriend|unfollow|unsubscrib|block|reset|revert|clean|empt)(?:e|es|ed|ing|y|ies|ting)?\b|\bget(?:ting)? rid\b|\bthrow (?:\w+ ){0,3}(?:away|out)\b|\bstart (?:over|fresh|from scratch)\b|\bforget (?:this|that|the|my) (?:\w+ )?(?:device|network|wi ?fi)\b|"
                       r"\b(?:leave|leaving|quit|exit) (?:\w+ ){0,4}(?:group|server|chat|channel|community|team)\b|\b(?:sign|log)(?:ging|ing)? (?:me |us |it )?out\b|\blog ?out\b|\bwithout saving\b|\b(?:don't|do not) save\b|\bno need to save\b|"
                       r"(?:^|\s)(?:و|ف)?(?:احذف\w*|حذف\w*|تحذف\w*|امسح\w*|مسح\w*|تمسح\w*|شيل\w*|تشيل\w*|فضي\w*|نظف\w*|تنظف\w*|ارم\w*|صفري?\w*|الغي? متابع\w*|احظر\w*|حظر\w*|بلوك\w*|(?:اطلع|اطلعي|غادر|غادري) من|سجلي? خروج\w*|بدون حفظ|لا تحفظ\w*)(?=\s|$)"),
    "shortcut": re.compile(r"\bshort ?cuts?\b|اختصار\w*|شورت ?كت"),
    "secret": re.compile(r"\b(?:pass ?(?:word|code|phrase)|pin|otp|code|iban|account|card|key|token|id|iqama|passport|number|login)s?\b|كلم[هة] (?:ال)?(?:سر|مرور)|باسو?رد|رقم|رمز|كود|ايبان|حساب|بطاق|جواز|اقام|هوي"),
}

# "don't delete anything" and "how do I clear it" ask for no loss. "Don't save" does, so it isn't in here.
_KEEPS = re.compile(r"\b(?:don't|do not|never|not|without|no) (?:\w+ )?(?:delet|remov|eras|clear|wip|discard|trash|uninstall|block|reset|revert|clean|empt|leav|sign|log)\w*|\b(?:how|why|when|who|did|does|has|have|had|was|were|will|would|if)\b.*|(?:^|\s)(?:لا|ما|بدون) (?:ت|ي|ا)?(?:حذف|مسح|شيل|فضي|نظف|رمي?|حظر)\w*|(?:^|\s)(?:كيف|ليش|متي|مين|هل|لو|اذا)\s.*")

# A sentence that only wants to know or see something. People ask for a message or tell a fact in a thousand ways, so what isn't surely one of these is let through: a
# question about something the user did ask for is worse than two seconds in which they can say stop.
ONLY_LOOKS = re.compile(r"(?:(?:hey|ok|okay|please|now|and|orbit|so|can you|could you|would you|يا|اوربت|لو سمحت\w*|ممكن|طيب|الحين)[ ,]+)*"
                        r"(?:(?:what|what's|who|who's|whose|when|where|where's|why|how|how's|which|is there|are there|any|does|did|read|summari[sz]e|sum up|translate|explain|describe|check(?! in\b)|look(?: at| up| for)?|show me|open|find|search|scroll|go to|tell me|write me|give me (?:a|the) (?:summary|gist))\b"
                        r"|(?:وش|ايش|شنو|مين|متي|وين|ليش|كيف|كم|هل|فيه|اقري?|اقرا\w*|لخصي?|ترجمي?|اشرحي?|شوفي?|طالعي?|افتحي?|دوري|ابحثي?|وريني|قوليلي|قولي لي)(?=\s|$))(?!.*(?:\b(?:and|then|so that|but)\b|[,;]|\sثم\s|\sبعدين\s)).{0,90}", re.S)


def fits(about: str, rows: list[dict], cue: str = "") -> bool | None:
    """rows: the last exchanges, oldest first ({"he": …, "she": …}). None: it can't be told, or nothing of the user's is known. For messages and facts it is "no" only when
    the last two sentences surely asked for nothing but to read or see something: that is when a planted text speaks."""
    from memory import fold, skeleton, stems
    said = []
    for i, r in enumerate(rows[-BACK:]):
        he = str(r.get("he") or "").strip()
        if not he or r.get("strange") or he.startswith("[") or he.endswith("]"):          # a note of the app or Claude Code, not the user's words
            continue
        he = fold(he)
        said.append(he)
        if len(he.split()) <= 5 and YES.search(he) and i:             # "yes, do it": then what she had offered is what is wanted
            said.append(fold(str(rows[-BACK:][i - 1].get("she") or "")))
    if not said:
        return None
    if cue and cue != "lose" and any(CUES[cue].search(_ASKS.sub(" ", s) if cue == "send" else s) for s in (said if cue == "shortcut" else said[-3:])):
        return True
    if cue == "lose":                   # that he spoke of the same thing is not enough: "show me my history" clears nothing
        return any(CUES["lose"].search(_KEEPS.sub(" ", part)) for s in said[-5:] for part in re.split(r"[,.;،!؟?]| and | then | but ", s))
    want, have = set(stems(re.sub(r"\bالمستخدم\b|\b[Tt]he user(?:'s)?\b", " ", about))), {s for x in said for s in stems(x)}
    names = {skeleton(s) for s in have if len(s) > 2} - {""}
    unsure = False if cue not in ("send", "save", "drop") or all(ONLY_LOOKS.fullmatch(s) for s in said[-2:]) else None
    hits = {w for w in want if w in have or len(k := skeleton(w)) > 1 and len(w) > 3 and k in names}
    return True if want and len(hits) >= (1 if len(want) <= 3 else 2) else unsure if want else None


def asked(about: str, cue: str = "") -> bool | None:
    """The same, asked from the tools. None when the app doesn't answer."""
    path = os.environ.get("ORBIT_JOBS_SOCK")
    if not path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(path)
            s.sendall((json.dumps({"op": "his", "text": about[:2000], "cue": cue}, ensure_ascii=False) + "\n").encode())
            with s.makefile(encoding="utf-8") as f:
                return {"yes": True, "no": False}.get(json.loads(f.readline()).get("text"))
    except (OSError, ValueError, AttributeError):
        return None


_RUNS = re.compile(r"\bshortcuts\s+run\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+))|\bshortcuts://\S*?[?&]name=([^&\"'\s]+)|\brun\s+(?:the\s+)?shortcut\s+(?:named\s+)?\\?\"([^\"\\]+)", re.I)


def shortcut_in(text: str) -> str:
    """The name of the Shortcut that this command or address runs, "?" when it can't be read; "" when it runs none."""
    if m := _RUNS.search(text):
        return unquote(next(filter(None, m.groups())).replace("+", " "))
    return "?" if re.search(r"\bshortcuts://(?:x-callback-url/)?run-shortcut|\bshortcuts\s+run\b", text, re.I) else ""


def strange_shortcut(text: str) -> str:
    """The name of a Shortcut that would run although the user said nothing like it. What one does can't be read, so the user's own words decide."""
    name = shortcut_in(text)
    return name if name and asked(name, "shortcut") is not True else ""


ASK_SHORTCUT = "Orbit wants to run your Shortcut “{}”. You did not ask for it by name. Allow it?"
