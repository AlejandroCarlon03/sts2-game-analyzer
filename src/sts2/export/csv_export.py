"""Export every analytics table to CSV, for spreadsheet or notebook use."""

from __future__ import annotations

import sys
from pathlib import Path

from .. import analytics as A
from ..core import discover, parse_progress, parse_runs, profile_from_saves_dir


def export_all(out_dir: str | Path, saves_dir: str | None = None) -> int:
    """Write one CSV per analytics table. Returns a process exit code."""
    if saves_dir:
        profile = profile_from_saves_dir(Path(saves_dir))
    else:
        profiles = discover()
        if not profiles:
            print("No save data found.", file=sys.stderr)
            return 1
        profile = profiles[0]

    progress = parse_progress(profile.progress_path) if profile.has_progress else None
    runs = parse_runs(profile.run_paths, profile.steam_id)
    if not runs:
        print("No runs parsed; nothing to export.", file=sys.stderr)
        return 1

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    tables = {
        "runs": A.run_timeline(runs),
        "characters": A.character_summary(runs),
        "ascension": A.ascension_breakdown(runs),
        "by_patch": A.by_patch(runs),
        "by_month": A.by_month(runs),
        "rolling_win_rate": A.rolling_win_rate(runs),
        "card_impact": A.card_impact(runs),
        "card_pick_rates": A.pick_rates(runs),
        "card_judgement": A.pick_vs_impact(runs),
        "deck_size": A.deck_size_vs_winrate(runs),
        "killers": A.killers(runs, top=100),
        "death_floors": A.death_floors(runs),
        "act_survival": A.act_survival(runs),
        "elite_appetite": A.elite_appetite(runs),
        "rest_sites": A.rest_site_choices(runs),
        "rooms": A.room_distribution(runs),
        "gold_economy": A.gold_economy(runs),
        "party_size": A.party_size_breakdown(runs),
    }
    if progress:
        tables["source_reconciliation"] = A.source_reconciliation(runs, progress)
        tables["ancient_matchups"] = A.ancient_matchups(progress)

    written = 0
    for name, df in tables.items():
        if df is None or df.empty:
            continue
        df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8")
        written += 1

    print(f"Wrote {written} CSV file(s) to {out.resolve()}")
    return 0
