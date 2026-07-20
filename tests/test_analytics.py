"""Tests for the analytics layer, with emphasis on the statistics."""

from __future__ import annotations

import math

import pytest

from sts2 import analytics as A
from sts2.analytics.stats import (
    Z_95,
    Interval,
    fmt_time,
    safe_rate,
    wilson_diff_significant,
    wilson_interval,
)


class TestWilsonInterval:
    """Checked against the published Wilson score formula.

    The reason this matters: the normal approximation collapses to a
    zero-width interval at 0 or 100%, which would let a card that lost all
    four of its runs claim certainty.
    """

    def test_matches_formula_directly(self):
        successes, n = 7, 20
        p = successes / n
        z2 = Z_95 * Z_95
        denom = 1 + z2 / n
        centre = (p + z2 / (2 * n)) / denom
        half = (Z_95 / denom) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))

        result = wilson_interval(successes, n)
        assert result.rate == pytest.approx(35.0, abs=0.05)
        assert result.low == pytest.approx((centre - half) * 100, abs=0.05)
        assert result.high == pytest.approx((centre + half) * 100, abs=0.05)

    def test_known_textbook_value(self):
        """Wilson 95% for 2 successes in 10 is roughly [5.7%, 51.0%]."""
        result = wilson_interval(2, 10)
        assert result.low == pytest.approx(5.7, abs=0.3)
        assert result.high == pytest.approx(51.0, abs=0.3)

    def test_zero_successes_does_not_collapse(self):
        """The failure mode that motivates using Wilson at all."""
        result = wilson_interval(0, 6)
        assert result.rate == 0.0
        assert result.low == 0.0
        assert result.high > 30.0  # normal approximation would give 0.0

    def test_all_successes_does_not_collapse(self):
        result = wilson_interval(6, 6)
        assert result.rate == 100.0
        assert result.high == 100.0
        assert result.low < 70.0

    def test_stays_within_bounds(self):
        for successes in range(0, 11):
            result = wilson_interval(successes, 10)
            assert 0.0 <= result.low <= result.rate <= result.high <= 100.0

    def test_interval_narrows_as_sample_grows(self):
        small = wilson_interval(5, 10)
        large = wilson_interval(500, 1000)
        assert small.rate == large.rate == 50.0
        assert large.margin < small.margin

    def test_empty_sample(self):
        assert wilson_interval(0, 0) == Interval(0.0, 0.0, 0.0, 0)

    def test_reliability_gate(self):
        assert not wilson_interval(1, 2).is_reliable
        assert wilson_interval(5, 10).is_reliable


class TestHelpers:
    def test_safe_rate_handles_zero_denominator(self):
        assert safe_rate(0, 0) == 0.0
        assert safe_rate(1, 4) == 25.0

    def test_fmt_time_negative_sentinel(self):
        """fastest_win_time is -1 until a character records a win."""
        assert fmt_time(-1) == "N/A"

    def test_fmt_time_formats(self):
        assert fmt_time(45) == "45s"
        assert fmt_time(125) == "2m 5s"
        assert fmt_time(7325) == "2h 2m"

    def test_diff_significance_requires_no_overlap(self):
        assert not wilson_diff_significant(5, 10, 6, 10)
        assert wilson_diff_significant(0, 50, 50, 50)


class TestSummary:
    def test_headline_counts(self, runs, progress):
        s = A.summarise(runs, progress)
        assert s.total_runs == 10
        assert s.wins == 4
        assert s.losses == 6
        assert s.abandoned == 1
        assert s.win_rate == 40.0

    def test_solo_and_coop_split(self, runs, progress):
        s = A.summarise(runs, progress)
        assert s.solo_runs == 6
        assert s.coop_runs == 4
        assert s.solo_runs + s.coop_runs == s.total_runs

    def test_playtime_comes_from_progress_save(self, runs, progress):
        assert A.summarise(runs, progress).total_playtime == 36000

    def test_works_without_progress_save(self, runs):
        s = A.summarise(runs, None)
        assert s.total_runs == 10
        assert s.total_playtime > 0


class TestCharacters:
    def test_attributes_to_local_player(self, runs):
        df = A.character_summary(runs)
        counts = dict(zip(df["character"], df["runs"]))
        # Ironclad appears as a friend's character in co-op runs but must only
        # be counted where the local player actually played it.
        assert counts == {"Ironclad": 4, "Silent": 4, "Defect": 2}
        assert df["runs"].sum() == 10

    def test_win_rates_carry_intervals(self, runs):
        df = A.character_summary(runs)
        assert (df["ci_low"] <= df["win_rate"]).all()
        assert (df["win_rate"] <= df["ci_high"]).all()


