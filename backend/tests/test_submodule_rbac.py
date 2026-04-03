"""
Test Sub-Module RBAC Permissions
Tests the new sub-module RBAC keys for helpdesk, SOP, HR, and branches.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com').rstrip('/')


class TestUserRBACEndpoint:
    """Test /api/user-rbac/{employee_id} endpoint returns correct sub-module permissions"""
    
    def test_superadmin_has_all_permissions(self):
        """SuperAdmin should have all sub-module permissions"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["role"] == "superadmin", f"Expected superadmin role, got {data.get('role')}"
        
        effective = data.get("effective_permissions", {})
        
        # Helpdesk sub-modules
        assert "helpdesk_my_tickets" in effective, "Missing helpdesk_my_tickets"
        assert "view" in effective["helpdesk_my_tickets"], "SuperAdmin should have view on helpdesk_my_tickets"
        
        assert "helpdesk_pending" in effective, "Missing helpdesk_pending"
        assert "approve" in effective["helpdesk_pending"], "SuperAdmin should have approve on helpdesk_pending"
        
        assert "helpdesk_it_queue" in effective, "Missing helpdesk_it_queue"
        assert "assign" in effective["helpdesk_it_queue"], "SuperAdmin should have assign on helpdesk_it_queue"
        
        assert "helpdesk_all" in effective, "Missing helpdesk_all"
        assert "view" in effective["helpdesk_all"], "SuperAdmin should have view on helpdesk_all"
        
        # SOP sub-modules
        assert "sop_daily" in effective, "Missing sop_daily"
        assert "view" in effective["sop_daily"], "SuperAdmin should have view on sop_daily"
        
        assert "sop_library" in effective, "Missing sop_library"
        assert "view" in effective["sop_library"], "SuperAdmin should have view on sop_library"
        
        assert "sop_generate" in effective, "Missing sop_generate"
        assert "view" in effective["sop_generate"], "SuperAdmin should have view on sop_generate"
        
        # HR sub-modules
        assert "hr_create_employee" in effective, "Missing hr_create_employee"
        assert "add" in effective["hr_create_employee"], "SuperAdmin should have add on hr_create_employee"
        
        assert "hr_departments" in effective, "Missing hr_departments"
        assert "view" in effective["hr_departments"], "SuperAdmin should have view on hr_departments"
        
        # Branch sub-modules
        assert "branch_assign" in effective, "Missing branch_assign"
        assert "update" in effective["branch_assign"], "SuperAdmin should have update on branch_assign"
        
        print("✓ SuperAdmin has all sub-module permissions")
    
    def test_coo_helpdesk_permissions(self):
        """COO (003) should have helpdesk_pending approve but NOT helpdesk_it_queue"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/003")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["role"] == "coo", f"Expected coo role, got {data.get('role')}"
        
        effective = data.get("effective_permissions", {})
        
        # COO should have helpdesk_pending with approve
        assert "helpdesk_pending" in effective, "Missing helpdesk_pending for COO"
        assert "view" in effective["helpdesk_pending"], "COO should have view on helpdesk_pending"
        assert "approve" in effective["helpdesk_pending"], "COO should have approve on helpdesk_pending"
        
        # COO should have helpdesk_my_tickets
        assert "helpdesk_my_tickets" in effective, "Missing helpdesk_my_tickets for COO"
        assert "view" in effective["helpdesk_my_tickets"], "COO should have view on helpdesk_my_tickets"
        
        # COO should have helpdesk_all
        assert "helpdesk_all" in effective, "Missing helpdesk_all for COO"
        assert "view" in effective["helpdesk_all"], "COO should have view on helpdesk_all"
        
        # COO should NOT have helpdesk_it_queue (or it should be empty)
        it_queue_perms = effective.get("helpdesk_it_queue", [])
        assert "assign" not in it_queue_perms, f"COO should NOT have assign on helpdesk_it_queue, got {it_queue_perms}"
        
        print("✓ COO has correct helpdesk sub-module permissions")
    
    def test_hr_permissions(self):
        """HR (110) should have hr_create_employee and hr_departments permissions"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/110")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["role"] == "hr", f"Expected hr role, got {data.get('role')}"
        
        effective = data.get("effective_permissions", {})
        
        # HR should have hr_create_employee
        assert "hr_create_employee" in effective, "Missing hr_create_employee for HR"
        assert "add" in effective["hr_create_employee"], "HR should have add on hr_create_employee"
        
        # HR should have hr_departments
        assert "hr_departments" in effective, "Missing hr_departments for HR"
        assert "view" in effective["hr_departments"], "HR should have view on hr_departments"
        assert "add" in effective["hr_departments"], "HR should have add on hr_departments"
        
        # HR should have hr_forms
        assert "hr_forms" in effective, "Missing hr_forms for HR"
        assert "view" in effective["hr_forms"], "HR should have view on hr_forms"
        
        print("✓ HR has correct HR sub-module permissions")
    
    def test_director_helpdesk_pending_approve(self):
        """Director (006) should have helpdesk_pending approve permission"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/006")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["role"] == "director", f"Expected director role, got {data.get('role')}"
        
        effective = data.get("effective_permissions", {})
        
        # Director should have helpdesk_pending with approve
        assert "helpdesk_pending" in effective, "Missing helpdesk_pending for Director"
        assert "view" in effective["helpdesk_pending"], "Director should have view on helpdesk_pending"
        assert "approve" in effective["helpdesk_pending"], "Director should have approve on helpdesk_pending"
        
        print("✓ Director has helpdesk_pending approve permission")
    
    def test_employee_limited_permissions(self):
        """Standard employee should have limited sub-module permissions"""
        # First, find a standard employee
        users_response = requests.get(f"{BASE_URL}/api/users")
        assert users_response.status_code == 200
        
        users = users_response.json()
        employee = next((u for u in users if u.get("role") == "employee"), None)
        
        if not employee:
            pytest.skip("No standard employee found in database")
        
        employee_id = employee.get("employee_id")
        response = requests.get(f"{BASE_URL}/api/user-rbac/{employee_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        effective = data.get("effective_permissions", {})
        
        # Employee should have helpdesk_my_tickets
        assert "helpdesk_my_tickets" in effective, "Missing helpdesk_my_tickets for employee"
        assert "view" in effective["helpdesk_my_tickets"], "Employee should have view on helpdesk_my_tickets"
        
        # Employee should NOT have helpdesk_pending approve
        pending_perms = effective.get("helpdesk_pending", [])
        assert "approve" not in pending_perms, f"Employee should NOT have approve on helpdesk_pending, got {pending_perms}"
        
        # Employee should NOT have helpdesk_it_queue
        it_queue_perms = effective.get("helpdesk_it_queue", [])
        assert "assign" not in it_queue_perms, f"Employee should NOT have assign on helpdesk_it_queue"
        
        # Employee should NOT have helpdesk_all
        all_perms = effective.get("helpdesk_all", [])
        assert "view" not in all_perms, f"Employee should NOT have view on helpdesk_all, got {all_perms}"
        
        # Employee should have sop_daily and sop_library
        assert "sop_daily" in effective, "Missing sop_daily for employee"
        assert "view" in effective["sop_daily"], "Employee should have view on sop_daily"
        
        assert "sop_library" in effective, "Missing sop_library for employee"
        assert "view" in effective["sop_library"], "Employee should have view on sop_library"
        
        # Employee should NOT have sop_generate
        sop_gen_perms = effective.get("sop_generate", [])
        assert "view" not in sop_gen_perms, f"Employee should NOT have view on sop_generate, got {sop_gen_perms}"
        
        print(f"✓ Employee {employee_id} has correct limited permissions")


class TestLoginAndAuth:
    """Test login functionality for different user roles"""
    
    def test_superadmin_login(self):
        """SuperAdmin should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"SuperAdmin login failed: {response.text}"
        
        data = response.json()
        assert data.get("user", {}).get("role") == "superadmin"
        print("✓ SuperAdmin login successful")
    
    def test_coo_login(self):
        """COO (003) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "003",
            "password": "1"
        })
        assert response.status_code == 200, f"COO login failed: {response.text}"
        
        data = response.json()
        assert data.get("user", {}).get("role") == "coo"
        print("✓ COO login successful")
    
    def test_hr_login(self):
        """HR (110) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200, f"HR login failed: {response.text}"
        
        data = response.json()
        assert data.get("user", {}).get("role") == "hr"
        print("✓ HR login successful")
    
    def test_director_login(self):
        """Director (006) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "006",
            "password": "1"
        })
        assert response.status_code == 200, f"Director login failed: {response.text}"
        
        data = response.json()
        assert data.get("user", {}).get("role") == "director"
        print("✓ Director login successful")


class TestDefaultRBACPermissions:
    """Test that user-rbac endpoint returns correct sub-module keys from defaults"""
    
    def test_user_rbac_returns_submodules(self):
        """Verify /api/user-rbac/{employee_id} returns sub-module keys from defaults"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        effective = data.get("effective_permissions", {})
        
        # Helpdesk sub-modules
        assert "helpdesk_my_tickets" in effective, "Missing helpdesk_my_tickets in effective permissions"
        assert "helpdesk_pending" in effective, "Missing helpdesk_pending in effective permissions"
        assert "helpdesk_it_queue" in effective, "Missing helpdesk_it_queue in effective permissions"
        assert "helpdesk_all" in effective, "Missing helpdesk_all in effective permissions"
        
        # SOP sub-modules
        assert "sop_daily" in effective, "Missing sop_daily in effective permissions"
        assert "sop_library" in effective, "Missing sop_library in effective permissions"
        assert "sop_generate" in effective, "Missing sop_generate in effective permissions"
        
        # HR sub-modules
        assert "hr_create_employee" in effective, "Missing hr_create_employee in effective permissions"
        assert "hr_departments" in effective, "Missing hr_departments in effective permissions"
        assert "hr_forms" in effective, "Missing hr_forms in effective permissions"
        
        # Branch sub-modules
        assert "branch_assign" in effective, "Missing branch_assign in effective permissions"
        
        print("✓ User-RBAC endpoint returns all sub-module keys")


