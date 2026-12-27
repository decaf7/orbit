"""Orbit is one app with one icon. Her other parts run in Python, and macOS would give each of them an icon
of its own in the Dock (a bouncing rocket) the moment it touches the screen. This says: a part, not an app."""


def no_icon() -> None:
    """Call it before anything else that talks to the screen."""
    try:
        from Foundation import NSBundle
        NSBundle.mainBundle().infoDictionary()["LSUIElement"] = "1"
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except Exception:
        pass            # an icon too many is no reason not to start
