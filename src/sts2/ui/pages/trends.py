"""Trends page -- performance over time, by patch, and by ascension."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QWidget

from ... import analytics as A
from .. import theme
from ..widgets import (
    ChartView,
    DataFrameTable,
    InfoBox,
    MetricCard,
    SectionLabel,
    bar_chart,
    line_chart,
)
from .base import Page, empty_state


class TrendsPage(Page):
    title = "Trends"
    subtitle = "How performance has moved over time and across game patches."

    def refresh(self) -> None:
        self.clear_body()
        if not self.runs:
            self.body.addWidget(empty_state("No runs loaded."))
            return

        rolling = A.rolling_win_rate(self.runs, window=20)
        patches = A.by_patch(self.runs)
        months = A.by_month(self.runs)
        asc = A.ascension_progression(self.runs)

        # -- headline ------------------------------------------------------
        last_rate = float(rolling["cumulative_win_rate"].iloc[-1]) if not rolling.empty else 0.0
        recent = self.runs[-20:]
        recent_rate = (sum(r.win for r in recent) / len(recent) * 100) if recent else 0.0

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        for card in (
            MetricCard("Last 20 Runs", f"{recent_rate:.1f}%",
                       value_color=theme.wr_color(recent_rate)),
            MetricCard("Lifetime", f"{last_rate:.1f}%", "cumulative win rate"),
            MetricCard("Patches Played", str(len(patches)), "distinct game builds"),
            MetricCard(
                "Ascension Climb",
                f"{int(asc['max_so_far'].iloc[-1]) if not asc.empty else 0}",
                f"from {int(asc['ascension'].iloc[0]) if not asc.empty else 0}",
            ),
        ):
            row_layout.addWidget(card)
        self.body.addWidget(row)

        # -- rolling win rate ----------------------------------------------
        self.body.addWidget(SectionLabel("Win rate over time"))
        self.body.addWidget(
            InfoBox(
                "Plotted against run number rather than date, so an evening of many runs does "
                "not compress the axis. The rolling line uses a trailing 20-run window."
            )
        )
        if not rolling.empty:
            self.body.addWidget(
                ChartView(
                    line_chart(
                        list(rolling["index"]),
                        {
                            "Rolling (20 runs)": list(rolling["rolling_win_rate"]),
                            "Cumulative": list(rolling["cumulative_win_rate"]),
                        },
                        x_title="Run number",
                        y_title="Win rate %",
                        y_max=105,
                        colors=[theme.GOLD, theme.MUTED],
                    ),
                    height=290,
                )
            )

        # -- ascension over time -------------------------------------------
        self.body.addWidget(SectionLabel("Ascension progression"))
        if not asc.empty:
            self.body.addWidget(
                ChartView(
                    line_chart(
                        list(asc["index"]),
                        {
                            "Attempted": list(asc["ascension"]),
                            "Highest reached": list(asc["max_so_far"]),
                        },
                        x_title="Run number",
                        y_title="Ascension",
                        colors=[theme.BLUE, theme.GOLD],
                    ),
                    height=250,
                )
            )
            self.body.addWidget(
                InfoBox(
                    "A falling win rate alongside a rising ascension level is expected -- the "
                    "difficulty is climbing underneath it. Compare within an ascension band "
                    "before concluding that play has got worse."
                )
            )

        # -- by patch --------------------------------------------------------
        self.body.addWidget(SectionLabel("By game patch"))
        if patches.empty:
            self.body.addWidget(empty_state("No build information recorded."))
        else:
            self.body.addWidget(
                InfoBox(
                    "Balance changes between patches make these figures not strictly "
                    "comparable, and most patches carry few runs -- the 'reliable' column "
                    "marks those meeting the minimum sample. Differences here mix the game "
                    "changing with the player improving; neither can be isolated from this "
                    "data alone."
                )
            )
            self.body.addWidget(
                ChartView(
                    bar_chart(
                        list(patches["build_id"]),
                        list(patches["win_rate"]),
                        title="Win rate by build",
                        y_title="Win rate %",
                        color=theme.GOLD,
                        y_max=105,
                    ),
                    height=260,
                )
            )
            table = DataFrameTable(patches)
            table.setMinimumHeight(230)
            self.body.addWidget(table)

        # -- by month --------------------------------------------------------
        self.body.addWidget(SectionLabel("By month"))
        if months.empty:
            self.body.addWidget(empty_state("No dated runs."))
        else:
            self.body.addWidget(
                ChartView(
                    bar_chart(
                        list(months["month"]),
                        list(months["win_rate"]),
                        title="Win rate by month",
                        y_title="Win rate %",
                        color=theme.GOLD,
                        y_max=105,
                    ),
                    height=250,
                )
            )
            table = DataFrameTable(months)
            table.setMinimumHeight(200)
            self.body.addWidget(table)

        # -- ascension breakdown ---------------------------------------------
        self.body.addWidget(SectionLabel("By ascension level"))
        levels = A.ascension_breakdown(self.runs)
        if not levels.empty:
            self.body.addWidget(
                ChartView(
                    bar_chart(
                        [f"A{int(a)}" for a in levels["ascension"]],
                        list(levels["win_rate"]),
                        title="Win rate by ascension",
                        y_title="Win rate %",
                        color=theme.GOLD,
                        y_max=105,
                    ),
                    height=250,
                )
            )
            table = DataFrameTable(levels)
            table.setMinimumHeight(230)
            self.body.addWidget(table)
