"""From "search for this in that app" to words that surely stand in the field and results that surely came, without a thought of Claude in between.

Three things can go wrong, and they are never mixed up:
  A  the field was not found          B  it was found but did not get the keyboard          C  it had the keyboard but the words did not arrive

A search box is often none: Stremio's start page draws its words on a plain area, and the real field only exists once that was pressed. A film's page and the
player have none at all. So this looks for a field, then for what opens one, then takes the app's own link or key, then goes back. No way is tried twice."""
from __future__ import annotations

import collections
import re
import time
import urllib.parse
from pathlib import Path

import ax_tree
import open_app_wait
import search_field

A, B, C = "Search field not found: ", "Found the field, but it did not get the keyboard: ", "The field has the keyboard, but the text did not arrive: "
OTHER = "Another app came to the front while the search field of {} was looked for. Nothing was typed. Bring the right one back, then search again."
# bundle id -> (its own search link, the key that opens its search from anywhere). A link counts only once the words can be read in the field.
APPS = {"com.westbridge.stremio5-mac": ("stremio:///search?search={}", "0")}
BACK = re.compile(r"(?:go )?back|previous page|رجوع|السابق|العوده|zuruck|retour|atras|volver|voltar|indietro|geri", re.I)
NEW = {"Link", "Button", "Cell", "Row", "Image", "RadioButton"}
_failed: set[tuple[str, str]] = set()           # (app, way) that did not work while Orbit runs. Only one that had its chance: the app in front, its page there, and the words did not come
HOLD = 60.0                                     # so long a search waits for an app that is still starting (Claude's search; his quick word waits shorter, actions.FIND_HOLD)


class Found:
    """What came of it. stage: "" when all went well, else open, starting, gone, ready, A, B, C, results."""

    def __init__(self) -> None:
        self.ok, self.said, self.stage, self.way, self.tried, self.ms, self.names = False, "", "", "", [], {}, []
        self._t = time.monotonic()

    def lap(self, name: str) -> None:
        now = time.monotonic()
        self.ms[name], self._t = self.ms.get(name, 0) + round((now - self._t) * 1000), now

    def end(self, stage: str, said: str, ok: bool = False) -> "Found":
        self.stage, self.said, self.ok = stage, said, ok
        return self


def takes_text(el, role: str, T=ax_tree) -> bool:
    """Does this take letters as text? The page itself doesn't: there "f" is full screen."""
    if role in ax_tree.FIELDS:
        return True
    return el is not None and any(T._attr(el, n) is not None for n in ("AXHighestEditableAncestor", "AXEditableAncestor"))


def on_page(el, role: str, T=ax_tree) -> bool:
    """The keyboard is on a web page, and there on nothing that takes text."""
    return (role == "AXWebArea" or role == "AXGroup" and T._attr(el, "AXDOMIdentifier") is not None) and not takes_text(el, role, T)


def _searches(words: str) -> bool:
    """These words mean a search field and nothing more."""
    return (search_field.kind(words) or ("",))[0] == "search"


def _named(label: str) -> bool:
    return bool(search_field._NAMED_SEARCH.search(ax_tree.norm(label)))


def is_search(el, role: str, words: str = "", T=ax_tree) -> bool:
    """A field to search in: what stands there is the last search, and a new one replaces it. Never a message or a document. words: how she called it."""
    if el is None or role not in ax_tree.FIELDS:
        return False
    if T._attr(el, "AXSubrole") == "AXSearchField":
        return True
    label = T._label(el) or ""
    if _searches(label):
        return True
    return role != "AXTextArea" and _named(label) and _searches(words)


def _is_field(it) -> bool:
    return "AX" + it.role in ax_tree.FIELDS


def has_keyboard(h, words: str, it, was, wait: float, stop) -> bool:
    """Until a text field has the keyboard. The field that had it before doesn't count, unless it is the one that is meant."""
    end = time.monotonic() + wait
    while True:
        el, role, _ = h.ax_tree.focused(h._pid())
        if takes_text(el, role, h.ax_tree) and (el == it.el or el != was or ax_tree.match(words, h.ax_tree._label(el)) >= ax_tree.PRESS_MIN):
            return True
        if time.monotonic() > end or stop.wait(0.03):
            return False


