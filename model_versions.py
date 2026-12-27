"""The models she is made of, each in exactly the version she was tested with. Only read: install.py fetches by this table, and what loads a model looks
here for its version. A newer one is a new line here; install.py notices that the old one is not enough any more."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Part:
    what: str
    place: str                 # "owner/name" on Hugging Face, or the address of the folder a single file comes from
    version: str               # the exact revision there, never a name that can move ("main", "master")
    file: str                  # its biggest file, or its only one
    sum: str                   # the SHA-256 of that file, as its makers publish it
    size: float                # GB to download
    memory: float              # GB while it works, about; 0 = not measured
    why: str                   # why this one
    folder: str = ""           # where it is kept in ~/.orbit; "" = in the shared cache of Hugging Face
    only: tuple[str, ...] | None = None      # nothing else is fetched; None = all of it


HF = "https://huggingface.co/"
# The careful listener. The big one hears better, Arabic and English, above all in noise and when somebody else talks (4,678 clips, 27 Dec 2026), so everybody
# gets it wherever it can live, and is never moved to the small one without being told (listener.py). Numbers are GB of memory in the Mac.
BIG_FROM = 11.0                # below this it can't live at all: with her voice and her quick brain she would need 6 GB, and macOS has 3 of the 8
PLENTY = 20.0                  # below this both are on the disk: the small one listens while macOS itself says that memory is critical
ENGLISH_SMALL = False          # True: who speaks only English has the small one on every Mac. Off: in the listening test it made a third more mistakes in English too
TURN = Part("knows when he has finished", HF + "pipecat-ai/smart-turn-v3/resolve/", "f766f81d3cfdf7737ac64aad813d91bbfd56bf93", "smart-turn-v3.2-cpu.onnx",
            "2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f", 0.01, 0, "small enough for the processor", "turn")
VAD = Part("notices that somebody speaks", "https://raw.githubusercontent.com/snakers4/silero-vad/", "63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01", "src/silero_vad/data/silero_vad.onnx",       # v6.3
           "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31", 0.002, 0, "hears quiet voices and is not fooled by music", "vad")
EARS = Part("careful listener", "mlx-community/cohere-transcribe-2.0-8bit", "062c60e1cbad7fdb2591235b569fb8ba6b709f8b", "model.safetensors",
            "e9b0b6e871d69f3a79567a335775d1db33cf88c5cfec6f90f2f0f2bdb43f8571", 2.6, 2.6, "English and Arabic in one model")
EARS_SMALL = Part("careful listener, small", "mlx-community/cohere-transcribe-2.0-nano-8bit", "a672c2ff33b580749bd81473b4526a1a0b021e9f", "model.safetensors",
                  "f2f6c7d47702ff49b4b17d94f1876d92e136d6abfd74cc2364ddf0769764790f", 0.6, 0, "the same family, for a Mac with little memory")


def only_english(home: Path) -> bool:
    """He set her up without Arabic (install.py --english), and has not spoken it since."""
    return (home / "voices/english-only").exists() and not (home / "voices/arabic-spoken").exists()


def ears(memory: float, english: bool = False) -> tuple[Part, ...]:
    """The careful listeners such a Mac needs on its disk, the one that listens first. 0 = not known. english: he speaks nothing else."""
    if 0 < memory < BIG_FROM or english and ENGLISH_SMALL:
        return (EARS_SMALL,)
    return (EARS, EARS_SMALL) if 0 < memory < PLENTY else (EARS,)


CLIP = Part("learns a voice from a clip", "mlx-community/S3TokenizerV2", "e0c9886f0e1c35ae85b1f27277416fb19fc72bec", "model.safetensors",
            "928726bc1f206a613d36b8f49e297eae9c5593a21bf9b92ddfe2c23f85eb92cc", 0.5, 0.5, "both voices were made for it; in memory only while a clip is studied", only=("model.safetensors", "config.json"))
MEANING = Part("memory search", "onnx-community/embeddinggemma-300m-ONNX", "5090578d9565bb06545b4552f76e6bc2c93e4a66", "onnx/model_q4.onnx_data",
               "599962c3143b040de2dd05e5975be3e9091dd067cacc6a8f7186e3203bab9e02", 0.2, 0.2, "both languages in about 8 ms on the processor", only=("tokenizer.model", "onnx/model_q4.onnx*"))
ENGLISH = Part("English voice", "mlx-community/chatterbox-turbo-fp16", "b2d0a13aa7cfff0a06d9acb247ae91c8f19a6d75", "model.safetensors",
               "9f70328a3f6c5257257aea76e9b14c34d8225745d133e4c1e83aa31f3f72a80b", 3.0, 1.6, "made small on this Mac, it sounds the same in half the space", "voices/english",
               ("config.json", "model.safetensors", "added_tokens.json", "conds.safetensors", "merges.txt", "special_tokens_map.json", "tokenizer_config.json", "vocab.json"))
ARABIC = Part("Arabic voice", "NAMAA-Space/NAMAA-Saudi-TTS", "d95c1ab6f4a48f1f8762876ef61c5da31bda23a1", "t3_mtl23ls_v2.safetensors",
              "5967346b10f31d670dca74905451f68bf617d770c6e6cda026f5b86703609440", 2.1, 0.5, "a Saudi voice; shares the rest with the English one", "voices/saudi/model",
              ("t3_mtl23ls_v2.safetensors", "mtl_tokenizer.json"))
_RELEASE = "https://github.com/decaf7/orbit/releases/download/"
BRAIN = Part("quick brain", _RELEASE, "v0.3.1", "quick-brain.tar", "9c0ff308ea574c06b6220ae87b54547d72aebe0dcebaced717be9d6086a81cec", 0.6, 0.6, "trained for her commands", "localmind/model")
BRAIN_SMALL = Part("quick brain, small", _RELEASE, "v0.3.1", "quick-brain-small.tar", "3b2d783d5d02c6f3492b777ab8f1622608ec9294e064100bd90859fc902b0c58", 0.3, 0.3,
                   "half of it, a little less sure of itself", "localmind/model-small")
PICTURES = Part("picture maker", "black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294", "", "", 16, 0, "only when he wants it; made small on this Mac", "art/klein-4b-8bit",
                ("text_encoder/*", "transformer/*", "vae/*", "tokenizer/*", "scheduler/*", "*.json"))
