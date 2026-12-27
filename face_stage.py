"""The see-through windows her face is drawn in: one per display, layers only, every click passes through."""

from __future__ import annotations

import Quartz
from AppKit import (
    NSAppearance, NSBackingStoreBuffered, NSBezierPath, NSColor, NSImage, NSScreen, NSView, NSVisualEffectView,
    NSWindow, NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowCollectionBehaviorIgnoresCycle, NSWindowCollectionBehaviorStationary,
)
from Foundation import NSEdgeInsets, NSMakeRect

from face_body import color, many

LEVEL = 1000                               # above menus and full-screen apps
EVERYWHERE = (NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary
              | NSWindowCollectionBehaviorFullScreenAuxiliary | NSWindowCollectionBehaviorIgnoresCycle)
HER_SCREEN = 0x3A1B                        # vendor id of her private display (virtual_display.py): never live there


class Nowhere:
    """Stands in while no display is connected (a Mac mini by itself, a laptop between two monitors): she goes on, and the next display
    that comes gets her. NSScreen.screens() is empty then."""

    def frame(self):
        return NSMakeRect(0, 0, 1440, 900)
    visibleFrame = frame

    def backingScaleFactor(self) -> float:
        return 2.0

    def safeAreaInsets(self):
        return NSEdgeInsets(0, 0, 0, 0)

    def respondsToSelector_(self, _name) -> bool:
        return False                       # no display link: a timer draws


def displays() -> list:
    """Real displays, the main one first; never none at all."""
    def hers(s) -> bool:
        n = s.deviceDescription().get("NSScreenNumber")
        return n is not None and Quartz.CGDisplayVendorNumber(int(n)) == HER_SCREEN
    every = list(NSScreen.screens())
    return [s for s in every if not hers(s)] or every or [Nowhere()]


def main_height() -> float:
    f = (NSScreen.screens() or [Nowhere()])[0].frame()
    return f.origin.y + f.size.height


def rect_down(r) -> tuple[float, float, float, float]:
    """A Cocoa rectangle (y up) as x, y, w, h with y down from the top of the main screen."""
    return r.origin.x, main_height() - r.origin.y - r.size.height, r.size.width, r.size.height


def rect_up(x: float, y: float, w: float, h: float):
    return NSMakeRect(x, main_height() - y - h, w, h)


def usable(screen) -> tuple[float, float, float, float]:
    """The part of a display that is free: without the menu bar, the notch and the Dock."""
    fy = rect_down(screen.frame())[1]
    x, y, w, h = rect_down(screen.visibleFrame())
    top = max(y, fy + screen.safeAreaInsets().top)
    return x, top, w, y + h - top


class Down(NSView):
    def isFlipped(self):
        return True


_masks: dict[int, object] = {}


def round_mask(radius: float):
    """A stretchable rounded shape for frosted glass (the way macOS wants glass to be cut)."""
    r = max(2, round(radius))
    if r not in _masks:
        def draw(rect):
            NSColor.blackColor().set()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, r, r).fill()
            return True
        img = NSImage.imageWithSize_flipped_drawingHandler_((2 * r + 1, 2 * r + 1), False, draw)
        img.setCapInsets_((r, r, r, r))
        img.setResizingMode_(1)
        _masks[r] = img
    return _masks[r]


def tone(view, light: bool) -> None:
    view.setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameVibrantLight" if light
                                                      else "NSAppearanceNameVibrantDark"))


def glass_view(frame, light: bool = False):
    g = NSVisualEffectView.alloc().initWithFrame_(frame)
    g.setMaterial_(13)                     # HUD: frosted, made to be read on
    g.setBlendingMode_(0)
    g.setState_(1)
    tone(g, light)
    return g


