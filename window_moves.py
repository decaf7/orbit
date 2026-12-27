"""How Orbit carries a window: the same few sums for the window (actions.py moves it) and for her hands (face_reach.py), so they stay together."""
import math

GRAB = 0.24                      # seconds until her hands reach it, then it moves
WAYS = {"go": 0.0, "shake": 0.9, "wiggle": 1.1, "bounce": 1.0, "circle": 2.4}      # seconds; all but "go" end where they began, and "go" takes as long as its way is


def seconds(way: str, a, b) -> float:
    return WAYS[way] or min(0.85, 0.34 + math.hypot(b[0] - a[0], b[1] - a[1]) / 2600)


def spot(way: str, a, b, p: float, area=None) -> tuple[float, float]:
    """Top left corner at p (0 to 1) of the way."""
    p = min(1.0, max(0.0, p))
    calm = math.sin(math.pi * p)
    if way == "shake":
        return a[0] + 30 * math.sin(p * math.pi * 10) * calm, a[1]
    if way == "wiggle":
        return a[0] + 20 * math.sin(p * math.pi * 6) * calm, a[1] + 9 * math.sin(p * math.pi * 12) * calm
    if way == "bounce":
        return a[0], a[1] - 46 * abs(math.sin(p * math.pi * 3)) * (1 - p)
    if way == "circle":
        e, r = p * p * (3 - 2 * p), 150.0
        if area:                                         # as large as the screen leaves room for
            r = max(40.0, min(260.0, max(area[0] + area[2] - a[0] - a[2], a[0] - area[0], 80), (area[3] - a[3]) / 2 if area[3] - a[3] > 80 else 60))
        x, y = a[0] + r * math.sin(2 * math.pi * e), a[1] - r * (1 - math.cos(2 * math.pi * e)) * (1 if not area or a[1] - 2 * r > area[1] else -1)
        return (x, y) if not area else (x, max(area[1], y))
    e = p * p * p * (p * (6 * p - 15) + 10)
    return a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e - 14 * calm * min(1.0, math.hypot(b[0] - a[0], b[1] - a[1]) / 300)
