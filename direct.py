"""Whole jobs in one step, without looking and clicking: a YouTube video, the right web page, a note. Each one says what it really did."""
from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.parse
import urllib.request
import zlib

from spotify import _words, like

AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"


def _get(url: str, timeout: float = 6.0) -> str:
    r = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en,ar;q=0.8", "Cookie": "SOCS=CAI"})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return f.read(4_000_000).decode("utf-8", "replace")


def _results(url: str, timeout: float = 6.0, enough: int = 9) -> str:
    """The beginning of a YouTube results page, packed and only as far as it is needed: the whole page took 5 s, this less than 2."""
    r = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en,ar;q=0.8", "Cookie": "SOCS=CAI", "Accept-Encoding": "gzip"})
    got = b""
    with urllib.request.urlopen(r, timeout=timeout) as f:
        un = zlib.decompressobj(31) if f.headers.get("Content-Encoding") == "gzip" else None
        while len(got) < 6_000_000 and (part := f.read1(65536)):
            got += un.decompress(part) if un else part
            if got.count(b'"videoRenderer":{') > enough:
                break
    return got.decode("utf-8", "replace")


def _open(url: str) -> str:
    """Opened in his browser. "" when it went well."""
    r = subprocess.run(["open", url], capture_output=True, text=True, timeout=8)
    return r.stderr.strip()[:140] if r.returncode else ""


def _score(want: list[str], title: str) -> float:
    has = _words(title)
    return sum(max((like(w, x) for x in has), default=0.0) for w in want) / max(1, len(want))


def videos(page: str) -> list[tuple[str, str, str]]:
    """[(title, channel, id)] of a YouTube results page, in its order, without the advertisements."""
    out = []
    for part in page.split('"videoRenderer":{')[1:]:
        ident = re.match(r'"videoId":"([\w-]{11})"', part)
        title = re.search(r'"title":\{"runs":\[\{"text":("(?:[^"\\]|\\.)*")', part)
        by = re.search(r'"(?:ownerText|longBylineText)":\{"runs":\[\{"text":("(?:[^"\\]|\\.)*")', part)
        if ident and title:
            out.append((json.loads(title[1]), json.loads(by[1]) if by else "", ident[1]))
    return out


def play_video(what: str, get=_results, show=_open) -> tuple[bool, str]:
    what = " ".join(what.split())
    if not what:
        return False, "Say what to play."
    import music
    music.mark(False)                                   # music.py says so itself when it is a song
    link = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(what)
    try:
        found = videos(get(link))[:8]
    except (OSError, ValueError) as e:
        found, why = [], f" ({type(e).__name__})"
    else:
        why = ""
    if not found:
        bad = show(link)
        return False, bad or f"Couldn't read the YouTube results{why}, so the results page for “{what}” is open: pick one there."
    want = _words(what)
    best = max(range(len(found)), key=lambda i: _score(want, " ".join(found[i][:2])) - 0.06 * i)       # YouTube's own order counts
    title, by, ident = found[best]
    if bad := show(f"https://www.youtube.com/watch?v={ident}"):
        return False, f"Found “{title}” but the browser didn't open: {bad}"
    others = "; ".join(f"“{t}” {i}" for n, (t, _, i) in enumerate(found) if n != best)[:330]
    return True, f"Opened “{title}” by {by} on YouTube; it starts by itself. If he meant another one: {others}"


def open_page(what: str, show=_open) -> tuple[bool, str]:
    """DuckDuckGo's own "go to the first result" (its !ducky word), followed by his browser. Reading result pages by program is refused, rightly."""
    what = " ".join(what.replace("!", " ").split())
    if not what:
        return False, "Say which page."
    if bad := show("https://duckduckgo.com/?q=" + urllib.parse.quote_plus("!ducky " + what)):
        return False, f"The browser didn't open: {bad}"
    return True, f"The first result for “{what}” is opening in the browser. Which page it is shows in the live view: if it is the wrong one, open the right address."


_NOTE = """function run(argv) { const a = JSON.parse(argv[0]), N = Application('Notes'); let n = null;
if (a.add) { if (a.title) { const f = N.notes.whose({name: {_contains: a.title}})(); if (f.length > 1) return JSON.stringify({many: f.slice(0, 5).map(x => x.name())}); n = f[0]; }
  else { n = N.selection()[0]; } if (!n) return JSON.stringify({none: true}); n.body = n.body() + a.html; }
else { n = N.Note({body: (a.title ? '<h1>' + a.head + '</h1>' : '') + a.html}); N.defaultAccount.defaultFolder.notes.push(n); n = N.notes.byId(n.id()); }
if (a.show) { N.activate(); N.show(n); }
return JSON.stringify({name: n.name(), text: n.plaintext()}); }"""


def _notes(args: dict) -> dict:
    r = subprocess.run(["osascript", "-l", "JavaScript", "-e", _NOTE, json.dumps(args)], capture_output=True, text=True, timeout=12)
    if r.returncode:
        raise OSError(r.stderr.strip()[-160:])
    return json.loads(r.stdout)


# The newest first, or the ones with these words in their name. What lies in the bin is not read, a locked one only says its name.
_READ = """function run(argv) { const a = JSON.parse(argv[0]), N = Application('Notes'), out = [];
const id = N.notes.id(), when = N.notes.modificationDate(), name = N.notes.name(), want = a.title.toLowerCase();
const order = id.map((x, i) => i).filter(i => !want || String(name[i]).toLowerCase().includes(want)).sort((x, y) => when[y] - when[x]);
for (const i of order.slice(0, a.n + 20)) { if (out.length >= a.n) break; const n = N.notes.byId(id[i]); let f = '', shut = false;
  try { f = n.container().name(); } catch (e) {} if (/^(recently deleted|المحذوفة مؤخر)/i.test(f)) continue;
  try { shut = n.passwordProtected(); } catch (e) {} out.push({name: name[i], locked: shut, text: shut ? '' : n.plaintext()}); }
return JSON.stringify(out); }"""


def read_notes(n: int = 1, title: str = "") -> list[dict]:
    """[{"name","text","locked"}] from the Notes app."""
    r = subprocess.run(["osascript", "-l", "JavaScript", "-e", _READ, json.dumps({"n": n, "title": title.strip()})], capture_output=True, text=True, timeout=12)
    if r.returncode:
        raise OSError(r.stderr.strip()[-160:])
    return json.loads(r.stdout)


def write_note(text: str, title: str = "", add: bool = False, show: bool = True, run=_notes) -> tuple[bool, str]:
    if not text.strip():
        return False, "There is nothing to write."
    body = "".join(f"<div>{html.escape(x, quote=False) or '<br>'}</div>" for x in text.strip().split("\n"))
    try:
        got = run({"title": title.strip(), "head": html.escape(title.strip(), quote=False), "html": body, "add": add, "show": show})
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return False, f"Notes didn't take it: {str(e)[:160]}"
    if got.get("many"):
        return False, "Nothing written. Several notes fit: " + "; ".join(got["many"])
    if got.get("none"):
        return False, "Nothing written: " + (f"no note is called “{title}”." if title else "no note is selected in Notes.")
    flat = lambda t: re.sub(r"\s+", "", t)                                                           # noqa: E731
    if flat(text) not in flat(got["text"]):
        return False, f"The note “{got['name']}” does not hold exactly what was written: look at it."
    return True, ("Added to" if add else "Made") + f" the note “{got['name']}”, and read back: it is all there."
