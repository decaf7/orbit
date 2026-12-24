"""Only his voice: tells him from other people, and takes other people out of a clip.

    him = OnlyHim(); ears = Ears(..., gate=him)
    him.enroll(audio)            learn him from 6 s or more of him talking, alone (16 kHz mono float32)
    him.ready                    True once he has done that and the models are on this disk
    him.score(audio) / .cut      how much this voice is his, and the value that counts as him
    him.clean(audio) -> audio    the same clip without the other voices; same length, the raw sound when unsure
    s = him.stream(); s.push(block); s.flush()     the same, block by block, 24 ms behind

clean() is only for English close to the Mac while somebody else talks. In tests it took recognition errors there
from 20 % to 2 %, but it damaged Arabic, and with room echo it helped nobody. Ears uses score() only.

Models: the voxlock ONNX files (Apache-2.0), run on the processor, not on her voice's GPU.
Everything about his voice stays in ~/.orbit/voiceprint and is never sent anywhere.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import numpy as np

SR, HOP, NFFT, PAD = 16000, 128, 512, 256
SAMPLE = 3 * SR                 # the separator wants exactly this much of his voice
MIN_ENROLL = 6 * SR
REPO, REVISION = "arbazsiddiqui/voxlock", "1df3074af3359070ec1c08d9627f3a28d711b9b9"
DIR = Path.home() / ".orbit" / "voiceprint"
WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(NFFT) / NFFT)).astype(np.float32) ** 2
GAIN = -0.5                     # the network answers at about -2x
# Share of the loudness that is left after cleaning. Above KEPT nobody else was talking, and cleaning can only do
# harm. Below LOST it was not him, or it lost him: that happens with room echo and with some Arabic voices.
LOST, KEPT = 0.60, 0.95
CUT = float(os.environ.get("VOICE_MATCH", "0.25"))


def mono(x) -> np.ndarray:
    return np.nan_to_num(np.asarray(x, np.float32).reshape(-1))


def rms(x) -> float:
    return float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0


def loudest(x: np.ndarray, n: int = SAMPLE) -> np.ndarray:
    """The n samples with the most voice in them."""
    if len(x) <= n:
        return np.pad(x, (0, n - len(x)))
    e = (x[:len(x) // 160 * 160].reshape(-1, 160) ** 2).mean(1)
    i = int(np.convolve(e, np.ones(n // 160), "valid").argmax()) * 160
    return x[i:i + n]


class Separator:
    """The network: spectrum frames in, his frames out. Only its memory (h, c) crosses from frame to frame."""

    def __init__(self, threads: int = 2) -> None:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")     # idle threads sleep
        load = lambda f: ort.InferenceSession(
            hf_hub_download(REPO, f"onnx/v2/{f}.onnx", revision=REVISION, local_files_only=True), so,
            providers=["CPUExecutionProvider"])
        self.enroll, self.chunk = load("enroll"), load("chunk_int8")
        self.shape = tuple(next(i.shape for i in self.chunk.get_inputs() if i.name == "h"))

    def voice(self, sample: np.ndarray) -> dict:
        return dict(zip(("enroll_n", "k", "v"), self.enroll.run(None, {"enroll": sample[None]})))


class Stream:
    def __init__(self, net: Separator, voice: dict) -> None:
        self.net, self.voice = net, voice
        self.h, self.c = np.zeros(net.shape, np.float32), np.zeros(net.shape, np.float32)
        self.head, self.buf = np.zeros(0, np.float32), None
        self.sum, self.env = np.zeros(NFFT, np.float32), np.zeros(NFFT, np.float32)
        self.skip, self.n_in, self.n_out = PAD, 0, 0

    def _run(self) -> np.ndarray:
        out = []
        while len(self.buf) >= NFFT:
            k = min(100, 1 + (len(self.buf) - NFFT) // HOP)
            fr, self.h, self.c = self.net.chunk.run(None, {
                "wav": self.buf[None, :(k - 1) * HOP + NFFT], **self.voice, "h": self.h, "c": self.c})
            total = np.concatenate([self.sum, np.zeros(k * HOP, np.float32)])
            env = np.concatenate([self.env, np.zeros(k * HOP, np.float32)])
            for j in range(k):
                total[j * HOP:j * HOP + NFFT] += fr[0, j]
                env[j * HOP:j * HOP + NFFT] += WINDOW
            n = k * HOP                             # no later frame touches these
            y = total[:n] / np.where(env[:n] > 1e-11, env[:n], 1.0) * GAIN
            self.sum, self.env, self.buf = total[n:], env[n:], self.buf[n:]
            cut = min(self.skip, n)
            self.skip -= cut
            out.append(y[cut:])
        return np.concatenate(out).astype(np.float32) if out else np.zeros(0, np.float32)

    def push(self, x) -> np.ndarray:
        x = mono(x)
        self.n_in += len(x)
        if self.buf is None:
            self.head = np.concatenate([self.head, x])
            if len(self.head) <= PAD:
                return np.zeros(0, np.float32)
            self.buf = np.concatenate([self.head[1:PAD + 1][::-1], self.head])   # mirrored start, as it was trained
        else:
            self.buf = np.concatenate([self.buf, x])
        y = self._run()
        self.n_out += len(y)
        return y

    def flush(self) -> np.ndarray:
        """The last samples still held back. The stream is over after this."""
        if self.buf is None:
            return self.head
        x = np.concatenate([self.buf, self.buf[-PAD - 1:-1][::-1]])
        frames = 1 + max(0, -(-(len(x) - NFFT) // HOP))
        self.buf = np.pad(x, (0, max(0, (frames - 1) * HOP + NFFT - len(x))))
        y = self._run()
        tail = self.sum / np.where(self.env > 1e-11, self.env, 1.0) * GAIN
        return np.concatenate([y, tail])[:max(0, self.n_in - self.n_out)].astype(np.float32)


class Ecapa:
    """The voiceprint model."""

    MODEL = "speechbrain/spkrec-ecapa-voxceleb"

    def __init__(self) -> None:
        import torch
        import speechbrain.inference.speaker as speakers
        self.torch, kept = torch, DIR / "ecapa"
        self.net = speakers.EncoderClassifier.from_hparams(self.MODEL, savedir=str(kept), run_opts=dict(device="cpu"))

    def __call__(self, x: np.ndarray) -> np.ndarray:
        with self.torch.no_grad():
            v = self.net.encode_batch(self.torch.from_numpy(x[None])).squeeze().numpy()
        return v / max(float(np.sqrt(v @ v)), 1e-9)      # length one, so two of them compare by a plain product


class OnlyHim:
    def __init__(self, folder: Path = DIR, log=print, net=None, embed=None) -> None:
        """net / embed can be replaced in tests. The models load on first use, not while the app starts."""
        self.folder, self.log = Path(folder), log
        self._net, self._embed, self._voice = net, embed, None
        self._broken: set[str] = set()
        self._lock = threading.RLock()
        self.cut = CUT
        self.owner = self._read("owner.npy")        # the voiceprint; None = the voice lock is off
        self.sample = self._read("sample.npy")      # 3 s of him, for the separator
        self.prints = self._read("prints.npy")      # one for each way he talks, after the long recording
        if (cut := self._read("cut.npy")) is not None and self.prints is not None:
            self.cut = float(cut)
        self.floor = self._floor(self.cut)

    def _read(self, name: str) -> np.ndarray | None:
        try:
            return np.load(self.folder / name, allow_pickle=False)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as e:
            self.log(f"[only his voice: {name} is damaged ({e}); he has to record his voice again]")
            return None

    def _model(self, kind: str):
        """The loaded model, or None when it is missing; says so once."""
        with self._lock:
            have = self._net if kind == "separator" else self._embed
            if have is None and kind not in self._broken:
                try:
                    have = Separator() if kind == "separator" else Ecapa()
                except Exception as e:
                    self._broken.add(kind)
                    self.log(f"[only his voice: {kind} unavailable: {type(e).__name__}: {str(e)[:150]}]")
                if kind == "separator":
                    self._net = have
                else:
                    self._embed = have
            return have

    # ---- learning him ------------------------------------------------------------
    def enroll(self, audio, ways: list | None = None) -> bool:
        """False, with the reason in the log and nothing changed, when the recording is not good enough.
        ways: the same person talking in several ways (normal, quiet, far, ...), one clip each. Every way gets its own print, and
        what counts as him is measured on his own voice instead of guessed."""
        x = mono(audio)
        parts = [x[i:i + SAMPLE] for i in range(0, max(1, len(x) - SAMPLE + 1), SAMPLE // 2)]
        top = max((rms(p) for p in parts), default=0.0)
        parts = [p for p in parts if len(p) == SAMPLE and rms(p) > max(0.002, (0.1 if ways else 0.3) * top)]      # quiet and far on purpose
        if len(x) < MIN_ENROLL or len(parts) < 3:
            self.log("[only his voice: too little speech in the recording; 6 seconds of talking are needed]")
            return False
        embed = self._model("voiceprint")
        if embed is None:
            return False
        unit = lambda v: (v / (np.linalg.norm(v) + 1e-9)).astype(np.float32)
        E = np.stack([unit(embed(p)) for p in parts])
        mid = unit(np.median(E, axis=0))
        his = E @ mid > 0.3                             # somebody else in the room, a slammed door
        if his.mean() < 0.7:
            self.log(f"[only his voice: {np.sum(~his)} of {len(his)} pieces sound like somebody else; nothing was saved]")
            return False
        owner, sample, prints, cut = unit(E[his].mean(axis=0)), loudest(x), None, CUT
        if ways:
            W = [[unit(embed(w[i:i + 2 * SR])) for i in range(0, max(1, len(w) - 2 * SR + 1), 2 * SR)] for w in map(mono, ways) if len(w) >= SR]
            W = [np.stack([e for e in w if e @ owner > 0.3]) for w in W if any(e @ owner > 0.3 for e in w)]
            prints = np.stack([unit(w.mean(axis=0)) for w in W])
            # Each way of talking judged by the others only: this is how he will score on a day she has not heard yet.
            unseen = [max(e @ unit(np.concatenate([o for j, o in enumerate(W) if j != i]).mean(axis=0)), *(prints[j] @ e for j in range(len(W)) if j != i))
                      for i, w in enumerate(W) for e in w] if len(W) > 1 else []
            if len(unseen) >= 8:
                cut = float(np.clip(np.percentile(unseen, 2) - 0.08, CUT, 0.42))
                self.log(f"[only his voice: {len(unseen)} pieces, his own scores from {min(unseen):.2f}, middle {np.median(unseen):.2f}; he counts from {cut:.2f}]")
        self.folder.mkdir(parents=True, exist_ok=True)
        for name, a in (("owner.npy", owner), ("sample.npy", sample), ("prints.npy", prints), ("cut.npy", np.float32(cut) if ways else None)):
            path = self.folder / name
            if path.exists():
                path.replace(self.folder / f"{name}.before")      # learning him again never loses the last good one
            if a is None:
                continue
            tmp = self.folder / f"{name}.tmp"
            with open(tmp, "wb") as f:
                np.save(f, a)
            os.chmod(tmp, 0o600)
            tmp.replace(path)                           # never half a file
        with self._lock:
            self.owner, self.sample, self.prints, self._voice, self.cut = owner, sample, prints, None, cut
            self.floor = self._floor(cut)
        return True

    def _floor(self, cut: float) -> float:
        """How far ears.py may ease the lock when it keeps refusing somebody almost like him."""
        return 0.12 if self.prints is None else max(0.2, cut - 0.06)

    @property
    def ready(self) -> bool:
        return self.sample is not None and self.owner is not None and "separator" not in self._broken

    # ---- is it him? ----------------------------------------------------------------
    def score(self, audio) -> float:
        """-1..1, higher is more like him. 1.0 when it can't tell: the lock must not shut him out."""
        x = mono(audio)
        embed = self._model("voiceprint") if self.owner is not None and len(x) >= SR // 4 else None
        if embed is None:
            return 1.0
        e = embed(x)
        return float(max(e @ self.owner, *(self.prints @ e))) if self.prints is not None else float(e @ self.owner)

    def is_him(self, audio) -> bool:
        return self.score(audio) >= self.cut

    # ---- taking the others out --------------------------------------------------------
    def stream(self) -> Stream | None:
        net = self._model("separator") if self.sample is not None else None
        if net is None:
            return None
        with self._lock:
            if self._voice is None:
                self._voice = net.voice(self.sample)
            return Stream(net, self._voice)

    def clean(self, audio) -> np.ndarray:
        """Only him. The raw sound comes back when he isn't enrolled, on any failure, and whenever cleaning is
        more likely to hurt than help (LOST, KEPT)."""
        x = mono(audio)
        try:
            s = self.stream() if len(x) >= SR // 4 else None
            if s is None:
                return x
            y = np.concatenate([s.push(x), s.flush()])
        except Exception as e:
            self.log(f"[only his voice: could not clean a clip: {type(e).__name__}: {e}]")
            return x
        if len(y) != len(x) or not np.isfinite(y).all() or not LOST <= rms(y) / (rms(x) + 1e-9) < KEPT:
            return x
        return y
