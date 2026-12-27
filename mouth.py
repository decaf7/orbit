"""Her voice: speaks while the words are still arriving.

    text     Splitter cuts the stream into sentences, speakable() turns each one into words a person says
    engine   mouth_server.py (own process, voice venv) turns sentences into sound, chunk by chunk
    player   `mouth.py --player` (own process) is the only thing that touches the speakers: one stream,
             one queue, so a busy Mac or a dead engine can never make her stutter
    Mouth    ties them together, watches both processes and brings them back when they die

Both pipes speak the same frames: one JSON line, followed by raw float32 samples when "bytes" is there.
"""

from __future__ import annotations

import ctypes
import collections
import hashlib
import health
import json
import os
import queue
import random
import re
import subprocess
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

HERE = Path(__file__).resolve().parent
HOME = Path.home() / ".orbit"
SR = 48000          # everything after the engine is 48 kHz mono float32

# ------------------------------------------------------------------------------------------- text
SOUND_TAGS = r"\[(?:laugh|chuckle|sigh|gasp|happy|sarcastic|surprised|whispering|groan|clear throat|dramatic|cough|sniff|shush|crying|angry|fear)\]"
HAHA = re.compile(r"(?<![\u0600-\u06FF])[ه]{3,}(?![\u0600-\u06FF])|ه{4,}")
FEEL = {"happy": "happy", "surprised": "excited", "gasp": "excited", "sigh": "serious", "crying": "serious", "fear": "serious", "angry": "serious",
        "whispering": "soft", "shush": "soft"}              # a tag -> the tone its sentence is said in (mouth_server.TONES)
STUTTER = re.compile(r"\b(?!(?:no|so|oh|well|yes|yeah|very|wait|okay|لا|بس|طيب)\b)([^\W\d_]{1,12})(?:\s*(?:\.{2,}|…)\s*|-\s+)(?=\1\b)|\b([^\W\d_])-(?=\2)", re.I)     # "I... I", "the- the", "w-what"
MOVE_TAGS = r"\[(?:nod|shake|bounce|hop|droop|wiggle|spin)\]"
AR = r"\u0600-\u06FF\u0750-\u077F"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]+")
_LETTER = re.compile(rf"[A-Za-z0-9\u00C0-\u024F{AR}]")


def tone(raw: str) -> str:
    """How a sentence wants to be said, from the first tag in it that says so."""
    return next((FEEL[t] for t in (x.strip("[]").lower() for x in re.findall(SOUND_TAGS, raw, flags=re.I)) if t in FEEL), "")


def shown(text: str) -> str:
    """What the screen shows: no sound or gesture tags, no markdown marks."""
    text = re.sub(rf"\s*(?:{SOUND_TAGS}|{MOVE_TAGS})", " ", text, flags=re.I)
    text = re.sub(r"```\w*\n?", "", text)
    text = re.sub(r"!?\[([^\]\n]*)\]\([^)\s]*\)", r"\1", text)             # links and pictures keep their name
    text = re.sub(r"(?m)^\s{0,3}(?:#{1,6}\s+|>\s+|[-*•]\s+)", "", text)
    text = re.sub(r"\*\*|__|~~|`|(?<!\w)[*_](?=\w)|(?<=[\w.!?,؟،])[*_](?!\w)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def voice_lang(text: str, hint: str = "en") -> str:
    """Which voice says it: the one of the language she speaks now, for all of an answer. Two voices in one answer are two
    women. Only a sentence that is really Arabic inside an English answer (he asked how to say it) needs the Arabic one."""
    if hint == "ar":
        return "ar"
    text = re.sub(SOUND_TAGS, "", text)
    return "ar" if len(re.findall(rf"[{AR}]", re.sub(r"[،؟؛]", "", text))) > len(re.findall(r"[A-Za-z]", text)) else "en"


# --- cutting the stream into sentences
_NEVER_ENDS = {"mr", "mrs", "ms", "dr", "prof", "st", "vs", "e.g", "i.e", "fig", "approx", "dept", "est",
               "eng", "gen", "sen", "rep", "capt", "sgt", "jan", "feb", "mar", "apr", "jun", "jul", "aug",
               "sep", "sept", "oct", "nov", "dec", "vol", "ext", "د", "أ", "م", "ر.س", "ص.ب"}
_MAY_END = {"a.m", "p.m", "etc", "u.s", "u.k", "u.a.e", "inc", "ltd", "co", "corp", "jr", "sr", "ph.d", "b.sc", "no"}
_STARTERS = {"It", "The", "I", "We", "You", "He", "She", "They", "This", "That", "So", "And", "But", "Then", "Now", "If", "In"}
_CLOSERS = "\"'”’»)]*_`"
_LONG = 260         # a sentence longer than this is cut at a pause inside it


class Splitter:
    """Cuts streamed text into sentences. The pieces joined together are exactly the text that came in,
    and they are the same however the text was chopped up on its way here."""

    def __init__(self) -> None:
        self.buf = ""

    def push(self, delta: str) -> list[str]:
        self.buf += delta
        return self._take(False)

    def flush(self) -> list[str]:
        out = self._take(True)
        rest, self.buf = self.buf, ""
        return out + ([rest] if rest.strip() else [])

    def ended(self) -> bool:
        """The buffer looks like a finished sentence that only lacks the space after it."""
        t = self.buf.rstrip()
        return bool(t) and t.rstrip(_CLOSERS)[-1:] in tuple(".!?؟…") and self._end(self.buf + " \n", True) is not None

    def early(self) -> str:
        """The first clause of an unfinished sentence, for when the words arrive slowly."""
        if self.buf.count("```") % 2:
            return ""
        for m in re.finditer(r"[,،;؛:—](?=\s)", self.buf):
            head = self.buf[:m.end()]
            if len(re.findall(r"\w+", shown(head))) >= 4 and len(self.buf) - m.end() >= 2:
                self.buf = self.buf[m.end():]
                return head
        return ""

    def _take(self, final: bool) -> list[str]:
        out = []
        while (k := self._end(self.buf, final)) is not None:
            out.append(self.buf[:k])
            self.buf = self.buf[k:]
        return out

    @staticmethod
    def _speakable(head: str) -> bool:
        return bool(_LETTER.search(re.sub(r"^\s*(?:\d{1,3}[.)]|[a-zA-Z][.)])\s*$", "", shown(head))))

    def _end(self, s: str, final: bool) -> int | None:
        """Index just after the first sentence that is certainly complete, or None."""
        i, n, looked = 0, len(s), False
        while i < n:
            c = s[i]
            if s.startswith("```", i) or ("```".startswith(s[i:i + 3]) and i + 3 > n and not final):
                close = s.find("```", i + 3)
                if close < 0:
                    return None         # wait for the whole block
                i = close + 3
                continue
            if c == "\n":
                if self._speakable(s[:i]):
                    return i + 1
            elif c in ".!?؟…":
                j = i
                while j < n and s[j] in ".!?؟…":
                    j += 1
                run = s[i:j]
                while j < n and s[j] in _CLOSERS:
                    j += 1
                if j == n and not final:
                    return None if i < _LONG else self._pause(s)
                verdict = self._is_end(s, i, j, run, final)
                if verdict is None:
                    return None
                if verdict and self._speakable(s[:j]):
                    return j
                i = j
                continue
            if i >= _LONG and not looked:       # once is enough: it only reads the first _LONG letters
                looked, k = True, self._pause(s)
                if k:
                    return k
            i += 1
        return None

    @staticmethod
    def _pause(s: str) -> int | None:
        """A very long sentence: cut at its last real pause, else between two words."""
        head = s[:_LONG]
        for pat in (r"[,،;؛:—](?=\s)", r"(?=\s)"):
            cuts = [m.end() for m in re.finditer(pat, head) if m.end() > 80]
            if cuts:
                return cuts[-1]
        return None

    @staticmethod
    def _is_end(s: str, i: int, j: int, run: str, final: bool) -> bool | None:
        """Is the mark at s[i:j] the end of a sentence? None = cannot say before more text arrives."""
        n = len(s)
        if j < n and not s[j].isspace():
            # "3.5", "notes.txt", "e.g." go on; "كيفك؟وش" and "Done!🎉" are ends without a space
            return run[-1] == "؟" or (run[-1] in "!?…" and bool(re.match(rf"[{AR}]", s[j]) or EMOJI.match(s[j])))
        nxt = s[j:].lstrip()
        if run in (".",):
            word = re.search(r"(\S*)$", s[:i]).group(1).lstrip("([\"'“«*_")
            low = word.lower()
            if re.fullmatch(r"\d{1,3}", word) and re.fullmatch(r"\s*[*_]*\d{1,3}", s[:i].rsplit("\n", 1)[-1]):
                return False            # "1. " at the start of a line numbers a list
            if low in _NEVER_ENDS:
                return False            # "Dr. Ahmed"
            if re.search(r"\b[A-Z][\w.]*\s+[A-Z]$", s[:i]) and word != "I":
                after = re.match(r"(\w+)\W", nxt)
                if not after and not final:
                    return None
                return not after or after.group(1) in _STARTERS or after.group(1)[0].islower()  # "John F. Kennedy"
            if low in _MAY_END or (len(word) == 1 and word.isupper() and word != "I"):
                if not nxt:
                    return True if final else None
                if low == "no":
                    return not nxt[0].isdigit()
                return not (nxt[0].islower() or nxt[0].isdigit() or nxt[0] in ",،;:")
            return True
        if "…" in run or run.startswith(".."):
            if not nxt:
                return True if final else None
            return not (nxt[0].islower() or nxt[0] in ",،;:")      # "well... okay" is one breath
        return True


# --- numbers as words
_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
        "twelve": "twelfth"}


