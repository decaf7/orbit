"""Late in the evening she is softer: the orb dimmer, the voice lower and calmer. In the morning she is herself again."""
import threading
import time

FROM, TILL = 23, 6


class Night:
    """By the clock, or because he asked. What he asked for holds until the clock changes it the next time."""

    def __init__(self, apply, hour=lambda: time.localtime().tm_hour) -> None:
        self.apply, self.hour = apply, hour
        self.on, self.asked, self.late = False, None, None
        self.lock = threading.Lock()

    def look(self) -> None:
        with self.lock:
            h = self.hour()
            late = h >= FROM or h < TILL
            if late != self.late:
                self.late, self.asked = late, None
            on = late if self.asked is None else self.asked
            if on != self.on:
                self.on = on
                self.apply(on)

    def ask(self, on: bool) -> None:
        self.look()
        self.asked = on
        self.look()
