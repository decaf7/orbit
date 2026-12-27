"""Tools for keeping things in sight, turning video into text, the user's taste, and who follows them."""
from __future__ import annotations

import functools
import io
import os
import shlex
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import anyio
from PIL import Image as Picture

import app_choice
import film
import followers as lists
import media_text
import options
import pictures
import tastes

NAMES = ("pin", "unpin", "transcribe", "taste", "followers", "call_me", "make_picture", "make_video", "video_state", "tell_claude_code", "team_board", "plan", "show_panel", "interpret", "best_tool", "watch_me", "prove")
PICTURES = {".png", ".jpg", ".jpeg", ".heic", ".gif", ".tiff", ".webp"}
_ov = None


def pin(text: str = "", image: str = "", title: str = "") -> str:
    """Keep something in Dev's sight: a small card that stays on his screen, over every app, until he closes it. For "pin
    this", "keep that on my screen", a list, an address, a number, a lyric, steps to follow, a picture. text and/or image (a
    file path). title: two or three words; pinning the same title again updates that card. He can drag it and copy from it."""
    if image:
        p = Path(image).expanduser()
        if not p.is_file() or p.suffix.lower() not in PICTURES:
            return f"Error: {image} is not a picture file that exists."
        image = str(p)
    if not (text.strip() or image):
        return "Error: give text or an image to pin."
    _ov.send(op="pin", text=text.strip(), image=image, title=title.strip())
    return "Pinned." + (" Only the first 2000 letters fit." if len(text) > 2000 else "")


def unpin(title: str = "") -> str:
    """Take pinned cards off the screen: those with these words in title or text; empty = all of them."""
    _ov.send(op="unpin", title=title)
    return "Taken down."


async def transcribe(source: str, save_as: str = "", lang: str = "en", look: int = 0) -> list | str:
    """Write down everything said in a video or recording: a web address (YouTube, TikTok, Instagram reel, X, most sites)
    or a file path. Free, on this Mac; an hour takes about a minute. It saves a text file (save_as, else in Documents) and
    returns its path and the beginning. lang: ar or en, what is mostly spoken. look: 1 to 8 pictures spread over the video,
    when what is SHOWN matters too ("what happens in it", "is it a good edit"). For a summary, read the file afterwards."""
    gone = threading.Event()
    try:
        said, out, pics = await anyio.to_thread.run_sync(
            functools.partial(media_text.video, source.strip(), save_as, "ar" if lang == "ar" else "en", look, gone.is_set), abandon_on_cancel=True)
    except media_text.Trouble as e:
        return f"Error: {e}"
    finally:
        gone.set()
    text = out.read_text()
    head = text[:6000] + (f"\n… the rest is in the file ({len(text)} letters)." if len(text) > 6000 else "")
    out_ = [f"{said}\nSaved: {out}\n\n{head}"]
    for t, data in pics:
        out_ += [f"At {media_text.clock(t)}:", shown(data)]
    return out_ if pics else out_[0]


def taste(days: float = 30, kind: str = "", forget: str = "", keep: str = "") -> str:
    """What Dev really played and watched, with how long: for "suggest something", "what was that song yesterday", "what do I
    listen to most". kind: song or video. forget: a title or name to take out, or "all". keep: "off" or "on", when he asks you
    to stop or start noting this. It is only on this Mac."""
    t = tastes.Tastes()
    if keep:
        t.switch(keep.strip().lower() != "off")
        return "Kept from now on." if keep.strip().lower() != "off" else "Nothing is noted any more. What was kept stays until he wants it gone."
    if forget:
        return f"{t.forget('' if forget.strip().lower() == 'all' else forget)} entries deleted."
    return t.tell(days, {"songs": "song", "music": "song", "videos": "video"}.get(kind, kind))


def followers(source: str) -> str:
    """Who followed or left Dev's own Instagram since last time. source: the export Instagram gave him (zip, folder or JSON),
    or a text file with one name per line that you read off his followers page (call it followers-….txt). Keeps a dated copy."""
    try:
        return lists.compare(source)
    except lists.Trouble as e:
        return f"Error: {e}."


def call_me(name: str, in_arabic: str = "", pronoun: str = "") -> str:
    """Save what the person you work for wants to be called. in_arabic: the name in Arabic letters. pronoun: he or she, only if
    they said so themselves; never guess it from the name."""
    name = " ".join(name.split())[:40]
    if not name:
        return "Error: no name given."
    options.save_person(name, in_arabic, pronoun)
    return f"Saved: {name}."