def en_int(n: int) -> str:
    if n < 0:
        return "minus " + en_int(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return _ONES[n // 100] + " hundred" + (" and " + en_int(n % 100) if n % 100 else "")
    for size, name in ((10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= size:
            if n >= 10 ** 15:
                return " ".join(_ONES[int(d)] for d in str(n))
            rest = n % size
            return en_int(n // size) + " " + name + ((" and " if rest < 100 else " ") + en_int(rest) if rest else "")
    return str(n)


def en_num(s: str) -> str:
    s = s.replace(",", "")
    whole, _, frac = s.partition(".")
    out = en_int(int(whole or 0))
    return out + (" point " + " ".join(_ONES[int(d)] for d in frac) if frac else "")


def en_ordinal(n: int) -> str:
    head, sep, last = en_int(n).rpartition("-") if "-" in en_int(n) else en_int(n).rpartition(" ")
    return head + sep + (_ORD.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th"))


def en_year(n: int) -> str:
    if 2000 <= n < 2010 or n % 1000 == 0:
        return en_int(n)
    hi, lo = divmod(n, 100)
    return en_int(hi) + " " + ("hundred" if lo == 0 else "oh " + _ONES[lo] if lo < 10 else en_int(lo))


_AR1 = "صفر واحد اثنين ثلاثة أربعة خمسة ستة سبعة ثمانية تسعة عشرة إحدعش اثنعش ثلاثطعش أربعطعش خمسطعش ستطعش سبعطعش ثمنطعش تسعطعش".split()
_AR10 = "_ _ عشرين ثلاثين أربعين خمسين ستين سبعين ثمانين تسعين".split()
_AR100 = "_ مية ميتين ثلاثمية أربعمية خمسمية ستمية سبعمية ثمانمية تسعمية".split()
_AR_SHORT = {3: "ثلاث", 4: "أربع", 5: "خمس", 6: "ست", 7: "سبع", 8: "ثمان", 9: "تسع", 10: "عشر"}
_AR_HOUR = {1: "وحدة", 2: "ثنتين", **_AR_SHORT, 11: "إحدعش", 12: "اثنعش"}


def ar_int(n: int, noun: bool = False) -> str:
    """Numbers the way people in Riyadh say them. noun=True: a counted word follows ("خمس دقايق")."""
    if n < 0:
        return "ناقص " + ar_int(-n)
    if noun and n in _AR_SHORT:
        return _AR_SHORT[n]
    if n < 20:
        return _AR1[n]
    if n < 100:
        return (_AR1[n % 10] + " و" if n % 10 else "") + _AR10[n // 10]
    if n < 1000:
        return _AR100[n // 100] + (" و" + ar_int(n % 100, noun) if n % 100 else "")
    for size, one, two, few in ((10 ** 9, "مليار", "مليارين", "مليارات"), (10 ** 6, "مليون", "مليونين", "ملايين"),
                                (1000, "ألف", "ألفين", "آلاف")):
        if n >= size:
            if n >= 10 ** 12:
                return " ".join(_AR1[int(d)] for d in str(n))
            k, rest = divmod(n, size)
            head = one if k == 1 else two if k == 2 else f"{_AR_SHORT[k]} {few}" if k <= 10 else f"{ar_int(k)} {one}"
            return head + (" و" + ar_int(rest, noun) if rest else "")
    return str(n)


def ar_num(s: str, noun: bool = False) -> str:
    s = s.replace(",", "")
    whole, _, frac = s.partition(".")
    n, frac = int(whole or 0), frac.rstrip("0")
    if not frac:
        return ar_int(n, noun)
    part = {"5": "نص", "25": "ربع", "75": "ثلاثة أرباع"}.get(frac)
    if part:
        return f"{ar_int(n)} و{part}" if n else part
    return f"{ar_int(n)} فاصلة " + (ar_int(int(frac)) if frac[0] != "0" and len(frac) < 3 else " ".join(_AR1[int(d)] for d in frac))


# --- what a person would say for things that are written, not spoken
_MON = "January February March April May June July August September October November December".split()
_MON_RE = "|".join(f"{m}|{m[:3]}\\.?" if m != "September" else "September|Sept?\\.?" for m in _MON)
_MON_AR = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_EXT = {"txt": "text", "md": "markdown", "json": "Jason", "jpg": "J peg", "jpeg": "J peg", "py": "pie", "docx": "doc", "xlsx": "Excel",
        "pptx": "PowerPoint", "zip": "zip", "app": "app", "doc": "doc", "swift": "swift", "mov": "mov", "wav": "wave"}
_EXTS = r"txt|md|json|jpe?g|png|gif|webp|svg|pdf|py|js|ts|tsx|jsx|css|html?|csv|docx?|xlsx?|pptx?|zip|app|dmg|pkg|mp[34]|m4a|mov|wav|swift|sh|ya?ml|toml|log|sql|key|pages|numbers|psd|ai|fig"
_SCALE = {"k": "thousand", "m": "million", "mn": "million", "b": "billion", "bn": "billion", "t": "trillion"}
_SCALE_AR = {"thousand": ("ألف", 3), "million": ("مليون", 6), "billion": ("مليار", 9), "trillion": ("تريليون", 12)}
_MONEY = {"$": ("dollar", "cent"), "usd": ("dollar", "cent"), "€": ("euro", "cent"), "eur": ("euro", "cent"),
          "£": ("pound", "penny"), "gbp": ("pound", "penny"), "sar": ("riyal", "halala"), "sr": ("riyal", "halala"),
          "﷼": ("riyal", "halala"), "ريال": ("riyal", "halala"), "ر.س": ("riyal", "halala"),
          "aed": ("dirham", "fils"), "kwd": ("dinar", "fils"), "₿": ("bitcoin", ""), "btc": ("bitcoin", "")}
_MONEY_AR = {"dollar": ("دولار", "سنت"), "euro": ("يورو", "سنت"), "pound": ("باوند", "بنس"), "riyal": ("ريال", "هللة"),
             "dirham": ("درهم", "فلس"), "dinar": ("دينار", "فلس"), "bitcoin": ("بتكوين", "")}
_CUR = r"\$|€|£|﷼|₿|(?<![A-Za-z])(?:USD|EUR|GBP|SAR|SR|AED|KWD|BTC)(?![A-Za-z])"
_UNITS = {"km/h": ("kilometer an hour", "كيلو بالساعة"), "kmh": ("kilometer an hour", "كيلو بالساعة"), "mph": ("mile an hour", "ميل بالساعة"),
          "km": ("kilometer", "كيلو"), "cm": ("centimeter", "سنتي"), "mm": ("millimeter", "ملي"), "m": ("meter", "متر"),
          "kg": ("kilo", "كيلو"), "mg": ("milligram", "ملي قرام"), "g": ("gram", "قرام"), "lb": ("pound", "باوند"), "lbs": ("pound", "باوند"),
          "mb/s": ("megabyte a second", "ميقا بالثانية"), "mbps": ("megabit a second", "ميقا بالثانية"), "gbps": ("gigabit a second", "قيقا بالثانية"),
          "kb": ("kilobyte", "كيلو بايت"), "mb": ("megabyte", "ميقا"), "gb": ("gigabyte", "قيقا"), "tb": ("terabyte", "تيرا"),
          "ghz": ("gigahertz", "قيقا هرتز"), "mhz": ("megahertz", "ميقا هرتز"), "khz": ("kilohertz", "كيلو هرتز"), "hz": ("hertz", "هرتز"),
          "ms": ("millisecond", "ملي ثانية"), "sec": ("second", "ثانية"), "secs": ("second", "ثانية"), "s": ("second", "ثانية"),
          "min": ("minute", "دقيقة"), "mins": ("minute", "دقيقة"), "hr": ("hour", "ساعة"), "hrs": ("hour", "ساعة"), "h": ("hour", "ساعة"),
          "kwh": ("kilowatt hour", "كيلو واط ساعة"), "kw": ("kilowatt", "كيلو واط"), "w": ("watt", "واط"), "mah": ("milliamp hour", "ملي أمبير"),
          "°c": ("degree", "درجة"), "°f": ("degree Fahrenheit", "درجة فهرنهايت"), "°": ("degree", "درجة"),
          "px": ("pixel", "بكسل"), "fps": ("frame a second", "إطار بالثانية"), "ml": ("milliliter", "ملي"), "l": ("liter", "لتر"),
          "كم/س": ("kilometer an hour", "كيلو بالساعة"), "كم/ساعة": ("kilometer an hour", "كيلو بالساعة"), "م/ث": ("meter a second", "متر بالثانية"), "كم": ("kilometer", "كيلو"), "كجم": ("kilo", "كيلو"), "سم": ("centimeter", "سنتي"), "م²": ("square meter", "متر مربع"), "m²": ("square meter", "متر مربع")}
_UNIT_RE = "|".join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True))
_KEYS = {"⌘": "command", "⌥": "option", "⇧": "shift", "⌃": "control", "cmd": "command", "ctrl": "control", "opt": "option",
         "alt": "option", "esc": "escape", "del": "delete"}


def _plural(word: str, n: str) -> str:
    if n.replace(",", "") == "1" or word.endswith("hertz"):
        return word
    head, sep, tail = word.partition(" ")
    if word.startswith(("degree", "kilometer an", "mile an", "megabyte a", "megabit a", "gigabit a", "frame a")):
        return head + "s" + sep + tail
    return {"penny": "pence", "fils": "fils", "halala": "halalas"}.get(word) or word + "s"


def _domain(host: str, dot: str) -> str:
    host = re.sub(r"^www\.", "", host)
    return f" {dot} ".join(p.replace("-", " dash " if dot == "dot" else " ") for p in host.split("."))


def _ident(name: str) -> str:
    """snake_case, kebab-case and camelCase names, spoken as the words in them."""
    name = re.sub(r"[_\-]+", " ", name)
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])", " ", name)


def _file(m: re.Match) -> str:
    raw = m.group(0)
    path = raw.rstrip(".").rstrip("/")
    end = "." * (len(raw) - len(raw.rstrip(".")))       # the full stop of the sentence, not of the name
    name = path.rsplit("/", 1)[-1]
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem:
        return _ident(name.lstrip(".")) + end
    return f"{_ident(stem)} dot {_EXT.get(ext.lower(), ext.upper())}{end}"


def _clean(text: str, arabic: bool) -> str:
    """Take away everything that is for the eye only: markdown, code blocks, emoji, table lines."""
    text = re.sub(MOVE_TAGS, " ", text, flags=re.I)
    text = re.sub(r"```.*?(?:```|$)", " ", text, flags=re.S)               # nobody wants code read aloud
    text = re.sub(r"(?m)^\s{0,3}(?:\d{1,3}[.)]|[-*•]|#{1,6}|>)\s+", "", text)
    text = re.sub(r"(?m)^\s*\|?[\s:|-]*--[\s:|-]*$", " ", text)
    text = re.sub(r"\s*\|\s*(?=\S)", ", ", re.sub(r"^\s*\||\|\s*$", " ", text, flags=re.M))
    tags = re.findall(SOUND_TAGS, text, flags=re.I)
    text = STUTTER.sub("", re.sub(SOUND_TAGS, " " if arabic else "\x01", text, flags=re.I))      # the Arabic voice has no tags
    text = shown(text)
    text = text.translate(str.maketrans("“”„«»‘’`٪٫٬" + "٠١٢٣٤٥٦٧٨٩", '"""""\'\'\'%.,' + "0123456789"))
    text = re.sub(r"%\s?(\d[\d.,]*)", r"\1%", text)                          # "٪50"
    text = re.sub(r"[⌘⌥⇧⌃]+\s*\w?", lambda m: " ".join([_KEYS.get(c, c.upper()) for c in m.group(0) if c.strip()]) + " ", text)
    text = re.sub(r"\s*(?:→|⇒|->|=>)\s*", " إلى " if arabic else " to ", text)
    text = EMOJI.sub(" ", text)
    text = re.sub(r"[\[\]{}\\]", " ", text)
    for t in tags if not arabic else ():
        text = text.replace("\x01", f" {t.lower()} ", 1)
    text = re.sub(r"\s*[—–]\s*(?=\D)|\s+-\s+(?=\D)", "، " if arabic else ", ", text)
    text = re.sub(r"\s*\(([^()]*)\)", r"، \1، " if arabic else r", \1, ", text)
    return text.replace("…", "...")


_PM = {"am": "AM", "pm": "PM"}
_YEAR = r"(?:19|20)\d\d"
_URL = r"(?:https?://|www\.)[^\s،؟]+|(?<![\w@.])(?:[a-z0-9-]+\.)+(?:com|net|org|io|ai|dev|app|co|gov|edu|sa|me|tv|uk)(?:\.[a-z]{2})?(?:/[^\s،؟]*)?(?![\w.]\w)"
_PATH = rf"(?<![\w/])(?:~|\.{{1,2}})?/[\w.@+-]+(?:/[\w.@+-]+)*/?|(?<![\w.])[\w-]+(?:\.[\w-]+)*\.(?:{_EXTS})(?!\w)"


def _url(m: re.Match, dot: str, slash: str) -> str:
    raw = m.group(0)
    url = raw.rstrip(".,;:!?)\"'")
    host, _, path = re.sub(r"^https?://", "", url).partition("/")
    host, _, port = host.partition(":")
    out = _domain(host, dot)
    path = path.split("?")[0].split("#")[0].strip("/")
    if re.fullmatch(r"[A-Za-z][A-Za-z-]{1,20}", path):       # "github.com/trending"; longer ones are noise
        out += f" {slash} {path.replace('-', ' ')}"
    return out + raw[len(url):]


def _hour_en(h: int, m: int, half: str) -> str:
    if not half and (h > 12 or h == 0):
        half = "PM" if h >= 12 else "AM"
    h = h % 12 or 12
    mins = "" if m == 0 else (" oh " + _ONES[m] if m < 10 else " " + en_int(m))
    return _ONES[h] + (mins or (" o'clock" if not half else "")) + (" " + half if half else "")


def _date_en(d: int, mon: int, y: str = "") -> str:
    return f"{_MON[mon - 1]} {en_ordinal(d)}" + (f", {en_year(int(y))}" if y else "")


def _mon(name: str) -> int:
    return next(i for i, m in enumerate(_MON, 1) if m.lower().startswith(name.lower()[:3]))


def _slash_date(m: re.Match) -> tuple[int, int, str] | None:
    a, b, y = int(m[1]), int(m[2]), m[3]
    d, mon = (a, b) if b <= 12 else (b, a)      # day first, as in Saudi Arabia, unless it cannot be
    return (d, mon, y) if 1 <= mon <= 12 and 1 <= d <= 31 else None


def _money(n: str, scale: str, unit: str) -> str:
    big, small = _MONEY[unit.lower()]
    if scale:
        return f"{en_num(n)} {_SCALE.get(scale.lower(), scale.lower())} {_plural(big, '2')}"
    whole, _, cents = n.replace(",", "").partition(".")
    if len(cents) == 1:
        cents += "0"
    if not int(cents or 0) or len(cents) > 2 or not small:
        return f"{en_num(n if int(cents or 0) else whole)} {_plural(big, '2' if int(cents or 0) else whole)}"
    tail = f"{en_int(int(cents))} {_plural(small, str(int(cents)))}"
    return tail if not int(whole or 0) else f"{en_int(int(whole))} {_plural(big, whole)} and {tail}"


def _digit_groups(number: str) -> list[str]:
    """A phone number in the groups people say it in."""
    if re.search(r"[ -]", number):
        return re.findall(r"\d+", number)
    d = number.lstrip("+")
    head = [d[:3], d[3:5]] if number[0] == "+" and d.startswith("966") else [d[:3]]
    rest = d[sum(map(len, head)):]
    return head + ([rest[:3], rest[3:]] if len(rest) <= 7 else re.findall(r"\d{1,3}", rest))


def _decade(y: str) -> str:
    """1990s, 80s -> nineteen nineties, eighties."""
    if y[-1] != "0":
        return y + "s"
    if y in ("2000", "1900"):
        return "two thousands" if y == "2000" else "nineteen hundreds"
    ten = en_int(int(y[-2:]))
    return ({"19": "nineteen ", "20": "twenty "}.get(y[:-2], "") if len(y) == 4 else "") + (ten[:-1] + "ies" if ten.endswith("y") else ten + "s")


def _english(t: str) -> str:
    sub = lambda pat, fn, flags=re.I: re.sub(pat, fn, t, flags=flags)
    t = sub(r"\b([\w.+-]+)@((?:[\w-]+\.)+\w+)", lambda m: f"{m[1].replace('.', ' dot ')} at {_domain(m[2], 'dot')}")
    t = sub(r"\blocalhost(?::(\d+))?", lambda m: "localhost" + (f" port {en_int(int(m[1]))}" if m[1] else ""))
    t = sub(_URL, lambda m: _url(m, "dot", "slash"))
    t = sub(_PATH, _file)
    # abbreviations
    for pat, word in ((r"\be\.g\.,?", "for example,"), (r"\bi\.e\.,?", "that is,"), (r"\betc\b\.?(?=\s+[a-z])", "et cetera"), (r"\betc\b", "et cetera"),
                      (r"\bvs\b\.?", "versus"), (r"\bapprox\b\.?", "about"), (r"\bDr\.", "Doctor"), (r"\bMr\.", "Mister"), (r"\bMrs\.", "Missus"),
                      (r"\bProf\.", "Professor"), (r"\bw/o\b", "without"), (r"\bw/(?=\s)", "with"), (r"\band/or\b", "and or"), (r"\bN/A\b", "not available"),
                      (r"\b(?:No\.|#)\s*(?=\d)|#(?=\d)", "number "), (r"\bJSON\b", "Jason"), (r"\bSQL\b", "sequel"), (r"\bmacOS\b", "Mac O S"), (r"\biOS\b", "i O S"),
                      (r"\b24/7\b", "twenty-four seven"), (r"\b(a|p)\.m\b\.?(?=\s*$)", r"\1m."), (r"\b(a|p)\.m\.?(?!\w)", r"\1m")):
        t = sub(pat, word)
    t = sub(r"\b(cmd|command|ctrl|control|opt|option|alt|shift)\s*\+\s*(?:(shift|opt|option|alt)\s*\+\s*)?(\w+)\b",
            lambda m: " ".join(_KEYS.get(k.lower(), k.lower() if len(k) > 1 else k.upper()) for k in m.groups() if k))
    # dates
    t = sub(rf"\b({_YEAR})-(\d\d)-(\d\d)(?:T[\d:.Z+]*)?\b", lambda m: _date_en(int(m[3]), int(m[2]), m[1]) if 1 <= int(m[2]) <= 12 else m[0])
    t = sub(rf"\b(\d{{1,2}})/(\d{{1,2}})/({_YEAR})\b", lambda m: _date_en(*d) if (d := _slash_date(m)) else m[0])
    t = sub(rf"\b({_MON_RE})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+({_YEAR})\b)?(?![:%]|\.\d)", lambda m: _date_en(int(m[2]), _mon(m[1]), m[3] or ""), re.A)
    t = sub(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MON_RE})\b(?:,?\s+({_YEAR})\b)?", lambda m: f"the {en_ordinal(int(m[1]))} of {_MON[_mon(m[2]) - 1]}"
            + (f", {en_year(int(m[3]))}" if m[3] else ""), re.A)
    t = re.sub(r"\bthe the\b", "the", t)
    t = sub(r"\b(room|gate|seat|flat|apartment|apt\.?|unit|suite|platform|terminal|block|building|floor|row|exit|bus|class|grade|section)\s+(\d{1,4})([a-z])\b",
            lambda m: f"{m[1]} {en_int(int(m[2]))} {m[3].upper()}")                                             # a room is not a billion
    t = sub(rf"\b({_YEAR})s\b|(?<=\bthe )'?([2-9]0)s\b|(?<=\bearly )([2-9]0)s\b|(?<=\blate )([2-9]0)s\b", lambda m: _decade(m[1] or m[2] or m[3] or m[4]))
    # times
    t = sub(r"\b(\d{1,2}):(\d\d):(\d\d)\b", lambda m: ", ".join(f"{en_int(int(v))} {_plural(u, str(int(v)))}" for v, u in zip(m.groups(), ("hour", "minute", "second")) if int(v)))
    clock = r"([01]?\d|2[0-4]):([0-5]\d)(?:\s*(am|pm))?\b"
    t = sub(rf"\b{clock}\s*(?:-|–|to)\s*{clock}", lambda m: f"{_hour_en(int(m[1]), int(m[2]), _PM.get((m[3] or '').lower(), '') or ('' if m[6] or int(m[1]) <= 12 else 'PM'))} to "
            f"{_hour_en(int(m[4]), int(m[5]), _PM.get((m[6] or '').lower(), ''))}")
    t = sub(rf"\b{clock}", lambda m: _hour_en(int(m[1]), int(m[2]), _PM.get((m[3] or "").lower(), "")))
    t = sub(r"\b(\d{1,2})\s*(am|pm)\b", lambda m: f"{en_int(int(m[1]))} {m[2].upper()}")
    # money, percent, units
    t = sub(rf"({_CUR})\s?({_NUM})(?:\s?(k|mn?|bn?|thousand|million|billion|trillion)\b)?", lambda m: _money(m[2], m[3] or "", m[1]))
    t = sub(rf"\b({_NUM})\s?(k|mn?|bn?|thousand|million|billion|trillion)?\s?({_CUR}|ريال|ر\.س)", lambda m: _money(m[1], m[2] or "", m[3]))
    t = sub(rf"\b({_NUM})\s*[-–]\s*({_NUM})(?=\s?%)", r"\1 to \2")
    t = sub(rf"(?<![\w.])-({_NUM})", r"minus \1")
    t = sub(rf"({_NUM})\s?%", lambda m: f"{en_num(m[1])} percent")
    t = sub(rf"\b({_NUM})\s*[-–]\s*({_NUM})\s?({_UNIT_RE})(?![\w/])", lambda m: f"{en_num(m[1])} to {en_num(m[2])} {_plural(_UNITS[m[3].lower()][0], m[2])}")
    t = sub(rf"\b(an? )({_NUM})[\s-]?({_UNIT_RE})(?=\s+[a-z])", lambda m: f"{m[1]}{en_num(m[2])} {_UNITS[m[3].lower()][0]}")   # "a 5 km run"
    t = sub(rf"\b({_NUM})\s?({_UNIT_RE})(?![\w/])", lambda m: m[0] if m[2] == "M" else f"{en_num(m[1])} {_plural(_UNITS[m[2].lower()][0], m[1])}")
    t = sub(rf"\b({_NUM})(k|m|b)\b", lambda m: f"{en_num(m[1])} {_SCALE[m[2].lower()]}")
    # versions, phone numbers, fractions, the rest of the numbers
    t = sub(r"\bv(?:ersion\s*)?(\d+(?:\.\d+)*)\b", lambda m: "version " + " point ".join(en_int(int(p)) for p in m[1].split(".")))
    t = sub(r"\b\d+(?:\.\d+){2,}\b", lambda m: " point ".join(en_int(int(p)) for p in m[0].split(".")) if m[0].count(".") == 2
            else " dot ".join(" ".join(_ONES[int(d)] for d in p) for p in m[0].split(".")))
    t = sub(r"(?<!\w)\+?\d{2,4}(?:[ -]\d{2,4}){2,}\b|(?<![\w.])(?:\+\d{9,14}|0\d{8,10})\b",
            lambda m: ("plus " if m[0][0] == "+" else "") + ", ".join(" ".join(_ONES[int(d)] for d in g) for g in _digit_groups(m[0])))
    t = sub(r"\b(\d+)\s*[x×]\s*(\d+)\b", lambda m: f"{en_year(int(m[1])) if 1000 < int(m[1]) < 10000 else en_int(int(m[1]))} by "
            f"{en_year(int(m[2])) if 1000 < int(m[2]) < 10000 else en_int(int(m[2]))}")
    t = sub(r"\b(\d+(?:\.\d+)?)[x×](?!\w)", lambda m: f"{en_num(m[1])} times")
    t = sub(r"\b(\d{1,3})(st|nd|rd|th)\b", lambda m: en_ordinal(int(m[1])))
    t = sub(r"\b1/2\b", "a half")
    t = sub(r"\b(1|3)/4\b", lambda m: "a quarter" if m[1] == "1" else "three quarters")
    t = sub(r"\b(\d+)/(\d+)\b", lambda m: f"{en_int(int(m[1]))} out of {en_int(int(m[2]))}")
    t = sub(rf"\b(in|since|by|from|until|till|of|year|after|before|during|to|Q[1-4]|{_MON_RE})\s+({_YEAR})\b(?!,\d|\.\d)", lambda m: f"{m[1]} {en_year(int(m[2]))}")
    t = sub(r"\b(\d{1,2})-(\d{1,2})\b", lambda m: f"{m[1]} {m[2]}" if int(m[1]) > int(m[2]) else f"{m[1]} to {m[2]}")   # a score, or a range
    t = sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " to ")
    t = sub(r"[~≈]\s*(?=\d)", "about ")
    t = sub(r"\b([A-Z])\.?(\d{3,})\b", lambda m: f"{m[1]} " + " ".join(_ONES[int(d)] for d in m[2]), re.A)      # H.264, A380
    t = sub(r"(?<=[A-Za-z])(?=\d)", " ")
    t = sub(r"(?<![\d.,])0\d+(?![\d.,]*\d)", lambda m: " ".join(_ONES[int(d)] for d in m[0]))                   # a PIN keeps its zeros
    t = sub(rf"{_NUM}", lambda m: en_num(m[0]))
    # symbols and names made of glued words
    for pat, word in ((r"\bC#", "C sharp"), (r"\s*&\s*", " and "), (r"\s*\+\s*", " plus "), (r"\s*=\s*", " equals "), (r"\s*[≥]\s*", " at least "), (r"\s*[≤]\s*", " at most "),
                      (r"\s*>\s*", " more than "), (r"\s*<\s*", " less than "), (r"(?<=\w)/(?=\w)", " or "), (r"@(?=\w)", "at "), (r"\w+\(\)", lambda m: _ident(m[0][:-2]))):
        t = re.sub(pat, word, t)
    t = re.sub(r"\b\w+_\w+\b", lambda m: _ident(m[0]), t)
    return t


def _date_ar(d: int, mon: int, y: str = "") -> str:
    return f"{ar_int(d)} {_MON_AR[mon - 1]}" + (f" {ar_int(int(y))}" if y else "")


def _hour_ar(h: int, m: int, half: str) -> str:
    if not half and (h > 12 or h == 0):
        half = "الليل" if h < 4 or h > 20 else "العصر" if h < 18 else "المسا"
        half = "الظهر" if h in (12, 13, 14) else half
    h = h % 12 or 12
    nxt = _AR_HOUR[h % 12 + 1]
    say = {0: _AR_HOUR[h], 15: _AR_HOUR[h] + " وربع", 20: _AR_HOUR[h] + " وثلث", 30: _AR_HOUR[h] + " ونص", 5: _AR_HOUR[h] + " وخمس", 10: _AR_HOUR[h] + " وعشر",
           25: _AR_HOUR[h] + " ونص إلا خمس", 35: _AR_HOUR[h] + " ونص وخمس", 40: nxt + " إلا ثلث", 45: nxt + " إلا ربع", 50: nxt + " إلا عشر", 55: nxt + " إلا خمس"}.get(m)
    return (say or f"{_AR_HOUR[h]} و{ar_int(m, True)} دقيقة") + (" " + half if half else "")


def _money_ar(n: str, scale: str, unit: str) -> str:
    big, small = _MONEY_AR[_MONEY[unit.lower()][0]]
    if scale:
        return f"{ar_num(n)} {_SCALE_AR[_SCALE.get(scale.lower(), scale.lower())][0]} {big}"
    whole, _, cents = n.replace(",", "").partition(".")
    c, w = int((cents + "0")[:2] or 0), int(whole or 0)
    if not c:
        return big if w == 1 else f"{ar_int(w, True)} {big}"
    tail = "نص" if c == 50 and w else f"{ar_int(c, True)} {small}"
    return f"{ar_int(w, True)} {big} و{tail}" if w else tail


_PER = {"شهر": "بالشهر", "الشهر": "بالشهر", "يوم": "باليوم", "اليوم": "باليوم", "سنة": "بالسنة", "أسبوع": "بالأسبوع", "ساعة": "بالساعة", "شخص": "للشخص", "ليلة": "لليلة"}
_NOT_A_THING = set("إلى من في على أو بس مليون مليار ألف بالمية فاصلة زائد".split()) | set(_MON_AR)


def _few(n: str, unit: str) -> str:
    """Three to ten of something: خمس درجات, not خمس درجة."""
    many = {"درجة": "درجات", "ساعة": "ساعات", "ثانية": "ثواني", "دقيقة": "دقايق"}
    head, sep, tail = unit.partition(" ")
    return many.get(head, head) + sep + tail if n.isdigit() and 3 <= int(n) <= 10 else unit


def _arabic(t: str) -> str:
    sub = lambda pat, fn, flags=re.I: re.sub(pat, fn, t, flags=flags)
    half = {"am": "الصبح", "pm": "المسا", "ص": "الصبح", "م": "المسا", "صباحا": "الصبح", "صباحاً": "الصبح", "مساء": "المسا", "مساءً": "المسا"}
    t = re.sub(r"(?<![\u0600-\u06FF])[ه]{3,}(?![\u0600-\u06FF])|ه{4,}", " ", t)          # written laughter is not read out
    t = re.sub(r"ـ+", "", t)
    t = sub(r"\b([\w.+-]+)@((?:[\w-]+\.)+\w+)", lambda m: f"{m[1]} آت {_domain(m[2], 'دوت').replace(' com', ' كوم')}", re.A)
    t = sub(_URL, lambda m: _url(m, "دوت", "سلاش").replace("دوت com", "دوت كوم"), re.A | re.I)
    t = sub(_PATH, lambda m: _file(m).replace(" dot ", " دوت "), re.A | re.I)
    # dates and times
    t = sub(rf"\b({_YEAR})-(\d\d)-(\d\d)\b", lambda m: _date_ar(int(m[3]), int(m[2]), m[1]) if 1 <= int(m[2]) <= 12 else m[0])
    t = sub(rf"\b(\d{{1,2}})/(\d{{1,2}})(?:/({_YEAR}))?\b", lambda m: _date_ar(d[0], d[1], d[2] or "") if (m[3] or int(m[1]) > 12) and (d := _slash_date(m)) else m[0])
    clock = r"\b([01]?\d|2[0-4]):([0-5]\d)(?:\s*(am|pm|صباحاً?|مساءً?|ص|م)(?!\w))?"
    t = sub(clock, lambda m: _hour_ar(int(m[1]), int(m[2]), half.get((m[3] or "").lower(), "")))
    t = sub(r"\b(\d{1,2})\s*(am|pm|صباحاً?|مساءً?|ص|م)(?!\w)", lambda m: _hour_ar(int(m[1]), 0, half[m[2].lower()]) if 1 <= int(m[1]) <= 12 else m[0])
    t = sub(r"الساعة\s+(\d{1,2})(?![\d:.,])", lambda m: "الساعة " + (_hour_ar(int(m[1]), 0, "") if int(m[1]) <= 24 else ar_int(int(m[1]))))
    # money, percent, units
    big = r"k|mn?|bn?|thousand|million|billion"
    t = sub(rf"({_CUR})\s?({_NUM})(?:\s?({big})\b)?", lambda m: _money_ar(m[2], m[3] or "", m[1]))
    t = sub(rf"\b({_NUM})\s?({big})?\s?({_CUR}|ريال(?:اً| سعودي)?(?!\w)|ر\.س\.?)", lambda m: _money_ar(m[1], m[2] or "", "ريال" if m[3].startswith("ر") else m[3]))
    t = sub(rf"({_NUM})\s*[-–]\s*({_NUM})(?=\s?%)", r"\1 إلى \2")
    t = sub(rf"(?<![\w.])-({_NUM})", r"ناقص \1")
    t = sub(rf"({_NUM})\s?%", lambda m: f"{ar_num(m[1])} بالمية")
    t = sub(rf"\b({_NUM})\s?({_UNIT_RE})(?![\w/])", lambda m: f"{ar_num(m[1], True)} {_few(m[1], _UNITS[m[2].lower()][1])}")
    t = sub(rf"\s*/\s*({'|'.join(_PER)})(?!\w)", lambda m: " " + _PER[m[1]])
    t = sub(rf"(?<![\d.,/:])1\s+([{AR}]{{3,}})(?!\w)", lambda m: m[0] if m[1] in _NOT_A_THING else f"{m[1]} {'وحدة' if m[1][-1] in 'ةه' else 'واحد'}")
    t = sub(r"(?<!\w)\+?\d{2,4}(?:[ -]\d{2,4}){2,}\b|(?<![\w.])(?:\+\d{9,14}|0\d{8,10})\b",
            lambda m: ("زائد " if m[0][0] == "+" else "") + "، ".join(" ".join(_AR1[int(d)] for d in g) for g in _digit_groups(m[0])))
    t = sub(r"\b\d+(?:\.\d+){2,}\b", lambda m: " دوت ".join(ar_int(int(p)) for p in m[0].split(".")))
    t = sub(r"\b1/2\b", "نص")
    t = sub(r"\b1/4\b", "ربع")
    t = sub(r"\b(\d+)/(\d+)\b", lambda m: f"{ar_int(int(m[1]))} من {ar_int(int(m[2]))}")
    t = sub(r"\b(\d{1,2})-(\d{1,2})\b", lambda m: f"{m[1]} {m[2]}" if int(m[1]) > int(m[2]) else f"{m[1]} إلى {m[2]}")
    t = sub(rf"({_NUM})\s*[-–]\s*(?={_NUM})", r"\1 إلى ")
    t = sub(rf"({_NUM})(?=\s+[{AR}]{{3,}})(?!\s+(?:إلى|من|في|على|أو|بس|دوت|فاصلة|بالمية|زائد|يناير|فبراير|مارس|أبريل|مايو|يونيو|يوليو|أغسطس|سبتمبر|أكتوبر|نوفمبر|ديسمبر))",
            lambda m: ar_num(m[1], True))
    t = sub(rf"{_NUM}", lambda m: ar_num(m[0]))
    for pat, word in ((r"\s*&\s*", " و "), (r"\s*\+\s*", " زائد "), (r"\s*=\s*", " يساوي "), (r"#(?=\w)", "رقم "), (r"(?<=\w)/(?=\w)", " أو "), (r"@", " آت ")):
        t = re.sub(pat, word, t)
    t = re.sub(r"\b[A-Za-z]+_\w+\b", lambda m: _ident(m[0]), t)
    return re.sub(rf",(?=\s*[{AR}])", "،", t)


def speakable(text: str, lang: str = "en") -> str:
    """The words she says for a written sentence; empty when there is nothing to say. `lang` is the
    voice; the words follow the language most of the sentence is in."""
    arabic = lang == "ar"
    t = _clean(text, arabic)
    pause = shown(text).rstrip()[-1:] in tuple(",،;؛:—")       # a clause: the voice must not fall as at an end
    if arabic:
        t = HAHA.sub(" ", t)                    # a written laugh stays on the screen: her Arabic is best without one
    if not _LETTER.search(re.sub(SOUND_TAGS, "", t)) and not (not arabic and re.search(SOUND_TAGS, t)):
        return ""
    mostly_ar = len(re.findall(rf"[{AR}]", t)) >= len(re.findall(r"[A-Za-z]", re.sub(rf"{_URL}|{_PATH}", "", t, flags=re.I)))
    t = _arabic(t) if arabic and mostly_ar else _english(t)
    t = re.sub(r'["*_~#^|<>•]', " ", t)
    t = re.sub(r"\s+([.,!?;:،؟؛])", r"\1", re.sub(r"\s+", " ", t)).strip(" ,،-")
    t = re.sub(r"([,،;:])(?:\s*[,،;:])+", r"\1", t)
    t = re.sub(r"[,،;:]\s*([.!?؟])", r"\1", t)
    t = re.sub(r"([!?؟])[.!?؟]+", r"\1", t).replace("!", ".")      # on the page it may stay; aloud it makes her jump
    if arabic:
        t = re.sub(r"^\s*[ا-ي]{0,1}\s*[،,]\s*", "", t)
    elif t[:1].islower():
        t = t[0].upper() + t[1:]
    if t and t[-1] not in ".!?؟]":
        t = t.rstrip(",،;؛: ") + (("،" if arabic and mostly_ar else ",") if pause else ".")
    return t


# ------------------------------------------------------------------------------------------- sound
def _db(x: float) -> float:
    return 20 * float(np.log10(max(float(x), 1e-9)))


def frames_db(a: np.ndarray, sr: int = SR, hop: float = 0.01) -> np.ndarray:
    """Loudness (dBFS) of every 10 ms."""
    h = max(1, int(sr * hop))
    n = len(a) // h
    if not n:
        return np.zeros(0, np.float32)
    return 10 * np.log10(np.mean(np.asarray(a[:n * h], np.float32).reshape(n, h) ** 2, axis=1) + 1e-12)


def speech_level(a: np.ndarray, sr: int = SR) -> float:
    """How loud the speech in it is: the frames within 20 dB of the loud ones, pauses left out."""
    e = frames_db(a, sr)
    if not e.size:
        return -90.0
    top = float(np.percentile(e, 95))
    loud = e[e > max(top - 20, -60)]
    return 10 * float(np.log10(np.mean(10 ** (loud / 10)))) if loud.size else -90.0


ONSET_DB, TAIL_DB = -50.0, -62.0       # measured on both voices: see tail()


def onset(a: np.ndarray, sr: int = SR) -> int | None:
    """Sample where the voice begins (40 ms before the first audible frame), None = all silence."""
    e = frames_db(a, sr)
    hot = np.flatnonzero(e > ONSET_DB)
    return max(0, int((hot[0] * 0.01 - 0.04) * sr)) if hot.size else None


def tail(a: np.ndarray, sr: int = SR) -> int:
    """Sample where the voice has really faded out. Soft endings ("yes", "stuff") live 25-40 dB under
    the speech; the old cut at 0.012 (-38 dBFS) removed them, this one follows them down to -62 dBFS."""
    e = frames_db(a, sr)
    hot = np.flatnonzero(e > TAIL_DB)
    return min(len(a), int((hot[-1] + 1) * 0.01 * sr) + int(0.04 * sr)) if hot.size else 0


def fade(a: np.ndarray, ms_in: float = 0, ms_out: float = 0, sr: int = SR) -> np.ndarray:
    a = np.array(a, np.float32)
    for ms, end in ((ms_in, False), (ms_out, True)):
        n = min(len(a), int(sr * ms / 1000))
        if n:
            ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(n, dtype=np.float32) / n)
            if end:
                a[-n:] *= ramp[::-1]
            else:
                a[:n] *= ramp
    return a


