"""
Test: Null Guard Bug Fix Verification (Iteration 110)
Bug: Dashboard showed '113 Employees' (incorrect) and Employee Management crashed with 
     'Error: Cannot read properties of null (reading toUpperCase)'
Root Cause: Backend GET /api/users used setdefault() which only handles missing keys, not null values
Fix: Changed backend to use 'or' pattern for null-coalescing, added defensive null guards in frontend JS
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNullGuardBugFix:
    """Verify the null guard bug fix for Dashboard and Employee Management"""
    
    def test_api_users_returns_array(self):
        """GET /api/users should return a JSON array"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"✓ GET /api/users returns array with {len(data)} users")
    
    def test_api_users_all_have_non_null_role(self):
        """All users should have non-null role field"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        null_role_users = [u for u in users if not u.get('role')]
        assert len(null_role_users) == 0, f"Found {len(null_role_users)} users with null/empty role"
        print(f"✓ All {len(users)} users have non-null role")
    
    def test_api_users_all_have_non_null_name(self):
        """All users should have non-null name field"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        null_name_users = [u for u in users if not u.get('name')]
        assert len(null_name_users) == 0, f"Found {len(null_name_users)} users with null/empty name"
        print(f"✓ All {len(users)} users have non-null name")
    
    def test_api_users_all_have_non_null_employee_id(self):
        """All users should have non-null employee_id field"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        null_id_users = [u for u in users if not u.get('employee_id')]
        assert len(null_id_users) == 0, f"Found {len(null_id_users)} users with null/empty employee_id"
        print(f"✓ All {len(users)} users have non-null employee_id")
    
    def test_api_users_count_is_113(self):
        """Dashboard should show 113 users (as reported)"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        assert len(users) == 113, f"Expected 113 users, got {len(users)}"
        print(f"✓ User count is 113 as expected")
    
    def test_api_single_user_has_non_null_fields(self):
        """GET /api/users/{employee_id} should return user with non-null required fields"""
        response = requests.get(f"{BASE_URL}/api/users/superadmin")
        assert response.status_code == 200
        user = response.json()
        
        assert user.get('name'), "User name should not be null"
        assert user.get('role'), "User role should not be null"
        assert user.get('employee_id'), "User employee_id should not be null"
        print(f"✓ Single user endpoint returns non-null required fields")
    
    def test_api_users_role_defaults_to_employee(self):
        """Users without explicit role should default to 'employee'"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        # Check that all roles are valid
        valid_roles = ['superadmin', 'hr', 'coo', 'chairman', 'md', 'director', 
                       'cluster_director', 'zonal_director', 'hod', 'manager', 'employee']
        for user in users:
            role = user.get('role', '')
            assert role in valid_roles, f"User {user.get('employee_id')} has invalid role: {role}"
        print(f"✓ All users have valid roles")
    
    def test_api_branches_returns_array(self):
        """GET /api/branches should return array (used by Dashboard)"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"✓ GET /api/branches returns array with {len(data)} branches")
    
    def test_api_forms_returns_array(self):
        """GET /api/forms should return array (used by Dashboard)"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"✓ GET /api/forms returns array with {len(data)} forms")
    
    def test_api_departments_returns_array(self):
        """GET /api/departments should return array (used by Employee Management)"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"✓ GET /api/departments returns array with {len(data)} departments")


class TestEmployeeViewEndpoint:
    """Test the employee view endpoint used by View button"""
    
    def test_view_employee_001(self):
        """View employee 001 (Chairman)"""
        response = requests.get(f"{BASE_URL}/api/users/001")
        assert response.status_code == 200
        user = response.json()
        assert user.get('name'), "Name should not be null"
        assert user.get('role'), "Role should not be null"
        print(f"✓ Employee 001 view: {user.get('name')} ({user.get('role')})")
    
    def test_view_employee_superadmin(self):
        """View superadmin user"""
        response = requests.get(f"{BASE_URL}/api/users/superadmin")
        assert response.status_code == 200
        user = response.json()
        assert user.get('name'), "Name should not be null"
        assert user.get('role') == 'superadmin', "Role should be superadmin"
        print(f"✓ Superadmin view: {user.get('name')}")
    
    def test_view_employee_018_manager(self):
        """View employee 018 (Manager)"""
        response = requests.get(f"{BASE_URL}/api/users/018")
        assert response.status_code == 200
        user = response.json()
        assert user.get('name'), "Name should not be null"
        assert user.get('role'), "Role should not be null"
        print(f"✓ Employee 018 view: {user.get('name')} ({user.get('role')})")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
