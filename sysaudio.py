"""Hears what the Mac itself is playing (videos, music, her own voice) so she can tell a video talking
from a person talking to her.

ScreenCaptureKit gives the system's audio output. When something was heard by the microphone, we
compare its loudness curve with the loudness curve of what the speakers played at the same moment:
if they move together, the mic only heard the speakers (a video); if not, a real person spoke.
"""
from __future__ import annotations

import threading
import time

import numpy as np

SR = 16000
KEEP = 30.0  # seconds of system audio kept
FRAME = 320  # 20 ms loudness frames


class SystemAudio:
    def __init__(self) -> None:
        self.buf = np.zeros(int(SR * KEEP), dtype=np.float32)
        self.end_t = 0.0  # time.time() of the last sample in buf
        self.lock = threading.Lock()
        self.ok = False
        self._stream = None
        threading.Thread(target=self._keep_alive, daemon=True).start()

    def _keep_alive(self) -> None:
        """Start capture, and start it again if it ever stops (display sleep, audio device change)."""
        while True:
            if not self.ok:
                self._start()
            elif time.time() - self.end_t > 15:
                try:
                    self._stream.stopCaptureWithCompletionHandler_(None)
                except Exception:
                    pass
                self.ok, self._stream = False, None
                continue
            time.sleep(5 if self.ok else 30)

    # ---- capture ------------------------------------------------------------
    def _start(self) -> None:
        try:
            import objc
            import ScreenCaptureKit as SCK
            from CoreMedia import CMSampleBufferGetDataBuffer, CMBlockBufferGetDataLength, CMBlockBufferCopyDataBytes

            got = threading.Event()
            box = {}

            def have(content, err):
                box["c"], box["e"] = content, err
                got.set()

            SCK.SCShareableContent.getShareableContentWithCompletionHandler_(have)
            if not got.wait(10) or box.get("c") is None or not box["c"].displays():
                return
            display = box["c"].displays()[0]
            filt = SCK.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, [])
            cfg = SCK.SCStreamConfiguration.alloc().init()
            cfg.setCapturesAudio_(True)
            cfg.setSampleRate_(SR)
            cfg.setChannelCount_(1)
            cfg.setExcludesCurrentProcessAudio_(True)
            cfg.setWidth_(2)
            cfg.setHeight_(2)
            cfg.setMinimumFrameInterval_((1, 1, 0, 0))  # 1 fps video: we only want the sound
            owner = self

            class Out(objc.lookUpClass("NSObject"), protocols=[objc.protocolNamed("SCStreamOutput")]):
                def stream_didOutputSampleBuffer_ofType_(self, stream, sbuf, kind):
                    if kind != 1:  # 1 = audio
                        return
                    try:
                        block = CMSampleBufferGetDataBuffer(sbuf)
                        n = CMBlockBufferGetDataLength(block)
                        err, data = CMBlockBufferCopyDataBytes(block, 0, n, None)
                        a = np.frombuffer(bytes(data), dtype=np.float32)
                        owner._push(a)
                    except Exception:
                        pass

            self._out = Out.alloc().init()
            stream = SCK.SCStream.alloc().initWithFilter_configuration_delegate_(filt, cfg, None)
            ok, err = stream.addStreamOutput_type_sampleHandlerQueue_error_(self._out, 1, None, None)
            if not ok:
                return
            started = threading.Event()
            def began(e):
                box["se"] = e
                started.set()

            stream.startCaptureWithCompletionHandler_(began)
            started.wait(10)
            if box.get("se") is None:
                self._stream = stream
                self.ok = True
                print("[hearing the Mac's own sound: on]", flush=True)
            else:
                print(f"·  (can't hear the Mac's own sound: {box.get('se')})", flush=True)
        except Exception as e:
            print(f"·  (system audio unavailable: {e})", flush=True)

    def _push(self, a: np.ndarray) -> None:
        with self.lock:
            n = min(len(a), len(self.buf))
            self.buf = np.roll(self.buf, -n)
            self.buf[-n:] = a[-n:]
            self.end_t = time.time()

    # ---- questions ------------------------------------------------------------
    def window(self, seconds: float, until: float) -> np.ndarray:
        """System audio for the `seconds` before time `until` (zeros where nothing played)."""
        with self.lock:
            end_t = self.end_t
            if not self.ok or time.time() - end_t > 2.0:  # no audio callbacks lately: nothing is playing
                return np.zeros(int(seconds * SR), dtype=np.float32)
            stop = len(self.buf) - int(max(0.0, end_t - until) * SR)
            start = max(0, stop - int(seconds * SR))
            out = self.buf[start:max(start, stop)].copy()
        want = int(seconds * SR)
        return out if len(out) >= want else np.concatenate([np.zeros(want - len(out), np.float32), out])

    def playing(self, seconds: float = 1.0, until: float | None = None) -> bool:
        w = self.window(seconds, until or time.time())
        return w.size > 0 and float(np.sqrt(np.mean(w ** 2))) > 0.003

    def is_echo(self, mic: np.ndarray, until: float | None = None) -> tuple[bool, float]:
        """Did the mic only hear the speakers? Returns (echo?, similarity 0..1)."""
        until = time.time() if until is None else until
        secs = len(mic) / SR
        sysa = self.window(secs + 0.4, until)
        if sysa.size < FRAME * 10 or float(np.sqrt(np.mean(sysa ** 2))) < 0.003:
            return False, 0.0  # the Mac was quiet: whatever the mic heard is a person
        m = _env(mic)
        s = _env(sysa)
        if len(m) < 10 or len(s) < len(m):
            return False, 0.0
        best, best_lag = -1.0, 0
        # the mic hears the speakers a little later; find the shift (0..400 ms) that lines them up
        for lag in range(0, min(21, len(s) - len(m) + 1)):
            c = _corr(m, s[len(s) - len(m) - lag: len(s) - lag])
            if c > best:
                best, best_lag = c, lag
        # Then, frequency by frequency: how much of what the mic heard can't be explained by what the
        # speakers played? A person's voice adds sound in places the video was quiet.
        end = len(sysa) - best_lag * FRAME
        aligned = sysa[max(0, end - len(mic)): end]
        extra = _unexplained(mic[-len(aligned):], aligned)
        return extra < 0.05, extra  # tested: speakers alone 0-6%, a person over them 13%+


