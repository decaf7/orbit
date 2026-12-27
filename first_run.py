"""The first time Orbit starts: a window where a person chooses the Claude account she thinks with.

She never sees a password or a key. Signing in happens in Claude Code itself, the program its makers publish, in a Terminal window of
its own (`claude auth login`). All this file does is open that, and ask Claude Code afterwards whether somebody is signed in.

Then she says how her memory works, and the memory itself is made (brain_notes.py).

done() is what app.py calls. It is quick when the choice was made before, else it shows the window and waits.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import brain_notes  # noqa: E402
import connections  # noqa: E402
import options  # noqa: E402

CHOSEN = options.WORKDIR / "account-chosen"
TOLD = options.WORKDIR / "memory-explained"
ASKED = options.WORKDIR / "obsidian-asked"
MEMORY = ("I keep what you ask me to: “Remember that I park on level 3.”",
          "I also keep the names of the people in your life.",
          "It is a file on this Mac. Claude reads it when I think. “Forget that” removes it.")
GET_CLAUDE = "https://code.claude.com/docs/en/setup"
PLACES = (".local/bin/claude", ".npm-global/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude")
WAIT = 900          # seconds she waits for somebody to finish signing in


# ---- Claude Code ------------------------------------------------------------------------------------
def find_cli() -> str | None:
    import shutil
    return shutil.which("claude") or next((str(p) for p in (Path.home() / x for x in PLACES) if os.access(p, os.X_OK)), None)


@dataclass(frozen=True)
class Account:
    signed_in: bool = False
    who: str = ""           # shown in the window, kept nowhere
    kind: str = ""


def account(cli: str | None) -> Account:
    """Who Claude Code says is signed in."""
    if not cli:
        return Account()
    import mind
    env = mind.own_login()      # as mind.py starts it
    try:
        d = json.loads(subprocess.run([cli, "auth", "status"], capture_output=True, text=True, timeout=20, env=env).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return Account()
    if not isinstance(d, dict) or not d.get("loggedIn"):
        return Account()
    plan = str(d.get("subscriptionType") or "").replace("_", " ").title()
    return Account(True, str(d.get("email") or ""), f"Claude {plan}".strip() if plan else "Claude Code")


def open_sign_in(cli: str, console: bool = False) -> Path:
    """Claude Code's own sign-in, in Terminal. console: pay per use with a Claude Console account."""
    options.WORKDIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    script = options.WORKDIR / "sign-in.command"
    script.write_text(f"#!/bin/zsh\nclear\n{shlex.quote(cli)} auth login{' --console' if console else ''} && echo && echo 'Done. You can go back to Orbit.'\n")
    script.chmod(0o700)
    connections._open("-a", "Terminal", str(script))
    return script


# ---- what the window says, without a window ------------------------------------------------------------
@dataclass(frozen=True)
class Choice:
    do: str
    title: str
    note: str
    main: bool = False


@dataclass(frozen=True)
class Page:
    title: str
    text: str
    choices: tuple[Choice, ...] = ()
    orb: str = "idle"
    lines: tuple[str, ...] = ()


def page(state: str, who: Account = Account(), vault: Path | None = None) -> Page:
    plan = Choice("plan", "Sign in with a Claude plan", "Pro, Max, Ultra, Team or Enterprise", True)
    console = Choice("console", "Use a Claude Console account", "Pay for what you use")
    without = Choice("without", "Go on without Claude", "Simple things work: apps, music, volume. Sign in any time")
    if state == "looking":
        return Page("Hi, I'm Orbit", "Looking for Claude Code on this Mac…", orb="thinking")
    if state == "no_cli":
        return Page("First, Claude Code", "I think with Claude Code, and it isn't on this Mac yet.",
                    (Choice("get", "Get Claude Code", "Opens the official instructions", True), Choice("again", "I've installed it", "Look again"), without))
    if state == "signed_in":
        return Page("Hi, I'm Orbit", "Which Claude account should I use?",
                    (Choice("use", who.who or "The account in Claude Code", f"{who.kind} · signed in", True),
                     Choice("other", "Use a different account", "Changes the account for Claude Code, too")))
    if state == "choose":
        return Page("Hi, I'm Orbit", "Which Claude account should I use?", (plan, console, without))
    if state == "waiting":
        return Page("Finish in Terminal", "Claude Code opened its own sign-in there. I'll notice when you're done.", (Choice("back", "Go back", "Choose something else"),), "listening")
    if state == "memory":
        return Page("How I remember", "Your memory is ready, and it is yours alone.", (Choice("go", "Got it", "Start Orbit", True),), "speaking", MEMORY)
    if state == "obsidian":
        return Page("You use Obsidian", "Shall I keep my memory and my brain there, as notes you can see?",
                    (Choice("vault", "Keep it in Obsidian", f"In your vault “{vault.name if vault else ''}”", True), Choice("apart", "Keep it apart", "Only in Orbit's own folder")))
    if state == "ready":
        return Page("You're all set", "macOS will ask what I may use. After that, just talk.", orb="speaking")
    raise ValueError(state)