def soft_limit(a: np.ndarray, knee: float = 0.75, top: float = 0.97) -> np.ndarray:
    """The last guard: untouched under the knee, bent smoothly above it, never over `top`."""
    x = np.abs(a)
    if not x.size or float(x.max()) <= knee:
        return a
    room = top - knee
    return np.where(x > knee, np.sign(a) * (knee + room * np.tanh((x - knee) / room)), a).astype(np.float32)


def looping(a: np.ndarray, sr: int = SR) -> bool:
    """The voice is stuck: a drone, or the same stretch of sound again and again."""
    h = sr // 50
    n = len(a) // h
    if n < 75:
        return False
    spec = np.abs(np.fft.rfft(np.asarray(a[:n * h], np.float32).reshape(n, h) * np.hanning(h), axis=1))
    edges = np.unique(np.geomspace(2, min(spec.shape[1] - 1, int(5000 * h / sr)), 25).astype(int))
    f = np.log(np.add.reduceat(spec ** 2, edges, axis=1)[:, :-1] + 1e-7)
    e = np.log10(np.mean(np.asarray(a[:n * h]).reshape(n, h) ** 2, axis=1) + 1e-12) * 10
    f = f[e > np.percentile(e, 95) - 30]            # pauses look alike, that is no loop
    if len(f) < 75:
        return False
    f = f - f.mean(axis=0)
    f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-6
    if float(np.std(e[e > np.percentile(e, 95) - 30])) < 1.0:
        return True                                 # speech breathes; a drone does not
    for lag in range(10, len(f) - 50):
        if float(np.mean(np.sum(f[lag:] * f[:-lag], axis=1))) > 0.9:
            return True
    return False


