"""A search field or an address bar asked for as a KIND of control, and why something was not found.

ax_tree.match() compares words only, so "search bar" missed a control macOS itself calls a search field (Finder), a field with
no name, and every Arabic way of saying it. Here the kind is read from what the app tells about the control (subrole, name,
placeholder, identifier, web id), asked for in the cheapest places first, and a failure says which kind of failure it was.
"""

from __future__ import annotations

import re
import sys
import time

import ApplicationServices as AX

import ax_tree as T

SURE = 0.9                  # a field this surely of the asked kind is taken without reading the rest of the window
MOST = 600                  # controls the short look may read
# Where a window keeps its content, not its own search field or address bar.
_CONTENT = {"AXWebArea", "AXTable", "AXOutline", "AXList", "AXRow", "AXTextArea", "AXBrowser", "AXGrid"}
_DISABLED_API, _NO_ANSWER = -25211, -25204

_FIELD_EN = r"(?: (?:field|box|bar|input|text ?field|text box))"
_SEARCH = re.compile(rf"(?:search{_FIELD_EN}?|searchbar|searchbox)|(?:(?:خانه|حقل|مربع|شريط|مكان|صندوق) )?(?:ال)?بحث|buscar|rechercher|suche")
_ADDRESS = re.compile(r"(?:address|url|location)(?: and search)? bar|(?:url|web address) (?:field|box)|omnibox|address and search"
                      r"|شريط (?:ال)?(?:عنوان|عناوين|رابط)|(?:خانه|حقل) (?:ال)?رابط")
_NAMED_SEARCH = re.compile(r"\bsearch\b|بحث|\b(?:suche|suchen|buscar|busqueda|rechercher|recherche|cerca|pesquisar|zoeken)\b|поиск|検索|搜索|검색")
_NAMED_FILTER = re.compile(r"\bfilter\b|\bfind\b|looking for")
# the only field of a page is not taken for the search field when it plainly asks for something else
_OTHER = re.compile(r"mail|phone|name|password|code|comment|reply|message|\badd\b|write|بريد|جوال|هاتف|اسم|رمز|تعليق|رساله|اكتب")
_ID_QUERY = re.compile(r"query|^q$", re.I)
_BROWSER = re.compile(r"safari|chrome|chromium|firefox|brave|edgemac|microsoft edge|thebrowser|vivaldi|opera|torbrowser|\borion\b", re.I)


def browser(pid: int) -> bool:
    """A browser: what stands outside its page is its own, the address bar above all."""
    return bool(_BROWSER.search(f"{T.who(pid)} {T._app_name(pid)}"))


def page_only(items: list, pid: int, query: str) -> list:
    """"search" in a browser means the page: its own fields are not candidates. "address bar" asks for them by name."""
    k = kind(query)
    if not k or k[0] != "search" or not browser(pid):
        return items
    return [r for r in items if r.page or "AX" + r.role not in T.FIELDS]
_NAMED_ADDRESS = re.compile(r"\baddress\b.*\b(?:bar|search)\b|\burl\b|search or (?:enter|type)\b.*\b(?:address|website)|عنوان (?:url|الموقع|ويب)")
_ID_SEARCH = re.compile(r"search", re.I)
_ID_ADDRESS = re.compile(r"omnibox|url[-_]?bar|address[-_ ]?(?:and[-_ ]?search[-_ ]?)?(?:bar|field)|WEB_BROWSER_ADDRESS", re.I)


def kind(query: str) -> tuple[str, bool] | None:
    """("search" | "address", said as a field) when these words name a kind of control and nothing more.
    "search messages" or "Search settings" are names: those stay with the words."""
    q = re.sub(r"^(?:the|a) ", "", T.norm(query))
    if _ADDRESS.fullmatch(q):
        return "address", True
    if _SEARCH.fullmatch(q):
        return "search", q not in ("search", "بحث", "البحث")
    return None


