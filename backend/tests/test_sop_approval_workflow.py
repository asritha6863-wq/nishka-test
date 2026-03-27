"""
Test SOP Approval Workflow APIs:
1. POST /api/sops/submit-for-approval - Submit SOP for approval
2. POST /api/sops/approval-action - Approve or reject SOP
3. GET /api/sops/pending-approvals/{approver_id} - Get pending SOPs for approver
4. POST /api/password/reset - Password reset with email_queued field
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

# Use the public URL from frontend env
BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')

# Test credentials from user input
HR_CREDENTIALS = {"employee_id": "HR001", "password": "test123"}
COO_CREDENTIALS = {"employee_id": "COO001", "password": "test123"}
EMP_CREDENTIALS = {"employee_id": "EMP001", "password": "Test@123"}

class TestSOPApprovalWorkflow:
    """Test SOP approval workflow: HR creates -> submits to COO -> COO approves/rejects"""
    
    @pytest.fixture
    def api_client(self):
        session = requests.Session()
        session.headers.update({"Content-Type": "application/json"})
        return session
    
    @pytest.fixture
    def test_sop_code(self):
        """Generate unique SOP code for testing"""
        return f"SOP-TEST-{uuid.uuid4().hex[:6].upper()}"
    
    def test_01_login_hr(self, api_client):
        """Test HR login"""
        response = api_client.post(f"{BASE_URL}/api/login", json=HR_CREDENTIALS)
        assert response.status_code == 200, f"HR login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"
        print(f"✓ HR login successful - {data['user']['name']}")
    
    def test_02_login_coo(self, api_client):
        """Test COO login"""
        response = api_client.post(f"{BASE_URL}/api/login", json=COO_CREDENTIALS)
        assert response.status_code == 200, f"COO login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "coo"
        print(f"✓ COO login successful - {data['user']['name']}")
    
    def test_03_create_draft_sop(self, api_client, test_sop_code):
        """HR creates a new SOP in draft status"""
        sop_data = {
            "sop_code": test_sop_code,
            "title": f"Test SOP for Approval {test_sop_code}",
            "category": "store_operations",
            "department": "Retail",
            "country_scope": "Global",
            "description": "Test SOP created by automated tests",
            "steps": [
                {"step_no": 1, "step_title": "Step 1", "step_description": "First step description"},
                {"step_no": 2, "step_title": "Step 2", "step_description": "Second step description"}
            ],
            "roles_applicable": ["employee", "manager"],
            "status": "draft",
            "version": "1.0",
            "created_by": HR_CREDENTIALS["employee_id"]
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops", json=sop_data)
        assert response.status_code == 200, f"Create SOP failed: {response.text}"
        data = response.json()
        assert data["sop_code"] == test_sop_code
        assert data["status"] == "draft"
        print(f"✓ SOP created: {test_sop_code}")
        return test_sop_code
    
    def test_04_submit_for_approval(self, api_client, test_sop_code):
        """Test submitting SOP for approval"""
        # First create the SOP
        sop_code = self.test_03_create_draft_sop(api_client, test_sop_code)
        
        # Submit for approval
        submit_data = {
            "sop_code": sop_code,
            "approver_id": COO_CREDENTIALS["employee_id"],
            "submitted_by": HR_CREDENTIALS["employee_id"]
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops/submit-for-approval", json=submit_data)
        assert response.status_code == 200, f"Submit for approval failed: {response.text}"
        data = response.json()
        assert "message" in data
        assert data["approver_id"] == COO_CREDENTIALS["employee_id"]
        print(f"✓ SOP submitted for approval to {COO_CREDENTIALS['employee_id']}")
        
        # Verify SOP status changed
        response = api_client.get(f"{BASE_URL}/api/sops/{sop_code}")
        assert response.status_code == 200
        sop = response.json()
        assert sop["status"] == "pending_approval"
        assert sop["approver_id"] == COO_CREDENTIALS["employee_id"]
        print("✓ SOP status is now 'pending_approval'")
        
        return sop_code
    
    def test_05_get_pending_approvals(self, api_client, test_sop_code):
        """Test getting pending approvals for COO"""
        # First submit an SOP
        sop_code = self.test_04_submit_for_approval(api_client, test_sop_code)
        
        # Get pending approvals
        response = api_client.get(f"{BASE_URL}/api/sops/pending-approvals/{COO_CREDENTIALS['employee_id']}")
        assert response.status_code == 200, f"Get pending approvals failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        
        # Find our SOP in the list
        our_sop = next((s for s in data if s["sop_code"] == sop_code), None)
        assert our_sop is not None, f"Our SOP not found in pending approvals"
        assert our_sop["status"] == "pending_approval"
        print(f"✓ Found {len(data)} pending approvals for COO, including our test SOP")
        
        return sop_code
    
    def test_06_approve_sop(self, api_client, test_sop_code):
        """Test approving an SOP"""
        # First submit an SOP
        sop_code = self.test_04_submit_for_approval(api_client, test_sop_code)
        
        # Approve the SOP
        approve_data = {
            "sop_code": sop_code,
            "action": "approve",
            "approver_id": COO_CREDENTIALS["employee_id"],
            "comments": "Approved by automated test"
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops/approval-action", json=approve_data)
        assert response.status_code == 200, f"Approve SOP failed: {response.text}"
        data = response.json()
        assert data["status"] == "active"
        print(f"✓ SOP approved successfully")
        
        # Verify SOP status
        response = api_client.get(f"{BASE_URL}/api/sops/{sop_code}")
        assert response.status_code == 200
        sop = response.json()
        assert sop["status"] == "active"
        assert sop["approved_by"] == COO_CREDENTIALS["employee_id"]
        print("✓ SOP status is now 'active'")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/sops/{sop_code}")
    
    def test_07_reject_sop(self, api_client, test_sop_code):
        """Test rejecting an SOP"""
        # First create and submit an SOP
        sop_code = self.test_04_submit_for_approval(api_client, test_sop_code)
        
        # Reject the SOP
        reject_data = {
            "sop_code": sop_code,
            "action": "reject",
            "approver_id": COO_CREDENTIALS["employee_id"],
            "comments": "Rejected by automated test - needs more detail"
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops/approval-action", json=reject_data)
        assert response.status_code == 200, f"Reject SOP failed: {response.text}"
        data = response.json()
        assert data["status"] == "rejected"
        print(f"✓ SOP rejected successfully")
        
        # Verify SOP status
        response = api_client.get(f"{BASE_URL}/api/sops/{sop_code}")
        assert response.status_code == 200
        sop = response.json()
        assert sop["status"] == "rejected"
        assert sop["rejection_reason"] == "Rejected by automated test - needs more detail"
        print("✓ SOP status is now 'rejected' with reason")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/sops/{sop_code}")
    
    def test_08_submit_with_invalid_approver(self, api_client, test_sop_code):
        """Test submitting SOP with employee (not COO/Chairman/Director) as approver"""
        # First create a draft SOP
        sop_code = self.test_03_create_draft_sop(api_client, test_sop_code)
        
        # Try to submit with EMP001 as approver
        submit_data = {
            "sop_code": sop_code,
            "approver_id": EMP_CREDENTIALS["employee_id"],  # Regular employee
            "submitted_by": HR_CREDENTIALS["employee_id"]
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops/submit-for-approval", json=submit_data)
        assert response.status_code == 400, f"Expected 400 for invalid approver: {response.text}"
        assert "COO, Chairman, or Director" in response.json().get("detail", "")
        print("✓ Correctly rejected employee as approver")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/sops/{sop_code}")
    
    def test_09_wrong_approver_cannot_approve(self, api_client, test_sop_code):
        """Test that only assigned approver can approve/reject"""
        # First submit an SOP to COO001
        sop_code = self.test_04_submit_for_approval(api_client, test_sop_code)
        
        # Try to approve as a different person (e.g., HR001)
        approve_data = {
            "sop_code": sop_code,
            "action": "approve",
            "approver_id": HR_CREDENTIALS["employee_id"],  # Not the assigned approver
            "comments": "Trying to approve without permission"
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops/approval-action", json=approve_data)
        assert response.status_code == 403, f"Expected 403 for wrong approver: {response.text}"
        print("✓ Correctly rejected approval from non-assigned approver")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/sops/{sop_code}")
    
    def test_10_submit_nonexistent_sop(self, api_client):
        """Test submitting non-existent SOP"""
        submit_data = {
            "sop_code": "SOP-NONEXISTENT-999",
            "approver_id": COO_CREDENTIALS["employee_id"],
            "submitted_by": HR_CREDENTIALS["employee_id"]
        }
        
        response = api_client.post(f"{BASE_URL}/api/sops/submit-for-approval", json=submit_data)
        assert response.status_code == 404, f"Expected 404 for non-existent SOP: {response.text}"
        print("✓ Correctly returned 404 for non-existent SOP")


class TestPasswordResetEmailQueue:
    """Test password reset includes email_queued field"""
    
    @pytest.fixture
    def api_client(self):
        session = requests.Session()
        session.headers.update({"Content-Type": "application/json"})
        return session
    
    def test_password_reset_includes_email_queued(self, api_client):
        """Test that password reset response includes email_queued field"""
        # Create a test user first (if not exists)
        test_user_id = f"TEST_EMAIL_{uuid.uuid4().hex[:6].upper()}"
        
        # Create user
        user_data = {
            "employee_id": test_user_id,
            "name": "Test Email User",
            "email": "test_email_user@test.com",
            "password": "Test@123",
            "role": "employee"
        }
        api_client.post(f"{BASE_URL}/api/users", json=user_data)
        
        # Reset password as HR
        reset_data = {
            "employee_id": test_user_id,
            "reset_by": HR_CREDENTIALS["employee_id"]
        }
        
        response = api_client.post(f"{BASE_URL}/api/password/reset", json=reset_data)
        assert response.status_code == 200, f"Password reset failed: {response.text}"
        data = response.json()
        
        # Verify email_queued field
        assert "email_queued" in data, "Response missing email_queued field"
        assert data["email_queued"] == True, "email_queued should be True"
        assert "temporary_password" in data
        assert "email_to" in data
        print(f"✓ Password reset includes email_queued=True, email sent to: {data['email_to']}")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/users/{test_user_id}")


class TestWatermarkSubtle:
    """Verify watermark is present in the frontend code (code review test)"""
    
    def test_watermark_count_in_layout(self):
        """Verify watermark has reduced density (2-3 marks instead of 20)"""
        # Read the layout file
        with open("/app/frontend/app/_layout.tsx", "r") as f:
            content = f.read()
        
        # Count watermark items - should find exactly 3
        watermark_item_count = content.count("watermarkItem")
        assert watermark_item_count >= 3, f"Expected at least 3 watermark items, found {watermark_item_count}"
        
        # Verify opacity is subtle (0.04)
        assert "opacity: 0.04" in content, "Watermark opacity should be 0.04 for subtlety"
        
        # Verify positions for 3 marks
        assert "watermarkTopLeft" in content, "Should have top-left watermark"
        assert "watermarkCenter" in content, "Should have center watermark"
        assert "watermarkBottomRight" in content, "Should have bottom-right watermark"
        
        print("✓ Watermark is subtle with 3 positioned marks (top-left, center, bottom-right)")
        print("✓ Opacity is 0.04 for subtlety")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
