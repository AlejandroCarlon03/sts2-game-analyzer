"""Web dashboard -- the same analytics engine, rendered with Streamlit.

The original standalone dashboard reimplemented every calculation inline and
read only ``progress.save``. This version imports :mod:`sts2.analytics`, so the
desktop app and the web view cannot drift apart, and it gains everything the
run history unlocked: per-run detail, card impact, trends and death analysis.

Navigation is a column of sidebar buttons rather than tabs, so the page list
sits alongside the filters and the export panel instead of competing with the
page's own content for horizontal space.

Run with::

    streamlit run web/streamlit_app.py
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

# Allow running directly from a checkout without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from sts2 import analytics as A  # noqa: E402
from sts2.analytics.stats import fmt_time  # noqa: E402
from sts2.core import RunCache, discover, parse_progress, profile_from_saves_dir  # noqa: E402
from sts2.demo import demo_saves_dir  # noqa: E402
from sts2.export import build_workbook, export_groups  # noqa: E402

# The public deployment has no game installed, so discovery finds nothing and
# the app falls back to a bundled synthetic dataset. STS2_DEMO=1 forces that
# path on a machine that does have saves (useful for screenshots and testing).
FORCE_DEMO = os.environ.get("STS2_DEMO") == "1"

# Palette shared with the desktop app's theme module.
BG, PANEL, BORDER = "#0D0D12", "#16141E", "#2A2030"
GOLD, TEXT, MUTED = "#C8A060", "#E8E0D0", "#8070A0"
GREEN, RED, PURPLE, BLUE = "#4CAF80", "#C05050", "#9040C8", "#4090C8"

CHARACTER_COLORS = {
    "Ironclad": "#C84040",
    "Silent": "#40A870",
    "Defect": "#4090C8",
    "Necrobinder": "#9040C8",
    "Regent": "#C8A040",
    "Ryoshu": "#C87040",
}

PAGES = ["Overview", "Characters", "Runs", "Cards", "Trends", "Deaths"]
ALL_CHARACTERS = "All characters"
ALL_MODES = "All modes"

NAV_HEIGHT = 54
GOLD_BRIGHT = "#D4AA60"

st.set_page_config(page_title="STS2 Analyzer", page_icon="⚔️", layout="wide")

st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@400;600;700&family=Crimson+Pro:wght@300;400;600&display=swap');
html, body, [class*="css"] {{ font-family: 'Crimson Pro', Georgia, serif; color: {TEXT}; }}
.stApp {{ background: {BG}; }}
h1, h2, h3 {{ font-family: 'Cinzel', serif !important; color: {GOLD} !important; }}
[data-testid="stSidebar"] {{ background: #111118; border-right: 1px solid {BORDER}; }}

/* ---- metric cards ----
   Every card gets the same height regardless of whether it carries a caption,
   so the row reads as one band instead of a ragged skyline. */
[data-testid="stMetric"] {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 14px 18px 16px;
    min-height: 118px;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
}}
[data-testid="stMetricLabel"] {{ color: {MUTED}; font-size: .75rem; letter-spacing: .08em; }}
[data-testid="stMetricValue"] {{
    font-family: 'Cinzel', serif !important; color: {TEXT}; line-height: 1.25;
}}
/* Captions are plain context, not deltas -- kill the coloured arrow so
   "43 losses" does not render as a green improvement. */
[data-testid="stMetricDelta"] svg {{ display: none; }}
[data-testid="stMetricDelta"] {{ color: {MUTED} !important; font-size: .78rem; padding-left: 0; }}

/* ---- top navigation bar ----
   Streamlit's own header is an empty strip, so it is hidden and this bar takes
   its place: a full-width site nav above both the sidebar and the content.
   Links are plain anchors carrying ?page=, which the app already reads, so
   navigation needs no JavaScript and each page stays linkable. */
[data-testid="stHeader"] {{ display: none; }}

.st-key-topnav {{
    position: fixed;
    top: 0; left: 0; right: 0;
    height: {NAV_HEIGHT}px;
    background: #0B0B10;
    border-bottom: 1px solid {BORDER};
    align-items: center;
    gap: 2px !important;
    padding: 0 24px;
    z-index: 1000000;
    overflow-x: auto;
    overflow-y: hidden;
}}
.topnav-brand {{
    font-family: 'Cinzel', serif;
    font-size: .95rem;
    font-weight: 700;
    letter-spacing: .12em;
    color: {GOLD};
    margin-right: 20px;
    white-space: nowrap;
}}
/* Buttons styled as nav links: no chrome, underline marks the active page. */
.st-key-topnav [data-testid="stButton"] button {{
    background: transparent !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 0 !important;
    color: #B9AECB !important;
    font-family: 'Cinzel', serif;
    font-size: .78rem;
    font-weight: 600;
    letter-spacing: .10em;
    padding: 4px 13px 3px !important;
    white-space: nowrap;
    box-shadow: none !important;
}}
.st-key-topnav [data-testid="stButton"] button:hover {{
    color: {TEXT} !important;
    border-bottom-color: #4A3A6A !important;
}}
.st-key-topnav [data-testid="stButton"] button[kind="primary"] {{
    color: {GOLD_BRIGHT} !important;
    border-bottom-color: {GOLD} !important;
}}
.st-key-topnav [data-testid="stButton"] button:focus {{ box-shadow: none !important; }}

/* Push the sidebar and the content clear of the fixed bar. */
[data-testid="stSidebar"] {{ top: {NAV_HEIGHT}px !important; }}
[data-testid="stAppViewContainer"] > section > div.block-container {{
    padding-top: {NAV_HEIGHT + 20}px;
}}

/* ---- sidebar controls ---- */
[data-testid="stSidebar"] [data-testid="stSelectbox"] div[data-baseweb="select"] > div {{
    background: #16141E;
    border: 1px solid {BORDER};
    border-radius: 8px;
}}

/* Export popover trigger */
[data-testid="stSidebar"] [data-testid="stPopover"] button {{
    width: 100%;
    background: #16141E;
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: #9A8AB0;
    font-family: 'Cinzel', serif;
    font-size: .78rem;
    letter-spacing: .10em;
}}
[data-testid="stSidebar"] [data-testid="stPopover"] button:hover {{
    border-color: #4A3A6A; color: {TEXT}; background: #1C1A28;
}}

.stTabs button {{ font-family: 'Cinzel', serif; letter-spacing: .08em; color: #6A5080; }}
.stTabs button[aria-selected="true"] {{ color: {GOLD}; }}
.note {{
    background: {PANEL}; border: 1px solid {BORDER}; border-left: 3px solid {GOLD};
    border-radius: 6px; padding: 11px 15px; color: #B0A090; font-size: .88rem; line-height: 1.55;
}}
.sidebar-heading {{
    font-family: 'Cinzel', serif; font-size: .70rem; letter-spacing: .16em;
    color: #6A5080; text-transform: uppercase; margin: 1.1rem 0 .45rem;
    padding-bottom: 5px; border-bottom: 1px solid {BORDER};
}}
</style>
""",
    unsafe_allow_html=True,
)


