"""Incentive zero-making EXEMPT barcodes — shared helper + tiny TTL cache.

A store sometimes gives a customer a "zero making" (below-cost) promotional
offer on a specific piece. For those barcodes the making_cost / stone_cost must
NOT reduce the *salesman's* incentive GP (financial fairness) — the true store
GP on the Sales Dashboard is unaffected. Barcodes are global / permanent until
removed. Managed via /api/incentive-exemptions (SuperAdmin / HR / Directors).
"""
import time
from datetime import datetime, timezone
from database import db

EXEMPT_COLLECTION = "incentive_exempt_barcodes"
CONFIG_COLLECTION = "incentive_exempt_config"
DEFAULT_ZERO_MAKING_THRESHOLD = 90.0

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


# ---- Editable auto-detection threshold (making-discount %) ----
_cfg_cache = {"ts": 0.0, "pct": None}


async def get_zero_making_threshold(force: bool = False) -> float:
    """Making-discount % at/above which a gold piece is auto-DETECTED as a
    zero-making promotion (visibility only — the manual exempt list still
    governs incentive-GP protection). Default 90%. Memoised for _TTL seconds."""
    now = time.time()
    if not force and _cfg_cache["pct"] is not None and (now - _cfg_cache["ts"]) < _TTL:
        return _cfg_cache["pct"]
    doc = await db[CONFIG_COLLECTION].find_one({"_id": "config"})
    pct = DEFAULT_ZERO_MAKING_THRESHOLD
    if doc and doc.get("zero_making_threshold_pct") is not None:
        try:
            pct = float(doc["zero_making_threshold_pct"])
        except (TypeError, ValueError):
            pct = DEFAULT_ZERO_MAKING_THRESHOLD
    _cfg_cache["ts"] = now
    _cfg_cache["pct"] = pct
    return pct


async def set_zero_making_threshold(pct: float, by: str = "") -> float:
    pct = max(0.0, min(100.0, float(pct)))
    await db[CONFIG_COLLECTION].update_one(
        {"_id": "config"},
        {"$set": {"zero_making_threshold_pct": pct,
                  "updated_at": datetime.now(timezone.utc).isoformat(),
                  "updated_by": str(by)}},
        upsert=True,
    )
    _cfg_cache["ts"] = 0.0
    _cfg_cache["pct"] = None
    return pct
