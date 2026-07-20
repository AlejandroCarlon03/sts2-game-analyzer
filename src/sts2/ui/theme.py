"""Visual design tokens and the application stylesheet.

The palette is carried over from the Streamlit dashboard so both frontends look
like one product: a near-black ground, muted purple chrome and an antique-gold
accent, with win rates coloured green/gold/red against fixed thresholds.

Fonts are resolved from whatever the system has rather than fetched from Google
Fonts as the web version does -- a frozen desktop app may well be offline, and
a blocked font request would leave the UI rendering in a default sans-serif.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

# -- palette ---------------------------------------------------------------

BG = "#0D0D12"
PANEL = "#16141E"
PANEL_ALT = "#1A1828"
BORDER = "#2A2030"
BORDER_LIT = "#3A2A50"

GOLD = "#C8A060"
GOLD_BRIGHT = "#D4AA60"
GOLD_DIM = "#A07840"

TEXT = "#E8E0D0"
TEXT_SOFT = "#C8B898"
MUTED = "#8070A0"
FAINT = "#6A5080"

GREEN = "#4CAF80"
RED = "#C05050"
BLUE = "#4090C8"
PURPLE = "#9040C8"

# Win-rate thresholds, matching the web dashboard's wr_color().
WR_GOOD = 60.0
WR_OK = 40.0

CHARACTER_COLORS: dict[str, str] = {
    "Ironclad": "#C84040",
    "Silent": "#40A870",
    "Defect": "#4090C8",
    "Necrobinder": "#9040C8",
    "Regent": "#C8A040",
    "Ryoshu": "#C87040",
}

# Categorical series colours, ordered for maximum separation.
SERIES = [GOLD, BLUE, GREEN, PURPLE, RED, "#C87040", "#60A0A0", "#A0A8C0"]


def wr_color(pct: float) -> str:
    """Colour for a win rate, on the same thresholds as the web dashboard."""
    if pct >= WR_GOOD:
        return GREEN
    if pct >= WR_OK:
        return GOLD
    return RED


def character_color(name: str) -> str:
    return CHARACTER_COLORS.get(name, MUTED)


def qcolor(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return c


# -- fonts -----------------------------------------------------------------

# Cinzel and Crimson Pro are the web dashboard's fonts; on a machine without
# them these fall back to the nearest serif rather than a system sans.
DISPLAY_STACK = ["Cinzel", "Trajan Pro", "Georgia", "Palatino Linotype", "serif"]
BODY_STACK = ["Crimson Pro", "Crimson Text", "Georgia", "Cambria", "serif"]


def _first_available(candidates: list[str]) -> str:
    families = set(QFontDatabase.families())
    for name in candidates:
        if name in families:
            return name
    return candidates[-1]


def display_font(size: int = 14, weight: QFont.Weight = QFont.Weight.Bold) -> QFont:
    """Serif display face, for headings and numbers."""
    f = QFont(_first_available(DISPLAY_STACK), size)
    f.setWeight(weight)
    return f


def body_font(size: int = 10) -> QFont:
    return QFont(_first_available(BODY_STACK), size)


# -- stylesheet ------------------------------------------------------------

STYLESHEET = f"""
QWidget {{
    background: {BG};
    color: {TEXT};
    font-family: "Crimson Pro", Georgia, serif;
    font-size: 13px;
}}

QMainWindow, QDialog {{ background: {BG}; }}

/* ---- left navigation ---- */
#NavPane {{
    background: #111118;
    border-right: 1px solid {BORDER};
}}
#NavList {{
    background: transparent;
    border: none;
    outline: none;
    padding: 6px;
}}
#NavList::item {{
    color: {FAINT};
    padding: 11px 16px;
    border-radius: 6px;
    margin: 2px 4px;
    font-size: 13px;
    letter-spacing: 1px;
}}
#NavList::item:hover {{ background: {PANEL}; color: {TEXT_SOFT}; }}
#NavList::item:selected {{
    background: {BORDER_LIT};
    color: {GOLD_BRIGHT};
    border-left: 3px solid {GOLD};
}}
#NavTitle {{
    color: {GOLD};
    font-family: "Cinzel", Georgia, serif;
    font-size: 17px;
    font-weight: bold;
    letter-spacing: 2px;
    padding: 18px 16px 6px;
}}
#NavSubtitle {{
    color: {FAINT};
    font-size: 11px;
    letter-spacing: 1px;
    padding: 0 16px 14px;
}}
#NavFooter {{
    color: #3A2A50;
    font-size: 10px;
    letter-spacing: 1px;
    padding: 10px 16px;
}}

