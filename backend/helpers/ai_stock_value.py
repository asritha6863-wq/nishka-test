"""pt.534 — Stock VALUE for management (assistant intent `stock_value`): the latest daily stock files per store.
Gold (jewellery + coins & bars): gross weight × karat/24 = pure 24K grams (karat from the product name, as on Stock Turn;
no karat → counted as 22K) × the ONE company 24K rate set on Stock Turn. Studded & platinum: stock value at cost (AED).
Old / exchanged pieces and category label rows are left out, exactly like the Stock Turn engine."""
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from database import db
from helpers.branch_scope import normalize_branch

ASSUMED_KARAT = 22
STOCK_VALUE_ROLES = {"superadmin", "chairman", "md", "coo", "director", "cluster_director", "zonal_director"}


def sees_stock_value(u: Dict[str, Any]) -> bool:
    """Management only: Chairman, 007, MD, COO, directors (and SuperAdmin)."""
    from helpers.permissions import is_full_access
    return is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")) or str(u.get("role") or "").strip().lower() in STOCK_VALUE_ROLES


def aed_short(v: float) -> str:
    """AED 81.3 million · AED 512,300."""
    v = float(v or 0)
    return f"AED {v / 1e6:,.1f} million" if abs(v) >= 1e6 else f"AED {v:,.0f}"


def _g(v: float) -> str:
    return f"{float(v or 0):,.1f} g"


def _karat(purity: str) -> Optional[int]:
    m = re.match(r"^(\d{1,2})K$", str(purity or "").strip().upper())
    k = int(m.group(1)) if m else None
    return k if k and 8 <= k <= 24 else None


def _dmy(iso: Optional[str]) -> str:
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso or "—")


async def _latest_docs(branch: Optional[str], aset: Optional[set], today: str) -> List[dict]:
    from routes.sales_dashboard.stock_turn import DAILY_STOCK_COL, GOLD_CODES, STUDDED_CODES
    match: Dict[str, Any] = {"article_type": {"$in": sorted(GOLD_CODES | STUDDED_CODES)}, "date": {"$lte": today}}
    latest: Dict[tuple, str] = {}
    async for r in db[DAILY_STOCK_COL].aggregate([{"$match": match}, {"$group": {"_id": {"b": "$branch", "a": "$article_type"}, "d": {"$max": "$date"}}}]):
        b = normalize_branch(r["_id"].get("b") or "")
        if (branch and b != branch) or (aset is not None and b not in aset):
            continue
        latest[(r["_id"]["b"], r["_id"]["a"])] = r["d"]
    if not latest:
        return []
    ors = [{"branch": b, "article_type": a, "date": d} for (b, a), d in latest.items()]
    return [d async for d in db[DAILY_STOCK_COL].find({"$or": ors}, {"_id": 0, "branch": 1, "article_type": 1, "date": 1, "gross_wt": 1, "qty": 1,
                                                                    "purchase_amount": 1, "products": 1})]


