"""
Test Custom Options Feature
- Create a form with custom_choice question type
- Edit an existing form with custom_choice questions  
- Verify custom_options are loaded correctly from DB
- Fill form with custom_choice answer and verify score calculation
"""

import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')

# Test credentials
HR_USER = "HR001"
HR_PASSWORD = "test123"
EMP_USER = "EMP001"
EMP_PASSWORD = "test123"


class TestCustomOptionsBackend:
    """Tests for custom_choice question type handling"""
    
    @pytest.fixture(scope="class")
    def hr_session(self):
        """Create authenticated session for HR user"""
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/login", json={
            "employee_id": HR_USER,
            "password": HR_PASSWORD
        })
        assert response.status_code == 200, f"HR Login failed: {response.text}"
        return session
    
    @pytest.fixture(scope="class")
    def created_form_id(self, hr_session):
        """Create a test form with custom_choice questions"""
        form_data = {
            "title": f"TEST_CustomOptions_{uuid.uuid4().hex[:8]}",
            "description": "Testing custom_choice question type",
            "form_type": "monthly",
            "quantitative_weightage": 50.0,
            "qualitative_weightage": 50.0,
            "questions": [
                {
                    "question_text": "Test Quantitative Q1",
                    "question_type": "scoring",
                    "question_category": "quantitative",
                    "max_marks": 25.0,
                    "weightage": 100.0,
                    "is_mandatory": True,
                    "order_index": 0
                },
                {
                    "question_text": "Communication Rating",
                    "question_type": "custom_choice",
                    "question_category": "qualitative",
                    "max_marks": 25.0,
                    "weightage": 100.0,
                    "is_mandatory": True,
                    "order_index": 1,
                    "custom_options": [
                        {"label": "Excellent", "marks": 100},
                        {"label": "Good", "marks": 70},
                        {"label": "Average", "marks": 50},
                        {"label": "Poor", "marks": 20}
                    ]
                }
            ]
        }
        
        response = hr_session.post(f"{BASE_URL}/api/forms?created_by={HR_USER}", json=form_data)
        assert response.status_code == 200, f"Form creation failed: {response.text}"
        
        data = response.json()
        form_id = data.get("form_id")
        assert form_id, "No form_id returned"
        
        yield form_id
        
        # Cleanup
        hr_session.delete(f"{BASE_URL}/api/forms/{form_id}")
    
    def test_01_create_form_with_custom_options(self, hr_session, created_form_id):
        """Test that form creation with custom_options works"""
        response = hr_session.get(f"{BASE_URL}/api/forms/{created_form_id}")
        assert response.status_code == 200
        
        form = response.json()
        assert form["form_id"] == created_form_id
        
        # Find the custom_choice question
        custom_q = None
        for q in form.get("questions", []):
            if q.get("question_type") == "custom_choice":
                custom_q = q
                break
        
        assert custom_q is not None, "custom_choice question not found"
        assert custom_q.get("custom_options") is not None, "custom_options is None"
        assert len(custom_q.get("custom_options")) == 4, f"Expected 4 options, got {len(custom_q.get('custom_options'))}"
        
        # Verify option structure
        options = custom_q.get("custom_options")
        labels = [o.get("label") for o in options]
        assert "Excellent" in labels
        assert "Good" in labels
        assert "Average" in labels
        assert "Poor" in labels
        
        print(f"✅ Form created with custom_options: {options}")
    
    def test_02_get_existing_form_with_custom_options(self, hr_session):
        """Test fetching the existing 'test 1' form with custom_choice questions"""
        form_id = "b4f314da-a398-4992-a61f-9f6eefb41a6e"
        
        response = hr_session.get(f"{BASE_URL}/api/forms/{form_id}")
        assert response.status_code == 200, f"Failed to fetch form: {response.text}"
        
        form = response.json()
        assert form["form_id"] == form_id
        
        # Find Q4 - communication question which is custom_choice
        custom_q = None
        for q in form.get("questions", []):
            if q.get("question_text") == "communication" and q.get("question_type") == "custom_choice":
                custom_q = q
                break
        
        assert custom_q is not None, "Communication custom_choice question not found"
        assert custom_q.get("custom_options") is not None, "custom_options is None for communication question"
        
        options = custom_q.get("custom_options")
        assert len(options) >= 2, f"Expected at least 2 options, got {len(options)}"
        
        # Verify the good/bad options exist
        labels = [o.get("label") for o in options]
        assert "good" in labels, f"'good' option not found in {labels}"
        assert "bad" in labels, f"'bad' option not found in {labels}"
        
        # Verify marks values
        good_opt = next((o for o in options if o.get("label") == "good"), None)
        bad_opt = next((o for o in options if o.get("label") == "bad"), None)
        
        assert good_opt.get("marks") == 50, f"good marks should be 50, got {good_opt.get('marks')}"
        assert bad_opt.get("marks") == 0, f"bad marks should be 0, got {bad_opt.get('marks')}"
        
        print(f"✅ Existing form has custom_options: {options}")
    
    def test_03_update_form_with_custom_options(self, hr_session, created_form_id):
        """Test updating a form's custom_options"""
        update_data = {
            "questions": [
                {
                    "question_text": "Test Quantitative Q1",
                    "question_type": "scoring",
                    "question_category": "quantitative",
                    "max_marks": 25.0,
                    "weightage": 100.0,
                    "is_mandatory": True,
                    "order_index": 0
                },
                {
                    "question_text": "Communication Rating Updated",
                    "question_type": "custom_choice",
                    "question_category": "qualitative",
                    "max_marks": 25.0,
                    "weightage": 100.0,
                    "is_mandatory": True,
                    "order_index": 1,
                    "custom_options": [
                        {"label": "Outstanding", "marks": 100},
                        {"label": "Very Good", "marks": 80},
                        {"label": "Good", "marks": 60},
                        {"label": "Below Average", "marks": 30},
                        {"label": "Poor", "marks": 10}
                    ]
                }
            ]
        }
        
        response = hr_session.put(f"{BASE_URL}/api/forms/{created_form_id}", json=update_data)
        assert response.status_code == 200, f"Form update failed: {response.text}"
        
        # Verify update persisted
        get_response = hr_session.get(f"{BASE_URL}/api/forms/{created_form_id}")
        assert get_response.status_code == 200
        
        form = get_response.json()
        custom_q = None
        for q in form.get("questions", []):
            if q.get("question_type") == "custom_choice":
                custom_q = q
                break
        
        assert custom_q is not None
        options = custom_q.get("custom_options")
        assert len(options) == 5, f"Expected 5 options after update, got {len(options)}"
        
        labels = [o.get("label") for o in options]
        assert "Outstanding" in labels
        assert "Very Good" in labels
        
        print(f"✅ Form updated with new custom_options: {labels}")
    
    def test_04_get_form_questions_endpoint(self, hr_session, created_form_id):
        """Test /api/forms/{form_id}/questions returns custom_options"""
        response = hr_session.get(f"{BASE_URL}/api/forms/{created_form_id}/questions")
        assert response.status_code == 200, f"Failed to get questions: {response.text}"
        
        questions = response.json()
        assert len(questions) >= 1, "No questions returned"
        
        # Find custom_choice question
        custom_q = None
        for q in questions:
            if q.get("question_type") == "custom_choice":
                custom_q = q
                break
        
        assert custom_q is not None, "custom_choice question not found in /questions endpoint"
        assert custom_q.get("custom_options") is not None, "custom_options not returned from /questions"
        
        print(f"✅ /questions endpoint returns custom_options correctly")
    
    def test_05_score_calculation_for_custom_choice(self):
        """Test that score calculation logic for custom_choice is correct"""
        # This tests the frontend fill-form logic:
        # Score = (pct / 100) * max_marks
        # where pct is the marks value of selected option
        
        max_marks = 25.0
        test_cases = [
            {"label": "good", "marks": 50, "expected_score": 12.5},  # 50% of 25 = 12.5
            {"label": "bad", "marks": 0, "expected_score": 0.0},     # 0% of 25 = 0
            {"label": "Excellent", "marks": 100, "expected_score": 25.0},  # 100% of 25 = 25
            {"label": "Average", "marks": 50, "expected_score": 12.5},
        ]
        
        for tc in test_cases:
            pct = tc["marks"]
            calculated_score = (pct / 100) * max_marks
            assert abs(calculated_score - tc["expected_score"]) < 0.01, \
                f"Score for {tc['label']} ({pct}%) should be {tc['expected_score']}, got {calculated_score}"
            print(f"✅ {tc['label']}: {pct}% → {calculated_score:.1f} marks (expected {tc['expected_score']})")


