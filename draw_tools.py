"""The tools she draws with: the pencil in any app, Krita, marks and a brush on the see-through layer, whole pictures, handwriting.

register(mcp, core) adds them to her tool server. NAMES lists them for anyone who needs to know which exist.
"""
from __future__ import annotations

import functools
import json
import math
import os
import re
import threading
import time
from pathlib import Path

import anyio
from mcp.server.mcpserver import Image

import face_brush      # her brush on the see-through layer
import live_brush
import more_tools
import painting        # Krita
import pictures
import sketch          # curves, SVG paths, shading lines
from computer import HandsOff
from options import halted
from overlay_client import shapes_to_logical

NAMES = ("pencil", "paint", "annotate", "screen_brush", "artist", "write_on_screen")
_core = None            # the running tool server: its hands, its eyes, its overlay. Looked up at each use, so that there is only one of each

CLOSED = ("circle", "ellipse", "rectangle", "triangle", "diamond", "path")      # shapes with an inside


def _crossings(corners: list[list[float]], y: float) -> list[float]:
    """Where a level line at y meets the edge of a closed shape, from left to right."""
    met = []
    ax, ay = corners[-1]
    for bx, by in corners:
        if (ay > y) != (by > y):
            met.append(ax + (bx - ax) * (y - ay) / (by - ay))
        ax, ay = bx, by
    return sorted(met)


def _colour_in(corners: list[list[float]], gap: float) -> list[list[list[float]]]:
    """Rows of pencil across a closed shape, `gap` apart. As long as a row is one piece the pencil stays down and turns at the
    edge; where the shape is split in two (a bay, a hole) every piece gets a line of its own."""
    lines, snake = [], []
    if len(corners) < 3:
        return lines
    top, bottom = min(y for _, y in corners), max(y for _, y in corners)
    for row in range(int((bottom - top) / gap) + 1):
        y = top + gap * (row + 0.5)
        if y >= bottom:
            break
        met = _crossings(corners, y)
        pieces = [[[a, y], [b, y]] for a, b in zip(met[::2], met[1::2]) if b - a > 1]
        if len(pieces) == 1:
            ends = pieces[0]
            snake.extend(ends[::-1] if len(snake) % 4 else ends)
            continue
        if snake:
            lines.append(snake)
            snake = []
        lines.extend(pieces)
    return lines + [snake] if snake else lines


def _shape_strokes(shape: dict) -> list[list[list[float]]]:
    """All pencil lines of one shape: colour and shading first, so that its edge is drawn on top of them."""
    edge, inside = _edge(shape), []
    if shape.get("type") in CLOSED:
        for line in (e for e in edge if len(e) > 2):
            if shape.get("fill"):
                inside += _colour_in(line, sorted((1.0, float(shape.get("fill_step", 2)), 8.0))[1])
            elif shape.get("hatch"):
                inside += sketch.hatch(line, sorted((3.0, float(shape["hatch"]), 60.0))[1], float(shape.get("angle", 45)))
    return inside + edge if shape.get("outline", True) else inside


def _round(mx: float, my: float, rx: float, ry: float, parts: int) -> list[list[float]]:
    turn = math.tau / parts
    return [[mx + rx * math.cos(k * turn), my + ry * math.sin(k * turn)] for k in range(parts + 1)]


