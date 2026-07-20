"""Reusable widgets: metric cards, DataFrame tables and themed charts.

Chart styling lives here so no page re-specifies axis colours, fonts or
gridlines. Pages describe *what* to plot; this module decides how it looks.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
from PySide6.QtCharts import (
    QBarCategoryAxis,
    QBarSeries,
    QBarSet,
    QChart,
    QChartView,
    QLineSeries,
    QScatterSeries,
    QValueAxis,
)
from PySide6.QtCore import QAbstractTableModel, QMargins, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from . import theme

# --------------------------------------------------------------------------
# Simple display widgets
# --------------------------------------------------------------------------


class MetricCard(QFrame):
    """A large number with a label above and optional caption below."""

    def __init__(
        self,
        label: str,
        value: str = "-",
        caption: str = "",
        value_color: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("MetricCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(3)

        self._label = QLabel(label.upper())
        self._label.setObjectName("MetricLabel")
        self._value = QLabel(value)
        self._value.setObjectName("MetricValue")
        self._caption = QLabel(caption)
        self._caption.setObjectName("MetricCaption")
        self._caption.setVisible(bool(caption))

        for w in (self._label, self._value, self._caption):
            layout.addWidget(w)

        if value_color:
            self.set_value(value, value_color)

    def set_value(self, value: str, color: str | None = None) -> None:
        self._value.setText(value)
        if color:
            self._value.setStyleSheet(f"color: {color};")

    def set_caption(self, caption: str) -> None:
        self._caption.setText(caption)
        self._caption.setVisible(bool(caption))


class SectionLabel(QLabel):
    """Small uppercase heading with a rule beneath."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text.upper(), parent)
        self.setObjectName("SectionLabel")


