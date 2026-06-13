"""Data Hygiene — surfaces data-integrity issues for Super Admins.

Built 2026-06-13 after leftover automated-test data (junk branches ALBARSHA /
HEADOFFICE + 9 `TEST_IMP_*` users) silently polluted the live DB and showed up as
"duplicate branches". Rather than the user spotting these by eye, this endpoint scans
the core collections and reports:

  - duplicate / unused branches (shared approvers, name look-alikes, zero staff)
  - branches missing a Manager and/or Director
  - employees with no branch (blank) or pointing at a non-existent branch (orphaned)
  - branch code != display-name (BR005-style mismatch that mis-groups dashboards)
  - leftover TEST data (TEST_* users / TEST_ draft forms)

Read-only report at GET /api/admin/data-hygiene. A guarded POST cleanup removes the
clearly-test rows only (TEST_IMP_* users + TEST_ draft forms).
"""
from __future__ import annotations

import re
import logging
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["Admin / Data Hygiene"])

_HEAD_OFFICE_ALIASES = {"HO", "HEADOFFICE", "HEAD OFFICE", "HEAD-OFFICE"}
_TEST_USER_RE = {"$regex": r"^TEST", "$options": "i"}


def _gst_now() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST")


def _norm(name: str) -> str:
    """Uppercase + strip non-alphanumerics for look-alike comparison."""
    return re.sub(r"[^A-Z0-9]", "", (name or "").upper())


def _alt_norm(name: str) -> str:
    """Drop a leading 'AL' so 'AL BARSHA' collapses onto 'BARSHA'."""
    s = _norm(name)
    if s.startswith("AL") and len(s) > 4:
        return s[2:]
    return s


def _issue(key, label, severity, items, hint):
    return {"key": key, "label": label, "severity": severity,
            "count": len(items), "items": items, "hint": hint}