def _edge(shape: dict) -> list[list[list[float]]]:
    """The outline of a shape as pencil lines, in picture positions."""
    shape = sketch.plain_shape(shape)
    kind, num = shape.get("type"), lambda name, other: float(shape.get(name, other))
    left, top = num("x", 0), num("y", 0)
    if kind == "circle":
        r = num("radius", 40)
        return [_round(left, top, r, r, max(24, int(r)))]
    if kind == "path":
        if shape.get("d"):
            return sketch.svg_path(str(shape["d"]), left, top, num("scale", 1))
        line = [[float(p[0]), float(p[1])] for p in shape.get("points") or ()]
        if shape.get("smooth"):
            line = sketch.smooth(line, closed=any(shape.get(k) for k in ("closed", "fill", "hatch")))
        return [line]
    right, bottom = num("x2", left), num("y2", top)
    if kind == "line":
        return [[[left, top], [right, bottom]]]
    if kind == "arrow":
        length = math.hypot(right - left, bottom - top) or 1.0
        ux, uy = (right - left) / length, (bottom - top) / length            # the way it points
        barb = lambda side: [right - 14 * ux - side * 8 * uy, bottom - 14 * uy + side * 8 * ux]
        return [[[left, top], [right, bottom]], [barb(1), [right, bottom], barb(-1)]]
    midx, midy = (left + right) / 2, (top + bottom) / 2
    if kind == "ellipse":
        return [_round(midx, midy, abs(right - left) / 2, abs(bottom - top) / 2, 60)]
    corners = {"rectangle": [(left, top), (right, top), (right, bottom), (left, bottom)],
               "triangle": [(midx, top), (right, bottom), (left, bottom)],
               "diamond": [(midx, top), (right, midy), (midx, bottom), (left, midy)]}.get(kind)
    if corners is None:
        raise ValueError(f"the pencil knows no shape called {kind!r}")
    return [[list(c) for c in (*corners, corners[0])]]


def pencil(shapes: list[dict], screenshot_after: bool = True) -> list | str:
    """Draw in a drawing app with the pointer as a pencil: it goes down, follows the line and comes up again. Choose the app's pen
    and its colour first, then call this. Positions are those of the picture.
    Each shape is {type, ...}:
    - circle: middle x, y and radius. rectangle, ellipse, triangle, diamond: two opposite corners x, y and x2, y2.
    - line, arrow: from x, y to x2, y2, where the arrow has its head.
    - path: points [[x, y], ...] for anything free; "smooth": true makes a soft curve of them, "closed": true joins the ends. Or
      "d", an SVG path (M L H V C S Q T A Z) placed at x, y and sized by "scale", for exact shapes.
    Colour: "fill": true colours a closed shape in with the pencil. Prefer it to the app's paint bucket, which runs out through small
    gaps. "fill_step" is the distance between its rows (2; with a thick pen 3 or 4 is quicker). "hatch": 8 shades with lines that far
    apart, at "angle" 45. "outline": false leaves the edge off, for soft colour and shadows.
    Large areas first, small things on top of them. At most 120 shapes a call. Words are not drawn: the app has a text tool, and type_text fills it."""
    try:
        strokes = [st for s in shapes[:120] for st in _shape_strokes(s) if len(st) >= 2]
        if len(shapes) > 120 or len(strokes) > 4000:
            return f"Error: too much for one call ({len(shapes)} shapes, {len(strokes)} strokes; at most 120 and 4000). Nothing drawn: split it."
    except (ValueError, TypeError, IndexError) as e:
        return f"Error: {e}"
    _core.ov.status("acting", "Drawing")
    with _core._hands() as stop:
        for st in strokes:
            while len(st) >= 2:
                if _core.touched.is_set():        # he needs the mouse: he gets it, and she goes on only if the page is still there
                    _core._step_aside(stop, _core._page)
                if stop.is_set():
                    raise HandsOff("called off")
                _core.place.show(*_core.comp.to_logical(st[0]))
                try:
                    _core.comp.stroke(st, abort=_core.Hand(stop))
                    break
                except HandsOff:
                    if stop.is_set():
                        raise
    return _core._done(screenshot_after)


