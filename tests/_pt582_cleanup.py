# pt.582 (copy of the pt.580 cleanup + ack tokens) — removes ONLY the records listed in /tmp/pt582_created.json (by id) and rewinds counters if they are still the last numbers
import asyncio, sys, json, requests, os
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
C = json.load(open("/tmp/pt582_created.json"))
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
EXTRA_SCANS = sys.argv[1:]   # e.g. the pre-existing QA scan to discard
async def main():
    prs, pos, qs, sups = C.get("prs", []), C.get("pos", []), C.get("quotes", []), C.get("suppliers", [])
    nums = {"PR-2026": [], "PO-2026": [], "SUP-2026": []}
    async for r in db.proc_requisitions.find({"pr_id": {"$in": prs}}, {"number": 1}): nums["PR-2026"].append(r["number"])
    async for r in db.proc_purchase_orders.find({"po_id": {"$in": pos}}, {"number": 1}): nums["PO-2026"].append(r["number"])
    async for r in db.proc_suppliers.find({"supplier_id": {"$in": sups}, "name": {"$regex": "^QA-TEST-582"}}, {"code": 1}): nums["SUP-2026"].append(r["code"])
    ids = prs + pos + qs + sups
    for coll in ("proc_signature_nudge_log", "proc_notify_log", "proc_sign_tokens"):
        for f in ("pr_id", "po_id"):
            r = await db[coll].delete_many({f: {"$in": prs + pos}}); print(coll, f, r.deleted_count)
    print("ack tokens", (await db.proc_po_ack_tokens.delete_many({"po_id": {"$in": pos}})).deleted_count)
    print("audit", (await db.proc_audit.delete_many({"entity_id": {"$in": ids}})).deleted_count)
    print("po", (await db.proc_purchase_orders.delete_many({"po_id": {"$in": pos}})).deleted_count)
    print("quotes", (await db.proc_quotations.delete_many({"quote_id": {"$in": qs}})).deleted_count)
    print("prs", (await db.proc_requisitions.delete_many({"pr_id": {"$in": prs}})).deleted_count)
    print("sups", (await db.proc_suppliers.delete_many({"supplier_id": {"$in": sups}, "name": {"$regex": "^QA-TEST-582"}})).deleted_count)
    print("files", (await db.proc_files.update_many({"pr_id": {"$in": prs}}, {"$set": {"deleted": True, "pr_id": None}})).modified_count)
    print("created scans -> discarded", (await db.proc_quote_scans.update_many({"scan_id": {"$in": C.get("scans", [])}, "status": {"$in": ["created", "creating"]}}, {"$set": {"status": "discarded"}})).modified_count)
    for k, lst in nums.items():
        if not lst: continue
        top = max(int(n.rsplit("-", 1)[1]) for n in lst)
        cnt = await db.proc_counters.find_one({"key": k})
        others = await (db.proc_requisitions if k == "PR-2026" else db.proc_purchase_orders if k == "PO-2026" else db.proc_suppliers).count_documents({("code" if k == "SUP-2026" else "number"): {"$in": lst}})
        if cnt and cnt["seq"] == top and others == 0:
            new = top - len(lst)
            await db.proc_counters.update_one({"key": k, "seq": top}, {"$set": {"seq": new}}); print("rewound", k, top, "->", new)
        else:
            print("not rewound", k, cnt and cnt["seq"], lst)
    tok = requests.post(f"{B}/api/login", json={"employee_id": "9001", "password": os.environ["QA_ADMIN_PASSWORD"]}, timeout=60).json()["access_token"]
    for sid in C.get("scans", []) + EXTRA_SCANS:
        r = requests.post(f"{B}/api/procurement/quote-scan/{sid}/discard", headers={"Authorization": f"Bearer {tok}"}, timeout=90)
        print("discard", sid[:8], r.status_code, r.text[:80])
asyncio.run(main())