class TestCardImpact:
    def test_matched_baseline_excludes_other_characters(self, runs):
        """The correction that stops character strength masquerading as card strength.

        CARD.GOOD is only ever played on characters that also appear without
        it, so its baseline must be drawn from those characters alone.
        """
        df = A.card_impact(runs, min_appearances=2)
        good = df[df["card_id"] == "CARD.GOOD"].iloc[0]
        characters = set(good["characters"].split(", "))
        assert characters <= {"Ironclad", "Silent", "Defect"}
        assert good["runs_without"] > 0

    def test_good_card_beats_bad_card(self, runs):
        df = A.card_impact(runs, min_appearances=2)
        good = df[df["card_id"] == "CARD.GOOD"].iloc[0]
        bad = df[df["card_id"] == "CARD.BAD"].iloc[0]
        assert good["wr_with"] == 100.0
        assert bad["wr_with"] == 0.0
        assert good["delta"] > bad["delta"]

    def test_ranked_by_lower_bound_not_point_estimate(self, runs):
        df = A.card_impact(runs, min_appearances=2)
        assert list(df["ci_low"]) == sorted(df["ci_low"], reverse=True)

    def test_threshold_excludes_rare_cards(self, runs):
        assert len(A.card_impact(runs, min_appearances=2)) > 0
        assert A.card_impact(runs, min_appearances=99).empty

    def test_empty_input_returns_typed_frame(self):
        df = A.card_impact([])
        assert df.empty
        assert "ci_low" in df.columns

    def test_pick_rates_from_reward_screens(self, runs):
        df = A.pick_rates(runs, min_offers=2)
        offered_a = df[df["card_id"] == "CARD.OFFERED_A"].iloc[0]
        offered_b = df[df["card_id"] == "CARD.OFFERED_B"].iloc[0]
        assert offered_a["pick_rate"] == 100.0
        assert offered_b["pick_rate"] == 0.0
        assert offered_a["offered"] == offered_b["offered"]


class TestDeaths:
    def test_wins_and_clean_quits_excluded(self, runs):
        """Otherwise the blank sentinel dominates the ranking."""
        df = A.killers(runs)
        assert "" not in set(df["killer"])
        assert df["deaths"].sum() == sum(1 for r in runs if not r.win and r.killed_by)

    def test_nemesis_ranked_first(self, runs):
        df = A.killers(runs)
        assert df.iloc[0]["killer"] == "Nemesis"
        assert df.iloc[0]["deaths"] == 3

    def test_shares_sum_to_100(self, runs):
        df = A.killers(runs)
        assert df["share"].sum() == pytest.approx(100.0, abs=0.5)

    def test_act_survival_normalised_by_reach(self, runs):
        df = A.act_survival(runs)
        assert not df.empty
        assert (df["death_rate"] <= 100).all()
        assert (df["died_here"] <= df["reached"]).all()


class TestTrends:
    def test_timeline_one_row_per_run(self, runs):
        df = A.run_timeline(runs)
        assert len(df) == len(runs)
        assert set(df["result"]) <= {"Win", "Loss", "Abandoned"}

    def test_patch_versions_sorted_numerically(self, runs):
        """Lexicographic order would put v0.107 before v0.98."""
        from sts2.analytics.trends import _version_key

        assert _version_key("v0.98.3") < _version_key("v0.107.1")
        df = A.by_patch(runs)
        assert list(df["build_id"]) == ["v1.0.0", "v1.1.0"]

    def test_rolling_win_rate_ends_at_cumulative(self, runs):
        df = A.rolling_win_rate(runs, window=len(runs))
        assert df.iloc[-1]["rolling_win_rate"] == pytest.approx(
            df.iloc[-1]["cumulative_win_rate"]
        )

    def test_ascension_max_is_monotonic(self, runs):
        df = A.ascension_progression(runs)
        assert list(df["max_so_far"]) == sorted(df["max_so_far"])


class TestPaths:
    def test_hp_curve_matches_run(self, runs):
        run = next(r for r in runs if r.seed == "SOLO1")
        df = A.hp_curve(run)
        assert len(df) == run.floors_reached
        assert df.iloc[-1]["current_hp"] == run.final_hp

    def test_deck_growth_ends_at_deck_size(self, runs):
        run = next(r for r in runs if r.seed == "SOLO1")
        df = A.deck_growth(run)
        assert df.iloc[-1]["deck_size"] == run.deck_size

    def test_elite_appetite_totals_all_runs(self, runs):
        assert A.elite_appetite(runs)["runs"].sum() == len(runs)

    def test_room_distribution_shares_sum_to_100(self, runs):
        assert A.room_distribution(runs)["share"].sum() == pytest.approx(100.0, abs=0.5)


class TestReconciliation:
    def test_quantifies_gap_between_sources(self, runs, progress):
        """The two sources genuinely disagree; the table must show it, not hide it."""
        df = A.source_reconciliation(runs, progress)
        ironclad = df[df["character"] == "Ironclad"].iloc[0]
        assert ironclad["history_runs"] == 4
        assert ironclad["progress_runs"] == 4
        # Characters absent from progress.save still appear, with a positive delta.
        silent = df[df["character"] == "Silent"].iloc[0]
        assert silent["history_runs"] == 4
        assert silent["progress_runs"] == 0
        assert silent["run_delta"] == 4


class TestEmptyInputs:
    """Nothing should raise on an empty history -- a new player has no runs."""

    @pytest.mark.parametrize(
        "func",
        [
            A.character_summary,
            A.run_timeline,
            A.by_patch,
            A.by_month,
            A.rolling_win_rate,
            A.killers,
            A.death_floors,
            A.act_survival,
            A.elite_appetite,
            A.rest_site_choices,
            A.room_distribution,
            A.deck_size_vs_winrate,
            A.card_impact,
            A.pick_rates,
            A.ascension_breakdown,
            A.party_size_breakdown,
            A.gold_economy,
        ],
    )
    def test_returns_empty_frame_not_exception(self, func):
        assert func([]).empty

    def test_summarise_on_empty(self):
        s = A.summarise([], None)
        assert s.total_runs == 0
        assert s.win_rate == 0.0