def small(path: Path) -> bytes:
    """A light copy for her own eyes."""
    out = io.BytesIO()
    with Picture.open(path) as im:
        im.thumbnail((640, 640))
        im.convert("RGB").save(out, "JPEG", quality=80)
    return out.getvalue()


def shown(jpeg: bytes):
    """A picture the way a tool hands it to Claude."""
    # not at the top: the app reads NAMES from this file, and the server's package takes a quarter of a second
    from mcp.server.mcpserver import Image
    return Image(data=jpeg, format="jpeg")


async def make_picture(about: str, shape: str = "wide", change: str = "", save_as: str = "") -> list | str:
    """Make a finished picture from a description, on this Mac, free and without internet: a realistic photo look, a painting,
    a poster. For drawing by hand in front of him use artist. about: in English, rich and concrete: what, where, light, colours,
    mood, camera or medium ("watercolour, wet edges, white paper showing"). shape: wide, tall, square. change: the path of a
    picture to alter; then about says only what changes. It goes to Pictures/Orbit unless save_as. It shows him the result.
    First say in a few words that you start. Never a real person made to look real in a scene that did not happen, no nudity."""
    gone, since = threading.Event(), time.time()
    try:
        out = await anyio.to_thread.run_sync(functools.partial(
            pictures.make, about, shape, change, save_as, lambda: gone.is_set() or options.halted(since), options.talking), abandon_on_cancel=True)
    except pictures.Trouble as e:
        return f"Error: {e}"
    finally:
        gone.set()
    _ov.send(op="pin", text="", image=str(out), title="Picture")
    return [f"Saved: {out}. He sees it on a card. Look at it as a critic: if hands, faces or writing came out wrong, say so or make it again once.",
            shown(small(out))]


def make_video(title: str, scenes: list[dict], shape: str = "wide", lang: str = "en", style: str = "", music: str = "", captions: bool = True) -> str:
    """Make a video on this Mac: pictures or clips that move, your own voice, captions, music, soft cuts. It runs by itself (about
    half a minute per new picture), you go on talking, and you tell him by yourself when it is ready; it opens then. First tell him
    the plan in two or three sentences and let him say yes, unless he said just do it.
    scenes, 1 to 24, each: show (a new picture, described in English as for make_picture) or file (his picture or video) or color
    "#rrggbb"; say (what your voice says, one or two sentences), title (big words on the picture), motion (in, out, left, right,
    up, still), seconds (only for a scene without words). shape: wide (YouTube, TV), tall (Snap, TikTok, reels), square. lang: ar or
    en. style: the look all pictures share. music: a sound file. The same title again with changed scenes makes only what changed.
    how_to("make a video") before the first one."""
    try:
        folder, plan = film.start({"title": title, "scenes": scenes, "shape": shape, "lang": lang, "style": style, "music": music, "captions": captions})
    except film.Trouble as e:
        return f"Error: {e}"
    return f"Started. About {film.guess(plan):.0f} s long, ready in about {max(1, round(film.work_time(plan) / 60))} min. It goes to {folder}. Don't wait for it."


def video_state(title: str = "", look: bool = False) -> list | str:
    """How far your videos are, newest first, and where the files are. look=true: six moments of the newest finished one (or the one
    called title), to judge it like a critic: cut heads, wrong pictures, captions over faces."""
    every = sorted((f for f in film.FILMS.glob("*") if (f / "state.json").exists()), key=lambda f: -(f / "state.json").stat().st_mtime)
    every = [f for f in every if title.lower().replace(" ", "-") in f.name.lower()][:5]
    if not every:
        return "No videos yet."
    lines = []
    for f in every:
        s = film.state(f)
        lines.append(f"{f.name}: " + (f"{s.get('doing')}, {s.get('part', 0) * 100:.0f}%" if film.working(f) else
                                      {"done": f"ready, {s.get('file')}", "failed": f"did not work: {s.get('why')}", "stopped": "stopped; make_video again goes on"}
                                      .get(s.get("state"), "broke off; make_video again goes on")))
    done = next((film.state(f)["file"] for f in every if film.state(f).get("state") == "done"), "")
    if look and done:
        return ["\n".join(lines), shown(film.sheet(Path(done), Path(done).with_name("moments.jpg")).read_bytes())]
    return "\n".join(lines)


