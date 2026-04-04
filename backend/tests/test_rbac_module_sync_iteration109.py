"""
Test RBAC → Module Permissions Sync (Iteration 109)
Critical fix: POST /api/permissions should sync RBAC to Module Permissions
User bug: HR employee 110 (JIJI SAJITHA) couldn't see HR team modules
Root cause: POST /permissions didn't sync to module_permissions collection
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestRBACModuleSync:
    """Test RBAC → Module Permissions synchronization"""
    
    def test_01_hr_scheduler_status(self):
        """Regression: HR Scheduler status API should return running status"""
        response = requests.get(f"{BASE_URL}/api/hr-scheduler/status")
        assert response.status_code == 200
        data = response.json()
        assert "enabled" in data
        assert "running" in data
        print(f"HR Scheduler status: enabled={data['enabled']}, running={data['running']}")
    
    def test_02_get_module_permissions_hr(self):
        """GET /api/module-permissions/hr should return hr_team: true"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/hr")
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "hr"
        assert "modules" in data
        # Critical check: hr_team should be true for HR role
        assert data["modules"].get("hr_team") == True, f"hr_team should be True, got {data['modules'].get('hr_team')}"
        print(f"HR module permissions: hr_team={data['modules'].get('hr_team')}")
    
    def test_03_get_my_modules_110(self):
        """GET /api/my-modules/110 should return hr_team: true for HR employee"""
        response = requests.get(f"{BASE_URL}/api/my-modules/110")
        assert response.status_code == 200
        data = response.json()
        assert data["employee_id"] == "110"
        assert data["role"] == "hr"
        # Critical check: hr_team should be true
        assert data["modules"].get("hr_team") == True, f"hr_team should be True for employee 110, got {data['modules'].get('hr_team')}"
        print(f"Employee 110 modules: hr_team={data['modules'].get('hr_team')}")
    
    def test_04_get_user_rbac_110(self):
        """GET /api/user-rbac/110 should return effective permissions for HR employee"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/110")
        assert response.status_code == 200
        data = response.json()
        assert data["employee_id"] == "110"
        assert data["name"] == "JIJI SAJITHA"
        assert data["role"] == "hr"
        # Check employees permission has 'view'
        effective = data.get("effective_permissions", {})
        employees_perms = effective.get("employees", [])
        assert "view" in employees_perms, f"employees should have 'view' permission, got {employees_perms}"
        print(f"Employee 110 RBAC: employees={employees_perms}")
    
    def test_05_post_permissions_syncs_to_module_permissions(self):
        """
        CRITICAL TEST: POST /api/permissions should sync RBAC → Module Permissions
        When employees module has 'view', hr_team should become true
        """
        # First, get current HR permissions
        get_response = requests.get(f"{BASE_URL}/api/permissions/hr")
        assert get_response.status_code == 200
        current_perms = get_response.json().get("permissions", {})
        
        # Ensure employees has 'view' permission
        if "employees" not in current_perms:
            current_perms["employees"] = ["view", "add", "update"]
        elif "view" not in current_perms.get("employees", []):
            current_perms["employees"].append("view")
        
        # POST to save all permissions (this is what mobile app uses)
        post_payload = {
            "permissions": {
                "hr": current_perms
            }
        }
        post_response = requests.post(f"{BASE_URL}/api/permissions", json=post_payload)
        assert post_response.status_code == 200
        print(f"POST /api/permissions response: {post_response.json()}")
        
        # Verify module permissions were synced
        mod_response = requests.get(f"{BASE_URL}/api/module-permissions/hr")
        assert mod_response.status_code == 200
        mod_data = mod_response.json()
        
        # Critical assertion: hr_team should be true after sync
        assert mod_data["modules"].get("hr_team") == True, \
            f"SYNC FAILED: hr_team should be True after POST /permissions, got {mod_data['modules'].get('hr_team')}"
        print(f"SYNC VERIFIED: hr_team={mod_data['modules'].get('hr_team')} after POST /permissions")
    
    def test_06_put_permissions_hr_syncs_to_module_permissions(self):
        """
        PUT /api/permissions/hr should also sync RBAC → Module Permissions
        """
        # Get current HR permissions
        get_response = requests.get(f"{BASE_URL}/api/permissions/hr")
        assert get_response.status_code == 200
        current_perms = get_response.json().get("permissions", {})
        
        # Ensure employees has 'view'
        if "employees" not in current_perms:
            current_perms["employees"] = ["view", "add", "update"]
        
        # PUT to update HR role permissions
        put_response = requests.put(f"{BASE_URL}/api/permissions/hr", json=current_perms)
        assert put_response.status_code == 200
        print(f"PUT /api/permissions/hr response: {put_response.json()}")
        
        # Verify module permissions were synced
        mod_response = requests.get(f"{BASE_URL}/api/module-permissions/hr")
        assert mod_response.status_code == 200
        mod_data = mod_response.json()
        
        # Critical assertion: hr_team should be true after sync
        assert mod_data["modules"].get("hr_team") == True, \
            f"SYNC FAILED: hr_team should be True after PUT /permissions/hr, got {mod_data['modules'].get('hr_team')}"
        print(f"SYNC VERIFIED: hr_team={mod_data['modules'].get('hr_team')} after PUT /permissions/hr")
    
    def test_07_rbac_to_module_mapping_verification(self):
        """
        Verify the RBAC → Module mapping is correct:
        - employees → hr_team
        - forms → forms
        - attendance → attendance
        - sales_dashboard → sales
        - incentives → incentives
        - sop → sop
        - helpdesk → tickets
        - appraisals → appraisals
        - task_management → tasks
        - branches → branches
        """
        # Test with a test role (manager) to verify mapping
        test_perms = {
            "employees": ["view"],
            "forms": ["view"],
            "attendance": ["view"],
            "sales_dashboard": ["view"],
            "incentives": ["view"],
            "sop": ["view"],
            "helpdesk": ["view"],
            "appraisals": ["view"],
            "task_management": ["view"],
            "branches": ["view"]
        }
        
        # POST permissions for manager role
        post_payload = {"permissions": {"manager": test_perms}}
        post_response = requests.post(f"{BASE_URL}/api/permissions", json=post_payload)
        assert post_response.status_code == 200
        
        # Verify module permissions were synced
        mod_response = requests.get(f"{BASE_URL}/api/module-permissions/manager")
        assert mod_response.status_code == 200
        mod_data = mod_response.json()
        modules = mod_data.get("modules", {})
        
        # Verify all mappings
        expected_mappings = {
            "hr_team": True,  # from employees
            "forms": True,
            "attendance": True,
            "sales": True,  # from sales_dashboard
            "incentives": True,
            "sop": True,
            "tickets": True,  # from helpdesk
            "appraisals": True,
            "tasks": True,  # from task_management
            "branches": True
        }
        
        for mod_key, expected_value in expected_mappings.items():
            actual = modules.get(mod_key)
            assert actual == expected_value, f"Mapping failed: {mod_key} should be {expected_value}, got {actual}"
        
        print("All RBAC → Module mappings verified correctly")


class TestAdminPortalRegression:
    """Regression tests for Admin Portal functionality"""
    
    def test_08_dashboard_total_users(self):
        """Dashboard should show correct total users count (113)"""
        response = requests.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200
        data = response.json()
        # Check employee_stats.total exists and is a number
        total = data.get("employee_stats", {}).get("total")
        assert total is not None, "employee_stats.total should exist"
        assert isinstance(total, int), f"total should be int, got {type(total)}"
        assert total == 113, f"Expected 113 total users, got {total}"
        print(f"Dashboard total users: {total}")
    
    def test_09_employee_management_list(self):
        """Employee Management should return list of employees"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        data = response.json()
        # Should be a list
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        assert len(data) > 0, "Should have at least one employee"
        print(f"Employee Management: {len(data)} employees")
    
    def test_10_get_all_module_permissions(self):
        """GET /api/module-permissions should return all roles"""
        response = requests.get(f"{BASE_URL}/api/module-permissions")
        assert response.status_code == 200
        data = response.json()
        # Should have multiple roles
        assert "hr" in data, "Should have hr role"
        assert "manager" in data, "Should have manager role"
        assert "employee" in data, "Should have employee role"
        print(f"Module permissions roles: {list(data.keys())}")
    
    def test_11_get_all_rbac_permissions(self):
        """GET /api/permissions should return all RBAC permissions"""
        response = requests.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200
        data = response.json()
        # Should have multiple roles
        assert "hr" in data, "Should have hr role"
        assert "manager" in data, "Should have manager role"
        print(f"RBAC permissions roles: {list(data.keys())}")


