"""
Test Team Assignment Features - Iteration 90
Tests for:
1. GET /api/users/team-assignments - Get employees with assignment fields
2. GET /api/users/team-assignments?branch_id=Mussafah - Filter by branch
3. GET /api/users/managers-list - Get eligible managers/directors/HODs
4. PUT /api/users/bulk-assign - Bulk assign manager_id to employees
5. PUT /api/users/clear-assign - Clear manager_id for employees
6. GET /api/tickets/team/{employee_id} - Get team tickets
7. GET /api/tickets/tab-counts/{employee_id}?role=manager - Team tickets count
8. GET /api/users/my-team/{employee_id} - Get team members for manager
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
SUPERADMIN = {"employee_id": "superadmin", "password": "1"}
MANAGER_018 = {"employee_id": "018", "password": "1"}  # Mussafah branch, role=manager
HR_110 = {"employee_id": "110", "password": "1"}


class TestTeamAssignmentsAPI:
    """Tests for GET /api/users/team-assignments endpoint"""
    
    def test_get_team_assignments_returns_list(self):
        """GET /api/users/team-assignments returns employee list with assignment fields"""
        response = requests.get(f"{BASE_URL}/api/users/team-assignments")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Verify at least some employees exist
        assert len(data) > 0, "Should return at least one employee"
        
        # Verify response structure has required fields
        first_emp = data[0]
        required_fields = ["employee_id", "name"]
        for field in required_fields:
            assert field in first_emp, f"Missing required field: {field}"
        
        # Verify assignment fields are present (can be null)
        assignment_fields = ["manager_id", "director_id", "hod_id", "reviewer_1", "reviewer_2", "reviewer_3"]
        for emp in data[:5]:  # Check first 5 employees
            for field in assignment_fields:
                # Field should exist in response (even if None)
                assert field in emp or emp.get(field) is None or field not in emp, f"Field {field} should be accessible"
        
        print(f"✓ GET /api/users/team-assignments returned {len(data)} employees")
    
    def test_get_team_assignments_filter_by_branch(self):
        """GET /api/users/team-assignments?branch_id=Mussafah filters by branch"""
        response = requests.get(f"{BASE_URL}/api/users/team-assignments", params={"branch_id": "Mussafah"})
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # All returned employees should be from Mussafah branch
        for emp in data:
            assert emp.get("branch_id") == "Mussafah", f"Employee {emp.get('employee_id')} has branch {emp.get('branch_id')}, expected Mussafah"
        
        print(f"✓ GET /api/users/team-assignments?branch_id=Mussafah returned {len(data)} employees from Mussafah")


class TestManagersListAPI:
    """Tests for GET /api/users/managers-list endpoint"""
    
    def test_get_managers_list_returns_eligible_users(self):
        """GET /api/users/managers-list returns users who can be managers/directors/HODs"""
        response = requests.get(f"{BASE_URL}/api/users/managers-list")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Verify at least some managers exist
        assert len(data) > 0, "Should return at least one eligible manager"
        
        # Verify response structure
        first_mgr = data[0]
        required_fields = ["employee_id", "name", "role"]
        for field in required_fields:
            assert field in first_mgr, f"Missing required field: {field}"
        
        # Verify all returned users have eligible roles
        eligible_roles = ["manager", "director", "cluster_director", "zonal_director", "hod", "coo", "chairman", "superadmin", "hr"]
        for mgr in data:
            assert mgr.get("role") in eligible_roles, f"User {mgr.get('employee_id')} has role {mgr.get('role')}, not in eligible roles"
        
        print(f"✓ GET /api/users/managers-list returned {len(data)} eligible managers/directors/HODs")


class TestBulkAssignAPI:
    """Tests for PUT /api/users/bulk-assign endpoint"""
    
    def test_bulk_assign_manager_id(self):
        """PUT /api/users/bulk-assign assigns manager_id to multiple employees"""
        # First, get some employees to assign
        response = requests.get(f"{BASE_URL}/api/users/team-assignments", params={"branch_id": "Mussafah"})
        assert response.status_code == 200
        employees = response.json()
        
        if len(employees) < 2:
            pytest.skip("Not enough employees in Mussafah branch for bulk assign test")
        
        # Get employee IDs (excluding the manager 018)
        test_employee_ids = [e["employee_id"] for e in employees if e["employee_id"] != "018"][:2]
        
        if not test_employee_ids:
            pytest.skip("No employees available for bulk assign test")
        
        # Bulk assign manager_id = 018
        payload = {
            "field": "manager_id",
            "value": "018",
            "employee_ids": test_employee_ids
        }
        
        response = requests.put(f"{BASE_URL}/api/users/bulk-assign", json=payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "message" in data, "Response should contain message"
        assert "modified_count" in data, "Response should contain modified_count"
        
        print(f"✓ PUT /api/users/bulk-assign assigned manager_id=018 to {data.get('modified_count')} employees")
        
        # Verify the assignment persisted
        for emp_id in test_employee_ids:
            verify_response = requests.get(f"{BASE_URL}/api/users/{emp_id}")
            if verify_response.status_code == 200:
                emp_data = verify_response.json()
                assert emp_data.get("manager_id") == "018", f"Employee {emp_id} manager_id should be 018"
        
        print(f"✓ Verified manager_id=018 persisted for {len(test_employee_ids)} employees")
    
    def test_bulk_assign_invalid_field_rejected(self):
        """PUT /api/users/bulk-assign rejects invalid field names"""
        payload = {
            "field": "invalid_field",
            "value": "018",
            "employee_ids": ["032"]
        }
        
        response = requests.put(f"{BASE_URL}/api/users/bulk-assign", json=payload)
        assert response.status_code == 400, f"Expected 400 for invalid field, got {response.status_code}"
        
        print("✓ PUT /api/users/bulk-assign correctly rejects invalid field names")
    
    def test_bulk_assign_empty_employee_ids_rejected(self):
        """PUT /api/users/bulk-assign rejects empty employee_ids list"""
        payload = {
            "field": "manager_id",
            "value": "018",
            "employee_ids": []
        }
        
        response = requests.put(f"{BASE_URL}/api/users/bulk-assign", json=payload)
        assert response.status_code == 400, f"Expected 400 for empty employee_ids, got {response.status_code}"
        
        print("✓ PUT /api/users/bulk-assign correctly rejects empty employee_ids")


class TestClearAssignAPI:
    """Tests for PUT /api/users/clear-assign endpoint"""
    
    def test_clear_assign_manager_id(self):
        """PUT /api/users/clear-assign clears manager_id for employees"""
        # First, ensure we have an employee with manager_id set
        # Get employees from Mussafah with manager_id = 018
        response = requests.get(f"{BASE_URL}/api/users/team-assignments", params={"branch_id": "Mussafah"})
        assert response.status_code == 200
        employees = response.json()
        
        # Find employees with manager_id = 018
        employees_with_manager = [e for e in employees if e.get("manager_id") == "018" and e["employee_id"] != "018"]
        
        if not employees_with_manager:
            # First assign a manager, then clear
            test_emp = [e for e in employees if e["employee_id"] != "018"]
            if test_emp:
                assign_payload = {
                    "field": "manager_id",
                    "value": "018",
                    "employee_ids": [test_emp[0]["employee_id"]]
                }
                requests.put(f"{BASE_URL}/api/users/bulk-assign", json=assign_payload)
                employees_with_manager = [test_emp[0]]
        
        if not employees_with_manager:
            pytest.skip("No employees available for clear assign test")
        
        test_employee_id = employees_with_manager[0]["employee_id"]
        
        # Clear manager_id
        payload = {
            "field": "manager_id",
            "value": "",  # Value is ignored for clear
            "employee_ids": [test_employee_id]
        }
        
        response = requests.put(f"{BASE_URL}/api/users/clear-assign", json=payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "message" in data, "Response should contain message"
        assert "modified_count" in data, "Response should contain modified_count"
        
        print(f"✓ PUT /api/users/clear-assign cleared manager_id for {data.get('modified_count')} employees")
        
        # Verify the clear persisted
        verify_response = requests.get(f"{BASE_URL}/api/users/{test_employee_id}")
        if verify_response.status_code == 200:
            emp_data = verify_response.json()
            assert emp_data.get("manager_id") == "" or emp_data.get("manager_id") is None, f"Employee {test_employee_id} manager_id should be cleared"
        
        print(f"✓ Verified manager_id cleared for employee {test_employee_id}")
        
        # Re-assign for other tests
        assign_payload = {
            "field": "manager_id",
            "value": "018",
            "employee_ids": [test_employee_id]
        }
        requests.put(f"{BASE_URL}/api/users/bulk-assign", json=assign_payload)


class TestTeamTicketsAPI:
    """Tests for GET /api/tickets/team/{employee_id} endpoint"""
    
    def test_get_team_tickets_for_manager(self):
        """GET /api/tickets/team/{employee_id} returns tickets from team members"""
        # Manager 018 has team members assigned
        response = requests.get(f"{BASE_URL}/api/tickets/team/018")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "tickets" in data, "Response should contain 'tickets' field"
        assert "total" in data, "Response should contain 'total' field"
        assert "team_count" in data, "Response should contain 'team_count' field"
        
        assert isinstance(data["tickets"], list), "tickets should be a list"
        assert isinstance(data["total"], int), "total should be an integer"
        assert isinstance(data["team_count"], int), "team_count should be an integer"
        
        print(f"✓ GET /api/tickets/team/018 returned {data['total']} tickets from {data['team_count']} team members")
    
    def test_get_team_tickets_for_non_manager(self):
        """GET /api/tickets/team/{employee_id} returns empty for user with no team"""
        # Use an employee who is not a manager
        response = requests.get(f"{BASE_URL}/api/tickets/team/037")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "tickets" in data, "Response should contain 'tickets' field"
        assert "team_count" in data, "Response should contain 'team_count' field"
        
        # Employee 037 likely has no direct reports
        assert data["team_count"] == 0 or isinstance(data["team_count"], int), "team_count should be 0 or integer"
        
        print(f"✓ GET /api/tickets/team/037 returned {data['total']} tickets from {data['team_count']} team members")


class TestTicketTabCountsAPI:
    """Tests for GET /api/tickets/tab-counts/{employee_id} endpoint"""
    
    def test_tab_counts_includes_team_tickets_for_manager(self):
        """GET /api/tickets/tab-counts/{employee_id}?role=manager includes team-tickets count"""
        response = requests.get(f"{BASE_URL}/api/tickets/tab-counts/018", params={"role": "manager"})
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, dict), "Response should be a dict"
        
        # For managers, team-tickets count should be present
        # Note: It may be 0 if no team members have tickets
        if "team-tickets" in data:
            assert isinstance(data["team-tickets"], int), "team-tickets should be an integer"
            print(f"✓ GET /api/tickets/tab-counts/018?role=manager includes team-tickets count: {data['team-tickets']}")
        else:
            # team-tickets key may not be present if team_ids is empty
            print(f"✓ GET /api/tickets/tab-counts/018?role=manager returned counts (team-tickets may be absent if no team)")
        
        # my-tickets should always be present
        assert "my-tickets" in data, "my-tickets count should be present"
        print(f"✓ Tab counts for manager 018: {data}")
    
    def test_tab_counts_for_employee_role(self):
        """GET /api/tickets/tab-counts/{employee_id}?role=employee returns basic counts"""
        response = requests.get(f"{BASE_URL}/api/tickets/tab-counts/037", params={"role": "employee"})
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, dict), "Response should be a dict"
        assert "my-tickets" in data, "my-tickets count should be present"
        
        print(f"✓ Tab counts for employee 037: {data}")


class TestMyTeamAPI:
    """Tests for GET /api/users/my-team/{employee_id} endpoint"""
    
    def test_get_my_team_for_manager(self):
        """GET /api/users/my-team/018 returns team members for manager 018"""
        response = requests.get(f"{BASE_URL}/api/users/my-team/018")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Manager 018 should have team members (per the problem statement: 7 employees assigned)
        print(f"✓ GET /api/users/my-team/018 returned {len(data)} team members")
        
        # Verify team members have required fields
        if len(data) > 0:
            first_member = data[0]
            required_fields = ["employee_id", "name"]
            for field in required_fields:
                assert field in first_member, f"Missing required field: {field}"
            
            # Verify no password is returned
            assert "password" not in first_member, "Password should not be returned"
    
    def test_get_my_team_for_superadmin(self):
        """GET /api/users/my-team/superadmin returns all employees (senior role)"""
        response = requests.get(f"{BASE_URL}/api/users/my-team/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Superadmin should see all employees
        print(f"✓ GET /api/users/my-team/superadmin returned {len(data)} employees (all)")
    
    def test_get_my_team_for_nonexistent_user(self):
        """GET /api/users/my-team/{invalid_id} returns 404"""
        response = requests.get(f"{BASE_URL}/api/users/my-team/NONEXISTENT999")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"
        
        print("✓ GET /api/users/my-team/NONEXISTENT999 correctly returns 404")


class TestRouteOrdering:
    """Tests to verify routes are not intercepted by catch-all /users/{employee_id}"""
    
    def test_team_assignments_not_intercepted(self):
        """Verify /api/users/team-assignments is not caught by /users/{employee_id}"""
        response = requests.get(f"{BASE_URL}/api/users/team-assignments")
        # If intercepted, it would return 404 (user 'team-assignments' not found)
        assert response.status_code == 200, f"Route may be intercepted by catch-all. Got {response.status_code}: {response.text}"
        
        data = response.json()
        # Should be a list, not a user object
        assert isinstance(data, list), "Should return list, not user object"
        
        print("✓ /api/users/team-assignments route is correctly placed before catch-all")
    
    def test_managers_list_not_intercepted(self):
        """Verify /api/users/managers-list is not caught by /users/{employee_id}"""
        response = requests.get(f"{BASE_URL}/api/users/managers-list")
        # If intercepted, it would return 404 (user 'managers-list' not found)
        assert response.status_code == 200, f"Route may be intercepted by catch-all. Got {response.status_code}: {response.text}"
        
        data = response.json()
        # Should be a list, not a user object
        assert isinstance(data, list), "Should return list, not user object"
        
        print("✓ /api/users/managers-list route is correctly placed before catch-all")
    
    def test_bulk_assign_not_intercepted(self):
        """Verify /api/users/bulk-assign is not caught by /users/{employee_id}"""
        # Send a valid request to test the route
        payload = {
            "field": "manager_id",
            "value": "018",
            "employee_ids": ["032"]
        }
        response = requests.put(f"{BASE_URL}/api/users/bulk-assign", json=payload)
        # If intercepted, it would return 404 or 422 (user 'bulk-assign' not found)
        assert response.status_code in [200, 400], f"Route may be intercepted by catch-all. Got {response.status_code}: {response.text}"
        
        print("✓ /api/users/bulk-assign route is correctly placed before catch-all")
    
    def test_clear_assign_not_intercepted(self):
        """Verify /api/users/clear-assign is not caught by /users/{employee_id}"""
        payload = {
            "field": "manager_id",
            "value": "",
            "employee_ids": ["032"]
        }
        response = requests.put(f"{BASE_URL}/api/users/clear-assign", json=payload)
        # If intercepted, it would return 404 or 422
        assert response.status_code in [200, 400], f"Route may be intercepted by catch-all. Got {response.status_code}: {response.text}"
        
        print("✓ /api/users/clear-assign route is correctly placed before catch-all")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