class TestUserRBACPermissionChecks:
    """Test permissions via /api/user-rbac endpoint (the source of truth for frontend)"""
    
    def test_superadmin_has_all_permissions_via_user_rbac(self):
        """SuperAdmin should have all permissions via user-rbac endpoint"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/superadmin")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        assert "approve" in effective.get("helpdesk_pending", []), "SuperAdmin should have helpdesk_pending approve"
        print("✓ SuperAdmin has all permissions via user-rbac")
    
    def test_coo_has_helpdesk_pending_approve_via_user_rbac(self):
        """COO should have helpdesk_pending approve via user-rbac"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/003")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        assert "approve" in effective.get("helpdesk_pending", []), f"COO should have helpdesk_pending approve, got {effective.get('helpdesk_pending')}"
        print("✓ COO has helpdesk_pending approve via user-rbac")
    
    def test_coo_no_it_queue_assign_via_user_rbac(self):
        """COO should NOT have helpdesk_it_queue assign via user-rbac"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/003")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        it_queue_perms = effective.get("helpdesk_it_queue", [])
        assert "assign" not in it_queue_perms, f"COO should NOT have helpdesk_it_queue assign, got {it_queue_perms}"
        print("✓ COO does NOT have helpdesk_it_queue assign via user-rbac")
    
    def test_hr_has_create_employee_via_user_rbac(self):
        """HR should have hr_create_employee add via user-rbac"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/110")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        assert "add" in effective.get("hr_create_employee", []), f"HR should have hr_create_employee add, got {effective.get('hr_create_employee')}"
        print("✓ HR has hr_create_employee add via user-rbac")
    
    def test_director_has_helpdesk_pending_approve_via_user_rbac(self):
        """Director should have helpdesk_pending approve via user-rbac"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/006")
        assert response.status_code == 200
        data = response.json()
        effective = data.get("effective_permissions", {})
        assert "approve" in effective.get("helpdesk_pending", []), f"Director should have helpdesk_pending approve, got {effective.get('helpdesk_pending')}"
        print("✓ Director has helpdesk_pending approve via user-rbac")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