class Steps:
    """Which page comes next. No window and no waiting in here, so every way through can be tested."""

    def __init__(self, find=find_cli, status=account, sign_in=open_sign_in, browse=None, now=time.monotonic, told=None, vault=None) -> None:
        self.find, self.status, self.sign_in, self.now = find, status, sign_in, now
        self.browse = browse or (lambda url: connections._open(url))
        self.told = TOLD.exists() if told is None else told
        self.vault = vault
        self.state, self.who, self.cli, self.since, self.changing = "looking", Account(), None, 0.0, False

    def page(self) -> Page:
        return page(self.state, self.who, self.vault)

    def look(self) -> None:
        self.cli = self.find()
        self.who = self.status(self.cli)
        self.state = "no_cli" if not self.cli else "signed_in" if self.who.signed_in else "choose"

    def pick(self, do: str) -> None:
        if do not in [c.do for c in self.page().choices]:
            return
        if do == "get":
            self.browse(GET_CLAUDE)
        elif do in ("again", "back"):
            self.look()
        elif do in ("use", "without"):          # without an account she does what needs no thinking; the first time it does, a card offers the sign-in
            self.on()
        elif do == "go":
            TOLD.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            TOLD.touch()
            self.last()
        elif do in ("vault", "apart"):
            if do == "vault":
                brain_notes.move(self.vault)
            ASKED.touch()
            self.state = "ready"
        elif do == "other":
            self.changing, self.state = True, "choose"
        elif do in ("plan", "console"):
            self.sign_in(self.cli, do == "console")
            self.state, self.since = "waiting", self.now()

    def on(self) -> None:
        """The account is clear. How her memory works is told once; the setup window may have done it already."""
        brain_notes.start()
        self.last() if self.told else setattr(self, "state", "memory")

    def last(self) -> None:
        self.state = "obsidian" if self.vault and not ASKED.exists() and not brain_notes.moved() else "ready"

    def check(self) -> None:
        """Called again and again while somebody is signing in."""
        if self.state != "waiting":
            return
        seen = self.status(self.cli)
        if self.state != "waiting":
            return                      # they went back while Claude Code was being asked
        if seen.signed_in and not (self.changing and seen == self.who):      # a change counts only when it is somebody else
            self.who = seen
            self.on()
        elif self.now() - self.since > WAIT:
            self.look()


# ---- the window ---------------------------------------------------------------------------------------
W, H = 520, 690
CARD_H, GAP, SIDE = 74, 12, 44


def card_rects(n: int) -> list[tuple[float, float, float, float]]:
    top = H - 44 - n * CARD_H - (n - 1) * GAP
    return [(SIDE, top + i * (CARD_H + GAP), W - 2 * SIDE, CARD_H) for i in range(n)]


