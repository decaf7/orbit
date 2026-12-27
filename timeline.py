"""The last things the user asked for, with what each of them did and how long every part took. For a Mac where something is slow and nobody knows
why. Numbers and fixed words only, none of the user's sentences; nothing is sent anywhere.
    .venv/bin/python -I timeline.py [how many, 10]     shows it and puts orbit-timeline.txt on the Desktop
    .venv/bin/python -I timeline.py 10 --words         with the sentences, on this screen only; the file never has them"""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hardware                                                     # noqa: E402

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
WHO = {"rules": "her quick rules", "local": "the small model on this Mac", "claude": "Claude", "spare": "the helper on this Mac (no Claude)", "nobody": "nobody"}
PRESS = {1: "fine", 2: "TIGHT", 4: "CRITICAL"}
HIDE = {"t", "kind", "id", "what", "ms", "ok"}


def version() -> str:
    """The number of the app, else the day its code was last changed."""
    for f in (HERE / "app/Info.plist", Path("/Applications/Orbit.app/Contents/Info.plist")):
        try:
            import plistlib
            if v := plistlib.loads(f.read_bytes()).get("CFBundleShortVersionString"):
                return str(v)
        except Exception:  # noqa: BLE001
            continue
    return "code of " + time.strftime("%d %b %Y", time.localtime(max(f.stat().st_mtime for f in HERE.glob("*.py"))))


