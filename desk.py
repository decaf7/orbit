"""Her own screen: a private virtual display where she works while Dev keeps using his Mac.

How it stays out of Dev's way:
- The display is virtual (no monitor), parked diagonally off a corner of his screen so his
  pointer almost never wanders onto it.
- Apps are opened in the background (`open -g`) and their windows are moved onto her screen.
- Clicks go through Accessibility first (the control is pressed directly, no pointer at all),
  then as mouse events sent only to that app; keys and typing go only to her app's process.
  His pointer, keyboard focus and front app are never touched. Only if an app ignores all of that
  does she "borrow" the pointer for one click and put it, and his front app, right back.

The display lives in the process that created it (main.py); the tools (mac_mcp.py) find it by its
vendor id.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import Quartz

import keyboards

VENDOR, PRODUCT = 0x3A1B, 0x5A4D
W, H = 1440, 900
SHOT_W, SHOT_H = 1280, 800  # what she sees (same size class as her normal screenshots)
STATE = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "desk.json"  # which apps she moved there

_display = None  # the CGVirtualDisplay object; the screen exists while this is referenced


# ---- the screen itself (created by main.py) -----------------------------------------------
def create() -> int | None:
    """Make her screen. Returns its display id, or None if macOS refused."""
    global _display
    if _display is not None:
        return int(_display.displayID())
    import objc
    try:
        Desc = objc.lookUpClass("CGVirtualDisplayDescriptor")
        VD = objc.lookUpClass("CGVirtualDisplay")
        Sett = objc.lookUpClass("CGVirtualDisplaySettings")
        Mode = objc.lookUpClass("CGVirtualDisplayMode")
    except objc.error:
        return None
    d = Desc.alloc().init()
    d.setName_("Agent Screen")
    d.setMaxPixelsWide_(W)
    d.setMaxPixelsHigh_(H)
    d.setSizeInMillimeters_((520, 325))
    d.setProductID_(PRODUCT)
    d.setVendorID_(VENDOR)
    d.setSerialNum_(1)
    with objc.autorelease_pool():
        v = VD.alloc().initWithDescriptor_(d)
    if v is None:
        return None
    s = Sett.alloc().init()
    s.setHiDPI_(0)
    s.setModes_([Mode.alloc().initWithWidth_height_refreshRate_(W, H, 30.0)])
    if not v.applySettings_(s):
        return None
    _display = v
    did = int(v.displayID())
    for _ in range(30):  # wait until macOS lists it
        if did in display_ids():
            break
        time.sleep(0.1)
    _park(did)
    return did


def destroy() -> None:
    """Remove her screen; macOS moves its windows back to Dev's screen."""
    global _display
    import objc
    with objc.autorelease_pool():
        _display = None
    STATE.unlink(missing_ok=True)


def _park(did: int) -> None:
    """Put her screen diagonally off the top-left corner of the main screen."""
    main = Quartz.CGMainDisplayID()
    mb = Quartz.CGDisplayBounds(main)
    err, cfg = Quartz.CGBeginDisplayConfiguration(None)
    if err:
        return
    Quartz.CGConfigureDisplayOrigin(cfg, did, int(mb.origin.x - W), int(mb.origin.y - H))
    Quartz.CGCompleteDisplayConfiguration(cfg, Quartz.kCGConfigureForSession)


# ---- finding it (any process) ----------------------------------------------------------------
def display_ids() -> list[int]:
    err, ids, n = Quartz.CGGetOnlineDisplayList(16, None, None)
    return list(ids or [])[:n] if not err else []


def find() -> int | None:
    for did in display_ids():
        if Quartz.CGDisplayVendorNumber(did) == VENDOR and Quartz.CGDisplayModelNumber(did) == PRODUCT:
            return did
    return None


def active() -> bool:
    return find() is not None


def bounds() -> tuple[float, float, float, float]:
    b = Quartz.CGDisplayBounds(find())
    return b.origin.x, b.origin.y, b.size.width, b.size.height