def make_view(steps: Steps, finish):
    import objc
    from AppKit import (NSAccessibilityButtonRole, NSAccessibilityElement, NSBezierPath, NSCenterTextAlignment, NSColor, NSFont, NSFontAttributeName, NSForegroundColorAttributeName, NSGradient,
                        NSLineBreakByTruncatingMiddle, NSMutableParagraphStyle, NSParagraphStyleAttributeName, NSString, NSTrackingArea, NSView, NSWorkspace)
    from Foundation import NSMakeRect
    import Quartz  # noqa: F401  has to be there before the first drawing, or its context is only a bare pointer
    from orb import Orb
    white = lambda a: NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, a)
    colour = lambda r, g, b, a=1.0: NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, a)

    def write(text, rect, size, weight, tint, centre=True):
        style = NSMutableParagraphStyle.alloc().init()
        if centre:
            style.setAlignment_(NSCenterTextAlignment)
        else:
            style.setLineBreakMode_(NSLineBreakByTruncatingMiddle)
        NSString.stringWithString_(text).drawInRect_withAttributes_(NSMakeRect(*rect), {
            NSFontAttributeName: NSFont.systemFontOfSize_weight_(size, weight), NSForegroundColorAttributeName: tint, NSParagraphStyleAttributeName: style})

    class FirstRunView(NSView):
        def initWithFrame_(self, frame):
            self = objc.super(FirstRunView, self).initWithFrame_(frame)
            self.orb, self.at, self.key = Orb(), -1, 0
            self.still = NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()
            self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(self.bounds(), 0x01 | 0x02 | 0x80, self, None))
            return self

        def isFlipped(self): return True
        def acceptsFirstResponder(self): return True
        def acceptsFirstMouse_(self, ev): return True

        def tick_(self, timer):
            if steps.state == "ready":
                self.left = getattr(self, "left", 2.4) - 1 / 60
                if self.left <= 0:
                    timer.invalidate()
                    finish()
                    return
            self.setNeedsDisplay_(True)

        def drawRect_(self, dirty):
            p = steps.page()
            NSGradient.alloc().initWithStartingColor_endingColor_(colour(.075, .065, .13), colour(.03, .03, .055)).drawInRect_angle_(self.bounds(), 90)
            glow = NSGradient.alloc().initWithColors_([colour(.62, .38, 1, a) for a in (.30, .17, .07, .02, 0)])
            glow.drawFromCenter_radius_toCenter_radius_options_((W / 2, 158), 0, (W / 2, 158), 290, 0)
            if not self.still:          # "Reduce motion" is on: she stands still
                self.orb.step(p.orb)
            self.orb.draw(W / 2, 158, 84, 1.7)
            write(p.title, (30, 278, W - 60, 40), 28, .4, white(.97))
            write(p.text, (62, 322, W - 124, 48), 15, 0, white(.66))
            for i, line in enumerate(p.lines):
                write(line, (62, 366 + i * 42, W - 124, 40), 14, 0, white(.86))
            for i, (c, r) in enumerate(zip(p.choices, card_rects(len(p.choices)))):
                box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(*r), 18, 18)
                lit = i == self.at
                if c.main:
                    NSGradient.alloc().initWithStartingColor_endingColor_(colour(.52, .33, .94), colour(.80, .27, .56)).drawInBezierPath_angle_(box, 0)
                    if lit:
                        white(.10).set(); box.fill()
                else:
                    white(.13 if lit else .075).set(); box.fill()
                    white(.14).set(); box.setLineWidth_(1); box.stroke()
                if i == self.key and self.window() is not None and self.window().isKeyWindow():
                    ring = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(r[0] - 3, r[1] - 3, r[2] + 6, r[3] + 6), 21, 21)
                    white(.55).set(); ring.setLineWidth_(1.5); ring.stroke()
                write(c.title, (r[0] + 22, r[1] + 16, r[2] - 70, 22), 16, .3, white(.98), False)
                write(c.note, (r[0] + 22, r[1] + 39, r[2] - 70, 18), 12.5, 0, white(.86 if c.main else .62), False)
                write("›", (r[0] + r[2] - 38, r[1] + 19, 20, 32), 24, 0, white(.85), False)
            if steps.state in ("signed_in", "choose", "no_cli", "waiting"):
                write("You sign in with Claude Code. Orbit never sees your password.", (30, H - 32, W - 60, 18), 11.5, 0, white(.55))

        def hit_(self, ev):
            q = self.convertPoint_fromView_(ev.locationInWindow(), None)
            return next((i for i, (x, y, w, h) in enumerate(card_rects(len(steps.page().choices))) if x <= q.x <= x + w and y <= q.y <= y + h), -1)

        def mouseMoved_(self, ev): self.at = self.hit_(ev)
        def mouseExited_(self, ev): self.at = -1
        def mouseUp_(self, ev): self.choose_(self.hit_(ev))

        def keyDown_(self, ev):
            n, code = max(1, len(steps.page().choices)), ev.keyCode()
            if code in (125, 48):
                self.key = (self.key + 1) % n
            elif code == 126:
                self.key = (self.key - 1) % n
            elif code in (36, 49, 76):
                self.choose_(self.key)

        def choose_(self, i):
            choices = steps.page().choices
            if 0 <= i < len(choices):
                do, self.key = choices[i].do, 0
                threading.Thread(target=steps.pick, args=(do,), daemon=True).start()

        def accessibilityChildren(self):
            p, out, root = steps.page(), [], self.window()
            for i, (c, (x, y, w, h)) in enumerate(zip(p.choices, card_rects(len(p.choices)))):
                spot = root.convertRectToScreen_(self.convertRect_toView_(NSMakeRect(x, y, w, h), None))
                item = Card.accessibilityElementWithRole_frame_label_parent_(NSAccessibilityButtonRole, spot, f"{c.title}. {c.note}", self)
                item.press = lambda i=i: self.choose_(i)
                out.append(item)
            return out

        def isAccessibilityElement(self): return False
        def accessibilityLabel(self): return " ".join((f"{steps.page().title}. {steps.page().text}", *steps.page().lines))

    class Card(NSAccessibilityElement):
        def accessibilityPerformPress(self):
            self.press()
            return True

    return FirstRunView.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))


