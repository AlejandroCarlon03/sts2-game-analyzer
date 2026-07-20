"""Content pages for the desktop app."""

from .base import Page
from .cards import CardsPage
from .characters import CharactersPage
from .deaths import DeathsPage
from .overview import OverviewPage
from .runs import RunsPage
from .trends import TrendsPage

__all__ = [
    "CardsPage",
    "CharactersPage",
    "DeathsPage",
    "OverviewPage",
    "Page",
    "RunsPage",
    "TrendsPage",
]
