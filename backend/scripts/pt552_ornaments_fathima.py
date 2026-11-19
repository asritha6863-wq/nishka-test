"""pt.552 one-off (owner request, idempotent): 'Diamond Stock' → 'Diamond Ornaments' (one request mixes gold / studded / silver / platinum /
other, the type is on each line; Jeby 114 + Dinesh 058 raise the PO), Gold Stock switched off (its catalogue chips move over), the existing
ornament requests get line types, Fathima Riswana (213) raises Marketing POs, adds / edits suppliers, pays every supplier payment and scans
quotations, and the Uday Jewellery PO (request PR-2026-0162) is dated 10/11/2026.
Run: cd /app/backend && python3 scripts/pt552_ornaments_fathima.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from helpers import proc_fx as fx  # noqa: E402
from routes import procurement as P  # noqa: E402
from routes.procurement_catalog import DIAMOND_STOCK_KEYWORDS, GOLD_STOCK_KEYWORDS, ORNAMENTS_NAME  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.552)"}
FATHIMA = "213"
UDAY_PR, UDAY_DATE = "PR-2026-0162", "2026-11-10"
UDAY_REASON = "Owner request — Uday Jewellery export purchase, PO dated 10/11/2026"
LEGACY = {"diamond": ("studded", None), "coins": ("gold", None), "uncut": ("other", "Uncut / Polki Ornaments"), "precious": ("other", "Precious Ornaments")}


def _typed(ln: dict) -> dict:
    ot, other = ln.get("ornament_type"), ln.get("ornament_other")
    if ot in LEGACY:
        ot, other = LEGACY[ot][0], LEGACY[ot][1] or other
    if ot not in fx.ORNAMENT_NAMES:
        ot = fx.guess_ornament(f"{ln.get('description')} {ln.get('brand') or ''}") or "other"
    return {**ln, "ornament_type": ot, "ornament_other": (other or ln.get("description") or "")[:60] if ot == "other" else None}


async def main():
    kw = list(dict.fromkeys(DIAMOND_STOCK_KEYWORDS + GOLD_STOCK_KEYWORDS + ["studded", "ornament", "ornaments", "precious", "polki"]))
    d = await db.proc_categories.find_one({"category_id": "diamond_stock"}, {"_id": 0})
    issuers = list(dict.fromkeys([str(x) for x in (d.get("po_issuer_ids") or [])] + ["114", "058"]))
    if d.get("name") != ORNAMENTS_NAME or issuers != d.get("po_issuer_ids"):
        await db.proc_categories.update_one({"category_id": "diamond_stock"}, {"$set": {"name": ORNAMENTS_NAME, "keywords": kw, "po_issuer_ids": issuers, "updated_at": P._now()}})
        await P._audit(ACTOR, "category_updated", "category", "diamond_stock", "", f"'{d.get('name')}' → '{ORNAMENTS_NAME}', PO raised by {', '.join(issuers)}")
    g = await db.proc_categories.find_one({"category_id": "gold_stock"}, {"_id": 0})
    old_gold = "Gold Stock (old — use Diamond Ornaments)"
    if g and (g.get("is_active") is not False or g.get("name") != old_gold):
        await db.proc_categories.update_one({"category_id": "gold_stock"}, {"$set": {"is_active": False, "name": old_gold, "updated_at": P._now()}})
        await P._audit(ACTOR, "category_updated", "category", "gold_stock", "", "switched off — gold, silver, platinum are now lines of Diamond Ornaments")
    moved = await db.proc_items.update_many({"category": "gold_stock"}, {"$set": {"category": "diamond_stock"}})
    print("catalogue chips moved:", moved.modified_count)

    names = {c["category_id"]: c["name"] async for c in db.proc_categories.find({"category_id": {"$in": list(fx.ORNAMENT_CATEGORIES)}}, {"_id": 0, "category_id": 1, "name": 1})}
    async for pr in db.proc_requisitions.find({"category_id": {"$in": list(fx.ORNAMENT_CATEGORIES)}, "request_type": {"$in": [None, "purchase"]}},
                                              {"_id": 0, "pr_id": 1, "number": 1, "lines": 1, "category_id": 1, "category_name": 1}):
        lines = [_typed(ln) for ln in pr["lines"]]
        label = names.get(pr["category_id"]) or pr.get("category_name")
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"lines": lines, "category_name": label}})
        await db.proc_purchase_orders.update_many({"pr_id": pr["pr_id"]}, {"$set": {"category_name": label}})
        print(pr["number"], pr.get("category_name"), "→", label, [fx.ornament_text(ln) for ln in lines])

    m = await db.proc_categories.find_one({"category_id": "marketing"}, {"_id": 0, "po_issuer_ids": 1})
    if FATHIMA not in [str(x) for x in (m.get("po_issuer_ids") or [])]:
        await db.proc_categories.update_one({"category_id": "marketing"}, {"$addToSet": {"po_issuer_ids": FATHIMA}})
        await P._audit(ACTOR, "category_updated", "category", "marketing", "", f"Fathima Riswana ({FATHIMA}) raises Marketing POs")
    s = await P.get_settings()
    upd = {}
    for k in ("supplier_editor_ids", "payer_ids", "quote_scanner_ids"):
        cur = [str(x) for x in (s.get(k) or [])]
        if FATHIMA not in cur:
            upd[k] = cur + [FATHIMA]
    if upd:
        await db.proc_settings.update_one({"key": P.SETTINGS_KEY}, {"$set": {**upd, "updated_at": P._now(), "updated_by": "system"}}, upsert=True)
        await P._audit(ACTOR, "settings_updated", "settings", "main", "", "; ".join(f"{k}: {v}" for k, v in upd.items()))
    print("settings:", upd or "already set")

    pr = await db.proc_requisitions.find_one({"number": UDAY_PR}, {"_id": 0, "pr_id": 1, "justification": 1, "po_id": 1, "po_date_preset": 1})
    assert pr and "UDAY" in (pr.get("justification") or "").upper(), f"{UDAY_PR} is not the Uday Jewellery request"
    if pr.get("po_id"):
        po = await db.proc_purchase_orders.find_one({"po_id": pr["po_id"]}, {"_id": 0, "po_id": 1, "number": 1, "po_date": 1, "created_at": 1})
        if po["po_date"] != UDAY_DATE:
            sets = {"po_date": UDAY_DATE, "po_date_reason": UDAY_REASON, "po_date_set_by": ACTOR, "po_date_set_at": P._now()}
            await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": sets, "$push": {"history": P._hist(ACTOR, "po_date_set", f"PO date set to 10/11/2026 — {UDAY_REASON}",
                                                                                                                         **P.po_date_hist(sets, po["created_at"], "owner"))}})
        print(po["number"], "dated", UDAY_DATE)
    elif (pr.get("po_date_preset") or {}).get("po_date") != UDAY_DATE:
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"po_date_preset": {"po_date": UDAY_DATE, "reason": UDAY_REASON, "by": ACTOR, "at": P._now()}},
                                                                     "$push": {"history": P._hist(ACTOR, "po_date_preset", f"The PO will be dated 10/11/2026 — {UDAY_REASON}")}})
        await P._audit(ACTOR, "po_date_preset", "requisition", pr["pr_id"], UDAY_PR, UDAY_REASON)
        print(UDAY_PR, "→ PO will be dated", UDAY_DATE)
    else:
        print(UDAY_PR, "already preset")


asyncio.run(main())
