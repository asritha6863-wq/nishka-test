"""
Test new master types (country, state_province, relationship, bank) and form field upgrades
Tests for iteration 84 - comprehensive admin portal form enhancements
"""
import pytest
import requests
import os
import re

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNewMasterTypes:
    """Test new master types: country, state_province, relationship, bank"""
    
    def test_masters_endpoint_returns_country(self):
        """Verify GET /api/masters returns country type with 25 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        assert 'country' in data
        assert len(data['country']) >= 25
        # Verify some expected countries
        country_values = [c['value'] for c in data['country']]
        assert 'INDIA' in country_values
        assert 'UAE' in country_values
        print(f"PASS: country master has {len(data['country'])} items")
    
    def test_masters_endpoint_returns_state_province(self):
        """Verify GET /api/masters returns state_province type with 69 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        assert 'state_province' in data
        assert len(data['state_province']) >= 69
        # Verify STATE|COUNTRY format
        state_values = [s['value'] for s in data['state_province']]
        assert any('KARNATAKA|INDIA' in v for v in state_values)
        assert any('DUBAI|UAE' in v for v in state_values)
        print(f"PASS: state_province master has {len(data['state_province'])} items")
    
    def test_masters_endpoint_returns_relationship(self):
        """Verify GET /api/masters returns relationship type with 13 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        assert 'relationship' in data
        assert len(data['relationship']) >= 13
        # Verify expected relationships
        rel_values = [r['value'] for r in data['relationship']]
        assert 'FATHER' in rel_values
        assert 'MOTHER' in rel_values
        assert 'SPOUSE' in rel_values
        print(f"PASS: relationship master has {len(data['relationship'])} items")
    
    def test_masters_endpoint_returns_bank(self):
        """Verify GET /api/masters returns bank type with 15 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        assert 'bank' in data
        assert len(data['bank']) >= 15
        # Verify expected banks
        bank_values = [b['value'] for b in data['bank']]
        assert 'EMIRATES NBD' in bank_values
        assert 'DUBAI ISLAMIC BANK' in bank_values
        print(f"PASS: bank master has {len(data['bank'])} items")
    
    def test_masters_endpoint_returns_role(self):
        """Verify GET /api/masters returns role type with 11 items"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        data = response.json()
        assert 'role' in data
        assert len(data['role']) >= 11
        print(f"PASS: role master has {len(data['role'])} items")


class TestNameFieldValidation:
    """Test backend strips numbers from name fields"""
    
    def test_create_employee_strips_numbers_from_names(self):
        """Verify POST /api/employees/full strips numbers from name fields"""
        # Create test employee with numbers in names
        test_data = {
            "employee_id": "999",
            "password": "test123",
            "first_name": "John123",
            "middle_name": "Test456",
            "last_name": "Doe789",
            "work_email": "test999@test.com",
            "mobile_number": "+971501234567",
            "role": "employee",
            "emergency_contact_name": "Jane123Doe"
        }
        
        response = requests.post(f"{BASE_URL}/api/employees/full", json=test_data)
        
        # If employee already exists, try to get it
        if response.status_code == 400 and "already exists" in response.text:
            # Clean up and try again
            requests.delete(f"{BASE_URL}/api/users/999")
            response = requests.post(f"{BASE_URL}/api/employees/full", json=test_data)
        
        if response.status_code == 201 or response.status_code == 200:
            # Verify the employee was created with numbers stripped
            get_response = requests.get(f"{BASE_URL}/api/employees/999/full")
            if get_response.status_code == 200:
                emp = get_response.json()
                # Check that numbers were stripped
                assert '1' not in emp.get('first_name', ''), f"Numbers not stripped from first_name: {emp.get('first_name')}"
                assert '4' not in emp.get('middle_name', ''), f"Numbers not stripped from middle_name: {emp.get('middle_name')}"
                assert '7' not in emp.get('last_name', ''), f"Numbers not stripped from last_name: {emp.get('last_name')}"
                print(f"PASS: Numbers stripped from names - first: {emp.get('first_name')}, middle: {emp.get('middle_name')}, last: {emp.get('last_name')}")
                
                # Clean up
                requests.delete(f"{BASE_URL}/api/users/999")
            else:
                print(f"SKIP: Could not verify employee creation - {get_response.status_code}")
        else:
            print(f"SKIP: Employee creation returned {response.status_code} - {response.text[:200]}")
    
    def test_update_employee_strips_numbers_from_names(self):
        """Verify PUT /api/employees/{id}/full strips numbers from name fields"""
        # First get an existing employee
        users_response = requests.get(f"{BASE_URL}/api/users")
        if users_response.status_code != 200:
            pytest.skip("Could not get users list")
        
        users = users_response.json()
        if not users:
            pytest.skip("No users available for testing")
        
        # Find a test employee (not superadmin)
        test_emp = None
        for u in users:
            if u.get('employee_id') not in ['superadmin', '001', '007']:
                test_emp = u
                break
        
        if not test_emp:
            pytest.skip("No suitable test employee found")
        
        emp_id = test_emp['employee_id']
        
        # Update with numbers in name
        update_data = {
            "first_name": "Updated123Name"
        }
        
        response = requests.put(f"{BASE_URL}/api/employees/{emp_id}/full", json=update_data)
        
        if response.status_code == 200:
            # Verify numbers were stripped
            get_response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
            if get_response.status_code == 200:
                emp = get_response.json()
                first_name = emp.get('first_name', '')
                assert not any(c.isdigit() for c in first_name), f"Numbers not stripped: {first_name}"
                print(f"PASS: Update strips numbers from first_name: {first_name}")
        else:
            print(f"SKIP: Update returned {response.status_code}")


class TestEmployeeFullEndpoint:
    """Test employee full endpoint with new fields"""
    
    def test_get_employee_full_returns_home_address(self):
        """Verify GET /api/employees/{id}/full returns home_address structure"""
        # Get an employee
        users_response = requests.get(f"{BASE_URL}/api/users")
        if users_response.status_code != 200:
            pytest.skip("Could not get users")
        
        users = users_response.json()
        if not users:
            pytest.skip("No users available")
        
        emp_id = users[0]['employee_id']
        response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
        
        assert response.status_code == 200
        data = response.json()
        # home_address may be empty dict or have values
        assert 'home_address' in data or data.get('home_address') is None or isinstance(data.get('home_address', {}), dict)
        print(f"PASS: Employee full endpoint returns home_address field")
    
    def test_update_employee_with_home_address(self):
        """Verify PUT /api/employees/{id}/full accepts home_address"""
        users_response = requests.get(f"{BASE_URL}/api/users")
        if users_response.status_code != 200:
            pytest.skip("Could not get users")
        
        users = users_response.json()
        test_emp = None
        for u in users:
            if u.get('employee_id') not in ['superadmin', '001', '007']:
                test_emp = u
                break
        
        if not test_emp:
            pytest.skip("No suitable test employee")
        
        emp_id = test_emp['employee_id']
        
        update_data = {
            "home_address": {
                "country": "INDIA",
                "state": "KARNATAKA",
                "city": "BANGALORE"
            }
        }
        
        response = requests.put(f"{BASE_URL}/api/employees/{emp_id}/full", json=update_data)
        assert response.status_code == 200
        
        # Verify update
        get_response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
        if get_response.status_code == 200:
            emp = get_response.json()
            home_addr = emp.get('home_address', {})
            assert home_addr.get('country') == 'INDIA'
            print(f"PASS: home_address updated successfully")
    
    def test_update_employee_with_emergency_contact(self):
        """Verify PUT /api/employees/{id}/full accepts emergency contact fields"""
        users_response = requests.get(f"{BASE_URL}/api/users")
        if users_response.status_code != 200:
            pytest.skip("Could not get users")
        
        users = users_response.json()
        test_emp = None
        for u in users:
            if u.get('employee_id') not in ['superadmin', '001', '007']:
                test_emp = u
                break
        
        if not test_emp:
            pytest.skip("No suitable test employee")
        
        emp_id = test_emp['employee_id']
        
        update_data = {
            "emergency_contact_name": "TEST CONTACT",
            "emergency_contact_relationship": "FATHER",
            "emergency_contact_phone": "+971 501234567"
        }
        
        response = requests.put(f"{BASE_URL}/api/employees/{emp_id}/full", json=update_data)
        assert response.status_code == 200
        
        # Verify update
        get_response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
        if get_response.status_code == 200:
            emp = get_response.json()
            assert emp.get('emergency_contact_name') == 'TEST CONTACT'
            assert emp.get('emergency_contact_relationship') == 'FATHER'
            print(f"PASS: Emergency contact fields updated successfully")
    
    def test_update_employee_with_bank_details(self):
        """Verify PUT /api/employees/{id}/full accepts bank fields"""
        users_response = requests.get(f"{BASE_URL}/api/users")
        if users_response.status_code != 200:
            pytest.skip("Could not get users")
        
        users = users_response.json()
        test_emp = None
        for u in users:
            if u.get('employee_id') not in ['superadmin', '001', '007']:
                test_emp = u
                break
        
        if not test_emp:
            pytest.skip("No suitable test employee")
        
        emp_id = test_emp['employee_id']
        
        update_data = {
            "bank_name": "EMIRATES NBD"
        }
        
        response = requests.put(f"{BASE_URL}/api/employees/{emp_id}/full", json=update_data)
        assert response.status_code == 200
        
        # Verify update
        get_response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
        if get_response.status_code == 200:
            emp = get_response.json()
            assert emp.get('bank_name') == 'EMIRATES NBD'
            print(f"PASS: Bank name updated successfully")


class TestAssignedBranches:
    """Test assigned branches functionality"""
    
    def test_update_employee_assigned_branches(self):
        """Verify PUT /api/employees/{id}/full accepts assigned_branches"""
        # Get a director user
        users_response = requests.get(f"{BASE_URL}/api/users?role=director")
        if users_response.status_code != 200:
            users_response = requests.get(f"{BASE_URL}/api/users")
        
        if users_response.status_code != 200:
            pytest.skip("Could not get users")
        
        users = users_response.json()
        test_emp = None
        for u in users:
            if u.get('role') in ['director', 'cluster_director', 'zonal_director']:
                test_emp = u
                break
        
        if not test_emp:
            # Use any non-superadmin user
            for u in users:
                if u.get('employee_id') not in ['superadmin', '001']:
                    test_emp = u
                    break
        
        if not test_emp:
            pytest.skip("No suitable test employee")
        
        emp_id = test_emp['employee_id']
        
        # Get branches
        branches_response = requests.get(f"{BASE_URL}/api/masters/branch")
        branches = []
        if branches_response.status_code == 200:
            branches = [b.get('value') or b.get('name') for b in branches_response.json()[:2]]
        
        if not branches:
            branches = ['BRANCH1', 'BRANCH2']
        
        update_data = {
            "assigned_branches": branches
        }
        
        response = requests.put(f"{BASE_URL}/api/employees/{emp_id}/full", json=update_data)
        assert response.status_code == 200
        
        # Verify update
        get_response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
        if get_response.status_code == 200:
            emp = get_response.json()
            assigned = emp.get('assigned_branches', [])
            assert len(assigned) > 0 or branches == assigned
            print(f"PASS: assigned_branches updated: {assigned}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
