"""Capture docs/screenshots/*.png from the running desktop app.

Used to keep the README's images current. Run: python tools/make_screenshots.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sts2.ui import theme  # noqa: E402
from sts2.ui.app import MainWindow  # noqa: E402

OUT = ROOT / "docs" / "screenshots"


def pump(ms: int) -> None:
    """Run the event loop for a while so charts finish animating."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def redact_status(window: MainWindow) -> None:
    """Strip the save path from the status bar before capturing.

    The status bar shows the full save directory, which embeds a Steam ID.
    These images go into the repository and the README, so the personal part
    is replaced with a placeholder while the run counts are kept.
    """
    text = window.status_label.text()
    stats = text.split("  ·  ")[0] if "  ·  " in text else text
    window.status_label.setText(
        f"{stats}  ·  %APPDATA%\\SlayTheSpire2\\steam\\<steam-id>\\profile1\\saves"
    )
    # Freeze it: a profile reload would otherwise write the real path back.
    window.status_label.setEnabled(False)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    app.setStyleSheet(theme.STYLESHEET)
    window = MainWindow()
    window.resize(1500, 980)
    window.show()

    pump(5000)  # wait out the background load

    if not window.pages[0].runs:
        print("No save data found -- nothing to screenshot.", file=sys.stderr)
        raise SystemExit(1)

    redact_status(window)

    for i, (name, _) in enumerate(MainWindow.PAGES):
        window.nav_list.setCurrentRow(i)
        pump(1500)
        target = OUT / f"{name.lower()}.png"
        window.grab().save(str(target))
        print(f"  {target.relative_to(ROOT)}")

    # Drill into the longest run for the detail view.
    runs_index = [n for n, _ in MainWindow.PAGES].index("Runs")
    runs_page = window.pages[runs_index]
    window.nav_list.setCurrentRow(runs_index)
    pump(600)

    df = runs_page.table._model.dataframe()
    if not df.empty:
        runs_page._show_detail(df.sort_values("floors", ascending=False).iloc[0])
        pump(1800)
        target = OUT / "run_detail.png"
        window.grab().save(str(target))
        print(f"  {target.relative_to(ROOT)}")

    app.quit()


if __name__ == "__main__":
    main()
