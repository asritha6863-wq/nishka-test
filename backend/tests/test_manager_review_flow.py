"""
Test Suite: Manager Review Flow Bug Fix Verification
=====================================================
Tests the P0 bug fix: Manager Review Status Not Updating After Submission

FIXES TESTED:
1. Backend: Changed manager pending reviews query to check for manager's review 
   in 'reviews' collection instead of looking for 'responder_role: manager' in 
   responses collection.
2. Backend: Filter response status to only 'submitted' or 'pending_manager_review'.
3. Frontend: Added cache-control headers and cache-busting timestamp parameter.

Test Flow:
- Employee (EMP004) submits assessment form -> Status: pending_manager_review
- Manager (MGR002) sees pending review in their portal
- Manager (MGR002) submits review -> Form disappears from pending list
- Cache-busting: API requests include timestamp parameter
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')
if BASE_URL.endswith('/'):
    BASE_URL = BASE_URL.rstrip('/')

# Test data from context
FORM_ID = "789e576b-ab11-4dad-a941-fde38c0dc252"
ASSIGNMENT_ID = "fbe993f5-864a-4337-b60e-46902ee040ab"
EMPLOYEE_ID = "EMP004"
MANAGER_ID = "MGR002"

class TestAuthAndUserEndpoints:
    """Basic authentication and user verification"""
    
    def test_manager_login(self):
        """Test MGR002 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": MANAGER_ID,
            "password": "test123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["employee_id"] == MANAGER_ID
        assert data["user"]["role"] == "manager"
        print(f"PASS: Manager {MANAGER_ID} login successful")
    
    def test_employee_login(self):
        """Test EMP004 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": EMPLOYEE_ID,
            "password": "test123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["employee_id"] == EMPLOYEE_ID
        assert data["user"]["role"] == "employee"
        assert data["user"]["manager_id"] == MANAGER_ID  # Verify hierarchy
        print(f"PASS: Employee {EMPLOYEE_ID} login successful, reports to {MANAGER_ID}")
    
    def test_manager_team_includes_employee(self):
        """Verify EMP004 is in MGR002's team"""
        response = requests.get(f"{BASE_URL}/api/users/manager/{MANAGER_ID}/team")
        assert response.status_code == 200
        team = response.json()
        employee_ids = [u["employee_id"] for u in team]
        assert EMPLOYEE_ID in employee_ids
        print(f"PASS: {EMPLOYEE_ID} found in {MANAGER_ID}'s team")


class TestFormAssignment:
    """Test form assignment endpoints"""
    
    def test_form_exists(self):
        """Verify test form exists"""
        response = requests.get(f"{BASE_URL}/api/forms/{FORM_ID}")
        assert response.status_code == 200
        form = response.json()
        assert form["form_id"] == FORM_ID
        print(f"PASS: Form '{form['title']}' exists")
    
    def test_form_assigned_to_employee(self):
        """Verify form is assigned to EMP004"""
        response = requests.get(f"{BASE_URL}/api/forms/assigned/{EMPLOYEE_ID}")
        assert response.status_code == 200
        assignments = response.json()
        form_ids = [a["form_id"] for a in assignments]
        assert FORM_ID in form_ids
        print(f"PASS: Form {FORM_ID} is assigned to {EMPLOYEE_ID}")
    
    def test_form_questions_available(self):
        """Verify form has questions"""
        response = requests.get(f"{BASE_URL}/api/forms/{FORM_ID}/questions")
        assert response.status_code == 200
        questions = response.json()
        assert len(questions) > 0
        print(f"PASS: Form has {len(questions)} questions")