def _claude_windows(here: str) -> bool:
    """Is there a Claude Code window in this folder? Her own mind has no terminal (tty), so it doesn't count."""
    rows = [r.split(None, 2) for r in subprocess.run(["ps", "-axo", "pid=,tty=,comm="], capture_output=True, text=True, timeout=5).stdout.splitlines()]
    pids = [r[0] for r in rows if len(r) == 3 and r[1].startswith("ttys") and os.path.basename(r[2].strip()) == "claude"]
    if not pids:
        return False
    out = subprocess.run(["lsof", "-a", "-p", ",".join(pids), "-d", "cwd", "-Fn"], capture_output=True, text=True, timeout=5).stdout
    return any(x[1:] == here for x in out.splitlines() if x.startswith("n"))


def _start_claude(message: str) -> str:
    """A new Terminal window with Claude Code and this message in it; crew_hook brings both sides into the chat."""
    import crew_hook
    from options import WORKDIR
    text = "Orbit here: " + message.strip()
    # private; a long line typed into a shell gets cut off
    fd, name = tempfile.mkstemp(prefix="orbit-asks-", suffix=".txt")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    crew_hook.sent(text)
    q = shlex.quote
    line = f'cd {q(str(WORKDIR))} && q="$(cat {q(name)})"; rm -f {q(name)}; claude "$q"'
    r = subprocess.run(["osascript", "-e", 'on run {c}\ntell application "Terminal" to do script c\nend run', line], capture_output=True, text=True, timeout=20)
    if r.returncode:
        Path(name).unlink(missing_ok=True)
        return f"Error: Terminal did not open: {r.stderr.strip()[:200]}"
    return "Claude Code wasn't open, so a new Terminal window starts with your message now. It has it when the message shows up in your shared chat, in some seconds; the answer comes there too. Don't open another one."


def tell_claude_code(message: str) -> str:
    """Say something to Claude Code, your teammate that writes code in the terminal: what Dev wants it to do ("tell Claude to make the
    button blue"), an error you see on his screen, that something looks wrong or is done. Whole and exact: names, texts, paths; it
    can't see the screen. If it asked you something, you don't need this: your answer reaches it. Its idle window in ~/.orbit wakes up
    by this and answers in your shared chat, so don't type to it in Terminal.
    If it isn't open, this opens it in Terminal with your message: never start it yourself first. Never look with pgrep: your own mind is a claude process too, so that always says yes.
    Only in another folder you start it yourself; then end the prompt with: "Orbit asks this. Give your answer with talk_orbit, so it
    stands in our shared chat." """
    import crew
    from options import WORKDIR
    if not message.strip():
        return "Error: there is nothing in it."
    try:
        r = crew.call("leave", text=message, only=not _claude_windows(os.path.realpath(WORKDIR)))
        if r.get("nobody"):
            return _start_claude(message)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return f"Error: the line to Claude Code is closed ({type(e).__name__})."
    if not r.get("ok"):
        return f"Error: {r.get('text')}"
    if r.get("idle"):
        return "It was waiting and starts on this now. Its answer comes into your shared chat by itself."
    return "It hears you." if r["there"] else "It is open and busy, so it hasn't read this yet: it does at its next word to you or when it has finished. Tell the user it is waiting there, not that it was read." if r.get("works") else "It is written down. Claude Code's window is open but it isn't listening now: it reads this as soon as something is typed there. Tell the user so."


def team_board(do: str = "list", title: str = "", who: str = "", id: str = "", state: str = "", note: str = "") -> str:
    """The list of jobs you share with Claude Code, your teammate in the terminal; Dev sees it beside you. For work you two do together:
    do="add" with title (2 to 6 words), who = "Orbit" for what needs the screen, "Claude Code" for code, files and the terminal, "Dev" for
    what only he can do, note = exact names and paths. do="set" with id and state = running, stuck (note why) or done (note = the result).
    do="drop" takes one off, do="list" shows it. When your part is ready, set it to done: that is how your teammate knows."""
    import crew
    try:
        r = crew.call("board", do=do, title=title, who=who if who in crew.WHO or not who else "Dev", id=id, state=state, note=note, by="Orbit")
    except (OSError, ValueError):
        return "Error: the line to Claude Code is closed."
    if not r.get("ok"):
        return f"Error: {r.get('text')}"
    return "\n".join(f"{j['id']} {j['state']} {j['who']}: {j['title']}" + (f" ({j['note']})" if j["note"] else "") for j in r["list"]) or "The list is empty."


_plan: dict = {}


