#!/usr/bin/env python3
"""
Enhanced Profile Picture Testing - Create test user in BRANCH_001 and retest sales endpoint
"""

import requests
import json
import base64
import uuid
from datetime import datetime

# Base URL for API testing
BASE_URL = "https://retail-analytics-hub-18.preview.emergentagent.com/api"

def generate_test_image_base64():
    """Generate a small test image in base64 format (1x1 pixel PNG)"""
    return "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="

def login_hr():
    """Login as HR user"""
    session = requests.Session()
    response = session.post(f"{BASE_URL}/login", json={
        "employee_id": "HR001",
        "password": "test123"
    })
    
    if response.status_code == 200:
        print("✅ HR Login successful")
        return session
    else:
        print(f"❌ HR Login failed: {response.status_code} - {response.text}")
        return None

def create_branch_user_with_profile(session):
    """Create a user in BRANCH_001 with profile picture"""
    test_employee_id = f"BRANCH{uuid.uuid4().hex[:6].upper()}"
    test_image_base64 = generate_test_image_base64()
    
    user_data = {
        "employee_id": test_employee_id,
        "name": "Branch Test User", 
        "email": f"{test_employee_id.lower()}@jewelry.com",
        "password": "testpass123",
        "role": "employee",
        "branch_id": "BRANCH_001",
        "manager_id": "MGR001",
        "director_id": "DIR001",
        "department": "Retail Sales",
        "profile_picture": test_image_base64
    }
    
    response = session.post(f"{BASE_URL}/users", json=user_data)
    
    if response.status_code == 200:
        print(f"✅ Created test user {test_employee_id} in BRANCH_001 with profile picture")
        return test_employee_id
    else:
        print(f"❌ Failed to create user: {response.status_code} - {response.text}")
        return None

def test_sales_endpoint_with_user(session):
    """Test the sales endpoint now that we have users in BRANCH_001"""
    response = session.get(f"{BASE_URL}/sales/store/BRANCH_001", 
                          params={"period": "month"})
    
    if response.status_code == 200:
        sales_data = response.json()
        print("✅ Sales endpoint accessible")
        
        if "employee_breakdown" in sales_data:
            employee_breakdown = sales_data["employee_breakdown"]
            print(f"📊 Found {len(employee_breakdown)} employees in breakdown")
            
            if len(employee_breakdown) > 0:
                # Check profile picture fields
                employees_with_pic_field = [emp for emp in employee_breakdown if "profile_picture" in emp]
                employees_with_actual_pic = [emp for emp in employee_breakdown if emp.get("profile_picture")]
                
                print(f"👤 Employees with profile_picture field: {len(employees_with_pic_field)}")
                print(f"🖼️  Employees with actual profile pictures: {len(employees_with_actual_pic)}")
                
                # Show sample employee data structure
                if len(employee_breakdown) > 0:
                    sample_emp = employee_breakdown[0]
                    print("📋 Sample employee structure:")
                    for key in sample_emp.keys():
                        value = sample_emp[key]
                        if key == "profile_picture" and value:
                            print(f"   {key}: [base64 data present - length {len(value)}]")
                        else:
                            print(f"   {key}: {value}")
                
                return len(employees_with_pic_field) > 0
            else:
                print("⚠️  No employees found in employee_breakdown")
                return False
        else:
            print("❌ employee_breakdown field missing from response")
            return False
    else:
        print(f"❌ Sales endpoint failed: {response.status_code} - {response.text}")
        return False

def main():
    print("🔍 ENHANCED PROFILE PICTURE TESTING - SALES ENDPOINT")
    print("=" * 60)
    
    # Login
    session = login_hr()
    if not session:
        return
    
    # Create test user in BRANCH_001
    created_user = create_branch_user_with_profile(session)
    if not created_user:
        return
    
    print("\n📊 Testing sales endpoint with users in BRANCH_001:")
    success = test_sales_endpoint_with_user(session)
    
    if success:
        print("\n✅ PROFILE PICTURE FEATURE IN SALES ENDPOINT: WORKING")
    else:
        print("\n❌ PROFILE PICTURE FEATURE IN SALES ENDPOINT: NEEDS ATTENTION")
    
    print(f"\n🗑️  Test user created: {created_user}")

if __name__ == "__main__":
    main()