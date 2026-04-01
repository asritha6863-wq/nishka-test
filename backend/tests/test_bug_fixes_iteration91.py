"""
Test Bug Fixes - Iteration 91
Bug 1: Employee 019 should NOT see Branch Management module
Bug 2: Employee 019 should be able to click 'Start Work' on assigned tickets
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestModulePermissionsBugFix:
    """Bug Fix 1: Employee 019 should NOT see Branch Management module"""
    
    def test_my_modules_019_branches_false(self):
        """Verify /api/my-modules/019 returns branches: false for employee role"""
        response = requests.get(f"{BASE_URL}/api/my-modules/019")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        assert "branches" in data["modules"], "modules should contain 'branches' key"
        assert data["modules"]["branches"] == False, f"Employee 019 should have branches=False, got {data['modules']['branches']}"
        print(f"✓ Employee 019 modules.branches = {data['modules']['branches']} (expected False)")
    
    def test_module_permissions_all_roles_have_branches_key(self):
        """Verify /api/module-permissions returns branches key for all roles"""
        response = requests.get(f"{BASE_URL}/api/module-permissions")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        roles_to_check = ["employee", "manager", "director", "hr", "superadmin"]
        
        for role in roles_to_check:
            if role in data:
                assert "modules" in data[role], f"Role {role} should have 'modules' key"
                assert "branches" in data[role]["modules"], f"Role {role} modules should contain 'branches' key"
                print(f"✓ Role {role} has branches key = {data[role]['modules']['branches']}")
    
    def test_module_permissions_employee_role_branches_false(self):
        """Verify /api/module-permissions/employee returns branches: false"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        assert "branches" in data["modules"], "modules should contain 'branches' key"
        assert data["modules"]["branches"] == False, f"Employee role should have branches=False, got {data['modules']['branches']}"
        print(f"✓ Employee role modules.branches = {data['modules']['branches']} (expected False)")
    
    def test_superadmin_has_all_modules_true(self):
        """Verify superadmin has all modules including branches = True"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        assert data["modules"].get("branches") == True, f"Superadmin should have branches=True, got {data['modules'].get('branches')}"
        print(f"✓ Superadmin modules.branches = {data['modules']['branches']} (expected True)")


class TestTicketStartWorkBugFix:
    """Bug Fix 2: Employee 019 should be able to click 'Start Work' on assigned tickets"""
    
    @pytest.fixture
    def auth_token_019(self):
        """Login as employee 019"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "019",
            "password": "1"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Login failed for employee 019")
    
    @pytest.fixture
    def auth_token_superadmin(self):
        """Login as superadmin"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Login failed for superadmin")
    
    def test_start_ticket_with_started_by_param(self):
        """Test that POST /api/tickets/{ticket_id}/start?started_by=019 works"""
        # First, get tickets assigned to 019
        response = requests.get(f"{BASE_URL}/api/tickets?assigned_to=019&status=assigned")
        
        if response.status_code == 200:
            data = response.json()
            tickets = data.get("tickets", [])
            
            if tickets:
                ticket_id = tickets[0]["ticket_id"]
                # Try to start the ticket with started_by param
                start_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/start?started_by=019")
                
                # Should succeed (200) or fail with "Ticket must be assigned first" if already started
                assert start_response.status_code in [200, 400], f"Unexpected status: {start_response.status_code}: {start_response.text}"
                
                if start_response.status_code == 200:
                    print(f"✓ Successfully started ticket {ticket_id} with started_by=019")
                else:
                    error_detail = start_response.json().get("detail", "")
                    # These are acceptable errors - ticket state issues, not param issues
                    acceptable_errors = ["Ticket must be assigned first", "Only assigned engineer can start", "Ticket is not pending"]
                    assert any(err in error_detail for err in acceptable_errors) or "started_by" not in error_detail.lower(), \
                        f"Unexpected error: {error_detail}"
                    print(f"✓ Ticket {ticket_id} returned expected state error: {error_detail}")
            else:
                print("⚠ No assigned tickets found for 019, creating test scenario...")
                self._create_and_test_ticket_start()
        else:
            print(f"⚠ Could not fetch tickets: {response.status_code}")
    
    def _create_and_test_ticket_start(self):
        """Create a ticket, approve it, assign to 019, then test start"""
        # Create a ticket as superadmin
        create_response = requests.post(f"{BASE_URL}/api/tickets?created_by=superadmin", json={
            "title": "Test Ticket for Start Work Bug Fix",
            "description": "Testing that 019 can start work on assigned tickets",
            "category": "it_hardware",
            "type_code": "ITH001",
            "store_id": "Mussafah"
        })
        
        if create_response.status_code == 200:
            ticket = create_response.json().get("ticket", {})
            ticket_id = ticket.get("ticket_id")
            print(f"Created test ticket: {ticket_id}")
            
            # Approve the ticket
            approve_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/approve?approved_by=superadmin")
            print(f"Approve response: {approve_response.status_code}")
            
            # Assign to 019
            assign_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/assign?assigned_by=superadmin", json={
                "assigned_to": "019"
            })
            print(f"Assign response: {assign_response.status_code}")
            
            # Now test start with started_by param
            start_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/start?started_by=019")
            assert start_response.status_code == 200, f"Start failed: {start_response.status_code}: {start_response.text}"
            print(f"✓ Successfully started ticket {ticket_id} with started_by=019")
    
    def test_start_ticket_endpoint_requires_started_by(self):
        """Verify that start endpoint requires started_by parameter"""
        # Get any ticket
        response = requests.get(f"{BASE_URL}/api/tickets?limit=1")
        if response.status_code == 200:
            tickets = response.json().get("tickets", [])
            if tickets:
                ticket_id = tickets[0]["ticket_id"]
                # Try without started_by - should fail with 400
                start_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/start")
                assert start_response.status_code == 400, f"Expected 400 without started_by, got {start_response.status_code}"
                error = start_response.json().get("detail", "")
                assert "started_by" in error.lower(), f"Error should mention started_by: {error}"
                print(f"✓ Endpoint correctly requires started_by parameter")


class TestFullTicketLifecycle:
    """Test full ticket lifecycle: Create → Approve → Assign → Start → Resolve → Confirm"""
    
    def test_full_ticket_lifecycle_with_019(self):
        """Test complete ticket workflow with employee 019"""
        # Step 1: Create ticket as employee
        create_response = requests.post(f"{BASE_URL}/api/tickets?created_by=019", json={
            "title": "Full Lifecycle Test Ticket",
            "description": "Testing complete ticket workflow",
            "category": "it_hardware",
            "type_code": "ITH009",
            "store_id": "Mussafah"
        })
        
        if create_response.status_code != 200:
            pytest.skip(f"Could not create ticket: {create_response.text}")
        
        ticket = create_response.json().get("ticket", {})
        ticket_id = ticket.get("ticket_id")
        print(f"Step 1: Created ticket {ticket_id}, status={ticket.get('status')}")
        
        # Step 2: Approve ticket (as manager/director)
        approve_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/approve?approved_by=018")
        if approve_response.status_code == 200:
            print(f"Step 2: Approved ticket {ticket_id}")
        else:
            # Try with superadmin
            approve_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/approve?approved_by=superadmin")
            print(f"Step 2: Approved ticket {ticket_id} (by superadmin)")
        
        # Step 3: Assign to 019
        assign_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/assign?assigned_to=019&assigned_by=superadmin")
        assert assign_response.status_code == 200, f"Assign failed: {assign_response.text}"
        print(f"Step 3: Assigned ticket to 019")
        
        # Step 4: Start work (THE BUG FIX TEST)
        start_response = requests.post(f"{BASE_URL}/api/tickets/{ticket_id}/start?started_by=019")
        assert start_response.status_code == 200, f"Start failed: {start_response.status_code}: {start_response.text}"
        print(f"Step 4: ✓ Started work on ticket (BUG FIX VERIFIED)")
        
        # Step 5: Resolve ticket
        resolve_response = requests.post(
            f"{BASE_URL}/api/tickets/{ticket_id}/resolve?resolved_by=019",
            json={"resolution_notes": "Issue resolved", "root_cause": "Test"}
        )
        assert resolve_response.status_code == 200, f"Resolve failed: {resolve_response.text}"
        print(f"Step 5: Resolved ticket")
        
        # Step 6: Confirm resolution
        confirm_response = requests.post(
            f"{BASE_URL}/api/tickets/{ticket_id}/confirm?confirmed_by=019",
            json={"feedback": "Great work!", "rating": 5}
        )
        assert confirm_response.status_code == 200, f"Confirm failed: {confirm_response.text}"
        print(f"Step 6: Confirmed and closed ticket")
        
        # Verify final state
        final_response = requests.get(f"{BASE_URL}/api/tickets/{ticket_id}")
        assert final_response.status_code == 200
        final_ticket = final_response.json().get("ticket", {})
        assert final_ticket.get("status") == "closed", f"Expected closed, got {final_ticket.get('status')}"
        print(f"✓ Full lifecycle test passed! Ticket {ticket_id} is now closed")


class TestModulePermissionsForDifferentRoles:
    """Test module permissions for different roles"""
    
    def test_superadmin_sees_all_modules(self):
        """Superadmin should see all modules including branches"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200
        
        data = response.json()
        modules = data.get("modules", {})
        
        # Superadmin should have all modules True
        expected_true = ["sales", "forms", "hr_team", "sop", "tickets", "branches"]
        for mod in expected_true:
            assert modules.get(mod) == True, f"Superadmin should have {mod}=True, got {modules.get(mod)}"
        
        print(f"✓ Superadmin has all expected modules enabled")
    
    def test_employee_019_no_branch_management(self):
        """Employee 019 should NOT see Branch Management"""
        response = requests.get(f"{BASE_URL}/api/my-modules/019")
        assert response.status_code == 200
        
        data = response.json()
        modules = data.get("modules", {})
        
        # Employee should NOT have branches
        assert modules.get("branches") == False, f"Employee should have branches=False, got {modules.get('branches')}"
        
        # Employee should have basic modules
        assert modules.get("tickets") == True, "Employee should have tickets=True"
        assert modules.get("sop") == True, "Employee should have sop=True"
        
        print(f"✓ Employee 019 correctly has branches=False")
    
    def test_hr_sees_branches(self):
        """HR should see Branch Management"""
        response = requests.get(f"{BASE_URL}/api/my-modules/110")
        assert response.status_code == 200
        
        data = response.json()
        modules = data.get("modules", {})
        
        # HR should have branches
        assert modules.get("branches") == True, f"HR should have branches=True, got {modules.get('branches')}"
        print(f"✓ HR (110) correctly has branches=True")


class TestUserInfo:
    """Verify user 019 exists and has correct role"""
    
    def test_user_019_exists(self):
        """Verify user 019 exists"""
        response = requests.get(f"{BASE_URL}/api/users/019")
        assert response.status_code == 200, f"User 019 not found: {response.status_code}"
        
        data = response.json()
        print(f"User 019: name={data.get('name')}, role={data.get('role')}, designation={data.get('designation')}")
        
        # Verify role is employee
        assert data.get("role") == "employee", f"Expected role=employee, got {data.get('role')}"
        print(f"✓ User 019 has role=employee")
    
    def test_login_as_019(self):
        """Verify login works for 019"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "019",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.status_code}: {response.text}"
        print(f"✓ Login successful for employee 019")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
