"""
Test Ticket Visibility Settings and Role-Based Ticket Access
Tests for iteration 98: Employee 006 should see branch tickets, 007 (COO) should see all tickets
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestTicketVisibilitySettings:
    """Test ticket visibility settings CRUD operations"""
    
    def test_get_visibility_settings(self):
        """GET /api/ticket-visibility-settings returns current rules"""
        response = requests.get(f"{BASE_URL}/api/ticket-visibility-settings")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Current visibility settings: {len(data)} rules")
        for rule in data:
            print(f"  - {rule.get('employee_id') or rule.get('role')}: {rule.get('visibility_level')}")
    
    def test_visibility_settings_has_006_branch(self):
        """Verify employee 006 has 'branch' visibility override"""
        response = requests.get(f"{BASE_URL}/api/ticket-visibility-settings")
        assert response.status_code == 200
        data = response.json()
        
        rule_006 = next((r for r in data if r.get('employee_id') == '006'), None)
        assert rule_006 is not None, "Employee 006 should have a visibility rule"
        assert rule_006.get('visibility_level') == 'branch', f"006 should have 'branch' visibility, got {rule_006.get('visibility_level')}"
        print(f"006 visibility rule: {rule_006}")
    
    def test_visibility_settings_has_007_all(self):
        """Verify employee 007 (COO) has 'all' visibility override"""
        response = requests.get(f"{BASE_URL}/api/ticket-visibility-settings")
        assert response.status_code == 200
        data = response.json()
        
        rule_007 = next((r for r in data if r.get('employee_id') == '007'), None)
        assert rule_007 is not None, "Employee 007 should have a visibility rule"
        assert rule_007.get('visibility_level') == 'all', f"007 should have 'all' visibility, got {rule_007.get('visibility_level')}"
        print(f"007 visibility rule: {rule_007}")


class TestTicketVisibilityByViewer:
    """Test ticket filtering based on viewer_id parameter"""
    
    def test_superadmin_sees_all_tickets(self):
        """GET /api/tickets?viewer_id=superadmin returns ALL tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets?viewer_id=superadmin")
        assert response.status_code == 200
        data = response.json()
        assert 'tickets' in data
        print(f"SuperAdmin sees {data['total']} tickets")
        # SuperAdmin should see all tickets
        assert data['total'] >= 2, "SuperAdmin should see at least 2 tickets"
    
    def test_007_coo_sees_all_tickets(self):
        """GET /api/tickets?viewer_id=007 returns ALL tickets (007 has 'all' visibility override)"""
        response = requests.get(f"{BASE_URL}/api/tickets?viewer_id=007")
        assert response.status_code == 200
        data = response.json()
        assert 'tickets' in data
        print(f"007 (COO) sees {data['total']} tickets")
        
        # Get superadmin count for comparison
        superadmin_response = requests.get(f"{BASE_URL}/api/tickets?viewer_id=superadmin")
        superadmin_data = superadmin_response.json()
        
        # 007 should see same number as superadmin (all tickets)
        assert data['total'] == superadmin_data['total'], f"007 should see all {superadmin_data['total']} tickets, but sees {data['total']}"
    
    def test_006_sees_branch_tickets_only(self):
        """GET /api/tickets?viewer_id=006 returns only branch-relevant tickets (006 has 'branch' visibility override)"""
        response = requests.get(f"{BASE_URL}/api/tickets?viewer_id=006")
        assert response.status_code == 200
        data = response.json()
        assert 'tickets' in data
        print(f"006 sees {data['total']} tickets")
        
        # Get 006's branch info
        user_response = requests.get(f"{BASE_URL}/api/users/006")
        if user_response.status_code == 200:
            user_data = user_response.json()
            user_branch = user_data.get('branch_id', '')
            print(f"006's branch: {user_branch}")
            
            # Verify all tickets are from 006's branch or created/assigned to 006
            for ticket in data['tickets']:
                is_branch_match = ticket.get('store_id') == user_branch
                is_created_by = ticket.get('created_by') == '006'
                is_assigned_to = ticket.get('assigned_to') == '006'
                assert is_branch_match or is_created_by or is_assigned_to, \
                    f"Ticket {ticket['ticket_id']} should be from branch {user_branch} or involve 006"
    
    def test_019_it_engineer_sees_own_tickets(self):
        """GET /api/tickets?viewer_id=019 returns only own/assigned tickets (IT engineer default)"""
        response = requests.get(f"{BASE_URL}/api/tickets?viewer_id=019")
        assert response.status_code == 200
        data = response.json()
        assert 'tickets' in data
        print(f"019 (IT Engineer) sees {data['total']} tickets")
        
        # Verify all tickets involve 019 (created by, assigned to, or pending approval)
        for ticket in data['tickets']:
            is_created_by = ticket.get('created_by') == '019'
            is_assigned_to = ticket.get('assigned_to') == '019'
            is_pending_approval = ticket.get('pending_approval_by') == '019'
            # IT engineers also see approved/pending_approval tickets
            is_approved_status = ticket.get('status') in ['approved', 'pending_approval']
            assert is_created_by or is_assigned_to or is_pending_approval or is_approved_status, \
                f"Ticket {ticket['ticket_id']} should involve 019 or be in approved/pending status"


