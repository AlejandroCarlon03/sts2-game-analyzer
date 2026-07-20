"""Shared page scaffolding.

Every page is a scrollable column with a title, a subtitle and a content area.
Pages receive data through :meth:`Page.update_data` and are expected to rebuild
their content from scratch -- run counts and filters change often enough that
incremental updates would not pay for their complexity.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from ...core import Progress, Run


class Page(QScrollArea):
    """Base class for the main content pages."""

    title: str = ""
    subtitle: str = ""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.runs: list[Run] = []
        self.progress: Progress | None = None

        container = QWidget()
        self.setWidget(container)

        outer = QVBoxLayout(container)
        outer.setContentsMargins(26, 20, 26, 26)
        outer.setSpacing(9)

        self._title_label = QLabel(self.title)
        self._title_label.setObjectName("PageTitle")
        outer.addWidget(self._title_label)

        self._subtitle_label = QLabel(self.subtitle)
        self._subtitle_label.setObjectName("PageSubtitle")
        self._subtitle_label.setWordWrap(True)
        self._subtitle_label.setVisible(bool(self.subtitle))
        outer.addWidget(self._subtitle_label)

        self.body = QVBoxLayout()
        self.body.setSpacing(11)
        outer.addLayout(self.body)
        outer.addStretch(1)

        self.build()

    # -- lifecycle ---------------------------------------------------------

    def build(self) -> None:
        """Create widgets once. Called from ``__init__``."""

    def update_data(self, runs: list[Run], progress: Progress | None) -> None:
        """Receive new data and refresh. Subclasses override :meth:`refresh`."""
        self.runs = runs
        self.progress = progress
        self.refresh()

    def refresh(self) -> None:
        """Rebuild content from ``self.runs`` and ``self.progress``."""

    # -- helpers -----------------------------------------------------------

    def set_subtitle(self, text: str) -> None:
        self._subtitle_label.setText(text)
        self._subtitle_label.setVisible(bool(text))

    def clear_body(self) -> None:
        """Remove every widget and nested layout from the body."""
        _clear_layout(self.body)


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


def empty_state(message: str) -> QLabel:
    """Placeholder shown when a section has no data to display."""
    label = QLabel(message)
    label.setObjectName("InfoBox")
    label.setWordWrap(True)
    return label


def rate_text(rate: float, low: float, high: float, n: int) -> str:
    """Render a rate with its confidence interval and sample size."""
    return f"{rate:.1f}%  [{low:.0f}-{high:.0f}]  n={n}"