def _score(k: str, el, role: str, page: bool) -> float:
    """How surely this control is of that kind, from what the app says about it."""
    if role not in T.FIELDS and role != "AXButton":
        return 0.0
    sub, title, desc, hint, help_, ident, dom, classes, by = T._many(el, [
        "AXSubrole", "AXTitle", "AXDescription", "AXPlaceholderValue", "AXHelp", "AXIdentifier", "AXDOMIdentifier",
        "AXDOMClassList", "AXTitleUIElement"])
    if sub == "AXSecureTextField" or role == "AXButton" and sub != "AXSearchField":
        return 0.0
    names = [T.norm(T._clean(v)) for v in (title, desc, hint, help_, T._attr(by, "AXValue") if by is not None else "") if v]
    ids = " ".join(str(v) for v in (ident, dom, *(classes or [])) if v)
    address = not page and (bool(_ID_ADDRESS.search(ids)) or any(_NAMED_ADDRESS.search(n) for n in names))
    if k == "address":
        return 0.97 if address else 0.0
    if address:
        return 0.8          # it searches too, but a page's or an app's own search field comes first
    if sub == "AXSearchField" or role == "AXSearchField":
        return 0.96
    if _in_search_region(el):
        return 0.95
    if any(_NAMED_SEARCH.search(n) for n in names):
        return 0.93
    if _ID_SEARCH.search(ids) or dom and _ID_QUERY.search(str(dom)):
        return 0.91
    return 0.82 if any(_NAMED_FILTER.search(n) for n in names) else 0.0


def _in_search_region(el) -> bool:
    """Inside what the page marks as its search region (role="search")."""
    for _ in range(6):
        el = T._attr(el, "AXParent")
        if el is None:
            return False
        sub, role = T._many(el, ["AXSubrole", "AXRole"])
        if sub == "AXLandmarkSearch":
            return True
        if role in ("AXWebArea", "AXWindow"):
            return False
    return False


def _item(el, role: str, fr, score: float, focus, page: bool):
    title, desc, enabled = T._many(el, ["AXTitle", "AXDescription", "AXEnabled"])
    label, value = T._clean(title) or T._clean(desc), ""
    if role in T.FIELDS:
        label, value = T._field(el, role, label)
    return T.Item(role.removeprefix("AX"), label, fr, el, True, enabled is not False and enabled != 0,
                  focused=focus is not None and el == focus, value=value, score=score, page=page)


def _best(items: list) -> list:
    return sorted(items, key=lambda r: (-r.score, not r.focused, r.frame[1], r.frame[0]))


def targeted(k: str, windows: list, focus, end: float, page: bool = False) -> list:
    """The sure ones, found without reading the whole window: first the window's own controls (toolbar, sidebar top),
    then web content asked for its text fields only (WebKit and Chromium answer that; others say nothing).
    [] = nothing sure here, so the full look is needed. page: a browser, where only the page has a search field."""
    found, webs, seen = [], [], 0
    queue = [(w, None, False) for w in windows]
    i = 0
    while i < len(queue) and seen < MOST and time.monotonic() < end:
        el, clip, bar = queue[i]
        i, seen = i + 1, seen + 1
        role, pos, size, kids = T._many(el, ["AXRole", "AXPosition", "AXSize", "AXChildren"])
        fr = T._rect(pos, size)
        if fr and clip and not T._inside(fr, clip):
            continue
        if role == "AXWebArea":
            webs.append(el)
            continue
        if fr and not (page and k == "search") and (score := _score(k, el, role or "", False)) >= SURE:
            found.append(_item(el, role, fr, score + 0.01 * bar, focus, False))   # in the toolbar: the window's own
        if role in _CONTENT:
            continue
        if role in ("AXWindow", "AXScrollArea", "AXSheet", "AXPopover") and fr:
            clip = T._cut(fr, clip) if clip else fr
        queue.extend((c, clip, bar or role == "AXToolbar") for c in kids or [])
    if not found and k == "search":
        for web in webs[:4]:
            T.asked[0] += 1
            err, got = AX.AXUIElementCopyParameterizedAttributeValue(web, "AXUIElementsForSearchPredicate", {
                "AXSearchKey": "AXTextFieldSearchKey", "AXResultsLimit": 20, "AXDirection": "AXDirectionNext",
                "AXImmediateDescendantsOnly": False, "AXVisibleOnly": True}, None)
            for el in (got or []) if err == 0 else []:
                role, pos, size = T._many(el, ["AXRole", "AXPosition", "AXSize"])
                if (fr := T._rect(pos, size)) and (score := _score(k, el, role or "", True)) >= SURE:
                    found.append(_item(el, role, fr, score, focus, True))
    return _best(found)


