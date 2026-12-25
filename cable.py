"""Puts BlackHole on the Mac, the free sound cable that voice messages and her voice in calls need. It comes from its makers, is checked, and macOS
itself asks for the Mac's password; Orbit never sees it. Used by the setup (install.py) and by the card "Let the others hear me" (needs.py)."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import urllib.request
from pathlib import Path

PAGE = "https://existential.audio/blackhole/"
MAKER = "Developer ID Installer: Existential Audio Inc. (Q5C99V536K)"
AGENT = "Mozilla/5.0 (Macintosh; Apple Silicon Mac OS X)"        # its site refuses a program that doesn't say what it is
# As the Mac's owner allowed it: a copy nobody else can change is checked once more, installed, and the sound system looks again, so no restart is needed.
ROOT = """on run argv
  set {pkg, sum, why} to argv
  do shell script "set -e; d=$(/usr/bin/mktemp -d); trap '/bin/rm -f \\"$d/c.pkg\\"; /bin/rmdir \\"$d\\"' EXIT; /bin/cp " & quoted form of pkg & " \\"$d/c.pkg\\"; " & ¬
    "echo " & quoted form of sum & "\\"  $d/c.pkg\\" | /usr/bin/shasum -a 256 -c - >/dev/null; " & ¬
    "/usr/sbin/installer -pkg \\"$d/c.pkg\\" -target / >/dev/null; /usr/bin/killall coreaudiod || true" with prompt why with administrator privileges
end run"""
WHY = {"en": "Orbit wants to add BlackHole, the free sound cable for voice messages and calls.", "ar": "أوربت تبي تضيف BlackHole، كيبل الصوت المجاني للرسايل الصوتية والمكالمات."}


class NotNow(Exception):
    """He closed the password question. That is an answer, not a fault."""


def here() -> bool:
    from voice_message import cable
    return cable() is not None


def fetch(folder: Path) -> tuple[Path, str]:
    """The installer and its checksum, from the address in Homebrew's public list. Nothing is kept that isn't exactly that file, signed by its makers."""
    import catalog
    from fetch import _opener
    it, file = catalog.find("blackhole-2ch"), folder / "BlackHole.pkg"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with _opener().open(urllib.request.Request(it["url"], headers={"User-Agent": AGENT}), timeout=60) as source, file.open("wb") as out:
            shutil.copyfileobj(source, out)
        if not it["sha256"] or hashlib.sha256(file.read_bytes()).hexdigest() != it["sha256"]:
            raise OSError("the file is not the one its makers published")
        signed = subprocess.run(["/usr/sbin/pkgutil", "--check-signature", str(file)], capture_output=True, text=True, timeout=60)
        if signed.returncode or MAKER not in signed.stdout:
            raise OSError("it isn't signed by its makers")
    except BaseException:
        file.unlink(missing_ok=True)
        raise
    return file, it["sha256"]


def install(folder: Path, lang: str = "en") -> None:
    """Returns when it is on the Mac. NotNow when he said no; any other error says what went wrong."""
    file, sum_ = fetch(folder)
    try:
        r = subprocess.run(["/usr/bin/osascript", "-e", ROOT, str(file), sum_, WHY[lang]], capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
    finally:
        file.unlink(missing_ok=True)
    if r.returncode:
        if "-128" in r.stderr:
            raise NotNow
        raise OSError(r.stderr.strip()[-160:] or "macOS did not install it")
