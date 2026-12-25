"""What Dev can press: the typing bar and the settings menu. They call back into `host` (overlay.py):
host.cfg, host.style, host.emit(**event), host.busy(), host.set_text(on), host.go_default(), host.bar_moved()."""

from __future__ import annotations

from AppKit import (
    NSAttributedString, NSBackingStoreBuffered, NSButton, NSColor, NSFont, NSFontAttributeName,
    NSForegroundColorAttributeName, NSImage, NSImageSymbolConfiguration, NSMenu, NSMenuItem, NSPanel, NSStatusBar,
    NSTextField, NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
)
from Foundation import NSMakePoint, NSMakeRect, NSObject
import objc
import Quartz

from face_stage import LEVEL, glass_view, rect_up, round_mask

BAR_W, BAR_H = 520.0, 46.0
NONACTIVATING = 1 << 7                     # a panel that never makes this app the active one
MODELS = (("opus", "Opus 5.6 (Strongest)"), ("sonnet", "Sonnet 5.6 (Quick, Half the Price)"))
SPEEDS = (("careful", "Careful"), ("balanced", "Balanced"), ("fast", "Fast"))


def gray(light: float, strength: float):
    """From black (0) to white (1), and how solid it is."""
    return NSColor.colorWithSRGBRed_green_blue_alpha_(*[light] * 3, strength)


def symbol(name: str, size: float = 15, weight: float = 0.3, says: str = ""):
    img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, says or None)
    if img is None:
        return NSImage.alloc().initWithSize_((size, size))
    return img.imageWithSymbolConfiguration_(NSImageSymbolConfiguration.configurationWithPointSize_weight_(size, weight))


def glass_panel(cls, w: float, h: float, radius: float, sharing: int, solid: bool = False):
    """A floating frosted panel. Returns (panel, content view)."""
    p = cls.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(0, 0, w, h), NONACTIVATING, NSBackingStoreBuffered, True)
    p.setReleasedWhenClosed_(False)
    p.setOpaque_(False)
    p.setBackgroundColor_(NSColor.clearColor())
    p.setHasShadow_(True)
    p.setLevel_(LEVEL + 2)
    p.setHidesOnDeactivate_(False)
    p.setAnimationBehavior_(2)
    p.setSharingType_(sharing)
    p.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary)
    g = glass_view(NSMakeRect(0, 0, w, h))
    g.setMaskImage_(round_mask(radius))
    g.setWantsLayer_(True)
    tint = Quartz.CALayer.layer()          # keeps white text readable over a white page
    tint.setFrame_(((0, 0), (w, h)))
    tint.setAutoresizingMask_(18)
    tint.setCornerRadius_(radius)
    tint.setBackgroundColor_(Quartz.CGColorCreateSRGB(0.055, 0.05, 0.085, 0.97 if solid else 0.56))
    tint.setBorderWidth_(0.75)
    tint.setBorderColor_(Quartz.CGColorCreateSRGB(1, 1, 1, 0.8 if solid else 0.16))
    g.layer().addSublayer_(tint)
    p.setContentView_(g)
    return p, g


EDIT = {8: "copy:", 9: "paste:", 7: "cut:", 0: "selectAll:", 6: "undo:"}


def edit_key(event, ed):
    """Cmd with C, V, X, A or Z. An app without a menu bar gets none of them by itself. By the place of the key, so that they
    also work while an Arabic keyboard is on. None: not such a key."""
    flags = event.modifierFlags() & 0x1E0000                          # shift, control, option, command
    act = EDIT.get(event.keyCode()) if flags == 1 << 20 else "redo:" if flags == 0x120000 and event.keyCode() == 6 else None
    if act is None or ed is None:
        return None
    if act in ("undo:", "redo:"):
        m = ed.undoManager()
        if m is not None:
            m.undo() if act == "undo:" and m.canUndo() else m.redo() if act == "redo:" and m.canRedo() else None
        return True
    return bool(ed.tryToPerform_with_(act, None))


class BarPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return True                        # it takes typing without making this app the active one

    def cancelOperation_(self, _):         # Esc
        self.close_bar()

    def performKeyEquivalent_(self, event):
        done = edit_key(event, self.firstResponder())
        return objc.super(BarPanel, self).performKeyEquivalent_(event) if done is None else done


