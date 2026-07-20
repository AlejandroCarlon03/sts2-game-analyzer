"""STS2 Analyzer -- analytics engine for Slay the Spire 2 save data.

The package is layered so that the same engine drives more than one frontend:

    core/       parsing and caching; no analysis, no UI
    analytics/  pure functions over parsed models, returning DataFrames
    ui/         PySide6 desktop app
    export/     CSV and standalone HTML report

``core`` and ``analytics`` must never import from ``ui`` or from Streamlit.
That constraint is what lets the desktop app and the web dashboard share
one implementation.
"""

__version__ = "1.0.0"