def _nameless(el) -> bool:
    title, desc, hint, help_, by, sub = T._many(el, ["AXTitle", "AXDescription", "AXPlaceholderValue", "AXHelp", "AXTitleUIElement", "AXSubrole"])
    return by is None and sub != "AXSecureTextField" and not any(T._clean(v) for v in (title, desc, hint, help_))


def weigh(k: str, explicit: bool, items: list, everything: list, page: bool = False) -> list:
    """After the full look: what a control IS counts next to what it is called. items: ranked by words; everything: all that was read."""
    have = {id(r): r for r in items}
    for it in everything:
        role = "AX" + it.role
        if role not in T.FIELDS and not (role == "AXButton" and (id(it) in have or it.sub == "AXSearchField")):
            continue
        if it.frame[2] and (score := _score(k, it.el, role, it.page)) > it.score:
            it.score = score
            have[id(it)] = it
    out = _best(list(have.values()))
    if sure := [r for r in out if r.score >= SURE and r.visible and ("AX" + r.role in T.FIELDS or r.role == "Button")]:
        return sure
    # No field: a control that says "Search" opens one. "search field" already found it by its words; the other ways of saying it do now too.
    if k == "search" and explicit and not any(r.score >= T.PRESS_MIN for r in out):
        for it in everything:
            # the whole name, not a part of it: "Search history" is another thing
            if "AX" + it.role in T.ACTIONABLE and "AX" + it.role not in T.FIELDS and T.norm(it.label) in ("search", "بحث", "ابحث", "البحث"):
                it.score = max(it.score, 0.9)
                have[id(it)] = it
        out = _best(list(have.values()))
        if any("AX" + r.role in T.ACTIONABLE and r.score >= T.PRESS_MIN for r in out):
            out = [r for r in out if "AX" + r.role not in T.TEXTY]      # a button before a caption that says the same
    # The only text field. On a page: unless it plainly asks for something else, and before a button that says Search.
    # In an app's own window: only with no name at all and nothing else that could be meant.
    fields = [r for r in everything if "AX" + r.role in T.FIELDS and r.visible and (r.page or not page)]
    if k != "search" or not explicit or len(fields) != 1 or fields[0].role == "TextArea" or not fields[0].enabled:
        return out
    only = fields[0]
    if any("AX" + r.role in T.FIELDS and r.score >= T.PRESS_MIN for r in out):
        return out
    if only.page:
        if _OTHER.search(T.norm(only.label)) or T._attr(only.el, "AXSubrole") == "AXSecureTextField":
            return out
    elif any(r.score >= T.PRESS_MIN for r in out) or not _nameless(only.el):
        return out
    only.score = 0.99       # over a button's word match: she is asked for a field
    return [only, *[r for r in out if r is not only]]


# ---- why it was not found ----------------------------------------------------------------------------------
_failed: dict[tuple, float] = {}        # what was looked for in vain, and when


def again(pid: int, query: str) -> bool:
    """Was exactly this looked for in a complete look, in vain, a moment ago?"""
    return time.monotonic() - _failed.get((pid, T.norm(query)), -1e9) < 30.0


