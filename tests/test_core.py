"""Tests for parsing, discovery and caching."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import FRIEND_A, LOCAL_STEAM_ID, make_run

from sts2.core import RunCache, discover, parse_run, parse_runs, resolve_local_player
from sts2.core.models import clean


class TestLocalPlayerResolution:
    """The single most consequential piece of logic in the parser.

    82 of 145 runs in the reference save are co-op, and in 31 of them the local
    player is not first in ``players``. Getting this wrong silently attributes
    other people's characters and HP curves to the user.
    """

    def test_finds_local_player_by_steam_id_when_not_first(self):
        run = make_run(
            "X", "CHARACTER.SILENT", True,
            local_first=False,
            other_players=[(FRIEND_A, "CHARACTER.IRONCLAD")],
        )
        assert run["players"][0]["id"] == FRIEND_A  # precondition
        found = resolve_local_player(run, LOCAL_STEAM_ID)
        assert found is not None
        assert found["id"] == LOCAL_STEAM_ID
        assert found["character"] == "CHARACTER.SILENT"

    def test_lone_player_is_local_despite_sentinel_id(self):
        """Solo runs record id 1, not the Steam ID."""
        run = make_run("X", "CHARACTER.IRONCLAD", True, solo_sentinel=True)
        assert run["players"][0]["id"] == 1
        found = resolve_local_player(run, LOCAL_STEAM_ID)
        assert found is not None
        assert found["character"] == "CHARACTER.IRONCLAD"

    def test_returns_none_when_local_player_absent_from_coop(self):
        run = make_run(
            "X", "CHARACTER.SILENT", True,
            local_first=False,
            other_players=[(FRIEND_A, "CHARACTER.IRONCLAD")],
        )
        run["players"] = [p for p in run["players"] if p["id"] != LOCAL_STEAM_ID]
        assert resolve_local_player(run, LOCAL_STEAM_ID) is None

    def test_character_attributed_to_local_player_not_first_entry(self, runs):
        coop = next(r for r in runs if r.seed == "COOP1")
        assert coop.character == "CHARACTER.SILENT"  # local, not the Ironclad friend
        assert coop.is_multiplayer


class TestFloorFlattening:
    def test_only_local_player_stats_are_read(self, runs):
        """Decoy entries carry 999 HP; none may leak into the local curve."""
        for run in runs:
            for floor in run.floors:
                assert floor.current_hp != 999
                assert floor.current_gold != 99999

    def test_floors_numbered_sequentially_from_one(self, runs):
        run = next(r for r in runs if r.seed == "SOLO1")
        assert [f.floor for f in run.floors] == list(range(1, len(run.floors) + 1))

    def test_hp_curve_matches_source(self, runs):
        run = next(r for r in runs if r.seed == "SOLO1")
        assert [f.current_hp for f in run.floors] == [80, 75, 70, 65, 60, 55]

    def test_room_types_preserved(self, runs):
        run = next(r for r in runs if r.seed == "SOLO1")
        assert run.floors[2].room_type == "elite"
        assert run.floors[-1].room_type == "boss"
        assert run.elites_fought == 1


class TestRunParsing:
    def test_parses_expected_counts(self, runs):
        assert len(runs) == 10
        assert sum(r.win for r in runs) == 4
        assert sum(r.was_abandoned for r in runs) == 1

    def test_backup_files_are_not_counted(self, saves_dir: Path):
        """The game writes a .run.backup twin; counting both doubles everything."""
        history = saves_dir / "history"
        assert len(list(history.glob("*.run.backup"))) == 10
        from sts2.core.discovery import profile_from_saves_dir

        assert profile_from_saves_dir(saves_dir).run_count == 10

    def test_both_schema_versions_parse(self, runs):
        versions = {r.schema_version for r in runs}
        assert versions == {8, 9}
        assert next(r for r in runs if r.schema_version == 8).character_name == "Ironclad"

    def test_runs_sorted_chronologically(self, runs):
        times = [r.start_time for r in runs]
        assert times == sorted(times)

    def test_derived_properties(self, runs):
        run = next(r for r in runs if r.seed == "SOLO1")
        assert run.character_name == "Ironclad"
        assert run.deck_size == 2
        assert run.card_ids == {"CARD.GOOD", "CARD.STRIKE"}
        assert run.killed_by == ""  # a win records no killer
        loss = next(r for r in runs if r.seed == "SOLO2")
        assert loss.killed_by == "Nemesis"

    def test_malformed_file_is_skipped_not_raised(self, tmp_path: Path):
        bad = tmp_path / "bad.run"
        bad.write_text("{not valid json", encoding="utf-8")
        assert parse_run(bad, LOCAL_STEAM_ID) is None

    def test_missing_file_is_skipped_not_raised(self, tmp_path: Path):
        assert parse_run(tmp_path / "nope.run", LOCAL_STEAM_ID) is None

    def test_missing_keys_degrade_rather_than_crash(self, tmp_path: Path):
        sparse = tmp_path / "sparse.run"
        sparse.write_text(
            json.dumps({"players": [{"id": 1, "character": "CHARACTER.IRONCLAD"}]}),
            encoding="utf-8",
        )
        run = parse_run(sparse, LOCAL_STEAM_ID)
        assert run is not None
        assert run.floors == ()
        assert run.deck == ()
        assert run.ascension == 0


class TestProgressParsing:
    def test_reads_headline_fields(self, progress):
        assert progress.schema_version == 21
        assert progress.total_playtime == 36000
        assert progress.floors_climbed == 500

    def test_random_character_pseudo_entry_excluded(self, progress):
        assert all(c.id != "CHARACTER.RANDOM_CHARACTER" for c in progress.characters)
        assert len(progress.characters) == 1

    def test_matchups_flattened(self, progress):
        assert progress.ancients[0].subject_id == "EVENT.TEST_ANCIENT"
        assert progress.ancients[0].wins == 3
        assert progress.encounters[0].losses == 4
        assert progress.enemies[0].fights == 12


class TestDiscovery:
    def test_finds_profile_under_root(self, saves_dir: Path):
        root = saves_dir.parents[3]
        profiles = discover(root)
        assert len(profiles) == 1
        assert profiles[0].steam_id == LOCAL_STEAM_ID
        assert profiles[0].run_count == 10
        assert profiles[0].has_progress

    def test_missing_root_returns_empty(self, tmp_path: Path):
        assert discover(tmp_path / "nothing") == []

    def test_profiles_with_runs_sort_first(self, saves_dir: Path):
        root = saves_dir.parents[3]
        empty = root / "steam" / str(LOCAL_STEAM_ID) / "profile9" / "saves"
        empty.mkdir(parents=True)
        profiles = discover(root)
        assert len(profiles) == 2
        assert profiles[0].run_count == 10
        assert profiles[1].run_count == 0


class TestCache:
    def test_round_trip_preserves_runs(self, saves_dir: Path, tmp_path: Path):
        paths = sorted((saves_dir / "history").glob("*.run"))
        db = tmp_path / "cache.db"
        with RunCache(db) as cache:
            cold = cache.load_runs(paths, LOCAL_STEAM_ID)
            warm = cache.load_runs(paths, LOCAL_STEAM_ID)
        assert len(cold) == len(warm) == 10
        assert [r.seed for r in cold] == [r.seed for r in warm]
        assert [r.floors for r in cold] == [r.floors for r in warm]

    def test_modified_file_is_reparsed(self, saves_dir: Path, tmp_path: Path):
        paths = sorted((saves_dir / "history").glob("*.run"))
        db = tmp_path / "cache.db"
        with RunCache(db) as cache:
            cache.load_runs(paths, LOCAL_STEAM_ID)

            target = paths[0]
            payload = json.loads(target.read_text(encoding="utf-8"))
            payload["seed"] = "CHANGED"
            target.write_text(json.dumps(payload), encoding="utf-8")
            import os
            stat = target.stat()
            os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

            after = cache.load_runs(paths, LOCAL_STEAM_ID)
        assert "CHANGED" in {r.seed for r in after}

    def test_progress_callback_reaches_total(self, saves_dir: Path):
        seen = []
        paths = sorted((saves_dir / "history").glob("*.run"))
        parse_runs(paths, LOCAL_STEAM_ID, progress=lambda d, t: seen.append((d, t)))
        assert seen[-1] == (10, 10)


class TestClean:
    def test_strips_namespace_and_titlecases(self):
        assert clean("CHARACTER.NECROBINDER", "CHARACTER.") == "Necrobinder"
        assert clean("CARD.PERFECTED_STRIKE", "CARD.") == "Perfected Strike"

    def test_null_sentinel_becomes_empty(self):
        assert clean("NONE.NONE") == ""
        assert clean("") == ""
        assert clean(None) == ""

    def test_infers_prefix_when_not_given(self):
        assert clean("ENCOUNTER.QUEEN_BOSS") == "Queen Boss"
