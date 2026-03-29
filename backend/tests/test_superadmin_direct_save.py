"""
Test SuperAdmin Direct Profile Save Feature
- PUT /api/users/{employee_id}/profile-direct endpoint
- Validates direct save without HR approval workflow
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestSuperAdminDirectProfileSave:
    """Tests for PUT /api/users/{employee_id}/profile-direct endpoint"""
    
    def test_direct_profile_update_success(self):
        """SuperAdmin can directly update profile fields"""
        changes = {
            "first_name": "TestFirst",
            "last_name": "TestLast",
            "hobbies": "Testing, Automation"
        }
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert "Profile updated successfully" in data.get("message", "")
        print(f"✓ Direct profile update successful: {data}")
    
    def test_direct_profile_update_empty_changes_rejected(self):
        """Empty changes should return 400"""
        changes = {}
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 400, f"Expected 400 for empty changes, got {response.status_code}"
        print(f"✓ Empty changes correctly rejected with 400")
    
    def test_direct_profile_update_invalid_fields_rejected(self):
        """Changes with only invalid/disallowed fields should return 400"""
        changes = {
            "password": "newpassword123",  # Not allowed
            "role": "superadmin"  # Not allowed
        }
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 400, f"Expected 400 for invalid fields, got {response.status_code}"
        print(f"✓ Invalid fields correctly rejected with 400")
    
    def test_direct_profile_update_nonexistent_user(self):
        """Non-existent user should return 404"""
        changes = {"first_name": "Test"}
        response = requests.put(f"{BASE_URL}/api/users/nonexistent_user_xyz/profile-direct", json=changes)
        assert response.status_code == 404, f"Expected 404 for non-existent user, got {response.status_code}"
        print(f"✓ Non-existent user correctly returns 404")
    
    def test_direct_profile_update_name_field(self):
        """Test updating name field directly"""
        changes = {"name": "SuperAdmin Updated"}
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print(f"✓ Name field update successful")
    
    def test_direct_profile_update_religion_field(self):
        """Test updating religion field directly"""
        changes = {"religion": "Islam"}
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ Religion field update successful")
    
    def test_direct_profile_update_mother_tongue_field(self):
        """Test updating mother_tongue field directly"""
        changes = {"mother_tongue": "Arabic"}
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ Mother tongue field update successful")
    
    def test_direct_profile_update_multiple_fields(self):
        """Test updating multiple allowed fields at once"""
        changes = {
            "first_name": "Super",
            "middle_name": "Admin",
            "last_name": "User",
            "email": "superadmin@test.com",
            "phone": "+971501234567",
            "nationality": "Emirati",
            "religion": "Islam",
            "mother_tongue": "Arabic",
            "hobbies": "Reading, Sports"
        }
        response = requests.put(f"{BASE_URL}/api/users/superadmin/profile-direct", json=changes)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print(f"✓ Multiple fields update successful")
    
    def test_direct_profile_update_for_regular_employee(self):
        """Test that endpoint works for any user (not just superadmin)"""
        changes = {"hobbies": "Testing"}
        response = requests.put(f"{BASE_URL}/api/users/036/profile-direct", json=changes)
        # Should work - endpoint doesn't restrict by role
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ Direct update works for regular employee too")


class TestProfileUpdateRequestsForEmployee:
    """Tests for regular employee profile update requests (approval workflow)"""
    
    def test_employee_profile_update_request_submission(self):
        """Regular employee submits profile update for HR approval"""
        payload = {
            "employee_id": "036",
            "employee_name": "Test Employee",
            "changes": {
                "first_name": "Updated",
                "hobbies": "New Hobbies"
            }
        }
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        # Should succeed with 200/201 OR 400 if pending request exists
        assert response.status_code in [200, 201, 400], f"Expected 200/201/400, got {response.status_code}: {response.text}"
        if response.status_code == 400:
            # Expected if employee already has pending request
            assert "pending" in response.text.lower()
            print(f"✓ Employee already has pending request (expected behavior)")
        else:
            print(f"✓ Employee profile update request submitted successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
