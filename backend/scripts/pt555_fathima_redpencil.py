"""pt.555 one-off (owner request, idempotent): (1) Fathima (213) sees only the requests / POs she raised — Settings own_requests_only_ids;
(2) Red Pencil Advertising LLP registered as a supplier from the scanned bill RPA/26-27/084 (India, GSTIN, PAN / IEC, e-mail, SBI bank);
(3) her draft bill request PR-2026-0164 linked to it and switched to USD 7,470.00 at the company rate (AED value for approvals / budget).
Run: cd /app/backend && python3 scripts/pt555_fathima_redpencil.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from helpers import proc_fx as fx  # noqa: E402
from routes import procurement as P  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.555)"}
RED_PENCIL = {
    "name": "Red Pencil Advertising LLP", "contact_person": "", "phone": "", "email": "mani@redpencil.co.in", "website": "",
    "address": "No.43, WeWork Galaxy, Residency Rd, Shanthala Nagar, Ashok Nagar", "address2": "Bengaluru – 560025, Karnataka, India",
    "country": "India", "trn": "29AATFR6190B1ZR", "iec_code": "AATFR6190B", "pan": "AATFR6190B", "rcmc": "",
    "bank_beneficiary": "Red Pencil Advertising LLP", "bank_name": "State Bank of India", "bank_account": "62456097398", "bank_swift": "",
    "bank_ifsc": "SBIN0020633", "bank_branch": "Jayanagar 5th Block", "bank_iban": "", "bank_intermediaries": [],
    "payment_terms": "Immediate", "lead_time_days": 0, "categories": ["marketing"], "rating": 0, "notes": "Registered from scanned bill RPA/26-27/084 (CIN AAF-6136)", "is_active": True,
}


async def main():
    s = await db.proc_settings.find_one({"key": P.SETTINGS_KEY}, {"_id": 0, "own_requests_only_ids": 1}) or {}
    ids = [str(x) for x in (s.get("own_requests_only_ids") or [])]
    if "213" not in ids:
        await db.proc_settings.update_one({"key": P.SETTINGS_KEY}, {"$set": {"own_requests_only_ids": ids + ["213"], "updated_at": P._now(), "updated_by": ACTOR}}, upsert=True)
        await P._audit(ACTOR, "settings_updated", "settings", P.SETTINGS_KEY, "", "own_requests_only_ids: + 213 (Fathima sees only her own requests / POs)")
    print("own_requests_only_ids", (await db.proc_settings.find_one({"key": P.SETTINGS_KEY}, {"_id": 0, "own_requests_only_ids": 1})))

    sup = await db.proc_suppliers.find_one({"name_lc": RED_PENCIL["name"].lower()}, {"_id": 0})
    if not sup:
        body = P.SupplierIn(**RED_PENCIL)
        sup = {**body.model_dump(), **P._supplier_tax(body)}
        sup.update({"supplier_id": P.uuid.uuid4().__str__(), "code": await P.next_number("SUP"), "name": RED_PENCIL["name"], "name_lc": RED_PENCIL["name"].lower(),
                    "created_at": P._now(), "created_by": ACTOR})
        await db.proc_suppliers.insert_one(dict(sup))
        await P._audit(ACTOR, "supplier_created", "supplier", sup["supplier_id"], sup["code"], "Red Pencil Advertising LLP — from the scanned bill RPA/26-27/084")
        print("supplier created", sup["code"])
    else:
        print("supplier exists", sup["code"])

    pr = await db.proc_requisitions.find_one({"number": "PR-2026-0164"}, {"_id": 0})
    if not pr:
        print("PR-2026-0164 not found")
        return
    if pr.get("status") != "draft":
        print("PR-2026-0164 is no longer a draft — left as it is:", pr.get("status"))
        return
    settings = await P.get_settings()
    rate = float((await fx.default_rates(settings)).get("USD") or 0)
    amount = float((pr.get("bill") or {}).get("amount_incl_vat") or 7470.0)
    upd = {"bill.supplier_id": sup["supplier_id"], "bill.supplier_name": sup["name"], "bill.vat_amount": 0.0}
    if pr.get("currency") != "USD":
        upd.update({"currency": "USD", "fx_per_aed": round(rate, 6), "fx_text": fx.rate_text("USD", rate), "est_total_fc": round(amount, 2), "est_total": fx.to_aed(amount, "USD", rate), "vat_applies": False})
    if any((pr.get("bill") or {}).get(k.split(".")[1]) != v for k, v in upd.items() if k.startswith("bill.")) or "currency" in upd:
        note = f"Bill is in USD (Indian agency billed in dollars) — USD {amount:,.2f} ≈ AED {fx.to_aed(amount, 'USD', rate):,.2f}; supplier linked to {sup['code']} {sup['name']}"
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {**upd, "updated_at": P._now()}, "$push": {"history": P._hist(ACTOR, "updated", note)}})
        await P._audit(ACTOR, "pr_updated", "requisition", pr["pr_id"], pr["number"], note, pr.get("branch", ""))
        print(note)
    else:
        print("PR-2026-0164 already USD + linked")


asyncio.run(main())
