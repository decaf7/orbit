"""Builds Orbit's small programs: her ear, the listener that uses Apple's speech recognition, her spare mind, the echo filter for calls (SpeexDSP,
native/speexdsp) and the launcher inside Orbit.app.

.venv/bin/python app/helpers.py       needs Apple's Command Line Tools

They are built for macOS 26, whatever this Mac has: make_setup.py puts them into the setup window, so that a new Mac needs no tools at all."""
from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FOR = ("-target", "arm64-apple-macos26.0")
MADE = {
    "native/orbit-ear": ("swiftc", "-O", "-suppress-warnings", "native/orbit-ear.swift"),
    "native/orbit-hear": ("swiftc", "-O", "-suppress-warnings", "-parse-as-library", "native/orbit-hear.swift"),
    "native/orbit-chat": ("swiftc", "-O", "-suppress-warnings", "-parse-as-library", "native/orbit-chat.swift"),
    "native/libspeexdsp.dylib": ("clang", "-O3", "-w", "-dynamiclib", "-install_name", "@rpath/libspeexdsp.dylib", "-DFLOATING_POINT", "-DUSE_SMALLFT", "-DEXPORT=", "-Inative/speexdsp",
                                 "native/speexdsp/mdf.c", "native/speexdsp/preprocess.c", "native/speexdsp/fftwrap.c",
                                 "native/speexdsp/filterbank.c", "native/speexdsp/smallft.c"),
    "app/launcher": ("clang", "-O2", "app/launcher.c"),
}


def build(names=tuple(MADE)) -> None:
    def one(name: str) -> None:
        part = HERE / f"{name}.part"
        subprocess.run(["xcrun", MADE[name][0], *FOR, *MADE[name][1:], "-o", part], cwd=HERE, check=True)
        part.replace(HERE / name)
    with ThreadPoolExecutor() as pool:
        list(pool.map(one, names))


if __name__ == "__main__":
    build()
