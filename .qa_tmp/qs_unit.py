import sys, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from routes import procurement_quotescan as qs

ok = 0
def case(name, payload, expect):
    global ok
    r = qs._parse(json.dumps(payload), 5.0)
    c = r["check"]
    got = {"ok": c["ok"], "net": c["lines_net"], "vat": c["vat_amount"], "incl": c["total_incl_vat"], "final": c["doc_final"], "disc": c["discount_total"], "pct": r["vat_pct"]}
    bad = {k: (got[k], v) for k, v in expect.items() if got[k] != v}
    print(("PASS " if not bad else "FAIL ") + name, got if bad else "", bad or "", c["problem"] or "", c["notes"])
    ok += not bad

L = lambda d, q, p, net=None, disc=None, pct=None: {"description": d, "qty": q, "unit_price": p, "net_amount": net, "discount": disc, "discount_pct": pct}
# AFRA: price 45508, discount 6508, net 39000, '5% VAT charged extra', printed total 39000
case("afra vat extra", {"currency": "AED", "lines": [L("XRF", 1, 45508, 39000, 6508)], "total": 39000, "vat_extra": True}, {"ok": True, "net": 39000.0, "vat": 1950.0, "incl": 40950.0, "final": 40950.0, "disc": 6508.0})
# Ultra Stream: 2 x 1260 = 2520 + 126 = 2646
case("ultra stream", {"currency": "AED", "lines": [L("UPS", 2, 1260, 2520)], "subtotal": 2520, "vat_pct": 5, "vat_amount": 126, "total": 2646}, {"ok": True, "net": 2520.0, "vat": 126.0, "incl": 2646.0, "final": 2646.0})
# Voshka: not VAT registered, 16855 - overall discount 2855 = 14000, VAT 0
case("voshka no vat", {"currency": "AED", "lines": [L("G1", 1, 3150, 3150), L("G2", 1, 2945, 2945), L("D1", 1, 6000, 6000), L("D2", 1, 4760, 4760)], "overall_discount": 2855, "vat_amount": 0, "total": 14000},
     {"ok": True, "net": 14000.0, "vat": 0.0, "incl": 14000.0, "final": 14000.0, "disc": 2855.0, "pct": 0.0})
# line % discount: 10 x 100 less 10% = 900 + 45 = 945
case("pct discount", {"currency": "AED", "lines": [L("A", 10, 100, None, None, 10)], "vat_pct": 5, "vat_amount": 45, "total": 945}, {"ok": True, "net": 900.0, "disc": 100.0, "incl": 945.0})
# amount column shows the price before the discount printed beside it
case("disc beside amount", {"currency": "AED", "lines": [L("A", 2, 500, 1000, 200)], "vat_amount": 40, "total": 840}, {"ok": True, "net": 800.0, "disc": 200.0, "incl": 840.0})
# prices include VAT: 105 total, VAT 5 printed (inclusive)
case("prices incl vat", {"currency": "AED", "lines": [L("A", 1, 105, 105)], "vat_amount": 5, "total": 105, "prices_include_vat": True}, {"ok": True, "net": 100.0, "vat": 5.0, "incl": 105.0, "final": 105.0})
# no VAT printed, lines == total, not 'extra' → blocked (ambiguous)
case("ambiguous no vat", {"currency": "AED", "lines": [L("A", 4, 2240, 8960)], "total": 8960}, {"ok": False, "final": 8960.0})
# mismatch: lines misread
case("mismatch", {"currency": "AED", "lines": [L("A", 1, 1000, 1000)], "vat_amount": 50, "total": 1260}, {"ok": False})
# within 1 dirham rounding
case("rounding 0.9", {"currency": "AED", "lines": [L("A", 3, 33.33, 99.99)], "vat_amount": 5, "total": 105.9}, {"ok": True})
# USD import, no VAT: lines must equal printed total
case("usd ok", {"currency": "USD", "lines": [L("Gold", 2, 1000, 2000)], "total": 2000}, {"ok": True, "pct": 0.0, "incl": 2000.0})
case("usd mismatch", {"currency": "USD", "lines": [L("Gold", 2, 1000, 2000)], "total": 2500}, {"ok": False, "pct": 0.0})
# no final amount
case("no total", {"currency": "AED", "lines": [L("A", 1, 100, 100)]}, {"ok": False, "final": None})
print(f"{ok} passed")
