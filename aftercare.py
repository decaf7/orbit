"""When she closes she reads her own log and writes down what went wrong in real use: slow answers and where the time went,
cutting herself off, things that broke, requests that had to be repeated. Tests can't know these; the list decides what is fixed next.
Everything stays on this Mac, no model is asked, and it takes a few milliseconds.
Read it: .venv/bin/python -I aftercare.py [log file]"""
from __future__ import annotations

import json
import os
import re
import statistics as st
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
SLOW, WAITED, KEEP = 3.0, 1.5, 60                             # seconds until her first word; for a plain order; sessions kept
AT = re.compile(r"^(\d\d):(\d\d):(\d\d) ")
# An order so plain that nobody should have to think about it. What of it still waited for Claude is what the quick rules learn next.
PLAIN = re.compile(r"(?i)^\W*(?:(?:ok|okay|no|now|and|so|please|just|hey|orbit|well|i (?:said|told you to|want you to|wanted to)|طيب|يلا|الحين)[\s,.!،]+)*(?:open|close|quit|scroll|click|press|type|play|pause|minimi[sz]e|maximi[sz]e|zoom|send it|"
                   r"go (?:to|back)|ا?فتحي?|سكري?|نزلي?|شغلي?|وقفي?|كبري?|صغري?|[اأ]رسليها?)(?!\w)")
# He says that what just happened was not what he wanted.
WRONG = re.compile(r"(?i)^\W*(?:(?:ok|okay|and|but|oh|hey|orbit|طيب)\W+)*(?:no+\b(?! (?:problem|worries|need|thanks|thank you|one\b))|nope|wrong|not (?:that|this|like|what|there)\b|i (?:said|meant|told you)\b|why (?:did|didn'?t|are|do|would) you|"
                   r"you (?:didn'?t|forgot|missed|closed|opened) |that'?s (?:not|wrong)|it'?s not|it (?:didn'?t|did not|doesn'?t) work|(?:still )?nothing happened|undo that|bring (?:it|that) back|"
                   r"(?:لا+|مو|مب|غلط|قلت|قصدي|اقصد|أقصد|ليش|ما ضبطت|ما اشتغل\w*)(?=\W|$))")
NOTED = (("📝 hand:", "his hand stopped her work"), ("📝 unseen:", "she couldn't see whether it worked"), ("second opinion hangs", "the second listener hung"),
         ("still ducked with nobody", "she talked on over his words"))
SAID = re.compile(r"(?:🎙|⌨)  (.*?)  \((\w+)(?:: ([^()]*(?:\([^()]*\)[^()]*)*))?\)$")


def read(text: str) -> dict:
    """{"answers", "middle", "slowest", "problems": [{"what", "n", "seen": [lines]}]}, the worst first."""
    found: dict[str, list[str]] = {}
    add = lambda what, line: found.setdefault(what, []).append(line[:200])                          # noqa: E731
    words, turns, now, cut, hands, plain = [], [], 0, ("", -99), False, ""
    did, told, sure, order = -99, ("", -99), 1.0, ""        # when the last quick move was done; her last words; how sure her ears are of what comes next; an order that waits
    for line in text.splitlines():
        if m := AT.match(line):
            now = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        if m := SAID.search(line):
            said, kind, why = m[1], m[2], m[3] or ""
            same = [t for t, x, k in turns[-4:] if 0 <= now - t < 60 and k not in ("ignore", "aside") and len(x) > 11 and kind not in ("ignore", "aside")
                    and SequenceMatcher(None, x.lower(), said.lower()).ratio() > 0.72]
            if same:
                add("he had to say it again", line)
            if why.startswith("too unsure") or kind == "repeat":
                add("she didn't understand him", line)
            if kind != "ignore" and WRONG.match(said):
                if now - did <= 20 and did >= told[1]:
                    add("a quick move was not what he wanted", line)
                elif now - told[1] <= 20 and not told[0].endswith(("?", "؟")):       # "no" to a question is an answer
                    add("he said that her answer or work was wrong", line)
            if kind == "ask" and sure < 0.5 and now - told[1] <= 20 and told[0].endswith(("?", "؟")) and len(said.split()) <= 4:
                add("his answer to her question was heard badly", line)
            if kind == "wake" and len(said.split()) > 7:
                add("talk in the room woke her", line)
            sure, order = 1.0, line if kind in ("ask", "extend") and PLAIN.match(said) and len(said.split()) <= 9 else ""
            hands = kind == "steer"
            plain = line if kind == "ask" and len(said.split()) <= 7 and "?" not in said and PLAIN.match(said) else ""
            turns.append((now, said, kind))
        elif plain and (m := re.search(r"^\[mind \d+: ok, .* all ([\d.]+)s", line)):
            if float(m[1]) > WAITED:
                add("a plain order waited for Claude", f"{plain}   {m[1]} s")
            plain = ""
        elif order and line.endswith("[silent, nothing done]"):
            add("an order got only silence", order)
            order = plain = ""
        elif m := re.match(r"\[ears: unsure \(([\d.]+)\)", line[9:] if AT.match(line) else line):
            sure = float(m[1])
        elif m := re.search(r"💬 (.*?)  \[ok\]$", line):
            told, order = (m[1].rstrip(), now), ""
        elif what := next((w for k, w in NOTED if k in line), ""):
            add(what, line)
        elif re.search(r"📝 (?:net|mind): .*[?؟]$", line):
            add("she lost a request and asked for it again", line)
        elif re.search(r"⚡ .* -> done", line):
            did = now
        elif m := re.search(r"first word ([\d.]+)s after", line):
            words.append(float(m[1]))
            if words[-1] > SLOW:
                parts = dict(re.findall(r"(hearing|thinking|voice) (-?[\d.]+)", line))
                why = "her hands were busy" if hands else f"most of it {max(parts, key=lambda k: float(parts[k]))}" if parts else "unknown where"
                add(f"slow answer, {why}", f"{line}   after “{turns[-1][1] if turns else ''}”")
        elif "✋ he spoke over me after" in line:
            cut = (line, now)
        elif "(her own voice)" in line and 0 <= now - cut[1] <= 3 and cut[0]:
            add("she heard herself and stopped", cut[0])
            cut = ("", -99)
        elif m := re.search(r"stood still for (\d+) s: (\S+)", line):
            add(f"she stood still: {m[2]}", line)
        elif "Traceback" in line or "went on after it broke" in line:
            add("something broke inside her", line)
        elif "he got no answer" in line or "without finishing" in line or "✗" in line:
            add("she left him waiting", line)
        elif re.search(r"microphone stopped|has gone deaf|\[ears: .*Error", line):
            add("the microphone dropped", line)
        elif re.search(r"\[error\]$", line):
            add("her mind failed", line)
        elif re.search(r"⚡ .* -> (?!done)", line):
            add("a quick move failed", line)
    order = ["something broke", "a quick move was", "talk in the room", "he said that", "an order got", "she lost", "his answer", "she talked", "she left", "her mind", "she heard herself", "the microphone", "he had to", "she didn't", "she stood still", "a plain order", "slow", "a quick"]
    rank = lambda w: next((i for i, o in enumerate(order) if w.startswith(o)), 9)                   # noqa: E731
    return {"answers": len(words), "middle": round(st.median(words), 1) if words else 0, "slowest": max(words, default=0), "slow": sum(w > SLOW for w in words),
            "turns": len(turns), "problems": [{"what": k, "n": len(v), "seen": v[:3]} for k, v in sorted(found.items(), key=lambda x: (rank(x[0]), -len(x[1])))]}


