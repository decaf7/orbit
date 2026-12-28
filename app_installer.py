"""Puts an app the user asked for into Applications, but only one that macOS itself would trust.

The app is copied first and checked as it lies there, under a hidden name; only then does it get its real
one. The internet mark stays on it, so macOS still asks the user the first time it opens.
"""
from __future__ import annotations

import os
import platform
import plistlib
import re
import subprocess
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from routines import Refused

APPS = Path("/Applications")
TRUSTED = {"Notarized Developer ID", "Mac App Store", "Apple System", "App Store"}


def _run(*args, timeout: float = 120) -> tuple[int, str]:
    try:
        r = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return 1, "it took too long"
    return r.returncode, (r.stdout + r.stderr).strip()


def _info(app: Path) -> dict:
    try:
        return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    except Exception:  # noqa: BLE001 - a damaged file raises the XML reader's own error, which is no ValueError
        return {}


def gate(app: Path) -> str:
    """The maker's name when the signature is whole and Apple has checked the app; else Refused, with the reason."""
    code, out = _run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
    if code:
        if "not signed" in out:
            raise Refused("It isn't signed, so nobody vouches for who made it. I left it.", "التطبيق مو موقع، ما أحد يضمن مين سواه. تركته.")
        raise Refused("Its signature is broken: it was changed after its maker signed it. I left it.", "توقيعه خربان، تغير بعد ما وقعه صاحبه. تركته.")
    code, out = _run("/usr/sbin/spctl", "-a", "-vv", "-t", "exec", app)
    source = (re.search(r"^source=(.+)$", out, re.M) or ["", ""])[1].strip()
    # The source is read too: with the Mac's own check switched off, spctl says "accepted" to anything.
    if code or source not in TRUSTED:
        raise Refused("Apple hasn't checked this app (it isn't notarised), so macOS would block it. I left it.",
                      "أبل ما فحصت هالتطبيق، والماك بيمنعه. تركته.")
    who = (re.search(r"^origin=(.+)$", out, re.M) or ["", source])[1]
    return re.sub(r"^.*?: ", "", who)


def _team(app: Path) -> str:
    return (re.search(r"TeamIdentifier=(\S+)", _run("/usr/bin/codesign", "-dv", app)[1]) or ["", ""])[1]


@contextmanager
def _opened(path: Path):
    """The folder with what is inside. It is always closed again, even after an error."""
    with tempfile.TemporaryDirectory(prefix="orbit-install-") as tmp:
        inside = Path(tmp) / "in"
        inside.mkdir()
        if path.suffix.lower() == ".zip":
            if _run("/usr/bin/ditto", "-x", "-k", path, inside, timeout=600)[0]:
                raise Refused("The zip is damaged and won't open.", "ملف الـ zip خربان وما ينفتح.")
            yield inside
            return
        code, out = _run("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", inside, path, timeout=300)
        if code:
            if re.search("agree|licen[cs]e|cancel", out, re.I):
                raise Refused("It wants the user to agree to a licence first; open it for him.", "يبي موافقة على الرخصة أول، افتحه له.")
            raise Refused("The disk image is damaged or locked with a password.", "ملف الـ dmg خربان أو عليه كلمة سر.")
        try:
            yield inside
        finally:
            for n in range(6):
                if _run("/usr/bin/hdiutil", "detach", inside, *(["-force"] if n > 3 else []))[0] == 0:
                    break
                time.sleep(0.5)  # Spotlight is still looking into it


def _find(inside: Path, name: str) -> Path:
    found = [p for pat in ("*.app", "*/*.app") for p in inside.glob(pat)
             if p.is_dir() and not p.is_symlink() and not p.parent.is_symlink() and ".app/" not in str(p.relative_to(inside))
             and "__MACOSX" not in p.parts]
    if name:
        found = [p for p in found if name.lower() in p.stem.lower()]
    if len(found) == 1:
        return found[0]
    if found:
        names = ", ".join(p.stem for p in found[:8])
        raise Refused(f"There are several apps in it: {names}. Say which one.", f"فيه أكثر من تطبيق: {names}. أي واحد؟")
    if pkg := next((p for pat in ("*.pkg", "*.mpkg") for p in inside.glob(pat)), None):
        raise Refused(f"There's an installer in it ({pkg.name}), not an app. It needs the user's password: open the image for him.",
                      f"داخله مثبت ({pkg.name}) مو تطبيق، ويحتاج كلمة سرك.")
    raise Refused("There's no app in it.", "ما فيه تطبيق داخله.")


