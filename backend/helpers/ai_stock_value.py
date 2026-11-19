"""pt.534 — Stock VALUE for management (assistant intent `stock_value`): the latest daily stock files per store.
Gold (jewellery + coins & bars): gross weight of each karat (karat from the product name, as on Stock Turn; no karat → 22K) ×
that karat's rate of the day. pt.550 — the sales-analysis uploader enters the day's 24K / 22K / 18K / 14K rates (helpers/gold_karat_rates);
other karats, or days before any karat rate was entered = the 24K rate × karat/24. Studded & platinum: stock value at cost (AED).
Old / exchanged pieces and category label rows are left out, exactly like the Stock Turn engine.
pt.548 — filters by karat (purity "22K") and category (segment "diamond" …) + a trend line vs last week / month: the change is
split into stock movement (at today's rates) and the gold-rate effect (rates of the earlier day)."""
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from database import db
from helpers.branch_scope import normalize_branch

ASSUMED_KARAT = 22
STOCK_VALUE_ROLES = {"superadmin", "chairman", "md", "coo", "director", "cluster_director", "zonal_director"}
SEGMENT_LABELS = {"gold": "Gold", "gold_jewellery": "Gold Jewellery", "coins": "Gold Coins & Bars", "studded": "Studded",
                  "diamond": "Diamond Jewellery", "precious": "Precious Stone Jewellery", "uncut": "Uncut Diamond Jewellery", "platinum": "Platinum Jewellery"}
COMPARE_DAYS = {"last_week": (7, "last week"), "previous": (7, "last week"), "last_month": (30, "last month"), "last_year": (365, "last year")}
KARATS = (24, 22, 18, 14)


def sees_stock_value(u: Dict[str, Any]) -> bool:
    """Management only: Chairman, 007, MD, COO, directors (and SuperAdmin)."""
    from helpers.permissions import is_full_access
    return is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")) or str(u.get("role") or "").strip().lower() in STOCK_VALUE_ROLES


async def wa_sees_stock_value(u: Dict[str, Any]) -> bool:
    """pt.548 — on WhatsApp only the management list (the one-tap approve list: Chairman, MD, COOs, directors) and SuperAdmins."""
    from helpers.permissions import is_full_access
    from routes.wa_links import one_tap_ids
    eid = str(u.get("employee_id") or "")
    return is_full_access(eid, str(u.get("role") or "")) or eid in await one_tap_ids()


def aed_short(v: float) -> str:
    """AED 81.3 million · AED 512,300."""
    v = float(v or 0)
    return f"AED {v / 1e6:,.1f} million" if abs(v) >= 1e6 else f"AED {v:,.0f}"


def _signed(v: float) -> str:
    return ("+" if v >= 0 else "−") + aed_short(abs(v))


def _pct(change: float, base: float) -> str:
    return f" ({change / base * 100:+.1f}%)".replace("-", "−") if base else ""


def _g(v: float) -> str:
    return f"{float(v or 0):,.1f} g"


def _karat(purity: str) -> Optional[int]:
    m = re.match(r"^(\d{1,2})K$", str(purity or "").strip().upper())
    k = int(m.group(1)) if m else None
    return k if k and 8 <= k <= 24 else None


def _want_purity(v: Any) -> Optional[str]:
    s = re.sub(r"\s+", "", str(v or "")).upper().replace("KARAT", "K").replace("KT", "K").replace("CARAT", "K")
    if re.fullmatch(r"\d{1,2}", s):
        s += "K"
    return s or None


def _dmy(iso: Optional[str]) -> str:
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso or "—")


def rates_of(doc: dict) -> Dict[int, float]:
    """pt.550 — {karat: AED/g} entered on the day (24K = the company 24K rate on Stock Turn)."""
    out = {int(k): float(v) for k, v in (doc.get("karat_rates") or {}).items() if str(k).isdigit() and float(v or 0) > 0}
    if float(doc.get("rate_24k_aed_per_g") or 0) > 0:
        out[24] = float(doc["rate_24k_aed_per_g"])
    return out


