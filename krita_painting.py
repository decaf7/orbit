"""Painting in Krita with its own brushes: her strokes go to the small add-on (krita_addon), which paints them in the open window."""
from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Callable

from options import WORKDIR

BOX = WORKDIR / "krita"
APP = Path("/Applications/Krita.app")
HERE = Path(__file__).resolve().parent / "krita_addon"
PLUGINS = Path.home() / "Library/Application Support/krita/pykrita"
RC = Path.home() / "Library/Preferences/kritarc"
W, H = 1600, 1000
MOST = 6000        # strokes in one call
BRUSHES = {"pencil": "c)_Pencil-2", "soft pencil": "c)_Pencil-4_Soft", "shade": "c)_Pencil-6_Quick_Shade", "ink": "d)_Ink-3_Gpen",
           "fineliner": "d)_Ink-2_Fineliner", "sumi": "d)_Ink-8_Sumi-e", "marker": "e)_Marker_Chisel_Smooth", "airbrush": "b)_Airbrush_Soft",
           "round": "b)_Basic-5_Size_Opacity", "oil": "f)_Bristles-2_Flat_Rough", "oil detail": "f)_Bristles-1_Details", "dry": "g)_Dry_Brushing",
           "wet": "i)_Wet_Paint", "blend": "k)_Blender_Blur", "watercolour": "j)_Watercolor_Texture", "watercolour edge": "j)_Watercolor_Fringe",
           "wash": "j)_Waterpaint_Soft_Edges", "chalk": "h)_Chalk_Grainy", "charcoal": "h)_Charcoal_Pencil_Medium", "pixel": "u)_Pixel_Art",
           "screentone": "y)_Screentones_Regular", "grass": "z)_Stamp_Grass", "leaves": "z)_Stamp_Leaves", "sparkles": "z)_Stamp_Sparkles"}


class Trouble(Exception):
    pass


def _read(name: str) -> dict:
    try:
        return json.loads((BOX / name).read_text())
    except (OSError, ValueError):
        return {}


def running() -> bool:
    return subprocess.run(["/usr/bin/pgrep", "-x", "krita"], capture_output=True).returncode == 0


def alive() -> bool:
    a = _read("alive.json")
    return bool(a.get("window")) and time.time() - a.get("t", 0) < 4 and running()      # the file outlives a closed Krita


def set_up() -> None:
    """Puts the add-on where Krita looks for it and switches it on. The user's other Krita settings stay as they are."""
    for src in HERE.rglob("*"):
        if src.is_file() and src.suffix in (".py", ".desktop"):
            to = PLUGINS / src.relative_to(HERE)
            if not to.exists() or to.read_bytes() != src.read_bytes():
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(src.read_bytes())
    text = RC.read_text() if RC.exists() else ""
    if "enable_orbit_painter=true" not in text:
        line = "enable_orbit_painter=true\n"
        text = text.replace("[python]\n", "[python]\n" + line, 1) if "[python]\n" in text else text + ("\n" if text else "") + "[python]\n" + line
        RC.write_text(text)


def ready(stop: Callable[[], bool], wait: float = 60.0) -> None:
    if alive():
        return
    if not APP.exists():
        raise Trouble("Krita is not installed")
    # Krita writes its settings when it closes, so they are only touched while it is shut
    if not running():
        set_up()
        subprocess.run(["/usr/bin/open", "-a", str(APP), "--args", "--nosplash"], check=False)
    end = time.monotonic() + wait
    while not alive():
        if stop():
            raise Trouble("stopped")
        if time.monotonic() > end:
            raise Trouble("Krita is open but does not answer. A window in Krita may be waiting for him; otherwise it needs to be closed and opened once")
        time.sleep(0.2)


def strokes_of(shapes: list[dict], lines: Callable[[dict], list], hatch: Callable) -> list[dict]:
    """Shapes as the pencil knows them, with colour, brush, size and layer -> strokes for the add-on."""
    out = []
    for i, s in enumerate(shapes):
        brush = str(s.get("brush", "round")).lower().replace("watercolor", "watercolour")
        if brush not in BRUSHES:
            raise Trouble(f"no brush {brush!r}; there are: {', '.join(BRUSHES)}")
        look = {"brush": BRUSHES[brush], "color": str(s.get("color", "#222222")), "size": min(max(float(s.get("size", 8)), 1), 600),
                "opacity": min(max(float(s.get("opacity", 1)), 0.02), 1), "layer": str(s.get("layer", "drawing"))[:40], "even": bool(s.get("even"))}
        try:
            edges = [e for e in lines(s) if len(e) >= 2]
        except (ValueError, TypeError, IndexError) as e:
            raise Trouble(f"shape {i + 1}: {e}. Nothing painted") from None
        shut = [e for e in edges if len(e) >= 3]
        if s.get("fill"):
            out += [{**look, "points": e, "fill": True} for e in shut]
        elif s.get("hatch"):
            out += [{**look, "points": h} for e in shut for h in hatch(e, min(max(float(s["hatch"]), 2), 200), float(s.get("angle", 45)))]
        if s.get("outline", not s.get("fill") and not s.get("hatch")):
            out += [{**look, "color": str(s.get("line", look["color"])), "points": e} for e in edges]
    if not out:
        raise Trouble("nothing to paint")
    if len(out) > MOST:
        raise Trouble(f"{len(out)} strokes are too many for one call (at most {MOST}). Nothing painted: split it")
    return out


def paint(strokes: list[dict], new: bool, name: str, paper: str, save: Path, stop: Callable[[], bool], limit: float = 240.0) -> dict:
    ready(stop)
    BOX.mkdir(mode=0o700, parents=True, exist_ok=True)
    me = uuid.uuid4().hex[:8]
    save.parent.mkdir(parents=True, exist_ok=True)
    job = {"id": me, "since": time.time(), "new": new, "name": name, "paper": paper, "w": W, "h": H, "save": str(save), "list": True, "strokes": strokes}
    fresh = BOX / "job.json.new"
    fresh.write_text(json.dumps(job))
    os.replace(fresh, BOX / "job.json")
    end = time.monotonic() + limit
    try:
        while True:
            s = _read("state.json")
            if s.get("id") == me and s.get("state") in ("done", "stopped", "error"):
                break
            if stop() or time.monotonic() > end:
                (BOX / "halt").touch()
                s = {"state": "stopped" if stop() else "error", "why": "it took too long", "done": s.get("done", 0) if s.get("id") == me else 0}
                break
            if not alive() and not running():
                raise Trouble("Krita was closed")
            time.sleep(0.1)
    finally:
        (BOX / "job.json").unlink(missing_ok=True)
    if s["state"] == "error":
        raise Trouble(s.get("why") or "Krita could not do it")
    return s
