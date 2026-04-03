"""
Test SOP creation API - Backend tests for HR/Admin SOP management
Tests POST /api/sops endpoint functionality
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com').rstrip('/')


class TestSOPCreationAPI:
    """Test SOP creation endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.test_sop_codes = []
        yield
        # Cleanup: delete test SOPs
        for sop_code in self.test_sop_codes:
            try:
                requests.delete(f"{BASE_URL}/api/sops/{sop_code}")
            except:
                pass
    
    def test_health_check(self):
        """Test API health endpoint"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("PASS: Health check endpoint working")
    
    def test_get_sops_list(self):
        """Test GET /api/sops returns list of SOPs"""
        response = requests.get(f"{BASE_URL}/api/sops")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/sops returned {len(data)} SOPs")
    
    def test_create_sop_success(self):
        """Test POST /api/sops creates SOP successfully"""
        sop_code = f"SOP-TEST-{uuid.uuid4().hex[:8].upper()}"
        self.test_sop_codes.append(sop_code)
        
        payload = {
            "sop_code": sop_code,
            "title": "Test SOP for API Testing",
            "category": "store_operations",
            "department": "Retail",
            "country_scope": "Global",
            "description": "This is a test SOP created via API testing",
            "steps": [
                {"step_no": 1, "step_title": "Step 1", "step_description": "First step description"}
            ],
            "roles_applicable": ["employee", "manager"],
            "status": "draft",
            "version": "1.0"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/sops",
            json=payload,
            headers={"Content-Type": "application/json"}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify response data
        assert data["sop_code"] == sop_code
        assert data["title"] == payload["title"]
        assert data["category"] == payload["category"]
        assert data["department"] == payload["department"]
        assert data["country_scope"] == payload["country_scope"]
        assert data["description"] == payload["description"]
        assert data["status"] == payload["status"]
        assert data["version"] == payload["version"]
        assert len(data["steps"]) == 1
        assert data["steps"][0]["step_title"] == "Step 1"
        assert "employee" in data["roles_applicable"]
        assert "manager" in data["roles_applicable"]
        
        print(f"PASS: SOP {sop_code} created successfully")
        
        # Verify via GET
        get_response = requests.get(f"{BASE_URL}/api/sops/{sop_code}")
        assert get_response.status_code == 200
        get_data = get_response.json()
        assert get_data["sop_code"] == sop_code
        print(f"PASS: SOP {sop_code} persisted and retrievable via GET")
    
    def test_create_sop_duplicate_code_fails(self):
        """Test POST /api/sops fails for duplicate SOP code"""
        sop_code = f"SOP-DUP-{uuid.uuid4().hex[:8].upper()}"
        self.test_sop_codes.append(sop_code)
        
        payload = {
            "sop_code": sop_code,
            "title": "Test SOP",
            "category": "store_operations",
            "department": "Retail",
            "country_scope": "Global",
            "description": "Test description",
            "steps": [{"step_no": 1, "step_title": "Step 1", "step_description": "Desc"}],
            "roles_applicable": ["employee"],
            "status": "draft",
            "version": "1.0"
        }
        
        # Create first SOP
        response1 = requests.post(f"{BASE_URL}/api/sops", json=payload)
        assert response1.status_code == 200
        
        # Try to create duplicate
        response2 = requests.post(f"{BASE_URL}/api/sops", json=payload)
        assert response2.status_code == 400
        assert "already exists" in response2.json().get("detail", "").lower()
        
        print("PASS: Duplicate SOP code correctly rejected")
    
    def test_create_sop_with_all_categories(self):
        """Test SOP creation with different categories"""
        categories = ["store_operations", "sales", "inventory", "security", "finance", "hr", "customer_service"]
        
        for category in categories:
            sop_code = f"SOP-CAT-{category[:4].upper()}-{uuid.uuid4().hex[:4].upper()}"
            self.test_sop_codes.append(sop_code)
            
            payload = {
                "sop_code": sop_code,
                "title": f"Test SOP for {category}",
                "category": category,
                "department": "Retail",
                "country_scope": "Global",
                "description": f"Test SOP with category {category}",
                "steps": [{"step_no": 1, "step_title": "Step", "step_description": "Desc"}],
                "roles_applicable": ["employee"],
                "status": "draft",
                "version": "1.0"
            }
            
            response = requests.post(f"{BASE_URL}/api/sops", json=payload)
            assert response.status_code == 200, f"Failed for category {category}: {response.text}"
            assert response.json()["category"] == category
        
        print(f"PASS: SOP creation works for all {len(categories)} categories")
    
    def test_create_sop_with_multiple_steps(self):
        """Test SOP creation with multiple procedure steps"""
        sop_code = f"SOP-MULTI-{uuid.uuid4().hex[:8].upper()}"
        self.test_sop_codes.append(sop_code)
        
        steps = [
            {"step_no": 1, "step_title": "Preparation", "step_description": "Prepare the workspace"},
            {"step_no": 2, "step_title": "Execution", "step_description": "Execute the main task"},
            {"step_no": 3, "step_title": "Verification", "step_description": "Verify the results"},
            {"step_no": 4, "step_title": "Documentation", "step_description": "Document the process"}
        ]
        
        payload = {
            "sop_code": sop_code,
            "title": "Multi-step SOP",
            "category": "store_operations",
            "department": "Retail",
            "country_scope": "Global",
            "description": "SOP with multiple steps",
            "steps": steps,
            "roles_applicable": ["employee", "manager", "director"],
            "status": "active",
            "version": "1.0"
        }
        
        response = requests.post(f"{BASE_URL}/api/sops", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert len(data["steps"]) == 4
        assert data["steps"][0]["step_title"] == "Preparation"
        assert data["steps"][3]["step_title"] == "Documentation"
        
        print("PASS: SOP with 4 steps created successfully")
    
    def test_create_sop_with_different_statuses(self):
        """Test SOP creation with draft, active, archived statuses"""
        statuses = ["draft", "active", "archived"]
        
        for status in statuses:
            sop_code = f"SOP-STAT-{status[:3].upper()}-{uuid.uuid4().hex[:4].upper()}"
            self.test_sop_codes.append(sop_code)
            
            payload = {
                "sop_code": sop_code,
                "title": f"SOP with {status} status",
                "category": "hr",
                "department": "HR",
                "country_scope": "Global",
                "description": f"Test SOP with {status} status",
                "steps": [{"step_no": 1, "step_title": "Step", "step_description": "Desc"}],
                "roles_applicable": ["hr"],
                "status": status,
                "version": "1.0"
            }
            
            response = requests.post(f"{BASE_URL}/api/sops", json=payload)
            assert response.status_code == 200
            assert response.json()["status"] == status
        
        print(f"PASS: SOP creation works for all statuses: {statuses}")
    
    def test_get_sop_by_code(self):
        """Test GET /api/sops/{sop_code} retrieves correct SOP"""
        sop_code = f"SOP-GET-{uuid.uuid4().hex[:8].upper()}"
        self.test_sop_codes.append(sop_code)
        
        # Create SOP
        payload = {
            "sop_code": sop_code,
            "title": "Test SOP for GET",
            "category": "sales",
            "department": "Sales",
            "country_scope": "UAE",
            "description": "Test description for GET endpoint",
            "steps": [{"step_no": 1, "step_title": "Step 1", "step_description": "Desc"}],
            "roles_applicable": ["employee", "manager"],
            "status": "active",
            "version": "2.0"
        }
        
        requests.post(f"{BASE_URL}/api/sops", json=payload)
        
        # Get SOP
        response = requests.get(f"{BASE_URL}/api/sops/{sop_code}")
        assert response.status_code == 200
        data = response.json()
        
        assert data["sop_code"] == sop_code
        assert data["title"] == payload["title"]
        assert data["country_scope"] == "UAE"
        assert data["version"] == "2.0"
        
        print(f"PASS: GET /api/sops/{sop_code} returns correct data")
    
    def test_get_nonexistent_sop_returns_404(self):
        """Test GET /api/sops/{sop_code} returns 404 for non-existent SOP"""
        response = requests.get(f"{BASE_URL}/api/sops/SOP-NONEXISTENT-12345")
        assert response.status_code == 404
        print("PASS: GET for non-existent SOP returns 404")
    
    def test_hr_user_login(self):
        """Test HR001 user can login successfully"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "HR001", "password": "test123"},
            headers={"Content-Type": "application/json"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["employee_id"] == "HR001"
        assert data["user"]["role"] == "hr"
        
        print("PASS: HR001 user login successful with role 'hr'")
    
    def test_superadmin_login(self):
        """Test superadmin user can login successfully"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "superadmin", "password": "test123"},
            headers={"Content-Type": "application/json"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["employee_id"] == "superadmin"
        assert data["user"]["role"] == "superadmin"
        
        print("PASS: superadmin user login successful")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
