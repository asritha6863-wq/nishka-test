"""Salesperson → Employee linking (aliases).

Sales uploads often use short / misspelt / initialled names ("NITHYALAKSHMI M",
"DIVIYA KODA") that don't exactly match the employee list. The Target-vs-Actual
view and the PDF/Excel reports show "<code> — <name>" only when a name resolves
to an employee. This module lets an admin manually link the leftover names once.
The mapping is consumed by `helpers.salesperson_match.resolve_salesperson_codes`.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Body, Query

from database import db
from helpers.salesperson_match import (
    resolve_salesperson_codes,
    normalize_person_name,
    clear_salesperson_match_cache,
    ALIAS_COL,
)

router = APIRouter(prefix="/api", tags=["Salesperson Aliases"])

ALIAS_EVENTS_COL = "salesperson_alias_events"


async def _actor_name(requester_id: str) -> str:
    """Resolve an actor's display name for the audit log (best-effort)."""
    rid = (requester_id or "").strip()
    if not rid:
        return ""
    u = await db["users"].find_one({"employee_id": rid}, {"_id": 0, "name": 1})
    return (u or {}).get("name") or rid


async def _log_alias_event(action: str, sales_name: str, employee_id, employee_name,
                           actor: str, actor_name: str, confidence: str = None):
    """Append an audit record so any auto/manual link can be traced & undone."""
    await db[ALIAS_EVENTS_COL].insert_one({
        "action": action,                       # auto_link | link | unlink
        "sales_name": sales_name,
        "sales_name_norm": normalize_person_name(sales_name),
        "employee_id": employee_id,
        "employee_name": employee_name,
        "confidence": confidence,
        "actor": (actor or "").strip() or None,
        "actor_name": actor_name or None,
        "at": datetime.now(timezone.utc).isoformat(),
    })


def _tokens(s: str) -> set:
    return set(normalize_person_name(s).split())


def _first_token(s: str) -> str:
    parts = normalize_person_name(s).split()
    return parts[0] if parts else ""


def _norm_branch(b) -> str:
    return " ".join(str(b or "").upper().split())


def _lev_le1(a: str, b: str) -> bool:
    """pt.176 — True when strings differ by AT MOST one edit (insert/delete/sub)."""
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    i = 0
    while i < min(la, lb) and a[i] == b[i]:
        i += 1
    if i == min(la, lb):
        return True  # equal, or one is a prefix of the other (single trailing edit)
    if la == lb:
        return a[i + 1:] == b[i + 1:]          # substitution
    if la < lb:
        return a[i:] == b[i + 1:]              # insertion in b
    return a[i + 1:] == b[i:]                   # deletion in b


async def _sales_name_branches() -> dict:
    """pt.176 — {normalized sales name -> set(normalized branches)} it appears in."""
    m: dict = {}
    pipe = [{"$match": {"sales_person": {"$nin": ["", None]}}},
            {"$group": {"_id": {"sp": "$sales_person", "br": "$branch"}}}]
    async for r in db["sales_invoices"].aggregate(pipe):
        sp = str(r["_id"].get("sp") or "").strip()
        if not sp:
            continue
        m.setdefault(normalize_person_name(sp), set()).add(_norm_branch(r["_id"].get("br")))
    return m


def _typo_suggestion(sp_name: str, sp_branches: set, emp_dir: list):
    """pt.176 — SAME-BRANCH single-character typo match (e.g. 'JANCY IQBAL' →
    'JANCY IQUBAL'). HIGH only when EXACTLY ONE active employee in the same
    branch shares the first name and is within edit-distance 1 of the full name
    (min length 5, to avoid short-name false merges)."""
    sp_norm = normalize_person_name(sp_name)
    sp_first = _first_token(sp_name)
    if not sp_norm or not sp_first or not sp_branches or len(sp_norm) < 5:
        return None, "none"
    cands = []
    for e in emp_dir:
        eb = _norm_branch(e.get("branch_id"))
        if not eb or eb not in sp_branches:
            continue
        if _first_token(e["name"]) != sp_first:
            continue
        en = normalize_person_name(e["name"])
        if en == sp_norm:
            continue
        if _lev_le1(sp_norm, en):
            cands.append(e)
    if len(cands) == 1:
        return {"employee_id": cands[0]["employee_id"], "name": cands[0]["name"]}, "high"
    return None, "none"


def _best_suggestion(sp_name: str, emp_tokens: list):
    """Return (suggestion, confidence) for an unmatched sales name.
    HIGH confidence = a UNIQUE best match sharing the first name AND ≥2 name
    parts (safe to auto-apply, e.g. 'PRADEEP KUMAR UDYAVARA' → 'PRADEEP KUMAR
    UDYANVARA'). Otherwise 'low' (needs a human) or 'none'."""
    sp_t = _tokens(sp_name)
    if not sp_t:
        return None, "none"
    scored = []
    for eid, nm, toks in emp_tokens:
        ov = len(sp_t & toks)
        if ov > 0:
            scored.append((ov, eid, nm))
    if not scored:
        return None, "none"
    scored.sort(key=lambda x: -x[0])
    top_ov = scored[0][0]
    tied = [s for s in scored if s[0] == top_ov]
    best = {"employee_id": tied[0][1], "name": tied[0][2]}
    conf = "low"
    if len(tied) == 1 and top_ov >= 2 and _first_token(sp_name) == _first_token(tied[0][2]):
        conf = "high"
    return best, conf


