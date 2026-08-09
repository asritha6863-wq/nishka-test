"""One-shot GCGB normalisation backfill (pt.126.9).

Reclassifies existing sales_invoices coins/bars from GJW -> GCGB using the SAME
canonical rule as the ingest pipeline. Idempotent. Bypasses the HTTP Safety-Mode
middleware by writing straight to the shared Mongo (user-approved to run live).

Run: cd /app/backend && python scripts/run_gcgb_backfill.py
"""
import asyncio
from database import db
from routes.excel_upload import _gcgb_backfill_filter, SALES_COLLECTION


async def main():
    filt = _gcgb_backfill_filter()
    before = await db[SALES_COLLECTION].count_documents(filt)
    total_gjw = await db[SALES_COLLECTION].count_documents({"article_type": "GJW"})
    print(f"Candidates (GJW coins/bars): {before}  |  total GJW before: {total_gjw}")
    if before == 0:
        print("Nothing to reclassify. Already normalised.")
        return
    res = await db[SALES_COLLECTION].update_many(filt, {"$set": {"article_type": "GCGB"}})
    remaining = await db[SALES_COLLECTION].count_documents(filt)
    gcgb_total = await db[SALES_COLLECTION].count_documents({"article_type": "GCGB"})
    print(f"matched={res.matched_count}  modified={res.modified_count}  remaining_candidates={remaining}")
    print(f"total GCGB now: {gcgb_total}")


if __name__ == "__main__":
    asyncio.run(main())
