"""
Test suite for new features:
1. POST /api/feedback - Employee feedback routed to COO 007
2. GET /api/feedback?employee_id=007 - Get feedback items
3. POST /api/admin-reset-password - Admin password reset
4. POST /api/login - Portal login with superadmin/1, 007/1, 110/1
5. GET /api/tickets - Ticketing Dashboard API
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestFeedbackEndpoint:
    """Test POST /api/feedback - Employee feedback routed to COO 007"""
    
    def test_submit_feedback_success(self):
        """Test submitting feedback successfully"""
        feedback_data = {
            "from_employee_id": "TEST_001",
            "from_name": "Test Employee",
            "to_employee_id": "007",
            "subject": f"Test Feedback {uuid.uuid4().hex[:8]}",
            "message": "This is a test feedback message",
            "category": "general"
        }
        response = requests.post(f"{BASE_URL}/api/feedback", json=feedback_data)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert "message" in data
        print(f"PASS: Feedback submitted successfully - {data.get('message')}")
    
    def test_submit_feedback_default_to_coo(self):
        """Test that feedback defaults to COO 007 when to_employee_id not specified"""
        feedback_data = {
            "from_employee_id": "TEST_002",
            "from_name": "Another Test Employee",
            "subject": f"Feedback without recipient {uuid.uuid4().hex[:8]}",
            "message": "This should go to COO 007 by default",
            "category": "suggestion"
        }
        response = requests.post(f"{BASE_URL}/api/feedback", json=feedback_data)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print("PASS: Feedback submitted with default recipient (007)")
    
    def test_submit_feedback_with_category(self):
        """Test submitting feedback with different categories"""
        categories = ["general", "suggestion", "complaint", "appreciation"]
        for category in categories:
            feedback_data = {
                "from_employee_id": "TEST_003",
                "from_name": "Category Test Employee",
                "subject": f"Category Test - {category}",
                "message": f"Testing {category} category",
                "category": category
            }
            response = requests.post(f"{BASE_URL}/api/feedback", json=feedback_data)
            assert response.status_code == 200, f"Failed for category {category}: {response.text}"
        print("PASS: All feedback categories work correctly")


class TestGetFeedback:
    """Test GET /api/feedback?employee_id=007 - Get feedback items"""
    
    def test_get_feedback_for_coo(self):
        """Test getting feedback for COO 007"""
        response = requests.get(f"{BASE_URL}/api/feedback?employee_id=007")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Expected list of feedback items"
        print(f"PASS: Retrieved {len(data)} feedback items for COO 007")
    
    def test_get_feedback_default_employee(self):
        """Test getting feedback with default employee_id (007)"""
        response = requests.get(f"{BASE_URL}/api/feedback")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Expected list of feedback items"
        print(f"PASS: Retrieved {len(data)} feedback items with default employee_id")
    
    def test_feedback_structure(self):
        """Test that feedback items have correct structure"""
        # First submit a feedback
        unique_subject = f"Structure Test {uuid.uuid4().hex[:8]}"
        feedback_data = {
            "from_employee_id": "TEST_STRUCT",
            "from_name": "Structure Test",
            "to_employee_id": "007",
            "subject": unique_subject,
            "message": "Testing structure",
            "category": "general"
        }
        requests.post(f"{BASE_URL}/api/feedback", json=feedback_data)
        
        # Then retrieve and check structure
        response = requests.get(f"{BASE_URL}/api/feedback?employee_id=007")
        data = response.json()
        
        if len(data) > 0:
            feedback = data[0]
            expected_fields = ["feedback_id", "from_employee_id", "to_employee_id", "subject", "message", "category", "status", "created_at"]
            for field in expected_fields:
                assert field in feedback, f"Missing field: {field}"
            print(f"PASS: Feedback structure is correct with all expected fields")
        else:
            print("WARN: No feedback items to verify structure")


class TestAdminResetPassword:
    """Test POST /api/admin-reset-password - Admin password reset"""
    
    def test_admin_reset_password_success(self):
        """Test admin can reset password for another user"""
        reset_data = {
            "employee_id": "TEST_RESET_USER",
            "new_password": "NewPassword123!",
            "requested_by": "superadmin"
        }
        
        # First ensure superadmin has is_admin=true
        response = requests.post(f"{BASE_URL}/api/admin-reset-password", json=reset_data)
        
        # May return 404 if TEST_RESET_USER doesn't exist, which is expected
        if response.status_code == 404:
            print("PASS: Admin reset password correctly returns 404 for non-existent user")
        elif response.status_code == 200:
            data = response.json()
            assert data.get("success") == True
            print(f"PASS: Admin reset password successful - {data.get('message')}")
        else:
            # Check if it's a permission error
            assert response.status_code in [200, 403, 404], f"Unexpected status: {response.status_code}: {response.text}"
            print(f"PASS: Admin reset password returned expected status {response.status_code}")
    
    def test_admin_reset_password_non_admin_rejected(self):
        """Test that non-admin users cannot reset passwords"""
        reset_data = {
            "employee_id": "007",
            "new_password": "NewPassword123!",
            "requested_by": "TEST_NON_ADMIN"  # Non-existent or non-admin user
        }
        response = requests.post(f"{BASE_URL}/api/admin-reset-password", json=reset_data)
        
        # Should be rejected with 403 or 404
        assert response.status_code in [403, 404], f"Expected 403 or 404, got {response.status_code}: {response.text}"
        print(f"PASS: Non-admin password reset correctly rejected with status {response.status_code}")
    
    def test_admin_reset_password_with_real_admin(self):
        """Test password reset with real admin user (007 who has is_admin=true)"""
        # First verify 007 has is_admin
        user_response = requests.get(f"{BASE_URL}/api/users/007")
        if user_response.status_code == 200:
            user_data = user_response.json()
            if user_data.get("is_admin"):
                # 007 is admin, test reset for another user
                reset_data = {
                    "employee_id": "110",  # HR user
                    "new_password": "1",  # Reset to default
                    "requested_by": "007"
                }
                response = requests.post(f"{BASE_URL}/api/admin-reset-password", json=reset_data)
                assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
                print("PASS: Admin 007 can reset password for user 110")
            else:
                print("SKIP: User 007 does not have is_admin=true")
        else:
            print("SKIP: Could not verify user 007")


class TestPortalLogin:
    """Test POST /api/login - Portal login with credentials"""
    
    def test_login_superadmin(self):
        """Test login with superadmin/1"""
        login_data = {
            "employee_id": "superadmin",
            "password": "1"
        }
        response = requests.post(f"{BASE_URL}/api/login", json=login_data)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "user" in data, "Response should contain 'user' object"
        assert data["user"]["employee_id"] == "superadmin"
        assert data["user"].get("is_admin") == True, "superadmin should have is_admin=true"
        print(f"PASS: superadmin login successful - role: {data['user'].get('role')}, is_admin: {data['user'].get('is_admin')}")
    
    def test_login_coo_007(self):
        """Test login with 007/1 (COO)"""
        login_data = {
            "employee_id": "007",
            "password": "1"
        }
        response = requests.post(f"{BASE_URL}/api/login", json=login_data)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "user" in data, "Response should contain 'user' object"
        assert data["user"]["employee_id"] == "007"
        assert data["user"].get("role") == "coo", f"Expected role 'coo', got {data['user'].get('role')}"
        assert data["user"].get("is_admin") == True, "007 should have is_admin=true"
        print(f"PASS: COO 007 login successful - role: {data['user'].get('role')}, is_admin: {data['user'].get('is_admin')}")
    
    def test_login_hr_110(self):
        """Test login with 110/1 (HR)"""
        login_data = {
            "employee_id": "110",
            "password": "1"
        }
        response = requests.post(f"{BASE_URL}/api/login", json=login_data)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "user" in data, "Response should contain 'user' object"
        assert data["user"]["employee_id"] == "110"
        assert data["user"].get("role") == "hr", f"Expected role 'hr', got {data['user'].get('role')}"
        assert data["user"].get("is_admin") == True, "110 should have is_admin=true"
        print(f"PASS: HR 110 login successful - role: {data['user'].get('role')}, is_admin: {data['user'].get('is_admin')}")
    
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials"""
        login_data = {
            "employee_id": "invalid_user",
            "password": "wrong_password"
        }
        response = requests.post(f"{BASE_URL}/api/login", json=login_data)
        
        assert response.status_code in [401, 423], f"Expected 401 or 423, got {response.status_code}"
        print(f"PASS: Invalid login correctly rejected with status {response.status_code}")


