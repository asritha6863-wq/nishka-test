from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.scoring import generate_ai_summary
from helpers.auth import hash_password
import io
import bcrypt
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

router = APIRouter(prefix="/api", tags=["Reports"])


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
    collections_to_keep = ['users', 'branches', 'departments']
    all_collections = await db.list_collection_names()
    
    for coll in all_collections:
        if coll not in collections_to_keep:
            await db[coll].delete_many({})
    
    return {"message": "Database reset successfully. Users preserved."}



# ============ Employee Excel Import ============

BRANCH_MAP = {
    'HO': 'HEADOFFICE', 'Al Barsha': 'ALBARSHA', 'Al Karama': 'ALKARAMA',
    'Hamdan': 'HAMDAN', 'Meena Bazar': 'MEENABAZAR', 'Mussafah': 'MUSSAFAH',
    'HQ': 'HEADOFFICE',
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
        except: continue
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

@router.post("/excel/upload-employees")
async def upload_employees_excel(file: UploadFile = File(...), file_password: str = "", default_password: str = "test123"):
    """
    Import employees from Excel file (supports password-protected files).
    Accepts the Nishka 'Employee Profile Active List' format.
    Creates new employees or updates existing ones.
    """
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
        except Exception as decrypt_err:
            if 'password' in str(decrypt_err).lower() or 'encrypted' in str(decrypt_err).lower():
                raise HTTPException(status_code=400, detail=f"Could not decrypt file. Check password. Error: {str(decrypt_err)}")
            file_bytes.seek(0)
            wb = load_workbook(file_bytes, read_only=True)
        
        ws = wb.active
        
        # Find header row (row with 'Employee ID' column)
        header_row = None
        headers = []
        for r in range(1, min(ws.max_row+1, 10)):
            for c in range(1, ws.max_column+1):
                v = ws.cell(r, c).value
                if v and str(v).strip() == 'Employee ID':
                    header_row = r
                    break
            if header_row:
                break
        
        if not header_row:
            raise HTTPException(status_code=400, detail="Could not find 'Employee ID' column header in the Excel file")
        
        # Read headers
        headers = [ws.cell(header_row, c).value for c in range(1, ws.max_column+1)]
        
        # Map columns
        col_mapping = {}
        for i, h in enumerate(headers):
            if h and str(h).strip() in COLUMN_MAP:
                col_mapping[i] = COLUMN_MAP[str(h).strip()]
        
        # Read data rows
        hashed_default = hash_password(default_password)
        created = 0
        updated = 0
        errors = []
        
        for r in range(header_row+1, ws.max_row+1):
            row_data = {}
            for c_idx, db_field in col_mapping.items():
                val = ws.cell(r, c_idx+1).value
                if db_field in DATE_FIELDS:
                    row_data[db_field] = _parse_date(val)
                else:
                    row_data[db_field] = _safe(val)
            
            emp_id = row_data.get('employee_id')
            if not emp_id:
                continue
            
            emp_id = emp_id.zfill(3) if emp_id.isdigit() else emp_id
            row_data['employee_id'] = emp_id
            
            # Handle location → branch_id
            location = row_data.pop('_location', None)
            if location:
                row_data['branch_id'] = BRANCH_MAP.get(location, 'HEADOFFICE')
            
            # Handle status → is_active
            status = row_data.pop('_status', None)
            row_data['is_active'] = (status == 'Y') if status else True
            
            # Set work_email same as email
            if row_data.get('email'):
                row_data['work_email'] = row_data['email']
            
            # Determine role
            row_data['role'] = _determine_role(row_data.get('designation'), emp_id)
            
            # Remove None values
            row_data = {k: v for k, v in row_data.items() if v is not None}
            row_data['updated_at'] = datetime.utcnow()
            
            try:
                existing = await db.users.find_one({"employee_id": emp_id})
                if existing:
                    await db.users.update_one({"employee_id": emp_id}, {"$set": row_data})
                    updated += 1
                else:
                    row_data['password'] = hashed_default
                    row_data['created_at'] = datetime.utcnow()
                    row_data['must_change_password'] = True
                    await db.users.insert_one(row_data)
                    created += 1
            except Exception as e:
                errors.append(f"Employee {emp_id}: {str(e)}")
        
        # Auto-create branches for any new locations
        branch_ids = await db.users.distinct("branch_id")
        for bid in branch_ids:
            if bid and not await db.branches.find_one({"branch_id": bid}):
                await db.branches.insert_one({
                    "branch_id": bid, "name": bid.replace('_',' ').title(),
                    "city": "UAE", "country": "UAE", "is_active": True
                })
        
        return {
            "message": f"Import complete. Created: {created}, Updated: {updated}",
            "created": created,
            "updated": updated,
            "errors": errors[:10] if errors else [],
            "total_processed": created + updated
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")


# ============ Excel Upload APIs ============
import io
from openpyxl import Workbook, load_workbook

@router.post("/excel/upload-targets")
async def upload_targets_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload targets from Excel. Columns: employee_id, branch_id, category, target_amount"""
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
            target = float(row_data.get('target_amount', 0) or 0)
            
            if not emp_id or not target:
                errors.append(f"Row {row_idx}: Missing employee_id or target_amount")
                continue
            
            await db.sales_targets.update_one(
                {"employee_id": emp_id, "category": category, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": branch_id,
                    "category": category,
                    "target_amount": target,
                    "month": month,
                    "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        
        return {"message": f"Targets uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")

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
    
    # Get employees for the selected branch (or all)
    query = {}
    if branch_id:
        query["branch_id"] = branch_id
    employees = await db.users.find(query, {"_id": 0, "employee_id": 1, "branch_id": 1, "name": 1, "role": 1}).to_list(1000)
    # Filter out non-employee roles for templates
    emp_list = [e for e in employees if e.get("role") not in ("superadmin",)]
    
    branch_label = branch_id or "ALL"
    
    if template_type == "targets":
        ws.title = "Targets"
        ws.append(["employee_id", "employee_name", "branch_id", "category", "target_amount"])
        if emp_list:
            for e in emp_list:
                ws.append([e["employee_id"], e.get("name",""), e.get("branch_id",""), "gold", 0])
        else:
            ws.append(["EMP001", "Sample Employee", branch_label, "gold", 500000])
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
    from openpyxl.styles import Font, PatternFill, Alignment
    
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
    ranking = []
    for branch in branches:
        bid = branch.get("branch_id")
        employees = await db.users.find({"branch_id": bid, "role": {"$nin": ["superadmin"]}}, {"_id": 0, "employee_id": 1}).to_list(500)
        emp_ids = [e["employee_id"] for e in employees]
        responses = []
        if emp_ids:
            resp_query = {"employee_id": {"$in": emp_ids}, "status": {"$in": ["approved", "pending_director_review", "pending_coo_review"]}}
            if date_filter:
                resp_query["submitted_at"] = date_filter
            responses = await db.responses.find(resp_query).to_list(1000)
        scores = [r.get("total_score", 0) for r in responses if r.get("total_score")]
        avg_score = sum(scores) / len(scores) if scores else 0
        # Get director/manager for this branch
        director = await db.users.find_one({"branch_id": bid, "role": "director"}, {"_id": 0, "name": 1, "employee_id": 1})
        if not director:
            director = await db.users.find_one({"branch_id": bid, "role": "manager"}, {"_id": 0, "name": 1, "employee_id": 1})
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
    employees = await db.users.find({"branch_id": branch_id, "role": {"$in": ["employee", "manager"]}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1}).to_list(500)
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
            except:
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


