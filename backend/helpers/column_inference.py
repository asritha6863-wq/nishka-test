"""pt.282 — Content-based column inference for JewelStep sales Excel files.

When a workbook has NO header row (or the header row misses key headings), each
column is classified from the VALUES it holds — branch names, dates, invoice
numbers, article codes, purity, staff names, product text, barcodes — and the
numeric columns by their relationships (Net Wt ≤ Gross Wt, Net Amount ≤ Sales
Amount, Discount = Sales − Net, Pcs = small integers …). The result is a list of
synthetic headers that `routes.excel_upload.extract_sales_row` understands, so
the rest of the pipeline is unchanged.
"""
import re
import statistics
from datetime import datetime, date
from typing import Optional

from openpyxl.utils import get_column_letter

# field -> canonical header that build_col_map()/get_cell() resolve exactly
CANON_HEADER = {
    "branch": "Branch", "date": "Date", "invoice_no": "Invoice No", "sales_person": "Sales Person",
    "ledger_name": "Ledger Name", "article": "Article", "product": "Product", "purity": "Purity",
    "pcs": "Pcs", "gross_wt": "Gross Wt", "net_wt": "Net Wt", "stone_wt": "Stone Wt",
    "sales_amount": "Sales Amount", "net_amount": "Net Amount", "discount": "Discount", "profit": "Profit",
    "making_amount": "Making Amt.", "collected_making": "Collected Making Amount", "making_cost": "Making Cost",
    "stone_collected": "Stone Charge", "stone_cost": "Stone Cost",
    "diamond_carat": "Diamond Carat", "gemstone_carat": "GemStone Carat",
    "diamond_charge": "Diamond Charge", "diamond_charge_collected": "Diamond Charge Collected",
    "category": "Category", "sub_category": "SUB CATEGORY", "sub_brand": "SUB BRAND", "collection": "COLLECTION",
    "gender": "GENDER", "metal_color": "METAL COLOR", "supplier_name": "Supplier Name", "barcode": "Barcode",
}
FIELD_LABEL = {
    "branch": "Branch", "date": "Date", "invoice_no": "Invoice No", "sales_person": "Sales Person",
    "ledger_name": "Customer (Ledger Name)", "article": "Article code", "product": "Product", "purity": "Purity",
    "pcs": "Pcs", "gross_wt": "Gross Wt", "net_wt": "Net Wt", "stone_wt": "Stone Wt",
    "sales_amount": "Sales Amount", "net_amount": "Net Amount", "discount": "Discount", "profit": "Profit",
    "making_amount": "Making Amt.", "collected_making": "Collected Making", "making_cost": "Making Cost",
    "stone_collected": "Stone Charge", "stone_cost": "Stone Cost",
    "diamond_carat": "Diamond Carat", "gemstone_carat": "Gemstone Carat",
    "diamond_charge": "Diamond Charge", "diamond_charge_collected": "Diamond Charge Collected",
    "category": "Category", "sub_category": "Sub Category", "sub_brand": "Sub Brand", "collection": "Collection",
    "gender": "Gender", "metal_color": "Metal Color", "supplier_name": "Supplier", "barcode": "Barcode",
}
CRITICAL = ["branch", "date", "invoice_no", "sales_amount", "gross_wt", "sales_person"]
IMPORTANT = ["net_amount", "profit", "purity", "article", "product", "pcs", "net_wt", "ledger_name"]
FIELD_OPTIONS = [{"value": k, "label": v} for k, v in FIELD_LABEL.items()]

