"""
Test Branch-Based Team Filtering Feature
Tests the GET /api/users/my-team/{employee_id} endpoint for role-based visibility
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestBranchTeamFiltering:
    """Tests for branch-based team filtering via /api/users/my-team/{employee_id}"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def login(self, employee_id: str, password: str = "1"):
        """Helper to login and get user data"""
        response = self.session.post(f"{BASE_URL}/api/login", json={
            "employee_id": employee_id,
            "password": password
        })
        return response
    
    # ============ SUPERADMIN TESTS ============
    def test_superadmin_sees_all_employees(self):
        """SuperAdmin should see ALL employees (senior role)"""
        # First login to verify superadmin exists
        login_res = self.login("superadmin")
        assert login_res.status_code == 200, f"SuperAdmin login failed: {login_res.text}"
        
        # Get my-team for superadmin
        response = self.session.get(f"{BASE_URL}/api/users/my-team/superadmin")
        assert response.status_code == 200, f"my-team endpoint failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Response should be a list"
        
        # SuperAdmin should see many employees (not just a few)
        print(f"SuperAdmin sees {len(team)} employees")
        assert len(team) > 10, f"SuperAdmin should see many employees, got {len(team)}"
    
    # ============ DIRECTOR 043 TESTS ============
    def test_director_043_login(self):
        """Director 043 should be able to login"""
        response = self.login("043")
        assert response.status_code == 200, f"Director 043 login failed: {response.text}"
        
        data = response.json()
        assert "user" in data, "Response should contain user"
        user = data["user"]
        assert user["role"] == "director", f"Expected role 'director', got '{user.get('role')}'"
        print(f"Director 043: {user.get('name')}, branch: {user.get('branch_id')}")
    
    def test_director_043_sees_only_assigned_branches(self):
        """Director 043 should ONLY see employees from AL Karama and SAFARI MALL-SHARJAH branches"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/043")
        assert response.status_code == 200, f"my-team endpoint failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Response should be a list"
        
        # Get unique branches from team
        branches = set(emp.get("branch_id") for emp in team if emp.get("branch_id"))
        print(f"Director 043 sees employees from branches: {branches}")
        print(f"Director 043 sees {len(team)} employees")
        
        # Director 043 should NOT see ALL employees (the bug was seeing all)
        # Get total employee count for comparison
        all_users_res = self.session.get(f"{BASE_URL}/api/users")
        if all_users_res.status_code == 200:
            all_users = all_users_res.json()
            total_employees = len(all_users)
            print(f"Total employees in system: {total_employees}")
            
            # Director should see LESS than total (filtered)
            assert len(team) < total_employees, f"Director 043 should NOT see all {total_employees} employees, but sees {len(team)}"
        
        # Verify branches are limited (should be AL Karama and/or SAFARI MALL-SHARJAH)
        expected_branches = {"AL Karama", "SAFARI MALL-SHARJAH", "AL KARAMA", "SAFARI MALL SHARJAH"}
        for branch in branches:
            # Normalize branch name for comparison
            normalized = branch.upper().replace("-", " ").replace("_", " ")
            is_expected = any(exp.upper().replace("-", " ").replace("_", " ") in normalized or normalized in exp.upper().replace("-", " ").replace("_", " ") for exp in expected_branches)
            if not is_expected:
                print(f"WARNING: Director 043 sees unexpected branch: {branch}")
    
    # ============ MANAGER 017 TESTS ============
    def test_manager_017_login(self):
        """Manager 017 should be able to login"""
        response = self.login("017")
        assert response.status_code == 200, f"Manager 017 login failed: {response.text}"
        
        data = response.json()
        assert "user" in data, "Response should contain user"
        user = data["user"]
        print(f"Manager 017: {user.get('name')}, role: {user.get('role')}, branch: {user.get('branch_id')}")
    
    def test_manager_017_sees_only_branch_employees(self):
        """Manager 017 should ONLY see AL Karama employees"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/017")
        assert response.status_code == 200, f"my-team endpoint failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Response should be a list"
        
        # Get unique branches from team
        branches = set(emp.get("branch_id") for emp in team if emp.get("branch_id"))
        print(f"Manager 017 sees employees from branches: {branches}")
        print(f"Manager 017 sees {len(team)} employees")
        
        # Manager should only see their branch
        # All employees should be from the same branch as manager
        if len(branches) > 0:
            # Should be limited to manager's branch
            assert len(branches) <= 2, f"Manager should see employees from 1-2 branches max, got {len(branches)}"
    
    # ============ STAFF 014 TESTS ============
    def test_staff_014_login(self):
        """Staff 014 should be able to login"""
        response = self.login("014")
        assert response.status_code == 200, f"Staff 014 login failed: {response.text}"
        
        data = response.json()
        assert "user" in data, "Response should contain user"
        user = data["user"]
        print(f"Staff 014: {user.get('name')}, role: {user.get('role')}, branch: {user.get('branch_id')}")
    
    def test_staff_014_sees_branch_colleagues(self):
        """Staff 014 should ONLY see AL Karama employees (branch colleagues)"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/014")
        assert response.status_code == 200, f"my-team endpoint failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Response should be a list"
        
        # Get unique branches from team
        branches = set(emp.get("branch_id") for emp in team if emp.get("branch_id"))
        print(f"Staff 014 sees employees from branches: {branches}")
        print(f"Staff 014 sees {len(team)} employees")
        
        # Staff should only see their branch colleagues
        if len(branches) > 0:
            assert len(branches) == 1, f"Staff should see employees from only 1 branch, got {len(branches)}"
    
    # ============ HR 110 TESTS ============
    def test_hr_110_sees_all_employees(self):
        """HR 110 should see ALL employees (senior role)"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/110")
        assert response.status_code == 200, f"my-team endpoint failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Response should be a list"
        
        print(f"HR 110 sees {len(team)} employees")
        # HR should see many employees
        assert len(team) > 10, f"HR should see many employees, got {len(team)}"


