"""pt.583 — supplier acceptance scoreboard: how fast each supplier accepts the POs we send (first e-mail / WhatsApp → acceptance),
how many are still waiting and how many reminders it usually takes. Shown on the Suppliers list, the supplier pickers and the dashboard."""
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Optional

from fastapi import APIRouter, Request

from database import db
from helpers.resp_cache import cached

router = APIRouter(prefix="/api/procurement", tags=["procurement-ack-score"])
FAST_H, SLOW_H = 24, 72   # usually accepts within a day = fast · over 3 days (or a PO waiting that long) = slow
OPEN = ("issued", "partially_received", "billed")


def _dt(v) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00")) if v else None
        return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def speed_text(h: Optional[float]) -> str:
    if h is None:
        return ""
    if h < 1:
        return "under an hour"
    if h < 36:
        return f"~{round(h)} h"
    return f"~{round(h / 24, 1):g} days"


def _band(med: Optional[float], accepted: int, waiting_long: int, sent: int) -> str:
    if not accepted:
        return "slow" if waiting_long else "new"
    if waiting_long or med > SLOW_H or accepted / sent < 0.5:
        return "slow"
    return "fast" if med <= FAST_H else "ok"


async def scoreboard(days: int = 180) -> list:
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).isoformat()
    rows = await db.proc_purchase_orders.find(
        {"status": {"$ne": "cancelled"}, "$or": [{"supplier_emails.at": {"$gte": since}}, {"supplier_whatsapps.at": {"$gte": since}}]},
        {"_id": 0, "po_id": 1, "number": 1, "status": 1, "supplier_id": 1, "supplier.name": 1, "supplier_emails.at": 1, "supplier_whatsapps.at": 1,
         "supplier_ack": 1, "supplier_ack_reminders.at": 1}).to_list(5000)
    by: dict = {}
    for p in rows:
        sends = sorted(d for d in (_dt(x.get("at")) for x in (p.get("supplier_emails") or []) + (p.get("supplier_whatsapps") or [])) if d)
        if not sends:
            continue
        name = (p.get("supplier") or {}).get("name") or "—"
        key = p.get("supplier_id") or name.lower()
        s = by.setdefault(key, {"supplier_id": p.get("supplier_id"), "name": name, "sent": 0, "accepted": 0, "queried": 0, "waiting": 0, "waiting_long": 0,
                                "hours": [], "reminders": [], "oldest_waiting_h": None, "waiting_pos": []})
        s["sent"] += 1
        ack = p.get("supplier_ack") or {}
        at = _dt(ack.get("at"))
        if ack.get("status") == "confirmed" and at:
            s["accepted"] += 1
            s["hours"].append(max(0.0, (at - sends[0]).total_seconds() / 3600))
            s["reminders"].append(len([r for r in p.get("supplier_ack_reminders") or [] if (_dt(r.get("at")) or now) <= at]))
        elif ack.get("status") == "query":
            s["queried"] += 1
        elif p.get("status") in OPEN:
            h = (now - sends[0]).total_seconds() / 3600
            s["waiting"] += 1
            s["waiting_long"] += h > SLOW_H
            s["oldest_waiting_h"] = max(s["oldest_waiting_h"] or 0, h)
            s["waiting_pos"].append({"po_id": p["po_id"], "number": p.get("number"), "hours": round(h, 1)})
    out = []
    for s in by.values():
        med = round(median(s["hours"]), 1) if s["hours"] else None
        out.append({"supplier_id": s["supplier_id"], "name": s["name"], "sent": s["sent"], "accepted": s["accepted"], "queried": s["queried"], "waiting": s["waiting"],
                    "median_hours": med, "speed_text": speed_text(med), "avg_reminders": round(sum(s["reminders"]) / len(s["reminders"]), 1) if s["reminders"] else None,
                    "oldest_waiting_hours": round(s["oldest_waiting_h"], 1) if s["oldest_waiting_h"] is not None else None,
                    "oldest_waiting_text": speed_text(s["oldest_waiting_h"]), "waiting_pos": sorted(s["waiting_pos"], key=lambda x: -x["hours"])[:5],
                    "band": _band(med, s["accepted"], s["waiting_long"], s["sent"])})
    order = {"fast": 0, "ok": 1, "new": 2, "slow": 3}
    return sorted(out, key=lambda r: (order[r["band"]], r["median_hours"] if r["median_hours"] is not None else 1e9, r["name"].lower()))


@router.get("/suppliers/acceptance")
@cached("proc", 60)
async def supplier_acceptance(request: Request, days: int = 180):
    from routes.procurement import _ctx
    await _ctx(request)
    days = max(7, min(int(days or 180), 730))
    rows = await scoreboard(days)
    return {"days": days, "fast_hours": FAST_H, "slow_hours": SLOW_H, "suppliers": rows,
            "rule": f"From the first e-mail / WhatsApp of the PO to the supplier's acceptance · fast = usually within {FAST_H} h · slow = over {SLOW_H // 24} days, "
                    f"accepts fewer than half, or a PO waiting over {SLOW_H // 24} days · last {days} days"}