def _focus(h, words: str, it, was, find, stop, timeout: float) -> bool:
    """`it` was pressed: see that a field has the keyboard now. If not, look again (find) and press in another way, three presses at most."""
    if has_keyboard(h, words, it, was, 0.8, stop):
        return True
    el, role, now = h.ax_tree.focused(h._pid())
    if it.role in ("Button", "Link", "MenuButton") and role == "AXTextArea" and el == was and now is not None and not now.strip() and not _searches(words):
        return True                             # "Reply" was pressed before, and its empty writing field has the keyboard already: pressing again would close it
    # What was pressed is still the picture of a field, or the page wasn't ready to hear it.
    end, direct, presses = time.monotonic() + timeout, False, 1
    while presses < 3 and not stop.is_set():
        now = find()
        if now is not None and (now.el != it.el or not direct):
            presses += 1
            if now.el != it.el:
                h._press_item(now, stop)        # built anew: that is another state, not the same try
            else:
                direct = True                   # a web page takes this from plain areas too, though they don't list it
                h.ax_tree.AX.AXUIElementPerformAction(now.el, "AXPress")
            it = now
            if has_keyboard(h, words, it, was, 0.8, stop):
                return True
        if time.monotonic() > end or stop.wait(0.15):
            break
    return False


def _where(h) -> str:
    return {"": "nothing", "AXWebArea": "the page itself"}.get(role := h.ax_tree.focused(h._pid())[1], f"a {role.removeprefix('AX')}")


def into(h, words: str, stop, role: str = "field", nth: int = 0, timeout: float = 5.0) -> tuple[bool, str]:
    """Put the cursor in the field with these words, and see that it is there. h: the hands (mac_mcp)."""
    was, began, pid = h.ax_tree.focused(h._pid())[0], time.monotonic(), h._pid() or h.ax_tree.front_pid()
    asked = role == "field" and nth <= 0 and _searches(words)
    find = named = lambda: h.ax_tree.choose(h.ax_tree.scan(words, h._pid(), menus=False, want=role)[1], role, nth)[0]
    door = None
    if asked and not search_field.browser(pid):     # an app that is a page inside may only draw its search field. In a browser search_field knows the ways
        find = lambda: it if (it := named()) is not None and _is_field(it) else door_of(look(h)) or it
        door = _until(find, lambda i: i, 0.6 * timeout, stop)[0]
    left = max(0.5, timeout - (time.monotonic() - began))
    ok, said = h._press_item(door, stop) if door is not None else h._press_text(words, stop, role, nth, left)
    it = h._pressed_item[0] = door if door is not None else h._last_pressed()
    if not ok:
        more = " A step {\"search\": \"the words\"} also opens the search of an app or goes back to it." if asked else ""
        return False, A + said + more if said.startswith("No control called") else B + said if "no text field took the keyboard" in said else said
    if it is None:                              # drawn words, no controls at all: a game, a canvas. Nothing there can be proven
        return True, said
    if said.removeprefix(h.BAR_INSTEAD).lstrip().startswith("Focused") or _focus(h, words, it, was, find, stop, max(1.5, timeout - (time.monotonic() - began))):      # "Focused": the field itself said so
        return True, said
    return False, B + f"“{it.label}” ({it.role}) was pressed in more than one way and the keyboard is still on {_where(h)}. Nothing was typed."


# ---- the whole search ------------------------------------------------------------------------------------------------
_spelled: dict[str, str] = {}     # "com.google.chrome" -> "com.google.Chrome": compared in small letters, but macOS finds an app only by its own spelling


def _small(ident) -> str:
    low = str(ident or "").lower()
    if low:
        _spelled[low] = str(ident)
    return low


def bundle(path_or_pid) -> str:
    try:
        if isinstance(path_or_pid, int):
            from AppKit import NSRunningApplication
            return _small(NSRunningApplication.runningApplicationWithProcessIdentifier_(path_or_pid).bundleIdentifier())
        import plistlib
        inside = next(p for p in (Path(path_or_pid) / "Contents/Info.plist", Path(path_or_pid) / "WrappedBundle/Info.plist") if p.is_file())       # the second: an app made for the iPad
        return _small(plistlib.loads(inside.read_bytes()).get("CFBundleIdentifier"))
    except Exception:  # noqa: BLE001 - an app without an id is searched like any other
        return ""


