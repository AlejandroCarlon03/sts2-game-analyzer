"""Entry point. Launches the desktop app, or prints a console report with --cli."""

from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path


def _force_utf8() -> None:
    """Make stdout accept the box-drawing characters used by the report.

    A legacy Windows console defaults to cp1252, where printing '═' or '█'
    raises UnicodeEncodeError and kills the report mid-table.
    """
    for stream in (sys.stdout, sys.stderr):
        # A frozen windowed build has no real stdout to reconfigure.
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _cli_report(saves_dir: str | None) -> int:
    """Print a text report -- the original script's behaviour, kept working."""
    _force_utf8()

    from .core import discover, parse_progress, parse_runs, profile_from_saves_dir
    from .export.report import print_report

    if saves_dir:
        profile = profile_from_saves_dir(Path(saves_dir))
    else:
        profiles = discover()
        if not profiles:
            print("No Slay the Spire 2 save data found.", file=sys.stderr)
            print(
                r"Expected under %APPDATA%\SlayTheSpire2\steam\<id>\<profile>\saves\ "
                "-- pass a path explicitly with --saves.",
                file=sys.stderr,
            )
            return 1
        profile = profiles[0]

    progress = parse_progress(profile.progress_path) if profile.has_progress else None
    runs = parse_runs(profile.run_paths, profile.steam_id)
    print_report(runs, progress, profile)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sts2",
        description="Analyse Slay the Spire 2 save data.",
    )
    parser.add_argument(
        "--cli", action="store_true", help="print a text report instead of opening the window"
    )
    parser.add_argument(
        "--saves", metavar="DIR", help="path to a 'saves' folder (default: auto-discover)"
    )
    parser.add_argument(
        "--export", metavar="DIR", help="write CSV exports to DIR and exit"
    )
    args = parser.parse_args(argv)

    if args.export:
        from .export.csv_export import export_all

        return export_all(args.export, args.saves)

    if args.cli:
        return _cli_report(args.saves)

    from .ui import run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
