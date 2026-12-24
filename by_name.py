"""Buttons he names: "click Settings", "where is the save button". Found by their words in the window in front, without asking her mind.

Only when exactly one control there bears exactly that name, and pressing it can't send, pay, delete or sign anything. In every other case this
says no within half a second, and her mind does it the careful way."""
from __future__ import annotations

import re

PRESSABLE = {"Button", "Link", "CheckBox", "RadioButton", "Tab", "PopUpButton", "MenuButton"}
CAREFUL = re.compile(
    r"\b(?:send|reply|post|publish|tweet|submit|share|pay|buy|order|purchase|checkout|check out|book|subscribe|unsubscribe|donate|transfer|delete|remove|erase|trash|discard|clear|empty|reset|"
    r"quit|shut|restart|log ?out|sign ?out|leave|end|call|join|answer|accept|agree|allow|confirm|approve|authorize|block|report|unfriend|install|uninstall|format|replace|overwrite|"
    r"don t save|place|vote|apply|like|love|react|heart|upvote|downvote|rate|repost|retweet|tip|gift|bid|renew|upgrade|sign(?! in| up)|enroll|record|start|follow|unfollow)\b"
    r"|ارسال|ارسل|رد|نشر|انشر|شارك|ادفع|دفع|شراء|اشتر|طلب|اشترك|اشتراك|حذف|احذف|مسح|امسح|ازاله|تسجيل|خروج|مغادره|اتصال|اتصل|انضم|قبول|موافق|تاكيد|سماح|حظر|ابلاغ|تثبيت|انهاء|اعجاب|اعجبني|لايك|ترقيه|توقيع", re.I)


def careful(name: str) -> bool:
    import ax_tree
    return bool(CAREFUL.search(ax_tree.norm(name)))


def find(name: str, budget: float = 0.45):
    """The one control with exactly this name that can be seen now, or None."""
    import ax_tree
    want = ax_tree.norm(name)
    if not want:
        return None
    _, items = ax_tree.scan(name, budget=budget, menus=False, far=False)
    same = [it for it in items if it.role in PRESSABLE and it.visible and it.enabled and it.frame[2] > 2 and ax_tree.norm(it.label) == want]
    one = []
    for it in same:                                     # a link around a button is one thing for him
        if not any(abs(it.center[0] - o.center[0]) < 12 and abs(it.center[1] - o.center[1]) < 12 for o in one):
            one.append(it)
    return one[0] if len(one) == 1 else None


def press(name: str) -> tuple[bool, bool, str]:
    """(done, sure of it, what happened)"""
    import ax_tree
    if careful(name):
        return False, False, f"“{name}” needs a careful look first"
    it = find(name)
    if it is None:
        return False, False, f"there is not exactly one visible control called “{name}”"
    how = ax_tree.press_item(it)
    if how not in ("pressed", "selected", "focused"):
        return False, False, f"“{it.label}” can't be pressed directly ({how}); nothing was pressed"
    return True, False, f"{how} {it.role} “{it.label}”"


def ring(name: str) -> dict | None:
    """The drawing around it, in screen points, or None."""
    it = find(name)
    if it is None:
        return None
    x, y, w, h = it.frame
    return {"type": "box", "x": x - 6, "y": y - 6, "x2": x + w + 6, "y2": y + h + 6, "color": "yellow", "text": ""}