# normalised header label -> field (for partially-labelled sheets)
HEADER_SYNONYMS = {}
for _f, _syns in {
    "branch": ["branch", "branch_name", "branch_code", "store", "store_name", "outlet", "showroom", "location"],
    "date": ["date", "inv_date", "invoice_date", "trans_date", "transaction_date", "bill_date", "sale_date"],
    "invoice_no": ["invoice_no", "invoice_no.", "inv_no", "invoice", "invoice_number", "bill_no", "voucher_no", "doc_no"],
    "sales_person": ["sales_person", "salesperson", "salesman", "sales_man", "sales_executive", "staff", "employee", "sold_by"],
    "ledger_name": ["ledger_name", "ledger", "customer_name", "customer", "party_name", "party", "a/c_name", "account_name"],
    "article": ["article", "article_type", "article_code", "item_type", "art"],
    "product": ["product", "product_name", "item", "item_name", "description", "product_desc"],
    "purity": ["purity", "karat", "kt", "carat_purity"],
    "pcs": ["pcs", "qty", "quantity", "pieces", "nos", "pc"],
    "gross_wt": ["gross_wt", "gross_weight", "gwt", "g_wt", "gross", "wt"],
    "net_wt": ["net_wt", "net_weight", "nwt", "n_wt", "wt_net"],
    "stone_wt": ["stone_wt", "stone_weight", "st_wt"],
    "sales_amount": ["sales_amount", "sale_amount", "sales_amt", "amount", "gross_amount", "sale_value", "total_amount", "sales_value"],
    "net_amount": ["net_amount", "net_amt", "net_value", "net_sales", "net"],
    "discount": ["discount", "discount_amt", "disc", "disc_amt"],
    "profit": ["profit", "gross_profit", "gp", "margin"],
    "making_amount": ["making_amt", "making_amount", "makingamt", "mkng_amt", "making"],
    "collected_making": ["collected_making_amount", "collected_making_charge", "making_amt_collected", "collected_making"],
    "making_cost": ["making_cost", "mkng_cost", "making_charge"],
    "stone_collected": ["stone_charge", "stone_amt_collected", "stone_collected", "stone_charge_collected", "st_amt_collected"],
    "stone_cost": ["stone_cost", "st_cost", "stone_actual_cost"],
    "diamond_carat": ["diamond_carat", "diamond_wt", "d_ct", "dia_ct", "diamond_ct"],
    "gemstone_carat": ["gemstone_carat", "gemstone_wt", "gem_ct"],
    "diamond_charge": ["diamond_charge"],
    "diamond_charge_collected": ["diamond_charge_collected"],
    "category": ["category"],
    "sub_category": ["sub_category", "subcategory"],
    "sub_brand": ["sub_brand", "subbrand"],
    "collection": ["collection"],
    "gender": ["gender"],
    "metal_color": ["metal_color", "metal_colour", "color", "colour"],
    "supplier_name": ["supplier_name", "supplier", "vendor"],
    "barcode": ["barcode", "tag_no", "tag", "item_code"],
}.items():
    for _s in _syns:
        HEADER_SYNONYMS[_s] = _f

ARTICLE_CODES = {"GJW", "GCGB", "DJW", "PRJW", "UDJW", "PTJW", "SJW", "SCSB", "SA"}
FIXED_CATEGORIES = {"GOLD JEWELLERY", "GOLD COINS & BARS", "DIAMOND JEWELLERY", "PLATINUM", "PRECIOUS STONES",
                    "UNCUT DIAMOND", "SILVER JEWELLERY", "SILVER COINS & BARS"}
FIXED_GENDERS = {"MEN", "WOMEN", "UNISEX", "KIDS", "LADIES", "GENTS", "BOYS", "GIRLS", "MALE", "FEMALE", "BABY"}
FIXED_COLORS = {"YELLOW", "WHITE", "ROSE", "TWO TONE", "THREE TONE", "RHODIUM", "BLACK", "PLATINUM",
                "YELLOW GOLD", "WHITE GOLD", "ROSE GOLD"}
PRODUCT_TOKENS = ("KARAT", "KT ", "RING", "BANGLE", "CHAIN", "NECKLACE", "EARRING", "EAR RING", "PENDANT", "BRACELET",
                  "COIN", "BAR", "ANKLET", "NOSE", "STUD", "MANGALSUTRA", "KADA", "BULK", "SILVER", "DMD", "DIAMOND",
                  "PLATINUM", "LOCKET", "HARAM", "MALA", "BRIDAL", "SET", "BEAD", "THALI", "JHUMKA", "BALI", "CHOKER",
                  "TIKKA", "BROOCH", "CUFF", "GOLD")
_PURITY_RE = re.compile(r"^(\d{2}(\.\d)?\s*K(T|ARAT)?|PT\s*950|916|999(\.9)?|925|950|750|585|375|45|92\.5|99\.9)$")
_INVOICE_SEP_RE = re.compile(r"^[A-Z]{2,}(?:[-/][A-Z0-9]+)*[-/]\d{3,}$")
_INVOICE_SLASH_RE = re.compile(r"^[A-Z]{1,10}/\d+/\d+$")
_CODE_NOSEP_RE = re.compile(r"^[A-Z]{1,8}\d{4,}$")
_NAME_RE = re.compile(r"^[A-Z][A-Z .'\-]{4,}$")
_DATE_STR_RE = re.compile(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}")
_NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")

