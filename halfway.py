"""A row of steps he stopped in the middle: what was done, what was under way, what never began. Written before every step, so it is
still there when the hands were stopped, or the program behind them died. What she types is not in it, only how long it was."""
from __future__ import annotations

import json
import os
import time

from options import WORKDIR

FILE = WORKDIR / "halfway.json"
KEEP = 900.0                    # seconds: after that the screen has moved on, and so has he


def label(verb: str, v, o: dict) -> str:
    if verb == "type":
        return f"type {len(str(v or ''))} letters" + (f" into “{str(o['into'])[:40]}”" if o.get("into") else "") + (" and press Return" if o.get("enter") else "")
    if verb == "select":
        return "select some text"
    return f"{verb} {v}".strip()[:70] if v not in (None, "") else verb


def step(x) -> str:
    """One step as she sends it, {"press": "Save"}, in the same words."""
    if not isinstance(x, dict) or not x:
        return str(x)[:40]
    verb = next(iter(x))
    return label(verb, x[verb], x)


def at(labels: list[str], n: int, states: list[str] | None = None) -> None:
    """Step n (from 1) begins now. states: how each one before it ended: "seen", "not seen" or "skipped"."""
    try:
        tmp = FILE.with_suffix(f".{os.getpid()}")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"steps": labels, "at": n, "how": states or [], "t": time.time(), "pid": os.getpid()}, f, ensure_ascii=False)
        os.replace(tmp, FILE)
    except OSError:
        pass                    # without it she only looks more carefully afterwards


def over() -> None:
    """The row came to its own end, well or not: she was told how."""
    try:
        if json.loads(FILE.read_text()).get("pid") == os.getpid():
            FILE.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def told() -> str:
    """For her mind, once: how far she got."""
    try:
        d = json.loads(FILE.read_text())
        FILE.unlink(missing_ok=True)
        steps, n = [str(s) for s in d["steps"]], int(d["at"])
        how = [str(x) for x in d.get("how") or []] + ["seen"] * n
        if not 0 <= time.time() - float(d["t"]) < KEEP or not 1 <= n <= len(steps):
            return ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    row = lambda a, b: "; ".join(f"{i}. {steps[i - 1]}" for i in range(a, b))          # noqa: E731
    past = lambda kind: "; ".join(f"{i}. {steps[i - 1]}" for i in range(1, n) if how[i - 1] == kind)          # noqa: E731
    return ("[You were stopped in the middle of a row of steps. " + (f"Done, not to be done again: {x}. " if (x := past("seen")) else "") +
            (f"Sent, but no change was seen, so look first, don't just repeat it: {x}. " if (x := past("not seen")) else "") + (f"Skipped: {x}. " if (x := past("skipped")) else "") +
            f"Under way when it stopped, so it may have happened or not: {row(n, n + 1)}. " + (f"Never begun: {row(n + 1, len(steps) + 1)}. " if n < len(steps) else "") +
            "If his words now mean that you go on with it: look first how things are, then do only what is missing, and never send, post, pay or delete a second time "
            "unless you see that it did not happen. If he wants something else, leave it.]")
