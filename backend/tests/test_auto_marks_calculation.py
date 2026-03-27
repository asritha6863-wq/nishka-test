"""
Test suite for auto-calculated marks feature in form creation
Tests: quantitative_weightage, qualitative_weightage, question_category, weightage % to max_marks conversion
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')

class TestAutoMarksCalculation:
    """Test auto-calculated marks based on weightage formula"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.created_form_ids = []
        yield
        # Cleanup - delete created forms
        for form_id in self.created_form_ids:
            try:
                requests.delete(f"{BASE_URL}/api/forms/{form_id}")
            except:
                pass
    
    def test_form_creation_with_weightage_fields(self):
        """Test POST /api/forms accepts quantitative_weightage, qualitative_weightage, and question_category"""
        payload = {
            "title": "TEST_Auto Marks Form 1",
            "description": "Testing auto-calculated marks feature",
            "form_type": "monthly",
            "quantitative_weightage": 80,
            "qualitative_weightage": 20,
            "questions": [
                {
                    "question_text": "Sales Target Achievement",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 16.0,  # (20/100) * 80 = 16
                    "weightage": 20,
                    "is_mandatory": True,
                    "order_index": 0
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=payload
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        self.created_form_ids.append(data["form_id"])
        
        # Verify weightage fields are stored correctly
        assert data["quantitative_weightage"] == 80.0, "quantitative_weightage should be 80"
        assert data["qualitative_weightage"] == 20.0, "qualitative_weightage should be 20"
        
        # Verify question has correct category and max_marks
        assert len(data["questions"]) == 1
        question = data["questions"][0]
        assert question["question_category"] == "quantitative", "question_category should be quantitative"
        assert question["max_marks"] == 16.0, "max_marks should be 16.0 (20% of 80)"
        assert question["weightage"] == 20.0, "weightage should be 20"
        
        print("✅ Form creation with weightage fields: PASSED")
    
    def test_marks_calculation_quantitative_question(self):
        """Test max_marks calculation for quantitative questions: (weightage/100) * quantitative_weightage"""
        # Formula: max_marks = (question_weightage_pct / 100) * category_total
        # For quantitative: category_total = (quantitative_weightage / 100) * 100 = quantitative_weightage
        # Example: 80% quantitative, 20% question weightage = (20/100) * 80 = 16 marks
        
        payload = {
            "title": "TEST_Quantitative Marks Calc",
            "description": "Testing quantitative marks calculation",
            "form_type": "quarterly",
            "quantitative_weightage": 70,  # 70 marks total for quantitative
            "qualitative_weightage": 30,
            "questions": [
                {
                    "question_text": "Q1: 30% of Quantitative",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 21.0,  # (30/100) * 70 = 21 marks
                    "weightage": 30,
                    "is_mandatory": True,
                    "order_index": 0
                },
                {
                    "question_text": "Q2: 40% of Quantitative",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 28.0,  # (40/100) * 70 = 28 marks
                    "weightage": 40,
                    "is_mandatory": True,
                    "order_index": 1
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=payload
        )
        
        assert response.status_code == 200
        data = response.json()
        self.created_form_ids.append(data["form_id"])
        
        q1 = data["questions"][0]
        q2 = data["questions"][1]
        
        assert q1["max_marks"] == 21.0, f"Q1 max_marks should be 21.0, got {q1['max_marks']}"
        assert q2["max_marks"] == 28.0, f"Q2 max_marks should be 28.0, got {q2['max_marks']}"
        
        print("✅ Quantitative marks calculation: PASSED")
    
    def test_marks_calculation_qualitative_question(self):
        """Test max_marks calculation for qualitative questions"""
        payload = {
            "title": "TEST_Qualitative Marks Calc",
            "description": "Testing qualitative marks calculation",
            "form_type": "monthly",
            "quantitative_weightage": 60,
            "qualitative_weightage": 40,  # 40 marks total for qualitative
            "questions": [
                {
                    "question_text": "Teamwork Assessment",
                    "question_type": "rating",
                    "question_category": "qualitative",
                    "max_marks": 20.0,  # (50/100) * 40 = 20 marks
                    "weightage": 50,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 0
                },
                {
                    "question_text": "Communication Skills",
                    "question_type": "rating",
                    "question_category": "qualitative",
                    "max_marks": 20.0,  # (50/100) * 40 = 20 marks
                    "weightage": 50,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 1
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=payload
        )
        
        assert response.status_code == 200
        data = response.json()
        self.created_form_ids.append(data["form_id"])
        
        q1 = data["questions"][0]
        q2 = data["questions"][1]
        
        assert q1["question_category"] == "qualitative"
        assert q2["question_category"] == "qualitative"
        assert q1["max_marks"] == 20.0, f"Q1 max_marks should be 20.0, got {q1['max_marks']}"
        assert q2["max_marks"] == 20.0, f"Q2 max_marks should be 20.0, got {q2['max_marks']}"
        
        print("✅ Qualitative marks calculation: PASSED")
    
    def test_mixed_question_categories(self):
        """Test form with both quantitative and qualitative questions"""
        payload = {
            "title": "TEST_Mixed Categories Form",
            "description": "Testing mixed quantitative/qualitative questions",
            "form_type": "annual",
            "quantitative_weightage": 80,  # 80 marks for quantitative
            "qualitative_weightage": 20,   # 20 marks for qualitative
            "questions": [
                {
                    "question_text": "Sales Target",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 40.0,  # (50/100) * 80 = 40
                    "weightage": 50,
                    "is_mandatory": True,
                    "order_index": 0
                },
                {
                    "question_text": "GP Target",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 40.0,  # (50/100) * 80 = 40
                    "weightage": 50,
                    "is_mandatory": True,
                    "order_index": 1
                },
                {
                    "question_text": "Customer Service",
                    "question_type": "rating",
                    "question_category": "qualitative",
                    "max_marks": 10.0,  # (50/100) * 20 = 10
                    "weightage": 50,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 2
                },
                {
                    "question_text": "Team Collaboration",
                    "question_type": "rating",
                    "question_category": "qualitative",
                    "max_marks": 10.0,  # (50/100) * 20 = 10
                    "weightage": 50,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 3
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=payload
        )
        
        assert response.status_code == 200
        data = response.json()
        self.created_form_ids.append(data["form_id"])
        
        # Calculate total max marks - should be 100
        total_marks = sum(q["max_marks"] for q in data["questions"])
        assert total_marks == 100.0, f"Total max_marks should be 100, got {total_marks}"
        
        # Verify categories
        quant_questions = [q for q in data["questions"] if q["question_category"] == "quantitative"]
        qual_questions = [q for q in data["questions"] if q["question_category"] == "qualitative"]
        
        assert len(quant_questions) == 2
        assert len(qual_questions) == 2
        
        quant_total = sum(q["max_marks"] for q in quant_questions)
        qual_total = sum(q["max_marks"] for q in qual_questions)
        
        assert quant_total == 80.0, f"Quantitative total should be 80, got {quant_total}"
        assert qual_total == 20.0, f"Qualitative total should be 20, got {qual_total}"
        
        print("✅ Mixed categories with correct marks distribution: PASSED")
    
    def test_default_weightage_values(self):
        """Test that default weightage values are applied (70% quant, 30% qual)"""
        # When quantitative_weightage and qualitative_weightage are not provided
        # they should default to 70 and 30 respectively
        
        payload = {
            "title": "TEST_Default Weightage Form",
            "description": "Testing default weightage values",
            "form_type": "monthly",
            "questions": [
                {
                    "question_text": "Test Question",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 14.0,  # (20/100) * 70 = 14 (using default 70%)
                    "weightage": 20,
                    "is_mandatory": True,
                    "order_index": 0
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=payload
        )
        
        assert response.status_code == 200
        data = response.json()
        self.created_form_ids.append(data["form_id"])
        
        # Should use default values
        assert data["quantitative_weightage"] == 70.0, "Default quantitative_weightage should be 70"
        assert data["qualitative_weightage"] == 30.0, "Default qualitative_weightage should be 30"
        
        print("✅ Default weightage values applied: PASSED")
    
    def test_verify_form_persisted_correctly(self):
        """Test GET /api/forms/{form_id} returns correct weightage data"""
        # Create form
        payload = {
            "title": "TEST_Persistence Check Form",
            "description": "Verifying data persistence",
            "form_type": "monthly",
            "quantitative_weightage": 75,
            "qualitative_weightage": 25,
            "questions": [
                {
                    "question_text": "Verification Question",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 15.0,  # (20/100) * 75 = 15
                    "weightage": 20,
                    "is_mandatory": True,
                    "order_index": 0
                }
            ]
        }
        
        create_response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=payload
        )
        
        assert create_response.status_code == 200
        created_data = create_response.json()
        form_id = created_data["form_id"]
        self.created_form_ids.append(form_id)
        
        # Fetch the form
        get_response = requests.get(f"{BASE_URL}/api/forms/{form_id}")
        assert get_response.status_code == 200
        
        fetched_data = get_response.json()
        
        # Verify persisted data matches
        assert fetched_data["quantitative_weightage"] == 75.0
        assert fetched_data["qualitative_weightage"] == 25.0
        assert len(fetched_data["questions"]) == 1
        assert fetched_data["questions"][0]["question_category"] == "quantitative"
        assert fetched_data["questions"][0]["max_marks"] == 15.0
        
        print("✅ Form data persisted correctly: PASSED")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