def _env(a: np.ndarray) -> np.ndarray:
    n = len(a) // FRAME
    if n == 0:
        return np.zeros(0)
    e = np.sqrt(np.mean(a[: n * FRAME].reshape(n, FRAME) ** 2, axis=1) + 1e-9)
    return np.log(e)


def _corr(x: np.ndarray, y: np.ndarray) -> float:
    x = x - x.mean()
    y = y - y.mean()
    d = float(np.sqrt((x * x).sum() * (y * y).sum()))
    return float((x * y).sum() / d) if d > 0 else 0.0


def _spec(a: np.ndarray) -> np.ndarray:
    n = (len(a) - 512) // 256 + 1
    if n <= 0:
        return np.zeros((0, 257))
    idx = np.arange(512)[None, :] + 256 * np.arange(n)[:, None]
    return np.abs(np.fft.rfft(a[idx] * np.hanning(512), axis=1))


def _unexplained(mic: np.ndarray, sysa: np.ndarray) -> float:
    """Share (0..1) of the mic's speech-band energy that the speakers' sound doesn't account for."""
    M, S = _spec(mic)[:, 4:128], _spec(sysa)[:, 4:128]  # ~125 Hz - 4 kHz: where voices live
    if len(M) < 8:
        return 1.0
    loud = S > np.percentile(S, 60, axis=0, keepdims=True)
    ratio = np.where(loud, M / (S + 1e-9), np.nan)
    h = np.nanmedian(ratio, axis=0)  # how the room carries each frequency from speaker to mic
    h = np.where(np.isfinite(h), h, np.nanmedian(h) if np.isfinite(np.nanmedian(h)) else 0)
    pred = S * h[None, :] * 1.6  # generous: room echo smears sound
    resid = np.maximum(M - pred, 0)
    return float((resid ** 2).sum() / ((M ** 2).sum() + 1e-12))
