import asyncio, sys, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
from routes.procurement import po_pdf_context, get_settings, branch_profile, store_names
from routes.procurement_po_docs import _supplier_html, _wa_supplier_text, _ack_form
from helpers.po_pdf import build_po_pdf
import fitz
async def main():
    s = await get_settings()
    print(await branch_profile("MEENABAZAR"))
    print(await branch_profile("HO"))
    async for po in db.proc_purchase_orders.find({"branch": {"$in": ["MEENA BAZAR", "MEENABAZAR", "KARAMA"]}}, {"_id": 0}):
        ctx = await po_pdf_context(po, s)
        print(po["number"], po["branch"], po["status"], "| deliver:", ctx["deliver_to"], "| invoice:", ctx["invoice_to"])
        pdf = build_po_pdf(ctx)
        with fitz.open(stream=pdf, filetype="pdf") as d:
            d[0].get_pixmap(dpi=80, clip=fitz.Rect(0, 0, 600, 420)).save(f"/tmp/{po['number']}_top.png")
    po = await db.proc_purchase_orders.find_one({"number": "PO-2026-0014"}, {"_id": 0})
    open("/tmp/mail_0014.html", "w").write(_supplier_html(po, s, {"name": "JIJI SAJITHA"}, "", ["Jiji", "Javeed"], "https://example.com/api/procurement/po-ack/TOKEN"))
    print(_wa_supplier_text(po, s, {"name": "JIJI SAJITHA"}, "shahzad.uniforms@gmail.com", True))
    print(po.get("supplier_emails", [{}])[-1].get("by"), po.get("created_by"))
asyncio.run(main())
