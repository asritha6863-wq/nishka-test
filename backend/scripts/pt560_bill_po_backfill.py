"""pt.560 — backfill: every approved / paid bill (proc_invoices source bill_request) without a PO gets its bill PO (status 'billed').
Run: cd /app/backend && python3 scripts/pt560_bill_po_backfill.py [--apply]"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")


async def main(apply: bool):
    from routes.procurement_bill_po import backfill
    rows = await backfill({"employee_id": "system", "name": "Nishka One (bill PO backfill pt.560)"}, apply=apply)
    for r in rows:
        print(r)
    print(f"{len(rows)} bill(s)", "applied" if apply else "— dry run, add --apply")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
