from helpers.resp_cache import cached  # pt.571
from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

logger = logging.getLogger(__name__)

from database import db
from helpers.serialize import serialize_doc
from helpers.scoring import generate_ai_summary
from helpers.auth import hash_password, default_password_from_dob
import io
import bcrypt
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

router = APIRouter(prefix="/api", tags=["Reports"])

from helpers.email_settings import is_official_email as _is_official_email


def _official_recipients(emails) -> List[str]:
    """Keep only official company-group addresses (nishkajewellery.com /
    morickapgroup.com) for automated mail. Invalid/typo domains (e.g.
    '…@nishka.ae') silently bounce, so they are dropped on save."""
    out: List[str] = []
    for e in (emails or []):
        e = str(e).strip()
        if e and _is_official_email(e) and e not in out:
            out.append(e)
    return out




def _build_date_filter(start_date: str = None, end_date: str = None, period: str = None):
    """Build a MongoDB date filter dict from start/end dates or period preset."""
    now = datetime.utcnow()

    if period:
        if period == "weekly":
            start = now - timedelta(days=7)
        elif period == "monthly":
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif period == "quarterly":
            quarter_month = ((now.month - 1) // 3) * 3 + 1
            start = now.replace(month=quarter_month, day=1, hour=0, minute=0, second=0, microsecond=0)
        elif period == "yearly":
            start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            return None
        return {"$gte": start, "$lte": now}

    date_filter = {}
    if start_date:
        try:
            sd = datetime.fromisoformat(start_date.replace('Z', ''))
            date_filter["$gte"] = sd
        except ValueError:
            pass
    if end_date:
        try:
            ed = datetime.fromisoformat(end_date.replace('Z', ''))
            # Set to end of day
            ed = ed.replace(hour=23, minute=59, second=59)
            date_filter["$lte"] = ed
        except ValueError:
            pass

    return date_filter if date_filter else None

# ============ Admin Endpoints ============

@router.get("/admin/stats")
async def get_admin_stats():
    """Get dashboard statistics for admin portal"""
    total_users = await db.users.count_documents({})
    total_forms = await db.forms.count_documents({})
    pending_approvals = await db.forms.count_documents({"status": "pending_approval"})
    published_forms = await db.forms.count_documents({"status": "published"})
    total_responses = await db.responses.count_documents({})
    branches = await db.branches.count_documents({})
    
    return {
        "totalUsers": total_users,
        "totalForms": total_forms,
        "pendingApprovals": pending_approvals,
        "publishedForms": published_forms,
        "totalResponses": total_responses,
        "branches": branches
    }

@router.post("/admin/clear-forms")
async def clear_all_forms():
    """Clear all forms, assignments, and responses from the database"""
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586 — it had no login check
    await db.forms.delete_many({})
    await db.form_assignments.delete_many({})
    await db.responses.delete_many({})
    await db.targets.delete_many({})
    await db.store_targets.delete_many({})
    await db.employee_targets.delete_many({})
    await db.notifications.delete_many({})
    
    return {"message": "All forms and related data cleared successfully"}

@router.post("/admin/reset-database")
async def reset_database():
    """Reset entire database except users"""
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586 — it emptied every collection except users / branches / departments (no login check)
    collections_to_keep = ['users', 'branches', 'departments']
    all_collections = await db.list_collection_names()
    
    for coll in all_collections:
        if coll not in collections_to_keep:
            await db[coll].delete_many({})
    
    return {"message": "Database reset successfully. Users preserved."}



# ============ Employee Excel Import ============

BRANCH_MAP = {
    'HO': 'HO', 'Al Barsha': 'BARSHA', 'Al Karama': 'KARAMA',
    'Hamdan': 'HAMDAN', 'Meena Bazar': 'MEENA BAZAR', 'Mussafah': 'MUSAFFAH',
    'HQ': 'HO', 'Head Office': 'HO',
}

def _determine_role(designation, emp_id):
    d = (designation or '').lower()
    if emp_id == '001': return 'chairman'
    if 'managing director' in d: return 'superadmin'
    if d.startswith('coo'): return 'coo'
    if 'director' in d: return 'director'
    if d.startswith('head-') or d.startswith('head '): return 'hod'
    if 'store manager' in d or d.startswith('manager'): return 'manager'
    if 'hr' in d or 'human resource' in d: return 'hr'
    return 'employee'

def _safe(val):
    if val is None: return None
    s = str(val).strip()
    return s if s else None

def _parse_date(val):
    if val is None: return None
    if isinstance(val, datetime): return val.strftime('%Y-%m-%d')
    s = str(val).strip()
    if not s: return None
    for fmt in ['%d-%b-%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d/%m/%Y']:
        try: return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
        except Exception: continue
    return s

# Column name mapping: Excel header → DB field
COLUMN_MAP = {
    'Employee ID': 'employee_id', 'Employee Name': 'name', 'Designation': 'designation',
    'Grade': 'grade', 'DOJ': 'date_of_joining', 'Division': 'division',
    'Department': 'department', 'Section': 'section', 'Location': '_location',
    'Status': '_status', 'Country': 'country', 'PayrollGroup': 'payroll_group',
    'Nationality': 'nationality', 'Y/S': 'years_service', 'Gender': 'gender',
    'Age': 'age', 'Employment Category': 'employment_category',
    'EmploymentType': 'employment_type', 'VisaType': 'visa_type',
    'VisaCompany': 'visa_company', 'PassportNo': 'passport_number',
    'PassportExpiryDate': 'passport_expiry', 'EmiratesID': 'emirates_id',
    'IdExpiryDate': 'emirates_id_expiry', 'Bank': 'bank_name', 'Iban No': 'iban',
    'MotherTongue': 'mother_tongue', 'Bussiness Contact': 'mobile_number',
    'Bussiness Email': 'email', 'BloodGroup': 'blood_group',
    'Personal Email': 'personal_email', 'Personal Mobile': 'personal_mobile',
    'Labour ID': 'labour_id', 'Labour Card Issue Date': 'labour_card_issue',
    'Labour Card Expiry Date': 'labour_card_expiry', 'Mol No': 'mol_number',
    'Religion': 'religion',
}

DATE_FIELDS = {'date_of_joining', 'passport_expiry', 'emirates_id_expiry', 'labour_card_issue', 'labour_card_expiry'}

_STAFF_LABELS = {v: k for k, v in COLUMN_MAP.items()} | {"branch_id": "Location", "is_active": "Status"}
_STAFF_NO_COMPARE = {"updated_at", "role", "password", "created_at", "must_change_password", "work_email"}


def _same(a, b) -> bool:
    return str(a if a is not None else "").strip().lower() == str(b if b is not None else "").strip().lower()


async def _staff_upload_gate(request: Request, mode: str) -> None:
    from helpers.session_auth import require_actor_permission
    await require_actor_permission(request, "employees", "create")
    if mode == "update":
        await require_actor_permission(request, "employees", "update")


@router.get("/excel/employee-template.xlsx")
async def employee_template(request: Request):
    """pt.551 — blank staff sheet with the exact column headings the staff upload reads."""
    await _staff_upload_gate(request, "add_missing")
    wb = Workbook()
    ws = wb.active
    ws.title = "Staff"
    ws.append(list(COLUMN_MAP.keys()))
    for c in ws[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="7C3AED"), PatternFill("solid", fgColor="F3E8FF"), Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[c.column_letter].width = 18
    ws.freeze_panes = "C2"
    how = wb.create_sheet("How to fill")
    for line in ("How to fill the staff sheet", "", "1. One row per staff member. Employee ID and Employee Name are required.",
                 "2. Location = the store (HO, BARSHA, KARAMA, HAMDAN, MEENA BAZAR, MUSAFFAH …). Status = Y (working) or N (left).",
                 "3. Dates as DD/MM/YYYY (e.g. 25/12/2026). Leave a cell empty if you do not know it.",
                 "4. In Data Upload → Import Employee Profiles pick 'Add missing staff only' (staff already in the app are not touched)",
                 "   or 'Add missing staff and update existing staff', click 'Check file', look at the list, then click Save."):
        how.append([line])
    how["A1"].font = Font(bold=True, size=13, color="7C3AED")
    how.column_dimensions["A"].width = 110
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="Nishka_staff_sheet.xlsx"'})


@router.post("/excel/upload-employees")
async def upload_employees_excel(request: Request, file: UploadFile = File(...), file_password: str = "", default_password: str = "test123",
                                 mode: str = "add_missing", preview: bool = False):
    """
    Import employees from Excel file (supports password-protected files).
    Accepts the Nishka 'Employee Profile Active List' format.
    pt.551 — mode add_missing (default) = only staff not yet in the app are added, existing staff are left alone;
    mode update = also update existing staff (their login role and password are never changed by a file).
    preview=true reads the file and lists who would be added / changed, nothing is saved.
    """
    if mode not in ("add_missing", "update"):
        raise HTTPException(status_code=400, detail="mode must be add_missing or update")
    await _staff_upload_gate(request, mode)
    contents = await file.read()
    
    try:
        # Try to decrypt if password-protected
        file_bytes = io.BytesIO(contents)
        try:
            import msoffcrypto
            ms = msoffcrypto.OfficeFile(file_bytes)
            if ms.is_encrypted():
                if not file_password:
                    raise HTTPException(status_code=400, detail="File is password-protected. Provide file_password parameter.")
                ms.load_key(password=file_password)
                decrypted = io.BytesIO()
                ms.decrypt(decrypted)
                decrypted.seek(0)
                wb = load_workbook(decrypted, read_only=True)
            else:
                file_bytes.seek(0)
                wb = load_workbook(file_bytes, read_only=True)
        except ImportError:
            file_bytes.seek(0)
            wb = load_workbook(file_bytes, read_only=True)
        except HTTPException:
            raise
        except Exception as decrypt_err:
            if 'password' in str(decrypt_err).lower() or 'encrypted' in str(decrypt_err).lower():
                raise HTTPException(status_code=400, detail=f"Could not decrypt file. Check password. Error: {str(decrypt_err)}")
            file_bytes.seek(0)
            wb = load_workbook(file_bytes, read_only=True)
        
        ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        header_row = next((i for i, r in enumerate(rows[:10]) if any(v is not None and str(v).strip() == 'Employee ID' for v in r)), None)
        if header_row is None:
            raise HTTPException(status_code=400, detail="Could not find 'Employee ID' column header in the Excel file")
        col_mapping = {i: COLUMN_MAP[str(h).strip()] for i, h in enumerate(rows[header_row]) if h and str(h).strip() in COLUMN_MAP}
        
        hashed_default = hash_password(default_password)
        new_staff, updated_staff, existing_staff, errors = [], [], [], []
        unchanged, seen, file_branches = 0, set(), set()
        
        for r in rows[header_row + 1:]:
            row_data = {}
            for c_idx, db_field in col_mapping.items():
                val = r[c_idx] if c_idx < len(r) else None
                row_data[db_field] = _parse_date(val) if db_field in DATE_FIELDS else _safe(val)
            
            emp_id = row_data.get('employee_id')
            if not emp_id:
                continue
            emp_id = emp_id.zfill(3) if emp_id.isdigit() else emp_id
            row_data['employee_id'] = emp_id
            if emp_id in seen:
                errors.append(f"Employee {emp_id}: listed twice in the file — only the first row is used")
                continue
            seen.add(emp_id)
            
            # pt.451: canonical store name — 'Al Quoz' / 'QUOZ' → AL QUOZ, 'HO' / 'HQ' → HO; unknown spellings are reported, never invented as a store
            location = row_data.pop('_location', None)
            if location:
                from helpers.branch_scope import normalize_branch as _nb
                row_data['branch_id'] = _nb(BRANCH_MAP.get(str(location).strip(), location))
            status = row_data.pop('_status', None)
            if status:
                row_data['is_active'] = status == 'Y'
            if row_data.get('email'):
                row_data['work_email'] = row_data['email']
            row_data = {k: v for k, v in row_data.items() if v is not None}
            
            try:
                # v213.48 — match by employee_id → emirates_id → passport_number
                existing = await db.users.find_one({"employee_id": emp_id}, {"_id": 0})
                matched_by = "Employee ID"
                if not existing and row_data.get("emirates_id"):
                    existing = await db.users.find_one({"emirates_id": row_data["emirates_id"]}, {"_id": 0})
                    matched_by = "Emirates ID"
                if not existing and row_data.get("passport_number"):
                    existing = await db.users.find_one({"passport_number": row_data["passport_number"]}, {"_id": 0})
                    matched_by = "Passport no."
                if existing:
                    eid = existing.get("employee_id") or emp_id
                    who = {"employee_id": eid, "name": existing.get("name") or row_data.get("name"), "branch_id": existing.get("branch_id"),
                           "matched_by": matched_by, "file_id": emp_id}
                    if mode == "add_missing":
                        existing_staff.append(who)
                        continue
                    row_data["employee_id"] = eid
                    changes = {k: v for k, v in row_data.items() if k not in _STAFF_NO_COMPARE and not _same(existing.get(k), v)}
                    if not changes:
                        unchanged += 1
                        continue
                    if "email" in changes:
                        changes["work_email"] = changes["email"]
                    if "branch_id" in changes:
                        file_branches.add(changes["branch_id"])
                    updated_staff.append({**who, "changes": [{"field": _STAFF_LABELS.get(k, k), "old": existing.get(k), "new": v}
                                                             for k, v in changes.items() if k != "work_email"]})
                    if not preview:
                        await db.users.update_one({"employee_id": eid}, {"$set": {**changes, "updated_at": datetime.utcnow()}})
                    continue
                if not row_data.get("name"):
                    errors.append(f"Employee {emp_id}: Employee Name is empty — not added")
                    continue
                row_data.setdefault('is_active', True)
                row_data['role'] = _determine_role(row_data.get('designation'), emp_id)
                if row_data.get('branch_id'):
                    file_branches.add(row_data['branch_id'])
                new_staff.append({"employee_id": emp_id, "name": row_data.get("name"), "branch_id": row_data.get("branch_id"),
                                  "designation": row_data.get("designation"), "department": row_data.get("department"), "role": row_data["role"]})
                if not preview:
                    # Default password = DOB as DDMMYYYY (falls back to the provided default when the employee has no DOB on record).
                    row_data['password'] = (hash_password(default_password_from_dob(row_data['date_of_birth']))
                                            if row_data.get('date_of_birth') else hashed_default)
                    row_data['created_at'] = row_data['updated_at'] = datetime.utcnow()
                    row_data['must_change_password'] = False
                    await db.users.insert_one(row_data)
            except Exception as e:
                errors.append(f"Employee {emp_id}: {str(e)}")
        
        if not preview and (new_staff or updated_staff):
            from routes.users import _bump_users_cache
            _bump_users_cache()
        
        # pt.451 — imports never create stores; spellings that are not a store are reported
        from helpers.branch_sync import find_branch_master
        unknown_branches = [b for b in sorted(file_branches) if not await find_branch_master(b)]
        verb = ("would be added", "would be updated") if preview else ("added", "updated")
        return {
            "preview": preview,
            "mode": mode,
            "message": (f"{len(new_staff)} new staff {verb[0]}"
                        + (f", {len(updated_staff)} {verb[1]}" if mode == "update" else f", {len(existing_staff)} already in the app (not changed)")),
            "created": len(new_staff),
            "updated": len(updated_staff),
            "unchanged": unchanged,
            "skipped_existing": len(existing_staff),
            "new_staff": new_staff[:500],
            "updated_staff": updated_staff[:500],
            "existing_staff": existing_staff[:500],
            "errors": errors[:50],
            "total_processed": len(new_staff) + len(updated_staff),
            "unknown_branches": unknown_branches,
            "unknown_branches_hint": ("These store spellings in the file are not a store in Branch Management — add the store there, "
                                      "or merge the spelling into an existing store (Master Settings → Branches → Branch spellings)."
                                      if unknown_branches else ""),
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")


# ============ Excel Upload APIs ============

@router.post("/excel/upload-targets")
async def upload_targets_excel(
    request: Request,
    file: UploadFile = File(...),
    month: int = 0,  # 0 = use current month (NEW format auto-handles this)
    year: int = 2026,
    preview: bool = False,  # pt.540 — dry run on a throw-away copy: returns each store's old vs new, saves nothing
):
    """
    Upload monthly GP targets from Excel. Single accepted format (user
    request 14/05/2026 — "I don't need category in the target upload"):

      Row 1 headers: Employee ID | Employee Name | Location | GP target Amount

    Writes per-employee GP targets to `employee_sales_targets` — the
    collection every dashboard reads from. Branch normalized via
    helpers.branch_scope.normalize_branch so "Al Barsha"→"BARSHA",
    "Al Karama"→"KARAMA", "Musaffah"→"MUSAFFAH".

    Returns: rows_processed, branches affected, errors per bad row.
    """
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active

        def _norm_header(v):
            return str(v).strip().lower() if v is not None else ""

        # Scan the first 10 rows looking for a row that contains BOTH
        # "Employee ID" AND a GP-target-style header. This makes the
        # upload robust against the Nishka branding band (5 decorative
        # rows pushed in by `helpers.excel_branding.brand_workbook`) AND
        # against raw, un-branded files like the user's `april gp new.xlsx`
        # which has its headers in row 1.
        header_row_idx = None
        headers = []
        for r in range(1, min(ws.max_row + 1, 11)):
            row_vals = [_norm_header(c.value) for c in ws[r]]
            if "employee id" in row_vals and any(
                "gp" in h and "target" in h for h in row_vals
            ):
                header_row_idx = r
                headers = row_vals
                break

        if header_row_idx is None and any(_classify_nishka_sheet(n) for n in wb.sheetnames):
            # pt.541 — a "Target Branch Wise" store-target file uploaded under any file name → the store-target import
            from helpers.target_upload_log import run_upload
            from helpers.session_auth import current_actor
            return await run_upload("branch", lambda colls: _nishka_apply(wb, colls), preview=preview,
                                    actor=current_actor(request), file_name=file.filename or "")
        if header_row_idx is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Unrecognised Excel format. Required headers somewhere in "
                    "rows 1-10: 'Employee ID' | 'Employee Name' | 'Location' | "
                    "'GP target Amount'. The file can include the Nishka "
                    "branding band (5 decorative rows) — we auto-skip those."
                ),
            )
        from helpers.target_upload_log import run_upload
        from helpers.session_auth import current_actor

        async def _apply(colls: dict):
            r = await _upload_targets_new_format(ws, headers, year, header_row_idx, form_month=month, coll=colls["employee_sales_targets"])
            return r, {"pairs": [[int(year), int(m)] for m in r.get("months") or []]}
        return await run_upload("staff_gp", _apply, preview=preview, actor=current_actor(request), file_name=file.filename or "")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")