TEXT_THRESHOLD = {
    "branch": 0.7, "date": 0.8, "invoice_no": 0.7, "article": 0.7, "purity": 0.7, "product": 0.6,
    "sales_person": 0.45, "category": 0.7, "barcode": 0.7, "gender": 0.6, "metal_color": 0.6,
    "supplier_name": 0.5, "sub_category": 0.5, "sub_brand": 0.5, "collection": 0.5, "ledger_name": 0.6,
}


def norm_key(s) -> str:
    return "".join(ch for ch in str(s or "").upper() if ch.isalnum())


def _norm_label(label) -> str:
    return str(label or "").strip().lower().replace(".", "").replace(" ", "_")


def _num(v) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    return float(s) if _NUM_RE.match(s) else None


def _is_date(v) -> bool:
    if isinstance(v, (datetime, date)):
        return True
    if isinstance(v, str) and _DATE_STR_RE.search(v):
        from routes.excel_upload import parse_excel_date
        return parse_excel_date(v) is not None
    return False


def _txt(v) -> str:
    return str(v).strip().upper()


def _frac(values, pred) -> float:
    return (sum(1 for v in values if pred(v)) / len(values)) if values else 0.0


def _is_data_row(row) -> bool:
    cells = [c for c in row if c not in (None, "")]
    if len(cells) < 4:
        return False
    first_txt = next((str(c).strip().upper() for c in cells if isinstance(c, str)), "")
    if first_txt == "TOTAL":
        return False
    return any(_is_date(c) for c in cells) and sum(1 for c in cells if _num(c) is not None and not _is_date(c)) >= 2


def _is_header_row(row) -> bool:
    cells = [c for c in row if c not in (None, "")]
    return len(cells) >= 3 and all(isinstance(c, str) and _num(c) is None and not _is_date(c) for c in cells)


def sheet_signature(rows, ncols) -> str:
    """Coarse per-column type fingerprint: same layout → same signature."""
    codes = []
    for i in range(ncols):
        vals = [r[i] for r in rows if i < len(r) and r[i] not in (None, "")]
        if not vals:
            codes.append("E")
        elif _frac(vals, _is_date) >= 0.8:
            codes.append("D")
        elif _frac(vals, lambda v: _num(v) is not None) >= 0.9:
            codes.append("N")
        else:
            codes.append("T")
    return f"{ncols}:{''.join(codes)}"


class Known:
    """Vocabulary pulled from the live DB (branches, staff, suppliers …)."""

    def __init__(self, **kw):
        self.branches = {norm_key(b) for b in kw.get("branches", []) if b}
        self.staff = {_txt(s) for s in kw.get("staff", []) if s}
        self.suppliers = {_txt(s) for s in kw.get("suppliers", []) if s}
        self.categories = {_txt(s) for s in kw.get("categories", []) if s} | FIXED_CATEGORIES | ARTICLE_CODES
        self.sub_categories = {_txt(s) for s in kw.get("sub_categories", []) if s}
        self.sub_brands = {_txt(s) for s in kw.get("sub_brands", []) if s}
        self.collections = {_txt(s) for s in kw.get("collections", []) if s}
        self.genders = {_txt(s) for s in kw.get("genders", []) if s} | FIXED_GENDERS
        self.metal_colors = {_txt(s) for s in kw.get("metal_colors", []) if s} | FIXED_COLORS
        self.invoice_prefixes = {_txt(s) for s in kw.get("invoice_prefixes", []) if s}


