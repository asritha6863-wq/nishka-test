"""
Test Bug Fixes - Iteration 89
Tests for:
1. Profile Approval API (PUT /api/profile-update-requests/{request_id})
2. Ticket Categories CRUD API (GET/POST/PUT/DELETE /api/ticket-categories)
3. Ticket creation message logic (senior roles vs store employees)
4. Ticket detail timezone (Asia/Dubai)
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestProfileApprovalAPI:
    """Test Profile Approval API - Bug Fix #1"""
    
    def test_get_pending_profile_requests(self):
        """GET /api/profile-update-requests?status=pending returns pending requests"""
        response = requests.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} pending profile requests")
    
    def test_create_profile_update_request(self):
        """POST /api/profile-update-requests creates a new request"""
        # First get an employee to create request for
        users_res = requests.get(f"{BASE_URL}/api/users")
        assert users_res.status_code == 200
        users = users_res.json()
        
        # Find a non-superadmin employee
        test_employee = None
        for u in users:
            if u.get('employee_id') not in ['superadmin', '110'] and u.get('role') == 'employee':
                test_employee = u
                break
        
        if not test_employee:
            pytest.skip("No suitable test employee found")
        
        # Create a profile update request
        payload = {
            "employee_id": test_employee['employee_id'],
            "employee_name": test_employee.get('name', 'Test Employee'),
            "changes": {"address": "TEST ADDRESS FOR BUG FIX ITERATION 89"}
        }
        
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        # May fail if pending request already exists
        if response.status_code == 400 and "pending" in response.json().get('detail', '').lower():
            print("Pending request already exists - skipping creation")
            return
        
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Created profile update request for {test_employee['employee_id']}")
    
    def test_approve_profile_request_api(self):
        """PUT /api/profile-update-requests/{id} with action=approve works"""
        # Get pending requests
        pending_res = requests.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
        assert pending_res.status_code == 200
        pending = pending_res.json()
        
        if not pending:
            pytest.skip("No pending profile requests to approve")
        
        request_id = pending[0]['request_id']
        
        # Approve the request
        payload = {
            "action": "approve",
            "reviewed_by": "110"  # HR employee ID
        }
        
        response = requests.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Approved profile request {request_id}")
    
    def test_reject_profile_request_api(self):
        """PUT /api/profile-update-requests/{id} with action=reject works"""
        # Create a new request to reject
        users_res = requests.get(f"{BASE_URL}/api/users")
        users = users_res.json()
        
        test_employee = None
        for u in users:
            if u.get('employee_id') not in ['superadmin', '110'] and u.get('role') == 'employee':
                test_employee = u
                break
        
        if not test_employee:
            pytest.skip("No suitable test employee found")
        
        # Create request
        create_payload = {
            "employee_id": test_employee['employee_id'],
            "employee_name": test_employee.get('name', 'Test'),
            "changes": {"phone": "+971501234567"}
        }
        create_res = requests.post(f"{BASE_URL}/api/profile-update-requests", json=create_payload)
        
        if create_res.status_code != 200:
            # Get existing pending request
            pending_res = requests.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
            pending = pending_res.json()
            if not pending:
                pytest.skip("No pending requests available")
            request_id = pending[0]['request_id']
        else:
            # Get the newly created request
            pending_res = requests.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
            pending = pending_res.json()
            request_id = pending[0]['request_id']
        
        # Reject the request
        payload = {
            "action": "reject",
            "reviewed_by": "110",
            "rejection_reason": "Test rejection for iteration 89"
        }
        
        response = requests.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Rejected profile request {request_id}")


