"""The local mind's own process: one small language model on this Mac, answering in a few words. Started by local_mind.py with its own Python
(the one of her voice, tts-venv), so that neither its memory nor its work on the graphics chip can ever hold Orbit up.

in   {"id": 7, "ask": "front app: ...\\nlast command: ...\\nhe says: ..."}        one JSON line
out  {"ready": true, "s": 0.9}   then   {"id": 7, "out": "open Safari", "p": 0.98, "ms": 31}
It reads no files but the model's, opens no connection, and writes nothing down."""
import copy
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
    import mlx.core as mx
    from mlx_lm.generate import generate_step
    from mlx_lm.models.cache import make_prompt_cache
    from mlx_lm.utils import load_model
    from tokenizers import Tokenizer

    def tell(**o):
        say.write(json.dumps(o, ensure_ascii=False) + "\n"); say.flush()

    t = time.perf_counter()
    mx.set_cache_limit(64 * 1024 * 1024)
    model, _ = load_model(Path(folder))
    # The word pieces straight from their file. Through transformers the same table took 160 MB more and half a second at every start.
    words = Tokenizer.from_file(str(Path(folder) / "tokenizer.json"))
    end = words.token_to_id("<|im_end|>")

    def tokens(q: str) -> list[int]:
        return words.encode(prompt(q), add_special_tokens=False).ids

    a, b = tokens("front app: A"), tokens("front app: زيت")
    same = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
    base = make_prompt_cache(model)
    model(mx.array(a[:same])[None], cache=base)
    mx.eval([c.state for c in base])

    def answer(q: str) -> tuple[str, float]:
        out, p, got = "", 0.0, []
        for t, logprobs in generate_step(mx.array(tokens(q)[same:]), model, max_tokens=48, prompt_cache=copy.deepcopy(base)):
            p += float(logprobs[t])
            if t == end:
                break
            got.append(t)
            out = words.decode(got)
            if "\n" in out.strip():
                break
        return out.strip().split("\n")[0], math.exp(p)

    answer("front app: Finder\nlast command: none\nhe says: Open Safari")            # the first one builds the graphics programs
    tell(ready=True, s=round(time.perf_counter() - t, 2), mb=round(mx.get_active_memory() / 1e6))
    for line in sys.stdin:
        d = None
        try:
            d = json.loads(line)
            t = time.perf_counter()
            out, p = answer(str(d["ask"])[:600])
            tell(id=d["id"], out=out, p=round(p, 4), ms=round((time.perf_counter() - t) * 1000))
        except Exception as e:                            # one bad line must not end it
            tell(id=d.get("id", 0) if isinstance(d, dict) else 0, out="mind", p=0, err=type(e).__name__)


if __name__ == "__main__":
    main(sys.argv[1])
