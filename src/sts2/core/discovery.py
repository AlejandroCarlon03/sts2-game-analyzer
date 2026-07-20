"""Locate Slay the Spire 2 save data on any machine.

The original script hardcoded one absolute path including a Steam ID, so it
only ran on its author's PC. Saves actually live at::

    %APPDATA%/SlayTheSpire2/<platform>/<steam_id>/<profile>/saves/
        progress.save
        history/*.run

A machine can hold several Steam accounts and several profiles per account,
and profiles are frequently empty -- the reference machine has ``profile1``
with 145 runs and ``profile3`` with nothing at all. Empty profiles are
reported but sorted last so the UI can default to one with data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

GAME_DIR = "SlayTheSpire2"
PROGRESS_FILE = "progress.save"
HISTORY_DIR = "history"
RUN_GLOB = "*.run"


@dataclass(frozen=True, slots=True)
class SaveProfile:
    """One discovered ``saves`` directory."""

    saves_dir: Path
    steam_id: int
    platform: str
    profile_name: str

    @property
    def progress_path(self) -> Path:
        return self.saves_dir / PROGRESS_FILE

    @property
    def has_progress(self) -> bool:
        return self.progress_path.is_file() and self.progress_path.stat().st_size > 0

    @property
    def run_paths(self) -> list[Path]:
        """All ``.run`` files, oldest first.

        The game writes a ``.run.backup`` twin beside each file; the glob
        excludes them, since counting both would double every statistic.
        """
        history = self.saves_dir / HISTORY_DIR
        if not history.is_dir():
            return []
        return sorted(history.glob(RUN_GLOB), key=lambda p: p.name)

    @property
    def run_count(self) -> int:
        return len(self.run_paths)

    @property
    def label(self) -> str:
        """Human-readable identifier for a profile picker."""
        return f"{self.platform} / {self.steam_id} / {self.profile_name} ({self.run_count} runs)"

    def __str__(self) -> str:
        return self.label


def default_root() -> Path:
    """The per-user directory the game writes saves into."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / GAME_DIR
    # macOS/Linux (Proton) fallback -- untested, but better than crashing.
    return Path.home() / ".local" / "share" / GAME_DIR


def discover(root: Path | None = None) -> list[SaveProfile]:
    """Find every save profile under ``root``.

    Profiles with runs come first, then profiles with only a ``progress.save``,
    then empty ones; within each group, higher run counts first. The caller can
    therefore take ``discover()[0]`` as a sensible default.
    """
    root = root or default_root()
    if not root.is_dir():
        return []

    found: list[SaveProfile] = []
    for saves_dir in root.glob("*/*/*/saves"):
        if not saves_dir.is_dir():
            continue
        profile_dir = saves_dir.parent
        account_dir = profile_dir.parent
        try:
            steam_id = int(account_dir.name)
        except ValueError:
            steam_id = 0
        found.append(
            SaveProfile(
                saves_dir=saves_dir,
                steam_id=steam_id,
                platform=account_dir.parent.name,
                profile_name=profile_dir.name,
            )
        )

    found.sort(key=lambda p: (-p.run_count, not p.has_progress, str(p.saves_dir)))
    return found


def profile_from_saves_dir(saves_dir: Path) -> SaveProfile:
    """Build a profile from a user-picked ``saves`` folder.

    Used by the folder-picker fallback, where the directory may sit anywhere
    (a copied save, a backup) and the Steam ID has to be recovered from the
    path if the layout happens to match. A Steam ID of 0 still works: runs with
    a single player resolve through the solo sentinel.
    """
    saves_dir = Path(saves_dir)
    profile_dir = saves_dir.parent
    account_dir = profile_dir.parent
    try:
        steam_id = int(account_dir.name)
    except (ValueError, OSError):
        steam_id = 0
    return SaveProfile(
        saves_dir=saves_dir,
        steam_id=steam_id,
        platform=account_dir.parent.name if account_dir.parent != account_dir else "unknown",
        profile_name=profile_dir.name,
    )
