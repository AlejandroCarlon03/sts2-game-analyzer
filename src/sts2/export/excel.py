"""Excel export -- a multi-sheet workbook built from the analytics tables.

Lives in the shared export layer rather than in the web app so the desktop
app, the CLI and the dashboard all offer the same download. Workbooks are
written to an in-memory buffer, which is what Streamlit's download button
needs and what keeps the CLI from leaving temp files behind.
"""

from __future__ import annotations

import io
from collections.abc import Callable

import pandas as pd

from .. import analytics as A
from ..core import Progress, Run

# Excel refuses sheet names longer than 31 characters or containing []:*?/\
MAX_SHEET_NAME = 31

# Each entry is (group, sheet name, builder). The group is what the UI offers
# as a checkbox; several sheets can belong to one group so that picking
# "Cards" yields the impact table, the pick rates and the judgement view
# together rather than making the user tick three boxes.
TableBuilder = Callable[[list[Run], Progress | None], pd.DataFrame]

_TABLES: list[tuple[str, str, TableBuilder]] = [
    ("Overview", "Summary", lambda r, p: _summary_frame(r, p)),
    ("Overview", "Party Size", lambda r, p: A.party_size_breakdown(r)),
    ("Overview", "Solo vs Coop", lambda r, p: A.solo_vs_coop(r)),
    ("Characters", "Characters", lambda r, p: A.character_summary(r)),
    ("Characters", "By Ascension", lambda r, p: A.ascension_breakdown(r)),
    ("Runs", "All Runs", lambda r, p: _runs_frame(r)),
    ("Cards", "Card Impact", lambda r, p: A.card_impact(r)),
    ("Cards", "Card Pick Rates", lambda r, p: A.pick_rates(r)),
    ("Cards", "Card Judgement", lambda r, p: A.pick_vs_impact(r)),
    ("Cards", "Deck Size", lambda r, p: A.deck_size_vs_winrate(r)),
    ("Trends", "By Patch", lambda r, p: A.by_patch(r)),
    ("Trends", "By Month", lambda r, p: A.by_month(r)),
    ("Trends", "Rolling Win Rate", lambda r, p: A.rolling_win_rate(r)),
    ("Trends", "Ascension Progress", lambda r, p: A.ascension_progression(r)),
    ("Deaths", "Killers", lambda r, p: A.killers(r, top=200)),
    ("Deaths", "Death Floors", lambda r, p: A.death_floors(r)),
    ("Deaths", "Act Survival", lambda r, p: A.act_survival(r)),
    ("Deaths", "Deaths By Character", lambda r, p: A.deadliest_by_character(r)),
    ("Routing", "Elites", lambda r, p: A.elite_appetite(r)),
    ("Routing", "Rest Sites", lambda r, p: A.rest_site_choices(r)),
    ("Routing", "Rooms", lambda r, p: A.room_distribution(r)),
    ("Routing", "Gold Economy", lambda r, p: A.gold_economy(r)),
    ("Lifetime (progress.save)", "Ancient Matchups",
     lambda r, p: A.ancient_matchups(p) if p else pd.DataFrame()),
    ("Lifetime (progress.save)", "Source Reconciliation",
     lambda r, p: A.source_reconciliation(r, p) if p else pd.DataFrame()),
]


def export_groups() -> list[str]:
    """Group names the UI can offer, in a sensible presentation order."""
    seen: list[str] = []
    for group, _, _ in _TABLES:
        if group not in seen:
            seen.append(group)
    return seen


def sheets_in_group(group: str) -> list[str]:
    return [sheet for g, sheet, _ in _TABLES if g == group]


