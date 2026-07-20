"""Web dashboard -- the same analytics engine, rendered with Streamlit.

The original standalone dashboard reimplemented every calculation inline and
read only ``progress.save``. This version imports :mod:`sts2.analytics`, so the
desktop app and the web view cannot drift apart, and it gains everything the
run history unlocked: per-run detail, card impact, trends and death analysis.

Run with::

    streamlit run web/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly from a checkout without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from sts2 import analytics as A  # noqa: E402
from sts2.analytics.stats import fmt_time  # noqa: E402
from sts2.core import RunCache, discover, parse_progress, profile_from_saves_dir  # noqa: E402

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

st.set_page_config(page_title="STS2 Analyzer", page_icon="⚔️", layout="wide")

st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@400;600;700&family=Crimson+Pro:wght@300;400;600&display=swap');
html, body, [class*="css"] {{ font-family: 'Crimson Pro', Georgia, serif; color: {TEXT}; }}
.stApp {{ background: {BG}; }}
h1, h2, h3 {{ font-family: 'Cinzel', serif !important; color: {GOLD} !important; }}
[data-testid="stSidebar"] {{ background: #111118; border-right: 1px solid {BORDER}; }}
[data-testid="stMetric"] {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; padding: 14px 18px;
}}
[data-testid="stMetricLabel"] {{ color: {MUTED}; font-size: .75rem; letter-spacing: .08em; }}
[data-testid="stMetricValue"] {{ font-family: 'Cinzel', serif !important; color: {TEXT}; }}
.stTabs button {{ font-family: 'Cinzel', serif; letter-spacing: .08em; color: #6A5080; }}
.stTabs button[aria-selected="true"] {{ color: {GOLD}; }}
.note {{
    background: {PANEL}; border: 1px solid {BORDER}; border-left: 3px solid {GOLD};
    border-radius: 6px; padding: 11px 15px; color: #B0A090; font-size: .88rem; line-height: 1.55;
}}
</style>
""",
    unsafe_allow_html=True,
)


def note(text: str) -> None:
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


def style(fig: go.Figure, height: int = 320) -> go.Figure:
    """Apply the shared dark theme to a Plotly figure."""
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=MUTED, family="Crimson Pro"),
        margin=dict(l=6, r=6, t=34, b=6),
        height=height,
        title_font=dict(color=GOLD, family="Cinzel", size=15),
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
    profile = (
        profile_from_saves_dir(Path(saves_dir))
        if saves_dir
        else (discover()[0] if discover() else None)
    )
    if profile is None:
        return None, None, []
    progress = parse_progress(profile.progress_path) if profile.has_progress else None
    with RunCache() as cache:
        runs = cache.load_runs(profile.run_paths, profile.steam_id)
    return profile, progress, runs


# -- sidebar ---------------------------------------------------------------

with st.sidebar:
    st.markdown("## ⚔️ STS2 Analyzer")
    profiles = discover()
    if profiles:
        labels = {p.label: str(p.saves_dir) for p in profiles}
        chosen = st.selectbox("Profile", list(labels), label_visibility="collapsed")
        saves_dir = labels[chosen]
    else:
        saves_dir = st.text_input("Path to a 'saves' folder") or None
    st.markdown("---")

profile, progress, runs = load(saves_dir)

if not runs:
    st.title("STS2 Analyzer")
    st.warning(
        "No run history found. Point the sidebar at a Slay the Spire 2 `saves` folder "
        "-- the one containing `progress.save` and a `history` subfolder."
    )
    st.stop()

with st.sidebar:
    characters = sorted({r.character_name for r in runs})
    picked = st.multiselect("Characters", characters, default=characters)
    modes = st.multiselect("Mode", ["Solo", "Co-op"], default=["Solo", "Co-op"])
    hide_abandoned = st.checkbox("Hide abandoned runs")
    st.markdown("---")
    st.caption(f"{profile.saves_dir}")

filtered = [
    r
    for r in runs
    if r.character_name in picked
    and (("Co-op" if r.is_multiplayer else "Solo") in modes)
    and not (hide_abandoned and r.was_abandoned)
]
if not filtered:
    st.warning("No runs match the current filters.")
    st.stop()

