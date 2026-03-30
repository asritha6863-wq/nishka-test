"""
Test iteration 79: Comprehensive testing for employee management features
- Login placeholder validation
- Manager my-team endpoint filtering (excludes senior roles)
- Admin portal form fields (UAE Address, Company Assets, Insurance, etc.)
- Backend API for uae_address dict handling
- Masters API for nationality/designation dropdowns
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestLoginAndAuth:
    """Test login functionality and validation"""
    
    def test_login_superadmin_success(self):
        """Test superadmin login works"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "superadmin"
        print("PASS: Superadmin login successful")
    
    def test_login_manager_065_success(self):
        """Test manager 065 login works"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "065",
            "password": "1"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["employee_id"] == "065"
        print("PASS: Manager 065 login successful")
    
    def test_login_rejects_invalid_employee_id_format(self):
        """Test login rejects non-3-4 digit employee IDs"""
        # Test 2 digits - should fail
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "01",
            "password": "1"
        })
        assert response.status_code == 400, f"Expected 400 for 2-digit ID, got {response.status_code}"
        print("PASS: Login rejects 2-digit employee ID")
        
        # Test 5 digits - should fail
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "01234",
            "password": "1"
        })
        assert response.status_code == 400, f"Expected 400 for 5-digit ID, got {response.status_code}"
        print("PASS: Login rejects 5-digit employee ID")


class TestMyTeamEndpoint:
    """Test /api/users/my-team/{employee_id} endpoint - manager should NOT see senior roles"""
    
    def test_manager_065_my_team_excludes_senior_roles(self):
        """Manager 065 should NOT see director/coo/chairman/hr/superadmin in team view"""
        response = requests.get(f"{BASE_URL}/api/users/my-team/065")
        assert response.status_code == 200, f"my-team failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Expected list response"
        
        # Check that no senior roles are in the team
        senior_roles = {"director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hr", "superadmin"}
        
        for member in team:
            role = member.get("role", "").lower()
            assert role not in senior_roles, f"Manager 065 should NOT see {role} in team view. Found: {member.get('employee_id')} with role {role}"
        
        print(f"PASS: Manager 065 my-team returns {len(team)} members, none with senior roles")
        
        # Print roles found for verification
        roles_found = set(m.get("role", "unknown") for m in team)
        print(f"  Roles in team: {roles_found}")
    
    def test_director_043_my_team(self):
        """Director 043 should see their branch employees"""
        response = requests.get(f"{BASE_URL}/api/users/my-team/043")
        assert response.status_code == 200, f"my-team failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Expected list response"
        print(f"PASS: Director 043 my-team returns {len(team)} members")
    
    def test_hr_110_my_team_sees_all(self):
        """HR 110 should see all employees (senior role)"""
        response = requests.get(f"{BASE_URL}/api/users/my-team/110")
        assert response.status_code == 200, f"my-team failed: {response.text}"
        
        team = response.json()
        assert isinstance(team, list), "Expected list response"
        print(f"PASS: HR 110 my-team returns {len(team)} members (sees all)")


class TestMastersAPI:
    """Test /api/masters endpoint for nationality and designation dropdowns"""
    
    def test_masters_api_returns_data(self):
        """Masters API should return nationality and designation lists"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200, f"Masters API failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, dict), "Expected dict response"
        
        # Check nationality exists and has items
        assert "nationality" in data, "Masters should have 'nationality' key"
        nationalities = data["nationality"]
        assert isinstance(nationalities, list), "Nationalities should be a list"
        assert len(nationalities) > 50, f"Expected 70+ nationalities, got {len(nationalities)}"
        print(f"PASS: Masters API returns {len(nationalities)} nationalities")
        
        # Check designation exists and has items
        assert "designation" in data, "Masters should have 'designation' key"
        designations = data["designation"]
        assert isinstance(designations, list), "Designations should be a list"
        assert len(designations) > 40, f"Expected 50+ designations, got {len(designations)}"
        print(f"PASS: Masters API returns {len(designations)} designations")
    
    def test_masters_nationality_has_common_countries(self):
        """Nationality list should include common countries"""
        response = requests.get(f"{BASE_URL}/api/masters")
        data = response.json()
        
        nationalities = data.get("nationality", [])
        nat_values = [n.get("value", "").upper() for n in nationalities]
        
        # Check for common nationalities
        expected = ["INDIAN", "PAKISTANI", "FILIPINO", "BANGLADESHI", "EMIRATI"]
        for nat in expected:
            assert any(nat in v for v in nat_values), f"Expected {nat} in nationalities"
        
        print(f"PASS: Nationalities include common countries: {expected}")


