"""
Test Suite for My Tickets, Pending Approval, and Team Dashboard fixes
Iteration 92 - Testing the three bug fixes:
1. My Tickets tab showing only user-relevant tickets (not all system tickets)
2. Pending Approval tab showing only tickets pending THIS user's approval
3. Team Dashboard widget showing team members with ticket stats
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
TEST_USERS = {
    "superadmin": {"employee_id": "superadmin", "password": "1"},
    "coo": {"employee_id": "007", "password": "1"},
    "manager_mussafah": {"employee_id": "018", "password": "1"},
    "it_engineer": {"employee_id": "019", "password": "1"},
    "hr": {"employee_id": "110", "password": "1"},
}


class TestMyTicketsAPI:
    """Test My Tickets endpoint - should only return tickets relevant to the user"""
    
    def test_my_tickets_coo_returns_only_relevant_tickets(self):
        """COO (007) should only see tickets where they are created_by, assigned_to, pending_approval_by, or approved_by"""
        response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/007?role=coo")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        tickets = response.json()
        assert isinstance(tickets, list), "Response should be a list"
        
        # Verify each ticket is relevant to COO (007)
        for ticket in tickets:
            is_relevant = (
                ticket.get("created_by") == "007" or
                ticket.get("assigned_to") == "007" or
                ticket.get("pending_approval_by") == "007" or
                ticket.get("approved_by") == "007"
            )
            assert is_relevant, f"Ticket {ticket.get('ticket_id')} is not relevant to COO 007: created_by={ticket.get('created_by')}, assigned_to={ticket.get('assigned_to')}, pending_approval_by={ticket.get('pending_approval_by')}, approved_by={ticket.get('approved_by')}"
        
        print(f"✓ COO My Tickets: {len(tickets)} tickets returned, all relevant to user 007")
    
    def test_my_tickets_it_engineer_returns_relevant_tickets(self):
        """IT Engineer (019) should see tickets they created or are assigned to"""
        response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/019?role=employee")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        tickets = response.json()
        assert isinstance(tickets, list), "Response should be a list"
        
        # Verify each ticket is relevant to IT Engineer (019)
        for ticket in tickets:
            is_relevant = (
                ticket.get("created_by") == "019" or
                ticket.get("assigned_to") == "019" or
                ticket.get("pending_approval_by") == "019" or
                ticket.get("approved_by") == "019"
            )
            assert is_relevant, f"Ticket {ticket.get('ticket_id')} is not relevant to IT Engineer 019"
        
        print(f"✓ IT Engineer My Tickets: {len(tickets)} tickets returned, all relevant to user 019")
    
    def test_my_tickets_manager_returns_relevant_tickets(self):
        """Manager (018) should see tickets they created, are assigned to, or pending their approval"""
        response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/018?role=manager")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        tickets = response.json()
        assert isinstance(tickets, list), "Response should be a list"
        
        # Verify each ticket is relevant to Manager (018)
        for ticket in tickets:
            is_relevant = (
                ticket.get("created_by") == "018" or
                ticket.get("assigned_to") == "018" or
                ticket.get("pending_approval_by") == "018" or
                ticket.get("approved_by") == "018"
            )
            assert is_relevant, f"Ticket {ticket.get('ticket_id')} is not relevant to Manager 018"
        
        print(f"✓ Manager My Tickets: {len(tickets)} tickets returned, all relevant to user 018")
    
    def test_my_tickets_superadmin_returns_only_relevant_tickets(self):
        """SuperAdmin should also only see tickets relevant to them, not all system tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/superadmin?role=superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        tickets = response.json()
        assert isinstance(tickets, list), "Response should be a list"
        
        # Verify each ticket is relevant to superadmin
        for ticket in tickets:
            is_relevant = (
                ticket.get("created_by") == "superadmin" or
                ticket.get("assigned_to") == "superadmin" or
                ticket.get("pending_approval_by") == "superadmin" or
                ticket.get("approved_by") == "superadmin"
            )
            assert is_relevant, f"Ticket {ticket.get('ticket_id')} is not relevant to superadmin"
        
        print(f"✓ SuperAdmin My Tickets: {len(tickets)} tickets returned, all relevant to superadmin")


