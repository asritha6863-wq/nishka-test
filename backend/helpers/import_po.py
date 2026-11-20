"""pt.553 — jewellery IMPORT purchase orders (supplier outside the UAE): which POs get the import layout, the default wording from the
owner's PO-IMP-2026-0147 sample, and per-line metal / purity / stone / pure weight / HS code."""
import re
from typing import Optional

from helpers import proc_fx as fx

JEWELLERY_CATEGORIES = {"diamond_stock", "gold_stock", "jewellery"}
FINENESS = {"24": "999", "22": "916", "21": "875", "18": "750", "14": "585", "9": "375"}
_KARAT = {v: k for k, v in FINENESS.items()}

BUYER_DEFAULT = {"address": "Office No. 227, Al Garhoud Business Center, Al Garhoud, Dubai, UAE", "contact": "Mr. Vibin Baby Nedumala, Director",
                 "phone": "+971 50 927 6916", "email": "scm@nishkajewellery.com"}

TEXTS = {
    "clearance": "UAE import clearance, customs duty & VAT by buyer",
    "carrier": "Insured valuable cargo — Brink's / Transguard",
    "insurance": "By supplier, all risk, until delivery at buyer's premises only",
    "duty_india": "India–UAE CEPA preference claimed — Certificate of Origin required",
    "duty_other": "As per UAE customs tariff — Certificate of Origin required",
    "notes": [
        "Stone details: as per studding list to be provided with the final invoice (stone type, natural / lab-grown, count and weight per line).",
        "Weights: this PO is issued for manufacturing. Actual weights may vary from the weights above by up to ±5% per line; any larger variation needs the buyer's written approval before dispatch.",
        "HS code: 7113.19 = jewellery of gold or platinum, plain or studded. Supplier to state the current Indian 8-digit ITC-HS code for each line on the invoice and shipping bill.",
    ],
    "basis": "Final invoice value is based on actual pure weight × gold rate (USD per ounce), plus making charges and stone value, and may vary within the weight tolerance. Freight & insurance as per DAP terms.",
    "documents": [
        "Commercial invoice on supplier letterhead, stamped & signed, quoting this PO no., showing actual weights, purity, stone details, values, Indian 8-digit ITC-HS codes and country of origin, line by line.",
        "Packing list: packet-wise piece count and gross / net weights.",
        "Studding list (stone details) for studded items.",
        "Certificate of Origin in India–UAE CEPA format.",
        "Airway bill (valuable cargo) and carrier seal numbers.",
        "Copy of Indian shipping bill.",
        "Insurance certificate.",
        "Diamond conflict-free (System of Warranties) statement printed on the invoice.",
        "Updated supplier KYC pack if older than 12 months (company registration, IEC, GSTIN, PAN, RCMC, beneficial owners, signatory IDs, bank letter).",
    ],
    "packing": [
        "Each piece tagged with design code, gross wt, net wt, purity, stone wt and PO no.; each piece stamped with its purity only (916 / 875 / 750). No BIS hallmark and no HUID to be applied.",
        "Pieces in sealed, tamper-evident pouches, packed and labelled by line number; tags, packing list and invoice must agree.",
    ],
    "terms": [
        "Conformity: goods must match this PO (designs, purity, quantities and weights within the stated tolerance). Costs caused by mismatched documents (storage, demurrage, customs penalties) are for the supplier's account and will be adjusted as per clause 7.",
        "Origin: supplier warrants the goods meet India–UAE CEPA rules of origin. If preference is denied because of a defective certificate, the supplier refunds the duty and any penalties.",
        "Purity: the buyer will check the purity of the goods in-house on receipt. Any shortfall against the declared purity will be re-priced to the tested purity and the difference adjusted as per clause 7.",
        "Diamonds: all stones are natural and untreated unless stated otherwise. Undisclosed lab-grown or treated stones are a material breach. The invoice must carry: \"The diamonds herein invoiced have been purchased from legitimate sources not involved in funding conflict, in compliance with United Nations Resolutions and corresponding national laws. The seller hereby guarantees that these diamonds are conflict free and confirms adherence to the WDC SoW Guidelines.\"",
        "Responsible sourcing / AML / sanctions: supplier warrants that all metal and stones come from legitimate, traceable sources; that neither it nor its owners or banks are under UN/UAE sanctions; and that it will provide due-diligence information on request. Buyer may cancel without liability if due diligence is not satisfied.",
        "Inspection: buyer will inspect within 5 working days of delivery (count, weight, purity, stones, workmanship).",
        "No returns — adjustment against next shipment: goods received are not returned to the supplier. Any damage, short weight, short count, purity shortfall, missing or wrong stones found on inspection will be notified in writing within 10 working days of delivery, with photos and the weighing / purity report. The supplier will then, at the buyer's option: (a) send a replacement free of charge with the next shipment; or (b) issue a credit note, adjusted against the invoice of the next shipment. Credit is calculated at the invoiced rates: weight or purity shortfall × fixed gold rate; missing stones at invoiced stone value; for damaged pieces, the repair cost, or if beyond repair, the making charges and stone value of that piece (buyer keeps the metal). If no further shipment is made within 90 days, the supplier will refund the credit by bank transfer within 15 days.",
        "Payment: only to the supplier bank account stated above. Any change of bank details must be confirmed on letterhead and verified by phone. No cash, no third-party payments.",
        "Title & risk pass to the buyer only on delivery at the buyer's premises in Al Garhoud, Dubai (DAP Incoterms 2020). Designs supplied by the buyer may not be sold to others.",
        "Governing law: UAE law as applied in Dubai; disputes to the Dubai Courts.",
    ],
    "closing": "Please confirm acceptance by signing and returning this PO within 2 working days.",
}


