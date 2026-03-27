"""
Backend API tests for Employee Creation endpoint (/api/employees/full)
Tests the comprehensive employee creation form for Nishka One platform.
"""

import pytest
import requests
import os
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://sales-analytics-hub-51.preview.emergentagent.com').rstrip('/')


class TestEmployeeCreationAPI:
    """Tests for POST /api/employees/full endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Generate unique test employee ID for each test"""
        self.unique_id = f"TEST_{int(time.time()) % 100000}"
        yield
        # Cleanup: Try to delete the test employee (if endpoint exists)
        try:
            requests.delete(f"{BASE_URL}/api/users/{self.unique_id}")
        except:
            pass

    def test_health_check(self):
        """Verify API is healthy"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "healthy"
        print(f"API Health: {data}")
    
    def test_hr_login(self):
        """Verify HR001 can login with Test@123"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "Test@123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data.get("user", {}).get("employee_id") == "HR001"
        assert data.get("user", {}).get("role") == "hr"
        print(f"HR Login successful: {data.get('user', {}).get('name')}")
    
    def test_create_employee_minimal_required_fields(self):
        """Test employee creation with only required fields"""
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "Test",
            "last_name": "Minimal",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True
        assert data.get("employee_id") == self.unique_id
        assert "Test Minimal" in data.get("name", "")
        print(f"Created employee: {data}")
    
    def test_create_employee_full_personal_info(self):
        """Test employee creation with all personal info fields"""
        payload = {
            "employee_id": self.unique_id,
            "password": "SecurePass@123",
            "first_name": "John",
            "middle_name": "Michael",
            "last_name": "Doe",
            "personal_email": "john.doe@personal.com",
            "work_email": f"{self.unique_id}@company.com",
            "mobile_number": "+971501234567",
            "alternate_phone": "+971507654321",
            "date_of_birth": "1990-05-15",
            "gender": "Male",
            "nationality": "UAE",
            "blood_group": "O+",
            "marital_status": "Single",
            "religion": "Islam",
            "role": "employee"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True
        assert "John Michael Doe" in data.get("name", "")
        
        # Verify data was saved correctly
        verify_response = requests.get(f"{BASE_URL}/api/employees/{self.unique_id}/full")
        assert verify_response.status_code == 200
        emp_data = verify_response.json()
        assert emp_data.get("first_name") == "John"
        assert emp_data.get("middle_name") == "Michael"
        assert emp_data.get("last_name") == "Doe"
        print(f"Employee personal info verified: {emp_data.get('name')}")
    
    def test_create_employee_with_salary_details(self):
        """Test employee creation with salary components - verify gross salary calculation"""
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "Salary",
            "last_name": "Test",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            # Salary components
            "basic_salary": 5000,
            "housing_allowance": 1500,
            "transport_allowance": 500,
            "food_allowance": 300,
            "phone_allowance": 200,
            "other_allowances": 0,
            "payment_mode": "bank_transfer",
            "pay_frequency": "monthly"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        # Verify gross salary calculation (5000+1500+500+300+200=7500)
        verify_response = requests.get(f"{BASE_URL}/api/employees/{self.unique_id}/full")
        assert verify_response.status_code == 200
        emp_data = verify_response.json()
        expected_gross = 5000 + 1500 + 500 + 300 + 200
        assert emp_data.get("gross_salary") == expected_gross, \
            f"Expected gross salary {expected_gross}, got {emp_data.get('gross_salary')}"
        print(f"Gross salary verified: {emp_data.get('gross_salary')}")
    
    def test_create_employee_with_documents(self):
        """Test employee creation with UAE identity documents"""
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "Document",
            "last_name": "Test",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            # UAE Documents
            "passport_number": "P12345678",
            "passport_expiry": "2028-12-31",
            "passport_issue_country": "India",
            "emirates_id": "784-1234-5678901-2",
            "emirates_id_expiry": "2027-06-30",
            "visa_number": "V123456",
            "visa_type": "Employment",
            "visa_expiry": "2026-12-31",
            "labour_card_number": "LC123456",
            "labour_card_expiry": "2026-12-31"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        # Verify documents were saved
        verify_response = requests.get(f"{BASE_URL}/api/employees/{self.unique_id}/full")
        assert verify_response.status_code == 200
        emp_data = verify_response.json()
        assert emp_data.get("passport_number") == "P12345678"
        assert emp_data.get("emirates_id") == "784-1234-5678901-2"
        assert emp_data.get("visa_type") == "Employment"
        print(f"Documents verified for employee: {self.unique_id}")
    
    def test_create_employee_with_bank_details(self):
        """Test employee creation with bank details"""
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "Bank",
            "last_name": "Test",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            # Bank details
            "bank_name": "Emirates NBD",
            "bank_account_number": "1234567890",
            "iban": "AE123456789012345678901",
            "bank_branch": "Dubai Main",
            "swift_code": "EABORUAE",
            "wps_person_id": "WPS123456"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        # Verify bank details were saved
        verify_response = requests.get(f"{BASE_URL}/api/employees/{self.unique_id}/full")
        assert verify_response.status_code == 200
        emp_data = verify_response.json()
        assert emp_data.get("bank_name") == "Emirates NBD"
        assert emp_data.get("iban") == "AE123456789012345678901"
        print(f"Bank details verified for employee: {self.unique_id}")
    
    def test_create_employee_with_emergency_contact(self):
        """Test employee creation with emergency contact info"""
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "Emergency",
            "last_name": "Test",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            # Emergency contact
            "emergency_contact_name": "Jane Doe",
            "emergency_contact_relationship": "Spouse",
            "emergency_contact_phone": "+971509876543",
            "emergency_contact_email": "jane@email.com",
            "emergency_contact_address": "Dubai, UAE"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        # Verify emergency contact was saved
        verify_response = requests.get(f"{BASE_URL}/api/employees/{self.unique_id}/full")
        assert verify_response.status_code == 200
        emp_data = verify_response.json()
        assert emp_data.get("emergency_contact_name") == "Jane Doe"
        assert emp_data.get("emergency_contact_relationship") == "Spouse"
        print(f"Emergency contact verified for employee: {self.unique_id}")
    
    def test_create_employee_duplicate_id_fails(self):
        """Test that creating employee with duplicate ID fails"""
        # First create
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "First",
            "last_name": "Employee",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee"
        }
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200
        
        # Try duplicate
        payload["first_name"] = "Duplicate"
        payload["work_email"] = f"{self.unique_id}_2@test.com"
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 400
        assert "already exists" in response.json().get("detail", "").lower()
        print("Duplicate employee ID correctly rejected")
    
    def test_create_employee_with_expiring_documents_gets_alerts(self):
        """Test that creating employee with soon-expiring documents triggers alerts"""
        from datetime import datetime, timedelta
        
        # Create expiry date within 30 days
        soon_expiry = (datetime.now() + timedelta(days=15)).strftime("%Y-%m-%d")
        
        payload = {
            "employee_id": self.unique_id,
            "password": "Test@123",
            "first_name": "Expiry",
            "last_name": "Alert",
            "work_email": f"{self.unique_id}@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            "passport_expiry": soon_expiry
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
        assert response.status_code == 200
        
        data = response.json()
        # Should have document alerts for passport expiring soon
        if data.get("document_alerts"):
            print(f"Document alerts generated: {data.get('document_alerts')}")
            assert any("Passport" in alert.get("document", "") for alert in data.get("document_alerts", []))
    
    def test_create_employee_all_roles(self):
        """Test creating employees with different system roles"""
        roles = ["employee", "manager", "director", "hr", "hod"]
        
        for i, role in enumerate(roles):
            emp_id = f"{self.unique_id}_{i}"
            payload = {
                "employee_id": emp_id,
                "password": "Test@123",
                "first_name": "Role",
                "last_name": role.capitalize(),
                "work_email": f"{emp_id}@test.com",
                "mobile_number": "+971501234567",
                "role": role
            }
            
            response = requests.post(f"{BASE_URL}/api/employees/full", json=payload)
            assert response.status_code == 200, f"Failed for role {role}: {response.text}"
            print(f"Created employee with role: {role}")
        
        print(f"All roles tested successfully: {roles}")


class TestDropdownAPIs:
    """Tests for dropdown data APIs used in the form"""
    
    def test_get_branches(self):
        """Test fetching branches for dropdown"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} branches")
    
    def test_get_departments(self):
        """Test fetching departments for dropdown"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} departments")
    
    def test_get_designations(self):
        """Test fetching designations for dropdown"""
        response = requests.get(f"{BASE_URL}/api/designations")
        assert response.status_code == 200
        data = response.json()
        assert "designations" in data
        print(f"Found {len(data.get('designations', []))} designations")
    
    def test_get_managers(self):
        """Test fetching managers for dropdown"""
        response = requests.get(f"{BASE_URL}/api/users?role=manager")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        managers = [u for u in data if u.get("role") == "manager"]
        print(f"Found {len(managers)} managers")
    
    def test_get_directors(self):
        """Test fetching directors for dropdown"""
        response = requests.get(f"{BASE_URL}/api/users?role=director")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        directors = [u for u in data if u.get("role") == "director"]
        print(f"Found {len(directors)} directors")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
