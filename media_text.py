"""Turns a video or a recording into text on this Mac: the subtitles its maker wrote when there are some, else by listening.

Nothing is sent anywhere. Listening uses the same model as her second hearing, in a process of its own that ends with the task.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EARS = Path.home() / ".orbit" / "ears-venv" / "bin" / "python"
SR = 16000
CHUNK = 24.0            # seconds the model hears at once
NODE = shutil.which("node") or next((p for p in ("/opt/homebrew/bin/node", "/usr/local/bin/node") if Path(p).exists()), "")
LONGEST = 4 * 3600.0


class Trouble(Exception):
    """Something Dev should hear in plain words."""


def _run(cmd: list[str], stop, limit: float) -> tuple[int, str, str]:
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    end = time.monotonic() + limit
    while True:
        try:
            out, err = p.communicate(timeout=0.25)
            return p.returncode, out, err
        except subprocess.TimeoutExpired:
            if stop() or time.monotonic() > end:
                p.kill()
                p.communicate()
                raise Trouble("Stopped." if stop() else "That took too long, so I stopped it.")


# ---- getting it -------------------------------------------------------------------------------------------
def _ytdlp(*args: str) -> list[str]:
    return [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist", "--no-warnings", *(["--js-runtimes", f"node:{NODE}"] if NODE else []), *args]


def about(url: str, stop) -> dict:
    code, out, err = _run(_ytdlp("--dump-json", "--skip-download", "--", url), stop, 60)
    if code:
        why = (err.strip().splitlines() or ["no answer"])[-1]
        raise Trouble(f"The site didn't give me that video: {why[:200]}")
    return json.loads(out.splitlines()[0])


def subtitles(info: dict, url: str, into: Path, stop) -> tuple[str, str] | None:
    """(text, language) from subtitles made by a person, in the video's own language first."""
    have = [k for k in (info.get("subtitles") or {}) if k != "live_chat"]
    own = str(info.get("language") or "")[:2]
    best = sorted(have, key=lambda k: (k[:2] != own, k[:2] not in ("ar", "en"), k))
    if not best:
        return None
    code, _, _ = _run(_ytdlp("--skip-download", "--write-subs", "--sub-langs", best[0], "--sub-format", "vtt/srt/best",
                             "-o", str(into / "subs"), "--", url), stop, 60)
    f = next(iter(sorted(into.glob("subs.*"))), None)
    text = plain(f.read_text(errors="replace")) if code == 0 and f else ""
    return (text, best[0]) if len(text) > 20 else None


def plain(subs: str) -> str:
    """Subtitle file -> sentences with a time mark about once a minute."""
    out, last, mark = [], "", -60.0
    for block in re.split(r"\n\s*\n", subs.replace("\r", "")):
        m = re.search(r"(?:(\d+):)?(\d\d):(\d\d)[.,]\d+\s*-->", block)
        if not m:
            continue
        t = int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
        for line in block[m.end():].split("\n")[1:]:
            line = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", line).replace("&nbsp;", " ").replace("&amp;", "&").strip()
            if line and line != last:
                if t - mark >= 60:
                    out.append(f"\n[{clock(t)}]")
                    mark = t
                out.append(line)
                last = line
    return re.sub(r" ?\n ?", "\n", " ".join(out)).strip()


