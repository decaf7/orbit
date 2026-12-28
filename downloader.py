"""Downloads that go on by themselves: started by a tool, done by a small process of their own.

The process outlives the mind (which restarts now and then), picks up a broken line where it stopped,
checks what arrived, and leaves the sentence she says about it with the watcher (watch.py). Its state is
one small file per download, so "how far is it?" never has to ask the network.

What arrives is marked as coming from the internet, so macOS makes its own checks when it is opened. A
harmless kind of file (OPENABLE) is opened if that was asked for, and only an app the user said yes to is
installed (app_catalog.py).
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import plistlib
import re
import shutil
import ssl
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from email.message import Message
from pathlib import Path

from routines import Refused

STATE = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "downloads"
INTO = Path.home() / "Downloads"
PARTIAL = (".crdownload", ".download", ".part", ".partial", ".opdownload")
CHUNK = 256 * 1024
TIMEOUT = 30
TRIES = 8                  # breaks in a row without one new byte before it gives up
KEEP_FREE = 2_000_000_000  # bytes that stay free on the disk
STALE = 90                 # seconds without a sign of life: the process is gone (restart, power)
OPENABLE = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".tiff", ".mp3", ".m4a", ".wav", ".flac", ".aac",
            ".mp4", ".mov", ".m4v", ".mkv", ".webm", ".txt", ".csv", ".epub", ".docx", ".xlsx", ".pptx", ".pages", ".numbers",
            ".key", ".srt"}
_MAGIC = {".pdf": b"%PDF", ".zip": b"PK", ".docx": b"PK", ".xlsx": b"PK", ".pptx": b"PK", ".epub": b"PK", ".pkg": b"xar!",
          ".png": b"\x89PNG", ".jpg": b"\xff\xd8", ".jpeg": b"\xff\xd8", ".gif": b"GIF8", ".gz": b"\x1f\x8b", ".7z": b"7z\xbc\xaf"}
_WEB = {".html", ".htm", ".xhtml"}


class Final(Exception):
    """Trying again won't help: (English, Arabic)."""


# ---- names ------------------------------------------------------------------------------------------------
def clean(name: str) -> str:
    """A safe file name: no folders, no hidden files, and no invisible characters that fake another ending."""
    name = "".join(" " if c in "/\\:" else c for c in name if unicodedata.category(c) not in ("Cc", "Cf"))
    name = re.sub(r"\s+", " ", name).strip(" .")
    stem, ext = os.path.splitext(name)
    return stem[:120].strip() + ext[:12]


def pick_name(wanted: str, url: str, headers) -> str:
    """The name that was asked for with the real file's ending; else what the site calls it; else the address."""
    m = Message()
    m["content-disposition"] = headers.get("Content-Disposition") or ""
    real = clean(m.get_filename() or "") or clean(urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]))
    kind = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
    ext = Path(real).suffix.lower()
    if not re.fullmatch(r"\.[a-z][a-z0-9]{0,9}|\.7z", ext):  # "Tool-2.1" ends in a version, not in a type
        ext = (mimetypes.guess_extension(kind) or "") if kind not in ("application/octet-stream", "binary/octet-stream") else ""
        real += ext
    wanted = clean(wanted)
    if not wanted:
        return real or "download"
    return wanted if not ext or wanted.lower().endswith(ext) else wanted + ext


def free_name(folder: Path, name: str) -> Path:
    """Never over a file that is there already."""
    stem, ext = os.path.splitext(name)
    for n in range(1, 1000):
        p = folder / (name if n == 1 else f"{stem} {n}{ext}")
        if not p.exists() and not Path(f"{p}.part").exists():
            return p
    raise Final("There are too many files with that name.", "فيه ملفات كثيرة بنفس الاسم.")


def size(n: float) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e7 else f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{max(1, round(n / 1e3))} KB"


# ---- state ----------------------------------------------------------------------------------------------------
def _save(s: dict) -> None:
    s["updated"] = time.time()
    p = Path(s["file"])
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False))
    os.replace(tmp, p)


