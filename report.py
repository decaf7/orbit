"""One page about how fast Orbit is on this Mac and what takes the time. Only numbers, never a word that was said, and nothing is sent.
.venv/bin/python -I report.py [days]     shows it and puts orbit-speed.txt on the Desktop"""
from __future__ import annotations

import collections
import json
import platform
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import can_do                                                          # noqa: E402
import capabilities                                                 # noqa: E402
import facts                                                        # noqa: E402
import hardware                                                     # noqa: E402


def spread(v: list[float], unit: str = "s", digits: int = 1) -> str:
    v = sorted(v)
    if not v:
        return "nothing yet"
    most = f", 9 of 10 under {v[int(0.9 * (len(v) - 1))]:.{digits}f}{unit}" if len(v) >= 10 else ""
    return f"middle {st.median(v):.{digits}f}{unit}{most}, worst {v[-1]:.{digits}f}{unit}, {len(v)}x"


def rows(folder: Path, since: float) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = collections.defaultdict(list)
    try:
        lines = (folder / "facts.jsonl").read_text().splitlines()
    except OSError:
        return by
    for line in lines:
        try:
            r = json.loads(line)
            if r["t"] >= since:
                by[r["kind"]].append(r)
        except (ValueError, KeyError, TypeError):
            continue
    return by


def her(command: str = str(HERE)) -> int:
    """The process that starts all the others; 0 while Orbit is closed."""
    out = subprocess.run(["ps", "-Axo", "pid=,ppid=,command="], capture_output=True, text=True, timeout=5).stdout
    for line in out.splitlines():
        p = line.split(None, 2)
        if len(p) == 3 and p[2].endswith(command + "/mouth_server.py"):
            return int(p[1])
    return 0


