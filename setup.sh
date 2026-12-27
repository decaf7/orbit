#!/bin/zsh
# Installs Orbit and opens it. Safe to run again: what is already there is kept.
#   ./setup.sh                 everything; asks its questions first, then works on its own
#   ./setup.sh --voice-notes   the same, with voice messages for WhatsApp and other chat apps
#   ./setup.sh --pictures      the same, and Orbit can make pictures from a description (16 GB more to download)
#   ./setup.sh --claude        the same, and lets Claude Code and Orbit work together
#   ./setup.sh --english       without the Arabic voice, 2 GB less to download
#   ./setup.sh --arabic        with the Arabic voice, also later
#   ./setup.sh --obsidian      the same, with Orbit's memory and brain in Obsidian, which is installed if it is missing
#   ./setup.sh --look          only says what this Mac has; the setup window (app/Setup.swift) asks this first
#   ./setup.sh --account       only says whether Claude Code is there, signed in, or being signed in; the window asks it again and again
#   ./setup.sh --sign-in       opens Claude Code's own sign-in in Terminal; if Claude Code is missing, its installer runs there first
# Nothing has to be on the Mac before: Python comes into Orbit's own folder, and the setup window brings the helpers already built.
# With ORBIT_WINDOW=1 the setup window runs it: nothing is asked, and lines with @ say how far it is.
[[ $(sysctl -n sysctl.proc_translated 2>/dev/null) == 1 ]] && exec /usr/bin/arch -arm64 /bin/zsh "$0" "$@"      # a Terminal under Rosetta: everything here is made for the chip itself
set -eu
unset PYTHONPATH PYTHONHOME                   # the Mac's own Python stays out of Orbit's, however it is set up
export PYTHONNOUSERSITE=1 PIP_USER=0
here=${0:A:h}
log=$here/setup.log
data=${ORBIT_HOME:-$HOME/.orbit}
notes=0 team=0 art=0 brain=0 voice= look=0 sign=0 account=0 taken=0 without= window=${ORBIT_WINDOW:-0}
for a; do case $a in
  --voice-notes) notes=1 ;;
  --claude) team=1 ;;
  --pictures) art=1 ;;
  --obsidian) brain=1 ;;
  --look) look=1 ;;
  --sign-in) sign=1 ;;
  --account) account=1 ;;
  --english|--arabic) voice=$a ;;
  *) print -u2 -- "Unknown option: $a. Known: --voice-notes, --claude, --pictures, --obsidian, --english, --arabic"; exit 2 ;;
esac; done
person=0; [[ -t 0 && -t 1 ]] && person=1             # is somebody there to answer?
if (( person )); then b=$'\e[1m' d=$'\e[2m' g=$'\e[32m' r=$'\e[31m' c=$'\e[35m' n=$'\e[0m'; else b= d= g= r= c= n=; fi