class InfoBox(QLabel):
    """Callout for caveats and methodology notes."""

    def __init__(self, text: str, warn: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("WarnBox" if warn else "InfoBox")
        self.setWordWrap(True)


def metric_row(cards: Sequence[MetricCard], spacing: int = 10) -> QWidget:
    """Lay metric cards out in an evenly spaced row."""
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for card in cards:
        layout.addWidget(card)
    return holder


# --------------------------------------------------------------------------
# DataFrame table
# --------------------------------------------------------------------------


class DataFrameModel(QAbstractTableModel):
    """Expose a DataFrame to QTableView, with win-rate columns colourised.

    Numeric columns right-align and any column whose name looks like a win rate
    is tinted by :func:`sts2.ui.theme.wr_color`, so a table can be scanned for
    good and bad rows without reading the numbers.
    """

    RATE_COLUMNS = {"win_rate", "wr_with", "wr_without", "pick_rate", "death_rate"}

    def __init__(self, df: pd.DataFrame | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._df = df if df is not None else pd.DataFrame()

    def set_dataframe(self, df: pd.DataFrame) -> None:
        self.beginResetModel()
        self._df = df.reset_index(drop=True)
        self.endResetModel()

    def dataframe(self) -> pd.DataFrame:
        return self._df

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._df)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._df.columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        value = self._df.iat[index.row(), index.column()]
        column = str(self._df.columns[index.column()])

        if role == Qt.ItemDataRole.DisplayRole:
            if value is None or (isinstance(value, float) and pd.isna(value)):
                return ""
            if isinstance(value, bool):
                return "yes" if value else ""
            if isinstance(value, float):
                return f"{value:,.1f}"
            if isinstance(value, pd.Timestamp):
                return value.strftime("%Y-%m-%d %H:%M")
            if isinstance(value, int):
                return f"{value:,}"
            return str(value)

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if pd.api.types.is_numeric_dtype(self._df.dtypes.iloc[index.column()]):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.ForegroundRole:
            if column in self.RATE_COLUMNS and isinstance(value, (int, float)):
                return QColor(theme.wr_color(float(value)))
            if column == "character":
                return QColor(theme.character_color(str(value)))
            if column == "result":
                return QColor(
                    {"Win": theme.GREEN, "Loss": theme.RED}.get(str(value), theme.MUTED)
                )
            if column == "delta" and isinstance(value, (int, float)):
                return QColor(theme.GREEN if value > 0 else theme.RED)
            if column == "verdict":
                return QColor(
                    {
                        "underrated": theme.GREEN,
                        "overrated": theme.RED,
                        "low sample": theme.FAINT,
                    }.get(str(value), theme.MUTED)
                )
        return None

    def headerData(  # noqa: N802
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return str(self._df.columns[section]).replace("_", " ").title()
        return str(section + 1)

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        if self._df.empty or column >= len(self._df.columns):
            return
        self.beginResetModel()
        self._df = self._df.sort_values(
            self._df.columns[column],
            ascending=(order == Qt.SortOrder.AscendingOrder),
            kind="stable",
            ignore_index=True,
        )
        self.endResetModel()


class DataFrameTable(QTableView):
    """Sortable table over a DataFrame, emitting the row on double-click."""

    row_activated = Signal(object)

    def __init__(
        self,
        df: pd.DataFrame | None = None,
        hide_columns: Sequence[str] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._hidden = set(hide_columns)
        self._model = DataFrameModel(df)
        self.setModel(self._model)

        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        # Numeric columns hug their contents; the first (label) column takes the
        # slack. Stretching the last section instead would balloon whichever
        # number happened to land there.
        self.horizontalHeader().setStretchLastSection(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setWordWrap(False)

        self.doubleClicked.connect(self._emit_row)
        if df is not None:
            self.set_dataframe(df)

    def set_dataframe(self, df: pd.DataFrame) -> None:
        self._model.set_dataframe(df)
        columns = list(self._model.dataframe().columns)
        for i, name in enumerate(columns):
            self.setColumnHidden(i, str(name) in self._hidden)
        self.resizeColumnsToContents()

        # Stretch the label column only when the content leaves slack. On a wide
        # table there is none, and stretching would squeeze that column to its
        # minimum instead of widening it.
        header = self.horizontalHeader()
        first_visible = next(
            (i for i, name in enumerate(columns) if str(name) not in self._hidden), None
        )
        if first_visible is None:
            return
        natural = sum(
            self.columnWidth(i) for i in range(len(columns)) if not self.isColumnHidden(i)
        )
        has_slack = natural < self.viewport().width()
        header.setSectionResizeMode(
            first_visible,
            QHeaderView.ResizeMode.Stretch if has_slack else QHeaderView.ResizeMode.Interactive,
        )

    def _emit_row(self, index: QModelIndex) -> None:
        df = self._model.dataframe()
        if 0 <= index.row() < len(df):
            self.row_activated.emit(df.iloc[index.row()])


# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------


def _style_chart(chart: QChart, title: str = "") -> QChart:
    """Apply the dark theme to a chart. Every chart here goes through this."""
    chart.setBackgroundBrush(theme.qcolor(theme.PANEL))
    chart.setBackgroundPen(theme.qcolor(theme.BORDER))
    chart.setPlotAreaBackgroundVisible(False)
    chart.setMargins(QMargins(8, 8, 8, 8))
    chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)

    if title:
        chart.setTitle(title)
        chart.setTitleBrush(theme.qcolor(theme.GOLD))
        chart.setTitleFont(theme.display_font(12))
    chart.legend().setLabelColor(theme.qcolor(theme.MUTED))
    chart.legend().setFont(theme.body_font(9))
    chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)
    return chart


def _style_axis(axis: QValueAxis | QBarCategoryAxis, grid: bool = True) -> None:
    axis.setLabelsColor(theme.qcolor(theme.MUTED))
    axis.setLabelsFont(theme.body_font(9))
    axis.setTitleBrush(theme.qcolor(theme.FAINT))
    axis.setTitleFont(theme.body_font(9))
    axis.setGridLineColor(theme.qcolor(theme.BORDER))
    axis.setGridLineVisible(grid)
    axis.setLinePenColor(theme.qcolor(theme.BORDER))
    if isinstance(axis, QValueAxis):
        axis.setMinorGridLineVisible(False)


class ChartView(QChartView):
    """A themed chart canvas with antialiasing on by default."""

    def __init__(self, chart: QChart | None = None, height: int = 280,
                 parent: QWidget | None = None) -> None:
        super().__init__(chart or _style_chart(QChart()), parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setMinimumHeight(height)
        self.setStyleSheet(f"border: 1px solid {theme.BORDER}; border-radius: 8px;")

    def set_chart(self, chart: QChart) -> None:
        self.setChart(chart)


def bar_chart(
    categories: Sequence[str],
    values: Sequence[float],
    title: str = "",
    y_title: str = "",
    color: str = theme.GOLD,
    y_max: float | None = None,
) -> QChart:
    """Vertical bars in a single colour.

    Qt Charts cannot colour bars individually: a ``QBarSet`` takes one brush
    for all its values. The usual workaround -- one set (or one series) per
    bar, zero-padded so each value lands in its own slot -- is measurably
    broken. Qt tiles the sets of a category side by side, so bar *i* drifts
    away from category *i*; measured against the axis ticks, that strategy puts
    bars up to 56 px off their own labels and shrinks them to a seventh of the
    slot width. A single set lands within 0.3 px and fills the slot.

    Correct geometry is worth more than per-bar fills here, and the tables
    beneath every chart already colour their win-rate columns.
    """
    chart = _style_chart(QChart(), title)

    bar = QBarSet("")
    for value in values:
        bar.append(float(value))
    bar.setColor(theme.qcolor(color))
    bar.setBorderColor(theme.qcolor(color))

    series = QBarSeries()
    series.setBarWidth(0.8)
    series.append(bar)
    chart.addSeries(series)
    chart.legend().setVisible(False)

    axis_x = QBarCategoryAxis()
    axis_x.append([str(c) for c in categories])
    _style_axis(axis_x, grid=False)
    chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
    series.attachAxis(axis_x)

    axis_y = QValueAxis()
    axis_y.setRange(0, y_max if y_max is not None else (max(values, default=1) * 1.15 or 1))
    axis_y.setTitleText(y_title)
    axis_y.setLabelFormat("%.0f")
    _style_axis(axis_y)
    chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
    series.attachAxis(axis_y)
    return chart


def line_chart(
    x: Sequence[float],
    series_map: dict[str, Sequence[float]],
    title: str = "",
    x_title: str = "",
    y_title: str = "",
    y_max: float | None = None,
    colors: Sequence[str] | None = None,
) -> QChart:
    """One or more line series over a shared numeric x axis."""
    chart = _style_chart(QChart(), title)
    palette = list(colors) if colors else theme.SERIES

    y_hi = 0.0
    for i, (name, ys) in enumerate(series_map.items()):
        line = QLineSeries()
        line.setName(name)
        for xv, yv in zip(x, ys):
            line.append(float(xv), float(yv))
            y_hi = max(y_hi, float(yv))
        pen = line.pen()
        pen.setColor(theme.qcolor(palette[i % len(palette)]))
        pen.setWidth(2)
        line.setPen(pen)
        chart.addSeries(line)

    chart.legend().setVisible(len(series_map) > 1)

    axis_x = QValueAxis()
    axis_x.setRange(min(x, default=0), max(x, default=1))
    axis_x.setTitleText(x_title)
    axis_x.setLabelFormat("%.0f")
    _style_axis(axis_x)
    chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)

    axis_y = QValueAxis()
    axis_y.setRange(0, y_max if y_max is not None else (y_hi * 1.15 or 1))
    axis_y.setTitleText(y_title)
    axis_y.setLabelFormat("%.0f")
    _style_axis(axis_y)
    chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)

    for s in chart.series():
        s.attachAxis(axis_x)
        s.attachAxis(axis_y)
    return chart


def scatter_overlay(
    chart: QChart,
    x: Sequence[float],
    y: Sequence[float],
    name: str,
    color: str,
    size: float = 9.0,
) -> QChart:
    """Add marker points to an existing line chart.

    Used on the run-detail HP curve to mark elites and bosses, so a drop in the
    line can be attributed to a specific fight.
    """
    if not x:
        return chart
    pts = QScatterSeries()
    pts.setName(name)
    pts.setMarkerSize(size)
    pts.setColor(theme.qcolor(color))
    pts.setBorderColor(theme.qcolor(color))
    for xv, yv in zip(x, y):
        pts.append(float(xv), float(yv))

    chart.addSeries(pts)
    chart.legend().setVisible(True)
    axes_x = chart.axes(Qt.Orientation.Horizontal)
    axes_y = chart.axes(Qt.Orientation.Vertical)
    if axes_x:
        pts.attachAxis(axes_x[0])
    if axes_y:
        pts.attachAxis(axes_y[0])
    return chart