async def _load_link_context():
    """Shared loader: active employees (+tokens), distinct sales names, resolved
    codes. Used by both the listing and the auto-link endpoints."""
    emp_tokens = []
    active_ids = set()
    emp_dir = []
    async for u in db["users"].find(
        {"name": {"$ne": None}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
    ):
        eid, nm = u.get("employee_id"), u.get("name")
        if not eid or not nm:
            continue
        active_ids.add(str(eid))
        emp_dir.append({"employee_id": eid, "name": nm, "branch_id": u.get("branch_id")})
        emp_tokens.append((eid, nm, _tokens(nm)))
    emp_dir.sort(key=lambda e: str(e["name"]))
    raw_names = await db["sales_invoices"].distinct("sales_person")
    sales_names = sorted({str(n).strip() for n in raw_names if n and str(n).strip()})
    resolved = await resolve_salesperson_codes(db, sales_names)
    return emp_dir, emp_tokens, active_ids, sales_names, resolved


@router.get("/salesperson-aliases")
async def list_salesperson_aliases():
    """Return existing aliases, the still-unmatched sales names (with a best
    suggestion), and the employee directory for the dropdown."""
    # Employee directory — ACTIVE staff only (v213.165). Resigned/deactivated
    # employees (is_active:False) must NOT appear in the picker or be offered as
    # suggestions, so new links can't be made to someone who has left.
    employees = []
    emp_tokens = []
    active_ids = set()
    async for u in db["users"].find(
        {"name": {"$ne": None}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1}
    ):
        eid, nm = u.get("employee_id"), u.get("name")
        if not eid or not nm:
            continue
        active_ids.add(str(eid))
        employees.append({"employee_id": eid, "name": nm, "branch_id": u.get("branch_id")})
        emp_tokens.append((eid, nm, _tokens(nm)))
    employees.sort(key=lambda e: str(e["name"]))

    # Distinct salesperson names seen in sales data
    raw_names = await db["sales_invoices"].distinct("sales_person")
    sales_names = sorted({str(n).strip() for n in raw_names if n and str(n).strip()})

    resolved = await resolve_salesperson_codes(db, sales_names)

    # Existing manual aliases — HIDE links to resigned employees from the list
    # (v213.166, user-requested) while KEEPING the docs in the DB so historical
    # report attribution still resolves. `hidden_resigned` tells the admin how
    # many were suppressed.
    aliases = []
    hidden_resigned = []
    async for a in db[ALIAS_COL].find({}, {"_id": 0}):
        if str(a.get("employee_id")) not in active_ids:
            a["employee_active"] = False
            hidden_resigned.append(a)
            continue
        a["employee_active"] = True
        aliases.append(a)
    aliases.sort(key=lambda a: str(a.get("sales_name", "")))
    hidden_resigned.sort(key=lambda a: str(a.get("sales_name", "")))

    # Unmatched = sales names with no confident resolution. Add a suggestion +
    # a confidence flag so the UI can offer one-click auto-linking of the safe ones.
    unmatched = []
    high_conf = 0
    for sp in sales_names:
        if sp in resolved and resolved[sp].get("code"):
            continue
        best, conf = _best_suggestion(sp, emp_tokens)
        if conf == "high":
            high_conf += 1
        unmatched.append({"sales_name": sp, "suggestion": best, "confidence": conf})

    return {
        "aliases": aliases,
        "resigned_aliases": hidden_resigned,
        "unmatched": unmatched,
        "employees": employees,
        "summary": {
            "total_sales_names": len(sales_names),
            "matched": sum(1 for sp in sales_names if sp in resolved and resolved[sp].get("code")),
            "unmatched": len(unmatched),
            "manual_aliases": len(aliases),
            "hidden_resigned": len(hidden_resigned),
            "high_confidence": high_conf,
        },
    }


async def run_auto_link(requester_id: str = None, actor_name: str = None):
    """Core high-confidence auto-linker (used by the endpoint AND the sales-upload
    hook). Links every still-unmatched sales name whose best match is UNIQUE, same
    first name and ≥2 shared name parts. Idempotent. Writes an audit event per link."""
    if actor_name is None:
        actor_name = await _actor_name(requester_id or "")
    # Ensure we resolve against the FRESHEST aliases (the match index is cached
    # 60s). Without this, two uploads inside the cache window would both see the
    # same name as "unmatched" and re-link/re-log it — breaking idempotency.
    clear_salesperson_match_cache()
    emp_dir, emp_tokens, active_ids, sales_names, resolved = await _load_link_context()
    sales_branches = await _sales_name_branches()  # pt.176 — for same-branch typo match
    linked = []
    now = datetime.now(timezone.utc).isoformat()
    for sp in sales_names:
        if sp in resolved and resolved[sp].get("code"):
            continue
        best, conf = _best_suggestion(sp, emp_tokens)
        match_kind = "token"
        if conf != "high" or not best:
            # pt.176 — same-branch single-character typo fallback (unique-only, safe).
            tb, tconf = _typo_suggestion(sp, sales_branches.get(normalize_person_name(sp), set()), emp_dir)
            if tconf == "high" and tb:
                best, conf, match_kind = tb, tconf, "typo"
            else:
                continue
        key = normalize_person_name(sp)
        emp = next((e for e in emp_dir if str(e["employee_id"]) == str(best["employee_id"])), None)
        doc = {
            "sales_name": sp,
            "sales_name_norm": key,
            "employee_id": best["employee_id"],
            "employee_name": best["name"],
            "branch_id": (emp or {}).get("branch_id"),
            "updated_at": now,
            "auto_linked": True,
            "auto_linked_by": requester_id or None,
            "auto_linked_by_name": actor_name or None,
            "auto_linked_at": now,
            "match_type": match_kind,
        }
        await db[ALIAS_COL].update_one({"sales_name_norm": key}, {"$set": doc}, upsert=True)
        await _log_alias_event("auto_link", sp, best["employee_id"], best["name"],
                               requester_id, actor_name, confidence=(conf + "-" + match_kind))
        linked.append({"sales_name": sp, "employee_id": best["employee_id"],
                       "employee_name": best["name"], "match_type": match_kind})
    # New links change the resolution map — drop the cache so every downstream
    # report (payout, performance review, audit) sees them immediately.
    if linked:
        clear_salesperson_match_cache()
    return {"success": True, "linked_count": len(linked), "linked": linked}


@router.post("/salesperson-aliases/auto-link")
async def auto_link_salespeople(payload: dict = Body(default={})):
    """One-click: create manual links for every HIGH-confidence unmatched sales
    name. Returns exactly what was linked so the admin can review/undo."""
    return await run_auto_link((payload.get("requester_id") or "").strip())


@router.get("/salesperson-aliases/auto-link-log")
async def auto_link_log(limit: int = Query(100, ge=1, le=500)):
    """Audit trail of auto/manual links & unlinks — newest first — so a wrong
    auto-link can be traced (who/when) and undone."""
    rows = await db[ALIAS_EVENTS_COL].find({}, {"_id": 0}).sort("at", -1).to_list(limit)
    # Flag which sales names are still actively linked (so the UI can offer Undo).
    active_norms = set()
    async for a in db[ALIAS_COL].find({}, {"_id": 0, "sales_name_norm": 1}):
        active_norms.add(a.get("sales_name_norm"))
    for r in rows:
        r["still_linked"] = r.get("sales_name_norm") in active_norms
    return {"events": rows, "count": len(rows)}


@router.post("/salesperson-aliases")
async def set_salesperson_alias(payload: dict = Body(...)):
    """Create/update a manual mapping: sales_name → employee_id."""
    sales_name = (payload.get("sales_name") or "").strip()
    employee_id = (payload.get("employee_id") or "").strip()
    requester_id = (payload.get("requester_id") or "").strip()
    if not sales_name or not employee_id:
        raise HTTPException(status_code=400, detail="sales_name and employee_id are required")

    emp = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "branch_id": 1})
    if not emp:
        raise HTTPException(status_code=404, detail=f"Employee {employee_id} not found")

    key = normalize_person_name(sales_name)
    doc = {
        "sales_name": sales_name,
        "sales_name_norm": key,
        "employee_id": employee_id,
        "employee_name": emp.get("name"),
        "branch_id": emp.get("branch_id"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[ALIAS_COL].update_one(
        {"sales_name_norm": key}, {"$set": doc}, upsert=True
    )
    await _log_alias_event("link", sales_name, employee_id, emp.get("name"),
                           requester_id, await _actor_name(requester_id))
    return {"success": True, "alias": doc}


@router.delete("/salesperson-aliases")
async def delete_salesperson_alias(sales_name: str, requester_id: str = Query(None)):
    key = normalize_person_name(sales_name)
    existing = await db[ALIAS_COL].find_one({"sales_name_norm": key}, {"_id": 0, "sales_name": 1, "employee_id": 1, "employee_name": 1})
    res = await db[ALIAS_COL].delete_one({"sales_name_norm": key})
    if res.deleted_count:
        await _log_alias_event(
            "unlink", (existing or {}).get("sales_name", sales_name),
            (existing or {}).get("employee_id"), (existing or {}).get("employee_name"),
            requester_id or "", await _actor_name(requester_id or ""),
        )
    return {"success": True, "deleted": res.deleted_count}
