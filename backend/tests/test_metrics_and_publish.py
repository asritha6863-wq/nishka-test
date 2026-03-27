"""
Backend API tests for Nishka Jewellery Employee Performance Management System
Tests for: Additional Metrics API, Form Publishing API
"""

import pytest
import requests
import os
from datetime import datetime
import uuid

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')


class TestMetricsAPI:
    """Test cases for /api/metrics endpoints"""
    
    def test_get_metrics_returns_200(self):
        """GET /api/metrics should return 200 and a list"""
        response = requests.get(f"{BASE_URL}/api/metrics")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"GET /api/metrics returned {len(data)} metrics")
    
    def test_get_metrics_with_filter(self):
        """GET /api/metrics with employee_id filter"""
        response = requests.get(f"{BASE_URL}/api/metrics?employee_id=EMP001")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # All returned metrics should be for EMP001
        for metric in data:
            assert metric.get('employee_id') == 'EMP001'
        print(f"GET /api/metrics?employee_id=EMP001 returned {len(data)} metrics")
    
    def test_create_metric_google_review(self):
        """POST /api/metrics - Create Google Review metric"""
        test_metric = {
            "employee_id": "EMP001",
            "branch_id": "BR001",
            "metric_type": "google_review",
            "value": 4.8,
            "details": "TEST_metric_from_pytest",
            "date": datetime.utcnow().isoformat()
        }
        
        response = requests.post(
            f"{BASE_URL}/api/metrics?entered_by=HR001",
            json=test_metric
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert 'metric_id' in data
        assert data['employee_id'] == test_metric['employee_id']
        assert data['metric_type'] == 'google_review'
        assert data['value'] == 4.8
        assert data['entered_by'] == 'HR001'
        print(f"Created metric with ID: {data['metric_id']}")
    
    def test_create_metric_leads(self):
        """POST /api/metrics - Create Leads metric"""
        test_metric = {
            "employee_id": "EMP001",
            "branch_id": "BR001",
            "metric_type": "lead",
            "value": 15,
            "details": "TEST_leads_from_pytest",
            "date": datetime.utcnow().isoformat()
        }
        
        response = requests.post(
            f"{BASE_URL}/api/metrics?entered_by=HR001",
            json=test_metric
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data['metric_type'] == 'lead'
        assert data['value'] == 15
        print(f"Created lead metric with ID: {data['metric_id']}")
    
    def test_create_metric_training_hours(self):
        """POST /api/metrics - Create Training Hours metric"""
        test_metric = {
            "employee_id": "EMP001",
            "branch_id": None,
            "metric_type": "training_hours",
            "value": 8.5,
            "details": "TEST_training_pytest",
            "date": datetime.utcnow().isoformat()
        }
        
        response = requests.post(
            f"{BASE_URL}/api/metrics?entered_by=HR001",
            json=test_metric
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data['metric_type'] == 'training_hours'
        print(f"Created training_hours metric with ID: {data['metric_id']}")
    
    def test_get_metrics_summary(self):
        """GET /api/metrics/summary/{employee_id} - Get employee metrics summary"""
        response = requests.get(f"{BASE_URL}/api/metrics/summary/EMP001")
        assert response.status_code == 200
        data = response.json()
        
        # Verify summary structure
        assert 'google_reviews' in data
        assert 'leads' in data
        assert 'count' in data['google_reviews']
        assert 'average_rating' in data['google_reviews']
        assert 'total' in data['leads']
        print(f"Metrics summary for EMP001: Reviews={data['google_reviews']['count']}, Leads={data['leads']['total']}")


class TestFormPublishAPI:
    """Test cases for form publishing endpoints"""
    
    def test_get_forms_returns_200(self):
        """GET /api/forms should return 200 and list of forms"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0, "Expected at least one form in the system"
        print(f"GET /api/forms returned {len(data)} forms")
    
    def test_get_published_forms(self):
        """GET /api/forms?status=published should return published forms"""
        response = requests.get(f"{BASE_URL}/api/forms?status=published")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        
        for form in data:
            assert form.get('status') == 'published'
        print(f"Found {len(data)} published forms")
    
    def test_get_form_by_id(self):
        """GET /api/forms/{form_id} - Get specific form details"""
        # First get a form ID
        forms_response = requests.get(f"{BASE_URL}/api/forms?status=published")
        forms = forms_response.json()
        
        if not forms:
            pytest.skip("No published forms available for testing")
        
        form_id = forms[0]['form_id']
        
        response = requests.get(f"{BASE_URL}/api/forms/{form_id}")
        assert response.status_code == 200
        data = response.json()
        
        assert data['form_id'] == form_id
        assert 'title' in data
        assert 'questions' in data
        print(f"Form '{data['title']}' has {len(data['questions'])} questions")
    
    def test_publish_form_to_employee(self):
        """POST /api/forms/{form_id}/publish - Publish form to specific employees"""
        # Get a published form
        forms_response = requests.get(f"{BASE_URL}/api/forms?status=published")
        forms = forms_response.json()
        
        if not forms:
            pytest.skip("No published forms available for testing")
        
        form_id = forms[0]['form_id']
        test_employee_id = f"TEST_PUBLISH_{uuid.uuid4().hex[:8]}"
        
        publish_data = {
            "form_id": form_id,
            "assigned_to": [test_employee_id],
            "start_date": "2026-02-12T00:00:00",
            "end_date": "2026-03-14T00:00:00"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms/{form_id}/publish?assigned_by=HR001",
            json=publish_data
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'assignment_id' in data
        assert data['form_id'] == form_id
        assert test_employee_id in data['assigned_to']
        assert data['status'] == 'active'
        assert data['assigned_by'] == 'HR001'
        print(f"Form published successfully. Assignment ID: {data['assignment_id']}")
    
    def test_get_form_assignments(self):
        """GET /api/forms/{form_id}/assignments - Get all assignments for a form"""
        # Get a published form
        forms_response = requests.get(f"{BASE_URL}/api/forms?status=published")
        forms = forms_response.json()
        
        if not forms:
            pytest.skip("No published forms available for testing")
        
        form_id = forms[0]['form_id']
        
        response = requests.get(f"{BASE_URL}/api/forms/{form_id}/assignments")
        assert response.status_code == 200
        data = response.json()
        
        assert isinstance(data, list)
        print(f"Form {form_id} has {len(data)} assignments")
        
        # Verify assignment structure if any exist
        if data:
            assignment = data[0]
            assert 'assignment_id' in assignment
            assert 'assigned_to' in assignment
            assert 'start_date' in assignment
            assert 'end_date' in assignment


class TestUsersAPI:
    """Test cases for users API to support publishing flow"""
    
    def test_get_all_users(self):
        """GET /api/users - Get all users"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0
        print(f"Found {len(data)} users in the system")
    
    def test_get_users_by_role(self):
        """GET /api/users?role=employee - Get users by role"""
        response = requests.get(f"{BASE_URL}/api/users?role=employee")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        
        for user in data:
            assert user.get('role') == 'employee'
        print(f"Found {len(data)} employees")


class TestDepartmentsAPI:
    """Test cases for departments API (used in publish form)"""
    
    def test_get_departments(self):
        """GET /api/departments - Get all active departments"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} active departments")
        
        # Verify structure
        if data:
            dept = data[0]
            assert 'department_id' in dept
            assert 'name' in dept


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
