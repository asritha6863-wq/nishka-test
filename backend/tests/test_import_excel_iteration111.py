"""
Iteration 111: Test Import Excel Functionality and Employee Data Verification
Tests:
- Dashboard total user count (154 = 120 active + 34 resigned)
- Employee Management page data
- Import Excel endpoint
- Next ID endpoint (should return 170)
- Resigned employees status
- Employee data quality (imported fields)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDashboardAndUserCounts:
    """Test dashboard and user count verification"""
    
    def test_total_user_count(self):
        """Verify total user count is 154 (120 active + 34 resigned)"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        users = response.json()
        assert isinstance(users, list), "Response should be a list"
        assert len(users) == 154, f"Expected 154 total users, got {len(users)}"
        print(f"✓ Total users: {len(users)}")
    
    def test_active_user_count(self):
        """Verify active user count is 120"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        users = response.json()
        active_users = [u for u in users if u.get('is_active', True)]
        assert len(active_users) == 120, f"Expected 120 active users, got {len(active_users)}"
        print(f"✓ Active users: {len(active_users)}")
    
    def test_inactive_user_count(self):
        """Verify inactive/resigned user count is 34"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        users = response.json()
        inactive_users = [u for u in users if not u.get('is_active', True)]
        assert len(inactive_users) == 34, f"Expected 34 inactive users, got {len(inactive_users)}"
        print(f"✓ Inactive/Resigned users: {len(inactive_users)}")


class TestNextIdEndpoint:
    """Test auto-increment employee ID functionality"""
    
    def test_next_id_returns_170(self):
        """Verify next ID is 170 (max is 169)"""
        response = requests.get(f"{BASE_URL}/api/employees/next-id")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'next_number' in data, "Response should have next_number"
        assert 'next_id' in data, "Response should have next_id"
        assert data['next_number'] == 170, f"Expected next_number=170, got {data['next_number']}"
        assert data['next_id'] == '170', f"Expected next_id='170', got {data['next_id']}"
        print(f"✓ Next ID: {data['next_id']} (number: {data['next_number']})")


class TestImportExcelEndpoint:
    """Test Import Excel endpoint availability"""
    
    def test_import_endpoint_exists(self):
        """Verify POST /api/employees/import-excel endpoint exists"""
        # Send empty request to check endpoint exists (will return 422 for missing file)
        response = requests.post(f"{BASE_URL}/api/employees/import-excel")
        # 422 = Unprocessable Entity (missing file) - endpoint exists
        # 404 = Not Found - endpoint doesn't exist
        assert response.status_code in [422, 400], f"Expected 422 or 400 (endpoint exists), got {response.status_code}"
        print(f"✓ Import Excel endpoint exists (status: {response.status_code})")


class TestResignedEmployeesStatus:
    """Test resigned employees have correct status"""
    
    def test_resigned_employees_are_inactive(self):
        """Verify all resigned employees have is_active=False and status='inactive'"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        users = response.json()
        inactive_users = [u for u in users if not u.get('is_active', True)]
        
        for user in inactive_users:
            assert user.get('is_active') == False, f"User {user.get('employee_id')} should have is_active=False"
            # Status can be 'inactive' or 'resigned'
            status = user.get('status', '')
            assert status in ['inactive', 'resigned', ''], f"User {user.get('employee_id')} has unexpected status: {status}"
        
        print(f"✓ All {len(inactive_users)} resigned employees have correct inactive status")


class TestEmployeeDataQuality:
    """Test imported employee data quality"""
    
    def test_employees_have_required_fields(self):
        """Verify employees have required fields populated"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        users = response.json()
        
        # Check a sample of employees for required fields
        required_fields = ['employee_id', 'name', 'role']
        missing_fields_count = 0
        
        for user in users:
            for field in required_fields:
                if not user.get(field):
                    missing_fields_count += 1
                    print(f"  Warning: User {user.get('employee_id', 'unknown')} missing {field}")
        
        assert missing_fields_count == 0, f"Found {missing_fields_count} missing required fields"
        print(f"✓ All {len(users)} employees have required fields (employee_id, name, role)")
    
    def test_sample_employee_data_quality(self):
        """Verify sample employee has imported data fields"""
        # Get employee 001 (Chairman - should have full data)
        response = requests.get(f"{BASE_URL}/api/users/001")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        user = response.json()
        
        # Check imported fields
        assert user.get('employee_id') == '001', "Employee ID should be 001"
        assert user.get('name'), "Name should be populated"
        assert user.get('designation'), "Designation should be populated"
        assert user.get('department'), "Department should be populated"
        assert user.get('nationality'), "Nationality should be populated"
        
        print(f"✓ Employee 001 data quality verified:")
        print(f"  - Name: {user.get('name')}")
        print(f"  - Designation: {user.get('designation')}")
        print(f"  - Department: {user.get('department')}")
        print(f"  - Nationality: {user.get('nationality')}")
        print(f"  - Passport: {user.get('passport_number', 'N/A')}")
        print(f"  - Emirates ID: {user.get('emirates_id', 'N/A')}")
        print(f"  - Bank: {user.get('bank_name', 'N/A')}")
        print(f"  - IBAN: {user.get('iban', 'N/A')[:20] + '...' if user.get('iban') else 'N/A'}")


class TestEmployeeSearchAndFilter:
    """Test search and filter functionality"""
    
    def test_filter_by_role(self):
        """Test filtering employees by role"""
        response = requests.get(f"{BASE_URL}/api/users?role=manager")
        assert response.status_code == 200
        
        users = response.json()
        for user in users:
            assert user.get('role') == 'manager', f"Expected role=manager, got {user.get('role')}"
        
        print(f"✓ Role filter works: {len(users)} managers found")
    
    def test_filter_by_branch(self):
        """Test filtering employees by branch"""
        response = requests.get(f"{BASE_URL}/api/users?branch_id=HO")
        assert response.status_code == 200
        
        users = response.json()
        for user in users:
            assert user.get('branch_id') == 'HO', f"Expected branch_id=HO, got {user.get('branch_id')}"
        
        print(f"✓ Branch filter works: {len(users)} HO employees found")


class TestBranchesAndDepartments:
    """Test branches and departments endpoints"""
    
    def test_branches_endpoint(self):
        """Verify branches endpoint returns data"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        
        branches = response.json()
        assert isinstance(branches, list), "Branches should be a list"
        assert len(branches) > 0, "Should have at least one branch"
        print(f"✓ Branches endpoint: {len(branches)} branches")
    
    def test_departments_endpoint(self):
        """Verify departments endpoint returns data"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        
        departments = response.json()
        assert isinstance(departments, list), "Departments should be a list"
        print(f"✓ Departments endpoint: {len(departments)} departments")


class TestSpecificEmployeeProfiles:
    """Test specific employee profile data"""
    
    def test_get_employee_full_profile(self):
        """Test GET /api/employees/{id}/full endpoint"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        user = response.json()
        assert user.get('employee_id') == '001'
        assert user.get('name')
        print(f"✓ Full profile endpoint works for employee 001")
    
    def test_resigned_employee_profile(self):
        """Test a resigned employee has correct status"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        users = response.json()
        resigned = [u for u in users if not u.get('is_active', True)]
        
        if resigned:
            emp = resigned[0]
            emp_id = emp.get('employee_id')
            
            # Get full profile
            profile_res = requests.get(f"{BASE_URL}/api/users/{emp_id}")
            assert profile_res.status_code == 200
            
            profile = profile_res.json()
            assert profile.get('is_active') == False, "Resigned employee should be inactive"
            print(f"✓ Resigned employee {emp_id} ({profile.get('name')}) verified as inactive")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