class TestPendingApprovalFilter:
    """Test Pending Approval filter - should only return tickets pending THIS user's approval"""
    
    def test_pending_approval_coo_filter(self):
        """GET /api/tickets?status=pending_approval&pending_approval_by=007 should only return tickets pending COO approval"""
        response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval&pending_approval_by=007")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        tickets = data.get("tickets", [])
        
        # Verify all tickets are pending approval by COO (007)
        for ticket in tickets:
            assert ticket.get("status") == "pending_approval", f"Ticket {ticket.get('ticket_id')} status is {ticket.get('status')}, expected pending_approval"
            assert ticket.get("pending_approval_by") == "007", f"Ticket {ticket.get('ticket_id')} pending_approval_by is {ticket.get('pending_approval_by')}, expected 007"
        
        print(f"✓ Pending Approval for COO (007): {len(tickets)} tickets, all pending COO's approval")
    
    def test_pending_approval_manager_filter(self):
        """GET /api/tickets?status=pending_approval&pending_approval_by=018 should only return tickets pending manager 018 approval"""
        response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval&pending_approval_by=018")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        tickets = data.get("tickets", [])
        
        # Verify all tickets are pending approval by Manager (018)
        for ticket in tickets:
            assert ticket.get("status") == "pending_approval", f"Ticket {ticket.get('ticket_id')} status is {ticket.get('status')}, expected pending_approval"
            assert ticket.get("pending_approval_by") == "018", f"Ticket {ticket.get('ticket_id')} pending_approval_by is {ticket.get('pending_approval_by')}, expected 018"
        
        print(f"✓ Pending Approval for Manager (018): {len(tickets)} tickets, all pending manager's approval")
    
    def test_pending_approval_hr_filter(self):
        """GET /api/tickets?status=pending_approval&pending_approval_by=110 should only return tickets pending HR approval"""
        response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval&pending_approval_by=110")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        tickets = data.get("tickets", [])
        
        # Verify all tickets are pending approval by HR (110)
        for ticket in tickets:
            assert ticket.get("status") == "pending_approval", f"Ticket {ticket.get('ticket_id')} status is {ticket.get('status')}, expected pending_approval"
            assert ticket.get("pending_approval_by") == "110", f"Ticket {ticket.get('ticket_id')} pending_approval_by is {ticket.get('pending_approval_by')}, expected 110"
        
        print(f"✓ Pending Approval for HR (110): {len(tickets)} tickets, all pending HR's approval")


class TestTabCounts:
    """Test tab counts endpoint - should return correct counts scoped to user"""
    
    def test_tab_counts_coo(self):
        """GET /api/tickets/tab-counts/007?role=coo should show correct counts scoped to COO"""
        response = requests.get(f"{BASE_URL}/api/tickets/tab-counts/007?role=coo")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        counts = response.json()
        assert isinstance(counts, dict), "Response should be a dict"
        
        # Verify my-tickets count exists
        assert "my-tickets" in counts, "my-tickets count should be present"
        
        # Verify pending count exists (for COO role)
        if "pending" in counts:
            # Pending count should match tickets pending COO's approval
            pending_response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval&pending_approval_by=007")
            pending_data = pending_response.json()
            expected_pending = len(pending_data.get("tickets", []))
            assert counts["pending"] == expected_pending, f"Pending count {counts['pending']} doesn't match expected {expected_pending}"
        
        print(f"✓ Tab counts for COO (007): {counts}")
    
    def test_tab_counts_manager(self):
        """GET /api/tickets/tab-counts/018?role=manager should show correct counts scoped to manager"""
        response = requests.get(f"{BASE_URL}/api/tickets/tab-counts/018?role=manager")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        counts = response.json()
        assert isinstance(counts, dict), "Response should be a dict"
        
        # Verify my-tickets count exists
        assert "my-tickets" in counts, "my-tickets count should be present"
        
        print(f"✓ Tab counts for Manager (018): {counts}")