def clock(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


# ---- listening --------------------------------------------------------------------------------------------
def sound(path: str, stop) -> np.ndarray:
    with tempfile.TemporaryDirectory(prefix="orbit-sound-") as box:           # up to a gigabyte: it goes away also when he says stop
        raw = Path(box) / "a.raw"
        code, _, err = _run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", str(raw)], stop, 600)
        if code or not raw.exists():
            raise Trouble("There is no sound in that file I can read." if "does not contain" in err or "matches no streams" in err
                          else f"I couldn't open that file: {(err.strip().splitlines() or ['unknown'])[-1][:160]}")
        if raw.stat().st_size > LONGEST * SR * 4:                             # before it is all in memory
            raise Trouble("That's longer than four hours. Give me a part of it.")
        return np.fromfile(raw, np.float32)


def pieces(x: np.ndarray) -> list[tuple[int, int]]:
    """Cut at the quietest moment before every 24 seconds, so no word is cut in half."""
    out, i, n = [], 0, int(CHUNK * SR)
    step = SR // 20
    while len(x) - i > n:
        a = i + int(n * 0.6)
        part = x[a:i + n][: (i + n - a) // step * step].reshape(-1, step)
        cut = a + int(np.argmin((part ** 2).mean(1))) * step + step // 2
        out.append((i, cut))
        i = cut
    if len(x) - i > SR // 4:
        out.append((i, len(x)))
    return out


def listen(x: np.ndarray, lang: str, stop, server: list[str] | None = None) -> str:
    p = subprocess.Popen(server or [str(EARS), "-u", str(HERE / "listener_server.py")], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        first = json.loads(p.stdout.readline() or b'{"ev": "error"}')
        if first.get("ev") != "ready":
            raise Trouble("My listening model didn't start.")
        out, mark = [], -60.0
        for k, (a, b) in enumerate(pieces(x)):
            if stop():
                raise Trouble("Stopped.")
            part = x[a:b].astype(np.float32)
            loud = float(np.sqrt((part ** 2).mean()))
            if loud < 2e-4:
                continue
            part = np.clip(part * min(0.05 / loud, 20.0), -1, 1).astype(np.float32)     # quiet recordings are heard as well
            p.stdin.write((json.dumps({"id": k + 1, "n": len(part), "prefer": lang}) + "\n").encode() + part.tobytes())
            p.stdin.flush()
            text = str(json.loads(p.stdout.readline() or b"{}").get("text") or "").strip()
            if text:
                if a / SR - mark >= 60:
                    out.append(f"\n[{clock(a / SR)}]")
                    mark = a / SR
                out.append(text)
        return re.sub(r" ?\n ?", "\n", " ".join(out)).strip()
    finally:
        p.kill()
        p.wait()


# ---- seeing -----------------------------------------------------------------------------------------------
def frames(path: str, seconds: float, n: int, stop) -> list[tuple[float, bytes]]:
    """n small pictures spread over the video."""
    out = []
    for i in range(n):
        t = seconds * (i + 0.5) / n
        p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=640:-2",
                            "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "6", "-"], capture_output=True, timeout=30)
        if p.stdout:
            out.append((t, p.stdout))
        if stop():
            break
    return out


def video(source: str, save_as: str = "", lang: str = "en", look: int = 0, stop=lambda: False) -> tuple[str, Path, list]:
    """(what happened, the text file, pictures)."""
    web = bool(re.match(r"https?://", source))
    path = None if web else Path(source).expanduser()
    if path is not None and not path.is_file():
        raise Trouble(f"There is no file {source}.")
    with tempfile.TemporaryDirectory(prefix="orbit-video-") as d:
        tmp, how, pics = Path(d), "listening", []
        if web:
            info = about(source, stop)
            title, secs = str(info.get("title") or "video"), float(info.get("duration") or 0)
            if info.get("is_live"):
                raise Trouble("That is live now. I can write it down when it's over.")
            got = subtitles(info, source, tmp, stop)
            if got:
                text, how = got[0], f"its own subtitles ({got[1]})"
            if not got or look:
                kind = "b[height<=480]/bv*[height<=480]+ba/b/bv*+ba" if look else "ba[abr<=80]/ba/b"
                code, _, err = _run(_ytdlp("-f", kind, "-o", str(tmp / "media.%(ext)s"), "--", source), stop, 900)
                path = next(iter(tmp.glob("media.*")), None)
                if code or path is None:
                    raise Trouble(f"I couldn't get the video: {(err.strip().splitlines() or ['no answer'])[-1][:200]}")
        else:
            title, secs, got = path.stem, 0.0, None
        if not got:
            x = sound(str(path), stop)
            secs = secs or len(x) / SR
            text = listen(x, lang, stop)
        if look and path:
            pics = frames(str(path), secs, max(1, min(int(look), 8)), stop)
    if not text:
        raise Trouble("I heard no words in it.")
    out = Path(save_as).expanduser() if save_as else Path.home() / "Documents" / f"{re.sub(r'[/:]+', '-', title)[:80].strip()}.txt"
    out = out if out.suffix else out.with_suffix(".txt")
    n, base = 2, out
    while out.exists():                                # his files are never written over
        out, n = base.with_stem(f"{base.stem} {n}"), n + 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"{title}\n{source}\n\n{text}\n")
    return f"“{title}”, {clock(secs)} long, written down from {how}: {len(text.split())} words.", out, pics
