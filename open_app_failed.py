"""Why an app did not start. Asked only after open_app_wait.py said "gone" or "never"; it reads a few small files (about 20 ms) and changes nothing."""
from __future__ import annotations

import os
import platform
import plistlib
import subprocess
from pathlib import Path

REPORTS = Path.home() / "Library/Logs/DiagnosticReports"
ROSETTA = Path("/Library/Apple/usr/share/rosetta/rosetta")
# what Orbit says after "Chrome didn't start.", in English and Arabic
SAY = {
    "missing": ("It isn't where it used to be; it may have been moved or deleted.", "ما عاد هو في مكانه، يمكن انتقل أو انحذف."),
    "damaged": ("Its files are incomplete. Installing it again should fix that.", "ملفاته ناقصة. لو تثبته من جديد يضبط."),
    "newer": ("It needs a newer macOS than this Mac has.", "يحتاج نظام ماك أحدث من اللي عندك."),
    "rosetta": ("It was made for older Macs and needs Rosetta, which isn't installed here.", "معمول للأجهزة القديمة ويحتاج روزيتا، وهي مو مثبتة."),
    "crashed": ("It crashed while it was starting. Want me to try once more?", "طاح وهو يفتح. أجرب مرة ثانية؟"),
    "asks": ("macOS may be asking you first whether it may be opened. Look for that window.", "يمكن الماك يسألك أول إذا تسمح بفتحه. شوف إذا طلعت لك نافذة."),
    "memory": ("This Mac is very short of memory right now. Closing something big first should help. Want me to try again after that?", "الماك ذاكرته شبه ممتلية الحين. لو تسكر شي ثقيل يساعد. أجرب بعدها؟"),
    "": ("Want me to try once more?", "أجرب مرة ثانية؟"),
}


def _version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in str(v).split(".") if x.isdigit())


def _run(*cmd: str) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=1.5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _arm(exe: Path) -> bool | None:
    """Was it made for this kind of chip? None: can't tell. Read from the program's first bytes, because the usual tools are not on every Mac
    and calling a missing one opens a window that offers to install it."""
    try:
        with open(exe, "rb") as f:
            head = f.read(4096)
    except OSError:
        return None
    magic, ARM = head[:4], 0x0100000C
    if magic == b"\xcf\xfa\xed\xfe":
        return int.from_bytes(head[4:8], "little") == ARM
    if magic in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
        n, step = int.from_bytes(head[4:8], "big"), 20 if magic[3] == 0xBE else 32
        return any(int.from_bytes(head[8 + i * step:12 + i * step], "big") == ARM for i in range(min(n, 20)))
    return None


def crashed(exe: str, since: float) -> bool:
    """Has macOS written a crash report for it since then? Only the report's name and time are read."""
    try:
        return any(e.name.startswith((exe + "-", exe + "_")) and e.name.endswith((".ips", ".crash")) and e.stat().st_mtime >= since - 1 for e in os.scandir(REPORTS))
    except OSError:
        return False


def why(path: str, state: str, since: float, pressure: int = 1) -> str:
    """The key of SAY. since: time.time() when the app was asked for; pressure: macOS's own word for its memory, 1 fine, 2 tight, 4 critical."""
    app = Path(path)
    if not app.exists():
        return "missing"
    try:
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    except Exception:  # noqa: BLE001 - a damaged file raises the XML reader's own error, which is no ValueError
        return "" if (app / "Wrapper").exists() else "damaged"           # an iPad app has its Info.plist further inside
    exe = str(info.get("CFBundleExecutable") or app.stem)
    if not (app / "Contents/MacOS" / exe).exists():
        return "damaged"
    # only the first two numbers: Safari asks for 27.3.1 and runs where macOS calls itself 27.3
    if _version(info.get("LSMinimumSystemVersion", "0"))[:2] > _version(platform.mac_ver()[0])[:2]:
        return "newer"
    if crashed(exe, since):
        return "crashed"
    if _arm(app / "Contents/MacOS" / exe) is False and not ROSETTA.exists():
        return "rosetta"
    if pressure >= 4:
        return "memory"
    if state == "never" and (q := _run("/usr/bin/xattr", "-p", "com.apple.quarantine", path)) and not int(q.split(";")[0] or "0", 16) & 0x40:
        return "asks"                                                     # downloaded, and nobody has allowed it yet
    return ""
