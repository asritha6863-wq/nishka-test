import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
from routes.procurement import po_pdf_context, get_settings
from helpers.po_pdf import build_po_pdf
import fitz
async def main():
    s = await get_settings()
    for n in sys.argv[1:]:
        po = await db.proc_purchase_orders.find_one({"number": n}, {"_id": 0})
        ctx = await po_pdf_context(po, s)
        pdf = build_po_pdf(ctx)
        with fitz.open(stream=pdf, filetype="pdf") as d:
            d[0].get_pixmap(dpi=90).save(f"/tmp/{n}.png")
            print(n, len(d), "pages")
asyncio.run(main())
