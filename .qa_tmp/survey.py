import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
from collections import Counter


async def main():
    pos = await db.proc_purchase_orders.find({}, {"_id": 0, "history": 0}).to_list(5000)
    print("POs", len(pos), Counter(p.get("status") for p in pos))
    print("currency", Counter(p.get("currency") for p in pos), "vat_pct", Counter(p.get("vat_pct") for p in pos))
    for p in pos:
        sub, vat, tot = float(p.get("subtotal") or 0), float(p.get("vat_amount") or 0), float(p.get("total") or 0)
        lsum = round(sum(float(l.get("total") or 0) for l in p.get("lines") or []), 2)
        flags = []
        if abs(sub + vat - tot) > 0.01: flags.append("sub+vat!=total")
        if abs(lsum - sub) > 0.01: flags.append(f"lines {lsum}!=sub")
        if vat == 0 and (p.get("currency") or "AED") == "AED" and p.get("status") != "cancelled": flags.append("noVAT-AED")
        for l in p.get("lines") or []:
            if not l.get("price_is_total") and abs(float(l.get("qty") or 0) * float(l.get("unit_price") or 0) - float(l.get("total") or 0)) > 0.02:
                flags.append("line qty*price!=total")
        if flags:
            print(p["number"], p.get("status"), p.get("currency"), (p.get("supplier") or {}).get("name"), sub, vat, tot, p.get("pr_number"), flags)
    # scanned quotations whose line total < qty*unit_price (discount the old reader dropped)
    print("--- scans with a hidden discount")
    async for s in db.proc_quote_scans.find({"status": "created"}, {"_id": 0, "scan_id": 1, "lines": 1, "pr_number": 1, "po_number": 1, "supplier.name": 1, "total": 1, "vat_amount": 1, "check": 1}):
        for l in s.get("lines") or []:
            g = float(l.get("qty") or 0) * float(l.get("unit_price") or 0)
            if abs(g - float(l.get("total") or 0)) > 0.02:
                print(s.get("pr_number"), s.get("po_number"), s["supplier"].get("name"), l.get("description")[:40], l.get("qty"), l.get("unit_price"), l.get("total"))
asyncio.run(main())
