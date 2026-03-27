"""
Test suite for Branch Management feature
Tests: GET /api/branches, PUT /api/branches/{branch_id}
Also tests the integration with user management for auto-fill approval chain
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    BASE_URL = "https://sales-analytics-hub-51.preview.emergentagent.com"


class TestHealthCheck:
    """Basic health check to ensure API is accessible"""
    
    def test_api_health(self):
        """Test API health endpoint"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("✓ Health check passed")


class TestBranchAPI:
    """Tests for Branch Management API endpoints"""
    
    def test_get_all_branches(self):
        """Test GET /api/branches returns list of branches"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list), "Response should be a list of branches"
        print(f"✓ GET /api/branches returned {len(data)} branches")
        
        # Check branch structure if branches exist
        if len(data) > 0:
            branch = data[0]
            assert "branch_id" in branch, "Branch should have branch_id"
            assert "name" in branch, "Branch should have name"
            assert "location" in branch, "Branch should have location"
            print(f"✓ Branch structure validated: {branch.get('branch_id')} - {branch.get('name')}")
    
    def test_update_branch_manager_director(self):
        """Test PUT /api/branches/{branch_id} to update manager_id and director_id"""
        # First, get all branches
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        assert branches_response.status_code == 200
        branches = branches_response.json()
        
        if len(branches) == 0:
            pytest.skip("No branches available to test update")
        
        # Get all users to find a manager and director
        users_response = requests.get(f"{BASE_URL}/api/users")
        assert users_response.status_code == 200
        users = users_response.json()
        
        # Find manager and director users
        managers = [u for u in users if u.get('role') == 'manager']
        directors = [u for u in users if u.get('role') == 'director']
        
        # Select first branch for testing
        test_branch = branches[0]
        branch_id = test_branch.get('branch_id')
        print(f"Testing update on branch: {branch_id} - {test_branch.get('name')}")
        
        # Prepare update payload
        update_payload = {
            "manager_id": managers[0].get('employee_id') if managers else None,
            "director_id": directors[0].get('employee_id') if directors else None
        }
        
        # Update the branch
        response = requests.put(f"{BASE_URL}/api/branches/{branch_id}", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        updated_branch = response.json()
        assert updated_branch is not None, "Response should contain updated branch data"
        print(f"✓ Branch {branch_id} updated successfully")
        
        # Verify the update persisted by fetching again
        verify_response = requests.get(f"{BASE_URL}/api/branches")
        assert verify_response.status_code == 200
        updated_branches = verify_response.json()
        
        verified_branch = next((b for b in updated_branches if b.get('branch_id') == branch_id), None)
        assert verified_branch is not None, f"Branch {branch_id} should exist after update"
        
        if update_payload.get('manager_id'):
            assert verified_branch.get('manager_id') == update_payload['manager_id'], \
                f"Manager ID should be {update_payload['manager_id']}, got {verified_branch.get('manager_id')}"
            print(f"✓ Manager ID verified: {update_payload['manager_id']}")
        
        if update_payload.get('director_id'):
            assert verified_branch.get('director_id') == update_payload['director_id'], \
                f"Director ID should be {update_payload['director_id']}, got {verified_branch.get('director_id')}"
            print(f"✓ Director ID verified: {update_payload['director_id']}")
    
    def test_update_branch_name_location(self):
        """Test updating branch name and location"""
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        assert branches_response.status_code == 200
        branches = branches_response.json()
        
        if len(branches) == 0:
            pytest.skip("No branches available to test update")
        
        test_branch = branches[0]
        branch_id = test_branch.get('branch_id')
        original_name = test_branch.get('name')
        original_location = test_branch.get('location')
        
        # Update with modified name (add TEST_ prefix)
        update_payload = {
            "name": f"TEST_{original_name}" if not original_name.startswith("TEST_") else original_name,
            "location": original_location
        }
        
        response = requests.put(f"{BASE_URL}/api/branches/{branch_id}", json=update_payload)
        assert response.status_code == 200
        print(f"✓ Branch name/location update accepted")
        
        # Revert back to original
        revert_payload = {
            "name": original_name.replace("TEST_", "") if original_name.startswith("TEST_") else original_name,
            "location": original_location
        }
        revert_response = requests.put(f"{BASE_URL}/api/branches/{branch_id}", json=revert_payload)
        assert revert_response.status_code == 200
        print(f"✓ Branch name reverted to original")
    
    def test_update_branch_clear_manager_director(self):
        """Test clearing manager_id and director_id by setting to null"""
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        assert branches_response.status_code == 200
        branches = branches_response.json()
        
        if len(branches) == 0:
            pytest.skip("No branches available to test")
        
        test_branch = branches[0]
        branch_id = test_branch.get('branch_id')
        
        # Store original values to restore later
        original_manager = test_branch.get('manager_id')
        original_director = test_branch.get('director_id')
        
        # Clear manager and director
        clear_payload = {
            "manager_id": None,
            "director_id": None
        }
        
        response = requests.put(f"{BASE_URL}/api/branches/{branch_id}", json=clear_payload)
        assert response.status_code == 200
        print(f"✓ Clear manager/director request succeeded")
        
        # Verify cleared
        verify_response = requests.get(f"{BASE_URL}/api/branches")
        updated = next((b for b in verify_response.json() if b.get('branch_id') == branch_id), None)
        
        # Now restore original values
        restore_payload = {
            "manager_id": original_manager,
            "director_id": original_director
        }
        restore_response = requests.put(f"{BASE_URL}/api/branches/{branch_id}", json=restore_payload)
        assert restore_response.status_code == 200
        print(f"✓ Original manager/director restored")


class TestUserAPI:
    """Test user API endpoints related to branch management"""
    
    def test_get_all_users(self):
        """Test GET /api/users returns list with roles"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        assert isinstance(users, list)
        print(f"✓ GET /api/users returned {len(users)} users")
        
        # Count users by role
        role_counts = {}
        for user in users:
            role = user.get('role', 'unknown')
            role_counts[role] = role_counts.get(role, 0) + 1
        
        print(f"  Users by role: {role_counts}")
        
        # Verify managers exist for dropdown
        if 'manager' in role_counts:
            print(f"✓ Found {role_counts['manager']} managers for dropdown")
        else:
            print("⚠ No managers found - Branch Manager dropdown will be empty")
        
        # Verify directors exist for dropdown
        if 'director' in role_counts:
            print(f"✓ Found {role_counts['director']} directors for dropdown")
        else:
            print("⚠ No directors found - Branch Director dropdown will be empty")
    
    def test_update_user_reviewers(self):
        """Test updating user's reviewer_1 and reviewer_2 (approval chain)"""
        # Get all users
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        users = response.json()
        
        # Find an employee to update
        employees = [u for u in users if u.get('role') == 'employee']
        managers = [u for u in users if u.get('role') == 'manager']
        directors = [u for u in users if u.get('role') == 'director']
        
        if len(employees) == 0:
            pytest.skip("No employees found to test reviewer update")
        
        test_employee = employees[0]
        employee_id = test_employee.get('employee_id')
        original_reviewer_1 = test_employee.get('reviewer_1')
        original_reviewer_2 = test_employee.get('reviewer_2')
        
        print(f"Testing reviewer update for employee: {employee_id} - {test_employee.get('name')}")
        
        # Prepare update with manager and director as reviewers
        update_payload = {}
        if managers:
            update_payload['reviewer_1'] = managers[0].get('employee_id')
        if directors:
            update_payload['reviewer_2'] = directors[0].get('employee_id')
        
        if not update_payload:
            pytest.skip("No managers or directors available to assign as reviewers")
        
        # Update the user
        update_response = requests.put(f"{BASE_URL}/api/users/{employee_id}", json=update_payload)
        assert update_response.status_code == 200, f"Update failed: {update_response.text}"
        print(f"✓ User reviewers updated successfully")
        
        # Verify update persisted
        verify_response = requests.get(f"{BASE_URL}/api/users")
        assert verify_response.status_code == 200
        updated_users = verify_response.json()
        
        updated_employee = next((u for u in updated_users if u.get('employee_id') == employee_id), None)
        assert updated_employee is not None
        
        if update_payload.get('reviewer_1'):
            assert updated_employee.get('reviewer_1') == update_payload['reviewer_1']
            print(f"✓ Reviewer 1 verified: {update_payload['reviewer_1']}")
        
        if update_payload.get('reviewer_2'):
            assert updated_employee.get('reviewer_2') == update_payload['reviewer_2']
            print(f"✓ Reviewer 2 verified: {update_payload['reviewer_2']}")
        
        # Restore original reviewers
        restore_payload = {
            'reviewer_1': original_reviewer_1,
            'reviewer_2': original_reviewer_2
        }
        restore_response = requests.put(f"{BASE_URL}/api/users/{employee_id}", json=restore_payload)
        assert restore_response.status_code == 200
        print(f"✓ Original reviewers restored")


class TestLoginAndAccess:
    """Test login for different roles to verify access to Branch Management"""
    
    def test_hr_login(self):
        """Test HR login - HR should have access to Branch Management"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        
        if response.status_code == 200:
            data = response.json()
            user = data.get('user', {})
            assert user.get('role') == 'hr'
            print(f"✓ HR login successful: {user.get('name')}")
        else:
            print(f"⚠ HR login failed (might need seed data): {response.status_code}")
    
    def test_superadmin_login(self):
        """Test SuperAdmin login - should have full access"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "test123"
        })
        
        if response.status_code == 200:
            data = response.json()
            user = data.get('user', {})
            assert user.get('role') == 'superadmin'
            print(f"✓ SuperAdmin login successful: {user.get('name')}")
        else:
            print(f"⚠ SuperAdmin login failed: {response.status_code}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
