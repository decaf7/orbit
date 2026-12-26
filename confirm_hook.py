"""Claude Code runs this before each shell command (PreToolUse). It stays quiet about harmless ones; the others need a click on Allow.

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
NO = "The user did not allow this command. Don't try it again or work around it; ask what they would like instead."
UNREADABLE = "This command could not be checked, so it was not run."
JUDGING = 4.0       # seconds for the rules themselves; nearly every command needs a thousandth of one. After that he is asked
LAST = 80.0         # Claude Code waits 90: before it gives up on this program, the answer is no


class TooLong(BaseException):
    """Not an Exception: nothing on the way may swallow it."""


def _late(*_) -> None:
    raise TooLong


def _risky(command: str) -> bool:
    """A very long command built for it keeps the rules busy for minutes. What can't be judged in time is one to ask about."""
    signal.setitimer(signal.ITIMER_REAL, JUDGING)
    try:
        return safety.needs_confirm(command)
    except TooLong:
        return True
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def _said(what, otherwise: str) -> str:
    signal.setitimer(signal.ITIMER_REAL, JUDGING)
    try:
        return what()
    except TooLong:
        return otherwise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def verdict(raw: str) -> tuple[str, str] | None:
    """(decision, reason), or None when there is nothing to say."""
    try:
        command = json.loads(raw)["tool_input"].get("command") or ""
        risky = _risky(command)
    except Exception:  # noqa: BLE001 - whatever it was: not checked is not allowed
        _note("could not be read", False, False)
        return "deny", UNREADABLE
    if not risky:
        return None
    short = command if len(command) <= 290 else f"{command[:140]}\n[… {len(command) - 280} more letters …]\n{command[-140:]}"
    question = _said(lambda: safety.question(command), f"Orbit wants to run this. It is too long to be checked:\n\n{short}")
    signal.setitimer(signal.ITIMER_REAL, LAST - 2 * JUDGING)
    yes = safety.ask_user(question)
    signal.setitimer(signal.ITIMER_REAL, 0)
    _note(_said(lambda: safety.why(command), "too long to be checked"), True, yes)
    return ("allow", YES) if yes else ("deny", NO)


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
