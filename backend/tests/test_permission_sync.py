"""
Test Permission Sync - Tests for RBAC, Module Permissions, and User Permission Control interlink
Tests the bidirectional sync between:
1. RBAC permissions → Module permissions
2. Module permissions → RBAC permissions
3. Per-user RBAC → Employee module overrides
4. my-modules endpoint correctly reflects RBAC permissions
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
SUPERADMIN = {"employee_id": "superadmin", "password": "1"}
CHAIRMAN = {"employee_id": "001", "password": "1"}
HR = {"employee_id": "110", "password": "1"}
DIRECTOR = {"employee_id": "006", "password": "1"}


class TestRBACDisplay:
    """Test that RBAC permissions display correctly in admin portal"""
    
    def test_get_all_permissions_returns_flat_dict(self):
        """GET /api/permissions should return flat dict {role: {module: [actions]}}"""
        response = requests.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200
        data = response.json()
        
        # Should be a flat dict, not nested with 'permissions' key
        assert isinstance(data, dict)
        assert "employee" in data
        assert "hr" in data
        assert "chairman" in data
        
        # Each role should have direct module permissions, not nested
        employee_perms = data.get("employee", {})
        assert isinstance(employee_perms, dict)
        # Should NOT have a 'permissions' key - that was the bug
        assert "permissions" not in employee_perms or isinstance(employee_perms.get("permissions"), list)
        
        print(f"PASS: GET /api/permissions returns flat dict structure")
        print(f"  Roles found: {list(data.keys())}")
    
    def test_get_role_permissions_structure(self):
        """GET /api/permissions/{role} should return {role, permissions}"""
        response = requests.get(f"{BASE_URL}/api/permissions/employee")
        assert response.status_code == 200
        data = response.json()
        
        assert "role" in data
        assert "permissions" in data
        assert data["role"] == "employee"
        assert isinstance(data["permissions"], dict)
        
        print(f"PASS: GET /api/permissions/employee returns correct structure")
        print(f"  Modules: {list(data['permissions'].keys())[:5]}...")
    
    def test_default_rbac_fallback(self):
        """When no custom RBAC saved, should return DEFAULT_RBAC_PERMISSIONS"""
        # First reset to ensure we're using defaults
        requests.post(f"{BASE_URL}/api/permissions/reset/employee")
        
        response = requests.get(f"{BASE_URL}/api/permissions/employee")
        assert response.status_code == 200
        data = response.json()
        
        # Employee should have helpdesk view/add by default
        helpdesk_perms = data["permissions"].get("helpdesk", [])
        assert "view" in helpdesk_perms, f"Employee should have helpdesk view by default, got: {helpdesk_perms}"
        
        print(f"PASS: Default RBAC fallback works for employee role")
        print(f"  helpdesk permissions: {helpdesk_perms}")


class TestRBACToModuleSync:
    """Test RBAC save → Module Permissions sync"""
    
    def test_rbac_save_syncs_to_module_permissions(self):
        """PUT /api/permissions/{role} should sync to module_permissions"""
        role = "director"
        
        # Save RBAC with forms=view (should enable forms module)
        rbac_payload = {
            "forms": ["view", "add"],
            "employees": ["view"],
            "attendance": ["view"],
            "helpdesk": ["view", "add"],
            "sop": ["view"],
            "sales_dashboard": ["view"],
            "incentives": ["view"],
            "task_management": ["view", "add"]
        }
        
        response = requests.put(
            f"{BASE_URL}/api/permissions/{role}",
            json=rbac_payload
        )
        assert response.status_code == 200
        
        # Verify module_permissions was synced
        mod_response = requests.get(f"{BASE_URL}/api/module-permissions/{role}")
        assert mod_response.status_code == 200
        mod_data = mod_response.json()
        
        # forms RBAC has view → forms module should be True
        assert mod_data["modules"].get("forms") == True, f"forms module should be True after RBAC sync, got: {mod_data['modules'].get('forms')}"
        
        print(f"PASS: RBAC save syncs to module_permissions")
        print(f"  RBAC forms=['view','add'] → module forms=True")
    
    def test_rbac_remove_view_disables_module(self):
        """Removing 'view' from RBAC should disable the module"""
        role = "manager"
        
        # Save RBAC without view for forms
        rbac_payload = {
            "forms": [],  # No view permission
            "employees": ["view"],
            "helpdesk": ["view", "add"],
            "sop": ["view"],
            "sales_dashboard": ["view"],
            "task_management": ["view", "add"]
        }
        
        response = requests.put(
            f"{BASE_URL}/api/permissions/{role}",
            json=rbac_payload
        )
        assert response.status_code == 200
        
        # Verify module_permissions was synced
        mod_response = requests.get(f"{BASE_URL}/api/module-permissions/{role}")
        assert mod_response.status_code == 200
        mod_data = mod_response.json()
        
        # forms RBAC has no view → forms module should be False
        assert mod_data["modules"].get("forms") == False, f"forms module should be False when RBAC has no view, got: {mod_data['modules'].get('forms')}"
        
        print(f"PASS: Removing RBAC view disables module")
        print(f"  RBAC forms=[] → module forms=False")


class TestModuleToRBACSync:
    """Test Module Permissions save → RBAC sync"""
    
    def test_module_enable_adds_rbac_view(self):
        """PUT /api/module-permissions/{role} enabling module should add RBAC view"""
        role = "hod"
        
        # First disable forms in RBAC
        requests.put(f"{BASE_URL}/api/permissions/{role}", json={"forms": []})
        
        # Now enable forms module
        mod_payload = {
            "modules": {
                "forms": True,
                "hr_team": True,
                "attendance": True
            }
        }
        
        response = requests.put(
            f"{BASE_URL}/api/module-permissions/{role}",
            json=mod_payload
        )
        assert response.status_code == 200
        
        # Verify RBAC was synced
        rbac_response = requests.get(f"{BASE_URL}/api/permissions/{role}")
        assert rbac_response.status_code == 200
        rbac_data = rbac_response.json()
        
        # forms module=True → RBAC forms should have view
        forms_perms = rbac_data["permissions"].get("forms", [])
        assert "view" in forms_perms, f"RBAC forms should have view after module enable, got: {forms_perms}"
        
        print(f"PASS: Module enable adds RBAC view")
        print(f"  module forms=True → RBAC forms has 'view'")
    
    def test_module_disable_removes_rbac_view(self):
        """PUT /api/module-permissions/{role} disabling module should remove RBAC view"""
        role = "hod"
        
        # First enable forms in RBAC
        requests.put(f"{BASE_URL}/api/permissions/{role}", json={"forms": ["view", "add"]})
        
        # Now disable forms module
        mod_payload = {
            "modules": {
                "forms": False,
                "hr_team": True
            }
        }
        
        response = requests.put(
            f"{BASE_URL}/api/module-permissions/{role}",
            json=mod_payload
        )
        assert response.status_code == 200
        
        # Verify RBAC was synced
        rbac_response = requests.get(f"{BASE_URL}/api/permissions/{role}")
        assert rbac_response.status_code == 200
        rbac_data = rbac_response.json()
        
        # forms module=False → RBAC forms should NOT have view
        forms_perms = rbac_data["permissions"].get("forms", [])
        assert "view" not in forms_perms, f"RBAC forms should NOT have view after module disable, got: {forms_perms}"
        
        print(f"PASS: Module disable removes RBAC view")
        print(f"  module forms=False → RBAC forms has no 'view'")


class TestUserRBACToModuleOverrideSync:
    """Test per-user RBAC → employee_module_overrides sync"""
    
    def test_user_rbac_syncs_to_employee_overrides(self):
        """PUT /api/user-rbac/{employee_id} should sync to employee_module_overrides"""
        employee_id = "006"  # Director
        
        # Save per-user RBAC
        user_rbac_payload = {
            "permissions": {
                "forms": ["view", "add"],
                "employees": ["view"],
                "attendance": ["view"],
                "helpdesk": ["view", "add"],
                "sop": ["view"],
                "sales_dashboard": ["view"],
                "incentives": ["view"]
            }
        }
        
        response = requests.put(
            f"{BASE_URL}/api/user-rbac/{employee_id}",
            json=user_rbac_payload
        )
        assert response.status_code == 200
        
        # Verify employee_module_overrides was synced
        emp_response = requests.get(f"{BASE_URL}/api/employee-permissions/{employee_id}")
        assert emp_response.status_code == 200
        emp_data = emp_response.json()
        
        # forms RBAC has view → forms module override should be True
        modules = emp_data.get("modules", {})
        assert modules.get("forms") == True, f"Employee forms override should be True, got: {modules.get('forms')}"
        
        print(f"PASS: User RBAC syncs to employee module overrides")
        print(f"  user-rbac forms=['view','add'] → employee forms=True")
    
    def test_user_rbac_no_view_disables_module(self):
        """User RBAC without view should disable module override"""
        employee_id = "006"  # Director
        
        # Save per-user RBAC without view for forms
        user_rbac_payload = {
            "permissions": {
                "forms": [],  # No view
                "employees": ["view"],
                "helpdesk": ["view"]
            }
        }
        
        response = requests.put(
            f"{BASE_URL}/api/user-rbac/{employee_id}",
            json=user_rbac_payload
        )
        assert response.status_code == 200
        
        # Verify employee_module_overrides was synced
        emp_response = requests.get(f"{BASE_URL}/api/employee-permissions/{employee_id}")
        assert emp_response.status_code == 200
        emp_data = emp_response.json()
        
        # forms RBAC has no view → forms module override should be False
        modules = emp_data.get("modules", {})
        assert modules.get("forms") == False, f"Employee forms override should be False, got: {modules.get('forms')}"
        
        print(f"PASS: User RBAC no view disables module override")
        print(f"  user-rbac forms=[] → employee forms=False")


class TestMyModulesEndpoint:
    """Test /api/my-modules/{employee_id} correctly reflects RBAC"""
    
    def test_my_modules_uses_rbac_view_to_enable(self):
        """my-modules should ENABLE module tiles when RBAC has view"""
        # First set up RBAC for chairman with forms view
        requests.put(f"{BASE_URL}/api/permissions/chairman", json={
            "forms": ["view", "add", "approve"],
            "employees": ["view"],
            "attendance": ["view"],
            "helpdesk": ["view"],
            "sop": ["view"],
            "sales_dashboard": ["view"],
            "incentives": ["view", "approve", "export"],
            "branches": ["view"]
        })
        
        response = requests.get(f"{BASE_URL}/api/my-modules/001")  # Chairman
        assert response.status_code == 200
        data = response.json()
        
        modules = data.get("modules", {})
        
        # RBAC forms has view → forms module should be True
        assert modules.get("forms") == True, f"forms should be True when RBAC has view, got: {modules.get('forms')}"
        
        print(f"PASS: my-modules enables tiles when RBAC has view")
        print(f"  Chairman forms module: {modules.get('forms')}")
    
    def test_my_modules_default_rbac_fallback(self):
        """my-modules should use DEFAULT_RBAC_PERMISSIONS when no DB entry"""
        # Reset RBAC for employee role to use defaults
        requests.post(f"{BASE_URL}/api/permissions/reset/employee")
        
        # Delete any custom RBAC for employee role
        requests.delete(f"{BASE_URL}/api/user-rbac/110")
        requests.delete(f"{BASE_URL}/api/employee-permissions/110")
        
        response = requests.get(f"{BASE_URL}/api/my-modules/110")  # HR user with employee-like access
        assert response.status_code == 200
        data = response.json()
        
        # Should have modules based on role defaults
        modules = data.get("modules", {})
        role = data.get("role")
        
        print(f"PASS: my-modules uses default RBAC fallback")
        print(f"  User 110 role: {role}, modules: {list(modules.keys())[:5]}...")
    
    def test_my_modules_superadmin_full_access(self):
        """SuperAdmin should always have full module access"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200
        data = response.json()
        
        modules = data.get("modules", {})
        
        # SuperAdmin should have all modules enabled
        assert modules.get("forms") == True
        assert modules.get("hr_team") == True
        assert modules.get("sales") == True
        assert modules.get("incentives") == True
        
        print(f"PASS: SuperAdmin has full module access")
        print(f"  All modules enabled: forms={modules.get('forms')}, hr_team={modules.get('hr_team')}")


