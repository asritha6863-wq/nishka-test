"""
Test suite for Employee ID, Branch Update, and User Detail fixes
Tests:
1. GET /api/employees/next-id - returns correct next sequential ID
2. PUT /api/users/{id} - accepts branch_id field and updates correctly
3. POST /api/users - duplicate employee_id prevention
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNextEmployeeId:
    """Test the next-id endpoint for auto-generating sequential employee IDs"""
    
    def test_next_id_endpoint_returns_200(self):
        """Test that /api/employees/next-id returns 200"""
        response = requests.get(f"{BASE_URL}/api/employees/next-id")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"PASS: GET /api/employees/next-id returned 200")
    
    def test_next_id_returns_correct_structure(self):
        """Test that response has next_number and next_id fields"""
        response = requests.get(f"{BASE_URL}/api/employees/next-id")
        assert response.status_code == 200
        data = response.json()
        
        assert "next_number" in data, "Response missing 'next_number' field"
        assert "next_id" in data, "Response missing 'next_id' field"
        assert isinstance(data["next_number"], int), "next_number should be an integer"
        assert isinstance(data["next_id"], str), "next_id should be a string"
        print(f"PASS: Response structure correct - next_number: {data['next_number']}, next_id: {data['next_id']}")
    
    def test_next_id_is_sequential(self):
        """Test that next_id is max existing ID + 1"""
        # First get all users to find max ID
        users_response = requests.get(f"{BASE_URL}/api/users")
        assert users_response.status_code == 200
        users = users_response.json()
        
        # Find max numeric employee_id
        max_num = 0
        for user in users:
            try:
                num = int(user.get("employee_id", ""))
                if num > max_num:
                    max_num = num
            except (ValueError, TypeError):
                continue
        
        # Get next-id
        response = requests.get(f"{BASE_URL}/api/employees/next-id")
        assert response.status_code == 200
        data = response.json()
        
        expected_next = max_num + 1
        assert data["next_number"] == expected_next, f"Expected next_number {expected_next}, got {data['next_number']}"
        
        # next_id should be zero-padded to 3 digits
        expected_id = str(expected_next).zfill(3)
        assert data["next_id"] == expected_id, f"Expected next_id '{expected_id}', got '{data['next_id']}'"
        print(f"PASS: Next ID is sequential - max existing: {max_num}, next: {data['next_number']}, next_id: {data['next_id']}")


class TestUserBranchUpdate:
    """Test updating user branch_id via PUT /api/users/{id}"""
    
    def test_update_user_branch_id(self):
        """Test that branch_id can be updated via PUT /api/users/{id}"""
        # First get a test user (use employee 012 as mentioned in test requirements)
        test_employee_id = "012"
        
        # Get current user data
        get_response = requests.get(f"{BASE_URL}/api/users/{test_employee_id}")
        if get_response.status_code == 404:
            pytest.skip(f"Test employee {test_employee_id} not found")
        
        assert get_response.status_code == 200, f"Failed to get user: {get_response.text}"
        original_data = get_response.json()
        original_branch = original_data.get("branch_id")
        print(f"Original branch_id: {original_branch}")
        
        # Get available branches
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        assert branches_response.status_code == 200
        branches = branches_response.json()
        
        if len(branches) < 2:
            pytest.skip("Need at least 2 branches to test branch update")
        
        # Pick a different branch
        new_branch = None
        for branch in branches:
            if branch.get("branch_id") != original_branch:
                new_branch = branch.get("branch_id")
                break
        
        if not new_branch:
            pytest.skip("Could not find a different branch to test with")
        
        # Update user with new branch_id
        update_response = requests.put(
            f"{BASE_URL}/api/users/{test_employee_id}",
            json={"branch_id": new_branch}
        )
        assert update_response.status_code == 200, f"Failed to update user: {update_response.text}"
        print(f"PASS: Updated branch_id to {new_branch}")
        
        # Verify the update persisted
        verify_response = requests.get(f"{BASE_URL}/api/users/{test_employee_id}")
        assert verify_response.status_code == 200
        updated_data = verify_response.json()
        assert updated_data.get("branch_id") == new_branch, f"Branch not updated. Expected {new_branch}, got {updated_data.get('branch_id')}"
        print(f"PASS: Verified branch_id is now {new_branch}")
        
        # Restore original branch
        restore_response = requests.put(
            f"{BASE_URL}/api/users/{test_employee_id}",
            json={"branch_id": original_branch}
        )
        assert restore_response.status_code == 200, f"Failed to restore original branch: {restore_response.text}"
        print(f"PASS: Restored original branch_id to {original_branch}")


class TestDuplicateEmployeeIdPrevention:
    """Test that duplicate employee_id is rejected"""
    
    def test_duplicate_employee_id_rejected(self):
        """Test that POST /api/users with existing employee_id returns 400"""
        # Get an existing employee_id
        users_response = requests.get(f"{BASE_URL}/api/users")
        assert users_response.status_code == 200
        users = users_response.json()
        
        if not users:
            pytest.skip("No users found to test duplicate prevention")
        
        existing_id = users[0].get("employee_id")
        
        # Try to create a user with the same employee_id
        duplicate_user = {
            "employee_id": existing_id,
            "name": "Test Duplicate User",
            "email": "test_duplicate@example.com",
            "password": "test123",
            "role": "employee"
        }
        
        response = requests.post(f"{BASE_URL}/api/users", json=duplicate_user)
        assert response.status_code == 400, f"Expected 400 for duplicate ID, got {response.status_code}: {response.text}"
        
        # Verify error message mentions duplicate
        error_data = response.json()
        assert "already exists" in str(error_data).lower() or "duplicate" in str(error_data).lower(), \
            f"Error message should mention duplicate: {error_data}"
        print(f"PASS: Duplicate employee_id '{existing_id}' correctly rejected with 400")


class TestUserDetailEndpoint:
    """Test user detail endpoints work correctly"""
    
    def test_get_user_by_employee_id(self):
        """Test GET /api/users/{employee_id} returns user data"""
        test_employee_id = "012"
        
        response = requests.get(f"{BASE_URL}/api/users/{test_employee_id}")
        if response.status_code == 404:
            # Try with superadmin
            response = requests.get(f"{BASE_URL}/api/users/superadmin")
        
        assert response.status_code == 200, f"Failed to get user: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "employee_id" in data, "Response missing employee_id"
        assert "name" in data, "Response missing name"
        print(f"PASS: GET /api/users/{data['employee_id']} returned user: {data['name']}")
    
    def test_get_employee_full_profile(self):
        """Test GET /api/employees/{employee_id}/full returns full profile"""
        test_employee_id = "012"
        
        response = requests.get(f"{BASE_URL}/api/employees/{test_employee_id}/full")
        if response.status_code == 404:
            # Try with superadmin
            response = requests.get(f"{BASE_URL}/api/employees/superadmin/full")
        
        assert response.status_code == 200, f"Failed to get full profile: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "employee_id" in data, "Response missing employee_id"
        assert "name" in data, "Response missing name"
        print(f"PASS: GET /api/employees/{data['employee_id']}/full returned full profile")


class TestBranchesEndpoint:
    """Test branches endpoint for edit modal"""
    
    def test_get_all_branches(self):
        """Test GET /api/branches returns list of branches"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Failed to get branches: {response.status_code} - {response.text}"
        
        branches = response.json()
        assert isinstance(branches, list), "Branches should be a list"
        
        # Should have at least some branches
        print(f"PASS: GET /api/branches returned {len(branches)} branches")
        
        if branches:
            # Verify branch structure
            branch = branches[0]
            assert "branch_id" in branch, "Branch missing branch_id"
            assert "name" in branch, "Branch missing name"
            print(f"PASS: Branch structure correct - first branch: {branch.get('name')} ({branch.get('branch_id')})")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
