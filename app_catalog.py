"""An app Dev named that is not on his Mac: which one it is, and where its maker gives it out. Homebrew's public list is only read here
(address, checksum, what kind of file); nothing of Homebrew is run. The file is fetched by downloader.py and put in place by app_installer.py,
which refuses everything that Apple hasn't checked."""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from routines import Refused

API = "https://formulae.brew.sh/api/cask/{}.json"
ALSO = {"vscode": "visual-studio-code", "vs-code": "visual-studio-code", "chrome": "google-chrome", "edge": "microsoft-edge", "teams": "microsoft-teams",
        "word": "microsoft-word", "excel": "microsoft-excel", "powerpoint": "microsoft-powerpoint", "obs-studio": "obs", "epic-games-launcher": "epic-games",
        "capcut": "capcut", "minecraft-launcher": "minecraft", "chatgpt-app": "chatgpt", "brave": "brave-browser", "davinci": "davinci-resolve"}


def _flat(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _get(token: str) -> dict | None:
    from downloader import _opener
    try:
        with _opener().open(urllib.request.Request(API.format(token), headers={"User-Agent": "Mozilla/5.0"}), timeout=6) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Refused("The list of apps doesn't answer right now. Try again in a moment.", "قائمة التطبيقات ما ترد الحين، جرب بعد شوي.") from None
    except (OSError, ValueError):
        raise Refused("I can't reach the list of apps. Is the internet on?", "ما أقدر أوصل لقائمة التطبيقات. النت شغال؟") from None


def _similar(token: str) -> list[str]:
    """Names in the list on this Mac that look like it; empty without Homebrew."""
    brew = next((b for b in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew") if Path(b).exists()), "")
    if not brew:
        return []
    try:
        out = subprocess.run([brew, "search", "--cask", token], capture_output=True, text=True, timeout=12, stdin=subprocess.DEVNULL,
                             env={"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": str(Path.home()), "HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_ANALYTICS": "1"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    names = [n for n in out.split() if re.fullmatch(r"[a-z0-9][a-z0-9.+@-]*", n) and "@" not in n]
    return sorted(names, key=lambda n: -difflib.SequenceMatcher(None, n, token).ratio())[:5]


def find(name: str, get=_get, similar=_similar) -> dict:
    """{name, what, site, version, url, sha256, app, pkg}. Refused when it isn't clearly one app."""
    token = re.sub(r"[^a-z0-9.+]+", "-", re.sub(r"(?i)\b(?:app|for mac|the)\b", " ", name).lower()).strip("-")
    if not token:
        raise Refused("Give the app's full name in Latin letters, as its maker writes it.", "عطني اسم التطبيق الكامل بالإنجليزي.")
    c = next((c for t in dict.fromkeys((ALSO.get(token, token), token.replace("-", ""))) if (c := get(t))), None)
    if c is None:
        near = similar(token)
        same = [n for n in near if _flat(n) == _flat(name)]
        c = get(same[0]) if same else None
        if c is None:
            raise Refused(f"No app called “{name}” in the list." + (f" Close to it: {', '.join(near)}. If he surely means one of them, call again with that name." if near else "")
                          + " Else look for it on its maker's own site, or show him the App Store: open macappstore://search.itunes.apple.com/WebObjects/MZSearch.woa/wa/search?media=software&term=NAME.",
                          f"ما لقيت تطبيق اسمه {name}.")
    title = (c.get("name") or [token])[0]
    if c.get("disabled") or c.get("deprecated"):
        raise Refused(f"{title} is no longer kept up or given out ({c.get('disable_reason') or c.get('deprecation_reason') or 'discontinued'}). Say so and offer another one.",
                      f"{title} وقفوه وما عاد ينزل.")
    parts = {k: v for a in c.get("artifacts") or [] for k, v in a.items()}
    app = next((x for x in parts.get("app") or [] if isinstance(x, str)), "")
    if not app and "pkg" not in parts:
        raise Refused(f"{title} has an installer of its own that I can't run. Open {c.get('homepage')} for him.", f"{title} له مثبت خاص، أفتح لك موقعه.")
    sha = str(c.get("sha256") or "")
    return {"name": title, "what": c.get("desc") or "", "site": re.sub(r"^https?://(?:www\.)?([^/]+).*", r"\1", c.get("homepage") or ""), "version": str(c.get("version") or "").split(",")[0],
            "url": c["url"], "sha256": sha if re.fullmatch(r"[0-9a-f]{64}", sha) else "", "app": Path(app).stem, "pkg": not app}


def kind(p: Path) -> Path:
    """The file with its right ending, read from what is in it: some addresses give none."""
    if p.suffix.lower() in (".dmg", ".zip", ".pkg"):
        return p
    with open(p, "rb") as f:
        head = f.read(4)
        f.seek(max(0, p.stat().st_size - 512))
        end = ".zip" if head.startswith(b"PK") else ".pkg" if head == b"xar!" else ".dmg" if f.read(4) == b"koly" else ""
    if not end:
        raise Refused("What came is not a kind of file I can install.", "الملف اللي وصل مو نوع أقدر أثبته.")
    from downloader import free_name
    return p.rename(free_name(p.parent, p.name + end))


def put_in(path: str, app: str, name: str, install=None, trash=None) -> tuple[str, str]:
    """The last part, in the process of the download: into Applications, and the file she fetched to the Trash. (English, Arabic) to say."""
    import app_installer
    p = kind(Path(path))
    said = (install or app_installer.install)(str(p), app)
    if p.suffix.lower() == ".pkg":
        return f"{name} is downloaded, and its installer is open. It needs your password, so that part is yours.", f"{name} نزل ومثبته مفتوح قدامك، يحتاج كلمة سرك."
    (trash or app_installer._trash)(p)
    odd = " It's the Intel version, so it may run slower." if "Intel version" in said else ""
    return f"{name} is installed.{odd} Want me to open it? The first time, macOS asks if you're sure.", f"{name} تثبت. أفتحه لك؟ أول مرة الماك يسألك إذا أنت متأكد."
