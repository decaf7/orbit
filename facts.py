"""What really happens while Orbit is used, in numbers: first word, tasks, mistakes, GPU and memory of her own parts. Never a word that was said.
Read it: .venv/bin/python -I facts.py [days]"""
from __future__ import annotations

import collections
import json
import os
import re
import statistics as st
import subprocess
import sys
import threading
import time
from pathlib import Path

import hardware
import health

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
KEEP, EVERY, JUMP = 20000, 10.0, 40.0            # lines; seconds between two looks; % of the GPU that counts as a jump
PARTS = {"voice": "voice", "second listener": "listener", "local mind": "local", "picture": "picture", "hands": "hands", "mind": "claude", "app": "app"}


_io = None


def _gpu_direct() -> dict[int, float]:
    """The same numbers as ioreg prints, asked from the GPU driver itself: only two values of each user instead of the whole tree as text."""
    global _io
    import ctypes as c
    import objc
    if _io is None:
        io, cf = c.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit"), c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        io.IOServiceMatching.restype = c.c_void_p
        io.IOServiceGetMatchingServices.argtypes = [c.c_uint32, c.c_void_p, c.POINTER(c.c_uint32)]
        io.IORegistryEntryGetChildIterator.argtypes = [c.c_uint32, c.c_char_p, c.POINTER(c.c_uint32)]
        io.IORegistryEntryCreateCFProperty.restype = c.c_void_p
        io.IORegistryEntryCreateCFProperty.argtypes = [c.c_uint32, c.c_void_p, c.c_void_p, c.c_uint32]
        cf.CFStringCreateWithCString.restype = c.c_void_p
        cf.CFStringCreateWithCString.argtypes = [c.c_void_p, c.c_char_p, c.c_uint32]
        cf.CFRelease.argtypes = [c.c_void_p]
        _io = io, cf, *(cf.CFStringCreateWithCString(None, k, 0x08000100) for k in (b"IOUserClientCreator", b"AppUsage"))
    io, cf, creator, usage = _io

    def value(e, key):
        if not (ref := io.IORegistryEntryCreateCFProperty(e, key, None, 0)):
            return None
        try:
            v = objc.objc_object(c_void_p=ref)
            return str(v) if key is creator else sum(int(x.get("accumulatedGPUTime") or 0) for x in v)
        finally:
            cf.CFRelease(ref)
    t: dict[int, float] = collections.Counter()
    its, gpus = c.c_uint32(), c.c_uint32()
    if io.IOServiceGetMatchingServices(0, io.IOServiceMatching(b"IOAccelerator"), c.byref(gpus)):
        raise OSError("no GPU")
    while g := io.IOIteratorNext(gpus):
        if not io.IORegistryEntryGetChildIterator(g, b"IOService", c.byref(its)):
            while e := io.IOIteratorNext(its):
                if (m := re.match(r"pid (\d+),", value(e, creator) or "")):
                    t[int(m[1])] += (value(e, usage) or 0) / 1e9
                io.IOObjectRelease(e)
            io.IOObjectRelease(its)
        io.IOObjectRelease(g)
    io.IOObjectRelease(gpus)
    return t


def gpu() -> dict[int, float]:
    """GPU seconds every process has used so far."""
    try:
        import objc
        with objc.autorelease_pool():           # this thread has no run loop: without a pool every look would leave 25 KB behind
            if got := _gpu_direct():
                return got
    except Exception:  # noqa: BLE001 - then the slow way
        pass
    out = subprocess.run(["/usr/sbin/ioreg", "-r", "-c", "IOAccelerator", "-l"], capture_output=True, text=True, timeout=5).stdout
    t: dict[int, float] = collections.Counter()
    for part in out.split("+-o "):
        if m := re.search(r'"IOUserClientCreator" = "pid (\d+),', part):
            t[int(m[1])] += sum(map(int, re.findall(r'"accumulatedGPUTime"=(\d+)', part))) / 1e9
    return t


