"""pt.360 — "Books closed through <month>": every incentive month up to and including the cutoff is fully paid.
Audit top-ups read nil, Payout Sheet / employee app show the month as paid via payroll, and nothing can be
settled, un-settled or notified for those months. Stored in `incentive_books` {key: "closed_through"}."""
from datetime import datetime, timezone
from typing import Optional

from database import db

COL = "incentive_books"
KEY = "closed_through"
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def label(year: int, month: int) -> str:
    return f"{MONTHS[month]} {year}"


async def get_closed_through() -> Optional[dict]:
    doc = await db[COL].find_one({"key": KEY}, {"_id": 0})
    return doc if doc and doc.get("year") and doc.get("month") else None


def is_closed(ct: Optional[dict], year: int, month: int) -> bool:
    return bool(ct) and (int(year), int(month)) <= (int(ct["year"]), int(ct["month"]))


def info(ct: Optional[dict], year: int, month: int) -> Optional[dict]:
    """Block to attach to API responses for a closed month (None when open)."""
    if not is_closed(ct, year, month):
        return None
    through = label(int(ct["year"]), int(ct["month"]))
    return {
        "closed": True,
        "through_year": int(ct["year"]), "through_month": int(ct["month"]), "through_label": through,
        "message": f"Incentives through {through} are fully paid — no corrections due.",
        "employee_note": f"Paid in full with your {label(year, month)} salary.",
        "note": ct.get("note"), "set_by": ct.get("set_by"), "set_by_name": ct.get("set_by_name"), "set_at": ct.get("set_at"),
    }


async def closed_info(year: int, month: int) -> Optional[dict]:
    return info(await get_closed_through(), year, month)


async def set_closed_through(year: Optional[int], month: Optional[int], actor: dict, note: str = "") -> Optional[dict]:
    if not year or not month:
        await db[COL].delete_one({"key": KEY})
        return None
    doc = {"key": KEY, "year": int(year), "month": int(month), "note": (note or "").strip() or None,
           "set_by": str(actor.get("employee_id") or ""), "set_by_name": actor.get("name"), "set_at": datetime.now(timezone.utc).isoformat()}
    await db[COL].update_one({"key": KEY}, {"$set": doc}, upsert=True)
    return doc
