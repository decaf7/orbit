"""What she needs, whether it is really there, and the shortest way to connect it.

Every state is looked up at the moment it is shown: Claude Code is asked who is signed in, macOS is asked what it allows, the files and
helpers are looked at. Nothing is called "ready" because it was ready once. What can't be known says so ("unknown"), it never says "ready".

    n = Needs(show, app); n.open("claude", ask="what he had asked"); n.check(); n.fix("claude"); n.close()
show(card) draws it (face_needs.py); app has the few things only the running app knows. No window in here, so every way through can be tested."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import hardware
import options

OK, OFF, UNKNOWN = "ok", "off", "unknown"
PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_"
LOOK, PATIENCE = 1.5, 900.0        # seconds: how often she looks whether it is done, and how long she waits for him
AGAIN = 300.0                      # the same card is not opened by itself a second time within this


def hands_name(v: tuple[int, int]) -> tuple[str, str]:
    """What macOS calls the permission to click and type. The same one has had three names. Apple's release notes for 27.3 and the texts inside its System
    Settings have the newest; no Arabic one was found for 27.0 to 27.2, so there the English one stands."""
    if v >= (27, 3):
        return "System & App Protection Override", "تجاوز حماية النظام والتطبيقات"
    if v >= (27, 0):
        return "Device Control and Data Access", "Device Control and Data Access"
    return "Accessibility", "تسهيلات الاستخدام"


def hands_steps(v: tuple[int, int]) -> tuple[str, str]:
    """What he does there. From 27.3 on it is no simple switch any more, and macOS warns him in strong words: better she says it first."""
    en, ar = hands_name(v)
    if v >= (27, 3):
        return (f"In Privacy & Security, open {en}. Add Orbit and choose Override System Protections. macOS warns you clearly, because I can then control your whole Mac.",
                f"في الخصوصية والأمان افتح «{ar}»، أضف Orbit واختر «تجاوز حمايات النظام». الماك بيحذرك بوضوح، لأني وقتها أقدر أتحكم بالماك كله.")
    return "Turn on Orbit in the list.", "شغّل Orbit من القائمة."


MACOS = hardware.macos()
HANDS = hands_name(MACOS)


@dataclass(frozen=True)
class Need:
    key: str
    pic: str                       # an SF Symbol
    tint: tuple[float, float, float]
    title: tuple[str, str]         # English, Arabic
    why: tuple[str, str]           # what it is good for: one sentence
    button: tuple[str, str]
    must: bool = False             # without it she cannot really work
    after: tuple[str, str] = ("", "")      # while she waits for him


ALL = {n.key: n for n in (
    Need("claude", "sparkles", (0.85, 0.47, 0.34), ("Connect Claude", "وصّل كلود"),
         ("I think with your own Claude account. Without it I can still open apps, play music and control your Mac.", "أفكر بحساب كلود حقك. بدونه أقدر أفتح التطبيقات وأشغل الأغاني وأتحكم بالماك بس."),
         ("Sign in", "تسجيل الدخول"), True, ("Finish in the Terminal window that opened. I'll notice by myself.", "كمل في نافذة الترمنال اللي انفتحت، وأنا بعرف لحالي.")),
    Need("mic", "mic.fill", (0.98, 0.42, 0.45), ("Let me hear you", "خليني أسمعك"),
         ("I need the microphone to hear what you say.", "أحتاج المايك عشان أسمعك."), ("Open Settings", "افتح الإعدادات"), True,
         ("Turn on Orbit in the list.", "شغّل Orbit من القائمة.")),
    Need("hands", "hand.point.up.left.fill", (0.42, 0.62, 1.0), ("Let me use my hands", "خليني أستخدم يديني"),
         (f"{HANDS[0]} lets me click, type and move windows for you.", f"إذن {HANDS[1]} يخليني أضغط وأكتب وأحرك النوافذ لك."), ("Open Settings", "افتح الإعدادات"), True,
         hands_steps(MACOS)),
    Need("screen", "rectangle.inset.filled.on.rectangle", (0.55, 0.47, 1.0), ("Let me see your screen", "خليني أشوف شاشتك"),
         ("Screen Recording lets me read what is in front of you when you ask about it.", "إذن تسجيل الشاشة يخليني أقرأ اللي قدامك لما تسألني عنه."), ("Open Settings", "افتح الإعدادات"), True,
         ("Turn on Orbit in the list. macOS may ask to open me again.", "شغّل Orbit من القائمة. يمكن الماك يطلب يفتحني من جديد.")),
    Need("keys", "keyboard.fill", (0.36, 0.72, 0.68), ("Notice your keys", "ألاحظ أزرارك"),
         ("Input Monitoring makes Esc Esc and the talk key work.", "إذن مراقبة الإدخال يشغّل زر الكلام و Esc Esc."), ("Open Settings", "افتح الإعدادات"), False,
         ("Turn on Orbit in the list.", "شغّل Orbit من القائمة.")),
    Need("ears", "ear.fill", (1.0, 0.62, 0.30), ("My listening is off", "سمعي مقفل"),
         ("You switched it off, so I can't hear you. Holding right Option still works.", "أنت قفلته، عشان كذا ما أسمعك. وزر Option اليمين يشتغل."), ("Listen again", "اسمعيني")),
    Need("voice", "speaker.slash.fill", (1.0, 0.62, 0.30), ("My voice is off", "صوتي مقفل"),
         ("I only write at the moment, so nobody can hear me.", "أكتب بس الحين، فما أحد يسمعني."), ("Voice on", "شغّل الصوت")),
    Need("cable", "waveform", (0.36, 0.72, 0.68), ("Let the others hear me", "خليهم يسمعوني"),
         ("To speak in your calls I need BlackHole, a free sound cable. You hear me without it.", "عشان أتكلم في مكالماتك أحتاج BlackHole، كيبل صوت مجاني. أنت تسمعني بدونه."), ("Install it", "ثبّته"), False,
         ("Your Mac asks for its password. I do the rest.", "الماك بيطلب كلمة سره، والباقي علي.")),
    Need("local", "cpu.fill", (0.42, 0.78, 0.52), ("Quick brain on this Mac", "العقل السريع على الماك"),
         ("A small AI on this Mac that understands simple orders at once, also without internet.", "ذكاء صغير على الماك يفهم الأوامر البسيطة على طول، حتى بدون نت."), ("Start it", "شغّله")),
    Need("myvoice", "person.wave.2.fill", (0.95, 0.45, 0.72), ("Know your voice", "أعرف صوتك"),
         ("Read me a few lines, and I stop mistaking other people for you.", "اقرأ لي كم سطر، وما عاد أخلط بينك وبين غيرك."), ("Teach me", "علمني")),
    Need("calendar", "calendar", (0.98, 0.42, 0.45), ("Your calendar", "تقويمك"),
         ("So I can tell you what's on and add things.", "عشان أقول لك وش عندك وأضيف مواعيد."), ("Allow", "اسمح"), False, ("Answer the question macOS asks.", "جاوب على سؤال الماك.")),
    Need("contacts", "person.crop.circle.fill", (0.55, 0.47, 1.0), ("Your contacts", "جهات اتصالك"),
         ("So I know who you mean when you say a name.", "عشان أعرف مين تقصد لما تقول اسم."), ("Allow", "اسمح"), False, ("Answer the question macOS asks.", "جاوب على سؤال الماك.")),
    Need("spotify", "music.note", (0.20, 0.78, 0.42), ("Get Spotify", "نزّل سبوتيفاي"),
         ("I play music with the Spotify app, and it isn't on this Mac.", "أشغل الأغاني من تطبيق سبوتيفاي، وهو مو على هالماك."), ("Install it", "ثبّته"), False,
         ("I'm installing it. When it's there, sign in to it.", "قاعدة أثبّته. لما يجهز سجّل دخولك فيه.")),
    Need("whatsapp", "message.fill", (0.20, 0.78, 0.42), ("Get WhatsApp", "نزّل واتساب"),
         ("I write messages with the WhatsApp app, and it isn't on this Mac.", "أكتب الرسايل من تطبيق واتساب، وهو مو على هالماك."), ("Install it", "ثبّته"), False,
         ("I'm installing it. When it's there, link your phone.", "قاعدة أثبّته. لما يجهز اربطه بجوالك.")),
)}
NAMES = {"claude": ("Claude account", "حساب كلود"), "mic": ("Microphone", "المايك"), "hands": ("Hands", "اليدين"), "screen": ("Screen", "الشاشة"), "keys": ("Talk key", "زر الكلام"),
         "ears": ("Listening", "السمع"), "voice": ("Voice", "الصوت"), "cable": ("Voice in your calls", "الصوت في مكالماتك"), "local": ("Quick brain on this Mac", "العقل السريع على الماك"),
         "myvoice": ("Knows your voice", "أعرف صوتك"), "calendar": ("Calendar", "التقويم"), "contacts": ("Contacts", "جهات الاتصال"), "spotify": ("Spotify", "سبوتيفاي"), "whatsapp": ("WhatsApp", "واتساب")}
GET = {"claude": "https://code.claude.com/docs/en/setup", "cable": "https://existential.audio/blackhole/", "spotify": "https://www.spotify.com/download/mac/", "whatsapp": "https://www.whatsapp.com/download"}
NO_MIC = ("I can't find a microphone on this Mac. Connect headphones, a webcam or a USB microphone, and I'll hear you.", "ما لقيت مايك في هالماك. وصّل سماعة أو كاميرا أو مايك USB وبسمعك.")
PANES = {"mic": "Microphone", "hands": "Accessibility",         # the address kept its old name in 27.3; where it opens only the page above, the card names the list
         "screen": "ScreenCapture", "keys": "ListenEvent", "calendar": "Calendars", "contacts": "Contacts"}
NO_CLI = ("Install it", "ثبّته"), ("I think with Claude Code, and it isn't on this Mac yet. I install it, then you sign in.", "أفكر عن طريق Claude Code، وهو مو على هالماك للحين. أثبّته لك وبعدها تسجل دخولك.")


# ---- the real checks. Each gives (state, a few words) ---------------------------------------------------------------------------------
def claude() -> tuple[str, str]:
    import mind
    cli = mind.find_cli()
    if not (shutil.which(cli) or os.access(cli, os.X_OK)):
        return OFF, "not installed"
    try:
        r = subprocess.run([cli, "auth", "status"], capture_output=True, text=True, timeout=20, env=mind.child_env(), stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return UNKNOWN, "no answer from Claude Code"
    if not isinstance(d, dict) or "loggedIn" not in d:
        return UNKNOWN, "no answer from Claude Code"
    return (OK, str(d.get("subscriptionType") or "").replace("_", " ")) if d["loggedIn"] else (OFF, "signed out")


def _allowed(key: str) -> tuple[str, str]:
    try:
        if key == "mic":
            import objc
            objc.loadBundle("AVFoundation", {}, bundle_path="/System/Library/Frameworks/AVFoundation.framework", scan_classes=False)
            mics = objc.lookUpClass("AVCaptureDevice")
            n = int(mics.authorizationStatusForMediaType_("soun"))
            if n == 3 and mics.defaultDeviceWithMediaType_("soun") is None:        # a Mac mini or a Mac Studio has none of its own
                return OFF, "no microphone"
            return (OK, "") if n == 3 else (OFF, "not asked yet" if n == 0 else "not allowed")
        if key == "hands":
            import ApplicationServices as AS
            return (OK, "") if AS.AXIsProcessTrusted() else (OFF, "not allowed")
        import Quartz
        ask = "CGPreflightScreenCaptureAccess" if key == "screen" else "CGPreflightListenEventAccess"
        yes = getattr(Quartz, ask)()
        if not yes:                     # a running program keeps the old answer after he has switched it on; a fresh one gets the real one
            r = subprocess.run([sys.executable, "-I", "-c", f"import Quartz; print(int(Quartz.{ask}()))"], capture_output=True, text=True, timeout=10)
            yes = r.stdout.strip() == "1"
        return (OK, "") if yes else (OFF, "not allowed")
    except Exception as e:  # noqa: BLE001 - a check that breaks is no proof of anything
        return UNKNOWN, type(e).__name__


def _people(key: str) -> tuple[str, str]:
    try:
        import maclife
        n = maclife.allowed(key)
    except Exception as e:  # noqa: BLE001
        return UNKNOWN, type(e).__name__
    return (OK, "") if n == "yes" else (OFF, "not asked yet" if n == "not asked" else "not allowed" if n == "no" else "switched off")


def _cable() -> tuple[str, str]:
    try:
        import voice_message
        return (OK, "") if voice_message.cable() is not None else (OFF, "not installed")
    except Exception as e:  # noqa: BLE001
        return UNKNOWN, type(e).__name__


def _app(name: str) -> tuple[str, str]:
    import actions
    t = actions.resolve(name, ("app",))
    return (OK, "") if t and t.where and Path(t.where).exists() else (OFF, "not installed")


def forget_old(key: str) -> bool:
    """A new copy of the app is somebody else to macOS: the switch of the old copy still shows "on" but counts for nothing, and he can't see why.
    Only ever for this app, and only when macOS says no anyway: then its old entry goes, and switching it on works."""
    service = {"hands": "Accessibility", "screen": "ScreenCapture", "keys": "ListenEvent"}.get(key)
    app = os.environ.get("ORBIT_APP") or "/Applications/Orbit.app"
    try:
        import plistlib
        mine = plistlib.loads((Path(app) / "Contents/Info.plist").read_bytes()).get("CFBundleIdentifier")
        if not service or mine != "app.orbit.assistant" or _allowed(key)[0] != OFF:
            return False
        return subprocess.run(["/usr/bin/tccutil", "reset", service, mine], capture_output=True, timeout=8).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _asked(request: Callable[[], object], wait: float = 1.5) -> bool:
    """Asks macOS. True = it put a question of its own on the screen, and that one leads to the right page: then nothing else opens beside it."""
    import Quartz
    def seen() -> set[int]:
        on = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID) or ()
        return {int(w["kCGWindowNumber"]) for w in on if int(w.get("kCGWindowOwnerPID", 0)) not in (os.getpid(), os.getppid()) and "orbit" not in str(w.get("kCGWindowOwnerName", "")).lower()
                and str(w.get("kCGWindowOwnerName", "")) not in ("Python", "Window Server", "Control Center", "Dock", "Notification Center")}
    try:
        before = seen()
    except Exception:  # noqa: BLE001 - it can't be looked up: then the page is opened as well
        request()
        return False
    end = time.monotonic() + wait
    request()
    while time.monotonic() < end:
        if seen() - before:
            return True
        time.sleep(0.15)
    return False


def _pane(key: str) -> None:
    if key == "sound":              # no microphone: the page where one shows up when he connects it
        subprocess.run(["/usr/bin/open", "x-apple.systempreferences:com.apple.Sound-Settings.extension?input"], check=False)
        return
    if key == "through":            # he said no to using the Calendar or Contacts app: that switch stands under Automation
        subprocess.run(["/usr/bin/open", PANE + "Automation"], check=False)
        return
    forget_old(key)
    ask = None                                          # it also puts her on the list, so there is something to switch on
    if key in ("screen", "keys"):
        import Quartz
        ask = Quartz.CGRequestScreenCaptureAccess if key == "screen" else Quartz.CGRequestListenEventAccess
    elif key == "hands":
        import ApplicationServices as AS
        ask = lambda: AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True})      # noqa: E731
    if ask and _asked(ask):
        return
    subprocess.run(["/usr/bin/open", PANE + PANES[key]], check=False)


def _sign_in(fresh: bool = False) -> None:
    """Claude Code's own sign-in, in Terminal; with `fresh` its own installer first. She never sees a password or a key."""
    import mind
    options.WORKDIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    script = options.WORKDIR / "sign-in.command"
    cli = shlex.quote(mind.find_cli())
    if fresh:                       # Anthropic's own installer puts it into ~/.local/bin
        cli = "~/.local/bin/claude"
    get = "set -o pipefail\ncurl -fsSL https://claude.ai/install.sh | bash || { echo; echo 'That did not work. Is the internet on?'; exit 1 }\n" if fresh else ""
    script.write_text(f"#!/bin/zsh\nclear\n{get}{cli} auth login && echo && echo 'Done. You can go back to Orbit.'\n")
    script.chmod(0o700)
    subprocess.run(["/usr/bin/open", "-a", "Terminal", str(script)], check=False)