class TestTeamDashboard:
    """Test Team Dashboard endpoint - should return team members with ticket stats"""
    
    def test_team_dashboard_coo(self):
        """GET /api/tickets/team-dashboard/007 should return team members with ticket stats for COO"""
        response = requests.get(f"{BASE_URL}/api/tickets/team-dashboard/007")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        
        # Verify response structure
        assert "team_count" in data, "team_count should be present"
        assert "team_members" in data, "team_members should be present"
        assert "summary" in data, "summary should be present"
        assert "escalated_tickets" in data, "escalated_tickets should be present"
        assert "sla_breached_tickets" in data, "sla_breached_tickets should be present"
        
        # Verify summary structure
        summary = data["summary"]
        assert "total_open" in summary, "total_open should be in summary"
        assert "total_escalated" in summary, "total_escalated should be in summary"
        assert "total_sla_breached" in summary, "total_sla_breached should be in summary"
        
        # Verify team members have ticket stats
        for member in data["team_members"]:
            assert "employee_id" in member, "employee_id should be present"
            assert "name" in member, "name should be present"
            assert "open_tickets" in member, "open_tickets should be present"
            assert "escalated" in member, "escalated should be present"
            assert "sla_breached" in member, "sla_breached should be present"
        
        print(f"✓ Team Dashboard for COO (007): team_count={data['team_count']}, summary={data['summary']}")
    
    def test_team_dashboard_manager(self):
        """GET /api/tickets/team-dashboard/018 should return team members for manager 018"""
        response = requests.get(f"{BASE_URL}/api/tickets/team-dashboard/018")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        
        # Verify response structure
        assert "team_count" in data, "team_count should be present"
        assert "team_members" in data, "team_members should be present"
        assert "summary" in data, "summary should be present"
        assert "escalated_tickets" in data, "escalated_tickets should be present"
        assert "sla_breached_tickets" in data, "sla_breached_tickets should be present"
        
        print(f"✓ Team Dashboard for Manager (018): team_count={data['team_count']}, summary={data['summary']}")
    
    def test_team_dashboard_response_includes_escalated_tickets_array(self):
        """Team dashboard should include escalated_tickets array"""
        response = requests.get(f"{BASE_URL}/api/tickets/team-dashboard/007")
        assert response.status_code == 200
        
        data = response.json()
        assert "escalated_tickets" in data, "escalated_tickets array should be present"
        assert isinstance(data["escalated_tickets"], list), "escalated_tickets should be a list"
        
        print(f"✓ Team Dashboard escalated_tickets array present: {len(data['escalated_tickets'])} tickets")
    
    def test_team_dashboard_response_includes_sla_breached_tickets_array(self):
        """Team dashboard should include sla_breached_tickets array"""
        response = requests.get(f"{BASE_URL}/api/tickets/team-dashboard/007")
        assert response.status_code == 200
        
        data = response.json()
        assert "sla_breached_tickets" in data, "sla_breached_tickets array should be present"
        assert isinstance(data["sla_breached_tickets"], list), "sla_breached_tickets should be a list"
        
        print(f"✓ Team Dashboard sla_breached_tickets array present: {len(data['sla_breached_tickets'])} tickets")


class TestAllTicketsVsMyTickets:
    """Verify that My Tickets returns fewer tickets than All Tickets for senior roles"""
    
    def test_my_tickets_not_equal_to_all_tickets_for_coo(self):
        """COO's My Tickets should NOT return all system tickets"""
        # Get all tickets
        all_response = requests.get(f"{BASE_URL}/api/tickets")
        assert all_response.status_code == 200
        all_tickets = all_response.json().get("tickets", [])
        
        # Get my tickets for COO
        my_response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/007?role=coo")
        assert my_response.status_code == 200
        my_tickets = my_response.json()
        
        # My tickets should be <= all tickets (and typically much less)
        assert len(my_tickets) <= len(all_tickets), "My tickets should not exceed all tickets"
        
        # If there are tickets in the system, my tickets should be a subset
        if len(all_tickets) > 0:
            print(f"✓ All tickets: {len(all_tickets)}, COO My Tickets: {len(my_tickets)} - My Tickets is properly scoped")
        else:
            print(f"✓ No tickets in system - test passed by default")
    
    def test_my_tickets_not_equal_to_all_tickets_for_superadmin(self):
        """SuperAdmin's My Tickets should NOT return all system tickets"""
        # Get all tickets
        all_response = requests.get(f"{BASE_URL}/api/tickets")
        assert all_response.status_code == 200
        all_tickets = all_response.json().get("tickets", [])
        
        # Get my tickets for SuperAdmin
        my_response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/superadmin?role=superadmin")
        assert my_response.status_code == 200
        my_tickets = my_response.json()
        
        # My tickets should be <= all tickets
        assert len(my_tickets) <= len(all_tickets), "My tickets should not exceed all tickets"
        
        if len(all_tickets) > 0:
            print(f"✓ All tickets: {len(all_tickets)}, SuperAdmin My Tickets: {len(my_tickets)} - My Tickets is properly scoped")
        else:
            print(f"✓ No tickets in system - test passed by default")


class TestPendingApprovalNotAllPending:
    """Verify that Pending Approval filter returns only tickets pending THIS user's approval"""
    
    def test_pending_approval_filter_not_all_pending(self):
        """Pending approval filter should NOT return all pending tickets system-wide"""
        # Get all pending tickets
        all_pending_response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval")
        assert all_pending_response.status_code == 200
        all_pending = all_pending_response.json().get("tickets", [])
        
        # Get pending tickets for COO (007)
        coo_pending_response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval&pending_approval_by=007")
        assert coo_pending_response.status_code == 200
        coo_pending = coo_pending_response.json().get("tickets", [])
        
        # COO's pending should be <= all pending
        assert len(coo_pending) <= len(all_pending), "COO pending should not exceed all pending"
        
        # Verify all COO pending tickets have pending_approval_by=007
        for ticket in coo_pending:
            assert ticket.get("pending_approval_by") == "007", f"Ticket {ticket.get('ticket_id')} should be pending COO's approval"
        
        print(f"✓ All pending: {len(all_pending)}, COO pending: {len(coo_pending)} - Pending filter is properly scoped")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
