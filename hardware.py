"""What this Mac is and how it is doing this moment: chip, memory and how tight it is. Heat needs no check
of its own: a Mac that is slowed down answers late, and three late answers send the local mind to rest. The local mind asks before it loads and while it runs, so Orbit fits every Apple
Silicon Mac instead of only the one she was built on.  .venv/bin/python -I hardware.py shows it."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

GB = 1024 ** 3


def _sysctl(*names: str) -> list[str]:
    try:
        out = subprocess.run(["/usr/sbin/sysctl", "-n", *names], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return [""] * len(names)
    return (out.splitlines() + [""] * len(names))[:len(names)]


@dataclass(frozen=True)
class Mac:
    chip: str = ""            # "Apple M4 Pro"
    memory: float = 0.0       # GB, all of it
    fast: int = 0             # performance cores
    slow: int = 0             # efficiency cores

    @property
    def silicon(self) -> bool:
        return self.chip.startswith("Apple")

    @property
    def generation(self) -> int:
        """1 for M1 ... 0 when it is not known. A newer one than any we know simply has a higher number."""
        m = re.search(r"\bM(\d+)", self.chip)
        return int(m[1]) if m else 0

    @property
    def variant(self) -> str:
        m = re.search(r"\b(Pro|Max|Ultra)\b", self.chip)
        return m[1] if m else ""


def _int(s: str) -> int:
    return int(s) if s.strip().isdigit() else 0


def this() -> Mac:
    chip, mem, fast, slow = _sysctl("machdep.cpu.brand_string", "hw.memsize", "hw.perflevel0.logicalcpu", "hw.perflevel1.logicalcpu")
    return Mac(chip.strip(), round(_int(mem) / GB, 1), _int(fast), _int(slow))


def pressure() -> int:
    """macOS's own word for it: 1 fine, 2 getting tight, 4 critical. 1 when it can't be read."""
    return _int(_sysctl("kern.memorystatus_vm_pressure_level")[0]) or 1


if __name__ == "__main__":
    print(this(), "| pressure", pressure())
