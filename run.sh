#!/bin/zsh
# Starts Orbit from this folder.
root=${0:A:h}
[[ -x $root/.venv/bin/python ]] || { print -u2 "Run ./setup.sh first."; exit 1 }
export PATH=$PATH:$root/.venv/bin              # its own ffmpeg, when the Mac has none
cd "$root" && exec .venv/bin/python main.py "$@"
