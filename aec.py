"""Echo cancellation: removes what the Mac itself is playing (music, videos, her own voice) from the
microphone, so only people in the room remain. The same idea smart speakers and call apps use.

The reference is the Mac's real output, captured by sysaudio.SystemAudio. SpeexDSP's adaptive filter
learns how that sound reaches the mic (speaker, room, delay) and subtracts it; its preprocessor then
suppresses what's left of the echo.
"""
from __future__ import annotations

import ctypes
import ctypes.util
from pathlib import Path

import numpy as np

SR = 16000
FRAME = 160            # 10 ms
TAIL = SR * 3 // 10    # the filter covers 300 ms of room echo; 500 learnt slower, 200 left more
SUPPRESS, SUPPRESS_ACTIVE, DENOISE = -30, -6, 0  # gentle: keeps the user's voice at its real loudness

_lib = None


def _load():
    global _lib
    if _lib is None:
        own = Path(__file__).resolve().parent / "native/libspeexdsp.dylib"         # built by setup (app/helpers.py)
        lib = ctypes.CDLL(str(own) if own.exists() else ctypes.util.find_library("speexdsp") or "/opt/homebrew/lib/libspeexdsp.dylib")
        lib.speex_echo_state_init.restype = ctypes.c_void_p
        lib.speex_echo_state_init.argtypes = [ctypes.c_int, ctypes.c_int]
        lib.speex_echo_cancellation.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        lib.speex_echo_ctl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        lib.speex_echo_state_reset.argtypes = [ctypes.c_void_p]
        lib.speex_preprocess_state_init.restype = ctypes.c_void_p
        lib.speex_preprocess_state_init.argtypes = [ctypes.c_int, ctypes.c_int]
        lib.speex_preprocess_ctl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        lib.speex_echo_state_destroy.argtypes = lib.speex_preprocess_state_destroy.argtypes = [ctypes.c_void_p]
        lib.speex_echo_state_destroy.restype = lib.speex_preprocess_state_destroy.restype = None
        lib.speex_preprocess_run.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        _lib = lib
    return _lib


class EchoCanceller:
    def __init__(self, sr: int = SR) -> None:
        lib = _load()
        self.frame = sr // 100
        self.st = lib.speex_echo_state_init(self.frame, sr * 3 // 10)
        rate = ctypes.c_int(sr)
        lib.speex_echo_ctl(self.st, 24, ctypes.byref(rate))            # SPEEX_ECHO_SET_SAMPLING_RATE
        self.pp = lib.speex_preprocess_state_init(self.frame, sr)
        lib.speex_preprocess_ctl(self.pp, 24, ctypes.c_void_p(self.st))  # SET_ECHO_STATE: suppress leftovers
        for req, val in ((0, DENOISE), (2, 0), (20, SUPPRESS), (21, SUPPRESS_ACTIVE)):
            # DENOISE, AGC off, ECHO_SUPPRESS, ECHO_SUPPRESS_ACTIVE (how hard leftovers are pushed down
            # while someone talks: -15 dB also pushed the person's own voice down, who then had to shout)
            v = ctypes.c_int(val)
            lib.speex_preprocess_ctl(self.pp, req, ctypes.byref(v))
        self._rest_mic = np.zeros(0, np.float32)
        self._rest_ref = np.zeros(0, np.float32)

    def __del__(self) -> None:                      # quick learning makes a new one several times
        try:
            _lib.speex_echo_state_destroy(self.st), _lib.speex_preprocess_state_destroy(self.pp)
        except (AttributeError, TypeError):
            pass

    def reset(self) -> None:
        _load().speex_echo_state_reset(self.st)

    def process(self, mic: np.ndarray, ref: np.ndarray) -> np.ndarray:
        """mic and ref: float32 16 kHz, same length and time-aligned. Returns the cleaned mic."""
        lib = _load()
        mic = np.concatenate([self._rest_mic, mic.astype(np.float32)])
        ref = np.concatenate([self._rest_ref, ref.astype(np.float32)])
        n = (min(len(mic), len(ref)) // self.frame) * self.frame
        self._rest_mic, self._rest_ref = mic[n:], ref[n:len(mic)]
        m16 = np.clip(mic[:n] * 32767, -32768, 32767).astype(np.int16)
        r16 = np.clip(ref[:n] * 32767, -32768, 32767).astype(np.int16)
        out = np.empty_like(m16)
        for k in range(0, n, self.frame):
            o = out[k:k + self.frame]
            lib.speex_echo_cancellation(self.st, m16[k:].ctypes.data, r16[k:].ctypes.data, o.ctypes.data)
            lib.speex_preprocess_run(self.pp, o.ctypes.data)
        return out.astype(np.float32) / 32767


def best_delay(mic: np.ndarray, ref: np.ndarray, max_ms: int = 500) -> int:
    """How many samples later the mic hears the speakers (by cross-correlating loudness curves)."""
    hop = 80  # 5 ms
    def env(a):
        n = len(a) // hop
        return np.sqrt(np.mean(a[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-9)
    m, r = env(mic), env(ref)
    m = (m - m.mean()) / (m.std() + 1e-9)
    r = (r - r.mean()) / (r.std() + 1e-9)
    best, lag = -1e9, 0
    for d in range(0, min(max_ms // 5, len(m) - 10)):
        c = float(np.dot(m[d:], r[: len(m) - d])) / (len(m) - d)
        if c > best:
            best, lag = c, d
    return lag * hop


def best_shift(mic: np.ndarray, ref: np.ndarray, history: float = 0.5) -> float | None:
    """How early to feed the Mac's sound to the canceller, chosen by trying timings and keeping
    the one that removes the most. `ref` holds `history` seconds more than `mic`, before it.
    Takes ~0.25 s for 6 s of audio. On recordings it removed 14-16 dB of her own voice where the
    fixed "100 ms early" rule removed 8-9 dB."""
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)) + 1e-9)
    h = int(history * SR)
    d = best_delay(mic, ref[h:]) / SR
    if not 0.03 <= d <= 0.45:
        return None
    best, best_db = None, 3.0  # below 3 dB nothing is really being cancelled: keep the old timing
    for sh in np.arange(max(0.0, d - 0.14), d + 0.005, 0.02):
        ec, out, n = EchoCanceller(), [], int(sh * SR)
        for k in range(0, len(mic) - 512, 512):
            s = k - n + h
            c = ec.process(mic[k:k + 512], ref[s:s + 512])[:512]
            out.append(np.pad(c, (0, 512 - len(c))))
        c = np.concatenate(out)
        half = len(c) // 2
        db = 20 * np.log10(rms(mic[half:len(c)]) / rms(c[half:]))
        if db > best_db:
            best, best_db = float(sh), db
    return best
