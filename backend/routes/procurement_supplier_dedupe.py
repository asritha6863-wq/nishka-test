"""pt.643 — one company, one supplier card.
  GET  /api/procurement/supplier-duplicates            → cards that are the same company (name / TRN / phone / company e-mail) + names that are not a company
  POST /api/procurement/supplier-duplicates/merge      → {keep_id, merge_id, dry_run}: POs, quotations, bills, payments, receipts move to the kept card; the other is closed
  POST /api/procurement/supplier-duplicates/not-same   → {supplier_ids}: different companies — not offered for a merge again"""
from typing import List

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers import proc_fx as fx
from helpers import supplier_same as same

router = APIRouter(prefix="/api/procurement", tags=["Procurement"])

OPEN_PO = ["draft", "issued", "partially_received"]
SNAPSHOT = ("name", "code", "contact_person", "phone", "whatsapp", "email", "address", "address2", "website", "trn", "iec_code", "payment_terms", "country", "tax_label")
FILL = ("contact_person", "phone", "whatsapp", "email", "address", "address2", "website", "iec_code", "pan", "rcmc")
BANK = ("bank_beneficiary", "bank_name", "bank_account", "bank_swift", "bank_ifsc", "bank_branch", "bank_iban", "bank_intermediaries")
LABELS = {"contact_person": "contact person", "phone": "mobile", "whatsapp": "WhatsApp", "email": "e-mail", "address": "address", "address2": "address line 2", "website": "website",
          "trn": "TRN", "iec_code": "IEC code", "pan": "PAN", "rcmc": "RCMC", "country": "country", "bank": "bank details"}
# (collection, field that holds the supplier id, what the merge sets, plain name for the count)
REFS = (
    ("proc_purchase_orders", "supplier_id", lambda k: {"supplier_id": k["supplier_id"], "supplier.name": k["name"], "supplier.code": k.get("code") or ""}, "purchase orders"),
    ("proc_quotations", "supplier_id", lambda k: {"supplier_id": k["supplier_id"], "supplier_name": k["name"]}, "quotations"),
    ("proc_invoices", "supplier_id", lambda k: {"supplier_id": k["supplier_id"], "supplier_name": k["name"]}, "bills"),
    ("proc_payment_requests", "supplier_id", lambda k: {"supplier_id": k["supplier_id"], "supplier_name": k["name"]}, "payment requests"),
    ("proc_grns", "supplier_id", lambda k: {"supplier_id": k["supplier_id"], "supplier_name": k["name"]}, "goods receipts"),
    ("proc_requisitions", "selected_supplier_id", lambda k: {"selected_supplier_id": k["supplier_id"], "selected_supplier_name": k["name"]}, "requests with this supplier chosen"),
    ("proc_requisitions", "bill.supplier_id", lambda k: {"bill.supplier_id": k["supplier_id"], "bill.supplier_name": k["name"]}, "bill requests"),
    ("proc_requisitions", "external_po.supplier_id", lambda k: {"external_po.supplier_id": k["supplier_id"], "external_po.supplier_name": k["name"]}, "outside POs"),
    ("proc_requisitions", "auto_po_terms.supplier_id", lambda k: {"auto_po_terms.supplier_id": k["supplier_id"]}, ""),
    ("proc_quote_scans", "supplier_match.supplier_id", lambda k: {"supplier_match": {"supplier_id": k["supplier_id"], "name": k["name"]}}, ""),
)


class MergeIn(BaseModel):
    keep_id: str
    merge_id: str
    dry_run: bool = False


class NotSameIn(BaseModel):
    supplier_ids: List[str]


def _filled(s: dict) -> int:
    return sum(1 for k in FILL + ("trn", "country") if str(s.get(k) or "").strip())


async def _stats() -> dict:
    out: dict = {}
    async for a in db.proc_purchase_orders.aggregate([{"$match": {"status": {"$ne": "cancelled"}}}, {"$sort": {"created_at": -1}},
                                                      {"$group": {"_id": "$supplier_id", "po_count": {"$sum": 1}, "last_po_at": {"$max": "$created_at"},
                                                                  "open_pos": {"$sum": {"$cond": [{"$in": ["$status", OPEN_PO]}, 1, 0]}},
                                                                  "pos": {"$push": {"number": "$number", "status": "$status", "po_id": "$po_id", "total": "$total", "currency": "$currency"}}}}]):
        out[a["_id"]] = {"po_count": a["po_count"], "open_pos": a["open_pos"], "last_po_at": a["last_po_at"], "pos": a["pos"][:5]}
    for coll, key in (("proc_quotations", "quotes"), ("proc_invoices", "bills")):
        async for a in db[coll].aggregate([{"$group": {"_id": "$supplier_id", "n": {"$sum": 1}}}]):
            out.setdefault(a["_id"], {})[key] = a["n"]
    return out


