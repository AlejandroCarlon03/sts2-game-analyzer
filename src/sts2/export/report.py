"""Console report -- the original script's output, rebuilt on the analytics layer.

Kept so the tool still works headless (over SSH, in a terminal, piped to a
file). Unlike the original, this module only formats; every number comes from
:mod:`sts2.analytics`.
"""

from __future__ import annotations

import pandas as pd

from .. import analytics as A
from ..analytics.stats import fmt_time
from ..core import Progress, Run, SaveProfile

WIDTH = 78


def header(title: str) -> None:
    print(f"\n{'=' * WIDTH}\n  {title.upper()}\n{'=' * WIDTH}")


def subheader(title: str) -> None:
    print(f"\n  {title}\n  {'-' * (WIDTH - 4)}")


def table(df: pd.DataFrame, limit: int | None = None) -> None:
    if df.empty:
        print("    (no data)")
        return
    view = df.head(limit) if limit else df
    text = view.to_string(index=False, max_colwidth=28)
    print("\n".join("    " + line for line in text.splitlines()))


def bar(pct: float, width: int = 24) -> str:
    filled = int(round(pct / 100 * width))
    return "█" * filled + "░" * (width - filled)


def print_report(
    runs: list[Run], progress: Progress | None, profile: SaveProfile | None = None
) -> None:
    """Print the full text report."""
    if profile:
        header("Source")
        print(f"    {profile.saves_dir}")
        print(f"    steam id {profile.steam_id} · {len(runs)} runs parsed")

    if not runs:
        print("\n    No runs to report.")
        return

    s = A.summarise(runs, progress)

    header("Overview")
    print(f"    Runs           {s.total_runs:,}  ({s.abandoned} abandoned)")
    print(f"    Record         {s.wins}W / {s.losses}L")
    print(f"    Win rate       {s.win_rate:.1f}%  [95% CI {s.ci_low:.1f}-{s.ci_high:.1f}]  "
          f"{bar(s.win_rate)}")
    print(f"    Playtime       {fmt_time(s.total_playtime)}")
    print(f"    Floors climbed {s.floors_climbed:,}")
    print(f"    Best ascension {s.best_ascension}")
    print(f"    Solo           {s.solo_runs} runs @ {s.solo_win_rate:.1f}%")
    print(f"    Co-op          {s.coop_runs} runs @ {s.coop_win_rate:.1f}%")

    header("Characters")
    table(A.character_summary(runs))

    header("Trends")
    subheader("By patch")
    table(A.by_patch(runs))
    subheader("By month")
    table(A.by_month(runs))
    subheader("By ascension")
    table(A.ascension_breakdown(runs))

    header("Deaths")
    subheader("Top killers")
    table(A.killers(runs, top=12))
    subheader("Act survival")
    table(A.act_survival(runs))

    header("Routing")
    subheader("Elites fought vs win rate")
    table(A.elite_appetite(runs))
    subheader("Rest site choices")
    table(A.rest_site_choices(runs))

    header("Cards")
    impact = A.card_impact(runs)
    subheader("Strongest -- ranked by 95% CI lower bound, matched baseline")
    table(
        impact[["card", "characters", "runs_with", "wr_with", "ci_low", "wr_without", "delta"]],
        limit=15,
    )
    subheader("Weakest")
    if not impact.empty:
        table(
            impact[["card", "characters", "runs_with", "wr_with", "ci_low", "wr_without", "delta"]]
            .tail(10),
        )

    combined = A.pick_vs_impact(runs)
    if not combined.empty:
        subheader("Underrated -- usually skipped, but correlate with winning")
        table(
            combined[combined["verdict"] == "underrated"][
                ["card", "runs_with", "wr_with", "wr_without", "delta", "pick_rate"]
            ],
            limit=10,
        )
        subheader("Overrated -- usually taken, but correlate with losing")
        table(
            combined[combined["verdict"] == "overrated"][
                ["card", "runs_with", "wr_with", "wr_without", "delta", "pick_rate"]
            ].tail(10),
        )

    if progress:
        header("Source reconciliation")
        print("    The run history and progress.save disagree; both are reported as-is.")
        table(A.source_reconciliation(runs, progress))

    print(f"\n{'=' * WIDTH}\n")