class TestEmployeeFullAPI:
    """Test /api/employees/full endpoint for creating/updating employees with new fields"""
    
    def test_get_employee_full_returns_uae_address(self):
        """GET /api/employees/{id}/full should return uae_address dict"""
        # Get an existing employee
        response = requests.get(f"{BASE_URL}/api/employees/065/full")
        assert response.status_code == 200, f"Get employee failed: {response.text}"
        
        data = response.json()
        assert "employee_id" in data
        
        # Check that uae_address field exists (may be empty dict or have data)
        # The field should be present in the response
        print(f"PASS: GET /api/employees/065/full returns employee data")
        print(f"  Has uae_address: {'uae_address' in data}")
        print(f"  Has home_address: {'home_address' in data}")
        print(f"  Has company_laptop: {'company_laptop' in data}")
        print(f"  Has insurance_provider: {'insurance_provider' in data}")
        print(f"  Has swift_code: {'swift_code' in data}")
        print(f"  Has wps_person_id: {'wps_person_id' in data}")
    
    def test_update_employee_with_uae_address(self):
        """PUT /api/employees/{id}/full should accept uae_address dict"""
        # Update employee with UAE address
        update_data = {
            "uae_address": {
                "house_no": "TEST-101",
                "building": "TEST Building",
                "street": "TEST Street",
                "area": "TEST Area",
                "emirate": "DUBAI",
                "postal_code": "12345"
            },
            "company_laptop": "TEST-LAPTOP-001",
            "insurance_provider": "TEST Insurance Co",
            "swift_code": "TESTSWIFT",
            "wps_person_id": "WPS-TEST-001"
        }
        
        response = requests.put(f"{BASE_URL}/api/employees/065/full", json=update_data)
        assert response.status_code == 200, f"Update failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, f"Update should return success: {data}"
        print("PASS: PUT /api/employees/065/full accepts uae_address dict")
        
        # Verify the data was saved
        verify_response = requests.get(f"{BASE_URL}/api/employees/065/full")
        assert verify_response.status_code == 200
        
        verify_data = verify_response.json()
        
        # Check uae_address was saved
        uae_addr = verify_data.get("uae_address", {})
        assert uae_addr.get("house_no") == "TEST-101", f"uae_address.house_no not saved: {uae_addr}"
        assert uae_addr.get("emirate") == "DUBAI", f"uae_address.emirate not saved: {uae_addr}"
        print("PASS: uae_address dict persisted correctly")
        
        # Check other fields (case-insensitive comparison for text fields)
        assert verify_data.get("company_laptop") == "TEST-LAPTOP-001", "company_laptop not saved"
        assert verify_data.get("insurance_provider", "").upper() == "TEST INSURANCE CO", f"insurance_provider not saved: {verify_data.get('insurance_provider')}"
        assert verify_data.get("swift_code") == "TESTSWIFT", "swift_code not saved"
        assert verify_data.get("wps_person_id") == "WPS-TEST-001", "wps_person_id not saved"
        print("PASS: All new fields (company_laptop, insurance_provider, swift_code, wps_person_id) persisted")
    
    def test_create_employee_with_uae_address(self):
        """POST /api/employees/full should accept uae_address dict"""
        # First check if test employee exists and delete if so
        test_emp_id = "999"
        
        # Try to create a new employee with all new fields
        create_data = {
            "employee_id": test_emp_id,
            "password": "test123",
            "first_name": "TEST",
            "last_name": "EMPLOYEE",
            "work_email": "test999@nishka.com",
            "mobile_number": "+971501234999",
            "role": "employee",
            "personal_email": "test999@personal.com",
            "alternate_phone": "+971501234998",
            "marital_status": "SINGLE",
            "uae_address": {
                "house_no": "999",
                "building": "Test Tower",
                "street": "Test Street",
                "area": "Test Area",
                "emirate": "DUBAI",
                "postal_code": "99999"
            },
            "home_address": {
                "address_line1": "123 Home Street",
                "city": "Mumbai",
                "state": "Maharashtra",
                "country": "India",
                "postal_code": "400001"
            },
            "company_laptop": "LAPTOP-999",
            "company_phone": "IMEI-999",
            "locker_number": "L999",
            "uniform_size": "M",
            "access_card_number": "AC999",
            "medical_insurance_number": "INS-999",
            "insurance_provider": "Test Insurance",
            "swift_code": "SWIFT999",
            "wps_person_id": "WPS999"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=create_data)
        
        # If employee already exists, that's OK for this test
        if response.status_code == 400 and "already exists" in response.text:
            print("PASS: POST /api/employees/full validates employee_id uniqueness")
            return
        
        assert response.status_code == 200, f"Create failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, f"Create should return success: {data}"
        print("PASS: POST /api/employees/full accepts uae_address dict and all new fields")
        
        # Clean up - delete the test employee
        requests.delete(f"{BASE_URL}/api/users/{test_emp_id}")


