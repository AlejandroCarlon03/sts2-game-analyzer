"""Per-character performance, derived from the run history.

Run-history figures are used in preference to ``progress.save`` because they
support filtering by ascension, patch and party size, and because the local
player is resolved correctly in co-op runs.
"""

from __future__ import annotations

from collections import defaultdict

import pandas as pd

from ..core.models import Progress, Run, clean
from .stats import safe_rate, wilson_interval


def character_summary(runs: list[Run]) -> pd.DataFrame:
    """Win rate and pace per character.

    Columns: ``character``, ``runs``, ``wins``, ``losses``, ``win_rate``,
    ``ci_low``, ``ci_high``, ``avg_ascension``, ``max_ascension``,
    ``avg_floors``, ``avg_run_time``, ``fastest_win``.
    """
    groups: dict[str, list[Run]] = defaultdict(list)
    for run in runs:
        groups[run.character_name].append(run)

    rows = []
    for name, group in groups.items():
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        win_times = [r.run_time for r in group if r.win and r.run_time > 0]
        rows.append(
            {
                "character": name,
                "runs": len(group),
                "wins": wins,
                "losses": len(group) - wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
                "avg_ascension": round(sum(r.ascension for r in group) / len(group), 1),
                "max_ascension": max(r.ascension for r in group),
                "avg_floors": round(sum(r.floors_reached for r in group) / len(group), 1),
                "avg_run_time": int(sum(r.run_time for r in group) / len(group)),
                "fastest_win": min(win_times) if win_times else -1,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("runs", ascending=False, ignore_index=True)


def ascension_breakdown(runs: list[Run], character: str | None = None) -> pd.DataFrame:
    """Win rate by ascension level, optionally for one character.

    Columns: ``ascension``, ``runs``, ``wins``, ``win_rate``, ``ci_low``, ``ci_high``.
    """
    pool = [r for r in runs if character is None or r.character_name == character]
    rows = []
    for level in sorted({r.ascension for r in pool}):
        group = [r for r in pool if r.ascension == level]
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "ascension": level,
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
            }
        )
    return pd.DataFrame(rows)


def badges(progress: Progress, character: str) -> pd.DataFrame:
    """Badges earned by one character, from progress.save.

    Columns: ``badge``, ``count``, ``rarity``.
    """
    for stat in progress.characters:
        if stat.name == character:
            rows = [
                {
                    "badge": str(b.get("id", "")).replace("_", " ").title(),
                    "count": b.get("count", 0),
                    "rarity": b.get("rarity", ""),
                }
                for b in stat.badges
            ]
            df = pd.DataFrame(rows)
            if df.empty:
                return df
            return df.sort_values("count", ascending=False, ignore_index=True)
    return pd.DataFrame(columns=["badge", "count", "rarity"])


def character_ancients(progress: Progress, character: str) -> pd.DataFrame:
    """One character's record against each ancient.

    Columns: ``ancient``, ``wins``, ``losses``, ``fights``, ``win_rate``.
    """
    rows = [
        {
            "ancient": clean(m.subject_id, "EVENT."),
            "wins": m.wins,
            "losses": m.losses,
            "fights": m.fights,
            "win_rate": round(safe_rate(m.wins, m.fights), 1),
        }
        for m in progress.ancients
        if clean(m.character, "CHARACTER.") == character and m.fights > 0
    ]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("win_rate", ascending=False, ignore_index=True)


def hardest_encounters(
    progress: Progress, character: str | None = None, min_fights: int = 3
) -> pd.DataFrame:
    """Encounters with the worst win rate, gated on a minimum sample.

    The original script hardcoded this to Necrobinder; ``character`` is now a
    parameter and ``None`` covers every character.

    Columns: ``encounter``, ``character``, ``wins``, ``losses``, ``fights``, ``win_rate``.
    """
    rows = []
    for m in progress.encounters:
        name = clean(m.character, "CHARACTER.")
        if character and name != character:
            continue
        if m.fights < min_fights:
            continue
        rows.append(
            {
                "encounter": clean(m.subject_id, "ENCOUNTER."),
                "character": name,
                "wins": m.wins,
                "losses": m.losses,
                "fights": m.fights,
                "win_rate": round(safe_rate(m.wins, m.fights), 1),
            }
        )
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["win_rate", "fights"], ascending=[True, False], ignore_index=True)
