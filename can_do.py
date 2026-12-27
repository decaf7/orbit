"""Can she do this now? One answer for every kind of order, from the code itself and from the Mac as it is this moment.
capabilities.py knows what each order is for and whether she looks afterwards; actions.py knows its parts. This file adds
what macOS must allow, whether it needs the internet, how bad a mistake is and how long it may take. A new order without a line here fails the test.

    can_do.now(Step("tell", {"what": "weather"}), see)  ->  Answer(ONLINE, "net", "That one needs the internet.", ...)
    .venv/bin/python -I can_do.py       the whole list"""
from __future__ import annotations

import ast
import functools
import inspect
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:          # run by hand with -I
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import actions
import capabilities
from capabilities import BACK, LOOKS, STAYS

YES, LATER, PERMISSION, ONLINE, NO = "available", "temporarily not", "permission missing", "online only", "unsupported"

# order: (permission: a key of connections.py, only where it surely never works without: a browser's tabs and Spotify can also be told by script,
#         internet: never / always / it depends, a mistake, seconds after which something is wrong)
# The seconds are a first guess: facts.jsonl has the real ones (kind "step"), take the slowest of a hundred. report.py names what took longer.
ROWS: dict[str, tuple[str, str, str, float]] = {
    "open": ("", "depends", BACK, 6), "quit": ("", "never", STAYS, 11), "reopen": ("", "never", STAYS, 20), "hide": ("hands", "never", BACK, 2), "desktop": ("", "never", BACK, 2),
    "window": ("hands", "never", BACK, 4), "tab": ("", "never", STAYS, 6), "site_tab": ("", "never", STAYS, 6), "page": ("", "never", BACK, 6), "scroll": ("hands", "never", LOOKS, 92),
    "zoom": ("hands", "never", BACK, 3), "press": ("hands", "never", STAYS, 3), "edit": ("hands", "never", STAYS, 3), "type": ("hands", "never", STAYS, 60), "touch": ("hands", "never", STAYS, 6), "click": ("hands", "never", STAYS, 3),
    "pick": ("hands", "never", STAYS, 3), "numbers": ("hands", "never", LOOKS, 3), "point": ("hands", "never", LOOKS, 3), "setup": ("", "never", LOOKS, 2), "volume": ("", "never", BACK, 2),
    "brightness": ("", "never", BACK, 1), "appearance": ("", "never", BACK, 3), "media": ("", "never", BACK, 4), "song": ("", "depends", BACK, 25), "video": ("", "always", BACK, 15),
    "player": ("", "never", BACK, 8), "sleep": ("", "never", BACK, 3), "screenshot": ("screen", "never", LOOKS, 5), "lock": ("", "never", BACK, 4), "tell": ("", "depends", STAYS, 6),
    "pane": ("", "never", LOOKS, 6), "short": ("hands", "never", BACK, 5), "undo_last": ("", "never", BACK, 3)}
SAY = {     # what is in the way: (English, Arabic)
    "net": ("That one needs the internet.", "هذا يحتاج نت."), "claude": ("For that I need a Claude account.", "هذا يحتاج حساب كلود."),
    "hands": ("I'm not allowed to use my hands on this Mac yet.", "ما عندي إذن أستخدم يديني على الماك."), "screen": ("I'm not allowed to see the screen yet.", "ما عندي إذن أشوف الشاشة."),
    "locked": ("The screen is locked.", "الشاشة مقفلة."), "tabs": ("There are no tabs in front.", "ما فيه تبويبات قدامك."), "page": ("There's no page in front.", "ما فيه صفحة قدامك."),
    "app": ("I can't find that on this Mac.", "ما لقيته على هالماك."), "light": ("I can't change this screen's brightness.", "ما أقدر أغير إضاءة هالشاشة."), "order": ("I don't know how to do that one.", "ما أعرف أسوي هذا.")}
# what she says still works, if it does now: (order, English, Arabic)
STILL = (("open", "apps", "التطبيقات"), ("window", "windows", "النوافذ"), ("volume", "sound", "الصوت"), ("type", "typing", "الكتابة"), ("tell", "timers", "المؤقت"))


@dataclass(frozen=True)
class Answer:
    state: str
    key: str = ""                # what is in the way; "hands" and "screen" are cards of connections.py
    en: str = ""
    ar: str = ""

    def __bool__(self) -> bool:
        return self.state == YES


@dataclass(frozen=True)
class Ability:
    id: str
    what: str
    parts: tuple[str, ...]       # what can be told with it, read from its handler (a window's size and corner go on to actions.window)
    permission: str
    internet: str
    mistake: str
    most: float
    checked: bool
    apps: tuple[str, ...] = ()   # it only works in these; empty: everywhere


@dataclass
class See:
    """What is true this moment, filled in by the app. It is asked before every order, so nothing in here may be slow."""
    online: Callable[[], bool] = lambda: True
    claude: Callable[[], bool] = lambda: True
    allowed: Callable[[str], str] = lambda key: "ok"                               # needs.state: "ok", "off", "unknown". Only a sure "off" stops her
    front: Callable[[], str] = lambda: ""                                          # "" = not known, so no reason
    locked: Callable[[], bool | None] = lambda: False
    dims: Callable[[], bool] = lambda: True                                        # has this screen a brightness?
    spotify: Callable[[], bool] = lambda: True
    has: Callable[[str], bool] = lambda app: True                                  # is this app on the Mac? "WhatsApp|Discord": one of them will do
    keep: float = 20.0                                                             # seconds a permission is believed: asking for the screen can start a program
    _kept: dict = field(default_factory=dict)

    def may(self, key: str) -> bool:
        t, said = self._kept.get(key, (-1e9, ""))
        if time.monotonic() - t > self.keep:
            said = self.allowed(key)
            if said != "off":                                                      # "off" is not kept: the user may be switching it on right now
                self._kept[key] = time.monotonic(), said
        return said != "off"


