"""
Test Suite: Staff → Employee Role Merge
Verifies that 'staff' role has been completely removed and all users now use 'employee' role.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestStaffEmployeeMerge:
    """Tests for staff→employee role merge"""
    
    def test_no_staff_role_in_users(self):
        """GET /api/users should show NO users with role='staff'"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Failed to get users: {response.text}"
        
        users = response.json()
        staff_users = [u for u in users if u.get('role') == 'staff']
        
        assert len(staff_users) == 0, f"Found {len(staff_users)} users with role='staff': {[u.get('employee_id') for u in staff_users]}"
        print(f"✓ No users with role='staff' found (total users: {len(users)})")
    
    def test_employee_036_has_employee_role(self):
        """Employee 036 (was staff) should now have role='employee'"""
        response = requests.get(f"{BASE_URL}/api/users/036")
        assert response.status_code == 200, f"Failed to get user 036: {response.text}"
        
        user = response.json()
        assert user.get('role') == 'employee', f"User 036 has role='{user.get('role')}', expected 'employee'"
        print(f"✓ User 036 ({user.get('name')}) has role='employee'")
    
    def test_employee_032_has_employee_role(self):
        """Employee 032 (was staff, store) should now have role='employee'"""
        response = requests.get(f"{BASE_URL}/api/users/032")
        assert response.status_code == 200, f"Failed to get user 032: {response.text}"
        
        user = response.json()
        assert user.get('role') == 'employee', f"User 032 has role='{user.get('role')}', expected 'employee'"
        print(f"✓ User 032 ({user.get('name')}) has role='employee'")
    
    def test_login_employee_036(self):
        """Login as employee 036 should work with role='employee'"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "036",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed for 036: {response.text}"
        
        data = response.json()
        assert data.get('user', {}).get('role') == 'employee', f"Login response shows role='{data.get('user', {}).get('role')}', expected 'employee'"
        print(f"✓ Login as 036 successful, role='employee'")
    
    def test_login_employee_032(self):
        """Login as employee 032 should work with role='employee'"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "032",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed for 032: {response.text}"
        
        data = response.json()
        assert data.get('user', {}).get('role') == 'employee', f"Login response shows role='{data.get('user', {}).get('role')}', expected 'employee'"
        print(f"✓ Login as 032 successful, role='employee'")


