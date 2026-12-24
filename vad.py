"""Speech detector (Silero VAD, MIT licence, runs locally on CPU in ~0.1 ms per block).

Replaces "is it loud?" with "is a person speaking?": it hears normal and quiet voices, and it
doesn't mistake music or leftover echo for speech, so nobody has to shout.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

MODEL = Path.home() / ".orbit" / "vad" / "silero_vad.onnx"
WINDOW = 512  # samples at 16 kHz (32 ms); the model's fixed input size


class SpeechDetector:
    def __init__(self) -> None:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self.sess = ort.InferenceSession(str(MODEL), sess_options=opts, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self) -> None:
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.ctx = np.zeros(64, dtype=np.float32)  # the model expects 64 samples of context before each window

    def __call__(self, block: np.ndarray) -> float:
        """Probability (0..1) that this 512-sample block is speech."""
        x = np.concatenate([self.ctx, block.astype(np.float32)])[None, :]
        out, self.state = self.sess.run(None, {"input": x, "state": self.state, "sr": np.array(16000, dtype=np.int64)})
        self.ctx = block[-64:].astype(np.float32)
        return float(out[0][0])


def available() -> bool:
    return MODEL.exists()
