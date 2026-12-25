"""Her body on screen: the orb, its light, where it is, and the small satellites that stand for jobs.

While something changes, one small picture of the orb is drawn per frame. When she is calm the picture
stops: the slow breathing and the satellites run inside the window server, so this process sleeps.
Positions are points on the desktop, y down, (0, 0) at the main screen's top left.
"""

from __future__ import annotations

import math

import Quartz as Q
from Foundation import NSArray

from face_motion import Glide, Spring, approach, clamp, smooth
from orb import CANVAS, IDX, Orb

RADIUS = 24.0              # at size 1.0
BREATH_S = 4.6             # one breath, in or out
SAT_TURN = 12.0            # seconds for a satellite to go round
MAX_SATS = 6
JOB_STAY = 7.0             # seconds a finished job's satellite stays, in its new colour
SAT_COLOR = {"running": (0.86, 0.82, 1.0), "done": (0.36, 0.90, 0.56), "failed": (1.0, 0.45, 0.38),
             "cancelled": (0.62, 0.62, 0.68)}
AMBER = (1.0, 0.66, 0.12) * 2                       # her voice is off
MOON = (0.97, 0.97, 1.0, 0.36, 0.42, 0.86)         # quiet mode, for a film or a pause: moonlight; she waits until he calls


def color(r: float, g: float, b: float, a: float = 1.0):
    return Q.CGColorCreateSRGB(r, g, b, a)


def many(xs):
    """A list for Core Animation. A Python list handed to it is never given back (the cards and the menu lost some at every drawing)."""
    return NSArray.arrayWithArray_(xs)


def let_go(view) -> None:
    """Take a view away for good. Its click knows the view and the view its click: such a ring is never freed by itself."""
    def open_ring(v) -> None:
        for u in list(v.subviews()):
            open_ring(u)
        for name in ("act", "pressed"):
            if name in getattr(v, "__dict__", {}):
                setattr(v, name, _nothing)
    open_ring(view)
    view.removeFromSuperview()


def _nothing(*_) -> None:
    pass


def radial(size: float):
    g = Q.CAGradientLayer.layer()
    g.setType_("radial")
    g.setStartPoint_((0.5, 0.5))
    g.setEndPoint_((1.0, 1.0))
    g.setBounds_(((0, 0), (size, size)))
    return g


def slow(anim, fps: float = 30.0):
    """Calm loops do not need 120 pictures a second; this lets the display rest too."""
    try:
        anim.setPreferredFrameRateRange_(Q.CAFrameRateRangeMake(fps * 0.5, fps, fps))
    except (AttributeError, TypeError, ValueError):
        pass          # older macOS: it runs at the display's rate
    return anim


GESTURES = {               # seconds, sideways and up/down in points, how many times
    "nod": (0.85, 0.0, 3.2, 1.5), "laugh": (0.85, 0.0, 1.8, 3.0), "shake": (0.75, 3.6, 0.0, 2.0),
    "wiggle": (0.90, 3.2, 0.0, 1.5), "hop": (0.60, 0.0, -7.0, 0.5), "droop": (1.40, 0.0, 4.0, 0.5)}
SAME = {"bounce": "hop", "spin": "wiggle"}
GESTURE_GAP = 1.2          # seconds of quiet after one: a body that keeps twitching looks broken


def gesture(kind: str, t: float) -> tuple[float, float] | None:
    """Body language: (dx, dy) t seconds in, y down. None when it is over. It swells and fades like one
    breath, so it starts and ends with no speed at all, whatever else she is doing."""
    if kind not in GESTURES:
        return None
    long, dx, dy, times = GESTURES[kind]
    if t >= long:
        return None
    p = max(0.0, t / long)
    s = math.sin(math.pi * p) ** 2 * (math.sin(2 * math.pi * times * p) if times > 0.5 else 1.0)
    return dx * s, dy * s