# ---- seeing ----------------------------------------------------------------------------------
def screenshot():
    """Her screen as a PIL image (its own pixels: W x H)."""
    import mss
    from PIL import Image
    x, y, w, h = bounds()
    with mss.mss() as sct:
        raw = sct.grab({"left": int(x), "top": int(y), "width": int(w), "height": int(h)})
    return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX").resize((SHOT_W, SHOT_H), Image.BILINEAR)


def to_shot(gx: float, gy: float) -> tuple[int, int]:
    """Global screen points -> her screenshot pixels."""
    x, y, w, h = bounds()
    return round((gx - x) * SHOT_W / w), round((gy - y) * SHOT_H / h)


def to_global(px: float, py: float) -> tuple[float, float]:
    """Her screenshot pixels -> global screen points."""
    x, y, w, h = bounds()
    return x + px * w / SHOT_W, y + py * h / SHOT_H


# ---- apps and windows --------------------------------------------------------------------------
def _ax():
    import ApplicationServices as AS
    return AS


def _pid(app: str) -> int | None:
    """Process id of a running app by name. Asks the window server and Launch Services fresh each
    time: NSWorkspace's list never updates in a process without a run loop (like her tool server)."""
    want = app.lower().removesuffix(".app")
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID) or []:
        if (w.get("kCGWindowOwnerName") or "").lower() == want:
            return int(w["kCGWindowOwnerPID"])
    try:
        out = subprocess.run(["lsappinfo", "info", "-only", "pid", app], capture_output=True, text=True, timeout=2).stdout
        digits = "".join(ch for ch in out.split("=")[-1] if ch.isdigit())
        return int(digits) if digits else None
    except Exception:
        return None


def _unhide(pid: int) -> None:
    from AppKit import NSRunningApplication
    a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if a is not None and a.isHidden():
        a.unhide()
        time.sleep(0.3)


def _windows(pid: int) -> list:
    AS = _ax()
    err, wins = AS.AXUIElementCopyAttributeValue(AS.AXUIElementCreateApplication(pid), "AXWindows", None)
    return list(wins or []) if err == 0 else []


def _place(win, x: float, y: float, w: float | None = None, h: float | None = None) -> bool:
    AS = _ax()
    pos = AS.AXValueCreate(AS.kAXValueCGPointType, Quartz.CGPoint(x, y))
    ok = AS.AXUIElementSetAttributeValue(win, "AXPosition", pos) == 0
    if w and h:
        size = AS.AXValueCreate(AS.kAXValueCGSizeType, Quartz.CGSize(w, h))
        AS.AXUIElementSetAttributeValue(win, "AXSize", size)
    return ok


def _frame(win) -> tuple[float, float, float, float] | None:
    AS = _ax()
    e1, p = AS.AXUIElementCopyAttributeValue(win, "AXPosition", None)
    e2, s = AS.AXUIElementCopyAttributeValue(win, "AXSize", None)
    if e1 or e2:
        return None
    _, pt = AS.AXValueGetValue(p, AS.kAXValueCGPointType, None)
    _, sz = AS.AXValueGetValue(s, AS.kAXValueCGSizeType, None)
    return pt.x, pt.y, sz.width, sz.height


def _on_her_screen(fr) -> bool:
    x, y, w, h = bounds()
    cx, cy = fr[0] + fr[2] / 2, fr[1] + fr[3] / 2
    return x <= cx < x + w and y <= cy < y + h


def _remember(app: str, pid: int) -> None:
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        st = {}
    st["app"], st["pid"] = app, pid
    STATE.write_text(json.dumps(st))


def _mine_add(chrome_window_id: int) -> None:
    """Chrome windows she opened herself (the only ones she may ever close)."""
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        st = {}
    st.setdefault("mine", []).append(chrome_window_id)
    STATE.write_text(json.dumps(st))


def current() -> tuple[str, int] | tuple[None, None]:
    """The app she is working in on her screen."""
    try:
        st = json.loads(STATE.read_text())
        return st["app"], int(st["pid"])
    except (OSError, ValueError, KeyError):
        return None, None


