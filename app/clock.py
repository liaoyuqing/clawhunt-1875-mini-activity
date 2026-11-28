"""Reference date used by every period calculation.

The panel is evaluated against a single "today" so that a request and the tests
that reproduce it share one anchor. Tests override the dependency.
"""
from __future__ import annotations

from datetime import date


def today() -> date:
    return date.today()
