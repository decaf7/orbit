"""Starts Orbit and connects her parts. No behaviour lives here: what she does is in orbit.py and dialogue.py.

Order matters for how fast she feels: face first (he sees her at once), then ears and mind side by side,
then the voice. She can already be typed to while the voice is still loading.
"""
from __future__ import annotations

import functools
import fcntl
import os
import random
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import hardware
import tastes
from allowance import Allowance
from night import Night
from call_sharing import Share
from options import change_settings, MODELS, REMINDERS, TURN, WORKDIR, find_vault, first_log_kept, halt_now, heard_talk, hurry, load_settings, owner, patient_log, person, second_log

FRESH = {"reset", "new conversation", "start over", "start fresh", "fresh start", "forget this conversation",
         "محادثة جديدة", "ابدي من جديد", "ابدأ من جديد"}


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


class Settings:
    """settings.json as the app knows it. It is written by options.change_settings alone, the same way her tools write it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.data = load_settings()

    def get(self, key, default=None):
        return self.data.get(key, default)

    def save(self, key, value) -> None:
        with self._lock:
            self.data = {**self.data, key: value}      # it holds for now even when it can't be written
            try:
                self.data = change_settings({key: value})
            except OSError as e:
                log(f"✗ could not save {key}: {e}")


TRYING = Path(__file__).with_name(".orbit-trying")      # there only while a new version has not answered yet, see main.py
APP = os.environ.get("ORBIT_APP") or "/Applications/Orbit.app"      # the app that started this, see app/launcher.c


def permissions() -> list[str]:
    """What macOS does not allow yet. It is only looked up: no question and no settings page opens by itself, the list (first_look) says what is missing and
    a click on it opens that one thing. Asking for the microphone is left to the ears, which report it."""
    def screen() -> bool:
        import Quartz
        return bool(Quartz.CGPreflightScreenCaptureAccess())

    def keys() -> bool:                 # without it she can't notice his hands, nor Esc Esc
        import Quartz
        return bool(Quartz.CGPreflightListenEventAccess())

    def controls() -> bool:
        import ApplicationServices as access
        return bool(access.AXIsProcessTrusted())

    import connections
    missing = []
    for name, allowed, key in (("Screen & System Audio Recording", screen, "screen"), ("Input Monitoring", keys, "keys"), (connections.HANDS[0], controls, "hands")):
        try:
            connections.forget_old(key)
            if allowed():
                continue
        except Exception as why:
            log(f"? can't tell whether {name} is allowed: {why}")
            continue
        if allowed is keys:
            log("? Input Monitoring is off: Esc Esc and the talk key will not work yet")
        else:
            missing.append(name)
    return missing


def another() -> str:
    """Another Orbit app that is running (one made from another folder has its own data, so the lock below doesn't see it), or ""."""
    if not os.environ.get("ORBIT_APP") or os.environ.get("ORBIT_HOME"):
        return ""
    from AppKit import NSWorkspace
    for a in NSWorkspace.sharedWorkspace().runningApplications():
        path = str(a.bundleURL().path()) if a.bundleURL() else ""
        if path != APP and str(a.bundleIdentifier() or "") in ("local.orbit", "local.orbit.copy", "app.orbit.assistant"):
            return Path(path).stem
    return ""


def being_set_up(patience: float = 8.0) -> bool:
    """Setup holds this lock while it changes her parts. It opens her itself as its very last act, so she waits a moment before she believes it."""
    end = time.time() + patience
    while True:
        try:
            with open(WORKDIR / "setup.lock", "r+") as f:
                fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)           # the kind zsh uses; it goes again with the file
            return False
        except FileNotFoundError:
            return False
        except OSError:
            if time.time() > end:
                return True
            time.sleep(0.3)