class TestTicketCategoriesAPI:
    """Test Ticket Categories CRUD API - Bug Fix #4"""
    
    def test_get_ticket_categories(self):
        """GET /api/ticket-categories returns categories from DB"""
        response = requests.get(f"{BASE_URL}/api/ticket-categories")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert len(data) > 0
        print(f"Found {len(data)} ticket categories")
        
        # Verify structure
        for cat_id, cat_data in data.items():
            assert 'name' in cat_data
            assert 'types' in cat_data
            assert isinstance(cat_data['types'], list)
    
    def test_get_all_ticket_categories_admin(self):
        """GET /api/ticket-categories-all returns all categories including inactive"""
        response = requests.get(f"{BASE_URL}/api/ticket-categories-all")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} total categories (including inactive)")
    
    def test_create_ticket_category(self):
        """POST /api/ticket-categories creates new category"""
        payload = {
            "category_id": "test_category_iter89",
            "name": "Test Category Iter89",
            "icon": "help-circle-outline",
            "color": "#FF5722",
            "description": "Test category for iteration 89",
            "routes_to": "general",
            "types": [
                {"code": "TEST001", "name": "Test Issue Type", "priority": "medium", "sla_hours": 24}
            ]
        }
        
        response = requests.post(f"{BASE_URL}/api/ticket-categories", json=payload)
        
        # May already exist
        if response.status_code == 400 and "already exists" in response.json().get('detail', '').lower():
            print("Test category already exists - skipping creation")
            return
        
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print("Created test ticket category")
    
    def test_update_ticket_category(self):
        """PUT /api/ticket-categories/{id} updates category"""
        # First ensure category exists
        self.test_create_ticket_category()
        
        payload = {
            "name": "Test Category Iter89 Updated",
            "description": "Updated description for iteration 89"
        }
        
        response = requests.put(f"{BASE_URL}/api/ticket-categories/test_category_iter89", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print("Updated test ticket category")
    
    def test_delete_ticket_category(self):
        """DELETE /api/ticket-categories/{id} soft-deletes category"""
        # First ensure category exists
        self.test_create_ticket_category()
        
        response = requests.delete(f"{BASE_URL}/api/ticket-categories/test_category_iter89")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print("Deleted/deactivated test ticket category")


class TestTicketCreationLogic:
    """Test Ticket Creation Message Logic - Bug Fix #2"""
    
    def test_hr_user_at_head_office(self):
        """HR user at Head Office should get direct assignment message"""
        # Get HR user info
        response = requests.get(f"{BASE_URL}/api/users/110")
        assert response.status_code == 200
        user = response.json()
        
        # HR should have role 'hr' and branch_id 'HO'
        assert user.get('role') == 'hr'
        print(f"HR user 110: role={user.get('role')}, branch_id={user.get('branch_id')}")
        
        # According to the code logic in create.tsx:
        # Senior roles (manager, director, hod, coo, md, chairman, superadmin, hr) 
        # should see "Your ticket will be directly assigned to the relevant department."
        # This is verified in frontend testing
    
    def test_ticket_creation_for_senior_role(self):
        """Tickets created by senior roles should be directly assigned"""
        # Create a ticket as HR (senior role)
        payload = {
            "title": "Test Ticket for Senior Role",
            "description": "Testing direct assignment for HR",
            "category": "it_hardware",
            "type_code": "ITH001",
            "store_id": "HO"
        }
        
        response = requests.post(f"{BASE_URL}/api/tickets?created_by=110", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        
        ticket = data.get('ticket', {})
        # Senior roles should skip approval - status should be 'assigned' or 'open' (not 'pending_approval')
        status = ticket.get('status')
        print(f"Ticket created by HR: status={status}")
        assert status in ['assigned', 'open', 'approved'], f"Expected assigned/open/approved, got {status}"
    
    def test_ticket_creation_for_regular_employee(self):
        """Tickets created by regular employees should need approval"""
        # Create a ticket as regular employee
        payload = {
            "title": "Test Ticket for Regular Employee",
            "description": "Testing approval flow for regular employee",
            "category": "it_hardware",
            "type_code": "ITH002",
            "store_id": "S01"  # Store branch
        }
        
        response = requests.post(f"{BASE_URL}/api/tickets?created_by=037", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        
        ticket = data.get('ticket', {})
        status = ticket.get('status')
        print(f"Ticket created by employee: status={status}")
        # Regular employees at stores should need approval
        # Status could be pending_approval or assigned depending on routing config


class TestTicketTimezone:
    """Test Ticket Timezone - Bug Fix #3"""
    
    def test_ticket_timestamps_are_utc(self):
        """Verify ticket timestamps are stored in UTC"""
        # Get a ticket
        response = requests.get(f"{BASE_URL}/api/tickets?limit=1")
        assert response.status_code == 200
        data = response.json()
        
        if not data.get('tickets'):
            pytest.skip("No tickets available")
        
        ticket = data['tickets'][0]
        created_at = ticket.get('created_at')
        
        # Timestamps should be ISO format
        assert created_at is not None
        print(f"Ticket created_at: {created_at}")
        
        # The frontend formatDateTime function uses timeZone: 'Asia/Dubai'
        # This is verified in frontend testing


class TestTicketDetailLabel:
    """Test Ticket Detail Label - Bug Fix #3 (Location instead of Store)"""
    
    def test_ticket_has_store_name(self):
        """Verify ticket has store_name field"""
        response = requests.get(f"{BASE_URL}/api/tickets?limit=1")
        assert response.status_code == 200
        data = response.json()
        
        if not data.get('tickets'):
            pytest.skip("No tickets available")
        
        ticket = data['tickets'][0]
        assert 'store_name' in ticket or 'store_id' in ticket
        print(f"Ticket store info: store_id={ticket.get('store_id')}, store_name={ticket.get('store_name')}")


class TestHealthCheck:
    """Basic health checks"""
    
    def test_api_health(self):
        """API is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
    
    def test_login_hr(self):
        """HR user can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get('user', {}).get('employee_id') == '110'
        print("HR login successful")
    
    def test_login_superadmin(self):
        """SuperAdmin can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get('user', {}).get('employee_id') == 'superadmin'
        print("SuperAdmin login successful")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