# -- header ----------------------------------------------------------------

s = A.summarise(filtered, progress)
st.title("STS2 Analyzer")

cols = st.columns(5)
cols[0].metric("Runs", f"{s.total_runs:,}", f"{s.abandoned} abandoned")
cols[1].metric("Win rate", f"{s.win_rate:.1f}%", f"95% CI {s.ci_low:.0f}-{s.ci_high:.0f}%")
cols[2].metric("Wins", s.wins, f"{s.losses} losses")
cols[3].metric("Playtime", fmt_time(s.total_playtime))
cols[4].metric("Best ascension", s.best_ascension)

note(
    "Every win rate carries a 95% Wilson confidence interval. At these sample sizes a "
    "point estimate alone is misleading -- the interval shows how far the number could "
    "still move. Rankings sort by the interval's lower bound, not the point estimate."
)

tabs = st.tabs(["OVERVIEW", "CHARACTERS", "RUNS", "CARDS", "TRENDS", "DEATHS"])

# -- overview --------------------------------------------------------------

with tabs[0]:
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
        st.plotly_chart(style(fig), use_container_width=True)
        st.dataframe(A.solo_vs_coop(filtered), use_container_width=True, hide_index=True)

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
        st.plotly_chart(style(fig), use_container_width=True)
        st.dataframe(chars, use_container_width=True, hide_index=True)

    if progress:
        st.subheader("Data source reconciliation")
        note(
            "The run history and progress.save disagree about run counts. The gap is real, "
            "not a parsing error: progress.save omits some abandoned runs and drops "
            "characters removed in later patches. Per-run figures use the history; "
            "lifetime playtime and floors come from progress.save."
        )
        st.dataframe(
            A.source_reconciliation(filtered, progress), use_container_width=True, hide_index=True
        )

# -- characters ------------------------------------------------------------

with tabs[1]:
    who = st.selectbox("Character", sorted({r.character_name for r in filtered}))
    pool = [r for r in filtered if r.character_name == who]
    row = A.character_summary(pool).iloc[0]

    cols = st.columns(5)
    cols[0].metric("Runs", int(row["runs"]))
    cols[1].metric("Win rate", f"{row['win_rate']:.1f}%",
                   f"CI {row['ci_low']:.0f}-{row['ci_high']:.0f}%")
    cols[2].metric("Max ascension", int(row["max_ascension"]))
    cols[3].metric("Avg floors", f"{row['avg_floors']:.1f}")
    cols[4].metric("Fastest win", fmt_time(int(row["fastest_win"])))

    asc = A.ascension_breakdown(pool, who)
    if not asc.empty:
        fig = px.bar(asc, x="ascension", y="win_rate",
                     color="win_rate", color_continuous_scale=[[0, RED], [0.5, GOLD], [1, GREEN]],
                     title=f"{who} win rate by ascension")
        fig.update_yaxes(range=[0, 115], ticksuffix="%", title_text="Win rate")
        st.plotly_chart(style(fig), use_container_width=True)
        st.dataframe(asc, use_container_width=True, hide_index=True)

    if progress:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Ancients")
            st.dataframe(A.character_ancients(progress, who),
                         use_container_width=True, hide_index=True)
        with c2:
            st.subheader("Hardest fights")
            st.dataframe(A.hardest_encounters(progress, who).head(20),
                         use_container_width=True, hide_index=True)

# -- runs ------------------------------------------------------------------