async def _upload_targets_new_format(ws, headers, year, header_row_idx=1, form_month: int = 0, coll=None):
    """Per-employee GP target — single row per employee, no category.

    `header_row_idx` is where the column headers live. Data rows start
    AFTER this — supports both un-branded files (headers in row 1) and the
    downloadable branded template (headers in row 6).

    `form_month` is the Month value selected on the Data Upload form (1-12).
    When > 0, it is used as the default month for every row that doesn't
    carry its OWN `Month` column. v207 bug fix (15/05/2026): previously this
    parameter was ignored and the helper silently fell back to
    `datetime.now().month`, so an admin who selected April (month=4) on the
    form and uploaded `targets_template_April.xlsx` ended up writing rows
    under May (the current month) — the Sales Dashboard's April view stayed
    "Not set" and the operator only saw a green "Success" toast.
    """
    coll = coll if coll is not None else db.employee_sales_targets
    idx = {h: i for i, h in enumerate(headers)}
    emp_id_col = idx.get("employee id")
    emp_name_col = idx.get("employee name")
    loc_col = idx.get("location")
    gp_col = next((i for h, i in idx.items() if "gp" in h and "target" in h), None)
    # Optional Month column — when present each row carries its own month,
    # otherwise we default to the form-selected month, then current month.
    month_col = idx.get("month")

    if emp_id_col is None or gp_col is None:
        raise HTTPException(
            status_code=400,
            detail="Format requires 'Employee ID' and 'GP target Amount' columns.",
        )

    from helpers.branch_scope import normalize_branch as _nb
    from datetime import datetime as _dt

    rows_processed = 0
    branches_seen = set()
    months_seen = set()
    errors = []
    orphans_cleaned = 0
    name_remappings: list[tuple[str, str]] = []  # (hr_name, canonical) for audit
    # v207: prefer the explicit Month chosen on the form. Only fall back to
    # `now().month` if both the form and the spreadsheet are silent on month.
    default_month = int(form_month) if form_month and 1 <= int(form_month) <= 12 else _dt.now().month

    # ------------------------------------------------------------------
    # Build the branch → set(sales_person) cache up-front so we don't run
    # `distinct(...)` per-row. With 6 branches × ~100 employees this is a
    # ~10 ms one-shot lookup instead of N round-trips.
    #
    # BUG FIX (v206 — 15/05/2026): Previously the upload wrote targets keyed
    # under the HR full name (`KRISHNA PRASAD KAJAMALE`) from `users.name`.
    # But every dashboard reads `sales_invoices.sales_person` which stores
    # the canonical SHORT name (`KRISHNA PRASAD K`). The two never matched
    # so the user's uploaded targets were stored but UNREACHABLE — directors
    # saw the legacy in-app manual entry instead of the Excel value.
    #
    # The fix: at upload time, look up `sales_invoices.sales_person` for the
    # same branch and find the canonical short name that token-matches the
    # HR full name. Then store the target keyed by canonical name + delete
    # any prior orphan rows that were keyed under the HR name (cleanup of
    # the old bad upload's leftovers).
    # ------------------------------------------------------------------
    branch_sp_cache: dict[str, list[str]] = {}

    async def _sales_persons_for_branch(branch: str) -> list[str]:
        if branch not in branch_sp_cache:
            names = await db.sales_invoices.distinct(
                "sales_person", {"branch": branch, "sales_person": {"$nin": [None, ""]}},
            )
            branch_sp_cache[branch] = [(n or "").strip().upper() for n in names if n]
        return branch_sp_cache[branch]

    def _resolve_canonical_name(hr_upper: str, sp_pool: list[str]) -> str:
        """Fold an HR/full name to the canonical `sales_invoices.sales_person`
        value used by every dashboard. Returns the HR name unchanged when no
        match is found (preserves the legacy behaviour for inactive employees
        with zero sales activity).

        Matching strategy (first hit wins):
          1. Exact match.
          2. Token prefix match — first token MUST equal, subsequent tokens
             may be a prefix (handles `KRISHNA PRASAD K` ⊑ `KRISHNA PRASAD KAJAMALE`
             AND `SAMBATH K V` ⊑ `SAMBATH KARUPPAN VELAYUDHAN`).
        When multiple candidates qualify, the LONGEST match wins (most
        specific). When still tied, return alphabetically first for stability.
        """
        if not hr_upper or not sp_pool:
            return hr_upper
        if hr_upper in sp_pool:
            return hr_upper
        hr_tokens = hr_upper.split()
        if not hr_tokens:
            return hr_upper
        best: Optional[str] = None
        best_score = -1
        for sp in sp_pool:
            sp_tokens = sp.split()
            if not sp_tokens:
                continue
            shorter, longer = (sp_tokens, hr_tokens) if len(sp_tokens) <= len(hr_tokens) else (hr_tokens, sp_tokens)
            # First token MUST be an exact match
            if shorter[0] != longer[0]:
                continue
            # Remaining tokens of the shorter list must be a prefix of the
            # corresponding token in the longer list.
            ok = True
            for i in range(1, len(shorter)):
                if not longer[i].startswith(shorter[i]):
                    ok = False
                    break
            if not ok:
                continue
            # Score = number of matching tokens (prefer more specific matches)
            score = sum(1 for i in range(len(shorter)) if shorter[i] == longer[i])
            if score > best_score or (score == best_score and best is not None and sp < best):
                best = sp
                best_score = score
        return best or hr_upper

    for row_idx, row in enumerate(
        ws.iter_rows(min_row=header_row_idx + 1, values_only=True),
        start=header_row_idx + 1,
    ):
        try:
            emp_id = str(row[emp_id_col] or "").strip()
            if not emp_id:
                continue
            emp_name = str(row[emp_name_col] or "").strip() if emp_name_col is not None else ""
            location_raw = str(row[loc_col] or "").strip() if loc_col is not None else ""
            branch = _nb(location_raw) if location_raw else ""
            gp_amount = float(row[gp_col] or 0)
            row_month = int(row[month_col]) if month_col is not None and row[month_col] else default_month

            if gp_amount <= 0:
                continue  # Template stub rows
            if not branch:
                errors.append(f"Row {row_idx}: missing/unknown location '{location_raw}'")
                continue

            months_seen.add(row_month)

            hr_upper = emp_name.upper().strip()
            sp_pool = await _sales_persons_for_branch(branch)
            canonical_name = _resolve_canonical_name(hr_upper, sp_pool)
            if canonical_name and canonical_name != hr_upper:
                name_remappings.append((hr_upper, canonical_name))

            branches_seen.add(branch)
            from pymongo import ReturnDocument as _RD
            upsert_key = {
                "employee_name": canonical_name,
                "branch": branch,
                "month": row_month,
                "year": year,
            }
            kept = await coll.find_one_and_update(
                upsert_key,
                {
                    "$set": {
                        "employee_id": emp_id,
                        "employee_name": canonical_name,
                        "employee_full_name": hr_upper,  # audit trail
                        "branch": branch,
                        "month": row_month,
                        "year": year,
                        "gp_target_amount": gp_amount,
                        "updated_at": _dt.now(_tz.utc).isoformat(),
                    }
                },
                upsert=True,
                return_document=_RD.AFTER,
            )
            rows_processed += 1

            # Collapse any DUPLICATE docs that share the same canonical key
            # but a different `_id` from the row we just kept. This handles
            # the legacy state where the in-app manual editor and the
            # upload-targets endpoint each created their own document with
            # an identical canonical key (Mongo doesn't enforce a unique
            # index on this collection, so both survived). After v206 there
            # is always EXACTLY ONE doc per (canonical_name, branch, year, month).
            dup_cleanup = await coll.delete_many({
                **upsert_key,
                "_id": {"$ne": kept["_id"]},
            })
            orphans_cleaned += dup_cleanup.deleted_count

            # Cleanup: drop any duplicates of THIS employee for the same
            # (month, year) that don't share the canonical key. Two flavours:
            #   a) Old bad upload row keyed under HR full name (e.g.
            #      "KRISHNA PRASAD KAJAMALE") in the SAME branch.
            #   b) Orphan row in a DIFFERENT branch with gp_target=0 and
            #      target_amount=0 (e.g. the legacy KARAMA stub when the
            #      employee was reassigned to MUSAFFAH). Non-zero rows in
            #      other branches are preserved — those represent valid
            #      mid-month transfers.
            cleanup = await coll.delete_many({
                "year": year,
                "month": row_month,
                "$or": [
                    # (a) same branch, name differs from canonical
                    {
                        "branch": branch,
                        "employee_name": {"$ne": canonical_name},
                        "employee_id": emp_id,
                    },
                    {
                        "branch": branch,
                        "employee_name": hr_upper,
                        # Guard against deleting the just-upserted row when
                        # canonical == hr_upper (no remap happened).
                        "$expr": {"$ne": ["$employee_name", canonical_name]},
                    },
                    # (b) different branch, empty stub
                    {
                        "branch": {"$ne": branch},
                        "employee_name": canonical_name,
                        "gp_target_amount": {"$in": [0, 0.0, None]},
                        "target_amount": {"$in": [0, 0.0, None]},
                    },
                ],
            })
            orphans_cleaned += cleanup.deleted_count
        except (TypeError, ValueError) as exc:
            errors.append(f"Row {row_idx}: {exc}")

    # Format the month list for the success toast — show "Apr 2026" not "4".
    _MONTH_NAMES = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    months_label = ", ".join(f"{_MONTH_NAMES[m]} {year}" for m in sorted(months_seen)) or f"{_MONTH_NAMES[default_month]} {year}"

    response = {
        "message": f"GP targets uploaded for {months_label}: {rows_processed} rows · branches: {', '.join(sorted(branches_seen))}",
        "format": "gp_per_employee",
        "collection": "employee_sales_targets",
        "rows_processed": rows_processed,
        "branches": sorted(branches_seen),
        "months": sorted(months_seen),
        "year": year,
        "errors": errors,
    }
    if name_remappings:
        # Surface the HR-name → canonical-name mappings so admins can audit
        # which rows were folded to a different key. Limit to first 10 so the
        # response doesn't balloon on large uploads.
        response["name_remappings"] = [
            {"from": fr, "to": to} for fr, to in name_remappings[:10]
        ]
        response["total_remappings"] = len(name_remappings)
    if orphans_cleaned:
        response["orphans_cleaned"] = orphans_cleaned
        response["message"] += f" · {orphans_cleaned} stale duplicate row(s) removed"
    return response

@router.post("/excel/upload-sales")
async def upload_sales_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload sales data from Excel. Columns: employee_id, branch_id, category, sales_amount, date"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            branch_id = str(row_data.get('branch_id', '')).strip()
            category = str(row_data.get('category', '')).strip().lower()
            sales = float(row_data.get('sales_amount', 0) or 0)
            
            if not emp_id or not sales:
                errors.append(f"Row {row_idx}: Missing employee_id or sales_amount")
                continue
            
            await db.sales_data.update_one(
                {"employee_id": emp_id, "category": category, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": branch_id,
                    "category": category,
                    "sales_amount": sales,
                    "month": month,
                    "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        
        return {"message": f"Sales uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")

@router.get("/excel/template/{template_type}")
async def download_template(template_type: str, branch_id: str = None):
    """Download Excel template for targets or sales, optionally filtered by branch"""
    wb = Workbook()
    ws = wb.active
    
    # Get employees for the selected branch (or all).
    # Exclude resigned / deactivated staff (is_active == False) from EVERY
    # template type — they must never reappear in a downloadable roster
    # (user report 03/06/2026: resigned staff still showing in targets file).
    query = {"is_active": {"$ne": False}}
    if branch_id:
        query["branch_id"] = branch_id
    employees = await db.users.find(query, {"_id": 0, "employee_id": 1, "branch_id": 1, "name": 1, "role": 1, "is_active": 1}).to_list(1000)
    # Filter out non-employee roles for templates
    emp_list = [e for e in employees if e.get("role") not in ("superadmin",)]
    
    branch_label = branch_id or "ALL"
    
    if template_type == "targets":
        # New format (v200 — user dropped category): one row per active
        # salesperson with the same headers the upload endpoint expects.
        # Branch is rendered as "Al Barsha" / "Al Karama" so it matches the
        # user's existing workflow; the upload-time normalizer maps it back
        # to canonical BARSHA/KARAMA on save.
        ws.title = "Targets"
        ws.append(["Employee ID", "Employee Name", "Location", "GP target Amount"])
        # Skip clearly non-sales / leadership roles AND head-office branches so
        # the template only contains revenue-generating staff at the actual
        # sales floor. STORE MANAGERS ARE INCLUDED (user request 03/06/2026 —
        # "I can't find managers' name of store") — they carry a GP target too.
        # Head-office managers/employees are still excluded via the branch
        # filter below ("I don't need HO employees and managers").
        non_sales_roles = {
            "superadmin", "director", "cluster_director", "zonal_director",
            "hod", "coo", "hr", "chairman", "md",
            "accountant", "accounts", "it",
        }
        non_sales_branches = {"HO", "HEAD OFFICE", "HEADOFFICE", "HEAD-OFFICE"}
        def _is_salesperson(e):
            role = (e.get("role") or "").lower()
            branch = str(e.get("branch_id") or "").strip().upper()
            if role in non_sales_roles:
                return False
            if branch in non_sales_branches:
                return False
            return True
        sp_list = [e for e in emp_list if _is_salesperson(e)]
        # Make the location render in title-case ("Al Barsha") for parity
        # with the file the user has been uploading. Idempotent — already
        # title-case strings pass through unchanged.
        def _pretty_branch(b: str) -> str:
            if not b:
                return ""
            words = [w.capitalize() for w in str(b).replace("_", " ").split() if w]
            return " ".join(words)
        if sp_list:
            for e in sp_list:
                ws.append([
                    e["employee_id"],
                    e.get("name", ""),
                    _pretty_branch(e.get("branch_id", "")),
                    0,  # GP target — left blank for the user to fill
                ])
        else:
            ws.append(["EMP001", "Sample Employee", _pretty_branch(branch_label), 0])
    elif template_type == "sales":
        ws.title = "Sales"
        ws.append(["employee_id", "employee_name", "branch_id", "category", "sales_amount"])
        if emp_list:
            for e in emp_list:
                ws.append([e["employee_id"], e.get("name",""), e.get("branch_id",""), "gold", 0])
        else:
            ws.append(["EMP001", "Sample Employee", branch_label, "gold", 0])
    elif template_type == "attendance":
        ws.title = "Attendance"
        ws.append(["employee_id", "employee_name", "branch_id", "days_present", "days_absent", "late_days"])
        if emp_list:
            for e in emp_list:
                ws.append([e["employee_id"], e.get("name",""), e.get("branch_id",""), 26, 0, 0])
        else:
            ws.append(["EMP001", "Sample Employee", branch_label, 26, 2, 1])
    elif template_type == "incentive":
        ws.title = "Incentive"
        ws.append(["employee_id", "employee_name", "branch_id", "category", "incentive_amount", "incentive_type"])
        if emp_list:
            for e in emp_list:
                ws.append([e["employee_id"], e.get("name",""), e.get("branch_id",""), "", 0, "sales"])
        else:
            ws.append(["EMP001", "Sample Employee", branch_label, "gold", 5000, "sales"])
    else:
        raise HTTPException(status_code=400, detail="Invalid template type. Use 'targets', 'sales', 'attendance', or 'incentive'")
    
    # Auto-fit column widths
    for col in ws.columns:
        max_length = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_length + 3, 30)
    
    output = io.BytesIO()
    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title=f"{template_type.title()} Template", subtitle=f"Branch: {branch_label}", span_cols=max(ws.max_column, 8))
    except Exception:
        pass
    wb.save(output)
    output.seek(0)
    
    filename = f"{template_type}_template{'_'+branch_id if branch_id else ''}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/excel/uploaded-data")
async def get_uploaded_data(data_type: str = "targets", month: int = 1, year: int = 2026):
    """Get uploaded targets or sales data"""
    if data_type == "targets":
        collection = db.sales_targets
    elif data_type == "attendance":
        collection = db.attendance_data
    elif data_type == "incentive":
        collection = db.incentive_data
    else:
        collection = db.sales_data
    data = await collection.find({"month": month, "year": year}, {"_id": 0}).to_list(1000)
    return data

@router.post("/excel/upload-attendance")
async def upload_attendance_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload attendance from Excel. Columns: employee_id, branch_id, days_present, days_absent, late_days"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            if not emp_id:
                errors.append(f"Row {row_idx}: Missing employee_id")
                continue
            await db.attendance_data.update_one(
                {"employee_id": emp_id, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": str(row_data.get('branch_id', '')).strip(),
                    "days_present": int(row_data.get('days_present', 0) or 0),
                    "days_absent": int(row_data.get('days_absent', 0) or 0),
                    "late_days": int(row_data.get('late_days', 0) or 0),
                    "month": month, "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        return {"message": f"Attendance uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")


@router.post("/excel/upload-incentive")
async def upload_incentive_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload incentive data from Excel. Columns: employee_id, branch_id, category, incentive_amount, incentive_type"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            if not emp_id:
                errors.append(f"Row {row_idx}: Missing employee_id")
                continue
            category = str(row_data.get('category', '')).strip().lower()
            incentive_type = str(row_data.get('incentive_type', 'sales')).strip().lower()
            await db.incentive_data.update_one(
                {"employee_id": emp_id, "category": category, "incentive_type": incentive_type, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": str(row_data.get('branch_id', '')).strip(),
                    "category": category,
                    "incentive_amount": float(row_data.get('incentive_amount', 0) or 0),
                    "incentive_type": incentive_type,
                    "month": month, "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        return {"message": f"Incentive uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")




@router.get("/reports/consolidated")
async def get_consolidated_report(
    form_id: str = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    period: Optional[str] = None  # weekly, monthly, quarterly, yearly
):
    """Get consolidated report - all submissions with employee, manager, director scores.
    Supports date filtering via start_date/end_date (YYYY-MM-DD) or period preset."""
    query = {}
    if form_id:
        query["form_id"] = form_id
    
    # Date filtering
    date_filter = _build_date_filter(start_date, end_date, period)
    if date_filter:
        query["submitted_at"] = date_filter
    
    responses = await db.responses.find(query).to_list(1000)
    report = []
    
    for resp in responses:
        resp_id = resp.get("response_id")
        emp_id = resp.get("employee_id")
        
        # Get employee info
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "department": 1})
        
        # Get form info
        form = await db.forms.find_one({"form_id": resp.get("form_id")}, {"_id": 0, "form_id": 1, "title": 1, "form_type": 1})
        
        # Get all reviews for this response
        reviews = await db.reviews.find({"response_id": resp_id}).to_list(10)
        
        mgr_review = next((r for r in reviews if r.get("reviewer_role") == "manager"), None)
        dir_review = next((r for r in reviews if r.get("reviewer_role") == "director"), None)
        coo_review = next((r for r in reviews if r.get("reviewer_role") == "coo"), None)
        
        report.append({
            "response_id": resp_id,
            "employee_id": emp_id,
            "employee_name": emp.get("name", "") if emp else "",
            "employee_role": emp.get("role", "") if emp else "",
            "branch_id": emp.get("branch_id", "") if emp else "",
            "department": emp.get("department", "") if emp else "",
            "form_id": resp.get("form_id"),
            "form_title": form.get("title", "") if form else "",
            "form_type": form.get("form_type", "") if form else "",
            "status": resp.get("status"),
            "self_score": resp.get("total_score", 0),
            "manager_score": mgr_review.get("reviewer_total_score", 0) if mgr_review else None,
            "manager_id": mgr_review.get("reviewer_id", "") if mgr_review else None,
            "director_score": dir_review.get("reviewer_total_score", 0) if dir_review else None,
            "director_id": dir_review.get("reviewer_id", "") if dir_review else None,
            "coo_score": coo_review.get("reviewer_total_score", 0) if coo_review else None,
            "final_score": resp.get("final_score"),
            "submitted_at": str(resp.get("submitted_at", "")),
            "approved_at": str(resp.get("approved_at", "")),
        })
    
    return report



@router.get("/reports/submission-status/{form_id}")
async def get_submission_status(form_id: str):
    """Get who submitted and who is pending for a published form"""
    # Get all assignments for this form
    assignments = await db.form_assignments.find({"form_id": form_id}).to_list(1000)
    
    # Collect all assigned employee IDs (assigned_to can be a list or string)
    all_assigned = set()
    for a in assignments:
        assigned = a.get("assigned_to", [])
        if isinstance(assigned, list):
            all_assigned.update(assigned)
        else:
            all_assigned.add(assigned)
    
    submitted = []
    pending = []
    
    for emp_id in all_assigned:
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "department": 1})
        if not emp:
            continue
        
        response = await db.responses.find_one({
            "form_id": form_id,
            "employee_id": emp_id,
            "responder_role": "employee"
        })
        
        if response:
            submitted.append({
                "employee_id": emp_id,
                "name": emp.get("name", ""),
                "role": emp.get("role", ""),
                "branch_id": emp.get("branch_id", ""),
                "department": emp.get("department", ""),
                "status": response.get("status", "submitted"),
                "total_score": response.get("total_score", 0),
                "submitted_at": str(response.get("submitted_at", "")),
            })
        else:
            pending.append({
                "employee_id": emp_id,
                "name": emp.get("name", ""),
                "role": emp.get("role", ""),
                "branch_id": emp.get("branch_id", ""),
                "department": emp.get("department", ""),
            })
    
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0, "form_id": 1, "title": 1})
    
    return {
        "form_id": form_id,
        "form_title": form.get("title", "") if form else "",
        "total_assigned": len(all_assigned),
        "total_submitted": len(submitted),
        "total_pending": len(pending),
        "submitted": submitted,
        "pending": pending,
    }



@router.get("/reports/download-submissions/{form_id}")
async def download_submissions_excel(form_id: str):
    """Download all submissions for a form as Excel - with Employee, Manager, Director scores"""
    from openpyxl import Workbook
    
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Get all assignments
    assignments = await db.form_assignments.find({"form_id": form_id}).to_list(1000)
    all_assigned = set()
    for a in assignments:
        assigned = a.get("assigned_to", [])
        if isinstance(assigned, list):
            all_assigned.update(assigned)
        else:
            all_assigned.add(assigned)
    
    questions = form.get("questions", [])
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Submissions"
    
    # Header styles
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="C04365", end_color="C04365", fill_type="solid")
    green_fill = PatternFill(start_color="4CAF50", end_color="4CAF50", fill_type="solid")
    orange_fill = PatternFill(start_color="FF9800", end_color="FF9800", fill_type="solid")
    
    # Build headers
    headers = ["#", "Employee ID", "Employee Name", "Branch", "Department", "Status"]
    for q in questions:
        headers.append(f"Q: {q.get('question_text', '')[:30]}")
    headers.extend(["Self Score", "Manager Score", "Director Score", "Final Score", "Employee Remarks", "Manager Remarks", "Director Remarks"])
    
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    
    row_num = 2
    for emp_id in sorted(all_assigned):
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0})
        if not emp:
            continue
        
        response = await db.responses.find_one({
            "form_id": form_id, "employee_id": emp_id, "responder_role": "employee"
        })
        
        reviews = []
        mgr_score = None
        dir_score = None
        mgr_comments = ""
        dir_comments = ""
        if response:
            reviews = await db.reviews.find({"response_id": response.get("response_id")}).to_list(10)
            mgr_rev = next((r for r in reviews if r.get("reviewer_role") == "manager"), None)
            dir_rev = next((r for r in reviews if r.get("reviewer_role") == "director"), None)
            mgr_score = mgr_rev.get("reviewer_total_score") if mgr_rev else None
            mgr_comments = mgr_rev.get("reviewer_comments", "") if mgr_rev else ""
            dir_score = dir_rev.get("reviewer_total_score") if dir_rev else None
            dir_comments = dir_rev.get("reviewer_comments", "") if dir_rev else ""
        
        status = response.get("status", "PENDING") if response else "PENDING"
        emp_comments = response.get("comments", "") if response else ""
        
        row_data = [
            row_num - 1,
            emp_id,
            emp.get("name", ""),
            emp.get("branch_id", ""),
            emp.get("department", ""),
            status.upper().replace("_", " "),
        ]
        
        # Add answer for each question
        answers = response.get("answers", []) if response else []
        for q in questions:
            ans = next((a for a in answers if a.get("question_id") == q.get("question_id")), None)
            row_data.append(ans.get("value", "") if ans else "")
        
        row_data.extend([
            response.get("total_score", "") if response else "",
            mgr_score if mgr_score is not None else "",
            dir_score if dir_score is not None else "",
            response.get("final_score", "") if response else "",
            emp_comments,
            mgr_comments,
            dir_comments,
        ])
        
        for col, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col, value=val)
        
        # Color the status cell
        status_cell = ws.cell(row=row_num, column=6)
        if "APPROVED" in str(status).upper():
            status_cell.fill = green_fill
            status_cell.font = Font(color="FFFFFF", bold=True)
        elif "PENDING" in str(status).upper():
            status_cell.fill = orange_fill
            status_cell.font = Font(color="FFFFFF", bold=True)
        
        row_num += 1
    
    # Auto-width columns
    for col in ws.columns:
        max_length = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_length + 2, 30)
    
    output = io.BytesIO()
    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title=f"Form Submissions — {form.get('title', 'Form')}", subtitle="Nishka Jewellery · UAE", span_cols=max(ws.max_column, 10))
    except Exception:
        pass
    wb.save(output)
    output.seek(0)
    
    safe_title = form.get("title", "form").replace(" ", "_")[:30]
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={safe_title}_submissions.xlsx"}
    )



