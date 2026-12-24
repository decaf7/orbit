"""Her brush touches the screen while she is still thinking of the next stroke.

Claude writes a drawing stroke by stroke, but the tool only runs once all of it is written: before, one looked at an empty
screen for 12 to 14 seconds. Here every finished stroke goes to the overlay at once. The tool call that follows carries the same strokes
again; the overlay knows them and adds only what is missing (face_brush.Brushwork.add)."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

TOOL = "mcp__mac__screen_brush"
CLEAR = re.compile(r'"clear_first"\s*:\s*(true|false)')
START = re.compile(r'"strokes"\s*:\s*\[')
SKIP = re.compile(r"[\s,]*")


def note_path(sock: str) -> Path | None:
    return Path(sock + ".brush") if sock else None


def left(sock: str, n: int) -> float | None:
    """For the tool: how long the strokes already on their way still need, or None when they did not come this way."""
    try:
        d = json.loads(note_path(sock).read_text())
        return max(0.0, d["ends"] - time.time()) if d["n"] == n and time.time() - d["t"] < 15 else None
    except (AttributeError, OSError, ValueError, KeyError, TypeError):
        return None


class LiveBrush:
    def __init__(self, overlay, comp) -> None:
        self.overlay, self.comp, self.on = overlay, comp, False

    def start(self, tool: str) -> None:
        self.on = tool == TOOL
        self.buf, self.at, self.n, self.ends, self.last = "", None, 0, 0.0, None

    def feed(self, piece: str) -> None:
        if not self.on:
            return
        self.buf += piece
        if self.at is None:
            if not (m := START.search(self.buf)):
                return
            self.at = m.end()
        if "}" not in piece:
            return
        try:
            while True:
                i = SKIP.match(self.buf, self.at).end()
                if self.buf[i:i + 1] != "{":
                    return
                try:
                    stroke, self.at = json.JSONDecoder().raw_decode(self.buf, i)
                except ValueError:
                    return                              # not written to its end yet
                self._paint(stroke)
        except Exception as e:  # noqa: BLE001 - the tool call itself still paints it, or says what is wrong
            print(f"[live brush: {type(e).__name__}: {e}]")
            self.on = False

    def _paint(self, stroke: dict) -> None:
        import face_brush as B
        out = B.prepare(self.comp, [stroke])
        if self.n + len(out) > B.MOST:
            self.on = False
            return
        clear = CLEAR.search(self.buf)
        if not self.n:
            self.overlay.status("acting", "Drawing on your screen")
        self.overlay.send(op="brush", strokes=out, live="more" if self.n else "first", seconds=0,
                          clear=clear.group(1) == "true" if clear else None)
        now = time.time()
        for s, secs in ((s, B.timing([s])[0]) for s in out):
            self.ends = max(self.ends + (B.rest(self.last, s["pts"][0]) if self.last else 0), now) + secs
            self.last = s["pts"][-1]
        self.n += len(out)

    def stop(self) -> None:
        """All of it is written; the tool runs next."""
        if self.on and self.n and (p := note_path(getattr(self.overlay, "sock_path", ""))):
            try:
                p.write_text(json.dumps({"n": self.n, "ends": self.ends, "t": time.time()}))
            except OSError:
                pass
        self.on = False

    def drop(self) -> None:
        """He stopped her: no further stroke. What is painted stays."""
        if getattr(self, "n", 0):
            self.overlay.send(op="brush", strokes=[], live="drop")
        self.on, self.n = False, 0
