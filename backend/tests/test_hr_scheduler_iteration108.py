"""
Test HR Scheduler APIs and related features for Iteration 108
Tests:
- HR Scheduler status, preview, dry-run, toggle APIs
- Module Permissions API
- Dashboard Total Users fix verification
- Employee Management endpoint verification
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestHRSchedulerAPIs:
    """HR Scheduler endpoint tests"""
    
    def test_scheduler_status(self):
        """GET /api/hr-scheduler/status - should return scheduler status"""
        response = requests.get(f"{BASE_URL}/api/hr-scheduler/status")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "enabled" in data, "Response should contain 'enabled' field"
        assert "running" in data, "Response should contain 'running' field"
        assert "next_check" in data, "Response should contain 'next_check' field"
        # last_run can be None if never run
        assert "last_run" in data, "Response should contain 'last_run' field"
        print(f"Scheduler status: enabled={data['enabled']}, running={data['running']}, next_check={data['next_check']}")
    
    def test_scheduler_preview_today(self):
        """GET /api/hr-scheduler/preview-today - should return today's celebrations"""
        response = requests.get(f"{BASE_URL}/api/hr-scheduler/preview-today")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "date" in data, "Response should contain 'date' field"
        assert "birthdays" in data, "Response should contain 'birthdays' field"
        assert "work_anniversaries" in data, "Response should contain 'work_anniversaries' field"
        assert "total" in data, "Response should contain 'total' field"
        assert isinstance(data["birthdays"], list), "birthdays should be a list"
        assert isinstance(data["work_anniversaries"], list), "work_anniversaries should be a list"
        print(f"Preview for {data['date']}: {len(data['birthdays'])} birthdays, {len(data['work_anniversaries'])} anniversaries, total={data['total']}")
    
    def test_scheduler_dry_run(self):
        """POST /api/hr-scheduler/run-now?dry_run=true - should execute dry run"""
        response = requests.post(f"{BASE_URL}/api/hr-scheduler/run-now?dry_run=true")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("dry_run") == True, "Response should indicate dry_run=True"
        assert "date" in data, "Response should contain 'date' field"
        assert "birthdays" in data, "Response should contain 'birthdays' field"
        assert "work_anniversaries" in data, "Response should contain 'work_anniversaries' field"
        assert "total_would_send" in data, "Response should contain 'total_would_send' field"
        print(f"Dry run for {data['date']}: would send {data['total_would_send']} emails")
    
    def test_scheduler_toggle_disable(self):
        """POST /api/hr-scheduler/toggle?enabled=false - should disable scheduler"""
        response = requests.post(f"{BASE_URL}/api/hr-scheduler/toggle?enabled=false")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("enabled") == False, "Scheduler should be disabled"
        assert "message" in data, "Response should contain 'message' field"
        print(f"Toggle result: enabled={data['enabled']}, message={data['message']}")
    
    def test_scheduler_toggle_enable(self):
        """POST /api/hr-scheduler/toggle?enabled=true - should enable scheduler"""
        response = requests.post(f"{BASE_URL}/api/hr-scheduler/toggle?enabled=true")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("enabled") == True, "Scheduler should be enabled"
        print(f"Toggle result: enabled={data['enabled']}, message={data.get('message')}")
    
    def test_scheduler_log(self):
        """GET /api/hr-scheduler/log - should return scheduler run history"""
        response = requests.get(f"{BASE_URL}/api/hr-scheduler/log?limit=10")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"Scheduler log: {len(data)} entries")


class TestModulePermissionsAPIs:
    """Module Permissions endpoint tests"""
    
    def test_module_permissions_list(self):
        """GET /api/module-permissions - should return permission matrix"""
        response = requests.get(f"{BASE_URL}/api/module-permissions")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Should return a list or dict of permissions
        assert data is not None, "Response should not be None"
        print(f"Module permissions response type: {type(data).__name__}")
    
    def test_my_modules_for_employee(self):
        """GET /api/my-modules/019 - should return employee-specific module permissions"""
        response = requests.get(f"{BASE_URL}/api/my-modules/019")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data or isinstance(data, dict), "Response should contain modules or be a dict"
        print(f"My modules for 019: {data}")
    
    def test_my_modules_for_superadmin(self):
        """GET /api/my-modules/superadmin - should return superadmin module permissions"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        print(f"My modules for superadmin: {data}")


class TestDashboardAndEmployeeFixes:
    """Verify previous bug fixes are still working"""
    
    def test_users_endpoint_returns_array(self):
        """GET /api/users - should return array of users (not error)"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), f"Response should be a list, got {type(data).__name__}"
        assert len(data) > 0, "Should have at least one user"
        print(f"Users endpoint returned {len(data)} users")
    
    def test_branches_endpoint(self):
        """GET /api/branches - should return array of branches"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), f"Response should be a list, got {type(data).__name__}"
        print(f"Branches endpoint returned {len(data)} branches")
    
    def test_forms_endpoint(self):
        """GET /api/forms - should return array of forms"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), f"Response should be a list, got {type(data).__name__}"
        print(f"Forms endpoint returned {len(data)} forms")
    
    def test_departments_endpoint(self):
        """GET /api/departments - should return array of departments"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), f"Response should be a list, got {type(data).__name__}"
        print(f"Departments endpoint returned {len(data)} departments")


class TestLoginAndAuth:
    """Test login functionality"""
    
    def test_superadmin_login(self):
        """POST /api/login - superadmin login should work"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "user" in data, "Response should contain 'user' field"
        assert data["user"]["employee_id"] == "superadmin", "Should return superadmin user"
        print(f"Superadmin login successful: {data['user']['name']}")
    
    def test_employee_login(self):
        """POST /api/login - employee 019 login should work"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "019",
            "password": "1"
        })
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "user" in data, "Response should contain 'user' field"
        assert data["user"]["employee_id"] == "019", "Should return employee 019"
        print(f"Employee 019 login successful: {data['user']['name']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
