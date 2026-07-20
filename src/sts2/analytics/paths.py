"""Routing and resource decisions: elites, rest sites, shops, HP and gold.

These read the floor-by-floor snapshots, which exist only for the local player
after the ``player_id`` filter in :mod:`sts2.core.models`.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import pandas as pd

from ..core.models import Run, clean
from .stats import safe_rate, wilson_interval


def elite_appetite(runs: list[Run]) -> pd.DataFrame:
    """Win rate against how many elites a run fought.

    Elites carry better rewards at real risk, so this asks whether taking more
    of them pays off. Runs that die early necessarily fight fewer elites, which
    biases the low buckets downward -- the effect is partly survivorship, not
    only strategy.

    Columns: ``elites``, ``runs``, ``wins``, ``win_rate``, ``ci_low``,
    ``ci_high``, ``avg_floors``.
    """
    groups: dict[int, list[Run]] = defaultdict(list)
    for run in runs:
        groups[run.elites_fought].append(run)

    rows = []
    for count in sorted(groups):
        group = groups[count]
        wins = sum(r.win for r in group)
        ci = wilson_interval(wins, len(group))
        rows.append(
            {
                "elites": count,
                "runs": len(group),
                "wins": wins,
                "win_rate": ci.rate,
                "ci_low": ci.low,
                "ci_high": ci.high,
                "avg_floors": round(sum(r.floors_reached for r in group) / len(group), 1),
            }
        )
    return pd.DataFrame(rows)


def rest_site_choices(runs: list[Run]) -> pd.DataFrame:
    """What was chosen at rest sites, and the win rate of runs favouring each.

    Columns: ``choice``, ``times_chosen``, ``share``, ``runs_using``, ``win_rate_of_users``.
    """
    counts: Counter[str] = Counter()
    runs_using: dict[str, set[int]] = defaultdict(set)

    for i, run in enumerate(runs):
        for floor in run.floors:
            for choice in floor.rest_site_choices:
                counts[choice] += 1
                runs_using[choice].add(i)

    total = sum(counts.values())
    rows = []
    for choice, count in counts.items():
        users = [runs[i] for i in runs_using[choice]]
        wins = sum(r.win for r in users)
        rows.append(
            {
                "choice": choice.replace("_", " ").title(),
                "times_chosen": count,
                "share": round(safe_rate(count, total), 1),
                "runs_using": len(users),
                "win_rate_of_users": round(safe_rate(wins, len(users)), 1),
            }
        )
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("times_chosen", ascending=False, ignore_index=True)


def room_distribution(runs: list[Run]) -> pd.DataFrame:
    """How the floors visited break down by room type.

    Columns: ``room_type``, ``visits``, ``share``, ``avg_per_run``.
    """
    counts: Counter[str] = Counter(f.room_type for r in runs for f in r.floors)
    total = sum(counts.values())
    n = len(runs) or 1
    rows = [
        {
            "room_type": room.replace("_", " ").title(),
            "visits": count,
            "share": round(safe_rate(count, total), 1),
            "avg_per_run": round(count / n, 1),
        }
        for room, count in counts.most_common()
    ]
    return pd.DataFrame(rows)


def hp_curve(run: Run) -> pd.DataFrame:
    """Floor-by-floor HP and gold for one run -- the run-detail chart source.

    Columns: ``floor``, ``act``, ``room_type``, ``map_point_type``,
    ``current_hp``, ``max_hp``, ``hp_pct``, ``current_gold``,
    ``damage_taken``, ``hp_healed``, ``gold_spent``, ``is_combat``, ``label``.
    """
    rows = [
        {
            "floor": f.floor,
            "act": f.act_index + 1,
            "room_type": f.room_type,
            "map_point_type": f.map_point_type,
            "current_hp": f.current_hp,
            "max_hp": f.max_hp,
            "hp_pct": round(f.hp_pct, 1),
            "current_gold": f.current_gold,
            "damage_taken": f.damage_taken,
            "hp_healed": f.hp_healed,
            "gold_spent": f.gold_spent,
            "is_combat": f.is_combat,
            "label": clean(f.model_id) or f.room_type.replace("_", " ").title(),
        }
        for f in run.floors
    ]
    return pd.DataFrame(rows)


def deck_growth(run: Run) -> pd.DataFrame:
    """Deck size over the course of one run, from card acquisition floors.

    Reconstructed from each card's ``floor_added_to_deck`` in the final deck.
    Cards removed mid-run are absent from the final deck, so this is the net
    curve of what survived rather than a true running total.

    Columns: ``floor``, ``cards_added``, ``deck_size``.
    """
    added: Counter[int] = Counter(c.floor_added for c in run.deck)
    max_floor = max([run.floors_reached, *added.keys()], default=0)

    rows = []
    size = 0
    for floor in range(0, max_floor + 1):
        size += added.get(floor, 0)
        rows.append({"floor": floor, "cards_added": added.get(floor, 0), "deck_size": size})
    return pd.DataFrame(rows)


def gold_economy(runs: list[Run]) -> pd.DataFrame:
    """Gold earned and spent per run, against the outcome.

    Columns: ``seed``, ``character``, ``win``, ``gold_gained``, ``gold_spent``,
    ``gold_unspent``, ``floors``.
    """
    rows = []
    for run in runs:
        if not run.floors:
            continue
        gained = sum(f.gold_gained for f in run.floors)
        spent = sum(f.gold_spent for f in run.floors)
        rows.append(
            {
                "seed": run.seed,
                "character": run.character_name,
                "win": run.win,
                "gold_gained": gained,
                "gold_spent": spent,
                "gold_unspent": run.floors[-1].current_gold,
                "floors": run.floors_reached,
            }
        )
    return pd.DataFrame(rows)