async def stock_value_data(spec: Dict[str, Any], allowed, now) -> Dict[str, Any]:
    from routes.sales_dashboard.stock_turn import (GOLD_CODES, STUDDED_CODES, _canonical_purity, _cat_label, _get_gold_rate_doc, _is_group_total_row,
                                                   _is_old_jewellery)
    branch = normalize_branch(spec["branch"]) if spec.get("branch") else None
    aset = {normalize_branch(b) for b in allowed} if allowed is not None else None
    if branch and aset is not None and branch not in aset:
        return {"intent": "stock_value", "error": f"{branch} is outside your branch scope."}
    docs = await _latest_docs(branch, aset, now.date().isoformat())
    if not docs:
        return {"intent": "stock_value", "error": f"No daily stock files uploaded{' for ' + branch if branch else ''} yet."}
    rate_doc = await _get_gold_rate_doc()
    rate = float(rate_doc.get("rate_24k_aed_per_g") or 0)
    stores: Dict[str, dict] = {}
    by_karat: Dict[str, dict] = {}
    studded_cat: Dict[str, float] = {}
    weight_missing: List[str] = []
    for d in docs:
        b, code = normalize_branch(d.get("branch") or ""), d.get("article_type")
        s = stores.setdefault(b, {"branch": str(d.get("branch") or b).strip().upper(), "dates": set(), "gross_g": 0.0, "pure_g": 0.0, "studded_aed": 0.0})
        s["dates"].add(d.get("date"))
        cat = _cat_label(code)
        prods = [p for p in d.get("products") or [] if (p.get("product") or "").strip() and not _is_old_jewellery(p["product"]) and not _is_group_total_row(p["product"])]
        if code in GOLD_CODES:
            lines = [(_canonical_purity(cat, p["product"], p.get("purity")), float(p.get("gross_wt") or 0)) for p in prods] if d.get("products") \
                else [("—", float(d.get("gross_wt") or 0))]
            if not any(w for _k, w in lines) and (float(d.get("qty") or 0) > 0 or float(d.get("purchase_amount") or 0) > 0):
                weight_missing.append(f"{b} {cat.title()} ({_dmy(d.get('date'))})")
            for pur, w in lines:
                if not w:  # small negative lines (returns) count, exactly like the Stock Turn totals
                    continue
                k = _karat(pur)
                kk = k or ASSUMED_KARAT
                fine = w * kk / 24.0
                s["gross_g"] += w
                s["pure_g"] += fine
                row = by_karat.setdefault(f"{kk}K" + ("" if k else " (karat not marked → 22K)"), {"karat": f"{kk}K", "assumed": not k, "gross_g": 0.0, "pure_g": 0.0})
                row["gross_g"] += w
                row["pure_g"] += fine
        elif code in STUDDED_CODES:
            v = sum(float(p.get("purchase_amount") or 0) for p in prods) if d.get("products") else float(d.get("purchase_amount") or 0)
            s["studded_aed"] += v
            studded_cat[cat.title()] = studded_cat.get(cat.title(), 0.0) + v
    gross = sum(s["gross_g"] for s in stores.values())
    pure = sum(s["pure_g"] for s in stores.values())
    gold_aed = pure * rate
    studded = sum(studded_cat.values())
    total = gold_aed + studded
    all_dates = sorted({x for s in stores.values() for x in s["dates"] if x})
    as_of = all_dates[-1] if all_dates else None
    store_rows = []
    for s in sorted(stores.values(), key=lambda s: -(s["pure_g"] * rate + s["studded_aed"])):
        if not (s["pure_g"] or s["studded_aed"]):
            continue
        g_aed = s["pure_g"] * rate
        store_rows.append({"branch": s["branch"], "as_of": _dmy(max(s["dates"])), "gold_pure_g": round(s["pure_g"], 1), "gold_value": aed_short(g_aed),
                           "studded_value": aed_short(s["studded_aed"]), "total_value": aed_short(g_aed + s["studded_aed"]), "total_aed": round(g_aed + s["studded_aed"])})
    karats = sorted(by_karat.values(), key=lambda r: (-int(r["karat"][:-1]), r["assumed"]))
    shown = next((s["branch"] for s in stores.values()), branch) if branch else None
    lines = [f"Stock value{' — ' + shown if branch else ' — all stores'} as of {_dmy(as_of)} (24K rate AED {rate:,.2f}/g)" if rate else
             f"Stock{' — ' + shown if branch else ' — all stores'} as of {_dmy(as_of)}",
             f"Gold: {_g(gross)} gross = {_g(pure)} pure 24K"]
    lines += [f"   {r['karat']}{' (karat not marked, counted as 22K)' if r['assumed'] else ''}: {_g(r['gross_g'])} → {_g(r['pure_g'])} pure" for r in karats]
    if rate:
        lines.append(f"   {pure:,.1f} g × AED {rate:,.2f} = {aed_short(gold_aed)}")
    lines.append(f"Studded & platinum (at cost): {aed_short(studded)}" + (" — " + " · ".join(f"{k} {aed_short(v).replace('AED ', '')}" for k, v in sorted(studded_cat.items(), key=lambda x: -x[1]) if v) if studded else ""))
    if rate:
        lines.append(f"Total {'store' if branch else 'company'} stock value (gold + studded): {aed_short(total)}")
    if not branch and len(store_rows) > 1:
        lines.append("By store:")
        lines += [f"   {r['branch']} — gold {_g(r['gold_pure_g'])} pure = {r['gold_value']} · studded {r['studded_value']} · total {r['total_value']}" for r in store_rows]
    stale = [f"{r['branch']} ({r['as_of']})" for r in store_rows if as_of and r["as_of"] != _dmy(as_of)]
    out = {"intent": "stock_value", "as_of": _dmy(as_of), "branch": branch or "all stores", "rate_24k_aed_per_g": rate or None,
           "rate_updated_at": _dmy(rate_doc.get("updated_at")) if rate_doc.get("updated_at") else None, "lines": lines,
           "gold": {"gross_g": round(gross, 1), "pure_24k_g": round(pure, 1), "value_aed": round(gold_aed), "value": aed_short(gold_aed),
                    "by_karat": [{**r, "gross_g": round(r["gross_g"], 1), "pure_g": round(r["pure_g"], 1)} for r in karats]},
           "studded": {"value_aed": round(studded), "value": aed_short(studded), "by_category": {k: aed_short(v) for k, v in studded_cat.items()}},
           "total": {"value_aed": round(total), "value": aed_short(total)} if rate else None, "by_store": store_rows,
           "method": "gold pure weight = gross weight × karat ÷ 24 (Stock Turn method; old / exchanged pieces left out) × the company 24K rate; studded & platinum at cost"}
    if not rate:
        out["rate_note"] = "The 24K gold rate is not set on Stock Turn (Scrap & Dust → Rate), so gold is shown in grams only."
    if any(r["assumed"] for r in karats):
        out["assumed_note"] = "Gold lines with no karat in the file are counted as 22K."
    if stale:
        out["stale_note"] = "Older stock files for: " + ", ".join(stale)
    if weight_missing:
        out["weight_note"] = "Gold weight missing in the file (re-upload needed): " + ", ".join(weight_missing[:6])
    return out
