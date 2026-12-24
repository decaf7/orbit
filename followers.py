"""Who came and who went on his own Instagram: two lists compared. Reads the export Instagram sends him (zip, folder or
JSON) or a plain list of names, keeps a dated copy, and says what changed since the last one. Goes online for nothing.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import zipfile
from pathlib import Path

HOME = Path.home() / "Documents" / "Orbit" / "instagram"
NAME = re.compile(r"[a-z0-9._]{1,30}")


class Trouble(Exception):
    pass


def _names(data) -> set[str]:
    """Every account in one of the export's files, whatever it is wrapped in this year."""
    out = set()
    if isinstance(data, dict):
        got = data.get("string_list_data")
        if isinstance(got, list):
            for x in got:
                v = str(x.get("value") or str(x.get("href", "")).rstrip("/").rsplit("/", 1)[-1] or "")
                out.add((v or str(data.get("title", ""))).lower())
            if not got and data.get("title"):
                out.add(str(data["title"]).lower())
        else:
            for v in data.values():
                out |= _names(v)
    elif isinstance(data, list):
        for v in data:
            out |= _names(v)
    return {n for n in out if NAME.fullmatch(n)}


def _which(name: str) -> str:
    n = Path(name).name.lower()
    return "followers" if re.fullmatch(r"followers(_\d+)?\.json", n) else "following" if n == "following.json" else ""


def read(source: str) -> dict[str, set[str]]:
    p, got = Path(source).expanduser(), {"followers": set(), "following": set()}
    if not p.exists():
        raise Trouble(f"there is no {source}")
    if p.is_file() and p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            files = [(i.filename, z.read(i)) for i in z.infolist() if _which(i.filename) and i.file_size < 80_000_000]
    elif p.is_dir():
        files = [(str(f), f.read_bytes()) for f in p.rglob("*.json") if _which(f.name)]
    else:
        files = [(p.name, p.read_bytes())]
    for name, raw in files:
        what = _which(name) or ("following" if "following" in name.lower() else "followers")
        try:
            got[what] |= _names(json.loads(raw))
        except ValueError:
            if name.lower().endswith(".json"):
                raise Trouble(f"{Path(name).name} is damaged") from None
            lines = [ln.strip().lstrip("@").lower() for ln in raw.decode("utf-8", "ignore").splitlines()]
            got[what] |= {n for n in lines if NAME.fullmatch(n)}
    if not got["followers"] and not got["following"]:
        raise Trouble("no list of followers in there. The export must be JSON, with “Followers and following” ticked")
    return got


def compare(source: str, home: Path | None = None, today: dt.date | None = None) -> str:
    home, today, got = Path(home or HOME), today or dt.date.today(), read(source)
    home.mkdir(parents=True, exist_ok=True)
    out = []

    def some(title: str, names: set[str]) -> None:
        if names:
            out.append(f"{title} ({len(names)}): {', '.join(sorted(names)[:60])}{' …' if len(names) > 60 else ''}")
    for what, now in got.items():
        if not now:
            continue
        old = sorted(f for f in home.glob(f"{what}-*.txt") if f.stem != f"{what}-{today}")
        if old:
            was = set(old[-1].read_text().split())
            day = old[-1].stem.split("-", 1)[1]
            if len(now) < len(was) * 0.6:
                raise Trouble(f"only {len(now)} {what}, but {len(was)} on {day}: this list is probably not complete, so I did not compare it")
            out.append(f"{what.capitalize()}: {len(now)}, on {day} it was {len(was)}.")
            some("New" if what == "followers" else "He started following", now - was)
            some("Gone (left him, renamed or closed the account: look before saying unfollowed)" if what == "followers" else "He stopped following", was - now)
        else:
            out.append(f"{what.capitalize()}: {len(now)}. This is the first list, so from now on changes can be told.")
        (home / f"{what}-{today}.txt").write_text("\n".join(sorted(now)) + "\n")
    if got["followers"] and got["following"]:
        some("He follows them, they don't follow back", got["following"] - got["followers"])
    return "\n".join(out)
