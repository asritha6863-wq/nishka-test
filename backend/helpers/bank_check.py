"""pt.556 — bank details on a scanned bill vs the supplier's card. A difference must be confirmed with the supplier by phone before the
bill is paid (payment-diversion fraud guard); the confirmed details then replace the card's (old ones kept in the supplier's bank_history)."""
import re
from typing import Optional

KEYS = ("bank_name", "bank_account", "bank_ifsc", "bank_iban", "bank_swift", "bank_branch", "bank_beneficiary")
COMPARED = {"bank_account": "Account no.", "bank_iban": "IBAN", "bank_ifsc": "IFSC", "bank_swift": "SWIFT"}   # identifiers only — names / branches are spelt many ways


def clean(d: Optional[dict]) -> dict:
    return {k: str((d or {}).get(k) or "").strip()[:80] for k in KEYS if str((d or {}).get(k) or "").strip()}


def _n(k: str, v) -> str:
    v = str(v or "").upper()
    return re.sub(r"\D", "", v) if k == "bank_account" else re.sub(r"[^0-9A-Z]", "", v)


def diff(card: Optional[dict], bill_bank: Optional[dict]) -> list:
    """[{field, label, card, bill}] where both sides have the identifier and it differs; [] = same, or nothing to compare."""
    b = clean(bill_bank)
    out = []
    for k, label in COMPARED.items():
        cv, bv = str((card or {}).get(k) or "").strip(), b.get(k, "")
        if cv and bv and _n(k, cv) != _n(k, bv):
            out.append({"field": k, "label": label, "card": cv, "bill": bv})
    return out
