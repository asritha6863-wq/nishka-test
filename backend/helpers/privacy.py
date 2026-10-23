"""Privacy allow-lists (pt.288).

Who may open a full employee record, see the company-wide "Security today"
card, open Compare Branches, and review the whole-company Security Log.
Everyone else gets the directory view (name · designation · department · store)
or their own store(s) only.
"""
from typing import Optional

from helpers.permissions import is_full_access

FULL_PROFILE_VIEWER_IDS = {"007", "110"}            # 007 owner · 110 JIJI (HR)
SECURITY_TODAY_VIEWER_IDS = {"007", "110"}
BRANCH_COMPARE_IDS = {"007", "107"}                 # 107 THARIQUE
BRANCH_COMPARE_ROLES = {"chairman", "superadmin"}
SECURITY_LOG_FULL_IDS = {"007", "110"}
SECURITY_LOG_FULL_ROLES = {"superadmin", "chairman", "md"}
_HO_NAMES = {"HO", "HEAD OFFICE"}

DIRECTORY_FIELDS = {
    "id", "employee_id", "name", "first_name", "middle_name", "last_name", "display_name",
    "role", "designation", "department", "division", "section", "grade", "shift", "work_schedule",
    "branch_id", "assigned_branches", "portal_branches", "crm_branches", "crm_view_all", "can_view_all_branches",
    "manager_id", "director_id", "hod_id", "reviewer_1", "reviewer_2", "reviewer_3",
    "is_active", "status", "is_admin", "portal_access", "profile_picture",
    "date_of_joining", "confirmed_date", "probation_end_date", "probation_months", "years_of_service", "years_service",
    "employment_type", "employment_category", "gender", "nationality", "languages", "skills", "certifications",
    "always_include_in_targets", "exclude_from_targets", "allow_mobile_checkin", "created_at", "updated_at", "deactivated_at",
}


def _role(a: Optional[dict]) -> str:
    return str((a or {}).get("role") or "").strip().lower()


def _eid(a: Optional[dict]) -> str:
    return str((a or {}).get("employee_id") or "")


def _is_super(a: Optional[dict]) -> bool:
    return bool(a) and is_full_access(_eid(a), _role(a))


def can_view_full_profile(actor: Optional[dict], target_id: Optional[str] = None) -> bool:
    if not actor:
        return False
    if target_id and _eid(actor) == str(target_id):
        return True
    return _is_super(actor) or _eid(actor) in FULL_PROFILE_VIEWER_IDS


async def can_view_full_profile_async(actor: Optional[dict], target_id: Optional[str] = None) -> bool:
    """pt.412 — the allow-list OR Permission Center 'Employees (HR & Team) → Edit' (editing needs the full form)."""
    if can_view_full_profile(actor, target_id):
        return True
    if not actor:
        return False
    from helpers.permissions import verify_permission
    return await verify_permission(_eid(actor), "employees", "update")


def can_view_security_today(actor: Optional[dict]) -> bool:
    return bool(actor) and (_is_super(actor) or _eid(actor) in SECURITY_TODAY_VIEWER_IDS)


def can_compare_branches(actor: Optional[dict]) -> bool:
    return bool(actor) and (_is_super(actor) or _eid(actor) in BRANCH_COMPARE_IDS or _role(actor) in BRANCH_COMPARE_ROLES)


def has_full_security_log(actor: Optional[dict]) -> bool:
    return bool(actor) and (_is_super(actor) or _eid(actor) in SECURITY_LOG_FULL_IDS or _role(actor) in SECURITY_LOG_FULL_ROLES)


def scoped_branches(user: Optional[dict]) -> list:
    """Store(s) a store head / manager is responsible for (HO never counts)."""
    if not user:
        return []
    raw = [user.get("branch_id")] + list(user.get("assigned_branches") or [])
    return sorted({str(b).strip().upper() for b in raw if b and str(b).strip().upper() not in _HO_NAMES})


def scrub_profile(doc: Optional[dict]) -> Optional[dict]:
    """Directory view of an employee record — only org/role fields survive."""
    if not doc:
        return doc
    out = {k: v for k, v in doc.items() if k in DIRECTORY_FIELDS}
    out["restricted"] = True
    return out