def _text_scores(vals, known: Known) -> dict:
    from routes.excel_upload import detect_article_type
    t = [_txt(v) for v in vals]
    n = len(t)
    distinct_ratio = len(set(t)) / n
    avg_len = sum(len(x) for x in t) / n
    sc = {}
    sc["date"] = _frac(vals, _is_date)
    sc["branch"] = _frac(t, lambda s: norm_key(s) in known.branches)
    staff_frac = _frac(t, lambda s: s in known.staff)
    sc["sales_person"] = min(1.0, staff_frac + 0.2) if staff_frac >= 0.3 else staff_frac
    if avg_len <= 6:
        sc["article"] = _frac(t, lambda s: detect_article_type(s) != "OTHER" and len(s) <= 6)
    sc["purity"] = _frac(t, lambda s: bool(_PURITY_RE.match(s.replace(" ", "")))) if len(set(t)) <= 15 else 0.0
    sc["product"] = _frac(t, lambda s: any(tok in s for tok in PRODUCT_TOKENS) and len(s) >= 6)
    inv = _frac(t, lambda s: bool(_INVOICE_SEP_RE.match(s) or _INVOICE_SLASH_RE.match(s)))
    if inv and known.invoice_prefixes:
        inv = min(1.0, inv + 0.1 * _frac(t, lambda s: re.match(r"^[A-Z]+", s) and re.match(r"^[A-Z]+", s).group(0) in known.invoice_prefixes))
    sc["invoice_no"] = inv
    sc["barcode"] = _frac(t, lambda s: bool(_CODE_NOSEP_RE.match(s))) if distinct_ratio >= 0.5 else 0.0
    if not (avg_len <= 6 and sc.get("article", 0) >= 0.7):
        sc["category"] = _frac(t, lambda s: s in known.categories)
    sc["gender"] = _frac(t, lambda s: s in known.genders) if len(set(t)) <= 60 else 0.0
    sc["metal_color"] = _frac(t, lambda s: s in known.metal_colors) if len(set(t)) <= 40 else 0.0
    sc["sub_category"] = _frac(t, lambda s: s in known.sub_categories)
    sc["sub_brand"] = _frac(t, lambda s: s in known.sub_brands)
    sc["collection"] = _frac(t, lambda s: s in known.collections)
    sc["supplier_name"] = _frac(t, lambda s: s in known.suppliers)
    namey = _frac(t, lambda s: bool(_NAME_RE.match(s)) and len(s.split()) >= 2 and not any(ch.isdigit() for ch in s))
    if namey >= 0.7 and staff_frac < 0.3 and sc["branch"] < 0.3 and distinct_ratio >= 0.3:
        sc["ledger_name"] = min(0.85, namey) if sc["supplier_name"] < 0.5 else 0.5
    return sc


class _NumStats:
    def __init__(self, vals):
        self.n = len(vals)
        self.ints_frac = _frac(vals, lambda v: float(v).is_integer())
        self.max = max(vals)
        self.mean_abs = sum(abs(v) for v in vals) / self.n
        self.median = statistics.median(vals)
        self.zero_frac = _frac(vals, lambda v: abs(v) < 1e-9)
        self.neg_frac = _frac(vals, lambda v: v < 0)
        self.dp_frac = _frac(vals, lambda v: not float(v).is_integer())


def _pair(rows, a, b):
    """(frac a≥b, frac a==b) over rows where both are numeric."""
    ge = eq = n = 0
    for r in rows:
        x = _num(r[a]) if a < len(r) else None
        y = _num(r[b]) if b < len(r) else None
        if x is None or y is None:
            continue
        n += 1
        if x >= y - 1e-6:
            ge += 1
        if abs(x - y) < 1e-6:
            eq += 1
    return (ge / n, eq / n) if n else (0.0, 0.0)


def _abs_le_frac(rows, a, b):
    """Fraction of rows where |b| ≤ |a| (sign-agnostic, so sales returns don't break the rule)."""
    ok = n = 0
    for r in rows:
        x = _num(r[a]) if a < len(r) else None
        y = _num(r[b]) if b < len(r) else None
        if x is None or y is None:
            continue
        n += 1
        if abs(y) <= abs(x) + 1e-6:
            ok += 1
    return ok / n if n else 0.0


def _ratio_frac(rows, a, b, lo, hi):
    """Fraction of rows where lo ≤ b/a ≤ hi (both-zero rows pass, a=0 with b≠0 fails)."""
    ok = n = 0
    for r in rows:
        x = _num(r[a]) if a < len(r) else None
        y = _num(r[b]) if b < len(r) else None
        if x is None or y is None:
            continue
        n += 1
        if abs(x) < 1e-9:
            ok += 1 if abs(y) < 1e-9 else 0
        elif lo - 1e-9 <= y / x <= hi + 1e-9:
            ok += 1
    return ok / n if n else 0.0