def _row(s: dict, st: dict) -> dict:
    return {**{k: s.get(k) or "" for k in ("supplier_id", "code", "name", "contact_person", "phone", "email", "trn", "country", "created_at", "source")},
            "created_by": (s.get("created_by") or {}).get("name") or "", "po_count": st.get("po_count", 0), "open_pos": st.get("open_pos", 0), "last_po_at": st.get("last_po_at"),
            "pos": st.get("pos") or [], "quotes": st.get("quotes", 0), "bills": st.get("bills", 0)}


@router.get("/supplier-duplicates")
async def supplier_duplicates(request: Request):
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    sups = await db.proc_suppliers.find({"is_active": {"$ne": False}, "merged_into": {"$in": [None, ""]}}, {"_id": 0, "documents": 0}).sort("created_at", 1).to_list(5000)
    ks = {s["supplier_id"]: same.keys(s) for s in sups}
    parent = {s["supplier_id"]: s["supplier_id"] for s in sups}

    def root(x: str) -> str:
        while parent[x] != x:
            x = parent[x]
        return x

    why: dict = {}
    for i, a in enumerate(sups):
        for b in sups[i + 1:]:
            if b["supplier_id"] in (a.get("not_same_as") or []) or a["supplier_id"] in (b.get("not_same_as") or []):
                continue
            hit = same.why_same(ks[a["supplier_id"]], ks[b["supplier_id"]])
            if hit:
                ra, rb = root(a["supplier_id"]), root(b["supplier_id"])
                parent[rb] = ra
                why.setdefault(ra, []).append(hit)
                why[ra] += why.pop(rb, []) if rb != ra else []
    stats = await _stats()
    groups = []
    for r in {root(s["supplier_id"]) for s in sups}:
        members = [s for s in sups if root(s["supplier_id"]) == r]
        if len(members) < 2:
            continue
        rows = [_row(s, stats.get(s["supplier_id"]) or {}) for s in members]
        keep = max(members, key=lambda s: (bool(same.tax_key(s.get("trn"))), (stats.get(s["supplier_id"]) or {}).get("po_count", 0), _filled(s)))
        hits = why.get(r) or []
        groups.append({"key": r, "why": list(dict.fromkeys(h[0] for h in hits)), "sure": any(h[1] for h in hits), "keep_id": keep["supplier_id"], "suppliers": rows})
    groups.sort(key=lambda g: (not g["sure"], g["suppliers"][0]["name"].lower()))
    fake = [_row(s, stats.get(s["supplier_id"]) or {}) for s in sups if same.is_placeholder(s.get("name"))]
    return {"groups": groups, "placeholders": fake, "can_merge": bool(caps.get("procurement")), "can_edit": bool(caps.get("supplier_editor"))}


async def _plan(keep: dict, other: dict) -> dict:
    """What a merge moves and fills — nothing on the kept card is overwritten."""
    moves = {}
    for coll, field, _sets, label in REFS:
        n = await db[coll].count_documents({field: other["supplier_id"]})
        if n and label:
            moves[label] = moves.get(label, 0) + n
    fills, dropped = {}, {}
    for k in FILL:
        mine, theirs = str(keep.get(k) or "").strip(), str(other.get(k) or "").strip()
        if theirs and not mine:
            fills[k] = theirs
        elif theirs and theirs.lower() != mine.lower():
            dropped[LABELS[k]] = theirs
    same_country = not keep.get("country") or not other.get("country") or keep.get("country") == other.get("country")
    if str(other.get("trn") or "").strip() and not str(keep.get("trn") or "").strip() and same_country:
        fills["trn"] = other["trn"]
    elif same.tax_key(other.get("trn")) and same.tax_key(other.get("trn")) != same.tax_key(keep.get("trn")):
        dropped["TRN"] = other["trn"]
    if other.get("country") and not keep.get("country"):
        fills.update({"country": other["country"], "tax_label": other.get("tax_label") or fx.tax_label(other["country"]), "currency": fx.supplier_currency(other)})
    if any(other.get(k) for k in BANK) and not any(keep.get(k) for k in BANK):
        fills.update({k: other[k] for k in BANK if other.get(k)})
    cats = list(dict.fromkeys(list(keep.get("categories") or []) + list(other.get("categories") or [])))
    if cats != list(keep.get("categories") or []):
        fills["categories"] = cats
    shown = list(dict.fromkeys("bank" if k in BANK else k for k in fills if k not in ("tax_label", "currency", "categories")))
    return {"moves": moves, "fills": fills, "filled": [LABELS.get(k, k) for k in shown], "dropped": dropped}