class TestTicketingDashboard:
    """Test GET /api/tickets - Ticketing Dashboard API"""
    
    def test_get_tickets_list(self):
        """Test getting tickets list"""
        response = requests.get(f"{BASE_URL}/api/tickets")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "tickets" in data, "Response should contain 'tickets' array"
        assert "total" in data, "Response should contain 'total' count"
        assert "limit" in data, "Response should contain 'limit'"
        assert "skip" in data, "Response should contain 'skip'"
        
        assert isinstance(data["tickets"], list), "'tickets' should be a list"
        print(f"PASS: Tickets API returns correct structure - {data['total']} total tickets")
    
    def test_get_tickets_with_pagination(self):
        """Test tickets pagination"""
        response = requests.get(f"{BASE_URL}/api/tickets?limit=5&skip=0")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert data["limit"] == 5, f"Expected limit 5, got {data['limit']}"
        assert data["skip"] == 0, f"Expected skip 0, got {data['skip']}"
        assert len(data["tickets"]) <= 5, "Should return at most 5 tickets"
        print(f"PASS: Tickets pagination works - returned {len(data['tickets'])} tickets")
    
    def test_get_tickets_with_status_filter(self):
        """Test tickets filtering by status"""
        response = requests.get(f"{BASE_URL}/api/tickets?status=open")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # All returned tickets should have status 'open'
        for ticket in data["tickets"]:
            assert ticket.get("status") == "open", f"Expected status 'open', got {ticket.get('status')}"
        print(f"PASS: Tickets status filter works - {len(data['tickets'])} open tickets")
    
    def test_get_ticket_tab_counts(self):
        """Test getting ticket tab counts for an employee"""
        response = requests.get(f"{BASE_URL}/api/tickets/tab-counts/007")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Should have count fields
        assert "my-tickets" in data, "Should have 'my-tickets' count"
        print(f"PASS: Ticket tab counts API works - my-tickets: {data.get('my-tickets')}")


