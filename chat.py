"""One person's chat in one step, with the words written in its box. Nothing is sent from here: sending stays its own step,
with the two seconds in which "stop" still catches it. It types only after it has seen that the right chat is open.
"""
from __future__ import annotations

import difflib
import re
import urllib.parse

from spotify import _words

APPS = {"whatsapp": "WhatsApp", "واتساب": "WhatsApp", "واتس": "WhatsApp", "discord": "Discord", "ديسكورد": "Discord"}


def number(phone: str) -> str:
    """As WhatsApp wants it: only digits, with the country. A Saudi number may be saved without it. "" when it is not a full number."""
    phone = phone.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    d = re.sub(r"\D", "", phone)
    if phone.strip().startswith("+"):
        return d if 8 <= len(d) <= 15 else ""
    if d.startswith("00"):
        return d[2:] if len(d) >= 10 else ""
    if re.fullmatch(r"05\d{8}", d):
        return "966" + d[1:]
    return d if re.fullmatch(r"9665\d{8}", d) else ""


def is_him(name: str, title: str) -> bool:
    """Every word of the name stands in the title, letter for letter but for one slip in a long name. Never by sound alone: محمد sounds
    like Mohammed and like Mahmoud, and a message to the wrong person is worse than a slow answer."""
    want, has = _words(name), _words(title)
    same = lambda a, b: a == b or min(len(a), len(b)) >= 6 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.9       # noqa: E731
    return bool(want) and all(any(same(w, x) for x in has) for w in want)


def _flat(t: str) -> str:
    return re.sub(r"[\s\ufeff\u200b\u200e\u200f\u202a-\u202e]+", "", t or "")


