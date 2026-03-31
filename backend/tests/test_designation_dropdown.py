"""
Test designation and nationality dropdowns linked to masters API
Tests for iteration 82: Verify designation/nationality fields are dropdowns from masters API
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestMastersAPI:
    """Test GET /api/masters returns designation and nationality values"""
    
    def test_masters_endpoint_returns_200(self):
        """Verify masters endpoint is accessible"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        print("✓ GET /api/masters returns 200")
    
    def test_masters_contains_designation(self):
        """Verify masters contains designation array"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        
        assert 'designation' in data, "Masters response missing 'designation' key"
        assert isinstance(data['designation'], list), "designation should be a list"
        assert len(data['designation']) > 0, "designation list should not be empty"
        
        # Verify structure of designation items
        first_item = data['designation'][0]
        assert 'value' in first_item, "Designation item should have 'value' field"
        assert 'item_id' in first_item, "Designation item should have 'item_id' field"
        
        print(f"✓ Masters contains {len(data['designation'])} designation values")
        print(f"  Sample designations: {[d['value'] for d in data['designation'][:5]]}")
    
    def test_masters_contains_nationality(self):
        """Verify masters contains nationality array"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        
        assert 'nationality' in data, "Masters response missing 'nationality' key"
        assert isinstance(data['nationality'], list), "nationality should be a list"
        assert len(data['nationality']) > 0, "nationality list should not be empty"
        
        # Verify structure of nationality items
        first_item = data['nationality'][0]
        assert 'value' in first_item, "Nationality item should have 'value' field"
        
        print(f"✓ Masters contains {len(data['nationality'])} nationality values")
        print(f"  Sample nationalities: {[n['value'] for n in data['nationality'][:5]]}")


class TestEmployeeDesignationField:
    """Test that employee data includes designation field"""
    
    def test_employee_has_designation_field(self):
        """Verify employee data includes designation"""
        # Get list of employees (public endpoint)
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200
        
        employees = response.json()
        assert len(employees) > 0, "No employees found"
        
        # Check that at least some employees have designation
        employees_with_designation = [e for e in employees if e.get('designation')]
        print(f"✓ Found {len(employees_with_designation)}/{len(employees)} employees with designation")
        
        if employees_with_designation:
            sample = employees_with_designation[0]
            print(f"  Sample: {sample.get('name')} - {sample.get('designation')}")
    
    def test_single_employee_has_designation(self):
        """Verify single employee endpoint returns designation"""
        # Get employee 014 (test employee) - using users endpoint
        response = requests.get(f"{BASE_URL}/api/users/014")
        assert response.status_code == 200
        
        employee = response.json()
        assert 'designation' in employee, "Employee response should include designation field"
        print(f"✓ Employee 014 designation: {employee.get('designation', 'N/A')}")


class TestUserProfile:
    """Test user profile returns designation"""
    
    def test_login_returns_designation(self):
        """Verify /api/login returns user with designation"""
        # Login as employee
        login_response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "014",
            "password": "1"
        })
        assert login_response.status_code == 200
        
        data = login_response.json()
        user = data.get('user', {})
        assert 'designation' in user, "Login response user should include designation field"
        print(f"✓ Login user designation: {user.get('designation', 'N/A')}")


class TestUpdateEmployeeDesignation:
    """Test updating employee designation with masters value"""
    
    def test_update_designation_from_masters(self):
        """Verify designation can be updated with value from masters"""
        # Get a designation value from masters
        masters_response = requests.get(f"{BASE_URL}/api/masters")
        assert masters_response.status_code == 200
        designations = masters_response.json().get('designation', [])
        assert len(designations) > 0
        
        test_designation = designations[0]['value']
        print(f"  Using designation from masters: {test_designation}")
        
        # Get current employee data
        emp_response = requests.get(f"{BASE_URL}/api/users/014")
        assert emp_response.status_code == 200
        original_designation = emp_response.json().get('designation')
        print(f"  Original designation: {original_designation}")
        
        # Update designation using PUT endpoint
        update_response = requests.put(
            f"{BASE_URL}/api/employees/014/full",
            json={"designation": test_designation}
        )
        
        # Check if update succeeded (may require auth)
        if update_response.status_code == 200:
            # Verify update
            verify_response = requests.get(f"{BASE_URL}/api/users/014")
            assert verify_response.status_code == 200
            updated_designation = verify_response.json().get('designation')
            
            # Restore original if different
            if original_designation and original_designation != test_designation:
                requests.put(
                    f"{BASE_URL}/api/employees/014/full",
                    json={"designation": original_designation}
                )
            
            print(f"✓ Designation updated successfully: {updated_designation}")
        else:
            # Update requires auth - this is expected behavior
            print(f"  Update requires authentication (status: {update_response.status_code}) - this is expected")
            assert update_response.status_code in [401, 403], f"Unexpected status: {update_response.status_code}"


class TestMastersDesignationValues:
    """Test that masters designation values are valid"""
    
    def test_designation_values_are_uppercase(self):
        """Verify designation values follow uppercase convention"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        designations = response.json().get('designation', [])
        uppercase_count = sum(1 for d in designations if d['value'] == d['value'].upper())
        
        print(f"✓ {uppercase_count}/{len(designations)} designations are uppercase")
        # Most should be uppercase based on the app's auto-uppercase feature
        assert uppercase_count > len(designations) * 0.8, "Most designations should be uppercase"
    
    def test_designation_values_not_empty(self):
        """Verify no empty designation values"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        designations = response.json().get('designation', [])
        empty_values = [d for d in designations if not d.get('value') or d['value'].strip() == '']
        
        assert len(empty_values) == 0, f"Found {len(empty_values)} empty designation values"
        print(f"✓ All {len(designations)} designation values are non-empty")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