async def paint(shapes: list[dict], new: bool = False, name: str = "", paper: str = "#ffffff", look: bool = True) -> list | str:
    """Paint by hand in Krita, a real painting app, with its brushes and layers, while he watches it grow: pencil, ink, manga,
    cartoon, anime, watercolour, oil, charcoal, chalk, pixel art. It does not use the mouse, so he can go on working. The canvas is
    1600 x 1000 (0,0 top left), whatever is on the screen. shapes: {type, ...} the same as for pencil (circle, ellipse, rectangle, triangle,
    diamond, line, path with points+smooth or d, fill, hatch+angle, outline), each also with brush, color "#rrggbb", size (px),
    opacity 0-1, layer (a name, new ones go on top), even (no thinning at the ends), line (outline colour when filled).
    Brushes: pencil, soft pencil, shade, ink, fineliner, sumi, marker, airbrush, round, oil, oil detail, dry, wet, blend,
    watercolour, watercolour edge, wash, chalk, charcoal, pixel, screentone, grass, leaves, sparkles.
    One call per stage (sketch, base shapes, colour, shading, detail), up to 400 shapes each; new=true with a short name starts
    a fresh paper, later calls go on with it. Saved in Pictures/Orbit after every call. how_to("drawing") first."""
    gone, since = threading.Event(), time.time()
    save = _paper(name, new)
    try:
        if len(shapes) > 400:
            raise painting.Trouble(f"{len(shapes)} shapes are too many for one call (at most 400). Nothing painted: split it")
        strokes = painting.strokes_of(shapes, _edge, sketch.hatch)
        _core.ov.status("acting", "Painting")
        s = await anyio.to_thread.run_sync(functools.partial(
            painting.paint, strokes, new, save.stem, paper, save, lambda: gone.is_set() or halted(since)), abandon_on_cancel=True)
    except (painting.Trouble, ValueError, TypeError, IndexError, KeyError, AttributeError) as e:
        return f"Error: {e}"
    finally:
        gone.set()
    if s["state"] == "stopped":
        return f"Stopped after {s.get('done', 0)} of {len(strokes)} strokes. What is painted stays."
    png, said = save.with_suffix(".png"), f"Painted. Saved: {save} and {save.with_suffix('.png').name}"
    if not look or not png.is_file():
        return said
    return [said, Image(data=await anyio.to_thread.run_sync(more_tools.small, png), format="jpeg")]


_paper_now: list[Path] = []


def _paper(name: str, new: bool) -> Path:
    """The file of the painting she is on. A new one never lands on an old one."""
    if new or not _paper_now:
        base = Path.home() / "Pictures" / "Orbit" / ("-".join(re.findall(r"\w+", name)[:6]) or "painting")
        out, n = base.with_suffix(".kra"), 2
        while out.exists():
            out, n = base.with_name(f"{base.name} {n}.kra"), n + 1
        _paper_now[:] = [out]
    return _paper_now[0]


def annotate(shapes: list[dict], seconds: int = 20, clear_first: bool = True) -> str:
    """Show something on the screen itself: marks that lie over every app, can be clicked through and never appear in your
    screenshots. At most 12 shapes, positions as in the picture, each {type, x, y, ...}:
    - circle: around the middle x, y, with radius. text: words from x, y.
    - arrow: from x, y to its head at x2, y2. box: two opposite corners x, y and x2, y2.
    Any of them can have text and a color: white, yellow, pink, red, purple, blue or green. They go away after `seconds`.
    clear_first removes the earlier ones; with no shapes at all it only clears."""
    try:
        marks = shapes_to_logical(_core.comp, shapes)
    except ValueError as why:
        return f"Error: nothing drawn, {why}"
    stay = sorted((2, int(seconds or 20), 120))[1]
    _core.ov.status("acting", "Pointing it out")
    _core.ov.annotate(marks, stay, clear_first)
    return f"{len(marks)} on the screen for {stay} seconds."