class Chat:
    """hands: contacts(name), open(target) -> (ok, said), key(keys) -> pressed, type(text) -> (ok, said), title(), field() -> (role, label, text),
    wait(s); for WhatsApp pick(name) -> (ok, said), focus_message(); for Discord listed() -> [(name, id, row)], press(row), home(), focus_box(),
    and found() -> (what stands in its search or None, first hit, all hits)."""

    pressed = False

    def __init__(self, hands) -> None:
        self.h = hands

    def _until(self, true, seconds: float) -> bool:
        for _ in range(int(seconds / 0.05)):
            if true():
                return True
            self.h.wait(0.05)
        return bool(true())

    def open(self, person: str, app: str = "", text: str = "") -> tuple[bool, str]:
        person, app = person.strip().lstrip("@"), APPS.get(app.strip().lower(), app.strip() or "WhatsApp")
        if not person:
            return False, "Say whose chat."
        if app == "WhatsApp":
            return self._whatsapp(person, text)
        if app == "Discord":
            return self._discord(person, text)
        return False, f"This works for WhatsApp and Discord. Open {app} and do it by hand."

    def _whatsapp(self, person: str, text: str) -> tuple[bool, str]:
        people = self.h.contacts(person)
        same = [p for p in people if (p["name"] or p["org"] or "").strip().lower() == person.lower()]
        found = {n: p["name"] or p["org"] for p in same or people for x in p["phones"] if (n := number(x))}
        # no number in the contacts: the name may still be in WhatsApp's own list of chats
        if not found and hasattr(self.h, "pick"):
            return self._picked(person, text)
        if len(found) != 1:
            many = "; ".join(f"{who} +{n}" for n, who in list(found.items())[:5])
            return False, (f"Nothing opened. Several numbers fit: {many}. Ask which one." if many else
                           f"Nothing opened: no full number for “{person}” in his contacts. Open WhatsApp and press the name in its list of chats: press_text(“{person}”).")
        (num, who), = found.items()
        who += "" if is_him(person, who) else f" (he said “{person}”: be sure it is the same person)"
        ok, said = self.h.open(f"whatsapp://send?phone={num}" + ("&text=" + urllib.parse.quote(text) if text else ""))
        if not ok:
            return False, said
        if not text:
            return True, f"{who}'s WhatsApp chat is opening."
        if self._until(lambda: _flat(text) in _flat(self.h.field()[2]), 8.0):
            return True, f"In {who}'s WhatsApp chat, written and not sent. When he ordered it sent: check the name, then press Return."
        return False, f"{who}'s chat was asked for, but the words can't be seen in its box yet. Look before anything else; don't type them twice."

    def _picked(self, person: str, text: str) -> tuple[bool, str]:
        ok, said = self.h.pick(person)
        if not ok:
            return False, said
        if not text:
            return True, f"{person}'s WhatsApp chat was pressed in the list."
        if not self._until(lambda: self._is_box(self.h.field()), 1.5):
            self.h.focus_message()
            if not self._until(lambda: self._is_box(self.h.field()), 1.5):
                return False, f"{person}'s chat was pressed, but its box doesn't have the keyboard. Press the box, then type."
        if _flat(self.h.field()[2]):
            return False, f"{person}'s chat is open, but something is already written in its box. Nothing was changed: ask him."
        ok, said = self.h.type(" ".join(text.split()))
        return (True, f"{person}'s chat was pressed in WhatsApp's list and the words are written, not sent. Read the name at the top before you press Return, and only when he ordered it sent.") if ok else (False, said)

    @staticmethod
    def _is_box(f: tuple) -> bool:
        """The place where a message is written, not a search field. Judged from one single look: between two the keyboard may have moved."""
        return f[0] == "AXTextArea" and "search" not in f[1].lower() and "switcher" not in f[1].lower()

    def _is_search(self, f: tuple, holds: str = "") -> bool:
        """Surely a search field: it can be read, it is no message box, and it holds exactly this."""
        return bool(f[0]) and not self._is_box(f) and _flat(f[2]).lower() == _flat(holds).lower()

    def _from_list(self, person: str) -> str:
        """Clicks the person in Discord's list of chats. "" when the click was made or nobody there fits, else what is unclear."""
        rows = self.h.listed()
        if not rows and self.h.home():
            self._until(lambda: bool(self.h.listed()), 2.0)
            rows = self.h.listed()
        fit = [r for r in rows if is_him(person, r[0])]
        fit = [r for r in fit if _flat(r[0]).lower() == _flat(person).lower()] or fit
        if len({r[1] for r in fit}) > 1:
            return f"Several chats fit: {', '.join(r[0] for r in fit[:5])}. Nothing was opened. Ask him which one."
        self.pressed = bool(fit) and self.h.press(fit[0][2])
        return ""

    def _from_search(self, person: str) -> str:
        if self.pressed:
            return ""
        no = "Discord's quick search didn't open, so nothing was typed. Look, and open the chat by hand."
        typed = lambda: self.h.found()[0]                                          # noqa: E731
        for _ in range(4):                              # just started, it shows its window before it listens to the keys
            if typed() is not None:
                break
            if not self.h.key("super+k"):
                return no
            self._until(lambda: typed() is not None, 1.5)
        # In a message box these letters and the Return would be a message to somebody: so only into the empty search itself.
        if typed() != "" or not self._is_search(self.h.field()):
            return no
        ok, _ = self.h.type("@" + person)               # "@": only people, no channels
        want = _flat("@" + person)
        if not ok or not self._until(lambda: _flat(typed() or "") == want and bool(self.h.found()[1]), 2.0):
            self.h.key("Escape")
            return "Discord's quick search didn't take the name; nothing was sent. Open the chat by hand."
        self.h.wait(0.35)
        value, first, rows = self.h.found()
        same = [r for r in dict.fromkeys(rows) if _flat(r.split(", ")[0]).lower() == _flat(person).lower()]
        if len(same) > 1:                               # several people can have the same name there
            self.h.key("Escape")
            return f"Not in his list of chats, and several people have that name: {'; '.join(r.split(', ')[-1] for r in same[:5])}. Nothing was opened. Ask him which one."
        # looked at again right before the Return
        if _flat(value or "") != want or not is_him(person, first.split(", ")[0]):
            self.h.key("Escape")
            return f"The search shows “{first[:60]}” first, which is not surely {person}. Nothing was opened. Ask him how the name is written there."
        return "" if self.h.key("Return") else "Another app came to the front, so Return was not pressed. Look."

    def _discord(self, person: str, text: str) -> tuple[bool, str]:
        ok, said = self.h.open("Discord")
        if not ok and "no window of it" not in said:
            return False, said
        up = lambda: len(self.h.title()) > len(" - Discord") and self.h.title().endswith(" - Discord")   # noqa: E731  no name while it loads
        # it may still be starting or updating itself, or have come up behind another window
        if not self._until(up, 8.0) and not up():
            self.h.open("Discord")
        if not self._until(up, 17.0):
            return False, "Discord is still starting or updating; nothing was typed. Try again in a moment."
        self.pressed = False
        there = lambda: self.h.title().startswith("@") and is_him(person, self.h.title().rsplit(" - ", 1)[0])      # noqa: E731
        if not there():
            said = self._from_list(person) or self._from_search(person)
            if said:
                return False, said
            if not self._until(there, 3.0):
                return False, f"Discord now shows “{self.h.title()[:60]}”, which is not surely {person}. Nothing was written. If the name is spelled another way there, call again with that spelling."
        if not text:
            return True, f"{person}'s Discord chat is open."
        seen = [("", "", "")]
        def ready() -> bool:
            seen[0] = self.h.field()
            return self._is_box(seen[0])
        who = lambda: self.h.title().rsplit(" - ", 1)[0].lstrip("@")               # noqa: E731
        if not self._until(ready, 0.6) and there():
            self.h.focus_box()
        if not self._until(ready, 1.5):
            return False, f"{person}'s chat is open, but its box doesn't have the keyboard. Press the box, then type."
        box = seen[0]
        if not self._until(there, 0.2):
            return False, f"{person}'s chat was open, but the keyboard moved. Nothing was written. Look."
        if _flat(box[2]):                              # an empty box in Discord holds one invisible character
            return False, f"{person}'s chat is open, but something is already written in its box. Nothing was changed: ask him."
        ok, said = self.h.type(" ".join(text.split()))              # a new line would be a Return, and that sends
        return (True, f"In the Discord chat with “{who() or person}”, written and not sent. When he ordered it sent: press Return.") if ok else (False, said)
