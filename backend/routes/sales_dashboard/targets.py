# ruff: noqa: F403, F405
"""Targets endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403
from .core import _is_sales_target_eligible  # noqa: F401
from typing import Any  # noqa: E402
from fastapi import Request  # noqa: E402
from helpers.incentive_exempt import incentive_gp_expr  # noqa: E402


# ───────────────────────────── pt.484 — month rule for target edits ─────────────────────────────
# Current & future months: everyone with target authority. LAST month: HR / the owner (007) / superadmin only.
# Older months: closed for all (incentives already paid on them).
PREV_MONTH_EDITOR_ROLES = {"hr", "superadmin"}
PREV_MONTH_EDITOR_IDS = {"007"}
_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _month_label(year: int, month: int) -> str:
    return f"{_MONTH_ABBR[max(1, min(12, month)) - 1]} {year}"


def month_edit_block(actor_role: str, actor_id: str, year: int, month: int) -> Optional[str]:
    """None when the month may be edited by this actor, else the reason it is blocked."""
    from helpers.uae_date import uae_now
    now = uae_now()
    cur, sel = now.year * 12 + now.month, int(year) * 12 + int(month)
    if sel >= cur:
        return None
    if sel == cur - 1:
        if (actor_role or "").lower() in PREV_MONTH_EDITOR_ROLES or str(actor_id or "") in PREV_MONTH_EDITOR_IDS:
            return None
        return "last month's targets can only be changed by HR or the owner (007)"
    return "closed month — targets older than last month cannot be changed"


async def _actor_role(employee_id: Optional[str]) -> str:
    if not employee_id or str(employee_id).upper() == "SYSTEM":
        return ""
    u = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "role": 1})
    return ((u or {}).get("role") or "").lower()


async def _assert_month_open(employee_id: Optional[str], year: int, month: int) -> None:
    role = await _actor_role(employee_id)
    if not role:
        return   # internal / SYSTEM writes
    why = month_edit_block(role, employee_id or "", year, month)
    if why:
        raise HTTPException(status_code=403, detail=f"{_month_label(year, month)}: {why}")


@router.get("/targets/month-rule")
async def targets_month_rule(employee_id: str = Query(...), year: int = Query(...), month: int = Query(..., ge=1, le=12)):
    """pt.484 — tells the screen whether THIS person may edit THIS month (and why not)."""
    role = await _actor_role(employee_id)
    why = month_edit_block(role, employee_id, year, month)
    from helpers.uae_date import uae_now
    now = uae_now()
    cur, sel = now.year * 12 + now.month, year * 12 + month
    return {"year": year, "month": month, "editable": why is None, "reason": why,
            "kind": "open" if sel >= cur else ("previous" if sel == cur - 1 else "closed"),
            "previous_month_editor": role in PREV_MONTH_EDITOR_ROLES or str(employee_id) in PREV_MONTH_EDITOR_IDS}


# ───────────────────────────── pt.485 — store directors are told when HR / 007 corrects a past month ─────────────────────────────
_DIRECTOR_ROLES_FOR_ALERT = ("director", "cluster_director")
_FIELD_LABEL = {"target_amount": "Sales", "gp_target_amount": "GP", "scheme_target_amount": "Scheme"}


async def directors_by_branch() -> Dict[str, List[str]]:
    """{STORE: [Store Director ids]} — Duty-Roster approvers for the store ∪ directors whose branch scope contains it."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    out: Dict[str, set] = {}
    try:
        from routes.duty_roster import get_settings as _dr_settings
        for key, v in (((await _dr_settings()).get("store_roles") or {}).items()):
            out.setdefault(key, set()).update(str(x) for x in (v or {}).get("approvers") or [])
    except Exception:  # noqa: BLE001
        pass
    async for u in db.users.find({"role": {"$in": list(_DIRECTOR_ROLES_FOR_ALERT)}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}):
        for b in await get_user_allowed_branches(db, u["employee_id"]) or []:
            out.setdefault(normalize_branch(b) or b, set()).add(str(u["employee_id"]))
    return {k: sorted(v) for k, v in out.items()}


async def branch_directors(branch: str) -> List[str]:
    """Store Director(s) of a branch."""
    from helpers.branch_scope import normalize_branch
    return (await directors_by_branch()).get(normalize_branch(branch) or (branch or "").upper(), [])


def _fmt_aed(v) -> str:
    try:
        return f"{float(v or 0):,.0f}"
    except (TypeError, ValueError):
        return str(v)


async def alert_target_corrections(actor: Dict[str, Any], audits: List[Dict[str, Any]], dry_run: bool = False) -> Dict[str, Any]:
    """One WhatsApp + bell per Store Director per (branch, month) listing what HR / the owner changed."""
    from helpers.notifications import create_notification
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    by = f"{actor.get('name') or actor.get('employee_id')} ({'owner' if str(actor.get('employee_id')) == '007' else (actor.get('role') or 'HR').upper()})"
    groups: Dict[tuple, Dict[str, list]] = {}
    for a in audits:
        g = groups.setdefault((a["branch"], int(a["year"]), int(a["month"])), {})
        g.setdefault(a["employee_name"], []).append(f"{_FIELD_LABEL.get(a['field'], a['field'])} {_fmt_aed(a['old_value'])} → {_fmt_aed(a['new_value'])}")
    out = {"groups": 0, "notified": [], "no_director": [], "dry_run": dry_run, "messages": []}
    _actor_doc = await db.users.find_one({"employee_id": str(actor.get("employee_id"))}, {"_id": 0, "is_test_account": 1}) or {}
    actor_is_test = bool(_actor_doc.get("is_test_account"))   # QA actors only ever reach QA directors
    for (branch, y, m), people in groups.items():
        out["groups"] += 1
        lines = [f"• {n}: {' · '.join(ch)}" for n, ch in people.items()]
        head = f"{by} corrected *{_month_label(y, m)}* targets for {len(people)} of your {branch} staff:"
        text = head + "\n" + "\n".join(lines[:12]) + (f"\n… and {len(lines) - 12} more" if len(lines) > 12 else "") + "\nFull detail: Nishka One → Set Targets → Audit Log."
        directors = [d for d in await branch_directors(branch) if d != str(actor.get("employee_id"))]
        if actor_is_test:
            directors = [d for d in directors if ((await db.users.find_one({"employee_id": d}, {"_id": 0, "is_test_account": 1})) or {}).get("is_test_account")]
        if not directors:
            out["no_director"].append(branch)
        out["messages"].append({"branch": branch, "month": _month_label(y, m), "to": directors, "text": text})
        if dry_run:
            continue
        for d in directors:
            u = await db.users.find_one({"employee_id": d}, {"_id": 0, "employee_id": 1, "name": 1, "mobile": 1, "phone": 1, "whatsapp": 1, "mobile_number": 1, "whatsapp_number": 1, "is_test_account": 1})
            if not u:
                continue
            try:
                await create_notification(f"{_month_label(y, m)} targets corrected · {branch}", head.replace("*", "") + " " + "; ".join(ch for chs in people.values() for ch in chs)[:400], "target_corrected",
                                          recipient_employee_id=d, reference_type="targets", reference_id=f"{branch}|{y}-{m:02d}")
            except Exception as e:  # noqa: BLE001
                logger.warning("[targets] bell to %s failed: %s", d, e)
            mob, _ch = _choose_otp_mobile(u)
            if mob:
                try:
                    first = (u.get("name") or "").split()[0].title() or "there"
                    await send_whatsapp_text(mob, f"Hi {first}. {text}", context={"module": "targets", "kind": "target_corrected", "employee_id": d, "branch": branch})
                    out["notified"].append(d)
                except Exception as e:  # noqa: BLE001
                    logger.warning("[targets] WhatsApp to %s failed: %s", d, e)
        await db.target_change_alerts.insert_one({"alert_id": str(uuid.uuid4()), "at": datetime.now(timezone.utc).isoformat(), "by": actor.get("employee_id"), "by_name": actor.get("name"),
                                                 "branch": branch, "year": y, "month": m, "to": directors, "people": list(people.keys()), "text": text})
    return out


@router.post("/targets/correction-alert/preview")
async def correction_alert_preview(employee_id: str = Query(...), year: int = Query(...), month: int = Query(..., ge=1, le=12), branch: Optional[str] = Query(None)):
    """pt.485 — HR / owner: see who would be told (and what) for the corrections already made to a month."""
    role = await _actor_role(employee_id)
    if not (role in PREV_MONTH_EDITOR_ROLES or str(employee_id) in PREV_MONTH_EDITOR_IDS):
        raise HTTPException(status_code=403, detail="HR / owner only")
    q: Dict[str, Any] = {"year": year, "month": month, "changed_by": str(employee_id)}
    if branch:
        q["branch"] = branch
    audits = await db.employee_target_audit.find(q, {"_id": 0}).sort("changed_at", -1).to_list(500)
    u = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1})
    return await alert_target_corrections(u or {"employee_id": employee_id}, audits, dry_run=True)


@router.get("/targets/unlinked-salespeople")
async def unlinked_salespeople(employee_id: str = Query(...), branch: Optional[str] = Query(None)):
    """pt.176 — sales names (in the caller's branch scope) that are NOT tied to
    any employee, so the Set Salesperson Targets screen can warn about phantom
    rows whose sales won't show under the right person. Read-only."""
    from helpers.salesperson_match import resolve_salesperson_codes
    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)  # None = all branches
    q: dict = {"sales_person": {"$nin": ["", None]}}
    if branch and branch not in ("ALL", "", "all"):
        q["branch"] = branch
    elif allowed is not None:
        q["branch"] = {"$in": list(allowed)}
    pipe = [{"$match": q},
            {"$group": {"_id": {"sp": "$sales_person", "br": "$branch"}, "n": {"$sum": 1}}}]
    rows: dict = {}
    async for r in db["sales_invoices"].aggregate(pipe):
        sp = str(r["_id"].get("sp") or "").strip()
        if not sp:
            continue
        e = rows.setdefault(sp, {"sales_name": sp, "branch": r["_id"].get("br"), "invoices": 0})
        e["invoices"] += r.get("n", 0)
    resolved = await resolve_salesperson_codes(db, list(rows.keys()))
    unlinked = [v for k, v in rows.items() if not (resolved.get(k) or {}).get("code")]
    unlinked.sort(key=lambda x: -x["invoices"])
    return {"count": len(unlinked), "unlinked": unlinked}


@router.post("/targets/branch")
async def set_branch_target(
    branch: str = Query(...),
    month: int = Query(...),
    year: int = Query(...),
    target_amount: float = Query(...),
    created_by: str = Query("SYSTEM")
):
    """Set monthly sales target for a branch."""
    await _assert_month_open(created_by, year, month)
    await db[TARGETS_COL].update_one(
        {"branch": branch.upper(), "month": month, "year": year},
        {"$set": {
            "branch": branch.upper(),
            "month": month,
            "year": year,
            "target_amount": target_amount,
            "updated_by": created_by,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }},
        upsert=True
    )
    return {"success": True, "branch": branch.upper(), "month": month, "year": year, "target_amount": target_amount}


@router.get("/targets/branch")
async def get_branch_targets(
    month: Optional[int] = None,
    year: Optional[int] = None,
    branch: Optional[str] = None
):
    """Get branch sales targets."""
    query = {}
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    if branch:
        query["branch"] = branch.upper()
    targets = []
    async for doc in db[TARGETS_COL].find(query, {"_id": 0}):
        targets.append(doc)
    return {"targets": targets}


@router.post("/targets/branch/bulk")
async def set_branch_targets_bulk(
    data: List[Dict],
    created_by: str = Query("SYSTEM")
):
    """Set targets for multiple branches at once. Each item: {branch, month, year, target_amount}"""
    updated = 0
    skipped_closed: List[str] = []
    _role = await _actor_role(created_by)
    for item in data:
        _mblock = month_edit_block(_role, created_by, int(item["year"]), int(item["month"])) if _role else None
        if _mblock:
            skipped_closed.append(f"{item['branch']} ({_month_label(int(item['year']), int(item['month']))}): {_mblock}")
            continue
        await db[TARGETS_COL].update_one(
            {"branch": item["branch"].upper(), "month": item["month"], "year": item["year"]},
            {"$set": {
                "branch": item["branch"].upper(),
                "month": item["month"],
                "year": item["year"],
                "target_amount": item["target_amount"],
                "updated_by": created_by,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }},
            upsert=True
        )
        updated += 1
    return {"success": True, "updated": updated, "skipped_closed": skipped_closed, "skipped_closed_count": len(skipped_closed)}


# ============ EMPLOYEE TARGETS CRUD ============

@router.post("/targets/employee")
async def set_employee_target(
    employee_name: str = Query(...),
    branch: str = Query(...),
    month: int = Query(...),
    year: int = Query(...),
    target_amount: float = Query(...),
    assigned_by: str = Query("SYSTEM")
):
    """Set monthly sales target for an individual employee (salesperson)."""
    await _assert_month_open(assigned_by, year, month)
    await db[EMP_TARGETS_COL].update_one(
        {"employee_name": employee_name.upper(), "branch": branch.upper(), "month": month, "year": year},
        {"$set": {
            "employee_name": employee_name.upper(),
            "branch": branch.upper(),
            "month": month,
            "year": year,
            "target_amount": target_amount,
            "assigned_by": assigned_by,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }},
        upsert=True
    )
    return {"success": True, "employee_name": employee_name.upper(), "target_amount": target_amount}


@router.get("/targets/employee")
async def get_employee_targets(
    month: Optional[int] = None,
    year: Optional[int] = None,
    branch: Optional[str] = None,
    employee_name: Optional[str] = None
):
    """Get employee sales targets."""
    query = {}
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    if branch:
        query["branch"] = branch.upper()
    if employee_name:
        query["employee_name"] = employee_name.upper()
    targets = []
    async for doc in db[EMP_TARGETS_COL].find(query, {"_id": 0}):
        targets.append(doc)
    return {"targets": targets}


