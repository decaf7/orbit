"""Numbers on the buttons: "show numbers", then "click 7". For what has no name, or shares it with another button.

Works without Claude. A number means the very control it was drawn on: when that one has moved, changed or gone, or another
window is in front, nothing is pressed. What sends, pays or deletes still goes to Claude, who is told what it is."""
from __future__ import annotations

import threading
import time

SECONDS = 25.0
MOST = 60
ROLES = {"Button", "Link", "CheckBox", "RadioButton", "Tab", "PopUpButton", "MenuButton", "TextField", "TextArea", "SearchField", "ComboBox",
         "DisclosureTriangle", "MenuItem"}
_lock = threading.Lock()
_shown: dict = {}                # {"items": {7: Item}, "pid": the app they belong to, "until": monotonic}


def active() -> bool:
    return bool(_shown) and time.monotonic() < _shown["until"]


def choose(items: list, most: int = MOST) -> list:
    """What gets a number, in reading order. Two things at one place (a link around a button) are one."""
    seen, out = [], []
    for it in items:
        x, y, w, h = it.frame
        if it.role not in ROLES or not it.visible or not it.enabled or w < 6 or h < 6:
            continue
        cx, cy = it.center
        if any(abs(cx - a) < 9 and abs(cy - b) < 9 for a, b in seen):
            continue
        seen.append((cx, cy))
        out.append(it)
    out.sort(key=lambda i: (round(i.center[1] / 14), i.frame[0]))
    return out[:most]


def spots(items: list) -> list[tuple[float, float]]:
    """Beside its control when there is room, so that the words stay readable; else on its corner."""
    out: list[tuple[float, float]] = []
    for it in items:
        x, y, w, h = it.frame
        free = lambda px, py, own: px > 13 and py > 13 and not any(abs(px - a) < 25 and abs(py - b) < 19 for a, b in out) and (          # noqa: E731
            own or not any(o is not it and o.frame[0] - 11 < px < o.frame[0] + o.frame[2] + 11 and o.frame[1] - 8 < py < o.frame[1] + o.frame[3] + 8 for o in items))
        tries = ((x - 13, y + h / 2, False), (x + 5, y + 4, True), (x + w - 5, y + 4, True), (x + 5, y + h - 4, True), (x + w - 5, y + h - 4, True))
        out.append(next(((px, py) for px, py, own in tries if free(px, py, own)), (max(13.0, x + 5), max(13.0, y + 4))))
    return out


def show() -> list[dict]:
    """[{n, x, y}] in screen points, for the overlay; [] when nothing here can be numbered."""
    import ax_tree
    pid = ax_tree.front_pid()
    got = choose(ax_tree.scan("", pid, budget=0.9, menus=False, far=False)[1])
    with _lock:
        _shown.clear()
        if got:
            _shown.update(items=dict(enumerate(got, 1)), pid=pid, until=time.monotonic() + SECONDS)
    return [{"n": n, "x": x, "y": y} for n, (x, y) in enumerate(spots(got), 1)]


def hide() -> None:
    with _lock:
        _shown.clear()


def pick(n: int) -> tuple[bool, bool, str]:
    """(done, sure of it, what happened). The numbers are gone afterwards, because the page may have changed."""
    import ax_tree
    import button_names
    with _lock:
        had = dict(_shown)
        _shown.clear()
    if not had or time.monotonic() > had["until"]:
        return False, False, "no numbers are showing any more"
    it = had["items"].get(n)
    if it is None:
        return False, False, f"there is no number {n}; the last one was {len(had['items'])}"
    what = f"number {n} was the {it.role} “{it.label}”"
    if ax_tree.front_pid() != had["pid"]:
        return False, False, f"{what}, but another app is in front now; nothing was pressed"
    now = ax_tree._frame(it.el)
    if not now or any(abs(a - b) > 6 for a, b in zip(now, it.frame)):
        return False, False, f"{what}, but it has moved or gone; nothing was pressed"
    if button_names.careful(it.label):
        return False, False, f"{what}; that one needs a careful look first, so nothing was pressed"
    was = button_names.state(it)
    how = ax_tree.activate(it.el, "AX" + it.role)
    if how not in ("pressed", "selected", "focused"):
        return False, False, f"{what}; it can't be pressed directly ({how}), so nothing was pressed"
    if (did := button_names.seen(it, how, was)) is False:
        return False, True, f"{what}; it was pressed, but it stands as before"
    return True, bool(did), f"{how} {what}"