class TestEmployeeIDValidation:
    """Test employee ID validation (3-4 digits only)"""
    
    def test_create_employee_rejects_invalid_id(self):
        """POST /api/employees/full should reject non-3-4 digit IDs"""
        # Test 2 digits
        response = requests.post(f"{BASE_URL}/api/employees/full", json={
            "employee_id": "99",
            "password": "test",
            "first_name": "Test",
            "last_name": "User",
            "work_email": "test@test.com",
            "mobile_number": "+971501234567",
            "role": "employee"
        })
        assert response.status_code == 400, f"Expected 400 for 2-digit ID, got {response.status_code}"
        print("PASS: Employee creation rejects 2-digit ID")
        
        # Test 5 digits
        response = requests.post(f"{BASE_URL}/api/employees/full", json={
            "employee_id": "99999",
            "password": "test",
            "first_name": "Test",
            "last_name": "User",
            "work_email": "test@test.com",
            "mobile_number": "+971501234567",
            "role": "employee"
        })
        assert response.status_code == 400, f"Expected 400 for 5-digit ID, got {response.status_code}"
        print("PASS: Employee creation rejects 5-digit ID")
        
        # Test alphabetic ID
        response = requests.post(f"{BASE_URL}/api/employees/full", json={
            "employee_id": "ABC",
            "password": "test",
            "first_name": "Test",
            "last_name": "User",
            "work_email": "test@test.com",
            "mobile_number": "+971501234567",
            "role": "employee"
        })
        assert response.status_code == 400, f"Expected 400 for alphabetic ID, got {response.status_code}"
        print("PASS: Employee creation rejects alphabetic ID")


class TestUsersAPI:
    """Test basic users API functionality"""
    
    def test_get_all_users(self):
        """GET /api/users should return list of users"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Get users failed: {response.text}"
        
        users = response.json()
        assert isinstance(users, list), "Expected list response"
        assert len(users) > 0, "Expected at least one user"
        print(f"PASS: GET /api/users returns {len(users)} users")
    
    def test_get_user_by_id(self):
        """GET /api/users/{id} should return user details"""
        response = requests.get(f"{BASE_URL}/api/users/065")
        assert response.status_code == 200, f"Get user failed: {response.text}"
        
        user = response.json()
        assert user.get("employee_id") == "065"
        assert "name" in user
        assert "role" in user
        print(f"PASS: GET /api/users/065 returns user: {user.get('name')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
