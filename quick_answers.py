"""Small answers and jobs that need no thinking: weather, timers, reminders, sums, what is playing, Wi-Fi, free space.
They work with or without Claude. What is not certain is refused here, and then her mind takes it.
"""
from __future__ import annotations

import datetime as dt
import random
import re
import subprocess
import time

SKY_AR = {"clear": "صافي", "mostly clear": "صافي تقريبا", "partly cloudy": "غيوم خفيفة", "cloudy": "غيم", "fog": "ضباب", "drizzle": "رذاذ", "light rain": "مطر خفيف", "rain": "مطر",
          "heavy rain": "مطر قوي", "light snow": "ثلج خفيف", "snow": "ثلج", "heavy snow": "ثلج قوي", "showers": "زخات مطر", "heavy showers": "زخات قوية", "thunderstorm": "عواصف رعدية", "mixed": "متقلب"}
UNITS = {"second": 1 / 60, "sec": 1 / 60, "minute": 1, "min": 1, "hour": 60, "ثانيه": 1 / 60, "ثواني": 1 / 60, "دقيقه": 1, "دقايق": 1, "دقائق": 1, "ساعه": 60, "ساعات": 60}
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "half an": .5,
         "": 1, "نص": .5, "ربع": .25, "خمس": 5, "عشر": 10}
