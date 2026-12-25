"""Fetches what Orbit needs besides her own code: voices, listeners and memory search. setup.sh runs it; running it again is safe,
because what is already there and whole is left alone. What is damaged, half finished or older than this version wants is fetched again (made_of.py).

.venv/bin/python install.py            everything
.venv/bin/python install.py --english  without the Arabic voice: 2 GB less to download. The choice is remembered
.venv/bin/python install.py --arabic   with it, also when it was left out before
.venv/bin/python install.py --check    only says what is missing
.venv/bin/python install.py --back     the quick brain before the newest one, while it is still kept
.venv/bin/python install.py --pictures     also makes pictures from a description: 16 GB more to download, 9 GB kept
.venv/bin/python install.py --obsidian     keeps her memory and brain in Obsidian; gets Obsidian and makes a vault if they are missing
.venv/bin/python install.py --voice-notes    only sets up voice messages for WhatsApp and other chat apps
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hardware  # noqa: E402
import local_mind  # noqa: E402
import made_of  # noqa: E402
from made_of import Part  # noqa: E402

os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"      # everything here is public. An account left on this Mac is not sent along, and one that ran out would be refused
WINDOW = os.environ.get("ORBIT_WINDOW") == "1"       # the setup window shows sentences, no progress bars; count() says how far it is
if WINDOW:
    os.environ.update(HF_HUB_DISABLE_PROGRESS_BARS="1", HF_HUB_VERBOSITY="error", TRANSFORMERS_VERBOSITY="error")

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
SPACE, SPACE_ENGLISH = 15, 12       # GB that should be free before the first download, with and without the Arabic voice
FILES = {f"{p.folder}/{Path(p.file).name}": (p.place + p.version + "/" + p.file, p.sum) for p in (made_of.TURN, made_of.VAD)}      # file: (where from, its SHA-256)
ROOMS = {"tts-venv": ("mlx-audio==0.6.12", "soundfile==0.14.0", "mlx-lm==0.32.2"), "ears-venv": ("mlx-audio==0.6.13",)}      # each engine has its own version of mlx-audio;
SHARED = {"ears-venv": "tts-venv"}              # the other packages are the same, so the listener takes them from the voice
MODELS = (made_of.CLIP, *made_of.ears(hardware.this().memory), made_of.MEANING)       # second.py chooses the listener the same way
_brain = made_of.BRAIN_SMALL if hardware.this().memory < local_mind.ROOMY else made_of.BRAIN       # as local_mind.py chooses: none where it doesn't fit
BRAIN_FROM = _brain.place + _brain.version + "/"
BRAIN = ("", "", "") if local_mind.fits() else (_brain.file, _brain.sum, Path(_brain.folder).name)         # (file, its SHA-256, folder)
REFUSED = "refused"               # beside the quick brain: the version that was no good on this Mac, so that it is not fetched again and again
TIGHT = 5                         # GB: with less than this left, the brain before goes as soon as the new one has passed its check
EXAM = (("Finder", "Open Safari", "open safari"), ("Finder", "Unmute the laptop", "unmute"), ("Finder", "Exit out of Discord", "quit discord"), ("Google Chrome", "Reload the paste", "reload"),
        ("Finder", "وطي صوت الماك", "volume down"), ("Finder", "خذي screenshot للشاشة", "screenshot"))         # what the first one could do already; one slip is allowed
READY = ".orbit-ready"          # lies in every finished folder: which version it is, and for a model the checksum of each file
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
PAINTER, SPACE_PICTURES = "mflux==0.25.0", 30
SAUDI = HOME / "voices/saudi"
NO_ARABIC = HOME / "voices/english-only"         # left here when Arabic was not wanted
CONVERT = """import sys, mlx.core as mx
source, target = sys.argv[1:]
rename = lambda k: "tfmr.model." + k[5:] if k.startswith("tfmr.") else k
mx.save_safetensors(target, {rename(k): v.astype(mx.float16) if mx.issubdtype(v.dtype, mx.floating) else v for k, v in mx.load(source).items()})"""
SAMPLE = "هلا والله، كيف حالك اليوم؟ أنا هنا إذا احتجت أي شي، وإذا ودك نسولف شوي ما عندي مانع أبدا."


class Coming:
    """One download, for the setup window: how big it is and where it lands."""

    def __init__(self, size: float, *at: Path) -> None:
        self.size, self.at, self.done, self.before = size, at, False, None

    def lies(self) -> float:
        return weigh(*self.at)

    def arrived(self) -> float:
        """GB. What an earlier try left counts, because it isn't fetched again. Never more than its size."""
        if self.done:
            return self.size
        got = self.lies()
        if self.before is not None:                     # it is coming now; Hugging Face may keep it in a folder that all models share
            had, disk = self.before
            got = max(got, had + here_now() - disk)
        return min(self.size, got)


