"""pt.617 — Download Log (admin portal): who downloaded which attendance file and when. Rows are written by helpers/download_log.py."""
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query, Request

from database import db
from helpers.download_log import COL, KINDS
from helpers.session_auth import require_admin

router = APIRouter(prefix="/api/download-log", tags=["Download Log"])


@router.get("")
async def list_downloads(request: Request, days: int = Query(30, ge=1, le=365), q: str = "", kind: str = ""):
    actor = await require_admin(request, "download-log")
    me = await db.users.find_one({"employee_id": str(actor.get("employee_id"))}, {"_id": 0, "is_test_account": 1}) or {}
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    flt: dict = {"at": {"$gte": since}, "qa": True if me.get("is_test_account") else {"$ne": True}}
    if kind in KINDS:
        flt["kind"] = kind
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{"name": rx}, {"employee_id": rx}, {"what": rx}, {"viewed_as.name": rx}]
    rows = await db[COL].find(flt, {"_id": 0, "query": 0, "qa": 0}).sort("at", -1).limit(1000).to_list(1000)
    by_kind = {k: 0 for k in KINDS}
    people: dict = {}
    for r in rows:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        p = people.setdefault(r["employee_id"], {"employee_id": r["employee_id"], "name": r["name"], "files": 0, "last": r["at"]})
        p["files"] += 1
    return {"rows": rows, "total": len(rows), "days": days, "kinds": KINDS, "by_kind": by_kind,
            "people": sorted(people.values(), key=lambda p: -p["files"])[:8]}