@router.get("/reports/store-ranking")
async def get_store_ranking(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    period: Optional[str] = None
):
    """Get all stores ranked by average employee score (excludes Head Office).
    Supports date filtering via start_date/end_date (YYYY-MM-DD) or period preset."""
    branches = await db.branches.find({"branch_id": {"$ne": "HO"}}, {"_id": 0}).to_list(100)
    date_filter = _build_date_filter(start_date, end_date, period)
    # pt.618 — the head of a store is the Director set in Branch Management (the Manager when there is none); never ex-staff or a test account
    heads = {}
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = m.get("metadata") or {}
        for key in (meta.get("branch_id"), m.get("value")):
            if key:
                heads[str(key).strip().upper()] = [str(meta.get(k) or "").strip() for k in ("director_id", "manager_id")]
    staff = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}
    ranking = []
    for branch in branches:
        bid = branch.get("branch_id")
        employees = await db.users.find({"branch_id": bid, "role": {"$nin": ["superadmin"]}, **staff}, {"_id": 0, "employee_id": 1}).to_list(500)
        emp_ids = [e["employee_id"] for e in employees]
        responses = []
        if emp_ids:
            resp_query = {"employee_id": {"$in": emp_ids}, "status": {"$in": ["approved", "pending_director_review", "pending_coo_review"]}}
            if date_filter:
                resp_query["submitted_at"] = date_filter
            responses = await db.responses.find(resp_query).to_list(1000)
        scores = [r.get("total_score", 0) for r in responses if r.get("total_score")]
        avg_score = sum(scores) / len(scores) if scores else 0
        director = None
        for hid in heads.get(str(bid or "").strip().upper()) or [str(branch.get(k) or "").strip() for k in ("director_id", "manager_id")]:
            director = hid and await db.users.find_one({"employee_id": hid, **staff}, {"_id": 0, "name": 1, "employee_id": 1})
            if director:
                break
        ranking.append({
            "branch_id": bid,
            "branch_name": branch.get("name", bid),
            "director_name": director.get("name", "") if director else "",
            "director_id": director.get("employee_id", "") if director else "",
            "total_employees": len(emp_ids),
            "submissions": len(responses),
            "avg_score": round(avg_score, 1),
            "total_score": sum(scores),
        })
    ranking.sort(key=lambda x: x["avg_score"], reverse=True)
    for i, r in enumerate(ranking):
        r["rank"] = i + 1
    return ranking

@router.get("/reports/employee-positions/{branch_id}")
async def get_employee_positions(branch_id: str):
    """Get employee positions/ranking within a store"""
    employees = await db.users.find({"branch_id": branch_id, "role": {"$in": ["employee", "manager"]}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1}).to_list(500)
    positions = []
    for emp in employees:
        eid = emp["employee_id"]
        responses = await db.responses.find({"employee_id": eid}).to_list(100)
        scores = [r.get("total_score", 0) for r in responses if r.get("total_score")]
        avg = sum(scores) / len(scores) if scores else 0
        positions.append({
            "employee_id": eid,
            "name": emp.get("name", ""),
            "role": emp.get("role", ""),
            "department": emp.get("department", ""),
            "submissions": len(responses),
            "avg_score": round(avg, 1),
        })
    positions.sort(key=lambda x: x["avg_score"], reverse=True)
    for i, p in enumerate(positions):
        p["rank"] = i + 1
    return positions

@router.get("/reports/hr-completed")
async def get_hr_completed_reviews(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    period: Optional[str] = None
):
    """Get all completed/approved reviews for HR report.
    Supports date filtering via start_date/end_date (YYYY-MM-DD) or period preset."""
    query = {"status": "approved"}
    date_filter = _build_date_filter(start_date, end_date, period)
    if date_filter:
        query["approved_at"] = date_filter
    responses = await db.responses.find(query).to_list(1000)
    results = []
    for r in responses:
        emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0, "name": 1, "role": 1, "branch_id": 1, "department": 1})
        reviews = await db.reviews.find({"response_id": r.get("response_id")}).to_list(10)
        mgr_rev = next((rv for rv in reviews if rv.get("reviewer_role") == "manager"), None)
        dir_rev = next((rv for rv in reviews if rv.get("reviewer_role") == "director"), None)
        form = await db.forms.find_one({"form_id": r.get("form_id")}, {"_id": 0, "title": 1})
        results.append({
            "employee_id": r.get("employee_id"),
            "employee_name": emp.get("name", "") if emp else "",
            "branch_id": emp.get("branch_id", "") if emp else "",
            "form_title": form.get("title", "") if form else "",
            "self_score": r.get("total_score", 0),
            "manager_score": mgr_rev.get("reviewer_total_score") if mgr_rev else None,
            "director_score": dir_rev.get("reviewer_total_score") if dir_rev else None,
            "final_score": r.get("final_score"),
            "approved_at": str(r.get("approved_at", "")),
        })
    return results


@router.get("/reports/annual-summary")
async def get_annual_summary(year: int = None):
    """Get annual performance summary for all employees"""
    if year is None:
        year = datetime.now().year
    
    # Get all completed/approved responses for the year
    all_responses = await db.responses.find({
        "status": {"$in": ["approved", "completed"]}
    }).to_list(5000)
    
    # Filter by year based on created_at
    year_responses = []
    for r in all_responses:
        created = r.get("created_at")
        if created:
            try:
                if isinstance(created, str):
                    created_date = datetime.fromisoformat(created.replace('Z', '+00:00'))
                else:
                    created_date = created
                if created_date.year == year:
                    year_responses.append(r)
            except Exception:
                pass
    
    # Group by employee
    employee_data = {}
    for resp in year_responses:
        emp_id = resp.get("employee_id")
        if not emp_id:
            continue
        
        if emp_id not in employee_data:
            emp = await db.users.find_one(
                {"employee_id": emp_id}, 
                {"_id": 0, "name": 1, "role": 1, "department": 1, "branch_id": 1}
            )
            branch = await db.branches.find_one(
                {"branch_id": emp.get("branch_id") if emp else None},
                {"_id": 0, "name": 1}
            )
            employee_data[emp_id] = {
                "employee_id": emp_id,
                "name": emp.get("name", "Unknown") if emp else "Unknown",
                "role": emp.get("role", "") if emp else "",
                "department": emp.get("department", "") if emp else "",
                "branch_name": branch.get("name", "") if branch else "",
                "total_reviews": 0,
                "total_score": 0,
                "reviews": []
            }
        
        form = await db.forms.find_one(
            {"form_id": resp.get("form_id")}, 
            {"_id": 0, "title": 1, "form_type": 1}
        )
        
        score = resp.get("final_score") or resp.get("total_score") or 0
        
        employee_data[emp_id]["total_reviews"] += 1
        employee_data[emp_id]["total_score"] += score
        employee_data[emp_id]["reviews"].append({
            "form_title": form.get("title", "") if form else "",
            "form_type": form.get("form_type", "") if form else "",
            "score": score,
            "completed_date": str(resp.get("approved_at") or resp.get("created_at") or "")[:10]
        })
    
    # Calculate averages
    summaries = []
    for emp_id, data in employee_data.items():
        data["avg_score"] = data["total_score"] / data["total_reviews"] if data["total_reviews"] > 0 else 0
        del data["total_score"]
        summaries.append(data)
    
    # Sort by avg_score descending
    summaries.sort(key=lambda x: x["avg_score"], reverse=True)
    
    return summaries




# ==============================================================================
# NISHKA BRANCH-WISE TARGET UPLOAD (multi-sheet annual plan)
# ==============================================================================
# Matches the "Target Branch Wise - YYYY.xlsx" format with 4 sheets:
#   1) Gold Target       — yearly & monthly sales targets for Gold categories
#   2) Gold gp Target    — gross profit targets for Gold
#   3) Diamond           — yearly & monthly sales targets for Diamond/Platinum/etc.
#   4) Diamond Gp Target — gross profit targets for Diamond/Platinum/etc.
#
# Structure per sheet:
#   Row 1:   Sheet title (merged)            e.g. "BRANCH WISE GOLD TARGET (AED) - 2026"
#   Row 3:   Target year line                e.g. "TARGET YEAR - 2026"
#   Row 4:   "Particulars | Karama | Barsha | Musaffah | Hamdan | Total"
#   Rows 5-8: Category yearly target rows    (Gold 22K, 18K, Coins 22k, Bullion & 24)
#   Row 9:   Total row
#   Rows 11+: Per-branch monthly breakdown blocks. The "Weightage" row after each
#            branch header carries the 12 monthly weights; the "Avg /Month" rows
#            under each category carry the monthly sales amount per category.
# ==============================================================================

import re as _re

_NISHKA_SHEET_MAP = {
    "gold target":          {"product": "gold",    "metric": "sales"},
    "gold sales target":    {"product": "gold",    "metric": "sales"},
    "gold gp target":       {"product": "gold",    "metric": "gp"},
    "diamond":              {"product": "diamond", "metric": "sales"},
    "diamond sales target": {"product": "diamond", "metric": "sales"},
    "diamond gp target":    {"product": "diamond", "metric": "gp"},
}


def _classify_nishka_sheet(sheet_name: str):
    """Fuzzily map a workbook tab name to {product, metric}, or None to skip.

    Accepts any tab that names exactly ONE product (gold XOR diamond) so naming
    variants all Just Work: 'Gold Target', 'Gold Sales Target', 'Diamond',
    'Diamond Sales target', 'Gold gp Target', 'Diamond GP', etc.
      - metric = 'gp' when the name mentions gp / g/p / gross profit, else 'sales'.
      - Skips summary tabs like 'Total Target' (no single product).
      - Skips any 'Metal' GP sub-component ('Gold Metal Gp') ON PURPOSE — loading
        it would double the gold GP target vs the standard Trading GP sheet.
    """
    n = _norm(sheet_name)
    if not n:
        return None
    if "metal" in n:
        return None
    has_gold = "gold" in n
    has_diamond = "diamond" in n
    if has_gold == has_diamond:  # need exactly one product (both/neither → skip)
        return None
    product = "gold" if has_gold else "diamond"
    metric = "gp" if ("gp" in n or "g/p" in n or "gross profit" in n) else "sales"
    return {"product": product, "metric": metric}

_MONTH_HEADERS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _norm(v) -> str:
    if v is None:
        return ""
    return _re.sub(r"\s+", " ", str(v)).strip().lower()


def _target_branch_key(raw) -> str:
    """pt.486 — header column / monthly-block label → storage key: the canonical store name (lower-case) when the text is
    a known store spelling, else the cleaned text. 'ALQUOZ', 'Al Quoz' and 'AL QUOZ :' all become 'al quoz'."""
    n = _norm(raw).rstrip(":").strip()
    if not n or n == "total":
        return n
    from routes.sales_dashboard.core import normalize_branch as _canon
    return _canon(n).lower()


def _is_known_store(key: str) -> bool:
    from routes.sales_dashboard.core import active_canonical_branches
    return bool(key) and key.upper() in active_canonical_branches()


def _is_block_label(label, branch_cols: dict) -> bool:
    """A Particulars cell that starts a store's monthly block (header column OR any known store, e.g. an AL QUOZ block
    under a yearly table whose column is headed 'NEW')."""
    key = _target_branch_key(label)
    return bool(key) and key != "total" and (key in branch_cols or _is_known_store(key))


def _to_float(v) -> float:
    if v is None or v == "":
        return 0.0
    try:
        if isinstance(v, (int, float)):
            return float(v)
        return float(str(v).replace(",", "").strip())
    except Exception:
        return 0.0


def _parse_nishka_target_sheet(ws, product: str, metric: str) -> dict:
    """Parse a single Nishka target sheet and return structured data.

    Returns:
        {
            "year": 2026,
            "branches": ["karama", "barsha", "musaffah", "hamdan", "total"],
            "category_totals": [  # yearly totals (rows 5-9)
                {"category": "gold_22k_ornaments", "label": "Gold 22K Ornaments",
                 "per_branch": {"karama": 81328117.44, ...}, "total": 323479005.0}, ...
            ],
            "monthly_targets": {
                "karama": {
                    "weightage": [0.10, 0.08, 0.06, ...],  # 12 floats
                    "categories": {
                        "gold_22k_ornaments": [7973344.85, 6378675.88, ...]  # 12 months
                    }
                }, ...
            }
        }
    """
    result = {"year": None, "branches": [], "category_totals": [], "monthly_targets": {}}

    # Grid dims
    max_row = ws.max_row
    max_col = ws.max_column

    # Find year
    for r in range(1, min(6, max_row + 1)):
        for c in range(1, max_col + 1):
            v = _norm(ws.cell(r, c).value)
            m = _re.search(r"target\s*year\s*-?\s*(\d{4})", v)
            if m:
                result["year"] = int(m.group(1))
                break
        if result["year"]:
            break

    # Find header row ("Particulars | Karama | Barsha | ...")
    header_row = None
    branch_cols: dict[str, int] = {}
    for r in range(1, min(20, max_row + 1)):
        for c in range(1, max_col + 1):
            if _norm(ws.cell(r, c).value) == "particulars":
                header_row = r
                # Read branches in following columns
                for cc in range(c + 1, max_col + 1):
                    name = _target_branch_key(ws.cell(r, cc).value)
                    if not name or name in branch_cols:
                        continue
                    branch_cols[name] = cc
                break
        if header_row:
            break
    if not header_row:
        return result
    result["branches"] = list(branch_cols.keys())
    # pt.486 — comparison / ratio columns ('NEW', 'OLD BARSHA 26', 'PROFIT %') are not stores: never saved as branches
    result["ignored_columns"] = [b for b in branch_cols if b != "total" and not _is_known_store(b)]

    # Yearly category totals (rows header+1 to header+5 usually)
    # Scan down until we hit an empty Particulars cell twice (block end)
    particulars_col = None
    for c in range(1, max_col + 1):
        if _norm(ws.cell(header_row, c).value) == "particulars":
            particulars_col = c
            break
    assert particulars_col

    for r in range(header_row + 1, header_row + 7):
        label = ws.cell(r, particulars_col).value
        if label is None:
            continue
        label_s = str(label).strip()
        label_l = _norm(label)
        # Stop if we hit a monthly block marker
        if _is_block_label(label_s, branch_cols):
            break
        category_key = _re.sub(r"[^a-z0-9]+", "_", label_l).strip("_")
        per_branch: dict[str, float] = {}
        for b, col in branch_cols.items():
            per_branch[b] = _to_float(ws.cell(r, col).value)
        result["category_totals"].append({
            "category": category_key[:80],
            "label": label_s,
            "per_branch": per_branch,
        })

    # Monthly breakdown blocks — each branch block starts with a row whose
    # Particulars cell contains just the branch name (optionally with a ":" suffix).
    # KARAMA may be "KARAMA :", later ones are typically just "BARSHA" / "MUSAFFAH".
    branch_blocks: dict[str, int] = {}  # branch_name_lower → start_row
    for r in range(header_row + 6, max_row + 1):
        v = _norm(ws.cell(r, particulars_col).value)
        if not v:
            continue
        bn = _target_branch_key(v)
        if bn and bn != "total" and (bn in branch_cols or _is_known_store(bn)):
            # Avoid counting the yearly header again by requiring r > header_row + 6
            branch_blocks[bn] = r

    # For each branch, locate the "Month" row (with Jan..Dec) and "Weightage" row
    for bn, start_row in branch_blocks.items():
        block = {"weightage": [0.0] * 12, "categories": {}}
        # Find "month" row within 5 rows after start
        month_cols: list[int] = []
        month_row = None
        for r in range(start_row, min(start_row + 8, max_row + 1)):
            # collect up to 12 month-like cells in this row
            cols = []
            for c in range(particulars_col + 1, max_col + 1):
                nv = _norm(ws.cell(r, c).value)
                if nv[:3] in _MONTH_HEADERS:
                    cols.append(c)
            if len(cols) >= 12:
                month_row = r
                month_cols = cols[:12]
                break
        if not month_row:
            result["monthly_targets"][bn] = block
            continue

        # Weightage is in the row immediately below month_row (common) or 1 row below that
        for r in range(month_row + 1, min(month_row + 4, max_row + 1)):
            if _norm(ws.cell(r, particulars_col).value).startswith("weightage"):
                for i, c in enumerate(month_cols):
                    block["weightage"][i] = _to_float(ws.cell(r, c).value)
                break

        # Scan downward for category rows with granularity sub-rows:
        # Avg /Month, Avg / day, Avg /Weekly, Avg/weekdays, Avg/weekend
        current_category: Optional[str] = None
        for r in range(month_row + 1, min(start_row + 45, max_row + 1)):
            label = ws.cell(r, particulars_col).value
            if label is None:
                continue
            label_s = str(label).strip()
            label_l = _norm(label)
            # next branch block start?
            if r > start_row + 1 and _is_block_label(label_s, branch_cols):
                break
            # Skip rollup rows like "Total Gold Target / Per Month", "Average per day - Gold",
            # "Weekly Target", "Weekdays Target", "Weekend Target" — handled separately below.
            if "total " in label_l or label_l.startswith(("average per day", "weekly target", "weekdays target", "weekend target")):
                current_category = None
                continue
            if current_category and (label_l.startswith("avg") or label_l.startswith("weightage")):
                if label_l.startswith("avg /month") or label_l == "avg/month":
                    block["categories"].setdefault(current_category, {})["monthly"] = [_to_float(ws.cell(r, c).value) for c in month_cols]
                elif label_l.startswith("avg / day") or label_l.startswith("avg/day"):
                    block["categories"].setdefault(current_category, {})["daily_avg"] = [_to_float(ws.cell(r, c).value) for c in month_cols]
                elif label_l.startswith("avg /weekly") or label_l == "avg/weekly":
                    block["categories"].setdefault(current_category, {})["weekly_avg"] = [_to_float(ws.cell(r, c).value) for c in month_cols]
                elif label_l.startswith("avg/weekdays") or label_l.startswith("avg /weekdays"):
                    block["categories"].setdefault(current_category, {})["weekday_avg"] = [_to_float(ws.cell(r, c).value) for c in month_cols]
                elif label_l.startswith("avg/weekend") or label_l.startswith("avg /weekend"):
                    block["categories"].setdefault(current_category, {})["weekend_avg"] = [_to_float(ws.cell(r, c).value) for c in month_cols]
                continue
            # Otherwise this is a category header (e.g. "Gold 22K Ornaments", "Coins 18K", "24 KT")
            if label_l and not label_l.startswith(("avg", "weightage", "month", "total")):
                current_category = _re.sub(r"[^a-z0-9]+", "_", label_l).strip("_")[:80]
                block["categories"].setdefault(current_category, {})

        # Capture the branch-level rollups per month
        rollup_labels = {
            "total gold target / per month": "rollup_monthly",
            "total diamond target / per month": "rollup_monthly",
            "total target / per month": "rollup_monthly",
            "average per day - gold": "rollup_daily",
            "average per day - diamond": "rollup_daily",
            "average per day": "rollup_daily",
            "weekly target": "rollup_weekly",
            "weekdays target": "rollup_weekday",
            "weekend target": "rollup_weekend",
        }
        block["rollup"] = {}
        for r in range(month_row + 1, min(start_row + 50, max_row + 1)):
            label = ws.cell(r, particulars_col).value
            if label is None:
                continue
            ll = _norm(label)
            if r > start_row + 1 and _is_block_label(str(label), branch_cols):
                break
            for key, field in rollup_labels.items():
                if ll.startswith(key):
                    block["rollup"][field] = [_to_float(ws.cell(r, c).value) for c in month_cols]
                    break
        result["monthly_targets"][bn] = block

    return result


@router.post("/excel/upload-nishka-targets")
async def upload_nishka_targets_excel(request: Request, file: UploadFile = File(...), preview: bool = False):
    """Parse the Nishka "Target Branch Wise - YYYY.xlsx" file (4 sheets) and save
    branch-wise annual + monthly sales/GP targets to the database.

    Persists to:
      - `branch_annual_targets`: one doc per (year, branch, category, metric)
      - `branch_monthly_targets`: one doc per (year, month, branch, category, metric)
    Both support `metric` = "sales" | "gp" and `product` = "gold" | "diamond".
    pt.540 — `preview=true` runs on a throw-away copy (nothing saved) and returns each store's old vs new
    yearly / YTD / MTD; a real upload is written to the Target Change Log.
    """
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not open Excel file: {e}")
    from helpers.target_upload_log import run_upload
    from helpers.session_auth import current_actor
    return await run_upload("branch", lambda colls: _nishka_apply(wb, colls), preview=preview,
                            actor=current_actor(request), file_name=file.filename or "")


