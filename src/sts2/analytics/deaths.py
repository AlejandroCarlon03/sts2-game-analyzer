"""Where and how runs end.

Wins and clean quits record ``NONE.NONE`` as the killer, so any distribution of
causes must exclude them or the top entry is meaningless -- 68 of 145 runs in
the reference save carry that sentinel.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import pandas as pd

from ..core.models import Run
from .stats import safe_rate, wilson_interval


def _fatal_runs(runs: list[Run]) -> list[Run]:
    """Runs that ended in a recorded death, excluding wins and clean quits."""
    return [r for r in runs if not r.win and r.killed_by]


def killers(runs: list[Run], top: int = 20) -> pd.DataFrame:
    """What ends runs, ranked by frequency.

    ``share`` is the percentage of deaths, not of all runs.

    Columns: ``killer``, ``deaths``, ``share``, ``avg_floor``, ``avg_ascension``.
    """
    fatal = _fatal_runs(runs)
    if not fatal:
        return pd.DataFrame(columns=["killer", "deaths", "share", "avg_floor", "avg_ascension"])

    groups: dict[str, list[Run]] = defaultdict(list)
    for run in fatal:
        groups[run.killed_by].append(run)

    rows = [
        {
            "killer": name,
            "deaths": len(group),
            "share": round(len(group) / len(fatal) * 100, 1),
            "avg_floor": round(sum(r.floors_reached for r in group) / len(group), 1),
            "avg_ascension": round(sum(r.ascension for r in group) / len(group), 1),
        }
        for name, group in groups.items()
    ]
    df = pd.DataFrame(rows).sort_values("deaths", ascending=False, ignore_index=True)
    return df.head(top)


def death_floors(runs: list[Run], bin_size: int = 5) -> pd.DataFrame:
    """Histogram of the floor runs died on.

    Columns: ``bucket``, ``floor_start``, ``deaths``.
    """
    fatal = _fatal_runs(runs)
    counts: Counter[int] = Counter()
    for run in fatal:
        counts[run.floors_reached // bin_size * bin_size] += 1

    rows = [
        {"bucket": f"{low}-{low + bin_size - 1}", "floor_start": low, "deaths": counts[low]}
        for low in sorted(counts)
    ]
    return pd.DataFrame(rows)


def act_survival(runs: list[Run]) -> pd.DataFrame:
    """How often each act is reached, and how often it kills you.

    ``death_rate`` is normalised by times reached, so a late act is not
    flattered by the fact that few runs get there.

    Columns: ``act``, ``reached``, ``died_here``, ``death_rate``, ``cleared``.
    """
    max_act = max((r.acts_reached for r in runs), default=0)
    rows = []
    for act in range(1, max_act + 1):
        reached = [r for r in runs if r.acts_reached >= act]
        died = [r for r in reached if not r.win and r.killed_by and r.acts_reached == act]
        rows.append(
            {
                "act": act,
                "reached": len(reached),
                "died_here": len(died),
                "death_rate": round(safe_rate(len(died), len(reached)), 1),
                "cleared": len([r for r in runs if r.acts_reached > act or (r.win and r.acts_reached >= act)]),
            }
        )
    return pd.DataFrame(rows)


def hp_at_death(runs: list[Run]) -> pd.DataFrame:
    """HP entering the final few floors of fatal runs.

    Separates runs that were lost suddenly at high HP from runs that had been
    losing ground for a while.

    Columns: ``seed``, ``character``, ``floors``, ``killed_by``,
    ``hp_pct_5_floors_before``, ``hp_pct_final``, ``ascension``.
    """
    rows = []
    for run in _fatal_runs(runs):
        if not run.floors:
            continue
        final = run.floors[-1]
        earlier = run.floors[max(0, len(run.floors) - 6)]
        rows.append(
            {
                "seed": run.seed,
                "character": run.character_name,
                "floors": run.floors_reached,
                "killed_by": run.killed_by,
                "hp_pct_5_floors_before": round(earlier.hp_pct, 1),
                "hp_pct_final": round(final.hp_pct, 1),
                "ascension": run.ascension,
            }
        )
    return pd.DataFrame(rows)


def deadliest_by_character(runs: list[Run], min_deaths: int = 2) -> pd.DataFrame:
    """Which killers disproportionately end which character's runs.

    Columns: ``character``, ``killer``, ``deaths``, ``share_of_char_deaths``.
    """
    fatal = _fatal_runs(runs)
    per_char: Counter[str] = Counter(r.character_name for r in fatal)
    pairs: Counter[tuple[str, str]] = Counter((r.character_name, r.killed_by) for r in fatal)

    rows = [
        {
            "character": char,
            "killer": killer,
            "deaths": count,
            "share_of_char_deaths": round(safe_rate(count, per_char[char]), 1),
        }
        for (char, killer), count in pairs.items()
        if count >= min_deaths
    ]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["character", "deaths"], ascending=[True, False], ignore_index=True)


def win_rate_by_floors_reached(runs: list[Run], bin_size: int = 10) -> pd.DataFrame:
    """Win rate bucketed by how far the run got.

    Mostly a sanity check -- deep runs win more, by construction -- but it
    shows the floor beyond which a run is usually safe.

    Columns: ``bucket``, ``runs``, ``wins``, ``win_rate``, ``ci_low``, ``ci_high``.
    """
    groups: dict[int, list[Run]] = defaultdict(list)
    for run in runs:
        groups[run.floors_reached // bin_size * bin_size].append(run)

    rows = []
    for low in sorted(groups):
        group = groups[low]
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "bucket": f"{low}-{low + bin_size - 1}",
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
            }
        )
    return pd.DataFrame(rows)
