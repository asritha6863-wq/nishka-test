"""pt.406 — Target upload name check.

Target rows are typed with the HR spelling ("VASIL K", "BIPIN BABU") while bills carry the POS
spelling ("VASIL", "BIBIN BABU"). Every save path already binds the row to an employee code; this
module tells the uploader WHICH rows differ from the bill spelling (auto-mapped by code) and which
rows could not be linked to any employee at all.
"""
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from helpers.salesperson_match import normalize_person_name, resolve_salesperson_codes

SALES_COL = "sales_invoices"


async def pos_spellings(db, months: int = 6) -> Dict[str, dict]:
    """{employee_code: {"pos_name", "amount", "names": [...]}} — the dominant `sales_person` spelling
    on bills in the last `months` months for every seller the matcher can link to a code."""
    since = (date.today() - timedelta(days=30 * months)).isoformat()
    rows = await db[SALES_COL].aggregate([
        {"$match": {"date": {"$gte": since}, "sales_person": {"$nin": [None, ""]}}},
        {"$group": {"_id": "$sales_person", "amount": {"$sum": "$sales_amount"}}},
    ]).to_list(None)
    amounts = {r["_id"]: float(r.get("amount") or 0) for r in rows if r.get("_id")}
    codes = await resolve_salesperson_codes(db, list(amounts.keys()))
    out: Dict[str, dict] = {}
    for name, info in codes.items():
        code = info.get("code")
        if not code:
            continue
        slot = out.setdefault(code, {"pos_name": name, "amount": -1.0, "names": []})
        slot["names"].append(name)
        if amounts.get(name, 0) > slot["amount"]:
            slot["pos_name"], slot["amount"] = name, amounts.get(name, 0)
    return out


async def check_target_names(db, names: Iterable[Tuple[str, Optional[int]]], id_map: Dict[str, dict]) -> dict:
    """`names` = [(uploaded_name, excel_row_or_None)]; `id_map` = resolve_salesperson_codes() result.
    Returns {"warnings": [...], "mapped", "pos_mismatch", "unmatched"}."""
    pos = await pos_spellings(db)
    seen: Dict[str, dict] = {}
    mapped = 0
    for raw, row in names:
        name = normalize_person_name(raw)
        if not name:
            continue
        hit = id_map.get(raw) or id_map.get(name) or {}
        code = hit.get("code")
        if code:
            mapped += 1
        if name in seen:
            if row is not None:
                seen[name]["rows"].append(row)
            continue
        if not code:
            seen[name] = {"kind": "unmatched", "name": name, "code": "", "pos_name": "", "rows": [row] if row is not None else [],
                          "message": f"'{name}' is not in Employee Management — saved by name only, so it will not link to this seller's bills. Fix the spelling or add a salesperson alias."}
            continue
        p = pos.get(code)
        if p and normalize_person_name(p["pos_name"]) != name:
            seen[name] = {"kind": "pos_mismatch", "name": name, "code": code, "pos_name": p["pos_name"], "rows": [row] if row is not None else [],
                          "message": f"'{name}' is spelled '{p['pos_name']}' on bills — auto-mapped to employee {code}."}
    warnings: List[dict] = list(seen.values())
    for w in warnings:
        if w["rows"]:
            w["message"] = f"Row {', '.join(str(r) for r in w['rows'][:6])}: " + w["message"]
    warnings.sort(key=lambda w: (w["kind"] != "unmatched", w["name"]))
    return {
        "warnings": warnings,
        "mapped": mapped,
        "pos_mismatch": sum(1 for w in warnings if w["kind"] == "pos_mismatch"),
        "unmatched": sum(1 for w in warnings if w["kind"] == "unmatched"),
    }
