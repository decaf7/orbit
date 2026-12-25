"""The task she is in the middle of, on disk: after a crash, a restart or a lost connection she knows what it was and how far she got."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from memory import is_secret

KEEP = 24 * 3600.0
OFFERS = 2                      # then she lets it rest
YES = re.compile(r"(?i)^\W*(?:yes|yeah|yep|sure|ok(?:ay)?|please|go(?: on| ahead)?|do it|continue|finish(?: it)?|carry on|"
                 r"نعم|ايه|إيه|اي|أيوه|ايوه|تمام|طيب|كمل[ي]?|يلا|أكيد|اكيد)\b(?:\W+\w+){0,3}\W*$")
NO = re.compile(r"(?i)^\W*(?:no|nope|nah|leave it|forget it|never ?mind|drop it|لا|خلاص|خليه[ا]?|انسي(?:ه|ها)?)\b(?:\W+\w+){0,3}\W*$")


class Unfinished:
    def __init__(self, path: Path, now=time.time) -> None:
        self.path, self.now = Path(path), now
        self.task: dict | None = None               # what she works on now
        self.old: dict | None = None                # what she found when she started
        try:
            d = json.loads(self.path.read_text())
            if self.now() - float(d["t"]) < KEEP and d["ask"] and d.get("offers", 0) < OFFERS:
                self.old = d
            else:
                self.path.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def _save(self, d: dict | None) -> None:
        try:
            if d is None:
                self.path.unlink(missing_ok=True)
                return
            tmp = self.path.with_suffix(".tmp")
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"✗ [the task was not written down: {e}]", flush=True)

    def begin(self, ask: str) -> None:
        """A request. Written down only once she really does something for it."""
        if self.old and YES.match(ask):             # "yes" is not the task: it goes on with the old one
            self.task, self.old = {**self.old, "t": self.now(), "offers": 0}, None
            return
        if self.old and NO.match(ask):
            self.drop()
        self.task = {"ask": "(something private)" if is_secret(ask) else ask[:1500], "t": self.now(), "did": [], "offers": 0}

    def also(self, words: str) -> None:
        if self.task and not is_secret(words):
            self.task["ask"] = (self.task["ask"] + " / " + words)[:1500]

    def step(self, what: str) -> None:
        if self.task is None:
            return
        self.task["did"] = [*self.task["did"], "(private)" if is_secret(what) else what[:120]][-25:]
        self.task["t"] = self.now()
        self._save(self.task)

    def end(self) -> None:
        """Done, or he stopped it: nothing is left over."""
        if self.task is not None:
            self.task = None
            self._save(self.old)

    def drop(self) -> None:
        self.old = None
        self._save(None)

    def offer(self, arabic: bool, name: str = "") -> tuple[str, str] | None:
        """(what she says, what her mind must know), once after a start."""
        d = self.old
        if not d:
            return None
        d["offers"] = d.get("offers", 0) + 1
        self._save(d)
        what = " ".join(d["ask"].split(" / ")[0].split())
        what = what if len(what) <= 70 else what[:70].rsplit(" ", 1)[0] + "..."
        say = (f"رجعت{' يا ' + name if name else ''}. كنا في نص هذي: «{what}». أكملها؟" if arabic else
               f"I'm back{', ' + name if name else ''}. We were in the middle of this: “{what}”. Shall I finish it?")
        note = (f"You were interrupted in the middle of a task he gave you: “{d['ask']}”. Begun so far, and the last one may not have happened: {'; '.join(d['did'][-12:]) or 'nothing yet'}. "
                "You just asked whether to finish it. If he says yes: first look at what is already there, then do only what is missing. Never "
                "send, post or pay for anything a second time: if you can't see whether it went out, ask him.")
        return say, note