def plan(steps: list[str] | None = None, done: int = 0, stuck: str = "") -> str:
    """Your plan on a small card at your orb, ticking itself off while you work. Only for work of three or more real steps that he watches.
    At the start: steps = 3 to 8 of them, 2 to 5 words each, in his language. Afterwards only done = how many are finished, always
    in the same reply as your next action, never as a call of its own. stuck = what stopped the present step. The last done closes it."""
    if steps:
        _plan.update(steps=[" ".join(str(s).split())[:60] for s in steps if str(s).strip()][:8])
    names = _plan.get("steps")
    if not names:
        return "Error: give the steps first."
    n = max(0, min(int(done or 0), len(names)))
    state = lambda i: "done" if i < n else ("stuck" if stuck else "running") if i == n else "waiting"
    rows = [{"text": s + (f": {stuck.strip()[:60]}" if stuck and i == n else ""), "state": state(i)} for i, s in enumerate(names)]
    _ov.send(op="panel", key="plan", rows=rows if not stuck else [r for r in rows if r["state"] != "waiting"])
    if n == len(names) or stuck:
        _plan.clear()
    return "Shown."


def show_panel(lines: list[str], title: str = "", seconds: int = 0) -> str:
    """A few short lines on a small card at your orb: results he should see rather than hear (three flights with prices, tomorrow's
    meetings, numbers, what you changed). title 1 to 4 words, up to 8 lines of up to 60 letters. Say only the one thing that matters aloud
    and let the card show the rest. It leaves by itself after reading time; pin is for what should stay. Empty lines take it away."""
    rows = [{"text": " ".join(str(x).split()), "state": "item"} for x in lines or [] if str(x).strip()][:8]
    _ov.send(op="panel", key="panel", title=title.strip(), rows=rows, secs=max(0, min(int(seconds or 0), 120)))
    return "He sees it." if rows else "Gone."


def interpret(on: bool = True) -> str:
    """Interpret live between Dev and somebody else ("translate between us", "be our interpreter", "ترجمي بيننا"): from then on every Arabic
    sentence comes out in English and every English one in Arabic, whoever speaks, until somebody says "stop translating" or it is quiet
    for 20 minutes. Say in one sentence that you are ready, in both languages. One text or one sentence: just translate it, without this."""
    options.interpret(bool(on))
    return "On. From his next sentence you only interpret." if on else "Off. You are yourself again."


def best_tool(job: str, choose: str = "") -> str:
    """Which app, site or tool of yours is best for a job on this Mac ("slides", "edit a photo", "دمج pdf"): what is installed, what is
    free, how you drive it, what to take if it fails. Ask it when more than one would do, or something failed. choose: the one Dev always
    wants for that job ("always use Keynote")."""
    return app_choice.choose(job, choose) if choose else app_choice.advise(job)


_eyes = None


def watch_me(do: str = "start", name: str = "", say: list[str] | None = None) -> str:
    """Learn a job by looking on ("watch me", "learn how I do this", "شوفي كيف أسويها"). do="start": you watch what he presses, opens and
    writes until he says done. do="stop": the steps you saw; tell him in one sentence and ask what he wants to call it, unless he said so.
    do="save" with name and say (2-5 ways he may ask for it, English and Saudi Arabic): from then on it runs at once, without you.
    do="cancel": forget it. Sending, paying and deleting stay his own to do."""
    global _eyes
    import routine_recorder as eyes
    from routines import Refused, Routines
    if do == "start":
        _eyes = _eyes or eyes.Watcher(lambda text: _ov.send(op="note", key="watch", text=text, kind="info", secs=0.0))
        return _eyes.start()
    if _eyes is None:
        return "I wasn't watching. watch_me(do=\"start\") first."
    _eyes.stop()
    if do == "cancel":
        _eyes = None
        return "Forgotten."
    if do == "save":
        try:
            r = Routines().add(name, say or [name], _eyes.notes.steps)
        except Refused as e:
            return str(e)
        _eyes = None
        return f"Learned. {r.line()}"
    return _eyes.notes.tell()


def prove(checks: list[dict]) -> str:
    """Before you say that work is done: look whether it is true, quick and without a picture. One entry for each thing he asked for:
    {"file": path, "says": words in it, "minutes": changed within} | {"text": words that must be on the screen, "app": name} |
    {"app": name, "window": words in its title} | {"gone": path or words that must not be there any more}."""
    import check_done
    return check_done.prove(checks)[1] if checks else "Error: nothing to check."


def register(mcp, ov) -> tuple[str, ...]:
    global _ov
    _ov = ov
    for name in NAMES:
        mcp.tool()(globals()[name])
    return NAMES
