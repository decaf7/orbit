"""A real voice message in her own voice: the app's own microphone button hears her.

While she speaks, the Mac's sound input is a silent cable: a sound device whose output is its own input, such as BlackHole (macOS
refuses the one Microsoft Teams brings along as an input). The microphone comes back at once afterwards. It is also written
down, so that a crash can't leave the user without one: back() runs when she starts."""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import re
import time

from options import WORKDIR

CABLES = re.compile(r"blackhole|loopback|vb-cable|soundflower", re.I)
NOTE = WORKDIR / "voice_note"           # the app she recorded a voice message in: its open microphone is no call
KEPT = WORKDIR / "ear_kept"            # her own ear holds on to the real microphone: the input may change now
WAS = WORKDIR / "mic_was"              # there while the input is the cable: the device it was before
RECORD = re.compile(r"voice (?:message|note)|record|microphone|رسالة صوتية|تسجيل|الميكروفون", re.I)
PAUSE = re.compile(r"^\W*(?:pause|stop)\b.*|إيقاف|ايقاف", re.I)
# The buttons beside a recording that is already there. "Pause voice message recording" doesn't begin one.
WAITING = re.compile(r"^\W*(?:pause|stop|resume|send|delete|discard|cancel)\b.*(?:voice|record)|(?:إيقاف|ايقاف|استئناف|إرسال|ارسال|حذف|إلغاء).*(?:صوت|تسجيل)", re.I)
NOT = re.compile(r"call|video|play|مكالمة|فيديو|تشغيل|" + WAITING.pattern, re.I)

_ca = ctypes.CDLL(ctypes.util.find_library("CoreAudio"))


