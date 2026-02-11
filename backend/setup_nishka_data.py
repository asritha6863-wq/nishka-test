"""
Setup script for Nishka Jewellery Performance Management System
Creates 6 stores with full hierarchy and sample data
"""

import asyncio
import requests
import json
from datetime import datetime, timedelta

BASE_URL = "http://localhost:8001/api"

# Store data
STORES = [
    {"branch_id": "KARAMA", "name": "KARAMA BRANCH", "location": "Karama, Dubai"},
    {"branch_id": "BARSHA", "name": "BARSHA BRANCH", "location": "Al Barsha, Dubai"},
    {"branch_id": "MUSSAFFAH", "name": "MUSSAFFAH BRANCH", "location": "Mussaffah, Abu Dhabi"},
    {"branch_id": "HAMDAN", "name": "HAMDAN BRANCH", "location": "Hamdan Street, Abu Dhabi"},
    {"branch_id": "MEENA", "name": "MEENA BAZAAR BRANCH", "location": "Meena Bazaar, Dubai"},
    {"branch_id": "SAFARI", "name": "SAFARI MALL BRANCH", "location": "Safari Mall, Sharjah"},
]

# Product categories for forms
PRODUCT_CATEGORIES = [
    ("gold", "grams", "Gold Sales", 10000, 300000),  # weight target, GP target
    ("diamond", "aed", "Diamond Sales", 500000, None),
    ("precia", "grams", "Precia Sales", 2000, None),
    ("uncut", "grams", "Uncut Diamond Sales", 500, None),
    ("platinum", "grams", "Platinum Sales", 100, None),
    ("silver", "grams", "Silver Sales", 5000, None),
    ("scheme", "numbers", "Scheme Sales", 50, None),
    ("leads", "numbers", "Customer Leads", 10, None),
    ("google_reviews", "numbers", "Google Reviews", 20, None),
]

# Expense categories
EXPENSE_CATEGORIES = [
    ("marketing", "Marketing Budget", 50000),
    ("salary", "Salary Budget", 65000),
    ("rent", "Rent", 40000),
    ("tea_refreshment", "Tea & Refreshments", 2000),
]

# Departments master
DEPARTMENTS = [
    "Retail Sales",
    "HR",
    "Accounts",
    "Marketing",
    "Supply Chain",
    "Investment",
]


def create_branch(branch_data):
    """Create a branch"""
    try:
        response = requests.post(f"{BASE_URL}/branches", json=branch_data)
        if response.status_code == 200:
            print(f"✓ Created branch: {branch_data['name']}")
            return response.json()
        else:
            print(f"✗ Failed to create branch {branch_data['name']}: {response.text}")
            return None
    except Exception as e:
        print(f"✗ Error creating branch: {e}")
        return None

def create_user(user_data):
    """Create a user"""
    try:
        response = requests.post(f"{BASE_URL}/users", json=user_data)
        if response.status_code == 200:
            print(f"✓ Created user: {user_data['name']} ({user_data['role']})")
            return response.json()
        else:
            print(f"✗ Failed to create user {user_data['name']}: {response.text}")
            return None
    except Exception as e:
        print(f"✗ Error creating user: {e}")
        return None

def create_form(form_data, created_by):
    """Create a performance form"""
    try:
        response = requests.post(f"{BASE_URL}/forms?created_by={created_by}", json=form_data)
        if response.status_code == 200:
            print(f"✓ Created form: {form_data['title']}")
            return response.json()
        else:
            print(f"✗ Failed to create form: {response.text}")
            return None
    except Exception as e:
        print(f"✗ Error creating form: {e}")
        return None

