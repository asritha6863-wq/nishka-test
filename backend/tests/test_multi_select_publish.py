"""
Test multi-select branches and roles for form publishing feature.
Tests the new target_roles and target_branches fields in form assignment.
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestFormPublishMultiSelect:
    """Tests for multi-select branches and roles in form publishing"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.form_id = "4b30eb83-3053-428d-907a-e5e20d53d2a7"
        self.hr_employee_id = "110"
        self.test_employee_id = "036"
        self.start_date = datetime.utcnow().isoformat()
        self.end_date = (datetime.utcnow() + timedelta(days=30)).isoformat()
    
    def test_get_form_exists(self):
        """Test that the test form exists"""
        response = requests.get(f"{BASE_URL}/api/forms/{self.form_id}")
        assert response.status_code == 200, f"Form not found: {response.text}"
        data = response.json()
        assert data["form_id"] == self.form_id
        assert "title" in data
        assert "status" in data
        print(f"Form found: {data['title']} (status: {data['status']})")
    
    def test_get_all_users_for_targeting(self):
        """Test that users API returns data for audience targeting"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Failed to get users: {response.text}"
        users = response.json()
        assert len(users) > 0, "No users found"
        
        # Check that users have required fields for filtering
        sample_user = users[0]
        assert "employee_id" in sample_user
        assert "department" in sample_user
        assert "role" in sample_user
        print(f"Found {len(users)} users for targeting")
        
        # Check for branch_id field
        users_with_branch = [u for u in users if u.get("branch_id")]
        print(f"Users with branch_id: {len(users_with_branch)}")
    
    def test_get_departments_for_filtering(self):
        """Test that departments API returns data for filtering"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200, f"Failed to get departments: {response.text}"
        departments = response.json()
        assert len(departments) > 0, "No departments found"
        print(f"Found {len(departments)} departments")
    
    def test_publish_form_model_accepts_target_roles(self):
        """Test that publish endpoint accepts target_roles field"""
        # Note: Form is in 'draft' status, so publish will fail with 400
        # But we're testing that the model accepts the new fields
        payload = {
            "form_id": self.form_id,
            "assigned_to": [self.test_employee_id],
            "target_departments": ["Retail Sales"],
            "target_roles": ["employee", "manager"],
            "target_branches": ["AL Karama", "Mussafah"],
            "start_date": self.start_date,
            "end_date": self.end_date
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms/{self.form_id}/publish?assigned_by={self.hr_employee_id}",
            json=payload
        )
        
        # Form is draft, so expect 400 (not 422 validation error)
        # 400 means the model accepted the fields but form status check failed
        # 422 would mean validation error (fields not accepted)
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}, {response.text}"
        
        if response.status_code == 400:
            error_detail = response.json().get("detail", "")
            # Should fail due to form status, not due to invalid fields
            assert "approved" in error_detail.lower() or "draft" in error_detail.lower(), \
                f"Unexpected error: {error_detail}"
            print(f"Expected error (form not approved): {error_detail}")
        else:
            print("Form published successfully (unexpected - form should be draft)")
    
    def test_publish_form_model_accepts_target_branches(self):
        """Test that publish endpoint accepts target_branches field"""
        payload = {
            "form_id": self.form_id,
            "assigned_to": [self.test_employee_id],
            "target_departments": ["Retail Sales"],
            "target_branches": ["HO", "Al Barsha"],
            "start_date": self.start_date,
            "end_date": self.end_date
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms/{self.form_id}/publish?assigned_by={self.hr_employee_id}",
            json=payload
        )
        
        # Form is draft, so expect 400 (not 422 validation error)
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}, {response.text}"
        
        if response.status_code == 400:
            error_detail = response.json().get("detail", "")
            assert "approved" in error_detail.lower() or "draft" in error_detail.lower(), \
                f"Unexpected error: {error_detail}"
            print(f"Expected error (form not approved): {error_detail}")
    
    def test_publish_form_model_accepts_empty_target_roles(self):
        """Test that publish endpoint accepts empty/null target_roles"""
        payload = {
            "form_id": self.form_id,
            "assigned_to": [self.test_employee_id],
            "target_departments": ["Retail Sales"],
            "start_date": self.start_date,
            "end_date": self.end_date
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms/{self.form_id}/publish?assigned_by={self.hr_employee_id}",
            json=payload
        )
        
        # Should not fail with validation error
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}, {response.text}"
        print("Empty target_roles accepted by model")
    
    def test_get_assigned_forms_endpoint(self):
        """Test that assigned forms endpoint works"""
        response = requests.get(f"{BASE_URL}/api/forms/assigned/{self.test_employee_id}")
        assert response.status_code == 200, f"Failed to get assigned forms: {response.text}"
        forms = response.json()
        print(f"Found {len(forms)} assigned forms for employee {self.test_employee_id}")
    
    def test_form_assignment_model_structure(self):
        """Test FormAssignmentCreate model accepts all required fields"""
        # This tests the Pydantic model validation
        payload = {
            "form_id": self.form_id,
            "assigned_to": ["036", "032"],
            "target_departments": ["Retail Sales", "Management"],
            "target_roles": ["employee", "manager", "hod"],
            "target_branches": ["AL Karama", "Mussafah", "HO"],
            "start_date": self.start_date,
            "end_date": self.end_date
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms/{self.form_id}/publish?assigned_by={self.hr_employee_id}",
            json=payload
        )
        
        # Should not get 422 (validation error)
        assert response.status_code != 422, f"Model validation failed: {response.text}"
        print("FormAssignmentCreate model accepts all multi-select fields")