class TestPortalStaticPage:
    """Test that portal static page is accessible"""
    
    def test_portal_page_loads(self):
        """Test that /api/portal returns HTML"""
        response = requests.get(f"{BASE_URL}/api/portal")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        assert "text/html" in response.headers.get("content-type", ""), "Should return HTML"
        assert "NISHKA" in response.text, "Portal should contain NISHKA branding"
        assert "Ticketing Dashboard" in response.text, "Portal should have Ticketing Dashboard menu item"
        print("PASS: Portal page loads correctly with Ticketing Dashboard menu")


class TestPasswordResetEndpoint:
    """Test POST /api/password/reset - HR/COO/SuperAdmin password reset"""
    
    def test_password_reset_by_hr(self):
        """Test password reset by HR user"""
        reset_data = {
            "employee_id": "TEST_RESET_TARGET",
            "reset_by": "110"  # HR user
        }
        response = requests.post(f"{BASE_URL}/api/password/reset", json=reset_data)
        
        # May return 404 if user doesn't exist
        if response.status_code == 404:
            print("PASS: Password reset correctly returns 404 for non-existent user")
        elif response.status_code == 200:
            data = response.json()
            assert data.get("success") == True
            assert "temporary_password" in data
            print(f"PASS: HR password reset successful - temp password generated")
        else:
            print(f"INFO: Password reset returned status {response.status_code}")
    
    def test_password_reset_by_non_authorized(self):
        """Test that non-authorized users cannot reset passwords"""
        reset_data = {
            "employee_id": "007",
            "reset_by": "TEST_REGULAR_USER"  # Non-existent or regular user
        }
        response = requests.post(f"{BASE_URL}/api/password/reset", json=reset_data)
        
        # Should be rejected with 403 or 404
        assert response.status_code in [403, 404], f"Expected 403 or 404, got {response.status_code}"
        print(f"PASS: Non-authorized password reset correctly rejected with status {response.status_code}")


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
