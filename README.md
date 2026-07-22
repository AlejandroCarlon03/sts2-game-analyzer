# STS2 Analyzer

[![CI](https://github.com/AlejandroCarlon03/sts2-game-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/AlejandroCarlon03/sts2-game-analyzer/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/AlejandroCarlon03/sts2-game-analyzer?include_prereleases&label=download)](https://github.com/AlejandroCarlon03/sts2-game-analyzer/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[▶ Live demo](https://sts2-analyzer.streamlit.app)** — the web dashboard on a
bundled synthetic dataset, no install needed.

A desktop analytics application for *Slay the Spire 2* save data. It parses the
game's per-run telemetry and answers questions the in-game statistics screen
cannot: which cards actually correlate with winning, where runs tend to end, and
whether performance is improving once the rising difficulty is accounted for.

Ships as a single double-clickable `STS2Analyzer.exe` — no Python required.

![Overview](docs/screenshots/overview.png)

---

## What it does

| | |
|---|---|
| **Overview** | Lifetime record with confidence intervals, party-size breakdown, per-character win rates, and a reconciliation of the two disagreeing data sources. |
| **Characters** | Per-character detail: ascension breakdown, ancient matchups, hardest encounters, badges. |
| **Runs** | Filterable browser over every run. Open one for a floor-by-floor HP and gold timeline with elite/boss/shop markers, deck growth, and the final deck. |
| **Cards** | Win-rate impact per card against a matched baseline, with Wilson confidence intervals, plus real reward-screen pick rates and the gap between the two. |
| **Trends** | Rolling and cumulative win rate, ascension progression, and performance per game patch. |
| **Deaths** | What ends runs, at which floor and act, and the routing decisions around it. |
| **Export** | Any combination of the above to a multi-sheet `.xlsx` workbook, honouring the filters currently applied. |

![Run detail](docs/screenshots/run_detail.png)

The same engine also drives a Streamlit dashboard, with page navigation,
filters and the Excel export gathered in the sidebar:

![Web dashboard](docs/screenshots/web-overview.png)

---

## Install and run

**Just the app:** download `STS2Analyzer.exe` and double-click it. It finds your
save data automatically; if it can't, use *Choose folder…* to point it at a
`saves` directory.

**From source:**

```bash
git clone <repo> && cd ParseSTS2Data
python -m venv .venv && .venv\Scripts\activate
pip install -e .[dev,web]

python -m sts2                   # desktop app
python -m sts2 --cli             # console report
python -m sts2 --export out/     # CSV export
streamlit run web/streamlit_app.py   # web dashboard
```

The web dashboard's sidebar carries page navigation, the character and mode
filters, and an **Export to Excel** panel that writes any combination of the
data sets to one multi-sheet workbook, reflecting whatever filters are applied.
The selected page is mirrored into the query string, so `?page=Cards` links
straight to a page.

Without any save data (or with `STS2_DEMO=1` set), the web dashboard falls
back to a bundled synthetic dataset — the same mode the
[live demo](https://sts2-analyzer.streamlit.app) runs in.

**Regenerate the screenshots:**

```bash
python tools/make_icon.py            # assets/icon.ico
python tools/make_screenshots.py     # docs/screenshots/*.png   (desktop app)
python tools/make_web_screenshots.py # docs/screenshots/web-*.png (dashboard)
```

Both screenshot tools redact the Steam ID and absolute save path before
capturing — these images ship in a public repository. The web tool starts the
dashboard on a free port, drives it through `?page=`, and shuts it down again;
it renders with QtWebEngine, which already ships inside PySide6, so it needs no
browser-automation stack.

**Build the executable:**

```powershell
.\build.ps1
```

Produces `dist\STS2Analyzer.exe` (~98 MB, cold start ~4 s).

---

## Architecture

One analytics engine, two frontends. `core` and `analytics` import neither
PySide6 nor Streamlit, which is what lets the desktop app and the web dashboard
share every calculation instead of reimplementing it twice.

```
                    ┌──────────────┐   ┌──────────────────┐
                    │ progress.save│   │ history/*.run    │
                    │  (lifetime)  │   │  (145 files)     │
                    └──────┬───────┘   └────────┬─────────┘
                           └────────┬───────────┘
                                    ▼
                        ┌───────────────────────┐
                        │ core/                 │  discovery · models
                        │  parse + cache        │  parsers  · SQLite cache
                        └───────────┬───────────┘
                                    ▼
                        ┌───────────────────────┐
                        │ analytics/            │  pure functions
                        │  → pandas DataFrames  │  no I/O, no UI
                        └───────────┬───────────┘
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
            ┌──────────────┐ ┌────────────────┐ ┌──────────────┐
            │ ui/ PySide6  │ │ export/        │ │ web/         │
            │ desktop app  │ │ xlsx·CSV·text  │ │ Streamlit    │
            └──────────────┘ └────────────────┘ └──────────────┘
```

```
src/sts2/
├── core/        discovery.py  models.py  progress.py  runs.py  cache.py
├── analytics/   stats.py  overview.py  characters.py  cards.py
│                trends.py  deaths.py  paths.py
├── ui/          app.py  theme.py  widgets.py  loader.py  pages/
└── export/      report.py  csv_export.py  excel.py
```

---

## Two problems worth describing

### Multiplayer runs break the obvious parse

Most of the save history is co-op — 82 of 145 runs have between two and six
players — and `players[0]` is **not** the local player in 31 of them. Worse,
each map point stores a `player_stats` entry for *every* participant, so 57% of
those records belong to other people.

Reading the file naively produces statistics that silently blend your friends'
characters and HP curves into your own. Resolving the local player is a
two-part rule, because singleplayer runs record the sentinel ID `1` rather than
a Steam ID:

```python
def resolve_local_player(d, steam_id):
    for p in d.get("players") or []:
        if p.get("id") == steam_id:
            return p
    # Solo runs use a sentinel, not a Steam ID -- but accepting *any* lone
    # player would adopt a friend's run as your own.
    if len(players) == 1 and (players[0].get("id") == SOLO_PLAYER_ID or not steam_id):
        return players[0]
    return None
```

Every floor snapshot is then filtered by that player's ID. The correction moves
the character distribution substantially — Necrobinder from 41 runs to 57,
Regent from 27 to 19 — and it is the difference between an HP curve that means
something and one that interleaves four people.

### Small samples make raw win rates useless

A card that appears in four runs and wins three shows 75%, which is noise. Two
corrections are applied throughout:

**Confidence intervals.** Every rate carries a 95% Wilson score interval, and
rankings sort by the interval's *lower bound*. Wilson rather than the normal
approximation because the latter collapses to zero width at 0% and 100% —
losing all six runs would otherwise claim perfect certainty.

**Matched baselines.** Cards are character-locked, so comparing a card's runs
against *all* runs mostly measures which character is strongest. A Regent card
would look weak purely because Regent wins 21% overall. Each card's baseline is
therefore restricted to runs of the characters that card actually appears with.

The result stays correlational, and the UI says so: a card in winning decks may
be helping, or may simply be one you tend to be offered in runs that were
already going well. Survivorship effects are called out where they bite —
runs that end on floor 4 never had the chance to fight five elites, which flatters
the elite-count chart.

---

## Notable findings from the reference save

| Finding | Numbers |
|---|---|
| Co-op outperforms solo | 42.7% over 82 runs vs 31.7% over 63 |
| Four-player parties do best | 60.0% over 35 runs |
| Elite count tracks winning hard | 0 elites → 0%; 5 elites → 68.2% |
| Win rate falls as ascension climbs | 46.3% in month 1 at A1 avg → 26.7% by month 4 at A6 avg |
| The two data sources disagree | Run history holds 9 more runs than `progress.save` |

---

## Testing

```bash
pytest            # 104 tests
ruff check src    # lint
```

Tests run against synthetic saves built in `tests/conftest.py`, not real files
— real saves contain Steam IDs and can't be committed, and a suite that only
passes on one machine isn't a suite. The fixtures deliberately reproduce the
awkward cases: co-op runs with the local player out of position, the solo
sentinel ID, both schema versions (8 and 9), `.run.backup` twins that must be
ignored, and decoy `player_stats` carrying impossible values so a filtering
regression fails loudly.

---

## Implementation notes

- **Caching.** Run files are immutable once written, so parsed runs are cached in
  SQLite keyed on `(path, mtime, size, parser_version)`. Cold parse ~0.16 s,
  warm ~0.04 s.
- **Threading.** Parsing runs on a `QThread` worker reporting progress by signal;
  the UI thread never blocks.
- **Schema tolerance.** Every field is read with `.get()` and a default. Run files
  span schema versions 8 and 9 and eight game builds; an unknown version logs a
  warning and degrades the affected metric rather than crashing.
- **Portability.** Save location is discovered by globbing
  `%APPDATA%\SlayTheSpire2\*\*\*\saves`, handling multiple Steam accounts and
  profiles, with a folder picker as fallback. No paths or IDs are hardcoded.
- **Binary size.** The spec excludes the Streamlit/Plotly stack and ~30 unused Qt
  modules; without those exclusions the one-file build exceeds 300 MB.

## Licence

MIT. Not affiliated with Mega Crit.
