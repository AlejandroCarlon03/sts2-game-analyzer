"""On-disk cache of parsed runs.

Run files are immutable once written -- the game never rewrites history -- so
a parsed :class:`~sts2.core.models.Run` stays valid as long as the file's path,
mtime and size are unchanged. Caching on that triple turns a warm start into a
handful of SQLite reads instead of 29 MB of JSON parsing.

:data:`PARSER_VERSION` is part of the key. Bump it whenever the model shape
changes, otherwise a code change would silently serve stale pickles.
"""

from __future__ import annotations

import logging
import os
import pickle
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from .models import Run
from .runs import ProgressCallback, parse_runs

log = logging.getLogger(__name__)

PARSER_VERSION = 1
APP_DIR_NAME = "STS2Analyzer"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    path           TEXT    NOT NULL,
    mtime_ns       INTEGER NOT NULL,
    size           INTEGER NOT NULL,
    parser_version INTEGER NOT NULL,
    payload        BLOB    NOT NULL,
    PRIMARY KEY (path, parser_version)
);
"""


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
    root = Path(base) if base else Path.home() / ".cache"
    return root / APP_DIR_NAME


def default_cache_path() -> Path:
    return cache_dir() / "cache.db"


class RunCache:
    """SQLite-backed cache keyed on file identity.

    Usable as a context manager::

        with RunCache() as cache:
            runs = cache.load_runs(paths, steam_id)
    """

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else default_cache_path()
        self._conn: sqlite3.Connection | None = None

    # -- lifecycle ---------------------------------------------------------

    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.path))
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(_SCHEMA)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> RunCache:
        self.connect()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- main entry point --------------------------------------------------

    def load_runs(
        self,
        paths: Iterable[str | Path],
        steam_id: int,
        progress: ProgressCallback | None = None,
    ) -> list[Run]:
        """Return parsed runs, reading cached entries and parsing only the rest."""
        paths = [Path(p) for p in paths]
        cached, stale = self._read_cached(paths)

        if stale:
            log.info("cache: %d hit, %d to parse", len(cached), len(stale))
            parsed = parse_runs(stale, steam_id, progress=progress)
            self._write(parsed)
            cached.extend(parsed)
        elif progress:
            progress(len(paths), len(paths))

        cached.sort(key=lambda r: r.start_time)
        return cached

    # -- internals ---------------------------------------------------------

    def _read_cached(self, paths: list[Path]) -> tuple[list[Run], list[Path]]:
        """Split paths into already-parsed runs and paths still needing work."""
        conn = self.connect()
        hits: list[Run] = []
        misses: list[Path] = []

        for path in paths:
            try:
                st = path.stat()
            except OSError:
                continue

            row = conn.execute(
                "SELECT mtime_ns, size, payload FROM runs WHERE path = ? AND parser_version = ?",
                (str(path), PARSER_VERSION),
            ).fetchone()

            if row and row[0] == st.st_mtime_ns and row[1] == st.st_size:
                try:
                    hits.append(pickle.loads(row[2]))
                    continue
                except (pickle.UnpicklingError, AttributeError, EOFError) as exc:
                    # A model refactor without a PARSER_VERSION bump lands here.
                    log.warning("cache: discarding unreadable entry for %s: %s", path.name, exc)
            misses.append(path)

        return hits, misses

    def _write(self, runs: Iterable[Run]) -> None:
        conn = self.connect()
        rows = []
        for run in runs:
            try:
                st = Path(run.path).stat()
            except OSError:
                continue
            rows.append(
                (
                    run.path,
                    st.st_mtime_ns,
                    st.st_size,
                    PARSER_VERSION,
                    pickle.dumps(run, protocol=pickle.HIGHEST_PROTOCOL),
                )
            )
        if rows:
            conn.executemany(
                "INSERT OR REPLACE INTO runs "
                "(path, mtime_ns, size, parser_version, payload) VALUES (?, ?, ?, ?, ?)",
                rows,
            )
            conn.commit()

    def clear(self) -> None:
        conn = self.connect()
        conn.execute("DELETE FROM runs")
        conn.commit()
