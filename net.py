"""Is Claude reachable? Her thinking needs the internet; without this she just went silent when it dropped.

It only looks while somebody waits for an answer, or until a lost connection is back: a bare connect, nothing is sent."""
import os
import queue
import socket
import threading
import time

HOST, PORT = "api.anthropic.com", 443


def reach(limit: float = 3.0) -> bool:
    """Looking up a name can hang far longer than any timeout, so it gets a thread that may be left behind."""
    box: queue.Queue = queue.Queue()

    def run() -> None:
        try:
            socket.create_connection((HOST, PORT), timeout=limit).close()
            box.put(True)
        except OSError:
            box.put(False)
    threading.Thread(target=run, daemon=True, name="net-try").start()
    try:
        return box.get(timeout=limit)
    except queue.Empty:
        return False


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


class Net:
    EVERY, FAILS = 2.0, 3           # three misses in a row, about 5 s: a hiccup is not an outage
    ROAMS = 0.8                     # changing Wi-Fi or waking up leaves the Mac without a way out for a moment: looked at again, twice

    def __init__(self, emit, waiting, reach=reach, log=print, routed=routed) -> None:
        self.routed = routed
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
            self.up = False
            self.log("[net: this Mac is offline]")
            return self.emit({"ev": "net", "up": False})
        if self.up and not self.waiting():
            self.misses = 0
            return
        ok = self.reach()
        self.misses = 0 if ok else self.misses + 1
        if ok != self.up and (ok or self.misses >= self.FAILS):
            self.up = ok
            self.log(f"[net: {'back' if ok else 'Claude cannot be reached'}]")
            self.emit({"ev": "net", "up": ok})
