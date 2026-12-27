"""Text into the field that has the keyboard, by the quickest way that really works there, and read back every time.

 1. direct     the field itself is given the words (Accessibility). Native Mac apps: a thousand letters in about 20 ms, no key, no clipboard.
 2. clipboard  one Cmd+V, then his clipboard is back as it was. Longer text on web pages and in apps built like one: they ignore 1 while macOS says OK.
 3. batched    key events that carry 16 letters each. Short text there, terminals, and everything while his clipboard can't be put back.
 4. value      the whole content of a one-line field (Accessibility), when keys did not reach it and it is empty or to be cleared. Web pages take this,
               though they ignore 1, and it needs no keyboard at all.
 5. single     one letter at a time: only where the others lost something, or where nothing can be read back.

What an app really took is remembered while Orbit runs, so the second time goes straight to the way that works."""
from __future__ import annotations

import re
import time

import ApplicationServices as AX

import ax_tree

DIRECT, PASTE, BATCH, SINGLE, VALUE = "direct", "clipboard", "batched", "single", "value"
WAYS = (DIRECT, PASTE, BATCH, SINGLE, VALUE)
SHORT = 60              # up to here a web page gets key events: quicker than a paste, and his clipboard is never touched
WEB = ("com.google.chrome", "com.apple.safari", "org.mozilla.", "com.microsoft.edgemac", "com.brave.", "company.thebrowser.", "com.operasoftware.", "com.electron.",
       "com.hnc.discord", "com.tinyspeck.slackmacgap", "com.microsoft.vscode", "md.obsidian", "notion.id", "com.spotify.client", "com.microsoft.teams")
_works: dict[tuple[str, bool], str] = {}        # (app, short text?) -> the way that worked there last


def units(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2      # macOS counts an emoji as two


def splice(before: str, at: int, much: int, text: str) -> str:
    """What a field must say once `much` units from `at` on are replaced by the text."""
    raw = before.encode("utf-16-le")
    return (raw[:2 * at] + text.encode("utf-16-le") + raw[2 * (at + much):]).decode("utf-16-le", "replace")


def _range(el) -> tuple[int, int] | None:
    v = ax_tree._attr(el, "AXSelectedTextRange")
    try:
        ok, r = AX.AXValueGetValue(v, AX.kAXValueCFRangeType, None)
        return (int(r[0]), int(r[1])) if ok else None
    except Exception:  # noqa: BLE001 - a field without a cursor
        return None


def _settable(el) -> bool:
    try:
        err, yes = AX.AXUIElementIsAttributeSettable(el, "AXSelectedText", None)
        return err == 0 and bool(yes)
    except Exception:  # noqa: BLE001
        return False


def app_of(pid: int | None = None) -> tuple[str, str]:
    """(bundle id, where it lies) of the app that has the keyboard."""
    try:
        from AppKit import NSRunningApplication
        a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid or ax_tree.front_pid())
        return str(a.bundleIdentifier() or "").lower(), str(a.bundleURL().path() if a.bundleURL() else "")
    except Exception:  # noqa: BLE001
        return "", ""


_kind: dict[str, bool] = {}


def webby(el, app: str, path: str) -> bool:
    """A web page, or an app that is one inside or comes from the iPad: these hear about new text only through keys or a paste."""
    if app.startswith(WEB) or ax_tree._attr(el, "AXDOMIdentifier") is not None or ax_tree._attr(el, "AXDOMClassList") is not None:
        return True
    if app not in _kind:
        import plistlib
        from pathlib import Path
        made = Path(path) / "Contents"
        try:
            info = plistlib.loads((made / "Info.plist").read_bytes())
        except Exception:  # noqa: BLE001
            info = {}
        _kind[app] = "UIDeviceFamily" in info or any((made / "Frameworks" / f).exists() for f in ("Electron Framework.framework", "Chromium Embedded Framework.framework"))
    return _kind[app]