def take(app: str, newest_only: bool = False, timeout: float = 8.0) -> str:
    """Move `app`'s windows (or only its newest one) onto her screen, filling it."""
    t0 = time.time()
    pid = None
    while time.time() - t0 < timeout:
        pid = _pid(app)
        if pid and _windows(pid):
            break
        time.sleep(0.2)
    if not pid:
        return f"{app} isn't running."
    _unhide(pid)  # a hidden app's windows stay invisible anywhere; unhiding doesn't bring it to the front
    wins = _windows(pid)
    if not wins:
        return f"{app} has no windows."
    x, y, w, h = bounds()
    for win in (wins[:1] if newest_only else wins):
        _place(win, x, y + 25, w, h - 25)
    _remember(app, pid)
    return f"{app} is on my screen."


def give_back(app: str = "") -> str:
    """Move her app's windows (or `app`'s) onto Dev's main screen so he can see them."""
    app = app or (current()[0] or "")
    pid = _pid(app) if app else None
    if not pid:
        return "Nothing to bring over."
    mb = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    n = 0
    for win in _windows(pid):
        fr = _frame(win)
        if fr and _on_her_screen(fr):
            _place(win, mb.origin.x + 80, mb.origin.y + 60, min(fr[2], mb.size.width - 160), min(fr[3], mb.size.height - 120))
            n += 1
    return f"Moved {n} window(s) of {app} to your screen." if n else f"{app} has nothing on my screen."


def open_here(target: str) -> str:
    """Open an app, file or URL in the background and put it on her screen."""
    t = target.strip()
    is_url = t.startswith(("http://", "https://")) or ("." in t and " " not in t and not t.startswith(("/", "~")) and not _is_app(t))
    if is_url:
        url = (t if t.startswith("http") else "https://" + t).replace('"', "%22")
        if not _chrome():       # asking AppleScript for it would open a window "Where is Google Chrome?" on his screen
            return ("Couldn't open it: web pages on my own screen need Google Chrome, and this Mac doesn't have it. "
                    "Offer to open the page in the browser on the user's screen instead.")
        x, y, w, h = bounds()
        # Work ONLY through a reference to the window just made: never "window 1" or "active tab"
        # of whatever is in front, which would be the user's own window and tabs.
        script = (f'tell application "Google Chrome"\n'
                  f' set w to make new window\n'
                  f' set URL of active tab of w to "{url}"\n'
                  f' set bounds of w to {{{int(x)}, {int(y) + 25}, {int(x + w)}, {int(y + h)}}}\n'
                  f' return id of w\n'
                  f'end tell')
        if _pid("Google Chrome") is None:
            try:
                subprocess.run(["open", "-g", "-a", "Google Chrome"], timeout=10)
            except subprocess.TimeoutExpired:           # the order went out: this Mac only needs long to say so
                pass
            began = time.time()
            while _loads("Google Chrome", window=time.time() - began < 1.5) and time.time() - began < SLOW and not _halted(began):
                time.sleep(0.1)
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15)
        except subprocess.TimeoutExpired:
            return "Couldn't see the page come up: Google Chrome was asked for it and does not answer yet. Look before you ask it again, or the page comes twice."
        if r.returncode != 0 or not r.stdout.strip().isdigit():
            return f"Couldn't open it: {r.stderr.strip()[:120]}"
        pid = _pid("Google Chrome")
        _remember("Google Chrome", pid)
        _mine_add(int(r.stdout.strip()))
        return "Opened it in a new Chrome window on my screen."
    if t.startswith("/") or t.startswith("~"):
        path = Path(t).expanduser()
        if not path.exists():
            return f"Couldn't find {t}."
        app = _app_for(path)
        pid0 = _pid(app) if app else None
        before = list(_windows(pid0)) if pid0 else []   # his own windows of that app stay where they are
        subprocess.run(["open", "-g", str(path)], timeout=10)
        return _take_new(app, before, ask=False) if app else "Opened it in the background."
    pid0 = _pid(t)
    before = list(_windows(pid0)) if pid0 else []
    r = subprocess.run(["open", "-g", "-a", t], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        return f"Couldn't find an app called {t}."
    return _take_new(t, before)


def _chrome() -> bool:
    from AppKit import NSWorkspace
    return NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_("com.google.Chrome") is not None


def _is_app(name: str) -> bool:
    """zoom.us is an app here, not only a website."""
    from options import installed_apps
    return name.lower() in installed_apps().lower().split(", ")


def _app_for(path: Path) -> str | None:
    from AppKit import NSWorkspace
    from Foundation import NSURL
    url = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.fileURLWithPath_(str(path)))
    return Path(str(url.path())).stem if url is not None else None


