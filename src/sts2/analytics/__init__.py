"""Analysis over parsed save data.

Every function here is pure: it takes parsed models from :mod:`sts2.core` and
returns a pandas DataFrame or a small dataclass. Nothing prints, nothing reads
files, nothing touches a UI toolkit -- which is what lets the desktop app and
the Streamlit dashboard share this layer unchanged.
"""

from .cards import card_impact, deck_size_vs_winrate, pick_rates, pick_vs_impact
from .characters import (
    ascension_breakdown,
    badges,
    character_ancients,
    character_summary,
    hardest_encounters,
)
from .deaths import (
    act_survival,
    deadliest_by_character,
    death_floors,
    hp_at_death,
    killers,
    win_rate_by_floors_reached,
)
from .overview import (
    Summary,
    ancient_matchups,
    discovery_progress,
    party_size_breakdown,
    solo_vs_coop,
    source_reconciliation,
    summarise,
)
from .paths import (
    deck_growth,
    elite_appetite,
    gold_economy,
    hp_curve,
    rest_site_choices,
    room_distribution,
)
from .stats import (
    MIN_SAMPLE,
    Interval,
    fmt_time,
    safe_rate,
    wilson_diff_significant,
    wilson_interval,
)
from .trends import (
    ascension_progression,
    by_month,
    by_patch,
    rolling_win_rate,
    run_timeline,
)

__all__ = [
    "MIN_SAMPLE",
    "Interval",
    "Summary",
    "act_survival",
    "ancient_matchups",
    "ascension_breakdown",
    "ascension_progression",
    "badges",
    "by_month",
    "by_patch",
    "card_impact",
    "character_ancients",
    "character_summary",
    "deadliest_by_character",
    "death_floors",
    "deck_growth",
    "deck_size_vs_winrate",
    "discovery_progress",
    "elite_appetite",
    "fmt_time",
    "gold_economy",
    "hardest_encounters",
    "hp_at_death",
    "hp_curve",
    "killers",
    "party_size_breakdown",
    "pick_rates",
    "pick_vs_impact",
    "rest_site_choices",
    "rolling_win_rate",
    "room_distribution",
    "run_timeline",
    "safe_rate",
    "solo_vs_coop",
    "source_reconciliation",
    "summarise",
    "wilson_diff_significant",
    "wilson_interval",
    "win_rate_by_floors_reached",
]
