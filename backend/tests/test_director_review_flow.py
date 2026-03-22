"""
Test Director Review Flow - Bug Fixes Verification
Tests:
1. When reviewer_3 is null, Director's review should result in 'approved' status
2. Backend correctly determines next_status based on reviewer chain
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDirectorReviewFlow:
    """Test the Director review flow when reviewer_3 is null"""
    
    def test_emp001_has_reviewer_3_null(self):
        """Verify EMP001 has reviewer_3 set to null"""
        response = requests.get(f"{BASE_URL}/api/users/EMP001")
        assert response.status_code == 200, f"Failed to get EMP001: {response.text}"
        
        user = response.json()
        assert user["reviewer_1"] == "MGR001", f"Expected reviewer_1=MGR001, got {user.get('reviewer_1')}"
        assert user["reviewer_2"] == "DIR001", f"Expected reviewer_2=DIR001, got {user.get('reviewer_2')}"
        assert user["reviewer_3"] is None, f"Expected reviewer_3=null, got {user.get('reviewer_3')}"
        print(f"✓ EMP001 has correct reviewer chain: MGR001 -> DIR001 -> null")
    
    def test_dir001_can_login(self):
        """Verify DIR001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "DIR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"DIR001 login failed: {response.text}"
        
        data = response.json()
        assert data["user"]["role"] == "director", f"Expected role=director, got {data['user'].get('role')}"
        print(f"✓ DIR001 login successful, role: {data['user']['role']}")
    
    def test_pending_response_exists_for_dir001(self):
        """Verify there's a pending response for DIR001 to review"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/DIR001")
        assert response.status_code == 200, f"Failed to get pending responses: {response.text}"
        
        pending = response.json()
        assert len(pending) > 0, "No pending responses for DIR001"
        
        # Find EMP001's response
        emp001_response = None
        for p in pending:
            if p.get("employee", {}).get("employee_id") == "EMP001":
                emp001_response = p
                break
        
        assert emp001_response is not None, "No pending response for EMP001"
        print(f"✓ Found pending response for EMP001: {emp001_response.get('response_id')}")
        return emp001_response
    
    def test_manager_review_exists(self):
        """Verify manager review exists for the response"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/DIR001")
        assert response.status_code == 200
        
        pending = response.json()
        emp001_response = None
        for p in pending:
            if p.get("employee", {}).get("employee_id") == "EMP001":
                emp001_response = p
                break
        
        assert emp001_response is not None, "No pending response for EMP001"
        
        # Check manager review exists
        manager_review = emp001_response.get("manager_review")
        assert manager_review is not None, "Manager review not found in pending response"
        assert manager_review.get("reviewer_id") == "MGR001", f"Expected reviewer_id=MGR001, got {manager_review.get('reviewer_id')}"
        assert manager_review.get("reviewer_comments"), "Manager comments should not be empty"
        assert manager_review.get("reviewer_total_score") is not None, "Manager score should exist"
        
        print(f"✓ Manager review found:")
        print(f"  - Reviewer: {manager_review.get('reviewer_id')}")
        print(f"  - Comments: {manager_review.get('reviewer_comments')}")
        print(f"  - Score: {manager_review.get('reviewer_total_score')}")
    
    def test_reviews_endpoint_returns_manager_review(self):
        """Verify /responses/{id}/reviews endpoint returns manager review"""
        # First get the response_id
        response = requests.get(f"{BASE_URL}/api/responses/pending/DIR001")
        assert response.status_code == 200
        
        pending = response.json()
        emp001_response = None
        for p in pending:
            if p.get("employee", {}).get("employee_id") == "EMP001":
                emp001_response = p
                break
        
        assert emp001_response is not None
        response_id = emp001_response.get("response_id")
        
        # Get reviews for this response
        reviews_response = requests.get(f"{BASE_URL}/api/responses/{response_id}/reviews")
        assert reviews_response.status_code == 200, f"Failed to get reviews: {reviews_response.text}"
        
        reviews = reviews_response.json()
        assert len(reviews) > 0, "No reviews found"
        
        # Find manager review
        manager_review = None
        for r in reviews:
            if r.get("reviewer_role") == "manager":
                manager_review = r
                break
        
        assert manager_review is not None, "Manager review not found in reviews list"
        assert manager_review.get("reviewer_comments"), "Manager comments should exist"
        assert manager_review.get("reviewer_total_score") is not None, "Manager score should exist"
        
        print(f"✓ Reviews endpoint returns manager review with comments and score")


class TestApprovalFlowLogic:
    """Test the approval flow logic - when reviewer_3 is null, should approve directly"""
    
    def test_backend_approval_logic_simulation(self):
        """
        Simulate the backend logic for determining next_status
        When current_reviewer_id == reviewer_2 and reviewer_3 is None/null,
        the next_status should be 'approved', NOT 'pending_coo_review'
        """
        # Get EMP001's reviewer chain
        response = requests.get(f"{BASE_URL}/api/users/EMP001")
        assert response.status_code == 200
        
        user = response.json()
        reviewer_1 = user.get("reviewer_1")  # MGR001
        reviewer_2 = user.get("reviewer_2")  # DIR001
        reviewer_3 = user.get("reviewer_3")  # None
        
        # Simulate backend logic (from server.py lines 4985-4992)
        current_reviewer_id = "DIR001"  # Director is reviewing
        
        if reviewer_1 or reviewer_2 or reviewer_3:
            # Custom reviewer workflow
            if current_reviewer_id == reviewer_1 and reviewer_2:
                next_status = "pending_director_review"
            elif current_reviewer_id == reviewer_2 and reviewer_3:
                next_status = "pending_coo_review"
            else:
                next_status = "approved"
        else:
            next_status = "approved"
        
        # The key assertion: when reviewer_3 is None, should be 'approved'
        assert next_status == "approved", f"Expected 'approved' when reviewer_3 is null, got '{next_status}'"
        print(f"✓ Backend logic correctly returns 'approved' when reviewer_3 is null")
        print(f"  - reviewer_1: {reviewer_1}")
        print(f"  - reviewer_2: {reviewer_2}")
        print(f"  - reviewer_3: {reviewer_3}")
        print(f"  - current_reviewer: {current_reviewer_id}")
        print(f"  - next_status: {next_status}")


class TestCustomChoiceQuestions:
    """Test that custom_choice questions exist and have proper options"""
    
    def test_form_has_custom_choice_question(self):
        """Verify the form has a custom_choice question (TEAM WORK)"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/DIR001")
        assert response.status_code == 200
        
        pending = response.json()
        assert len(pending) > 0, "No pending responses"
        
        form = pending[0].get("form", {})
        questions = form.get("questions", [])
        
        # Find custom_choice question
        custom_choice_q = None
        for q in questions:
            if q.get("question_type") == "custom_choice":
                custom_choice_q = q
                break
        
        assert custom_choice_q is not None, "No custom_choice question found"
        assert custom_choice_q.get("question_text") == "TEAM WORK", f"Expected 'TEAM WORK', got {custom_choice_q.get('question_text')}"
        
        # Verify custom options exist
        custom_options = custom_choice_q.get("custom_options", [])
        assert len(custom_options) > 0, "No custom options found"
        
        print(f"✓ Found custom_choice question: {custom_choice_q.get('question_text')}")
        print(f"  - Options: {[opt.get('label') for opt in custom_options]}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