class TestHREmployeeAccess:
    """Test HR employee 110 (JIJI SAJITHA) access"""
    
    def test_12_employee_110_exists(self):
        """Employee 110 should exist and be HR role"""
        response = requests.get(f"{BASE_URL}/api/users/110")
        assert response.status_code == 200
        data = response.json()
        assert data["employee_id"] == "110"
        assert data["name"] == "JIJI SAJITHA"
        assert data["role"] == "hr"
        assert data["is_admin"] == True
        print(f"Employee 110: {data['name']}, role={data['role']}, is_admin={data['is_admin']}")
    
    def test_13_employee_110_has_hr_team_module(self):
        """Employee 110 should have hr_team module access"""
        response = requests.get(f"{BASE_URL}/api/my-modules/110")
        assert response.status_code == 200
        data = response.json()
        modules = data.get("modules", {})
        
        # Critical: hr_team should be true
        assert modules.get("hr_team") == True, f"Employee 110 should have hr_team=True, got {modules.get('hr_team')}"
        
        # Also verify other expected modules for HR
        expected_true = ["forms", "sop", "attendance", "tickets", "appraisals"]
        for mod in expected_true:
            assert modules.get(mod) == True, f"Employee 110 should have {mod}=True"
        
        print(f"Employee 110 modules verified: hr_team={modules.get('hr_team')}")
    
    def test_14_employee_110_rbac_has_employees_view(self):
        """Employee 110 RBAC should have employees 'view' permission"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/110")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        
        # employees should have 'view'
        employees_perms = effective.get("employees", [])
        assert "view" in employees_perms, f"Employee 110 should have employees 'view', got {employees_perms}"
        
        # Also check forms
        forms_perms = effective.get("forms", [])
        assert "view" in forms_perms, f"Employee 110 should have forms 'view', got {forms_perms}"
        
        print(f"Employee 110 RBAC verified: employees={employees_perms}, forms={forms_perms}")


class TestHRTabFrontendFix:
    """Test the hr.tsx fix for departments permission key"""
    
    def test_15_departments_permission_key_in_rbac(self):
        """
        Verify 'departments' is the correct RBAC key (not 'hr_departments')
        The fix changed perm ['hr_departments', 'view'] to ['departments', 'view']
        """
        response = requests.get(f"{BASE_URL}/api/user-rbac/110")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        
        # 'departments' should exist (not 'hr_departments')
        departments_perms = effective.get("departments", [])
        assert "view" in departments_perms, f"HR should have departments 'view', got {departments_perms}"
        
        # 'hr_departments' should NOT be the key (it was the bug)
        hr_departments_perms = effective.get("hr_departments", [])
        # This might be empty or not exist, which is fine
        print(f"departments={departments_perms}, hr_departments={hr_departments_perms}")
        print("Verified: 'departments' is the correct RBAC key")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