def note(text: str) -> None:
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


def sidebar_heading(text: str) -> None:
    st.markdown(f'<div class="sidebar-heading">{text}</div>', unsafe_allow_html=True)


def top_nav(current: str) -> None:
    """Render the fixed top navigation bar.

    Real Streamlit buttons in a keyed horizontal container, positioned into the
    header strip by CSS. Plain ``<a href="?page=...">`` anchors were tried
    first and do not work: Streamlit is a single-page app, and a navigation
    that changes only the query string never reaches the server, so the link
    highlighted but the page never changed. Buttons rerun natively, and the
    query parameter is kept in step so pages stay linkable.
    """
    with st.container(key="topnav", horizontal=True, vertical_alignment="center"):
        st.markdown(
            '<span class="topnav-brand">&#9876; STS2 ANALYZER</span>',
            unsafe_allow_html=True,
        )
        for name in PAGES:
            if st.button(
                name.upper(),
                key=f"nav_{name}",
                type="primary" if name == current else "secondary",
            ):
                st.query_params["page"] = name
                st.rerun()


def style(fig: go.Figure, height: int = 320) -> go.Figure:
    """Apply the shared dark theme to a Plotly figure."""
    # Setting a title font on a figure whose title text is None makes Plotly
    # render the literal string "undefined" above the plot, so the text is
    # pinned to an explicit string. Charts that sit under an st.subheader
    # deliberately have none.
    title_text = fig.layout.title.text or ""
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=MUTED, family="Crimson Pro"),
        margin=dict(l=6, r=6, t=34 if title_text else 12, b=6),
        height=height,
        title=dict(text=title_text, font=dict(color=GOLD, family="Cinzel", size=15)),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=BORDER)
    fig.update_yaxes(gridcolor=BORDER, zeroline=False, linecolor=BORDER)
    return fig


