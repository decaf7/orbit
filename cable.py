"""Puts BlackHole on the Mac, the free sound cable that voice messages and her voice in calls need. It comes from its makers, is checked, and macOS
itself asks for the Mac's password; Orbit never sees it. Used by the card "Let the others hear me" (needs.py) and by the setup, which runs this file by itself
right at its start: the one question of the Mac comes while somebody still sits there, and not alone in the middle of a long download."""
from __future__ import annotations

import hashlib
import os
import shutil
import ssl
import subprocess
import urllib.request
from pathlib import Path

FILE = "https://existential.audio/downloads/BlackHole2ch-0.7.1.pkg"         # exactly this one, as its makers published it
SUM = "57b540f27a3e29c37e310e01bee0fdfab76733087e47f997ef9dccf851400dcf"
DRIVERS = Path("/Library/Audio/Plug-Ins/HAL")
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


def _trust() -> ssl.SSLContext:
    """Whom to believe on the net: macOS keeps the list in this file, and Orbit's own Python doesn't look there by itself."""
    return ssl.create_default_context(cafile="/etc/ssl/cert.pem" if os.path.exists("/etc/ssl/cert.pem") else None)


def fetch(folder: Path) -> tuple[Path, str]:
    """The installer and its checksum. Nothing is kept that isn't exactly that file, signed by its makers. Only Python's own parts are used: at the start of the
    setup there is nothing else yet."""
    file = folder / "BlackHole.pkg"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(FILE, headers={"User-Agent": AGENT}), timeout=60, context=_trust()) as source, file.open("wb") as out:
            shutil.copyfileobj(source, out)
        if hashlib.sha256(file.read_bytes()).hexdigest() != SUM:
            raise OSError("the file is not the one its makers published")
        signed = subprocess.run(["/usr/sbin/pkgutil", "--check-signature", str(file)], capture_output=True, text=True, timeout=60)
        if signed.returncode or MAKER not in signed.stdout:
            raise OSError("it isn't signed by its makers")
    except BaseException:
        file.unlink(missing_ok=True)
        raise
    return file, SUM


def install(folder: Path, lang: str = "en", wait: float = 900) -> None:
    """Returns when it is on the Mac. NotNow when he said no; any other error says what went wrong."""
    file, sum_ = fetch(folder)
    try:
        r = subprocess.run(["/usr/bin/osascript", "-e", ROOT, str(file), sum_, WHY[lang]], capture_output=True, text=True, timeout=wait, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise NotNow from None                          # nobody there
    finally:
        file.unlink(missing_ok=True)
    if r.returncode:
        if "-128" in r.stderr:
            raise NotNow
        raise OSError(r.stderr.strip()[-160:] or "macOS did not install it")


def setup(folder: Path, say=print, wait: float = 240) -> None:
    """One step of the setup. Whatever happens here, the rest goes on; what begins with "! " tells what was left out."""
    if any(DRIVERS.glob("BlackHole*.driver")):
        return say("voice messages are ready")
    say("getting BlackHole, the sound cable")
    for last in (False, True):                          # the net can stumble once
        try:
            say("your Mac asks for its password now, to add BlackHole")
            install(folder, wait=wait)
            return say("voice messages are ready")
        except NotNow:
            return say("! BlackHole was left out, because the password wasn't given. Orbit offers it again when you need it.")
        except Exception as why:  # noqa: BLE001
            if last:
                say(f"! BlackHole could not be installed ({why}). Everything else works; Orbit offers it again when you need it.")


if __name__ == "__main__":
    setup(Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit"), lambda line: print("  " + line, flush=True))
