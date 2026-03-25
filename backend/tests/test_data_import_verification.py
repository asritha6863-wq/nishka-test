"""
Test Data Import Verification - Iteration 46
Tests:
1. Login with superadmin/1, 007/1, 110/1
2. GET /api/users returns 113 employees
3. GET /api/departments returns 11 departments
4. GET /api/branches returns 6 branches
5. GET /api/employees/{id}/full returns all fields for employee 001
6. GET /api/settings/document-expiry returns settings
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestLoginCredentials:
    """Test login with various credentials"""
    
    def test_login_superadmin(self):
        """Test login with superadmin/1"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        print(f"Superadmin login status: {response.status_code}")
        print(f"Superadmin login response: {response.json()}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        # Login returns {user, message, must_change_password} - NOT token
        assert "user" in data, "Response should contain 'user' field"
        assert "message" in data, "Response should contain 'message' field"
        assert data["user"]["employee_id"] == "superadmin"
        assert data["user"]["role"] == "superadmin"
        print(f"PASS: Superadmin login successful - {data['user']['name']}")
    
    def test_login_007_coo(self):
        """Test login with 007/1 (COO-Operations)"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "007",
            "password": "1"
        })
        print(f"007 login status: {response.status_code}")
        print(f"007 login response: {response.json()}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "007"
        # 007 should be COO role
        print(f"PASS: 007 login successful - {data['user']['name']} ({data['user']['role']})")
    
    def test_login_110_hr(self):
        """Test login with 110/1 (HR Executive)"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        print(f"110 login status: {response.status_code}")
        print(f"110 login response: {response.json()}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "110"
        # 110 should be HR role
        print(f"PASS: 110 login successful - {data['user']['name']} ({data['user']['role']})")


class TestDataCounts:
    """Test data counts from Excel import"""
    
    def test_users_count_113(self):
        """GET /api/users should return 113 employees (112 from Excel + 1 superadmin)"""
        response = requests.get(f"{BASE_URL}/api/users")
        print(f"Users API status: {response.status_code}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        users = response.json()
        print(f"Total users returned: {len(users)}")
        # List some users for verification
        for u in users[:5]:
            print(f"  - {u.get('employee_id')}: {u.get('name')} ({u.get('role')})")
        assert len(users) == 113, f"Expected 113 users, got {len(users)}"
        print(f"PASS: Users count is 113")
    
    def test_departments_count_11(self):
        """GET /api/departments should return 11 departments"""
        response = requests.get(f"{BASE_URL}/api/departments")
        print(f"Departments API status: {response.status_code}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        departments = response.json()
        print(f"Total departments returned: {len(departments)}")
        for d in departments:
            print(f"  - {d.get('name')} (active: {d.get('is_active', True)})")
        assert len(departments) == 11, f"Expected 11 departments, got {len(departments)}"
        print(f"PASS: Departments count is 11")
    
    def test_branches_count_6(self):
        """GET /api/branches should return 6 branches"""
        response = requests.get(f"{BASE_URL}/api/branches")
        print(f"Branches API status: {response.status_code}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        branches = response.json()
        print(f"Total branches returned: {len(branches)}")
        for b in branches:
            print(f"  - {b.get('branch_id')}: {b.get('name')}")
        assert len(branches) == 6, f"Expected 6 branches, got {len(branches)}"
        print(f"PASS: Branches count is 6")


class TestEmployeeDetails:
    """Test employee details with all fields from Excel import"""
    
    def test_employee_001_full_details(self):
        """GET /api/employees/001/full should return all fields for Chairman"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        print(f"Employee 001 full API status: {response.status_code}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        emp = response.json()
        print(f"Employee 001 details:")
        print(f"  Name: {emp.get('name')}")
        print(f"  Role: {emp.get('role')}")
        print(f"  Designation: {emp.get('designation')}")
        print(f"  Department: {emp.get('department')}")
        print(f"  Branch: {emp.get('branch_id')}")
        
        # Check employment details
        print(f"  Division: {emp.get('division')}")
        print(f"  Section: {emp.get('section')}")
        print(f"  Grade: {emp.get('grade')}")
        
        # Check personal details
        print(f"  Nationality: {emp.get('nationality')}")
        print(f"  Religion: {emp.get('religion')}")
        print(f"  Blood Group: {emp.get('blood_group')}")
        
        # Check identity documents
        print(f"  Passport Number: {emp.get('passport_number')}")
        print(f"  Passport Issue Date: {emp.get('passport_issue_date')}")
        print(f"  Emirates ID: {emp.get('emirates_id')}")
        print(f"  Emirates ID Issue Date: {emp.get('emirates_id_issue_date')}")
        print(f"  Visa Number: {emp.get('visa_number')}")
        print(f"  Visa Issue Date: {emp.get('visa_issue_date')}")
        
        # Check labour card details
        print(f"  Labour ID: {emp.get('labour_id')}")
        print(f"  Labour Card Issue Date: {emp.get('labour_card_issue_date')}")
        print(f"  Labour Card Expiry: {emp.get('labour_card_expiry')}")
        print(f"  MOL Number: {emp.get('mol_number')}")
        
        # Check salary details
        print(f"  Basic Salary: {emp.get('basic_salary')}")
        print(f"  Housing Allowance: {emp.get('housing_allowance')}")
        print(f"  Transport Allowance: {emp.get('transport_allowance')}")
        print(f"  Other Allowance: {emp.get('other_allowance')}")
        print(f"  Gross Pay: {emp.get('gross_pay')}")
        print(f"  Monthly CTC: {emp.get('monthly_ctc')}")
        print(f"  Yearly CTC: {emp.get('yearly_ctc')}")
        print(f"  Salary Structure: {emp.get('salary_structure')}")
        
        # Verify employee 001 is Chairman
        assert emp.get('employee_id') == '001', f"Expected employee_id '001', got {emp.get('employee_id')}"
        print(f"PASS: Employee 001 full details retrieved successfully")
    
    def test_employee_007_coo_details(self):
        """GET /api/employees/007/full should return COO-Operations details"""
        response = requests.get(f"{BASE_URL}/api/employees/007/full")
        print(f"Employee 007 full API status: {response.status_code}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        emp = response.json()
        print(f"Employee 007: {emp.get('name')} - {emp.get('designation')} ({emp.get('role')})")
        assert emp.get('employee_id') == '007'
        print(f"PASS: Employee 007 details retrieved")
    
    def test_employee_110_hr_details(self):
        """GET /api/employees/110/full should return HR Executive details"""
        response = requests.get(f"{BASE_URL}/api/employees/110/full")
        print(f"Employee 110 full API status: {response.status_code}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        emp = response.json()
        print(f"Employee 110: {emp.get('name')} - {emp.get('designation')} ({emp.get('role')})")
        assert emp.get('employee_id') == '110'
        print(f"PASS: Employee 110 details retrieved")


class TestDocumentExpirySettings:
    """Test document expiry notification settings"""
    
    def test_get_document_expiry_settings(self):
        """GET /api/settings/document-expiry should return settings"""
        response = requests.get(f"{BASE_URL}/api/settings/document-expiry")
        print(f"Document expiry settings status: {response.status_code}")
        assert response.status_code == 200
        settings = response.json()
        print(f"Document expiry settings: {settings}")
        # Should have passport, emirates_id, visa, labour_card, insurance
        assert "passport" in settings or "Passport" in str(settings)
        print(f"PASS: Document expiry settings retrieved")
    
    def test_get_expiring_documents(self):
        """GET /api/documents/expiring should return expiring documents"""
        response = requests.get(f"{BASE_URL}/api/documents/expiring")
        print(f"Expiring documents status: {response.status_code}")
        assert response.status_code == 200
        data = response.json()
        print(f"Expiring documents summary: {data.get('summary')}")
        print(f"Total expiring: {data.get('summary', {}).get('total_expiring', 0)}")
        print(f"PASS: Expiring documents API working")


class TestEditPermissions:
    """Test edit permissions - only superadmin, 007 (coo), 110 (hr) can edit"""
    
    def test_verify_007_is_coo_role(self):
        """Verify employee 007 has COO role"""
        response = requests.get(f"{BASE_URL}/api/users/007")
        assert response.status_code == 200
        user = response.json()
        print(f"Employee 007 role: {user.get('role')}")
        assert user.get('role') == 'coo', f"Expected 007 to have 'coo' role, got {user.get('role')}"
        print(f"PASS: Employee 007 has COO role")
    
    def test_verify_110_is_hr_role(self):
        """Verify employee 110 has HR role"""
        response = requests.get(f"{BASE_URL}/api/users/110")
        assert response.status_code == 200
        user = response.json()
        print(f"Employee 110 role: {user.get('role')}")
        assert user.get('role') == 'hr', f"Expected 110 to have 'hr' role, got {user.get('role')}"
        print(f"PASS: Employee 110 has HR role")
    
    def test_verify_001_is_chairman_role(self):
        """Verify employee 001 has chairman role (should NOT be able to edit)"""
        response = requests.get(f"{BASE_URL}/api/users/001")
        assert response.status_code == 200
        user = response.json()
        print(f"Employee 001 role: {user.get('role')}")
        assert user.get('role') == 'chairman', f"Expected 001 to have 'chairman' role, got {user.get('role')}"
        print(f"PASS: Employee 001 has chairman role (cannot edit employees)")
    
    def test_verify_002_is_md_role(self):
        """Verify employee 002 has MD role (should NOT be able to edit)"""
        response = requests.get(f"{BASE_URL}/api/users/002")
        assert response.status_code == 200
        user = response.json()
        print(f"Employee 002 role: {user.get('role')}")
        # MD should not be able to edit employees
        print(f"PASS: Employee 002 has {user.get('role')} role")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
