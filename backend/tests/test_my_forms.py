"""
Test My Forms API endpoint - verifies forms are returned for employees
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestMyFormsAPI:
    """Tests for /api/responses/my-forms endpoint"""
    
    def test_my_forms_returns_data_for_employee(self):
        """Test that my-forms endpoint returns forms for EMP001"""
        response = requests.get(
            f"{BASE_URL}/api/responses/my-forms",
            params={"employee_id": "EMP001", "role": "employee"}
        )
        
        # Status code assertion
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        # Data assertions
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        assert len(data) > 0, "Should return at least one form for EMP001"
        
        # Verify structure of first form
        first_item = data[0]
        assert "form" in first_item, "Each item should have 'form' key"
        assert "assignment" in first_item, "Each item should have 'assignment' key"
        assert "has_responded" in first_item, "Each item should have 'has_responded' key"
        
        # Verify form details
        form = first_item["form"]
        assert "form_id" in form, "Form should have form_id"
        assert "title" in form, "Form should have title"
        assert "form_type" in form, "Form should have form_type"
        assert "status" in form, "Form should have status"
        
        print(f"SUCCESS: Found {len(data)} forms for EMP001")
        print(f"First form: {form.get('title')} ({form.get('form_type')})")
    
    def test_my_forms_returns_empty_for_unknown_employee(self):
        """Test that my-forms returns empty list for non-existent employee"""
        response = requests.get(
            f"{BASE_URL}/api/responses/my-forms",
            params={"employee_id": "UNKNOWN_EMP", "role": "employee"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 0, "Should return empty list for unknown employee"
        print("SUCCESS: Returns empty list for unknown employee")
    
    def test_my_forms_requires_employee_id(self):
        """Test that my-forms requires employee_id parameter"""
        response = requests.get(f"{BASE_URL}/api/responses/my-forms")
        
        # Should return 422 for missing required parameter
        assert response.status_code == 422, f"Expected 422 for missing params, got {response.status_code}"
        print("SUCCESS: Returns 422 when employee_id is missing")
    
    def test_my_forms_form_structure(self):
        """Test that returned forms have correct structure for frontend"""
        response = requests.get(
            f"{BASE_URL}/api/responses/my-forms",
            params={"employee_id": "EMP001", "role": "employee"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        if len(data) > 0:
            item = data[0]
            
            # Check form structure
            form = item.get("form", {})
            assert "form_id" in form
            assert "title" in form
            assert "form_type" in form
            assert "questions" in form
            
            # Check assignment structure
            assignment = item.get("assignment", {})
            assert "assignment_id" in assignment
            assert "form_id" in assignment
            assert "assigned_to" in assignment
            assert "start_date" in assignment
            assert "end_date" in assignment
            assert "status" in assignment
            
            print(f"SUCCESS: Form structure is correct")
            print(f"Form has {len(form.get('questions', []))} questions")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
