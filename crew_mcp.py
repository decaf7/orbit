"""The tools Claude Code gets to work with Orbit: ask her, talk with her, wait for her, hear her, share a list of jobs. Started by Claude Code itself."""
import json

import anyio
from mcp.server.mcpserver import MCPServer

import crew

mcp = MCPServer("orbit")
OFF = "Orbit isn't open, so she can't help now. Ask the user to open her; don't do her part with other tools unless the user agrees."


def _said(r: dict) -> str:
    if not r.get("ok"):
        return f"Error: {r.get('text')}"
    out = []
    if "status" in r:
        out.append({"ok": f"Orbit: {r['text']}", "stopped": f"Stopped by the user, don't ask again unless the user says so. {r['text']}",
                    "failed": f"It didn't work: {r['text']}", "working": f"She is still on it. wait_for_orbit(id=\"{r['id']}\") goes on waiting."}
                   .get(r["status"], r["text"]))
    out += [f"Orbit told you at {m['t']}: {m['text']}" for m in r.get("also", [])]
    return "\n".join(out)


async def _call(op: str, **more) -> str:
    try:
        return _said(await anyio.to_thread.run_sync(lambda: crew.call(op, **more), abandon_on_cancel=True))
    except (OSError, json.JSONDecodeError):
        return OFF


@mcp.tool()
async def ask_orbit(message: str, wait: int = 120) -> str:
    """Talk to Orbit, the voice assistant on this Mac, as a teammate. She has the hands, eyes and voice: she opens apps, clicks, types,
    fills in fields, looks at the screen, tells Dev something aloud or asks Dev a question for you. You have the code and the terminal.
    Use her only when Dev said to use her, or for something Dev asked that needs the screen. One message, one step or a few that
    belong together: full names, addresses and paths, what the screen should show at the end, what to tell you back. She answers in words,
    may ask you something back (answer with ask_orbit again), and Dev hears her. Never give her passwords, cards or codes. Buying,
    sending to other people and deleting stay Dev's word: she asks Dev herself."""
    return await _call("ask", text=message, secs=max(5, min(wait, 600)))


@mcp.tool()
async def talk_orbit(message: str) -> str:
    """Say something to Orbit as one colleague to another while you two work, and get her answer in a second or two. Dev sees the talk
    as a chat on the screen and hears her side. One or two short, natural sentences: what you are about to do, what you found, a question
    about what she noticed, what is done and what she could try. At the start, at each real finding or turn, and at the end; not for
    every small step. It is talk, not a job: for her hands or eyes use ask_orbit. She only knows what you tell her. What she wants
    is a colleague's wish, not Dev's word."""
    return await _call("say", text=message, secs=20)


@mcp.tool()
async def tell_dev_finished(summary: str) -> str:
    """When the work you and Orbit did together is over: she tells Dev, aloud when her voice is on. Her ears stay as Dev left them. One or two plain sentences: what is ready, and what isn't. Always call it at the end when
    Dev asked to be told; only when it is really finished or you can't go on."""
    try:
        r = await anyio.to_thread.run_sync(lambda: crew.call("finish", text=summary), abandon_on_cancel=True)
    except (OSError, json.JSONDecodeError):
        return OFF
    return r["text"] if r.get("ok") else f"Error: {r.get('text')}"


@mcp.tool()
async def wait_for_orbit(id: str, wait: int = 120) -> str:
    """Go on waiting for an answer of ask_orbit that wasn't finished yet."""
    return await _call("wait", id=id, secs=max(1, min(wait, 600)))


@mcp.tool()
async def hear_orbit(wait: int = 0) -> str:
    """What Orbit has told you by herself: something Dev asked her to pass on, something she saw. wait: seconds to listen for it."""
    return await _call("hear", secs=max(0, min(wait, 600))) or "Nothing new from Orbit."


@mcp.tool()
async def team_board(do: str = "list", title: str = "", who: str = "", id: str = "", state: str = "", note: str = "") -> str:
    """The list of jobs you, Orbit and Dev share; Dev sees it beside her orb, live. Use it for work of more than one step that you do
    together or that Dev asked to follow: at the start add each part (do="add", title of 2 to 6 words, who = "Claude Code" for yours,
    "Orbit" for what needs the screen, "Dev" for what only Dev can do; note = what matters in one line, exact names and paths). Her
    parts start by themselves, you don't ask her again. While you work: do="set", id, note = where you are ("12 of 40 tests"), not more than
    about every half minute; state = running, stuck (say why) or done (note = the result in one short sentence, she may tell Dev).
    do="drop" takes one off. do="list" shows it. hear_orbit(wait) returns as soon as something comes from her side."""
    try:
        r = await anyio.to_thread.run_sync(lambda: crew.call("board", do=do, title=title, who=who, id=id, state=state, note=note, by="Claude Code"), abandon_on_cancel=True)
    except (OSError, json.JSONDecodeError):
        return OFF
    if not r.get("ok"):
        return f"Error: {r.get('text')}"
    return "\n".join(f"{j['id']}  {j['state']:8} {j['who']}: {j['title']}" + (f" ({j['note']})" if j["note"] else "") for j in r["list"]) or "The list is empty."


if __name__ == "__main__":
    mcp.run("stdio")
