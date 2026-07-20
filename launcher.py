"""Frozen-app entry point.

PyInstaller executes its entry script as ``__main__`` with no package context,
so ``sts2/__main__.py`` cannot be used directly -- its relative imports
(``from .core import ...``) raise ``ImportError: attempted relative import with
no known parent package``.

This launcher imports ``sts2`` as a real package first, which gives the
relative imports a parent to resolve against. Running ``python -m sts2`` from
source still works and does not go through here.
"""

from __future__ import annotations

import multiprocessing
import sys

from sts2.__main__ import main

if __name__ == "__main__":
    # Required before any process spawning in a frozen app; without it a child
    # process re-runs the launcher and forks endlessly.
    multiprocessing.freeze_support()
    sys.exit(main())
