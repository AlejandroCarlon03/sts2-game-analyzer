"""Deaths page -- what ends runs, where, and the routing decisions around it."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from ... import analytics as A
from .. import theme
from ..widgets import ChartView, DataFrameTable, InfoBox, MetricCard, SectionLabel, bar_chart
from .base import Page, empty_state


class DeathsPage(Page):
    title = "Deaths & Routing"
    subtitle = "Where runs end, and the choices that lead there."

    def refresh(self) -> None:
        self.clear_body()
        if not self.runs:
            self.body.addWidget(empty_state("No runs loaded."))
            return

        killers = A.killers(self.runs, top=15)
        acts = A.act_survival(self.runs)
        fatal = [r for r in self.runs if not r.win and r.killed_by]

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        worst = killers.iloc[0] if not killers.empty else None
        deepest = max((r.floors_reached for r in self.runs), default=0)
        for card in (
            MetricCard("Recorded Deaths", str(len(fatal)),
                       f"{len(self.runs) - len(fatal)} wins or clean quits"),
            MetricCard(
                "Nemesis",
                str(worst["killer"]) if worst is not None else "-",
                f"{int(worst['deaths'])} deaths · {worst['share']:.0f}% of all"
                if worst is not None else "",
                value_color=theme.RED,
            ),
            MetricCard("Deepest Run", f"floor {deepest}", f"{max((r.acts_reached for r in self.runs), default=0)} acts"),
            MetricCard(
                "Avg Death Floor",
                f"{sum(r.floors_reached for r in fatal) / len(fatal):.0f}" if fatal else "-",
                "across all fatal runs",
            ),
        ):
            row_layout.addWidget(card)
        self.body.addWidget(row)

        self.body.addWidget(
            InfoBox(
                "Wins and clean quits record no killer, so they are excluded here -- otherwise "
                "the blank sentinel would top the list. Shares are percentages of deaths, "
                "not of all runs."
            )
        )

        tabs = QTabWidget()
        tabs.addTab(self._killers_tab(killers), "KILLERS")
        tabs.addTab(self._where_tab(acts), "WHERE RUNS END")
        tabs.addTab(self._elites_tab(), "ELITES")
        tabs.addTab(self._rest_tab(), "REST SITES")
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

    def _killers_tab(self, killers) -> QWidget:
        if killers.empty:
            return self._wrap(empty_state("No recorded deaths."))
        chart = ChartView(
            bar_chart(
                list(killers["killer"]),
                list(killers["deaths"]),
                title="What ends runs",
                y_title="Deaths",
                color=theme.RED,
            ),
            height=280,
        )
        by_char = A.deadliest_by_character(self.runs, min_deaths=2)
        widgets = [chart, SectionLabel("All killers"), DataFrameTable(killers)]
        if not by_char.empty:
            widgets += [SectionLabel("Per character"), DataFrameTable(by_char)]
        for w in widgets:
            if isinstance(w, DataFrameTable):
                w.setMinimumHeight(250)
        return self._wrap(*widgets)

    def _where_tab(self, acts) -> QWidget:
        floors = A.death_floors(self.runs)
        widgets = []
        if not floors.empty:
            widgets.append(
                ChartView(
                    bar_chart(
                        list(floors["bucket"]),
                        list(floors["deaths"]),
                        title="Death floor distribution",
                        y_title="Deaths",
                        color=theme.RED,
                    ),
                    height=260,
                )
            )
        if not acts.empty:
            widgets.append(
                InfoBox(
                    "Death rate is normalised by how often each act was reached, so a late act "
                    "is not flattered by the fact that few runs get there."
                )
            )
            widgets.append(
                ChartView(
                    bar_chart(
                        [f"Act {int(a)}" for a in acts["act"]],
                        list(acts["death_rate"]),
                        title="Death rate per act reached",
                        y_title="Death rate %",
                        color=theme.RED,
                        y_max=105,
                    ),
                    height=240,
                )
            )
            table = DataFrameTable(acts)
            table.setMinimumHeight(160)
            widgets.append(table)
        return self._wrap(*widgets) if widgets else self._wrap(empty_state("No death data."))

    def _elites_tab(self) -> QWidget:
        df = A.elite_appetite(self.runs)
        if df.empty:
            return self._wrap(empty_state("No elite data."))
        note = InfoBox(
            "Elites carry better rewards at real risk. The upward trend is partly survivorship: "
            "a run that dies on floor 4 never had the chance to fight five elites, so the low "
            "buckets are filled with runs that ended early for other reasons. Treat this as "
            "suggestive rather than as proof that taking more elites causes wins."
        )
        chart = ChartView(
            bar_chart(
                [str(int(e)) for e in df["elites"]],
                list(df["win_rate"]),
                title="Win rate by elites fought",
                y_title="Win rate %",
                color=theme.GOLD,
                y_max=105,
            ),
            height=270,
        )
        table = DataFrameTable(df)
        table.setMinimumHeight(280)
        return self._wrap(note, chart, table)

    def _rest_tab(self) -> QWidget:
        rest = A.rest_site_choices(self.runs)
        rooms = A.room_distribution(self.runs)
        widgets = []
        if not rest.empty:
            widgets += [
                InfoBox(
                    "'Win rate of users' is the win rate of every run that made this choice at "
                    "least once -- not the win rate of the choice itself. Runs that reach many "
                    "rest sites appear in several rows."
                ),
                ChartView(
                    bar_chart(
                        list(rest["choice"]),
                        list(rest["times_chosen"]),
                        title="Rest site choices",
                        y_title="Times chosen",
                        color=theme.GOLD,
                    ),
                    height=250,
                ),
                DataFrameTable(rest),
            ]
        if not rooms.empty:
            widgets += [SectionLabel("Rooms visited"), DataFrameTable(rooms)]
        for w in widgets:
            if isinstance(w, DataFrameTable):
                w.setMinimumHeight(200)
        return self._wrap(*widgets) if widgets else self._wrap(empty_state("No routing data."))
