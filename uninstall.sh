#!/bin/zsh
# Takes Orbit off this Mac. It asks first, and what it removes goes to the Trash: until you empty it, you can put it all back.
#   ./uninstall.sh
# Another Orbit on this Mac, made from another folder, stays as it is, and so does the data both of them use.
set -eu
here=${0:A:h}
data=${${ORBIT_HOME:-$HOME/.orbit}:a}
asks_for() { local a=; read "a?  $1 [y/N] " || true; [[ $a == [Yy]* ]] }        # no answer is a no
size() { du -shc -- "$@" 2>/dev/null | tail -1 | cut -f1 | tr -d ' ' }

main() {
  local app name other= apps=() gone=()
  [[ -f $here/main.py && -f $here/setup.sh && $here != $HOME ]] || { print -u2 -- "  This is not Orbit's folder, so nothing was touched."; exit 1 }
  local py=$data/python/bin/python3
  if [[ -x $py && -f $here/update.py ]]; then "$py" -I "$here/update.py" close || exit 1; fi      # asks, closes an open Orbit, and ends what a crashed one left running
  local running="$(ps -Axo command=)"
  if [[ $running == *"$here/overlay.py"* || $running == *"$here/mouth_server.py"* ]]; then print -u2 -- "  Orbit is open. Quit it from its menu first, then run this again."; exit 1; fi
  for app in /Applications/Orbit.app ~/Applications/Orbit.app; do
    [[ -d $app ]] || continue
    if [[ $(plutil -extract OrbitFolder raw "$app/Contents/Info.plist" 2>/dev/null) == $here ]]; then apps+=$app; else other=$app; fi
  done
  gone=($apps)
  if [[ -n $other ]]; then print -- "\n  $other belongs to another Orbit. It stays, and so does $data."
  elif [[ -d $data ]]; then
    for name in voices localmind tts-venv ears-venv python turn vad art; do [[ -e $data/$name ]] && gone+=$data/$name; done
  fi
  gone+=$here
  for name in $here.before $here.new; do [[ -f $name/.orbit-folder ]] && gone+=$name; done        # the version before, and one that is not finished
  print -- "\n  These go to the Trash ($(size $gone)):\n"
  print -l -- "    "$^gone
  print
  asks_for "Remove Orbit?" || { print -- "  Nothing was changed."; exit 0 }
  if [[ -z $other && -d $data ]] && asks_for "Also what Orbit remembers about you, your settings and its log ($data)? Without it, a new Orbit starts from zero."; then
    gone=($apps $data $here)
  fi
  if grep -qsF "$here/crew_mcp.py" ~/.claude.json; then
    "$here/.venv/bin/python" "$here/connect.py" --remove || print -- "  Claude Code still knows Orbit. To take it out: claude mcp remove --scope user orbit"
  fi
  /usr/bin/trash -s $gone || { print -u2 -- "  Not everything could be moved. What is left is still in its place."; exit 1 }
  print -- "\n  Orbit is in the Trash. To get it back, choose Put Back there."
  print -- "  Three things are yours to decide:"
  print -- "    - Speech models are in ~/.cache/huggingface, where other programs keep theirs too."
  print -- "    - System Settings may still show Orbit under Privacy & Security and under Login Items: take it out of the lists there."
  print -- "    - BlackHole, Claude Code and Obsidian stay, with your notes in Obsidian.\n"
}
main; exit