def rate_k(k: int, rates: Dict[int, float]) -> float:
    """That karat's rate, else 24K × karat/24 (0 with no 24K rate)."""
    return rates.get(k) or (rates.get(24, 0.0) * k / 24.0)


async def _latest_docs(branch: Optional[str], aset: Optional[set], upto: str, codes: set) -> List[dict]:
    from routes.sales_dashboard.stock_turn import DAILY_STOCK_COL
    match: Dict[str, Any] = {"article_type": {"$in": sorted(codes)}, "date": {"$lte": upto}}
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


def _tally(docs: List[dict], purity: Optional[str]):
    """→ ({(branch, code): cell}, by_karat, weight_missing, unfiltered). A cell = one store × category from its latest file;
    cell["kg"] = gross grams per karat (unmarked lines under 22)."""
    from routes.sales_dashboard.stock_turn import GOLD_CODES, STUDDED_CODES, _canonical_purity, _cat_label, _is_group_total_row, _is_old_jewellery
    cells: Dict[tuple, dict] = {}
    by_karat: Dict[str, dict] = {}
    missing: List[str] = []
    unfiltered: List[str] = []
    for d in docs:
        b, code = normalize_branch(d.get("branch") or ""), d.get("article_type")
        cat = _cat_label(code)
        c = cells.setdefault((b, code), {"branch": str(d.get("branch") or b).strip().upper(), "code": code, "cat": cat.title(), "date": d.get("date"),
                                         "gross_g": 0.0, "pure_g": 0.0, "studded_aed": 0.0, "kg": {}})
        prods = [p for p in d.get("products") or [] if (p.get("product") or "").strip() and not _is_old_jewellery(p["product"]) and not _is_group_total_row(p["product"])]
        if code in GOLD_CODES:
            lines = [(_canonical_purity(cat, p["product"], p.get("purity")), float(p.get("gross_wt") or 0)) for p in prods] if d.get("products") \
                else [("—", float(d.get("gross_wt") or 0))]
            if not any(w for _k, w in lines) and (float(d.get("qty") or 0) > 0 or float(d.get("purchase_amount") or 0) > 0):
                missing.append(f"{b} {cat.title()} ({_dmy(d.get('date'))})")
            for pur, w in lines:
                if not w:  # small negative lines (returns) count, exactly like the Stock Turn totals
                    continue
                k = _karat(pur)
                kk = k or ASSUMED_KARAT
                if purity and f"{kk}K" != purity:
                    continue
                c["gross_g"] += w
                c["pure_g"] += w * kk / 24.0
                c["kg"][kk] = c["kg"].get(kk, 0.0) + w
                row = by_karat.setdefault(f"{kk}K" + ("" if k else "?"), {"karat": f"{kk}K", "k": kk, "assumed": not k, "gross_g": 0.0, "pure_g": 0.0})
                row["gross_g"] += w
                row["pure_g"] += w * kk / 24.0
        elif code in STUDDED_CODES:
            if purity and not d.get("products"):
                unfiltered.append(f"{b} {cat.title()}")
                continue
            if purity:
                v = sum(float(p.get("purchase_amount") or 0) for p in prods if _want_purity(_canonical_purity(cat, p["product"], p.get("purity"))) == purity)
            else:
                v = sum(float(p.get("purchase_amount") or 0) for p in prods) if d.get("products") else float(d.get("purchase_amount") or 0)
            c["studded_aed"] += v
    return cells, by_karat, missing, unfiltered


def _gold_aed(kg: Dict[int, float], rates: Dict[int, float]) -> float:
    return sum(w * rate_k(k, rates) for k, w in kg.items())