def _infer_numeric(rows, num_cols: list, taken: set) -> dict:
    """Classify numeric columns by their row-wise relationships → {field: (idx, conf)}.

    Order matters: Sales/Net first (Net ≈ Sales ÷ 1.05 VAT, or Sales − discount), then
    Discount (= Sales − Net), Gross/Net weight (Net between 50 % and 100 % of Gross, far
    smaller than the sale), Making / Collected Making (often equal), Profit (below Net),
    Making Cost, and finally the mostly-zero stone columns (low confidence → confirm once).
    """
    out = {}
    stats = {}
    for i in num_cols:
        vals = [x for x in (_num(r[i]) if i < len(r) else None for r in rows) if x is not None]
        if len(vals) >= 3:
            stats[i] = _NumStats(vals)
    remaining = [i for i in num_cols if i in stats]

    def take(field, i, conf):
        if field in taken or field in out or i not in remaining:
            return
        out[field] = (i, round(conf, 2))
        remaining.remove(i)

    pcs = [i for i in remaining if stats[i].ints_frac >= 0.98 and stats[i].max <= 100 and stats[i].median <= 2
           and stats[i].zero_frac < 0.5 and stats[i].mean_abs <= 5]
    if pcs:
        take("pcs", pcs[0], 0.9 if len(pcs) == 1 else 0.7)

    live = sorted([i for i in remaining if stats[i].zero_frac < 0.6], key=lambda i: -stats[i].mean_abs)
    if not live:
        return out

    sales = net = None
    for a in live:
        for b in live:
            if b == a or stats[b].mean_abs > stats[a].mean_abs:
                continue
            if _ratio_frac(rows, a, b, 0.85, 1.0) >= 0.95:
                sales, net = a, b
                break
        if sales is not None:
            break
    if sales is None:
        sales = live[0]
        take("sales_amount", sales, 0.7)
    else:
        take("sales_amount", sales, 0.9)
        take("net_amount", net, 0.9)
    sales_mean = stats[sales].mean_abs or 1.0

    if net is not None and _pair(rows, sales, net)[1] < 0.98:
        for d in list(remaining):
            hit = tot = 0
            for r in rows:
                s, nv, dv = (_num(r[k]) if k < len(r) else None for k in (sales, net, d))
                if None in (s, nv, dv):
                    continue
                tot += 1
                if abs((s - nv) - dv) < 0.05:
                    hit += 1
            if tot and hit / tot >= 0.9:
                take("discount", d, 0.95)
                break

    small = [i for i in remaining if stats[i].zero_frac < 0.6 and stats[i].mean_abs < 0.2 * sales_mean and stats[i].dp_frac >= 0.3]
    best = None
    for a in small:
        for b in small:
            if a == b or stats[a].mean_abs < stats[b].mean_abs:
                continue
            if _ratio_frac(rows, a, b, 0.5, 1.0) >= 0.95:
                eq = _pair(rows, a, b)[1]
                if best is None or eq > best[2] or (eq == best[2] and a < best[0]):
                    best = (a, b, eq)
    if best:
        take("gross_wt", best[0], 0.9)
        take("net_wt", best[1], 0.9 if best[2] < 0.999 else 0.75)
    carats = [i for i in small if i in remaining and stats[i].mean_abs < 1.5 and stats[i].max < 15]
    for field, i in zip(("diamond_carat", "gemstone_carat"), carats):
        take(field, i, 0.7 if field == "diamond_carat" else 0.5)
    if not best:
        rest = [i for i in small if i in remaining]
        if len(rest) == 1:
            take("gross_wt", rest[0], 0.75)

    live = [i for i in remaining if stats[i].zero_frac < 0.6]
    mk = None
    # making triple: Making Amt − Collected Making = (making) Discount, row for row
    for a in sorted(live):
        for b in sorted(live):
            if b == a:
                continue
            for d in remaining:
                if d in (a, b):
                    continue
                hit = tot = 0
                for r in rows:
                    x, y, z = (_num(r[k]) if k < len(r) else None for k in (a, b, d))
                    if None in (x, y, z):
                        continue
                    tot += 1
                    if abs((x - y) - z) < 0.05:
                        hit += 1
                if tot and hit / tot >= 0.9 and _pair(rows, a, b)[1] < 0.98:
                    mk = (a, b, d)
                    break
            if mk:
                break
        if mk:
            break
    if mk:
        # a − b = d and a − d = b both hold: Collected Making is the larger of the two
        b, d = sorted(mk[1:], key=lambda i: -stats[i].mean_abs)
        take("making_amount", mk[0], 0.85)
        take("collected_making", b, 0.85)
        take("discount", d, 0.85)
    else:
        for a in sorted(live):
            for b in sorted(live):
                if b <= a:
                    continue
                ge, eq = _pair(rows, a, b)
                if eq >= 0.2 and _ratio_frac(rows, a, b, 0.3, 3.0) >= 0.9:
                    mk = (a, b)
                    break
            if mk:
                break
        if mk:
            take("making_amount", mk[0], 0.75)
            take("collected_making", mk[1], 0.75)

    ref = net if net is not None else sales
    live = [i for i in remaining if stats[i].zero_frac < 0.6]
    cands = [i for i in live if _abs_le_frac(rows, ref, i) >= 0.95 and 0.005 <= stats[i].mean_abs / sales_mean <= 0.7
             and stats[i].zero_frac < 0.2]
    mk_ref = out.get("making_amount", (None,))[0]
    if len(cands) >= 2 and mk_ref is not None:
        # Making Cost never exceeds Making Amt; Profit regularly does on low-making items
        costs = [i for i in cands if _abs_le_frac(rows, mk_ref, i) >= 0.93]
        if len(costs) == 1 and len(cands) == 2 and _abs_le_frac(rows, mk_ref, next(i for i in cands if i != costs[0])) < 0.85:
            take("making_cost", costs[0], 0.8)
            take("profit", next(i for i in cands if i != costs[0]), 0.8)
            cands = []
    if len(cands) == 1:
        take("profit", cands[0], 0.8)
    elif cands:
        cands.sort(key=lambda i: -stats[i].mean_abs)
        take("profit", cands[0], 0.6)
        for i in cands[1:]:
            if mk_ref is not None and _abs_le_frac(rows, mk_ref, i) >= 0.9 and "making_cost" not in out:
                take("making_cost", i, 0.55)

    zero_heavy = [i for i in remaining if stats[i].zero_frac >= 0.6]
    for field, i in zip(("stone_collected", "stone_cost"), zero_heavy):
        take(field, i, 0.45)
    return out