async def _nishka_apply(wb, colls: dict):
    from pymongo import UpdateOne

    summary = {
        "year": None,
        "sheets_processed": [],
        "sheets_skipped": [],
        "annual_upserts": 0,
        "monthly_upserts": 0,
        "errors": [],
    }
    annual_ops: list = []
    monthly_ops: list = []
    now_iso = datetime.utcnow().isoformat()
    scope_years, scope_products = set(), set()

    for sheet_name in wb.sheetnames:
        cls = _classify_nishka_sheet(sheet_name)
        if not cls:
            summary["sheets_skipped"].append(sheet_name)
            continue
        product = cls["product"]
        metric = cls["metric"]
        try:
            data = _parse_nishka_target_sheet(wb[sheet_name], product, metric)
        except Exception as e:
            summary["errors"].append(f"{sheet_name}: {e}")
            continue
        if not summary["year"] and data["year"]:
            summary["year"] = data["year"]
        year = data["year"] or summary["year"] or datetime.utcnow().year
        scope_years.add(int(year))
        scope_products.add(product)
        ignored = set(data.get("ignored_columns") or [])
        # pt.541 — a store whose yearly column is blank / 0 is simply NOT in this file: keep its current targets
        col_total: dict = {}
        for cat in data["category_totals"]:
            for branch, amount in cat["per_branch"].items():
                col_total[branch] = col_total.get(branch, 0.0) + abs(float(amount or 0))
        not_in_file = {b for b in data["branches"] if b != "total" and b not in ignored and col_total.get(b, 0) < 0.5
                       and not (data["monthly_targets"].get(b) or {}).get("categories")}

        # Yearly category totals
        for cat in data["category_totals"]:
            for branch, amount in cat["per_branch"].items():
                if branch == "total" or branch in ignored or branch in not_in_file:
                    continue
                annual_ops.append(UpdateOne(
                    {"year": year, "branch": branch.lower(), "product": product,
                     "metric": metric, "category": cat["category"]},
                    {"$set": {
                        "year": year, "branch": branch.lower(), "product": product,
                        "metric": metric, "category": cat["category"],
                        "label": cat["label"], "amount": float(amount or 0),
                        "source_sheet": sheet_name, "updated_at": now_iso,
                    }},
                    upsert=True,
                ))

        # Monthly targets — now carries all granularities + per-branch rollups
        for branch, block in data["monthly_targets"].items():
            if branch == "total":
                continue
            weights = block.get("weightage") or []
            rollup = block.get("rollup") or {}
            for cat_key, grain in (block.get("categories") or {}).items():
                if not isinstance(grain, dict):
                    # legacy fallback (old parser returned a flat list of monthly)
                    grain = {"monthly": grain}
                monthly = grain.get("monthly") or [0.0] * 12
                for month_idx in range(12):
                    amount = monthly[month_idx] if month_idx < len(monthly) else 0.0
                    weight = weights[month_idx] if month_idx < len(weights) else 0.0
                    def _gi(key):
                        v = grain.get(key) or []
                        return float(v[month_idx] or 0) if month_idx < len(v) else 0.0
                    monthly_ops.append(UpdateOne(
                        {"year": year, "month": month_idx + 1, "branch": branch.lower(),
                         "product": product, "metric": metric, "category": cat_key},
                        {"$set": {
                            "year": year, "month": month_idx + 1,
                            "branch": branch.lower(), "product": product,
                            "metric": metric, "category": cat_key,
                            "amount": float(amount or 0),
                            "daily_avg": _gi("daily_avg"),
                            "weekly_avg": _gi("weekly_avg"),
                            "weekday_avg": _gi("weekday_avg"),
                            "weekend_avg": _gi("weekend_avg"),
                            "weightage": float(weight or 0),
                            "source_sheet": sheet_name, "updated_at": now_iso,
                        }},
                        upsert=True,
                    ))

            # Per-branch rollup row (category='__rollup__')
            if rollup:
                for month_idx in range(12):
                    def _ri(key):
                        v = rollup.get(key) or []
                        return float(v[month_idx] or 0) if month_idx < len(v) else 0.0
                    monthly_ops.append(UpdateOne(
                        {"year": year, "month": month_idx + 1, "branch": branch.lower(),
                         "product": product, "metric": metric, "category": "__rollup__"},
                        {"$set": {
                            "year": year, "month": month_idx + 1,
                            "branch": branch.lower(), "product": product,
                            "metric": metric, "category": "__rollup__",
                            "amount": _ri("rollup_monthly"),
                            "daily_avg": _ri("rollup_daily"),
                            "weekly_avg": _ri("rollup_weekly"),
                            "weekday_avg": _ri("rollup_weekday"),
                            "weekend_avg": _ri("rollup_weekend"),
                            "weightage": float((weights[month_idx] if month_idx < len(weights) else 0) or 0),
                            "source_sheet": sheet_name, "updated_at": now_iso,
                            "is_rollup": True,
                        }},
                        upsert=True,
                    ))

        monthly_branches = sorted(b for b, blk in data["monthly_targets"].items() if b != "total" and (blk.get("categories") or {}))
        header_stores = [b for b in data["branches"] if b != "total" and b not in ignored and b not in not_in_file]
        no_monthly = sorted(b for b in header_stores if b not in monthly_branches)
        summary.setdefault("stores_not_in_file", [])
        summary["stores_not_in_file"] = sorted(set(summary["stores_not_in_file"]) | {b.upper() for b in not_in_file})
        summary.setdefault("stores_updated", [])
        summary["stores_updated"] = sorted(set(summary["stores_updated"]) | {b.upper() for b in monthly_branches})
        summary["sheets_processed"].append({
            "sheet": sheet_name, "product": product, "metric": metric,
            "categories": len(data["category_totals"]),
            "branches": len(data["monthly_targets"]),
            "monthly_branches": [b.upper() for b in monthly_branches],
            "no_monthly_block": [b.upper() for b in no_monthly],
            "not_in_file": [b.upper() for b in sorted(not_in_file)],
            "ignored_columns": [b.upper() for b in sorted(ignored)],
        })
        # pt.486 — say exactly which store got no monthly figures from a sheet (the AL QUOZ case: yearly column present,
        # monthly block missing or spelt differently) instead of silently leaving the month at 0
        for b in no_monthly:
            summary.setdefault("warnings", []).append(
                f"{sheet_name}: {b.upper()} has a yearly total but no monthly block — its monthly {metric.upper()} targets were NOT changed by this file. Add a '{b.upper()}' block to update them.")
        if ignored:  # pt.542 — helper / comparison columns are expected: an info note, not a warning
            summary["helper_columns_ignored"] = sorted(set(summary.get("helper_columns_ignored") or []) | {b.upper() for b in ignored})

    # Execute in two bulk writes — orders of magnitude faster than sequential await
    try:
        if annual_ops:
            res = await colls["branch_annual_targets"].bulk_write(annual_ops, ordered=False)
            summary["annual_upserts"] = (res.upserted_count or 0) + (res.matched_count or 0)
        if monthly_ops:
            res = await colls["branch_monthly_targets"].bulk_write(monthly_ops, ordered=False)
            summary["monthly_upserts"] = (res.upserted_count or 0) + (res.matched_count or 0)
    except Exception as e:
        summary["errors"].append(f"bulk_write: {e}")

    if summary["sheets_skipped"]:
        summary["warning"] = (
            f"{len(summary['sheets_skipped'])} sheet(s) were skipped (not recognised as "
            f"target sheets): {', '.join(summary['sheets_skipped'])}"
        )

    return summary, {"years": sorted(scope_years), "products": sorted(scope_products)}


SILVER_BRANCH = "silver - musaffah"  # pt.389 — the silver counter is measured as its own store
SILVER_CATEGORY = "silver_jewellery"


@router.get("/branch-targets/silver")
async def get_silver_target(year: int, month: int, branch: str = SILVER_BRANCH):
    """pt.389 — the Silver counter's own monthly Sales / GP target (manual, Sales Dashboard portal)."""
    out = {"year": year, "month": month, "branch": branch.lower(), "sales": 0.0, "gp": 0.0, "updated_at": None, "updated_by": None}
    async for r in db.branch_monthly_targets.find({"year": year, "month": month, "branch": branch.lower(), "product": "silver", "category": {"$ne": "__rollup__"}}, {"_id": 0}):
        out[r["metric"]] = round(out.get(r["metric"], 0.0) + float(r.get("amount") or 0), 2)
        out["updated_at"] = max(out["updated_at"] or "", r.get("updated_at") or "") or None
        out["updated_by"] = r.get("updated_by") or out["updated_by"]
    return out


@router.put("/branch-targets/silver")
async def put_silver_target(request: Request, body: dict):
    """pt.389 — set the Silver counter's monthly Sales + GP target (management only).

    Stored in `branch_monthly_targets` (branch 'silver - musaffah', product 'silver',
    category 'silver_jewellery') so the Target Card table, the mobile Target vs Actual
    branch card and the PDF all pick it up with no extra wiring.
    """
    from helpers.session_auth import current_actor, actor_rank
    me = current_actor(request)
    if actor_rank(me) < 50 and (me.get("role") or "").lower() not in {"manager", "director", "cluster_director", "zonal_director", "coo", "chairman", "md", "admin", "ceo", "hr"} and not me.get("is_admin"):
        raise HTTPException(status_code=403, detail="Management only")
    try:
        year = int(body.get("year")); month = int(body.get("month"))
        sales = float(body.get("sales") or 0); gp = float(body.get("gp") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="year, month, sales and gp are required numbers")
    if not (1 <= month <= 12) or year < 2020 or sales < 0 or gp < 0:
        raise HTTPException(status_code=400, detail="Invalid month / year / amounts")
    branch = SILVER_BRANCH  # fixed: this endpoint only ever writes the Silver counter's own target
    months = [month] + ([m for m in range(month + 1, 13)] if body.get("apply_to_rest_of_year") else [])
    now_iso = datetime.utcnow().isoformat()
    from pymongo import UpdateOne
    ops = []
    for m in months:
        for metric, amt in (("sales", sales), ("gp", gp)):
            key = {"year": year, "month": m, "branch": branch, "product": "silver", "metric": metric, "category": SILVER_CATEGORY}
            ops.append(UpdateOne(key, {"$set": {**key, "amount": round(amt, 2), "source_sheet": "manual (Sales Dashboard)",
                                               "updated_at": now_iso, "updated_by": str(me.get("employee_id") or "")}}, upsert=True))
    await db.branch_monthly_targets.bulk_write(ops, ordered=False)
    try:
        from routes.sales_dashboard.dashboard import _TVA_CACHE
        _TVA_CACHE.clear()
    except Exception:  # noqa: BLE001
        pass
    return {"success": True, "months": months, "target": await get_silver_target(year, month, branch)}


@router.delete("/branch-targets/silver")
async def delete_silver_target(request: Request, year: int, month: int, rest_of_year: bool = False):
    """pt.389 — remove the Silver counter's manual target for one month (or this month + the rest of the year)."""
    branch = SILVER_BRANCH
    from helpers.session_auth import current_actor, actor_rank
    me = current_actor(request)
    if actor_rank(me) < 50 and (me.get("role") or "").lower() not in {"manager", "director", "cluster_director", "zonal_director", "coo", "chairman", "md", "admin", "ceo", "hr"} and not me.get("is_admin"):
        raise HTTPException(status_code=403, detail="Management only")
    r = await db.branch_monthly_targets.delete_many({"year": year, "month": {"$gte": month} if rest_of_year else month, "branch": branch.lower(), "product": "silver"})
    try:
        from routes.sales_dashboard.dashboard import _TVA_CACHE
        _TVA_CACHE.clear()
    except Exception:  # noqa: BLE001
        pass
    return {"success": True, "deleted": r.deleted_count}


@router.get("/branch-targets/annual")
async def get_branch_annual_targets(year: int, product: Optional[str] = None, metric: Optional[str] = None):
    q: dict = {"year": year}
    if product:
        q["product"] = product.lower()
    if metric:
        q["metric"] = metric.lower()
    out = []
    async for r in db.branch_annual_targets.find(q, {"_id": 0}).sort([("product", 1), ("metric", 1), ("branch", 1)]):
        out.append(r)
    return {"count": len(out), "targets": out}


@router.get("/branch-targets/monthly")
async def get_branch_monthly_targets(
    year: int,
    month: Optional[int] = None,
    branch: Optional[str] = None,
    product: Optional[str] = None,
    metric: Optional[str] = None,
):
    q: dict = {"year": year}
    if month:
        q["month"] = month
    if branch:
        q["branch"] = branch.lower()
    if product:
        q["product"] = product.lower()
    if metric:
        q["metric"] = metric.lower()
    out = []
    async for r in db.branch_monthly_targets.find(q, {"_id": 0}).sort([("month", 1), ("branch", 1), ("category", 1)]):
        out.append(r)
    return {"count": len(out), "targets": out}


@router.get("/branch-targets/coverage")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def branch_targets_coverage(year: int):
    """Which branches have Sales / GP targets loaded for the year — powers the
    Sales Dashboard 'targets loaded' chips so leadership can spot any branch
    still missing its target sheets before month-end."""
    expected = []
    async for b in db.branches.find({"status": "active"}, {"_id": 0, "name": 1}):
        nm = (b.get("name") or "").strip()
        if nm and nm.upper() != "HO":
            expected.append(nm)
    expected = sorted(set(expected))

    loaded: dict = {}
    async for d in db.branch_monthly_targets.find(
        {"year": year}, {"_id": 0, "branch": 1, "metric": 1, "product": 1, "month": 1, "updated_at": 1}
    ):
        key = _normalize_branch_name(d.get("branch"))
        if not key:
            continue
        e = loaded.setdefault(key, {"sales": False, "gp": False, "products": set(), "months": set(), "updated_at": ""})
        if d.get("metric") == "sales":
            e["sales"] = True
        elif d.get("metric") == "gp":
            e["gp"] = True
        if d.get("product"):
            e["products"].add(d["product"])
        if d.get("month"):
            e["months"].add(d["month"])
        u = str(d.get("updated_at") or "")
        if u > e["updated_at"]:
            e["updated_at"] = u

    def _row(name, e, unlisted=False):
        status = "full" if (e["sales"] and e["gp"]) else ("partial" if (e["sales"] or e["gp"]) else "missing")
        r = {"branch": name, "sales": e["sales"], "gp": e["gp"],
             "products": sorted(e["products"]), "months": len(e["months"]),
             "updated_at": e["updated_at"] or None, "status": status}
        if unlisted:
            r["unlisted"] = True
        return r

    empty = {"sales": False, "gp": False, "products": set(), "months": set(), "updated_at": ""}
    out = [_row(nm, loaded.get(_normalize_branch_name(nm), empty)) for nm in expected]
    for key in sorted(set(loaded.keys()) - {_normalize_branch_name(nm) for nm in expected}):
        out.append(_row(key.upper(), loaded[key], unlisted=True))

    return {"year": year, "branches": out, "summary": {
        "total": len(out),
        "full": sum(1 for x in out if x["status"] == "full"),
        "partial": sum(1 for x in out if x["status"] == "partial"),
        "missing": sum(1 for x in out if x["status"] == "missing"),
    }}


# ==============================================================================
# TARGET vs ACTUAL HEATMAP — branch achievement for a given month
# ==============================================================================
# Aggregates `sales_invoices` against `branch_monthly_targets` and returns a
# per-branch achievement payload suitable for a Sales Dashboard heatmap.
# ==============================================================================

# How article_type in sales_invoices maps to our target "product" buckets.
_ARTICLE_TO_PRODUCT = {
    "GJW": "gold",      # Gold Jewellery
    "GCGB": "gold",     # Gold Coins / Gold Bullion
    "DJW": "diamond",   # Diamond Jewellery
    "PRJW": "diamond",  # Precious stone Jewellery
    "UDJW": "diamond",  # Uncut Diamond Jewellery
    "PTJW": "diamond",  # Platinum Jewellery — bucketed under "diamond"
                        # per user request (12/05/2026). Otherwise the 34
                        # PTJW rows worth ~AED 57K of profit across Karama /
                        # Barsha / Hamdan would be silently skipped from
                        # every branch heatmap and product breakdown.
}


# ⚠️ The raw `profit` column from Excel was shown to be unreliable for Gold
# (some rows have profit values 100s× the net amount due to bad Excel formulas).
# Always recompute Gold GP from `(collected_making − making_cost) + (stone − cost)`.
# Diamond/Studded keep the raw profit column (more reliable for those types).
# GP expression — single source of truth, see helpers/gp_expr.py
from helpers.gp_expr import SAFE_GP_EXPR as _SAFE_GP_EXPR
from helpers.branch_attribution import build_branch_override_map, branch_attr_stages


def _classify_tier(pct: float) -> str:
    if pct >= 95:
        return "green"
    if pct >= 70:
        return "amber"
    return "red"


def _normalize_branch_name(name: str) -> str:
    """Fold every spelling to the Branch-Management canonical store name, lower-cased, so targets ('al quoz'),
    invoices ('AL QUOZ') and scoping agree: 'alquoz' / 'Al Quoz' → 'al quoz', 'SILVER - MUSAFFAH' → 'silver-mussafah'.
    pt.486 — the old "strip AL" rule turned AL QUOZ into a store called QUOZ on the Sales screen."""
    if not name:
        return ""
    from routes.sales_dashboard.core import normalize_branch as _canon
    return _canon(str(name)).lower()


def _picked_branches(branch: Optional[str]) -> set:
    return {_normalize_branch_name(x) for x in (branch or "").split(",") if x.strip() and x.strip().upper() != "ALL"}


@router.get("/branch-targets/achievement")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def branch_target_achievement(
    year: int,
    month: int,
    metric: str = "sales",
    granularity: str = "monthly",
    employee_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch: Optional[str] = None,
):
    """Compute per-branch target achievement for a given month / date range.

    Args:
      metric: "sales" or "gp"
      granularity: "monthly" | "daily" | "weekly" | "weekday" | "weekend".
        Only used when no explicit date_from / date_to is given.
      employee_id: when provided, scopes the result to the user's assigned
        branches (directors / managers see only their own branches; admin /
        coo / chairman / superadmin see all).
      date_from / date_to: optional explicit range (YYYY-MM-DD). When given,
        actuals are computed for that range AND the monthly target is pro-rated
        by `(days_in_range / days_in_month)` so the achievement % stays
        apples-to-apples (e.g., for a single-day filter you see the daily
        target equivalent, not the full monthly target).

    Returns per-branch target/actual/achievement_pct + per-product breakdown.
    """
    if metric not in ("sales", "gp"):
        raise HTTPException(400, detail="metric must be 'sales' or 'gp'")
    if granularity not in ("monthly", "daily", "weekly", "weekday", "weekend"):
        raise HTTPException(400, detail="granularity must be monthly|daily|weekly|weekday|weekend")
    target_field_map = {
        "monthly": "amount",
        "daily": "daily_avg",
        "weekly": "weekly_avg",
        "weekday": "weekday_avg",
        "weekend": "weekend_avg",
    }
    tf = target_field_map[granularity]
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    full_month_from = f"{year}-{month:02d}-01"
    full_month_to = f"{year}-{month:02d}-{last_day}"

    # If caller supplies an explicit range, both actual and target shrink to it.
    # We force granularity='monthly' (so we read full monthly target totals) and
    # then pro-rate that monthly target by `days_in_range / days_in_month`.
    use_custom_range = bool(date_from and date_to and date_from <= date_to)
    if use_custom_range:
        tf = "amount"  # always read the monthly base; we'll pro-rate below
        actual_from = max(date_from, full_month_from)
        actual_to = min(date_to, full_month_to)
        # days in selected range, counted in full days inclusive
        try:
            from datetime import datetime as _dt
            d1 = _dt.strptime(actual_from, "%Y-%m-%d")
            d2 = _dt.strptime(actual_to, "%Y-%m-%d")
            days_in_range = max(1, (d2 - d1).days + 1)
        except Exception:
            days_in_range = 1
        target_scale = days_in_range / last_day
    else:
        actual_from = full_month_from
        actual_to = full_month_to
        target_scale = 1.0

    # 1) Load monthly targets for the month
    targets_by_branch: dict[str, dict[str, float]] = {}  # branch → {product: total_amount}
    total_targets_by_branch: dict[str, float] = {}
    async for t in db.branch_monthly_targets.find(
        {"year": year, "month": month, "metric": metric, "category": {"$ne": "__rollup__"}},
        {"_id": 0},
    ):
        b = _normalize_branch_name(t.get("branch"))
        p = (t.get("product") or "").lower()
        amt = float(t.get(tf) or 0) * target_scale
        targets_by_branch.setdefault(b, {"gold": 0.0, "diamond": 0.0})
        targets_by_branch[b][p] = targets_by_branch[b].get(p, 0.0) + amt
        total_targets_by_branch[b] = total_targets_by_branch.get(b, 0.0) + amt

    if not targets_by_branch:
        return {"year": year, "month": month, "metric": metric, "branches": [], "has_targets": False,
                "message": "No monthly targets loaded. Upload targets via /api/excel/upload-nishka-targets first."}

    # ── Per-period ACTUAL basis (v213.149 bug fix) ─────────────────────────
    # Previously the ACTUAL was the FULL month-to-date total for EVERY
    # granularity while only the TARGET shrank to the per-period field
    # (daily_avg / weekly_avg / …) — so a 9-day actual was compared against a
    # 1-day target and showed 300% / 566% / 611%. We now average the actual
    # onto the SAME period basis as the target so they are apples-to-apples and
    # the displayed actual VARIES per tab:
    #   monthly : cumulative MTD total              vs monthly amount
    #   daily   : total ÷ elapsed_days              vs daily_avg
    #   weekly  : total × 7 ÷ elapsed_days          vs weekly_avg
    #   weekday : weekday_total × 7 ÷ elapsed_days  vs weekday_avg
    #   weekend : weekend_total × 7 ÷ elapsed_days  vs weekend_avg
    # Weekend = Sat+Sun, Weekday = Mon–Fri (UAE, confirmed by user 10/06/2026).
    # elapsed_days = calendar days of the month elapsed so far (current month →
    # through the latest sale date; fully-elapsed past month → full month).
    from datetime import datetime as _dtm, timezone as _tzm, timedelta as _tdm
    elapsed_days = last_day
    if not use_custom_range and granularity != "monthly":
        _uae_now = _dtm.now(_tzm.utc) + _tdm(hours=4)
        if (year, month) < (_uae_now.year, _uae_now.month):
            elapsed_days = last_day  # fully-elapsed past month → average over all days
        else:
            latest_doc = await db["sales_invoices"].find_one(
                {"date": {"$gte": full_month_from, "$lte": full_month_to}},
                sort=[("date", -1)], projection={"_id": 0, "date": 1},
            )
            try:
                elapsed_days = min(max(int(str(latest_doc["date"])[8:10]), 1), last_day)
            except Exception:
                elapsed_days = last_day

    if use_custom_range or granularity == "monthly":
        actual_bucket, period_factor = "total", 1.0
    elif granularity == "daily":
        actual_bucket, period_factor = "total", 1.0 / elapsed_days
    elif granularity == "weekly":
        actual_bucket, period_factor = "total", 7.0 / elapsed_days
    elif granularity == "weekday":
        actual_bucket, period_factor = "weekday", 7.0 / elapsed_days
    else:  # weekend
        actual_bucket, period_factor = "weekend", 7.0 / elapsed_days

    # 2) Aggregate actual sales grouped by branch + article_type, split by
    # day-type. Sales metric → net_amount; GP metric → safe GP expression
    # (raw `profit` is corrupt for ~19 Gold rows → -5932% KARAMA March bug).
    # $dayOfWeek: 1=Sun … 7=Sat → UAE weekend = Sat(7)+Sun(1), weekday = Mon–Fri
    # (2–6). `date` is a 'YYYY-MM-DD' string, so parse it before $dayOfWeek.
    if metric == "sales":
        amount_expr = "$net_amount"
    else:
        amount_expr = _SAFE_GP_EXPR
    pipeline = [
        {"$match": {"date": {"$gte": actual_from, "$lte": actual_to}}},
        {"$addFields": {"_dow": {"$dayOfWeek": {"$dateFromString": {
            "dateString": "$date", "format": "%Y-%m-%d", "onError": None}}}}},
        {"$group": {
            "_id": {"branch": "$branch", "article_type": "$article_type"},
            "total": {"$sum": amount_expr},
            "weekday": {"$sum": {"$cond": [{"$in": ["$_dow", [2, 3, 4, 5, 6]]}, amount_expr, 0]}},
            "weekend": {"$sum": {"$cond": [{"$in": ["$_dow", [1, 7]]}, amount_expr, 0]}},
        }},
    ]
    actuals_by_branch: dict[str, dict[str, dict[str, float]]] = {}
    async for row in db["sales_invoices"].aggregate(pipeline):
        b_raw = row["_id"].get("branch") or ""
        b = _normalize_branch_name(b_raw)
        at = str(row["_id"].get("article_type") or "").upper()
        product = _ARTICLE_TO_PRODUCT.get(at)
        if not product:
            continue
        prod = actuals_by_branch.setdefault(b, {}).setdefault(
            product, {"total": 0.0, "weekday": 0.0, "weekend": 0.0})
        prod["total"] += float(row.get("total") or 0)
        prod["weekday"] += float(row.get("weekday") or 0)
        prod["weekend"] += float(row.get("weekend") or 0)

    # 3) Assemble output — apply the per-period basis to the ACTUAL so it is
    # apples-to-apples with the (already per-period) TARGET field. The target
    # fields are: daily_avg = month/days_in_month (per calendar day),
    # weekly_avg = month×7/days_in_month (per week), and
    # weekday_avg/weekend_avg = the per-WEEK weekday/weekend portions
    # (verified: weekday_avg + weekend_avg == weekly_avg). So the actual is
    # divided onto the same basis via `actual_bucket` + `period_factor`.
    branches_out = []
    for branch_key, target_map in sorted(targets_by_branch.items()):  # pt.525 — not `branch` (would shadow the query param)
        actual_map = actuals_by_branch.get(branch_key, {})
        target_total = total_targets_by_branch.get(branch_key, 0.0)

        products_out = []
        actual_total = 0.0
        for product in ("gold", "diamond"):
            pt = target_map.get(product, 0.0)
            pbuckets = actual_map.get(
                product, {"total": 0.0, "weekday": 0.0, "weekend": 0.0})
            pa = float(pbuckets.get(actual_bucket, 0.0)) * period_factor
            actual_total += pa
            ppct = round((pa / pt) * 100, 1) if pt else 0.0
            products_out.append({
                "product": product,
                "target": pt,
                "actual": pa,
                "achievement_pct": ppct,
                "tier": _classify_tier(ppct),
            })

        pct = round((actual_total / target_total) * 100, 1) if target_total else 0.0
        branches_out.append({
            "branch": branch_key,
            "target": target_total,
            "actual": actual_total,
            "achievement_pct": pct,
            "tier": _classify_tier(pct),
            "products": products_out,
        })

    # Sort with worst performers first — that's what the user likely wants to notice
    branches_out.sort(key=lambda x: x["achievement_pct"])

    # Director / manager scoping — limit to user's assigned branches.
    # Admin / coo / md / chairman / superadmin (or can_view_all_branches=true)
    # get the global view (allowed=None).
    if employee_id:
        from helpers.branch_scope import get_user_allowed_branches
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_lower = {a.lower() for a in allowed}
            branches_out = [b for b in branches_out if b["branch"] in allowed_lower]
    picked = _picked_branches(branch)
    if picked:
        branches_out = [b for b in branches_out if b["branch"] in picked]

    return {
        "year": year,
        "month": month,
        "metric": metric,
        "granularity": granularity,
        "date_range": {"from": date_from, "to": date_to},
        "has_targets": True,
        "branches": branches_out,
    }


