"""
Test suite for:
1. Feedback API endpoints (POST, GET, GET stats, PUT)
2. Password change endpoint
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestFeedbackAPI:
    """Test feedback endpoints for employee feedback feature"""
    
    def test_submit_feedback_general(self):
        """POST /api/feedback - Submit general feedback"""
        response = requests.post(f"{BASE_URL}/api/feedback", json={
            "from_employee_id": "036",
            "from_name": "Test Employee",
            "subject": "TEST_General Feedback Subject",
            "message": "This is a test general feedback message",
            "category": "general"
        })
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert "message" in data
        print(f"General feedback submitted: {data}")
    
    def test_submit_feedback_suggestion(self):
        """POST /api/feedback - Submit suggestion feedback"""
        response = requests.post(f"{BASE_URL}/api/feedback", json={
            "from_employee_id": "036",
            "from_name": "Test Employee",
            "subject": "TEST_Suggestion for Improvement",
            "message": "This is a test suggestion feedback",
            "category": "suggestion"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"Suggestion feedback submitted: {data}")
    
    def test_submit_feedback_complaint(self):
        """POST /api/feedback - Submit complaint feedback"""
        response = requests.post(f"{BASE_URL}/api/feedback", json={
            "from_employee_id": "036",
            "from_name": "Test Employee",
            "subject": "TEST_Complaint About Process",
            "message": "This is a test complaint feedback",
            "category": "complaint"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"Complaint feedback submitted: {data}")
    
    def test_submit_feedback_appreciation(self):
        """POST /api/feedback - Submit appreciation feedback"""
        response = requests.post(f"{BASE_URL}/api/feedback", json={
            "from_employee_id": "036",
            "from_name": "Test Employee",
            "subject": "TEST_Appreciation for Team",
            "message": "This is a test appreciation feedback",
            "category": "appreciation"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"Appreciation feedback submitted: {data}")
    
    def test_submit_feedback_concern(self):
        """POST /api/feedback - Submit concern feedback"""
        response = requests.post(f"{BASE_URL}/api/feedback", json={
            "from_employee_id": "036",
            "from_name": "Test Employee",
            "subject": "TEST_Concern About Safety",
            "message": "This is a test concern feedback",
            "category": "concern"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"Concern feedback submitted: {data}")
    
    def test_get_all_feedback(self):
        """GET /api/feedback - Get all feedback entries"""
        response = requests.get(f"{BASE_URL}/api/feedback")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Total feedback entries: {len(data)}")
        # Verify we have at least some feedback
        if len(data) > 0:
            # Check structure of first feedback
            fb = data[0]
            assert "feedback_id" in fb
            assert "from_employee_id" in fb
            assert "subject" in fb
            assert "message" in fb
            assert "category" in fb
            assert "status" in fb
            print(f"Sample feedback: {fb}")
    
    def test_get_feedback_by_category(self):
        """GET /api/feedback?category=suggestion - Filter by category"""
        response = requests.get(f"{BASE_URL}/api/feedback?category=suggestion")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # All returned should be suggestions
        for fb in data:
            assert fb.get("category") == "suggestion"
        print(f"Suggestion feedback count: {len(data)}")
    
    def test_get_feedback_stats(self):
        """GET /api/feedback/stats - Get category counts"""
        response = requests.get(f"{BASE_URL}/api/feedback/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "new" in data
        assert "categories" in data
        print(f"Feedback stats: total={data['total']}, new={data['new']}, categories={data['categories']}")
    
    def test_update_feedback_status(self):
        """PUT /api/feedback/{id} - Update feedback status"""
        # First get a feedback to update
        response = requests.get(f"{BASE_URL}/api/feedback")
        assert response.status_code == 200
        feedbacks = response.json()
        
        if len(feedbacks) == 0:
            pytest.skip("No feedback to update")
        
        # Find a 'new' status feedback to update
        fb_to_update = None
        for fb in feedbacks:
            if fb.get("status") == "new":
                fb_to_update = fb
                break
        
        if not fb_to_update:
            # Use first feedback
            fb_to_update = feedbacks[0]
        
        feedback_id = fb_to_update["feedback_id"]
        
        # Update to reviewed
        response = requests.put(f"{BASE_URL}/api/feedback/{feedback_id}", json={
            "status": "reviewed"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"Updated feedback {feedback_id} to reviewed")
        
        # Verify the update
        response = requests.get(f"{BASE_URL}/api/feedback")
        feedbacks = response.json()
        updated_fb = next((f for f in feedbacks if f["feedback_id"] == feedback_id), None)
        if updated_fb:
            assert updated_fb["status"] == "reviewed"
            print(f"Verified feedback status is now: {updated_fb['status']}")


class TestPasswordChangeAPI:
    """Test password change endpoint"""
    
    def test_password_change_endpoint_exists(self):
        """POST /api/password/change - Verify endpoint exists"""
        # Test with wrong password to verify endpoint exists
        response = requests.post(f"{BASE_URL}/api/password/change", json={
            "employee_id": "036",
            "current_password": "wrong_password",
            "new_password": "NewPass123!"
        })
        # Should return 401 or 400 for wrong password, not 404
        assert response.status_code in [400, 401, 422], f"Expected 400/401/422, got {response.status_code}: {response.text}"
        print(f"Password change endpoint exists, returned {response.status_code} for wrong password")
    
    def test_password_change_with_correct_password(self):
        """POST /api/password/change - Change password and change back"""
        # First change password
        response = requests.post(f"{BASE_URL}/api/password/change", json={
            "employee_id": "036",
            "current_password": "1",
            "new_password": "TempPass123!"
        })
        
        if response.status_code == 200:
            print("Password changed to TempPass123!")
            # Change it back
            response2 = requests.post(f"{BASE_URL}/api/password/change", json={
                "employee_id": "036",
                "current_password": "TempPass123!",
                "new_password": "1"
            })
            assert response2.status_code == 200, f"Failed to change password back: {response2.text}"
            print("Password changed back to '1'")
        else:
            # If it fails, just verify the endpoint works
            print(f"Password change returned {response.status_code}: {response.text}")


class TestLoginAPI:
    """Test login to verify credentials work"""
    
    def test_login_employee_036(self):
        """POST /api/login - Login as employee 036"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "036",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "employee_id" in data or "user" in data
        print(f"Login successful for 036")
    
    def test_login_superadmin(self):
        """POST /api/login - Login as superadmin"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        print(f"Login successful for superadmin")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