def wr_color(pct: float) -> str:
    return GREEN if pct >= 60 else (GOLD if pct >= 40 else RED)


@st.cache_resource(show_spinner=False)
def load(saves_dir: str | None):
    """Parse a profile. Cached so Streamlit reruns do not re-read 29 MB."""
    profiles = discover()
    profile = (
        profile_from_saves_dir(Path(saves_dir))
        if saves_dir
        else (profiles[0] if profiles else None)
    )
    if profile is None:
        return None, None, []
    progress = parse_progress(profile.progress_path) if profile.has_progress else None
    with RunCache() as cache:
        runs = cache.load_runs(profile.run_paths, profile.steam_id)
    return profile, progress, runs


# --------------------------------------------------------------------------
# Sidebar: navigation, filters, export
# --------------------------------------------------------------------------

# The page comes straight from the query string, which the top nav sets. An
# unrecognised value falls back to Overview rather than erroring.
_requested = st.query_params.get("page")
page = _requested if _requested in PAGES else PAGES[0]

top_nav(page)

with st.sidebar:
    sidebar_heading("Save profile")
    profiles = [] if FORCE_DEMO else discover()
    if profiles:
        labels = {p.label: str(p.saves_dir) for p in profiles}
        chosen = st.selectbox("Profile", list(labels), label_visibility="collapsed")
        saves_dir = labels[chosen]
        using_demo = False
    else:
        manual = None if FORCE_DEMO else (st.text_input("Path to a 'saves' folder") or None)
        using_demo = manual is None
        saves_dir = manual or str(demo_saves_dir())
    if using_demo:
        st.caption("🎲 Demo data — synthetic runs, no game required.")

profile, progress, runs = load(saves_dir)

if using_demo:
    st.info(
        "**Demo mode** — no Slay the Spire 2 save data was found, so this is a "
        "bundled synthetic dataset. Install the app locally to analyze your own runs.",
        icon="🎲",
    )

if not runs:
    st.title("STS2 Analyzer")
    st.warning(
        "No run history found. Point the sidebar at a Slay the Spire 2 `saves` folder "
        "-- the one containing `progress.save` and a `history` subfolder."
    )
    st.stop()

with st.sidebar:
    sidebar_heading("Filters")

    # Single-select dropdowns defaulting to everything, rather than multiselect
    # chips: the common case is "show me all of it", and that should need no
    # interaction and take one line.
    character_options = [ALL_CHARACTERS, *sorted({r.character_name for r in runs})]
    character_choice = st.selectbox("Character", character_options, index=0)

    mode_options = [ALL_MODES, "Solo", "Co-op"]
    mode_choice = st.selectbox("Mode", mode_options, index=0)

    hide_abandoned = st.checkbox("Hide abandoned runs")

