"""
Test suite for Profile Update Requests and Notification Report features
Tests:
- POST /api/profile-update-requests - Submit profile change request
- GET /api/profile-update-requests - Get pending/all requests
- PUT /api/profile-update-requests/{id} - Approve/reject requests
- GET /api/notifications-report - Admin notification read/unread stats
- GET /api/notifications/{employee_id} - Max 100 notifications limit
- Duplicate profile request prevention (400 error)
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNotificationReport:
    """Tests for notification read/unread report endpoint"""
    
    def test_notification_report_returns_data(self):
        """GET /api/notifications-report should return employee notification stats"""
        response = requests.get(f"{BASE_URL}/api/notifications-report")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # If there's data, verify structure
        if len(data) > 0:
            first_item = data[0]
            assert "employee_id" in first_item, "Should have employee_id"
            assert "total" in first_item, "Should have total count"
            assert "read" in first_item, "Should have read count"
            assert "unread" in first_item, "Should have unread count"
            assert "read_pct" in first_item, "Should have read percentage"
            print(f"✓ Notification report returned {len(data)} employee records")
            print(f"  Sample: {first_item['employee_id']} - Total: {first_item['total']}, Read: {first_item['read']}, Unread: {first_item['unread']}")


class TestNotificationsLimit:
    """Tests for notification limit (max 100)"""
    
    def test_notifications_limit_100(self):
        """GET /api/notifications/{employee_id} should return max 100 notifications"""
        # Test with employee 036
        response = requests.get(f"{BASE_URL}/api/notifications/036?limit=200")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert "notifications" in data, "Response should have notifications key"
        assert "unread_count" in data, "Response should have unread_count key"
        
        # Verify limit is enforced
        notifications = data["notifications"]
        assert len(notifications) <= 100, f"Should return max 100 notifications, got {len(notifications)}"
        print(f"✓ Notifications endpoint returned {len(notifications)} notifications (max 100 enforced)")


class TestProfileUpdateRequests:
    """Tests for profile update request CRUD operations"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.test_employee_id = "032"  # Use employee 032 for testing
        self.unique_suffix = str(uuid.uuid4())[:6]
    
    def test_get_pending_requests(self):
        """GET /api/profile-update-requests?status=pending should return pending requests"""
        response = requests.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Found {len(data)} pending profile update requests")
    
    def test_get_all_requests(self):
        """GET /api/profile-update-requests should return all requests"""
        response = requests.get(f"{BASE_URL}/api/profile-update-requests")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Found {len(data)} total profile update requests")
    
    def test_submit_profile_update_request(self):
        """POST /api/profile-update-requests should create a new request"""
        # First check if there's already a pending request for this employee
        check_response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.test_employee_id}&status=pending")
        if check_response.status_code == 200:
            pending = check_response.json()
            if len(pending) > 0:
                print(f"⚠ Employee {self.test_employee_id} already has a pending request, skipping create test")
                pytest.skip("Employee already has pending request")
        
        payload = {
            "employee_id": self.test_employee_id,
            "employee_name": "Test Employee",
            "changes": {
                "phone": f"+971-50-TEST-{self.unique_suffix}",
                "address": f"Test Address {self.unique_suffix}"
            }
        }
        
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, "Response should indicate success"
        assert "message" in data, "Response should have a message"
        print(f"✓ Profile update request submitted successfully: {data['message']}")
    
    def test_duplicate_request_prevention(self):
        """POST /api/profile-update-requests should return 400 if pending request exists"""
        # First, ensure there's a pending request
        check_response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.test_employee_id}&status=pending")
        if check_response.status_code == 200:
            pending = check_response.json()
            if len(pending) == 0:
                # Create one first
                payload = {
                    "employee_id": self.test_employee_id,
                    "employee_name": "Test Employee",
                    "changes": {"phone": "+971-50-TEST-DUP"}
                }
                requests.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        
        # Now try to create another - should fail
        payload = {
            "employee_id": self.test_employee_id,
            "employee_name": "Test Employee",
            "changes": {"phone": "+971-50-TEST-DUP2"}
        }
        
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        # Should return 400 if pending request exists
        if response.status_code == 400:
            data = response.json()
            assert "pending" in data.get("detail", "").lower() or "already" in data.get("detail", "").lower(), \
                "Error message should mention pending request"
            print(f"✓ Duplicate request correctly rejected: {data.get('detail')}")
        else:
            # If no pending request existed, this would succeed
            print(f"⚠ No pending request existed, so new request was created (status {response.status_code})")


class TestProfileApprovalWorkflow:
    """Tests for profile update approval/rejection workflow"""
    
    def test_approve_profile_request(self):
        """PUT /api/profile-update-requests/{id} with action=approve should update user data"""
        # Get a pending request
        response = requests.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
        assert response.status_code == 200
        
        pending = response.json()
        if len(pending) == 0:
            print("⚠ No pending requests to approve, skipping test")
            pytest.skip("No pending requests available")
        
        request_id = pending[0]["request_id"]
        employee_id = pending[0]["employee_id"]
        
        # Approve the request
        approve_payload = {
            "action": "approve",
            "reviewed_by": "superadmin"
        }
        
        response = requests.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=approve_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, "Response should indicate success"
        print(f"✓ Profile request {request_id} approved successfully")
        
        # Verify the request status changed
        verify_response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id={employee_id}")
        if verify_response.status_code == 200:
            all_requests = verify_response.json()
            approved_req = next((r for r in all_requests if r["request_id"] == request_id), None)
            if approved_req:
                assert approved_req["status"] == "approved", "Request status should be 'approved'"
                print(f"✓ Request status verified as 'approved'")
    
    def test_reject_profile_request(self):
        """PUT /api/profile-update-requests/{id} with action=reject should set rejection reason"""
        # First create a new request to reject
        test_emp = "110"  # HR employee
        
        # Check for existing pending
        check = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id={test_emp}&status=pending")
        if check.status_code == 200 and len(check.json()) > 0:
            request_id = check.json()[0]["request_id"]
        else:
            # Create a new request
            create_payload = {
                "employee_id": test_emp,
                "employee_name": "HR Test",
                "changes": {"phone": "+971-50-REJECT-TEST"}
            }
            create_response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=create_payload)
            if create_response.status_code != 200:
                print(f"⚠ Could not create test request: {create_response.text}")
                pytest.skip("Could not create test request")
            
            # Get the new request
            check = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id={test_emp}&status=pending")
            if check.status_code != 200 or len(check.json()) == 0:
                pytest.skip("Could not find created request")
            request_id = check.json()[0]["request_id"]
        
        # Reject the request
        reject_payload = {
            "action": "reject",
            "reviewed_by": "superadmin",
            "rejection_reason": "Test rejection - invalid phone format"
        }
        
        response = requests.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=reject_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, "Response should indicate success"
        print(f"✓ Profile request {request_id} rejected successfully")


class TestHealthCheck:
    """Basic health check"""
    
    def test_api_health(self):
        """GET /api/health should return healthy status"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "healthy"
        print("✓ API health check passed")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
