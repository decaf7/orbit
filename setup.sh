#!/bin/zsh
# Installs Orbit and opens it. Safe to run again: what is already there is kept.
#   ./setup.sh                 everything; asks its questions first, then works on its own
#   ./setup.sh --voice-notes   the same, with voice messages for WhatsApp and other chat apps
#   ./setup.sh --pictures      the same, and Orbit can make pictures from a description (16 GB more to download)
#   ./setup.sh --claude        the same, and lets Claude Code and Orbit work together
#   ./setup.sh --english       without the Arabic voice, 2 GB less to download
#   ./setup.sh --arabic        with the Arabic voice, also later
#   ./setup.sh --obsidian      the same, and Orbit's memory and brain live in Obsidian, which is installed if it is missing
#   ./setup.sh --look          only says what this Mac has; the setup window (app/Setup.swift) asks this first
# With ORBIT_WINDOW=1 the setup window runs it: nothing is asked, and lines with @ say how far it is.
set -eu
here=${0:A:h}
log=$here/setup.log
: > "$log"
notes=0 team=0 art=0 brain=0 voice= look=0 window=${ORBIT_WINDOW:-0}
for a; do case $a in
  --voice-notes) notes=1 ;;
  --claude) team=1 ;;
  --pictures) art=1 ;;
  --obsidian) brain=1 ;;
  --look) look=1 ;;
  --english|--arabic) voice=$a ;;
  *) print -u2 -- "Unknown option: $a. Known: --voice-notes, --claude, --pictures, --obsidian, --english, --arabic"; exit 2 ;;
esac; done
person=0; [[ -t 0 && -t 1 ]] && person=1             # is somebody there to answer?
if (( person )); then b=$'\e[1m' d=$'\e[2m' g=$'\e[32m' r=$'\e[31m' c=$'\e[35m' n=$'\e[0m'; else b= d= g= r= c= n=; fi