async def _rate_on(day: str, rate_doc: dict) -> Optional[float]:
    """The company 24K rate in force at the end of `day` (UAE): the last global change on or before it, else the 'previous' rate of the
    first later change; None when nothing was saved that far back."""
    end = f"{day}T20:00:00+00:00"
    r = await db.gold_rate_history.find_one({"scope": "global", "updated_at": {"$lte": end}}, {"_id": 0, "rate_24k_aed_per_g": 1}, sort=[("updated_at", -1)])
    if r and r.get("rate_24k_aed_per_g"):
        return float(r["rate_24k_aed_per_g"])
    r = await db.gold_rate_history.find_one({"scope": "global", "updated_at": {"$gt": end}}, {"_id": 0, "prev_rate_24k_aed_per_g": 1}, sort=[("updated_at", 1)])
    if r:
        return float(r.get("prev_rate_24k_aed_per_g") or 0) or None
    if str(rate_doc.get("updated_at") or "9") <= end and rate_doc.get("rate_24k_aed_per_g"):
        return float(rate_doc["rate_24k_aed_per_g"])
    return None


async def _rates_on(day: str, now_rates: Dict[int, float], rate_doc: dict) -> Optional[Dict[int, float]]:
    """pt.550 — the karat rates of `day`: the last day's rates saved on or before it, else today's karat rates moved by the 24K change."""
    h = await db.gold_karat_rates.find_one({"date": {"$lte": day}}, {"_id": 0, "rates": 1}, sort=[("date", -1)])
    if h and h.get("rates"):
        return {int(k): float(v) for k, v in h["rates"].items() if float(v or 0) > 0}
    r24 = await _rate_on(day, rate_doc)
    if r24 and now_rates.get(24):
        return {**{k: v * r24 / now_rates[24] for k, v in now_rates.items()}, 24: r24}
    return None


def _sum(cells: Dict[tuple, dict], keys) -> Dict[str, Any]:
    kg: Dict[int, float] = {}
    for k in keys:
        for kk, w in cells[k]["kg"].items():
            kg[kk] = kg.get(kk, 0.0) + w
    return {"kg": kg, **{f: sum(cells[k][f] for k in keys) for f in ("gross_g", "pure_g", "studded_aed")}}


async def _trend(spec, cells, branch, aset, codes, purity, as_of: str, rates: Dict[int, float], rate_doc: dict, has_gold: bool, has_studded: bool) -> Dict[str, Any]:
    days, label = COMPARE_DAYS.get(str(spec.get("compare") or "").lower(), (7, "last week"))
    then_day = (datetime.strptime(as_of, "%Y-%m-%d") - timedelta(days=days)).date().isoformat()
    then_cells, *_ = _tally(await _latest_docs(branch, aset, then_day, codes), purity)
    common = [k for k in cells if k in then_cells]
    skipped = sorted(f"{cells[k]['branch']} {cells[k]['cat']}" for k in cells if k not in then_cells)
    if not common:
        return {"label": label, "lines": [f"vs {label}: no stock files from before {_dmy(then_day)} to compare"], "by_branch": {}}
    then_as_of = max(then_cells[k]["date"] for k in common)
    now_t, then_t = _sum(cells, common), _sum(then_cells, common)
    d_gross, d_stud = now_t["gross_g"] - then_t["gross_g"], now_t["studded_aed"] - then_t["studded_aed"]
    parts = ([f"gold {'+' if d_gross >= 0 else '−'}{_g(abs(d_gross))}"] if has_gold else []) + ([f"studded {_signed(d_stud)}"] if has_studded else [])
    out: Dict[str, Any] = {"label": label, "compared_with": _dmy(then_as_of), "skipped": skipped}
    if not (rates.get(24) and has_gold):  # studded only, or no 24K rate → AED at cost / grams only
        if has_studded and not has_gold:
            out["lines"] = [f"vs {label} ({_dmy(then_as_of)}): {'up' if d_stud >= 0 else 'down'} {aed_short(abs(d_stud))}{_pct(d_stud, then_t['studded_aed'])}"]
        else:
            out["lines"] = [f"vs {label} ({_dmy(then_as_of)}): " + " · ".join(parts)]
        out["change_aed"] = round(d_stud) if not has_gold else None
        by_b: Dict[str, float] = {}
        for k in common:
            by_b[k[0]] = by_b.get(k[0], 0.0) + cells[k]["studded_aed"] - then_cells[k]["studded_aed"]
        out["by_branch"] = by_b if not has_gold else {}
        return out
    then_rates = await _rates_on(then_day, rates, rate_doc)
    tr = then_rates or rates
    stock_chg = sum((now_t["kg"].get(k, 0.0) - then_t["kg"].get(k, 0.0)) * rate_k(k, rates) for k in set(now_t["kg"]) | set(then_t["kg"])) + d_stud
    rate_chg = sum(w * (rate_k(k, rates) - rate_k(k, tr)) for k, w in then_t["kg"].items()) if then_rates else 0.0
    total = stock_chg + rate_chg
    v_then = _gold_aed(then_t["kg"], tr) + then_t["studded_aed"]
    lines = [f"vs {label} ({_dmy(then_as_of)}): {'up' if total >= 0 else 'down'} {aed_short(abs(total))}{_pct(total, v_then)}"]
    moved = then_rates and any(abs(rate_k(k, rates) - rate_k(k, tr)) >= 0.005 for k in (24, 22))
    if moved:
        mv = " · ".join(f"{k}K {rate_k(k, tr):,.2f} → {rate_k(k, rates):,.2f}" for k in (24, 22))
        lines.append(f"   stock change {_signed(stock_chg)} ({' · '.join(parts)}) · gold rates ({mv}/g): {_signed(rate_chg)}")
    elif then_rates:
        lines.append(f"   all from stock ({' · '.join(parts)}) — gold rates unchanged")
    else:
        lines.append(f"   stock change ({' · '.join(parts)}) valued at today's rates — no gold rate saved for {_dmy(then_day)}")
    by_b = {}
    for k in common:
        n, t = cells[k], then_cells[k]
        by_b[k[0]] = by_b.get(k[0], 0.0) + (_gold_aed(n["kg"], rates) + n["studded_aed"]) - (_gold_aed(t["kg"], tr) + t["studded_aed"])
    out.update(lines=lines, change_aed=round(total), stock_change_aed=round(stock_chg), rate_change_aed=round(rate_chg) if then_rates else None,
               rates_then={f"{k}K": round(rate_k(k, tr), 2) for k in KARATS} if then_rates else None, by_branch=by_b)
    return out