PANES = {"camera": "com.apple.preference.security?Privacy_Camera", "microphone": "com.apple.preference.security?Privacy_Microphone", "recording": "com.apple.preference.security?Privacy_ScreenCapture",      # the first three: who may use them
         "wifi": "com.apple.wifi-settings-extension", "bluetooth": "com.apple.BluetoothSettings", "sound": "com.apple.Sound-Settings.extension", "display": "com.apple.Displays-Settings.extension",
         "privacy": "com.apple.settings.PrivacySecurity.extension", "focus": "com.apple.Focus-Settings.extension", "accessibility": "com.apple.Accessibility-Settings.extension",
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


_HOURS = {w: i % 12 + 1 for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve وحده ثنتين ثلاث اربع خمس ست سبع ثمان تسع عشر احدعش اثنعش".split())} | {"واحده": 1}


def at_clock(said: str, part: str = "", day: str = "", more: str = "", wake: bool = False, now: dt.datetime | None = None) -> str:
    """"5:30" + "pm" + "tomorrow" -> "2026-12-28 17:30"; "" when it can't be. part: morning or evening, day: today, tomorrow or neither.
    Without a part, waking up is in the morning and anything else the next time in the day that the clock shows this. She says the time back, so a wrong guess is heard."""
    now = now or dt.datetime.now()
    h, _, m = {"noon": "12", "midnight": "0"}.get(said, str(_HOURS.get(said, said))).replace(".", ":").partition(":")
    h, m = int(h), int(m or 0)
    m += 30 if "نص" in more else 15 if "ربع" in more and "الا" not in more else -15 if "الا" in more else 0
    fixed = said in ("noon", "midnight") or h > 12 or h == 0
    late, early = re.search(r"p\.?m|afternoon|evening|night|ظهر|عصر|مغرب|عشا|مسا|ليل", f"{part} {day}"), re.search(r"\ba\.?m|morning|صبح|صباح|فجر", part)
    if h > 23 or m > 59:
        return ""
    if not fixed and (late or early):
        h, fixed = (h % 12 + (12 if late and not (h == 12 and re.search(r"night|ليل", f"{part} {day}")) else 0)), True
    tomorrow, today = re.search(r"tomorrow|بكر", day), re.search(r"today|tonight|اليوم", day) or re.search(r"tonight|this ", part)
    if not fixed and (wake or tomorrow):
        h, fixed = (h % 12 if wake or 7 <= h < 12 else h % 12 + 12), True
    midnight = dt.datetime.combine(now.date(), dt.time())
    days = [1] if tomorrow else [0] if today else [0, 1]
    for t in sorted(midnight + dt.timedelta(d, 3600 * x + 60 * m) for d in days for x in ([h] if fixed else [h % 12, h % 12 + 12])):
        if t > now and (fixed or 7 <= t.hour < 23):
            return t.strftime("%Y-%m-%d %H:%M")
    return ""


def spoken(t: dt.datetime, ar: bool, now: dt.datetime | None = None) -> str:
    """"5:30 PM tomorrow"."""
    far = t.date() != (now or dt.datetime.now()).date()
    clock = f"{t.hour % 12 or 12}" + (f":{t.minute:02d}" if t.minute else "")
    if ar:
        return f"{clock} {'بالليل' if t.hour < 4 or t.hour >= 20 else 'الصبح' if t.hour < 12 else 'الظهر' if t.hour < 15 else 'العصر' if t.hour < 18 else 'المغرب'}" + (" بكرة" if far else "")
    return f"{clock} {'AM' if t.hour < 12 else 'PM'}" + (" tomorrow" if far else "")


def yours(t: str) -> str:
    """The user's words in her mouth: "call my mom" -> "call your mom"."""
    return re.sub(r"\b(my|i am|i'm|i|me|myself|mine)\b", lambda m: {"my": "your", "i am": "you are", "i'm": "you're", "i": "you", "me": "you", "myself": "yourself", "mine": "yours"}[m[0].lower()], t, flags=re.I)


# ---- how it is now: only read, nothing is changed -----------------------------------------------------------------------
def _volume_now(a, ar):
    import actions
    ok, out = actions._osa('set s to (get volume settings)\nreturn (output volume of s as text) & "," & (output muted of s)')
    level, _, muted = out.partition(",")
    if not ok or not level.strip().isdigit():
        return False, "", "these speakers don't tell their volume"
    if muted.strip() == "true":
        return True, f"الصوت مكتوم، وهو على {level.strip()} بالمية." if ar else f"It's muted, at {level.strip()} percent.", out
    return True, f"الصوت على {level.strip()} بالمية." if ar else f"The volume's at {level.strip()} percent.", out


def _brightness_now(a, ar):
    import ctypes
    import actions
    import Quartz
    try:
        ds, now = actions._private("DisplayServices"), ctypes.c_float()
        if ds.DisplayServicesGetBrightness(ctypes.c_uint32(Quartz.CGMainDisplayID()), ctypes.byref(now)):
            return False, "", "this screen doesn't tell its brightness"
    except (OSError, AttributeError) as e:
        return False, "", str(e)
    n = round(now.value * 100)
    return True, f"الإضاءة على {n} بالمية." if ar else f"The brightness is at {n} percent.", f"brightness {n}"


def memory_now() -> tuple[int, int]:
    """(percent of the memory that is free to use, gigabytes built in), as macOS counts it. (-1, 0) when it doesn't say."""
    import ctypes
    libc, level, size = ctypes.CDLL(None), ctypes.c_int(-1), ctypes.c_uint64(0)
    for name, box in ((b"kern.memorystatus_level", level), (b"hw.memsize", size)):
        if libc.sysctlbyname(name, ctypes.byref(box), ctypes.byref(ctypes.c_size_t(ctypes.sizeof(box))), None, 0):
            return -1, 0
    return level.value, round(size.value / 2 ** 30)


def _memory(a, ar):
    free, total = memory_now()
    if free < 0:
        return False, "", "macOS does not say how much memory is free"
    gb = round(free * total / 100)
    return True, f"فاضي حوالي {free} بالمية من الذاكرة، يعني {gb} قيقا من {total}." if ar else f"About {free} percent of the memory is free, {gb} of {total} gigabytes.", f"{free}% of {total} GB"


def _tab_count(a, ar):
    import actions
    front = actions._name(actions.front_pid())
    name = front if front in actions.CHROMIUM | {"Safari"} else actions.default_browser().name
    if name not in actions.CHROMIUM | {"Safari"} or not actions.running(name) or not (tabs := actions._tabs_of(name)):
        return False, "", f"{name} did not give its tabs"
    n, w = len(tabs), len({t[0] for t in tabs})
    if ar:
        return True, ("تبويب واحد" if n == 1 else "تبويبين" if n == 2 else f"{n} {'تبويبات' if n < 11 else 'تبويب'}") + f" في {name}" + (f"، في {w} نوافذ" if w > 2 else "، في نافذتين" if w == 2 else "") + ".", f"{n} tabs"
    return True, f"{n} tab{'s' * (n > 1)} in {name}" + (f", in {w} windows" if w > 1 else "") + ".", f"{n} tabs"


def clipboard() -> tuple[str, bool, str]:
    """(the text on it, marked as secret by the app that put it there, what else it is: "picture", "files", "")."""
    from AppKit import NSPasteboard, NSPasteboardTypeString
    board = NSPasteboard.generalPasteboard()
    kinds = [str(t) for t in board.types() or []]
    return (str(board.stringForType_(NSPasteboardTypeString) or ""), any("Concealed" in t for t in kinds),
            "files" if "public.file-url" in kinds else "picture" if any(t in ("public.png", "public.tiff", "public.jpeg") for t in kinds) else "")


def _clipboard(a, ar):
    from memory import is_secret
    text, hidden, other = clipboard()
    if hidden or text and is_secret(text):               # it may be said aloud, but never gets into the log
        return True, "شكله كلمة سر أو رقم خاص، فما راح أقراه بصوت." if ar else "It looks like a password or a private number, so I won't read it out.", "something private is on the clipboard"
    if other == "files":
        return True, f"ملف: {text.strip()[:80]}." if ar and text else "ملف." if ar else f"A file: {text.strip()[:80]}." if text else "A file.", "a file is on the clipboard"
    text = " ".join(text.split())
    if not text:
        return True, ("صورة." if other else "الحافظة فاضية.") if ar else "A picture." if other else "The clipboard's empty.", other or "empty"
    short = text if len(text) <= 200 else text[:200].rsplit(" ", 1)[0] + ("، وفيه زيادة" if ar else ", and it goes on")
    return True, f"{'مكتوب' if ar else 'It says'}: {short.rstrip('.')}.", f"{len(text)} letters on the clipboard"


def _this_one(a, ar):
    import actions
    name = actions._name(actions.front_pid())
    return (True, f"هذا {name}." if ar else f"This is {name}.", name) if name else (False, "", "no app is in front")


READINGS = {"volume": _volume_now, "brightness": _brightness_now, "memory": _memory, "tabs": _tab_count, "clipboard": _clipboard, "this_app": _this_one}


def number(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.2f}".rstrip("0").rstrip(".")


# ---- the time in a city, days and dates, a measure in another one ------------------
_MORE_CITIES = {"riyadh": "Asia/Riyadh", "jeddah": "Asia/Riyadh", "mecca": "Asia/Riyadh", "makkah": "Asia/Riyadh", "medina": "Asia/Riyadh", "dammam": "Asia/Riyadh", "abu dhabi": "Asia/Dubai", "doha": "Asia/Qatar", "san francisco": "America/Los_Angeles",
                "washington": "America/New_York", "boston": "America/New_York", "miami": "America/New_York", "houston": "America/Chicago", "dallas": "America/Chicago", "seattle": "America/Los_Angeles", "las vegas": "America/Los_Angeles",
                "beijing": "Asia/Shanghai", "mumbai": "Asia/Kolkata", "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "barcelona": "Europe/Madrid", "milan": "Europe/Rome", "munich": "Europe/Berlin", "frankfurt": "Europe/Berlin", "geneva": "Europe/Zurich",
                "manchester": "Europe/London", "alexandria": "Africa/Cairo", "marrakech": "Africa/Casablanca", "bali": "Asia/Makassar", "osaka": "Asia/Tokyo", "la": "America/Los_Angeles", "nyc": "America/New_York", "england": "Europe/London", "france": "Europe/Paris", "germany": "Europe/Berlin", "italy": "Europe/Rome", "india": "Asia/Kolkata"}
_AR_CITIES = {"الرياض": "riyadh", "جده": "jeddah", "مكه": "mecca", "المدينه": "medina", "الدمام": "dammam", "دبي": "dubai", "ابوظبي": "abu dhabi", "ابو ظبي": "abu dhabi", "الدوحه": "doha", "الكويت": "kuwait", "المنامه": "bahrain", "مسقط": "muscat", "القاهره": "cairo", "مصر": "cairo",
              "بيروت": "beirut", "عمان": "", "بغداد": "baghdad", "دمشق": "damascus", "اسطنبول": "istanbul", "تركيا": "istanbul", "لندن": "london", "باريس": "paris", "برلين": "berlin", "مدريد": "madrid", "برشلونه": "barcelona", "روما": "rome", "ميلان": "milan", "موسكو": "moscow",
              "نيويورك": "new york", "لوس انجلوس": "los angeles", "واشنطن": "washington", "تورنتو": "toronto", "طوكيو": "tokyo", "اليابان": "tokyo", "بكين": "beijing", "سيدني": "sydney", "سنغافوره": "singapore", "كوالالمبور": "kuala lumpur", "سيول": "seoul", "الهند": "india"}
_MONTHS = {w: i for i, ws in enumerate(("january jan يناير", "february feb فبراير", "march mar مارس", "april apr ابريل", "may مايو", "june jun يونيو", "july jul يوليو", "august aug اغسطس", "september sep sept سبتمبر", "october oct اكتوبر", "november nov نوفمبر", "december dec ديسمبر"), 1) for w in ws.split()}
# unit: (what it measures, how many of the base, its word, its Arabic word)
MEASURES = {w: row for ws, row in ((("kilometers", "kilometer", "kilometres", "km", "كيلومتر", "كيلو متر"), ("way", 1000, "kilometers", "كيلومتر")), (("miles", "mile", "ميل", "اميال"), ("way", 1609.344, "miles", "ميل")), (("meters", "meter", "metres", "متر", "امتار"), ("way", 1, "meters", "متر")),
         (("feet", "foot", "ft", "قدم", "اقدام"), ("way", .3048, "feet", "قدم")), (("inches", "inch", "انش", "بوصه"), ("way", .0254, "inches", "إنش")), (("centimeters", "centimeter", "centimetres", "cm", "سنتي", "سنتيمتر", "سم"), ("way", .01, "centimeters", "سنتيمتر")),
         (("kilograms", "kilogram", "kilos", "kilo", "kg", "كيلوغرام", "كيلوجرام"), ("weight", 1, "kilograms", "كيلوغرام")), (("pounds", "pound", "lbs", "رطل", "باوند"), ("weight", .45359237, "pounds", "باوند")), (("grams", "gram", "غرام", "جرام"), ("weight", .001, "grams", "غرام")),
         (("celsius", "centigrade", "مئويه", "سيليزي"), ("heat", 1, "degrees Celsius", "درجة مئوية")), (("fahrenheit", "فهرنهايت"), ("heat", 0, "degrees Fahrenheit", "درجة فهرنهايت"))) for w in ws}
_zones: dict = {}


def zone(city: str) -> str:
    """"tokyo" -> "Asia/Tokyo"; "" for a place it doesn't know."""
    if not _zones:
        import zoneinfo
        _zones.update({z.rsplit("/", 1)[-1].replace("_", " ").lower(): z for z in sorted(zoneinfo.available_timezones()) if re.match(r"(?:Asia|Europe|Africa|America|Australia|Pacific|Atlantic)/[^/]+$", z)} | {k.lower(): k for k in ("Japan", "Egypt", "Turkey", "Singapore")} | _MORE_CITIES)
    return _zones.get(_AR_CITIES.get(city, city), "")


def day_named(month: str, day: str, year: str = "", now: dt.datetime | None = None) -> str:
    """"march", "3" -> the next 3 March, "2027-03-03"; "" when there is no such day."""
    today = (now or dt.datetime.now()).date()
    for y in ([int(year)] if year else [today.year, today.year + 1]):
        try:
            d = dt.date(y, _MONTHS[month], int(day))
        except (KeyError, ValueError):
            return ""
        if year or d >= today:
            return d.isoformat()
    return ""


def turned(x: float, a: str, b: str) -> float | None:
    """x of a in b; None when they measure different things."""
    (kind, one, *_), (other, two, *_) = MEASURES[a], MEASURES[b]
    if kind != other or MEASURES[a] == MEASURES[b]:
        return None
    return (x * 9 / 5 + 32 if one else (x - 32) * 5 / 9) if kind == "heat" else x * one / two


def _there(a, ar, now):
    import zoneinfo
    here = dt.datetime.fromtimestamp(now())
    t = dt.datetime.fromtimestamp(now(), zoneinfo.ZoneInfo(a["zone"])).replace(tzinfo=None)
    off = (t.date() - here.date()).days
    day = "" if not off else (" بكرة" if off > 0 else " أمس") if ar else " tomorrow" if off > 0 else " yesterday"
    clock = spoken(t, ar, t) + day
    return True, f"الساعة {clock} في {re.sub('ه$', 'ة', a['city'])}." if ar else f"It's {clock} in {a['city'].title() if len(a['city']) > 3 else a['city'].upper()}.", a["zone"]


def _day(a, ar, now):
    d, today = dt.date.fromisoformat(a["day"]), dt.datetime.fromtimestamp(now()).date()
    n, name = (d - today).days, ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")[d.weekday()] if ar else f"{d:%A}"
    if a.get("count"):
        if ar:
            return True, ("اليوم." if not n else "بكرة." if n == 1 else f"باقي {'يومين' if n == 2 else f'{n} أيام' if n < 11 else f'{n} يوم'}، ويصير {name}."), f"{n} days"
        return True, "That's today." if not n else "That's tomorrow." if n == 1 else f"{n} days, it's a {name}.", f"{n} days"
    return True, (f"{name}." if d.year == today.year else f"{name}، سنة {d.year}.") if ar else f"A {name}." if d.year == today.year else f"A {name}, in {d.year}.", a["day"]


def _unit(a, ar, now):
    x = turned(a["x"], a["from"], a["to"])
    return True, f"{number(round(x, 2 if abs(x) < 10 else 1))} {MEASURES[a['to']][3 if ar else 2]}.", f"{a['x']} {a['from']} = {x} {a['to']}"


SMALL = {"city": _there, "day": _day, "unit": _unit}


def add(text: str, due: float, before: float = 0) -> None:
    import options
    from promises import Promises
    Promises(options.REMINDERS).add(text, due, before=before)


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
    if what in ("note", "notes", "files", "file", "leave"):
        import offline
        return offline.do(a, ar)
    if what in HIS:
        return HIS[what](a, ar, now, box)
    if what == "at":
        t, about = dt.datetime.strptime(a["at"], "%Y-%m-%d %H:%M"), a.get("about", "")
        clock, short = spoken(t, ar, dt.datetime.fromtimestamp(now())), spoken(t, ar, t)
        say = (f"تذكير، قلت لي: {about}." if ar and a.get("quote") else f"تذكير: {about}." if ar else f"Reminder: {yours(about)}.") if about else f"الساعة {short}، هذا المنبه." if ar else f"It's {short}. That's your alarm."
        (put or add)(say, t.timestamp(), *(() if about else (-1,)))          # an alarm has no "almost time" before it
        if ar:
            return True, f"تمام، بذكرك الساعة {clock}." if about else f"حطيت المنبه الساعة {clock}.", f"set: “{say}” at {a['at']}"
        return True, f"Okay, I'll remind you at {clock}." if about else f"Alarm's set for {clock}.", f"set: “{say}” at {a['at']}"
    if what == "agenda":
        late = a.get("day") == "tomorrow"
        start = dt.datetime.combine(dt.datetime.fromtimestamp(now()).date() + dt.timedelta(late), dt.time())
        try:
            rows = maclife.events(start.timestamp(), (start + dt.timedelta(1)).timestamp())
        except maclife.Refused as e:
            # can_do.BLOCKED: this reason is said, not "that needs the internet"
            return False, e.text("ar" if ar else "en"), f"not possible now: {e}"
        day = ("بكرة" if late else "اليوم") if ar else "tomorrow" if late else "today"
        if not rows:
            return True, f"ما عندك شي {day}." if ar else f"Nothing on your calendar {day}.", "the calendar is empty"
        each = [e["title"] if e["allday"] or e["start"] < start.timestamp() else f"{e['title']} {'الساعة' if ar else 'at'} {spoken(t := dt.datetime.fromtimestamp(e['start']), ar, t)}" for e in rows]
        rest = len(each) - 4
        return True, f"{day if ar else day.capitalize()}: " + ("، " if ar else ", ").join(each[:4]) + ((f"، و{rest} غيرها" if ar else f", and {rest} more") if rest > 0 else "") + ".", f"{len(rows)} in the calendar"
    if what in ("timer_off", "timer_left"):
        from promises import Promises
        import options
        p = box or Promises(options.REMINDERS)
        waits = [r for r in p.list() if r["due"] > now()]
        on = [r for r in waits if A_TIMER.search(r["text"]) and not r.get("every")]      # her mind sets timers too, in its own words
        if not on and waits:                    # one of these may be meant: "no timer is on" would be wrong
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
    if what in READINGS:
        return READINGS[what](a, ar)
    if what == "sum":
        return True, f"{number(a['is'])}." if ar else f"That's {number(a['is'])}.", f"{a.get('of', '')} = {a['is']}"
    if what in SMALL:
        return SMALL[what](a, ar, now)
    if what == "coin":
        side = dice.choice((0, 1))
        return True, ("صورة." if side else "كتابة.") if ar else ("Heads." if side else "Tails."), "a coin"
    if what == "number":
        n = dice.randint(a["low"], a["high"])
        return True, f"{n}.", "a number"
    return False, "", f"no such thing to tell: {what}"


# ---- reminders, the calendar, downloads, what is open: whatever is not surely one thing comes back as not done, and her mind takes it ----
AN_ALARM = re.compile(r"(?i)that's your alarm|هذا المنبه")
_REMINDER = re.compile(r"^(?:Reminder|تذكير)(?:، قلت لي)?: ")
_NO_WORD = {"the", "a", "my", "your", "to", "at", "for", "about", "of", "that", "in", "on", "الساعه", "ان", "عن", "حق", "الي", "اللي"}


def day_of(t: dt.datetime, ar: bool, now: dt.datetime) -> str:
    """" tomorrow", " on Thursday": behind a time of the clock; "" for today."""
    n = (t.date() - now.date()).days
    if n < 2:
        return ("" if n < 1 else " بكرة" if ar else " tomorrow")
    if ar:
        return " يوم " + (("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")[t.weekday()] if n < 7 else f"{t.day}/{t.month}")
    return t.strftime(" on %A") if n < 7 else t.strftime(" on %B ") + str(t.day)


def _at(due: float, ar: bool, now: float) -> str:
    t = dt.datetime.fromtimestamp(due)
    return f"{'الساعة' if ar else 'at'} {spoken(t, ar, t)}{day_of(t, ar, dt.datetime.fromtimestamp(now))}"


def _row(r: dict, ar: bool, now: float) -> str:
    every = {"hour": ("every hour", "كل ساعة"), "day": ("every day", "كل يوم"), "week": ("every week", "كل أسبوع")}.get(r.get("every") or "")
    words = ("منبه" if ar else "an alarm") if AN_ALARM.search(r["text"]) else _REMINDER.sub("", r["text"]).rstrip(". ")
    return f"{words} {_at(r['due'], ar, now)}" + (f"، {every[1]}" if every and ar else f", {every[0]}" if every else "")


def _box(box, now, alarm: bool | None = None):
    """(her list, what waits in it). alarm: only those. Timers are no reminders."""
    import options
    from promises import Promises
    box = box or Promises(options.REMINDERS)
    return box, [r for r in box.list() if r["due"] > now() and not A_TIMER.search(r["text"]) and (not alarm or AN_ALARM.search(r["text"]))]


def _reminders(a, ar, now, box):
    import maclife
    alarm = a.get("kind") == "alarm"
    _, waits = _box(box, now, alarm)
    if alarm and not waits:
        return True, "ما عندي لك منبه. اللي في تطبيق الساعة ما أشوفه." if ar else "I have no alarm for you. What's in the Clock app I can't see.", "no alarm with her"
    app = None
    try:
        app = maclife.reminders() if not alarm and maclife.allowed("reminders") == "yes" else None      # never asks for the permission here
    except maclife.Refused:
        pass
    if not waits and app is None:
        return False, "", "nothing waits with her; the Reminders app was not read"
    if not waits and not app:
        return True, "ما عندك تذكيرات." if ar else "You have no reminders.", "none, with her or in the Reminders app"
    says = []
    if waits:
        rest = len(waits) - 5
        says.append(("عندي لك: " if ar else "With me: ") + ("، " if ar else ", ").join(_row(r, ar, now()) for r in waits[:5]) + ((f"، و{rest} غيرها" if ar else f", and {rest} more") if rest > 0 else "") + ".")
    if app:
        rest = len(app) - 4
        says.append(("في تطبيق التذكيرات: " if ar else "In the Reminders app: ") + ("، " if ar else ", ").join(r["title"] for r in app[:4]) + ((f"، و{rest} غيرها" if ar else f", and {rest} more") if rest > 0 else "") + ".")
    return True, " ".join(says), f"{len(waits)} with her, {'not read' if app is None else len(app)} in the app"


def _reminder_off(a, ar, now, box):
    """Exactly one that fits, else nothing is touched."""
    import actions
    alarm = a.get("kind") == "alarm"
    box, waits = _box(box, now, alarm)
    words = [w for w in actions.norm(yours(a.get("about", ""))).split() if w not in _NO_WORD]
    has = lambda r: set(re.findall(r"[\w:]+", actions.norm(f"{r['text']} {_row(r, False, now())} {_row(r, True, now())}")))      # noqa: E731
    fits = [r for r in waits if set(words) <= has(r)]
    if len(fits) != 1 or fits[0].get("every"):
        return False, "", f"nothing cancelled: {len(fits)} of the {len(waits)} that wait with her fit" + (", and it comes again and again" if len(fits) == 1 else "")
    if not box.drop(box.key(fits[0])):
        return False, "", "it could not be removed"
    return True, f"{'لغيت المنبه' if alarm else 'لغيت التذكير'}: {_row(fits[0], ar, now())}." if ar else f"Cancelled: {_row(fits[0], ar, now())}.", "one is gone"


def _next_event(a, ar, now, box):
    import maclife
    t = now()
    try:
        rows = [e for e in maclife.events(t, t + 14 * 86400) if e["start"] > t and not e["allday"]]
    except maclife.Refused as e:
        return False, e.text("ar" if ar else "en"), f"not possible now: {e}"
    if not rows:
        return True, "ما عندك شي في التقويم لأسبوعين قدام." if ar else "Nothing on your calendar for the next two weeks.", "the calendar is empty"
    e = min(rows, key=lambda e: e["start"])
    return True, (f"الجاي: {e['title']}، {_at(e['start'], ar, t)}." if ar else f"Next is {e['title']}, {_at(e['start'], ar, t)}."), "the next one in the calendar"


def _downloads(a, ar, now, box):
    import downloader
    mine = [s for s in downloader.states() if s["state"] in ("running", "installing")]
    parts, done = downloader.folder_now()
    own = {s["part"].rsplit("/", 1)[-1].rsplit(".", 1)[0] for s in mine if s["part"]}
    rows = [(s["name"] or s["url"].rsplit("/", 1)[-1], s["got"], s["total"]) for s in mine] + [p for p in parts if p[0] not in own]
    if rows:
        return True, ("ينزل الحين: " if ar else "Downloading: ") + ("، " if ar else ", ").join(n + ((f" {g * 100 // t} بالمية" if ar else f", {g * 100 // t} percent") if t else "") for n, g, t in rows[:4]) + ".", f"{len(rows)} downloads"
    if not done:
        return True, "ما فيه شي ينزل." if ar else "Nothing's downloading.", "none"
    return True, f"ما فيه شي ينزل الحين. آخر واحد {done[0].name}." if ar else f"Nothing's downloading now. The newest one there is {done[0].name}.", "none runs"


def _download_off(a, ar, now, box):
    import downloader
    mine = [s for s in downloader.states() if s["state"] in ("running", "installing")]
    if len(mine) != 1 or downloader.folder_now()[0] and not mine[0]["part"]:
        return False, "", f"nothing cancelled: {len(mine)} of her own downloads run; the browser's own she can't stop from here"
    name = mine[0]["name"] or ("التحميل" if ar else "the download")
    return (True, f"وقفت {name}." if ar else f"Stopped {name}.", "one download stopped") if downloader.cancel(mine[0]["id"]) else (False, "", "it did not stop")


def _last_download(a, ar, now, box):
    import downloader
    import offline
    done = downloader.folder_now()[1]
    return offline._open({"path": str(done[0])}, ar) if done else (True, "مجلد التنزيلات فاضي." if ar else "There's nothing in Downloads.", "empty")


_SHOT = re.compile(r"(?i)screen ?shot|cleanshot|لقطة")


def _last_shot(a, ar, now, box):
    import offline
    import CoreFoundation
    from pathlib import Path
    # hers lie on the Desktop, the user's where macOS was told to put them
    own, his = Path.home() / "Desktop", CoreFoundation.CFPreferencesCopyAppValue("location", "com.apple.screencapture")
    shots = [p for d in {own, Path(str(his)).expanduser() if his else own} if d.is_dir() for p in d.iterdir() if _SHOT.match(p.name) and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".heic", ".tiff", ".pdf")]
    return offline._open({"path": str(max(shots, key=lambda p: p.stat().st_birthtime))}, ar) if shots else (False, "", "no screenshot where they are kept")


def _ip(a, ar, now, box):
    """The address this Mac has in its own network. Nothing is sent: macOS only chooses the way out."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))                  # an address that belongs to nobody
        except OSError:
            return True, "الماك مو شابك على أي شبكة." if ar else "This Mac isn't on any network.", "no way out"
        n = s.getsockname()[0]
    return True, f"في شبكتك {n}." if ar else f"On your network it's {n}.", "the address in his own network"


def _online(a, ar, now, box):
    import net
    way = net.routed()
    kind = "claude" if way and net.reach(1.5) else net.why(2.0) if way else ""
    says = {"claude": ("You're online.", "إيه، النت شغال."), "portal": ("The Wi-Fi is connected, but it wants you to sign in on its own page first.", "الواي فاي شابك، بس يبيك تسجل دخول في صفحته أول."),
            "dns": ("Connected, but no website can be found. That's the DNS.", "شابك، بس ما يلقى المواقع. المشكلة من الـ DNS.")}.get(kind, ("No, there's no internet right now.", "لا، ما فيه نت الحين."))
    return True, says[bool(ar)], kind or "no internet"


def _left(a, ar, now, box):
    import player
    try:
        s = player.left(bool(a.get("song")))
    except player.Refused as e:
        return False, "", str(e)
    if s is None:
        return False, "", "the player doesn't say how long it still takes"
    n = length(max(1, round(s / 60)) if s >= 60 else max(1, round(s)) / 60, ar)
    return True, f"باقي {n}." if ar else f"{n[0].upper()}{n[1:]} left.", f"{s:.0f} s left"


def network() -> tuple[bool, bool, str]:
    """(switched on, connected, its name or ""): macOS gives the name only to an app with the location permission."""
    import objc
    objc.loadBundle("CoreWLAN", {}, bundle_path="/System/Library/Frameworks/CoreWLAN.framework", scan_classes=False)
    w = objc.lookUpClass("CWWiFiClient").sharedWiFiClient().interface()
    return (False, False, "") if w is None else (bool(w.powerOn()), bool(w.transmitRate() > 0), str(w.ssid() or ""))


def _network(a, ar, now, box):
    on, there, name = network()
    if name:
        return True, f"شابك على {name}." if ar else f"You're on {name}.", "the network's name"
    if there:
        return True, "الواي فاي شابك، بس الماك ما يقول لي اسم الشبكة." if ar else "Wi-Fi is connected, but macOS doesn't tell me the network's name.", "connected; the name needs the location permission"
    return True, ("الواي فاي شغال بس مو شابك." if on else "الواي فاي طافي.") if ar else "Wi-Fi is on, but not connected." if on else "Wi-Fi's off.", "not connected"


def _uptime(a, ar, now, box):
    import maclife
    d = maclife.facts().get("days_up")
    if d is None:
        return False, "", "macOS does not say since when it runs"
    n = round(d) if d >= 1.5 else round(d * 24)
    if ar:
        return True, "صار له " + ((f"{n} أيام" if 3 <= n <= 10 else "يومين" if n == 2 else f"{n} يوم") if d >= 1.5 else "أقل من ساعة" if n < 1 else length(n * 60, True)) + " شغال.", f"{d} days"
    return True, f"It's been on for {f'{n} days' if d >= 1.5 else 'less than an hour' if n < 1 else length(n * 60, False)}.", f"{d} days"


def open_apps() -> list[str]:
    from AppKit import NSWorkspace
    return sorted({str(x.localizedName() or "").strip("\u200e\u200f") for x in NSWorkspace.sharedWorkspace().runningApplications() if x.activationPolicy() == 0} - {"", "Orbit"})


def _open_now(a, ar, now, box):
    import actions
    if a.get("name"):
        n, yes = a["name"], actions.running(a["name"])
        return True, (f"إيه، {n} مفتوح." if yes else f"لا، {n} مو مفتوح.") if ar else f"Yes, {n} is open." if yes else f"No, {n} isn't open.", f"{n} {'runs' if yes else 'does not run'}"
    if a.get("windows"):
        count: dict = {}
        for w in actions.windows():
            count[w["app"]] = count.get(w["app"], 0) + 1
        rows, n = [f"{k} {v}" for k, v in count.items()], sum(count.values())
    else:
        rows = open_apps()
        n = len(rows)
    if not rows:
        return False, "", "no list of what is open"
    more = len(rows) - 8
    said = ("، " if ar else ", ").join(rows[:8]) + ((f"، و{more} غيرها" if ar else f", and {more} more") if more > 0 else "")
    if a.get("windows"):
        return True, f"{'نافذة وحدة' if n == 1 else f'النوافذ {n}'}: {said}." if ar else f"{n} window{'s' * (n > 1)}: {said}.", f"{n} windows"
    return True, f"المفتوح: {said}." if ar else f"Open now: {said}.", f"{n} apps"


def _have(a, ar, now, box):
    import actions
    n = a["name"]
    yes = bool(actions.resolve(n, ("app",)) or actions.elsewhere(n))
    return True, (f"إيه، {n} موجود عندك." if yes else f"لا، {n} مو موجود على الماك.") if ar else f"Yes, {n} is on this Mac." if yes else f"No, {n} isn't on this Mac.", f"{n}: {yes}"


def clip(text: str) -> bool:
    """Puts text on the clipboard and checks that it is there."""
    from AppKit import NSPasteboard, NSPasteboardTypeString
    board = NSPasteboard.generalPasteboard()
    board.clearContents()
    return bool(board.setString_forType_(text, NSPasteboardTypeString)) and board.stringForType_(NSPasteboardTypeString) == text


def _clipboard_off(a, ar, now, box):
    from AppKit import NSPasteboard
    board = NSPasteboard.generalPasteboard()
    had = bool(board.types())
    had and board.clearContents()
    if board.types():
        return False, "", "the clipboard still holds something"
    if not had:
        return True, "الحافظة فاضية أصلا." if ar else "The clipboard's already empty.", "nothing was on the clipboard"
    return True, "فضيت الحافظة." if ar else "The clipboard's empty now.", "the clipboard was cleared"


def _page_link(a, ar, now, box):
    import urllib.parse
    import maclife
    if not (url := maclife.front_page()):
        return False, "", "the browser in front does not give the address of its page"
    if a.get("copy"):
        told = ("نسخت رابط هالصفحة." if ar else "The link of this page is copied.") if a.get("bare") else "نسخت الرابط." if ar else "Link's copied."
        return (True, told, "the address of the page is on the clipboard") if clip(url) else (False, "", "the clipboard did not take it")
    u = urllib.parse.urlsplit(url)
    host, path = (u.hostname or "").removeprefix("www."), u.path.rstrip("/")
    return True, host + (path if len(path) <= 25 else "") + ".", "the address of the page in front"


def _number_of(a, ar, now, box):
    import actions
    import maclife
    if maclife.allowed("contacts") != "yes":             # a quick answer never makes macOS ask for a permission
        return False, "", "his contacts are not open to her yet"
    want = actions.norm(a["who"]).split()
    people = [p for p in maclife.contacts(a["who"]) if p["phones"] and all(w in actions.norm(f"{p['name']} {p['nick']} {p['org']}").split() for w in want)]
    if len(people) != 1:
        return False, "", f"{len(people)} people with exactly that name and a number"
    p = people[0]
    return True, f"{p['name']}: " + ("، " if ar else ", ").join(p["phones"][:3]) + ".", "one contact"


def _shortcut(a, ar, now, box):
    """One of the user's Shortcuts: only with exactly the name that was said, and never one that sounds like sending, paying or deleting."""
    import actions
    import button_names
    import maclife
    same = [n for n in maclife.shortcuts() if actions.norm(n) == actions.norm(a["name"])]
    if len(same) != 1 or button_names.careful(same[0]):
        return False, "", f"{len(same)} Shortcuts are called exactly “{a['name']}”" if len(same) != 1 else f"“{same[0]}” needs a careful look first"
    try:
        out = maclife.run_shortcut(same[0])
    except maclife.Refused as e:
        return False, "", f"the Shortcut “{same[0]}” was started and did not finish: {e}"
    return True, f"شغلت {same[0]}." if ar else f"{same[0]} is running." if out.endswith("is still running.") else f"{same[0]} ran.", out[:200]


def _his_apps(a, ar, now, box):
    """Only those that did not come with macOS."""
    import actions
    own = sorted({t.name for t in actions._apps().values() if t.kind == "app" and not t.where.startswith("/System/")}, key=str.lower)
    if not own:
        return True, "ما عندك إلا تطبيقات الماك نفسه." if ar else "Only the apps that came with the Mac.", "0 apps"
    more = len(own) - 8
    row = ("، " if ar else ", ").join(own[:8 if more > 0 else None]) + ((f"، و{more} غيرها" if ar else f", and {more} more") if more > 0 else "")
    return True, f"غير تطبيقات الماك عندك {len(own)}: {row}." if ar else f"Besides the Mac's own you have {len(own)}: {row}.", f"{len(own)} apps"


def _hungry(a, ar, now, box):
    """Which app takes the most memory or works the hardest, all its helpers together. Only read."""
    import actions
    ok, out = actions._cmd(["ps", "-Axo", "rss=,pcpu=,comm="], 3.0)
    sums: dict[str, float] = {}
    for line in out.splitlines() if ok else []:
        rss, cpu, path = line.split(None, 2)
        name = m[1] if (m := re.search(r"/([^/]+)\.app/", path)) else path.rsplit("/", 1)[-1]
        sums[name] = sums.get(name, 0.0) + (float(rss) / 1048576 if a["of"] == "memory" else float(cpu))
    top = sorted(sums, key=sums.get, reverse=True)[:3]
    if len(top) < 3:
        return False, "", "the list of what runs could not be read"
    most, log = sums[top[0]], ", ".join(f"{n} {sums[n]:.1f}" for n in top)
    if a["of"] == "memory":
        return True, f"أكثر شي {top[0]}، تقريبا {most:.1f} قيقا. بعده {top[1]} و{top[2]}." if ar else f"{top[0]} uses the most, about {most:.1f} gigabytes. Then {top[1]} and {top[2]}.", log
    if most < 10:
        return True, "ما فيه شي تاعب المعالج الحين." if ar else "Nothing works hard right now.", log
    return True, f"أكثر شي يشغل المعالج {top[0]}، بعده {top[1]} و{top[2]}." if ar else f"{top[0]} works the hardest right now, then {top[1]} and {top[2]}.", log


_up = None                       # the caffeinate that keeps the screen on; it ends by itself, and with her


def _stay_up(a, ar, now, box):
    import os
    global _up
    was = _up is not None and _up.poll() is None
    if was:
        _up.terminate()
        _up.wait()
    if not a["on"]:
        _up = None
        return True, ("تمام، الماك يقدر ينام." if ar else "Okay, the Mac may sleep again.") if was else ("ما كنت ماسكته صاحي." if ar else "I wasn't keeping it awake."), "ended" if was else "nothing to end"
    m = float(a.get("minutes") or 120)
    _up = subprocess.Popen(["caffeinate", "-di", "-t", str(round(m * 60)), "-w", str(os.getpid())])
    if _up.poll() is not None:
        return False, "", "caffeinate did not start"
    return True, f"الماك بيبقى صاحي {length(m, ar)}." if ar else f"The Mac stays awake for {length(m, ar)}.", f"awake for {m:g} min"


def _sleep_in(a, ar, now, box):
    """The Mac asleep in a while: a promise like the others, so she says it aloud before, and it can be taken back until then."""
    import options
    from promises import Promises
    box = box or Promises(options.REMINDERS)
    waits = [r for r in box.list() if r.get("then") == "sleep"]
    for r in waits:                                      # a new time takes the place of the old one
        box.drop(box.key(r))
    if not a.get("minutes"):
        return True, ("لغيته، الماك ما بينام." if ar else "Cancelled. The Mac stays on.") if waits else ("ما فيه نوم محدد للماك." if ar else "No sleep was set for the Mac."), f"{len(waits)} gone"
    m = a["minutes"]
    box.add("الماك ينام الحين." if ar else "The Mac goes to sleep now.", now() + m * 60, "الماك بينام بعد {left}." if ar else "The Mac goes to sleep in {left}.", then="sleep")
    return True, f"تمام، الماك ينام بعد {length(m, ar)}." if ar else f"Okay, the Mac goes to sleep in {length(m, ar)}.", f"sleep in {m:g} min"


_began = 0.0                     # when the stopwatch was started; 0 = none


def _stopwatch(a, ar, now, box):
    global _began
    if a["act"] == "start":
        if _began:
            return True, "شغالة من قبل." if ar else "It's already running.", "already running"
        _began = now()
        return True, "بدأت." if ar else "Running.", "started"
    if not _began:
        return True, "ما فيه ساعة إيقاف شغالة." if ar else "No stopwatch is running.", "none"
    s = max(1, round(now() - _began))
    if a["act"] == "stop":
        _began = 0.0
    parts = [length(n, ar) for n in (s // 3600 * 60, s % 3600 // 60, s % 60 / 60) if n]
    return True, (" و" if ar else " and ").join(parts).capitalize() + ".", f"{s} s"


JOBS = None                      # her background jobs as they stand now: app.py puts Jobs.list here


def _list_of(a, ar, now, box):
    if a["of"] == "jobs":
        if JOBS is None:
            return False, "", "the list of her background jobs is not here"
        on = [j for j in JOBS() if j["state"] == "running"]
        each = [j["title"] + ((" (تنتظر دورها)" if ar else ", waiting for its turn") if j["waiting"] else "") for j in on[:6]]
        return True, ("ما فيه شي يشتغل بالخلفية." if ar else "No jobs are running.") if not on else ("تشتغل الحين: " if ar else "Running now: ") + ("، " if ar else "; ").join(each) + ".", f"{len(on)} jobs"
    if a["of"] == "routines":
        from routines import Routines
        names = [r.name for r in Routines().list()]
        none = "ما علمتني أي روتين للحين." if ar else "You haven't taught me any routines yet."
        head = "روتيناتك: " if ar else "Your routines: "
    else:
        import watch
        names = [watch.title(w, "ar" if ar else "en") for w in watch.Watches().list()]
        none = "ما أراقب لك شي الحين." if ar else "I'm not watching for anything right now."
        head = "أراقب لك: " if ar else "I'm watching for: "
    return True, head + ("، " if ar else ", ").join(names[:8]) + "." if names else none, f"{len(names)} {a['of']}"


HIS = {"hungry": _hungry, "stay_up": _stay_up, "sleep_in": _sleep_in, "stopwatch": _stopwatch, "apps": _his_apps, "left": _left, "last_shot": _last_shot, "ip": _ip, "online": _online, "reminders": _reminders, "reminder_off": _reminder_off, "next_event": _next_event, "downloads": _downloads, "download_off": _download_off, "last_download": _last_download, "network": _network,
       "uptime": _uptime, "open_now": _open_now, "have": _have, "clipboard_off": _clipboard_off, "page_link": _page_link, "number_of": _number_of, "list_of": _list_of, "shortcut": _shortcut}


def pane(name: str) -> bool:
    return subprocess.run(["open", "x-apple.systempreferences:" + PANES[name]], capture_output=True, timeout=6).returncode == 0
