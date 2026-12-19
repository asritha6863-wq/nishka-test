"""Employee Import from Excel files - bulk upload/update"""
from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from datetime import datetime
from typing import Optional
import openpyxl
import pandas as pd
import io
import logging
import re

from database import db
from helpers.auth import hash_password, default_password_from_dob
from helpers.transfers import fill_blank_heads
from helpers.branch_scope import normalize_branch
from helpers.target_cleanup import remove_current_future_targets

router = APIRouter(prefix="/api", tags=["Employee Import"])


async def require_importer(request: Request) -> dict:
    """pt.579 — Excel import / migrate only for Super Admin, 007 (full access), HR (Jiji 110) and admins who may edit employees."""
    from helpers.permissions import is_full_access, verify_permission
    from helpers.session_auth import current_actor
    a = current_actor(request)
    if not a:
        raise HTTPException(401, "Please sign in to continue")
    eid, role = str(a.get("employee_id") or ""), str(a.get("role") or "").lower()
    if is_full_access(eid, role) or role == "hr" or eid == "110":
        return a
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "is_admin": 1}) or {}
    if u.get("is_admin") and await verify_permission(eid, "employees", "update"):
        return a
    raise HTTPException(403, "Only HR, Javeed and Super Admin can import employees")
logger = logging.getLogger(__name__)

# Logins that must NEVER be auto-deactivated by an active-list reconciliation:
# the system SuperAdmin login (not present in the HR Excel) and the owner (007).
PROTECTED_EMPLOYEE_IDS = {"superadmin", "007"}

# Location (Excel) → branch_id (DB) mapping
LOCATION_TO_BRANCH = {
    "HO": "HO",
    "HEAD OFFICE": "HO",
    "AL KARAMA": "AL Karama",
    "AL BARSHA": "Al Barsha",
    "HAMDAN": "Hamdan",
    "MEENA BAZAR": "Meena Bazar",
    "MUSSAFAH": "Mussafah",
    "SAFARI MALL-SHARJAH": "SAFARI MALL",
    "SAFARI MALL": "SAFARI MALL",
}

# Section → department mapping (from the Excel structure)
SECTION_TO_DEPARTMENT = {
    "HO": "HEAD OFFICE",
    "ADMINISTRATION": "HEAD OFFICE",
}

