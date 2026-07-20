"""PySide6 desktop frontend.

Imports PySide6 at module level, so nothing in :mod:`sts2.core` or
:mod:`sts2.analytics` may import from here.
"""

from .app import MainWindow, run_app

__all__ = ["MainWindow", "run_app"]
