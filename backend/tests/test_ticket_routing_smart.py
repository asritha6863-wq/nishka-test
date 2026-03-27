"""
Test Smart Ticket Routing Logic
================================
Tests the new ticket routing rules:
1. Store staff tickets → pending_approval, pending_approval_by = branch manager/director
2. Manager/Director tickets → assigned directly to routing Level 1
3. HO staff tickets → pending_approval, pending_approval_by = HOD (manager/director in same dept at HO)
4. Ticket approval → auto-assigns to routing Level 1 from settings

Test Users:
- 032: Store staff (Mussafah branch) - should need manager approval (018)
- 018: Store manager (Mussafah branch) - should skip approval, assign to L1 (045)
- 057: Store director (Mussafah branch) - should skip approval, assign to L1 (045)
- 036: HO staff (Finance & Accounts dept) - should need HOD approval (107)

Routing Settings for it_hardware:
- Level 1: 045 (AJNAS)
- Level 2: 006 (VIBIN)
"""

import pytest
import requests
import os
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestSmartTicketRouting:
    """Test smart ticket routing based on creator role and location"""
    
    created_ticket_ids = []  # Track tickets for cleanup
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup and teardown for each test"""
        yield
        # Cleanup created tickets after each test class
    
    @classmethod
    def teardown_class(cls):
        """Cleanup all test tickets after tests complete"""
        for ticket_id in cls.created_ticket_ids:
            try:
                # Delete ticket (if endpoint exists) or just leave them
                pass
            except:
                pass
    
    def create_test_ticket(self, created_by: str, category: str = "it_hardware", type_code: str = "ITH001"):
        """Helper to create a test ticket"""
        payload = {
            "title": f"TEST_ROUTING_{created_by}_{int(time.time())}",
            "description": "Test ticket for routing verification",
            "category": category,
            "type_code": type_code,
            "store_id": "Mussafah",
            "priority": "medium"
        }
        response = requests.post(
            f"{BASE_URL}/api/tickets?created_by={created_by}",
            json=payload
        )
        return response
    
    # ==================== STORE STAFF ROUTING TESTS ====================
    
    def test_store_staff_ticket_needs_manager_approval(self):
        """Store staff (032, Mussafah) creates ticket → status=pending_approval, pending_approval_by=018 (manager)"""
        response = self.create_test_ticket(created_by="032")
        
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        data = response.json()
        
        assert data.get("success") == True, "Ticket creation should succeed"
        ticket = data.get("ticket", {})
        
        # Track for cleanup
        self.created_ticket_ids.append(ticket.get("ticket_id"))
        
        # Verify routing
        assert ticket.get("status") == "pending_approval", f"Expected pending_approval, got {ticket.get('status')}"
        assert ticket.get("pending_approval_by") == "018", f"Expected pending_approval_by=018, got {ticket.get('pending_approval_by')}"
        assert ticket.get("pending_approval_by_name") == "YAKOOB KOPPAN", f"Expected manager name, got {ticket.get('pending_approval_by_name')}"
        assert ticket.get("assigned_to") is None, "Should not be assigned yet"
        
        print(f"✓ Store staff ticket created with pending_approval, approver: {ticket.get('pending_approval_by_name')}")
    
    # ==================== MANAGER ROUTING TESTS ====================
    
    def test_manager_ticket_skips_approval_assigns_to_l1(self):
        """Manager (018, Mussafah) creates ticket → status=assigned, assigned_to=045 (L1)"""
        response = self.create_test_ticket(created_by="018")
        
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        data = response.json()
        
        assert data.get("success") == True, "Ticket creation should succeed"
        ticket = data.get("ticket", {})
        
        # Track for cleanup
        self.created_ticket_ids.append(ticket.get("ticket_id"))
        
        # Verify routing - manager skips approval
        assert ticket.get("status") == "assigned", f"Expected assigned, got {ticket.get('status')}"
        assert ticket.get("pending_approval_by") is None, "Manager tickets should not need approval"
        assert ticket.get("assigned_to") == "045", f"Expected assigned_to=045, got {ticket.get('assigned_to')}"
        assert ticket.get("assigned_to_name") == "AJNAS", f"Expected AJNAS, got {ticket.get('assigned_to_name')}"
        
        print(f"✓ Manager ticket created with status=assigned, assigned_to: {ticket.get('assigned_to_name')}")
    
    # ==================== DIRECTOR ROUTING TESTS ====================
    
    def test_director_ticket_skips_approval_assigns_to_l1(self):
        """Director (057, Mussafah) creates ticket → status=assigned, assigned_to=045 (L1)"""
        response = self.create_test_ticket(created_by="057")
        
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        data = response.json()
        
        assert data.get("success") == True, "Ticket creation should succeed"
        ticket = data.get("ticket", {})
        
        # Track for cleanup
        self.created_ticket_ids.append(ticket.get("ticket_id"))
        
        # Verify routing - director skips approval
        assert ticket.get("status") == "assigned", f"Expected assigned, got {ticket.get('status')}"
        assert ticket.get("pending_approval_by") is None, "Director tickets should not need approval"
        assert ticket.get("assigned_to") == "045", f"Expected assigned_to=045, got {ticket.get('assigned_to')}"
        assert ticket.get("assigned_to_name") == "AJNAS", f"Expected AJNAS, got {ticket.get('assigned_to_name')}"
        
        print(f"✓ Director ticket created with status=assigned, assigned_to: {ticket.get('assigned_to_name')}")
    
    # ==================== HO STAFF ROUTING TESTS ====================
    
    def test_ho_staff_ticket_needs_hod_approval(self):
        """HO staff (036, Finance & Accounts) creates ticket → status=pending_approval, pending_approval_by=107 (Finance director)"""
        # Create ticket with HO store
        payload = {
            "title": f"TEST_HO_ROUTING_{int(time.time())}",
            "description": "Test ticket for HO staff routing verification",
            "category": "it_hardware",
            "type_code": "ITH001",
            "store_id": "HO",
            "priority": "medium"
        }
        response = requests.post(
            f"{BASE_URL}/api/tickets?created_by=036",
            json=payload
        )
        
        assert response.status_code == 200, f"Failed to create ticket: {response.text}"
        data = response.json()
        
        assert data.get("success") == True, "Ticket creation should succeed"
        ticket = data.get("ticket", {})
        
        # Track for cleanup
        self.created_ticket_ids.append(ticket.get("ticket_id"))
        
        # Verify routing - HO staff needs HOD approval
        assert ticket.get("status") == "pending_approval", f"Expected pending_approval, got {ticket.get('status')}"
        assert ticket.get("pending_approval_by") == "107", f"Expected pending_approval_by=107 (Finance HOD), got {ticket.get('pending_approval_by')}"
        assert ticket.get("pending_approval_by_name") == "THARIQUE PONNAMBATH MADOLIL", f"Expected Finance HOD name, got {ticket.get('pending_approval_by_name')}"
        assert ticket.get("assigned_to") is None, "Should not be assigned yet"
        
        print(f"✓ HO staff ticket created with pending_approval, approver: {ticket.get('pending_approval_by_name')}")
    
    # ==================== TICKET APPROVAL AUTO-ASSIGN TESTS ====================
    
    def test_approval_auto_assigns_to_routing_l1(self):
        """Approving a pending_approval ticket auto-assigns to routing Level 1"""
        # First create a ticket that needs approval (store staff)
        create_response = self.create_test_ticket(created_by="032")
        assert create_response.status_code == 200, f"Failed to create ticket: {create_response.text}"
        
        ticket = create_response.json().get("ticket", {})
        ticket_id = ticket.get("ticket_id")
        self.created_ticket_ids.append(ticket_id)
        
        # Verify it's pending approval
        assert ticket.get("status") == "pending_approval", "Ticket should be pending approval"
        
        # Now approve the ticket (as manager 018)
        approve_response = requests.post(
            f"{BASE_URL}/api/tickets/{ticket_id}/approve?approved_by=018"
        )
        
        assert approve_response.status_code == 200, f"Failed to approve ticket: {approve_response.text}"
        approve_data = approve_response.json()
        
        assert approve_data.get("success") == True, "Approval should succeed"
        
        # Fetch the ticket to verify auto-assignment
        get_response = requests.get(f"{BASE_URL}/api/tickets/{ticket_id}")
        assert get_response.status_code == 200, f"Failed to get ticket: {get_response.text}"
        
        updated_ticket = get_response.json().get("ticket", {})
        
        # Verify auto-assignment to L1
        assert updated_ticket.get("status") == "assigned", f"Expected assigned after approval, got {updated_ticket.get('status')}"
        assert updated_ticket.get("assigned_to") == "045", f"Expected assigned_to=045 (L1), got {updated_ticket.get('assigned_to')}"
        assert updated_ticket.get("assigned_to_name") == "AJNAS", f"Expected AJNAS, got {updated_ticket.get('assigned_to_name')}"
        assert updated_ticket.get("approved_by") == "018", f"Expected approved_by=018, got {updated_ticket.get('approved_by')}"
        
        print(f"✓ Ticket approved and auto-assigned to L1: {updated_ticket.get('assigned_to_name')}")


class TestTeamVisibility:
    """Test team visibility for managers and directors"""
    
    def test_manager_sees_branch_employees(self):
        """Manager 018 (Mussafah) should see all Mussafah branch employees in Team tab"""
        # Get all users
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Failed to get users: {response.text}"
        
        all_users = response.json()
        
        # Filter for Mussafah branch (simulating what frontend does for manager)
        mussafah_users = [u for u in all_users if u.get("branch_id") == "Mussafah" and u.get("employee_id") != "018"]
        
        # Should include staff and director
        employee_ids = [u.get("employee_id") for u in mussafah_users]
        
        # Verify 032 (staff) is in the list
        assert "032" in employee_ids, "Manager should see staff 032 in their team"
        
        # Verify 057 (director) is in the list
        assert "057" in employee_ids, "Manager should see director 057 in their team"
        
        print(f"✓ Manager 018 can see {len(mussafah_users)} Mussafah branch employees")
        print(f"  Includes: {', '.join(employee_ids[:5])}...")
    
    def test_director_sees_all_branch_employees(self):
        """Director 057 (Mussafah) should see ALL Mussafah branch employees (including manager 018)"""
        # Get all users
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Failed to get users: {response.text}"
        
        all_users = response.json()
        
        # Filter for Mussafah branch (simulating what frontend does for director)
        # Director should see by branch_id, not department
        mussafah_users = [u for u in all_users if u.get("branch_id") == "Mussafah" and u.get("employee_id") != "057"]
        
        employee_ids = [u.get("employee_id") for u in mussafah_users]
        
        # Verify 018 (manager) is in the list
        assert "018" in employee_ids, "Director should see manager 018 in their team"
        
        # Verify 032 (staff) is in the list
        assert "032" in employee_ids, "Director should see staff 032 in their team"
        
        print(f"✓ Director 057 can see {len(mussafah_users)} Mussafah branch employees")
        print(f"  Includes manager 018: {'018' in employee_ids}")
        print(f"  Employee IDs: {', '.join(employee_ids[:5])}...")


class TestRoutingSettingsVerification:
    """Verify routing settings are correctly configured"""
    
    def test_it_hardware_routing_settings(self):
        """Verify it_hardware routing has L1=045 (AJNAS)"""
        response = requests.get(f"{BASE_URL}/api/ticket-routing-settings/it_hardware")
        assert response.status_code == 200, f"Failed to get routing settings: {response.text}"
        
        settings = response.json()
        
        assert settings.get("level_1") is not None, "Level 1 should be configured"
        assert settings["level_1"].get("employee_id") == "045", f"L1 should be 045, got {settings['level_1'].get('employee_id')}"
        assert settings["level_1"].get("employee_name") == "AJNAS", f"L1 name should be AJNAS"
        
        print(f"✓ it_hardware routing: L1={settings['level_1'].get('employee_name')} ({settings['level_1'].get('employee_id')})")
    
    def test_branch_has_manager_and_director(self):
        """Verify Mussafah branch has manager_id=018 and director_id=057"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Failed to get branches: {response.text}"
        
        branches = response.json()
        mussafah = next((b for b in branches if b.get("branch_id") == "Mussafah"), None)
        
        assert mussafah is not None, "Mussafah branch should exist"
        assert mussafah.get("manager_id") == "018", f"Mussafah manager should be 018, got {mussafah.get('manager_id')}"
        assert mussafah.get("director_id") == "057", f"Mussafah director should be 057, got {mussafah.get('director_id')}"
        
        print(f"✓ Mussafah branch: manager={mussafah.get('manager_id')}, director={mussafah.get('director_id')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
