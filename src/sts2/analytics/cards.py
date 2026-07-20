"""Card impact analysis.

Two independent questions, answered from two different sources:

**Does having this card correlate with winning?** Compare the win rate of runs
whose final deck contains the card against runs that do not. The comparison is
only meaningful within a matched pool -- see :func:`card_impact`.

**Do I actually take this card when offered?** Read the real reward-screen
decisions recorded in ``card_choices`` (9,642 of them in the reference save).
This is far better evidence than the lifetime ``times_picked`` counter in
progress.save, because it is tied to specific runs and outcomes.

Nothing here establishes causation. A card that appears in winning decks may be
a cause of winning or merely a marker of runs that were going well anyway, and
the UI says so.
"""

from __future__ import annotations

from collections import defaultdict

import pandas as pd

from ..core.models import Run, clean
from .stats import MIN_SAMPLE, Interval, safe_rate, wilson_interval

# A card needs at least this many appearances before it is ranked.
MIN_APPEARANCES = 5


def card_impact(runs: list[Run], min_appearances: int = MIN_APPEARANCES) -> pd.DataFrame:
    """Win rate of runs containing each card versus a matched baseline.

    The baseline is the trap here. Cards are character-locked, so comparing a
    Necrobinder card against *all* runs mostly measures how good Necrobinder is
    (40.4% in the reference save) rather than anything about the card. Regent
    cards would look strong purely because Regent's 21.1% drags the global
    average down.

    So for each card the baseline pool is restricted to runs of the characters
    that card actually appears with. ``delta`` then compares like with like.

    Columns: ``card``, ``card_id``, ``characters``, ``runs_with``, ``wins_with``,
    ``wr_with``, ``ci_low``, ``ci_high``, ``runs_without``, ``wr_without``,
    ``delta``, ``reliable``.
    """
    if not runs:
        return pd.DataFrame(
            columns=[
                "card", "card_id", "characters", "runs_with", "wins_with", "wr_with",
                "ci_low", "ci_high", "runs_without", "wr_without", "delta", "reliable",
            ]
        )

    # Which runs contain each card, and which characters it shows up on.
    runs_with: dict[str, list[Run]] = defaultdict(list)
    for run in runs:
        for card_id in run.card_ids:
            runs_with[card_id].append(run)

    by_character: dict[str, list[Run]] = defaultdict(list)
    for run in runs:
        by_character[run.character].append(run)

    rows = []
    for card_id, with_runs in runs_with.items():
        n_with = len(with_runs)
        if n_with < min_appearances:
            continue

        characters = {r.character for r in with_runs}
        # Matched baseline: same characters, minus the runs that had the card.
        with_ids = {id(r) for r in with_runs}
        without_runs = [
            r for char in characters for r in by_character[char] if id(r) not in with_ids
        ]

        wins_with = sum(r.win for r in with_runs)
        wins_without = sum(r.win for r in without_runs)
        ci: Interval = wilson_interval(wins_with, n_with)
        wr_without = safe_rate(wins_without, len(without_runs))

        rows.append(
            {
                "card": clean(card_id, "CARD."),
                "card_id": card_id,
                "characters": ", ".join(sorted(clean(c, "CHARACTER.") for c in characters)),
                "runs_with": n_with,
                "wins_with": wins_with,
                "wr_with": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
                "runs_without": len(without_runs),
                "wr_without": round(wr_without, 1),
                "delta": round(ci.rate - wr_without, 1),
                "reliable": n_with >= MIN_SAMPLE and len(without_runs) >= MIN_SAMPLE,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # Rank by the lower confidence bound so a 3-of-4 fluke cannot top the list.
    return df.sort_values("ci_low", ascending=False, ignore_index=True)


def pick_rates(runs: list[Run], min_offers: int = MIN_APPEARANCES) -> pd.DataFrame:
    """How often each offered card was actually taken.

    Built from reward-screen decisions in the run history. Each offered card is
    one observation, so a three-card reward contributes three rows with at most
    one pick.

    Columns: ``card``, ``card_id``, ``offered``, ``picked``, ``pick_rate``,
    ``ci_low``, ``ci_high``.
    """
    offered: dict[str, int] = defaultdict(int)
    picked: dict[str, int] = defaultdict(int)

    for run in runs:
        for floor in run.floors:
            for choice in floor.card_choices:
                if not choice.card_id:
                    continue
                offered[choice.card_id] += 1
                if choice.was_picked:
                    picked[choice.card_id] += 1

    rows = []
    for card_id, n_offered in offered.items():
        if n_offered < min_offers:
            continue
        n_picked = picked[card_id]
        ci = wilson_interval(n_picked, n_offered)
        rows.append(
            {
                "card": clean(card_id, "CARD."),
                "card_id": card_id,
                "offered": n_offered,
                "picked": n_picked,
                "pick_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("pick_rate", ascending=False, ignore_index=True)


def pick_vs_impact(runs: list[Run], min_n: int = MIN_APPEARANCES) -> pd.DataFrame:
    """Join pick rate against win-rate impact to expose judgement errors.

    The interesting quadrants are the disagreements: cards taken often that
    correlate with losing (``overrated``), and cards usually skipped that
    correlate with winning (``underrated``). Those are the actionable rows --
    a card you both take often and win with tells you nothing new.

    Columns: those of :func:`card_impact` plus ``offered``, ``picked``,
    ``pick_rate`` and ``verdict``.
    """
    impact = card_impact(runs, min_n)
    picks = pick_rates(runs, min_n)
    if impact.empty or picks.empty:
        return pd.DataFrame()

    df = impact.merge(
        picks[["card_id", "offered", "picked", "pick_rate"]], on="card_id", how="inner"
    )
    if df.empty:
        return df

    median_pick = df["pick_rate"].median()

    def verdict(row: pd.Series) -> str:
        if not row["reliable"]:
            return "low sample"
        takes_often = row["pick_rate"] >= median_pick
        helps = row["delta"] > 0
        if takes_often and not helps:
            return "overrated"
        if not takes_often and helps:
            return "underrated"
        return "consistent"

    df["verdict"] = df.apply(verdict, axis=1)
    return df.sort_values("delta", ascending=False, ignore_index=True)


def deck_size_vs_winrate(runs: list[Run], bin_size: int = 5) -> pd.DataFrame:
    """Win rate bucketed by final deck size -- the deck-thinning question.

    Columns: ``bucket``, ``runs``, ``wins``, ``win_rate``, ``ci_low``, ``ci_high``.
    """
    buckets: dict[int, list[Run]] = defaultdict(list)
    for run in runs:
        if run.deck_size:
            buckets[run.deck_size // bin_size * bin_size].append(run)

    rows = []
    for low in sorted(buckets):
        group = buckets[low]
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
