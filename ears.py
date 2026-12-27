"""Her ears: the microphone in, conversation events out.

    native/orbit-ear   the microphone; macOS removes what the Mac itself plays
    vad.py             is a person speaking right now?
    native/orbit-hear  live words, English and Arabic side by side, on the Neural Engine
    turn.py            did he finish, or is he only thinking?

Nothing here decides what to do about what he said. Every `speech_start` ends in exactly one `turn` or
`dropped`, and each `dropped` says why.
"""
from __future__ import annotations

import difflib
import errno
import json
import os
import queue
import re
import select
import struct
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import hearing
import voice_message

SR, BLOCK = 16000, 512            # 32 ms blocks: the speech detector's window
SEC = SR / BLOCK                  # blocks per second
NATIVE = Path(__file__).resolve().parent / "native"
PREROLL = int(0.35 * SEC)         # sound kept from before he was noticed, so first words are whole
ONSET, ONSET_LOUD = 3, 5          # voiced blocks (of the last 7) that start an utterance: quiet Mac / Mac playing
SURE = int(0.32 * SEC)            # this much voice is a person talking, not a cough
MAX_TURN = int(45 * SEC)
CALL_APPS = re.compile(r"facetime|zoom|teams|slack|discord|whatsapp|telegram|webex|skype|voicememos|quicktime|"
                       r"chrome|safari|firefox|edgemac|arc|obs", re.I)
# A sentence that stops on one of these isn't over yet.
_OPEN = re.compile(r"(?:\b(?:and|then|to|the|a|an|my|of|for|with|in|on|at|from|or|but|because|so|if|that|is|are|can|"
                     r"could|like|um+|uh+)|(?:^|\s)(?:و|ثم|بعدين|في|على|من|الى|إلى|عن|مع|او|أو|لكن|عشان|اللي|يعني|ابي|أبي|ابغى|أبغى|لأن|لان|حق|حقت|حقة))"
                     r"[\s,.…]*$", re.I)
# These end in one of those words and are finished all the same: "zoom in", "copy that", "what is that", "I think so". Taking them for half a sentence
# cost a second and more of silence, and "copy that" even went to her mind.
WHOLE = re.compile(r"(?:\b(?:copy|undo|redo|save|paste|delete|do|did|done|doing|stop|after|before|like|about|what(?:'?s| is| was)|who(?:'?s| is| was)|where(?:'?s| is)|how(?:'?s| is)) that"
                   r"|\bzoom (?:back )?in|\b(?:log|sign|plug) (?:me |it )?in|^\W*(?:come|go|hold|hang) on|\b(?:turn|switch|put|leave|keep) (?:it|that|this|them|him|her)(?: back)? on"
                   r"|\b(?:turn|switch) (?:the |my )?(?:sound|music|lights?|wifi|wi-fi|bluetooth|dark mode|light mode|voice|mic|microphone|captions|subtitles)(?: back)? on"
                   r"|\b(?:i|we) (?:don'?t )?(?:think|hope|guess|believe|suppose) so|\b(?:said|told (?:you|me)) so"
                   r"|\bwhere (?:are|is|was|were) (?:you|he|she|it|they|that|this) (?:from|at)|\bwhat(?:'?s| is| are| was) (?:it|this|that|these|those|they) (?:for|about|of)"
                   r"|\b(?:what|which) (?:\w+[ -]){0,3}?(?:am i|are we|is (?:this|my|the) (?:mac|computer|laptop)) (?:currently |now )?(?:on|in|(?:connected|signed in|logged in|logged) to)"      # "what wifi am I on"
                   r"|\b(?:what|who|which \w+) are you (?:still )?(?:(?:wait|watch|look)ing for|looking at|listening to|working on|talking (?:to|about|with))"
                   r"|\bhow long (?:has|have|had) (?:\w+ ){1,3}been (?:switched |turned )?on|^\W*is (?:the |my )?(?:sound|music|wifi|wi-fi|bluetooth|dark mode|night shift|vpn|mic|microphone|camera|hotspot|low power mode) (?:still )?on"
                   r"|\b(?:what|where|who|how) (?:it|that|this|he|she) is|\b(?:as (?:\w+ )?as|if|yes,?|sure,?|course) (?:you|i|we|she|he) can|\bwhat (?:time|day) it is)"
                   r"[\s,.…]*$", re.I)


class _Hanging:
    """Used like the pattern itself: .search(text) is something when he stopped in the middle of a sentence."""
    rx = _OPEN

    def search(self, text: str):
        return None if WHOLE.search(text) else self.rx.search(text)


HANGING = _Hanging()


def norm(t: str) -> list[str]:
    """Words for comparing: lower case, no punctuation or Arabic vowel marks, one spelling of alef/ya/ta."""
    t = re.sub(r"[\u064b-\u065f\u0670\u0640\u200e\u200f]", "", (t or "").lower())
    t = t.translate(str.maketrans("أإآىة", "اااية"))
    return re.sub(r"[^\w\s]", " ", t.replace("'", "").replace("’", "")).split()


def like(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.75)


def overlap(text: str, hers: str) -> float:
    """Share of these words that are in her sentence."""
    w, h = norm(text), set(norm(hers))
    return sum(any(like(x, y) for y in h) for x in w) / len(w) if w else 0.0


def strip_echo(text: str, hers: str) -> str:
    """Take her own words out of a transcript that mixes both voices; what's left is his part, or ""."""
    raw = text.split()
    toks = [(norm(w) or [""])[0] for w in raw]
    h = norm(hers)
    if not h or not raw:
        return text
    hit = [any(like(t, y) for y in h) if t else True for t in toks]
    keep = [True] * len(raw)
    i = 0
    while i < len(raw):          # a run of her words is echo; one shared word inside his sentence is his
        j = i
        while j < len(raw) and hit[j]:
            j += 1
        if j - i >= 3 or (j > i and (i == 0 or j == len(raw)) and j - i >= 2) or j - i == len(raw):
            keep[i:j] = [False] * (j - i)
        i = max(j, i + 1)
    return " ".join(w for w, k in zip(raw, keep) if k).strip(" ,.")


STOPS = re.compile(r"(?i)\b(?:stop|wait|quiet|enough|no|orbit|hold on|shut up|cancel)\b|وقف|اسكت|بس|خلاص|لحظة|لا|أوربت|اوربت")     # these always get through


