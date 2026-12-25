"""The keyboards of this Mac: which key makes which letter, and switching between Arabic and English like a person does.

macOS answers these questions only on a program's first thread, and her tools run on others. So this file is also a little program of
its own: one line in ("ar", "en", "back", "map", "now"), one line out. It puts the keyboard back when it ends, however it ends."""
from __future__ import annotations

import json
import re
import select
import subprocess
import sys
import threading
import time
from pathlib import Path

ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
US = {c: i for i, c in enumerate("asdfhgzxcv\0bqweryt123465=97-80]ou[ip\0lj'k;\\,/nm.") if c != "\0"} | {"`": 50}      # key -> its number on an American keyboard
# Shortcuts lie on these as on an American one (macOS gives an Arabic keyboard Latin letters while Cmd is held). Others are asked about.
LIKE_US = {"U.S.", "ABC", "British", "Australian", "Arabic", "Arabic PC", "ArabicPC"}


class Unknown(LookupError):
    """The active keyboard gives no answer. On a French one the American place of Cmd+A is Cmd+Q, so no guess is made."""


def pieces(text: str) -> list[tuple[str, str]]:
    """[(language, words)] in typing order. Blanks, figures and signs stay with what came before them, as a hand would do."""
    out: list[list[str]] = []
    for c in text:
        lang = "ar" if ARABIC.match(c) and not c.isdigit() else "en" if LATIN.match(c) else ""
        if out and (not lang or out[-1][0] in ("", lang)):
            out[-1][1] += c
            out[-1][0] = out[-1][0] or lang
        else:
            out.append([lang, c])
    return [(a or "en", b) for a, b in out]


class Keyboards:
    """Used from her hands. Without a helper, or without that keyboard on this Mac, letters are sent as they are: always right,
    only without the switch."""

    def __init__(self, cmd: list[str] | None = None) -> None:
        self.cmd = cmd or [sys.executable, str(Path(__file__).resolve())]
        self.proc, self.maps, self._lock, self.now = None, {}, threading.Lock(), ""

    def _say(self, word: str) -> dict:
        with self._lock:
            try:
                if self.proc is None or self.proc.poll() is not None:
                    self.proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                    self.proc.stdin.write("map\n")
                    self.proc.stdin.flush()
                    self.maps = self._answer(10.0)
                self.proc.stdin.write(word + "\n")
                self.proc.stdin.flush()
                return self._answer(3.0)
            except (OSError, ValueError):
                return {}

    def _answer(self, most: float) -> dict:
        if not select.select([self.proc.stdout], [], [], most)[0]:
            self.proc.kill()                            # it hangs: the next question gets a new one
            raise OSError("no answer")
        return json.loads(self.proc.stdout.readline() or "{}")

    def use(self, lang: str) -> bool:
        if self.now != lang:
            self.now = lang if self._say(lang).get("ok") else ""
        return self.now == lang

    def back(self) -> None:
        if self.now:
            self._say("back")
        self.now = ""

    def key(self, lang: str, letter: str) -> tuple[int, bool] | None:
        """(key, with shift) that writes this letter on that keyboard."""
        k = self.maps.get(lang, {}).get(letter)
        return (k[0], bool(k[1])) if k else None


# ---- shortcuts ---------------------------------------------------------------------------------------------------------
# A key press is sent as the number of a key, and macOS makes the letter of it with the keyboard that is active: key 0 is A on an
# American keyboard and Q on a French one, where Cmd+A would become Cmd+Q.
_helper = Keyboards()                       # one for the whole program; nothing runs before it is needed
_plain: tuple | None = None                 # the keyboards of this Mac, once it is known that shortcuts lie on all of them as on an American one
_rest = 0.0                                 # no answer came: until then the American places are used


def enabled() -> tuple[str, ...]:
    """The keyboards switched on in this Mac's settings, from the settings themselves: a few microseconds. () = unknown."""
    try:
        from CoreFoundation import CFPreferencesAppSynchronize, CFPreferencesCopyAppValue
        CFPreferencesAppSynchronize("com.apple.HIToolbox")
        rows = CFPreferencesCopyAppValue("AppleEnabledInputSources", "com.apple.HIToolbox") or ()
        return tuple(str(r.get("KeyboardLayout Name") or r.get("Bundle ID") or "?") for r in rows if r.get("InputSourceKind") != "Non Keyboard Input Method")
    except Exception:  # noqa: BLE001 - then the helper is asked
        return ()


def layout() -> dict:
    """The keyboard that is active now: {"cmd": {letter: key}, "plain": {letter: [key, shift]}}, or {} when the American places are right.
    Asked for every shortcut, because he may have switched it a moment ago; not at all when it makes no difference on this Mac."""
    global _plain, _rest
    his = enabled()
    if his and (his == _plain or LIKE_US.issuperset(his)) or time.monotonic() < _rest:
        return {}
    said = _helper._say("now")
    if not said:
        _rest = time.monotonic() + 5
    elif said.get("same"):
        _plain = his
    return {} if not said or said.get("same") else said


def warm() -> None:
    """The helper needs a moment to start: not in the middle of the first shortcut."""
    if not LIKE_US.issuperset(enabled() or ("?",)):
        threading.Thread(target=layout, daemon=True).start()


