"""Builds Orbit.app for this folder, so that Orbit opens with a double click and macOS remembers what it may use.

.venv/bin/python app/make_app.py      prints where the app is

It never replaces an Orbit.app that belongs to another folder: then the app goes into ~/Applications instead."""
from __future__ import annotations

import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PLACES = (Path("/Applications"), Path.home() / "Applications")
WHY = {
    "NSMicrophoneUsageDescription": "Orbit listens to what you ask. Your voice is turned into words on this Mac.",
    "NSSpeechRecognitionUsageDescription": "Orbit turns your voice into words on this Mac.",
    "NSAppleEventsUsageDescription": "Orbit controls apps for you when you ask for it.",
    "NSCalendarsFullAccessUsageDescription": "Orbit reads and adds events when you ask for it.",
    "NSRemindersFullAccessUsageDescription": "Orbit reads and adds reminders when you ask for it.",
    "NSContactsUsageDescription": "Orbit finds people when you ask for them by name.",
}


def says(app: Path, key: str) -> str:
    try:
        return plistlib.loads((app / "Contents/Info.plist").read_bytes()).get(key, "")
    except (OSError, plistlib.InvalidFileException):
        return ""


def owner(app: Path) -> str:
    """The folder an Orbit.app belongs to, or "" when it doesn't say."""
    return says(app, "OrbitFolder")


def left(app: Path) -> bool:
    """Is it the app of a folder that was moved or deleted? Then it can't start any more and nobody else's is taken. A disk that is only not plugged in doesn't count."""
    was = owner(app)
    return bool(was) and not was.startswith("/Volumes/") and not (Path(was) / "main.py").exists()


def version() -> str:
    """What the app is made of. File dates say nothing: everything from the setup window has the same one."""
    return hashlib.sha256((HERE / "app/launcher.c").read_bytes() + Path(__file__).read_bytes()).hexdigest()[:16]


def place(places=PLACES) -> Path:
    for folder in places:
        app = folder / "Orbit.app"
        if app.exists() and owner(app) != str(HERE) and not left(app):
            continue                                    # somebody else's
        if folder == places[-1]:
            folder.mkdir(exist_ok=True)
        if os.access(folder, os.W_OK):
            return app
    raise SystemExit("Another Orbit.app is already in both Applications folders. Move one of them away and run setup again.")


def icon(target: Path) -> None:
    """The orb on a dark tile, in every size macOS asks for."""
    import Quartz as Q
    from PIL import Image, ImageDraw
    sys.path.insert(0, str(HERE))
    from orb import Orb
    orb = Orb()
    for i in range(120):
        orb.step("idle", 0.0, 100 + i / 60)
    img = orb.image(330, 1.0, 1.6)
    side = Q.CGImageGetWidth(img)
    ball = Image.frombytes("RGBa", (side, side), bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img))), "raw", "BGRa",
                           Q.CGImageGetBytesPerRow(img)).convert("RGBA")
    tile = Image.new("RGBA", (2048, 2048))
    ImageDraw.Draw(tile).rounded_rectangle((200, 200, 1848, 1848), 370, fill=(17, 18, 28, 255))
    tile = tile.resize((1024, 1024), Image.Resampling.LANCZOS)
    tile.alpha_composite(ball.resize((990, 990), Image.Resampling.LANCZOS), (17, 17))
    with tempfile.TemporaryDirectory() as t:
        sizes = Path(t) / "Orbit.iconset"
        sizes.mkdir()
        for n in (16, 32, 128, 256, 512):
            tile.resize((n, n), Image.Resampling.LANCZOS).save(sizes / f"icon_{n}x{n}.png")
            tile.resize((2 * n, 2 * n), Image.Resampling.LANCZOS).save(sizes / f"icon_{n}x{n}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", sizes, "-o", target], check=True)


def build(app: Path) -> None:
    """Made beside its place and moved in when it is whole."""
    with tempfile.TemporaryDirectory(dir=app.parent, prefix=".orbit-") as t:
        new = Path(t) / "Orbit.app"
        for part in ("MacOS", "Resources"):
            (new / "Contents" / part).mkdir(parents=True)
        if not (HERE / "app/launcher").exists():
            sys.path.insert(0, str(HERE / "app"))
            import helpers
            helpers.build(("app/launcher",))
        shutil.copy(HERE / "app/launcher", new / "Contents/MacOS/Orbit")
        (new / "Contents/Resources/folder").write_text(str(HERE))
        icon(new / "Contents/Resources/Orbit.icns")
        (new / "Contents/Info.plist").write_bytes(plistlib.dumps({
            "CFBundleName": "Orbit", "CFBundleDisplayName": "Orbit", "CFBundleExecutable": "Orbit", "CFBundleIconFile": "Orbit",
            "CFBundleIdentifier": "app.orbit.assistant", "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "0.2",
            "CFBundleVersion": "1", "LSMinimumSystemVersion": "26.0", "LSUIElement": True, "OrbitFolder": str(HERE), "OrbitMade": version(), **WHY}))
        subprocess.run(["codesign", "--force", "--sign", "-", new], check=True, capture_output=True)
        if app.exists():
            shutil.rmtree(app)                          # place() made sure that it is ours
        new.rename(app)


if __name__ == "__main__":
    where = place()
    # The same app again would lose its permissions, so it is only built when something in it changed.
    if not (where / "Contents/MacOS/Orbit").exists() or owner(where) != str(HERE) or says(where, "OrbitMade") != version():
        build(where)
    print(where)