def setup_nishka_system():
    """Main setup function"""
    print("\n" + "="*60)
    print("NISHKA JEWELLERY - SYSTEM SETUP")
    print("="*60 + "\n")
    
    # Step 1: Create branches
    print("\n[Step 1] Creating 6 Branches...")
    print("-" * 60)
    for store in STORES:
        create_branch(store)
    
    # Step 2: Create top management
    print("\n[Step 2] Creating Top Management...")
    print("-" * 60)
    
    chairman = create_user({
        "employee_id": "CHAIRMAN001",
        "name": "Chairman",
        "email": "chairman@nishka.ae",
        "password": "test123",
        "role": "chairman"
    })
    
    coo = create_user({
        "employee_id": "COO001",
        "name": "Javeed - COO",
        "email": "javeed@nishka.ae",
        "password": "test123",
        "role": "coo"
    })
    
    hr = create_user({
        "employee_id": "HR001",
        "name": "HR Manager",
        "email": "hr@nishka.ae",
        "password": "test123",
        "role": "hr"
    })
    
    # Step 2.5: Seed departments (master list)
    print("\n[Step 2.5] Seeding Departments...")
    print("-" * 60)
    for dept_name in DEPARTMENTS:
        try:
            resp = requests.post(
                f"{BASE_URL}/departments",
                params={"created_by": "HR001"},
                json={"name": dept_name},
            )
            if resp.status_code == 200:
                print(f"✓ Department: {dept_name}")
            else:
                # Allow already exists
                if "already" in resp.text.lower():
                    print(f"• Department exists: {dept_name}")
                else:
                    print(f"✗ Failed to create department {dept_name}: {resp.text}")
        except Exception as e:
            print(f"✗ Error creating department {dept_name}: {e}")

    # Step 3: Create directors, managers, and employees for each store
    print("\n[Step 3] Creating Store Hierarchy...")
    print("-" * 60)
    
    for i, store in enumerate(STORES, 1):
        branch_id = store["branch_id"]
        store_name = store["name"]
        
        print(f"\n  Setting up {store_name}...")
        
        # Create Director
        director = create_user({
            "employee_id": f"DIR{i:03d}",
            "name": f"{store_name.split()[0]} Director",
            "email": f"director{i}@nishka.ae",
            "password": "test123",
            "role": "director",
            "branch_id": branch_id,
            "department": "Management"
        })
        
        # Create Manager
        manager = create_user({
            "employee_id": f"MGR{i:03d}",
            "name": f"{store_name.split()[0]} Manager",
            "email": f"manager{i}@nishka.ae",
            "password": "test123",
            "role": "manager",
            "branch_id": branch_id,
            "director_id": f"DIR{i:03d}",
            "department": "Sales"
        })
        
        # Create 3 employees per store
        for j in range(1, 4):
            emp_num = (i - 1) * 3 + j
            employee = create_user({
                "employee_id": f"EMP{emp_num:03d}",
                "name": f"{store_name.split()[0]} Employee {j}",
                "email": f"emp{emp_num}@nishka.ae",
                "password": "test123",
                "role": "employee",
                "branch_id": branch_id,
                "manager_id": f"MGR{i:03d}",
                "director_id": f"DIR{i:03d}",
                "department": "Sales"
            })
    
    # Step 4: Create sample monthly performance form
    print("\n[Step 4] Creating Sample Monthly Performance Form...")
    print("-" * 60)
    
    questions = []
    order = 0
    
    # Sales target questions (9 product categories)
    for category, unit, title, target, gp_target in PRODUCT_CATEGORIES:
        questions.append({
            "question_text": f"{title} Target Achievement",
            "question_type": "sales_target",
            "product_category": category,
            "measurement_unit": unit,
            "max_marks": 15 if category in ["gold", "diamond"] else 10,
            "weightage": 1.0,
            "is_mandatory": True,
            "order_index": order,
            "cap_percentage": 120.0
        })
        order += 1
        
        # Add GP target for gold
        if category == "gold" and gp_target:
            questions.append({
                "question_text": f"{title} Gross Profit Target",
                "question_type": "gp_target",
                "product_category": f"{category}_gp",
                "measurement_unit": "aed",
                "max_marks": 10,
                "weightage": 1.0,
                "is_mandatory": True,
                "order_index": order,
                "cap_percentage": 120.0
            })
            order += 1
    
    # Expense questions (for directors)
    for expense_key, expense_title, budget in EXPENSE_CATEGORIES:
        questions.append({
            "question_text": f"{expense_title} - Actual Spend",
            "question_type": "expense_target",
            "product_category": expense_key,
            "measurement_unit": "aed",
            "max_marks": 5,
            "weightage": 1.0,
            "is_mandatory": True,
            "order_index": order,
            "optimal_min": 90.0,
            "optimal_max": 100.0,
            "overspend_max": 150.0,
            "overspend_marks_percentage": 75.0
        })
        order += 1
    
    form_data = {
        "title": "February 2025 - Monthly Performance Review",
        "description": "Comprehensive monthly performance assessment for all Nishka Jewellery stores",
        "form_type": "monthly",
        "questions": questions
    }
    
    create_form(form_data, "HR001")
    
    print("\n" + "="*60)
    print("✓ SETUP COMPLETE!")
    print("="*60)
    print("\nCreated:")
    print(f"  - 6 Branches (Stores)")
    print(f"  - 3 Top Management (Chairman, COO, HR)")
    print(f"  - 6 Store Directors")
    print(f"  - 6 Store Managers")
    print(f"  - 18 Employees (3 per store)")
    print(f"  - 1 Comprehensive Monthly Form")
    print(f"\nTotal Users: 33")
    print("\nLogin Credentials:")
    print("  Chairman: CHAIRMAN001 / test123")
    print("  COO: COO001 / test123")
    print("  HR: HR001 / test123")
    print("  Directors: DIR001-DIR006 / test123")
    print("  Managers: MGR001-MGR006 / test123")
    print("  Employees: EMP001-EMP018 / test123")
    print("\n" + "="*60 + "\n")

if __name__ == "__main__":
    setup_nishka_system()
