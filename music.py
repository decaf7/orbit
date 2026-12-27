"""Music without thinking: a song she chooses, another one than this, one by name. Spotify when it is here and signed in, else YouTube at once.
Asking her mind for this took 10 to 60 seconds: it chose, searched, looked at the page and clicked."""
from __future__ import annotations

import random
import time
from collections import deque

import spotify
from options import WORKDIR

SONG = WORKDIR / "song.on"

# (title, by, Spotify id, YouTube id, language): what she puts on when the choice is hers. Every id was looked up.
SONGS = [("Blinding Lights", "The Weeknd", "0VjIjW4GlUZAMYd2vXMi3b", "4NRXx6U8ABQ", "en"), ("Levitating", "Dua Lipa", "39LLxExYz6ewLAcYrzQQyP", "TUVcZfQe-Kw", "en"),
         ("As It Was", "Harry Styles", "4Dvkj6JhhA12EX05fT7y2e", "H5v3kku4y6Q", "en"), ("Sunflower", "Post Malone, Swae Lee", "3KkXRkHbMCARz0aVfEt68P", "ApXoWvfEYVU", "en"),
         ("Starboy", "The Weeknd", "7MXVkk9YMctZqd1Srtv4MB", "34Na4j8AVgA", "en"), ("Bohemian Rhapsody", "Queen", "7tFiyTwD0nx5a1eklYtX2J", "fJ9rUzIMcZQ", "en"),
         ("Billie Jean", "Michael Jackson", "5ChkMS8OtdzJeqyybCc9R5", "Zi_XLOBDo_Y", "en"), ("Mr. Brightside", "The Killers", "3n3Ppam7vgaVa1iaRUc9Lp", "gGdGFtwCNBE", "en"),
         ("Don't Stop Believin'", "Journey", "4bHsxqR3GMrXTxEPLuK5ue", "1k8craCGpgs", "en"), ("Africa", "Toto", "2374M0fQpWi3dLnB54qaLX", "FTQbiNvZqaY", "en"),
         ("September", "Earth, Wind & Fire", "2grjqo0Frpf2okIBiifQKs", "Gs069dndIYk", "en"), ("Viva La Vida", "Coldplay", "1mea3bSkSGXuIRvnydlB5b", "dvgZkm1xWPE", "en"),
         ("Dreams", "Fleetwood Mac", "0ofHAoxe9vBkTCp2UQIavz", "Y3ywicffOj4", "en"),
         ("Nour El Ein", "Amr Diab", "3ZTuYuaV1fhdNnuIBuzTYy", "KLJA-srM_yM", "ar"), ("Tamally Maak", "Amr Diab", "6TYFcqqQVQPb3YsgfRhvqs", "EgmXTmj62ic", "ar"),
         ("Al Amaken", "محمد عبده", "5V1oeqcpywHxEV6jFHOxoG", "DRBUHKmElkY", "ar"), ("Ya Tayeb Lqalb", "عبدالمجيد عبدالله", "1MZT4eToJ8SJW5MSfQRCH6", "IKLTTbQTW8w", "ar"),
         ("3 Daqat", "Abu, Youssra", "0uxTfF35vomzEtb7sHlP1N", "ejvpVhvKesM", "ar")]
# Names that mean music and nothing else: "play Drake" needs no thinking.
ARTISTS = set("""drake|the weeknd|weeknd|taylor swift|ed sheeran|adele|beyonce|rihanna|eminem|kanye|kanye west|travis scott|kendrick lamar|frank ocean|bad bunny|billie eilish|ariana grande
justin bieber|bruno mars|coldplay|queen|michael jackson|dua lipa|harry styles|post malone|sza|tyler the creator|j cole|future|21 savage|playboi carti|lana del rey|arctic monkeys|the beatles
beatles|pink floyd|linkin park|metallica|nirvana|imagine dragons|maroon 5|shakira|lady gaga|katy perry|olivia rodrigo|sabrina carpenter|doja cat|cardi b|nicki minaj|central cee|daft punk
david guetta|calvin harris|hans zimmer|bob marley|50 cent|2pac|tupac|jay z|snoop dogg|sam smith|sia|lorde|radiohead|gorillaz|abba|elton john|bts|blackpink|stromae|cigarettes after sex
amr diab|fairuz|um kulthum|umm kulthum|mohammed abdu|abdul majeed abdullah|rashed al majed|nancy ajram|elissa|hussain al jassmi|kadim al sahir|tamer hosny|sherine|wegz|marwan pablo|cairokee
عمرو دياب|فيروز|ام كلثوم|محمد عبده|عبدالمجيد عبدالله|عبد المجيد عبد الله|عبدالمجيد|راشد الماجد|رابح صقر|نانسي عجرم|نانسي|اليسا|حسين الجسمي|كاظم الساهر|تامر حسني|شيرين|ويجز|كايروكي|ماجد المهندس|عبادي الجوهر|طلال مداح|عايض|خالد عبدالرحمن|نوال الكويتيه|احلام|اصاله""".replace("\n", "|").split("|"))
MOODS = (r"(?:sad|happy|chill|chilled|calm|relaxing|relaxed|quiet|soft|slow|romantic|love|party|workout|gym|hype|energetic|upbeat|focus|study|sleep|sleepy|morning|night|driving|road trip|summer|christmas|"
         r"piano|guitar|jazz|classical|lofi|lo-fi|rock|pop|rap|hip hop|hip-hop|r&b|metal|country|techno|house|electronic|dance|reggae|latin|arabic|khaleeji|saudi|english|old|new|90s|80s|2000s)")
