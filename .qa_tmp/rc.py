import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from routes.procurement_quotescan import review_check, CreateIn
async def main():
    scan = {"lines": [{"x": 1}], "check": {"vat_pct": 5.0, "doc_final": 2646.0}}
    mk = lambda ln, **kw: CreateIn(branch="HO", supplier={"name": "QA"}, lines=[ln], **kw)
    r = await review_check(scan, mk({"description": "A", "qty": 2, "unit_price": 50, "line_total": 100, "list_price": 60}, vat_applies=True, final_amount=105))
    print("list w/o disc mismatch ->", r["ok"], r["problem"])
    r = await review_check(scan, mk({"description": "A", "qty": 2, "unit_price": 1260, "line_total": 2520, "list_price": 1260}, vat_applies=True, final_amount=2646))
    print("list w/o disc ok ->", r["ok"])
    r = await review_check(scan, mk({"description": "A", "qty": 1, "unit_price": 39000, "line_total": 39000, "list_price": 45508, "discount": 6508}, vat_applies=True, final_amount=40950))
    print("afra ok ->", r["ok"], r["total_incl_vat"])
    r = await review_check(scan, mk({"description": "A", "qty": 2, "unit_price": 1260, "line_total": 2520}, vat_applies=True, final_amount=2646.9))
    print("0.9 diff ->", r["ok"])
asyncio.run(main())
