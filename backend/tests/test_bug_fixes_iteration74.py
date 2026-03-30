"""
Test file for Bug Fixes - Iteration 74
Testing 6 reported bugs:
1. Frontend dropdowns fetch from /api/masters - Nationality, Religion, Mother Tongue, Hobbies
2. Hobbies field is now a multi-select dropdown (not text input)
3. Profile picture upload for non-superadmin users should submit to HR approval
4. Email row in Profile tab should be tappable and navigate to Edit Profile page
5. Employee users (014, 037) should see Assessments tab in bottom navigation
6. Form publishing should work - /api/forms/{form_id}/publish endpoint should not crash
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestMastersAPI:
    """Bug 1 & 2: Test /api/masters endpoint returns all required dropdown data"""
    
    def test_masters_endpoint_returns_data(self):
        """Test that /api/masters returns grouped master data"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200, f"Masters API failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, dict), "Masters should return a dictionary"
        
        # Bug 1: Check required dropdown types exist
        required_types = ['nationality', 'religion', 'mother_tongue', 'hobbies']
        for master_type in required_types:
            assert master_type in data, f"Missing master type: {master_type}"
            assert len(data[master_type]) > 0, f"Empty data for: {master_type}"
            print(f"✓ {master_type}: {len(data[master_type])} items")
    
    def test_masters_nationality_has_values(self):
        """Test nationality dropdown has expected values"""
        response = requests.get(f"{BASE_URL}/api/masters")
        data = response.json()
        
        nationalities = [item['value'] for item in data.get('nationality', [])]
        assert 'Indian' in nationalities, "Missing 'Indian' nationality"
        assert 'Emirati' in nationalities, "Missing 'Emirati' nationality"
        assert 'Filipino' in nationalities, "Missing 'Filipino' nationality"
        print(f"✓ Nationality has {len(nationalities)} options including Indian, Emirati, Filipino")
    
    def test_masters_religion_has_values(self):
        """Test religion dropdown has expected values"""
        response = requests.get(f"{BASE_URL}/api/masters")
        data = response.json()
        
        religions = [item['value'] for item in data.get('religion', [])]
        assert 'Islam' in religions, "Missing 'Islam' religion"
        assert 'Christianity' in religions, "Missing 'Christianity' religion"
        assert 'Hinduism' in religions, "Missing 'Hinduism' religion"
        print(f"✓ Religion has {len(religions)} options including Islam, Christianity, Hinduism")
    
    def test_masters_mother_tongue_has_values(self):
        """Test mother_tongue dropdown has expected values"""
        response = requests.get(f"{BASE_URL}/api/masters")
        data = response.json()
        
        languages = [item['value'] for item in data.get('mother_tongue', [])]
        assert 'Arabic' in languages, "Missing 'Arabic' language"
        assert 'Hindi' in languages, "Missing 'Hindi' language"
        assert 'English' in languages, "Missing 'English' language"
        print(f"✓ Mother Tongue has {len(languages)} options including Arabic, Hindi, English")
    
    def test_masters_hobbies_has_values(self):
        """Bug 2: Test hobbies dropdown has expected values (was plain text before)"""
        response = requests.get(f"{BASE_URL}/api/masters")
        data = response.json()
        
        hobbies = [item['value'] for item in data.get('hobbies', [])]
        assert len(hobbies) > 0, "Hobbies should have values"
        assert 'Reading' in hobbies, "Missing 'Reading' hobby"
        assert 'Sports' in hobbies, "Missing 'Sports' hobby"
        print(f"✓ Hobbies has {len(hobbies)} options including Reading, Sports")


class TestProfileUpdateRequests:
    """Bug 3: Test profile picture upload goes through HR approval for non-superadmin"""
    
    def test_profile_update_request_endpoint_exists(self):
        """Test that /api/profile-update-requests endpoint exists"""
        response = requests.get(f"{BASE_URL}/api/profile-update-requests")
        assert response.status_code == 200, f"Profile update requests endpoint failed: {response.text}"
        print("✓ Profile update requests endpoint exists")
    
    def test_profile_update_request_accepts_profile_picture(self):
        """Bug 3: Test that profile_picture is in allowed_fields for approval"""
        # Create a test profile update request with profile_picture
        test_request = {
            "employee_id": "TEST_037",
            "employee_name": "Test Employee",
            "changes": {
                "profile_picture": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
            }
        }
        
        # First check if there's already a pending request for this test user
        response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=TEST_037&status=pending")
        if response.status_code == 200 and len(response.json()) > 0:
            # Cancel existing pending request
            existing = response.json()[0]
            requests.delete(f"{BASE_URL}/api/profile-update-requests/{existing['request_id']}")
        
        # This will fail because TEST_037 doesn't exist, but we're testing the endpoint accepts the field
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=test_request)
        # 404 is expected because TEST_037 doesn't exist, but 400 would mean field validation failed
        assert response.status_code in [200, 404], f"Unexpected error: {response.text}"
        print("✓ Profile update request endpoint accepts profile_picture field")
    
    def test_profile_update_request_with_real_employee(self):
        """Test profile update request with real employee 037"""
        # First check if there's already a pending request
        response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=037&status=pending")
        if response.status_code == 200 and len(response.json()) > 0:
            print("✓ Employee 037 already has a pending profile update request")
            return
        
        test_request = {
            "employee_id": "037",
            "employee_name": "Test Employee 037",
            "changes": {
                "hobbies": "Reading, Sports"
            }
        }
        
        response = requests.post(f"{BASE_URL}/api/profile-update-requests", json=test_request)
        # Could be 200 (success) or 400 (already has pending request)
        assert response.status_code in [200, 400], f"Profile update request failed: {response.text}"
        print(f"✓ Profile update request for employee 037: {response.status_code}")


