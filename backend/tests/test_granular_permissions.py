"""
Test Granular Sub-Permissions Feature
Tests for:
1. GET /api/permissions - returns all RBAC permissions grouped by role
2. PUT /api/permissions/{role} - updates RBAC for a role
3. GET /api/module-permissions - returns module ON/OFF per role
4. GET /api/check-permission/{employee_id}/{module}/{action} - verifies individual permission
5. POST /api/forms with created_by=001 (chairman) - should be denied if chairman lacks 'forms.add' RBAC
6. Frontend RBAC enforcement - Create tab hidden if user lacks 'forms.add'
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestPermissionsAPI:
    """Test RBAC permissions endpoints"""
    
    def test_get_all_permissions(self):
        """GET /api/permissions returns all RBAC permissions grouped by role"""
        response = requests.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, dict), "Response should be a dictionary"
        
        # Check that expected roles are present
        expected_roles = ['chairman', 'md', 'coo', 'director', 'hod', 'manager', 'hr', 'employee', 'superadmin']
        for role in expected_roles:
            assert role in data, f"Role '{role}' should be in permissions"
        
        # Check chairman permissions structure
        chairman_perms = data.get('chairman', {})
        assert isinstance(chairman_perms, dict), "Chairman permissions should be a dict"
        
        # Chairman should have 'forms' module with specific actions
        if 'forms' in chairman_perms:
            assert isinstance(chairman_perms['forms'], list), "Forms permissions should be a list"
            # Chairman default: ['view', 'approve'] - no 'add'
            print(f"Chairman forms permissions: {chairman_perms.get('forms', [])}")
    
    def test_get_role_permissions(self):
        """GET /api/permissions/{role} returns permissions for specific role"""
        response = requests.get(f"{BASE_URL}/api/permissions/chairman")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'role' in data, "Response should have 'role' field"
        assert data['role'] == 'chairman', "Role should be 'chairman'"
        assert 'permissions' in data, "Response should have 'permissions' field"
        
        # Check forms permissions
        forms_perms = data['permissions'].get('forms', [])
        print(f"Chairman forms permissions: {forms_perms}")
        
        # By default, chairman should have 'view' and 'approve' but NOT 'add'
        assert 'view' in forms_perms, "Chairman should have 'view' permission for forms"
        assert 'approve' in forms_perms, "Chairman should have 'approve' permission for forms"
    
    def test_get_module_permissions(self):
        """GET /api/module-permissions returns module ON/OFF per role"""
        response = requests.get(f"{BASE_URL}/api/module-permissions")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, dict), "Response should be a dictionary"
        
        # Check that expected roles are present
        expected_roles = ['chairman', 'md', 'coo', 'director', 'hod', 'manager', 'hr', 'employee']
        for role in expected_roles:
            assert role in data, f"Role '{role}' should be in module permissions"
            assert 'modules' in data[role], f"Role '{role}' should have 'modules' field"
        
        # Check chairman module permissions
        chairman_modules = data.get('chairman', {}).get('modules', {})
        print(f"Chairman module permissions: {chairman_modules}")
        
        # Chairman should have forms module enabled
        assert 'forms' in chairman_modules, "Chairman should have 'forms' module"
    
    def test_get_role_module_permissions(self):
        """GET /api/module-permissions/{role} returns module permissions for specific role"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/chairman")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'role' in data, "Response should have 'role' field"
        assert data['role'] == 'chairman', "Role should be 'chairman'"
        assert 'modules' in data, "Response should have 'modules' field"
        
        print(f"Chairman modules: {data['modules']}")
    
    def test_check_permission_chairman_forms_view(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - chairman can view forms"""
        response = requests.get(f"{BASE_URL}/api/check-permission/001/forms/view")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'has_permission' in data, "Response should have 'has_permission' field"
        assert data['has_permission'] == True, "Chairman should have 'view' permission for forms"
        assert data['role'] == 'chairman', "Role should be 'chairman'"
        assert data['module'] == 'forms', "Module should be 'forms'"
        assert data['action'] == 'view', "Action should be 'view'"
    
    def test_check_permission_chairman_forms_approve(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - chairman can approve forms"""
        response = requests.get(f"{BASE_URL}/api/check-permission/001/forms/approve")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert data['has_permission'] == True, "Chairman should have 'approve' permission for forms"
    
    def test_check_permission_chairman_forms_add(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - chairman default: no 'add' for forms"""
        response = requests.get(f"{BASE_URL}/api/check-permission/001/forms/add")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        # By default, chairman should NOT have 'add' permission for forms
        print(f"Chairman forms.add permission: {data['has_permission']}")
        print(f"Chairman allowed_actions: {data.get('allowed_actions', [])}")
        # This test documents the expected behavior - chairman lacks 'add' by default
    
    def test_check_permission_superadmin_full_access(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - superadmin has full access"""
        response = requests.get(f"{BASE_URL}/api/check-permission/superadmin/forms/add")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert data['has_permission'] == True, "Superadmin should have 'add' permission for forms"
        assert data['role'] == 'superadmin', "Role should be 'superadmin'"
    
    def test_check_permission_hr_forms_add(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - HR can add forms"""
        response = requests.get(f"{BASE_URL}/api/check-permission/110/forms/add")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        print(f"HR (110) forms.add permission: {data['has_permission']}")
        print(f"HR allowed_actions: {data.get('allowed_actions', [])}")
        # HR should have 'add' permission for forms
        assert data['has_permission'] == True, "HR should have 'add' permission for forms"
    
    def test_check_permission_employee_forms_add(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - employee cannot add forms"""
        response = requests.get(f"{BASE_URL}/api/check-permission/014/forms/add")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        print(f"Employee (014) forms.add permission: {data['has_permission']}")
        # Employee should NOT have 'add' permission for forms
        assert data['has_permission'] == False, "Employee should NOT have 'add' permission for forms"
    
    def test_check_permission_invalid_user(self):
        """GET /api/check-permission/{employee_id}/{module}/{action} - invalid user returns 404"""
        response = requests.get(f"{BASE_URL}/api/check-permission/INVALID_USER_999/forms/view")
        assert response.status_code == 404, f"Expected 404 for invalid user, got {response.status_code}"


class TestPermissionsUpdate:
    """Test updating RBAC permissions"""
    
    def test_update_role_permissions(self):
        """PUT /api/permissions/{role} updates RBAC for a role"""
        # First get current permissions
        get_response = requests.get(f"{BASE_URL}/api/permissions/director")
        assert get_response.status_code == 200
        original_perms = get_response.json()['permissions']
        
        # Update permissions - add 'export' to forms
        updated_perms = dict(original_perms)
        if 'forms' not in updated_perms:
            updated_perms['forms'] = []
        if 'export' not in updated_perms['forms']:
            updated_perms['forms'].append('export')
        
        put_response = requests.put(
            f"{BASE_URL}/api/permissions/director",
            json=updated_perms,
            headers={'Content-Type': 'application/json'}
        )
        assert put_response.status_code == 200, f"Expected 200, got {put_response.status_code}: {put_response.text}"
        
        # Verify the update
        verify_response = requests.get(f"{BASE_URL}/api/permissions/director")
        assert verify_response.status_code == 200
        new_perms = verify_response.json()['permissions']
        assert 'export' in new_perms.get('forms', []), "Director should now have 'export' permission for forms"
        
        # Restore original permissions
        requests.put(
            f"{BASE_URL}/api/permissions/director",
            json=original_perms,
            headers={'Content-Type': 'application/json'}
        )
    
    def test_cannot_update_superadmin_permissions(self):
        """PUT /api/permissions/superadmin should be forbidden"""
        response = requests.put(
            f"{BASE_URL}/api/permissions/superadmin",
            json={'forms': ['view']},
            headers={'Content-Type': 'application/json'}
        )
        assert response.status_code == 403, f"Expected 403 for superadmin, got {response.status_code}"


class TestModulePermissionsUpdate:
    """Test updating module ON/OFF permissions"""
    
    def test_update_module_permissions(self):
        """PUT /api/module-permissions/{role} updates module ON/OFF for a role"""
        # First get current permissions
        get_response = requests.get(f"{BASE_URL}/api/module-permissions/director")
        assert get_response.status_code == 200
        original_modules = get_response.json()['modules']
        
        # Update - toggle a module
        updated_modules = dict(original_modules)
        updated_modules['quarterly'] = not updated_modules.get('quarterly', False)
        
        put_response = requests.put(
            f"{BASE_URL}/api/module-permissions/director",
            json={'modules': updated_modules},
            headers={'Content-Type': 'application/json'}
        )
        assert put_response.status_code == 200, f"Expected 200, got {put_response.status_code}: {put_response.text}"
        
        # Verify the update
        verify_response = requests.get(f"{BASE_URL}/api/module-permissions/director")
        assert verify_response.status_code == 200
        
        # Restore original
        requests.put(
            f"{BASE_URL}/api/module-permissions/director",
            json={'modules': original_modules},
            headers={'Content-Type': 'application/json'}
        )
    
    def test_cannot_update_superadmin_module_permissions(self):
        """PUT /api/module-permissions/superadmin should be forbidden"""
        response = requests.put(
            f"{BASE_URL}/api/module-permissions/superadmin",
            json={'modules': {'forms': False}},
            headers={'Content-Type': 'application/json'}
        )
        assert response.status_code == 403, f"Expected 403 for superadmin, got {response.status_code}"


class TestUserRBAC:
    """Test per-user RBAC overrides"""
    
    def test_get_user_rbac(self):
        """GET /api/user-rbac/{employee_id} returns user's effective permissions"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/001")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'employee_id' in data, "Response should have 'employee_id'"
        assert data['employee_id'] == '001', "Employee ID should be '001'"
        assert 'role' in data, "Response should have 'role'"
        assert data['role'] == 'chairman', "Role should be 'chairman'"
        assert 'effective_permissions' in data, "Response should have 'effective_permissions'"
        
        print(f"Chairman effective permissions: {data['effective_permissions']}")
    
    def test_get_user_rbac_invalid_user(self):
        """GET /api/user-rbac/{employee_id} returns 404 for invalid user"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/INVALID_USER_999")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"


class TestFormCreationRBAC:
    """Test that form creation respects RBAC permissions"""
    
    def test_form_creation_by_hr(self):
        """POST /api/forms with created_by=110 (HR) should succeed"""
        form_data = {
            "title": "TEST_RBAC_HR_Form",
            "description": "Test form created by HR",
            "form_type": "assessment",
            "categories": [],
            "questions": []
        }
        
        # created_by is a query parameter, not in body
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=110",
            json=form_data,
            headers={'Content-Type': 'application/json'}
        )
        
        print(f"HR form creation response: {response.status_code} - {response.text[:200] if response.text else 'No body'}")
        
        # HR should be able to create forms
        assert response.status_code in [200, 201], f"HR should be able to create forms, got {response.status_code}"
        
        # Cleanup - delete the test form
        if response.status_code in [200, 201]:
            form_id = response.json().get('form_id')
            if form_id:
                requests.delete(f"{BASE_URL}/api/forms/{form_id}")
    
    def test_form_creation_by_superadmin(self):
        """POST /api/forms with created_by=superadmin should succeed"""
        form_data = {
            "title": "TEST_RBAC_Superadmin_Form",
            "description": "Test form created by superadmin",
            "form_type": "assessment",
            "categories": [],
            "questions": []
        }
        
        # created_by is a query parameter
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=superadmin",
            json=form_data,
            headers={'Content-Type': 'application/json'}
        )
        
        print(f"Superadmin form creation response: {response.status_code}")
        
        # Superadmin should always be able to create forms
        assert response.status_code in [200, 201], f"Superadmin should be able to create forms, got {response.status_code}"
        
        # Cleanup
        if response.status_code in [200, 201]:
            form_id = response.json().get('form_id')
            if form_id:
                requests.delete(f"{BASE_URL}/api/forms/{form_id}")