filtered = [
    r
    for r in runs
    if (character_choice == ALL_CHARACTERS or r.character_name == character_choice)
    and (
        mode_choice == ALL_MODES
        or ("Co-op" if r.is_multiplayer else "Solo") == mode_choice
    )
    and not (hide_abandoned and r.was_abandoned)
]

with st.sidebar:
    sidebar_heading("Export")
    with st.popover("⬇  EXPORT TO EXCEL", width="stretch"):
        st.markdown("**Choose what to export**")
        st.caption(
            "One sheet per table, in a single .xlsx workbook. "
            "Reflects the filters currently applied."
        )

        groups = export_groups()
        # Everything is selected by default and the user deselects what they do
        # not want. Convenience "select all" / "clear" buttons were tried first,
        # but they need st.rerun() to update the widget, and a rerun closes the
        # popover -- so the user had to reopen it just to reach the download.
        if "export_groups" not in st.session_state:
            st.session_state.export_groups = list(groups)

        picked_groups = st.multiselect(
            "Data sets",
            groups,
            key="export_groups",
            label_visibility="collapsed",
            placeholder="Choose data sets...",
        )

        if not picked_groups:
            st.info("Pick at least one data set.")
        elif not filtered:
            st.warning("No runs match the current filters.")
        else:
            stamp = datetime.now().strftime("%Y%m%d-%H%M")
            workbook = build_workbook(filtered, progress, picked_groups)
            st.download_button(
                f"Download workbook ({len(workbook) // 1024} KB)",
                data=workbook,
                file_name=f"sts2-analyzer-{stamp}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                type="primary",
            )

    st.caption(f"{len(filtered)} of {len(runs)} runs shown")
    st.caption(f"{profile.saves_dir}")

if not filtered:
    st.title("STS2 Analyzer")
    st.warning("No runs match the current filters.")
    st.stop()

# --------------------------------------------------------------------------
# Header
# --------------------------------------------------------------------------

s = A.summarise(filtered, progress)
st.title("STS2 Analyzer")

cols = st.columns(5)
cols[0].metric("Runs", f"{s.total_runs:,}", f"{s.abandoned} abandoned", delta_color="off")
cols[1].metric(
    "Win rate", f"{s.win_rate:.1f}%", f"95% CI {s.ci_low:.0f}-{s.ci_high:.0f}%",
    delta_color="off",
)
cols[2].metric("Wins", f"{s.wins}", f"{s.losses} losses", delta_color="off")
cols[3].metric("Playtime", fmt_time(s.total_playtime), f"{s.floors_climbed:,} floors",
               delta_color="off")
cols[4].metric("Best ascension", f"{s.best_ascension}", f"{s.unique_cards_seen} cards seen",
               delta_color="off")

note(
    "Every win rate carries a 95% Wilson confidence interval. At these sample sizes a "
    "point estimate alone is misleading -- the interval shows how far the number could "
    "still move. Rankings sort by the interval's lower bound, not the point estimate."
)

# --------------------------------------------------------------------------
# Overview
# --------------------------------------------------------------------------

