"""Words on screen: they arrive in step with a voice, and a word that is shown never moves again.

Flow lays words out line by line. New pieces only ever add to the end; older lines slide up and away, so
no more than two or three lines are on screen. Every word is its own small layer: showing one is a fade,
never a redraw. Right-to-left and mixed text is placed by Core Text, whole pieces at a time, and words
come in reading order whichever way they run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import Quartz as Q
from AppKit import (NSAttributedString, NSColor, NSFont, NSFontAttributeName, NSForegroundColorAttributeName,
                    NSMutableParagraphStyle, NSParagraphStyleAttributeName)
from CoreText import (CTLineCreateWithAttributedString, CTLineDraw, CTLineGetGlyphRuns, CTLineGetTypographicBounds,
                      CTRunGetAdvances, CTRunGetGlyphCount, CTRunGetPositions, CTRunGetStringIndices)

from face_motion import STRONG, Glide, Spring, clamp, ease_out, is_rtl, smooth

RISE = 4.0          # a new word comes up this far
FADE_IN = 0.12      # and fades in over this long, softly, while she says it
CPS = 15.5          # characters she says per second until her real pace is known
PAD = 3.0           # room around a word's picture, so nothing is cut off
MARKUP = re.compile(r"\*\*|__|`+|^\s{0,3}#{1,6}\s+|^\s*[-*•]\s+", re.M)


def clean(text: str) -> str:
    """The words only: no markdown signs, no line breaks, no double spaces."""
    return " ".join(MARKUP.sub("", text or "").split())


@dataclass(slots=True)
class Look:
    """How words are set. scale = pixels per point of the screen they are on."""
    size: float = 15.0
    rgb: tuple = (1.0, 1.0, 1.0)
    weight: float = 0.3
    scale: float = 2.0
    shadow: bool = False      # when there is no backing behind the words
    _font: object = None

    @property
    def font(self):
        if self._font is None:
            self._font = NSFont.systemFontOfSize_weight_(self.size, self.weight)
        return self._font

    @property
    def line(self) -> float:
        return round(self.size * 1.4 * 2) / 2

    def attributed(self, text: str, rtl: bool):
        para = NSMutableParagraphStyle.alloc().init()
        para.setBaseWritingDirection_(1 if rtl else 0)
        return NSAttributedString.alloc().initWithString_attributes_(text, {
            NSFontAttributeName: self.font, NSParagraphStyleAttributeName: para,
            NSForegroundColorAttributeName: NSColor.colorWithSRGBRed_green_blue_alpha_(*self.rgb, 1.0)})

    def ct_line(self, text: str, rtl: bool):
        return CTLineCreateWithAttributedString(self.attributed(text, rtl))

    def width(self, text: str, rtl: bool = False) -> float:
        w = CTLineGetTypographicBounds(self.ct_line(text, rtl), None, None, None)
        return float(w[0] if isinstance(w, tuple) else w)


def place(words: list[str], look: Look, rtl: bool) -> tuple[list[tuple[float, float]], float]:
    """(left, width) of each word when they are set together on one line, and the line's width.
    Core Text decides the order, so an English name inside an Arabic sentence sits where it should."""
    text = " ".join(words)
    owner, pos = [], 0
    for i, w in enumerate(words):         # Core Text counts UTF-16 units, so do the same
        n = len(w.encode("utf-16-le")) // 2
        owner += [i] * n + [-1]
        pos += n + 1
    lo, hi = [1e9] * len(words), [-1e9] * len(words)
    line = look.ct_line(text, rtl)
    for run in CTLineGetGlyphRuns(line):
        n = CTRunGetGlyphCount(run)
        whole = (0, n)
        for at, idx, adv in zip(CTRunGetPositions(run, whole, None), CTRunGetStringIndices(run, whole, None),
                                CTRunGetAdvances(run, whole, None)):
            i = owner[idx] if idx < len(owner) else -1
            if i >= 0:
                lo[i], hi[i] = min(lo[i], at.x), max(hi[i], at.x + adv.width)
    total = CTLineGetTypographicBounds(line, None, None, None)
    total = float(total[0] if isinstance(total, tuple) else total)
    return [(a, b - a) if b > a else (0.0, 0.0) for a, b in zip(lo, hi)], total


@dataclass(slots=True)
class Word:
    text: str
    line: int
    x: Spring                 # left edge; from the right edge of the text (negative) when right-to-left
    w: float
    t0: float = 0.0           # when it starts to appear
    gone: float = 0.0         # when it was replaced (live words that were heard wrong at first)
    layer: object = None
    done: bool = False


def spread(words: list[str], secs: float) -> list[float]:
    """When each word starts, if saying them all takes `secs`: long words take longer, commas breathe."""
    at, t = [], 0.0
    for w in words:
        at.append(t)
        t += 1.6 + sum(c.isalnum() for c in w) + (3.5 if w[-1] in ".!?؟…:;؛" else 2.2 if w[-1] in ",،" else 0.0)
    tail = 3.5 if words and words[-1][-1] in ".!?؟…" else 0.0        # the pause after the last word is not spoken
    k = secs / max(1e-6, t - tail)
    return [x * k for x in at]


@dataclass
class Flow:
    """One utterance, his or hers. `layer` holds the words; its origin is the first line's outer corner
    (top left, or top right when the text runs right to left)."""
    look: Look
    max_w: float = 460.0
    visible: int = 2
    still: bool = False       # Reduce Motion: fade only
    rtl: bool | None = None
    cps: float = CPS
    words: list[Word] = field(default_factory=list)
    text: str = ""
    cut: bool = False         # he spoke over it: nothing more appears
    closed: bool = False      # the last piece has arrived
    layer: object = None
    live: bool = False        # his words as he talks: the line makes room faster

    def __post_init__(self) -> None:
        self.layer = Q.CALayer.layer()
        self.scroll = Glide(0.0, 0.6, eps=0.02)
        self.cursor = 0.0          # when the next word may start
        self.used = 0.0            # width taken on the last line
        self.lines = 0
        self.widest = 0.0
        self.old: list[Word] = []  # replaced words, fading out
        self._mark: tuple[float, int] | None = None   # (arrival, length) of the newest piece
        self.top = 0               # the first line that must be in view
        self._begun = 0            # words[:_begun] have started, so a long reply stays cheap

    # ---- adding words ------------------------------------------------------------------------
    def _fit(self, word: str) -> str:
        if self.look.width(word) <= self.max_w:
            return word
        while len(word) > 4 and self.look.width(word + "…") > self.max_w:
            word = word[:-max(1, len(word) // 10)]
        return word + "…"

    def _lay(self, words: list[str]) -> list[Word]:
        """Put words after what is there, line by line."""
        out: list[Word] = []
        space = self.look.width("a a") - 2 * self.look.width("a")
        i = 0
        while i < len(words):
            if not self.lines:
                self.lines = 1
            gap = space if self.used > 0 else 0.0
            room, n, total = self.max_w - self.used - gap, 0, 0.0
            while i + n < len(words):
                w = self.look.width(words[i + n], bool(self.rtl)) + (space if n else 0)
                if total + w > room and (n or self.used > 0):
                    break
                total, n = total + w, n + 1
            if n == 0:
                self.lines, self.used = self.lines + 1, 0.0
                continue
            part = words[i:i + n]
            spots, width = place(part, self.look, bool(self.rtl))
            start = self.used + gap
            for text, (x, w) in zip(part, spots):
                left = -(start + width) + x if self.rtl else start + x
                out.append(Word(text, self.lines - 1, Spring(round(left * 2) / 2, 0.3, eps=0.05), w))
            self.used = start + width
            self.widest = max(self.widest, self.used)
            i += n
        return out

    def add(self, text: str, now: float, last: bool = False, pace: float | None = None,
            secs: float | None = None, starts: list[float] | None = None) -> None:
        """The next piece, sounding from now on. All of it gets its place at once; then its words appear in
        step with her: at `starts` (seconds, one per word), or spread over `secs`, or at her usual pace.
        secs = 0: all together. What was still waiting from the piece before appears first."""
        text = clean(text)
        self.closed = self.closed or last
        if not text:
            return
        if self.rtl is None:
            self.rtl = is_rtl(text)
        if self._mark and secs is None:      # learn her real pace from how long the last piece took
            t, n = self._mark
            took = now - t
            if 0.4 < took < 15 and 7 < n / took < 32:
                self.cps += (clamp(n / took, 10, 24) - self.cps) * 0.4
        self._mark = (now, len(text))
        late = self._waiting(now)
        for k, w in enumerate(late):
            w.t0 = now + 0.16 * k / len(late)
        self.cursor = now + (0.16 if late and secs is None else 0.0)
        self.text = f"{self.text} {text}".strip()
        raw = text.split()
        had = (self.lines, self.used, self.widest)
        new = self._lay([self._fit(x) for x in raw])
        first = new[0].line
        if had[1] > 0 and new[-1].line - first >= self.visible:   # it fits only from a fresh line
            self.lines, self.used, self.widest = had[0] + 1, 0.0, had[2]
            new = self._lay([self._fit(x) for x in raw])
            first = new[0].line
        self.top = max(self.top, min(first, self.lines - self.visible))    # make room once, before it begins
        if starts and len(starts) == len(raw):
            at = [max(0.0, float(t)) for t in starts]
            total = max(secs or 0.0, at[-1] + 0.2)
        elif secs is not None:
            at, total = spread(raw, max(0.0, secs)), max(0.0, secs)
        else:
            at, total = [], 0.0
        for i, w in enumerate(new):
            w.t0 = self.cursor + at[i] if at else self.cursor
            if not at:
                self.cursor += (len(w.text) + 1) / (pace or self.cps)
            self.words.append(w)
        if at:
            self.cursor += total

    def _waiting(self, now: float) -> list[Word]:
        i = self._begun                      # this counts a little ahead of the clock
        while i and self.words[i - 1].t0 > now:
            i -= 1
        return [w for w in self.words[i:] if w.t0 > now]

    def retime(self, end: float, now: float) -> None:
        """The piece will end at another moment: the words still to come close up or spread out evenly."""
        if self.cursor <= now or end <= now:
            return self.hurry(now)
        k = (end - now) / (self.cursor - now)
        for w in self._waiting(now):
            w.t0 = now + (w.t0 - now) * k
        self.cursor = end

    def hurry(self, now: float, within: float = 0.35) -> None:
        """She has finished talking: everything not shown yet appears now."""
        late = self._waiting(now)
        for k, w in enumerate(late):
            w.t0 = now + within * k / len(late)
        self.cursor = now + (within if late else 0.0)

    def stop(self, now: float) -> None:
        """She was cut off: what she did not get to say never appears."""
        self.cut = True
        self.words = [w for w in self.words if w.t0 <= now]
        self._begun = min(self._begun, len(self.words))
        self.text = " ".join(w.text for w in self.words)
        self.used = self.max_w                      # anything after this starts on a new line
        self.cursor = now

    def replace(self, text: str, now: float) -> None:
        """Live words: the whole sentence as understood so far. Words that did not change stay exactly
        where they are; only the end is corrected."""
        words = [self._fit(w) for w in clean(text).split()]
        if self.rtl is None or (len(self.words) < 3 and STRONG.search(text)):
            turn = is_rtl(" ".join(words))
            if self.rtl is not None and turn != self.rtl:      # the first guess was the other language
                self._drop(self.words, now)
                self.words = []
            self.rtl = turn
        self.text = " ".join(words)
        self.used, self.lines, self.widest = 0.0, 0, 0.0
        new = self._lay(words)
        keep: list[Word] = []
        same = True
        for i, w in enumerate(new):
            old = self.words[i] if i < len(self.words) else None
            same = same and old is not None and old.text == w.text and old.line == w.line
            if same:
                old.x.target, old.w = w.x.value, w.w           # only bidi can move it: it slides
                old.done = old.done and old.layer is not None  # it had scrolled away and may come back
                keep.append(old)
            else:
                w.t0 = now
                keep.append(w)
        self._drop([w for w in self.words if not any(w is k for k in keep)], now)
        self.words = keep
        self._begun = 0

    def _drop(self, words: list[Word], now: float) -> None:
        for w in words:
            if w.layer is not None:
                w.gone = now
                self.old.append(w)

    # ---- time --------------------------------------------------------------------------------
    def started(self, now: float) -> int:
        """How many lines have begun."""
        i = self._begun
        while i < len(self.words) and self.words[i].t0 <= now + 0.12:   # the line makes room just before
            i += 1
        self._begun = i
        return self.words[i - 1].line + 1 if i else 0

    def shown(self) -> tuple[float, int]:
        """(width, lines) of what can be read right now: the backing is exactly as big as its words."""
        begun = self.words[:self._begun]
        if not begun:
            return 0.0, 1
        last = begun[-1].line
        seen = [w for w in begun if w.line > last - self.visible]
        wide = max(-w.x.target if self.rtl else w.x.target + w.w for w in seen)
        return wide, min(self.visible, last + 1)

    def waiting(self, now: float) -> bool:
        return bool(self.words) and self.words[-1].t0 + FADE_IN > now

    def step(self, now: float, dt: float) -> bool:
        """Advance and update the layers. True while anything still moves."""
        lines = self.started(now)
        self.scroll.target = float(max(0, lines - self.visible, self.top))
        if self.still:
            self.scroll.jump(self.scroll.target)
        self.scroll.response = (0.3 if self.live else 0.6) + 0.25 * min(6.0, abs(self.scroll.target - self.scroll.value))   # far = calmer, not faster
        self.scroll.step(dt)
        lh, top = self.look.line, self.scroll.value
        busy = self.scroll.moving() or self.waiting(now)
        self.layer.setPosition_((0, -top * lh))
        for w in self.words[:self._begun]:
            if w.done and w.line >= top and not w.x.moving():
                continue
            edge = clamp((w.line - top + 1) / 0.95)       # a line sliding out is gone before it leaves
            if edge <= 0:
                if w.layer is not None:
                    w.layer.removeFromSuperlayer()
                    w.layer = None
                w.done = True
                continue
            p = clamp((now - w.t0) / FADE_IN)
            if p <= 0:
                continue
            if w.layer is None:
                if w.done:
                    continue
                w.layer = self._picture(w)
            moving = w.x.step(dt)
            busy = busy or moving
            rise = 0.0 if self.still else RISE * (1 - ease_out(p))
            w.layer.setPosition_((w.x.value - PAD, w.line * lh - PAD + rise))
            w.layer.setOpacity_(smooth(p) * smooth(edge))
            w.done = p >= 1 and not moving and edge >= 1
        for w in self.old[:]:
            p = clamp((now - w.gone) / 0.12)
            w.layer.setOpacity_(min(w.layer.opacity(), 1 - p))
            busy = True
            if p >= 1:
                w.layer.removeFromSuperlayer()
                self.old.remove(w)
        return busy

    def _picture(self, w: Word):
        """The word as a small picture in its own layer (drawn once)."""
        s, h = self.look.scale, self.look.line + 2 * PAD
        pw, ph = int((w.w + 2 * PAD) * s) + 2, int(h * s)
        from orb import _space
        ctx = Q.CGBitmapContextCreate(None, pw, ph, 8, 0, _space(),
                                      Q.kCGImageAlphaPremultipliedFirst | Q.kCGBitmapByteOrder32Little)
        Q.CGContextScaleCTM(ctx, s, s)
        if self.look.shadow:
            Q.CGContextSetShadowWithColor(ctx, (0, -0.5 * s), 2.5 * s, Q.CGColorCreateGenericRGB(0, 0, 0, 0.9))
        f = self.look.font
        base = (self.look.line - (f.ascender() - f.descender())) / 2 - f.descender() + PAD
        Q.CGContextSetTextPosition(ctx, PAD, round(base * s) / s)
        CTLineDraw(self.look.ct_line(w.text, bool(self.rtl)), ctx)
        lay = Q.CALayer.layer()
        lay.setAnchorPoint_((0, 0))
        lay.setBounds_(((0, 0), (pw / s, ph / s)))
        lay.setContentsScale_(s)
        lay.setContents_(Q.CGBitmapContextCreateImage(ctx))
        self.layer.addSublayer_(lay)
        return lay
