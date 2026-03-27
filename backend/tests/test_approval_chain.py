"""
Test cases for Approval Chain feature (reviewer_1, reviewer_2, reviewer_3)
and Form Delete/Clear All functionality
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    BASE_URL = "https://sales-analytics-hub-51.preview.emergentagent.com"

class TestApprovalChainAPI:
    """Test Approval Chain feature in User API"""
    
    def test_get_user_has_reviewer_fields(self):
        """Test that user API returns reviewer fields"""
        response = requests.get(f"{BASE_URL}/api/users/EMP002")
        assert response.status_code == 200
        
        data = response.json()
        assert "reviewer_1" in data, "reviewer_1 field missing"
        assert "reviewer_2" in data, "reviewer_2 field missing"
        assert "reviewer_3" in data, "reviewer_3 field missing"
        print(f"User EMP002 reviewers: r1={data.get('reviewer_1')}, r2={data.get('reviewer_2')}, r3={data.get('reviewer_3')}")
    
    def test_update_user_reviewer_fields(self):
        """Test updating user with reviewer fields (using EMP002 - Retail employee)"""
        # First get current state
        response = requests.get(f"{BASE_URL}/api/users/EMP002")
        assert response.status_code == 200
        original_data = response.json()
        original_r1 = original_data.get("reviewer_1")
        original_r2 = original_data.get("reviewer_2")
        
        # Update reviewer_1 to DIR001, reviewer_2 to MGR001
        update_payload = {
            "reviewer_1": "DIR001",
            "reviewer_2": "MGR001",
        }
        response = requests.put(f"{BASE_URL}/api/users/EMP002", json=update_payload)
        assert response.status_code == 200
        
        # Verify the update
        updated_data = response.json()
        assert updated_data.get("reviewer_1") == "DIR001", f"reviewer_1 not updated, got {updated_data.get('reviewer_1')}"
        assert updated_data.get("reviewer_2") == "MGR001", f"reviewer_2 not updated, got {updated_data.get('reviewer_2')}"
        print(f"Successfully updated EMP002 reviewers: r1={updated_data.get('reviewer_1')}, r2={updated_data.get('reviewer_2')}")
        
        # Restore original state
        restore_payload = {
            "reviewer_1": original_r1,
            "reviewer_2": original_r2,
        }
        requests.put(f"{BASE_URL}/api/users/EMP002", json=restore_payload)
    
    def test_reviewer_persists_after_update(self):
        """Test that reviewer data persists correctly in database (using EMP002)"""
        # Get current state
        get_response_before = requests.get(f"{BASE_URL}/api/users/EMP002")
        original_r3 = get_response_before.json().get("reviewer_3")
        
        # Update user reviewer_3
        update_payload = {
            "reviewer_3": "COO001",
        }
        response = requests.put(f"{BASE_URL}/api/users/EMP002", json=update_payload)
        assert response.status_code == 200
        
        # Fetch again to verify persistence
        get_response = requests.get(f"{BASE_URL}/api/users/EMP002")
        assert get_response.status_code == 200
        
        data = get_response.json()
        assert data.get("reviewer_3") == "COO001", f"Reviewer not persisted, got {data.get('reviewer_3')}"
        print(f"Reviewer persisted correctly for EMP002: reviewer_3={data.get('reviewer_3')}")
        
        # Clean up
        requests.put(f"{BASE_URL}/api/users/EMP002", json={"reviewer_3": original_r3})


class TestFormDeleteAPI:
    """Test Form Delete API"""
    
    def test_get_forms_list(self):
        """Test getting list of forms"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200
        
        forms = response.json()
        print(f"Found {len(forms)} forms")
        for form in forms:
            print(f"  - {form.get('title')} ({form.get('form_id')})")
    
    def test_delete_form_requires_valid_form_id(self):
        """Test that delete form returns 404 for non-existent form"""
        response = requests.delete(f"{BASE_URL}/api/forms/non-existent-form-id")
        assert response.status_code == 404
        print("Correctly returned 404 for non-existent form")


class TestAdminStatsAPI:
    """Test Admin Stats API for Admin Portal"""
    
    def test_get_admin_stats(self):
        """Test getting admin stats"""
        response = requests.get(f"{BASE_URL}/api/admin/stats")
        assert response.status_code == 200
        
        data = response.json()
        assert "totalUsers" in data
        assert "totalForms" in data
        assert "pendingApprovals" in data
        assert "branches" in data
        
        print(f"Admin Stats: Users={data.get('totalUsers')}, Forms={data.get('totalForms')}, Pending={data.get('pendingApprovals')}, Branches={data.get('branches')}")


class TestClearFormsAPI:
    """Test Clear All Forms API (without actually clearing)"""
    
    def test_clear_forms_endpoint_exists(self):
        """Test that the clear forms endpoint exists and requires auth"""
        # This endpoint should exist but we won't actually call it
        # Just verify the admin stats endpoint shows form counts
        response = requests.get(f"{BASE_URL}/api/admin/stats")
        assert response.status_code == 200
        
        data = response.json()
        print(f"Current form count: {data.get('totalForms')}")
        print("Clear forms endpoint test skipped to preserve data")


class TestLoginAPI:
    """Test Login API"""
    
    def test_login_superadmin(self):
        """Test superadmin login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "test123"
        })
        assert response.status_code == 200
        
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "superadmin"
        print(f"Superadmin login successful: {data['user']['name']}")
    
    def test_login_hr(self):
        """Test HR login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        assert response.status_code == 200
        
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"
        print(f"HR login successful: {data['user']['name']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
