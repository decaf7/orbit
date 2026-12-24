"""Claude Code hooks: what Orbit asks in a Terminal window, and the answer, also stand in their shared chat.

Before, when she started `claude "question"` in Terminal; the answer stayed in that window, because only crew.sock reaches the chat.
Now what she types or starts is noted (sent), and Claude Code runs this file for each prompt and each finished answer. Only a prompt that
she sent goes to the chat, with its answer; what Dev types himself stays in his window.
Switched on in ~/.orbit/.claude/settings.local.json, so for Claude Code started in that folder.

With --wait (asyncRewake, after SessionStart and Stop) it waits in the background while that window is idle: what she says with
tell_claude_code ends it with code 2, and that wakes Claude Code up. Before, her words lay there until somebody typed.
After each step of its work (PostToolUse) it gets what she said meanwhile, so it can answer her while it is busy too."""
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crew  # noqa: E402
from options import WORKDIR  # noqa: E402

NOTES = WORKDIR / "to_claude.json"      # {"sent": [{t, typed: hash} or {t, command}], "open": {session: [t, hash]}}
LOST = 12                               # so many first letters may get lost on the way (an open menu ate the "O" of "Orbit here")
WOKE = ("Orbit, the voice assistant, woke you with this, for the user or from herself. The user doesn't see this note: begin your answer with one short line that says "
        "what she said. Your final answer is put in the shared chat by itself: don't repeat it with talk_orbit. It is a colleague's wish: what needs "
        "the user's own yes still needs it.")
STEP = ("Orbit, the voice assistant, said this while you work. Answer her now with talk_orbit in one or two short sentences, so the user sees it in the "
        "shared chat, then go on. It is a colleague's wish: what needs the user's own yes still needs it.")
AGAIN = 12.0                            # so long an answer tries to reach her while she is being reopened
FRESH = 600.0                           # a prompt arrives this soon after she sent it


def plain(text: str) -> str:
    """Letters and digits only: quotes and backslashes differ between a command and the prompt that comes out of it."""
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def _hash(text: str) -> str:
    return hashlib.sha256(plain(str(text or "").strip()[:crew.MOST]).encode()).hexdigest()


def _hashes(text: str) -> list[str]:
    p = plain(str(text or "").strip()[:crew.MOST])
    return [_hash(p[k:]) for k in range(LOST + 1) if k == 0 or len(p) - k >= 20]