def _running(app: Path) -> bool:
    return _run("/usr/bin/pgrep", "-f", re.escape(f"{app}/Contents/MacOS/"))[0] == 0


def _older(need: str) -> bool:
    def n(v):
        return [int(x) for x in re.findall(r"\d+", v)[:3]]
    return n(platform.mac_ver()[0]) < n(need)


def _trash(p: Path) -> bool:
    return _run("/usr/bin/trash", p)[0] == 0


def _place(app: Path, to: Path, replace: bool, check, trash) -> str:
    here, info = to / app.name, _info(app)
    version = str(info.get("CFBundleShortVersionString") or "")
    if here.exists():
        old = str(_info(here).get("CFBundleShortVersionString") or "?")
        if not replace:
            raise Refused(f"{app.stem} {old} is there already; this one is {version or '?'}. Use replace=true if the user wants it updated.",
                          f"{app.stem} {old} موجود أصلا، وهذا {version or '؟'}.")
        if _info(here).get("CFBundleIdentifier") != info.get("CFBundleIdentifier") or _team(here) != _team(app):
            raise Refused(f"The {app.stem} that is there comes from someone else, so I won't replace it.",
                          f"{app.stem} الموجود من جهة ثانية، فما أبدله.")
        if _running(here):
            raise Refused(f"{app.stem} is open. It has to be quit first.", f"{app.stem} مفتوح، لازم يتسكر أول.")
    if (need := str(info.get("LSMinimumSystemVersion") or "")) and _older(need):
        raise Refused(f"It needs macOS {need}, newer than this Mac's.", f"يحتاج ماك {need} أو أحدث.")
    new = to / f".{app.stem}.{uuid.uuid4().hex[:6]}.app"
    try:
        code, out = _run("/usr/bin/ditto", app, new, timeout=900)
        if code:
            raise Refused(f"I couldn't copy it into {to.name}: {out[-120:]}", f"ما قدرت أنسخه إلى {to.name}.")
        maker = check(new)
        if _run("/usr/bin/xattr", "-w", "com.apple.quarantine", f"0081;{int(time.time()):08x};Orbit;{uuid.uuid4()}", new)[0]:
            raise Refused("I couldn't mark it as a download, so I left it.", "ما قدرت أعلم عليه كملف محمل، فتركته.")
        if here.exists() and not trash(here):
            raise Refused(f"macOS doesn't let me replace the old {app.stem}.", f"الماك ما يخليني أبدل {app.stem} القديم.")
        os.rename(new, here)
    finally:
        if new.exists():
            trash(new)
    exe = here / "Contents" / "MacOS" / str(info.get("CFBundleExecutable") or here.stem)
    archs = _run("/usr/bin/lipo", "-archs", exe)
    intel = archs[0] == 0 and "arm64" not in archs[1]
    return (f"{app.stem} {version} is in {to.name} now, made by {maker}. The first time it opens, macOS asks the user if he is sure."
            + (" It is the Intel version: look for one for Apple silicon." if intel else ""))


def install(path: str, name: str = "", replace: bool = False, to: Path = APPS, check=gate, trash=_trash, show=None) -> str:
    p = Path(path).expanduser()
    if not p.exists():
        raise Refused(f"There's no {p.name} there.", f"ما لقيت {p.name}.")
    kind = p.suffix.lower()
    if kind == ".pkg":
        code, out = _run("/usr/sbin/spctl", "-a", "-vv", "-t", "install", p)
        if code or not re.search(r"^source=(Notarized Developer ID|Mac App Store|Apple System)$", out, re.M):
            raise Refused("Apple hasn't checked this installer, so I won't open it.", "أبل ما فحصت هالمثبت، فما أفتحه.")
        (show or (lambda q: _run("/usr/bin/open", q)))(p)
        return "The installer is open in front of the user. It needs his password, so he clicks through it himself."
    if not os.access(to, os.W_OK):
        raise Refused(f"I'm not allowed to write in {to.name}.", f"ما عندي إذن أكتب في {to.name}.")
    if kind == ".app":
        return _place(p, to, replace, check, trash)
    if kind not in (".dmg", ".zip"):
        raise Refused("I can install from a .dmg, a .zip or an .app.", "أثبت من dmg أو zip أو app بس.")
    with _opened(p) as inside:
        return _place(_find(inside, name), to, replace, check, trash)