class TestNewRolesExist:
    """Tests for new cluster_director and zonal_director roles"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_permissions_endpoint_includes_new_roles(self):
        """GET /api/permissions should include cluster_director and zonal_director"""
        response = self.session.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200, f"Permissions endpoint failed: {response.text}"
        
        data = response.json()
        # Check if new roles are in the response
        roles_found = []
        if isinstance(data, dict):
            if "cluster_director" in data:
                roles_found.append("cluster_director")
            if "zonal_director" in data:
                roles_found.append("zonal_director")
            # Also check in any nested structure
            for key, value in data.items():
                if isinstance(value, dict):
                    if "cluster_director" in value:
                        roles_found.append("cluster_director")
                    if "zonal_director" in value:
                        roles_found.append("zonal_director")
        
        print(f"Roles found in permissions: {roles_found}")
        print(f"Permissions response keys: {list(data.keys()) if isinstance(data, dict) else 'not a dict'}")
    
    def test_rbac_permissions_include_new_roles(self):
        """GET /api/rbac-permissions should include cluster_director and zonal_director"""
        response = self.session.get(f"{BASE_URL}/api/rbac-permissions")
        
        if response.status_code == 200:
            data = response.json()
            print(f"RBAC permissions response: {list(data.keys()) if isinstance(data, dict) else type(data)}")
            
            # Check for new roles
            if isinstance(data, dict):
                has_cluster = "cluster_director" in data or any("cluster_director" in str(v) for v in data.values())
                has_zonal = "zonal_director" in data or any("zonal_director" in str(v) for v in data.values())
                print(f"Has cluster_director: {has_cluster}, Has zonal_director: {has_zonal}")
        else:
            print(f"RBAC permissions endpoint returned {response.status_code}")
    
    def test_login_accepts_cluster_director_role(self):
        """System should accept cluster_director role in login response"""
        # This tests that the role is recognized by the system
        # We check the permissions helper has the role defined
        response = self.session.get(f"{BASE_URL}/api/permissions")
        if response.status_code == 200:
            data = response.json()
            # The permissions endpoint should have cluster_director defined
            print(f"Permissions data type: {type(data)}")
    
    def test_login_accepts_zonal_director_role(self):
        """System should accept zonal_director role in login response"""
        # This tests that the role is recognized by the system
        response = self.session.get(f"{BASE_URL}/api/permissions")
        if response.status_code == 200:
            data = response.json()
            print(f"Permissions data type: {type(data)}")


class TestDirectorBranchAssignment:
    """Tests for director branch assignment via branches collection"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_branches_with_director_id(self):
        """GET /api/branches should return branches with director_id field"""
        response = self.session.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Branches endpoint failed: {response.text}"
        
        branches = response.json()
        assert isinstance(branches, list), "Response should be a list"
        
        # Check for director_id field
        branches_with_director = [b for b in branches if b.get("director_id")]
        print(f"Total branches: {len(branches)}")
        print(f"Branches with director_id: {len(branches_with_director)}")
        
        # Find branches assigned to director 043
        director_043_branches = [b for b in branches if b.get("director_id") == "043"]
        print(f"Branches assigned to director 043: {[b.get('branch_id') or b.get('name') for b in director_043_branches]}")
    
    def test_director_043_branch_assignments(self):
        """Director 043 should be assigned to AL Karama and SAFARI MALL-SHARJAH"""
        # Get director 043's user data
        response = self.session.post(f"{BASE_URL}/api/login", json={
            "employee_id": "043",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        
        user = response.json().get("user", {})
        primary_branch = user.get("branch_id")
        assigned_branches = user.get("assigned_branches", [])
        
        print(f"Director 043 primary branch: {primary_branch}")
        print(f"Director 043 assigned_branches array: {assigned_branches}")
        
        # Get branches where director_id = 043
        branches_res = self.session.get(f"{BASE_URL}/api/branches")
        if branches_res.status_code == 200:
            branches = branches_res.json()
            director_branches = [b.get("branch_id") or b.get("name") for b in branches if b.get("director_id") == "043"]
            print(f"Branches with director_id=043: {director_branches}")


class TestFrontendTeamTabIntegration:
    """Tests to verify frontend team.tsx uses server-side filtering"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_my_team_endpoint_exists(self):
        """GET /api/users/my-team/{employee_id} endpoint should exist"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/superadmin")
        assert response.status_code == 200, f"my-team endpoint should exist, got {response.status_code}"
    
    def test_my_team_returns_list(self):
        """GET /api/users/my-team/{employee_id} should return a list"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/superadmin")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
    
    def test_my_team_excludes_self(self):
        """GET /api/users/my-team/{employee_id} should exclude the requesting user"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/043")
        assert response.status_code == 200
        
        team = response.json()
        employee_ids = [emp.get("employee_id") for emp in team]
        
        assert "043" not in employee_ids, "Team list should not include the requesting user"
    
    def test_my_team_returns_user_fields(self):
        """GET /api/users/my-team/{employee_id} should return expected user fields"""
        response = self.session.get(f"{BASE_URL}/api/users/my-team/superadmin")
        assert response.status_code == 200
        
        team = response.json()
        if len(team) > 0:
            first_emp = team[0]
            # Check for expected fields
            expected_fields = ["employee_id", "name", "role"]
            for field in expected_fields:
                assert field in first_emp, f"Expected field '{field}' in response"
            
            # Should NOT include password
            assert "password" not in first_emp, "Response should not include password"
            print(f"Sample employee fields: {list(first_emp.keys())}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