def moved() -> None:
    """She did something that worked: another page or window may be there now, so what was not found before is looked for with patience again."""
    _failed.clear()


def _err(el, name: str) -> tuple[int, object]:
    err, v = AX.AXUIElementCopyAttributeValue(el, name, None)
    return err, v


# ax_tree's codes in the words of the numbers (search_stats.py)
WORDS = {"permission": "no permission", "not_ready": "app not ready", "no_window": "app not ready", "timeout": "too slow",
         "not_found": "not found", "hidden": "hidden", "not_accessible": "not accessible", "wrong_window": "wrong window", "ax_failure": "ax failure"}


def why_not(pid: int, query: str, seen: dict, app: str, items: list, want: str = "", lead: str = "No control called") -> tuple[str, str]:
    """(code, what to tell her) after a search in vain. When even asking why fails, the plain answer and no code."""
    try:
        return _why_not(pid, query, seen, app, items, want, lead)
    except Exception as e:  # noqa: BLE001 - a reason is never worth losing the answer
        print(f"[hands] can't tell why it was not found: {type(e).__name__}", file=sys.stderr, flush=True)
        hint = ", ".join(f"“{r.label}”" for r in items[:5] if r.label)
        return "", f"{lead} “{query}” in {app}." + (f" Closest: {hint}." if hint else "")


def _why_not(pid: int, query: str, seen: dict, app: str, items: list, want: str = "", lead: str = "No control called") -> tuple[str, str]:
    """(code, what to tell her) after a search in vain. Only "not_found" says anything about the control itself."""
    app = T._clean(app) or "the app"
    cant = f"Couldn't look for “{query}” in {app}: "
    if not getattr(AX, "AXIsProcessTrusted", lambda: True)():
        return "permission", (cant + "macOS does not let Orbit read controls (Accessibility permission). This says nothing about whether "
                              "it is there. Don't retry: tell him to allow Orbit in Privacy & Security > Accessibility.")
    root = T._root(pid)
    err, windows = _err(root, "AXWindows")
    if err == _NO_ANSWER:
        return "not_ready", cant + "the app is not answering yet (busy or still starting). Wait ({\"wait\": 2}), then try once."
    if err == _DISABLED_API:
        return "ax_failure", cant + "Accessibility refused the request. Don't retry it: take a screenshot and work from the picture."
    windows = list(windows or [])
    if T._attr(root, "AXHidden") is True:
        return "no_window", cant + f"the whole app is hidden. Bring it up ({{\"open\": \"{app}\"}}), then try again."
    win = _err(root, "AXFocusedWindow")[1]
    if win is None and not windows:
        if err:
            return "ax_failure", cant + f"Accessibility failed (error {err}). Take a screenshot and work from the picture."
        return "no_window", (cant + "it has no window that can be read (closed, minimised or on another desktop). "
                             f"Bring its window up first ({{\"open\": \"{app}\"}}), then try again.")
    if windows and all(T._attr(w, "AXMinimized") for w in windows):
        return "no_window", cant + f"its window is minimised. Bring it up ({{\"open\": \"{app}\"}}), then try again."
    n = seen.get("n", 0)
    if seen.get("cut") or seen.get("late") or seen.get("silent", 0) > 2:
        return "timeout", (f"Didn't finish looking for “{query}” in {app}: it stopped after {n} controls (slow or not answering), so it "
                           "may well be there. Don't say it is missing: take a screenshot, or wait and try once.")
    if loading(seen) or n < 20 and time.monotonic() - T._woke_at.get(pid, -1e9) < 3.0:
        return "not_ready", (cant + "part of its window is still empty (content loading). Wait for it ({\"wait\": 2}), then try once; "
                             "if it stays empty, take a screenshot.")
    k = kind(query)
    k = k if k and (k[1] or want == "field") else None
    if k and k[0] == "search" and browser(pid) and not seen.get("web"):
        return "not_ready", (cant + "none of the page's content could be read, so whether it has a search field is unknown. Wait "
                             "({\"wait\": 2}) and try once, or take a screenshot. For the browser's own field say \"address bar\".")
    if k:
        end = time.monotonic() + 0.4
        for w in [w for w in windows[:6] if w != win]:
            if targeted(k[0], [w], None, end):
                return "wrong_window", (f"“{query}” is not in the front window of {app}, but another of its windows "
                                        f"(“{T._clean(T._attr(w, 'AXTitle'))[:40]}”) has one. Bring that window up first.")
    there = T.scan(pid=pid, budget=0.5, menus=False, far=False)[1]       # what the window does show
    if n <= 5 and not any("AX" + r.role in T.ACTIONABLE for r in there):
        return "not_accessible", (cant + f"it shows Accessibility almost nothing ({n} controls), so its interface is drawn, not "
                                  "readable. Take a screenshot and click what you see.")
    _failed[(pid, T.norm(query))] = time.monotonic()
    if not (k and browser(pid)) and win is not None and (name := _hidden(win, query, k, time.monotonic() + 0.3)) is not None:      # a browser's own field has a way of its own (Cmd+L)
        return "hidden", (f"“{name or query}” is there in {app}, but hidden right now: folded away, or in a part that is closed. Don't say it is "
                          "missing. Open what holds it first (its tab, sidebar, panel or menu), then try once.")
    hint = ", ".join(f"“{r.label}”" for r in items[:5] if r.label)
    text = f"{lead} “{query}” in {app}." + (f" {'Closest' if lead.startswith('No ') else 'It could be'}: {hint}." if hint else "")
    if k:
        names = []
        for it in page_only(there, pid, query):
            if "AX" + it.role in T.FIELDS and it.visible:
                names.append(f"“{it.label[:40]}”" if it.label else "one with no name")
        text += f" None of the {n} controls in this view is marked as {'a search field' if k[0] == 'search' else 'the address bar'}."
        text += (f" Text fields here: {', '.join(names[:4])}." if names else " This view has no text field at all.")
        text += " It may be on another view (go back, or open its search first); else look at a screenshot. Don't repeat this search."
        if k[0] == "search" and browser(pid):
            text += " The address bar was not used; for a web search say \"address bar\"."
    else:
        text += f" (Read all {n} controls of the front window; it may be drawn only, or on another view.)"
    return "not_found", text


