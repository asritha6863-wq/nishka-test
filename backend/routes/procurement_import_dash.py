"""pt.556 — Import PO dashboard: every PO to a supplier outside the UAE in one list — status, dispatch by (due / overdue), gold rate,
pieces + weights, value in USD and AED, supplier acceptance, signed copy, supplier copy out of date, paid / outstanding."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers import import_po
from helpers import proc_fx as fx

router = APIRouter(prefix="/api/procurement", tags=["procurement-import-dash"])
UAE = timedelta(hours=4)
OPEN = ("draft", "issued", "partially_received")   # not yet fully received
SOON_DAYS = 7


def can_see(caps: dict, owner_cats: list) -> bool:
    return bool(caps["admin"] or caps["procurement"] or caps["finance"] or caps["own"].get("md") or owner_cats)


async def jewellery_owner_cats(eid: str) -> list:
    return [c["category_id"] async for c in db.proc_categories.find({"category_id": {"$in": list(import_po.JEWELLERY_CATEGORIES)},
                                                                       "$or": [{"owner_ids": eid}, {"po_issuer_ids": eid}]}, {"_id": 0, "category_id": 1})]


def _w(lines: list, key: str):
    vals = [float(ln.get(key) or 0) for ln in lines if ln.get(key) not in (None, "")]
    return round(sum(vals), 3) if vals else None


@router.get("/import-pos")
async def import_pos(request: Request, show: str = "open"):
    from routes.procurement import _ctx, _po_scope_filter, supplier_copy
    from routes.procurement_payments_board import _po_rows
    from routes.procurement_po_docs import ack_state
    from routes.procurement_pages import page_ok
    actor, settings, caps = await _ctx(request)
    if not await page_ok(actor, caps, settings, "/import-pos"):   # pt.564 — default = can_see, or ticked per person
        raise HTTPException(status_code=403, detail="The import PO dashboard is for procurement, Finance, the MD and the jewellery category heads")
    scope = await _po_scope_filter(actor, caps)
    q = {"supplier.country": {"$in": ["India", "Other"]}, "is_bill": {"$ne": True}, **({"status": {"$in": list(OPEN)}} if show == "open" else {"status": {"$ne": "cancelled"}})}   # pt.560 — bill POs are not imports
    pos = await db.proc_purchase_orders.find({"$and": [q, scope]} if scope else q, {"_id": 0, "history": 0, "audit": 0}).sort("created_at", -1).to_list(500)
    paid = {p["po_id"]: r for p, r in (await _po_rows())[0]}
    today = (datetime.now(timezone.utc) + UAE).date()
    rows = []
    for po in pos:
        lines = po.get("lines") or []
        info = import_po.info(po)
        d = info["dispatch_by"]
        days = (datetime.strptime(d, "%Y-%m-%d").date() - today).days if d and len(d) == 10 else None
        done = po.get("status") in ("received", "closed")
        ack = ack_state(po, settings=settings)
        cur = fx.norm(po.get("currency"))
        pay = paid.get(po["po_id"]) or {}
        copy = supplier_copy(po)
        rows.append({"po_id": po["po_id"], "number": po["number"], "supplier": (po.get("supplier") or {}).get("name"), "country": (po.get("supplier") or {}).get("country"),
                     "status": po.get("status"), "version": int(po.get("version") or 0), "po_date": str(po.get("po_date") or po.get("created_at") or "")[:10],
                     "dispatch_by": d or None, "dispatch_days": days, "dispatch_state": "done" if done else None if days is None else "overdue" if days < 0 else "soon" if days <= SOON_DAYS else "later",
                     "gold_rate": info["gold_rate"], "currency": cur, "total": float(po.get("total") or 0), "total_aed": fx.to_aed(po.get("total"), cur, po.get("fx_per_aed")),
                     "pieces": round(sum(float(ln.get("qty") or 0) for ln in lines)), "gross": _w(lines, "gross_weight"), "net": _w(lines, "net_weight"), "pure": import_po.pure_total(po) if import_po.pure_total(po) is not None else _w(lines, "pure_weight"),
                     "accepted": ack.get("status") == "confirmed", "ack_status": ack.get("status"), "ack_source": (po.get("supplier_ack") or {}).get("source"),
                     "signed_copies": len(po.get("signed_copies") or []), "resend": bool(copy.get("resend")), "supplier_has": copy.get("version"),
                     "paid": float(pay.get("paid") or 0), "balance_due": float(pay.get("balance_due") or (0 if pay else po.get("total") or 0))})
    open_rows = [r for r in rows if r["status"] in OPEN]
    by_cur = {}
    for r in open_rows:
        by_cur[r["currency"]] = round(by_cur.get(r["currency"], 0) + r["total"], 2)
    summary = {"open": len(open_rows), "value": by_cur, "value_aed": round(sum(r["total_aed"] for r in open_rows), 2),
               "awaiting_acceptance": sum(1 for r in open_rows if r["status"] in ("issued", "partially_received") and not r["accepted"]),
               "dispatch_soon": sum(1 for r in open_rows if r["dispatch_state"] == "soon"), "dispatch_overdue": sum(1 for r in open_rows if r["dispatch_state"] == "overdue"),
               "resend": sum(1 for r in open_rows if r["resend"]), "unpaid_aed": round(sum(fx.to_aed(r["balance_due"], r["currency"], (next(p for p in pos if p["po_id"] == r["po_id"])).get("fx_per_aed"))
                                                                                   for r in open_rows if r["status"] != "draft"), 2)}
    return {"rows": rows, "summary": summary, "show": show, "soon_days": SOON_DAYS}
