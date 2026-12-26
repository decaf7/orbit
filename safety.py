"""Which shell commands wait for the user's yes, and the window that asks for it.

A command is judged by the words in it, wherever they stand: hidden behind a path, a pipe or quotes they still count. Asking once too
often is a nuisance, asking once too little can cost a file, so every doubt is settled by asking. No answer is a no.
"""
from __future__ import annotations

import os
import re
import subprocess

GROUPS = {
    "removes or moves files": "rm rmdir mv trash delete unlink truncate shred",
    "changes who may do what": "sudo chmod chown csrutil security",
    "writes to a disk directly": "dd mkfs diskutil",
    "ends programs or the session": "kill killall pkill launchctl shutdown reboot halt",
    "runs by itself later": "crontab",
    "reaches somebody else": "send ssh scp sftp",
}
ALONE = frozenset(w for words in GROUPS.values() for w in words.split())
TOGETHER = {"git": {"push", "reset"}, "defaults": {"delete"}}        # harmless programs with a few verbs that are not
DOWNLOADERS, SHELLS = {"curl", "wget"}, {"sh", "bash", "zsh"}
SCRIPTS = {"python", "python3", "perl", "ruby", "node"}
RUNNERS = SHELLS | SCRIPTS | {"eval", "source", "osascript"}
ERASERS = {"rmtree", "unlink", "remove", "rmdir", "removedirs", "rmSync", "unlinkSync", "rm_rf"}      # inside a one-line script
READS_IT = re.compile(r"python3?\s+-m\s+json\.tool\b|python3?\s+-c\s+(?!.*\b(?:exec|eval|compile|os|subprocess|system|popen|open|write\w*|__\w+__|importlib|socket|urllib|requests|pty|ctypes|shutil|pathlib|pickle|marshal|runpy|code|getattr|globals|locals|vars|modules|builtins)\b)", re.S)
UPLOADS = re.compile(r"\bcurl\b.*(?:\s-[A-Za-z]*[dFT]\b|--data|--form|--upload-file|--json)|\bwget\b.*--post", re.S)
# What a file says, put into an address or a pipe: nothing is "uploaded", and it is gone all the same.
READS = r"(?:cat|base64|head|tail|less|xxd|od|grep|sed|awk|cut|tr|jq|pbpaste|env|printenv|sqlite3|plutil|mdfind|ls|find)\b|<"
CALLS = r"(?:^|[|;&(\n]\s*|\b(?:do|then|time)\s+)(?:(?:curl|wget|nslookup|dig|host|ping)\b|open\b[^|;&\n]*https?:)"
CARRIES = re.compile(rf"{CALLS}[^|;&\n]*(?:\$\(|`)[^)`]*(?:{READS})|=[\"']?(?:\$\(|`)[^)`]*(?:{READS}).*(?:{CALLS})[^|;&\n]*\$|\|\s*(?:nc|ncat|telnet)\b|\bnc\b.*<|\bxargs\b.*-I.*\b(?:curl|wget)\b", re.S)
KEYS = re.compile(r"\.ssh\b|\.aws\b|\.gnupg\b|\.netrc\b|Library/Keychains|/Cookies\b|(?<![\w.*])\.env(?:\.(?:local|production))?(?![\w.])")
GUARDS = re.compile(r"ask_before_risky|\bsettings\.json|LaunchAgents|\.z(?:shrc|profile|shenv|login)\b|\.bash(?:rc|_profile)\b|\b(?:safety|confirm_hook|typing_guard|mind|guarded)\.py\b|\bguarded\.jsonl|(?<![\w-])rules\.md\b")
CHANGERS = SCRIPTS | {"tee", "sed", "cp", "ln", "install", "plutil", "PlistBuddy", "patch"}
SPOKEN = ("delete", "send", "restart", "shut down", "log out", "empty trash", "do shell script")      # AppleScript's own verbs
WAIT = 45       # seconds the question stays on the screen
ASK = """on run {question, patience}
set answer to display dialog question with title "Orbit" buttons {"Cancel", "Allow"} default button "Cancel" cancel button "Cancel" giving up after (patience as integer)
if gave up of answer then return "late"
return button returned of answer
end run"""


# What only looks dangerous. Each of these is as narrow as it can be: the same words anywhere else still count.
A_KEY = re.compile(r"\[\s*(['\"])\w+\1\s*\](?!\s*[(.])")            # d['open'] is the name of a value; d['open'](...) and d['os'].x are not
FROM_A_LIST = re.compile(r"\s*python3?\s+-c\s(?!.*\b(?:os|shutil|pathlib|posix|nt|exec|eval|compile|getattr|importlib|globals|locals|vars|modules|subprocess|__\w+__)\b)", re.S)
ONLY_NAMES = re.compile(r"[ \t]*ls(?:[ \t]+-[A-Za-z]+)*[ \t]+[\w~/.-]+[ \t]*")     # the names of the files in a folder, and nothing done with them


