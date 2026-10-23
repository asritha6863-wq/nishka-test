"""pt.410 — shared period maths for Ask Nishka: resolve the asked window, clip it to today ("till-date"),
derive the comparison window (last month / last year / previous period) and growth %."""
import calendar
import re
from datetime import date, datetime, timedelta
from typing import Dict, Optional, Tuple

MONTHS = ["", "January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _disp(s: str) -> str:
    return _d(s).strftime("%d/%m/%Y")


def resolve_period(spec: dict, now: datetime) -> Tuple[str, str, str, str]:
    """-> (date_from, date_to, label, kind) with kind ∈ day | month | year | range.
    Windows that run past today are clipped to today and labelled 'till-date'."""
    today = now.date()
    df, dt = spec.get("date_from"), spec.get("date_to")
    if isinstance(df, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", df):
        dt = dt if isinstance(dt, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", dt) else df
        if dt < df:
            df, dt = dt, df
        if df == dt:
            return df, dt, _disp(df), "day"
        kind = "range"
        label = f"{_disp(df)} – {_disp(dt)}"
    else:
        ref = (spec.get("date_ref") or "").strip().lower()
        if ref in ("today", "yesterday") or re.match(r"^\d{4}-\d{2}-\d{2}$", ref):
            d = _d(ref) if re.match(r"^\d{4}-\d{2}-\d{2}$", ref) else today - timedelta(days=1 if ref == "yesterday" else 0)
            return d.isoformat(), d.isoformat(), d.strftime("%d/%m/%Y"), "day"
        year = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100 else today.year
        month = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec.get("month") <= 12 else None
        explicit_year = isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100
        if not month and ((spec.get("period") or "").lower() == "year" or (explicit_year and (spec.get("period") or "").lower() != "month")):
            df, dt, kind, label = f"{year}-01-01", f"{year}-12-31", "year", f"year {year}"
        else:
            month = month or today.month
            last = calendar.monthrange(year, month)[1]
            df, dt, kind, label = f"{year}-{month:02d}-01", f"{year}-{month:02d}-{last:02d}", "month", f"{MONTHS[month]} {year}"
    if _d(dt) > today >= _d(df):
        dt = today.isoformat()
        label += f" (till {today.strftime('%d/%m')})"
    return df, dt, label, kind


def _shift_month(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _shift_year(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + years, day=28)


def compare_window(date_from: str, date_to: str, kind: str, mode: Optional[str]) -> Optional[Tuple[str, str, str, str]]:
    """-> (prev_from, prev_to, label, mode) or None. mode: last_month | last_year | previous (auto when blank)."""
    if not mode:
        return None
    mode = str(mode).strip().lower().replace(" ", "_")
    if mode in ("yes", "true", "auto", "compare"):
        mode = {"month": "last_month", "year": "last_year", "day": "previous", "range": "previous"}[kind]
    a, b = _d(date_from), _d(date_to)
    span = (b - a).days
    if mode in ("last_year", "yoy", "previous_year"):
        pa, pb = _shift_year(a, -1), _shift_year(b, -1)
        label = "same period last year"
    elif mode in ("last_month", "mom", "previous_month"):
        pa = _shift_month(a, -1)
        pb = min(pa + timedelta(days=span), date(pa.year, pa.month, calendar.monthrange(pa.year, pa.month)[1])) if kind == "month" else _shift_month(b, -1)
        label = "same days last month" if kind == "month" and span < calendar.monthrange(a.year, a.month)[1] - 1 else "last month"
    elif mode in ("last_week", "wow", "previous_week"):
        pa, pb = a - timedelta(days=7), b - timedelta(days=7)
        label = "a week earlier"
    else:  # previous period of equal length
        if kind == "month":
            return compare_window(date_from, date_to, kind, "last_month")
        if kind == "year":
            return compare_window(date_from, date_to, kind, "last_year")
        pb = a - timedelta(days=1)
        pa = pb - timedelta(days=span)
        label = "previous day" if kind == "day" else f"previous {span + 1} days"
        mode = "previous"
    return pa.isoformat(), pb.isoformat(), f"{label} ({_disp(pa.isoformat())}" + (f" – {_disp(pb.isoformat())})" if pa != pb else ")"), mode


def growth(cur: Dict, prev: Dict, keys) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    for k in keys:
        c, p = float(cur.get(k) or 0), float(prev.get(k) or 0)
        out[k] = round((c - p) / abs(p) * 100, 1) if p else None
    return out
