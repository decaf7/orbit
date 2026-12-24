"""Forms: every question of a page, a PDF or a window with what it says now, all answers in one go, each one read back.

It never presses the button that hands a form in, and never touches a password, a card or a code."""
from __future__ import annotations

import re
import time

import ax_tree as T

ASKS = {"TextField", "TextArea", "SearchField", "ComboBox", "CheckBox", "RadioButton", "PopUpButton", "MenuButton", "Slider", "Incrementor", "DateTimeArea"}
SECRET = re.compile(r"(?i)\b(pass(word|code|phrase)|pin( code)?|cvv|cvc|security code|card number|one[- ]time|otp|verification code|2fa)\b"
                    r"|كلمة (ال)?(مرور|سر)|الرقم السري|رمز (التحقق|الأمان|التأكيد)|رقم البطاقة")
HANDS_IN = re.compile(r"(?i)^\s*(submit|send|finish( attempt)?|apply( now)?|turn in|hand in|pay|confirm|إرسال|ارسال|تسليم|تقديم|إنهاء|دفع|تأكيد)\b")
MOST = 160
_last: dict[int, T.Item] = {}


def secret(it: T.Item) -> bool:
    return T._attr(it.el, "AXSubrole") == "AXSecureTextField" or bool(SECRET.search(it.label))


def value(it: T.Item) -> str:
    """What this question says now, in words."""
    if secret(it):
        return ""
    v = T._attr(it.el, "AXValue")
    if it.role in ("CheckBox", "RadioButton"):
        return "chosen" if v in (1, True, "1") else ""
    if isinstance(v, str):
        hint = T._attr(it.el, "AXPlaceholderValue")
        return "" if v == hint else v
    if isinstance(v, float) and v.is_integer():             # a day in a web page is 15.0: six right answers were called wrong for it
        v = int(v)
    return "" if v is None else str(v)


def read(pid: int | None = None, budget: float = 6.0) -> tuple[str, list]:
    """(app, [text or (id, item)]) of the whole form in reading order, also what is scrolled out of sight."""
    pid = pid or T.front_pid()
    root, end = T._root(pid), time.monotonic() + budget
    fresh = T._wake(root, pid)
    while True:
        win = T._attr(root, "AXFocusedWindow") or next(iter(T._attr(root, "AXWindows") or []), None)
        got, hollow = T._walk(win, end, everything=True) if win is not None else ([], False)
        if not (hollow or fresh and not got) or time.monotonic() > end - budget + 1.5:
            break
        time.sleep(0.1)
    web = [it for it in got if it.role in ASKS or it.role in ("StaticText", "Heading", "Button")]
    page = _page(win) if win is not None else None
    if page:                                                # the page only: not the tabs, the address and the bookmarks
        inside = {id(x) for x in web if x.frame[1] >= page[1] - 2}
        web = [x for x in web if id(x) in inside]
    rows, _last_new, n, said = [], {}, 0, set()
    for it in web:                                          # the tree's own order is the page's order, in both directions of writing
        if it.role in ASKS:
            n += 1
            if n > MOST:
                break
            _last_new[n] = it
            rows.append((n, it))
        elif it.label and (it.label, round(it.frame[1])) not in said:
            said.add((it.label, round(it.frame[1])))
            rows.append(f"[{it.label}]" if it.role == "Button" else it.label)
    _last.clear()
    _last.update(_last_new)
    return T._app_name(pid), rows


def _page(win):
    queue, seen = [win], 0
    while queue and seen < 600:
        el = queue.pop(0)
        seen += 1
        role, kids = T._many(el, ["AXRole", "AXChildren"])
        if role == "AXWebArea":
            return T._frame(el)
        queue.extend(kids or [])
    return None


def tell(app: str, rows: list) -> str:
    kinds = {"TextField": "text", "TextArea": "long text", "SearchField": "text", "ComboBox": "text with suggestions", "CheckBox": "tick", "RadioButton": "option",
             "PopUpButton": "menu", "MenuButton": "menu", "Slider": "slider", "Incrementor": "number", "DateTimeArea": "date"}
    out, near = [f"The form in {app}. #n are the questions; give their numbers to fill_form:"], ""
    for r in rows:
        if isinstance(r, str):
            near = r
            out.append(r)
            continue
        n, it = r
        need = " *required" if T._attr(it.el, "AXRequired") else ""
        what = "The user types this himself" if secret(it) else value(it)[:200]
        out.append(f"#{n} {kinds[it.role]}{need}: {it.label or near}" + (f" = {what}" if what else "") + ("" if it.enabled else " (greyed out)"))
    if len(out) == 1:
        return f"I see no questions in {app}. If it is a picture or a scan, use screenshot and read_screen."
    return "\n".join(out)[:16000]