@dataclass
class Utt:
    n: int
    over_her: bool
    t0: float
    start: float                                    # position in the audio sent to the recogniser, seconds
    audio: list = field(default_factory=list)
    voiced: int = 0
    silent: int = 0
    blip: bool = False                              # the last block was the first sound after a pause
    peak: float = 0.0
    sure: bool = False
    over: bool = False
    end: float = float("inf")
    t_end: float = 0.0
    flush: int = 0                                  # number of the last finalise asked for
    raw: list = field(default_factory=list)         # the untouched sound of it, when she spoke at the same time
    flushed_here: bool = False                      # already asked during this pause
    early: tuple | None = None                      # (how much of it was voiced, the careful listener's words) from a pause
    asked: int = -1                                 # voiced blocks when that was asked for
    done: float = -1.0                              # how finished it sounded at the last pause
    paused: bool = False
    shown: str = ""
    helper: int = 0                                 # which recogniser heard it (they are replaced)
    torn: bool = False                              # that one was not there from the first word on: it got the sentence later, in one go


class Faults:
    """An error in one line of sound or words must not end the thread that carries all of them. Told the first time, then every hundredth."""

    def __init__(self, log, what: str) -> None:
        self.log, self.what, self.seen = log, what, {}

    def __call__(self, e: Exception) -> None:
        key = f"{type(e).__name__}: {e}"
        n = self.seen[key] = self.seen.get(key, 0) + 1
        if n == 1 or n % 100 == 0:
            self.log(f"[ears: {self.what}: {key}{f' ({n} times)' if n > 1 else ''}]")
        if len(self.seen) > 50:
            self.seen.clear()


