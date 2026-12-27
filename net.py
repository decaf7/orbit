"""Is Claude reachable? Orbit's thinking needs the internet, and the user should hear it when that is the trouble.

Every two seconds macOS is asked whether there is a way out. Claude's address is tried only while somebody waits for an answer or until a lost
connection is back: it connects and sends nothing. If that fails, why() loads one small page from Apple."""
import os
import queue
import socket
import threading

HOST, PORT = "api.anthropic.com", 443
NUMBER = ("17.253.144.10", 443)          # a server of Apple by its number, to connect without looking up a name


def reach(limit: float = 3.0) -> bool:
    """Can Claude's address be reached?"""
    return _done(lambda: socket.create_connection((HOST, PORT), timeout=limit).close(), limit)


def routed() -> bool:
    """Does this Mac have any way out? macOS knows at once, without asking the net. True when it can't be told."""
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
    """Why Claude can't be reached. "claude": the internet works, only Claude doesn't answer. "portal": the Wi-Fi of a hotel or a cafe wants a
    sign-in first. "dns": names are not found. "": no internet. It loads the page macOS itself uses for this; nothing about the user is sent."""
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
    """Did it work within `limit` seconds? On a thread that may be left behind, because looking up a name can hang far longer than any timeout."""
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
    AGAIN = 15                      # looks between two calls of why() while it is down: the trouble can change, for example after a sign-in
    EVERY, FAILS = 2.0, 3           # three misses in a row, so that a hiccup is no outage: about 5 s when they fail at once
    ROAMS = 0.8                     # after a change of Wi-Fi or on waking there is no way out for a moment, so routed() is asked twice more

    def __init__(self, emit, waiting, reach=reach, log=print, routed=routed, why=why) -> None:
        self.routed, self.why, self.kind, self.looks = routed, why, "", 0
        self.emit, self.waiting, self.reach, self.log = emit, waiting, reach, log
        self.up, self.misses, self.closed = True, 0, threading.Event()
        # behind a proxy a direct connection says nothing about Claude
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
        # Wi-Fi off or cable out: known before anybody asks for something
        if self.up and not any(self.routed() or self.closed.wait(self.ROAMS * bool(i)) for i in (1, 1, 0)):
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
            if self.kind and not self.routed():         # the Wi-Fi is off now as well, so "the internet works" is no longer true
                self.kind, self.looks = "", 0
                self.emit({"ev": "net", "up": False, "why": ""})
            elif self.looks % self.AGAIN == 0 and self.routed() and (kind := self.why()) != self.kind:
                self.kind = kind
                self.emit({"ev": "net", "up": False, "why": kind})
