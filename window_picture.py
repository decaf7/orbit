"""Her eyes: a small picture of the screen, taken the moment the user begins to speak, so nobody waits for it. It goes along
with the sentence, but only when the screen looks different from what she saw last. Pictures stay in memory and are never saved.
"""
from __future__ import annotations

import base64
import io
import sys
import threading
import time

WIDE, QUALITY = 1000, 62        # about 860 tokens; small print still comes as words (window_text.py) or with zoom
SAME = 0.012                    # less of the picture than this is a clock, a cursor, a blinking dot
FRESH = 6.0                     # seconds a look is good for
from ax_tree import PRIVATE as SECRET
NOTE = "[What you see: his screen while he spoke. Use it as your own eyes, don't mention a picture. Never take x/y from it.]"


class Eyes:
    def __init__(self, grab, front=lambda: "", on=lambda: True, now=time.monotonic) -> None:
        self.grab, self.front, self.on, self.now = grab, front, on, now
        self.lock, self.busy, self.got, self.known = threading.Lock(), None, (-1e9, None, b""), b""

    def start(self) -> None:
        """The user begins to speak: look."""
        with self.lock:
            if self.busy and self.busy.is_alive() or self.now() - self.got[0] < 0.8:
                return
            self.busy = threading.Thread(target=self._run, daemon=True, name="eyes")
            self.busy.start()

    def _run(self) -> None:
        t, data, small = self.now(), None, b""
        try:
            if self.on() and not any(s in self.front().lower() for s in SECRET):
                im = self.grab()
                small = im.resize((160, 100)).convert("L").tobytes()
                if self._new(small):
                    buf = io.BytesIO()
                    im.resize((WIDE, round(im.height * WIDE / im.width))).convert("RGB").save(buf, format="JPEG", quality=QUALITY)
                    data = buf.getvalue() if self.on() else None        # asked again: the first answer can be half a second old when the picture is taken
        except Exception as e:  # noqa: BLE001 - without it she looks with a tool, as before
            print(f"[eyes: {type(e).__name__}: {e}]", flush=True)
        self.got = t, data, small

    def _new(self, small: bytes) -> bool:
        return not self.known or sum(abs(a - b) > 14 for a, b in zip(self.known, small)) > SAME * len(small)

    def forget(self) -> None:
        """A new conversation: she has seen nothing yet."""
        self.known = b""

    def blocks(self) -> list[dict]:
        """For the message that goes out now: the note and the picture, or nothing when it all looks the same to her."""
        if self.now() - self.got[0] > FRESH:
            self.start()                                # typed, or a long sentence
        if self.busy:
            self.busy.join(0.35)
        t, data, small = self.got
        if data is None or self.now() - t > FRESH or not self._new(small):
            return []
        self.known, self.got = small, (t, None, small)
        return [{"type": "text", "text": NOTE},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(data).decode()}}]


def words_tell(seen: str) -> bool:
    """Do the words of the app (window_text.View) say what happened? In a photo, a film, a game or a map there is nothing to read or nothing new."""
    return seen.count("“") >= 7 and "nothing changed.]" not in seen and "nothing new.]" not in seen


class After:
    """What she sees after something she did: a small picture by itself, but only when the screen changed and the words don't tell it.
    Without it she stops in the middle of her work only to look, 1.6 s and a whole step of thinking each time."""
    WIDE, CHANGED, MOST, SPAN = 768, 0.02, 12, 120.0      # about 490 tokens each; never more than 12 in two minutes

    def __init__(self, grab, front=lambda: "", on=lambda: True, now=time.monotonic, may=lambda: True) -> None:
        """may: asked last, only when a picture would really go; it can take a moment."""
        self.grab, self.front, self.on, self.now, self.known, self.sent, self.may = grab, front, on, now, b"", [], may

    def picture(self, seen: str):
        """The picture to add to what she is told, or None. Whatever goes wrong here never costs her the step itself."""
        try:
            t = self.now()
            self.sent = [x for x in self.sent if t - x < self.SPAN]
            if not self.on() or any(s in self.front().lower() for s in SECRET):
                return None
            im = self.grab()
            small = im.resize((160, 100)).convert("L").tobytes()
            moved = not self.known or sum(abs(a - b) > 14 for a, b in zip(self.known, small)) > self.CHANGED * len(small)
            if not moved:
                return None
            told = words_tell(seen) or len(self.sent) >= self.MOST
            if not told and not self.may():
                return None
            self.known = small                      # when the words told it she knows it too
            if told:
                return None
            self.sent.append(t)
            return im.resize((self.WIDE, round(im.height * self.WIDE / im.width))).convert("RGB")
        except Exception as e:  # noqa: BLE001
            print(f"[eyes after: {type(e).__name__}: {e}]", file=sys.stderr, flush=True)
            return None
