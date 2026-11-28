"""Period resolution: a period token becomes an inclusive calendar window."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90}
DEFAULT_PERIOD = "30d"
TREND_WINDOW_DAYS = 30


@dataclass(frozen=True)
class Window:
    period: str
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def resolve(period: str, today: date) -> Window:
    """Resolve a period token to an inclusive window ending on *today*."""
    from app.errors import InvalidPeriod

    if period not in PERIOD_DAYS:
        raise InvalidPeriod(period)
    span = PERIOD_DAYS[period]
    return Window(period=period, start=today - timedelta(days=span - 1), end=today)
