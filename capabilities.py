"""Everything she can do, in one list. The orders and tools are read from the code itself; what each is for stands here.
Who does it: her quick rules, her local mind (free wording), or Claude with one of its tools.   .venv/bin/python -I capabilities.py [word]"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
# What each order is for, and whether she looks afterwards if it really happened. A new order without a line here fails the test.
ORDERS = {
    "open": ("open an app, a site or a folder", True), "quit": ("quit an app", True), "reopen": ("quit an app and open it again", True), "hide": ("hide an app", True),
    "short": ("one shortcut: duplicate a tab, pin or mute it or give it its own window, Safari's reader, find a word on the page, leave a dialog, the previous app, the next window, all windows, a private window, bookmark or print a page, history, bookmarks, cut, paste without its looks, delete the last word, a new line, the next field, a new folder in the Finder, a new note or document, Spotlight, emoji, a screenshot of one window or a part", False),
    "desktop": ("clear the desktop", True), "window": ("move, resize, two next to each other or swapped, minimize, full screen, close a window", True), "tab": ("new, close, the other tabs, next, last or closed tab", True),
    "site_tab": ("close or show the tab of one site", True), "page": ("back, forward, reload", True), "scroll": ("scroll", False), "zoom": ("zoom, text size", False),
    "press": ("press a key", False), "edit": ("copy, paste, undo, redo, save, select all", False), "type": ("type what he says", True), "touch": ("click something by its name", False), "click": ("click, right click or double click where the pointer stands", False),
    "point": ("point at something", False), "setup": ("check what is connected, and connect it", True), "numbers": ("show numbers on everything that can be clicked", False), "pick": ("click a number", False), "volume": ("volume, mute", True),
    "brightness": ("brightness", True), "appearance": ("dark or light mode", True), "media": ("play, pause, next, previous", False), "song": ("play a song by name, one she likes, or another one", True),
    "player": ("skip ahead or back in a video, its speed, subtitles, skip the intro, one song over and over, shuffle", True), "sleep": ("put the Mac to sleep, or only the screen", False),
    "video": ("play a video by name", True), "screenshot": ("screenshot", True), "lock": ("lock the screen", True), "tell": ("time, date, battery, weather, timers, sums, what is playing, Wi-Fi, free space, reminders, the next meeting, downloads, what is open, the link of the page, a phone number, his Shortcuts", True), "pane": ("open a page of System Settings", True), "undo_last": ("undo what she just did", True)}

LOOKS, BACK, STAYS = "changes nothing", "can be taken back", "stays"              # what a mistake costs the user


ORDERS["tell"] = (ORDERS["tell"][0] + ", how loud and how bright it is, free memory, how many tabs, the clipboard and clearing it, which app this is, the address in the network, whether he is online, how much of a video or song is left, his newest screenshot, her background jobs, which apps he has and which take the most memory, a stopwatch, the Mac kept awake or asleep in a while", ORDERS["tell"][1])


class Tool(NamedTuple):
    """One of Claude's tools. can_do.tool asks for needs before it is tried, mac_mcp._honest for mistake and proof after it, report.py for most."""
    needs: str               # only what it surely can't work without: permissions (keys of connections.py), "net", "app:This|or that"
    mistake: str
    most: float              # seconds; over it something is wrong. A first guess, like in can_do.py: facts.jsonl has the real ones (kind "tool")
    proof: str = ""          # how its answer shows that it worked; "" = it doesn't