if page == "Overview":
    left, right = st.columns(2)

    with left:
        st.subheader("Win rate by party size")
        party = A.party_size_breakdown(filtered)
        fig = go.Figure(
            go.Bar(
                x=[f"{int(n)}P" for n in party["player_count"]],
                y=party["win_rate"],
                marker_color=[wr_color(v) for v in party["win_rate"]],
                text=[f"{v:.0f}%" for v in party["win_rate"]],
                textposition="outside",
            )
        )
        fig.update_yaxes(range=[0, 115], ticksuffix="%", title_text="Win rate")
        st.plotly_chart(style(fig), width="stretch")
        st.dataframe(A.solo_vs_coop(filtered), width="stretch", hide_index=True)

    with right:
        st.subheader("Win rate by character")
        chars = A.character_summary(filtered)
        fig = go.Figure(
            go.Bar(
                x=chars["character"],
                y=chars["win_rate"],
                marker_color=[CHARACTER_COLORS.get(c, MUTED) for c in chars["character"]],
                text=[f"{v:.0f}%" for v in chars["win_rate"]],
                textposition="outside",
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=chars["ci_high"] - chars["win_rate"],
                    arrayminus=chars["win_rate"] - chars["ci_low"],
                    color=MUTED,
                ),
            )
        )
        fig.update_yaxes(range=[0, 115], ticksuffix="%", title_text="Win rate")
        st.plotly_chart(style(fig), width="stretch")
        st.dataframe(chars, width="stretch", hide_index=True)

    if progress:
        st.subheader("Data source reconciliation")
        note(
            "The run history and progress.save disagree about run counts. The gap is real, "
            "not a parsing error: progress.save omits some abandoned runs and drops "
            "characters removed in later patches. Per-run figures use the history; "
            "lifetime playtime and floors come from progress.save."
        )
        st.dataframe(
            A.source_reconciliation(filtered, progress), width="stretch",
            hide_index=True,
        )

# --------------------------------------------------------------------------
# Characters
# --------------------------------------------------------------------------

elif page == "Characters":
    available = sorted({r.character_name for r in filtered})
    who = st.selectbox("Character", available)
    pool = [r for r in filtered if r.character_name == who]
    row = A.character_summary(pool).iloc[0]

    cols = st.columns(5)
    cols[0].metric("Runs", f"{int(row['runs'])}", f"{int(row['losses'])} losses",
                   delta_color="off")
    cols[1].metric("Win rate", f"{row['win_rate']:.1f}%",
                   f"CI {row['ci_low']:.0f}-{row['ci_high']:.0f}%", delta_color="off")
    cols[2].metric("Max ascension", f"{int(row['max_ascension'])}",
                   f"avg {row['avg_ascension']:.1f}", delta_color="off")
    cols[3].metric("Avg floors", f"{row['avg_floors']:.1f}",
                   f"avg {fmt_time(int(row['avg_run_time']))}", delta_color="off")
    cols[4].metric("Fastest win", fmt_time(int(row["fastest_win"])), " ", delta_color="off")

    asc = A.ascension_breakdown(pool, who)
    if not asc.empty:
        fig = px.bar(
            asc, x="ascension", y="win_rate", color="win_rate",
            color_continuous_scale=[[0, RED], [0.5, GOLD], [1, GREEN]],
            title=f"{who} win rate by ascension",
        )
        fig.update_yaxes(range=[0, 115], ticksuffix="%", title_text="Win rate")
        st.plotly_chart(style(fig), width="stretch")
        st.dataframe(asc, width="stretch", hide_index=True)

    if progress:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Ancients")
            st.dataframe(A.character_ancients(progress, who),
                         width="stretch", hide_index=True)
        with c2:
            st.subheader("Hardest fights")
            st.dataframe(A.hardest_encounters(progress, who).head(20),
                         width="stretch", hide_index=True)

# --------------------------------------------------------------------------
# Runs
# --------------------------------------------------------------------------

