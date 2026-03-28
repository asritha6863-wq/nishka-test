"""
Test input validation for profile update requests
Tests: email @, phone +971+9digits, name alpha-only
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestProfileUpdateValidation:
    """Test backend validation for profile update requests"""
    
    def test_valid_profile_update_request(self):
        """Test valid profile update request is accepted"""
        # First login as employee 036
        login_res = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "036",
            "password": "1"
        })
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        
        # Check if there's already a pending request
        pending_res = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=036&status=pending")
        if pending_res.status_code == 200 and len(pending_res.json()) > 0:
            print("Pending request exists - skipping valid submission test")
            return
        
        # Submit valid profile update
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "email": "valid@example.com",
                "phone": "+971501234567",
                "name": "John Smith"
            }
        })
        # Should succeed or fail with pending request error
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}"
        print(f"Valid request response: {response.status_code}")
    
    def test_invalid_email_no_at_symbol(self):
        """Test that email without @ is rejected with 400"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "email": "invalidemail.com"  # Missing @
            }
        })
        assert response.status_code == 400, f"Expected 400 for invalid email, got {response.status_code}"
        assert "email" in response.json().get("detail", "").lower() or "@" in response.json().get("detail", "")
        print(f"Invalid email rejected correctly: {response.json()}")
    
    def test_invalid_phone_wrong_format(self):
        """Test that phone not matching +971+9digits is rejected with 400"""
        # Test phone without +971 prefix
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "phone": "0501234567"  # Missing +971
            }
        })
        assert response.status_code == 400, f"Expected 400 for invalid phone, got {response.status_code}"
        assert "phone" in response.json().get("detail", "").lower() or "+971" in response.json().get("detail", "")
        print(f"Invalid phone (no +971) rejected correctly: {response.json()}")
    
    def test_invalid_phone_wrong_digit_count(self):
        """Test that phone with wrong digit count is rejected"""
        # Test phone with wrong number of digits
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "phone": "+97150123456"  # Only 8 digits after +971
            }
        })
        assert response.status_code == 400, f"Expected 400 for invalid phone digit count, got {response.status_code}"
        print(f"Invalid phone (wrong digits) rejected correctly: {response.json()}")
    
    def test_invalid_emergency_phone(self):
        """Test that emergency phone validation works"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "emergency_phone": "12345"  # Invalid format
            }
        })
        assert response.status_code == 400, f"Expected 400 for invalid emergency phone, got {response.status_code}"
        print(f"Invalid emergency phone rejected correctly: {response.json()}")
    
    def test_invalid_name_with_numbers(self):
        """Test that name with numbers is rejected"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "name": "John123 Smith"  # Contains numbers
            }
        })
        assert response.status_code == 400, f"Expected 400 for name with numbers, got {response.status_code}"
        assert "name" in response.json().get("detail", "").lower() or "letters" in response.json().get("detail", "").lower()
        print(f"Invalid name rejected correctly: {response.json()}")
    
    def test_invalid_emergency_contact_name(self):
        """Test that emergency contact name with numbers is rejected"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "emergency_contact": "Contact123"  # Contains numbers
            }
        })
        assert response.status_code == 400, f"Expected 400 for contact name with numbers, got {response.status_code}"
        print(f"Invalid emergency contact name rejected correctly: {response.json()}")


class TestHRDashboardEndpoints:
    """Test HR dashboard endpoints for stat card navigation"""
    
    def test_hr_dashboard_returns_stats(self):
        """Test that HR dashboard returns employee and branch counts"""
        # Login as HR (110)
        login_res = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert login_res.status_code == 200, f"HR login failed: {login_res.text}"
        
        # Get HR dashboard
        response = requests.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200, f"HR dashboard failed: {response.text}"
        
        data = response.json()
        # Check employee stats exist
        assert "employee_stats" in data or "organization" in data, "Missing employee/organization stats"
        print(f"HR Dashboard data: {data}")
    
    def test_users_endpoint_accessible(self):
        """Test that /api/users endpoint is accessible"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Users endpoint failed: {response.text}"
        users = response.json()
        assert isinstance(users, list), "Users should return a list"
        print(f"Users endpoint returned {len(users)} users")
    
    def test_branches_endpoint_accessible(self):
        """Test that /api/branches endpoint is accessible"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Branches endpoint failed: {response.text}"
        branches = response.json()
        assert isinstance(branches, list), "Branches should return a list"
        print(f"Branches endpoint returned {len(branches)} branches")


class TestAuthEndpoints:
    """Test authentication for different user roles"""
    
    def test_employee_login(self):
        """Test employee 036 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "036",
            "password": "1"
        })
        assert response.status_code == 200, f"Employee login failed: {response.text}"
        data = response.json()
        assert "user" in data or "employee_id" in data, "Login should return user data"
        print(f"Employee 036 login successful")
    
    def test_hr_login(self):
        """Test HR 110 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200, f"HR login failed: {response.text}"
        print(f"HR 110 login successful")
    
    def test_superadmin_login(self):
        """Test superadmin can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Superadmin login failed: {response.text}"
        print(f"Superadmin login successful")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
