"""Several wishes in one breath: "open Discord, play a song and write my teacher". What she understands is done at once, parts that do not disturb each other
run side by side, and only the rest goes to her mind."""
from __future__ import annotations

import re
import threading
from collections.abc import Callable

import actions
import instant
from actions import Step

# These need no window in front, so they run beside the rest. Two of one kind keep their order.
LANE = {"volume": "sound", "brightness": "light", "appearance": "look", "tell": "words", "media": "music", "song": "music"}
# Done ahead of her mind only when it is easily put back and does not depend on what follows. Never a lock, a key, a paste or an undo.
AHEAD = {"open", "window", "volume", "brightness", "appearance", "media", "song", "tell", "scroll", "zoom", "hide", "quit", "site_tab", "desktop"}
AFTER = {"volume", "brightness", "appearance"}          # may be done even while her mind is still at an earlier part
# The words may belong to a text, or the order matters: then nothing is taken apart.
_ONE = re.compile(r"(?i)\b(?:first|before|after(?:wards)?|until|till|unless|if|when|whenever|once|instead|except|but|or|not|don'?t|never|without|later|tomorrow|tonight|every|in \w+ (?:minutes?|hours?|seconds?)|"
                  r"at (?:\d|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midnight))\b|(?:^|\s)(?:[اأ]ول|قبل|بعد|بعدها|لين|[اإ]ذا|لو(?! سمح)|لما|بدل|بس|[اأ]و|لا|مو|بدون|بعدين|بكر[ةه]|كل|الساع[ةه])(?=\s|$)")
_DICTATES = re.compile(r"(?i)\b(?:text|write|type|send|say|tell|message|reply|search|google|look up|remind|remember|translate|note|draw|call|email)\b|(?:^|\s)(?:و?(?:[اأ]رسلي?|[اأ]كتبي?|قولي?|ردي?|[اأ]بحثي?|دوري?|ذكريني|ترجمي?|كلمي?|[اأ]رسمي?))(?=\s|$)")
_POINTS = re.compile(r"(?i)\b(?:it|that|this|them|there|its)\b|\w{3,}(?:يها|يه)(?=\s|$)|(?:^|\s)(?:هذا|هذي)(?=\s|$)")


_NEXT = re.compile(r"(?P<a>(?:open|close|quit|launch|start|افتح|افتحي|سكر|سكري|قفل|قفلي) (?P<n>\S+(?: \S+){0,2}?)) (?:و ?)?(?P<b>(?:play|turn|set|lower|raise|open|close|quit|mute|pause|write|text|search|find|شغل|شغلي|وطي|ارفع|ارفعي|افتح|افتحي|سكر|سكري|اكتب|اكتبي|ارسل|ارسلي|دوري|ابحثي) .+)")


def _unglue(clause: str) -> list[str]:
    """"open discord play a song": two wishes without a comma, when what stands between the verbs is surely an app."""
    m = _NEXT.fullmatch(clause)
    if not m or not (t := actions.resolve(m["n"])) or t.kind != "app":
        return [clause]
    return [m["a"], *_unglue(m["b"])]


# "close Safari and open Notes is what he kept saying": somebody else's order, told to her
_TOLD = re.compile(r"(?i)\b(?:is|was|that'?s|were) (?:exactly |just |all )?what (?:he|she|they|i|we|you|\w+) (?:\w+ ){0,3}?(?:said|says?|saying|told|asked|wrote|meant|wanted|heard|shouted|repeated)\b"
                   r"|(?:هذا|هذي|هو) (?:اللي|الي) (?:\w+ ){0,2}?(?:قال|قالت|قالوا|قلت|يقول|تقول|طلب|طلبت|كتب)")

# What may stand beside "quit Notes": another order, or a reason. Anything else ("that's what I told Ali") may mean that it was no order at all.
_BESIDE = re.compile(r"(?i)^(?:(?:and|then|also|please|now|can you|could you|will you|i want you to|i need you to|just) )*(?:write|send|tell|open|close|quit|find|search|look|show|play|make|create|remind|set|turn|put|move|read|check|"
                     r"give|get|go|start|call|text|email|message|reply|add|delete|save|type|say|help|explain|summari[sz]e|translate|book|order|download|install|draw|take|record|scroll|click|press|pause|stop|mute|lower|raise|sort|clean|fix|do)\b"
                     r"|^(?:and )?(?:thanks|thank you|please|i'?m (?:done|finished)|i am (?:done|finished)|i don'?t need|it'?s (?:too \w+|slow|stuck|frozen|not responding)|what|when|where|who|how|is|are)\b"
                     r"|^(?:و ?|ثم |بعدين |وبعدين |ممكن |ابيك |ابغاك |لو سمحتي? )*(?:اكتب|ارسل|أرسل|قول|افتح|سكر|قفل|ابحث|دور|ور|شغل|سو|ذكر|حط|شيل|اقر|شوف|عط|جيب|رد|ضيف|احفظ|اشرح|لخص|ترجم|نزل|ارفع|وقف|كبر|صغر|رتب|انقل|خلصت|ما احتاج|ما ابي|شكرا|وش|كم|متى|وين)")


