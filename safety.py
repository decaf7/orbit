"""Which shell commands wait for the user's yes, and the window that asks for it.

A command is judged by the words in it, wherever they stand: hidden behind a path, a pipe or quotes they still count. Asking once too
often is a nuisance, asking once too little can cost a file, so every doubt is settled by asking. No answer is a no.
"""
from __future__ import annotations

import os
import re
import subprocess

GROUPS = {
    "removes or moves files": "rm rmdir mv trash delete",
    "changes who may do what": "sudo chmod chown csrutil security",
    "writes to a disk directly": "dd mkfs diskutil",
    "ends programs or the session": "kill killall pkill launchctl shutdown reboot halt",
    "reaches somebody else": "send",
}
ALONE = frozenset(w for words in GROUPS.values() for w in words.split())
TOGETHER = {"git": {"push", "reset"}, "defaults": {"delete"}}        # harmless programs with a few verbs that are not
DOWNLOADERS, SHELLS = {"curl", "wget"}, {"sh", "bash", "zsh"}
SPOKEN = ("delete", "send", "restart", "shut down", "log out", "empty trash", "do shell script")      # AppleScript's own verbs
WAIT = 45       # seconds the question stays on the screen
ASK = """on run {question, patience}
set answer to display dialog question with title "Orbit" buttons {"Cancel", "Allow"} default button "Cancel" cancel button "Cancel" giving up after (patience as integer)
if gave up of answer then return "late"
return button returned of answer
end run"""


def _writes_outside(command: str) -> bool:
    """Output sent to an absolute path. Only /dev/null is nobody's file."""
    targets = (rest.lstrip() for rest in command.split(">")[1:])
    return any(t.startswith("/") and not t.startswith("/dev/null") for t in targets)


def needs_confirm(command: str) -> bool:
    words = re.findall(r"\w+", command)
    have = set(words)
    if have & ALONE or _writes_outside(command):
        return True
    if any(verbs & set(words[words.index(program) + 1:]) for program, verbs in TOGETHER.items() if program in have):
        return True
    if any(d in command for d in DOWNLOADERS):       # what was just fetched must not be run unseen
        for part in command.split("|")[1:]:
            if part.lstrip().startswith(tuple(SHELLS)) or SHELLS & set(re.findall(r"\w+", part)):
                return True
    if "osascript" in command:
        flat = " " + " ".join(w.lower() for w in words) + " "
        return any(f" {verb} " in flat for verb in SPOKEN)
    return False


def ask_user(question: str) -> bool:
    """True only when Allow was pressed. The question travels as an argument, so nothing in it can become script."""
    if os.environ.get("ORBIT_AUTODENY"):       # tests: no window, and the answer is no
        return False
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", ASK, question[:400], str(WAIT)],
                              capture_output=True, text=True, timeout=WAIT + 15)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0 and done.stdout.strip() == "Allow"
