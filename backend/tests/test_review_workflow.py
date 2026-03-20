"""
Test Multi-Level Assessment Review Workflow
Tests: Employee submits -> Manager reviews -> Director reviews -> Completion

Workflow:
1. Employee (EMP001) submits form -> status: pending_manager_review
2. Manager (MGR001) reviews -> status: pending_director_review
3. Director (DIR001) reviews -> status: approved
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
EMPLOYEE_CREDS = {"employee_id": "EMP001", "password": "test123"}
MANAGER_CREDS = {"employee_id": "MGR001", "password": "test123"}
DIRECTOR_CREDS = {"employee_id": "DIR001", "password": "test123"}


class TestLoginAllRoles:
    """Test login for all three roles"""
    
    def test_employee_login(self):
        """Test EMP001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=EMPLOYEE_CREDS)
        assert response.status_code == 200, f"Employee login failed: {response.text}"
        data = response.json()
        assert data["user"]["employee_id"] == "EMP001"
        assert data["user"]["role"] == "employee"
        assert data["user"]["manager_id"] == "MGR001"
        print(f"✓ Employee login successful: {data['user']['name']}")
    
    def test_manager_login(self):
        """Test MGR001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=MANAGER_CREDS)
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        data = response.json()
        assert data["user"]["employee_id"] == "MGR001"
        assert data["user"]["role"] == "manager"
        print(f"✓ Manager login successful: {data['user']['name']}")
    
    def test_director_login(self):
        """Test DIR001 can login"""
        response = requests.post(f"{BASE_URL}/api/login", json=DIRECTOR_CREDS)
        assert response.status_code == 200, f"Director login failed: {response.text}"
        data = response.json()
        assert data["user"]["employee_id"] == "DIR001"
        assert data["user"]["role"] == "director"
        print(f"✓ Director login successful: {data['user']['name']}")


class TestMyFormsEndpoint:
    """Test /responses/my-forms endpoint for employee"""
    
    def test_employee_my_forms(self):
        """Test employee can see their assigned forms"""
        response = requests.get(f"{BASE_URL}/api/responses/my-forms?employee_id=EMP001&role=employee")
        assert response.status_code == 200, f"My forms failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Expected list of forms"
        print(f"✓ Employee has {len(data)} forms assigned")
        
        # Check if LAST TEST form is present
        form_titles = [f.get('form', {}).get('title', '') for f in data]
        print(f"  Forms: {form_titles}")


class TestPendingReviewsEndpoint:
    """Test /responses/pending/{employee_id} endpoint"""
    
    def test_manager_pending_reviews(self):
        """Test manager can see pending reviews from their team"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/MGR001")
        assert response.status_code == 200, f"Pending reviews failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Expected list of pending reviews"
        print(f"✓ Manager has {len(data)} pending reviews")
        
        if len(data) > 0:
            first = data[0]
            print(f"  First pending: {first.get('employee', {}).get('name')} - {first.get('form', {}).get('title')}")
            print(f"  Response ID: {first.get('response_id')}")
            return first.get('response_id')
        return None
    
    def test_director_pending_reviews(self):
        """Test director can see pending reviews"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/DIR001")
        assert response.status_code == 200, f"Director pending reviews failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Expected list of pending reviews"
        print(f"✓ Director has {len(data)} pending reviews")


class TestReviewSubmission:
    """Test the review submission workflow"""
    
    @pytest.fixture
    def existing_response_id(self):
        """Get an existing response that needs manager review"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/MGR001")
        if response.status_code == 200:
            data = response.json()
            if len(data) > 0:
                return data[0].get('response_id')
        return None
    
    def test_get_response_details(self, existing_response_id):
        """Test getting response details for review"""
        if not existing_response_id:
            pytest.skip("No pending response found for testing")
        
        response = requests.get(f"{BASE_URL}/api/responses/{existing_response_id}")
        assert response.status_code == 200, f"Get response failed: {response.text}"
        data = response.json()
        
        assert "response_id" in data or "form_id" in data
        print(f"✓ Response details retrieved: status={data.get('status')}")
        print(f"  Employee: {data.get('employee_id')}")
        print(f"  Total Score: {data.get('total_score')}")
    
    def test_get_response_reviews(self, existing_response_id):
        """Test getting existing reviews for a response"""
        if not existing_response_id:
            pytest.skip("No pending response found for testing")
        
        response = requests.get(f"{BASE_URL}/api/responses/{existing_response_id}/reviews")
        assert response.status_code == 200, f"Get reviews failed: {response.text}"
        data = response.json()
        
        assert isinstance(data, list)
        print(f"✓ Found {len(data)} existing reviews for this response")
        for review in data:
            print(f"  - {review.get('reviewer_role')}: score={review.get('reviewer_total_score')}")


