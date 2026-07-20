"""Cards page -- win-rate impact, pick rates, and the gap between them."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from ... import analytics as A
from .. import theme
from ..widgets import ChartView, DataFrameTable, InfoBox, MetricCard, SectionLabel, bar_chart
from .base import Page, empty_state


class CardsPage(Page):
    title = "Card Impact"
    subtitle = "Which cards correlate with winning, and whether you actually take them."

    def build(self) -> None:
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        label = QLabel("Minimum appearances")
        label.setStyleSheet(f"color: {theme.MUTED};")
        layout.addWidget(label)

        self.min_n = QSpinBox()
        self.min_n.setRange(2, 40)
        self.min_n.setValue(5)
        self.min_n.valueChanged.connect(lambda _: self._render())
        layout.addWidget(self.min_n)

        hint = QLabel("Cards seen in fewer runs than this are excluded from the ranking.")
        hint.setStyleSheet(f"color: {theme.FAINT};")
        layout.addWidget(hint)
        layout.addStretch(1)
        self._bar = bar

    def refresh(self) -> None:
        self._render()

    def _render(self) -> None:
        self.clear_body()
        self.body.addWidget(self._bar)

        if not self.runs:
            self.body.addWidget(empty_state("No runs loaded."))
            return

        min_n = self.min_n.value()
        impact = A.card_impact(self.runs, min_n)
        if impact.empty:
            self.body.addWidget(
                empty_state(f"No card appears in at least {min_n} runs. Lower the threshold.")
            )
            return

        combined = A.pick_vs_impact(self.runs, min_n)

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        under = int((combined["verdict"] == "underrated").sum()) if not combined.empty else 0
        over = int((combined["verdict"] == "overrated").sum()) if not combined.empty else 0
        for card in (
            MetricCard("Cards Ranked", str(len(impact)), f"min {min_n} appearances"),
            MetricCard("Underrated", str(under), "skipped often, but win", value_color=theme.GREEN),
            MetricCard("Overrated", str(over), "taken often, but lose", value_color=theme.RED),
            MetricCard(
                "Decisions Analysed",
                f"{int(combined['offered'].sum()):,}" if not combined.empty else "0",
                "reward screens recorded",
            ),
        ):
            row_layout.addWidget(card)
        self.body.addWidget(row)

        self.body.addWidget(
            InfoBox(
                "Each card's win rate is compared against a baseline of runs with the same "
                "characters that did not include it -- cards are character-locked, so comparing "
                "against all runs would mostly measure which character is strongest. "
                "Rankings sort by the lower bound of the 95% Wilson interval, so a card that "
                "won 3 of 4 runs cannot outrank one that won 14 of 19. "
                "This is correlation only: a card in winning decks may be helping, or may "
                "simply be one you tend to be offered in runs that were already going well."
            )
        )

        tabs = QTabWidget()
        tabs.addTab(self._impact_tab(impact), "IMPACT")
        tabs.addTab(self._judgement_tab(combined), "JUDGEMENT")
        tabs.addTab(self._picks_tab(min_n), "PICK RATES")
        tabs.addTab(self._deck_tab(), "DECK SIZE")
        tabs.setMinimumHeight(560)
        self.body.addWidget(tabs)

    def _wrap(self, *widgets) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(9)
        for w in widgets:
            layout.addWidget(w)
        return holder

    def _impact_tab(self, impact) -> QWidget:
        top = impact.head(12)
        chart = ChartView(
            bar_chart(
                list(top["card"]),
                list(top["ci_low"]),
                title="Strongest cards (95% CI lower bound on win rate)",
                y_title="Win rate % (conservative)",
                color=theme.GREEN,
                y_max=105,
            ),
            height=270,
        )
        table = DataFrameTable(
            impact[
                [
                    "card", "characters", "runs_with", "wins_with", "wr_with",
                    "ci_low", "ci_high", "runs_without", "wr_without", "delta", "reliable",
                ]
            ],
        )
        table.setMinimumHeight(400)
        return self._wrap(chart, SectionLabel(f"All {len(impact)} ranked cards"), table)

    def _judgement_tab(self, combined) -> QWidget:
        if combined.empty:
            return self._wrap(empty_state("Not enough reward-screen data at this threshold."))
        note = InfoBox(
            "The useful rows are the disagreements. 'Underrated' means you usually skip the "
            "card yet win more when you have it; 'overrated' means the reverse. Cards you "
            "take often and win with tell you nothing you did not already know."
        )
        under = combined[combined["verdict"] == "underrated"].head(15)
        over = combined[combined["verdict"] == "overrated"].tail(15)
        cols = ["card", "characters", "runs_with", "wr_with", "wr_without",
                "delta", "pick_rate", "offered"]

        u_table = DataFrameTable(under[cols]) if not under.empty else empty_state("None found.")
        o_table = DataFrameTable(over[cols]) if not over.empty else empty_state("None found.")
        for t in (u_table, o_table):
            if isinstance(t, DataFrameTable):
                t.setMinimumHeight(230)
        return self._wrap(
            note,
            SectionLabel("Underrated -- consider taking these more often"),
            u_table,
            SectionLabel("Overrated -- consider taking these less often"),
            o_table,
        )

    def _picks_tab(self, min_n: int) -> QWidget:
        picks = A.pick_rates(self.runs, min_n)
        if picks.empty:
            return self._wrap(empty_state("No reward-screen decisions recorded."))
        note = InfoBox(
            "Built from real reward screens in the run history, not the lifetime counter in "
            "progress.save. Each offered card is one observation, so a three-card reward "
            "contributes three rows."
        )
        table = DataFrameTable(picks)
        table.setMinimumHeight(430)
        return self._wrap(note, table)

    def _deck_tab(self) -> QWidget:
        df = A.deck_size_vs_winrate(self.runs)
        if df.empty:
            return self._wrap(empty_state("No deck data."))
        chart = ChartView(
            bar_chart(
                list(df["bucket"]),
                list(df["win_rate"]),
                title="Win rate by final deck size",
                y_title="Win rate %",
                color=theme.GOLD,
                y_max=105,
            ),
            height=260,
        )
        note = InfoBox(
            "Runs that end early have had less chance to add cards, so small decks are "
            "over-represented among losses. Read this as a description of how runs went, "
            "not as evidence that a bigger deck causes wins."
        )
        return self._wrap(note, chart, DataFrameTable(df))
