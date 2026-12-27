"""What this Mac is and how it is doing this moment: chip, memory and how tight it is. Heat needs no check
of its own: a Mac that is slowed down answers late, and three late answers send the local mind to rest. The local mind asks before it loads and while it runs, so Orbit fits every Apple
Silicon Mac instead of only the one she was built on.  .venv/bin/python -I hardware.py shows it."""
from __future__ import annotations

import os
import re
import struct
import subprocess
from dataclasses import dataclass

GB = 1024 ** 3


def _own(name: str) -> str | None:
    """One value straight from the kernel: starting a program for it cost 3 ms, this 5 microseconds. None = ask the program."""
    import ctypes
    lib, size = ctypes.CDLL(None), ctypes.c_size_t(0)
    if lib.sysctlbyname(name.encode(), None, ctypes.byref(size), None, ctypes.c_size_t(0)) or not size.value:
        return None
    raw = ctypes.create_string_buffer(size.value)
    if lib.sysctlbyname(name.encode(), raw, ctypes.byref(size), None, ctypes.c_size_t(0)):
        return None
    if name == "vm.swapusage":                              # struct xsw_usage: total, available, used
        return "used = %.2fM" % (struct.unpack_from("QQQ", raw.raw)[2] / 1024 ** 2)
    if name.endswith("brand_string"):
        return raw.value.decode()
    return str(int.from_bytes(raw.raw[:size.value], "little")) if size.value in (4, 8) else None


def _sysctl(*names: str) -> list[str]:
    """What macOS answers to these names, "" for one it does not know. It leaves such a line out, so each answer is found by its name;
    and in a German or French setting it writes 1024,00M, so it is asked in plain English."""
    try:
        if None not in (got := [_own(n) for n in names]):
            return got
    except (AttributeError, OSError, ValueError, struct.error):
        pass
    try:
        out = subprocess.run(["/usr/sbin/sysctl", *names], capture_output=True, text=True, timeout=3, env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.SubprocessError):
        return [""] * len(names)
    said = {name: value for name, _, value in (line.partition(": ") for line in out.splitlines())}
    return [said.get(n, "") for n in names]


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


def macos() -> tuple[int, int]:
    """(27, 3). Asked of a program of macOS itself, because an older Python can be told an older number. (0, 0) when it is not known."""
    whole, _, rest = _sysctl("kern.osproductversion")[0].strip().partition(".")
    return _int(whole), _int(rest.partition(".")[0])


def pressure() -> int:
    """macOS's own word for it: 1 fine, 2 getting tight, 4 critical. 1 when it can't be read."""
    return _int(_sysctl("kern.memorystatus_vm_pressure_level")[0]) or 1


@dataclass(frozen=True)
class Memory:
    """How full this Mac is right now, in GB. free: what macOS itself calls free, in percent of all of it."""
    pressure: int = 1         # 1 fine, 2 getting tight, 4 critical
    free: int = 100
    packed: float = 0.0       # what macOS squeezes together to make room
    swap: float = 0.0         # what it had to put on the disk

    @property
    def tight(self) -> bool:
        return self.pressure >= 2


def _gb(text: str, name: str) -> float:
    m = re.search(name + r"\s*=\s*([\d.]+)([KMG])", text)
    return round(float(m[1]) * {"K": 1 / 1024 ** 2, "M": 1 / 1024, "G": 1.0}[m[2]], 2) if m else 0.0


def memory() -> Memory:
    level, free, packed, swap = _sysctl("kern.memorystatus_vm_pressure_level", "kern.memorystatus_level", "vm.compressor_bytes_used", "vm.swapusage")
    return Memory(_int(level) or 1, _int(free) if free.strip() else 100, round(_int(packed) / GB, 2), _gb(swap, "used"))


def of(pid: int) -> tuple[float, float, float] | None:
    """(MB now, MB at its highest, seconds of processor so far) of one of his processes, graphics memory included: ps leaves that out, and it is
    where the models live. None when it is gone or not ours to look at."""
    import ctypes
    raw = (ctypes.c_uint64 * 64)()
    try:
        if ctypes.CDLL(None).proc_pid_rusage(ctypes.c_int(pid), 4, ctypes.byref(raw)) != 0:
            return None
    except (AttributeError, OSError):
        return None
    v = raw[2:]                                         # the first 16 bytes are its id
    return v[7] / 1024 ** 2, v[28] / 1024 ** 2, (v[0] + v[1]) * _tick() / 1e9


def resident(pid: int) -> float:
    """MB of one process that lie in the real memory now, 0 when it can't be read. Pages it shares with others are in it, so two of these are never added
    up, and it is not what the process costs him: that is of()."""
    import ctypes
    raw = (ctypes.c_uint64 * 64)()
    try:
        return raw[8] / 1024 ** 2 if ctypes.CDLL(None).proc_pid_rusage(ctypes.c_int(pid), 4, ctypes.byref(raw)) == 0 else 0.0
    except (AttributeError, OSError):
        return 0.0


_host: list[int] = []


def _counts() -> tuple[float, ...]:
    """GB of the whole Mac: free, active, wired, cached (files macOS keeps and gives away at once, and what programs said may go). () when macOS doesn't say."""
    import ctypes
    raw, n = ctypes.create_string_buffer(256), ctypes.c_uint32(64)
    try:
        lib = ctypes.CDLL(None)
        _host or _host.append(lib.mach_host_self())             # once: every asking would keep a port
        if lib.host_statistics64(_host[0], 4, raw, ctypes.byref(n)) or n.value < 38:         # HOST_VM_INFO64, struct vm_statistics64
            return ()
        page = os.sysconf("SC_PAGE_SIZE")
        free, active, wired, purgeable, early, files = (struct.unpack_from("I", raw.raw, at)[0] * page / GB for at in (0, 4, 12, 88, 92, 136))
    except (AttributeError, OSError, ValueError, struct.error):
        return ()
    return free - early, active, wired, purgeable + files             # pages read ahead are counted as free and as files


def pages() -> dict[str, float]:
    """Two numbers of the whole Mac in GB, each for itself: active (touched lately, by anybody) and cached (the "Cached Files" of Activity Monitor). They
    overlap: a file in use is in both. {} when macOS doesn't say. 12 microseconds."""
    c = _counts()
    return {"active": round(c[1], 2), "cached": round(c[3], 2)} if c else {}


def fits(gb: float) -> bool | None:
    """Would this much more fit without the Mac getting tight? None when macOS doesn't say.
    What macOS calls free (Memory.free) is no answer: it counts every page that is neither wired nor squeezed, those of running programs too. 65 % on a Mac
    where 9 % were empty, so "less than 3.6 GB free" was never true on a Mac with 16. What is really empty is taken first; for the rest macOS squeezes other
    programs to about half, and it calls the Mac tight when half of what isn't wired is squeezed. The numbers of a model can't be squeezed at all."""
    c, has = _counts(), this().memory
    if not c or not has:
        return None
    short = gb - c[0] - c[3]
    return short <= 0 or has * memory().free / 100 - 1.1 * short > (has - c[2]) / 2 + has / 20             # a little before that


_ticks: list[float] = []


def _tick() -> float:
    """Nanoseconds in one tick of the processor's clock."""
    if not _ticks:
        import ctypes
        base = (ctypes.c_uint32 * 2)()
        ctypes.CDLL(None).mach_timebase_info(ctypes.byref(base))
        _ticks.append(base[0] / (base[1] or 1) if base[0] else 1.0)
    return _ticks[0]


if __name__ == "__main__":
    print(this(), "|", memory())