good() { print -- "  ${g}✓${n} $1" }
now() { (( window )) && print -- "@start $1"; return 0 }
fail() { (( window )) && print -- "@fail $1"; print -u2 -- "\n  ${r}✗${n} $1\n"; exit 1 }
yes_to() { local a; (( window )) && return 0; (( person )) || return 1; read "a?  $1 [Y/n] "; [[ -z $a || $a == [Yy]* ]] }
asks_for() { local a; read "a?  $1 [y/N] "; [[ $a == [Yy]* ]] }
step() {        # step "what it is" command...: quiet, with a spinner; the details go to setup.log
  local what=$1 began=$SECONDS i=0; shift
  print -- "\n== $what" >> "$log"; now "$what"
  "$@" >> "$log" 2>&1 &
  local job=$!
  if (( person )); then
    while kill -0 $job 2>/dev/null; do printf '\r  %s%s%s %s' "$c" "${${(s::):-⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏}[$(( i++ % 10 + 1 ))]}" "$n" "$what"; sleep 0.1; done
    printf '\r\e[K'
  fi
  if wait $job; then good "$what  ${d}$(( SECONDS - began )) s${n}"; else
    print -u2 -- "  ${r}✗${n} $what\n"; tail -12 "$log" >&2
    fail "This step did not work. Run ./setup.sh again to continue from here. Everything it said is in $log"
  fi
}
new_enough() { "$1" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' 2>/dev/null }
find_python() {
  for python in ${PYTHON:-} python3 python3.{14,13,12,11} /opt/homebrew/bin/python3; do
    (( $+commands[$python] )) || [[ -x $python ]] || continue
    new_enough $python && return
  done
  return 1
}
has_claude() { (( $+commands[claude] )) || [[ -x ~/.local/bin/claude || -x ~/.npm-global/bin/claude ]] }

if (( look )); then
  tools=0 py=0 claude=0 brew=0 obsidian=0
  [[ -d /Applications/Obsidian.app || -d ~/Applications/Obsidian.app ]] && obsidian=1
  xcode-select -p >/dev/null 2>&1 && xcrun --find swiftc >/dev/null 2>&1 && tools=1
  (( tools )) && find_python && py=1            # without Apple's tools, asking for python3 opens a window of its own
  has_claude && claude=1; (( $+commands[brew] )) && brew=1
  print -- "chip=$(uname -m) macos=${$(sw_vers -productVersion)%%.*} tools=$tools python=$py claude=$claude brew=$brew obsidian=$obsidian free=$(( $(df -k "$HOME" | awk 'NR==2 {print $4}') / 1000000 ))"
  exit 0
fi
print -- "\n  ${b}Orbit${n}\n  ${d}Talk to your Mac. Orbit gets it done.${n}\n"

# ---- what this Mac needs first ----
[[ $(uname -sm) == "Darwin arm64" ]] || fail "Orbit needs a Mac with Apple silicon (M1 or newer)."
(( ${$(sw_vers -productVersion)%%.*} >= 26 )) || fail "Orbit needs macOS 26 or later. You can update in System Settings > General > Software Update."
good "macOS $(sw_vers -productVersion) on $(sysctl -n machdep.cpu.brand_string)"
xcrun --find swiftc >/dev/null 2>&1 || {
  xcode-select --install 2>/dev/null || true
  fail "Apple's Command Line Tools are missing. Finish the window that just opened, then run ./setup.sh again."
}
if ! find_python; then
  if (( $+commands[brew] )) && yes_to "Python is missing or too old. Install it now?"; then step "Python" brew install python@3.14; rehash; fi
  find_python || { (( person )) && open https://www.python.org/downloads/macos/; fail "Orbit needs Python 3.11 or later. Install it from https://www.python.org/downloads/macos/ and run ./setup.sh again." }
fi
good "$("$python" --version)"
if ! has_claude && yes_to "Claude Code is missing. Orbit thinks with it. Install it now?"; then
  step "Claude Code" zsh -c 'set -o pipefail; curl -fsSL https://claude.ai/install.sh | bash'
fi
if has_claude; then good "Claude Code"; else print -- "  ${c}!${n} Claude Code is missing. Install it before you start Orbit: https://claude.com/claude-code"; fi
voices=${ORBIT_HOME:-$HOME/.orbit}/voices
if [[ -z $voice && ! -f $voices/saudi/model/t3.safetensors && ! -e $voices/english-only ]] && (( person )); then      # asked once
  if asks_for "Will you also speak Arabic with Orbit? The Arabic voice is 2 GB more."; then voice=--arabic; else voice=--english; fi
fi
size=9; [[ $voice == --english || ( -z $voice && -e $voices/english-only ) ]] && size=7
if (( person && ! notes )) && ! system_profiler SPAudioDataType 2>/dev/null | grep -qiE 'blackhole|loopback|vb-cable|soundflower'; then
  yes_to "Should Orbit be able to send voice messages in WhatsApp? This adds BlackHole, a free audio driver." && notes=1
fi
if (( person && ! team )) && has_claude && ! grep -qs crew_mcp.py ~/.claude.json; then
  yes_to "Let Claude Code work with Orbit? It can then ask Orbit to open, click and test things on your screen." && team=1
fi
if (( person && ! brain )) && [[ ! -L ${voices:h}/learned.md ]]; then
  asks_for "Keep Orbit's memory and brain in Obsidian, as notes you can read? It is free, and I'll install it if it is missing." && brain=1
fi
if (( person && ! art )) && [[ ! -d ${voices:h}/art/klein-4b-8bit ]]; then
  asks_for "Should Orbit also make pictures from a description? That is 16 GB more to download, and 9 GB stay." && art=1
fi
(( art )) && [[ ! -d ${voices:h}/art/klein-4b-8bit ]] && size=$(( size + 16 ))

# ---- the long part, nothing to answer ----
print -- "\n  ${d}The first time, this downloads about $size GB. You can leave it alone; your Mac stays awake.${n}\n"
caffeinate -i -w $$ &!
venv() { [[ -x $here/.venv/bin/python ]] || "$python" -m venv "$here/.venv"; "$here/.venv/bin/python" -m pip install --disable-pip-version-check -r "$here/requirements.txt" &&
  "$here/.venv/bin/python" -m pip install --disable-pip-version-check --no-deps mlx-whisper==0.4.3 }       # it asks for PyTorch (700 MB) and never uses it here
swift() {
  xcrun swiftc -O -suppress-warnings "$here/native/orbit-ear.swift" -o "$here/native/orbit-ear" &&
  xcrun swiftc -O -suppress-warnings -parse-as-library "$here/native/orbit-hear.swift" -o "$here/native/orbit-hear"
}
step "Python packages" venv
ffmpeg() { ln -sf "$("$here/.venv/bin/python" -c "import imageio_ffmpeg as i; print(i.get_ffmpeg_exe())")" "$here/.venv/bin/ffmpeg" && "$here/.venv/bin/ffmpeg" -version }
step "Sound and video tool (ffmpeg)" ffmpeg
step "Microphone and speech helpers" swift
now "Voices and speech models"
"$here/.venv/bin/python" "$here/install.py" $voice || fail "The voices are not complete yet. Run ./setup.sh again to continue from here."
good "Voices and speech models"
step "Orbit app" "$here/.venv/bin/python" "$here/app/make_app.py"
app=$(tail -1 "$log")
(( art )) && now "Picture maker"
if (( art )); then "$here/.venv/bin/python" "$here/install.py" --pictures || print -- "  ${c}!${n} The picture maker is not complete. Continue later with ./setup.sh --pictures"; fi
(( team )) && now "Connection to Claude Code"
if (( team )); then "$here/.venv/bin/python" "$here/connect.py" > >(sed "s/^/  /") || print -- "  ${c}!${n} Claude Code is not connected yet. Try again later with ./setup.sh --claude"; fi
(( brain )) && now "Memory and brain in Obsidian"
if (( brain )); then "$here/.venv/bin/python" "$here/install.py" --obsidian || print -- "  ${c}!${n} The memory is in Orbit's own folder. Try Obsidian again later with ./setup.sh --obsidian"; fi
(( notes )) && now "Voice messages"
if (( notes )); then "$here/.venv/bin/python" "$here/install.py" --voice-notes || print -- "  ${c}!${n} Voice messages are not set up. Try again later with ./setup.sh --voice-notes"; fi

# ---- hello ----
(( window )) && print -- "@app $app"
print -- "\n  ${b}Orbit is ready.${n} From now on, open it like any app: $app\n"
if [[ $app != /Applications/* ]]; then
  print -- "  ${c}!${n} Another Orbit is in /Applications. It was left as it is. Quit it before you open this one.\n"
elif (( person )); then
  print -- "  Opening Orbit. macOS will ask what it may use, then just talk.\n"
  open "$app"
fi
