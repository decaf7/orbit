"""How the Mac itself is doing: hot, out of memory, low on battery or on space. One short note with a way out, then silence for hours."""
from __future__ import annotations

import subprocess
import time

AGAIN = 6 * 3600.0
LOW_BATTERY, LOW_GB, HEAVY = 12, 10, 150        # percent, gigabytes, percent of one core


def strained() -> bool:
    """The Mac is hot, or he has switched Low Power Mode on: work that nobody waits for can wait. Her voice, her hearing and what he asks for never do.
    Costs about a microsecond."""
    try:
        from Foundation import NSProcessInfo
        p = NSProcessInfo.processInfo()
        return bool(p.isLowPowerModeEnabled()) or int(p.thermalState()) >= 2
    except Exception:  # noqa: BLE001 - not known is no reason to stop anything
        return False


def heaviest() -> tuple[str, float]:
    """The app that takes the most of the processor right now."""
    try:
        out = subprocess.run(["ps", "-Aceo", "pcpu,comm", "-r"], capture_output=True, text=True, timeout=5).stdout.splitlines()
        load, name = out[1].strip().split(None, 1)
        return name, float(load.replace(",", "."))
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return "", 0.0


def look() -> dict:
    """What macOS itself says. None = it doesn't say."""
    import shutil
    from Foundation import NSProcessInfo
    from watch import battery
    b = battery()
    import hardware
    said = hardware._sysctl("kern.memorystatus_vm_pressure_level")[0]
    tight = int(said) if said.isdigit() else None
    heat = int(NSProcessInfo.processInfo().thermalState())       # 0 fine, 1 warm, 2 hot, 3 critical
    return {"battery": b and b[0], "plugged": b and b[1], "free_gb": shutil.disk_usage("/System/Volumes/Data").free / 1e9,
            "heat": heat, "memory": tight, "heavy": heaviest() if heat >= 2 or (tight or 0) >= 4 else ("", 0.0)}


def trouble(f: dict) -> list[tuple[str, dict]]:
    """(what, note in both languages), the most urgent first."""
    out = []
    name, load = f.get("heavy") or ("", 0.0)
    en, ar = (f" {name} is working hard. Want me to quit it?", f" {name} شغال بقوة. أسكره؟") if name and load >= HEAVY else ("", "")
    if f.get("battery") is not None and f["battery"] <= LOW_BATTERY and not f.get("plugged"):
        out.append(("battery", {"en": f"Battery at {f['battery']}%. Plug it in soon.", "ar": f"البطارية {f['battery']}%. اشحنه قريب."}))
    if (f.get("heat") or 0) >= 2:
        out.append(("heat", {"en": "Your Mac is hot, so it slows down." + (en or " Give it a short break."), "ar": "الماك حار وصار أبطأ." + (ar or " خله يرتاح شوي.")}))
    if (f.get("memory") or 0) >= 4:
        out.append(("memory", {"en": "Memory is full." + (en or " Close a few apps or tabs."), "ar": "الذاكرة ممتلئة." + (ar or " سكر كم تطبيق أو تبويب.")}))
    if f.get("free_gb") is not None and f["free_gb"] < LOW_GB:
        gb = max(0, round(f["free_gb"]))
        out.append(("space", {"en": f"Only {gb} GB free. Want me to find the big files?", "ar": f"باقي {gb} قيقا بس. أدور لك الملفات الكبيرة؟"}))
    return out


class Health:
    """Says each thing once; again only after hours, or when it was fine in between and came back much later."""

    def __init__(self, tell, look=look, now=time.monotonic) -> None:
        self.tell, self.look, self.now = tell, look, now
        self.told: dict[str, float] = {}
        self.seen: dict[str, int] = {}

    def check(self) -> None:
        found = trouble(self.look())
        kinds = {k for k, _ in found}
        self.seen = {k: self.seen.get(k, 0) + 1 for k in kinds}
        for kind, text in found:
            if kind in ("heat", "memory") and self.seen[kind] < 2:
                continue                                      # a short peak is no news
            if self.now() - self.told.get(kind, -1e9) >= AGAIN:
                self.told[kind] = self.now()
                self.tell(text)
                return                                        # one at a time