# Map low-level target categories to display "buckets" used in the UI.
# Each bucket is what leadership wants to see on the per-branch GP card.
_CATEGORY_BUCKETS = [
    ("22K Gold",    {"gold_22k_ornaments"}),
    ("24K Jewellery",    {"24_kt"}),
    ("18K Gold",    {"gold_18k_ornaments", "18k_ornaments"}),
    ("Coins / Bars",{"coins_22k", "coins_18k"}),
    ("Diamond",     {"diamond_jewellery"}),
    ("Precious",    {"precious_stone_ornaments"}),
    ("Uncut",       {"uncut_diamond_jewellery"}),
    ("Platinum",    {"platinum_jewellery"}),
    ("Silver",      {"silver_jewellery", "silver_coins_bars", "silver"}),  # pt.389 — SJW + SCSB, own card
]
# Reverse lookup: category → bucket label
_CAT_TO_BUCKET = {cat: label for label, cats in _CATEGORY_BUCKETS for cat in cats}
# Category → article_type set (for matching `sales_invoices.article_type`)
# Used so we can compute actuals per bucket without touching the existing
# branch_target_achievement endpoint.
_BUCKET_TO_ARTICLE = {
    "22K Gold":     {"GJW"},   # Gold ornaments — purity filter applied separately
    "24K Jewellery":     {"GJW"},
    "18K Gold":     {"GJW"},
    "Coins / Bars": {"GCGB"},
    "Diamond":      {"DJW"},
    "Precious":     {"PRJW"},
    "Uncut":        {"UDJW"},
    "Platinum":     {"PTJW"},
    "Silver":       {"SJW", "SCSB"},
}


@router.get("/branch-targets/comprehensive")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def branch_targets_comprehensive(
    year: int,
    month: int,
    employee_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    day_filter: str = "all",
    branch: Optional[str] = None,
):
    """One-shot endpoint powering the Sales Dashboard cards.
    Returns BOTH `sales` and `gp` actual-vs-target for:
      - MTD (selected month, or [date_from, date_to] if supplied)
      - YTD (Jan 1 .. mtd_to)
      - Per-branch × category bucket breakdown for the MTD window

    `day_filter`:
      - "all" (default): every day counts
      - "weekends": only Fri/Sat/Sun (UAE retail peak)
      - "weekdays": only Mon-Thu

    When a day_filter narrows the window, BOTH actuals and the monthly
    target are pro-rated by `(matching_days_in_range / matching_days_in_month)`
    so achievement % stays apples-to-apples.
    """
    import calendar
    from datetime import datetime as _dt, timedelta as _td
    last_day = calendar.monthrange(year, month)[1]
    full_month_from = f"{year}-{month:02d}-01"
    full_month_to = f"{year}-{month:02d}-{last_day}"

    # pt.296 — GP actuals now use the TRUE store GP (SAFE_GP_EXPR) — see
    # `_aggregate_actuals`. The incentive-adjusted expression is no longer
    # used here (it made this table differ from every other GP table by the
    # zero-making promo cost).

    # Normalize day filter
    day_filter = (day_filter or "all").lower()
    if day_filter not in ("all", "weekends", "weekdays"):
        day_filter = "all"

    def _is_match(dt: _dt) -> bool:
        if day_filter == "all":
            return True
        # Python weekday: Mon=0..Sun=6. Fri=4, Sat=5, Sun=6
        wd = dt.weekday()
        if day_filter == "weekends":
            return wd in (4, 5, 6)
        return wd in (0, 1, 2, 3)  # weekdays

    def _count_matching_days(d_from: str, d_to: str) -> int:
        try:
            d1 = _dt.strptime(d_from, "%Y-%m-%d")
            d2 = _dt.strptime(d_to, "%Y-%m-%d")
        except Exception:
            return 1
        n = 0
        cur = d1
        while cur <= d2:
            if _is_match(cur):
                n += 1
            cur += _td(days=1)
        return max(1, n) if (d2 - d1).days + 1 > 0 else 0

    use_custom_range = bool(date_from and date_to and date_from <= date_to)
    if use_custom_range:
        mtd_from = max(date_from, full_month_from)
        mtd_to = min(date_to, full_month_to)
    else:
        mtd_from = full_month_from
        mtd_to = full_month_to

    # MTD fallback (v213.99): if the resolved MTD window has NO sales — e.g. it's
    # a new month before its data is uploaded, OR the dashboard's selected day
    # (the latest data date) doesn't fall inside `month`, so the month∩range
    # intersection is empty/inverted — fall back to the most recent month THIS
    # YEAR that has data, so the cards show real figures instead of all-zeros.
    # The UI note then states which month is shown.
    mtd_fallback = False
    _window_has_data = (mtd_from <= mtd_to) and bool(await db["sales_invoices"].find_one(
        {"date": {"$gte": mtd_from, "$lte": mtd_to}}, {"_id": 1}))
    if not _window_has_data:
        _latest = await db["sales_invoices"].find_one(
            {"date": {"$gte": f"{year}-01-01", "$lte": f"{year}-12-31"}},
            {"_id": 0, "date": 1}, sort=[("date", -1)])
        if _latest and _latest.get("date"):
            month = int(str(_latest["date"])[5:7])
            last_day = calendar.monthrange(year, month)[1]
            full_month_from = f"{year}-{month:02d}-01"
            full_month_to = f"{year}-{month:02d}-{last_day}"
            mtd_from = full_month_from
            mtd_to = full_month_to
            use_custom_range = False
            mtd_fallback = True

    # Compute target_scale: matching_days_in_window / total_days_in_full_month
    # so weekend-only / weekday-only / partial-window all compare apples-to-apples.
    if day_filter != "all" or use_custom_range:
        match_in_range = _count_matching_days(mtd_from, mtd_to)
        target_scale = match_in_range / last_day
    else:
        target_scale = 1.0

    ytd_from = f"{year}-01-01"
    ytd_to = mtd_to

    async def _aggregate_targets(metric: str, month_filter):
        """Sum monthly targets in branch_monthly_targets for the given metric & month range."""
        match = {"metric": metric, "year": year, "category": {"$ne": "__rollup__"}}
        if month_filter is not None:
            match["month"] = month_filter
        else:
            match["month"] = {"$lte": month}
        by_branch: Dict[str, float] = {}
        by_branch_category: Dict[tuple, float] = {}
        async for t in db.branch_monthly_targets.find(match, {"_id": 0, "branch": 1, "category": 1, "amount": 1, "month": 1}):
            b = _normalize_branch_name(t.get("branch"))
            cat = t.get("category") or ""
            amt = float(t.get("amount") or 0)
            by_branch[b] = by_branch.get(b, 0.0) + amt
            if amt:
                _target_months.setdefault((metric, b), set()).add(int(t.get("month") or 0))
            bucket = _CAT_TO_BUCKET.get(cat)
            if bucket:
                by_branch_category[(b, bucket)] = by_branch_category.get((b, bucket), 0.0) + amt
        return by_branch, by_branch_category
    _target_months: Dict[tuple, set] = {}  # pt.389 — (metric, branch) → months that actually carry a target

    async def _aggregate_actuals(metric: str, date_from: str, date_to: str, by_month: Optional[Dict[tuple, float]] = None):
        """Sum sales_invoices for the given metric ('sales'→net_amount, 'gp'→safe expr).

        v213.168 — branch is the salesperson's HOME (Employee-Management) branch, so a
        transferred/cross-branch seller's revenue counts under their current store.
        """
        if metric == "sales":
            amount_expr = "$net_amount"
        else:
            # pt.296 (user decision) — store GP is the TRUE GP (SAFE_GP_EXPR:
            # zero-making promo pieces keep their making/stone cost) so this
            # table reconciles to the cent with Branch-wise Performance, the
            # purity tables and the KPI Gross Profit. The promo cost is still
            # shown separately under "Promotion Expense (Zero-Making)"; the
            # salesman-incentive grid keeps its own adjusted expression.
            amount_expr = _SAFE_GP_EXPR
        match_stage: Dict = {"date": {"$gte": date_from, "$lte": date_to}}
        pipeline: List[Dict] = [{"$match": match_stage}]
        pipeline += _branch_attr_stages  # rewrite $branch -> home branch
        # Day-of-week filter (UAE retail: Fri-Sat-Sun = weekend)
        if day_filter != "all":
            pipeline.append({"$addFields": {"_dow": {"$dayOfWeek": {"$dateFromString": {"dateString": "$date"}}}}})
            # $dayOfWeek: 1=Sun, 2=Mon, 3=Tue, 4=Wed, 5=Thu, 6=Fri, 7=Sat
            allowed_dow = [6, 7, 1] if day_filter == "weekends" else [2, 3, 4, 5]
            pipeline.append({"$match": {"_dow": {"$in": allowed_dow}}})
        pipeline.append({"$group": {
            "_id": {"branch": "$branch", "article_type": "$article_type", "purity": "$purity", "month": {"$substr": ["$date", 5, 2]}},
            "amount": {"$sum": amount_expr},
        }})
        by_branch: Dict[str, float] = {}
        by_branch_category: Dict[tuple, float] = {}
        async for row in db["sales_invoices"].aggregate(pipeline):
            b = _normalize_branch_name(row["_id"].get("branch") or "")
            at = str(row["_id"].get("article_type") or "").upper()
            purity = str(row["_id"].get("purity") or "").upper()
            amt = float(row.get("amount") or 0)
            if not b:
                continue
            by_branch[b] = by_branch.get(b, 0.0) + amt
            if by_month is not None:
                try:
                    _bm = (metric, b, int(row["_id"].get("month") or 0))
                    by_month[_bm] = by_month.get(_bm, 0.0) + amt
                except (TypeError, ValueError):
                    pass
            # Resolve bucket from article_type + purity (gold articles need purity split)
            bucket = None
            if at == "GJW":
                if "22" in purity: bucket = "22K Gold"
                elif "24" in purity: bucket = "24K Jewellery"
                elif "18" in purity: bucket = "18K Gold"
            elif at == "GCGB":
                bucket = "Coins / Bars"
            elif at == "DJW":  bucket = "Diamond"
            elif at == "PRJW": bucket = "Precious"
            elif at == "UDJW": bucket = "Uncut"
            elif at == "PTJW": bucket = "Platinum"
            elif at in ("SJW", "SCSB"): bucket = "Silver"  # pt.389
            if bucket:
                by_branch_category[(b, bucket)] = by_branch_category.get((b, bucket), 0.0) + amt
        return by_branch, by_branch_category

    _actual_by_month: Dict[tuple, float] = {}  # pt.389 — (metric, branch, month) → YTD actual

    # v213.168 — home-branch override stages (Employee-Management is master) so
    # store actuals attribute a salesperson's sales to their current branch.
    # pt.300 (user decision) — store Targets actuals count EVERY bill rung at the
    # store, including bills by non-sales staff / directors (previously dropped via
    # `build_excluded_seller_names`, which made the Targets table differ from
    # Branch-wise Performance — e.g. Karama 26/09: 20,246 vs 20,990).
    _branch_override = await build_branch_override_map(db)
    _branch_attr_stages = branch_attr_stages(_branch_override, exclude_upper=None)

    # Previous month full-month actuals → drives MoM trend arrows on each category
    if month == 1:
        prev_year, prev_month = year - 1, 12
    else:
        prev_year, prev_month = year, month - 1
    prev_last_day = calendar.monthrange(prev_year, prev_month)[1]
    prev_from = f"{prev_year}-{prev_month:02d}-01"
    prev_to   = f"{prev_year}-{prev_month:02d}-{prev_last_day}"

    # pt.571 — MTD / YTD / previous-month targets + actuals are independent reads → run them side by side
    import asyncio as _aio
    ((sales_t_mtd, sales_tcat), (gp_t_mtd, gp_tcat), (sales_a_mtd, sales_acat), (gp_a_mtd, gp_acat),
     (sales_t_ytd, _), (gp_t_ytd, _), (sales_a_ytd, _), (gp_a_ytd, _), (_, sales_prev_acat), (_, gp_prev_acat)) = await _aio.gather(
        _aggregate_targets("sales", month), _aggregate_targets("gp", month),
        _aggregate_actuals("sales", mtd_from, mtd_to), _aggregate_actuals("gp", mtd_from, mtd_to),
        _aggregate_targets("sales", None), _aggregate_targets("gp", None),
        _aggregate_actuals("sales", ytd_from, ytd_to, _actual_by_month), _aggregate_actuals("gp", ytd_from, ytd_to, _actual_by_month),
        _aggregate_actuals("sales", prev_from, prev_to), _aggregate_actuals("gp", prev_from, prev_to))

    # Pro-rate MTD targets when an explicit date range is in play so achievement
    # % stays apples-to-apples (e.g., picking 1 day shouldn't be measured against
    # the full monthly target).
    if target_scale != 1.0:
        sales_t_mtd = {b: v * target_scale for b, v in sales_t_mtd.items()}
        gp_t_mtd    = {b: v * target_scale for b, v in gp_t_mtd.items()}
        sales_tcat  = {k: v * target_scale for k, v in sales_tcat.items()}
        gp_tcat     = {k: v * target_scale for k, v in gp_tcat.items()}

    # pt.389 — a store whose target starts mid-year (Silver counter) is measured YTD only on the months that have a target
    ytd_months_note: Dict[str, str] = {}
    for _metric, _a_ytd in (("sales", sales_a_ytd), ("gp", gp_a_ytd)):
        for _b in list(_a_ytd.keys()):
            _tm = sorted(m for m in _target_months.get((_metric, _b), set()) if 1 <= m <= month)
            if _tm and len(_tm) < month:
                _a_ytd[_b] = sum(_actual_by_month.get((_metric, _b, m), 0.0) for m in _tm)
                ytd_months_note[_b] = f"target months only ({', '.join(calendar.month_abbr[m] for m in _tm)})"


    branches = sorted(set(sales_t_mtd) | set(gp_t_mtd) | set(sales_a_mtd) | set(gp_a_mtd))

    def _row(actual: float, target: float):
        pct = round((actual / target) * 100, 1) if target else 0.0
        return {"actual": round(actual, 2), "target": round(target, 2),
                "achievement_pct": pct, "tier": _classify_tier(pct)}

    branches_out = []
    for b in branches:
        cat_rows = []
        for label, _cats in _CATEGORY_BUCKETS:
            s_t = sales_tcat.get((b, label), 0.0)
            s_a = sales_acat.get((b, label), 0.0)
            g_t = gp_tcat.get((b, label), 0.0)
            g_a = gp_acat.get((b, label), 0.0)
            if not (s_t or s_a or g_t or g_a):
                continue

            # MoM trend on GP%
            curr_gp_pct = (g_a / s_a * 100) if s_a else 0.0
            prev_s = sales_prev_acat.get((b, label), 0.0)
            prev_g = gp_prev_acat.get((b, label), 0.0)
            prev_gp_pct = (prev_g / prev_s * 100) if prev_s else None
            gp_pct_change = round(curr_gp_pct - prev_gp_pct, 2) if prev_gp_pct is not None else None

            cat_rows.append({
                "category": label,
                "sales": _row(s_a, s_t),
                "gp": _row(g_a, g_t),
                "prev_gp_pct": round(prev_gp_pct, 2) if prev_gp_pct is not None else None,
                "gp_pct_change": gp_pct_change,
            })
        branches_out.append({
            "branch": b,
            "mtd": {
                "sales": _row(sales_a_mtd.get(b, 0.0), sales_t_mtd.get(b, 0.0)),
                "gp":    _row(gp_a_mtd.get(b, 0.0),    gp_t_mtd.get(b, 0.0)),
            },
            "ytd": {
                "sales": _row(sales_a_ytd.get(b, 0.0), sales_t_ytd.get(b, 0.0)),
                "gp":    _row(gp_a_ytd.get(b, 0.0),    gp_t_ytd.get(b, 0.0)),
                **({"note": ytd_months_note[b]} if b in ytd_months_note else {}),
            },
            "categories": cat_rows,
        })

    # Sort by MTD sales achievement ascending (worst first)
    branches_out.sort(key=lambda x: x["mtd"]["sales"]["achievement_pct"])

    # Director / manager scoping — restrict to assigned branches.
    allowed_lower: Optional[set] = None
    if employee_id:
        from helpers.branch_scope import get_user_allowed_branches
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_lower = {a.lower() for a in allowed}
            branches_out = [b for b in branches_out if b["branch"] in allowed_lower]
    picked = _picked_branches(branch)  # the Sales screen's branch filter — show only the chosen store(s)
    if picked:
        allowed_lower = picked if allowed_lower is None else allowed_lower & picked
        branches_out = [b for b in branches_out if b["branch"] in allowed_lower]

    # Roll-up totals across all branches (scoped if applicable)
    def _scoped(by_branch: Dict[str, float]) -> Dict[str, float]:
        if allowed_lower is None:
            return by_branch
        return {k: v for k, v in by_branch.items() if k in allowed_lower}

    def _rollup(by_branch: Dict[str, float]) -> float:
        return sum(_scoped(by_branch).values())

    totals = {
        "mtd": {
            "sales": _row(_rollup(sales_a_mtd), _rollup(sales_t_mtd)),
            "gp":    _row(_rollup(gp_a_mtd),    _rollup(gp_t_mtd)),
        },
        "ytd": {
            "sales": _row(_rollup(sales_a_ytd), _rollup(sales_t_ytd)),
            "gp":    _row(_rollup(gp_a_ytd),    _rollup(gp_t_ytd)),
        },
    }

    return {
        "year": year,
        "month": month,
        "mtd_fallback": mtd_fallback,
        "mtd_month_label": _dt(year, month, 1).strftime("%b %Y"),
        "mtd_range": {"from": mtd_from, "to": mtd_to},
        "ytd_range": {"from": ytd_from, "to": ytd_to},
        "has_targets": bool(branches_out),
        "branches": branches_out,
        "totals": totals,
        "categories_order": [label for label, _ in _CATEGORY_BUCKETS],
    }


# ==============================================================================
# DAILY TARGET DIGEST
# ==============================================================================
# Configurable daily digest that emails leadership (e.g. Chairman, COO) with
# the latest branch target vs actual achievement summary. Fires once per day
# at a user-configured UAE time (default 21:00) via the scheduled_audits loop.
# ==============================================================================

from datetime import timezone as _tz, timedelta as _td
_DIGEST_SETTINGS_KEY = "target_digest"
_UAE_OFFSET = _td(hours=4)


class TargetDigestSettings(BaseModel):
    enabled: bool = False
    hour_uae: int = Field(21, ge=0, le=23, description="Hour of day in UAE (0-23) to send the digest")
    minute_uae: int = Field(0, ge=0, le=59)
    recipients: List[str] = Field(default_factory=list, description="Email addresses")
    employee_ids: List[str] = Field(default_factory=list, description="In-app notify these employee IDs")
    amber_threshold_pct: int = Field(70, ge=0, le=100)
    green_threshold_pct: int = Field(95, ge=0, le=100)


async def get_target_digest_settings() -> dict:
    rec = await db.app_settings.find_one({"key": _DIGEST_SETTINGS_KEY}, {"_id": 0})
    if not rec:
        return TargetDigestSettings().dict()
    return {
        "enabled": bool(rec.get("enabled", False)),
        "hour_uae": int(rec.get("hour_uae", 21)),
        "minute_uae": int(rec.get("minute_uae", 0)),
        "recipients": list(rec.get("recipients") or []),
        "employee_ids": list(rec.get("employee_ids") or []),
        "amber_threshold_pct": int(rec.get("amber_threshold_pct", 70)),
        "green_threshold_pct": int(rec.get("green_threshold_pct", 95)),
        "last_sent_date": rec.get("last_sent_date"),
    }


@router.get("/target-digest/settings")
async def api_get_target_digest_settings():
    return await get_target_digest_settings()


@router.put("/target-digest/settings")
async def api_put_target_digest_settings(payload: TargetDigestSettings):
    doc = payload.dict()
    # Guard: only official @nishkajewellery.com addresses (invalid domains bounce).
    doc["recipients"] = _official_recipients(doc.get("recipients"))
    await db.app_settings.update_one(
        {"key": _DIGEST_SETTINGS_KEY},
        {"$set": {**doc, "key": _DIGEST_SETTINGS_KEY, "updated_at": datetime.utcnow().isoformat()}},
        upsert=True,
    )
    return await get_target_digest_settings()


