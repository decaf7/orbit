"""What Orbit promised to say at a certain time, kept in a file until she has said it.

A promise is {id, due, text, soon, lead, every}. `lead` seconds before the time she says `soon`, at the time `text`. It leaves the file only
after it was said, so a crash, a restart or a sleeping Mac can delay a promise but not lose it. No AI is needed."""
from __future__ import annotations

import datetime as dt
import re
import time
import uuid
from pathlib import Path

from routines import JsonFile

EVERY = {"hour": 3600, "day": 86400, "week": 7 * 86400}
LATE = 120.0            # seconds; said later than this, she adds for when it was
AWAY = 120.0            # seconds without a touch or a word: then she says it again when the user is back


def lead_for(minutes: float) -> float:
    """Minutes between the word before and the time itself: the further away, the more."""
    return 10 if minutes >= 60 else 5 if minutes >= 20 else 2 if minutes >= 8 else 0


def when(at: str, now: dt.datetime) -> dt.datetime | None:
    at = re.sub(r"\s+", " ", at.strip().upper().replace(".", ":") if "-" not in at else at.strip())
    for fmt in ("%Y-%m-%d %H:%M", "%H:%M", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            d = dt.datetime.strptime(at, fmt)
        except ValueError:
            continue
        if fmt[1] != "Y":
            d = now.replace(hour=d.hour, minute=d.minute, second=0, microsecond=0)
            if d <= now:
                d += dt.timedelta(days=1)
        return d
    return None


class Promises:
    def __init__(self, path: Path, now=time.time):
        self.file, self.now, self.telling = JsonFile(path, []), now, set()

    @staticmethod
    def good(r) -> bool:
        """False for an entry without a time or words (the file can be edited by hand). It is skipped, so that the others are still said."""
        return isinstance(r, dict) and isinstance(r.get("text"), str) and all(isinstance(x, (int, float)) for x in (r.get("due"), r.get("lead") or 0))

    @staticmethod
    def key(r: dict) -> str:
        return r.get("id") or f"{r['due']}|{r['text']}"

    def add(self, text: str, due: float, soon: str = "", before: float = 0, every: str = "", then: str = "") -> dict:
        away = (due - self.now()) / 60
        lead = 0 if before < 0 else before or lead_for(away)
        # then: what the Mac does once it is said
        r = {"id": uuid.uuid4().hex[:8], "due": due, "text": text.strip(), "soon": soon.strip(), "lead": lead * 60 if lead < away else 0, "every": every, **({"then": then} if then else {})}
        with self.file.change() as items:
            items[:] = [x for x in items if not (self.good(x) and x["text"] == r["text"] and abs(x["due"] - due) < 60)] + [r]
        return r

    def cancel(self, part: str) -> int:
        with self.file.change() as items:
            n = len(items)
            items[:] = [r for r in items if not self.good(r) or part.lower() not in r["text"].lower()]
            return n - len(items)

    def drop(self, key: str) -> bool:
        """Exactly this one."""
        with self.file.change() as items:
            n = len(items)
            items[:] = [r for r in items if not self.good(r) or self.key(r) != key]
            return len(items) < n

    def list(self) -> list[dict]:
        return sorted(filter(self.good, self.file.read()), key=lambda r: r["due"])

    def ready(self) -> list[tuple[str, str, str]]:
        """What is to be said now: (key, "soon" or "due", words). Each comes only once, until told() or a restart."""
        now, out = self.now(), []
        for r in self.list():
            k, ar = self.key(r), bool(re.search(r"[\u0621-\u064a]", r["text"]))
            if r["due"] <= now:
                if (k, "due") not in self.telling:
                    clock = time.strftime("%H:%M", time.localtime(r["due"]))
                    late = (f" كان موعده {clock}." if ar else f" That was for {clock}.") if now - r["due"] > LATE else ""
                    self.telling.add((k, "due"))
                    out.append((k, "due", r["text"] + late))
            elif r.get("lead") and r["due"] - r["lead"] <= now and (k, "soon") not in self.telling:
                self.telling.add((k, "soon"))
                n = max(1, round((r["due"] - now) / 60))
                if r["due"] - now >= 40:
                    left = ("دقيقة" if n == 1 else "دقيقتين" if n == 2 else f"{n} دقايق" if n < 11 else f"{n} دقيقة") if ar else f"{n} minute{'s' * (n > 1)}"
                    words = (r.get("soon") or ("قربنا، باقي {left}." if ar else "We're close now, {left} left.")).replace("{left}", left)
                    out.append((k, "soon", words))
        return out

    def told(self, key: str, what: str) -> str:
        """It was said. Returns what the Mac has to do now, "" for nothing. Later than LATE it is nothing: the user may have only just woken the Mac."""
        then = ""
        with self.file.change() as items:
            for r in list(items):
                if not self.good(r) or self.key(r) != key:
                    continue
                if what == "soon":
                    r["lead"] = 0
                elif step := EVERY.get(r.get("every") or ""):
                    while r["due"] <= self.now():       # days are counted in the calendar: nine o'clock stays nine when the clocks change
                        r["due"] = (dt.datetime.fromtimestamp(r["due"]) + dt.timedelta(step // 86400)).timestamp() if step >= 86400 else r["due"] + step
                    r["lead"] = lead_for(step / 60) * 60
                else:
                    then = str(r.get("then") or "") if self.now() - r["due"] < LATE else ""
                    items.remove(r)
        self.telling.discard((key, what))
        return then
