"""One number for each wish, from the user's last word to Orbit's, so that a single one can be followed: what kind it was, who took it and why not somebody else, how
long each part took and how much of it was checking, what went wrong, and how full the Mac was before and after. Each wish gets one line in facts.jsonl, and the
other lines there carry its number.

What the user said is never written: every text is looked up in a closed list, and what is not in it becomes "other".
Read it: .venv/bin/python -I wish_log.py [how many | a number like k7f2q]"""
from __future__ import annotations

import contextvars
import json
import os
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import hardware

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
NOW, OPEN, KEEP = "request.now", 600.0, 40        # her tools run in another process, so the number stands in a file; seconds until a wish counts as lost; open at once
_here: contextvars.ContextVar[str] = contextvars.ContextVar("wish", default="")
BY = {"rules": "this Mac", "local": "this Mac", "spare": "this Mac", "claude": "Anthropic", "nobody": ""}                # who: where it is thought
MODELS = ("opus", "sonnet", "haiku", "fable")
_SRC = Path(__file__).with_name("local_mind.py")
REASONS = {"understood on this Mac", "several at once", "part of it at once", "he said yes", "no internet", "no account", "not asked",
           "not loaded", "too late", "she is busy", "after her question", "paused", "something plays", "not alone", "part of the talk", "a word is missing"}
COSTS = ("local", "calls", "read", "new", "wrote", "size", "mind", "hands", "own", "line", "tools", "tries")       # seconds: local, mind, hands (of mind the time in which a tool ran), own (of hands the tools that are Claude's, not hers), line (waited for the orders before it)
AGAIN = {"went quiet", "ended", "settings", "signed out", "too long", "error"}       # why Claude had to be asked a second time: silent too long, its program was gone, ...
ENDS = {"joined", "went on", "changed", "next wish", "not heard", "closed", "lost"}      # neither done nor failed: the user went on speaking, wanted something else, Orbit was closed ...
FAULTS = (("lost", r"^lost$"), ("no account", r"^(?:no account|login|missing)$"), ("stopped", r"cancelled|\bstopped\b"), ("permission", r"not allowed|permission|not authori[sz]ed|accessibility|-1743|-25211"),
          ("internet", r"internet|URLError|gaierror|can't reach|could not reach|Connection|offline"), ("too slow", r"time ?out|timed out|too long|no answer"),
          ("not there", r"isn't open|can't find|couldn't find|not installed|not on this Mac|is missing|nothing is in front|no tabs|no page|no .{1,60} folder|not in front|isn't ready"),
          ("not seen", r"not (?:seen|confirmed)|did(?:n't| not) (?:change|take|move|start)"), ("broke", r"^\w*(?:Error|Exception|Refused|Empty)\b"))

# Milliseconds in the main thread: what kind of sentence it is, the quick rules looking for a step, taking one sentence apart into several orders (the small model may be asked in it).
# From elsewhere: focus_ms, bringing an app to the front, for her own steps only; recover, seconds from the first step that failed to the end of the wish.
# What Claude plans, chooses and tries again is not to be told apart: it is inside mind and hands.
SMALL = ("intent_ms", "choose_ms", "plan_ms")


def reasons(src: Path = _SRC) -> set[str]:
    """The local mind's own words for why a sentence was not its business, read from its code: a fixed list, nothing the user said can be in it."""
    try:
        text = src.read_text()
    except OSError:
        return set(REASONS)
    return REASONS | set(re.findall(r'(?:return None, |self\.why = )"([^"{]{2,24})"', text)) | set(re.findall(r'self\.why = "[^"]+" if \w+ else "([^"{]{2,24})"', text))


def fault(detail: str) -> str:
    """What went wrong, as one of a few fixed words. The detail itself can hold a name or a title, so it stays in the log."""
    return next((k for k, rx in FAULTS if re.search("(?i)" + rx, detail)), "other") if detail else ""


