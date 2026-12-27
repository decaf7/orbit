"""Pictures made on this Mac from a description (FLUX.2 klein), in a program of their own: nothing is loaded until one is asked for."""
from __future__ import annotations

import os
import re
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "art"
MODEL = "klein-4b-8bit"
RUN = str(Path(__file__).resolve().parent / "picture_run.py")
SHAPES = {"wide": (1024, 768), "tall": (768, 1024), "square": (896, 896), "film": (1280, 720), "reel": (720, 1280), "sitting": (576, 704), "lying": (704, 576)}      # the last two: what artist.py paints from
LIMIT = 240.0
HOLD = 60.0         # at most this long in all does a picture wait for people talking (a TV never ends)
FREE = 35           # percent of memory that must be free: her voice and his apps come first
_one = threading.Lock()


class Trouble(Exception):
    pass


def ready() -> bool:
    return (HOME / "venv/bin/mflux-generate-flux2").exists() and (HOME / MODEL).is_dir()


def free_memory() -> int:
    try:
        said = subprocess.run(["/usr/bin/memory_pressure", "-Q"], capture_output=True, text=True, timeout=5).stdout
        return int(re.search(r"(\d+)%", said)[1])
    except (OSError, subprocess.SubprocessError, TypeError, ValueError):
        return 100


def where(save_as: str, about: str) -> Path:
    if save_as.strip():
        out = Path(save_as).expanduser()
        out = out if out.is_absolute() else Path.home() / "Pictures" / "Orbit" / out
        out = out.with_suffix(".png")
    else:
        words = "-".join(re.findall(r"\w+", about)[:5]) or "picture"
        out = Path.home() / "Pictures" / "Orbit" / f"{words[:60]}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    base, n = out, 2
    while out.exists():                     # never over a picture that is already there
        out, n = base.with_name(f"{base.stem} {n}.png"), n + 1
    return out


def command(about: str, size: tuple[int, int], change: Path | None, seed: int, out: Path) -> list[str]:
    tool = "mflux-generate-flux2-edit" if change else "mflux-generate-flux2"
    cmd = [str(HOME / "venv/bin/python"), RUN, str(HOME / "venv/bin" / tool), "--model", str(HOME / MODEL), "--base-model", "flux2-klein-4b", "--steps", "4", "--low-ram",
           "--seed", str(seed), "--width", str(size[0]), "--height", str(size[1]), "--no-metadata", "--prompt", about, "--output", str(out)]
    return [*cmd, "--image-paths", str(change)] if change else cmd


def _tell(p: subprocess.Popen, sig: int) -> None:
    try:
        os.killpg(p.pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _end(p: subprocess.Popen) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        _tell(p, sig)
        try:
            p.wait(1.0)
            return
        except subprocess.TimeoutExpired:
            continue


def make(about: str, shape: str = "wide", change: str = "", save_as: str = "", stop: Callable[[], bool] = lambda: False,
         talk: Callable[[], bool] = lambda: False) -> Path:
    """Make one picture, or change an existing one, and return its file. stop is asked ten times a second, and so is
    talk: while somebody talks the work is held, so she hears and answers as fast as ever."""
    if not about.strip():
        raise Trouble("say what the picture should show")
    if shape not in SHAPES:
        raise Trouble(f"shape is one of {', '.join(SHAPES)}")
    if not ready():
        raise Trouble("the picture maker is not installed on this Mac")
    old = Path(change).expanduser() if change else None
    if old and not old.is_file():
        raise Trouble(f"there is no picture at {change}")
    if not _one.acquire(blocking=False):
        raise Trouble("another picture is being made right now; one at a time")
    try:
        if (free := free_memory()) < FREE:
            raise Trouble(f"the Mac is short of memory ({free}% free). Close something big first")
        out = where(save_as, about)
        with tempfile.TemporaryDirectory(prefix="orbit-picture-") as d, open(Path(d) / "log", "w+") as log:
            made, wait = Path(d) / "made.png", Path(d) / "wait"
            p = subprocess.Popen(["/usr/bin/nice", "-n", "10", *command(about, SHAPES[shape], old, int(time.time()) % 1_000_000, made)],
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, cwd=d,
                                 env={**os.environ, "HF_HUB_OFFLINE": "1", "ORBIT_HOLD": str(wait), "PYTHONNOUSERSITE": "1"})
            t0, held, on = time.monotonic(), 0.0, False
            try:
                while p.poll() is None:
                    if stop():
                        raise Trouble("stopped, no picture was made")
                    if time.monotonic() - t0 - held > LIMIT:
                        raise Trouble("it took too long, so I ended it")
                    if on != (hold := held < HOLD and talk()):
                        wait.touch() if hold else wait.unlink(missing_ok=True)
                        on = hold
                    time.sleep(0.1)
                    held += 0.1 if on else 0.0
            finally:
                if p.poll() is None:
                    _end(p)
            if p.returncode or not made.is_file():
                log.seek(0)
                last = [x for x in log.read().splitlines() if x.strip()][-1:]
                raise Trouble("it did not work: " + (last[0][:200] if last else f"ended with {p.returncode}"))
            os.replace(made, out) if made.stat().st_dev == out.parent.stat().st_dev else out.write_bytes(made.read_bytes())
        return out
    finally:
        _one.release()
