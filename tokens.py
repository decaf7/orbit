"""What each answer of hers costs, one line per answer, so that a leak shows the same day and not after a week.
Only numbers are kept, never words. Run it to read them: .venv/bin/python -I tokens.py"""
from __future__ import annotations

import json
import time
from pathlib import Path

NAME, KEEP = "tokens.jsonl", 5000


def cost(used) -> int:
    """In fresh tokens: read again from the cache a tenth, kept in it for an hour twice, written by her five times."""
    _, read, new, out = used
    return round(read * 0.1 + new * 2 + out * 5)


def note(folder: Path, who: str, used, size: int) -> None:
    try:
        path = Path(folder) / NAME
        with path.open("a") as f:
            f.write(json.dumps({"t": round(time.time()), "who": who, "n": used[0], "read": used[1], "new": used[2], "out": used[3], "size": size}) + "\n")
        if path.stat().st_size > KEEP * 160:
            path.write_text("\n".join(path.read_text().splitlines()[-KEEP // 2:]) + "\n")
    except OSError as e:
        print(f"[tokens: {e}]")


def days(folder: Path) -> list[str]:
    by: dict[str, list[dict]] = {}
    for line in (Path(folder) / NAME).read_text().splitlines():
        try:
            r = json.loads(line)
            by.setdefault(time.strftime("%Y-%m-%d", time.localtime(r["t"])), []).append(r)
        except (ValueError, KeyError):
            continue
    out = []
    for day, rows in sorted(by.items()):
        costs = sorted(cost((r["n"], r["read"], r["new"], r["out"])) for r in rows)
        n = sum(r["n"] for r in rows)
        out.append(f"{day}: {len(rows)} answers, {n / len(rows):.1f} requests each, middle size {sorted(r['size'] for r in rows)[len(rows) // 2]:,}, "
                   f"cost an answer {sum(costs) // len(costs):,} (middle {costs[len(costs) // 2]:,}, dearest {costs[-1]:,})")
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from options import WORKDIR
    try:
        print("\n".join(days(WORKDIR)) or "Nothing yet.")
    except OSError:
        print("Nothing yet.")