def one_copy():
    """Two copies would both listen, both talk and fight over the mouse."""
    WORKDIR.mkdir(mode=0o700, exist_ok=True)
    WORKDIR.chmod(0o700)                 # what is said here is for this account only, also on a Mac that others share
    if being_set_up():
        subprocess.run(["osascript", "-e", 'display alert "Orbit is being set up" message "Its parts are changing right now. Open it again when setup is finished."'], capture_output=True, timeout=120)
        sys.exit(0)
    if other := another():
        subprocess.run(["osascript", "-e", 'on run a', "-e", 'display alert (item 1 of a) message (item 2 of a)', "-e", "end run", f"{other} is open", f"Quit it first, then open {Path(APP).stem} again. Two of them would both listen and talk."],
                       capture_output=True, timeout=120)
        sys.exit(0)
    f = open(WORKDIR / "agent.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("✗ Orbit is already running.", file=sys.stderr, flush=True)
        sys.exit(0)                      # nothing is wrong: with another number the app would say that it could not start
    return f


def optional(name: str, make):
    """A part she can live without. If it does not start, she works without it and the log says so."""
    t = time.time()
    try:
        part = make()
        log(f"[{name}: ready in {time.time() - t:.1f}s]")
        return part
    except Exception as e:
        log(f"[{name}: off, {type(e).__name__}: {str(e)[:160]}]")
        return None


class Film:
    """On after three looks with sound (a ping is no film). Off five seconds after the player let go of the loudspeaker, or
    after 25 silent seconds: films have quiet scenes."""
    def __init__(self) -> None:
        self.on, self.n, self.line_t, self.loud_t = False, 0, 0.0, 0.0

    def look(self, now: float, line: bool, loud: bool, mine: bool = False) -> bool:
        if line:
            self.line_t = now
        if loud:
            self.loud_t, self.n = now, self.n + 1
        elif mine and self.on:
            self.loud_t = max(self.loud_t, now - 5)             # she covers it: nothing is known, so nothing changes
        elif not mine:
            self.n = 0
        if not self.on:
            self.on = self.n >= 3
        elif now - self.line_t > 5 or now - self.loud_t > 25:
            self.on, self.n = False, 0
        return self.on


class App:
    def __init__(self) -> None:
        self.set = Settings()
        self.silent = bool(self.set.get("silent"))
        self.tastes = tastes.Tastes()
        self.lang = "en"                    # she always starts in English; Arabic when he speaks it or asks for it
        self.vault = find_vault(self.set.get("obsidian"))
        self.ptt = False
        self.closing = False
        self.plan = Allowance(self.note, lambda: self.set.get("plan_told"), lambda d: self.set.save("plan_told", d))
        self.awake = None

    # ---- which model thinks -------------------------------------------------------------------------
    MODELS = tuple(MODELS)      # Opus 5.6 and Sonnet 5.6: his choice, in the menu or by voice; nothing ever changes it for him

    def model(self) -> str:
        return m if (m := self.set.get("model")) in self.MODELS else "sonnet"

    def use_model(self) -> None:
        """Applied when she is idle, in the same conversation: he never has to start again."""
        now = self.model()
        for part in (self.parts.mind, self.parts.side):
            if part:
                part.update(model=now)
        if self.parts.jobs:
            self.parts.jobs.how["model"] = now
        self.push_config()

    def follow_settings(self) -> None:
        """Her own tools change settings.json too ("use sonnet", "work slower"): take that over within two seconds."""
        seen = (self.set.get("model"), self.set.get("speed"), self.set.get("owner"))
        quiet = bool(self.set.get("silent"))
        while not self.closing:
            time.sleep(2)
            try:
                self.hands_off()
            except Exception as e:  # noqa: BLE001
                log(f"✗ [hands: {type(e).__name__}: {e}]")
            for look in (self.stay_awake, self.night.look):
                try:
                    look()
                except Exception as e:  # noqa: BLE001 - a caffeinate that can't start must not cost him his settings
                    log(f"✗ [{getattr(look, '__name__', 'look')}: {type(e).__name__}: {e}]")
            data = load_settings()
            now = (data.get("model"), data.get("speed"), data.get("owner"))
            if data and bool(data.get("silent")) != quiet:
                quiet = bool(data.get("silent"))
                if quiet != self.silent:
                    self.set.data = data
                    self.toggle("silent", quiet)
            if data and now != seen:
                seen, self.set.data = now, data
                self.use_model()

    def at_night(self, on: bool) -> None:
        if self.parts.mouth:
            self.parts.mouth.manner(0.68 if on else 1.0, 0.94 if on else 1.0)
        if self.parts.face:
            self.parts.face.state("night", on)

    def stay_awake(self) -> None:
        """The Mac must not fall asleep in the middle of her work; the moment she is done, it may again."""
        jobs = self.parts.jobs
        busy = bool(self.core.busy_id) or bool(jobs and any(j["state"] == "running" for j in jobs.list()))
        if busy and self.awake is None:
            self.awake = subprocess.Popen(["caffeinate", "-di", "-w", str(os.getpid())])
        elif not busy and self.awake is not None:
            self.awake.terminate()
            self.awake.wait()
            self.awake = None

    def asked_himself(self, about: str, cue: str) -> bool | None:
        """Did he say anything like it, to her or while her hands were busy? (owner_asked.py)"""
        import owner_asked
        said = [owner_asked.fits(about, m.lately(), cue) for m in (self.parts.mind, self.parts.side) if m is not None and hasattr(m, "lately")]
        return True if True in said else False if False in said else None

    # ---- parts -----------------------------------------------------------------------------------
    def build(self) -> None:
        from orbit import Orbit, Parts
        from overlay_client import Face, Overlay
        import actions
        import instant

        self.overlay = Overlay(enabled=True, quiet=self.silent)
        os.environ["OVERLAY_SOCK"] = self.overlay.sock_path     # her hands and her voice reach the face through it
        self.overlay.on_event = self.on_face
        self.overlay.on_back = lambda: (self.push_config(), self.core.post({"ev": "new_face"}))
        actions.CARRY = lambda m: self.overlay.send(op="grip", **m)
        self.running_routine = None
        self.parts = Parts(face=Face(self.overlay), opened=lambda s: __import__("actions").newest(s), running=lambda n: __import__("actions").running(n), match=instant.match, begun=instant.begun, act=self.act, routine=self.routine, halt=self.halt, tidy=lambda: self.parts.mind.tidy(), unmark=self.overlay.clear, before=self.before_job, talk=heard_talk, between=self.between,
                           front=lambda: actions._name(actions.front_pid()))
        self.routines = None
        self.parts.still = self.still
        self.core = Orbit(self.parts, self.lang, log=log, save=self.set.save)
        post = self.core.post
        import open_app_wait
        open_app_wait.tell = post                            # an app that took longer than a moment: ready, or not there after all
        self.push_config()
        from connections import Needs
        self.needs = Needs(self.overlay.need, app=self, lang=lambda: self.core.lang, ready=self.connected, log=log)
        self.parts.need = lambda key, ask="", byself=True: self.needs.open(key, ask, byself)

        from memory import Memory
        self.parts.memory = optional("memory", lambda: Memory(told=self.set.get("memory") != "all"))
        self.parts.look = self.look
        from spare_mind import Spare
        self.parts.spare = optional("spare mind", lambda: Spare(log))
        threading.Thread(target=self.watch_claude, daemon=True).start()
        import window_text
        self.parts.changed = self.push_config
        self.parts.halfway = __import__("stopped_steps").told
        self.parts.see = lambda text: window_text.see(self.comp) if window_text.about(text) and getattr(self, "comp", None) else ""
        glance = window_text.Glance()
        self.parts.glance = glance.start
        self.parts.live = lambda text, always=False: "" if window_text.about(text) and not always else glance.text(always or bool(window_text.DO_HERE.search(text)))
        import voice_message
        voice_message.back()                    # a crash while she spoke into an app must not cost him his microphone
        from mistakes import Slips
        from next_step import Ahead
        from unfinished import Unfinished
        self.parts.left = optional("unfinished task", lambda: Unfinished(WORKDIR / "task.json"))
        self.parts.ahead = optional("one step ahead", lambda: Ahead(WORKDIR / "habits.json"))
        from facts import Facts
        self.parts.facts = optional("numbers", lambda: Facts(WORKDIR, log))
        import actions
        from wish_log import Trail
        self.parts.trail = optional("one number for each wish", lambda: Trail(self.parts.facts.note, WORKDIR, now=time.time)) if self.parts.facts else None
        actions.FACTS = self.parts.trail or self.parts.facts
        import checking
        checking.SHOW = lambda on: self.core._face("checking", on)
        from local_mind import LocalMind
        self.local = optional("local mind", lambda: LocalMind(log)) if self.set.get("local_mind", True) else None
        if self.local:
            self.parts.local, self.parts.local_heard, self.parts.waken = self.local.think, self.local.heard, self.local.wake
            threading.Thread(target=self.watch_local, daemon=True).start()
        if mem := self.parts.memory:
            self.parts.slips = optional("lessons", lambda: Slips(WORKDIR, mem.run, lambda text: mem.remember(text, "lesson")))
        if f := self.parts.facts:
            if self.parts.slips:
                self.parts.slips.count = lambda kind: f.note("slip", what=kind)
            f.watch(lambda: "task" if self.core.busy_id else "speaking" if self.parts.mouth.text() else "quiet")
        self.parts.media, self.parts.texting = self.media, lambda: self.silent
        self.parts.work = self.just_work
        hurry(False)
        self.parts.hurry, self.night = hurry, Night(self.at_night)
        self.parts.night = self.night.ask
        self.share = self.parts.share = Share(
            see=lambda on: self.overlay.send(op="shown", on=on), also=lambda port, token: self.parts.mouth and self.parts.mouth.also(port, token),
            pin=lambda uid: self.parts.ears and hasattr(self.parts.ears, "pin") and self.parts.ears.pin(uid), log=log, told=self.push_config)
        self.parts.aloud = lambda on: self.toggle("silent", not on) if on == self.silent else None

        from mouth import Mouth
        self.parts.mouth = Mouth(post, enabled=not self.silent)
        self._voices()

        from jobs import Jobs
        self.parts.jobs = optional("jobs", lambda: Jobs(self.on_job, vault=self.vault, model=self.model(), most=3 if hardware.this().memory > 18 else 1))
        if self.parts.jobs:
            self.parts.jobs.his = self.asked_himself
            import quick_answers
            quick_answers.JOBS = self.parts.jobs.list

        from crew import Crew
        self.parts.crew = optional("crew", lambda: Crew(post))
        from terminal_window import TerminalWindow
        self.parts.terminal = TerminalWindow(lambda _s: self.push_config(), log)
        if self.parts.crew:
            self.parts.crew.seen = self.parts.terminal.seen

        from computer import Computer
        from mind import Mind
        comp = self.comp = Computer()
        how = dict(overlay=self.overlay, shot_size=(comp.shot_w, comp.shot_h), model=self.model(),
                   silent=self.silent, vault=self.vault)
        self.parts.mind = Mind(post, effort="medium" if self.set.get("effort") == "medium" else "low", **how)
        from live_brush import LiveBrush
        from open_app_early import Early, Warm
        if not os.environ.get("ORBIT_HOME"):
            self.parts.warm = Warm()
            import ax_tree
            from window_picture import Eyes
            self.parts.mind.eyes = eyes = Eyes(comp._capture, lambda: ax_tree.who(ax_tree.front_pid()), lambda: self.set.get("eyes") is not False)
            look = self.parts.glance
            self.parts.glance = lambda: (eyes.start(), look and look())
        import spotify
        spotify.forget()                                # what she played last time is not kept
        brush = LiveBrush(self.overlay, comp)
        self.parts.mind.brush = brush if os.environ.get("ORBIT_HOME") else Early(brush)     # a test never opens his apps
        self.parts.side = optional("side mind", lambda: Mind(lambda e: post({**e, "side": True}), effort="low", tools=False, twin=self.parts.mind,
                                                                 rest=0.0 if hardware.this().memory > 18 else 180.0, **how))      # where memory is short its process is there only while it can be needed

        self.routines = optional("routines", self._routines)
        self.watch = optional("watcher", self._watch)
        self.ears = self.parts.ears = self._ears(post)

    def _voices(self) -> None:
        for lang in ("en", "ar"):
            if (v := self.set.get(f"voice_{lang}")) and Path(v["path"]).exists():
                if not self.parts.mouth.set_voice(lang, v["path"], v.get("text", "")):
                    log(f"✗ her chosen {lang} voice could not be used: {v['path']}")

    def _ears(self, post):
        from ears import Ears
        import actions
        import dialogue
        import listener_choice
        import instant
        people = []
        try:
            people = [n for p in self.parts.memory.db.read("SELECT en, ar FROM people") for n in (p["en"], p["ar"]) if n] if self.parts.memory else []
        except Exception as e:
            log(f"[names from memory: {type(e).__name__}: {e}]")
        from own_voice import OwnVoice
        own = optional("own voice", OwnVoice)
        ears = Ears(post, sysaudio=own, prefer=self.lang, names=listener_choice.HERS, known=listener_choice.names(people),
                    clips=listener_choice.Clips(lambda: bool(self.set.get("keep_clips")), log=log), log=log)
        ears.complete = lambda text, lang: instant.whole(text, lang) or dialogue.whole(text, lang)
        ears.whisper = optional("second opinion", self._second)
        ears.players = actions.playing
        if own:
            ears.tap_voice = lambda on: self.parts.mouth and self.parts.mouth.tap(*own.listen(on))
        self.working = ears.deaf = bool(self.set.get("ears_closed"))      # closed before the first sound comes in
        self.working and log("·  ears still closed, as he left them")
        if self.working:                                # the menu was told before this was known: it said "Listening" while she heard nothing
            self.push_config()
            self.switched("just" if self.silent else "deaf")
        ears.start()
        return ears

    def _second(self):
        from listener import Second
        from options import talking
        return Second(rest=180, tell=lambda what: self.listens(what), talk=lambda: talking() or bool(self.parts.mouth and self.parts.mouth.in_use()),
                      nothing_else=lambda: not (k := getattr(self, "keeper", None)) or k.bare)

    def listens(self, what: str) -> None:
        """Which of her two listeners hears him, when that is not the one he should have. Written once, never spoken; "" = it is over."""
        import listener
        import model_versions
        en, ar = ("I may hear you less well", "يمكن ما أسمعك زين") if model_versions.only_english(listener.HOME) else ("Arabic may be heard less well", "يمكن ما أسمع العربي زين")
        text = {"full": {"en": f"Memory is full, so I listen with my smaller listener. {en} for now.", "ar": f"الذاكرة ممتلئة، فأسمعك بالمستمع الصغير. {ar} الحين."},
                "broken": {"en": f"My big listener doesn't start, so I use the smaller one. {en} for now.", "ar": f"المستمع الكبير ما اشتغل، فأسمعك بالصغير. {ar} الحين."},
                "small mac": {"en": f"This Mac has too little memory for my big listener, so I use the smaller one. {en}.",
                              "ar": f"ذاكرة هذا الماك ما تكفي للمستمع الكبير، فأسمعك بالصغير. {ar}."},
                "missing": {"en": f"My big listener is not on this Mac yet, so I use the smaller one. {en}. The big one comes with the next setup.",
                            "ar": f"المستمع الكبير مو موجود على هذا الماك، فأسمعك بالصغير. {ar}. الكبير يجي مع التثبيت الجاي."}}.get(what)
        self.note("listener", *((text, "info", 12.0) if text else ({"en": "I hear you with my big listener again.", "ar": "رجعت أسمعك بالمستمع الكبير."}, "good", 5.0)))

    def _routines(self):
        from routines import Routines
        r = Routines()
        r.list()
        threading.Thread(target=self._timed_routines, daemon=True, name="timed-routines").start()
        return r

    def routine(self, text: str, lang: str, ctx: dict):
        """A job he taught her: understood and done without asking the mind."""
        from actions import Step
        r = self.routines.match(text, lang) if self.routines else None
        return [Step("routine", {"id": r.id, "lang": lang})] if r else None

    # ---- what she needs (connections.py asks here for what only the running app knows) ---------------------------------------------
    def state(self, key: str):
        from connections import OFF, OK, UNKNOWN
        if key == "ears":
            return (OFF, "off") if self.working else (OK, "")
        if key == "voice":
            return (OFF, "off") if self.silent else (OK, "")
        if key == "local":
            m = self.local
            if m is None:
                return OFF, "off"
            return (OK, "") if m.ready else (OFF, m.off) if m.off else (UNKNOWN, "")
        return None

    def absent(self) -> set[str]:
        """Optional parts that were never installed here. They are left out of the list of what she needs."""
        import local_mind
        return {"local"} if not local_mind.model_for().is_dir() else set()

    def fix(self, key: str) -> bool:
        """Only after his click on that very card."""
        if key == "ears":
            self.just_work(False, quiet=False)
        elif key == "voice":
            self.silent and self.toggle("silent", False)
        elif key == "local" and self.local:
            self.local.start()
        else:
            return False
        return True

    def connected(self, key: str, ask: str) -> None:
        if key == "claude":
            self.parts.mind.renew()                     # a fresh process reads the new sign-in
            self.parts.side and self.parts.side.renew()
        elif key == "cable":
            log("[the sound cable is new: opening her again, so that she sees it]")
            return self.reopen()
        elif key in ("hands", "screen", "keys") and getattr(self, "lacks", None) and not self.needs.missing(("hands", "screen")):
            log("[everything is allowed now: opening her again, macOS only gives it to a fresh start]")
            self.lacks = []
            return self.reopen()
        self.core.post({"ev": "connected", "key": key, "ask": ask})

    def lacking(self, step) -> None:
        """Something did not work: is it because macOS does not let her, or because the app is not here?"""
        key = self.needs.missing()
        if not key and step.op == "song" and self.needs.state("spotify")[0] == "off":
            key = "spotify"
        if key:
            self.needs.open(key)

    @functools.cached_property
    def can(self):
        """What is true on this Mac at this moment, for the question whether an order can work at all (can_do.py)."""
        import actions
        import can_do
        return can_do.See(online=lambda: not self.core.offline or self.core.net_kind == "claude", claude=lambda: not self.core.alone, allowed=lambda key: self.needs.state(key)[0], locked=actions.screen_locked)

    def still(self, ar: bool) -> str:
        import can_do
        return can_do.still(self.can, ar)

    def act(self, step):
        import actions
        import can_do
        if (no := can_do.stop(step, self.can)) is not None:            # nothing is tried that can't work: she says at once what is in the way
            r = actions.Result(False, no.ar if step.args.get("lang") == "ar" else no.en, f"{can_do.BLOCKED}{no.en}")
        else:
            r = self._act(step)
        if not r.ok and r.detail != "cancelled":
            try:
                self.lacking(step)
            except Exception as e:  # noqa: BLE001 - a card is never worth a broken order
                log(f"✗ [needs: {type(e).__name__}: {e}]")
        return r

    def _act(self, step):
        import actions
        if step.op == "setup":
            self.needs.open(step.args["key"], byself=False) if step.args.get("key") else self.needs.check()
            return actions.Result(True, "", "the setup card is open")
        if step.op == "point":
            import button_names
            box = button_names.ring(step.args["name"])
            if box is None:
                return actions.Result(False, "", f"there is not exactly one visible control called “{step.args['name']}”")
            self.overlay.annotate([box], seconds=6)
            return actions.Result(True, "هنا." if step.args.get("lang") == "ar" else "Right there.", "marked")
        if step.op == "numbers":
            import button_numbers
            spots = button_numbers.show() if step.args.get("on") else button_numbers.hide() or []
            self.overlay.send(op="numbers", items=spots, seconds=button_numbers.SECONDS)
            return actions.Result(bool(spots) or not step.args.get("on"), "", f"{len(spots)} numbers" if spots else "nothing on this screen can be numbered")
        if step.op == "pick":                           # used up, whatever comes of it
            self.overlay.send(op="numbers", items=[])
        if step.op != "routine":
            return actions.run(step)
        self.running_routine = run = self.routines.start(step.args["id"], step.args.get("lang", ""), say=self.tell)
        out = run.wait()
        self.running_routine = None
        return actions.Result(out.ok, out.say, "cancelled" if out.status == "cancelled" else out.say)

    def halt(self) -> None:
        """He said stop. Her hands look at the time of this file before every movement."""
        try:
            halt_now()
        except OSError as e:
            log(f"✗ could not tell her hands to stop: {e}")
        if run := self.running_routine:
            run.cancel()

    def note(self, key: str, text, kind: str = "problem", secs: float = 0.0) -> None:
        """Written beside her, never spoken. text: words, or {"en":..., "ar":...}."""
        self.core.post({"ev": "note", "key": key, "text": text, "kind": kind, "secs": secs})

    def tell(self, text: str) -> None:
        self.core.post({"ev": "announce", "text": text})

    def _timed_routines(self) -> None:
        """Routines with a clock time. Looking at the clock costs nothing and asks nobody."""
        while not self.closing:
            try:
                for r in (self.routines.due() if self.routines else []):
                    from actions import Step
                    self.core.hands.put(([Step("routine", {"id": r.id, "timed": True})], r.name, time.time()))
            except Exception as e:  # noqa: BLE001 - a full disk or a busy list now must not end every routine after it
                log(f"✗ [timed routines: {type(e).__name__}: {e}]")
            time.sleep(15)

    def _watch(self):
        from watch import Watch
        return Watch(self.core.post)

    # ---- what she can know at a glance --------------------------------------------------------------
    def look(self) -> str:
        """Which apps are on his screen. Must stay under ~50 ms. The window's title, the page and the time stand in ax_tree.context_line, which goes
        along with every sentence too: only there a private window stays private, and a title can't look like a note of hers."""
        import actions
        wins = [w for w in actions.windows() if not w.get("minimized")]
        front = next((w for w in wins if w.get("front")), None)
        if not front:
            return ""
        others = list(dict.fromkeys(w["app"] for w in wins if w["app"] != front["app"]))[:5]
        return f"[On his screen: {front['app']}" + (f"; also open: {', '.join(others)}" if others else "") + ".]"

    def media(self) -> bool:
        import actions
        return bool(actions.playing())

    # ---- clicks, menu, keys ----------------------------------------------------------------------------
    def on_face(self, ev: dict) -> None:
        kind, post = ev.get("ev"), self.core.post
        if kind == "command" and ev.get("text"):
            if ev["text"].lower().strip(" .!?؟") in FRESH:
                self.fresh()
            else:
                post(ev)
        elif kind == "stop":
            post({"ev": "stop"})
        elif kind == "aside":
            post(ev)
        elif kind == "quit":
            os.kill(os.getpid(), signal.SIGINT)
        elif kind == "mic":
            self.talk(not self.ptt)
        elif kind == "toggle":
            self.toggle(ev.get("key"), ev.get("value"))
        elif kind == "speed" and ev.get("value") in ("careful", "balanced", "fast"):
            self.set.save("speed", ev["value"])
            self.push_config()
        elif kind == "model" and ev.get("value") in self.MODELS:
            self.set.save("model", ev["value"])
            self.use_model()
        elif kind == "need_fix":
            self.needs.fix(str(ev.get("key")))
        elif kind == "need_close":
            self.needs.close()
        elif kind == "setup":
            self.needs.check()
        elif kind == "job_cancel" and str(ev.get("id") or "").startswith("team:"):
            self.parts.crew and self.parts.crew.board({"do": "drop", "id": str(ev["id"])[5:], "by": "Dev"})
        elif kind == "job_cancel" and self.parts.jobs:
            self.parts.jobs.cancel(str(ev.get("id") or ""))
        elif kind == "job_open" and self.parts.jobs:
            job = next((j for j in self.parts.jobs.list() if str(j.get("id")) == str(ev.get("id"))), None)
            if job:
                self.tell(job.get("note") or job.get("title") or "")

    # One short word for each switch, the newest in place of the one before: he sees that it took, and never two at a time.
    SWITCHED = {"mute": ("Voice off. I keep working.", "صوتي مقفل، وأكمل شغلي."), "voice": ("Voice on.", "صوتي شغال."),
                "deaf": ("Listening off. Hold right Option to talk to me.", "ما أسمعك الحين. اضغط Option اليمين وكلمني."),
                "just": ("Listening and voice off. I just work.", "ما أسمع وما أتكلم، أشتغل بس."), "hears": ("Listening on.", "أسمعك الحين."),
                "sounds": ("Small sounds on.", "الأصوات الصغيرة شغالة."), "no_sounds": ("Small sounds off.", "الأصوات الصغيرة مقفلة."),
                "seen": ("Others can see me on screen share.", "أطلع في مشاركة الشاشة."), "hidden": ("Hidden on screen share.", "ما أطلع في مشاركة الشاشة."),
                "deep": ("I think deeper, and a bit slower.", "أفكر أعمق وأبطأ شوي."), "quick": ("Quick thinking.", "أفكر بسرعة.")}

    def switched(self, what: str) -> None:
        en, ar = self.SWITCHED[what]
        self.note("switch", {"en": en, "ar": ar}, "info", 3.5)

    def toggle(self, key: str, val) -> None:
        if key == "silent":
            self.silent, self.hushed = bool(val), False
            self.parts.mouth.stop()
            self.parts.mouth.enabled = not self.silent and not self.core.film
            self.parts.mind.update(silent=self.silent)
            self.set.save("silent", self.silent)
            self.switched("mute" if self.silent else "voice")
        elif key == "work":
            self.just_work(bool(val), quiet=False)
        elif key == "listening":
            self.core.post({"ev": "command", "text": "quiet mode off" if val else "quiet mode"})
        elif key == "seen":
            self.share.show(bool(val))
            self.core.post({"ev": "among"})
            self.switched("seen" if val else "hidden")
            if val and (key := "ears" if self.working else "voice" if self.silent else ""):      # she can be seen now, but her ears or voice are still off: say so
                self.needs.open(key, byself=False)
        elif key == "terminal":
            threading.Thread(target=self.parts.terminal.flip, daemon=True, name="terminal").start()
            return
        elif key == "sounds":
            self.set.save("sounds", bool(val))
            self.switched("sounds" if val else "no_sounds")
        elif key == "own_screen":
            self.set.save("own_screen", bool(val))
        elif key == "effort" and val in ("low", "medium"):
            self.parts.mind.update(effort=val)
            self.set.save("effort", val)
            self.switched("deep" if val == "medium" else "quick")
        elif key == "open_at_login":
            self.at_login(bool(val))
        self.push_config()

    working = hushed = False                        # her ears are closed; her voice went away with them, and comes back with them

    def just_work(self, on: bool, quiet: bool = True) -> None:
        """"mute her, she just does the job, not listening to me", and later: her voice and her ears are two choices.
        on: ears closed. quiet: her voice as well. Kept over a restart: only he opens them again, and her menu says so."""
        if on and quiet and not self.silent:
            self.silent = self.hushed = True
            self.parts.mouth.stop()
        elif not on and self.hushed:
            self.silent = self.hushed = False
        self.parts.mouth.enabled = not self.silent and not self.core.film
        self.parts.mind.update(silent=self.silent)
        was, self.working = self.working, on
        if not on:
            self.core.team_t = None
        if self.parts.ears:
            self.parts.ears.close(on)
        if was != on:
            self.set.save("ears_closed", on)
            log(f"·  ears closed, voice {'off' if self.silent else 'on'}" if on else "·  listening again")
            self.switched("deaf" if on and not self.silent else "just" if on else "hears")
        self.push_config()

    def push_config(self) -> None:
        self.overlay.config(silent=self.silent, work=self.working, listening=not getattr(self.core, "paused", False), mic=not getattr(self.core, "no_mic", False),
                            net=(getattr(self.core, "net_kind", "") or "offline") if getattr(self.core, "offline", False) else "alone" if getattr(self.core, "alone", False) else "", effort="medium" if self.set.get("effort") == "medium" else "low",
                            voice=True, own_screen=None, open_at_login=bool(self.set.get("open_at_login")), speed=self.set.get("speed", "balanced"), model=self.model(),
                            sounds=self.set.get("sounds") is not False, seen=bool(getattr(self, "share", None) and self.share.seen),
                            terminal=self.parts.terminal.state if self.parts.terminal else "")

    def at_login(self, on: bool) -> None:
        """His choice in the menu, off by default."""
        app = APP
        script = (f'tell application "System Events" to make login item at end with properties {{path:"{app}", hidden:false}}' if on
                  else f'tell application "System Events" to delete (every login item whose name is "{Path(APP).stem}")')
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            self.set.save("open_at_login", on)
        else:
            log(f"✗ open at login: {r.stderr.strip()[:200]}")

    def fresh(self) -> None:
        self.parts.mind.reset()
        if self.parts.side:
            self.parts.side.reset()
        self.core.post({"ev": "announce", "text": "طيب، بداية جديدة." if self.core.lang == "ar" else "Okay, fresh start."})

    def talk(self, on: bool) -> None:
        """The talk key: while it is held she listens even when she was asleep, and stops talking."""
        if on == self.ptt:
            return
        self.ptt = on
        if self.parts.ears:
            self.parts.ears.held = on
        if self.working and self.parts.ears:                 # held: she hears this one sentence, then her ears close again
            self.parts.ears.deaf = not on
            getattr(self.parts.ears, "listen", lambda: None)()
        if on:
            self.core.post({"ev": "stop"}) if self.parts.mouth.speaking() else None
            if self.core.paused:
                self.core.post({"ev": "command", "text": "start listening"})

    def keys(self) -> None:
        from pynput import keyboard
        st = {"alt": False, "esc": 0.0}

        def down(key, injected=False):
            if injected:
                return                              # her own typing
            if key == keyboard.Key.alt_r:
                self.talk(True)
            elif key == keyboard.Key.alt_l:
                st["alt"] = True
            elif key == keyboard.Key.space and st["alt"]:
                self.overlay.send(op="bar")
            elif key == keyboard.Key.esc:
                if time.time() - st["esc"] < 0.6:
                    self.core.post({"ev": "stop"})
                st["esc"] = time.time()

        def up(key, injected=False):
            if injected:
                return
            if key == keyboard.Key.alt_l:
                st["alt"] = False
            elif key == keyboard.Key.alt_r:
                self.talk(False)

        def sure(does):
            """An error in one key must not end the listener: Esc Esc and the talk key would be dead until the next start."""
            def key(key, injected=False):
                try:
                    does(key, injected)
                except Exception as e:  # noqa: BLE001
                    log(f"✗ [a key: {type(e).__name__}: {e}]")
            return key
        keyboard.Listener(on_press=sure(down), on_release=sure(up), daemon=True).start()

    # ---- things that happen without him asking right now ------------------------------------------------
    def on_job(self, ev: dict) -> None:
        self.core.post(ev)

    @staticmethod
    def between(on: bool | None = None) -> bool:
        import options
        if on is not None:
            options.interpret(on)
        return options.interpreting()

    def hello(self) -> None:
        """Ready means ready: she says hello when she can really hear and speak."""
        for n in range(400):
            if (self.silent or getattr(self.parts.mouth, "ready", lambda: True)()) and (n >= 100 or getattr(self.parts.ears, "ready", True)):
                break                                   # where live words never come up she says hello all the same, ten seconds later
            time.sleep(0.1)
        fresh = self.parts.memory.opening() if self.parts.memory else ""
        if fresh:
            self.core.notes.append("At the start of this session you know: " + fresh)
        if likes := self.tastes.short():
            self.core.notes.append(likes)
        h, ar = time.localtime().tm_hour, self.lang == "ar"
        part = (("صباح الخير" if 4 <= h < 12 else "مساء الخير") if ar
                else "Morning" if 4 <= h < 12 else "Afternoon" if h < 17 else "Evening")
        if not (name := owner()):
            self.core.meeting = True                # until the name is saved, every message to her mind says so
            self.overlay.send(op="gesture", kind="wave")
            time.sleep(0.7)                         # her hand is up before her first word
            self.core.post({"ev": "announce", "text": "هلا، أنا أوربت. من اليوم أنا هنا أساعدك في جهازك. وش اسمك؟" if ar else
                            "Hi, I'm Orbit. I live here now, and I can do things on your Mac for you. What should I call you?"})
            return
        name_ar = person().get("owner_ar") or name
        if self.parts.left and (offer := self.parts.left.offer(ar, name_ar if ar else name)):
            self.core.notes.append(offer[1])
            self.core.asked = True
            self.core.post({"ev": "announce", "text": offer[0]})
            return
        self.core.post({"ev": "announce", "text": random.choice(
            [f"{part} يا {name_ar}. وش عندنا اليوم؟", f"هلا {name_ar}، أنا هنا.", f"{part} {name_ar}، وش في بالك؟"] if ar else
            [f"{part}, {name}. What are we doing?", f"Hey {name}, I'm here.", f"{part}, {name}. What's first?"])})
        self.overlay.send(op="gesture", kind="wiggle")

    def watch_film(self) -> None:
        """Does something really play? A browser tab can hold the loudspeaker for hours without a sound, so sound itself is measured."""
        import actions
        import music
        film, silent_t = Film(), time.time()
        music.mark(False)
        while not self.closing:
            time.sleep(1.5)
            try:
                apps, sys_ = actions.playing() or [], getattr(self.parts.ears, "sys", None)
                line = bool(apps)
                if self.parts.ears:
                    self.parts.ears.player = line
                silent_t = time.time() if line else silent_t
                if not line and time.time() - silent_t > 30:
                    music.mark(False)                           # the song is over: what comes next may be a film
                mine = self.parts.mouth.speaking() or self.core.now() - self.core.last_voice_t < 3        # her own voice is no film
                loud = bool(line and not mine and sys_ is not None and sys_.ok and sys_.playing(1.4))
                on = film.look(time.time(), line, loud, mine) and not music.only_music(apps)
            except Exception as e:
                log(f"[film] {e!r}")
                time.sleep(60)
                continue
            if on != self.core.film:
                self.core.post({"ev": "film", "on": on})

    def watch_claude(self) -> None:
        """Whether there is a Claude account, looked up at the start, so that the first sentence doesn't wait for a no. While there is none it looks
        again now and then: somebody may sign in without the card."""
        import connections
        alone = False
        while not self.closing:
            state = connections.claude()[0]
            if state == connections.OFF and not alone:
                alone = True
                log("[no Claude account: her quick rules, her quick brain and her spare mind are on their own]")
                self.core.post({"ev": "claude", "on": False})
                self.parts.spare and self.parts.spare.warm()
            elif state == connections.OK:
                if alone:
                    self.connected("claude", "")
                return
            for _ in range(120):
                if self.closing:
                    return
                time.sleep(1)

    def keep_room(self) -> None:
        """When the Mac gets short of memory, the part that he will miss least goes (model_keeper.py). Sizes are read, the seconds were measured on an M4 Pro."""
        import model_keeper
        from options import talking
        mouth, ear, local = self.parts.mouth, getattr(self.parts.ears, "whisper", None), self.local
        parts = []
        if mouth and hasattr(mouth, "give_back"):
            parts += [model_keeper.Part("her voice", mouth.mb, mouth.used, mouth.give_back, back=3.0, felt=2.0, busy=mouth.in_use),
                      model_keeper.Part("her Arabic voice", lambda: 600.0 if mouth.has("ar") and mouth.first == "en" else 0.0, lambda: mouth.used("ar"), lambda: mouth.give_back("ar"),
                                  back=1.0, felt=1.5, busy=mouth.in_use)]
        if ear and hasattr(ear, "loading") and mouth:
            mouth.others_load = lambda: ear.loading
        if ear and hasattr(ear, "give_back"):
            parts.append(model_keeper.Part("the careful listener", ear.mb, ear.used, ear.give_back, back=1.3, felt=1.5, busy=lambda: bool(ear._wait) or getattr(ear, "talk", lambda: False)(),
                                     last=lambda: getattr(ear, "precious", False)))
        if local:
            local.weighed = True                        # it used to leave by itself at every critical moment, also a second after an order: 27 times an hour
            parts.append(model_keeper.Part("the local mind", lambda: (hardware.of(local.p.pid) or (0.0,))[0] if local.p and local.ready else 0.0, lambda: local.used, local.stop, back=1.7))
        self.keeper = model_keeper.Keeper(parts, log, self.parts.facts and self.parts.facts.note, talking=talking)
        self.keeper.start()

    def watch_local(self) -> None:
        """Her local mind: loaded after everything she needs to talk, and put away when the Mac needs the memory."""
        end, mouth = time.monotonic() + 20, self.parts.mouth       # not two heavy starts at once; without a voice, or with a slow one, it still comes
        time.sleep(1)
        while time.monotonic() < end and not self.closing and mouth and hasattr(mouth, "ready") and not mouth.ready():
            time.sleep(0.25)
        if not self.closing:
            self.local.start()
        while not self.closing:
            time.sleep(30)
            try:
                self.local.look_after()
            except Exception as e:
                log(f"[local mind] {e!r}")

    def watch_taste(self) -> None:
        """What plays, every few seconds while something does. Nobody is asked anything and nothing leaves the Mac."""
        import maclife
        while not self.closing:
            time.sleep(tastes.EVERY)
            try:
                if self.media():
                    self.tastes.look(maclife.now_playing())
            except Exception as e:
                log(f"[taste] {e!r}")
                time.sleep(300)

    def reminders(self) -> None:
        """What she promised to tell him at a time (promises.py). No AI is asked anything."""
        from promises import AWAY, Promises
        from takeover import _idle as idle
        p, c, back = Promises(REMINDERS), self.core, []
        time.sleep(6)
        while not self.closing:
            try:
                for key, what, words in p.ready():
                    away = what == "due" and idle() > AWAY and c.now() - c.talked_t > AWAY
                    c.post({"ev": "promise", "text": words, "due": what == "due", "told": lambda k=key, w=what: self.then(p.told(k, w))})
                    if away:
                        back.append(words)
                if back and idle() < 4:
                    ar = any("\u0600" <= x <= "\u06ff" for x in back[0])
                    c.post({"ev": "promise", "text": ("وأنت بعيد ذكّرتك: " if ar else "While you were away: ") + " ".join(back), "due": True})
                    back = []
            except Exception as e:  # noqa: BLE001 - one bad entry must not end all the others
                log(f"✗ reminders: {type(e).__name__}: {e}")
                time.sleep(10)
            time.sleep(1)

    def then(self, what: str) -> None:
        """What the Mac does after a promise was said: only sleep, and three seconds later or when nobody speaks any more, so that she can finish and he can say no."""
        if what == "sleep":
            import actions
            import options
            since, core = time.time(), self.core
            talked = core.talked_t                  # his words, not last_voice_t: that is her own voice, and she has just begun to say it

            def sleep(tries: int = 0) -> None:
                if options.halted(since) or core.talked_t != talked:
                    return
                if core.talker or core._talking():
                    if tries < 60:
                        threading.Timer(0.5, sleep, (tries + 1,)).start()
                    return
                actions.run(actions.Step("sleep", {}))
            threading.Timer(3.0, sleep).start()

    def learning(self) -> None:
        """In quiet moments she turns recent talk into facts. Memory itself decides; without new talk it asks nothing."""
        while not self.closing:
            time.sleep(60)
            c = self.core
            self.usage()
            if self.plan.job and not c.busy_id and not (self.parts.jobs and any(j.get("state") == "running" for j in self.parts.jobs.list())):
                self.plan.after()
            if self.parts.memory and not c.busy_id and c.now() - c.talked_t > 300:
                self.parts.memory.learn()
                if not self.parts.memory.told:
                    self.lessons()

    def lessons(self) -> None:
        """Once a day, in the evening: what went wrong becomes a way to do it better. He can read what she took from it."""
        s = self.parts.slips
        if s and not self.core.offline and s.due():
            if got := s.review():
                self.core.notes.append("Lessons you took from your own mistakes today: " + " ".join(got))
                self.note("lesson", {"en": "I learned from today: ", "ar": "تعلمت من اليوم: "}[self.core.lang] + " ".join(got), "good", 20.0)

    def usage(self) -> None:
        """What every answer reports about his plan. The side mind has newer numbers when it spoke last, but the same plan."""
        for part in (self.parts.side, self.parts.mind):
            if part and part.limits:
                self.plan.look(part.limits, part.resets)

    def before_job(self, text: str) -> str:
        """Just before a new request goes to her mind."""
        try:
            TURN.touch()                        # from here on a hand on the mouse means this request
        except OSError as e:
            log(f"✗ {TURN}: {e}")
        self.usage()
        return self.plan.before(text)

    HUNG, HUNG_AGAIN = 45.0, 900.0

    def mac_health(self) -> None:
        """Every few minutes one look at the Mac itself. Never in the middle of a film or a task."""
        from health import Health
        h = Health(lambda text: self.core.post({"ev": "note", "key": "mac", "text": text, "kind": "info", "secs": 9.0}))
        time.sleep(90)
        while not self.closing:
            if not (self.core.film or self.core.busy_id):
                try:
                    h.check()
                except Exception as e:  # noqa: BLE001 - a look at the Mac must never cost her anything
                    log(f"✗ [health: {type(e).__name__}: {e}]")
            time.sleep(300)

    def guard(self) -> None:
        """Her core never waits for anything long. When it stands still she can't hear, answer or even quit:
        write down where it hangs and open her again, at most once in a quarter of an hour."""
        import faulthandler
        mark = WORKDIR / "hung"
        while not self.closing:
            time.sleep(5)
            still = time.monotonic() - self.core.beat
            if still < self.HUNG or self.closing:
                continue
            log(f"✗ [guard: the core has stood still for {still:.0f} s]")
            try:
                for to in filter(None, (sys.stderr, getattr(sys.stderr, "beside", None))):       # closing may hang as well, and then only the second log is left
                    faulthandler.dump_traceback(file=to, all_threads=True)
                last = mark.stat().st_mtime if mark.exists() else 0
                if time.time() - last < self.HUNG_AGAIN:
                    time.sleep(60)
                    continue
                mark.touch()
                self.reopen()
            except Exception as e:
                log(f"✗ [guard: {type(e).__name__}: {e}]")

    def hands_off(self) -> None:
        """Her mind wanted to click, or to look, and macOS does not let her (mac_mcp.py found out): the card, and afterwards she goes on with it."""
        flag = WORKDIR / "hands.off"
        if flag.exists():
            key = "screen" if flag.read_text().strip() == "screen" else "hands"
            flag.unlink(missing_ok=True)
            log(f"? [she may not {'look' if key == 'screen' else 'click'} here: macOS does not allow it]")
            self.needs.opened.pop(key, None)            # he is waiting for exactly this, so not "again in a few minutes"
            self.needs.open(key, self.core.ask_text)

    def first_look(self) -> None:
        """Something she cannot do without is missing: the list of everything, with its real state, instead of a voice that fails later."""
        time.sleep(3)
        try:
            off = [k for k in ("mic", "hands", "screen", "claude") if self.needs.state(k)[0] == "off"]
            told = WORKDIR / "keys-told"                # the talk key: he sees once that it needs a switch, and may leave it off
            if not off and not told.exists() and self.needs.state("keys")[0] == "off":
                off = ["keys"]
                told.touch()
            if off and not self.closing:
                log(f"? missing at the start: {', '.join(off)}")
                self.needs.check()
        except Exception as e:  # noqa: BLE001
            log(f"✗ [first look: {type(e).__name__}: {e}]")

    def reopen(self) -> None:
        log("[guard: opening her again]")
        subprocess.Popen(["/bin/sh", "-c", 'sleep 6; open -g "$0"', APP], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.close()                # ends by itself within 4 s, whatever hangs

    # ---- life ----------------------------------------------------------------------------------------------
    def close(self) -> None:
        import spotify
        spotify.forget()
        if self.closing:
            return
        self.closing = True
        if self.awake:
            self.awake.terminate()
        threading.Timer(4.0, lambda: os._exit(0)).start()       # quit must always quit
        self.core.running = False
        self.copy_log()                             # already now: when something below hangs, the timer ends her, and the log that shows why would be gone
        self.share.end()                            # his microphone first
        if getattr(self, "local", None):
            threading.Thread(target=self.local.stop, daemon=True).start()
        for name in ("trail", "ears", "mouth", "mind", "side", "jobs", "crew", "memory"):
            part = getattr(self.parts, name, None)
            for how in ("stop",) if name == "ears" else ("close",):      # Ears.close(on) is the switch for listening, not the end
                if part is not None and hasattr(part, how):
                    try:
                        getattr(part, how)()
                    except Exception as e:
                        log(f"[closing {name}: {type(e).__name__}: {e}]")
                    break
        try:                                        # ended in the middle of a voice message: the one that would have put his microphone back is gone now
            import voice_message
            voice_message.back() and log("[his own microphone is back]")
        except Exception as e:
            log(f"✗ [his microphone could not be put back: {type(e).__name__}: {e}]")
        self.overlay.close()
        log("Bye.")
        self.keep_log()

    def keep_log(self) -> None:
        """The next start empties the log, and with it what went wrong before. What becomes of old ones: aftercare.tidy."""
        if self.copy_log():
            first_log_kept(WORKDIR / "logs")
        try:
            import aftercare
            aftercare.close(WORKDIR / "agent.log", WORKDIR)
            aftercare.tidy(WORKDIR / "logs", agreed=self.set.get("old_logs") is True)
        except Exception as e:
            log(f"[aftercare: {type(e).__name__}: {e}]")

    def answered(self) -> None:
        """The first wish that came to a good end: from now on this version is the one that works, and stays."""
        self.parts.answered = None
        TRYING.unlink(missing_ok=True)
        log("[this new version has answered: it stays]")

    def copy_log(self) -> bool:
        try:
            old = WORKDIR / "logs"
            old.mkdir(exist_ok=True)
            self.kept = getattr(self, "kept", "") or time.strftime("agent-%Y-%m-%d-%H%M%S.log")
            (old / self.kept).write_bytes((WORKDIR / "agent.log").read_bytes())
            return True
        except OSError as e:
            log(f"[the log was not kept: {e}]")
            return False

    def run(self) -> None:
        import first_run
        if not first_run.done():        # who is she working for? Only asked once
            sys.exit(0)                 # he closed the window: his choice, not a failed start
        self._one = one_copy()
        cut = second_log(WORKDIR / "logs")
        self.lacks = permissions()          # she starts all the same: her card shows what is missing, and waits with him until it is there
        t, early = time.time(), []

        def leave(*_):                      # also in the first seconds, while she is being put together: then she goes as soon as she can close everything
            early.append(1)
            if getattr(self, "core", None):
                self.core.post({"ev": "quit"})
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, leave)
        self.build()
        if early:
            self.core.post({"ev": "quit"})
        if cut:
            log(f"✗ [the last time she ended without closing (a crash, or somebody stopped her): what she wrote until then is in logs/{cut.name}]")
            self.parts.facts and self.parts.facts.note("cut")
        if TRYING.exists():
            self.parts.answered = self.answered
        self.keys()
        import net
        self.net = net.Net(self.core.post, lambda: bool(self.core.busy_id or self.core.side_ids) and self.parts.mind.busy()
                           or bool(self.parts.side and self.parts.side.busy()), log=log).start()
        for job in (self.hello, self.keep_room, self.reminders, self.learning, self.watch_film, self.watch_taste, self.follow_settings, self.guard, self.mac_health, self.first_look):
            threading.Thread(target=job, daemon=True, name=job.__name__).start()
        log(f"[Orbit is up in {time.time() - t:.1f}s]")
        code = 1
        try:
            self.core.run()
            code = 0
            if TRYING.exists():
                TRYING.write_text("0")              # closed in the normal way: this start counts as a good one
        except BaseException:
            traceback.print_exc()                   # before the end below, or nobody would see why
        finally:
            try:
                self.close()
            except Exception:
                traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(code)                          # everything is closed: waiting for the timer of close() kept a new start out for four seconds


if __name__ == "__main__":
    patient_log()
    App().run()
