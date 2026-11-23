"""pt.544 — Procurement currencies: local purchases in AED, imports in USD only (pt.545 — no INR; Indian suppliers are paid in USD).
Rates start from Procurement Settings (else the Travel module's rates) and are frozen on each request, so an old PO never changes
when the company rate moves. Rates use Travel's convention: fx_per_aed = units of the currency per 1 AED (USD ≈ 0.2725)."""
import re
from typing import Optional

CURRENCIES = ("AED", "USD")   # purchases: local AED, imports USD only
BILL_CURRENCIES = ("AED", "USD", "INR")   # pt.556 — a bill is paid in the currency printed on it (Indian agencies billing in rupees too)
RATE_CURRENCIES = ("USD", "INR")
# pt.545 — supplier country → tax number + the only currency it can be ordered in
SUPPLIER_COUNTRIES = ("UAE", "India", "Other")
TAX_LABELS = {"UAE": "TRN", "India": "GSTIN"}
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")   # 2-digit state · 10-char PAN · entity no. · Z · check char
WEIGHT_CATEGORIES = ("gold_stock", "diamond_stock", "jewellery")   # gross / net weight boxes on these requests only
PAYMENT_CONDITIONS_DEFAULT = ["Advance payment prior to delivery", "Payment on delivery", "50% advance, balance on delivery", "Credit 30 days"]
# pt.552 — 'Diamond Ornaments' requests can mix ornament types; each line names its own (key, name, words that suggest it); 'other' = typed in
ORNAMENT_CATEGORIES = WEIGHT_CATEGORIES
ORNAMENT_TYPES = (("gold", "Gold", ("gold", "22k", "21k", "24k", "18k", "916", "karat", "kt", "coin", "bar")),
                  ("studded", "Studded / Diamond", ("studded", "stone", "cz", "zircon", "diamond", "dmd", "solitaire")),
                  ("silver", "Silver", ("silver", "925")),
                  ("platinum", "Platinum", ("platinum", "pt950")),
                  ("other", "Other", ()))
ORNAMENT_NAMES = {k: n for k, n, _ in ORNAMENT_TYPES}
_GUESS_ORDER = ("platinum", "silver", "studded", "gold")


def ornament_text(ln: dict) -> str:
    """'Gold Ornaments' · 'Studded / Diamond Ornaments' · the requester's own words for 'other' ('' when the line has no type)."""
    key = (ln or {}).get("ornament_type") or ""
    if key == "other":
        return str(ln.get("ornament_other") or "").strip()
    n = ORNAMENT_NAMES.get(key, "")
    return f"{n} Ornaments" if n else ""


def guess_ornament(text: str) -> Optional[str]:
    words = set(re.findall(r"[a-z0-9]+", str(text or "").lower()))
    words |= {w[:-1] for w in words if w.endswith("s")}
    words_of = {k: w for k, _, w in ORNAMENT_TYPES}
    return next((k for k in _GUESS_ORDER if words & set(words_of[k])), None)


def r2(v) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def norm(cur) -> str:
    c = str(cur or "AED").strip().upper()
    return c if c in BILL_CURRENCIES else "AED"   # pt.556 — INR (bills) kept


async def default_rates(settings: dict) -> dict:
    """{USD} per AED — Procurement's own rate when set, else the Travel module's."""
    own = {k: float(v) for k, v in (settings.get("fx_per_aed") or {}).items() if k in RATE_CURRENCIES and float(v or 0) > 0}
    if len(own) == len(RATE_CURRENCIES):
        return own
    from routes.travel import get_settings as travel_settings
    tr = (await travel_settings()).get("fx_per_aed") or {}
    return {c: own.get(c) or float(tr.get(c) or 0) for c in RATE_CURRENCIES}


def supplier_country(sup: Optional[dict]) -> str:
    c = str((sup or {}).get("country") or "").strip()
    return next((x for x in SUPPLIER_COUNTRIES if x.lower() == c.lower()), "")


def supplier_currency(sup: Optional[dict]) -> Optional[str]:
    """UAE → AED (local) · India / other countries → USD (import). None when the supplier has no country yet (older records)."""
    c = supplier_country(sup)
    return None if not c else ("AED" if c == "UAE" else "USD")


def tax_label(country: str) -> str:
    return TAX_LABELS.get(country, "Tax no.")


def clean_iec(value) -> str:
    """pt.552 — Indian exporter's IEC (DGFT Importer-Exporter Code): exactly 10 letters / numbers. Blank allowed. Raises ValueError."""
    v = re.sub(r"[\s\-]", "", str(value or "")).upper()
    if v and not re.fullmatch(r"[A-Z0-9]{10}", v):
        raise ValueError(f"The IEC code is exactly 10 letters / numbers — '{v}' has {len(v)}")
    return v


def is_import(sup: Optional[dict]) -> bool:
    """pt.552 — supplier outside the UAE (India / other country) → an import PO."""
    return supplier_country(sup) in ("India", "Other")


