"""PreToolUse hook: no home-made typing scripts.

What this prevents: for 50 form questions she wrote a shell script that pressed keys through System Events, let it run blind for 75 seconds, and
every question landed on the one before. do_steps types, sees after every step what came of it, stops at the first miss, and his word
"stop" ends it. A script has none of that. One single key press is let through; this only ever refuses, it never allows anything."""
import json
import re
import sys
from pathlib import Path

KEYS = re.compile(r"\bkeystroke\b|\bkey code\b|\bCGEventCreateKeyboardEvent\b|\bcliclick\b[^\n]*\b(?:t|kp|kd):|\bpyautogui\b|\bpynput\b", re.I)
LOOP = re.compile(r"\b(?:for|while|until|repeat|foreach)\b", re.I)
WHY = ("Not run: a script that types by itself works blind, and the texts land on top of each other. Use do_steps: for each item press the button that adds it, "
       "type into its field; first ONE item and look at the live view, then about five per call.")

LOOKS = re.compile(r"\bpgrep\b[^|;&\n]*\bclaude\b", re.I)
SELF = ("Not run: pgrep finds your own mind, which is a claude process too, so it always says that Claude Code is open. A window with Claude Code is there only if "
        "this prints something: ps -axo tty=,comm= | grep -E '^ttys.*claude$'")


def blind(tool: str, given: dict) -> bool:
    text = str(given.get("command") or given.get("content") or given.get("new_string") or "")
    n = len(KEYS.findall(text))
    return bool(n and (n > 2 or LOOP.search(text) or tool != "Bash"))


def main() -> None:
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return
    if blind(str(d.get("tool_name")), d.get("tool_input") or {}):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": WHY}}))
    elif d.get("tool_name") == "Bash" and LOOKS.search(str((d.get("tool_input") or {}).get("command"))):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": SELF}}))
    elif d.get("tool_name") == "Bash" and "claude" in str((d.get("tool_input") or {}).get("command")):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import crew_hook                     # she may be starting Claude Code with a question: it belongs in their chat
        crew_hook.sent(d["tool_input"]["command"], command=True)


if __name__ == "__main__":
    main()