class TestUserFiltering:
    """Tests for user filtering by department, role, and branch"""
    
    def test_users_have_role_field(self):
        """Test that users have role field for filtering"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        roles = set()
        for user in users:
            if user.get("role"):
                roles.add(user["role"])
        
        print(f"Found roles: {roles}")
        assert len(roles) > 0, "No roles found in users"
        
        # Check for expected roles
        expected_roles = {"employee", "manager", "director", "hod", "hr", "coo"}
        found_expected = roles.intersection(expected_roles)
        print(f"Found expected roles: {found_expected}")
    
    def test_users_have_branch_field(self):
        """Test that users have branch_id field for filtering"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        branches = set()
        for user in users:
            if user.get("branch_id"):
                branches.add(user["branch_id"])
        
        print(f"Found branches: {branches}")
        assert len(branches) > 0, "No branches found in users"
    
    def test_users_have_department_field(self):
        """Test that users have department field for filtering"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        departments = set()
        for user in users:
            if user.get("department"):
                departments.add(user["department"])
        
        print(f"Found departments: {departments}")
        assert len(departments) > 0, "No departments found in users"
        
        # Check for Retail Sales department (used in tests)
        assert "Retail Sales" in departments, "Retail Sales department not found"


class TestFormAssignmentLookup:
    """Tests for form assignment lookup with target_roles and target_branches"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.test_employee_id = "036"
    
    def test_assigned_forms_returns_list(self):
        """Test that assigned forms endpoint returns a list"""
        response = requests.get(f"{BASE_URL}/api/forms/assigned/{self.test_employee_id}")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list), "Expected list of assigned forms"
        print(f"Assigned forms count: {len(data)}")
    
    def test_assigned_forms_structure(self):
        """Test that assigned forms have expected structure"""
        response = requests.get(f"{BASE_URL}/api/forms/assigned/{self.test_employee_id}")
        assert response.status_code == 200
        forms = response.json()
        
        if len(forms) > 0:
            form = forms[0]
            expected_fields = ["form_id", "assignment_id", "title", "status"]
            for field in expected_fields:
                assert field in form, f"Missing field: {field}"
            print(f"Form structure valid: {list(form.keys())}")
        else:
            print("No assigned forms to validate structure")
    
    def test_user_not_found_returns_404(self):
        """Test that non-existent user returns 404"""
        response = requests.get(f"{BASE_URL}/api/forms/assigned/nonexistent_user_xyz")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("Non-existent user correctly returns 404")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