good() { print -- "  ${g}✓${n} $1" }
now() { (( window )) && print -- "@start $1"; return 0 }
fail() {
  local why=$1
  if (( taken )) && "$python" -I "$here/update.py" back --quiet >> "$log" 2>&1; then taken=0 why+=" The Orbit you had is back in its place."; fi
  (( window )) && print -- "@fail $why"; print -u2 -- "\n  ${r}✗${n} $why\n"; exit 1
}
yes_to() { local a; (( window )) && return 0; (( person )) || return 1; read "a?  $1 [Y/n] "; [[ -z $a || $a == [Yy]* ]] }
asks_for() { local a; read "a?  $1 [y/N] "; [[ $a == [Yy]* ]] }
reason() {      # the last line in the log that sounds like a reason
  local why; why=$(tail -60 "$log" | grep -aiE 'error|could not|cannot|not |denied|timed out|too slow|refused|no space|GB are free|still missing|line broke|failed' | grep -avE '^ *(Collecting|Downloading|Using cached|Requirement)' | tail -1 | tr -d '\r' | cut -c1-240)
  if ! curl -sI -m 8 -o /dev/null https://github.com; then print -r -- "This Mac can't reach the internet right now. Try again when it can; it goes on from here."
  else print -r -- "${why:-It gave no reason.}"; fi
}
later() {       # an optional part did not work: what happened, and how to add it another time
  if (( window )); then print -- "  ! $1 Open Install Orbit again to add it."; else print -- "  ${c}!${n} $1 $2"; fi
}
step() {        # step "what it is" command...: quiet, with a spinner; the details go to setup.log
  local what=$1 began=$SECONDS i=0; shift
  print -- "\n== $what" >> "$log"; now "$what"
  "$@" >> "$log" 2>&1 &
  local job=$!
  if (( person )); then
    while kill -0 $job 2>/dev/null; do printf '\r  %s%s%s %s' "$c" "${${(s::):-⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏}[$(( i++ % 10 + 1 ))]}" "$n" "$what"; sleep 0.1; done
    printf '\r\e[K'
  fi
  if wait $job; then good "$what  ${d}$(( SECONDS - began )) s${n}"
  elif [[ -n $without ]]; then print -- "  ${c}!${n} $without"
  else
    print -u2 -- "  ${r}✗${n} $what\n"; tail -12 "$log" >&2
    (( window )) && fail "“$what” did not work. $(reason)"
    fail "This step did not work. Run ./setup.sh again to continue from here. Everything it said is in $log"
  fi
}
# Orbit's own Python, the same on every Mac: only this exact file is taken.
python=$data/python/bin/python3
python_from=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.14.11%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz
python_is=31560ea435133f1f81691492e56a84471e618ce242a835eb87e24c79c57c993c
own_python() {
  local part=$data/python.part
  [[ ! -e $part ]] || find "$part" -delete || return 1            # what an interrupted try left
  mkdir -p "$part" && chmod 700 "$data" &&
  curl -fL --no-progress-meter --retry 4 --connect-timeout 20 --speed-limit 2000 --speed-time 45 -o "$part/python.tgz" "$python_from" &&
  [[ $(shasum -a 256 "$part/python.tgz" | cut -d' ' -f1) == $python_is ]] &&
  tar -xzf "$part/python.tgz" -C "$part" &&
  { [[ ! -e $data/python ]] || mv "$data/python" "$part/damaged" } &&        # it is only fetched when the one there doesn't run
  mv "$part/python" "$data/python" && find "$part" -delete
}
own_room() {        # is .venv made from that Python? An older setup used whatever the Mac had, and the packages don't exist for every Python
  runs "$here/.venv/bin/python" && [[ $("$here/.venv/bin/python" -I -c 'import os, sys; print(os.path.realpath(sys.base_prefix))') == ${python:A:h:h} ]]
}
runs() { [[ -x $1 ]] && "$1" -I -c 'import sys, ssl, venv; raise SystemExit(sys.version_info < (3, 11))' >/dev/null 2>&1 }
claude_cli() {
  local c
  for c in ${commands[claude]:-} ~/.local/bin/claude ~/.npm-global/bin/claude /opt/homebrew/bin/claude /usr/local/bin/claude; do [[ -x $c ]] && print -r -- "$c" && return; done
  return 1
}
has_claude() { claude_cli >/dev/null }
old_claude() {      # before 2.1.295 it runs a command when Orbit's question about it can't come up (mind.guards)
  local v; v=$("$(claude_cli)" --version 2>/dev/null </dev/null | grep -oE '^[0-9]+\.[0-9]+\.[0-9]+') || return 1
  autoload -Uz is-at-least; ! is-at-least 2.1.295 "$v"
}
signed_in() {       # Claude Code can be there without an account, so it is asked; no answer in 12 seconds counts as no
  local c; c=$(claude_cli) || return 1
  env -u ANTHROPIC_API_KEY -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT perl -e 'alarm 12; exec @ARGV' "$c" auth status 2>/dev/null </dev/null | grep -qE '"loggedIn": *true'
}

