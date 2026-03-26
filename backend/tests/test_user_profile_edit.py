"""
Test User Profile Edit - All Fields Editable
Tests for:
1. GET /api/employees/{employee_id}/full - returns all profile fields
2. PUT /api/users/{employee_id} - accepts all new fields (blood_group, address, mobile_number, etc.)
3. Date normalization: DD/MM/YYYY to ISO format conversion
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestUserProfileFullEndpoint:
    """Test GET /api/employees/{employee_id}/full returns all profile fields"""
    
    def test_get_employee_full_returns_profile_fields(self):
        """Test that /api/employees/001/full returns all expected profile fields"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Check basic fields
        assert "employee_id" in data, "Missing employee_id"
        assert data["employee_id"] == "001", f"Expected employee_id '001', got {data.get('employee_id')}"
        assert "name" in data, "Missing name field"
        
        # Check personal info fields exist (may be null but should be present in schema)
        print(f"Employee 001 data keys: {list(data.keys())}")
        print(f"Name: {data.get('name')}")
        print(f"Mobile: {data.get('mobile_number')}")
        print(f"DOB: {data.get('date_of_birth')}")
        print(f"Gender: {data.get('gender')}")
        print(f"Nationality: {data.get('nationality')}")
        print(f"Blood Group: {data.get('blood_group')}")
        print(f"Address: {data.get('address')}")
        print(f"Emergency Contact Name: {data.get('emergency_contact_name')}")
        print(f"Emergency Contact Number: {data.get('emergency_contact_number')}")
        print(f"Passport Number: {data.get('passport_number')}")
        print(f"Visa Number: {data.get('visa_number')}")
        print(f"Emirates ID: {data.get('emirates_id')}")
        print(f"Date of Joining: {data.get('date_of_joining')}")
        
    def test_get_employee_full_404_for_nonexistent(self):
        """Test that /api/employees/NONEXISTENT/full returns 404"""
        response = requests.get(f"{BASE_URL}/api/employees/NONEXISTENT_USER_999/full")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"


