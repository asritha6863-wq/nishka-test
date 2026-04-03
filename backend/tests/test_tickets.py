"""
Test cases for Support Ticketing System
Tests: Auth, Ticket CRUD, Workflow Actions (Approve, Assign, Start, Resolve, Confirm)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com').rstrip('/')

class TestAuthAndTickets:
    """Authentication and basic ticket tests"""
    
    def test_health_check(self):
        """Test backend health"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "healthy"
        print("✓ Health check passed")

    def test_login_manager(self):
        """Test Manager login with MGR001"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "MGR001",
            "password": "password123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "MGR001"
        print(f"✓ Manager login successful: {data['user']['name']} (role: {data['user']['role']})")
        return data["user"]

    def test_login_director(self):
        """Test Director login with DIR001"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "DIR001",
            "password": "password123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "DIR001"
        print(f"✓ Director login successful: {data['user']['name']} (role: {data['user']['role']})")
        return data["user"]
    
    def test_login_hr(self):
        """Test HR login with HR001"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        print(f"✓ HR login successful: {data['user']['name']} (role: {data['user']['role']})")
        return data["user"]

    def test_login_invalid_credentials(self):
        """Test login with invalid credentials"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "INVALID001",
            "password": "wrongpass"
        })
        assert response.status_code == 401
        print("✓ Invalid credentials rejected correctly")


class TestTicketCategories:
    """Test ticket categories and types"""
    
    def test_get_ticket_categories(self):
        """Test getting all ticket categories"""
        response = requests.get(f"{BASE_URL}/api/ticket-categories")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        # Should have categories like pos, network, hardware, software, access, other
        print(f"✓ Got {len(data)} ticket categories")
        for cat_key, cat_data in data.items():
            print(f"  - {cat_key}: {cat_data.get('name', 'N/A')} ({len(cat_data.get('types', []))} types)")
        return data

    def test_get_ticket_types(self):
        """Test getting ticket types"""
        response = requests.get(f"{BASE_URL}/api/ticket-types")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got {len(data)} ticket types")
        return data

    def test_get_ticket_priorities(self):
        """Test getting ticket priorities"""
        response = requests.get(f"{BASE_URL}/api/ticket-priorities")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got priorities: {data}")
        return data


