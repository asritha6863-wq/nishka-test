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


SALES_COLLECTION = "sales_invoices"


async def incentive_gp_expr(from_date: str, to_date: str):
    """SINGLE SOURCE OF TRUTH for a salesperson's GP in a period: the guarded
    (implausible-GP ceiling, gp_trusted honoured) salesman-incentive expression
    with exempt / zero-making protection and returned-piece netting. Every
    per-salesperson surface (staff card, leaderboard, Performance Review, Payout
    Sheet, Incentive Audit, trends, target suggestions) MUST sum this expression
    so the figures can never drift again."""
    from helpers.gp_expr import build_incentive_gp_expr
    return build_incentive_gp_expr(
        await get_exempt_barcodes(), await get_zero_making_threshold(),
        await get_returned_barcodes(from_date, to_date),
    )


async def get_returned_barcodes(from_date: str, to_date: str):
    """Distinct barcodes that have a sales-RETURN line within [from_date, to_date]
    (inclusive, YYYY-MM-DD strings). Zero-making incentive protection is stripped
    for these barcodes so a returned promo piece nets to its TRUE economic GP
    (2026-06 user policy). Returns the RAW stored barcode values (already
    uppercase in this dataset) so they match `$barcode` exactly in aggregations.
    Returns are rare (~150/month) so the resulting `$in` list stays small."""
    if not (from_date and to_date):
        return []
    bcs = await db[SALES_COLLECTION].distinct(
        "barcode", {"is_return": True, "date": {"$gte": from_date, "$lte": to_date}}
    )
    return [b for b in bcs if b]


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
