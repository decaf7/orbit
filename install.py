"""Fetches what Orbit needs besides her own code: voices, listeners and memory search. setup.sh runs it; running it again is safe,
because what is already there is left alone and a broken download starts over.

.venv/bin/python install.py            everything
.venv/bin/python install.py --english  without the Arabic voice: 2 GB less to download. The choice is remembered
.venv/bin/python install.py --arabic   with it, also when it was left out before
.venv/bin/python install.py --check    only says what is missing
.venv/bin/python install.py --pictures     also makes pictures from a description: 16 GB more to download, 9 GB kept
.venv/bin/python install.py --obsidian     keeps her memory and brain in Obsidian; gets Obsidian and makes a vault if they are missing
.venv/bin/python install.py --voice-notes    only sets up voice messages for WhatsApp and other chat apps
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import venv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hardware  # noqa: E402
import local_mind  # noqa: E402

if os.environ.get("ORBIT_WINDOW") == "1":           # the setup window shows sentences, no progress bars; count() says how far it is
    os.environ.update(HF_HUB_DISABLE_PROGRESS_BARS="1", HF_HUB_VERBOSITY="error", TRANSFORMERS_VERBOSITY="error")

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
SPACE, SPACE_ENGLISH = 15, 12       # GB that should be free before the first download, with and without the Arabic voice
FILES = {           # file: (where from, its SHA-256)
    "turn/smart-turn-v3.2-cpu.onnx": ("https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx",
                                      "2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f"),
    "vad/silero_vad.onnx": ("https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx",
                            "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"),
}
ROOMS = {"tts-venv": ("mlx-audio==0.6.12", "soundfile==0.14.0", "mlx-lm==0.32.2"), "ears-venv": ("mlx-audio==0.6.13",)}      # each engine has its own version of mlx-audio;
SHARED = {"ears-venv": "tts-venv"}              # the other packages are the same, so the listener takes them from the voice
HEAR = ("mlx-community/cohere-transcribe-2.0-8bit", "062c60e1cbad7fdb2591235b569fb8ba6b709f8b")
if 0 < hardware.this().memory < 15.5:        # a Mac with little memory gets the small listener; second.py chooses the same way
    HEAR = ("mlx-community/cohere-transcribe-2.0-nano-8bit", "a672c2ff33b580749bd81473b4526a1a0b021e9f")
MODELS = (          # (repository, version or None for the newest, only these files or None for all)
    ("mlx-community/S3TokenizerV2", None, ["model.safetensors", "config.json"]),
    (*HEAR, None),
    ("onnx-community/embeddinggemma-300m-ONNX", "5090578d9565bb06545b4552f76e6bc2c93e4a66", ["tokenizer.model", "onnx/model_q4.onnx*"]),
)
ENGLISH = "mlx-community/chatterbox-turbo-fp16"
BRAIN_FROM = "https://github.com/decaf7/orbit/releases/download/v0.2.0/"
BRAIN = ("quick-brain.tar", "ca28fd230745537bfb6f4a90a2de51ec35f1c439eb4bcda0403aa73818630d7f", "model")          # (file, its SHA-256, folder)
if hardware.this().memory < 12:              # as local_mind.py chooses: half the size on a Mac with little memory, none where it doesn't fit
    BRAIN = ("quick-brain-small.tar", "9e057dc4394b41cdc53dc2d8980d84efe2c0a30123cf665efe13340532f282e6", "model-small")
if local_mind.fits():
    BRAIN = ("", "", "")
SMALL = """import json, sys; from pathlib import Path
sys.path.insert(0, sys.argv[1])
import mlx.core as mx, mlx.nn as nn
from mlx_audio.tts.utils import load_model
source, target = map(Path, sys.argv[2:])
# What mouth_server.small() does at every start, done once: 8 bits a number in the part that thinks up the speech, the rest untouched.
w = mx.load(str(source / "model.safetensors"))
for name, m in load_model(source, lazy=True).t3.named_modules():
    if isinstance(m, nn.Linear) and m.weight.shape[-1] % 64 == 0 and "head" not in name:
        key = f"t3.{name}."
        w[key + "weight"], w[key + "scales"], w[key + "biases"] = mx.quantize(w[key + "weight"], group_size=64, bits=8)
        mx.eval(w[key + "weight"], w[key + "scales"], w[key + "biases"])