def orbit(phase: float, r: float) -> tuple[float, float, float]:
    """A satellite's place around the orb and its depth (1 = nearest), on a tilted ring."""
    a = 2 * math.pi * phase
    x, y = 1.62 * r * math.cos(a), 0.52 * r * math.sin(a)
    c, s = math.cos(-0.36), math.sin(-0.36)
    return x * c - y * s, x * s + y * c, math.sin(a)


class Satellite:
    def __init__(self, job: dict, slot: int):
        self.job, self.slot = job, slot
        self.show = Spring(0.0, 0.45)
        self.show.target = 1.0
        self.layer = Q.CALayer.layer()       # travels (window server)
        self.dot = Q.CALayer.layer()         # appears, changes colour (us)
        self.layer.addSublayer_(self.dot)
        self.rgb = list(SAT_COLOR.get(job.get("state", "running"), SAT_COLOR["running"]))
        self.r, self.until = 0.0, None

    def fly(self, r: float, now: float, still: bool) -> None:
        """Start the endless turn. The phase comes from the clock, so restarting it never jumps."""
        self.r = r
        d = 5.6 * r / RADIUS
        self.dot.setBounds_(((0, 0), (d, d)))
        self.dot.setCornerRadius_(d / 2)
        self.dot.setBorderWidth_(0)
        self.dot.setShadowOpacity_(0.55)
        self.dot.setShadowRadius_(1.6)
        self.dot.setShadowOffset_((0, 0))
        off = (self.slot * 0.381966) % 1.0
        x, y, z = orbit(now / SAT_TURN + off, r)
        self.layer.setPosition_((x, y))
        self.layer.setZPosition_(2 if z >= 0 else -1)
        self.layer.setOpacity_(0.72 + 0.28 * z)
        self.layer.removeAllAnimations()
        if still:
            return
        n = 48
        path = [orbit(i / n + off, r) for i in range(n + 1)]
        group = Q.CAAnimationGroup.animation()
        parts = []
        for key, values in (("position", [Q.NSValue.valueWithPoint_((x, y)) for x, y, _ in path]),
                            ("opacity", [0.72 + 0.28 * z for *_, z in path]),
                            ("transform.scale", [0.88 + 0.12 * z for *_, z in path]),
                            ("zPosition", [2 if z >= 0 else -1 for *_, z in path])):
            a = Q.CAKeyframeAnimation.animationWithKeyPath_(key)
            a.setValues_(values)
            a.setDuration_(SAT_TURN)
            if key == "zPosition":
                a.setCalculationMode_("discrete")
            parts.append(a)
        group.setAnimations_(parts)
        group.setDuration_(SAT_TURN)
        group.setRepeatCount_(1e9)
        group.setTimeOffset_(now % SAT_TURN)
        self.layer.addAnimation_forKey_(slow(group), "orbit")

    def step(self, dt: float) -> bool:
        want = SAT_COLOR.get(self.job.get("state", "running"), SAT_COLOR["running"])
        busy = self.show.step(dt)
        for i in range(3):
            self.rgb[i] = approach(self.rgb[i], want[i], 8, dt)
        busy = busy or max(abs(a - b) for a, b in zip(self.rgb, want)) > 0.01
        self.dot.setBackgroundColor_(color(*self.rgb))
        s = clamp(self.show.value)
        self.dot.setOpacity_(s)
        self.dot.setTransform_(Q.CATransform3DMakeScale(0.4 + 0.6 * s, 0.4 + 0.6 * s, 1))
        return busy