def running(ident: str) -> bool:
    try:
        from AppKit import NSRunningApplication
        return bool(NSRunningApplication.runningApplicationsWithBundleIdentifier_(_spelled.get(ident, ident)))
    except Exception:  # noqa: BLE001
        return False


def _pid(ident: str) -> int | None:
    try:
        from AppKit import NSRunningApplication
        return next((int(a.processIdentifier()) for a in NSRunningApplication.runningApplicationsWithBundleIdentifier_(_spelled.get(ident, ident)) or [] if not a.isTerminated()), None)
    except Exception:  # noqa: BLE001
        return None


def look(h) -> list:
    return h.ax_tree.scan("", h._pid(), menus=False)[1]


def field_of(h, browser: bool = False):
    """The field to search in, as search_field knows it. Never the address bar when a page is searched."""
    it = h.ax_tree.choose(h.ax_tree.scan("search field", h._pid(), menus=False, want="field")[1], "field")[0]
    return it if it is not None and _is_field(it) and it.visible and it.enabled and (it.page or not browser) else None


# They have "search" in their name and are never pressed to find a field: they empty the history, close what is open or listen.
_NO_DOOR = re.compile(r"\b(?:clear|delete|remove|reset|erase|cancel|close|hide|stop|exit|end|save|voice|speak|microphone|mic)\b"
                      r"|(?:^|\s)(?:ال)?(?:مسح|امسح|حذف|احذف|ازاله|الغاء|اغلاق|اخفاء|حفظ|صوتي|صوت|بالصوت)(?:\s|$)")
_LAST_DOOR = re.compile(r"\b(?:history|recents?|by image|settings|options|filters?|results?|advanced|engine)\b|(?:^|\s)(?:ال)?(?:سجل|بالصوره|اعدادات|خيارات|نتايج|متقدم)(?:\s|$)")


def door_of(items: list, browser: bool = False):
    """What opens the search: a button or link called that, or the words drawn where a field will be. One that says just "Search" comes first."""
    can = [i for i in items if not _is_field(i) and i.visible and i.enabled and _named(i.label) and len(i.label) <= 40 and (i.page or not browser)
           and not _NO_DOOR.search(ax_tree.norm(i.label))]
    return min(can, key=lambda i: (not _searches(i.label), bool(_LAST_DOOR.search(ax_tree.norm(i.label))), i.role not in ("Button", "Link", "MenuButton", "Tab", "RadioButton"), i.frame[1]), default=None)


def back_of(items: list):
    return next((i for i in items if i.role in ("Button", "Link") and i.visible and i.enabled and BACK.fullmatch(ax_tree.norm(i.label))), None)


def _back_area(h):
    """A back button that a web page made of a plain area: it has a name, but no list of controls shows it."""
    T = h.ax_tree
    root = T._root(h._pid() or T.front_pid())
    win = T._attr(root, "AXFocusedWindow")
    todo, seen = [win] if win is not None else list(T._attr(root, "AXWindows") or [])[:1], 0
    while todo and seen < 1500:
        el = todo.pop(0)
        seen += 1
        role, title, desc, kids = T._many(el, ["AXRole", "AXTitle", "AXDescription", "AXChildren"])
        if role == "AXGroup" and any(BACK.fullmatch(ax_tree.norm(n)) for n in (title, desc) if isinstance(n, str) and n):
            return el
        todo += list(kids or [])
    return None


def says(items: list, text: str) -> bool:
    """Is there a field that holds exactly these words?"""
    want = ax_tree.norm(text)[:70]
    return bool(want) and any(_is_field(i) and ax_tree.norm(i.value or i.label)[:70] == want for i in items)


def _until(look_, good, wait: float, stop):
    end = time.monotonic() + wait
    while True:
        items = look_()
        if (got := good(items)) or time.monotonic() > end or stop.wait(0.1):
            return got, items


_was: list = [0, 0.0]


def _calm(items: list) -> bool:
    """Something with a name is there and nothing has been added for a moment: this page has loaded, field or not."""
    if len(items) != _was[0]:
        _was[:] = len(items), time.monotonic()
    return bool(items) and time.monotonic() - _was[1] > 0.4