def order(text: str, el, role: str, app: str, path: str, terminal: bool, readable: bool, long: bool = False) -> list[str]:
    """The ways to try here, best first. long: too much stands there to read it whole, but the place around the cursor can be read."""
    if terminal:
        return [BATCH, SINGLE] if readable else [BATCH]                 # Claude Code there takes typed words and no paste at all
    short = len(text) <= SHORT and "\n" not in text
    if not readable:
        ways = [SINGLE if short else PASTE]                             # nobody could notice a loss, so nothing is risked
        if not long:
            return ways
    else:
        ways = [BATCH, SINGLE] if short else [PASTE, SINGLE]
        if role in ax_tree.FIELDS and role != "AXTextArea" and "\n" not in text:
            ways.insert(1, VALUE)                                       # after keys that did not arrive, other keys are the same try again
    if role in ax_tree.FIELDS and not ("\n" in text and role != "AXTextArea") and not webby(el, app, path) and _settable(el):
        ways.insert(0, DIRECT)
    best = _works.get((app, short))
    return sorted(ways, key=lambda w: w != best) if best in ways else ways


def direct(el, text: str, clear: bool = False, wait: float = 0.25) -> str:
    """"yes": it stands there exactly. "no": the field is as it was. "odd": something else happened. macOS says OK in every case, so only the field counts."""
    many = ax_tree._attr(el, "AXNumberOfCharacters")
    if isinstance(many, int) and many > ax_tree.BOOK:
        return _direct_long(el, many, text, clear, wait)
    before, at = ax_tree._attr(el, "AXValue"), _range(el)
    if not isinstance(before, str) or at is None:
        return "no"
    if clear:
        at = (0, units(before))
        if at[1]:
            AX.AXUIElementSetAttributeValue(el, "AXSelectedTextRange", AX.AXValueCreate(AX.kAXValueCFRangeType, at))
            if _range(el) != at:
                return "no"
    want = splice(before, *at, text)
    AX.AXUIElementSetAttributeValue(el, "AXSelectedText", text)
    end, now = time.monotonic() + wait, before
    while True:
        now = ax_tree._attr(el, "AXValue")
        if now == want:
            return "yes"
        if time.monotonic() > end:
            return "no" if now == before else "odd"
        time.sleep(0.004)


def bare(s: str) -> str:
    return "".join(c for c in ax_tree.norm(s) if c.isalnum())


_NUMBER = re.compile(r"([-\u2212]?)[$€£¥﷼]?\s?(\d[\d,]*)(?:\.(\d{1,2}))?\s?[$€£¥﷼%]?")


def number_lost(text: str, now: str) -> bool:
    """Did the field drop the point or the minus of this number? Then every digit stands there, and 10.50 has become 1050. "10,50" and "(5)" are right."""
    m, there = _NUMBER.fullmatch(ax_tree.norm_digits(text)), ax_tree.norm_digits(now)
    if not m:
        return False                            # a date, a phone number, words
    if m[1] and not re.search(r"[-\u2212(]", there):
        return True
    if m[3] and re.search(rf"(?<!\d){m[2].replace(',', '')}[.,]{m[3]}(?!\d)", re.sub(r"[ ,.\u00a0](?=\d{3}(?!\d))", "", there)):
        return False                            # it stands there as it should; a 1050 in another line of a letter is none of its business
    return bool(m[3]) and re.search(rf"(?<!\d){m[2].replace(',', '')}{m[3]}(?!\d)", re.sub(r"[ ,.\u00a0](?=\d{3}(?!\d))", "", there)) is not None