def _parts(fn) -> tuple[str, ...]:
    """The names its handler takes out of a: a["x"], a.get("x"), "x" in a."""
    src = inspect.getsource(fn)
    out = ["app"] if "_running(a, ar)" in src else []                                # the app it names, or the one in front
    for n in ast.walk(ast.parse(src)):
        mine = lambda x: isinstance(x, ast.Name) and x.id == "a"                    # noqa: E731
        k = n.slice if isinstance(n, ast.Subscript) and mine(n.value) else n.args[0] if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" \
            and mine(n.func.value) and n.args else n.left if isinstance(n, ast.Compare) and mine(n.comparators[0]) else None
        if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value not in (*out, "lang"):
            out.append(k.value)
    return tuple(out)


@functools.lru_cache(maxsize=1)
def all_() -> dict[str, Ability]:
    import quick_answers
    apps = {"tab": tuple(sorted(actions.TABBED)), "page": (*sorted(actions.BROWSERS), "Finder"), "site_tab": tuple(sorted(actions.CHROMIUM | {"Safari"}))}
    return {op: Ability(op, capabilities.ORDERS[op][0], tuple(dict.fromkeys(_parts(fn) + (_parts(quick_answers.tell) if op == "tell" else ()))), *ROWS[op], capabilities.ORDERS[op][1],
                        apps.get(op, ())) for op, fn in actions.OPS.items()}


def _net(op: str, a: dict, see: See) -> bool:
    """Does this very order need the internet? The time doesn't, the weather does."""
    if op == "tell":
        return a.get("what") in ("weather", "tomorrow", "rain")
    if op == "open":
        t = None if a.get("url") else actions.resolve(str(a.get("name", "")))
        return bool(a.get("url") or t and t.kind == "site")
    if op == "song":                                    # what is paused in Spotify may be on this Mac; a name has to be looked up
        return not (a.get("any") or a.get("swap")) or not see.spotify()
    return all_()[op].internet == "always"


def now(step: actions.Step, see: See) -> Answer:
    """The first thing in the way, the lasting ones first. Never raises: what can't be known is no reason to refuse."""
    no = lambda state, key: Answer(state, key, *SAY[key])                            # noqa: E731
    it, a = all_().get(step.op), step.args
    if it is None:
        return Answer(YES) if step.op == "routine" else no(NO, "order")
    try:
        if step.op == "open" and not a.get("url") and actions.resolve(str(a.get("name", ""))) is None:
            return no(NO, "app")
        if step.op == "brightness" and not see.dims():
            return no(NO, "light")
        if it.permission and not see.may(it.permission):
            return no(PERMISSION, it.permission)
        if step.op == "short" and a.get("what") == "shot_window" and not see.may("screen"):      # the only one of them that takes a picture
            return no(PERMISSION, "screen")
        if not see.online() and _net(step.op, a, see):
            return no(ONLINE, "net")
        if it.permission and see.locked():
            return no(LATER, "locked")
        front, away = see.front(), {"tab": "tabs", "page": "page"}.get(step.op)
        if away and front and a.get("act") != "new" and not a.get("app") and front not in it.apps:
            return no(LATER, away)
    except Exception as e:  # noqa: BLE001 - the order itself will show it
        print(f"[can: {step.op}: {type(e).__name__}: {e}]", flush=True)
    return Answer(YES)


BLOCKED = "not possible now: "                    # how a result says that nothing was tried
SURE = {"net", "hands", "screen", "locked"}       # with one of these in the way it is not even tried; about the others the order itself knows more


def stop(step: actions.Step, see: See) -> Answer | None:
    """Before an order: the reason why it surely can't work now, or None."""
    a = now(step, see)
    return a if a.key in SURE else None


def tool(name: str, see: See, asked: bool = False) -> Answer:
    """One of Claude's tools: it needs Claude, and Claude needs the internet. asked: Claude is calling it this moment, so only what the tool itself needs counts."""
    row = capabilities.TOOLS.get(name)
    if row is None:
        return Answer(NO, "order", *SAY["order"])
    needs = row.needs.split()
    key = "net" if (not asked or "net" in needs) and not see.online() else "claude" if not asked and not see.claude() else \
        next((k for k in needs if k in ("hands", "screen") and not see.may(k)), "") or ("app" if any(k.startswith("app:") and not see.has(k[4:]) for k in needs) else "")
    return Answer({"net": ONLINE, "app": NO}.get(key, PERMISSION), key, *SAY[key]) if key else Answer(YES)


def still(see: See, ar: bool = False) -> str:
    """"apps, sound and timers": what really works now, for the sentence she says when the internet is gone."""
    words = [w[2] if ar else w[1] for w in STILL if now(actions.Step(w[0], {"name": "Finder"} if w[0] == "open" else {}), see)]
    return "، ".join(words) if ar else " and ".join(filter(None, (", ".join(words[:-1]), *words[-1:])))


if __name__ == "__main__":
    for x in all_().values():
        print(f"{x.id:11} {x.what[:46]:47} {', '.join(x.parts)[:44]:45} {x.permission or '-':7} net {x.internet:8} {x.mistake:18} {x.most:3.0f} s  {'checked' if x.checked else 'not checked'}")
