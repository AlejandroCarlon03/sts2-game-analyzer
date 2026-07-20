"""Typed models for the two Slay the Spire 2 save schemas.

``progress.save`` is schema_version 21 and holds lifetime aggregates.
``*.run`` files are schema_version 8 or 9 and hold per-run telemetry; v9 only
adds ``badges`` to each player, so both versions parse through one path.

Every field is read with ``.get()`` and a default. The game bumps these schemas
between patches, and a key that disappears should degrade the affected metric
rather than crash the app.

Two details drive most of the design here:

1. **Runs are frequently multiplayer.** 82 of 145 runs in the reference save
   have 2-6 players, and in 31 of those ``players[0]`` is *not* the local
   player. Anything that reads ``players[0]`` is wrong. :func:`resolve_local_player`
   is the only sanctioned way to pick the local player.
2. **Floor numbers are implicit.** ``map_point_history`` is a list of acts, each
   a list of map points. The floor number is the position in the flattened
   sequence, not a stored field. :func:`Run.from_dict` does that flattening
   once, and every timeline feature reads :attr:`Run.floors`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Singleplayer runs record the local player with this sentinel instead of a
# Steam ID, so an ID match alone is not enough to resolve the local player.
SOLO_PLAYER_ID = 1

SUPPORTED_RUN_SCHEMAS = frozenset({8, 9})
SUPPORTED_PROGRESS_SCHEMAS = frozenset({21})


def clean(name: str | None, prefix: str = "") -> str:
    """Turn a namespaced game ID into a display string.

    ``"CHARACTER.NECROBINDER"`` -> ``"Necrobinder"``. ``NONE.NONE`` is the
    game's null sentinel and becomes an empty string.
    """
    if not name or name == "NONE.NONE":
        return ""
    if prefix and name.startswith(prefix):
        name = name[len(prefix) :]
    elif "." in name:
        name = name.split(".", 1)[1]
    return name.replace("_", " ").title().strip()


# --------------------------------------------------------------------------
# Run file models
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CardRef:
    """A card in a deck, with the floor it was acquired on."""

    id: str
    floor_added: int = 0
    upgrade_level: int = 0
    enchantment: str = ""

    @property
    def name(self) -> str:
        return clean(self.id, "CARD.")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CardRef:
        return cls(
            id=d.get("id", ""),
            floor_added=d.get("floor_added_to_deck", 0) or 0,
            upgrade_level=d.get("current_upgrade_level", 0) or 0,
            enchantment=d.get("enchantment", "") or "",
        )


@dataclass(frozen=True, slots=True)
class RelicRef:
    id: str
    floor_added: int = 0

    @property
    def name(self) -> str:
        return clean(self.id, "RELIC.")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RelicRef:
        return cls(id=d.get("id", ""), floor_added=d.get("floor_added_to_deck", 0) or 0)


@dataclass(frozen=True, slots=True)
class CardChoice:
    """One card offered in a reward screen, and whether it was taken.

    The game records each offered card as a separate entry sharing a floor, so
    a three-card reward appears as three ``CardChoice`` rows with at most one
    ``was_picked``. Skipping a reward yields rows that are all ``False``.
    """

    card_id: str
    was_picked: bool
    floor: int = 0

    @property
    def name(self) -> str:
        return clean(self.card_id, "CARD.")


@dataclass(frozen=True, slots=True)
class FloorSnapshot:
    """The local player's state at one map point.

    ``floor`` is 1-based across the whole run; ``act_index`` is 0-based.
    """

    floor: int
    act_index: int
    map_point_type: str
    room_type: str
    model_id: str
    turns_taken: int
    monster_ids: tuple[str, ...]

    current_hp: int
    max_hp: int
    damage_taken: int
    hp_healed: int
    max_hp_gained: int
    max_hp_lost: int

    current_gold: int
    gold_gained: int
    gold_spent: int
    gold_lost: int

    card_choices: tuple[CardChoice, ...] = ()
    cards_gained: tuple[str, ...] = ()
    cards_removed: tuple[str, ...] = ()
    cards_upgraded: tuple[str, ...] = ()
    rest_site_choices: tuple[str, ...] = ()
    potions_used: tuple[str, ...] = ()
    relics_gained: tuple[str, ...] = ()

    @property
    def hp_pct(self) -> float:
        return (self.current_hp / self.max_hp * 100) if self.max_hp else 0.0

    @property
    def is_combat(self) -> bool:
        return self.room_type in {"monster", "elite", "boss"}


def _card_ids(entries: Any) -> tuple[str, ...]:
    """Normalise the several shapes the game uses for card lists.

    Depending on the field, an entry is a bare string, ``{"id": ...}``, or
    ``{"card": {"id": ...}}``.
    """
    out: list[str] = []
    for e in entries or ():
        if isinstance(e, str):
            out.append(e)
        elif isinstance(e, dict):
            if isinstance(e.get("card"), dict):
                out.append(e["card"].get("id", ""))
            else:
                out.append(e.get("id", "") or e.get("final_card", "") or "")
    return tuple(x for x in out if x)


@dataclass(frozen=True, slots=True)
class Run:
    """A single run, reduced to the local player's perspective."""

    path: str
    seed: str
    start_time: int
    run_time: int
    win: bool
    was_abandoned: bool
    ascension: int
    game_mode: str
    build_id: str
    killed_by_encounter: str
    killed_by_event: str
    acts: tuple[str, ...]
    schema_version: int

    player_count: int
    character: str
    deck: tuple[CardRef, ...]
    relics: tuple[RelicRef, ...]
    floors: tuple[FloorSnapshot, ...] = field(default=())

    # -- derived -----------------------------------------------------------

    @property
    def is_multiplayer(self) -> bool:
        return self.player_count > 1

    @property
    def character_name(self) -> str:
        return clean(self.character, "CHARACTER.")

    @property
    def killed_by(self) -> str:
        """Display name of what ended the run, or '' for wins and clean quits."""
        return clean(self.killed_by_encounter, "ENCOUNTER.") or clean(
            self.killed_by_event, "EVENT."
        )

    @property
    def floors_reached(self) -> int:
        return len(self.floors)

    @property
    def acts_reached(self) -> int:
        return len({f.act_index for f in self.floors})

    @property
    def final_hp(self) -> int:
        return self.floors[-1].current_hp if self.floors else 0

    @property
    def deck_size(self) -> int:
        return len(self.deck)

    @property
    def card_ids(self) -> frozenset[str]:
        """Distinct cards in the final deck -- the unit of card-impact analysis."""
        return frozenset(c.id for c in self.deck)

    @property
    def elites_fought(self) -> int:
        return sum(1 for f in self.floors if f.room_type == "elite")

    @classmethod
    def from_dict(cls, d: dict[str, Any], path: str, steam_id: int) -> Run | None:
        """Build a Run, or return None if the local player cannot be resolved."""
        player = resolve_local_player(d, steam_id)
        if player is None:
            return None

        return cls(
            path=path,
            seed=d.get("seed", ""),
            start_time=d.get("start_time", 0) or 0,
            run_time=d.get("run_time", 0) or 0,
            win=bool(d.get("win")),
            was_abandoned=bool(d.get("was_abandoned")),
            ascension=d.get("ascension", 0) or 0,
            game_mode=d.get("game_mode", "standard"),
            build_id=d.get("build_id", ""),
            killed_by_encounter=d.get("killed_by_encounter", "") or "",
            killed_by_event=d.get("killed_by_event", "") or "",
            acts=tuple(d.get("acts", ())),
            schema_version=d.get("schema_version", 0) or 0,
            player_count=len(d.get("players", ())),
            character=player.get("character", ""),
            deck=tuple(CardRef.from_dict(c) for c in player.get("deck", ())),
            relics=tuple(RelicRef.from_dict(r) for r in player.get("relics", ())),
            floors=_build_floors(d, player.get("id")),
        )


