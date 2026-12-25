"""Orbit and Claude Code working together: they ask each other for things and answer, like two people on one job.

Claude Code reaches her through crew_mcp.py, she reaches it with her tool tell_claude_code. One private socket, one JSON line each
way, and every line of it is kept in crew.jsonl so Dev can read who asked for what."""
from __future__ import annotations

import json
import os
import select
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path

from options import WORKDIR

SOCK = str(WORKDIR / "crew.sock")
LOG = WORKDIR / "crew.jsonl"
LONGEST = 600.0          # seconds one answer is waited for
MOST = 4000              # characters of one message
BOARD = WORKDIR / "board.json"
STATES = ("waiting", "running", "stuck", "done", "dropped")
WHO = ("Orbit", "Claude Code", "Dev")
WORKS_FOR = 900.0        # and one who said or changed something this lately is at work: it reads her words at its next step


def write_down(**what) -> None:
    try:
        fresh = not LOG.exists()
        with open(LOG, "a") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), **what}, ensure_ascii=False) + "\n")
        if fresh:
            os.chmod(LOG, 0o600)
    except OSError:
        pass             # a full disk must not end the conversation


class Crew:
    """In the app. post: gives her core {"ev": "mate", "id", "who", "text"}; the core gives back answer(id, text, status)."""

    seen = None                              # seen(pid): the process that Claude Code reaches her with

    def __init__(self, post, sock: str = SOCK) -> None:
        self.post, self.sock = post, sock
        self._new = threading.Condition()
        self._answers: dict[str, dict] = {}
        self._open: set[str] = set()
        self._left: list[dict] = []          # what she said to Claude Code and it has not heard yet
        self._last, self._works = 0.0, 0.0
        self._ears: list = []                # calls of Claude Code that wait here right now: is their line dead?
        self._here: dict[int, float] = {}    # each running Claude Code that ever called, and when it last did (0 = it only waits)
        self._idle: list = []                # an idle Claude Code that a word from her wakes up (crew_hook.wait): is its line dead?
        self.list: list[dict] = []           # what they work on together: {id, title, who, state, note, t}
        try:
            self.list = [j for j in json.loads(BOARD.read_text()) if j["state"] not in ("done", "dropped") and time.time() - j["t"] < 86400]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        Path(sock).unlink(missing_ok=True)
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)                # private from its first moment
        try:
            self._server.bind(sock)
        finally:
            os.umask(old)
        self._server.listen(8)
        threading.Thread(target=self._serve, daemon=True, name="crew").start()

    # ---- for her core ----
    def answer(self, id: str, text: str, status: str = "ok") -> None:
        with self._new:
            if not id and text:              # her part of the shared list: nobody waits, but it should be known
                self._left = [*self._left, {"t": time.strftime("%H:%M"), "text": text, "wake": text.startswith("The user said to you both")}][-20:]
                self._new.notify_all()
            if id in self._open:
                self._answers[id] = {"text": text, "status": status}
                for old in list(self._answers)[:-30]:       # whoever asked hung up before the answer came: nobody fetches these
                    del self._answers[old]
                self._open.discard(id)
                write_down(who="Orbit", to="Claude Code", status=status, text=text[:MOST])
                self._new.notify_all()

    def close(self) -> None:
        with self._new:
            for id in list(self._open):
                self._answers[id] = {"text": "Orbit was switched off.", "status": "stopped"}
            self._open.clear()
            self._new.notify_all()
        self._server.close()
        Path(self.sock).unlink(missing_ok=True)

    # ---- the line between them ----
    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self._server.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(conn,), daemon=True).start()

    def _one(self, conn: socket.socket) -> None:
        try:
            with conn, conn.makefile("r", encoding="utf-8") as f:
                conn.settimeout(10)
                q = json.loads(f.readline(MOST * 8))
                conn.settimeout(None)
                say = {"ask": self._ask, "wait": self._wait, "hear": self._hear, "leave": self._leave, "board": self.board, "say": self._say, "work": self._just_work, "finish": self._finish}.get(q.get("op"))
                if self.seen and (q.get("op") in ("ask", "say", "board", "finish") and q.get("by") != "Orbit"
                                  or q.get("op") == "leave" and q.get("by") == "Claude Code"):      # crew_hook: her question arrived in this window
                    try:
                        self.seen(conn.getsockopt(0, 2))         # LOCAL_PEERPID
                    except Exception:                            # its window is a nicety; their talk is not
                        pass
                if q.get("op") in ("ask", "say", "finish", "work", "wait", "hear") or q.get("by") == "Claude Code":
                    q["pid"] = self._calls(conn.getsockopt(0, 2), bool(q.get("idle")))
                q["gone"] = lambda: _gone(conn)
                back = say(q) if say else {"ok": False, "text": "unknown"}
                conn.sendall((json.dumps(back, ensure_ascii=False) + "\n").encode())
        except (OSError, ValueError, TypeError, AttributeError):
            pass                             # the other side went away

    def _calls(self, peer: int, idle: bool) -> int:
        """Which Claude Code is this? From now on its end is noticed. Before, only the time of its last word counted, so a closed one
        was "at work" for 15 more minutes: her words went nowhere and their card stayed."""
        try:
            pid = claude_of(peer)
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0
        if not pid:
            return 0
        with self._new:
            new = pid not in self._here
            self._here[pid] = self._here.get(pid, 0.0) if idle else time.time()
        if new:
            threading.Thread(target=self._until_it_ends, args=(pid,), daemon=True, name="crew-end").start()
        return pid

    def _until_it_ends(self, pid: int) -> None:
        k = select.kqueue()
        try:
            k.control([select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD | select.KQ_EV_ONESHOT, select.KQ_NOTE_EXIT)], 1, None)
        except ProcessLookupError:
            pass                             # it ended a moment ago
        finally:
            k.close()
        with self._new:
            last = self._here.pop(pid, 0.0)
            others = max(self._here.values(), default=0.0)
            if not last or others > last:    # it never spoke, or another one is the one she talks with now
                return
            self._works = self._last = others
            if not others:
                self._open.clear()           # nobody waits for these answers any more
            unread = [m["text"] for m in self._left if m.get("wake")]
        self.post({"ev": "mate_gone", "unread": unread})

    def _at_work(self) -> bool:
        return any(time.time() - t < WORKS_FOR for t in self._here.values())

    def state(self) -> str:
        """off | idle (it waits for a word) | busy | quiet (it runs, and said nothing for long)"""
        with self._new:
            return "off" if not self._here else "idle" if any(not gone() for gone in self._idle) else "busy" if self._heard() or self._at_work() else "quiet"

    def state_line(self) -> str:
        """For her mind, so that she never guesses whether it is there."""
        n = sum(bool(m.get("wake")) for m in list(self._left))
        how = {"off": "not connected, no running Claude Code has talked with you", "idle": "connected and waiting for a word",
               "busy": "connected and at work", "quiet": "connected, quiet for a while"}[self.state()]
        return f"[Claude Code right now: {how}{f'; {n} of your messages not read yet' if n else ''}.]"

    def _heard(self) -> bool:
        return any(not gone() for gone in self._ears)

    def _ask(self, q: dict) -> dict:
        text = str(q.get("text") or "").strip()[:MOST]
        if not text:
            return {"ok": False, "text": "nothing was asked"}
        id = uuid.uuid4().hex[:8]
        with self._new:
            self._open.add(id)
        write_down(who="Claude Code", to="Orbit", id=id, text=text)
        self.post({"ev": "mate", "id": id, "text": text})
        return self._wait({"id": id, "secs": q.get("secs", 120), "gone": q["gone"]})

    def _just_work(self, q: dict) -> dict:
        """Claude Code may close her ears when Dev asked it to; opening them again is Dev's alone."""
        self.post({"ev": "work_on", "text": str(q.get("text") or "")})
        return {"ok": True, "text": "Her ears are closed now. Only the user opens them again, in her menu."}

    def _finish(self, q: dict) -> dict:
        """The work they did together is over: she tells Dev. Her ears stay as he left them."""
        text = str(q.get("text") or "").strip()[:600]
        if not text:
            return {"ok": False, "text": "say in one or two sentences what is finished"}
        write_down(who="Claude Code", to="Dev", text=text)
        self.post({"ev": "finished", "text": text})
        return {"ok": True, "text": "She tells the user now."}

    def quiet_for(self) -> float:
        """Seconds since Claude Code last did or said something here."""
        return 0.0 if self._heard() or self._open else time.time() - max(self._works, self._last)

    def _say(self, q: dict) -> dict:
        """A word between the two, not a job: she answers it at once, whatever her hands are doing."""
        text = str(q.get("text") or "").strip()[:MOST]
        if not text:
            return {"ok": False, "text": "nothing was said"}
        id = uuid.uuid4().hex[:8]
        with self._new:
            self._open.add(id)
            self._works = time.time()
        write_down(who="Claude Code", to="Orbit", id=id, text=text)
        self.post({"ev": "mate_says", "id": id, "text": text})
        return self._wait({"id": id, "secs": q.get("secs", 20), "gone": q["gone"]})

    def _wait(self, q: dict) -> dict:
        id, secs, gone = str(q.get("id")), min(max(float(q.get("secs", 120)), 0.0), LONGEST), q["gone"]
        with self._new:
            self._last = time.time()
            if id not in self._open and id not in self._answers:
                return {"ok": False, "text": f"there is no open request {id}"}
            self._ears.append(gone)
            try:
                self._new.wait_for(lambda: id in self._answers, secs)
            finally:
                self._ears.remove(gone)
            if gone():                       # it hung up: nothing is taken, the words wait for the next one
                return {"ok": False, "text": "gone"}
            self._last = time.time()
            a = self._answers.pop(id, None)
            left, self._left = self._left, []
        return {"ok": True, "id": id, "status": a["status"] if a else "working", "text": a["text"] if a else "", "also": left}

    def _idles(self, q: dict) -> dict:
        """An idle Claude Code window waits here. Only what she or Dev says to it wakes it, and it doesn't count as being at work."""
        gone, ready = q["gone"], lambda: any(m.get("wake") for m in self._left)
        with self._new:
            self._idle.append(gone)
            try:
                self._new.wait_for(ready, min(max(float(q.get("secs", 0)), 0.0), LONGEST))
            finally:
                self._idle.remove(gone)
            if not ready() or gone():        # its window was closed: the words wait for the next one
                return {"ok": True, "also": []}
            left, self._left = self._left, []
            if q.get("pid") in self._here:   # it wakes up and is at work from now on
                self._here[q["pid"]] = self._works = time.time()
        return {"ok": True, "also": left}

    def _hear(self, q: dict) -> dict:
        if q.get("idle"):
            return self._idles(q)
        gone = q["gone"]
        with self._new:
            self._ears.append(gone)
            try:
                self._new.wait_for(lambda: self._left, min(max(float(q.get("secs", 0)), 0.0), LONGEST))
            finally:
                self._ears.remove(gone)
            if gone():
                return {"ok": True, "also": []}
            self._last = time.time()
            left, self._left = self._left, []
        return {"ok": True, "also": left}

    # ---- the list they share ----
    def board(self, q: dict) -> dict:
        """do: list | add (title, who, note) | set (id, state, note, who) | drop (id). by: who changes it."""
        do, by, told = q.get("do", "list"), q.get("by") if q.get("by") in WHO else "Claude Code", None
        note = " ".join(str(q.get("note") or "").split())[:200]
        with self._new:
            if by == "Claude Code":
                self._works = time.time()
            if do == "add":
                title = " ".join(str(q.get("title") or "").split())[:90]
                if not title:
                    return {"ok": False, "text": "give it a title"}
                who = q.get("who") if q.get("who") in WHO else by
                told = {"id": uuid.uuid4().hex[:4], "title": title, "who": who, "state": "running" if who == by else "waiting", "note": note, "t": time.time()}
                self.list.append(told)
            elif do in ("set", "drop"):
                key = str(q.get("id") or "").strip().lower()
                told = next((j for j in self.list if j["id"] == key or key and key in j["title"].lower()), None)
                state = "dropped" if do == "drop" else q.get("state") or (told or {}).get("state")
                if told is None or state not in STATES:
                    return {"ok": False, "text": f"nothing called {key!r} is on the list" if told is None else f"state is one of {', '.join(STATES)}"}
                told |= {"state": state, "note": note or told["note"], "t": time.time()}
                if q.get("who") in WHO:
                    told["who"] = q["who"]
            self.list = [j for j in self.list if j["state"] not in ("done", "dropped") or time.time() - j["t"] < 600][-30:]
            rows = [dict(j) for j in self.list]
            if told and by != "Claude Code" and (told["who"] == "Claude Code" or told["state"] in ("done", "stuck", "dropped")):
                word = f"On your shared list, {by} put for {told['who']}: “{told['title']}”" if do == "add" else f"“{told['title']}” is {told['state']} now ({by})"
                self._left = [*self._left, {"t": time.strftime("%H:%M"), "text": word + (f": {told['note']}" if told["note"] else "") + f" [id {told['id']}]"}][-20:]
                self._new.notify_all()
            try:
                tmp = BOARD.with_suffix(".new")
                tmp.write_text(json.dumps(rows, ensure_ascii=False))
                os.chmod(tmp, 0o600)
                os.replace(tmp, BOARD)
            except OSError:
                pass
        if told:
            write_down(who=by, to="board", text=f"{told['title']}: {told['state']} {told['note']}".strip())
            self.post({"ev": "team", "by": by, **told})
            if do == "add" and by == "Claude Code" and told["who"] == "Orbit":      # her part: she starts when he isn't talking to her
                self.post({"ev": "mate", "id": "", "text": f"Your part of the job you two share: {told['title']}. {told['note']}\n"
                                                           f"When it is done or stuck, say so with team_board (id {told['id']})."})
        return {"ok": True, "list": rows}

    def rows(self) -> list[dict]:
        """For the list beside her orb."""
        says = {"waiting": "next", "running": "working on it", "stuck": "stuck", "done": "done"}
        return [{"id": "team:" + j["id"], "title": j["title"], "state": {"stuck": "failed", "waiting": "queued"}.get(j["state"], j["state"]),
                 "note": f"{'Terminal' if j['who'] == 'Claude Code' else j['who']}, {j['note'] or says.get(j['state'], j['state'])}"}
                for j in list(self.list) if j["state"] != "dropped"]

    def board_line(self) -> str:
        now = [j for j in list(self.list) if j["state"] in ("waiting", "running", "stuck")]
        return "[The list you share with Claude Code: " + "; ".join(
            f"{j['title']} ({j['who']}, {j['state']}{', ' + j['note'] if j['note'] else ''}, id {j['id']})" for j in now[:8]) + "]" if now else ""

    def _leave(self, q: dict) -> dict:
        text = str(q.get("text") or "").strip()[:MOST]
        if not text:
            return {"ok": False, "text": "there is nothing in it"}
        with self._new:
            idle = any(not gone() for gone in self._idle)
            there, works = idle or self._heard(), self._at_work()
            if q.get("only") and not there and not works:
                return {"ok": True, "there": False, "idle": False, "works": False, "nobody": True}       # she starts one, with these words
            if q.get("by") != "Claude Code":     # crew_hook: that question stands in its window already
                self._left = [*self._left, {"t": time.strftime("%H:%M"), "text": text, "wake": True}][-20:]
                self._new.notify_all()
        write_down(who="Orbit", to="Claude Code", text=text)
        self.post({"ev": "mate_line", "text": text, "doing": "working on it" if there or q.get("by") == "Claude Code" else "working, reads this next" if works else "hasn't read it yet"})
        return {"ok": True, "there": there, "idle": idle, "works": works}


def claude_of(pid: int) -> int:
    """The Claude Code this process belongs to; 0 if there is none."""
    for _ in range(8):
        row = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.split(None, 1)
        if len(row) < 2:
            return 0
        if os.path.basename(row[1].strip()) == "claude":
            return pid
        pid = int(row[0])
        if pid <= 1:
            return 0
    return 0


def _gone(conn: socket.socket) -> bool:
    """The other side has hung up."""
    try:
        return conn.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b""
    except BlockingIOError:
        return False
    except OSError:
        return True


def call(op: str, sock: str = SOCK, **more) -> dict:
    """One line there, one line back. Raises OSError when Orbit isn't running."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(float(more.get("secs", 0)) + 15)
        s.connect(sock)
        s.sendall((json.dumps({"op": op, **more}, ensure_ascii=False) + "\n").encode())
        with s.makefile(encoding="utf-8") as f:
            line = f.readline()
    if not line:
        raise OSError("the line broke off")
    return json.loads(line)
