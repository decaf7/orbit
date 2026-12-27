"""Orbit in a call with others: seen, heard, or both.

Seen: the switch "Unhide on screen share" in her menu, or the user's word, until it is switched off; every start begins hidden. Her stage windows become
visible to screen sharing. Notes, reminders, pins, cards and the menu are other windows: they stay hidden.
Heard: only when the user tells her to talk to them, until told otherwise or the call ends. The Mac's microphone becomes the silent cable for that time. A small
helper (call_sharing.py --bridge) sends the real microphone and her voice into it, and takes her out of the microphone when she speaks from loudspeakers, or the
others would hear her twice.
Whatever happens to the app, the helper sees its input end and gives the microphone back; voice_message.back() does it again at start."""
from __future__ import annotations

import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

import voice_message as V

SR, BLOCK = 48000, 480
KEEP, MOST = 1440, 3840         # samples waiting between the two devices: usual, and where it skips ahead
QUIET = 0.12                    # volume of the user's microphone while she speaks from loudspeakers


class Pipe:
    """Sound from one clock to another: a little stock, no growing delay, no clicks when it runs dry."""

    def __init__(self, keep: int = KEEP) -> None:
        self.buf, self.lock, self.keep, self.on = np.zeros(0, np.float32), threading.Lock(), keep, False

    def put(self, x: np.ndarray) -> None:
        with self.lock:
            self.buf = np.concatenate((self.buf, x))
            if len(self.buf) > MOST:
                self.buf = self.buf[-self.keep:]

    def take(self, n: int) -> np.ndarray:
        with self.lock:
            if not self.on and len(self.buf) < self.keep:
                return np.zeros(n, np.float32)
            self.on = len(self.buf) >= n
            out, self.buf = self.buf[:n], self.buf[n:]
        return out if len(out) == n else np.concatenate((out * np.linspace(1, 0, len(out), dtype=np.float32), np.zeros(n - len(out), np.float32)))


class Mix:
    """The user's microphone and her voice, as the others hear it."""

    def __init__(self, loud: bool) -> None:
        self.his, self.her, self.loud, self.gain, self.spoke = Pipe(), Pipe(), loud, 1.0, -1e9
        self.ref, self.ec = Pipe(BLOCK), None           # what the loudspeakers say
        self.want, self.pow, self.knows, self.heard = 1.0, [1e-9, 1e-9], False, 0.0
        self.quick, self.first = [0.7, 1.4, 2.4, 4.0], deque(maxlen=300)                     # seconds of her voice after which it learns; her last 3 s
        self.since, self.box = None, []                 # what came in while it learns; the one that has learnt

    def mic(self, x: np.ndarray) -> None:
        """The microphone without her voice, so the user stays as loud as before, also when talking over her.
        Only until the room is learnt (a second or two) the microphone is turned down while she speaks."""
        if not self.loud:
            return self.his.put(x)
        import aec
        ref = self.ref.take(len(x))
        if self.ec is None:
            self.ec = aec.EchoCanceller(SR)
        if self.since is not None:
            self.since.append((x, ref))
            if self.box:
                new, better = self.box.pop()
                if better:                              # it first hears what was said meanwhile
                    for a, b in self.since[:-1]:
                        new.process(a, b)
                    self.ec = new
                self.since = None
        out = self.ec.process(x, ref)[:len(x)]
        out = np.pad(out, (0, len(x) - len(out)))
        if self.quick or self.since is not None:
            self.first.append((x, ref, out))
        if np.mean(ref ** 2) > 1e-5:
            self.heard += len(x) / SR
            self.pow = [0.93 * a + 0.07 * float(np.mean(b ** 2)) for a, b in zip(self.pow, (x, out))]
            self.knows = self.knows or self.heard > 1 and self.pow[1] < 0.03 * self.pow[0]   # 15 dB of her are gone: it knows the room
            self.want = 1.0 if self.knows or self.heard > 2 and self.pow[1] > 0.6 * self.pow[0] else QUIET
            if self.quick and self.since is None and self.heard > self.quick[0]:
                self.quick.pop(0)
                self.since = []
                threading.Thread(target=self._learn, args=(list(self.first),), daemon=True).start()
        self.his.put(out)

    def _learn(self, first: list) -> None:
        """Her first seconds three times over, beside the running call, so that nobody hears a gap."""
        import aec
        x, ref, out = (np.concatenate(k) for k in zip(*first))
        new, n = aec.EchoCanceller(SR), int(0.6 * SR)
        for _ in range(3):
            y = new.process(x, ref)
        self.box.append((new, bool(np.mean(y[-n:] ** 2) < 0.64 * np.mean(out[-n:] ** 2))))

    def block(self, n: int, now: float) -> np.ndarray:
        her = self.her.take(n)
        if np.abs(her).max(initial=0) > 0.003:
            self.spoke = now
        want = self.want if self.loud and now - self.spoke < 0.35 else 1.0
        ramp = np.linspace(self.gain, want, n, dtype=np.float32) if want != self.gain else want
        self.gain = want
        return np.clip(self.his.take(n) * ramp + her, -1, 1)


