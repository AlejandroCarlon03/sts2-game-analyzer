"""Bundled demo dataset -- synthetic saves for running without the game.

The public Streamlit deployment (and any machine without Slay the Spire 2
installed) has no ``%APPDATA%`` save folder to discover. This module writes a
deterministic, entirely synthetic ``saves`` tree in the same shape the game
produces -- ``progress.save`` plus ``history/*.run`` -- so every page of the
dashboard has something meaningful to show.

The data is generated, not recorded: real save files carry Steam IDs and are
never committed (see .gitignore). A fixed RNG seed keeps the dataset stable
across launches so the parse cache stays warm and screenshots stay
reproducible. Shapes mirror ``tests/conftest.py``, which is the reference for
what the parser accepts.
"""

from __future__ import annotations

import json
import random
import tempfile
from pathlib import Path

DEMO_VERSION = 2
DEMO_STEAM_ID = 10000001  # deliberately outside the real SteamID64 range
FRIENDS = [
    (20000002, "CHARACTER.IRONCLAD"),
    (20000003, "CHARACTER.SILENT"),
    (20000004, "CHARACTER.DEFECT"),
]
SOLO_SENTINEL = 1

# (character id, target win rate) -- spread out so the Characters page has a
# story to tell: a comfort pick, a main, and a struggle.
CHARACTERS = [
    ("CHARACTER.IRONCLAD", 0.58),
    ("CHARACTER.SILENT", 0.48),
    ("CHARACTER.DEFECT", 0.52),
    ("CHARACTER.NECROBINDER", 0.40),
    ("CHARACTER.REGENT", 0.32),
    ("CHARACTER.RYOSHU", 0.24),
]

# Per-character pools: strong picks show up more in wins, weak ones in losses,
# so the card-impact table separates them instead of showing noise.
CARD_POOLS = {
    "CHARACTER.IRONCLAD": (
        ["CARD.DEMON_FORM", "CARD.OFFERING", "CARD.IMPERVIOUS"],
        ["CARD.CLASH", "CARD.WILD_STRIKE", "CARD.SEEING_RED"],
    ),
    "CHARACTER.SILENT": (
        ["CARD.WRAITH_FORM", "CARD.ADRENALINE", "CARD.AFTER_IMAGE"],
        ["CARD.POISONED_STAB", "CARD.PREPARED", "CARD.SLICE"],
    ),
    "CHARACTER.DEFECT": (
        ["CARD.ECHO_FORM", "CARD.SEEK", "CARD.GLACIER"],
        ["CARD.STACK", "CARD.BEAM_CELL", "CARD.LEAP"],
    ),
    "CHARACTER.NECROBINDER": (
        ["CARD.SOUL_HARVEST", "CARD.GRAVE_PACT", "CARD.BONE_WALL"],
        ["CARD.FLICKER", "CARD.DIRGE", "CARD.EXHUME_LESSER"],
    ),
    "CHARACTER.REGENT": (
        ["CARD.ROYAL_DECREE", "CARD.CROWN_OF_THORNS", "CARD.LEVY"],
        ["CARD.TITHE", "CARD.PROCLAMATION", "CARD.COURTIER"],
    ),
    "CHARACTER.RYOSHU": (
        ["CARD.CRIMSON_BLOOM", "CARD.FLENSE", "CARD.RED_MIST"],
        ["CARD.PAPER_CUT", "CARD.INKWELL", "CARD.CALLIGRAPHY"],
    ),
}

KILLERS = [
    "ENCOUNTER.NEMESIS",
    "ENCOUNTER.CROWNED_GUARDIAN",
    "ENCOUNTER.HEXAGHOST",
    "ENCOUNTER.THE_COLLECTOR",
    "ENCOUNTER.TWIN_SERAPHS",
]

REST_CHOICES = ["rest", "smith", "rest", "smith", "lift", "dig"]

RELICS = [
    "RELIC.BURNING_BLOOD",
    "RELIC.ANCHOR",
    "RELIC.BAG_OF_MARBLES",
    "RELIC.ETERNAL_FEATHER",
    "RELIC.SHURIKEN",
    "RELIC.ICE_CREAM",
]

# Six months of play ending mid-2026, ~2.5 days between runs.
START_TIME = 1_769_000_000
RUN_SPACING = 216_000
RUN_COUNT = 72


def _floor(rng: random.Random, floor: int, ids: list[int], hp: int, gold: int, room: str) -> dict:
    """One map point; only ``ids[0]`` (the local player) carries real numbers."""
    is_combat = room in {"monster", "elite", "boss"}
    stats = []
    for pid in ids:
        local = pid == ids[0]
        entry = {
            "player_id": pid,
            "current_hp": hp if local else 999,
            "max_hp": 80 if local else 999,
            "damage_taken": rng.randint(3, 18) if is_combat else 0,
            "hp_healed": rng.randint(8, 20) if room == "rest" else 0,
            "max_hp_gained": 0,
            "max_hp_lost": 0,
            "current_gold": gold if local else 99999,
            "gold_gained": rng.randint(10, 35) if is_combat else 0,
            "gold_lost": 0,
            "gold_spent": rng.randint(40, 160) if room == "shop" else 0,
            "gold_stolen": 0,
            "card_choices": [],
        }
        if local and room == "rest":
            entry["rest_site_choices"] = [rng.choice(REST_CHOICES)]
        stats.append(entry)
    return {
        "map_point_type": room,
        "rooms": [
            {
                "room_type": room,
                "model_id": f"MONSTER.DEMO_{floor}" if is_combat else "",
                "turns_taken": rng.randint(2, 7) if is_combat else 0,
            }
        ],
        "player_stats": stats,
    }


