"""
Backend tests for HR Dashboard and Score Dashboard APIs
Tests: /api/dashboard/hr, /api/scores/store-summary/{branch_id}
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')
BASE_URL = BASE_URL.rstrip('/')

# Test credentials
HR_CREDS = {"employee_id": "HR001", "password": "test123"}
DIR_CREDS = {"employee_id": "DIR001", "password": "test123"}
EMP_CREDS = {"employee_id": "EMP001", "password": "test123"}


@pytest.fixture(scope="module")
def api_client():
    """Shared requests session"""
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


class TestLogin:
    """Test login functionality"""
    
    def test_hr_login(self, api_client):
        """Test HR login"""
        response = api_client.post(f"{BASE_URL}/api/login", json=HR_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"
        print(f"HR login successful - user: {data['user']['name']}")
    
    def test_director_login(self, api_client):
        """Test Director login"""
        response = api_client.post(f"{BASE_URL}/api/login", json=DIR_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "director"
        print(f"Director login successful - user: {data['user']['name']}, branch: {data['user']['branch_id']}")
    
    def test_employee_login(self, api_client):
        """Test Employee login"""
        response = api_client.post(f"{BASE_URL}/api/login", json=EMP_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "employee"
        print(f"Employee login successful - user: {data['user']['name']}")


class TestHRDashboard:
    """Test HR Dashboard API endpoint"""
    
    def test_hr_dashboard_returns_correct_structure(self, api_client):
        """Test /api/dashboard/hr returns correct nested structure"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        # Check employee_stats structure
        assert "employee_stats" in data
        assert "total" in data["employee_stats"]
        assert "by_role" in data["employee_stats"]
        
        # Check organization structure
        assert "organization" in data
        assert "branches" in data["organization"]
        assert "departments" in data["organization"]
        
        # Check assessment_stats structure
        assert "assessment_stats" in data
        assert "total_forms" in data["assessment_stats"]
        assert "published_forms" in data["assessment_stats"]
        assert "pending_assessments" in data["assessment_stats"]
        assert "pending_reviews" in data["assessment_stats"]
        
        print(f"HR Dashboard structure validated")
    
    def test_hr_dashboard_total_employees_is_40(self, api_client):
        """Test /api/dashboard/hr returns 40 total employees"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        total_employees = data["employee_stats"]["total"]
        assert total_employees == 40, f"Expected 40 employees, got {total_employees}"
        print(f"Total employees: {total_employees}")
    
    def test_hr_dashboard_branches_is_8(self, api_client):
        """Test /api/dashboard/hr returns 8 branches"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        total_branches = data["organization"]["branches"]
        assert total_branches == 8, f"Expected 8 branches, got {total_branches}"
        print(f"Total branches: {total_branches}")
    
    def test_hr_dashboard_departments_is_12(self, api_client):
        """Test /api/dashboard/hr returns 12 departments"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        total_departments = data["organization"]["departments"]
        assert total_departments == 12, f"Expected 12 departments, got {total_departments}"
        print(f"Total departments: {total_departments}")
    
    def test_hr_dashboard_active_forms_is_11(self, api_client):
        """Test /api/dashboard/hr returns 11 published forms"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        published_forms = data["assessment_stats"]["published_forms"]
        assert published_forms == 11, f"Expected 11 published forms, got {published_forms}"
        print(f"Published forms: {published_forms}")
    
    def test_hr_dashboard_by_role_breakdown(self, api_client):
        """Test /api/dashboard/hr returns correct role breakdown"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        by_role = data["employee_stats"]["by_role"]
        
        # Check all roles are present
        expected_roles = ["employee", "manager", "director", "hod", "hr", "coo"]
        for role in expected_roles:
            assert role in by_role, f"Missing role '{role}' in by_role breakdown"
        
        # Calculate total from roles
        total_from_roles = sum(by_role.values())
        assert total_from_roles == data["employee_stats"]["total"], \
            f"Sum of roles ({total_from_roles}) doesn't match total ({data['employee_stats']['total']})"
        
        print(f"Role breakdown: {by_role}")


class TestScoreDashboard:
    """Test Score Dashboard API endpoints"""
    
    def test_get_published_forms(self, api_client):
        """Test getting published forms for Score Dashboard form selector"""
        response = api_client.get(f"{BASE_URL}/api/forms?status=published")
        assert response.status_code == 200
        data = response.json()
        
        # Should return list of forms
        assert isinstance(data, list)
        assert len(data) >= 1, "No published forms found"
        
        # Each form should have form_id and title
        for form in data[:3]:  # Check first 3
            assert "form_id" in form
            assert "title" in form
            print(f"Form: {form['title']} (status: {form.get('status')})")
        
        print(f"Total published forms: {len(data)}")
    
    def test_get_branches_for_store_selector(self, api_client):
        """Test getting branches for Score Dashboard store selector"""
        response = api_client.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        data = response.json()
        
        # Should return list of branches
        assert isinstance(data, list)
        assert len(data) >= 1, "No branches found"
        
        # Filter out HEAD_OFFICE (as Score Dashboard does)
        retail_branches = [b for b in data if b.get("branch_id") != "HEAD_OFFICE"]
        
        # Each branch should have branch_id and name
        for branch in retail_branches[:3]:  # Check first 3
            assert "branch_id" in branch
            assert "name" in branch
            print(f"Branch: {branch['name']} ({branch['branch_id']})")
        
        print(f"Total retail branches: {len(retail_branches)}")
    
    def test_score_store_summary_endpoint(self, api_client):
        """Test /api/scores/store-summary/{branch_id} endpoint"""
        # First get a valid branch and form
        forms_resp = api_client.get(f"{BASE_URL}/api/forms?status=published")
        branches_resp = api_client.get(f"{BASE_URL}/api/branches")
        
        forms = forms_resp.json()
        branches = [b for b in branches_resp.json() if b.get("branch_id") != "HEAD_OFFICE"]
        
        if not forms or not branches:
            pytest.skip("No forms or branches available")
        
        form_id = forms[0]["form_id"]
        branch_id = branches[0]["branch_id"]
        
        # Call score summary endpoint
        response = api_client.get(
            f"{BASE_URL}/api/scores/store-summary/{branch_id}",
            params={"form_id": form_id, "month": 2, "year": 2026}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should return list of employee scores
        assert isinstance(data, list)
        
        if len(data) > 0:
            # Check first employee score structure
            emp = data[0]
            assert "employee_id" in emp
            assert "employee_name" in emp
            assert "total_score" in emp
            assert "total_max_score" in emp
            assert "percentage" in emp
            print(f"First employee score: {emp['employee_name']} - {emp['percentage']}%")
        else:
            print("No employee scores for this period (expected if no targets set)")
    
    def test_score_store_summary_requires_form_id(self, api_client):
        """Test that store summary returns 422 when form_id is missing"""
        branches_resp = api_client.get(f"{BASE_URL}/api/branches")
        branches = [b for b in branches_resp.json() if b.get("branch_id") != "HEAD_OFFICE"]
        
        if not branches:
            pytest.skip("No branches available")
        
        branch_id = branches[0]["branch_id"]
        
        # Call without form_id
        response = api_client.get(
            f"{BASE_URL}/api/scores/store-summary/{branch_id}",
            params={"month": 2, "year": 2026}
        )
        
        # Should return 422 (validation error) or 404
        assert response.status_code in [422, 404, 400], \
            f"Expected 422/404/400 when form_id missing, got {response.status_code}"
        print(f"Missing form_id returns: {response.status_code}")


class TestAssessmentStatus:
    """Test assessment status in HR Dashboard"""
    
    def test_assessment_stats_present(self, api_client):
        """Test assessment stats are present in HR dashboard"""
        response = api_client.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        
        stats = data["assessment_stats"]
        
        # Check all required fields
        assert "pending_assessments" in stats
        assert "pending_reviews" in stats
        assert "total_forms" in stats
        
        print(f"Assessment stats: pending_assessments={stats['pending_assessments']}, "
              f"pending_reviews={stats['pending_reviews']}, total_forms={stats['total_forms']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