class Trail:
    """note: Facts.note. It never raises and never waits: a lost number must not cost the user anything."""

    def __init__(self, note, folder: Path = HOME, look=hardware.memory, now=time.monotonic, known: set[str] | None = None) -> None:
        self._note, self.file, self.look, self.now, self.known = note, Path(folder) / NOW, look, now, known or reasons()
        self.lock, self.open, self.ties = threading.Lock(), {}, {}

    # ---- one wish ----------------------------------------------------------------------------------------
    def begin(self, ended: float | None = None, typed: bool = False, lang: str = "en") -> str:
        """A sentence has been read. ended: when the user stopped talking, on the same clock."""
        t, id_ = self.now(), "k" + "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5))
        try:
            m = self.look()
            was = {"free_was": m.free, "swap_was": m.swap, "pressure_was": m.pressure}
        except Exception:  # noqa: BLE001
            was = {}
        with self.lock:
            lost = [k for k, r in self.open.items() if t - r["t0"] > OPEN][:KEEP] or ([next(iter(self.open))] if len(self.open) >= KEEP else [])
            self.open[id_] = {"t0": t if ended is None else min(ended, t), "read": t, "lang": "ar" if lang == "ar" else "en", "typed": int(typed), "by": "nobody", "steps": 0, "act": 0.0, "check": 0.0, "was": was, "cost": {}}
        for k in lost:
            self.end(k, False, "lost")                  # nobody said what became of it
        return id_

    def took(self, id_: str, by: str, why: str = "", model: str = "") -> None:
        """Who takes it. why: for Claude the reason the local mind gave (LocalMind.why), else Decision.why."""
        self._put(id_, by=by if by in BY else "nobody", why=self._word(why), model=next((m for m in MODELS if m in model.lower()), "other") if model else "", asked=self.now())

    def sure(self, id_: str, conf: float) -> None:
        """How sure the ears were of the words, 0 to 1."""
        self._put(id_, conf=round(float(conf), 2))

    def cost(self, id_: str, numbers: dict | None) -> None:
        """What Claude took for it (Mind._cost), and the local mind ("local": seconds it was asked, whatever came of it). A second turn for the same wish adds up."""
        with self.lock:
            if r := self.open.get(id_):
                for k, v in (numbers or {}).items():
                    if k in COSTS + SMALL and isinstance(v, (int, float)):
                        r["cost"][k] = max(v, r["cost"].get(k, 0)) if k == "size" else v + r["cost"].get(k, 0)
                    elif k == "again" and v in AGAIN:
                        r["cost"][k] = v

    def tie(self, id_: str, kind: str, n: int) -> None:
        """Her mind and her voice count for themselves: their number belongs to this wish. For the mind it is also written down for her tools."""
        with self.lock:
            before = self.ties.get((kind, n))
            self.ties[kind, n] = id_
        if before and before != id_:                    # the user added something: from here on the newer wish stands for both
            self.end(before, True, "joined")            # left open it would count as a task of many minutes
        with self.lock:
            while len(self.ties) > 4 * KEEP:
                self.ties.pop(next(iter(self.ties)))
        if kind == "mind":
            try:
                self.file.write_text(id_)
            except OSError:
                pass

    def of(self, kind: str, n: int) -> str:
        return self.ties.get((kind, n), "")

    def over(self, id_: str) -> None:
        """Claude has finished; the line is written once her voice had time to begin."""
        with self.lock:
            if r := self.open.get(id_):
                r.setdefault("over", self.now())

    def also(self, id_: str, own: str = "") -> None:
        """The user added something to the task that runs. own: the number of these words, when they have one: they end with it."""
        with self.lock:
            if r := self.open.get(id_):
                r["also"] = r.get("also", 0) + 1
        if own and own != id_:
            self.end(own, True, "joined")

    def close(self) -> None:
        """Orbit is being closed: what is still open gets its line now, because no later wish will find it lost."""
        for k, r in list(self.open.items()):
            self.end(k, "over" in r, "closed")

    def mark(self, id_: str, what: str) -> None:
        """"wrote": the first word of the answer is there. "voice": it sounds. "tool": Claude did something for it. "shown": it can be read, because her voice is late. Only the first time counts."""
        with self.lock:
            if what in ("wrote", "voice", "tool", "shown") and (r := self.open.get(id_)):
                r.setdefault(what, self.now())

    @contextmanager
    def at(self, id_: str):
        """Around one step, in the thread that does it."""
        was = _here.set(id_)
        try:
            yield
        finally:
            _here.reset(was)

    def did(self, id_: str, op: str, ok: bool, sure: bool = True, detail: str = "", ms: float = 0.0) -> None:
        with self.lock:
            if r := self.open.get(id_):
                if not ok and detail != "cancelled":
                    r.setdefault("broke", self.now())
                r["steps"], r["act"], r["sure"] = r["steps"] + 1, r["act"] + ms / 1000, int(bool(sure) and r.get("sure", 1))
                if not ok:
                    r["bad"], r["fail"] = op if re.fullmatch(r"[a-z_]{2,20}", op) else "other", fault(detail) or "other"

    def end(self, id_: str, ok: bool, detail: str = "") -> None:
        with self.lock:
            r, t = self.open.pop(id_, None), self.now()
            self.ties = {k: v for k, v in self.ties.items() if v != id_}
        if not r:
            return                                      # ended already: the first end is the true one
        t = max(r["over"], r.get("voice", 0)) if "over" in r else t      # this is called up to 5 s late, while she waits for her voice: the user didn't wait for that
        try:
            m, span = self.look(), {}
            for name, a, b in (("hear", "t0", "read"), ("think", "asked", "wrote"), ("voice", "wrote", "voice")):
                if a in r and b in r:
                    span[name] = max(0.0, r[b] - r[a])
            first = {"first": r["voice"] - r["t0"]} if "voice" in r else {}
            if (lost := t - r.get("broke", t)) >= 0.01:         # told at once: then nothing was tried
                r["cost"]["recover"] = lost
            kind = "order" if r["by"] in ("rules", "local") else "task" if "tool" in r or r["steps"] else "talk"
            check = r["check"] + (self._checked(id_) if "tool" in r else 0.0)
            self._note("wish", id=id_, ok=int(ok), type=kind, by=r["by"], where=BY[r["by"]], **{k: r[k] for k in ("why", "model", "bad", "sure", "conf") if r.get(k) not in (None, "")}, lang=r["lang"], typed=r["typed"],
                       **span, **first, steps=r["steps"], act=r["act"], check=check, s=t - r["t0"], **{k: v for k, v in r["cost"].items() if v}, **r["was"], pressure=m.pressure, free=m.free, swap=m.swap, **({"end": detail} if detail in ENDS else {}), **({"also": r["also"]} if r.get("also") else {}),
                       **({} if ok or detail in ENDS - {"lost"} else {"fail": f if (f := fault(detail)) not in ("", "other", "broke") else r.get("fail") or f or "other"}))
        except Exception as e:  # noqa: BLE001
            print(f"[trail: {type(e).__name__}: {e}]", flush=True)

    def wish(self) -> str:
        """The wish this thread is working for, or ""."""
        return _here.get()

    def note(self, kind: str, **numbers) -> None:
        """In the place of Facts.note (actions.FACTS = trail): the same line, with the number of the wish it belongs to."""
        id_ = _here.get()
        with self.lock:
            if (r := self.open.get(id_)) and isinstance(numbers.get("check"), (int, float)):
                r["check"] += numbers["check"] / 1000
            if r and isinstance(numbers.get("focus_ms"), (int, float)):
                r["cost"]["focus_ms"] = r["cost"].get("focus_ms", 0) + numbers["focus_ms"]
        self._note(kind, **numbers, **({"id": id_} if id_ else {}))

    def _checked(self, id_: str) -> float:
        """Seconds her tools spent checking for this wish: they run in another process and have written it down. Reads only the last 64 KB of the file."""
        try:
            with open(self.file.with_name("facts.jsonl"), "rb") as f:
                f.seek(max(0, os.fstat(f.fileno()).st_size - 65536))
                rows = [json.loads(x) for x in f.read().splitlines()[1 if f.tell() > 65536 else 0:] if id_.encode() in x and b'"tool"' in x]
        except (OSError, ValueError):
            return 0.0
        return sum(r.get("check", 0) for r in rows if r.get("id") == id_ and r.get("kind") == "tool") / 1000

    def _word(self, why: str) -> str:
        return why if why in self.known or re.fullmatch(r"[A-Z][A-Za-z]{2,18}(?:Error|Expired)", why) else "other" if why else ""

    def _put(self, id_: str, **more) -> None:
        with self.lock:
            if r := self.open.get(id_):
                r.update(more)


def current(folder: Path = HOME, within: float = OPEN) -> str:
    """For her tools (mac_mcp._note): the wish Claude is at."""
    try:
        f = Path(folder) / NOW
        said = f.read_text() if time.time() - f.stat().st_mtime < within else ""
    except (OSError, ValueError):
        return ""
    return said if re.fullmatch(r"k[a-z2-9]{5}", said) else ""


def show(folder: Path = HOME, which: str = "20") -> list[str]:
    rows = []
    for line in (Path(folder) / "facts.jsonl").read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    mine = [r for r in rows if r.get("id") == which] if not which.isdigit() else [r for r in rows if r.get("kind") == "wish"][-int(which):]
    return [time.strftime("%d %b %H:%M:%S  ", time.localtime(r["t"])) + "  ".join(f"{k} {v}" for k, v in r.items() if k != "t") for r in mine]


if __name__ == "__main__":
    print(*(show(which=(sys.argv[1:] or ["20"])[0]) if (HOME / "facts.jsonl").exists() else ["Nothing yet."]), sep="\n")
