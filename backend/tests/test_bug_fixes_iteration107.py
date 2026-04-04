"""
Iteration 107: Bug Fix Tests
Testing fixes for:
1. Dashboard showing 'undefined' for Total Users
2. Employee Management page showing 'users.forEach is not a function' error

Root cause: GET /api/users endpoint was using strict Pydantic response_model=List[User]
that would return 500 errors when user documents don't match the model.

Fixes applied:
a) Removed strict response_model from GET /users
b) Added defensive Array.isArray() checks in frontend JS
c) Added HTTP status checking before JSON parsing
d) Added individual error handling for each parallel fetch in dashboard
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestBugFixesIteration107:
    """Test the bug fixes for Dashboard and Employee Management page"""
    
    def test_api_users_returns_array(self):
        """GET /api/users should return a JSON array, not 500 error"""
        response = requests.get(f"{BASE_URL}/api/users")
        print(f"GET /api/users status: {response.status_code}")
        
        # Should return 200, not 500
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        # Should return a JSON array
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"GET /api/users returned {len(data)} users")
        
        # Verify each user has required fields (with defaults)
        if len(data) > 0:
            user = data[0]
            assert "employee_id" in user, "Missing employee_id field"
            assert "name" in user, "Missing name field"
            assert "role" in user, "Missing role field"
            print(f"Sample user: employee_id={user.get('employee_id')}, name={user.get('name')}, role={user.get('role')}")
    
    def test_api_users_has_default_fields(self):
        """GET /api/users should return users with default fields set"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        
        # Check that users have the required default fields
        for user in data[:5]:  # Check first 5 users
            # These fields should have defaults per the fix
            assert user.get("employee_id") is not None, f"employee_id should not be None"
            assert user.get("name") is not None, f"name should not be None"
            assert user.get("role") is not None, f"role should not be None"
            # is_admin and is_active should have boolean defaults
            assert isinstance(user.get("is_admin", False), bool), "is_admin should be boolean"
            assert isinstance(user.get("is_active", True), bool), "is_active should be boolean"
        
        print(f"All {min(5, len(data))} checked users have required default fields")
    
    def test_api_branches_returns_array(self):
        """GET /api/branches should return a JSON array"""
        response = requests.get(f"{BASE_URL}/api/branches")
        print(f"GET /api/branches status: {response.status_code}")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"GET /api/branches returned {len(data)} branches")
    
    def test_api_forms_returns_array(self):
        """GET /api/forms should return a JSON array"""
        response = requests.get(f"{BASE_URL}/api/forms")
        print(f"GET /api/forms status: {response.status_code}")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"GET /api/forms returned {len(data)} forms")
    
    def test_api_departments_returns_array(self):
        """GET /api/departments should return a JSON array"""
        response = requests.get(f"{BASE_URL}/api/departments")
        print(f"GET /api/departments status: {response.status_code}")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"GET /api/departments returned {len(data)} departments")
    
    def test_api_masters_returns_object(self):
        """GET /api/masters should return a JSON object"""
        response = requests.get(f"{BASE_URL}/api/masters")
        print(f"GET /api/masters status: {response.status_code}")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, dict), f"Expected dict, got {type(data)}"
        print(f"GET /api/masters returned object with keys: {list(data.keys())[:5]}...")
    
    def test_dashboard_data_endpoints_all_working(self):
        """Test all endpoints used by dashboard page"""
        endpoints = [
            ("/api/users", list),
            ("/api/forms", list),
            ("/api/branches", list),
            ("/api/documents/expiring", dict),
        ]
        
        all_passed = True
        for endpoint, expected_type in endpoints:
            response = requests.get(f"{BASE_URL}{endpoint}")
            if response.status_code != 200:
                print(f"FAIL: {endpoint} returned {response.status_code}")
                all_passed = False
                continue
            
            data = response.json()
            if not isinstance(data, expected_type):
                print(f"FAIL: {endpoint} returned {type(data)}, expected {expected_type}")
                all_passed = False
                continue
            
            print(f"PASS: {endpoint} returned {expected_type.__name__}")
        
        assert all_passed, "Some dashboard endpoints failed"
    
    def test_employee_management_data_endpoints(self):
        """Test all endpoints used by Employee Management page"""
        endpoints = [
            ("/api/users", list),
            ("/api/branches", list),
            ("/api/departments", list),
            ("/api/masters", dict),
        ]
        
        all_passed = True
        for endpoint, expected_type in endpoints:
            response = requests.get(f"{BASE_URL}{endpoint}")
            if response.status_code != 200:
                print(f"FAIL: {endpoint} returned {response.status_code}")
                all_passed = False
                continue
            
            data = response.json()
            if not isinstance(data, expected_type):
                print(f"FAIL: {endpoint} returned {type(data)}, expected {expected_type}")
                all_passed = False
                continue
            
            print(f"PASS: {endpoint} returned {expected_type.__name__}")
        
        assert all_passed, "Some employee management endpoints failed"
    
    def test_users_count_for_dashboard(self):
        """Verify users count is a valid number for dashboard display"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        
        users_count = len(data)
        assert isinstance(users_count, int), "Users count should be an integer"
        assert users_count >= 0, "Users count should be non-negative"
        
        print(f"Dashboard Total Users count: {users_count}")
        # Based on the bug report, expected count is around 113
        if users_count > 100:
            print(f"Users count ({users_count}) is in expected range (>100)")
    
    def test_login_endpoint_working(self):
        """Test login endpoint for superadmin"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "superadmin", "password": "1"}
        )
        print(f"POST /api/login status: {response.status_code}")
        
        assert response.status_code == 200, f"Login failed with status {response.status_code}"
        
        data = response.json()
        assert "user" in data, "Login response should contain 'user'"
        assert data["user"]["employee_id"] == "superadmin", "Should login as superadmin"
        print(f"Login successful for: {data['user']['name']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