class Hear:
    """The live recogniser process. Survives crashes; `ok` is False while it is away.
    Nothing here waits for it: what does not fit into its pipe waits in `rest`, and one that takes no sound is ended."""

    STUCK = 2.0                                     # seconds a piece of sound may wait for it (its pipe holds one second more)

    def __init__(self, on_words, names=(), log=print) -> None:
        self.on_words, self.names, self.log = on_words, list(names), log
        self.born, self.planned = time.monotonic(), False
        self.on_new = None                          # called for every new process: its clock starts at 0
        self.on_ready = None                        # called with `go` when it listens; go(sound) gives it that sound first
        self.rest: deque = deque()                  # [since when, bytes] that did not fit into the pipe
        self.ok, self.closing = False, False
        self.over = threading.Event()               # set by close(): nobody sleeps on after that
        self.lock, self.cv = threading.Lock(), threading.Condition()
        self.sent, self.flushes, self.flushed = 0, 0, 0
        self.p: subprocess.Popen | None = None
        threading.Thread(target=self._run, daemon=True, name="hear").start()

    def _run(self) -> None:
        falls, fault = 0, Faults(self.log, "live words")         # falls: in a row that did not last 20 s
        while not self.closing:
            ready = None
            try:
                p = subprocess.Popen([str(NATIVE / "orbit-hear"), *self.names], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            except OSError as e:
                self.log(f"[ears: live words unavailable: {e}]")
                if e.errno not in (errno.EAGAIN, errno.ENOMEM):
                    return
                falls += 1                          # the Mac is full right now, that passes
                self.over.wait(self._pause(falls))
                continue
            os.set_blocking(p.stdin.fileno(), False)
            with self.lock:
                self.p, self.sent, self.flushes = p, 0, 0
                self.rest.clear()
                self.born = time.monotonic()
                if self.closing:                    # closed while it was being started
                    p.kill()
            with self.cv:
                self.flushed = 0
            if self.on_new:
                self.on_new()
            for line in p.stdout:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                try:
                    k = e.get("ev")
                    if k == "ready":
                        ready = time.monotonic()
                        (self.on_ready or (lambda go: go()))(self._go)
                        self.log("[ears: live words ready, English and Arabic]")
                    elif k in ("part", "final"):
                        self.on_words(e)
                    elif k == "flushed":
                        with self.cv:
                            self.flushed = max(self.flushed, e["n"])
                            self.cv.notify_all()
                    elif k in ("error", "installing"):
                        self.log(f"[ears: {line.decode(errors='replace').strip()}]")
                        if k == "error" and e.get("lang") and ready and time.monotonic() - ready > 20:      # one of the two languages ended in the middle, the process goes on without it. At the start it means: not on this Mac
                            self.restart()
                except Exception as err:  # noqa: BLE001
                    fault(err)
            self.ok = False
            p.kill()                                # it may only have closed its output
            p.wait()
            with self.cv:
                self.flushed = 1 << 30              # nobody waits for a process that is gone
                self.cv.notify_all()
            falls = 0 if ready is not None and time.monotonic() - ready > 20 else falls + 1       # "ready" alone is no proof: one that died right after it was started twice a second
            if self.planned and not self.closing:
                self.planned = False                # a fresh one at once, no waiting
            elif not self.closing:
                self.log("[ears: live words stopped; starting them again]")
                self.over.wait(self._pause(falls))

    @staticmethod
    def _pause(falls: int) -> float:
        """Seconds before the next start: 0.5, 0.5, 1, 2, 4, 8, 10 ... and once a minute after the twentieth."""
        return 60.0 if falls >= 20 else min(0.5 * 2 ** max(0, falls - 1), 10.0)

    def _go(self, sound=()) -> None:
        """It listens. First it gets what he has said of this sentence so far, from now on every piece as it comes."""
        with self.lock:
            self.sent, self.ok = sum(map(len, sound)), True
            if len(sound):
                self._write(b"".join(map(self._frame, sound)))

    @staticmethod
    def _frame(x: np.ndarray) -> bytes:
        return struct.pack("<I", len(x)) + x.astype(np.float32).tobytes()

    def _write(self, data: bytes) -> None:
        """With self.lock. Never waits: the thread of the microphone comes through here."""
        if not self.rest:
            data = data[self._put(data):]
            if not data:
                return
            threading.Thread(target=self._push_on, args=(self.p,), daemon=True, name="hear-rest").start()
        self.rest.append([time.monotonic(), memoryview(data)])

    def _put(self, data) -> int:
        """How much of it the pipe took."""
        try:
            return os.write(self.p.stdin.fileno(), data)
        except BlockingIOError:
            return 0
        except (OSError, ValueError, AttributeError):
            return len(data)                        # it is gone: _run notices and starts a new one

    def _push_on(self, p) -> None:
        """Only while its pipe is full: the rest goes in, in order, as it reads on. If it does not, it is ended."""
        gate = select.poll()
        try:
            gate.register(p.stdin.fileno(), select.POLLOUT)
        except ValueError:
            return                                  # closed
        while True:
            with self.lock:
                if p is not self.p or self.closing:
                    return
                while self.rest:
                    since, data = self.rest[0]
                    n = self._put(data)
                    if n < len(data):
                        self.rest[0][1] = data[n:]
                        break
                    self.rest.popleft()
                if not self.rest:
                    return
                left = since + self.STUCK - time.monotonic()
                if left <= 0:
                    self.restart()
            if left <= 0:
                self.log(f"[ears: the live words took no sound for {self.STUCK:.0f} s; starting them again]")
                return
            gate.poll(left * 1000)

    def feed(self, x: np.ndarray) -> None:
        with self.lock:
            if self.ok:                             # while it is away the sentence is kept in Ears, and given to the next one whole
                self._write(self._frame(x))
                self.sent += len(x)

    def flush(self) -> int:
        with self.lock:
            if self.ok:
                self._write(struct.pack("<I", 0))
                self.flushes += 1
            return self.flushes

    def wait(self, n: int, timeout: float) -> bool:
        """Until finalise number n is complete (normally 30-60 ms). Asked right after it handed out a chunk
        of words it can stall until more sound comes, so it gets a nudge of silence."""
        end = time.time() + timeout
        while self.ok:
            with self.cv:
                if self.cv.wait_for(lambda: self.flushed >= n, min(0.12, max(0.0, end - time.time()))):
                    return True
            if time.time() >= end:
                return False
            self.feed(np.zeros(SR // 10, np.float32))
            self.flush()
        return False

    def pos(self) -> float:
        return self.sent / SR

    def refresh(self) -> None:
        """A fresh one before the old one can wear out."""
        self.planned = True
        self.restart()

    def restart(self) -> None:
        """It can go deaf without stopping: it takes the sound and writes nothing. _run starts a new one."""
        self.ok = False
        if self.p and self.p.poll() is None:
            self.p.kill()

    def close(self) -> None:
        self.closing = True
        self.over.set()
        with self.lock:
            if self.p:
                try:
                    self.p.stdin.close()
                except OSError:
                    pass
                self.p.kill()                       # a frozen one would not notice


class Cleaner:
    """Echo removal in Python, for when macOS voice processing can't be used (a call has the mic)."""

    def __init__(self, sysaudio, log=print) -> None:
        self.sys, self.log, self.pos = sysaudio, log, -10 ** 9
        self.quick, self.heard, self.first = self.QUICK, 0.0, deque(maxlen=94)         # 3 s
        self.ec, self.shift, self.raw, self.next, self.clock = None, getattr(sysaudio, "early", 0.09), deque(maxlen=200), 0.0, 0.0

    def __call__(self, x: np.ndarray, t: float) -> np.ndarray:
        import aec
        self.raw.append(x)
        due = self.clock + len(x) / SR                  # blocks come in bursts; counted in samples both sounds stay side by side
        self.clock = t = t if abs(t - due) > 0.08 else due + 0.002 * (t - due)
        if not (self.sys and self.sys.ok and self.sys.playing(1.5, t)):
            return x
        if self.ec is None:
            self.ec = aec.EchoCanceller()
        if t > self.next and len(self.raw) >= 190 and not hasattr(self.sys, "read"):       # exact timing needs no tuning, and tuning costs the filter all it has learnt
            self.next = t + 8
            mic = np.concatenate(self.raw)
            ref = self.sys.window(len(mic) / SR + 0.5, t)
            if float(np.sqrt(np.mean(ref ** 2))) > 0.003:
                threading.Thread(target=self._tune, args=(mic, ref), daemon=True).start()
        if hasattr(self.sys, "read"):                   # sample after sample: one that is skipped or read twice undoes what the filter has learnt
            i = self.sys.at(t - self.shift - len(x) / SR)
            self.pos = i if abs(i - self.pos) > 480 else self.pos
            ref, self.pos = self.sys.read(self.pos, len(x)), self.pos + len(x)
        else:
            ref = self.sys.window(len(x) / SR, t - self.shift)
        if not len(ref):
            return x
        out = self.ec.process(x, ref)[:len(x)]
        out = np.pad(out, (0, len(x) - len(out)))
        if self.quick and hasattr(self.sys, "read"):
            self._learn_quickly(x, ref, out)
        return out

    QUICK = (0.7, 1.2, 1.8, 2.6, 4.0)                         # seconds of her voice after which the room is learnt from what was heard so far

    def _learn_quickly(self, x, ref, out) -> None:
        """Her first seconds are the worst: the filter has not learnt the room yet, she hears herself and stops. It gets those same
        seconds four times over, and takes over only when it really removes more. 0.03 s of work, five times in all."""
        import aec
        self.first.append((x, ref, out))
        self.heard += len(x) / SR if len(ref) == len(x) and float(np.sqrt(np.mean(ref ** 2))) > 0.003 else 0.0
        if self.heard < self.quick[0]:
            return
        self.quick = self.quick[1:]
        a = [np.concatenate(k) for k in zip(*[b for b in self.first if len(b[1]) == len(b[0])])]
        new = aec.EchoCanceller()
        for _ in range(4):
            y = new.process(a[0], a[1])
        n = min(len(y), int(0.8 * SR))
        if n and np.mean(y[-n:] ** 2) < 0.64 * np.mean(a[2][-n:] ** 2):
            self.ec = new                           # with its own leftover samples: they follow on what it has just heard
        if not self.quick:
            self.first.clear()

    def _tune(self, mic, ref) -> None:
        import aec
        try:
            sh = aec.best_shift(mic, ref)
        except Exception as e:
            self.log(f"[ears: echo timing failed: {e}]")
            return
        if sh is not None:
            self.shift, self.pos = sh, -10 ** 9


class Ears:
    player, players, held, _usual = False, None, False, ()          # see __init__

    def __init__(self, emit, prefer: str = "en", names=(), sysaudio=None, whisper=None,
                 complete=None, detector=None, turn_end=None, hear=None, log=print, known=(), clips=None) -> None:
        """whisper(audio, prefer) -> text: a slower second opinion, asked only when the live words are unsure.
        complete(text, lang) -> bool: this is already a whole simple command, no need to wait for more.
        names: hers. known: all names worth hearing right (hearing.names()). clips: hearing.Clips or None.
        detector/turn_end/hear can be replaced in tests."""
        self.emit, self.prefer, self.sys = emit, prefer, sysaudio
        self.whisper, self.complete, self.log = whisper, complete or (lambda t, l: False), log
        if detector is None:
            import vad
            detector = vad.SpeechDetector()
        self.vad = detector
        self.turn_end = turn_end if turn_end is not None else self._load_turn()
        self.known, self.clips = list(known) or list(names), clips
        self.words = hear or Hear(self._on_words, self.known, log)
        if hear is not None:
            hear.on_words = self._on_words
        self.words.on_new, self.words.on_ready = self._new_words, self._words_ready
        self._helper = 0                            # counts the recognisers
        self._missed, self._revived = 0, 0.0        # turns in a row without live words; when it was last restarted
        self._used, self._quiet_t = 0, time.monotonic()         # sentences this recogniser has had; when he last spoke
        self._blind = 0                             # turns in a row that nobody could read
        self._block_t = time.monotonic()            # when the last sound came in (this clock stands still while the Mac sleeps)
        self._mic_kicked, self._words_ok_t = -1e9, time.monotonic()
        self.names = [norm(n)[0] for n in names if norm(n)]
        self.mode, self.source = "voice", "none"
        self.in_call = False
        self._p: subprocess.Popen | None = None
        self._cleaner = Cleaner(sysaudio, log)
        self._stopping = threading.Event()
        self._paused = False
        self._her = (False, "", 0.0)                # talking?, what, when that last changed
        self._lock = threading.RLock()
        self._utt: Utt | None = None
        self._n = 0
        self._pre: deque = deque(maxlen=PREROLL)
        self._recent: deque = deque(maxlen=7)
        self._floor, self._leak, self._lvl = 0.0008, 0.004, 0
        self.player = False                         # another app is playing something (app.py looks every moment)
        self.players = None                         # asks that at once; for the end of a sentence
        self._usual: deque = deque(maxlen=30)       # how loud he was in his last clear sentences
        self._finals: list[dict] = []
        self._part: dict[str, dict] = {}
        self._jobs: queue.Queue = queue.Queue()

        self._stats = {"turns": 0, "dropped": 0, "wait": deque(maxlen=50)}
        threading.Thread(target=self._finisher, daemon=True, name="ears-finish").start()

    _shown = 0.0                                    # the last loudness the face was told
    tap_voice = None                                # tap_voice(on): her own voice is needed here, or no longer

    def _load_turn(self):
        import turn
        if turn.available():
            return turn.TurnEnd()
        self.log("[ears: turn model missing; using pauses only]")
        return None

    # ---- outside ---------------------------------------------------------------
    def start(self) -> None:
        self._block_t = self._words_ok_t = time.monotonic()
        threading.Thread(target=self._mic, daemon=True, name="ears-mic").start()
        threading.Thread(target=self._guard, daemon=True, name="ears-guard").start()

    def stop(self) -> None:
        self._stopping.set()
        self.words.close()
        if p := self._p:
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(1.0)                         # it gives his microphone back by itself; a frozen one would keep it
            except subprocess.TimeoutExpired:
                p.kill()
            except AttributeError:
                pass

    def pause(self, on: bool) -> None:
        self._paused = bool(on)

    def her_voice(self, on: bool, text: str = "") -> None:
        self._her = (bool(on), text or self._her[1], time.time())

    _off = False

    def listen(self) -> None:
        """The microphone is only on while somebody listens: with closed ears it is let go of (it went on for hours, a sixth of a
        processor and a Mac that could not sleep, and threw everything away)."""
        off = bool(self.deaf)
        if off != self._off:
            self._off, self._block_t = off, time.monotonic()
            self._tell("off" if off else "on")

    def pin(self, uid: str) -> None:
        """Stay on this microphone, whatever the Mac's own choice is ("" = follow the Mac again)."""
        self.pinned = uid
        self._tell("device " + uid if uid else "device")

    _saying = _kept = False

    def _hold(self, on: bool) -> None:
        """She speaks into a chat: the Mac's input becomes a silent cable. Her ear stays on his own microphone, so "stop" still reaches her."""
        self._saying, self._kept = on, False
        if on:
            try:
                uid = voice_message.WAS.read_text().strip()
            except OSError:
                return
            self.pin(uid)                           # first the microphone, then the mode: the "plain" that is reported next is his
            self.set_mode("plain")
        else:
            self.pin("")
            self.set_mode("plain" if self.in_call else "voice")

    def _tell(self, line: str) -> None:
        try:
            self._p.stdin.write((line + "\n").encode())
            self._p.stdin.flush()
        except (AttributeError, OSError, ValueError):
            pass                                    # the next start of the helper uses self.mode and self.pinned

    def set_mode(self, mode: str) -> None:
        """"voice": macOS removes the Mac's sound. "plain": normal mic, removed here instead."""
        if mode == self.mode:
            return
        self.mode = mode
        try:
            self._p.stdin.write((mode + "\n").encode())
            self._p.stdin.flush()
        except (AttributeError, OSError, ValueError):
            pass                                    # the next start of the helper uses self.mode

    def stats(self) -> dict:
        w = self._stats["wait"]
        return {"source": self.source, "stt": "live" if self.words.ok else "whisper", "turns": self._stats["turns"],
                "dropped": self._stats["dropped"], "words_after_s": round(float(np.median(w)), 2) if w else None}

    # ---- the microphone ----------------------------------------------------------
    def _mic(self) -> None:
        wait, falls, fault = 0.5, 0, Faults(self.log, "microphone")
        while not self._stopping.is_set():
            try:
                self._p = p = subprocess.Popen([str(NATIVE / "orbit-ear"), *(["plain"] if self.mode == "plain" else [])],
                                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except OSError as e:
                self.log(f"[ears: microphone helper missing ({e}); using the basic microphone]")
                self._basic_mic()
                return
            threading.Thread(target=self._mic_events, args=(p,), daemon=True).start()
            if self._off:
                self._tell("off")
            if getattr(self, "pinned", ""):
                self._tell("device " + self.pinned)
            t0 = time.time()
            while (d := p.stdout.read(BLOCK * 4)) and len(d) == BLOCK * 4:
                a, saying = np.frombuffer(d, np.float32), self._saying
                try:
                    saying = voice_message.busy()
                    if saying != self._saying:
                        self._hold(saying)
                except Exception as e:  # noqa: BLE001 - without this thread she is deaf
                    fault(e)
                self._safe_push(a * 0 if saying and not self._kept else a, time.time())       # her own voice, on its way into a chat
            if self._stopping.is_set():
                return
            self.log(f"[ears: microphone stopped (code {p.poll()}); starting it again]")
            falls = 0 if time.time() - t0 > 20 else falls + 1
            wait = 0.5 if not falls else min(wait * 2, 8) if falls < 20 else 60       # 1,455 starts in one night helped nobody; the card says that the microphone is gone
            self._stopping.wait(wait)

    # It went deaf after some twenty minutes of talk, without a crash or an error, and no test could provoke it.
    # So it never gets that old: a new one takes over (0.6 s) in a gap, long before.
    OLD, WORN, GAP = 240.0, 15, 4.0                 # seconds, sentences, seconds he must be quiet
    OLDEST, SHORT_GAP = 480.0, 1.5                  # he hardly pauses: then a shorter gap will do
    MIC_SILENT, MIC_AGAIN, WORDS_AWAY = 6.0, 20.0, 180.0
    CALL_OVER = 5.0
    MIC_GONE, _mic_lost = 9.0, False                # a restart after 6 s usually brings it back: then nobody needs to know

    def _guard(self) -> None:
        while not self._stopping.wait(0.3 if self._off else 1.0):
            try:
                if self._off:
                    self._block_t = time.monotonic()        # no sound is right now what he wants
                    if voice_message.busy():
                        voice_message.KEPT.touch()          # nobody holds the microphone: a voice message may have it at once
                self._check()
            except Exception as e:
                self.log(f"[ears: guard: {type(e).__name__}: {e}]")

    def _check(self) -> None:
        """Helpers that hang instead of stopping: a crash is noticed by itself, this is not.
        A working microphone always sends sound, also in a silent room."""
        now, p = time.monotonic(), self._p
        if now - self._block_t > self.MIC_SILENT and now - self._mic_kicked > self.MIC_AGAIN and p and p.poll() is None:
            self._mic_kicked = now
            self.log(f"[ears: no sound from the microphone for {now - self._block_t:.0f} s; starting it again]")
            p.kill()                                # _mic notices and starts a new one
        gone = now - self._block_t > self.MIC_GONE and not self.deaf          # ears closed: no word about a microphone he told her not to use
        if gone != self._mic_lost:
            self._mic_lost = gone
            self.emit({"ev": "mic_lost", "on": gone})
        age, quiet = now - getattr(self.words, "born", now), now - self._quiet_t
        if self.words.ok and self._used and not self._her[0] and (
                (age > self.OLD or self._used >= self.WORN) and quiet > self.GAP
                or (age > self.OLDEST or self._used >= 2 * self.WORN) and quiet > self.SHORT_GAP):
            with self._lock:
                if self._utt is None and self._jobs.empty():
                    self._used = 0
                    self.words.refresh()
        if self.words.ok:
            self._words_ok_t = now
        elif now - self._words_ok_t > self.WORDS_AWAY:
            self._words_ok_t = now
            self.log("[ears: the live words do not come up; starting them again]")
            self.words.restart()

    def _on_call(self, calls: list) -> None:
        if bool(calls) != self.in_call:
            self.in_call = bool(calls)
            self.log(f"[ears: {'a call or recording is using the mic: ' + ', '.join(calls) if calls else 'the mic is ours again'}]")
            self.set_mode("plain" if calls else "voice")   # voice mode would make him quiet for the other side
            self.emit({"ev": "call", "on": self.in_call, "apps": calls})

    def _mic_events(self, p) -> None:
        heard = threading.Event()               # a new helper only speaks up when somebody uses the mic: silence means the call is over
        if self.in_call:
            t = threading.Timer(self.CALL_OVER, lambda: heard.is_set() or getattr(self, "_p", p) is not p or self._on_call([]))
            t.daemon = True
            t.start()
        fault, why = Faults(self.log, "microphone's news"), ""
        for line in p.stderr:
            try:
                e = json.loads(line)
                if e.get("ev") == "mic":
                    self.source = e["mode"]
                    if self._saying and e["mode"] == "plain" and not voice_message.CABLES.search(e["device"]):
                        self._kept = True
                        voice_message.KEPT.touch()
                    if self.tap_voice:
                        self.tap_voice(e["mode"] == "plain")
                    self.log(f"[ears: {e['device']}, {'the Mac removes its own sound' if e['mode'] == 'voice' else 'plain microphone'}]")
                elif e.get("ev") == "mic_users":
                    heard.set()
                    voice_message.let_go(e["apps"])
                    self._on_call([a for a in e["apps"] if CALL_APPS.search(a) and not voice_message.hers(a)])
                elif e.get("ev") == "change":
                    self.log(f"[ears: sound setup changed: {e.get('why')}]")
                elif e.get("ev") == "error" and e.get("why") != why:      # the same one again and again fills the log
                    why = e.get("why")
                    self.log(f"[ears: microphone: {why}]")
            except json.JSONDecodeError:
                continue
            except Exception as err:  # noqa: BLE001 - a call would never be noticed again
                fault(err)

    def _basic_mic(self) -> None:
        import sounddevice as sd
        self.source = "plain"
        with sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=BLOCK) as s:
            while not self._stopping.is_set():
                x, _ = s.read(BLOCK)
                self._safe_push(x[:, 0].copy(), time.time())

    def _safe_push(self, x, t) -> None:
        self._block_t = time.monotonic()
        try:
            self.push(x, t)
        except Exception as e:                      # one bad block must not make her deaf
            self.log(f"[ears: {type(e).__name__}: {e}]")

    # ---- one block of sound --------------------------------------------------------
    @property
    def ready(self) -> bool:
        """What he says now would be heard, or he wants it closed."""
        return self.deaf or self.words.ok

    deaf = False                                    # "Just work": what the microphone hears is thrown away at once; a sentence he has begun is still taken

    def close(self, on: bool) -> None:
        """Listening off or on, at this moment: a sentence that is being said right now is dropped as well."""
        self.deaf = on
        self.listen()
        if not on and self.whisper and hasattr(self.whisper, "expect"):
            self.whisper.expect()                   # the careful listener sleeps after a while; have it awake before his first sentence, not after it (1.1 s)
        with self._lock:
            u, self._utt = (self._utt, None) if on else (None, self._utt)
        if u is not None:
            u.over = True
            self.emit({"ev": "dropped", "utt": u.n, "why": "ears closed", "text": "", "over_her": u.over_her})

    def push(self, x: np.ndarray, t: float) -> None:
        if self.deaf and self._utt is None:
            self._pre.clear()
            self._recent.clear()
            return
        if self.source == "plain":
            x = self._cleaner(x, t)
        rms = float(np.sqrt(np.mean(x ** 2)))
        p = self.vad(x if rms > 0.02 else np.clip(x * min(8.0, 0.05 / (rms + 1e-6)), -1, 1))  # quiet voices count too
        her_on, _, her_t = self._her
        # Only our own voice or the Mac's sound can leak; then ask for a clearer start.
        loud = her_on or t - her_t < 0.3 or bool(self.sys and self.sys.ok and self.sys.playing(0.5, t))
        bar = max(0.0012, 2.0 * self._floor, 1.3 * self._leak if loud else 0.0)
        if self.player and self.source == "voice" and not self.held and len(self._usual) >= 3:       # the singing between his words is not his either
            bar = max(bar, min(0.008, 0.05 * sorted(self._usual)[len(self._usual) // 2]))
        voiced = p > 0.5 and rms > bar
        if p < 0.2:
            self._floor += (min(rms, 0.01) - self._floor) * (0.1 if rms < self._floor else 0.004)
            if loud:
                self._leak += (min(rms, 0.012) - self._leak) * (0.03 if rms > self._leak else 0.01)
        self._lvl += 1
        if self._lvl % 2 == 0:
            v = round(min(1.0, (rms / 0.06) ** 0.6) if voiced else 0.0, 3)
            if v or self._shown:                    # silence is told once: the face takes no news for silence too, and is not woken 15 times a second
                self.emit({"ev": "level", "v": v})
            self._shown = v
        with self._lock:
            u = self._utt
            if u is None:
                self._pre.append(x)
                self._recent.append(voiced)
                if voiced and sum(self._recent) >= (ONSET_LOUD if loud else ONSET):
                    self._begin(her_on or t - her_t < 0.25, t)
                return
            u.audio.append(x)
            self.words.feed(x)
            u.peak = max(u.peak, rms if voiced else 0.0)
            if voiced and u.silent >= 3 and not u.blip:
                u.blip = True                       # one block (32 ms) in a pause is a key, a click or a breath: hold the clock, don't start it again
            elif voiced:
                u.voiced += 1 + u.blip              # a second one: he goes on, and the first was his as well
                u.blip = False
                u.silent, u.flushed_here = 0, False
                if u.voiced >= SURE and not u.sure and not (self.source == "plain" and u.over_her):     # a trace of her own voice may be left: there it takes words
                    self._sure(u)
            else:
                u.blip = False
                u.silent += 1
                self._pause(u, t)
            if len(u.audio) >= MAX_TURN and self._utt is u:
                self._end(u, t)

    def _begin(self, over_her: bool, t: float) -> None:
        self._n += 1
        pre = list(self._pre)
        self._pre.clear()
        self._recent.clear()
        u = self._utt = Utt(self._n, over_her, t - 0.1, self.words.pos(), pre, voiced=ONSET, paused=self._paused, helper=self._helper)
        self._part.clear()
        wake = getattr(self.whisper, "wake", None)
        if wake:
            wake()
        self.emit({"ev": "speech_start", "utt": u.n, "t": u.t0, "over_her": over_her})
        self.words.feed(np.concatenate(pre))

    def _faint(self, u: Utt, conf: float = 0.0) -> bool:
        """Far quieter than he ever is. macOS takes the Mac's music out of the microphone, but a trace of the singing stays: 0.003 to 0.009
        where his own words were 0.028 and more."""
        if self.held:                               # the talk key: he means her, however softly he speaks
            return False
        if len(self._usual) < 3:
            return u.peak < 0.008 or u.peak < 0.012 and conf < 0.6            # just started: how loud he is isn't known yet
        his = sorted(self._usual)[len(self._usual) // 2]
        return u.peak < min(0.015, 0.1 * his) or u.peak < min(0.025, 0.2 * his) and conf < 0.5

    def _sung(self, u: Utt, conf: float) -> bool:
        """Words of a song or a video that plays on this Mac."""
        if self.source != "voice" or not self._faint(u, conf):
            return False
        try:
            return bool(self.players()) if self.players else self.player
        except Exception as e:
            self.log(f"[ears: what is playing: {type(e).__name__}: {e}]")
            return self.player

    def _sure(self, u: Utt) -> None:
        if self.player and self.source == "voice" and self._faint(u):
            return                                  # asked again with his next word: as soon as it is loud enough to be his
        u.sure = True
        self.emit({"ev": "sure", "utt": u.n, "over_her": u.over_her})

    def _pause(self, u: Utt, t: float) -> None:
        """He is quiet. Decide whether he finished: the melody, the words and the length of the pause vote."""
        s = u.silent / SEC
        if u.silent in (int(0.22 * SEC), int(0.35 * SEC), int(0.52 * SEC), int(0.75 * SEC)) and self.turn_end:
            a = np.concatenate(u.audio[-int(8 * SEC):])
            threading.Thread(target=self._ask_turn, args=(u, a), daemon=True).start()
        # The recogniser hands out words in chunks of about a second; finalising brings the last ones now.
        # It also costs it the context, so not at every little gap between words.
        if not u.flushed_here and (s >= 0.35 or (s >= 0.24 and u.done >= 0.4)):
            u.flushed_here, u.flush = True, self.words.flush()
        if s >= 0.32 and u.asked != u.voiced and u.done < 0.8 and u.voiced > 0.3 * SEC and self.whisper and self.words.ok \
                and not getattr(self.whisper, "coming", False):
            u.asked = u.voiced                      # its words are needed anyway in a moment; its full stop helps to decide now
            threading.Thread(target=self._ask_early, args=(u, u.voiced, np.concatenate(u.audio)), daemon=True).start()
        if s < 0.24:
            return
        lang, text, conf = self._text(u)
        hanging = bool(HANGING.search(text)) and len(text) > 0
        if text and not hanging and self.complete(self._his(text, u), lang):
            need = 0.24
        elif hanging:
            need = 1.5
        elif not text:
            need = 0.6
        elif u.done >= 0.8:
            need = 0.34
        elif u.done >= 0.5:
            need = 0.45
        elif u.early and u.early[0] == u.voiced and u.early[1] and u.early[1].rstrip().endswith(("...", "…")):
            need = 1.3                              # "I want you to open the..."
        elif u.early and u.early[0] == u.voiced and (u.early[1] or "").rstrip()[-1:] in tuple(".?!؟") and u.done >= 0.15:
            need = 0.48
        elif text.rstrip()[-1:] in tuple(".?!؟") and u.done >= 0.15:
            need = 0.6
        elif u.done >= 0.25:
            need = 0.75
        else:
            need = 0.95
        if s >= need:
            self._end(u, t)

    def _arabic(self, lang: str, text: str, conf: float) -> bool:
        """The live words are clearly Arabic. Who told setup that he speaks only English is asked in English only, and would never be understood."""
        clear = lang == "ar" and conf >= 0.6 and len(re.findall(r"[\u0600-\u06ff]+", text)) >= 2
        if hasattr(self.whisper, "arabic"):
            self.whisper.arabic = clear
        return clear

    def _ask_early(self, u: Utt, voiced: int, audio) -> None:
        try:
            with self._lock:
                self._arabic(*self._text(u))
            u.early = (voiced, self.whisper(audio, self.prefer), dict(getattr(self.whisper, "last", None) or {}))
        except Exception as e:
            self.log(f"[ears: early words: {type(e).__name__}: {e}]")

    _turn_fails = 0                                 # in a row

    def _ask_turn(self, u: Utt, audio) -> None:
        try:
            u.done = self.turn_end(audio)
            self._turn_fails = 0
        except Exception as e:
            self._turn_fails += 1
            self.log(f"[ears: turn model: {e}{'; using pauses only' if self._turn_fails >= 3 else ''}]")
            if self._turn_fails >= 3:               # once may be chance: it costs only this sentence
                self.turn_end = None

    def _end(self, u: Utt, t: float) -> None:
        u.over, u.end, u.t_end = True, self.words.pos(), t - u.silent / SEC
        if not u.flushed_here:
            u.flush = self.words.flush()
        if self.source == "plain" and u.over_her:
            u.raw = list(self._cleaner.raw)[-min(len(u.audio), 100):]
        self._utt = None
        self._used, self._quiet_t = self._used + 1, time.monotonic()
        self._jobs.put(u)

    # ---- words ---------------------------------------------------------------------
    def _new_words(self) -> None:
        """A new recogniser counts from 0: words and positions of the old one would land in the wrong sentence."""
        with self._lock:
            self._finals.clear()
            self._part.clear()
            if self._utt:
                self._utt.start = 0.0

    def _words_ready(self, go) -> None:
        """It listens. What he has said of this sentence goes to it first, under the lock: no block is missing, none comes twice."""
        with self._lock:
            self._helper += 1
            u = self._utt
            if u:
                u.start, u.helper, u.torn, u.flushed_here = 0.0, self._helper, True, False
            go(u.audio if u else ())

    def _live(self, u: Utt) -> bool:
        return self.words.ok and u.helper == self._helper

    def _deaf(self, missed: bool | None) -> None:
        """Two sentences in a row that only the second opinion heard, or three that nobody could read:
        the live recogniser is deaf."""
        if missed is not None:
            self._missed = self._missed + 1 if missed else 0
        if (self._missed >= 2 or self._blind >= 3) and time.time() - self._revived > 20:
            self._missed, self._blind, self._revived = 0, 0, time.time()
            w = self.words
            self.log(f"[ears: the live words have gone deaf; starting them again] (age {time.monotonic() - getattr(w, 'born', 0):.0f} s, "
                     f"{self._used} sentences, {w.pos():.0f} s of sound, finalised {getattr(w, 'flushed', 0)} of {getattr(w, 'flushes', 0)})")
            self.words.restart()

    def _on_words(self, e: dict) -> None:
        e["text"] = e["text"].replace("\u200f", "").replace("\u200e", "")
        with self._lock:
            if e["ev"] == "final":
                live = self._part.pop(e["lang"], None)
                if (live and live.get("a", 0) < e.get("b", 1e9) and live.get("b", 0) > e.get("a", 0)
                        and len(norm(e["text"])) < 0.6 * len(norm(live["text"]))):
                    e = {**e, "text": live["text"]}  # finalised early it can lose words it already had right
                self._finals.append(e)
                del self._finals[:-60]
            else:
                self._part[e["lang"]] = e
            u = self._utt
            if u is None or e.get("b", 1e9) <= u.start:
                return
            lang, text, _ = self._text(u)
            mine = self._his(text, u)
            if not mine or mine == u.shown:
                return
            if not STOPS.search(mine) and self._only_her(u, time.time()):
                return
            if self.player and self.source == "voice" and self._faint(u):
                return
            u.shown = mine
            if not u.sure and len(norm(mine)) >= 1 and u.voiced >= ONSET + 2:
                self._sure(u)
        if lang == "ar" and getattr(self.whisper, "coming", False):
            self.whisper.expect()       # Arabic always gets a second opinion: have it there when he has finished
        self.emit({"ev": "partial", "utt": u.n, "text": mine, "lang": lang, "over_her": u.over_her})

    def _text(self, u: Utt) -> tuple[str, str, float]:
        """(language, words, how sure) for this utterance: the recogniser that is surer, leaning to the
        language he has been speaking, so an accent doesn't flip her into Arabic."""
        best = ("en", "", 0.0)
        top = -1.0
        for lang in ("en", "ar"):
            segs = [e for e in self._finals if e["lang"] == lang and e.get("b", 0) > u.start + 0.02 and e.get("a", 0) < u.end]
            if (q := self._part.get(lang)) and q.get("b", 1e9) > u.start + 0.02 and q.get("a", 0) < u.end:
                segs.append(q)                      # not final yet, but almost always the same words
            text = " ".join("".join(e["text"] if e["text"][:1] == " " else " " + e["text"] for e in segs).split())
            text = re.sub(r"^[^\w\[]+", "", re.sub(r"\s+([.,!?؟،])", r"\1", text))   # "., open it" -> "open it"
            if not norm(text):
                continue
            size = sum(len(e["text"]) for e in segs)
            conf = sum(e.get("conf", 0.5) * len(e["text"]) for e in segs) / max(1, size)
            score = conf + (0.15 if lang == self.prefer else 0.0)
            if lang == "ar" and len(re.findall(r"[a-z]", text, re.I)) > 0.5 * len(re.findall(r"\w", text)):
                score -= 0.3                        # the Arabic one writing Latin letters: that was English
            if score > top:
                top, best = score, (lang, text, conf)
        return best

    def _his(self, text: str, u: Utt) -> str:
        """His words only. With macOS removing her voice nothing of her is left, unless it is very quiet."""
        if not u.over_her or not text:
            return text
        if self.source == "plain":
            return strip_echo(text, self._her[1])
        if u.peak < 2 * self._leak and overlap(text, self._her[1]) >= 0.6:
            return ""
        return text

    # ---- the end of an utterance -----------------------------------------------------
    def _finisher(self) -> None:
        while True:
            u = self._jobs.get()
            try:
                self._finish(u)
            except Exception as e:                  # still exactly one ending for every start
                self.log(f"[ears: could not finish an utterance: {type(e).__name__}: {e}]")
                self._drop(u, "internal error", u.shown)

    def _drop(self, u: Utt, why: str, text: str = "") -> None:
        self._stats["dropped"] += 1
        self.emit({"ev": "dropped", "utt": u.n, "why": why, "text": text, "over_her": u.over_her})

    def _finish(self, u: Utt) -> None:
        live = self._live(u)
        if live:
            whole = self.words.wait(u.flush, 0.45)
            # It went away meanwhile, or has not got through all of it: what it wrote may be half of what he said. The careful one is asked.
            live = self._live(u) and bool(whole or not (u.torn or getattr(self.words, "rest", None)))
        with self._lock:
            lang, text, conf = self._text(u) if u.helper == self._helper else ("en", "", 0.0)
        audio = np.concatenate(u.audio)
        second, alt, alt_conf, live_conf = None, "", 0.0, conf
        if self._arabic(lang, text, conf) and u.early and u.early[2].get("only"):
            u.early = None                                                      # it was asked before his words were known to be Arabic
        ready = bool(u.early and u.early[0] == u.voiced and u.early[1])         # the careful one has read it already: its words cost nothing
        sure = 0.93 if len(text.split()) >= 4 else 0.8                          # "something more" for "something warm", and 0.85 sure of it
        # A whole order she knows, heard fairly well, does not wait up to 3 s for a listener that is asleep: on a slower Mac that was most of the time it took.
        clear = live and lang == "en" and conf >= 0.6 and not ready and getattr(self.whisper, "coming", False) and self.complete(self._his(text, u), lang)
        if clear:
            pass
        elif self.whisper and (not live or ready or ((conf < sure or lang == "ar") and u.voiced > 0.3 * SEC) or (not text and u.voiced > 0.5 * SEC)):
            fresh = u.early and u.early[0] == u.voiced and u.early[1]          # nothing was said since: the same words
            second = u.early[1] if fresh else self._second_opinion(audio, 4.0 if not live else 3.0 if getattr(self.whisper, "coming", False) else 1.2)
            if second:
                self.log(f"[ears: unsure ({conf:.2f}) of “{text[:50]}”; second opinion “{second[:50]}”] (loud {u.peak:.3f}, room {self._floor:.4f}{', over her' if u.over_her else ''})")
                if live:
                    self._deaf(not norm(text))
                # These are its words, so its own certainty counts. (Unsure ones never get here.)
                first = (text, conf)
                conf = max(conf, ((u.early[2] if fresh else getattr(self.whisper, "last", None)) or {}).get("conf", 0.5))
                text, alt = hearing.choose(text, first[1] if live else 0.0, second, self.known)
                lang = "ar" if re.search(r"[\u0600-\u06ff]", text) else "en"
                alt_conf = first[1] if alt and alt == first[0] else 0.0          # how sure the live one was of the reading that lost
                if text != second:
                    self.log(f"[ears: taking “{text[:60]}”]")
                if alt and self.clips:
                    self.clips.keep(audio, live=first[0], second=second, chosen=text)
            elif second == "" and conf < 0.35:
                return self._drop(u, "not words", text)
            elif norm(text):
                self._missed = 0
        elif norm(text):
            self._missed = 0
        if norm(text):
            self._blind = 0
        elif live and second is None and u.voiced > 0.5 * SEC:
            self._blind += 1
            self._deaf(None)
        if norm(text) and not re.search(r"[A-Za-z\u0621-\u064a0-9\u00c0-\u024f]", text):
            return self._drop(u, "not words", text)     # “ハハハハ!”: somebody laughed; he speaks Arabic and English
        if not norm(text):
            return self._drop(u, "no words", text)
        mine = self._his(text, u)
        if not norm(mine):
            return self._drop(u, "her own voice", text)
        toks = norm(mine)
        if len(toks) > 11 and len(toks) > 20 / 7 * len(set(toks)):      # the same few words over and over
            return self._drop(u, "repeats like music", mine)
        named = any(like(w, n) for w in toks for n in self.names)
        if not named and not STOPS.search(mine) and self._macs_own_sound(audio, u, conf):
            return self._drop(u, "the Mac's own sound", mine)
        if not named and not (len(toks) <= 3 and STOPS.search(mine)) and self._sung(u, live_conf):
            self.log(f"[ears: left to the song: “{mine[:50]}”] (loud {u.peak:.3f})")
            return self._drop(u, "words of a song", mine)
        if conf >= 0.5 and not u.over_her and (not self.player or u.peak > 0.012):      # a silent browser tab counts as a player for hours: she still gets to know him
            self._usual.append(u.peak)
        self._stats["turns"] += 1
        self._stats["wait"].append(time.time() - u.t_end)
        self.emit({"ev": "turn", "utt": u.n, "text": mine, "lang": lang, "conf": round(conf, 2), "t_end": u.t_end,
                   "over_her": u.over_her, "paused": self._paused, "in_call": self.in_call, "named": named, "audio": audio,
                   "alt": alt, "alt_conf": alt_conf, "waited": round(time.time() - u.t_end, 2)})

    def _second_opinion(self, audio, limit: float) -> str | None:
        """None = no answer in time; the live words are used then."""
        box: list = []
        th = threading.Thread(target=lambda: box.append(self.whisper(audio, self.prefer)), daemon=True)
        th.start()
        th.join(limit)
        return box[0] if box else None

    def _macs_own_sound(self, audio, u: Utt, conf: float) -> bool:
        """Leftovers of a song or video that slipped through: quiet, unsure, and moving with what was played."""
        if not (self.sys and self.sys.ok) or not self.sys.playing(len(audio) / SR, u.t_end + 0.2):
            return False
        if self.source == "plain" and hasattr(self.sys, "read"):
            return self._only_her(u, u.t_end + u.silent / SEC)
        if self.source == "voice" and u.peak > 4 * self._leak and conf >= 0.5:
            return False
        try:
            return bool(self.sys.is_echo(audio, u.t_end + 0.2)[0])
        except Exception as e:
            self.log(f"[ears: sound check failed: {e}]")
            return False

    def _only_her(self, u: Utt, until: float) -> bool:
        """A plain microphone, she is speaking: did it hear anything but her? Asked of the untouched sound, so it holds from her first word on,
        while the echo removal is still learning the room."""
        if self.source != "plain" or not u.over_her or not (self.sys and self.sys.ok) or not self._cleaner.raw:
            return False
        raw = u.raw or list(self._cleaner.raw)[-min(len(u.audio), 100):]
        try:
            return self.sys.only_hers(np.concatenate(raw), until)
        except Exception as e:
            self.log(f"[ears: own voice check: {type(e).__name__}: {e}]")
            return False
