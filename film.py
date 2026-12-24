"""Small films on this Mac: scenes with pictures or clips, her voice, moving shots, captions and music, put together into one file.

Runs as a program of its own (film.py FOLDER), so stop ends all of it and she can go on talking. FOLDER holds plan.json; every
picture and every spoken line is kept there, so a change to one scene makes only that scene again."""
from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FILMS = Path.home() / "Movies" / "Orbit"
SIZE = {"wide": (1920, 1080), "tall": (1080, 1920), "square": (1080, 1080)}
DRAWN = {"wide": "film", "tall": "reel", "square": "square"}
MOVES = ("in", "out", "left", "right", "up", "still")
FPS, SR, CROSS = 30, 48000, 0.5
LEAD, TAIL = 0.45, 0.7          # quiet before and after the words of a scene
MOST, LONGEST = 24, 240.0
CLIPS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
PICTURES = {".png", ".jpg", ".jpeg", ".heic", ".webp", ".tiff"}
_stop = [False]


class Trouble(Exception):
    pass


class Stopped(Exception):
    pass


def check(plan: dict) -> dict:
    """The plan with everything filled in, or one sentence about what is wrong."""
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= MOST:
        raise Trouble(f"a film needs 1 to {MOST} scenes")
    out = {"title": str(plan.get("title") or "film")[:60], "shape": plan.get("shape") or "wide", "lang": "ar" if plan.get("lang") == "ar" else "en",
           "style": str(plan.get("style") or ""), "music": str(plan.get("music") or ""), "captions": plan.get("captions", True) is not False, "scenes": []}
    if out["shape"] not in SIZE:
        raise Trouble(f"shape is one of {', '.join(SIZE)}")
    if out["music"] and not Path(out["music"]).expanduser().is_file():
        raise Trouble(f"there is no music file at {out['music']}")
    for i, s in enumerate(scenes, 1):
        if not isinstance(s, dict):
            raise Trouble(f"scene {i} is not a scene")
        known = {k: s[k] for k in ("show", "file", "color", "say", "title", "motion", "seconds") if s.get(k) not in (None, "")}
        if odd := set(s) - {"show", "file", "color", "say", "title", "motion", "seconds"}:
            raise Trouble(f"scene {i}: I don't know {', '.join(sorted(odd))}")
        if not any(k in known for k in ("show", "file", "color")):
            raise Trouble(f"scene {i} shows nothing: give show, file or color")
        if "file" in known:
            f = Path(known["file"]).expanduser()
            if not f.is_file() or f.suffix.lower() not in CLIPS | PICTURES:
                raise Trouble(f"scene {i}: {known['file']} is not a picture or video that exists")
            known["file"] = str(f)
        if known.setdefault("motion", MOVES[(i - 1) % 4]) not in MOVES:
            raise Trouble(f"scene {i}: motion is one of {', '.join(MOVES)}")
        if "seconds" in known and not 1 <= float(known["seconds"]) <= 60:
            raise Trouble(f"scene {i}: seconds goes from 1 to 60")
        out["scenes"].append(known)
    if (sec := guess(out)) > LONGEST:
        raise Trouble(f"that would be about {sec:.0f} s; at most {LONGEST:.0f}")
    return out


def guess(plan: dict) -> float:
    from mouth import expected_seconds
    return sum(max(float(s.get("seconds", 0)), expected_seconds(s["say"]) + LEAD + TAIL if s.get("say") else 0, 3.0 if not s.get("seconds") else 0)
               for s in plan["scenes"])


def work_time(plan: dict) -> float:
    """Seconds it will take to make, roughly, as measured on this Mac."""
    said = any(s.get("say") for s in plan["scenes"])
    return 23 * sum("show" in s for s in plan["scenes"]) + (15 if said else 0) + 1.6 * guess(plan) + 5


_since = [time.time()]


def ask_stop() -> bool:
    from options import halted
    _stop[0] = _stop[0] or halted(_since[0])
    return _stop[0]