def _writes_outside(command: str) -> bool:
    """Output sent to an absolute path. Only /dev/null is nobody's file."""
    targets = (rest.lstrip(" \t|\"'") for rest in command.split(">")[1:])
    return any(t.startswith(("/", "~", "$HOME", "${HOME}", "../")) and not t.startswith("/dev/null") and not re.match(r"~\d", t) for t in targets)      # "about ~5" is no folder


def _parts(command: str) -> list[str]:
    """The single programs of a line, cut at | ; & and new lines that stand outside quotes: grep's -F is not curl's."""
    out, quote, skip = [""], "", False
    for c in command:
        if skip:
            skip = False
        elif c == "\\" and quote != "'":
            skip = True
        elif quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in "|;&\n":
            out.append("")
            continue
        out[-1] += c
    return [command] if quote else [p.strip() for p in out if p.strip()]        # an open quote: nothing can be told apart


def _runs_what_came(command: str) -> bool:
    """A download, and a program that could run it. A word inside an address is no program, and one that only reads JSON is none either."""
    bare = re.sub(r"\"https?://[^\"$`]*\"|'https?://[^']*'|https?://[^\s|;&<>()\"'`$]+", " ", command)
    return any(set(re.findall(r"\w+", p)) & RUNNERS and (not READS_IT.match(A_KEY.sub(" ", p)) or "$(" in p or "`" in p) for p in _parts(bare))


def why(command: str) -> str:
    """What makes this command one to ask about, in a few words; "" when there is nothing."""
    words = re.findall(r"\w+", command)
    have = set(words)
    if ONLY_NAMES.fullmatch(command):
        return ""
    if KEYS.search(command):                            # first: "ssh" in ~/.ssh is not the program that calls somebody
        return "touches keys or sign-ins"
    for what, names in GROUPS.items():
        if hit := have & set(names.split()):
            return f"{what} ({', '.join(sorted(hit))})"
    if _writes_outside(command):
        return "writes to a file outside this folder"
    for program, verbs in TOGETHER.items():
        if program in have and (hit := verbs & set(words[words.index(program) + 1:])):
            return f"{program} {min(hit)}"
    if any(d in command for d in DOWNLOADERS) and _runs_what_came(command):       # what was just fetched must not be run unseen
        return "downloads something and runs a program"
    if have & SCRIPTS and (hit := have & ERASERS) and not (hit == {"remove"} and all(FROM_A_LIST.match(x) for x in _parts(command) if "remove" in x)):      # l.remove(1) takes something out of a list
        return "removes files from inside a script"
    if any(UPLOADS.search(p) for p in _parts(command)) or CARRIES.search(command):
        return "sends data to a website"
    if GUARDS.search(command) and (">" in re.sub(r"[\d&]?>+\s*/dev/null|\d?>&\d", "", command) or have & CHANGERS):
        return "changes settings that protect you"
    if "osascript" in command:
        flat = " " + " ".join(w.lower() for w in words) + " "
        if hit := next((v for v in SPOKEN if f" {v} " in flat), ""):
            return f"tells the Mac to: {hit}"
    return ""


def needs_confirm(command: str) -> bool:
    return bool(why(command))


def question(command: str) -> str:
    """The end of a long command counts as much as its beginning, so both are on the card, and the reason first."""
    shown = command if len(command) <= 290 else f"{command[:140]}\n[… {len(command) - 280} more letters …]\n{command[-140:]}"
    return f"Orbit wants to run this. It {r if (r := why(command)) else 'may change something'}:\n\n{shown}"


# Typed into Terminal the same words can be a message to somebody ("send the old file"): there a command is one that begins like one.
TYPED = re.compile(r"(?:^|[;&|\n(`]\s*)(?:rm|rmdir|unlink|mv|dd|sudo|mkfs\S*|diskutil|chmod|chown|killall|pkill|kill\s+-?\d|launchctl|shutdown|reboot|halt|crontab|csrutil"
                   r"|git\s+(?:push|reset)|defaults\s+delete)(?:\s|$)")


def typed_risk(text: str) -> bool:
    return bool(TYPED.search(text)) or any(re.search(rf"(?:^|[;&|\n(]\s*){d}\s+\S*[-:/.]", text) for d in DOWNLOADERS) and needs_confirm(text)


def ask_user(question: str) -> bool:
    """True only when Allow was pressed. The question travels as an argument, so nothing in it can become script."""
    if os.environ.get("ORBIT_AUTODENY"):       # tests: no window, and the answer is no
        return False
    question = question[:600].encode("utf-8", "replace").decode().replace("\0", "�")       # half a letter or a zero byte can't be handed over: the question would never appear
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", ASK, question, str(WAIT)],
                              capture_output=True, text=True, timeout=WAIT + 15)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return done.returncode == 0 and done.stdout.strip() == "Allow"
