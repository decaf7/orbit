"""What she says herself, as it leaves the speakers: the reference her ears need to take her voice out of a plain microphone.

Outside calls macOS does that. During a call its voice processing has to be off (the others would hear Dev faintly), and before this
nothing took its place: she heard herself, took it for Dev and stopped after two words. The voice player sends every block it plays here."""
from __future__ import annotations

import os
import socket
import threading
import time

import numpy as np

from sysaudio import SR, SystemAudio

KEEP = 12.0             # seconds: a whole sentence is compared, and the timing is tuned on 6


_WIN = np.hanning(320).astype(np.float32)
_EDGES = np.unique(np.geomspace(3, 120, 17).astype(int))


def _pattern(x: np.ndarray) -> np.ndarray:
    n = len(x) // 160 - 1
    p = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, 320)[::160][:n] * _WIN)) ** 2
    return np.log(np.add.reduceat(p[:, :_EDGES[-1]], _EDGES[:-1], 1) + 1e-3)


class OwnVoice(SystemAudio):
    """The same questions as SystemAudio, about her voice only. Nothing is captured from the Mac."""

    early = 0.03        # it leaves for the speakers in a moment and reaches the microphone 30 to 150 ms later

    def __init__(self) -> None:         # not SystemAudio's: that one starts a screen capture
        self.buf, self.end_t, self.lock, self.ok = np.zeros(int(SR * KEEP), np.float32), 0.0, threading.Lock(), False
        self._old, self.total = np.zeros(2, np.float32), 0          # total: samples so far, the address of the next one
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port, self.token = self.sock.getsockname()[1], os.urandom(8).hex()
        threading.Thread(target=self._listen, daemon=True, name="own-voice").start()

    def listen(self, on: bool) -> tuple:
        """What Mouth.tap needs."""
        self.ok = on
        return (self.port, self.token) if on else (None, "")

    def _listen(self) -> None:
        key = bytes.fromhex(self.token)
        while True:
            d = self.sock.recv(65536)
            if self.ok and d.startswith(key):
                self.put(np.frombuffer(d[len(key):], np.float32), time.time())

    def put(self, x48: np.ndarray, t: float) -> None:
        """Blocks of 48 kHz, in order. The place comes from counting samples: when a packet arrives says little."""
        a = np.concatenate((self._old, x48))
        self._old = a[-2:]
        a = (a[:-2] + a[1:-1] + a[2:]) / 3
        a = a[:len(a) // 3 * 3:3]
        with self.lock:
            due = self.end_t + len(a) / SR
            if abs(t - due) > 0.08:                     # a pause of the player, or the first block
                gap = min(int(max(0.0, t - due) * SR), len(self.buf))
                a, due = np.concatenate((np.zeros(gap, np.float32), a))[-len(self.buf):], t
            else:
                due += 0.002 * (t - due)                # two clocks drift apart slowly
            n = len(a)
            self.buf = np.concatenate((self.buf[n:], a))
            self.end_t, self.total = due, self.total + n

    def at(self, t: float) -> int:
        """The address of the sample that was played at this time."""
        with self.lock:
            return self.total - round((self.end_t - t) * SR)

    def only_hers(self, mic: np.ndarray, until: float) -> bool:
        """Is there nothing but her in this untouched sound? The pattern over time and pitch, at the best delay up to 250 ms. In a pretend room her
        voice alone gave 0.76 to 0.87, with Dev in it mostly 0.44 to 0.71."""
        if len(mic) < SR // 2:
            return False
        ref = self.read(self.at(until) - len(mic) - SR // 4, len(mic) + SR // 4)
        if float(np.sqrt(np.mean(ref ** 2))) < 0.003:
            return False
        m, r = _pattern(mic), _pattern(ref)
        m = m - m.mean(0)
        size, best = float((m ** 2).sum()), 0.0
        for lag in range(len(r) - len(m) + 1):
            q = r[lag:lag + len(m)]
            q = q - q.mean(0)
            best = max(best, float((m * q).sum()) / float(np.sqrt(size * (q ** 2).sum()) + 1e-9))
        return best > 0.75

    def read(self, i: int, n: int) -> np.ndarray:
        """n samples from address i on; silence where there is nothing (yet)."""
        out = np.zeros(n, np.float32)
        with self.lock:
            first = self.total - len(self.buf)
            a, b = max(i, first), min(i + n, self.total)
            if b > a:
                out[a - i:b - i] = self.buf[a - first:b - first]
        return out
