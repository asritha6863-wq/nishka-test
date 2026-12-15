"""Tasks phase 2 — repeat rules for recurring tasks (a "series" makes one task on each day it falls on).

  daily                       every day
  weekly  (interval 1 or 2)   on the chosen weekdays (0 = Monday … 6 = Sunday), every week or every other week
  monthly                     on one day of the month; 29–31 fall on the last day in shorter months
All dates are UAE calendar days, 'YYYY-MM-DD'.
"""
import calendar
from datetime import date, timedelta
from typing import Optional

PATTERNS = ("daily", "weekly", "monthly")
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _d(s: str, field: str) -> date:
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        raise ValueError(f"{field} must be a date (YYYY-MM-DD)")


def normalise(rep: dict, start: str) -> dict:
    """Check a repeat rule from the app and fill in defaults. Raises ValueError with a readable message."""
    pattern = str(rep.get("pattern") or "").strip().lower()
    interval = int(rep.get("interval") or 1)
    if pattern == "biweekly":            # older templates
        pattern, interval = "weekly", 2
    if pattern not in PATTERNS:
        raise ValueError("Repeat must be daily, weekly or monthly")
    s = _d(start, "Start date")
    out = {"pattern": pattern, "interval": 1, "weekdays": None, "day_of_month": None, "end_date": None}
    if pattern == "weekly":
        if interval not in (1, 2):
            raise ValueError("A weekly task repeats every week or every 2 weeks")
        days = sorted({int(x) for x in (rep.get("weekdays") or [s.weekday()])})
        if not days or any(x < 0 or x > 6 for x in days):
            raise ValueError("Pick at least one weekday")
        out.update(interval=interval, weekdays=days)
    if pattern == "monthly":
        dom = int(rep.get("day_of_month") or s.day)
        if not 1 <= dom <= 31:
            raise ValueError("Day of the month must be between 1 and 31")
        out["day_of_month"] = dom
    if rep.get("end_date"):
        e = _d(rep["end_date"], "End date")
        if e < s:
            raise ValueError("The end date is before the start date")
        out["end_date"] = e.isoformat()
    return out


def occurs_on(s: dict, day: str) -> bool:
    d = _d(day, "date")
    start = _d(s["start_date"], "start")
    if d < start or (s.get("end_date") and d > _d(s["end_date"], "end")):
        return False
    p = s.get("pattern")
    if p == "daily":
        return True
    if p == "weekly":
        if d.weekday() not in (s.get("weekdays") or []):
            return False
        weeks = (d - (start - timedelta(days=start.weekday()))).days // 7
        return weeks % int(s.get("interval") or 1) == 0
    if p == "monthly":
        last = calendar.monthrange(d.year, d.month)[1]
        return d.day == min(int(s.get("day_of_month") or 1), last)
    return False


def next_date(s: dict, after: str, horizon: int = 800) -> Optional[str]:
    """The first day strictly after `after` on which the series makes a task (None = it has ended)."""
    d = _d(after, "date")
    for _ in range(horizon):
        d += timedelta(days=1)
        if s.get("end_date") and d > _d(s["end_date"], "end"):
            return None
        if occurs_on(s, d.isoformat()):
            return d.isoformat()
    return None


def describe(s: dict) -> str:
    p = s.get("pattern")
    if p == "daily":
        txt = "Every day"
    elif p == "weekly":
        days = ", ".join(DAY_NAMES[x] for x in (s.get("weekdays") or []))
        txt = ("Every week" if int(s.get("interval") or 1) == 1 else "Every 2 weeks") + f" on {days}"
    elif p == "monthly":
        dom = int(s.get("day_of_month") or 1)
        txt = "Every month on the last day" if dom == 31 else f"Every month on day {dom}"
    else:
        txt = "Repeats"
    if s.get("end_date"):
        e = _d(s["end_date"], "end")
        txt += f" until {e.day:02d}/{e.month:02d}/{e.year}"
    return txt
