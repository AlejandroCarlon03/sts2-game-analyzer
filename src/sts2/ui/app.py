"""Main window: navigation, profile selection and data loading."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import SaveProfile, discover, profile_from_saves_dir
from . import theme
from .loader import LoadController, LoadResult
from .pages import CardsPage, CharactersPage, DeathsPage, OverviewPage, RunsPage, TrendsPage

log = logging.getLogger(__name__)

ORG = "STS2Analyzer"
APP = "STS2Analyzer"
SETTINGS_SAVES_DIR = "saves_dir"


def asset_path(name: str) -> Path:
    """Resolve a bundled asset, whether running from source or frozen.

    PyInstaller unpacks bundled data to ``sys._MEIPASS`` at runtime, so a path
    relative to ``__file__`` is wrong inside a one-file exe.
    """
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "assets" / name
    return Path(__file__).resolve().parents[3] / "assets" / name


class MainWindow(QMainWindow):
    PAGES = (
        ("Overview", OverviewPage),
        ("Characters", CharactersPage),
        ("Runs", RunsPage),
        ("Cards", CardsPage),
        ("Trends", TrendsPage),
        ("Deaths", DeathsPage),
    )

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("STS2 Analyzer")
        self.resize(1420, 940)
        self.setMinimumSize(1100, 700)

        icon = asset_path("icon.ico")
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))

        self.settings = QSettings(ORG, APP)
        self.profiles: list[SaveProfile] = []
        self.loader = LoadController(self)
        self.loader.progressed.connect(self._on_progress)
        self.loader.finished.connect(self._on_loaded)
        self.loader.failed.connect(self._on_failed)

        self._build_ui()
        self._discover_and_load()

    # -- construction ------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_nav())

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.pages = []
        for name, page_class in self.PAGES:
            page = page_class()
            self.pages.append(page)
            self.stack.addWidget(page)
            self.nav_list.addItem(QListWidgetItem(name.upper()))
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self.stack.setCurrentIndex)

        right_layout.addWidget(self.stack, 1)
        right_layout.addWidget(self._build_status())
        layout.addWidget(right, 1)

        reload_action = QAction("Reload", self)
        reload_action.setShortcut("F5")
        reload_action.triggered.connect(self._reload)
        self.addAction(reload_action)

    def _build_nav(self) -> QWidget:
        pane = QWidget()
        pane.setObjectName("NavPane")
        pane.setFixedWidth(212)

        layout = QVBoxLayout(pane)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        title = QLabel("STS2")
        title.setObjectName("NavTitle")
        layout.addWidget(title)

        subtitle = QLabel("RUN ANALYZER")
        subtitle.setObjectName("NavSubtitle")
        layout.addWidget(subtitle)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("NavList")
        layout.addWidget(self.nav_list, 1)

        picker_label = QLabel("PROFILE")
        picker_label.setObjectName("NavFooter")
        layout.addWidget(picker_label)

        self.profile_picker = QComboBox()
        self.profile_picker.setMinimumWidth(180)
        self.profile_picker.currentIndexChanged.connect(self._on_profile_changed)
        holder = QWidget()
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(10, 0, 10, 8)
        holder_layout.setSpacing(6)
        holder_layout.addWidget(self.profile_picker)

        browse = QPushButton("Choose folder...")
        browse.clicked.connect(self._browse)
        holder_layout.addWidget(browse)
        layout.addWidget(holder)

        footer = QLabel("SLAY THE SPIRE 2")
        footer.setObjectName("NavFooter")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(footer)
        return pane

    def _build_status(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(30)
        bar.setStyleSheet(f"background: #111118; border-top: 1px solid {theme.BORDER};")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 0, 14, 0)
        layout.setSpacing(10)

        self.status_label = QLabel("Starting...")
        self.status_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 11px;")
        layout.addWidget(self.status_label)
        layout.addStretch(1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(190)
        self.progress_bar.setFixedHeight(15)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        return bar

    # -- loading -----------------------------------------------------------

    def _discover_and_load(self) -> None:
        self.profiles = discover()

        saved = self.settings.value(SETTINGS_SAVES_DIR, "", type=str)
        if saved and Path(saved).is_dir():
            known = {str(p.saves_dir) for p in self.profiles}
            if saved not in known:
                self.profiles.insert(0, profile_from_saves_dir(Path(saved)))

        self.profile_picker.blockSignals(True)
        self.profile_picker.clear()
        for profile in self.profiles:
            self.profile_picker.addItem(
                f"{profile.profile_name} ({profile.run_count} runs)", str(profile.saves_dir)
            )
        self.profile_picker.blockSignals(False)

        if not self.profiles:
            self.status_label.setText("No save data found -- use 'Choose folder...' to locate it.")
            QMessageBox.information(
                self,
                "No save data found",
                "No Slay the Spire 2 save data was found in the usual location.\n\n"
                "Expected under:\n"
                "  %APPDATA%\\SlayTheSpire2\\steam\\<id>\\<profile>\\saves\\\n\n"
                "Use 'Choose folder...' to point the app at a 'saves' directory.",
            )
            return

        self._load(self.profiles[0])

    def _load(self, profile: SaveProfile) -> None:
        self.status_label.setText(f"Loading {profile.saves_dir}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.loader.start(profile)

    def _on_progress(self, done: int, total: int, message: str) -> None:
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(done)
        self.status_label.setText(message)

    def _on_loaded(self, result: LoadResult) -> None:
        self.progress_bar.setVisible(False)

        for page in self.pages:
            page.update_data(result.runs, result.progress)

        wins = sum(r.win for r in result.runs)
        rate = (wins / len(result.runs) * 100) if result.runs else 0.0
        summary = (
            f"{len(result.runs)} runs · {wins} wins · {rate:.1f}%"
            f"  ·  {result.profile.saves_dir}"
        )
        if result.warnings:
            summary += f"   ({len(result.warnings)} warning(s))"
            log.warning("load warnings: %s", "; ".join(result.warnings))
        self.status_label.setText(summary)

        self.settings.setValue(SETTINGS_SAVES_DIR, str(result.profile.saves_dir))

    def _on_failed(self, message: str) -> None:
        self.progress_bar.setVisible(False)
        self.status_label.setText(f"Load failed: {message}")
        QMessageBox.critical(self, "Could not load save data", message)

    # -- actions -----------------------------------------------------------

    def _on_profile_changed(self, index: int) -> None:
        if 0 <= index < len(self.profiles):
            self._load(self.profiles[index])

    def _reload(self) -> None:
        index = self.profile_picker.currentIndex()
        if 0 <= index < len(self.profiles):
            self._load(self.profiles[index])

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select the Slay the Spire 2 'saves' folder",
            str(Path.home()),
        )
        if not chosen:
            return

        profile = profile_from_saves_dir(Path(chosen))
        if not profile.has_progress and not profile.run_paths:
            QMessageBox.warning(
                self,
                "Nothing to read",
                f"No progress.save and no .run files were found in:\n{chosen}\n\n"
                "Pick the 'saves' folder itself -- it should contain progress.save "
                "and a 'history' subfolder.",
            )
            return

        self.profiles.insert(0, profile)
        self.profile_picker.blockSignals(True)
        self.profile_picker.insertItem(
            0, f"{profile.profile_name} ({profile.run_count} runs)", str(profile.saves_dir)
        )
        self.profile_picker.setCurrentIndex(0)
        self.profile_picker.blockSignals(False)
        self._load(profile)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.loader.stop()
        super().closeEvent(event)


def run_app(argv: list[str] | None = None) -> int:
    """Create the QApplication and show the main window."""
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr
    )

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP)
    app.setOrganizationName(ORG)
    app.setStyleSheet(theme.STYLESHEET)

    icon = asset_path("icon.ico")
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))

    window = MainWindow()
    window.show()
    return app.exec()
