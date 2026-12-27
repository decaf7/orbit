"""Her voice engine: turns sentences into sound (own process, runs in ~/.orbit/tts-venv).

mouth.py starts it and talks to it over stdin/stdout in the frames described there. Both voices decode
while they are still generating: the first sound of a sentence is ready after about a quarter of a
second, however long the sentence is. Everything that leaves here is 48 kHz mono, trimmed, faded and
equally loud.

in   init {voices, first} | speak {key, text, lang, seed, lead, pace, mood} | cancel | voice {lang, refs} | warm {lang}
out  ready {lang} | pcm {key} + samples | end {key, why} | voice {lang, ok, why, now} | beat {moving} | log {text}
"""

import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")        # the models are here already; the network can only slow the start
os.environ.setdefault("TQDM_DISABLE", "1")
# The graphics chip gets its work in smaller portions (MLX 0.33: 40 by default), so what one step needed is free again before the next. Measured on an
# M4 Pro: the same sound bit for bit, no slower, and 0.6 GB less at the highest point of a sentence. Read by MLX at its first work: it must stand above
# the import. Only here: the careful listener and the quick brain gained nothing worth it. A newer MLX may count differently: measure again.
os.environ.setdefault("MLX_MAX_MB_PER_BUFFER", "5")

import gc
import hashlib
import math
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from mlx.utils import tree_flatten

import model_versions
from mouth import ENGINES, ENGLISH, HOME, MAC_ARABIC, SR, Leveler, Pace, engine_for, fade, longest_allowed, onset, read_frames, send_frame, tail, verdict

PIPE = os.fdopen(os.dup(1), "wb") if __name__ == "__main__" else None      # libraries print to stdout; the pipe must stay clean
if PIPE:
    os.dup2(2, 1)
_out = threading.Lock()


def say(pcm=None, **head) -> None:
    with _out:
        send_frame(PIPE, head, pcm)


def small(model) -> None:
    """Eight bits a number instead of 32 or 16. Measured: the same words, the same voice, twice the speed, a
    third of the memory. (Half precision was the other way to save memory, and half as fast.)"""
    nn.quantize(model, group_size=64, bits=8,
                class_predicate=lambda path, m: isinstance(m, nn.Linear) and m.weight.shape[-1] % 64 == 0 and "head" not in path)
    for _, a in tree_flatten(model.parameters()):       # one by one: the big original of each is gone before the next
        mx.eval(a)
        mx.clear_cache()


class Rows:
    """The table of word pieces, left on the disk: a sentence needs twenty of its 50,000 rows. The very same numbers, 0.2 GB less
    memory. (Pages of a mapped file cost nothing: macOS takes them back whenever it likes.)"""

    def __init__(self, table, file: Path) -> None:
        shape = tuple(table.shape)
        try:
            self.a = np.load(file, mmap_mode="r")
            ok = self.a.shape == shape and np.array_equal(self.a[::997], np.array(table[::997].astype(mx.float32)))
        except (OSError, ValueError):
            ok = False
        if not ok:                                      # the first time, or another model
            part = file.with_name(f"{file.stem}.{os.getpid()}.npy")
            np.save(part, np.array(table.astype(mx.float32)))
            os.replace(part, file)
            self.a = np.load(file, mmap_mode="r")

    def __call__(self, ids):
        return mx.array(self.a[np.array(ids)])


class Later:
    """Stands in for the part that listens to clips while the model is loaded. The library fetches its 0.5 GB from the disk at every start; she needs it
    only for a voice she has not studied yet, and study() loads it then."""

    def sanitize(self, weights) -> dict:
        return {}

    def load_weights(self, *_, **__) -> None:
        pass

    def parameters(self) -> dict:
        return {}


def lean(load):
    """load() without what she never uses. The library puts every number of the file into the memory at once, 2 GB, and half of it was thrown away a
    moment later: at every start, and at every return after the Mac was short of memory."""
    from mlx_audio.tts.models.chatterbox_turbo.chatterbox_turbo import ChatterboxTurboTTS as Whole
    whole = Whole.load_weights

    def only(model, weights, strict: bool = True) -> None:
        parts: dict = {"ve": [], "t3": [], "s3gen": []}
        for k, v in dict(weights).items():
            part, _, name = k.partition(".")
            if part in parts and not (part == "t3" and name.startswith(("tfmr.wte.", "text_head."))):
                parts[part].append((name, v))
        for part, own in parts.items():
            if own:
                getattr(model, part).load_weights(own, strict=False)         # nothing is read yet: small() takes them one by one
        model._s3tokenizer = Later()

    Whole.load_weights = only
    try:
        model = load()
    finally:
        Whole.load_weights = whole
    model._s3tokenizer = None
    return model


