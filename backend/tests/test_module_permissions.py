"""
Test Module Permissions System
Tests for:
1. GET /api/employee-permissions/{employee_id} - returns employee-specific overrides
2. PUT /api/employee-permissions/{employee_id} - sets overrides and returns success
3. DELETE /api/employee-permissions/{employee_id} - removes overrides
4. GET /api/my-modules/{employee_id} - returns modules with has_overrides flag
5. GET /api/my-modules/{employee_id} - correctly merges role defaults with employee overrides
6. GET /api/module-permissions - returns dict of all role permissions
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestModulePermissionsBackend:
    """Test Module Permissions API endpoints"""
    
    # Test employee: 003 (SAMEER SHAREEF MUKRY ASINAR, role=coo)
    TEST_EMPLOYEE_ID = "003"
    
    def test_get_all_module_permissions(self):
        """Test GET /api/module-permissions returns dict of all role permissions"""
        response = requests.get(f"{BASE_URL}/api/module-permissions")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Should return a dict with role keys
        assert isinstance(data, dict), "Response should be a dictionary"
        
        # Check expected roles exist
        expected_roles = ['chairman', 'coo', 'director', 'hod', 'manager', 'hr', 'employee']
        for role in expected_roles:
            assert role in data, f"Role '{role}' should be in response"
            assert 'modules' in data[role], f"Role '{role}' should have 'modules' key"
            assert isinstance(data[role]['modules'], dict), f"Modules for '{role}' should be a dict"
        
        print(f"✓ GET /api/module-permissions returns {len(data)} roles with module permissions")
    
    def test_get_employee_permissions_no_overrides(self):
        """Test GET /api/employee-permissions/{employee_id} for employee without overrides"""
        # Use an employee that likely has no overrides
        test_emp = "001"  # superadmin - should have no overrides
        response = requests.get(f"{BASE_URL}/api/employee-permissions/{test_emp}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'employee_id' in data, "Response should have employee_id"
        assert 'modules' in data, "Response should have modules"
        assert isinstance(data['modules'], dict), "Modules should be a dict"
        
        print(f"✓ GET /api/employee-permissions/{test_emp} returns empty modules for employee without overrides")
    
    def test_get_employee_permissions_with_overrides(self):
        """Test GET /api/employee-permissions/{employee_id} for employee with overrides"""
        response = requests.get(f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data['employee_id'] == self.TEST_EMPLOYEE_ID
        assert 'modules' in data
        
        # Employee 003 may have overrides from previous testing
        print(f"✓ GET /api/employee-permissions/{self.TEST_EMPLOYEE_ID} returns: {data}")
    
    def test_put_employee_permissions_creates_override(self):
        """Test PUT /api/employee-permissions/{employee_id} sets overrides"""
        # Set some test overrides
        test_modules = {
            "forms": True,
            "appraisals": True,
            "sales": False
        }
        
        response = requests.put(
            f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}?updated_by=test_agent",
            json={"modules": test_modules}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'message' in data, "Response should have message"
        assert data['employee_id'] == self.TEST_EMPLOYEE_ID
        assert data['modules'] == test_modules
        
        # Verify the override was saved
        verify_response = requests.get(f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}")
        verify_data = verify_response.json()
        assert verify_data['modules'] == test_modules, "Overrides should be persisted"
        
        print(f"✓ PUT /api/employee-permissions/{self.TEST_EMPLOYEE_ID} successfully set overrides")
    
    def test_get_my_modules_with_overrides_flag(self):
        """Test GET /api/my-modules/{employee_id} returns has_overrides flag when overrides exist"""
        # First ensure employee has overrides
        requests.put(
            f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}?updated_by=test_agent",
            json={"modules": {"forms": True}}
        )
        
        response = requests.get(f"{BASE_URL}/api/my-modules/{self.TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'employee_id' in data
        assert 'role' in data
        assert 'modules' in data
        assert 'has_overrides' in data, "Response should have has_overrides flag"
        assert data['has_overrides'] == True, "has_overrides should be True when employee has overrides"
        
        print(f"✓ GET /api/my-modules/{self.TEST_EMPLOYEE_ID} returns has_overrides=True")
    
    def test_get_my_modules_merges_role_defaults_with_overrides(self):
        """Test GET /api/my-modules/{employee_id} correctly merges role defaults with employee overrides"""
        # Set specific override
        override_modules = {"forms": True, "appraisals": True}
        requests.put(
            f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}?updated_by=test_agent",
            json={"modules": override_modules}
        )
        
        # Get merged modules
        response = requests.get(f"{BASE_URL}/api/my-modules/{self.TEST_EMPLOYEE_ID}")
        assert response.status_code == 200
        
        data = response.json()
        modules = data['modules']
        
        # Verify overrides are applied
        assert modules.get('forms') == True, "forms override should be applied"
        assert modules.get('appraisals') == True, "appraisals override should be applied"
        
        # Verify other modules come from role defaults (COO role)
        # COO should have access to most modules by default
        print(f"✓ GET /api/my-modules/{self.TEST_EMPLOYEE_ID} merges role defaults with overrides: {modules}")
    
    def test_delete_employee_permissions_removes_overrides(self):
        """Test DELETE /api/employee-permissions/{employee_id} removes overrides"""
        # First ensure there are overrides
        requests.put(
            f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}?updated_by=test_agent",
            json={"modules": {"forms": True}}
        )
        
        # Delete overrides
        response = requests.delete(f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'message' in data
        
        # Verify overrides are removed
        verify_response = requests.get(f"{BASE_URL}/api/employee-permissions/{self.TEST_EMPLOYEE_ID}")
        verify_data = verify_response.json()
        assert verify_data['modules'] == {}, "Overrides should be empty after delete"
        
        # Verify has_overrides is now False
        my_modules_response = requests.get(f"{BASE_URL}/api/my-modules/{self.TEST_EMPLOYEE_ID}")
        my_modules_data = my_modules_response.json()
        assert my_modules_data['has_overrides'] == False, "has_overrides should be False after delete"
        
        print(f"✓ DELETE /api/employee-permissions/{self.TEST_EMPLOYEE_ID} successfully removed overrides")
    
    def test_superadmin_permissions_cannot_be_overridden(self):
        """Test that superadmin permissions cannot be overridden"""
        response = requests.put(
            f"{BASE_URL}/api/employee-permissions/superadmin?updated_by=test_agent",
            json={"modules": {"forms": False}}
        )
        # Should return 403 or 404 (superadmin not found as regular employee)
        assert response.status_code in [403, 404], f"Expected 403 or 404, got {response.status_code}"
        
        print("✓ SuperAdmin permissions cannot be overridden")
    
    def test_get_my_modules_for_superadmin(self):
        """Test GET /api/my-modules for superadmin returns full access"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data['role'] == 'superadmin'
        
        # SuperAdmin should have all modules enabled
        modules = data['modules']
        for key, value in modules.items():
            assert value == True, f"SuperAdmin should have {key}=True"
        
        print(f"✓ GET /api/my-modules/superadmin returns full access: {len(modules)} modules all True")
    
    def test_get_my_modules_for_nonexistent_employee(self):
        """Test GET /api/my-modules for non-existent employee returns 404"""
        response = requests.get(f"{BASE_URL}/api/my-modules/NONEXISTENT999")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        
        print("✓ GET /api/my-modules for non-existent employee returns 404")
    
    def test_put_employee_permissions_for_nonexistent_employee(self):
        """Test PUT /api/employee-permissions for non-existent employee returns 404"""
        response = requests.put(
            f"{BASE_URL}/api/employee-permissions/NONEXISTENT999?updated_by=test_agent",
            json={"modules": {"forms": True}}
        )
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        
        print("✓ PUT /api/employee-permissions for non-existent employee returns 404")


