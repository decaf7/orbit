"""Buttons by name: "click Settings", "where is the save button". Found by their words in the window in front, without Claude.

Only when exactly one control there has exactly that name, and pressing it can't send, pay, delete or sign anything. In every other case this
says no within half a second, and Claude does it the careful way."""
from __future__ import annotations

import re
import time

PRESSABLE = {"Button", "Link", "CheckBox", "RadioButton", "Tab", "PopUpButton", "MenuButton"}
CAREFUL = re.compile(
    r"\b(?:send|reply|post|publish|tweet|submit|share|pay|buy|order|purchase|checkout|check out|book|subscribe|unsubscribe|donate|transfer|delete|remove|erase|trash|discard|clear|empty|reset|"
    r"quit|shut|restart|log ?out|sign ?out|leave|end|call|join|answer|accept|agree|allow|confirm|approve|authorize|block|report|unfriend|install|uninstall|format|replace|overwrite|"
    r"don t save|place|vote|apply|like|love|react|heart|upvote|downvote|rate|repost|retweet|tip|gift|bid|renew|upgrade|sign(?! in| up)|enroll|record|start|follow|unfollow)\b"
    r"|ارسال|ارسل|رد|نشر|انشر|شارك|ادفع|دفع|شراء|اشتر|طلب|اشترك|اشتراك|حذف|احذف|مسح|امسح|ازاله|تسجيل|خروج|مغادره|اتصال|اتصل|انضم|قبول|موافق|تاكيد|سماح|حظر|ابلاغ|تثبيت|انهاء|اعجاب|اعجبني|لايك|ترقيه|توقيع", re.I)


def careful(name: str) -> bool:
    import ax_tree
    return bool(CAREFUL.search(ax_tree.norm(name)))


# A click where the pointer stands is made without a question, so whatever her tools would ask about or hold back for two seconds (mac_mcp._gate) is
# refused here, and more: on a page that sells something, "Continue" pays as well.
_ASKED = re.compile(
    r"\b(?:grant|give|authori[sz]\w*|public|owner\w*|merge|deploy\w*|promote|live|force|deactivate|terminate|close|cancel|factory|bypass|withdraw|trial|subscription|quote|invit\w*|request|unsend|undo|trust|"
    r"continue|proceed|next|confirm\w*|submit\w*|complete|finish|ok|okay|yes|agree|understand|verify|purchase\w*|payment|booking|reservation|reserve|bin|move|cash|money|funds|recharge|top up|pre ?order|"
    r"run|open anyway|turn (?:on|off)|enable|disable|eject)\b|\d\s*(?:sar|sr|usd|eur|gbp|aed|riyals?|dollars?|euros?)\b|\b(?:sar|sr|usd|eur|gbp|aed)\s*\d"
    r"|حذف|نشر|غرد|تغريد|تفويض|منح|اعطاء|نقل|ملكي|تعطيل|اغلاق|الغاء|افراغ|افرغ|سداد|سدد|دفع|حول|تحويل|تبرع|شحن|اشحن|جدد|تجديد|اعاده|متابع|تابع|استمر|التالي|تاكيد|اكد|نعم|اتمام|اكمل|اكمال|انهاء|اعتماد|تقديم|مشارك|دعو|حجز|محو|عام|موافق|اوافق|اقبل|قبول|ريال|شراء|حواله", re.I)
_MONEY = re.compile(r"[$€£¥﷼]|ر\.?\s?س")
ASKS_HIM = ("osascript", "securityagent", "coreautha", "loginwindow")        # only the user may answer these; the names are the same in every language


def under(x: float, y: float) -> int:
    """The app whose window lies on top at this point. Her own face doesn't count: it lets clicks through."""
    import ax_tree
    import Quartz
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []:
        b, pid = w["kCGWindowBounds"], int(w["kCGWindowOwnerPID"])
        if w.get("kCGWindowAlpha", 1) > 0 and b["X"] <= x < b["X"] + b["Width"] and b["Y"] <= y < b["Y"] + b["Height"] and not ax_tree._herself(pid):
            return pid
    return 0