_recent: deque = deque(maxlen=9)                        # not the same one twice in a row; forgotten when she closes
_shut = -1e9                                            # when Spotify last showed nothing at all: signed out, or its first page
SHUT = 600.0


def here() -> bool:
    """Is Spotify on this Mac?"""
    try:
        from AppKit import NSWorkspace
        return NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_("com.spotify.client") is not None
    except Exception:  # noqa: BLE001
        return False


def mark(song: bool) -> None:
    """What sounds in the browser now is a song she put on (or no longer). Her tools run in another process, so it stands in a file."""
    try:
        SONG.touch() if song else SONG.unlink(missing_ok=True)
    except OSError:
        pass


def only_music(apps: list[str] | None) -> bool:
    """Nothing but music plays. A song is no film: she keeps her voice and hears him without her name."""
    import actions
    return bool(apps) and all(a in ("Spotify", "Music") or a in actions.BROWSERS and SONG.exists() for a in apps)


def _tube(what: str) -> tuple[bool, str]:
    import direct_actions
    ok, said = direct_actions.play_video(what)
    mark(ok)
    return ok, said


def _show(name: str, video: str) -> tuple[bool, str]:
    import direct_actions
    bad = direct_actions._open(f"https://www.youtube.com/watch?v={video}")
    mark(not bad)
    return not bad, bad or f"Opened “{name}” on YouTube; it starts by itself."


def _on() -> dict:
    """{"app","title",...} of what is on or paused, {} when nothing is."""
    try:
        import maclife
        return maclife.now_playing() or {}
    except Exception:  # noqa: BLE001 - not knowing it is no reason to play nothing
        return {}


def _next() -> None:
    import actions
    actions._media({"act": "next"}, False)


def play(what: str, kind: str = "", stop=lambda: False, only: bool = False, has=here, tube=_tube, find=spotify.play, clock=time.monotonic) -> tuple[bool, str]:
    """By name. only: he said "on Spotify"."""
    global _shut
    if not what.strip():
        return choose(stop, has=has, clock=clock)
    if not has():
        return (False, "Spotify is not on this Mac.") if only else tube(what + ("" if kind in ("artist", "album", "playlist") else " song"))
    if not only and clock() - _shut < SHUT:
        return tube(what)
    ok, said = find(what, kind, stop)
    if not ok and said != "Stopped." and "did not come up" in said and not only:       # signed out, or it hangs: he wants music, not a reason
        _shut = clock()
        return tube(what)
    return ok, said


def choose(stop=lambda: False, lang: str = "en", has=here, show=None, start=None, clock=time.monotonic, dice=random.choice) -> tuple[bool, str]:
    """One she likes."""
    global _shut
    pool = [s for s in SONGS if s[4] == lang and s[2] not in _recent] or [s for s in SONGS if s[4] == lang] or SONGS
    title, by, ident, video, _ = dice(pool)
    _recent.append(ident)
    if has() and clock() - _shut >= SHUT:
        ok, said = (start or _start)(title, by, ident, stop)
        if ok or said == "Stopped.":
            return ok, said
        _shut = clock()
    if stop():
        return False, "Stopped."
    return (show or _show)(f"{title} by {by}", video)


def _start(title: str, by: str, ident: str, stop) -> tuple[bool, str]:
    return spotify._start(title, "track", ident, by, stop, spotify._tell, spotify.now, time.monotonic, time.sleep, spotify._how)


def swap(stop=lambda: False, lang: str = "en", on=_on, skip=_next, pick=None, clock=time.monotonic, sleep=time.sleep) -> tuple[bool, str]:
    """Another one than this. The player's own next song, and when that brings nothing new, one she chooses."""
    was = on()
    if was.get("title") and was.get("playing"):
        skip()
        end = clock() + 2.0
        while clock() < end and not stop():
            n = on()
            if n.get("title") and n["title"] != was["title"]:
                return True, f"Playing “{n['title']}”" + (f" by {n['artist']}." if n.get("artist") else ".")
            sleep(0.1)
    if stop():
        return False, "Stopped."
    return (pick or choose)(stop, lang)