async def _build_digest_html(year: int, month: int) -> tuple[str, dict]:
    """Build the HTML body + raw achievement payload for the digest."""
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    uae_today_day = (datetime.utcnow() + _UAE_OFFSET).day
    days_left = max(0, last_day - uae_today_day)

    # Reuse the achievement endpoint logic
    from routes.reports import branch_target_achievement as _bta
    data = await _bta(year=year, month=month, metric="sales")

    month_label = datetime(year, month, 1).strftime("%B %Y")
    if not data.get("has_targets"):
        return (f"<p>No targets loaded for {month_label}. Upload via the Nishka target system.</p>", data)

    rows = []
    for b in data["branches"]:
        tier = b["tier"]
        color = "#16A34A" if tier == "green" else ("#F59E0B" if tier == "amber" else "#DC2626")
        actual = int(b["actual"])
        target = int(b["target"])
        rows.append(
            f'<tr>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;font-weight:700;text-transform:uppercase">{b["branch"]}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:right">AED {target:,}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:right">AED {actual:,}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:right;font-weight:700;color:{color}">{b["achievement_pct"]}%</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:center"><span style="display:inline-block;padding:3px 10px;background:{color};color:#fff;border-radius:10px;font-size:11px;font-weight:700">{tier.upper()}</span></td>'
            f'</tr>'
        )

    html = f"""
<div style="font-family:Arial,Helvetica,sans-serif;color:#111827;max-width:720px">
  <div style="padding:18px 22px;background:linear-gradient(90deg,#8B1A3A,#C04365);color:#fff;border-radius:12px 12px 0 0">
    <div style="font-size:11px;letter-spacing:2px;opacity:0.9">NISHKA ONE · DAILY DIGEST</div>
    <div style="font-size:22px;font-weight:700;margin-top:3px">Branch Target Achievement</div>
    <div style="font-size:13px;opacity:0.9;margin-top:2px">{month_label} · {days_left} days left in month</div>
  </div>
  <table style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #E5E7EB;border-top:none;border-radius:0 0 12px 12px;overflow:hidden">
    <thead>
      <tr style="background:#FDF2F4;font-size:11px;color:#8B1A3A;text-transform:uppercase;letter-spacing:0.5px">
        <th style="padding:10px;text-align:left">Branch</th>
        <th style="padding:10px;text-align:right">Target</th>
        <th style="padding:10px;text-align:right">Actual MTD</th>
        <th style="padding:10px;text-align:right">% Achieved</th>
        <th style="padding:10px;text-align:center">Status</th>
      </tr>
    </thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p style="font-size:11px;color:#6B7280;margin-top:12px;text-align:center">Generated automatically by Nishka One · {(datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')}</p>
</div>
"""
    return html, data


async def _maybe_send_target_digest() -> dict:
    """Check if we should send the digest now and do so. Idempotent per UAE day."""
    s = await get_target_digest_settings()
    if not s.get("enabled"):
        return {"skipped": "disabled"}
    uae_now = datetime.utcnow() + _UAE_OFFSET
    uae_date = uae_now.strftime("%Y-%m-%d")
    if s.get("last_sent_date") == uae_date:
        return {"skipped": "already_sent", "date": uae_date}
    # Fire within a 5-minute window of configured time
    if uae_now.hour != int(s["hour_uae"]):
        return {"skipped": "wrong_hour", "uae_hour": uae_now.hour, "want": s["hour_uae"]}
    if abs(uae_now.minute - int(s["minute_uae"])) > 5:
        return {"skipped": "wrong_minute", "uae_minute": uae_now.minute, "want": s["minute_uae"]}

    # Build and send
    html, data = await _build_digest_html(uae_now.year, uae_now.month)
    subject = f"[Nishka Digest] Branch achievement — {uae_now.strftime('%d %b %Y')}"
    email_result = {"success": False, "reason": "no_recipients"}
    if s.get("recipients"):
        try:
            from routes.scheduled_reports import _send_email
            email_result = await _send_email(s["recipients"], subject, html)
        except Exception as e:
            email_result = {"success": False, "error": str(e)}

    # In-app notifications — pt.291: configured ids + the company-wide trio (001 · 002 · 007), active only.
    from helpers.alert_routing import active_ids, COMPANY_WIDE_IDS
    notify_ids = sorted(await active_ids([*(s.get("employee_ids") or []), *COMPANY_WIDE_IDS]))
    for eid in notify_ids:
        if not eid:
            continue
        worst = (data.get("branches") or [{}])[0]
        msg = (
            f"{worst.get('branch','').upper()} at {worst.get('achievement_pct',0)}% for "
            f"{uae_now.strftime('%b')} — see Nishka heatmap"
            if worst else "Daily digest generated."
        )
        await db.notifications.insert_one({
            "id": str(uuid.uuid4()),
            "employee_id": eid,
            "type": "target_digest",
            "title": f"Target Digest · {uae_now.strftime('%d %b')}",
            "message": msg,
            "priority": "high" if worst and worst.get("tier") == "red" else "medium",
            "read": False,
            "created_at": datetime.utcnow().isoformat(),
            "meta": {"year": uae_now.year, "month": uae_now.month, "branch_count": len(data.get("branches", []))},
        })

    # Mark as sent
    await db.app_settings.update_one(
        {"key": _DIGEST_SETTINGS_KEY},
        {"$set": {"last_sent_date": uae_date, "last_sent_at": datetime.utcnow().isoformat(), "last_result": email_result}},
    )
    return {"sent": True, "date": uae_date, "email": email_result, "in_app_count": len(notify_ids)}


@router.post("/target-digest/test")
async def api_test_target_digest():
    """Send the digest now, bypassing the time check. Useful from the admin UI."""
    s = await get_target_digest_settings()
    uae_now = datetime.utcnow() + _UAE_OFFSET
    html, data = await _build_digest_html(uae_now.year, uae_now.month)
    subject = f"[Nishka Digest · TEST] Branch achievement — {uae_now.strftime('%d %b %Y')}"
    email_result = {"success": False, "reason": "no_recipients"}
    if s.get("recipients"):
        try:
            from routes.scheduled_reports import _send_email
            email_result = await _send_email(s["recipients"], subject, html)
        except Exception as e:
            email_result = {"success": False, "error": str(e)}
    return {"preview_html": html, "email": email_result, "branches": len(data.get("branches", []))}


# ==============================================================================
# WEEKLY DISCOUNT LEADERBOARD DIGEST
# Emails the top-N discounters once per week (Mon-Sun) with month-over-month
# delta for proactive margin protection. Uses the same scheduler loop +
# /api/scheduled_reports/_send_email helper as the target digest.
# ==============================================================================

_DISCOUNT_DIGEST_KEY = "discount_digest"


class DiscountDigestSettings(BaseModel):
    enabled: bool = False
    day_of_week: int = Field(0, ge=0, le=6, description="0=Mon, 6=Sun (UAE local)")
    hour_uae: int = Field(9, ge=0, le=23)
    minute_uae: int = Field(0, ge=0, le=59)
    top_n: int = Field(5, ge=1, le=25)
    min_invoices: int = Field(3, ge=1, le=100)
    recipients: List[str] = Field(default_factory=list)
    employee_ids: List[str] = Field(default_factory=list)


async def get_discount_digest_settings() -> dict:
    rec = await db.app_settings.find_one({"key": _DISCOUNT_DIGEST_KEY}, {"_id": 0})
    if not rec:
        return DiscountDigestSettings().dict()
    return {
        "enabled": bool(rec.get("enabled", False)),
        "day_of_week": int(rec.get("day_of_week", 0)),
        "hour_uae": int(rec.get("hour_uae", 9)),
        "minute_uae": int(rec.get("minute_uae", 0)),
        "top_n": int(rec.get("top_n", 5)),
        "min_invoices": int(rec.get("min_invoices", 3)),
        "recipients": list(rec.get("recipients") or []),
        "employee_ids": list(rec.get("employee_ids") or []),
        "last_sent_date": rec.get("last_sent_date"),
        "last_result": rec.get("last_result"),
    }


@router.get("/discount-digest/settings")
async def api_get_discount_digest_settings():
    return await get_discount_digest_settings()


@router.put("/discount-digest/settings")
async def api_put_discount_digest_settings(payload: DiscountDigestSettings):
    doc = payload.dict()
    await db.app_settings.update_one(
        {"key": _DISCOUNT_DIGEST_KEY},
        {"$set": {**doc, "key": _DISCOUNT_DIGEST_KEY, "updated_at": datetime.utcnow().isoformat()}},
        upsert=True,
    )
    return await get_discount_digest_settings()


async def _aggregate_discount_period(year: int, month: int, top_n: int, min_invoices: int) -> List[dict]:
    """Run the leaderboard aggregation for a single (year, month) window."""
    pipeline = [
        {"$match": {"year": int(year), "month": int(month)}},
        {"$group": {
            "_id": "$salesperson",
            "branches": {"$addToSet": "$branch"},
            "net_amount": {"$sum": "$net_amount"},
            "making_amt": {"$sum": "$making_amt"},
            "collected_making": {"$sum": "$collected_making"},
            "discount": {"$sum": "$discount"},
            "gold_gp": {"$sum": "$gold_gp"},
            "invoice_count": {"$sum": "$invoice_count"},
        }},
        {"$match": {"invoice_count": {"$gte": int(min_invoices)}}},
    ]
    rows = []
    async for r in db.gold_sales_salesperson_monthly.aggregate(pipeline):
        net = float(r.get("net_amount") or 0)
        m_amt = float(r.get("making_amt") or 0)
        c_mak = float(r.get("collected_making") or 0)
        disc = float(r.get("discount") or 0)
        gold_gp = float(r.get("gold_gp") or 0)
        rows.append({
            "salesperson": r["_id"],
            "branches": sorted(r.get("branches") or []),
            "net_amount": round(net, 2),
            "discount": round(disc, 2),
            "gp_percent": round((gold_gp / net) * 100, 2) if net else 0.0,
            "making_discount_pct": round(((m_amt - c_mak) / m_amt) * 100, 2) if m_amt else 0.0,
            "net_discount_pct": round((disc / net) * 100, 2) if net else 0.0,
            "invoice_count": int(r.get("invoice_count") or 0),
        })
    rows.sort(key=lambda x: x["discount"], reverse=True)
    return rows[:top_n]


def _prev_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


async def _build_discount_digest_html(top_n: int, min_invoices: int) -> tuple[str, dict]:
    """Build the HTML body + raw payload for the weekly discount digest."""
    uae_now = datetime.utcnow() + _UAE_OFFSET
    cur_y, cur_m = uae_now.year, uae_now.month
    prev_y, prev_m = _prev_month(cur_y, cur_m)

    cur_rows = await _aggregate_discount_period(cur_y, cur_m, top_n, min_invoices)
    prev_rows = await _aggregate_discount_period(prev_y, prev_m, top_n=1000, min_invoices=1)
    prev_by_sp = {r["salesperson"]: r for r in prev_rows}

    cur_label = datetime(cur_y, cur_m, 1).strftime("%B %Y")
    prev_label = datetime(prev_y, prev_m, 1).strftime("%b %Y")

    if not cur_rows:
        body = (
            f'<p style="font-family:Arial;color:#555">No discount data available for '
            f'{cur_label}. Upload the latest Gold Sales Excel to populate the leaderboard.</p>'
        )
        return body, {"current": [], "previous_month": prev_label}

    rows_html = []
    for i, r in enumerate(cur_rows):
        prev = prev_by_sp.get(r["salesperson"])
        if prev:
            delta = r["discount"] - prev["discount"]
            if delta > 0:
                delta_html = f'<span style="color:#DC2626;font-weight:700">▲ AED {int(abs(delta)):,}</span>'
            elif delta < 0:
                delta_html = f'<span style="color:#16A34A;font-weight:700">▼ AED {int(abs(delta)):,}</span>'
            else:
                delta_html = '<span style="color:#6B7280">flat</span>'
        else:
            delta_html = '<span style="color:#6B7280;font-style:italic">new</span>'

        mk_pct = r["making_discount_pct"]
        mk_color = "#DC2626" if mk_pct > 50 else ("#F59E0B" if mk_pct > 30 else "#16A34A")
        rows_html.append(
            f'<tr>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;font-weight:700;color:#8B1A3A">#{i+1}</td>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;font-weight:600">{r["salesperson"]}</td>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;font-size:11px;color:#6B7280">{", ".join(r["branches"])}</td>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;text-align:right;font-weight:700;color:#DC2626">AED {int(r["discount"]):,}</td>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;text-align:right">{delta_html}</td>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;text-align:right;font-weight:700;color:{mk_color}">{mk_pct:.1f}%</td>'
            f'<td style="padding:10px;border-bottom:1px solid #F0F0F0;text-align:right">{r["invoice_count"]}</td>'
            f'</tr>'
        )

    total_disc = sum(r["discount"] for r in cur_rows)
    html = f"""
<div style="font-family:Arial,Helvetica,sans-serif;color:#111827;max-width:780px">
  <div style="padding:18px 22px;background:linear-gradient(90deg,#92400E,#B45309);color:#fff;border-radius:12px 12px 0 0">
    <div style="font-size:11px;letter-spacing:2px;opacity:0.9">NISHKA ONE · WEEKLY DIGEST</div>
    <div style="font-size:22px;font-weight:700;margin-top:3px">Top {len(cur_rows)} Discounters · {cur_label}</div>
    <div style="font-size:13px;opacity:0.9;margin-top:2px">vs {prev_label} · AED {int(total_disc):,} given by top {len(cur_rows)}</div>
  </div>
  <table style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #E5E7EB;border-top:none;border-radius:0 0 12px 12px;overflow:hidden">
    <thead>
      <tr style="background:#FEF3C7;font-size:11px;color:#92400E;text-transform:uppercase;letter-spacing:0.5px">
        <th style="padding:10px;text-align:left">#</th>
        <th style="padding:10px;text-align:left">Salesperson</th>
        <th style="padding:10px;text-align:left">Branch</th>
        <th style="padding:10px;text-align:right">Discount AED</th>
        <th style="padding:10px;text-align:right">vs {prev_label}</th>
        <th style="padding:10px;text-align:right">Making Disc%</th>
        <th style="padding:10px;text-align:right">Invoices</th>
      </tr>
    </thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
  <p style="font-size:11px;color:#6B7280;margin-top:12px;text-align:center">
    Configure recipients & schedule in Admin → Notification Center · Generated {(datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')}
  </p>
</div>
"""
    return html, {"current": cur_rows, "previous_month": prev_label, "total_discount": total_disc}


async def _maybe_send_discount_digest() -> dict:
    """Idempotent weekly send: fires once per UAE week on configured day/hour."""
    s = await get_discount_digest_settings()
    if not s.get("enabled"):
        return {"skipped": "disabled"}
    uae_now = datetime.utcnow() + _UAE_OFFSET
    if uae_now.weekday() != int(s["day_of_week"]):
        return {"skipped": "wrong_day", "want": s["day_of_week"], "got": uae_now.weekday()}
    if uae_now.hour != int(s["hour_uae"]):
        return {"skipped": "wrong_hour"}
    if abs(uae_now.minute - int(s["minute_uae"])) > 5:
        return {"skipped": "wrong_minute"}
    uae_date = uae_now.strftime("%Y-%m-%d")
    if s.get("last_sent_date") == uae_date:
        return {"skipped": "already_sent", "date": uae_date}

    html, data = await _build_discount_digest_html(int(s["top_n"]), int(s["min_invoices"]))
    subject = f"[Nishka] Top Discounters — {uae_now.strftime('%d %b %Y')}"
    email_result = {"success": False, "reason": "no_recipients"}
    if s.get("recipients"):
        try:
            from routes.scheduled_reports import _send_email
            email_result = await _send_email(s["recipients"], subject, html)
        except Exception as e:
            email_result = {"success": False, "error": str(e)}

    # In-app notifications to leadership IDs
    for eid in (s.get("employee_ids") or []):
        if not eid:
            continue
        top = (data.get("current") or [{}])[0]
        msg = (
            f"{top.get('salesperson','—')} gave AED {int(top.get('discount',0)):,} this month — "
            f"see Discount Leaderboard"
            if top else "Weekly discount digest generated."
        )
        await db.notifications.insert_one({
            "id": str(uuid.uuid4()),
            "employee_id": eid,
            "type": "discount_digest",
            "title": f"Top Discounters · {uae_now.strftime('%d %b')}",
            "message": msg,
            "priority": "medium",
            "read": False,
            "created_at": datetime.utcnow().isoformat(),
            "meta": {"month": uae_now.month, "year": uae_now.year, "count": len(data.get("current", []))},
        })

    await db.app_settings.update_one(
        {"key": _DISCOUNT_DIGEST_KEY},
        {"$set": {"last_sent_date": uae_date, "last_sent_at": datetime.utcnow().isoformat(), "last_result": email_result}},
    )
    return {"sent": True, "date": uae_date, "email": email_result, "rows": len(data.get("current", []))}


@router.post("/discount-digest/test")
async def api_test_discount_digest():
    """Generate the digest HTML & optionally email it now, bypassing the time check."""
    s = await get_discount_digest_settings()
    html, data = await _build_discount_digest_html(int(s.get("top_n", 5)), int(s.get("min_invoices", 3)))
    subject = f"[Nishka · TEST] Top Discounters — {datetime.utcnow().strftime('%d %b %Y')}"
    email_result = {"success": False, "reason": "no_recipients"}
    if s.get("recipients"):
        try:
            from routes.scheduled_reports import _send_email
            email_result = await _send_email(s["recipients"], subject, html)
        except Exception as e:
            email_result = {"success": False, "error": str(e)}
    return {"preview_html": html, "email": email_result, "rows": len(data.get("current", [])), "previous_month": data.get("previous_month")}



# ==============================================================================
# GOLD SALES ANALYSIS (ad-hoc) — upload "Gold_Sales_Analysis" file and get
# per-branch × year Net Sale + GP% by purity (22K, 24K, 18K, 14K).
# ==============================================================================

_PURITY_RE = _re.compile(r"(\d+)\s*K", _re.IGNORECASE)