@router.post("/targets/employee/bulk")
async def set_employee_targets_bulk(
    data: List[Dict],
    assigned_by: str = Query("SYSTEM")
):
    """Set targets for multiple employees. Each item:
    {employee_name, branch, month, year, target_amount, gp_target_amount?}.

    Server-side authorization: only users with role in
    {director, coo, chairman, md, superadmin} may persist target changes.
    Every change is recorded in `employee_target_audit` for traceability.
    """
    # Resolve role from assigned_by (employee_id). Block if not permitted.
    actor_role = ""
    actor_name = ""
    actor_primary_branch = ""
    if assigned_by and assigned_by.upper() != "SYSTEM":
        actor = await db.users.find_one(
            {"employee_id": assigned_by},
            {"_id": 0, "role": 1, "name": 1, "branch_id": 1}
        )
        actor_role = (actor or {}).get("role", "").lower()
        actor_name = (actor or {}).get("name", "")
        actor_primary_branch = (actor or {}).get("branch_id", "") or ""
        # v213.53 — HR added as an allowed role for setting sales targets.
        # The Permission Center grants HR access to the page; without this
        # the front-end let them onto the form but the backend POST then
        # returned 403 ("Access Restricted" via API). Matched against the
        # frontend gate in `employee-sales-targets.tsx`.
        # v213.53 — HR added. 2026-06 — MANAGER added: a store's manager may set
        # targets for their branch's staff (branch-based, same as the director).
        # pt.488 — cluster / zonal Store Directors (e.g. 178) set targets for their stores like a director.
        allowed = {"director", "cluster_director", "zonal_director", "manager", "coo", "chairman", "md", "superadmin", "hr"}
        if actor_role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{actor_role or 'unknown'}' not permitted to set salesperson targets. "
                       f"Required: {sorted(allowed)}"
            )

    # Roles that may edit any branch (HQ-level). Directors are scoped to their
    # PRIMARY branch only — this prevents two directors sharing a branch (e.g.
    # SAMEER + SHINOJ both seeing BARSHA) from accidentally overwriting each
    # other's targets. v213.53 — HR is a head-office role, so they bypass
    # branch scoping (same as COO/MD/Chairman/SuperAdmin).
    bypass_branch_lock = {"superadmin", "coo", "chairman", "md", "hr"}

    # ── Branch alias canonicaliser ────────────────────────────────────────
    # users.branch_id is stored in mixed-case ("AL Karama", "Al Barsha",
    # "Mussafah") while sales_invoices.branch & employee_sales_targets.branch
    # are stored short+UPPER ("KARAMA", "BARSHA", "MUSAFFAH"). A simple
    # case-fold compare would always fail, which previously caused EVERY
    # director's save to be silently blocked. Map both sides to a canonical
    # key so the lock works correctly.
    _BRANCH_ALIASES = {
        "KARAMA":   {"ALKARAMA", "KARAMA"},
        "BARSHA":   {"ALBARSHA", "BARSHA"},
        "HAMDAN":   {"HAMDAN"},
        "MUSAFFAH": {"MUSAFFAH", "MUSSAFAH", "MUSSAFFAH"},
        "MEENABAZAR": {"MEENABAZAR", "MEENABAZAAR"},
        "HO":       {"HO", "HEADOFFICE"},
    }
    def _canon_branch(b: str) -> str:
        """Map any branch-string variant to its canonical short key."""
        key = "".join(ch for ch in str(b or "").upper() if ch.isalnum())
        if not key:
            return ""
        for canon, aliases in _BRANCH_ALIASES.items():
            if key in aliases:
                return canon
        return key  # unknown branch → use raw key (still consistent compare)
    actor_primary_key = _canon_branch(actor_primary_branch)
    # 2026-06 — Target-set scope is purely BRANCH-based (never per-employee
    # director_id). A DIRECTOR (store head) or MANAGER may set targets for any
    # staff whose HOME branch is in their scope — director = assigned∪directed
    # branches, manager = their station branch — matching the roster they see.
    # HQ roles (coo/md/chairman/hr/superadmin) bypass entirely.
    from helpers.branch_scope import get_user_allowed_branches as _guab_lock
    _scoped_roles = ("director", "cluster_director", "zonal_director", "manager")
    _allowed_lock = await _guab_lock(db, assigned_by) if actor_role in _scoped_roles else None
    actor_allowed_keys = {_canon_branch(b) for b in (_allowed_lock or []) if b}
    # Enforce for any branch-scoped director/manager. An empty allowed set
    # (mis-configured user with no branch) then blocks ALL items, never unlocks.
    enforce_lock = actor_role in _scoped_roles and _allowed_lock is not None

    updated = 0
    saved: List[Dict] = []   # pt.622 — what is in the database now, row by row (the page shows it as a receipt)
    consolidated = 0  # count of stale other-branch rows removed (v213.147)
    skipped_locked: List[str] = []
    skipped_closed: List[str] = []   # pt.484 — past months: last month HR / 007 only, older months closed
    audit_inserts = []
    now_iso = datetime.now(timezone.utc).isoformat()

    # v213.152 — Bind every target to a stable employee_id (not a fuzzy name).
    # Misspelled / variant names (e.g. "BELCHMAN JR ONGAYO" vs "...ONGAYAO")
    # previously created duplicate targets across branches that the dashboard
    # summed/scattered. Resolve all names ONCE, then store employee_id and
    # de-dupe by it so a person has exactly one target per (year, month).
    from helpers.salesperson_match import resolve_salesperson_codes
    _id_map = await resolve_salesperson_codes(
        db, [str(it.get("employee_name") or "") for it in data])
    # pt.406 — tell the saver which names differ from the bill spelling (auto-mapped by code) / could not be linked
    from helpers.target_name_check import check_target_names
    _name_check = await check_target_names(
        db, [(str(it.get("employee_name") or "").upper(), None) for it in data if str(it.get("employee_name") or "").strip().upper() not in JUNK_TARGET_NAMES], _id_map)

    # v213.235 (2026-06-22) — Auto-stamp the canonical HOME branch
    # (Employee-Management `users.branch_id`) on every saved target. The
    # Set-Targets roster groups people by their CURRENT home branch, but the
    # row used to be stored under whatever branch the client sent — so a person
    # who transferred (e.g. a Safari Mall opener seeded under KARAMA) kept a
    # target row under the OLD branch and the branch-filtered portal showed
    # "Monthly Target: Not set". Stamping the home branch here means the STORED
    # row always agrees with the roster, and the consolidation sweep below drops
    # any leftover other-branch row → exactly one self-healing row per person.
    from helpers.branch_attribution import build_branch_override_map as _bom_v235
    from helpers.branch_scope import normalize_branch as _nb_v235
    _home_map_v235 = await _bom_v235(db)
    _home_norm_v235 = {" ".join(k.split()): v for k, v in _home_map_v235.items()}

    for item in data:
        emp_name = item["employee_name"].upper()
        # Skip Excel/validation artefacts (e.g. "VALID") that surface as
        # phantom salespeople in Target vs Actual. See helpers/data_hygiene.py.
        if emp_name.strip() in JUNK_TARGET_NAMES:
            continue
        branch = item["branch"].upper()
        # v213.235 — override with the employee's canonical home branch when known.
        _hb_v235 = _home_map_v235.get(emp_name) or _home_norm_v235.get(" ".join(emp_name.split()))
        if _hb_v235:
            _hb_canon_v235 = _nb_v235(_hb_v235)
            if _hb_canon_v235:
                branch = _hb_canon_v235
        month = item["month"]
        year = item["year"]
        new_sales = float(item.get("target_amount") or 0) if item.get("target_amount") is not None else None
        new_gp = float(item.get("gp_target_amount") or 0) if item.get("gp_target_amount") is not None else None
        # pt.380 — scheme target (AED of new monthly instalment value); optional, same row as GP
        new_scheme = float(item.get("scheme_target_amount") or 0) if item.get("scheme_target_amount") is not None else None

        # v213.152 — resolve to a stable employee_id (do NOT rename the row:
        # dashboards still join target<->sales by name, and the sales-invoice
        # spelling must be preserved). We only ADD employee_id and de-dupe by it.
        _hit = _id_map.get(item.get("employee_name")) or _id_map.get(emp_name)
        resolved_id = _hit["code"] if _hit else None

        # Primary-branch lock: directors can only mutate rows within their
        # OWN branch scope (assigned ∪ directed), not just their primary store.
        if enforce_lock and _canon_branch(branch) not in actor_allowed_keys:
            skipped_locked.append(f"{emp_name} ({branch})")
            continue
        # pt.484 — month rule (skipped for internal SYSTEM writes)
        _mblock = month_edit_block(actor_role, assigned_by, int(year), int(month)) if actor_role else None
        if _mblock:
            skipped_closed.append(f"{emp_name} ({_month_label(int(year), int(month))}): {_mblock}")
            continue

        # Read existing for diff — pt.299: by stable employee_id first (so a row
        # stored under an older spelling still counts as "existing" and the audit
        # shows the TRUE old value), else by the exact name key.
        existing = None
        if resolved_id:
            existing = await db[EMP_TARGETS_COL].find_one(
                {"employee_id": resolved_id, "month": month, "year": year},
                {"_id": 0, "target_amount": 1, "gp_target_amount": 1, "scheme_target_amount": 1}, sort=[("updated_at", -1)]
            )
        if not existing:
            existing = await db[EMP_TARGETS_COL].find_one(
                {"employee_name": emp_name, "branch": branch, "month": month, "year": year},
                {"_id": 0, "target_amount": 1, "gp_target_amount": 1, "scheme_target_amount": 1}
            ) or {}
        old_sales = float(existing.get("target_amount") or 0)
        if new_sales is None:   # pt.623 — no Sales figure sent (one-tap GP target) → the Sales target stays
            new_sales = old_sales
        old_gp = float(existing.get("gp_target_amount") or 0)
        old_scheme = float(existing.get("scheme_target_amount") or 0)

        set_doc: Dict = {
            "employee_name": emp_name,
            "branch": branch,
            "month": month,
            "year": year,
            "target_amount": new_sales,
            "assigned_by": assigned_by,
            "updated_at": now_iso,
        }
        if new_gp is not None:
            set_doc["gp_target_amount"] = new_gp
        if new_scheme is not None:
            set_doc["scheme_target_amount"] = new_scheme
        if resolved_id:
            set_doc["employee_id"] = resolved_id

        await db[EMP_TARGETS_COL].update_one(
            {"employee_name": emp_name, "branch": branch, "month": month, "year": year},
            {"$set": set_doc},
            upsert=True
        )
        updated += 1
        saved.append({"employee_name": emp_name, "employee_id": resolved_id or "", "branch": branch,
                      "gp_target_amount": new_gp if new_gp is not None else old_gp, "gp_was": old_gp, "gp_sent": new_gp is not None,
                      "scheme_target_amount": new_scheme if new_scheme is not None else old_scheme, "scheme_was": old_scheme, "scheme_sent": new_scheme is not None})

        # v213.147 — Single-target-per-month invariant.
        # A salesperson has exactly ONE target per (year, month); `branch` is
        # just an attribute of that row. When a salesperson changes branch
        # (e.g. now selling in HAMDAN but seeded under KARAMA), the old branch
        # row lingers and the dashboard SUMS both rows — inflating the GP
        # target (user saved 36,200, screen showed 41,200 = 36,200 + a stale
        # 5,000 KARAMA row). The save just declared the authoritative branch,
        # so drop any other-branch rows for the same person+period.
        stale = await db[EMP_TARGETS_COL].delete_many(
            {
                "employee_id": resolved_id,
                "month": month,
                "year": year,
                "$or": [{"branch": {"$ne": branch}}, {"employee_name": {"$ne": emp_name}}],
            } if resolved_id else {
                "employee_name": emp_name,
                "month": month,
                "year": year,
                "branch": {"$ne": branch},
            }
        )
        consolidated += stale.deleted_count

        # Audit entries: one per changed field
        if abs(old_sales - new_sales) > 0.01:
            audit_inserts.append({
                "employee_name": emp_name, "branch": branch, "month": month, "year": year,
                "field": "target_amount", "old_value": old_sales, "new_value": new_sales,
                "changed_by": assigned_by, "changed_by_name": actor_name, "changed_by_role": actor_role,
                "changed_at": now_iso,
            })
        if new_gp is not None and abs(old_gp - new_gp) > 0.01:
            audit_inserts.append({
                "employee_name": emp_name, "branch": branch, "month": month, "year": year,
                "field": "gp_target_amount", "old_value": old_gp, "new_value": new_gp,
                "changed_by": assigned_by, "changed_by_name": actor_name, "changed_by_role": actor_role,
                "changed_at": now_iso,
            })
        if new_scheme is not None and abs(old_scheme - new_scheme) > 0.01:
            audit_inserts.append({
                "employee_name": emp_name, "branch": branch, "month": month, "year": year,
                "field": "scheme_target_amount", "old_value": old_scheme, "new_value": new_scheme,
                "changed_by": assigned_by, "changed_by_name": actor_name, "changed_by_role": actor_role,
                "changed_at": now_iso,
            })

    if audit_inserts:
        await db.employee_target_audit.insert_many(audit_inserts)
        # pt.485 — HR / 007 / superadmin corrected a PAST month → tell the store directors concerned
        try:
            from helpers.uae_date import uae_now
            _n = uae_now()
            _past = [a for a in audit_inserts if int(a["year"]) * 12 + int(a["month"]) < _n.year * 12 + _n.month]
            if _past and (actor_role in PREV_MONTH_EDITOR_ROLES or str(assigned_by) in PREV_MONTH_EDITOR_IDS):
                asyncio.ensure_future(alert_target_corrections({"employee_id": assigned_by, "name": actor_name, "role": actor_role}, _past))
        except Exception as _e:  # noqa: BLE001
            logger.warning("[targets] correction alert skipped: %s", _e)

    return {
        "success": True,
        "updated": updated,
        "saved": saved,
        "saved_at": now_iso,
        "consolidated_stale": consolidated,
        "audit_entries": len(audit_inserts),
        "skipped_locked": skipped_locked,
        "skipped_count": len(skipped_locked) + len(skipped_closed),
        "skipped_closed": skipped_closed,   # pt.484
        "skipped_closed_count": len(skipped_closed),
        "warnings": _name_check["warnings"],
        "name_check": {k: _name_check[k] for k in ("mapped", "pos_mismatch", "unmatched")},
    }


@router.get("/targets/audit")
async def get_target_audit(
    year: Optional[int] = None,
    month: Optional[int] = None,
    employee_name: Optional[str] = None,
    branch: Optional[str] = None,
    limit: int = 200,
):
    """List target-change audit entries — newest first.

    Filters: year/month, employee_name (exact, upper-cased), branch (upper).
    """
    q: Dict = {}
    if year is not None: q["year"] = int(year)
    if month is not None: q["month"] = int(month)
    if employee_name:   # pt.621 — changes logged while the name still had a doubled space are found too
        import re as _re
        q["employee_name"] = {"$regex": "^" + r"\s+".join(_re.escape(w) for w in employee_name.upper().split()) + "$"}
    if branch: q["branch"] = branch.upper()
    out = []
    async for r in db.employee_target_audit.find(q, {"_id": 0}).sort("changed_at", -1).limit(max(1, min(int(limit), 1000))):
        out.append(r)
    return {"count": len(out), "entries": out}


# Roles / flags that may view ALL branches' target-change history.
_AUDIT_SEE_ALL_ROLES = {"superadmin", "coo", "md", "chairman", "hr"}


@router.get("/targets/audit-log")
async def get_target_audit_log(
    year: Optional[int] = None,
    month: Optional[int] = None,
    employee_name: Optional[str] = None,
    branch: Optional[str] = None,
    source: Optional[str] = None,
    viewer_id: Optional[str] = None,
    meaningful_only: bool = True,
    limit: int = 300,
):
    """Normalised target-change audit feed (newest first).

    `employee_target_audit` holds two doc shapes — the field-level shape
    (field / old_value / new_value / changed_by_name) and the legacy excel
    shape (field_sales_prev/new, field_gp_prev/new, source). This flattens BOTH
    into one row per actual change.

    `viewer_id` (in-app Directors) scopes results to the branches they lead /
    are assigned to; admins, COO/MD/Chairman, superadmin and HR see everything.
    `meaningful_only` (default true) hides no-op rows (old≈new, e.g. excel
    re-uploads with 0→0).
    """
    q: Dict = {}
    if year is not None: q["year"] = int(year)
    if month is not None: q["month"] = int(month)
    if employee_name: q["employee_name"] = employee_name.upper()
    if source: q["source"] = source

    scope_branches = None
    if viewer_id:
        from helpers.org import get_branches_led_by
        viewer = await db.users.find_one(
            {"employee_id": viewer_id},
            {"_id": 0, "role": 1, "is_admin": 1, "branch_id": 1, "assigned_branches": 1},
        )
        role = (viewer or {}).get("role", "")
        sees_all = bool(viewer and (viewer.get("is_admin") or role in _AUDIT_SEE_ALL_ROLES))
        if not sees_all:
            led = await get_branches_led_by(viewer_id)
            own = []
            if viewer:
                if viewer.get("branch_id"): own.append(viewer["branch_id"])
                own += viewer.get("assigned_branches") or []
            scope_branches = sorted({b for b in (led + own) if b})
            if not scope_branches:
                return {"count": 0, "entries": [], "scope_branches": []}

    # Branch filter: explicit branch wins (but must respect scope), else scope.
    if branch:
        bu = branch.upper()
        if scope_branches is not None and bu not in [b.upper() for b in scope_branches]:
            return {"count": 0, "entries": [], "scope_branches": scope_branches}
        q["branch"] = bu
    elif scope_branches is not None:
        q["branch"] = {"$in": scope_branches}

    raw = []
    async for r in db.employee_target_audit.find(q, {"_id": 0}).sort("changed_at", -1).limit(2000):
        raw.append(r)

    def _iso(v):
        return v.isoformat() if hasattr(v, "isoformat") else v

    entries = []
    cap = max(1, min(int(limit), 1000))
    for r in raw:
        actor = r.get("changed_by_name") or r.get("changed_by") or r.get("source") or "—"
        base = {
            "employee_name": r.get("employee_name"), "branch": r.get("branch"),
            "year": r.get("year"), "month": r.get("month"),
            "changed_by": r.get("changed_by"), "changed_by_name": r.get("changed_by_name"),
            "changed_by_role": r.get("changed_by_role"), "changed_by_label": actor,
            "source": r.get("source") or r.get("changed_by"), "changed_at": _iso(r.get("changed_at")),
        }
        field_changes = []
        if "field" in r:
            fl = {"target_amount": "Sales Target", "gp_target_amount": "GP Target", "scheme_target_amount": "Scheme Target"}.get(r.get("field"), r.get("field"))
            field_changes.append((fl, r.get("old_value") or 0, r.get("new_value") or 0))
        else:
            if "field_sales_prev" in r or "field_sales_new" in r:
                field_changes.append(("Sales Target", r.get("field_sales_prev") or 0, r.get("field_sales_new") or 0))
            if "field_gp_prev" in r or "field_gp_new" in r:
                field_changes.append(("GP Target", r.get("field_gp_prev") or 0, r.get("field_gp_new") or 0))
        for (label, ov, nv) in field_changes:
            ov = ov or 0; nv = nv or 0
            if meaningful_only and abs(nv - ov) < 0.5:
                continue
            entries.append({**base, "field_label": label, "old_value": round(ov, 2),
                            "new_value": round(nv, 2), "delta": round(nv - ov, 2)})
            if len(entries) >= cap:
                break
        if len(entries) >= cap:
            break

    return {"count": len(entries), "entries": entries, "scope_branches": scope_branches}



@router.get("/targets/last-edited")
async def get_target_last_edited(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
):
    """Return the most recent GP-target audit entry per salesperson for a given month.

    Powers the inline "Updated by X · N ago" caption on each row of the
    Set Sales Targets screen.
    """
    pipeline = [
        {"$match": {"year": int(year), "month": int(month), "field": "gp_target_amount"}},
        {"$sort": {"changed_at": -1}},
        {"$group": {
            "_id": "$employee_name",
            "changed_by": {"$first": "$changed_by"},
            "changed_by_name": {"$first": "$changed_by_name"},
            "changed_by_role": {"$first": "$changed_by_role"},
            "changed_at": {"$first": "$changed_at"},
            "new_value": {"$first": "$new_value"},
        }},
    ]
    out: Dict[str, Dict] = {}
    async for r in db.employee_target_audit.aggregate(pipeline):
        key = " ".join(str(r["_id"] or "").split())   # pt.621 — single spaces, like the roster name
        if key in out and str(out[key].get("at") or "") >= str(r.get("changed_at") or ""):
            continue
        out[key] = {
            "by_id": r.get("changed_by"),
            "by_name": r.get("changed_by_name"),
            "by_role": r.get("changed_by_role"),
            "at": r.get("changed_at"),
            "value": r.get("new_value"),
        }
    return {"year": int(year), "month": int(month), "rows": out}


@router.get("/targets/coverage-summary")
async def get_target_coverage_summary(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    employee_id: Optional[str] = Query(None, description="Caller's employee_id for branch scoping"),
    months_back: int = Query(3, ge=1, le=6),
):
    """Powers the Set-Targets "no targets set yet" banner.

    Returns how many staff have a GP target for the selected month PLUS the
    same count for the previous `months_back` months (scoped to the viewer's
    branches). Lets a director who opens August (0 targets) immediately see
    "most recent: July (15)" instead of thinking targets vanished.
    """
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch

    allowed = None
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)  # None => all (HQ)
    allowed_norm = None if allowed is None else {normalize_branch(b) for b in allowed}

    # Build current + previous months_back periods (newest first).
    periods: List[tuple] = []
    y, m = int(year), int(month)
    for _ in range(months_back + 1):
        periods.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1

    def _count(rows) -> int:
        n = 0
        for r in rows:
            if float(r.get("gp_target_amount") or 0) <= 0:
                continue
            if allowed_norm is not None and normalize_branch(r.get("branch") or "") not in allowed_norm:
                continue
            n += 1
        return n

    months_out = []
    for (py, pm) in periods:
        rows = await db[EMP_TARGETS_COL].find(
            {"year": py, "month": pm},
            {"_id": 0, "gp_target_amount": 1, "branch": 1},
        ).to_list(None)
        months_out.append({"year": py, "month": pm, "count": _count(rows)})

    return {
        "period": {"year": int(year), "month": int(month)},
        "current_count": months_out[0]["count"],
        "months": months_out,
        "recent_with_targets": [p for p in months_out[1:] if p["count"] > 0],
        "scope": "global" if allowed_norm is None else "branch",
    }


# ============ Salesperson Sales/GP Target — Excel Template & Bulk Upload ============
# Allows web admins to download a populated Excel template (1 row per
# salesperson currently in `employee_sales_targets` for the selected
# year+month or, if none, every active gold-sales employee), edit the two
# target columns, and re-upload.  The same `/targets/employee/bulk` write-path
# is reused so RBAC scoping and audit logging are preserved.



