"""Is Claude reachable? Her thinking needs the internet; without this she just went silent when it dropped.

It only looks while somebody waits for an answer, or until a lost connection is back: a bare connect, nothing is sent."""
import os
import queue
import socket
import threading
import time

HOST, PORT = "api.anthropic.com", 443
NUMBER = ("17.253.144.10", 443)          # Apple's own front door by its number: reached without looking up a name


def reach(limit: float = 3.0) -> bool:
    """Looking up a name can hang far longer than any timeout, so it gets a thread that may be left behind."""
    return _done(lambda: socket.create_connection((HOST, PORT), timeout=limit).close(), limit)


def routed() -> bool:
    """Has this Mac any way out at all? macOS knows without asking anybody, in no time. True when it can't be told."""
    import ctypes
    try:
        sc = ctypes.CDLL("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        sc.SCNetworkReachabilityCreateWithAddress.restype = ctypes.c_void_p
        sc.SCNetworkReachabilityCreateWithAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        sc.SCNetworkReachabilityGetFlags.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        ref = sc.SCNetworkReachabilityCreateWithAddress(None, bytes([16, socket.AF_INET]) + bytes(14))
        if not ref:
            return True
        flags = ctypes.c_uint32()
        ok = sc.SCNetworkReachabilityGetFlags(ref, ctypes.byref(flags))
        cf.CFRelease(ref)
        return not ok or bool(flags.value & 2)
    except (OSError, AttributeError):
        return True


def why(limit: float = 2.5) -> str:
    """Claude can't be reached though this Mac has a way out. "claude": the internet works, only Claude doesn't answer. "portal": the Wi-Fi of a hotel or a
    cafe wants its own page signed first. "dns": the way out works, but no name is found. "": no internet. Asked of the little page macOS itself uses for this; nothing about him is sent."""
    import urllib.error
    import urllib.request
    box: queue.Queue = queue.Queue()

    def run() -> None:
        try:
            with urllib.request.urlopen("http://captive.apple.com/hotspot-detect.html", timeout=limit) as r:
                box.put("claude" if b"Success" in r.read(2000) else "portal")
        except urllib.error.HTTPError:
            box.put("portal")                           # somebody in between answers instead
        except (OSError, ValueError) as e:
            box.put("name" if isinstance(getattr(e, "reason", e), socket.gaierror) else "")
    threading.Thread(target=run, daemon=True, name="net-why").start()
    try:
        got = box.get(timeout=limit + 0.5)
    except queue.Empty:                                 # a lookup that hangs is as broken as one that fails
        got = "" if _done(lambda: socket.getaddrinfo("captive.apple.com", 80), 0.5) else "name"
    if got != "name":
        return got
    return "dns" if _done(lambda: socket.create_connection(NUMBER, timeout=1.5).close(), 1.5) else ""         # without a way out names fail as well


def _done(what, limit: float) -> bool:
    """Did this work within so many seconds? In a thread that may be left behind."""
    box: queue.Queue = queue.Queue()

    def run() -> None:
        try:
            what()
            box.put(True)
        except OSError:
            box.put(False)
    threading.Thread(target=run, daemon=True, name="net-try").start()
    try:
        return box.get(timeout=limit)
    except queue.Empty:
        return False


class Net:
    AGAIN = 15                      # looks: while it is down, what kind of trouble it is can change (he signed in on that page, but Claude is still away)
    EVERY, FAILS = 2.0, 3           # three misses in a row, about 5 s: a hiccup is not an outage
    ROAMS = 0.8                     # changing Wi-Fi or waking up leaves the Mac without a way out for a moment: looked at again, twice

    def __init__(self, emit, waiting, reach=reach, log=print, routed=routed, why=why) -> None:
        self.routed, self.why, self.kind, self.looks = routed, why, "", 0
        self.emit, self.waiting, self.reach, self.log = emit, waiting, reach, log
        self.up, self.misses, self.closed = True, 0, threading.Event()
        # Behind a proxy a direct connection says nothing about Claude.
        self.off = any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"))

    def start(self) -> "Net":
        if not self.off:
            threading.Thread(target=self._run, daemon=True, name="net").start()
        return self

    def close(self) -> None:
        self.closed.set()

    def _run(self) -> None:
        while not self.closed.wait(self.EVERY):
            try:
                self.look()
            except Exception as e:
                self.log(f"[net: {type(e).__name__}: {e}]")

    def look(self) -> None:
        if self.up and not any(self.routed() or self.closed.wait(self.ROAMS * bool(i)) for i in (1, 1, 0)):      # Wi-Fi off, cable out: known before he asks for anything
            self.up, self.kind, self.looks = False, "", 0
            self.log("[net: this Mac is offline]")
            return self.emit({"ev": "net", "up": False})
        if self.up and not self.waiting():
            self.misses = 0
            return
        ok = self.reach()
        self.misses = 0 if ok else self.misses + 1
        if ok != self.up and (ok or self.misses >= self.FAILS):
            self.up, self.looks, self.kind = ok, 0, "" if ok else self.why()
            self.log(f"[net: {'back' if ok else 'Claude cannot be reached' + {'claude': ', the internet works', 'portal': ', this Wi-Fi wants a sign-in', 'dns': ', names are not found (DNS)'}.get(self.kind, '')}]")
            self.emit({"ev": "net", "up": ok, **({"why": self.kind} if self.kind else {})})
        elif not self.up:
            self.looks += 1
            if self.kind and not self.routed():         # now the Wi-Fi is off as well: "the internet works" is no longer true
                self.kind, self.looks = "", 0
                self.emit({"ev": "net", "up": False, "why": ""})
            elif self.looks % self.AGAIN == 0 and self.routed() and (kind := self.why()) != self.kind:
                self.kind = kind
                self.emit({"ev": "net", "up": False, "why": kind})
