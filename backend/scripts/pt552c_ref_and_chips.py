"""pt.552c one-off (owner request, idempotent): (1) clear the old outside PO number 'PO-2026/11/01' from the REF # of the Uday Jewellery
quotation (PR-2026-0162) — and from its PO if one exists by now (an issued PO gets a new version) — so the supplier only sees the Nishka One PO
number; (2) Diamond Ornaments quick-add items: Gold / Diamond / Silver 'jewellery stock' → 'ornaments' + new 'Platinum ornaments'.
Run: cd /app/backend && python3 scripts/pt552c_ref_and_chips.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.552c)"}
PR_NO, OLD_REF = "PR-2026-0162", "PO-2026/11/01"
RENAME = {"Gold jewellery stock": "Gold ornaments", "Diamond jewellery stock": "Diamond ornaments", "Silver jewellery stock": "Silver ornaments"}
NEW_ITEM = ("Platinum ornaments", "g")


async def main():
    pr = await db.proc_requisitions.find_one({"number": PR_NO}, {"_id": 0, "pr_id": 1, "po_id": 1, "branch": 1})
    note = f"Quotation REF # {OLD_REF} cleared on the owner's request (it was the old outside PO number)"
    q = await db.proc_quotations.update_many({"pr_id": pr["pr_id"], "quote_ref": OLD_REF}, {"$set": {"quote_ref": "", "updated_at": P._now()}})
    if q.modified_count:
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"history": P._hist(ACTOR, "quote_ref_cleared", note)}})
        await P._audit(ACTOR, "quote_ref_cleared", "requisition", pr["pr_id"], PR_NO, note, pr.get("branch") or "")
    print("quotation REF cleared:", q.modified_count)
    po = await db.proc_purchase_orders.find_one({"pr_id": pr["pr_id"], "ref_no": OLD_REF}, {"_id": 0, "po_id": 1, "number": 1, "status": 1, "version": 1, "branch": 1})
    if po:
        upd = {"ref_no": "", "ref_date": None, "updated_at": P._now()}
        if po["status"] != "draft":
            upd["version"] = int(po.get("version") or 0) + 1
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": upd, "$push": {"history": P._hist(ACTOR, "print_details", f"REF # {OLD_REF} cleared" + (f" → version {upd['version']}" if "version" in upd else ""))}})
        await P._audit(ACTOR, "po_ref_cleared", "po", po["po_id"], po["number"], f"REF # {OLD_REF} cleared", po.get("branch") or "")
        print(po["number"], "REF # cleared")

    for old, new in RENAME.items():
        r = await db.proc_items.update_many({"category": "diamond_stock", "name": old}, {"$set": {"name": new, "name_lc": new.lower(), "updated_at": P._now()}})
        if r.modified_count:
            await P._audit(ACTOR, "item_updated", "item", "", "", f"'{old}' → '{new}'")
        print(f"{old} → {new}:", r.modified_count)
    name, unit = NEW_ITEM
    if not await db.proc_items.find_one({"name_lc": name.lower()}):
        doc = P.ItemIn(name=name, category="diamond_stock", unit=unit).model_dump()
        doc.update({"item_id": str(P.uuid.uuid4()), "code": await P.next_number("ITM"), "name_lc": name.lower(), "created_at": P._now(), "created_by": ACTOR})
        await db.proc_items.insert_one(doc)
        await P._audit(ACTOR, "item_created", "item", doc["item_id"], doc["code"], name)
        print("added", name, doc["code"])
    else:
        print(name, "already there")


asyncio.run(main())