class Target(NSObject):
    """Receives the buttons, the text field and the menu."""

    def submit_(self, sender):
        self.host.bar.send()

    def mic_(self, _):
        self.host.bar.hide()
        self.host.emit(ev="mic")

    def stop_(self, _):
        self.host.emit(ev="stop")

    def silent_(self, _):
        self.host.emit(ev="toggle", key="silent", value=not self.host.cfg["silent"])

    def more_(self, sender):
        self.host.menu.menu.popUpMenuPositioningItem_atLocation_inView_(None, NSMakePoint(0, -6), sender)

    def menu_(self, sender):
        self.host.menu.chose(str(sender.representedObject()))

    def control_textView_doCommandBySelector_(self, _control, _view, sel):
        return self.host.bar.key(str(sel.decode() if isinstance(sel, bytes) else sel))


class Bar:
    """The typing bar. Opens at once (he pressed a key for it: no animation), keeps unsent text."""

    def __init__(self, host, target, sharing: int):
        self.host, self.sent, self.at, self.draft = host, [], 0, ""
        self.panel, g = glass_panel(BarPanel, BAR_W, BAR_H, BAR_H / 2, sharing, host.solid())
        self.panel.close_bar = self.hide
        self.panel.setTitle_("Type to Orbit")
        f = self.field = NSTextField.alloc().initWithFrame_(NSMakeRect(20, 12, BAR_W - 160, 22))
        f.setBezeled_(False)
        f.setDrawsBackground_(False)
        f.setFocusRingType_(1)
        f.setFont_(NSFont.systemFontOfSize_(16))
        f.setTextColor_(gray(1, 0.96))
        f.cell().setUsesSingleLineMode_(True)
        f.cell().setScrollable_(True)
        f.cell().setSendsActionOnEndEditing_(False)
        f.setBaseWritingDirection_(-1)     # follows what he types, so Arabic starts on the right
        f.setPlaceholderAttributedString_(NSAttributedString.alloc().initWithString_attributes_(
            "Ask or tell me anything", {NSFontAttributeName: NSFont.systemFontOfSize_(16),
                                        NSForegroundColorAttributeName: gray(1, 0.5)}))
        f.setAccessibilityLabel_("Message to Orbit")
        f.setTarget_(target)
        f.setAction_("submit:")
        f.setDelegate_(target)
        g.addSubview_(f)
        self.buttons = {}
        for i, (key, pic, says) in enumerate((("stop", "stop.fill", "Stop what she is doing"), ("silent", "speaker.wave.2.fill", "Her voice"),
                                              ("mic", "mic.fill", "Talk"), ("more", "ellipsis", "Settings"))):
            b = NSButton.buttonWithImage_target_action_(symbol(pic, 14, says=says), target, key + ":")
            b.setBordered_(False)
            b.setContentTintColor_(gray(1, 0.85))
            b.setToolTip_(says)
            b.setAccessibilityLabel_(says)
            b.setFrame_(NSMakeRect(BAR_W - 140 + i * 32, 8, 30, 30))
            g.addSubview_(b)
            self.buttons[key] = b
        self.refresh()

    def refresh(self) -> None:
        off, b = self.host.cfg["silent"], self.buttons["silent"]
        b.setImage_(symbol("speaker.slash.fill" if off else "speaker.wave.2.fill", 14))
        b.setContentTintColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(1, 0.72, 0.25, 1) if off else gray(1, 0.85))
        self.buttons["stop"].setHidden_(not self.host.busy())
        self.buttons["stop"].setContentTintColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(1, 0.42, 0.4, 1))

    def visible(self) -> bool:
        return bool(self.panel.isVisible())

    def place(self, x: float, y: float) -> None:
        self.panel.setFrameOrigin_(rect_up(x, y, BAR_W, BAR_H).origin)

    def show(self) -> None:
        self.refresh()
        self.host.bar_moved(True)
        self.panel.makeKeyAndOrderFront_(None)
        self.panel.makeFirstResponder_(self.field)
        ed = self.field.currentEditor()
        if ed is not None:                 # keep typing where he stopped, do not select it all
            ed.setSelectedRange_((len(str(self.field.stringValue()).encode("utf-16-le")) // 2, 0))

    def hide(self) -> None:
        self.panel.orderOut_(None)
        self.host.bar_moved(False)

    def toggle(self) -> None:
        self.hide() if self.visible() else self.show()

    def send(self) -> None:
        text = str(self.field.stringValue()).strip()
        if not text:
            return
        self.sent = [t for t in self.sent if t != text][-30:] + [text]
        self.at, self.draft = 0, ""
        self.field.setStringValue_("")
        if not self.host.cfg["silent"]:    # they are writing to each other: then it stays open for the next line
            self.hide()
        self.host.emit(ev="command", text=text)

    def key(self, sel: str) -> bool:
        if sel == "cancelOperation:":
            self.hide()
            return True
        if sel not in ("moveUp:", "moveDown:"):
            return False
        n = self.at + (1 if sel == "moveUp:" else -1)
        if 0 <= n <= len(self.sent):
            if self.at == 0:
                self.draft = str(self.field.stringValue())
            self.at = n
            self.field.setStringValue_(self.sent[-n] if n else self.draft)
        return True


class Menu:
    """The settings, from the menu bar icon and from a right-click on the orb. A native menu: calm, quick,
    and VoiceOver already knows it. Entries main has not said it supports stay hidden."""

    ENTRIES = (("bar", "Type to Orbit…   (Left ⌥ Space)"), ("stop", "Stop"), None,
               ("quiet", "Quiet Mode (Movies)"), ("voice", "Her Voice"), ("text", "Show Words"), ("sounds", "Small Sounds"), None,
               ("own_screen", "Work on Her Own Screen"), ("thinking", "Thinking"), ("model", "Model"), ("speed", "Action Speed"), None,
               ("learn_voice", "Learn My Voice…"), ("login", "Open at Login"), ("home", "Move Back to the Top"), None,
               ("quit", "Quit Orbit"))

    def __init__(self, host, target, icon: bool = True):
        self.host, self.items, self.target = host, {}, target
        self.menu = NSMenu.alloc().init()
        self.menu.setAutoenablesItems_(False)
        for e in self.ENTRIES:
            if e is None:
                self.menu.addItem_(NSMenuItem.separatorItem())
                continue
            it = self._item(*e)
            self.menu.addItem_(it)
            subs = {"thinking": (("low", "Fast"), ("medium", "Smart (Slower)")), "speed": SPEEDS, "model": MODELS}.get(e[0])
            if subs:
                m = NSMenu.alloc().init()
                m.setAutoenablesItems_(False)
                for k, title in subs:
                    m.addItem_(self._item(k, title))
                it.setSubmenu_(m)
        self.item = None
        if icon:
            self.item = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
            img = symbol("sparkles", 15, says="Orbit")
            img.setTemplate_(True)
            self.item.button().setImage_(img)
            self.item.button().setToolTip_("Orbit")
            self.item.setMenu_(self.menu)
        self.refresh()

    def _item(self, key: str, title: str):
        it = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "menu:", "")
        it.setTarget_(self.target)
        it.setRepresentedObject_(key)
        self.items[key] = it
        return it

    def refresh(self) -> None:
        c, it = self.host.cfg, self.items
        login = c["login_item"] if c["login_item"] is not None else c["open_at_login"]
        for k, on in {"quiet": self.host.quiet_mode(), "voice": not c["silent"], "text": not self.host.style["text_hidden"], "sounds": c["sounds"],
                      "own_screen": c["own_screen"], "login": login, "low": c["effort"] == "low",
                      "medium": c["effort"] != "low", **{k: c["speed"] == k for k, _ in SPEEDS}, **{k: c["model"] == k for k, _ in MODELS}}.items():
            it[k].setState_(1 if on else 0)
        it["quiet"].setEnabled_(bool(c["voice"]))
        it["stop"].setHidden_(not self.host.busy())
        it["learn_voice"].setHidden_(not c["learn_voice"])
        it["login"].setHidden_(login is None)
        it["own_screen"].setHidden_(c["own_screen"] is None)
        it["speed"].setHidden_(c["speed"] is None)
        it["model"].setHidden_(c["model"] is None)

    def chose(self, key: str) -> None:
        h, c = self.host, self.host.cfg
        if key == "bar":
            h.bar.show()
        elif key == "voice":
            h.emit(ev="toggle", key="silent", value=not c["silent"])
        elif key == "quiet":
            h.emit(ev="toggle", key="listening", value=h.quiet_mode())
        elif key in ("listening", "own_screen", "sounds", "seen", "work"):
            h.emit(ev="toggle", key=key, value=not c[key])
        elif key in ("low", "medium"):
            h.emit(ev="toggle", key="effort", value=key)
        elif key == "text":
            h.set_text(bool(h.style["text_hidden"]))
        elif key == "home":
            h.go_default()
        elif key == "setup":
            h.emit(ev="setup")
        elif key == "learn_voice":
            h.emit(ev="learn_voice")
        elif key == "login":               # two names, one switch: answer with the one main uses
            if c["login_item"] is not None:
                h.emit(ev="login_item", on=not c["login_item"])
            else:
                h.emit(ev="toggle", key="open_at_login", value=not c["open_at_login"])
        elif key in dict(MODELS):
            c["model"] = key
            h.emit(ev="model", value=key)
        elif key in dict(SPEEDS):
            c["speed"] = key
            h.emit(ev="speed", value=key)
        elif key in ("stop", "quit"):
            h.emit(ev=key)
        self.refresh()