def _came(h, ident: str, name: str, text: str, cold: bool, here, stop, t0: float, hold: float) -> str:
    """After its search link: "words" (they stand in its field), "no" (it was in front, its page was there, and they did not come: this link does not work), "unseen" (nothing can be
    said), "starting" (it is still coming up), "gone" (it went away again, or never came), "stopped". t0: when the link was given."""
    began, front, lost, patience = time.monotonic(), None, None, 20.0 if cold else 4.0
    first = began
    while True:
        items = look(h) if (up := here()) else []
        if up and says(items, text):
            return "words"
        now, calm = time.monotonic(), _calm(items)
        front, first = (first or now) if up and front is None else front if up else None, None
        over = now - t0 > hold if cold else now - began > patience
        if front is not None and calm and now - front > (8.0 if over and cold else patience):
            return "no"
        if cold and not up and not open_app_wait.going(name):        # nobody follows it any more: it has gone, or it stands behind what he looks at
            if not _pid(ident):
                return "gone"
            lost = lost or now
            if now - lost > open_app_wait.GONE:
                return "unseen"
        else:
            lost = None
        if over:
            return "starting" if cold else "unseen"
        if stop.wait(0.1):
            return "stopped"


_OLD_ONES = re.compile(r"\b(?:search history|recent(?: searches)?|search suggestions|suggestions)\b|سجل البحث|عمليات البحث الاخيره|اقتراحات")
_NO_RESULT = re.compile(r"(?:see|show|view) (?:all|more)|no file selected|عرض الكل|عرض المزيد")


def _dropped(items: list, text: str) -> list:
    """The list of earlier searches that hangs open under the field: what stands in it was not found, and it lies over what was."""
    box = next((i for i in items if _is_field(i) and ax_tree.norm(i.value or i.label) == ax_tree.norm(text)), None)
    if box is None or not any(i.role in ("StaticText", "Heading") and _OLD_ONES.search(ax_tree.norm(i.label)) for i in items):
        return []
    x, y, w, _ = box.frame
    return [i for i in items if i.role in NEW and i.frame[1] > y and i.frame[3] <= 60 and abs(i.frame[0] - x) <= 40 and abs(i.frame[2] - w) <= 80]


def _came_up(items: list, before: set, text: str) -> list:
    """What the search brought. before: the names that stood there; when nobody could look before, only what says one of his words or stands in a row of its like counts,
    or a menu and a "Clear history" would be called results."""
    old, page = {id(i) for i in _dropped(items, text)}, any(i.page for i in items)
    can = [i for i in items if i.role in NEW and i.label and i.label not in before and id(i) not in old and (i.page or not page) and not _named(i.label)
           and ax_tree.norm(i.label) != ax_tree.norm(text) and not _NO_RESULT.fullmatch(ax_tree.norm(i.label)) and not _NO_DOOR.search(ax_tree.norm(i.label))]
    if before:
        return can
    his = {w for w in ax_tree.norm(text).split() if len(w) > 2}
    row = lambda i: (round(i.frame[1] / 4), round(i.frame[2] / 8), round(i.frame[3] / 8))
    rows = collections.Counter(row(i) for i in can)
    card = lambda i: i.role != "Button" and 100 <= i.frame[3] <= 500                      # one film alone, whatever it is called
    return [i for i in can if rows[row(i)] > 1 or card(i) or his & set(ax_tree.norm(i.label).split())]


def _uncover(h, text: str, here, stop) -> None:
    """The list of earlier searches stays open after a search by link and covers what was found. Return in the field sends the same words once more, and that closes it
    (the keyboard on a film does not, tried in Stremio 5). Only when the field has the keyboard, says his words, and its app is in front."""
    items = look(h)
    if not _dropped(items, text) or not (press := getattr(h, "_key", None)):
        return
    box = next(i for i in items if _is_field(i) and ax_tree.norm(i.value or i.label) == ax_tree.norm(text))
    h.ax_tree.AX.AXUIElementSetAttributeValue(box.el, "AXFocused", True)
    end = time.monotonic() + 0.4
    while not (ready := bool(h.ax_tree._attr(box.el, "AXFocused"))) and time.monotonic() < end and not stop.wait(0.02):
        pass
    if ready and not stop.is_set() and here() and ax_tree.norm(str(h.ax_tree._attr(box.el, "AXValue") or "")) == ax_tree.norm(text):
        press("Return", 1, stop)
        _until(lambda: look(h), lambda i: not _dropped(i, text), 0.8, stop)


