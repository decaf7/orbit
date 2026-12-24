"""One step ahead. From his own days she learns what he usually asks for right after something else, and offers it. She never does it by herself.

Two ways: a habit (the same pair three times or more) costs nothing; for a bigger task a line asks her mind to have the obvious next step ready
in its answer, a few times a day at most."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from memory import fold, is_secret

SOON, OFTEN, SHARE, KEEP = 300.0, 3, 0.6, 400
A_DAY, APART = 5, 900.0
REST = 6 * 3600.0                   # the same offer again after this long
RISKY = re.compile(r"(?i)\b(?:send|reply|pay|buy|order|delete|remove|erase|trash|post|publish|transfer|empty|quit|shut|restart)\w*\b|ارسل|أرسل|ادفع|اشتر|احذف|امسح|انشر|سكر|طفي|رد[ي]? على")
READY = ("[One step ahead: when this is done and one next step is obvious, get it ready without changing, opening or sending anything, and offer it in "
         "one short question. Never do it by yourself. When nothing is obvious, say nothing about it.]")


def _key(text: str) -> str:
    return " ".join(re.findall(r"\w+", fold(text)))[:120]


class Ahead:
    def __init__(self, path: Path, now=time.time) -> None:
        self.path, self.now = Path(path), now
        self.told: dict[str, float] = {}
        self.day, self.n, self.t = "", 0, -1e9
        try:
            self.rows = [(float(t), str(s)) for t, s in json.loads(self.path.read_text())][-KEEP:]
        except (OSError, ValueError, TypeError):
            self.rows = []

    def heard(self, text: str) -> None:
        """A request he made that was carried out."""
        if is_secret(text) or not 2 <= len(text.split()) <= 14:
            return
        self.rows = [*self.rows, (self.now(), " ".join(text.split()))][-KEEP:]
        try:
            tmp = self.path.with_suffix(".tmp")
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump(self.rows, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"✗ [habits: {e}]", flush=True)

    def habit(self, text: str) -> str:
        """What he nearly always wants next, in his own words; "" when there is no habit, or it is not one to offer."""
        key, after, times = _key(text), {}, 0
        past = self.rows[:-1]
        for i, (t, s) in enumerate(past):
            if _key(s) != key:
                continue
            times += 1
            if i + 1 < len(self.rows) and self.rows[i + 1][0] - t < SOON and _key(self.rows[i + 1][1]) != key:
                after.setdefault(_key(self.rows[i + 1][1]), []).append(self.rows[i + 1][1])
        if not after:
            return ""
        k, said = max(after.items(), key=lambda x: len(x[1]))
        if len(said) < OFTEN or len(said) / times < SHARE or RISKY.search(said[-1]) or self.now() - self.told.get(k, -1e9) < REST:
            return ""
        self.told[k] = self.now()
        return said[-1]

    def ready(self) -> str:
        """The line for her mind, a few times a day."""
        day = time.strftime("%Y-%m-%d", time.localtime(self.now()))
        if day != self.day:
            self.day, self.n = day, 0
        if self.n >= A_DAY or self.now() - self.t < APART:
            return ""
        self.n, self.t = self.n + 1, self.now()
        return READY