def _room_plan(rng: random.Random, floors: int, win: bool) -> list[str]:
    """A plausible route: monsters with elites, rests, a shop, boss at the end."""
    plan = []
    for i in range(floors):
        pos = i + 1
        if pos == floors:
            plan.append("boss" if win or rng.random() < 0.3 else rng.choice(["monster", "elite"]))
        elif pos % 6 == 0:
            plan.append("rest")
        elif pos % 7 == 3:
            plan.append("shop")
        elif rng.random() < 0.18:
            plan.append("elite")
        elif rng.random() < 0.12:
            plan.append("event")
        else:
            plan.append("monster")
    return plan


def _make_run(rng: random.Random, index: int, character: str, win: bool, ascension: int) -> dict:
    start_time = START_TIME + index * RUN_SPACING + rng.randint(0, 20_000)
    third = index * 3 // RUN_COUNT
    build_id = ["v1.0.0", "v1.1.0", "v1.2.0"][third]
    schema_version = 8 if third == 0 else 9

    good, bad = CARD_POOLS[character]
    # Winning decks lean on the strong pool; losing decks on the weak one.
    favoured, other = (good, bad) if win else (bad, good)
    deck_cards = ["CARD.STRIKE", "CARD.DEFEND", "CARD.STRIKE"]
    deck_cards += rng.sample(favoured, k=rng.randint(2, 3))
    deck_cards += rng.sample(other, k=rng.randint(0, 1))
    deck_cards += [rng.choice(favoured) for _ in range(rng.randint(1, 4))]

    coop = rng.random() < 0.3
    if coop:
        others = rng.sample(FRIENDS, k=rng.choice([1, 1, 2]))
        local_id = DEMO_STEAM_ID
        local_first = rng.random() < 0.5
    else:
        others = []
        local_id = SOLO_SENTINEL
        local_first = True

    floors = rng.randint(15, 18) if win else rng.randint(5, 14)
    was_abandoned = not win and rng.random() < 0.06
    killed_by = "NONE.NONE" if win or was_abandoned else rng.choice(KILLERS)

    local = {
        "id": local_id,
        "character": character,
        "max_potion_slot_count": 3,
        "potions": [],
        "deck": [
            {"id": card, "floor_added_to_deck": min(i + 1, floors)}
            for i, card in enumerate(deck_cards)
        ],
        "relics": [
            {"id": relic, "floor_added_to_deck": rng.randint(1, max(1, floors - 1))}
            for relic in rng.sample(RELICS, k=rng.randint(1, 3))
        ],
    }
    if schema_version >= 9:
        local["badges"] = []

    other_players = [
        {"id": pid, "character": char, "deck": [], "relics": []} for pid, char in others
    ]
    players = [local, *other_players] if local_first else [*other_players, local]
    ids = [local_id] + [p["id"] for p in other_players]

    plan = _room_plan(rng, floors, win)
    hp = 80
    gold = 99
    history = []
    for i, room in enumerate(plan):
        if room in {"monster", "elite", "boss"}:
            hp = max(6, hp - rng.randint(2, 14))
            gold += rng.randint(10, 35)
        elif room == "rest":
            hp = min(80, hp + rng.randint(8, 20))
        elif room == "shop":
            gold = max(5, gold - rng.randint(40, 160))
        point = _floor(rng, i + 1, ids, hp, gold, room)
        # Card rewards after combats: strong cards get picked in wins.
        if room in {"monster", "elite"}:
            offered = rng.sample(good + bad, k=3)
            pick = rng.choice(favoured) if rng.random() < 0.7 else None
            point["player_stats"][0]["card_choices"] = [
                {"card": {"id": card}, "was_picked": card == pick} for card in offered
            ]
        history.append(point)

    acts = ["ACT.ONE"]
    if floors > 6:
        acts.append("ACT.TWO")
    if floors > 12:
        acts.append("ACT.THREE")
    # The game writes one floor list per act; six floors to an act here.
    per_act = [history[i : i + 6] for i in range(0, len(history), 6)]

    return {
        "seed": f"DEMO{index:03d}",
        "start_time": start_time,
        "run_time": rng.randint(1200, 4200),
        "win": win,
        "was_abandoned": was_abandoned,
        "ascension": ascension,
        "game_mode": "standard",
        "build_id": build_id,
        "platform_type": "steam",
        "killed_by_encounter": killed_by,
        "killed_by_event": "NONE.NONE",
        "acts": acts,
        "modifiers": [],
        "schema_version": schema_version,
        "players": players,
        "map_point_history": per_act,
    }