def _hidden(win, query: str, k, end: float) -> str | None:
    """Its name when the window does hold it, but it says itself that it is hidden, or it has no size: ax_tree leaves such a control out. None = it isn't there."""
    queue, i = [(win, False, False)], 0
    while i < len(queue) and i < 4000 and time.monotonic() < end:
        el, off, page = queue[i]
        i += 1
        role, title, desc, hint, pos, size, hid, kids = T._many(el, ["AXRole", "AXTitle", "AXDescription", "AXPlaceholderValue", "AXPosition", "AXSize", "AXHidden", "AXChildren"])
        off = off or hid is True
        if role in T.ACTIONABLE and (off or size is not None and T._rect(pos, size) is None):
            names = [n for v in (title, desc, hint) if (n := T._clean(v))]
            if k and _score(k[0], el, role, page) >= SURE or any(T.match(query, n) >= 0.75 for n in names):       # 0.75: every word of it, not a part of one
                return names[0] if names else ""
        queue.extend((c, off, page or role == "AXWebArea") for c in kids or [])
    return None


def loading(seen: dict) -> bool:
    """Is what the window is for still empty? A big empty area next to everything else is a video, a map or an advertisement, and stays empty for ever."""
    return bool(seen.get("hollow")) and (seen.get("inside", 0) < 20 if seen.get("pages") else seen.get("n", 0) < 30)


def patient(seen: dict, before: int) -> bool:
    """Is the content still coming in? Then waiting a little longer is worth it."""
    return loading(seen) or seen.get("n", 0) > before + max(3, before // 10)