COMING: dict[str, Coming] = {}       # what has to be fetched this time


def say(text: str) -> None:
    print(f"  {text}", flush=True)


def plainly(name: str) -> str:
    """For the setup window: what a part is for. Its real name says nothing to somebody who only wants to talk to his Mac."""
    return {"tts-venv": "the voice engine", "ears-venv": "the listening engine", made_of.EARS.place: "the part that listens", made_of.EARS_SMALL.place: "the light part that listens",
            made_of.CLIP.place: "the part that shapes the voice", made_of.MEANING.place: "the part that searches the memory"}.get(name, "a small helper") if WINDOW else name


def weigh(*tops: Path) -> float:
    """GB on the disk in these files and folders."""
    total = 0
    for top in tops:
        for folder, inside, files in os.walk(top) if top.is_dir() else [(top.parent, [], [top.name])]:
            inside[:] = [d for d in inside if "venv" not in d and d != "python"]            # Python's own folders don't matter and would take long to count
            for f in files:
                try:
                    total += os.lstat(os.path.join(folder, f)).st_blocks * 512
                except OSError:
                    pass
    return total / 1e9


def here_now() -> float:
    """GB in the folders the downloads go to, counted as they grow."""
    from huggingface_hub.constants import HF_HUB_CACHE
    return weigh(Path(HF_HUB_CACHE), HOME)


def expect(gone: list[str]) -> None:
    """What this setup fetches, by the sizes in made_of.py. The engines' Python packages have no size there, so they are not in it."""
    from huggingface_hub.constants import HF_HUB_CACHE
    COMING.clear()
    COMING.update({p.place: Coming(p.size, Path(HF_HUB_CACHE) / f"models--{p.place.replace('/', '--')}") for p in MODELS if p.place in gone})
    if "voices/english/model.safetensors" in gone:
        COMING["english"] = Coming(made_of.ENGLISH.size, VOICE.with_name("english.download"))
    if "voices/saudi/model/t3.safetensors" in gone:
        COMING["arabic"] = Coming(made_of.ARABIC.size, SAUDI / "download")
    if BRAIN[0] and "localmind/" + BRAIN[2] in gone:
        COMING["brain"] = Coming(_brain.size, HOME / "localmind" / f"{BRAIN[0]}.part")


@contextlib.contextmanager
def coming(name: str):
    """Around a download, so that count() knows which one it is. It is all there when nothing went wrong."""
    it = COMING.get(name) if WINDOW else None
    if it:
        it.before = it.lies(), here_now()
    yield
    if it:
        it.done = True