def results(h, before: set, text: str, stop, wait: float = 8.0) -> tuple[bool, list[str]]:
    """What came up after the search: names that were not there before, once they stopped coming."""
    fresh = lambda items: [i.label for i in _came_up(items, before, text)]
    names, items = _until(lambda: look(h), fresh, wait, stop)
    if not names:
        words = [i.label for i in items if i.role in ("StaticText", "Heading") and i.label and i.label not in before]
        return False, list(dict.fromkeys(words))[:4]
    for _ in range(8):
        if stop.wait(0.2):
            break
        more = fresh(look(h))
        if more == names:
            break
        names = more or names
    return True, list(dict.fromkeys(names))[:8]


def _tell(f: Found, text: str, came: bool, names: list[str], h=None, here=None, stop=None) -> Found:
    f.lap("results")
    f.names = names
    if came and h is not None:
        _uncover(h, text, here, stop)
    shown = ", ".join(f"“{ax_tree.quoted(n)}”" for n in names)
    if came:
        return f.end("", f"Searched for “{text}” ({f.way}); the field says it, and these came up: {shown}.", True)
    return f.end("results", f"“{text}” stands in the field and the search was sent ({f.way}), but no results appeared" + (f"; there is only: {shown}." if shown else "."))


def by_link(path: str) -> bool:
    """This app can be told by a link what to search for: no field, no key, no Claude."""
    return bool(APPS.get(bundle(path), ("",))[0])