def applies(po: dict, category_id: Optional[str], supplier: Optional[dict] = None) -> bool:
    """Import layout = supplier outside the UAE AND a jewellery PO (Diamond Ornaments / gold / jewellery category, or a PO with weights)."""
    return fx.is_import(supplier or po.get("supplier") or {}) and (str(category_id or "") in JEWELLERY_CATEGORIES or bool(po.get("with_weights")))


def _num(v) -> Optional[float]:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def purity(ln: dict) -> str:
    if str(ln.get("purity") or "").strip():
        return str(ln["purity"]).strip()
    text = " ".join(str(x or "") for x in (ln.get("description"), ln.get("ornament_other"), fx.ornament_text(ln))).upper()
    m = re.search(r"\b(24|22|21|18|14|9)\s*(?:K|KT|CT|KARAT|CARAT)\b", text)
    if m:
        return f"{m.group(1)}K / {FINENESS[m.group(1)]}"
    m = re.search(r"\b(999|916|875|750|585|375)\b", text)
    return f"{_KARAT[m.group(1)]}K / {m.group(1)}" if m else ""


def metal(ln: dict) -> str:
    if str(ln.get("metal") or "").strip():
        return str(ln["metal"]).strip()
    kind = str(ln.get("ornament_type") or "")
    return {"platinum": "Platinum", "silver": "Silver"}.get(kind, "Yellow gold")


def line_fields(ln: dict) -> dict:
    """Per-line import columns: saved value first, else worked out (stone = gross − net · HS 7113.11 silver / 7113.19 gold & platinum)."""
    g, n = _num(ln.get("gross_weight")), _num(ln.get("net_weight"))
    stone = _num(ln.get("stone_weight"))
    if stone is None and g is not None and n is not None:
        stone = round(g - n, 3)
    hs = str(ln.get("hs_code") or "").strip() or ("7113.11" if metal(ln) == "Silver" else "7113.19")
    return {"metal": metal(ln), "purity": purity(ln), "stone_weight": stone, "pure_weight": _num(ln.get("pure_weight")), "hs_code": hs}


