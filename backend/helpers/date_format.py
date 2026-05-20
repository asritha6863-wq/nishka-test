"""Shared date-formatting helpers — single source of truth.

v213.16 (19/05/2026): Per user mandate "always DD/MM/YYYY across everywhere",
every user-facing date string in PDFs, Excels, emails, and API responses
MUST flow through one of these helpers. Internal storage (MongoDB date
keys, filenames with `YYYY-MM-DD`, ISO strings on the wire) stays as is —
those are not user-facing.

If you find yourself writing `.strftime("%m/%d/%Y")`, `.strftime("%B %Y")`,
or any other ad-hoc format in code that ends up on a director's screen,
STOP and use these helpers instead. The point is consistency: directors
should never see two different date formats in the same report.

USAGE:
    from helpers.date_format import fmt_date, fmt_date_long, fmt_range, fmt_month

    # Compact (preferred for tight cells, totals, footers):
    fmt_date(datetime(2026, 5, 19))         → "19/05/2026"

    # Long form (preferred for headlines / titles / cover pages):
    fmt_date_long(datetime(2026, 5, 19))    → "19 May 2026"

    # Date ranges (preferred for "Period: X → Y" displays):
    fmt_range("2026-05-01", "2026-05-17")   → "01/05/2026 → 17/05/2026"
    fmt_range(d1, d2, long=True)            → "01 May 2026 → 17 May 2026"

    # Month-year (preferred for monthly report covers):
    fmt_month(2026, 5)                      → "May 2026"
"""
from datetime import datetime, date
from typing import Union

DateLike = Union[datetime, date, str, None]

_MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December"]


def _to_date(v: DateLike) -> date | None:
    """Accept datetime / date / ISO string / None → return `date` or None."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).date()
        except Exception:
            try:
                return datetime.strptime(v[:10], "%Y-%m-%d").date()
            except Exception:
                return None
    return None


def fmt_date(v: DateLike) -> str:
    """`19/05/2026` — the canonical compact form. Always DD/MM/YYYY."""
    d = _to_date(v)
    return d.strftime("%d/%m/%Y") if d else ""


def fmt_date_long(v: DateLike) -> str:
    """`19 May 2026` — preferred for titles and cover pages."""
    d = _to_date(v)
    if not d:
        return ""
    return f"{d.day:02d} {_MONTH_NAMES[d.month - 1]} {d.year}"


def fmt_range(start: DateLike, end: DateLike, long: bool = False) -> str:
    """`01/05/2026 → 17/05/2026` (or long form when long=True).

    v213.40.1 (20/05/2026): when start == end we collapse the range to a
    single date string ("19/05/2026"). Showing "19/05/2026 → 19/05/2026"
    is just visual noise — a single-day range IS a single date. Caught
    by user feedback on the v213.40 PDF cover.
    """
    s_d = _to_date(start)
    e_d = _to_date(end)
    if s_d and e_d and s_d == e_d:
        return fmt_date_long(s_d) if long else fmt_date(s_d)
    s = fmt_date_long(start) if long else fmt_date(start)
    e = fmt_date_long(end) if long else fmt_date(end)
    if s and e:
        return f"{s} → {e}"
    return s or e


def fmt_month(year: int, month: int) -> str:
    """`May 2026` — keeps the period heading natural while staying day-less."""
    if not (1 <= month <= 12):
        return f"{year}"
    return f"{_MONTH_NAMES[month - 1]} {year}"
