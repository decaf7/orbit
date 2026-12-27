"""Installs BlackHole, the free sound cable that voice messages and Orbit's voice in calls need. macOS itself asks for the password; Orbit never sees it.
The card "Let the others hear me" (connections.py) uses it, and setup.sh runs it early, while somebody still sits in front of the Mac."""
from __future__ import annotations

import hashlib
import os
import shutil
import ssl
import subprocess
import urllib.request
from pathlib import Path

FILE = "https://existential.audio/downloads/BlackHole2ch-0.7.1.pkg"         # one fixed version; SUM is its checksum
SUM = "57b540f27a3e29c37e310e01bee0fdfab76733087e47f997ef9dccf851400dcf"
DRIVERS = Path("/Library/Audio/Plug-Ins/HAL")
MAKER = "Developer ID Installer: Existential Audio Inc. (Q5C99V536K)"
AGENT = "Mozilla/5.0 (Macintosh; Apple Silicon Mac OS X)"        # the site refuses a program that doesn't say what it is
# Runs as root. It checks and installs a copy that nobody else can change; coreaudiod starts again, so the Mac needs no restart.
ROOT = """on run argv
  set {pkg, sum, why} to argv
  do shell script "set -e; d=$(/usr/bin/mktemp -d); trap '/bin/rm -f \\"$d/c.pkg\\"; /bin/rmdir \\"$d\\"' EXIT; /bin/cp " & quoted form of pkg & " \\"$d/c.pkg\\"; " & ¬
    "echo " & quoted form of sum & "\\"  $d/c.pkg\\" | /usr/bin/shasum -a 256 -c - >/dev/null; " & ¬
    "/usr/sbin/installer -pkg \\"$d/c.pkg\\" -target / >/dev/null; /usr/bin/killall coreaudiod || true" with prompt why with administrator privileges
end run"""
WHY = {"en": "Orbit wants to add BlackHole, the free sound cable for voice messages and calls.", "ar": "أوربت تبي تضيف BlackHole، كيبل الصوت المجاني للرسايل الصوتية والمكالمات."}


class NotNow(Exception):
    """The password question was closed or never answered. That is a decision, not a fault."""


def _trust() -> ssl.SSLContext:
    """macOS keeps its list of trusted certificates in this file, and Orbit's own Python doesn't look there by itself."""
    return ssl.create_default_context(cafile="/etc/ssl/cert.pem" if os.path.exists("/etc/ssl/cert.pem") else None)


def fetch(folder: Path) -> tuple[Path, str]:
    """(the installer, its checksum). A file with another checksum or signature is deleted. Only Python's own modules: at this point of the setup
    nothing else is installed."""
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
    """Returns when it is installed. NotNow: no password was given. Any other error says what went wrong."""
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
    """One step of the setup, which goes on whatever happens here. A line that begins with "! " says what was left out."""
    if any(DRIVERS.glob("BlackHole*.driver")):
        return say("voice messages are ready")
    say("getting BlackHole, the sound cable")
    for last in (False, True):                          # a second try, in case the net only stumbled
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