class TestTicketCRUD:
    """Test ticket CRUD operations"""
    
    def test_create_ticket(self):
        """Test creating a new ticket"""
        # First get a valid type code
        types_response = requests.get(f"{BASE_URL}/api/ticket-types")
        types_data = types_response.json()
        if not types_data:
            pytest.skip("No ticket types available")
        
        # Get first type
        first_type = types_data[0]
        type_code = first_type.get("code", "POS001")
        category = first_type.get("category", "pos")
        
        # Get a branch
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        branches = branches_response.json()
        store_id = branches[0]["branch_id"] if branches else "STORE001"
        
        ticket_data = {
            "title": "TEST_POS Not Working - Test Ticket",
            "description": "Testing ticket creation for automated test. POS terminal not responding.",
            "category": category,
            "type_code": type_code,
            "store_id": store_id,
            "device_name": "POS Terminal 1"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/tickets?created_by=MGR001",
            json=ticket_data
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert "ticket" in data
        ticket = data["ticket"]
        assert ticket["title"] == ticket_data["title"]
        assert ticket["status"] == "pending_approval"
        print(f"✓ Created ticket: {ticket['ticket_id']} with status: {ticket['status']}")
        return ticket

    def test_get_all_tickets(self):
        """Test getting all tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets")
        assert response.status_code == 200
        data = response.json()
        assert "tickets" in data
        assert "total" in data
        print(f"✓ Got {data['total']} total tickets")
        return data

    def test_get_tickets_by_status(self):
        """Test filtering tickets by status"""
        response = requests.get(f"{BASE_URL}/api/tickets?status=pending_approval")
        assert response.status_code == 200
        data = response.json()
        assert "tickets" in data
        print(f"✓ Got {len(data['tickets'])} pending_approval tickets")
        return data

    def test_get_my_tickets(self):
        """Test getting my tickets as a manager"""
        response = requests.get(f"{BASE_URL}/api/tickets/my-tickets/MGR001?role=manager")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got {len(data)} tickets for MGR001")
        return data


class TestTicketWorkflow:
    """Test ticket workflow actions"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Create a test ticket for workflow testing"""
        # Get a valid type code
        types_response = requests.get(f"{BASE_URL}/api/ticket-types")
        types_data = types_response.json()
        if not types_data:
            pytest.skip("No ticket types available")
        
        first_type = types_data[0]
        type_code = first_type.get("code", "POS001")
        category = first_type.get("category", "pos")
        
        # Get a branch
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        branches = branches_response.json()
        store_id = branches[0]["branch_id"] if branches else "STORE001"
        
        ticket_data = {
            "title": "TEST_Workflow Test Ticket",
            "description": "Ticket for workflow testing",
            "category": category,
            "type_code": type_code,
            "store_id": store_id
        }
        
        response = requests.post(
            f"{BASE_URL}/api/tickets?created_by=MGR001",
            json=ticket_data
        )
        if response.status_code == 200:
            self.test_ticket = response.json()["ticket"]
            self.ticket_id = self.test_ticket["ticket_id"]
            print(f"  Setup: Created test ticket {self.ticket_id}")
        else:
            pytest.skip("Could not create test ticket")

    def test_approve_ticket(self):
        """Test approving a ticket by Director"""
        response = requests.post(
            f"{BASE_URL}/api/tickets/{self.ticket_id}/approve?approved_by=DIR001"
        )
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        print(f"✓ Ticket {self.ticket_id} approved by DIR001")
        
        # Verify status changed
        ticket_response = requests.get(f"{BASE_URL}/api/tickets/{self.ticket_id}")
        ticket_data = ticket_response.json()
        assert ticket_data["ticket"]["status"] == "approved"
        print(f"✓ Ticket status updated to: {ticket_data['ticket']['status']}")

    def test_reject_ticket(self):
        """Test rejecting a ticket"""
        # Create another ticket for rejection test
        types_response = requests.get(f"{BASE_URL}/api/ticket-types")
        types_data = types_response.json()
        first_type = types_data[0]
        
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        branches = branches_response.json()
        store_id = branches[0]["branch_id"] if branches else "STORE001"
        
        ticket_data = {
            "title": "TEST_Rejection Test Ticket",
            "description": "Ticket for rejection testing",
            "category": first_type.get("category", "pos"),
            "type_code": first_type.get("code", "POS001"),
            "store_id": store_id
        }
        
        create_response = requests.post(
            f"{BASE_URL}/api/tickets?created_by=MGR001",
            json=ticket_data
        )
        reject_ticket_id = create_response.json()["ticket"]["ticket_id"]
        
        response = requests.post(
            f"{BASE_URL}/api/tickets/{reject_ticket_id}/reject?rejected_by=DIR001",
            json={"reason": "Not a valid IT issue - please contact your direct manager"}
        )
        assert response.status_code == 200
        print(f"✓ Ticket {reject_ticket_id} rejected by DIR001")

    def test_add_comment(self):
        """Test adding a comment to a ticket"""
        response = requests.post(
            f"{BASE_URL}/api/tickets/{self.ticket_id}/comments?created_by=DIR001",
            json={
                "comment": "TEST_Looking into this issue now.",
                "is_internal": False
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "comment_id" in data or "message" in data
        print(f"✓ Comment added to ticket {self.ticket_id}")

    def test_get_ticket_activity(self):
        """Test getting ticket activity log"""
        response = requests.get(f"{BASE_URL}/api/tickets/{self.ticket_id}/activity")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Got {len(data)} activity entries for ticket {self.ticket_id}")


class TestTicketDashboard:
    """Test ticket dashboard APIs"""
    
    def test_it_dashboard(self):
        """Test IT dashboard endpoint"""
        response = requests.get(f"{BASE_URL}/api/tickets/dashboard/it")
        assert response.status_code == 200
        data = response.json()
        # Verify dashboard has expected fields
        expected_fields = ["status_counts", "priority_counts"]
        for field in expected_fields:
            assert field in data, f"Missing field: {field}"
        print(f"✓ IT Dashboard: {data.get('total_open', 'N/A')} open tickets")
        print(f"  Status counts: {data.get('status_counts', {})}")
        return data

    def test_store_dashboard(self):
        """Test store ticket dashboard"""
        # Get a branch
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        branches = branches_response.json()
        if not branches:
            pytest.skip("No branches available")
        
        store_id = branches[0]["branch_id"]
        response = requests.get(f"{BASE_URL}/api/tickets/dashboard/store/{store_id}")
        assert response.status_code == 200
        data = response.json()
        print(f"✓ Store Dashboard for {store_id}: {data.get('total_tickets', 'N/A')} tickets")
        return data


class TestExistingTicket:
    """Test with existing ticket TKT-2026-00002"""
    
    def test_get_existing_ticket(self):
        """Test getting the existing pending approval ticket"""
        response = requests.get(f"{BASE_URL}/api/tickets/TKT-2026-00002")
        if response.status_code == 404:
            pytest.skip("Test ticket TKT-2026-00002 not found")
        
        assert response.status_code == 200
        data = response.json()
        assert "ticket" in data
        ticket = data["ticket"]
        print(f"✓ Found ticket TKT-2026-00002")
        print(f"  Title: {ticket.get('title')}")
        print(f"  Status: {ticket.get('status')}")
        print(f"  Priority: {ticket.get('priority')}")
        print(f"  Store: {ticket.get('store_name')}")
        return ticket


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