@router.get("/targets/employee/template")
async def download_employee_target_template(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = None,
    copy_from_year: Optional[int] = Query(None, description="Pre-fill target columns with values from this year (paired with copy_from_month). Typically previous month."),
    copy_from_month: Optional[int] = Query(None, ge=1, le=12, description="Pre-fill target columns with values from this month."),
):
    """Download a pre-filled Excel template for salesperson Sales+GP targets.

    Rows are populated from the most recent saved targets for the selected
    (year, month). Empty rows are auto-included for any active salesperson not
    yet present.  Editing the 2 numeric columns and re-uploading via
    `/targets/employee/upload` will upsert all rows in one shot.

    When `copy_from_year` + `copy_from_month` are provided, the target_amount &
    gp_target_amount columns are seeded from those source rows instead of the
    destination (year, month). Useful for the "Copy last month's targets"
    pre-fill workflow — admin then only tweaks the rows that have changed.
    """
    # 1) Pull existing targets for the destination month FIRST — even when a
    # copy_from is provided, we still surface rows that already exist for the
    # destination so the admin doesn't accidentally overwrite work-in-progress
    # by re-uploading the seeded template.
    q: Dict = {"year": int(year), "month": int(month)}
    if branch:
        q["branch"] = branch.upper()
    existing: Dict[str, dict] = {}
    async for r in db.employee_sales_targets.find(q, {"_id": 0}):
        emp_key = (r.get("employee_name") or "").upper().strip()
        if emp_key:
            existing[emp_key] = r

    # 1b) If copy_from is specified, layer source-month targets BEHIND the
    # destination rows. We only seed amounts for employees who don't already
    # have an explicit destination row — admin's in-progress edits win.
    copy_summary = {"source_year": None, "source_month": None, "rows_seeded": 0}
    if copy_from_year is not None and copy_from_month is not None:
        copy_summary["source_year"] = int(copy_from_year)
        copy_summary["source_month"] = int(copy_from_month)
        src_q: Dict = {"year": int(copy_from_year), "month": int(copy_from_month)}
        if branch:
            src_q["branch"] = branch.upper()
        async for sr in db.employee_sales_targets.find(src_q, {"_id": 0}):
            emp_key = (sr.get("employee_name") or "").upper().strip()
            if not emp_key:
                continue
            if emp_key in existing:
                # Destination row already exists — only fill blanks (target=0).
                # This preserves an admin's prior decision to set a 0 target.
                dest = existing[emp_key]
                seeded = False
                if not float(dest.get("target_amount") or 0):
                    dest["target_amount"] = float(sr.get("target_amount") or 0)
                    seeded = bool(dest["target_amount"])
                if not float(dest.get("gp_target_amount") or 0):
                    dest["gp_target_amount"] = float(sr.get("gp_target_amount") or 0)
                    seeded = seeded or bool(dest["gp_target_amount"])
                if seeded:
                    copy_summary["rows_seeded"] += 1
            else:
                # New row — seed amounts + branch from the source row.
                existing[emp_key] = {
                    "employee_name": sr.get("employee_name", emp_key),
                    "branch": sr.get("branch", ""),
                    "target_amount": float(sr.get("target_amount") or 0),
                    "gp_target_amount": float(sr.get("gp_target_amount") or 0),
                }
                if existing[emp_key]["target_amount"] or existing[emp_key]["gp_target_amount"]:
                    copy_summary["rows_seeded"] += 1

    # 2) Resigned roster — never seed targets for staff who have left.
    from helpers.branch_scope import normalize_branch as _nb
    resigned_names = set()
    async for u in db.users.find({"is_active": False}, {"_id": 0, "name": 1}):
        rn = (u.get("name") or "").upper().strip()
        if rn:
            resigned_names.add(rn)

    # 2a) Add any salesperson seen in `sales_invoices` recently but missing here
    #     (skip anyone who has since resigned).
    fallback_pipeline = [
        {"$match": {"sales_person": {"$nin": [None, ""]}}},
        {"$group": {
            "_id": {"name": {"$toUpper": "$sales_person"}, "branch": {"$toUpper": "$branch"}},
        }},
    ]
    if branch:
        fallback_pipeline[0]["$match"]["branch"] = branch.upper()
    async for r in db.sales_invoices.aggregate(fallback_pipeline):
        nm = (r["_id"].get("name") or "").strip()
        br = (r["_id"].get("branch") or "").strip()
        if nm and nm not in existing and nm not in resigned_names:
            existing[nm] = {"employee_name": nm, "branch": br, "target_amount": 0, "gp_target_amount": 0}

    # 2b) Include EVERY active STORE employee (all designations, incl. managers)
    #     from the user roster — even those with no sales yet — so the admin can
    #     set a target for the whole team. Head-office (HO) staff are excluded;
    #     resigned staff are already filtered out by the is_active check.
    target_branch_canon = _nb(branch) if branch else None
    async for u in db.users.find(
        {"is_active": {"$ne": False}},
        {"_id": 0, "name": 1, "branch_id": 1, "branch": 1},
    ):
        nm = (u.get("name") or "").upper().strip()
        if not nm:
            continue
        ub = _nb(u.get("branch_id") or u.get("branch") or "")
        if not ub or ub == "HO":
            continue  # office / unassigned — not a store employee
        if target_branch_canon and ub != target_branch_canon:
            continue
        if nm not in existing:
            existing[nm] = {"employee_name": nm, "branch": ub, "target_amount": 0, "gp_target_amount": 0}

    # 2c) v213.168 — relabel every row's branch to the CURRENT Employee-Management
    #     branch (single source of truth) so transfers (e.g. HAMDAN→BARSHA) show up
    #     in the template and stale target-row / invoice branches don't leak in.
    from helpers.branch_attribution import build_branch_override_map
    _home_override = await build_branch_override_map(db)
    for _ek in list(existing.keys()):
        _home = _home_override.get(_ek)
        if _home:
            existing[_ek]["branch"] = _home
        if target_branch_canon and _nb(existing[_ek].get("branch") or "") != target_branch_canon:
            existing.pop(_ek, None)

    # 3) Build workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Salesperson Targets"

    # pt.406 — `employee_id` rides along so the upload links each row by code even when the HR spelling differs
    # from the POS spelling on bills ("VASIL K" vs "VASIL").
    from helpers.salesperson_match import resolve_salesperson_codes as _rsc
    _codes = await _rsc(db, list(existing.keys()))
    headers = ["employee_id", "employee_name", "branch", "year", "month", "target_amount", "gp_target_amount"]
    ws.append(headers)
    # Header style
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="C04365")
    for c in ws[1]:
        c.font = hf
        c.fill = hfill
        c.alignment = Alignment(horizontal="center", vertical="center")

    for emp_key, r in sorted(existing.items()):
        ws.append([
            str(r.get("employee_id") or (_codes.get(emp_key) or {}).get("code") or ""),
            r.get("employee_name", emp_key),
            r.get("branch", ""),
            int(year),
            int(month),
            float(r.get("target_amount") or 0),
            float(r.get("gp_target_amount") or 0),
        ])

    # Freeze header, set column widths
    ws.freeze_panes = "A2"
    widths = {"A": 12, "B": 32, "C": 14, "D": 8, "E": 8, "F": 18, "G": 18}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    # Instructions sheet
    ins = wb.create_sheet("README")
    notes = [
        ["How to use this template"],
        [""],
        ["1. Edit the two right-most columns:"],
        ["   • target_amount  — monthly Sales target (AED)"],
        ["   • gp_target_amount — monthly GP target (AED)"],
        [""],
        ["2. Do NOT rename column headers (row 1)."],
        ["3. employee_name + branch + year + month form the unique key — re-uploading overwrites existing rows."],
        ["   employee_id links the row to the employee even when bills spell the name differently (e.g. 'VASIL K' vs 'VASIL') — leave it as is."],
        ["4. Leaving a row's amount as 0 will store 0 (i.e., 'no target')."],
        ["5. After editing, save as .xlsx and re-upload via 'Upload Salesperson Targets'."],
    ]
    if copy_summary["source_year"] is not None:
        notes.extend([
            [""],
            [f"NOTE: target columns were pre-seeded from {copy_summary['source_month']:02d}-{copy_summary['source_year']} "
             f"({copy_summary['rows_seeded']} rows). Review and adjust before re-uploading — re-uploading "
             f"this file as-is will copy last month's numbers into {month:02d}-{year}."],
        ])
    for r in notes:
        ins.append(r)
    ins.column_dimensions["A"].width = 110

    try:
        from helpers.excel_branding import brand_workbook
        subtitle = f"{month:02d}-{year}  ·  Branch: {branch or 'ALL'}"
        if copy_summary["source_year"] is not None:
            subtitle += f"  ·  Seeded from {copy_summary['source_month']:02d}-{copy_summary['source_year']}"
        brand_workbook(wb, title="Salesperson Targets Template",
                       subtitle=subtitle,
                       span_cols=7)
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    bname = (branch or "all-branches").upper().replace(" ", "-")
    suffix = ""
    if copy_summary["source_year"] is not None:
        suffix = f"_seeded-{copy_summary['source_month']:02d}-{copy_summary['source_year']}"
    filename = f"salesperson-targets-template_{month:02d}-{year}{suffix}_{bname}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Rows-Seeded": str(copy_summary["rows_seeded"]),
        },
    )