def rows(folder: Path) -> list[dict]:
    out = []
    try:
        lines = (folder / "facts.jsonl").read_text(errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            r = json.loads(line)
            out += [r] if isinstance(r, dict) and "t" in r and "kind" in r else []
        except ValueError:
            continue
    return out


def _s(x) -> str:
    return f"{float(x):.1f} s"


def _mem(r: dict) -> str:
    was, now = r.get("pressure_was"), r.get("pressure")
    if now is None:
        return "memory: not written down"
    return (f"memory {PRESS.get(was, was)} -> {PRESS.get(now, now)}" if was else f"memory {PRESS.get(now, now)}") + \
        (f", free {r['free_was']}% -> {r['free']}%" if "free_was" in r and "free" in r else "") + (f", {r['swap']:.1f} GB on the disk" if r.get("swap") else "")


def _step(r: dict, t0: float) -> str:
    k, ms = r["kind"], float(r.get("ms") or 1000 * float(r.get("s") or 0))
    name = {"tool": f"tool {r.get('what')}", "step": f"quick step {r.get('what')}", "type": f"typing, {r.get('n')} letters", "seek": f"looking for a {r.get('what')}",
            "row": f"row of {r.get('n')} steps", "started": "an app was starting", "gave": f"memory given back by {r.get('what')}"}.get(k, k)
    bits = []
    if k == "row":
        bits = [f"{r.get('did')} done", f"waiting {_s(r.get('waits', 0) / 1000)}", f"longest: {r.get('slow')} {_s(r.get('slow_ms', 0) / 1000)}"] + ([f"STOPPED at {r['bad']}"] if r.get("bad") else []) \
            + ([f"he used the Mac {_s(r['aside'])}"] if r.get("aside") else [])
    elif k == "seek":
        bits = ([f"found after {_s(r['found'] / 1000)}"] if "found" in r else []) + [f"{r.get('ax', 0)} questions to the app"] + ([f"{r['pics']} pictures read"] if r.get("pics") else [])
    elif k == "started":
        bits = [str(r.get("how"))] + ([f"macOS took the order after {_s(r['took'])}"] if "took" in r else []) + ([f"its process was there after {_s(r['there'])}"] if "there" in r else
                                      ["its process never came"] if r.get("how") == "never" else []) \
            + [f"{what} after {_s(r[key])}" for key, what in (("launched", "it said that it is up"), ("window", "its first window")) if key in r]
    else:
        bits = [f"{a} {b}" for a, b in r.items() if a not in HIDE | {"n", "s", "fail", "seen", "check", "focus_ms"}] + ([f"of it checking {_s(r['check'] / 1000)}"] if r.get("check") else []) + ([f"of it bringing the app to the front {_s(r['focus_ms'] / 1000)}"] if r.get("focus_ms") else []) + (["seen in the field"] if r.get("seen") else ["NOT seen in the field"] if k == "type" else [])
    if r.get("ok") == 0 or r.get("fail"):
        bits.append("FAILED" + (f": {r['fail']}" if r.get("fail") else ""))
    return f"      +{max(0.0, r['t'] - t0 - ms / 1000):6.1f}  {name:28} {_s(ms / 1000):>7}   {', '.join(bits)}"


def wish(r: dict, all_: list[dict], words: str = "") -> list[str]:
    t0 = r["t"] - r["s"]
    how = "done" if r.get("ok") and not r.get("end") else {"lost": "NOBODY KNOWS HOW IT ENDED"}.get(r.get("fail", ""), r.get("end") or f"FAILED: {r.get('fail', 'other')}")
    out = [f"{time.strftime('%d %b %H:%M:%S', time.localtime(t0))}  {_s(r['s']):>7}  {how}" + (f"   “{words}”" if words else "")]
    why = f", because: {r['why']}" if r.get("why") else ", no reason was written down" if r.get("by") == "claude" else ""
    out.append(f"      went to {WHO.get(r.get('by'), r.get('by'))}{why}" + (f"; heard with {round(100 * r['conf'])}% certainty" if "conf" in r and not r.get("typed") else "; typed" if r.get("typed") else "")
               + (f"; he added something {r['also']}x" if r.get("also") else ""))
    parts = [f"{name} {_s(r[k])}" for k, name in (("hear", "understanding his words"), ("local", "small model"), ("think", "until Claude's first word"), ("voice", "her voice starting"), ("first", "FIRST WORD AFTER")) if r.get(k) is not None]
    parts and out.append("      " + ", ".join(parts))
    small = [f"{name} {r[k]:.{n}f} ms" for k, name, n in (("intent_ms", "kind of sentence", 2), ("choose_ms", "quick rules", 2), ("plan_ms", "taking it apart", 2), ("focus_ms", "bringing an app to the front", 0)) if r.get(k)]
    small += [f"another way after a step that failed {_s(r['recover'])}"] if r.get("recover") else []
    small and out.append("      " + ", ".join(small))
    if r.get("calls"):
        out.append(f"      Claude: {r['calls']} requests, {_s(r.get('mind', 0))} in all, of that {_s(r.get('hands', 0))} tools; read {(r.get('read', 0) + r.get('new', 0)) / 1000:.0f}k tokens "
                   f"({r.get('new', 0) / 1000:.1f}k of them new), wrote {r.get('wrote', 0)}" + (f"; HAD TO BE ASKED AGAIN {r['tries']}x" + (f" ({r['again']})" if r.get("again") else "") if r.get("tries") else ""))
    if r.get("bad"):
        out.append(f"      the quick way broke at {r['bad']}: {r.get('fail') or 'then Claude did it'}")
    out.append("      " + _mem(r) + (f"; checking that it worked {_s(r['check'])}" if r.get("check") else ""))
    mine = [x for x in all_ if x.get("id") == r["id"] and x["kind"] not in ("wish", "who")]
    near = [x for x in all_ if "id" not in x and x["kind"] in ("started", "gave") and t0 - 0.5 <= x["t"] - float(x.get("s") or 0) <= r["t"] + 0.5]
    return out + [_step(x, t0) for x in sorted(mine + near, key=lambda x: x["t"] - float(x.get("ms") or 0) / 1000)]


def said(folder: Path) -> list[tuple[str, str]]:
    """(time of day, the user's sentence) from the log."""
    try:
        return [(m[1], m[2]) for line in (folder / "agent.log").read_text(errors="replace").splitlines() if (m := re.match(r"(\d\d:\d\d:\d\d) (?:🎙|⌨)\s+(.*?)  \(\w+", line))]
    except OSError:
        return []


def page(folder: Path = HOME, n: int = 10, words: bool = False) -> list[str]:
    all_, mac, m = rows(folder), hardware.this(), hardware.memory()
    out = [f"{mac.chip or 'unknown chip'}, {mac.memory:.0f} GB memory, macOS {'.'.join(map(str, hardware.macos()))}, Orbit {version()}, Python {platform.python_version()}",
           f"now: memory {PRESS.get(m.pressure, m.pressure)}, {m.free}% free, {m.swap:.1f} GB on the disk", ""]
    wishes = [r for r in all_ if r["kind"] == "wish"][-n:]
    if not wishes:
        return out + ["Nothing yet: talk to Orbit first, then run this again."]
    ended, texts = {r.get("id") for r in all_ if r["kind"] == "wish"}, said(folder) if words else []
    lost = [r for r in all_ if r["kind"] == "who" and r.get("id") and r["id"] not in ended and r["t"] >= wishes[0]["t"] - wishes[0]["s"]]
    for r in sorted(wishes + lost, key=lambda r: r["t"] - r.get("s", 0)):
        if r["kind"] == "who":
            out += [f"{time.strftime('%d %b %H:%M:%S', time.localtime(r['t']))}  no end   it began and never ended: Orbit was closed hard, or it is running right now", ""]
            continue
        read = r["t"] - r["s"] + r.get("hear", 0)
        text = next((x for at, x in texts if at in {time.strftime("%H:%M:%S", time.localtime(read + d)) for d in (0, 1)}), "")
        out += [*wish(r, all_, text), ""]
    done = [r for r in wishes if r.get("ok") and not r.get("end")]
    slow = max(done, key=lambda r: r["s"], default=None)
    return out + ([f"{len(wishes)} wishes, {len(done)} done, {sum(r.get('by') == 'claude' for r in wishes)} went to Claude; the longest took {_s(slow['s'])}"] if slow else [])


def main() -> None:
    n = next((int(a) for a in sys.argv[1:] if a.isdigit()), 10)
    print("\n".join(page(n=n, words="--words" in sys.argv)))
    try:
        (Path.home() / "Desktop/orbit-timeline.txt").write_text("\n".join(page(n=n)) + "\n")
        print("\nIt is on the Desktop, without his sentences: orbit-timeline.txt")
    except OSError as e:
        print(f"\nThe file could not be written: {e}")


if __name__ == "__main__":
    main()
