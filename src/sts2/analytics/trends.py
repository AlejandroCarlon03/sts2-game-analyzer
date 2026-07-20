"""Performance over time and across game patches.

Runs in the reference history span eight builds (v0.98.0 to v0.107.1). Balance
changes between those builds mean pooled statistics mix incomparable versions,
so patch is exposed as a first-class dimension rather than averaged away.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

import pandas as pd

from ..core.models import Run
from .stats import safe_rate, wilson_interval


def _version_key(build_id: str) -> tuple[int, ...]:
    """Sort key for a ``vMAJOR.MINOR.PATCH`` build string.

    Needed because lexicographic order puts v0.107 before v0.98.
    """
    parts = build_id.lstrip("v").split(".")
    key = []
    for part in parts:
        try:
            key.append(int(part))
        except ValueError:
            key.append(0)
    return tuple(key)


def run_timeline(runs: list[Run]) -> pd.DataFrame:
    """One row per run, chronologically -- the base table for the run browser.

    Columns: ``index``, ``date``, ``timestamp``, ``character``, ``ascension``,
    ``result``, ``win``, ``run_time``, ``floors``, ``acts``, ``deck_size``,
    ``killed_by``, ``build_id``, ``players``, ``mode``, ``seed``, ``path``.
    """
    rows = []
    for i, run in enumerate(sorted(runs, key=lambda r: r.start_time)):
        rows.append(
            {
                "index": i,
                "date": datetime.fromtimestamp(run.start_time, tz=UTC),
                "timestamp": run.start_time,
                "character": run.character_name,
                "ascension": run.ascension,
                "result": "Win" if run.win else ("Abandoned" if run.was_abandoned else "Loss"),
                "win": run.win,
                "run_time": run.run_time,
                "floors": run.floors_reached,
                "acts": run.acts_reached,
                "deck_size": run.deck_size,
                "killed_by": run.killed_by,
                "build_id": run.build_id,
                "players": run.player_count,
                "mode": "Co-op" if run.is_multiplayer else "Solo",
                "seed": run.seed,
                "path": run.path,
            }
        )
    return pd.DataFrame(rows)


def rolling_win_rate(runs: list[Run], window: int = 20) -> pd.DataFrame:
    """Win rate over a trailing window of runs.

    Plotted against run index rather than date, so clusters of runs in one
    evening do not compress the x-axis.

    Columns: ``index``, ``date``, ``rolling_win_rate``, ``cumulative_win_rate``.
    """
    ordered = sorted(runs, key=lambda r: r.start_time)
    if not ordered:
        return pd.DataFrame(columns=["index", "date", "rolling_win_rate", "cumulative_win_rate"])

    rows = []
    wins_so_far = 0
    for i, run in enumerate(ordered):
        wins_so_far += run.win
        window_runs = ordered[max(0, i - window + 1) : i + 1]
        rows.append(
            {
                "index": i,
                "date": datetime.fromtimestamp(run.start_time, tz=UTC),
                "rolling_win_rate": round(
                    safe_rate(sum(r.win for r in window_runs), len(window_runs)), 1
                ),
                "cumulative_win_rate": round(safe_rate(wins_so_far, i + 1), 1),
            }
        )
    return pd.DataFrame(rows)


def by_month(runs: list[Run]) -> pd.DataFrame:
    """Win rate aggregated by calendar month.

    Columns: ``month``, ``runs``, ``wins``, ``win_rate``, ``ci_low``,
    ``ci_high``, ``avg_ascension``.
    """
    groups: dict[str, list[Run]] = defaultdict(list)
    for run in runs:
        key = datetime.fromtimestamp(run.start_time, tz=UTC).strftime("%Y-%m")
        groups[key].append(run)

    rows = []
    for month in sorted(groups):
        group = groups[month]
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "month": month,
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
                "avg_ascension": round(sum(r.ascension for r in group) / len(group), 1),
            }
        )
    return pd.DataFrame(rows)


def by_patch(runs: list[Run]) -> pd.DataFrame:
    """Win rate per game build, in version order.

    Sample sizes per patch are usually small, so ``reliable`` marks the rows
    worth reading. Differences here confound player skill improving over time
    with the game's own balance changes -- neither effect can be isolated from
    this data alone.

    Columns: ``build_id``, ``runs``, ``wins``, ``win_rate``, ``ci_low``,
    ``ci_high``, ``avg_ascension``, ``first_played``, ``reliable``.
    """
    groups: dict[str, list[Run]] = defaultdict(list)
    for run in runs:
        if run.build_id:
            groups[run.build_id].append(run)

    rows = []
    for build in sorted(groups, key=_version_key):
        group = groups[build]
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "build_id": build,
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
                "avg_ascension": round(sum(r.ascension for r in group) / len(group), 1),
                "first_played": datetime.fromtimestamp(
                    min(r.start_time for r in group), tz=UTC
                ),
                "reliable": ci.is_reliable,
            }
        )
    return pd.DataFrame(rows)


def ascension_progression(runs: list[Run]) -> pd.DataFrame:
    """Ascension level attempted over time, with a running maximum.

    Columns: ``index``, ``date``, ``ascension``, ``max_so_far``, ``win``.
    """
    ordered = sorted(runs, key=lambda r: r.start_time)
    rows = []
    best = 0
    for i, run in enumerate(ordered):
        best = max(best, run.ascension)
        rows.append(
            {
                "index": i,
                "date": datetime.fromtimestamp(run.start_time, tz=UTC),
                "ascension": run.ascension,
                "max_so_far": best,
                "win": run.win,
            }
        )
    return pd.DataFrame(rows)
