"""Incentive zero-making EXEMPT barcodes — shared helper + tiny TTL cache.

A store sometimes gives a customer a "zero making" (below-cost) promotional
offer on a specific piece. For those barcodes the making_cost / stone_cost must
NOT reduce the *salesman's* incentive GP (financial fairness) — the true store
GP on the Sales Dashboard is unaffected. Barcodes are global / permanent until
removed. Managed via /api/incentive-exemptions (SuperAdmin / HR / Directors).
"""
import time
from database import db

EXEMPT_COLLECTION = "incentive_exempt_barcodes"

_cache = {"ts": 0.0, "barcodes": []}
_TTL = 30.0  # seconds


def _norm(bc) -> str:
    return str(bc or "").strip().upper()


async def get_exempt_barcodes(force: bool = False):
    """Active incentive-exempt barcodes (UPPERCASE), memoised for _TTL seconds
    to keep the hot salesperson-aggregation path cheap."""
    now = time.time()
    if not force and (now - _cache["ts"]) < _TTL:
        return _cache["barcodes"]
    rows = await db[EXEMPT_COLLECTION].find(
        {"active": {"$ne": False}}, {"_id": 0, "barcode": 1}
    ).to_list(None)
    bc = sorted({_norm(r.get("barcode")) for r in rows if r.get("barcode")})
    _cache["ts"] = now
    _cache["barcodes"] = bc
    return bc


def bump_exempt_cache():
    """Invalidate the cache immediately after an add/remove so the next
    aggregation picks up the change without waiting for the TTL."""
    _cache["ts"] = 0.0
