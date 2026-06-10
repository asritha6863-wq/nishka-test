"""
Centralised date formatting for backend exports.

User request (14/05/2026): "I want only DD/MM/YYYY across everywhere —
backend, frontend, PDF, Excel, email."

Use these helpers in every place we render a date to the user (PDF tables,
Excel cells, email bodies). Keep ISO (YYYY-MM-DD) ONLY for internal storage
and DB queries.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Union


DateLike = Union[str, date, datetime, None]

# Nishka operates only in the UAE (Asia/Dubai = UTC+4, no DST). All stored
# timestamps are UTC (BSON dates, naive ISO strings, or "+00:00" strings), so
# user-facing time MUST be converted to UAE before display.
_UAE_TZ = timezone(timedelta(hours=4))


def _to_uae(dt: datetime) -> datetime:
    """Render any datetime in UAE wall-clock. Naive datetimes are assumed UTC
    (that's how the backend stores them); offset-aware ones are converted —
    idempotent for values already in +04:00."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_UAE_TZ)


def fmt_ddmmyyyy(value: DateLike) -> str:
    """ISO date / datetime / Date → DD/MM/YYYY. Empty → ''."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    s = str(value).strip()
    if not s:
        return ""
    # Already DD/MM/YYYY → return as-is (idempotent).
    if len(s) >= 10 and s[2] == "/" and s[5] == "/":
        return s[:10]
    # YYYY-MM-DD (optionally followed by time / 'T') → flip parts.
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        try:
            return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
        except IndexError:
            return s
    # Fallback: try parsing.
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d.strftime("%d/%m/%Y")
    except ValueError:
        return s


def fmt_ddmmyyyy_hhmm(value: DateLike) -> str:
    """ISO datetime → DD/MM/YYYY HH:MM in UAE time (Asia/Dubai). Used for audit
    logs / "Generated" timestamps in PDF footers. Stored timestamps are UTC, so
    they are converted to UAE wall-clock before display."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        return _to_uae(value).strftime("%d/%m/%Y %H:%M")
    s = str(value).strip()
    if not s:
        return ""
    # Date-only string (no time component) → no time, no tz shift.
    if ":" not in s:
        return fmt_ddmmyyyy(s)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return _to_uae(dt).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return fmt_ddmmyyyy(s)


def fmt_date_range(date_from: DateLike, date_to: DateLike) -> str:
    """Two ISO dates → 'DD/MM/YYYY — DD/MM/YYYY' (or single date if equal)."""
    a = fmt_ddmmyyyy(date_from)
    b = fmt_ddmmyyyy(date_to)
    if a and b and a == b:
        return a
    if a and b:
        return f"{a} — {b}"
    return a or b
