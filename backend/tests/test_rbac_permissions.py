"""
RBAC Roles & Permissions API Tests
Tests for the new RBAC system that allows HR/Admin to configure user rights
(view, add, update, delete) for different modules at role level.
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# System roles that cannot be deleted
SYSTEM_ROLES = ['superadmin', 'hr', 'coo', 'director', 'manager', 'employee', 'chairman', 'hod']


class TestRolesAPI:
    """Tests for GET/POST/DELETE /api/roles endpoints"""
    
    def test_get_all_roles_returns_8_system_roles(self):
        """GET /api/roles should return all 8 system roles"""
        response = requests.get(f"{BASE_URL}/api/roles")
        assert response.status_code == 200
        
        roles = response.json()
        assert isinstance(roles, list)
        assert len(roles) >= 8, f"Expected at least 8 roles, got {len(roles)}"
        
        # Verify all system roles are present
        role_ids = [r['role_id'] for r in roles]
        for system_role in SYSTEM_ROLES:
            assert system_role in role_ids, f"System role '{system_role}' not found"
        
        # Verify role structure
        for role in roles:
            assert 'role_id' in role
            assert 'name' in role
            assert 'is_system' in role
            assert 'is_active' in role
        
        print(f"✓ GET /api/roles returned {len(roles)} roles including all 8 system roles")
    
    def test_create_custom_role(self):
        """POST /api/roles should create a custom role"""
        unique_id = str(uuid.uuid4())[:8]
        role_data = {
            "role_id": f"test_role_{unique_id}",
            "name": f"Test Role {unique_id}",
            "description": "Test custom role for RBAC testing"
        }
        
        response = requests.post(f"{BASE_URL}/api/roles", json=role_data)
        assert response.status_code == 200
        
        created_role = response.json()
        assert created_role['role_id'] == role_data['role_id']
        assert created_role['name'] == role_data['name']
        assert created_role['is_system'] == False
        assert created_role['is_active'] == True
        
        # Cleanup - delete the test role
        delete_response = requests.delete(f"{BASE_URL}/api/roles/{role_data['role_id']}")
        assert delete_response.status_code == 200
        
        print(f"✓ POST /api/roles created custom role '{role_data['role_id']}' successfully")
    
    def test_create_duplicate_role_fails(self):
        """POST /api/roles should fail for duplicate role_id"""
        # Try to create a role with existing system role ID
        role_data = {
            "role_id": "hr",
            "name": "Duplicate HR",
            "description": "Should fail"
        }
        
        response = requests.post(f"{BASE_URL}/api/roles", json=role_data)
        assert response.status_code == 400
        assert "already exists" in response.json().get('detail', '').lower()
        
        print("✓ POST /api/roles correctly rejects duplicate role_id")
    
    def test_delete_custom_role(self):
        """DELETE /api/roles/{role_id} should delete custom roles"""
        # First create a role
        unique_id = str(uuid.uuid4())[:8]
        role_data = {
            "role_id": f"delete_test_{unique_id}",
            "name": f"Delete Test {unique_id}",
            "description": "Role to be deleted"
        }
        
        create_response = requests.post(f"{BASE_URL}/api/roles", json=role_data)
        assert create_response.status_code == 200
        
        # Now delete it
        delete_response = requests.delete(f"{BASE_URL}/api/roles/{role_data['role_id']}")
        assert delete_response.status_code == 200
        assert delete_response.json()['message'] == "Role deleted successfully"
        
        # Verify it's gone
        roles_response = requests.get(f"{BASE_URL}/api/roles")
        role_ids = [r['role_id'] for r in roles_response.json()]
        assert role_data['role_id'] not in role_ids
        
        print(f"✓ DELETE /api/roles/{role_data['role_id']} deleted custom role successfully")
    
    def test_delete_system_role_fails(self):
        """DELETE /api/roles/{role_id} should fail for system roles"""
        for system_role in SYSTEM_ROLES:
            response = requests.delete(f"{BASE_URL}/api/roles/{system_role}")
            assert response.status_code == 403, f"Expected 403 for deleting {system_role}"
            assert "cannot be deleted" in response.json().get('detail', '').lower()
        
        print("✓ DELETE /api/roles correctly rejects deletion of all 8 system roles")


class TestPermissionsAPI:
    """Tests for GET/POST /api/permissions endpoints"""
    
    def test_get_all_permissions(self):
        """GET /api/permissions should return permissions for all roles"""
        response = requests.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200
        
        permissions = response.json()
        assert isinstance(permissions, dict)
        
        # Verify all system roles have permissions
        for system_role in SYSTEM_ROLES:
            assert system_role in permissions, f"Permissions missing for role '{system_role}'"
        
        # Verify superadmin has full access
        superadmin_perms = permissions.get('superadmin', {})
        assert 'user_management' in superadmin_perms
        assert 'view' in superadmin_perms.get('user_management', [])
        assert 'add' in superadmin_perms.get('user_management', [])
        assert 'update' in superadmin_perms.get('user_management', [])
        assert 'delete' in superadmin_perms.get('user_management', [])
        
        print(f"✓ GET /api/permissions returned permissions for {len(permissions)} roles")
    
    def test_get_specific_role_permissions(self):
        """GET /api/permissions/{role} should return permissions for specific role"""
        response = requests.get(f"{BASE_URL}/api/permissions/hr")
        assert response.status_code == 200
        
        data = response.json()
        assert data['role'] == 'hr'
        assert 'permissions' in data
        
        # HR should have employee management permissions
        hr_perms = data['permissions']
        assert 'employees' in hr_perms
        
        print("✓ GET /api/permissions/hr returned HR role permissions")
    
    def test_get_invalid_role_permissions_fails(self):
        """GET /api/permissions/{role} should fail for non-existent role"""
        response = requests.get(f"{BASE_URL}/api/permissions/nonexistent_role_xyz")
        assert response.status_code == 404
        
        print("✓ GET /api/permissions correctly returns 404 for non-existent role")
    
    def test_save_all_permissions(self):
        """POST /api/permissions should save permissions for multiple roles"""
        # Get current permissions first
        current_response = requests.get(f"{BASE_URL}/api/permissions")
        current_perms = current_response.json()
        
        # Modify HR permissions slightly
        test_perms = current_perms.copy()
        
        # Save permissions
        response = requests.post(f"{BASE_URL}/api/permissions", json={"permissions": test_perms})
        assert response.status_code == 200
        
        result = response.json()
        assert 'saved_count' in result
        assert result['saved_count'] >= 8
        
        print(f"✓ POST /api/permissions saved permissions for {result['saved_count']} roles")


class TestPermissionCheck:
    """Tests for GET /api/check-permission/{employee_id}/{module}/{action}"""
    
    def test_check_permission_for_hr_user(self):
        """Check permission should work for HR001 user"""
        response = requests.get(f"{BASE_URL}/api/check-permission/HR001/employees/view")
        assert response.status_code == 200
        
        data = response.json()
        assert 'has_permission' in data
        assert data['role'] == 'hr'
        assert data['module'] == 'employees'
        assert data['action'] == 'view'
        assert 'allowed_actions' in data
        
        print(f"✓ Permission check for HR001: has_permission={data['has_permission']}")
    
    def test_check_permission_for_nonexistent_user(self):
        """Check permission should fail for non-existent user"""
        response = requests.get(f"{BASE_URL}/api/check-permission/NONEXISTENT999/employees/view")
        assert response.status_code == 404
        
        print("✓ Permission check correctly returns 404 for non-existent user")
    
    def test_superadmin_has_all_permissions(self):
        """Superadmin should have all permissions"""
        # First verify superadmin user exists
        login_response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "test123"
        })
        
        if login_response.status_code == 200:
            response = requests.get(f"{BASE_URL}/api/check-permission/superadmin/user_management/delete")
            assert response.status_code == 200
            
            data = response.json()
            assert data['has_permission'] == True
            assert data['role'] == 'superadmin'
            
            print("✓ Superadmin has full permissions as expected")
        else:
            pytest.skip("Superadmin user not found - skipping superadmin permission test")


class TestRBACIntegration:
    """Integration tests for RBAC system"""
    
    def test_create_role_and_set_permissions(self):
        """Create a custom role and set its permissions"""
        unique_id = str(uuid.uuid4())[:8]
        role_id = f"integration_test_{unique_id}"
        
        # 1. Create custom role
        role_data = {
            "role_id": role_id,
            "name": f"Integration Test Role {unique_id}",
            "description": "Role for integration testing"
        }
        
        create_response = requests.post(f"{BASE_URL}/api/roles", json=role_data)
        assert create_response.status_code == 200
        
        # 2. Set permissions for the role
        permissions_data = {
            "permissions": {
                role_id: {
                    "employees": ["view"],
                    "helpdesk": ["view", "add"]
                }
            }
        }
        
        perm_response = requests.post(f"{BASE_URL}/api/permissions", json=permissions_data)
        assert perm_response.status_code == 200
        
        # 3. Verify permissions were saved
        verify_response = requests.get(f"{BASE_URL}/api/permissions/{role_id}")
        assert verify_response.status_code == 200
        
        saved_perms = verify_response.json()['permissions']
        assert 'employees' in saved_perms
        assert 'view' in saved_perms['employees']
        
        # 4. Cleanup
        delete_response = requests.delete(f"{BASE_URL}/api/roles/{role_id}")
        assert delete_response.status_code == 200
        
        print(f"✓ Integration test: Created role, set permissions, verified, and cleaned up")
    
    def test_roles_list_includes_custom_roles(self):
        """Verify custom roles appear in roles list"""
        unique_id = str(uuid.uuid4())[:8]
        role_id = f"list_test_{unique_id}"
        
        # Create custom role
        role_data = {
            "role_id": role_id,
            "name": f"List Test Role {unique_id}",
            "description": "Test role"
        }
        
        requests.post(f"{BASE_URL}/api/roles", json=role_data)
        
        # Get all roles
        roles_response = requests.get(f"{BASE_URL}/api/roles")
        roles = roles_response.json()
        
        # Find our custom role
        custom_role = next((r for r in roles if r['role_id'] == role_id), None)
        assert custom_role is not None
        assert custom_role['is_system'] == False
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/roles/{role_id}")
        
        print("✓ Custom roles correctly appear in roles list")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
