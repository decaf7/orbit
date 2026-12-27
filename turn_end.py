"""Has the user finished, or is it only a pause to think? (Smart Turn v3.2, BSD-2, runs on the CPU in ~15 ms.)

It listens to the melody of the voice, not the words, so "open the..." with a pause is not cut off and
"open the mail." is answered at once. Works for English and Arabic.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

MODEL = Path.home() / ".orbit" / "turn" / "smart-turn-v3.2-cpu.onnx"
SR, SECONDS, HOP, NFFT, MELS = 16000, 8, 160, 400, 80


def _mel_filters() -> np.ndarray:
    """80 triangular filters on the Slaney mel scale: what the model was trained on."""
    def hz(m):
        return np.where(m < 15, 200 * m / 3, 1000 * np.exp(np.log(6.4) / 27 * (m - 15)))
    top = 15 + np.log(8000 / 1000) * 27 / np.log(6.4)
    pts, f = hz(np.linspace(0, top, MELS + 2)), np.linspace(0, SR / 2, NFFT // 2 + 1)
    up = (f[None] - pts[:-2, None]) / np.diff(pts)[:-1, None]
    down = (pts[2:, None] - f[None]) / np.diff(pts)[1:, None]
    return (np.maximum(0, np.minimum(up, down)) * (2 / (pts[2:] - pts[:-2]))[:, None]).astype(np.float32)


class TurnEnd:
    def __init__(self) -> None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.inter_op_num_threads = 2, 1
        self.sess = ort.InferenceSession(str(MODEL), sess_options=o, providers=["CPUExecutionProvider"])
        self.mel, self.win = _mel_filters(), np.hanning(NFFT + 1)[:-1].astype(np.float32)

    def features(self, audio: np.ndarray) -> np.ndarray:
        n = SR * SECONDS
        a = audio[-n:].astype(np.float32)
        a = np.pad(a, (n - len(a), 0))                    # the newest sound sits at the end
        a = (a - a.mean()) / np.sqrt(a.var() + 1e-7)
        a = np.pad(a, NFFT // 2, mode="reflect")
        fr = np.lib.stride_tricks.sliding_window_view(a, NFFT)[::HOP][: n // HOP]
        power = np.abs(np.fft.rfft(fr * self.win, axis=1)).astype(np.float32) ** 2
        m = np.log10(np.maximum(self.mel @ power.T, 1e-10))
        return ((np.maximum(m, m.max() - 8) + 4) / 4)[None].astype(np.float32)

    def __call__(self, audio: np.ndarray) -> float:
        """0..1: how finished this sounds."""
        return float(self.sess.run(None, {"input_features": self.features(audio)})[0].reshape(-1)[0])


def available() -> bool:
    return MODEL.exists()
