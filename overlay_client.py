"""The way to her face. The face is a program of its own (overlay.py), and nothing here ever waits for it or fails
because of it: with no face on the screen the words simply go nowhere.

Overlay(enabled)      starts that program and speaks to it through its standard input.
Overlay.connect(path) speaks to one that is already there, through its socket (the tools in mac_mcp.py do).
Face(overlay)         what the conversation core uses: facts and words, no drawing.

Messages to the overlay, one JSON object per line, "op" says which. Unknown ones are ignored.
  state     what, on            one fact, several can be on: hearing, thinking, working, speaking, paused,
                                in_call, problem (clears itself). The face picks the look and eases to it.
  heard     text, final         his words so far, the whole sentence each time. "" + final = not for her: fades
  said      text, first, last, secs, words
                                a piece of her reply as its sound starts. first = a new reply. secs = how long
                                it sounds: its words appear in step with her. words = start time of every
                                word, if known. secs 0 = all at once. No secs = her usual pace
  said_time secs                the piece that sounds now lasts this long after all
  cut                           he spoke over her: the words she did not get to never appear
  level     v 0..1, who         loudness, ~20/s. who = "me" (Dev, default on stdin) or "her" (default on the socket)
  speaking  on                  her voice is playing (same as state speaking)
  gesture   kind or kinds       nod shake bounce hop droop wiggle spin laugh
  jobs      jobs                [{id, title, state: running|done|failed|cancelled, note}]; [] = none
  need      card: {mode "one" or "list", items: [...]} from needs.py, or null      -> {"ev":"need_fix","key"} {"ev":"need_close"}
  enroll    step, line, progress 0..1, level 0..1, head (how to say it)
                                step = number of the line, "done" or "close". Send again for every level (~20/s)
  note      key, text, kind, secs
                                a written note beside her: what is wrong (kind problem), solved (good) or worth knowing
                                (info). Same key = replaced, no text = gone, secs 0 = stays until then
  config    any of: silent, listening, effort, voice, own_screen, and, only if main supports them,
            learn_voice (bool), login_item or open_at_login (bool), speed (careful|balanced|fast), model (opus|sonnet).
            The last ones show their menu entry once they have been sent.
  bar       open (optional)     the typing bar: toggle, or open / close
  status    state, text         the old wiring: listening transcribing thinking acting done stopped error idle
  end / clear / quit            work is over / remove the drawings / leave
  click, point  x, y            where she works; she flies there. click adds a ripple
  brush     strokes, seconds, clear       real brush strokes (see face_brush.prepare); 0 seconds = until cleared
  annotate  shapes, seconds, clear       circle, arrow, box, text (see shapes_to_logical)
  numbers   items, seconds      a small number at each {n, x, y}; no items = gone
  style, caption_pos, desk      looks, place and own screen, as her tools send them

Events from the overlay (Overlay.on_event):
  {"ev":"command","text"}  typed         {"ev":"mic"}  talk button       {"ev":"stop"}  {"ev":"quit"}
  {"ev":"toggle","key","value"}          key: silent, listening, effort, own_screen, text (already done by
                                         the overlay, only for your information), open_at_login
  {"ev":"job_open","id"} {"ev":"job_cancel","id"}     {"ev":"learn_voice"} {"ev":"enroll_cancel"}
  {"ev":"login_item","on"}               only if config sent login_item
  {"ev":"speed","value"}                 careful | balanced | fast
  {"ev":"model","value"}                 opus | sonnet
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path


def _message(op: str, *needed: str, **usual):
    """A method that sends one kind of message: `needed` fields must be given, `usual` ones have a value of their own."""
    fields = (*needed, *usual)

    def say(self, *given, **named) -> None:
        if len(given) > len(fields):
            raise TypeError(f"{op} takes {len(fields)} fields, got {len(given)}")
        in_order = dict(zip(fields, given))
        if wrong := (set(named) - set(fields)) | (set(named) & set(in_order)):
            raise TypeError(f"{op}: {', '.join(sorted(wrong))} is unknown or given twice")
        if missing := set(needed) - set(in_order) - set(named):
            raise TypeError(f"{op} needs {', '.join(sorted(missing))}")
        self.send(op=op, **{**usual, **in_order, **named})
    return say


class Overlay:
    _tried = -1e9                            # when a tool last knocked at the door of a new face

    def __init__(self, enabled: bool = True, quiet: bool = False) -> None:
        self.on_event = lambda ev: None      # what he clicks and types in her bar and menu
        self.sock_path = str(Path(tempfile.gettempdir()) / f"orbit-face-{os.getpid()}.sock")
        self._turn = threading.Lock()        # one message at a time, whole
        self._write = None                   # hands one line to the face; None: there is no face
        self.on_back = lambda: None          # she has a new face, which knows nothing yet: tell it how things are
        self._path, self._quiet, self._ending, self._falls = "", quiet, False, []
        if enabled:
            self._open(quiet)

    def _open(self, quiet: bool) -> None:
        env = dict(os.environ, OVERLAY_SOCK=self.sock_path)
        if quiet:
            env["OVERLAY_QUIET"] = "1"
        try:
            face = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve().with_name("overlay.py"))],
                                    env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        except OSError as why:
            print(f"[her face can't be shown: {why}]")
            return

        def write(line: bytes) -> None:
            face.stdin.write(line)
            face.stdin.flush()
        self._write = write
        threading.Thread(target=self._listen, args=(face.stdout, write), name="face-events", daemon=True).start()

    def _fell(self, write) -> None:
        """The face is gone and nobody asked it to go: with it went the orb, the menu and the way to quit. A new one, unless it keeps falling."""
        if self._ending or self._write not in (None, write):
            return
        self._write, now = None, time.monotonic()
        self._falls = [t for t in self._falls if now - t < 300] + [now]
        if len(self._falls) > 4:
            return print("[her face fell five times in five minutes: she goes on without it]")
        time.sleep(0.5 * 2 ** (len(self._falls) - 1))
        if self._ending:
            return
        print("[her face was gone: here is a new one]")
        self._open(self._quiet)
        self.on_back()

    def _listen(self, lines, write=None) -> None:
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue                     # something printed, not an event
            try:
                self.on_event(ev)
            except Exception as why:         # one event went wrong; the next ones still count
                print(f"[face event {ev!r:.80} failed: {why}]")
        if write is not None:
            self._fell(write)

    @classmethod
    def connect(cls, path: str | None) -> "Overlay":
        link = cls(enabled=False)
        if path:
            line = socket.socket(socket.AF_UNIX)
            try:
                line.connect(path)
                link._write, link._path = line.sendall, path
            except OSError:
                line.close()
        return link

    def send(self, **msg) -> None:
        data = (json.dumps(msg) + "\n").encode()
        self._ending = self._ending or msg.get("op") == "quit"
        with self._turn:
            if self._write is None and self._path and time.monotonic() - self._tried > 2.0:      # her tools: the face may be a new one by now
                self._tried = time.monotonic()
                self._write = Overlay.connect(self._path)._write
            if self._write is None:
                return
            try:
                self._write(data)
            except (OSError, ValueError):    # it has gone: from now on there is no face
                self._write = None

    # ---- one method per message; the list at the top says what each means ----
    def status(self, state: str, text: str | None = None) -> None:
        said = {} if text is None or state == "acting" else {"text": text}   # her work isn't narrated: the orb shows she's busy
        self.send(op="status", state=state, **said)

    click = _message("click", "x", "y")
    point = _message("point", "x", "y")
    annotate = _message("annotate", "shapes", seconds=20, clear=True)
    brush = _message("brush", "strokes", seconds=0, clear=True)
    clear, end, close = _message("clear"), _message("end"), _message("quit")

    def config(self, **cfg) -> None:
        self.send(op="config", **cfg)

    def heard(self, text: str, final: bool = False) -> None:
        self.send(op="heard", text=text, final=final)

    def said(self, text: str, first: bool = False, last: bool = False, secs: float | None = None,
             words: list[float] | None = None) -> None:
        self.send(op="said", text=text, first=first, last=last, secs=secs, words=words)

    def said_time(self, secs: float) -> None:
        self.send(op="said_time", secs=secs)

    def cut(self) -> None:
        self.send(op="cut")

    def state(self, what: str, on: bool) -> None:
        self.send(op="state", what=what, on=bool(on))

    def level(self, v: float, who: str = "me") -> None:
        self.send(op="level", v=round(float(v), 3), who=who)

    def speaking(self, on: bool) -> None:
        self.send(op="speaking", on=bool(on))

    def gesture(self, *kinds: str) -> None:
        self.send(op="gesture", kinds=list(kinds))

    def jobs(self, jobs: list[dict]) -> None:
        self.send(op="jobs", jobs=[{k: j.get(k) for k in ("id", "title", "state", "note")} for j in jobs])

    def enroll(self, step: int | str, line: str = "", progress: float = 0.0, level: float = 0.0, head: str = "") -> None:
        self.send(op="enroll", step=step, line=line, progress=progress, level=level, head=head)

    def need(self, card: dict | None) -> None:
        """What she needs to be connected (needs.py), or None: put it away."""
        self.send(op="need", card=card)

    def bar(self, open: bool | None = None) -> None:
        self.send(op="bar", **({} if open is None else {"open": open}))


class Face:
    """Her face for the conversation core. Facts may flip as fast as they like: the overlay eases."""

    STATES = ("hearing", "thinking", "working", "speaking", "paused", "film", "in_call", "problem", "night")

    def __init__(self, overlay: Overlay) -> None:
        self.overlay = overlay
        self._on: dict[str, bool] = {}

    def level(self, v: float) -> None:
        self.overlay.level(v)

    def state(self, what: str, on: bool) -> None:
        if what not in self.STATES or (what != "problem" and self._on.get(what, False) == bool(on)):
            return
        self._on[what] = bool(on)
        self.overlay.state(what, on)

    def heard(self, text: str, final: bool) -> None:
        self.overlay.heard(text, final)

    def said(self, text: str, first: bool, secs: float = 0.0, words: list[float] | None = None) -> None:
        self.overlay.said(text, first, secs=secs, words=words)

    def said_time(self, secs: float) -> None:
        self.overlay.said_time(secs)

    def cut(self) -> None:
        self.overlay.cut()

    def gesture(self, kind: str) -> None:
        self.overlay.gesture(kind)

    def sound(self, name: str) -> None:
        self.overlay.send(op="sound", name=name)

    def note(self, key: str, text: str, kind: str = "problem", secs: float = 0.0) -> None:
        self.overlay.send(op="note", key=key, text=text, kind=kind, secs=secs)

    def jobs(self, jobs: list[dict]) -> None:
        self.overlay.jobs(jobs)

    def team(self, on: bool, close: bool = False) -> None:
        self.overlay.send(op="team", on=on, close=close)

    def talk(self, who: str, text: str = "", over: bool = False, doing: str = "") -> None:
        self.overlay.send(op="talk", who=who, text=text[:600], over=over, doing=doing)

    def panel(self, key: str, title: str, rows: list[dict], secs: float = 0.0) -> None:
        self.overlay.send(op="panel", key=key, title=title, rows=rows, secs=secs)


NEEDS = {"circle": ("x", "y"), "text": ("x", "y"), "arrow": ("x", "y", "x2", "y2"), "box": ("x", "y", "x2", "y2")}


def shapes_to_logical(comp, shapes) -> list[dict]:
    """Drawings named in picture positions, ready for the overlay in screen points. The first twelve count.
    A ValueError says in words what is wrong, so that the mind can put it right."""
    if not isinstance(shapes, list):
        raise ValueError("give the shapes as a list")
    return [_placed(comp, s) for s in shapes[:12]]


def _placed(comp, shape) -> dict:
    kind = shape.get("type") if isinstance(shape, dict) else None
    if kind not in NEEDS:
        raise ValueError(f"{shape!r:.120} is not a circle, arrow, box or text")
    if missing := [k for k in NEEDS[kind] if k not in shape]:
        raise ValueError(f"this {kind} has no {' and no '.join(missing)}")
    try:
        ready = {"type": kind, "color": shape.get("color", "yellow"), "text": str(shape.get("text", ""))[:80]}
        ready["x"], ready["y"] = comp.to_logical((shape["x"], shape["y"]))
        if "x2" in NEEDS[kind]:
            ready["x2"], ready["y2"] = comp.to_logical((shape["x2"], shape["y2"]))
        if kind == "circle":
            radius = min(max(float(shape.get("radius", 30)), 8.0), 400.0)
            ready["r"] = radius * comp.logical_w / comp.shot_w
    except Exception as why:
        raise ValueError(f"this {kind} can't be placed: {why}") from None
    return ready
