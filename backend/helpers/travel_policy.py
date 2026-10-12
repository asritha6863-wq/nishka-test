"""pt.355 — Travel policy rules engine. Admin-editable rules (travel settings `policy_rules`), each with an action:
  flag  → warning shown to approvers / the desk
  block → the request cannot be submitted (or the option cannot be selected)
  ops   → at submit: skips the line manager and goes straight to the Operations Head; at selection: needs re-approval
Rules run at SUBMIT (advance notice, trip length, estimated budget, travelers, duplicate trip, passport validity, cabin by grade)
and at OPTION SELECTION (cabin by grade, hotel cap, re-approval limit, budget overrun)."""
from datetime import date, timedelta
from typing import Optional

from database import db

RULES = [
    {"key": "advance_notice", "label": "Advance notice", "stage": "submit", "param": {"name": "days", "label": "Minimum days before departure", "type": "int"}, "default_action": "flag",
     "hint": "Departure is closer than N days"},
    {"key": "max_trip_days", "label": "Trip length", "stage": "submit", "param": {"name": "days", "label": "Maximum trip days", "type": "int"}, "default_action": "flag", "default_params": {"days": 14},
     "hint": "Depart → return is longer than N days"},
    {"key": "budget_above", "label": "Estimated budget", "stage": "submit", "param": {"name": "amount_aed", "label": "Estimated budget above (AED)", "type": "money"}, "default_action": "flag", "default_params": {"amount_aed": 10000},
     "hint": "Requester's estimate (converted to AED) is above the amount"},
    {"key": "max_travelers", "label": "Travelers per request", "stage": "submit", "param": {"name": "count", "label": "Maximum travelers", "type": "int"}, "default_action": "flag", "default_params": {"count": 6},
     "hint": "More travelers than allowed on one request"},
    {"key": "duplicate_trip", "label": "Duplicate trip", "stage": "submit", "param": None, "default_action": "flag",
     "hint": "The same traveler already has a live request to the same city with overlapping dates"},
    {"key": "passport_validity", "label": "Passport valid for the trip", "stage": "submit", "param": {"name": "months", "label": "Must be valid for N months after return (0 = just until return)", "type": "int"}, "default_action": "block", "default_params": {"months": 0},
     "hint": "A traveler's passport expires on/before the return date (+ N months)"},
    {"key": "cabin_by_grade", "label": "Cabin above grade", "stage": "both", "param": None, "default_action": "flag",
     "hint": "Requested / selected cabin is above the class allowed for the travelers' grade"},
    {"key": "hotel_cap", "label": "Hotel above cap", "stage": "select", "param": None, "default_action": "ops",
     "hint": "Selected hotel rate per night is above the cap in Settings (needs the Operations Head)"},
    {"key": "selection_limit", "label": "Selection above re-approval limit", "stage": "select", "param": None, "default_action": "ops",
     "hint": "Selected flight + hotel total is above the re-approval limit in Settings"},
    {"key": "budget_overrun", "label": "Selection above estimate", "stage": "select", "param": {"name": "pct", "label": "Allowed % above the requester's estimate", "type": "int"}, "default_action": "ops", "default_params": {"pct": 10},
     "hint": "Selected total is more than N% above the estimated budget"},
]
ACTIONS = ("flag", "block", "ops")
ACTION_LABEL = {"flag": "Flag (warn approvers)", "block": "Block", "ops": "Needs Operations Head"}


def rules_of(s: dict) -> list:
    """Effective rules: defaults merged with the admin's overrides (travel settings `policy_rules`)."""
    over = {str(r.get("key")): r for r in (s.get("policy_rules") or []) if isinstance(r, dict)}
    out = []
    for base in RULES:
        o = over.get(base["key"]) or {}
        params = dict(base.get("default_params") or {})
        if base["key"] == "advance_notice":
            params["days"] = int(s.get("min_advance_days") or 3)
        for k, v in (o.get("params") or {}).items():
            if v not in (None, ""):
                try:
                    params[k] = float(v) if base.get("param", {}) and base["param"]["type"] == "money" else int(float(v))
                except (TypeError, ValueError):
                    pass
        action = o.get("action") if o.get("action") in ACTIONS else base["default_action"]
        out.append({**base, "enabled": bool(o.get("enabled", True)), "action": action, "params": params, "action_label": ACTION_LABEL[action]})
    return out


def _r(rule: dict, message: str) -> dict:
    return {"key": rule["key"], "label": rule["label"], "action": rule["action"], "message": message}


def _bucket(results: list) -> dict:
    return {"results": results, "blocked": [r["message"] for r in results if r["action"] == "block"], "flags": [r["message"] for r in results if r["action"] == "flag"],
            "ops": [r["message"] for r in results if r["action"] == "ops"], "ops_required": any(r["action"] == "ops" for r in results)}


