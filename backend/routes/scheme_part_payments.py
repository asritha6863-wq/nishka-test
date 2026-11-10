"""pt.492 — PART payments: a running scheme whose paid amount is not a whole number of instalments (AED 500 on a 200 scheme).
Counted as full instalments only (2) with the extra (AED 100) carried forward, shown as a fraction (2.5×), flagged for staff
review in Scheme Customers, and after every report upload 007 + the store heads get one WhatsApp + bell listing the new ones."""
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException, Request

from database import db
from helpers.branch_scope import normalize_branch
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scheme-part-payments", tags=["Scheme part payments"])

TOL = 1.0  # fils / rounding (100.98 on a 100 scheme) is not a part payment
OWNER = "007"
RUNNING = ("ACTIVE", "OVERDUE")
ALERT_LOG = "scheme_part_payment_alerts"
MAX_TEXT = 850
_BG: set = set()


def part_info(paid, inst) -> Optional[dict]:
    inst, paid = float(inst or 0), float(paid or 0)
    if inst <= 0 or paid <= 0:
        return None
    full = int(paid / inst + 1e-6)
    extra = round(paid - full * inst, 2)
    if extra < TOL or inst - extra < TOL:
        return None
    return {"full": full, "extra": extra, "times": round(paid / inst, 2)}


def mongo_filter() -> dict:
    mod = {"$cond": [{"$gt": ["$first_installment_amount", 0]}, {"$mod": [{"$ifNull": ["$paid_amount", 0]}, "$first_installment_amount"]}, 0]}
    return {"first_installment_amount": {"$gt": 0}, "pos_status": {"$regex": "^(active|overdue)$", "$options": "i"},
            "$expr": {"$and": [{"$gte": [mod, TOL]}, {"$lte": [mod, {"$subtract": ["$first_installment_amount", TOL]}]}]}}


def row_view(d: dict) -> Optional[dict]:
    pi = part_info(d.get("paid_amount"), d.get("first_installment_amount"))
    if not pi or str(d.get("pos_status") or "").strip().upper() not in RUNNING:
        return None
    rv = d.get("part_review") or {}
    ok = bool(rv) and abs(float(rv.get("paid_amount") or 0) - float(d.get("paid_amount") or 0)) < 0.01  # a new payment needs a new review
    return {**pi, "reviewed": ok, "reviewed_by": rv.get("by_name") if ok else None, "reviewed_at": rv.get("at") if ok else None, "note": rv.get("note") if ok else None}


def new_item(p: dict, prev: Optional[dict]) -> Optional[dict]:
    """A part payment that came in with this upload (new scheme, or the paid amount changed since the last report)."""
    if str(p.get("pos_status") or "").strip().upper() not in RUNNING:
        return None
    pi = part_info(p.get("paid_amount"), p.get("first_installment_amount"))
    if not pi or (prev and abs(float(prev.get("paid_amount") or 0) - float(p.get("paid_amount") or 0)) <= 0.5):
        return None
    return {"invoice_number": p["invoice_number"], "customer": p.get("customer_name"), "store": normalize_branch(p.get("store_branch") or "") or "—",
            "paid": float(p.get("paid_amount") or 0), "inst": float(p.get("first_installment_amount") or 0), **pi}


def _line(it: dict) -> str:
    n = it["full"]
    return (f"{it['store']} · {str(it.get('customer') or '').title()} ({it['invoice_number']}) paid AED {it['paid']:,.0f} on a AED {it['inst']:,.0f} scheme"
            f" = {it['times']:g}× · {n} instalment{'' if n == 1 else 's'} counted + AED {it['extra']:,.0f} carried forward")


def texts_for(first: str, items: List[dict], report_as_of: Optional[str]) -> List[str]:
    from routes.scheme_targets import _ddmm
    head = f"Hi {first}. Part payment{'s' if len(items) > 1 else ''} in the scheme report{f' of {_ddmm(report_as_of)}' if report_as_of else ''} (not a whole number of instalments): "
    tail = ". Please check with the store. Nishka One → Scheme Customers → Part payments."
    out, cur = [], []
    for ln in (_line(i) for i in items):
        if cur and len(head) + len(" | ".join(cur + [ln])) + len(tail) > MAX_TEXT:
            out.append(cur)
            cur = []
        cur.append(ln)
    out.append(cur)
    return [head + " | ".join(c) + tail for c in out]