def count() -> None:
    """Minutes of silence look broken: every few seconds the setup window hears how much has arrived, and of how much."""
    most, of = 0.0, sum(c.size for c in COMING.values())
    while of:
        most = max(most, sum(c.arrived() for c in list(COMING.values())))
        print(f"@gb {most:.2f} {of:.2f}", flush=True)
        time.sleep(3)


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(name: str) -> None:
    """One file, taken only if it is exactly the one that was tested."""
    url, want = FILES[name]
    target = HOME / name
    if target.is_file() and digest(target) == want:
        return
    say(f"getting {plainly(target.name)}" if WINDOW else f"downloading {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=60) as source, part.open("wb") as out:
        shutil.copyfileobj(source, out)
    if digest(part) != want:
        part.unlink()
        raise SystemExit(f"{target.name} is not the file Orbit was tested with, so it was not installed.")
    part.replace(target)


def back(folder: Path) -> None:
    """The Mac went off in the one moment between two versions: the old one goes back to its place."""
    old = folder.with_name(folder.name + ".old")
    for was in (old, folder.with_name(folder.name + local_mind.BEFORE)):
        if was.exists() and not folder.exists():
            was.replace(folder)


@contextlib.contextmanager
def fresh(folder: Path, keep: bool = False):
    """A new version is made beside the one she uses and takes its place only when it is whole. If anything goes wrong before, the old one is still there.
    For that moment both lie on the disk: 2.1 GB more for the English voice, about 1 for the others.
    keep: the old one stays beside it as "….before", until the new one has shown that it works. Never more than one: when the one that goes was
    still on trial itself, the one before it is the last that is known to work."""
    part, old = (folder.with_name(folder.name + end) for end in (".part", ".old"))
    back(folder)
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    try:
        yield part
        if not (part / READY).is_file():
            raise SystemExit(f"{folder.name} did not get finished. Run setup again.")
        shutil.rmtree(old, ignore_errors=True)
        if folder.exists():
            folder.replace(old)
        part.replace(folder)
    finally:
        back(folder)
        shutil.rmtree(part, ignore_errors=True)
    before = folder.with_name(folder.name + local_mind.BEFORE)
    if keep and old.exists() and not before.exists():
        old.replace(before)
        os.utime(before)                    # its days are counted from now
    shutil.rmtree(old, ignore_errors=True)


def recipe(name: str) -> str:
    """What an engine's environment is made of: its packages, and the Python. Made from another Python than Orbit's own, it is made again."""
    return "\n".join(ROOMS[name]) + f"\n# {sys.base_prefix}"


def room_ready(name: str) -> bool:
    done = HOME / name / READY
    return (HOME / name / "bin/python").exists() and done.is_file() and done.read_text() == recipe(name)


def room(name: str) -> Path:
    """A Python environment of its own for one engine. Orbit only ever starts its bin/python, so it can be made beside the old one and moved."""
    if not room_ready(name):
        say(f"preparing {plainly(name)}")
        with fresh(HOME / name) as new:
            venv.create(new, with_pip=True, clear=True)
            python = new / "bin/python"
            pip = ["-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
            if other := SHARED.get(name):
                subprocess.run([python, *pip, "--no-deps", *ROOMS[name]], check=True)
                site = lambda folder: next((folder / "lib").glob("python*/site-packages"))
                (site(new) / "shared.pth").write_text(f"{site(HOME / other)}\n")          # looked at after its own packages
            else:
                subprocess.run([python, *pip, *ROOMS[name]], check=True)
            subprocess.run([python, "-I", "-c", "import mlx_audio"], check=True)           # it starts, so it may take the old one's place
            (new / READY).write_text(recipe(name))
    return HOME / name / "bin/python"


def model(p: Part, here: bool = False) -> Path:
    from huggingface_hub import snapshot_download
    return Path(snapshot_download(p.place, revision=p.version, allow_patterns=list(p.only) if p.only else None, local_files_only=here))


def chain(f: Path) -> list[Path]:
    """A file in the cache of Hugging Face and every link on the way to where its content really lies, which can be one more folder that all models share."""
    way = [f]
    while way[-1].is_symlink():
        way.append(way[-1].parent / os.readlink(way[-1]))
    return way


def damaged(p: Part, folder: Path) -> list[Path]:
    """The files of a download that are not what their makers published. The first link of each leads to its checksum as a name: SHA-256 for the big
    ones, git's for the small ones. So nothing has to be written down to check them."""
    def good(f: Path) -> bool:
        name = p.sum if f == folder / p.file else chain(f)[:2][-1].name
        if not f.is_file() or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", name):
            return f.is_file()
        return digest(f) == name if len(name) == 64 else hashlib.sha1(b"blob %d\0" % f.stat().st_size + f.read_bytes()).hexdigest() == name
    return [f for f in {folder / p.file, *(f for f in folder.rglob("*") if not f.is_dir())} if not good(f)]


def model_ready(p: Part, mend: bool = False) -> bool:
    """Is it here in the right version, complete and undamaged? mend: what is damaged goes, so that it is fetched again."""
    try:
        bad = damaged(p, model(p, here=True))
    except Exception:  # noqa: BLE001 - not here, or not all of it
        return False
    for f in bad if mend else ():
        for piece in reversed(chain(f)):          # all of it, or the same content is linked again instead of fetched
            piece.unlink(missing_ok=True)
    return not bad


def finish(folder: Path, version: str) -> None:
    """Writes beside a model which version it is and the checksum of every file."""
    files = sorted(f for f in folder.iterdir() if f.is_file() and not f.name.startswith("."))
    (folder / READY).write_text("\n".join([version, *(f"{digest(f)}  {f.name}" for f in files)]) + "\n")


def complete(f: Path) -> bool:
    """Is a file of weights as long as its own first lines say?"""
    try:
        with f.open("rb") as s:
            n = int.from_bytes(s.read(8), "little")
            ends = [v["data_offsets"][1] for k, v in json.loads(s.read(n)).items() if k != "__metadata__"] if n < 1 << 27 else []
        return bool(ends) and f.stat().st_size == 8 + n + max(ends)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def ready(folder: Path, version: str, need: tuple[str, ...]) -> bool:
    """Is a model that was finished on this Mac the version Orbit wants, with every file as it was? Earlier setups wrote nothing
    beside it. There was only one version then, so it is enough that it is complete; main() writes the rest."""
    if not all((folder / f).is_file() for f in need):
        return False
    try:
        first, *rest = (folder / READY).read_text().splitlines()
    except (OSError, ValueError):
        return all(complete(folder / f) for f in need if f.endswith(".safetensors"))
    return first == version and bool(rest) and all((folder / f).is_file() and digest(folder / f) == want for want, _, f in (line.partition("  ") for line in rest))


def made_here() -> list[tuple[str, Path, str, tuple[str, ...]]]:
    """The models that are finished on this Mac: (what --check calls it, folder, version, the files it can't do without)."""
    out = [("voices/english/model.safetensors", VOICE, made_of.ENGLISH.version, made_of.ENGLISH.only)]
    if wants_arabic():
        out.append(("voices/saudi/model/t3.safetensors", SAUDI / "model", made_of.ARABIC.version, ("t3.safetensors", "tokenizer.json")))
    if BRAIN[0]:
        at = HOME / "localmind" / BRAIN[2]
        out.append(("localmind/" + BRAIN[2], at, version_of(at) if no_good() == BRAIN[1] else BRAIN[1], ("model.safetensors",)))
    return out


def is_whole(folder: Path) -> bool:
    """Worth keeping? A damaged one is no way back."""
    return (folder / "model.safetensors").is_file() and ready(folder, version_of(folder), ("model.safetensors",))


def is_ready(folder: Path) -> bool:
    return any(at == folder and ready(at, version, need) for _, at, version, need in made_here())


def has_arabic() -> bool:
    return all((SAUDI / "model" / f).is_file() for f in ("t3.safetensors", "tokenizer.json"))


def wants_arabic() -> bool:
    return has_arabic() or not NO_ARABIC.exists()


def original(p: Part, into: Path) -> Path:
    """A published voice, 2 to 3 GB. It is needed once, so it goes in a folder of its own that is removed after converting.
    A copy that was on this Mac before is used and left alone."""
    from huggingface_hub import snapshot_download
    try:
        old = model(p, here=True)
        if all((old / f).is_file() for f in p.only) and not damaged(p, old):
            return old
    except Exception:
        pass
    snapshot_download(p.place, revision=p.version, allow_patterns=list(p.only), local_dir=into)       # goes on where it stopped
    if digest(into / p.file) != p.sum:
        (into / p.file).unlink()
        raise SystemExit(f"The {p.what} did not arrive whole. Run setup again and it is fetched anew.")
    return into


def english(python: Path) -> None:
    """Her English voice, kept the way she uses it: 2.1 GB instead of 3."""
    load = VOICE.with_name("english.download")
    if not is_ready(VOICE):
        say("getting the English voice")
        if (VOICE / "download").is_dir() and not load.exists():         # where an earlier setup began it
            (VOICE / "download").replace(load)
        with coming("english"):
            source = original(made_of.ENGLISH, load)
        say("preparing the English voice for this Mac" if WINDOW else "making it small")
        with fresh(VOICE) as new:
            subprocess.run([python, "-I", "-c", SMALL, str(Path(__file__).resolve().parent), source, new], check=True)
            for f in made_of.ENGLISH.only:
                if not (new / f).exists():
                    shutil.copyfile(source / f, new / f)
            finish(new, made_of.ENGLISH.version)
    for rest in (load, VOICE / "download", VOICE / "part"):
        shutil.rmtree(rest, ignore_errors=True)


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


def version_of(folder: Path) -> str:
    try:
        return (folder / READY).read_text().split("\n")[0]
    except (OSError, ValueError):
        return ""


def no_good() -> str:
    try:
        return (HOME / "localmind" / REFUSED).read_text().strip()
    except (OSError, ValueError):
        return ""


def trial(folder: Path) -> str | None:
    """The new quick brain is started once, the way Orbit starts it, and asked a few easy things. "" = fine, None = it can't be tried now, else what is wrong."""
    if not room_ready("tts-venv") or hardware.pressure() >= 4:
        return None
    ask = "".join(json.dumps({"id": i, "ask": local_mind.question(said, {"front_app": app})}) + "\n" for i, (app, said, _) in enumerate(EXAM))
    try:
        r = subprocess.run([HOME / "tts-venv/bin/python", "-I", Path(__file__).with_name("local_server.py"), folder], input=ask, capture_output=True, text=True, timeout=120)
        got = [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return f"it did not start ({type(e).__name__})"
    if not any(d.get("ready") for d in got):
        return "it did not start"
    out = {d.get("id"): str(d.get("out", "")).casefold() for d in got}
    right = sum(out.get(i, "").startswith(want) for i, (_, _, want) in enumerate(EXAM))
    return "" if right >= len(EXAM) - 1 else f"it understood {right} of {len(EXAM)} easy orders"


def go_back(folder: Path) -> bool:
    """The quick brain before this one takes its place again. The newer one goes, and is remembered as no good for this Mac."""
    before, bad = folder.with_name(folder.name + local_mind.BEFORE), version_of(folder)
    if not (before / "model.safetensors").is_file():
        return False
    out = folder.with_name(folder.name + ".part")
    shutil.rmtree(out, ignore_errors=True)
    if folder.exists():
        folder.replace(out)
    before.replace(folder)
    shutil.rmtree(out, ignore_errors=True)
    (folder.parent / REFUSED).write_text(bad)
    return True


def prove_brain(folder: Path) -> None:
    """While the brain before is still there: is the new one good enough to stay?"""
    before = folder.with_name(folder.name + local_mind.BEFORE)
    if not before.exists():
        return
    wrong = trial(folder)
    if wrong and trial(before) != "":
        wrong = None                        # the one that has worked for weeks fails as well: it is the engine or the moment, not the new one
    if wrong and go_back(folder):
        return say(f"{'' if WINDOW else '! '}the new quick brain is no good on this Mac: {wrong}. The one before is back")
    size = sum(f.stat().st_size for f in before.iterdir() if f.is_file()) / 1e9
    if wrong is None:
        return say(f"the new quick brain could not be tried now. The one before is kept too ({size:.1f} GB); the next setup tries again")
    if shutil.disk_usage(HOME).free / 1e9 < TIGHT:
        shutil.rmtree(before, ignore_errors=True)
        return say("the new quick brain works. The one before is gone, because the disk is nearly full")
    say(f"the new quick brain works. The one before is kept for some days ({size:.1f} GB), then it goes by itself")


def quick_brain() -> None:
    """Her quick brain: a small AI that turns an order in anybody's words into a command, in a moment and without internet. Published with Orbit itself."""
    name, want, folder = BRAIN
    target = HOME / "localmind" / folder
    if not name or is_ready(target):
        return prove_brain(target) if name else None
    say("getting the quick brain")
    target.parent.mkdir(parents=True, exist_ok=True)
    file = target.parent / f"{name}.part"
    have = file.stat().st_size if file.is_file() else 0
    if not have or digest(file) != want:              # a line that breaks leaves what came so far, and the next try asks only for the rest
        ask = urllib.request.Request(BRAIN_FROM + name, headers={"Range": f"bytes={have}-"}) if have else BRAIN_FROM + name
        try:
            with coming("brain"), urllib.request.urlopen(ask, timeout=60) as source, file.open("ab" if have and source.status == 206 else "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
                size = source.headers.get("Content-Length")
                if size and out.tell() < int(size) + (have if source.status == 206 else 0):
                    raise SystemExit("The line broke while the quick brain came. Run setup again and it goes on from there.")
        except urllib.error.HTTPError as e:
            if e.code == 416:                         # there is no rest: what lies here is something else
                file.unlink()
            raise
    try:
        if digest(file) != want:
            raise SystemExit("The quick brain did not arrive whole. Run setup again and it is fetched anew.")
        with fresh(target, keep=is_whole(target)) as new, tarfile.open(file) as box:
            box.extractall(new, filter="data")
            finish(new, want)
        prove_brain(target)
    finally:
        file.unlink(missing_ok=True)


def arabic(python: Path) -> None:
    """Her Arabic voice: the published weights in half the size, with the layer names the engine expects."""
    if not is_ready(SAUDI / "model"):
        say("getting the Arabic voice")
        with coming("arabic"):
            source = original(made_of.ARABIC, SAUDI / "download")
        say("preparing the Arabic voice for this Mac" if WINDOW else "converting the Arabic voice")
        with fresh(SAUDI / "model") as new:
            subprocess.run([python, "-I", "-c", CONVERT, source / made_of.ARABIC.file, new / "t3.safetensors"], check=True)
            shutil.copyfile(source / "mtl_tokenizer.json", new / "tokenizer.json")
            finish(new, made_of.ARABIC.version)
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
    snapshot_download(made_of.PICTURES.place, revision=made_of.PICTURES.version, local_dir=load, allow_patterns=list(made_of.PICTURES.only))
    say("preparing the picture maker for this Mac" if WINDOW else "making it small")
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
    if WINDOW:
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
    """What is not here, damaged, half finished or in another version than Orbit wants now. Every file is read once: a few seconds."""
    gone = [n for n, (_, want) in FILES.items() if not (HOME / n).is_file() or digest(HOME / n) != want]
    gone += [n for n in ROOMS if not room_ready(n)]
    gone += [name for name, folder, version, need in made_here() if not ready(folder, version, need)]
    if wants_arabic() and not (SAUDI / "ref-ar.wav").is_file():
        gone.append("voices/saudi/ref-ar.wav")
    return gone + [p.place for p in MODELS if not model_ready(p)]


def space_for(gone: list[str]) -> float:
    """GB that should be free before these are fetched. An update of one engine must not ask for the room of everything."""
    big = {p.place: p.size for p in MODELS} | {n: 1.5 for n in ROOMS} | {"voices/english/model.safetensors": 5, "voices/saudi/model/t3.safetensors": 3.5}
    return min(SPACE if wants_arabic() else SPACE_ENGLISH, 1 + sum(big.get(n, 1.3 if n.startswith("localmind") else 0) for n in gone))


def half() -> float:
    """GB of downloads that stopped on the way. They go on where they are, so their room is not needed again."""
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
    except ImportError:
        HF_HUB_CACHE = HOME                     # not there yet: then nothing of it is on the disk either
    lying = [f for top in (VOICE.with_name("english.download"), SAUDI / "download") for f in top.rglob("*")]
    lying += [f for p in MODELS for f in (Path(HF_HUB_CACHE) / f"models--{p.place.replace('/', '--')}" / "blobs").glob("*.incomplete")]
    return sum(f.stat().st_blocks * 512 for f in lying if f.is_file()) / 1e9


def main() -> None:
    if "--voice-notes" in sys.argv:
        return voice_notes()
    if "--obsidian" in sys.argv:
        import brain
        raise SystemExit(not brain.set_up(say))
    if "--pictures" in sys.argv:
        return pictures()
    if "--back" in sys.argv:
        if not BRAIN[2] or not go_back(HOME / "localmind" / BRAIN[2]):
            raise SystemExit("There is no earlier quick brain on this Mac: it goes when the new one has worked for some days.")
        return say(f"the quick brain before is back. Quit Orbit and open it again. To try the newer one once more, delete {HOME / 'localmind' / REFUSED} and run setup")
    if "--english" in sys.argv:
        if has_arabic():
            say("the Arabic voice is already here, so it stays")
        else:
            NO_ARABIC.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            NO_ARABIC.touch()
            shutil.rmtree(SAUDI / "download", ignore_errors=True)        # half a download of a voice nobody wants
    elif "--arabic" in sys.argv:
        NO_ARABIC.unlink(missing_ok=True)
    if "--check" not in sys.argv:
        for folder in (*(HOME / n for n in ROOMS), *(at for _, at, _, _ in made_here())):
            back(folder)
    gone = missing()
    if "--check" not in sys.argv:
        import brain
        made = brain.start()
        say("checking what is already here" if WINDOW else "her memory is ready" if made else "her memory is already here")
    if "--check" in sys.argv:
        print("\n".join(gone) or "Everything is here.")
        raise SystemExit(bool(gone))
    if has_arabic():
        arabic_sample()
    for name, folder, version, _ in made_here():
        if name not in gone and not (folder / READY).is_file():
            finish(folder, version)
    if not gone:
        quick_brain()                       # one that could not be tried last time
        return say("everything is already here")
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    HOME.chmod(0o700)
    space = max(1, space_for(gone) - half())
    if (free := shutil.disk_usage(HOME).free / 1e9) < space:
        raise SystemExit(f"Orbit's voices and listeners need up to {space:.0f} GB while installing; {free:.0f} GB are free.")
    if WINDOW:
        expect(gone)
        threading.Thread(target=count, daemon=True).start()
    for name in FILES:
        fetch(name)
    speak, _ = room("tts-venv"), room("ears-venv")
    for p in MODELS:
        if not model_ready(p, mend=True):
            say(f"getting {plainly(p.place) if WINDOW else p.place.split('/')[1]}")
            with coming(p.place):
                model(p)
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