@router.post("/excel/analyze-gold-sales")
async def analyze_gold_sales(file: UploadFile = File(...), persist: bool = True):
    """Parse the 'Gold_Sales_Analysis' export and compute:
      - Net Sale (GOLD) by Branch × Year
      - GP % by Purity × Branch × Year (22K/24K/18K/14K)

    GP formula (from the workbook's FORMULA sheet):
        Making Profit = Collected Making Amount - Making Cost
        Stone Profit  = Stone Charge - Stone Cost
        GOLD GP       = Making Profit + Stone Profit
        GP %          = (GOLD GP / Net Amount) × 100

    Persists the aggregated rows to:
      - `gold_sales_net`  (branch × year)        upsert key: branch, year
      - `gold_sales_gp`   (branch × year × purity) upsert key: branch, year, purity

    And automatically evaluates GP Alerts against the configured thresholds.

    Set `persist=false` to run in preview mode without touching the DB.
    """
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
    except Exception as e:
        raise HTTPException(400, detail=f"Could not open Excel file: {e}")

    # Pick the sheet that holds transactional data (not the FORMULA sheet)
    target_sheet = None
    for sn in wb.sheetnames:
        snl = sn.lower()
        if "formula" in snl:
            continue
        if "sales" in snl or "analysis" in snl:
            target_sheet = sn
            break
    if not target_sheet:
        target_sheet = wb.sheetnames[0]
    ws = wb[target_sheet]

    # Detect column indices from header row (case-insensitive match)
    headers = {str(ws.cell(1, c).value or "").strip().lower(): c for c in range(1, ws.max_column + 1)}
    col_branch = headers.get("branch")
    col_date = headers.get("date")
    col_purity = headers.get("purity")
    col_net_amount = headers.get("net amount")
    col_making_amt = headers.get("making amt.") or headers.get("making amount")
    col_making_cost = headers.get("making cost")
    col_stone_charge = headers.get("stone charge")
    col_stone_cost = headers.get("stone cost")
    col_collected_making = headers.get("collected making amount")
    col_discount = headers.get("discount")
    col_salesperson = headers.get("sales person") or headers.get("salesperson")
    missing = [name for name, idx in [
        ("Branch", col_branch), ("Date", col_date), ("Purity", col_purity),
        ("Net Amount", col_net_amount), ("Making Cost", col_making_cost),
        ("Stone Charge", col_stone_charge), ("Stone Cost", col_stone_cost),
        ("Collected Making Amount", col_collected_making),
    ] if idx is None]
    if missing:
        raise HTTPException(400, detail=f"Missing columns: {missing}. Headers found: {list(headers.keys())[:15]}")

    # Aggregate — both annual (existing) AND monthly (for MoM trend)
    from collections import defaultdict
    net_by_by = defaultdict(float)
    purity_metrics = defaultdict(lambda: {
        "net": 0.0, "making_profit": 0.0, "stone_profit": 0.0, "gold_gp": 0.0,
        "making_amt": 0.0, "collected_making": 0.0, "discount": 0.0,
    })
    # Monthly buckets: (branch, year, month, purity) → metrics
    purity_monthly = defaultdict(lambda: {
        "net": 0.0, "making_profit": 0.0, "stone_profit": 0.0, "gold_gp": 0.0,
        "making_amt": 0.0, "collected_making": 0.0, "discount": 0.0,
    })
    # Salesperson buckets: (salesperson, branch, year, month) → discount metrics
    salesperson_monthly: dict = {}
    rows_processed = 0

    for r in range(2, ws.max_row + 1):
        branch = ws.cell(r, col_branch).value
        date_val = ws.cell(r, col_date).value
        if not branch or not date_val:
            continue
        try:
            year = date_val.year if hasattr(date_val, "year") else int(str(date_val)[:4])
            month = date_val.month if hasattr(date_val, "month") else int(str(date_val)[5:7])
        except Exception:
            continue
        net_amt = float(ws.cell(r, col_net_amount).value or 0)
        making_amt = float(ws.cell(r, col_making_amt).value or 0) if col_making_amt else 0.0
        making_cost = float(ws.cell(r, col_making_cost).value or 0)
        stone_charge = float(ws.cell(r, col_stone_charge).value or 0)
        stone_cost = float(ws.cell(r, col_stone_cost).value or 0)
        collected_making = float(ws.cell(r, col_collected_making).value or 0)
        discount = float(ws.cell(r, col_discount).value or 0) if col_discount else 0.0
        purity = ws.cell(r, col_purity).value

        making_profit = collected_making - making_cost
        stone_profit = stone_charge - stone_cost
        gold_gp = making_profit + stone_profit

        branch_u = str(branch).upper().strip()
        net_by_by[(branch_u, year)] += net_amt
        if purity:
            m = _PURITY_RE.search(str(purity).upper())
            if m:
                pk = f"{m.group(1)}K"
                key = (branch_u, year, pk)
                purity_metrics[key]["net"] += net_amt
                purity_metrics[key]["making_profit"] += making_profit
                purity_metrics[key]["stone_profit"] += stone_profit
                purity_metrics[key]["gold_gp"] += gold_gp
                purity_metrics[key]["making_amt"] += making_amt
                purity_metrics[key]["collected_making"] += collected_making
                purity_metrics[key]["discount"] += discount
                mkey = (branch_u, year, month, pk)
                purity_monthly[mkey]["net"] += net_amt
                purity_monthly[mkey]["making_profit"] += making_profit
                purity_monthly[mkey]["stone_profit"] += stone_profit
                purity_monthly[mkey]["gold_gp"] += gold_gp
                purity_monthly[mkey]["making_amt"] += making_amt
                purity_monthly[mkey]["collected_making"] += collected_making
                purity_monthly[mkey]["discount"] += discount

        # Salesperson aggregation (regardless of purity match)
        if col_salesperson:
            sp = ws.cell(r, col_salesperson).value
            if sp:
                sp_name = str(sp).strip()
                spk = (sp_name, branch_u, year, month)
                if spk not in salesperson_monthly:
                    salesperson_monthly[spk] = {
                        "net": 0.0, "making_amt": 0.0, "collected_making": 0.0,
                        "discount": 0.0, "gold_gp": 0.0, "rows": 0,
                    }
                sm = salesperson_monthly[spk]
                sm["net"] += net_amt
                sm["making_amt"] += making_amt
                sm["collected_making"] += collected_making
                sm["discount"] += discount
                sm["gold_gp"] += (collected_making - making_cost) + (stone_charge - stone_cost)
                sm["rows"] += 1
        rows_processed += 1

    # Shape output
    branches = sorted({k[0] for k in net_by_by.keys()})
    years = sorted({k[1] for k in net_by_by.keys()})

    net_sale_out = []
    for b in branches:
        row = {"branch": b, "total": 0.0}
        for y in years:
            v = round(float(net_by_by.get((b, y), 0)), 2)
            row[f"net_{y}"] = v
            row["total"] = round(row["total"] + v, 2)
        net_sale_out.append(row)

    gp_out = []
    for b in branches:
        for y in years:
            for pk in ("22K", "24K", "18K", "14K"):
                m = purity_metrics.get((b, y, pk))
                if not m or m["net"] == 0:
                    continue
                gp_pct = round((m["gold_gp"] / m["net"]) * 100, 2)
                making_disc_pct = (
                    round(((m["making_amt"] - m["collected_making"]) / m["making_amt"]) * 100, 2)
                    if m["making_amt"] else 0.0
                )
                net_disc_pct = round((m["discount"] / m["net"]) * 100, 2) if m["net"] else 0.0
                gp_out.append({
                    "branch": b, "year": y, "purity": pk,
                    "net_amount": round(m["net"], 2),
                    "making_amt": round(m["making_amt"], 2),
                    "collected_making": round(m["collected_making"], 2),
                    "making_profit": round(m["making_profit"], 2),
                    "stone_profit": round(m["stone_profit"], 2),
                    "gold_gp": round(m["gold_gp"], 2),
                    "gp_percent": gp_pct,
                    "discount": round(m["discount"], 2),
                    "making_discount_pct": making_disc_pct,
                    "net_discount_pct": net_disc_pct,
                })

    # Persist to MongoDB
    persisted = {"net_rows": 0, "gp_rows": 0}
    alerts: List[dict] = []
    if persist and (net_sale_out or gp_out):
        from pymongo import UpdateOne
        now_iso = datetime.utcnow().isoformat()

        net_ops = []
        for b in branches:
            for y in years:
                amt = float(net_by_by.get((b, y), 0))
                net_ops.append(UpdateOne(
                    {"branch": b, "year": y},
                    {"$set": {"branch": b, "year": y, "net_amount": round(amt, 2),
                              "source_file": file.filename, "updated_at": now_iso}},
                    upsert=True,
                ))
        gp_ops = []
        for row in gp_out:
            gp_ops.append(UpdateOne(
                {"branch": row["branch"], "year": row["year"], "purity": row["purity"]},
                {"$set": {**row, "source_file": file.filename, "updated_at": now_iso}},
                upsert=True,
            ))
        # Monthly GP rows for MoM trend analysis
        monthly_ops = []
        for (b, y, mo, pk), m in purity_monthly.items():
            if m["net"] == 0:
                continue
            gp_pct = round((m["gold_gp"] / m["net"]) * 100, 2)
            making_disc_pct = (
                round(((m["making_amt"] - m["collected_making"]) / m["making_amt"]) * 100, 2)
                if m["making_amt"] else 0.0
            )
            net_disc_pct = round((m["discount"] / m["net"]) * 100, 2) if m["net"] else 0.0
            monthly_ops.append(UpdateOne(
                {"branch": b, "year": y, "month": mo, "purity": pk},
                {"$set": {
                    "branch": b, "year": y, "month": mo, "purity": pk,
                    "net_amount": round(m["net"], 2),
                    "making_amt": round(m["making_amt"], 2),
                    "collected_making": round(m["collected_making"], 2),
                    "making_profit": round(m["making_profit"], 2),
                    "stone_profit": round(m["stone_profit"], 2),
                    "gold_gp": round(m["gold_gp"], 2),
                    "gp_percent": gp_pct,
                    "discount": round(m["discount"], 2),
                    "making_discount_pct": making_disc_pct,
                    "net_discount_pct": net_disc_pct,
                    "source_file": file.filename, "updated_at": now_iso,
                }},
                upsert=True,
            ))
        try:
            if net_ops:
                res = await db.gold_sales_net.bulk_write(net_ops, ordered=False)
                persisted["net_rows"] = (res.upserted_count or 0) + (res.modified_count or 0) + (res.matched_count or 0)
            if gp_ops:
                res = await db.gold_sales_gp.bulk_write(gp_ops, ordered=False)
                persisted["gp_rows"] = (res.upserted_count or 0) + (res.modified_count or 0) + (res.matched_count or 0)
            if monthly_ops:
                res = await db.gold_sales_gp_monthly.bulk_write(monthly_ops, ordered=False)
                persisted["monthly_rows"] = (res.upserted_count or 0) + (res.modified_count or 0) + (res.matched_count or 0)

            # Salesperson × month rollup — used by the discount leaderboard
            sp_ops = []
            for (sp_name, b, y, mo), sm in salesperson_monthly.items():
                if sm["net"] == 0 and sm["making_amt"] == 0:
                    continue
                making_disc_pct = (
                    round(((sm["making_amt"] - sm["collected_making"]) / sm["making_amt"]) * 100, 2)
                    if sm["making_amt"] else 0.0
                )
                net_disc_pct = round((sm["discount"] / sm["net"]) * 100, 2) if sm["net"] else 0.0
                gp_pct = round((sm["gold_gp"] / sm["net"]) * 100, 2) if sm["net"] else 0.0
                sp_ops.append(UpdateOne(
                    {"salesperson": sp_name, "branch": b, "year": y, "month": mo},
                    {"$set": {
                        "salesperson": sp_name, "branch": b, "year": y, "month": mo,
                        "net_amount": round(sm["net"], 2),
                        "making_amt": round(sm["making_amt"], 2),
                        "collected_making": round(sm["collected_making"], 2),
                        "discount": round(sm["discount"], 2),
                        "gold_gp": round(sm["gold_gp"], 2),
                        "gp_percent": gp_pct,
                        "making_discount_pct": making_disc_pct,
                        "net_discount_pct": net_disc_pct,
                        "invoice_count": int(sm["rows"]),
                        "source_file": file.filename, "updated_at": now_iso,
                    }},
                    upsert=True,
                ))
            if sp_ops:
                res = await db.gold_sales_salesperson_monthly.bulk_write(sp_ops, ordered=False)
                persisted["salesperson_rows"] = (res.upserted_count or 0) + (res.modified_count or 0) + (res.matched_count or 0)
        except Exception as e:
            logger.error("gold sales persist failed: %s", e)

        # Evaluate alerts right after persistence so violations show up immediately
        try:
            alerts = await _evaluate_gp_alerts(trigger=f"upload:{file.filename}")
        except Exception as e:
            logger.error("gp alert eval failed: %s", e)

    return {
        "rows_processed": rows_processed,
        "sheet": target_sheet,
        "formula": "GOLD GP = (Collected Making Amount - Making Cost) + (Stone Charge - Stone Cost)",
        "branches": branches,
        "years": years,
        "net_sale_by_branch_year": net_sale_out,
        "gp_percent_by_purity": gp_out,
        "persisted": persisted,
        "alerts_triggered": len(alerts),
        "alerts": alerts[:10],
    }


# pt.628 — Permission Center line 'Leadership Reports': gold sales analysis and the discount leaderboard (only the phone app's
# Leadership screens read these; Super Admin / 007 until a role or a person is ticked)
from fastapi import Depends
from helpers.module_gate import gate as _module_gate
_leadership_gate = _module_gate("leadership_reports", "Leadership Reports")


@router.get("/gold-sales/net", dependencies=[Depends(_leadership_gate)])
async def get_gold_sales_net(year: Optional[int] = None, branch: Optional[str] = None):
    """Stored Net Sale (Gold) rows by branch × year."""
    q: dict = {}
    if year is not None: q["year"] = year
    if branch: q["branch"] = branch.upper().strip()
    out = []
    async for r in db.gold_sales_net.find(q, {"_id": 0}).sort([("branch", 1), ("year", 1)]):
        out.append(r)
    return {"count": len(out), "rows": out}


@router.get("/gold-sales/gp", dependencies=[Depends(_leadership_gate)])
async def get_gold_sales_gp(
    year: Optional[int] = None, branch: Optional[str] = None, purity: Optional[str] = None
):
    """Stored GP % rows by branch × year × purity."""
    q: dict = {}
    if year is not None: q["year"] = year
    if branch: q["branch"] = branch.upper().strip()
    if purity: q["purity"] = purity.upper().strip()
    out = []
    async for r in db.gold_sales_gp.find(q, {"_id": 0}).sort([("branch", 1), ("year", 1), ("purity", 1)]):
        out.append(r)
    return {"count": len(out), "rows": out}


# ==============================================================================
# SALESPERSON DISCOUNT LEADERBOARD — surfaces top discounters from gold sales
# ==============================================================================

@router.get("/reports/salesperson-discounts", dependencies=[Depends(_leadership_gate)])
async def get_salesperson_discount_leaderboard(
    year: Optional[int] = None,
    month: Optional[int] = None,
    branch: Optional[str] = None,
    sort_by: str = "discount",
    limit: int = 50,
    min_invoices: int = 1,
):
    """Leaderboard of salespeople aggregated from `gold_sales_salesperson_monthly`.

    Aggregates total discount AED, weighted-avg making_discount_pct & net_discount_pct
    across the requested window. Top-discounter list helps leadership identify margin
    leakage attributable to specific salespeople.

    Query params:
      - year, month, branch: optional filters (month requires year)
      - sort_by: one of `discount` (default), `making_disc_pct`, `net_disc_pct`,
        `net_amount`, `gp_percent`
      - limit: cap rows returned
      - min_invoices: drop salespeople below this many invoices in the window
    """
    q: dict = {}
    if year is not None:
        q["year"] = int(year)
    if month is not None:
        q["month"] = int(month)
    if branch:
        q["branch"] = branch.upper().strip()

    pipeline = [
        {"$match": q},
        {"$group": {
            "_id": "$salesperson",
            "branches": {"$addToSet": "$branch"},
            "net_amount": {"$sum": "$net_amount"},
            "making_amt": {"$sum": "$making_amt"},
            "collected_making": {"$sum": "$collected_making"},
            "discount": {"$sum": "$discount"},
            "gold_gp": {"$sum": "$gold_gp"},
            "invoice_count": {"$sum": "$invoice_count"},
            "months_active": {"$sum": 1},
        }},
        {"$match": {"invoice_count": {"$gte": int(min_invoices)}}},
    ]

    rows = []
    async for r in db.gold_sales_salesperson_monthly.aggregate(pipeline):
        net = float(r.get("net_amount") or 0)
        making_amt = float(r.get("making_amt") or 0)
        collected_making = float(r.get("collected_making") or 0)
        discount = float(r.get("discount") or 0)
        gold_gp = float(r.get("gold_gp") or 0)
        making_disc_pct = (
            round(((making_amt - collected_making) / making_amt) * 100, 2)
            if making_amt else 0.0
        )
        net_disc_pct = round((discount / net) * 100, 2) if net else 0.0
        gp_pct = round((gold_gp / net) * 100, 2) if net else 0.0
        rows.append({
            "salesperson": r["_id"],
            "branches": sorted(r.get("branches") or []),
            "net_amount": round(net, 2),
            "making_amt": round(making_amt, 2),
            "collected_making": round(collected_making, 2),
            "discount": round(discount, 2),
            "gold_gp": round(gold_gp, 2),
            "gp_percent": gp_pct,
            "making_discount_pct": making_disc_pct,
            "net_discount_pct": net_disc_pct,
            "invoice_count": int(r.get("invoice_count") or 0),
            "months_active": int(r.get("months_active") or 0),
        })

    sort_map = {
        "discount": "discount",
        "making_disc_pct": "making_discount_pct",
        "net_disc_pct": "net_discount_pct",
        "net_amount": "net_amount",
        "gp_percent": "gp_percent",
    }
    sort_key = sort_map.get(sort_by, "discount")
    # gp_percent ascending (worst first), everything else descending (highest first)
    reverse = sort_key != "gp_percent"
    rows.sort(key=lambda x: x.get(sort_key, 0), reverse=reverse)

    # Aggregate window summary for the page header
    total_discount = round(sum(r["discount"] for r in rows), 2)
    total_net = round(sum(r["net_amount"] for r in rows), 2)
    total_making = round(sum(r["making_amt"] for r in rows), 2)
    total_collected_making = round(sum(r["collected_making"] for r in rows), 2)
    summary = {
        "total_discount": total_discount,
        "total_net_amount": total_net,
        "weighted_making_discount_pct": (
            round(((total_making - total_collected_making) / total_making) * 100, 2)
            if total_making else 0.0
        ),
        "weighted_net_discount_pct": (
            round((total_discount / total_net) * 100, 2) if total_net else 0.0
        ),
        "salesperson_count": len(rows),
    }

    return {
        "filters": {"year": year, "month": month, "branch": branch,
                     "sort_by": sort_by, "limit": int(limit), "min_invoices": int(min_invoices)},
        "summary": summary,
        "count": min(len(rows), int(limit)),
        "rows": rows[: int(limit)],
    }


@router.get("/reports/salesperson-discounts/{salesperson}/trend", dependencies=[Depends(_leadership_gate)])
async def get_salesperson_discount_trend(
    salesperson: str,
    year: Optional[int] = None,
    branch: Optional[str] = None,
):
    """Monthly time-series for a single salesperson — powers the drill-down chart."""
    q: dict = {"salesperson": salesperson}
    if year is not None:
        q["year"] = int(year)
    if branch:
        q["branch"] = branch.upper().strip()
    out = []
    async for r in db.gold_sales_salesperson_monthly.find(
        q, {"_id": 0}
    ).sort([("year", 1), ("month", 1), ("branch", 1)]):
        out.append(r)
    return {"salesperson": salesperson, "count": len(out), "rows": out}


# ==============================================================================
# GP ALERT SYSTEM — configurable floor per purity, auto-evaluates on upload
# ==============================================================================

_GP_ALERT_SETTINGS_KEY = "gp_alert"


class GPAlertSettings(BaseModel):
    enabled: bool = True
    # Minimum acceptable GP% per purity. Anything below triggers an alert.
    floors: dict = Field(default_factory=lambda: {"22K": 2.0, "24K": 0.5, "18K": 5.0, "14K": 5.0})
    # If GP% exceeds this, it's flagged as "suspiciously high" (likely data error)
    ceiling_pct: float = 60.0
    # Discount ceilings (%). Set 0 to disable. When making_discount_pct or
    # net_discount_pct exceeds these, branch×month alerts fire alongside GP alerts.
    making_discount_ceiling_pct: float = 0
    net_discount_ceiling_pct: float = 0
    notify_employee_ids: List[str] = Field(default_factory=list)
    recipients: List[str] = Field(default_factory=list)
    # Only alert for the latest year unless override
    years_to_check: Optional[List[int]] = None


async def get_gp_alert_settings() -> dict:
    rec = await db.app_settings.find_one({"key": _GP_ALERT_SETTINGS_KEY}, {"_id": 0})
    if not rec:
        return GPAlertSettings().dict()
    return {
        "enabled": bool(rec.get("enabled", True)),
        "floors": rec.get("floors") or {"22K": 2.0, "24K": 0.5, "18K": 5.0, "14K": 5.0},
        "ceiling_pct": float(rec.get("ceiling_pct", 60.0)),
        "making_discount_ceiling_pct": float(rec.get("making_discount_ceiling_pct", 0) or 0),
        "net_discount_ceiling_pct": float(rec.get("net_discount_ceiling_pct", 0) or 0),
        "notify_employee_ids": list(rec.get("notify_employee_ids") or []),
        "recipients": list(rec.get("recipients") or []),
        "years_to_check": rec.get("years_to_check"),
        "last_evaluated_at": rec.get("last_evaluated_at"),
        "last_alert_count": rec.get("last_alert_count"),
    }


@router.get("/gp-alerts/settings")
async def api_get_gp_alert_settings():
    return await get_gp_alert_settings()


@router.put("/gp-alerts/settings")
async def api_put_gp_alert_settings(payload: GPAlertSettings):
    doc = payload.dict()
    # Guard: only official @nishkajewellery.com addresses (invalid domains bounce).
    doc["recipients"] = _official_recipients(doc.get("recipients"))
    await db.app_settings.update_one(
        {"key": _GP_ALERT_SETTINGS_KEY},
        {"$set": {**doc, "key": _GP_ALERT_SETTINGS_KEY, "updated_at": datetime.utcnow().isoformat()}},
        upsert=True,
    )
    return await get_gp_alert_settings()


async def _evaluate_gp_alerts(trigger: str = "manual") -> List[dict]:
    """Compare stored gold_sales_gp rows against configured floors/ceiling
    and persist any violations to `gp_alerts`. Also fires in-app notifications
    for the configured employees. Enriches each violation with a MoM trend
    computed from `gold_sales_gp_monthly` — shows whether the GP% is rising,
    steady, or deteriorating vs the previous month for the same branch × purity.

    Also evaluates two discount-based alerts at the branch×month level:
      - making_discount_pct > making_discount_ceiling_pct
      - net_discount_pct > net_discount_ceiling_pct
    """
    s = await get_gp_alert_settings()
    if not s.get("enabled"):
        return []
    floors = s.get("floors") or {}
    ceiling = float(s.get("ceiling_pct") or 60.0)
    making_disc_ceiling = float(s.get("making_discount_ceiling_pct") or 0)
    net_disc_ceiling = float(s.get("net_discount_ceiling_pct") or 0)
    years_filter = s.get("years_to_check") or None

    q: dict = {}
    if years_filter:
        q["year"] = {"$in": years_filter}

    violations: List[dict] = []
    async for row in db.gold_sales_gp.find(q, {"_id": 0}):
        purity = row.get("purity")
        gp = float(row.get("gp_percent") or 0)
        floor = float(floors.get(purity, 0))
        problem = None
        if gp < floor:
            problem = "below_floor"
        elif gp > ceiling:
            problem = "above_ceiling"
        if not problem:
            continue

        # MoM enrichment — find the latest two monthly buckets for this branch × purity
        mom_delta: Optional[float] = None
        mom_note = ""
        latest_two: List[dict] = []
        async for m in db.gold_sales_gp_monthly.find(
            {"branch": row["branch"], "purity": purity},
            {"_id": 0, "year": 1, "month": 1, "gp_percent": 1},
        ).sort([("year", -1), ("month", -1)]).limit(2):
            latest_two.append(m)
        if len(latest_two) == 2:
            current = latest_two[0]
            prev = latest_two[1]
            mom_delta = round(float(current["gp_percent"]) - float(prev["gp_percent"]), 2)
            arrow = "↓" if mom_delta < 0 else ("↑" if mom_delta > 0 else "→")
            mom_note = f"{arrow} {abs(mom_delta)}pts MoM (prev {prev['gp_percent']}%)"

        violations.append({
            "id": str(uuid.uuid4()),
            "branch": row["branch"], "year": row["year"], "purity": purity,
            "gp_percent": gp, "net_amount": row.get("net_amount", 0),
            "gold_gp": row.get("gold_gp", 0),
            "threshold": floor if problem == "below_floor" else ceiling,
            "problem": problem,
            "mom_delta_pts": mom_delta,
            "mom_note": mom_note,
            "trigger": trigger,
            "created_at": datetime.utcnow().isoformat(),
            "resolved": False,
        })

    # Discount alerts — branch×month aggregate. Triggers when making_discount_pct or
    # net_discount_pct exceeds configured ceilings. Stored as gp_alerts with purity='ALL'.
    if making_disc_ceiling > 0 or net_disc_ceiling > 0:
        bm: dict = {}
        async for r in db.gold_sales_gp_monthly.find(q, {"_id": 0}):
            k = (r.get("branch"), r.get("year"), r.get("month"))
            if k not in bm:
                bm[k] = {"net": 0.0, "making": 0.0, "collected": 0.0, "discount": 0.0}
            bm[k]["net"] += float(r.get("net_amount") or 0)
            bm[k]["making"] += float(r.get("making_amt") or 0)
            bm[k]["collected"] += float(r.get("collected_making") or 0)
            bm[k]["discount"] += float(r.get("discount") or 0)
        for (b, y, mo), v in bm.items():
            if not v["net"]:
                continue
            mak_pct = ((v["making"] - v["collected"]) / v["making"] * 100) if v["making"] else 0
            net_pct = (v["discount"] / v["net"] * 100) if v["net"] else 0
            if making_disc_ceiling > 0 and mak_pct > making_disc_ceiling:
                violations.append({
                    "id": str(uuid.uuid4()), "branch": b, "year": y, "month": mo,
                    "purity": "ALL",
                    "gp_percent": round(mak_pct, 2),
                    "net_amount": round(v["net"], 2),
                    "gold_gp": round(v["discount"], 2),
                    "threshold": making_disc_ceiling,
                    "problem": "making_discount_high",
                    "trigger": trigger, "mom_delta_pts": None, "mom_note": "",
                    "created_at": datetime.utcnow().isoformat(),
                    "resolved": False,
                })
            if net_disc_ceiling > 0 and net_pct > net_disc_ceiling:
                violations.append({
                    "id": str(uuid.uuid4()), "branch": b, "year": y, "month": mo,
                    "purity": "ALL",
                    "gp_percent": round(net_pct, 2),
                    "net_amount": round(v["net"], 2),
                    "gold_gp": round(v["discount"], 2),
                    "threshold": net_disc_ceiling,
                    "problem": "net_discount_high",
                    "trigger": trigger, "mom_delta_pts": None, "mom_note": "",
                    "created_at": datetime.utcnow().isoformat(),
                    "resolved": False,
                })

    if violations:
        # Idempotent: clear prior UNRESOLVED alerts for the branch/year/purity combos
        # we're about to write, then insert the current batch. Keeps resolved history intact.
        keys = [
            {"branch": v["branch"], "year": v["year"], "purity": v["purity"], "resolved": False}
            for v in violations
        ]
        await db.gp_alerts.delete_many({"$or": keys})
        await db.gp_alerts.insert_many([dict(v) for v in violations])
        now_iso = datetime.utcnow().isoformat()
        branch_summary: dict = {}
        for v in violations:
            branch_summary.setdefault(v["branch"], []).append(v)
        # pt.291 — each store's GP alert → that store's Director + Manager (Branch Management)
        # + the company-wide trio (001 · 002 · 007) + configured ids. No role fan-out.
        from helpers.alert_routing import active_ids, store_team_ids, COMPANY_WIDE_IDS
        global_ids = await active_ids([*(s.get("notify_employee_ids") or []), *COMPANY_WIDE_IDS])
        for b, vs in branch_summary.items():
            for nid in sorted(global_ids | await store_team_ids(b)):
                worst = min(vs, key=lambda x: x["gp_percent"])
                mom_suffix = f" — {worst.get('mom_note')}" if worst.get("mom_note") else ""
                msg = (
                    f"{b} has {len(vs)} GP alert(s). Worst: {worst['purity']} at {worst['gp_percent']}% "
                    f"(floor {worst['threshold']}%){mom_suffix}."
                )
                await db.notifications.insert_one({
                    "id": str(uuid.uuid4()),
                    "employee_id": nid,
                    "type": "gp_alert",
                    "title": f"GP Alert · {b}",
                    "message": msg,
                    "priority": "high",
                    "read": False,
                    "created_at": now_iso,
                    "meta": {"branch": b, "count": len(vs), "trigger": trigger, "worst": worst.get("mom_delta_pts")},
                })

    await db.app_settings.update_one(
        {"key": _GP_ALERT_SETTINGS_KEY},
        {"$set": {"last_evaluated_at": datetime.utcnow().isoformat(), "last_alert_count": len(violations)}},
    )
    return violations