def parse_date(val):
    """Parse date from Excel (can be datetime object or string)."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    if not s or s.lower() in ('na', '-', 'n/a', ''):
        return None
    # Try common formats
    for fmt in ["%d-%b-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y"]:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def clean_phone(val):
    """Clean phone number."""
    if not val:
        return None
    s = str(val).strip()
    if not s or s.lower() in ('na', '-', 'n/a'):
        return None
    # Remove spaces, dashes
    s = re.sub(r'[\s\-]', '', s)
    return s if s else None


def clean_text(val):
    """Clean text field, return None for empty/NA."""
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ('na', '-', 'n/a', 'none', '0'):
        return None
    return s


def clean_text_upper(val):
    """Clean text field and uppercase."""
    v = clean_text(val)
    return v.upper() if v else None


def clean_emirates_id(val):
    """Clean Emirates ID - remove dashes."""
    v = clean_text(val)
    if not v:
        return None
    return v.replace('-', '').replace(' ', '')


def _decrypt_if_needed(contents: bytes, file_password: Optional[str]) -> bytes:
    """Transparently decrypt password-protected (encrypted) Excel files.

    Office "Encrypt with Password" wraps the real workbook inside an OLE2
    compound document (magic D0CF11E0). Plain .xlsx is a ZIP (starts with
    'PK'). Legacy .xls is also OLE2 but NOT encrypted — in that case we hand
    the bytes back unchanged so the normal xlrd/openpyxl path handles them.
    """
    if len(contents) < 4 or contents[:4] != b'\xd0\xcf\x11\xe0':
        return contents  # plain .xlsx / .csv-like — nothing to decrypt
    try:
        import msoffcrypto
        office = msoffcrypto.OfficeFile(io.BytesIO(contents))
        if not office.is_encrypted():
            return contents  # legacy unencrypted .xls — let downstream readers handle
    except Exception:
        # Could not interpret as an encrypted Office file → treat as legacy .xls
        return contents
    # File IS encrypted — a valid password is required.
    try:
        out = io.BytesIO()
        office.load_key(password=file_password or "")
        office.decrypt(out)
        return out.getvalue()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="This Excel file is password-protected. Enter the correct File Password and try again."
        )


def find_header_row(ws):
    """Find the row containing column headers (looks for 'Employee ID')."""
    for row_idx in range(1, min(20, ws.max_row + 1)):
        for cell in ws[row_idx]:
            if cell.value and str(cell.value).strip().lower() == 'employee id':
                return row_idx
    return None


def read_excel_to_rows(contents: bytes, file_password: Optional[str] = None):
    """
    Read Excel file and return (headers, data_rows) list.
    Supports both .xlsx (openpyxl) and .xls (xlrd via pandas) formats, and
    password-protected (encrypted) Office files via `file_password`.
    Falls back to pandas if openpyxl fails.
    """
    # Decrypt first if the upload is a password-protected Office file.
    contents = _decrypt_if_needed(contents, file_password)
    # Try openpyxl first (.xlsx format)
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
        header_row = find_header_row(ws)
        if header_row:
            headers = [cell.value for cell in ws[header_row]]
            data_rows = []
            for row_idx in range(header_row + 1, ws.max_row + 1):
                row_values = [cell.value for cell in ws[row_idx]]
                if not all(v is None for v in row_values):
                    data_rows.append(row_values)
            return headers, data_rows
    except Exception as e:
        logger.info(f"openpyxl failed ({e}), falling back to pandas")

    # Fallback to pandas (handles .xls, .xlsx, and other formats)
    try:
        # Try multiple engines
        for engine in ['openpyxl', 'xlrd', None]:
            try:
                kwargs = {"engine": engine} if engine else {}
                df = pd.read_excel(io.BytesIO(contents), header=None, **kwargs)
                break
            except Exception:
                continue
        else:
            raise ValueError("Could not read file with any Excel engine")

        # Find header row in dataframe
        header_row_idx = None
        for idx, row in df.iterrows():
            for val in row:
                if val and str(val).strip().lower() == 'employee id':
                    header_row_idx = idx
                    break
            if header_row_idx is not None:
                break

        if header_row_idx is None:
            raise ValueError("Could not find 'Employee ID' column header")

        headers = [str(v).strip() if pd.notna(v) else None for v in df.iloc[header_row_idx]]
        data_rows = []
        for idx in range(header_row_idx + 1, len(df)):
            row = df.iloc[idx]
            row_values = [v if pd.notna(v) else None for v in row]
            if not all(v is None for v in row_values):
                data_rows.append(row_values)

        return headers, data_rows

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read Excel file: {str(e)}")


def _raw_branch(headers, row_values) -> tuple:
    """The store as typed in the file, and which column it came from ('branch' / 'location' / 'section')."""
    col = {str(h).strip().lower(): i for i, h in enumerate(headers) if h}
    for key in ("branch", "location", "section"):
        i = col.get(key)
        v = clean_text(row_values[i]) if i is not None and i < len(row_values) else None
        if v:
            return v, key
    return None, None


async def branch_book() -> dict:
    """pt.594 — ACTIVE stores in Branch Management + the spellings recorded on them (owner: exact name or a known spelling)."""
    names, aliases = {}, {}
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = m.get("metadata") or {}
        canon = str(m.get("value") or meta.get("branch_id") or "").strip().upper()
        if not canon or meta.get("is_active") is False:
            continue
        for k in (canon, str(meta.get("branch_id") or "").strip().upper()):
            if k:
                names[k] = canon
        for a in meta.get("aliases") or []:
            aliases[str(a).strip().upper()] = canon
    return {"names": names, "aliases": aliases}


def known_branch(raw, book: dict) -> Optional[str]:
    """The Branch-list name for `raw`: the exact name, a spelling saved on the branch, a long-standing spelling
    ('AL KARAMA', 'HEAD OFFICE', 'MUSSAFAH'…) or the same letters with other spacing ('MEENABAZAR'). Else None."""
    from helpers.branch_scope import _BRANCH_ALIAS_MAP
    from routes.sales_dashboard.core import BRANCH_CANONICAL_MAP
    u = re.sub(r"\s+", " ", str(raw or "").strip().upper())
    if not u:
        return None
    if u in book["names"]:
        return book["names"][u]
    if u in book["aliases"]:
        return book["aliases"][u]
    for table in (BRANCH_CANONICAL_MAP, _BRANCH_ALIAS_MAP):
        if table.get(u) in book["names"]:
            return book["names"][table[u]]
    ak = re.sub(r"[^A-Z0-9]", "", u)
    return next((c for k, c in list(book["names"].items()) + list(book["aliases"].items()) if re.sub(r"[^A-Z0-9]", "", k) == ak), None)


async def check_branches(files: list) -> tuple:
    """pt.594 — owner: an employee upload with a store that is not in the Branch list stops BEFORE anything is saved.
    files = [(headers, rows, is_resigned)]. Returns (book, folded, refusal-or-None). Resigned rows and the 'Section'
    fallback never stop it (their store is just left as it is)."""
    book, bad, folded = await branch_book(), {}, {}
    for headers, rows, resigned in files:
        for n, rv in enumerate(rows, start=1):
            try:
                e = parse_excel_row(headers, rv, is_resigned=resigned)
            except Exception:  # noqa: BLE001 — bad rows are reported by the import loop
                e = None
            raw, src = _raw_branch(headers, rv)
            if not e or not raw:
                continue
            canon = known_branch(raw, book)
            if canon:
                if canon != raw.strip().upper():
                    folded[(raw.strip().upper(), canon)] = folded.get((raw.strip().upper(), canon), 0) + 1
            elif src != "section" and e.get("is_active", True):
                bad.setdefault(raw.strip().upper(), []).append({"row": n, "employee_id": e["employee_id"], "name": e.get("name")})
    folded_rows = [{"from": f, "to": t, "rows": c} for (f, t), c in sorted(folded.items())]
    if not bad:
        return book, folded_rows, None
    problems = [{"branch": b, "rows": len(v), "employees": v[:25]} for b, v in sorted(bad.items(), key=lambda x: -len(x[1]))]
    branches = sorted(set(book["names"].values()))
    text = ("Upload stopped — nothing was saved. These branch names are not in the Branch list: "
            + "; ".join(f"\"{p['branch']}\" ({p['rows']} row{'s' if p['rows'] != 1 else ''})" for p in problems)
            + f". Use one of: {', '.join(branches)} — or add the spelling to the branch in Branch Management.")
    return book, folded_rows, JSONResponse(status_code=400, content={"detail": text, "branch_problems": problems, "branches": branches, "branch_folded": folded_rows})


def apply_branch(employee: dict, headers, row_values, book: dict) -> dict:
    """Store the Branch-list name; an unknown store (resigned row / section) leaves the employee's branch untouched."""
    raw, _ = _raw_branch(headers, row_values)
    canon = known_branch(raw, book) if raw else None
    if canon:
        employee["branch_id"] = canon
    else:
        employee.pop("branch_id", None)
    return employee


