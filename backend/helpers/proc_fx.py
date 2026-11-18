"""pt.544 — Procurement currencies (AED · USD · INR). Rates start from Procurement Settings (else the Travel module's rates)
and are frozen on each request, so an old PO never changes when the company rate moves. Rates use Travel's convention:
fx_per_aed = units of the currency per 1 AED (USD ≈ 0.2725, INR ≈ 26)."""
from typing import Optional

CURRENCIES = ("AED", "USD", "INR")
WEIGHT_CATEGORIES = ("gold_stock", "diamond_stock", "jewellery")   # gross / net weight boxes on these requests only
PAYMENT_CONDITIONS_DEFAULT = ["Advance payment prior to delivery", "Payment on delivery", "50% advance, balance on delivery", "Credit 30 days"]


def r2(v) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def norm(cur) -> str:
    c = str(cur or "AED").strip().upper()
    return c if c in CURRENCIES else "AED"


async def default_rates(settings: dict) -> dict:
    """{USD, INR} per AED — Procurement's own rates when set, else the Travel module's."""
    own = {k: float(v) for k, v in (settings.get("fx_per_aed") or {}).items() if k in CURRENCIES and k != "AED" and float(v or 0) > 0}
    if len(own) == 2:
        return own
    from routes.travel import get_settings as travel_settings
    tr = (await travel_settings()).get("fx_per_aed") or {}
    return {c: own.get(c) or float(tr.get(c) or 0) for c in ("USD", "INR")}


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
    if cur == "AED":
        return money(v)
    return f"{money(v, cur)} (≈ {money(to_aed(v, cur, doc.get('fx_per_aed')))})"


def pr_money(pr: dict) -> str:
    """A request's estimate: est_total is ALWAYS the AED value (approval limits + budgets); est_total_fc is in the request currency."""
    cur = norm(pr.get("currency"))
    if cur == "AED":
        return money(pr.get("est_total"))
    return f"{money(pr.get('est_total_fc'), cur)} (≈ {money(pr.get('est_total'))})"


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
