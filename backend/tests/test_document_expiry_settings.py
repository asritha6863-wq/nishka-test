"""
Test Document Expiry Settings Feature
Tests for:
- GET /api/settings/document-expiry - returns default settings with all 5 doc types
- PUT /api/settings/document-expiry - updates the threshold values
- POST /api/settings/document-expiry/reset - resets to defaults
- GET /api/documents/expiring - returns expiring documents with correct thresholds
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDocumentExpirySettings:
    """Document Expiry Settings API Tests"""
    
    def test_get_document_expiry_settings_returns_defaults(self):
        """GET /api/settings/document-expiry returns default settings with all 5 doc types"""
        response = requests.get(f"{BASE_URL}/api/settings/document-expiry")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        
        # Verify all 5 document types are present
        expected_keys = ['passport', 'emirates_id', 'visa', 'labour_card', 'insurance']
        for key in expected_keys:
            assert key in data, f"Missing document type: {key}"
            assert 'label' in data[key], f"Missing 'label' for {key}"
            assert 'due_days' in data[key], f"Missing 'due_days' for {key}"
        
        # Verify default values
        assert data['passport']['due_days'] == 120, f"Passport default should be 120, got {data['passport']['due_days']}"
        assert data['emirates_id']['due_days'] == 60, f"Emirates ID default should be 60, got {data['emirates_id']['due_days']}"
        assert data['visa']['due_days'] == 60, f"Visa default should be 60, got {data['visa']['due_days']}"
        assert data['labour_card']['due_days'] == 60, f"Labour Card default should be 60, got {data['labour_card']['due_days']}"
        assert data['insurance']['due_days'] == 60, f"Insurance default should be 60, got {data['insurance']['due_days']}"
        
        print("SUCCESS: GET /api/settings/document-expiry returns all 5 doc types with correct defaults")
    
    def test_put_document_expiry_settings_updates_values(self):
        """PUT /api/settings/document-expiry updates the threshold values"""
        # First, update with custom values
        custom_config = {
            "passport": {"label": "Passport", "due_days": 90},
            "emirates_id": {"label": "Emirates ID", "due_days": 45},
            "visa": {"label": "Visa", "due_days": 45},
            "labour_card": {"label": "Labour Card", "due_days": 45},
            "insurance": {"label": "Medical Insurance", "due_days": 45}
        }
        
        response = requests.put(
            f"{BASE_URL}/api/settings/document-expiry",
            json=custom_config,
            headers={"Content-Type": "application/json"}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert "message" in data, "Response should contain 'message'"
        assert "config" in data, "Response should contain 'config'"
        
        # Verify the updated values in response
        assert data['config']['passport']['due_days'] == 90, "Passport should be updated to 90"
        assert data['config']['emirates_id']['due_days'] == 45, "Emirates ID should be updated to 45"
        
        # GET to verify persistence
        get_response = requests.get(f"{BASE_URL}/api/settings/document-expiry")
        assert get_response.status_code == 200
        
        persisted_data = get_response.json()
        assert persisted_data['passport']['due_days'] == 90, "Passport should persist as 90"
        assert persisted_data['emirates_id']['due_days'] == 45, "Emirates ID should persist as 45"
        
        print("SUCCESS: PUT /api/settings/document-expiry updates and persists values")
    
    def test_post_document_expiry_reset_restores_defaults(self):
        """POST /api/settings/document-expiry/reset resets to defaults"""
        # First, set custom values
        custom_config = {
            "passport": {"label": "Passport", "due_days": 30},
            "emirates_id": {"label": "Emirates ID", "due_days": 30},
            "visa": {"label": "Visa", "due_days": 30},
            "labour_card": {"label": "Labour Card", "due_days": 30},
            "insurance": {"label": "Medical Insurance", "due_days": 30}
        }
        
        requests.put(
            f"{BASE_URL}/api/settings/document-expiry",
            json=custom_config,
            headers={"Content-Type": "application/json"}
        )
        
        # Now reset
        response = requests.post(f"{BASE_URL}/api/settings/document-expiry/reset")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert "message" in data, "Response should contain 'message'"
        assert "config" in data, "Response should contain 'config'"
        
        # Verify defaults are restored
        assert data['config']['passport']['due_days'] == 120, "Passport should reset to 120"
        assert data['config']['emirates_id']['due_days'] == 60, "Emirates ID should reset to 60"
        assert data['config']['visa']['due_days'] == 60, "Visa should reset to 60"
        assert data['config']['labour_card']['due_days'] == 60, "Labour Card should reset to 60"
        assert data['config']['insurance']['due_days'] == 60, "Insurance should reset to 60"
        
        # GET to verify persistence
        get_response = requests.get(f"{BASE_URL}/api/settings/document-expiry")
        assert get_response.status_code == 200
        
        persisted_data = get_response.json()
        assert persisted_data['passport']['due_days'] == 120, "Passport should persist as 120 after reset"
        
        print("SUCCESS: POST /api/settings/document-expiry/reset restores defaults")
    
    def test_get_expiring_documents_returns_correct_structure(self):
        """GET /api/documents/expiring returns expiring documents with correct structure"""
        response = requests.get(f"{BASE_URL}/api/documents/expiring")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        
        # Verify response structure
        assert "summary" in data, "Response should contain 'summary'"
        assert "documents" in data, "Response should contain 'documents'"
        assert "by_status" in data, "Response should contain 'by_status'"
        
        # Verify summary structure
        summary = data['summary']
        assert "total_expiring" in summary, "Summary should contain 'total_expiring'"
        assert "expired" in summary, "Summary should contain 'expired'"
        assert "critical" in summary, "Summary should contain 'critical'"
        assert "warning" in summary, "Summary should contain 'warning'"
        
        # Verify by_status structure
        by_status = data['by_status']
        assert "expired" in by_status, "by_status should contain 'expired'"
        assert "critical" in by_status, "by_status should contain 'critical'"
        assert "warning" in by_status, "by_status should contain 'warning'"
        
        # If there are documents, verify document structure
        if data['documents']:
            doc = data['documents'][0]
            assert "employee_id" in doc, "Document should contain 'employee_id'"
            assert "employee_name" in doc, "Document should contain 'employee_name'"
            assert "document_type" in doc, "Document should contain 'document_type'"
            assert "expiry_date" in doc, "Document should contain 'expiry_date'"
            assert "days_until_expiry" in doc, "Document should contain 'days_until_expiry'"
            assert "status" in doc, "Document should contain 'status'"
            assert "threshold_days" in doc, "Document should contain 'threshold_days'"
        
        print(f"SUCCESS: GET /api/documents/expiring returns correct structure with {data['summary']['total_expiring']} expiring documents")
    
    def test_expiring_documents_uses_custom_thresholds(self):
        """GET /api/documents/expiring uses custom thresholds from settings"""
        # First, set a very high threshold to capture more documents
        high_threshold_config = {
            "passport": {"label": "Passport", "due_days": 365},
            "emirates_id": {"label": "Emirates ID", "due_days": 365},
            "visa": {"label": "Visa", "due_days": 365},
            "labour_card": {"label": "Labour Card", "due_days": 365},
            "insurance": {"label": "Medical Insurance", "due_days": 365}
        }
        
        requests.put(
            f"{BASE_URL}/api/settings/document-expiry",
            json=high_threshold_config,
            headers={"Content-Type": "application/json"}
        )
        
        # Get expiring documents with high threshold
        response_high = requests.get(f"{BASE_URL}/api/documents/expiring")
        assert response_high.status_code == 200
        high_count = response_high.json()['summary']['total_expiring']
        
        # Now set a very low threshold
        low_threshold_config = {
            "passport": {"label": "Passport", "due_days": 1},
            "emirates_id": {"label": "Emirates ID", "due_days": 1},
            "visa": {"label": "Visa", "due_days": 1},
            "labour_card": {"label": "Labour Card", "due_days": 1},
            "insurance": {"label": "Medical Insurance", "due_days": 1}
        }
        
        requests.put(
            f"{BASE_URL}/api/settings/document-expiry",
            json=low_threshold_config,
            headers={"Content-Type": "application/json"}
        )
        
        # Get expiring documents with low threshold
        response_low = requests.get(f"{BASE_URL}/api/documents/expiring")
        assert response_low.status_code == 200
        low_count = response_low.json()['summary']['total_expiring']
        
        # High threshold should capture more or equal documents than low threshold
        assert high_count >= low_count, f"High threshold ({high_count}) should capture >= low threshold ({low_count})"
        
        # Reset to defaults
        requests.post(f"{BASE_URL}/api/settings/document-expiry/reset")
        
        print(f"SUCCESS: Expiring documents uses custom thresholds (high: {high_count}, low: {low_count})")


class TestEmployeeCreationWithIssueDates:
    """Test that employee creation includes issue date fields"""
    
    def test_employee_full_endpoint_accepts_issue_dates(self):
        """POST /api/employees/full accepts issue date fields"""
        import uuid
        test_emp_id = f"TEST_DOC_{uuid.uuid4().hex[:6]}"
        
        employee_data = {
            "employee_id": test_emp_id,
            "password": "test123",
            "first_name": "Test",
            "last_name": "DocExpiry",
            "work_email": f"{test_emp_id}@test.com",
            "mobile_number": "0501234567",
            "role": "employee",
            "passport_number": "P123456",
            "passport_issue_date": "2020-01-15",
            "passport_expiry": "2030-01-15",
            "emirates_id": "784-1234-5678901-2",
            "emirates_id_issue_date": "2021-06-01",
            "emirates_id_expiry": "2026-06-01",
            "visa_number": "V987654",
            "visa_issue_date": "2022-03-10",
            "visa_expiry": "2025-03-10"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/employees/full",
            json=employee_data,
            headers={"Content-Type": "application/json"}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, "Employee creation should succeed"
        
        # Verify the employee was created with issue dates
        get_response = requests.get(f"{BASE_URL}/api/employees/{test_emp_id}/full")
        assert get_response.status_code == 200
        
        emp_data = get_response.json()
        assert emp_data.get("passport_issue_date") == "2020-01-15", "Passport issue date should be saved"
        assert emp_data.get("emirates_id_issue_date") == "2021-06-01", "Emirates ID issue date should be saved"
        assert emp_data.get("visa_issue_date") == "2022-03-10", "Visa issue date should be saved"
        
        print(f"SUCCESS: Employee creation accepts and saves issue date fields")
        
        # Cleanup - deactivate test employee
        requests.delete(f"{BASE_URL}/api/users/{test_emp_id}")


class TestPortalLogin:
    """Test portal login for accessing settings"""
    
    def test_superadmin_login(self):
        """Test superadmin can login"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "superadmin", "password": "test123"},
            headers={"Content-Type": "application/json"}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "user" in data, "Response should contain 'user'"
        assert data["user"]["role"] == "superadmin", "User should be superadmin"
        
        print("SUCCESS: superadmin login works")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
