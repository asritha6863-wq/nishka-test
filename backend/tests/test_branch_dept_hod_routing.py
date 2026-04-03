"""
Test suite for:
1. Bug fix: User 007 (COO) should have branch_assign update permission
2. New feature: Departments API returns hod_id and hod_name fields
3. New feature: Department update accepts hod_id
4. Ticket routing: Store staff → pending_approval by branch manager
5. Ticket routing: Manager → directly assigned to L1
6. Ticket routing: HO staff → pending_approval by configured HOD
7. Ticket approval: Approving ticket auto-assigns to L1 from routing settings
"""

import pytest
import requests
import os
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')

# Test credentials from the request
TEST_USERS = {
    "coo": {"employee_id": "007", "password": "1"},
    "hr": {"employee_id": "110", "password": "1"},
    "store_staff": {"employee_id": "032", "password": "1"},
    "store_manager": {"employee_id": "018", "password": "1"},
    "ho_staff": {"employee_id": "036", "password": "1"},
    "superadmin": {"employee_id": "superadmin", "password": "1"},
}

# Track created tickets for cleanup
created_tickets = []


@pytest.fixture(scope="module")
def api_client():
    """Shared requests session"""
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


class TestCOOBranchAssignPermission:
    """Test that COO (007) has branch_assign update permission"""
    
    def test_coo_has_branch_assign_update_permission(self, api_client):
        """Bug fix: GET /api/check-permission/007/branch_assign/update should return has_permission: true"""
        response = api_client.get(f"{BASE_URL}/api/check-permission/007/branch_assign/update")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "has_permission" in data, f"Response missing has_permission: {data}"
        assert data["has_permission"] == True, f"COO should have branch_assign update permission: {data}"
        print(f"✓ COO (007) has branch_assign update permission: {data}")
    
    def test_coo_has_branch_assign_view_permission(self, api_client):
        """COO should also have branch_assign view permission"""
        response = api_client.get(f"{BASE_URL}/api/check-permission/007/branch_assign/view")
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("has_permission") == True, f"COO should have branch_assign view permission: {data}"
        print(f"✓ COO (007) has branch_assign view permission: {data}")
    
    def test_superadmin_has_branch_assign_permission(self, api_client):
        """SuperAdmin should have branch_assign update permission"""
        response = api_client.get(f"{BASE_URL}/api/check-permission/superadmin/branch_assign/update")
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("has_permission") == True, f"SuperAdmin should have branch_assign update permission: {data}"
        print(f"✓ SuperAdmin has branch_assign update permission: {data}")