def expected_seconds(spoken: str) -> float:
    """How long a sentence of this length takes her (measured: 13-19 characters a second)."""
    plain = re.sub(SOUND_TAGS, "", spoken)
    return 0.35 + 0.062 * len(plain) + 0.8 * len(re.findall(SOUND_TAGS, spoken))


def longest_allowed(spoken: str) -> float:
    return 2.0 * expected_seconds(spoken) + 1.2


def verdict(a: np.ndarray, spoken: str, sr: int = SR) -> str:
    """'' when the audio of a sentence is fine, otherwise what is wrong with it."""
    sec, want = len(a) / sr, expected_seconds(spoken)
    if speech_level(a, sr) < -48:
        return "silent"
    if sec > longest_allowed(spoken) - 0.05:
        return f"too long ({sec:.1f}s for {want:.1f}s of text)"
    if sec < 0.42 * want - 0.12:
        return f"too short ({sec:.1f}s for {want:.1f}s of text)"
    if looping(a, sr):
        return "repeating"
    return ""


def _weights(raw: str, lang: str) -> list[list]:
    """For every word on the screen: [how much time it takes compared with the others, does a pause follow]."""
    out, extra = [], 0.0
    for part in re.split(f"({SOUND_TAGS})", raw, flags=re.I):
        if re.fullmatch(SOUND_TAGS, part, re.I):
            extra += 13.0                                       # a laugh takes as long as a long word
            continue
        for word in shown(part).split():
            said = speakable(word, lang)
            letters = sum(c.isalnum() for c in said)
            pause = word.rstrip("\"')]*")[-1:] in tuple(",.;:!?،؟؛…-—")
            out.append([letters + 1.5 * len(said.split()) + 3 * pause if letters else 0.0, extra, pause])    # drawn out before a pause
            extra = 0.0
    return out


def word_times(raw: str, lang: str, sec: float, pcm: np.ndarray | None = None) -> list[float]:
    """When each word on the screen is heard, in seconds from the start of the sentence. Longer words take
    longer; the pauses that are really in the sound are matched with the commas and full stops, so an error
    cannot add up over a long sentence."""
    words, count = _weights(raw, lang), len(shown(raw).split())
    if len(words) != count:                                     # a tag inside a word or a link: without the tags then
        words = [[1.0 + len(w), 0.0, w[-1:] in ",.;:!?،؟"] for w in shown(raw).split()]
    if not words:
        return []
    begin, end, gaps = 0.04, max(sec - 0.08, 0.05), []
    if pcm is not None and len(pcm) > SR // 5:
        e = frames_db(pcm)
        loud = np.flatnonzero(e > speech_level(pcm) - 24)
        if loud.size:
            begin, end = loud[0] * 0.01, (loud[-1] + 1) * 0.01
            for a, b in zip(loud, loud[1:]):
                if b - a > 9:
                    gaps.append(((a + 1) * 0.01, b * 0.01))
    total = sum(w + x for w, x, _ in words) or 1.0
    talk = max(end - begin - sum(b - a for a, b in gaps), 0.05)
    at, edges = 0.0, []                                         # the end of every word in talking time, by weight alone
    for w, x, _ in words:
        at += (w + x) / total * talk
        edges.append(at)
    stops, quiet = [], 0.0                                      # the pauses in talking time
    for a, b in gaps:
        stops.append((a - begin - quiet, a, b))
        quiet += b - a
    places = [i for i, w in enumerate(words[:-1]) if w[2]]
    # which pause belongs to which comma: the cheapest pairing that keeps the order
    best = [[(0.0, ())] * (len(places) + 1) for _ in range(len(stops) + 1)]
    for i in range(1, len(stops) + 1):
        for j in range(len(places) + 1):
            skip = (best[i - 1][j][0] + min(0.9, 2 * (stops[i - 1][2] - stops[i - 1][1])), best[i - 1][j][1])
            best[i][j] = skip
            if j:
                pair = (best[i - 1][j - 1][0] + abs(edges[places[j - 1]] - stops[i - 1][0]), best[i - 1][j - 1][1] + ((i - 1, places[j - 1]),))
                best[i][j] = min(skip, pair, (best[i][j - 1][0] + 0.02, best[i][j - 1][1]))
    out, a0, w0, t0 = [], 0, 0.0, begin
    loose = {i for i in range(len(stops))} - {i for i, _ in best[-1][-1][1]}
    for i, last in (*best[-1][-1][1], (None, len(words) - 1)):  # between two sure points the words share the time
        to, after = (end, end) if i is None else stops[i][1:]
        inside = sorted(stops[k][1:] for k in loose if t0 <= stops[k][1] and stops[k][2] <= to)
        span, sum_w = to - t0 - sum(b - a for a, b in inside), sum(w + x for w, x, _ in words[a0:last + 1]) or 1.0
        for w, x, _ in words[a0:last + 1]:
            t = t0 + (w0 + x) / sum_w * span
            for a, b in inside:
                if t >= a - 0.02:
                    t += b - a
            out.append(round(max(t, out[-1] if out else 0.0), 3))
            w0 += w + x
        a0, w0, t0 = last + 1, 0.0, after
    return out


class Leveler:
    """Makes every sentence equally loud, in both languages, while it is still being made. It starts
    from what this voice usually needs and moves gently towards what this sentence turns out to be."""

    TARGET, PEAK = -22.0, 1.0

    def __init__(self, usual: float = -23.0) -> None:
        self.usual = usual      # usual speech level of this voice before correction
        self.begin()

    def begin(self) -> None:
        self.energy, self.count, self.gain, self.now = 0.0, 0.0, None, None

    def __call__(self, a: np.ndarray, sr: int = SR) -> np.ndarray:
        if not len(a):
            return a
        e = frames_db(a, sr)
        loud = e[e > self.usual - 18]
        self.energy += float(np.sum(10 ** (loud / 10)))
        self.count += len(loud)
        prior = 60.0                                            # the usual level weighs as much as 0.6 s of speech
        level = 10 * np.log10((self.energy + prior * 10 ** (self.usual / 10)) / (self.count + prior))
        want = 10 ** (float(np.clip(self.TARGET - level, -9, 12)) / 20)
        want = min(want, self.PEAK / max(float(np.max(np.abs(a))), 1e-6))
        start = self.gain if self.gain is not None else want
        n = min(len(a), int(0.03 * sr))
        ramp = np.full(len(a), want, np.float32)
        ramp[:n] = np.linspace(start, want, n, dtype=np.float32)
        self.gain = want
        return soft_limit(self._ride(a * ramp, e + 20 * float(np.log10(max(want, 1e-6))), sr))

    def _ride(self, a: np.ndarray, e: np.ndarray, sr: int) -> np.ndarray:
        """A hand on the fader: words that come out much louder or softer than the rest are brought halfway back, slowly
        enough that nobody hears it move, and never in a pause."""
        hop, gains = int(0.01 * sr), []
        for x in e:
            if x > self.TARGET - 16:
                self.now = x if self.now is None else self.now + (0.06 if x > self.now else 0.025) * (x - self.now)
            gains.append(float(np.clip(0.5 * (self.TARGET + 1.5 - (self.now if self.now is not None else self.TARGET + 1.5)), -4, 4)))
        at = (np.arange(len(gains)) + 0.5) * hop
        self.last = getattr(self, "last", gains[0] if gains else 0.0) if self.count > len(e) else (gains[0] if gains else 0.0)
        g = np.interp(np.arange(len(a)), np.concatenate([[0], at]), np.concatenate([[self.last], gains])) if gains else np.zeros(len(a))
        self.last = float(g[-1])
        return a * (10 ** (g / 20)).astype(np.float32)

    def end(self) -> None:
        if self.count > 50:
            self.usual = 0.8 * self.usual + 0.2 * 10 * float(np.log10(self.energy / self.count))
            self.usual = float(np.clip(self.usual, -32, -14))


class Pace:
    """Speaks a little faster or slower at the same pitch: 30 ms frames are laid down closer or wider,
    each one shifted by up to 10 ms so that its waveform continues the one before (WSOLA). At 0.9-1.12
    a single voice comes out clean. Works chunk by chunk."""

    N, HALF, SEEK, THIN = 1440, 720, 480, 4

    def __init__(self, rate: float) -> None:
        self.rate, self.buf, self.at = rate, np.zeros(0, np.float32), 0.0
        self.win = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(self.N) / self.N)).astype(np.float32)
        self.over, self.next = None, None       # second half of the last frame; where it would go on by itself

    def __call__(self, a: np.ndarray, last: bool) -> np.ndarray:
        if abs(self.rate - 1) < 0.01:
            return a
        self.buf = np.concatenate([self.buf, a])
        out, B = [], self.buf
        while int(self.at) + self.SEEK + self.N + self.HALF <= len(B):
            p = int(self.at)
            if self.next is not None:
                lo = max(0, p - self.SEEK)
                want = B[self.next:self.next + self.N:self.THIN]
                area = B[lo:p + self.SEEK + self.N:self.THIN]
                fit = np.correlate(area, want, "valid")
                power = np.convolve(area ** 2, np.ones(len(want), np.float32), "valid")
                p = lo + self.THIN * int(np.argmax(fit / np.sqrt(power + 1e-6)))
            frame = B[p:p + self.N] * self.win
            out.append(frame[:self.HALF] + self.over if self.over is not None else B[p:p + self.HALF])
            self.over, self.next = frame[self.HALF:], p + self.HALF
            self.at += self.HALF * self.rate
        if last:
            if self.over is not None:
                out.append(B[self.next:])       # the last frame simply runs on to the end
            else:
                out.append(B)
        else:
            cut = max(0, min(int(self.at) - self.SEEK, self.next if self.next is not None else 0))
            self.buf, self.at = B[cut:], self.at - cut
            self.next = None if self.next is None else self.next - cut
        return np.concatenate(out).astype(np.float32) if out else np.zeros(0, np.float32)


# ------------------------------------------------------------------------------------------- pipes
def send_frame(pipe, head: dict, pcm: np.ndarray | None = None) -> None:
    raw = b"" if pcm is None else np.asarray(pcm, "<f4").tobytes()
    if pcm is not None:
        head = {**head, "bytes": len(raw)}
    pipe.write(json.dumps(head, ensure_ascii=False).encode() + b"\n" + raw)
    pipe.flush()


def read_frames(pipe):
    """Yields (head, samples or None) until the other side closes."""
    while line := pipe.readline():
        try:
            head = json.loads(line)
        except ValueError:
            continue
        raw = pipe.read(head["bytes"]) if head.get("bytes") else b""
        yield head, (np.frombuffer(raw, "<f4") if "bytes" in head else None)


# ------------------------------------------------------------------------------------------- player
@dataclass
class Segment:
    """One sentence (or ready-made clip) in the player's queue."""
    key: str
    gap: float                      # seconds of quiet before it, counted from the end of the one before
    need: float = 0.0               # start only with this much sound in hand
    chunks: collections.deque = field(default_factory=collections.deque)
    held: int = 0                   # samples waiting in chunks
    played: int = 0
    closed: bool = False            # nothing more will be added
    started: bool = False
    starved: bool = False


class Mixer:
    """The sound of the next few milliseconds. No device, no clock: the callback asks for samples and
    gets samples, so every rule in here can be tested exactly."""

    FADE = int(0.008 * SR)          # stop: 8 ms, short enough to feel instant, long enough not to click
    DUCK, DOWN, UP = 0.55, 0.12, 0.4
    NEED, NEED_MAX = 0.4, 1.6      # a calm start: a little in hand before the first word, more after a gap
    MANNER = 0.4                    # seconds a change of volume takes: noticed only afterwards

    def __init__(self, tell: Callable[[dict], None] = lambda m: None) -> None:
        self.tell = tell
        self.lock = threading.Lock()
        self.line: collections.deque[Segment] = collections.deque()
        self.need = self.NEED       # grows when synthesis cannot keep up, shrinks again when it can
        self.quiet = 10 * SR        # samples of silence since the last sound
        self.gain = self.goal = 1.0         # ducking
        self.volume = self.volume_goal = 1.0
        self.wake = False           # fade in: the sound was interrupted by us, not by her

    # commands (any thread)
    def add(self, key: str, pcm: np.ndarray | None, last: bool, gap: float = 0.0) -> None:
        with self.lock:
            seg = next((s for s in self.line if s.key == key), None)
            if seg is None:
                seg = Segment(key, gap)
                self.line.append(seg)
            if pcm is not None and len(pcm):
                seg.chunks.append(np.asarray(pcm, np.float32))
                seg.held += len(pcm)
            seg.closed = seg.closed or last

    def drop(self, key: str) -> bool:
        """Take a sentence out again, if nobody has heard any of it yet."""
        with self.lock:
            seg = next((s for s in self.line if s.key == key), None)
            if seg is not None and seg.started:
                return False
            if seg is not None:
                self.line.remove(seg)
            return True

    def stop(self) -> dict:
        """Everything goes; what was sounding fades out in the next 8 ms."""
        with self.lock:
            seg = self.line[0] if self.line else None
            at = {"key": seg.key, "sec": seg.played / SR} if seg and seg.started else {"key": "", "sec": 0.0}
            sounding = seg and seg.started and not seg.starved and self.quiet == 0
            left = self._pull(seg, self.FADE) if sounding else np.zeros(0, np.float32)
            self.line.clear()
            if len(left):
                self.line.append(Segment("", 0.0, chunks=collections.deque([fade(left, 0, 8)]), held=len(left), closed=True, started=True))
            return at

    def duck(self, on: bool) -> None:
        self.goal = self.DUCK if on else 1.0

    def manner(self, volume: float) -> None:
        self.volume_goal = float(np.clip(volume, 0.4, 1.2))

    def left(self) -> float:
        return sum(s.held for s in list(self.line)) / SR

    # the audio thread
    @staticmethod
    def _pull(seg: Segment, n: int) -> np.ndarray:
        out = []
        while n > 0 and seg.chunks:
            c = seg.chunks[0]
            if len(c) <= n:
                out.append(seg.chunks.popleft())
            else:
                out.append(c[:n])
                seg.chunks[0] = c[n:]
            n -= len(out[-1])
            seg.held -= len(out[-1])
            seg.played += len(out[-1])
        return np.concatenate(out) if out else np.zeros(0, np.float32)

    def render(self, n: int) -> np.ndarray:
        out = np.zeros(n, np.float32)
        with self.lock:
            i = 0
            while i < n and self.line:
                seg = self.line[0]
                if not seg.started:
                    if not seg.closed and seg.held < self.need * SR:
                        break                                       # wait until it can play without stopping
                    wait = int(seg.gap * SR) - self.quiet
                    if wait > 0:
                        step = min(wait, n - i)
                        i += step
                        self.quiet += step
                        continue
                    seg.started = True
                    if seg.key:
                        self.tell({"ev": "on", "key": seg.key, "in": i / SR})
                    if not seg.closed:
                        self.need = max(self.NEED, self.need * 0.92)
                if seg.starved:
                    if not seg.closed and seg.held < self.need * SR:
                        break
                    seg.starved, self.wake = False, True
                    self.tell({"ev": "again", "key": seg.key, "at": round(seg.played / SR, 3), "pause": round(self.quiet / SR, 3)})
                spare = 0 if seg.closed else self.FADE              # always keep enough to end softly
                take = min(n - i, max(0, seg.held - spare))
                if take:
                    part = self._pull(seg, take)
                    if self.wake:
                        part, self.wake = fade(part, 5), False
                    out[i:i + take] = part
                    i += take
                    self.quiet = 0
                if i < n:
                    if seg.closed:
                        self.line.popleft()
                        if seg.key:
                            self.tell({"ev": "off", "key": seg.key, "in": i / SR})
                        continue
                    part = fade(self._pull(seg, min(seg.held, n - i)), 0, 8)     # synthesis is late: a soft pause, no click
                    out[i:i + len(part)] = part
                    seg.starved = True
                    self.need = min(self.NEED_MAX, self.need * 2 + 0.2)
                    self.tell({"ev": "dry", "key": seg.key, "need": round(self.need, 2)})
                    break
            self.quiet += n - i
        self.gain, a = self._slide(self.gain, self.goal, (1 - self.DUCK) / (self.DOWN if self.goal < self.gain else self.UP), n)
        self.volume, b = self._slide(self.volume, self.volume_goal, 0.8 / self.MANNER, n)
        return soft_limit(out * a * b)

    @staticmethod
    def _slide(now: float, goal: float, per_second: float, n: int):
        """The gain for the next n samples on its way to the goal, without a step anywhere."""
        if now == goal:
            return now, np.float32(now)
        steps = now + np.sign(goal - now) * per_second / SR * np.arange(1, n + 1)
        ramp = np.clip(steps, min(now, goal), max(now, goal)).astype(np.float32)
        return (goal if ramp[-1] == np.float32(goal) else float(ramp[-1])), ramp


