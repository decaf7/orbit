"""What Orbit.app starts."""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    from background import no_icon
    no_icon()
    runpy.run_path(str(HERE / "app.py"), run_name="__main__")
