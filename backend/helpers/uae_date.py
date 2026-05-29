"""UAE Business Day helpers.

Nishka operates in UAE (UTC+4). All "today / yesterday" business logic must
be anchored to **UAE local midnight**, not UTC midnight. If we compare
against UTC midnight, a task completed at 11 PM UAE (7 PM UTC) reads as
"yesterday" until 4 AM UAE (= UTC midnight) the next day — that's the bug
the user reported as "daily task is not repeating".

This module gives every caller a single source of truth so the
inconsistency between `sops.py` and `tasks.py` can't drift again.
"""
from datetime import datetime, timedelta, timezone

UAE_TZ = timezone(timedelta(hours=4))


def uae_now() -> datetime:
    """Current wall-clock time in UAE (tz-aware)."""
    return datetime.now(UAE_TZ)


def uae_day_start_utc(now: datetime | None = None) -> datetime:
    """Return today's UAE-midnight as a UTC-aware datetime.

    Use this as the `$gte` boundary when querying Mongo for "completed
    today" — Mongo stores BSON UTC dates, so comparing against UAE
    midnight expressed in UTC keeps the comparison correct regardless of
    when the server is queried.
    """
    base = (now.astimezone(UAE_TZ) if now and now.tzinfo else uae_now())
    uae_midnight = base.replace(hour=0, minute=0, second=0, microsecond=0)
    return uae_midnight.astimezone(timezone.utc)


def uae_day_end_utc(now: datetime | None = None) -> datetime:
    """End of the current UAE business day (next UAE midnight) in UTC."""
    return uae_day_start_utc(now) + timedelta(days=1)


def uae_today_iso() -> str:
    """Today's date in UAE (YYYY-MM-DD)."""
    return uae_now().date().isoformat()