@router.post("/gp-alerts/evaluate")
async def api_evaluate_gp_alerts():
    """Run GP alert evaluation now (manual trigger from admin UI)."""
    alerts = await _evaluate_gp_alerts(trigger="manual")
    return {"count": len(alerts), "alerts": alerts}


@router.get("/gp-alerts")
async def list_gp_alerts(
    request: Request,
    resolved: bool = False,
    limit: int = 100,
    employee_id: Optional[str] = None,
):
    """List recent GP alerts (unresolved by default).

    When `employee_id` is supplied, the result is automatically scoped to the
    branches that user is allowed to see (directors / managers / cluster_directors).
    SuperAdmin / COO / MD / Chairman bypass the scope.

    Always filters out non-real-branch entries (legacy test data, product codes
    accidentally stored as branches, etc.) — controlled by `_KNOWN_BRANCHES`.
    """
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch

    # pt.400 — Permission Center decides: Profit Warnings / GP alerts need the `profit_warnings` module
    from helpers.session_auth import current_actor as _cur
    from helpers.permissions import verify_permission as _rbac_ok
    _eid = str(((_cur(request) or {}).get("employee_id")) or employee_id or "")
    if _eid and not await _rbac_ok(_eid, "profit_warnings", "view") and not await _rbac_ok(_eid, "leadership_reports", "view"):   # pt.628 — or the Leadership Reports line
        raise HTTPException(status_code=403, detail="Profit Warnings is not enabled for you (Permission Center)")

    # Real Nishka branches — anything else is considered stale / test data and hidden.
    # pt.446 — read from Branch Management (active stores) so a new store needs no code change.
    _KNOWN_BRANCHES = {normalize_branch(m.get("value") or "") async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1})}
    _KNOWN_BRANCHES.discard("")
    _KNOWN_BRANCHES.discard("HO")
    if not _KNOWN_BRANCHES:
        _KNOWN_BRANCHES = {"BARSHA", "HAMDAN", "KARAMA", "MUSAFFAH", "SAFARI MALL"}

    q: dict = {"resolved": resolved}
    out = []
    async for r in db.gp_alerts.find(q, {"_id": 0}).sort("created_at", -1).limit(max(1, min(limit * 3, 1500))):
        b = normalize_branch(r.get("branch"))
        if b not in _KNOWN_BRANCHES:
            continue
        out.append(r)
        if len(out) >= limit:
            break
    # Apply branch scope after fetch (gp_alerts.branch values vary in casing —
    # normalize on both sides). Keeps DB query simple while supporting fuzzy match.
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_set = set(allowed)
            out = [a for a in out if normalize_branch(a.get("branch")) in allowed_set]
    return {"count": len(out), "alerts": out}


@router.post("/gp-alerts/{alert_id}/resolve")
async def resolve_gp_alert(alert_id: str):
    res = await db.gp_alerts.update_one(
        {"id": alert_id}, {"$set": {"resolved": True, "resolved_at": datetime.utcnow().isoformat()}}
    )
    if not res.matched_count:
        raise HTTPException(404, detail="Alert not found")
    return {"resolved": True, "id": alert_id}


@router.get("/gp-alerts/trend")
async def gp_trend(months: int = 6):
    """Return the last N months of aggregate GP% per branch for sparkline rendering.

    Primary source: `gold_sales_gp_monthly` (populated by /excel/analyze-gold-sales).
    Fallback: `sales_invoices` aggregated by (branch, YYYY-MM) using the centralized
    `SAFE_GP_EXPR`. This ensures EVERY branch with sales data gets a trend, even
    when historical Gold Sales Excel uploads are missing.
    """
    months = max(1, min(int(months or 6), 24))
    uae_now = datetime.utcnow() + _UAE_OFFSET
    # Build the window [today - (months-1) .. today]
    cur = datetime(uae_now.year, uae_now.month, 1)
    window = []
    y, m = cur.year, cur.month
    for _ in range(months):
        window.insert(0, (y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    # Pull all docs in range
    y_lo, m_lo = window[0]
    y_hi, m_hi = window[-1]
    docs = [d async for d in db.gold_sales_gp_monthly.find({
        "$or": [
            {"year": {"$gt": y_lo, "$lt": y_hi}},
            {"year": y_lo, "month": {"$gte": m_lo}},
            {"year": y_hi, "month": {"$lte": m_hi}},
        ] if y_lo != y_hi else [{"year": y_lo, "month": {"$gte": m_lo, "$lte": m_hi}}],
    }, {"_id": 0})]

    # Aggregate per (branch, year, month) from primary source
    agg: dict = {}  # (branch_key, y, m) -> {net, gp}
    for d in docs:
        b = str(d.get("branch") or "").upper()
        yy = int(d.get("year") or 0)
        mo = int(d.get("month") or 0)
        net = float(d.get("net_amount") or 0)
        gp = float(d.get("gold_gp") or 0)
        k = (b, yy, mo)
        if k not in agg:
            agg[k] = {"net": 0.0, "gp": 0.0}
        agg[k]["net"] += net
        agg[k]["gp"] += gp

    # ── Fallback: aggregate from `sales_invoices` using centralized safe-GP expr ──
    # Compute the same (branch, year, month) → GP%, then fill gaps for branches
    # that don't have ≥2 months of data in the primary collection.
    date_from_str = f"{y_lo:04d}-{m_lo:02d}-01"
    # last day of (y_hi, m_hi)
    if m_hi == 12:
        ny, nm = y_hi + 1, 1
    else:
        ny, nm = y_hi, m_hi + 1
    last_day = (datetime(ny, nm, 1) - timedelta(days=1)).day
    date_to_str = f"{y_hi:04d}-{m_hi:02d}-{last_day:02d}"

    fallback_pipeline = [
        {"$match": {"date": {"$gte": date_from_str, "$lte": date_to_str}}},
        {"$project": {
            "branch": {"$toUpper": {"$ifNull": ["$branch", ""]}},
            "ym": {"$substr": ["$date", 0, 7]},  # YYYY-MM
            "net": {"$ifNull": ["$sales_amount", 0]},
            "gp": _SAFE_GP_EXPR,
        }},
        {"$group": {
            "_id": {"branch": "$branch", "ym": "$ym"},
            "net": {"$sum": "$net"},
            "gp": {"$sum": "$gp"},
        }},
    ]
    fb_agg: dict = {}
    try:
        async for r in db.sales_invoices.aggregate(fallback_pipeline):
            b = r["_id"]["branch"]
            ym = r["_id"]["ym"] or ""
            if len(ym) < 7 or not b:
                continue
            yy = int(ym[:4])
            mo = int(ym[5:7])
            fb_agg[(b, yy, mo)] = {"net": float(r["net"] or 0), "gp": float(r["gp"] or 0)}
    except Exception as _e:
        logger.warning(f"gp-alerts/trend fallback aggregation failed: {_e}")

    # Build the per-branch GP% map. Branches in either source are included.
    branches: dict = {}
    primary_branches = {b for (b, _y, _m) in agg.keys()}
    # Determine which branches need fallback (< 2 non-null months in primary)
    primary_month_count: dict = {}
    for (b, y, mo), v in agg.items():
        if v["net"]:
            primary_month_count[b] = primary_month_count.get(b, 0) + 1

    all_branches = primary_branches | {b for (b, _y, _m) in fb_agg.keys()}
    for b in all_branches:
        use_fallback = primary_month_count.get(b, 0) < 2
        for (y, mo) in window:
            if use_fallback:
                v = fb_agg.get((b, y, mo))
            else:
                v = agg.get((b, y, mo))
                # Backfill a single missing month with the fallback so the line connects
                if (not v or not v["net"]) and (b, y, mo) in fb_agg:
                    v = fb_agg.get((b, y, mo))
            branches.setdefault(b, {})[(y, mo)] = (v["gp"] / v["net"] * 100) if (v and v["net"]) else None

    # Render a list per branch in the fixed window order (missing months → null)
    out = {}
    for b, map_ in branches.items():
        out[b] = [
            {"year": y, "month": m, "pct": round(map_.get((y, m)), 2) if map_.get((y, m)) is not None else None}
            for (y, m) in window
        ]
    return {"months": months, "window": [{"year": y, "month": m} for (y, m) in window], "branches": out}




@router.get("/gp-alerts/trend/branch/{branch}")
async def gp_trend_branch(branch: str, months: int = 12):
    """Per-purity monthly GP% series for a single branch (12-month window).

    Returns:
      {
        "branch": "BARSHA",
        "window": [{year, month, label}, ...],
        "purities": {"22K": [{"label": "Jan 2026", "pct": 5.4, "net": 1.2M, "gp": 64800}, ...], ...},
        "overall": [...],
        "floors": {"22K": 2.0, ...},
        "ceiling": 60.0
      }
    """
    months = max(3, min(int(months or 12), 24))
    uae_now = datetime.utcnow() + _UAE_OFFSET
    cur_y, cur_m = uae_now.year, uae_now.month
    window = []
    y, m = cur_y, cur_m
    for _ in range(months):
        window.insert(0, (y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    y_lo, m_lo = window[0]
    y_hi, m_hi = window[-1]
    match_or = (
        [{"year": y_lo, "month": {"$gte": m_lo, "$lte": m_hi}}]
        if y_lo == y_hi
        else [
            {"year": {"$gt": y_lo, "$lt": y_hi}},
            {"year": y_lo, "month": {"$gte": m_lo}},
            {"year": y_hi, "month": {"$lte": m_hi}},
        ]
    )
    docs = [d async for d in db.gold_sales_gp_monthly.find(
        {"branch": branch.upper(), "$or": match_or},
        {"_id": 0}
    )]

    # month_labels for display
    _MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    labels = [{"year": y, "month": m, "label": f"{_MONTHS[m-1]} {str(y)[2:]}"} for (y, m) in window]

    # Aggregate per (purity, year, month)
    buckets: dict = {}
    for d in docs:
        p = str(d.get("purity") or "").upper()
        yy = int(d.get("year") or 0)
        mm = int(d.get("month") or 0)
        k = (p, yy, mm)
        if k not in buckets:
            buckets[k] = {"net": 0.0, "gp": 0.0}
        buckets[k]["net"] += float(d.get("net_amount") or 0)
        buckets[k]["gp"] += float(d.get("gold_gp") or 0)

    purities: dict = {}
    overall_by_month: dict = {}
    for (p, yy, mm), v in buckets.items():
        pct = (v["gp"] / v["net"] * 100) if v["net"] else None
        purities.setdefault(p, {})[(yy, mm)] = {"pct": pct, "net": v["net"], "gp": v["gp"]}
        if (yy, mm) not in overall_by_month:
            overall_by_month[(yy, mm)] = {"net": 0.0, "gp": 0.0}
        overall_by_month[(yy, mm)]["net"] += v["net"]
        overall_by_month[(yy, mm)]["gp"] += v["gp"]

    # Build series in window order
    def _series(map_):
        return [
            {
                "label": f"{_MONTHS[mm-1]} {str(yy)[2:]}",
                "year": yy,
                "month": mm,
                "pct": round(map_[(yy, mm)]["pct"], 2) if (yy, mm) in map_ and map_[(yy, mm)]["pct"] is not None else None,
                "net": round(map_[(yy, mm)]["net"], 2) if (yy, mm) in map_ else None,
                "gp": round(map_[(yy, mm)]["gp"], 2) if (yy, mm) in map_ else None,
            }
            for (yy, mm) in window
        ]

    purity_series = {p: _series(map_) for p, map_ in sorted(purities.items())}

    overall_series = []
    for (yy, mm) in window:
        b = overall_by_month.get((yy, mm))
        if b and b["net"]:
            overall_series.append({
                "label": f"{_MONTHS[mm-1]} {str(yy)[2:]}",
                "year": yy, "month": mm,
                "pct": round(b["gp"] / b["net"] * 100, 2),
                "net": round(b["net"], 2),
                "gp": round(b["gp"], 2),
            })
        else:
            overall_series.append({"label": f"{_MONTHS[mm-1]} {str(yy)[2:]}", "year": yy, "month": mm, "pct": None})

    # Include configured floors + ceiling for reference lines
    gp_rec = await db.app_settings.find_one({"key": "gp_alerts"}, {"_id": 0}) or {}
    return {
        "branch": branch.upper(),
        "months": months,
        "window": labels,
        "purities": purity_series,
        "overall": overall_series,
        "floors": gp_rec.get("floors") or {},
        "ceiling": gp_rec.get("ceiling_pct", 60),
    }



# ==============================================================================
# NOTIFICATION PREVIEW — Preview the exact email HTML + recipient routing for
# any of the 5 configured alert/report types without actually sending.
# Powers the "Test & Preview" button on each Rules & Recipients card.
# ==============================================================================

@router.get("/notifications/preview/{alert_type}")
async def preview_notification(alert_type: str):
    """Return the rendered HTML + recipient routing for any alert type.

    Supported types: gp_alert, digest, overdue_sla, audit_reminder, audit_escalation
    """
    uae_now = datetime.utcnow() + _UAE_OFFSET

    if alert_type == "digest":
        s = await get_target_digest_settings()
        html, data = await _build_digest_html(uae_now.year, uae_now.month)
        return {
            "subject": f"[Nishka Digest] Branch achievement — {uae_now.strftime('%d %b %Y')}",
            "html": html,
            "recipients": s.get("recipients") or [],
            "employee_ids": s.get("employee_ids") or [],
            "enabled": bool(s.get("enabled")),
            "next_fire": f"{s.get('hour_uae', 21):02d}:{s.get('minute_uae', 0):02d} UAE daily",
            "branches": len(data.get("branches", [])),
        }

    if alert_type == "gp_alert":
        gp_rec = await db.app_settings.find_one({"key": "gp_alerts"}, {"_id": 0}) or {}
        alerts = [a async for a in db.gp_alerts.find({"resolved": False}, {"_id": 0}).sort("gp_percent", 1).limit(5)]
        if not alerts:
            html = '<div style="font-family:Arial;padding:20px"><h3 style="color:#16A34A">All Clear</h3><p>No unresolved GP anomalies at this time.</p></div>'
        else:
            rows = []
            for a in alerts:
                is_below = a.get("problem") == "below_floor"
                color = "#DC2626" if is_below else "#D97706"
                rows.append(
                    f'<tr>'
                    f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;font-weight:700">{a.get("branch","")}</td>'
                    f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0">{a.get("purity","")} · {a.get("year","")}</td>'
                    f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:right;color:{color};font-weight:700">{float(a.get("gp_percent",0)):.2f}%</td>'
                    f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:right;color:#6B7280">Threshold: {float(a.get("threshold",0)):.2f}%</td>'
                    f'<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;color:{color};font-size:11px">{a.get("mom_note") or "—"}</td>'
                    f'</tr>'
                )
            html = (
                f'<div style="font-family:Arial;color:#111827;max-width:720px">'
                f'<div style="padding:18px 22px;background:linear-gradient(90deg,#8B1A3A,#C04365);color:#fff;border-radius:12px 12px 0 0">'
                f'<div style="font-size:11px;letter-spacing:2px;opacity:0.9">NISHKA ONE · GOLD GP ALERTS</div>'
                f'<div style="font-size:22px;font-weight:700;margin-top:3px">{len(alerts)} Anomal{"y" if len(alerts)==1 else "ies"} Detected</div>'
                f'</div>'
                f'<table style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #E5E7EB;border-top:none;border-radius:0 0 12px 12px">'
                f'<thead><tr style="background:#FDF2F4;font-size:11px;color:#8B1A3A;text-transform:uppercase"><th style="padding:10px;text-align:left">Branch</th><th style="padding:10px;text-align:left">Purity · Year</th><th style="padding:10px;text-align:right">GP%</th><th style="padding:10px;text-align:right">Limit</th><th style="padding:10px;text-align:left">Trend</th></tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table>'
                f'<p style="font-size:11px;color:#6B7280;margin-top:12px;text-align:center">Nishka One · {uae_now.strftime("%d %b %Y %H:%M UAE")}</p>'
                f'</div>'
            )
        return {
            "subject": f"[Nishka Alert] Gold GP Anomalies — {uae_now.strftime('%d %b %Y')}",
            "html": html,
            "recipients": gp_rec.get("recipients") or [],
            "employee_ids": gp_rec.get("notify_employee_ids") or [],
            "enabled": gp_rec.get("enabled") is not False,
            "alert_count": len(alerts),
        }

    if alert_type == "overdue_sla":
        cfg = await db.settings.find_one({"setting_type": "alert_scheduler_config"}, {"_id": 0}) or {}
        config = cfg.get("config") or {}
        roles = config.get("notify_roles") or ["hr", "superadmin", "coo"]
        # Resolve role → emails
        users = [u async for u in db.users.find({"role": {"$in": roles}}, {"_id": 0, "employee_id": 1, "email": 1, "role": 1})]
        sample_html = (
            f'<div style="font-family:Arial;color:#111827;max-width:680px">'
            f'<div style="padding:18px 22px;background:linear-gradient(90deg,#1E40AF,#3B82F6);color:#fff;border-radius:12px 12px 0 0">'
            f'<div style="font-size:11px;letter-spacing:2px;opacity:0.9">NISHKA ONE · SLA BREACH</div>'
            f'<div style="font-size:20px;font-weight:700;margin-top:3px">Ticket overdue — escalation L2</div>'
            f'</div>'
            f'<div style="padding:16px 22px;background:#fff;border:1px solid #E5E7EB;border-top:none;border-radius:0 0 12px 12px">'
            f'<p>Ticket <strong>#INC-0042</strong> assigned to Branch Ops has been overdue for <strong>{config.get("level2_days", 3)}+ days</strong>.</p>'
            f'<p style="font-size:11px;color:#6B7280">Active hours: {config.get("active_hours_start", 7)}:00 – {config.get("active_hours_end", 22)}:00 UAE · L1 interval: {config.get("level1_interval_hours", 24)}h</p>'
            f'</div></div>'
        )
        return {
            "subject": "[Nishka Alert] SLA Breach · L2 Escalation",
            "html": sample_html,
            "recipients": [u.get("email") for u in users if u.get("email")],
            "employee_ids": [u.get("employee_id") for u in users if u.get("employee_id")],
            "enabled": config.get("escalation_enabled") is not False,
            "notify_roles": roles,
        }

    if alert_type in ("audit_reminder", "audit_escalation"):
        key = "reminder_settings" if alert_type == "audit_reminder" else "escalation_settings"
        rec = await db.app_settings.find_one({"key": key}, {"_id": 0}) or {}
        emp_ids = rec.get("notify_employee_ids") or []
        users = []
        if emp_ids:
            users = [u async for u in db.users.find({"employee_id": {"$in": emp_ids}}, {"_id": 0, "employee_id": 1, "email": 1, "name": 1})]
        title = "Audit Reminder · Due in {n} Days" if alert_type == "audit_reminder" else "Audit ESCALATION · Past Due"
        days = rec.get("days_before" if alert_type == "audit_reminder" else "days_after_due", 3)
        accent = "#4F46E5" if alert_type == "audit_reminder" else "#DC2626"
        sample_html = (
            f'<div style="font-family:Arial;color:#111827;max-width:640px">'
            f'<div style="padding:18px 22px;background:{accent};color:#fff;border-radius:12px 12px 0 0">'
            f'<div style="font-size:11px;letter-spacing:2px;opacity:0.9">NISHKA ONE · SCHEDULED AUDIT</div>'
            f'<div style="font-size:20px;font-weight:700;margin-top:3px">{title.replace("{n}", str(days))}</div>'
            f'</div>'
            f'<div style="padding:16px 22px;background:#fff;border:1px solid #E5E7EB;border-top:none;border-radius:0 0 12px 12px">'
            f'<p>Branch audit <strong>BARSHA · April 2026</strong> requires action.</p>'
            f'<p style="font-size:12px;color:#6B7280">Rule: triggers {days} day(s) {"before due" if alert_type == "audit_reminder" else "after due date"}.</p>'
            f'</div></div>'
        )
        return {
            "subject": f"[Nishka Audit] {'Reminder' if alert_type == 'audit_reminder' else 'Escalation'} · BARSHA",
            "html": sample_html,
            "recipients": [u.get("email") for u in users if u.get("email")],
            "employee_ids": emp_ids,
            "enabled": rec.get("enabled") is not False,
        }

    raise HTTPException(400, detail=f"Unknown alert type: {alert_type}")
