"""Everything she can do, in one list that is read from the code itself, so it can never be out of date.
Who does it: her quick rules, her local mind (free wording), or Claude with one of its tools.   .venv/bin/python -I capabilities.py [word]"""
from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
# What each order is for, and whether she looks afterwards if it really happened. A new order without a line here fails the test.
ORDERS = {
    "open": ("open an app, a site or a folder", True), "quit": ("quit an app", True), "reopen": ("quit an app and open it again", True), "hide": ("hide an app", True),
    "desktop": ("clear the desktop", False), "window": ("move, resize, minimize, full screen, close a window", True), "tab": ("new, close, next, last or closed tab", True),
    "site_tab": ("close or show the tab of one site", True), "page": ("back, forward, reload", True), "scroll": ("scroll", False), "zoom": ("zoom, text size", False),
    "press": ("press a key", False), "edit": ("copy, paste, undo, redo, save, select all", False), "type": ("type what he says", True), "touch": ("click something by its name", False),
    "point": ("point at something", False), "setup": ("check what is connected, and connect it", True), "numbers": ("show numbers on everything that can be clicked", False), "pick": ("click a number", False), "volume": ("volume, mute", True),
    "brightness": ("brightness", True), "appearance": ("dark or light mode", True), "media": ("play, pause, next, previous", False), "song": ("play a song by name, one she likes, or another one", True),
    "player": ("skip ahead or back in a video, its speed, subtitles, skip the intro", True), "sleep": ("put the Mac to sleep", False),
    "video": ("play a video by name", True), "screenshot": ("screenshot", True), "lock": ("lock the screen", True), "tell": ("time, date, battery, weather, timers, sums, what is playing, Wi-Fi, free space", True), "pane": ("open a page of System Settings", True), "undo_last": ("undo what she just did", True)}


@dataclass(frozen=True)
class Can:
    name: str
    what: str
    who: str                 # "rules" | "rules + local mind" | "Claude"
    checked: bool | None     # she looks if it worked; None = Claude looks for itself


def tools() -> dict[str, str]:
    """Claude's hands on this Mac: name -> first sentence of its description, read without starting anything."""
    out = {}
    for f in ast.parse((HERE / "mac_mcp.py").read_text()).body:
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and any("mcp.tool" in ast.unparse(d) for d in f.decorator_list):
            out[f.name] = " ".join((ast.get_docstring(f) or "").split()).split(". ")[0][:150]
    return out


def everything() -> list[Can]:
    import actions
    import instant
    import local_mind
    free = {"open", "quit", "hide", "reopen", "window", "volume", "brightness", "song", "video", "touch", "type", "point", "pane", "tell", "tab", "site_tab", "player", "pick", "undo_last"}            # the ones with a name or a number in them
    for say in local_mind.SAY.values():
        free |= {s.op for s in instant.match(say.replace("{it}", "the window"), "en", {"front_app": "Safari"}) or []}
    mine = [Can(op, ORDERS[op][0], "rules + local mind" if op in free else "rules", ORDERS[op][1]) for op in actions.OPS]
    return mine + [Can(n, w, "Claude", None) for n, w in tools().items()]


if __name__ == "__main__":
    word = " ".join(sys.argv[1:]).lower()
    for c in everything():
        if word in f"{c.name} {c.what}".lower():
            print(f"{c.who:20} {c.name:22} {c.what}" + (" (not checked afterwards)" if c.checked is False else ""))
