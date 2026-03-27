"""
Test Role and Department Update Feature
Tests for PUT /api/users/{employee_id} with role and department fields
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com').rstrip('/')

# Test employee to use for updates
TEST_EMPLOYEE_ID = "012"  # SHINOJ PATHICKAL JOY

class TestRoleUpdate:
    """Test role field updates via PUT /api/users/{employee_id}"""
    
    def test_get_user_initial_state(self):
        """Verify test user exists and get initial state"""
        response = requests.get(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Failed to get user: {response.text}"
        
        data = response.json()
        assert data["employee_id"] == TEST_EMPLOYEE_ID
        assert "role" in data
        assert "name" in data
        print(f"Initial state - Name: {data['name']}, Role: {data['role']}, Department: {data.get('department')}")
        
    def test_update_role_to_manager(self):
        """Test updating role from employee to manager"""
        # Update role to manager
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "manager"}
        )
        assert response.status_code == 200, f"Failed to update role: {response.text}"
        
        data = response.json()
        assert data["role"] == "manager", f"Expected role=manager, got {data['role']}"
        print(f"Successfully updated role to: {data['role']}")
        
        # Verify with GET
        verify_response = requests.get(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}")
        assert verify_response.status_code == 200
        verify_data = verify_response.json()
        assert verify_data["role"] == "manager", "Role not persisted correctly"
        
    def test_update_role_to_hod(self):
        """Test updating role to hod"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "hod"}
        )
        assert response.status_code == 200, f"Failed to update role: {response.text}"
        
        data = response.json()
        assert data["role"] == "hod", f"Expected role=hod, got {data['role']}"
        print(f"Successfully updated role to: {data['role']}")
        
    def test_update_role_to_director(self):
        """Test updating role to director"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "director"}
        )
        assert response.status_code == 200, f"Failed to update role: {response.text}"
        
        data = response.json()
        assert data["role"] == "director", f"Expected role=director, got {data['role']}"
        print(f"Successfully updated role to: {data['role']}")
        
    def test_update_role_to_hr(self):
        """Test updating role to hr"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "hr"}
        )
        assert response.status_code == 200, f"Failed to update role: {response.text}"
        
        data = response.json()
        assert data["role"] == "hr", f"Expected role=hr, got {data['role']}"
        print(f"Successfully updated role to: {data['role']}")
        
    def test_update_role_back_to_employee(self):
        """Test updating role back to employee"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "employee"}
        )
        assert response.status_code == 200, f"Failed to update role: {response.text}"
        
        data = response.json()
        assert data["role"] == "employee", f"Expected role=employee, got {data['role']}"
        print(f"Successfully updated role back to: {data['role']}")
        
        # Verify with GET
        verify_response = requests.get(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}")
        assert verify_response.status_code == 200
        verify_data = verify_response.json()
        assert verify_data["role"] == "employee", "Role not persisted correctly"


class TestDepartmentUpdate:
    """Test department field updates via PUT /api/users/{employee_id}"""
    
    def test_update_department_to_marketing(self):
        """Test updating department to Marketing"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"department": "Marketing"}
        )
        assert response.status_code == 200, f"Failed to update department: {response.text}"
        
        data = response.json()
        assert data["department"] == "Marketing", f"Expected department=Marketing, got {data.get('department')}"
        print(f"Successfully updated department to: {data['department']}")
        
        # Verify with GET
        verify_response = requests.get(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}")
        assert verify_response.status_code == 200
        verify_data = verify_response.json()
        assert verify_data["department"] == "Marketing", "Department not persisted correctly"
        
    def test_update_department_to_it(self):
        """Test updating department to IT"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"department": "IT"}
        )
        assert response.status_code == 200, f"Failed to update department: {response.text}"
        
        data = response.json()
        assert data["department"] == "IT", f"Expected department=IT, got {data.get('department')}"
        print(f"Successfully updated department to: {data['department']}")
        
    def test_update_department_back_to_retail_sales(self):
        """Test updating department back to Retail Sales"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"department": "Retail Sales"}
        )
        assert response.status_code == 200, f"Failed to update department: {response.text}"
        
        data = response.json()
        assert data["department"] == "Retail Sales", f"Expected department=Retail Sales, got {data.get('department')}"
        print(f"Successfully updated department back to: {data['department']}")


class TestRoleAndDepartmentCombined:
    """Test updating both role and department together"""
    
    def test_update_role_and_department_together(self):
        """Test updating both role and department in single request"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={
                "role": "manager",
                "department": "Management"
            }
        )
        assert response.status_code == 200, f"Failed to update: {response.text}"
        
        data = response.json()
        assert data["role"] == "manager", f"Expected role=manager, got {data['role']}"
        assert data["department"] == "Management", f"Expected department=Management, got {data.get('department')}"
        print(f"Successfully updated role to {data['role']} and department to {data['department']}")
        
        # Verify with GET
        verify_response = requests.get(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}")
        assert verify_response.status_code == 200
        verify_data = verify_response.json()
        assert verify_data["role"] == "manager"
        assert verify_data["department"] == "Management"
        
    def test_restore_original_values(self):
        """Restore original role and department"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={
                "role": "employee",
                "department": "Retail Sales"
            }
        )
        assert response.status_code == 200, f"Failed to restore: {response.text}"
        
        data = response.json()
        assert data["role"] == "employee"
        assert data["department"] == "Retail Sales"
        print(f"Restored to role={data['role']}, department={data['department']}")


class TestHierarchyValidationRelaxed:
    """Test that hierarchy validation is relaxed during updates"""
    
    def test_update_role_without_director_id(self):
        """Test that updating role to manager doesn't require director_id during update"""
        # This should succeed because is_update=True relaxes hierarchy validation
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "manager"}
        )
        assert response.status_code == 200, f"Hierarchy validation should be relaxed: {response.text}"
        
        data = response.json()
        assert data["role"] == "manager"
        print("Successfully updated role without requiring director_id")
        
        # Restore
        requests.put(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}", json={"role": "employee"})
        
    def test_update_role_without_manager_id(self):
        """Test that updating role to employee doesn't require manager_id during update"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": "employee"}
        )
        assert response.status_code == 200, f"Hierarchy validation should be relaxed: {response.text}"
        
        data = response.json()
        assert data["role"] == "employee"
        print("Successfully updated role without requiring manager_id")


class TestAllRoleOptions:
    """Test all 8 role options that should be available"""
    
    @pytest.mark.parametrize("role", [
        "employee", "manager", "hod", "director", "hr", "coo", "chairman", "superadmin"
    ])
    def test_update_to_each_role(self, role):
        """Test updating to each of the 8 role options"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={"role": role}
        )
        assert response.status_code == 200, f"Failed to update role to {role}: {response.text}"
        
        data = response.json()
        assert data["role"] == role, f"Expected role={role}, got {data['role']}"
        print(f"Successfully updated role to: {role}")


class TestCleanup:
    """Cleanup test - restore original state"""
    
    def test_restore_original_state(self):
        """Restore user 012 to original state"""
        response = requests.put(
            f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}",
            json={
                "role": "employee",
                "department": "Retail Sales"
            }
        )
        assert response.status_code == 200
        
        # Verify
        verify_response = requests.get(f"{BASE_URL}/api/users/{TEST_EMPLOYEE_ID}")
        verify_data = verify_response.json()
        assert verify_data["role"] == "employee"
        assert verify_data["department"] == "Retail Sales"
        print(f"Restored user {TEST_EMPLOYEE_ID} to original state: role=employee, department=Retail Sales")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
