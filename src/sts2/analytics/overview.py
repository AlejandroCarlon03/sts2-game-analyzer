"""Account-level summary metrics, and reconciliation between the two sources.

``progress.save`` and the run history disagree about how many runs exist. Both
are used, so the discrepancy is measured and reported rather than hidden --
see :func:`source_reconciliation`.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import pandas as pd

from ..core.models import Progress, Run, clean
from .stats import safe_rate, wilson_interval


@dataclass(frozen=True, slots=True)
class Summary:
    """Headline numbers for the overview page."""

    total_runs: int
    wins: int
    losses: int
    abandoned: int
    win_rate: float
    ci_low: float
    ci_high: float
    total_playtime: int
    floors_climbed: int
    solo_runs: int
    coop_runs: int
    solo_win_rate: float
    coop_win_rate: float
    best_ascension: int
    unique_cards_seen: int


def summarise(runs: list[Run], progress: Progress | None = None) -> Summary:
    """Headline account metrics.

    Playtime and floors come from ``progress.save`` when available, since it
    counts activity the run history never recorded.
    """
    total = len(runs)
    wins = sum(r.win for r in runs)
    abandoned = sum(r.was_abandoned for r in runs)
    ci = wilson_interval(wins, total)

    solo = [r for r in runs if not r.is_multiplayer]
    coop = [r for r in runs if r.is_multiplayer]

    return Summary(
        total_runs=total,
        wins=wins,
        losses=total - wins,
        abandoned=abandoned,
        win_rate=ci.rate,
        ci_low=ci.low,
        ci_high=ci.high,
        total_playtime=progress.total_playtime if progress else sum(r.run_time for r in runs),
        floors_climbed=(
            progress.floors_climbed if progress else sum(r.floors_reached for r in runs)
        ),
        solo_runs=len(solo),
        coop_runs=len(coop),
        solo_win_rate=round(safe_rate(sum(r.win for r in solo), len(solo)), 1),
        coop_win_rate=round(safe_rate(sum(r.win for r in coop), len(coop)), 1),
        best_ascension=max((r.ascension for r in runs), default=0),
        unique_cards_seen=len({c for r in runs for c in r.card_ids}),
    )


def solo_vs_coop(runs: list[Run]) -> pd.DataFrame:
    """Win rate split by party size.

    Columns: ``mode``, ``players``, ``runs``, ``wins``, ``win_rate``,
    ``ci_low``, ``ci_high``.
    """
    rows = []
    for label, group in (
        ("Solo", [r for r in runs if not r.is_multiplayer]),
        ("Co-op", [r for r in runs if r.is_multiplayer]),
    ):
        if not group:
            continue
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "mode": label,
                "players": (
                    "1"
                    if label == "Solo"
                    else f"{min(r.player_count for r in group)}-{max(r.player_count for r in group)}"
                ),
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
            }
        )
    return pd.DataFrame(rows)


def party_size_breakdown(runs: list[Run]) -> pd.DataFrame:
    """Win rate by exact party size.

    Columns: ``player_count``, ``runs``, ``wins``, ``win_rate``, ``ci_low``, ``ci_high``.
    """
    rows = []
    for size in sorted({r.player_count for r in runs}):
        group = [r for r in runs if r.player_count == size]
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "player_count": size,
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
            }
        )
    return pd.DataFrame(rows)


def discovery_progress(progress: Progress) -> pd.DataFrame:
    """Collection counts from progress.save.

    Columns: ``category``, ``discovered``.
    """
    return pd.DataFrame(
        [
            {"category": "Cards", "discovered": len(progress.discovered_cards)},
            {"category": "Relics", "discovered": len(progress.discovered_relics)},
            {"category": "Events", "discovered": len(progress.discovered_events)},
            {"category": "Potions", "discovered": len(progress.discovered_potions)},
            {"category": "Acts", "discovered": len(progress.discovered_acts)},
        ]
    )


def source_reconciliation(runs: list[Run], progress: Progress) -> pd.DataFrame:
    """Compare per-character totals from the run history against progress.save.

    These two sources do not agree, and the difference is real rather than a
    parsing bug. In the reference save the run history holds 145 runs while
    progress.save records 136 wins+losses, because progress.save omits some
    abandoned runs and has no entry at all for characters played only once
    before a patch (Ryoshu).

    The run history is treated as authoritative for anything per-run, since it
    is the primary record. progress.save remains the source for lifetime
    playtime and floors, which the history cannot reconstruct.

    Columns: ``character``, ``history_runs``, ``history_wins``,
    ``progress_runs``, ``progress_wins``, ``run_delta``, ``win_delta``.
    """
    hist_runs = Counter(r.character_name for r in runs)
    hist_wins = Counter(r.character_name for r in runs if r.win)
    prog = {c.name: c for c in progress.characters}

    names = sorted(set(hist_runs) | set(prog))
    rows = []
    for name in names:
        p = prog.get(name)
        p_runs = (p.wins + p.losses) if p else 0
        p_wins = p.wins if p else 0
        rows.append(
            {
                "character": name,
                "history_runs": hist_runs.get(name, 0),
                "history_wins": hist_wins.get(name, 0),
                "progress_runs": p_runs,
                "progress_wins": p_wins,
                "run_delta": hist_runs.get(name, 0) - p_runs,
                "win_delta": hist_wins.get(name, 0) - p_wins,
            }
        )
    return pd.DataFrame(rows)


def ancient_matchups(progress: Progress) -> pd.DataFrame:
    """Per-ancient, per-character win rates from progress.save.

    A winning run defeats several ancients, so these totals exceed the number
    of winning runs. That is expected, not double counting.

    Columns: ``ancient``, ``character``, ``wins``, ``losses``, ``fights``, ``win_rate``.
    """
    rows = [
        {
            "ancient": clean(m.subject_id, "EVENT."),
            "character": clean(m.character, "CHARACTER."),
            "wins": m.wins,
            "losses": m.losses,
            "fights": m.fights,
            "win_rate": round(safe_rate(m.wins, m.fights), 1),
        }
        for m in progress.ancients
        if m.fights > 0
    ]
    return pd.DataFrame(rows)
