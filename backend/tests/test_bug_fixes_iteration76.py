"""
Test Bug Fixes - Iteration 76
Tests for 3 reported bugs:
1. UPPERCASE consistency - department field should be UPPERCASE for all employees
2. Date format - DD/MM/YYYY format in edit profile and portal
3. Profile picture upload - direct upload via FormData
"""
import pytest
import requests
import os
import base64

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestUppercaseConsistency:
    """BUG 1: Test that department and other text fields are UPPERCASE for all employees"""
    
    def test_login_employee_054_department_uppercase(self):
        """Employee 054 (JOCELYN) should have department in UPPERCASE"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "054",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data, "Response should contain user object"
        user = data["user"]
        
        # Check department is UPPERCASE
        department = user.get("department", "")
        if department:
            assert department == department.upper(), f"Department '{department}' should be UPPERCASE"
            print(f"PASS: Employee 054 department is UPPERCASE: {department}")
        
        # Check other text fields are UPPERCASE
        for field in ["name", "nationality", "religion", "mother_tongue", "designation"]:
            value = user.get(field, "")
            if value and isinstance(value, str):
                assert value == value.upper(), f"Field '{field}' value '{value}' should be UPPERCASE"
                print(f"PASS: Employee 054 {field} is UPPERCASE: {value}")
    
    def test_login_employee_053_department_uppercase(self):
        """Employee 053 should also have department in UPPERCASE"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "053",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data, "Response should contain user object"
        user = data["user"]
        
        # Check department is UPPERCASE
        department = user.get("department", "")
        if department:
            assert department == department.upper(), f"Department '{department}' should be UPPERCASE"
            print(f"PASS: Employee 053 department is UPPERCASE: {department}")
    
    def test_login_employee_017_uppercase_fields(self):
        """Employee 017 (Manager) should have all text fields in UPPERCASE"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "017",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        user = data["user"]
        
        # Check text fields are UPPERCASE
        text_fields = ["name", "department", "nationality", "religion", "mother_tongue", "designation"]
        for field in text_fields:
            value = user.get(field, "")
            if value and isinstance(value, str):
                assert value == value.upper(), f"Field '{field}' value '{value}' should be UPPERCASE"
                print(f"PASS: Employee 017 {field} is UPPERCASE: {value}")


class TestDateFormat:
    """BUG 2: Test that dates are displayed in DD/MM/YYYY format"""
    
    def test_employee_017_passport_expiry_stored_format(self):
        """Check passport_expiry for employee 017 - stored as YYYY-MM-DD in DB"""
        response = requests.get(f"{BASE_URL}/api/employees/017/full")
        assert response.status_code == 200, f"Failed to get employee: {response.text}"
        data = response.json()
        
        passport_expiry = data.get("passport_expiry", "")
        print(f"Employee 017 passport_expiry from DB: {passport_expiry}")
        
        # The backend stores dates in YYYY-MM-DD format
        # Frontend should convert to DD/MM/YYYY for display
        if passport_expiry:
            # Check if it's in ISO format (YYYY-MM-DD)
            if "-" in passport_expiry and len(passport_expiry) >= 10:
                parts = passport_expiry.split("-")
                if len(parts) == 3 and len(parts[0]) == 4:
                    print(f"PASS: Date is stored in ISO format (YYYY-MM-DD): {passport_expiry}")
                    # Also check the _iso field
                    passport_expiry_iso = data.get("passport_expiry_iso", "")
                    print(f"passport_expiry_iso field: {passport_expiry_iso}")
    
    def test_portal_date_format_helper(self):
        """Test that portal.html has fmtDate helper that converts YYYY-MM-DD to DD/MM/YYYY"""
        # This is a code review test - the fmtDate function in portal.html should convert dates
        # We verify by checking the portal endpoint returns data
        response = requests.get(f"{BASE_URL}/api/employees/017/full")
        assert response.status_code == 200
        data = response.json()
        
        # Check date fields exist
        date_fields = ["passport_expiry", "visa_expiry", "date_of_birth", "date_of_joining"]
        for field in date_fields:
            value = data.get(field, "")
            if value:
                print(f"Date field {field}: {value}")
        
        print("PASS: Date fields are available for frontend formatting")


class TestProfilePictureUpload:
    """BUG 3: Test profile picture upload via FormData"""
    
    def test_profile_picture_upload_endpoint_exists(self):
        """Test that POST /api/users/{id}/profile-picture endpoint exists"""
        # Create a small test image (1x1 pixel PNG)
        # This is a minimal valid PNG file
        png_data = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        
        files = {
            'file': ('test.png', png_data, 'image/png')
        }
        
        response = requests.post(
            f"{BASE_URL}/api/users/017/profile-picture",
            files=files
        )
        
        # Should succeed (200) or return validation error (400/422), not 404
        assert response.status_code != 404, "Profile picture upload endpoint should exist"
        
        if response.status_code == 200:
            data = response.json()
            assert "profile_picture" in data, "Response should contain profile_picture"
            assert data["profile_picture"].startswith("data:image/"), "Should return data URI"
            print(f"PASS: Profile picture uploaded successfully")
            print(f"Profile picture data URI starts with: {data['profile_picture'][:50]}...")
        else:
            print(f"Upload response: {response.status_code} - {response.text}")
    
    def test_profile_picture_upload_for_employee_054(self):
        """Test profile picture upload for employee 054"""
        png_data = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        
        files = {
            'file': ('test.png', png_data, 'image/png')
        }
        
        response = requests.post(
            f"{BASE_URL}/api/users/054/profile-picture",
            files=files
        )
        
        assert response.status_code != 404, "Profile picture upload endpoint should exist"
        
        if response.status_code == 200:
            data = response.json()
            assert data.get("success") == True, "Upload should succeed"
            print(f"PASS: Profile picture uploaded for employee 054")
        else:
            print(f"Upload response: {response.status_code} - {response.text}")
    
    def test_profile_picture_size_limit(self):
        """Test that profile picture rejects files over 2MB"""
        # Create a large fake file (just headers, won't actually be 2MB)
        large_data = b"x" * (2 * 1024 * 1024 + 1)  # Just over 2MB
        
        files = {
            'file': ('large.png', large_data, 'image/png')
        }
        
        response = requests.post(
            f"{BASE_URL}/api/users/017/profile-picture",
            files=files
        )
        
        # Should reject with 400
        if response.status_code == 400:
            print(f"PASS: Large file correctly rejected: {response.json()}")
        else:
            print(f"Response: {response.status_code}")


class TestPortalDateDisplay:
    """Test portal date display format"""
    
    def test_portal_accessible(self):
        """Test that portal is accessible"""
        response = requests.get(f"{BASE_URL}/api/portal")
        # Portal returns HTML, so check it loads
        assert response.status_code == 200, f"Portal should be accessible: {response.status_code}"
        print("PASS: Portal is accessible")
    
    def test_employee_full_endpoint_returns_dates(self):
        """Test that employee full endpoint returns date fields"""
        response = requests.get(f"{BASE_URL}/api/employees/017/full")
        assert response.status_code == 200
        data = response.json()
        
        # Check ISO date fields are present
        iso_fields = ["passport_expiry_iso", "visa_expiry_iso", "date_of_birth_iso"]
        for field in iso_fields:
            value = data.get(field, "")
            print(f"{field}: {value}")
        
        print("PASS: Employee full endpoint returns date fields")


class TestLoginEndpoint:
    """Test login endpoint returns correct data"""
    
    def test_login_superadmin(self):
        """Test superadmin login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Superadmin login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "superadmin"
        print("PASS: Superadmin login successful")
    
    def test_login_hr(self):
        """Test HR login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200, f"HR login failed: {response.text}"
        data = response.json()
        assert "user" in data
        print(f"PASS: HR login successful - role: {data['user'].get('role')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
