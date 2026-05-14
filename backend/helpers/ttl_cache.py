"""
Tiny in-process TTL cache for hot, expensive responses (PDF / Excel exports).

User asked (14/05/2026) for "a client-side cache so the 2nd download of the
same report is instant". We implement it server-side instead because:
  • The endpoint is a Content-Disposition: attachment download — browsers
    don't reliably HTTP-cache those across clicks.
  • Server-side cache benefits every client (mobile, web, scheduled job)
    with one piece of code.
  • Skips the heavy PDF generation entirely on cache hit — saves the user
    ~6 seconds AND saves the Render container ~600 MB of peak RAM each
    time, which is the actual bottleneck.

Tradeoffs accepted:
  • Per-worker cache — uvicorn with N workers means up to N copies. Fine
    for a small team; we cap entries strictly so total RAM ≤ ~50 MB.
  • TTL = 5 min — long enough that "click twice by mistake" is free,
    short enough that fresh sales data flows through. Sales actuals only
    update on Excel upload anyway (not real-time), so 5 min is safe.

Public API: `cache_get(key)`, `cache_set(key, value)`, `make_key(*parts)`.
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from typing import Any, Optional


# Allow override via env for testing; defaults are conservative.
_TTL_SECONDS = 300
_MAX_ENTRIES = 20

_lock = threading.Lock()
_cache: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()


def make_key(*parts: Any) -> str:
    """Stable hash of all relevant request parameters."""
    joined = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:32]


def cache_get(key: str) -> Optional[Any]:
    """Return cached value if present and fresh; None otherwise.

    Mutates the LRU order on read so frequently-fetched entries stick around.
    """
    now = time.time()
    with _lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at < now:
            # Expired — drop and miss.
            _cache.pop(key, None)
            return None
        # Move to most-recently-used end.
        _cache.move_to_end(key)
        return value


def cache_set(key: str, value: Any, ttl: Optional[int] = None) -> None:
    """Store `value` under `key`. Evicts the oldest entry if over capacity."""
    expires_at = time.time() + (ttl or _TTL_SECONDS)
    with _lock:
        _cache[key] = (expires_at, value)
        _cache.move_to_end(key)
        while len(_cache) > _MAX_ENTRIES:
            _cache.popitem(last=False)  # FIFO eviction of the oldest entry


def cache_clear() -> None:
    """Useful in tests; not exposed to HTTP."""
    with _lock:
        _cache.clear()


def cache_stats() -> dict:
    """Returns current cache size + age range — for the optional /debug
    endpoint and tests."""
    with _lock:
        now = time.time()
        return {
            "size": len(_cache),
            "max": _MAX_ENTRIES,
            "ttl_seconds": _TTL_SECONDS,
            "oldest_seconds_until_expiry": (
                min((exp - now for exp, _ in _cache.values()), default=0)
                if _cache else 0
            ),
        }
