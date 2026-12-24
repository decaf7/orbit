"""Three small sounds: she starts, she is done, something went wrong. Soft, short, and off with one switch.
Made here instead of taken from somewhere: two or three glassy notes with a quick, round start and a long fade."""
import io
import wave

import numpy as np

SR, LOUD = 44_100, 0.16
NOTES = {"start": ((0.0, 659.3, 0.16),), "done": ((0.0, 659.3, 0.20), (0.085, 987.8, 0.34)), "error": ((0.0, 440.0, 0.20), (0.11, 349.2, 0.32))}
_ready: dict = {}


def wav(name: str) -> bytes:
    notes = NOTES[name]
    out = np.zeros(int(SR * (max(at + secs for at, _, secs in notes) + 0.02)))
    for at, hz, secs in notes:
        t = np.arange(int(SR * secs)) / SR
        tone = np.sin(2 * np.pi * hz * t) + 0.22 * np.sin(4 * np.pi * hz * t) * np.exp(-t * 18) + 0.08 * np.sin(2 * np.pi * hz * 3.01 * t) * np.exp(-t * 30)
        tone *= np.minimum(1, t / 0.008) * np.exp(-t * 5 / secs) * np.minimum(1, (secs - t) / 0.03)
        i = int(at * SR)
        out[i:i + len(t)] += tone
    out *= LOUD / np.abs(out).max()
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    return f.getvalue()


def play(name: str, volume: float = 1.0) -> None:
    from AppKit import NSSound
    from Foundation import NSData
    if name not in NOTES:
        return
    if name not in _ready:
        raw = wav(name)
        _ready[name] = NSSound.alloc().initWithData_(NSData.dataWithBytes_length_(raw, len(raw)))
    s = _ready[name]
    s.stop()
    s.setVolume_(volume)
    s.play()