def parse_excel_row(headers, row_values, is_resigned=False):
    """Parse a single Excel row into an employee dict."""
    # Build column map
    col_map = {}
    for i, h in enumerate(headers):
        if h:
            col_map[str(h).strip().lower()] = i

    def get(key):
        idx = col_map.get(key.lower())
        if idx is not None and idx < len(row_values):
            return row_values[idx]
        return None

    # Skip empty rows
    emp_id = get('employee id')
    emp_name = get('employee name')
    if not emp_id or not emp_name:
        return None

    emp_id_str = str(emp_id).strip().lstrip('0') or '0'
    # Pad to 3 digits
    emp_id_str = emp_id_str.zfill(3)

    # Parse name parts
    name = " ".join((clean_text_upper(emp_name) or "UNKNOWN").split())   # pt.621 — single spaces only
    name_parts = name.split()
    first_name = name_parts[0] if name_parts else name
    last_name = name_parts[-1] if len(name_parts) > 1 else ""
    middle_name = " ".join(name_parts[1:-1]) if len(name_parts) > 2 else ""

    # Location → branch_id (normalized to the app's canonical branch names,
    # e.g. "AL Karama"→"KARAMA", "Mussafah"→"MUSAFFAH", so imported employees
    # line up with the Sales dashboard / branch grouping / hierarchy).
    location = clean_text(get('branch')) or clean_text(get('location')) or clean_text(get('section'))
    branch_id = None
    if location:
        branch_id = normalize_branch(location)

    # Department
    department = clean_text_upper(get('department'))

    # Designation
    designation = clean_text_upper(get('designation'))

    # Role mapping based on designation
    role = "employee"
    if designation:
        d_lower = designation.lower()
        if 'chairman' in d_lower:
            role = "chairman"
        elif 'managing director' in d_lower or d_lower.startswith('md'):
            role = "md"
        elif re.search(r'\bcoo\b', d_lower):  # pt.524 — not "COORDINATOR"
            role = "coo"
        elif 'director' in d_lower:
            role = "director"
        elif 'head-' in d_lower or 'head -' in d_lower:
            role = "hod"
        elif 'manager' in d_lower or 'store head' in d_lower:
            role = "manager"
        elif re.search(r'\bhod\b', d_lower):
            role = "hod"

    # Emails
    work_email = clean_text(get('official email') or get('bussiness email') or get('bussiness   email') or get('business email') or get('company email') or get('email'))
    if work_email:
        work_email = work_email.lower()
    personal_email = clean_text(get('personal email'))
    if personal_email:
        personal_email = personal_email.lower()

    # Phones — official/company first, then personal
    business_contact = clean_phone(get('official mobile') or get('official mobile (company)') or get('company mobile') or get('official number') or get('bussiness contact') or get('business contact'))
    personal_mobile = clean_phone(get('personal mobile'))
    # 'mobile no' + 'prefix' (international dialling code) — combine into one
    # E.164-ish number, e.g. prefix "+971" + "502800896" → "+971502800896".
    # If the prefix isn't a real code (blank or junk like "s"), keep the bare number.
    _mobile_no = clean_phone(get('mobile no') or get('mobileno'))
    _prefix = clean_text(get('prefix'))
    mobile_with_prefix = None
    if _mobile_no:
        mobile_with_prefix = (_prefix + _mobile_no) if (_prefix and _prefix.startswith('+')) else _mobile_no

    # Status column — an "active list" file can still carry rows flagged
    # Resigned/Inactive/Terminated. Honour that per-row so such employees are
    # deactivated even on a normal (active-list) import.
    status_val = clean_text(get('status'))
    resigned_by_status = False
    if status_val:
        s_low = status_val.lower()
        if any(t in s_low for t in ('resign', 'inactive', 'terminat', 'left', 'exit', 'separat', 'relieved')):
            resigned_by_status = True
    is_inactive = bool(is_resigned or resigned_by_status)

    # Dates
    doj = parse_date(get('doj'))
    dob = parse_date(get('date of birth') or get('dob') or get('dateofbirth') or get('birth date'))
    passport_expiry = parse_date(get('passportexpirydate'))
    eid_expiry = parse_date(get('idexpirydate'))
    labour_card_expiry = parse_date(get('labour card expiry date') or get('laboucontractexpiry'))
    labour_card_issue = parse_date(get('labour card issue date'))

    # Build employee dict
    employee = {
        "employee_id": emp_id_str,
        "name": name,
        "first_name": first_name,
        "last_name": last_name,
        "middle_name": middle_name if middle_name else None,
        "designation": designation,
        "grade": clean_text_upper(get('grade')),
        "date_of_joining": doj,
        "date_of_birth": dob,
        "marital_status": clean_text_upper(get('marital status') or get('maritalstatus')),
        "division": clean_text_upper(get('division')),
        "department": department,
        "section": clean_text_upper(get('section')),
        "branch_id": branch_id,
        "country": clean_text_upper(get('country')),
        "payroll_group": clean_text(get('payrollgroup')),
        "nationality": clean_text_upper(get('nationality')),
        "years_of_service": clean_text(get('y/s')),
        "gender": clean_text_upper(get('gender')),
        "age": clean_text(get('age')),
        "employment_category": clean_text_upper(get('employment category') or get('employmentcategory')),
        "employment_type": clean_text_upper(get('employmenttype')),
        "visa_type": clean_text_upper(get('visatype')),
        "visa_company": clean_text(get('visacompany')),
        "passport_number": clean_text_upper(get('passportno')),
        "passport_expiry": passport_expiry,
        "emirates_id": clean_emirates_id(get('emiratesid')),
        "emirates_id_expiry": eid_expiry,
        "bank_name": clean_text_upper(get('bank')),
        "iban": clean_text(get('iban no')),
        "mother_tongue": clean_text_upper(get('mothertongue')),
        "work_email": work_email,
        "email": work_email,
        "personal_email": personal_email,
        "official_mobile": business_contact or mobile_with_prefix,
        "personal_mobile": personal_mobile,
        "mobile_number": business_contact or personal_mobile or mobile_with_prefix,
        "alternate_phone": personal_mobile if business_contact and personal_mobile and business_contact != personal_mobile else None,
        "blood_group": clean_text_upper(get('bloodgroup')),
        "labour_id": clean_text(get('labour id')),
        "labour_card_issue_date": labour_card_issue,
        "labour_card_expiry": labour_card_expiry,
        "mol_number": clean_text(get('mol no')),
        "religion": clean_text_upper(get('religion')),
        "emergency_contact_phone": clean_phone(get('emergency contact') or get('emergencycontact')),
        "role": role,
        "status": "inactive" if is_inactive else "active",
        "is_active": not is_inactive,
    }

    # Remove None values to avoid overwriting existing data with nulls
    employee = {k: v for k, v in employee.items() if v is not None}

    return employee


