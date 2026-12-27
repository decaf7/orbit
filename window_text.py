"""What is on the screen, in words, read before she has to look. see() reads the window in front (about 0.2 s) when the sentence
is about the screen, which saves the first step of every "what does this say". The live view names what is there and goes along
with other sentences too, shortened when they ask for nothing on the screen.
"""
from __future__ import annotations

import re
import threading
import time

MOST = 2600                # letters: a page of text, not a whole document
_THIS = r"(?:this|that|it|these|those|here|him|her|them)"
ABOUT = re.compile(
    rf"\b(?:(?:on|in|at) (?:my|the|this) (?:screen|page|window)|(?:read|translate|summari[sz]e|explain|check|solve|fix|answer|review|rate|compare) {_THIS}\b"
    rf"|(?:look|looking) at\b|(?:reply|respond|answer) to {_THIS}\b|what(?:'s| is| are| does| do)(?: \w+)? (?:this|these|that say|it say|here)\b"
    r"|(?:can|do|did) you see\b|what (?:do|can) you see|what am i (?:looking|doing|reading)|you see (?:this|that)|see this"
    r"|this (?:page|e-?mail|message|chat|error|article|video|picture|image|photo|site|website|document|file|form|question|code|post|thing|word|sentence)"
    r"|which (?:one|of (?:these|them))|what(?:'s| is) (?:wrong|the error|the problem)|does (?:this|it) look)\b"
    r"|(?:^|\s)(?:شوفي?|طالعي?|ناظري?)(?:\s|$)|على الشاشة|بالشاشة|في الشاشة|(?:ترجمي?|اقر[اأ]ي?|لخصي?|اشرحي?|حلي?|جاوبي?)\s*(?:لي )?(?:هذا|هذي|هالـ?|ه\w+|لي)|"
    r"(?:وش|ايش|شنو) (?:هذا|هذي|مكتوب|يقول|تشوفين)|(?:ردي?|جاوبي?) (?:عليه|عليها|عليهم|على هذا|على هذي)|هال(?:صفحة|رسالة|ايميل|إيميل|صورة|خطأ|موقع|فيديو|ملف)", re.I)


def about(text: str) -> bool:
    """Is the sentence about what is on the screen?"""
    return bool(ABOUT.search(text))


def lines(rows: list[tuple], frame: tuple | None) -> str:
    """Words found on the screen, (text, x, y) in reading order -> the text of the window in `frame` (x, y, w, h, same units)."""
    out, last = [], None
    for text, x, y in rows:
        if frame and not (frame[0] <= x <= frame[0] + frame[2] and frame[1] <= y <= frame[1] + frame[3]):
            continue
        if last is not None and abs(y - last) <= 7 and out:
            out[-1] += "  " + text                 # the same line of the page
        else:
            out.append(text)
        last = y
    whole = "\n".join(out)
    return whole if len(whole) <= MOST else whole[:MOST].rsplit("\n", 1)[0] + "\n(… more below: read_screen)"


# ---- the live view: names of what is there, from the app itself, without a picture and without the GPU -----------------------
DO_HERE = re.compile(r"(?i)\b(?:click|press|tap|type|write|fill|enter|select|choose|pick|tick|check the|scroll|search|reply|answer|send|add|next|submit|save|rename|"
                     r"turn (?:on|off)|set|change|close (?:this|that|it)|go (?:to|back)|play|buy|book|find|show me|open (?:the|this|that|my|it))\b"
                     r"|اضغط|اكتب|عب[يّ]|اختار|اختر|انزل|ابحث|دور|رد|أرسل|ارسل|ضيف|اضف|أضف|التالي|احفظ|غير|شغل|افتح")
WORTH = {"Button", "Link", "TextField", "TextArea", "SearchField", "ComboBox", "PopUpButton", "MenuButton", "MenuItem", "CheckBox", "RadioButton", "Tab", "Row", "Cell",
         "StaticText", "Heading", "Slider", "Switch", "DisclosureTriangle", "Image"}