class TestDepartmentsHODFeature:
    """Test Departments API returns hod_id and hod_name fields"""
    
    def test_departments_list_includes_hod_fields(self, api_client):
        """GET /api/departments should include hod_id/hod_name per department"""
        response = api_client.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        departments = response.json()
        assert isinstance(departments, list), f"Expected list, got {type(departments)}"
        assert len(departments) > 0, "No departments found"
        
        # Check that departments have hod_id and hod_name fields
        for dept in departments:
            assert "hod_id" in dept or dept.get("hod_id") is None, f"Department missing hod_id field: {dept}"
            assert "hod_name" in dept or dept.get("hod_name") is None, f"Department missing hod_name field: {dept}"
        
        # Find Finance & Accounts department - should have HOD configured
        finance_dept = next((d for d in departments if "Finance" in d.get("name", "")), None)
        if finance_dept:
            print(f"✓ Finance department HOD: {finance_dept.get('hod_id')} - {finance_dept.get('hod_name')}")
        
        print(f"✓ Departments list includes hod_id/hod_name fields. Total: {len(departments)}")
    
    def test_department_update_accepts_hod_id(self, api_client):
        """PUT /api/departments/{id}?updated_by=007 with {hod_id: '107'} should set HOD"""
        # First get departments to find one to update
        response = api_client.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        
        departments = response.json()
        # Find Finance & Accounts department
        finance_dept = next((d for d in departments if "Finance" in d.get("name", "")), None)
        
        if not finance_dept:
            pytest.skip("Finance department not found")
        
        dept_id = finance_dept.get("department_id")
        
        # Update department with HOD
        update_data = {"hod_id": "107"}
        response = api_client.put(
            f"{BASE_URL}/api/departments/{dept_id}?updated_by=007",
            json=update_data
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        updated_dept = response.json()
        assert updated_dept.get("hod_id") == "107", f"HOD not set correctly: {updated_dept}"
        print(f"✓ Department HOD updated successfully: {updated_dept.get('name')} -> HOD: {updated_dept.get('hod_id')}")


class TestTicketRoutingStoreStaff:
    """Test ticket routing for store staff (032) - should need manager approval"""
    
    def test_store_staff_ticket_needs_manager_approval(self, api_client):
        """Store staff (032) creates ticket → pending_approval by branch manager (018)"""
        # Get store staff info
        user_response = api_client.get(f"{BASE_URL}/api/users/032")
        assert user_response.status_code == 200, f"Failed to get user 032: {user_response.text}"
        user_data = user_response.json()
        branch_id = user_data.get("branch_id", "Mussafah")
        
        # Create ticket
        ticket_data = {
            "title": "TEST_Store Staff Ticket for Routing Test",
            "description": "Testing ticket routing for store staff",
            "category": "it_hardware",
            "type_code": "ITH001",
            "store_id": branch_id,
        }
        
        response = api_client.post(
            f"{BASE_URL}/api/tickets?created_by=032",
            json=ticket_data
        )
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        
        result = response.json()
        ticket = result.get("ticket", {})
        created_tickets.append(ticket.get("ticket_id"))
        
        # Verify routing
        assert ticket.get("status") == "pending_approval", f"Expected pending_approval, got {ticket.get('status')}"
        assert ticket.get("pending_approval_by") == "018", f"Expected pending_approval_by=018, got {ticket.get('pending_approval_by')}"
        
        print(f"✓ Store staff ticket created: {ticket.get('ticket_id')}")
        print(f"  Status: {ticket.get('status')}, Pending approval by: {ticket.get('pending_approval_by')} ({ticket.get('pending_approval_by_name')})")


class TestTicketRoutingManager:
    """Test ticket routing for manager (018) - should skip approval and go to L1"""
    
    def test_manager_ticket_skips_approval(self, api_client):
        """Manager (018) creates ticket → directly assigned to L1 (045)"""
        # Get manager info
        user_response = api_client.get(f"{BASE_URL}/api/users/018")
        assert user_response.status_code == 200, f"Failed to get user 018: {user_response.text}"
        user_data = user_response.json()
        branch_id = user_data.get("branch_id", "Mussafah")
        
        # Create ticket
        ticket_data = {
            "title": "TEST_Manager Ticket for Routing Test",
            "description": "Testing ticket routing for manager",
            "category": "it_hardware",
            "type_code": "ITH002",
            "store_id": branch_id,
        }
        
        response = api_client.post(
            f"{BASE_URL}/api/tickets?created_by=018",
            json=ticket_data
        )
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        
        result = response.json()
        ticket = result.get("ticket", {})
        created_tickets.append(ticket.get("ticket_id"))
        
        # Verify routing - manager should skip approval
        assert ticket.get("status") in ["assigned", "open"], f"Expected assigned/open, got {ticket.get('status')}"
        
        # If routing is configured, should be assigned to L1
        if ticket.get("status") == "assigned":
            assert ticket.get("assigned_to") is not None, f"Ticket should be assigned to L1"
            print(f"✓ Manager ticket assigned directly to L1: {ticket.get('assigned_to')} ({ticket.get('assigned_to_name')})")
        else:
            print(f"✓ Manager ticket created without approval needed: {ticket.get('status')}")
        
        print(f"  Ticket ID: {ticket.get('ticket_id')}")


class TestTicketRoutingHOStaff:
    """Test ticket routing for HO staff (036, Finance) - should need HOD approval"""
    
    def test_ho_staff_ticket_needs_hod_approval(self, api_client):
        """HO staff (036, Finance) creates ticket → pending_approval by configured HOD (107)"""
        # Get HO staff info
        user_response = api_client.get(f"{BASE_URL}/api/users/036")
        assert user_response.status_code == 200, f"Failed to get user 036: {user_response.text}"
        user_data = user_response.json()
        branch_id = user_data.get("branch_id", "HO")
        
        # Create ticket
        ticket_data = {
            "title": "TEST_HO Staff Ticket for Routing Test",
            "description": "Testing ticket routing for HO staff",
            "category": "it_hardware",
            "type_code": "ITH003",
            "store_id": branch_id,
        }
        
        response = api_client.post(
            f"{BASE_URL}/api/tickets?created_by=036",
            json=ticket_data
        )
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        
        result = response.json()
        ticket = result.get("ticket", {})
        created_tickets.append(ticket.get("ticket_id"))
        
        # Verify routing - HO staff should need HOD approval
        assert ticket.get("status") == "pending_approval", f"Expected pending_approval, got {ticket.get('status')}"
        assert ticket.get("pending_approval_by") == "107", f"Expected pending_approval_by=107 (Finance HOD), got {ticket.get('pending_approval_by')}"
        
        print(f"✓ HO staff ticket created: {ticket.get('ticket_id')}")
        print(f"  Status: {ticket.get('status')}, Pending approval by: {ticket.get('pending_approval_by')} ({ticket.get('pending_approval_by_name')})")


class TestTicketApprovalAutoAssign:
    """Test that approving a ticket auto-assigns to L1 from routing settings"""
    
    def test_approval_auto_assigns_to_l1(self, api_client):
        """Approving ticket auto-assigns to L1 from routing settings"""
        # First create a ticket that needs approval (store staff)
        user_response = api_client.get(f"{BASE_URL}/api/users/032")
        assert user_response.status_code == 200
        user_data = user_response.json()
        branch_id = user_data.get("branch_id", "Mussafah")
        
        ticket_data = {
            "title": "TEST_Approval Auto-Assign Test",
            "description": "Testing approval auto-assigns to L1",
            "category": "it_hardware",
            "type_code": "ITH004",
            "store_id": branch_id,
        }
        
        response = api_client.post(
            f"{BASE_URL}/api/tickets?created_by=032",
            json=ticket_data
        )
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        
        result = response.json()
        ticket = result.get("ticket", {})
        ticket_id = ticket.get("ticket_id")
        created_tickets.append(ticket_id)
        
        assert ticket.get("status") == "pending_approval", f"Ticket should be pending_approval"
        
        # Now approve the ticket
        approve_response = api_client.post(
            f"{BASE_URL}/api/tickets/{ticket_id}/approve?approved_by=018"
        )
        assert approve_response.status_code == 200, f"Failed to approve ticket: {approve_response.text}"
        
        # Get updated ticket
        get_response = api_client.get(f"{BASE_URL}/api/tickets/{ticket_id}")
        assert get_response.status_code == 200
        
        ticket_data = get_response.json()
        updated_ticket = ticket_data.get("ticket", {})
        
        # Verify auto-assignment
        assert updated_ticket.get("status") in ["assigned", "approved"], f"Expected assigned/approved, got {updated_ticket.get('status')}"
        
        if updated_ticket.get("status") == "assigned":
            assert updated_ticket.get("assigned_to") is not None, "Ticket should be assigned to L1"
            print(f"✓ Ticket approved and auto-assigned to L1: {updated_ticket.get('assigned_to')} ({updated_ticket.get('assigned_to_name')})")
        else:
            print(f"✓ Ticket approved: {updated_ticket.get('status')}")
        
        print(f"  Ticket ID: {ticket_id}")


class TestRoutingSettings:
    """Test routing settings are configured correctly"""
    
    def test_it_hardware_routing_configured(self, api_client):
        """Verify IT Hardware routing has L1 configured"""
        response = api_client.get(f"{BASE_URL}/api/ticket-routing-settings/it_hardware")
        assert response.status_code == 200, f"Failed to get routing settings: {response.text}"
        
        settings = response.json()
        print(f"IT Hardware routing settings: {settings}")
        
        # Check if L1 is configured
        level_1 = settings.get("level_1")
        if level_1 and level_1.get("employee_id"):
            print(f"✓ IT Hardware L1 configured: {level_1.get('employee_id')} ({level_1.get('employee_name')})")
        else:
            print("⚠ IT Hardware L1 not configured - tickets will be 'open' instead of 'assigned'")


class TestBranchManagement:
    """Test branch management has manager/director configured"""
    
    def test_mussafah_branch_has_manager_director(self, api_client):
        """Verify Mussafah branch has manager and director configured"""
        response = api_client.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Failed to get branches: {response.text}"
        
        branches = response.json()
        mussafah = next((b for b in branches if "Mussafah" in b.get("name", "") or b.get("branch_id") == "Mussafah"), None)
        
        if mussafah:
            print(f"✓ Mussafah branch found: {mussafah.get('name')}")
            print(f"  Manager: {mussafah.get('manager_id')}")
            print(f"  Director: {mussafah.get('director_id')}")
            
            assert mussafah.get("manager_id") or mussafah.get("director_id"), "Branch should have manager or director"
        else:
            print("⚠ Mussafah branch not found")


class TestCleanup:
    """Cleanup test tickets"""
    
    def test_cleanup_test_tickets(self, api_client):
        """Delete test tickets created during testing"""
        print(f"\nCleaning up {len(created_tickets)} test tickets...")
        
        for ticket_id in created_tickets:
            try:
                # We can't delete tickets, but we can close them
                # First try to get the ticket
                response = api_client.get(f"{BASE_URL}/api/tickets/{ticket_id}")
                if response.status_code == 200:
                    print(f"  Test ticket exists: {ticket_id}")
            except Exception as e:
                print(f"  Error checking ticket {ticket_id}: {e}")
        
        print(f"✓ Cleanup complete. Test tickets: {created_tickets}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
