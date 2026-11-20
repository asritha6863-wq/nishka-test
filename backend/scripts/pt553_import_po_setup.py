"""pt.553 one-off (owner request, idempotent): Nishka TRN 104111705000003 + Trade Licence 1155846 in Procurement settings, and the
Vaishnavi Gems and Jewels supplier card exactly as on the owner's PO-IMP-2026-0147 sample (address, IEC, PAN, GSTIN, RCMC, bank + USD
intermediary banks, contact). Run: cd /app/backend && python3 scripts/pt553_import_po_setup.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.553)"}
SETTINGS = {"company_trn": "104111705000003", "company_trade_licence": "1155846"}
VAISHNAVI = {
    "address": "NC Vijawargiya Arcade, 3rd Floor, Plot No. 101, Near Pillar No. 143, Attapur",
    "address2": "Hyderabad – 500048, Telangana, India",
    "country": "India", "tax_label": "GSTIN", "currency": "USD",
    "iec_code": "0903004895", "pan": "AADFV5909Q", "trn": "36AADFV5909Q1ZG", "rcmc": "GJEPC/RO-CHE/7000004731/M/IV",
    "bank_beneficiary": "Vaishnavi Gems and Jewels", "bank_name": "City Union Bank Limited", "bank_account": "512020010010973", "bank_swift": "CIUBIN5M",
    "bank_intermediaries": [
        {"bank": "Standard Chartered Bank, New York", "swift": "SCBLUS33", "routing": "026002561", "account": "3582021645001"},
        {"bank": "Wells Fargo Bank, New York", "swift": "PNBPUS3NNYC", "routing": "026005092", "account": "2000193008768"},
    ],
    "contact_person": "Mr. Asish Vijaywargi", "phone": "+91 93910 44259", "email": "vgjorders@yahoo.com",
}


async def main():
    s = await db.proc_settings.find_one({"key": P.SETTINGS_KEY}, {"_id": 0, **{k: 1 for k in SETTINGS}}) or {}
    diff = {k: v for k, v in SETTINGS.items() if s.get(k) != v}
    if diff:
        await db.proc_settings.update_one({"key": P.SETTINGS_KEY}, {"$set": {**diff, "updated_at": P._now(), "updated_by": ACTOR}}, upsert=True)
        await P._audit(ACTOR, "settings_updated", "settings", P.SETTINGS_KEY, "", "; ".join(f"{k}: {s.get(k) or '—'} → {v}" for k, v in diff.items()))
    print("settings changed:", diff or "none")

    sup = await db.proc_suppliers.find_one({"name_lc": "vaishnavi gems and jewels"}, {"_id": 0})
    if not sup:
        print("Vaishnavi Gems and Jewels not found")
        return
    diff = {k: v for k, v in VAISHNAVI.items() if sup.get(k) != v}
    if diff:
        await db.proc_suppliers.update_one({"supplier_id": sup["supplier_id"]}, {"$set": {**diff, "updated_at": P._now(), "updated_by": ACTOR}})
        await P._audit(ACTOR, "supplier_updated", "supplier", sup["supplier_id"], sup.get("code", ""), "Card updated from the PO-IMP-2026-0147 sample: " + ", ".join(diff))
    print("Vaishnavi fields changed:", list(diff) or "none")


asyncio.run(main())
