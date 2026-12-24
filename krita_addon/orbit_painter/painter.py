"""Paints what Orbit left in her folder, a few touches at a time, so it grows while one watches. It only reads lists of
strokes: nothing in them is ever run as a program."""
import json
import math
import os
import time

from krita import Extension, Krita, ManagedColor
try:
    from PyQt5.QtCore import QPoint, QPointF, QTimer
    from PyQt5.QtGui import QColor
except ImportError:
    from PyQt6.QtCore import QPoint, QPointF, QTimer
    from PyQt6.QtGui import QColor

HOME = os.path.join(os.environ.get("ORBIT_HOME") or os.path.expanduser("~/.orbit"), "krita")
HALT = os.path.join(os.path.dirname(HOME), "halt")
TICK, AT_ONCE = 16, 0.010        # milliseconds between two moments of painting, and the seconds one may take


def write(name, what):
    path = os.path.join(HOME, name)
    with open(path + ".new", "w") as f:
        json.dump(what, f)
    os.replace(path + ".new", path)


def plain(name):
    """Brush names are written with spaces in one place and with _ in the other."""
    return "".join(c for c in name.lower().replace(".kpp", "") if c.isalnum())


class Painter(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.job, self.doc, self.steps, self.done, self.total, self.beat = None, None, None, 0, 0, 0.0

    def setup(self):
        os.makedirs(HOME, mode=0o700, exist_ok=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)

    def createActions(self, window):
        pass

    # ---- one moment ----
    def tick(self):
        try:
            now = time.time()
            if now - self.beat > 1.0:
                self.beat = now
                write("alive.json", {"t": now, "window": bool(Krita.instance().activeWindow())})
            if self.job is None:
                self.look()
            elif self.halted():
                self.finish("stopped")
            else:
                self.paint()
        except Exception as e:
            self.finish("error", "%s: %s" % (type(e).__name__, e))

    def halted(self):
        for path in (HALT, os.path.join(HOME, "halt")):     # his "stop", or her tool gave up waiting
            try:
                if os.stat(path).st_mtime > self.job["since"]:
                    return True
            except OSError:
                pass
        return False

    def look(self):
        path = os.path.join(HOME, "job.json")
        if not os.path.exists(path) or not Krita.instance().activeWindow():
            return
        with open(path) as f:
            job = json.load(f)
        os.remove(path)
        self.job, self.done = job, 0
        if self.halted():
            return self.finish("stopped")
        self.open(job)
        self.total = len(job["strokes"])
        self.steps = self.touches(job["strokes"])
        self.timer.setInterval(TICK)

    def finish(self, state, why=""):
        job, self.job, self.steps = self.job or {}, None, None
        self.timer.setInterval(250)
        saved = ""
        if self.doc and job.get("save"):
            self.doc.refreshProjection()
            self.doc.waitForDone()
            self.doc.setBatchmode(True)
            saved = job["save"] if self.doc.saveAs(job["save"]) else ""
            self.doc.exportImage(job["save"].rsplit(".", 1)[0] + ".png", __import__("krita").InfoObject())
            self.doc.setBatchmode(False)
        write("state.json", {"id": job.get("id", ""), "state": state, "why": why, "done": self.done, "of": self.total, "saved": saved})

    # ---- paper, layers, brushes ----
    def open(self, job):
        k = Krita.instance()
        if job.get("new") or self.doc is None or self.doc not in k.documents():
            self.doc = k.createDocument(job["w"], job["h"], job.get("name", "Orbit"), "RGBA", "U8", "", 120.0)
            k.activeWindow().addView(self.doc)
            base = self.doc.rootNode().childNodes()[0]
            base.setName("paper")
            self.fill(base, job.get("paper", "#ffffff"))
        k.setActiveDocument(self.doc)
        self.presets = {plain(name): r for name, r in k.resources("preset").items()}
        if job.get("list"):
            write("brushes.json", sorted(k.resources("preset")))

    def fill(self, node, colour):
        c = QColor(colour)
        node.setPixelData(bytes([c.blue(), c.green(), c.red(), 255]) * (self.doc.width() * self.doc.height()), 0, 0, self.doc.width(), self.doc.height())

    def layer(self, name):
        for n in self.doc.rootNode().childNodes():
            if n.name() == name:
                return n
        n = self.doc.createNode(name, "paintlayer")
        self.doc.rootNode().addChildNode(n, None)
        return n

    def brush(self, view, s):
        want = plain(s.get("brush", ""))
        if want not in self.presets:
            raise ValueError("Krita has no brush called %s" % s.get("brush"))
        view.setCurrentBrushPreset(self.presets[want])
        view.setBrushSize(float(s.get("size", 8)))
        view.setPaintingOpacity(float(s.get("opacity", 1)))
        view.setForeGroundColor(ManagedColor.fromQColor(QColor(s.get("color", "#222222")), view.canvas()))

    # ---- painting ----
    def paint(self):
        end = time.monotonic() + AT_ONCE
        while time.monotonic() < end:
            if next(self.steps, None) is None:
                self.doc.refreshProjection()
                return self.finish("done")
        self.doc.refreshProjection()
        write("state.json", {"id": self.job["id"], "state": "painting", "done": self.done, "of": self.total})

    def touches(self, strokes):
        view, last = Krita.instance().activeWindow().activeView(), None
        speed = float(self.job.get("speed", 1400)) * TICK / 1000.0       # pixels of line in one moment
        for s in strokes:
            node, pts = self.layer(s.get("layer", "drawing")), [QPointF(*p) for p in s["points"]]
            look = (s.get("brush"), s.get("size"), s.get("opacity"), s.get("color"))
            if look != last:
                self.brush(view, s)
                last = look
            if s.get("fill"):
                node.paintPolygon(pts, "None", "ForegroundColor")
                yield True
            else:
                n, gone = max(len(pts) - 1, 1), 0.0
                for i, (a, b) in enumerate(zip(pts, pts[1:])):
                    node.paintLine(self.dot(a), self.dot(b), self.press(i / n, s), self.press((i + 1) / n, s))
                    gone += math.hypot(b.x() - a.x(), b.y() - a.y())
                    if gone >= speed:
                        gone = 0.0
                        self.doc.refreshProjection()
                        yield True
            self.done += 1
            yield True

    def dot(self, p):
        return QPoint(int(round(p.x())), int(round(p.y())))     # Krita 5 takes whole pixels here

    def press(self, t, s):
        """A hand lands lightly, leans in and lifts again."""
        full = float(s.get("pressure", 0.8))
        return full if s.get("even") else full * (0.25 + 0.75 * math.sin(math.pi * min(max(t, 0.0), 1.0)) ** 0.6)


Krita.instance().addExtension(Painter(Krita.instance()))
