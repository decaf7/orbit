"""Lets Claude Code and Orbit work together: Claude Code gets the tools in crew_mcp.py (ask Orbit, talk to it, share a job list), and what
is asked in Orbit's own folder shows up in their shared chat (crew_hook.py). setup.sh asks before it runs this.

.venv/bin/python connect.py            connects them; a connection that belongs to another Orbit is left alone
.venv/bin/python connect.py --remove   takes it out again
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from first_run import find_cli
from options import WORKDIR

HERE = Path(__file__).resolve().parent
PYTHON = str(HERE / ".venv/bin/python")
SERVER = [PYTHON, str(HERE / "crew_mcp.py")]
HOOKS = WORKDIR / ".claude/settings.local.json"         # only for Claude Code started in Orbit's folder


def connected() -> list[str]:
    """The command Claude Code reaches an Orbit with now; empty when there is none."""
    place = Path(os.environ["CLAUDE_CONFIG_DIR"]) / ".claude.json" if os.environ.get("CLAUDE_CONFIG_DIR") else Path.home() / ".claude.json"
    try:
        s = json.loads(place.read_text()).get("mcpServers", {}).get("orbit")
    except (OSError, ValueError):
        return []
    return [s.get("command", "?"), *s.get("args", [])] if s else []


def gone(server: list[str]) -> bool:
    """That Orbit was moved or deleted: nobody can use this connection any more. A disk that is only not plugged in doesn't count."""
    return server[-1].endswith("/crew_mcp.py") and not server[-1].startswith("/Volumes/") and not Path(server[-1]).exists()


def hooks() -> dict:
    run = f"'{PYTHON}' -I '{HERE / 'crew_hook.py'}'"
    say = lambda secs: {"hooks": [{"type": "command", "command": run, "timeout": secs}]}
    wait = {"hooks": [{"type": "command", "command": run + " --wait", "asyncRewake": True, "timeout": 86400}]}
    return {"UserPromptSubmit": [say(10)], "PostToolUse": [say(10)], "Stop": [say(40), wait], "SessionStart": [wait]}


def write_hooks(on: bool) -> None:
    """Ours in or out; everything else in the file stays."""
    try:
        d = json.loads(HOOKS.read_text())
    except FileNotFoundError:
        d = {}
    have = d.setdefault("hooks", {})
    for event, ours in hooks().items():
        rest = [h for h in have.get(event, []) if "crew_hook.py" not in json.dumps(h)]
        have[event] = rest + (ours if on else [])
        if not have[event]:
            del have[event]
    HOOKS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = HOOKS.resolve()                               # it may be a link into his own settings folder
    part = file.with_suffix(".part")
    part.write_text(json.dumps(d, indent=2, ensure_ascii=False))
    if file.exists():
        part.chmod(file.stat().st_mode & 0o777)
    part.replace(file)


def main() -> None:
    off, now = "--remove" in sys.argv, connected()
    if now and now != SERVER and not gone(now):
        raise SystemExit("Claude Code already works with another Orbit. That was left as it is.")
    if not (cli := find_cli()):
        raise SystemExit("Claude Code is not here yet. Install it, then run ./setup.sh --claude")
    if now and (off or now != SERVER):
        subprocess.run([cli, "mcp", "remove", "--scope", "user", "orbit"], check=True, stdout=subprocess.DEVNULL)
        now = []
    if not off and not now:
        subprocess.run([cli, "mcp", "add", "--scope", "user", "orbit", "--", *SERVER], check=True, stdout=subprocess.DEVNULL)
    write_hooks(not off)
    print("Claude Code and Orbit are no longer connected." if off else "Claude Code and Orbit can work together.")


if __name__ == "__main__":
    main()