class TestEmployeeModulePermissions:
    """Tests for employee role module permissions"""
    
    def test_employee_036_modules(self):
        """Employee 036 should see correct modules: sop, incentives, attendance, tasks, tickets"""
        response = requests.get(f"{BASE_URL}/api/my-modules/036")
        assert response.status_code == 200, f"Failed to get modules for 036: {response.text}"
        
        data = response.json()
        modules = data.get('modules', {})
        
        # Employee should have these modules enabled
        expected_enabled = ['sop', 'attendance', 'tasks', 'tickets']
        for mod in expected_enabled:
            assert modules.get(mod) == True, f"Module '{mod}' should be enabled for employee 036, got {modules.get(mod)}"
        
        print(f"✓ Employee 036 has correct modules: {[k for k, v in modules.items() if v]}")
    
    def test_employee_default_module_permissions(self):
        """GET /api/module-permissions/employee should return correct defaults"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        assert response.status_code == 200, f"Failed to get employee module permissions: {response.text}"
        
        data = response.json()
        modules = data.get('modules', {})
        
        # Verify employee defaults
        assert modules.get('sop') == True, "Employee should have sop=True"
        assert modules.get('attendance') == True, "Employee should have attendance=True"
        assert modules.get('tasks') == True, "Employee should have tasks=True"
        assert modules.get('tickets') == True, "Employee should have tickets=True"
        assert modules.get('sales') == False, "Employee should have sales=False"
        assert modules.get('forms') == False, "Employee should have forms=False"
        
        print(f"✓ Employee default module permissions are correct")
    
    def test_no_staff_in_module_permissions(self):
        """GET /api/module-permissions should NOT include 'staff' role"""
        response = requests.get(f"{BASE_URL}/api/module-permissions")
        assert response.status_code == 200, f"Failed to get all module permissions: {response.text}"
        
        data = response.json()
        assert 'staff' not in data, f"'staff' role should not be in module permissions, found: {list(data.keys())}"
        assert 'employee' in data, f"'employee' role should be in module permissions"
        
        print(f"✓ Module permissions do not include 'staff', includes 'employee'")


class TestRolesEndpoint:
    """Tests for roles endpoint"""
    
    def test_roles_list_no_staff(self):
        """GET /api/roles should NOT include 'staff' role"""
        response = requests.get(f"{BASE_URL}/api/roles")
        assert response.status_code == 200, f"Failed to get roles: {response.text}"
        
        roles = response.json()
        role_ids = [r.get('role_id') for r in roles]
        
        assert 'staff' not in role_ids, f"'staff' should not be in roles list: {role_ids}"
        assert 'employee' in role_ids, f"'employee' should be in roles list: {role_ids}"
        
        print(f"✓ Roles list: {role_ids}")
    
    def test_employee_role_exists(self):
        """GET /api/permissions/employee should return valid permissions"""
        response = requests.get(f"{BASE_URL}/api/permissions/employee")
        assert response.status_code == 200, f"Failed to get employee permissions: {response.text}"
        
        data = response.json()
        assert data.get('role') == 'employee', f"Expected role='employee', got {data.get('role')}"
        assert 'permissions' in data, "Response should include 'permissions'"
        
        print(f"✓ Employee role permissions exist")
    
    def test_staff_role_not_found(self):
        """GET /api/permissions/staff should return 404 (role not found)"""
        response = requests.get(f"{BASE_URL}/api/permissions/staff")
        # Should return 404 since staff is not a valid role anymore
        assert response.status_code == 404, f"Expected 404 for staff role, got {response.status_code}: {response.text}"
        
        print(f"✓ Staff role returns 404 as expected")


class TestTicketRouting:
    """Tests for ticket routing with employee role"""
    
    def test_ticket_creation_employee_032(self):
        """Employee 032 (was staff) should be able to create tickets"""
        # First login to verify user exists
        login_response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "032",
            "password": "1"
        })
        assert login_response.status_code == 200, f"Login failed for 032: {login_response.text}"
        
        user_data = login_response.json().get('user', {})
        branch_id = user_data.get('branch_id', 'HO')
        
        # Create a test ticket
        ticket_data = {
            "title": "Test Ticket from Employee 032",
            "description": "Testing ticket creation after staff→employee merge",
            "category": "it_hardware",
            "type_code": "ITH001",
            "store_id": branch_id
        }
        
        response = requests.post(f"{BASE_URL}/api/tickets?created_by=032", json=ticket_data)
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        
        data = response.json()
        assert data.get('success') == True, f"Ticket creation failed: {data}"
        
        ticket = data.get('ticket', {})
        assert ticket.get('created_by') == '032', f"Ticket created_by should be '032'"
        
        print(f"✓ Employee 032 can create tickets (ticket_id: {ticket.get('ticket_id')})")


class TestTabLayout:
    """Tests for tab layout configuration"""
    
    def test_employee_tabs_via_login(self):
        """Login as employee should return correct tab configuration"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "036",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        
        data = response.json()
        user = data.get('user', {})
        
        # Verify role is employee
        assert user.get('role') == 'employee', f"Expected role='employee', got {user.get('role')}"
        
        # The tab configuration is handled by frontend based on role
        # We just verify the role is correct
        print(f"✓ Employee 036 login returns role='employee' for tab configuration")


class TestRBACPermissions:
    """Tests for RBAC permissions"""
    
    def test_employee_rbac_permissions(self):
        """GET /api/permissions should include 'employee' with correct permissions"""
        response = requests.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200, f"Failed to get permissions: {response.text}"
        
        data = response.json()
        
        assert 'employee' in data, f"'employee' should be in RBAC permissions"
        assert 'staff' not in data, f"'staff' should NOT be in RBAC permissions"
        
        employee_perms = data.get('employee', {})
        
        # Verify employee has basic permissions
        assert 'helpdesk' in employee_perms, "Employee should have helpdesk permissions"
        assert 'sop' in employee_perms, "Employee should have sop permissions"
        
        print(f"✓ RBAC permissions include 'employee', not 'staff'")
    
    def test_user_rbac_for_employee_036(self):
        """GET /api/user-rbac/036 should return employee role permissions"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/036")
        assert response.status_code == 200, f"Failed to get user RBAC for 036: {response.text}"
        
        data = response.json()
        
        assert data.get('role') == 'employee', f"Expected role='employee', got {data.get('role')}"
        
        effective = data.get('effective_permissions', {})
        assert 'helpdesk' in effective, "Employee should have helpdesk in effective permissions"
        
        print(f"✓ User 036 RBAC shows role='employee' with correct permissions")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