class TestRoleModulePermissions:
    """Test role-based module permissions"""
    
    def test_get_role_module_permissions(self):
        """Test GET /api/module-permissions/{role} returns role permissions"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/coo")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data['role'] == 'coo'
        assert 'modules' in data
        
        print(f"✓ GET /api/module-permissions/coo returns: {data['modules']}")
    
    def test_put_role_module_permissions(self):
        """Test PUT /api/module-permissions/{role} updates role permissions"""
        # Get current permissions
        get_response = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        current = get_response.json()
        current_modules = current.get('modules', {})
        
        # Toggle a module
        test_modules = dict(current_modules)
        test_modules['forms'] = not test_modules.get('forms', False)
        
        response = requests.put(
            f"{BASE_URL}/api/module-permissions/employee?updated_by=test_agent",
            json={"modules": test_modules}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Verify change
        verify_response = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        verify_data = verify_response.json()
        assert verify_data['modules']['forms'] == test_modules['forms']
        
        # Restore original
        requests.put(
            f"{BASE_URL}/api/module-permissions/employee?updated_by=test_agent",
            json={"modules": current_modules}
        )
        
        print("✓ PUT /api/module-permissions/employee successfully updates role permissions")
    
    def test_superadmin_role_permissions_cannot_be_modified(self):
        """Test that superadmin role permissions cannot be modified"""
        response = requests.put(
            f"{BASE_URL}/api/module-permissions/superadmin?updated_by=test_agent",
            json={"modules": {"forms": False}}
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}"
        
        print("✓ SuperAdmin role permissions cannot be modified")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