def _procs(root: int) -> dict[int, tuple[int, float, str]]:
    """pid -> (parent, MB, command line) of root and all below it, from the kernel. Empty when it can't be read."""
    import ctypes as c
    lib = c.CDLL(None)
    pids = (c.c_int * 8192)()
    n = lib.proc_listallpids(pids, c.sizeof(pids))
    up, info = {}, (c.c_uint32 * 16)()
    for pid in pids[:n]:
        if lib.proc_pidinfo(pid, 13, c.c_uint64(0), info, 64) == 64:       # PROC_PIDT_SHORTBSDINFO
            up[pid] = info[1]
    mine, grew = {root}, True
    while grew:
        more = {p for p, q in up.items() if q in mine} - mine
        mine |= more
        grew = bool(more)
    out = {}
    for pid in mine:
        size, raw = c.c_size_t(1 << 20), c.create_string_buffer(1 << 20)
        if lib.sysctl((c.c_int * 3)(1, 49, pid), 3, raw, c.byref(size), None, c.c_size_t(0)):       # KERN_PROCARGS2
            continue
        b = raw.raw[4:size.value]
        path, _, rest = b.partition(b"\0")
        args = rest.lstrip(b"\0").split(b"\0")[:int.from_bytes(raw.raw[:4], "little")]              # the arguments only, never what is in its environment
        use = (c.c_uint64 * 64)()
        lib.proc_pid_rusage(pid, 4, c.byref(use))                       # [9] is phys_footprint, the number Activity Monitor shows; [8] would be resident memory
        out[pid] = up.get(pid, 0), use[9] / 1024 ** 2, b" ".join(args).decode(errors="ignore")
    return out


def family(root: int) -> dict[int, tuple[str, float]]:
    """Orbit and everything she started: pid -> (which part, memory in MB)."""
    try:
        rows = _procs(root)
    except (AttributeError, OSError, ValueError):
        rows = {}
    for line in () if root in rows else subprocess.run(["ps", "-Axo", "pid=,ppid=,rss=,command="], capture_output=True, text=True, timeout=5).stdout.splitlines():
        p = line.split(None, 3)
        if len(p) == 4:
            rows[int(p[0])] = int(p[1]), int(p[2]) / 1024, p[3]
    mine, grew = {root}, True
    while grew:
        more = {p for p, r in rows.items() if r[0] in mine} - mine
        mine |= more
        grew = bool(more)
    parts = (("mouth_server", "voice"), ("listener_server", "second listener"), ("local_server", "local mind"), ("overlay", "picture"), ("mac_mcp", "hands"), ("claude", "mind"))
    return {p: ("app" if p == root else next((n for k, n in parts if k in rows[p][2]), "other"), rows[p][1]) for p in mine if p in rows}


def room(root: int, cpu: dict[int, float], secs: float) -> dict[str, float]:
    """The memory of each of her parts (graphics memory included), her processor use since the last look, and how full the Mac is. cpu is updated.
    res: the largest resident size of one of her processes and whose it is; processes share pages, so these are never added up. An engine is one
    process with a number of its own (voice_res): far below its memory, macOS has squeezed it, and it needs a moment before it speaks or hears again."""
    out: dict[str, float] = collections.Counter()
    engines: dict[str, int] = {}
    used, most = 0.0, (0.0, "")
    for pid, (part, _) in family(root).items():
        if got := hardware.of(pid):
            name = PARTS.get(part, "other")
            out[name] += got[0]
            out["mb"] += got[0]
            most = max(most, (lies := hardware.resident(pid), name))
            if name in ("voice", "listener", "local"):
                engines[f"{name}_res"] = max(round(lies), engines.get(f"{name}_res", 0))
            used += max(0.0, got[2] - cpu.get(pid, got[2]))
            cpu[pid] = got[2]
    m = hardware.memory()
    return {**{k: round(v) for k, v in out.items()}, "cpu": round(100 * used / max(secs, 0.1), 1), "pressure": m.pressure, "free": m.free, "packed": m.packed, "swap": m.swap, **hardware.pages(), "res": round(most[0]), "res_of": most[1], **engines}


