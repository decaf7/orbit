"""What Orbit.app starts."""
import os
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def older_app() -> None:
    """An Orbit.app from before says only "1" where a newer one says which app it is, and writes the log into another folder. It stays as it is, because macOS
    ties its permissions to exactly that file: so the rest is put right here."""
    if os.environ.get("ORBIT_APP") != "1":
        return
    os.environ["ORBIT_APP"] = "/Applications/Orbit.app"
    home = Path.home() / ".orbit"
    home.mkdir(mode=0o700, exist_ok=True)
    try:
        log = os.open(home / "agent.log", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except OSError:
        return                      # then into the old one
    os.dup2(log, 1)
    os.dup2(log, 2)
    os.close(log)


if __name__ == "__main__":
    older_app()
    sys.path.insert(0, str(HERE))
    from background import no_icon
    no_icon()
    runpy.run_path(str(HERE / "app.py"), run_name="__main__")