def clean_tax_no(country: str, value) -> str:
    """UAE TRN = 15 digits · Indian GSTIN = 15 characters (e.g. 27AAPFU0939F1ZV). Blank is allowed. Raises ValueError with a plain message."""
    v = re.sub(r"[\s\-]", "", str(value or "")).upper()
    if not v:
        return ""
    if country == "UAE" and not re.fullmatch(r"\d{15}", v):
        raise ValueError(f"UAE TRN must be exactly 15 digits (you typed {len(v)} characters)")
    if country == "India" and not GSTIN_RE.match(v):
        raise ValueError("Indian GSTIN must be 15 characters: 2-digit state code + 10-character PAN + 3 characters, e.g. 27AAPFU0939F1ZV" + (f" (you typed {len(v)})" if len(v) != 15 else ""))
    return v[:30]


def currency_clash(pr_cur: str, sup: Optional[dict]) -> str:
    """Plain message when this supplier cannot be ordered in the request's currency ('' when fine)."""
    need = supplier_currency(sup)
    if not need or need == norm(pr_cur):
        return ""
    if need == "USD":
        return f"{sup.get('name') or 'This supplier'} is an import supplier ({supplier_country(sup)}) — imports are in US Dollars only. This request is in AED: raise it as an Import · USD request."
    return f"{sup.get('name') or 'This supplier'} is a UAE supplier — local purchases are in AED only. This request is in USD: raise it as a Local · AED request."


def to_aed(amount, cur: str, fx_per_aed) -> float:
    cur = norm(cur)
    if cur == "AED":
        return r2(amount)
    rate = float(fx_per_aed or 0)
    return r2(float(amount or 0) / rate) if rate > 0 else 0.0


def rate_text(cur: str, fx_per_aed) -> str:
    cur = norm(cur)
    rate = float(fx_per_aed or 0)
    if cur == "AED" or rate <= 0:
        return ""
    if cur == "USD":
        return f"1 USD = {1 / rate:,.4f} AED"
    return f"1 AED = {rate:,.2f} {cur}"


def money(v, cur: Optional[str] = "AED") -> str:
    return f"{norm(cur)} {float(v or 0):,.2f}"


def doc_money(doc: dict, key: str = "total", value=None) -> str:
    """'USD 600,000.00 (≈ AED 2,202,000.00)' for a foreign-currency PO / quote / invoice / payment, 'AED 7,000.00' otherwise."""
    cur = norm(doc.get("currency"))
    v = doc.get(key) if value is None else value
    tag = " incl. VAT" if key == "total" and value is None and float(doc.get("vat_amount") or 0) > 0 else ""   # pt.580
    if cur == "AED":
        return money(v) + tag
    return f"{money(v, cur)}{tag} (≈ {money(to_aed(v, cur, doc.get('fx_per_aed')))})"


def pr_money(pr: dict) -> str:
    """A request's amount: est_total is ALWAYS the AED value INCLUDING VAT (pt.580 — approval limits, budgets, dashboards); est_total_fc is in the request currency."""
    cur = norm(pr.get("currency"))
    tag = " incl. VAT" if float(pr.get("est_vat") or 0) > 0 else ""
    if cur == "AED":
        return money(pr.get("est_total")) + tag
    return f"{money(pr.get('est_total_fc'), cur)}{tag} (≈ {money(pr.get('est_total'))})"


def request_totals(pr: dict, settings: dict) -> dict:
    """pt.580 — owner: every procurement amount is shown and approved INCLUDING VAT. Lines stay before VAT (after any discount);
    est_total(_fc) = lines + VAT, est_subtotal(_fc) = lines, est_vat(_fc) = the VAT. A bill is priced by its amount incl. VAT."""
    cur, rate = norm(pr.get("currency")), pr.get("fx_per_aed")
    rtype = pr.get("request_type") or "purchase"
    bill = pr.get("bill") or {}
    if rtype == "bill" and bill:
        total, vat = r2(bill.get("amount_incl_vat")), r2(bill.get("vat_amount") or 0)
        sub = r2(total - vat)
        pct = round(vat / sub * 100, 2) if sub > 0 else 0.0
    else:
        sub = r2(sum(float(ln.get("est_total") or 0) for ln in pr.get("lines") or []))
        pct = vat_pct_for(pr, settings) if rtype == "purchase" else 0.0
        vat = r2(sub * pct / 100)
        total = r2(sub + vat)
    total_aed, vat_aed = to_aed(total, cur, rate), to_aed(vat, cur, rate)
    return {"est_subtotal_fc": sub, "est_vat_fc": vat, "est_total_fc": total, "est_vat_pct": pct,
            "est_subtotal": r2(total_aed - vat_aed), "est_vat": vat_aed, "est_total": total_aed, "vat_model": 2}


def vat_pct_for(pr: dict, settings: dict) -> float:
    """VAT applies unless the buyer switched it off on the request (default off for USD / INR orders)."""
    applies = pr.get("vat_applies")
    if applies is None:
        applies = norm(pr.get("currency")) == "AED"
    return float(settings.get("vat_pct") or 0) if applies else 0.0


def clean_weight(v, label: str) -> Optional[float]:
    if v in (None, ""):
        return None
    w = round(float(v), 3)
    if w < 0:
        raise ValueError(f"{label} cannot be negative")
    return w
