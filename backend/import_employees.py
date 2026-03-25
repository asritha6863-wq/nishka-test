"""
Import real Nishka employee data from Excel into MongoDB.
Run from /app/backend: python3 import_employees.py
"""
import asyncio
import json
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
import os
import bcrypt

load_dotenv(Path(__file__).parent / '.env')
mongo_url = os.environ.get('MONGO_URL')
db_name = os.environ.get('DB_NAME')

client = AsyncIOMotorClient(mongo_url)
db = client[db_name]

def hash_password(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# Location → branch mapping
BRANCH_MAP = {
    'HO': 'HEADOFFICE',
    'Al Barsha': 'ALBARSHA',
    'Al Karama': 'ALKARAMA',
    'Hamdan': 'HAMDAN',
    'Meena Bazar': 'MEENABAZAR',
    'Mussafah': 'MUSSAFAH',
}

BRANCH_DETAILS = {
    'HEADOFFICE': {'name': 'Head Office', 'city': 'Dubai', 'country': 'UAE', 'is_active': True},
    'ALBARSHA': {'name': 'Al Barsha', 'city': 'Dubai', 'country': 'UAE', 'is_active': True},
    'ALKARAMA': {'name': 'Al Karama', 'city': 'Dubai', 'country': 'UAE', 'is_active': True},
    'HAMDAN': {'name': 'Hamdan', 'city': 'Abu Dhabi', 'country': 'UAE', 'is_active': True},
    'MEENABAZAR': {'name': 'Meena Bazar', 'city': 'Dubai', 'country': 'UAE', 'is_active': True},
    'MUSSAFAH': {'name': 'Mussafah', 'city': 'Abu Dhabi', 'country': 'UAE', 'is_active': True},
}

def determine_role(designation, emp_id):
    """Map designation to system role"""
    d = (designation or '').lower()
    if emp_id == '001':
        return 'chairman'
    if 'managing director' in d:
        return 'superadmin'
    if d.startswith('coo'):
        return 'coo'
    if 'director' in d:
        return 'director'
    if d.startswith('head-') or d.startswith('head '):
        return 'hod'
    if 'store manager' in d or d.startswith('manager'):
        return 'manager'
    if 'hr' in d or 'human resource' in d:
        return 'hr'
    return 'employee'

def safe_str(val):
    if val is None:
        return None
    return str(val).strip() if str(val).strip() else None

def parse_date(val):
    """Parse dates from various formats"""
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    # Try datetime object
    if isinstance(val, datetime):
        return val.strftime('%Y-%m-%d')
    # Try common date formats
    for fmt in ['%d-%b-%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y']:
        try:
            return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
        except:
            continue
    return s

async def main():
    # Load raw employee data
    with open('/tmp/employees_raw.json', 'r') as f:
        raw_employees = json.load(f)
    
    print(f"Loaded {len(raw_employees)} employees from Excel")
    
    # Step 1: Upsert branches
    print("\n--- Creating/Updating Branches ---")
    for branch_id, details in BRANCH_DETAILS.items():
        existing = await db.branches.find_one({"branch_id": branch_id})
        if existing:
            print(f"  Branch {branch_id} already exists, updating...")
            await db.branches.update_one({"branch_id": branch_id}, {"$set": details})
        else:
            branch_doc = {"branch_id": branch_id, **details}
            await db.branches.insert_one(branch_doc)
            print(f"  Created branch: {branch_id} ({details['name']})")
    
    # Step 2: Collect unique departments and upsert them
    print("\n--- Creating/Updating Departments ---")
    departments = set()
    for emp in raw_employees:
        dept = emp.get('Department')
        if dept:
            departments.add(dept)
    
    for dept_name in sorted(departments):
        dept_id = dept_name.upper().replace(' ', '_').replace('&', 'AND')
        existing = await db.departments.find_one({"department_id": dept_id})
        if not existing:
            await db.departments.insert_one({
                "department_id": dept_id,
                "name": dept_name,
                "is_active": True,
                "created_at": datetime.utcnow()
            })
            print(f"  Created department: {dept_name}")
    
    # Step 3: Import employees
    print("\n--- Importing Employees ---")
    default_password = hash_password('test123')
    created = 0
    updated = 0
    skipped = 0
    
    for emp in raw_employees:
        emp_id = safe_str(emp.get('Employee ID'))
        if not emp_id:
            skipped += 1
            continue
        
        # Pad employee ID to 3 digits
        emp_id = emp_id.zfill(3) if emp_id.isdigit() else emp_id
        
        name = safe_str(emp.get('Employee Name'))
        designation = safe_str(emp.get('Designation'))
        location = safe_str(emp.get('Location'))
        branch_id = BRANCH_MAP.get(location, 'HEADOFFICE') if location else 'HEADOFFICE'
        role = determine_role(designation, emp_id)
        
        user_doc = {
            "employee_id": emp_id,
            "name": name,
            "designation": designation,
            "role": role,
            "branch_id": branch_id,
            "department": safe_str(emp.get('Department')),
            "section": safe_str(emp.get('Section')),
            "division": safe_str(emp.get('Division')),
            "grade": safe_str(emp.get('Grade')),
            "date_of_joining": parse_date(emp.get('DOJ')),
            "country": safe_str(emp.get('Country')),
            "nationality": safe_str(emp.get('Nationality')),
            "gender": safe_str(emp.get('Gender')),
            "age": safe_str(emp.get('Age')),
            "employment_category": safe_str(emp.get('Employment Category')),
            "employment_type": safe_str(emp.get('EmploymentType')),
            "visa_type": safe_str(emp.get('VisaType')),
            "visa_company": safe_str(emp.get('VisaCompany')),
            "passport_number": safe_str(emp.get('PassportNo')),
            "passport_expiry": parse_date(emp.get('PassportExpiryDate')),
            "emirates_id": safe_str(emp.get('EmiratesID')),
            "emirates_id_expiry": parse_date(emp.get('IdExpiryDate')),
            "bank_name": safe_str(emp.get('Bank')),
            "iban": safe_str(emp.get('Iban No')),
            "mother_tongue": safe_str(emp.get('MotherTongue')),
            "mobile_number": safe_str(emp.get('Bussiness Contact')),
            "email": safe_str(emp.get('Bussiness Email')),
            "work_email": safe_str(emp.get('Bussiness Email')),
            "blood_group": safe_str(emp.get('BloodGroup')),
            "personal_email": safe_str(emp.get('Personal Email')),
            "personal_mobile": safe_str(emp.get('Personal Mobile')),
            "labour_id": safe_str(emp.get('Labour ID')),
            "labour_card_issue": parse_date(emp.get('Labour Card Issue Date')),
            "labour_card_expiry": parse_date(emp.get('Labour Card Expiry Date')),
            "mol_number": safe_str(emp.get('Mol No')),
            "religion": safe_str(emp.get('Religion')),
            "payroll_group": safe_str(emp.get('PayrollGroup')),
            "years_service": safe_str(emp.get('Y/S')),
            "is_active": emp.get('Status') == 'Y',
            "updated_at": datetime.utcnow(),
        }
        
        # Remove None values to avoid overwriting existing data
        user_doc = {k: v for k, v in user_doc.items() if v is not None}
        
        existing = await db.users.find_one({"employee_id": emp_id})
        if existing:
            # Update existing employee but preserve password
            await db.users.update_one(
                {"employee_id": emp_id},
                {"$set": user_doc}
            )
            updated += 1
        else:
            # Create new employee with default password
            user_doc["password"] = default_password
            user_doc["created_at"] = datetime.utcnow()
            user_doc["must_change_password"] = True
            await db.users.insert_one(user_doc)
            created += 1
    
    print(f"\n=== Import Complete ===")
    print(f"  Created: {created}")
    print(f"  Updated: {updated}")
    print(f"  Skipped: {skipped}")
    print(f"  Total processed: {created + updated + skipped}")
    
    # Verify
    total_users = await db.users.count_documents({})
    total_branches = await db.branches.count_documents({})
    total_depts = await db.departments.count_documents({})
    print(f"\n  DB Users: {total_users}")
    print(f"  DB Branches: {total_branches}")
    print(f"  DB Departments: {total_depts}")
    
    client.close()

if __name__ == '__main__':
    asyncio.run(main())