SLOW = 30.0             # so long an app that is still starting is waited for, on her own screen


def _halted(since: float) -> bool:
    import options
    return options.halted(since)


def _loads(app: str, window: bool = False) -> bool:
    """It is still on its way: no process yet, or it has not launched yet. window: nor shown its first window."""
    import starting
    if not (pid := _pid(app)):
        return True
    now = starting.look(pid)
    return now is not None and (not now[0] or window and not now[1])


def _take_new(app: str, before: list, timeout: float = 6.0, ask: bool = True) -> str:
    """Move only windows that weren't there before, so Dev's own windows of that app never move.
    If the app made no new window (it was already open), ask it for one (Cmd+N, sent only to it)."""
    t0, asked, cold = time.time(), False, not before
    end = t0 + timeout
    while (now := time.time()) < min(end, t0 + SLOW) and not (now > t0 + timeout and _halted(t0)):
        if cold and _loads(app):
            end = max(end, now + 3)                     # its window comes a moment after it has launched
        pid = _pid(app)
        if pid:
            _unhide(pid)
            new = [w for w in _windows(pid) if not any(w == b for b in before)]
            if new:
                x, y, w, h = bounds()
                for win in new:
                    _place(win, x, y + 25, w, h - 25)
                _remember(app, pid)
                return f"{app} is open on my screen."
            if ask and before and not asked and time.time() - t0 > 1.0:
                _remember(app, pid)
                key("super+n")
                asked = True
        time.sleep(0.2)
    if cold and _loads(app):
        return f"{app} was asked to start and is still starting. Don't open it again: wait, then look. Its window may come up on the other screen; move it over then."
    return f"{app} is open, but it made no new window for me, so I left your windows where they are."


# ---- acting without the user's pointer or keyboard ---------------------------------------------------
def click(px: float, py: float, clicks: int = 1, right: bool = False) -> str:
    """Click at her screenshot pixel (px, py)."""
    gx, gy = to_global(px, py)
    AS = _ax()
    _, pid = current()
    # 1) Accessibility: press the control under that point (no pointer at all)
    if clicks == 1 and not right:
        err, el = AS.AXUIElementCopyElementAtPosition(AS.AXUIElementCreateSystemWide(), gx, gy, None)
        if err == 0 and el is not None:
            e, acts = AS.AXUIElementCopyActionNames(el, None)
            role = _attr(el, "AXRole") or ""
            if role in ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"):
                AS.AXUIElementSetAttributeValue(el, "AXFocused", True)
                return "Focused the field."
            if e == 0 and acts and "AXPress" in acts and role not in ("AXWebArea", "AXGroup", "AXScrollArea"):
                if AS.AXUIElementPerformAction(el, "AXPress") in (0, -25204):   # -25204: pressed, the answer is late
                    return f"Pressed {role.removeprefix('AX')}."
    # 2) mouse events delivered only to that app (the pointer doesn't move)
    if pid:
        down, up = ((Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp) if right
                    else (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp))
        btn = Quartz.kCGMouseButtonRight if right else Quartz.kCGMouseButtonLeft
        for n in range(1, clicks + 1):
            for kind in (down, up):
                ev = Quartz.CGEventCreateMouseEvent(None, kind, (gx, gy), btn)
                Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, n)
                Quartz.CGEventPostToPid(pid, ev)
                time.sleep(0.01)
        return "Clicked."
    return "No app on my screen to click in; open one with open_on_my_screen."


