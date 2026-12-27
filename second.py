"""The second opinion: a slower, better listener for words the live recogniser is unsure of.

    second = Second(); ears = Ears(..., whisper=second)
    second(audio, "en") -> "what he said"      audio: float32, 16 kHz, mono, a finished clip
                        -> ""                  heard it, and nobody said a word
                        -> None                no opinion (still starting, too slow, broken, or only guessing)

"" and None must stay apart: Ears throws an utterance away on "", but keeps the live words on None. So a
failure here can never swallow something he said.

The model lives in its own process (second_server.py). When that is missing or keeps dying, the older Whisper
model takes over inside this process until it is back.
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

import made_of


def only_english() -> bool:
    """He told setup that he speaks no Arabic with her (install.NO_ARABIC). Then Arabic is no guess either: single English words came out right in 88 of 100 instead of 84."""
    return (Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit") / "voices/english-only").exists()

HERE = Path(__file__).resolve().parent
VENV = Path.home() / ".orbit" / "ears-venv" / "bin" / "python"
FALLBACK = "mlx-community/whisper-large-v3-turbo"
OWNER = ""             # a name to mend after "يا"; other names are mended by hearing.fix_names
START_LIMIT = 90.0     # a start that takes longer than this is stuck
RETRY = 300.0          # with the old model in charge, try the better one again this often


def fix_name(text: str, name: str = OWNER) -> str:
    """"يا دف" / "يدف" -> "يا ديف". Arabic writing leaves short vowels out, so a foreign name comes back with
    its long vowels missing. Only right after "يا" (calling someone), where a name is what fits."""
    bones = re.sub("[اوي]", "", name)
    if len(bones) < 2:
        return text
    loose = "[اوي]?".join(bones)
    return re.sub(rf"(?<!\w)(?:يا\s+{loose}|ي{bones})(?!\w)", f"يا {name}", text)


def owners_name() -> str:
    """"ديف" on the Mac of somebody who is called that, else "". Not for every name: with this rule "يجد" (he finds) would become "يا جود"."""
    import options
    who = options.person()
    return "ديف" if who.get("owner_ar") == "ديف" or who.get("owner") == "Dev" else ""


NOW = ("now",)         # to its writer: look at once whether it can go


def on_disk(place: str) -> bool:
    """All of this model is in the shared cache of Hugging Face."""
    hub = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub")
    return any(f.exists() for f in (hub / ("models--" + place.replace("/", "--"))).glob("snapshots/*/weights.*"))


class Whisper:
    """The plain second listener, for a Mac without the better model."""

    def transcribe(self, audio, force: bool = False) -> str:
        if not on_disk(FALLBACK):
            raise FileNotFoundError("it is not on this Mac")         # mlx_whisper would fetch 1.6 GB while he talks
        import mlx_whisper
        return (mlx_whisper.transcribe(audio, path_or_hf_repo=FALLBACK, condition_on_previous_text=False).get("text") or "").strip()


class Second:
    SMALL = made_of.EARS_SMALL.place
    ROOM = made_of.ROOM       # GB of memory in the Mac: below this the careful listener is the small one (0.6 GB on the disk, not 2.6)
    PLENTY = made_of.PLENTY # from here on the big one always, unless macOS itself says that memory is short
    NEEDS = 3.6             # GB that must be free on a Mac between the two (16 and 18 GB): the big one, and 1 GB for him

    @classmethod
    def _env(cls) -> dict:
        """The big listener on a Mac with 8 GB, or on a full one with 16, would push everything else out of the memory. The small one only where
        it is already on the disk: nothing is fetched while he talks."""
        import hardware
        hub = Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub"
        has, now = hardware.this().memory, hardware.memory()
        full = 0 < has < cls.PLENTY and has * now.free / 100 < cls.NEEDS
        small = (0 < has < cls.ROOM or full or now.tight) and (hub / ("models--" + cls.SMALL.replace("/", "--"))).is_dir()
        return {**os.environ, **({"ORBIT_SECOND_MODEL": cls.SMALL} if small and "ORBIT_SECOND_MODEL" not in os.environ else {})}

    def __init__(self, limit: float = 3.0, log=print, command=None, fallback=None, retry: float = RETRY, rest: float = 0.0) -> None:
        """limit: seconds to wait for an answer. rest: the model (2.6 GB) is only in memory while it is needed: it
        comes with the first question and goes after this many seconds without one; 0 = always there. command / fallback can be replaced in tests:
        fallback() -> (audio, prefer) -> str, loaded only when it is needed."""
        self.limit, self.log, self.retry = limit, log, retry
        self.command = command or [str(VENV), "-u", str(HERE / "second_server.py")]
        self.last: dict = {}                        # the latest answer with its numbers, for the log
        self._make_old = fallback or self._whisper
        self._old, self._old_lock, self._old_loading = None, threading.Lock(), False
        self._p: subprocess.Popen | None = None
        self._up, self._closing = False, threading.Event()
        self.rest, self._need, self._came, self._asleep = rest, threading.Event(), threading.Event(), False
        if not rest:
            self._need.set()
        self.last_start_ok = False                  # it got as far as "ready" the last time
        self._wait: dict[int, tuple[threading.Event, list]] = {}
        self._lock, self._n, self._late, self._used, self._warmed = threading.Lock(), 0, 0, 0.0, 0.0
        self._hung, self._resting = 0, False        # killed so often without one answer in time; not to be waited for now
        self._out: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True, name="second").start()
        threading.Thread(target=self._writer, daemon=True, name="second-write").start()

    # ---- outside ---------------------------------------------------------------
    @property
    def ready(self) -> bool:
        return self._up or self._old is not None

    def __call__(self, audio, prefer: str = "en") -> str | None:
        try:
            x, limit = np.nan_to_num(np.asarray(audio, np.float32).reshape(-1)), self.limit
            if self.coming:
                t = time.time()
                self.expect()
                self._came.wait(limit)
                limit -= time.time() - t
            if self._up and limit > 0.2:
                a = self._ask(x, prefer, limit)
                if a is not None:
                    self.last = a
                    return None if a.get("unsure") else fix_name(a["text"], owners_name())
            if self._old is not None:
                return self._ask_old(x, prefer)
        except Exception as e:                      # his words matter more than this opinion
            self.log(f"[second opinion failed: {type(e).__name__}: {e}]")
        return None

    @property
    def coming(self) -> bool:
        """Not in memory now, but it can be in two seconds."""
        return bool(self.rest) and not self._up and self._old is None and not self._resting

    @property
    def loading(self) -> bool:
        """On its way into the memory at this very moment."""
        return self._p is not None and self._p.poll() is None and not self._up

    def mb(self) -> float:
        import hardware
        got = hardware.of(self._p.pid) if self._up and self._p else None
        return got[0] if got else 0.0

    def used(self) -> float:
        """time.monotonic() of the last question."""
        return time.monotonic() - (time.time() - self._used)

    def give_back(self) -> None:
        """The Mac is short of memory: out of it within seconds. The next question brings it back, the small one while it stays tight."""
        if self.rest and not self._wait:
            self._used = 0.0
            self._out.put(NOW)

    def expect(self) -> None:
        """It will be needed in a moment (he speaks Arabic, or the live words look wrong): load it already."""
        self._used = time.time()
        self._need.set()

    def close(self) -> None:
        self._closing.set()
        self._need.set()
        self._out.put(None)
        p, self._up = self._p, False
        if p:
            try:
                p.stdin.close()                     # it leaves by itself when its input ends
                p.wait(1.0)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                p.kill()
        self._release()

    # ---- the process -------------------------------------------------------------
    def _run(self) -> None:
        wait, bad = 0.5, 0
        while not self._closing.is_set():
            self._need.wait()
            if self._closing.is_set():
                return
            self._asleep = False
            started, why = time.time(), ""
            if not Path(self.command[0]).exists():
                bad, why = 3, f"{self.command[0]} is missing"
            else:
                try:
                    why = self._live()
                except OSError as e:
                    why = str(e)
            self._up = False
            self._came.clear()
            self._release()
            if self._closing.is_set():
                return
            if self._asleep:
                self.log("[second opinion: not needed now, out of memory again]")
                wait, bad = 0.5, 0
                continue
            good = self.last_start_ok and time.time() - started > 30
            bad = 0 if good else bad + 1
            wait = min(wait * 2, 8) if not good else 0.5 if self._hung < 3 else min(900, 60 * 2 ** (self._hung - 3))      # too slow a Mac: 2.6 GB are not loaded for nothing for ever
            if bad >= 3:                            # it is not coming back soon: let the old model listen
                self.log(f"[second opinion: {why or 'the process keeps stopping'}; using the older model]")
                self._load_old()
                wait = self.retry
            else:
                self.log(f"[second opinion stopped{': ' + why if why else ''}; starting it again]")
            self._resting = wait > 10
            self._closing.wait(wait)
            self._resting = False

    def _live(self) -> str:
        """Start the process and read its answers until it ends. Returns why it ended, if it said so."""
        self.last_start_ok = False
        env = {**self._env(), "HF_HUB_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false"}
        p = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, env=env)
        self._p, why = p, ""
        if self._closing.is_set():
            p.kill()
        stuck = threading.Timer(START_LIMIT, lambda: self.last_start_ok or p.kill())
        stuck.daemon = True
        stuck.start()
        try:
            for line in p.stdout:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("ev") == "ready":
                    self._late, self._up, self.last_start_ok = 0, True, True
                    self._came.set()
                    self.log(f"[second opinion ready in {e.get('ms', 0) / 1000:.1f} s, {e.get('mb', 0)} MB]")
                    self._drop_old()
                elif e.get("ev") == "error":
                    why = e.get("why", "")
                elif "id" in e:
                    self._late = 0                  # late or not: it answers, so it does not hang
                    with self._lock:
                        w = self._wait.pop(e["id"], None)
                    if e.get("error"):
                        self.log(f"[second opinion: {e['error']}]")
                    if w:
                        if "text" in e:
                            w[1].append(e)
                        w[0].set()
        finally:
            stuck.cancel()
            p.wait()
        return why

    def _writer(self) -> None:
        """Its own thread, because writing to a process that hangs would hang the caller too."""
        while not self._closing.is_set():
            try:
                item = self._out.get(timeout=min(5.0, self.rest / 4) if self.rest else None)
                if item is NOW:
                    raise queue.Empty
            except queue.Empty:
                if self._up and not self._wait and time.time() - self._used > self.rest:
                    self._need.clear()
                    self._up, self._asleep = False, True
                    try:
                        self._p.stdin.close()       # it leaves by itself when its input ends
                    except (OSError, ValueError):
                        pass
                continue
            if item is None:
                return
            p, head, data = item
            try:
                p.stdin.write(head + data)
                p.stdin.flush()
            except (OSError, ValueError):
                pass                                # _run sees the exit; the caller gets no opinion

    def wake(self) -> None:
        """He has started to talk: the GPU sleeps after some seconds of rest, and waking it takes longer than
        the answer itself. Done now, it costs him nothing."""
        now = time.time()
        if self._up and now - max(self._used, self._warmed) > 5.0:
            self._warmed = now                      # not a use: he may talk for hours without needing it
            self._out.put((self._p, (json.dumps({"id": 0, "n": 0, "warm": True}) + "\n").encode(), b""))

    def _ask(self, x: np.ndarray, prefer: str, limit: float) -> dict | None:
        done, box = threading.Event(), []
        self._used = time.time()
        with self._lock:
            self._n += 1
            n = self._n
            self._wait[n] = (done, box)
        head = {"id": n, "n": len(x), "prefer": "ar" if prefer == "ar" else "en", "by": time.time() + limit}
        if only_english():
            head |= {"prefer": "en", "only": True}
        p = self._p
        self._out.put((p, (json.dumps(head) + "\n").encode(), x.tobytes()))
        if done.wait(limit):
            self._late = 0
            if box:
                self._hung = 0
            return box[0] if box else None
        with self._lock:
            self._wait.pop(n, None)
        self._late += 1
        self.log(f"[second opinion: no answer in {limit:.1f} s]")
        if self._late >= 2 and p and p.poll() is None:
            self.log("[second opinion hangs; starting it again]")
            self._up = False
            self._hung += 1
            p.kill()
        return None

    def _release(self) -> None:
        with self._lock:
            waiting, self._wait = list(self._wait.values()), {}
        for done, _ in waiting:
            done.set()

    # ---- the older model, inside this process ---------------------------------------
    def _whisper(self):
        t = Whisper()
        t.transcribe(np.zeros(16000, np.float32))

        def hear(x, prefer):
            t.prefer = prefer
            return t.transcribe(x)
        return hear

    def _load_old(self) -> None:
        with self._old_lock:
            if self._old is not None or self._closing.is_set():
                return
            try:
                self._old = self._make_old()
                self.log("[second opinion: the older model is listening]")
            except Exception as e:
                self.log(f"[second opinion: the older model is missing too ({type(e).__name__}: {e}); live words only]")

    def _drop_old(self) -> None:
        """Both models at once would hold 4 GB."""
        if self._old is None:
            return
        self._old = None
        try:
            import mlx.core as mx
            from mlx_whisper.transcribe import ModelHolder
            ModelHolder.model = ModelHolder.model_path = None
            mx.clear_cache()
        except Exception as e:
            self.log(f"[second opinion: could not free the older model: {e}]")

    def _ask_old(self, x: np.ndarray, prefer: str) -> str | None:
        box: list = []

        def work(old=self._old):
            try:
                box.append(old(x, prefer))
            except Exception as e:
                self.log(f"[second opinion, older model: {type(e).__name__}: {e}]")
        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(self.limit)
        if box:
            self.last = {"text": box[0], "engine": "old"}
        return box[0] if box else None
