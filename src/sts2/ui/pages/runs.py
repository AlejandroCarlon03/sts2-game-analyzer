"""Runs page -- a filterable browser over every run, with a detail view.

Double-clicking a row swaps the table for a floor-by-floor breakdown of that
run. Both views live in one page so the back button can restore the table with
its filters intact.
"""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ... import analytics as A
from ...analytics.stats import fmt_time
from ...core import Run
from .. import theme
from ..widgets import (
    ChartView,
    DataFrameTable,
    InfoBox,
    MetricCard,
    SectionLabel,
    line_chart,
    scatter_overlay,
)
from .base import Page, empty_state

ALL = "All"
HIDDEN_COLUMNS = ("path", "timestamp", "index", "win", "seed")


class RunsPage(Page):
    title = "Run History"
    subtitle = "Every run on record. Double-click a row for the floor-by-floor breakdown."

    def build(self) -> None:
        self._runs_by_seed: dict[str, Run] = {}

        # -- filter bar ----------------------------------------------------
        self.filter_bar = QWidget()
        bar = QHBoxLayout(self.filter_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(8)

        self.character_filter = QComboBox()
        self.result_filter = QComboBox()
        self.mode_filter = QComboBox()
        self.build_filter = QComboBox()
        self.hide_abandoned = QCheckBox("Hide abandoned")

        for label, widget in (
            ("Character", self.character_filter),
            ("Result", self.result_filter),
            ("Mode", self.mode_filter),
            ("Patch", self.build_filter),
        ):
            tag = QLabel(label)
            tag.setStyleSheet(f"color: {theme.MUTED};")
            bar.addWidget(tag)
            widget.setMinimumWidth(120)
            widget.currentTextChanged.connect(self._apply_filters)
            bar.addWidget(widget)

        self.hide_abandoned.stateChanged.connect(self._apply_filters)
        bar.addWidget(self.hide_abandoned)
        bar.addStretch(1)

        self.count_label = QLabel()
        self.count_label.setStyleSheet(f"color: {theme.GOLD};")
        bar.addWidget(self.count_label)

        # -- table ---------------------------------------------------------
        self.table = DataFrameTable(hide_columns=HIDDEN_COLUMNS)
        self.table.setMinimumHeight(760)
        self.table.row_activated.connect(self._show_detail)

        list_view = QWidget()
        list_layout = QVBoxLayout(list_view)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(9)
        list_layout.addWidget(self.filter_bar)
        list_layout.addWidget(self.table)

        self.detail_view = RunDetailView()
        self.detail_view.back_requested.connect(lambda: self.stack.setCurrentIndex(0))

        self.stack = QStackedWidget()
        self.stack.addWidget(list_view)
        self.stack.addWidget(self.detail_view)
        self.body.addWidget(self.stack)

        self._timeline = pd.DataFrame()

    def refresh(self) -> None:
        self.stack.setCurrentIndex(0)
        self._runs_by_seed = {r.seed: r for r in self.runs}
        self._timeline = A.run_timeline(self.runs)

        def fill(combo: QComboBox, values) -> None:
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(ALL)
            combo.addItems([str(v) for v in values])
            if current and combo.findText(current) >= 0:
                combo.setCurrentText(current)
            combo.blockSignals(False)

        if self._timeline.empty:
            self.table.set_dataframe(pd.DataFrame())
            self.count_label.setText("no runs")
            return

        fill(self.character_filter, sorted(self._timeline["character"].unique()))
        fill(self.result_filter, ["Win", "Loss", "Abandoned"])
        fill(self.mode_filter, sorted(self._timeline["mode"].unique()))
        fill(self.build_filter, sorted(self._timeline["build_id"].unique()))
        self._apply_filters()

    def _apply_filters(self) -> None:
        if self._timeline.empty:
            return
        df = self._timeline

        for column, combo in (
            ("character", self.character_filter),
            ("result", self.result_filter),
            ("mode", self.mode_filter),
            ("build_id", self.build_filter),
        ):
            value = combo.currentText()
            if value and value != ALL:
                df = df[df[column] == value]

        if self.hide_abandoned.isChecked():
            df = df[df["result"] != "Abandoned"]

        wins = int(df["win"].sum()) if not df.empty else 0
        total = len(df)
        rate = (wins / total * 100) if total else 0.0
        self.count_label.setText(f"{total} runs  ·  {wins}W  ·  {rate:.1f}%")

        self.table.set_dataframe(
            df[
                [
                    "date", "character", "ascension", "result", "floors", "acts",
                    "deck_size", "run_time", "killed_by", "build_id", "mode", "seed", "win", "path",
                ]
            ]
        )

    def _show_detail(self, row: pd.Series) -> None:
        run = self._runs_by_seed.get(str(row.get("seed", "")))
        if run is not None:
            self.detail_view.show_run(run)
            self.stack.setCurrentIndex(1)


class RunDetailView(QWidget):
    """Floor-by-floor breakdown of one run."""

    back_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)

        header = QHBoxLayout()
        back = QPushButton("< Back to all runs")
        back.clicked.connect(self.back_requested.emit)
        header.addWidget(back)
        header.addStretch(1)
        layout.addLayout(header)

        self.content = QVBoxLayout()
        self.content.setSpacing(11)
        layout.addLayout(self.content)
        layout.addStretch(1)

    def show_run(self, run: Run) -> None:
        from .base import _clear_layout

        _clear_layout(self.content)

        color = theme.character_color(run.character_name)
        result = "Victory" if run.win else ("Abandoned" if run.was_abandoned else "Defeat")
        result_color = theme.GREEN if run.win else (theme.MUTED if run.was_abandoned else theme.RED)

        heading = QLabel(f"{run.character_name}  ·  Ascension {run.ascension}  ·  {run.seed}")
        heading.setObjectName("PageTitle")
        heading.setStyleSheet(f"color: {color};")
        self.content.addWidget(heading)

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        for card in (
            MetricCard("Result", result, run.killed_by or "-", value_color=result_color),
            MetricCard("Floors", str(run.floors_reached), f"{run.acts_reached} acts"),
            MetricCard("Duration", fmt_time(run.run_time), run.build_id),
            MetricCard("Final Deck", str(run.deck_size), f"{len(run.relics)} relics"),
            MetricCard(
                "Party",
                "Solo" if not run.is_multiplayer else f"{run.player_count} players",
                f"{run.elites_fought} elites fought",
            ),
        ):
            row_layout.addWidget(card)
        self.content.addWidget(row)

        curve = A.hp_curve(run)
        if curve.empty:
            self.content.addWidget(
                empty_state(
                    "This run has no floor snapshots -- it was abandoned before the first map "
                    "point, or its telemetry was not recorded."
                )
            )
            return

        # -- HP curve with fight markers -----------------------------------
        self.content.addWidget(SectionLabel("Health through the run"))
        hp_chart = line_chart(
            list(curve["floor"]),
            {"HP": list(curve["current_hp"]), "Max HP": list(curve["max_hp"])},
            x_title="Floor",
            y_title="HP",
            colors=[theme.GREEN, theme.FAINT],
        )
        for room, label, col in (
            ("elite", "Elite", theme.RED),
            ("boss", "Boss", theme.PURPLE),
        ):
            sub = curve[curve["room_type"] == room]
            scatter_overlay(hp_chart, list(sub["floor"]), list(sub["current_hp"]), label, col)
        self.content.addWidget(ChartView(hp_chart, height=280))

        # -- gold ----------------------------------------------------------
        self.content.addWidget(SectionLabel("Gold"))
        gold_chart = line_chart(
            list(curve["floor"]),
            {"Gold": list(curve["current_gold"])},
            x_title="Floor",
            y_title="Gold",
            colors=[theme.GOLD],
        )
        shops = curve[curve["room_type"] == "shop"]
        scatter_overlay(gold_chart, list(shops["floor"]), list(shops["current_gold"]),
                        "Shop", theme.BLUE)
        self.content.addWidget(ChartView(gold_chart, height=240))

        # -- deck growth ---------------------------------------------------
        growth = A.deck_growth(run)
        if not growth.empty:
            self.content.addWidget(SectionLabel("Deck size"))
            self.content.addWidget(
                InfoBox(
                    "Reconstructed from the acquisition floor of each card in the final deck. "
                    "Cards removed mid-run never reach the final deck, so this is the net "
                    "curve of what survived rather than a true running total."
                )
            )
            self.content.addWidget(
                ChartView(
                    line_chart(
                        list(growth["floor"]),
                        {"Cards": list(growth["deck_size"])},
                        x_title="Floor",
                        y_title="Cards",
                        colors=[theme.PURPLE],
                    ),
                    height=220,
                )
            )

        # -- floor log -----------------------------------------------------
        self.content.addWidget(SectionLabel("Floor by floor"))
        table = DataFrameTable(
            curve[
                [
                    "floor", "act", "room_type", "label", "current_hp", "max_hp",
                    "hp_pct", "damage_taken", "hp_healed", "current_gold", "gold_spent",
                ]
            ],
        )
        table.setMinimumHeight(400)
        self.content.addWidget(table)

        # -- final deck ----------------------------------------------------
        self.content.addWidget(SectionLabel("Final deck and relics"))
        deck_df = pd.DataFrame(
            [
                {
                    "card": c.name,
                    "upgrade": ("+" * c.upgrade_level) if c.upgrade_level else "",
                    "floor_added": c.floor_added,
                }
                for c in sorted(run.deck, key=lambda c: (c.floor_added, c.name))
            ]
        )
        relic_df = pd.DataFrame(
            [{"relic": r.name, "floor_added": r.floor_added}
             for r in sorted(run.relics, key=lambda r: r.floor_added)]
        )

        split = QWidget()
        split_layout = QHBoxLayout(split)
        split_layout.setContentsMargins(0, 0, 0, 0)
        split_layout.setSpacing(10)
        for df, minimum in ((deck_df, 3), (relic_df, 2)):
            if df.empty:
                continue
            t = DataFrameTable(df)
            t.setMinimumHeight(330)
            split_layout.addWidget(t, minimum)
        self.content.addWidget(split)