@router.get("/data-hygiene")
async def data_hygiene_report() -> dict:
    """Scan core collections and return a structured list of data issues."""
    # ---- load branches (single source of truth) ----
    branches = []
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = m.get("metadata") or {}
        branches.append({
            "name": m.get("value"),
            "code": meta.get("branch_id"),
            "manager_id": meta.get("manager_id"),
            "director_id": meta.get("director_id"),
        })
    branch_names = {(_norm(b["name"])) for b in branches if b.get("name")}
    valid_branch_values = {(b["name"] or "").upper() for b in branches if b.get("name")}

    # ---- employees per branch (cheap aggregate) ----
    counts: dict[str, int] = {}
    async for r in db.users.aggregate([
        {"$match": {"is_active": {"$ne": False}}},
        {"$group": {"_id": "$branch_id", "n": {"$sum": 1}}},
    ]):
        counts[(r["_id"] or "").upper() if r["_id"] else None] = r["n"]

    # ================= CHECKS =================
    issues = []

    # 1) branches missing manager / director
    no_mgr = [b["name"] for b in branches if not b.get("manager_id")]
    no_dir = [b["name"] for b in branches if not b.get("director_id")]
    if no_mgr:
        issues.append(_issue("branches_missing_manager", "Branches with no Manager assigned",
                             "warning", no_mgr, "Assign a Manager in Branch Management → Assign Branch Approvers."))
    if no_dir:
        issues.append(_issue("branches_missing_director", "Branches with no Director assigned",
                             "warning", no_dir, "Assign a Director in Branch Management → Assign Branch Approvers."))

    # 2) branch code != display name (BR005-style)
    mismatched = [{"name": b["name"], "code": b["code"]}
                  for b in branches if (b.get("name") or "").upper() != (b.get("code") or "").upper()]
    if mismatched:
        issues.append(_issue("branch_code_name_mismatch", "Branch code does not match its display name",
                             "error", mismatched,
                             "The internal code should equal the store name, otherwise transfers save the raw code and dashboards mis-group staff."))

    # 3) duplicate / unused branches (name look-alikes only; sharing a manager
    #    across two real nearby stores is normal and must NOT be flagged)
    dup_items = []
    seen_pairs = set()
    for i, b1 in enumerate(branches):
        for b2 in branches[i + 1:]:
            n1, n2 = _norm(b1["name"]), _norm(b2["name"])
            a1, a2 = _alt_norm(b1["name"]), _alt_norm(b2["name"])
            same_alias = ({n1, n2} <= {_norm(x) for x in _HEAD_OFFICE_ALIASES})
            look_alike = (a1 and a1 == a2) or same_alias
            if look_alike:
                pair = tuple(sorted([b1["name"], b2["name"]]))
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    dup_items.append({"a": b1["name"], "b": b2["name"], "reason": "look-alike name"})
    # empty (zero active staff) branches — likely unused/duplicate
    empty = [b["name"] for b in branches if counts.get((b["name"] or "").upper(), 0) == 0]
    if dup_items:
        issues.append(_issue("duplicate_branches", "Possible duplicate branches",
                             "warning", dup_items,
                             "If these are the same store, merge one into the other (move its staff) then delete the duplicate."))
    if empty:
        issues.append(_issue("empty_branches", "Branches with zero active employees",
                             "info", empty, "Unused branches can be removed, or staff assigned to them."))

    # 4) blank-branch employees (active, no branch)
    blank = []
    async for u in db.users.find(
        {"is_active": {"$ne": False},
         "$or": [{"branch_id": None}, {"branch_id": ""}, {"branch_id": {"$exists": False}}]},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1},
    ):
        blank.append({"employee_id": u.get("employee_id"), "name": u.get("name"), "role": u.get("role")})
    if blank:
        issues.append(_issue("blank_branch_employees", "Active employees with no branch",
                             "error", blank, "Assign each a branch in Employee Management, otherwise they vanish from branch dashboards."))

    # 5) orphaned employees (branch_id not a real branch)
    orphan = []
    async for u in db.users.find(
        {"is_active": {"$ne": False}, "branch_id": {"$nin": [None, ""]}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1},
    ):
        bid = (u.get("branch_id") or "").upper()
        if bid and bid not in valid_branch_values:
            orphan.append({"employee_id": u.get("employee_id"), "name": u.get("name"),
                           "role": u.get("role"), "branch_id": u.get("branch_id")})
    if orphan:
        issues.append(_issue("orphaned_employees", "Employees pointing to a branch that no longer exists",
                             "error", orphan, "Reassign them to a valid branch (their old branch was renamed or deleted)."))

    # 6) leftover TEST data
    test_users = []
    async for u in db.users.find(
        {"$or": [{"employee_id": _TEST_USER_RE}, {"name": {"$regex": r"^Test ", "$options": "i"}}]},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1},
    ):
        test_users.append({"employee_id": u.get("employee_id"), "name": u.get("name"),
                           "role": u.get("role"), "branch_id": u.get("branch_id")})
    test_forms_count = await db.forms.count_documents({"title": {"$regex": r"^TEST_"}, "status": "draft"})
    test_items = test_users + ([{"name": f"{test_forms_count} draft form(s) titled TEST_*"}] if test_forms_count else [])
    if test_items:
        issues.append(_issue("leftover_test_data", "Leftover test data (auto-test artifacts)",
                             "warning", test_items,
                             "Safe to remove — these were created by automated tests, not real staff. Use 'Clean test data'."))

    severity_rank = {"error": 0, "warning": 1, "info": 2}
    issues.sort(key=lambda x: severity_rank.get(x["severity"], 3))
    total = sum(i["count"] for i in issues)

    return {
        "generated_at": _gst_now(),
        "healthy": total == 0,
        "total_issues": total,
        "branch_count": len(branches),
        "issues": issues,
    }


class CleanupRequest(BaseModel):
    confirm: bool = False


@router.post("/data-hygiene/cleanup-test-data")
async def cleanup_test_data(body: CleanupRequest) -> dict:
    """Remove clearly-test rows only: TEST_IMP_* users and TEST_ draft forms.

    Intentionally narrow (TEST_IMP_ prefix + TEST_ draft forms) so real data is never
    touched. Requires `confirm: true`.
    """
    if not body.confirm:
        return {"ok": False, "message": "Set confirm=true to run cleanup."}

    test_user_ids = [u["employee_id"] async for u in db.users.find(
        {"employee_id": {"$regex": r"^TEST_IMP", "$options": "i"}}, {"_id": 0, "employee_id": 1})]
    u_res = await db.users.delete_many({"employee_id": {"$in": test_user_ids}})

    form_q = {"title": {"$regex": r"^TEST_"}, "status": "draft"}
    form_ids = [f["form_id"] async for f in db.forms.find(form_q, {"_id": 0, "form_id": 1})]
    f_res = await db.forms.delete_many(form_q)
    await db.form_assignments.delete_many({"form_id": {"$in": form_ids}})
    await db.form_responses.delete_many({"form_id": {"$in": form_ids}})

    logger.info(f"[data-hygiene] cleanup removed {u_res.deleted_count} test users, {f_res.deleted_count} test forms")
    return {
        "ok": True,
        "deleted_test_users": u_res.deleted_count,
        "deleted_test_forms": f_res.deleted_count,
        "message": f"Removed {u_res.deleted_count} test user(s) and {f_res.deleted_count} test form(s).",
    }
