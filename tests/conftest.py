"""Test fixtures.

Tests run against synthetic runs built in-process rather than the author's real
save files. Real saves contain Steam IDs and cannot be committed, and a test
suite that only passes on one machine is not a test suite.

The synthetic data deliberately reproduces the awkward parts of the real
format: co-op runs where the local player is not first in ``players``, the
singleplayer sentinel ID, both schema versions, and ``player_stats`` belonging
to other players that must be filtered out.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

LOCAL_STEAM_ID = 76561198000000001
FRIEND_A = 76561198000000002
FRIEND_B = 76561198000000003
SOLO_SENTINEL = 1


def make_floor(floor: int, player_ids: list[int], hp: int, gold: int, room: str = "monster"):
    """One map point with a player_stats entry for every participant."""
    return {
        "map_point_type": room,
        "rooms": [{"room_type": room, "model_id": f"MONSTER.TEST_{floor}", "turns_taken": 3}],
        "player_stats": [
            {
                "player_id": pid,
                # Only the local player's numbers should ever surface; the
                # decoys carry obviously wrong values so a filtering bug shows.
                "current_hp": hp if pid == player_ids[0] else 999,
                "max_hp": 80 if pid == player_ids[0] else 999,
                "damage_taken": 5,
                "hp_healed": 0,
                "max_hp_gained": 0,
                "max_hp_lost": 0,
                "current_gold": gold if pid == player_ids[0] else 99999,
                "gold_gained": 10,
                "gold_lost": 0,
                "gold_spent": 0,
                "gold_stolen": 0,
                "card_choices": [
                    {"card": {"id": "CARD.OFFERED_A"}, "was_picked": True},
                    {"card": {"id": "CARD.OFFERED_B"}, "was_picked": False},
                ],
            }
            for pid in player_ids
        ],
    }


def make_run(
    seed: str,
    character: str,
    win: bool,
    *,
    start_time: int = 1_700_000_000,
    ascension: int = 0,
    build_id: str = "v1.0.0",
    schema_version: int = 9,
    deck: list[str] | None = None,
    floors: int = 6,
    other_players: list[tuple[int, str]] | None = None,
    local_first: bool = True,
    was_abandoned: bool = False,
    killed_by: str = "",
    solo_sentinel: bool = False,
) -> dict:
    """Build one .run payload.

    ``local_first=False`` puts the local player later in ``players``, which is
    the case that breaks any code reaching for ``players[0]``.
    """
    local_id = SOLO_SENTINEL if solo_sentinel else LOCAL_STEAM_ID
    local = {
        "id": local_id,
        "character": character,
        "max_potion_slot_count": 3,
        "potions": [],
        "deck": [
            {"id": card, "floor_added_to_deck": i + 1}
            for i, card in enumerate(deck or ["CARD.STRIKE", "CARD.DEFEND"])
        ],
        "relics": [{"id": "RELIC.TEST", "floor_added_to_deck": 1}],
    }
    if schema_version >= 9:
        local["badges"] = []

    others = [
        {"id": pid, "character": char, "deck": [], "relics": []}
        for pid, char in (other_players or [])
    ]
    players = [local, *others] if local_first else [*others, local]
    ids = [local_id] + [p["id"] for p in others]

    return {
        "seed": seed,
        "start_time": start_time,
        "run_time": 1800,
        "win": win,
        "was_abandoned": was_abandoned,
        "ascension": ascension,
        "game_mode": "standard",
        "build_id": build_id,
        "platform_type": "steam",
        "killed_by_encounter": killed_by or "NONE.NONE",
        "killed_by_event": "NONE.NONE",
        "acts": ["ACT.ONE"],
        "modifiers": [],
        "schema_version": schema_version,
        "players": players,
        "map_point_history": [
            [
                make_floor(
                    i + 1,
                    ids,
                    hp=80 - i * 5,
                    gold=100 + i * 20,
                    room="elite" if i == 2 else ("boss" if i == floors - 1 else "monster"),
                )
                for i in range(floors)
            ]
        ],
    }


@pytest.fixture
def saves_dir(tmp_path: Path) -> Path:
    """A synthetic ``saves`` directory laid out exactly like the game's.

    Contains 10 runs: 4 wins, 6 losses, one abandoned, a mix of solo and co-op,
    two schema versions and two build IDs.
    """
    root = tmp_path / "SlayTheSpire2" / "steam" / str(LOCAL_STEAM_ID) / "profile1" / "saves"
    history = root / "history"
    history.mkdir(parents=True)

    runs = [
        # Solo runs, using the sentinel player id the game writes for them.
        make_run("SOLO1", "CHARACTER.IRONCLAD", True, solo_sentinel=True,
                 deck=["CARD.GOOD", "CARD.STRIKE"], start_time=1_700_000_100),
        make_run("SOLO2", "CHARACTER.IRONCLAD", False, solo_sentinel=True,
                 deck=["CARD.BAD", "CARD.STRIKE"], killed_by="ENCOUNTER.NEMESIS",
                 start_time=1_700_000_200),
        make_run("SOLO3", "CHARACTER.IRONCLAD", True, solo_sentinel=True,
                 deck=["CARD.GOOD", "CARD.STRIKE"], start_time=1_700_000_300),
        make_run("SOLO4", "CHARACTER.SILENT", False, solo_sentinel=True,
                 deck=["CARD.BAD"], killed_by="ENCOUNTER.NEMESIS", start_time=1_700_000_400),
        # Co-op runs where the local player is NOT players[0].
        make_run("COOP1", "CHARACTER.SILENT", True, local_first=False,
                 other_players=[(FRIEND_A, "CHARACTER.IRONCLAD")],
                 deck=["CARD.GOOD"], start_time=1_700_000_500),
        make_run("COOP2", "CHARACTER.SILENT", False, local_first=False,
                 other_players=[(FRIEND_A, "CHARACTER.IRONCLAD"), (FRIEND_B, "CHARACTER.DEFECT")],
                 deck=["CARD.BAD"], killed_by="ENCOUNTER.OTHER", start_time=1_700_000_600),
        make_run("COOP3", "CHARACTER.DEFECT", True, local_first=False,
                 other_players=[(FRIEND_A, "CHARACTER.IRONCLAD")],
                 deck=["CARD.GOOD"], build_id="v1.1.0", start_time=1_700_000_700),
        make_run("COOP4", "CHARACTER.DEFECT", False, local_first=True,
                 other_players=[(FRIEND_B, "CHARACTER.SILENT")],
                 deck=["CARD.BAD"], build_id="v1.1.0", killed_by="ENCOUNTER.NEMESIS",
                 start_time=1_700_000_800),
        # Older schema, and an abandoned run.
        make_run("OLD1", "CHARACTER.IRONCLAD", False, schema_version=8,
                 solo_sentinel=True, deck=["CARD.BAD"], killed_by="ENCOUNTER.OTHER",
                 start_time=1_700_000_900),
        make_run("QUIT1", "CHARACTER.SILENT", False, solo_sentinel=True,
                 was_abandoned=True, deck=["CARD.STRIKE"], start_time=1_700_001_000),
    ]

    for run in runs:
        path = history / f"{run['start_time']}.run"
        path.write_text(json.dumps(run), encoding="utf-8")
        # The game writes a .backup twin beside each file; it must be ignored,
        # or every statistic doubles.
        (history / f"{run['start_time']}.run.backup").write_text(
            json.dumps(run), encoding="utf-8"
        )

    (root / "progress.save").write_text(
        json.dumps(
            {
                "schema_version": 21,
                "unique_id": "TEST123",
                "total_playtime": 36000,
                "floors_climbed": 500,
                "total_unlocks": 5,
                "wongo_points": 42,
                "architect_damage": 1000,
                "test_subject_kills": 7,
                "character_stats": [
                    {
                        "id": "CHARACTER.IRONCLAD",
                        "total_wins": 2,
                        "total_losses": 2,
                        "best_win_streak": 1,
                        "current_streak": 0,
                        "fastest_win_time": 1200,
                        "playtime": 18000,
                        "max_ascension": 3,
                        "preferred_ascension": 1,
                        "badges": [{"id": "FIRST_WIN", "count": 1, "rarity": "gold"}],
                    },
                    {
                        "id": "CHARACTER.RANDOM_CHARACTER",
                        "total_wins": 99,
                        "total_losses": 99,
                        "best_win_streak": 0,
                        "current_streak": 0,
                        "fastest_win_time": -1,
                        "playtime": 0,
                        "max_ascension": 0,
                        "preferred_ascension": 0,
                        "badges": [],
                    },
                ],
                "ancient_stats": [
                    {
                        "ancient_id": "EVENT.TEST_ANCIENT",
                        "character_stats": [
                            {"character": "CHARACTER.IRONCLAD", "wins": 3, "losses": 1}
                        ],
                    }
                ],
                "encounter_stats": [
                    {
                        "encounter_id": "ENCOUNTER.NEMESIS",
                        "fight_stats": [
                            {"character": "CHARACTER.IRONCLAD", "wins": 1, "losses": 4}
                        ],
                    }
                ],
                "enemy_stats": [
                    {
                        "enemy_id": "MONSTER.TEST",
                        "fight_stats": [
                            {"character": "CHARACTER.IRONCLAD", "wins": 10, "losses": 2}
                        ],
                    }
                ],
                "card_stats": [
                    {
                        "id": "CARD.GOOD",
                        "times_won": 3,
                        "times_lost": 0,
                        "times_picked": 5,
                        "times_skipped": 1,
                    }
                ],
                "discovered_cards": ["CARD.GOOD", "CARD.BAD"],
                "discovered_relics": ["RELIC.TEST"],
                "discovered_events": [],
                "discovered_potions": [],
                "discovered_acts": ["ACT.ONE"],
                "epochs": [],
                "ftue_completed": [],
                "unlocked_achievements": [],
            }
        ),
        encoding="utf-8",
    )
    return root


@pytest.fixture
def runs(saves_dir: Path):
    from sts2.core import parse_runs

    paths = sorted((saves_dir / "history").glob("*.run"))
    return parse_runs(paths, LOCAL_STEAM_ID)


@pytest.fixture
def progress(saves_dir: Path):
    from sts2.core import parse_progress

    return parse_progress(saves_dir / "progress.save")
