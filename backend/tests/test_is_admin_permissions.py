"""
Test is_admin permission system for Nishka HRMS Portal
Tests that only specific employees (007, 110, superadmin) have admin privileges
while other COOs (003, 005, 006, 008) do NOT have admin access.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestIsAdminPermissions:
    """Test is_admin field in user responses"""
    
    def test_superadmin_has_is_admin_true(self):
        """Superadmin should have is_admin=true"""
        response = requests.get(f"{BASE_URL}/api/users/superadmin")
        assert response.status_code == 200
        data = response.json()
        assert data.get('is_admin') == True, f"superadmin should have is_admin=True, got {data.get('is_admin')}"
        assert data.get('role') == 'superadmin'
        print(f"✓ superadmin: is_admin={data.get('is_admin')}, role={data.get('role')}")
    
    def test_007_coo_has_is_admin_true(self):
        """Employee 007 (COO-Operations) should have is_admin=true"""
        response = requests.get(f"{BASE_URL}/api/users/007")
        assert response.status_code == 200
        data = response.json()
        assert data.get('is_admin') == True, f"007 should have is_admin=True, got {data.get('is_admin')}"
        assert data.get('role') == 'coo'
        print(f"✓ 007: is_admin={data.get('is_admin')}, role={data.get('role')}")
    
    def test_110_hr_has_is_admin_true(self):
        """Employee 110 (HR) should have is_admin=true"""
        response = requests.get(f"{BASE_URL}/api/users/110")
        assert response.status_code == 200
        data = response.json()
        assert data.get('is_admin') == True, f"110 should have is_admin=True, got {data.get('is_admin')}"
        assert data.get('role') == 'hr'
        print(f"✓ 110: is_admin={data.get('is_admin')}, role={data.get('role')}")
    
    def test_003_coo_has_is_admin_false(self):
        """Employee 003 (COO but NOT admin) should have is_admin=false"""
        response = requests.get(f"{BASE_URL}/api/users/003")
        assert response.status_code == 200
        data = response.json()
        assert data.get('is_admin') == False, f"003 should have is_admin=False, got {data.get('is_admin')}"
        assert data.get('role') == 'coo'
        print(f"✓ 003: is_admin={data.get('is_admin')}, role={data.get('role')}")
    
    def test_001_chairman_has_is_admin_false(self):
        """Employee 001 (Chairman) should have is_admin=false"""
        response = requests.get(f"{BASE_URL}/api/users/001")
        assert response.status_code == 200
        data = response.json()
        assert data.get('is_admin') == False, f"001 should have is_admin=False, got {data.get('is_admin')}"
        assert data.get('role') == 'chairman'
        print(f"✓ 001: is_admin={data.get('is_admin')}, role={data.get('role')}")
    
    def test_005_coo_has_is_admin_false(self):
        """Employee 005 (COO but NOT admin) should have is_admin=false"""
        response = requests.get(f"{BASE_URL}/api/users/005")
        assert response.status_code == 200
        data = response.json()
        assert data.get('is_admin') == False, f"005 should have is_admin=False, got {data.get('is_admin')}"
        assert data.get('role') == 'coo'
        print(f"✓ 005: is_admin={data.get('is_admin')}, role={data.get('role')}")


class TestLoginReturnsIsAdmin:
    """Test that login response includes is_admin field"""
    
    def test_login_superadmin_returns_is_admin_true(self):
        """Login as superadmin should return is_admin=true in user object"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'user' in data
        assert data['user'].get('is_admin') == True
        print(f"✓ Login superadmin: is_admin={data['user'].get('is_admin')}")
    
    def test_login_007_returns_is_admin_true(self):
        """Login as 007 should return is_admin=true in user object"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "007",
            "password": "1"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'user' in data
        assert data['user'].get('is_admin') == True
        print(f"✓ Login 007: is_admin={data['user'].get('is_admin')}")
    
    def test_login_003_returns_is_admin_false(self):
        """Login as 003 should return is_admin=false in user object"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "003",
            "password": "1"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'user' in data
        assert data['user'].get('is_admin') == False
        print(f"✓ Login 003: is_admin={data['user'].get('is_admin')}")


class TestGetUsersReturnsIsAdmin:
    """Test that GET /api/users returns is_admin field for all users"""
    
    def test_get_all_users_includes_is_admin(self):
        """GET /api/users should return is_admin field for all users"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        assert len(users) > 0
        
        # Check that is_admin field exists for all users
        for user in users:
            assert 'is_admin' in user, f"User {user.get('employee_id')} missing is_admin field"
        
        # Count admin users
        admin_users = [u for u in users if u.get('is_admin') == True]
        non_admin_users = [u for u in users if u.get('is_admin') == False]
        
        print(f"✓ Total users: {len(users)}")
        print(f"✓ Admin users (is_admin=true): {len(admin_users)}")
        print(f"✓ Non-admin users (is_admin=false): {len(non_admin_users)}")
        
        # Verify specific admin users
        admin_ids = [u.get('employee_id') for u in admin_users]
        assert 'superadmin' in admin_ids, "superadmin should be in admin list"
        assert '007' in admin_ids, "007 should be in admin list"
        assert '110' in admin_ids, "110 should be in admin list"
        
        # Verify specific non-admin users
        non_admin_ids = [u.get('employee_id') for u in non_admin_users]
        assert '003' in non_admin_ids, "003 should NOT be in admin list"
        assert '001' in non_admin_ids, "001 should NOT be in admin list"
        
        print(f"✓ Admin user IDs: {admin_ids}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
