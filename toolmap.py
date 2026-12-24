"""Which app or site is best for a job on this Mac: what is installed, what is free, how she drives it, and what comes next if it fails.

The list is hers, his choices win over it (kept in tools.json), and what is installed is looked up fresh every time."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from options import WORKDIR

CHOICES = WORKDIR / "tools.json"
DIRS = [Path(p).expanduser() for p in ("/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities", "~/Applications")]
FREE, PAID, HIS = "free", "costs money", "free with his account"

# job: (words, [(name, how to know it is here, price, how she drives it, why)]), best first.
# app:Name, cmd:name, tool:name (one of hers), file:path, web:address
JOBS: dict[str, tuple[str, list[tuple[str, str, str, str, str]]]] = {
    "realistic picture or poster": ("picture image photo poster logo realistic generate صورة بوستر شعار", [
        ("make_picture (FLUX)", "file:~/.orbit/art/klein-4b-8bit", FREE, "make_picture", "on this Mac, 20 seconds, nothing leaves it"),
        ("Krita", "app:Krita", FREE, "paint", "when it should look painted")]),
    "drawing or painting": ("draw paint sketch watercolor cartoon رسم ارسم لوحة", [
        ("Krita", "app:Krita", FREE, "paint", "24 brushes and layers, he watches it grow"),
        ("Excalidraw", "web:https://excalidraw.com", FREE, "pencil", "quick sketches and diagrams")]),
    "photo editing": ("edit photo crop background remove retouch resize تعديل صورة خلفية", [
        ("make_picture with change", "file:~/.orbit/art/klein-4b-8bit", FREE, "make_picture", "change what is in it by words"),
        ("sips and Preview", "cmd:sips", FREE, "Bash", "size, format, crop, turn: at once"),
        ("Krita", "app:Krita", FREE, "do_steps", "layers and exact work"),
        ("Photopea", "web:https://www.photopea.com", FREE, "browser", "opens Photoshop files")]),
    "video": ("video film clip reel edit cut captions فيديو مقطع مونتاج", [
        ("make_video", "tool:make_video", FREE, "make_video", "script, pictures, her voice and captions in one go"),
        ("ffmpeg", "cmd:ffmpeg", FREE, "Bash", "cut, join, convert, sound out of a video"),
        ("iMovie", "app:iMovie", FREE, "do_steps", "when he wants to edit by hand"),
        ("CapCut", "app:CapCut", "free, extras cost money", "do_steps", "effects for social media")]),
    "music making": ("song music beat compose sing اغنية لحن موسيقى تأليف", [
        ("ACE Music", "file:~/.local/bin/acemusic", FREE, "Bash", "whole songs on this Mac; not proven by her yet, so say it is a try"),
        ("GarageBand", "app:GarageBand", FREE, "do_steps", "when he plays or records himself")]),
    "listening to music": ("play listen spotify podcast شغل اسمع بودكاست", [
        ("Spotify", "app:Spotify", HIS, "player", "his playlists are there"),
        ("Music", "app:Music", HIS, "player", "songs on this Mac"),
        ("YouTube Music", "web:https://music.youtube.com", FREE, "player", "what the others don't have")]),
    "watching": ("watch movie series stream شوف فلم مسلسل", [
        ("Stremio", "app:Stremio", FREE, "player", "it remembers where he stopped"),
        ("YouTube", "web:https://www.youtube.com", FREE, "player", "clips and talks"),
        ("Shahid", "web:https://shahid.mbc.net", HIS, "player", "Arabic series")]),
    "writing a document": ("document letter report cv word pages مستند تقرير خطاب سيرة", [
        ("Microsoft Word", "app:Microsoft Word", HIS, "pandoc, then open", "everybody can open it, good Arabic"),
        ("Pages", "app:Pages", FREE, "AppleScript", "nicer layouts, exports PDF"),
        ("Google Docs", "web:https://docs.new", HIS, "browser", "several people at once")]),
    "slides": ("slides presentation deck powerpoint keynote عرض شرائح بوربوينت", [
        ("Keynote", "app:Keynote", FREE, "AppleScript", "the best looking, she can build every slide by script"),
        ("PowerPoint", "app:Microsoft PowerPoint", HIS, "pandoc, then open", "when others must edit it"),
        ("Google Slides", "web:https://slides.new", HIS, "browser", "several people at once")]),
    "sheet or budget": ("excel sheet table budget numbers chart جدول ميزانية اكسل", [
        ("Microsoft Excel", "app:Microsoft Excel", HIS, "AppleScript", "formulas and files from work"),
        ("Numbers", "app:Numbers", FREE, "AppleScript", "small and pretty"),
        ("Google Sheets", "web:https://sheets.new", HIS, "browser", "several people at once")]),
    "pdf": ("pdf sign merge split fill بي دي اف توقيع دمج", [
        ("Preview", "app:Preview", FREE, "read_form, do_steps", "fill in, sign, mark, reorder"),
        ("PDFgear", "app:PDFgear", FREE, "do_steps", "change the text of a PDF, convert"),
        ("qpdf", "cmd:qpdf", FREE, "Bash", "merge and split many")]),
    "notes": ("note notes idea remember write down ملاحظة افكار", [
        ("Obsidian", "app:Obsidian", FREE, "files", "his second brain lives there"),
        ("Notes", "app:Notes", FREE, "AppleScript", "quick, also on his iPhone")]),
    "translation": ("translate translation interpreter language ترجم ترجمة مترجم", [
        ("she herself", "tool:interpret", FREE, "answer, or interpret", "knows what is meant and how a Saudi says it"),
        ("Google Translate", "web:https://translate.google.com", FREE, "browser", "languages she can't speak aloud")]),
    "research": ("research compare find out sources facts بحث مصادر مقارنة", [
        ("a background job", "tool:research", FREE, "how_to(\"research\")", "reads many pages while you two talk, names its sources"),
        ("Google Scholar", "web:https://scholar.google.com", FREE, "browser", "papers"),
        ("Saudi official sites", "web:https://my.gov.sa", FREE, "browser", "laws, fees, services")]),
    "messages": ("message whatsapp chat text رسالة واتساب", [
        ("WhatsApp", "app:WhatsApp", FREE, "do_steps", "where his people are"),
        ("Messages", "app:Messages", FREE, "AppleScript", "iPhone friends"),
        ("Discord", "app:Discord", FREE, "do_steps", "groups and games")]),
    "mail": ("mail email outlook gmail بريد ايميل", [
        ("Microsoft Outlook", "app:Microsoft Outlook", HIS, "do_steps", "work mail"),
        ("Gmail", "web:https://mail.google.com", HIS, "browser", "private mail"),
        ("Mail", "app:Mail", FREE, "AppleScript", "if his accounts are in it")]),
    "meeting": ("meeting call zoom teams video call اجتماع مكالمة", [
        ("Microsoft Teams", "app:Microsoft Teams", HIS, "do_steps", "work"),
        ("Google Meet", "web:https://meet.new", HIS, "browser", "a link for anybody"),
        ("FaceTime", "app:FaceTime", FREE, "do_steps", "iPhone friends")]),
    "code": ("code program website app build برمجة كود موقع تطبيق", [
        ("Claude Code", "file:~/.local/bin/claude", HIS, "tell_claude_code", "your teammate; you do the screen, it does the code"),
        ("Xcode", "app:Xcode", FREE, "do_steps", "iPhone and Mac apps")]),
    "maps and routes": ("map route drive distance place خريطة طريق مسافة مكان", [
        ("Google Maps", "web:https://www.google.com/maps", FREE, "browser", "best for Saudi places and traffic"),
        ("Maps", "app:Maps", FREE, "open", "sends the way to his iPhone")]),
    "reminders and calendar": ("remind reminder calendar appointment تذكير موعد تقويم", [
        ("Calendar and Reminders", "app:Calendar", FREE, "her calendar and remind_me tools", "also on his iPhone")]),
    "unpacking": ("zip rar 7z unpack archive فك ضغط", [
        ("ditto", "cmd:ditto", FREE, "Bash", "zip, at once"),
        ("Unzip - RAR ZIP 7Z Unarchiver", "app:Unzip - RAR ZIP 7Z Unarchiver", FREE, "open -a", "rar and 7z")]),
    "screen recording": ("record screen screenshot capture تصوير الشاشة تسجيل", [
        ("Screenshot", "cmd:screencapture", FREE, "Bash or Cmd+Shift+5", "built in, picture and video"),
        ("OBS", "app:OBS", FREE, "do_steps", "scenes, streaming")]),
}


def here(where: str) -> bool | None:
    """Is it on this Mac? None: a website, it only needs the internet."""
    kind, _, name = where.partition(":")
    if kind == "app":
        return any((d / f"{name}.app").exists() for d in DIRS)
    if kind == "cmd":
        return bool(shutil.which(name) or (Path("/opt/homebrew/bin") / name).exists())
    if kind == "file":
        return Path(name).expanduser().exists()
    return True if kind == "tool" else None


def choices() -> dict:
    try:
        d = json.loads(CHOICES.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def find(job: str) -> list[str]:
    from ax_tree import norm
    asked = set(norm(job).split())
    bare = {w.removeprefix("ال") for w in asked}
    score = {k: 2 * len((asked | bare) & set(norm(k).split())) + 3 * len((asked | bare) & set(norm(words).split())) for k, (words, _) in JOBS.items()}
    top = max(score.values(), default=0)
    return [k for k, s in sorted(score.items(), key=lambda r: -r[1]) if s and s >= top * 0.7][:2]


def advise(job: str) -> str:
    kinds = find(job)
    mine = choices()
    if not kinds:
        return "I have no list for that. Jobs I know: " + "; ".join(JOBS) + ". Otherwise search for the best free tool, tell Dev, and ask before installing anything."
    out = []
    for k in kinds:
        rows = []
        for name, where, price, how, why in JOBS[k][1]:
            on = here(where)
            rows.append((name, on, f"{name}: {'installed' if on else 'website ' + where[4:] if on is None else 'NOT installed'}, {price}, with {how}. {why}"))
        his = mine.get(k)
        rows.sort(key=lambda r: (r[0] != his, r[1] is False))
        out.append(f"{k}" + (f" (Dev's choice: {his})" if his else "") + ":\n" + "\n".join(f"{i}. {r[2]}" for i, r in enumerate(rows, 1)))
    return "\n".join(out) + "\nTake the first, say which and why in a few words. If it fails take the next, don't try the same thing again. Something better that is " \
        "missing: tell him in one sentence what it adds, its size and price, and ask before you install it."


def choose(job: str, tool: str) -> str:
    kinds = find(job)
    if not kinds:
        return "Error: I don't know that kind of job. " + advise(job)
    names = [r[0] for r in JOBS[kinds[0]][1]]
    pick = next((n for n in names if tool.lower() in n.lower()), "")
    if not pick:
        return f"Error: for {kinds[0]} I know {', '.join(names)}. For something else use from_now_on."
    d = choices()
    d[kinds[0]] = pick
    d["changed"] = time.strftime("%Y-%m-%d")
    CHOICES.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return f"From now on {pick} first for {kinds[0]}."