def page(folder: Path, days: float = 2) -> list[str]:
    by, mac, m = rows(folder, time.time() - days * 86400), hardware.this(), hardware.memory()
    out = [f"{mac.chip}, {mac.memory:.0f} GB, macOS {platform.mac_ver()[0]}", f"this moment: pressure {m.pressure} (1 fine, 2 tight, 4 critical), {m.free}% free, "
           f"{m.packed:.1f} GB squeezed, {m.swap:.1f} GB on the disk", ""]
    if root := her():
        r = facts.room(root, {}, 1)
        out += ["her memory now, MB: " + ", ".join(f"{k} {r[k]:.0f}" for k in ("mb", *facts.PARTS.values(), "other") if r.get(k)), ""]
    room = by["room"]
    if room:
        out.append(f"memory over time ({len(room)} looks)")
        for name in ("mb", *facts.PARTS.values(), "other"):
            if v := [r[name] for r in room if r.get(name)]:
                out.append(f"  {'all of her' if name == 'mb' else name:12} middle {st.median(v):6.0f} MB, most {max(v):6.0f} MB, there {100 * len(v) // len(room)}% of the time")
        out += [f"  Mac tight in {100 * sum(r['pressure'] >= 2 for r in room) // len(room)}% of the looks, on the disk at most {max(r['swap'] for r in room):.1f} GB, "
                f"squeezed at most {max(r['packed'] for r in room):.1f} GB", f"  processor (100 = one core): {spread([r['cpu'] for r in room], '%', 0)}"]
    if load := by["load"] + by["jump"]:
        out.append(f"  graphics chip, all apps: {spread([r['gpu'] for r in load], '%', 0)}; hers {spread([r['hers'] for r in load], '%', 0)}")
    out += ["", f"first word after he stopped talking: {spread([r['s'] for r in by['word']])}"]
    for k, name in (("hear", "hearing him"), ("think", "thinking"), ("voice", "her voice starting")):
        if v := [r[k] for r in by["word"] if k in r]:
            out.append(f"  {name:20} {spread(v)}")
    out.append(f"first sound of any kind: {spread([r['s'] for r in by['react']])}")
    out.append(f"whole tasks: {spread([r['s'] for r in by['task']])}, {sum(r.get('ok', 0) for r in by['task'])} finished")
    who = collections.Counter(r["by"] for r in by["who"])
    out.append(f"who answered: quick rules {who['rules']}, on this Mac {who['local']} ({who['local wrong']} wrong for him), Claude {who['claude']}")
    if wish := by["wish"]:
        kinds = collections.Counter(r.get("type", "older") for r in wish)
        out.append("what he wanted: " + ", ".join(f"{name} {kinds[k]}" for k, name in (("order", "a quick order"), ("task", "a task"), ("talk", "an answer")) if kinds[k]))
        out.append(f"  checking that it worked {spread([r['check'] for r in wish if r.get('check')])}")
        for k, name in (("intent_ms", "seeing what kind of sentence it is"), ("choose_ms", "the quick rules looking for a step"), ("plan_ms", "taking a sentence apart into orders"), ("focus_ms", "bringing an app to the front")):
            if v := [r[k] for r in wish if k in r]:
                out.append(f"  {name} {spread(v, ' ms', 0 if k == 'focus_ms' else 2)}")
        if v := [r["recover"] for r in wish if "recover" in r]:
            out.append(f"  from a step that failed to the end {spread(v)}")
        # an order that was cut short by the next one says nothing about how long she takes, and it is no failure
        whole, other = [r for r in wish if not r.get("end")], collections.Counter(r["end"] for r in wish if r.get("end"))
        for k, name in (("order", "quick orders"), ("task", "tasks"), ("talk", "answers")):
            if v := [r["s"] for r in whole if r.get("type") == k and r.get("ok") and "s" in r]:
                out.append(f"  {name} from his last word to the end: {spread(v)}")
        bad = collections.Counter(r.get("fail") or "other" for r in whole if not r.get("ok"))
        out.append(f"  done {sum(bool(r.get('ok')) for r in whole)}, not done {sum(bad.values())}" + (f" ({', '.join(f'{k} {n}' for k, n in bad.most_common())})" if bad else "")
                   + (f"; taken over by what he said next, or closed: {', '.join(f'{k} {n}' for k, n in other.most_common())}" if other else ""))
        if v := [r["free_was"] - r["free"] for r in wish if "free_was" in r and "free" in r]:
            out.append(f"  memory it took, % of the Mac: {spread(v, '%', 0)}")
    out += ["", "typing"]
    for lo, hi in ((1, 60), (61, 500), (501, 10 ** 9)):
        for way in sorted({r["way"] for r in by["type"]}):
            if v := [r["ms"] for r in by["type"] if lo <= r["n"] <= hi and r["way"] == way]:
                out.append(f"  {f'{lo} to {hi}' if hi < 10 ** 9 else 'over 500':10} letters, {way:9} {spread(v, ' ms', 0)}")
    out += [] if by["type"] else ["  nothing yet"]
    for kind, title in (("step", "steps she did at once"), ("tool", "steps her mind asked for")):
        each = collections.defaultdict(list)
        for r in by[kind]:
            each[r["what"]].append(r["ms"])
        out += ["", title] + [f"  {k:22} {spread(v, ' ms', 0)}" for k, v in sorted(each.items(), key=lambda kv: -sum(kv[1]))[:14]] + ([] if each else ["  nothing yet"])
    may = {("step", k): r[3] for k, r in can_do.ROWS.items()} | {("tool", k): t.most for k, t in capabilities.TOOLS.items()}
    late = collections.Counter(r["what"] for kind in ("step", "tool") for r in by[kind] if r["ms"] > 1000 * may.get((kind, r["what"]), 1e9))
    out += ["", "took longer than it should: " + (", ".join(f"{k} {n}x" for k, n in late.most_common(8)) or "nothing")]
    slips = collections.Counter(r["what"] for r in by["slip"])
    out += ["", f"ended without closing (a crash, or somebody stopped her): {len(by['cut'])} times"] if by["cut"] else []
    both = collections.Counter(r["how"] for r in by["clash"])
    out += ["", f"her quick orders and Claude's tools at the mouse or keyboard at once: {both['mixed']}x mixed up, {both['close']}x one right after the other"]
    return out + ["", "mistakes: " + (", ".join(f"{k} {n}" for k, n in slips.most_common()) or "none")]


def main() -> None:
    text = "\n".join(page(facts.HOME, float((sys.argv[1:] or ["2"])[0])))
    print(text)
    try:
        (Path.home() / "Desktop/orbit-speed.txt").write_text(text + "\n")
        print("\nIt is on the Desktop: orbit-speed.txt")
    except OSError as e:
        print(f"\nThe file could not be written: {e}")


if __name__ == "__main__":
    main()
