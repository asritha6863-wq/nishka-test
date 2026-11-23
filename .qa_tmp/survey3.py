import asyncio, sys, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
from helpers import object_storage


async def main():
    for n in sys.argv[1:]:
        po = await db.proc_purchase_orders.find_one({"number": n}, {"_id": 0})
        pr = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0})
        print("=====", n, po.get("status"), "PO lines:", [(l["description"][:30], l["qty"], l["unit_price"], l["total"]) for l in po["lines"]])
        s = await db.proc_quote_scans.find_one({"scan_id": pr.get("quote_scan_id")}, {"_id": 0}) if pr.get("quote_scan_id") else None
        if s:
            print("scan lines:", [(l["description"][:30], l["qty"], l.get("unit_price"), l.get("total")) for l in s["lines"]], "sub", s.get("subtotal"), "vat", s.get("vat_amount"), "tot", s.get("total"))
            f = await db.proc_files.find_one({"file_id": s["file_id"]}, {"_id": 0}) or {}
            sp = f.get("storage_path")
            if sp and f.get("name", "").lower().endswith(".pdf"):
                res = object_storage.get_object(sp)
                import fitz
                with fitz.open(stream=res[0], filetype="pdf") as d:
                    txt = "\n".join(p.get_text() for p in d)
                open(f"/app/.qa_tmp/src_{n}.pdf", "wb").write(res[0])
                print("PDF TEXT:", " | ".join(x.strip() for x in txt.splitlines() if x.strip())[:2500])
            else:
                print("file", f.get("name"), sp)
        hist = [h.get("action") + ": " + str(h.get("note") or h.get("text") or "")[:150] for h in pr.get("history") or []]
        print("PR history:", hist[-8:])
asyncio.run(main())