def resolve_local_player(d: dict[str, Any], steam_id: int) -> dict[str, Any] | None:
    """Return the local player's entry from a run's ``players`` list.

    Multiplayer runs list every participant in no predictable order, so the
    local player is found by Steam ID. Singleplayer runs instead record the
    local player as :data:`SOLO_PLAYER_ID`, which no ID match would ever find.

    A lone player is therefore accepted as local only when it is plausibly the
    user: it carries the solo sentinel, or the Steam ID is unknown because the
    save folder was picked by hand rather than discovered. Accepting *any* lone
    player would silently adopt a friend's run as the user's own.
    """
    players = d.get("players") or []
    for p in players:
        if p.get("id") == steam_id:
            return p

    if len(players) == 1:
        only = players[0]
        if only.get("id") == SOLO_PLAYER_ID or not steam_id:
            return only
    return None


def _build_floors(d: dict[str, Any], player_id: Any) -> tuple[FloorSnapshot, ...]:
    """Flatten ``map_point_history`` into a floor-indexed sequence.

    Only ``player_stats`` belonging to ``player_id`` are read. In the reference
    save, 57% of ``player_stats`` entries belong to other players in co-op
    runs, so skipping this filter silently interleaves several people's HP and
    gold into one curve.
    """
    out: list[FloorSnapshot] = []
    floor = 0
    for act_index, act in enumerate(d.get("map_point_history", ()) or ()):
        for point in act or ():
            floor += 1
            stats = next(
                (s for s in point.get("player_stats", ()) or () if s.get("player_id") == player_id),
                None,
            )
            if stats is None:
                continue

            rooms = point.get("rooms") or []
            room = rooms[0] if rooms else {}

            choices = tuple(
                CardChoice(
                    card_id=(c.get("card") or {}).get("id", ""),
                    was_picked=bool(c.get("was_picked")),
                    floor=floor,
                )
                for c in stats.get("card_choices", ()) or ()
                if isinstance(c, dict)
            )

            out.append(
                FloorSnapshot(
                    floor=floor,
                    act_index=act_index,
                    map_point_type=point.get("map_point_type", "unknown"),
                    room_type=room.get("room_type", "unknown"),
                    model_id=room.get("model_id", ""),
                    turns_taken=room.get("turns_taken", 0) or 0,
                    monster_ids=tuple(room.get("monster_ids", ()) or ()),
                    current_hp=stats.get("current_hp", 0) or 0,
                    max_hp=stats.get("max_hp", 0) or 0,
                    damage_taken=stats.get("damage_taken", 0) or 0,
                    hp_healed=stats.get("hp_healed", 0) or 0,
                    max_hp_gained=stats.get("max_hp_gained", 0) or 0,
                    max_hp_lost=stats.get("max_hp_lost", 0) or 0,
                    current_gold=stats.get("current_gold", 0) or 0,
                    gold_gained=stats.get("gold_gained", 0) or 0,
                    gold_spent=stats.get("gold_spent", 0) or 0,
                    gold_lost=stats.get("gold_lost", 0) or 0,
                    card_choices=choices,
                    cards_gained=_card_ids(stats.get("cards_gained")),
                    cards_removed=_card_ids(stats.get("cards_removed")),
                    cards_upgraded=_card_ids(stats.get("upgraded_cards")),
                    rest_site_choices=tuple(
                        c for c in stats.get("rest_site_choices", ()) or () if isinstance(c, str)
                    ),
                    potions_used=_card_ids(stats.get("potion_used")),
                    relics_gained=_card_ids(stats.get("relics_gained")),
                )
            )
    return tuple(out)