elif page == "Runs":
    timeline = A.run_timeline(filtered)
    st.dataframe(
        timeline.drop(columns=["path", "timestamp", "index", "win"]),
        width="stretch",
        hide_index=True,
        height=420,
    )

    st.subheader("Run detail")
    labels = {
        f"{r.seed} · {r.character_name} · A{r.ascension} · "
        f"{'Win' if r.win else 'Loss'} · floor {r.floors_reached}": r
        for r in sorted(filtered, key=lambda r: r.start_time, reverse=True)
    }
    picked_run = labels[st.selectbox("Choose a run", list(labels), label_visibility="collapsed")]
    curve = A.hp_curve(picked_run)

    if curve.empty:
        st.info("This run has no floor snapshots -- it ended before the first map point.")
    else:
        cols = st.columns(5)
        cols[0].metric("Result", "Victory" if picked_run.win else "Defeat",
                       picked_run.killed_by or " ", delta_color="off")
        cols[1].metric("Floors", f"{picked_run.floors_reached}",
                       f"{picked_run.acts_reached} acts", delta_color="off")
        cols[2].metric("Duration", fmt_time(picked_run.run_time), picked_run.build_id,
                       delta_color="off")
        cols[3].metric("Final deck", f"{picked_run.deck_size}",
                       f"{len(picked_run.relics)} relics", delta_color="off")
        cols[4].metric("Elites", f"{picked_run.elites_fought}",
                       "Solo" if not picked_run.is_multiplayer
                       else f"{picked_run.player_count} players", delta_color="off")

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=curve["floor"], y=curve["current_hp"], name="HP",
                                 line=dict(color=GREEN, width=2)))
        fig.add_trace(go.Scatter(x=curve["floor"], y=curve["max_hp"], name="Max HP",
                                 line=dict(color=MUTED, width=1, dash="dot")))
        for room, label, col in (("elite", "Elite", RED), ("boss", "Boss", PURPLE)):
            sub = curve[curve["room_type"] == room]
            fig.add_trace(go.Scatter(x=sub["floor"], y=sub["current_hp"], mode="markers",
                                     name=label, marker=dict(color=col, size=10)))
        fig.update_layout(title="Health through the run")
        st.plotly_chart(style(fig), width="stretch")

        fig = go.Figure(go.Scatter(x=curve["floor"], y=curve["current_gold"], name="Gold",
                                   line=dict(color=GOLD, width=2)))
        shops = curve[curve["room_type"] == "shop"]
        fig.add_trace(go.Scatter(x=shops["floor"], y=shops["current_gold"], mode="markers",
                                 name="Shop", marker=dict(color=BLUE, size=10)))
        fig.update_layout(title="Gold")
        st.plotly_chart(style(fig, 260), width="stretch")

        st.dataframe(curve, width="stretch", hide_index=True, height=300)

# --------------------------------------------------------------------------
# Cards
# --------------------------------------------------------------------------

elif page == "Cards":
    min_n = st.slider("Minimum appearances", 2, 30, 5)
    impact = A.card_impact(filtered, min_n)

    if impact.empty:
        st.info(f"No card appears in at least {min_n} runs. Lower the threshold.")
    else:
        note(
            "Each card's win rate is compared against a baseline of runs with the same "
            "characters that did not include it. Cards are character-locked, so comparing "
            "against all runs would mostly measure which character is strongest. "
            "This is correlation only: a card in winning decks may be helping, or may "
            "simply be one offered in runs that were already going well."
        )
        top = impact.head(15)
        fig = go.Figure(
            go.Bar(
                x=top["card"], y=top["wr_with"],
                marker_color=[wr_color(v) for v in top["wr_with"]],
                error_y=dict(type="data", symmetric=False,
                             array=top["ci_high"] - top["wr_with"],
                             arrayminus=top["wr_with"] - top["ci_low"], color=MUTED),
                text=[f"n={n}" for n in top["runs_with"]], textposition="outside",
            )
        )
        fig.update_layout(title="Strongest cards, with 95% confidence intervals")
        fig.update_yaxes(range=[0, 118], ticksuffix="%", title_text="Win rate")
        st.plotly_chart(style(fig, 380), width="stretch")
        st.dataframe(impact, width="stretch", hide_index=True, height=340)

        combined = A.pick_vs_impact(filtered, min_n)
        if not combined.empty:
            st.subheader("Judgement")
            note(
                "The useful rows are the disagreements: cards usually skipped that correlate "
                "with winning, and cards usually taken that correlate with losing."
            )
            c1, c2 = st.columns(2)
            cols_shown = ["card", "characters", "runs_with", "wr_with",
                          "wr_without", "delta", "pick_rate"]
            with c1:
                st.markdown("**Underrated** — skipped often, but win")
                st.dataframe(combined[combined["verdict"] == "underrated"][cols_shown].head(12),
                             width="stretch", hide_index=True)
            with c2:
                st.markdown("**Overrated** — taken often, but lose")
                st.dataframe(combined[combined["verdict"] == "overrated"][cols_shown].tail(12),
                             width="stretch", hide_index=True)

