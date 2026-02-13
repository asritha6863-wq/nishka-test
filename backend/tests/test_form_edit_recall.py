"""
Backend Tests for HR Form Edit and Recall Bug Fixes
Tests:
- P0 Bug Fix: HR should see both Edit and Resubmit buttons for recalled forms
- P0 Bug Fix: PUT /api/forms/{form_id} endpoint for updating forms
- P0 Bug Fix: GET /api/forms/{form_id} returns form details for edit page
- P1: Form workflow transitions (draft -> pending -> approved -> published -> recalled)
"""

import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://performance-tracker-34.preview.emergentagent.com')

# Test form ID - recalled form for testing (hr testing form)
TEST_RECALLED_FORM_ID = "3cf32f49-8a02-461c-907e-b628af122670"


class TestHRLogin:
    """Test HR authentication"""
    
    def test_hr_login(self):
        """HR001 can login successfully"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"HR login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"
        assert data["user"]["employee_id"] == "HR001"
        print(f"PASS: HR001 login successful, role={data['user']['role']}")


class TestGetFormForEdit:
    """Test GET /api/forms/{form_id} endpoint for loading form in edit page"""
    
    def test_get_recalled_form(self):
        """GET /api/forms/{form_id} returns recalled form with all details"""
        response = requests.get(f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}")
        assert response.status_code == 200, f"Failed to get form: {response.text}"
        
        form = response.json()
        assert form["form_id"] == TEST_RECALLED_FORM_ID
        assert form["status"] == "recalled"
        assert "title" in form
        assert "description" in form
        assert "questions" in form
        assert isinstance(form["questions"], list)
        assert len(form["questions"]) >= 1
        
        # Check question structure
        question = form["questions"][0]
        assert "question_id" in question
        assert "question_text" in question
        assert "question_type" in question
        assert "max_marks" in question
        
        print(f"PASS: GET recalled form - title='{form['title']}', status={form['status']}, questions={len(form['questions'])}")
    
    def test_get_form_not_found(self):
        """GET /api/forms/{form_id} returns 404 for non-existent form"""
        response = requests.get(f"{BASE_URL}/api/forms/non-existent-form-id-12345")
        assert response.status_code == 404
        print("PASS: GET non-existent form returns 404")


class TestUpdateForm:
    """Test PUT /api/forms/{form_id} endpoint for updating forms"""
    
    def test_update_form_title_description(self):
        """PUT /api/forms/{form_id} updates title and description"""
        # Get current form first
        response = requests.get(f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}")
        original_form = response.json()
        
        # Update with new values
        update_data = {
            "title": f"Test Update - {datetime.now().strftime('%H:%M:%S')}",
            "description": "Updated description via test"
        }
        
        response = requests.put(
            f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}",
            json=update_data
        )
        assert response.status_code == 200, f"Failed to update form: {response.text}"
        
        updated_form = response.json()
        assert updated_form["title"] == update_data["title"]
        assert updated_form["description"] == update_data["description"]
        
        # Restore original values
        requests.put(f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}", json={
            "title": original_form["title"],
            "description": original_form["description"]
        })
        
        print(f"PASS: PUT form updated title and description successfully")
    
    def test_update_form_questions(self):
        """PUT /api/forms/{form_id} updates questions"""
        # Get current form first
        response = requests.get(f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}")
        original_form = response.json()
        original_questions = original_form.get("questions", [])
        
        # Update questions with modified text
        modified_questions = []
        for q in original_questions:
            modified_q = {
                "question_id": q["question_id"],
                "question_text": f"TEST: {q['question_text']}",
                "question_type": q["question_type"],
                "max_marks": q["max_marks"],
                "weightage": q["weightage"],
                "is_mandatory": q.get("is_mandatory", True),
                "order_index": q.get("order_index", 0)
            }
            if q["question_type"] == "rating":
                modified_q["rating_scale"] = q.get("rating_scale", 5)
            modified_questions.append(modified_q)
        
        update_data = {
            "questions": modified_questions
        }
        
        response = requests.put(
            f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}",
            json=update_data
        )
        assert response.status_code == 200, f"Failed to update form questions: {response.text}"
        
        updated_form = response.json()
        assert "questions" in updated_form
        assert len(updated_form["questions"]) == len(modified_questions)
        
        # Verify questions were updated
        for i, q in enumerate(updated_form["questions"]):
            if i < len(original_questions):
                assert q["question_text"].startswith("TEST:")
        
        # Restore original questions
        requests.put(f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}", json={
            "questions": original_questions
        })
        
        print(f"PASS: PUT form updated questions successfully (count={len(modified_questions)})")
    
    def test_update_form_not_found(self):
        """PUT /api/forms/{form_id} returns 404 for non-existent form"""
        response = requests.put(
            f"{BASE_URL}/api/forms/non-existent-form-12345",
            json={"title": "Test"}
        )
        assert response.status_code == 404
        print("PASS: PUT non-existent form returns 404")


class TestFormStatusWorkflow:
    """Test form status transitions and display logic"""
    
    def test_get_all_forms_includes_recalled(self):
        """GET /api/forms returns forms with recalled status"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200
        
        forms = response.json()
        recalled_forms = [f for f in forms if f["status"] == "recalled"]
        
        assert len(recalled_forms) >= 1, "Expected at least one recalled form"
        
        # Check recalled form has required fields for UI
        recalled_form = recalled_forms[0]
        assert "form_id" in recalled_form
        assert "title" in recalled_form
        assert "description" in recalled_form
        assert "questions" in recalled_form
        assert recalled_form["status"] == "recalled"
        
        print(f"PASS: GET /api/forms returns {len(recalled_forms)} recalled form(s)")
    
    def test_get_forms_by_status(self):
        """GET /api/forms?status={status} filters by status"""
        # Test different statuses
        for status in ["draft", "pending_approval", "approved", "published", "recalled"]:
            response = requests.get(f"{BASE_URL}/api/forms?status={status}")
            assert response.status_code == 200
            
            forms = response.json()
            if forms:
                # All returned forms should have the requested status
                for form in forms:
                    assert form["status"] == status
        
        print("PASS: GET /api/forms?status filters correctly")
    
    def test_recalled_form_has_recall_info(self):
        """Recalled form has recalled_at and recalled_by fields"""
        response = requests.get(f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}")
        assert response.status_code == 200
        
        form = response.json()
        assert form["status"] == "recalled"
        assert "recalled_at" in form
        assert "recalled_by" in form
        assert form["recalled_by"] is not None
        
        print(f"PASS: Recalled form has recall info - recalled_by={form['recalled_by']}")


