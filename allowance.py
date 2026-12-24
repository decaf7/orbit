"""How much of Dev's Claude plan is used: written notes at 80 % and 95 %, and a warning before a big job that may not
finish. The numbers come with every answer; nothing extra is asked. Times are those of the Mac's own clock."""
from __future__ import annotations

import datetime as dt
import re
import time

HERE = None      # the time zone: the Mac's own
STEPS = (0.95, 0.80)
WINDOWS = {"five_hour": ("5-hour", "حد الخمس ساعات"), "seven_day": ("weekly", "حد الأسبوع")}
# What one big job takes of each window until real ones have been measured. Cautious guesses.
COST = {"five_hour": 0.12, "seven_day": 0.02}
BIG = re.compile(r"(?i)\b(?:video|film|movie|animation|paint|draw|drawing|painting|song|album|website|web ?site|app|game|presentation|slides|research|report|"
                 r"book|translate (?:the|this) (?:whole|book|document)|organi[sz]e (?:all|my))\b|فيديو|فلم|فيلم|ارسم|رسمة|لوحة|موقع|عرض تقديمي|بحث عن|تقرير|كتاب|لعبة|اغنية|أغنية")
MAKE = re.compile(r"(?i)\b(?:make|create|build|write|design|paint|draw|do|edit|generate|translate|organi[sz]e|research|prepare|compose)\b|سو[يّ]|صمم|اكتب|ارسم|ابن[يِ]|جهز|رتب|ترجم|ابحث|ابغى|أبغى|أبي|ابي")


def when(ts: float, arabic: bool, now: float) -> str:
    """"today at 6:50 PM", "Saturday at 5:00 AM", by the Mac's own clock."""
    t, n = dt.datetime.fromtimestamp(ts, HERE), dt.datetime.fromtimestamp(now, HERE)
    clock, days = t.strftime("%I:%M").lstrip("0"), (t.date() - n.date()).days
    if arabic:
        day = {0: "اليوم", 1: "بكرة"}.get(days) or "يوم " + ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")[t.weekday()]
        return f"{day} الساعة {clock} {'ص' if t.hour < 12 else 'م'}"
    day = {0: "today", 1: "tomorrow"}.get(days) or t.strftime("%A" if days < 7 else "%A %-d %B")
    return f"{day} at {clock} {'AM' if t.hour < 12 else 'PM'}"


class Allowance:
    def __init__(self, note, load=lambda: {}, save=lambda d: None, now=time.time) -> None:
        """note(key, text, kind, secs) writes beside the orb. load/save: what he was already told, so that a restart
        does not repeat it."""
        self.note, self.save, self.now = note, save, now
        self.used: dict[str, tuple[float, float]] = {}      # window -> (share used, when it resets)
        self.told = {k: tuple(v) for k, v in (load() or {}).items()}      # window -> (the reset it was about, step)
        self.job: dict[str, float] | None = None
        self.cost = dict(COST)

    def look(self, limits: dict, resets: dict) -> None:
        now, was = self.now(), dict(self.told)
        for w in WINDOWS:
            u, r = limits.get(w), resets.get(w)
            if isinstance(u, (int, float)) and isinstance(r, (int, float)):
                self.used[w] = (u / 100 if u > 1.5 else float(u), float(r))
        for w, (u, r) in list(self.used.items()):
            told = self.told.get(w)
            if told and (now >= told[0] or r > told[0] + 600 and u < STEPS[-1]):       # a new window has begun
                del self.told[w]
                self.note("use-" + w, {"en": f"Your {WINDOWS[w][0]} Claude limit has reset.", "ar": f"رجع لك {WINDOWS[w][1]} كامل."}, "good", 8.0)
                told = None
            if now >= r:
                del self.used[w]                    # old numbers say nothing about the new window
                continue
            step = next((s for s in STEPS if u >= s), None)
            if step and (not told or step > told[1]):
                self.told[w] = (r, step)
                self.note("use-" + w, self.words(w), "problem" if step == STEPS[0] else "info", 0.0 if step == STEPS[0] else 30.0)
        if self.told != was:
            self.save({k: list(v) for k, v in self.told.items()})

    def words(self, w: str) -> dict:
        u, r = self.used[w]
        return {"en": f"{int(u * 100)}% of your {WINDOWS[w][0]} Claude limit is used. It resets {when(r, False, self.now())}.",
                "ar": f"استخدمت {int(u * 100)}٪ من {WINDOWS[w][1]}. يرجع {when(r, True, self.now())}."}

    # ---- big jobs ----
    warned = None
    STEPWISE = "[His Claude allowance may run out during this job; he can read that beside you. Work in steps that are useful by themselves and save each one.]"

    @staticmethod
    def big(text: str) -> bool:
        return bool(BIG.search(text) and MAKE.search(text))

    def before(self, text: str) -> str:
        """He asks for something big. "" = enough left; otherwise it is written beside her, and this is for her mind."""
        if not self.big(text):
            return ""
        self.job = {w: u for w, (u, r) in self.used.items() if r > self.now()}
        short = [w for w, u in self.job.items() if u + self.cost[w] > 1.0]
        if not short:
            return ""
        w = max(short, key=lambda k: self.used[k][1])       # the one that takes longest to come back
        t = self.words(w)
        if self.warned == (w, int(self.used[w][0] * 20)):       # the same words at every drawing: once for each 5 % is enough
            return self.STEPWISE
        self.warned = (w, int(self.used[w][0] * 20))
        self.note("use-job", {"en": "This job may stop partway. " + t["en"], "ar": "ممكن يوقف الشغل في النص. " + t["ar"]}, "problem", 40.0)
        return self.STEPWISE

    def after(self) -> None:
        """The job is over: what it really took makes the next warning better."""
        if self.job:
            for w, u in self.job.items():
                took = self.used.get(w, (u, 0))[0] - u
                if took > 0.005:
                    self.cost[w] = min(0.5, max(took, 0.6 * self.cost[w] + 0.4 * took))
        self.job = None