def _default_output() -> int:
    """The Mac's current default output device (CoreAudio id), 0 if it cannot be read."""
    import ctypes
    import ctypes.util
    global _coreaudio
    try:
        _coreaudio
    except NameError:
        _coreaudio = ctypes.CDLL(ctypes.util.find_library("CoreAudio"))
    code = lambda s: int.from_bytes(s.encode(), "big")
    addr = (ctypes.c_uint32 * 3)(code("dOut"), code("glob"), 0)
    dev, size = ctypes.c_uint32(0), ctypes.c_uint32(4)
    err = _coreaudio.AudioObjectGetPropertyData(1, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(dev))
    return dev.value if err == 0 else 0


class Speakers:
    """One output stream that stays open and always follows the Mac's default output device. This
    process owns PortAudio alone: following a device means restarting it, which would kill anybody
    else's microphone in the same process."""

    BLOCK = 480         # 10 ms

    def __init__(self, render: Callable[[int], np.ndarray], log: Callable[[str], None]) -> None:
        import sounddevice as sd
        self.sd, self.render, self.log = sd, render, log
        self.busy: Callable[[bool], None] = lambda on: None
        self.stream, self.device, self.beat = None, -1, time.monotonic()
        self.latency, self.late, self.ahead = 0.0, 0, 0.0
        self.asleep, self.used = False, time.monotonic()

    def _callback(self, out, n, t, status) -> None:
        self.beat = time.monotonic()
        if status.output_underflow:
            self.late += 1
        ahead = t.outputBufferDacTime - t.currentTime
        self.ahead = ahead if 0 < ahead < 2 else self.latency       # when these samples leave the speaker
        out[:] = self.render(n)[:, None]

    def open(self) -> None:
        if self.stream is not None:
            try:
                self.stream.abort()
                self.stream.close()
            except Exception as e:      # the device is already gone
                self.log(f"closing the old output: {e}")
            self.stream = None
            self.sd._terminate()        # PortAudio only sees new devices after a restart
            self.sd._initialize()
        self.device = _default_output()
        info = self.sd.query_devices(kind="output")
        self.stream = self.sd.OutputStream(samplerate=SR, channels=min(2, info["max_output_channels"]), dtype="float32",
                                           blocksize=self.BLOCK, latency=0.02, callback=self._callback)
        self.stream.start()
        self.latency, self.beat = float(self.stream.latency), time.monotonic()
        self.log(f"speaking through {info['name']}, {self.latency * 1000:.0f} ms behind")

    REST = 30.0         # nobody has spoken for this long: the output is let go of. Open, it costs power all day and keeps the Mac awake

    def rest(self, idle: bool) -> None:
        now = time.monotonic()
        if not idle:
            self.used = now
        elif not self.asleep and self.stream is not None and now - self.used > self.REST:
            self.stream.stop()
            self.asleep = True

    def rouse(self) -> bool:
        """He has started to talk, or there is something to say. True when it had been asleep."""
        self.used = time.monotonic()
        if not self.asleep:
            return False
        self.asleep = False
        try:
            if _default_output() not in (0, self.device):
                self.open()
            else:
                self.beat = time.monotonic()
                self.stream.start()
                self.beat = time.monotonic()
        except Exception as e:                      # the device is gone: check() opens the one there is now
            self.log(f"the output did not come back ({e}): opening it again")
            self.device, self.beat = -1, time.monotonic()
        return True

    def check(self) -> bool:
        """Called a few times a second. True when the output had to be opened again."""
        if self.asleep:
            return False
        now = _default_output()
        stuck = self.stream is not None and time.monotonic() - self.beat > 0.6
        if self.stream is not None and not stuck and (now == self.device or now == 0):
            return False
        why = "no output yet" if self.stream is None else "the output stopped" if stuck else "the output device changed"
        self.log(why)
        self.busy(True)                 # opening can take many seconds on a busy Mac: that is not a hang
        try:
            self.open()
        except Exception as e:
            self.log(f"no sound output: {e}")
            self.stream, self.beat = None, time.monotonic()
            self.sd._terminate()
            self.sd._initialize()
        self.busy(False)
        return True


