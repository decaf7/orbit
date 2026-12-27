"""What the user plays and watches, so that Orbit gets to know their taste. One entry per song or video and day, in a file that stays on this Mac.
Private windows give no title and are never kept. It can be switched off or wiped by asking her."""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import threading
import time
from pathlib import Path

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "memory"
EVERY, ENOUGH = 20.0, 40.0          # seconds between two looks; less than ENOUGH of something was only passing by
KEEP = 400                          # days
MUSIC = ("spotify", "music", "anghami", "soundcloud", "deezer")
HIDDEN = ("a site is playing media", "يعرض أحد المواقع", "private", "incognito")


def kind(app: str, album: str) -> str:
    return "song" if album or any(m in app.lower() for m in MUSIC) else "video"


class Tastes:
    def __init__(self, folder: Path | str = HOME, now=time.time) -> None:
        self.file, self.off, self.now = Path(folder) / "played.json", Path(folder) / "played.off", now
        self.lock = threading.Lock()
        self.seen: dict = {}                             # what is on now -> seconds so far
        self.told: dict = {}                             # and how many of them are already in the file

    def _read(self) -> list[dict]:
        try:
            rows = json.loads(self.file.read_text())
            return rows if isinstance(rows, list) else []
        except (OSError, ValueError):
            return []

    def _write(self, rows: list[dict]) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
        os.chmod(new, 0o600)
        os.replace(new, self.file)

    def look(self, p: dict | None, secs: float = EVERY) -> None:
        """p is what plays now; it counts as `secs` more of it."""
        if self.off.exists() or not p or str(p.get("playing")).lower() != "true" or not p.get("title", "").strip():
            return
        title, by, app = " ".join(p["title"].split())[:140], " ".join(p.get("artist", "").split())[:80], p.get("app", "")
        if any(h in title.lower() for h in HIDDEN):
            return
        day = dt.date.fromtimestamp(self.now()).isoformat()
        key = (day, title, by)
        self.seen = {key: self.seen.get(key, 0.0) + secs}
        if self.seen[key] < ENOUGH:
            return
        with self.lock:
            rows = self._read()
            row = next((r for r in reversed(rows) if (r["day"], r["title"], r["by"]) == key), None)
            if row is None:
                row = {"day": day, "title": title, "by": by, "app": app, "kind": kind(app, p.get("album", "")), "secs": 0}
                rows.append(row)
                oldest = (dt.date.fromtimestamp(self.now()) - dt.timedelta(KEEP)).isoformat()
                rows = [r for r in rows if r["day"] >= oldest]
            row["secs"] += round(self.seen[key]) - self.told.get(key, 0)
            self.told = {key: round(self.seen[key])}
            self._write(rows)

    def rows(self, days: float = 30, what: str = "") -> list[dict]:
        since = (dt.date.fromtimestamp(self.now()) - dt.timedelta(days)).isoformat()
        return [r for r in self._read() if r["day"] >= since and (not what or r["kind"] == what)]

    def tell(self, days: float = 30, what: str = "", most: int = 12) -> str:
        """The favourites of this time: artists first, then single songs and videos."""
        rows = self.rows(days, what)
        if not rows:
            return "Nothing kept" + (" (he switched this off)." if self.off.exists() else " for that time.")
        out = []
        for k, name in (("song", "Music"), ("video", "Videos")):
            mine = [r for r in rows if r["kind"] == k]
            if not mine:
                continue
            by, one, n = collections.Counter(), collections.Counter(), collections.Counter()
            for r in mine:
                by[r["by"] or "?"] += r["secs"]
                one[(r["title"], r["by"])] += r["secs"]
                n[(r["title"], r["by"])] += 1
            line = lambda s: f"{s / 3600:.1f} h" if s >= 5400 else f"{max(1, round(s / 60))} min"
            out.append(f"{name}, {line(sum(by.values()))} in all. Most: " + ", ".join(f"{b} ({line(s)})" for b, s in by.most_common(6) if b != "?"))
            out += [f"- {t}{' by ' + b if b else ''}: {line(s)}" + (f", on {n[(t, b)]} days" if n[(t, b)] > 1 else "") for (t, b), s in one.most_common(most)]
        last = rows[-1]
        out.append(f"Last: {last['title']}{' by ' + last['by'] if last['by'] else ''}, {last['day']}.")
        return "\n".join(out)

    def short(self) -> str:
        """One line for the start of a session, "" while there is too little to call it a taste."""
        by = collections.Counter()
        rows = self.rows(21)
        for r in rows:
            by[r["by"]] += r["secs"]
        by.pop("", None)
        top = [b for b, s in by.most_common(4) if s > 1200]
        return f"Lately he plays or watches a lot of: {', '.join(top)}. (More: the taste tool. Don't recite it; let it shape what you suggest.)" if len(rows) >= 5 and top else ""

    def forget(self, words: str = "") -> int:
        with self.lock:
            rows, w = self._read(), words.lower().strip()
            stay = [r for r in rows if w and w not in f"{r['title']} {r['by']}".lower()]
            self._write(stay)
            return len(rows) - len(stay)

    def switch(self, on: bool) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.off.unlink(missing_ok=True) if on else self.off.touch()