CHANGED, FACE, KEPT, BACK_READ = "it says what changed on the screen", "her own face draws it", "it is written down", "it reads it back"
# calendar, contacts and reminders ask for themselves (maclife.route): there is a second way in, so a missing permission is no sure no.
TOOLS: dict[str, Tool] = {
    # mac_mcp.py: her eyes and hands
    "screenshot": Tool("screen", LOOKS, 6), "zoom": Tool("screen", LOOKS, 6), "elements": Tool("hands", LOOKS, 6), "read_screen": Tool("screen", LOOKS, 10), "windows": Tool("", LOOKS, 5),
    "do_steps": Tool("hands", STAYS, 75, "step by step"), "click": Tool("hands", STAYS, 10, CHANGED), "press": Tool("hands", STAYS, 10, CHANGED), "press_text": Tool("hands", STAYS, 15, CHANGED),
    "key": Tool("hands", STAYS, 10, CHANGED), "type_text": Tool("hands", STAYS, 60, BACK_READ), "drag": Tool("hands", BACK, 12), "move_mouse": Tool("hands", LOOKS, 5), "scroll": Tool("hands", LOOKS, 12),
    "wait": Tool("", LOOKS, 35), "window": Tool("hands", BACK, 10, "it looks where the window is"), "open_chat": Tool("hands app:WhatsApp|Discord", BACK, 40, "the name on the chat"),
    "read_form": Tool("hands", LOOKS, 20), "fill_form": Tool("hands", BACK, 180, BACK_READ), "confirm_with_user": Tool("", LOOKS, 120),
    "use_my_own_screen": Tool("", BACK, 6, "the screen answers"), "open_on_my_screen": Tool("", BACK, 20), "show_dev": Tool("", BACK, 10),
    # what she remembers and how she is
    "search_memory": Tool("", LOOKS, 5), "remember": Tool("", BACK, 5, KEPT), "forget": Tool("", STAYS, 5, "it counts the lines"), "from_now_on": Tool("", BACK, 3, KEPT), "choose_model": Tool("", BACK, 3, KEPT),
    "my_voice": Tool("", BACK, 3, KEPT), "action_speed": Tool("", BACK, 3, KEPT), "remind_me": Tool("", BACK, 3, "the list afterwards"), "move_orb": Tool("", BACK, 3, FACE), "gesture": Tool("", BACK, 5, FACE),
    "change_my_look": Tool("", BACK, 3, FACE), "move_text_box": Tool("", BACK, 3, FACE),
    # drawing
    "pencil": Tool("hands", STAYS, 300), "paint": Tool("app:Krita", BACK, 600, "the saved picture"), "annotate": Tool("", BACK, 5, FACE), "screen_brush": Tool("", BACK, 120, FACE),
    "artist": Tool("", BACK, 300, "the saved picture"), "write_on_screen": Tool("", BACK, 60, FACE),
    # her voice in an app, and other minds
    "voice_note": Tool("", BACK, 120, "the buttons of the recorder"), "start_background_job": Tool("net", BACK, 12, "its report"), "list_background_jobs": Tool("", LOOKS, 12),
    "cancel_background_job": Tool("", STAYS, 12, "the list of jobs"),
    # life_tools.py
    "teach_routine": Tool("", BACK, 3, KEPT), "routines": Tool("", LOOKS, 3), "change_routine": Tool("", BACK, 3, KEPT), "run_routine": Tool("", STAYS, 115, "each step says it"),
    "tell_me_when": Tool("", BACK, 5, KEPT), "waiting_for": Tool("", BACK, 3, "the list afterwards"), "calendar": Tool("calendar", LOOKS, 25), "add_to_calendar": Tool("calendar", BACK, 25, "the calendar's answer"),
    "reminders_app": Tool("reminders", BACK, 25, "the app's answer"), "contact": Tool("contacts", LOOKS, 15), "now_playing": Tool("", BACK, 6, "what sounds afterwards"),
    "play_song": Tool("", BACK, 40, "what the player says is on"), "play_video": Tool("net", BACK, 20), "open_page": Tool("net", BACK, 10), "write_note": Tool("app:Notes", BACK, 15, BACK_READ),
    "shortcut": Tool("", STAYS, 65), "find_files": Tool("", LOOKS, 20), "mac_facts": Tool("", LOOKS, 10), "weather": Tool("net", LOOKS, 15), "this": Tool("hands", LOOKS, 3),
    "replace_selection": Tool("hands", BACK, 6, "it gives back the old text"),
    # ability_tools.py
    "how_to": Tool("", LOOKS, 2), "download": Tool("net", BACK, 15, "she tells him when it is there"), "downloads": Tool("", BACK, 5, "the list afterwards"),
    "install_app": Tool("", BACK, 180, "the maker's signature"), "get_app": Tool("net", BACK, 20, "she tells him when it is there"), "player": Tool("", BACK, 8, "its sound"),
    "play_turn": Tool("hands screen", STAYS, 120, "the squares that changed"), "hold_keys": Tool("hands", STAYS, 65), "react_keys": Tool("hands screen", STAYS, 65),
    # media_tools.py
    "pin": Tool("", BACK, 3, FACE), "unpin": Tool("", BACK, 3, FACE), "transcribe": Tool("", LOOKS, 900), "taste": Tool("", STAYS, 3, "it counts them"), "followers": Tool("", LOOKS, 20),
    "call_me": Tool("", BACK, 3, KEPT), "make_picture": Tool("", BACK, 240, "the picture"), "make_video": Tool("", BACK, 15, "she tells him when it is ready"), "video_state": Tool("", LOOKS, 20),
    "tell_claude_code": Tool("", STAYS, 25, "it says who has read it"), "team_board": Tool("", BACK, 10, "the list afterwards"), "plan": Tool("", BACK, 3, FACE), "show_panel": Tool("", BACK, 3, FACE),
    "interpret": Tool("", BACK, 2, KEPT), "best_tool": Tool("", BACK, 3, KEPT), "watch_me": Tool("", BACK, 5, "the steps it saw"), "prove": Tool("", LOOKS, 8)}


@dataclass(frozen=True)
class Can:
    name: str
    what: str
    who: str                 # "rules" | "rules + local mind" | "Claude"
    checked: bool | None     # she looks if it worked; None = Claude looks for itself


def tools() -> dict[str, str]:
    """Claude's hands on this Mac: name -> first sentence of its description, read without starting anything."""
    out, main = {}, (HERE / "mac_mcp.py").read_text()
    for part in ("mac_mcp", *re.findall(r"(?m)^(\w+)\.register\(mcp", main)):          # a file that is served from there names its tools in NAMES
        body = ast.parse((HERE / f"{part}.py").read_text()).body
        names = next((ast.literal_eval(x.value) for x in body if isinstance(x, ast.Assign) and part != "mac_mcp" and ast.unparse(x.targets[0]) == "NAMES"), ())
        for f in body:
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and (f.name in names or any("mcp.tool" in ast.unparse(d) for d in f.decorator_list)):
                out[f.name] = " ".join((ast.get_docstring(f) or "").split()).split(". ")[0][:150]
    return out


ORDERS["tell"] = (ORDERS["tell"][0] + ", the time in a city, how far off a day is and which weekday, miles in kilometers and the like", ORDERS["tell"][1])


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
            t = TOOLS.get(c.name) if c.who == "Claude" else None
            print(f"{c.who:20} {c.name:22} {c.what}" + (f" [{t.needs or 'needs nothing'}; {t.mistake}; {t.most:g} s; {t.proof or ('' if t.mistake == LOOKS else 'nothing shows it')}]" if t else
                                                       " (not checked afterwards)" if c.checked is False else ""))