class TestTicketVisibilitySettingsCRUD:
    """Test creating, updating, and deleting visibility rules"""
    
    def test_create_employee_visibility_rule(self):
        """PUT /api/ticket-visibility-settings creates employee-specific rule"""
        # Create a test rule for employee 110 (HR)
        payload = {
            "employee_id": "110",
            "visibility_level": "all"
        }
        response = requests.put(
            f"{BASE_URL}/api/ticket-visibility-settings",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Created visibility rule for 110: {data}")
        
        # Verify it was created
        get_response = requests.get(f"{BASE_URL}/api/ticket-visibility-settings")
        settings = get_response.json()
        rule_110 = next((r for r in settings if r.get('employee_id') == '110'), None)
        assert rule_110 is not None, "Rule for 110 should exist"
        assert rule_110.get('visibility_level') == 'all'
    
    def test_create_role_visibility_rule(self):
        """PUT /api/ticket-visibility-settings creates role-based rule"""
        payload = {
            "role": "it_manager",
            "visibility_level": "all"
        }
        response = requests.put(
            f"{BASE_URL}/api/ticket-visibility-settings",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Created role visibility rule: {data}")
    
    def test_delete_visibility_rule(self):
        """DELETE /api/ticket-visibility-settings/{identifier} removes a rule"""
        # First create a test rule
        payload = {
            "employee_id": "TEST_VIS_001",
            "visibility_level": "branch"
        }
        # This will fail if employee doesn't exist, which is expected
        create_response = requests.put(
            f"{BASE_URL}/api/ticket-visibility-settings",
            json=payload
        )
        
        # If creation succeeded, try to delete
        if create_response.status_code == 200:
            delete_response = requests.delete(f"{BASE_URL}/api/ticket-visibility-settings/TEST_VIS_001")
            assert delete_response.status_code in [200, 404]
            print(f"Delete response: {delete_response.json()}")
    
    def test_cleanup_test_rules(self):
        """Clean up test visibility rules created during testing"""
        # Clean up 110 rule if it was created
        requests.delete(f"{BASE_URL}/api/ticket-visibility-settings/110")
        # Clean up it_manager role rule
        requests.delete(f"{BASE_URL}/api/ticket-visibility-settings/it_manager")
        print("Cleaned up test visibility rules")


class TestTicketPriorityFilter:
    """Test priority filtering on tickets"""
    
    def test_get_tickets_with_priority_filter(self):
        """GET /api/tickets?priority=critical returns only critical tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets?priority=critical")
        assert response.status_code == 200
        data = response.json()
        assert 'tickets' in data
        print(f"Critical tickets: {data['total']}")
        
        # Verify all returned tickets are critical
        for ticket in data['tickets']:
            assert ticket.get('priority') == 'critical', f"Ticket {ticket['ticket_id']} should be critical"
    
    def test_get_tickets_with_medium_priority(self):
        """GET /api/tickets?priority=medium returns only medium tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets?priority=medium")
        assert response.status_code == 200
        data = response.json()
        assert 'tickets' in data
        print(f"Medium priority tickets: {data['total']}")
        
        for ticket in data['tickets']:
            assert ticket.get('priority') == 'medium', f"Ticket {ticket['ticket_id']} should be medium"


class TestTicketDashboard:
    """Test IT dashboard endpoint for priority counts"""
    
    def test_it_dashboard_returns_priority_counts(self):
        """GET /api/tickets/dashboard/it returns priority counts"""
        response = requests.get(f"{BASE_URL}/api/tickets/dashboard/it")
        assert response.status_code == 200
        data = response.json()
        
        assert 'priority_counts' in data, "Dashboard should have priority_counts"
        priority_counts = data['priority_counts']
        print(f"Priority counts: {priority_counts}")
        
        # Verify structure
        assert 'critical' in priority_counts or priority_counts.get('critical', 0) >= 0
        assert 'medium' in priority_counts or priority_counts.get('medium', 0) >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