fetched() {         # KB of Orbit's voices, engines and models that are already on this Mac, finished or half
  local hub=${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub} p all; all=($data/voices $data/localmind $data/tts-venv $data/ears-venv $data/python $here/.venv)
  for p in $(sed -nE 's/^[A-Z_]+ = Part\("[^"]*", "([^"\/ ]+\/[^"\/ ]+)".*/\1/p' "$here/model_versions.py" 2>/dev/null); do all+=$hub/models--${p//\//--}; done
  all=($^all(N)); (( $#all )) && du -skc $all 2>/dev/null | awk 'END {print $1}' || print 0
}
room() { print $(( $(df -k "$HOME" | awk 'NR==2 {print $4}') / 1000000 )) }        # GB free
if (( account )); then      # is the sign-in still open? Asked first: whoever finishes in between then counts as signed in, not as stopped
  claude=0 account=0 signing=0
  pgrep -qf '/sign-in\.command' && signing=1
  has_claude && claude=1
  signed_in && account=1
  print -- "claude=$claude account=$account signing=$signing"
  exit 0
fi
if (( look )); then
  claude=0 account=0 obsidian=0
  [[ -d /Applications/Obsidian.app || -d ~/Applications/Obsidian.app ]] && obsidian=1
  has_claude && claude=1
  signed_in && account=1
  print -- "chip=$(uname -m) macos=${$(sw_vers -productVersion)%%.*} claude=$claude account=$account obsidian=$obsidian free=$(room) here=$(( $(fetched) / 1000000 ))"
  exit 0
fi
if (( sign )); then
  "$here/.venv/bin/python" -c 'import sys; sys.path.insert(0, sys.argv[1]); import first_run as f, connections; c = f.find_cli(); f.open_sign_in(c) if c else connections._sign_in(fresh=True)' "$here"
  exit
fi
# One setup at a time: two would throw away each other's half finished folders. The lock goes with this program, however it ends.
mkdir -p "$data" && chmod 700 "$data"; : >> "$data/setup.lock"
zmodload zsh/system 2>/dev/null && { zsystem flock -t 0 "$data/setup.lock" 2>/dev/null || fail "Orbit is already being set up. Let it finish, then try again." }
# Stopped from the window or with ctrl-C: what it started stops too, or it would go on downloading with nobody watching.
setopt traps_async
below() { local p; for p in $(pgrep -P $1); do below $p; print -- $p; done; return 0 }
stopped() {
  trap '' INT TERM HUP; kill $(below $$) 2>/dev/null || true       # nothing left to stop is no reason to end here
  # $here is gone when the stop came right after the two folders changed places
  if (( taken )) || [[ ! -d $here ]]; then "$python" -I "${here%.new}/update.py" back --quiet >> "${here%.new}/setup.log" 2>&1; fi
  exit 130
}
trap stopped INT TERM HUP
: > "$log"
print -- "\n  ${b}Orbit${n}\n  ${d}Talk to your Mac. Orbit gets it done.${n}\n"

# ---- what this Mac needs first ----
[[ $(uname -s) == Darwin && $(sysctl -n hw.optional.arm64 2>/dev/null) == 1 ]] || fail "Orbit needs a Mac with Apple silicon (M1 or newer)."
(( ${$(sw_vers -productVersion)%%.*} >= 26 )) || fail "Orbit needs macOS 26 or later. You can update in System Settings > General > Software Update."
good "macOS $(sw_vers -productVersion) on $(sysctl -n machdep.cpu.brand_string)"
if [[ ! -f $data/voices/english/model.safetensors ]]; then       # the first time: said now, not after an hour. Later install.py knows exactly what it needs
  need=$(( 12 - $(fetched) / 1000000 )) free=$(room)
  (( free >= need )) || fail "Orbit needs $need GB of free space to set itself up, 15 with the Arabic voice; $free GB are free."
fi
ready_made() { [[ -x $here/native/orbit-ear && -x $here/native/orbit-hear && -x $here/native/orbit-chat && -x $here/native/libspeexdsp.dylib && -x $here/app/launcher ]] }
if (( ! window )) || ! ready_made; then
  xcrun --find swiftc >/dev/null 2>&1 || {        # only a copy from git has to build its helpers
    xcode-select --install 2>/dev/null || true
    fail "Apple's Command Line Tools are missing. Finish the window that just opened, then run ./setup.sh again. Install Orbit, the setup window, works without them."
  }
fi
if ! runs "$python"; then step "Python" own_python; fi
# An open Orbit would go on with the old code and lose files it has not read yet, so it is closed, if the user agrees. Then the user's data is copied, before
# anything changes. The last line says what can't be done, "Orbit is open" for instance; the setup window knows these words.
"$python" -I "$here/update.py" look >> "$log" 2>&1 || true          # what there was before, what stays and what goes
{ why=$( { "$python" -I "$here/update.py" before } 2>&1 >&3 ) } 3>&1 || { print -r -- "$why" >> "$log"; fail "${why##*$'\n'}" }
if ! has_claude && yes_to "Claude Code is missing. Orbit thinks with it. Install it now?"; then
  without="Claude Code could not be installed now. Orbit works without it for simple things, and offers it again."
  step "Claude Code" zsh -c 'set -o pipefail; curl -fsSL https://claude.ai/install.sh | bash'
  without=
fi
if has_claude && old_claude; then
  if (( person )) && yes_to "Your Claude Code is an older one. With a newer one Orbit's safety questions can't be skipped. Update it now?"; then
    without="Claude Code could not be updated now. Orbit works with it; run claude update another time."
    step "Claude Code" "$(claude_cli)" update
    without=
  else print -- "  ${c}!${n} Your Claude Code is an older one. Run claude update when you can: with a newer one Orbit's safety questions can't be skipped."; fi
fi
if signed_in; then good "Claude Code, signed in"; elif has_claude; then good "Claude Code. No account yet: Orbit asks you to sign in when it opens"; else print -- "  ${c}!${n} Claude Code is missing. Until it is there, Orbit only does simple things: https://claude.com/claude-code"; fi
voices=$data/voices
if [[ -z $voice && ! -f $voices/saudi/model/t3.safetensors && ! -e $voices/english-only ]] && (( person )); then      # asked once
  if asks_for "Will you also speak Arabic with Orbit? The Arabic voice is 2 GB more."; then voice=--arabic; else voice=--english; fi
fi
size=10; [[ $voice == --english || ( -z $voice && -e $voices/english-only ) ]] && size=8
if (( person && ! notes )) && ! system_profiler SPAudioDataType 2>/dev/null | grep -qiE 'blackhole|loopback|vb-cable|soundflower'; then
  yes_to "Should Orbit be able to send voice messages in WhatsApp? This adds BlackHole, a free sound driver; your Mac asks for its password once." && notes=1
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

# ---- the one thing that needs the Mac's password: asked now, while somebody is here ----
(( notes )) && now "Voice messages"
if (( notes )); then ORBIT_HOME=$data "$python" -I "$here/cable.py" || later "Voice messages are not set up." "Try again later with ./setup.sh --voice-notes"; fi

# ---- the long part, nothing to answer ----
print -- "\n  ${d}The first time, this downloads about $size GB. You can leave it alone; your Mac stays awake.${n}\n"
caffeinate -i -w $$ &!
venv() { { own_room || "$python" -m venv --clear "$here/.venv" } &&
  { "$here/.venv/bin/python" -m pip --version || "$python" -m venv --clear "$here/.venv" } &&       # stopped while it was made: there, but without pip
  "$here/.venv/bin/python" -m pip install --disable-pip-version-check --prefer-binary -r "$here/requirements.txt" -c "$here/constraints.txt" &&
  "$here/.venv/bin/python" -m pip install --disable-pip-version-check --no-deps mlx-whisper==0.4.3 }       # it asks for PyTorch (700 MB) and never uses it here
helpers() {
  if (( window )) && ready_made; then codesign --verify "$here/native/orbit-ear" "$here/native/orbit-hear" "$here/native/orbit-chat" "$here/native/libspeexdsp.dylib" "$here/app/launcher"
  else "$here/.venv/bin/python" "$here/app/helpers.py"; fi
}
step "Python packages" venv
ffmpeg() { local f; f=$("$here/.venv/bin/python" -c "import imageio_ffmpeg as i; print(i.get_ffmpeg_exe())") && ln -sf "${f/#$here\/.venv/..}" "$here/.venv/bin/ffmpeg" && "$here/.venv/bin/ffmpeg" -version }
step "Sound and video tool (ffmpeg)" ffmpeg
step "Microphone and speech helpers" helpers
step "A first try of the new code" "$here/.venv/bin/python" -I -B "$here/update.py" starts
now "Voices and speech models"
models() {
  if (( window )); then "$here/.venv/bin/python" -u "$here/install.py" $voice 2>&1 | tee -a "$log"; return $pipestatus[1]; fi
  "$here/.venv/bin/python" "$here/install.py" $voice
}
if (( window )); then          # a long download on a shaky line: two more tries before anybody has to do something
  again() { ! tail -5 "$log" | grep -q 'GB are free' && print -- "  The connection broke. Trying again" && sleep $1 && models }        # a full disk doesn't get better by trying
  models || again 5 || again 20 ||
    fail "The voices are not complete yet. $(reason)"
else models || fail "The voices are not complete yet. Run ./setup.sh again to continue from here."; fi
good "Voices and speech models"
if [[ $here == *.new && -f $here/.orbit-folder ]]; then       # from the setup window. Until here the Orbit that was there lies untouched in its place; now the two change places
  there=$("$python" -I "$here/update.py" take 2>> "$log") || fail "The new Orbit could not be put in its place. $(reason)"
  here=$there log=$there/setup.log taken=1
fi
step "Orbit app" "$here/.venv/bin/python" -I "$here/update.py" app
taken=0 app=$(tail -1 "$log")
if (( ! window )) && [[ $(tail -2 "$log" | head -1) == changed ]]; then print -- "  ${c}!${n} This is a new Orbit.app, and macOS gives a new app no permissions. It asks again for the microphone, the screen and the keys."; fi
(( art )) && now "Picture maker"
if (( art )); then "$here/.venv/bin/python" "$here/install.py" --pictures || later "The picture maker is not complete." "Continue later with ./setup.sh --pictures"; fi
if (( ! team )) && "$python" -I "$here/update.py" stray; then team=1; fi         # Claude Code still calls an Orbit whose folder is gone: it gets this one
has_claude || team=0
(( team )) && now "Connection to Claude Code"
if (( team )); then
  if (( window )); then
    said=$("$here/.venv/bin/python" "$here/connect.py" 2>&1) || if [[ $said == *"another Orbit"* ]]; then print -- "  ! Claude Code already works with another Orbit. I left that as it is."; else print -r -- "$said" >> "$log"; later "Claude Code is not connected yet."; fi
  else "$here/.venv/bin/python" "$here/connect.py" > >(sed "s/^/  /") || later "Claude Code is not connected yet." "Try again later with ./setup.sh --claude"; fi
fi
(( brain )) && now "Memory and brain in Obsidian"
if (( brain )); then "$here/.venv/bin/python" "$here/install.py" --obsidian || later "Obsidian could not be set up, so the memory is in Orbit's own folder." "Try again later with ./setup.sh --obsidian"; fi

# ---- is everything right? ----
print -- "\n  Looking at everything once more. This takes up to a minute."
said=$("$here/.venv/bin/python" -I "$here/update.py" check 2>> "$log") && bad=0 || bad=1
print -r -- "$said" >> "$log"
"$python" -I "$here/update.py" done ${bad:#0} || true
if (( ! window )); then print -r -- "$said"
elif (( bad )); then print -r -- "  ${said##*$'\n'}"; fi         # the window shows one line, the log has them all

# ---- hello ----
(( window )) && print -- "@app $app"
print -- "\n  ${b}Orbit is ready.${n} From now on, open it like any app: $app\n"
if [[ $app != /Applications/* && -e /Applications/Orbit.app ]]; then
  print -- "  ${c}!${n} Another Orbit is in /Applications. It was left as it is. Quit it before you open this one.\n"
elif (( person )); then
  print -- "  Opening Orbit. macOS will ask what it may use, then just talk.\n"
  open "$app"
fi