def show() -> bool:
    """The window, until an account is chosen (True) or it is closed (False). Runs in a process of its own."""
    import objc
    from AppKit import (NSApplication, NSApplicationActivationPolicyRegular, NSBackingStoreBuffered, NSObject, NSTimer, NSWindow, NSWindowStyleMaskClosable,
                        NSWindowStyleMaskFullSizeContentView, NSWindowStyleMaskTitled)
    from Foundation import NSMakeRect
    from PyObjCTools import AppHelper
    steps, chosen = Steps(vault=options.find_vault(options.load_settings().get("obsidian", "auto"))), []

    def finish():
        chosen.append(True)
        AppHelper.stopEventLoop()

    class Closing(NSObject):
        def windowWillClose_(self, note):
            AppHelper.stopEventLoop()

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(0, 0, W, H), NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskFullSizeContentView, NSBackingStoreBuffered, False)
    window.setTitle_("Orbit")
    window.setTitleVisibility_(1)
    window.setTitlebarAppearsTransparent_(True)
    window.setMovableByWindowBackground_(True)
    window.setReleasedWhenClosed_(False)
    view, closing = make_view(steps, finish), Closing.alloc().init()
    window.setContentView_(view)
    window.setDelegate_(closing)
    window.center()
    window.makeKeyAndOrderFront_(None)
    window.makeFirstResponder_(view)
    app.activateIgnoringOtherApps_(True)
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1 / 60, view, objc.selector(view.tick_, signature=b"v@:@"), None, True)

    def watch() -> None:
        steps.look()
        while True:
            time.sleep(1.5)
            steps.check()
    threading.Thread(target=watch, daemon=True).start()
    AppHelper.runEventLoop()
    return bool(chosen)


def done() -> bool:
    """True when an account was chosen, now or on an earlier day. With her own settings already here it isn't the first time."""
    brain_notes.start()
    if CHOSEN.exists():
        return True
    if options.SETTINGS.exists() and account(find_cli()).signed_in:      # she has worked on this Mac before
        CHOSEN.touch()
        return True
    if subprocess.run([sys.executable, str(HERE / "first_run.py")], check=False).returncode:
        return False
    CHOSEN.touch()
    return True


if __name__ == "__main__":
    sys.exit(0 if show() else 1)
