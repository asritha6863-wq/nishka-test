"""
Test Master Settings Bug Fixes - Iteration 85
Tests for:
1. Role tab showing correct count (11 items)
2. Country tab showing correct count (25 items)
3. State/Province tab showing correct count (69 items)
4. Relationship tab showing correct count (13 items)
5. Bank tab showing correct count (15 items)
6. Chairman (001) included in HOD-eligible users
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestMasterSettingsBugFixes:
    """Test master settings bug fixes"""
    
    def test_masters_endpoint_returns_all_types(self):
        """GET /api/masters should return all master types with data"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        
        # Check all expected master types are present
        expected_types = [
            "branch", "department", "role", "employment_type", "designation",
            "grade", "section", "religion", "mother_tongue", "nationality",
            "blood_group", "employment_category", "payroll_group", "visa_type",
            "payment_mode", "hobbies", "country", "state_province", "relationship", "bank"
        ]
        
        for master_type in expected_types:
            assert master_type in data, f"Master type '{master_type}' not found in response"
    
    def test_role_count_is_11(self):
        """Role tab should show 11 role items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        roles = data.get("role", [])
        
        assert len(roles) == 11, f"Expected 11 roles, got {len(roles)}"
        
        # Verify expected roles are present
        role_values = [r.get("value", "").lower() for r in roles]
        expected_roles = ["chairman", "coo", "director", "employee", "hr", "hod", 
                         "manager", "managing_director", "cluster_director", 
                         "zonal_director", "superadmin"]
        
        for expected in expected_roles:
            assert expected in role_values, f"Role '{expected}' not found"
    
    def test_country_count_is_25(self):
        """Country tab should show 25 countries"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        countries = data.get("country", [])
        
        assert len(countries) == 25, f"Expected 25 countries, got {len(countries)}"
    
    def test_state_province_count_is_69(self):
        """State/Province tab should show 69 states"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        states = data.get("state_province", [])
        
        assert len(states) == 69, f"Expected 69 states, got {len(states)}"
    
    def test_relationship_count_is_13(self):
        """Relationship tab should show 13 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        relationships = data.get("relationship", [])
        
        assert len(relationships) == 13, f"Expected 13 relationships, got {len(relationships)}"
    
    def test_bank_count_is_15(self):
        """Bank tab should show 15 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        banks = data.get("bank", [])
        
        assert len(banks) == 15, f"Expected 15 banks, got {len(banks)}"
    
    def test_chairman_exists_in_users(self):
        """Chairman (001) should exist in users with role 'chairman'"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        data = response.json()
        chairman = [u for u in data if u.get("employee_id") == "001"]
        
        assert len(chairman) == 1, "Chairman (001) not found in users"
        assert chairman[0].get("role") == "chairman", f"Expected role 'chairman', got '{chairman[0].get('role')}'"
    
    def test_chairman_included_in_hod_eligible_roles(self):
        """Chairman should be included in HOD-eligible roles filter"""
        # The HOD dropdown filters users with roles: chairman, coo, director, manager, hod
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        data = response.json()
        hod_eligible_roles = ["chairman", "coo", "director", "manager", "hod"]
        
        # Filter users with HOD-eligible roles
        eligible_users = [u for u in data if u.get("role") in hod_eligible_roles]
        
        # Chairman (001) should be in the list
        chairman_in_list = any(u.get("employee_id") == "001" for u in eligible_users)
        assert chairman_in_list, "Chairman (001) not found in HOD-eligible users"
    
    def test_seed_masters_endpoint(self):
        """POST /api/masters/seed should work correctly"""
        response = requests.post(f"{BASE_URL}/api/masters/seed")
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("success") == True
        assert "message" in data


class TestMasterLabelsPresence:
    """Test that all master labels are present in the system"""
    
    def test_all_master_labels_have_data(self):
        """All master types should have data"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        
        # These should all have data
        required_with_data = [
            ("role", 11),
            ("country", 25),
            ("state_province", 69),
            ("relationship", 13),
            ("bank", 15),
        ]
        
        for master_type, expected_count in required_with_data:
            items = data.get(master_type, [])
            assert len(items) == expected_count, f"{master_type}: expected {expected_count}, got {len(items)}"