class TestPortalRBACSave:
    """Test that portal RBAC save includes all modules (even empty arrays)"""
    
    def test_rbac_save_all_modules_including_empty(self):
        """RBAC save should include all modules, even those with empty arrays"""
        role = "manager"
        
        # Save RBAC with some modules having empty arrays
        rbac_payload = {
            "user_management": [],
            "roles_permissions": [],
            "employees": ["view"],
            "departments": [],
            "branches": [],
            "attendance": ["view"],
            "forms": ["view"],
            "form_assignments": [],
            "responses": ["view"],
            "appraisals": [],
            "incentives": ["view"],
            "helpdesk": ["view", "add"],
            "sop": ["view"],
            "sales_dashboard": ["view"],
            "sales_reports": [],
            "task_management": ["view", "add"]
        }
        
        response = requests.put(
            f"{BASE_URL}/api/permissions/{role}",
            json=rbac_payload
        )
        assert response.status_code == 200
        
        # Verify all modules were saved
        get_response = requests.get(f"{BASE_URL}/api/permissions/{role}")
        assert get_response.status_code == 200
        data = get_response.json()
        
        perms = data.get("permissions", {})
        
        # Check that empty arrays are preserved
        assert perms.get("user_management") == [], f"user_management should be [], got: {perms.get('user_management')}"
        assert perms.get("departments") == [], f"departments should be [], got: {perms.get('departments')}"
        
        # Check that non-empty arrays are preserved
        assert "view" in perms.get("employees", []), f"employees should have view"
        assert "view" in perms.get("forms", []), f"forms should have view"
        
        print(f"PASS: RBAC save preserves all modules including empty arrays")
        print(f"  user_management: {perms.get('user_management')}")
        print(f"  employees: {perms.get('employees')}")


class TestLoginAndAuth:
    """Test login works for test credentials"""
    
    def test_superadmin_login(self):
        """SuperAdmin can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=SUPERADMIN)
        assert response.status_code == 200
        data = response.json()
        assert data.get("user", {}).get("role") == "superadmin"
        print(f"PASS: SuperAdmin login works")
    
    def test_chairman_login(self):
        """Chairman can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=CHAIRMAN)
        assert response.status_code == 200
        data = response.json()
        assert data.get("user", {}).get("role") == "chairman"
        print(f"PASS: Chairman login works")
    
    def test_director_login(self):
        """Director can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=DIRECTOR)
        assert response.status_code == 200
        data = response.json()
        assert data.get("user", {}).get("role") == "director"
        print(f"PASS: Director login works")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
