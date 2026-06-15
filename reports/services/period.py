"""Monthly / quarterly / yearly period handling and filtering."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
KINDS = ("monthly", "quarterly", "yearly")


@dataclass(frozen=True)
class Period:
    kind: str  # monthly | quarterly | yearly
    year: int
    index: int  # month 1-12, quarter 1-4, or 0 for yearly

    @property
    def label(self) -> str:
        if self.kind == "monthly":
            return f"{MONTHS[self.index - 1]} {self.year}"
        if self.kind == "quarterly":
            return f"Q{self.index} {self.year}"
        return str(self.year)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.year}:{self.index}"

    @property
    def bounds(self) -> tuple[date, date]:
        if self.kind == "monthly":
            last = calendar.monthrange(self.year, self.index)[1]
            return date(self.year, self.index, 1), date(self.year, self.index, last)
        if self.kind == "quarterly":
            start_month = (self.index - 1) * 3 + 1
            end_month = start_month + 2
            last = calendar.monthrange(self.year, end_month)[1]
            return date(self.year, start_month, 1), date(self.year, end_month, last)
        return date(self.year, 1, 1), date(self.year, 12, 31)


def parse(kind: str, year: int, index: int) -> Period:
    kind = kind if kind in KINDS else "monthly"
    if kind == "yearly":
        index = 0
    elif kind == "quarterly":
        index = min(4, max(1, index))
    else:
        index = min(12, max(1, index))
    return Period(kind=kind, year=int(year), index=int(index))


def enumerate_for(kind: str, years: list[int]) -> list[Period]:
    """All selectable periods of ``kind`` across the given years, newest first."""
    out: list[Period] = []
    for y in sorted(years, reverse=True):
        if kind == "yearly":
            out.append(Period("yearly", y, 0))
        elif kind == "quarterly":
            out.extend(Period("quarterly", y, q) for q in range(4, 0, -1))
        else:
            out.extend(Period("monthly", y, m) for m in range(12, 0, -1))
    return out


def months_in(period: Period) -> list[tuple[date, str]]:
    """First-of-month dates and short labels spanning the period (for trend series)."""
    start, end = period.bounds
    out: list[tuple[date, str]] = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append((date(y, m, 1), f"{MONTHS[m - 1]} {str(y)[2:]}"))
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out