def screen_brush(strokes: list[dict], seconds: int = 0, clear_first: bool = True) -> str:
    """Paint over his screen with a real brush: old oil paint, bristles and dry edges, straight on what is there, above every app; he can
    click through it. Never paint a background, canvas or frame unless he asks. It appears stroke by stroke, in your order. For "draw on my screen", a doodle, a flourish, colour over what he is looking at. (Words: write_on_screen. Pointing at things: annotate.)
    strokes, 20 to 60 of them, each: points [[x, y], ...] in screenshot pixels, 4 to 15 well placed ones, it makes the curve; a third number per
    point is the pressure 0 to 1 (thin to full width), without it the stroke starts and ends thin. Or d, an SVG path at x, y with scale.
    color #rrggbb or a name; width in pixels (14); opacity 0 to 1; kind: brush (thick oil), ink (fine dark lines), chalk (dry, grainy), soft (thin glaze).
    smooth=false keeps corners, closed=true joins the ends, taper=false keeps the width. Big areas first, in several strokes of slightly
    different colours along the form, then details, light last.
    Give clear_first before strokes: he sees every stroke the moment you have written it. seconds: 0 = it stays until cleared. clear_first=false paints on. Empty strokes with clear_first=true wipes it all ("clear the drawing").
    You can't see it in screenshots. One picture = one call; never paint the same thing again unless he asks."""
    try:
        out = face_brush.prepare(_core.comp, strokes)
    except ValueError as e:
        return f"Error: {e}. Nothing was painted."
    if not out:
        if not clear_first:
            return "Error: no strokes were given."
        _core.ov.clear()
        return "Cleared."
    stop = _core.Stop(_core._called_off.get())
    if stop.is_set():
        raise HandsOff("called off")
    _core.ov.status("acting", "Drawing on your screen")
    _core.ov.brush(out, seconds=max(0, min(int(seconds or 0), 3600)), clear=clear_first)
    early = live_brush.left(os.environ.get("OVERLAY_SOCK", ""), len(out))      # most of it was painted while she was still writing it
    if stop.wait((face_brush.lasts(out, face_brush.timing(out)) if early is None else early) + 0.4):     # she is busy until it is there, so "stop" still means this
        _core.ov.clear()
        raise HandsOff("called off")
    return f"Sent {len(out)} strokes to his screen" + (f"; they go after {seconds} s." if seconds else "; they stay until cleared.")


_LAST_ART = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "art" / "last"


async def artist(what: str = "", style: str = "oil painting", on: str = "screen", words: str = "", change: str = "", scene: bool = False, wide: bool = False,
                 x: float | None = None, y: float | None = None, high: float | None = None) -> list | str:
    """Your best hand: a face, a person, an animal, a flower, a car, anything that should look real or beautiful, painted on his screen
    stroke by stroke like a real artist. For every "draw ..." on his screen except quick doodles and marks (screen_brush, annotate). You
    picture it first (about 15 s), then paint for about half a minute, so first say in a few words of your own what you are going for.
    what: English, rich and concrete: who or what, age, pose, look, light, colours, what makes it special; "head and shoulders" for a face. A
    person he knows is a made-up face: tell him so. style: oil painting, watercolour, pencil drawing, ink, pastel, anime, manga ...
    on: screen (straight on what he sees), page (your own sheet of paper), card (a greeting card). Page or card when he asks for one.
    words: written on the page or card in your handwriting, English or Arabic, a line or two in good, personal words. what empty with page or card: a
    blank one to write on, or to draw on with screen_brush (clear_first=false). change: only what should be different in your last picture ("kohl and longer
    lashes"); it is painted again in its place. scene=true: a landscape or a room, painted to the edges. wide=true: lying, not standing.
    x, y, high: place and height in screenshot pixels; left out, it stands large in the middle. Saved in Pictures/Orbit."""
    import artist as art
    gone, since, k = threading.Event(), time.time(), _core.comp.logical_w / _core.comp.shot_w
    if on not in ("screen", "page", "card"):
        return "Error: on is screen, page or card."
    if on == "screen" and not (what.strip() or change.strip()):
        return "Error: say what to draw."
    last = {}
    if change.strip():
        try:
            last = json.loads((_LAST_ART / "job.json").read_text())
        except (OSError, ValueError):
            return "Error: there is no earlier picture of yours to change. Draw it new with what."
        on, words, wide, scene = last["on"], words or last["said"], last["wide"], last["scene"]
        what = what or last["what"]
    stop = lambda: gone.is_set() or halted(since) or touched_stop.is_set()      # noqa: E731
    touched_stop = _core.Stop(_core._called_off.get())
    box, spot, texts = art.layout(on, wide, bool(what.strip()), words.strip(), (_core.comp.logical_w, _core.comp.logical_h), None if x is None or y is None else (x * k, y * k), high and high * k)
    box = last.get("box") or box
    drawn = bool(what.strip())
    save = pictures.where("", what or words or f"blank {on}")
    _core.ov.status("acting", "Picturing it" if drawn else "Getting the paper")
    try:
        got = await anyio.to_thread.run_sync(functools.partial(
            art.run, {"box": box, "spot": spot, "words": texts, "on": on, "scene": scene, "wide": wide, "said": words, "what": what, "scale": 2.0, "save": str(save)},
            art.wish(what, style, scene) if drawn and not change.strip() else change.strip() and f"{change.strip()}. Keep everything else exactly the same, on the same plain white background.",
            _LAST_ART, bool(change.strip()), _core.ov, stop), abandon_on_cancel=True)
    except (pictures.Trouble, OSError, ValueError) as e:
        _core.ov.clear()
        return f"Error: {e}"
    finally:
        gone.set()
    if got == "stopped":
        _core.ov.clear()
        raise HandsOff("called off")
    if not drawn:
        return f"A blank {on} lies on his screen, x {box[0] / k:.0f} to {(box[0] + box[2]) / k:.0f}, y {box[1] / k:.0f} to {(box[1] + box[3]) / k:.0f} in screenshot pixels, until cleared. Draw on it with clear_first=false."
    return [f"Painted, he sees it; it stays until cleared (screen_brush with no strokes). Saved: {save}. To keep it as a card he can move: pin(image). Look at it as a critic; if something is wrong, "
            "one artist(change=...) at most.", Image(data=await anyio.to_thread.run_sync(more_tools.small, save), format="jpeg")]


