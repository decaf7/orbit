"""Little answers and jobs that need no thinking: weather, timers, reminders, sums, what is playing, Wi-Fi, free space. Done and said in under a second,
with or without Claude. What she cannot do surely is refused here, and then her mind takes it."""
from __future__ import annotations

import random
import re
import subprocess
import time

SKY_AR = {"clear": "صافي", "mostly clear": "صافي تقريبا", "partly cloudy": "غيوم خفيفة", "cloudy": "غيم", "fog": "ضباب", "drizzle": "رذاذ", "light rain": "مطر خفيف", "rain": "مطر",
          "heavy rain": "مطر قوي", "light snow": "ثلج خفيف", "snow": "ثلج", "heavy snow": "ثلج قوي", "showers": "زخات مطر", "heavy showers": "زخات قوية", "thunderstorm": "عواصف رعدية", "mixed": "متقلب"}
UNITS = {"second": 1 / 60, "sec": 1 / 60, "minute": 1, "min": 1, "hour": 60, "ثانيه": 1 / 60, "ثواني": 1 / 60, "دقيقه": 1, "دقايق": 1, "دقائق": 1, "ساعه": 60, "ساعات": 60}
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "half an": .5,
         "": 1, "نص": .5, "ربع": .25, "خمس": 5, "عشر": 10}
PANES = {"wifi": "com.apple.wifi-settings-extension", "bluetooth": "com.apple.BluetoothSettings", "sound": "com.apple.Sound-Settings.extension", "display": "com.apple.Displays-Settings.extension",
         "battery": "com.apple.Battery-Settings.extension", "notification": "com.apple.Notifications-Settings.extension", "keyboard": "com.apple.Keyboard-Settings.extension", "wallpaper": "com.apple.Wallpaper-Settings.extension"}


def minutes(n: str, unit: str) -> float | None:
    """("5", "minutes") -> 5. None when the number is not one she knows."""
    n = (n or "").strip()
    many = WORDS.get(n) if n in WORDS else float(n) if re.fullmatch(r"\d{1,4}(?:\.\d+)?", n) else None
    if unit in ("دقيقتين", "ساعتين"):
        return 2.0 if unit == "دقيقتين" else 120.0
    per = UNITS.get(unit) or UNITS.get(unit.rstrip("s"))
    return many * per if many and per else None