class Facts:
    def __init__(self, folder: Path = HOME, log=print, now=time.time) -> None:
        self.file, self.log, self.now, self.lock, self.stop = Path(folder) / "facts.jsonl", log, now, threading.Lock(), threading.Event()

    def note(self, kind: str, **numbers) -> None:
        """Numbers and short fixed names only."""
        row = {"t": round(self.now(), 1), "kind": kind} | {k: round(v, 2) if isinstance(v, float) else v for k, v in numbers.items()
                                                          if isinstance(v, (int, float)) or isinstance(v, str) and len(v) <= 24}
        try:
            with self.lock:
                fd = os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a") as f:
                    f.write(json.dumps(row) + "\n")
                if self.file.stat().st_size > KEEP * 120:
                    tmp = self.file.with_suffix(".tmp")
                    tmp.write_text("\n".join(self.file.read_text().splitlines()[-KEEP // 2:]) + "\n")
                    os.chmod(tmp, 0o600)
                    os.replace(tmp, self.file)
        except OSError as e:
            self.log(f"✗ facts: {e}")

    def watch(self, busy=lambda: "") -> None:
        """In its own thread, every ten seconds, or every minute on a strained Mac: a line for each jump, and one at every 30th look."""
        def run() -> None:
            before, last, shares, n = None, 0.0, [], 0
            cpu, looked, was, most = {}, time.monotonic(), 1, 0.0
            while not self.stop.wait(EVERY * (6 if health.strained() else 1)):
                try:
                    now, t = gpu(), time.monotonic()
                    if n % 3 == 0:                      # every third look: her memory; written down at every 30th, at a new peak, and when the memory pressure changes
                        r = room(os.getpid(), cpu, t - looked)
                        looked = t
                        if n % 30 == 0 or r["pressure"] != was or r.get("mb", 0) > most * 1.15:
                            self.note("room", doing=busy(), **r)
                        was, most = r["pressure"], max(most, r.get("mb", 0))
                    if before is not None:
                        used = {p: 100 * (v - before.get(p, v)) / (t - last) for p, v in now.items() if v > before.get(p, v)}
                        all_ = sum(used.values())
                        shares.append(all_)
                        n += 1
                        if all_ >= JUMP or n % 30 == 0:
                            mine = family(os.getpid())
                            by = collections.Counter()
                            for p, v in used.items():
                                by[mine[p][0] if p in mine else "not hers"] += v
                            top = by.most_common(1)[0] if by else ("", 0.0)
                            hers = sum(v for k, v in by.items() if k != "not hers")
                            self.note("jump" if all_ >= JUMP else "load", gpu=all_ if all_ >= JUMP else st.mean(shares), hers=hers, top=top[0], top_gpu=top[1],
                                      mb=sum(m for _, m in mine.values()), doing=busy())
                            if n % 30 == 0:
                                shares.clear()
                    before, last = now, t
                except Exception as e:  # noqa: BLE001 - a missing number must never cost him anything
                    self.log(f"✗ facts: {type(e).__name__}: {e}")
                    before = None
        threading.Thread(target=run, daemon=True, name="facts").start()

    def close(self) -> None:
        self.stop.set()


def days(folder: Path = HOME, last: int = 7) -> list[str]:
    by: dict[str, list[dict]] = {}
    for line in (Path(folder) / "facts.jsonl").read_text().splitlines():
        try:
            r = json.loads(line)
            by.setdefault(time.strftime("%Y-%m-%d", time.localtime(r["t"])), []).append(r)
        except (ValueError, KeyError):
            continue
    out = []
    for day, rows in sorted(by.items())[-last:]:
        of = lambda k: [r for r in rows if r["kind"] == k]                                       # noqa: E731
        w, t, load, jump = sorted(r["s"] for r in of("word")), of("task"), of("load"), of("jump")
        who = collections.Counter(r["by"] for r in of("who"))
        slips = collections.Counter(r["what"] for r in of("slip"))
        parts = [f"{len(w)} answers aloud, first word {st.median(w):.1f}s (slowest {w[-1]:.1f}s)" if w else "no answers aloud",
                 f"{len(t)} tasks, {sum(r['ok'] for r in t)} finished, middle {st.median(r['s'] for r in t):.0f}s" if t else "no tasks",
                 "mistakes: " + (", ".join(f"{k} {n}" for k, n in slips.items()) or "none")]
        if who:
            parts.insert(2, f"answered by rules {who['rules']}, on this Mac {who['local']} ({who['local wrong']} wrong for him), Claude {who['claude']}")
        if load or jump:
            parts.append(f"GPU {st.mean(r['gpu'] for r in load or jump):.0f}% on average, jumps {len(jump)}, of them hers {sum(r['hers'] > r['gpu'] / 2 for r in jump)}, "
                         f"memory {max(r['mb'] for r in load + jump) / 1024:.1f} GB at most")
        out.append(f"{day}  " + " | ".join(parts))
    return out


if __name__ == "__main__":
    print(*(days(last=int((sys.argv[1:] or ["7"])[0])) if (HOME / "facts.jsonl").exists() else ["Nothing yet: it begins when Orbit is open."]), sep="\n")