class TestResubmitForm:
    """Test resubmit form endpoint for recalled/rejected forms"""
    
    def test_resubmit_endpoint_exists(self):
        """POST /api/forms/{form_id}/resubmit endpoint exists"""
        # Just verify endpoint returns appropriate response (not 404)
        response = requests.post(
            f"{BASE_URL}/api/forms/{TEST_RECALLED_FORM_ID}/resubmit",
            params={"submitted_by": "HR001"}
        )
        # Should be 200 or 400 (already pending) - not 404
        assert response.status_code in [200, 400], f"Resubmit endpoint issue: {response.status_code} - {response.text}"
        print(f"PASS: Resubmit endpoint exists and responds correctly")


class TestDraftFormWorkflow:
    """Test draft form displays Edit + Submit for Approval buttons"""
    
    def test_get_draft_forms(self):
        """GET /api/forms returns draft forms with correct fields"""
        response = requests.get(f"{BASE_URL}/api/forms?status=draft")
        assert response.status_code == 200
        
        forms = response.json()
        print(f"Found {len(forms)} draft forms")
        
        if forms:
            draft_form = forms[0]
            assert draft_form["status"] == "draft"
            assert "form_id" in draft_form
            assert "title" in draft_form
            assert "questions" in draft_form
            print(f"PASS: Draft form found - title='{draft_form['title']}'")
        else:
            print("INFO: No draft forms currently in system")


class TestApprovedFormWorkflow:
    """Test approved form displays Publish Form button"""
    
    def test_get_approved_forms(self):
        """GET /api/forms returns approved forms ready to publish"""
        response = requests.get(f"{BASE_URL}/api/forms?status=approved")
        assert response.status_code == 200
        
        forms = response.json()
        print(f"Found {len(forms)} approved forms")
        
        if forms:
            approved_form = forms[0]
            assert approved_form["status"] == "approved"
            assert "approved_by" in approved_form
            print(f"PASS: Approved form found - title='{approved_form['title']}', approved_by={approved_form['approved_by']}")
        else:
            print("INFO: No approved forms currently in system")


class TestPublishedFormWorkflow:
    """Test published form displays Published status"""
    
    def test_get_published_forms(self):
        """GET /api/forms returns published forms"""
        response = requests.get(f"{BASE_URL}/api/forms?status=published")
        assert response.status_code == 200
        
        forms = response.json()
        assert len(forms) >= 1, "Expected at least one published form"
        
        published_form = forms[0]
        assert published_form["status"] == "published"
        assert "published_at" in published_form
        
        print(f"PASS: Found {len(forms)} published forms")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
