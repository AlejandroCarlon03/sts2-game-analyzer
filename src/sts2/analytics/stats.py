"""Statistical helpers shared by the analytics modules.

Run histories are small -- a card that appears in 8 runs is common -- so raw
percentages are badly misleading. A card with 3 wins from 4 runs shows 75%,
but its true rate could plausibly be anywhere from 30% to 95%. Every rate
reported to the user is therefore paired with a confidence interval, and
rankings sort by the interval's lower bound rather than the point estimate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Two-sided normal quantiles for the usual confidence levels.
Z_90 = 1.6449
Z_95 = 1.9600
Z_99 = 2.5758

# Below this many observations a rate is reported but never ranked.
MIN_SAMPLE = 5


@dataclass(frozen=True, slots=True)
class Interval:
    """A proportion with a confidence interval, all on a 0-100 scale."""

    rate: float
    low: float
    high: float
    n: int

    @property
    def margin(self) -> float:
        """Half-width of the interval -- a plain readout of uncertainty."""
        return (self.high - self.low) / 2

    @property
    def is_reliable(self) -> bool:
        return self.n >= MIN_SAMPLE


def safe_rate(wins: int, total: int) -> float:
    """Win percentage, or 0.0 when nothing has been observed."""
    return (wins / total * 100) if total > 0 else 0.0


def wilson_interval(successes: int, n: int, z: float = Z_95) -> Interval:
    """Wilson score interval for a binomial proportion, as percentages.

    Preferred over the textbook normal approximation, which misbehaves badly
    at the sample sizes in a run history: at 0 wins from 6 runs the normal
    interval collapses to exactly [0, 0], claiming certainty from six
    observations. Wilson stays inside [0, 100] and keeps sensible width.
    """
    if n <= 0:
        return Interval(0.0, 0.0, 0.0, 0)

    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))

    return Interval(
        rate=round(p * 100, 1),
        low=round(max(0.0, center - half) * 100, 1),
        high=round(min(1.0, center + half) * 100, 1),
        n=n,
    )


def wilson_diff_significant(
    a_successes: int, a_n: int, b_successes: int, b_n: int, z: float = Z_95
) -> bool:
    """Whether two proportions differ beyond overlap of their Wilson intervals.

    A deliberately conservative screen: non-overlapping intervals imply a
    significant difference, though the converse does not hold. Used only to
    flag findings worth a second look, never as a formal hypothesis test.
    """
    if a_n <= 0 or b_n <= 0:
        return False
    a = wilson_interval(a_successes, a_n, z)
    b = wilson_interval(b_successes, b_n, z)
    return a.low > b.high or b.low > a.high


def fmt_time(seconds: float | int) -> str:
    """Format a duration. Negative values are the game's 'never happened'
    sentinel (``fastest_win_time`` is -1 until a character records a win)."""
    if seconds is None or seconds < 0:
        return "N/A"
    hours, rem = divmod(int(seconds), 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"
