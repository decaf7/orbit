"""Claude Code runs this before each shell command and each page it fetches (PreToolUse). It stays quiet about harmless ones; the others need a click on Allow.

What it can't read it refuses: a command nobody could judge must not slip through. That goes for its own mistakes too: Claude Code runs a command
whose check broke down or took too long, so nothing in here may end without an answer.
"""
from __future__ import annotations

import json
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import safety  # noqa: E402

YES = "The user pressed Allow."
STOP = "Don't try it again, and don't reach the same thing another way, with another tool or a script either. Leave this step out, do what is left, and say in one sentence "
NO = f"The user did not allow this command. {STOP}what was not done."
NO_ANSWER = f"Nobody answered the question on the screen, so this command was not run; the user may be away from the Mac. {STOP}which step waits for their Allow."
UNREADABLE = f"This command could not be checked, so it was not run. {STOP}what was not done."
NEVER = {"sudo", "dd", "mkfs", "diskutil", "shutdown", "reboot", "halt", "csrutil"}         # mind.NEVER: Claude Code refuses these also after an Allow, so a question would be for nothing
HIS_STEP = f"You may never run {{}}, and an Allow would not change that. {STOP}that this step is for the user, and how they do it."
JUDGING = 4.0       # seconds for the rules themselves; nearly every command needs a thousandth of one. After that he is asked
LAST = 80.0         # Claude Code waits 90: before it gives up on this program, the answer is no


LONG = "too long to be checked"


class TooLong(BaseException):
    """Not an Exception: nothing on the way may swallow it."""


def _late(*_) -> None:
    raise TooLong


def _risky(command: str, folder: str = "", page: bool = False) -> str:
    """Why this is one to ask about, or "". A very long command built for it keeps the rules busy for minutes. What can't be judged in time is one to ask about."""
    signal.setitimer(signal.ITIMER_REAL, JUDGING)
    try:
        if page:
            return safety.tells(command)                # a page that is fetched reads what stands in its address
        if safety.needs_confirm(command):
            return safety.why(command) or "may change something"
        return safety.script_why(command, folder)       # a script is judged by what is in it
    except TooLong:
        return LONG
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def verdict(raw: str) -> tuple[str, str] | None:
    """(decision, reason), or None when there is nothing to say."""
    try:
        call = json.loads(raw)
        page = call.get("tool_name") == "WebFetch"
        command = call["tool_input"].get("url" if page else "command") or ""
        risky = _risky(command, str(call.get("cwd") or ""), page)
    except Exception:  # noqa: BLE001 - whatever it was: not checked is not allowed
        _note("could not be read", False, False)
        return "deny", UNREADABLE
    if not risky:
        return None
    if not page and risky != LONG and (never := next((w[0] for p in safety._parts(command) if (w := safety._words(p)) and w[0] in NEVER), "")):
        _note(risky, False, False)
        return "deny", HIS_STEP.format(never)
    short = command if len(command) <= 290 else f"{command[:140]}\n[… {len(command) - 280} more letters …]\n{command[-140:]}"
    question = f"Orbit wants to run this. It is {LONG}:\n\n{short}" if risky == LONG else safety.ask_address(command) if page else safety.question(command, risky)
    signal.setitimer(signal.ITIMER_REAL, LAST - 2 * JUDGING)
    yes = safety.ask_user(question)
    signal.setitimer(signal.ITIMER_REAL, 0)
    _note(risky, True, yes)
    return ("allow", YES) if yes else ("deny", NO_ANSWER if safety.late[0] else NO)


def _note(why: str, asked: bool, yes: bool) -> None:
    """One line for him in guarded.jsonl: the kind, never the command. What comes of an allowed one isn't known here."""
    try:
        import guarded                  # only now: the harmless ones, nearly all, don't wait for it
        guarded.write(guarded.kind(why), asked, "allowed" if yes else "refused", "not known" if yes else "not done")
    except Exception:  # noqa: BLE001 - a line that could not be written must not decide anything
        pass


def answer() -> tuple[str, str] | None:
    try:
        signal.signal(signal.SIGALRM, _late)
        return verdict(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except BaseException:  # noqa: BLE001 - also "too long" and "stopped": no answer from here would let the command run
        return "deny", UNREADABLE


if __name__ == "__main__":
    if found := answer():
        decision, reason = found
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                          "permissionDecisionReason": reason}}, sys.stdout)
