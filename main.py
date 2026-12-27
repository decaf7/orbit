"""What Orbit.app starts."""
import os
import runpy
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRYING = HERE / ".orbit-trying"         # a new version that has not answered yet, see "the code before" in update.py. How many starts came to no good end is in it


def older_app() -> None:
    """An Orbit.app from before says only "1" where a newer one says which app it is, and writes the log into another folder. It stays as it is, because macOS
    ties its permissions to exactly that file: so the rest is put right here."""
    if os.environ.get("ORBIT_APP") != "1":
        return
    os.environ["ORBIT_APP"] = "/Applications/Orbit.app"
    here = Path(__file__).resolve().parent
    path = os.environ.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin").split(":")
    os.environ["PATH"] = ":".join(dict.fromkeys([str(Path.home() / ".local/bin"), *path, str(here / ".venv/bin")]))       # Claude Code's own place, and last Orbit's own ffmpeg
    home = Path.home() / ".orbit"
    home.mkdir(mode=0o700, exist_ok=True)
    try:
        log = os.open(home / "agent.log", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except OSError:
        return                      # then into the old one
    os.dup2(log, 1)
    os.dup2(log, 2)
    os.close(log)


def start() -> None:
    from background import no_icon
    no_icon()
    runpy.run_path(str(HERE / "app.py"), run_name="__main__")


def first_starts() -> None:
    """Does it not start, or did it fall or hang two times before it ever answered? Then the version before comes back by itself."""
    import update
    n = int("0" + "".join(c for c in TRYING.read_text() if c.isdigit()))
    if n >= 2:
        update.instead()
    TRYING.write_text(str(n + 1))           # app.py takes it back when it is closed in the normal way
    try:
        start()
    except SystemExit as e:
        if e.code:
            traceback.print_exc()
            update.instead()
        elif TRYING.exists():
            TRYING.write_text(str(n))
        raise
    except Exception:
        traceback.print_exc()
        update.instead()
        raise


if __name__ == "__main__":
    older_app()
    sys.path.insert(0, str(HERE))
    first_starts() if TRYING.exists() else start()
