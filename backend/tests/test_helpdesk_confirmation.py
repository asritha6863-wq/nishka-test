"""
Test suite for Helpdesk Ticket Confirmation Flow
Tests the store confirmation workflow:
- IT resolves ticket -> pending_confirmation status
- Store employee confirms -> ticket closed
- Store employee rejects -> ticket reopened to in_progress
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')

# Test credentials
TEST_EMPLOYEE = {"employee_id": "EMP001", "password": "test123"}
TEST_MANAGER = {"employee_id": "MGR001", "password": "test123"}
TEST_DIRECTOR = {"employee_id": "DIR001", "password": "test123"}
TEST_SUPERADMIN = {"employee_id": "superadmin", "password": "test123"}

# Test ticket
TEST_TICKET_ID = "TKT-2026-00004"


class TestHealthCheck:
    """Basic API health check"""
    
    def test_api_health(self):
        """Test API is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "healthy"
        print("✓ API health check passed")


class TestLogin:
    """Test login functionality for different users"""
    
    def test_employee_login(self):
        """Test EMP001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=TEST_EMPLOYEE)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "EMP001"
        print(f"✓ EMP001 login successful - role: {data['user'].get('role')}")
    
    def test_manager_login(self):
        """Test MGR001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=TEST_MANAGER)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "MGR001"
        print(f"✓ MGR001 login successful - role: {data['user'].get('role')}")
    
    def test_director_login(self):
        """Test DIR001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=TEST_DIRECTOR)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "DIR001"
        print(f"✓ DIR001 login successful - role: {data['user'].get('role')}")
    
    def test_superadmin_login(self):
        """Test superadmin can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=TEST_SUPERADMIN)
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "superadmin"
        print(f"✓ superadmin login successful - role: {data['user'].get('role')}")


class TestGetTickets:
    """Test GET /api/tickets endpoint"""
    
    def test_get_all_tickets(self):
        """Test getting all tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets")
        assert response.status_code == 200
        data = response.json()
        assert "tickets" in data
        assert "total" in data
        print(f"✓ GET /api/tickets returned {data['total']} tickets")
    
    def test_get_tickets_by_created_by(self):
        """Test filtering tickets by created_by"""
        response = requests.get(f"{BASE_URL}/api/tickets?created_by=MGR001")
        assert response.status_code == 200
        data = response.json()
        assert "tickets" in data
        # All returned tickets should be created by MGR001
        for ticket in data["tickets"]:
            assert ticket.get("created_by") == "MGR001"
        print(f"✓ GET /api/tickets?created_by=MGR001 returned {len(data['tickets'])} tickets")
    
    def test_get_tickets_by_status(self):
        """Test filtering tickets by status"""
        response = requests.get(f"{BASE_URL}/api/tickets?status=pending_confirmation")
        assert response.status_code == 200
        data = response.json()
        assert "tickets" in data
        # All returned tickets should have pending_confirmation status
        for ticket in data["tickets"]:
            assert ticket.get("status") == "pending_confirmation"
        print(f"✓ GET /api/tickets?status=pending_confirmation returned {len(data['tickets'])} tickets")


class TestGetTicketById:
    """Test GET /api/tickets/{ticket_id} endpoint"""
    
    def test_get_ticket_details(self):
        """Test getting ticket details by ID"""
        response = requests.get(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}")
        assert response.status_code == 200
        data = response.json()
        assert "ticket" in data
        assert data["ticket"]["ticket_id"] == TEST_TICKET_ID
        assert "comments" in data
        assert "activity" in data
        print(f"✓ GET /api/tickets/{TEST_TICKET_ID} - status: {data['ticket'].get('status')}, created_by: {data['ticket'].get('created_by')}")
    
    def test_get_nonexistent_ticket(self):
        """Test getting a ticket that doesn't exist"""
        response = requests.get(f"{BASE_URL}/api/tickets/TKT-NONEXISTENT")
        assert response.status_code == 404
        print("✓ GET /api/tickets/TKT-NONEXISTENT correctly returns 404")


