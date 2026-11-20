"""pt.560 — Uday Jewellery (owner's request 20/11/2026, idempotent):
(1) supplier card: IEC 0912027991 + GJEPC membership no. GJEPC/RO-CHE/7000010933/M/VI (no validity printed) + both certificates as documents;
(2) PO-IMP-2026-0001: purity per line (Precious / Uncut 22KT, Polki 18KT), pure weight by group (Precious 22KT 1615.056 · Uncut 22KT 27.202 ·
Polki 18KT 339.390) and the two certificates attached. NOT sent to the supplier, no version bump (the owner sends it himself).
Run: cd /app/backend && python3 scripts/pt560_uday_docs.py [--apply]   (PDFs in /tmp/pt560, downloaded if missing)"""
import asyncio
import os
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

PO_NUMBER = "PO-IMP-2026-0001"
IEC, GJEPC = "0912027991", "GJEPC/RO-CHE/7000010933/M/VI"
BASE = "https://customer-assets-4nw71qhi.emergentagent.net/job_3edd3fd7-02ec-4b3a-80cb-b4327646f88a/artifacts/"
FILES = [("iec", "Uday IEC NEW.pdf", "/tmp/pt560/uday_iec.pdf", BASE + "3029e312acc605ff_Uday%20IEC%20NEW.pdf"),
         ("gjepc", "gjepc membership certificate 26-27.pdf", "/tmp/pt560/uday_gjepc.pdf", BASE + "f122bd4de12f7950_gjepc%20membership%20certificate%2026-27.pdf")]
PURE = [{"label": "PRECIOUS JEWELLERY", "purity": "22KT", "pure_weight": 1615.056}, {"label": "UNCUT JEWELLERY", "purity": "22KT", "pure_weight": 27.202},
        {"label": "POLKI JEWELLERY", "purity": "18KT", "pure_weight": 339.390}]
LINE_PURITY = {"PRECIOUS": "22KT", "UNCUT": "22KT", "POLKI": "18KT"}
ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.560)"}


def _bytes(path: str, url: str) -> bytes:
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        urllib.request.urlretrieve(url, path)
    return open(path, "rb").read()


async def main(apply: bool):
    from routes.procurement_catalog import store_bytes
    from routes.procurement_docs import doc_entry
    po = await db.proc_purchase_orders.find_one({"number": PO_NUMBER}, {"_id": 0})
    sup = await db.proc_suppliers.find_one({"supplier_id": po["supplier_id"]}, {"_id": 0})
    print(po["number"], po["status"], "v", po.get("version"), "·", sup["name"])
    have_sup = {d.get("kind") for d in sup.get("documents") or []}
    have_po = {d.get("kind") for d in po.get("attachments") or []}
    lines = [{**ln, "purity": next((v for k, v in LINE_PURITY.items() if k in str(ln.get("description") or "").upper()), ln.get("purity"))} for ln in po["lines"]]
    print("lines:", [(ln["description"], ln.get("purity")) for ln in lines])
    print("pure:", PURE, "total", round(sum(x["pure_weight"] for x in PURE), 3))
    if not apply:
        print("dry run — add --apply")
        return
    now = datetime.now(timezone.utc).isoformat()
    sup_docs, po_docs = [], []
    for kind, name, path, url in FILES:
        if kind not in have_sup or kind not in have_po:
            f = await store_bytes(_bytes(path, url), name, "application/pdf", ACTOR, po["pr_id"])
            entry = doc_entry(f, kind, ACTOR)
            if kind not in have_sup:
                sup_docs.append(entry)
            if kind not in have_po:
                po_docs.append(entry)
    await db.proc_suppliers.update_one({"supplier_id": sup["supplier_id"]}, {"$set": {"iec_code": IEC, "rcmc": GJEPC, "updated_at": now}, **({"$push": {"documents": {"$each": sup_docs}}} if sup_docs else {})})
    hist = {"at": now, "by": ACTOR, "action": "import_details_updated", "note": "Purity per line + pure weight by group; IEC & GJEPC certificates attached (not sent)"}
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"lines": lines, "import_details.pure_summary": PURE, "updated_at": now},
                                                                      "$push": {"history": hist, **({"attachments": {"$each": po_docs}} if po_docs else {})}})
    pure_txt = ", ".join("%s %s %s" % (x["label"], x["purity"], x["pure_weight"]) for x in PURE)
    await db.proc_audit.insert_one({"at": now, "by": ACTOR, "action": "po_import_details", "entity_type": "purchase_order", "entity_id": po["po_id"], "number": po["number"],
                                    "note": f"Pure weights {pure_txt} · IEC {IEC} · GJEPC {GJEPC}", "branch": po.get("branch") or ""})
    print("applied · supplier docs +", len(sup_docs), "· PO attachments +", len(po_docs))


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