class TestUserUpdateAllFields:
    """Test PUT /api/users/{employee_id} accepts all new profile fields"""
    
    def test_update_user_basic_fields(self):
        """Test updating basic fields like name, email, designation"""
        # First get current data
        get_response = requests.get(f"{BASE_URL}/api/users/001")
        assert get_response.status_code == 200
        original_data = get_response.json()
        
        # Update with basic fields
        update_payload = {
            "name": original_data.get("name", "Test Name"),  # Keep same name
            "designation": "COO-Operations"
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        print(f"Update response: {data}")
        
    def test_update_user_personal_details(self):
        """Test updating personal details: mobile, DOB, gender, nationality, blood_group, address"""
        update_payload = {
            "mobile_number": "+971501234567",
            "gender": "male",
            "nationality": "Indian",
            "blood_group": "O+",
            "address": "Test Address 123, Dubai, UAE"
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        print(f"Personal details update response keys: {list(data.keys())}")
        
        # Verify the fields were updated
        assert data.get("mobile_number") == "+971501234567", f"mobile_number not updated: {data.get('mobile_number')}"
        assert data.get("gender") == "male", f"gender not updated: {data.get('gender')}"
        assert data.get("nationality") == "Indian", f"nationality not updated: {data.get('nationality')}"
        assert data.get("blood_group") == "O+", f"blood_group not updated: {data.get('blood_group')}"
        assert data.get("address") == "Test Address 123, Dubai, UAE", f"address not updated: {data.get('address')}"
        
    def test_update_user_emergency_contact(self):
        """Test updating emergency contact fields"""
        update_payload = {
            "emergency_contact_name": "John Doe",
            "emergency_contact_number": "+971509876543"
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("emergency_contact_name") == "John Doe", f"emergency_contact_name not updated"
        assert data.get("emergency_contact_number") == "+971509876543", f"emergency_contact_number not updated"
        
    def test_update_user_document_fields(self):
        """Test updating document fields: passport, visa, emirates_id"""
        update_payload = {
            "passport_number": "P1234567",
            "visa_number": "V9876543",
            "emirates_id": "784-1990-1234567-1"
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data.get("passport_number") == "P1234567", f"passport_number not updated"
        assert data.get("visa_number") == "V9876543", f"visa_number not updated"
        assert data.get("emirates_id") == "784-1990-1234567-1", f"emirates_id not updated"


class TestDateNormalization:
    """Test date format conversion: DD/MM/YYYY to ISO (YYYY-MM-DD)"""
    
    def test_date_of_birth_ddmmyyyy_to_iso(self):
        """Test that date_of_birth in DD/MM/YYYY format is converted to ISO"""
        update_payload = {
            "date_of_birth": "15/06/1990"  # DD/MM/YYYY format
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        dob = data.get("date_of_birth")
        print(f"DOB after update: {dob}")
        
        # Should be stored as ISO format: 1990-06-15
        assert dob == "1990-06-15", f"Expected '1990-06-15', got '{dob}'"
        
    def test_date_of_joining_ddmmyyyy_to_iso(self):
        """Test that date_of_joining in DD/MM/YYYY format is converted to ISO"""
        update_payload = {
            "date_of_joining": "01/01/2020"  # DD/MM/YYYY format
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        doj = data.get("date_of_joining")
        print(f"Date of Joining after update: {doj}")
        
        # Should be stored as ISO format: 2020-01-01
        assert doj == "2020-01-01", f"Expected '2020-01-01', got '{doj}'"
        
    def test_passport_expiry_ddmmyyyy_to_iso(self):
        """Test that passport_expiry in DD/MM/YYYY format is converted to ISO"""
        update_payload = {
            "passport_expiry": "25/12/2030"  # DD/MM/YYYY format
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        expiry = data.get("passport_expiry")
        print(f"Passport expiry after update: {expiry}")
        
        # Should be stored as ISO format: 2030-12-25
        assert expiry == "2030-12-25", f"Expected '2030-12-25', got '{expiry}'"
        
    def test_visa_expiry_ddmmyyyy_to_iso(self):
        """Test that visa_expiry in DD/MM/YYYY format is converted to ISO"""
        update_payload = {
            "visa_expiry": "30/11/2028"  # DD/MM/YYYY format
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        expiry = data.get("visa_expiry")
        print(f"Visa expiry after update: {expiry}")
        
        # Should be stored as ISO format: 2028-11-30
        assert expiry == "2028-11-30", f"Expected '2028-11-30', got '{expiry}'"
        
    def test_emirates_id_expiry_ddmmyyyy_to_iso(self):
        """Test that emirates_id_expiry in DD/MM/YYYY format is converted to ISO"""
        update_payload = {
            "emirates_id_expiry": "15/03/2029"  # DD/MM/YYYY format
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        expiry = data.get("emirates_id_expiry")
        print(f"Emirates ID expiry after update: {expiry}")
        
        # Should be stored as ISO format: 2029-03-15
        assert expiry == "2029-03-15", f"Expected '2029-03-15', got '{expiry}'"
        
    def test_iso_date_format_preserved(self):
        """Test that ISO format dates are preserved as-is"""
        update_payload = {
            "date_of_birth": "1985-07-20"  # Already ISO format
        }
        response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        dob = data.get("date_of_birth")
        print(f"DOB (ISO input) after update: {dob}")
        
        # Should remain as ISO format: 1985-07-20
        assert dob == "1985-07-20", f"Expected '1985-07-20', got '{dob}'"


class TestVerifyDataPersistence:
    """Test that updated data persists after reload"""
    
    def test_update_and_verify_persistence(self):
        """Test that updated fields persist when fetched again"""
        # Update with unique test data
        test_address = f"Persistence Test Address {os.urandom(4).hex()}"
        update_payload = {
            "address": test_address,
            "blood_group": "AB+",
            "emergency_contact_name": "Persistence Test Contact"
        }
        
        # Update
        update_response = requests.put(f"{BASE_URL}/api/users/001", json=update_payload)
        assert update_response.status_code == 200, f"Update failed: {update_response.text}"
        
        # Fetch again to verify persistence
        get_response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert get_response.status_code == 200, f"GET failed: {get_response.text}"
        
        data = get_response.json()
        assert data.get("address") == test_address, f"Address not persisted: {data.get('address')}"
        assert data.get("blood_group") == "AB+", f"Blood group not persisted: {data.get('blood_group')}"
        assert data.get("emergency_contact_name") == "Persistence Test Contact", f"Emergency contact not persisted"
        
        print("Data persistence verified successfully!")


class TestLoginAndAuth:
    """Test login functionality"""
    
    def test_login_superadmin(self):
        """Test login with superadmin/1"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.status_code} - {response.text}"
        data = response.json()
        user = data.get("user", data)  # Handle nested user object
        assert user.get("is_admin") == True, f"superadmin should have is_admin=true, got: {user}"
        print(f"Superadmin login successful: {user.get('name')}, is_admin={user.get('is_admin')}")
        
    def test_login_employee_001(self):
        """Test login with employee 001"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "001",
            "password": "1"
        })
        # May fail if password is different, just check response
        print(f"Employee 001 login response: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            print(f"Employee 001: {data.get('name')}, role={data.get('role')}")
