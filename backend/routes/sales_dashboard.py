"""
Sales Dashboard API - Role-based sales performance dashboard.
Connects uploaded sales data (sales_invoices) with targets and incentive slabs.
Each role sees a personalized view based on configurable visibility permissions.
"""
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from typing import Optional, List, Dict
from datetime import datetime, timezone, timedelta
from io import StringIO
import csv
import uuid
import asyncio
import logging

from database import db

router = APIRouter(prefix="/api/sales-dashboard", tags=["Sales Dashboard"])
logger = logging.getLogger(__name__)

SALES_COL = "sales_invoices"
TARGETS_COL = "branch_sales_targets"
EMP_TARGETS_COL = "employee_sales_targets"
INCENTIVE_COL = "incentive_settings"
VISIBILITY_COL = "sales_visibility_settings"

# ⚠️ Excel "Profit" column is unreliable for Gold (some rows have profit values
# 100s× the net amount due to bad Excel formulas). Always recompute Gold GP from
# `(collected_making − making_cost) + (stone_collected − stone_cost)` on the fly.
# Diamond/Studded keep the raw profit column (more reliable for those types).
# GP expression — single source of truth, see helpers/gp_expr.py
from helpers.gp_expr import SAFE_GP_EXPR

DEFAULT_TARGET_SLABS = [
    {"min_achievement": 0, "max_achievement": 59.99, "gold_per_gm": 15, "diamond_pct": 0.50, "precious_pct": 0.50, "uncut_pct": 0.50, "bills_per_bill": 0},
    {"min_achievement": 60, "max_achievement": 79.99, "gold_per_gm": 25, "diamond_pct": 0.75, "precious_pct": 0.75, "uncut_pct": 0.75, "bills_per_bill": 0},
    {"min_achievement": 80, "max_achievement": 99.99, "gold_per_gm": 40, "diamond_pct": 1.00, "precious_pct": 1.00, "uncut_pct": 1.00, "bills_per_bill": 0},
    {"min_achievement": 100, "max_achievement": None, "gold_per_gm": 50, "diamond_pct": 1.25, "precious_pct": 1.25, "uncut_pct": 1.25, "bills_per_bill": 0},
]


# ============ BRANCH TARGETS CRUD ============

@router.post("/targets/branch")
async def set_branch_target(
    branch: str = Query(...),
    month: int = Query(...),
    year: int = Query(...),
    target_amount: float = Query(...),
    created_by: str = Query("SYSTEM")
):
    """Set monthly sales target for a branch."""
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
    for item in data:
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
    return {"success": True, "updated": updated}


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
        allowed = {"director", "coo", "chairman", "md", "superadmin"}
        if actor_role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{actor_role or 'unknown'}' not permitted to set salesperson targets. "
                       f"Required: {sorted(allowed)}"
            )

    # Roles that may edit any branch (HQ-level). Directors are scoped to their
    # PRIMARY branch only — this prevents two directors sharing a branch (e.g.
    # SAMEER + SHINOJ both seeing BARSHA) from accidentally overwriting each
    # other's targets.
    bypass_branch_lock = {"superadmin", "coo", "chairman", "md"}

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
    enforce_lock = actor_role == "director" and actor_primary_key and actor_role not in bypass_branch_lock

    updated = 0
    skipped_locked: List[str] = []
    audit_inserts = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for item in data:
        emp_name = item["employee_name"].upper()
        branch = item["branch"].upper()
        month = item["month"]
        year = item["year"]
        new_sales = float(item.get("target_amount") or 0)
        new_gp = float(item.get("gp_target_amount") or 0) if item.get("gp_target_amount") is not None else None

        # Primary-branch lock: directors can only mutate rows of their primary store.
        if enforce_lock and _canon_branch(branch) != actor_primary_key:
            skipped_locked.append(f"{emp_name} ({branch})")
            continue

        # Read existing for diff
        existing = await db[EMP_TARGETS_COL].find_one(
            {"employee_name": emp_name, "branch": branch, "month": month, "year": year},
            {"_id": 0, "target_amount": 1, "gp_target_amount": 1}
        ) or {}
        old_sales = float(existing.get("target_amount") or 0)
        old_gp = float(existing.get("gp_target_amount") or 0)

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

        await db[EMP_TARGETS_COL].update_one(
            {"employee_name": emp_name, "branch": branch, "month": month, "year": year},
            {"$set": set_doc},
            upsert=True
        )
        updated += 1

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

    if audit_inserts:
        await db.employee_target_audit.insert_many(audit_inserts)

    return {
        "success": True,
        "updated": updated,
        "audit_entries": len(audit_inserts),
        "skipped_locked": skipped_locked,
        "skipped_count": len(skipped_locked),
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
    if employee_name: q["employee_name"] = employee_name.upper()
    if branch: q["branch"] = branch.upper()
    out = []
    async for r in db.employee_target_audit.find(q, {"_id": 0}).sort("changed_at", -1).limit(max(1, min(int(limit), 1000))):
        out.append(r)
    return {"count": len(out), "entries": out}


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
        out[r["_id"]] = {
            "by_id": r.get("changed_by"),
            "by_name": r.get("changed_by_name"),
            "by_role": r.get("changed_by_role"),
            "at": r.get("changed_at"),
            "value": r.get("new_value"),
        }
    return {"year": int(year), "month": int(month), "rows": out}


# ============ Salesperson Sales/GP Target — Excel Template & Bulk Upload ============
# Allows web admins to download a populated Excel template (1 row per
# salesperson currently in `employee_sales_targets` for the selected
# year+month or, if none, every active gold-sales employee), edit the two
# target columns, and re-upload.  The same `/targets/employee/bulk` write-path
# is reused so RBAC scoping and audit logging are preserved.

from fastapi import UploadFile, File, Form
import io
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment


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

    # 2) Add any salesperson seen in `sales_invoices` recently but missing here.
    fallback_pipeline = [
        {"$match": {"sales_person": {"$ne": None, "$ne": ""}}},
        {"$group": {
            "_id": {"name": {"$toUpper": "$sales_person"}, "branch": {"$toUpper": "$branch"}},
        }},
    ]
    if branch:
        fallback_pipeline[0]["$match"]["branch"] = branch.upper()
    async for r in db.sales_invoices.aggregate(fallback_pipeline):
        nm = (r["_id"].get("name") or "").strip()
        br = (r["_id"].get("branch") or "").strip()
        if nm and nm not in existing:
            existing[nm] = {"employee_name": nm, "branch": br, "target_amount": 0, "gp_target_amount": 0}

    # 3) Build workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Salesperson Targets"

    headers = ["employee_name", "branch", "year", "month", "target_amount", "gp_target_amount"]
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
            r.get("employee_name", emp_key),
            r.get("branch", ""),
            int(year),
            int(month),
            float(r.get("target_amount") or 0),
            float(r.get("gp_target_amount") or 0),
        ])

    # Freeze header, set column widths
    ws.freeze_panes = "A2"
    widths = {"A": 32, "B": 14, "C": 8, "D": 8, "E": 18, "F": 18}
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
                       span_cols=6)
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
    file: UploadFile = File(...),
    overwrite: bool = Form(True),
):
    """Bulk-upsert salesperson Sales+GP targets from an Excel file.

    Expected columns (case-insensitive, order-independent):
      employee_name, branch, year, month, target_amount, gp_target_amount
    """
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

    updated = 0
    inserted = 0
    audit_inserts: List[Dict] = []
    errors: List[str] = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=header_row_idx + 1, values_only=True), start=header_row_idx + 1):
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

        key = {"employee_name": name, "branch": br, "year": yy, "month": mo}
        prev = await db.employee_sales_targets.find_one(key, {"_id": 0}) or {}
        prev_sales = float(prev.get("target_amount") or 0)
        prev_gp = float(prev.get("gp_target_amount") or 0)

        if not overwrite and prev:
            continue

        await db.employee_sales_targets.update_one(
            key,
            {"$set": {
                **key,
                "target_amount": sales_t,
                "gp_target_amount": gp_t,
                "updated_at": datetime.now(timezone.utc),
            }, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
            upsert=True,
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

    if audit_inserts:
        await db.employee_target_audit.insert_many(audit_inserts)

    return {
        "success": True,
        "rows_processed": updated + inserted,
        "inserted": inserted,
        "updated": updated,
        "audit_entries": len(audit_inserts),
        "errors": errors,
    }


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
        "$or": [
            {"director_id": {"$exists": False}},
            {"director_id": None},
            {"director_id": ""},
        ],
    }
    unassigned = []
    async for u in db.users.find(
        user_query,
        {"_id": 0, "name": 1, "branch": 1, "branch_id": 1, "assigned_branches": 1, "employee_id": 1, "designation": 1},
    ):
        unassigned.append(u)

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
        for u in unassigned if in_scope(u)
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
    allowed_roles = {"director", "coo", "md", "chairman", "superadmin"}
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


# ============ GP RECONCILIATION CSV EXPORT ============
# Streams a per-row safe-GP breakdown for a branch + month so users can
# verify the dashboard against their Excel without leaving the app.

@router.get("/gp-reconciliation/export")
async def export_gp_reconciliation(
    year: int = Query(...),
    month: int = Query(...),
    branch: Optional[str] = Query(None, description="Filter to a single branch (case-insensitive)"),
    employee_id: Optional[str] = Query(None, description="For director / manager scoping"),
    format: str = Query("csv", regex="^(csv|xlsx)$", description="csv (plain) or xlsx (color-coded)"),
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
        "article_type": 1, "category": 1, "net_amount": 1,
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
        invoice_set: set = set()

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
                invoice_set.add((sp, inv))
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

        # Count distinct invoices per salesperson
        bills_by_sp: Dict[str, int] = defaultdict(int)
        for sp, _inv in invoice_set:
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

    pipeline = [
        {"$match": {"$or": date_clauses, "sales_person": {"$ne": None, "$exists": True, "$ne": ""}}},
        {"$group": {
            "_id": {
                "sp": "$sales_person",
                "branch": "$branch",
                "year": {"$toInt": {"$substr": ["$date", 0, 4]}},
                "month": {"$toInt": {"$substr": ["$date", 5, 2]}},
            },
            "sales": {"$sum": "$net_amount"},
            "gp": {"$sum": SAFE_GP_EXPR},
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
    # branches; admins bypass).
    scope_mode = "global"
    if employee_id:
        from helpers.branch_scope import get_user_allowed_branches, normalize_branch, get_directee_names
        directees = await get_directee_names(db, employee_id)
        if directees:
            # OPTION A — director_id mapping is set up. Only show those salespeople.
            suggestions = [s for s in suggestions if (s.get("salesperson") or "").upper().strip() in directees]
            scope_mode = "director_id"
        else:
            allowed = await get_user_allowed_branches(db, employee_id)
            if allowed is not None:
                allowed_set = set(allowed)
                suggestions = [s for s in suggestions if normalize_branch(s.get("branch")) in allowed_set]
                scope_mode = "branch_fallback"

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
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    date_from = f"{year}-{month:02d}-01"
    date_to = f"{year}-{month:02d}-{last_day}"

    # Aggregate sales by salesperson for the month
    pipeline = [
        {"$match": {"date": {"$gte": date_from, "$lte": date_to}}},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "at": "$article_type"},
            "sales": {"$sum": "$net_amount"},
            "gp": {"$sum": SAFE_GP_EXPR},
            "invoices": {"$addToSet": "$invoice_no"},
        }},
    ]
    by_sp: dict = {}
    async for r in db[SALES_COL].aggregate(pipeline):
        sp = (r["_id"].get("sp") or "").strip()
        if not sp:
            continue
        bucket = by_sp.setdefault(sp, {
            "branch": r["_id"].get("branch") or "",
            "by_cat": {},
            "total_sales": 0.0, "total_gp": 0.0, "bills": set(),
        })
        at = (r["_id"].get("at") or "").upper()
        cat_key = "gold" if at == "GJW" else "coins" if at == "GCGB" else "diamond" if at == "DJW" else "other"
        cat = bucket["by_cat"].setdefault(cat_key, {"sales": 0.0, "gp": 0.0})
        cat["sales"] += float(r.get("sales") or 0)
        cat["gp"] += float(r.get("gp") or 0)
        bucket["total_sales"] += float(r.get("sales") or 0)
        bucket["total_gp"] += float(r.get("gp") or 0)
        bucket["bills"].update(r.get("invoices") or [])

    # Look up monthly GP targets (GP-only — no fallback to legacy sales targets,
    # because sales ≠ GP and would silently misreport achievement %).
    target_map: dict = {}
    async for t in db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0}):
        sp_name = (t.get("employee_name") or "").upper().strip()
        gp_t = t.get("gp_target_amount")
        if gp_t is not None and gp_t > 0:
            target_map[sp_name] = float(gp_t)

    # Branch scope
    allowed_branches: Optional[set] = None
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_branches = set(allowed)

    results = []
    for sp, info in by_sp.items():
        branch_norm = normalize_branch(info["branch"])
        if allowed_branches is not None and branch_norm not in allowed_branches:
            continue
        target = target_map.get(sp.upper().strip(), 0.0)
        # Achievement % is GP-actual vs GP-target (matches the director's chosen metric)
        ach_pct = round((info["total_gp"] / target) * 100, 1) if target else None
        gp_pct = round((info["total_gp"] / info["total_sales"]) * 100, 2) if info["total_sales"] else 0.0

        if target == 0:
            status = "no_target"
        elif ach_pct >= 95:
            status = "hit"
        elif ach_pct >= 70:
            status = "nearly"
        else:
            status = "missed"

        # Category split
        cats = []
        for ck in ("gold", "coins", "diamond", "other"):
            c = info["by_cat"].get(ck, {"sales": 0.0, "gp": 0.0})
            if c["sales"] == 0 and c["gp"] == 0:
                continue
            cats.append({
                "category": ck,
                "sales": round(c["sales"], 2),
                "gp": round(c["gp"], 2),
                "gp_pct": round((c["gp"] / c["sales"]) * 100, 2) if c["sales"] else 0.0,
            })

        results.append({
            "salesperson": sp,
            "branch": info["branch"],
            "sales": round(info["total_sales"], 2),
            "gp_target": round(target, 2),
            "gap": round(info["total_gp"] - target, 2) if target else 0.0,
            "achievement_pct": ach_pct,
            "gp": round(info["total_gp"], 2),
            "gp_pct": gp_pct,
            "bill_count": len(info["bills"]),
            "status": status,
            "categories": cats,
        })

    results.sort(key=lambda x: (x["achievement_pct"] or 0), reverse=True)

    # Headline summary
    hits = sum(1 for r in results if r["status"] == "hit")
    nearly = sum(1 for r in results if r["status"] == "nearly")
    missed = sum(1 for r in results if r["status"] == "missed")
    no_t = sum(1 for r in results if r["status"] == "no_target")
    total_sales = sum(r["sales"] for r in results)
    total_target = sum(r["gp_target"] for r in results)
    total_gp = sum(r["gp"] for r in results)

    return {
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
        },
        "rows": results,
    }


# ============ INCENTIVE CALCULATION ============

async def get_incentive_slabs():
    """Get active incentive slab configuration (slabs only)."""
    setting = await db[INCENTIVE_COL].find_one({}, {"_id": 0})
    if setting and setting.get("target_slabs"):
        return setting["target_slabs"]
    return DEFAULT_TARGET_SLABS


async def get_incentive_setting():
    """Get the FULL active incentive setting doc — includes top-level
    policy fields (eligibility threshold, common-pool split, special-duty
    AED/day, scheme % etc.) that calc_incentive needs for the new 08/05/2026
    structure."""
    setting = await db[INCENTIVE_COL].find_one({}, {"_id": 0})
    if not setting:
        return {"target_slabs": DEFAULT_TARGET_SLABS}
    return setting


def calc_incentive(achievement_pct, sales_data, slabs_or_setting):
    """Calculate incentive based on achievement % and slab rates.

    Accepts either a list of slabs (legacy) or a full setting dict that
    carries the new 08/05/2026 policy fields (min_eligibility_pct,
    common_pool_pct, pool_store_pct, pool_ho_pct). When the setting dict
    is supplied, the new gold_gp_rate / other_gp_rate / pieces_aed math is
    applied. Otherwise we fall back to the legacy gold-per-gm + per-
    category-% formula so older callers keep working.
    """
    # Accept either a raw slab list or a full setting dict.
    if isinstance(slabs_or_setting, dict) and "target_slabs" in slabs_or_setting:
        setting = slabs_or_setting
        slabs = setting.get("target_slabs") or []
    else:
        setting = {}
        slabs = slabs_or_setting or []
    if not slabs:
        slabs = [{
            "min_achievement": 0, "max_achievement": None,
            "gold_fills_per_gm": 0, "diamond_pct": 0, "precious_pct": 0,
            "uncut_pct": 0, "bills_incentive_per_bill": 0,
        }]

    # Eligibility floor — below this, no incentive is paid (08/05/2026 policy).
    min_elig = setting.get("min_eligibility_pct")
    pool_pct_for_floor = setting.get("common_pool_pct") or 0
    if min_elig is not None and achievement_pct < min_elig:
        return {
            "slab_applied": {
                "min_achievement": 0,
                "max_achievement": min_elig,
                "gold_per_gm": 0,
                "gold_fills_per_gm": 0,
                "description": "Not eligible (<{}% GP)".format(min_elig),
            },
            "eligible": False,
            "min_eligibility_pct": min_elig,
            "gold_incentive": 0.0,
            "gold_incentive_gp_part": 0.0,
            "gold_incentive_weight_part": 0.0,
            "diamond_incentive": 0.0,
            "precious_incentive": 0.0,
            "uncut_incentive": 0.0,
            "bills_incentive": 0.0,
            "pieces_incentive": 0.0,
            "gross_incentive": 0.0,
            "direct_to_staff": 0.0,
            "common_pool_contribution": 0.0,
            "common_pool_pct": pool_pct_for_floor,
            "total_incentive": 0.0,
        }

    matched_slab = slabs[0]
    for slab in slabs:
        mn = slab.get("min_achievement", 0)
        mx = slab.get("max_achievement")
        if mx is None:
            if achievement_pct >= mn:
                matched_slab = slab
                break
        elif mn <= achievement_pct <= mx:
            matched_slab = slab
            break

    # Slab-driven rates — new policy fields take precedence when set.
    gold_per_gm = matched_slab.get("gold_per_gm", matched_slab.get("gold_fills_per_gm", 0)) or 0
    diamond_pct = matched_slab.get("diamond_pct", 0) or 0
    precious_pct = matched_slab.get("precious_pct", 0) or 0
    uncut_pct = matched_slab.get("uncut_pct", 0) or 0
    bills_per_bill = matched_slab.get("bills_per_bill", matched_slab.get("bills_incentive_per_bill", 0)) or 0
    # New policy fields
    gold_gp_rate = matched_slab.get("gold_gp_rate", 0) or 0       # % of gold GP
    other_gp_rate = matched_slab.get("other_gp_rate", 0) or 0     # % across non-gold GP
    pieces_aed = matched_slab.get("pieces_aed", 0) or 0           # AED per piece

    # Sales-side inputs.
    gold_wt = sales_data.get("gold_gjw_wt", 0) or 0
    gold_gp_val = sales_data.get("gold_gp", 0) or 0
    diamond_making = sales_data.get("diamond_making", 0) or 0
    precious_making = sales_data.get("precious_making", 0) or 0
    uncut_making = sales_data.get("uncut_making", 0) or 0
    diamond_gp_val = sales_data.get("diamond_gp", diamond_making) or 0
    precious_gp_val = sales_data.get("precious_gp", precious_making) or 0
    uncut_gp_val = sales_data.get("uncut_gp", uncut_making) or 0
    total_bills = sales_data.get("total_bills", 0) or 0
    total_pieces = sales_data.get("total_pieces", 0) or 0

    # === Gold incentive ===
    # The 08/05/2026 policy combines two streams: a % of gold GP (gold_gp_rate)
    # AND a fixed AED-per-gram weight component (gold_per_gm). Either can be
    # zero — legacy settings only use the per-gram component.
    gold_incentive_gp = (gold_gp_val * gold_gp_rate / 100.0) if gold_gp_rate else 0.0
    gold_incentive_wt = gold_wt * gold_per_gm
    gold_incentive = gold_incentive_gp + gold_incentive_wt

    # === Non-gold (diamond/precious/uncut) ===
    # New policy: a SINGLE other_gp_rate applied across diamond+precious+uncut
    # GP. Legacy: separate per-category percentages on the making charge.
    if other_gp_rate:
        other_gp_total = diamond_gp_val + precious_gp_val + uncut_gp_val
        other_incentive = other_gp_total * other_gp_rate / 100.0
        # Allocate proportionally so the breakdown stays informative.
        denom = other_gp_total or 1.0
        diamond_incentive = other_incentive * (diamond_gp_val / denom)
        precious_incentive = other_incentive * (precious_gp_val / denom)
        uncut_incentive = other_incentive * (uncut_gp_val / denom)
    else:
        diamond_incentive = diamond_making * (diamond_pct / 100.0)
        precious_incentive = precious_making * (precious_pct / 100.0)
        uncut_incentive = uncut_making * (uncut_pct / 100.0)

    bills_incentive = total_bills * bills_per_bill
    pieces_incentive = total_pieces * pieces_aed

    # === Gross & pool split ===
    # Floor each component & the gross at 0 so negative GP / returns don't
    # render confusing 'negative incentive' chips on the salesperson tile.
    gold_incentive = max(0.0, gold_incentive)
    diamond_incentive = max(0.0, diamond_incentive)
    precious_incentive = max(0.0, precious_incentive)
    uncut_incentive = max(0.0, uncut_incentive)
    bills_incentive = max(0.0, bills_incentive)
    pieces_incentive = max(0.0, pieces_incentive)
    gross = gold_incentive + diamond_incentive + precious_incentive + uncut_incentive + bills_incentive + pieces_incentive

    # Common-pool contribution — 25% of gross goes to the team pool when the
    # new policy is in force; remainder is the salesperson's direct payout.
    pool_pct = setting.get("common_pool_pct")
    if pool_pct is None:
        pool_pct = 0  # legacy behaviour — no pool
    pool_pct = max(0.0, min(100.0, float(pool_pct)))
    pool_contribution = gross * pool_pct / 100.0
    direct_to_staff = gross - pool_contribution

    return {
        "slab_applied": matched_slab,
        "eligible": True,
        "min_eligibility_pct": min_elig,
        "gold_incentive": round(gold_incentive, 2),
        "gold_incentive_gp_part": round(gold_incentive_gp, 2),
        "gold_incentive_weight_part": round(gold_incentive_wt, 2),
        "diamond_incentive": round(diamond_incentive, 2),
        "precious_incentive": round(precious_incentive, 2),
        "uncut_incentive": round(uncut_incentive, 2),
        "bills_incentive": round(bills_incentive, 2),
        "pieces_incentive": round(pieces_incentive, 2),
        "gross_incentive": round(gross, 2),
        "direct_to_staff": round(direct_to_staff, 2),
        "common_pool_contribution": round(pool_contribution, 2),
        "common_pool_pct": pool_pct,
        # total_incentive kept for backwards compatibility with existing UI —
        # under the new policy it represents the DIRECT payout (after pool).
        "total_incentive": round(direct_to_staff if pool_pct > 0 else gross, 2),
    }


# ============ DASHBOARD API ============

@router.get("/performance")
async def get_performance_dashboard(
    month: int = Query(...),
    year: int = Query(...),
    branch: Optional[str] = Query(None),
    employee_name: Optional[str] = Query(None),
    employee_id: Optional[str] = Query(None, description="For role-based branch scoping"),
):
    """
    Get sales performance data with target achievement and incentive calculation.
    Returns per-salesperson data with targets, actuals, achievement %, and incentives.

    When `employee_id` is supplied, results are scoped to the user's allowed
    branches (directors → assigned_branches; admins → all).
    """
    # Build date range for the month
    from_date = f"{year}-{month:02d}-01"
    if month == 12:
        to_date = f"{year + 1}-01-01"
    else:
        to_date = f"{year}-{month + 1:02d}-01"
    # Use day before next month start
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    to_date = f"{year}-{month:02d}-{last_day}"

    # Resolve branch scope from employee_id (if provided)
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    allowed_branches: Optional[set] = None
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_branches = set(allowed)

    # Get actual sales from sales_invoices (includes returns — negative amounts net out)
    match_filter = {
        "date": {"$gte": from_date, "$lte": to_date}
    }
    if branch:
        match_filter["branch"] = branch.upper()
    if employee_name:
        match_filter["sales_person"] = employee_name.upper()

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "cat": "$article_type"},
            "invoices": {"$addToSet": "$invoice_no"},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_wt": {"$sum": "$net_wt"},
            "sales_amount": {"$sum": "$sales_amount"},
            "net_amount": {"$sum": "$net_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "profit": {"$sum": SAFE_GP_EXPR}
        }}
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Resolve directee filter (Option A) once per request
    from helpers.branch_scope import get_directee_names as _gd, normalize_branch as _nbr2
    directees: set = set()
    if employee_id:
        directees = await _gd(db, employee_id)

    # Build per-salesperson data
    sp_map = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = r["_id"]["branch"]
        cat = r["_id"]["cat"]
        bills = len(r["invoices"])

        # Director scoping precedence:
        # 1. If user has any directees mapped → strict (only those salespeople)
        # 2. Else fall back to assigned_branches
        if directees:
            if (sp or "").upper().strip() not in directees:
                continue
        elif allowed_branches is not None and _nbr2(br) not in allowed_branches:
            continue

        if sp not in sp_map:
            sp_map[sp] = {
                "sales_person": sp,
                "branch": br,
                "total_sales": 0,
                "total_net": 0,
                "total_profit": 0,
                "total_gross_wt": 0,
                "total_bills": 0,
                "gold_gjw_wt": 0,
                "diamond_making": 0,
                "precious_making": 0,
                "uncut_making": 0,
                "categories": {}
            }

        s = sp_map[sp]
        s["total_sales"] += r["sales_amount"]
        s["total_net"] += r["net_amount"]
        s["total_profit"] += r["profit"]
        s["total_gross_wt"] += r["gross_wt"]
        s["total_bills"] += bills
        s["categories"][cat] = {
            "bills": bills,
            "gross_wt": round(r["gross_wt"], 3),
            "sales_amount": round(r["sales_amount"], 2),
            "collected_making": round(r["collected_making"], 2),
            "profit": round(r["profit"], 2)
        }

        # Accumulate incentive-eligible amounts. GCGB (Gold Coin / Bullion)
        # rolls into the same gold weight bucket as GJW so the calculator
        # credits coin sales the same as jewellery sales — the policy
        # treats both as "yellow metal" for the gold incentive component.
        if cat in ("GJW", "GCGB"):
            s["gold_gjw_wt"] += r["gross_wt"]
        elif cat == "DJW":
            s["diamond_making"] += r["collected_making"]
        elif cat == "PRJW":
            s["precious_making"] += r["collected_making"]
        elif cat == "UDJW":
            s["uncut_making"] += r["collected_making"]

    # Get targets — read BOTH sales (target_amount) AND GP (gp_target_amount)
    # so the dashboard reflects whichever metric directors uploaded. The new
    # /excel/upload-targets flow (v200) only sets gp_target_amount; previously
    # this endpoint ignored it entirely and showed "Not set" for every row.
    # Normalize the employee_name key to UPPERCASE to match sales_invoices.sales_person.
    target_query = {"month": month, "year": year}
    if branch:
        target_query["branch"] = branch.upper()

    emp_targets = {}      # sales target
    emp_gp_targets = {}   # gp target
    async for t in db[EMP_TARGETS_COL].find(target_query, {"_id": 0}):
        key = (t.get("employee_name") or "").strip().upper()
        if not key:
            continue
        st = float(t.get("target_amount") or 0)
        gt = float(t.get("gp_target_amount") or 0)
        if st:
            emp_targets[key] = emp_targets.get(key, 0) + st
        if gt:
            emp_gp_targets[key] = emp_gp_targets.get(key, 0) + gt

    branch_targets = {}
    btq = {"month": month, "year": year}
    if branch:
        btq["branch"] = branch.upper()
    async for t in db[TARGETS_COL].find(btq, {"_id": 0}):
        branch_targets[t["branch"]] = t.get("target_amount", 0)

    # Fallback: if no legacy `branch_sales_targets` entries, pull from
    # `branch_monthly_targets` populated by the Nishka "Target Branch Wise" Excel
    # upload (/api/excel/upload-nishka-targets). Sums all categories × products
    # for metric=sales so the dashboard agrees with the Nishka heatmap.
    if not branch_targets:
        mtq = {"year": year, "month": month, "metric": "sales"}
        if branch:
            mtq["branch"] = branch.lower()
        async for t in db["branch_monthly_targets"].find(mtq, {"_id": 0}):
            br = (t.get("branch") or "").upper()
            if not br:
                continue
            branch_targets[br] = branch_targets.get(br, 0) + float(t.get("amount") or 0)

    # Get incentive slabs PLUS top-level policy fields (min_eligibility_pct,
    # common_pool_pct, gold_gp_rate etc.). Passing the FULL setting dict —
    # not just the bare slab list — is critical: calc_incentive's eligibility
    # floor (08/05/2026 policy: <30% GP → AED 0) only fires when the full
    # setting is supplied. Bug fix v206 (15/05/2026): previously this endpoint
    # passed `slabs` (list) which silently bypassed the floor and produced
    # AED 64.63 incentives for salespeople at 6% achievement — mobile
    # /v2/dashboard correctly returned AED 0 for the same person, hence the
    # user's complaint "incentive amount different across app and backend".
    setting = await get_incentive_setting()
    slabs = setting.get("target_slabs") or DEFAULT_TARGET_SLABS

    # Calculate performance for each salesperson
    # Match-key is UPPERCASE (sales_invoices.sales_person is always upper).
    # When ONLY gp_target_amount is uploaded (the new format flow), we fall
    # back to GP-vs-GP comparison so the dashboard doesn't show "Not set".
    results = []
    for sp_name, s in sp_map.items():
        match_key = (sp_name or "").strip().upper()
        sales_target = emp_targets.get(match_key, 0)
        gp_target = emp_gp_targets.get(match_key, 0)
        if sales_target > 0:
            target = sales_target
            achievement_pct = (s["total_sales"] / target * 100)
            target_metric = "sales"
        elif gp_target > 0:
            target = gp_target
            achievement_pct = (s["total_profit"] / target * 100) if target > 0 else 0
            target_metric = "gp"
        else:
            target = 0
            achievement_pct = 0
            target_metric = "none"

        # Pass the FULL setting dict (not just `slabs`) so calc_incentive's
        # min_eligibility_pct floor fires correctly. v206 fix — was passing
        # `slabs` list, which made setting={} inside calc_incentive and
        # silently bypassed the 30% eligibility floor.
        incentive = calc_incentive(achievement_pct, s, setting)

        results.append({
            "sales_person": sp_name,
            "branch": s["branch"],
            "total_sales": round(s["total_sales"], 2),
            "total_net": round(s["total_net"], 2),
            "total_profit": round(s["total_profit"], 2),
            "total_gross_wt": round(s["total_gross_wt"], 3),
            "total_bills": s["total_bills"],
            "target_amount": target,
            "gp_target_amount": gp_target,
            "sales_target_amount": sales_target,
            "target_metric": target_metric,
            "achievement_pct": round(achievement_pct, 1),
            "incentive": incentive,
            "categories": s["categories"]
        })

    # Sort by total_sales descending (ranking)
    # Rank by GP (total_profit) descending — the company optimises for
    # profitability, not raw turnover. A salesperson doing AED 144k at
    # 35% margin (~51k GP) outranks one doing AED 442k at 4% margin
    # (~17k GP). Ties broken by raw sales so the leaderboard is stable.
    results.sort(key=lambda x: (x.get("total_profit", 0), x.get("total_sales", 0)), reverse=True)

    # Add rank
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # Branch summary
    branch_summary = {}
    for r in results:
        br = r["branch"]
        if br not in branch_summary:
            branch_summary[br] = {
                "branch": br,
                "total_sales": 0, "total_profit": 0, "total_bills": 0,
                "total_gross_wt": 0, "salespeople_count": 0,
                "target_amount": branch_targets.get(br, 0),
                "total_incentive": 0
            }
        bs = branch_summary[br]
        bs["total_sales"] += r["total_sales"]
        bs["total_profit"] += r["total_profit"]
        bs["total_bills"] += r["total_bills"]
        bs["total_gross_wt"] += r["total_gross_wt"]
        bs["salespeople_count"] += 1
        bs["total_incentive"] += r["incentive"]["total_incentive"]

    for br, bs in branch_summary.items():
        bs["total_sales"] = round(bs["total_sales"], 2)
        bs["total_profit"] = round(bs["total_profit"], 2)
        bs["total_gross_wt"] = round(bs["total_gross_wt"], 3)
        bs["total_incentive"] = round(bs["total_incentive"], 2)
        bs["achievement_pct"] = round((bs["total_sales"] / bs["target_amount"] * 100) if bs["target_amount"] > 0 else 0, 1)

    return {
        "month": month,
        "year": year,
        "branch_filter": branch,
        "salespeople": results,
        "branch_summary": list(branch_summary.values()),
        "slabs_used": slabs,
        # Actual latest invoice date for the queried window (not the end-of-month).
        # Prevents the dashboard from claiming "data till 30/04/2026" when the
        # most recent invoice is actually dated 22/04.
        "last_data_date": (
            (await db[SALES_COL].find_one(match_filter, {"_id": 0, "date": 1}, sort=[("date", -1)]) or {}).get("date")
            or to_date
        ),
    }


# ============ ROLE-BASED DASHBOARD FOR MOBILE ============

# Roles that see all data
MANAGEMENT_ROLES = {"superadmin", "coo", "chairman", "md", "hr", "hod"}
# Roles that see their assigned branches
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}
# HO branch identifier
HO_BRANCH = "HEAD OFFICE"

@router.get("/my-dashboard")
async def get_my_dashboard(
    employee_id: str = Query(...),
    month: int = Query(...),
    year: int = Query(...)
):
    """
    Role-based sales dashboard.
    - Management: all branches
    - Directors/Zonal/Cluster: their assigned_branches
    - Employees: own sales + ranking in their branch
    - HO employees: returns empty (no sales dashboard)
    """
    import calendar

    # Lookup user
    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    user_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    # HO employees (non-management, non-director) get no sales dashboard
    if role not in MANAGEMENT_ROLES and role not in DIRECTOR_ROLES and role != "manager":
        if branch_id == HO_BRANCH or branch_id == "HO":
            return {
                "access": "none",
                "reason": "HO employees do not have a sales dashboard",
                "month": month, "year": year
            }

    # Build date range
    last_day = calendar.monthrange(year, month)[1]
    from_date = f"{year}-{month:02d}-01"
    to_date = f"{year}-{month:02d}-{last_day}"

    # Determine which branches to query
    branch_filter = None
    if role in MANAGEMENT_ROLES:
        branch_filter = None  # all branches
    elif role in DIRECTOR_ROLES:
        if assigned_branches:
            branch_filter = [b.upper() for b in assigned_branches]
        elif branch_id:
            branch_filter = [branch_id]
        else:
            branch_filter = None
    elif role == "manager":
        branch_filter = [branch_id] if branch_id else None
    else:
        # Regular employee: their own branch
        branch_filter = [branch_id] if branch_id else None

    # Resolve branch name mismatches (e.g. "AL KARAMA" vs "KARAMA", "Mussafah" vs "MUSAFFAH")
    if branch_filter is not None:
        sales_branches = await db[SALES_COL].distinct("branch")
        sales_set = {b.upper() for b in sales_branches if b}
        expanded = set(branch_filter)
        def _norm(s):
            s = s.upper().replace("AL ", "").replace("AL-", "").strip()
            out = []
            for c in s:
                if not out or c != out[-1]:
                    out.append(c)
            return "".join(out)
        for ab in list(branch_filter):
            ab_upper = ab.upper()
            ab_norm = _norm(ab)
            for sb in sales_set:
                sb_norm = _norm(sb)
                if sb in ab_upper or ab_upper in sb or ab_norm == sb_norm:
                    expanded.add(sb)
                elif ab_norm in sb_norm or sb_norm in ab_norm:
                    expanded.add(sb)
        branch_filter = list(expanded)

    # Build match filter
    match_filter = {
        "date": {"$gte": from_date, "$lte": to_date}
    }
    if branch_filter:
        if len(branch_filter) == 1:
            match_filter["branch"] = branch_filter[0]
        else:
            match_filter["branch"] = {"$in": branch_filter}

    # Aggregate sales by salesperson
    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "cat": "$article_type"},
            "invoices": {"$addToSet": "$invoice_no"},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_wt": {"$sum": "$net_wt"},
            "sales_amount": {"$sum": "$sales_amount"},
            "net_amount": {"$sum": "$net_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "profit": {"$sum": SAFE_GP_EXPR}
        }}
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Build per-salesperson data
    sp_map = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = normalize_branch(r["_id"]["branch"])
        cat = r["_id"]["cat"]
        bills = len(r["invoices"])
        if sp not in sp_map:
            sp_map[sp] = {
                "sales_person": sp, "branch": br,
                "total_sales": 0, "total_net": 0, "total_profit": 0,
                "total_gross_wt": 0, "total_bills": 0,
                "gold_gjw_wt": 0, "diamond_making": 0,
                "precious_making": 0, "uncut_making": 0,
                "categories": {}
            }
        s = sp_map[sp]
        s["total_sales"] += r["sales_amount"]
        s["total_net"] += r["net_amount"]
        s["total_profit"] += r["profit"]
        s["total_gross_wt"] += r["gross_wt"]
        s["total_bills"] += bills
        s["categories"][cat] = {
            "bills": bills, "gross_wt": round(r["gross_wt"], 3),
            "sales_amount": round(r["sales_amount"], 2),
            "collected_making": round(r["collected_making"], 2),
            "profit": round(r["profit"], 2)
        }
        if cat in ("GJW", "GCGB"):
            s["gold_gjw_wt"] += r["gross_wt"]
        elif cat == "DJW":
            s["diamond_making"] += r["collected_making"]
        elif cat == "PRJW":
            s["precious_making"] += r["collected_making"]
        elif cat == "UDJW":
            s["uncut_making"] += r["collected_making"]

    # Get targets
    emp_targets = {}
    async for t in db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        emp_targets[t["employee_name"]] = t.get("target_amount", 0)
    branch_targets = {}
    async for t in db[TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        branch_targets[t["branch"]] = t.get("target_amount", 0)

    slabs = await get_incentive_slabs()

    results = []
    for sp_name, s in sp_map.items():
        target = emp_targets.get(sp_name, 0)
        achievement_pct = (s["total_sales"] / target * 100) if target > 0 else 0
        incentive = calc_incentive(achievement_pct, s, slabs)
        results.append({
            "sales_person": sp_name, "branch": s["branch"],
            "total_sales": round(s["total_sales"], 2),
            "total_net": round(s["total_net"], 2),
            "total_profit": round(s["total_profit"], 2),
            "total_gross_wt": round(s["total_gross_wt"], 3),
            "total_bills": s["total_bills"],
            "target_amount": target,
            "achievement_pct": round(achievement_pct, 1),
            "incentive": incentive, "categories": s["categories"]
        })
    # Rank by GP (total_profit) descending — profitability over volume.
    # Ties broken by sales so the order is deterministic.
    results.sort(key=lambda x: (x.get("total_profit", 0), x.get("total_sales", 0)), reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # Branch summary
    branch_summary = {}
    for r in results:
        br = r["branch"]
        if br not in branch_summary:
            branch_summary[br] = {
                "branch": br, "total_sales": 0, "total_profit": 0,
                "total_bills": 0, "total_gross_wt": 0, "salespeople_count": 0,
                "target_amount": branch_targets.get(br, 0), "total_incentive": 0,
                "salespeople": []
            }
        bs = branch_summary[br]
        bs["total_sales"] += r["total_sales"]
        bs["total_profit"] += r["total_profit"]
        bs["total_bills"] += r["total_bills"]
        bs["total_gross_wt"] += r["total_gross_wt"]
        bs["salespeople_count"] += 1
        bs["total_incentive"] += r["incentive"]["total_incentive"]
        bs["salespeople"].append(r)
    for br, bs in branch_summary.items():
        bs["total_sales"] = round(bs["total_sales"], 2)
        bs["total_profit"] = round(bs["total_profit"], 2)
        bs["total_gross_wt"] = round(bs["total_gross_wt"], 3)
        bs["total_incentive"] = round(bs["total_incentive"], 2)
        bs["achievement_pct"] = round((bs["total_sales"] / bs["target_amount"] * 100) if bs["target_amount"] > 0 else 0, 1)

    # Find user's own data
    my_data = None
    my_rank = None
    for r in results:
        if r["sales_person"] == user_name or user_name in r["sales_person"] or r["sales_person"] in user_name:
            my_data = r
            my_rank = r["rank"]
            break

    # Get last data date
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}},
        {"_id": 0, "date": 1},
        sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None

    # Determine access level
    if role in MANAGEMENT_ROLES:
        access = "full"
    elif role in DIRECTOR_ROLES:
        access = "director"
    elif role == "manager":
        access = "manager"
    else:
        access = "employee"

    return {
        "access": access,
        "role": role,
        "user_name": user_name,
        "assigned_branches": assigned_branches,
        "month": month,
        "year": year,
        "last_data_date": last_data_date,
        "my_data": my_data,
        "my_rank": my_rank,
        "total_salespeople": len(results),
        "salespeople": results if access != "employee" else [],
        "branch_summary": sorted(branch_summary.values(), key=lambda x: x["total_sales"], reverse=True),
        "slabs_used": slabs
    }


# ============ VISIBILITY SETTINGS ============

DEFAULT_VISIBILITY = {
    "employee":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": False, "branch_sales": False, "all_branches": False},
    "manager":   {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": False},
    "director":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": False},
    "coo":       {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "hr":        {"own_sales": False, "own_target": False, "own_incentive": False, "own_ranking": False, "team_sales": True, "branch_sales": True, "all_branches": True},
    "md":        {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "chairman":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "superadmin": {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
}


@router.get("/visibility")
async def get_visibility_settings():
    """Get sales dashboard visibility settings per role."""
    doc = await db[VISIBILITY_COL].find_one({}, {"_id": 0})
    if doc and doc.get("roles"):
        return {"roles": doc["roles"]}
    return {"roles": DEFAULT_VISIBILITY}


@router.put("/visibility")
async def update_visibility_settings(roles: Dict[str, Dict[str, bool]]):
    """Update sales dashboard visibility settings per role."""
    await db[VISIBILITY_COL].update_one(
        {},
        {"$set": {"roles": roles, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True
    )
    return {"success": True, "roles": roles}


# ============ ENHANCED DASHBOARD V2 (Revamped) ============

ARTICLE_LABELS = {
    "GJW": "Gold Jewellery",
    "GCGB": "Gold Coins & Bars",
    "DJW": "Diamond Jewellery",
    "PRJW": "Precious Stone",
    "UDJW": "Uncut Diamond",
    "PTJW": "Platinum Jewellery",
    "OTHER": "Other"
}
GOLD_WEIGHT_TYPES = {"GJW", "GCGB"}
STUDDED_TYPES = {"DJW", "PRJW", "UDJW", "PTJW"}

# v212.0 (16/05/2026): Gold Making Discount thresholds — user-approved.
# These tier the % of making waived from the price tag at the till.
#   < GREEN   → healthy margin, no flag
#   < AMBER   → watch
#   ≥ AMBER   → alert (banner on dashboard, red chip on PDF cover)
GOLD_MAKING_DISCOUNT_GREEN = 30.0
GOLD_MAKING_DISCOUNT_AMBER = 50.0


def _build_gold_making_discount(making_amount: float,
                                 collected_making: float,
                                 by_article_rows: list,
                                 by_branch_rows: list) -> dict:
    """Produce the Gold Making Discount payload — combined + GJW vs GCGB
    + per-branch + threshold tier. Returns an honest "available: False"
    flag when `making_amount` is zero across the entire period (old data
    ingested before v212.0 lacks the gross column so we can't compute
    the discount — show a friendly empty state instead of a fake 100%).
    """

    def _tier(pct: float) -> str:
        if pct is None:
            return "unknown"
        if pct < GOLD_MAKING_DISCOUNT_GREEN:
            return "green"
        if pct < GOLD_MAKING_DISCOUNT_AMBER:
            return "amber"
        return "red"

    def _row(ma: float, cm: float) -> dict:
        ma = round(ma or 0, 2)
        cm = round(cm or 0, 2)
        discount = round(ma - cm, 2)
        pct = round((discount / ma) * 100, 1) if ma > 0 else None
        return {
            "making_amount": ma,
            "collected_making": cm,
            "discount_aed": discount,
            "discount_pct": pct,
            "tier": _tier(pct),
        }

    by_article = {}
    for r in by_article_rows or []:
        code = r.get("_id")
        if code in ("GJW", "GCGB"):
            by_article[code] = _row(r.get("making_amount"), r.get("collected_making"))

    # Aggregate per-branch (rows arrive as branch+article pairs — we sum to branch level)
    branch_acc: dict = {}
    for r in by_branch_rows or []:
        key = (r.get("_id") or {}).get("branch")
        if not key:
            continue
        b = branch_acc.setdefault(key, {"making_amount": 0.0, "collected_making": 0.0,
                                         "gjw": {"making_amount": 0.0, "collected_making": 0.0},
                                         "gcgb": {"making_amount": 0.0, "collected_making": 0.0}})
        ma = float(r.get("making_amount") or 0)
        cm = float(r.get("collected_making") or 0)
        b["making_amount"] += ma
        b["collected_making"] += cm
        art = (r.get("_id") or {}).get("article_type", "").upper()
        if art == "GJW":
            b["gjw"]["making_amount"] += ma
            b["gjw"]["collected_making"] += cm
        elif art == "GCGB":
            b["gcgb"]["making_amount"] += ma
            b["gcgb"]["collected_making"] += cm
    by_branch = []
    for branch_name, acc in branch_acc.items():
        item = _row(acc["making_amount"], acc["collected_making"])
        item["branch"] = branch_name
        item["gjw"] = _row(acc["gjw"]["making_amount"], acc["gjw"]["collected_making"])
        item["gcgb"] = _row(acc["gcgb"]["making_amount"], acc["gcgb"]["collected_making"])
        by_branch.append(item)
    # Sort branches by discount % desc (laggard first — directors see the worst offender)
    by_branch.sort(key=lambda x: (x.get("discount_pct") or 0), reverse=True)

    combined = _row(making_amount, collected_making)
    return {
        # When no rows in the period carried `making_amount`, the metric is
        # not computable. Tell the client honestly instead of showing "0%".
        "available": (making_amount or 0) > 0,
        "thresholds": {"green": GOLD_MAKING_DISCOUNT_GREEN, "amber": GOLD_MAKING_DISCOUNT_AMBER},
        "combined": combined,
        "by_article": by_article,   # {"GJW": {...}, "GCGB": {...}}
        "by_branch": by_branch,     # list sorted by discount % desc
    }


# Canonical branch names — all variants map to these
BRANCH_CANONICAL_MAP = {
    "AL BARSHA": "BARSHA",
    "AL KARAMA": "KARAMA",
    "MUSSAFAH": "MUSAFFAH",
    "MUSSAFFAH": "MUSAFFAH",
    "AL MUSAFFAH": "MUSAFFAH",
    "AL MUSSAFAH": "MUSAFFAH",
    "AL MUSSAFFAH": "MUSAFFAH",
    "AL HAMDAN": "HAMDAN",
    "HEAD OFFICE": "HO",
}

def normalize_branch(name: str) -> str:
    """Convert any branch variant to its canonical name."""
    upper = (name or "").strip().upper()
    return BRANCH_CANONICAL_MAP.get(upper, upper)

def get_all_variants(canonical: str) -> list:
    """Given a canonical branch name, return all DB variants that map to it."""
    variants = {canonical}
    for variant, canon in BRANCH_CANONICAL_MAP.items():
        if canon == canonical:
            variants.add(variant)
    return list(variants)


@router.get("/v2/dashboard")
async def get_dashboard_v2(
    employee_id: str = Query(...),
    period: str = Query("year", description="year, month, or custom"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD for custom range"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD for custom range"),
    branch: Optional[str] = Query(None),
    article_type: Optional[str] = Query(None, description="GJW,GCGB,DJW,PRJW,UDJW"),
):
    """
    Enhanced sales dashboard with flexible date filtering and KPI summary.
    Supports year, month, or custom date range.
    """
    import calendar

    # Lookup user
    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    user_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []
    # Portal-access branch scope — if the user has a non-empty
    # `portal_branches` list (set via the Portal Access modal), tighten
    # the visible branches to that list. Designed for per-branch
    # accountants: they see only their assigned branch(es) in the Sales
    # Dashboard. Loaded lazily here to keep the main projection clean.
    pb_doc = await db["users"].find_one(
        {"employee_id": employee_id}, {"_id": 0, "portal_branches": 1}
    )
    portal_branches = [(b or "").upper() for b in ((pb_doc or {}).get("portal_branches") or []) if b]

    # Determine date range
    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from = from_date
        date_to = to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        # Default: full year
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Role-based branch visibility
    allowed_branches = None
    if role in MANAGEMENT_ROLES:
        allowed_branches = None  # all
    elif role in DIRECTOR_ROLES:
        allowed_branches = [b.upper() for b in assigned_branches] if assigned_branches else ([branch_id] if branch_id else None)
    elif role == "manager":
        allowed_branches = [branch_id] if branch_id else None
    else:
        allowed_branches = [branch_id] if branch_id else None

    # Portal-access branch override — when set, REPLACES whatever role-
    # based scope said. Lets us give a non-director user (e.g. Accounts)
    # a specific branch view that's narrower than their role would
    # otherwise permit.
    if portal_branches:
        allowed_branches = portal_branches

    # Resolve branch name mismatches (e.g. "AL KARAMA" vs "KARAMA", "Mussafah" vs "MUSAFFAH")
    if allowed_branches is not None:
        sales_branches = await db[SALES_COL].distinct("branch")
        sales_set = {b.upper() for b in sales_branches if b}
        expanded = set(allowed_branches)
        def _norm(s):
            """Normalize: uppercase, strip prefixes, collapse consecutive duplicate chars."""
            s = s.upper().replace("AL ", "").replace("AL-", "").strip()
            out = []
            for c in s:
                if not out or c != out[-1]:
                    out.append(c)
            return "".join(out)
        for ab in list(allowed_branches):
            ab_upper = ab.upper()
            ab_norm = _norm(ab)
            for sb in sales_set:
                sb_norm = _norm(sb)
                if sb in ab_upper or ab_upper in sb or ab_norm == sb_norm:
                    expanded.add(sb)
                elif ab_norm in sb_norm or sb_norm in ab_norm:
                    expanded.add(sb)
        allowed_branches = list(expanded)

    # Apply branch filter (user-selected, supports comma-separated multi-select)
    # User sends canonical names; expand them to all DB variants for querying
    effective_branches = allowed_branches
    if branch:
        selected_canonical = [b.strip().upper() for b in branch.split(",") if b.strip()]
        # Expand each canonical name to all its DB variants
        expanded_selected = set()
        for cn in selected_canonical:
            expanded_selected.update(get_all_variants(cn))
        if allowed_branches is None:
            effective_branches = list(expanded_selected)
        else:
            allowed_set = set(allowed_branches)
            effective_branches = [b for b in expanded_selected if b in allowed_set]
            if not effective_branches:
                effective_branches = []

    # Build match filter
    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to}
    }
    if effective_branches is not None:
        if len(effective_branches) == 0:
            return {"access": "none", "reason": "No access to selected branch"}
        elif len(effective_branches) == 1:
            match_filter["branch"] = effective_branches[0]
        else:
            match_filter["branch"] = {"$in": effective_branches}

    if article_type:
        types = [t.strip().upper() for t in article_type.split(",") if t.strip()]
        if types:
            match_filter["article_type"] = {"$in": types}

    # Aggregate: by salesperson + article type + branch
    pipeline = [
        {"$match": match_filter},
        {"$facet": {
            "by_sp": [
                {"$group": {
                    "_id": {"sp": "$sales_person", "branch": "$branch"},
                    "invoices": {"$addToSet": "$invoice_no"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_wt": {"$sum": "$net_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": "$profit"},
                    "gold_collected_making": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, "$collected_making", 0]}},
                    "gold_making_cost": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$making_cost", 0]}, 0]}},
                    "gold_stone_collected": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$stone_collected", 0]}, 0]}},
                    "gold_stone_cost": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$stone_cost", 0]}, 0]}},
                    "studded_profit": {"$sum": {"$cond": [{"$in": ["$article_type", ["DJW", "PRJW", "UDJW", "PTJW"]]}, "$profit", 0]}},
                }}
            ],
            "by_article": [
                {"$group": {
                    "_id": "$article_type",
                    "invoices": {"$addToSet": "$invoice_no"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": "$profit"},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "by_branch": [
                {"$group": {
                    "_id": "$branch",
                    "invoices": {"$addToSet": "$invoice_no"},
                    "salespeople": {"$addToSet": "$sales_person"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    # v209 (15/05/2026): sum the NET column too so per-branch
                    # consumers can use the post-discount figure when the
                    # label says "Turnover (Net)". Without this the PDF
                    # Branch-wise Performance table showed pre-discount
                    # AED 1,575,229.06 while the header/KPI Summary already
                    # used the AED 1,509,470.63 net total.
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": "$profit"},
                    "gold_collected_making": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, "$collected_making", 0]}},
                    "gold_making_cost": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$making_cost", 0]}, 0]}},
                    "gold_stone_collected": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$stone_collected", 0]}, 0]}},
                    "gold_stone_cost": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$stone_cost", 0]}, 0]}},
                    "studded_profit": {"$sum": {"$cond": [{"$in": ["$article_type", ["DJW", "PRJW", "UDJW", "PTJW"]]}, "$profit", 0]}},
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "gold_weight": [
                {"$match": {"$or": [
                    {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}},
                    {"file_type": "gold"}
                ]}},
                {"$group": {
                    "_id": None,
                    "total_gold_wt": {"$sum": "$gross_wt"},
                    "gold_collected_making": {"$sum": "$collected_making"},
                    "gold_making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "gold_stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "gold_stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                    # v212.0 (16/05/2026): gross "Making Amt." (charged to customer) so we
                    # can compute Gold Making Discount = (making_amount − collected_making).
                    "gold_making_amount": {"$sum": {"$ifNull": ["$making_amount", 0]}},
                }}
            ],
            # v212.0 (16/05/2026): per-article (GJW vs GCGB) Gold Making Discount.
            # User explicitly asked to "Also split GJW vs GCGB separately" so directors
            # can see which line (Jewellery vs Coins/Bars) is being discounted more
            # aggressively. Pre-fix the dashboard only exposed a combined "Gold GP" view.
            "gold_making_discount_by_article": [
                {"$match": {"article_type": {"$in": ["GJW", "GCGB"]}}},
                {"$group": {
                    "_id": "$article_type",
                    "making_amount": {"$sum": {"$ifNull": ["$making_amount", 0]}},
                    "collected_making": {"$sum": "$collected_making"},
                    "invoices": {"$addToSet": "$invoice_no"},
                }},
                {"$sort": {"making_amount": -1}}
            ],
            # v212.0 (16/05/2026): per-branch Gold Making Discount. User asked for
            # this so directors can spot branches that systematically over-discount
            # (e.g., one branch giving 60% off making vs the chain's 30% baseline).
            "gold_making_discount_by_branch": [
                {"$match": {"article_type": {"$in": ["GJW", "GCGB"]}}},
                {"$group": {
                    "_id": {"branch": "$branch", "article_type": "$article_type"},
                    "making_amount": {"$sum": {"$ifNull": ["$making_amount", 0]}},
                    "collected_making": {"$sum": "$collected_making"},
                    "invoices": {"$addToSet": "$invoice_no"},
                }},
            ],
            "diamond_profit": [
                {"$match": {"file_type": {"$ne": "gold"}}},
                {"$group": {
                    "_id": None,
                    "profit": {"$sum": "$profit"},
                }}
            ],
            "studded_breakdown": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {
                    "_id": "$article_type",
                    "profit": {"$sum": "$profit"},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "diamond_charge": {"$sum": {"$ifNull": ["$diamond_charge", 0]}},
                    "diamond_charge_collected": {"$sum": {"$ifNull": ["$diamond_charge_collected", 0]}},
                    "net_amount": {"$sum": "$net_amount"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "invoices": {"$addToSet": "$invoice_no"},
                }},
                {"$sort": {"profit": -1}}
            ],
            "branch_gold_purity": [
                {"$match": {"article_type": {"$in": ["GJW", "GCGB"]}}},
                {"$group": {
                    "_id": {"branch": "$branch", "purity": "$purity"},
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "invoices": {"$addToSet": "$invoice_no"},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            "branch_studded_articles": [
                {"$match": {"article_type": {"$in": ["DJW", "PRJW", "UDJW", "PTJW"]}}},
                {"$group": {
                    "_id": {"branch": "$branch", "article_type": "$article_type"},
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "invoices": {"$addToSet": "$invoice_no"},
                    "profit": {"$sum": "$profit"},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            "overall": [
                {"$group": {
                    "_id": None,
                    "invoices": {"$addToSet": "$invoice_no"},
                    "branches": {"$addToSet": "$branch"},
                    "dates": {"$addToSet": "$date"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": "$profit"},
                }}
            ],
            "gold_invoices": [
                {"$match": {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}}},
                {"$group": {"_id": None, "invoices": {"$addToSet": "$invoice_no"}}},
            ],
            "studded_invoices": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {"_id": None, "invoices": {"$addToSet": "$invoice_no"}}},
            ],
            "gold_by_purity": [
                {"$match": {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}}},
                {"$group": {
                    "_id": "$purity",
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "profit": {"$sum": "$profit"},
                    "invoices": {"$addToSet": "$invoice_no"},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            "studded_by_purity": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {
                    "_id": "$purity",
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "profit": {"$sum": "$profit"},
                    "invoices": {"$addToSet": "$invoice_no"},
                }},
                {"$sort": {"profit": -1}}
            ]
        }}
    ]

    result = await db[SALES_COL].aggregate(pipeline).to_list(1)
    facets = result[0] if result else {}

    overall = facets.get("overall", [{}])[0] if facets.get("overall") else {}
    gold_wt_data = facets.get("gold_weight", [{}])[0] if facets.get("gold_weight") else {}
    diamond_profit_data = facets.get("diamond_profit", [{}])[0] if facets.get("diamond_profit") else {}

    total_invoices = len(overall.get("invoices", []))
    total_sales = round(overall.get("sales_amount", 0), 2)
    # Gross Profit = Gold Making Profit + Gold Stone Profit + Diamond/Studded Profit
    gold_collected = round(gold_wt_data.get("gold_collected_making", 0), 2)
    gold_cost = round(gold_wt_data.get("gold_making_cost", 0), 2)
    # v212.0 (16/05/2026): gross Making Amt. — pair with gold_collected to get
    # the Gold Making Discount (amount waived from the price tag at the till).
    gold_making_amount_total = round(gold_wt_data.get("gold_making_amount", 0), 2)
    gold_making_profit = round(gold_collected - gold_cost, 2)
    gold_stone_collected = round(gold_wt_data.get("gold_stone_collected", 0), 2)
    gold_stone_cost_val = round(gold_wt_data.get("gold_stone_cost", 0), 2)
    gold_stone_profit = round(gold_stone_collected - gold_stone_cost_val, 2)
    gold_gross_profit = round(gold_making_profit + gold_stone_profit, 2)
    diamond_profit = round(diamond_profit_data.get("profit", 0), 2)
    total_profit = round(gold_gross_profit + diamond_profit, 2)
    total_gold_weight = round(gold_wt_data.get("total_gold_wt", 0), 3)
    # Gross Weight = only GJW + GCGB (gold items)
    total_gross_wt = total_gold_weight

    # Average Sale = Total Sales / Number of days that have actual data
    data_dates = overall.get("dates", [])
    num_data_days = len([d for d in data_dates if d]) if data_dates else 0
    # Fallback: use calendar days if no distinct dates available
    if num_data_days == 0:
        from datetime import date as date_type
        try:
            d_from = date_type.fromisoformat(date_from)
            d_to = date_type.fromisoformat(date_to)
            num_data_days = max((d_to - d_from).days + 1, 1)
        except Exception:
            num_data_days = 1

    turnover_net = round(overall.get("net_amount", 0), 2)
    avg_sale = round(total_sales / num_data_days, 2) if total_sales > 0 else 0
    avg_turnover = round(turnover_net / num_data_days, 2) if turnover_net > 0 else 0
    avg_weight = round(total_gold_weight / num_data_days, 3) if total_gold_weight > 0 else 0

    # Breakdown computations
    by_article_data = facets.get("by_article", [])
    gold_invoices_data = facets.get("gold_invoices", [{}])[0] if facets.get("gold_invoices") else {}
    studded_invoices_data = facets.get("studded_invoices", [{}])[0] if facets.get("studded_invoices") else {}

    # Turnover breakdown (gold vs studded)
    gold_turnover = round(sum(a.get("net_amount", 0) for a in by_article_data if a["_id"] in GOLD_WEIGHT_TYPES), 2)
    studded_turnover = round(sum(a.get("net_amount", 0) for a in by_article_data if a["_id"] in STUDDED_TYPES), 2)

    # Gold weight breakdown (GJW vs GCGB)
    gjw_weight = round(sum(a.get("gross_wt", 0) for a in by_article_data if a["_id"] == "GJW"), 3)
    gcgb_weight = round(sum(a.get("gross_wt", 0) for a in by_article_data if a["_id"] == "GCGB"), 3)

    # Bills breakdown (unique invoices per category)
    gold_bills = len(gold_invoices_data.get("invoices", []))
    studded_bills = len(studded_invoices_data.get("invoices", []))

    # Studded value and breakdown
    studded_value = round(sum(a.get("net_amount", 0) for a in by_article_data if a["_id"] in STUDDED_TYPES), 2)
    studded_breakdown = {
        ARTICLE_LABELS.get(a["_id"], a["_id"]): round(a.get("net_amount", 0), 2)
        for a in by_article_data if a["_id"] in STUDDED_TYPES
    }

    # Studded profit breakdown by article type (DJW, PRJW, UDJW, PTJW) — with making/discount/diamond data
    studded_profit_data = facets.get("studded_breakdown", [])
    studded_profit_breakdown = {}
    for sb in studded_profit_data:
        label = ARTICLE_LABELS.get(sb["_id"], sb["_id"])
        article_code = sb["_id"]
        sb_net = sb.get("net_amount", 0)
        sb_collected_making = sb.get("collected_making", 0)
        sb_making_cost = sb.get("making_cost", 0)
        sb_making = round(sb_collected_making - sb_making_cost, 2)
        sb_discount = round(sb.get("discount", 0), 2)
        sb_diamond_charge = round(sb.get("diamond_charge", 0), 2)
        sb_diamond_collected = round(sb.get("diamond_charge_collected", 0), 2)
        sb_diamond_discount = round(sb_diamond_charge - sb_diamond_collected, 2) if sb_diamond_charge > 0 else 0

        # Per-article discount logic:
        # DJW: Diamond Disc % (diamond charge based) — Making Profit NOT reliable for DJW
        # PRJW/UDJW: MC Disc % (discount / collected_making) + Net Disc %
        # PTJW: Net Disc % only
        if article_code == "DJW":
            special_pct = round(sb_diamond_discount / sb_diamond_charge * 100, 2) if sb_diamond_charge > 0 else 0
            special_label = "Dm"
        elif article_code in ("PRJW", "UDJW"):
            # MC Disc % = discount / collected_making (making amount)
            special_pct = round(sb_discount / sb_collected_making * 100, 2) if sb_collected_making > 0 else 0
            special_label = "MC"
        else:  # PTJW or other — Net Disc % only
            special_pct = 0
            special_label = "-"

        studded_profit_breakdown[label] = {
            "profit": round(sb.get("profit", 0), 2),
            "making_profit": sb_making,
            "discount": sb_discount,
            "net_amount": round(sb_net, 2),
            "diamond_charge": sb_diamond_charge,
            "diamond_charge_collected": sb_diamond_collected,
            "diamond_discount": sb_diamond_discount,
            "special_discount_pct": special_pct,
            "special_discount_label": special_label,
            "net_discount_pct": round(sb_discount / sb_net * 100, 2) if sb_net > 0 else 0,
            "making_profit_pct": round(sb_making / sb_net * 100, 2) if sb_net > 0 else 0,
            "discount_pct": round(sb_discount / sb_net * 100, 2) if sb_net > 0 else 0,
        }

    # Gold purity breakdown (22K, 18K, 24K, etc.) — with profit data
    gold_purity_data = facets.get("gold_by_purity", [])
    gold_purity_breakdown = {}
    for gp in gold_purity_data:
        purity_label = gp["_id"] or "OTHER"
        gp_making = round(gp.get("collected_making", 0) - gp.get("making_cost", 0), 2)
        gp_stone = round(gp.get("stone_collected", 0) - gp.get("stone_cost", 0), 2)
        gp_net = gp.get("net_amount", 0)
        gp_discount = round(gp.get("discount", 0), 2)
        gold_purity_breakdown[purity_label] = {
            "net_amount": round(gp_net, 2),
            "gross_wt": round(gp.get("gross_wt", 0), 3),
            "bills": len(gp.get("invoices", [])),
            "making_profit": gp_making,
            "stone_profit": gp_stone,
            "total_profit": round(gp_making + gp_stone, 2),
            "discount": gp_discount,
            "making_profit_pct": round(gp_making / gp_net * 100, 2) if gp_net > 0 else 0,
            "discount_pct": round(gp_discount / gp_net * 100, 2) if gp_net > 0 else 0,
        }

    # Studded purity breakdown (18K, 14K, etc.) — profit by karat
    studded_purity_data = facets.get("studded_by_purity", [])
    studded_purity_breakdown = {}
    for sp in studded_purity_data:
        purity_label = sp["_id"] or "OTHER"
        sp_net = sp.get("net_amount", 0)
        sp_discount = round(sp.get("discount", 0), 2)
        studded_purity_breakdown[purity_label] = {
            "net_amount": round(sp_net, 2),
            "gross_wt": round(sp.get("gross_wt", 0), 3),
            "bills": len(sp.get("invoices", [])),
            "profit": round(sp.get("profit", 0), 2),
            "discount": sp_discount,
            "discount_pct": round(sp_discount / sp_net * 100, 2) if sp_net > 0 else 0,
        }

    # Averages per data day
    avg_studded = round(studded_value / num_data_days, 2) if num_data_days > 0 and studded_value > 0 else 0
    avg_bills = round(total_invoices / num_data_days, 1) if num_data_days > 0 and total_invoices > 0 else 0
    avg_gold_turnover = round(gold_turnover / num_data_days, 2) if num_data_days > 0 and gold_turnover > 0 else 0
    avg_studded_turnover = round(studded_turnover / num_data_days, 2) if num_data_days > 0 and studded_turnover > 0 else 0
    avg_gjw_weight = round(gjw_weight / num_data_days, 3) if num_data_days > 0 and gjw_weight > 0 else 0
    avg_gcgb_weight = round(gcgb_weight / num_data_days, 3) if num_data_days > 0 and gcgb_weight > 0 else 0
    avg_gold_bills = round(gold_bills / num_data_days, 1) if num_data_days > 0 and gold_bills > 0 else 0
    avg_studded_bills = round(studded_bills / num_data_days, 1) if num_data_days > 0 and studded_bills > 0 else 0
    avg_studded_breakdown = {
        name: round(val / num_data_days, 2) if num_data_days > 0 else 0
        for name, val in studded_breakdown.items()
    }

    # KPI Summary
    kpi = {
        "total_sales": total_sales,
        "total_turnover": total_sales,
        "turnover_net": turnover_net,
        "average_sale": avg_sale,
        "avg_turnover": avg_turnover,
        "avg_weight": avg_weight,
        "num_data_days": num_data_days,
        "total_gold_weight": total_gold_weight,
        "gross_profit": total_profit,
        "gold_making_profit": gold_making_profit,
        "gold_stone_profit": gold_stone_profit,
        "gold_stone_collected": gold_stone_collected,
        "gold_stone_cost": gold_stone_cost_val,
        "gold_gross_profit": gold_gross_profit,
        "gold_collected_making": gold_collected,
        "gold_making_cost": gold_cost,
        # v212.0 (16/05/2026): Gold Making Discount surface — combined +
        # GJW vs GCGB split + per-branch + threshold tier. User asked for
        # "Both Mobile/Web Dashboard tile + PDF cover KPI tile + drill-down
        # breakdowns" so the whole stack of values must ship together.
        "gold_making_discount": _build_gold_making_discount(
            gold_making_amount_total,
            gold_collected,
            facets.get("gold_making_discount_by_article", []),
            facets.get("gold_making_discount_by_branch", []),
        ),
        "diamond_profit": diamond_profit,
        "studded_profit_breakdown": studded_profit_breakdown,
        "diamond_silver_value": studded_value,
        "studded_breakdown": studded_breakdown,
        "gold_turnover": gold_turnover,
        "gold_purity_breakdown": gold_purity_breakdown,
        "studded_purity_breakdown": studded_purity_breakdown,
        "studded_turnover": studded_turnover,
        "gjw_weight": gjw_weight,
        "gcgb_weight": gcgb_weight,
        "gold_bills": gold_bills,
        "studded_bills": studded_bills,
        "avg_studded": avg_studded,
        "avg_bills": avg_bills,
        "avg_gold_turnover": avg_gold_turnover,
        "avg_studded_turnover": avg_studded_turnover,
        "avg_gjw_weight": avg_gjw_weight,
        "avg_gcgb_weight": avg_gcgb_weight,
        "avg_gold_bills": avg_gold_bills,
        "avg_studded_bills": avg_studded_bills,
        "avg_studded_breakdown": avg_studded_breakdown,
        "total_collected_making": round(overall.get("collected_making", 0), 2),
        "total_bills": total_invoices,
        "total_weight": total_gross_wt,
        "branches_count": len(overall.get("branches", [])),
        "total_salespeople": len(set(
            s["_id"]["sp"] for s in facets.get("by_sp", [])
        )),
    }

    # Hidden article types to exclude from display
    HIDDEN_ARTICLES = {"OTHER"}

    # Article breakdown (exclude hidden article types)
    # Gold types: profit = Making Profit + Stone Profit (no metal margin)
    # Studded types: profit = raw profit from DB
    article_breakdown = []
    for a in facets.get("by_article", []):
        if a["_id"] in HIDDEN_ARTICLES:
            continue
        if a["_id"] in GOLD_WEIGHT_TYPES:
            a_making = a.get("collected_making", 0) - a.get("making_cost", 0)
            a_stone = a.get("stone_collected", 0) - a.get("stone_cost", 0)
            corrected_profit = round(a_making + a_stone, 2)
        else:
            corrected_profit = round(a["profit"], 2)
        article_breakdown.append({
            "article_type": a["_id"],
            "label": ARTICLE_LABELS.get(a["_id"], a["_id"]),
            "bills": len(a.get("invoices", [])),
            "gross_wt": round(a["gross_wt"], 3),
            "sales_amount": round(a["sales_amount"], 2),
            "profit": corrected_profit,
            "is_gold": a["_id"] in GOLD_WEIGHT_TYPES,
        })

    # Branch breakdown — normalize and merge variants into canonical names
    # Gold types: profit = Making Profit + Stone Profit (no metal margin)
    branch_breakdown_map = {}
    for b in facets.get("by_branch", []):
        canonical = normalize_branch(b["_id"])
        if canonical not in branch_breakdown_map:
            branch_breakdown_map[canonical] = {
                "branch": canonical,
                "bills": 0,
                "salespeople": set(),
                "gross_wt": 0,
                "sales_amount": 0,
                "net_amount": 0,
                "profit": 0,
            }
        entry = branch_breakdown_map[canonical]
        entry["bills"] += len(b.get("invoices", []))
        entry["salespeople"].update(b.get("salespeople", []))
        entry["gross_wt"] += b["gross_wt"]
        entry["sales_amount"] += b["sales_amount"]
        # v209 (15/05/2026): also surface NET (post-discount) so the PDF
        # Branch-wise Performance table can show the same figure the KPI
        # Summary uses. Without this the report contradicted itself —
        # header & branch-table showed gross, summary showed net.
        entry["net_amount"] += b.get("net_amount", b["sales_amount"])
        # Corrected profit: gold = making + stone, studded = raw profit
        b_gold_making = b.get("gold_collected_making", 0) - b.get("gold_making_cost", 0)
        b_gold_stone = b.get("gold_stone_collected", 0) - b.get("gold_stone_cost", 0)
        b_corrected_profit = (b_gold_making + b_gold_stone) + b.get("studded_profit", 0)
        entry["profit"] += b_corrected_profit
    branch_breakdown = []
    for entry in sorted(branch_breakdown_map.values(), key=lambda x: x["sales_amount"], reverse=True):
        branch_breakdown.append({
            "branch": entry["branch"],
            "bills": entry["bills"],
            "salespeople_count": len(entry["salespeople"]),
            "gross_wt": round(entry["gross_wt"], 3),
            "sales_amount": round(entry["sales_amount"], 2),
            "net_amount": round(entry["net_amount"], 2),
            "profit": round(entry["profit"], 2),
        })

    # Branch-wise Gold Purity Breakdown
    branch_gold_purity = {}
    for item in facets.get("branch_gold_purity", []):
        br = normalize_branch(item["_id"]["branch"])
        purity = item["_id"]["purity"] or "OTHER"
        if br not in branch_gold_purity:
            branch_gold_purity[br] = {}
        branch_gold_purity[br][purity] = {
            "net_amount": round(item.get("net_amount", 0), 2),
            "gross_wt": round(item.get("gross_wt", 0), 3),
            "bills": len(item.get("invoices", [])),
        }

    # Branch-wise Studded Article Breakdown
    branch_studded_articles = {}
    for item in facets.get("branch_studded_articles", []):
        br = normalize_branch(item["_id"]["branch"])
        art = item["_id"]["article_type"]
        label = ARTICLE_LABELS.get(art, art)
        if br not in branch_studded_articles:
            branch_studded_articles[br] = {}
        branch_studded_articles[br][label] = {
            "net_amount": round(item.get("net_amount", 0), 2),
            "gross_wt": round(item.get("gross_wt", 0), 3),
            "bills": len(item.get("invoices", [])),
            "profit": round(item.get("profit", 0), 2),
        }

    # Salesperson rankings — corrected profit: gold = making + stone, studded = raw profit
    sp_map = {}
    for s in facets.get("by_sp", []):
        sp = s["_id"]["sp"]
        br = normalize_branch(s["_id"]["branch"])
        if sp not in sp_map:
            sp_map[sp] = {"sales_person": sp, "branch": br, "total_sales": 0, "total_profit": 0, "total_gross_wt": 0, "total_bills": 0}
        sp_map[sp]["total_sales"] += s["sales_amount"]
        # Corrected profit: gold = making + stone, studded = raw profit
        s_gold_making = s.get("gold_collected_making", 0) - s.get("gold_making_cost", 0)
        s_gold_stone = s.get("gold_stone_collected", 0) - s.get("gold_stone_cost", 0)
        s_corrected_profit = (s_gold_making + s_gold_stone) + s.get("studded_profit", 0)
        sp_map[sp]["total_profit"] += s_corrected_profit
        sp_map[sp]["total_gross_wt"] += s["gross_wt"]
        sp_map[sp]["total_bills"] += len(s.get("invoices", []))

    # Rank by GP (total_profit) descending — see /performance for rationale.
    # Ties broken by sales so the order is deterministic.
    salespeople = sorted(
        sp_map.values(),
        key=lambda x: (x.get("total_profit", 0), x.get("total_sales", 0)),
        reverse=True,
    )
    for i, sp in enumerate(salespeople):
        sp["rank"] = i + 1
        sp["total_sales"] = round(sp["total_sales"], 2)
        sp["total_profit"] = round(sp["total_profit"], 2)
        sp["total_gross_wt"] = round(sp["total_gross_wt"], 3)

    # Find current user's data
    my_data = None
    for sp in salespeople:
        if sp["sales_person"] == user_name or user_name in sp["sales_person"] or sp["sales_person"] in user_name:
            my_data = sp
            break

    # Attach target + incentive for the logged-in user.
    # We only compute for the current user (not the whole salespeople list)
    # to keep this endpoint snappy — employees never need the full list anyway.
    if my_data:
        # Resolve the month used for the target lookup. Always prefer the
        # explicit `month` arg; fall back to today's month for yearly/custom
        # views so the most recent monthly target is shown rather than nothing.
        target_month = month or now.month
        target_year = year
        # BUG FIX (v206 — 15/05/2026): include branch in the target lookup
        # so an orphan stub row in a DIFFERENT branch (e.g. a stale KARAMA
        # row left over from a transfer) doesn't shadow the real target row
        # in the user's current branch. Also prefer the row with non-zero
        # gp_target_amount when multiple exist (defensive against legacy
        # duplicate rows from the pre-v206 upload bug).
        target_filter = {
            "year": target_year,
            "month": target_month,
            "employee_name": my_data["sales_person"],
        }
        candidate_targets = await db[EMP_TARGETS_COL].find(target_filter, {"_id": 0}).to_list(None)
        # Resolve the user's branch (UPPER, normalized) so we can prefer rows
        # in that branch over any orphan stubs in other branches.
        _user_branch = ""
        try:
            from helpers.branch_scope import normalize_branch as _nb_v206
            _user_doc = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "branch_id": 1}) or {}
            _user_branch = _nb_v206((_user_doc.get("branch_id") or ""))
        except Exception:
            pass
        emp_target_doc: Optional[dict] = None
        if candidate_targets:
            def _score(d):
                s = 0
                if _user_branch and (d.get("branch") or "").upper() == _user_branch:
                    s += 100
                if float(d.get("gp_target_amount") or 0) > 0:
                    s += 10
                if float(d.get("target_amount") or 0) > 0:
                    s += 5
                return s
            candidate_targets.sort(key=_score, reverse=True)
            emp_target_doc = candidate_targets[0]
        sales_target = float((emp_target_doc or {}).get("target_amount", 0) or 0)
        gp_target = float((emp_target_doc or {}).get("gp_target_amount", 0) or 0)

        # Per-article aggregation scoped to the user (needed for incentive math).
        my_match = {**match_filter, "sales_person": my_data["sales_person"]}
        art_rows = await db[SALES_COL].aggregate([
            {"$match": my_match},
            {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
            {"$group": {
                "_id": "$article_type",
                "gross_wt": {"$sum": "$gross_wt"},
                "sales_amount": {"$sum": "$sales_amount"},
                "collected_making": {"$sum": "$collected_making"},
                "gp": {"$sum": "$_row_gp"},
                "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
            }},
        ]).to_list(None)
        sd = {
            "gold_gjw_wt": 0.0,
            "diamond_making": 0.0,
            "precious_making": 0.0,
            "uncut_making": 0.0,
            # New 08/05/2026 policy inputs.
            "gold_gp": 0.0,
            "diamond_gp": 0.0,
            "precious_gp": 0.0,
            "uncut_gp": 0.0,
            "total_pieces": 0,
            "total_bills": my_data.get("total_bills", 0),
        }
        # Per-article presentation buckets so the mobile UI can show
        # Total / Gold / Diamond breakdowns alongside the aggregate row.
        # `gold_*` = GJW + GCGB (yellow metal). `diamond_*` = DJW + PTJW +
        # UDJW + PRJW — the broader "studded" bucket. This is purely a
        # display roll-up so Gold + Diamond reconciles to the headline
        # totals on the My Sales / My GP / Weight cards; calc_incentive
        # still treats Diamond/Uncut/Precious as distinct streams with
        # their own rates.
        gold_sales_val = 0.0
        gold_wt_val = 0.0
        gold_profit_val = 0.0
        diamond_sales_val = 0.0
        diamond_wt_val = 0.0
        diamond_profit_val = 0.0
        for r in art_rows:
            cat = r.get("_id")
            sd["total_pieces"] += int(r.get("pieces", 0) or 0)
            r_wt = r.get("gross_wt", 0) or 0
            r_sales = r.get("sales_amount", 0) or 0
            r_gp = r.get("gp", 0) or 0
            if cat in ("GJW", "GCGB"):
                gold_sales_val += r_sales
                gold_wt_val += r_wt
                gold_profit_val += r_gp
            elif cat in ("DJW", "PTJW", "UDJW", "PRJW"):
                diamond_sales_val += r_sales
                diamond_wt_val += r_wt
                diamond_profit_val += r_gp
            if cat in ("GJW", "GCGB"):
                sd["gold_gjw_wt"] += r_wt
                sd["gold_gp"] += r_gp
            elif cat == "DJW":
                sd["diamond_making"] += r.get("collected_making", 0) or 0
                sd["diamond_gp"] += r_gp
            elif cat == "PRJW":
                sd["precious_making"] += r.get("collected_making", 0) or 0
                sd["precious_gp"] += r_gp
            elif cat == "UDJW":
                sd["uncut_making"] += r.get("collected_making", 0) or 0
                sd["uncut_gp"] += r_gp

        achievement_pct = (my_data["total_sales"] / sales_target * 100) if sales_target > 0 else 0
        gp_achievement_pct = (my_data["total_profit"] / gp_target * 100) if gp_target > 0 else 0
        # Load the FULL incentive setting (includes top-level policy fields
        # like eligibility threshold, pool split). calc_incentive falls back
        # to legacy math when the new fields are absent.
        setting = await get_incentive_setting()
        slabs = setting.get("target_slabs") or DEFAULT_TARGET_SLABS
        # When the user is on a GP-driven target (no sales target set), use
        # GP achievement to pick the slab so the forecast/incentive math
        # stays meaningful. Otherwise stick with the historical sales-based
        # achievement.
        slab_match_pct = achievement_pct if sales_target > 0 else gp_achievement_pct
        incentive = calc_incentive(slab_match_pct, sd, setting)

        # Forecast the next slab — what does the user need to push to the
        # next higher tier? This powers the "Incentive Forecast" nudge on
        # the Sales tab. If they're already at the top tier, `next_slab` is
        # None and the widget hides.
        next_slab = None
        gp_needed_for_next = None
        sales_needed_for_next = None
        forecast_basis = None  # "sales" | "gp" — drives the nudge phrasing
        active_target = sales_target if sales_target > 0 else gp_target
        active_actual = my_data["total_sales"] if sales_target > 0 else my_data["total_profit"]
        if active_target > 0 and active_actual is not None:
            forecast_basis = "sales" if sales_target > 0 else "gp"
            upcoming = [
                s for s in slabs
                if (s.get("min_achievement") or 0) > slab_match_pct
            ]
            if upcoming:
                next_slab = min(upcoming, key=lambda s: s.get("min_achievement") or 0)
                # Guard: a "next" slab is only useful if it actually offers a
                # better gold rate than what the user is on right now. This
                # prevents degenerate suggestions like "to unlock 0.15 AED/gm"
                # for a user already on 0.15 AED/gm (happens with negative
                # achievement that falls back to the lowest slab).
                current_rate = (
                    incentive.get("slab_applied", {}).get("gold_per_gm")
                    or incentive.get("slab_applied", {}).get("gold_fills_per_gm")
                    or 0
                )
                next_rate = next_slab.get("gold_per_gm") or next_slab.get("gold_fills_per_gm") or 0
                if next_rate <= current_rate:
                    next_slab = None
                else:
                    target_pct = next_slab.get("min_achievement") or 0
                    # How much MORE of the active metric is required.
                    needed = max(0.0, (target_pct / 100.0) * active_target - active_actual)
                    if forecast_basis == "sales":
                        sales_needed_for_next = round(needed, 2)
                        # Approximate GP uplift using the user's running GP ratio.
                        if my_data["total_sales"] > 0 and my_data["total_profit"] is not None:
                            gp_ratio = my_data["total_profit"] / my_data["total_sales"]
                            gp_needed_for_next = round(max(0.0, needed * gp_ratio), 2)
                    else:
                        gp_needed_for_next = round(needed, 2)
                        # Approximate sales uplift using running GP ratio.
                        if my_data["total_profit"] not in (None, 0) and my_data["total_sales"] > 0:
                            gp_ratio = my_data["total_profit"] / my_data["total_sales"]
                            if gp_ratio > 0:
                                sales_needed_for_next = round(max(0.0, needed / gp_ratio), 2)

        my_data["target_amount"] = round(sales_target, 2)
        my_data["gp_target_amount"] = round(gp_target, 2)
        my_data["achievement_pct"] = round(achievement_pct, 1)
        my_data["gp_achievement_pct"] = round(gp_achievement_pct, 1)
        my_data["target_month"] = target_month
        my_data["target_year"] = target_year
        my_data["incentive"] = incentive
        my_data["next_slab"] = next_slab
        my_data["sales_needed_for_next_slab"] = sales_needed_for_next
        my_data["gp_needed_for_next_slab"] = gp_needed_for_next
        my_data["forecast_basis"] = forecast_basis
        # Product-mix breakdown (Gold = GJW+GCGB, Diamond = DJW+PTJW). Surfaces
        # on the Incentives tab so the user can reconcile against Excel
        # without confusing total-vs-gold weight numbers.
        my_data["gold_sales"] = round(gold_sales_val, 2)
        my_data["gold_gross_wt"] = round(gold_wt_val, 3)
        my_data["gold_profit"] = round(gold_profit_val, 2)
        my_data["diamond_sales"] = round(diamond_sales_val, 2)
        my_data["diamond_gross_wt"] = round(diamond_wt_val, 3)
        my_data["diamond_profit"] = round(diamond_profit_val, 2)

    # Last data date
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}}, {"_id": 0, "date": 1}, sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None

    # Available article types for filter (exclude OTHER)
    all_articles = await db[SALES_COL].distinct("article_type")
    available_articles = [{"key": a, "label": ARTICLE_LABELS.get(a, a)} for a in sorted(all_articles) if a and a not in HIDDEN_ARTICLES]

    # Available branches for filter — only branches with actual data in the current period
    # Use date range + role visibility (NOT user's branch selection) so dropdown always shows all valid options
    avail_match = {"date": {"$gte": date_from, "$lte": date_to}}
    if allowed_branches is not None:
        if len(allowed_branches) == 1:
            avail_match["branch"] = allowed_branches[0]
        elif len(allowed_branches) > 1:
            avail_match["branch"] = {"$in": allowed_branches}
    avail_branches_raw = await db[SALES_COL].distinct("branch", avail_match)
    branches_with_data = set()
    for b in avail_branches_raw:
        if b:
            branches_with_data.add(normalize_branch(b))
    available_branches = sorted(branches_with_data)

    # Access level
    if role in MANAGEMENT_ROLES:
        access = "full"
    elif role in DIRECTOR_ROLES:
        access = "director"
    elif role == "manager":
        access = "manager"
    else:
        access = "employee"

    return {
        "access": access,
        "role": role,
        "user_name": user_name,
        "period": period,
        "year": year,
        "month": month,
        "date_from": date_from,
        "date_to": date_to,
        "last_data_date": last_data_date,
        "kpi": kpi,
        "article_breakdown": article_breakdown,
        "branch_breakdown": branch_breakdown,
        "branch_gold_purity": branch_gold_purity,
        "branch_studded_articles": branch_studded_articles,
        "salespeople": salespeople if access != "employee" else [],
        "my_data": my_data,
        "total_salespeople": len(salespeople),
        "available_articles": available_articles,
        "available_branches": available_branches,
    }


# ============ LATEST DATA DATE ============

@router.get("/v2/latest-date")
async def get_latest_data_date():
    """Returns the most recent date in the sales_invoices collection."""
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}}, {"_id": 0, "date": 1}, sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None
    return {"last_data_date": last_data_date}


# ============ TREND DATA (Daily Sales) ============

@router.get("/v2/trend")
async def get_sales_trend(
    employee_id: str = Query(...),
    period: str = Query("custom"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
):
    """
    Returns daily aggregated sales data for charting.
    Response: { daily: [{date, amount}, ...] }
    """
    import calendar

    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from = from_date
        date_to = to_date
    elif period == "month" and month and month > 0:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Role-based branch visibility
    allowed_branches = None
    if role in MANAGEMENT_ROLES:
        allowed_branches = None
    elif role in DIRECTOR_ROLES:
        allowed_branches = [b.upper() for b in assigned_branches] if assigned_branches else ([branch_id] if branch_id else None)
    elif role == "manager":
        allowed_branches = [branch_id] if branch_id else None
    else:
        allowed_branches = [branch_id] if branch_id else None

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to}
    }
    if allowed_branches is not None:
        if len(allowed_branches) == 1:
            match_filter["branch"] = allowed_branches[0]
        else:
            match_filter["branch"] = {"$in": allowed_branches}

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": "$date",
            "amount": {"$sum": "$sales_amount"},
        }},
        {"$sort": {"_id": 1}}
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    daily = [{"date": r["_id"], "amount": round(r["amount"], 2)} for r in rows if r["_id"]]

    return {"daily": daily}


# ============ TARGETS VS ACTUALS ============

@router.get("/v2/targets")
async def get_targets_vs_actuals(
    employee_id: str = Query(...),
    year: int = Query(...),
    month: Optional[int] = Query(0),
    branch: Optional[str] = Query(None, description="Optional CSV of branch names to scope on top of role-based visibility"),
    period: Optional[str] = Query(None, description="'month' | 'year' | 'custom' — when 'custom' supply from_date+to_date"),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD — used when period=custom"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD — used when period=custom"),
):
    """
    Returns branch and salesperson targets vs actuals for comparison.
    Response: { items: [{type, name, target, actual, gp_target?, gp_actual}, ...] }

    Salesperson list excludes directors / managers / HO desk staff so the
    leaderboard only shows actual revenue-generating salespeople. Items are
    sorted highest achievement first (branches first, then salespeople), so
    directors can scan the ranking at a glance.

    Date scope resolution (matches `/v2/dashboard`):
      • period='custom' + from_date + to_date → that exact range.
        Targets are PRO-RATED by days-in-range / days-in-month so a
        single-day pick doesn't compare full-month targets against
        one-day actuals (the headline "200% over" bug).
      • month > 0 → that single month (full month range, no pro-rating).
      • month = 0 → full year.
    """
    import calendar
    from datetime import date as _date

    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    # --- Date range + pro-ration factor ---------------------------------
    # `target_proration` scales each monthly target so a partial range
    # (e.g., one day) compares against an equivalent slice of the target.
    # 1.0 = full month/year, 0.032 = 1 of 31 days, etc.
    is_custom = (period or "").lower() == "custom" and from_date and to_date
    target_proration: float = 1.0
    target_month_for_lookup: Optional[int] = None  # which month's target row to load
    ytd_filter_max_month: Optional[int] = None     # year-mode only: cap target months at YTD

    if is_custom:
        date_from = str(from_date)[:10]
        date_to = str(to_date)[:10]
        # Parse range
        try:
            d1 = _date.fromisoformat(date_from)
            d2 = _date.fromisoformat(date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid from_date / to_date format. Expected YYYY-MM-DD.")
        if d2 < d1:
            d1, d2 = d2, d1
            date_from, date_to = date_to, date_from
        days_in_range = (d2 - d1).days + 1
        # Only pro-rate when the range fits inside a single month — otherwise
        # we don't have a clean denominator. Cross-month ranges fall back to
        # full-month targets (the legacy behavior; rare in practice since
        # the UI's date picker is normally same-month).
        if d1.year == d2.year and d1.month == d2.month:
            target_month_for_lookup = d1.month
            year = d1.year  # ensure target lookup uses the actual month-year
            days_in_month = calendar.monthrange(d1.year, d1.month)[1]
            target_proration = days_in_range / days_in_month
        else:
            target_month_for_lookup = None  # use full-year target sum
    elif month and month > 0:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
        target_month_for_lookup = month
        target_proration = 1.0
    else:
        # Year mode → YTD (Jan 1 → today) for the current year, full year for
        # past years. The user explicitly asked for this behaviour:
        # "If I click year it should show TILL DATE target achievement."
        # We also scope the target lookup to months 1..current_month so a
        # year-view doesn't compare YTD actuals against full-year targets
        # (which would show 50% even if every month was on track).
        date_from = f"{year}-01-01"
        today = _date.today()
        if today.year == year:
            date_to = today.isoformat()
            ytd_month = today.month
            target_month_for_lookup = None  # sum months 1..ytd_month below
            ytd_filter_max_month = ytd_month
        elif year < today.year:
            date_to = f"{year}-12-31"
            target_month_for_lookup = None
            ytd_filter_max_month = 12
        else:
            # future year — no actuals, just show all uploaded targets
            date_to = f"{year}-12-31"
            target_month_for_lookup = None
            ytd_filter_max_month = 12
        target_proration = 1.0

    # Role-based branch visibility — produce list of normalized variants
    # (e.g., user has "AL BARSHA" assigned but DB stores "BARSHA"; we expand
    # to match both). Bypassed for management roles.
    from helpers.branch_scope import normalize_branch as _nb
    allowed_branches = None
    if role in MANAGEMENT_ROLES:
        allowed_branches = None
    elif role in DIRECTOR_ROLES:
        raw = assigned_branches if assigned_branches else ([branch_id] if branch_id else [])
        if raw:
            variants: set = set()
            for b in raw:
                if not b:
                    continue
                u = str(b).upper()
                variants.add(u)
                variants.add(_nb(b))
                variants.add(f"AL {_nb(b)}")
            allowed_branches = sorted(variants)
        else:
            allowed_branches = None
    elif role == "manager":
        if branch_id:
            n = _nb(branch_id)
            allowed_branches = sorted({branch_id, n, f"AL {n}"})
        else:
            allowed_branches = None
    else:
        if branch_id:
            n = _nb(branch_id)
            allowed_branches = sorted({branch_id, n, f"AL {n}"})
        else:
            allowed_branches = None

    # UI branch filter — narrows the role-based set further. Skip when the
    # caller picks "all" / empty / no filter.
    ui_branches = None
    if branch and branch.strip().lower() not in ("", "all"):
        wanted: set = set()
        for raw in str(branch).split(","):
            raw = raw.strip()
            if not raw:
                continue
            u = raw.upper()
            wanted.add(u)
            wanted.add(_nb(raw))
            wanted.add(f"AL {_nb(raw)}")
        ui_branches = sorted(wanted)
        if allowed_branches is not None:
            # Intersect with the role-allowed set so a user can never widen
            # their scope by passing extra branches in the query.
            allowed_lower = {b.upper() for b in allowed_branches}
            ui_branches = [b for b in ui_branches if b.upper() in allowed_lower]
        allowed_branches = ui_branches if ui_branches else allowed_branches

    items = []

    # --- Branch Targets ---
    # Read from `branch_monthly_targets` (populated by the Excel uploader).
    # Fall back to legacy `branch_sales_targets` if no targets are found.
    branch_targets = {}
    target_query_new = {"year": year, "metric": "sales", "category": {"$ne": "__rollup__"}}
    if target_month_for_lookup and target_month_for_lookup > 0:
        target_query_new["month"] = target_month_for_lookup
    elif ytd_filter_max_month and ytd_filter_max_month < 12:
        # Year mode for the current year — only sum targets for months 1..today.month
        # so we compare YTD targets against YTD actuals (not full-year targets).
        target_query_new["month"] = {"$lte": ytd_filter_max_month}
    async for t in db["branch_monthly_targets"].find(target_query_new, {"_id": 0}):
        # branch is lowercase in the new collection
        br = (t.get("branch") or "").upper()
        if allowed_branches is not None and br not in [b.upper() for b in allowed_branches]:
            continue
        branch_targets[br] = branch_targets.get(br, 0) + float(t.get("amount") or 0)

    # Legacy fallback (manual UI-set targets)
    if not branch_targets:
        legacy_query = {"year": year}
        if target_month_for_lookup and target_month_for_lookup > 0:
            legacy_query["month"] = target_month_for_lookup
        elif ytd_filter_max_month and ytd_filter_max_month < 12:
            legacy_query["month"] = {"$lte": ytd_filter_max_month}
        if allowed_branches is not None:
            legacy_query["branch"] = {"$in": allowed_branches}
        async for t in db[TARGETS_COL].find(legacy_query, {"_id": 0}):
            br = (t.get("branch") or "").upper()
            branch_targets[br] = branch_targets.get(br, 0) + t.get("target_amount", 0)

    # Apply target pro-ration so partial-range comparisons are honest
    # (single-day pick vs monthly target = 200% over otherwise).
    # v212.8 (18/05/2026): keep the un-prorated branch totals too so the
    # mobile UI can show "Target for selected days · Monthly total".
    branch_targets_full = dict(branch_targets)
    if target_proration != 1.0:
        branch_targets = {k: v * target_proration for k, v in branch_targets.items()}

    # Get actuals per branch
    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to}
    }
    if allowed_branches is not None:
        match_filter["branch"] = {"$in": allowed_branches}

    # Pull both Sales AND GP actuals in a single pipeline so the frontend can
    # render the appropriate comparison (sales-vs-sales or gp-vs-gp) based on
    # which target is set. GP uses the same SAFE_GP_EXPR formula as every other
    # endpoint so numbers reconcile across dashboards.
    branch_actuals_pipeline = [
        {"$match": match_filter},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {
            "_id": "$branch",
            "actual": {"$sum": "$sales_amount"},
            "gp_actual": {"$sum": "$_row_gp"},
        }}
    ]
    branch_actual_rows = await db[SALES_COL].aggregate(branch_actuals_pipeline).to_list(None)
    branch_actuals = {r["_id"]: round(r["actual"], 2) for r in branch_actual_rows if r["_id"]}
    branch_gp_actuals = {r["_id"]: round(r.get("gp_actual", 0) or 0, 2) for r in branch_actual_rows if r["_id"]}

    # Build a name-based exclusion set: any user whose role is
    # director/manager/management OR whose branch_id is HO is NOT a
    # salesperson and should be hidden from the salesperson rows. We match by
    # canonical UPPER name (the same key sales_invoices.sales_person uses).
    non_sales_roles = MANAGEMENT_ROLES | DIRECTOR_ROLES | {"manager", "it", "accountant", "accounts"}
    exclude_names: set = set()
    async for u in db["users"].find(
        {},
        {"_id": 0, "name": 1, "role": 1, "branch_id": 1, "designation": 1, "is_active": 1},
    ):
        nm = (u.get("name") or "").strip().upper()
        if not nm:
            continue
        r = (u.get("role") or "").lower()
        b = (u.get("branch_id") or "").strip().upper()
        dsg = (u.get("designation") or "").upper()
        # Directors / managers / management / HO / explicit non-sales designations
        if (
            r in non_sales_roles
            or b in ("HO", "HEAD OFFICE", "HEADOFFICE")
            or "DIRECTOR" in dsg
            or "ACCOUNT" in dsg
            or "HR" in dsg
            or "CHAIRMAN" in dsg
            or "COO" in dsg
        ):
            exclude_names.add(nm)

    branch_rows = []
    all_branches = set(list(branch_targets.keys()) + list(branch_actuals.keys()))
    for br in all_branches:
        target = round(branch_targets.get(br, 0), 2)
        actual = branch_actuals.get(br, 0)
        gp_actual = branch_gp_actuals.get(br, 0)
        # Branch achievement: sales-based when target > 0; GP-based otherwise
        # (matches the frontend TargetCard logic).
        pct = (actual / target * 100) if target > 0 else 0
        branch_rows.append({
            "type": "branch",
            "name": br,
            "target": target,
            # v212.8 (18/05/2026): full-month un-prorated target so mobile
            # can display both values for clarity.
            "target_full": round(branch_targets_full.get(br, 0), 2),
            "actual": actual,
            "gp_actual": gp_actual,
            "_pct": round(pct, 2),
        })
    # Branch rows ranked by achievement % desc.
    branch_rows.sort(key=lambda r: r.get("_pct", 0), reverse=True)
    for r in branch_rows:
        r.pop("_pct", None)
        items.append(r)

    # --- Salesperson Targets ---
    emp_target_query = {"year": year}
    if target_month_for_lookup and target_month_for_lookup > 0:
        emp_target_query["month"] = target_month_for_lookup
    elif ytd_filter_max_month and ytd_filter_max_month < 12:
        # Year mode for the current year — cap target sum at YTD month so
        # we don't compare YTD actuals against full-year targets.
        emp_target_query["month"] = {"$lte": ytd_filter_max_month}
    if allowed_branches is not None:
        emp_target_query["branch"] = {"$in": allowed_branches}

    emp_targets: Dict[str, float] = {}
    emp_gp_targets: Dict[str, float] = {}
    # Track which months each person has a target for. In year mode we use
    # this to scope their actuals to only those months, so a salesperson
    # who only has a May target doesn't appear as "200% over" when YTD
    # actuals include Jan-May. Apples to apples.
    #
    # We track SALES-target months and GP-target months SEPARATELY because
    # the same salesperson can have (a) GP-only target in April, (b) Sales
    # target in May. Without separation, year mode would compare April+May
    # GP actual against May sales target — meaningless.
    emp_sales_target_months: Dict[str, set] = {}
    emp_gp_target_months: Dict[str, set] = {}
    branch_target_months: Dict[str, set] = {}
    # Provenance — answers "where is this target coming from?" The user
    # explicitly asked: "I want to know from where the target is getting
    # calculated." We surface the LATEST upload's assigned_by + updated_at
    # per salesperson so the UI can show "uploaded 12/05/2026 by superadmin".
    emp_latest_assigned_by: Dict[str, str] = {}
    emp_latest_updated_at: Dict[str, str] = {}
    async for t in db[EMP_TARGETS_COL].find(emp_target_query, {"_id": 0}):
        sp = t["employee_name"]
        st_amt = (t.get("target_amount") or 0)
        gp_amt = (t.get("gp_target_amount") or 0)
        if st_amt:
            emp_targets[sp] = emp_targets.get(sp, 0) + st_amt
        if gp_amt:
            emp_gp_targets[sp] = emp_gp_targets.get(sp, 0) + gp_amt
        m = t.get("month")
        if m:
            m_int = int(m)
            if st_amt:
                emp_sales_target_months.setdefault(sp, set()).add(m_int)
            if gp_amt:
                emp_gp_target_months.setdefault(sp, set()).add(m_int)
            br = (t.get("branch") or "").upper()
            if br and (st_amt or gp_amt):
                branch_target_months.setdefault(br, set()).add(m_int)
        # Provenance: keep the most recent upload timestamp per person.
        # `updated_at` may be a datetime (newer records) or an ISO string
        # (legacy) — coerce to string for safe string-comparison.
        ua_raw = t.get("updated_at")
        ua = str(ua_raw)[:25] if ua_raw else ""
        if ua:
            existing_ua = emp_latest_updated_at.get(sp)
            if (not existing_ua) or (ua > existing_ua):
                emp_latest_updated_at[sp] = ua
                emp_latest_assigned_by[sp] = t.get("assigned_by") or ""

    # Pro-rate salesperson targets for partial ranges.
    # v212.8 (18/05/2026): keep the un-prorated "full month" values too so
    # the mobile UI can display BOTH numbers ("Target: AED 16,300 for 4
    # days · Monthly: AED 112,100"). Pre-fix the user complained that the
    # mobile-displayed target didn't match what was uploaded — the upload
    # was the monthly figure but the UI only showed the prorated slice
    # with no indication it had been scaled.
    emp_targets_full = dict(emp_targets)
    emp_gp_targets_full = dict(emp_gp_targets)
    if target_proration != 1.0:
        emp_targets = {k: v * target_proration for k, v in emp_targets.items()}
        emp_gp_targets = {k: v * target_proration for k, v in emp_gp_targets.items()}

    # In year mode for the current year, scope actuals per-person to the
    # months that person has a target. This makes the year view honest:
    # if you uploaded only May targets, year mode shows May vs May, not
    # May target vs Jan-May YTD actuals (the "in millions" complaint).
    scope_by_person = bool(ytd_filter_max_month) and ytd_filter_max_month < 12

    if scope_by_person:
        # Per-month aggregation — we'll filter rows by per-person months.
        sp_actuals_pipeline = [
            {"$match": match_filter},
            {"$addFields": {
                "_row_gp": SAFE_GP_EXPR,
                "_month": {"$toInt": {"$substr": ["$date", 5, 2]}},
            }},
            {"$group": {
                "_id": {"sp": "$sales_person", "month": "$_month"},
                "actual": {"$sum": "$sales_amount"},
                "gp_actual": {"$sum": "$_row_gp"},
            }}
        ]
        sp_actual_rows = await db[SALES_COL].aggregate(sp_actuals_pipeline).to_list(None)
        sp_actuals: Dict[str, float] = {}
        sp_gp_actuals: Dict[str, float] = {}
        for r in sp_actual_rows:
            sp_name = r["_id"].get("sp")
            mth = r["_id"].get("month")
            if not sp_name or not mth:
                continue
            # Apples-to-apples: count sales actuals only for months that
            # had a SALES target, and GP actuals only for months that had
            # a GP target. Falls back to "count everything" when person
            # has no target uploaded so the leaderboard still shows them.
            sales_months = emp_sales_target_months.get(sp_name)
            gp_months = emp_gp_target_months.get(sp_name)
            has_any_target = bool(sales_months or gp_months)

            if not has_any_target:
                # No target uploaded → use all months (legacy fallback).
                sp_actuals[sp_name] = sp_actuals.get(sp_name, 0) + (r.get("actual") or 0)
                sp_gp_actuals[sp_name] = sp_gp_actuals.get(sp_name, 0) + (r.get("gp_actual") or 0)
            else:
                if sales_months and mth in sales_months:
                    sp_actuals[sp_name] = sp_actuals.get(sp_name, 0) + (r.get("actual") or 0)
                if gp_months and mth in gp_months:
                    sp_gp_actuals[sp_name] = sp_gp_actuals.get(sp_name, 0) + (r.get("gp_actual") or 0)
        sp_actuals = {k: round(v, 2) for k, v in sp_actuals.items()}
        sp_gp_actuals = {k: round(v, 2) for k, v in sp_gp_actuals.items()}
    else:
        sp_actuals_pipeline = [
            {"$match": match_filter},
            {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
            {"$group": {
                "_id": "$sales_person",
                "actual": {"$sum": "$sales_amount"},
                "gp_actual": {"$sum": "$_row_gp"},
            }}
        ]
        sp_actual_rows = await db[SALES_COL].aggregate(sp_actuals_pipeline).to_list(None)
        sp_actuals = {r["_id"]: round(r["actual"], 2) for r in sp_actual_rows if r["_id"]}
        sp_gp_actuals = {r["_id"]: round(r.get("gp_actual", 0) or 0, 2) for r in sp_actual_rows if r["_id"]}

    all_sps = set(list(emp_targets.keys()) + list(emp_gp_targets.keys())
                  + list(sp_actuals.keys()) + list(sp_gp_actuals.keys()))

    # Look up employee_id for every salesperson row in a single batch query
    # so we can render "046 — SAMBASIVA PAILA" instead of just the name. The
    # user explicitly asked: "we can make it emp code not by name."
    name_to_code: Dict[str, str] = {}
    if all_sps:
        async for u in db["users"].find(
            {"name": {"$in": list(all_sps)}},
            {"_id": 0, "employee_id": 1, "name": 1},
        ):
            nm = u.get("name")
            if nm and u.get("employee_id"):
                name_to_code[nm] = u["employee_id"]

    sp_rows = []
    for sp in all_sps:
        if not sp:
            continue
        # Hide directors / managers / management / HO / accounts from the
        # leaderboard — the user asked specifically: "I don't want to show
        # directors or HO employees in the list."
        if sp.strip().upper() in exclude_names:
            continue
        target = round(emp_targets.get(sp, 0), 2)
        gp_target = round(emp_gp_targets.get(sp, 0), 2)
        # v212.8 (18/05/2026): full-month (un-prorated) targets exposed
        # alongside the prorated values so the mobile UI can render
        # "Target: AED 16,300 for 4 days · Monthly: AED 112,100" — fixes the
        # user-reported confusion where the on-screen target didn't match
        # the uploaded value.
        target_full = round(emp_targets_full.get(sp, 0), 2)
        gp_target_full = round(emp_gp_targets_full.get(sp, 0), 2)
        actual = sp_actuals.get(sp, 0)
        gp_actual = sp_gp_actuals.get(sp, 0)
        # Effective achievement %: GP-vs-GP when only gp_target is set
        # (matches frontend TargetCard logic). Sales-vs-sales otherwise.
        if gp_target > 0 and target == 0:
            pct = (gp_actual / gp_target * 100) if gp_target > 0 else 0
        elif target > 0:
            pct = (actual / target * 100) if target > 0 else 0
        else:
            pct = -1  # no target set → push to bottom of the ranking
        # Sorted list of months that contributed to this row's totals — so
        # the UI can render "Calculated from: May 2026" tooltips.
        sales_months_list = sorted(emp_sales_target_months.get(sp, set()))
        gp_months_list = sorted(emp_gp_target_months.get(sp, set()))
        sp_rows.append({
            "type": "salesperson",
            "name": sp,
            "employee_code": name_to_code.get(sp, ""),
            "target": target,
            "gp_target": gp_target,
            # v212.8 (18/05/2026): full-month un-prorated targets so mobile
            # can show both numbers when a custom date range narrows the
            # display.
            "target_full": target_full,
            "gp_target_full": gp_target_full,
            "actual": actual,
            "gp_actual": gp_actual,
            "sales_target_months": sales_months_list,
            "gp_target_months": gp_months_list,
            "last_updated_at": emp_latest_updated_at.get(sp, ""),
            "uploaded_by": emp_latest_assigned_by.get(sp, ""),
            "_pct": round(pct, 2),
        })
    # Salesperson rows ranked by achievement % desc — highest first, no-target
    # rows last.
    sp_rows.sort(key=lambda r: r.get("_pct", 0), reverse=True)
    for r in sp_rows:
        r.pop("_pct", None)
        items.append(r)

    return {
        "items": items,
        "date_from": date_from,
        "date_to": date_to,
        "target_proration": round(target_proration, 4),
    }



@router.get("/v2/studded-purity")
async def get_studded_purity(
    employee_id: str = Query(...),
    article_type: str = Query(..., description="DJW, PRJW, UDJW, or PTJW"),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """Return purity breakdown for a specific studded article type (drill-down level 1)."""
    import calendar

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    at = article_type.strip().upper()
    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": at,
    }
    if branch:
        selected = [b.strip().upper() for b in branch.split(",") if b.strip()]
        expanded = set()
        for cn in selected:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": "$purity",
            "net_amount": {"$sum": "$net_amount"},
            "gross_wt": {"$sum": "$gross_wt"},
            "profit": {"$sum": "$profit"},
            "count": {"$sum": 1},
            "invoices": {"$addToSet": "$invoice_no"},
        }},
        {"$sort": {"net_amount": -1}},
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    purities = []
    for r in rows:
        purity_label = r["_id"] or "OTHER"
        purities.append({
            "purity": purity_label,
            "net_amount": round(r["net_amount"], 2),
            "gross_wt": round(r["gross_wt"], 3),
            "profit": round(r["profit"], 2),
            "count": r["count"],
            "bills": len(r.get("invoices", [])),
        })

    return {
        "article_type": at,
        "label": ARTICLE_LABELS.get(at, at),
        "purities": purities,
    }


@router.get("/v2/purity-products")
async def get_purity_products(
    employee_id: str = Query(...),
    purity: str = Query(..., description="e.g. 22K, 24K, 18K"),
    article_type: Optional[str] = Query(None, description="Specific article type e.g. DJW, GJW. Defaults to gold types."),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    # v213.15 (19/05/2026): same group_by toolkit as the leaf-level
    # `/v2/stock-detail` endpoint. Lets the user pivot the "22K Products"
    # screen by Supplier / Sub-Brand / Collection / Gender / Category /
    # Sub-Category / Metal Color, instead of being locked to product name.
    group_by: Optional[str] = Query(
        None,
        description="One of: product (default) | supplier_name | sub_brand | collection | gender | category | sub_category | metal_color. When set to anything other than 'product', the rows are aggregated by that field instead.",
    ),
):
    """Return product-level breakdown for a given purity (drill-down level 2).

    v213.15: When `group_by` is supplied (and not 'product'), the same
    aggregation is pivoted onto that field instead — so the "22K Products"
    screen can show Supplier-rollups, Collection-rollups, etc. without
    leaving the modal.
    """
    import calendar

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Determine which article types to filter
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES)

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "purity": purity.upper(),
    }
    if branch:
        selected = [b.strip().upper() for b in branch.split(",") if b.strip()]
        expanded = set()
        for cn in selected:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    # v213.15: resolve the group key. Whitelist for safety.
    GROUP_FIELDS = {
        "product": "$product",
        "supplier_name": "$supplier_name",
        "sub_brand": "$sub_brand",
        "collection": "$collection",
        "gender": "$gender",
        "category": "$category",
        "sub_category": "$sub_category",
        "metal_color": "$metal_color",
    }
    gb_key = (group_by or "product").strip().lower()
    if gb_key not in GROUP_FIELDS:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"group_by must be one of {sorted(GROUP_FIELDS)}")
    group_field = GROUP_FIELDS[gb_key]

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": group_field,
            "gross_wt": {"$sum": "$gross_wt"},
            "net_amount": {"$sum": "$net_amount"},
            "diamond_carat": {"$sum": {"$ifNull": ["$diamond_carat", 0]}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"net_amount": -1}},
        {"$limit": 100 if gb_key != "product" else 50},
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    products = []
    for r in rows:
        name = r["_id"] or "UNKNOWN"
        products.append({
            "product": name,  # client always reads `product` — even when grouped by something else, the label sits here.
            "gross_wt": round(r["gross_wt"], 3),
            "net_amount": round(r["net_amount"], 2),
            "diamond_carat": round(r.get("diamond_carat", 0), 3),
            "count": r["count"],
        })

    return {"purity": purity.upper(), "group_by": gb_key, "products": products}

@router.get("/v2/dashboard-pivot")
async def dashboard_pivot(
    employee_id: str = Query(...),
    dimension: str = Query("supplier_name", description="Field to group by: product | supplier_name | sub_brand | collection | gender | category | sub_category | metal_color | purity | branch | article_type | employee"),
    article_type: Optional[str] = Query(None, description="Optional pre-filter — same multi-select as the dashboard"),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """v213.17 (19/05/2026): Dashboard-level Pivot View — collapses ALL
    sales matching the dashboard filters down to one table grouped by ANY
    dimension. Lets directors answer 'which supplier is killing this
    month?' / 'which collection drove April growth?' / 'which gender
    skew is dominant for 22K?' without drilling into individual products.
    """
    import calendar
    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    match_filter: dict = {"date": {"$gte": date_from, "$lte": date_to}}
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
        if at_list:
            match_filter["article_type"] = {"$in": at_list}
    if branch:
        selected = [b.strip().upper() for b in branch.split(",") if b.strip()]
        expanded = set()
        for cn in selected:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    DIM_FIELDS = {
        "product":       "$product",
        "supplier_name": "$supplier_name",
        "sub_brand":     "$sub_brand",
        "collection":    "$collection",
        "gender":        "$gender",
        "category":      "$category",
        "sub_category":  "$sub_category",
        "metal_color":   "$metal_color",
        "purity":        "$purity",
        "branch":        "$branch",
        "article_type":  "$article_type",
        "employee":      "$employee_name",
    }
    key = (dimension or "supplier_name").strip().lower()
    if key not in DIM_FIELDS:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"dimension must be one of {sorted(DIM_FIELDS)}")
    group_field = DIM_FIELDS[key]

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": group_field,
            "items":      {"$sum": 1},
            "pcs":        {"$sum": {"$ifNull": ["$pcs", 1]}},
            "gross_wt":   {"$sum": {"$ifNull": ["$gross_wt", 0]}},
            "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
        }},
        {"$sort": {"net_amount": -1}},
        {"$limit": 200},
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    total_amt = sum(r["net_amount"] for r in rows) or 0
    total_wt  = sum(r["gross_wt"]   for r in rows) or 0
    total_items = sum(r["items"]    for r in rows) or 0

    out = []
    for r in rows:
        amt = r["net_amount"] or 0
        out.append({
            "key":         r["_id"] or "UNKNOWN",
            "items":       int(r["items"] or 0),
            "pcs":         int(r["pcs"] or 0),
            "gross_wt":    round(r["gross_wt"] or 0, 3),
            "net_amount":  round(amt, 2),
            "share_pct":   round((amt / total_amt * 100) if total_amt else 0, 2),
        })

    return {
        "dimension": key,
        "totals": {
            "items":      total_items,
            "gross_wt":   round(total_wt, 3),
            "net_amount": round(total_amt, 2),
            "rows":       len(out),
        },
        "rows": out,
    }


@router.get("/v2/dashboard-pivot-export")
async def export_dashboard_pivot(
    employee_id: str = Query(...),
    dimension: str = Query("supplier_name"),
    article_type: Optional[str] = Query(None),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    sort: str = Query("amount", description="amount | weight | items | name"),
    sort_dir: str = Query("desc"),
    search: Optional[str] = Query(None),
):
    """v213.17 — Export of the dashboard pivot view as XLSX or PDF."""
    if format.lower() not in ("xlsx", "pdf"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="format must be 'xlsx' or 'pdf'")

    data = await dashboard_pivot(
        employee_id=employee_id, dimension=dimension, article_type=article_type,
        period=period, year=year, month=month, from_date=from_date,
        to_date=to_date, branch=branch,
    )
    rows = list(data.get("rows") or [])

    if search and search.strip():
        q = search.strip().upper()
        rows = [r for r in rows if q in str(r.get("key", "")).upper()]
    sort_map = {
        "amount": lambda r: r.get("net_amount", 0),
        "weight": lambda r: r.get("gross_wt", 0),
        "items":  lambda r: r.get("items", 0),
        "name":   lambda r: str(r.get("key", "")).upper(),
    }
    rows.sort(key=sort_map.get(sort.lower(), sort_map["amount"]), reverse=(sort_dir.lower() != "asc"))

    total_amt   = sum(r.get("net_amount", 0) for r in rows)
    total_wt    = sum(r.get("gross_wt",   0) for r in rows)
    total_items = sum(r.get("items",      0) for r in rows)

    from helpers.date_format import fmt_range, fmt_month
    if period == "custom" and from_date and to_date:
        period_label = fmt_range(from_date, to_date)
    elif month and year:
        period_label = fmt_month(year, month)
    else:
        period_label = str(year)
    dim_label = {
        "product": "Product", "supplier_name": "Supplier", "sub_brand": "Sub-Brand",
        "collection": "Collection", "gender": "Gender", "category": "Category",
        "sub_category": "Sub-Category", "metal_color": "Metal Color",
        "purity": "Purity", "branch": "Branch", "article_type": "Article Type",
        "employee": "Employee",
    }.get(dimension, dimension)

    import re as _re
    safe_dim = _re.sub(r"[^A-Za-z0-9]+", "", dim_label)
    base_fname = f"Pivot_by_{safe_dim}_{period_label.replace('/', '-').replace(' → ', '_').replace(' ', '_')}"

    _dubai_label = (datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')

    if format.lower() == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        import io as _io

        wb = Workbook()
        ws = wb.active
        ws.title = f"By {dim_label}"[:31]
        ws['A1'] = f"Nishka Jewellery — Pivot by {dim_label}"
        ws['A1'].font = Font(size=14, bold=True, color='1A1A2E')
        ws.merge_cells('A1:F1')
        ws['A2'] = f"Period: {period_label}"
        ws['A2'].font = Font(size=10, color='6B7280', italic=True)
        ws.merge_cells('A2:F2')

        ws['A4'] = "TOTAL ITEMS";   ws['A4'].font = Font(size=9, bold=True, color='2E7D32')
        ws['B4'] = int(total_items)
        ws['C4'] = "TOTAL WEIGHT";  ws['C4'].font = Font(size=9, bold=True, color='D4A017')
        ws['D4'] = f"{total_wt:.3f} g"
        ws['E4'] = "TOTAL AMOUNT";  ws['E4'].font = Font(size=9, bold=True, color='1565C0')
        ws['F4'] = f"AED {total_amt:,.2f}"

        headers = ["#", dim_label, "Items", "Weight (g)", "Amount (AED)", "% Amount"]
        for i, h in enumerate(headers, 1):
            c = ws.cell(row=6, column=i, value=h)
            c.font = Font(size=10, bold=True, color='FFFFFF')
            c.fill = PatternFill(start_color='1A1A2E', end_color='1A1A2E', fill_type='solid')
            c.alignment = Alignment(horizontal='center', vertical='center')

        thin = Side(border_style="thin", color="E5E7EB")
        for i, r in enumerate(rows, 1):
            rownum = 6 + i
            pct = (r.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
            ws.cell(row=rownum, column=1, value=i)
            ws.cell(row=rownum, column=2, value=str(r.get("key", "UNKNOWN")))
            ws.cell(row=rownum, column=3, value=int(r.get("items", 0)))
            ws.cell(row=rownum, column=4, value=round(r.get("gross_wt", 0), 3))
            ws.cell(row=rownum, column=5, value=round(r.get("net_amount", 0), 2))
            ws.cell(row=rownum, column=6, value=f"{pct:.1f}%")
            for col in range(1, 7):
                ws.cell(row=rownum, column=col).border = Border(top=thin, bottom=thin, left=thin, right=thin)

        for i, w in enumerate([5, 38, 10, 14, 18, 12], 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        ws.cell(row=6 + len(rows) + 2, column=1,
                value=f"Generated on {_dubai_label} | Nishka One · sort={sort}/{sort_dir}" + (f" · search='{search}'" if search else "")).font = Font(size=8, color='94A3B8')

        out = _io.BytesIO()
        wb.save(out)
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{base_fname}.xlsx"'},
        )

    # PDF
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors as _c
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    import io as _io

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Title"], fontSize=15, alignment=0)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, textColor=_c.HexColor("#6B7280"), spaceAfter=10)
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=9, leading=11)
    cell_r = ParagraphStyle("CellR", parent=styles["Normal"], fontSize=9, leading=11, alignment=2)

    buf = _io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28,
                            topMargin=28, bottomMargin=28, title=f"Pivot by {dim_label}")
    story: list = []
    story.append(Paragraph(f"Nishka Jewellery — Pivot by {dim_label}", title_style))
    sub_bits = [f"Period: {period_label}"]
    if branch: sub_bits.append(f"Branch: {branch}")
    if search: sub_bits.append(f"Search: '{search}'")
    sub_bits.append(f"Sort: {sort} / {sort_dir}")
    story.append(Paragraph(" &nbsp; · &nbsp; ".join(sub_bits), sub_style))

    totals_data = [[
        Paragraph(f"<b>Rows</b><br/><font color='#2E7D32' size='12'>{len(rows)}</font>", cell),
        Paragraph(f"<b>Items</b><br/><font color='#2E7D32' size='12'>{int(total_items):,}</font>", cell),
        Paragraph(f"<b>Weight</b><br/><font color='#D4A017' size='12'>{total_wt:,.3f} g</font>", cell),
        Paragraph(f"<b>Amount</b><br/><font color='#1565C0' size='12'>AED {total_amt:,.2f}</font>", cell),
    ]]
    t_totals = Table(totals_data, colWidths=[100, 130, 150, 170])
    t_totals.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _c.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, _c.HexColor("#E5E7EB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, _c.HexColor("#E5E7EB")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(t_totals)
    story.append(Spacer(1, 10))

    head = [Paragraph("<b>#</b>", cell), Paragraph(f"<b>{dim_label}</b>", cell),
            Paragraph("<b>Items</b>", cell_r), Paragraph("<b>Weight (g)</b>", cell_r),
            Paragraph("<b>Amount (AED)</b>", cell_r), Paragraph("<b>% Amt</b>", cell_r)]
    rows_data = [head]
    for i, r in enumerate(rows, 1):
        pct = (r.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
        rows_data.append([
            Paragraph(str(i), cell),
            Paragraph(str(r.get("key", "UNKNOWN"))[:48], cell),
            Paragraph(f"{int(r.get('items', 0)):,}", cell_r),
            Paragraph(f"{r.get('gross_wt', 0):.3f}", cell_r),
            Paragraph(f"{r.get('net_amount', 0):,.2f}", cell_r),
            Paragraph(f"{pct:.1f}%", cell_r),
        ])
    t = Table(rows_data, colWidths=[28, 220, 55, 75, 90, 55], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), _c.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, _c.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_c.white, _c.HexColor("#F8FAFC")]),
    ]))
    story.append(t)
    story.append(Spacer(1, 14))
    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=_c.HexColor("#94A3B8"))
    story.append(Paragraph(f"Generated on {_dubai_label} | Nishka One · {len(rows)} rows · sort={sort}/{sort_dir}", footer_style))

    doc.build(story)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{base_fname}.pdf"'},
    )



@router.get("/v2/purity-products-export")
async def export_purity_products(
    employee_id: str = Query(...),
    purity: str = Query(..., description="e.g. 22K, 24K, 18K"),
    article_type: Optional[str] = Query(None),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    sort: str = Query("amount", description="amount | weight | items"),
    sort_dir: str = Query("desc", description="asc | desc"),
    search: Optional[str] = Query(None, description="Substring filter on product name"),
    top_movers_only: bool = Query(False, description="If true, keep only the top 80% by amount (fast movers)"),
    # v213.15 (19/05/2026): forward `group_by` so the exported file matches
    # the on-screen pivot (Supplier / Sub-Brand / Collection / etc.).
    group_by: Optional[str] = Query("product", description="product (default) | supplier_name | sub_brand | collection | gender | category | sub_category | metal_color"),
):
    """v213.10 (19/05/2026): Excel/PDF export of the purity-products SUMMARY
    (e.g., the "22K Products" page in the mobile app). Aggregates by product
    name and returns one row per category (22 KARAT CHAIN / 22 KARAT NECKLACE
    / ...) with: items count, weight, amount, % shares.

    Honours the same Sort + Search + Fast-Movers filters the user selected
    on the mobile screen so the file matches what they see. Distinct from
    `/v2/stock-detail-export` which dumps individual line items (SKUs).
    """
    if format.lower() not in ("xlsx", "pdf"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="format must be 'xlsx' or 'pdf'")

    # Reuse the existing aggregation by calling get_purity_products directly.
    summary = await get_purity_products(
        employee_id=employee_id, purity=purity, article_type=article_type,
        period=period, year=year, month=month, from_date=from_date,
        to_date=to_date, branch=branch, group_by=group_by,
    )
    products = list(summary.get("products") or [])

    # Apply search filter (case-insensitive substring on product name).
    if search:
        q = search.strip().upper()
        products = [p for p in products if q in (p.get("product") or "").upper()]

    # Apply sort.
    sort_key_map = {
        "amount": lambda p: p.get("net_amount", 0) or 0,
        "weight": lambda p: p.get("gross_wt", 0) or 0,
        "items":  lambda p: p.get("count", 0) or 0,
        "name":   lambda p: (p.get("product") or "").upper(),
    }
    key_fn = sort_key_map.get(sort.lower(), sort_key_map["amount"])
    products.sort(key=key_fn, reverse=(sort_dir.lower() != "asc"))

    # Fast-movers: keep rows whose cumulative amount % stays under 80.
    if top_movers_only and products:
        total_amt = sum((p.get("net_amount", 0) or 0) for p in products)
        if total_amt > 0:
            cum = 0.0
            cut = []
            for p in products:
                cum += (p.get("net_amount", 0) or 0)
                cut.append(p)
                if (cum / total_amt) * 100 >= 80:
                    break
            products = cut

    total_wt = sum((p.get("gross_wt", 0) or 0) for p in products)
    total_amt = sum((p.get("net_amount", 0) or 0) for p in products)
    total_items = sum((p.get("count", 0) or 0) for p in products)

    # v213.16 (19/05/2026): Use shared `fmt_*` helpers for user-facing
    # dates — see /app/memory/DEV_CONVENTIONS.md rule #1. Internal ISO
    # representation stays untouched.
    from helpers.date_format import fmt_range, fmt_month
    if period == "custom" and from_date and to_date:
        period_label = fmt_range(from_date, to_date)        # "01/05/2026 → 17/05/2026"
    elif month and year:
        period_label = fmt_month(year, month)               # "May 2026"
    elif year:
        period_label = str(year)
    else:
        period_label = period

    # Pretty filename slug: "22K_Products_May_2026.xlsx".
    import calendar as _cal, re as _re
    _safe_purity = _re.sub(r'[^A-Za-z0-9]+', '', (purity or 'ALL').upper())
    if month and year:
        _label = f"{_cal.month_name[month][:3]}_{year}"
    elif year:
        _label = str(year)
    else:
        _label = "report"
    base_fname = f"{_safe_purity}_Products_{_label}"

    if format.lower() == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        import io as _io

        wb = Workbook()
        ws = wb.active
        ws.title = f"{purity.upper()} Products"

        # Header
        ws['A1'] = f"Nishka Jewellery — {purity.upper()} Products Summary"
        ws['A1'].font = Font(size=14, bold=True, color='1A1A2E')
        ws.merge_cells('A1:F1')
        ws['A2'] = f"Period: {period_label}"
        ws['A2'].font = Font(size=10, color='6B7280', italic=True)
        ws.merge_cells('A2:F2')

        # Totals strip
        ws['A4'] = "TOTAL ITEMS"
        ws['A4'].font = Font(size=9, bold=True, color='2E7D32')
        ws['B4'] = total_items
        ws['C4'] = "TOTAL WEIGHT"
        ws['C4'].font = Font(size=9, bold=True, color='D4A017')
        ws['D4'] = f"{total_wt:.3f} g"
        ws['E4'] = "TOTAL AMOUNT"
        ws['E4'].font = Font(size=9, bold=True, color='1565C0')
        ws['F4'] = f"AED {total_amt:,.2f}"

        # Column headers
        headers = ["#", "Product", "Items", "Weight (g)", "Amount (AED)", "% Amount"]
        for col_idx, h in enumerate(headers, 1):
            c = ws.cell(row=6, column=col_idx, value=h)
            c.font = Font(size=10, bold=True, color='FFFFFF')
            c.fill = PatternFill(start_color='1A1A2E', end_color='1A1A2E', fill_type='solid')
            c.alignment = Alignment(horizontal='center', vertical='center')

        thin = Side(border_style="thin", color="E5E7EB")
        for i, p in enumerate(products, 1):
            r = 6 + i
            pct = (p.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
            ws.cell(row=r, column=1, value=i)
            ws.cell(row=r, column=2, value=p.get("product") or "UNKNOWN")
            ws.cell(row=r, column=3, value=int(p.get("count") or 0))
            ws.cell(row=r, column=4, value=round(p.get("gross_wt") or 0, 3))
            ws.cell(row=r, column=5, value=round(p.get("net_amount") or 0, 2))
            ws.cell(row=r, column=6, value=f"{pct:.1f}%")
            for col in range(1, 7):
                cell = ws.cell(row=r, column=col)
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                cell.alignment = Alignment(horizontal='left' if col == 2 else 'right')

        # Column widths
        widths = [5, 38, 10, 14, 18, 12]
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        # Footer — Asia/Dubai timestamp (see v213.8)
        _dubai_label = (datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')
        footer_r = 6 + len(products) + 2
        ws.cell(row=footer_r, column=1, value=f"Generated on {_dubai_label} | Nishka One · sort={sort}/{sort_dir}" + (f" · search='{search}'" if search else "") + (" · top-movers-only" if top_movers_only else "")).font = Font(size=8, color='94A3B8')

        out = _io.BytesIO()
        wb.save(out)
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{base_fname}.xlsx"'},
        )

    # PDF format
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors as _c
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    import io as _io

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Title"], fontSize=15, alignment=0)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, textColor=_c.HexColor("#6B7280"), spaceAfter=10)
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=9, leading=11)
    cell_r = ParagraphStyle("CellR", parent=styles["Normal"], fontSize=9, leading=11, alignment=2)

    buf = _io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28,
                            topMargin=28, bottomMargin=28, title=f"{purity.upper()} Products")
    story: list = []
    story.append(Paragraph(f"Nishka Jewellery — {purity.upper()} Products", title_style))
    sub_bits = [f"Period: {period_label}"]
    if branch: sub_bits.append(f"Branch: {branch}")
    if search: sub_bits.append(f"Search: '{search}'")
    if top_movers_only: sub_bits.append("Top movers (80%) only")
    sub_bits.append(f"Sort: {sort} / {sort_dir}")
    story.append(Paragraph(" &nbsp; · &nbsp; ".join(sub_bits), sub_style))

    # Totals strip
    totals_data = [[
        Paragraph(f"<b>Items</b><br/><font color='#2E7D32' size='12'>{total_items}</font>", cell),
        Paragraph(f"<b>Weight</b><br/><font color='#D4A017' size='12'>{total_wt:.3f} g</font>", cell),
        Paragraph(f"<b>Amount</b><br/><font color='#1565C0' size='12'>AED {total_amt:,.2f}</font>", cell),
    ]]
    t_totals = Table(totals_data, colWidths=[170, 170, 200])
    t_totals.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _c.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, _c.HexColor("#E5E7EB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, _c.HexColor("#E5E7EB")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(t_totals)
    story.append(Spacer(1, 12))

    # Main table
    head = [Paragraph(f"<b>#</b>", cell),
            Paragraph(f"<b>Product</b>", cell),
            Paragraph(f"<b>Items</b>", cell_r),
            Paragraph(f"<b>Weight (g)</b>", cell_r),
            Paragraph(f"<b>Amount (AED)</b>", cell_r),
            Paragraph(f"<b>% Amt</b>", cell_r)]
    rows_data = [head]
    for i, p in enumerate(products, 1):
        pct = (p.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
        rows_data.append([
            Paragraph(str(i), cell),
            Paragraph((p.get("product") or "UNKNOWN")[:48], cell),
            Paragraph(f"{int(p.get('count') or 0):,}", cell_r),
            Paragraph(f"{(p.get('gross_wt') or 0):.3f}", cell_r),
            Paragraph(f"{(p.get('net_amount') or 0):,.2f}", cell_r),
            Paragraph(f"{pct:.1f}%", cell_r),
        ])
    t = Table(rows_data, colWidths=[28, 220, 55, 75, 90, 55], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), _c.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, _c.HexColor("#E5E7EB")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_c.white, _c.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)

    # Footer
    _dubai_label = (datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')
    story.append(Spacer(1, 14))
    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=_c.HexColor("#94A3B8"))
    story.append(Paragraph(f"Generated on {_dubai_label} | Nishka One · {len(products)} rows · sort={sort}/{sort_dir}", footer_style))

    doc.build(story)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{base_fname}.pdf"'},
    )





@router.get("/v2/product-categories")
async def get_product_categories(
    employee_id: str = Query(...),
    product: str = Query(..., description="Product name e.g. '22 KARAT CHAIN'"),
    purity: str = Query(..., description="e.g. 22K, 18K"),
    article_type: Optional[str] = Query(None, description="Specific article type e.g. DJW, GJW."),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """Return category breakdown for a given product+purity (drill-down level 3)."""
    import calendar

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES)

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "purity": purity.upper(),
        "product": product,
    }
    if branch:
        selected = [b.strip().upper() for b in branch.split(",") if b.strip()]
        expanded = set()
        for cn in selected:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": "$category",
            "gross_wt": {"$sum": "$gross_wt"},
            "net_amount": {"$sum": "$net_amount"},
            "diamond_carat": {"$sum": {"$ifNull": ["$diamond_carat", 0]}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"net_amount": -1}},
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    categories = []
    for r in rows:
        cat_name = r["_id"] or "UNKNOWN CATEGORY"
        categories.append({
            "category": cat_name,
            "gross_wt": round(r["gross_wt"], 3),
            "net_amount": round(r["net_amount"], 2),
            "diamond_carat": round(r.get("diamond_carat", 0), 3),
            "count": r["count"],
        })

    return {"product": product, "purity": purity.upper(), "categories": categories}


@router.get("/v2/stock-detail")
async def get_stock_detail(
    employee_id: str = Query(...),
    purity: str = Query(..., description="22K / 24K / 18K / 14K — required so the result set stays bounded"),
    product: Optional[str] = Query(None, description="Optional narrower filter, e.g. '22 KARAT CHAIN'"),
    article_type: Optional[str] = Query(None, description="GJW / GCGB / DJW / PRJW / UDJW / PTJW. Defaults to gold types when omitted."),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    group_by: Optional[str] = Query(
        None,
        description="One of: supplier_name | sub_brand | collection | gender | category | sub_category | metal_color. "
                    "When set, returns grouped totals only (no individual line items)."
    ),
    limit: int = Query(500, le=2000, description="Max line items returned in flat mode (safety cap)."),
):
    """Level-4 stock-item drill-down for the Gold Weight Breakdown (and Studded
    when article_type is overridden). Returns per-item rows in flat mode, or
    aggregated buckets when `group_by` is set so the user can pivot on
    supplier / sub-brand / collection / gender / category / sub-category /
    metal-color with one tap.

    User-approved scope (18/05/2026 ask_human): "I want stock details — what is
    sold — category, supplier name, sub-brand, gender, sub-category, metal
    color, collection-wise". Honours the active period filter and the user's
    branch-scope privacy (only branches the user is allowed to see are
    aggregated; data leakage to unauthorised branches is impossible).
    """
    import calendar
    from helpers.branch_scope import get_user_allowed_branches

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Article-type scope. Default = gold (GJW + GCGB) so the Gold Weight
    # Breakdown drill-down doesn't accidentally include studded rows that
    # happen to share the same Excel sheet.
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES)

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "purity": purity.upper(),
    }
    if product:
        match_filter["product"] = product

    # v212.2: branch scope — apply user privacy FIRST, then the explicit
    # `branch` query filter on top. A user limited to HAMDAN cannot get
    # KARAMA data even if they spoof the URL.
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_upper = {(b or "").strip().upper() for b in (allowed or [])}
    requested_upper: set | None = None
    if branch:
        requested_upper = {b.strip().upper() for b in branch.split(",") if b.strip()}
        if allowed_upper and not requested_upper.issubset(allowed_upper):
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Requested branches outside your scope.")
    final_branches = (requested_upper or allowed_upper)
    if final_branches:
        expanded: set = set()
        for cn in final_branches:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    # Grouped mode — one bucket per distinct value of the chosen attribute.
    GROUPABLE = {
        "supplier_name": "$supplier_name",
        "sub_brand": "$sub_brand",
        "collection": "$collection",
        "gender": "$gender",
        "category": "$category",
        "sub_category": "$sub_category",
        "metal_color": "$metal_color",
    }
    if group_by:
        if group_by not in GROUPABLE:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail=f"group_by must be one of {sorted(GROUPABLE)}")
        pipeline = [
            {"$match": match_filter},
            {"$group": {
                "_id": GROUPABLE[group_by],
                "gross_wt": {"$sum": "$gross_wt"},
                "net_amount": {"$sum": "$net_amount"},
                "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
                "items": {"$sum": 1},
            }},
            {"$sort": {"net_amount": -1}},
        ]
        rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
        groups = []
        for r in rows:
            key = r["_id"] or "—"
            groups.append({
                "key": str(key),
                "gross_wt": round(r.get("gross_wt", 0) or 0, 3),
                "net_amount": round(r.get("net_amount", 0) or 0, 2),
                "pcs": int(r.get("pcs", 0) or 0),
                "items": r.get("items", 0),
            })
        totals = {
            "items": sum(g["items"] for g in groups),
            "pcs": sum(g["pcs"] for g in groups),
            "gross_wt": round(sum(g["gross_wt"] for g in groups), 3),
            "net_amount": round(sum(g["net_amount"] for g in groups), 2),
        }
        return {
            "mode": "grouped", "group_by": group_by, "purity": purity.upper(),
            "product": product, "totals": totals, "groups": groups,
        }

    # Flat mode — return up to `limit` individual line items, sorted by amount desc.
    pipeline = [
        {"$match": match_filter},
        {"$sort": {"net_amount": -1}},
        {"$limit": limit},
        {"$project": {
            "_id": 0,
            "branch": 1,
            "date": 1,
            "invoice_no": 1,
            "article_code": "$article_code",   # may be missing → null
            "barcode": {"$ifNull": ["$barcode", ""]},
            "product": {"$ifNull": ["$product", ""]},
            # v212.2 (18/05/2026): use $ifNull on every stock attribute so
            # rows ingested before the v212.2 importer still produce a
            # consistent JSON shape (empty string instead of missing key).
            # Frontend treats "" as "no value" and hides the chip.
            "category": {"$ifNull": ["$category", ""]},
            "sub_category": {"$ifNull": ["$sub_category", ""]},
            "supplier_name": {"$ifNull": ["$supplier_name", ""]},
            "sub_brand": {"$ifNull": ["$sub_brand", ""]},
            "gender": {"$ifNull": ["$gender", ""]},
            "metal_color": {"$ifNull": ["$metal_color", ""]},
            "collection": {"$ifNull": ["$collection", ""]},
            "gross_wt": 1,
            "net_amount": 1,
            "pcs": {"$ifNull": ["$pcs", 1]},
        }},
    ]
    items = await db[SALES_COL].aggregate(pipeline).to_list(None)
    # Round numerics for display
    for it in items:
        it["gross_wt"] = round(it.get("gross_wt", 0) or 0, 3)
        it["net_amount"] = round(it.get("net_amount", 0) or 0, 2)
        it["pcs"] = int(it.get("pcs", 1) or 1)

    # Compute totals from the *filtered* match (not just the page) so the
    # summary doesn't lie when limit truncates.
    totals_agg = await db[SALES_COL].aggregate([
        {"$match": match_filter},
        {"$group": {
            "_id": None,
            "items": {"$sum": 1},
            "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_amount": {"$sum": "$net_amount"},
        }},
    ]).to_list(1)
    totals = totals_agg[0] if totals_agg else {"items": 0, "pcs": 0, "gross_wt": 0, "net_amount": 0}
    totals.pop("_id", None)
    totals = {
        "items": int(totals.get("items", 0) or 0),
        "pcs": int(totals.get("pcs", 0) or 0),
        "gross_wt": round(totals.get("gross_wt", 0) or 0, 3),
        "net_amount": round(totals.get("net_amount", 0) or 0, 2),
    }
    return {
        "mode": "flat", "purity": purity.upper(), "product": product,
        "totals": totals,
        "returned": len(items),
        "truncated": len(items) >= limit and totals["items"] > len(items),
        "items": items,
    }


@router.get("/v2/stock-velocity-radar")
async def stock_velocity_radar(
    employee_id: str = Query(...),
    months: int = Query(6, ge=3, le=12, description="History window (months) — last N months including current"),
    article_type: Optional[str] = Query(None, description="Restrict to gold (GJW,GCGB), studded (DJW,PRJW,UDJW,PTJW), or one specific code"),
    min_total_pcs: int = Query(5, ge=1, description="Hide tiny combos with fewer total pieces in the window"),
    limit: int = Query(15, ge=1, le=50, description="Top N rows returned per tier"),
):
    """v212.3 (18/05/2026) — Sales-velocity radar for buyers.

    User-asked for "Fading Stars / Slow Movers / Hidden Gems" without
    inventory data (we don't track stock-on-hand). The radar derives all
    three insights from PURELY the monthly sales velocity per
    `(supplier_name × sub_brand × collection)` combination over the last N
    months. Each combo is classified into ONE of:

      • **fading**  — was selling (prior-3-month avg ≥ 20 pcs) but the
                      most recent 3 months collapsed to < 50% of that avg.
                      Buyer ammunition: "We bought from X, it stopped moving."
      • **slow**    — never broke through (max single-month pcs < 10) but
                      we have at least `min_total_pcs` in the window.
                      Candidates for return/exchange negotiations.
      • **gem**     — rising star (recent-3 avg ≥ 1.5× prior-3 avg AND
                      prior baseline ≥ 5 pcs/month so we're not flagging
                      noise). Worth re-ordering aggressively.

    Branch-scope privacy applies through the standard `get_user_allowed_branches`
    filter — directors only see combos sold in branches they're allowed to view.

    Returns per-tier lists sorted by impact (biggest drop for fading,
    biggest absolute volume for slow, biggest absolute gain for gems).
    """
    import calendar
    from datetime import date as _date, timedelta
    from helpers.branch_scope import get_user_allowed_branches

    # Build the month window — last `months` calendar months including today
    today = _date.today()
    month_starts: list[str] = []
    y, m = today.year, today.month
    for _ in range(months):
        month_starts.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    month_starts.reverse()  # oldest → newest, e.g. ["2025-12", "2026-01", ..., "2026-05"]
    date_from = f"{month_starts[0]}-01"
    last_year, last_month = map(int, month_starts[-1].split("-"))
    last_day = calendar.monthrange(last_year, last_month)[1]
    date_to = f"{month_starts[-1]}-{last_day:02d}"

    # Article-type scope. Default = gold + studded (the only article types
    # whose rows carry the stock attribute fields).
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES) + list(STUDDED_TYPES)

    match_filter: dict = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        # Combos with no supplier/collection/sub_brand are noise — exclude
        # them from the radar entirely so buyers see actionable rows.
        "supplier_name": {"$nin": [None, ""]},
    }

    # Branch scope — same rule as the rest of the dashboard.
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_upper = {(b or "").strip().upper() for b in (allowed or [])}
    if allowed_upper:
        expanded: set = set()
        for cn in allowed_upper:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    # Aggregate monthly pieces & amount per combo. Use $substrBytes on the
    # ISO date string (cheap — index-friendly) to bucket by month.
    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {
                "supplier": "$supplier_name",
                "sub_brand": {"$ifNull": ["$sub_brand", ""]},
                "collection": {"$ifNull": ["$collection", ""]},
                "month": {"$substrBytes": ["$date", 0, 7]},
            },
            "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
            "net_amount": {"$sum": "$net_amount"},
        }},
    ]
    rows = await db[SALES_COL].aggregate(pipeline, allowDiskUse=True).to_list(None)

    # Reshape: combo_key -> {month -> {pcs, net_amount}}
    combos: dict[tuple, dict] = {}
    for r in rows:
        k = r["_id"]
        combo_key = (k.get("supplier") or "", k.get("sub_brand") or "", k.get("collection") or "")
        c = combos.setdefault(combo_key, {})
        c[k["month"]] = {"pcs": r.get("pcs", 0), "net_amount": r.get("net_amount", 0)}

    # Classify each combo. Split window into prior half (oldest months) vs
    # recent half (newest months). For 6 months: prior = first 3, recent = last 3.
    half = months // 2
    prior_months = month_starts[:half]
    recent_months = month_starts[half:]

    def _avg(monthly, keys, field):
        vals = [(monthly.get(k) or {}).get(field, 0) for k in keys]
        return (sum(vals) / len(vals)) if vals else 0.0

    fading, slow, gem = [], [], []
    for combo_key, monthly in combos.items():
        supplier, sub_brand, collection = combo_key
        total_pcs = sum((m or {}).get("pcs", 0) for m in monthly.values())
        if total_pcs < min_total_pcs:
            continue
        total_amount = sum((m or {}).get("net_amount", 0) for m in monthly.values())
        max_monthly_pcs = max(((m or {}).get("pcs", 0) for m in monthly.values()), default=0)
        prior_avg_pcs = _avg(monthly, prior_months, "pcs")
        recent_avg_pcs = _avg(monthly, recent_months, "pcs")
        prior_avg_amt = _avg(monthly, prior_months, "net_amount")
        recent_avg_amt = _avg(monthly, recent_months, "net_amount")
        drop_pct = ((recent_avg_pcs - prior_avg_pcs) / prior_avg_pcs * 100) if prior_avg_pcs > 0 else 0.0

        row = {
            "supplier": supplier,
            "sub_brand": sub_brand or "—",
            "collection": collection or "—",
            "total_pcs": int(total_pcs),
            "total_amount": round(total_amount, 2),
            "max_monthly_pcs": int(max_monthly_pcs),
            "prior_avg_pcs": round(prior_avg_pcs, 1),
            "recent_avg_pcs": round(recent_avg_pcs, 1),
            "prior_avg_amount": round(prior_avg_amt, 2),
            "recent_avg_amount": round(recent_avg_amt, 2),
            "trend_pct": round(drop_pct, 1),
            # Sparkline-friendly monthly series (oldest → newest)
            "monthly": [
                {"month": mo, "pcs": (monthly.get(mo) or {}).get("pcs", 0),
                 "amount": round((monthly.get(mo) or {}).get("net_amount", 0), 2)}
                for mo in month_starts
            ],
        }

        # Classification — exclusive: a combo can sit in at most ONE tier.
        if prior_avg_pcs >= 20 and recent_avg_pcs < prior_avg_pcs * 0.5:
            row["tier"] = "fading"
            fading.append(row)
        elif max_monthly_pcs < 10:
            row["tier"] = "slow"
            slow.append(row)
        elif prior_avg_pcs >= 5 and recent_avg_pcs >= prior_avg_pcs * 1.5:
            row["tier"] = "gem"
            gem.append(row)

    # Sort each tier by its most relevant impact metric:
    #  • fading → biggest absolute pcs drop (prior_avg − recent_avg)
    #  • slow   → biggest leaked AED (total_amount) — most "money sitting still"
    #  • gem    → biggest absolute pcs gain (recent_avg − prior_avg)
    fading.sort(key=lambda r: (r["prior_avg_pcs"] - r["recent_avg_pcs"]), reverse=True)
    slow.sort(key=lambda r: r["total_amount"], reverse=True)
    gem.sort(key=lambda r: (r["recent_avg_pcs"] - r["prior_avg_pcs"]), reverse=True)

    return {
        "window": {"months": months, "from": date_from, "to": date_to,
                   "prior_months": prior_months, "recent_months": recent_months},
        "article_types": at_list,
        "fading": fading[:limit],
        "slow": slow[:limit],
        "gem": gem[:limit],
        "counts": {"fading": len(fading), "slow": len(slow), "gem": len(gem)},
    }


@router.get("/v2/stock-detail-export")
async def export_stock_detail(
    employee_id: str = Query(...),
    purity: Optional[str] = Query(None, description="Optional — when omitted exports ALL purities (22K / 24K / 18K / 14K combined). Required only when a single purity slice is wanted."),
    product: Optional[str] = Query(None),
    article_type: Optional[str] = Query(None),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    # v213.11 (19/05/2026): mirror the same filters available on the
    # Purity Products page so what the user sees on the Stock Drill
    # modal matches the exported file exactly.
    sort: str = Query("amount", description="amount | weight | pcs | date | product | supplier"),
    sort_dir: str = Query("desc", description="asc | desc"),
    search: Optional[str] = Query(None, description="Case-insensitive substring filter applied across product, supplier_name, sub_brand, collection, category, sub_category fields"),
):
    """Excel export of the Level-4 stock-detail drill — every line item with
    all attributes (Supplier, Sub-Brand, Gender, Sub-Category, Metal Color,
    Collection, Pcs, Wt, Amount). User-approved (18/05/2026 ask_human):
    only surfaces from the Gold Weight Breakdown download path — NOT in the
    main Sales Report PDF — so the regular report stays compact.

    Branch scope is enforced by reusing /v2/stock-detail upstream; the same
    privacy guarantees apply. Returns up to 5000 rows per export which is
    enough for ~6 months of UAE retail volume.
    """
    if format.lower() not in ("xlsx", "pdf"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="format must be 'xlsx' or 'pdf'")

    # v212.4 (18/05/2026): when `purity` is omitted (Level-1 Gold Weight
    # Breakdown "Download" buttons), fan-out to ALL 4 purities so the
    # resulting file is a single complete stock dump. The internal
    # /v2/stock-detail requires a purity, so we either call it once with
    # explicit purity or call it once per slice and merge.
    purities = [p.strip().upper() for p in (purity or "").split(",") if p.strip()] \
               or ["22K", "24K", "18K", "14K"]
    merged_items: list = []
    merged_totals = {"items": 0, "pcs": 0, "gross_wt": 0.0, "net_amount": 0.0}
    for p in purities:
        slice_detail = await get_stock_detail(
            employee_id=employee_id, purity=p, product=product,
            article_type=article_type, period=period, year=year, month=month,
            from_date=from_date, to_date=to_date, branch=branch,
            group_by=None, limit=2000,
        )
        merged_items.extend(slice_detail.get("items") or [])
        slice_totals = slice_detail.get("totals") or {}
        merged_totals["items"] += slice_totals.get("items", 0)
        merged_totals["pcs"] += slice_totals.get("pcs", 0)
        merged_totals["gross_wt"] += slice_totals.get("gross_wt", 0)
        merged_totals["net_amount"] += slice_totals.get("net_amount", 0)
    merged_totals["gross_wt"] = round(merged_totals["gross_wt"], 3)
    merged_totals["net_amount"] = round(merged_totals["net_amount"], 2)
    # v213.11 (19/05/2026): apply optional search filter (substring across the
    # most common fields the user might filter by) BEFORE sort + totals
    # recalc, so the totals strip reflects only the filtered rows.
    if search and search.strip():
        q = search.strip().upper()
        def _hit(it: dict) -> bool:
            for f in ("product", "supplier_name", "sub_brand", "collection", "category", "sub_category", "branch", "barcode", "article_code"):
                v = it.get(f)
                if v and q in str(v).upper():
                    return True
            return False
        merged_items = [it for it in merged_items if _hit(it)]
        # Recompute totals after filter so the header strip matches the rows.
        merged_totals = {
            "items": len(merged_items),
            "pcs": sum(int(it.get("pcs") or 1) for it in merged_items),
            "gross_wt": round(sum((it.get("gross_wt") or 0) for it in merged_items), 3),
            "net_amount": round(sum((it.get("net_amount") or 0) for it in merged_items), 2),
        }
    # v213.11 (19/05/2026): apply sort (default = amount desc, which is what
    # the dashboard shows on screen).
    _sort_key = {
        "amount":   lambda it: (it.get("net_amount") or 0),
        "weight":   lambda it: (it.get("gross_wt") or 0),
        "pcs":      lambda it: int(it.get("pcs") or 1),
        "date":     lambda it: str(it.get("date") or ""),
        "product":  lambda it: (it.get("product") or "").upper(),
        "supplier": lambda it: (it.get("supplier_name") or "").upper(),
    }.get((sort or "amount").lower(), lambda it: (it.get("net_amount") or 0))
    merged_items.sort(key=_sort_key, reverse=(str(sort_dir or "desc").lower() != "asc"))
    detail = {"totals": merged_totals, "items": merged_items, "purities": purities}

    scope_label = (",".join(purities) if len(purities) <= 4 else f"{len(purities)} purities")
    # v213.16 (19/05/2026): user-facing period label uses shared helper
    # → DD/MM/YYYY for custom ranges. See /app/memory/DEV_CONVENTIONS.md.
    from helpers.date_format import fmt_range as _fmt_range, fmt_month as _fmt_month
    if period == "custom" and from_date and to_date:
        period_label = _fmt_range(from_date, to_date)   # "01/05/2026 → 17/05/2026"
    elif month and year:
        period_label = _fmt_month(year, month)          # "May 2026"
    elif year:
        period_label = str(year)
    else:
        period_label = period

    if format.lower() == "pdf":
        # PDF stock-detail format — single-table layout with header band,
        # totals strip, and all 14 columns. Designed for landscape A4 so
        # the wide row fits without horizontal scroll.
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib import colors as _c
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        import io as _io

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("StkTitle", parent=styles["Title"], fontSize=14, alignment=0)
        note_style = ParagraphStyle("StkNote", parent=styles["Normal"], fontSize=9,
                                    textColor=_c.HexColor("#6B7280"), spaceAfter=8)
        cell = ParagraphStyle("StkCell", parent=styles["Normal"], fontSize=7, leading=8)
        cell_r = ParagraphStyle("StkCellR", parent=styles["Normal"], fontSize=7, leading=8, alignment=2)

        buf = _io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                                leftMargin=18, rightMargin=18,
                                topMargin=22, bottomMargin=22, title=f"Stock Detail {scope_label}")
        story: list = []
        story.append(Paragraph(f"Nishka Jewellery — Stock Detail ({scope_label})", title_style))
        story.append(Paragraph(
            f"Period: {period_label} &nbsp; · &nbsp; "
            f"<b>Items:</b> {merged_totals['items']} &nbsp; · &nbsp; "
            f"<b>Pieces:</b> {merged_totals['pcs']} &nbsp; · &nbsp; "
            f"<b>Gross Wt:</b> {merged_totals['gross_wt']:.3f} g &nbsp; · &nbsp; "
            f"<b>Amount:</b> AED {merged_totals['net_amount']:,.2f}",
            note_style,
        ))
        headers = ["Date", "Branch", "Product", "Category", "Sub Cat", "Supplier",
                   "Sub-Brand", "Gender", "Metal", "Collection", "Pcs", "Wt (g)", "Amount"]
        rows: list = [headers]
        # Cap at 1500 rows in PDF (otherwise file balloons + page count is unusable)
        cap = 1500
        for it in merged_items[:cap]:
            rows.append([
                Paragraph(str(it.get("date") or ""), cell),
                Paragraph(str(it.get("branch") or "")[:10], cell),
                Paragraph(str(it.get("product") or "")[:26], cell),
                Paragraph(str(it.get("category") or "")[:14], cell),
                Paragraph(str(it.get("sub_category") or "")[:14], cell),
                Paragraph(str(it.get("supplier_name") or "")[:22], cell),
                Paragraph(str(it.get("sub_brand") or "")[:12], cell),
                Paragraph(str(it.get("gender") or "")[:8], cell),
                Paragraph(str(it.get("metal_color") or "")[:10], cell),
                Paragraph(str(it.get("collection") or "")[:14], cell),
                Paragraph(str(int(it.get("pcs", 1) or 1)), cell_r),
                Paragraph(f"{(it.get('gross_wt') or 0):.3f}", cell_r),
                Paragraph(f"{(it.get('net_amount') or 0):,.2f}", cell_r),
            ])
        # Landscape A4 inner width ≈ 805pt. Sum below = 805pt.
        col_widths = [50, 48, 95, 60, 60, 95, 55, 38, 50, 60, 30, 45, 60]
        tbl = Table(rows, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")),
            ("TEXTCOLOR",  (0, 0), (-1, 0), _c.white),
            ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",   (0, 0), (-1, 0), 7),
            ("ALIGN",      (0, 0), (-1, 0), "CENTER"),
            ("ALIGN",      (10, 1), (-1, -1), "RIGHT"),
            ("VALIGN",     (0, 0), (-1, -1), "MIDDLE"),
            ("GRID",       (0, 0), (-1, -1), 0.3, _c.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_c.white, _c.HexColor("#F9FAFB")]),
            ("LEFTPADDING",   (0, 0), (-1, -1), 3),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 3),
            ("TOPPADDING",    (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.append(tbl)
        if len(merged_items) > cap:
            story.append(Spacer(1, 6))
            story.append(Paragraph(
                f"<i>Showing first {cap} of {len(merged_items)} items — download Excel for the full list.</i>",
                note_style,
            ))
        doc.build(story)
        buf.seek(0)
        fname = f"stock_detail_{scope_label.replace(',', '_')}_{period_label.replace(' ', '_')}.pdf"
        from fastapi.responses import StreamingResponse
        return StreamingResponse(
            buf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    # --- XLSX ---
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = f"Stock Detail {scope_label}"[:31]

    # Title block
    ws["A1"] = f"Nishka Jewellery — Stock Detail ({scope_label})"
    ws["A1"].font = Font(size=14, bold=True, color="1A1A2E")
    ws["A2"] = f"Product: {product or 'All products'} · Period: {period_label}"
    ws["A2"].font = Font(size=10, italic=True, color="6B7280")

    # Summary row
    t = detail.get("totals") or {}
    ws["A4"] = "Items"; ws["B4"] = t.get("items", 0)
    ws["C4"] = "Pieces"; ws["D4"] = t.get("pcs", 0)
    ws["E4"] = "Gross Wt (g)"; ws["F4"] = round(t.get("gross_wt", 0), 3)
    ws["G4"] = "Total Amount (AED)"; ws["H4"] = round(t.get("net_amount", 0), 2)
    for c in ("A4", "C4", "E4", "G4"):
        ws[c].font = Font(bold=True, color="6B7280", size=10)

    # Header row
    headers = ["Date", "Branch", "Invoice", "Product",
               "Category", "Sub Category", "Supplier", "Sub Brand",
               "Gender", "Metal Color", "Collection",
               "Pcs", "Gross Wt (g)", "Amount (AED)"]
    header_row = 6
    for ci, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=ci, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1A1A2E")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    thin = Side(border_style="thin", color="E5E7EB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Data rows
    items = detail.get("items") or []
    for ri, it in enumerate(items, start=header_row + 1):
        ws.cell(row=ri, column=1, value=it.get("date") or "")
        ws.cell(row=ri, column=2, value=it.get("branch") or "")
        ws.cell(row=ri, column=3, value=it.get("invoice_no") or "")
        ws.cell(row=ri, column=4, value=it.get("product") or "")
        ws.cell(row=ri, column=5, value=it.get("category") or "")
        ws.cell(row=ri, column=6, value=it.get("sub_category") or "")
        ws.cell(row=ri, column=7, value=it.get("supplier_name") or "")
        ws.cell(row=ri, column=8, value=it.get("sub_brand") or "")
        ws.cell(row=ri, column=9, value=it.get("gender") or "")
        ws.cell(row=ri, column=10, value=it.get("metal_color") or "")
        ws.cell(row=ri, column=11, value=it.get("collection") or "")
        ws.cell(row=ri, column=12, value=int(it.get("pcs", 1) or 1))
        ws.cell(row=ri, column=13, value=round(it.get("gross_wt", 0) or 0, 3))
        ws.cell(row=ri, column=14, value=round(it.get("net_amount", 0) or 0, 2))
        for ci in range(1, 15):
            ws.cell(row=ri, column=ci).border = border
            if ci >= 12:  # numeric cols right-align
                ws.cell(row=ri, column=ci).alignment = Alignment(horizontal="right")

    # Column widths sized for actual UAE retail data
    widths = [12, 11, 14, 28, 14, 18, 28, 16, 10, 14, 16, 6, 12, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = f"A{header_row + 1}"

    # Stream
    import io
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"stock_detail_{scope_label.replace(',', '_')}_{period_label.replace(' ', '_')}.xlsx"
    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ============ EXPORT REPORT (PDF / Excel) ============

from fastapi import Body
import io


@router.post("/v2/export-report")
async def export_sales_report(
    employee_id: str = Query(...),
    format: str = Query("pdf", description="pdf or excel"),
    lite: bool = Query(False, description="Skip 6-month target history for fast generation (Render free-tier 30s timeout)"),
    body: dict = Body(...),
):
    """
    Generate a PDF or Excel report of the Sales KPI summary + purity breakdown.
    Requires 'export' permission for sales_dashboard module.
    """
    from helpers.permissions import verify_permission
    has_perm = await verify_permission(employee_id, "sales_dashboard", "export")
    if not has_perm:
        raise HTTPException(status_code=403, detail="Export permission required for Sales Dashboard")
    
    kpi = body.get("kpi", {})
    period_info = body.get("period_info", {})
    branches = body.get("branch_breakdown", [])
    salespeople = body.get("salespeople", [])
    branch_gold_purity = body.get("branch_gold_purity", {})
    branch_studded_articles = body.get("branch_studded_articles", {})

    # Defensive normalisation — the frontend can occasionally send these
    # as null/list/wrong-type if the dashboard state is in a transient
    # state when Download is clicked. Without these guards the PDF
    # generator crashed with `'list' object has no attribute 'get'`
    # which surfaced as the user's "Download failed" toast on production.
    if not isinstance(kpi, dict): kpi = {}
    if not isinstance(period_info, dict): period_info = {}
    if not isinstance(branches, list): branches = []
    if not isinstance(salespeople, list): salespeople = []
    if not isinstance(branch_gold_purity, dict): branch_gold_purity = {}
    if not isinstance(branch_studded_articles, dict): branch_studded_articles = {}

    # Clamp date_to so "Year 2025" selection doesn't show 20/04/2026:
    # - Past year: show through 31/12 of that year
    # - Current year: cap at min(last_data_date, 31/12)
    # Also defensively clamp month / custom periods to last_data_date when present
    # (catches frontend bugs like hardcoded month-end day).
    try:
        from datetime import datetime as _dt
        from calendar import monthrange as _monthrange
        p_type = (period_info.get("period") or "").lower()
        label = (period_info.get("label") or "").strip()
        last_dd = period_info.get("last_data_date") or ""

        sel_year = None
        if label and label.isdigit() and len(label) == 4:
            sel_year = int(label)
        elif period_info.get("date_from") and len(period_info["date_from"]) >= 4:
            sel_year = int(period_info["date_from"][:4])

        if p_type == "year" and sel_year:
            current_year = _dt.utcnow().year
            year_end = f"{sel_year:04d}-12-31"
            if sel_year < current_year:
                period_info["date_to"] = year_end
            else:
                if last_dd and last_dd <= year_end:
                    period_info["date_to"] = last_dd
                else:
                    period_info["date_to"] = year_end if not last_dd else min(last_dd, year_end)

        elif p_type == "month":
            # Compute true last day of selected month and cap at last_data_date
            df = period_info.get("date_from") or ""
            if len(df) >= 7:
                y, m = int(df[:4]), int(df[5:7])
                _last = _monthrange(y, m)[1]
                month_end = f"{y:04d}-{m:02d}-{_last:02d}"
                period_info["date_to"] = (
                    last_dd if (last_dd and last_dd <= month_end) else month_end
                )

        elif p_type == "custom":
            # Custom: never let date_to exceed last_data_date when provided
            if last_dd and period_info.get("date_to") and period_info["date_to"] > last_dd:
                period_info["date_to"] = last_dd
    except Exception as _ce:
        logger.warning(f"export-report: date_to clamp failed: {_ce}")

    # Build name -> employee_id mapping so reports can show employee code
    name_to_code: dict = {}
    try:
        async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1}):
            eid = u.get("employee_id", "")
            if not eid:
                continue
            n = (u.get("name") or "").strip().upper()
            if n:
                name_to_code[n] = eid
            # Fallback keys: first + last, or just first
            fn = (u.get("first_name") or "").strip().upper()
            ln = (u.get("last_name") or "").strip().upper()
            if fn and ln:
                key = f"{fn} {ln}".strip()
                name_to_code.setdefault(key, eid)
            if fn:
                name_to_code.setdefault(fn, eid)
    except Exception as _e:
        logger.warning(f"export-report: failed to build name->emp_id map: {_e}")

    # Build last-6-months sales trend for the sparkline on the cover page
    monthly_trend: list = []
    try:
        from datetime import date as _date
        # Anchor: use report's date_to if available, else today
        end_s = period_info.get("date_to") if isinstance(period_info, dict) else None
        if end_s and isinstance(end_s, str) and len(end_s) >= 7:
            y, m = int(end_s[0:4]), int(end_s[5:7])
        else:
            today = _date.today()
            y, m = today.year, today.month
        # Build list of last 6 (year, month) pairs inclusive of (y,m)
        months = []
        yy, mm = y, m
        for _ in range(6):
            months.append((yy, mm))
            mm -= 1
            if mm == 0:
                mm = 12
                yy -= 1
        months.reverse()
        # Aggregate monthly totals (match by date prefix YYYY-MM)
        from_prefix = f"{months[0][0]:04d}-{months[0][1]:02d}"
        to_prefix = f"{months[-1][0]:04d}-{months[-1][1]:02d}"
        pipeline = [
            {"$match": {"date": {"$gte": from_prefix + "-01", "$lte": to_prefix + "-31"}}},
            {"$group": {"_id": {"$substr": ["$date", 0, 7]}, "total": {"$sum": "$net_amount"}}},
        ]
        agg = {}
        async for row in db[SALES_COL].aggregate(pipeline):
            agg[row["_id"]] = row.get("total", 0) or 0
        for (yy, mm) in months:
            key = f"{yy:04d}-{mm:02d}"
            label = _date(yy, mm, 1).strftime("%b %y")
            monthly_trend.append({"label": label, "value": float(agg.get(key, 0) or 0)})
    except Exception as _te:
        logger.warning(f"export-report: failed to build monthly trend: {_te}")
        monthly_trend = []

    # Fetch comprehensive target data (MTD/YTD sales & GP achievement
    # per branch). User explicitly asked for the target section to be
    # included in both PDF and Excel exports.
    targets_data: dict = {}
    target_history: list = []
    try:
        from routes.reports import branch_targets_comprehensive as _btc
        # v213.18 (19/05/2026): BUG FIX — 6-Month Achievement Trend table was
        # building the trend ending at `date_from` (the FIRST month of the
        # selected range) instead of `date_to` (the LAST month). For a
        # custom range 2026-01-01 → 2026-05-18, the user expected the
        # trend to show "Dec 25 → May 26" (5 prior months + current),
        # but it was showing "Aug 25 → Jan 26" because `df` resolved to
        # January (the start) and the backwards-step loop landed on August.
        # Switching anchor to `date_to` makes the trend chronologically
        # align with the reporting period's end, which is what every
        # director intuitively expects.
        dt = period_info.get("date_to") or period_info.get("date_from") or ""
        if len(dt) >= 7:
            ty, tm = int(dt[:4]), int(dt[5:7])
        else:
            from datetime import date as _date
            today = _date.today()
            ty, tm = today.year, today.month

        # `lite=true` skips the 6-month history fetch — gives a ~5x
        # smaller request that finishes inside Render free-tier's 30s
        # proxy timeout. Used as a "Fast PDF" fallback button when the
        # default download is failing on slow hosts.
        #
        # v213.19 (19/05/2026): ADAPTIVE TREND WINDOW. Previously the
        # trend was always exactly 6 months. For short custom ranges
        # (e.g., "1 May → 7 May") that's overkill — directors get 6
        # historical bars where they only need the current month + a
        # few priors for context. For long ranges (e.g., "1 Jan 2025 →
        # 18 May 2026", 17 months) they get an under-sampled view. The
        # window now scales with the range length:
        #   ≤ 1 month range  → 3 months trend
        #   ≤ 3 months range → 6 months trend (default)
        #   ≤ 6 months range → 6 months trend (default)
        #   > 6 months range → 12 months trend
        # Monthly granularity stays the same — Achievement % always
        # compares to monthly targets, so this only changes the WINDOW
        # not the unit.
        def _months_between(a: str, b: str) -> int:
            """Best-effort month-span calculator on `YYYY-MM-DD` strings."""
            try:
                ay, am = int(a[:4]), int(a[5:7])
                by, bm = int(b[:4]), int(b[5:7])
                return abs((by - ay) * 12 + (bm - am)) + 1
            except Exception:
                return 6
        _df_for_span = period_info.get("date_from") or ""
        _dt_for_span = period_info.get("date_to") or ""
        if _df_for_span and _dt_for_span:
            span_months = _months_between(_df_for_span, _dt_for_span)
        else:
            span_months = 6
        if lite:
            history_months = 1
        elif span_months <= 1:
            history_months = 3
        elif span_months <= 6:
            history_months = 6
        else:
            history_months = 12
        import asyncio as _aio
        hist_months = []
        _y, _m = ty, tm
        for _ in range(history_months):
            hist_months.append((_y, _m))
            _m -= 1
            if _m == 0:
                _m, _y = 12, _y - 1

        # v210 (15/05/2026): pass the report's actual date range to the
        # /branch-targets/comprehensive call so "Sales Actual" + "GP Actual"
        # in the PDF Targets table reflect the SAME period as the rest of
        # the report. Previously the export ignored date_from / date_to and
        # always pulled full-month MTD — so a Karama-only 1-13 May report
        # showed AED 1,509,470 in the header KPI tile but AED 6,589,032 in
        # the Targets table, which the user (correctly) called a discrepancy.
        # Only the FIRST (current) history month inherits the range — older
        # months still use their natural full-month MTD/YTD.
        _df = period_info.get("date_from") or ""
        _dt_ = period_info.get("date_to") or ""
        coros = []
        for idx, (hy, hm) in enumerate(hist_months):
            if idx == 0 and _df and _dt_:
                coros.append(_btc(year=hy, month=hm, employee_id=employee_id,
                                  date_from=_df, date_to=_dt_))
            else:
                coros.append(_btc(year=hy, month=hm, employee_id=employee_id))
        results = await _aio.gather(*coros, return_exceptions=True)
        for (hy, hm), res in zip(hist_months, results):
            if isinstance(res, Exception):
                continue
            target_history.append({
                "year": hy,
                "month": hm,
                "data": res,
            })

        # v209 (15/05/2026): /branch-targets/comprehensive doesn't accept a
        # branch filter — it always returns ALL branches and an all-branch
        # total. When the user selected a SINGLE branch on the dashboard
        # the PDF previously still showed every branch in the achievement
        # table AND an MTD target of AED 43.5M (sum of every branch's
        # target) which made the report look completely wrong for that
        # branch. Filter the response in-place to only keep selected
        # branches and recompute totals from the filtered subset.
        selected_branches = {(b or "").upper() for b in (period_info.get("branches_selected") or []) if b}
        if selected_branches:
            def _filter_btc(payload: dict) -> dict:
                branches_list = payload.get("branches") or []
                kept = [b for b in branches_list if (b.get("branch") or "").upper() in selected_branches]
                if not kept:
                    return payload  # No match (defensive — keep raw)
                # Recompute totals.mtd & totals.ytd from the kept rows so
                # the cover-page tile and the "Targets — Sales & GP" table
                # both reflect the branch filter.
                def _agg(window: str) -> dict:
                    sales_a = sum(((b.get(window) or {}).get("sales") or {}).get("actual") or 0 for b in kept)
                    sales_t = sum(((b.get(window) or {}).get("sales") or {}).get("target") or 0 for b in kept)
                    gp_a = sum(((b.get(window) or {}).get("gp") or {}).get("actual") or 0 for b in kept)
                    gp_t = sum(((b.get(window) or {}).get("gp") or {}).get("target") or 0 for b in kept)
                    def _pct(a, t):
                        return round((a / t * 100), 1) if t > 0 else 0
                    def _tier(pct):
                        if pct >= 95: return "green"
                        if pct >= 70: return "amber"
                        return "red"
                    s_pct = _pct(sales_a, sales_t)
                    g_pct = _pct(gp_a, gp_t)
                    return {
                        "sales": {"actual": round(sales_a, 2), "target": round(sales_t, 2),
                                  "achievement_pct": s_pct, "tier": _tier(s_pct)},
                        "gp": {"actual": round(gp_a, 2), "target": round(gp_t, 2),
                               "achievement_pct": g_pct, "tier": _tier(g_pct)},
                    }
                filtered = dict(payload)
                filtered["branches"] = kept
                filtered["totals"] = {"mtd": _agg("mtd"), "ytd": _agg("ytd")}
                return filtered

            target_history = [
                {**h, "data": _filter_btc(h.get("data") or {})}
                for h in target_history
            ]

        targets_data = target_history[0]["data"] if target_history else {}
    except Exception as _te:
        logger.warning(f"export-report: failed to fetch target data: {_te}")
        targets_data = {}
        target_history = []

    if format == "excel":
        # CPU-bound (openpyxl) — offload to thread pool so the asyncio
        # event loop keeps serving other requests while the workbook is
        # being built. Without this, a 10-second generation blocks every
        # other HTTP call on the single Render worker.
        return await asyncio.to_thread(
            _generate_excel,
            kpi, period_info, branches, salespeople,
            branch_gold_purity, branch_studded_articles,
            name_to_code, targets_data, target_history,
        )
    else:
        try:
            return await asyncio.to_thread(
                _generate_pdf,
                kpi, period_info, branches, salespeople,
                branch_gold_purity, branch_studded_articles,
                name_to_code, monthly_trend, targets_data, target_history,
                lite,  # v213.3: pipe lite flag through so heavy sections can be skipped
            )
        except Exception as _pe:
            # PDF generation errors are otherwise opaque to the frontend
            # ("Download failed. Please try again.") — log the full
            # traceback so production crashes are debuggable.
            import traceback as _tb
            logger.error(f"export-report PDF generation crashed: {_pe}\n{_tb.format_exc()}")
            raise HTTPException(status_code=500, detail=f"PDF generation failed: {type(_pe).__name__}: {str(_pe)[:200]}")


def _fmt(n):
    """Format number for reports - full comma-separated numbers for clarity"""
    if not n and n != 0:
        return "0"
    if abs(n) >= 1:
        return f"{n:,.2f}"
    return f"{n:,.2f}"


def _generate_pdf(kpi: dict, period_info: dict, branches: list = None, salespeople: list = None, branch_gold_purity: dict = None, branch_studded_articles: dict = None, name_to_code: dict = None, monthly_trend: list = None, targets_data: dict = None, target_history: list = None, lite: bool = False):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, KeepTogether, PageBreak
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    import os as _os

    # Path to the official Dirham symbol (extracted from CBUAE guideline).
    # v211.1 (16/05/2026): Switched from `dirham.png` (1497x1310 RGBA — ~7.8MB
    # uncompressed per `<img>` parse in a Paragraph) to a 64x56 downscaled
    # `dirham_inline.png` (~14KB uncompressed). With ~200+ monetary cells per
    # all-branches PDF, the original size was OOM'ing the Render free tier
    # (502 Bad Gateway after v211 added inline glyphs to every cell). The
    # tiny inline version renders identically at fontSize 8-13 but uses
    # ~500x less RAM per parse.
    _DIRHAM_PATH = _os.path.join(_os.path.dirname(__file__), "..", "static", "img", "dirham_inline.png")
    _DIRHAM_PATH = _os.path.abspath(_DIRHAM_PATH)
    if not _os.path.exists(_DIRHAM_PATH):
        # Fallback to the high-res asset if the inline copy is missing
        _DIRHAM_PATH = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "static", "img", "dirham.png"))
    _HAS_DIRHAM = _os.path.exists(_DIRHAM_PATH)

    def _dh(amount_str: str, size: int = 10) -> str:
        """Inline-image the dirham glyph before an amount for use inside Paragraph flowables."""
        if _HAS_DIRHAM:
            # width ~= size * 1.1 for the glyph proportions, vertical align slightly below baseline
            return f'<img src="{_DIRHAM_PATH}" width="{int(size*1.15)}" height="{size}" valign="-1"/>&nbsp;{amount_str}'
        return f"AED {amount_str}"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    elements = []

    # v211 (15/05/2026): Helpers for using the Dirham glyph inside Table cells.
    # ReportLab Tables accept Paragraph objects as cells — by wrapping the
    # `_dh(...)` markup in a Paragraph we can render the official Dirham
    # symbol (instead of plain "AED" text) consistently across every table:
    # KPI Summary, Purity Breakdowns, Branch-wise Performance, Employee
    # Rankings, etc. The narrower glyph also frees ~14pt per cell, fixing
    # the cramped Staff/Avg-Day overlap reported on the Branch-wise table.
    _dh_cell_style_8 = ParagraphStyle("DhCell8", parent=styles["Normal"], fontSize=8, alignment=2, leading=10, textColor=colors.HexColor("#111827"))
    _dh_cell_style_9 = ParagraphStyle("DhCell9", parent=styles["Normal"], fontSize=9, alignment=2, leading=11, textColor=colors.HexColor("#111827"))
    _dh_cell_style_9b = ParagraphStyle("DhCell9b", parent=styles["Normal"], fontSize=9, alignment=2, leading=11, textColor=colors.HexColor("#111827"), fontName="Helvetica-Bold")

    def _dh_cell(amount_val, size: int = 9, bold: bool = False):
        """Return a Paragraph with the Dirham glyph + formatted amount for use inside Tables."""
        amt = _fmt(amount_val) if not isinstance(amount_val, str) else amount_val
        style = _dh_cell_style_8 if size == 8 else (_dh_cell_style_9b if bold else _dh_cell_style_9)
        return Paragraph(_dh(amt, size=size), style)
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    elements = []

    # Title
    title_style = ParagraphStyle("ReportTitle", parent=styles["Heading1"], fontSize=16, spaceAfter=4, textColor=colors.HexColor("#8B1A3A"))
    sub_style = ParagraphStyle("ReportSub", parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#64748B"), spaceAfter=2)
    branch_style = ParagraphStyle("BranchInfo", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#8B1A3A"), spaceAfter=10)
    section_style = ParagraphStyle("SectionTitle", parent=styles["Heading2"], fontSize=12, spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#1A1A2E"), keepWithNext=True)

    # v213.1 (18/05/2026): embed a "Scan to view live" QR on the cover.
    # User-approved enhancement — lets recipients of an emailed/printed
    # PDF jump straight to the live mobile dashboard for the latest
    # numbers, instead of being stuck with the stale snapshot they were
    # sent. Falls back to plain title-only if qrcode is missing or fails.
    qr_flowable = None
    try:
        import qrcode as _qrlib
        import os as _os
        from reportlab.platypus import Image as _RLImage
        _mobile_url = _os.environ.get("NISHKA_MOBILE_URL", "https://nishka-frontend.onrender.com")
        _qr = _qrlib.QRCode(
            version=1, error_correction=_qrlib.constants.ERROR_CORRECT_L,
            box_size=4, border=1,
        )
        _qr.add_data(_mobile_url)
        _qr.make(fit=True)
        _qr_img = _qr.make_image(fill_color="#1A1A2E", back_color="white")
        _qr_buf = io.BytesIO()
        _qr_img.save(_qr_buf, format="PNG")
        _qr_buf.seek(0)
        qr_flowable = _RLImage(_qr_buf, width=58, height=58)
    except Exception as _qe:
        logger.warning(f"QR generation skipped: {_qe!r}")

    if qr_flowable is not None:
        # Render the title on the left, QR + caption on the right. Table
        # column widths must sum to A4 usable width (180 mm @ 15 mm side
        # margins → ~510 pt).
        qr_caption_style = ParagraphStyle(
            "QrCaption", parent=styles["Normal"], fontSize=7,
            textColor=colors.HexColor("#64748B"), alignment=1, leading=8,
        )
        qr_stack = [
            qr_flowable,
            Paragraph("Scan to view live", qr_caption_style),
        ]
        header_tbl = Table(
            [[Paragraph("Nishka Jewellery - Sales Report", title_style), qr_stack]],
            colWidths=[440, 70],
        )
        header_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
            ("VALIGN", (1, 0), (1, 0), "TOP"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 0),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
            ("TOPPADDING",    (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        elements.append(header_tbl)
    else:
        elements.append(Paragraph("Nishka Jewellery - Sales Report", title_style))
    period_text = period_info.get("label", "")
    if period_info.get("date_from") and period_info.get("date_to"):
        def _to_ddmmyyyy(d):
            try:
                parts = d.split("-")
                return f"{parts[2]}/{parts[1]}/{parts[0]}"
            except Exception:
                return d
        date_to_display = period_info.get("date_to")
        # Caller (export endpoint / scheduled reports) is responsible for clamping date_to
        # based on period rules (past-year → 31/12, current-year → last_data_date, etc.)
        period_text += f" ({_to_ddmmyyyy(period_info['date_from'])} to {_to_ddmmyyyy(date_to_display)})"
    elements.append(Paragraph(period_text, sub_style))

    # Branch info line
    branches_selected = period_info.get("branches_selected", [])
    if not branches_selected and branches:
        branches_selected = [b.get("branch", "") for b in branches]
    if branches_selected:
        if len(branches_selected) <= 3:
            branch_text = "Branches: " + ", ".join(branches_selected)
        else:
            branch_text = f"Branches: All ({len(branches_selected)} branches)"
    else:
        branch_text = "Branches: All"
    elements.append(Paragraph(branch_text, branch_style))

    # v211.6 (16/05/2026): show selected article-type filter right under the
    # Branches line so directors can confirm at-a-glance that the PDF
    # respects the same filter they applied on the dashboard. Without this
    # the user had no way to tell from the PDF itself whether the article
    # picker on mobile had taken effect — the numbers just changed and they
    # had to compare against the screen.
    articles_selected = period_info.get("articles_selected", []) if isinstance(period_info, dict) else []
    if articles_selected:
        _labels = [ARTICLE_LABELS.get(a, a) for a in articles_selected]
        if len(_labels) <= 3:
            articles_text = "Articles: " + ", ".join(_labels)
        else:
            articles_text = f"Articles: {len(_labels)} types selected"
        elements.append(Paragraph(articles_text, branch_style))
    elements.append(Spacer(1, 4))

    # ============ QUICK INSIGHTS CHIPS ============
    # v211.1 (16/05/2026): A row of "at-a-glance" chips just under the period
    # header so directors can scan the headline narrative in one second
    # without reading any tables. Each chip has a soft tinted background
    # and a short icon-less label (we deliberately avoid emoji per the
    # design guidelines — colour + bold label do the visual lifting).
    try:
        _qi_total_sales = kpi.get('turnover_net', 0) or kpi.get('total_sales', 0)
        _qi_total_gp = kpi.get('gross_profit', 0)
        _qi_total_bills = kpi.get('total_bills', 0)
        _qi_studded = kpi.get('diamond_silver_value', 0)
        _qi_margin = (_qi_total_gp / _qi_total_sales * 100) if _qi_total_sales else 0
        _qi_avg_ticket = (_qi_total_sales / _qi_total_bills) if _qi_total_bills else 0
        _qi_studded_mix = (_qi_studded / _qi_total_sales * 100) if _qi_total_sales else 0

        # Top branch by net sales (only meaningful when >1 branches in scope)
        _qi_top_branch = None
        _qi_top_branch_share = 0
        if branches and len(branches) > 1:
            _by_sales = sorted(
                branches,
                key=lambda x: -(x.get('net_amount', x.get('sales_amount', 0)) or 0),
            )
            if _by_sales:
                top = _by_sales[0]
                top_sales = top.get('net_amount', top.get('sales_amount', 0)) or 0
                if _qi_total_sales:
                    _qi_top_branch_share = (top_sales / _qi_total_sales * 100)
                _qi_top_branch = top.get('branch', '')

        # Top employee by profit (only when we have salespeople data)
        _qi_top_emp = None
        if salespeople:
            _emp_sorted = sorted(salespeople, key=lambda x: -(x.get('total_profit', 0) or 0))
            if _emp_sorted and (_emp_sorted[0].get('total_profit') or 0) > 0:
                _qi_top_emp = _emp_sorted[0].get('sales_person', '')

        chip_label_style = ParagraphStyle("ChipLabel", parent=styles["Normal"], fontSize=7, textColor=colors.HexColor("#6B7280"), alignment=1, leading=8)
        chip_value_style_purple = ParagraphStyle("ChipValueP", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#7C3AED"), alignment=1, leading=11)
        chip_value_style_green = ParagraphStyle("ChipValueG", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#15803D"), alignment=1, leading=11)
        chip_value_style_blue = ParagraphStyle("ChipValueB", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#1565C0"), alignment=1, leading=11)
        chip_value_style_amber = ParagraphStyle("ChipValueA", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#B45309"), alignment=1, leading=11)

        def _chip(label, value_text, value_style):
            return [Paragraph(label, chip_label_style), Spacer(1, 1), Paragraph(value_text, value_style)]

        # Margin chip — colour by health (red <5%, amber 5-8%, green ≥8%)
        if _qi_margin >= 8:
            margin_style = chip_value_style_green
        elif _qi_margin >= 5:
            margin_style = chip_value_style_amber
        else:
            margin_style = ParagraphStyle("ChipValueR", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#B91C1C"), alignment=1, leading=11)

        chips = []
        # Always-present chips
        chips.append(_chip("MARGIN", f"{_qi_margin:.1f}%", margin_style))
        chips.append(_chip("AVG TICKET", _dh(f"{_fmt(_qi_avg_ticket)}", 9), chip_value_style_blue))
        chips.append(_chip("STUDDED MIX", f"{_qi_studded_mix:.1f}%", chip_value_style_purple))
        # Conditional chips (only when meaningful)
        if _qi_top_branch:
            chips.append(_chip("TOP BRANCH", f"{_qi_top_branch} · {_qi_top_branch_share:.0f}%", chip_value_style_green))
        if _qi_top_emp:
            # Truncate long names so the chip doesn't push others off the row
            _emp_short = _qi_top_emp if len(_qi_top_emp) <= 18 else (_qi_top_emp[:15] + "…")
            chips.append(_chip("TOP EARNER", _emp_short, chip_value_style_amber))

        # v212.0 (16/05/2026): Gold Making Discount chip — only when the
        # metric is computable for this period. Tier-coloured (green/amber/red)
        # so the cover page tells directors at-a-glance whether discounting
        # is healthy, watch, or in alert territory. User explicitly asked
        # for an alert when the figure crosses 50% so the chip turns red.
        gmd = (kpi.get("gold_making_discount") or {}) if isinstance(kpi, dict) else {}
        if gmd.get("available"):
            combined = gmd.get("combined") or {}
            pct = combined.get("discount_pct")
            tier = combined.get("tier", "amber")
            if tier == "green":
                gmd_style = chip_value_style_green
            elif tier == "amber":
                gmd_style = chip_value_style_amber
            else:  # red — alert
                gmd_style = ParagraphStyle(
                    "ChipValueGmdR", parent=styles["Normal"], fontSize=9,
                    fontName="Helvetica-Bold", textColor=colors.HexColor("#B91C1C"),
                    alignment=1, leading=11,
                )
            if pct is not None:
                chips.append(_chip("GOLD DISC %", f"{pct:.1f}%", gmd_style))

        # Lay out chips on a single row with equal widths
        if chips:
            page_width = 180  # rough mm of usable A4 width
            col_w = int((180 * 2.834) / len(chips))  # mm → points
            chip_table = Table([chips], colWidths=[col_w] * len(chips), rowHeights=[30])
            chip_table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8F9FB")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                ("LINEAFTER", (0, 0), (-2, -1), 0.5, colors.HexColor("#E5E7EB")),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            elements.append(chip_table)
            elements.append(Spacer(1, 6))
    except Exception as _qi_err:
        logger.warning(f"Quick Insights chips build failed, continuing: {_qi_err}")
    # ============ END QUICK INSIGHTS CHIPS ============

    # ============ HIGHLIGHTS COVER PAGE ============
    # Top KPI tiles + Top-5 Performers across all branches, on page 1 for leadership at-a-glance
    try:
        # BUG FIX (v209 — 15/05/2026): Use `turnover_net` (post-discount Net
        # amount) for the header tile labelled "TURNOVER (NET)" — the previous
        # code preferred `total_sales` (pre-discount Sales) which made the
        # header tile show AED 1,575,229.06 while the KPI Summary table
        # (which already used turnover_net) showed AED 1,509,470.63 for the
        # SAME period. The label says "TURNOVER (NET)" so the NET value wins.
        # Profit margin and the Branch-wise Performance "Sales" column are
        # also recomputed against the same net figure for consistency.
        total_sales_val = kpi.get('turnover_net', 0) or kpi.get('total_sales', 0)
        gross_profit_val = kpi.get('gross_profit', 0)
        margin_val = ((gross_profit_val / total_sales_val) * 100) if total_sales_val else 0
        gold_wt_val = kpi.get('total_gold_weight', 0)
        studded_val = kpi.get('diamond_silver_value', 0)
        total_bills_val = kpi.get('total_bills', 0)

        tile_label_style = ParagraphStyle("TileLabel", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#6B7280"), alignment=1)
        tile_value_style = ParagraphStyle("TileValue", parent=styles["Normal"], fontSize=13, fontName="Helvetica-Bold", textColor=colors.HexColor("#8B1A3A"), alignment=1, leading=16)

        def _tile(label, value):
            return [Paragraph(label.upper(), tile_label_style), Spacer(1, 4), Paragraph(value, tile_value_style)]

        tile_row1 = [
            _tile("Turnover (Net)", _dh(f"{_fmt(total_sales_val)}", 13)),
            _tile("Gross Profit", _dh(f"{_fmt(gross_profit_val)}", 13)),
            _tile("Profit Margin", f"{margin_val:.1f}%"),
        ]
        tile_row2 = [
            _tile("Gold Weight", f"{gold_wt_val:,.1f} gm"),
            _tile("Studded Value", _dh(f"{_fmt(studded_val)}", 13)),
            _tile("Total Bills", f"{total_bills_val:,}"),
        ]
        tiles_table = Table([tile_row1, tile_row2], colWidths=[180, 180, 180], rowHeights=[55, 55])
        tiles_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5D4DA")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFBFC")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        elements.append(Spacer(1, 6))
        elements.append(tiles_table)
        elements.append(Spacer(1, 14))

        # ============ TARGETS — MTD & YTD ============
        # User explicitly asked for the target/achievement section to be
        # included in PDF/Excel. Pulled from /branch-targets/comprehensive
        # via the export endpoint. Coloured tier (red/amber/green) so
        # leadership can scan in one glance.
        try:
            t_totals = (targets_data or {}).get("totals") or {}
            t_mtd = t_totals.get("mtd") or {}
            t_ytd = t_totals.get("ytd") or {}
            if t_mtd or t_ytd:
                _tier_bg = {
                    "green": colors.HexColor("#D1FAE5"),
                    "amber": colors.HexColor("#FEF3C7"),
                    "red": colors.HexColor("#FEE2E2"),
                }
                _tier_fg = {
                    "green": colors.HexColor("#065F46"),
                    "amber": colors.HexColor("#92400E"),
                    "red": colors.HexColor("#991B1B"),
                }
                tgt_head_style = ParagraphStyle("TgtHead", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#FFFFFF"), alignment=1)
                tgt_label_style = ParagraphStyle("TgtLabel", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#6B7280"), alignment=0)
                tgt_value_style = ParagraphStyle("TgtVal", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=2)
                # v211.8 (16/05/2026): smaller variant for the 4 money cells in the
                # Targets table. 8-digit values like "Đ 43,578,431.35" wouldn't fit
                # at fontSize 9 in the available column width without wrapping the
                # `.35` decimal onto a 2nd line — user reported the misalignment.
                tgt_value_style_sm = ParagraphStyle("TgtValSm", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=2, leading=10)
                tgt_delta_style = ParagraphStyle("TgtDelta", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=1, leading=10)

                def _tgt_pct_cell(metric: dict) -> str:
                    pct = metric.get("achievement_pct") or 0
                    return f"{pct:.1f}%"

                # v211.3 (16/05/2026): "vs Pace" delta — answers the user
                # question "who is furthest behind right now?". For MTD we
                # compute the elapsed-days pace inside the report month
                # (e.g. day 13 of May → pace = 13/31 ≈ 41.9%). YTD pace =
                # day-of-year / total days in year. Delta = achievement_pct
                # - pace_pct: positive = ahead of schedule (green), 0..-5 =
                # on track (amber), <-5 = behind (red). Worst of Sales/GP
                # used so the laggard column dominates — exactly what the
                # daily 5-min leadership review wants to see.
                import datetime as _dt
                _pi_from = (period_info or {}).get("date_from") or ""
                _pi_to = (period_info or {}).get("date_to") or ""
                _pi_lastdd = (period_info or {}).get("last_data_date") or ""

                def _parse_ymd(s: str):
                    try:
                        parts = s.split("-")
                        if len(parts) < 3:
                            return None
                        return _dt.date(int(parts[0]), int(parts[1]), int(parts[2]))
                    except Exception:
                        return None
                # Fall back to last_data_date if explicit date_to wasn't
                # provided (e.g. /v2/export-report-direct?year=&month= passes
                # an empty date_to but populates last_data_date from the
                # dashboard payload).
                _date_to = _parse_ymd(_pi_to) or _parse_ymd(_pi_lastdd)
                _date_from = _parse_ymd(_pi_from)
                # If only num_data_days is available (no usable date_to),
                # infer date_to as today and date_from as today - num_days.
                if _date_to is None:
                    _nd = int(kpi.get("num_data_days") or 0)
                    if _nd > 0:
                        _date_to = _dt.date.today()
                        _date_from = _date_to - _dt.timedelta(days=_nd - 1)

                def _days_in_month(y: int, m: int) -> int:
                    if m == 12:
                        return 31
                    return (_dt.date(y, m + 1, 1) - _dt.date(y, m, 1)).days

                def _pace_pct(period_key: str) -> float:
                    """Return the expected pace (0..100) based on elapsed
                    days inside the reporting period. Falls back to 100 if
                    we cannot infer dates (which makes the delta = achievement
                    - 100, i.e. "gap to target")."""
                    if not _date_to:
                        return 100.0
                    if period_key == "mtd":
                        y, m = _date_to.year, _date_to.month
                        month_total = _days_in_month(y, m)
                        # If date_from is in the same month use that, else
                        # assume MTD starts at day 1 of date_to's month.
                        if _date_from and _date_from.year == y and _date_from.month == m:
                            start = _date_from
                        else:
                            start = _dt.date(y, m, 1)
                        elapsed = (_date_to - start).days + 1
                        return min(100.0, max(0.0, (elapsed / month_total) * 100))
                    # ytd
                    y = _date_to.year
                    year_start = _dt.date(y, 1, 1)
                    year_total = (_dt.date(y, 12, 31) - year_start).days + 1
                    elapsed = (_date_to - year_start).days + 1
                    return min(100.0, max(0.0, (elapsed / year_total) * 100))

                def _delta_paragraph(sales: dict, gp: dict, period_key: str):
                    """Build the 'vs Pace' cell: take the worse of (sales
                    delta, gp delta) so underperformers visually pop, with
                    a tier-tinted background."""
                    pace = _pace_pct(period_key)
                    s_pct = float(sales.get("achievement_pct") or 0)
                    g_pct = float(gp.get("achievement_pct") or 0)
                    s_delta = s_pct - pace
                    g_delta = g_pct - pace
                    worst_delta = s_delta if s_delta <= g_delta else g_delta
                    arrow = "▲" if worst_delta >= 0 else "▼"
                    sign = "+" if worst_delta >= 0 else ""
                    if worst_delta >= 0:
                        tier = "green"
                    elif worst_delta >= -5:
                        tier = "amber"
                    else:
                        tier = "red"
                    txt = f"<b>{arrow} {sign}{worst_delta:.1f}%</b>"
                    return Paragraph(txt, tgt_delta_style), tier

                rows_data = [
                    [
                        Paragraph("Period", tgt_head_style),
                        Paragraph("Sales Actual", tgt_head_style),
                        Paragraph("Sales Target", tgt_head_style),
                        Paragraph("Sales %", tgt_head_style),
                        Paragraph("GP Actual", tgt_head_style),
                        Paragraph("GP Target", tgt_head_style),
                        Paragraph("GP %", tgt_head_style),
                        Paragraph("vs Pace", tgt_head_style),
                    ],
                ]
                tier_meta: list = []  # (row_idx, sales_tier, gp_tier, delta_tier)
                for label, m in (("MTD", t_mtd), ("YTD", t_ytd)):
                    if not m:
                        continue
                    s = m.get("sales") or {}
                    g = m.get("gp") or {}
                    _delta_para, _delta_tier = _delta_paragraph(s, g, "mtd" if label == "MTD" else "ytd")
                    rows_data.append([
                        Paragraph(f"<b>{label}</b>", tgt_label_style),
                        # v211.8 (16/05/2026): money cells dropped from fontSize=9 → 8 so
                        # 8-digit values like "Đ 43,578,431.35" fit on ONE line at the
                        # wider 80pt column. Pre-fix the .35/.44/.51 decimals were
                        # wrapping to a second line which broke vertical alignment with
                        # the % and Period cells.
                        Paragraph(_dh(_fmt(s.get('actual') or 0), 8), tgt_value_style_sm),
                        Paragraph(_dh(_fmt(s.get('target') or 0), 8), tgt_value_style_sm),
                        Paragraph(_tgt_pct_cell(s), tgt_value_style),
                        Paragraph(_dh(_fmt(g.get('actual') or 0), 8), tgt_value_style_sm),
                        Paragraph(_dh(_fmt(g.get('target') or 0), 8), tgt_value_style_sm),
                        Paragraph(_tgt_pct_cell(g), tgt_value_style),
                        _delta_para,
                    ])
                    tier_meta.append((len(rows_data) - 1, s.get("tier") or "red", g.get("tier") or "red", _delta_tier))

                # v211.8 (16/05/2026): rebalanced column widths to fix the
                # user-reported wrap bug — "Perio/d", "Sales/%", and money
                # decimals (.35/.44) were dropping to a second line.
                # Total = 44+80+80+46+80+80+42+58 = 510pt (A4 usable @ 15mm margins).
                # Period: 38→44 (fits "Period" + side padding on one line)
                # Money cols: 72→80 (fits 8-digit values like 43,578,431.35)
                # Sales %: 45→46 (fits "Sales %" on one line at fontSize 9 bold)
                # GP %: 45→42 ("GP %" is shorter — frees 3pt for money cols)
                tgt_table = Table(rows_data, colWidths=[44, 80, 80, 46, 80, 80, 42, 58])
                tgt_style_cmds = [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
                # Tint the % cells by tier so the user can scan in one
                # second which line is healthy / borderline / behind.
                for r_idx, s_tier, g_tier, d_tier in tier_meta:
                    tgt_style_cmds.append(("BACKGROUND", (3, r_idx), (3, r_idx), _tier_bg.get(s_tier, colors.white)))
                    tgt_style_cmds.append(("TEXTCOLOR", (3, r_idx), (3, r_idx), _tier_fg.get(s_tier, colors.black)))
                    tgt_style_cmds.append(("BACKGROUND", (6, r_idx), (6, r_idx), _tier_bg.get(g_tier, colors.white)))
                    tgt_style_cmds.append(("TEXTCOLOR", (6, r_idx), (6, r_idx), _tier_fg.get(g_tier, colors.black)))
                    # vs Pace cell — independent tier (computed from elapsed-days delta)
                    tgt_style_cmds.append(("BACKGROUND", (7, r_idx), (7, r_idx), _tier_bg.get(d_tier, colors.white)))
                    tgt_style_cmds.append(("TEXTCOLOR", (7, r_idx), (7, r_idx), _tier_fg.get(d_tier, colors.black)))
                tgt_table.setStyle(TableStyle(tgt_style_cmds))
                elements.append(Paragraph("Targets — Sales & GP Achievement", section_style))

                # v211.9 (16/05/2026) — "Best / Worst MTD" highlighter bar.
                # User-approved enhancement: above the Targets table, render a
                # one-line callout showing the leader + laggard branch this
                # month so directors get the headline narrative in one glance
                # before they read any rows. Only meaningful when 2+ branches
                # are in scope (single-branch reports = nothing to compare).
                try:
                    _br_t = (targets_data or {}).get("branches") or []
                    _candidates = []
                    for _br in _br_t:
                        _bm = (_br.get("mtd") or {})
                        _s = (_bm.get("sales") or {})
                        _g = (_bm.get("gp") or {})
                        _name = _br.get("branch") or _br.get("name") or ""
                        _s_pct = _s.get("achievement_pct")
                        _g_pct = _g.get("achievement_pct")
                        # GP-only or Sales-only branches: use whichever pct
                        # exists; "worst of" otherwise so the laggard surfaces
                        # honestly (matches the vs-Pace classifier).
                        _pcts = [p for p in (_s_pct, _g_pct) if isinstance(p, (int, float)) and p > 0]
                        if not _pcts or not _name:
                            continue
                        _candidates.append((_name, min(_pcts), _s_pct or 0, _g_pct or 0))
                    if len(_candidates) >= 2:
                        _candidates.sort(key=lambda x: x[1])
                        _worst = _candidates[0]
                        _best = _candidates[-1]
                        # Build a soft-tinted call-out. "▲" + green for leader,
                        # "▼" + red for laggard. Truncate long branch names so
                        # the line never overflows the page.
                        def _fmt_cand(prefix, glyph, color, cand):
                            n = (cand[0] or "").upper()[:18]
                            return (f'<font color="{color}"><b>{glyph} {prefix}: {n}</b></font> '
                                    f'<font color="#374151">(Sales {cand[2]:.1f}% · GP {cand[3]:.1f}%)</font>')
                        callout = (
                            _fmt_cand("Leader", "▲", "#0F766E", _best)
                            + '  &nbsp; · &nbsp;  '
                            + _fmt_cand("Trailing", "▼", "#B91C1C", _worst)
                        )
                        elements.append(Paragraph(
                            callout,
                            ParagraphStyle("BestWorstBar", parent=styles["Normal"],
                                           fontSize=9, alignment=0, leading=12,
                                           backColor=colors.HexColor("#FEF9F0"),
                                           borderColor=colors.HexColor("#E5E7EB"),
                                           borderWidth=0.5, borderPadding=6,
                                           spaceBefore=2, spaceAfter=6),
                        ))
                except Exception as _bwerr:
                    logger.warning(f"export-report: best/worst bar failed: {_bwerr}")

                elements.append(tgt_table)
                # Footnote explaining what "vs Pace" means so the report
                # remains self-contained when forwarded by email.
                elements.append(Paragraph(
                    "<i>vs Pace = worst of (Sales %, GP %) − elapsed-days pace. "
                    "▲ green = ahead, amber = on track, ▼ red = behind schedule.</i>",
                    ParagraphStyle("PaceFoot", parent=styles["Normal"], fontSize=7,
                                   textColor=colors.HexColor("#6B7280"),
                                   spaceBefore=2, spaceAfter=4)
                ))
                elements.append(Spacer(1, 8))

                # 6-Month Achievement % sparklines — user explicitly asked
                # for these to show "trending up or down" at a glance.
                # Six months exposes seasonality (Ramadan / DSF / DSS).
                # Each row is one metric (MTD Sales, MTD GP, YTD Sales,
                # YTD GP); each row has N % cells + an inline sparkline.
                hist = target_history or []
                if len(hist) >= 2:
                    from reportlab.graphics.shapes import Drawing, Line, Circle, String, Rect
                    # hist[0] = current, hist[-1] = oldest. Reverse so
                    # left→right is oldest→newest.
                    hist_ordered = list(reversed(hist))
                    n_months = len(hist_ordered)
                    month_labels_short = [
                        f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][h['month']-1]} {str(h['year'])[-2:]}"
                        for h in hist_ordered
                    ]

                    def _pct_of(h_entry, period_key, metric_key):
                        totals = ((h_entry.get("data") or {}).get("totals") or {})
                        m = (totals.get(period_key) or {})
                        v = (m.get(metric_key) or {})
                        return float(v.get("achievement_pct") or 0)

                    def _spark(values: list[float]) -> Drawing:
                        """Variable-length sparkline. Wider (120px) to
                        keep 6 monthly data points readable. Last point
                        drawn larger so current value visually pops; line
                        colour reflects overall direction (first→last)."""
                        w, h = 120.0, 22.0
                        d = Drawing(w, h)
                        n = len(values)
                        if n < 2:
                            return d
                        max_v = max(values) or 1
                        pts = []
                        for i, v in enumerate(values):
                            px = (i / (n - 1)) * (w - 4) + 2
                            py = (v / max_v) * (h - 4) + 2 if max_v > 0 else 2
                            pts.append((px, py))
                        delta = values[-1] - values[0]
                        if delta > 0.5:
                            line_color = colors.HexColor("#16A34A")
                        elif delta < -0.5:
                            line_color = colors.HexColor("#DC2626")
                        else:
                            line_color = colors.HexColor("#6B7280")
                        for i in range(n - 1):
                            x1, y1 = pts[i]
                            x2, y2 = pts[i + 1]
                            d.add(Line(x1, y1, x2, y2, strokeColor=line_color, strokeWidth=1.5))
                        for i, (px, py) in enumerate(pts):
                            r = 2.6 if i == n - 1 else 1.4
                            d.add(Circle(px, py, r, fillColor=line_color, strokeColor=colors.white, strokeWidth=0.5))
                        return d

                    spark_head = ParagraphStyle("SparkHead", parent=styles["Normal"], fontSize=7, fontName="Helvetica-Bold", textColor=colors.HexColor("#FFFFFF"), alignment=1)
                    spark_label = ParagraphStyle("SparkLabel", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=0)
                    spark_value = ParagraphStyle("SparkValue", parent=styles["Normal"], fontSize=7, textColor=colors.HexColor("#1A1A2E"), alignment=2)

                    spark_rows = [
                        [Paragraph("Metric", spark_head)] +
                        [Paragraph(lbl, spark_head) for lbl in month_labels_short] +
                        [Paragraph("Trend", spark_head)]
                    ]
                    spark_combos = [
                        ("MTD Sales", "mtd", "sales"),
                        ("MTD GP", "mtd", "gp"),
                        ("YTD Sales", "ytd", "sales"),
                        ("YTD GP", "ytd", "gp"),
                    ]
                    for label, pk, mk in spark_combos:
                        vals = [_pct_of(h, pk, mk) for h in hist_ordered]
                        if not any(v > 0 for v in vals):
                            continue
                        row = [Paragraph(label, spark_label)]
                        for v in vals:
                            row.append(Paragraph(f"{v:.1f}%", spark_value))
                        row.append(_spark(vals))
                        spark_rows.append(row)

                    if len(spark_rows) > 1:
                        # Dynamic column widths — split the available width
                        # across N month cells + 1 label + 1 sparkline.
                        label_w = 60.0
                        spark_w = 120.0
                        per_month = max(28.0, (430.0 - label_w - spark_w) / n_months)
                        col_widths = [label_w] + [per_month] * n_months + [spark_w]
                        spark_table = Table(spark_rows, colWidths=col_widths)
                        spark_table.setStyle(TableStyle([
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#374151")),
                            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#374151")),
                            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5E7EB")),
                            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]))
                        elements.append(Paragraph(f"{n_months}-Month Achievement Trend", ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, fontName="Helvetica-Bold", spaceBefore=4, spaceAfter=4, textColor=colors.HexColor("#374151"))))
                        elements.append(spark_table)
                        elements.append(Spacer(1, 8))

                # Per-branch Targets — Sales & GP Achievement (mirrors the
                # consolidated layout above so the user sees, for each branch,
                # the same Sales Actual / Sales Target / Sales % / GP Actual /
                # GP Target / GP % breakdown — not just the 4 percentages.
                # v211.2 (16/05/2026): User explicitly asked "if select all
                # branches or only 2 or 3 branches, i need to know the
                # targets - sales and achievement" — they want absolute
                # values per branch, not only percentages.
                br_targets = (targets_data or {}).get("branches") or []
                if len(br_targets) > 1:
                    elements.append(Paragraph(
                        "Branch-wise Targets — Sales & GP Achievement",
                        ParagraphStyle("BrTgtHead", parent=styles["Normal"],
                                       fontSize=10, fontName="Helvetica-Bold",
                                       spaceBefore=4, spaceAfter=4,
                                       textColor=colors.HexColor("#8B1A3A"))
                    ))
                    br_name_style = ParagraphStyle(
                        "BrTgtName", parent=styles["Normal"], fontSize=9,
                        fontName="Helvetica-Bold",
                        textColor=colors.HexColor("#FFFFFF"), alignment=0,
                    )
                    for br in br_targets:
                        bm = br.get("mtd") or {}
                        by = br.get("ytd") or {}
                        bms = bm.get("sales") or {}
                        bmg = bm.get("gp") or {}
                        bys = by.get("sales") or {}
                        byg = by.get("gp") or {}
                        # Skip rendering a branch that has no targets and no
                        # actuals — keeps the report compact.
                        _has_data = any([
                            (bms.get('target') or 0) > 0, (bms.get('actual') or 0) > 0,
                            (bmg.get('target') or 0) > 0, (bmg.get('actual') or 0) > 0,
                            (bys.get('target') or 0) > 0, (bys.get('actual') or 0) > 0,
                            (byg.get('target') or 0) > 0, (byg.get('actual') or 0) > 0,
                        ])
                        if not _has_data:
                            continue
                        # Build an 8-column table per branch with a branch-name
                        # banner row + header row + MTD + YTD.
                        br_name = (br.get('branch') or '').title() or 'Branch'
                        per_rows = [
                            # Branch banner — spans all 8 columns
                            [Paragraph(br_name, br_name_style)] + [""] * 7,
                            # Column header row (reuses the consolidated styles)
                            [
                                Paragraph("Period", tgt_head_style),
                                Paragraph("Sales Actual", tgt_head_style),
                                Paragraph("Sales Target", tgt_head_style),
                                Paragraph("Sales %", tgt_head_style),
                                Paragraph("GP Actual", tgt_head_style),
                                Paragraph("GP Target", tgt_head_style),
                                Paragraph("GP %", tgt_head_style),
                                Paragraph("vs Pace", tgt_head_style),
                            ],
                        ]
                        br_tier_meta_rows: list = []  # (row_idx, sales_tier, gp_tier, delta_tier)
                        for label, s, g in (("MTD", bms, bmg), ("YTD", bys, byg)):
                            # Skip empty halves (e.g. brand-new branch w/o YTD)
                            if not (s or g):
                                continue
                            _per_delta_para, _per_delta_tier = _delta_paragraph(s, g, "mtd" if label == "MTD" else "ytd")
                            per_rows.append([
                                Paragraph(f"<b>{label}</b>", tgt_label_style),
                                Paragraph(_dh(_fmt(s.get('actual') or 0), 8), tgt_value_style_sm),
                                Paragraph(_dh(_fmt(s.get('target') or 0), 8), tgt_value_style_sm),
                                Paragraph(_tgt_pct_cell(s), tgt_value_style),
                                Paragraph(_dh(_fmt(g.get('actual') or 0), 8), tgt_value_style_sm),
                                Paragraph(_dh(_fmt(g.get('target') or 0), 8), tgt_value_style_sm),
                                Paragraph(_tgt_pct_cell(g), tgt_value_style),
                                _per_delta_para,
                            ])
                            br_tier_meta_rows.append((
                                len(per_rows) - 1,
                                s.get("tier") or "red",
                                g.get("tier") or "red",
                                _per_delta_tier,
                            ))
                        if len(per_rows) <= 2:
                            continue  # only header rows, nothing to render
                        # v211.8: same column widths as the consolidated table
                        # so headers/values line up across the report.
                        per_table = Table(per_rows, colWidths=[44, 80, 80, 46, 80, 80, 42, 58])
                        per_style_cmds = [
                            # Branch banner row
                            ("SPAN", (0, 0), (-1, 0)),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                            ("LEFTPADDING", (0, 0), (-1, 0), 8),
                            # Column header row
                            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#8B1A3A")),
                            # Outer frame + interior
                            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
                            ("INNERGRID", (0, 1), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]
                        for r_idx, s_tier, g_tier, d_tier in br_tier_meta_rows:
                            per_style_cmds.append(("BACKGROUND", (3, r_idx), (3, r_idx), _tier_bg.get(s_tier, colors.white)))
                            per_style_cmds.append(("TEXTCOLOR", (3, r_idx), (3, r_idx), _tier_fg.get(s_tier, colors.black)))
                            per_style_cmds.append(("BACKGROUND", (6, r_idx), (6, r_idx), _tier_bg.get(g_tier, colors.white)))
                            per_style_cmds.append(("TEXTCOLOR", (6, r_idx), (6, r_idx), _tier_fg.get(g_tier, colors.black)))
                            # vs Pace cell — independent tier
                            per_style_cmds.append(("BACKGROUND", (7, r_idx), (7, r_idx), _tier_bg.get(d_tier, colors.white)))
                            per_style_cmds.append(("TEXTCOLOR", (7, r_idx), (7, r_idx), _tier_fg.get(d_tier, colors.black)))
                        per_table.setStyle(TableStyle(per_style_cmds))
                        # Keep each branch's mini-table glued together — never
                        # split the header from its MTD/YTD rows across a page.
                        elements.append(KeepTogether([per_table, Spacer(1, 6)]))
                    elements.append(Spacer(1, 8))
        except Exception as _tgte:
            logger.warning(f"export-report: target section failed: {_tgte}")

        # 6-Month Turnover Trend sparkline
        trend = monthly_trend or []
        if trend and any((p.get('value') or 0) > 0 for p in trend):
            try:
                from reportlab.graphics.shapes import Drawing, String, Line, Circle, Rect
                from reportlab.graphics.charts.linecharts import HorizontalLineChart
                max_val = max((p.get('value') or 0) for p in trend) or 1
                min_val = min((p.get('value') or 0) for p in trend)
                # Build using primitive shapes for better typographic control
                td = Drawing(540, 120)
                td.add(String(270, 102, "6-Month Turnover Trend", textAnchor="middle", fontName="Helvetica-Bold", fontSize=11, fillColor=colors.HexColor("#1A1A2E")))
                # Plot area
                ox, oy, ow, oh = 45, 20, 450, 65
                # Baseline
                td.add(Line(ox, oy, ox + ow, oy, strokeColor=colors.HexColor("#E5E7EB"), strokeWidth=0.5))
                td.add(Line(ox, oy + oh, ox + ow, oy + oh, strokeColor=colors.HexColor("#F3F4F6"), strokeWidth=0.5, strokeDashArray=[2, 2]))
                n = len(trend)
                step = ow / max(n - 1, 1)
                # Compute points
                pts = []
                span = (max_val - min_val) or max_val or 1
                for i, p in enumerate(trend):
                    v = p.get('value') or 0
                    px = ox + i * step
                    py = oy + ((v - min_val) / span) * oh
                    pts.append((px, py, v))
                # Draw connected line segments
                for i in range(len(pts) - 1):
                    x1, y1, _ = pts[i]
                    x2, y2, _ = pts[i + 1]
                    td.add(Line(x1, y1, x2, y2, strokeColor=colors.HexColor("#8B1A3A"), strokeWidth=1.8))
                # Dots + value labels + month labels
                for i, (px, py, v) in enumerate(pts):
                    td.add(Circle(px, py, 2.5, fillColor=colors.HexColor("#8B1A3A"), strokeColor=colors.white, strokeWidth=1))
                    # Value label above point (compact format)
                    vl = f"{v/1_000_000:.1f}M" if v >= 1_000_000 else (f"{v/1_000:.0f}K" if v >= 1000 else f"{v:.0f}")
                    td.add(String(px, py + 6, vl, textAnchor="middle", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#6B7280")))
                    # Month label below baseline
                    td.add(String(px, oy - 10, trend[i].get('label', ''), textAnchor="middle", fontName="Helvetica", fontSize=8, fillColor=colors.HexColor("#111827")))
                # MoM delta badge
                if len(trend) >= 2:
                    prev, curr = trend[-2].get('value') or 0, trend[-1].get('value') or 0
                    if prev > 0:
                        delta_pct = ((curr - prev) / prev) * 100
                        sign = "+" if delta_pct >= 0 else "-"
                        color = colors.HexColor("#10B981") if delta_pct >= 0 else colors.HexColor("#DC2626")
                        td.add(String(ox + ow, 102, f"MoM {sign}{abs(delta_pct):.1f}%", textAnchor="end", fontName="Helvetica-Bold", fontSize=10, fillColor=color))
                elements.append(td)
                elements.append(Spacer(1, 8))
            except Exception as _se:
                logger.warning(f"Trend sparkline build failed, continuing: {_se}")

        # Branch Contribution Doughnut Chart (sales % by branch)
        if branches and len(branches) > 0:
            try:
                from reportlab.graphics.shapes import Drawing, String
                from reportlab.graphics.charts.piecharts import Pie
                # Sort by sales desc for consistent color mapping
                br_sorted = sorted(
                    [b for b in branches if (b.get('total_sales') or 0) > 0],
                    key=lambda x: -(x.get('total_sales', 0))
                )
                if br_sorted:
                    total_br_sales = sum(b.get('total_sales', 0) for b in br_sorted) or 1
                    palette = [
                        colors.HexColor("#8B1A3A"),
                        colors.HexColor("#D4A017"),
                        colors.HexColor("#7C3AED"),
                        colors.HexColor("#0EA5E9"),
                        colors.HexColor("#10B981"),
                        colors.HexColor("#F97316"),
                        colors.HexColor("#64748B"),
                    ]
                    d = Drawing(520, 170)
                    # Title on the drawing
                    d.add(String(260, 155, "Branch Contribution (by Sales)", textAnchor="middle", fontName="Helvetica-Bold", fontSize=11, fillColor=colors.HexColor("#1A1A2E")))

                    pie = Pie()
                    pie.x = 60
                    pie.y = 15
                    pie.width = 125
                    pie.height = 125
                    pie.data = [b.get('total_sales', 0) for b in br_sorted]
                    pie.labels = None  # we'll build a custom legend
                    pie.simpleLabels = 1
                    pie.sideLabels = 0
                    pie.slices.strokeColor = colors.white
                    pie.slices.strokeWidth = 2
                    for i, _ in enumerate(br_sorted):
                        pie.slices[i].fillColor = palette[i % len(palette)]
                    # Create the doughnut hole effect with an inner circle
                    from reportlab.graphics.shapes import Circle
                    d.add(pie)
                    d.add(Circle(pie.x + pie.width/2, pie.y + pie.height/2, 32, fillColor=colors.white, strokeColor=colors.white))

                    # Manual legend on the right: color swatch + branch name + share %
                    from reportlab.graphics.shapes import Rect
                    legend_x = 220
                    legend_y = 130
                    for i, b in enumerate(br_sorted):
                        share = (b.get('total_sales', 0) / total_br_sales * 100) if total_br_sales else 0
                        yy = legend_y - i * 18
                        d.add(Rect(legend_x, yy, 12, 12, fillColor=palette[i % len(palette)], strokeColor=palette[i % len(palette)]))
                        label = f"{b.get('branch','')}  —  AED {_fmt(b.get('total_sales',0))}  ({share:.1f}%)"
                        d.add(String(legend_x + 18, yy + 2, label, fontName="Helvetica", fontSize=9, fillColor=colors.HexColor("#111827")))
                    elements.append(d)
                    elements.append(Spacer(1, 10))
            except Exception as _ce:
                logger.warning(f"Donut chart build failed, continuing: {_ce}")

        # v212.0 (16/05/2026) — Gold Making Discount section.
        # v213.3 (18/05/2026): skipped in lite mode — per-branch tables ~
        # double PDF build time on Render free-tier. Headline % still
        # on the cover chip.
        try:
            gmd_payload = {} if lite else ((kpi.get("gold_making_discount") or {}) if isinstance(kpi, dict) else {})
            if gmd_payload.get("available"):
                combined = gmd_payload.get("combined") or {}
                by_article = gmd_payload.get("by_article") or {}
                by_branch_gmd = gmd_payload.get("by_branch") or []

                tier_bg = {"green": colors.HexColor("#DCFCE7"),
                           "amber": colors.HexColor("#FEF3C7"),
                           "red":   colors.HexColor("#FEE2E2")}
                tier_fg = {"green": colors.HexColor("#15803D"),
                           "amber": colors.HexColor("#B45309"),
                           "red":   colors.HexColor("#B91C1C")}

                # v212.0 (16/05/2026): the per-row tier colour MUST live on
                # the Paragraph itself — ReportLab's TableStyle TEXTCOLOR
                # command is overridden by a Paragraph's own textColor, so
                # plain BACKGROUND-only highlighting leaves the % text in
                # default black. Generate per-tier ParagraphStyles upfront.
                def _pct_style(t):
                    return ParagraphStyle(
                        f"GmdPct_{t}", parent=styles["Normal"], fontSize=9,
                        fontName="Helvetica-Bold", alignment=1,
                        textColor=tier_fg.get(t, colors.HexColor("#1A1A2E")),
                    )
                pct_style_by_tier = {t: _pct_style(t) for t in ("green", "amber", "red", "unknown")}

                elements.append(Paragraph("Gold Making Discount", section_style))
                # Inline note explaining the formula so the report is self-documenting.
                elements.append(Paragraph(
                    "<i>Discount = Making Amt. − Collected Making Amount &nbsp; · &nbsp; "
                    f"Discount % = Discount / Making Amt. &nbsp; · &nbsp; "
                    f"Thresholds: <font color=\"#15803D\">≤ 30%</font> healthy, "
                    f"<font color=\"#B45309\">30–50%</font> watch, "
                    f"<font color=\"#B91C1C\">≥ 50%</font> alert</i>",
                    ParagraphStyle("GmdNote", parent=styles["Normal"], fontSize=8,
                                   textColor=colors.HexColor("#6B7280"),
                                   spaceBefore=0, spaceAfter=4, leading=10)
                ))

                head = ParagraphStyle("GmdHead", parent=styles["Normal"], fontSize=9,
                                      fontName="Helvetica-Bold",
                                      textColor=colors.HexColor("#FFFFFF"), alignment=1)
                label = ParagraphStyle("GmdLabel", parent=styles["Normal"], fontSize=9,
                                       fontName="Helvetica-Bold",
                                       textColor=colors.HexColor("#111827"), alignment=0)
                val = ParagraphStyle("GmdVal", parent=styles["Normal"], fontSize=8,
                                     fontName="Helvetica-Bold",
                                     textColor=colors.HexColor("#1A1A2E"), alignment=2,
                                     leading=10)
                pct_style = ParagraphStyle("GmdPct", parent=styles["Normal"], fontSize=9,
                                           fontName="Helvetica-Bold", alignment=1)

                def _gmd_pct_cell(r: dict) -> str:
                    p = r.get("discount_pct")
                    return f"{p:.1f}%" if isinstance(p, (int, float)) else "—"

                def _gmd_pct_para(r: dict):
                    """Build the % cell as a Paragraph whose own textColor
                    matches the tier — bypasses ReportLab's quirk where a
                    Paragraph's textColor overrides TableStyle TEXTCOLOR."""
                    return Paragraph(
                        _gmd_pct_cell(r),
                        pct_style_by_tier.get(r.get("tier") or "unknown", pct_style),
                    )

                # Roll-up table: Combined / GJW / GCGB
                roll_rows = [[
                    Paragraph("Scope", head),
                    Paragraph("Making Amt.", head),
                    Paragraph("Collected", head),
                    Paragraph("Discount", head),
                    Paragraph("Discount %", head),
                ]]
                roll_tier_meta = []
                def _push(scope_label, r):
                    if not r or not r.get("making_amount"):
                        return
                    roll_rows.append([
                        Paragraph(f"<b>{scope_label}</b>", label),
                        Paragraph(_dh(_fmt(r.get('making_amount') or 0), 8), val),
                        Paragraph(_dh(_fmt(r.get('collected_making') or 0), 8), val),
                        Paragraph(_dh(_fmt(r.get('discount_aed') or 0), 8), val),
                        _gmd_pct_para(r),
                    ])
                    roll_tier_meta.append((len(roll_rows) - 1, r.get("tier") or "amber"))
                _push("Combined (GJW + GCGB)", combined)
                _push("GJW — Gold Jewellery", by_article.get("GJW") or {})
                _push("GCGB — Coins & Bars",  by_article.get("GCGB") or {})

                roll_table = Table(roll_rows, colWidths=[150, 95, 95, 95, 70])
                roll_style = [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
                # Highlight the % column for each row based on tier.
                for r_idx, t in roll_tier_meta:
                    roll_style.append(("BACKGROUND", (4, r_idx), (4, r_idx), tier_bg.get(t, colors.white)))
                    roll_style.append(("TEXTCOLOR",  (4, r_idx), (4, r_idx), tier_fg.get(t, colors.black)))
                roll_table.setStyle(TableStyle(roll_style))
                elements.append(roll_table)
                elements.append(Spacer(1, 6))

                # Per-branch breakdown — only when 2+ branches are in scope.
                # Otherwise the roll-up above already tells the full story.
                if len(by_branch_gmd) >= 2:
                    br_head = ParagraphStyle("GmdBrHead", parent=head, alignment=1)
                    br_rows = [[
                        Paragraph("Branch", br_head),
                        Paragraph("Gold Disc %", br_head),
                        Paragraph("GJW Disc %", br_head),
                        Paragraph("GCGB Disc %", br_head),
                        Paragraph("Discount", br_head),
                    ]]
                    br_tier_rows = []
                    for b in by_branch_gmd:
                        nm = (b.get("branch") or "").upper()
                        gjw = (b.get("gjw") or {})
                        gcgb = (b.get("gcgb") or {})
                        br_rows.append([
                            Paragraph(f"<b>{nm}</b>", label),
                            _gmd_pct_para(b),
                            _gmd_pct_para(gjw),
                            _gmd_pct_para(gcgb),
                            Paragraph(_dh(_fmt(b.get('discount_aed') or 0), 8), val),
                        ])
                        br_tier_rows.append((
                            len(br_rows) - 1,
                            b.get("tier") or "amber",
                            gjw.get("tier") or "amber",
                            gcgb.get("tier") or "amber",
                        ))
                    br_table = Table(br_rows, colWidths=[110, 80, 80, 80, 130])
                    br_style = [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                        ("ALIGN", (4, 1), (4, -1), "RIGHT"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                    for r_idx, t, t_gjw, t_gcgb in br_tier_rows:
                        br_style.append(("BACKGROUND", (1, r_idx), (1, r_idx), tier_bg.get(t, colors.white)))
                        br_style.append(("TEXTCOLOR",  (1, r_idx), (1, r_idx), tier_fg.get(t, colors.black)))
                        br_style.append(("BACKGROUND", (2, r_idx), (2, r_idx), tier_bg.get(t_gjw, colors.white)))
                        br_style.append(("TEXTCOLOR",  (2, r_idx), (2, r_idx), tier_fg.get(t_gjw, colors.black)))
                        br_style.append(("BACKGROUND", (3, r_idx), (3, r_idx), tier_bg.get(t_gcgb, colors.white)))
                        br_style.append(("TEXTCOLOR",  (3, r_idx), (3, r_idx), tier_fg.get(t_gcgb, colors.black)))
                    br_table.setStyle(TableStyle(br_style))
                    elements.append(br_table)
                    elements.append(Spacer(1, 10))
        except Exception as _gmd_err:
            logger.warning(f"Gold Making Discount section build failed, continuing: {_gmd_err}")

        # Top-5 Performers across all branches (by profit)
        # v213.3 (18/05/2026): skipped in lite mode — heavy table + lookups.
        if salespeople and not lite:
            code_map_cov = name_to_code or {}
            def _lookup_code_cov(nm: str) -> str:
                if not nm:
                    return "-"
                k = nm.strip().upper()
                if k in code_map_cov: return code_map_cov[k]
                f = k.split(" ")[0] if k else ""
                if f and f in code_map_cov: return code_map_cov[f]
                return "-"
            top5 = sorted(salespeople, key=lambda x: -(x.get("total_profit", 0)))[:5]
            if top5:
                elements.append(Paragraph("Top 5 Performers (Overall)", section_style))
                name_cell_cover = ParagraphStyle("EmpNameCellCover", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=11, textColor=colors.HexColor("#111827"))
                top_data = [["Rank", "Employee", "Code", "Branch", "Gross Profit", "Sales"]]
                for i, sp in enumerate(top5, 1):
                    nm = sp.get('sales_person', '')
                    top_data.append([
                        f"#{i}",
                        Paragraph(nm, name_cell_cover),
                        _lookup_code_cov(nm),
                        sp.get('branch', ''),
                        Paragraph(_dh(_fmt(sp.get('total_profit', 0)), 9), name_cell_cover),
                        Paragraph(_dh(_fmt(sp.get('total_sales', 0)), 9), name_cell_cover),
                    ])
                top_table = Table(top_data, colWidths=[35, 180, 40, 75, 100, 110], repeatRows=1)
                top_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (0, 0), (0, -1), "CENTER"),
                    ("ALIGN", (2, 0), (2, -1), "CENTER"),
                    ("ALIGN", (4, 0), (-1, -1), "RIGHT"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FDF7F9")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]))
                elements.append(top_table)
        # Push the rest of the content (KPI Summary, branch tables, etc.) onto the next page
        elements.append(PageBreak())
    except Exception as _hx:
        logger.warning(f"PDF cover page build failed, continuing: {_hx}")
    # ============ END HIGHLIGHTS COVER PAGE ============

    # KPI Summary Table
    elements.append(Paragraph("KPI Summary", section_style))
    kpi_data = [
        ["Metric", "Value"],
        ["Turnover (Net)", _dh_cell(kpi.get('turnover_net', 0))],
        ["Avg Turnover/Day", _dh_cell(kpi.get('avg_turnover', 0))],
        ["Gold Gross Weight", f"{kpi.get('total_gold_weight', 0):,.3f} gm"],
        ["Avg Gold Weight/Day", f"{kpi.get('avg_weight', 0):,.3f} gm"],
        ["Studded Value", _dh_cell(kpi.get('diamond_silver_value', 0))],
        ["Avg Studded/Day", _dh_cell(kpi.get('avg_studded', 0))],
        ["Gross Profit", _dh_cell(kpi.get('gross_profit', 0))],
        # v209 (15/05/2026): Profit Margin must use the same denominator
        # as the cover-page tile (= turnover_net, post-discount) so the
        # report doesn't show "9.5% in summary" vs "9.9% in header" for the
        # same numbers.
        ["Profit Margin", f"{((kpi.get('gross_profit',0) / kpi.get('turnover_net',1)) * 100):.1f}%" if kpi.get('turnover_net') else "0.0%"],
        ["Total Bills", f"{kpi.get('total_bills', 0):,}"],
        ["Avg Bills/Day", f"{kpi.get('avg_bills', 0):.1f}"],
        ["Data Days", f"{kpi.get('num_data_days', 0)}"],
    ]
    t = Table(kpi_data, colWidths=[140, 160], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9FB")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 10))

    # v211 (15/05/2026): Branch-wise Performance moved up to immediately
    # follow the consolidated KPI Summary — the user asked that "after every
    # total summary we have branches also" so leadership scans each total
    # then immediately sees how each branch contributes.
    if branches:
        elements.append(Paragraph("Branch-wise Performance", section_style))
        # v209 (15/05/2026): use NET amount for the "Sales" column so the
        # figure agrees with the header KPI tile ("Turnover (Net)") and
        # the KPI Summary table.
        _bw_num_days = kpi.get("num_data_days", 1) or 1
        bw_data = [["Branch", "Sales (Net)", "Profit", "Margin %", "Gold Wt", "Bills", "Staff", "Avg/Day"]]
        for b in branches:
            b_sales = b.get("net_amount", b.get("sales_amount", 0))
            b_profit = b.get("profit", 0)
            margin = f"{(b_profit / b_sales * 100):.1f}%" if b_sales > 0 else "0%"
            bw_data.append([
                b.get("branch", ""),
                _dh_cell(b_sales, size=8),
                _dh_cell(b_profit, size=8),
                margin,
                f"{b.get('gross_wt', 0):,.1f} gm",
                str(b.get("bills", 0)),
                str(b.get("salespeople_count", 0)),
                _dh_cell(b_sales / _bw_num_days, size=8),
            ])
        # Widened Sales/Profit/Avg-Day columns (7-digit values previously
        # spilled into the Staff column on the 30pt original width).
        t_bw = Table(bw_data, colWidths=[60, 75, 65, 40, 55, 30, 40, 75], repeatRows=1)
        t_bw.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#374151")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9FB")]),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        elements.append(t_bw)
        elements.append(Spacer(1, 10))

    # Gold Purity Sales Breakdown (Turnover by Karat)
    gpb = kpi.get("gold_purity_breakdown", {})
    if gpb:
        elements.append(Paragraph("Gold Jewellery - Purity Breakdown", section_style))
        total_gold_sales = sum(v.get("net_amount", 0) for k, v in gpb.items() if k != "OTHER")
        total_gold_wt = sum(v.get("gross_wt", 0) for k, v in gpb.items() if k != "OTHER")
        gold_sale_data = [["Purity", "Net Amount", "Weight (gm)", "Bills", "% of Gold"]]
        for purity, v in sorted(gpb.items(), key=lambda x: -(x[1].get("net_amount", 0))):
            if purity == "OTHER":
                continue
            pct = (v.get("net_amount", 0) / total_gold_sales * 100) if total_gold_sales > 0 else 0
            gold_sale_data.append([
                purity,
                _dh_cell(v.get('net_amount', 0)),
                f"{v.get('gross_wt', 0):,.3f}",
                str(v.get("bills", 0)),
                f"{pct:.1f}%",
            ])
        gold_sale_data.append([
            "Total", _dh_cell(total_gold_sales, bold=True), f"{total_gold_wt:,.3f}", "", "100%"
        ])
        t_gs = Table(gold_sale_data, colWidths=[60, 110, 90, 50, 70], repeatRows=1)
        t_gs.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D4A017")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#FFFBEB")]),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FEF3C7")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_gs)
        elements.append(Spacer(1, 10))

        # v211 (15/05/2026): Per-branch Gold Purity table — render below
        # the consolidated total so the user sees each branch's contribution
        # immediately after the rollup. Skipped for single-branch reports
        # since the consolidated total is already that branch's number.
        _is_single_branch_gp = len((period_info.get("branches_selected") or [])) == 1
        if branch_gold_purity and not _is_single_branch_gp:
            elements.append(Paragraph("Branch-wise Gold Purity Breakdown", section_style))
            for branch_name in sorted(branch_gold_purity.keys()):
                purities = branch_gold_purity[branch_name]
                total_br_gold = sum(v.get("net_amount", 0) for v in purities.values() if isinstance(v, dict))
                branch_heading = Paragraph(f"<b>{branch_name}</b>", ParagraphStyle("BranchNameTop", parent=styles["Normal"], fontSize=10, spaceBefore=6, spaceAfter=2, textColor=colors.HexColor("#8B1A3A")))
                br_gold_data = [["Purity", "Net Amount", "Weight (gm)", "Bills", "%"]]
                for purity, v in sorted(purities.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                    if purity == "OTHER" or not isinstance(v, dict):
                        continue
                    pct = (v.get("net_amount", 0) / total_br_gold * 100) if total_br_gold > 0 else 0
                    br_gold_data.append([purity, _dh_cell(v.get('net_amount', 0), size=8), f"{v.get('gross_wt', 0):,.3f}", str(v.get("bills", 0)), f"{pct:.1f}%"])
                if len(br_gold_data) > 1:
                    t_bgp_top = Table(br_gold_data, colWidths=[50, 100, 80, 40, 50], repeatRows=1)
                    t_bgp_top.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D4A017")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFFBEB")]),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]))
                    elements.append(KeepTogether([branch_heading, t_bgp_top, Spacer(1, 4)]))
            elements.append(Spacer(1, 8))

    # Studded Jewellery - Category Sales Breakdown
    ab = kpi.get("article_breakdown", [])
    studded_articles = [a for a in ab if not a.get("is_gold", False)] if ab else []
    if not studded_articles:
        # Fallback: use studded_breakdown from kpi
        sb = kpi.get("studded_breakdown", {})
        if sb:
            studded_articles = [{"label": k, "sales_amount": v, "gross_wt": 0, "bills": 0, "is_gold": False} for k, v in sb.items()]
    if studded_articles:
        elements.append(Paragraph("Studded Jewellery - Category Breakdown", section_style))
        total_studded_sales = sum(a.get("sales_amount", 0) for a in studded_articles)
        studded_sale_data = [["Category", "Net Amount", "Weight (gm)", "Bills", "% of Studded"]]
        for a in sorted(studded_articles, key=lambda x: -(x.get("sales_amount", 0))):
            pct = (a.get("sales_amount", 0) / total_studded_sales * 100) if total_studded_sales > 0 else 0
            studded_sale_data.append([
                a.get("label", a.get("article_type", "")),
                _dh_cell(a.get('sales_amount', 0)),
                f"{a.get('gross_wt', 0):,.3f}",
                str(a.get("bills", 0)),
                f"{pct:.1f}%",
            ])
        studded_sale_data.append([
            "Total", _dh_cell(total_studded_sales, bold=True), "", "", "100%"
        ])
        t_ss = Table(studded_sale_data, colWidths=[100, 100, 80, 50, 70], repeatRows=1)
        t_ss.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F5F3FF")]),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EDE9FE")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_ss)
        elements.append(Spacer(1, 10))

        # v211 (15/05/2026): Per-branch Studded table — render below
        # the consolidated total so each branch's studded mix appears
        # right after the rollup. Skipped for single-branch reports.
        _is_single_branch_st = len((period_info.get("branches_selected") or [])) == 1
        if branch_studded_articles and not _is_single_branch_st:
            elements.append(Paragraph("Branch-wise Studded Breakdown", section_style))
            for branch_name in sorted(branch_studded_articles.keys()):
                articles = branch_studded_articles[branch_name]
                total_br_stud = sum(v.get("net_amount", 0) for v in articles.values() if isinstance(v, dict))
                branch_heading_s = Paragraph(f"<b>{branch_name}</b>", ParagraphStyle("BranchNameSTop", parent=styles["Normal"], fontSize=10, spaceBefore=6, spaceAfter=2, textColor=colors.HexColor("#7C3AED")))
                br_stud_data = [["Category", "Net Amount", "Weight (gm)", "Bills", "%"]]
                for art, v in sorted(articles.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                    if not isinstance(v, dict):
                        continue
                    pct = (v.get("net_amount", 0) / total_br_stud * 100) if total_br_stud > 0 else 0
                    br_stud_data.append([art, _dh_cell(v.get('net_amount', 0), size=8), f"{v.get('gross_wt', 0):,.3f}", str(v.get("bills", 0)), f"{pct:.1f}%"])
                if len(br_stud_data) > 1:
                    t_bsa_top = Table(br_stud_data, colWidths=[90, 100, 70, 40, 50], repeatRows=1)
                    t_bsa_top.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                        ("ALIGN", (0, 0), (0, -1), "LEFT"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F3FF")]),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]))
                    elements.append(KeepTogether([branch_heading_s, t_bsa_top, Spacer(1, 4)]))
            elements.append(Spacer(1, 8))

    # Gold Profit Breakdown
    elements.append(Paragraph("Profit Breakdown", section_style))
    profit_data = [
        ["Category", "Amount", "% of Total"],
        ["Gold Gross Profit", _dh_cell(kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0))), f"{((kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0)) / max(kpi.get('gross_profit', 1), 1)) * 100):.1f}%"],
        ["  Making Profit", _dh_cell(kpi.get('gold_making_profit', 0)), ""],
        ["  Stone Profit", _dh_cell(kpi.get('gold_stone_profit', 0)), ""],
        ["Studded Profit", _dh_cell(kpi.get('diamond_profit', 0)), f"{((kpi.get('diamond_profit', 0) / max(kpi.get('gross_profit', 1), 1)) * 100):.1f}%"],
    ]
    # Add studded sub-items
    spb = kpi.get("studded_profit_breakdown", {})
    for name, val in sorted(spb.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1])):
        profit_val = val.get("profit", 0) if isinstance(val, dict) else val
        profit_data.append([f"  {name}", _dh_cell(profit_val), ""])

    t2 = Table(profit_data, colWidths=[160, 120, 80])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1565C0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F7FF")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t2)
    elements.append(Spacer(1, 10))

    # Gold Purity Table
    gpb = kpi.get("gold_purity_breakdown", {})
    if gpb:
        elements.append(Paragraph("Gold Profit by Karat", section_style))
        gold_table_data = [["Purity", "Making Profit", "Making %", "Discount", "Discount %"]]
        for purity, v in sorted(gpb.items(), key=lambda x: -(x[1].get("net_amount", 0))):
            if purity == "OTHER":
                continue
            gold_table_data.append([
                purity,
                _dh_cell(v.get('making_profit', 0)),
                f"{v.get('making_profit_pct', 0):.1f}%",
                _dh_cell(v.get('discount', 0)),
                f"{v.get('discount_pct', 0):.1f}%",
            ])
        t3 = Table(gold_table_data, colWidths=[60, 100, 70, 100, 70], repeatRows=1)
        t3.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D4A017")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFFBEB")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t3)
        elements.append(Spacer(1, 10))

    # Studded Article Breakdown — v210 (15/05/2026) restructured columns
    # to user-requested layout: Article | Profit | Profit % | Discount |
    # Discount %. The old layout had a confusing "Disc %" column that
    # rendered values like "MC 3231.9%" (collected_making was tiny so the
    # ratio exploded) and a duplicated "Net Disc %" — both removed.
    spb_data = kpi.get("studded_profit_breakdown", {})
    if spb_data and any(isinstance(v, dict) for v in spb_data.values()):
        elements.append(Paragraph("Studded Article Breakdown", section_style))
        article_table_data = [["Article", "Profit", "Profit %", "Discount", "Discount %"]]
        for article, v in sorted(spb_data.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1])):
            if isinstance(v, dict):
                # Profit % = profit / net (Margin on net). If net unavailable
                # fall back to charge so we don't divide by zero.
                _net = v.get("net_amount") or v.get("charge") or 0
                _profit_pct = (v.get("profit", 0) / _net * 100) if _net else 0
                article_table_data.append([
                    article,
                    _dh_cell(v.get('profit', 0)),
                    f"{_profit_pct:.1f}%",
                    _dh_cell(v.get('discount', 0)),
                    f"{v.get('net_discount_pct', 0):.1f}%",
                ])
        t_art = Table(article_table_data, colWidths=[100, 80, 60, 80, 60], repeatRows=1)
        t_art.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F3FF")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_art)
        elements.append(Spacer(1, 10))

    # Studded Purity Table
    spurity = kpi.get("studded_purity_breakdown", {})
    if spurity:
        elements.append(Paragraph("Studded Profit by Karat", section_style))
        studded_table_data = [["Purity", "Profit", "Discount", "Discount %"]]
        for purity, v in sorted(spurity.items(), key=lambda x: -(x[1].get("profit", 0))):
            if purity == "OTHER":
                continue
            studded_table_data.append([
                purity,
                _dh_cell(v.get('profit', 0)),
                _dh_cell(v.get('discount', 0)),
                f"{v.get('discount_pct', 0):.1f}%",
            ])
        t4 = Table(studded_table_data, colWidths=[60, 120, 120, 80], repeatRows=1)
        t4.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#90CAF9")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F7FF")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t4)

    # Branch Breakdown — Employee Rankings only
    # (Branch-wise Performance summary moved up to follow the KPI Summary —
    # see v211 (15/05/2026) restructure: "after every total summary we have
    # branches also". Employee Rankings stays at the end as a leaderboard.)
    if branches:
        # All Employees per branch (ranked by profit)
        # v213.3 (18/05/2026): the heaviest section — iterates N branches
        # and renders a full ranking table per branch. Skipping it in lite
        # mode is the single biggest contributor to the speedup that
        # unblocks the user's 8-minute hang on Render free-tier.
        if salespeople and not lite:
            elements.append(Spacer(1, 8))
            elements.append(Paragraph("Employee Rankings by Gross Profit", section_style))
            name_cell_style = ParagraphStyle(
                "EmpNameCell",
                parent=styles["Normal"],
                fontName="Helvetica",
                fontSize=8,
                leading=10,
                textColor=colors.HexColor("#111827"),
            )
            code_map = name_to_code or {}
            def _lookup_code(sp_name: str) -> str:
                if not sp_name:
                    return "-"
                key = sp_name.strip().upper()
                if key in code_map:
                    return code_map[key]
                # Fallback: try first token (first name)
                first = key.split(" ")[0] if key else ""
                if first and first in code_map:
                    return code_map[first]
                return "-"
            for b in branches:
                branch_name = b.get("branch", "")
                branch_sp = sorted([sp for sp in salespeople if sp.get("branch") == branch_name], key=lambda x: -(x.get("total_profit", 0)))
                if not branch_sp:
                    continue
                sp_data = [[f"{branch_name}", "Code", "Gross Profit", "Sales", "Weight", "Bills"]]
                for idx, sp in enumerate(branch_sp, 1):
                    sp_name = sp.get('sales_person', '')
                    name_text = f"#{idx} {sp_name}"
                    sp_data.append([
                        Paragraph(name_text, name_cell_style),
                        _lookup_code(sp_name),
                        _dh_cell(sp.get('total_profit', 0), size=8),
                        _dh_cell(sp.get('total_sales', 0), size=8),
                        f"{sp.get('total_gross_wt', 0):,.1f}",
                        str(sp.get("total_bills", 0)),
                    ])
                t6 = Table(sp_data, colWidths=[160, 40, 80, 85, 50, 30], repeatRows=1)
                t6.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6B7280")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (0, -1), "LEFT"),
                    ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF9F0")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                # Keep the whole branch sub-table together so it doesn't split across pages with just 1-2 rows
                elements.append(KeepTogether([t6, Spacer(1, 4)]))
    elements.append(Spacer(1, 16))

    # v211 (15/05/2026): Branch-wise Gold Purity and Studded Breakdowns
    # moved up directly under their consolidated total tables (per user
    # request "after every total summary we have branches also"). The old
    # standalone sections that used to render at the very end of the report
    # have been removed — they would have duplicated the content.

    # v213.8 (19/05/2026): Switched user-facing timestamps from UTC to
    # Asia/Dubai (UTC+04:00, no DST). Nishka operates only in UAE; the
    # directors reading these PDFs are always in Dubai local time. UTC
    # labels caused confusion ("Snapshot generated 07:13 UTC" while the
    # user's clock said 11:13 AM — they thought the PDF was 4 hours old).
    _dubai_now = datetime.now(timezone.utc) + timedelta(hours=4)
    _dubai_label = _dubai_now.strftime('%d/%m/%Y %H:%M GST')

    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#94A3B8"))
    elements.append(Paragraph(f"Generated on {_dubai_label} | Nishka One", footer_style))

    # v213.2 (18/05/2026): "PDF expiry watermark" — on every page footer
    # render a small "Snapshot generated DD/MM/YYYY HH:MM · Refresh in
    # mobile for live numbers" line so directors who receive an old PDF
    # via WhatsApp / email instantly see whether the snapshot is fresh.
    # Drawn directly on the canvas (not as a flowable) so it sits in the
    # bottom margin without affecting flow.
    _snapshot_label = _dubai_label

    def _draw_watermark(canvas_, doc_):
        canvas_.saveState()
        canvas_.setFont("Helvetica", 7)
        canvas_.setFillColor(colors.HexColor("#94A3B8"))
        # Text along the bottom-centre of the page. A4 width = 595 pt, so
        # centre x = 297. Bottom margin starts at ~42 pt — draw at 24 pt
        # which is comfortably inside the printable area on Render's PDF
        # consumer apps.
        canvas_.drawCentredString(
            doc_.pagesize[0] / 2,
            18,
            f"Snapshot generated {_snapshot_label}  ·  Refresh in mobile for live numbers  ·  Page {canvas_.getPageNumber()}",
        )
        canvas_.restoreState()

    doc.build(elements, onFirstPage=_draw_watermark, onLaterPages=_draw_watermark)
    # Release the heavy `elements` flowable list immediately — it's a big
    # chunk of ParagraphStyle/Table objects that ReportLab clones during
    # rendering. Combined with explicit gc, this knocks ~30-40 MB off peak
    # RAM on the Render free tier (the user reported 502s every time).
    elements = None
    import gc as _gc_pdf
    _gc_pdf.collect()
    buf.seek(0)

    filename_raw = f"Sales_Report_{period_info.get('label', 'report').replace(' ', '_')}.pdf"
    # Strip non-ASCII characters so HTTP Content-Disposition header stays Latin-1 safe
    filename = filename_raw.encode("ascii", "ignore").decode("ascii")
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


def _generate_excel(kpi: dict, period_info: dict, branches: list = None, salespeople: list = None, branch_gold_purity: dict = None, branch_studded_articles: dict = None, name_to_code: dict = None, targets_data: dict = None, target_history: list = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Report"

    # Styles
    header_font = Font(bold=True, color="FFFFFF", size=10)
    header_fill = PatternFill(start_color="8B1A3A", end_color="8B1A3A", fill_type="solid")
    gold_fill = PatternFill(start_color="D4A017", end_color="D4A017", fill_type="solid")
    blue_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    studded_fill = PatternFill(start_color="90CAF9", end_color="90CAF9", fill_type="solid")
    alt_fill = PatternFill(start_color="F8F9FB", end_color="F8F9FB", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="E5E7EB"),
        right=Side(style="thin", color="E5E7EB"),
        top=Side(style="thin", color="E5E7EB"),
        bottom=Side(style="thin", color="E5E7EB"),
    )
    right_align = Alignment(horizontal="right")

    row = 1
    # Title
    ws.cell(row=row, column=1, value="Nishka Jewellery - Sales Report").font = Font(bold=True, size=14, color="8B1A3A")
    row += 1
    period_text = period_info.get("label", "")
    if period_info.get("date_from") and period_info.get("date_to"):
        def _to_ddmmyyyy_xl(d):
            try:
                parts = d.split("-")
                return f"{parts[2]}/{parts[1]}/{parts[0]}"
            except Exception:
                return d
        period_text += f" ({_to_ddmmyyyy_xl(period_info['date_from'])} to {_to_ddmmyyyy_xl(period_info['date_to'])})"
    ws.cell(row=row, column=1, value=period_text).font = Font(size=10, color="64748B")
    row += 2

    # KPI Summary
    ws.cell(row=row, column=1, value="KPI Summary").font = Font(bold=True, size=12)
    row += 1
    kpi_headers = ["Metric", "Value"]
    for c, h in enumerate(kpi_headers, 1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = thin_border
    row += 1

    kpi_rows = [
        ("Turnover (Net)", f"AED {_fmt(kpi.get('turnover_net', 0))}"),
        ("Avg Turnover/Day", f"AED {_fmt(kpi.get('avg_turnover', 0))}"),
        ("Gold Gross Weight", f"{kpi.get('total_gold_weight', 0):,.3f} gm"),
        ("Avg Gold Weight/Day", f"{kpi.get('avg_weight', 0):,.3f} gm"),
        ("Studded Value", f"AED {_fmt(kpi.get('diamond_silver_value', 0))}"),
        ("Avg Studded/Day", f"AED {_fmt(kpi.get('avg_studded', 0))}"),
        ("Gross Profit", f"AED {_fmt(kpi.get('gross_profit', 0))}"),
        ("Profit Margin", f"{((kpi.get('gross_profit',0) / max(kpi.get('turnover_net',1),1)) * 100):.1f}%"),
        ("Total Bills", f"{kpi.get('total_bills', 0):,}"),
        ("Avg Bills/Day", f"{kpi.get('avg_bills', 0):.1f}"),
        ("Data Days", f"{kpi.get('num_data_days', 0)}"),
    ]
    for i, (metric, val) in enumerate(kpi_rows):
        c1 = ws.cell(row=row, column=1, value=metric)
        c2 = ws.cell(row=row, column=2, value=val)
        c1.border = thin_border
        c2.border = thin_border
        c2.alignment = right_align
        if i % 2 == 1:
            c1.fill = alt_fill
            c2.fill = alt_fill
        row += 1
    row += 1

    # ============ TARGETS — MTD & YTD ============
    # User explicitly asked for the target/achievement section to be in
    # both PDF and Excel. Renders MTD + YTD rows for Sales & GP with
    # tier-coloured % cells, then optional per-branch table.
    try:
        t_totals = (targets_data or {}).get("totals") or {}
        t_mtd = t_totals.get("mtd") or {}
        t_ytd = t_totals.get("ytd") or {}
        if t_mtd or t_ytd:
            tier_fills = {
                "green": PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid"),
                "amber": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
                "red": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
            }
            tier_fonts = {
                "green": Font(bold=True, color="065F46", size=10),
                "amber": Font(bold=True, color="92400E", size=10),
                "red": Font(bold=True, color="991B1B", size=10),
            }
            ws.cell(row=row, column=1, value="Targets - Sales & GP Achievement").font = Font(bold=True, size=12)
            row += 1
            t_headers = ["Period", "Sales Actual", "Sales Target", "Sales %", "GP Actual", "GP Target", "GP %"]
            for c, h in enumerate(t_headers, 1):
                cell = ws.cell(row=row, column=c, value=h)
                cell.font = header_font
                cell.fill = header_fill
                cell.border = thin_border
                cell.alignment = Alignment(horizontal="center")
            row += 1
            for label, m in (("MTD", t_mtd), ("YTD", t_ytd)):
                if not m:
                    continue
                s = m.get("sales") or {}
                g = m.get("gp") or {}
                ws.cell(row=row, column=1, value=label).font = Font(bold=True, size=10)
                ws.cell(row=row, column=2, value=f"AED {_fmt(s.get('actual') or 0)}").alignment = right_align
                ws.cell(row=row, column=3, value=f"AED {_fmt(s.get('target') or 0)}").alignment = right_align
                s_pct_cell = ws.cell(row=row, column=4, value=f"{(s.get('achievement_pct') or 0):.1f}%")
                s_pct_cell.alignment = right_align
                s_tier = s.get("tier") or "red"
                s_pct_cell.fill = tier_fills.get(s_tier, tier_fills["red"])
                s_pct_cell.font = tier_fonts.get(s_tier, tier_fonts["red"])
                ws.cell(row=row, column=5, value=f"AED {_fmt(g.get('actual') or 0)}").alignment = right_align
                ws.cell(row=row, column=6, value=f"AED {_fmt(g.get('target') or 0)}").alignment = right_align
                g_pct_cell = ws.cell(row=row, column=7, value=f"{(g.get('achievement_pct') or 0):.1f}%")
                g_pct_cell.alignment = right_align
                g_tier = g.get("tier") or "red"
                g_pct_cell.fill = tier_fills.get(g_tier, tier_fills["red"])
                g_pct_cell.font = tier_fonts.get(g_tier, tier_fonts["red"])
                for c in range(1, 8):
                    ws.cell(row=row, column=c).border = thin_border
                row += 1
            row += 1

            # Per-branch target rows
            br_targets = (targets_data or {}).get("branches") or []
            if len(br_targets) > 1:
                ws.cell(row=row, column=1, value="Targets by Branch").font = Font(bold=True, size=11)
                row += 1
                b_headers = ["Branch", "MTD Sales %", "MTD GP %", "YTD Sales %", "YTD GP %"]
                for c, h in enumerate(b_headers, 1):
                    cell = ws.cell(row=row, column=c, value=h)
                    cell.font = header_font
                    cell.fill = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
                    cell.border = thin_border
                    cell.alignment = Alignment(horizontal="center")
                row += 1
                for br in br_targets:
                    bm = br.get("mtd") or {}
                    by = br.get("ytd") or {}
                    cells_meta = [
                        (2, (bm.get("sales") or {})),
                        (3, (bm.get("gp") or {})),
                        (4, (by.get("sales") or {})),
                        (5, (by.get("gp") or {})),
                    ]
                    ws.cell(row=row, column=1, value=(br.get("branch") or "").title()).font = Font(bold=True, size=10)
                    for col, metric in cells_meta:
                        cell = ws.cell(row=row, column=col, value=f"{(metric.get('achievement_pct') or 0):.1f}%")
                        cell.alignment = right_align
                        tier = metric.get("tier") or "red"
                        cell.fill = tier_fills.get(tier, tier_fills["red"])
                        cell.font = tier_fonts.get(tier, tier_fonts["red"])
                    for c in range(1, 6):
                        ws.cell(row=row, column=c).border = thin_border
                    row += 1
                row += 1

            # N-Month Achievement Trend table — companion to the PDF
            # sparkline. Plain text columns since Excel sparklines require
            # an OOXML extension that openpyxl doesn't render reliably.
            hist = target_history or []
            if len(hist) >= 2:
                hist_ordered = list(reversed(hist))
                n_months = len(hist_ordered)
                month_lbls = [
                    f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][h['month']-1]} {h['year']}"
                    for h in hist_ordered
                ]
                ws.cell(row=row, column=1, value=f"{n_months}-Month Achievement Trend").font = Font(bold=True, size=11)
                row += 1
                trend_headers = ["Metric"] + month_lbls + ["Δ (last vs first)"]
                for c, h in enumerate(trend_headers, 1):
                    cell = ws.cell(row=row, column=c, value=h)
                    cell.font = header_font
                    cell.fill = PatternFill(start_color="374151", end_color="374151", fill_type="solid")
                    cell.border = thin_border
                    cell.alignment = Alignment(horizontal="center")
                row += 1
                combos = [
                    ("MTD Sales %", "mtd", "sales"),
                    ("MTD GP %", "mtd", "gp"),
                    ("YTD Sales %", "ytd", "sales"),
                    ("YTD GP %", "ytd", "gp"),
                ]
                for label, pk, mk in combos:
                    vals = []
                    for h in hist_ordered:
                        m = ((h.get("data") or {}).get("totals") or {}).get(pk) or {}
                        v = (m.get(mk) or {})
                        vals.append(float(v.get("achievement_pct") or 0))
                    if not any(v > 0 for v in vals):
                        continue
                    ws.cell(row=row, column=1, value=label).font = Font(bold=True, size=10)
                    for i, v in enumerate(vals):
                        ws.cell(row=row, column=2 + i, value=f"{v:.1f}%").alignment = right_align
                    delta = vals[-1] - vals[0]
                    delta_col = 2 + len(vals)
                    cell = ws.cell(row=row, column=delta_col, value=f"{'+' if delta > 0 else ''}{delta:.1f}pp")
                    cell.alignment = right_align
                    if delta > 0.5:
                        cell.fill = tier_fills["green"]
                        cell.font = tier_fonts["green"]
                    elif delta < -0.5:
                        cell.fill = tier_fills["red"]
                        cell.font = tier_fonts["red"]
                    for c in range(1, delta_col + 1):
                        ws.cell(row=row, column=c).border = thin_border
                    row += 1
                row += 1
    except Exception as _xte:
        logger.warning(f"export-report: excel target section failed: {_xte}")

    # Gold Purity Sales Breakdown
    gpb_sales = kpi.get("gold_purity_breakdown", {})
    if gpb_sales:
        ws.cell(row=row, column=1, value="Gold Jewellery - Purity Breakdown").font = Font(bold=True, size=12)
        row += 1
        gs_headers = ["Purity", "Net Amount", "Weight (gm)", "Bills", "% of Gold"]
        for c, h in enumerate(gs_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = gold_fill
            cell.border = thin_border
        row += 1
        total_gold_sales = sum(v.get("net_amount", 0) for k, v in gpb_sales.items() if k != "OTHER")
        total_gold_wt = sum(v.get("gross_wt", 0) for k, v in gpb_sales.items() if k != "OTHER")
        for i, (purity, v) in enumerate(sorted(gpb_sales.items(), key=lambda x: -(x[1].get("net_amount", 0)))):
            if purity == "OTHER":
                continue
            pct = (v.get("net_amount", 0) / total_gold_sales * 100) if total_gold_sales > 0 else 0
            ws.cell(row=row, column=1, value=purity).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('net_amount', 0))}")
            c2.border = thin_border; c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"{v.get('gross_wt', 0):,.3f}")
            c3.border = thin_border; c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=str(v.get("bills", 0)))
            c4.border = thin_border; c4.alignment = right_align
            c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%")
            c5.border = thin_border; c5.alignment = right_align
            if i % 2 == 1:
                for cc in range(1, 6):
                    ws.cell(row=row, column=cc).fill = alt_fill
            row += 1
        # Total row
        for c, val in enumerate(["Total", f"AED {_fmt(total_gold_sales)}", f"{total_gold_wt:,.3f}", "", "100%"], 1):
            cell = ws.cell(row=row, column=c, value=val)
            cell.border = thin_border
            cell.font = Font(bold=True)
            if c > 1:
                cell.alignment = right_align
        row += 2

    # Studded Jewellery - Category Sales Breakdown
    ab = kpi.get("article_breakdown", [])
    studded_articles = [a for a in ab if not a.get("is_gold", False)] if ab else []
    if not studded_articles:
        sb = kpi.get("studded_breakdown", {})
        if sb:
            studded_articles = [{"label": k, "sales_amount": v, "gross_wt": 0, "bills": 0, "is_gold": False} for k, v in sb.items()]
    if studded_articles:
        ws.cell(row=row, column=1, value="Studded Jewellery - Category Breakdown").font = Font(bold=True, size=12)
        row += 1
        ss_headers = ["Category", "Net Amount", "Weight (gm)", "Bills", "% of Studded"]
        studded_fill_hdr = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")
        for c, h in enumerate(ss_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = studded_fill_hdr
            cell.border = thin_border
        row += 1
        total_studded_sales = sum(a.get("sales_amount", 0) for a in studded_articles)
        for i, a in enumerate(sorted(studded_articles, key=lambda x: -(x.get("sales_amount", 0)))):
            pct = (a.get("sales_amount", 0) / total_studded_sales * 100) if total_studded_sales > 0 else 0
            ws.cell(row=row, column=1, value=a.get("label", a.get("article_type", ""))).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(a.get('sales_amount', 0))}")
            c2.border = thin_border; c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"{a.get('gross_wt', 0):,.3f}")
            c3.border = thin_border; c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=str(a.get("bills", 0)))
            c4.border = thin_border; c4.alignment = right_align
            c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%")
            c5.border = thin_border; c5.alignment = right_align
            if i % 2 == 1:
                for cc in range(1, 6):
                    ws.cell(row=row, column=cc).fill = alt_fill
            row += 1
        # Total row
        for c, val in enumerate(["Total", f"AED {_fmt(total_studded_sales)}", "", "", "100%"], 1):
            cell = ws.cell(row=row, column=c, value=val)
            cell.border = thin_border
            cell.font = Font(bold=True)
            if c > 1:
                cell.alignment = right_align
        row += 2

    # Profit Breakdown
    ws.cell(row=row, column=1, value="Profit Breakdown").font = Font(bold=True, size=12)
    row += 1
    for c, h in enumerate(["Category", "Amount", "% of Total"], 1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.font = header_font
        cell.fill = blue_fill
        cell.border = thin_border
    row += 1

    gp = kpi.get("gross_profit", 0) or 1
    profit_rows = [
        ("Gold Gross Profit", f"AED {_fmt(kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0)))}", f"{(kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0)) / gp * 100):.1f}%"),
        ("  Making Profit", f"AED {_fmt(kpi.get('gold_making_profit', 0))}", ""),
        ("  Stone Profit", f"AED {_fmt(kpi.get('gold_stone_profit', 0))}", ""),
        ("Studded Profit", f"AED {_fmt(kpi.get('diamond_profit', 0))}", f"{(kpi.get('diamond_profit', 0) / gp * 100):.1f}%"),
    ]
    spb = kpi.get("studded_profit_breakdown", {})
    for name, val in sorted(spb.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1])):
        profit_val = val.get("profit", 0) if isinstance(val, dict) else val
        profit_rows.append((f"  {name}", f"AED {_fmt(profit_val)}", ""))

    for i, (cat, amt, pct) in enumerate(profit_rows):
        ws.cell(row=row, column=1, value=cat).border = thin_border
        c2 = ws.cell(row=row, column=2, value=amt)
        c2.border = thin_border
        c2.alignment = right_align
        c3 = ws.cell(row=row, column=3, value=pct)
        c3.border = thin_border
        c3.alignment = right_align
        row += 1
    row += 1

    # Gold Purity Table
    gpb = kpi.get("gold_purity_breakdown", {})
    if gpb:
        ws.cell(row=row, column=1, value="Gold Profit by Karat").font = Font(bold=True, size=12)
        row += 1
        gold_headers = ["Purity", "Making Profit", "Making %", "Discount", "Discount %"]
        for c, h in enumerate(gold_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="1A1A2E", size=10)
            cell.fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
            cell.border = thin_border
        row += 1
        for i, (purity, v) in enumerate(sorted(gpb.items(), key=lambda x: -(x[1].get("net_amount", 0)))):
            if purity == "OTHER":
                continue
            ws.cell(row=row, column=1, value=purity).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('making_profit', 0))}")
            c2.border = thin_border
            c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"{v.get('making_profit_pct', 0):.1f}%")
            c3.border = thin_border
            c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=f"AED {_fmt(v.get('discount', 0))}")
            c4.border = thin_border
            c4.alignment = right_align
            c5 = ws.cell(row=row, column=5, value=f"{v.get('discount_pct', 0):.1f}%")
            c5.border = thin_border
            c5.alignment = right_align
            if i % 2 == 1:
                for col in range(1, 6):
                    ws.cell(row=row, column=col).fill = alt_fill
            row += 1
        row += 1

    # Studded Article Breakdown (with Diamond Discount)
    spb_data = kpi.get("studded_profit_breakdown", {})
    if spb_data and any(isinstance(v, dict) for v in spb_data.values()):
        ws.cell(row=row, column=1, value="Studded Article Breakdown").font = Font(bold=True, size=12)
        row += 1
        art_fill = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")
        art_alt = PatternFill(start_color="F5F3FF", end_color="F5F3FF", fill_type="solid")
        for c, h in enumerate(["Article", "Profit", "Discount", "Disc %", "Net Disc %"], 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = art_fill
            cell.border = thin_border
        row += 1
        for i, (article, v) in enumerate(sorted(spb_data.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1]))):
            if isinstance(v, dict):
                ws.cell(row=row, column=1, value=article).border = thin_border
                c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('profit', 0))}")
                c2.border = thin_border
                c2.alignment = right_align
                c3 = ws.cell(row=row, column=3, value=f"AED {_fmt(v.get('discount', 0))}")
                c3.border = thin_border
                c3.alignment = right_align
                label = v.get("special_discount_label", "-")
                special = v.get("special_discount_pct", 0)
                disc_col = f"{label} {special:.1f}%" if label != "-" else "-"
                c4 = ws.cell(row=row, column=4, value=disc_col)
                c4.border = thin_border
                c4.alignment = right_align
                c5 = ws.cell(row=row, column=5, value=f"{v.get('net_discount_pct', 0):.1f}%")
                c5.border = thin_border
                c5.alignment = right_align
                if i % 2 == 1:
                    for col in range(1, 6):
                        ws.cell(row=row, column=col).fill = art_alt
                row += 1
        row += 1

    # Studded Purity Table
    spurity = kpi.get("studded_purity_breakdown", {})
    if spurity:
        ws.cell(row=row, column=1, value="Studded Profit by Karat").font = Font(bold=True, size=12)
        row += 1
        stud_headers = ["Purity", "Profit", "Discount", "Discount %"]
        for c, h in enumerate(stud_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="1A1A2E", size=10)
            cell.fill = PatternFill(start_color="BBDEFB", end_color="BBDEFB", fill_type="solid")
            cell.border = thin_border
        row += 1
        for i, (purity, v) in enumerate(sorted(spurity.items(), key=lambda x: -(x[1].get("profit", 0)))):
            if purity == "OTHER":
                continue
            ws.cell(row=row, column=1, value=purity).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('profit', 0))}")
            c2.border = thin_border
            c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"AED {_fmt(v.get('discount', 0))}")
            c3.border = thin_border
            c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=f"{v.get('discount_pct', 0):.1f}%")
            c4.border = thin_border
            c4.alignment = right_align
            if i % 2 == 1:
                for col in range(1, 5):
                    ws.cell(row=row, column=col).fill = alt_fill
            row += 1
        row += 1

    # Branch Breakdown
    if branches:
        ws.cell(row=row, column=1, value="Branch-wise Performance").font = Font(bold=True, size=12)
        row += 1
        branch_headers = ["Branch", "Sales", "Profit", "Margin %", "Gold Wt", "Bills", "Staff", "Avg/Day"]
        branch_fill = PatternFill(start_color="374151", end_color="374151", fill_type="solid")
        num_days = kpi.get("num_data_days", 1) or 1
        for c, h in enumerate(branch_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=9)
            cell.fill = branch_fill
            cell.border = thin_border
        row += 1
        for i, b in enumerate(branches):
            b_sales = b.get("sales_amount", 0)
            b_profit = b.get("profit", 0)
            margin = f"{(b_profit / b_sales * 100):.1f}%" if b_sales > 0 else "0%"
            vals = [
                b.get("branch", ""),
                f"AED {_fmt(b_sales)}",
                f"AED {_fmt(b_profit)}",
                margin,
                f"{b.get('gross_wt', 0):,.1f} gm",
                str(b.get("bills", 0)),
                str(b.get("salespeople_count", 0)),
                f"AED {_fmt(b_sales / num_days)}",
            ]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=row, column=c, value=v)
                cell.border = thin_border
                if c > 1:
                    cell.alignment = right_align
                if i % 2 == 1:
                    cell.fill = alt_fill
            row += 1
        row += 1

        # All Employees per branch (ranked by profit)
        if salespeople:
            ws.cell(row=row, column=1, value="Employee Rankings by Profit").font = Font(bold=True, size=12)
            row += 1
            perf_fill = PatternFill(start_color="6B7280", end_color="6B7280", fill_type="solid")
            perf_alt = PatternFill(start_color="FFF9F0", end_color="FFF9F0", fill_type="solid")
            code_map_xl = name_to_code or {}
            def _lookup_code_xl(sp_name: str) -> str:
                if not sp_name:
                    return "-"
                key = sp_name.strip().upper()
                if key in code_map_xl:
                    return code_map_xl[key]
                first = key.split(" ")[0] if key else ""
                if first and first in code_map_xl:
                    return code_map_xl[first]
                return "-"
            for b in branches:
                branch_name = b.get("branch", "")
                branch_sp = sorted([sp for sp in salespeople if sp.get("branch") == branch_name], key=lambda x: -(x.get("total_profit", 0)))
                if not branch_sp:
                    continue
                for c, h in enumerate([branch_name, "Code", "Profit", "Sales", "Weight", "Bills"], 1):
                    cell = ws.cell(row=row, column=c, value=h)
                    cell.font = Font(bold=True, color="FFFFFF", size=9)
                    cell.fill = perf_fill
                    cell.border = thin_border
                row += 1
                for j, sp in enumerate(branch_sp):
                    sp_name = sp.get('sales_person', '')
                    ws.cell(row=row, column=1, value=f"#{j+1} {sp_name}").border = thin_border
                    c_code = ws.cell(row=row, column=2, value=_lookup_code_xl(sp_name))
                    c_code.border = thin_border; c_code.alignment = right_align
                    c2 = ws.cell(row=row, column=3, value=f"AED {_fmt(sp.get('total_profit', 0))}")
                    c2.border = thin_border; c2.alignment = right_align
                    c3 = ws.cell(row=row, column=4, value=f"AED {_fmt(sp.get('total_sales', 0))}")
                    c3.border = thin_border; c3.alignment = right_align
                    c4 = ws.cell(row=row, column=5, value=f"{sp.get('total_gross_wt', 0):,.1f}")
                    c4.border = thin_border; c4.alignment = right_align
                    c5 = ws.cell(row=row, column=6, value=str(sp.get("total_bills", 0)))
                    c5.border = thin_border; c5.alignment = right_align
                    if j % 2 == 1:
                        for col in range(1, 7):
                            ws.cell(row=row, column=col).fill = perf_alt
                    row += 1
                row += 1

    # Branch-wise Gold Purity Breakdown
    if branch_gold_purity:
        row += 1
        ws.cell(row=row, column=1, value="Branch-wise Gold Purity Breakdown").font = Font(bold=True, size=12)
        row += 1
        for branch_name in sorted(branch_gold_purity.keys()):
            purities = branch_gold_purity[branch_name]
            total_br_gold = sum(v.get("net_amount", 0) for v in purities.values() if isinstance(v, dict))
            ws.cell(row=row, column=1, value=branch_name).font = Font(bold=True, size=10, color="8B1A3A")
            row += 1
            for c, h in enumerate(["Purity", "Net Amount", "Weight (gm)", "Bills", "%"], 1):
                cell = ws.cell(row=row, column=c, value=h)
                cell.font = Font(bold=True, color="FFFFFF", size=9)
                cell.fill = gold_fill
                cell.border = thin_border
            row += 1
            for purity, v in sorted(purities.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                if purity == "OTHER" or not isinstance(v, dict):
                    continue
                pct = (v.get("net_amount", 0) / total_br_gold * 100) if total_br_gold > 0 else 0
                ws.cell(row=row, column=1, value=purity).border = thin_border
                c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('net_amount', 0))}"); c2.border = thin_border; c2.alignment = right_align
                c3 = ws.cell(row=row, column=3, value=f"{v.get('gross_wt', 0):,.3f}"); c3.border = thin_border; c3.alignment = right_align
                c4 = ws.cell(row=row, column=4, value=str(v.get("bills", 0))); c4.border = thin_border; c4.alignment = right_align
                c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%"); c5.border = thin_border; c5.alignment = right_align
                row += 1
            row += 1

    # Branch-wise Studded Article Breakdown
    if branch_studded_articles:
        row += 1
        ws.cell(row=row, column=1, value="Branch-wise Studded Breakdown").font = Font(bold=True, size=12)
        row += 1
        studded_hdr_fill = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")
        for branch_name in sorted(branch_studded_articles.keys()):
            articles = branch_studded_articles[branch_name]
            total_br_stud = sum(v.get("net_amount", 0) for v in articles.values() if isinstance(v, dict))
            ws.cell(row=row, column=1, value=branch_name).font = Font(bold=True, size=10, color="7C3AED")
            row += 1
            for c, h in enumerate(["Category", "Net Amount", "Weight (gm)", "Bills", "%"], 1):
                cell = ws.cell(row=row, column=c, value=h)
                cell.font = Font(bold=True, color="FFFFFF", size=9)
                cell.fill = studded_hdr_fill
                cell.border = thin_border
            row += 1
            for art, v in sorted(articles.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                if not isinstance(v, dict):
                    continue
                pct = (v.get("net_amount", 0) / total_br_stud * 100) if total_br_stud > 0 else 0
                ws.cell(row=row, column=1, value=art).border = thin_border
                c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('net_amount', 0))}"); c2.border = thin_border; c2.alignment = right_align
                c3 = ws.cell(row=row, column=3, value=f"{v.get('gross_wt', 0):,.3f}"); c3.border = thin_border; c3.alignment = right_align
                c4 = ws.cell(row=row, column=4, value=str(v.get("bills", 0))); c4.border = thin_border; c4.alignment = right_align
                c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%"); c5.border = thin_border; c5.alignment = right_align
                row += 1
            row += 1

    # Footer — v213.8 (19/05/2026): Asia/Dubai (UTC+04:00) instead of UTC
    # so timestamps match the directors' local clock in UAE.
    _dubai_label = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')
    ws.cell(row=row + 1, column=1, value=f"Generated on {_dubai_label} | Nishka One").font = Font(size=8, color="94A3B8")

    # Auto-width columns
    for col_cells in ws.columns:
        max_len = 0
        col_letter = col_cells[0].column_letter
        for cell in col_cells:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max_len + 3, 30)

    buf = io.BytesIO()
    # Apply Nishka branding to all sheets before save
    try:
        from helpers.excel_branding import brand_all_sheets
        brand_all_sheets(wb, title=f"Sales Report — {period_info.get('label', '')}", subtitle="Nishka Jewellery · UAE", span_cols=max(ws.max_column, 10))
    except Exception:
        pass
    wb.save(buf)
    buf.seek(0)

    filename = f"Sales_Report_{period_info.get('label', 'report').replace(' ', '_')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/my-bills/{employee_id}")
async def get_my_bills(
    employee_id: str,
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
    limit: int = Query(50, ge=1, le=200),
):
    """Return the logged-in salesperson's invoices for a given month,
    grouped to one row per bill (since each invoice can span multiple
    article rows).

    Powers the "My Bills" mini-timeline on the Incentives tab. Strictly
    scoped to the caller's own sales_person — no other-salesperson data is
    ever returned by this endpoint.
    """
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user_name = user.get("name") or ""
    # Date range for the month
    from datetime import date
    start = date(year, month, 1).isoformat()
    end = date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1).isoformat()

    pipeline = [
        {"$match": {
            "sales_person": user_name,
            "date": {"$gte": start, "$lt": end},
        }},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {
            "_id": "$invoice_no",
            "date": {"$first": "$date"},
            "branch": {"$first": "$branch"},
            "total_sales": {"$sum": "$net_amount"},
            "total_gp": {"$sum": "$_row_gp"},
            "article_count": {"$sum": 1},
            "is_return": {"$max": "$is_return"},
        }},
        {"$sort": {"date": -1, "_id": -1}},
        {"$limit": limit},
        {"$project": {
            "_id": 0,
            "invoice_no": "$_id",
            "date": 1,
            "branch": 1,
            "total_sales": {"$round": ["$total_sales", 2]},
            "total_gp": {"$round": ["$total_gp", 2]},
            "gp_pct": {
                "$cond": [
                    {"$gt": ["$total_sales", 0]},
                    {"$round": [{"$multiply": [{"$divide": ["$total_gp", "$total_sales"]}, 100]}, 1]},
                    0,
                ]
            },
            "article_count": 1,
            "is_return": 1,
        }},
    ]
    bills = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Running averages across all returned bills (for the threshold dot).
    total_sales_sum = sum(b.get("total_sales", 0) or 0 for b in bills) or 0
    total_gp_sum = sum(b.get("total_gp", 0) or 0 for b in bills) or 0
    avg_gp_pct = round((total_gp_sum / total_sales_sum) * 100, 1) if total_sales_sum > 0 else 0

    # Tag every bill as 'above' / 'below' the user's own avg threshold so the
    # UI can render green / red dots without re-computing.
    for b in bills:
        b["above_avg_gp"] = (b.get("gp_pct", 0) >= avg_gp_pct) if avg_gp_pct > 0 else True

    return {
        "employee_id": employee_id,
        "user_name": user_name,
        "year": year,
        "month": month,
        "avg_gp_pct": avg_gp_pct,
        "bill_count": len(bills),
        "total_sales": round(total_sales_sum, 2),
        "total_gp": round(total_gp_sum, 2),
        "bills": bills,
    }


@router.get("/my-incentive-summary/{employee_id}")
async def get_my_incentive_summary(
    employee_id: str,
    year: int = Query(...),
    months_back: int = Query(3, ge=1, le=12),
):
    """Roll up an employee's sales incentive across the last N months so the
    'Total Earned' card on the Incentives tab can show a real cumulative
    figure instead of zero.

    Returns per-month breakdown plus annual aggregates: total direct payout
    (the 75% the employee actually pockets), total pool contribution (kept
    for HR visibility), and total special-duty AED.
    """
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Build the (year, month) tuples we want to query, including the current.
    now = datetime.now(timezone.utc) + timedelta(hours=4)  # UAE
    today_year = now.year
    today_month = now.month
    target_months: list[tuple[int, int]] = []
    y, m = today_year, today_month
    for _ in range(months_back):
        target_months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    # Keep only months <= today and only the requested year (or one prior).
    target_months = [(yy, mm) for (yy, mm) in target_months if (yy, mm) <= (today_year, today_month)]

    # Fan-out the per-month dashboard calls in parallel so increasing
    # months_back from 3 → 6 doesn't multiply the tab's load time. Each
    # board call is a multi-aggregation pipeline so this matters a lot.
    import asyncio as _aio

    async def _safe_board(yy: int, mm: int):
        try:
            return (yy, mm, await get_dashboard_v2(
                employee_id=employee_id, period="month", year=yy, month=mm,
                from_date=None, to_date=None, branch=None, article_type=None,
            ))
        except HTTPException:
            return (yy, mm, None)

    boards = await _aio.gather(*[_safe_board(yy, mm) for (yy, mm) in target_months])
    # Also fan-out special-duty lookups.
    sd_setting = await db["incentive_settings"].find_one(
        {"is_active": True}, {"_id": 0, "special_duty_aed_per_day": 1},
    )
    sd_rate = (sd_setting or {}).get("special_duty_aed_per_day") or 0

    months_payload: list[dict] = []
    total_direct = 0.0
    total_pool = 0.0
    total_gross = 0.0
    total_special_duty = 0.0
    for (yy, mm, board) in boards:
        if not board:
            continue
        md = (board or {}).get("my_data") or {}
        inc = md.get("incentive") or {}
        direct = float(inc.get("direct_to_staff", inc.get("total_incentive", 0)) or 0)
        pool = float(inc.get("common_pool_contribution", 0) or 0)
        gross = float(inc.get("gross_incentive", direct + pool) or 0)
        sd_doc = await db["special_duty_log"].find_one(
            {"employee_id": employee_id, "year": yy, "month": mm}, {"_id": 0, "days": 1},
        )
        days = (sd_doc or {}).get("days", 0) or 0
        sd_aed = round(days * sd_rate, 2)

        months_payload.append({
            "year": yy, "month": mm,
            # Expose Sales% and GP% separately so the frontend can render
            # two distinct sparklines — historically only `achievement_pct`
            # was exposed (= gp_achievement_pct preferred).
            "sales_achievement_pct": md.get("achievement_pct") or 0,
            "gp_achievement_pct": md.get("gp_achievement_pct") or 0,
            "achievement_pct": md.get("gp_achievement_pct") or md.get("achievement_pct") or 0,
            "eligible": inc.get("eligible", True),
            "direct_to_staff": round(direct, 2),
            "common_pool_contribution": round(pool, 2),
            "gross_incentive": round(gross, 2),
            "special_duty_aed": sd_aed,
            "total_payout": round(direct + sd_aed, 2),
        })
        total_direct += direct
        total_pool += pool
        total_gross += gross
        total_special_duty += sd_aed

    return {
        "employee_id": employee_id,
        "user_name": user.get("name"),
        "months_back": months_back,
        "year": year,
        "months": months_payload,
        "total_direct": round(total_direct, 2),
        "total_common_pool": round(total_pool, 2),
        "total_gross": round(total_gross, 2),
        "total_special_duty": round(total_special_duty, 2),
        # Headline number for the 'Total Earned' card — what the employee
        # actually takes home before scheme incentives.
        "total_earned": round(total_direct + total_special_duty, 2),
    }


# ============ COMPARE TO PEERS — anonymous branch trend ============

@router.get("/branch-incentive-trend/{employee_id}")
async def get_branch_incentive_trend(
    employee_id: str,
    months_back: int = Query(3, ge=1, le=6),
):
    """Anonymous branch peer-average payouts for the same N months returned
    by `/my-incentive-summary`. Powers the "Compare to peers" toggle on
    the Incentives tab — overlays a faint line on the salesperson's
    3-month trend bars so they can see where they stand vs the branch
    median, with zero name leakage.

    Privacy guarantees:
    - Returns only an anonymous average per month
    - Suppresses the average if fewer than 3 active salespeople in the
      branch that month (n<3 → returns null for that month).
    - Excludes the caller's own data from the average so the comparison
      is a true peer benchmark.
    """
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "name": 1, "branch_id": 1, "role": 1},
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    self_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    if not branch_id:
        return {
            "employee_id": employee_id, "branch": None, "months": [],
            "reason": "no_branch",
        }

    # Build target (year, month) list — same logic as my-incentive-summary
    # so the bars line up perfectly with the salesperson's own trend.
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today_y, today_m = now.year, now.month
    months: list[tuple[int, int]] = []
    y, m = today_y, today_m
    for _ in range(months_back):
        months.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1

    # Resolve branch variants — the user's stored branch_id may be
    # "AL Karama" but the sales collection uses "KARAMA". Normalize the
    # user's branch and expand to every DB variant via the same logic
    # used by /v2/dashboard.
    user_branch_raw = (user.get("branch_id") or "").upper()
    sales_branches = await db[SALES_COL].distinct("branch")
    sales_set = {b.upper() for b in sales_branches if b}

    def _norm(s: str) -> str:
        s = s.upper().replace("AL ", "").replace("AL-", "").strip()
        out = []
        for c in s:
            if not out or c != out[-1]:
                out.append(c)
        return "".join(out)

    user_norm = _norm(user_branch_raw)
    branch_variants = set()
    for sb in sales_set:
        if sb in user_branch_raw or user_branch_raw in sb or _norm(sb) == user_norm:
            branch_variants.add(sb)
    branch_variants.update(get_all_variants(user_branch_raw))
    if not branch_variants:
        branch_variants = {user_branch_raw}
    branch_variants = list(branch_variants)

    setting = await get_incentive_setting()

    import calendar
    out_months: list[dict] = []
    for (yy, mm) in months:
        last_day = calendar.monthrange(yy, mm)[1]
        date_from = f"{yy}-{mm:02d}-01"
        date_to = f"{yy}-{mm:02d}-{last_day}"
        match = {
            "date": {"$gte": date_from, "$lte": date_to},
            "branch": {"$in": branch_variants},
        }
        # Aggregate per salesperson × article — enough data to run
        # calc_incentive for every peer.
        pipe = [
            {"$match": match},
            {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
            {"$group": {
                "_id": {"sp": "$sales_person", "art": "$article_type"},
                "gross_wt": {"$sum": "$gross_wt"},
                "sales": {"$sum": "$sales_amount"},
                "collected_making": {"$sum": "$collected_making"},
                "gp": {"$sum": "$_row_gp"},
                "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
                "invoices": {"$addToSet": "$invoice_no"},
            }},
        ]
        rows = await db[SALES_COL].aggregate(pipe).to_list(None)
        # Roll up per salesperson
        per_sp: dict[str, dict] = {}
        for r in rows:
            sp = r["_id"]["sp"]
            cat = r["_id"]["art"]
            if sp not in per_sp:
                per_sp[sp] = {
                    "gold_gjw_wt": 0.0, "gold_gp": 0.0,
                    "diamond_making": 0.0, "diamond_gp": 0.0,
                    "precious_making": 0.0, "precious_gp": 0.0,
                    "uncut_making": 0.0, "uncut_gp": 0.0,
                    "total_pieces": 0, "total_bills": set(),
                    "total_sales": 0.0, "total_gp": 0.0,
                }
            b = per_sp[sp]
            b["total_pieces"] += int(r.get("pieces", 0) or 0)
            b["total_bills"].update(r.get("invoices") or [])
            b["total_sales"] += r.get("sales", 0) or 0
            b["total_gp"] += r.get("gp", 0) or 0
            if cat == "GJW":
                b["gold_gjw_wt"] += r.get("gross_wt", 0) or 0
                b["gold_gp"] += r.get("gp", 0) or 0
            elif cat == "GCGB":
                b["gold_gjw_wt"] += r.get("gross_wt", 0) or 0
                b["gold_gp"] += r.get("gp", 0) or 0
            elif cat == "DJW":
                b["diamond_making"] += r.get("collected_making", 0) or 0
                b["diamond_gp"] += r.get("gp", 0) or 0
            elif cat == "PTJW":
                b["diamond_gp"] += r.get("gp", 0) or 0
            elif cat == "PRJW":
                b["precious_making"] += r.get("collected_making", 0) or 0
                b["precious_gp"] += r.get("gp", 0) or 0
            elif cat == "UDJW":
                b["uncut_making"] += r.get("collected_making", 0) or 0
                b["uncut_gp"] += r.get("gp", 0) or 0
        # Per-peer payouts (exclude self for true peer view)
        peer_payouts: list[float] = []
        for sp_name, b in per_sp.items():
            if sp_name and self_name and (sp_name.upper() == self_name or
                                          self_name in sp_name.upper() or
                                          sp_name.upper() in self_name):
                continue
            # Need GP target to compute achievement %. Fall back gracefully
            # if no target set — skip that peer rather than miscount.
            tdoc = await db[EMP_TARGETS_COL].find_one(
                {"year": yy, "month": mm, "employee_name": sp_name},
                {"_id": 0, "target_amount": 1, "gp_target_amount": 1},
            )
            sales_t = float((tdoc or {}).get("target_amount") or 0)
            gp_t = float((tdoc or {}).get("gp_target_amount") or 0)
            if sales_t <= 0 and gp_t <= 0:
                # No target — skip rather than feed 0% to calc_incentive
                continue
            ach_pct = (b["total_sales"] / sales_t * 100) if sales_t > 0 else (
                b["total_gp"] / gp_t * 100 if gp_t > 0 else 0
            )
            sd_input = {
                **b,
                "total_bills": len(b["total_bills"]),
            }
            sd_input.pop("total_sales", None); sd_input.pop("total_gp", None)
            inc = calc_incentive(ach_pct, sd_input, setting)
            direct = float(inc.get("direct_to_staff", inc.get("total_incentive", 0)) or 0)
            peer_payouts.append(direct)
        n = len(peer_payouts)
        avg = (sum(peer_payouts) / n) if n > 0 else 0.0
        median = 0.0
        if n > 0:
            srt = sorted(peer_payouts)
            mid = n // 2
            median = srt[mid] if n % 2 else (srt[mid - 1] + srt[mid]) / 2
        out_months.append({
            "year": yy, "month": mm,
            "peer_count": n,
            # Suppress when fewer than 3 peers — protects anonymity & gives
            # the user a clearer "not enough data" signal.
            "avg_direct_to_staff": round(avg, 2) if n >= 3 else None,
            "median_direct_to_staff": round(median, 2) if n >= 3 else None,
        })

    return {
        "employee_id": employee_id,
        "branch": branch_id,
        "months_back": months_back,
        "months": out_months,
    }


# ============ INCENTIVE AUDIT — retroactive top-up identifier ============

@router.get("/incentive-audit")
async def incentive_audit(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: str | None = Query(None),
    min_topup_aed: float = Query(0.0, ge=0),
):
    """Per-salesperson incentive recompute with the corrected pieces math.

    Surfaces how much retroactive top-up each salesperson is owed because
    of the May-2026 `pieces` → `pcs` field-name bug — the pieces incentive
    silently came out to AED 0 since the 08/05 policy launched. This
    endpoint re-runs `calc_incentive` for everyone with sales in the
    period and exposes:
      • `direct_now`            — corrected 75% direct take
      • `direct_before_fix`     — what the buggy old math returned
                                  (i.e. without pieces)
      • `topup_owed`            — direct_now - direct_before_fix
                                  (= pieces_incentive × 75%)

    Filters: optional `branch` (case-insensitive variants resolved),
    optional `min_topup_aed` to hide noise.
    """
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    date_from = f"{year}-{month:02d}-01"
    date_to = f"{year}-{month:02d}-{last_day}"

    match: dict = {"date": {"$gte": date_from, "$lte": date_to}}
    if branch:
        # Resolve branch to all DB variants
        sales_branches = await db[SALES_COL].distinct("branch")
        sales_set = {b.upper() for b in sales_branches if b}

        def _norm(s: str) -> str:
            s = s.upper().replace("AL ", "").replace("AL-", "").strip()
            out = []
            for c in s:
                if not out or c != out[-1]:
                    out.append(c)
            return "".join(out)

        user_norm = _norm(branch)
        variants = {sb for sb in sales_set
                    if sb in branch.upper() or branch.upper() in sb or _norm(sb) == user_norm}
        variants.update(get_all_variants(branch.upper()))
        if variants:
            match["branch"] = {"$in": list(variants)}

    pipe = [
        {"$match": match},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "art": "$article_type"},
            "gross_wt": {"$sum": "$gross_wt"},
            "sales": {"$sum": "$sales_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "gp": {"$sum": "$_row_gp"},
            "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
            "invoices": {"$addToSet": "$invoice_no"},
        }},
    ]
    rows = await db[SALES_COL].aggregate(pipe).to_list(None)

    # Roll up per salesperson
    per_sp: dict[str, dict] = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = r["_id"]["branch"]
        cat = r["_id"]["art"]
        if sp not in per_sp:
            per_sp[sp] = {
                "name": sp, "branch": br,
                "gold_gjw_wt": 0.0, "gold_gp": 0.0,
                "diamond_making": 0.0, "diamond_gp": 0.0,
                "precious_making": 0.0, "precious_gp": 0.0,
                "uncut_making": 0.0, "uncut_gp": 0.0,
                "total_pieces": 0, "total_bills": set(),
                "total_sales": 0.0, "total_gp": 0.0,
            }
        b = per_sp[sp]
        b["total_pieces"] += int(r.get("pieces", 0) or 0)
        b["total_bills"].update(r.get("invoices") or [])
        b["total_sales"] += r.get("sales", 0) or 0
        b["total_gp"] += r.get("gp", 0) or 0
        r_wt = r.get("gross_wt", 0) or 0
        r_gp = r.get("gp", 0) or 0
        if cat == "GJW":
            b["gold_gjw_wt"] += r_wt
            b["gold_gp"] += r_gp
        elif cat == "GCGB":
            b["gold_gjw_wt"] += r_wt
            b["gold_gp"] += r_gp
        elif cat == "DJW":
            b["diamond_making"] += r.get("collected_making", 0) or 0
            b["diamond_gp"] += r_gp
        elif cat == "PTJW":
            b["diamond_gp"] += r_gp
        elif cat == "PRJW":
            b["precious_making"] += r.get("collected_making", 0) or 0
            b["precious_gp"] += r_gp
        elif cat == "UDJW":
            b["uncut_making"] += r.get("collected_making", 0) or 0
            b["uncut_gp"] += r_gp

    setting = await get_incentive_setting()
    pool_pct = float(setting.get("common_pool_pct") or 0)
    pool_pct = max(0.0, min(100.0, pool_pct))
    direct_pct = (100.0 - pool_pct) / 100.0

    salespeople: list[dict] = []
    total_topup = 0.0
    for sp_name, b in per_sp.items():
        # Lookup target to get achievement %
        tdoc = await db[EMP_TARGETS_COL].find_one(
            {"year": year, "month": month, "employee_name": sp_name},
            {"_id": 0, "target_amount": 1, "gp_target_amount": 1},
        )
        sales_t = float((tdoc or {}).get("target_amount") or 0)
        gp_t = float((tdoc or {}).get("gp_target_amount") or 0)
        if sales_t <= 0 and gp_t <= 0:
            ach_pct = 0
        else:
            ach_pct = (b["total_sales"] / sales_t * 100) if sales_t > 0 else (
                b["total_gp"] / gp_t * 100
            )

        # Resolve employee_id for the salesperson name (best-effort, may
        # not exist for ad-hoc names captured in invoices).
        user_doc = await db.users.find_one(
            {"name": sp_name},
            {"_id": 0, "employee_id": 1},
        )
        emp_id = (user_doc or {}).get("employee_id") if user_doc else None

        sd_input = {
            k: b[k] for k in (
                "gold_gjw_wt", "diamond_making", "precious_making", "uncut_making",
                "gold_gp", "diamond_gp", "precious_gp", "uncut_gp", "total_pieces",
            )
        }
        sd_input["total_bills"] = len(b["total_bills"])
        # Corrected math — includes pieces incentive.
        inc_now = calc_incentive(ach_pct, sd_input, setting)
        # Simulate the pre-fix math (pieces always read as 0).
        sd_before = dict(sd_input, total_pieces=0)
        inc_before = calc_incentive(ach_pct, sd_before, setting)
        direct_now = float(inc_now.get("direct_to_staff") or 0)
        direct_before = float(inc_before.get("direct_to_staff") or 0)
        topup = round(direct_now - direct_before, 2)
        pieces_inc = float(inc_now.get("pieces_incentive") or 0)
        if topup < min_topup_aed:
            continue
        total_topup += topup
        salespeople.append({
            "employee_id": emp_id,
            "name": sp_name,
            "branch": b["branch"],
            "total_sales": round(b["total_sales"], 2),
            "total_gp": round(b["total_gp"], 2),
            "achievement_pct": round(ach_pct, 1),
            "total_pieces": b["total_pieces"],
            "total_bills": len(b["total_bills"]),
            "pieces_incentive": round(pieces_inc, 2),
            "direct_now": round(direct_now, 2),
            "direct_before_fix": round(direct_before, 2),
            "topup_owed": topup,
        })

    salespeople.sort(key=lambda x: x["topup_owed"], reverse=True)
    return {
        "year": year,
        "month": month,
        "branch": branch,
        "pool_pct": pool_pct,
        "direct_share_pct": round(direct_pct * 100, 2),
        "salespeople": salespeople,
        "summary": {
            "salespeople_count": len(salespeople),
            "total_topup_owed": round(total_topup, 2),
            "total_pieces_credited": sum(s["total_pieces"] for s in salespeople),
        },
    }


# ============================================================================
# /incentive-audit/notify — fan-out retroactive top-up notifications
# ============================================================================
# Companion to /incentive-audit. Re-runs the same audit to find salespeople
# owed retroactive top-up for the given (year, month), then for each affected
# employee:
#   1. Drops an in-app notification into the Notification Center
#   2. Sends an Expo push (best-effort — silently skipped if no token)
#   3. Logs to `incentive_topup_notifications` so repeated calls are idempotent
#
# Authorisation: only director / coo / md / chairman / hr / superadmin can
# trigger this. The same roles that already see the Audit page.
@router.post("/incentive-audit/notify")
async def notify_underpaid_employees(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: str | None = Query(None),
    min_topup_aed: float = Query(1.0, ge=0),
    notified_by: str = Query(..., description="Caller's employee_id"),
    dry_run: bool = Query(False, description="Preview without sending"),
):
    """Notify each salesperson with an outstanding incentive top-up.

    Idempotent — calling twice for the same (employee_id, year, month)
    only sends the notification once. Returns counts so HR can sanity-check
    the rollout before/after a real send.
    """
    # ---- 1. AuthZ ---------------------------------------------------------
    actor = await db.users.find_one(
        {"employee_id": notified_by},
        {"_id": 0, "role": 1, "name": 1},
    )
    if not actor:
        raise HTTPException(status_code=404, detail=f"Caller {notified_by} not found")
    actor_role = (actor.get("role") or "").lower()
    allowed_roles = {"director", "coo", "md", "chairman", "hr", "superadmin"}
    if actor_role not in allowed_roles:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{actor_role}' not permitted to notify underpaid employees. "
                   f"Required: {sorted(allowed_roles)}"
        )

    # ---- 2. Reuse the audit endpoint to get the list ----------------------
    audit = await incentive_audit(
        year=year, month=month, branch=branch, min_topup_aed=min_topup_aed,
    )
    candidates = audit.get("salespeople") or []

    if not candidates:
        return {
            "year": year, "month": month, "branch": branch,
            "dry_run": dry_run,
            "matched_count": 0,
            "notified_count": 0,
            "push_sent_count": 0,
            "skipped_already_notified": 0,
            "skipped_no_employee_id": 0,
            "total_topup_aed": 0.0,
            "details": [],
        }

    # ---- 3. Fan-out -------------------------------------------------------
    from helpers.notifications import create_notification
    from routes.push_service import send_push_to_employees

    NOTIF_LOG_COL = "incentive_topup_notifications"
    matched_count = len(candidates)
    notified_count = 0
    push_sent_count = 0
    skipped_already = 0
    skipped_no_id = 0
    total_topup_paid_out = 0.0
    details: list[dict] = []

    month_label = datetime(year, month, 1).strftime("%B %Y")

    for sp in candidates:
        emp_id = sp.get("employee_id")
        topup = float(sp.get("topup_owed") or 0)
        pieces = int(sp.get("total_pieces") or 0)
        name = sp.get("name") or "(unknown)"

        if not emp_id:
            skipped_no_id += 1
            details.append({
                "name": name, "employee_id": None, "topup_owed": topup,
                "status": "skipped_no_employee_id",
            })
            continue

        # Idempotency — bail if we've already notified this person for the
        # same period.
        existing = await db[NOTIF_LOG_COL].find_one(
            {"employee_id": emp_id, "year": year, "month": month},
            {"_id": 0, "sent_at": 1},
        )
        if existing:
            skipped_already += 1
            details.append({
                "name": name, "employee_id": emp_id, "topup_owed": topup,
                "status": "skipped_already_notified",
                "previously_sent_at": existing.get("sent_at"),
            })
            continue

        title = f"Incentive top-up: AED {topup:.2f} owed"
        # Friendly first name (drops surnames so notification reads naturally).
        first_name = name.split()[0].title() if name else ""
        body = (
            f"Hi {first_name}, you're owed an extra AED {topup:.2f} for "
            f"{month_label} — {pieces} piece(s) were left out of your "
            f"incentive due to a calculation bug. Payroll will top this up."
        )

        if dry_run:
            details.append({
                "name": name, "employee_id": emp_id, "topup_owed": topup,
                "status": "would_notify",
                "title": title, "body": body,
            })
            continue

        # In-app notification (always fires — even if Expo token absent).
        try:
            await create_notification(
                title=title,
                message=body,
                notification_type="incentive_topup",
                recipient_employee_id=emp_id,
                reference_type="incentive_audit",
                reference_id=f"{year}-{month:02d}",
            )
            notified_count += 1
        except Exception as e:
            logger.warning(f"In-app notification failed for {emp_id}: {e}")

        # Expo push (best-effort — many employees may not have a token).
        try:
            push_result = await send_push_to_employees(
                employee_ids=[emp_id],
                title=title,
                body=body,
                data={
                    "type": "incentive_topup",
                    "year": year,
                    "month": month,
                    "topup_owed": topup,
                },
            )
            if push_result.get("success") and push_result.get("sent", 0) > 0:
                push_sent_count += push_result["sent"]
        except Exception as e:
            logger.warning(f"Push notification failed for {emp_id}: {e}")

        # Audit log entry (one per recipient, one per period).
        await db[NOTIF_LOG_COL].insert_one({
            "employee_id": emp_id,
            "name": name,
            "year": year,
            "month": month,
            "branch": sp.get("branch"),
            "topup_owed": topup,
            "pieces": pieces,
            "achievement_pct": sp.get("achievement_pct"),
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "sent_by": notified_by,
            "sent_by_name": actor.get("name"),
            "sent_by_role": actor_role,
        })
        total_topup_paid_out += topup
        details.append({
            "name": name, "employee_id": emp_id, "topup_owed": topup,
            "status": "notified",
        })

    return {
        "year": year, "month": month, "branch": branch,
        "dry_run": dry_run,
        "matched_count": matched_count,
        "notified_count": notified_count,
        "push_sent_count": push_sent_count,
        "skipped_already_notified": skipped_already,
        "skipped_no_employee_id": skipped_no_id,
        "total_topup_aed": round(total_topup_paid_out, 2),
        "details": details,
    }


# ----------------------------------------------------------------------------
# /incentive-audit/notification-status — quick health check for the UI
@router.get("/incentive-audit/notification-status")
async def notification_status(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
):
    """Return the count of salespeople already notified for the given period
    so the UI can disable the button (or show a 'Resend' link) appropriately."""
    cnt = await db["incentive_topup_notifications"].count_documents(
        {"year": year, "month": month}
    )
    last = await db["incentive_topup_notifications"].find_one(
        {"year": year, "month": month},
        {"_id": 0, "sent_at": 1, "sent_by_name": 1},
        sort=[("sent_at", -1)],
    )
    return {
        "year": year, "month": month,
        "already_notified_count": cnt,
        "last_sent_at": (last or {}).get("sent_at"),
        "last_sent_by": (last or {}).get("sent_by_name"),
    }


# ============================================================================
# /sales-dashboard/top-salespeople — cross-branch leaderboard
# ============================================================================
# Powers the "Top Salespeople (Company-wide)" mobile page. Returns the top N
# salespeople ranked by sales / GP / pieces / bills over a date window, with
# branch tagging so leadership can see the company-wide leaderboard at a
# glance. Reuses the same SAFE_GP_EXPR + sales_invoices schema as every
# other dashboard so the numbers stay consistent.
@router.get("/top-salespeople")
async def top_salespeople_leaderboard(
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=0, le=12),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    sort_by: str = Query("gp", description="gp | sales | pieces | bills — default GP because the company optimises for profitability"),
    limit: int = Query(10, ge=1, le=200),
    branch: Optional[str] = Query(None, description="Optional single-branch filter"),
):
    """Top N salespeople across all branches over a date window.

    Date resolution mirrors the branch-performance endpoint:
      • explicit start_date + end_date wins
      • else year + (month>0) → single month
      • else year alone → full year
      • else current month
    """
    now = datetime.utcnow()
    if start_date and end_date:
        sd = start_date[:10]
        ed = end_date[:10]
    elif year and month and month > 0:
        sd = f"{year}-{month:02d}-01"
        ed = f"{year}-{month:02d}-31"
    elif year:
        sd = f"{year}-01-01"
        ed = f"{year}-12-31"
    else:
        y = now.year
        m = now.month
        sd = f"{y}-{m:02d}-01"
        ed = f"{y}-{m:02d}-31"

    try:
        from helpers.gp_expr import SAFE_GP_EXPR
    except Exception:
        SAFE_GP_EXPR = {"$ifNull": ["$profit", 0]}

    sort_field_map = {
        "sales":  "total_sales",
        "gp":     "total_gp",
        "pieces": "total_pieces",
        "bills":  "total_bills",
    }
    sort_field = sort_field_map.get(sort_by, "total_sales")

    match: dict = {"date": {"$gte": sd, "$lte": ed}}
    if branch:
        match["branch"] = branch.upper()

    pipe = [
        {"$match": match},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {
            "_id": {
                "name": {"$ifNull": ["$sales_person", "Unknown"]},
                "emp_id": {"$ifNull": ["$sales_person_id", None]},
            },
            "total_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "total_gp": {"$sum": "$_row_gp"},
            "total_pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
            "total_bills": {"$sum": 1},  # one row ≈ one line item; close enough for ranking
            "branches": {"$addToSet": "$branch"},
        }},
        {"$match": {sort_field: {"$gt": 0}}},
        {"$sort": {sort_field: -1}},
        {"$limit": limit},
    ]
    rows = await db["sales_invoices"].aggregate(pipe).to_list(None)

    # Enrich with primary branch (most-frequent), employee_id lookup.
    user_docs = await db.users.find(
        {"is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1},
    ).to_list(None)
    name_to_user = {(u.get("name") or "").upper(): u for u in user_docs}

    leaderboard = []
    for rank, row in enumerate(rows, start=1):
        sp_name = (row["_id"].get("name") or "").strip()
        emp_id_from_invoice = row["_id"].get("emp_id")
        user_match = name_to_user.get(sp_name.upper(), {})
        total_sales = round(row.get("total_sales") or 0, 2)
        total_gp = round(row.get("total_gp") or 0, 2)
        leaderboard.append({
            "rank": rank,
            "employee_id": emp_id_from_invoice or user_match.get("employee_id") or "",
            "name": sp_name or user_match.get("name") or "Unknown",
            "designation": user_match.get("designation") or "",
            "primary_branch": (row.get("branches") or [None])[0],
            "branches": [b for b in (row.get("branches") or []) if b],
            "total_sales": total_sales,
            "total_gp": total_gp,
            "gp_pct": round((total_gp / total_sales) * 100, 2) if total_sales > 0 else 0.0,
            "total_pieces": int(row.get("total_pieces") or 0),
            "total_bills": int(row.get("total_bills") or 0),
        })

    return {
        "date_from": sd,
        "date_to": ed,
        "sort_by": sort_by,
        "branch_filter": branch,
        "count": len(leaderboard),
        "results": leaderboard,
    }


# ============================================================================
# /v2/export-report-async — "Email me when ready" flow
# ============================================================================
# Kills the recurring "Download failed. Please try again." class of bugs that
# plagues us on Render's free tier (hard 30s request timeout, even with our
# lite mode). User clicks "Email me", we return HTTP 202 immediately with a
# job_id, then a background asyncio task generates the PDF/Excel using the
# same _generate_pdf / _generate_excel helpers and emails it as an
# attachment using the SMTP credentials already wired up in email_service.
@router.post("/v2/export-report-async", status_code=202)
async def export_sales_report_async(
    employee_id: str = Query(...),
    format: str = Query("pdf", description="pdf or excel"),
    lite: bool = Query(False),
    body: dict = Body(...),
):
    """Queue a sales-report generation job and email the result.

    Returns immediately (HTTP 202) with `{job_id, status, recipient_email}`.
    The actual work happens in an `asyncio.create_task` so the HTTP request
    doesn't sit blocked on the 30-second Render free-tier wall clock."""
    import uuid as _uuid
    import io as _io

    # ---- 1. AuthZ — same permission as the sync export endpoint ----------
    from helpers.permissions import verify_permission
    if not await verify_permission(employee_id, "sales_dashboard", "export"):
        raise HTTPException(status_code=403, detail="Export permission required for Sales Dashboard")

    # ---- 2. Resolve recipient email --------------------------------------
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "email": 1, "name": 1, "personal_email": 1},
    )
    if not user:
        raise HTTPException(status_code=404, detail=f"User {employee_id} not found")
    recipient = (user.get("email") or user.get("personal_email") or "").strip()
    if not recipient or "@" not in recipient:
        raise HTTPException(
            status_code=400,
            detail=(
                "Your profile has no email on file — open Profile → Edit and "
                "add one so we can send the report there."
            ),
        )

    # ---- 3. Persist the job row ------------------------------------------
    job_id = f"EXP-{_uuid.uuid4().hex[:10].upper()}"
    job_doc = {
        "job_id": job_id,
        "employee_id": employee_id,
        "employee_name": user.get("name"),
        "format": format,
        "lite": bool(lite),
        "recipient_email": recipient,
        "status": "queued",
        "queued_at": datetime.now(timezone.utc).isoformat(),
        "started_at": None,
        "completed_at": None,
        "error": None,
        "filename": None,
        "size_bytes": 0,
    }
    await db["export_jobs"].insert_one(job_doc)

    # ---- 4. Kick off the background task ---------------------------------
    async def _run_job():
        try:
            await db["export_jobs"].update_one(
                {"job_id": job_id},
                {"$set": {"status": "running", "started_at": datetime.now(timezone.utc).isoformat()}},
            )

            # Reuse the existing sync handler — it returns a StreamingResponse
            # wrapping a BytesIO. We consume the body_iterator to get raw bytes.
            from starlette.responses import StreamingResponse  # noqa: F401
            resp = await export_sales_report(
                employee_id=employee_id, format=format, lite=lite, body=body,
            )
            # Drain the iterator (it yields BytesIO directly when no async)
            buf = _io.BytesIO()
            async for chunk in resp.body_iterator:
                if isinstance(chunk, (bytes, bytearray)):
                    buf.write(chunk)
                elif isinstance(chunk, str):
                    buf.write(chunk.encode())
                else:
                    # BytesIO returned directly by some StreamingResponse forms
                    try:
                        buf.write(chunk.read())
                    except Exception:
                        pass
            file_bytes = buf.getvalue()

            # Extract filename + mime from the Content-Disposition / media type.
            cd = resp.headers.get("Content-Disposition", "")
            fname = ""
            if 'filename="' in cd:
                fname = cd.split('filename="', 1)[1].rstrip('"')
            if not fname:
                ext = "xlsx" if format == "excel" else "pdf"
                fname = f"Sales_Report.{ext}"
            mime = resp.media_type or (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if format == "excel" else "application/pdf"
            )

            # ---- 5. Email the file ---------------------------------------
            from routes.email_service import send_email_with_attachment
            label = (body.get("period_info") or {}).get("label") or ""
            subj = f"Sales report — {label or fname}".strip()
            preview_lines = []
            kpi = body.get("kpi") or {}
            for key, label_txt in [
                ("turnover_net", "Total Turnover (Net)"),
                ("gold_turnover", "Gold Turnover"),
                ("studded_turnover", "Studded Turnover"),
                ("total_pieces", "Total Pieces"),
            ]:
                v = kpi.get(key)
                if v is not None:
                    preview_lines.append(f"<li><b>{label_txt}:</b> {v}</li>")
            html = (
                f"<p>Hi {user.get('name', employee_id)},</p>"
                f"<p>Your Sales report is attached as <code>{fname}</code>"
                + (f" for the period <b>{label}</b>" if label else "") + ".</p>"
                + (f"<ul>{''.join(preview_lines)}</ul>" if preview_lines else "")
                + "<p>This was generated in the background because the file took longer than "
                "the 30-second download budget. Next time, you can also click "
                "<b>Download PDF/Excel</b> directly for an instant download.</p>"
                "<p style='color:#999;font-size:11px'>Nishka One automated export · "
                f"job <code>{job_id}</code></p>"
            )

            result = await send_email_with_attachment(
                to_emails=[recipient],
                subject=subj,
                html_body=html,
                attachment_bytes=file_bytes,
                attachment_filename=fname,
                attachment_mime=mime,
            )

            if result.get("success"):
                await db["export_jobs"].update_one(
                    {"job_id": job_id},
                    {"$set": {
                        "status": "delivered",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "filename": fname,
                        "size_bytes": len(file_bytes),
                    }},
                )
            else:
                await db["export_jobs"].update_one(
                    {"job_id": job_id},
                    {"$set": {
                        "status": "email_failed",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "error": result.get("error") or "SMTP rejected the message",
                        "filename": fname,
                        "size_bytes": len(file_bytes),
                    }},
                )
        except HTTPException as he:
            await db["export_jobs"].update_one(
                {"job_id": job_id},
                {"$set": {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error": f"HTTP {he.status_code}: {he.detail}",
                }},
            )
        except Exception as e:
            import traceback as _tb
            logger.error(f"async export job {job_id} crashed: {e}\n{_tb.format_exc()}")
            await db["export_jobs"].update_one(
                {"job_id": job_id},
                {"$set": {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error": f"{type(e).__name__}: {str(e)[:300]}",
                }},
            )

    asyncio.create_task(_run_job())

    return {
        "job_id": job_id,
        "status": "queued",
        "recipient_email": recipient,
        "format": format,
        "lite": bool(lite),
        "estimated_seconds": 90 if format == "pdf" and not lite else 30,
    }


@router.get("/v2/export-job/{job_id}")
async def get_export_job_status(job_id: str):
    """Poll job state. Useful when the UI wants a live status pill."""
    doc = await db["export_jobs"].find_one({"job_id": job_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return doc


@router.get("/v2/export-jobs")
async def list_export_jobs(
    employee_id: str = Query(..., description="Caller's employee_id — only their own jobs are returned"),
    limit: int = Query(20, ge=1, le=100),
):
    """Returns the caller's recent export jobs so the UI can show a small
    history widget ('Last 5 exports') under the Email button."""
    rows = await db["export_jobs"].find(
        {"employee_id": employee_id},
        {"_id": 0},
        sort=[("queued_at", -1)],
    ).to_list(limit)
    return {"employee_id": employee_id, "count": len(rows), "jobs": rows}



# ============================================================================
# /v2/export-report-direct — GET-based download, bypasses POST body entirely
# ============================================================================
# Built 13/05/2026 after the user repeatedly hit "Network Error" trying to
# download PDFs on production. The POST flow uploads ~17KB of dashboard
# state which can fail at the edge proxy (CORS preflight, browser-specific
# fetch quirks, residential ISP blocks, etc).
#
# This endpoint accepts ONLY query params, re-fetches dashboard data
# server-side using the SAME aggregation as /v2/dashboard, and returns the
# PDF/Excel directly with Content-Disposition. The frontend just navigates
# `window.location.href = url` — no axios, no fetch, no CORS preflight,
# nothing the browser can choke on. Same machinery the browser uses to
# download every image on every website ever.
@router.get("/v2/export-report-direct")
async def export_sales_report_direct(
    employee_id: str = Query(...),
    format: str = Query("pdf", description="pdf or excel"),
    year: int = Query(...),
    month: int = Query(0, ge=0, le=12, description="0 = full year"),
    branches: Optional[str] = Query(None, description="Comma-separated branch ids; omit for all"),
    article_type: Optional[str] = Query(None, description="Comma-separated article codes (GJW,GCGB,DJW,PRJW,UDJW,PTJW); omit for all. Must mirror the on-screen filter so the PDF and the dashboard agree."),
    lite: bool = Query(False),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD — when set, period=custom and only that range is loaded (memory-friendly on Render free tier)"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD — paired with from_date"),
    refresh: bool = Query(False, description="Set true to skip the 5-min server cache and force a fresh build"),
):
    from helpers.permissions import verify_permission
    if not await verify_permission(employee_id, "sales_dashboard", "export"):
        raise HTTPException(status_code=403, detail="Export permission required for Sales Dashboard")

    # ---- 5-minute server-side cache --------------------------------------
    # User asked for "make the 2nd download instant". We cache the assembled
    # bytes keyed on every request param; on hit, we skip the dashboard
    # aggregation AND the PDF generation entirely (the two heavy steps).
    # Cache is bypassed when ?refresh=1 so directors can force a fresh
    # build after a target/invoice upload.
    from helpers.ttl_cache import make_key, cache_get, cache_set
    cache_key = make_key(
        "export_direct_v2", employee_id, format, year, month,
        branches or "", article_type or "", lite, from_date or "", to_date or "",
    )
    if not refresh:
        cached = cache_get(cache_key)
        if cached is not None:
            content_bytes, media_type, filename = cached
            import io as _io_cached
            return StreamingResponse(
                _io_cached.BytesIO(content_bytes),
                media_type=media_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Cache": "HIT",
                },
            )

    # 1. Resolve the period — same chain the mobile uses.
    #    When the caller passes from_date+to_date we use period=custom so the
    #    underlying aggregation only loads invoices for that range. This
    #    massively cuts the RAM peak (previously we loaded the FULL month
    #    even when the user had filtered the dashboard to a single day,
    #    which is what was OOM-killing the Render free-tier instance →
    #    502 Bad Gateway on every "Download PDF" click).
    if from_date and to_date:
        period = "custom"
    else:
        period = "month" if month and month > 0 else "year"
    branch_list = [b.strip() for b in (branches or "").split(",") if b.strip()] or None

    # v211.4 (16/05/2026): pass the multi-branch filter through verbatim.
    # The original `branch_list[0] if len == 1 else None` silently dropped
    # multi-branch selections — so when a user with access to multiple
    # branches selected 2 in the UI, the PDF download endpoint forwarded
    # `branch=None` to `get_dashboard_v2`, which then defaulted to that
    # user's *full* allowed-branch set (= ALL branches for an admin) and
    # produced a "Branches: All (4 branches)" PDF even though the user
    # only asked for 2.
    # `get_dashboard_v2` already supports comma-separated multi-branch
    # input (see the `branch.split(",")` handling at line ~2421), so we
    # just forward the raw branches string here.
    dashboard_resp = await get_dashboard_v2(
        employee_id=employee_id,
        period=period,
        year=year,
        month=month if month and month > 0 else None,
        from_date=from_date,
        to_date=to_date,
        branch=",".join(branch_list) if branch_list else None,
        article_type=article_type,
    )

    # v211.4 (16/05/2026): Defence-in-depth on branch scoping. If the caller
    # asked for branches outside their allowed set, `get_dashboard_v2`
    # returns `{"access": "none", "reason": "..."}` instead of normal data.
    # Surface that as a 403 here — otherwise we'd silently build an empty
    # PDF labelled "Branches: All", which is confusing and looks broken.
    # The frontend picker already prevents this case (it only shows
    # branches the user can access), so a 403 only fires for tampered
    # clients / direct URL hits.
    if (dashboard_resp or {}).get("access") == "none":
        raise HTTPException(
            status_code=403,
            detail=dashboard_resp.get("reason") or "No access to the selected branch(es)",
        )

    # v211.6 (16/05/2026): if the caller passed an article filter, expose
    # it on period_info so the PDF cover can render an "Articles:" line
    # right under the "Branches:" line — gives directors at-a-glance
    # confirmation that the PDF respects the same filter they applied on
    # the dashboard (was previously silently ignored — P0 bug).
    article_list = [a.strip().upper() for a in (article_type or "").split(",") if a.strip()]

    # v211.7 (16/05/2026): user-reported — "IF I SELECT CUSTOM DATE OR MONTH
    # OR YEAR, I WANT DATE RANGE IN PDF AND EXCEL. IF LATEST MONTH MEANS IT
    # SHOULD SHOW DATE TILL LAST UPDATED, THE SAME THING APPLIES TO YEAR".
    # Previously `period_text` was empty for Month/Year mode because the
    # frontend only sends `from_date`/`to_date` for Custom. Now we derive
    # the correct range here on the backend so every PDF/Excel cover
    # shows the actual period covered.
    import calendar as _cal
    from datetime import date as _date
    _today = _date.today()
    _last_dd = dashboard_resp.get("last_data_date") or ""

    def _clamp_to_last_data_date(default_iso: str) -> str:
        """Return last_data_date if the default end-date overshoots reality.
        For current month/year the report should end at the most recent
        invoice we have on file, not the calendar end-of-period — otherwise
        the user is misled into thinking they had zero sales on days that
        simply haven't synced yet."""
        if not _last_dd:
            return default_iso
        try:
            d_default = _date.fromisoformat(default_iso)
            d_last = _date.fromisoformat(_last_dd[:10])
            return _last_dd[:10] if d_last < d_default else default_iso
        except Exception:
            return default_iso

    # v213.16 (19/05/2026): user-facing period labels use shared
    # DD/MM/YYYY helpers — see /app/memory/DEV_CONVENTIONS.md rule #1.
    from helpers.date_format import fmt_range as _fmt_range
    _period_label = ""
    _period_from = ""
    _period_to = ""
    if period == "custom" and from_date and to_date:
        _period_from = from_date
        _period_to = to_date
        _period_label = _fmt_range(from_date, to_date)   # "01/05/2026 → 17/05/2026"
    elif period == "month" and month and 1 <= month <= 12:
        _last_day = _cal.monthrange(year, month)[1]
        _period_from = f"{year:04d}-{month:02d}-01"
        _eom = f"{year:04d}-{month:02d}-{_last_day:02d}"
        _period_to = _clamp_to_last_data_date(_eom)
        _period_label = f"{_cal.month_name[month]} {year}"
    else:  # year
        _period_from = f"{year:04d}-01-01"
        _eoy = f"{year:04d}-12-31"
        _period_to = _clamp_to_last_data_date(_eoy)
        _period_label = f"{year}"

    # 3. Build the same body shape `export_sales_report` expects.
    body = {
        "kpi": {
            **(dashboard_resp.get("kpi") or {}),
            "article_breakdown": dashboard_resp.get("article_breakdown") or [],
        },
        "period_info": {
            **(dashboard_resp.get("period_info") or {}),
            # v210 (15/05/2026): explicitly thread the user's date range
            # into period_info so the Targets section can pass it to
            # /branch-targets/comprehensive. Without this the period_info
            # arrived empty (`get_dashboard_v2` returns it as null) and
            # the Targets table still showed full-month MTD actuals which
            # contradicted the header KPI tile for the same period.
            "period": period,
            # v211.7: always populate date_from/date_to and label so the
            # PDF/Excel cover renders "<Label> (DD/MM/YYYY to DD/MM/YYYY)"
            # in every mode (custom/month/year). Current periods clamp to
            # last_data_date — historical periods use calendar end-dates.
            "label": _period_label,
            "date_from": _period_from,
            "date_to": _period_to,
            "last_data_date": _last_dd,
            "branches_selected": [b.get("branch") for b in (dashboard_resp.get("branch_breakdown") or [])],
            "articles_selected": article_list,
        },
        "branch_breakdown": dashboard_resp.get("branch_breakdown") or [],
        "salespeople": dashboard_resp.get("salespeople") or [],
        "branch_gold_purity": dashboard_resp.get("branch_gold_purity") or {},
        "branch_studded_articles": dashboard_resp.get("branch_studded_articles") or {},
    }
    # Free the dashboard_resp reference before PDF gen — every byte counts
    # on the 512 MB Render instance.
    dashboard_resp = None
    import gc as _gc
    _gc.collect()

    # 4. Delegate to the existing sync export. It runs CPU-bound work in a
    #    thread pool (`asyncio.to_thread`) so the event loop stays unblocked.
    try:
        resp = await export_sales_report(
            employee_id=employee_id, format=format, lite=lite, body=body,
        )
        # Cache the produced bytes so the next click on the same URL within
        # 5 min is instant (no aggregation, no PDF gen). We have to drain
        # the StreamingResponse body before we can both cache and return it.
        try:
            chunks = []
            async for chunk in resp.body_iterator:
                chunks.append(
                    chunk if isinstance(chunk, (bytes, bytearray)) else chunk.encode("utf-8")
                )
            content_bytes = b"".join(chunks)
            chunks = None
            media_type = resp.media_type or (
                "application/pdf" if format == "pdf"
                else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            # Pull the filename out of Content-Disposition for the cache+next-serve.
            disp = resp.headers.get("content-disposition", "")
            import re as _re
            m = _re.search(r'filename="([^"]+)"', disp)
            filename = m.group(1) if m else f"report.{format}"
            # Only cache reasonably-sized files (<5 MB) — guards against
            # surprise giant PDFs eating the cache budget.
            if len(content_bytes) <= 5 * 1024 * 1024:
                cache_set(cache_key, (content_bytes, media_type, filename))
            import io as _io_fresh
            return StreamingResponse(
                _io_fresh.BytesIO(content_bytes),
                media_type=media_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Cache": "MISS",
                },
            )
        except Exception:
            # If anything goes wrong during cache capture, fall back to the
            # original response — never break the download path.
            return resp
    finally:
        # Drop large local refs ASAP so the next request doesn't OOM.
        body = None
        _gc.collect()



# ============================================================================
# /sales-dashboard/incentive-audit-pdf — GET-based PDF for the audit page
# ============================================================================
@router.get("/incentive-audit-pdf")
async def incentive_audit_pdf(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = Query(None),
    min_topup_aed: float = Query(0.5, ge=0),
):
    """Renders the Incentive Audit page as a downloadable PDF. Same data,
    same threshold, just paginated rows + a summary KPI strip up top."""
    from helpers.pdf_table import generate_table_pdf
    from starlette.responses import Response

    data = await incentive_audit(
        year=year, month=month, branch=branch, min_topup_aed=min_topup_aed,
    )
    summary = data.get("summary") or {}
    salespeople = data.get("salespeople") or []
    label = datetime(year, month, 1).strftime("%B %Y")

    kpis = [
        ("Underpaid Salespeople", f"{summary.get('count', 0)}"),
        ("Total Top-up Owed (AED)", f"{(summary.get('total_topup_aed') or 0):,.2f}"),
        ("Total Pieces", f"{summary.get('total_pieces', 0)}"),
        ("Pool Share %", f"{data.get('pool_pct', 25)}%"),
    ]
    columns = ["#", "Employee", "ID", "Branch", "Sales", "GP",
               "Ach %", "Pieces", "Direct (buggy)", "Direct (correct)", "Top-up"]
    rows = []
    for i, p in enumerate(salespeople, start=1):
        rows.append([
            i,
            (p.get("name") or "")[:28],
            p.get("employee_id") or "—",
            (p.get("branch") or "")[:8],
            float(p.get("total_sales") or 0),
            float(p.get("total_gp") or 0),
            f"{p.get('achievement_pct') or 0:.0f}%",
            int(p.get("total_pieces") or 0),
            float(p.get("direct_before_fix") or 0),
            float(p.get("direct_now") or 0),
            float(p.get("topup_owed") or 0),
        ])
    pdf_bytes = await asyncio.to_thread(
        generate_table_pdf,
        title="Incentive Audit — Retroactive Top-up Owed",
        columns=columns,
        rows=rows,
        period_label=f"{label}" + (f" · {branch}" if branch else ""),
        summary_kpis=kpis,
        col_widths=[8, 45, 15, 16, 22, 20, 13, 14, 22, 22, 20],
        landscape_mode=True,
        note=(
            "Sorted by top-up desc. Pass this CSV/PDF to HR for payroll. "
            "Top-up = difference between pre-fix and post-fix direct take after "
            "the pcs/pieces aggregation bug was patched on 08/05/2026."
        ),
    )
    fname = f"incentive_audit_{year}-{month:02d}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ============================================================================
# /sales-dashboard/top-salespeople-pdf — GET-based PDF for the leaderboard
# ============================================================================
@router.get("/top-salespeople-pdf")
async def top_salespeople_pdf(
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=0, le=12),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    sort_by: str = Query("gp"),
    limit: int = Query(25, ge=1, le=200),
    branch: Optional[str] = Query(None),
):
    """Renders the cross-branch Top Salespeople leaderboard as a PDF."""
    from helpers.pdf_table import generate_table_pdf
    from starlette.responses import Response

    data = await top_salespeople_leaderboard(
        year=year, month=month, start_date=start_date, end_date=end_date,
        sort_by=sort_by, limit=limit, branch=branch,
    )
    rows_in = data.get("results") or []
    total_sales = sum(r.get("total_sales") or 0 for r in rows_in)
    total_gp = sum(r.get("total_gp") or 0 for r in rows_in)
    kpis = [
        ("# Salespeople", f"{len(rows_in)}"),
        ("Total Sales (AED)", f"{total_sales:,.0f}"),
        ("Total GP (AED)", f"{total_gp:,.0f}"),
        ("Window", f"{data.get('date_from','')} → {data.get('date_to','')}"),
        ("Ranked by", sort_by.upper()),
    ]
    columns = ["Rank", "Name", "ID", "Branch", "Sales", "GP", "GP %",
               "Pieces", "Bills"]
    rows = []
    for r in rows_in:
        rows.append([
            r.get("rank"),
            (r.get("name") or "")[:30],
            r.get("employee_id") or "—",
            (r.get("primary_branch") or "")[:10],
            float(r.get("total_sales") or 0),
            float(r.get("total_gp") or 0),
            f"{r.get('gp_pct') or 0:.2f}%",
            int(r.get("total_pieces") or 0),
            int(r.get("total_bills") or 0),
        ])
    label = f"{data.get('date_from','')} → {data.get('date_to','')}"
    pdf_bytes = await asyncio.to_thread(
        generate_table_pdf,
        title=f"Top Salespeople — Company-wide ({sort_by.upper()} ranking)",
        columns=columns,
        rows=rows,
        period_label=label,
        summary_kpis=kpis,
        col_widths=[15, 55, 18, 22, 25, 22, 15, 15, 15],
        landscape_mode=True,
        note=f"Top {len(rows)} salespeople ranked by {sort_by}. "
             f"GP % = total_gp / total_sales × 100.",
    )
    fname = f"top_salespeople_{(data.get('date_from') or '').replace('-','')}_{sort_by}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
