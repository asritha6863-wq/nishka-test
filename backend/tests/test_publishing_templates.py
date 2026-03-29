"""
Test Publishing Templates CRUD Feature
- POST /api/publishing-templates - Create a template with name, department, roles, branches
- GET /api/publishing-templates - List all templates sorted by newest first
- DELETE /api/publishing-templates/{template_id} - Delete a template
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestPublishingTemplates:
    """Publishing Templates CRUD tests"""
    
    created_template_ids = []  # Track templates for cleanup
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup before each test"""
        yield
        # Cleanup created templates after each test class
    
    @classmethod
    def teardown_class(cls):
        """Cleanup all test templates after tests complete"""
        for template_id in cls.created_template_ids:
            try:
                requests.delete(f"{BASE_URL}/api/publishing-templates/{template_id}")
            except:
                pass
    
    def test_01_create_template_basic(self):
        """Test creating a basic publishing template with department only"""
        payload = {
            "name": "TEST_Basic Template",
            "department": "Retail Sales",
            "roles": [],
            "branches": []
        }
        response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "template_id" in data, "Response should contain template_id"
        assert data["name"] == "TEST_Basic Template"
        assert data["department"] == "Retail Sales"
        assert data["roles"] == []
        assert data["branches"] == []
        assert data["created_by"] == "110"
        
        self.__class__.created_template_ids.append(data["template_id"])
        print(f"Created template: {data['template_id']}")
    
    def test_02_create_template_with_roles(self):
        """Test creating a template with department and roles"""
        payload = {
            "name": "TEST_Managers Only",
            "department": "Retail Sales",
            "roles": ["manager", "hod"],
            "branches": []
        }
        response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["name"] == "TEST_Managers Only"
        assert data["department"] == "Retail Sales"
        assert data["roles"] == ["manager", "hod"]
        assert data["branches"] == []
        
        self.__class__.created_template_ids.append(data["template_id"])
        print(f"Created template with roles: {data['template_id']}")
    
    def test_03_create_template_with_branches(self):
        """Test creating a template with department and branches"""
        payload = {
            "name": "TEST_HO Branch Only",
            "department": "Retail Sales",
            "roles": [],
            "branches": ["HO", "Al Barsha"]
        }
        response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["name"] == "TEST_HO Branch Only"
        assert data["department"] == "Retail Sales"
        assert data["roles"] == []
        assert data["branches"] == ["HO", "Al Barsha"]
        
        self.__class__.created_template_ids.append(data["template_id"])
        print(f"Created template with branches: {data['template_id']}")
    
    def test_04_create_template_full(self):
        """Test creating a template with department, roles, and branches"""
        payload = {
            "name": "TEST_Full Config Template",
            "department": "Retail Sales",
            "roles": ["employee", "manager"],
            "branches": ["HO", "Mussafah"]
        }
        response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["name"] == "TEST_Full Config Template"
        assert data["department"] == "Retail Sales"
        assert data["roles"] == ["employee", "manager"]
        assert data["branches"] == ["HO", "Mussafah"]
        assert "created_at" in data
        
        self.__class__.created_template_ids.append(data["template_id"])
        print(f"Created full template: {data['template_id']}")
    
    def test_05_list_templates(self):
        """Test listing all templates - should return newest first"""
        response = requests.get(f"{BASE_URL}/api/publishing-templates")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Check that our test templates are in the list
        template_names = [t["name"] for t in data]
        print(f"Found {len(data)} templates")
        
        # Verify templates have required fields
        if len(data) > 0:
            template = data[0]
            assert "template_id" in template
            assert "name" in template
            assert "department" in template
            assert "roles" in template
            assert "branches" in template
            assert "created_by" in template
            print(f"First template: {template['name']}")
    
    def test_06_list_templates_sorted_newest_first(self):
        """Test that templates are sorted by created_at descending (newest first)"""
        response = requests.get(f"{BASE_URL}/api/publishing-templates")
        assert response.status_code == 200
        
        data = response.json()
        if len(data) >= 2:
            # Check that templates are sorted by created_at descending
            for i in range(len(data) - 1):
                if "created_at" in data[i] and "created_at" in data[i+1]:
                    assert data[i]["created_at"] >= data[i+1]["created_at"], \
                        "Templates should be sorted newest first"
            print("Templates are sorted newest first")
    
    def test_07_delete_template(self):
        """Test deleting a template"""
        # First create a template to delete
        payload = {
            "name": "TEST_To Be Deleted",
            "department": "Retail Sales",
            "roles": [],
            "branches": []
        }
        create_response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        assert create_response.status_code == 200
        template_id = create_response.json()["template_id"]
        
        # Delete the template
        delete_response = requests.delete(f"{BASE_URL}/api/publishing-templates/{template_id}")
        assert delete_response.status_code == 200, f"Expected 200, got {delete_response.status_code}: {delete_response.text}"
        
        data = delete_response.json()
        assert data["message"] == "Template deleted"
        print(f"Deleted template: {template_id}")
        
        # Verify template is no longer in list
        list_response = requests.get(f"{BASE_URL}/api/publishing-templates")
        templates = list_response.json()
        template_ids = [t["template_id"] for t in templates]
        assert template_id not in template_ids, "Deleted template should not appear in list"
        print("Verified template no longer in list")
    
    def test_08_delete_nonexistent_template(self):
        """Test deleting a template that doesn't exist returns 404"""
        response = requests.delete(f"{BASE_URL}/api/publishing-templates/nonexistent-id-12345")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("Correctly returns 404 for nonexistent template")
    
    def test_09_create_template_missing_name(self):
        """Test creating a template without name fails validation"""
        payload = {
            "department": "Retail Sales",
            "roles": [],
            "branches": []
        }
        response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        # Should fail validation (422 Unprocessable Entity)
        assert response.status_code == 422, f"Expected 422, got {response.status_code}"
        print("Correctly validates missing name field")
    
    def test_10_create_template_missing_department(self):
        """Test creating a template without department fails validation"""
        payload = {
            "name": "TEST_No Department",
            "roles": [],
            "branches": []
        }
        response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        # Should fail validation (422 Unprocessable Entity)
        assert response.status_code == 422, f"Expected 422, got {response.status_code}"
        print("Correctly validates missing department field")


class TestPublishingTemplatesIntegration:
    """Integration tests for publishing templates with form publishing flow"""
    
    def test_template_data_structure_matches_publish_form(self):
        """Verify template data structure matches what publish form expects"""
        # Create a template
        payload = {
            "name": "TEST_Integration Template",
            "department": "Retail Sales",
            "roles": ["employee"],
            "branches": ["HO"]
        }
        create_response = requests.post(
            f"{BASE_URL}/api/publishing-templates?created_by=110",
            json=payload
        )
        assert create_response.status_code == 200
        template = create_response.json()
        
        # Verify structure matches what frontend expects for applyTemplate()
        assert "department" in template, "Template must have department for filter"
        assert "roles" in template, "Template must have roles array"
        assert "branches" in template, "Template must have branches array"
        assert isinstance(template["roles"], list), "roles must be a list"
        assert isinstance(template["branches"], list), "branches must be a list"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/publishing-templates/{template['template_id']}")
        print("Template structure matches publish form requirements")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
