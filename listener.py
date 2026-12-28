"""The second opinion: a slower, better listener for words the live recogniser is unsure of.

    second = Second(); ears = Ears(..., whisper=second)

second(audio, "en") gives what was said, "" when it heard that nobody spoke, or None for no opinion (still starting, too slow, broken, or only
guessing). audio is a finished clip: float32, 16 kHz, mono. "" and None must stay apart: Ears throws an utterance away on "" and keeps the live
words on None, so a failure here can't swallow something that was said.

The model runs in its own process (listener_server.py). When that is missing or keeps dying, the older Whisper model listens inside this process
until it is back."""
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

import model_versions


def only_english() -> bool:
    """The user told setup that they speak no Arabic with her (install.NO_ARABIC). Then Arabic is no guess either: 88 of 100 single English words
    came out right instead of 84."""
    return model_versions.only_english(Path(os.environ.get("ORBIT_HOME") or HOME))

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
VENV = Path.home() / ".orbit" / "ears-venv" / "bin" / "python"
FALLBACK = "mlx-community/whisper-large-v3-turbo"
OWNER = ""             # the name to mend after "يا"; other names are mended by listener_choice.fix_names
START_LIMIT = 90.0     # a start that takes longer than this is stuck
RETRY = 300.0          # while the older model listens, the better one is tried again this often


def fix_name(text: str, name: str = OWNER) -> str:
    """"يا دف" / "يدف" -> "يا ديف". Arabic writing leaves short vowels out, so a foreign name can lose its long ones. Only right after "يا" (calling
    someone), where a name fits."""
    bones = re.sub("[اوي]", "", name)
    if len(bones) < 2:
        return text
    loose = "[اوي]?".join(bones)
    return re.sub(rf"(?<!\w)(?:يا\s+{loose}|ي{bones})(?!\w)", f"يا {name}", text)


def owners_name() -> str:
    """The Arabic spelling to mend, only on the Mac of somebody called that, else "". With other names this rule would do harm: "يجد" (he finds)
    would become "يا جود"."""
    import options
    who = options.person()
    return "ديف" if who.get("owner_ar") == "ديف" or who.get("owner") == "Dev" else ""


NOW = ("now",)         # tells the writer to look at once whether the model can go


def on_disk(place: str) -> bool:
    """Is all of this model in the shared cache of Hugging Face?"""
    hub = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub")
    return any(f.exists() for f in (hub / ("models--" + place.replace("/", "--"))).glob("snapshots/*/weights.*"))


class Whisper:
    """The plain second listener, for a Mac without the better model."""

    def transcribe(self, audio) -> str:
        if not on_disk(FALLBACK):
            # mlx_whisper would fetch 1.6 GB in the middle of a talk
            raise FileNotFoundError("it is not on this Mac")
        import mlx_whisper
        return (mlx_whisper.transcribe(audio, path_or_hf_repo=FALLBACK, condition_on_previous_text=False).get("text") or "").strip()