def bridge(mic: str, loud: bool) -> None:
    """The helper: its own process, so that a sound device that hangs never hangs Orbit. The first line it reads is the token, because arguments can be read by everybody on this Mac."""
    import sounddevice as sd
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    mix, key = Mix(loud), bytes.fromhex(sys.stdin.buffer.readline().decode())
    if not key:
        return                                  # the app was gone before it sent the token

    def listen() -> None:
        while True:
            d = s.recv(65536)
            if d.startswith(key):
                x = np.frombuffer(d[len(key):], np.float32)
                mix.her.put(x), mix.ref.put(x)
    threading.Thread(target=listen, daemon=True).start()
    todo: queue.SimpleQueue = queue.SimpleQueue()

    def clean() -> None:                        # not in the sound card's own thread: that one may never wait
        while True:
            x = todo.get()
            try:
                mix.mic(x)
            except Exception as e:              # noqa: BLE001 - whatever happens, his voice goes on
                if mix.loud:
                    print(f"her voice is no longer taken out of his microphone ({type(e).__name__}: {e})", flush=True)
                mix.loud = False
                mix.his.put(x)
    threading.Thread(target=clean, daemon=True).start()

    def hear(x, _n, _t, _s) -> None:
        todo.put(x[:, 0].copy())

    def speak(out, n, _t, _s) -> None:
        out[:] = mix.block(n, time.monotonic())[:, None]
    ins = next(i for i, d in enumerate(sd.query_devices()) if d["name"] == mic and d["max_input_channels"])
    try:
        with sd.InputStream(device=ins, channels=1, samplerate=SR, blocksize=BLOCK, dtype="float32", latency="low", callback=hear), \
             sd.OutputStream(device=V.cable(), channels=2, samplerate=SR, blocksize=BLOCK, dtype="float32", latency="low", callback=speak):
            print(json.dumps({"port": s.getsockname()[1]}), flush=True)
            sys.stdin.buffer.read()             # until the app says so, or is gone
    finally:
        give_back()


def give_back() -> None:
    """The user's microphone again, unless another one was chosen in the meantime."""
    if V.CABLES.search(V.Cable._name(V.input_now()) or ""):
        V.back()
    else:
        V.WAS.unlink(missing_ok=True)


class Share:
    def __init__(self, see, also, pin, log, told=lambda: None) -> None:
        """see(on): her windows; also(port, token) or also(None): where her voice goes too; pin(uid or ""): which microphone her ears keep."""
        self.see, self.also, self.pin, self.log, self.told = see, also, pin, log, told
        self.seen = self.heard = False
        self.p, self.lock = None, threading.RLock()

    def show(self, on: bool) -> None:
        if on != self.seen:
            self.seen = on
            self.see(on)
            self.log(f"[share: the others can {'now' if on else 'no longer'} see her]")
            self.told()

    def speak(self, on: bool) -> str:
        """"" when it worked, else what is wrong, in one word."""
        with self.lock:
            if on == self.heard:
                return ""
            if not on:
                self._stop()
                return ""
            try:
                return self._start()
            except Exception as e:  # noqa: BLE001 - whatever it is: his microphone first
                self.log(f"[share: {type(e).__name__}: {e}]")
                self._stop()
                return "failed"

    def _start(self) -> str:
        was = V.input_now()
        name, uid = V.Cable._name(was), V.uid(was)
        if V.cable() is None:
            return "cable"
        if V.CABLES.search(name) or not uid or V.WAS.exists():
            return "busy"
        dev = next(d for d in V.devices() if V.CABLES.search(V.Cable._name(d)))
        import sounddevice as sd
        loud = "speaker" in sd.query_devices(kind="output")["name"].lower()
        token = os.urandom(8).hex()
        self.p = p = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()), "--bridge", name, str(int(loud))],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        p.stdin.write(token.encode() + b"\n")
        p.stdin.flush()
        timer = threading.Timer(8, p.kill)
        timer.start()
        line = p.stdout.readline()
        timer.cancel()
        if not line:
            raise OSError("the helper did not start")
        self.pin(uid)                               # first her own ears, then the switch: she never hears herself through the cable
        V.WAS.write_text(uid)
        os.utime(V.WAS, (0, 0))                     # marks it as no voice message: her ears stay open
        self.also(json.loads(line)["port"], token)
        if not V.set_input(dev):
            raise OSError("the Mac didn't take the sound cable")
        self.heard = True
        threading.Thread(target=self._watch, args=(p,), daemon=True).start()
        self.log(f"[share: the others hear her now, with {name}{', her voice taken out of it' if loud else ''}]")
        return ""

    def _watch(self, p) -> None:
        for line in p.stdout:                       # it says little: only what went wrong
            self.log("✗ [share: " + line.decode(errors="replace").strip()[:200] + "]")
        p.wait()
        with self.lock:
            if self.p is p:
                self.log("[share: the helper ended; his microphone is back]")
                self._stop()

    def _stop(self) -> None:
        p, self.p, was, self.heard = self.p, None, self.heard, False
        self.also(None, "")
        give_back()
        self.pin("")
        if p:
            try:
                p.stdin.close()
                p.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()
        if was:
            self.log("[share: the others no longer hear her]")

    def end(self) -> None:
        self.show(False)
        self.speak(False)

    close = end


if __name__ == "__main__" and "--bridge" in sys.argv:
    k = sys.argv.index("--bridge")
    bridge(sys.argv[k + 1], sys.argv[k + 2] == "1")