def infer_sheet(ws, known: Known, header_row_idx: Optional[int] = None, headers: Optional[list] = None,
                max_rows: int = 400) -> Optional[dict]:
    """Infer a column → field mapping for one worksheet. Returns None when no data rows are found."""
    rows_all = list(ws.iter_rows(min_row=1, max_row=max_rows, values_only=True))
    if header_row_idx:
        data_start = header_row_idx + 1
    else:
        data_start = next((i for i, r in enumerate(rows_all, start=1) if _is_data_row(r)), None)
        if data_start is None:
            return None
        if data_start > 1 and _is_header_row(rows_all[data_start - 2]):
            header_row_idx = data_start - 1
            headers = [str(c).strip() if c is not None else "" for c in rows_all[header_row_idx - 1]]
    rows = [r for r in rows_all[data_start - 1:] if _is_data_row(r) or sum(1 for c in r if c not in (None, "")) >= 4]
    rows = [r for r in rows if not (next((str(c).strip().upper() for c in r if isinstance(c, str)), "") == "TOTAL")]
    if len(rows) < 2:
        return None
    ncols = max(len(r) for r in rows)
    labels = [(headers[i] if headers and i < len(headers) else "") for i in range(ncols)]

    assigned = {}  # idx -> (field, source, conf)
    taken = set()
    for i, lab in enumerate(labels):
        f = HEADER_SYNONYMS.get(_norm_label(lab)) if lab else None
        if f and f not in taken:
            assigned[i] = (f, "header", 1.0)
            taken.add(f)

    text_cols, num_cols = [], []
    col_vals = {}
    for i in range(ncols):
        if i in assigned:
            continue
        vals = [r[i] for r in rows if i < len(r) and r[i] not in (None, "")]
        if len(vals) < 3:
            continue
        col_vals[i] = vals
        if _frac(vals, lambda v: _num(v) is not None and not _is_date(v)) >= 0.9:
            num_cols.append(i)
        else:
            text_cols.append(i)

    scored = []
    for i in text_cols:
        for f, s in _text_scores(col_vals[i], known).items():
            if s >= TEXT_THRESHOLD.get(f, 0.7):
                scored.append((s, i, f))
    scored.sort(key=lambda x: (-x[0], x[1]))
    for s, i, f in scored:
        if i in assigned or f in taken:
            continue
        if labels[i] and s < 0.8:
            continue  # an unrecognised heading beats a weak content guess
        assigned[i] = (f, "inferred", round(s, 2))
        taken.add(f)

    for f, (i, conf) in _infer_numeric(rows, num_cols, taken).items():
        if i not in assigned and f not in taken and not (labels[i] and conf < 0.8):
            assigned[i] = (f, "inferred", conf)
            taken.add(f)

    if "sub_category" in taken and "category" not in taken:
        # get_cell() would fuzzy-match "Category" onto SUB CATEGORY → drop it
        for i, (f, _, _) in list(assigned.items()):
            if f == "sub_category":
                del assigned[i]
                taken.discard("sub_category")

    info = {"ws": ws, "sheet": ws.title, "header_row": header_row_idx, "data_start_row": data_start,
            "mode": "partial_headers" if headers else "headerless", "ncols": ncols, "labels": labels,
            "signature": sheet_signature(rows, ncols), "assigned": assigned}
    art = next((i for i, (f, _, _) in assigned.items() if f == "article"), None)
    if art is not None:
        codes = [_txt(v) for v in col_vals.get(art, [])]
        dia = _frac(codes, lambda c: c in {"DJW", "PRJW", "UDJW", "PTJW"})
        info["file_type_hint"] = "diamond_stone" if dia >= 0.5 else ("gold" if codes else None)
    else:
        info["file_type_hint"] = None
    info["sample_values"] = {i: [str(v)[:30] for v in col_vals.get(i, [])[:3]] for i in range(ncols)}
    return finalize(info)


