"""Several wishes in one breath: "open Discord, play a song and write my teacher". What she understands at once is done at once, parts that
do not disturb each other run side by side, and only what is left goes to her mind."""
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
AFTER = {"volume", "brightness", "appearance"}          # may even be done while her mind is still at an earlier part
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


def split(text: str, lang: str, ctx: dict, think: Callable | None = None) -> tuple[list[Step], list[str]]:
    """(steps to do now, what is left for her mind). Nothing left = all of it was understood; no steps = leave the sentence alone."""
    clauses = [c for x in instant._once(instant._clauses(text) or []) for c in _unglue(x)]
    if len(clauses) < 2 or _ONE.search(text):
        return [], []
    arabic = bool(re.search(r"[\u0621-\u064a]", text))
    st = instant._State("ar" if arabic else "en", ctx or {})
    now: list[Step] = []
    rest: list[str] = []
    guessed: list[Step] = []                             # what the local mind read into a part of it
    asked: list[tuple[int, Step, str]] = []              # the time, the battery: an answer. With something left for her mind, it all comes from there
    for i, clause in enumerate(clauses):
        if rest and _DICTATES.search(" ".join(rest)):
            rest.append(clause)                         # "text Sara hi and turn it up": perhaps all of it is the message
            continue
        got = instant._one(clause, st, i == 0)
        if got is None and think and not _POINTS.search(clause) and not _DICTATES.search(clause):
            got = think(clause, "ar" if arabic else "en", ctx)
            guessed += got or []
        if not got or not all(s.op in (AFTER if rest else AHEAD) for s in got) or any(s.op == "quit" and not s.args.get("app") for s in got):
            rest.append(clause)
            continue
        asked += [(len(rest), s, clause) for s in got if s.op == "tell"]
        now += got
        st.last = got[-1]
    for g in guessed:                                    # "my ears hurt, make it quieter": the first part is why, not a second order
        if sum(s == g for s in now) > 1:
            now = [s for s in now if s is not g]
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
