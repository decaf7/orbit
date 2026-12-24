"""Claude Code runs this before each shell command (PreToolUse). It stays quiet about harmless ones; the others need a click on Allow.

What it can't read it refuses: a command nobody could judge must not slip through.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import safety  # noqa: E402

YES = "The user pressed Allow."
NO = "The user did not allow this command. Don't try it again or work around it; ask what they would like instead."
UNREADABLE = "This command could not be checked, so it was not run."


def verdict(raw: str) -> tuple[str, str] | None:
    """(decision, reason), or None when there is nothing to say."""
    try:
        command = json.loads(raw)["tool_input"].get("command") or ""
        risky = safety.needs_confirm(command)
    except (ValueError, KeyError, TypeError, AttributeError):
        return "deny", UNREADABLE
    if not risky:
        return None
    return ("allow", YES) if safety.ask_user("Orbit wants to run this:\n\n" + command[:300]) else ("deny", NO)


if __name__ == "__main__":
    if answer := verdict(sys.stdin.read()):
        decision, reason = answer
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                          "permissionDecisionReason": reason}}, sys.stdout)