def _rates_line(rates: Dict[int, float], rate_doc: dict) -> str:
    entered = {int(k) for k in (rate_doc.get("karat_rates") or {}) if str(k).isdigit()}
    if entered >= {22, 18, 14}:
        day = _dmy(rate_doc.get("karat_rates_date")) if rate_doc.get("karat_rates_date") else "—"
        return f"Gold rates of {day} (AED/g): " + " · ".join(f"{k}K {rate_k(k, rates):,.2f}" for k in KARATS)
    return f"Gold rate 24K AED {rates[24]:,.2f}/g — other karats = 24K × karat/24 until the day's karat rates are entered on the sales upload"


async def stock_value_data(spec: Dict[str, Any], allowed, now) -> Dict[str, Any]:
    from routes.sales_dashboard.stock_turn import GOLD_CODES, STUDDED_CODES, _get_gold_rate_doc
    from helpers.ai_sales_turnover import SEGMENTS
    branch = normalize_branch(spec["branch"]) if spec.get("branch") else None
    aset = {normalize_branch(b) for b in allowed} if allowed is not None else None
    if branch and aset is not None and branch not in aset:
        return {"intent": "stock_value", "error": f"{branch} is outside your branch scope."}
    seg = (spec.get("segment") or "").strip().lower().replace(" ", "_") or None
    codes = set(GOLD_CODES | STUDDED_CODES)
    if seg:
        codes &= set(SEGMENTS.get(seg) or [])
        if not codes:
            return {"intent": "stock_value", "error": f"{seg.replace('_', ' ').title()} stock is not in the daily stock files (they cover gold, coins & bars, diamond, precious, uncut and platinum)."}
    purity = _want_purity(spec.get("purity")) if spec.get("purity") else None
    docs = await _latest_docs(branch, aset, now.date().isoformat(), codes)
    if not docs:
        return {"intent": "stock_value", "error": f"No daily stock files uploaded{' for ' + branch if branch else ''} yet."}
    rate_doc = await _get_gold_rate_doc()
    rates = rates_of(rate_doc)
    rate = rates.get(24, 0.0)
    cells, by_karat, weight_missing, unfiltered = _tally(docs, purity)
    has_gold, has_studded = bool(codes & GOLD_CODES), bool(codes & STUDDED_CODES)
    stores: Dict[str, dict] = {}
    studded_cat: Dict[str, float] = {}
    for (b, _code), c in cells.items():
        s = stores.setdefault(b, {"key": b, "branch": c["branch"], "dates": set(), "gross_g": 0.0, "pure_g": 0.0, "studded_aed": 0.0, "kg": {}})
        s["dates"].add(c["date"])
        for f in ("gross_g", "pure_g", "studded_aed"):
            s[f] += c[f]
        for kk, w in c["kg"].items():
            s["kg"][kk] = s["kg"].get(kk, 0.0) + w
        if c["code"] in STUDDED_CODES:
            studded_cat[c["cat"]] = studded_cat.get(c["cat"], 0.0) + c["studded_aed"]
    gross = sum(s["gross_g"] for s in stores.values())
    pure = sum(s["pure_g"] for s in stores.values())
    karats = sorted(by_karat.values(), key=lambda r: (-r["k"], r["assumed"]))
    for r in karats:
        r["rate"] = round(rate_k(r["k"], rates), 2) if rate else None
        r["value_aed"] = round(r["gross_g"] * rate_k(r["k"], rates)) if rate else None
    gold_aed = sum(r["gross_g"] * rate_k(r["k"], rates) for r in karats) if rate else 0.0
    studded = sum(studded_cat.values())
    total = gold_aed + studded
    all_dates = sorted({x for s in stores.values() for x in s["dates"] if x})
    as_of = all_dates[-1] if all_dates else now.date().isoformat()
    where = next((s["branch"] for s in stores.values()), branch) if branch else "all stores"
    what = " ".join(x for x in (purity, SEGMENT_LABELS.get(seg) if seg else None) if x)
    lines = [f"{what + ' stock' if what else 'Stock'}{' value' if rate or not has_gold else ''} — {where} as of {_dmy(as_of)}"]
    if has_gold and rate:
        lines.append(_rates_line(rates, rate_doc))
    entered = {int(k) for k in (rate_doc.get("karat_rates") or {}) if str(k).isdigit()}
    if has_gold:
        gl = f"Gold{' ' + purity if purity else ''}"
        if not gross:
            lines.append(f"{gl}: none in stock")
        elif not rate:
            lines.append(f"{gl}: {_g(gross)} gross = {_g(pure)} pure 24K")
        else:
            lines.append(f"{gl}: {_g(gross)} gross = {aed_short(gold_aed)}")
            for r in karats:
                how = "" if r["k"] in entered or r["k"] == 24 else f" (24K × {r['k']}/24)"
                lines.append(f"   {r['karat']}{' (karat not marked, counted as 22K)' if r['assumed'] else ''}: {_g(r['gross_g'])} × AED {r['rate']:,.2f}{how} = {aed_short(r['value_aed'])}")
    if has_studded:
        one = len(codes & STUDDED_CODES) == 1 and not has_gold
        label = next(iter(studded_cat), "Studded") if one else "Studded & platinum"
        lines.append(f"{label}{' in ' + purity if purity else ''} (at cost): {aed_short(studded)}"
                     + (" — " + " · ".join(f"{k} {aed_short(v).replace('AED ', '')}" for k, v in sorted(studded_cat.items(), key=lambda x: -x[1]) if v) if studded and not one else ""))
    if rate and has_gold and has_studded:
        lines.append(f"Total {what + ' ' if what else ''}{'store' if branch else 'company'} stock value (gold + studded): {aed_short(total)}")
    trend = await _trend(spec, cells, branch, aset, codes, purity, as_of, rates, rate_doc, has_gold, has_studded)
    lines += trend["lines"]
    store_rows = []
    for s in sorted(stores.values(), key=lambda s: -(_gold_aed(s["kg"], rates) + s["studded_aed"])):
        if not (s["gross_g"] or s["studded_aed"]):
            continue
        g_aed = _gold_aed(s["kg"], rates)
        chg = trend.get("by_branch", {}).get(s["key"])
        store_rows.append({"branch": s["branch"], "as_of": _dmy(max(s["dates"])), "gold_gross_g": round(s["gross_g"], 1), "gold_pure_g": round(s["pure_g"], 1),
                           "gold_value": aed_short(g_aed), "studded_value": aed_short(s["studded_aed"]), "total_value": aed_short(g_aed + s["studded_aed"]),
                           "total_aed": round(g_aed + s["studded_aed"]), "change": _signed(chg) if chg is not None else None})
    if not branch and len(store_rows) > 1:
        lines.append("By store:")
        for r in store_rows:
            bits = ([f"gold {_g(r['gold_gross_g'])}" + (f" = {r['gold_value']}" if rate else "")] if has_gold else []) + ([f"studded {r['studded_value']}"] if has_studded else [])
            if has_gold and has_studded and rate:
                bits.append(f"total {r['total_value']}")
            lines.append(f"   {r['branch']} — {' · '.join(bits)}" + (f" ({r['change']} vs {trend['label']})" if r["change"] else ""))
    stale = [f"{r['branch']} ({r['as_of']})" for r in store_rows if r["as_of"] != _dmy(as_of)]
    out = {"intent": "stock_value", "as_of": _dmy(as_of), "branch": branch or "all stores", "purity": purity, "segment": seg,
           "rate_24k_aed_per_g": rate or None, "karat_rates": {f"{k}K": round(rate_k(k, rates), 2) for k in KARATS} if rate else None,
           "karat_rates_date": _dmy(rate_doc.get("karat_rates_date")) if rate_doc.get("karat_rates_date") else None,
           "rate_updated_at": _dmy(rate_doc.get("updated_at")) if rate_doc.get("updated_at") else None, "lines": lines,
           "gold": {"gross_g": round(gross, 1), "pure_24k_g": round(pure, 1), "value_aed": round(gold_aed), "value": aed_short(gold_aed),
                    "by_karat": [{k: (round(v, 1) if k in ("gross_g", "pure_g") else v) for k, v in r.items()} for r in karats]} if has_gold else None,
           "studded": {"value_aed": round(studded), "value": aed_short(studded), "by_category": {k: aed_short(v) for k, v in studded_cat.items()}} if has_studded else None,
           "total": {"value_aed": round(total), "value": aed_short(total)} if rate or not has_gold else None,
           "by_store": store_rows if not branch and len(store_rows) > 1 else [],
           "trend": {k: v for k, v in trend.items() if k != "by_branch"},
           "method": "gold = gross weight of each karat × that karat's rate of the day (24K / 22K / 18K / 14K entered on the sales upload; other karats = 24K × karat/24; "
                     "old / exchanged pieces left out); studded & platinum at cost; trend = the same stores × categories in the files on / before the earlier day — "
                     "stock change at today's rates + the gold-rate effect"}
    if has_gold and not rate:
        out["rate_note"] = "The 24K gold rate is not set (sales upload → gold rates, or Stock Turn → Rate), so gold is shown in grams only."
    if any(r["assumed"] for r in karats):
        out["assumed_note"] = "Gold lines with no karat in the file are counted as 22K."
    if stale:
        out["stale_note"] = "Older stock files for: " + ", ".join(stale)
    if weight_missing:
        out["weight_note"] = "Gold weight missing in the file (re-upload needed): " + ", ".join(weight_missing[:6])
    if unfiltered:
        out["purity_note"] = f"No product lines to pick {purity} from (left out): " + ", ".join(unfiltered[:6])
    if trend.get("skipped"):
        out["trend_note"] = f"Not in the {trend['label']} comparison (no earlier file): " + ", ".join(trend["skipped"][:6])
    return out
