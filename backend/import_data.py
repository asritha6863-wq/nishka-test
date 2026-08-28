"""
Full data import script for Nishka One HRMS.
Imports employees, departments, and branches from Excel files.
Password for all users: "1"
"""
import asyncio
import os
import pandas as pd
from motor.motor_asyncio import AsyncIOMotorClient
from passlib.context import CryptContext
from datetime import datetime

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'nishka_one')
DEFAULT_PASSWORD = pwd_context.hash("1")

# Role mapping based on designation
def map_role(designation):
    d = (designation or '').lower()
    if 'chairman' in d:
        return 'chairman'
    if 'managing director' in d:
        return 'md'
    if 'coo' in d:
        return 'coo'
    if 'director' in d:
        return 'director'
    if 'head-' in d or 'store director' in d:
        return 'director'
    if 'manager' in d or 'deputy manager' in d or 'assistant manager' in d or 'store manager' in d:
        return 'manager'
    if 'human resources' in d:
        return 'hr'
    return 'staff'

def safe_str(val):
    if pd.isna(val) or val is None:
        return ''
    return str(val).strip()

def safe_date(val):
    if pd.isna(val) or val is None:
        return ''
    if isinstance(val, datetime):
        return val.strftime('%Y-%m-%d')
    s = str(val).strip()
    if not s or s == '-' or s == 'nan':
        return ''
    # Try parsing common date formats
    for fmt in ['%d-%b-%Y', '%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y']:
        try:
            return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
        except Exception:
            pass
    return s

def safe_num(val, default=0):
    if pd.isna(val) or val is None:
        return default
    try:
        return float(val)
    except Exception:
        return default