class _Where(ctypes.Structure):
    _fields_ = [("what", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("part", ctypes.c_uint32)]


def _at(code: str) -> _Where:
    return _Where(int.from_bytes(code.encode(), "big"), int.from_bytes(b"glob", "big"), 0)


def input_now() -> int:
    dev, size = ctypes.c_uint32(0), ctypes.c_uint32(4)
    _ca.AudioObjectGetPropertyData(1, ctypes.byref(_at("dIn ")), 0, None, ctypes.byref(size), ctypes.byref(dev))
    return dev.value


def set_input(dev: int) -> bool:
    v = ctypes.c_uint32(dev)
    return _ca.AudioObjectSetPropertyData(1, ctypes.byref(_at("dIn ")), 0, None, 4, ctypes.byref(v)) == 0


def uid(dev: int) -> str:
    import objc
    ref, size = ctypes.c_void_p(0), ctypes.c_uint32(8)
    if _ca.AudioObjectGetPropertyData(dev, ctypes.byref(_at("uid ")), 0, None, ctypes.byref(size), ctypes.byref(ref)) or not ref.value:
        return ""
    return str(objc.objc_object(c_void_p=ref.value))


def devices() -> list[int]:
    size = ctypes.c_uint32(0)
    _ca.AudioObjectGetPropertyDataSize(1, ctypes.byref(_at("dev#")), 0, None, ctypes.byref(size))
    ids = (ctypes.c_uint32 * (size.value // 4))()
    _ca.AudioObjectGetPropertyData(1, ctypes.byref(_at("dev#")), 0, None, ctypes.byref(size), ids)
    return list(ids)


def listens(app: str) -> set[str] | None:
    """The microphones this app (its bundle id) has open right now, by their ids. None: macOS doesn't tell."""
    import objc

    def get(obj: int, code: str, scope: str = "glob") -> bytes | None:
        at, size = _Where(_at(code).what, int.from_bytes(scope.encode(), "big"), 0), ctypes.c_uint32(0)
        if _ca.AudioObjectGetPropertyDataSize(obj, ctypes.byref(at), 0, None, ctypes.byref(size)):
            return None
        buf = ctypes.create_string_buffer(size.value or 1)
        return None if _ca.AudioObjectGetPropertyData(obj, ctypes.byref(at), 0, None, ctypes.byref(size), buf) else buf.raw[:size.value]

    numbers = lambda raw: [int.from_bytes(raw[k:k + 4], "little") for k in range(0, len(raw or b""), 4)]     # noqa: E731
    if not (programs := numbers(get(1, "prs#"))):
        return None
    out = set()
    for p in programs:
        ref = get(p, "pbid")
        if ref and len(ref) == 8 and any(ref) and str(objc.objc_object(c_void_p=int.from_bytes(ref, "little"))).startswith(app) and any(get(p, "piri") or b""):
            out |= {uid(d) for d in numbers(get(p, "pdv#", "inpt"))}
    return out


def cable() -> int | None:
    """The place of the cable among the sound devices as sounddevice counts them, or None."""
    import sounddevice as sd
    return next((i for i, d in enumerate(sd.query_devices())
                 if CABLES.search(d["name"]) and d["max_input_channels"] and d["max_output_channels"]), None)


def back() -> bool:
    """The user's own microphone again. True when there was something to put back."""
    try:
        was = WAS.read_text().strip()
    except OSError:
        return False
    dev = next((d for d in devices() if uid(d) == was), None)
    ok = dev is None or set_input(dev)         # unplugged meanwhile: the Mac has chosen another one by itself
    if ok:
        WAS.unlink(missing_ok=True)
    return ok


def mark(app: str) -> None:
    """She is about to record in this app (its bundle id)."""
    if app:
        NOTE.write_text(app)


def hers(app: str) -> bool:
    """Is this app's open microphone only her voice message? WhatsApp keeps it open while a recording waits, and that must not
    count as a call, or she would not hear the user's "send it"."""
    try:
        return time.time() - os.stat(NOTE).st_mtime < 1800 and bool(was := NOTE.read_text().strip()) and app.startswith(was)
    except OSError:
        return False


def let_go(apps: list[str]) -> None:
    """The app has closed the microphone: the next time it opens it, it may be a call. Not in the first 20 s, when it has yet to open it."""
    try:
        if not any(hers(a) for a in apps) and time.time() - os.stat(NOTE).st_mtime > 20:
            NOTE.unlink(missing_ok=True)
    except OSError:
        pass


def busy() -> bool:
    """She speaks into the cable right now: her own ear must not take that for somebody talking."""
    try:
        return time.time() - os.stat(WAS).st_mtime < 180
    except OSError:
        return False


class Cable:
    """with Cable() as c: the input is the cable; c.say(sound, rate, stop) speaks into it."""

    def __enter__(self):
        import sounddevice as sd
        self.i = cable()
        if self.i is None:
            raise OSError("this Mac has no silent sound cable")
        name = sd.query_devices(self.i)["name"]
        dev = next((d for d in devices() if self._name(d) == name), None)
        if dev is None:
            raise OSError("the sound cable can't be chosen")
        if WAS.exists():
            raise OSError("the others on the call hear her through the cable right now")
        KEPT.unlink(missing_ok=True)
        WAS.write_text(uid(input_now()))
        end = time.monotonic() + 1.5                          # her ear sees this and holds on to the real microphone, so she goes on hearing the user
        while not KEPT.exists() and time.monotonic() < end:
            time.sleep(0.03)
        if not set_input(dev):
            back()
            raise OSError("the Mac didn't take the sound cable")
        self.uid = uid(dev)
        return self

    @staticmethod
    def _name(dev: int) -> str:
        import objc
        ref, size = ctypes.c_void_p(0), ctypes.c_uint32(8)
        if _ca.AudioObjectGetPropertyData(dev, ctypes.byref(_at("lnam")), 0, None, ctypes.byref(size), ctypes.byref(ref)) or not ref.value:
            return ""
        return str(objc.objc_object(c_void_p=ref.value))

    def say(self, a, sr: int, stop) -> bool:
        import sounddevice as sd
        with sd.OutputStream(device=self.i, channels=1, samplerate=sr, dtype="float32") as out:
            for k in range(0, len(a), sr // 10):
                if stop():
                    return False
                out.write(a[k:k + sr // 10].reshape(-1, 1).copy())
            time.sleep(0.25)
        return True

    def __exit__(self, *_):
        back()