def same(want: str, now: str) -> bool:
    bare = lambda s: "".join(ch for ch in T.norm(s) if ch.isalnum())
    return bare(want) == bare(now) and bool(bare(want)) or want.strip() == now.strip()


def _says(it: T.Item, want: str) -> bool:
    now = value(it)
    if it.role in ("Incrementor", "DateTimeArea") and now.strip().isdigit() and want.strip().isdigit():
        return int(now) == int(want)                        # 03 and 3 are the same month
    return same(want, now)


def _by_letters(it: T.Item, want: str, stop, write) -> bool:
    """A menu of a web page opens outside of what the page tells, but it takes the first letters while it is closed. Nothing else is
    pressed, no Return, and only when the menu itself surely has the keyboard."""
    first = want.split()[0] if want.split() else ""
    if not first:
        return False
    T.AX.AXUIElementSetAttributeValue(it.el, "AXFocused", True)
    for _ in range(15):
        if T._attr(it.el, "AXFocused"):
            break
        time.sleep(0.02)
    else:
        return False
    write(first, stop)
    for _ in range(20):
        if same(want, value(it)):
            return True
        time.sleep(0.02)
    return False


def fill(answers: list[dict], stop, press, write) -> str:
    """press(item, stop) -> (ok, said) and write(words, stop, sure=False) -> (ok, said) are her hands; sure: all at once, not by hand. Stops at nothing but Dev: a question that
    does not work is reported and the others go on."""
    good, bad = [], []
    for a in answers:
        if stop.is_set():
            bad.append("stopped here")
            break
        n, want = int(a.get("n") or 0), a.get("answer")
        it = _last.get(n)
        if it is None or not T._attr(it.el, "AXRole"):
            bad.append(f"#{n}: not there any more, call read_form again")
            continue
        name = f"#{n} {it.label}"[:70].strip()
        if secret(it):
            bad.append(f"{name}: the user types this himself")
            continue
        T.AX.AXUIElementPerformAction(it.el, "AXScrollToVisible")
        it.frame, it.visible = T._frame(it.el) or it.frame, True
        said = _one(it, want, stop, press, write)
        (bad if said else good).append(f"{name}: {said}" if said else f"{name} = {'ticked' if want is True else 'not ticked' if want is False else str(want)[:120]}")
    left = [f"#{n} {it.label}"[:60] for n, it in _last.items() if T._attr(it.el, "AXRequired") and not value(it) and it.role not in ("CheckBox", "RadioButton")]
    return "\n".join([f"{len(good)} filled and read back:" if good else "Nothing was filled.", *good, *(["These did not work:", *bad] if bad else []),
                      *(["Required and still empty: " + "; ".join(left[:12])] if left else []),
                      "Nothing was handed in. Read the answers to the user or show them; the last button is pressed only after a clear yes."])


def _one(it: T.Item, want, stop, press, write) -> str:
    """Answers one question; what went wrong, or nothing."""
    if it.role in ("CheckBox", "RadioButton"):
        yes = want is True or str(want).strip().lower() in ("true", "yes", "on", "tick", "نعم", "1", it.label.strip().lower())
        if yes == bool(value(it)):
            return ""
        if it.role == "RadioButton" and not yes:
            return "an option goes off by choosing another one"
        ok, said = press(it, stop)
        for _ in range(30):
            if bool(value(it)) == yes:
                return ""
            time.sleep(0.02)
        return said if not ok else "pressed, but it did not change"
    if it.role in ("PopUpButton", "MenuButton"):
        if same(str(want), value(it)) or it.page and _by_letters(it, str(want), stop, write):
            return ""
        ok, said = T.choose_from(it.el, str(want))
        return "" if ok else said
    want = str(want)
    if _says(it, want):
        return ""
    for sure in (False, True):                              # letters got lost on the way: once more, all at once
        ok, said = press(it, stop)
        if not ok:
            return said
        if value(it):
            T.select_text(it.el, "")
        ok, said = write(want, stop, sure) if sure else write(want, stop)
        for _ in range(25):
            if _says(it, want):
                return ""
            time.sleep(0.02)
        if stop.is_set() or not isinstance(T._attr(it.el, "AXValue"), str) or not value(it):
            break                                           # nothing arrived, or it can't be selected and written over: don't write it twice
    if not stop.is_set() and isinstance(T._attr(it.el, "AXValue"), str) and T.AX.AXUIElementSetAttributeValue(it.el, "AXValue", want) == 0:
        for _ in range(15):                                 # the keyboard lost letters twice: the field gets the words themselves
            if _says(it, want):
                return ""
            time.sleep(0.02)
    return said if not ok else f"it now says “{value(it)[:80]}”"