class Body:
    def __init__(self, scale: float = 2.0):
        self.orb = Orb()
        self.scale, self.k, self.r = scale, 1.0, RADIUS
        self.x, self.y = Glide(0, eps=0.05), Glide(0, eps=0.05)
        self.pop = Spring(1.0, 0.25, eps=0.001)          # answers the pointer
        self.mix = Spring(0.0, 0.4, eps=0.002)                # 1 = wholly in the colour of her mode
        self.mode, self.dye = AMBER, AMBER                    # that colour, and what is shown of it on the way there
        self.alpha = Spring(1.0, 0.3, eps=0.002)
        self.breath = Spring(1.0, 0.4, eps=0.0005)            # what is left of a breath when she wakes
        self.gestures: list[tuple[str, float, float]] = []    # (kind, start, strength)
        self.sats: list[Satellite] = []
        self.still = self.contrast = False
        self.resting = self._drawn = False
        self._quiet = 0.0                                     # no new gesture before this moment
        self.layer = Q.CALayer.layer()                        # where she is, and how visible
        self.chest = Q.CALayer.layer()                        # breathing, press and hover
        self.halo, self.core, self.lines = radial(100), radial(100), Q.CALayer.layer()
        self.halo.setZPosition_(-3)
        self.core.setZPosition_(0)
        self.lines.setZPosition_(1)
        for lay in (self.halo, self.core, self.lines):
            self.chest.addSublayer_(lay)
        self.chest.setZPosition_(0)
        self.layer.addSublayer_(self.chest)
        self.at = (0.0, 0.0)
        self.resize(1.0)

    def resize(self, k: float, scale: float | None = None) -> None:
        self.wake()
        self.k, self.r, self.scale = k, RADIUS * k, scale or self.scale
        side = 2 * CANVAS * self.r
        self.lines.setBounds_(((0, 0), (side, side)))
        self.lines.setContentsScale_(self.scale)
        self._drawn = False
        self.halo.setBounds_(((0, 0), (self.r * 4.8, self.r * 4.8)))
        self.core.setBounds_(((0, 0), (self.r * 3.0, self.r * 3.0)))
        self.dress()
        for s in self.sats:
            s.r = 0.0

    def dress(self) -> None:
        """The dark glass inside the sphere: it carries the lines on any wallpaper, and has no edge."""
        a = 0.94 if self.contrast else 0.66
        self.core.setColors_(many([color(0.09, 0.06, 0.16, a), color(0.05, 0.03, 0.10, a),
                              color(0.03, 0.02, 0.07, a * 0.30), color(0.02, 0.01, 0.05, a * 0.09),
                              color(0.0, 0.0, 0.02, 0.0)]))
        self.core.setLocations_(many([0.0, 0.585, 0.655, 0.76, 1.0]))

    # ---- calm loop ---------------------------------------------------------------------------
    def rest(self) -> None:
        """Hand one slow breath to the window server: this process has nothing left to draw."""
        if self.resting or self.still or self.orb.state != "idle":
            return                                            # paused, or Reduce Motion: simply still
        a = Q.CABasicAnimation.animationWithKeyPath_("transform.scale")
        a.setFromValue_(1.0)
        a.setToValue_(1.022)
        a.setTimingFunction_(Q.CAMediaTimingFunction.functionWithName_("easeInEaseOut"))
        a.setDuration_(BREATH_S)
        a.setAutoreverses_(True)
        a.setRepeatCount_(1e9)
        self.chest.addAnimation_forKey_(slow(a), "calm")
        self.resting = True

    def wake(self) -> None:
        """Take over from the breath exactly where it is on screen."""
        if not self.resting:
            return
        shown = self.chest.presentationLayer()
        if shown is not None:
            self.breath.value = float(shown.valueForKeyPath_("transform.scale") or 1.0)
        self.chest.removeAnimationForKey_("calm")
        self.resting = False
        self.orb.last = 0.0

    def go(self, x: float, y: float) -> None:
        """Fly there. A long way takes a little longer: speed stays calm to look at."""
        d = math.hypot(x - self.x.value, y - self.y.value)
        self.x.response = self.y.response = 0.40 + min(0.36, d / 3600)
        self.x.target, self.y.target = x, y

    def gesture(self, kind: str, at: float, now: float, much: float = 1.0) -> None:
        """One at a time, with some quiet after it. What comes too soon is dropped, not queued."""
        kind = SAME.get(kind, kind)
        if kind in GESTURES and at >= self._quiet:
            self.gestures = [(kind, at, much)]
            self._quiet = at + GESTURES[kind][0] + GESTURE_GAP

    # ---- jobs --------------------------------------------------------------------------------
    def set_jobs(self, jobs: list[dict], now: float) -> None:
        """One satellite per running job. A finished one shows its colour for a few seconds and leaves,
        even if it stays in the list. A slot is kept while its job is here, so none of them hop."""
        want = {str(j.get("id")): j for j in jobs}
        here = {str(s.job.get("id")): s for s in self.sats if s.show.target > 0}
        for key, s in here.items():
            j = want.get(key)
            if j is None:
                s.show.target = 0.0
                continue
            if j.get("state") != "running" and s.job.get("state") == "running":
                s.until = now + JOB_STAY
            s.job = j
        for key, j in want.items():
            if key in here or j.get("state", "running") != "running" or len(here) >= MAX_SATS:
                continue
            taken = {t.slot for t in self.sats}
            s = here[key] = Satellite(j, next(i for i in range(99) if i not in taken))
            self.sats.append(s)
            self.layer.addSublayer_(s.layer)

    def next_change(self) -> float | None:
        ends = [s.until for s in self.sats if s.until is not None and s.show.target > 0]
        return min(ends) if ends else None

    # ---- time --------------------------------------------------------------------------------
    def step(self, state: str, level: float, now: float, dt: float) -> bool:
        """One frame. True while she needs another one."""
        moving = False
        for s in (self.x, self.y, self.pop, self.mix, self.alpha, self.breath):
            moving = s.step(dt) or moving
        if self.dye != self.mode:                             # from one mode's colour into the other's, never a jump
            near = tuple(approach(a, b, 9.0, dt) for a, b in zip(self.dye, self.mode))
            self.dye = self.mode if self.mix.value < 0.02 or max(abs(a - b) for a, b in zip(near, self.mode)) < 0.004 else near
            moving = True
        gx = gy = 0.0
        keep = []
        for kind, t0, much in self.gestures:
            g = gesture(kind, max(0.0, now - t0)) if now >= t0 else (0.0, 0.0)
            if g is None:
                continue
            keep.append((kind, t0, much))
            gx, gy = gx + g[0] * much, gy + g[1] * much
        self.gestures = keep
        if self.still:
            gx = gy = 0.0
        if self.orb.state != state:
            self._drawn = False
        calm = (state in ("idle", "muted", "call") and not moving and not keep and self.orb.state == state
                and self.orb.settled())
        if calm:
            if not self._drawn:                               # what stays visible is always the true shape
                self._show()
            self.rest()
        else:
            self.wake()
            self.orb.step(state, level, now)
            self._show()
            moving = True
        self.at = (self.x.value + gx, self.y.value + gy)
        self.layer.setOpacity_(clamp(self.alpha.value))
        if not self.resting:
            p = self.pop.value * self.breath.value
            self.chest.setTransform_(Q.CATransform3DMakeScale(p, p, 1))
        for s in self.sats[:]:
            if s.r != self.r:
                s.fly(self.r, now, self.still)
            if s.until is not None and now >= s.until:
                s.show.target = 0.0
            if s.show.moving() or s.show.value == 1.0:
                moving = s.step(dt) or moving
            if s.show.target == 0.0 and not s.show.moving():
                s.layer.removeFromSuperlayer()
                self.sats.remove(s)
        return moving or bool(keep)

    def _show(self) -> None:
        self.lines.setContents_(self.orb.image(self.r, self.scale, rgb=self.dye, mix=self.mix.value))
        self._light()
        self._drawn = True

    def _light(self) -> None:
        """The light inside her: her own colour, brighter with a voice. It ends at her edge (0.417 of this layer): what is behind her keeps its colour."""
        v = self.orb.vec
        g = clamp(float(v[IDX["glow"]])) * (0.5 + 0.9 * self.orb.level) * (0.0 if self.contrast else 1.0)
        c = self.orb.tone(0.5, self.dye, self.mix.value)
        self.halo.setColors_(many([color(*c, 0.50 * g), color(*c, 0.42 * g), color(*c, 0.0), color(*c, 0.0)]))
        self.halo.setLocations_(many([0.0, 0.36, 0.41, 1.0]))