@router.post("/targets/employee/upload")
async def upload_employee_targets_excel(
    request: Request,
    file: UploadFile = File(...),
    overwrite: bool = Form(True),
    uploaded_by: Optional[str] = Form(None),   # pt.484 — month rule applies when the uploader is known
    preview: bool = Query(False),   # pt.540 — dry run on a throw-away copy: each store's old vs new, nothing saved
):
    """Bulk-upsert salesperson Sales+GP targets from an Excel file.

    Expected columns (case-insensitive, order-independent):
      employee_name, branch, year, month, target_amount, gp_target_amount
    """
    _up_role = await _actor_role(uploaded_by)
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not open Excel: {e}")

    raw_headers = []
    header_row_idx = 1
    for r_idx in range(1, min(15, ws.max_row + 1)):
        row_vals = [str(c.value or "").strip().lower() for c in ws[r_idx]]
        if "employee_name" in row_vals and "branch" in row_vals:
            raw_headers = row_vals
            header_row_idx = r_idx
            break
    if not raw_headers:
        raw_headers = [str(c.value or "").strip().lower() for c in ws[1]]
    required = {"employee_name", "branch", "year", "month", "target_amount", "gp_target_amount"}
    missing = required - set(raw_headers)
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing required columns: {sorted(missing)}")
    col_idx = {h: i for i, h in enumerate(raw_headers)}

    from helpers.target_upload_log import MemColl

    async def _apply(colls: dict):
        coll = colls["employee_sales_targets"]
        pairs: set = set()
        updated = 0
        inserted = 0
        audit_inserts: List[Dict] = []
        errors: List[str] = []

        # v213.152 — bind each row to a stable employee_id (like the manual grid) so
        # an uploaded sheet can't create misspelled-name / wrong-branch duplicates.
        from helpers.salesperson_match import resolve_salesperson_codes
        all_rows = list(ws.iter_rows(min_row=header_row_idx + 1, values_only=True))
        _names = []
        _named_rows: List[tuple] = []
        for _i, _r in enumerate(all_rows, start=header_row_idx + 1):
            try:
                _nm = str(_r[col_idx["employee_name"]] or "").strip().upper()
                _names.append(_nm)
                if _nm:
                    _named_rows.append((_nm, _i))
            except Exception:
                pass
        _id_map = await resolve_salesperson_codes(db, _names)
        # pt.406 — optional `employee_id` column (written by the template) is authoritative: the code links the row even
        # when HR's spelling differs from the bills, and it rescues names the matcher cannot resolve on its own.
        _eid_col = col_idx.get("employee_id")
        if _eid_col is not None:
            _valid_ids = {u["employee_id"] async for u in db.users.find({"employee_id": {"$ne": None}}, {"_id": 0, "employee_id": 1})}
            for _r in all_rows:
                try:
                    _nm = str(_r[col_idx["employee_name"]] or "").strip().upper()
                    _eid = str(_r[_eid_col] or "").strip()
                    if _eid.endswith(".0"):
                        _eid = _eid[:-2]
                    if _eid.isdigit() and len(_eid) < 3:
                        _eid = _eid.zfill(3)
                except Exception:
                    continue
                if _nm and _eid in _valid_ids:
                    _id_map[_nm] = {**(_id_map.get(_nm) or {}), "code": _eid, "rule": "sheet_employee_id"}
        from helpers.target_name_check import check_target_names
        _name_check = await check_target_names(db, _named_rows, _id_map)

        for row_idx, row in enumerate(all_rows, start=header_row_idx + 1):
            try:
                name = str(row[col_idx["employee_name"]] or "").strip().upper()
                br = str(row[col_idx["branch"]] or "").strip().upper()
                yy = int(row[col_idx["year"]] or 0)
                mo = int(row[col_idx["month"]] or 0)
                sales_t = float(row[col_idx["target_amount"]] or 0)
                gp_t = float(row[col_idx["gp_target_amount"]] or 0)
            except Exception as e:
                errors.append(f"Row {row_idx}: parse error — {e}")
                continue

            if not name or not br or yy < 2000 or mo < 1 or mo > 12:
                errors.append(f"Row {row_idx}: missing employee_name/branch/year/month")
                continue
            _mblock = month_edit_block(_up_role, uploaded_by or "", yy, mo) if _up_role else None   # pt.484
            if _mblock:
                errors.append(f"Row {row_idx}: {name} — {_month_label(yy, mo)}: {_mblock}")
                continue

            key = {"employee_name": name, "branch": br, "year": yy, "month": mo}
            prev = await coll.find_one(key, {"_id": 0}) or {}
            prev_sales = float(prev.get("target_amount") or 0)
            prev_gp = float(prev.get("gp_target_amount") or 0)

            if not overwrite and prev:
                continue

            resolved_id = (_id_map.get(name) or {}).get("code")
            set_fields = {
                **key,
                "target_amount": sales_t,
                "gp_target_amount": gp_t,
                "updated_at": datetime.now(timezone.utc),
            }
            if resolved_id:
                set_fields["employee_id"] = resolved_id
            pairs.add((yy, mo))
            await coll.update_one(
                key,
                {"$set": set_fields, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
                upsert=True,
            )
            # v213.147/152 — single-target-per-month invariant. Drop stale rows for
            # the same person (by employee_id when known, else name) at any other
            # branch / name spelling so a branch change can't leave a duplicate.
            await coll.delete_many(
                {
                    "employee_id": resolved_id, "year": yy, "month": mo,
                    "$or": [{"branch": {"$ne": br}}, {"employee_name": {"$ne": name}}],
                } if resolved_id else {
                    "employee_name": name, "year": yy, "month": mo, "branch": {"$ne": br},
                }
            )
            if prev:
                updated += 1
            else:
                inserted += 1

            if prev_sales != sales_t or prev_gp != gp_t:
                audit_inserts.append({
                    "audit_id": str(uuid.uuid4()),
                    "employee_name": name,
                    "branch": br,
                    "year": yy,
                    "month": mo,
                    "field_sales_prev": prev_sales,
                    "field_sales_new": sales_t,
                    "field_gp_prev": prev_gp,
                    "field_gp_new": gp_t,
                    "changed_at": datetime.now(timezone.utc),
                    "changed_by": "excel-upload",
                    "source": "excel-upload",
                })

        if audit_inserts and not isinstance(coll, MemColl):  # pt.540 — only the live write keeps an audit trail
            await db.employee_target_audit.insert_many(audit_inserts)

        return {
            "success": True,
            "rows_processed": updated + inserted,
            "inserted": inserted,
            "updated": updated,
            "audit_entries": len(audit_inserts),
            "errors": errors,
            "warnings": _name_check["warnings"],
            "name_check": {k: _name_check[k] for k in ("mapped", "pos_mismatch", "unmatched")},
        }, {"pairs": sorted(pairs)}

    from helpers.target_upload_log import run_upload
    from helpers.session_auth import current_actor
    return await run_upload("staff", _apply, preview=preview, actor=current_actor(request), file_name=file.filename or "")


# ============ UNASSIGNED SALESPEOPLE (no director_id) ============
# Helps directors / superadmins quickly identify salespeople who haven't been
# linked to a primary director and one-click-claim them. Without this mapping,
# multiple directors sharing a branch see each other's salespeople.



@router.get("/targets/unassigned-salespeople")
async def get_unassigned_salespeople(
    employee_id: Optional[str] = Query(None, description="Caller's employee_id for branch scoping"),
):
    """Salespeople (those who appear in sales_invoices) with no director_id set.

    For directors/managers, scoped to their assigned branches. For
    superadmin / coo / md / chairman, returns all unassigned salespeople
    across the company.

    Returns: {count, can_assign, director_employee_id, salespeople:[{name, branch}]}.
    """
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch

    # 1. Names that actually appear in sales_invoices
    sp_names_raw = await db[SALES_COL].distinct("sales_person")
    sp_names = {str(sp).upper().strip() for sp in sp_names_raw if sp and str(sp).strip()}

    # 2. Lookup users matching those names with NO director_id
    user_query: Dict = {
        "name": {"$in": list(sp_names)},
        "is_active": {"$ne": False},
        "$or": [
            {"director_id": {"$exists": False}},
            {"director_id": None},
            {"director_id": ""},
        ],
    }
    unassigned = []
    async for u in db.users.find(
        user_query,
        {"_id": 0, "name": 1, "branch": 1, "branch_id": 1, "assigned_branches": 1,
         "employee_id": 1, "designation": 1, "department": 1, "section": 1, "role": 1,
         "is_active": 1, "always_include_in_targets": 1, "exclude_from_targets": 1},
    ):
        unassigned.append(u)

    # 2b. Branches that already have a Director assigned in Branch Management.
    # A salesperson whose branch has a configured director is considered owned
    # by that branch director — the Branch Management "approver" IS the line of
    # ownership — so they must NOT appear as "unassigned" even if the per-user
    # director_id cascade (routes/branches.py, v213.68) has not yet run for
    # them (e.g. directors were set before the cascade existed). This keeps the
    # unassigned banner in sync with what the admin sets on Branch Management.
    branches_with_director: set = set()
    async for b in db.masters.find(
        {"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}
    ):
        meta = b.get("metadata") or {}
        if str(meta.get("director_id") or "").strip():
            canon = normalize_branch(b.get("value") or meta.get("branch_id") or "")
            if canon:
                branches_with_director.add(canon)

    def branch_has_director(u: Dict) -> bool:
        u_branches = u.get("assigned_branches") or [u.get("branch") or u.get("branch_id") or ""]
        u_norm = {normalize_branch(b) for b in u_branches if b}
        return bool(u_norm & branches_with_director)

    # 3. Branch-scope for non-admin callers
    allowed: Optional[List[str]] = None
    actor_role = ""
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        actor = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
        actor_role = (actor or {}).get("role", "").lower()

    def in_scope(u: Dict) -> bool:
        if allowed is None:
            return True  # global view
        u_branches = u.get("assigned_branches") or [u.get("branch") or u.get("branch_id") or ""]
        u_norm = {normalize_branch(b) for b in u_branches if b}
        return bool(u_norm & set(allowed))

    rows = [
        {
            "name": u.get("name"),
            "branch": (u.get("branch") or u.get("branch_id") or
                       (u.get("assigned_branches") or [""])[0] or ""),
            "designation": u.get("designation") or "",
            "employee_id": u.get("employee_id") or "",
        }
        for u in unassigned if in_scope(u) and _is_sales_target_eligible(u) and not branch_has_director(u)
    ]
    rows.sort(key=lambda r: (r.get("branch") or "", r.get("name") or ""))

    # Only directors can self-assign; admins manage via Employee Management.
    can_assign = actor_role == "director"

    return {
        "count": len(rows),
        "can_assign": can_assign,
        "director_employee_id": employee_id if can_assign else None,
        "scope": "global" if allowed is None else "branch",
        "salespeople": rows,
    }


@router.post("/targets/assign-director")
async def assign_director_to_salespeople(
    data: Dict,
    assigned_by: str = Query(..., description="Caller's employee_id (must be director/admin role)"),
):
    """Set director_id on one or more user documents.

    Body: {employee_ids: ["045", "159"], director_employee_id: "043"}
       or (legacy): {employee_names: ["NAME1"], director_employee_id: "043"}

    Authorization: only director (claiming for self), coo, md, chairman, or
    superadmin may write director_id. A director may only assign to themselves.
    """
    actor = await db.users.find_one({"employee_id": assigned_by}, {"_id": 0, "role": 1, "name": 1})
    if not actor:
        raise HTTPException(status_code=404, detail=f"Caller {assigned_by} not found")
    actor_role = (actor.get("role") or "").lower()
    # HR added (per user, 2026-08) so they can close Reporting-Hierarchy gaps
    # from the Unassigned Staff alert. HR may assign to ANY director (they don't
    # hit the director-self restriction below).
    allowed_roles = {"director", "coo", "md", "chairman", "superadmin", "hr"}
    if actor_role not in allowed_roles:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{actor_role}' not permitted to assign directors. Required: {sorted(allowed_roles)}"
        )

    target_director = (data.get("director_employee_id") or "").strip()
    employee_ids: List[str] = [str(eid).strip() for eid in (data.get("employee_ids") or []) if str(eid).strip()]
    names: List[str] = [str(n).upper().strip() for n in (data.get("employee_names") or []) if str(n).strip()]
    if not target_director or (not employee_ids and not names):
        raise HTTPException(status_code=400, detail="employee_ids (or employee_names) and director_employee_id are required")

    # Director can only claim to themselves
    if actor_role == "director" and target_director != assigned_by:
        raise HTTPException(
            status_code=403,
            detail="Directors may only assign salespeople to themselves."
        )

    # Confirm the target director exists & is actually a director
    director_doc = await db.users.find_one(
        {"employee_id": target_director},
        {"_id": 0, "role": 1, "name": 1}
    )
    if not director_doc:
        raise HTTPException(status_code=404, detail=f"Target director {target_director} not found")
    if (director_doc.get("role") or "").lower() != "director":
        raise HTTPException(
            status_code=400,
            detail=f"Target user {target_director} is role '{director_doc.get('role')}', not director"
        )

    # Prefer employee_id (unique) over name (potential duplicates)
    match_filter: Dict
    if employee_ids:
        match_filter = {"employee_id": {"$in": employee_ids}}
    else:
        match_filter = {"name": {"$in": names}}

    res = await db.users.update_many(
        match_filter,
        {"$set": {"director_id": target_director, "director_updated_at": datetime.now(timezone.utc).isoformat()}},
    )

    return {
        "success": True,
        "matched": res.matched_count,
        "modified": res.modified_count,
        "director_employee_id": target_director,
        "director_name": director_doc.get("name"),
    }


async def _resolve_team_target(caller: dict, employee_id: str, of: Optional[str]):
    """(target_id, target_name) — HQ auth gate for viewing another director via `of`."""
    target_id = employee_id
    target_name = caller.get("name")
    if of and of != employee_id:
        if (caller.get("role") or "").lower() not in {"superadmin", "coo", "md", "chairman", "hr"}:
            raise HTTPException(403, "Only HQ roles can view another director's team.")
        tgt = await db.users.find_one({"employee_id": of}, {"_id": 0, "name": 1})
        if not tgt:
            raise HTTPException(404, f"Director {of} not found")
        target_id = of
        target_name = tgt.get("name")
    return target_id, target_name


async def _build_team_members(target_id: str, yr: int, mo: int):
    """Active directees of `target_id` + a current-month snapshot (net sales, GP,
    GP-target, achievement = GP/GP-target) — identical maths to Performance Review."""
    members = []
    async for u in db.users.find(
        {"director_id": target_id, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "role": 1, "department": 1, "section": 1,
         "branch_id": 1, "branch": 1, "is_active": 1, "always_include_in_targets": 1, "exclude_from_targets": 1},
    ):
        members.append({
            "employee_id": u.get("employee_id") or "",
            "name": u.get("name") or "",
            "designation": u.get("designation") or "",
            "role": u.get("role") or "",
            "branch": u.get("branch_id") or u.get("branch") or "",
            "sales_eligible": _is_sales_target_eligible(u),
            "net_sales": 0.0, "gp": 0.0, "gp_target": 0.0,
            "sales_target": 0.0, "achievement_pct": None, "has_target": False,
        })
    members.sort(key=lambda m: (m.get("branch") or "", m.get("name") or ""))
    try:
        sp_map, _blocked = await aggregate_salespeople_performance(yr, mo, employee_id=target_id)
        from helpers.salesperson_match import build_target_maps
        _rows = await db[EMP_TARGETS_COL].find({"year": yr, "month": mo}, {"_id": 0}).to_list(None)
        _sales_t, _gp_t, _best = await build_target_maps(db, _rows)
        for m in members:
            key = (m["name"] or "").upper()
            sp = sp_map.get(key) or {}
            gp = round(float(sp.get("total_profit", 0) or 0), 2)
            gp_target = round(float(_gp_t.get(key, 0) or 0), 2)
            m["net_sales"] = round(float(sp.get("total_net", 0) or 0), 2)
            m["gp"] = gp
            m["gp_target"] = gp_target
            m["sales_target"] = round(float(_sales_t.get(key, 0) or 0), 2)
            m["achievement_pct"] = round(gp / gp_target * 100, 1) if gp_target > 0 else None
            m["has_target"] = gp_target > 0 or m["sales_target"] > 0
    except Exception as e:
        logger.warning("my-team snapshot failed: %s", e)
    return members


@router.get("/targets/my-team")
async def get_my_team(
    employee_id: str = Query(..., description="Caller's employee_id (the director)"),
    of: Optional[str] = Query(None, description="HQ only: view another director's team"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
):
    """The ACTIVE staff a director owns (users.director_id == the director), each
    with a current-month snapshot (net sales + GP vs GP-target + achievement %,
    identical to Performance Review) so directors see who's behind at a glance.
    Powers the 'My Team' card. HQ roles may pass `of` to inspect any director."""
    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    target_id, target_name = await _resolve_team_target(caller, employee_id, of)
    from helpers.uae_date import uae_now
    now = uae_now()
    yr = year or now.year
    mo = month or now.month
    members = await _build_team_members(target_id, yr, mo)
    return {
        "director_employee_id": target_id,
        "director_name": target_name,
        "count": len(members),
        "period": {"year": yr, "month": mo},
        "members": members,
    }


# ═══════════════ Target Reminder — gaps, reasons & resigned-in-roster ═══════════════
REMINDER_REASON_LABELS = {
    "needs_target": "Needs target",
    "on_annual_leave": "On annual leave",
    "sick_leave": "Sick / medical leave",          # pt.623
    "new_joiner": "New joiner",
    "transferred": "Transferred to another store",  # pt.623
    "not_sales": "Not in a sales role",             # pt.623
    "resigned": "Resigned",
    "other": "Other",
}
REMINDER_REASONS = set(REMINDER_REASON_LABELS)


async def _compute_target_reminder(target_id: str, target_name: str, yr: int, mo: int) -> Dict:
    """Untargeted (sales-eligible) directees of `target_id` for the period, each
    enriched with a reason (manual tag, else 'needs_target'), plus the resigned
    accounts still assigned to this director so HR can be flagged to remove them."""
    members = await _build_team_members(target_id, yr, mo)
    reasons_by_id: Dict[str, dict] = {}
    reasons_by_name: Dict[str, dict] = {}
    async for r in db.staff_target_reasons.find({"year": yr, "month": mo}, {"_id": 0}):
        if r.get("employee_id"):
            reasons_by_id[r["employee_id"]] = r
        if r.get("sales_person_name"):
            reasons_by_name[(r["sales_person_name"] or "").upper()] = r

    needs: List[dict] = []
    with_target = 0
    for m in members:
        if not m.get("sales_eligible"):
            continue
        if m.get("has_target"):
            with_target += 1
            continue
        rz = reasons_by_id.get(m["employee_id"]) or reasons_by_name.get((m["name"] or "").upper()) or {}
        reason = rz.get("reason") or "needs_target"
        needs.append({
            "employee_id": m["employee_id"],
            "name": m["name"],
            "branch": m["branch"],
            "designation": m.get("designation") or "",
            "net_sales": m.get("net_sales") or 0,
            "gp": m.get("gp") or 0,
            "reason": reason,
            "reason_label": REMINDER_REASON_LABELS.get(reason, reason),
            "reason_note": rz.get("note") or "",
            "tagged_by_name": rz.get("tagged_by_name") or "",
            "tagged_at": rz.get("updated_at") or "",
        })

    # Resigned accounts still assigned to this director → flag HR to remove.
    resigned: List[dict] = []
    async for u in db.users.find(
        {"director_id": target_id, "is_active": False},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "branch": 1},
    ):
        trow = await db[EMP_TARGETS_COL].find_one(
            {"$or": [{"employee_id": u.get("employee_id")},
                     {"employee_name": (u.get("name") or "").upper()}],
             "year": yr, "month": mo},
            {"_id": 0, "gp_target_amount": 1})
        resigned.append({
            "employee_id": u.get("employee_id") or "",
            "name": u.get("name") or "",
            "branch": u.get("branch_id") or u.get("branch") or "",
            "designation": u.get("designation") or "",
            "still_has_target": bool(trow),
        })

    summary = {k: 0 for k in REMINDER_REASONS}
    for n in needs:
        summary[n["reason"]] = summary.get(n["reason"], 0) + 1
    summary["resigned_accounts"] = len(resigned)

    return {
        "period": {"year": yr, "month": mo},
        "director_employee_id": target_id,
        "director_name": target_name,
        "total_active": len(members),
        "with_target": with_target,
        "without_target": len(needs),
        "needs": needs,
        "resigned": resigned,
        "summary": summary,
    }


@router.get("/targets/reminder")
async def get_target_reminder(
    employee_id: str = Query(..., description="Caller's employee_id (director/HQ)"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
    of: Optional[str] = Query(None, description="HQ only: another director's team"),
):
    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    target_id, target_name = await _resolve_team_target(caller, employee_id, of)
    from helpers.uae_date import uae_now
    now = uae_now()
    yr = year or now.year
    mo = month or now.month
    return await _compute_target_reminder(target_id, target_name, yr, mo)


@router.post("/targets/reminder/tag-reason")
async def tag_target_reason(data: Dict, request: Request = None, tagged_by: str = Query("system")):
    """Tag WHY a staffer has no target this month (on leave / new joiner /
    resigned / other). 'needs_target' clears the tag. Stored per (staff, period)."""
    if request is not None:   # pt.623 — the signed-in person gives the reason (not whoever the query names); management only
        from helpers.session_auth import MANAGEMENT_MIN_RANK, actor_rank, current_actor
        me = current_actor(request)
        if actor_rank(me) < MANAGEMENT_MIN_RANK:
            raise HTTPException(403, "Only a Store Director, HR or management can give a reason")
        tagged_by = str(me.get("employee_id"))
    emp_id = str(data.get("employee_id") or "").strip()
    name = str(data.get("sales_person_name") or data.get("name") or "").strip().upper()
    reason = str(data.get("reason") or "").strip().lower()
    note = str(data.get("note") or "").strip()
    if reason not in REMINDER_REASONS:
        raise HTTPException(400, f"reason must be one of {sorted(REMINDER_REASONS)}")
    if not emp_id and not name:
        raise HTTPException(400, "employee_id or sales_person_name is required")
    try:
        yr = int(data.get("year")); mo = int(data.get("month"))
    except Exception:
        raise HTTPException(400, "year and month are required")
    key = ({"employee_id": emp_id, "year": yr, "month": mo}
           if emp_id else {"sales_person_name": name, "year": yr, "month": mo})
    actor = await db.users.find_one({"employee_id": tagged_by}, {"_id": 0, "name": 1})
    if reason == "needs_target":   # pt.623 — the reason is taken back: the row stays (who / when), it just no longer counts
        await db.staff_target_reasons.update_one(key, {"$set": {"reason": "needs_target", "note": "", "tagged_by": tagged_by,
                                                                "tagged_by_name": (actor or {}).get("name", ""), "updated_at": datetime.now(timezone.utc).isoformat()}})
        return {"success": True, "cleared": True}
    doc = {**key, "employee_id": emp_id, "sales_person_name": name, "reason": reason, "note": note,
           "tagged_by": tagged_by, "tagged_by_name": (actor or {}).get("name", ""),
           "updated_at": datetime.now(timezone.utc).isoformat()}
    await db.staff_target_reasons.update_one(key, {"$set": doc}, upsert=True)
    return {"success": True, "reason": reason, "reason_label": REMINDER_REASON_LABELS[reason]}


@router.get("/targets/resigned-in-roster")
async def resigned_in_roster(
    employee_id: str = Query(..., description="Caller (HQ/HR only)"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
):
    """HR/HQ view: resigned (inactive) staff still sitting in the sales roster
    (assigned to a director and/or still holding a target this month) so HR can
    action removal."""
    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    if (caller.get("role") or "").lower() not in {"superadmin", "coo", "md", "chairman", "hr", "hod"}:
        raise HTTPException(403, "HR / HQ roles only.")
    from helpers.uae_date import uae_now
    now = uae_now()
    yr = year or now.year
    mo = month or now.month
    dir_names: Dict[str, str] = {}
    async for d in db.users.find({"role": "director"}, {"_id": 0, "employee_id": 1, "name": 1}):
        dir_names[d.get("employee_id")] = d.get("name") or ""
    items: List[dict] = []
    async for u in db.users.find(
        {"is_active": False},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "branch": 1, "director_id": 1},
    ):
        assigned = bool(u.get("director_id"))
        trow = await db[EMP_TARGETS_COL].find_one(
            {"$or": [{"employee_id": u.get("employee_id")},
                     {"employee_name": (u.get("name") or "").upper()}],
             "year": yr, "month": mo},
            {"_id": 0})
        if not assigned and not trow:
            continue
        items.append({
            "employee_id": u.get("employee_id") or "",
            "name": u.get("name") or "",
            "branch": u.get("branch_id") or u.get("branch") or "",
            "designation": u.get("designation") or "",
            "director_id": u.get("director_id") or "",
            "director_name": dir_names.get(u.get("director_id"), ""),
            "still_assigned": assigned,
            "has_target": bool(trow),
        })
    items.sort(key=lambda x: (x["branch"], x["name"]))
    return {"count": len(items), "period": {"year": yr, "month": mo}, "items": items}


@router.post("/targets/reminder/email")
async def email_target_reminder(
    employee_id: str = Query(..., description="Caller/director"),
    of: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
    payload: Optional[Dict] = Body(default=None),
):
    """Email the current target-gap reminder to the director (or a typed
    recipient). Real sends are suppressed on the preview pod."""
    caller = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "name": 1, "email": 1, "work_email": 1, "personal_email": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    target_id, target_name = await _resolve_team_target(caller, employee_id, of)
    from helpers.uae_date import uae_now
    now = uae_now()
    yr = year or now.year
    mo = month or now.month
    rem = await _compute_target_reminder(target_id, target_name, yr, mo)

    recipient = ((payload or {}).get("recipient") or "").strip() or \
        caller.get("work_email") or caller.get("email") or caller.get("personal_email") or ""
    import re as _re
    if not recipient or not _re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", recipient):
        raise HTTPException(400, "No valid recipient email available. Provide 'recipient'.")

    months = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
    period_label = f"{months[mo - 1]} {yr}"
    rows = "".join(
        f'<tr><td style="padding:6px 10px;border-bottom:1px solid #eee">{n["name"]}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #eee">{n["branch"]}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #eee">{n["reason_label"]}</td></tr>'
        for n in rem["needs"]
    ) or '<tr><td colspan="3" style="padding:10px;color:#15803D">All staff have a target set. 🎉</td></tr>'
    resigned_html = ""
    if rem["resigned"]:
        rlist = ", ".join(r["name"] for r in rem["resigned"])
        resigned_html = (f'<p style="font-size:13px;color:#B91C1C;margin-top:14px"><strong>Resigned staff still in your roster '
                         f'({len(rem["resigned"])}):</strong> {rlist}. Please ask HR to remove them.</p>')
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:640px;margin:0 auto">
      <div style="background:#C04365;color:#fff;padding:18px 22px;border-radius:10px 10px 0 0">
        <h2 style="margin:0;font-size:18px">Nishka One — Target Reminder</h2>
        <p style="margin:4px 0 0;opacity:.9;font-size:13px">{target_name or target_id} · {period_label}</p>
      </div>
      <div style="background:#fff;padding:22px;border:1px solid #eee;border-top:none;border-radius:0 0 10px 10px">
        <p style="font-size:14px;color:#111"><strong>{rem['without_target']}</strong> of your sales-eligible staff still have no GP target for <strong>{period_label}</strong>.</p>
        <table style="border-collapse:collapse;width:100%;font-size:13px;margin-top:10px">
          <tr style="background:#f8fafc"><th style="text-align:left;padding:6px 10px">Name</th><th style="text-align:left;padding:6px 10px">Branch</th><th style="text-align:left;padding:6px 10px">Reason</th></tr>
          {rows}
        </table>
        {resigned_html}
        <p style="font-size:12px;color:#888;margin-top:18px">Sent from Nishka One · Target Reminder.</p>
      </div>
    </div>"""
    from routes.email_service import send_email
    result = await send_email(
        to_emails=[recipient], subject=f"Target Reminder — {target_name or target_id} — {period_label}",
        html_body=html)
    if result.get("suppressed"):
        return {"success": False, "suppressed": True,
                "message": "Preview mode suppresses real email sends. This will deliver on the live app.",
                "recipient": recipient, "without_target": rem["without_target"]}
    if not result.get("success"):
        raise HTTPException(400, result.get("error") or "Failed to send email.")
    return {"success": True, "message": f"Target reminder emailed to {recipient}.",
            "recipient": recipient, "without_target": rem["without_target"]}


@router.post("/targets/copy-previous")
async def copy_previous_month_targets(
    employee_id: str = Query(..., description="Caller's employee_id (the setter)"),
    year: int = Query(..., description="Destination year"),
    month: int = Query(..., ge=1, le=12, description="Destination month"),
    growth_pct: float = Query(0.0, ge=-50, le=500),
    overwrite: bool = Query(False, description="Overwrite staff who already have a target"),
):
    """One-tap: copy the PREVIOUS month's Sales + GP targets into the selected
    month (optionally grown by growth_pct%). Non-destructive by default (skips
    staff who already have a target). Reuses the audited bulk-write path, so the
    director branch-lock and audit trail apply."""
    py, pm = (year, month - 1) if month > 1 else (year - 1, 12)
    await _assert_month_open(employee_id, year, month)   # pt.484

    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)  # None => all (HQ)
    allowed_norm = None if allowed is None else {normalize_branch(b) for b in allowed}

    prev_rows = await db[EMP_TARGETS_COL].find({"year": py, "month": pm}, {"_id": 0}).to_list(None)
    dest_rows = await db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0}).to_list(None)
    dest_have = set()
    for d in dest_rows:
        if float(d.get("gp_target_amount") or 0) > 0 or float(d.get("target_amount") or 0) > 0 or float(d.get("scheme_target_amount") or 0) > 0:
            dest_have.add((d.get("employee_name") or "").upper())

    factor = 1.0 + (growth_pct / 100.0)
    data: List[Dict] = []
    skipped_existing = 0
    for r in prev_rows:
        gp = float(r.get("gp_target_amount") or 0)
        st = float(r.get("target_amount") or 0)
        sc = float(r.get("scheme_target_amount") or 0)
        if gp <= 0 and st <= 0 and sc <= 0:
            continue
        br = r.get("branch") or ""
        if allowed_norm is not None and normalize_branch(br) not in allowed_norm:
            continue
        name = (r.get("employee_name") or "").upper()
        if not name:
            continue
        if name in dest_have and not overwrite:
            skipped_existing += 1
            continue
        data.append({
            "employee_name": name, "branch": br, "year": year, "month": month,
            "target_amount": round(st * factor), "gp_target_amount": round(gp * factor),
            "scheme_target_amount": round(sc * factor),
        })

    if not data:
        return {"success": True, "copied": 0, "skipped_existing": skipped_existing,
                "from_period": {"year": py, "month": pm}, "to_period": {"year": year, "month": month},
                "message": f"Nothing to copy from {pm:02d}/{py} (or all already set)."}

    result = await set_employee_targets_bulk(data, assigned_by=employee_id)
    return {
        "success": True,
        "copied": result.get("updated", 0),
        "skipped_existing": skipped_existing,
        "skipped_locked": result.get("skipped_locked", []),
        "growth_pct": growth_pct,
        "from_period": {"year": py, "month": pm},
        "to_period": {"year": year, "month": month},
        "message": f"Copied {result.get('updated', 0)} target(s) from {pm:02d}/{py} into {month:02d}/{year}"
                   + (f" (+{growth_pct:g}%)" if growth_pct else "")
                   + (f", skipped {skipped_existing} already set" if skipped_existing else "") + ".",
    }


@router.get("/targets/directors-list")
async def directors_list(employee_id: str = Query(..., description="Caller (HQ only)")):
    """HQ-only picker source for 'View Any Team': every active director with a
    live count of the staff they own, so HQ can jump into any director's team."""
    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    if (caller.get("role") or "").lower() not in {"superadmin", "coo", "md", "chairman", "hr"}:
        raise HTTPException(403, "HQ roles only.")
    counts: Dict[str, int] = {}
    async for r in db.users.aggregate([
        {"$match": {"is_active": {"$ne": False}, "director_id": {"$nin": [None, ""]}}},
        {"$group": {"_id": "$director_id", "n": {"$sum": 1}}},
    ]):
        counts[r["_id"]] = r["n"]
    directors = []
    async for u in db.users.find(
        {"role": "director", "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1},
    ):
        eid = u.get("employee_id")
        directors.append({
            "employee_id": eid,
            "name": u.get("name") or "",
            "branch": u.get("branch_id") or u.get("branch") or "",
            "team_count": counts.get(eid, 0),
        })
    directors.sort(key=lambda d: d["name"] or "")
    return {"count": len(directors), "directors": directors}


@router.get("/targets/my-team/export")
async def export_my_team(
    employee_id: str = Query(...),
    of: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
):
    """Excel (.xlsx) export of a director's team month snapshot — Name, ID,
    Branch, Designation, Net Sales, GP, GP Target, Achievement % — for review
    meetings. Same data as the My Team screen."""
    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    import io as _io

    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    target_id, target_name = await _resolve_team_target(caller, employee_id, of)
    from helpers.uae_date import uae_now
    now = uae_now()
    yr = year or now.year
    mo = month or now.month
    members = await _build_team_members(target_id, yr, mo)

    xlsx_bytes, fname, _period_label = _build_team_snapshot_xlsx(target_name, target_id, yr, mo, members)
    return StreamingResponse(
        _io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


def _build_team_snapshot_xlsx(target_name, target_id, yr, mo, members):
    """Return (xlsx_bytes, filename, period_label) for a team month snapshot.
    Shared by the download export (`/my-team/export`) and the email flow
    (`/my-team/email`) so both produce an identical, colour-coded workbook."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    import io as _io

    months = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
    period_label = f"{months[mo - 1]} {yr}"

    wb = Workbook()
    ws = wb.active
    ws.title = "Team Snapshot"
    ws.append([f"Team Snapshot — {target_name or target_id} — {period_label}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    headers = ["Name", "Employee ID", "Branch", "Designation",
               "Net Sales (AED)", "GP (AED)", "GP Target (AED)", "Achievement %"]
    ws.append(headers)
    hdr_fill = PatternFill("solid", fgColor="0EA5E9")
    for c in ws[3]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center")
    red = PatternFill("solid", fgColor="FEE2E2")
    amber = PatternFill("solid", fgColor="FEF9C3")
    green = PatternFill("solid", fgColor="DCFCE7")
    for m in members:
        pct = m.get("achievement_pct")
        ws.append([
            m["name"], m["employee_id"], m["branch"], m["designation"],
            m["net_sales"], m["gp"], m["gp_target"],
            (pct if pct is not None else "no target"),
        ])
        cell = ws.cell(row=ws.max_row, column=8)
        if pct is not None:
            cell.fill = green if pct >= 100 else (amber if pct >= 80 else red)
    widths = [30, 13, 16, 22, 16, 14, 16, 14]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w

    out = _io.BytesIO()
    wb.save(out)
    out.seek(0)
    safe = (target_name or target_id).replace(" ", "_")[:24]
    fname = f"team-snapshot_{safe}_{mo:02d}-{yr}.xlsx"
    return out.getvalue(), fname, period_label


@router.post("/targets/my-team/email")
async def email_my_team(
    data: Dict,
    employee_id: str = Query(..., description="Caller's employee_id (the director)"),
    of: Optional[str] = Query(None, description="HQ only: email another director's team"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
):
    """Email the team month-snapshot Excel to one or more recipients.

    Body: {"recipients": ["a@x.com", "b@y.com"]}. Reuses the same colour-coded
    workbook as the download export and the M365 SMTP sender. Directors can
    email their own team; HQ roles may pass `of` to email any director's team.
    """
    import re as _re

    recipients_raw = data.get("recipients") or data.get("to") or []
    if isinstance(recipients_raw, str):
        recipients_raw = _re.split(r"[,;\s]+", recipients_raw)
    email_re = _re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    recipients = [r.strip() for r in recipients_raw if r and email_re.match(r.strip())]
    if not recipients:
        raise HTTPException(400, "Provide at least one valid recipient email address.")

    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    target_id, target_name = await _resolve_team_target(caller, employee_id, of)
    from helpers.uae_date import uae_now
    now = uae_now()
    yr = year or now.year
    mo = month or now.month
    members = await _build_team_members(target_id, yr, mo)
    xlsx_bytes, fname, period_label = _build_team_snapshot_xlsx(target_name, target_id, yr, mo, members)

    behind = [m for m in members if m.get("has_target") and m.get("achievement_pct") is not None and m["achievement_pct"] < 80]
    subject = f"Team Snapshot — {target_name or target_id} — {period_label}"
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:640px;margin:0 auto">
      <div style="background:#C04365;color:#fff;padding:18px 22px;border-radius:10px 10px 0 0">
        <h2 style="margin:0;font-size:18px">Nishka One — Team Snapshot</h2>
        <p style="margin:4px 0 0;opacity:.9;font-size:13px">{target_name or target_id} · {period_label}</p>
      </div>
      <div style="background:#fff;padding:22px;border:1px solid #eee;border-top:none;border-radius:0 0 10px 10px">
        <p style="font-size:14px;color:#111">Attached is the team performance snapshot for <strong>{period_label}</strong>.</p>
        <p style="font-size:14px;color:#111">Team size: <strong>{len(members)}</strong> ·
        Behind target (&lt;80%): <strong style="color:{'#B91C1C' if behind else '#15803D'}">{len(behind)}</strong></p>
        <p style="font-size:12px;color:#888;margin-top:18px">Sent from Nishka One · My Team.</p>
      </div>
    </div>"""

    from routes.email_service import send_email_with_attachment
    result = await send_email_with_attachment(
        to_emails=recipients,
        subject=subject,
        html_body=html,
        attachment_bytes=xlsx_bytes,
        attachment_filename=fname,
        attachment_mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    if result.get("suppressed"):
        return {
            "success": False, "suppressed": True,
            "message": "Preview mode suppresses real email sends. This will deliver on the live app.",
            "recipients": recipients, "filename": fname,
        }
    if not result.get("success"):
        raise HTTPException(400, result.get("error") or "Failed to send email.")
    return {"success": True, "message": f"Team snapshot emailed to {len(recipients)} recipient(s).",
            "recipients": recipients, "filename": fname}


@router.get("/targets/unassigned-report")
async def get_unassigned_report(
    employee_id: str = Query(..., description="Caller's employee_id for scoping"),
):
    """Active, sales-eligible staff with NO director assigned — the real
    Reporting-Hierarchy gaps that hide a person from the target grids. HR / HQ
    see every branch; a director sees only their own branch(es). Grouped by
    branch, each with that branch's configured director so the gap can be closed
    in one tap (POST /targets/assign-director)."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch

    caller = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not caller:
        raise HTTPException(404, "User not found")
    actor_role = (caller.get("role") or "").lower()
    allowed = await get_user_allowed_branches(db, employee_id)  # None => global (HQ)
    allowed_norm = None if allowed is None else {normalize_branch(b) for b in allowed}

    # branch -> configured director (from the Branches master)
    branch_dir: Dict[str, Optional[str]] = {}
    async for b in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = b.get("metadata") or {}
        canon = normalize_branch(b.get("value") or meta.get("branch_id") or "")
        if canon:
            did = str(meta.get("director_id") or "").strip() or None
            branch_dir[canon] = did
    dir_ids = {d for d in branch_dir.values() if d}
    dir_names: Dict[str, str] = {}
    if dir_ids:
        async for du in db.users.find({"employee_id": {"$in": list(dir_ids)}}, {"_id": 0, "employee_id": 1, "name": 1}):
            dir_names[du.get("employee_id")] = du.get("name")

    groups: Dict[str, list] = {}
    async for u in db.users.find(
        {"is_active": {"$ne": False},
         "$or": [{"director_id": {"$exists": False}}, {"director_id": None}, {"director_id": ""}]},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "role": 1,
         "branch_id": 1, "branch": 1, "assigned_branches": 1, "department": 1,
         "section": 1, "is_active": 1, "always_include_in_targets": 1, "exclude_from_targets": 1},
    ):
        if not _is_sales_target_eligible(u):
            continue
        station = u.get("branch_id") or u.get("branch") or ((u.get("assigned_branches") or [""]) or [""])[0]
        canon = normalize_branch(station or "")
        if not canon:
            continue
        if allowed_norm is not None and canon not in allowed_norm:
            continue
        groups.setdefault(canon, []).append({
            "employee_id": u.get("employee_id") or "",
            "name": u.get("name") or "",
            "designation": u.get("designation") or "",
        })

    branches_out = []
    for canon in sorted(groups):
        did = branch_dir.get(canon)
        members = sorted(groups[canon], key=lambda m: m.get("name") or "")
        branches_out.append({
            "branch": canon,
            "director_id": did,
            "director_name": dir_names.get(did) if did else None,
            "members": members,
            "count": len(members),
        })
    total = sum(b["count"] for b in branches_out)
    can_assign = actor_role in {"superadmin", "coo", "md", "chairman", "director", "hr"}
    return {
        "total": total,
        "scope": "global" if allowed_norm is None else "branch",
        "can_assign": can_assign,
        "actor_role": actor_role,
        "branches": branches_out,
    }


# ============ GP RECONCILIATION CSV EXPORT ============
# Streams a per-row safe-GP breakdown for a branch + month so users can
# verify the dashboard against their Excel without leaving the app.

@router.get("/gp-reconciliation/export")
async def export_gp_reconciliation(
    year: int = Query(...),
    month: int = Query(...),
    branch: Optional[str] = Query(None, description="Filter to a single branch (case-insensitive)"),
    employee_id: Optional[str] = Query(None, description="For director / manager scoping"),
    format: str = Query("csv", pattern="^(csv|xlsx)$", description="csv (plain) or xlsx (color-coded)"),
):
    """Per-invoice GP breakdown export. Columns: date, invoice, salesperson,
    article_type, category, net_amount, collected_making, making_cost,
    stone_collected, stone_cost, discount, gp, gp_pct.

    `format=xlsx` returns a coloured workbook: red for negative GP, amber for
    GP% < 3%, green for GP% > 8%. `format=csv` is the plain default.

    Director / manager callers are scoped to their assigned branches.
    """
    from helpers.branch_scope import get_user_allowed_branches

    # Date range
    from calendar import monthrange
    last_day = monthrange(year, month)[1]
    start = f"{year}-{month:02d}-01"
    end = f"{year}-{month:02d}-{last_day:02d}"

    # Branch scoping
    allowed_branches: Optional[List[str]] = None
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_branches = list(allowed)

    target_branches: Optional[List[str]] = None
    if branch:
        b_norm = branch.strip().upper()
        if allowed_branches is not None and b_norm not in {a.upper() for a in allowed_branches}:
            raise HTTPException(status_code=403, detail=f"You don't have access to branch '{branch}'")
        target_branches = [b_norm]
    elif allowed_branches is not None:
        target_branches = [a.upper() for a in allowed_branches]

    match: Dict = {"date": {"$gte": start, "$lte": end}}
    if target_branches:
        match["branch"] = {"$in": target_branches}

    HEADERS = [
        "Date", "Invoice", "Branch", "Salesperson", "Article Type", "Category",
        "Net Amount (AED)", "Collected Making (AED)", "Making Cost (AED)",
        "Stone Collected (AED)", "Stone Cost (AED)", "Discount (AED)",
        "GP (AED)", "GP %",
    ]
    proj = {
        "_id": 0, "date": 1, "invoice_no": 1, "branch": 1, "sales_person": 1,
        "article_type": 1, "category": 1, "net_amount": 1, "is_return": 1,
        "collected_making": 1, "making_cost": 1,
        "stone_collected": 1, "stone_cost": 1, "discount": 1, "profit": 1,
    }

    def _row_values(r: Dict) -> List:
        net = float(r.get("net_amount") or 0)
        cm = max(float(r.get("collected_making") or 0), 0.0)
        mc = float(r.get("making_cost") or 0)
        sc_collected = max(float(r.get("stone_collected") or 0), 0.0)
        sc_cost = float(r.get("stone_cost") or 0)
        disc = float(r.get("discount") or 0)
        article = r.get("article_type") or ""
        if article in ("GJW", "GCGB"):
            gp = (cm - mc) + (sc_collected - sc_cost)
        else:
            gp = float(r.get("profit") or 0)
        gp_pct = round(gp / net * 100, 2) if net else 0.0
        return [
            r.get("date") or "",
            r.get("invoice_no") or "",
            r.get("branch") or "",
            r.get("sales_person") or "",
            article,
            r.get("category") or "",
            round(net, 2), round(cm, 2), round(mc, 2),
            round(sc_collected, 2), round(sc_cost, 2), round(disc, 2),
            round(gp, 2), round(gp_pct, 2),
        ]

    fname_branch = (target_branches[0] if target_branches and len(target_branches) == 1 else "all-branches")

    if format == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        from io import BytesIO

        wb = Workbook()
        ws = wb.active
        ws.title = f"{fname_branch[:20]}_{year}-{month:02d}"

        # Styles
        header_fill = PatternFill(start_color="8B1A3A", end_color="8B1A3A", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=11)
        red_fill = PatternFill(start_color="FECACA", end_color="FECACA", fill_type="solid")
        amber_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
        green_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
        footer_fill = PatternFill(start_color="2D1B27", end_color="2D1B27", fill_type="solid")
        footer_font = Font(color="FFFFFF", bold=True, size=11)
        thick_border = Border(top=Side(style="medium", color="8B1A3A"))

        # Header row (sheet 1)
        for col_idx, h in enumerate(HEADERS, 1):
            cell = ws.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # Data rows + per-salesperson AND per-category aggregation
        from collections import defaultdict
        sp_agg: Dict[str, Dict[str, float]] = defaultdict(lambda: {
            "branch": "", "bills": 0, "sales": 0.0, "gp": 0.0,
            "neg_rows": 0, "low_margin_rows": 0, "high_margin_rows": 0,
        })
        cat_agg: Dict[str, Dict[str, float]] = defaultdict(lambda: {
            "rows": 0, "sales": 0.0, "gp": 0.0,
            "neg_rows": 0, "low_margin_rows": 0, "high_margin_rows": 0,
            "invoices": set(),
        })
        total_sales = total_gp = 0.0
        # Per (salesperson, invoice) net roll-up → NET bill count (2026-06):
        # a bill counts if it has a SALE line AND positive net (partial returns
        # keep the bill; only FULLY-returned bills are dropped). Matches the
        # frontend Performance Review + the POS "bills sold" count.
        inv_net: Dict = {}   # (sp, invoice) -> {"net": float, "has_sale": int}

        row_idx = 2
        cursor = db[SALES_COL].find(match, proj).sort([("date", 1), ("invoice_no", 1)])
        async for r in cursor:
            values = _row_values(r)
            net = values[6]; gp = values[12]; gp_pct = values[13]
            fill = None
            if gp < 0:
                fill = red_fill
            elif net > 0 and gp_pct < 3:
                fill = amber_fill
            elif gp_pct > 8:
                fill = green_fill
            for col_idx, v in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=v)
                if fill is not None:
                    cell.fill = fill
            row_idx += 1

            # Aggregate per salesperson AND per category
            sp = (r.get("sales_person") or "—").strip().upper()
            br = (r.get("branch") or "").upper()
            cat = (r.get("category") or "—").strip().upper() or "—"
            agg = sp_agg[sp]
            if not agg["branch"]:
                agg["branch"] = br
            agg["sales"] += net
            agg["gp"] += gp
            inv = r.get("invoice_no") or ""
            if inv:
                _iv = inv_net.setdefault((sp, inv), {"net": 0.0, "has_sale": 0})
                _iv["net"] += net
                if not r.get("is_return"):
                    _iv["has_sale"] = 1
            if gp < 0: agg["neg_rows"] += 1
            elif net > 0 and gp_pct < 3: agg["low_margin_rows"] += 1
            elif gp_pct > 8: agg["high_margin_rows"] += 1

            cat_a = cat_agg[cat]
            cat_a["rows"] += 1
            cat_a["sales"] += net
            cat_a["gp"] += gp
            if inv:
                cat_a["invoices"].add(inv)
            if gp < 0: cat_a["neg_rows"] += 1
            elif net > 0 and gp_pct < 3: cat_a["low_margin_rows"] += 1
            elif gp_pct > 8: cat_a["high_margin_rows"] += 1

            total_sales += net
            total_gp += gp

        # Footer totals row
        weighted_pct = round(total_gp / total_sales * 100, 2) if total_sales else 0.0
        footer_values = [
            "TOTALS", "", "", "", "", "",
            round(total_sales, 2), "", "", "", "", "",
            round(total_gp, 2), weighted_pct,
        ]
        for col_idx, v in enumerate(footer_values, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=v)
            cell.fill = footer_fill
            cell.font = footer_font
            cell.border = thick_border
            cell.alignment = Alignment(horizontal="right" if col_idx > 5 else "center", vertical="center")

        # Column widths + freeze
        widths = [12, 18, 12, 26, 12, 18, 14, 16, 14, 14, 14, 14, 14, 8]
        for col_idx, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(col_idx)].width = w
        ws.freeze_panes = "A2"

        # ---- Sheet 2: Per-salesperson summary ----
        ws2 = wb.create_sheet("By Salesperson")
        SP_HEADERS = [
            "Salesperson", "Branch", "Bills",
            "Sales (AED)", "GP (AED)", "GP %",
            "Negative-GP rows", "Low-margin rows (<3%)", "High-margin rows (>8%)",
        ]
        for col_idx, h in enumerate(SP_HEADERS, 1):
            cell = ws2.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # NET bills per salesperson = distinct invoices with a sale line & net>0.
        bills_by_sp: Dict[str, int] = defaultdict(int)
        for (sp, _inv), _iv in inv_net.items():
            if _iv["has_sale"] and _iv["net"] > 0.001:
                bills_by_sp[sp] += 1

        # Sort salespeople by GP descending so leaders are at top
        sorted_sp = sorted(sp_agg.items(), key=lambda x: -x[1]["gp"])
        sp_total_sales = sp_total_gp = 0.0
        r2 = 2
        for sp, info in sorted_sp:
            sales = round(info["sales"], 2)
            gp = round(info["gp"], 2)
            pct = round(gp / sales * 100, 2) if sales else 0.0
            row_vals = [
                sp, info["branch"], bills_by_sp.get(sp, 0),
                sales, gp, pct,
                info["neg_rows"], info["low_margin_rows"], info["high_margin_rows"],
            ]
            row_fill = None
            if gp < 0:
                row_fill = red_fill
            elif pct < 3 and sales > 0:
                row_fill = amber_fill
            elif pct > 8:
                row_fill = green_fill
            for col_idx, v in enumerate(row_vals, 1):
                cell = ws2.cell(row=r2, column=col_idx, value=v)
                if row_fill is not None:
                    cell.fill = row_fill
            sp_total_sales += sales
            sp_total_gp += gp
            r2 += 1

        # Footer row in sheet 2
        sp_weighted_pct = round(sp_total_gp / sp_total_sales * 100, 2) if sp_total_sales else 0.0
        sp_footer = [
            "TOTALS", "", sum(bills_by_sp.values()),
            round(sp_total_sales, 2), round(sp_total_gp, 2), sp_weighted_pct,
            sum(i["neg_rows"] for _, i in sp_agg.items()),
            sum(i["low_margin_rows"] for _, i in sp_agg.items()),
            sum(i["high_margin_rows"] for _, i in sp_agg.items()),
        ]
        for col_idx, v in enumerate(sp_footer, 1):
            cell = ws2.cell(row=r2, column=col_idx, value=v)
            cell.fill = footer_fill
            cell.font = footer_font
            cell.border = thick_border
            cell.alignment = Alignment(horizontal="right" if col_idx >= 3 else "center")

        sp_widths = [28, 14, 8, 14, 14, 8, 14, 18, 18]
        for col_idx, w in enumerate(sp_widths, 1):
            ws2.column_dimensions[get_column_letter(col_idx)].width = w
        ws2.freeze_panes = "A2"

        # ---- Sheet 3: Per-category summary ----
        ws3 = wb.create_sheet("By Category")
        CAT_HEADERS = [
            "Category", "Bills", "Lines",
            "Sales (AED)", "GP (AED)", "GP %",
            "Negative-GP rows", "Low-margin rows (<3%)", "High-margin rows (>8%)",
        ]
        for col_idx, h in enumerate(CAT_HEADERS, 1):
            cell = ws3.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        sorted_cat = sorted(cat_agg.items(), key=lambda x: -x[1]["sales"])
        cat_total_sales = cat_total_gp = 0.0
        cat_total_lines = cat_total_bills = 0
        r3 = 2
        for cat, info in sorted_cat:
            sales = round(info["sales"], 2)
            gp = round(info["gp"], 2)
            pct = round(gp / sales * 100, 2) if sales else 0.0
            bills = len(info["invoices"])
            row_vals = [
                cat, bills, info["rows"],
                sales, gp, pct,
                info["neg_rows"], info["low_margin_rows"], info["high_margin_rows"],
            ]
            row_fill = None
            if gp < 0:
                row_fill = red_fill
            elif sales > 0 and pct < 3:
                row_fill = amber_fill
            elif pct > 8:
                row_fill = green_fill
            for col_idx, v in enumerate(row_vals, 1):
                cell = ws3.cell(row=r3, column=col_idx, value=v)
                if row_fill is not None:
                    cell.fill = row_fill
            cat_total_sales += sales
            cat_total_gp += gp
            cat_total_lines += info["rows"]
            cat_total_bills += bills
            r3 += 1

        cat_weighted_pct = round(cat_total_gp / cat_total_sales * 100, 2) if cat_total_sales else 0.0
        cat_footer = [
            "TOTALS", cat_total_bills, cat_total_lines,
            round(cat_total_sales, 2), round(cat_total_gp, 2), cat_weighted_pct,
            sum(i["neg_rows"] for _, i in cat_agg.items()),
            sum(i["low_margin_rows"] for _, i in cat_agg.items()),
            sum(i["high_margin_rows"] for _, i in cat_agg.items()),
        ]
        for col_idx, v in enumerate(cat_footer, 1):
            cell = ws3.cell(row=r3, column=col_idx, value=v)
            cell.fill = footer_fill
            cell.font = footer_font
            cell.border = thick_border
            cell.alignment = Alignment(horizontal="right" if col_idx >= 2 else "center")

        cat_widths = [22, 8, 10, 14, 14, 8, 14, 18, 18]
        for col_idx, w in enumerate(cat_widths, 1):
            ws3.column_dimensions[get_column_letter(col_idx)].width = w
        ws3.freeze_panes = "A2"

        # Apply Nishka brand band (logo + title + tagline) to all sheets.
        # `brand_all_sheets` inserts 5 rows at the top of each sheet, so
        # the existing data + freeze_panes shift down automatically.
        try:
            from helpers.excel_branding import brand_all_sheets
            from calendar import month_name as _mn
            period_label = f"{_mn[month]} {year}"
            scope_label = fname_branch.replace("-", " ").upper()
            brand_all_sheets(
                wb,
                title=f"GP Reconciliation · {scope_label}",
                subtitle=f"Nishka Jewellery · {period_label}",
                span_cols=14,
            )
            # After branding, header rows are now at row 6 (band occupies 1-5),
            # so the freeze on each sheet should sit just below the band header.
            for sheet in wb.sheetnames:
                wb[sheet].freeze_panes = "A7"
        except Exception as _be:
            logger.warning(f"gp-reconciliation: branding skipped — {_be}")

        bio = BytesIO()
        wb.save(bio)
        bio.seek(0)
        filename = f"gp-reconciliation_{month:02d}-{year}_{fname_branch}.xlsx"
        return StreamingResponse(
            iter([bio.getvalue()]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # Default: plain CSV
    async def csv_iter():
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(HEADERS)
        yield buf.getvalue(); buf.seek(0); buf.truncate(0)

        cursor = db[SALES_COL].find(match, proj).sort([("date", 1), ("invoice_no", 1)])
        async for r in cursor:
            w.writerow(_row_values(r))
            yield buf.getvalue(); buf.seek(0); buf.truncate(0)

    filename = f"gp-reconciliation_{month:02d}-{year}_{fname_branch}.csv"
    return StreamingResponse(
        csv_iter(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============ TARGET SUGGESTIONS ============
# Suggests next-month sales targets per salesperson based on last 3 months of
# actual sales × 1.10 (10% growth nudge). Helps directors avoid typing numbers
# blindly — they can auto-fill, then review and adjust before saving.

@router.get("/targets/suggestions")
async def get_target_suggestions(
    year: int = Query(...),
    month: int = Query(...),
    growth_pct: float = Query(10.0, ge=-50, le=200, description="Growth percent over 3-month avg"),
    months_lookback: int = Query(3, ge=1, le=12),
    employee_id: Optional[str] = Query(None, description="For role-based branch scoping"),
):
    """Per-salesperson suggested targets: avg(last N months sales) × (1 + growth_pct/100).

    Returns a map keyed by sales_person → suggested target AED + the underlying
    monthly history so the UI can show 'why this number'.
    """
    import calendar

    # Build the lookback window — N calendar months ending the month BEFORE the target month
    months: list[tuple[int, int]] = []
    yy, mm = year, month
    for _ in range(int(months_lookback)):
        # Step back one month
        if mm == 1:
            yy -= 1; mm = 12
        else:
            mm -= 1
        months.append((yy, mm))

    if not months:
        return {"year": year, "month": month, "suggestions": [], "history_months": []}

    # Build list of date-range matchers for the $or
    date_clauses = []
    for (yy, mm) in months:
        last_day = calendar.monthrange(yy, mm)[1]
        date_clauses.append({
            "date": {"$gte": f"{yy}-{mm:02d}-01", "$lte": f"{yy}-{mm:02d}-{last_day}"}
        })

    _inc_gp = await incentive_gp_expr(
        min(c["date"]["$gte"] for c in date_clauses), max(c["date"]["$lte"] for c in date_clauses))
    pipeline = [
        {"$match": {"$or": date_clauses, "sales_person": {"$exists": True, "$nin": [None, ""]}}},
        {"$group": {
            "_id": {
                "sp": "$sales_person",
                "branch": "$branch",
                "year": {"$toInt": {"$substr": ["$date", 0, 4]}},
                "month": {"$toInt": {"$substr": ["$date", 5, 2]}},
            },
            "sales": {"$sum": "$net_amount"},
            "gp": {"$sum": _inc_gp},
        }},
    ]

    # name -> {branch, monthly: {(y,m): {sales, gp}}}
    by_sp: dict = {}
    async for r in db[SALES_COL].aggregate(pipeline):
        sp = (r["_id"].get("sp") or "").strip()
        if not sp:
            continue
        bucket = by_sp.setdefault(sp, {"branch": r["_id"].get("branch") or "", "monthly": {}})
        bucket["monthly"][(r["_id"]["year"], r["_id"]["month"])] = {
            "sales": float(r.get("sales") or 0),
            "gp": float(r.get("gp") or 0),
        }

    # Look up historical targets for each (salesperson, year, month) so we can
    # show achievement % per month — used by the trend sparkline in the UI.
    target_lookup: dict = {}
    target_query = {
        "year": {"$in": list({yy for (yy, _) in months})},
        "month": {"$in": list({mm for (_, mm) in months})},
    }
    async for t in db[EMP_TARGETS_COL].find(target_query, {"_id": 0}):
        key = (
            (t.get("employee_name") or "").upper().strip(),
            int(t.get("year") or 0),
            int(t.get("month") or 0),
        )
        target_lookup[key] = float(t.get("target_amount") or 0)

    factor = 1.0 + float(growth_pct) / 100.0
    suggestions = []
    for sp, info in by_sp.items():
        history = []
        for (yy, mm) in months:
            cell = info["monthly"].get((yy, mm), {"sales": 0.0, "gp": 0.0})
            cell_gp_pct = round((cell["gp"] / cell["sales"]) * 100, 2) if cell["sales"] else 0.0
            t_amt = target_lookup.get((sp.upper().strip(), yy, mm), 0.0)
            ach_pct = round((cell["sales"] / t_amt) * 100, 1) if t_amt else None
            history.append({
                "year": yy, "month": mm,
                "sales": round(cell["sales"], 2),
                "gp": round(cell["gp"], 2),
                "gp_pct": cell_gp_pct,
                "target": round(t_amt, 2),
                "achievement_pct": ach_pct,
            })

        # Trend slope (linear regression) — uses achievement_pct when available,
        # falls back to raw sales so we can still classify direction even when
        # no historical targets were set. History is reverse-chronological in
        # `months` so reverse it for x = time-ascending.
        chronological = list(reversed(history))
        ach_series = [h["achievement_pct"] for h in chronological if h["achievement_pct"] is not None]
        if len(ach_series) >= 2:
            series = ach_series
            unit = "pts"
        else:
            series = [h["sales"] for h in chronological]
            unit = "sales"

        n = len(series)
        if n >= 2:
            sx = sum(range(n))
            sy = sum(series)
            sxy = sum(i * v for i, v in enumerate(series))
            sxx = sum(i * i for i in range(n))
            denom = (n * sxx) - (sx * sx)
            slope = ((n * sxy) - (sx * sy)) / denom if denom else 0.0
            mean_y = sy / n if n else 0.0
            # For sales-based slope, compare slope as % of mean to make the
            # threshold scale-invariant.
            slope_pct_of_mean = (slope / mean_y) * 100 if mean_y else 0.0

            if unit == "pts":
                if slope > 5:    trend_arrow, trend_label = "up",   "improving"
                elif slope < -5: trend_arrow, trend_label = "down", "declining"
                else:            trend_arrow, trend_label = "flat", "stable"
            else:  # sales-based — use % of mean threshold
                if slope_pct_of_mean > 5:    trend_arrow, trend_label = "up",   "improving"
                elif slope_pct_of_mean < -5: trend_arrow, trend_label = "down", "declining"
                else:                        trend_arrow, trend_label = "flat", "stable"
            trend_slope = round(slope, 2)
        else:
            trend_arrow, trend_label, trend_slope = "flat", "insufficient data", 0.0
        avg_sales = sum(h["sales"] for h in history) / max(len(history), 1)
        total_sales = sum(h["sales"] for h in history)
        total_gp = sum(h["gp"] for h in history)
        avg_gp_pct = round((total_gp / total_sales) * 100, 2) if total_sales else 0.0
        suggested = round(avg_sales * factor, 0)

        # GP health classification — used to amber-flag low-margin salespeople
        # so directors don't set aggressive sales targets on margin-leaky reps.
        if avg_gp_pct < 0:
            gp_health = "loss"
            gp_note = "Loss-making — investigate before setting any target"
        elif avg_gp_pct < 3:
            gp_health = "low"
            gp_note = f"Low GP% ({avg_gp_pct}%) — consider a conservative target or coaching"
        elif avg_gp_pct < 5:
            gp_health = "watch"
            gp_note = f"Borderline GP% ({avg_gp_pct}%) — monitor closely"
        else:
            gp_health = "good"
            gp_note = ""

        suggestions.append({
            "salesperson": sp,
            "branch": info["branch"],
            "history": history,
            "avg_sales": round(avg_sales, 2),
            "avg_gp_pct": avg_gp_pct,
            "gp_health": gp_health,
            "gp_note": gp_note,
            "suggested_target": suggested,
            "growth_pct": growth_pct,
            "trend_arrow": trend_arrow,
            "trend_label": trend_label,
            "trend_slope": trend_slope,
        })

    suggestions.sort(key=lambda x: x["avg_sales"], reverse=True)

    # Apply scoping (directors limited to either their assigned salespeople OR
    # branches; global roles bypass — pt.303: directee precedence only for scoped users).
    scope_mode = "global"
    if employee_id:
        from helpers.branch_scope import get_user_allowed_branches, normalize_branch, get_directee_names
        allowed = await get_user_allowed_branches(db, employee_id)
        directees = await get_directee_names(db, employee_id) if allowed is not None else set()
        if allowed is not None:
            # pt.487 — every store the person is assigned to / directs, plus anyone who reports to them
            allowed_set = {normalize_branch(b) for b in allowed}
            suggestions = [s for s in suggestions if normalize_branch(s.get("branch")) in allowed_set
                           or (s.get("salesperson") or "").upper().strip() in directees]
            scope_mode = "branches"

    return {
        "year": year,
        "month": month,
        "growth_pct": growth_pct,
        "history_months": [{"year": yy, "month": mm} for (yy, mm) in months],
        "count": len(suggestions),
        "scope_mode": scope_mode,
        "suggestions": suggestions,
    }


# ============ PERFORMANCE REVIEW ============
# Director-only monthly review screen — for any past month, who hit / missed
# their target, by how much, and which categories under-delivered. Surfaces
# patterns that drive the monthly review meeting.

@router.get("/targets/branch-curve")
async def get_branch_target_curve(
    source_branch: str = Query(..., description="Branch to lift the per-rank curve FROM (e.g. KARAMA)"),
    dest_branch: str = Query(..., description="Branch to project targets ONTO (e.g. MUSAFFAH)"),
    year: int = Query(..., description="Target year for the projection (e.g. 2026)"),
    month: int = Query(..., ge=1, le=12, description="Target month 1..12"),
    source_year: Optional[int] = Query(None, description="Year to read source-branch curve from (default = year)"),
    source_month: Optional[int] = Query(None, description="Month to read source-branch curve from (default = month-1)"),
):
    """v213.56 — "Apply branch curve" projection.

    Lifts the per-rank GP-target curve from a SOURCE branch (e.g. KARAMA in
    April) and projects it onto the SALESPEOPLE LIST of the DEST branch
    (e.g. MUSAFFAH in May). HR uses this for monthly planning sessions
    when they want to align target ambition across branches WITHOUT
    one-by-one tweaks.

    Algorithm (intentionally simple — explainable to non-engineering
    leadership):
      1. Read source-branch salespeople's GP targets for (source_year,
         source_month). Sort DESC → curve = [T1, T2, T3, …].
      2. Read dest-branch salespeople from the latest target snapshot for
         (year, month) — preserves whatever order ops uses. If no
         snapshot, list all sales_invoices.sales_person rows tagged to
         dest_branch and rank by last-30-day GP.
      3. Map by rank: dest[i].suggested_gp_target = curve[min(i, len-1)].
      4. The matching sales target uses the source-branch's per-rank
         GP-to-sales ratio when available; falls back to dest's existing
         sales target × (curve[i] / dest_current_gp[i]).
    """
    if not source_branch or not dest_branch:
        raise HTTPException(status_code=400, detail="source_branch and dest_branch are required")

    src_year = source_year or year
    src_month = source_month or (month - 1 if month > 1 else 12)
    if src_month == 12 and src_year == year and month == 1:
        src_year -= 1

    # 1. Source curve — GP targets descending.
    source_targets: List[Dict] = []
    async for doc in db[EMP_TARGETS_COL].find(
        {"branch": source_branch.upper(), "year": src_year, "month": src_month},
        {"_id": 0, "employee_id": 1, "employee_name": 1, "target_amount": 1, "gp_target_amount": 1},
    ):
        source_targets.append(doc)
    if not source_targets:
        raise HTTPException(
            status_code=404,
            detail=f"No source targets found for {source_branch.upper()} {src_year}-{src_month:02d}. "
                   f"Pick a month where {source_branch.upper()} has saved targets first.",
        )

    source_curve = sorted(
        source_targets,
        key=lambda x: -(x.get("gp_target_amount") or 0),
    )
    # Drop zeros from the curve — they'd dilute the projection.
    source_curve = [s for s in source_curve if (s.get("gp_target_amount") or 0) > 0]
    if not source_curve:
        raise HTTPException(
            status_code=404,
            detail=f"All {source_branch.upper()} {src_year}-{src_month:02d} targets are zero — no curve to lift.",
        )

    # Per-rank GP-to-sales ratio so we can derive a sales target too.
    src_ratios: List[float] = []
    for s in source_curve:
        sales_t = s.get("target_amount") or 0
        gp_t = s.get("gp_target_amount") or 0
        src_ratios.append((gp_t / sales_t) if sales_t > 0 else 0.0)

    # 2. Destination list — prefer the existing target snapshot to preserve
    # the salesperson ORDER ops sees; fall back to invoice-driven discovery.
    dest_rows: List[Dict] = []
    async for doc in db[EMP_TARGETS_COL].find(
        {"branch": dest_branch.upper(), "year": year, "month": month},
        {"_id": 0, "employee_id": 1, "employee_name": 1, "target_amount": 1, "gp_target_amount": 1},
    ):
        dest_rows.append(doc)

    if not dest_rows:
        # Discover from sales_invoices over last 60 days.
        from datetime import datetime as _dt, timedelta as _td
        cutoff = (_dt.now() - _td(days=60)).strftime("%Y-%m-%d")
        pipeline = [
            {"$match": {"branch": dest_branch.upper(), "date": {"$gte": cutoff}}},
            {"$group": {
                "_id": "$sales_person",
                "gp_30d": {"$sum": "$profit"},
                "sales_30d": {"$sum": "$net_amount"},
            }},
            {"$sort": {"gp_30d": -1}},
        ]
        async for r in db.sales_invoices.aggregate(pipeline):
            dest_rows.append({
                "employee_id": "",
                "employee_name": r["_id"],
                "target_amount": 0,
                "gp_target_amount": 0,
                "_gp_30d": r.get("gp_30d", 0),
            })

    if not dest_rows:
        raise HTTPException(
            status_code=404,
            detail=f"No salespeople found for {dest_branch.upper()} in {year}-{month:02d} or recent invoices.",
        )

    # 3. Sort destination by current GP target DESC so the rank mapping is
    # meaningful (top performer maps to top of curve). Tie-break on existing
    # sales target, then on the 30-day GP discovery proxy.
    dest_rows.sort(
        key=lambda x: (
            -(x.get("gp_target_amount") or 0),
            -(x.get("target_amount") or 0),
            -(x.get("_gp_30d") or 0),
        ),
    )

    # 4. Map per-rank.
    projections: List[Dict] = []
    n_src = len(source_curve)
    for i, d in enumerate(dest_rows):
        src_idx = min(i, n_src - 1)
        src = source_curve[src_idx]
        new_gp = float(src.get("gp_target_amount") or 0)
        # Sales target — try the source's own ratio; fall back to dest's
        # current ratio when source has none.
        ratio = src_ratios[src_idx] if src_idx < len(src_ratios) and src_ratios[src_idx] > 0 else 0
        new_sales = (new_gp / ratio) if ratio > 0 else float(d.get("target_amount") or 0)

        projections.append({
            "employee_id": d.get("employee_id") or "",
            "employee_name": d.get("employee_name", ""),
            "current_target_amount": float(d.get("target_amount") or 0),
            "current_gp_target_amount": float(d.get("gp_target_amount") or 0),
            "suggested_target_amount": round(new_sales, 0),
            "suggested_gp_target_amount": round(new_gp, 0),
            "rank_mapped_from": src_idx + 1,
            "source_rank_name": src.get("employee_name", ""),
            "source_rank_target": new_gp,
        })

    return {
        "source_branch": source_branch.upper(),
        "source_year": src_year,
        "source_month": src_month,
        "source_curve_size": n_src,
        "dest_branch": dest_branch.upper(),
        "dest_year": year,
        "dest_month": month,
        "dest_size": len(dest_rows),
        "projections": projections,
    }


@router.get("/targets/growth-projection")
async def get_growth_projection(
    growth_pct: float = Query(..., description="MoM growth %, e.g. 15 = +15%"),
    year: int = Query(..., description="Target year for the projection"),
    month: int = Query(..., ge=1, le=12, description="Target month 1..12"),
    ref_year: Optional[int] = Query(None, description="Reference year for actuals (default = previous month's year)"),
    ref_month: Optional[int] = Query(None, description="Reference month for actuals (default = previous month)"),
    branch: Optional[str] = Query(None, description="Filter to a single branch (Directors). Omit for all branches."),
):
    """v213.57 — Growth-based bulk target projection.

    Pick a target MoM growth % (e.g. +15%), and the endpoint computes
    `suggested_gp_target = ref_actual_gp × (1 + growth_pct/100)` for every
    salesperson active in `(ref_year, ref_month)`. The same multiplier is
    applied to `sales_amount` to produce a sales target.

    HQ users (no `branch` filter) get every branch's projection in one
    call. Directors pass their `branch_id` so they only see their own.

    Why this matters: combined with `branch-curve`, HR can draft a full
    quarterly plan in minutes — pick +15% growth, preview every branch's
    new curve, apply per branch, save.
    """
    if growth_pct < -50 or growth_pct > 500:
        raise HTTPException(status_code=400, detail="growth_pct must be between -50 and 500")

    r_year = ref_year or year
    r_month = ref_month or (month - 1 if month > 1 else 12)
    if r_month == 12 and r_year == year and month == 1:
        r_year -= 1

    multiplier = 1.0 + (growth_pct / 100.0)

    # Aggregate actuals from sales_invoices for the reference month.
    date_from = f"{r_year:04d}-{r_month:02d}-01"
    # Last day of month
    from calendar import monthrange
    last_day = monthrange(r_year, r_month)[1]
    date_to = f"{r_year:04d}-{r_month:02d}-{last_day:02d}"

    match_stage = {
        "date": {"$gte": date_from, "$lte": date_to},
        "branch": {"$nin": ["HO", "HEAD OFFICE", "HEADOFFICE"]},
    }
    if branch:
        match_stage["branch"] = branch.upper()

    pipeline = [
        {"$match": match_stage},
        {"$group": {
            "_id": {"branch": "$branch", "sales_person": "$sales_person"},
            "actual_gp": {"$sum": "$profit"},
            "actual_sales": {"$sum": "$net_amount"},
            "bills": {"$sum": 1},
        }},
        {"$match": {"actual_gp": {"$gt": 0}}},
        {"$sort": {"actual_gp": -1}},
    ]

    by_branch: dict = {}
    projections: list = []
    async for r in db.sales_invoices.aggregate(pipeline):
        b = r["_id"]["branch"]
        sp = r["_id"]["sales_person"]
        actual_gp = float(r.get("actual_gp") or 0)
        actual_sales = float(r.get("actual_sales") or 0)
        suggested_gp = round(actual_gp * multiplier, 0)
        suggested_sales = round(actual_sales * multiplier, 0)
        row = {
            "branch": b,
            "sales_person": sp,
            "ref_actual_gp": round(actual_gp, 0),
            "ref_actual_sales": round(actual_sales, 0),
            "ref_bills": int(r.get("bills") or 0),
            "suggested_gp_target_amount": suggested_gp,
            "suggested_target_amount": suggested_sales,
        }
        projections.append(row)
        by_branch.setdefault(b, {"count": 0, "total_ref_gp": 0, "total_suggested_gp": 0})
        by_branch[b]["count"] += 1
        by_branch[b]["total_ref_gp"] += actual_gp
        by_branch[b]["total_suggested_gp"] += suggested_gp

    if not projections:
        raise HTTPException(
            status_code=404,
            detail=f"No actuals found for {r_year}-{r_month:02d}"
                   + (f" in {branch.upper()}" if branch else "")
                   + ". Pick a different reference month.",
        )

    return {
        "growth_pct": growth_pct,
        "multiplier": multiplier,
        "ref_year": r_year,
        "ref_month": r_month,
        "target_year": year,
        "target_month": month,
        "branch_filter": branch.upper() if branch else None,
        "summary_by_branch": [
            {
                "branch": b,
                "count": v["count"],
                "ref_total_gp": round(v["total_ref_gp"], 0),
                "suggested_total_gp": round(v["total_suggested_gp"], 0),
            }
            for b, v in sorted(by_branch.items())
        ],
        "projections": projections,
    }




import time as _pr_time
# ── Lightweight TTL cache for the Performance Review payload ───────────────
# The all-branches view aggregates the whole month + every salesperson's
# incentive, so a cold compute is a few seconds and, under concurrent preview
# traffic, the CPU-bound roll-up can queue behind other requests on the async
# event loop and occasionally hit the ingress timeout. The result is identical
# for a given (year, month, viewer-scope), so we cache it briefly. 60s keeps a
# live director view fresh while making repeat loads instant.
_PR_CACHE: Dict[str, tuple] = {}
_PR_TTL = 180.0


def clear_performance_review_cache():
    """Invalidate the Performance Review payload cache immediately — called
    when incentive-exempt barcodes / zero-making threshold change so the
    protected incentive GP is reflected on the next load (no 60s wait)."""
    _PR_CACHE.clear()


@router.get("/targets/performance-review")
async def get_performance_review(
    year: int = Query(...),
    month: int = Query(...),
    employee_id: Optional[str] = Query(None, description="Director's employee_id for branch scoping"),
):
    """For each salesperson assigned to the user's branches, return:
    - Sales actual vs target + achievement %
    - GP actual + GP %
    - Status: hit / missed / nearly / no-target
    - Category breakdown (gold/coins/diamond) for the month

    Server-side branch-scoping via `employee_id`. Directors see only their
    assigned branches; superadmin/coo/md/chairman see all.
    """
    # TTL cache — return a recent identical payload instantly (see _PR_TTL note).
    _ck = f"{year}-{month}-{employee_id or 'ALL'}"
    _now = _pr_time.time()
    _hit = _PR_CACHE.get(_ck)
    if _hit and (_now - _hit[0]) < _PR_TTL:
        return _hit[1]

    from helpers.branch_scope import get_user_allowed_branches, normalize_branch

    # v213.159 — Aggregate via the SHARED helper so Performance Review's Sales,
    # GP, branch, bill counts, salesperson universe and scoping are byte-identical
    # to the Set-Targets screen (/performance — the source of truth). Previously
    # this endpoint aggregated independently (net_amount vs sales_amount,
    # branch-only scoping, no blocked-name exclusion), which made the GP
    # achievement & sales disagree between the two screens.
    # pt.230 — run the two heavy roll-ups CONCURRENTLY. Previously they ran
    # back-to-back (~11s + ~19s ≈ 30s), which hit the frontend's 30s axios
    # timeout and rendered the screen empty ("0 salespersons"). Gathered, the
    # wall time drops to ~max(11s, 8s) ≈ 12s. Identical results.
    (sp_map, blocked_names, store_cards), (history_map, _ym_list) = await asyncio.gather(
        aggregate_salespeople_performance(
            year, month, employee_id, with_store_cards=True,
        ),
        aggregate_month_history(year, month, months_back=3),
    )
    _py, _pm = (year - 1, 12) if month == 1 else (year, month - 1)

    # Look up monthly GP targets (GP-only — no fallback to legacy sales targets,
    # because sales ≠ GP and would silently misreport achievement %).
    #
    # v213.157 — Match targets STRICTLY by exact UPPERCASE salesperson name,
    # mirroring /performance (Set-Targets — the source of truth). The previous
    # id+alias resolver (resolve_salesperson_codes) FALSELY matched distinct
    # people (e.g. "BIBIN BABU" → another employee sharing a first name) and
    # borrowed the wrong person's GP target, so Performance Review disagreed
    # with Set-Targets. Dedup duplicate (name) rows for the same month — keep
    # the most-recently-updated row — so a stale post-branch-change target row
    # isn't picked arbitrarily (identical rule to get_performance_dashboard).
    # v213.246 — Attach GP targets by CANONICAL employee name via the shared
    # resolver (manual alias → exact → safe token-subset) + most-recent dedup —
    # the SAME single source of truth used by Set-Targets, the Payout Sheet and
    # the Incentive Audit, so all four agree even when a target is stored under a
    # POS spelling. (Replaces the earlier exact-UPPER-only match, which showed
    # "Not set"/0 for spelling-keyed targets and disagreed with the Payout Sheet.)
    from helpers.salesperson_match import build_target_maps
    _pr_target_rows = await db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0}).to_list(None)
    _pr_sales_t, _pr_gp_t, _pr_best_docs = await build_target_maps(db, _pr_target_rows)
    target_by_name: dict = dict(_pr_gp_t)

    # v213.240 — Per-salesperson INCENTIVE, computed identically to /performance
    # (Set-Targets, the source of truth): sales-target-preferred achievement else
    # GP, fed to calc_incentive with the FULL setting (so the eligibility floor +
    # 75/20/5 split fire). Surfaced so directors see each person's 75% take-home
    # and a branch total; HR/global roles additionally see the 20%/5% pool split.
    _inc_setting = await get_incentive_setting()
    # Reuse the shared canonical target maps built above (identical to the Payout
    # Sheet / Set-Targets), so Performance Review's per-person incentive matches.
    _inc_sales_t: dict = dict(_pr_sales_t)
    _inc_gp_t: dict = dict(_pr_gp_t)

    # Branch scope
    allowed_branches: Optional[set] = None
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_branches = set(allowed)

    _CAT_MAP = {"GJW": "gold", "GCGB": "coins", "DJW": "diamond"}
    # pt.358 — capped bills under review this month, per seller
    from helpers.gp_flags import month_range as _ur_range, under_review_by_salesperson, under_review_for
    _ur_map = await under_review_by_salesperson(*_ur_range(year, month))
    results = []
    for sp_key, s in sp_map.items():
        name = (s.get("sales_person") or sp_key).strip()
        name_up = name.upper()
        if name_up in blocked_names:
            continue  # HO / director / non-sales — hidden from target grids (matches /performance)
        gp = s["total_profit"]
        sales = s["total_sales"]
        net_sales = s.get("total_net", 0) or 0
        # v213.177 — ONE row per person under their CURRENT store. GP is their TOTAL
        # across every till (achievement & incentive use the total), matched to their
        # single per-person target. `per_branch` carries the sale-location split so a
        # recently-transferred seller's pre-transfer GP is still visible per branch.
        target = target_by_name.get(name_up, 0.0)
        ach_pct = round((gp / target) * 100, 1) if target else None
        # v213.247 — overall GP% divides by NET (before VAT), consistent with the
        # per-category GP% below (2026-06 user request, option A).
        gp_pct = round((gp / net_sales) * 100, 2) if net_sales else 0.0

        # 3-month sparkline + prev-month delta from the shared history map. The
        # newest point mirrors THIS row's headline figures exactly; the earlier
        # points show the trend. `_prev` = the month before this one.
        _hist = list(history_map.get(name_up) or [])
        if _hist:
            _hist[-1] = {**_hist[-1], "bills": s["total_bills"], "gp_pct": gp_pct, "returns": int(s.get("return_bills", 0))}
        _prev = _hist[-2] if len(_hist) >= 2 else None

        if target == 0:
            status = "no_target"
        elif ach_pct >= 95:
            status = "hit"
        elif ach_pct >= 70:
            status = "nearly"
        else:
            status = "missed"

        # Category split (gold/coins/diamond/other) from the shared categories map.
        # Surface BOTH the NET amount (VAT-excluded — the "Turnover NET" the Sales
        # Dashboard reports) as the primary figure AND the GROSS sales_amount
        # (VAT-inclusive) as a secondary line, plus per-category bill counts and
        # gross weight (gold/coins). GP% is computed on the NET base (before VAT)
        # per the 2026-06 user request, so it reflects the true margin on net sales.
        by_cat: dict = {}
        for at, c in (s.get("categories") or {}).items():
            ck = _CAT_MAP.get((at or "").upper(), "other")
            agg = by_cat.setdefault(ck, {"net": 0.0, "gross": 0.0, "gp": 0.0, "bills": 0, "gross_wt": 0.0, "pcs": 0})
            agg["net"] += float(c.get("net_amount") or 0)
            agg["gross"] += float(c.get("sales_amount") or 0)
            agg["gp"] += float(c.get("profit") or 0)
            agg["bills"] += int(c.get("bills") or 0)
            agg["gross_wt"] += float(c.get("gross_wt") or 0)
            agg["pcs"] += int(c.get("pcs") or 0)
        cats = []
        for ck in ("gold", "coins", "diamond", "other"):
            c = by_cat.get(ck)
            if not c or (c["net"] == 0 and c["gross"] == 0 and c["gp"] == 0):
                continue
            cats.append({
                "category": ck,
                "net": round(c["net"], 2),
                "sales": round(c["net"], 2),        # primary = NET (kept as `sales` for back-compat)
                "gross": round(c["gross"], 2),      # VAT-inclusive
                "gp": round(c["gp"], 2),
                "gp_pct": round((c["gp"] / c["net"]) * 100, 2) if c["net"] else 0.0,
                "bills": int(c["bills"]),
                "pieces": int(c["pcs"]),
                "gross_wt": round(c["gross_wt"], 3) if ck in ("gold", "coins") else 0.0,
            })

        # Incentive (same achievement basis as /performance: sales-target first, else GP)
        if _inc_sales_t.get(name_up, 0) > 0:
            _inc_ach = sales / _inc_sales_t[name_up] * 100
        elif _inc_gp_t.get(name_up, 0) > 0:
            _inc_ach = gp / _inc_gp_t[name_up] * 100 if _inc_gp_t[name_up] else 0
        else:
            _inc_ach = 0
        _inc = calc_incentive(_inc_ach, s, _inc_setting)

        results.append({
            "salesperson": name,
            "branch": s["branch"],
            "hr_branch": s.get("hr_branch", ""),
            "branch_mismatch": s.get("branch_mismatch", False),
            "per_branch": s.get("per_branch", []),
            "sales": round(sales, 2),
            "net_sales": round(s.get("total_net", 0), 2),
            "pieces": int(s.get("total_pieces", 0)),
            "gp_target": round(target, 2),
            "gap": round(gp - target, 2) if target else 0.0,
            "achievement_pct": ach_pct,
            "gp": round(gp, 2),
            "true_gp": round(s.get("true_profit", gp), 2),
            "promo_adjustment": round(s.get("promo_adjustment", 0), 2),
            "under_review_count": under_review_for(_ur_map, name)["count"],
            "under_review_gp": under_review_for(_ur_map, name)["excluded_gp"],
            "gp_pct": gp_pct,
            "bill_count": s["total_bills"],
            "return_count": int(s.get("return_bills", 0)),
            "sale_bill_count": int(s.get("sale_bills", s["total_bills"])),
            "full_return_count": int(s.get("full_return_bills", 0)),
            "prev_month": {"year": _prev["year"], "month": _prev["month"]} if _prev else {"year": _py, "month": _pm},
            "prev_bill_count": _prev["bills"] if _prev else None,
            "prev_gp_pct": _prev["gp_pct"] if _prev else None,
            "prev_return_count": _prev.get("returns") if _prev else None,
            "history": _hist,
            "status": status,
            "categories": cats,
            "incentive": {
                "gross_incentive": round(float(_inc.get("gross_incentive") or 0), 2),
                "total_incentive": round(float(_inc.get("total_incentive") or 0), 2),  # 75% take-home
                "store_pool_contribution": round(float(_inc.get("store_pool_contribution") or 0), 2),
                "ho_pool_contribution": round(float(_inc.get("ho_pool_contribution") or 0), 2),
                "store_pool_pct": float(_inc.get("store_pool_pct") or 0),
                "ho_pool_pct": float(_inc.get("ho_pool_pct") or 0),
                "min_eligibility_pct": float(_inc.get("min_eligibility_pct") or 0),
                "eligible": bool(_inc.get("eligible")),
                "components": {
                    "gold": round(float(_inc.get("gold_incentive") or 0), 2),
                    "gold_gp_part": round(float(_inc.get("gold_incentive_gp_part") or 0), 2),
                    "gold_weight_part": round(float(_inc.get("gold_incentive_weight_part") or 0), 2),
                    "diamond": round(float(_inc.get("diamond_incentive") or 0), 2),
                    "precious": round(float(_inc.get("precious_incentive") or 0), 2),
                    "uncut": round(float(_inc.get("uncut_incentive") or 0), 2),
                    "bills": round(float(_inc.get("bills_incentive") or 0), 2),
                    "pieces": round(float(_inc.get("pieces_incentive") or 0), 2),
                },
            },
        })

    results.sort(key=lambda x: (x["achievement_pct"] or 0), reverse=True)

    # v213.157 — Surface GP targets that did NOT match any salesperson in the
    # month's sales (e.g. a name-spelling mismatch between the HR target and the
    # POS sales_person). These targets are otherwise invisible on this screen,
    # so the user can fix the spelling via the Salesperson Linking tool. Scoped
    # to the viewer's allowed branches so directors don't see other branches'.
    sales_names = {(s.get("sales_person") or k).upper().strip() for k, s in sp_map.items()}
    unmatched_targets = []
    for nm, t in _pr_best_docs.items():
        if nm in sales_names:
            continue
        if float(t.get("gp_target_amount") or 0) <= 0:
            continue
        t_branch = normalize_branch(t.get("branch") or "")
        if allowed_branches is not None and (not t_branch or t_branch not in allowed_branches):
            continue
        unmatched_targets.append({
            "employee_name": t.get("employee_name") or nm,
            "branch": t.get("branch") or "",
            "gp_target": round(float(t.get("gp_target_amount") or 0), 2),
        })
    unmatched_targets.sort(key=lambda x: x["gp_target"], reverse=True)

    # Headline summary
    hits = sum(1 for r in results if r["status"] == "hit")
    nearly = sum(1 for r in results if r["status"] == "nearly")
    missed = sum(1 for r in results if r["status"] == "missed")
    no_t = sum(1 for r in results if r["status"] == "no_target")
    total_sales = sum(r["sales"] for r in results)
    total_target = sum(r["gp_target"] for r in results)
    total_gp = sum(r["gp"] for r in results)

    # Incentive roll-ups: grand totals + per-branch (75% take-home + 20/5 pools).
    total_incentive = round(sum(r["incentive"]["total_incentive"] for r in results), 2)
    total_store_pool = round(sum(r["incentive"]["store_pool_contribution"] for r in results), 2)
    total_ho_pool = round(sum(r["incentive"]["ho_pool_contribution"] for r in results), 2)
    total_gross_incentive = round(sum(r["incentive"]["gross_incentive"] for r in results), 2)
    branch_incentives: dict = {}
    for r in results:
        bi = branch_incentives.setdefault(
            r["branch"], {"total_incentive": 0.0, "store_pool": 0.0, "ho_pool": 0.0, "gross": 0.0, "promo": 0.0, "count": 0}
        )
        bi["total_incentive"] += r["incentive"]["total_incentive"]
        bi["store_pool"] += r["incentive"]["store_pool_contribution"]
        bi["ho_pool"] += r["incentive"]["ho_pool_contribution"]
        bi["gross"] += r["incentive"]["gross_incentive"]
        bi["promo"] += r.get("promo_adjustment") or 0
        bi["count"] += 1
    for b in branch_incentives.values():
        for k in ("total_incentive", "store_pool", "ho_pool", "gross", "promo"):
            b[k] = round(b[k], 2)

    # Feature: Promo Cost by Store — per SALE-LOCATION branch via the SAME
    # per-line delta (incentive GP − true store GP) as /targets/promo-pieces, so
    # tapping a store total reveals the exact pieces that sum to it. Grand total
    # equals summary.total_promo_added_back.
    from helpers.incentive_exempt import get_exempt_barcodes as _geb, get_zero_making_threshold as _gzt, get_returned_barcodes as _grb
    _pf = f"{year:04d}-{month:02d}-01"
    _pt = f"{year:04d}-{month:02d}-31"
    _ret_pb = await _grb(_pf, _pt)
    _pmatch: dict = {"date": {"$gte": _pf, "$lte": _pt}}
    _allowed_pb = await get_user_allowed_branches(db, employee_id) if employee_id else None
    if _allowed_pb is not None:
        _pmatch["branch"] = {"$in": list(_allowed_pb)}
    _promo_pipeline = [
        {"$match": _pmatch},
        {"$addFields": {"_promo": {"$subtract": [build_incentive_gp_expr(await _geb(), await _gzt(), _ret_pb), SAFE_GP_EXPR]}}},
        {"$match": {"_promo": {"$gt": 0.01}}},
        {"$group": {"_id": "$branch", "promo": {"$sum": "$_promo"}, "count": {"$sum": 1}}},
        {"$sort": {"promo": -1}},
    ]
    promo_by_branch = []
    async for _pr in db[SALES_COL].aggregate(_promo_pipeline):
        promo_by_branch.append({"branch": _pr["_id"] or "—", "promo": round(_pr["promo"], 2), "count": _pr["count"]})

    _payload = {
        "year": year,
        "month": month,
        "metric": "gp",  # achievement is now driven by GP, not sales
        "summary": {
            "salesperson_count": len(results),
            "hit_count": hits,
            "nearly_count": nearly,
            "missed_count": missed,
            "no_target_count": no_t,
            "total_sales": round(total_sales, 2),
            "total_gp_target": round(total_target, 2),
            "total_gp": round(total_gp, 2),
            "total_achievement_pct": round((total_gp / total_target) * 100, 1) if total_target else None,
            "total_gp_pct": round((total_gp / total_sales) * 100, 2) if total_sales else 0.0,
            "unmatched_target_count": len(unmatched_targets),
            "total_incentive": total_incentive,
            "total_store_pool": total_store_pool,
            "total_ho_pool": total_ho_pool,
            "total_gross_incentive": total_gross_incentive,
            "total_promo_added_back": round(sum((r.get("promo_adjustment") or 0) for r in results), 2),
        },
        "rows": results,
        "store_cards": store_cards,
        "branch_incentives": branch_incentives,
        "promo_by_branch": promo_by_branch,
        "unmatched_targets": unmatched_targets,
    }
    _PR_CACHE[_ck] = (_now, _payload)
    return _payload


@router.get("/targets/promo-pieces")
async def get_promo_pieces(
    year: int = Query(...),
    month: int = Query(...),
    branch: str = Query(...),
    employee_id: Optional[str] = Query(None),
):
    """Feature: Promo Store Drilldown — the exact pieces at a store whose making/
    stone cost was added back into incentive GP (zero-making promo). Computed as
    the per-line delta (incentive GP − true store GP), so it decomposes exactly
    into the store's `promo_by_branch` total."""
    from helpers.incentive_exempt import get_exempt_barcodes, get_zero_making_threshold, get_returned_barcodes
    exempt = await get_exempt_barcodes()
    thr = await get_zero_making_threshold()
    from_date = f"{year:04d}-{month:02d}-01"
    to_date = f"{year:04d}-{month:02d}-31"
    ret_bc = await get_returned_barcodes(from_date, to_date)
    inc_expr = build_incentive_gp_expr(exempt, thr, ret_bc)
    pipeline = [
        {"$match": {"date": {"$gte": from_date, "$lte": to_date}, "branch": branch}},
        {"$addFields": {"_promo": {"$subtract": [inc_expr, SAFE_GP_EXPR]}, "_true_gp": SAFE_GP_EXPR, "_inc_gp": inc_expr}},
        {"$match": {"_promo": {"$gt": 0.01}}},
        {"$project": {
            "_id": 0, "barcode": 1, "product": 1, "article_type": 1, "sales_person": 1, "invoice_no": 1,
            "date": 1, "net_amount": 1, "making_cost": 1, "stone_cost": 1,
            "making_amount": 1, "collected_making": 1, "pcs": 1, "promo": "$_promo",
            "true_gp": {"$round": ["$_true_gp", 2]}, "incentive_gp": {"$round": ["$_inc_gp", 2]},
        }},
        {"$sort": {"promo": -1}},
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    exempt_set = set(exempt or [])
    for r in rows:
        r["promo"] = round(float(r.get("promo") or 0), 2)
        ma = float(r.get("making_amount") or 0)
        cm = float(r.get("collected_making") or 0)
        r["making_discount_pct"] = round((ma - cm) / ma * 100, 1) if ma else None
        r["source"] = "manual" if (r.get("barcode") or "").strip() in exempt_set else "auto"
    return {
        "branch": branch, "year": year, "month": month,
        "count": len(rows),
        "total_promo": round(sum(r["promo"] for r in rows), 2),
        "pieces": rows,
    }


@router.get("/targets/returns")
async def get_salesperson_returns(
    year: int = Query(...),
    month: int = Query(...),
    salesperson: str = Query(...),
    employee_id: Optional[str] = Query(None),
):
    """Feature: Returns Reason Peek — the exact sales-return bills for one
    salesperson in the month, grouped by invoice (newest first), so a director
    can tap the returns badge and see precisely what was returned."""
    from helpers.salesperson_match import resolve_salesperson_codes
    from_date = f"{year:04d}-{month:02d}-01"
    to_date = f"{year:04d}-{month:02d}-31"
    target = " ".join((salesperson or "").strip().upper().split())

    rows = await db[SALES_COL].find(
        {"date": {"$gte": from_date, "$lte": to_date}, "is_return": True},
        {"_id": 0, "sales_person": 1, "invoice_no": 1, "date": 1, "net_amount": 1,
         "sales_amount": 1, "article_type": 1, "product": 1, "pcs": 1, "branch": 1},
    ).to_list(None)

    distinct_sp = list({(r.get("sales_person") or "").strip() for r in rows if (r.get("sales_person") or "").strip()})
    resolved = await resolve_salesperson_codes(db, distinct_sp) if distinct_sp else {}
    alias_to_name = {}
    for _sn, _info in resolved.items():
        _cn = (_info.get("name") or "").strip().upper()
        if _cn:
            alias_to_name[" ".join(_sn.upper().split())] = _cn

    by_invoice: dict = {}
    for r in rows:
        sp = (r.get("sales_person") or "").strip()
        canon = " ".join((alias_to_name.get(" ".join(sp.upper().split())) or sp.upper()).split())
        if canon != target:
            continue
        inv = r.get("invoice_no") or "—"
        cell = by_invoice.setdefault(inv, {
            "invoice_no": inv, "date": r.get("date") or "", "branch": r.get("branch") or "",
            "amount": 0.0, "pieces": 0, "items": [],
        })
        amt = float(r.get("net_amount") or 0)
        cell["amount"] += amt
        cell["pieces"] += int(r.get("pcs") or 0)
        cell["items"].append({
            "article_type": r.get("article_type") or "",
            "product": r.get("product") or "",
            "amount": round(amt, 2),
            "pcs": int(r.get("pcs") or 0),
        })
    out = sorted(by_invoice.values(), key=lambda x: x["date"], reverse=True)
    for c in out:
        c["amount"] = round(c["amount"], 2)
    return {
        "salesperson": salesperson,
        "year": year, "month": month,
        "return_count": len(out),
        "total_amount": round(sum(c["amount"] for c in out), 2),
        "returns": out,
    }


@router.get("/targets/salesperson-history")
async def get_salesperson_history(
    year: int = Query(...),
    month: int = Query(...),
    salesperson: str = Query(...),
    months: int = Query(6),
    employee_id: Optional[str] = Query(None),
):
    """Feature: Trend on Sparkline Tap — fuller N-month (default 6) net-bills +
    net-GP% history for one salesperson. pt.220 — scoped to this person's raw
    sales_person spellings so it responds in <2s (was ~34s computing all staff)."""
    months = max(2, min(months, 12))
    target = " ".join((salesperson or "").strip().upper().split())
    from helpers.salesperson_match import resolve_salesperson_codes

    # window bounds (mirror aggregate_month_history)
    y, m = year, month
    yms = []
    for _ in range(months):
        yms.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    fy, fm = yms[-1]
    from_date = f"{fy:04d}-{fm:02d}-01"
    to_date = f"{year:04d}-{month:02d}-31"

    # Resolve which raw sales_person spellings in the window map to this person,
    # then aggregate ONLY those.
    distinct_sp = [s for s in await db[SALES_COL].distinct(
        "sales_person", {"date": {"$gte": from_date, "$lte": to_date}}) if s and str(s).strip()]
    resolved = await resolve_salesperson_codes(db, distinct_sp)

    def _canon(raw):
        info = resolved.get(raw) or resolved.get(str(raw).strip())
        nm = (info.get("name") if info else "") or raw
        return " ".join(str(nm).strip().upper().split())

    only = [s for s in distinct_sp if _canon(s) == target]
    if not only:
        return {"salesperson": salesperson, "year": year, "month": month, "months": months, "history": []}

    hist_map, _ = await aggregate_month_history(year, month, months_back=months, only_sales_persons=only)
    hist = hist_map.get(target) or (list(hist_map.values())[0] if len(hist_map) == 1 else [])
    return {"salesperson": salesperson, "year": year, "month": month, "months": months, "history": hist}


# ============ INCENTIVE CALCULATION ============