class TestFullWorkflow:
    """Test complete multi-level review workflow"""
    
    def test_workflow_step1_employee_submission_status(self):
        """Verify employee's submission has correct status"""
        # Get pending reviews for manager
        response = requests.get(f"{BASE_URL}/api/responses/pending/MGR001")
        assert response.status_code == 200
        data = response.json()
        
        if len(data) == 0:
            pytest.skip("No pending submissions from employees")
        
        # Check the response status
        response_id = data[0].get('response_id')
        emp_response = data[0].get('employee_response', {})
        
        print(f"✓ Employee submission found:")
        print(f"  Response ID: {response_id}")
        print(f"  Employee Score: {emp_response.get('total_score')}")
        print(f"  Submitted At: {emp_response.get('submitted_at')}")
        
        # Verify response details
        detail_resp = requests.get(f"{BASE_URL}/api/responses/{response_id}")
        if detail_resp.status_code == 200:
            detail = detail_resp.json()
            status = detail.get('status')
            print(f"  Current Status: {status}")
            assert status in ['submitted', 'pending_manager_review'], f"Unexpected status: {status}"
    
    def test_workflow_step2_manager_review_submission(self):
        """Test manager can submit a review"""
        # Get pending reviews for manager
        response = requests.get(f"{BASE_URL}/api/responses/pending/MGR001")
        assert response.status_code == 200
        data = response.json()
        
        if len(data) == 0:
            pytest.skip("No pending submissions for manager to review")
        
        response_id = data[0].get('response_id')
        form = data[0].get('form', {})
        questions = form.get('questions', [])
        
        # Build review data
        review_data = {
            "response_id": response_id,
            "reviewer_id": "MGR001",
            "reviewer_role": "manager",
            "reviewer_answers": [
                {"question_id": q.get('question_id'), "value": 80}
                for q in questions
            ],
            "reviewer_comments": f"Manager review test - {datetime.now().isoformat()}",
            "reviewer_total_score": 80,
            "next_status": "pending_director_review"
        }
        
        # Submit review
        review_resp = requests.post(
            f"{BASE_URL}/api/responses/{response_id}/review",
            json=review_data
        )
        
        assert review_resp.status_code == 200, f"Manager review submission failed: {review_resp.text}"
        result = review_resp.json()
        
        print(f"✓ Manager review submitted successfully")
        print(f"  Next Status: {result.get('next_status')}")
        
        # Verify status changed
        assert result.get('next_status') == 'pending_director_review', \
            f"Expected pending_director_review, got {result.get('next_status')}"
    
    def test_workflow_step3_director_sees_pending(self):
        """Test director can see the form after manager review"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/DIR001")
        assert response.status_code == 200
        data = response.json()
        
        print(f"✓ Director pending reviews: {len(data)}")
        
        # Look for EMP001's submission
        emp001_pending = [d for d in data if d.get('employee', {}).get('employee_id') == 'EMP001']
        print(f"  EMP001 submissions pending director review: {len(emp001_pending)}")
        
        if len(emp001_pending) > 0:
            pending = emp001_pending[0]
            print(f"  Form: {pending.get('form', {}).get('title')}")
            print(f"  Response ID: {pending.get('response_id')}")
            
            # Check if manager review is included
            mgr_review = pending.get('manager_review')
            if mgr_review:
                print(f"  Manager Score: {mgr_review.get('reviewer_total_score')}")


class TestReviewFormEndpoints:
    """Test endpoints used by review-form.tsx"""
    
    def test_get_form_questions(self):
        """Test getting form questions for review"""
        # First get a form_id from pending reviews
        response = requests.get(f"{BASE_URL}/api/responses/pending/MGR001")
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No pending reviews to test")
        
        form_id = response.json()[0].get('form', {}).get('form_id')
        
        # Get questions
        q_response = requests.get(f"{BASE_URL}/api/forms/{form_id}/questions")
        assert q_response.status_code == 200, f"Get questions failed: {q_response.text}"
        questions = q_response.json()
        
        assert isinstance(questions, list)
        print(f"✓ Form has {len(questions)} questions")
        for q in questions:
            print(f"  - {q.get('question_text')[:50]}... (type: {q.get('question_type')})")
    
    def test_get_user_details(self):
        """Test getting user details for review display"""
        response = requests.get(f"{BASE_URL}/api/users/EMP001")
        assert response.status_code == 200, f"Get user failed: {response.text}"
        data = response.json()
        
        assert data.get('employee_id') == 'EMP001'
        assert data.get('name') is not None
        print(f"✓ User details: {data.get('name')} ({data.get('role')})")
    
    def test_get_next_approver(self):
        """Test getting next approver info"""
        response = requests.get(f"{BASE_URL}/api/next-approver/EMP001")
        assert response.status_code == 200, f"Get next approver failed: {response.text}"
        data = response.json()
        
        print(f"✓ Next approver for EMP001: {data.get('name')} ({data.get('role')})")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