def _ddmmyyyy(iso) -> str:
    s = str(iso or "")[:10]
    return f"{s[8:10]}/{s[5:7]}/{s[:4]}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else s


def info(po: dict) -> dict:
    """PO-level import fields (Print details): dispatch by (default = expected delivery) · gold rate (USD per ounce)."""
    d = po.get("import_details") or {}
    return {"dispatch_by": d.get("dispatch_by") or (str(po.get("expected_delivery") or "")[:10] or ""), "gold_rate": _num(d.get("gold_rate"))}


def pure_summary(po: dict) -> list:
    """pt.560 — pure weight by jewellery group (e.g. PRECIOUS JEWELLERY 22KT 1615.056 g) when given for the whole PO instead of per line."""
    out = []
    for x in (po.get("import_details") or {}).get("pure_summary") or []:
        w = _num(x.get("pure_weight"))
        if w is not None and str(x.get("label") or "").strip():
            out.append({"label": str(x["label"]).strip().upper(), "purity": str(x.get("purity") or "").strip().upper(), "pure_weight": round(w, 3)})
    return out


def pure_total(po: dict) -> Optional[float]:
    s = pure_summary(po)
    return round(sum(x["pure_weight"] for x in s), 3) if s else None


def subtitle(lines: list, country: str) -> str:
    kinds = {metal(ln) for ln in lines}
    word = "Platinum" if kinds == {"Platinum"} else "Silver" if kinds == {"Silver"} else "Gold"
    return f"Import of {word} Jewellery — " + ("India to UAE" if country == "India" else "into the UAE")


def context(po: dict, settings: dict, sup_live: dict, ctx_lines: list, credit_days: int) -> dict:
    """Extra keys for helpers.import_po_pdf: import{…}, buyer{…}, totals{…}; ctx_lines (the PDF lines) get the import columns."""
    country = fx.supplier_country(sup_live or po.get("supplier") or {})
    for out, ln in zip(ctx_lines, po.get("lines") or []):
        out.update(line_fields(ln))
    i = info(po)
    cur = fx.norm(po.get("currency"))
    pay = f"100% by bank transfer within {credit_days} days of receipt & QC acceptance" if credit_days else (po.get("payment_condition") or po.get("payment_terms") or "100% by bank transfer")
    buyer = {**BUYER_DEFAULT, **{k: v for k, v in (settings.get("import_buyer") or {}).items() if v}}
    tot = lambda k: round(sum(float(x.get(k) or 0) for x in ctx_lines), 3)  # noqa: E731
    return {
        "import": {"subtitle": subtitle(po.get("lines") or [], country), "dispatch_by": _ddmmyyyy(i["dispatch_by"]),
                   "incoterms": f"DAP {buyer['address']}", "clearance": TEXTS["clearance"],   # pt.554c — Incoterms 2020: DAP + named place (import address in Settings)
                   "origin": "India" if country == "India" else "As per Certificate of Origin", "carrier": TEXTS["carrier"], "insurance": TEXTS["insurance"],
                   "gold_rate": f"{cur} {i['gold_rate']:,.2f} per ounce" if i["gold_rate"] else "", "payment": pay,
                   "duty": TEXTS["duty_india"] if country == "India" else TEXTS["duty_other"], "notes": TEXTS["notes"], "basis": TEXTS["basis"],
                   "documents": TEXTS["documents"], "packing": TEXTS["packing"], "terms": TEXTS["terms"], "closing": TEXTS["closing"]},
        "buyer": {**buyer, "trade_licence": str(settings.get("company_trade_licence") or "").strip(), "import_code": str(settings.get("company_import_code") or "").strip()},
        "totals": {"qty": sum(float(x.get("qty") or 0) for x in ctx_lines), "gross": tot("gross_weight"), "stone": tot("stone_weight"), "net": tot("net_weight"),
                   "pure": pure_total(po) if pure_total(po) is not None else tot("pure_weight") if any(x.get("pure_weight") is not None for x in ctx_lines) else None},
        "pure_summary": pure_summary(po),
    }
