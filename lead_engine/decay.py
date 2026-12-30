"""Time decay for behavioral and intent signals.

Engagement is worth less as it ages. A demo request from yesterday should
outrank a webinar attendance from last quarter. Half-life is configurable
per activity type so high-intent actions can decay more slowly than
anonymous page views.
"""

from __future__ import annotations


def decay_points(points: float, age_in_days: float | None, half_life_days: float) -> float:
    """Return points after exponential half-life decay.

    If age is unknown, the original points are withheld rather than guessed.
    Callers should treat a missing timestamp as unknown engagement, not as
    fresh engagement.
    """
    if age_in_days is None:
        return 0.0
    if points == 0:
        return 0.0
    if half_life_days <= 0:
        return float(points)
    age = max(float(age_in_days), 0.0)
    return float(points) * (0.5 ** (age / float(half_life_days)))
