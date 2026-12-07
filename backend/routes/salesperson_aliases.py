"""Salesperson → Employee linking (aliases).

Sales uploads often use short / misspelt / initialled names ("NITHYALAKSHMI M",
"DIVIYA KODA") that don't exactly match the employee list. The Target-vs-Actual
view and the PDF/Excel reports show "<code> — <name>" only when a name resolves
to an employee. This module lets an admin manually link the leftover names once.
The mapping is consumed by `helpers.salesperson_match.resolve_salesperson_codes`.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Body, Query, Request

from database import db
from helpers.privacy import can_view_full_profile
from helpers.session_auth import current_actor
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


def _lev_le(a: str, b: str, k: int) -> bool:
    """pt.177 — True when the edit-distance (insert/delete/substitute) between a
    and b is AT MOST k. Bounded DP with an early row-exit; k is small (1–2)."""
    la, lb = len(a), len(b)
    if abs(la - lb) > k:
        return False
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        row_best = cur[0]
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if cur[j] < row_best:
                row_best = cur[j]
        if row_best > k:
            return False
        prev = cur
    return prev[lb] <= k


def _lev_le1(a: str, b: str) -> bool:
    """Kept for back-compat — True when a and b differ by at most one edit."""
    return _lev_le(a, b, 1)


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
    """pt.177 — SAME-BRANCH fuzzy match for a sales name that has no exact/subset
    link. Catches two POS-data quirks, and only when EXACTLY ONE active employee
    in the same branch qualifies (so two distinct people are never merged):
      (a) SMALL TYPOS on a shared first name — edit-distance ≤1 on short names
          (len 5-6) and ≤2 on longer names (len ≥7), e.g. 'JANCY IQBAL' →
          'JANCY IQUBAL', 'PRADEEP KUMAR UDYAVARA' → 'PRADEEP KUMAR UDYANVARA'.
      (b) SWAPPED / REORDERED name parts — identical word set in a different
          order, e.g. 'IQBAL JANCY' → 'JANCY IQBAL'."""
    sp_norm = normalize_person_name(sp_name)
    sp_first = _first_token(sp_name)
    if not sp_norm or not sp_first or not sp_branches:
        return None, "none"
    sp_tokset = frozenset(sp_norm.split())
    cands = []
    for e in emp_dir:
        eb = _norm_branch(e.get("branch_id"))
        if not eb or eb not in sp_branches:
            continue
        en = normalize_person_name(e["name"])
        if not en or en == sp_norm:
            continue
        matched = False
        # (b) swapped / reordered name parts — same word set, different order.
        if len(sp_tokset) >= 2 and sp_tokset == frozenset(en.split()):
            matched = True
        # (a) small typo sharing the first name.
        elif _first_token(e["name"]) == sp_first and len(sp_norm) >= 5:
            matched = _lev_le(sp_norm, en, 2 if len(sp_norm) >= 7 else 1)
        if matched:
            cands.append(e)
    if len(cands) == 1:
        return {"employee_id": cands[0]["employee_id"], "name": cands[0]["name"]}, "high"
    return None, "none"


def _first_name_suggestion(sp_name: str, sp_branches: set, emp_dir: list):
    """pt.299 — SINGLE-token POS spelling (e.g. 'AJNAS', 'VASIL', 'SANNA'): the
    sales name IS the first name of an active employee. Safe when it is the first
    name of exactly ONE active employee company-wide, OR — when two people share
    the first name (AJNAS @ KARAMA vs AJNAS PATTYSSERY @ MUSAFFAH) — of exactly
    one active employee posted at a branch where that sales name rang bills."""
    sp_norm = normalize_person_name(sp_name)
    if not sp_norm or len(sp_norm.split()) != 1:
        return None, "none"
    cands = [e for e in emp_dir if _first_token(e["name"]) == sp_norm]
    if len(cands) == 1:
        return {"employee_id": cands[0]["employee_id"], "name": cands[0]["name"]}, "high"
    if len(cands) > 1 and sp_branches:
        same_br = [e for e in cands if _norm_branch(e.get("branch_id")) in sp_branches]
        if len(same_br) == 1:
            return {"employee_id": same_br[0]["employee_id"], "name": same_br[0]["name"]}, "high"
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
    _sales_br = await _sales_name_branches()
    for sp in sales_names:
        if sp in resolved and resolved[sp].get("code"):
            continue
        best, conf = _best_suggestion(sp, emp_tokens)
        if conf != "high":
            _spb = _sales_br.get(normalize_person_name(sp), set())
            tb, tconf = _typo_suggestion(sp, _spb, employees)
            if tconf == "high" and tb:
                best, conf = tb, tconf
            else:
                fb, fconf = _first_name_suggestion(sp, _spb, employees)  # pt.299
                if fconf == "high" and fb:
                    best, conf = fb, fconf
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
            _spb = sales_branches.get(normalize_person_name(sp), set())
            tb, tconf = _typo_suggestion(sp, _spb, emp_dir)
            if tconf == "high" and tb:
                best, conf, match_kind = tb, tconf, "typo"
            else:
                # pt.299 — first-name-only POS spelling, disambiguated by branch.
                fb, fconf = _first_name_suggestion(sp, _spb, emp_dir)
                if fconf == "high" and fb:
                    best, conf, match_kind = fb, fconf, "first-name"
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


ALIAS_EDIT_MSG = "Only 007, JIJI (110) and SuperAdmin can map salesperson names"


def _gate_alias_edit(request: Request):
    """pt.290 — alias mapping follows the profile-privacy allow-list."""
    if not can_view_full_profile(current_actor(request)):
        raise HTTPException(status_code=403, detail=ALIAS_EDIT_MSG)


@router.post("/salesperson-aliases")
async def set_salesperson_alias(request: Request, payload: dict = Body(...)):
    """Create/update a manual mapping: sales_name → employee_id."""
    _gate_alias_edit(request)
    sales_name = (payload.get("sales_name") or "").strip()
    employee_id = (payload.get("employee_id") or "").strip()
    requester_id = (payload.get("requester_id") or "").strip() or str(current_actor(request).get("employee_id") or "")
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
    clear_salesperson_match_cache()
    await _log_alias_event("link", sales_name, employee_id, emp.get("name"),
                           requester_id, await _actor_name(requester_id))
    return {"success": True, "alias": doc}


# ───────────────── pt.622 — Name Mismatch List ─────────────────
GUESS_RULES = {"token_subset": "part of the name", "first_name": "first name only"}


async def name_mismatches() -> dict:
    """Bill names of the last 6 months that differ from the HR name of the ACTIVE employee they belong to.
    `rows` = matched only by a guess (part of the name / first name; nothing is saved, so a new joiner with a similar name
    would detach the bills) → one tap saves the link. `linked` = differing names that are saved links already."""
    since = (datetime.now(timezone.utc) - timedelta(days=183)).date().isoformat()
    bills = await db["sales_invoices"].aggregate([
        {"$match": {"date": {"$gte": since}, "sales_person": {"$nin": [None, ""]}}},
        {"$group": {"_id": "$sales_person", "invs": {"$addToSet": "$invoice_no"}, "last": {"$max": "$date"}, "brs": {"$addToSet": "$branch"}}},
        {"$project": {"bills": {"$size": "$invs"}, "last": 1, "brs": 1}},
    ]).to_list(None)
    resolved = await resolve_salesperson_codes(db, [b["_id"] for b in bills])
    active = {str(u["employee_id"]): u async for u in db["users"].find(
        {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1})}
    rows, linked = [], 0
    for b in bills:
        hit = resolved.get(b["_id"]) or {}
        emp = active.get(str(hit.get("code") or ""))
        if not emp or normalize_person_name(b["_id"]) == normalize_person_name(emp.get("name")):
            continue
        if hit.get("rule") not in GUESS_RULES:
            linked += 1
            continue
        rows.append({"sales_name": b["_id"], "employee_id": emp["employee_id"], "employee_name": emp.get("name") or "", "branch_id": emp.get("branch_id") or "",
                     "rule": hit["rule"], "how": GUESS_RULES[hit["rule"]], "bills": int(b.get("bills") or 0), "last_bill": b.get("last") or "",
                     "stores": sorted(str(x) for x in (b.get("brs") or []) if x)})
    rows.sort(key=lambda r: (-r["bills"], r["sales_name"]))
    return {"rows": rows, "count": len(rows), "linked": linked, "since": since}


@router.get("/salesperson-aliases/mismatches")
async def list_name_mismatches(request: Request):
    return {**await name_mismatches(), "can_link": can_view_full_profile(current_actor(request))}


async def link_mismatches(rid: str, sales_name: str = "") -> list:
    """Save the guessed match as a link — one bill name, or (no name) every name on the list → the rows that were linked."""
    only = normalize_person_name(sales_name or "")
    clear_salesperson_match_cache()
    todo = [r for r in (await name_mismatches())["rows"] if not only or normalize_person_name(r["sales_name"]) == only]
    if only and not todo:
        raise HTTPException(status_code=404, detail="That name is not on the list any more — it is linked already or has no bills in the last 6 months")
    actor_name = await _actor_name(rid)
    for r in todo:
        key = normalize_person_name(r["sales_name"])
        await db[ALIAS_COL].update_one({"sales_name_norm": key}, {"$set": {
            "sales_name": r["sales_name"], "sales_name_norm": key, "employee_id": r["employee_id"], "employee_name": r["employee_name"],
            "branch_id": r["branch_id"], "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
        await _log_alias_event("link", r["sales_name"], r["employee_id"], r["employee_name"], rid, actor_name, confidence=r["how"])
    clear_salesperson_match_cache()
    return todo


@router.post("/salesperson-aliases/mismatches/link")
async def link_name_mismatches(request: Request, payload: dict = Body(default={})):
    """One tap: `sales_name` = that bill name · without it = every name on the list."""
    _gate_alias_edit(request)
    done = await link_mismatches(str(current_actor(request).get("employee_id") or ""), payload.get("sales_name") or "")
    return {"success": True, "count": len(done), "linked": [{"sales_name": r["sales_name"], "employee_id": r["employee_id"], "employee_name": r["employee_name"]} for r in done]}


@router.delete("/salesperson-aliases")
async def delete_salesperson_alias(request: Request, sales_name: str, requester_id: str = Query(None)):
    _gate_alias_edit(request)
    key = normalize_person_name(sales_name)
    existing = await db[ALIAS_COL].find_one({"sales_name_norm": key}, {"_id": 0, "sales_name": 1, "employee_id": 1, "employee_name": 1})
    res = await db[ALIAS_COL].delete_one({"sales_name_norm": key})
    if res.deleted_count:
        clear_salesperson_match_cache()
        await _log_alias_event(
            "unlink", (existing or {}).get("sales_name", sales_name),
            (existing or {}).get("employee_id"), (existing or {}).get("employee_name"),
            requester_id or "", await _actor_name(requester_id or ""),
        )
    return {"success": True, "deleted": res.deleted_count}
