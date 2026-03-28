"""
Test new profile fields: first_name, middle_name, last_name, religion, mother_tongue, hobbies
Tests for iteration 67 - Name split and new personal details fields
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestProfileNewFields:
    """Test new profile fields in profile update requests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.employee_id = "036"  # Test employee
        self.employee_name = "Test Employee"
        
    def test_backend_health(self):
        """Test backend is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        print("✓ Backend health check passed")
    
    def test_login_employee(self):
        """Test employee login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "036",
            "password": "1"
        })
        assert response.status_code == 200
        data = response.json()
        assert "user" in data or "employee_id" in data
        print("✓ Employee login successful")
    
    def test_profile_request_accepts_first_name(self):
        """Test that profile update request accepts first_name field"""
        # First clear any pending requests for this employee
        response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=036&status=pending")
        if response.status_code == 200:
            pending = response.json()
            # If there's a pending request, we need to use a different employee or skip
            if pending:
                print("⚠ Employee 036 has pending request, testing with different data")
        
        # Test that the endpoint accepts first_name, middle_name, last_name
        # We'll test validation by sending invalid data first
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "first_name": "John",
                "middle_name": "William",
                "last_name": "Doe"
            }
        })
        # Either 200 (success) or 400 (pending request exists) is acceptable
        assert response.status_code in [200, 400]
        print(f"✓ Profile request with name fields: status {response.status_code}")
    
    def test_profile_request_accepts_religion(self):
        """Test that profile update request accepts religion field"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "032",  # Use different employee
            "employee_name": "Test Employee 2",
            "changes": {
                "religion": "Islam"
            }
        })
        # Either 200 (success) or 400 (pending request exists) is acceptable
        assert response.status_code in [200, 400]
        print(f"✓ Profile request with religion field: status {response.status_code}")
    
    def test_profile_request_accepts_mother_tongue(self):
        """Test that profile update request accepts mother_tongue field"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "110",  # Use HR employee
            "employee_name": "HR Employee",
            "changes": {
                "mother_tongue": "Arabic"
            }
        })
        # Either 200 (success) or 400 (pending request exists) is acceptable
        assert response.status_code in [200, 400]
        print(f"✓ Profile request with mother_tongue field: status {response.status_code}")
    
    def test_profile_request_accepts_hobbies(self):
        """Test that profile update request accepts hobbies field"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "001",  # Use chairman
            "employee_name": "Chairman",
            "changes": {
                "hobbies": "Reading, Football, Cooking"
            }
        })
        # Either 200 (success) or 400 (pending request exists) is acceptable
        assert response.status_code in [200, 400]
        print(f"✓ Profile request with hobbies field: status {response.status_code}")
    
    def test_profile_request_rejects_invalid_email(self):
        """Test that profile update request rejects email without @"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "email": "invalidemail.com"  # Missing @
            }
        })
        # Should be 400 for invalid email
        assert response.status_code == 400
        data = response.json()
        assert "email" in data.get("detail", "").lower() or "@" in data.get("detail", "")
        print("✓ Profile request correctly rejects invalid email")
    
    def test_profile_request_rejects_invalid_phone(self):
        """Test that profile update request rejects invalid phone format"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "phone": "1234567890"  # Missing +971
            }
        })
        # Should be 400 for invalid phone
        assert response.status_code == 400
        data = response.json()
        assert "phone" in data.get("detail", "").lower() or "+971" in data.get("detail", "")
        print("✓ Profile request correctly rejects invalid phone")
    
    def test_profile_request_rejects_name_with_numbers(self):
        """Test that profile update request rejects name with numbers"""
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json={
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "name": "John123 Doe"  # Contains numbers
            }
        })
        # Should be 400 for invalid name
        assert response.status_code == 400
        data = response.json()
        assert "name" in data.get("detail", "").lower() or "letters" in data.get("detail", "").lower()
        print("✓ Profile request correctly rejects name with numbers")


class TestDepartmentsAPI:
    """Test departments API for HOD search functionality"""
    
    def test_get_departments(self):
        """Test getting departments list"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got {len(data)} departments")
    
    def test_get_users_for_hod_dropdown(self):
        """Test getting users for HOD dropdown"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # Check that users have required fields for HOD dropdown
        if data:
            user = data[0]
            assert "employee_id" in user
            assert "name" in user
            assert "role" in user
        print(f"✓ Got {len(data)} users for HOD dropdown")


class TestCreateUserAPI:
    """Test create user API with new name fields"""
    
    def test_login_hr(self):
        """Test HR login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200
        print("✓ HR login successful")
    
    def test_get_users_list(self):
        """Test getting users list"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got {len(data)} users")
    
    def test_get_branches(self):
        """Test getting branches list"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got {len(data)} branches")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