class Needs:
    """app: state(key) -> (state, words) | None and fix(key) -> bool for what only the running app knows (ears, voice, local, myvoice)."""

    def __init__(self, show: Callable[[dict | None], None], app=None, lang: Callable[[], str] = lambda: "en", ready: Callable[[str, str], None] = lambda key, ask: None,
                 checks: dict | None = None, fixes: dict | None = None, now=time.monotonic, sleep=time.sleep, log=print) -> None:
        self.show, self.app, self.lang, self.ready, self.now, self.sleep, self.log = show, app, lang, ready, now, sleep, log
        self.checks = checks if checks is not None else {"claude": claude, **{k: (lambda k=k: _allowed(k)) for k in ("mic", "hands", "screen", "keys")}, "calendar": lambda: _people("calendar"),
                                                         "contacts": lambda: _people("contacts"), "cable": _cable, "spotify": lambda: _app("Spotify"), "whatsapp": lambda: _app("WhatsApp")}
        self.fixes = fixes if fixes is not None else {}
        self.states: dict[str, tuple[str, str]] = {}
        self.card, self.list, self.asks = "", False, {}            # the one card that is open; the whole list; what he had asked
        self.back = False                               # the list was open before this card
        self.broke = ""                                 # what she tried to put on the Mac and couldn't
        self.waiting: dict[str, float] = {}
        self.opened: dict[str, float] = {}
        self.lock, self.turn = threading.RLock(), 0

    # ---- looking -----------------------------------------------------------------------------------------------------
    def state(self, key: str) -> tuple[str, str]:
        got = None
        try:
            got = self.app.state(key) if self.app else None
            got = got or (self.checks[key]() if key in self.checks else (UNKNOWN, ""))
        except Exception as e:  # noqa: BLE001
            self.log(f"[needs: {key}: {type(e).__name__}: {e}]")
            got = (UNKNOWN, type(e).__name__)
        self.states[key] = got
        return got

    def missing(self, keys=("hands", "screen")) -> str:
        """The first of these that is surely off. Quick: only what macOS answers at once."""
        return next((k for k in keys if self.state(k)[0] == OFF), "")

    # ---- the cards -----------------------------------------------------------------------------------------------------
    def open(self, key: str, ask: str = "", byself: bool = True) -> bool:
        """One card for one thing. byself: she opens it (not again within minutes); else he asked for it. ask: what to go on with once it is there."""
        if key not in ALL:
            return False
        with self.lock:
            if ask:
                self.asks[key] = (ask, self.now())
            if byself and (self.list or self.card == key or self.now() - self.opened.get(key, -1e9) < AGAIN):
                return False
            self.card, self.list, self.back = key, False, False
            self.opened[key] = self.now()
        self.states.setdefault(key, (OFF, ""))
        self.draw()
        return True

    def check(self, wait: bool = False) -> None:
        """Everything at once, each looked up now. They appear as "looking" and get their real state one by one."""
        with self.lock:
            self.list, self.card, self.back, self.turn = True, "", False, self.turn + 1
            turn, self.states = self.turn, {}
        self.draw()
        def look(k: str) -> None:
            self.state(k)
            if self.turn == turn:
                self.draw()
        ts = [threading.Thread(target=look, args=(k,), daemon=True, name="need-" + k) for k in self.shown()]
        for t in ts:
            t.start()
        if wait:
            for t in ts:
                t.join(25)

    def close(self) -> None:
        with self.lock:
            self.card, self.list, self.back, self.turn = "", False, False, self.turn + 1
        self.show(None)

    def words(self, key: str) -> dict:
        n, ar = ALL[key], self.lang() == "ar"
        st, detail = self.states.get(key, ("", ""))
        why, button = n.why[ar], n.button[ar]
        if key == "claude" and detail == "not installed":
            button, why = NO_CLI[0][ar], NO_CLI[1][ar]
        waits = key in self.waiting
        if key == "mic" and detail == "no microphone":
            why = NO_MIC[ar]
        elif waits and st != OK and n.after[ar]:
            why = n.after[ar]
        elif self.broke == key and st != OK:
            why = "ما ضبط الحين. تأكد من النت واضغط مرة ثانية." if ar else "That didn't work just now. Check the internet, then press it again."
        pic = "speaker.wave.2.fill" if key == "voice" and st == OK else n.pic
        return {"key": key, "pic": pic, "tint": list(n.tint), "title": NAMES[key][ar] if st == OK else n.title[ar], "name": NAMES[key][ar], "later": "مو الحين" if ar else "Not now", "why": why, "button": button, "must": n.must, "state": "wait" if waits and st != OK else st or "look",
                "note": self._note(st, detail, ar)}

    @staticmethod
    def _note(st: str, detail: str, ar: bool) -> str:
        if st == OK:
            return "شغال" if ar else "Ready"
        if st == UNKNOWN:
            return "ما قدرت أتأكد" if ar else "Couldn't check"
        words = {"not installed": "مو مثبت", "no microphone": "ما فيه مايك", "not allowed": "مو مسموح", "switched off": "مقفل من الأتمتة", "not asked yet": "ما سألت للحين", "signed out": "مو مسجل دخول", "off": "مقفل"}
        return (words.get(detail, detail or "مقفل") if ar else (detail or "off").capitalize()) if st else ("أشوف…" if ar else "Looking…")

    def shown(self) -> list[str]:
        """The whole list, without optional parts that are not on this Mac: no card may offer what it can't switch on."""
        absent = getattr(self.app, "absent", None)
        gone = absent() if absent else ()
        return [k for k in ALL if k not in gone]

    def draw(self) -> None:
        ar = self.lang() == "ar"
        with self.lock:
            if self.card:
                self.show({"mode": "one", "lang": "ar" if ar else "en", "items": [self.words(self.card)]})
            elif self.list:
                items = [self.words(k) for k in self.shown()]
                bad, open_ = sum(i["state"] in (OFF, "wait") for i in items if i["must"]), sum(i["state"] == "look" for i in items)
                unsure = sum(i["state"] == UNKNOWN for i in items if i["must"])
                head = (("أشوف كل شي…" if ar else "Looking at everything…") if open_ else (f"باقي {bad}" if ar else f"{bad} thing{'s' * (bad != 1)} still missing") if bad
                        else (f"{unsure} ما قدرت أتأكد منه" if ar else f"{unsure} I couldn't check") if unsure else ("كل اللي أحتاجه جاهز" if ar else "Everything I need is ready"))
                self.show({"mode": "list", "lang": "ar" if ar else "en", "head": head, "items": items})

    # ---- doing -----------------------------------------------------------------------------------------------------
    def fix(self, key: str) -> None:
        """His click. Opens the right place, then watches until it is really done."""
        if key not in ALL or key in self.waiting:
            return
        self.waiting[key], self.broke = self.now(), ""
        if self.list and (key in PANES or key == "myvoice"):    # the long list would lie over the page he has to use, or push the lines he reads off the screen: only this one stays, small, and the list comes back
            with self.lock:
                self.card, self.list, self.back = key, False, True
        self.draw()
        threading.Thread(target=self._fix, args=(key,), daemon=True, name="fix-" + key).start()

    def give_up(self, key: str) -> None:
        """It ended without being done (he closed the lesson): its button is back at once, and the list if he came from there."""
        self.waiting.pop(key, None)
        if self.card == key:
            self.check() if self.back else self.close()
        elif self.list:
            self.draw()

    def _fix(self, key: str) -> None:
        mine = self.waiting.get(key)
        try:
            st = self.state(key)
            if st[0] != OK:
                if key in self.fixes:
                    self.fixes[key]()
                elif self.app and self.app.fix(key):
                    pass
                elif key == "claude":
                    _sign_in(fresh=st[1] == "not installed")
                elif key == "cable":
                    if not self._cable():
                        return
                    return self._done(key)              # the sound system only shows it to a program that starts now: app.connected() opens her again
                elif key in PANES and not (key in ("calendar", "contacts") and st[1] == "not asked yet"):
                    _pane("sound" if st[1] == "no microphone" else "through" if st[1] == "switched off" else key)
                elif key in PANES:
                    import maclife
                    maclife.ask_him(key)
                elif key in ("spotify", "whatsapp") and self._app(key):
                    pass
                elif key in GET:
                    subprocess.run(["/usr/bin/open", GET[key]], check=False)
            self._watch(key)
        except Exception as e:  # noqa: BLE001
            self.log(f"[needs: {key} could not be opened: {type(e).__name__}: {e}]")
        finally:
            if self.waiting.get(key) == mine:           # not what he clicked again meanwhile
                self.waiting.pop(key, None)
                if self.card or self.list:
                    self.draw()

    def _app(self, key: str) -> bool:
        """The app from its makers, downloaded, checked and put into Applications by her. False: its own page has to do."""
        import ability_tools
        try:
            said = ability_tools.get_app("WhatsApp" if key == "whatsapp" else "Spotify", install=True, lang=self.lang())
            self.log(f"[needs: {key}: {said[:120]}]")
            return not said.startswith("It didn't work")
        except Exception as e:  # noqa: BLE001
            self.log(f"[needs: {key} could not be fetched: {e}]")
            return False

    def _cable(self) -> bool:
        """BlackHole, put in place by her. False when he closed the password question or it didn't work; then the card says so."""
        import cable
        try:
            cable.install(options.WORKDIR, "ar" if self.lang() == "ar" else "en")
            return True
        except cable.NotNow:
            return False
        except Exception as e:  # noqa: BLE001
            self.log(f"[needs: BlackHole could not be installed: {e}]")
            self.broke = "cable"                        # said on the card; no web page opens by itself
            return False

    def _watch(self, key: str) -> None:
        was, end, mine = self.states.get(key, ("", ""))[1], self.now() + PATIENCE, self.waiting.get(key)
        while self.now() < end and self.waiting.get(key) == mine:
            st, detail = self.state(key)
            if st == OK:
                return self._done(key)
            if key == "claude" and was == "not installed" and detail == "signed out":      # the program is there now: next, the account
                was = detail
                self.fixes[key]() if key in self.fixes else None         # the same Terminal window goes on with the sign-in
                self.draw()
            if self.card != key and not self.list:       # he put the card away: she stops looking
                return
            if was == "not asked yet" and detail in ("not allowed", "switched off"):      # he answered no: that is an answer
                return
            self.sleep(LOOK)

    def _done(self, key: str) -> None:
        self.log(f"[needs: {key} is ready]")
        self.waiting.pop(key, None)
        self.draw()
        ask, t = self.asks.pop(key, ("", 0.0))
        self.ready(key, ask if self.now() - t < PATIENCE else "")
        if self.card == key:                             # "Ready" stands a moment, then it goes
            self.sleep(1.2 if self.back else 2.2)
            if self.card == key:
                self.check() if self.back else self.close()