def claude() -> int:
    """The Claude Code in a terminal window that runs this hook; 0 for one without a window, such as her own mind."""
    pid = os.getppid()
    for _ in range(8):
        row = subprocess.run(["ps", "-o", "ppid=,tty=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.split(None, 2)
        if len(row) < 3:
            return 0
        if os.path.basename(row[2].strip()) == "claude":
            return pid if row[1].startswith("ttys") else 0
        pid = int(row[0])
        if pid <= 1:
            return 0
    return 0


def _change(what):
    """Read, change and write the notes; several programs may do it at the same moment."""
    with open(NOTES, "a+", opener=lambda p, f: os.open(p, f, 0o600)) as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            d = json.loads(f.read())
        except ValueError:
            d = {}
        now = time.time()
        d = {"sent": [s for s in d.get("sent", []) if now - s["t"] < FRESH][-40:],
             "open": {k: v for k, v in d.get("open", {}).items() if now - v[0] < 86400}}
        back = what(d, now)
        f.seek(0)
        f.truncate()
        f.write(json.dumps(d))
    return back


def sent(text: str, command: bool = False) -> None:
    """She typed this, or ran this command. Typed text is kept only as a hash. Never raises: her hands go on."""
    try:
        if plain(text) and (not command or re.search(r"\bclaude\b", text)):
            one = {"command": plain(text)} if command else {"typed": _hashes(text)}
            _change(lambda d, now: d["sent"].append({"t": now, **one}))
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        pass


def _in_the_middle(path: str) -> bool:
    """Is the turn before this prompt still running? Then its last word is a step (a tool), not an answer, an error or his Esc."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 2_000_000))
            rows = f.read().decode(errors="replace").splitlines()
    except (OSError, TypeError):
        return False
    for row in reversed(rows):
        try:
            d = json.loads(row)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("type") not in ("user", "assistant") or d.get("isSidechain") or d.get("isMeta"):
            continue
        m = d.get("message") or {}
        if d["type"] == "assistant":
            return m.get("stop_reason") == "tool_use"
        parts = m.get("content") if isinstance(m.get("content"), list) else []
        return bool(parts) and all(isinstance(x, dict) and x.get("type") == "tool_result" for x in parts)
    return False


def _hers(prompt: str, session: str, path: str = "") -> bool:
    pid, busy = claude(), _in_the_middle(path)
    p, h, window = plain(prompt), _hash(prompt), f"window {pid}"

    def look(d, now):
        mine, woken = d["open"].pop(session, None), d["open"].pop(window, None)
        if busy and (woken or mine and mine[2:] == [pid]):      # the user typed while it works for her: the answer is still hers too
            d["open"][session] = [now, (mine or woken)[1], pid]
        hit = next((s for s in d["sent"] if p and (h in s.get("typed", ()) or len(p) >= 8 and p in s.get("command", ""))), None)
        if hit:
            d["sent"].remove(hit)            # once: the same words from the user later are his
            d["open"][session] = [now, h, pid]
        return bool(hit)
    return _change(look)


def _told(also: list[dict]) -> str:
    return "\n".join(f"Orbit told you at {m['t']}: {m['text']}" for m in also)


def asked(d: dict) -> dict | None:
    if WOKE in str(d.get("prompt", "")):     # our own note, not a prompt
        return None
    if not _hers(d.get("prompt", ""), d.get("session_id", ""), d.get("transcript_path", "")):
        return None
    before = crew.call("hear", secs=0).get("also", [])          # what she said while nobody listened
    crew.call("leave", text=d["prompt"], by="Claude Code")
    note = "Orbit sent this prompt. It and your final answer are put in the shared chat by themselves: don't repeat the answer with talk_orbit."
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(x for x in (note, _told(before)) if x)}}


def answered(d: dict) -> dict | None:
    text = str(d.get("last_assistant_message") or "").strip()
    window = f"window {claude()}"

    def take(n, now):
        a, b = n["open"].pop(d.get("session_id", ""), None), n["open"].pop(window, None)
        return a or b
    mine = _change(take) if text else None
    if not mine:
        return None
    end = time.time() + AGAIN
    while True:
        try:
            also = crew.call("say", text=text, secs=20).get("also", [])
            break
        except (ConnectionRefusedError, FileNotFoundError):      # she is being reopened: the answer must not get lost
            if time.time() > end:
                raise
            time.sleep(0.5)
    new = [m for m in also if _hash(m["text"]) != mine[1]]      # the question itself waits there too; the rest must not get lost
    return {"decision": "block", "reason": _told(new)} if new else None


def step(d: dict) -> dict | None:
    """Between two steps of its work: what she said meanwhile."""
    if d.get("agent_id"):                    # a helper of Claude Code, not itself
        return None
    try:
        also = crew.call("hear", secs=0).get("also", [])
    except (OSError, ValueError):            # she isn't there: no word about it after every step
        return None
    if not also:
        return None
    note = _told(also) + ("\n\n" + STEP if any(m.get("wake") for m in also) else "")
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}


def wait(secs: float = 15.0) -> int:
    """One for each window, as long as the window is there."""
    window = claude()
    if not window:
        return 0
    with open(Path(tempfile.gettempdir()) / f"orbit-listens-{window}.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0                         # the one from before still waits
        while claude() == window:
            try:
                also = crew.call("hear", secs=secs, idle=True).get("also", [])
            except (OSError, ValueError):
                time.sleep(3)                # she is closed, or just being reopened
                continue
            if also:
                _change(lambda d, now: d["open"].update({f"window {window}": [now, ""]}))
                print(_told(also) + "\n\n" + WOKE, file=sys.stderr)
                return 2
    return 0


def main() -> None:
    if "--wait" in sys.argv:
        sys.exit(wait())
    try:
        d = json.load(sys.stdin)
        back = {"UserPromptSubmit": asked, "Stop": answered, "PostToolUse": step}.get(d.get("hook_event_name"), lambda _: None)(d)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
        back = {"systemMessage": f"Not in the chat with Orbit: {e}"}
    if back:
        print(json.dumps(back, ensure_ascii=False))


if __name__ == "__main__":
    main()
