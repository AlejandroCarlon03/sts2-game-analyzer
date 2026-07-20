"""Parse ``.run`` files -- the per-run telemetry history.

The reference save holds 145 files totalling ~29 MB. Parsing is I/O bound, so
files are read on a thread pool and results are cached (see :mod:`.cache`);
a warm start does no JSON work at all.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .models import Run

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int], None]


def parse_run(path: str | Path, steam_id: int) -> Run | None:
    """Parse one ``.run`` file.

    Returns ``None`` when the file is unreadable, malformed, or belongs to a
    co-op session the local player did not take part in. A single bad file
    should never take down a 145-run import, so failures are logged and
    skipped rather than raised.
    """
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        log.warning("skipping unreadable run %s: %s", path.name, exc)
        return None

    try:
        run = Run.from_dict(raw, str(path), steam_id)
    except (KeyError, TypeError, AttributeError) as exc:
        log.warning("skipping malformed run %s: %s", path.name, exc)
        return None

    if run is None:
        log.info("skipping %s: local player %s not among its participants", path.name, steam_id)
    return run


def parse_runs(
    paths: Iterable[str | Path],
    steam_id: int,
    progress: ProgressCallback | None = None,
    max_workers: int = 8,
) -> list[Run]:
    """Parse many ``.run`` files concurrently, sorted oldest first.

    ``progress`` is called with ``(done, total)`` after each file so a UI can
    drive a progress bar. It runs on worker threads, so a Qt caller must route
    it through a signal rather than touching widgets directly.
    """
    paths = list(paths)
    total = len(paths)
    if not total:
        return []

    runs: list[Run] = []
    done = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for run in pool.map(lambda p: parse_run(p, steam_id), paths):
            done += 1
            if run is not None:
                runs.append(run)
            if progress:
                progress(done, total)

    runs.sort(key=lambda r: r.start_time)
    log.info("parsed %d/%d runs for steam id %s", len(runs), total, steam_id)
    return runs