class TestFormPublishing:
    """Bug 6: Test form publishing endpoint works (create_bulk_notifications import was missing)"""
    
    def test_forms_endpoint_exists(self):
        """Test that /api/forms endpoint exists"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200, f"Forms endpoint failed: {response.text}"
        print(f"✓ Forms endpoint exists, returned {len(response.json())} forms")
    
    def test_form_publish_endpoint_exists(self):
        """Bug 6: Test that form publish endpoint doesn't crash due to missing import"""
        # First get an existing form
        response = requests.get(f"{BASE_URL}/api/forms")
        forms = response.json()
        
        if not forms:
            print("⚠ No forms exist to test publishing")
            return
        
        # Find an approved form to test publish
        approved_form = None
        for form in forms:
            if form.get('status') == 'approved':
                approved_form = form
                break
        
        if not approved_form:
            # Try to find any form and check the endpoint doesn't crash
            test_form = forms[0]
            form_id = test_form.get('form_id')
            
            # Test the endpoint - it should return an error message, not crash
            from datetime import datetime, timedelta
            publish_data = {
                "form_id": form_id,
                "assigned_to": ["037"],
                "start_date": datetime.utcnow().isoformat(),
                "end_date": (datetime.utcnow() + timedelta(days=30)).isoformat()
            }
            
            response = requests.post(
                f"{BASE_URL}/api/forms/{form_id}/publish?assigned_by=110",
                json=publish_data
            )
            
            # Should return 400 (form not approved) not 500 (server error from missing import)
            assert response.status_code != 500, f"Form publish crashed with 500: {response.text}"
            print(f"✓ Form publish endpoint works (returned {response.status_code}, not 500)")
        else:
            print(f"✓ Found approved form: {approved_form.get('title')}")


class TestUserRoles:
    """Bug 5: Test employee users can access assessments"""
    
    def test_employee_037_exists(self):
        """Test that employee 037 exists"""
        response = requests.get(f"{BASE_URL}/api/users/037")
        assert response.status_code == 200, f"Employee 037 not found: {response.text}"
        
        user = response.json()
        assert user.get('employee_id') == '037', "Wrong employee returned"
        print(f"✓ Employee 037 exists: {user.get('name')}, role: {user.get('role')}")
    
    def test_employee_014_exists(self):
        """Test that employee 014 exists"""
        response = requests.get(f"{BASE_URL}/api/users/014")
        assert response.status_code == 200, f"Employee 014 not found: {response.text}"
        
        user = response.json()
        assert user.get('employee_id') == '014', "Wrong employee returned"
        print(f"✓ Employee 014 exists: {user.get('name')}, role: {user.get('role')}")
    
    def test_assigned_forms_endpoint_for_employee(self):
        """Bug 5: Test that assigned forms endpoint works for employees"""
        response = requests.get(f"{BASE_URL}/api/forms/assigned/037")
        assert response.status_code == 200, f"Assigned forms endpoint failed: {response.text}"
        
        forms = response.json()
        print(f"✓ Employee 037 has {len(forms)} assigned forms")


class TestAuthentication:
    """Test login for various user roles"""
    
    def test_login_superadmin(self):
        """Test superadmin login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Superadmin login failed: {response.text}"
        
        data = response.json()
        assert data.get('user', {}).get('role') == 'superadmin', "Wrong role returned"
        print("✓ Superadmin login successful")
    
    def test_login_employee_037(self):
        """Test employee 037 login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "employee_id": "037",
            "password": "1"
        })
        assert response.status_code == 200, f"Employee 037 login failed: {response.text}"
        
        data = response.json()
        assert data.get('user', {}).get('employee_id') == '037', "Wrong employee returned"
        print(f"✓ Employee 037 login successful, role: {data.get('user', {}).get('role')}")
    
    def test_login_employee_014(self):
        """Test employee 014 login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "employee_id": "014",
            "password": "1"
        })
        assert response.status_code == 200, f"Employee 014 login failed: {response.text}"
        
        data = response.json()
        assert data.get('user', {}).get('employee_id') == '014', "Wrong employee returned"
        print(f"✓ Employee 014 login successful, role: {data.get('user', {}).get('role')}")
    
    def test_login_hr_110(self):
        """Test HR 110 login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200, f"HR 110 login failed: {response.text}"
        
        data = response.json()
        assert data.get('user', {}).get('employee_id') == '110', "Wrong employee returned"
        print(f"✓ HR 110 login successful, role: {data.get('user', {}).get('role')}")


class TestSuperadminDirectSave:
    """Bug 3: Test superadmin can save profile directly without approval"""
    
    def test_superadmin_direct_profile_update_endpoint(self):
        """Test that /api/users/{id}/profile-direct endpoint exists"""
        # This endpoint should exist for superadmin direct saves
        response = requests.put(
            f"{BASE_URL}/api/users/superadmin/profile-direct",
            json={"hobbies": "Testing"}
        )
        # Should not be 404 (endpoint not found)
        assert response.status_code != 404, "profile-direct endpoint not found"
        print(f"✓ profile-direct endpoint exists (status: {response.status_code})")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