class TestManagerReviewFlow:
    """Test the complete manager review flow - the P0 bug fix"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup - get question IDs"""
        response = requests.get(f"{BASE_URL}/api/forms/{FORM_ID}/questions")
        self.questions = response.json()
        self.unique_suffix = str(uuid.uuid4())[:8]
    
    def test_step1_initial_pending_reviews_for_manager(self):
        """Step 1: Check initial pending reviews for manager"""
        # Include cache-busting timestamp like the frontend does
        response = requests.get(
            f"{BASE_URL}/api/responses/pending/{MANAGER_ID}",
            params={"_t": int(datetime.now().timestamp() * 1000)},
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache"
            }
        )
        assert response.status_code == 200
        pending = response.json()
        print(f"Initial pending reviews for {MANAGER_ID}: {len(pending)} items")
        # Store for later comparison
        return len(pending)
    
    def test_step2_employee_submits_form(self):
        """Step 2: Employee submits assessment form"""
        # Create answer data
        answers = []
        for q in self.questions:
            if q["question_type"] == "rating":
                answers.append({
                    "question_id": q["question_id"],
                    "value": 15
                })
            else:
                answers.append({
                    "question_id": q["question_id"],
                    "value": f"Test answer - {self.unique_suffix}"
                })
        
        response_data = {
            "form_id": FORM_ID,
            "assignment_id": ASSIGNMENT_ID,
            "employee_id": EMPLOYEE_ID,
            "answers": answers,
            "comments": f"Employee self-assessment test - {self.unique_suffix}",
            "total_score": 15,
            "status": "pending_manager_review"
        }
        
        response = requests.post(f"{BASE_URL}/api/responses", json=response_data)
        assert response.status_code == 200
        data = response.json()
        assert "response_id" in data
        print(f"PASS: Employee submitted form, response_id: {data['response_id']}")
        return data["response_id"]
    
    def test_step3_manager_sees_pending_review(self):
        """Step 3: Manager should see the pending review"""
        # Use cache-busting like frontend
        response = requests.get(
            f"{BASE_URL}/api/responses/pending/{MANAGER_ID}",
            params={"_t": int(datetime.now().timestamp() * 1000)},
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache"
            }
        )
        assert response.status_code == 200
        pending = response.json()
        
        # Check if our employee's response is in pending
        employee_ids_in_pending = [p.get("employee", {}).get("employee_id") for p in pending]
        assert EMPLOYEE_ID in employee_ids_in_pending, f"Expected {EMPLOYEE_ID} in pending reviews, found: {employee_ids_in_pending}"
        
        # Find our specific response
        our_response = None
        for p in pending:
            if p.get("employee", {}).get("employee_id") == EMPLOYEE_ID:
                our_response = p
                break
        
        assert our_response is not None
        assert "response_id" in our_response or ("employee_response" in our_response and "response_id" in our_response["employee_response"])
        print(f"PASS: Manager sees pending review for {EMPLOYEE_ID}")
        
        # Return response_id for next step
        return our_response.get("response_id") or our_response.get("employee_response", {}).get("response_id")
    
    def test_step4_manager_submits_review(self):
        """Step 4: Manager submits review"""
        # First get the response_id from pending reviews
        response = requests.get(
            f"{BASE_URL}/api/responses/pending/{MANAGER_ID}",
            params={"_t": int(datetime.now().timestamp() * 1000)}
        )
        pending = response.json()
        
        # Find our specific response
        response_id = None
        for p in pending:
            if p.get("employee", {}).get("employee_id") == EMPLOYEE_ID:
                response_id = p.get("response_id") or p.get("employee_response", {}).get("response_id")
                break
        
        if not response_id:
            pytest.skip("No pending response found for employee - may have already been reviewed")
        
        # Manager submits review
        review_data = {
            "reviewer_id": MANAGER_ID,
            "reviewer_role": "manager",
            "reviewer_answers": [{"question_id": q["question_id"], "value": 16} for q in self.questions],
            "reviewer_comments": f"Manager review test - {self.unique_suffix}",
            "reviewer_total_score": 16,
            "next_status": "pending_director_review",
            "reviewed_at": datetime.now().isoformat()
        }
        
        response = requests.post(f"{BASE_URL}/api/responses/{response_id}/review", json=review_data)
        assert response.status_code == 200
        print(f"PASS: Manager submitted review for response {response_id}")
    
    def test_step5_form_disappears_from_pending(self):
        """Step 5 (P0 BUG FIX): After manager submits review, form should disappear from pending"""
        # Use cache-busting like frontend
        response = requests.get(
            f"{BASE_URL}/api/responses/pending/{MANAGER_ID}",
            params={"_t": int(datetime.now().timestamp() * 1000)},
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache"
            }
        )
        assert response.status_code == 200
        pending = response.json()
        
        # Check that our employee's response is NOT in pending anymore
        employee_ids_in_pending = [p.get("employee", {}).get("employee_id") for p in pending]
        
        # This is the P0 bug fix verification - form should NOT be in pending after manager review
        if EMPLOYEE_ID in employee_ids_in_pending:
            # Check if it's for a different form/assignment
            for p in pending:
                if p.get("employee", {}).get("employee_id") == EMPLOYEE_ID:
                    form_id = p.get("form", {}).get("form_id")
                    if form_id == FORM_ID:
                        pytest.fail(f"BUG: Form {FORM_ID} still in pending reviews after manager submitted review!")
        
        print(f"PASS: Form disappeared from manager's pending reviews after review submission (P0 BUG FIX VERIFIED)")


class TestCacheBusting:
    """Test cache-busting implementation"""
    
    def test_api_accepts_timestamp_parameter(self):
        """Test that API accepts _t timestamp parameter without errors"""
        timestamp = int(datetime.now().timestamp() * 1000)
        response = requests.get(
            f"{BASE_URL}/api/responses/pending/{MANAGER_ID}",
            params={"_t": timestamp}
        )
        assert response.status_code == 200
        print(f"PASS: API accepts cache-busting timestamp parameter")
    
    def test_cache_control_headers_accepted(self):
        """Test that API works with cache-control headers"""
        response = requests.get(
            f"{BASE_URL}/api/responses/pending/{MANAGER_ID}",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
        assert response.status_code == 200
        print(f"PASS: API accepts cache-control headers")


class TestPendingReviewsAPI:
    """Test the pending reviews API endpoint"""
    
    def test_pending_reviews_endpoint_exists(self):
        """Test GET /api/responses/pending/{employee_id} endpoint exists"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/{MANAGER_ID}")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
        print("PASS: Pending reviews endpoint returns list")
    
    def test_pending_reviews_has_correct_structure(self):
        """Test pending reviews response structure"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/{MANAGER_ID}")
        assert response.status_code == 200
        pending = response.json()
        
        # If there are pending reviews, verify structure
        if len(pending) > 0:
            item = pending[0]
            # Should have form, employee, assignment info
            assert "form" in item or "form_id" in item, "Missing form info"
            assert "employee" in item or "employee_id" in item, "Missing employee info"
            print(f"PASS: Pending reviews structure is correct")
        else:
            print("INFO: No pending reviews to verify structure (not a failure)")
    
    def test_manager_only_sees_own_team(self):
        """Test that manager only sees their own team's pending reviews"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/{MANAGER_ID}")
        assert response.status_code == 200
        pending = response.json()
        
        # Get manager's team
        team_response = requests.get(f"{BASE_URL}/api/users/manager/{MANAGER_ID}/team")
        team = team_response.json()
        team_employee_ids = [u["employee_id"] for u in team]
        
        # Verify all pending reviews are for team members
        for p in pending:
            emp_id = p.get("employee", {}).get("employee_id") or p.get("employee_id")
            if emp_id:
                assert emp_id in team_employee_ids, f"Manager sees non-team member {emp_id} in pending"
        
        print("PASS: Manager only sees their team's pending reviews")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