class FileSpeakers:
    """Stands in for the real thing in tests: a clock that writes what would have been heard."""

    def __init__(self, render, log, path: str, speed: float, latency: float = 0.0) -> None:
        self.render, self.path, self.speed, self.latency, self.late = render, path, speed, latency, 0
        self.ahead, self.t0 = latency, 0.0
        self.out: list[np.ndarray] = []

    def open(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        t0, done = time.monotonic(), 0
        self.t0 = t0
        while True:
            due = int((time.monotonic() - t0) * self.speed * SR)
            while done < due:
                self.out.append(self.render(480))
                done += 480
            time.sleep(0.002)

    def check(self) -> bool:
        return False

    def save(self) -> None:
        import soundfile as sf
        sf.write(self.path, np.concatenate(self.out or [np.zeros(1, np.float32)]), SR, subtype="FLOAT")


def player_main(args: list[str]) -> None:
    """`mouth.py --player [--file out.wav speed [latency]]`: frames in on stdin, events out on stdout."""
    sys.setswitchinterval(0.0005)       # the audio callback must never wait for a slice of Python
    out_lock, news = threading.Lock(), collections.deque()

    def say(**m) -> None:
        with out_lock:
            send_frame(sys.stdout.buffer, m)

    def heard(m: dict) -> None:         # rendered now, audible when the device has got to it: the text waits for that
        news.append((time.monotonic() + (out.ahead + m.pop("in", 0.0) if out else 0.0), m))

    out, mixer, call = None, Mixer(heard), threading.Event()
    also, wire = {}, socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    wire.setblocking(False)
    log = lambda s: say(ev="log", text=s)
    level = _OrbLevel()

    def render(n: int) -> np.ndarray:
        a = mixer.render(n)
        level.feed(a)
        for to in list(also.values()):               # to the others on the call (share.py); a lost packet is only a tick of silence there
            try:
                wire.sendto(to[1] + np.asarray(a, np.float32).tobytes(), ("127.0.0.1", to[0]))
            except OSError:
                pass
        return a

    k = args.index("--file") if "--file" in args else -1
    out = FileSpeakers(render, log, args[k + 1], *map(float, args[k + 2:])) if k >= 0 else Speakers(render, log)

    def commands() -> None:
        for m, pcm in read_frames(sys.stdin.buffer):
            op = m.get("op")
            try:
                while op in ("stop", "save"):       # answers never overtake what happened before them
                    say(**news.popleft()[1])
            except IndexError:
                pass
            if op in ("add", "wake"):
                call.set()
            if op == "add":
                mixer.add(m["key"], pcm, m.get("last", False), m.get("gap", 0.0))
            elif op == "stop":
                say(ev="stopped", n=m.get("n"), **mixer.stop())
            elif op == "duck":
                mixer.duck(m["on"])
            elif op == "also":
                also.pop(m.get("who", "call"), None)
                if m.get("port"):
                    also[m.get("who", "call")] = (int(m["port"]), bytes.fromhex(m["token"]))
            elif op == "manner":
                mixer.manner(m["volume"])
            elif op == "drop":
                say(ev="dropped", key=m["key"], ok=mixer.drop(m["key"]))
            elif op == "reopen" and isinstance(out, Speakers):
                out.device = -1         # as if the device had changed
            elif op == "save" and isinstance(out, FileSpeakers):
                out.save()
                say(ev="saved", t0=out.t0)
        os._exit(0)                     # the app is gone: so is her voice

    out.busy = lambda on: say(ev="opening", on=on)
    threading.Thread(target=commands, daemon=True).start()
    out.busy(True)
    try:
        out.open()
    except Exception as e:
        log(f"no sound output yet: {e}")
    out.busy(False)
    say(ev="ready")
    beat = check = 0.0
    while True:
        now = time.monotonic()
        try:
            if news[0][0] <= now:
                say(**news.popleft()[1])
                continue
        except IndexError:
            pass                        # none, or the other thread was quicker
        real = isinstance(out, Speakers)
        if call.is_set():
            call.clear()
            if real and out.rouse():
                mixer.wake = True
        if now - check > 0.25:
            check = now
            if real:
                out.rest(mixer.left() <= 0 and not also)
            if out.check():
                mixer.wake = True
        if now - beat > 0.5:
            beat = now
            say(ev="beat", left=round(mixer.left(), 2), late=out.late, latency=round(out.latency, 3))
        level.send()
        if news or not real:
            time.sleep(0.005)               # words to be shown at their moment
        elif out.asleep:
            call.wait(max(0.01, beat + 0.5 - time.monotonic()))        # only the sign of life is due; a word or a wake rings at once
        elif not mixer.line and not also and level.quiet():         # left() is 0 a moment before the last word is over, and its end is news
            call.wait(max(0.01, min(beat + 0.5, check + 0.25) - time.monotonic()))
        else:
            time.sleep(0.005)


class _OrbLevel:
    """Tells the orb how loud she is, 30 times a second, in step with what is heard (lip sync)."""

    def __init__(self) -> None:
        self.path, self.sock, self.sum, self.n = os.environ.get("OVERLAY_SOCK"), None, 0.0, 0
        self.last, self.ready, self.retry = 0.0, collections.deque(maxlen=4), 0.0

    def feed(self, a: np.ndarray) -> None:
        self.sum += float(np.dot(a, a))
        self.n += len(a)
        if self.n >= SR // 30:
            rms = (self.sum / self.n) ** 0.5
            self.sum, self.n = 0.0, 0
            self.ready.append(min(1.0, (rms / 0.11) ** 0.8))

    def quiet(self) -> bool:
        return not self.path or self.last < 0.01

    def send(self) -> None:
        if not self.path or not self.ready or time.monotonic() < self.retry:
            return
        v = self.ready.pop()
        self.ready.clear()
        if v < 0.01 and self.last < 0.01:
            return                      # silent: leave the orb to whoever else moves it (his own voice)
        self.last = v
        import socket
        try:
            if self.sock is None:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.settimeout(0.05)
                self.sock.connect(self.path)
            self.sock.sendall((json.dumps({"op": "level", "v": round(v, 3)}) + "\n").encode())
        except OSError:
            self.sock, self.retry = None, time.monotonic() + 1.0


# ------------------------------------------------------------------------------------------- acks
# Short things she says at once. Each kind has several, and none is ever used twice in a row.
ACKS = {
    "en": {"ok": ["Okay.", "Sure.", "Got it.", "Alright."],
           "on_it": ["Mm-hm.", "Ahh, okay.", "Oh, sure.", "Hmm, okay.", "Alright."],
           "hmm": ["Hmm.", "Ahh.", "Umm.", "Hmm, let me think.", "Oh, okay."],
           "yes": ["Yeah?", "Yes?", "What's up?"],
           "listening": ["Mm-hm.", "Go on.", "I'm listening."],
           "done": ["Done.", "All done.", "There you go.", "That's done."],
           "there": ["There.", "There you go.", "Better?", "Like that?", "Easy."],
           "stopped": ["Okay, stopped.", "Alright, stopping.", "Okay."],
           "wait": ["One second.", "Give me a second.", "Still on it."],
           "mhm": ["Mm-hm.", "Yeah.", "Mm.", "Uh-huh.", "Right."],
           "sorry": ["Oh, sorry, go on.", "Sorry, go ahead.", "Oh, sorry. Keep going."]},
    "ar": {"ok": ["تمام.", "طيب.", "حاضر.", "أوكي."],
           "on_it": ["أبشر.", "آه، طيب.", "إيه، أبشر.", "أها، طيب.", "من عيوني."],
           "hmm": ["آه.", "أها.", "إيه، طيب.", "آه، لحظة."],
           "yes": ["سم؟", "نعم؟", "هلا؟", "آمرني؟"],
           "listening": ["أسمعك.", "تفضل.", "إيه، كمّل."],
           "done": ["تم.", "خلاص، تم.", "جاهز.", "سويتها لك."],
           "there": ["كذا؟", "كذا أحسن.", "سهلة.", "هاه، زين كذا؟", "تفضل."],
           "stopped": ["طيب، وقفت.", "خلاص، وقفت.", "تمام، وقفت."],
           "wait": ["لحظة بس.", "ثانية وحدة.", "شوي بس."],
           "mhm": ["إيه.", "أيوه.", "طيب.", "صح.", "تمام."],
           "sorry": ["معليش، كمل كلامك.", "آسفة، تفضل كمل.", "آه، آسفة. كمل كلامك."]}}
ENGINES = {"en": "mlx-community/chatterbox-turbo-fp16", "ar": "~/.orbit/voices/saudi/model"}
ENGLISH = "~/.orbit/voices/english"         # the English model as install.py keeps it: the same voice in half the space
MAC_ARABIC = "Majed"        # the Mac's own Arabic voice speaks where the better one was not installed
MHM_DB, MHM_SEC = -9.0, 0.5     # a sound of listening: under his voice, and over before he notices it
DEFAULT_VOICE = "playful"
# her English voice comes with her, see voices/ABOUT.txt; without it the model speaks in its own plain one
OWN_ENGLISH = (Path(__file__).with_name("voices") / "ref-en.wav", "Okay, so, funny story. I was going through your notes this morning, and I found that list you made, like, two years ago? "
               "And honestly... half of it is done. You should be a little proud of that.")
RECIPE = 6          # change it when clips must be made again although the voice is the same


ACK_MOODS = {"sorry": "sorry", "mhm": "soft"}      # some clips sound better in another mood of hers, if it exists


def engine_for(lang: str) -> str:
    """The model of a language, or the name of the Mac's own Arabic voice when Orbit was installed without hers."""
    if lang == "ar" and not all((Path(ENGINES["ar"]).expanduser() / f).is_file() for f in ("t3.safetensors", "tokenizer.json")):
        return MAC_ARABIC
    return ENGINES[lang]


def fingerprint(lang: str, refs: dict) -> str:
    """Identifies the voice a clip was made with: model, voice files, and the phrases themselves."""
    h = hashlib.sha1(json.dumps([engine_for(lang), RECIPE, ACKS[lang]], ensure_ascii=False).encode())
    for mood in ("", *sorted(set(ACK_MOODS.values()))):
        if path := refs.get(mood, {}).get("path"):
            h.update(mood.encode() + Path(path).read_bytes())
    return h.hexdigest()[:10]


def brief(a: np.ndarray, hum: bool) -> np.ndarray | None:
    """A sound of listening, short: only its first part ("mm-hm, mm-hm" -> "mm-hm"), and a hum that goes on
    fades. A drawn-out word cannot be cut: None."""
    loud = np.flatnonzero(frames_db(a) > speech_level(a) - 22)
    if not loud.size:
        return None
    end = next((x + 1 for x, y in zip(loud, loud[1:]) if y - x > 9 and x - loud[0] > 22), loud[-1] + 1)
    if end - loud[0] > 100 * MHM_SEC + 10 and not hum:
        return None
    end = int(min((end * 0.01 + 0.05), MHM_SEC - 0.01) * SR)
    return fade(a[:end], 0, 160 if end < len(a) else 0)


def plain(text: str) -> str:
    """Only what can be heard, for comparing a transcript with the text."""
    text = re.sub(r"[\u064B-\u0652\u0640]", "", text.lower())
    text = text.translate(str.maketrans("أإآىةؤئ", "اااىهوي")).replace("ى", "ي")
    return " ".join(re.findall(r"\w+", text))


# ------------------------------------------------------------------------------------------- Mouth
class _Child:
    """A helper process: frames go in through a queue (so a stuck helper can never block her), frames
    come out through a callback."""

    def __init__(self, cmd: list[str], on_frame, on_exit, err) -> None:
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        self.out: queue.SimpleQueue = queue.SimpleQueue()
        self.born = self.beat = time.monotonic()
        self.gone = False
        threading.Thread(target=self._write, daemon=True).start()
        threading.Thread(target=self._read, args=(on_frame, on_exit), daemon=True).start()

    def send(self, pcm: np.ndarray | None = None, **head) -> None:
        self.out.put((head, pcm))

    def _write(self) -> None:
        try:
            while (item := self.out.get()) is not None:
                send_frame(self.proc.stdin, *item)
        except (OSError, ValueError):
            pass                        # it died: _read reports that

    def _read(self, on_frame, on_exit) -> None:
        for head, pcm in read_frames(self.proc.stdout):
            self.beat = time.monotonic()
            on_frame(self, head, pcm)
        on_exit(self, f"it ended with code {self.proc.wait()}")

    def kill(self) -> None:
        self.gone = True
        self.out.put(None)
        if self.proc.poll() is None:
            self.proc.kill()


@dataclass
class Piece:
    """One sentence on its way: new -> making -> made, and on -> off when it is heard."""
    raw: str
    text: str           # for the screen
    spoken: str         # for the voice
    lang: str
    gap: float
    n: int = 0
    tries: int = 0
    state: str = "new"
    pcm: list = field(default_factory=list)
    sent: int = 0
    ended: bool = False     # the player has been told that nothing more comes
    on: bool = False
    off: bool = False
    told: bool = False      # voice_piece has gone out
    on_at: float = 0.0
    asked: float = 0.0
    sec: float = 0.0
    breaks: list = field(default_factory=list)      # (second, how long): synthesis was late there
    refused: str = ""       # why the player was asked to give it back


@dataclass
class Reply:
    id: int
    lang: str
    ack: bool = False
    mood: str = ""
    split: Splitter = field(default_factory=Splitter)
    pieces: list[Piece] = field(default_factory=list)
    carry: str = ""         # text with nothing to say in it (an emoji), shown with the next sentence
    finished: bool = False
    started: bool = False
    fed: float = 0.0        # when the last words came in
    first_text: float = 0.0
    loading: float = 0.0    # seconds it has waited for a voice that was being loaded


_TURNS = re.compile(r"(?:anyway|also|now|so|but|by the way|oh|one more thing|either way|that said|speaking of|okay|alright|"
                    r"طيب|بس|على فكرة|وبعدين|المهم|بالمناسبة|وكمان|عموما|عموماً|صح)\b", re.I)


def breath(prev: Piece | None, raw: str, spoken: str) -> float:
    """The quiet before a sentence, as people leave it: none inside a phrase, a little between
    sentences, more after a question or before a new thought."""
    if prev is None:
        return 0.0
    if prev.spoken[-1:] in ",،":
        return 0.04
    if "\n" in prev.raw[-2:] or raw[:1] == "\n":
        return 0.38
    if prev.spoken[-1:] in "?؟" or _TURNS.match(spoken):
        return 0.3
    return 0.12 if len(prev.spoken) < 12 else 0.2         # "Hm. Let me see." belongs together


def _kernel(name: bytes, unknown: int) -> int:
    n, size = ctypes.c_int(unknown), ctypes.c_size_t(4)
    ctypes.CDLL(None).sysctlbyname(name, ctypes.byref(n), ctypes.byref(size), None, 0)
    return n.value


def free_memory() -> int:
    """Per cent of the memory macOS calls free. 100 when it does not say."""
    return _kernel(b"kern.memorystatus_level", 100)


def tight() -> bool:
    """macOS says that memory is short. There can still be 20 % free then, so both are asked."""
    return _kernel(b"kern.memorystatus_vm_pressure_level", 1) >= 2


def roomy(gb: float, percent: int) -> bool:
    """Room for something that is only kept ready. With 20 GB and more macOS's own number is enough; on a smaller Mac it is far too kind (hardware.fits)."""
    import hardware
    if free_memory() <= percent:
        return False
    return not 0 < hardware.this().memory < 20 or hardware.fits(gb) is not False


class Mouth:
    IDLE = 0.14             # a finished sentence without a space after it is spoken after this long
    PATIENCE = 0.30         # the first clause goes alone when the sentence is not whole by then
    AHEAD, AHEAD_SEC = 2, 14.0
    BEAT, LOADING, STUCK = 5.0, 90.0, 6.0
    PLAYER_BEAT = 3.0
    DUCK_MAX = 5.0          # nothing may keep her quiet for good
    REST, REST_FULL, REST_OFF = 1800.0, 600.0, 60.0         # nobody has talked for this long: her voice (2 GB) leaves the memory; on a full Mac; with her voice off
    LOST = 60.0             # an answer that found no voice for this long stays in writing. The time her voice loads does not count (LOADING at most)
    _looked = 0.0           # when the watch last looked
    late: tuple[int, str] = (0, "")     # the answer that stands there in writing because no voice is ready for it
    LATE = 2.5              # her answer is there and her voice is not: from here on he can read it, and hears it when the voice comes
    AR_REST = 600.0         # when the Mac is short of memory, the Arabic voice leaves after this long without Arabic
    others_load = staticmethod(lambda: False)       # app.py: the careful listener is loading. Both at once took 6.3 GB for a moment, one after the other 5.6
    AR_AHEAD = 5.0          # Arabic is loaded this long after English, so his first Arabic sentence doesn't wait 5 s for it
    AR_AGAIN, _ar_given = 300.0, -1e9       # given back because memory was short: not taken again by itself for this long. His Arabic brings it at once
    TIGHT = 25              # per cent of free memory below which that is not done
    FULL = 8                # the same for somebody who speaks Arabic with her: 0.6 GB is less trouble than seconds of silence
    ACKS_REST = 3.0         # a pause after every take
    ACKS_IDLE = 300.0       # clips are made only when nobody has talked for this long, and no take is begun before that again

    def __init__(self, emit: Callable[[dict], None], enabled: bool = True, *, home: Path = HOME, engine: list[str] | None = None,
                 player: list[str] | None = None, first: str = "en") -> None:
        self.emit, self._enabled, self.home, self.first = emit, enabled, Path(home), first
        self.engine_cmd = engine or [str(HOME / "tts-venv/bin/python"), "-u", str(HERE / "mouth_server.py")]
        self.player_cmd = [sys.executable, "-u", str(HERE / "mouth.py"), "--player", *(player or [])]
        self.lock = threading.RLock()
        self.line: collections.deque[Reply] = collections.deque()       # the first one is being spoken
        self.keys: dict[str, tuple[Reply, Piece]] = {}
        self.making: dict[str, float] = {}      # what the engine is busy with -> since when nothing moved
        self.ids, self.last_text = 0, ""
        self.engine: _Child | None = None
        self.player: _Child | None = None
        self.ready_langs: set[str] = set()
        self._en_ready, self._woken = 0.0, time.monotonic()        # just opened: he is about to talk
        self.coming: set[str] = set()           # voices the engine is loading
        self._load_at, self._load_most = time.monotonic(), {}      # when the loading last got on, and how long each voice may stand still in it (LOADING, doubled each time it was not enough)
        self._ar_used = 0.0
        self._speaks_ar = (self.home / "voices" / "arabic-spoken").exists()      # then her Arabic is kept ready
        self.asleep = False                     # her voice rests: out of the memory until somebody talks
        self.falls, self.restart_at, self.excused = 0, 0.0, False
        self._looked = time.monotonic()
        self._player_falls = 0
        self.last_sound, self.ducked = 0.0, 0.0
        self.latency, self._opening = 0.02, False
        self._tempo = {"en": 1.0, "ar": 1.0}    # her real length of a sentence / expected_seconds(): learned as she talks
        self.volume, self.pace, self.mood = 1.0, 1.0, ""
        self._stops, self._stop_n = {}, 0
        self._closed = False
        self._nums: dict = {"replies": 0, "redone": 0, "engine_restarts": 0, "player_restarts": 0, "dry": 0}
        self.voices = self._load_voices()       # language -> mood -> {"path", "text"}
        self._stamps = {lang: self._stamp(refs) for lang, refs in self.voices.items()}
        self._changing: dict = {}
        self._watched = 0.0
        self.clips: dict[str, dict[str, list]] = {"en": {}, "ar": {}}
        self.prints: dict[str, str] = {}
        self._last_clip: dict = {}
        self._wanted: dict[str, tuple[threading.Event, list]] = {}      # clips being made
        self._acks_try = {"en": 0.0, "ar": 0.0}
        self._news: queue.SimpleQueue = queue.SimpleQueue()
        self.home.mkdir(parents=True, exist_ok=True)
        from options import cut_log
        self._err = open(cut_log(self.home / "mouth.log"), "ab")
        for lang in ("en", "ar"):
            self._load_clips(lang)
        threading.Thread(target=self._announce, daemon=True).start()
        if enabled:
            self._start()
        threading.Thread(target=self._tick, daemon=True).start()

    # --- what others call
    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, on: bool) -> None:
        if on == self._enabled:
            return
        if not on:
            self.stop()
        self._enabled = on
        if on:
            self._start()

    def begin(self, lang: str | None = None, queue: bool = False) -> int:
        """A reply that arrives in pieces. It takes the place of what she is saying, unless queue=True."""
        if not queue:
            self._clear_for_new()
        with self.lock:
            self.ids += 1
            self.line.append(Reply(self.ids, lang or self.first, mood=self.mood))
            self.wake(lang or self.first)
            return self.ids

    def wake(self, lang: str = "en") -> None:
        """A reply is coming soon (he has started to talk, say): the GPU sleeps after some seconds of rest, and
        the first sentence after that would be 0.2-0.5 s later. Costs nothing when it is awake."""
        with self.lock:
            self._woken = time.monotonic()
            if self.asleep and self._enabled:
                self.asleep = False
                self._log("somebody talks: her voice comes back")
                self._start_engine()
            if self.player:
                self.player.send(op="wake")
            if self.engine and self._wanted:            # a clip being made in the background: he comes first
                self.engine.send(op="cancel")
            if self.engine and lang in self.ready_langs:
                self.engine.send(op="warm", lang=lang)
            self._need(lang)

    def _need(self, lang: str, hurry: bool = True) -> None:
        """English is always there. Arabic follows by itself when there is room, else the first time somebody speaks it: 0.6 GB."""
        if lang == "en":
            return
        self._ar_used = time.monotonic()
        if hurry and not self._speaks_ar:
            self._speaks_ar = True
            try:
                (self.home / "voices" / "arabic-spoken").touch()
            except OSError:
                pass
        if self.engine and "en" in self.ready_langs and lang not in self.ready_langs | self.coming:
            self.coming.add(lang)
            self._load_at = time.monotonic()
            self.engine.send(op="load", lang=lang, hurry=hurry)

    def feed(self, id: int, delta: str) -> None:
        with self.lock:
            r = self._reply(id)
            if r is None or r.finished or not delta:
                return                  # a reply that was stopped: the rest of its words are not hers any more
            r.fed = time.monotonic()
            r.first_text = r.first_text or r.fed
            for raw in r.split.push(delta):
                self._add(r, raw)
            self._work()

    def finish(self, id: int) -> None:
        with self.lock:
            r = self._reply(id)
            if r is None or r.finished:
                return
            r.finished = True
            for raw in r.split.flush():
                self._add(r, raw)
            self._work()
            self._settle(r)

    def say(self, text: str, queue: bool = False, lang: str | None = None) -> int:
        id = self.begin(lang or voice_lang(text, self.first), queue)
        self.feed(id, text)
        self.finish(id)
        return id

    def ack(self, kind: str, lang: str = "en") -> int:
        """A ready-made clip at once. 0 when she is already talking: two voices at a time help nobody."""
        with self.lock:
            if not self._enabled or any(not p.off for r in self.line for p in r.pieces):
                return 0
            self.wake(lang)             # the real answer follows
            return self._ack(kind, lang)

    also_to: tuple = (None, "")

    def also(self, port: int | None, token: str) -> None:
        """Her voice goes to the people on the call as well, or no longer."""
        with self.lock:
            self.also_to = (port, token)
            if self.player:
                self.player.send(op="also", port=port, token=token)

    tapped: tuple = (None, "")

    def tap(self, port: int | None, token: str) -> None:
        """Her own ears get what she says, to take it out of what the microphone hears (own_voice.py)."""
        with self.lock:
            self.tapped = (port, token)
            if self.player:
                self.player.send(op="also", who="ears", port=port, token=token)

    def duck(self, on: bool) -> None:
        with self.lock:
            self.ducked = time.monotonic() if on else 0.0
            if self.player:
                self.player.send(op="duck", on=on)

    def stop(self) -> dict:
        """Quiet now. Returns what was said, the sentence that was cut (and how much of it was heard),
        and what she had not got to yet."""
        with self.lock:
            cut, playing = list(self.line), any(p.pcm for r in self.line for p in r.pieces)
            self.line.clear()
            self.making.clear()
            if self.engine:
                self.engine.send(op="cancel")
            done = threading.Event()
            if self.player and (playing or self.ducked):
                self._stop_n += 1
                n = self._stop_n
                self._stops[n] = (done, {})
                self.player.send(op="stop", n=n)
                self.player.send(op="duck", on=False)
                self.ducked = 0.0
            else:
                n = 0
        where = {}
        if n:
            done.wait(0.12)             # normally 1-2 ms; the sound is already fading while we wait
            where = self._stops.pop(n)[1]
        with self.lock:
            out = self._account(cut, where)
            for r in cut:
                for p in r.pieces:
                    self.keys.pop(self._key(r, p), None)
                self._end(r, True)
        return out

    def speaking(self) -> bool:
        """From the moment there are words to say until the last one has sounded. False while a reply
        is open but everything in it has been said (she is working), and during an ack."""
        with self.lock:
            return self._enabled and any(not r.ack and (any(not p.off for p in r.pieces) or bool(r.split.buf.strip())) for r in self.line)

    def text(self) -> str:
        """All words of what she is saying now (after the end: of what she said last)."""
        with self.lock:
            full = [self._full(r) for r in self.line if r.pieces]
            self.last_text = " ".join(full) or self.last_text
            return self.last_text

    def manner(self, volume: float = 1.0, pace: float = 1.0, mood: str = "") -> None:
        """How she talks from now on: quieter when he whispers or it is late, quicker when he is in a
        hurry, in a mood that her voice has a clip for ("sorry", "soft", "happy"...). The volume slides
        at once, the pace changes with the next sentence, the mood with the next reply."""
        with self.lock:
            self.mood = mood
            self.volume, self.pace = float(np.clip(volume, 0.4, 1.2)), float(np.clip(pace, 0.9, 1.12))
            if self.player:
                self.player.send(op="manner", volume=self.volume)

    def stats(self) -> dict:
        return {**self._nums, "ready": sorted(self.ready_langs), "clips": {k: sum(map(len, v.values())) for k, v in self.clips.items()},
                "voices": self.voices}

    def set_voice(self, lang: str, path: str, transcript: str = "") -> bool:
        """Switch the voice file of one language while running (path="" is the model's built-in English
        voice). Moods come along when the folder of the file has a voice.json. The app keeps the choice
        in settings.json (voice_en, voice_ar), which is read at the start."""
        path = str(Path(path).expanduser()) if path else ""
        if (not path and lang != "en") or (path and not Path(path).is_file()):
            self._log(f"no voice file for {lang}: {path or 'none given'}; keeping the voice she has")
            return False
        with self.lock:
            self._use_voice(lang, self._refs(lang, {"path": path, "text": transcript}))
        return True

    def ready(self) -> bool:
        """She can really speak, or there is no point in waiting for it any longer."""
        return not self._enabled or self.asleep or {"en", self.first} <= self.ready_langs or self.falls >= 3

    def close(self) -> None:
        self._closed = True
        for c in (self.engine, self.player):
            if c:
                c.kill()

    # --- from text to pieces
    def _reply(self, id: int) -> Reply | None:
        return next((r for r in self.line if r.id == id and not r.ack), None)

    @staticmethod
    def _key(r: Reply, p: Piece) -> str:
        return f"{r.id}.{p.n}.{p.tries}"

    @staticmethod
    def _full(r: Reply) -> str:
        return shown(" ".join([p.text for p in r.pieces] + [r.carry + r.split.buf]))

    def _add(self, r: Reply, raw: str) -> None:
        lang = voice_lang(raw, r.lang)
        spoken = speakable(raw, lang)
        raw, r.carry = r.carry + raw, ""
        if not spoken:
            r.carry = raw
            return
        r.pieces.append(Piece(raw, shown(raw), spoken, lang, breath(r.pieces[-1] if r.pieces else None, raw, spoken), n=len(r.pieces)))

    def _timing(self, p: Piece) -> dict:
        """How long this sentence sounds and when each word on the screen comes. Exact lengths as soon as
        the whole sound is there, before that an estimate."""
        if p.state == "made":
            pcm, sec = np.concatenate(p.pcm) if p.pcm else None, p.sec
        else:
            pcm, sec = None, max(p.sec + 0.1, expected_seconds(p.spoken) * self._tempo[p.lang] / self.pace)
        words, late = word_times(p.raw, p.lang, sec, pcm), 0.0
        for at, pause in p.breaks:
            words = [w + pause if w >= at + late else w for w in words]
            late += pause
        return {"secs": round(sec + late, 3), "words": [round(w, 3) for w in words]}

    def _retime(self, r: Reply, p: Piece) -> None:
        if r in self.line and p.told and not p.off and not r.ack:
            self._news.put({"ev": "voice_time", "id": r.id, "piece": p.n, **self._timing(p)})

    def _show(self, r: Reply, text: str, last: bool | None = None, p: Piece | None = None) -> None:
        """This sentence is being heard now. `last` can only be known once the reply is complete."""
        if r.ack:
            return                      # an "mm-hm" is not a turn: nobody is told
        first, r.started = not r.started, True
        if first:
            self._news.put({"ev": "voice_start", "id": r.id})
        if text:
            if last is None:
                last = r.finished and not r.carry and all(p.told for p in r.pieces)
            self._news.put({"ev": "voice_piece", "id": r.id, "text": text, "first": first, "last": last,
                            **({"piece": p.n, **self._timing(p)} if p else {"secs": 0.0, "words": []})})

    def _end(self, r: Reply, cut: bool, **more) -> None:
        """Exactly one voice_end for every reply that was heard; none for one that never began."""
        if r.started and not r.ack:
            r.started = False
            self._news.put({"ev": "voice_end", "id": r.id, "cut": cut, **more})

    def _announce(self) -> None:
        while True:
            m = self._news.get()
            try:
                self.emit(m)
            except Exception as e:
                self._log(f"a listener failed on {m['ev']}: {e!r}")

    # --- moving pieces along (always with the lock)
    def _work(self) -> None:
        """Give the engine the next sentences and the player whatever is ready, in order."""
        if not self._enabled:                       # muted: the words still reach the screen
            for r in self.line:
                for p in r.pieces:
                    if not p.told:
                        p.told = p.on = p.off = True
                        self._show(r, p.text)
            return
        if self.engine and self.engine.gone is False:
            ahead = self._left()
            for r in self.line:
                for p in r.pieces:
                    if p.state == "new" and p.lang in self.ready_langs and len(self.making) < self.AHEAD and ahead < self.AHEAD_SEC:
                        key = self._key(r, p)
                        p.state, p.asked = "making", time.monotonic()
                        self.keys[key], self.making[key] = (r, p), p.asked
                        self.engine.send(op="speak", key=key, text=p.spoken, lang=p.lang, seed=1000 * r.id + 10 * p.n + 7 * p.tries,
                                         lead=round(self._left(), 2), pace=self.pace, mood=r.mood or tone(p.raw))
                    elif p.state == "new":
                        if p.lang not in self.ready_langs:
                            self._need(p.lang)
                        break           # never out of order
        if self.player:
            for r in self.line:
                for p in r.pieces:
                    key = self._key(r, p)
                    if p.off:
                        continue
                    while p.sent < len(p.pcm):
                        self.player.send(p.pcm[p.sent], op="add", key=key, gap=p.gap)
                        p.sent += 1
                    if p.state != "made":
                        return          # the next one waits: this one may still have to be made again
                    if not p.ended:
                        p.ended = True
                        self.player.send(op="add", key=key, gap=p.gap, last=True)

    def _left(self) -> float:
        """Seconds of finished speech that are still to be heard."""
        now = time.monotonic()
        return sum(max(0.0, p.sec - (now - p.on_at if p.on else 0.0)) for r in self.line for p in r.pieces if p.pcm and not p.off)

    def _settle(self, r: Reply) -> None:
        """Ends a reply once every sentence of it has been heard."""
        if r.finished and r in self.line and all(p.off for p in r.pieces):
            self.last_text = self._full(r) or self.last_text
            if r.carry or not r.started:
                text, r.carry = shown(r.carry), ""
                self._show(r, text, True)
            self.line.remove(r)
            self._end(r, False)
            self._nums["replies"] += not r.ack
            self._work()

    def _clear_for_new(self) -> None:
        with self.lock:
            head = self.line[0] if self.line else None
            if head is None:
                return
            if head.ack and not all(r.ack for r in self.line):      # let the "on it" finish, drop what waits behind it
                rest = [r for r in self.line if not r.ack]
                for r in rest:
                    self.line.remove(r)
                    for p in r.pieces:
                        key = self._key(r, p)
                        if self.keys.pop(key, None) and self.player:
                            self.player.send(op="drop", key=key)
                        self.making.pop(key, None)
                    self._end(r, True)
                if self.engine:
                    self.engine.send(op="cancel")
                return
            if head.ack:
                return
        self.stop()

    def _account(self, cut: list[Reply], where: dict) -> dict:
        said, current, rest, heard = [], "", [], ""
        for r in cut:
            if r.ack:
                continue
            for p in r.pieces:
                if p.off:
                    said.append(p.text)
                elif p.on and not current:
                    total = p.sec if p.state == "made" and p.sec else max(p.sec, expected_seconds(p.spoken))
                    at = max(0.0, where.get("sec", 0.0) - self.latency) if where.get("key") == self._key(r, p) else 0.0
                    if where and not where.get("key") or at > total - 0.15:
                        said.append(p.text)         # only its fading end was missing
                        continue
                    at += sum(pause for second, pause in p.breaks if at > second)
                    current, starts = p.text, self._timing(p)["words"] + [total]
                    heard = " ".join(w for w, end in zip(current.split(), starts[1:]) if end <= at + 0.05)
                else:
                    rest.append(p.text)
            rest.append(shown(r.carry + r.split.buf))
        join = lambda parts: " ".join(x for x in parts if x)
        return {"said": join(said), "current": current, "rest": join(rest), "heard": heard}

    # --- the two processes
    def _log(self, text: str) -> None:
        print(f"[voice] {text}", flush=True)

    def _start(self) -> None:
        with self.lock:
            if self.player is None:
                self._start_player()
            if self.engine is None:
                self.asleep, self._woken = False, time.monotonic()
                self._start_engine()

    def _start_engine(self) -> None:
        self.ready_langs.clear()
        self.coming.clear()
        self.making.clear()
        self._load_at = time.monotonic()
        try:
            self.engine = _Child(self.engine_cmd, self._from_engine, self._engine_gone, self._err)
        except OSError as e:
            self.engine, self.restart_at = None, time.monotonic() + 30
            self._log(f"the voice engine cannot start: {e}; trying again in 30 s")
            return
        self.engine.send(op="init", voices=self.voices, first=self.line[0].lang if self.line else self.first)

    def _start_player(self) -> None:
        try:
            self.player = _Child(self.player_cmd, self._from_player, self._player_gone, self._err)
        except OSError as e:
            self.player = None
            self._log(f"the player cannot start: {e}")
            self._revive_later(0.0)
            return
        self._opening = True
        self.player.send(op="manner", volume=self.volume)
        if self.also_to[0]:
            self.player.send(op="also", port=self.also_to[0], token=self.also_to[1])
        if self.tapped[0]:
            self.player.send(op="also", who="ears", port=self.tapped[0], token=self.tapped[1])

    def _engine_gone(self, child: _Child, why: str) -> None:
        with self.lock:
            if self._closed or child is not self.engine:
                return
            child.kill()
            now = time.monotonic()
            self.falls = self.falls + 1 if now - child.born < 25 else 1
            wait = [0.2, 1, 3, 10][min(self.falls, 4) - 1] if self.falls < 6 else 30
            self.engine, self.restart_at = None, now + wait
            self.ready_langs.clear()
            self.coming.clear()
            self.making.clear()
            self._nums["engine_restarts"] += 1
            left = 0
            for r in self.line:
                for p in r.pieces:
                    if p.state in ("making", "checking"):
                        left += 1
                        self._again(r, p)
            self._log(f"engine lost ({why}): starting it again" + (f", {left} unfinished sentence(s) will be spoken" if left else ""))

    def _player_gone(self, child: _Child, why: str) -> None:
        with self.lock:
            if self._closed or child is not self.player:
                return
            child.kill()
            self._nums["player_restarts"] += 1
            self._log(f"player lost ({why}): starting it again")
            for done, _ in self._stops.values():
                done.set()
            for r in self.line:                     # what was in its queue goes in again
                for p in r.pieces:
                    p.sent, p.ended = 0, False
            self.player = None
            self._revive_later(time.monotonic() - child.born)

    def _revive_later(self, lived: float) -> None:
        """At once after the first two falls (2 s when it died at once), then after 2, 4, 8, 16, 30 s, until one lasts."""
        n = self._player_falls = self._player_falls + 1 if lived < 25 else 1
        wait = max(2.0 if lived < 2 else 0.0, 0.0 if n < 3 else min(2.0 ** (n - 2), 30.0))
        if not wait:
            return self._revive_player()
        t = threading.Timer(wait, self._revive_player)
        t.daemon = True                             # nobody waits for it when she is closed
        t.start()

    def _revive_player(self) -> None:
        with self.lock:
            if self.player is None and not self._closed and self._enabled:
                self._start_player()
                self._work()

    def _again(self, r: Reply, p: Piece) -> None:
        """Back to the start of the line with this sentence, under a new key and with another seed."""
        old = self._key(r, p)
        self.keys.pop(old, None)
        self.making.pop(old, None)
        if self.player and p.sent:                  # what the player has of it ends softly
            self.player.send(op="add" if p.on else "drop", key=old, last=True)
        p.tries += 1
        p.state, p.pcm, p.sent, p.ended, p.on, p.sec, p.refused, p.breaks = "new", [], 0, False, False, 0.0, "", []

    def _from_engine(self, child: _Child, m: dict, pcm) -> None:
        with self.lock:
            if child is not self.engine:
                return
            ev, key = m.get("ev"), m.get("key", "")
            if ev == "ready":
                self.ready_langs.add(m["lang"])
                if m["lang"] == "en":
                    self._en_ready = time.monotonic()
                self.coming.discard(m["lang"])
                self._load_most.pop(m["lang"], None)
                self._load_at = time.monotonic()
                if m["lang"] == "en" and self.first != "en":
                    self._need(self.first)
                self._log(f"{'English' if m['lang'] == 'en' else 'Arabic'} voice ready" + (f" after {time.monotonic() - child.born:.1f} s" if m["lang"] == "en" else ""))
            elif ev == "beat":
                if m.get("moving"):                 # tokens are coming, just no sound yet
                    self._load_at = time.monotonic()
                    for k in self.making:
                        self.making[k] = time.monotonic()
                return
            elif ev == "voice":
                self._log(f"{m['lang']} voice " + ("switched" if m["ok"] else f"not usable ({m.get('why')}): she keeps the one she had"))
                if not m["ok"]:
                    self.voices[m["lang"]] = m["now"]
                    self._stamps[m["lang"]] = self._stamp(m["now"])
                    self._load_clips(m["lang"])
            elif ev == "log":
                self._log(m["text"])
            elif key in self._wanted:               # a take for the acks
                event, chunks = self._wanted[key]
                if ev == "pcm":
                    chunks.append(pcm)
                else:
                    if m.get("why"):
                        chunks.clear()
                    event.set()
            elif key in self.keys:
                r, p = self.keys[key]
                now = time.monotonic()
                self.making = {k: now for k in self.making}
                if ev == "pcm" and p.state == "making":
                    if not p.pcm:
                        self._nums[f"first_chunk_{p.lang}"] = round(now - p.asked, 3)
                    p.pcm.append(pcm)
                    p.sec += len(pcm) / SR
                elif ev == "end":
                    self.making.pop(key, None)
                    self._judge(r, p, m.get("why", ""))
            else:
                self.making.pop(key, None)
            self._work()

    def _judge(self, r: Reply, p: Piece, why: str) -> None:
        """A sentence came back whole. If it sounds broken it is made again, once, unless he already hears it."""
        why = why or ("" if p.pcm else "silent")
        if not why or p.tries:
            if why:
                self._log(f"still {why} on the second try: {p.text[:50]!r}")
            p.state = "made"
            if p.pcm and not why:
                real = p.sec / expected_seconds(p.spoken) * self.pace
                self._tempo[p.lang] += 0.25 * (float(np.clip(real, 0.6, 1.6)) - self._tempo[p.lang])
            self._retime(r, p)
            if not p.pcm:                           # a moment of silence, so that its text still comes in its turn
                p.pcm, p.sec = [np.zeros(SR // 20, np.float32)], 0.05
            return
        self._nums["redone"] += 1
        self._log(f"broken audio ({why}), making it again: {p.text[:50]!r}")
        if p.on:
            p.state = "made"                        # too late to take back; the engine has already cut it short
            self._retime(r, p)
        elif p.sent and self.player:
            p.state, p.refused = "checking", why
            self.player.send(op="drop", key=self._key(r, p))
        else:
            self._again(r, p)

    def _from_player(self, child: _Child, m: dict, _pcm) -> None:
        with self.lock:
            if child is not self.player:
                return
            ev = m.get("ev")
            if ev == "opening":
                self._opening = m["on"]
            elif ev == "stopped":
                done, where = self._stops.get(m.get("n"), (None, None))
                if done:
                    where.update(m)
                    done.set()
            elif ev == "beat":
                self.latency = m.get("latency", self.latency)
            elif ev == "log":
                self._log(m["text"])
            elif ev == "ready":
                self._work()
            elif ev == "dry":
                self._nums["dry"] += 1
                self._log(f"synthesis fell behind, waiting for {m['need']} s of sound before going on")
            elif ev in ("on", "off", "again", "dropped") and m["key"] in self.keys:
                r, p = self.keys[m["key"]]
                if r not in self.line:
                    p.on, p.off = True, p.off or ev == "off"        # stopped meanwhile: only the bookkeeping
                elif ev == "on":
                    p.on, p.on_at = True, time.monotonic()
                    self.last_sound, self.excused = p.on_at, False
                    if not r.started and not r.ack and r.first_text:
                        self._nums[f"first_sound_{p.lang}"] = t = round(time.monotonic() - r.first_text, 3)
                        self._log(f"first sound {t:.2f} s after the first word ({p.lang})")
                    if not p.told:
                        p.told = True
                        self._show(r, p.text, p=p)
                elif ev == "again":
                    p.breaks.append((m["at"], m["pause"]))
                    self._retime(r, p)
                elif ev == "off":
                    self.last_sound = time.monotonic()
                    p.off, p.pcm = True, []
                    self.keys.pop(m["key"])
                    self._settle(r)
                elif p.state == "checking":
                    if m["ok"]:
                        self._again(r, p)
                    else:
                        p.state = "made"
                    self._work()

    # --- the watch
    def _tick(self) -> None:
        while not self._closed:
            with self.lock:
                try:
                    busy = self._look(time.monotonic())
                except Exception as e:              # the watchdog itself must survive anything
                    self._log(f"watchdog: {e!r}")
                    busy = False
            time.sleep(0.02 if busy else 0.08)

    def _nap(self, now: float) -> None:
        """Two gigabytes for a voice that has nothing to say. It is back in 3 seconds, and starts coming at the first sound he makes."""
        if self.engine is None or self.line or self.making or self._wanted or self.coming or "en" not in self.ready_langs:
            return
        idle = now - max(self.last_sound, self._woken, self._en_ready)
        if idle < self.REST_OFF or idle < (self.REST_OFF if not self._enabled else self.REST if roomy(1.0, 39) else self.REST_FULL):
            return
        self.asleep, child, self.engine = True, self.engine, None
        self.ready_langs.clear()
        child.kill()
        self._log(f"nobody has talked for {idle / 60:.0f} min: her voice leaves the memory")

    def mb(self) -> float:
        import hardware
        got = hardware.of(self.engine.proc.pid) if self.engine else None
        return got[0] if got else 0.0

    def used(self, lang: str = "") -> float:
        """time.monotonic() of the last time her voice, or this language of it, was needed."""
        return self._ar_used if lang == "ar" else max(self.last_sound, self._woken, self._en_ready)

    def in_use(self) -> bool:
        return bool(self.line or self.making or self._wanted or self.coming)

    def has(self, lang: str) -> bool:
        return self.engine is not None and lang in self.ready_langs

    def give_back(self, lang: str = "") -> None:
        """The Mac is short of memory (keeper.py). "ar": only that voice; "": all of it. The first sound he makes brings it back."""
        with self.lock:
            if self.engine is None or self.in_use():
                return
            if lang == "ar":
                if "ar" in self.ready_langs and self.first == "en":
                    self.ready_langs.discard("ar")
                    self._ar_given = time.monotonic()
                    self.engine.send(op="unload", lang="ar")
                return
            self.asleep, child, self.engine = True, self.engine, None
            self.ready_langs.clear()
        child.kill()

    def _written(self, now: float) -> None:
        """An answer that waits for her voice is shown; the writing goes away as soon as it sounds, or is called off."""
        head = next((r for r in self.line if not r.ack), None)
        if head and (not head.pieces or any(p.on for p in head.pieces) or now - max(self.last_sound, head.first_text) <= self.LATE):
            head = None
        new = (head.id, " ".join(p.text for p in head.pieces)) if head else (0, "")
        if new != self.late:
            self.late = new
            self._news.put({"ev": "voice_late", "id": new[0], "text": new[1]})

    def _look(self, now: float) -> bool:
        passed, self._looked = now - self._looked, now
        self._written(now)
        if now - self._watched > 4:
            self._nap(now)
        if self.asleep and not self.line:
            self._watched = now
            return False
        if self.asleep and self._enabled:
            self.wake(self.line[0].lang)
        if not self._enabled:
            self._watched = now if now - self._watched > 4 else self._watched
            return False
        for r in list(self.line):
            if r.finished or not r.fed or not r.split.buf.strip():
                continue
            waited, buf = now - r.fed, r.split.buf.rstrip()
            digit = len(buf) > 1 and buf[-1] == "." and buf[-2].isdigit()       # "3." may be the start of 3.5
            if waited > self.IDLE * (3 if digit else 1) and r.split.ended():
                for raw in r.split.flush():
                    self._add(r, raw)
                self._work()
            elif not r.pieces and now - r.first_text > self.PATIENCE and (clause := r.split.early()):
                self._add(r, clause)
                self._work()
        if self.ducked and now - self.ducked > self.DUCK_MAX:
            self._log("still ducked with nobody asking for it: back to full voice")
            self.duck(False)
        e, loaded = self.engine, "en" in self.ready_langs and not self.coming      # while a model loads, everything may take longer
        if e is None:
            if now >= self.restart_at:
                self._start_engine()
        elif now - e.beat > (self.BEAT if loaded else self.LOADING):
            self._engine_gone(e, f"no sign of life for {now - e.beat:.0f} s")
        elif self.making and now - min(self.making.values()) > (self.STUCK if loaded else self.LOADING / 3):
            self._engine_gone(e, "stuck on a sentence")
        elif not loaded and now - self._load_at > max(self._load_most.get(k, self.LOADING) for k in self.coming or {"en"}):
            for k in self.coming or {"en"}:         # it beats, but its voice never gets ready: a new one is better than silence. A Mac that is only slow gets twice the time next
                self._load_most[k] = 2 * self._load_most.get(k, self.LOADING)
            self._engine_gone(e, f"it lives, but no voice got ready in {now - self._load_at:.0f} s")
        if self.player and now - self.player.beat > (20.0 if self._opening else self.PLAYER_BEAT):
            self._player_gone(self.player, "no sign of life")
        sounding = any(p.on and not p.off for r in self.line for p in r.pieces)
        for r in self.line:
            todo = next((p for p in r.pieces if not p.off), None)
            if sounding:
                r.loading = 0.0                     # the clock of what waits starts again with every sound
            elif todo and e and todo.lang not in self.ready_langs and self.falls < 3:      # an engine that keeps falling is not loading
                r.loading += passed
        head = next((r for r in self.line if r.pieces and not r.ack), None)
        if head and not any(p.on and not p.off for p in head.pieces):
            waiting = next((p for p in head.pieces if not p.off), None)
            since = max(self.last_sound, head.first_text)
            if waiting and not self.excused and now - since > 1.5 and not self.line[0].ack:
                self.excused = True                 # she says that it takes a moment instead of just being silent
                self._ack("wait", head.lang, only_clip=True)
            if waiting and now - since - min(head.loading, self.LOADING) > self.LOST:
                self._log(f"gave up speaking after {self.LOST:.0f} s without an engine: {waiting.text[:60]!r}")
                self.line.remove(head)
                self._show(head, " ".join(p.text for p in head.pieces if not p.told))
                self._end(head, True, lost=True)
        if e and "ar" in self.ready_langs and not self.line and not self._wanted and self.first == "en" and now - self._ar_used > self.AR_REST \
                and free_memory() < (self.FULL if self._speaks_ar else self.TIGHT):
            self.ready_langs.discard("ar")
            e.send(op="unload", lang="ar")
            self._log("nobody speaks Arabic at the moment: its voice leaves the memory")
        if now - self._watched > 4:
            self._watched = now
            if e and "en" in self.ready_langs and not self.line and "ar" not in self.ready_langs | self.coming and now - self._en_ready > self.AR_AHEAD and not self.others_load() \
                    and now >= self._ar_given + self.AR_AGAIN and (roomy(1.1, self.FULL + 7) if self._speaks_ar else roomy(5.0, self.TIGHT + 15)) and not tight():
                self._need("ar", hurry=False)
            self._watch_voices()
        if not self.line and now - max(self.last_sound, self._woken) > self.ACKS_IDLE and not health.strained():
            for lang in ("en", "ar"):
                if not self.clips[lang] and lang in self.ready_langs and now >= self._acks_try[lang]:
                    self._acks_try["en"] = self._acks_try["ar"] = now + 600        # one language at a time; again later if it fails
                    threading.Thread(target=self._make_clips, args=(lang,), daemon=True).start()
                    break
        return bool(self.line)

    # --- voices and ready-made clips
    def _refs(self, lang: str, base: dict) -> dict:
        """The reference clips of one language: "" is her normal voice, the others are moods of it."""
        refs = {"": {"path": base["path"], "text": base.get("text", "")}}
        if base["path"]:
            f = Path(base["path"]).with_name("voice.json")
            try:
                for mood, langs in json.loads(f.read_text()).get("moods", {}).items():
                    if Path(langs.get(lang, {}).get("path", "")).is_file():
                        refs[mood] = {"path": langs[lang]["path"], "text": langs[lang].get("text", "")}
            except FileNotFoundError:
                pass
            except Exception as e:
                self._log(f"{f} is not readable, no moods: {e!r}")
        return refs

    def _load_voices(self) -> dict:
        """The voice he chose (settings.json), else the default one, else what she had before that."""
        folder = self.home / "voices"
        read = lambda f: x if f.exists() and isinstance(x := json.loads(f.read_text()), dict) else {}
        old = {"en": {"path": str(OWN_ENGLISH[0]) if OWN_ENGLISH[0].is_file() else "", "text": OWN_ENGLISH[1]}, "ar": {"path": str(folder / "saudi" / "ref-ar.wav") if engine_for("ar") != MAC_ARABIC else ""}}
        try:
            chosen, default = read(self.home / "settings.json"), read(folder / DEFAULT_VOICE / "voice.json")
        except ValueError as e:
            self._log(f"the voice settings are not readable: {e}")
            chosen, default = {}, {}
        out = {}
        for lang in ("en", "ar"):
            for base in (chosen.get(f"voice_{lang}"), default.get(lang), old[lang]):
                if base and not (isinstance(base, dict) and isinstance(base.get("path"), str) and isinstance(base.get("text", ""), str)):
                    self._log(f"the settings for her {lang} voice make no sense, so she takes the next one")
                    continue
                if base and (not base["path"] or Path(base["path"]).is_file()):
                    break
                if base:
                    self._log(f"her {lang} voice file is missing: {base['path']}")
            out[lang] = self._refs(lang, base)
        return out

    def _use_voice(self, lang: str, refs: dict) -> None:
        self.voices[lang], self._stamps[lang] = refs, self._stamp(refs)
        self._load_clips(lang)
        self._acks_try[lang] = 0.0
        if self.engine:
            self.engine.send(op="voice", lang=lang, refs=refs)

    @staticmethod
    def _stamp(refs: dict) -> tuple:
        out = []
        for ref in refs.values():
            if ref["path"]:
                for f in (Path(ref["path"]), Path(ref["path"]).with_name("voice.json")):
                    try:
                        out.append((str(f), f.stat().st_mtime_ns, f.stat().st_size))
                    except OSError:
                        out.append((str(f), 0, 0))
        return tuple(sorted(set(out)))

    def _watch_voices(self) -> None:
        """Her voice files were improved while she runs: take them over, once they have stopped changing."""
        for lang in ("en", "ar"):
            now = self._stamp(self.voices[lang])
            if now != self._stamps[lang]:
                if now == self._changing.get(lang) and all(size for _, _, size in now if size or _.endswith("wav")):
                    self._log(f"her {lang} voice files have changed: using the new ones")
                    self._use_voice(lang, self._refs(lang, self.voices[lang][""]))
                self._changing[lang] = now

    def _load_clips(self, lang: str) -> None:
        """Only clips made with exactly the voice she has now count."""
        self.clips[lang] = {}
        try:
            self.prints[lang] = fingerprint(lang, self.voices[lang])
            folder = self.home / "acks" / f"{lang}-{self.prints[lang]}"
            if not (folder / "index.json").exists():
                return
            for c in json.loads((folder / "index.json").read_text())["clips"]:
                pcm = np.frombuffer((folder / c["file"]).read_bytes()[44:], "<i2").astype(np.float32) / 32767
                if c["kind"] == "mhm":
                    pcm = pcm * 10 ** (MHM_DB / 20)
                self.clips[lang].setdefault(c["kind"], []).append((c["text"], pcm))
        except Exception as e:
            self._log(f"ready-made clips ({lang}) not usable: {e}")

    def _ack(self, kind: str, lang: str, only_clip: bool = False) -> int:
        have = self.clips[lang].get(kind, [])
        if not have and only_clip:
            return 0
        texts = [t for t, _ in have] or ACKS[lang].get(kind) or ACKS[lang]["ok"]
        last = self._last_clip.get(lang)
        text = random.choice([t for t in texts if t != last and t != self._last_clip.get((kind, lang))] or [t for t in texts if t != last] or texts)
        self._last_clip[lang] = self._last_clip[kind, lang] = text
        self.ids += 1
        r = Reply(self.ids, lang, ack=True, finished=True)
        p = Piece(text, text, speakable(text, lang), lang, 0.0)
        pcm = next((c for t, c in have if t == text), None)
        if pcm is not None:                         # without a clip the engine says it: a little later, same voice
            p.state, p.pcm, p.sec = "made", [pcm], len(pcm) / SR
        r.pieces.append(p)
        self.keys[self._key(r, p)] = (r, p)
        self.line.appendleft(r)
        self._work()
        return r.id

    def _take(self, key: str, text: str, lang: str, seed: int) -> np.ndarray | None:
        """One quiet take of a clip; real speech always goes first."""
        while True:
            with self.lock:
                if self._closed:
                    return None
                free = self.engine and not self.line and time.monotonic() - max(self.last_sound, self._woken) > self.ACKS_IDLE and not health.strained()
                if free:
                    event, chunks = self._wanted[key] = (threading.Event(), [])
                    self.engine.send(op="speak", key=key, text=speakable(text, lang), lang=lang, seed=seed, mood=ACK_MOODS.get(key.split(".")[2], ""))
            if free:
                event.wait(12)
                with self.lock:
                    self._wanted.pop(key, None)
                return np.concatenate(chunks) if chunks and event.is_set() else None
            time.sleep(min(0.5, self.ACKS_IDLE / 4 + 0.01))

    def _make_clips(self, lang: str) -> None:
        """Several takes of every phrase, the careful listener hears them, the best take of each is kept."""
        import wave
        mark = self.prints[lang]
        folder, work = self.home / "acks" / f"{lang}-{mark}", self.home / "acks" / f".making-{lang}-{mark}"
        self._log(f"making the quick answers in her {lang} voice")
        try:
            work.mkdir(parents=True, exist_ok=True)
            takes: dict[str, tuple] = {}
            for kind, texts in ACKS[lang].items():
                for i, text in enumerate(texts):
                    for t in range(6 if kind == "mhm" else 2):     # the shortest ones go wrong most often
                        name = f"{lang}-{kind}-{i}-{t}.wav"
                        if (work / name).exists():      # made before she was closed: go on from there
                            try:
                                with wave.open(str(work / name)) as w:
                                    takes[name] = (kind, text, np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767)
                                continue
                            except (wave.Error, EOFError):
                                pass
                        a = self._take(f"clip.{lang}.{kind}.{i}.{t}", text, lang, 31 * i + 7 * t + 5)
                        time.sleep(self.ACKS_REST)      # nobody waits for these: leave the Mac some air
                        if mark != self.prints[lang]:
                            return              # the voice changed again meanwhile
                        if a is None or verdict(a, speakable(text, lang)):
                            continue
                        if kind == "mhm" and (a := brief(a, "mm" in text.lower())) is None:
                            continue
                        a = soft_limit(a * 10 ** (float(np.clip(Leveler.TARGET - speech_level(a), -9, 9)) / 20))
                        takes[name] = (kind, text, a)
                        with wave.open(str(work / name), "wb") as w:
                            w.setparams((1, 2, SR, 0, "NONE", ""))
                            w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
            subprocess.run([str(HOME / "ears-venv/bin/python"), str(HERE / "second_server.py"), "--check-clips", str(work)], stdout=self._err, stderr=self._err, timeout=300)
            heard = json.loads((work / "heard.json").read_text())
            keep = choose_takes(takes, heard)
            if not keep:
                raise RuntimeError("no take was good enough")
            for f in work.glob("*.wav"):
                if f.name not in {c["file"] for c in keep}:
                    f.unlink()
            (work / "heard.json").unlink()
            (work / "index.json").write_text(json.dumps({"voice": self.voices[lang], "print": mark, "clips": keep}, ensure_ascii=False, indent=1))
            work.rename(folder)
            with self.lock:
                self._load_clips(lang)
            self._log(f"{len(keep)} quick answers ready ({lang})")
        except Exception as e:
            self._log(f"quick answers ({lang}) not made: {e!r}; she says them live until then")
        with self.lock:
            other = "ar" if lang == "en" else "en"
            self._acks_try[other] = 0.0


WORDLESS = re.compile(r"(?i)\W*(?:h+m+|a+h+|u+m+|m+(?:\W?h?m+)*)\W*")        # sounds that a listener for words writes nothing down for


def choose_takes(takes: dict[str, tuple], heard: dict[str, str]) -> list[dict]:
    """The best take of each phrase: right words first, then an ordinary length. A phrase whose words
    never come out right is left out, as long as its kind has others."""
    import difflib
    best: dict[tuple, tuple] = {}
    for name, (kind, text, a) in takes.items():
        same = difflib.SequenceMatcher(None, plain(text), plain(heard.get(name, ""))).ratio()
        if not heard.get(name) and WORDLESS.fullmatch(text):
            same = 0.7                              # its length and loudness were checked when it was made
        sec = len(a) / SR
        score = same - 0.25 * abs(np.log(sec / expected_seconds(text))) - 0.02 * abs(speech_level(a) - Leveler.TARGET)
        if kind == "mhm":                           # a sound of listening must be over at once
            score -= 3 * max(0.0, sec - MHM_SEC)
        if (kind, text) not in best or score > best[kind, text][0]:
            best[kind, text] = (float(score), same, name, sec, a, heard.get(name, ""))
    out = []
    fine = lambda kind, b: b[1] >= 0.6 and (kind != "mhm" or b[3] <= MHM_SEC)
    for (kind, text), b in best.items():
        score, same, name, sec, a, words = b
        if fine(kind, b) or not any(k == kind and fine(k, x) for (k, _), x in best.items()):
            out.append({"kind": kind, "text": text, "file": name, "sec": round(sec, 2), "level": round(speech_level(a), 1), "heard": words, "match": round(same, 2)})
    return out


def her_voices(home: Path = HOME) -> dict:
    """The voices she speaks with now, for a program that makes sound without her (film.py)."""
    m = object.__new__(Mouth)
    m.home, m._log = home, lambda _: None
    return m._load_voices()


if __name__ == "__main__":
    if "--player" in sys.argv:
        player_main(sys.argv)
