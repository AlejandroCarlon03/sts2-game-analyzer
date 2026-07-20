"""Overview page -- headline metrics, party size, characters, discovery."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QWidget

from ... import analytics as A
from ...analytics.stats import fmt_time
from .. import theme
from ..widgets import ChartView, DataFrameTable, InfoBox, MetricCard, SectionLabel, bar_chart
from .base import Page, empty_state


class OverviewPage(Page):
    title = "Account Overview"
    subtitle = "Every recorded run, summarised."

    def refresh(self) -> None:
        self.clear_body()
        if not self.runs:
            self.body.addWidget(empty_state("No runs loaded."))
            return

        s = A.summarise(self.runs, self.progress)

        # -- headline metrics ---------------------------------------------
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        for card in (
            MetricCard("Total Runs", f"{s.total_runs:,}", f"{s.abandoned} abandoned"),
            MetricCard(
                "Win Rate",
                f"{s.win_rate:.1f}%",
                f"95% CI {s.ci_low:.0f}-{s.ci_high:.0f}%",
                value_color=theme.wr_color(s.win_rate),
            ),
            MetricCard("Wins", f"{s.wins:,}", f"{s.losses} losses"),
            MetricCard("Playtime", fmt_time(s.total_playtime), f"{s.floors_climbed:,} floors"),
            MetricCard("Best Ascension", str(s.best_ascension), f"{s.unique_cards_seen} cards seen"),
        ):
            row_layout.addWidget(card)
        self.body.addWidget(row)

        self.body.addWidget(
            InfoBox(
                "Win rates carry a 95% Wilson confidence interval. With samples this small a "
                "point estimate on its own is misleading -- the interval shows how much the "
                "number could still move."
            )
        )

        # -- solo vs co-op -------------------------------------------------
        self.body.addWidget(SectionLabel("Solo vs Co-op"))
        party = A.party_size_breakdown(self.runs)
        if party.empty:
            self.body.addWidget(empty_state("No party data."))
        else:
            split = QWidget()
            split_layout = QHBoxLayout(split)
            split_layout.setContentsMargins(0, 0, 0, 0)
            split_layout.setSpacing(10)

            chart = ChartView(
                bar_chart(
                    [f"{int(n)}P" for n in party["player_count"]],
                    list(party["win_rate"]),
                    title="Win rate by party size",
                    y_title="Win rate %",
                    color=theme.GOLD,
                    y_max=105,
                ),
                height=250,
            )
            split_layout.addWidget(chart, 3)

            table = DataFrameTable(A.solo_vs_coop(self.runs))
            table.setMinimumHeight(120)
            table.setMaximumHeight(160)
            split_layout.addWidget(table, 2)
            self.body.addWidget(split)

            if s.solo_runs and s.coop_runs:
                better = "co-op" if s.coop_win_rate > s.solo_win_rate else "solo"
                self.body.addWidget(
                    InfoBox(
                        f"Solo {s.solo_win_rate:.1f}% over {s.solo_runs} runs versus co-op "
                        f"{s.coop_win_rate:.1f}% over {s.coop_runs} runs -- {better} is ahead. "
                        f"Party size is not randomly assigned, so this compares two different "
                        f"sets of sessions rather than isolating the effect of playing together."
                    )
                )

        # -- characters ----------------------------------------------------
        self.body.addWidget(SectionLabel("Characters"))
        chars = A.character_summary(self.runs)
        if chars.empty:
            self.body.addWidget(empty_state("No character data."))
        else:
            self.body.addWidget(
                ChartView(
                    bar_chart(
                        list(chars["character"]),
                        list(chars["win_rate"]),
                        title="Win rate by character",
                        y_title="Win rate %",
                        color=theme.GOLD,
                        y_max=105,
                    ),
                    height=260,
                )
            )
            table = DataFrameTable(
                chars[
                    [
                        "character", "runs", "wins", "losses", "win_rate",
                        "ci_low", "ci_high", "avg_ascension", "max_ascension", "avg_floors",
                    ]
                ]
            )
            table.setMinimumHeight(190)
            self.body.addWidget(table)

        # -- source reconciliation ----------------------------------------
        if self.progress:
            self.body.addWidget(SectionLabel("Data source reconciliation"))
            recon = A.source_reconciliation(self.runs, self.progress)
            run_gap = int(recon["run_delta"].sum())
            win_gap = int(recon["win_delta"].sum())
            self.body.addWidget(
                InfoBox(
                    f"The run history holds {run_gap} more run(s) and {win_gap} more win(s) than "
                    f"progress.save records. The gap is real rather than a parsing error: "
                    f"progress.save omits some abandoned runs and drops characters removed in "
                    f"later patches. Per-run figures use the history; lifetime playtime and "
                    f"floors come from progress.save."
                )
            )
            table = DataFrameTable(recon)
            table.setMinimumHeight(190)
            self.body.addWidget(table)

            self.body.addWidget(SectionLabel("Collection"))
            disc = A.discovery_progress(self.progress)
            self.body.addWidget(
                ChartView(
                    bar_chart(
                        list(disc["category"]),
                        list(disc["discovered"]),
                        title="Content discovered",
                        y_title="Count",
                        color=theme.PURPLE,
                    ),
                    height=230,
                )
            )
