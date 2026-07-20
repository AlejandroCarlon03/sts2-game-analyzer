"""Parse ``progress.save`` -- the lifetime aggregate file."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .models import (
    SUPPORTED_PROGRESS_SCHEMAS,
    CardStat,
    CharacterStat,
    MatchupStat,
    Progress,
)

log = logging.getLogger(__name__)

# The game offers this pseudo-character in menus; it has no real statistics.
RANDOM_CHARACTER = "CHARACTER.RANDOM_CHARACTER"


def _matchups(entries: list[dict[str, Any]], id_key: str, list_key: str) -> tuple[MatchupStat, ...]:
    """Flatten the ``{<id>, [{character, wins, losses}]}`` shape.

    ``ancient_stats`` nests its per-character rows under ``character_stats``
    while ``encounter_stats`` and ``enemy_stats`` use ``fight_stats``; the row
    shape is otherwise identical, so both key names route through here.
    """
    out: list[MatchupStat] = []
    for entry in entries or ():
        subject = entry.get(id_key, "")
        for row in entry.get(list_key, ()) or ():
            out.append(
                MatchupStat(
                    subject_id=subject,
                    character=row.get("character", ""),
                    wins=row.get("wins", 0) or 0,
                    losses=row.get("losses", 0) or 0,
                )
            )
    return tuple(out)


def parse_progress(path: str | Path) -> Progress:
    """Load and parse ``progress.save``.

    Raises ``FileNotFoundError`` if absent and ``json.JSONDecodeError`` if the
    file is truncated -- both are worth surfacing rather than papering over,
    since the whole overview depends on this file.
    """
    path = Path(path)
    with path.open(encoding="utf-8") as fh:
        raw = json.load(fh)

    version = raw.get("schema_version", 0)
    if version not in SUPPORTED_PROGRESS_SCHEMAS:
        log.warning(
            "progress.save schema_version %s is untested (known: %s); "
            "parsing anyway, missing fields will read as zero",
            version,
            sorted(SUPPORTED_PROGRESS_SCHEMAS),
        )

    characters = tuple(
        CharacterStat.from_dict(c)
        for c in raw.get("character_stats", ()) or ()
        if c.get("id") != RANDOM_CHARACTER
    )

    return Progress(
        unique_id=raw.get("unique_id", ""),
        total_playtime=raw.get("total_playtime", 0) or 0,
        floors_climbed=raw.get("floors_climbed", 0) or 0,
        total_unlocks=raw.get("total_unlocks", 0) or 0,
        wongo_points=raw.get("wongo_points", 0) or 0,
        architect_damage=raw.get("architect_damage", 0) or 0,
        test_subject_kills=raw.get("test_subject_kills", 0) or 0,
        schema_version=version,
        characters=characters,
        cards=tuple(CardStat.from_dict(c) for c in raw.get("card_stats", ()) or ()),
        ancients=_matchups(raw.get("ancient_stats", []), "ancient_id", "character_stats"),
        encounters=_matchups(raw.get("encounter_stats", []), "encounter_id", "fight_stats"),
        enemies=_matchups(raw.get("enemy_stats", []), "enemy_id", "fight_stats"),
        discovered_cards=tuple(raw.get("discovered_cards", ()) or ()),
        discovered_relics=tuple(raw.get("discovered_relics", ()) or ()),
        discovered_events=tuple(raw.get("discovered_events", ()) or ()),
        discovered_potions=tuple(raw.get("discovered_potions", ()) or ()),
        discovered_acts=tuple(raw.get("discovered_acts", ()) or ()),
    )