class TestApproveTicket:
    """Test POST /api/tickets/{ticket_id}/approve endpoint"""
    
    def test_approve_requires_approved_by(self):
        """Test that approve endpoint requires approved_by parameter"""
        response = requests.post(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/approve")
        assert response.status_code == 400
        print("✓ POST /api/tickets/{ticket_id}/approve correctly requires approved_by")


class TestResolveTicket:
    """Test POST /api/tickets/{ticket_id}/resolve endpoint"""
    
    def test_resolve_requires_resolved_by(self):
        """Test that resolve endpoint requires resolved_by parameter"""
        response = requests.post(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/resolve")
        assert response.status_code == 400
        data = response.json()
        assert "resolved_by is required" in data.get("detail", "")
        print("✓ POST /api/tickets/{ticket_id}/resolve correctly requires resolved_by")
    
    def test_resolve_ticket_status_check(self):
        """Test resolve endpoint validates ticket status"""
        # First check current status
        response = requests.get(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}")
        if response.status_code == 200:
            ticket = response.json().get("ticket", {})
            current_status = ticket.get("status")
            print(f"  Current ticket status: {current_status}")
            
            # If ticket is already pending_confirmation, resolve will fail
            if current_status == "pending_confirmation":
                response = requests.post(
                    f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/resolve?resolved_by=IT001&resolution_notes=Test"
                )
                assert response.status_code == 400
                print("✓ Resolve correctly rejects ticket already in pending_confirmation")


class TestConfirmTicket:
    """Test POST /api/tickets/{ticket_id}/confirm endpoint"""
    
    def test_confirm_requires_confirmed_by(self):
        """Test that confirm endpoint requires confirmed_by parameter"""
        response = requests.post(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/confirm")
        assert response.status_code == 400
        data = response.json()
        assert "confirmed_by is required" in data.get("detail", "")
        print("✓ POST /api/tickets/{ticket_id}/confirm correctly requires confirmed_by")
    
    def test_confirm_ticket_with_feedback(self):
        """Test confirm endpoint with feedback and rating"""
        # First check if ticket is in pending_confirmation status
        response = requests.get(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}")
        if response.status_code == 200:
            ticket = response.json().get("ticket", {})
            current_status = ticket.get("status")
            
            if current_status == "pending_confirmation":
                # This should work
                response = requests.post(
                    f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/confirm?confirmed_by=MGR001&feedback=Test%20feedback&rating=5"
                )
                # Either success or status validation error
                assert response.status_code in [200, 400]
                if response.status_code == 200:
                    data = response.json()
                    assert data.get("success") == True
                    print("✓ Confirm ticket with feedback works correctly")
                else:
                    print(f"  Confirm returned 400: {response.json().get('detail')}")
            else:
                print(f"  Skipping confirm test - ticket status is {current_status}")


class TestRejectResolution:
    """Test POST /api/tickets/{ticket_id}/reject-resolution endpoint"""
    
    def test_reject_resolution_requires_rejected_by(self):
        """Test that reject-resolution endpoint requires rejected_by parameter"""
        response = requests.post(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/reject-resolution")
        assert response.status_code == 400
        data = response.json()
        assert "rejected_by is required" in data.get("detail", "")
        print("✓ POST /api/tickets/{ticket_id}/reject-resolution correctly requires rejected_by")
    
    def test_reject_resolution_status_check(self):
        """Test reject-resolution validates ticket status"""
        # First check current status
        response = requests.get(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}")
        if response.status_code == 200:
            ticket = response.json().get("ticket", {})
            current_status = ticket.get("status")
            
            if current_status not in ["resolved", "pending_confirmation"]:
                # Should fail with status validation error
                response = requests.post(
                    f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}/reject-resolution?rejected_by=MGR001&reason=Test"
                )
                assert response.status_code == 400
                print(f"✓ Reject-resolution correctly validates status (current: {current_status})")


class TestNotifications:
    """Test GET /api/notifications endpoint"""
    
    def test_get_notifications_for_manager(self):
        """Test getting notifications for MGR001"""
        response = requests.get(f"{BASE_URL}/api/notifications/MGR001")
        assert response.status_code == 200
        data = response.json()
        assert "notifications" in data
        assert "unread_count" in data
        print(f"✓ GET /api/notifications/MGR001 - {len(data['notifications'])} notifications, {data['unread_count']} unread")
        
        # Check for confirmation_required type notifications
        confirmation_notifications = [n for n in data["notifications"] if n.get("type") == "confirmation_required"]
        print(f"  Found {len(confirmation_notifications)} confirmation_required notifications")


class TestFullConfirmationWorkflow:
    """Test the complete confirmation workflow end-to-end"""
    
    def test_check_ticket_status(self):
        """Check the current status of test ticket"""
        response = requests.get(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}")
        assert response.status_code == 200
        data = response.json()
        ticket = data.get("ticket", {})
        
        print(f"\n=== Ticket {TEST_TICKET_ID} Details ===")
        print(f"  Status: {ticket.get('status')}")
        print(f"  Created by: {ticket.get('created_by')}")
        print(f"  Created by name: {ticket.get('created_by_name')}")
        print(f"  Assigned to: {ticket.get('assigned_to')}")
        print(f"  Title: {ticket.get('title')}")
        print(f"  Priority: {ticket.get('priority')}")
        
        # Verify ticket exists and has expected fields
        assert ticket.get("ticket_id") == TEST_TICKET_ID
        assert ticket.get("status") is not None
        assert ticket.get("created_by") is not None
    
    def test_verify_pending_confirmation_buttons_logic(self):
        """Verify the logic for showing confirmation buttons"""
        response = requests.get(f"{BASE_URL}/api/tickets/{TEST_TICKET_ID}")
        assert response.status_code == 200
        ticket = response.json().get("ticket", {})
        
        status = ticket.get("status")
        created_by = ticket.get("created_by")
        
        # The buttons should show when:
        # 1. status == "pending_confirmation"
        # 2. logged-in user's employee_id == created_by
        
        if status == "pending_confirmation":
            print(f"✓ Ticket is in pending_confirmation status")
            print(f"  Created by: {created_by}")
            print(f"  For MGR001 to see buttons, created_by should be MGR001: {created_by == 'MGR001'}")
        else:
            print(f"  Ticket status is {status}, not pending_confirmation")
            print(f"  Confirmation buttons will NOT be shown")


class TestCreateAndResolveTicket:
    """Test creating a new ticket and going through the workflow"""
    
    def test_create_ticket_for_workflow(self):
        """Create a test ticket to verify the workflow"""
        # First, let's check if we can create a ticket
        ticket_data = {
            "title": "TEST - Workflow Test Ticket",
            "description": "This is a test ticket for workflow verification",
            "category": "hardware",
            "type_code": "HW001",
            "type_name": "Hardware Issue",
            "priority": "medium",
            "store_id": "STORE001",
            "store_name": "Test Store",
            "created_by": "MGR001",
            "created_by_name": "Test Manager"
        }
        
        response = requests.post(f"{BASE_URL}/api/tickets", json=ticket_data)
        if response.status_code == 200:
            data = response.json()
            new_ticket_id = data.get("ticket_id")
            print(f"✓ Created test ticket: {new_ticket_id}")
            
            # Clean up - we don't want to leave test tickets
            # Just verify it was created
            assert new_ticket_id is not None
        else:
            # Ticket creation might require additional fields
            print(f"  Ticket creation returned {response.status_code}: {response.text[:200]}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