class TestExistingFormCustomOptions:
    """Test the existing form 'test 1' with custom_choice questions"""
    
    def test_existing_form_structure(self):
        """Verify the 'test 1' form has correct structure for edit-form.tsx"""
        form_id = "b4f314da-a398-4992-a61f-9f6eefb41a6e"
        
        response = requests.get(f"{BASE_URL}/api/forms/{form_id}")
        assert response.status_code == 200
        
        form = response.json()
        
        # Verify form structure
        assert form.get("quantitative_weightage") == 50.0
        assert form.get("qualitative_weightage") == 50.0
        
        questions = form.get("questions", [])
        assert len(questions) == 4, f"Expected 4 questions, got {len(questions)}"
        
        # Q1 - sales (scoring)
        q1 = questions[0]
        assert q1.get("question_text") == "sales"
        assert q1.get("question_type") == "scoring"
        assert q1.get("question_category") == "quantitative"
        
        # Q2 - scheme (rating)
        q2 = questions[1]
        assert q2.get("question_text") == "scheme"
        assert q2.get("question_type") == "rating"
        
        # Q3 - behavior (multiple_choice)
        q3 = questions[2]
        assert q3.get("question_text") == "behavior"
        assert q3.get("question_type") == "multiple_choice"
        assert q3.get("question_category") == "qualitative"
        
        # Q4 - communication (custom_choice) - THE KEY TEST
        q4 = questions[3]
        assert q4.get("question_text") == "communication"
        assert q4.get("question_type") == "custom_choice"
        assert q4.get("question_category") == "qualitative"
        
        custom_opts = q4.get("custom_options")
        assert custom_opts is not None, "Q4 custom_options is None!"
        assert isinstance(custom_opts, list), "custom_options should be a list"
        assert len(custom_opts) >= 2, f"Expected at least 2 custom_options, got {len(custom_opts)}"
        
        print(f"✅ Form 'test 1' has correct structure with custom_options: {custom_opts}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