/* ---- headings ---- */
#PageTitle {{
    color: {GOLD_BRIGHT};
    font-family: "Cinzel", Georgia, serif;
    font-size: 24px;
    font-weight: bold;
    letter-spacing: 1px;
    padding-bottom: 2px;
}}
#PageSubtitle {{
    color: {MUTED};
    font-size: 13px;
    padding-bottom: 8px;
}}
#SectionLabel {{
    color: {FAINT};
    font-family: "Cinzel", Georgia, serif;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 2px;
    padding: 14px 0 4px;
    border-bottom: 1px solid {BORDER};
}}

/* ---- metric cards ---- */
#MetricCard {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
#MetricLabel {{
    color: {MUTED};
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 2px;
}}
#MetricValue {{
    color: {TEXT};
    font-family: "Cinzel", Georgia, serif;
    font-size: 25px;
    font-weight: bold;
}}
#MetricCaption {{ color: {FAINT}; font-size: 11px; }}

/* ---- info callout ---- */
#InfoBox {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-left: 3px solid {GOLD};
    border-radius: 6px;
    padding: 11px 14px;
    color: #B0A090;
    font-size: 12px;
}}
#WarnBox {{
    background: #1E1420;
    border: 1px solid #4A2030;
    border-left: 3px solid {RED};
    border-radius: 6px;
    padding: 11px 14px;
    color: #C0A0A0;
    font-size: 12px;
}}

/* ---- tables ---- */
QTableView {{
    background: {PANEL};
    alternate-background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    gridline-color: {BORDER};
    selection-background-color: {BORDER_LIT};
    selection-color: {GOLD_BRIGHT};
    outline: none;
}}
QTableView::item {{ padding: 5px 8px; border: none; }}
QHeaderView::section {{
    background: #12101A;
    color: {FAINT};
    border: none;
    border-bottom: 1px solid {BORDER};
    border-right: 1px solid {BORDER};
    padding: 8px;
    font-family: "Cinzel", Georgia, serif;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 1px;
}}
QHeaderView::section:hover {{ color: {GOLD}; }}
QTableCornerButton::section {{ background: #12101A; border: none; }}

/* ---- inputs ---- */
QComboBox, QLineEdit, QSpinBox {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 5px;
    padding: 6px 10px;
    color: {TEXT};
    min-height: 18px;
}}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{ border-color: {BORDER_LIT}; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{ border-color: {GOLD_DIM}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {MUTED};
    margin-right: 8px;
}}
QComboBox QAbstractItemView {{
    background: {PANEL};
    border: 1px solid {BORDER};
    selection-background-color: {BORDER_LIT};
    selection-color: {GOLD_BRIGHT};
    outline: none;
}}

QPushButton {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 5px;
    padding: 7px 16px;
    color: {TEXT_SOFT};
}}
QPushButton:hover {{ background: {BORDER_LIT}; border-color: #6A4A90; color: {GOLD_BRIGHT}; }}
QPushButton:pressed {{ background: #2A1A3A; }}
QPushButton:disabled {{ color: #4A4055; border-color: #201828; }}

QCheckBox {{ color: {TEXT_SOFT}; spacing: 7px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {BORDER};
    border-radius: 3px;
    background: {PANEL};
}}
QCheckBox::indicator:checked {{ background: {GOLD_DIM}; border-color: {GOLD}; }}

/* ---- tabs ---- */
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px; top: -1px; }}
QTabBar::tab {{
    background: transparent;
    color: {FAINT};
    padding: 9px 18px;
    margin-right: 3px;
    border-bottom: 2px solid transparent;
    font-family: "Cinzel", Georgia, serif;
    font-size: 11px;
    letter-spacing: 1px;
}}
QTabBar::tab:hover {{ color: {TEXT_SOFT}; }}
QTabBar::tab:selected {{ color: {GOLD}; border-bottom: 2px solid {GOLD}; }}

/* ---- scrollbars ---- */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {BORDER}; border-radius: 5px; min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: {BORDER_LIT}; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle:horizontal {{
    background: {BORDER}; border-radius: 5px; min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{ background: {BORDER_LIT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---- progress ---- */
QProgressBar {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 5px;
    text-align: center;
    color: {TEXT_SOFT};
    height: 20px;
}}
QProgressBar::chunk {{ background: {GOLD_DIM}; border-radius: 4px; }}

QToolTip {{
    background: {PANEL};
    color: {TEXT};
    border: 1px solid {BORDER_LIT};
    padding: 5px;
}}

QSplitter::handle {{ background: {BORDER}; }}
"""