def place(letter: str, cmd: bool = True) -> tuple[int, bool] | None:
    """(key, with shift) for this letter or sign on the active keyboard, with Cmd held or without. None = where an American keyboard has it."""
    if len(letter) != 1:
        return None
    if not (now := layout()):
        if cmd and time.monotonic() < _rest and letter.lower() in US and not LIKE_US.issuperset(enabled() or ("?",)):
            raise Unknown("which key makes this letter on his keyboard is not known at the moment, so the shortcut was not pressed")
        return None
    held, plain = now.get("cmd") or {}, now.get("plain") or {}
    if not cmd and letter in plain:
        return plain[letter][0], bool(plain[letter][1])
    if letter in held:
        return held[letter], False
    if letter in plain and not letter.isdigit():        # Cmd+/ is Cmd+Shift+7 on a German one; a French Cmd+1 stays on the key of the 1
        return plain[letter][0], bool(plain[letter][1])
    return None


def written(code: int) -> str:
    """The other way round: what this key writes with Cmd held. "" = as on an American keyboard."""
    return next((c for c, k in (layout().get("cmd") or {}).items() if k == code), "")


# ---- the little program ------------------------------------------------------------------------------------------------
def _carbon() -> dict:
    import objc
    from Foundation import NSBundle
    d: dict = {}
    b = NSBundle.bundleWithPath_("/System/Library/Frameworks/Carbon.framework")
    objc.loadBundleFunctions(b, d, [("TISCreateInputSourceList", b"@@B"), ("TISCopyCurrentKeyboardInputSource", b"@"),
                                    ("TISCopyCurrentKeyboardLayoutInputSource", b"@"),
                                    ("TISGetInputSourceProperty", b"@@@"), ("TISSelectInputSource", b"i@")])
    objc.loadBundleVariables(b, d, [(n, b"@") for n in ("kTISPropertyInputSourceID", "kTISPropertyUnicodeKeyLayoutData", "kTISPropertyInputSourceLanguages")])
    return d


def _letters(data: bytes, held: int = 0) -> dict[str, list]:
    """letter -> [key, shift] of one keyboard layout; held = 1: while Cmd is down."""
    import ctypes
    c = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    kind, buf = c.LMGetKbdType() & 0xFF, ctypes.create_string_buffer(data, len(data))
    out: dict[str, list] = {}
    for shift in (0, 1):
        for code in range(51):
            dead, n, chars = ctypes.c_uint32(0), ctypes.c_ulong(0), (ctypes.c_uint16 * 8)()
            if c.UCKeyTranslate(buf, ctypes.c_uint16(code), ctypes.c_uint16(0), ctypes.c_uint32(held + 2 * shift), ctypes.c_uint32(kind), ctypes.c_uint32(1),
                                ctypes.byref(dead), ctypes.c_ulong(8), ctypes.byref(n), chars) == 0 and n.value == 1 and chars[0] >= 32:
                out.setdefault(chr(chars[0]), [code, shift])
    return out


def described(data: bytes) -> dict:
    """What place() needs to know of one layout."""
    held, plain = {c: k for c, (k, up) in _letters(data, 1).items() if not up}, _letters(data)
    return {"cmd": held, "plain": plain, "same": all(held.get(c) == k for c, k in US.items())}


def main() -> None:
    from background import no_icon
    no_icon()                               # else a rocket jumps in his Dock whenever she types
    from Foundation import NSDate, NSRunLoop
    d = _carbon()
    get = lambda s, k: d["TISGetInputSourceProperty"](s, d[k])
    name = lambda s: str(get(s, "kTISPropertyInputSourceID") or "")
    now = lambda: d["TISCopyCurrentKeyboardInputSource"]()
    boards: dict = {}
    for s in d["TISCreateInputSourceList"](None, False) or []:
        langs = [str(x) for x in get(s, "kTISPropertyInputSourceLanguages") or []]
        if not name(s).startswith("com.apple.keylayout.") or not langs or get(s, "kTISPropertyUnicodeKeyLayoutData") is None:
            continue
        for lang in ("ar", "en"):
            if langs[0].split("-")[0] == lang:
                boards.setdefault(lang, s)
    his, mine, known = None, "", {}

    def about(s) -> dict:
        if name(s) not in known:
            known[name(s)] = described(bytes(get(s, "kTISPropertyUnicodeKeyLayoutData")))
        return known[name(s)]

    def active() -> dict:
        """The active layout. "same" only if every keyboard he can switch to has its shortcuts in the American places."""
        s = d["TISCopyCurrentKeyboardLayoutInputSource"]()
        every = [x for x in d["TISCreateInputSourceList"](None, False) or [] if get(x, "kTISPropertyUnicodeKeyLayoutData") is not None]
        return {**about(s), "same": all(about(x)["same"] for x in [s, *every])}
    try:
        for line in sys.stdin:
            word, back = line.strip(), {"ok": False}
            if word == "now":                       # only a turn of the run loop tells this program that he switched
                NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.002))
            if word == "map":
                back = {k: _letters(bytes(get(s, "kTISPropertyUnicodeKeyLayoutData"))) for k, s in boards.items()}
            elif word == "now":
                back = active()
            elif word in boards:
                cur = now()
                if his is None:
                    his = cur
                back = {"ok": name(cur) == name(boards[word]) or d["TISSelectInputSource"](boards[word]) == 0}
                mine = name(boards[word])
            elif word == "back" and his is not None:
                if name(now()) == mine:             # he may have switched it himself meanwhile: that stays
                    d["TISSelectInputSource"](his)
                his, back = None, {"ok": True}
            if word != "now":
                NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.005))
            print(json.dumps(back), flush=True)
    finally:
        if his is not None and name(now()) == mine:
            d["TISSelectInputSource"](his)


if __name__ == "__main__":
    main()
