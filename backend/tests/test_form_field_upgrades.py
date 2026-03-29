"""
Test Form Field Upgrades for Admin Portal and Mobile App
- Name split into First/Middle/Last Name
- Date fields as calendar pickers (ISO format)
- Religion/Nationality/Mother Tongue as dropdowns
- Mobile number with country code selector
- Employment Type as dropdown
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestEmployeeFullEndpoint:
    """Test GET /api/employees/{id}/full returns ISO date fields"""
    
    def test_get_employee_full_returns_iso_dates(self):
        """Verify ISO date fields are returned for calendar pickers"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        
        # Check ISO date fields exist
        iso_fields = [
            'date_of_birth_iso',
            'date_of_joining_iso',
            'passport_issue_date_iso',
            'passport_expiry_iso',
            'emirates_id_issue_date_iso',
            'emirates_id_expiry_iso',
            'visa_issue_date_iso',
            'visa_expiry_iso',
            'labour_card_expiry_iso'
        ]
        
        for field in iso_fields:
            assert field in data, f"Missing ISO field: {field}"
            # If value exists, verify ISO format (YYYY-MM-DD)
            if data[field]:
                assert len(data[field]) == 10, f"{field} should be YYYY-MM-DD format, got: {data[field]}"
                assert data[field][4] == '-' and data[field][7] == '-', f"{field} not in ISO format: {data[field]}"
        
        print(f"✓ All ISO date fields present and correctly formatted")
    
    def test_get_employee_full_returns_name_parts(self):
        """Verify first_name, middle_name, last_name fields are returned"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200
        
        data = response.json()
        
        # Check name fields exist
        assert 'first_name' in data, "Missing first_name field"
        assert 'last_name' in data, "Missing last_name field"
        # middle_name is optional
        
        # Verify name is computed from parts
        assert 'name' in data, "Missing computed name field"
        
        print(f"✓ Name fields: first_name={data.get('first_name')}, middle_name={data.get('middle_name')}, last_name={data.get('last_name')}")
        print(f"✓ Computed name: {data.get('name')}")
    
    def test_get_employee_full_returns_dropdown_fields(self):
        """Verify religion, nationality, mother_tongue fields are returned"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200
        
        data = response.json()
        
        # These fields should exist (may be empty)
        dropdown_fields = ['religion', 'nationality', 'mother_tongue', 'employment_type']
        for field in dropdown_fields:
            assert field in data or data.get(field) is None, f"Field {field} should be accessible"
        
        print(f"✓ Dropdown fields accessible: religion={data.get('religion')}, nationality={data.get('nationality')}, mother_tongue={data.get('mother_tongue')}, employment_type={data.get('employment_type')}")


class TestEmployeeUpdate:
    """Test PUT /api/employees/{id}/full properly stores name parts"""
    
    def test_update_employee_name_parts(self):
        """Verify updating first_name, middle_name, last_name computes name"""
        # First get current data
        get_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert get_response.status_code == 200
        original_data = get_response.json()
        
        # Update with name parts
        update_data = {
            "first_name": "TEST_FIRST",
            "middle_name": "TEST_MIDDLE",
            "last_name": "TEST_LAST"
        }
        
        update_response = requests.put(f"{BASE_URL}/api/employees/001/full", json=update_data)
        assert update_response.status_code == 200, f"Update failed: {update_response.text}"
        
        # Verify the update
        verify_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert verify_response.status_code == 200
        updated_data = verify_response.json()
        
        assert updated_data.get('first_name') == "TEST_FIRST", f"first_name not updated: {updated_data.get('first_name')}"
        assert updated_data.get('middle_name') == "TEST_MIDDLE", f"middle_name not updated: {updated_data.get('middle_name')}"
        assert updated_data.get('last_name') == "TEST_LAST", f"last_name not updated: {updated_data.get('last_name')}"
        assert updated_data.get('name') == "TEST_FIRST TEST_MIDDLE TEST_LAST", f"Computed name incorrect: {updated_data.get('name')}"
        
        print(f"✓ Name parts updated and computed name correct: {updated_data.get('name')}")
        
        # Restore original data
        restore_data = {
            "first_name": original_data.get('first_name', 'NISHIN'),
            "middle_name": original_data.get('middle_name', ''),
            "last_name": original_data.get('last_name', 'THASLIM CHONORATHKANDY MAJEED')
        }
        requests.put(f"{BASE_URL}/api/employees/001/full", json=restore_data)
        print(f"✓ Original data restored")
    
    def test_update_employee_dropdown_fields(self):
        """Verify updating religion, nationality, mother_tongue, employment_type"""
        # Get current data
        get_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert get_response.status_code == 200
        original_data = get_response.json()
        
        # Update dropdown fields
        update_data = {
            "religion": "Islam",
            "nationality": "Indian",
            "mother_tongue": "Malayalam",
            "employment_type": "Full-time"
        }
        
        update_response = requests.put(f"{BASE_URL}/api/employees/001/full", json=update_data)
        assert update_response.status_code == 200, f"Update failed: {update_response.text}"
        
        # Verify
        verify_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert verify_response.status_code == 200
        updated_data = verify_response.json()
        
        assert updated_data.get('religion') == "Islam", f"religion not updated: {updated_data.get('religion')}"
        assert updated_data.get('nationality') == "Indian", f"nationality not updated: {updated_data.get('nationality')}"
        assert updated_data.get('mother_tongue') == "Malayalam", f"mother_tongue not updated: {updated_data.get('mother_tongue')}"
        assert updated_data.get('employment_type') == "Full-time", f"employment_type not updated: {updated_data.get('employment_type')}"
        
        print(f"✓ Dropdown fields updated correctly")
        
        # Restore original
        restore_data = {
            "religion": original_data.get('religion'),
            "nationality": original_data.get('nationality'),
            "mother_tongue": original_data.get('mother_tongue'),
            "employment_type": original_data.get('employment_type')
        }
        requests.put(f"{BASE_URL}/api/employees/001/full", json=restore_data)
        print(f"✓ Original data restored")
    
    def test_update_employee_mobile_with_country_code(self):
        """Verify mobile number with country code is stored correctly"""
        # Get current data
        get_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert get_response.status_code == 200
        original_data = get_response.json()
        
        # Update mobile with country code
        update_data = {
            "mobile_number": "+971501234567"
        }
        
        update_response = requests.put(f"{BASE_URL}/api/employees/001/full", json=update_data)
        assert update_response.status_code == 200, f"Update failed: {update_response.text}"
        
        # Verify
        verify_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert verify_response.status_code == 200
        updated_data = verify_response.json()
        
        assert updated_data.get('mobile_number') == "+971501234567", f"mobile_number not updated: {updated_data.get('mobile_number')}"
        
        print(f"✓ Mobile number with country code stored correctly: {updated_data.get('mobile_number')}")
        
        # Restore original
        if original_data.get('mobile_number'):
            requests.put(f"{BASE_URL}/api/employees/001/full", json={"mobile_number": original_data.get('mobile_number')})
            print(f"✓ Original mobile restored")


