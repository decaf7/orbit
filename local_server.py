"""The process of the local mind: one small language model on this Mac that answers in a few words. local_mind.py starts it with the Python of
her voice (tts-venv), so that neither its memory nor its work on the graphics chip can hold Orbit up.

in   {"id": 7, "ask": "front app: ...\\nlast command: ...\\nhe says: ..."}        one JSON line
out  {"ready": true, "s": 0.9}   then   {"id": 7, "out": "open Safari", "p": 0.98, "ms": 31, "mb": 646, "top": 660}     mb: held after the answer, top: at the highest during it
It reads no files but the model's, opens no connection and writes nothing down."""
import importlib.util
import json
import math
import os
import sys
import time

SYSTEM = "Turn what he says into Mac commands, or mind."


def prompt(q: str) -> str:
    """One question in the model's own chat template (Qwen3), without thinking. tests/test_quick_brain_prompt.py compares it with the template itself."""
    return f"<|im_start|>system\n{SYSTEM}<|im_end|>\n<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def main(folder: str) -> None:
    os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
    say = os.fdopen(os.dup(1), "w")                       # a library that prints must not get into the answers
    os.dup2(2, 1)
    from pathlib import Path
    # Only the model's own file of mlx-lm: importing the package brings transformers in, half a second at every start.
    spec = importlib.util.find_spec("mlx_lm")
    sys.modules["mlx_lm"] = importlib.util.module_from_spec(spec)
    import mlx.core as mx
    import mlx.nn as nn
    from mlx_lm.models.cache import KVCache, make_prompt_cache
    from mlx_lm.models.qwen3 import Model, ModelArgs
    from tokenizers import Tokenizer

    def tell(**o):
        say.write(json.dumps(o, ensure_ascii=False) + "\n"); say.flush()

    t = time.perf_counter()
    mx.set_cache_limit(8 * 1024 * 1024)
    KVCache.step = 128                                    # room for a usual question and its answer; it grows for a long one
    about, weights = json.loads((Path(folder) / "config.json").read_text()), mx.load(str(Path(folder) / "model.safetensors"))
    model, packed = Model(ModelArgs.from_dict(about)), about["quantization"]
    nn.quantize(model, packed["group_size"], packed["bits"], class_predicate=lambda name, _: f"{name}.scales" in weights)
    model.load_weights(list(weights.items()))             # raises when a piece is missing or too many
    model.eval()
    mx.eval(model.parameters())
    del weights
    # Straight from the file: through transformers the same table takes 160 MB more and half a second at every start.
    words = Tokenizer.from_file(str(Path(folder) / "tokenizer.json"))
    end = words.token_to_id("<|im_end|>")

    def tokens(q: str) -> list[int]:
        return words.encode(prompt(q), add_special_tokens=False).ids

    a, b = tokens("front app: A"), tokens("front app: زيت")
    same = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
    base = make_prompt_cache(model)
    model(mx.array(a[:same])[None], cache=base)
    mx.eval([c.state for c in base])

    def step(x):
        """The most likely piece after x and how likely it is. The chip starts at once; nothing waits here."""
        at = model(x, cache=base)[:, -1]
        at = at - mx.logsumexp(at, keepdims=True)
        t = mx.argmax(at, axis=-1)
        p = at[0, t]
        mx.async_eval(t, p)
        return t, p

    def answer(q: str) -> tuple[str, float]:
        for c in base:                                    # keeps the prepared start and writes over the last question
            c.offset = same
        ask = mx.array(tokens(q)[same:])[None]
        model(ask[:, :-1], cache=base)                    # all but the last piece first, as mlx-lm does it: in one go the last digits of p differ
        mx.async_eval([c.state for c in base])
        out, p, got, now = "", 0.0, [], step(ask[:, -1:])
        for _ in range(48):
            after = step(now[0][None])                    # the chip works on the next piece while this one is read
            t = now[0].item()
            p += now[1].item()
            if t == end:
                break
            got.append(t)
            out = words.decode(got)
            if out == "mind" or "\n" in out.strip():      # it goes to Claude: whatever would follow changes nothing
                break
            now = after
        return out.strip().split("\n")[0], math.exp(p)

    answer("front app: Finder\nlast command: none\nhe says: Open Safari")            # the first answer builds the graphics programs
    tell(ready=True, s=round(time.perf_counter() - t, 2), mb=round(mx.get_active_memory() / 1e6))
    for line in sys.stdin:
        d = None
        try:
            d = json.loads(line)
            t = time.perf_counter()
            mx.reset_peak_memory()
            out, p = answer(str(d["ask"])[:600])
            tell(id=d["id"], out=out, p=round(p, 4), ms=round((time.perf_counter() - t) * 1000), mb=round(mx.get_active_memory() / 1e6), top=round(mx.get_peak_memory() / 1e6))
        except Exception as e:                            # one bad line must not end it
            tell(id=d.get("id", 0) if isinstance(d, dict) else 0, out="mind", p=0, err=type(e).__name__)


if __name__ == "__main__":
    main(sys.argv[1])