async def evaluate_submit(doc: dict, s: dict) -> dict:
    from routes.travel import _d, _active_lines, _allowed_cabin, _dec_profile, CABIN_RANK, CABINS, to_aed, ddmmyyyy, LIVE
    rules = {r["key"]: r for r in rules_of(s) if r["enabled"] and r["stage"] in ("submit", "both")}
    results = []
    dep, ret = _d(doc.get("depart_date")), _d(doc.get("return_date")) or _d(doc.get("depart_date"))
    lines = _active_lines(doc)
    cur = doc.get("currency") or "AED"
    r = rules.get("advance_notice")
    if r and dep and (dep - date.today()).days < int(r["params"].get("days") or 0):
        results.append(_r(r, f"Less than {int(r['params']['days'])} days' notice (departs {ddmmyyyy(doc.get('depart_date'))}) — fares may be higher"))
    r = rules.get("max_trip_days")
    if r and dep and ret and (ret - dep).days + 1 > int(r["params"].get("days") or 0):
        results.append(_r(r, f"Trip is {(ret - dep).days + 1} days — longer than the {int(r['params']['days'])}-day limit"))
    r = rules.get("budget_above")
    if r and doc.get("budget_estimate"):
        aed = to_aed(float(doc["budget_estimate"]), cur, s)
        if aed > float(r["params"].get("amount_aed") or 0):
            results.append(_r(r, f"Estimated budget {cur} {float(doc['budget_estimate']):,.2f} (≈ AED {aed:,.2f}) is above the AED {float(r['params']['amount_aed']):,.2f} threshold"))
    r = rules.get("max_travelers")
    if r and len(lines) > int(r["params"].get("count") or 0):
        results.append(_r(r, f"{len(lines)} travelers on one request — more than the {int(r['params']['count'])} allowed"))
    r = rules.get("cabin_by_grade")
    if r:
        cabin = (doc.get("flight") or {}).get("cabin_class") or "economy"
        allowed = _allowed_cabin(lines, s)
        if (doc.get("flight") or {}).get("required") and CABIN_RANK.get(cabin, 0) > CABIN_RANK.get(allowed, 0):
            results.append(_r(r, f"{CABINS.get(cabin, cabin)} is above the {CABINS.get(allowed, allowed)} class allowed for the travelers' grade"))
    r = rules.get("passport_validity")
    if r and ret:
        need = ret + timedelta(days=30 * int(r["params"].get("months") or 0))
        for t in lines:
            exp = _d((_dec_profile(t.get("profile") or {})).get("passport_expiry"))
            if exp and exp <= need:
                results.append(_r(r, f"{t['name']}: passport expires {exp.strftime('%d/%m/%Y')} — not valid for this trip" + (f" (needs {int(r['params']['months'])} months after return)" if int(r["params"].get("months") or 0) else "")))
    r = rules.get("duplicate_trip")
    if r and dep and ret and lines:
        q = {"trip_id": {"$ne": doc.get("trip_id")}, "status": {"$in": list(LIVE)}, "to_city": {"$regex": f"^{(doc.get('to_city') or '').strip()}$", "$options": "i"},
             "depart_date": {"$lte": ret.isoformat()}, "travelers": {"$elemMatch": {"employee_id": {"$in": [t["employee_id"] for t in lines]}, "status": {"$ne": "removed"}}}}
        async for o in db.travel_requests.find(q, {"_id": 0, "number": 1, "depart_date": 1, "return_date": 1, "travelers.employee_id": 1, "travelers.name": 1, "travelers.status": 1}):
            end = _d(o.get("return_date")) or _d(o.get("depart_date"))
            if end and end >= dep:
                names = [t["name"] for t in o.get("travelers") or [] if t.get("status") != "removed" and t["employee_id"] in {x["employee_id"] for x in lines}]
                results.append(_r(r, f"{', '.join(names) or 'A traveler'} already has {o['number']} to {doc.get('to_city')} on overlapping dates"))
    return _bucket(results)


def evaluate_select(doc: dict, fo: Optional[dict], ho: Optional[dict], s: dict) -> dict:
    from routes.travel import _r2, _active_lines, _allowed_cabin, CABIN_RANK, CABINS
    rules = {r["key"]: r for r in rules_of(s) if r["enabled"] and r["stage"] in ("select", "both")}
    results = []
    cur = doc.get("currency") or "AED"
    total = _r2((fo or {}).get("total")) + _r2((ho or {}).get("total"))
    r = rules.get("selection_limit")
    limit = float((s.get("reapproval_limits") or {}).get(cur) or 0)
    if r and limit and total > limit:
        results.append(_r(r, f"total {cur} {total:,.2f} is above the {cur} {limit:,.2f} re-approval limit"))
    r = rules.get("budget_overrun")
    if r and doc.get("budget_estimate"):
        pct = float(r["params"].get("pct") or 0)
        if total > float(doc["budget_estimate"]) * (1 + pct / 100):
            results.append(_r(r, f"total is more than {int(pct)}% above the estimated budget ({cur} {float(doc['budget_estimate']):,.2f})"))
    r = rules.get("cabin_by_grade")
    if r and fo:
        allowed = _allowed_cabin(_active_lines(doc), s)
        if CABIN_RANK.get(fo.get("cabin_class"), 0) > CABIN_RANK.get(allowed, 0):
            results.append(_r(r, f"{CABINS.get(fo.get('cabin_class'))} class is above the {CABINS[allowed]} class allowed for the travelers' grade"))
    r = rules.get("hotel_cap")
    cap = float((s.get("hotel_cap_per_night") or {}).get(cur) or 0)
    if r and ho and cap and _r2(ho.get("rate_per_night")) > cap:
        results.append(_r(r, f"hotel rate {cur} {_r2(ho.get('rate_per_night')):,.2f}/night is above the {cur} {cap:,.2f} cap"))
    return _bucket(results)
