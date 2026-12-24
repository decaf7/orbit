"""The keyboards of this Mac: which key makes which letter, and switching between Arabic and English like a person does.

macOS answers these questions only on a program's first thread, and her tools run on others. So this file is also a little program of
its own: one line in ("ar", "en", "back", "map"), one line out. It puts the keyboard back when it ends, however it ends."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from pathlib import Path

ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")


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
                    self.maps = json.loads(self.proc.stdout.readline() or "{}")
                self.proc.stdin.write(word + "\n")
                self.proc.stdin.flush()
                return json.loads(self.proc.stdout.readline() or "{}")
            except (OSError, ValueError):
                return {}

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


# ---- the little program ------------------------------------------------------------------------------------------------
def _carbon() -> dict:
    import objc
    from Foundation import NSBundle
    d: dict = {}
    b = NSBundle.bundleWithPath_("/System/Library/Frameworks/Carbon.framework")
    objc.loadBundleFunctions(b, d, [("TISCreateInputSourceList", b"@@B"), ("TISCopyCurrentKeyboardInputSource", b"@"),
                                    ("TISGetInputSourceProperty", b"@@@"), ("TISSelectInputSource", b"i@")])
    objc.loadBundleVariables(b, d, [(n, b"@") for n in ("kTISPropertyInputSourceID", "kTISPropertyUnicodeKeyLayoutData", "kTISPropertyInputSourceLanguages")])
    return d


def _letters(data: bytes) -> dict[str, list]:
    """letter -> [key, shift] of one keyboard layout."""
    import ctypes
    c = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    kind, buf = c.LMGetKbdType() & 0xFF, ctypes.create_string_buffer(data, len(data))
    out: dict[str, list] = {}
    for shift in (0, 1):
        for code in range(51):
            dead, n, chars = ctypes.c_uint32(0), ctypes.c_ulong(0), (ctypes.c_uint16 * 8)()
            if c.UCKeyTranslate(buf, ctypes.c_uint16(code), ctypes.c_uint16(0), ctypes.c_uint32(2 if shift else 0), ctypes.c_uint32(kind), ctypes.c_uint32(1),
                                ctypes.byref(dead), ctypes.c_ulong(8), ctypes.byref(n), chars) == 0 and n.value == 1 and chars[0] >= 32:
                out.setdefault(chr(chars[0]), [code, shift])
    return out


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
    his, mine = None, ""
    try:
        for line in sys.stdin:
            word, back = line.strip(), {"ok": False}
            if word == "map":
                back = {k: _letters(bytes(get(s, "kTISPropertyUnicodeKeyLayoutData"))) for k, s in boards.items()}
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
            NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.005))
            print(json.dumps(back), flush=True)
    finally:
        if his is not None and name(now()) == mine:
            d["TISSelectInputSource"](his)


if __name__ == "__main__":
    main()
