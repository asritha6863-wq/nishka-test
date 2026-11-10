"""pt.489 — one-time, idempotent: scheme paid counts from the paid AMOUNT (the POS 'No. of Installment' is the count DUE).
Also drops 'paid since last report' entries that were only the due count rising, and fixes the batch tallies.
Usage: python3 scripts/pt489_fix_scheme_paid_counts.py [--apply]"""
import asyncio
import sys
from collections import Counter
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
APPLY = "--apply" in sys.argv


async def main():
    from pymongo import UpdateOne
    from database import db
    from routes.scheme_targets import BATCHES, COL, paid_count
    rows = await db[COL].find({"source": "pos_report", "paid_count_fixed_at": {"$exists": False}},
                              {"_id": 0, "invoice_number": 1, "installments_paid": 1, "installments_total": 1, "paid_amount": 1,
                               "first_installment_amount": 1, "paid_history": 1, "last_paid_progress": 1}).to_list(None)
    now = datetime.now(timezone.utc)
    ops, stats, batch_fix = [], Counter(), {}
    for r in rows:
        inst = float(r.get("first_installment_amount") or 0)
        due = int(r.get("installments_paid") or 0)
        paid = paid_count(r.get("paid_amount"), inst, r.get("installments_total"), due)
        hist = []
        for h in r.get("paid_history") or []:
            if float(h.get("amount_to") or 0) <= float(h.get("amount_from") or 0) + 0.5:
                stats["false_progress_dropped"] += 1
                continue
            hist.append({**h, "from": paid_count(h.get("amount_from"), inst, r.get("installments_total"), h.get("from") or 0),
                         "to": paid_count(h.get("amount_to"), inst, r.get("installments_total"), h.get("to") or 0)})
            b = batch_fix.setdefault(h.get("batch_id"), Counter())
            b["n"] += 1
            b["amount"] += max(0.0, float(h.get("amount_to") or 0) - float(h.get("amount_from") or 0))
            b["recovered"] += int(bool(h.get("was_overdue")))
        st: dict = {"installments_due": due, "installments_paid": paid, "paid_count_fixed_at": now, "paid_history": hist}
        un: dict = {}
        if hist:
            st["last_paid_progress"] = hist[-1]
        elif r.get("last_paid_progress"):
            un["last_paid_progress"] = ""
        stats["changed" if paid != due else "same"] += 1
        ops.append(UpdateOne({"invoice_number": r["invoice_number"], "source": "pos_report"}, {"$set": st, **({"$unset": un} if un else {})}))
    print("rows:", len(rows), dict(stats))
    batches = await db[BATCHES].find({"paid_progress": {"$gt": 0}}, {"_id": 0, "batch_id": 1, "paid_progress": 1, "paid_progress_amount": 1, "recovered_from_overdue": 1}).to_list(None)
    for b in batches:
        f = batch_fix.get(b["batch_id"], Counter())
        print("batch", b["batch_id"][:8], "paid_progress", b["paid_progress"], "→", f["n"], "| recovered", b.get("recovered_from_overdue"), "→", f["recovered"], "| AED", b.get("paid_progress_amount"), "→", round(f["amount"], 2))
    if not APPLY:
        print("dry run — pass --apply to write")
        return
    for i in range(0, len(ops), 500):
        await db[COL].bulk_write(ops[i:i + 500], ordered=False)
    for b in batches:
        f = batch_fix.get(b["batch_id"], Counter())
        await db[BATCHES].update_one({"batch_id": b["batch_id"]}, {"$set": {"paid_progress": f["n"], "recovered_from_overdue": f["recovered"],
                                                                           "paid_progress_amount": round(f["amount"], 2), "paid_progress_fixed_pt489": True}})
    from routes.scheme_crm import refresh_crm
    print("crm refreshed:", await refresh_crm())


asyncio.run(main())
