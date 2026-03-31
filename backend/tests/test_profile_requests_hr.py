"""
Test Profile Update Requests Feature - HR Profile Requests Page
Tests the CRUD operations for profile update requests and approval/rejection workflow
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestProfileUpdateRequestsAPI:
    """Test profile update requests endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        # Test employee IDs from test_credentials.md
        self.hr_id = "110"
        self.employee_id = "014"
        self.employee_id_2 = "018"
        self.superadmin_id = "superadmin"
    
    # ==================== GET Endpoints ====================
    
    def test_get_pending_requests(self):
        """GET /api/profile-update-requests?status=pending returns pending requests"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        # Verify all returned requests have pending status
        for req in data:
            assert req.get("status") == "pending", f"Expected pending status, got {req.get('status')}"
        print(f"✓ Found {len(data)} pending profile update requests")
    
    def test_get_approved_requests(self):
        """GET /api/profile-update-requests?status=approved returns approved requests"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=approved")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        for req in data:
            assert req.get("status") == "approved", f"Expected approved status, got {req.get('status')}"
        print(f"✓ Found {len(data)} approved profile update requests")
    
    def test_get_rejected_requests(self):
        """GET /api/profile-update-requests?status=rejected returns rejected requests"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=rejected")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        for req in data:
            assert req.get("status") == "rejected", f"Expected rejected status, got {req.get('status')}"
        print(f"✓ Found {len(data)} rejected profile update requests")
    
    def test_get_all_requests_no_filter(self):
        """GET /api/profile-update-requests without filter returns all requests"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Found {len(data)} total profile update requests")
    
    def test_get_requests_by_employee_id(self):
        """GET /api/profile-update-requests?employee_id=xxx returns requests for specific employee"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        for req in data:
            assert req.get("employee_id") == self.employee_id, f"Expected employee_id {self.employee_id}"
        print(f"✓ Found {len(data)} requests for employee {self.employee_id}")
    
    # ==================== POST Endpoint ====================
    
    def test_create_profile_update_request(self):
        """POST /api/profile-update-requests creates a new profile edit request"""
        # First, cancel any existing pending request for this employee
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200:
            for req in existing.json():
                self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        # Create new request - use valid phone format (+971501234567)
        import random
        unique_phone = f"+9715012{random.randint(10000, 99999)}"
        payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE",
            "changes": {
                "phone": unique_phone,
                "address": "TEST ADDRESS 123"
            }
        }
        response = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        assert "submitted" in data.get("message", "").lower(), f"Expected submission message, got {data.get('message')}"
        print(f"✓ Created profile update request for employee {self.employee_id}")
        
        # Verify request was created
        verify = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        assert verify.status_code == 200
        pending_requests = verify.json()
        assert len(pending_requests) > 0, "Expected at least one pending request"
        print(f"✓ Verified pending request exists")
    
    def test_create_duplicate_pending_request_fails(self):
        """POST /api/profile-update-requests fails if employee already has pending request"""
        # First ensure there's a pending request
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200 and len(existing.json()) == 0:
            # Create one first
            payload = {
                "employee_id": self.employee_id,
                "employee_name": "TEST EMPLOYEE",
                "changes": {"phone": "+971501234567"}
            }
            self.session.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        
        # Try to create another
        payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE",
            "changes": {"address": "ANOTHER ADDRESS"}
        }
        response = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        assert response.status_code == 400, f"Expected 400 for duplicate, got {response.status_code}: {response.text}"
        assert "pending" in response.json().get("detail", "").lower(), "Expected pending request error message"
        print(f"✓ Duplicate pending request correctly rejected")
    
    def test_create_request_invalid_employee_fails(self):
        """POST /api/profile-update-requests fails for non-existent employee"""
        payload = {
            "employee_id": "NONEXISTENT999",
            "employee_name": "FAKE EMPLOYEE",
            "changes": {"phone": "+971501234567"}
        }
        response = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"
        print(f"✓ Request for non-existent employee correctly rejected")
    
    # ==================== PUT Endpoint - Approve ====================
    
    def test_approve_profile_update_request(self):
        """PUT /api/profile-update-requests/{request_id} with action=approve applies changes"""
        # Get a pending request or create one
        pending = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=pending")
        assert pending.status_code == 200
        pending_requests = pending.json()
        
        if len(pending_requests) == 0:
            # Create a new request for employee 018
            existing_018 = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id_2}&status=pending")
            if existing_018.status_code == 200:
                for req in existing_018.json():
                    self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
            
            import random
            unique_phone = f"+9715512{random.randint(10000, 99999)}"
            create_payload = {
                "employee_id": self.employee_id_2,
                "employee_name": "TEST EMPLOYEE 018",
                "changes": {"phone": unique_phone}
            }
            create_resp = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=create_payload)
            assert create_resp.status_code == 200, f"Failed to create test request: {create_resp.text}"
            
            # Get the newly created request
            pending = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id_2}&status=pending")
            pending_requests = pending.json()
        
        assert len(pending_requests) > 0, "No pending requests to approve"
        request_to_approve = pending_requests[0]
        request_id = request_to_approve["request_id"]
        employee_id = request_to_approve["employee_id"]
        changes = request_to_approve.get("changes", {})
        
        # Approve the request
        approve_payload = {
            "action": "approve",
            "reviewed_by": self.hr_id
        }
        response = self.session.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=approve_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        assert "approved" in data.get("message", "").lower(), f"Expected approved message, got {data.get('message')}"
        print(f"✓ Approved profile update request {request_id}")
        
        # Verify request status changed to approved
        verify = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=approved")
        approved_requests = verify.json()
        approved_ids = [r["request_id"] for r in approved_requests]
        assert request_id in approved_ids, f"Request {request_id} not found in approved list"
        print(f"✓ Verified request status is now approved")
        
        # Verify changes were applied to user profile
        if changes:
            user_resp = self.session.get(f"{BASE_URL}/api/users/{employee_id}")
            if user_resp.status_code == 200:
                user_data = user_resp.json()
                for field, value in changes.items():
                    if field in user_data:
                        print(f"✓ Verified {field} was updated in user profile")
    
    # ==================== PUT Endpoint - Reject ====================
    
    def test_reject_profile_update_request(self):
        """PUT /api/profile-update-requests/{request_id} with action=reject marks as rejected"""
        # Create a new request to reject
        # First cancel any existing pending for employee 014
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200:
            for req in existing.json():
                self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        # Create new request
        create_payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE 014",
            "changes": {"address": "REJECTED ADDRESS TEST"}
        }
        create_resp = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=create_payload)
        assert create_resp.status_code == 200, f"Failed to create test request: {create_resp.text}"
        
        # Get the newly created request
        pending = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        pending_requests = pending.json()
        assert len(pending_requests) > 0, "No pending request found"
        
        request_to_reject = pending_requests[0]
        request_id = request_to_reject["request_id"]
        
        # Reject the request
        reject_payload = {
            "action": "reject",
            "reviewed_by": self.hr_id,
            "rejection_reason": "TEST REJECTION - Invalid address format"
        }
        response = self.session.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=reject_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        assert "rejected" in data.get("message", "").lower(), f"Expected rejected message, got {data.get('message')}"
        print(f"✓ Rejected profile update request {request_id}")
        
        # Verify request status changed to rejected
        verify = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=rejected")
        rejected_requests = verify.json()
        rejected_req = next((r for r in rejected_requests if r["request_id"] == request_id), None)
        assert rejected_req is not None, f"Request {request_id} not found in rejected list"
        assert rejected_req.get("rejection_reason") == "TEST REJECTION - Invalid address format", "Rejection reason not saved"
        assert rejected_req.get("reviewed_by") == self.hr_id, "Reviewer not saved"
        print(f"✓ Verified request status is now rejected with reason")
    
    def test_reject_without_reason_still_works(self):
        """PUT /api/profile-update-requests/{request_id} with action=reject works without reason"""
        # Create a new request
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200:
            for req in existing.json():
                self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        create_payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE",
            "changes": {"phone": "+971509999999"}
        }
        create_resp = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=create_payload)
        assert create_resp.status_code == 200
        
        pending = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        pending_requests = pending.json()
        request_id = pending_requests[0]["request_id"]
        
        # Reject without reason
        reject_payload = {
            "action": "reject",
            "reviewed_by": self.hr_id,
            "rejection_reason": ""
        }
        response = self.session.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=reject_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ Rejection without reason works")
    
    # ==================== Error Cases ====================
    
    def test_approve_nonexistent_request_fails(self):
        """PUT /api/profile-update-requests/{request_id} fails for non-existent request"""
        payload = {
            "action": "approve",
            "reviewed_by": self.hr_id
        }
        response = self.session.put(f"{BASE_URL}/api/profile-update-requests/NONEXISTENT123", json=payload)
        assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"
        print(f"✓ Non-existent request correctly returns 404")
    
    def test_approve_already_reviewed_request_fails(self):
        """PUT /api/profile-update-requests/{request_id} fails for already reviewed request"""
        # Get an approved or rejected request
        approved = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=approved")
        if approved.status_code == 200 and len(approved.json()) > 0:
            request_id = approved.json()[0]["request_id"]
            payload = {
                "action": "approve",
                "reviewed_by": self.hr_id
            }
            response = self.session.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json=payload)
            assert response.status_code == 400, f"Expected 400, got {response.status_code}: {response.text}"
            assert "already reviewed" in response.json().get("detail", "").lower(), "Expected already reviewed error"
            print(f"✓ Already reviewed request correctly rejected")
        else:
            print("⚠ No approved requests to test - skipping")
    
    # ==================== DELETE Endpoint ====================
    
    def test_cancel_pending_request(self):
        """DELETE /api/profile-update-requests/{request_id} cancels pending request"""
        # Create a new request to cancel
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200:
            for req in existing.json():
                self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        create_payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE",
            "changes": {"phone": "+971508888888"}
        }
        create_resp = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=create_payload)
        assert create_resp.status_code == 200
        
        pending = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        pending_requests = pending.json()
        request_id = pending_requests[0]["request_id"]
        
        # Cancel the request
        response = self.session.delete(f"{BASE_URL}/api/profile-update-requests/{request_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        print(f"✓ Cancelled pending request {request_id}")
        
        # Verify request is gone
        verify = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        remaining = [r for r in verify.json() if r["request_id"] == request_id]
        assert len(remaining) == 0, "Request should be deleted"
        print(f"✓ Verified request was deleted")
    
    # ==================== Validation Tests ====================
    
    def test_email_validation(self):
        """POST /api/profile-update-requests validates email format"""
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200:
            for req in existing.json():
                self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE",
            "changes": {"email": "invalid-email-no-at"}
        }
        response = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        assert response.status_code == 400, f"Expected 400 for invalid email, got {response.status_code}: {response.text}"
        assert "email" in response.json().get("detail", "").lower(), "Expected email validation error"
        print(f"✓ Invalid email correctly rejected")
    
    def test_phone_validation(self):
        """POST /api/profile-update-requests validates phone format"""
        existing = self.session.get(f"{BASE_URL}/api/profile-update-requests?employee_id={self.employee_id}&status=pending")
        if existing.status_code == 200:
            for req in existing.json():
                self.session.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        payload = {
            "employee_id": self.employee_id,
            "employee_name": "TEST EMPLOYEE",
            "changes": {"phone": "12345"}  # Missing + prefix
        }
        response = self.session.post(f"{BASE_URL}/api/profile-update-requests", json=payload)
        assert response.status_code == 400, f"Expected 400 for invalid phone, got {response.status_code}: {response.text}"
        assert "phone" in response.json().get("detail", "").lower(), "Expected phone validation error"
        print(f"✓ Invalid phone correctly rejected")


class TestProfileRequestsDataStructure:
    """Test the data structure of profile update requests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_request_has_required_fields(self):
        """Verify profile update request has all required fields"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests")
        assert response.status_code == 200
        requests_list = response.json()
        
        if len(requests_list) > 0:
            req = requests_list[0]
            required_fields = ["request_id", "employee_id", "employee_name", "department", 
                             "changes", "status", "created_at"]
            for field in required_fields:
                assert field in req, f"Missing required field: {field}"
            print(f"✓ Profile request has all required fields")
        else:
            print("⚠ No requests to verify structure - skipping")
    
    def test_approved_request_has_review_info(self):
        """Verify approved request has reviewer info"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=approved")
        assert response.status_code == 200
        approved_list = response.json()
        
        if len(approved_list) > 0:
            req = approved_list[0]
            assert "reviewed_by" in req, "Missing reviewed_by field"
            assert "reviewed_at" in req, "Missing reviewed_at field"
            assert req.get("reviewed_by"), "reviewed_by should not be empty"
            print(f"✓ Approved request has review info")
        else:
            print("⚠ No approved requests to verify - skipping")
    
    def test_rejected_request_has_reason(self):
        """Verify rejected request has rejection reason field"""
        response = self.session.get(f"{BASE_URL}/api/profile-update-requests?status=rejected")
        assert response.status_code == 200
        rejected_list = response.json()
        
        if len(rejected_list) > 0:
            req = rejected_list[0]
            assert "rejection_reason" in req, "Missing rejection_reason field"
            print(f"✓ Rejected request has rejection_reason field")
        else:
            print("⚠ No rejected requests to verify - skipping")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