def _about_else(before: str) -> bool:
    """A plain statement that says nothing of sound or light: the "it" after it is that thing."""
    import local_mind
    return bool(local_mind.A_WHY.match(before)) and not any(local_mind.PROOF[k].search(before) for k in ("volume", "brightness", "song", "video"))


def split(text: str, lang: str, ctx: dict, think: Callable | None = None) -> tuple[list[Step], list[str]]:
    """(steps to do now, what is left for her mind). Nothing left = all of it was understood; no steps = leave the sentence alone."""
    clauses = [c for x in instant._once(instant._clauses(text) or []) for c in _unglue(x)]
    if len(clauses) < 2 or _ONE.search(text) or _TOLD.search(text):
        return [], []
    if instant.ONCE_THAT.search(text) or instant.TO_SOMEBODY.match(text) or instant.not_hers(text) or instant.TAKES_BACK.search(instant._bare(text)):
        return [], []                                    # "turn it up, nah, it's fine": no half of it is an order
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    st = instant._State("ar" if arabic else "en", ctx or {})
    now: list[Step] = []
    rest: list[str] = []
    guessed: list[Step] = []                             # what the local mind read into a part of it
    bare = False                                         # a part of it was only a name, no order
    asked: list[tuple[int, Step, str]] = []              # the time, the battery: an answer. When something is left for her mind, all of it comes from there
    for i, clause in enumerate(clauses):
        if rest and _DICTATES.search(" ".join(rest)):
            rest.append(clause)                         # "text Sara hi and turn it up": all of it may be the message
            continue
        got = instant._one(clause, st, i == 0)
        if got is None and think and not _POINTS.search(clause) and not _DICTATES.search(clause):
            got = think(clause, "ar" if arabic else "en", ctx)
            guessed += got or []
            bare = bare or bool(got) and got[0].op == "open" and bool(t := actions.resolve(clause)) and t.name == got[0].args.get("name")
        if not got or not all(s.op in (AFTER if rest else AHEAD) for s in got) or any(s.op == "quit" and not s.args.get("app") for s in got):
            rest.append(clause)
            continue
        if rest and _POINTS.search(clause) and _about_else(" ".join(rest)):
            rest.append(clause)                         # "the soup is too hot, turn it down": not the sound
            continue
        if i + 1 < len(clauses) and any(s.op == "tell" and s.args.get("about") for s in got):
            return [], []                                # what comes after it may be part of the reminder
        asked += [(len(rest), s, clause) for s in got if s.op == "tell"]
        now += got
        st.last = got[-1]
    if {s.args.get("name") for s in now if s.op == "open"} & {s.args.get("app") for s in now if s.op == "quit"}:
        return [], []                                    # "open Safari close Safari open Safari": nobody knows what is wanted in the end
    for g in guessed:                                    # "my ears hurt, make it quieter": the first part is the reason, not a second order
        if sum(s == g for s in now) > 1:
            now = [s for s in now if s is not g]
    if len(now) == 1 and now[0].op == "volume":
        if not (now := instant._sense(text, now)):       # "it's too bright, crank it up" is the light
            return [], []
    if rest and bare:
        return [], []                                    # "Notes and Mail are both fine": nobody asked for Notes
    if rest and any(s.op == "quit" for s in now) and not all(_BESIDE.match(c.strip()) for c in rest):
        return [], []
    if rest and asked:
        now = [s for s in now if s.op != "tell"]
        rest += [c for _, _, c in asked]
    return (now, rest) if now else ([], [])


def _lane(steps: list[Step], i: int) -> str:
    lane = LANE.get(steps[i].op, "")
    if lane == "music":                                 # "open Spotify and play": then the order counts
        for s in steps:
            t = actions.resolve(str(s.args.get("name") or s.args.get("app") or "")) if s.op in ("open", "quit") else None
            if s.op in ("page", "tab", "site_tab", "video") or t and (t.kind != "app" or t.name in actions.PLAYERS):
                return ""
    return lane


def run(steps: list[Step], act: Callable) -> list:
    """The result of every step, None for one that was not tried. Windows and keys keep their order and stop at the first that fails."""
    out: list = [None] * len(steps)
    if not steps:
        return out

    def line(which: list[int]) -> None:
        for i in which:
            out[i] = act(steps[i])
            if not getattr(out[i], "ok", False):
                return
    lanes: dict[str, list[int]] = {}
    for i in range(len(steps)):
        lanes.setdefault(_lane(steps, i) if len(steps) > 1 else "", []).append(i)
    main = lanes.pop("", None) or lanes.pop(next(iter(lanes)))
    beside = [threading.Thread(target=line, args=(w,), daemon=True, name="hands-" + k) for k, w in lanes.items()]
    for t in beside:
        t.start()
    line(main)
    for t in beside:
        t.join()
    return out


def told(steps: list[Step]) -> str:
    return ", ".join(" ".join(str(v) for v in (s.op, *(v for k, v in s.args.items() if k in ("op", "name", "app", "dir", "what", "act", "to", "by", "mode")))) for s in steps)