def search(h, text: str, app: str, stop, link_only: bool = False, hold: float = HOLD) -> Found:
    """Open the app if need be, find its field, focus it, write, read back, search, see that results came.
    link_only: nothing is typed, and at most the list over the results is closed (_uncover); when the link brought nothing that can be seen, that is the answer.
    hold: seconds to wait for an app that is still starting."""
    f, text = Found(), " ".join(text.split())
    if not text:
        return f.end("C", "Say what to search for.")
    home, desk = h._app_path(app) if app else "", h._desk()
    ident = bundle(home) if home else bundle(h._pid() or h.ax_tree.front_pid()) if not app else ""
    name = Path(home).stem if home else ""
    cold = bool(name and ident) and (not running(ident) or open_app_wait.coming(name, _pid(ident)))        # closed, or asked for a moment ago and still coming up. Without a name it is the app in front
    if app and not ident and not desk:          # it lies where nobody looked (a web app made by Chrome): opened by its name first, or the words would go to whatever is in front
        ok, said = h._do_open(app, stop)
        f.lap("open")
        if not ok:
            return f.end("open", said)
        ident, cold = bundle(h.ax_tree.front_pid()), False
    browser, (link, key) = ident.startswith(ax_tree.BROWSERS), APPS.get(ident, ("", ""))
    here = lambda: not ident or desk or bundle(h.ax_tree.front_pid()) == ident
    before = {i.label for i in look(h)} if not cold and here() else set()
    had = not cold and here() and says(look(h), text)
    if link and not desk and (ident, "link") not in _failed:
        t0 = time.monotonic()
        ok, said = h._do_open(link.format(urllib.parse.quote(text, safe="")), stop)
        f.tried.append("its search link")
        f.lap("open")
        came = "gone" if not ok and open_app_wait.CLOSED in said else _came(h, ident, name, text, cold, here, stop, t0, hold) if ok or cold and open_app_wait.going(name) else "unseen"
        if came == "words":
            f.way = "through its search link"
            f.lap("find")
            return _tell(f, text, *results(h, set() if had or cold else before, text, stop), None if desk else h, here, stop)
        f.lap("link")
        if came == "stopped":
            return f.end("A", "Stopped.")
        if came == "starting":
            return f.end("starting", f"{name} has the search and is still starting; it will show it when it is there. Don't open it or search again; wait for its window or look.")
        if came == "gone":
            return f.end("gone", f"{name} was given the search, but it closed again or never came up. Don't open it again by yourself, only if he asks for it.")
        if came == "no":
            _failed.add((ident, "link"))
    if link_only:
        return f.end("A", f"{app} was given the search by its link, but the words were not seen in it. Nothing was typed.")
    if app and not here() or cold and not link:
        ok, said = h._do_open(app, stop)
        f.lap("open")
        if not ok:
            return f.end("open", said)
        ident = "" if desk else bundle(h.ax_tree.front_pid()) or ident           # some apps show their window through a helper with another id
    away = lambda: bool(ident) and not here()
    if not _until(lambda: look(h), lambda items: field_of(h, browser) or door_of(items, browser) or _calm(items), 15.0 if cold else 5.0, stop)[0]:
        return f.end("ready", f"{app or 'The app'} is open, but its window shows nothing yet: it is still loading. Wait for it; nothing was typed.")
    f.lap("ready")
    before |= {i.label for i in look(h)}
    steps, sees = 0, "nothing to press"
    while not stop.is_set():
        items = _until(lambda: look(h), bool, 3.0, stop)[1]          # moving to another desktop takes its windows out of the list for a moment
        if away():
            return f.end("open", OTHER.format(app or "the app"))
        if not items:
            return f.end("ready", f"The window of {app or 'the app'} can't be read: it is on another desktop, minimised, or still loading. Nothing was typed.")
        if (it := field_of(h, browser)) is not None:
            break
        if (door := door_of(items, browser)) is not None and "what opens it" not in f.tried:
            f.tried.append("what opens it")
            was = h.ax_tree.focused(h._pid())[0]
            ok, said = h._press_item(door, stop)
            if ok:
                _focus(h, door.label, door, was, lambda: field_of(h, browser) or door_of(look(h), browser), stop, 2.5)
            sees = f"“{door.label}” ({door.role}) is there but opened no field" if ok else said
            continue
        if key and not desk and here() and "its search key" not in f.tried:
            f.tried.append("its search key")
            h._key(key, 1, stop)
            _until(lambda: look(h), lambda i: field_of(h, browser), 1.5, stop)
            continue
        back = back_of(items) if not browser and steps < 2 else None
        area = _back_area(h) if back is None and not browser and steps < 2 else None
        if back is not None or area is not None:
            steps += 1
            "going back" in f.tried or f.tried.append("going back")
            h._press_item(back, stop) if back is not None else h.ax_tree.AX.AXUIElementPerformAction(area, "AXPress")
            _until(lambda: look(h), lambda i: field_of(h, browser) or door_of(i, browser), 1.5, stop)
            steps == 1 and "what opens it" in f.tried and f.tried.remove("what opens it")      # another page, another door
            continue
        f.lap("find")
        shown = ", ".join(f"“{ax_tree.quoted(i.label)}”" for i in items if i.label and i.role != "StaticText")[:200]
        return f.end("A", A + "looked at the controls" + "".join(f", {t}" for t in f.tried) + f"; {sees}. On screen: {shown or 'no named control'}. Nothing was typed.")
    if stop.is_set():
        return f.end("A", "Stopped.")
    f.lap("find")
    was, home = h.ax_tree.focused(h._pid())[0], 0 if desk else h.ax_tree.front_pid()
    if away():                                  # what was found is the other app's then
        return f.end("open", OTHER.format(app or "the app"))
    if was != it.el:
        ok, said = h._press_item(it, stop)
        if not ok or not said.startswith("Focused") and not has_keyboard(h, it.label, it, was, 1.5, stop):
            f.lap("focus")
            return f.end("B", B + (said if not ok else f"“{it.label}” was pressed, but the keyboard is on {_where(h)}.") + " Nothing was typed.")
    f.lap("focus")
    items = look(h)                             # from here on: some apps show what they find while it is being typed
    before = set() if says(items, text) else before | {i.label for i in items}
    ok, said = h._do_type(text, stop, clear=True, home=home)
    f.lap("type")
    if not ok or said != "Typed." and not _until(lambda: look(h), lambda i: says(i, text), 1.0, stop)[0]:      # "Typed.": the whole field was read and is right
        return f.end("C", (said if said.startswith(C) else C + said) + " The search was not sent.")
    f.way = f"typed into “{it.label}”"
    if h._elsewhere(home):
        return f.end("C", f"“{text}” stands in the field, but another app came to the front, so the search was not sent.")
    h._key("Return", 1, stop)
    f.lap("send")
    return _tell(f, text, *results(h, before, text, stop), None if desk else h, here, stop)
