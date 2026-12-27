"""What each of Orbit's answers costs, one line per answer in tokens.jsonl. Only numbers are kept, never words.
.venv/bin/python -I tokens.py shows them day by day."""
from __future__ import annotations

import json
import time
from pathlib import Path

NAME, KEEP = "tokens.jsonl", 5000


def cost(used) -> int:
    """In fresh tokens: what is read from the cache counts a tenth, what is kept in it for an hour twice, what she writes five times."""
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