# --------------------------------------------------------------------------
# progress.save models
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CharacterStat:
    id: str
    wins: int
    losses: int
    best_win_streak: int
    current_streak: int
    fastest_win_time: int
    playtime: int
    max_ascension: int
    preferred_ascension: int
    badges: tuple[dict[str, Any], ...] = ()

    @property
    def name(self) -> str:
        return clean(self.id, "CHARACTER.")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CharacterStat:
        return cls(
            id=d.get("id", ""),
            wins=d.get("total_wins", 0) or 0,
            losses=d.get("total_losses", 0) or 0,
            best_win_streak=d.get("best_win_streak", 0) or 0,
            current_streak=d.get("current_streak", 0) or 0,
            fastest_win_time=d.get("fastest_win_time", -1),
            playtime=d.get("playtime", 0) or 0,
            max_ascension=d.get("max_ascension", 0) or 0,
            preferred_ascension=d.get("preferred_ascension", 0) or 0,
            badges=tuple(d.get("badges", ()) or ()),
        )


@dataclass(frozen=True, slots=True)
class CardStat:
    """Lifetime per-card counters from progress.save."""

    id: str
    times_won: int
    times_lost: int
    times_picked: int
    times_skipped: int

    @property
    def name(self) -> str:
        return clean(self.id, "CARD.")

    @property
    def times_seen(self) -> int:
        return self.times_picked + self.times_skipped

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CardStat:
        return cls(
            id=d.get("id", ""),
            times_won=d.get("times_won", 0) or 0,
            times_lost=d.get("times_lost", 0) or 0,
            times_picked=d.get("times_picked", 0) or 0,
            times_skipped=d.get("times_skipped", 0) or 0,
        )


@dataclass(frozen=True, slots=True)
class MatchupStat:
    """A wins/losses pair for one (subject, character) pair.

    Backs ``ancient_stats``, ``encounter_stats`` and ``enemy_stats``, which all
    share the shape ``{<id field>, fight_stats|character_stats: [...]}``.
    """

    subject_id: str
    character: str
    wins: int
    losses: int

    @property
    def fights(self) -> int:
        return self.wins + self.losses


@dataclass(frozen=True, slots=True)
class Progress:
    """Lifetime aggregates from progress.save."""

    unique_id: str
    total_playtime: int
    floors_climbed: int
    total_unlocks: int
    wongo_points: int
    architect_damage: int
    test_subject_kills: int
    schema_version: int

    characters: tuple[CharacterStat, ...]
    cards: tuple[CardStat, ...]
    ancients: tuple[MatchupStat, ...]
    encounters: tuple[MatchupStat, ...]
    enemies: tuple[MatchupStat, ...]

    discovered_cards: tuple[str, ...]
    discovered_relics: tuple[str, ...]
    discovered_events: tuple[str, ...]
    discovered_potions: tuple[str, ...]
    discovered_acts: tuple[str, ...]