@router.post("/supplier-duplicates/merge")
async def merge_suppliers(body: MergeIn, request: Request):
    from routes.procurement import _audit, _ctx, _hist, _now, _who
    actor, settings, caps = await _ctx(request)
    if not caps.get("procurement"):
        raise HTTPException(status_code=403, detail="Only the Procurement team can merge suppliers")
    if body.keep_id == body.merge_id:
        raise HTTPException(status_code=400, detail="Pick two different suppliers")
    keep = await db.proc_suppliers.find_one({"supplier_id": body.keep_id}, {"_id": 0})
    other = await db.proc_suppliers.find_one({"supplier_id": body.merge_id}, {"_id": 0})
    if not keep or not other:
        raise HTTPException(status_code=404, detail="Supplier not found")
    for s in (keep, other):
        if s.get("merged_into"):
            raise HTTPException(status_code=400, detail=f"{s['name']} ({s.get('code')}) was already merged into another supplier")
    if same.is_placeholder(keep.get("name")):
        raise HTTPException(status_code=400, detail=f"“{keep['name']}” is not a supplier — keep the card with the real company name")
    cur_keep, cur_other = fx.supplier_currency(keep), fx.supplier_currency(other)
    if cur_keep and cur_other and cur_keep != cur_other:
        raise HTTPException(status_code=400, detail=f"{keep['name']} is ordered in {cur_keep} and {other['name']} in {cur_other} — these are two different supplier cards. Correct the country first if they really are one company.")
    theirs = await db.proc_invoices.distinct("supplier_invoice_no_lc", {"supplier_id": other["supplier_id"], "status": {"$ne": "rejected"}})
    twice = await db.proc_invoices.find_one({"supplier_id": keep["supplier_id"], "status": {"$ne": "rejected"}, "supplier_invoice_no_lc": {"$in": [x for x in theirs if x]}}, {"_id": 0, "supplier_invoice_no": 1})
    if twice:
        raise HTTPException(status_code=400, detail=f"Bill {twice['supplier_invoice_no']} is recorded under both suppliers — reject one of the two bills first, then merge")
    plan = await _plan(keep, other)
    brief = lambda s: {k: s.get(k) or "" for k in ("supplier_id", "code", "name")}   # noqa: E731
    if body.dry_run:
        return {"dry_run": True, "keep": brief(keep), "merge": brief(other), "moves": plan["moves"], "filled": plan["filled"], "dropped": plan["dropped"]}
    now, who = _now(), _who(actor)
    kept = {**keep, **plan["fills"]}
    note = f"Supplier card merged: {other['name']} ({other.get('code')}) → {keep['name']} ({keep.get('code')})"
    drafts = await db.proc_purchase_orders.distinct("po_id", {"supplier_id": other["supplier_id"], "status": "draft"})
    for coll, field, sets, _label in REFS:
        extra = {"$push": {"history": _hist(actor, "supplier_merged", note)}} if coll == "proc_purchase_orders" else {}
        await db[coll].update_many({field: other["supplier_id"]}, {"$set": {**sets(kept), **({"updated_at": now} if extra else {})}, **extra})
    if drafts:   # nothing has gone to the supplier yet — the draft takes the kept card's details
        await db.proc_purchase_orders.update_many({"po_id": {"$in": drafts}}, {"$set": {f"supplier.{k}": kept.get(k, "") for k in SNAPSHOT}})
    names = [n for n in [other["name"]] + list(other.get("aliases") or []) if not same.is_placeholder(n)]
    await db.proc_suppliers.update_one({"supplier_id": keep["supplier_id"]}, {
        "$set": {**plan["fills"], "updated_at": now, "updated_by": who}, "$addToSet": {"aliases": {"$each": names}},
        "$push": {"documents": {"$each": other.get("documents") or []}}, "$pull": {"not_same_as": other["supplier_id"]}})
    await db.proc_suppliers.update_one({"supplier_id": other["supplier_id"]}, {"$set": {"is_active": False, "merged_into": keep["supplier_id"], "merged_at": now, "merged_by": who, "updated_at": now}})
    moved = " · ".join(f"{n} {k}" for k, n in plan["moves"].items()) or "nothing to move"
    await _audit(actor, "supplier_merged", "supplier", keep["supplier_id"], keep.get("code") or "", f"{note} — {moved}" + (f" · filled: {', '.join(plan['filled'])}" if plan["filled"] else ""))
    return {"ok": True, "keep": brief(kept), "merged": brief(other), "moves": plan["moves"], "filled": plan["filled"], "dropped": plan["dropped"]}


@router.post("/supplier-duplicates/not-same")
async def not_same(body: NotSameIn, request: Request):
    from routes.procurement import _audit, _ctx, _now
    actor, settings, caps = await _ctx(request)
    if not caps.get("procurement"):
        raise HTTPException(status_code=403, detail="Only the Procurement team can mark suppliers as different companies")
    sups = await db.proc_suppliers.find({"supplier_id": {"$in": body.supplier_ids[:20]}}, {"_id": 0, "supplier_id": 1, "name": 1, "code": 1}).to_list(20)
    if len(sups) < 2:
        raise HTTPException(status_code=400, detail="Pick at least two suppliers")
    ids = [s["supplier_id"] for s in sups]
    for sid in ids:
        await db.proc_suppliers.update_one({"supplier_id": sid}, {"$addToSet": {"not_same_as": {"$each": [x for x in ids if x != sid]}}, "$set": {"updated_at": _now()}})
    await _audit(actor, "supplier_not_same", "supplier", ids[0], sups[0].get("code") or "", "Different companies — kept as separate cards: " + " · ".join(f"{s['name']} ({s.get('code')})" for s in sups))
    return {"ok": True, "supplier_ids": ids}