def borrow_click(px: float, py: float) -> str:
    """Last resort: real click with the pointer, then the pointer and Dev's front app go right back."""
    from AppKit import NSWorkspace
    gx, gy = to_global(px, py)
    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    here = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    for kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(None, kind, (gx, gy), 0))
        time.sleep(0.02)
    Quartz.CGWarpMouseCursorPosition(here)
    Quartz.CGAssociateMouseAndMouseCursorPosition(True)
    if front is not None:
        front.activateWithOptions_(0)
    return "Clicked (borrowed the pointer for a moment)."


def _attr(el, name):
    AS = _ax()
    err, v = AS.AXUIElementCopyAttributeValue(el, name, None)
    return v if err == 0 else None


KEYCODES = {"return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
            "escape": 53, "esc": 53, "left": 123, "right": 124, "down": 125, "up": 126,
            "home": 115, "end": 119, "pageup": 116, "page_up": 116, "pagedown": 121, "page_down": 121,
            "forwarddelete": 117}
LETTERS = "asdfhgzxcv bqweryt123465=97-80]ou[ip lj'k;\\,/nm."  # US layout keycodes 0..47
MODS = {"super": Quartz.kCGEventFlagMaskCommand, "cmd": Quartz.kCGEventFlagMaskCommand,
        "command": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift,
        "alt": Quartz.kCGEventFlagMaskAlternate, "option": Quartz.kCGEventFlagMaskAlternate,
        "ctrl": Quartz.kCGEventFlagMaskControl, "control": Quartz.kCGEventFlagMaskControl}


def _code(name: str) -> int | None:
    n = name.lower()
    if n in KEYCODES:
        return KEYCODES[n]
    if len(n) == 1 and n in LETTERS and n != " ":
        return LETTERS.index(n)
    return None


def key(combo: str, repeat: int = 1) -> str:
    """Key combo sent only to her app: 'Return', 'super+t', 'super+shift+t'."""
    _, pid = current()
    if not pid:
        return "No app on my screen."
    parts = combo.split("+")
    flags = 0
    for m in parts[:-1]:
        flags |= MODS.get(m.strip().lower(), 0)
    code = _code(parts[-1].strip())
    if code is None:
        return f"Unknown key {parts[-1]}."
    try:
        own = keyboards.place(parts[-1].strip().lower(), bool(flags & MODS["cmd"]))
    except keyboards.Unknown as e:
        return f"Not pressed: {e}."
    if own:
        code, flags = own[0], flags | (MODS["shift"] if own[1] else 0)
    for _ in range(max(1, repeat)):
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
            Quartz.CGEventSetFlags(ev, flags)
            Quartz.CGEventPostToPid(pid, ev)
            time.sleep(0.008)
    return "OK"


def type_text(text: str) -> str:
    """Type Unicode text (Arabic too) into her app only."""
    _, pid = current()
    if not pid:
        return "No app on my screen."
    for i in range(0, len(text), 16):  # 16 UTF-16 units per event
        chunk = text[i:i + 16]
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(ev, len(chunk.encode("utf-16-le")) // 2, chunk)
            Quartz.CGEventPostToPid(pid, ev)
        time.sleep(0.01)
    return "OK"


def scroll(px: float, py: float, direction: str = "down", amount: int = 3) -> str:
    _, pid = current()
    if not pid:
        return "No app on my screen."
    gx, gy = to_global(px, py)
    dy = {"down": -1, "up": 1}.get(direction, 0) * amount * 3
    dx = {"right": -1, "left": 1}.get(direction, 0) * amount * 3
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 2, dy, dx)
    Quartz.CGEventSetLocation(ev, (gx, gy))
    Quartz.CGEventPostToPid(pid, ev)
    return "OK"