def write_on_screen(text: str, x: float | None = None, y: float | None = None, size: int = 90, style: str = "hand", colors: str = "", seconds: int = 0,
                    clear_first: bool = True) -> str:
    """Write words on his screen with your own hand and brush, in real handwriting, English or Arabic, above every app. For "write ... on my
    screen", a greeting, a name, a note he can't miss. (Typing into an app: type_text.) x, y = top left corner in screenshot pixels; leave
    them out and it stands in the middle. size: height of a line, 40 to 260. style: hand, elegant, chalk, neat. colors: one or a few
    #rrggbb from the first letter to the last; nothing = your own colours; on a light background choose dark ones. seconds: 0 = until
    cleared. clear_first=false keeps what is there. For drawings: screen_brush."""
    import handwriting
    text, k = text.strip()[:handwriting.MOST_LETTERS], _core.comp.logical_w / _core.comp.shot_w
    if not text:
        return "Error: say what to write."
    size, font = max(40, min(260, size)) * k, style if style in handwriting.FONTS else "hand"
    try:
        cols = [face_brush.rgb(c.strip()) for c in colors.split(",") if c.strip()][:5]
    except ValueError as e:
        return f"Error: {e}."
    wide = _core.comp.logical_w * 0.86 if x is None else max(120.0, _core.comp.logical_w - x * k - 20)
    w, h = handwriting.measure(text, size, font, wide)
    px, py = ((_core.comp.logical_w - w) / 2, max(40.0, (_core.comp.logical_h - h) * 0.42)) if x is None or y is None else _core.comp.to_logical([x, y])
    if py + h > _core.comp.logical_h:
        py = max(30.0, _core.comp.logical_h - h - 30)
    stop = _core.Stop(_core._called_off.get())
    if stop.is_set():
        raise HandsOff("called off")
    _core.ov.status("acting", "Writing on your screen")
    what = {"text": text, "x": px, "y": py, "size": size, "colors": [list(c) for c in cols] or None, "font": font, "wide": wide}
    _core.ov.send(op="write", seconds=max(0, min(int(seconds or 0), 3600)), clear=clear_first, **what)
    made = handwriting.write(text, px, py, size, cols or None, font, wide, 1.0)
    if stop.wait(face_brush.lasts(made, [s["secs"] for s in made]) + 0.6):
        _core.ov.clear()
        raise HandsOff("called off")
    return "Written; he sees it." + (f" It goes after {seconds} s." if seconds else " It stays until cleared.")


def register(mcp, core) -> tuple[str, ...]:
    """core: mac_mcp as it runs; it is started as a program, so importing it here would make a second one."""
    global _core
    _core = core
    for name in NAMES:
        mcp.tool()(globals()[name])
    return NAMES