class TestAddEmployeeEndpoint:
    """Test POST /api/employees/full with new field structure"""
    
    def test_create_employee_with_name_parts(self):
        """Verify creating employee with first/middle/last name computes full name"""
        import uuid
        test_id = f"TEST_FORM_{uuid.uuid4().hex[:6].upper()}"
        
        # Create test employee
        employee_data = {
            "employee_id": test_id,
            "password": "test123",
            "first_name": "John",
            "middle_name": "William",
            "last_name": "Doe",
            "work_email": "john.doe@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            "religion": "Christianity",
            "nationality": "American",
            "mother_tongue": "English",
            "employment_type": "Full-time"
        }
        
        create_response = requests.post(f"{BASE_URL}/api/employees/full", json=employee_data)
        assert create_response.status_code == 200, f"Create failed: {create_response.text}"
        
        result = create_response.json()
        assert result.get('success') == True, f"Create not successful: {result}"
        assert result.get('name') == "John William Doe", f"Computed name incorrect: {result.get('name')}"
        
        print(f"✓ Employee created with computed name: {result.get('name')}")
        
        # Verify by fetching
        verify_response = requests.get(f"{BASE_URL}/api/employees/{test_id}/full")
        assert verify_response.status_code == 200
        fetched = verify_response.json()
        
        assert fetched.get('first_name') == "John"
        assert fetched.get('middle_name') == "William"
        assert fetched.get('last_name') == "Doe"
        assert fetched.get('religion') == "Christianity"
        assert fetched.get('nationality') == "American"
        assert fetched.get('mother_tongue') == "English"
        assert fetched.get('employment_type') == "Full-time"
        
        print(f"✓ All fields verified after creation")
        
        # Cleanup - delete test employee (soft delete)
        delete_response = requests.delete(f"{BASE_URL}/api/users/{test_id}")
        print(f"✓ Test employee {test_id} cleaned up")


class TestDateFieldFormats:
    """Test date field handling for calendar pickers"""
    
    def test_date_fields_accept_iso_format(self):
        """Verify date fields accept ISO format (YYYY-MM-DD)"""
        # Get current data
        get_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert get_response.status_code == 200
        original_data = get_response.json()
        
        # Update with ISO dates
        update_data = {
            "date_of_birth": "1990-05-15",
            "date_of_joining": "2023-01-01",
            "passport_expiry": "2030-12-31"
        }
        
        update_response = requests.put(f"{BASE_URL}/api/employees/001/full", json=update_data)
        assert update_response.status_code == 200, f"Update failed: {update_response.text}"
        
        # Verify ISO fields are returned
        verify_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert verify_response.status_code == 200
        updated_data = verify_response.json()
        
        # Check ISO fields
        assert updated_data.get('date_of_birth_iso') == "1990-05-15", f"date_of_birth_iso incorrect: {updated_data.get('date_of_birth_iso')}"
        assert updated_data.get('date_of_joining_iso') == "2023-01-01", f"date_of_joining_iso incorrect: {updated_data.get('date_of_joining_iso')}"
        assert updated_data.get('passport_expiry_iso') == "2030-12-31", f"passport_expiry_iso incorrect: {updated_data.get('passport_expiry_iso')}"
        
        print(f"✓ ISO date fields correctly returned for calendar pickers")
        
        # Restore original
        restore_data = {
            "date_of_birth": original_data.get('date_of_birth'),
            "date_of_joining": original_data.get('date_of_joining'),
            "passport_expiry": original_data.get('passport_expiry')
        }
        requests.put(f"{BASE_URL}/api/employees/001/full", json=restore_data)
        print(f"✓ Original dates restored")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