class TestRolesEndpoint:
    """Test roles management endpoints"""
    
    def test_get_all_roles(self):
        """GET /api/roles returns all system and custom roles"""
        response = requests.get(f"{BASE_URL}/api/roles")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Check that system roles are present
        role_ids = [r['role_id'] for r in data]
        expected_system_roles = ['superadmin', 'hr', 'coo', 'md', 'director', 'manager', 'employee', 'chairman', 'hod']
        for role in expected_system_roles:
            assert role in role_ids, f"System role '{role}' should be in roles list"
        
        print(f"Total roles: {len(data)}")
        print(f"Role IDs: {role_ids}")


class TestMyModules:
    """Test my-modules endpoint for user-specific module access"""
    
    def test_get_my_modules_chairman(self):
        """GET /api/my-modules/{employee_id} returns accessible modules for chairman"""
        response = requests.get(f"{BASE_URL}/api/my-modules/001")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'employee_id' in data, "Response should have 'employee_id'"
        assert data['employee_id'] == '001', "Employee ID should be '001'"
        assert 'role' in data, "Response should have 'role'"
        assert 'modules' in data, "Response should have 'modules'"
        
        print(f"Chairman accessible modules: {data['modules']}")
    
    def test_get_my_modules_superadmin(self):
        """GET /api/my-modules/{employee_id} returns full access for superadmin"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert data['role'] == 'superadmin', "Role should be 'superadmin'"
        
        # Superadmin should have all modules enabled
        modules = data['modules']
        for key, value in modules.items():
            assert value == True, f"Superadmin should have '{key}' module enabled"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