def replaced(text: str, now: str, before: str = "") -> bool:
    """After "clear and write": does the field say this text and nothing else? What a field makes of it by itself is right too: capitals, spaces, 055 123 4567,
    +966 55 …, 01/02/2026, 1,000.00, an ending it proposes. What stood there before is not, and neither is a text that was cut off."""
    a, b, old = bare(now), bare(text), bare(before)
    if number_lost(text, now):
        return False
    if a == b:
        return bool(b) or now.strip() == text.strip()
    if not a or not b or old and a in (old + b, b + old):
        return False
    if re.match(r"https?://", now.strip(), re.I) and "." in text and (a := bare(re.sub(r"(?i)^\s*https?://", "", now))).removeprefix("" if b.startswith("www") else "www").startswith(b):
        return True                             # google.com that became https://www.google.com/
    if b.isdigit():
        if not a.isdigit() and len(re.sub(r"\d", "", a)) <= 5 and len(runs := re.findall(r"\d(?:[\d,. ]*\d)?", ax_tree.norm_digits(now))) == 1:
            return _amount(runs[0]) is not None and _amount(runs[0]) == _amount(text)              # SAR 100.00, 100 kg
        if a.isdigit():
            if len(a) <= 2 and int(a) == int(b):
                return True                     # 05 in a field for the hour
            if re.fullmatch(r"[$€£¥﷼]\s?[\d,. ]+|[\d,. ]+\s?[$€£¥﷼%]", now.strip()):
                return _amount(now) is not None and _amount(now) == _amount(text)
            parts = lambda s: [int(x) for x in re.findall(r"\d+", ax_tree.norm(s))]
            return (now.strip().startswith(("+", "00")) and a.endswith(b.lstrip("0")) and 0 < len(a) - len(b.lstrip("0")) <= 5 and len(b) >= 7
                    or len(parts(text)) > 1 and parts(text) == parts(now)
                    or re.fullmatch(r"[\d,. ]+\.\d\d?", now.strip()) is not None and _amount(now) is not None and _amount(now) == _amount(text))
        return False                            # 12 that reads back as 123 is another number
    return a.startswith(b) and a != old         # "lofi" over "lofi jazz", and it still says "lofi jazz": nothing arrived


def _amount(s: str) -> float | None:
    try:
        return float(re.sub(r"[, $€£¥﷼%]", "", ax_tree.norm_digits(s)))
    except ValueError:
        return None


def value(el, text: str, clear: bool = False, wait: float = 0.4) -> str:
    """The content of a one-line field as a whole, as in direct(). Only where nothing of his can get lost: an empty field, or one to be cleared."""
    before = ax_tree._attr(el, "AXValue")
    if not isinstance(before, str) or before.strip() and not clear:
        return "no"
    AX.AXUIElementSetAttributeValue(el, "AXValue", text)
    end = time.monotonic() + wait
    while True:
        now = ax_tree._attr(el, "AXValue")
        if now == text:
            time.sleep(0.06)                    # a page that keeps its own idea of the field puts the old words back
            return "yes" if ax_tree._attr(el, "AXValue") == text else "odd"
        if time.monotonic() > end:
            return "no" if now == before else "odd"
        time.sleep(0.004)


AROUND = 40             # letters on both sides of the cursor that must stand there as before


def _direct_long(el, many: int, text: str, clear: bool, wait: float) -> str:
    """The same in a book: only the place around the cursor and the length are read, before and after."""
    at = (0, many) if clear else _range(el)
    if at is None or at[0] + at[1] > many:
        return "no"
    if clear:
        AX.AXUIElementSetAttributeValue(el, "AXSelectedTextRange", AX.AXValueCreate(AX.kAXValueCFRangeType, at))
        if _range(el) != at:
            return "no"
    a, b = at[0], at[0] + at[1]
    left, right = min(AROUND, a), min(AROUND, many - b)
    head, tail, was = ax_tree.part(el, a - left, left), ax_tree.part(el, b, right), ax_tree.part(el, a, min(at[1], AROUND))
    if head is None or tail is None or was is None:
        return "no"
    new, end = units(text), time.monotonic() + wait
    AX.AXUIElementSetAttributeValue(el, "AXSelectedText", text)
    while True:
        now = ax_tree._attr(el, "AXNumberOfCharacters")
        if now == many - at[1] + new and ax_tree.part(el, a - left, left + new + right) == head + text + tail:
            return "yes"
        if time.monotonic() > end:
            same = now == many and ax_tree.part(el, a, min(at[1], AROUND)) == was and ax_tree.part(el, b, right) == tail
            return "no" if same else "odd"
        time.sleep(0.004)


def learned(app: str, text: str, way: str) -> None:
    _works[app, len(text) <= SHORT and "\n" not in text] = way


def unlearn(app: str, text: str, way: str) -> None:
    """It worked here once and doesn't any more: not the first choice next time."""
    key = app, len(text) <= SHORT and "\n" not in text
    if _works.get(key) == way:
        del _works[key]


def forget() -> None:
    _works.clear()