class View:
    """What she knows to be on the screen. rows: (role, label, value, marks). The second time only what is new is told."""

    def __init__(self) -> None:
        self.at, self.known = "", set()

    def tell(self, app: str, title: str, rows: list[tuple[str, str, str, str]], most: int = 1500) -> str:
        said, seen = [], set()
        from ax_tree import quoted
        title = quoted(title)
        for role, label, value, marks in rows:
            label, value = quoted(label), quoted(value)
            if role not in WORTH or not (label or value) or role == "Image" and len(label) < 3:
                continue
            line = f"“{label}”" if role in ("StaticText", "Heading") else f"{role} “{label}”" + (f" = “{value}”" if value and value != label else "") + marks
            if line not in seen:
                seen.add(line)
                said.append(line)
        if len(said) < 3:                                   # a canvas, a game, a page that says nothing: there only a picture helps
            self.at, self.known = "", set()
            return ""
        at = f"{app}|{title}"
        old = self.known if at == self.at else set()
        new, gone = [x for x in said if x not in old], len(old - seen)
        self.at, self.known = at, seen
        if old and not new:
            return f"[Live view, {app}: " + (f"{gone} things went away, nothing new.]" if gone else "nothing changed.]")
        new.sort(key=lambda x: x.startswith("“"))           # what can be pressed first, plain words after it
        out, n = [], 0
        for x in new:
            n += len(x) + 2
            if n > most:
                out.append(f"(+{len(new) - len(out)} more: elements or read_screen)")
                break
            out.append(x)
        return f"[Live view, {app}, “{title[:60]}”, " + ("new on the screen now" if old else "on the screen now") + ": " + "; ".join(out) + "]"


def rows_of(items) -> list[tuple[str, str, str, str]]:
    """In a browser the page only, with the address: the tabs and the toolbar are not what the user is working on."""
    there = [i for i in items if i.visible]
    if any(getattr(i, "page", False) for i in there):
        there = [i for i in there if i.page] + [i for i in there if not i.page and i.role in ("TextField", "ComboBox")]
    return [(i.role, " ".join(i.label.split())[:70], " ".join(str(i.value).split())[:60 if i.role != "TextArea" else 260], " (focused)" * i.focused + " (disabled)" * (not i.enabled)) for i in there]


def live(view: View, pid: int | None = None, budget: float = 0.35, most: int = 1500) -> str:
    import ax_tree
    pid = pid or ax_tree.front_pid()
    if ax_tree.private(ax_tree.who(pid)):
        return ""
    win = ax_tree._attr(ax_tree._root(pid), "AXFocusedWindow")
    app, items = ax_tree.scan(pid=pid, budget=budget, menus=False, far=False)
    return view.tell(app, ax_tree._clean(ax_tree._attr(win, "AXTitle")) if win is not None else "", rows_of(items), most)


def _by_herself(most: int) -> str:
    """What goes along with a sentence unasked: nothing of a private browser window. After a step of her own work live() still tells what is there."""
    import ax_tree
    return "" if ax_tree.private_window() else live(View(), budget=0.35, most=most)


class Glance:
    """She looks while the user is still speaking, so that nobody waits for it at the end of the sentence."""
    FRESH, SHORT = 8.0, 900                 # seconds it is good for; letters when the sentence asks for nothing on the screen

    def __init__(self, look=None, now=time.monotonic) -> None:
        self.look = look or _by_herself
        self.now, self.lock, self.busy, self.got = now, threading.Lock(), None, (-1e9, "")

    def start(self) -> None:
        with self.lock:
            if self.busy and self.busy.is_alive() or self.now() - self.got[0] < 1.0:
                return
            self.busy = threading.Thread(target=self._run, daemon=True, name="glance")
            self.busy.start()

    def _run(self) -> None:
        t = self.now()
        try:
            self.got = t, self.look(1500)
        except Exception as e:  # noqa: BLE001 - without it she looks with a tool, as before
            print(f"[no glance: {e}]", flush=True)
            self.got = t, ""

    def text(self, full: bool = True) -> str:
        """What is there now. Waits at most a moment for a look that is under way."""
        if self.now() - self.got[0] > self.FRESH:
            self.start()
        if self.busy:
            self.busy.join(0.4)
        t, seen = self.got
        if self.now() - t > self.FRESH:
            return ""
        return seen if full or len(seen) <= self.SHORT else seen[:self.SHORT].rsplit(";", 1)[0] + "; …]"


def see(comp) -> str:
    """The words of the window in front, as one note for her; "" when there is nothing to read."""
    import ax_tree
    import ocr
    pid = ax_tree.front_pid()
    if ax_tree.private(ax_tree.who(pid)) or ax_tree.private_window():
        return ""
    f = ax_tree.window_frame(pid)
    k = comp.shot_w / comp.logical_w
    frame = tuple(v * k for v in f) if f and f[2] > 60 and f[3] > 60 else None
    text = ax_tree.quoted(lines(ocr.read_text(comp), frame))
    return f"[You just looked. The words in the window in front ({ax_tree._app_name(pid)}), read this second:\n{text}\n]" if text.strip() else ""