async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    
    # Read Excel files
    df_emp = pd.read_excel('/tmp/employees.xlsx', sheet_name='Sheet1', header=1)
    df_sal = pd.read_excel('/tmp/salary_decrypted.xlsx', sheet_name='Salary Structure Report', header=4)
    
    print(f"Employees file: {len(df_emp)} rows")
    print(f"Salary file: {len(df_sal)} rows")
    
    # Build salary lookup by EmployeeID
    sal_lookup = {}
    for _, row in df_sal.iterrows():
        eid = row.get('EmployeeID')
        if pd.notna(eid):
            sal_lookup[int(eid)] = row
    
    # ========== 1. Create Departments ==========
    departments = sorted(df_emp['Department'].dropna().unique())
    await db.departments.delete_many({})
    dept_docs = []
    for i, dept in enumerate(departments):
        dept_docs.append({
            "department_id": f"DEPT-{i+1:03d}",
            "name": dept,
            "status": "active",
            "created_at": datetime.utcnow().isoformat()
        })
    if dept_docs:
        await db.departments.insert_many(dept_docs)
    print(f"Created {len(dept_docs)} departments: {[d['name'] for d in dept_docs]}")
    
    # ========== 2. Create Branches ==========
    locations = sorted(df_emp['Location'].dropna().unique())
    await db.branches.delete_many({})
    branch_docs = []
    # Map location codes to full names
    location_names = {
        'HO': 'Head Office',
        'AL Karama': 'Al Karama',
        'Al Barsha': 'Al Barsha',
        'Hamdan': 'Hamdan',
        'Meena Bazar': 'Meena Bazar',
        'Mussafah': 'Mussafah'
    }
    for i, loc in enumerate(locations):
        branch_docs.append({
            "branch_id": loc,
            "name": location_names.get(loc, loc),
            "location": "UAE",
            "status": "active",
            "created_at": datetime.utcnow().isoformat()
        })
    if branch_docs:
        await db.branches.insert_many(branch_docs)
    print(f"Created {len(branch_docs)} branches: {[b['branch_id'] for b in branch_docs]}")
    
    # ========== 3. Import Employees ==========
    await db.users.delete_many({})
    
    users = []
    for _, row in df_emp.iterrows():
        raw_eid = row.get('Employee ID')
        if pd.isna(raw_eid):
            continue
        eid = f"{int(raw_eid):03d}"
        
        name = safe_str(row.get('Employee Name'))
        designation = safe_str(row.get('Designation'))
        role = map_role(designation)
        
        # Split name into parts
        name_parts = name.split() if name else []
        first_name = name_parts[0] if len(name_parts) > 0 else ''
        last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ''
        
        # Get salary data
        sal = sal_lookup.get(int(raw_eid), {})
        basic = safe_num(sal.get('Basic') if isinstance(sal, pd.Series) else 0)
        hra = safe_num(sal.get('Hra') if isinstance(sal, pd.Series) else 0)
        transport = safe_num(sal.get('Transportation Allowance') if isinstance(sal, pd.Series) else 0)
        other_allow = safe_num(sal.get('Other Allowance') if isinstance(sal, pd.Series) else 0)
        gross = safe_num(sal.get('Gross Pay') if isinstance(sal, pd.Series) else 0)
        monthly_ctc = safe_num(sal.get('Monthly CTC') if isinstance(sal, pd.Series) else 0)
        yearly_ctc = safe_num(sal.get('Yearly CTC') if isinstance(sal, pd.Series) else 0)
        salary_structure = safe_str(sal.get('Salary Structure') if isinstance(sal, pd.Series) else '')
        emp_category_sal = safe_str(sal.get('Category') if isinstance(sal, pd.Series) else '')
        
        user_doc = {
            "employee_id": eid,
            "password": DEFAULT_PASSWORD,
            "name": name,
            "first_name": first_name,
            "last_name": last_name,
            "designation": designation,
            "role": role,
            "grade": safe_str(row.get('Grade')),
            "date_of_joining": safe_date(row.get('DOJ')),
            "division": safe_str(row.get('Division')),
            "department": safe_str(row.get('Department')),
            "section": safe_str(row.get('Section')),
            "branch_id": safe_str(row.get('Location')),
            "status": safe_str(row.get('Status')).lower() if safe_str(row.get('Status')) else 'active',
            "country": safe_str(row.get('Country')),
            "payroll_group": safe_str(row.get('PayrollGroup')),
            "nationality": safe_str(row.get('Nationality')),
            "years_of_service": safe_str(row.get('Y/S')),
            "gender": safe_str(row.get('Gender')).lower() if safe_str(row.get('Gender')) else '',
            "age": int(safe_num(row.get('Age'))) if safe_num(row.get('Age')) > 0 else None,
            "employment_category": safe_str(row.get('Employment Category')),
            "employment_type": safe_str(row.get('EmploymentType')),
            "visa_type": safe_str(row.get('VisaType')),
            "visa_company": safe_str(row.get('VisaCompany')),
            "passport_number": safe_str(row.get('PassportNo')),
            "passport_expiry": safe_date(row.get('PassportExpiryDate')),
            "emirates_id": safe_str(row.get('EmiratesID')),
            "emirates_id_expiry": safe_date(row.get('IdExpiryDate')),
            "bank_name": safe_str(row.get('Bank')),
            "iban": safe_str(row.get('Iban No')),
            "mother_tongue": safe_str(row.get('MotherTongue')),
            "work_phone": safe_str(row.get('Bussiness Contact')),
            "work_email": safe_str(row.get('Bussiness Email')),
            "blood_group": safe_str(row.get('BloodGroup')),
            "personal_email": safe_str(row.get('Personal Email')),
            "mobile_number": safe_str(row.get('Personal Mobile')),
            "labour_id": safe_str(row.get('Labour ID')),
            "labour_card_issue_date": safe_date(row.get('Labour Card Issue Date')),
            "labour_card_expiry": safe_date(row.get('Labour Card Expiry Date')),
            "mol_number": safe_str(row.get('Mol No')),
            "religion": safe_str(row.get('Religion')),
            # Salary fields from salary structure report
            "basic_salary": basic,
            "housing_allowance": hra,
            "transport_allowance": transport,
            "other_allowance": other_allow,
            "gross_pay": gross,
            "monthly_ctc": monthly_ctc,
            "yearly_ctc": yearly_ctc,
            "salary_structure": salary_structure,
            # Empty fields for future use
            "passport_issue_date": "",
            "passport_issue_country": "",
            "emirates_id_issue_date": "",
            "visa_number": "",
            "visa_issue_date": "",
            "visa_expiry": "",
            "reviewer_1": "",
            "reviewer_2": "",
            "reviewer_3": "",
            "manager_id": "",
            "director_id": "",
            "hod_id": "",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }
        users.append(user_doc)
    
    # Add superadmin
    users.append({
        "employee_id": "superadmin",
        "password": DEFAULT_PASSWORD,
        "name": "Super Admin",
        "first_name": "Super",
        "last_name": "Admin",
        "designation": "System Administrator",
        "role": "superadmin",
        "department": "IT",
        "branch_id": "HO",
        "status": "active",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat()
    })
    
    if users:
        await db.users.insert_many(users)
    print(f"Imported {len(users)} users (112 employees + superadmin)")
    
    # ========== 4. Verify ==========
    total = await db.users.count_documents({})
    depts = await db.departments.count_documents({})
    branches_count = await db.branches.count_documents({})
    print(f"\nFinal counts - Users: {total}, Departments: {depts}, Branches: {branches_count}")
    
    # Verify key users
    for eid in ['001', '002', '007', '110', 'superadmin']:
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1})
        print(f"  {eid}: {u}")
    
    client.close()

asyncio.run(main())
