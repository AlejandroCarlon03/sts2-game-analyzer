"""Background loading of save data.

Parsing 145 run files takes a fraction of a second warm but several seconds on
a cold cache, and a frozen exe adds unpack time on top. Doing that on the GUI
thread would freeze the window, so it runs on a worker and reports progress
through signals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtCore import QObject, QThread, Signal

from ..core import Progress, Run, RunCache, SaveProfile, parse_progress

log = logging.getLogger(__name__)


@dataclass(slots=True)
class LoadResult:
    """Everything the UI needs after a successful load."""

    profile: SaveProfile
    progress: Progress | None
    runs: list[Run]
    warnings: list[str]


class LoadWorker(QObject):
    """Loads one profile. Lives on a QThread; never touches widgets."""

    progressed = Signal(int, int, str)  # done, total, message
    finished = Signal(object)  # LoadResult
    failed = Signal(str)

    def __init__(self, profile: SaveProfile, cache_path: str | None = None) -> None:
        super().__init__()
        self._profile = profile
        self._cache_path = cache_path

    def run(self) -> None:
        warnings: list[str] = []
        try:
            progress_data: Progress | None = None
            if self._profile.has_progress:
                self.progressed.emit(0, 1, "Reading progress.save...")
                try:
                    progress_data = parse_progress(self._profile.progress_path)
                except (OSError, ValueError) as exc:
                    # Lifetime aggregates are optional; run history is the
                    # primary source and can carry the app on its own.
                    warnings.append(f"Could not read progress.save: {exc}")
                    log.warning("progress.save unreadable: %s", exc)
            else:
                warnings.append("No progress.save found; lifetime totals unavailable.")

            paths = self._profile.run_paths
            if not paths:
                warnings.append("No .run files found in this profile's history folder.")

            def on_progress(done: int, total: int) -> None:
                self.progressed.emit(done, total, f"Parsing runs... {done}/{total}")

            with RunCache(self._cache_path) as cache:
                runs = cache.load_runs(paths, self._profile.steam_id, progress=on_progress)

            skipped = len(paths) - len(runs)
            if skipped > 0:
                warnings.append(
                    f"{skipped} run file(s) skipped: unreadable, or co-op sessions "
                    f"this profile did not take part in."
                )

            self.finished.emit(LoadResult(self._profile, progress_data, runs, warnings))
        except Exception as exc:  # noqa: BLE001 - worker boundary; report, never crash the UI
            log.exception("load failed")
            self.failed.emit(str(exc))


class LoadController(QObject):
    """Owns the worker thread and keeps it alive for the load's duration.

    A QThread that goes out of scope while running takes the process with it,
    so both thread and worker are held as attributes here.
    """

    progressed = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: LoadWorker | None = None

    def start(self, profile: SaveProfile, cache_path: str | None = None) -> None:
        self.stop()

        self._thread = QThread()
        self._worker = LoadWorker(profile, cache_path)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.progressed.connect(self.progressed)
        self._worker.finished.connect(self._on_done)
        self._worker.failed.connect(self._on_fail)
        self._thread.start()

    def _cleanup(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(5000)
            self._thread = None
        self._worker = None

    def _on_done(self, result: LoadResult) -> None:
        self._cleanup()
        self.finished.emit(result)

    def _on_fail(self, message: str) -> None:
        self._cleanup()
        self.failed.emit(message)

    def stop(self) -> None:
        self._cleanup()
