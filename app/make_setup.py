"""Builds "Install Orbit.app", the setup window, and packs it as a zip for a GitHub release.

.venv/bin/python app/make_setup.py          dist/Install-Orbit.zip, and "1. Install Orbit.app" at the top of this folder: the first thing
                                            somebody sees who downloads the whole repository as a zip
.venv/bin/python app/make_setup.py <folder>  only the app, into that folder

What goes in is what is in git, and the helpers, already built (helpers.py)."""
from __future__ import annotations

import hashlib
import plistlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FRAMES, SIDE = 150, 420
FIRST = "1. Install Orbit.app"


def orb(target: Path) -> None:
    """Five seconds of the real orb. The last second fades into the first, so that it goes round without a jump."""
    import Quartz as Q
    from PIL import Image
    sys.path.insert(0, str(HERE))
    from orb import Orb
    it, all_, blend = Orb(), [], 30
    for i in range(120 + 2 * (FRAMES + blend)):
        it.step("speaking", 0.05, 100 + i / 60)
        if i >= 120 and i % 2 == 0:
            img = it.image(140, 1.0, 1.0)
            side = Q.CGImageGetWidth(img)
            raw = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))
            all_.append(Image.frombytes("RGBa", (side, side), raw, "raw", "BGRa", Q.CGImageGetBytesPerRow(img)).resize((SIDE, SIDE)))
    out = [Image.blend(all_[FRAMES + i], all_[i], i / blend) if i < blend else all_[i] for i in range(FRAMES)]
    out = [f.convert("RGBA") for f in out]
    out[0].save(target, save_all=True, append_images=out[1:], duration=33, loop=0, quality=80, method=4)


def pack(target: Path) -> None:
    """Orbit's code in one file. Always the same bytes for the same code, so git sees a change only when there is one."""
    import helpers
    helpers.build()                                     # ready to run, so that a new Mac doesn't need Apple's tools
    listed = lambda *how: subprocess.run(["git", "ls-files", "-z", *how], cwd=HERE, capture_output=True, text=True, check=True).stdout
    if new := [*filter(None, listed("--others", "--exclude-standard").split("\0"))]:         # a note or a list of names must not go out by accident
        raise SystemExit("These files are not in git. Add them, or put them in .gitignore, then build again:\n  " + "\n  ".join(new))
    names = listed("--cached")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted({*filter(None, names.split("\0")), *helpers.MADE}):
            f = HERE / name
            if name.startswith(FIRST) or name.startswith("docs/") and not name.endswith(".md") or not f.is_file():
                continue                                # itself, and the pictures of the README
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.external_attr, info.compress_type = (0o100755 if f.stat().st_mode & 0o100 else 0o100644) << 16, zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())


def build(into: Path) -> Path:
    app = into / "Install Orbit.app"
    shutil.rmtree(app, ignore_errors=True)
    inside = app / "Contents"
    for part in ("MacOS", "Resources"):
        (inside / part).mkdir(parents=True)
    sys.path.insert(0, str(HERE / "app"))
    pack(inside / "Resources/orbit.zip")
    subprocess.run(["xcrun", "swiftc", "-O", "-swift-version", "5", "-parse-as-library", "-target", "arm64-apple-macos26.0", HERE / "app/Setup.swift",
                    "-o", inside / "MacOS/Install Orbit"], check=True)
    import make_app
    make_app.icon(inside / "Resources/Orbit.icns")
    orb(inside / "Resources/orb.webp")
    (inside / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": "Install Orbit", "CFBundleDisplayName": "Install Orbit", "CFBundleExecutable": "Install Orbit", "CFBundleIconFile": "Orbit",
        "CFBundleIdentifier": "app.orbit.setup", "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "0.3.4", "CFBundleVersion": "7",
        "OrbitCode": hashlib.sha256((inside / "Resources/orbit.zip").read_bytes()).hexdigest()[:6],         # shown small in the window: which build is this?
        "NSDownloadsFolderUsageDescription": "Setup is finished. This window moves itself from your Downloads to the Trash.",
        "NSDesktopFolderUsageDescription": "Setup is finished. This window moves itself from your Desktop to the Trash.",
        "LSMinimumSystemVersion": "26.0", "NSHighResolutionCapable": True}))
    subprocess.run(["codesign", "--force", "--sign", "-", app], check=True, capture_output=True)
    return app


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(build(Path(sys.argv[1]).resolve()))
    else:
        dist = HERE / "dist"
        dist.mkdir(exist_ok=True)
        made = build(dist)
        file = dist / "Install-Orbit.zip"
        file.unlink(missing_ok=True)
        subprocess.run(["ditto", "-c", "-k", "--keepParent", made, file], check=True)
        top = HERE / FIRST
        shutil.rmtree(top, ignore_errors=True)
        subprocess.run(["ditto", made, top], check=True)
        print(file, top, sep="\n")