mx.save_safetensors(str(target / "model.safetensors"), w)
config = json.loads((source / "config.json").read_text())
(target / "config.json").write_text(json.dumps(config | {"quantization": {"group_size": 64, "bits": 8}}))"""
VOICE = HOME / "voices/english"
PICTURES = ("black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294")
PAINTER, SPACE_PICTURES = "mflux==0.25.0", 30
ARABIC = "NAMAA-Space/NAMAA-Saudi-TTS"
SAUDI = HOME / "voices/saudi"
NO_ARABIC = HOME / "voices/english-only"         # left here when Arabic was not wanted
CONVERT = """import sys, mlx.core as mx
source, target = sys.argv[1:]
rename = lambda k: "tfmr.model." + k[5:] if k.startswith("tfmr.") else k
mx.save_safetensors(target, {rename(k): v.astype(mx.float16) if mx.issubdtype(v.dtype, mx.floating) else v for k, v in mx.load(source).items()})"""
SAMPLE = "هلا والله، كيف حالك اليوم؟ أنا هنا إذا احتجت أي شي، وإذا ودك نسولف شوي ما عندي مانع أبدا."


DOING = [""]            # what the setup window shows now


def say(text: str) -> None:
    DOING[0] = text
    print(f"  {text}", flush=True)


def here_now() -> float:
    """GB in the folders the downloads go to, counted as they grow. Python's own folders don't matter and would take long to count."""
    from huggingface_hub.constants import HF_HUB_CACHE
    total = 0
    for top in (Path(HF_HUB_CACHE), HOME):
        for folder, inside, files in os.walk(top):
            inside[:] = [d for d in inside if not d.endswith("venv") and d != "python"]
            for f in files:
                try:
                    s = os.lstat(os.path.join(folder, f))
                    total += s.st_blocks * 512
                except OSError:
                    pass
    return total / 1e9


def count(began: float) -> None:
    """The setup window has no progress bars, and minutes of silence look broken: every few seconds it hears how much has arrived."""
    doing, since = "", 0.0
    while True:
        time.sleep(3)
        if DOING[0] != doing:
            doing, since = DOING[0], time.monotonic()
        secs = int(time.monotonic() - since)            # big pieces reach the disk a minute apart, so the clock shows that it goes on
        got = here_now() - began
        print(f"  {doing} · {secs // 60}:{secs % 60:02}" + (f" · {got:.1f} GB so far" if got > 0.05 else ""), flush=True)


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(name: str) -> None:
    """One file, taken only if it is exactly the one that was tested."""
    url, want = FILES[name]
    target = HOME / name
    if target.is_file() and digest(target) == want:
        return
    say(f"downloading {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=60) as source, part.open("wb") as out:
        shutil.copyfileobj(source, out)
    if digest(part) != want:
        part.unlink()
        raise SystemExit(f"{target.name} is not the file Orbit was tested with, so it was not installed.")
    part.replace(target)


def room(name: str) -> Path:
    """A Python environment of its own for one engine."""
    python, done = HOME / name / "bin/python", HOME / name / ".orbit-ready"
    packages = "\n".join(ROOMS[name])
    packages += f"\n# {sys.base_prefix}"             # made from another Python than Orbit's own: made again
    if not (python.exists() and done.exists() and done.read_text() == packages):
        say(f"preparing {name}")
        venv.create(HOME / name, with_pip=True, clear=True)
        pip = ["-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
        if other := SHARED.get(name):
            subprocess.run([python, *pip, "--no-deps", *ROOMS[name]], check=True)
            site = lambda n: next((HOME / n / "lib").glob("python*/site-packages"))
            (site(name) / "shared.pth").write_text(f"{site(other)}\n")          # looked at after its own packages
        else:
            subprocess.run([python, *pip, *ROOMS[name]], check=True)
        done.write_text(packages)
    return python


def model(repo: str, version: str | None, only: list[str] | None, here: bool = False) -> str:
    from huggingface_hub import snapshot_download
    return snapshot_download(repo, revision=version, allow_patterns=only, local_files_only=here)


def has_arabic() -> bool:
    return all((SAUDI / "model" / f).is_file() for f in ("t3.safetensors", "tokenizer.json"))


def wants_arabic() -> bool:
    return has_arabic() or not NO_ARABIC.exists()


def original(repo: str, files: tuple[str, ...], into: Path) -> Path:
    """A published voice, 2 to 3 GB. It is needed once, so it goes in a folder of its own that is removed after converting.
    A copy that was on this Mac before is used and left alone."""
    from huggingface_hub import snapshot_download
    try:
        old = Path(model(repo, None, list(files), here=True))
        if all((old / f).is_file() for f in files):
            return old
    except Exception:
        pass
    return Path(snapshot_download(repo, allow_patterns=list(files), local_dir=into))


def english(python: Path) -> None:
    """Her English voice, kept the way she uses it: 1.6 GB instead of 3."""
    if not (VOICE / "model.safetensors").is_file():
        say("getting the English voice")
        small, load = VOICE / "part", VOICE / "download"
        words = ("added_tokens.json", "conds.safetensors", "merges.txt", "special_tokens_map.json", "tokenizer_config.json", "vocab.json")
        source = original(ENGLISH, ("config.json", "model.safetensors", *words), load)
        say("making it small")
        small.mkdir(parents=True, exist_ok=True)
        subprocess.run([python, "-I", "-c", SMALL, str(Path(__file__).resolve().parent), source, small], check=True)
        for f in words:
            shutil.copyfile(source / f, VOICE / f)
        for f in ("config.json", "model.safetensors"):          # the big one last: when it is there, all of it is
            (small / f).replace(VOICE / f)
        small.rmdir()
    shutil.rmtree(VOICE / "download", ignore_errors=True)


def arabic_sample() -> None:
    """The voice the model follows: Orbit's own, an invented one (voices/ABOUT.txt). An earlier setup let the Mac speak the sample, so she sounded like
    somebody else; that one is replaced. A voice somebody put there on purpose stays."""
    clip, own = SAUDI / "ref-ar.wav", Path(__file__).with_name("voices") / "ref-ar.wav"
    if clip.is_file() and digest(clip) != digest(own):
        from_the_mac = clip.with_name("compare.wav")
        try:
            said = subprocess.run(["/usr/bin/say", "-v", "Majed", "-o", from_the_mac, "--file-format=WAVE", "--data-format=LEI16@24000", SAMPLE]).returncode == 0
            if not (said and from_the_mac.is_file() and abs(from_the_mac.stat().st_size - clip.stat().st_size) < 4800):
                return
        finally:
            from_the_mac.unlink(missing_ok=True)
    clip.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(own, clip)


def quick_brain() -> None:
    """Her quick brain: a small AI that turns an order in anybody's words into a command, in a moment and without internet. Published with Orbit itself."""
    name, want, folder = BRAIN
    target = HOME / "localmind" / folder
    if (target / "model.safetensors").is_file() or not name:
        return
    say("getting the quick brain")
    target.parent.mkdir(parents=True, exist_ok=True)
    file, part = target.parent / f"{name}.part", target.with_name(folder + ".part")
    try:
        with urllib.request.urlopen(BRAIN_FROM + name, timeout=60) as source, file.open("wb") as out:
            shutil.copyfileobj(source, out, 1 << 20)
        if digest(file) != want:
            raise SystemExit("The quick brain did not arrive whole. Run setup again and it is fetched anew.")
        shutil.rmtree(part, ignore_errors=True)
        with tarfile.open(file) as box:
            box.extractall(part, filter="data")
        part.replace(target)
    finally:
        file.unlink(missing_ok=True)