def _load(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def states(folder: Path = STATE) -> list[dict]:
    """Newest first. One that lost its process is marked as broken off."""
    out = [s for p in folder.glob("*.json") if (s := _load(p))] if folder.is_dir() else []
    for s in out:
        if s["state"] == "running" and time.time() - s["updated"] > STALE:
            s["state"] = "broken off"
    return sorted(out, key=lambda s: s["started"], reverse=True)


def start(url: str, name: str = "", open_after: bool = False, lang: str = "en", sha256: str = "", into: Path = INTO,
          state: Path = STATE, watch: Path | None = None, wait: float = 4.0, install: dict | None = None) -> dict:
    url = url.strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise Refused("I can only download from an http or https address.", "أقدر أحمل من روابط http و https بس.")
    if parts.username or parts.password:
        raise Refused("That address has a password in it, so I leave it.", "الرابط فيه كلمة سر، فما ألمسه.")
    state.mkdir(parents=True, exist_ok=True)
    into.mkdir(parents=True, exist_ok=True)
    old = next((s for s in states(state) if s["url"] == url and s["folder"] == str(into)), None)
    if old and old["state"] in ("running", "installing"):
        return old
    if old and old["state"] != "done" and old.get("part") and Path(old["part"]).exists():
        # goes on where it stopped
        s = old | {"state": "running", "note": "", "open_after": open_after, "lang": lang, "install": install or old.get("install")}
    else:
        i = uuid.uuid4().hex[:6]
        s = {"id": i, "url": url, "wanted": name, "name": "", "path": "", "part": "", "tag": "", "total": 0, "got": 0,
             "state": "running", "note": "", "started": time.time(), "folder": str(into), "file": str(state / f"{i}.json"),
             "open_after": open_after, "lang": "ar" if lang == "ar" else "en", "sha256": sha256.strip().lower(),
             "watch": str(watch) if watch else "", "install": install}
    Path(s["file"]).with_suffix(".stop").unlink(missing_ok=True)
    _save(s)
    # Through a shell that ends at once: the download then belongs to nobody, and a restarted mind can't take it along.
    subprocess.run(["/bin/sh", "-c", '"$@" >/dev/null 2>&1 </dev/null &', "sh", sys.executable, os.path.abspath(__file__), s["file"]],
                   start_new_session=True, timeout=5)
    end = time.monotonic() + wait
    while time.monotonic() < end:  # a wrong address shows within a moment: better told now than later
        s = _load(Path(s["file"])) or s
        if s["name"] or s["state"] != "running":
            break
        time.sleep(0.05)
    return s


def cancel(which: str, folder: Path = STATE) -> list[dict]:
    w = which.lower().strip()
    hit = [s for s in states(folder) if s["state"] in ("running", "installing") and (w in ("all", s["id"]) or w and w in (s["name"] or s["url"]).lower())]
    for s in hit:
        Path(s["file"]).with_suffix(".stop").touch()
    return hit


# ---- fetching ------------------------------------------------------------------------------------------------------
class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        to, was = urllib.parse.urlsplit(newurl).scheme, urllib.parse.urlsplit(req.full_url).scheme
        if to not in ("http", "https") or (was == "https" and to == "http"):
            raise Final("It sends me on to an unsafe address, so I stopped.", "الرابط يحولني لعنوان غير آمن، فوقفت.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    return urllib.request.build_opener(_Redirect, urllib.request.HTTPSHandler(context=ctx))


def _why(code: int) -> Final | None:
    if 300 <= code < 400:  # Python itself refuses to follow anything that isn't a web address
        return Final("It sends me on to an unsafe address, so I stopped.", "الرابط يحولني لعنوان غير آمن، فوقفت.")
    if code in (401, 402, 403, 407):
        return Final("The site doesn't give it out without signing in or paying.", "الموقع ما يعطيه إلا بتسجيل دخول أو دفع.")
    if code in (404, 410):
        return Final("That file isn't there any more.", "الملف ما عاد موجود.")
    if 400 <= code < 500 and code not in (408, 416, 425, 429):
        return Final(f"The site refused it ({code}).", f"الموقع رفض ({code}).")
    return None


def _once(s: dict, opener, stop: Path) -> bool:
    """One connection. True = everything is here; False = it broke off, go on from there."""
    part = Path(s["part"]) if s["part"] else None
    got = part.stat().st_size if part and part.exists() else 0
    head = {"User-Agent": "Mozilla/5.0 (Macintosh; Apple Silicon Mac OS X)", "Accept-Encoding": "identity"}
    if got and s["tag"]:
        head |= {"Range": f"bytes={got}-", "If-Range": s["tag"]}  # the server starts over if the file changed
    try:
        r = opener.open(urllib.request.Request(s["url"], headers=head), timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        if e.code == 416 and part:
            if s["total"] and got == s["total"]:
                return True
            part.unlink()
        if why := _why(e.code):
            raise why from None
        raise
    with r:
        on = r.status == 206 and (r.headers.get("Content-Range") or "").startswith(f"bytes {got}-")
        if r.status == 206 and not on:
            raise Final("The site answered with the wrong piece of the file.", "الموقع عطاني جزء غلط من الملف.")
        if not on:
            got = 0
        length = int(r.headers.get("Content-Length") or 0)
        total = got + length if length else 0
        if not part:
            asked = {Path(s["wanted"]).suffix.lower(), Path(urllib.parse.urlsplit(s["url"]).path).suffix.lower()}
            if (r.headers.get("Content-Type") or "").startswith("text/html") and not asked & _WEB:
                raise Final("That address is a web page, not the file itself.", "هذا رابط صفحة، مو الملف نفسه.")
            final = free_name(Path(s["folder"]), pick_name(s["wanted"], r.url, r.headers))
            part = Path(f"{final}.part")
            s |= {"name": final.name, "path": str(final), "part": str(part)}
        tag = r.headers.get("ETag") or ""
        s |= {"total": total, "got": got, "tag": tag if tag and not tag.startswith("W/") else r.headers.get("Last-Modified") or ""}
        if total and total - got > shutil.disk_usage(s["folder"]).free - KEEP_FREE:
            raise Final(f"There isn't enough room on the disk: it is {size(total)}.", f"ما فيه مساحة كافية: حجمه {size(total)}.")
        _save(s)
        last = time.monotonic()
        with open(part, "ab" if on else "wb") as f:
            while chunk := r.read1(CHUNK):
                f.write(chunk)
                s["got"] += len(chunk)
                if time.monotonic() - last > 0.7:
                    last = time.monotonic()
                    _save(s)
                    if stop.exists():
                        return False
                    if shutil.disk_usage(s["folder"]).free < KEEP_FREE / 2:
                        raise Final("The disk is nearly full, so I stopped.", "القرص قرب يمتلئ، فوقفت.")
        return not total or s["got"] >= total


def check(part: Path, name: str, sha256: str = "") -> str:
    """What is wrong with what arrived? "" = nothing seen. Raises Final when it is plainly not that file."""
    with open(part, "rb") as f:
        head = f.read(512)
        ext = Path(name).suffix.lower()
        if not head:
            raise Final("The file came in empty.", "الملف وصل فاضي.")
        if ext not in _WEB | {".txt", ".xml"} and re.match(rb"\s*(<!doctype html|<html)", head, re.I):
            raise Final("What came is a web page, not the file itself.", "اللي وصل صفحة ويب، مو الملف نفسه.")
        if sha256:
            f.seek(0)
            if hashlib.file_digest(f, "sha256").hexdigest() != sha256:
                raise Final("It doesn't match the maker's checksum, so I won't trust it.", "ما يطابق بصمة الملف الأصلية، فما أثق فيه.")
        if ext == ".dmg":
            f.seek(max(0, part.stat().st_size - 512))
            return "" if f.read(4) == b"koly" else "it doesn't look like a complete disk image"
    return "" if head.startswith(_MAGIC.get(ext, b"")) else f"it doesn't look like a real {ext[1:]} file"


def _from_web(p: Path) -> None:
    """The mark every browser gives a download, so macOS checks it before it is opened."""
    r = subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine", f"0081;{int(time.time()):08x};Orbit;{uuid.uuid4()}", str(p)],
                       capture_output=True, text=True)
    if r.returncode:
        raise Final("I couldn't mark it as a download, so I left it unfinished.", "ما قدرت أعلم عليه كملف محمل، فتركته.")


def _tell(s: dict, en: str, ar: str) -> None:
    """She says it by herself, through the watcher; downloads() knows it either way."""
    from watch import FOLDER, Watches
    try:
        Watches(Path(s["watch"]) if s["watch"] else FOLDER).add("time", s["lang"], ar if s["lang"] == "ar" else en, due=time.time() + 0.5)
    except (Refused, OSError) as e:
        s["note"] += f" (could not announce it: {e})"


def work(file: Path, pause=time.sleep) -> None:
    s = _load(file)
    if s is None:
        print(f"[fetch] {file.name} can't be read; nothing is loaded for it", flush=True)
        return
    stop, opener, bad = file.with_suffix(".stop"), _opener(), 0
    try:
        while not stop.exists():
            before = s["got"]
            try:
                if _once(s, opener, stop):
                    break
                why = "the line broke"
            except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
                if isinstance(e, OSError) and e.errno in (1, 13, 28, 30):  # not the line: this Mac's disk or permissions
                    raise Final(f"I can't write there: {e.strerror}.", "ما أقدر أكتب هناك.") from None
                why = str(getattr(e, "reason", e))[:120]
            except Exception as e:  # http.client has its own family of broken connections
                if type(e).__module__ != "http.client":
                    raise
                why = type(e).__name__
            bad = 0 if s["got"] > before else bad + 1
            if bad >= TRIES or bad >= 3 and not s["part"]:
                raise Final(f"I can't reach it: {why}.", "ما أقدر أوصل للموقع.")
            s["note"] = f"trying again: {why}"
            _save(s)
            pause(min(30, 2 ** bad / 2))
        if stop.exists():
            stop.unlink()
            if s["part"]:  # half a file is no use to anyone, not even in the Trash
                Path(s["part"]).unlink(missing_ok=True)
            s |= {"state": "cancelled", "note": ""}
            return _save(s)
        part = Path(s["part"])
        note = check(part, s["name"], s["sha256"])
        _from_web(part)
        final = Path(s["path"])
        if final.exists():
            final = free_name(final.parent, final.name)
        os.rename(part, final)
        s |= {"state": "done", "note": note, "path": str(final), "name": final.name, "got": final.stat().st_size, "ended": time.time()}
        if s["open_after"] and final.suffix.lower() in OPENABLE and not note:
            subprocess.run(["/usr/bin/open", str(final)], capture_output=True)
        if s.get("install"):                            # the user said yes to this app: install it, and tell them when it is there
            s["state"] = "installing"
            _save(s)
            try:
                import app_catalog
                import app_installer
                def new() -> set:
                    return {p for p in app_installer.APPS.glob("*.app")}
                before = new()
                said = app_catalog.put_in(s["path"], s["install"]["app"], s["install"]["name"]) if not stop.exists() else None
                # called off while it was being installed: what it brought goes, what was there stays
                if stop.exists():
                    stop.unlink()
                    left = [p for p in [*(p for p in new() - before if said and p.stem.lower() in (s["install"]["app"].lower(), s["install"]["name"].lower())), final] if p.exists() and not app_installer._trash(p)]
                    s |= {"state": "cancelled", "note": f"still there: {', '.join(p.name for p in left)}" if left else ""}
                    return _save(s)
                s["state"] = "installed"
            except Refused as e:
                s |= {"state": "failed", "note": str(e)}
                said = f"{s['install']['name']} is downloaded but not installed. {e}", f"{s['install']['name']} نزل بس ما تثبت. {e.ar}"
            _tell(s, *said)
            return _save(s)
        odd_en, odd_ar = (f", but {note}", "، بس شكله مو سليم") if note else ("", "")
        _tell(s, f"{final.name} is in your Downloads{odd_en}.", f"{final.name} صار في التنزيلات{odd_ar}.")
    except Final as e:
        en, ar = (*e.args, *e.args)[:2]
        s |= {"state": "failed", "note": en}
        _tell(s, f"The download of {s['name'] or 'that file'} failed. {en}", f"تحميل {s['name'] or 'الملف'} ما كمل. {ar}")
    except Exception as e:  # nobody sees this process: what went wrong must be in its state
        s |= {"state": "failed", "note": f"{type(e).__name__}: {e}"[:200]}
        _tell(s, f"The download of {s['name'] or 'that file'} stopped, something went wrong.", f"تحميل {s['name'] or 'الملف'} وقف، صار خطأ.")
    _save(s)


# ---- what is in the folder --------------------------------------------------------------------------------------------
def _browser_part(p: Path) -> tuple[str, int, int]:
    """(name, bytes so far, bytes in all or 0). Safari's is a folder that keeps count; Chrome's only grows."""
    if p.is_dir():
        try:
            d = plistlib.loads((p / "Info.plist").read_bytes())
            return p.stem, int(d.get("DownloadEntryProgressBytesSoFar") or 0), int(d.get("DownloadEntryProgressTotalToLoad") or 0)
        except Exception:  # noqa: BLE001 - a damaged file raises the XML reader's own error, which is no ValueError
            return p.stem, 0, 0
    return p.stem, p.stat().st_size, 0


def folder_now(into: Path = INTO, newest: int = 5) -> tuple[list[tuple[str, int, int]], list[Path]]:
    try:
        entries = [Path(e.path) for e in os.scandir(into) if not e.name.startswith(".")]
        parts = [_browser_part(p) for p in entries if p.name.endswith(PARTIAL)]
        done = sorted((p for p in entries if not p.name.endswith(PARTIAL)), key=lambda p: p.stat().st_ctime, reverse=True)
    except PermissionError:
        raise Refused("macOS doesn't let me look in Downloads. Allow it in Privacy & Security, Files and Folders.",
                      "الماك ما يسمح لي أشوف التنزيلات. اسمح لي من الخصوصية والأمان، الملفات والمجلدات.") from None
    except FileNotFoundError:  # one of them got its real name meanwhile
        if not into.is_dir():
            return [], []
        return folder_now(into, newest)
    return parts, done[:newest]


if __name__ == "__main__":
    work(Path(sys.argv[1]))