def start(plan: dict) -> tuple[Path, dict]:
    """Begin a film, or go on with the one of that title: what did not change is not made again."""
    import re
    plan = {**check(plan), "tell": True}
    folder = FILMS / ("-".join(re.findall(r"\w+", plan["title"])[:6]) or "film")
    if working(folder):
        raise Trouble("that film is being made right now")
    if any(working(f) for f in FILMS.glob("*") if f.is_dir()):
        raise Trouble("another film is being made right now; one at a time")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    (folder / "state.json").write_text(json.dumps({"state": "working", "doing": "starting", "part": 0, "t": time.time()}))
    with open(folder / "log.txt", "w") as log:
        subprocess.Popen(["/usr/bin/nice", "-n", "10", sys.executable, str(HERE / "film.py"), str(folder)], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, start_new_session=True)
    return folder, plan


def state(folder: Path) -> dict:
    try:
        return json.loads((folder / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def working(folder: Path) -> bool:
    s = state(folder)
    return s.get("state") == "working" and time.time() - s.get("t", 0) < 300


def tell(folder: Path, end: dict) -> None:
    """She says by herself that it is there, and it opens; after a stop she says nothing."""
    import fetch
    try:
        plan = json.loads((folder / "plan.json").read_text())
    except (OSError, ValueError):
        return
    if not plan.get("tell") or end["state"] == "stopped":
        return
    s = {"watch": "", "lang": plan.get("lang", "en"), "note": ""}
    if end["state"] == "done":
        subprocess.run(["/usr/bin/open", end["file"]], check=False)
        fetch._tell(s, f"Your video {plan['title']} is ready, it's open on your screen.", f"الفيديو {plan['title']} جاهز، فتحته لك على الشاشة.")
    else:
        fetch._tell(s, f"The video didn't work: {end.get('why', '')[:120]}", "الفيديو ما ضبط معي. اسألني وأقولك وش صار.")


def step(folder: Path, words: str, part: float) -> None:
    if ask_stop():
        raise Stopped
    new = folder / "state.new"
    new.write_text(json.dumps({"state": "working", "doing": words, "part": round(part, 2), "t": time.time()}))
    os.replace(new, folder / "state.json")


def name_of(*what) -> str:
    return hashlib.sha1(json.dumps(what, ensure_ascii=False).encode()).hexdigest()[:12]


# ---- her voice ----------------------------------------------------------------------------------------------------
def speak(lines: list[tuple[str, str, Path]], stop=ask_stop, cmd: list[str] | None = None, voices: dict | None = None,
          ready=None) -> None:
    """(words, language, file) -> one sound file each, in the voice she has now. ready(sentence, of how many, sound): each one as soon as it is made."""
    import threading
    import soundfile as sf
    import mouth
    if not lines:
        return
    if voices is None:
        chosen = json.loads((mouth.HOME / "voices" / mouth.DEFAULT_VOICE / "voice.json").read_text())
        voices = {k: {"": v} for k, v in chosen.items()}
    p = subprocess.Popen(cmd or [str(mouth.HOME / "tts-venv/bin/python"), "-u", str(HERE / "mouth_server.py")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    done, got, fault = threading.Event(), {}, []
    parts: list[list[str]] = []
    for words, lang, _ in lines:
        cut = mouth.Splitter()
        parts.append([s for s in (mouth.speakable(x, lang) for x in [*cut.push(words), *cut.flush()]) if s])
    todo = {f"{i}.{k}" for i, ps in enumerate(parts) for k in range(len(ps))}

    def listen() -> None:
        for head, pcm in mouth.read_frames(p.stdout):
            if head.get("ev") == "pcm":
                got.setdefault(head["key"], []).append(pcm)
            elif head.get("ev") == "end":
                if head.get("why"):
                    fault.append(head["why"])
                if ready and not head.get("why") and got.get(head["key"]):
                    i, k = map(int, head["key"].split("."))
                    ready(k, len(parts[i]), np.concatenate(got[head["key"]]))
                todo.discard(head["key"])
                if not todo:
                    break
        done.set()
    threading.Thread(target=listen, daemon=True).start()
    try:
        mouth.send_frame(p.stdin, {"op": "init", "voices": voices, "first": lines[0][1]})
        for i, ps in enumerate(parts):
            for k, text in enumerate(ps):
                mouth.send_frame(p.stdin, {"op": "speak", "key": f"{i}.{k}", "text": text, "lang": lines[i][1], "seed": 1})
        end = time.monotonic() + 60 + 12 * len(todo)
        while not done.wait(0.1):
            if stop():
                raise Stopped
            if time.monotonic() > end:
                raise Trouble("my voice took too long")
    finally:
        p.kill()
        p.wait()
    if todo:
        raise Trouble("my voice stopped halfway" + (f" ({fault[0]})" if fault else ""))
    for i, (_, _, file) in enumerate(lines):
        bits = []
        for k in range(len(parts[i])):
            bits += [*got.get(f"{i}.{k}", []), np.zeros(int(0.28 * SR), np.float32)]
        if not bits or sum(len(b) for b in bits) < 0.3 * SR:
            raise Trouble("one line came out silent")
        sf.write(file, np.concatenate(bits[:-1]), SR)


# ---- words on the picture --------------------------------------------------------------------------------------------
def lettering(text: str, width: int, size: float, heavy: bool = False):
    """Words as a see-through picture, written by the Mac itself: Arabic joins and runs the right way, mixed lines too."""
    import AppKit as A
    from PIL import Image
    font = A.NSFont.systemFontOfSize_weight_(size, A.NSFontWeightBold if heavy else A.NSFontWeightSemibold)
    para = A.NSMutableParagraphStyle.alloc().init()
    para.setAlignment_(A.NSTextAlignmentCenter)
    para.setBaseWritingDirection_(A.NSWritingDirectionNatural)
    para.setLineSpacing_(size * 0.12)
    shade = A.NSShadow.alloc().init()
    shade.setShadowBlurRadius_(size * 0.35)
    shade.setShadowOffset_((0, -size * 0.04))
    shade.setShadowColor_(A.NSColor.colorWithWhite_alpha_(0, 0.75))
    s = A.NSAttributedString.alloc().initWithString_attributes_(text, {
        A.NSFontAttributeName: font, A.NSForegroundColorAttributeName: A.NSColor.whiteColor(), A.NSParagraphStyleAttributeName: para,
        A.NSShadowAttributeName: shade})
    how = A.NSStringDrawingUsesLineFragmentOrigin | A.NSStringDrawingUsesFontLeading
    edge = int(size * 0.6)
    box = s.boundingRectWithSize_options_((width, 10000), how)
    w, h = width + 2 * edge, int(box.size.height) + 2 * edge
    rep = A.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, w, h, 8, 4, True, False, A.NSDeviceRGBColorSpace, w * 4, 32)
    A.NSGraphicsContext.saveGraphicsState()
    try:
        A.NSGraphicsContext.setCurrentContext_(A.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
        s.drawWithRect_options_(((edge, edge), (width, box.size.height)), how)
    finally:
        A.NSGraphicsContext.restoreGraphicsState()
    return Image.frombytes("RGBa", (w, h), bytes(rep.bitmapData())[:w * h * 4]).convert("RGBA")


def phrases(text: str, lang: str, sound: np.ndarray, most: int = 6) -> list[tuple[float, float, str]]:
    """The spoken line in short pieces with the moment each is heard."""
    import re
    from mouth import word_times
    words = text.split()
    if not words:
        return []
    sec = len(sound) / SR
    try:
        at = list(word_times(text, lang, sec, sound))
    except Exception:
        at = []
    if len(at) != len(words):
        at = [sec * i / len(words) for i in range(len(words))]
    out, begin = [], 0
    for i, w in enumerate(words):
        n = i - begin + 1
        if i == len(words) - 1 or n >= most and len(words) - i > 2 or n >= 3 and re.search(r"[.,!?،؟:;…]$", w):
            out.append([at[begin], sec if i == len(words) - 1 else at[i + 1], " ".join(words[begin:i + 1])])
            begin = i + 1
    return [tuple(x) for x in out]


# ---- the moving picture -----------------------------------------------------------------------------------------------
class Shot:
    """One scene as a function of time."""

    def __init__(self, s: dict, art: Path | None, size: tuple[int, int], sec: float) -> None:
        from PIL import Image, ImageOps
        self.size, self.sec, self.motion, self.clip = size, sec, s["motion"], None
        w, h = size
        if art and art.suffix.lower() in CLIPS:
            self.clip = subprocess.Popen(["ffmpeg", "-v", "error", "-stream_loop", "-1", "-i", str(art), "-an", "-t", f"{sec + 1:.2f}", "-vf",
                                          f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            self.last = Image.new("RGB", size)
        elif art:
            if art.suffix.lower() == ".heic":
                jpg = art.with_suffix(".jpg") if art.parent.name == "art" else Path(os.environ.get("TMPDIR", "/tmp")) / f"{name_of(str(art))}.jpg"
                subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", str(art), "--out", str(jpg)], capture_output=True, check=True)
                art = jpg
            with Image.open(art) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                self.img = ImageOps.fit(im, (int(w * 1.16), int(h * 1.16)), Image.LANCZOS)
        else:
            self.img = Image.new("RGB", (int(w * 1.16), int(h * 1.16)), s.get("color", "#111111"))

    def at(self, t: float):
        from PIL import Image
        w, h = self.size
        if self.clip:
            raw = self.clip.stdout.read(w * h * 3)
            if len(raw) == w * h * 3:
                self.last = Image.frombytes("RGB", (w, h), raw)
            return self.last
        k = min(max(t / self.sec, 0), 1)
        k = k * k * (3 - 2 * k) * 0.5 + k * 0.5             # sets off and arrives softly, never stands still
        W, H = self.img.size
        zoom = {"in": 1.16 - 0.14 * k, "out": 1.02 + 0.14 * k}.get(self.motion, 1.06)       # how much of the picture is seen
        vw, vh = w * zoom, h * zoom
        x, y = (W - vw) / 2, (H - vh) / 2
        if self.motion in ("left", "right"):
            x = (W - vw) * (k if self.motion == "right" else 1 - k)
        elif self.motion == "up":
            y = (H - vh) * (1 - k)
        return self.img.transform((w, h), Image.AFFINE, (vw / w, 0, x, 0, vh / h, y), Image.BICUBIC)

    def close(self) -> None:
        if self.clip:
            self.clip.kill()
            self.clip.wait()


def shade(size: tuple[int, int]):
    """A soft dark foot for the captions and slightly darker edges."""
    from PIL import Image
    w, h = size
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(-1, 1, w)[None, :]
    foot = np.clip((y - 0.68) / 0.32, 0, 1) ** 1.6 * 0.5
    edge = np.clip((x ** 2 + (2 * y - 1) ** 2) - 0.9, 0, 1) * 0.28
    a = (np.clip(foot + edge, 0, 0.7) * 255).astype(np.uint8)
    return Image.fromarray(np.dstack([np.zeros((h, w, 3), np.uint8), a]), "RGBA")


def paste(frame, mark, y: int, seen: float) -> None:
    if seen <= 0:
        return
    if seen < 1:
        mark = mark.copy()
        mark.putalpha(mark.getchannel("A").point(lambda a: int(a * seen)))
    frame.paste(mark, ((frame.width - mark.width) // 2, int(y + 14 * (1 - seen))), mark)


# ---- sound -----------------------------------------------------------------------------------------------------------
def decode(file: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(file), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, stdin=subprocess.DEVNULL)
    if raw.returncode or not raw.stdout:
        raise Trouble(f"I can't read the sound of {file.name}")
    return np.frombuffer(raw.stdout, "<f4").reshape(-1, 2).copy()


def mix(total: float, voice: list[tuple[float, np.ndarray]], music: Path | None) -> np.ndarray:
    """Her voice in front; the music makes room while she speaks and comes back after."""
    n = int(total * SR)
    said, out = np.zeros(n, np.float32), np.zeros((n, 2), np.float32)
    for t, a in voice:
        i = int(t * SR)
        a = a[:n - i]
        said[i:i + len(a)] += a
    if music:
        m = decode(music)
        m = np.tile(m, (n // len(m) + 1, 1))[:n]
        level = float(np.sqrt(np.mean(m ** 2))) or 1.0
        step_ = SR // 100
        loud = np.array([np.abs(said[i:i + step_]).max() > 0.01 for i in range(0, n, step_)], float)
        gain, g = np.empty(len(loud)), 1.0
        ahead = np.convolve(loud, np.ones(61), "same") > 0                # 0.3 s before and after her words
        for i, talk in enumerate(ahead):
            goal = 0.22 if talk else 1.0
            g += (goal - g) * (0.09 if goal < g else 0.025)
            gain[i] = g
        curve = np.interp(np.arange(n), np.arange(len(gain)) * step_, gain)
        out += (m / level * 0.11 * curve[:, None]).astype(np.float32)
    out += said[:, None]
    a, b = int(min(0.6, total / 4) * SR), int(min(1.6, total / 3) * SR)
    out[:a] *= np.linspace(0, 1, a)[:, None]
    out[-b:] *= np.linspace(1, 0, b)[:, None] ** 1.5
    return out


# ---- the whole -------------------------------------------------------------------------------------------------------
def build(folder: Path) -> Path:
    import soundfile as sf
    import pictures
    from options import talking
    plan = check(json.loads((folder / "plan.json").read_text()))
    art, lang, size = folder / "art", plan["lang"], SIZE[plan["shape"]]
    art.mkdir(exist_ok=True)
    scenes = plan["scenes"]
    from mouth import voice_lang
    lines = []
    for s in scenes:
        if s.get("say"):
            speech = voice_lang(s["say"], lang)
            s["voice"] = art / f"{name_of('voice', speech, s['say'])}.wav"
            if not s["voice"].exists():
                lines.append((s["say"], speech, s["voice"]))
    if lines:
        step(folder, "speaking the words", 0.02)
        speak(lines)
    draw = [s for s in scenes if "show" in s and "file" not in s]
    for i, s in enumerate(draw):
        s["art"] = art / f"{name_of(plan['style'], s['show'], plan['shape'])}.png"
        if not s["art"].exists():
            step(folder, f"making picture {i + 1} of {len(draw)}", 0.1 + 0.6 * i / len(draw))
            about = f"{s['show']}. {plan['style']}".strip() + ", no text, no signature, no watermark"
            try:
                made = pictures.make(about, DRAWN[plan["shape"]], save_as=str(s["art"]), stop=ask_stop, talk=talking)
            except pictures.Trouble as e:
                if _stop[0]:
                    raise Stopped from None
                raise Trouble(str(e)) from None
            if made != s["art"]:
                os.replace(made, s["art"])
    t, voice, plans = 0.0, [], []
    for i, s in enumerate(scenes):
        a = sf.read(s["voice"], dtype="float32")[0] if s.get("voice") else None
        sec = max(float(s.get("seconds", 0)), len(a) / SR + LEAD + TAIL if a is not None else 0) or 3.5
        if a is not None:
            voice.append((t + LEAD, a))
        cues = [(t + LEAD + b, t + LEAD + e, w) for b, e, w in phrases(s["say"], lang, a)] if a is not None and plan["captions"] else []
        plans.append({"s": s, "from": t, "sec": sec, "cues": cues})
        t += sec
    total = t
    step(folder, "mixing the sound", 0.72)
    sound = folder / "sound.wav"
    sf.write(sound, mix(total, voice, Path(plan["music"]).expanduser() if plan["music"] else None), SR)
    out = folder / f"{folder.name}.mp4"
    render(folder, plans, size, total, sound, out)
    return out


def render(folder: Path, plans: list[dict], size: tuple[int, int], total: float, sound: Path, out: Path) -> None:
    from PIL import Image
    w, h = size
    small = min(w, h) / 1080
    part = out.with_suffix(".part.mp4")
    import soundfile as sf
    level = ["-af", "loudnorm=I=-15:TP=-1.5:LRA=11"] if np.abs(sf.read(sound, dtype="float32")[0]).max() > 1e-3 else []    # silence has no level
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-i", str(sound),
                            *level, "-c:v", "h264_videotoolbox", "-b:v", "9M", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart", str(part)],
                           stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    dark, marks, shots = shade(size), {}, {}
    try:
        frames = int(total * FPS)
        for f in range(frames):
            if f % 10 == 0 and ask_stop():
                raise Stopped
            if f % 45 == 0:
                step(folder, "putting it together", 0.75 + 0.25 * f / frames)
            t = f / FPS
            now = [i for i, p in enumerate(plans) if p["from"] <= t < p["from"] + p["sec"] + CROSS]
            frame = None
            for i in now:
                p = plans[i]
                if i not in shots:
                    s = p["s"]
                    src = Path(s["file"]) if "file" in s else s.get("art")
                    shots[i] = Shot(s, src, size, p["sec"] + CROSS)
                view = shots[i].at(t - p["from"])
                k = min(1.0, (t - p["from"]) / CROSS)
                frame = view if frame is None else Image.blend(frame, view, k * k * (3 - 2 * k))
            for i in [i for i in shots if i not in now]:
                shots.pop(i).close()
            frame = frame.copy()
            p = plans[now[-1]]
            if p["cues"] or p["s"].get("title"):
                frame.paste(dark, (0, 0), dark)
            if words := p["s"].get("title"):
                m = marks.get(words) or marks.setdefault(words, lettering(words, int(w * 0.84), 92 * small, True))
                in_, left = (t - p["from"] - 0.25) / 0.6, (p["from"] + p["sec"] - t) / 0.4
                paste(frame, m, (h - m.height) // 2 - int(h * 0.04), min(1, max(0, in_), max(0, left)))
            for b, e, words in p["cues"]:
                if b <= t < e:
                    m = marks.get((words,)) or marks.setdefault((words,), lettering(words, int(w * 0.8), 50 * small))
                    paste(frame, m, int(h * (0.9 if w >= h else 0.8)) - m.height, min(1, (t - b) / 0.12))
            if t < 0.5 or t > total - 0.8:
                frame = Image.blend(Image.new("RGB", size), frame, max(0.0, min(1, t / 0.5, (total - t) / 0.8)))
            try:
                enc.stdin.write(frame.tobytes())
            except BrokenPipeError:
                raise Trouble("the video could not be written: " + enc.stderr.read().decode()[-160:]) from None
        enc.stdin.close()
        why = enc.stderr.read().decode()
        if enc.wait(60):
            raise Trouble("the video could not be written: " + why[-160:])
        os.replace(part, out)
    finally:
        for s in shots.values():
            s.close()
        if enc.poll() is None:
            enc.kill()
            enc.wait()
        part.unlink(missing_ok=True)


def sheet(film: Path, to: Path, n: int = 6) -> Path:
    """A few moments of it side by side, so she can look at what she made."""
    sec = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(film)], capture_output=True, text=True).stdout or 1)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(film), "-vf", f"fps={n}/{sec:.3f},scale=426:-2,tile=3x{(n + 2) // 3}", "-frames:v", "1", str(to)],
                   check=True, stdin=subprocess.DEVNULL)
    return to


def main(folder: Path) -> int:
    signal.signal(signal.SIGTERM, lambda *_: _stop.__setitem__(0, True))
    end = {"state": "failed", "t": time.time()}
    try:
        out = build(folder)
        end = {"state": "done", "file": str(out)}
        return 0
    except Stopped:
        end = {"state": "stopped"}
        return 2
    except Trouble as e:
        end = {"state": "failed", "why": str(e)}
        return 1
    except Exception as e:
        import traceback
        traceback.print_exc()
        end = {"state": "failed", "why": f"{type(e).__name__}: {e}"[:200]}
        return 1
    finally:
        (folder / "state.new").write_text(json.dumps({**end, "t": time.time()}))
        os.replace(folder / "state.new", folder / "state.json")
        tell(folder, end)


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