def his_question(app: str) -> bool:
    """macOS wants a password or a fingerprint, in this app or in any window on the screen: neither a key nor a click of hers belongs there."""
    import Quartz
    rows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
    return app.lower() in ASKS_HIM or any(str(w.get("kCGWindowOwnerName") or "").lower() in ASKS_HIM and w.get("kCGWindowAlpha", 1) > 0 for w in rows)


def not_here(x: float, y: float, how: str) -> str:
    """Why a click at this point needs a careful look first; "" when it can be made at once. how: left, right or double."""
    import os
    import ax_tree
    import safety
    pid = under(x, y)
    if not pid or pid != ax_tree.front_pid():
        return "the pointer is not over the window in front"
    if ax_tree._app_name(pid).lower() in ASKS_HIM:
        return "that window is for him: he answers it himself"
    if how == "right":
        return ""                                        # it only opens a menu
    el, _, _ = ax_tree.at(x, y)
    name = ax_tree._label(el) if el is not None else ax_tree.words_at(x, y)
    if name is None:
        return ""                                        # the text of an editor: it sets the cursor
    name = str(name).strip()
    if not name:
        return "what lies under the pointer has no name"
    if careful(name) or _ASKED.search(ax_tree.norm(name)) or _MONEY.search(name):
        return f"“{name[:60]}” needs a careful look first"
    if how == "double" and os.path.splitext(name)[1].lower() in safety.OPENS | {".app", ".sh", ".py", ".pkg", ".dmg", ".scpt", ".applescript", ".shortcut"}:
        return f"“{name[:60]}” is something that runs"
    return ""


def find(name: str, budget: float = 0.45):
    """The one visible control with exactly this name, or None."""
    import ax_tree
    want = ax_tree.norm(name)
    if not want:
        return None
    _, items = ax_tree.scan(name, budget=budget, menus=False, far=False)
    same = [it for it in items if it.role in PRESSABLE and it.visible and it.enabled and it.frame[2] > 2 and ax_tree.norm(it.label) == want]
    one = []
    for it in same:                                     # a link around a button counts once
        if not any(abs(it.center[0] - o.center[0]) < 12 and abs(it.center[1] - o.center[1]) < 12 for o in one):
            one.append(it)
    return one[0] if len(one) == 1 else None


TELLS = {"CheckBox", "RadioButton", "Switch"}           # these say themselves whether they are on; a button or a link may rightly look the same afterwards


def state(it):
    """On or off as the control itself says it; None when it has no such thing."""
    import ax_tree
    v = ax_tree._attr(it.el, "AXValue") if it.role in TELLS else None
    return v if isinstance(v, (bool, int, float)) else None


def seen(it, how: str, was) -> bool | None:
    """Did the press do something? None = it can't be known, False = the control stands as before."""
    if how == "focused":
        return True                                     # activate() has read that already
    if was is None:
        return None
    end = time.monotonic() + 0.4                         # a page changes its boxes a moment after the press
    while True:
        now = state(it)
        if now is None:
            return None                                 # it was drawn anew
        if now != was or it.role == "RadioButton" and now:
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.02)


def press(name: str) -> tuple[bool, bool, str]:
    """(done, sure of it, what happened)"""
    import ax_tree
    if careful(name):
        return False, False, f"“{name}” needs a careful look first"
    it = find(name) or (find(name[:-6]) if name.lower() == "play again" else None)      # no such button: then it is "press play", once more
    if it is None:
        return False, False, f"there is not exactly one visible control called “{name}”"
    was = state(it)
    how = ax_tree.press_item(it)
    if how not in ("pressed", "selected", "focused"):
        return False, False, f"“{it.label}” can't be pressed directly ({how}); nothing was pressed"
    if (did := seen(it, how, was)) is False:
        return False, True, f"“{it.label}” was pressed, but it stands as before"
    return True, bool(did), f"{how} {it.role} “{it.label}”"


def ring(name: str) -> dict | None:
    """A box around it, in screen points, or None."""
    it = find(name)
    if it is None:
        return None
    x, y, w, h = it.frame
    return {"type": "box", "x": x - 6, "y": y - 6, "x2": x + w + 6, "y2": y + h + 6, "color": "yellow", "text": ""}