def arabic(python: Path) -> None:
    """Her Arabic voice: the published weights in half the size, with the layer names the engine expects."""
    folder = SAUDI / "model"
    weights = folder / "t3.safetensors"
    if not has_arabic():
        folder.mkdir(parents=True, exist_ok=True)
        say("getting the Arabic voice")
        source = original(ARABIC, ("t3_mtl23ls_v2.safetensors", "mtl_tokenizer.json"), SAUDI / "download")
        say("converting the Arabic voice")
        part = folder / "part.safetensors"
        subprocess.run([python, "-I", "-c", CONVERT, source / "t3_mtl23ls_v2.safetensors", part], check=True)
        shutil.copyfile(source / "mtl_tokenizer.json", folder / "tokenizer.json")
        part.replace(weights)
    shutil.rmtree(SAUDI / "download", ignore_errors=True)


def pictures() -> None:
    """The picture maker: FLUX.2 klein 4B from its makers, turned into 8 bits a number on this Mac, which is how pictures.py uses it."""
    import pictures as P
    if P.ready():
        return say("the picture maker is already here")
    art, load, part = HOME / "art", HOME / "art/download", HOME / "art/part"
    if (free := shutil.disk_usage(HOME).free / 1e9) < SPACE_PICTURES:
        raise SystemExit(f"The picture maker needs {SPACE_PICTURES} GB while installing and keeps 9; {free:.0f} GB are free.")
    python = art / "venv/bin/python"
    if not (art / "venv/bin/mflux-generate-flux2").exists():
        say("preparing the picture maker")
        venv.create(art / "venv", with_pip=True, clear=True)
        subprocess.run([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", PAINTER], check=True)
    say("getting the picture model, 16 GB")
    from huggingface_hub import snapshot_download
    snapshot_download(PICTURES[0], revision=PICTURES[1], local_dir=load,
                      allow_patterns=["text_encoder/*", "transformer/*", "vae/*", "tokenizer/*", "scheduler/*", "*.json"])
    say("making it small")
    shutil.rmtree(part, ignore_errors=True)
    subprocess.run([python, art / "venv/bin/mflux-save", "--model", load, "--base-model", "flux2-klein-4b", "--quantize", "8", "--path", part], check=True)
    part.replace(art / P.MODEL)
    shutil.rmtree(load, ignore_errors=True)
    say("the picture maker is ready")


def has_cable() -> bool:
    """Is there a silent sound cable that voice_message.py can use?"""
    from voice_message import cable
    return cable() is not None


def voice_notes() -> None:
    """What she needs to record a voice message with a chat app's own microphone button: BlackHole, a free sound cable,
    and WhatsApp if it isn't there and is wanted. Both come from their makers through Homebrew, which may ask for the Mac's password."""
    brew = shutil.which("brew") or next((p for p in ("/opt/homebrew/bin/brew",) if os.access(p, os.X_OK)), None)
    cable = has_cable()
    chat = any((folder / "WhatsApp.app").exists() for folder in (Path("/Applications"), Path.home() / "Applications"))
    if os.environ.get("ORBIT_WINDOW") == "1":
        return say("voice messages are ready") if cable else cable_by_window()
    if not brew and not (cable and chat):
        raise SystemExit("Voice messages need Homebrew to install BlackHole (https://brew.sh), or install it yourself: https://existential.audio/blackhole/")
    if cable:
        say("the sound cable is already here")
    else:
        say("installing BlackHole, the sound cable")
        if subprocess.run([brew, "install", "--cask", "blackhole-2ch"]).returncode:
            raise SystemExit("BlackHole was not installed. Everything else works without it.")
    if chat:
        say("WhatsApp is already here")
    elif sys.stdin.isatty() and input("  Install WhatsApp too? [y/N] ").strip().lower() in ("y", "yes"):
        if subprocess.run([brew, "install", "--cask", "whatsapp"]).returncode:
            raise SystemExit("WhatsApp was not installed. You can get it from https://www.whatsapp.com/download")
        say("open WhatsApp once and link it with your phone")
    say("voice messages are ready" if cable else "restart your Mac once, then voice messages are ready")


def cable_by_window() -> None:
    """From the setup window nobody can type a password, so macOS asks for it in its own window. Homebrew isn't needed."""
    import cable
    say("getting BlackHole, the sound cable")
    for last in (False, True):                          # the net can stumble once
        try:
            say("your Mac asks for its password now, to add BlackHole")
            cable.install(HOME)
            return say("voice messages are ready")
        except cable.NotNow:
            return say("! BlackHole was left out, because the password window was closed. Orbit offers it again when you need it.")
        except Exception as why:  # noqa: BLE001 - everything else goes on without it
            if last:
                say(f"! BlackHole could not be installed ({why}). Everything else works; Orbit offers it again when you need it.")


def missing() -> list[str]:
    gone = [n for n, (_, want) in FILES.items() if not (HOME / n).is_file() or digest(HOME / n) != want]
    gone += [n for n in ROOMS if not (HOME / n / "bin/python").exists()]
    gone += [n for n in ("voices/english/model.safetensors",) if not (HOME / n).is_file()]
    if wants_arabic():
        gone += [n for n in ("voices/saudi/model/t3.safetensors", "voices/saudi/model/tokenizer.json", "voices/saudi/ref-ar.wav") if not (HOME / n).is_file()]
    if BRAIN[0] and not (HOME / "localmind" / BRAIN[2] / "model.safetensors").is_file():
        gone.append("localmind/" + BRAIN[2])
    for repo, version, only in MODELS:
        try:
            model(repo, version, only, here=True)
        except Exception:
            gone.append(repo)
    return gone


def main() -> None:
    if "--voice-notes" in sys.argv:
        return voice_notes()
    if "--obsidian" in sys.argv:
        import brain
        raise SystemExit(not brain.set_up(say))
    if "--pictures" in sys.argv:
        return pictures()
    if "--english" in sys.argv:
        if has_arabic():
            say("the Arabic voice is already here, so it stays")
        else:
            NO_ARABIC.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            NO_ARABIC.touch()
            shutil.rmtree(SAUDI / "download", ignore_errors=True)        # half a download of a voice nobody wants
    elif "--arabic" in sys.argv:
        NO_ARABIC.unlink(missing_ok=True)
    gone = missing()
    if "--check" not in sys.argv:
        import brain
        say("her memory is ready" if brain.start() else "her memory is already here")
    if "--check" in sys.argv:
        print("\n".join(gone) or "Everything is here.")
        raise SystemExit(bool(gone))
    if has_arabic():
        arabic_sample()
    if not gone:
        return say("everything is already here")
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    HOME.chmod(0o700)
    space = SPACE if wants_arabic() else SPACE_ENGLISH
    if (free := shutil.disk_usage(HOME).free / 1e9) < space:
        raise SystemExit(f"Orbit's voices and listeners need up to {space} GB while installing; {free:.0f} GB are free.")
    if os.environ.get("ORBIT_WINDOW") == "1":
        threading.Thread(target=count, args=(here_now(),), daemon=True).start()
    for name in FILES:
        fetch(name)
    speak, _ = room("tts-venv"), room("ears-venv")
    for repo, version, only in MODELS:
        say(f"getting {repo.split('/')[1]}")
        model(repo, version, only)
    english(speak)
    if wants_arabic():
        arabic_sample()
        arabic(speak)
    quick_brain()
    if gone := missing():
        raise SystemExit("Still missing: " + ", ".join(gone))
    say("voices and listeners are ready")


if __name__ == "__main__":
    main()
