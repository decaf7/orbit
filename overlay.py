"""Her face on the screen (run as its own process): the orb, words, drawings, typing bar, cards and menu.

Messages come in one per line, as JSON: from the app through standard input, from her tools and voice through the
socket named in OVERLAY_SOCK. What the owner clicks and types goes out the same way through standard output. Every message and event is listed at the top of
overlay_client.py. Coordinates in messages are points on the main screen, top left origin.

How it is built:
- One see-through window per display lets every click pass (face_stage.py). The drawing in it is layers
  only (face.py and its parts), so nothing is ever redrawn full screen.
- A small invisible panel under the orb takes the pointer: click = her voice on/off, double-click = type,
  drag = move, right-click = menu. It lets go while she works with the pointer herself.
- A display link runs only while something moves. Otherwise this process sleeps until the next message.
No window here is seen by screen capture, and none takes the keyboard unless Dev opens the bar.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import sys
import threading
from pathlib import Path
import time

import Quartz
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory, NSBackingStoreBuffered, NSBezierPath, NSColor, NSEvent, NSFont, NSFontAttributeName, NSImage,
    NSPanel, NSTrackingArea, NSView, NSWorkspace,
)
from Foundation import NSAttributedString, NSMakeRect, NSNotificationCenter, NSObject, NSRunLoop, NSRunLoopCommonModes, NSTimer
from PyObjCTools import AppHelper

import sounds
from face import BUSY, Face
from face_cards import CARD_W, ENROLL_W, EnrollCard, JobsCard
from face_needs import NeedCard
from face_notes import NoteCard
from face_controls import BAR_H, BAR_W, NONACTIVATING, Bar, Menu, Target, symbol
from face_menu import Sheet
from face_pins import Pins
from face_talk import TalkCard
from face_motion import clamp
from face_stage import EVERYWHERE, LEVEL, Stage, displays, main_height, rect_down, rect_up, usable
from face_words import GAP

SHARING = 1 if os.environ.get("OVERLAY_CAPTURABLE") else 0   # 0 = invisible to screenshots and recordings
HERE = os.environ.get("ORBIT_HOME") or os.path.expanduser("~/.orbit")
POS_FILE, STYLE_FILE, PINS_FILE = (os.path.join(HERE, n) for n in ("caption.json", "style.json", "pins.json"))
ORB = 58.0                                 # the orb's place at size 1.0 (its spot is saved by the top of it)
TOP_GAP = 106.0                            # where she lives until the user moves her: this far below the top
STYLE_DEFAULT = {"orb": [], "text_size": 15.0, "text_color": "", "bubble": "dark", "orb_style": "lines",
                 "orb_size": 1.0, "text_hidden": False, "text_width": 460}


def log(what: str) -> None:
    print(f"[overlay] {what}", file=sys.stderr, flush=True)


def emit(**ev) -> None:
    try:
        sys.stdout.write(json.dumps(ev, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass                               # main is gone; stdin closes next and this process ends


def load_json(path: str) -> dict:
    try:
        with open(path) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_json(path: str, data: dict) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(data, fh)
    except OSError as e:
        log(f"could not save {os.path.basename(path)}: {e}")


def number(v, default: float, lo: float, hi: float) -> float:
    try:
        return clamp(float(v or default), lo, hi)
    except (TypeError, ValueError):
        return default


def hexrgb(h) -> tuple | None:
    h = str(h).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return None


class HitPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return False


class HitView(NSView):
    """An invisible disc (or strip, over finished words) that feels the pointer."""

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, _):
        return True

    def drawRect_(self, _):
        NSColor.colorWithWhite_alpha_(0, 0.004).setFill()      # just enough for the click to land here
        b = self.bounds()
        (NSBezierPath.bezierPathWithOvalInRect_ if self.is_orb else NSBezierPath.bezierPathWithRect_)(b).fill()

    def mouseEntered_(self, _):
        if self.is_orb:
            self.host.hover(True)

    def mouseExited_(self, _):
        if self.is_orb:
            self.host.hover(False)

    def rightMouseDown_(self, event):
        if self.is_orb:
            self.host.sheet.toggle()

    def mouseDown_(self, event):
        if not self.is_orb:
            return self.host.dismiss()
        if event.modifierFlags() & (1 << 18):                  # Control-click = right-click
            return self.rightMouseDown_(event)
        self.host.press(True)
        self.host.sheet.hide()
        if event.clickCount() >= 2:
            self.waits = self.drag = None
            self.host.bar.show()
            return
        m, home = NSEvent.mouseLocation(), self.host.face.home
        self.drag = [m.x - home[0], main_height() - m.y - home[1], m.x, m.y, False]

    def mouseDragged_(self, _):
        d = self.drag
        if d is None:
            return
        m = NSEvent.mouseLocation()
        if abs(m.x - d[2]) + abs(m.y - d[3]) > 4:
            d[4] = True
        if d[4]:                                               # glued to the pointer, where he took her
            self.host.drag_to(m.x - d[0], main_height() - m.y - d[1])

    def mouseUp_(self, _):
        self.host.press(False)
        d, self.drag = self.drag, None
        if d is None:
            return
        if d[4]:
            return self.host.dropped()
        token = self.waits = object()                          # a beat, so a double-click wins

        def toggle():
            if self.waits is token:
                self.waits = None
                self.host.toggle_silent()
        AppHelper.callLater(0.26, toggle)

    def accessibilityPerformPress(self):
        self.host.bar.show()
        return True

    def accessibilityPerformShowMenu(self):
        self.host.sheet.show()
        return True


def hit_panel(host, orb: bool):
    p = HitPanel.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, 60, 60), NONACTIVATING, NSBackingStoreBuffered, False)
    p.setReleasedWhenClosed_(False)
    p.setOpaque_(False)
    p.setBackgroundColor_(NSColor.clearColor())
    p.setHasShadow_(False)
    p.setLevel_(LEVEL + 1)
    p.setHidesOnDeactivate_(False)
    p.setSharingType_(SHARING)
    p.setCollectionBehavior_(EVERYWHERE)
    v = HitView.alloc().initWithFrame_(NSMakeRect(0, 0, 60, 60))
    v.host, v.is_orb, v.drag, v.waits = host, orb, None, None
    v.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(v.bounds(), 0x01 | 0x80 | 0x200, v, None))
    v.setAccessibilityElement_(orb)
    v.setAccessibilityRole_("AXButton")
    v.setAccessibilityLabel_("Orbit. Press to type, or open the menu")
    p.setContentView_(v)
    return p


def picture_of(path: str, emoji: str):
    """A picture for her to hold, (image, width, height): a file, or a sign such as a cup of coffee."""
    img = None
    if path:
        img = NSImage.alloc().initWithContentsOfFile_(path)
    elif emoji:
        s = NSAttributedString.alloc().initWithString_attributes_(emoji[:4], {NSFontAttributeName: NSFont.systemFontOfSize_(96)})
        size = s.size()
        img = NSImage.alloc().initWithSize_(size)
        img.lockFocus()
        s.drawAtPoint_((0, 0))
        img.unlockFocus()
    if img is None or img.size().width < 1 or img.size().height < 1:
        return None
    return img.layerContentsForContentsScale_(2.0), img.size().width, img.size().height


class Clock(NSObject):
    """Receives the display link, the alarm and the notices of the system."""

    def frame_(self, link):
        self.host.frame(link.targetTimestamp() + self.offset)

    def beat_(self, _):                    # only if there is no display link
        self.host.frame(time.time())

    def guard_(self, _):                   # the screen is dark: no pictures, but time goes on
        if self.host.running and time.time() - self.host.last > 0.4:
            self.host.frame(time.time())

    def alarm_(self, _):
        self.host.kick()

    def changed_(self, _):
        self.host.rebuild()

    def access_(self, _):
        self.host.access()

    def back_(self, _):                    # woke up, or another Space: the calm loops start again
        self.host.face.body.wake()
        self.host.kick()


class Host:
    """The windows around one Face, and what every message does to it."""

    def __init__(self, icon: bool = True):
        self.late: dict = {}                       # what main said against such a click
        self.flipped: dict = {}                    # a switch he just clicked: {key: (value, until)}
        self.cfg = {"seen": False, "work": False, "silent": False, "listening": True, "mic": True, "net": "", "effort": "low", "voice": True, "own_screen": False,
                    "learn_voice": None, "login_item": None, "open_at_login": None, "speed": None, "model": None, "sounds": True, "terminal": ""}   # None = main has not said
        self.style = {**STYLE_DEFAULT, **{k: v for k, v in load_json(STYLE_FILE).items() if k in STYLE_DEFAULT}}
        self.emit = emit
        self.face = Face()
        self.quiet = bool(os.environ.get("OVERLAY_QUIET"))
        self.shown = False                     # the others on his screen share may see her (stages only: orb, hands, words)
        self.stages: list[Stage] = []
        self.on: dict[int, Stage] = {}
        self.link = self.timer = self.alarm = None
        self.running, self.last, self.fps = False, 0.0, 0
        self.was_busy = self.pressed = self.over = False
        self.enroll_off = 0.0
        self.clock = Clock.alloc().init()
        self.clock.host, self.clock.offset = self, time.time() - Quartz.CACurrentMediaTime()
        self.menu = self.bar = self.jobs = self.enroll = self.need = None
        self.target = Target.alloc().init()
        self.target.host = self
        self.hit, self.hit_words = hit_panel(self, True), hit_panel(self, False)
        self.build_stages()
        self.menu = Menu(self, self.target, icon)
        self.bar = Bar(self, self.target, SHARING)
        self.jobs = JobsCard(emit, SHARING, self.solid())
        self.talk = TalkCard(SHARING, self.solid())
        self.talk.host = self
        self.pins = Pins(SHARING, self.solid, lambda: self.face.main_area, PINS_FILE)
        self.sheet = Sheet(self, SHARING)
        self.outside = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(1 << 1 | 1 << 3, lambda _e: self.clicked_away())
        self.enroll = EnrollCard(self._enroll_emit, SHARING, self.solid())
        self.need = NeedCard(emit, SHARING, self.solid())
        self.notes = NoteCard(SHARING, self.solid())
        self.notes.push, self.notes.changed = self.feel, self.kick
        self.restyle()
        self.access()
        self.face.set_home(*self.saved_spot(), jump=True)
        nc, ws = NSNotificationCenter.defaultCenter(), NSWorkspace.sharedWorkspace().notificationCenter()
        nc.addObserver_selector_name_object_(self.clock, "changed:", "NSApplicationDidChangeScreenParametersNotification", None)
        ws.addObserver_selector_name_object_(self.clock, "access:", "NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification", None)
        for name in ("NSWorkspaceDidWakeNotification", "NSWorkspaceScreensDidWakeNotification", "NSWorkspaceActiveSpaceDidChangeNotification"):
            ws.addObserver_selector_name_object_(self.clock, "back:", name, None)
        self.kick()

    # ---- displays ----------------------------------------------------------------------------
    def build_stages(self) -> None:
        for s in self.stages:
            s.close()
        self.on = {}
        self.stages = [Stage(s, 1 if self.shown else SHARING) for s in displays()]
        self.stages[0].content.addSublayer_(self.face.marks.layer)
        self.face.main_area = self.face.marks.area = usable(self.stages[0].screen)
        self.face.marks.scale = self.stages[0].screen.backingScaleFactor()
        if self.link is not None:
            self.link.invalidate()
        self.link, self.running = None, False
        if self.timer is not None:
            self.timer.invalidate()
            self.timer = None

    def stage_at(self, x: float, y: float) -> Stage:
        def far(s: Stage) -> float:
            fx, fy, w, h = s.frame
            return max(fx - x, 0, x - fx - w) + max(fy - y, 0, y - fy - h)
        return min(self.stages, key=far)

    def live_on(self, x: float, y: float) -> None:
        s = self.stage_at(x, y)
        self.face.area, k = usable(s.screen), s.screen.backingScaleFactor()
        if k != self.face.body.scale:
            self.face.body.resize(self.face.body.k, k)
            self.face.words.look.scale = k

    def rebuild(self) -> None:
        self.build_stages()
        self.face.body.wake()
        self.live_on(*self.face.home)
        self.face.set_home(*self.saved_spot(), jump=True)
        self.kick()

    # ---- where she lives ---------------------------------------------------------------------
    def default_spot(self) -> tuple[float, float]:
        x, _, w, _ = self.face.main_area
        return x + w / 2, TOP_GAP + self.size() / 2

    def size(self) -> float:
        return ORB * self.face.body.k

    def saved_spot(self) -> tuple[float, float]:
        d = load_json(POS_FILE)
        try:
            x, y = float(d["cx"]), main_height() - float(d["top"]) + self.size() / 2
        except (KeyError, TypeError, ValueError):
            x, y = self.default_spot()
        for s in self.stages:
            fx, fy, w, h = s.frame
            if fx <= x <= fx + w and fy <= y <= fy + h:
                self.live_on(x, y)
                return x, y
        self.live_on(*self.default_spot())     # that display is gone
        return self.default_spot()

    def save_spot(self) -> None:
        x, y = self.face.home
        save_json(POS_FILE, {"cx": x, "top": main_height() - y + self.size() / 2})

    def go_default(self) -> None:
        try:
            os.unlink(POS_FILE)
        except FileNotFoundError:
            pass
        x, y = self.default_spot()
        self.live_on(x, y)
        self.face.set_home(x, y)
        self.kick()

    def move_to(self, where: str | None, x=None, y=None) -> None:
        """A named place, or a point: the top of the orb goes there."""
        ax, ay, w, h = self.face.main_area
        if x is not None and y is not None:
            px, py = float(x), float(y) + self.size() / 2
        else:
            at, m = (where or "top").lower().replace(" ", "-"), 24 + self.size() / 2
            px = ax + m if "left" in at else ax + w - m if "right" in at else ax + w / 2
            py = (ay + h - m - 20 if "bottom" in at else
                  ay + h / 2 if at in ("center", "middle", "left", "right") else TOP_GAP + self.size() / 2)
        self.live_on(px, py)
        self.face.set_home(px, py)
        self.save_spot()

    def drag_to(self, x: float, y: float) -> None:
        self.face.dragging = True
        self.live_on(x, y)
        self.face.set_home(x, y, jump=True)
        self.kick()

    def dropped(self) -> None:
        self.face.dragging = False
        self.save_spot()
        self.kick()

    # ---- the pointer -------------------------------------------------------------------------
    def hover(self, on: bool) -> None:
        self.over = on
        self.jobs.point(on, time.time())
        self._pop()

    def press(self, on: bool) -> None:
        self.pressed = on
        self._pop()

    def _pop(self) -> None:
        self.face.body.pop.target = 0.93 if self.pressed else 1.05 if self.over else 1.0
        self.kick()

    def dismiss(self) -> None:
        self.face.words.clear(time.time())
        self.kick()

    def clicked_away(self) -> None:
        """A click anywhere else puts her text away. What he had begun to type is still there next time."""
        self.sheet.hide()
        if self.bar.visible():
            self.bar.hide()
        self.need.clicked_away()
        w = self.face.words
        if w.flow is not None and not w.speaking and w.kind != "heard":
            self.dismiss()

    def toggle_silent(self) -> None:
        self.cfg["silent"] = not self.cfg["silent"]        # the colour answers at once; main confirms
        self.flipped["silent"] = self.cfg["silent"], time.time() + 1.0
        emit(ev="toggle", key="silent", value=self.cfg["silent"])
        self.apply_config()

    def set_text(self, on: bool) -> None:
        self.style["text_hidden"] = not on
        save_json(STYLE_FILE, self.style)
        self.restyle()
        self.menu.refresh()
        emit(ev="toggle", key="text", value=on)

    def bar_moved(self, _open: bool) -> None:
        self.kick()

    def _enroll_emit(self, **ev) -> None:
        self.enroll_off = time.time() + 1.5                # messages already on their way do not reopen it
        emit(**ev)

    # ---- looks -------------------------------------------------------------------------------
    def solid(self) -> bool:
        w = NSWorkspace.sharedWorkspace()
        return bool(w.accessibilityDisplayShouldReduceTransparency() or w.accessibilityDisplayShouldIncreaseContrast())

    def access(self) -> None:
        w = NSWorkspace.sharedWorkspace()
        still = bool(w.accessibilityDisplayShouldReduceMotion())
        self.face.access(still, bool(w.accessibilityDisplayShouldReduceTransparency()),
                         bool(w.accessibilityDisplayShouldIncreaseContrast()))
        self.jobs.still = self.enroll.still = self.need.still = self.talk.still = self.notes.still = still
        self.kick()

    def restyle(self) -> None:
        st, f = self.style, self.face
        k = number(st["orb_size"], 1.0, 0.6, 2.0)
        cols = [c for c in (hexrgb(h) for h in st["orb"] or []) if c]
        if k != f.body.k or cols != (f.body.orb.palette or []) or st["orb_style"] != f.body.orb.style:
            f.body.orb.palette, f.body.orb.style = cols or None, st["orb_style"] or "lines"
            f.body.resize(k)
        w = f.words
        w.style = st["bubble"] if st["bubble"] in ("light", "none") else "dark"
        w.max_w = number(st["text_width"], 460, 200, 900)
        w.look.size, w.look._font = number(st["text_size"], 15, 11, 30), None
        w.look.rgb = hexrgb(st["text_color"] or "?") or ((0.08, 0.08, 0.1) if w.style == "light" else (1.0, 1.0, 1.0))
        w.hidden = bool(st["text_hidden"])
        if w.hidden:
            w.clear(time.time())
        w.dress()
        f.set_home(*f.home)
        self.kick()

    def apply_config(self) -> None:
        c, f = self.cfg, self.face
        f.silent, f.listening = bool(c["silent"]), bool(c["listening"])
        f.deaf = bool(c["work"])                 # she works on: all of her stays to be seen, in amber. The pale sleeping look made her vanish on a dark wallpaper
        f.words.reading, f.words.visible = f.silent, 3 if f.silent else 2
        self.bar.refresh()
        self.menu.refresh()
        self.talk.refresh()
        self.kick()

    def feel(self, much: float) -> None:
        """A note leaves her, or she takes it back in."""
        if not self.face.body.still:
            self.face.body.wake()
            self.face.body.pop.speed += much

    def busy(self) -> bool:
        f = self.face
        if f.flags is not None:
            return bool(f.flags.get("working") or f.flags.get("thinking") or f.speaking)
        return f.speaking or f.state in BUSY

    # ---- the clock ---------------------------------------------------------------------------
    def kick(self) -> None:
        """Something changed: draw until it is calm again."""
        if self.alarm is not None:
            self.alarm.invalidate()
            self.alarm = None
        if self.running or not self.stages:
            return
        self.running = True
        s = self.stage_at(*self.face.body.at).screen
        if s.respondsToSelector_("displayLinkWithTarget:selector:"):
            # Made when motion starts and gone when it ends: nothing is left running while she is calm.
            self.link, self.fps = s.displayLinkWithTarget_selector_(self.clock, "frame:"), 0
            self.link.addToRunLoop_forMode_(NSRunLoop.mainRunLoop(), NSRunLoopCommonModes)
            self.rate(120)
            self.timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(0.5, self.clock, "guard:", None, True)
            NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)
        else:
            self.timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(1 / 60, self.clock, "beat:", None, True)
            NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)

    def sleep(self, until: float | None, now: float) -> None:
        self.running = False
        if self.link is not None:
            self.link.invalidate()
            self.link = None
        if self.timer is not None:
            self.timer.invalidate()
            self.timer = None
        if until is not None:
            self.alarm = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(max(0.01, until - now), self.clock, "alarm:", None, False)
            NSRunLoop.mainRunLoop().addTimer_forMode_(self.alarm, NSRunLoopCommonModes)

    def rate(self, fps: int) -> None:
        """The display's full rate for anything that travels; half of it for the slow turning of a thought."""
        if self.link is not None and fps != self.fps:
            self.fps = fps
            self.link.setPreferredFrameRateRange_(Quartz.CAFrameRateRangeMake(fps * 0.5, fps, fps))

    def frame(self, now: float) -> None:
        dt = clamp(now - self.last, 1 / 240, 0.05)
        self.last = now
        Quartz.CATransaction.begin()
        Quartz.CATransaction.setDisableActions_(True)
        try:
            busy, wake = self._frame(now, dt)
        finally:
            Quartz.CATransaction.commit()
        hands = getattr(self.face.limbs, 'flesh', None)
        self.rate(120 if self.face.quick and (hands is None or hands.layer.isHidden()) else 60)       # her hands are heavy to draw: 60 is smooth for them
        if not busy:
            self.sleep(wake, now)

    def _attach(self, key: int, layer, stage: Stage) -> None:
        if self.on.get(key) is not stage:
            self.on[key] = stage
            stage.content.addSublayer_(layer)

    def _frame(self, now: float, dt: float) -> tuple[bool, float | None]:
        f = self.face
        opened = self.bar.visible()
        f.words.below = BAR_H + 10 if opened else 0.0
        busy, wake = f.tick(now)
        home = self.stage_at(*f.home)
        self._attach(1, f.words.layer, home)
        self._attach(2, f.body.layer, self.stage_at(*f.body.at))
        for s in self.stages:
            s.set_glass(f.words.glass if s is home else [], f.words.style == "light")
        self.stages[0].glow(f.visit is not None)
        if opened:
            ax, ay, w, _ = f.area
            hx, hy = f.words.hx.value, f.words.hy.value
            x = hx + GAP * f.body.k
            if x + BAR_W > ax + w - 12:
                x = hx - GAP * f.body.k - BAR_W
            self.bar.place(clamp(x, ax + 12, max(ax + 12, ax + w - BAR_W - 12)), hy - BAR_H / 2)
        self._touch(now)
        ax, ay, w, h = f.area
        r, up = f.body.r, f.home[1] > ay + h * 0.6             # cards open away from the nearer edge
        self.jobs.update(now)
        self.talk.update(now)
        self.notes.update(now)
        self._note(now, home)
        off = max(r * 2, self.notes.bottom())                  # below her, or below the note: jobs, then the reading card
        for card, cw in ((self.need, self.need.w), (self.jobs, CARD_W), (self.enroll, ENROLL_W)):
            card.x = clamp(f.home[0] - cw / 2, ax + 12, max(ax + 12, ax + w - cw - 12))
            y = f.home[1] - off - card.h if up else f.home[1] + off
            card.y = y if card is self.jobs else max(ay + 8, min(y, ay + h - card.h - 8))      # the long list and the line he reads stay whole on the screen
            off += card.h + 10 if card.is_open() else 0
        busy = self.notes.step(dt) | self.jobs.step(dt) | self.talk.step(dt) | self.enroll.step(dt, now) | self.need.step(dt) | busy
        if self.busy() != self.was_busy:
            self.was_busy = self.busy()
            self.bar.refresh()
            self.menu.refresh()
        ends = [t for t in (wake, self.jobs.next_change(now), self.talk.next_change(now), self.notes.next_change(now)) if t is not None]
        return busy, min(ends) if ends else None

    def _note(self, now: float, home: Stage) -> None:
        """Tell the note where she is, and what the words and the typing bar beside her have taken."""
        f, n = self.face, self.notes
        if n.asleep():
            return
        at = f.body.at
        taken = [(p.rect[1], p.rect[1] + p.rect[3]) for p in f.words.panes if p.alpha.target > 0 and p.rect[2] > 4]
        if self.bar.visible():
            fr = rect_down(self.bar.panel.frame())
            taken.append((fr[1], fr[1] + fr[3]))
        n.scale = home.screen.backingScaleFactor()
        n.tones = [tuple(f.body.orb.tone(t, f.body.dye, f.body.mix.value)) for t in (0.1, 0.5, 0.9)]
        here = f.visit is None and abs(at[0] - f.home[0]) + abs(at[1] - f.home[1]) < 14
        self._attach(3, n.layer, home)
        n.settle(at, f.body.r, f.area, taken, here, now)

    def _touch(self, now: float) -> None:
        """Keep the pointer panels on what is visible, and out of her own way while she clicks."""
        f = self.face
        away = f.visit is not None or f.look_state(now) == "working"
        d = f.body.r * 3.3
        self._panel(self.hit, None if away and not f.dragging else (f.home[0] - d / 2, f.home[1] - d / 2, d, d))
        pane = f.words.pane
        ok = pane is not None and not away and f.words.kind in ("said", "note") and pane.alpha.value > 0.9 and not f.speaking
        self._panel(self.hit_words, pane.rect[:4] if ok else None)

    def _panel(self, p, rect: tuple | None) -> None:
        if rect is None:
            if p.isVisible():
                p.orderOut_(None)
                self.over = False if p is self.hit else self.over
            return
        want = rect_up(*(round(v) for v in rect))
        if p.frame() != want:
            p.setFrame_display_(want, True)
            v = p.contentView()
            for t in list(v.trackingAreas()):
                v.removeTrackingArea_(t)
            v.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(v.bounds(), 0x01 | 0x80 | 0x200, v, None))
        if not p.isVisible():
            p.orderFrontRegardless()

    # ---- messages ----------------------------------------------------------------------------
    def level(self, msg: dict, socket_side: bool) -> None:
        """Runs on a reader thread, 20 times a second, and wakes nobody: a moving orb reads it by itself."""
        try:
            v = (clamp(float(msg.get("v", 0))), time.time())
        except (TypeError, ValueError):
            return
        if msg.get("who", "her" if socket_side else "me") == "her":
            self.face.voice = v
        else:
            self.face.mic = v

    def handle(self, msg: dict) -> None:
        op = str(msg.get("op"))
        fn = getattr(self, "op_" + op, None)
        if fn is None:
            return                         # from a newer or older main: not for this face
        try:
            fn(msg, time.time())
        except (KeyError, TypeError, ValueError) as e:
            log(f"bad {op} message: {type(e).__name__} {e}")
        self.kick()

    def op_status(self, m, now):
        self.face.status(m.get("state", "idle"), m.get("text"), now)

    def op_state(self, m, now):
        self.face.flag(str(m["what"]), bool(m.get("on")), now)

    def op_heard(self, m, now):
        self.face.words.heard(m.get("text") or "", bool(m.get("final")), now)

    def op_said(self, m, now):
        secs = m.get("secs")
        self.face.words.said(m.get("text") or "", now, bool(m.get("first")), bool(m.get("last")),
                             None if secs is None else max(0.0, float(secs)), m.get("words"))

    def op_said_time(self, m, now):
        self.face.words.said_time(float(m["secs"]), now)

    def op_cut(self, m, now):
        self.face.words.cut(now)

    def op_level(self, m, now):
        self.level(m, False)

    def op_speaking(self, m, now):
        self.face.set_speaking(bool(m.get("on")), now)

    def op_gesture(self, m, now):
        kinds = m.get("kinds") or [m.get("kind", "nod")]
        at, way, pic = self.face.body.at, None, None
        if m.get("x") is not None:
            way = float(m["x"]) - at[0], float(m["y"]) - at[1]
        if "rest" in kinds:
            self.face.reach.let_go()
        if "hold" in kinds:                                     # the very thing he asked for
            pic = picture_of(str(m.get("picture") or ""), str(m.get("emoji") or ""))
            if pic is None:
                return
        if m.get("steps"):
            self.face.limbs.make_up(m["steps"], int(m.get("times") or 1), now)
            return
        for i, k in enumerate(kinds[:8]):
            self.face.gesture(str(k), now, now + i * 0.5, way, pic)
        if "dance" in kinds:
            for i in range(4):
                self.face.body.gesture("wiggle" if i % 2 else "hop", now + i * 1.45, now + i * 1.45)

    def op_end(self, m, now):
        self.face.end(now)

    def op_click(self, m, now, ripple=True):
        x, y = float(m["x"]), float(m["y"])
        self.face.marks.click(x, y, now, ripple)
        self.face.visit_point(x, y, now)

    def op_point(self, m, now):
        self.op_click(m, now, ripple=False)

    def op_annotate(self, m, now):
        self.face.marks.annotate(m.get("shapes") or [], now, float(m.get("seconds", 20)), m.get("clear", True))

    def op_brush(self, m, now):
        self.face.marks.paint(m.get("strokes") or [], now, float(m.get("seconds") or 0), m.get("clear", True), str(m.get("live") or ""))

    def op_picture(self, m, now):
        """What artist.py has painted so far, straight from its files."""
        self.face.marks.picture(m.get("items") or [], now, bool(m.get("first")), bool(m.get("last")))

    def op_write(self, m, now):
        self.face.marks.write({k: m[k] for k in ("text", "x", "y", "size", "colors", "font", "wide") if m.get(k) is not None}, now, float(m.get("seconds") or 0), bool(m.get("clear", True)))

    def op_grip(self, m, now):
        """Her hands on a window: she carries it, or only holds it."""
        if m.get("off"):
            self.face.reach.let_go()
        else:
            self.face.reach.take(m, now, time.time())

    def op_numbers(self, m, now):
        self.face.marks.numbers(m.get("items") or [], now, float(m.get("seconds") or 25))

    def op_clear(self, m, now):
        self.face.marks.clear(now)

    def op_panel(self, m, now):
        """A plan that ticks itself off, or the lines of a result, on the card that hangs from her."""
        rows = m.get("rows")
        self.notes.panel_set(str(m.get("key") or "panel"), str(m.get("title") or ""), rows if isinstance(rows, list) else [], float(m.get("secs") or 0), now)

    def op_team(self, m, now):
        """She and Claude Code are at work together, or no longer."""
        self.talk.work(bool(m.get("on")), self.face.main_area, now)
        if m.get("close"):                     # Claude Code was closed: the card goes with it, not a while later
            self.talk.close()

    def op_talk(self, m, now):
        """What she and Claude Code say to each other while they work."""
        who = str(m.get("who") or "")
        if m.get("over"):
            self.talk.quiet(who, self.face.main_area)
        else:
            self.talk.say(who, str(m.get("text") or ""), self.face.main_area, now, str(m.get("doing") or ""))

    def op_jobs(self, m, now):
        jobs = [j for j in m.get("jobs") or [] if isinstance(j, dict)]
        self.face.body.set_jobs(jobs, now)
        self.jobs.set_jobs(jobs, now)

    def quiet_mode(self) -> bool:
        """One mode, whether he paused her or a film did."""
        f = self.face.flags or {}
        return bool(f.get("paused") or f.get("film") or not self.cfg["listening"])

    def op_sound(self, m, now):
        f = self.face.flags or {}
        if self.cfg["sounds"] and not self.quiet and not (f.get("film") or f.get("paused") or f.get("in_call") or self.face.speaking):
            sounds.play(str(m.get("name")), 0.5 if f.get("night") else 1.0)

    def op_note(self, m, now):
        self.notes.set(str(m["key"]), str(m.get("text") or "")[:200], str(m.get("kind") or "info"), float(m.get("secs") or 0), now)

    def op_need(self, m, now):
        self.need.set(m.get("card"))

    def op_enroll(self, m, now):
        if now > self.enroll_off or not self.enroll.is_open() and m.get("step") in (1, "1"):
            self.enroll.show_step(m.get("step"), str(m.get("line") or ""), m.get("progress") or 0, m.get("level") or 0, now, str(m.get("head") or "")[:70])

    def op_config(self, m, now):
        own = self.cfg["own_screen"]
        new, was = {k: v for k, v in m.items() if k in self.cfg}, dict(self.cfg)
        self.late = {k: v for k, v in self.late.items() if k not in new}
        for k, (v, until) in list(self.flipped.items()):        # his click is newer than this message: no jumping back
            if now >= until or new.get(k, v) == v:
                del self.flipped[k]
            else:
                self.late[k] = new.pop(k)                       # but if it is still so when the second is over, it is the truth
                AppHelper.callLater(until - now + 0.05, self.too_late, k)
        self.cfg.update(new)
        if self.cfg["own_screen"] != own:
            AppHelper.callAfter(self.own_screen, bool(self.cfg["own_screen"]))
        self.apply_config()
        if self.cfg != was and self.sheet.visible():            # changed by voice while the menu is open: its switches must not lie
            AppHelper.callAfter(self.sheet.again)

    def too_late(self, k) -> None:
        if k in self.late:
            self.op_config({k: self.late.pop(k)}, time.time())

    def op_shown(self, m, now):
        self.shown = bool(m.get("on"))
        for s in self.stages:
            s.window.setSharingType_(1 if self.shown else SHARING)

    def op_desk(self, m, now):             # from her tools: main saves it and confirms with a config
        emit(ev="toggle", key="own_screen", value=bool(m.get("on")))

    def op_style(self, m, now):
        if m.get("reset"):
            self.style = dict(STYLE_DEFAULT)
        for k in STYLE_DEFAULT:
            if m.get(k) not in (None, "", [], 0):
                self.style[k] = m[k]
        if isinstance(m.get("text_hidden"), bool):         # False is a real value here
            self.style["text_hidden"] = m["text_hidden"]
        save_json(STYLE_FILE, self.style)
        self.restyle()
        self.menu.refresh()

    def op_caption_pos(self, m, now):
        self.move_to(m.get("where"), m.get("x"), m.get("y"))

    def op_pin(self, m, now):
        self.pins.add(str(m.get("text") or ""), str(m.get("image") or ""), str(m.get("title") or ""))

    def op_unpin(self, m, now):
        self.pins.remove(str(m.get("title") or ""))

    def op_aside(self, m, now):            # from her tools: he has his hand on the Mac, or let go again
        emit(ev="aside", on=bool(m.get("on")), secs=number(m.get("secs"), 0.0, 0.0, 1e4), stopped=bool(m.get("stopped")))

    def op_bar(self, m, now):
        if isinstance(m.get("open"), bool):
            self.bar.show() if m["open"] else self.bar.hide()
        else:
            self.bar.toggle()

    def op_quit(self, m, now):
        leave()

    def own_screen(self, on: bool) -> None:
        """Create or remove her private screen (it lives as long as this process holds it)."""
        try:
            import desk
            if not on:
                desk.destroy()
            elif desk.create() is None:
                self.cfg["own_screen"] = False
                emit(ev="toggle", key="own_screen", value=False)
        except Exception as e:
            log(f"own screen: {e}")


