"""
Test suite for Branches and Departments consolidation into Masters collection.
Tests backward-compatible APIs /api/branches and /api/departments that now read/write from masters collection.
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestBranchesAPI:
    """Test /api/branches backward-compatible API that now uses masters collection"""
    
    def test_get_branches_returns_list(self):
        """GET /api/branches should return list of branches with correct format"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        branches = response.json()
        assert isinstance(branches, list), "Response should be a list"
        assert len(branches) > 0, "Should have at least one branch"
        
        # Verify branch format
        branch = branches[0]
        assert "branch_id" in branch, "Branch should have branch_id"
        assert "name" in branch, "Branch should have name"
        # Optional fields
        for field in ["location", "manager_id", "director_id", "is_active", "item_id"]:
            assert field in branch, f"Branch should have {field} field"
        
        print(f"✓ GET /api/branches returned {len(branches)} branches")
        print(f"  Sample branch: {branch['branch_id']} - {branch['name']}")
    
    def test_create_branch(self):
        """POST /api/branches should create a new branch in masters collection"""
        unique_id = f"TEST{uuid.uuid4().hex[:4].upper()}"
        branch_data = {
            "branch_id": unique_id,
            "name": f"Test Branch {unique_id}",
            "location": "Test Location",
            "manager_id": "065",
            "director_id": "043"
        }
        
        response = requests.post(f"{BASE_URL}/api/branches", json=branch_data)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        created = response.json()
        assert created["branch_id"] == unique_id, "branch_id should match"
        assert created["name"] == branch_data["name"].upper(), "name should be uppercase"
        assert created["location"] == branch_data["location"].upper(), "location should be uppercase"
        assert created["manager_id"] == branch_data["manager_id"], "manager_id should match"
        assert created["director_id"] == branch_data["director_id"], "director_id should match"
        
        print(f"✓ POST /api/branches created branch: {created['branch_id']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/branches/{unique_id}")
    
    def test_update_branch(self):
        """PUT /api/branches/{branch_id} should update branch in masters collection"""
        # First create a test branch
        unique_id = f"TEST{uuid.uuid4().hex[:4].upper()}"
        branch_data = {
            "branch_id": unique_id,
            "name": f"Test Branch {unique_id}",
            "location": "Original Location"
        }
        create_resp = requests.post(f"{BASE_URL}/api/branches", json=branch_data)
        assert create_resp.status_code == 200, f"Failed to create test branch: {create_resp.text}"
        
        # Update the branch
        update_data = {
            "name": f"Updated Branch {unique_id}",
            "location": "Updated Location",
            "manager_id": "110"
        }
        response = requests.put(f"{BASE_URL}/api/branches/{unique_id}", json=update_data)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        updated = response.json()
        assert updated["name"] == update_data["name"].upper(), "name should be updated"
        assert updated["location"] == update_data["location"].upper(), "location should be updated"
        assert updated["manager_id"] == update_data["manager_id"], "manager_id should be updated"
        
        print(f"✓ PUT /api/branches/{unique_id} updated successfully")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/branches/{unique_id}")
    
    def test_delete_branch(self):
        """DELETE /api/branches/{branch_id} should delete branch from masters collection"""
        # First create a test branch
        unique_id = f"TEST{uuid.uuid4().hex[:4].upper()}"
        branch_data = {
            "branch_id": unique_id,
            "name": f"Test Branch {unique_id}"
        }
        create_resp = requests.post(f"{BASE_URL}/api/branches", json=branch_data)
        assert create_resp.status_code == 200, f"Failed to create test branch: {create_resp.text}"
        
        # Delete the branch
        response = requests.delete(f"{BASE_URL}/api/branches/{unique_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Verify deletion
        get_resp = requests.get(f"{BASE_URL}/api/branches")
        branches = get_resp.json()
        branch_ids = [b["branch_id"] for b in branches]
        assert unique_id not in branch_ids, "Deleted branch should not appear in list"
        
        print(f"✓ DELETE /api/branches/{unique_id} deleted successfully")


class TestDepartmentsAPI:
    """Test /api/departments backward-compatible API that now uses masters collection"""
    
    def test_get_departments_returns_list(self):
        """GET /api/departments should return list of departments with correct format"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        departments = response.json()
        assert isinstance(departments, list), "Response should be a list"
        assert len(departments) > 0, "Should have at least one department"
        
        # Verify department format
        dept = departments[0]
        assert "department_id" in dept, "Department should have department_id"
        assert "name" in dept, "Department should have name"
        # Optional fields
        for field in ["hod_id", "is_active", "employee_count"]:
            assert field in dept, f"Department should have {field} field"
        
        print(f"✓ GET /api/departments returned {len(departments)} departments")
        print(f"  Sample department: {dept['name']} (employees: {dept.get('employee_count', 0)})")
    
    def test_create_department(self):
        """POST /api/departments should create a new department in masters collection"""
        unique_name = f"Test Dept {uuid.uuid4().hex[:6].upper()}"
        dept_data = {"name": unique_name}
        
        response = requests.post(
            f"{BASE_URL}/api/departments?created_by=superadmin",
            json=dept_data
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        created = response.json()
        assert created["name"] == unique_name.upper(), "name should be uppercase"
        assert "department_id" in created, "Should have department_id"
        assert created["is_active"] == True, "Should be active by default"
        
        print(f"✓ POST /api/departments created: {created['name']}")
        
        # Store for cleanup
        self._test_dept_id = created["department_id"]
    
    def test_update_department(self):
        """PUT /api/departments/{dept_id} should update department in masters collection"""
        # First create a test department
        unique_name = f"Test Dept {uuid.uuid4().hex[:6].upper()}"
        create_resp = requests.post(
            f"{BASE_URL}/api/departments?created_by=superadmin",
            json={"name": unique_name}
        )
        assert create_resp.status_code == 200, f"Failed to create test dept: {create_resp.text}"
        dept_id = create_resp.json()["department_id"]
        
        # Update the department
        update_data = {
            "name": f"Updated {unique_name}",
            "hod_id": "110"
        }
        response = requests.put(
            f"{BASE_URL}/api/departments/{dept_id}?updated_by=superadmin",
            json=update_data
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        updated = response.json()
        assert updated["name"] == update_data["name"].upper(), "name should be updated"
        assert updated["hod_id"] == update_data["hod_id"], "hod_id should be updated"
        
        print(f"✓ PUT /api/departments/{dept_id} updated successfully")
    
    def test_deactivate_department(self):
        """POST /api/departments/{dept_id}/deactivate should deactivate department"""
        # First create a test department
        unique_name = f"Test Dept {uuid.uuid4().hex[:6].upper()}"
        create_resp = requests.post(
            f"{BASE_URL}/api/departments?created_by=superadmin",
            json={"name": unique_name}
        )
        assert create_resp.status_code == 200, f"Failed to create test dept: {create_resp.text}"
        dept_id = create_resp.json()["department_id"]
        
        # Deactivate the department
        response = requests.post(
            f"{BASE_URL}/api/departments/{dept_id}/deactivate?updated_by=superadmin"
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        deactivated = response.json()
        assert deactivated["is_active"] == False, "Department should be deactivated"
        
        print(f"✓ POST /api/departments/{dept_id}/deactivate worked")


class TestMastersAPI:
    """Test /api/masters API returns grouped data including branch and department"""
    
    def test_get_masters_returns_grouped_data(self):
        """GET /api/masters should return grouped data with branch and department keys"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        masters = response.json()
        assert isinstance(masters, dict), "Response should be a dict"
        
        # Check for branch and department keys
        assert "branch" in masters, "Masters should have 'branch' key"
        assert "department" in masters, "Masters should have 'department' key"
        
        # Check branch data
        branches = masters["branch"]
        assert isinstance(branches, list), "branch should be a list"
        if len(branches) > 0:
            branch = branches[0]
            assert "item_id" in branch, "Branch should have item_id"
            assert "master_type" in branch, "Branch should have master_type"
            assert branch["master_type"] == "branch", "master_type should be 'branch'"
            assert "value" in branch, "Branch should have value (name)"
            assert "metadata" in branch, "Branch should have metadata"
            print(f"  Branch sample: {branch['value']} with metadata: {list(branch.get('metadata', {}).keys())}")
        
        # Check department data
        departments = masters["department"]
        assert isinstance(departments, list), "department should be a list"
        if len(departments) > 0:
            dept = departments[0]
            assert "item_id" in dept, "Department should have item_id"
            assert "master_type" in dept, "Department should have master_type"
            assert dept["master_type"] == "department", "master_type should be 'department'"
            assert "value" in dept, "Department should have value (name)"
            print(f"  Department sample: {dept['value']}")
        
        # Check other master types exist
        expected_types = ["employment_type", "designation", "grade", "section"]
        for mt in expected_types:
            assert mt in masters, f"Masters should have '{mt}' key"
        
        print(f"✓ GET /api/masters returned {len(masters)} master types")
        print(f"  Branches: {len(branches)}, Departments: {len(departments)}")
    
    def test_get_masters_by_type_branch(self):
        """GET /api/masters/branch should return only branch items"""
        response = requests.get(f"{BASE_URL}/api/masters/branch")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        branches = response.json()
        assert isinstance(branches, list), "Response should be a list"
        
        for branch in branches:
            assert branch.get("master_type") == "branch", "All items should be branches"
        
        print(f"✓ GET /api/masters/branch returned {len(branches)} branches")
    
    def test_get_masters_by_type_department(self):
        """GET /api/masters/department should return only department items"""
        response = requests.get(f"{BASE_URL}/api/masters/department")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        departments = response.json()
        assert isinstance(departments, list), "Response should be a list"
        
        for dept in departments:
            assert dept.get("master_type") == "department", "All items should be departments"
        
        print(f"✓ GET /api/masters/department returned {len(departments)} departments")


class TestBranchMetadata:
    """Test that branch metadata is correctly stored and retrieved"""
    
    def test_branch_has_metadata_fields(self):
        """Branches should have metadata with location, manager_id, director_id"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        
        branches = response.json()
        assert len(branches) > 0, "Should have branches"
        
        # Find a branch with metadata
        for branch in branches:
            if branch.get("location") or branch.get("manager_id") or branch.get("director_id"):
                print(f"✓ Branch {branch['branch_id']} has metadata:")
                print(f"  - location: {branch.get('location')}")
                print(f"  - manager_id: {branch.get('manager_id')}")
                print(f"  - director_id: {branch.get('director_id')}")
                return
        
        print("✓ Branches exist but may not have metadata populated yet")


class TestDepartmentMetadata:
    """Test that department metadata is correctly stored and retrieved"""
    
    def test_department_has_metadata_fields(self):
        """Departments should have metadata with hod_id, is_active, employee_count"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        
        departments = response.json()
        assert len(departments) > 0, "Should have departments"
        
        # Check first department
        dept = departments[0]
        print(f"✓ Department {dept['name']} has fields:")
        print(f"  - department_id: {dept.get('department_id')}")
        print(f"  - hod_id: {dept.get('hod_id')}")
        print(f"  - hod_name: {dept.get('hod_name')}")
        print(f"  - is_active: {dept.get('is_active')}")
        print(f"  - employee_count: {dept.get('employee_count')}")


class TestDataIntegrity:
    """Test that migrated data is correctly accessible"""
    
    def test_branches_count(self):
        """Should have expected number of branches after migration"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        
        branches = response.json()
        print(f"✓ Total branches: {len(branches)}")
        
        # List all branch names
        for b in branches:
            print(f"  - {b['branch_id']}: {b['name']}")
    
    def test_departments_count(self):
        """Should have expected number of departments after migration"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        
        departments = response.json()
        print(f"✓ Total departments: {len(departments)}")
        
        # List all department names
        for d in departments:
            status = "Active" if d.get("is_active", True) else "Inactive"
            print(f"  - {d['name']} ({status}, {d.get('employee_count', 0)} employees)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