def finalize(info: dict) -> dict:
    """Build headers / column rows / overall confidence from `info['assigned']`."""
    assigned, labels, ncols = info["assigned"], info["labels"], info["ncols"]
    headers, columns = [], []
    for i in range(ncols):
        f, src, conf = assigned.get(i, (None, "unassigned", 0.0))
        if f:
            h = CANON_HEADER[f]
        else:
            h = labels[i] if (labels[i] and _norm_label(labels[i]) not in HEADER_SYNONYMS) else ""
        headers.append(h)
        columns.append({"index": i, "col": get_column_letter(i + 1), "label": labels[i] or "",
                        "field": f or "", "field_label": FIELD_LABEL.get(f, "") if f else "(not used)",
                        "source": src, "confidence": conf,
                        "samples": info.get("sample_values", {}).get(i, [])})
    fields = {f: conf for (f, _, conf) in assigned.values()}
    missing_critical = [c for c in CRITICAL if c not in fields]
    low = [f for f, c in fields.items()
           if (f in CRITICAL or f in IMPORTANT) and c < 0.8 or (f not in CRITICAL and f not in IMPORTANT and c < 0.5)]
    sources = {src for (_, src, _) in assigned.values()}
    if sources and sources <= {"header", "user", "remembered"} and not missing_critical:
        overall = "confirmed"
    else:
        overall = "high" if not missing_critical and not low else "low"
    summary = " · ".join(f"{c['col']} → {c['field_label']}" for c in columns if c["field"])
    info.update({"headers": headers, "columns": columns, "missing_critical": missing_critical,
                 "missing_critical_labels": [FIELD_LABEL[c] for c in missing_critical],
                 "low_confidence": low, "overall": overall, "summary": summary, "used": True,
                 "field_options": FIELD_OPTIONS})
    return info


def apply_mapping(info: dict, mapping: dict, source: str = "user") -> dict:
    """Overlay a user-confirmed / remembered {index: field} mapping ('' = ignore column)."""
    assigned = dict(info["assigned"])
    for k, f in mapping.items():
        try:
            i = int(k)
        except (TypeError, ValueError):
            continue
        if i < 0 or i >= info["ncols"]:
            continue
        if not f:
            assigned.pop(i, None)
            continue
        if f not in CANON_HEADER:
            continue
        for j, (g, _, _) in list(assigned.items()):
            if g == f and j != i:
                del assigned[j]
        assigned[i] = (f, source, 1.0)
    if source in ("user", "remembered"):
        assigned = {i: (f, source, 1.0) for i, (f, _, _) in assigned.items()}
    info["assigned"] = assigned
    return finalize(info)


def public_info(info: Optional[dict]) -> Optional[dict]:
    """JSON-safe subset for API responses."""
    if not info:
        return None
    keys = ("used", "mode", "sheet", "header_row", "data_start_row", "ncols", "signature", "headers", "columns",
            "missing_critical", "missing_critical_labels", "low_confidence", "overall", "summary", "file_type_hint",
            "field_options", "remembered")
    return {k: info.get(k) for k in keys if k in info}
