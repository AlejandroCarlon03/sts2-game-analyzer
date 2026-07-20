"""Parsing and caching of Slay the Spire 2 save data.

This layer knows the file formats and nothing else -- no analysis, no UI, no
DataFrames. It must not import PySide6, Streamlit or pandas.
"""

from .cache import RunCache
from .discovery import SaveProfile, discover, profile_from_saves_dir
from .models import (
    CardChoice,
    CardRef,
    CardStat,
    CharacterStat,
    FloorSnapshot,
    MatchupStat,
    Progress,
    RelicRef,
    Run,
    clean,
    resolve_local_player,
)
from .progress import parse_progress
from .runs import parse_run, parse_runs

__all__ = [
    "CardChoice",
    "CardRef",
    "CardStat",
    "CharacterStat",
    "FloorSnapshot",
    "MatchupStat",
    "Progress",
    "RelicRef",
    "Run",
    "RunCache",
    "SaveProfile",
    "clean",
    "discover",
    "parse_progress",
    "parse_run",
    "parse_runs",
    "profile_from_saves_dir",
    "resolve_local_player",
]
