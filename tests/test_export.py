"""Tests for the Excel export."""

from __future__ import annotations

import io

import openpyxl
import pandas as pd
import pytest

from sts2.export import build_workbook, export_excel, export_groups, sheets_in_group
from sts2.export.excel import _excel_safe


def sheets(payload: bytes) -> list[str]:
    return openpyxl.load_workbook(io.BytesIO(payload)).sheetnames


class TestGroups:
    def test_groups_are_unique_and_ordered(self):
        groups = export_groups()
        assert groups == list(dict.fromkeys(groups))
        assert groups[0] == "Overview"

    def test_every_group_has_sheets(self):
        for group in export_groups():
            assert sheets_in_group(group)


class TestWorkbook:
    def test_builds_a_readable_workbook(self, runs, progress):
        payload = build_workbook(runs, progress)
        assert payload[:2] == b"PK"  # xlsx is a zip
        assert len(sheets(payload)) > 5

    def test_only_requested_groups_are_included(self, runs, progress):
        names = sheets(build_workbook(runs, progress, ["Overview"]))
        assert set(names) <= set(sheets_in_group("Overview"))
        assert "Card Impact" not in names

    def test_no_groups_means_everything(self, runs, progress):
        assert len(sheets(build_workbook(runs, progress, []))) == len(
            sheets(build_workbook(runs, progress))
        )

    def test_values_survive_the_round_trip(self, runs, progress):
        book = openpyxl.load_workbook(io.BytesIO(build_workbook(runs, progress, ["Overview"])))
        summary = {
            book["Summary"].cell(r, 1).value: book["Summary"].cell(r, 2).value
            for r in range(2, book["Summary"].max_row + 1)
        }
        assert summary["Total runs"] == len(runs)
        assert summary["Wins"] == sum(r.win for r in runs)

    def test_headers_are_written_and_frozen(self, runs, progress):
        book = openpyxl.load_workbook(io.BytesIO(build_workbook(runs, progress, ["Runs"])))
        sheet = book["All Runs"]
        assert sheet.cell(1, 1).value == "Date"
        assert sheet.freeze_panes == "A2"

    def test_works_without_progress_save(self, runs):
        assert len(sheets(build_workbook(runs, None))) > 3

    def test_empty_runs_still_produces_a_valid_file(self):
        """Excel cannot open a workbook with zero worksheets."""
        payload = build_workbook([], None, ["Cards"])
        assert payload[:2] == b"PK"
        assert len(sheets(payload)) >= 1

    def test_writes_to_disk(self, runs, progress, tmp_path):
        target = tmp_path / "out.xlsx"
        export_excel(str(target), runs, progress, ["Overview"])
        assert target.is_file() and target.stat().st_size > 0
        assert sheets(target.read_bytes())


class TestExcelSafe:
    """Excel has no concept of a UTC offset and pandas refuses to write one.

    The analytics layer returns tz-aware timestamps in several tables, so this
    conversion is what keeps the export from raising ValueError.
    """

    def test_strips_timezone_but_keeps_the_instant(self):
        df = pd.DataFrame({"date": pd.to_datetime(["2026-03-05 19:09:14+00:00"])})
        out = _excel_safe(df)
        assert out["date"].dt.tz is None
        assert out["date"].iloc[0] == pd.Timestamp("2026-03-05 19:09:14")

    def test_leaves_other_columns_alone(self):
        df = pd.DataFrame({"n": [1, 2], "s": ["a", "b"]})
        pd.testing.assert_frame_equal(_excel_safe(df), df)

    def test_does_not_mutate_the_input(self):
        df = pd.DataFrame({"date": pd.to_datetime(["2026-03-05 19:09:14+00:00"])})
        _excel_safe(df)
        assert df["date"].dt.tz is not None

    @pytest.mark.parametrize("group", export_groups())
    def test_every_group_exports_without_raising(self, runs, progress, group):
        """Guards against a new tz-aware column slipping into any table."""
        assert build_workbook(runs, progress, [group])[:2] == b"PK"
