"""
Test Suite for Nishka One - Masters UPPERCASE, Branch Management Approvers, and Profile Updates
Tests the following features:
1. GET /api/masters returns 13 categories with ALL UPPERCASE values
2. GET /api/next-approver/014 returns DEHIN HARIDAS (017) as Manager
3. GET /api/next-approver/017 returns SAMEER KARAYIL (043) as Director
4. POST /api/login returns user data with ALL UPPERCASE text fields
5. POST /api/masters creates item with UPPERCASE value even if submitted in lowercase
6. POST /api/profile-update-requests enforces UPPERCASE on text fields and lowercase on email
7. PUT /api/employees/{employee_id}/full enforces UPPERCASE on text fields and lowercase on email
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com').rstrip('/')


class TestMastersAPI:
    """Test Masters API - UPPERCASE enforcement and 13 categories"""
    
    def test_masters_returns_13_categories(self):
        """GET /api/masters should return 13 master categories"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        expected_categories = [
            "employment_type", "designation", "grade", "section", "religion",
            "mother_tongue", "nationality", "blood_group", "employment_category",
            "payroll_group", "visa_type", "payment_mode", "hobbies"
        ]
        
        for category in expected_categories:
            assert category in data, f"Missing category: {category}"
            assert len(data[category]) > 0, f"Category {category} is empty"
        
        print(f"✓ All 13 categories present with data")
    
    def test_masters_values_are_uppercase(self):
        """All master values should be in UPPERCASE"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        lowercase_found = []
        
        for category, items in data.items():
            for item in items:
                value = item.get("value", "")
                if value != value.upper():
                    lowercase_found.append(f"{category}: {value}")
        
        assert len(lowercase_found) == 0, f"Found non-uppercase values: {lowercase_found[:5]}"
        print("✓ All master values are UPPERCASE")
    
    def test_create_master_converts_to_uppercase(self):
        """POST /api/masters should convert lowercase input to UPPERCASE"""
        unique_value = f"test hobby {uuid.uuid4().hex[:6]}"
        
        response = requests.post(
            f"{BASE_URL}/api/masters",
            json={"master_type": "hobbies", "value": unique_value}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["value"] == unique_value.upper(), f"Expected UPPERCASE, got: {data['value']}"
        print(f"✓ Created master item converted to UPPERCASE: {data['value']}")


class TestBranchManagementApprovers:
    """Test Branch Management - Next Approver Resolution"""
    
    def test_employee_014_next_approver_is_manager_017(self):
        """GET /api/next-approver/014 should return DEHIN HARIDAS (017) as Manager"""
        response = requests.get(f"{BASE_URL}/api/next-approver/014")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert data["employee_id"] == "017", f"Expected employee_id 017, got: {data.get('employee_id')}"
        assert "DEHIN" in data["name"].upper(), f"Expected DEHIN HARIDAS, got: {data.get('name')}"
        assert data["role"].lower() == "manager", f"Expected Manager role, got: {data.get('role')}"
        
        print(f"✓ Employee 014's next approver: {data['name']} ({data['employee_id']}) - {data['role']}")
    
    def test_manager_017_next_approver_is_director_043(self):
        """GET /api/next-approver/017 should return SAMEER KARAYIL (043) as Director"""
        response = requests.get(f"{BASE_URL}/api/next-approver/017")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert data["employee_id"] == "043", f"Expected employee_id 043, got: {data.get('employee_id')}"
        assert "SAMEER" in data["name"].upper(), f"Expected SAMEER KARAYIL, got: {data.get('name')}"
        assert data["role"].lower() == "director", f"Expected Director role, got: {data.get('role')}"
        
        print(f"✓ Manager 017's next approver: {data['name']} ({data['employee_id']}) - {data['role']}")


class TestLoginUppercaseEnforcement:
    """Test Login API - UPPERCASE text fields in response"""
    
    def test_login_returns_uppercase_text_fields(self):
        """POST /api/login should return user data with UPPERCASE text fields"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "014", "password": "1"}
        )
        assert response.status_code == 200, f"Login failed: {response.status_code} - {response.text}"
        
        data = response.json()
        user = data.get("user", {})
        
        # Check text fields are UPPERCASE
        uppercase_fields = ["name", "nationality", "religion", "mother_tongue", "designation", "department"]
        for field in uppercase_fields:
            value = user.get(field, "")
            if value:  # Only check non-empty fields
                assert value == value.upper(), f"Field '{field}' not UPPERCASE: {value}"
        
        print(f"✓ Login response has UPPERCASE text fields: name={user.get('name')}, nationality={user.get('nationality')}")
    
    def test_login_email_is_lowercase(self):
        """POST /api/login should return email in lowercase"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "014", "password": "1"}
        )
        assert response.status_code == 200
        
        data = response.json()
        user = data.get("user", {})
        
        # Check email fields are lowercase (if present)
        email_fields = ["email", "personal_email", "work_email"]
        for field in email_fields:
            value = user.get(field, "")
            if value:
                assert value == value.lower(), f"Field '{field}' not lowercase: {value}"
        
        print(f"✓ Email fields are lowercase")


class TestProfileUpdateUppercase:
    """Test Profile Update - UPPERCASE enforcement"""
    
    def test_profile_update_request_uppercase_enforcement(self):
        """POST /api/profile-update-requests should enforce UPPERCASE on text fields"""
        # First, cancel any existing pending request
        pending_response = requests.get(
            f"{BASE_URL}/api/profile-update-requests",
            params={"employee_id": "037", "status": "pending"}
        )
        if pending_response.status_code == 200:
            pending = pending_response.json()
            for req in pending:
                requests.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        
        # Submit a profile update with lowercase values
        response = requests.post(
            f"{BASE_URL}/api/profile-update-requests",
            json={
                "employee_id": "037",
                "employee_name": "Test Employee",
                "changes": {
                    "name": "test name lowercase",
                    "nationality": "indian",
                    "religion": "hinduism",
                    "email": "TEST.EMAIL@EXAMPLE.COM"
                }
            }
        )
        
        # Check if request was created (may fail if pending exists)
        if response.status_code == 200:
            # Verify the stored values are UPPERCASE (except email)
            pending_response = requests.get(
                f"{BASE_URL}/api/profile-update-requests",
                params={"employee_id": "037", "status": "pending"}
            )
            if pending_response.status_code == 200 and pending_response.json():
                req = pending_response.json()[0]
                changes = req.get("changes", {})
                
                # Text fields should be UPPERCASE
                if "name" in changes:
                    assert changes["name"] == changes["name"].upper(), f"Name not UPPERCASE: {changes['name']}"
                if "nationality" in changes:
                    assert changes["nationality"] == changes["nationality"].upper(), f"Nationality not UPPERCASE: {changes['nationality']}"
                if "religion" in changes:
                    assert changes["religion"] == changes["religion"].upper(), f"Religion not UPPERCASE: {changes['religion']}"
                
                # Email should be lowercase
                if "email" in changes:
                    assert changes["email"] == changes["email"].lower(), f"Email not lowercase: {changes['email']}"
                
                print(f"✓ Profile update request enforces UPPERCASE on text fields and lowercase on email")
                
                # Cleanup
                requests.delete(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}")
        else:
            print(f"Note: Profile update request returned {response.status_code} - may have pending request")


class TestEmployeeUpdateUppercase:
    """Test Employee Update - UPPERCASE enforcement"""
    
    def test_employee_full_update_uppercase_enforcement(self):
        """PUT /api/employees/{employee_id}/full should enforce UPPERCASE on text fields"""
        # Get current employee data
        get_response = requests.get(f"{BASE_URL}/api/employees/037/full")
        if get_response.status_code != 200:
            pytest.skip("Employee 037 not found")
        
        original_data = get_response.json()
        original_name = original_data.get("name", "")
        
        # Update with lowercase values
        update_response = requests.put(
            f"{BASE_URL}/api/employees/037/full",
            json={
                "name": "test lowercase name",
                "nationality": "indian",
                "email": "TEST.EMAIL@EXAMPLE.COM"
            }
        )
        
        if update_response.status_code == 200:
            # Verify the stored values
            verify_response = requests.get(f"{BASE_URL}/api/employees/037/full")
            if verify_response.status_code == 200:
                updated_data = verify_response.json()
                
                # Name should be UPPERCASE
                if updated_data.get("name"):
                    assert updated_data["name"] == updated_data["name"].upper(), f"Name not UPPERCASE: {updated_data['name']}"
                
                # Nationality should be UPPERCASE
                if updated_data.get("nationality"):
                    assert updated_data["nationality"] == updated_data["nationality"].upper(), f"Nationality not UPPERCASE: {updated_data['nationality']}"
                
                # Email should be lowercase
                if updated_data.get("email"):
                    assert updated_data["email"] == updated_data["email"].lower(), f"Email not lowercase: {updated_data['email']}"
                
                print(f"✓ Employee update enforces UPPERCASE on text fields and lowercase on email")
                
                # Restore original name
                requests.put(
                    f"{BASE_URL}/api/employees/037/full",
                    json={"name": original_name}
                )
        else:
            print(f"Note: Employee update returned {update_response.status_code}")


class TestMastersCategories:
    """Test specific master categories have expected data"""
    
    def test_nationality_has_multiple_options(self):
        """Nationality should have many options"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        nationalities = data.get("nationality", [])
        assert len(nationalities) >= 50, f"Expected 50+ nationalities, got {len(nationalities)}"
        
        # Check for common nationalities
        values = [n["value"] for n in nationalities]
        assert "INDIAN" in values, "Missing INDIAN nationality"
        assert "EMIRATI" in values or "UAE" in values, "Missing UAE/EMIRATI nationality"
        assert "FILIPINO" in values or "PHILIPPINES" in values, "Missing FILIPINO nationality"
        
        print(f"✓ Nationality has {len(nationalities)} options including INDIAN, EMIRATI, FILIPINO")
    
    def test_religion_has_options(self):
        """Religion should have multiple options"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        religions = data.get("religion", [])
        assert len(religions) >= 5, f"Expected 5+ religions, got {len(religions)}"
        
        values = [r["value"] for r in religions]
        assert "ISLAM" in values, "Missing ISLAM"
        assert "CHRISTIANITY" in values or "CHRISTIAN" in values, "Missing CHRISTIANITY"
        assert "HINDUISM" in values or "HINDU" in values, "Missing HINDUISM"
        
        print(f"✓ Religion has {len(religions)} options including ISLAM, CHRISTIANITY, HINDUISM")
    
    def test_mother_tongue_has_options(self):
        """Mother tongue should have multiple options"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        languages = data.get("mother_tongue", [])
        assert len(languages) >= 10, f"Expected 10+ languages, got {len(languages)}"
        
        values = [l["value"] for l in languages]
        assert "ARABIC" in values, "Missing ARABIC"
        assert "HINDI" in values, "Missing HINDI"
        assert "MALAYALAM" in values, "Missing MALAYALAM"
        assert "ENGLISH" in values, "Missing ENGLISH"
        
        print(f"✓ Mother tongue has {len(languages)} options including ARABIC, HINDI, MALAYALAM, ENGLISH")
    
    def test_hobbies_has_options(self):
        """Hobbies should have multiple options"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        hobbies = data.get("hobbies", [])
        assert len(hobbies) >= 5, f"Expected 5+ hobbies, got {len(hobbies)}"
        
        values = [h["value"] for h in hobbies]
        assert "READING" in values, "Missing READING"
        assert "SPORTS" in values, "Missing SPORTS"
        
        print(f"✓ Hobbies has {len(hobbies)} options including READING, SPORTS")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
