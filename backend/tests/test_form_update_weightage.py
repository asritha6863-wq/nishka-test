"""
Test suite for Form Update (PUT /api/forms/{id}) with weightage fields
Tests: quantitative_weightage, qualitative_weightage, question_category updates
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')


class TestFormUpdateWithWeightage:
    """Test PUT /api/forms/{id} with new weightage fields"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data - create a form to update"""
        self.created_form_ids = []
        
        # Create a test form first
        create_payload = {
            "title": "TEST_Form_For_Update",
            "description": "Form to test update functionality",
            "form_type": "monthly",
            "quantitative_weightage": 70,
            "qualitative_weightage": 30,
            "questions": [
                {
                    "question_text": "Initial Question",
                    "question_type": "rating",
                    "question_category": "quantitative",
                    "max_marks": 70.0,
                    "weightage": 100,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 0
                }
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/forms?created_by=HR001",
            json=create_payload
        )
        
        if response.status_code == 200:
            self.test_form_id = response.json()["form_id"]
            self.created_form_ids.append(self.test_form_id)
        else:
            pytest.skip("Could not create test form")
        
        yield
        
        # Cleanup
        for form_id in self.created_form_ids:
            try:
                requests.delete(f"{BASE_URL}/api/forms/{form_id}")
            except:
                pass
    
    def test_update_form_with_new_weightage_values(self):
        """Test PUT /api/forms/{id} can update quantitative_weightage and qualitative_weightage"""
        update_payload = {
            "title": "TEST_Updated_Form",
            "description": "Updated description",
            "quantitative_weightage": 80,
            "qualitative_weightage": 20
        }
        
        response = requests.put(
            f"{BASE_URL}/api/forms/{self.test_form_id}",
            json=update_payload
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["quantitative_weightage"] == 80.0, "quantitative_weightage should be updated to 80"
        assert data["qualitative_weightage"] == 20.0, "qualitative_weightage should be updated to 20"
        assert data["title"] == "TEST_Updated_Form", "title should be updated"
        
        print("✅ Update form with new weightage values: PASSED")
    
    def test_update_form_questions_with_category(self):
        """Test PUT /api/forms/{id} can update questions with question_category"""
        update_payload = {
            "questions": [
                {
                    "question_text": "Updated Quantitative Question",
                    "question_type": "rating",
                    "question_category": "quantitative",
                    "max_marks": 50.0,
                    "weightage": 50,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 0
                },
                {
                    "question_text": "New Qualitative Question",
                    "question_type": "rating",
                    "question_category": "qualitative",
                    "max_marks": 30.0,
                    "weightage": 100,
                    "is_mandatory": True,
                    "rating_scale": 5,
                    "order_index": 1
                }
            ]
        }
        
        response = requests.put(
            f"{BASE_URL}/api/forms/{self.test_form_id}",
            json=update_payload
        )
        
        assert response.status_code == 200
        
        data = response.json()
        assert len(data["questions"]) == 2, "Should have 2 questions after update"
        
        quant_q = [q for q in data["questions"] if q["question_category"] == "quantitative"]
        qual_q = [q for q in data["questions"] if q["question_category"] == "qualitative"]
        
        assert len(quant_q) == 1, "Should have 1 quantitative question"
        assert len(qual_q) == 1, "Should have 1 qualitative question"
        
        print("✅ Update form questions with category: PASSED")
    
    def test_update_preserves_existing_fields(self):
        """Test partial update preserves existing fields"""
        # First set specific values
        requests.put(
            f"{BASE_URL}/api/forms/{self.test_form_id}",
            json={
                "title": "TEST_Preserve_Test",
                "quantitative_weightage": 65,
                "qualitative_weightage": 35
            }
        )
        
        # Now update only description
        response = requests.put(
            f"{BASE_URL}/api/forms/{self.test_form_id}",
            json={
                "description": "Only updating description"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Title and weightages should be preserved
        assert data["title"] == "TEST_Preserve_Test", "title should be preserved"
        assert data["quantitative_weightage"] == 65.0, "quantitative_weightage should be preserved"
        assert data["qualitative_weightage"] == 35.0, "qualitative_weightage should be preserved"
        assert data["description"] == "Only updating description", "description should be updated"
        
        print("✅ Partial update preserves existing fields: PASSED")
    
    def test_verify_updated_form_persisted(self):
        """Test GET after PUT returns correct updated values"""
        # Update form
        update_payload = {
            "title": "TEST_Persistence_Check",
            "quantitative_weightage": 55,
            "qualitative_weightage": 45,
            "questions": [
                {
                    "question_text": "Persistence Test Question",
                    "question_type": "text",
                    "question_category": "qualitative",
                    "max_marks": 45.0,
                    "weightage": 100,
                    "is_mandatory": True,
                    "order_index": 0
                }
            ]
        }
        
        put_response = requests.put(
            f"{BASE_URL}/api/forms/{self.test_form_id}",
            json=update_payload
        )
        assert put_response.status_code == 200
        
        # Fetch to verify persistence
        get_response = requests.get(f"{BASE_URL}/api/forms/{self.test_form_id}")
        assert get_response.status_code == 200
        
        data = get_response.json()
        assert data["title"] == "TEST_Persistence_Check"
        assert data["quantitative_weightage"] == 55.0
        assert data["qualitative_weightage"] == 45.0
        assert len(data["questions"]) == 1
        assert data["questions"][0]["question_category"] == "qualitative"
        
        print("✅ Updated form persisted correctly: PASSED")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