def read_lines(lines, host: Host, socket_side: bool) -> None:
    for line in lines:
        try:
            msg = json.loads(line)
        except ValueError:
            msg = None
        if not isinstance(msg, dict):
            continue
        if msg.get("op") == "level":
            host.level(msg, socket_side)
        else:
            AppHelper.callAfter(host.handle, msg)


def old_doors(folder: Path) -> None:
    """Doors of Orbits that were killed or fell: nobody else takes them away. overlay_client.py puts the number of the program in the name."""
    for door in folder.glob("orbit-face-*.sock"):
        with contextlib.suppress(OSError, ValueError):
            try:
                os.kill(int(door.stem.rpartition("-")[2]), 0)            # 0 does nothing: it only says whether that program is still there
            except ProcessLookupError:
                door.unlink(missing_ok=True)


def leave() -> None:
    if door := os.environ.get("OVERLAY_SOCK"):
        Path(door).unlink(missing_ok=True)
    AppHelper.stopEventLoop()


def serve_socket(path: str, host: Host) -> None:
    """The door for her tools: each may stay connected as long as it likes, and one that leaves disturbs nobody."""
    Path(path).unlink(missing_ok=True)
    old_doors(Path(path).parent)
    door = socket.socket(socket.AF_UNIX)
    door.bind(path)
    Path(path).chmod(0o600)                # only his own programs
    door.listen()

    def guest(line: socket.socket) -> None:
        with contextlib.suppress(OSError), line, line.makefile() as words:
            read_lines(words, host, True)

    while True:
        threading.Thread(target=guest, args=door.accept()[:1], name="face-guest", daemon=True).start()


def main() -> None:
    me = NSApplication.sharedApplication()
    me.setActivationPolicy_(NSApplicationActivationPolicyAccessory)      # no Dock icon, and the keyboard stays where it is
    host = Host(icon="OVERLAY_NO_ICON" not in os.environ)

    def follow_main() -> None:
        read_lines(sys.stdin, host, False)
        AppHelper.callAfter(leave)                                       # main is gone: go away too

    jobs = [threading.Thread(target=follow_main, daemon=True)]
    if door := os.environ.get("OVERLAY_SOCK"):
        jobs.append(threading.Thread(target=serve_socket, args=(door, host), daemon=True))
    for job in jobs:
        job.start()
    AppHelper.runEventLoop(installInterrupt=True)


if __name__ == "__main__":
    from options import patient_log
    patient_log()
    main()