def _make_progress(runs: list[dict]) -> dict:
    """A ``progress.save`` whose lifetime numbers agree with the run history."""
    per_char: dict[str, dict] = {}
    for run in runs:
        local = next(
            p for p in run["players"] if p["id"] in (DEMO_STEAM_ID, SOLO_SENTINEL)
        )
        stats = per_char.setdefault(
            local["character"],
            {"wins": 0, "losses": 0, "streak": 0, "best": 0, "playtime": 0, "asc": 0,
             "fastest": -1},
        )
        stats["playtime"] += run["run_time"]
        stats["asc"] = max(stats["asc"], run["ascension"])
        if run["win"]:
            stats["wins"] += 1
            stats["streak"] += 1
            stats["best"] = max(stats["best"], stats["streak"])
            if stats["fastest"] < 0 or run["run_time"] < stats["fastest"]:
                stats["fastest"] = run["run_time"]
        else:
            stats["losses"] += 1
            stats["streak"] = 0

    killer_counts: dict[str, int] = {}
    for run in runs:
        if run["killed_by_encounter"] != "NONE.NONE":
            killer_counts[run["killed_by_encounter"]] = (
                killer_counts.get(run["killed_by_encounter"], 0) + 1
            )

    all_cards = sorted({c["id"] for run in runs for p in run["players"] for c in p["deck"]})
    all_relics = sorted({r["id"] for run in runs for p in run["players"] for r in p["relics"]})
    floors_climbed = sum(len(act) for run in runs for act in run["map_point_history"])

    return {
        "schema_version": 21,
        "unique_id": "DEMO",
        "total_playtime": sum(run["run_time"] for run in runs),
        "floors_climbed": floors_climbed,
        "total_unlocks": 24,
        "wongo_points": 137,
        "architect_damage": 48210,
        "test_subject_kills": 61,
        "character_stats": [
            {
                "id": char,
                "total_wins": s["wins"],
                "total_losses": s["losses"],
                "best_win_streak": s["best"],
                "current_streak": s["streak"],
                "fastest_win_time": s["fastest"],
                "playtime": s["playtime"],
                "max_ascension": s["asc"],
                "preferred_ascension": max(0, s["asc"] - 1),
                "badges": [],
            }
            for char, s in per_char.items()
        ],
        "ancient_stats": [],
        "encounter_stats": [
            {
                "encounter_id": killer,
                "fight_stats": [
                    {"character": "CHARACTER.IRONCLAD", "wins": count * 2, "losses": count}
                ],
            }
            for killer, count in sorted(killer_counts.items())
        ],
        "enemy_stats": [],
        "card_stats": [],
        "discovered_cards": all_cards,
        "discovered_relics": all_relics,
        "discovered_events": [],
        "discovered_potions": [],
        "discovered_acts": ["ACT.ONE", "ACT.TWO", "ACT.THREE"],
        "epochs": [],
        "ftue_completed": [],
        "unlocked_achievements": [],
    }


def build_demo_runs() -> list[dict]:
    """The full 72-run dataset, deterministic across calls."""
    rng = random.Random(42)
    ascension = dict.fromkeys(CARD_POOLS, 0)
    runs = []
    for i in range(RUN_COUNT):
        character, target = CHARACTERS[
            rng.choices(range(len(CHARACTERS)), weights=[5, 4, 4, 3, 2, 2])[0]
        ]
        # Win rate improves slightly over time -- gives the Trends page a slope.
        skill_bonus = 0.10 * i / RUN_COUNT
        win = rng.random() < min(0.9, target + skill_bonus)
        runs.append(_make_run(rng, i, character, win, ascension[character]))
        if win and ascension[character] < 8 and rng.random() < 0.5:
            ascension[character] += 1
    return runs


def demo_saves_dir(base: Path | None = None) -> Path:
    """Write (or reuse) the demo saves tree and return its ``saves`` directory.

    Laid out exactly like the game's own folder so
    :func:`sts2.core.profile_from_saves_dir` recovers the platform, Steam ID
    and profile name from the path. A version marker skips regeneration when
    the dataset is already on disk, which also keeps file mtimes stable so the
    SQLite parse cache stays valid between launches.
    """
    base = base or Path(tempfile.gettempdir()) / "sts2-demo-data"
    saves = base / "steam" / str(DEMO_STEAM_ID) / "demo" / "saves"
    marker = saves / ".demo-version"
    if marker.is_file() and marker.read_text() == str(DEMO_VERSION):
        return saves

    history = saves / "history"
    history.mkdir(parents=True, exist_ok=True)
    for stale in history.glob("*.run"):
        stale.unlink()

    runs = build_demo_runs()
    for run in runs:
        (history / f"{run['start_time']}.run").write_text(
            json.dumps(run), encoding="utf-8"
        )
    (saves / "progress.save").write_text(json.dumps(_make_progress(runs)), encoding="utf-8")
    marker.write_text(str(DEMO_VERSION))
    return saves