def lines(r: dict) -> list[str]:
    out = [f"{r['turns']} sentences, {r['answers']} answers aloud, first word {r['middle']} s in the middle, {r['slowest']} s at worst, {r['slow']} slower than {SLOW:.0f} s"]
    for p in r["problems"]:
        out += [f"  {p['n']}x {p['what']}"] + [f"        {x}" for x in p["seen"][:2]]
    return out if r["problems"] else out + ["  nothing went wrong that she can see"]


def close(log: Path = HOME / "agent.log", home: Path = HOME) -> dict | None:
    """Called when she closes. Only counts are kept from session to session, none of the user's words."""
    r = read(log.read_text(errors="ignore"))
    if not r["turns"]:
        return None
    file = home / "aftercare.jsonl"
    old = file.read_text().splitlines()[-KEEP + 1:] if file.exists() else []
    row = {"t": int(time.time()), **{k: r[k] for k in ("turns", "answers", "middle", "slowest", "slow")}, "problems": {p["what"]: p["n"] for p in r["problems"]}}
    tmp = file.with_suffix(".tmp")
    tmp.write_text("\n".join([*old, json.dumps(row)]) + "\n")
    tmp.chmod(0o600)
    tmp.replace(file)
    return r


LOG = re.compile(r"agent-(\d{4}-\d\d-\d\d-\d{6})\.log")


def _trash(f: Path) -> bool:
    from Foundation import NSURL, NSFileManager
    return bool(NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(str(f)), None, None)[0])


def tidy(folder: Path, agreed: bool = False, days: float = 14, keep: int = 5, trash=None) -> list[str]:
    """Her own old logs go to the Trash after two weeks; the last five stay whatever their age. Only plain files with exactly the name she gives them.
    Those from before this rule stay until the user agrees ("old_logs": true in settings.json); the file .since says when it began."""
    since = folder / ".since"
    if not since.exists():
        since.touch(mode=0o600)
    began, gone = since.stat().st_mtime, []
    hers = sorted(f for f in folder.iterdir() if LOG.fullmatch(f.name) and f.is_file() and not f.is_symlink())
    for f in hers[:-keep]:
        try:
            made = time.mktime(time.strptime(LOG.fullmatch(f.name)[1], "%Y-%m-%d-%H%M%S"))
        except (ValueError, OverflowError):
            continue
        if time.time() - max(made, f.stat().st_mtime) > days * 86400 and (agreed or made > began) and (trash or _trash)(f):
            gone.append(f.name)
    return gone


if __name__ == "__main__":
    print(*lines(read(Path(sys.argv[1] if len(sys.argv) > 1 else HOME / "agent.log").read_text(errors="ignore"))), sep="\n")