with tabs[2]:
    timeline = A.run_timeline(filtered)
    st.dataframe(
        timeline.drop(columns=["path", "timestamp", "index", "win"]),
        use_container_width=True,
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
                       picked_run.killed_by or None)
        cols[1].metric("Floors", picked_run.floors_reached)
        cols[2].metric("Duration", fmt_time(picked_run.run_time))
        cols[3].metric("Final deck", picked_run.deck_size)
        cols[4].metric("Elites", picked_run.elites_fought)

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
        st.plotly_chart(style(fig), use_container_width=True)

        fig = go.Figure(go.Scatter(x=curve["floor"], y=curve["current_gold"], name="Gold",
                                   line=dict(color=GOLD, width=2)))
        shops = curve[curve["room_type"] == "shop"]
        fig.add_trace(go.Scatter(x=shops["floor"], y=shops["current_gold"], mode="markers",
                                 name="Shop", marker=dict(color=BLUE, size=10)))
        fig.update_layout(title="Gold")
        st.plotly_chart(style(fig, 260), use_container_width=True)

        st.dataframe(curve, use_container_width=True, hide_index=True, height=300)

# -- cards -----------------------------------------------------------------

with tabs[3]:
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
        st.plotly_chart(style(fig, 380), use_container_width=True)
        st.dataframe(impact, use_container_width=True, hide_index=True, height=340)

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
                             use_container_width=True, hide_index=True)
            with c2:
                st.markdown("**Overrated** — taken often, but lose")
                st.dataframe(combined[combined["verdict"] == "overrated"][cols_shown].tail(12),
                             use_container_width=True, hide_index=True)

# -- trends ----------------------------------------------------------------

with tabs[4]:
    rolling = A.rolling_win_rate(filtered, 20)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=rolling["index"], y=rolling["rolling_win_rate"],
                             name="Rolling (20 runs)", line=dict(color=GOLD, width=2)))
    fig.add_trace(go.Scatter(x=rolling["index"], y=rolling["cumulative_win_rate"],
                             name="Cumulative", line=dict(color=MUTED, width=1.5)))
    fig.update_layout(title="Win rate over time")
    fig.update_yaxes(range=[0, 105], ticksuffix="%")
    st.plotly_chart(style(fig), use_container_width=True)

    asc = A.ascension_progression(filtered)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=asc["index"], y=asc["ascension"], name="Attempted",
                             line=dict(color=BLUE, width=1)))
    fig.add_trace(go.Scatter(x=asc["index"], y=asc["max_so_far"], name="Highest reached",
                             line=dict(color=GOLD, width=2)))
    fig.update_layout(title="Ascension progression")
    st.plotly_chart(style(fig, 260), use_container_width=True)
    note(
        "A falling win rate alongside a rising ascension level is expected -- the difficulty "
        "is climbing underneath it. Compare within an ascension band before concluding "
        "that play has got worse."
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("By patch")
        patches = A.by_patch(filtered)
        st.dataframe(patches, use_container_width=True, hide_index=True)
    with c2:
        st.subheader("By month")
        st.dataframe(A.by_month(filtered), use_container_width=True, hide_index=True)
    note(
        "Balance changes between patches make those figures not strictly comparable, and "
        "most patches carry few runs -- the 'reliable' column marks those meeting the "
        "minimum sample."
    )

# -- deaths ----------------------------------------------------------------

with tabs[5]:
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
        st.plotly_chart(style(fig), use_container_width=True)
        st.dataframe(killers, use_container_width=True, hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Death floors")
            st.dataframe(A.death_floors(filtered), use_container_width=True, hide_index=True)
        with c2:
            st.subheader("Act survival")
            st.dataframe(A.act_survival(filtered), use_container_width=True, hide_index=True)

    st.subheader("Elites fought vs win rate")
    elites = A.elite_appetite(filtered)
    fig = go.Figure(
        go.Bar(x=elites["elites"], y=elites["win_rate"],
               marker_color=[wr_color(v) for v in elites["win_rate"]],
               text=[f"n={n}" for n in elites["runs"]], textposition="outside")
    )
    fig.update_yaxes(range=[0, 118], ticksuffix="%", title_text="Win rate")
    st.plotly_chart(style(fig), use_container_width=True)
    note(
        "Partly survivorship: a run that dies on floor 4 never had the chance to fight five "
        "elites, so the low buckets are filled with runs that ended early for other reasons. "
        "Suggestive rather than proof that taking more elites causes wins."
    )

    st.subheader("Rest site choices")
    st.dataframe(A.rest_site_choices(filtered), use_container_width=True, hide_index=True)
