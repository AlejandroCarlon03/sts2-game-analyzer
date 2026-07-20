"""Characters page -- per-character detail with a selector."""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QTabWidget, QWidget

from ... import analytics as A
from ...analytics.stats import fmt_time
from .. import theme
from ..widgets import ChartView, DataFrameTable, InfoBox, MetricCard, SectionLabel, bar_chart
from .base import Page, empty_state


class CharactersPage(Page):
    title = "Characters"
    subtitle = "Per-character performance from the run history."

    def build(self) -> None:
        picker_row = QWidget()
        layout = QHBoxLayout(picker_row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        label = QLabel("Character")
        label.setStyleSheet(f"color: {theme.MUTED};")
        layout.addWidget(label)

        self.picker = QComboBox()
        self.picker.setMinimumWidth(200)
        self.picker.currentTextChanged.connect(self._on_change)
        layout.addWidget(self.picker)
        layout.addStretch(1)

        self._picker_row = picker_row

    def refresh(self) -> None:
        names = [c for c in A.character_summary(self.runs)["character"]] if self.runs else []
        current = self.picker.currentText()

        self.picker.blockSignals(True)
        self.picker.clear()
        self.picker.addItems(names)
        if current in names:
            self.picker.setCurrentText(current)
        self.picker.blockSignals(False)

        self._render()

    def _on_change(self, _text: str) -> None:
        self._render()

    def _render(self) -> None:
        self.clear_body()
        self.body.addWidget(self._picker_row)

        name = self.picker.currentText()
        if not name or not self.runs:
            self.body.addWidget(empty_state("No character data loaded."))
            return

        pool = [r for r in self.runs if r.character_name == name]
        if not pool:
            self.body.addWidget(empty_state(f"No runs recorded for {name}."))
            return

        summary = A.character_summary(pool).iloc[0]
        color = theme.character_color(name)

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        for card in (
            MetricCard("Runs", f"{int(summary['runs'])}", f"{int(summary['wins'])}W / "
                                                          f"{int(summary['losses'])}L"),
            MetricCard(
                "Win Rate",
                f"{summary['win_rate']:.1f}%",
                f"95% CI {summary['ci_low']:.0f}-{summary['ci_high']:.0f}%",
                value_color=theme.wr_color(float(summary["win_rate"])),
            ),
            MetricCard("Max Ascension", f"{int(summary['max_ascension'])}",
                       f"avg {summary['avg_ascension']:.1f}"),
            MetricCard("Avg Floors", f"{summary['avg_floors']:.1f}",
                       f"avg {fmt_time(int(summary['avg_run_time']))}"),
            MetricCard("Fastest Win", fmt_time(int(summary["fastest_win"])),
                       value_color=color),
        ):
            row_layout.addWidget(card)
        self.body.addWidget(row)

        tabs = QTabWidget()
        tabs.addTab(self._ascension_tab(pool, name), "ASCENSION")
        tabs.addTab(self._ancients_tab(name), "ANCIENTS")
        tabs.addTab(self._encounters_tab(name), "HARDEST FIGHTS")
        tabs.addTab(self._badges_tab(name), "BADGES")
        tabs.setMinimumHeight(430)
        self.body.addWidget(tabs)

    # -- tabs --------------------------------------------------------------

    def _wrap(self, *widgets) -> QWidget:
        holder = QWidget()
        from PySide6.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(holder)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(9)
        for w in widgets:
            layout.addWidget(w)
        layout.addStretch(1)
        return holder

    def _ascension_tab(self, pool, name: str) -> QWidget:
        df = A.ascension_breakdown(pool, name)
        if df.empty:
            return self._wrap(empty_state("No ascension data."))
        chart = ChartView(
            bar_chart(
                [f"A{int(a)}" for a in df["ascension"]],
                list(df["win_rate"]),
                title=f"{name} win rate by ascension",
                y_title="Win rate %",
                color=theme.GOLD,
                y_max=105,
            ),
            height=250,
        )
        return self._wrap(chart, DataFrameTable(df))

    def _ancients_tab(self, name: str) -> QWidget:
        if not self.progress:
            return self._wrap(empty_state("progress.save not loaded; ancient records unavailable."))
        df = A.character_ancients(self.progress, name)
        if df.empty:
            return self._wrap(empty_state(f"No ancient encounters recorded for {name}."))
        note = InfoBox(
            "A single winning run defeats several ancients, so these totals exceed the number "
            "of winning runs. Source: progress.save lifetime counters."
        )
        chart = ChartView(
            bar_chart(
                list(df["ancient"]),
                list(df["win_rate"]),
                title=f"{name} vs ancients",
                y_title="Win rate %",
                color=theme.GOLD,
                y_max=105,
            ),
            height=250,
        )
        return self._wrap(note, chart, DataFrameTable(df))

    def _encounters_tab(self, name: str) -> QWidget:
        if not self.progress:
            return self._wrap(empty_state("progress.save not loaded; encounter records unavailable."))
        df = A.hardest_encounters(self.progress, name, min_fights=3)
        if df.empty:
            return self._wrap(empty_state(f"No encounters with 3+ fights for {name}."))
        note = InfoBox(
            "Encounters fought at least three times, worst win rate first. The minimum keeps "
            "a single unlucky fight off the top of the list."
        )
        table = DataFrameTable(df.head(30))
        table.setMinimumHeight(320)
        return self._wrap(note, table)

    def _badges_tab(self, name: str) -> QWidget:
        if not self.progress:
            return self._wrap(empty_state("progress.save not loaded; badges unavailable."))
        df = A.badges(self.progress, name)
        if df.empty:
            return self._wrap(empty_state(f"No badges earned with {name} yet."))
        table = DataFrameTable(df)
        table.setMinimumHeight(320)
        return self._wrap(SectionLabel(f"{len(df)} badge types earned"), table)
