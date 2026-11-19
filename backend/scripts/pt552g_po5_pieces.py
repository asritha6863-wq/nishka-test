"""pt.552g one-off (owner request, idempotent): PO-2026-0005 (Uday Jewellery) — the lines were 1 each; put the real number of pieces on them,
keeping every line's value (each line becomes 'Total value (no ×)', the unit price is only derived): Precious 191 · Polki 41 · Uncut 3 · Precious 26.
Also on request PR-2026-0162 and its quotation so receiving / invoices match. Issued PO → version + 1 (re-send it to the supplier from the PO page).
Run: cd /app/backend && python3 scripts/pt552g_po5_pieces.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.552g)"}
PO_NO = "PO-2026-0005"
PIECES = [("PRECIOUS ORNAMENTS", 191), ("POLKI ORNAMENTS", 41), ("UNCUT ORNAMENTS", 3), ("PRECIOUS ORNAMENTS", 26)]   # in line order


def _apply(lines: list, total_key: str, price_key: str) -> list:
    assert [ln["description"] for ln in lines] == [d for d, _ in PIECES], [ln["description"] for ln in lines]
    out = []
    for ln, (_, n) in zip(lines, PIECES):
        total = float(ln.get(total_key) or 0)
        out.append({**ln, "qty": float(n), "unit": "pcs", "price_is_total": True, price_key: round(total / n, 4)})
    return out


async def main():
    po = await db.proc_purchase_orders.find_one({"number": PO_NO}, {"_id": 0})
    if [ln["qty"] for ln in po["lines"]] == [float(n) for _, n in PIECES]:
        print(PO_NO, "already has the pieces")
        return
    assert po["status"] == "issued" and not any(float(ln.get("received_qty") or 0) or float(ln.get("invoiced_qty") or 0) for ln in po["lines"]), "goods / invoices already booked"
    lines = _apply(po["lines"], "total", "unit_price")
    assert abs(sum(ln["total"] for ln in lines) - float(po["subtotal"])) < 0.01
    version = int(po.get("version") or 0) + 1
    note = "Pieces set on the owner's request (line values unchanged, priced for the whole line): " + " · ".join(f"{d.title()} {n}" for d, n in PIECES) + f" → version {version}"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"lines": lines, "version": version, "updated_at": P._now()},
                                                                     "$push": {"history": P._hist(ACTOR, "lines_pieces", note)}})
    pr = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0, "lines": 1, "number": 1})
    await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$set": {"lines": _apply(pr["lines"], "est_total", "est_unit_price")},
                                                                  "$push": {"history": P._hist(ACTOR, "lines_pieces", note.split(" → ")[0])}})
    if po.get("quote_id"):
        q = await db.proc_quotations.find_one({"quote_id": po["quote_id"]}, {"_id": 0, "lines": 1})
        if q and len(q.get("lines") or []) == len(PIECES):
            qlines = [{**ln, "qty": float(n), "unit_price": round(float(ln.get("total") or 0) / n, 4)} for ln, (_, n) in zip(q["lines"], PIECES)]
            await db.proc_quotations.update_one({"quote_id": po["quote_id"]}, {"$set": {"lines": qlines}})
    await P._audit(ACTOR, "po_lines_pieces", "purchase_order", po["po_id"], PO_NO, note, po.get("branch") or "")
    print(note)


asyncio.run(main())