async def alert_new(batch_id: str, items: List[dict], report_as_of: Optional[str], uploaded_by: str, dry_run: bool = False) -> dict:
    from helpers.notifications import create_notification
    from routes.otp_auth import _choose_otp_mobile
    from routes.sales_dashboard.targets import branch_directors
    from routes.whatsapp_service import send_whatsapp_text
    by_store: Dict[str, List[dict]] = {}
    for it in items:
        by_store.setdefault(it["store"], []).append(it)
    planned: Dict[str, set] = {}
    for b in by_store:
        for eid in [OWNER] + await branch_directors(b):
            planned.setdefault(str(eid), set()).add(b)
    actor = await db.users.find_one({"employee_id": str(uploaded_by)}, {"_id": 0, "is_test_account": 1}) or {}
    test_actor = bool(actor.get("is_test_account"))
    msgs = []
    for eid, stores in sorted(planned.items()):
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0}) or {}
        if not u or u.get("is_active") is False or (test_actor and not u.get("is_test_account")):  # a QA upload never reaches real people
            continue
        mine = [it for b in sorted(stores) for it in by_store[b]]
        first = (u.get("name") or "there").split()[0].title()
        msgs.append({"employee_id": eid, "name": u.get("name"), "stores": sorted(stores), "count": len(mine), "texts": texts_for(first, mine, report_as_of), "_u": u})
    out = {"batch_id": batch_id, "items": items, "planned": {k: sorted(v) for k, v in sorted(planned.items())}, "test_actor": test_actor}
    if dry_run:
        return {"dry_run": True, **out, "messages": [{k: v for k, v in m.items() if k != "_u"} for m in msgs]}
    sent, belled = [], []
    for m in msgs:
        u = m.pop("_u")
        try:
            await create_notification(f"Scheme part payment{'s' if m['count'] > 1 else ''} — {m['count']}", " ".join(t.split(": ", 1)[-1] for t in m["texts"]),
                                      "scheme_part_payment", recipient_employee_id=m["employee_id"], reference_type="scheme", reference_id=batch_id)
            belled.append(m["employee_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[scheme-part] bell to %s failed: %s", m["employee_id"], e)
        mob, _ch = _choose_otp_mobile(u)
        if mob and not u.get("is_test_account"):
            ok = False
            for t in m["texts"]:
                try:
                    r = await send_whatsapp_text(mob, t, context={"module": "scheme_part_payment", "kind": "scheme_part_payment", "employee_id": m["employee_id"]})
                    ok = ok or bool(r.get("success"))
                except Exception as e:  # noqa: BLE001
                    logger.warning("[scheme-part] WhatsApp to %s failed: %s", m["employee_id"], e)
            if ok:
                sent.append(m["employee_id"])
    await db[ALERT_LOG].insert_one({"log_id": str(uuid.uuid4()), "at": datetime.now(timezone.utc).isoformat(), "batch_id": batch_id, "uploaded_by": uploaded_by,
                                    "report_as_of": report_as_of, "items": items, "messages": msgs, "whatsapp_sent": sent, "belled": belled})
    return {**out, "messages": msgs, "whatsapp_sent": sent, "belled": belled}


def schedule_alert(batch_id: str, items: List[dict], report_as_of: Optional[str], uploaded_by: str):
    async def run():
        try:
            await alert_new(batch_id, items, report_as_of, uploaded_by)
        except Exception as e:  # noqa: BLE001
            logger.error("[scheme-part] alert for %s failed: %s", batch_id, e)
    t = asyncio.ensure_future(run())
    _BG.add(t)
    t.add_done_callback(_BG.discard)


@router.post("/{invoice_number}/review")
async def review(invoice_number: str, request: Request, body: dict = Body(default={})):
    from helpers.permissions import verify_permission
    from routes.scheme_crm import followup_scope
    from routes.scheme_targets import COL
    me = current_actor(request)
    fs = await followup_scope(me)
    eid = str(me.get("employee_id") or "")
    if not fs.get("ok") or not (fs.get("mode") in ("management", "store_head") or await verify_permission(eid, "scheme_followup", "edit")):
        raise HTTPException(status_code=403, detail="Only store heads, managers and the scheme follow-up team can review part payments")
    d = await db[COL].find_one({"invoice_number": invoice_number, "source": "pos_report"}, {"_id": 0, "invoice_number": 1, "store_branch": 1, "paid_amount": 1, "first_installment_amount": 1, "pos_status": 1})
    if not d:
        raise HTTPException(status_code=404, detail="Scheme customer not found")
    allowed = fs.get("allowed")
    if allowed is not None and normalize_branch(d.get("store_branch") or "") not in allowed:
        raise HTTPException(status_code=403, detail="That store is outside your scope")
    if not row_view(d):
        raise HTTPException(status_code=400, detail="This payment is a whole number of instalments — nothing to review")
    rv = {"paid_amount": float(d.get("paid_amount") or 0), "by": eid, "by_name": me.get("name") or eid, "at": datetime.now(timezone.utc).isoformat(),
          "note": str((body or {}).get("note") or "").strip()[:300] or None}
    await db[COL].update_one({"invoice_number": invoice_number, "source": "pos_report"}, {"$set": {"part_review": rv}})
    return {"ok": True, "part_payment": row_view({**d, "part_review": rv})}