class English:
    """Chatterbox Turbo. Speech tokens come one by one (25 a second of sound); every so often all tokens so
    far become a spectrogram, whose finished part is frozen, and the new part of it becomes sound."""

    SR, HOP = 24000, 480        # one spectrogram frame is 20 ms
    HOLD = 6                    # frames kept back: their sound still depends on what follows
    BLEND = 240                 # 10 ms crossfade where two decodes meet
    PIECE, SIDE = 75, 30        # frames that become sound at once, and what they see on each side
    SIL, SPEECH = 4299, 6561
    MAX = 800                   # tokens in one sentence
    WARM = "Alright, that one is open now."

    def __init__(self) -> None:
        from mlx_audio.tts.utils import load_model
        here = Path(ENGLISH).expanduser()                    # made small by install.py, the same way as small() does it
        self.m = lean(lambda: load_model(here if (here / "model.safetensors").is_file() else ENGINES["en"], lazy=True))      # nothing is in memory before it is made small
        self.t3, self.s3 = self.m.t3, self.m.s3gen
        self.t3.tfmr.pop("wte", None)                   # two tables that only training needs: 0.4 GB
        self.t3.pop("text_head", None)
        try:
            self.t3.text_emb = Rows(self.t3.text_emb.weight, Path(os.environ.get("ORBIT_VOICES") or HOME / "voices") / "words-en.npy")
        except OSError as e:                            # no room on the disk: then it stays in memory
            say(ev="log", text=f"the word table stays in memory: {e}")
        small(self.t3)
        mx.eval(self.s3.parameters(), self.m.ve.parameters())
        h = self.hift = self.s3.mel2wav
        h._stft, h._istft = self._stft, self._istft     # same maths, without a Python loop per frame
        self.win = h.stft_window
        self.pick = mx.compile(self._pick)
        keys = mx.random.split(mx.random.key(11), 3)
        frames = 2 * (self.MAX + 8)
        # one fixed noise for all sentences: the chunks of a sentence fit together, and she always sounds the same
        self.noise = mx.random.normal((1, 80, 520 + frames), key=keys[0])
        self.phase = mx.concatenate([mx.zeros((1, 1, 1)), mx.random.uniform(-math.pi, math.pi, (1, 1, 8), key=keys[1])], axis=2)
        self.hiss = mx.random.normal((1, frames * self.HOP, 9), key=keys[2])
        self.builtin = self.m._conds
        self.cost = {"token": 0.004, "sound": 0.15}     # seconds, learned while she talks
        mx.eval(self.noise, self.phase, self.hiss)

    def study(self, path: str):
        """What a clip says about a voice. The part that listens to clips is only here for that (0.5 GB)."""
        if self.m._s3tokenizer is None:
            from huggingface_hub import hf_hub_download
            from mlx_audio.tts.models.chatterbox_turbo.models.s3tokenizer import S3TokenizerV2
            ear = S3TokenizerV2("speech_tokenizer_v2_25hz")
            ear.load_weights(list(ear.sanitize(mx.load(hf_hub_download(model_versions.CLIP.place, model_versions.CLIP.file, revision=model_versions.CLIP.version))).items()), strict=False)
            self.m._s3tokenizer = ear
        return self.m._build_conditionals(path)

    def studied(self) -> None:
        self.m._s3tokenizer = None

    def read(self, path: str):
        """Everything taken from a reference clip, worked out once: the timbre, and the state of the token
        model after listening to it."""
        c = self.study(path) if path else self.builtin
        g = c.gen
        e = g["embedding"] / (mx.linalg.norm(g["embedding"], axis=-1, keepdims=True) + 1e-8)
        spk = self.s3.spk_embed_affine_layer(e)
        _, cache = self.t3.tfmr(inputs_embeds=self.t3.prepare_conditioning(c.t3), cache=None)
        state = [tuple(mx.contiguous(x) for x in k.state) for k in cache]
        mx.eval(spk, state)
        return g, spk, state

    KEPT = "en1"                    # raised when read() changes what it takes from a clip

    def kept(self, path: str):
        """read(), written down: listening to the same clip at every start took half a second of the processor. Only
        for her normal voice (55 MB), and only as long as clip and model are the same ones. The very same numbers come back."""
        if not path:
            return self.read(path)
        clip = Path(path)
        try:
            model = Path(ENGLISH).expanduser() / "model.safetensors"
            made = f"{model.stat().st_size}.{model.stat().st_mtime_ns}" if model.is_file() else ENGINES["en"]
            room = Path(os.environ.get("ORBIT_VOICES") or HOME / "voices")          # never beside the clip: that is the folder of the code
            file = room / (f"{clip.stem}.{hashlib.sha256(clip.read_bytes() + made.encode()).hexdigest()[:12]}.{self.KEPT}.safetensors")
        except OSError:
            return self.read(path)
        try:
            d, state = dict(mx.load(str(file))), []
            while f"en.k{len(state)}" in d:
                state.append((d.pop(f"en.k{len(state)}"), d.pop(f"en.v{len(state)}")))
            spk = d.pop("en.spk")
            if len(state) != len(self.t3.tfmr.h):
                raise ValueError("another model")
            mx.eval(spk, state, d)
            return d, spk, state
        except Exception:  # noqa: BLE001 - not there yet, half written or from another version: listen to the clip
            pass
        g, spk, state = self.read(path)
        if all(isinstance(v, mx.array) for v in g.values()):
            try:
                part = file.with_name(f"{os.getpid()}.part.safetensors")
                mx.save_safetensors(str(part), {**g, "en.spk": spk, **{f"en.{n}{i}": x for i, s in enumerate(state) for n, x in zip("kv", s)}})
                os.replace(part, file)
                for old in file.parent.glob(f"{clip.stem}.*.{self.KEPT}.safetensors"):
                    if old != file:
                        old.unlink(missing_ok=True)
            except Exception as e:  # noqa: BLE001 - a full disk: it only takes longer next time
                say(ev="log", text=f"what the English clip says was not kept: {e}")
        return g, spk, state

    # the two transforms of the vocoder, whole arrays at a time
    def _stft(self, x):
        f = mx.as_strided(x[0], ((x.shape[1] - 16) // 4 + 1, 16), (4, 1)) * self.win
        s = mx.fft.rfft(f, axis=-1)
        return mx.real(s).T[None], mx.imag(s).T[None]

    def _istft(self, mag, ph):
        mag = mx.minimum(mag, 1e2)
        f = mx.fft.irfft((mag * mx.cos(ph) + 1j * (mag * mx.sin(ph)))[0].T, n=16, axis=-1) * self.win
        add = lambda fr: sum(mx.pad(fr[:, 4 * k:4 * k + 4], ((k, 3 - k), (0, 0))) for k in range(4)).reshape(-1)
        a = add(f) / mx.maximum(add(mx.broadcast_to(self.win ** 2, f.shape)), 1e-8)
        return a[8:8 + (f.shape[0] - 1) * 4][None]

    @staticmethod
    def _pick(logits, seen, key):
        """The library's sampler (repetition 1.2, temperature 0.8, top-k 1000, top-p 0.95), all on the GPU."""
        x = mx.where(seen, mx.where(logits < 0, logits * 1.2, logits / 1.2), logits) / 0.8
        order = mx.argsort(-x)
        r = mx.where(mx.arange(x.shape[0]) < 1000, x[order], -mx.inf)
        p = mx.softmax(r)
        r = mx.where(mx.cumsum(p) - p > 0.95, -mx.inf, r)
        t = order[mx.random.categorical(r, key=key)]
        return t, seen | (mx.arange(seen.shape[0]) == t)

    def tokens(self, ref, text: str, seed: int, most: int):
        from mlx_audio.lm.models.cache import KVCache
        from mlx_audio.tts.models.chatterbox_turbo.chatterbox_turbo import punc_norm
        t3, hp = self.t3, self.t3.hp
        ids = mx.array(self.m.tokenizer(punc_norm(text), return_tensors="np").input_ids)
        cache = [KVCache() for _ in ref[2]]
        for c, state in zip(cache, ref[2]):
            c.state = state
        x = mx.concatenate([t3.text_emb(ids), t3.speech_emb(mx.array([[hp.start_speech_token]]))], axis=1)
        n = x.shape[1]
        mask = mx.concatenate([mx.zeros((n, cache[0].offset)), mx.triu(mx.full((n, n), -mx.inf), k=1)], axis=1).astype(x.dtype)
        h, _ = t3.tfmr(inputs_embeds=x, attention_mask=mask, cache=cache)
        seen = mx.zeros((hp.speech_tokens_dict_size,), dtype=mx.bool_)
        keys = mx.random.split(mx.random.key(seed), most + 1)
        tok, seen = self.pick(t3.speech_head(h[:, -1:])[0, 0].astype(mx.float32), seen, keys[0])
        mx.async_eval(tok, seen)
        for i in range(most):           # the next token is already on its way while this one is read
            h, _ = t3.tfmr(inputs_embeds=t3.speech_emb(tok[None, None]), cache=cache)
            nxt, seen = self.pick(t3.speech_head(h[:, -1:])[0, 0].astype(mx.float32), seen, keys[i + 1])
            mx.async_eval(nxt, seen)
            v = int(tok)
            if v == hp.stop_speech_token:
                return
            yield v
            tok = nxt

    def _mel(self, ref, toks: list[int], final: bool):
        s3, (g, spk, _) = self.s3, ref
        t = mx.concatenate([g["prompt_token"].astype(mx.int32), mx.array(toks + [self.SIL] * (3 if final else 0), dtype=mx.int32)[None]], axis=1)
        h, _ = s3.encoder(s3.input_embedding(t), mx.array([t.shape[1]]))
        if not final:
            h = h[:, :-6]               # the encoder looks three tokens ahead
        T, P = h.shape[1], g["prompt_feat"].shape[1]
        mu = s3.encoder_proj(h).transpose(0, 2, 1)
        cond = mx.concatenate([g["prompt_feat"], mx.zeros((1, T - P, 80))], axis=1).transpose(0, 2, 1)
        mx.eval(mu, cond)               # step by step: what one step needed is free again for the next
        x, mask = self.noise[:, :, :T], mx.ones((1, 1, T))
        for a, b in ((0.0, 0.5), (0.5, 1.0)):
            x = x + (b - a) * s3.decoder.estimator(x=x, mask=mask, mu=mu, t=mx.array([a]), spks=spk, cond=cond, r=mx.array([b]))
            mx.eval(x)
        return x[:, :, P:]

    def _sound(self, mel, start: int = 0) -> np.ndarray:
        """The sound of the frames from `start` on, a second or two at a time. Each piece sees some frames on both
        sides, more than reach its sound, so nothing is heard of the cuts; all at once took 1.3 GB for a moment."""
        h, H, T = self.hift, self.HOP, mel.shape[2]
        f0 = mx.repeat(h.f0_predictor(mel)[:, :, None], H, axis=1)
        turn = (2 * math.pi * mx.cumsum(f0 * mx.arange(1, 10)[None, None] / self.SR, axis=1)) % (2 * math.pi)
        uv = (f0 > 10).astype(mx.float32)
        mx.eval(turn, uv)
        out = []
        for lo in range(start, T, self.PIECE):
            hi = min(T, lo + self.PIECE)
            a, b = max(0, lo - self.SIDE), min(T, hi + self.SIDE)
            u = uv[:, a * H:b * H]
            s = 0.1 * mx.sin(turn[:, a * H:b * H] + self.phase) * u + (u * h.m_source.l_sin_gen.noise_std + (1 - u) * 0.1 / 3) * self.hiss[:, a * H:b * H]
            w = h.decode(mel[:, :, a:b], mx.tanh(h.m_source.l_linear(s)).transpose(0, 2, 1))[0]
            out.append(np.array(w.astype(mx.float32))[(lo - a) * H:(hi - a) * H])
        return np.concatenate(out)

    def stream(self, ref, text: str, seed: int, seconds: float, lead: float = 0.0):
        """Yields chunks of sound, and None while there is only progress. `lead`: seconds until this
        sentence is needed; with time to spare it is decoded in one go, which costs the GPU less."""
        def flow():
            yield from self.tokens(ref, text, seed, min(self.MAX, int(seconds * 25)))
            yield None
        toks, mel, done, seam = [self.SIL, self.SIL], None, 0, None     # the vocoder's first 40 ms are not clean: let them be silence
        cost = self.cost                                # what this Mac needs for a token, and for turning tokens into sound
        # Every piece costs the same again, however short it is. Shorter than this it takes longer to make than to say: on a slower Mac
        # she then made ever smaller ones and fell ever further behind (7 pieces and 4.6 s for a sentence that needs 1.7).
        least = lambda: min(60, int(1.5 * cost["sound"] / max(0.04 - cost["token"], 0.008)) + 2)      # noqa: E731
        # The first one must also last until the second is there: 9 tokens more, for what is held back and for its silent beginning.
        # On the slowest ones, and hot without a fan, she begins a moment later instead of breaking off in the middle.
        more = 0 if lead > 0 else int(max(0.0, cost["sound"] - 0.45) * 90)
        step = max(20 if cost["sound"] < 0.22 else 30, least() + 9 + more, min(int(lead * 60), int((lead - 0.12 - 1.8 * cost["sound"]) / max(cost["token"], 1e-4))))
        need = len(toks) + step
        began, n0 = time.monotonic(), 0
        ends = began + lead                             # when the sound made so far is over: what waits to be heard comes first
        for t in flow():
            if t is not None:
                if t < self.SPEECH:
                    toks.append(t)
                if len(toks) < need:
                    yield None
                    continue
            drawn = time.monotonic()
            if len(toks) - n0 >= 12:
                cost["token"] += 0.3 * ((drawn - began) / (len(toks) - n0) - cost["token"])
            m = self._mel(ref, toks, t is None)
            if mel is None:
                mel = m
            else:                       # what was heard stays; the frames held back melt into the better informed new ones
                keep = mel.shape[2] - self.HOLD
                w = mx.linspace(0, 1, self.HOLD)[None, None]
                mel = mx.concatenate([mel[:, :, :keep], mel[:, :, keep:] * (1 - w) + m[:, :, keep:keep + self.HOLD] * w, m[:, :, keep + self.HOLD:]], axis=2)
            first = done // self.HOP
            a, base = self._sound(mel, first), first * self.HOP
            end = base + len(a) if t is None else max(done, (mel.shape[2] - self.HOLD) * self.HOP)
            out = a[done - base:end - base].copy()
            if seam is not None:
                n = min(len(seam), len(out))
                w = np.linspace(0, 1, n, dtype=np.float32)
                out[:n] = out[:n] * w + seam[:n] * (1 - w)
            seam, done = a[end - base:end - base + self.BLEND].copy(), end
            now = time.monotonic()
            cost["sound"] += (0.3 if now - drawn < cost["sound"] * 1.5 else 0.7) * (now - drawn - cost["sound"])      # a slow Mac shows itself at once
            ends = max(ends, now) + len(out) / self.SR
            # The next piece is as long as can be finished before this one is over: on a smaller Mac she used to run dry in mid-sentence.
            in_time = int((ends - now - 0.12 - 1.8 * cost["sound"]) / max(cost["token"], 1e-4))
            step = min(80, int(step * 1.5), max(10, least(), in_time))
            need, n0 = len(toks) + step, len(toks)
            yield out
            began = time.monotonic()

    def wake(self, ref) -> None:
        next(self.tokens(ref, "Yes.", 1, 2), None)


class Arabic:
    """NAMAA-Saudi, a Saudi Chatterbox. It writes the same 25 speech tokens a second as the English voice, so the
    English spectrogram and vocoder turn them into sound with the same code: only the token model is extra."""
    WARM = "تمام، فتحتها لك الحين."
    CFG, TEMP, FEELING = 0.5, 0.7, 0.3
    KEPT = "v1"                 # another way of listening to the clip needs another number here

    def __init__(self, en, folder: str) -> None:
        from mlx_audio.tts.models.chatterbox.config import T3Config
        from mlx_audio.tts.models.chatterbox.t3.t3 import T3
        from mlx_audio.tts.models.chatterbox.tokenizer import MTLTokenizer
        folder = Path(folder).expanduser()
        self.en, self.SR = en, en.SR
        self.t3 = T3(T3Config.multilingual() if hasattr(T3Config, "multilingual") else T3Config(text_tokens_dict_size=2454))
        self.t3.load_weights(str(folder / "t3.safetensors"), strict=False)
        small(self.t3)
        self.words = MTLTokenizer(folder / "tokenizer.json", text_preprocessing="legacy")
        self.pick = mx.compile(self._pick)

    def read(self, path: str):
        """What her Arabic clip says about the voice, kept next to it: listening to it again took a second at every start."""
        from mlx_audio.tts.models.chatterbox.t3.cond_enc import T3Cond
        kept = Path(path).with_name(f"{Path(path).stem}.{hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]}.{self.KEPT}.safetensors")
        try:
            d = dict(mx.load(str(kept)))
            spk, cond = d.pop("ar.spk"), d.pop("ar.cond")
            mx.eval(spk, cond, d)
            return d, spk, cond
        except Exception:  # noqa: BLE001  not there yet, or broken: listen to the clip
            pass
        c = self.en.study(path)
        g = c.gen
        spk = self.en.s3.spk_embed_affine_layer(g["embedding"] / (mx.linalg.norm(g["embedding"], axis=-1, keepdims=True) + 1e-8))
        cond = self.t3.prepare_conditioning(T3Cond(speaker_emb=c.t3.speaker_emb, cond_prompt_speech_tokens=c.t3.cond_prompt_speech_tokens[:, :150],
                                                   emotion_adv=mx.ones((1, 1, 1)) * self.FEELING))
        mx.eval(spk, cond)
        try:                                            # whole or not at all: a half written file would be her voice from then on
            part = kept.with_name(f"{os.getpid()}.part.safetensors")
            mx.save_safetensors(str(part), {**{k: v for k, v in g.items() if isinstance(v, mx.array)}, "ar.spk": spk, "ar.cond": cond})
            os.replace(part, kept)
        except Exception as e:  # noqa: BLE001
            say(ev="log", text=f"what her Arabic clip says could not be kept: {e}")
        return g, spk, cond

    def _pick(self, h, seen, key):
        z = self.t3.speech_head(h[:, -1]).astype(mx.float32)
        z = z[0] + self.CFG * (z[0] - z[1])
        z = mx.where(seen, mx.where(z < 0, z * 2.0, z / 2.0), z) / self.TEMP
        z = z - mx.logsumexp(z)
        z = mx.where(z < mx.max(z) + math.log(0.05), -mx.inf, z)
        t = mx.random.categorical(z, key=key)
        return t, seen | (mx.arange(seen.shape[0]) == t)

    def tokens(self, ref, text: str, seed: int, most: int):
        from mlx_audio.tts.models.chatterbox.t3.t3 import make_prompt_cache
        t3, hp = self.t3, self.t3.hp
        ids = self.words.text_to_tokens(text, language_id="ar").reshape(1, -1).astype(mx.int32)
        ids = mx.concatenate([mx.array([[hp.start_text_token]]), ids, mx.array([[hp.stop_text_token]])], axis=1)
        e = t3.text_emb(ids)
        e = mx.concatenate([e, mx.zeros_like(e)]) + t3.text_pos_emb(ids)
        bos = t3.speech_emb(mx.array([[hp.start_speech_token]])) + t3.speech_pos_emb.get_fixed_embedding(0)
        two = lambda x: mx.broadcast_to(x, (2, *x.shape[1:]))
        x = mx.concatenate([two(ref[2]).astype(e.dtype), e, two(bos), two(bos)], axis=1)
        cache = make_prompt_cache(t3.tfmr)
        keys = mx.random.split(mx.random.key(seed), most + 1)
        seen = mx.zeros((hp.speech_tokens_dict_size,), dtype=mx.bool_)
        tok, seen = self.pick(t3.tfmr.model(inputs=None, input_embeddings=x, cache=cache), seen, keys[0])
        mx.async_eval(tok, seen)
        for i in range(most):
            e = t3.speech_emb(tok[None, None]) + t3.speech_pos_emb.get_fixed_embedding(i + 1)
            nxt, seen = self.pick(t3.tfmr.model(inputs=None, input_embeddings=two(e), cache=cache), seen, keys[i + 1])
            mx.async_eval(nxt, seen)
            v = int(tok)
            if v == hp.stop_speech_token:
                return
            yield v
            tok = nxt

    def stream(self, ref, text: str, seed: int, seconds: float, lead: float = 0.0):
        yield from type(self.en).stream(_Mix(self.en, self.tokens), ref, text, seed, seconds, lead)

    def wake(self, ref) -> None:
        next(self.tokens(ref, "تم", 1, 2), None)


class _Mix:
    """The English engine with other tokens."""

    def __init__(self, en, tokens) -> None:
        self._en, self.tokens = en, tokens

    def __getattr__(self, name):
        return getattr(self._en, name)


class Up2:
    """24 -> 48 kHz, chunk by chunk, with nothing audible at the joints (a 95-tap filter, 1 ms behind)."""

    def __init__(self) -> None:
        from scipy.signal import firwin
        self.taps = (2 * firwin(95, 0.49, window=("kaiser", 8.0))).astype(np.float32)
        self.past = np.zeros(47, np.float32)

    def __call__(self, a: np.ndarray, last: bool = False) -> np.ndarray:
        from scipy.signal import upfirdn
        x = np.concatenate([self.past, a, np.zeros(24 if last else 0, np.float32)])
        self.past = x[-47:]
        return upfirdn(self.taps, x, up=2)[94:2 * len(x)].astype(np.float32)


class MacArabic:
    """Arabic for who installed Orbit without its Arabic voice: the one every Mac has. Plainer, but nothing to download."""
    WARM, SR = Arabic.WARM, 24000

    def read(self, path: str) -> None:
        return None

    def stream(self, ref, text: str, seed: int, seconds: float, lead: float = 0.0):
        with tempfile.TemporaryDirectory(prefix="orbit-say-") as folder:
            wav = Path(folder) / "say.wav"
            subprocess.run(["/usr/bin/say", "-v", MAC_ARABIC, "-o", str(wav), "--file-format=WAVE", f"--data-format=LEI16@{self.SR}", "-f", "-"],
                           input=re.sub(r"\[\[|\]\]", " ", text).encode(), check=True, timeout=20)       # [[...]] would be orders to say
            with wave.open(str(wav)) as f:
                a = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
        for k in range(0, len(a), self.SR // 2):
            yield a[k:k + self.SR // 2]

    def wake(self, ref) -> None:
        pass


class Engine:
    USUAL = {"en": -25.5, "ar": -25.5}      # how loud each model speaks by itself (measured)
    EASE, SPARE = 2.5, 1.0                  # rest per second of work, and the seconds of speech that must stay in hand

    def __init__(self) -> None:
        self.jobs: queue.Queue = queue.Queue()
        self.epoch = 0                      # "cancel" makes everything older stale
        self.voice: dict = {}
        self.refs: dict = {}                # language -> mood -> what was read from its clip
        self.level = {k: Leveler(v) for k, v in self.USUAL.items()}
        self.steps, self.rested = 0, time.monotonic()
        self.want: dict = {}

    def listen(self) -> None:
        for m, _ in read_frames(sys.stdin.buffer):
            if m.get("op") == "cancel":
                self.epoch += 1
            else:
                self.jobs.put((self.epoch, m))
        os._exit(0)                         # the app is gone

    def beat(self) -> None:
        seen = -1
        while True:
            say(ev="beat", moving=self.steps != seen)
            seen = self.steps
            time.sleep(0.5)

    WARMED = 0.8            # seconds: a first sound within this time says that the voice is warm

    def load(self, lang: str, hurry: bool = False) -> None:
        """hurry: a sentence is waiting for this voice. Then that sentence itself is what warms it up: rehearsing first took
        3 s here and 8 s on a smaller Mac, and it looked as if she had frozen."""
        v = English() if lang == "en" else MacArabic() if engine_for("ar") == MAC_ARABIC else Arabic(self.voice["en"], ENGINES["ar"])
        refs = self.want.get(lang) or {"": {"path": ""}}
        try:
            self.refs[lang] = {"": (v.kept if lang == "en" else v.read)(refs[""]["path"])}
        except Exception as e:
            if lang == "ar":
                raise
            say(ev="log", text=f"her English voice file does not work ({e}): using the built-in voice")
            self.refs[lang] = {"": v.read("")}
        self.voice[lang] = v
        mx.clear_cache()
        if hurry:
            return say(ev="ready", lang=lang)
        for each in (lang, *(k for k in self.voice if k != lang)):             # compiles, fills the caches; and the
            v, t = self.voice[each], time.monotonic()                          # voice loaded before has gone cold meanwhile
            began = t
            for sound in v.stream(self.refs[each][""], v.WARM, 1, 6):
                self.steps += 1
                if not self.jobs.empty() and lang != "en":                       # he wants something now: enough rehearsed
                    break
                if sound is not None and time.monotonic() - began < self.WARMED:       # everything has run once. A slow Mac, or one that still had
                    break                                                               # to build its graphics programs, rehearses to the end
                time.sleep(min(0.1, time.monotonic() - t))                      # as long a rest as the work took
                t = time.monotonic()
            mx.clear_cache()
        say(ev="ready", lang=lang)

    def moods(self, lang: str) -> None:
        """The other moods, one job each, so that a sentence never has to wait for more than one of them."""
        for name, ref in self.want.get(lang, {}).items():
            if name:
                self.jobs.put((self.epoch, {"op": "mood", "lang": lang, "name": name, "path": ref["path"]}))

    def run(self) -> None:
        mx.set_cache_limit(128 << 20)    # kept for reuse while she talks: 1 GB was measured, and made her no faster
        while True:
            epoch, m = self.jobs.get()
            op = m.get("op")
            try:
                if op == "init":
                    self.want = m["voices"]
                    self.load("en")                     # the Arabic voice borrows half of the English one
                    self.moods("en")
                elif op == "load":                      # Arabic comes when somebody speaks it...
                    if m["lang"] not in self.voice:
                        self.load(m["lang"], m.get("hurry", False))
                        self.moods(m["lang"])
                elif op == "unload":                    # ... and goes when nobody has for a while
                    self.voice.pop(m["lang"], None)
                    self.refs.pop(m["lang"], None)
                    gc.collect()
                elif op == "mood":
                    try:
                        if m["lang"] in self.voice:
                            self.refs[m["lang"]][m["name"]] = self.voice[m["lang"]].read(m["path"])
                    except Exception as e:
                        say(ev="log", text=f"the mood {m['name']!r} ({m['lang']}) does not work: {e}")
                elif op == "voice":
                    self.switch(m)
                elif op == "warm":          # after a rest the GPU sleeps: wake it while he waits for the first word
                    if time.monotonic() - self.rested > 3 and self.jobs.empty() and m["lang"] in self.voice:
                        self.voice[m["lang"]].wake(self.refs[m["lang"]][""])
                elif op == "speak":
                    if epoch != self.epoch:         # stopped before its turn came: straight on to what he wants now
                        say(ev="end", key=m["key"], why="cancelled")
                    else:
                        if m["lang"] not in self.voice:
                            self.load(m["lang"], True)
                        self.speak(epoch, m)
            except Exception as e:
                import traceback
                traceback.print_exc()
                if op in ("init", "load"):
                    os._exit(1)             # without voices there is nothing to do here: mouth.py starts us again
                say(ev="end", key=m.get("key", ""), why=f"failed: {e!r}")
            if self.jobs.empty() and "en" in self.voice:
                self.voice["en"].studied()
            self.rested = time.monotonic()
            mx.clear_cache()

    def switch(self, m: dict) -> None:
        lang, refs = m["lang"], m["refs"]
        if lang not in self.voice:              # still to be loaded: then with this one
            self.want[lang] = refs
            return say(ev="voice", lang=lang, ok=True)
        try:
            base = self.voice[lang].read(refs[""]["path"])
        except Exception as e:
            return say(ev="voice", lang=lang, ok=False, why=str(e) or repr(e), now=self.want[lang])
        self.want[lang], self.refs[lang], self.level[lang] = refs, {"": base}, Leveler(self.USUAL[lang])
        say(ev="voice", lang=lang, ok=True)
        self.moods(lang)

    def speak(self, epoch: int, m: dict) -> None:
        key, text, limit = m["key"], m["text"], longest_allowed(m["text"])
        why, made, t = "", m.get("lead", 0.0), time.monotonic()        # made: seconds of speech there are, from now on
        begun = t
        for chunk in self.sound(m["lang"], text, m.get("seed", 1), limit, m.get("lead", 0.0), m.get("pace", 1.0), m.get("mood", "")):
            self.steps += 1
            if epoch != self.epoch:
                return say(ev="end", key=key, why="cancelled")
            if isinstance(chunk, str):
                why = chunk
            elif chunk is not None and len(chunk):
                say(chunk, ev="pcm", key=key)
                made += len(chunk) / SR
            now = time.monotonic()
            self.rest((now - t) * self.EASE, made - (now - begun) - self.SPARE, epoch)
            t = time.monotonic()
        say(ev="end", key=key, why=why)

    def rest(self, sec: float, spare: float, epoch: int) -> None:
        """She makes speech much faster than she speaks it. With enough of it waiting to be heard, the GPU rests
        between the steps: the same work, spread out, so the Mac stays cool and free for him."""
        end = time.monotonic() + min(sec, spare, 0.4)
        while (left := end - time.monotonic()) > 0 and epoch == self.epoch:
            time.sleep(min(left, 0.02))

    def sound(self, lang: str, text: str, seed: int, limit: float, lead: float = 0.0, pace: float = 1.0, mood: str = ""):
        """A sentence as finished chunks: begins where the voice begins, ends where it has faded out, at
        her usual loudness. Yields None while there is only progress, and at the end what is wrong ('' = fine)."""
        v, level, refs = self.voice[lang], self.level[lang], self.refs[lang]
        up, tempo = Up2() if v.SR != SR else None, Pace(pace)
        level.begin()
        whole, quiet, begun = [], np.zeros(0, np.float32), False
        for a in v.stream(refs.get(mood) or refs[""], text, seed, limit, lead):
            if a is None:
                yield None
                continue
            a = up(a) if up else a
            whole.append(a)
            a = np.concatenate([quiet, a])      # the quiet end of the chunk before: only sent if something follows it
            if not begun:
                k = onset(a)
                if k is None:
                    quiet = a
                    yield None
                    continue
                a, begun = fade(a[k:], 5), True
            cut = tail(a)
            quiet = a[cut:] if len(a) - cut < SR * 1.5 else a[:0]
            a = a[:cut]
            yield level(tempo(a, False)) if len(a) else None
        if begun:                               # the last 30 ms fade away; what the pace changer still holds goes with them
            rest = tempo(np.zeros(0, np.float32), True) if abs(pace - 1) >= 0.01 else np.zeros(0, np.float32)
            yield level(fade(np.concatenate([rest, quiet[:SR // 50]]), 0, 20))
        level.end()
        yield verdict(np.concatenate(whole) if whole else np.zeros(1, np.float32), text)


if __name__ == "__main__":
    engine = Engine()
    threading.Thread(target=engine.listen, daemon=True).start()
    threading.Thread(target=engine.beat, daemon=True).start()
    engine.run()
