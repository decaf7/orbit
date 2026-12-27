"""The second listener's own process (started by listener.py, runs in ~/.orbit/ears-venv).

It needs newer packages than the app, and a crash here must not stop her from hearing.

stdin:   one JSON line {"id":n, "n":samples, "prefer":"en"|"ar", "only":no other language is spoken, "by":unix time}, then n float32 (16 kHz mono)
         {"warm":true} runs the model once and gets no answer
stdout:  one JSON line per request {"id":n, "text":str, "lang":"en"|"ar", "conf":0..1, "ns":0..1, "ms":int}
         and "unsure": true when the words are a guess; ns = how sure it is that nobody spoke
         {"id":n, "late":true} when nobody waits for that answer any more; {"id":n, "error":str}
         first {"ev":"ready", "ms":int, "mb":int}, or {"ev":"error", "why":str} and the process ends
It leaves when stdin closes, so it never outlives the app.

listener_server.py --check-clips folder    writes down in heard.json what it hears in every clip of the folder, and ends
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
from pathlib import Path

import numpy as np

import model_versions

SR = 16000
MODEL = os.environ.get("ORBIT_SECOND_MODEL", model_versions.EARS.place)
# Exact versions, so an update on the net can't change how she hears.
PINNED = {p.place: p.version for p in (model_versions.EARS, model_versions.EARS_SMALL)}
NO_SPEECH = 0.5        # no words when the model's chance that nobody speaks is above this
QUIET = 0.0010         # softer than this from start to end is an empty room
LEAN = 0.02            # the preferred language keeps the sentence unless the other one fits better than this
UNSURE = 0.62          # speech scored 0.74 and up in tests, a sneeze heard as a word 0.55
PIECE = 30 * SR        # longer turns are cut at a quiet spot


def folder(name: str) -> str:
    """The model on this disk. Raises when it was never downloaded; nothing is fetched while the user waits."""
    from huggingface_hub import snapshot_download
    return snapshot_download(name, revision=PINNED.get(name), local_files_only=True)


def level(x: np.ndarray) -> float:
    """Loudest half second. An average would hide a short word in a long pause."""
    w = SR // 2
    if len(x) <= w:
        return float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    e = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    return float(np.sqrt(np.max(e[w::SR // 20] - e[:-w:SR // 20][:len(e[w::SR // 20])]) / w))


def pieces(x: np.ndarray) -> list[np.ndarray]:
    out = []
    while len(x) > PIECE:
        tail = x[PIECE - 5 * SR:PIECE]
        n = len(tail) // 1600
        cut = PIECE - 5 * SR + int(np.argmin((tail[:n * 1600].reshape(n, 1600) ** 2).mean(1))) * 1600 + 800
        out.append(x[:cut])
        x = x[cut:]
    return out + [x]


def loops(text: str) -> bool:
    """The same few words over and over: what a decoder makes of noise or a song, not what a person says."""
    w = re.sub(r"[^\w\s]", " ", text.lower()).split()
    if len(w) >= 12 and len(set(w)) / len(w) < 0.3:
        return True
    return bool(re.search(r"(.{2,12}?)\1{7,}", text))


class Engine:
    def __init__(self, name: str = MODEL) -> None:
        import mlx.core as mx
        from mlx_audio.stt import load
        self.mx = mx
        # kept for reuse inside one sentence. Measured on 76 clips: 120 MB less at rest, 140 MB less at the peak, the same words, 3 ms more
        mx.set_cache_limit(16 << 20)
        self.m = load(folder(name), lazy=True)
        # they say when each word was spoken, which nobody here asks: 81 MB that are never loaded
        for head in ("word_timestamp_head", "word_boundary_head"):
            self.m.pop(head, None)
        self.m._alignment_tokenizer = None
        mx.eval(self.m.parameters())
        self.eos = self.m.config.eos_token_id
        self.dtype = self.m.model["encoder"].subsampler.layers[0].weight.dtype
        self.limit = self.m.config.decoder_config.get("max_position_embeddings", 1024) - 16

    def warm(self) -> None:
        rng = np.random.default_rng(0)
        for s in (1, 3):
            self.hear(rng.normal(0, 0.02, s * SR).astype(np.float32), "en", raw=True)

    def _encode(self, x: np.ndarray):
        mx = self.mx
        w = self.m._frontend._normalize_waveform(mx.array(x, dtype=mx.float32))
        f, n = self.m._frontend([w])
        enc, valid, _ = self.m.encode(f.astype(self.dtype), n)
        return self.m.model["decoder"].proj(enc), valid

    def _decode(self, memory, valid, langs, max_tokens: int):
        """Greedy, one row per language, all in one batch. Per row: (tokens, mean log chance, no-speech chance)."""
        mx = self.mx
        rows = len(langs)
        prompt = [self.m.prompt_tokens(l, "clean") for l in langs]
        memory = mx.repeat(memory, rows, axis=0)
        valid = mx.repeat(valid, rows, axis=0) if valid is not None else None
        cache = self.m.make_cache()

        def step(ids):
            lp = self.m.decode(ids, memory, valid, cache)[:, -1].astype(mx.float32)
            lp = lp - mx.logsumexp(lp, axis=-1, keepdims=True)
            nxt = mx.argmax(lp, axis=-1)
            return nxt, mx.take_along_axis(lp, nxt[:, None], axis=-1)[:, 0], lp

        nxt, p, lp = step(mx.array(prompt))
        ns = mx.exp(lp[:, self.eos])
        mx.async_eval(nxt, p, ns)
        toks, lps, open_ = [[] for _ in langs], [[] for _ in langs], [True] * rows
        for _ in range(max_tokens):
            after = step(nxt[:, None])              # the next word is started while this one is read
            mx.async_eval(after[0], after[1])
            for r, (t, q) in enumerate(zip(nxt.tolist(), p.tolist())):
                if open_[r]:
                    lps[r].append(q)
                    if t == self.eos:
                        open_[r] = False
                    else:
                        toks[r].append(t)
            if not any(open_):
                break
            nxt, p = after[0], after[1]
        return [(t, sum(l) / max(1, len(l)), n) for t, l, n in zip(toks, lps, ns.tolist())]

    def hear(self, x: np.ndarray, prefer: str = "en", raw: bool = False, only: bool = False) -> dict:
        t0 = time.perf_counter()
        x = np.nan_to_num(np.asarray(x, np.float32).reshape(-1))
        other = "ar" if prefer == "en" else "en"
        none = {"text": "", "lang": prefer, "conf": 0.0, "ns": 1.0}
        if len(x) < SR // 10 or (not raw and level(x) < QUIET):
            return none | {"ms": 0}
        texts, lang, conf, ns = [], prefer, [], []
        for i, part in enumerate(pieces(x)):
            budget = min(self.limit, int(24 + len(part) / SR * 14))      # nobody says more than that
            memory, valid = self._encode(part)
            # one turn is in one main language
            langs = [prefer, other] if i == 0 and not only else [lang]
            rows = self._decode(memory, valid, langs, budget)
            best = 0
            if len(rows) == 2 and rows[1][1] > rows[0][1] + LEAN:
                best, lang = 1, other
            toks, lp, quiet = rows[best]
            quiet = min(r[2] for r in rows)
            text = self.m._tokenizer.decode(toks, skip_special_tokens=True).strip()
            ns.append(quiet)
            if raw:
                texts.append(text)
                none["rows"] = [(l, self.m._tokenizer.decode(r[0], skip_special_tokens=True).strip(), r[1], r[2])
                                for l, r in zip(langs, rows)]
            elif quiet < NO_SPEECH and re.search(r"\w", text) and not loops(text):
                texts.append(text)
            conf.append(math.exp(lp))
        text, sure = " ".join(texts), float(np.mean(conf))
        arabic, latin = len(re.findall(r"[\u0621-\u064a]", text)), len(re.findall(r"[A-Za-z]", text))
        if arabic + latin:                          # it writes what it hears, whatever language it was asked for
            lang = "ar" if arabic * 2 >= latin else "en"
        return none | {"text": text, "lang": lang, "conf": round(sure, 3), "unsure": bool(text) and sure < UNSURE,
                       "ns": round(float(min(ns)), 3), "ms": int((time.perf_counter() - t0) * 1000)}


def main() -> None:
    # Libraries print. Only answers may go to the real stdout, one stray line would break the protocol.
    out = os.fdopen(os.dup(1), "w", buffering=1, encoding="utf-8")
    os.dup2(2, 1)
    say = lambda d: out.write(json.dumps(d, ensure_ascii=False) + "\n")
    t0 = time.perf_counter()
    try:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")     # nothing is looked up on the net while the user talks
        e = Engine()
        e.warm()
    except Exception as err:
        say({"ev": "error", "why": f"{type(err).__name__}: {err}"[:300]})
        return
    say({"ev": "ready", "ms": int((time.perf_counter() - t0) * 1000), "mb": e.mx.get_active_memory() >> 20})
    inp = sys.stdin.buffer
    while line := inp.readline():
        q = json.loads(line)
        if q.get("warm"):
            try:
                e.hear(np.random.default_rng(0).normal(0, 0.02, SR).astype(np.float32), "en", raw=True)
            except Exception:
                pass                                # only a warm-up: the real question will tell
            continue
        data = inp.read(q["n"] * 4)
        if len(data) < q["n"] * 4:
            return
        if time.time() > q.get("by", 1e18):
            say({"id": q["id"], "late": True})
            continue
        try:
            say({"id": q["id"]} | e.hear(np.frombuffer(data, np.float32), q.get("prefer", "en"), only=q.get("only", False)))
        except Exception as err:
            say({"id": q["id"], "error": f"{type(err).__name__}: {err}"[:300]})
        e.mx.clear_cache()


def check_clips(folder: Path) -> None:
    """Her ready-made answers, heard once before they are used. The names of the clips begin with their language."""
    import wave
    from scipy.signal import resample_poly
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    e, out = Engine(), {}
    for f in sorted(folder.glob("*.wav")):
        with wave.open(str(f)) as w:
            a, sr = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate()
        a = np.pad(resample_poly(a, SR, sr).astype(np.float32), SR // 2)
        # the first row is in the language it should be in
        rows = e.hear(a, f.name[:2], raw=True).get("rows") or [("", "")]
        out[f.name] = rows[0][1]
    (folder / "heard.json").write_text(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    if "--check-clips" in sys.argv:
        check_clips(Path(sys.argv[-1]))
    else:
        main()