def _summary_frame(runs: list[Run], progress: Progress | None) -> pd.DataFrame:
    """The headline metrics as a two-column key/value sheet."""
    s = A.summarise(runs, progress)
    return pd.DataFrame(
        [
            ("Total runs", s.total_runs),
            ("Wins", s.wins),
            ("Losses", s.losses),
            ("Abandoned", s.abandoned),
            ("Win rate %", s.win_rate),
            ("Win rate 95% CI low", s.ci_low),
            ("Win rate 95% CI high", s.ci_high),
            ("Solo runs", s.solo_runs),
            ("Solo win rate %", s.solo_win_rate),
            ("Co-op runs", s.coop_runs),
            ("Co-op win rate %", s.coop_win_rate),
            ("Best ascension", s.best_ascension),
            ("Unique cards seen", s.unique_cards_seen),
            ("Total playtime (s)", s.total_playtime),
            ("Floors climbed", s.floors_climbed),
        ],
        columns=["Metric", "Value"],
    )


def _runs_frame(runs: list[Run]) -> pd.DataFrame:
    """The run list, without the columns that only matter in-app."""
    df = A.run_timeline(runs)
    if df.empty:
        return df
    return df.drop(columns=[c for c in ("path", "index", "timestamp") if c in df.columns])


def _excel_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Strip timezones from datetime columns.

    The analytics layer returns UTC-aware timestamps, which is right for
    display and arithmetic, but Excel has no concept of an offset and pandas
    refuses to write them. Several tables carry them -- run dates, patch
    first-played, the rolling and ascension series -- so this is applied to
    every frame rather than remembered per table. Values stay UTC; only the
    offset marker is dropped.
    """
    converted = None
    for column in df.columns:
        series = df[column]
        if isinstance(series.dtype, pd.DatetimeTZDtype):
            if converted is None:
                converted = df.copy()
            converted[column] = series.dt.tz_localize(None)
    return converted if converted is not None else df


def build_workbook(
    runs: list[Run],
    progress: Progress | None = None,
    groups: list[str] | None = None,
) -> bytes:
    """Build an .xlsx workbook containing the selected groups.

    Returns the raw bytes so callers can stream it to a download or write it
    to disk. Empty tables are skipped rather than producing blank sheets, and
    a workbook with no content at all still gets one sheet explaining why --
    Excel cannot open a workbook with zero worksheets.
    """
    chosen = set(groups) if groups else set(export_groups())
    buffer = io.BytesIO()

    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        book = writer.book
        header_fmt = book.add_format(
            {
                "bold": True,
                "bg_color": "#2A2030",
                "font_color": "#E8E0D0",
                "border": 1,
                "border_color": "#4A3A5A",
                "align": "left",
                "valign": "vcenter",
            }
        )

        written = 0
        for group, sheet, builder in _TABLES:
            if group not in chosen:
                continue
            try:
                df = builder(runs, progress)
            except Exception:  # noqa: BLE001 - one bad table must not sink the export
                continue
            if df is None or df.empty:
                continue

            df = _excel_safe(df)
            name = sheet[:MAX_SHEET_NAME]
            df.to_excel(writer, sheet_name=name, index=False, startrow=1, header=False)
            worksheet = writer.sheets[name]

            for col, header in enumerate(df.columns):
                worksheet.write(0, col, str(header).replace("_", " ").title(), header_fmt)
                # Size each column to the wider of its header and its values.
                longest = max(
                    [len(str(header))] + [len(str(v)) for v in df[header].head(200)]
                )
                worksheet.set_column(col, col, min(max(longest + 2, 10), 42))

            worksheet.freeze_panes(1, 0)
            worksheet.autofilter(0, 0, len(df), max(len(df.columns) - 1, 0))
            written += 1

        if written == 0:
            placeholder = book.add_worksheet("No Data")
            placeholder.write(0, 0, "No data matched the current selection or filters.")

    return buffer.getvalue()


def export_excel(
    path: str,
    runs: list[Run],
    progress: Progress | None = None,
    groups: list[str] | None = None,
) -> str:
    """Write a workbook to ``path``. Returns the path written."""
    with open(path, "wb") as fh:
        fh.write(build_workbook(runs, progress, groups))
    return path
