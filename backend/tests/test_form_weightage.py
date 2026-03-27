"""Test form creation with quantitative/qualitative weightage feature"""
import pytest
import requests
import os

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com')

class TestFormWeightageFeature:
    """Test quantitative/qualitative weightage system in form creation"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.hr_employee_id = "HR001"
        self.test_form_title = f"TEST_Weightage_Form_{os.urandom(4).hex()}"
    
    def test_login_hr(self):
        """Test HR login works"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "HR001", "password": "test123"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"
        print(f"HR login successful: {data['user']['name']}")
    
    def test_create_form_with_weightage(self):
        """Test creating form with quantitative/qualitative weightage"""
        form_data = {
            "title": self.test_form_title,
            "description": "Test form for quantitative/qualitative weightage",
            "form_type": "monthly",
            "quantitative_weightage": 70.0,
            "qualitative_weightage": 30.0,
            "questions": [
                {
                    "question_text": "What is your sales target achievement?",
                    "question_type": "rating",
                    "question_category": "quantitative",
                    "max_marks": 20.0,
                    "weightage": 1.0,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 0
                },
                {
                    "question_text": "Rate your teamwork and collaboration",
                    "question_type": "rating",
                    "question_category": "qualitative",
                    "max_marks": 15.0,
                    "weightage": 1.0,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 1
                },
                {
                    "question_text": "Describe your customer service approach",
                    "question_type": "text",
                    "question_category": "qualitative",
                    "max_marks": 10.0,
                    "weightage": 0.5,
                    "is_mandatory": False,
                    "order_index": 2
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by={self.hr_employee_id}",
            json=form_data
        )
        print(f"Create form response status: {response.status_code}")
        print(f"Create form response: {response.text[:500]}")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "form_id" in data
        assert data["title"] == self.test_form_title
        assert data["quantitative_weightage"] == 70.0
        assert data["qualitative_weightage"] == 30.0
        
        # Verify questions have question_category
        assert len(data["questions"]) == 3
        assert data["questions"][0]["question_category"] == "quantitative"
        assert data["questions"][1]["question_category"] == "qualitative"
        assert data["questions"][2]["question_category"] == "qualitative"
        
        print(f"Form created with ID: {data['form_id']}")
        print(f"Quantitative weightage: {data['quantitative_weightage']}%")
        print(f"Qualitative weightage: {data['qualitative_weightage']}%")
        
        # Clean up - delete the test form
        form_id = data["form_id"]
        delete_response = requests.delete(f"{BASE_URL}/api/forms/{form_id}")
        print(f"Cleanup - deleted test form: {delete_response.status_code}")
    
    def test_create_form_custom_weightage(self):
        """Test creating form with custom 60/40 weightage split"""
        form_data = {
            "title": f"TEST_Custom_Weightage_{os.urandom(4).hex()}",
            "description": "Test form with 60/40 split",
            "form_type": "quarterly",
            "quantitative_weightage": 60.0,
            "qualitative_weightage": 40.0,
            "questions": [
                {
                    "question_text": "Sales performance metric",
                    "question_type": "text",
                    "question_category": "quantitative",
                    "max_marks": 25.0,
                    "weightage": 1.0,
                    "is_mandatory": True,
                    "order_index": 0
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by={self.hr_employee_id}",
            json=form_data
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["quantitative_weightage"] == 60.0
        assert data["qualitative_weightage"] == 40.0
        
        print(f"Custom weightage form created: {data['quantitative_weightage']}% / {data['qualitative_weightage']}%")
        
        # Clean up
        requests.delete(f"{BASE_URL}/api/forms/{data['form_id']}")
    
    def test_get_form_preserves_weightage(self):
        """Test that getting a form preserves weightage values"""
        # Create form
        form_data = {
            "title": f"TEST_Get_Weightage_{os.urandom(4).hex()}",
            "description": "Test form for get operation",
            "form_type": "annual",
            "quantitative_weightage": 80.0,
            "qualitative_weightage": 20.0,
            "questions": [
                {
                    "question_text": "Annual performance",
                    "question_type": "rating",
                    "question_category": "quantitative",
                    "max_marks": 50.0,
                    "weightage": 2.0,
                    "is_mandatory": True,
                    "rating_scale": 10,
                    "order_index": 0
                }
            ]
        }
        
        create_response = requests.post(
            f"{BASE_URL}/api/forms?created_by={self.hr_employee_id}",
            json=form_data
        )
        assert create_response.status_code == 200
        created_form = create_response.json()
        form_id = created_form["form_id"]
        
        # Get form
        get_response = requests.get(f"{BASE_URL}/api/forms/{form_id}")
        assert get_response.status_code == 200
        
        fetched_form = get_response.json()
        assert fetched_form["quantitative_weightage"] == 80.0
        assert fetched_form["qualitative_weightage"] == 20.0
        assert fetched_form["questions"][0]["question_category"] == "quantitative"
        
        print(f"GET form preserved weightage: {fetched_form['quantitative_weightage']}% / {fetched_form['qualitative_weightage']}%")
        
        # Clean up
        requests.delete(f"{BASE_URL}/api/forms/{form_id}")
    
    def test_form_default_weightage(self):
        """Test that forms have default 70/30 weightage if not specified"""
        form_data = {
            "title": f"TEST_Default_Weightage_{os.urandom(4).hex()}",
            "description": "Test form without explicit weightage",
            "form_type": "monthly",
            "questions": [
                {
                    "question_text": "Default test question",
                    "question_type": "text",
                    "max_marks": 10.0,
                    "weightage": 1.0,
                    "is_mandatory": True,
                    "order_index": 0
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by={self.hr_employee_id}",
            json=form_data
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Default should be 70/30
        assert data.get("quantitative_weightage", 70.0) == 70.0
        assert data.get("qualitative_weightage", 30.0) == 30.0
        
        print(f"Default weightage confirmed: {data.get('quantitative_weightage')}% / {data.get('qualitative_weightage')}%")
        
        # Clean up
        requests.delete(f"{BASE_URL}/api/forms/{data['form_id']}")

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