class Stage:
    """One display's click-through window. `content` takes layers in desktop points."""

    def __init__(self, screen, sharing: int):
        self.screen, self.frame = screen, rect_down(screen.frame())
        f = screen.frame()
        w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(f, 0, NSBackingStoreBuffered, False)
        w.setReleasedWhenClosed_(False)
        w.setOpaque_(False)
        w.setBackgroundColor_(NSColor.clearColor())
        w.setHasShadow_(False)
        w.setIgnoresMouseEvents_(True)
        w.setLevel_(LEVEL)
        w.setSharingType_(sharing)
        w.setCollectionBehavior_(EVERYWHERE)
        w.setAnimationBehavior_(2)         # none
        size = NSMakeRect(0, 0, f.size.width, f.size.height)
        self.base = Down.alloc().initWithFrame_(size)
        self.glass: list = []
        self.view = NSView.alloc().initWithFrame_(size)
        root = Quartz.CALayer.layer()
        self.view.setLayer_(root)          # our own layer tree: AppKit never redraws it
        self.view.setWantsLayer_(True)
        self.content = Quartz.CALayer.layer()
        self.content.setGeometryFlipped_(True)
        self.content.setFrame_(size)
        self.content.setSublayerTransform_(Quartz.CATransform3DMakeTranslation(-self.frame[0], -self.frame[1], 0))
        root.addSublayer_(self.content)
        self.base.addSubview_(self.view)
        w.setContentView_(self.base)
        w.orderFrontRegardless()
        self.window, self.edges = w, None

    def set_glass(self, panes: list[tuple], light: bool) -> None:
        """Frosted glass behind each backing: x, y, w, h, radius, alpha."""
        while len(self.glass) < len(panes):
            g = glass_view(NSMakeRect(0, 0, 40, 40), light)
            self.base.addSubview_positioned_relativeTo_(g, -1, self.view)     # below the layers
            self.glass.append(g)
        for i, g in enumerate(self.glass):
            if i >= len(panes) or panes[i][2] < 4:
                if not g.isHidden():
                    g.setHidden_(True)
                continue
            x, y, w, h, r, a = panes[i]
            g.setFrame_(NSMakeRect(x - self.frame[0], y - self.frame[1], w, h))
            m = round_mask(min(r, w / 2))
            if g.maskImage() is not m:
                g.setMaskImage_(m)
            g.setAlphaValue_(a)
            if g.isHidden():
                tone(g, light)
                g.setHidden_(False)

    def glow(self, on: bool) -> None:
        """A quiet light along the edges while her hands are on this screen. The window server fades it."""
        if self.edges is None:
            if not on:
                return
            self._edges()
        want = 1.0 if on else 0.0
        if self.edges.opacity() == want:
            return
        now = self.edges.presentationLayer()
        a = Quartz.CABasicAnimation.animationWithKeyPath_("opacity")
        a.setFromValue_(now.opacity() if now is not None else 1.0 - want)
        a.setDuration_(0.45)
        self.edges.setOpacity_(want)
        self.edges.addAnimation_forKey_(a, "glow")

    def _edges(self) -> None:
        x0, y0, w, h = self.frame
        d = 9.0
        self.edges = Quartz.CALayer.layer()
        self.edges.setOpacity_(0.0)
        for rect, a, b in (((x0, y0, w, d), (0.5, 0), (0.5, 1)), ((x0, y0 + h - d, w, d), (0.5, 1), (0.5, 0)),
                           ((x0, y0, d, h), (0, 0.5), (1, 0.5)), ((x0 + w - d, y0, d, h), (1, 0.5), (0, 0.5))):
            g = Quartz.CAGradientLayer.layer()
            g.setFrame_((rect[:2], rect[2:]))
            g.setStartPoint_(a)
            g.setEndPoint_(b)
            g.setColors_(many([color(0.48, 0.52, 1.0, 0.5), color(0.48, 0.52, 1.0, 0.13), color(0.48, 0.52, 1.0, 0.0)]))
            g.setLocations_(many([0.0, 0.3, 1.0]))
            self.edges.addSublayer_(g)
        self.content.insertSublayer_atIndex_(self.edges, 0)

    def close(self) -> None:
        self.window.orderOut_(None)
        self.window.close()
