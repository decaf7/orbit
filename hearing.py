"""Two listeners heard the same sentence: which words count, and what else it may have been.

The live one knows the names in his life but guesses at foreign words. The careful one writes better sentences, but
it knows no names ("ماجد" can come out as two other words, and it is sure of them) and sometimes answers in the wrong language. So neither
simply wins, and when they really differ her mind gets both readings instead of a wrong one."""
from __future__ import annotations

import json
import os
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
NAMES_FILE = HOME / "names.txt"
HERS = ("Orbit", "أوربت")
_AR = re.compile(r"[\u0621-\u064a]")


def fold(t: str) -> str:
    """Spelling that does not matter: hamzas, ة/ه, ى/ي, vowel marks, case, punctuation."""
    t = re.sub(r"[\u064b-\u065f\u0670\u0640\u200e\u200f\u202a-\u202e]", "", t.lower())
    t = re.sub("[أإآٱ]", "ا", t).replace("ة", "ه").replace("ى", "ي")
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def near(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def arabic(t: str) -> bool:
    a, l = len(_AR.findall(t)), len(re.findall(r"[A-Za-z]", t))
    return a * 2 >= l and a > 0


# ---- the names in his life --------------------------------------------------------------------------------
def names(extra=(), file: Path = NAMES_FILE) -> list[str]:
    """Hers, those in names.txt (one person a line: Sara | سارة), and the people her memory knows."""
    got = list(HERS)
    try:
        for line in file.read_text().splitlines():
            if not line.startswith("#"):
                got += [p.strip() for p in line.split("|")]
    except OSError:
        pass
    seen, out = set(), []
    for n in [*got, *extra]:
        if len(fold(n)) >= 3 and fold(n) not in seen:
            seen.add(fold(n))
            out.append(n)
    return out[:80]


def add_name(name: str, file: Path = NAMES_FILE) -> bool:
    name = " ".join(name.replace("|", " | ").split())[:60]
    if not fold(name) or all(fold(p) in {fold(n) for n in names(file=file)} for p in name.split("|")):
        return False
    file.parent.mkdir(exist_ok=True)
    with open(file, "a", encoding="utf-8") as f:
        f.write(name + "\n")
    os.chmod(file, 0o600)
    return True


def fix_names(text: str, live: str, known) -> str:
    """Put a known name back where the careful listener wrote something that only sounds like it."""
    words = text.split()
    heard = fold(live).split()
    for name in known:
        f = fold(name)
        if " " in f or not words or arabic(name) != arabic(text) or f in fold(" ".join(words)).split():
            continue
        said = f in heard                            # the live one, who knows the names, did hear it
        if said and len(heard) == len(words):        # word for word the same sentence but for the name
            i, rest = heard.index(f), lambda ws, i: "".join(fold(w) for k, w in enumerate(ws) if k != i)
            if len(words) > 1 and near(rest(heard, i), rest(words, i)) >= 0.85:
                tail = re.search(r"[.,!?؟،…]+$", words[i])
                words[i] = name + (tail[0] if tail else "")
                continue
        best, where = 0.0, None
        for n in (1, 2):
            for i in range(len(words) - n + 1):
                w = fold(" ".join(words[i:i + n]))
                j = w.replace(" ", "")
                # "مش على اليمين": the name cut in two, with at most one letter too many
                split = n == 2 and len(f) >= 4 and " " in w and j.startswith(f) and len(j) <= len(f) + 1
                score = 1.0 if split else near(j, f) if said else 0.0
                if score > best:
                    best, where = score, (i, n)
        if where and best >= 0.6:
            i, n = where
            tail = re.search(r"[.,!?؟،…]+$", words[i + n - 1])
            words[i:i + n] = [name + (tail[0] if tail else "")]
    return " ".join(words)


# ---- which reading -----------------------------------------------------------------------------------------
def _same_sounds(english: str, arab: str) -> bool:
    """Is this the same sentence, only spelled in the other letters? In the logs this was tried on, it parts the two that were
    English (1.00 and 0.72) from real Arabic pressed into English words (0.70 and less, and the live one unsure of it)."""
    from memory import skeleton
    a, b = ("".join(skeleton(w) for w in re.findall(r"\w+", t)) for t in (english, arab))
    return len(a) >= 4 and near(a, b) >= 0.71


# How "Orbit" comes out of the two listeners when it is said alone: for example "Or but" and "أوربت".
_HER = re.compile(r"(?:or ?(?:but|bit|bet|pet|bid)|orb[aeiou]t|orp[aeiou]t|orbed|orbits?|اوربت|اوربيت|اوربيتا|اوربط|اربت|اربيت)")
_CALL = re.compile(r"(?:hey|hi|hello|yo|ok|okay|هاي|هلا|يا|طيب)")


def only_her_name(text: str) -> bool:
    """Nothing but her name, perhaps with a "hey" before it."""
    w = fold(text).split()
    while len(w) > 1 and _CALL.fullmatch(w[0]):
        w = w[1:]
    return bool(w) and len(w) <= 2 and bool(_HER.fullmatch(" ".join(w)))


_CLAUDE_CODE = re.compile(r"\b(?:cloud|clod|claud|clawed|clode|cloth) code\b", re.I)


def mend(text: str) -> str:
    """Names both listeners spell by their sound: "cloud code" is Claude Code here."""
    return _CLAUDE_CODE.sub("Claude Code", text)


def choose(live: str, conf: float, second: str, known=()) -> tuple[str, str]:
    """(the words that count, the other reading or ""). conf: how sure the live one was."""
    if len(fold(second).split()) <= 2 and len(fold(live).split()) <= 3 and (only_her_name(live) or only_her_name(second)):
        return "Orbit.", ""                          # he called her: a question about the misheard word is no answer to that
    second = fix_names(second, live, known)
    a, b = fold(live), fold(second)
    if not a or not b:
        return second or live, ""
    if near(a.replace(" ", ""), b.replace(" ", "")) >= (0.8 if len(b) > 12 else 0.84):    # one letter changes a short one
        return second, ""                            # the same words, better written
    n = len(a.split())
    if arabic(second) and not arabic(live) and conf >= 0.6 and n >= 3 and _same_sounds(live, second):
        return live, ""                              # "أوكي أوبن نوتس" is "Okay, open Notes" in the wrong letters
    if arabic(live) and not arabic(second):
        # Arabic sound pressed into English words. The live one can't do the opposite: it has no such habit.
        w = a.split()                                # one word over and over is no sentence
        keep = (conf >= 0.7 and n >= 2 or conf >= 0.8) and not (len(set(w)) < len(w) and len(set(w)) == 1 and len(b.split()) > n)
    elif arabic(live) == arabic(second):
        keep = conf >= 0.88 and n >= 2 and len(a) >= 0.75 * len(b)
    else:
        keep = False                                 # live English against careful Arabic: nearly always Arabic
    if not keep and conf < 0.2 and (n < 2 or len(a) < 0.5 * len(b)):
        return second, ""                            # a scrap is no second reading
    return (live, second) if keep else (second, live)


# ---- clips for the replay tests: only when he switches it on ---------------------------------------------------
class Clips:
    """Keeps the sentences the two listeners did not agree on, on this Mac only. Off unless settings say keep_clips."""
    MOST, DAYS = 300, 14

    def __init__(self, on, folder: Path = HOME / "replay" / "clips", log=print) -> None:
        self.on, self.folder, self.log = on, folder, log

    def keep(self, audio, **facts) -> None:
        if not self.on():
            return
        try:
            import soundfile as sf
            self.folder.mkdir(parents=True, exist_ok=True)
            os.chmod(self.folder, 0o700)
            stem = self.folder / f"{time.strftime('%Y-%m-%d-%H%M%S')}-{int(time.time() * 1000) % 1000:03d}"
            sf.write(f"{stem}.flac", audio, 16000)
            Path(f"{stem}.json").write_text(json.dumps(facts, ensure_ascii=False))
            old = sorted(self.folder.glob("*.flac"))
            for f in [f for k, f in enumerate(old) if k < len(old) - self.MOST or time.time() - f.stat().st_mtime > self.DAYS * 86400]:
                f.unlink()
                f.with_suffix(".json").unlink(missing_ok=True)
        except Exception as e:
            self.log(f"[clips: {type(e).__name__}: {e}]")