class Second:
    SMALL = model_versions.EARS_SMALL.place
    # critical for this long without a break, though everything idle has left the memory: then the small one listens
    LASTS = 60.0
    # it stays at least STAY, and critical has to be over for CALM: no going to and fro
    STAY, CALM = 1200.0, 60.0
    EASY = 600.0            # or sooner, after this long with real room for the big one
    AGAIN = 900.0           # seconds after a question in which the next one is likely
    # light: why the small one listens though the big one should ("full", "broken" or ""); _since, _back, _bad, _fine, _room: since when
    # the live words of this sentence are Arabic (set by Ears): asked in both languages then, also when setup was told English only
    arabic = False
    light, _since, _stay, _back, _bad, _fine, _room, _told = "", 0.0, STAY, -1e9, None, None, None, ""

    @staticmethod
    def _here(p) -> bool:
        return (Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub" / ("models--" + p.place.replace("/", "--"))).is_dir()

    def _meant(self) -> str:
        """Which one this person should have on this Mac: "big", or why not. Only what is on the disk counts, nothing is fetched during a talk."""
        import hardware
        english = model_versions.only_english(HOME)
        if model_versions.ears(hardware.this().memory, english)[0] is not model_versions.EARS:
            return "english" if english and model_versions.ENGLISH_SMALL else "small mac"
        return "big" if self._here(model_versions.EARS) else "missing"

    def _small(self) -> bool:
        return self._here(model_versions.EARS_SMALL) and (bool(self.light) or self._meant() != "big")

    def _env(self) -> dict:
        self._watch()
        return {**os.environ, **({"ORBIT_SECOND_MODEL": self.SMALL} if self._small() and "ORBIT_SECOND_MODEL" not in os.environ else {})}

    def _fits(self, more: float = 0.0) -> bool:
        """Is there room for the one that would come, and `more` GB besides, without anything else having to go? False when macOS doesn't say."""
        import hardware
        return hardware.pressure() < 2 and hardware.fits(more if self._up else more + (1.2 if self._small() else 3.6)) is True

    def _over(self) -> bool:
        """Unused for so long that it goes. While the Mac has room it stays longer, because loading it again and again costs more."""
        idle = time.time() - self._used
        return idle > self.rest and (idle > max(self.rest, self.STAY) or not self.rest or self._used == 0.0 or not self._fits(1.0))

    @property
    def precious(self) -> bool:
        """The big one: everything else goes before it."""
        return not self._small()

    def _watch(self) -> None:
        """Moves somebody from the big listener to the small one after a minute of critical memory, and back when that is long over."""
        import hardware
        m, now = hardware.memory(), time.monotonic()
        self._bad = None if m.pressure < 4 else now if self._bad is None else self._bad
        self._fine = now if self._bad is None and self._fine is None else None if self._bad is not None else self._fine
        self._room = None if not self.light or m.tight or hardware.fits(3.6) is not True else now if self._room is None else self._room
        if not self.light:
            if self._bad is not None and now - self._bad >= self.LASTS and self._meant() == "big" and self._here(model_versions.EARS_SMALL) and self.nothing_else():
                self.light, self._since = "full", now
                # full again so soon: longer this time
                self._stay = min(3600.0, self._stay * 2) if now - self._back < 3600 else self.STAY
        elif self.light == "full" and self._up and not self._on_small and self._bad is None:
            self.light = ""                         # it passed before the big one had to go
        elif (now - self._since >= self._stay or self._room is not None and now - self._room >= self.EASY) and self._fine is not None and now - self._fine >= self.CALM \
                and time.time() - self._used > self.CALM and not self._wait and not self.talk():
            broken, self.light, self._back = self.light == "broken", "", now
            if self._up:
                self.give_back()                    # the big one comes with the next words
            if not broken:                          # after "broken" the big one is only tried again; _live says when it is back
                self._say("")

    def _say(self, what: str) -> None:
        """Says it once for each change; what will not change on this Mac is said once and never again."""
        for_good, mark = what in ("small mac", "missing"), HOME / "voices" / "listener-told"
        if what == self._told or for_good and mark.exists():
            return
        self._told = what
        try:
            self.tell and self.tell(what)           # before the mark: a folder that can't be written must not make it silent
            if for_good:
                mark.parent.mkdir(parents=True, exist_ok=True)
                mark.touch()
        except Exception as e:                      # a note must never cost her ears
            self.log(f"[second opinion: {type(e).__name__}: {e}]")

    def _heard(self, a: dict) -> None:
        """Somebody who wanted no Arabic speaks it after all: from now on the listener for both languages, if it is on this Mac."""
        if a.get("lang") == "ar" and not a.get("unsure") and len(str(a.get("text", "")).split()) >= 2 and model_versions.only_english(HOME):
            try:
                (HOME / "voices" / "arabic-spoken").touch()
            except OSError as e:
                self.log(f"[second opinion: {e}]")
            if self._on_small and not self._small():
                self._used = 0.0                # it goes when nobody speaks, and the big one comes with the next words

    def __init__(self, limit: float = 3.0, log=print, command=None, fallback=None, retry: float = RETRY, rest: float = 0.0, tell=None, talk=lambda: False, nothing_else=lambda: True) -> None:
        """limit: seconds to wait for an answer. rest: the model (2.6 GB) comes with the first question and may go after this many seconds without one,
        later while the Mac has room (_over); 0 = always there. command and fallback can be replaced in tests; fallback() -> (audio, prefer) -> str, loaded
        only when it is needed. tell(what): which one listens now (App.listens). talk(): somebody speaks right now, so nothing changes. nothing_else():
        whatever else is idle has already left the memory."""
        self.tell, self._on_small = tell, False
        self.talk, self.nothing_else = talk, nothing_else
        self.limit, self.log, self.retry = limit, log, retry
        self.command = command or [str(VENV), "-u", str(HERE / "listener_server.py")]
        self.last: dict = {}                        # the latest answer with its numbers, for the log
        self._make_old = fallback or self._whisper
        self._old, self._old_lock = None, threading.Lock()
        self._p: subprocess.Popen | None = None
        self._up, self._closing = False, threading.Event()
        self.rest, self._need, self._came, self._asleep = rest, threading.Event(), threading.Event(), False
        if not rest:
            self._need.set()
        self.last_start_ok = False                  # it got as far as "ready" the last time
        self._wait: dict[int, tuple[threading.Event, list]] = {}
        self._lock, self._n, self._late, self._used, self._warmed, self._asked = threading.Lock(), 0, 0, 0.0, 0.0, 0.0
        self._hung, self._resting = 0, False        # killed so often without an answer in time; not to be waited for now
        self._out: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True, name="second").start()
        threading.Thread(target=self._writer, daemon=True, name="second-write").start()

    # ---- outside ----
    @property
    def ready(self) -> bool:
        return self._up or self._old is not None

    def __call__(self, audio, prefer: str = "en") -> str | None:
        try:
            x, limit = np.nan_to_num(np.asarray(audio, np.float32).reshape(-1)), self.limit
            if self.coming:
                t, arabic = time.time(), self.arabic
                self.expect()
                self._came.wait(limit)
                self.arabic = self.arabic or arabic     # the next sentence may have begun meanwhile, and nothing is known of its words yet
                limit -= time.time() - t
            if self._up and limit > 0.2:
                a = self._ask(x, prefer, limit)
                if a is not None:
                    self.last = a
                    self._heard(a)
                    return None if a.get("unsure") else fix_name(a["text"], owners_name())
            if self._old is not None:
                return self._ask_old(x, prefer)
        except Exception as e:                      # what was said matters more than this opinion
            self.log(f"[second opinion failed: {type(e).__name__}: {e}]")
        return None

    @property
    def coming(self) -> bool:
        """Not in memory now, but it can be in two seconds."""
        return bool(self.rest) and not self._up and self._old is None and not self._resting

    @property
    def loading(self) -> bool:
        """On its way into memory right now."""
        return self._p is not None and self._p.poll() is None and not self._up

    def mb(self) -> float:
        import hardware
        got = hardware.of(self._p.pid) if self._up and self._p else None
        return got[0] if got else 0.0

    def used(self) -> float:
        """time.monotonic() of the last question."""
        return time.monotonic() - (time.time() - self._used)

    def give_back(self) -> None:
        """The Mac is short of memory: it leaves within seconds. The next question brings it back."""
        if self.rest and not self._wait:
            self._used = 0.0
            self._out.put(NOW)

    def expect(self) -> None:
        """It will be needed in a moment (Arabic is spoken, or the live words look wrong): load it already."""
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

    # ---- the process ----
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
            if bad == 2 and not self.last_start_ok and not self._on_small and self._here(model_versions.EARS_SMALL) and "ORBIT_SECOND_MODEL" not in os.environ:
                # twice not even ready: the small one is better than none
                self.light, self._since, bad, wait = "broken", time.monotonic(), 0, 0.5
                # and again after the last try: longer this time
                self._stay = min(3600.0, self._stay * 2) if self._since - self._back < 3600 else self.STAY
            # on a Mac that is too slow 2.6 GB are not loaded again and again for nothing
            wait = min(wait * 2, 8) if not good else 0.5 if self._hung < 3 else min(900, 60 * 2 ** (self._hung - 3))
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
        """Starts the process and reads its answers until it ends. Returns why it ended, if it said so."""
        self.last_start_ok = False
        env = self._env()
        self._on_small = env.get("ORBIT_SECOND_MODEL") == self.SMALL
        env = {**env, "HF_HUB_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false"}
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
                    if self._on_small and (what := self.light or self._meant()) != "english":
                        self._say(what)
                    elif not self._on_small and self._told == "broken":
                        self._say("")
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
        """On a thread of its own, because writing to a process that hangs would hang the caller too."""
        while not self._closing.is_set():
            try:
                item = self._out.get(timeout=min(5.0, self.rest / 4) if self.rest else None)
                if item is NOW:
                    raise queue.Empty
            except queue.Empty:
                try:
                    self._watch()
                except Exception as e:              # trouble with these numbers must not cost her ears
                    self.log(f"[second opinion: {type(e).__name__}: {e}]")
                if self._up and not self._wait and not self.talk() and self._over():
                    self._need.clear()
                    # who asks at this very moment waits for the next one instead of getting no answer
                    self._came.clear()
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
            except (OSError, ValueError):           # _run sees the exit; the caller gets no opinion
                try:
                    p.stdin.close()                 # else what could not be written is tried again when the pipe is thrown away, and that ends in a traceback
                except (OSError, ValueError):
                    pass

    def wake(self) -> None:
        """Somebody starts to talk. The GPU sleeps after some seconds of rest and waking it takes longer than the answer, so it is woken now."""
        now = time.time()
        if self.coming and now - self._asked < self.AGAIN and self._fits():
            self.expect()                           # it was needed in this talk: loaded during the words, not after the last one
        if self._up and now - max(self._used, self._warmed) > 5.0:
            self._warmed = now                      # not a use: somebody can talk for hours without needing it
            self._out.put((self._p, (json.dumps({"id": 0, "n": 0, "warm": True}) + "\n").encode(), b""))

    def _ask(self, x: np.ndarray, prefer: str, limit: float) -> dict | None:
        done, box = threading.Event(), []
        self._used = self._asked = time.time()
        with self._lock:
            self._n += 1
            n = self._n
            self._wait[n] = (done, box)
        head = {"id": n, "n": len(x), "prefer": "ar" if prefer == "ar" else "en", "by": time.time() + limit}
        if (only := only_english() and not self.arabic):
            head |= {"prefer": "en", "only": True}
        p = self._p
        self._out.put((p, (json.dumps(head) + "\n").encode(), x.tobytes()))
        if done.wait(limit):
            self._late = 0
            if box:
                self._hung = 0
                box[0]["only"] = only               # Ears: no answer to Arabic words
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

    # ---- the older model, inside this process ----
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
        """Both models at once would take 4 GB."""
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