def length(m: float, ar: bool) -> str:
    if m < 1:
        n = round(m * 60)
        return f"{n} ثانية" if ar else f"{n} seconds"
    if m >= 60 and m % 60 == 0:
        n = int(m // 60)
        return ({1: "ساعة", 2: "ساعتين"}.get(n, f"{n} ساعات" if n < 11 else f"{n} ساعة")) if ar else "an hour" if n == 1 else f"{n} hours"
    n = f"{m:g}"
    return ({"1": "دقيقة", "2": "دقيقتين"}.get(n, f"{n} دقايق" if m < 11 else f"{n} دقيقة")) if ar else "one minute" if n == "1" else f"{n} minutes"


def yours(t: str) -> str:
    """His words in her mouth: "call my mom" -> "call your mom"."""
    return re.sub(r"\b(my|i am|i'm|i|me|myself|mine)\b", lambda m: {"my": "your", "i am": "you are", "i'm": "you're", "i": "you", "me": "you", "myself": "yourself", "mine": "yours"}[m[0].lower()], t, flags=re.I)


def number(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.2f}".rstrip("0").rstrip(".")


def add(text: str, due: float) -> None:
    import options
    from promises import Promises
    Promises(options.REMINDERS).add(text, due)


def wifi(on: bool | None = None) -> bool | None:
    """Is it on; with on: switch it. None = this Mac doesn't say."""
    out = subprocess.run(["/usr/sbin/networksetup", "-listallhardwareports"], capture_output=True, text=True, timeout=4).stdout
    if not (m := re.search(r"Hardware Port: Wi-Fi\nDevice: (\w+)", out)):
        return None
    if on is not None:
        subprocess.run(["/usr/sbin/networksetup", "-setairportpower", m[1], "on" if on else "off"], capture_output=True, timeout=6)
    got = subprocess.run(["/usr/sbin/networksetup", "-getairportpower", m[1]], capture_output=True, text=True, timeout=4).stdout
    return got.strip().endswith("On") if got.strip() else None


A_TIMER = re.compile(r"(?i)\btime(?:['’]s| is) up\b|\btimer\b|\bcountdown\b|خلص الوقت|انتهى الوقت|مؤقت|تايمر")


def tell(a: dict, ar: bool, now=time.time, put=None, dice=random, box=None) -> tuple[bool, str, str]:
    """(worked, what she says, what really happened)."""
    import maclife
    what = a["what"]
    if what in ("weather", "tomorrow", "rain"):
        w = maclife.weather(a.get("city", ""), "ar" if ar else "en")
        d, sky = w["tomorrow" if a.get("day") == "tomorrow" or what == "tomorrow" else "today"], (lambda s: SKY_AR.get(s, s) if ar else s)
        late = d is w["tomorrow"]
        if what == "rain":
            n = d["rain"] or 0
            says = (f"{'بكرة' if late else 'اليوم'} احتمال المطر {n} بالمية." if ar else f"{'Probably not' if n < 30 else 'Maybe' if n < 60 else 'Looks like it'}, {n} percent chance {'tomorrow' if late else 'today'}.")
        elif late:
            says = f"بكرة من {d['low']} إلى {d['high']}، {sky(d['sky'])}." if ar else f"Tomorrow it's {d['low']} to {d['high']} degrees, {d['sky']}."
        else:
            says = f"{w['now']} {'درجات' if 3 <= abs(w['now']) <= 10 else 'درجة'} في {w['city']} الحين، {sky(w['sky'])}. أعلى شي اليوم {d['high']}." if ar else f"{w['now']} degrees in {w['city']}, {w['sky']}. Up to {d['high']} today."
        return True, says, str(w)
    if what == "playing":
        p = maclife.now_playing()
        if not p:
            return True, "ما فيه شي شغال الحين." if ar else "Nothing's playing right now.", "no player has anything"
        by = p.get("artist") or ""
        return True, f"{p['title']}" + ((f"، {by}." if ar else f" by {by}.") if by else "."), str(p)
    if what == "space":
        f = maclife.facts()
        if not f.get("free_gb"):
            return False, "", "macOS does not say how much is free"
        return True, f"باقي لك {f['free_gb']} قيقا من {f['total_gb']}." if ar else f"{f['free_gb']} gigabytes free, out of {f['total_gb']}.", str(f)
    if what == "wifi":
        want = a.get("on")
        got = wifi(want)
        if got is None or want is not None and got != want:
            return False, "", "the Wi-Fi switch did not answer"
        if ar:
            return True, ("الواي فاي شغال." if got else "الواي فاي طافي."), f"Wi-Fi {'on' if got else 'off'}"
        return True, ("Wi-Fi's on." if got else "Wi-Fi's off."), f"Wi-Fi {'on' if got else 'off'}"
    if what == "timer":
        m, about = a["minutes"], a.get("about", "")
        long = length(m, ar)
        say = (f"تذكير: {about}." if ar else f"Reminder: {yours(about)}.") if about else f"خلص الوقت، {long}." if ar else f"Time's up. That was {long}."
        (put or add)(say, now() + m * 60)
        if ar:
            return True, f"تمام، بذكرك بعد {long}." if about else f"حطيت مؤقت {long}.", f"set: “{say}” in {m:g} min"
        return True, f"Okay, I'll remind you in {long}." if about else f"Timer's on, {long}.", f"set: “{say}” in {m:g} min"
    if what in ("timer_off", "timer_left"):
        from promises import Promises
        import options
        p = box or Promises(options.REMINDERS)
        waits = [r for r in p.list() if r["due"] > now()]
        on = [r for r in waits if A_TIMER.search(r["text"]) and not r.get("every")]      # her mind sets some too, in its own words
        if not on and waits:                    # maybe he means one of these: "no timer is on" would be wrong
            return False, "", "no timer by that name, but these reminders wait: " + "; ".join(f"due {time.strftime('%H:%M', time.localtime(r['due']))} “{r['text']}”" for r in waits[:6])
        if not on:
            return True, "ما فيه مؤقت شغال." if ar else "There's no timer on.", "no timer is running"
        if what == "timer_left":
            left = [length(max(1, round((r["due"] - now()) / 60)) if r["due"] - now() >= 60 else max(1, round(r["due"] - now())) / 60, ar) for r in on]
            return True, (f"باقي {left[0]}." if ar else f"{left[0][0].upper()}{left[0][1:]} left.") if len(on) == 1 else "، ".join(left) + "." if ar else f"{len(on)} timers: " + ", ".join(left) + " left.", f"{len(on)} running"
        if len(on) > 1:
            return False, "", f"{len(on)} timers are running, so it is not clear which one: " + "; ".join(f"due {time.strftime('%H:%M:%S', time.localtime(r['due']))} “{r['text']}”" for r in on)
        gone = p.drop(p.key(on[0]))
        return gone, ("لغيت المؤقت." if ar else "Timer's off.") if gone else "", "the timer is gone" if gone else "the timer could not be removed"
    if what == "sum":
        return True, f"{number(a['is'])}." if ar else f"That's {number(a['is'])}.", f"{a.get('of', '')} = {a['is']}"
    if what == "coin":
        side = dice.choice((0, 1))
        return True, ("صورة." if side else "كتابة.") if ar else ("Heads." if side else "Tails."), "a coin"
    if what == "number":
        n = dice.randint(a["low"], a["high"])
        return True, f"{n}.", "a number"
    return False, "", f"no such thing to tell: {what}"


def pane(name: str) -> bool:
    return subprocess.run(["open", "x-apple.systempreferences:" + PANES[name]], capture_output=True, timeout=6).returncode == 0