TEMPLATE_COLUMNS = [
    # (header the importer reads, example value, note for the person filling it in)
    ("Employee ID", "1201", "Required. Unique staff number; it is also the login ID."),
    ("Employee Name", "AISHA KHAN", "Required. Full name."),
    ("Designation", "Sales Associate", ""),
    ("Department", "SALES", "As in the Departments master."),
    ("Branch", "KARAMA", "Store / branch, as in the Branches master."),
    ("Date of Birth", "15/04/1995", "DD/MM/YYYY. The first password is built from it."),
    ("DOJ", "01/01/2027", "Date of joining, DD/MM/YYYY."),
    ("Gender", "Female", ""),
    ("Nationality", "Indian", ""),
    ("Mobile No", "+971500000000", ""),
    ("Personal Email", "aisha@example.com", ""),
    ("Official Email", "", ""),
    ("Employment Category", "Permanent", ""),
    ("Status", "Active", "Active / Resigned."),
]


@router.get("/employees/import-template")
async def import_template(request: Request):
    """An empty Excel file with the columns the importer reads, one example row and a 'How to fill' sheet."""
    await require_importer(request)
    from fastapi.responses import Response
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Employees"
    ws.append([c[0] for c in TEMPLATE_COLUMNS])        # header only: an example row here would be imported as a real person
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="C04365")
    for i, (h, ex, _n) in enumerate(TEMPLATE_COLUMNS, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(14, len(h) + 4, len(ex) + 2)
    notes = wb.create_sheet("How to fill")
    notes.append(["Column", "Example", "What to enter"])
    for h, ex, n in TEMPLATE_COLUMNS:
        notes.append([h, ex, n])
    notes.append([])
    notes.append(["", "", "Fill one row per person on the Employees sheet, under the header. Keep the header row exactly as it is. Other columns from the HR staff file are read too."])
    for cell in notes[1]:
        cell.font = Font(bold=True)
    notes.column_dimensions["A"].width, notes.column_dimensions["B"].width, notes.column_dimensions["C"].width = 24, 22, 80
    buf = io.BytesIO()
    wb.save(buf)
    return Response(content=buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="nishka-users-import-template.xlsx"', "Cache-Control": "private, no-store"})


@router.post("/employees/import-excel")
async def import_employees_from_excel(
    request: Request,
    file: UploadFile = File(...),
    mark_as_inactive: bool = Query(False, description="Mark imported employees as inactive (for resigned lists)"),
    default_password: str = Query("test123", description="Default password for new employees"),
    file_password: Optional[str] = Query(None, description="Password to open a protected/encrypted Excel file"),
    deactivate_missing: bool = Query(False, description="Mark active employees NOT present in this file as resigned/inactive (active-list reconciliation)"),
    only_new: bool = Query(False, description="pt.524 — add only employees not already in the system; existing ones are left untouched"),
):
    """Import employees from Excel file. Updates existing, creates new."""
    _importer = await require_importer(request)
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only Excel files (.xlsx, .xls) are supported")

    contents = await file.read()
    headers, data_rows = read_excel_to_rows(contents, file_password=file_password)
    book, folded, refusal = await check_branches([(headers, data_rows, mark_as_inactive)])
    if refusal:
        return refusal

    # pt.524 — safety lock: work out who this upload would switch off BEFORE writing anything (max 5 a day)
    from helpers.deactivation_guard import guard_deactivations
    file_ids = []
    for rv in data_rows:
        try:
            _e = parse_excel_row(headers, rv, is_resigned=mark_as_inactive)
        except Exception:  # noqa: BLE001 — bad rows are reported by the main loop
            _e = None
        if _e:
            file_ids.append(_e["employee_id"])
    active_now = set(await db.users.distinct("employee_id", {"is_active": {"$ne": False}}))
    to_off = [i for i in file_ids if i in active_now] if mark_as_inactive else []
    if deactivate_missing and not mark_as_inactive and file_ids:
        to_off += sorted(active_now - set(PROTECTED_EMPLOYEE_IDS) - set(file_ids))
    if not only_new:
        await guard_deactivations(to_off)
    existing_skipped = 0

    created = 0
    updated = 0
    skipped = 0
    errors = []
    seen_ids: set = set()
    targets_removed = 0
    transfers: list = []

    for row_idx, row_values in enumerate(data_rows, start=1):
        try:
            employee = parse_excel_row(headers, row_values, is_resigned=mark_as_inactive)
            if not employee:
                skipped += 1
                continue
            apply_branch(employee, headers, row_values, book)

            emp_id = employee["employee_id"]
            seen_ids.add(emp_id)

            # Check if employee exists
            existing = await db.users.find_one({"employee_id": emp_id})

            if existing and only_new:  # pt.524 — "new staff only": existing employees are never touched
                existing_skipped += 1
                skipped += 1
                continue
            if existing:
                # Update existing - don't overwrite password or certain admin fields
                employee.pop("role", None)  # Don't change role on update
                employee["updated_at"] = datetime.utcnow().isoformat()
                # For resigned import, always set inactive
                if mark_as_inactive:
                    employee["is_active"] = False
                    employee["status"] = "inactive"
                    employee["deactivated_at"] = datetime.utcnow().isoformat()
                # pt.452 — a store change in the sheet is a transfer: new store's Manager / Director, old heads dropped
                if employee.get("branch_id") and not mark_as_inactive:
                    from helpers.transfers import plan_transfer
                    _plan = await plan_transfer(existing, employee["branch_id"], {})
                    if _plan:
                        employee.update(_plan["set"])
                        transfers.append(_plan)

                await db.users.update_one(
                    {"employee_id": emp_id},
                    {"$set": employee}
                )
                updated += 1
                # Cascade: a now-inactive employee sheds current/future GP targets
                # so they drop out of Target vs Actual & target-setting screens.
                if employee.get("is_active") is False:
                    targets_removed += await remove_current_future_targets(db, emp_id)
            else:
                # Create new employee
                employee["password"] = hash_password(
                    default_password_from_dob(employee.get("date_of_birth"))
                    if employee.get("date_of_birth") else default_password
                )
                employee["created_at"] = datetime.utcnow().isoformat()
                employee["updated_at"] = datetime.utcnow().isoformat()
                if "is_active" not in employee:
                    employee["is_active"] = True
                if "status" not in employee:
                    employee["status"] = "active"

                await db.users.insert_one(employee)
                # Remove _id that MongoDB adds
                employee.pop("_id", None)
                created += 1

        except Exception as e:
            emp_id_val = row_values[1] if len(row_values) > 1 else f"row {row_idx}"
            errors.append(f"Row {row_idx} (ID: {emp_id_val}): {str(e)}")
            logger.error(f"Import error row {row_idx}: {e}")

    # Active-list reconciliation: any currently-active employee NOT present in
    # this active-list upload has resigned → deactivate. Only runs when the
    # caller opts in AND this is an active-list import (not a resigned-list one).
    # System / owner logins are always protected.
    deactivated = 0
    deactivated_employees = []
    if deactivate_missing and not mark_as_inactive and seen_ids and not only_new:
        protected = set(PROTECTED_EMPLOYEE_IDS) | seen_ids
        async for u in db.users.find(
            {"is_active": {"$ne": False}, "employee_id": {"$nin": list(protected)}},
            {"_id": 0, "employee_id": 1, "name": 1}
        ):
            eid = u.get("employee_id")
            if not eid:
                continue
            await db.users.update_one(
                {"employee_id": eid},
                {"$set": {
                    "is_active": False,
                    "status": "inactive",
                    "deactivated_at": datetime.utcnow().isoformat(),
                    "deactivated_reason": "Not present in latest active-list import",
                }}
            )
            deactivated += 1
            deactivated_employees.append({"employee_id": eid, "name": u.get("name")})
            targets_removed += await remove_current_future_targets(db, eid)

    # pt.452 — tell the new store heads about each transfer (audit + WhatsApp)
    for _plan in transfers:
        try:
            from helpers.transfers import announce_transfer
            await announce_transfer(_plan, actor="", source="staff import")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"transfer announce failed for {_plan.get('employee_id')}: {e}")

    from helpers import head_left   # pt.620 — a store's Director / Manager has left: HR and 007 are told
    head_left.kick(to_off, _importer)
    return {
        "success": True,
        "message": (
            f"Import complete: {created} created, {updated} updated, {skipped} skipped"
            + (f" ({existing_skipped} already in the system, left untouched)" if only_new else "")
            + (f", {deactivated} marked resigned" if deactivate_missing else "")
            + (f", {targets_removed} GP target(s) removed" if targets_removed else "")
            + (f", {len(transfers)} transfer(s) re-pointed to the new store's heads" if transfers else "")
        ),
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "existing_skipped": existing_skipped,
        "deactivated": deactivated,
        "deactivated_employees": deactivated_employees[:50],
        "targets_removed": targets_removed,
        "heads_filled": len(await fill_blank_heads()),
        "transfers": [{"employee_id": t["employee_id"], "name": t["name"], "from": t["from"], "to": t["to"],
                       "manager_id": t["set"].get("manager_id"), "director_id": t["set"].get("director_id")} for t in transfers[:50]],
        "errors": errors[:20],  # Limit error list
        "total_processed": created + updated + skipped,
        "branch_folded": folded,
    }


@router.post("/employees/import-url")
async def import_employees_from_url(body: dict, request: Request):
    """Import employees from a URL to an Excel file. Used for server-side processing."""
    _importer = await require_importer(request)
    import aiohttp

    url = body.get("url")
    mark_as_inactive = body.get("mark_as_inactive", False)
    default_password = body.get("default_password", "test123")
    file_password = body.get("file_password")

    if not url:
        raise HTTPException(status_code=400, detail="URL is required")

    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise HTTPException(status_code=400, detail=f"Failed to download file: {resp.status}")
            contents = await resp.read()

    headers, data_rows = read_excel_to_rows(contents, file_password=file_password)
    book, folded, refusal = await check_branches([(headers, data_rows, mark_as_inactive)])
    if refusal:
        return refusal
    if mark_as_inactive:  # pt.524 — safety lock (max 5 switched off a day)
        from helpers.deactivation_guard import guard_deactivations
        _active = set(await db.users.distinct("employee_id", {"is_active": {"$ne": False}}))
        _ids = []
        for rv in data_rows:
            try:
                _e = parse_excel_row(headers, rv, is_resigned=True)
            except Exception:  # noqa: BLE001
                _e = None
            if _e and _e["employee_id"] in _active:
                _ids.append(_e["employee_id"])
        await guard_deactivations(_ids)

    created = 0
    updated = 0
    skipped = 0
    errors = []
    targets_removed = 0

    for row_idx, row_values in enumerate(data_rows, start=1):
        try:
            employee = parse_excel_row(headers, row_values, is_resigned=mark_as_inactive)
            if not employee:
                skipped += 1
                continue
            apply_branch(employee, headers, row_values, book)

            emp_id = employee["employee_id"]
            existing = await db.users.find_one({"employee_id": emp_id})

            if existing:
                employee.pop("role", None)
                employee["updated_at"] = datetime.utcnow().isoformat()
                if mark_as_inactive:
                    employee["is_active"] = False
                    employee["status"] = "inactive"
                    employee["deactivated_at"] = datetime.utcnow().isoformat()
                await db.users.update_one({"employee_id": emp_id}, {"$set": employee})
                updated += 1
                if employee.get("is_active") is False:
                    targets_removed += await remove_current_future_targets(db, emp_id)
            else:
                employee["password"] = hash_password(
                    default_password_from_dob(employee.get("date_of_birth"))
                    if employee.get("date_of_birth") else default_password
                )
                employee["created_at"] = datetime.utcnow().isoformat()
                employee["updated_at"] = datetime.utcnow().isoformat()
                if "is_active" not in employee:
                    employee["is_active"] = True
                if "status" not in employee:
                    employee["status"] = "active"
                await db.users.insert_one(employee)
                employee.pop("_id", None)
                created += 1

        except Exception as e:
            emp_id_val = row_values[1] if len(row_values) > 1 else f"row {row_idx}"
            errors.append(f"Row {row_idx} (ID: {emp_id_val}): {str(e)}")

    if mark_as_inactive:   # pt.620 — a store's Director / Manager has left: HR and 007 are told
        from helpers import head_left
        head_left.kick(_ids, _importer)
    return {
        "success": True,
        "message": (
            f"Import complete: {created} created, {updated} updated, {skipped} skipped"
            + (f", {targets_removed} GP target(s) removed" if targets_removed else "")
        ),
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "targets_removed": targets_removed,
        "heads_filled": len(await fill_blank_heads()),
        "errors": errors[:20],
        "total_processed": created + updated + skipped,
        "branch_folded": folded,
    }


@router.post("/employees/migrate")
async def migrate_employees(
    request: Request,
    active_file: UploadFile = File(..., alias="active_file"),
    resigned_file: UploadFile = File(None, alias="resigned_file"),
    default_password: str = Query("1", description="Default password for new employees"),
    clear_existing: bool = Query(False, description="Switched off for good (pt.586) — employees are never cleared all together"),
    file_password: Optional[str] = Query(None, description="Password to open protected/encrypted Excel files"),
):
    """
    One-click data migration: clears old employees, imports active + resigned lists.
    Keeps superadmin account intact.
    """
    _importer = await require_importer(request)
    results = {"steps": [], "success": True}

    # pt.524 — safety lock: wiping every employee is blocked on a live system; resigned lists obey the 5-a-day limit
    from helpers.deactivation_guard import guard_deactivations, refuse_mass_delete
    if clear_existing:
        raise HTTPException(status_code=410, detail="Clearing every employee is switched off for good (owner, 24/11/2026). Import without it — existing employees are updated.")
    _files = []
    for _f, _res in ((active_file, False), (resigned_file, True)):
        if _f and _f.filename:
            _c = await _f.read()
            await _f.seek(0)
            _files.append((*read_excel_to_rows(_c, file_password=file_password), _res))
    book, _folded, refusal = await check_branches(_files)
    if refusal:
        return refusal
    _ids = []
    if resigned_file and resigned_file.filename:
        _rc = await resigned_file.read()
        await resigned_file.seek(0)
        _h, _rows = read_excel_to_rows(_rc, file_password=file_password)
        _active = set(await db.users.distinct("employee_id", {"is_active": {"$ne": False}}))
        for rv in _rows:
            try:
                _e = parse_excel_row(_h, rv, is_resigned=True)
            except Exception:  # noqa: BLE001
                _e = None
            if _e and _e["employee_id"] in _active:
                _ids.append(_e["employee_id"])
        await guard_deactivations(_ids)

    # Step 1: Clear existing employees (except superadmin)
    if clear_existing:
        delete_result = await db.users.delete_many({"employee_id": {"$ne": "superadmin"}})
        results["steps"].append({
            "step": "Clear old data",
            "deleted": delete_result.deleted_count,
            "status": "done"
        })

    # Step 2: Import Active employees
    if active_file and active_file.filename:
        contents = await active_file.read()
        try:
            headers, data_rows = read_excel_to_rows(contents, file_password=file_password)
            created, updated, skipped, errors = 0, 0, 0, []
            for row_values in data_rows:
                try:
                    employee = parse_excel_row(headers, row_values, is_resigned=False)
                    if not employee:
                        skipped += 1
                        continue
                    apply_branch(employee, headers, row_values, book)
                    emp_id = employee["employee_id"]
                    existing = await db.users.find_one({"employee_id": emp_id})
                    if existing:
                        employee.pop("role", None)
                        employee["updated_at"] = datetime.utcnow().isoformat()
                        await db.users.update_one({"employee_id": emp_id}, {"$set": employee})
                        updated += 1
                    else:
                        employee["password"] = hash_password(
                    default_password_from_dob(employee.get("date_of_birth"))
                    if employee.get("date_of_birth") else default_password
                )
                        employee["created_at"] = datetime.utcnow().isoformat()
                        employee["updated_at"] = datetime.utcnow().isoformat()
                        await db.users.insert_one(employee)
                        employee.pop("_id", None)
                        created += 1
                except Exception as e:
                    errors.append(str(e))
            results["steps"].append({
                "step": "Import Active Employees",
                "created": created, "updated": updated, "skipped": skipped,
                "errors": errors[:10], "status": "done"
            })
        except Exception as e:
            results["steps"].append({"step": "Import Active", "status": "error", "detail": str(e)})

    # Step 3: Import Resigned employees (as inactive)
    if resigned_file and resigned_file.filename:
        contents = await resigned_file.read()
        try:
            headers, data_rows = read_excel_to_rows(contents, file_password=file_password)
            created, updated, skipped, errors = 0, 0, 0, []
            for row_values in data_rows:
                try:
                    employee = parse_excel_row(headers, row_values, is_resigned=True)
                    if not employee:
                        skipped += 1
                        continue
                    apply_branch(employee, headers, row_values, book)
                    emp_id = employee["employee_id"]
                    existing = await db.users.find_one({"employee_id": emp_id})
                    if existing:
                        employee.pop("role", None)
                        employee["updated_at"] = datetime.utcnow().isoformat()
                        employee["is_active"] = False
                        employee["status"] = "inactive"
                        employee.setdefault("deactivated_at", datetime.utcnow().isoformat())
                        await db.users.update_one({"employee_id": emp_id}, {"$set": employee})
                        updated += 1
                    else:
                        employee["password"] = hash_password(
                    default_password_from_dob(employee.get("date_of_birth"))
                    if employee.get("date_of_birth") else default_password
                )
                        employee["created_at"] = datetime.utcnow().isoformat()
                        employee["updated_at"] = datetime.utcnow().isoformat()
                        await db.users.insert_one(employee)
                        employee.pop("_id", None)
                        created += 1
                except Exception as e:
                    errors.append(str(e))
            results["steps"].append({
                "step": "Import Resigned Employees",
                "created": created, "updated": updated, "skipped": skipped,
                "errors": errors[:10], "status": "done"
            })
        except Exception as e:
            results["steps"].append({"step": "Import Resigned", "status": "error", "detail": str(e)})

    # Final count
    total = await db.users.count_documents({})
    active = await db.users.count_documents({"is_active": {"$ne": False}})
    inactive = await db.users.count_documents({"is_active": False})
    results["final_count"] = {"total": total, "active": active, "inactive": inactive}

    from helpers import head_left   # pt.620 — a store's Director / Manager has left: HR and 007 are told
    head_left.kick(_ids, _importer)
    return results