# --------------------------------------------------------------------------
# Trends
# --------------------------------------------------------------------------

elif page == "Trends":
    rolling = A.rolling_win_rate(filtered, 20)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=rolling["index"], y=rolling["rolling_win_rate"],
                             name="Rolling (20 runs)", line=dict(color=GOLD, width=2)))
    fig.add_trace(go.Scatter(x=rolling["index"], y=rolling["cumulative_win_rate"],
                             name="Cumulative", line=dict(color=MUTED, width=1.5)))
    fig.update_layout(title="Win rate over time")
    fig.update_yaxes(range=[0, 105], ticksuffix="%", title_text="Win rate")
    st.plotly_chart(style(fig), width="stretch")

    asc = A.ascension_progression(filtered)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=asc["index"], y=asc["ascension"], name="Attempted",
                             line=dict(color=BLUE, width=1)))
    fig.add_trace(go.Scatter(x=asc["index"], y=asc["max_so_far"], name="Highest reached",
                             line=dict(color=GOLD, width=2)))
    fig.update_layout(title="Ascension progression")
    fig.update_yaxes(title_text="Ascension")
    st.plotly_chart(style(fig, 260), width="stretch")
    note(
        "A falling win rate alongside a rising ascension level is expected -- the difficulty "
        "is climbing underneath it. Compare within an ascension band before concluding "
        "that play has got worse."
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("By patch")
        st.dataframe(A.by_patch(filtered), width="stretch", hide_index=True)
    with c2:
        st.subheader("By month")
        st.dataframe(A.by_month(filtered), width="stretch", hide_index=True)
    note(
        "Balance changes between patches make those figures not strictly comparable, and "
        "most patches carry few runs -- the 'reliable' column marks those meeting the "
        "minimum sample."
    )

# --------------------------------------------------------------------------
# Deaths
# --------------------------------------------------------------------------

elif page == "Deaths":
    killers = A.killers(filtered, 15)
    if killers.empty:
        st.info("No recorded deaths in the current selection.")
    else:
        note(
            "Wins and clean quits record no killer and are excluded, otherwise the blank "
            "sentinel would top the list. Shares are percentages of deaths, not of all runs."
        )
        fig = px.bar(killers, x="killer", y="deaths", title="What ends runs")
        fig.update_traces(marker_color=RED)
        st.plotly_chart(style(fig), width="stretch")
        st.dataframe(killers, width="stretch", hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Death floors")
            st.dataframe(A.death_floors(filtered), width="stretch", hide_index=True)
        with c2:
            st.subheader("Act survival")
            st.dataframe(A.act_survival(filtered), width="stretch", hide_index=True)

    st.subheader("Elites fought vs win rate")
    elites = A.elite_appetite(filtered)
    fig = go.Figure(
        go.Bar(x=elites["elites"], y=elites["win_rate"],
               marker_color=[wr_color(v) for v in elites["win_rate"]],
               text=[f"n={n}" for n in elites["runs"]], textposition="outside")
    )
    fig.update_yaxes(range=[0, 118], ticksuffix="%", title_text="Win rate")
    st.plotly_chart(style(fig), width="stretch")
    note(
        "Partly survivorship: a run that dies on floor 4 never had the chance to fight five "
        "elites, so the low buckets are filled with runs that ended early for other reasons. "
        "Suggestive rather than proof that taking more elites causes wins."
    )

    st.subheader("Rest site choices")
    st.dataframe(A.rest_site_choices(filtered), width="stretch", hide_index=True)
