"""One search on the screen, in numbers: how long until it was found, how long until it was pressed, how many questions the app had to answer, how often the picture
was read, and if it did not work, which of these it was. They are different troubles with different cures, so they are never put into one word:
    not found        the window shows controls, none with these words        not accessible   it shows none at all (drawn by the app itself)
    app not ready    it has no window yet                                   wrong window     another app came to the front meanwhile
    no permission    macOS does not let her look                            too slow         the app was still answering when the time was up
    hidden           the window holds it, folded away or without a size
    disabled, several fit                                                   focus failed     the field is there and did not take the keyboard
    press failed     it is there and could not be pressed                   text not there   it had the keyboard, and the words did not arrive (kind "type")
Never a word of what she looked for."""
from __future__ import annotations

import functools
import time

import ax_tree

NOTE = lambda kind, **n: None        # noqa: E731 - mac_mcp.py puts its _note here
pics, _found = [0], [0.0]             # pictures read so far; when the control of this search was found
coded = [""]                          # the trouble, when the search itself could tell (search_field.why_not)


def found() -> None:
    """It is there; from now on it is about pressing it."""
    _found[0] = _found[0] or time.monotonic()


def why(said: str, field: bool, moved: bool) -> str:
    """Which trouble it was, from what the search said and what the last look saw."""
    if "stayed disabled" in said:
        return "disabled"
    if "controls fit" in said:
        return "several fit"
    if not said.startswith(("No control called", "Nothing called")) and "didn't appear" not in said and "isn't there" not in said:
        return "still there" if "is still there" in said else "focus failed" if field else "press failed"
    try:
        if not ax_tree.AX.AXIsProcessTrusted():
            return "no permission"
    except Exception:  # noqa: BLE001 - not known: then the look itself has to tell
        pass
    see = ax_tree.looked
    return "wrong window" if moved else "app not ready" if not see["win"] else "too slow" if see["late"] else "not found" if see["seen"] else "not accessible"


def counted(what: str):
    """Around a search that answers (did it work, what happened)."""
    def around(fn):
        @functools.wraps(fn)
        def run(*a, **kw):
            t0, asked, read, _found[0], coded[0] = time.monotonic(), ax_tree.asked[0], pics[0], 0.0, ""
            try:
                front = ax_tree.front_pid()
            except Exception:  # noqa: BLE001
                front = 0
            ok, said = fn(*a, **kw)             # called off: no line, he stopped it
            try:
                t, at = time.monotonic(), _found[0]
                field = what == "press" and "field" in (*a, *kw.values())
                NOTE("seek", what="field" if field else what, ok=int(bool(ok)), ms=round((t - t0) * 1000), **({"found": round((at - t0) * 1000)} if at else {}), ax=ax_tree.asked[0] - asked,
                     **({"pics": pics[0] - read} if pics[0] > read else {}), **({} if ok else {"fail": coded[0] or why(str(said), field, ax_tree.front_pid() != front)}))
            except Exception:  # noqa: BLE001 - a missing number must never cost him anything
                pass
            return ok, said
        return run
    return around
