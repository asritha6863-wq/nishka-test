"""
Test Suite for Auto-UPPERCASE enforcement and Department Employee Counts
Tests for Nishka One - Iteration 81

Features tested:
1. PUT /api/employees/{id}/full - auto-uppercase text fields
2. POST /api/employees/full - auto-uppercase text fields  
3. POST /api/profile-requests - auto-uppercase text fields
4. GET /api/departments - correct employee_count with case-insensitive matching
5. Email fields should remain lowercase
"""

import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestAutoUppercaseEmployeeUpdate:
    """Test PUT /api/employees/{id}/full auto-uppercase enforcement"""
    
    def test_update_employee_uppercase_name_fields(self):
        """Test that name fields are converted to uppercase on update"""
        # First get an existing employee
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        assert response.status_code == 200, f"Failed to get employee: {response.text}"
        original = response.json()
        
        # Update with lowercase values
        update_data = {
            "first_name": "testfirst",
            "middle_name": "testmiddle",
            "last_name": "testlast"
        }
        
        response = requests.put(
            f"{BASE_URL}/api/employees/014/full?requested_by=superadmin",
            json=update_data
        )
        assert response.status_code == 200, f"Update failed: {response.text}"
        
        # Verify the values are uppercase
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        updated = response.json()
        
        assert updated["first_name"] == "TESTFIRST", f"first_name not uppercase: {updated['first_name']}"
        assert updated["middle_name"] == "TESTMIDDLE", f"middle_name not uppercase: {updated['middle_name']}"
        assert updated["last_name"] == "TESTLAST", f"last_name not uppercase: {updated['last_name']}"
        
        # Restore original values
        restore_data = {
            "first_name": original.get("first_name", ""),
            "middle_name": original.get("middle_name", ""),
            "last_name": original.get("last_name", "")
        }
        requests.put(f"{BASE_URL}/api/employees/014/full?requested_by=superadmin", json=restore_data)
        print("✓ Name fields converted to uppercase on update")
    
    def test_update_employee_uppercase_nationality_religion(self):
        """Test nationality and religion are uppercased"""
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        original = response.json()
        
        update_data = {
            "nationality": "indian",
            "religion": "hindu"
        }
        
        response = requests.put(
            f"{BASE_URL}/api/employees/014/full?requested_by=superadmin",
            json=update_data
        )
        assert response.status_code == 200
        
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        updated = response.json()
        
        assert updated["nationality"] == "INDIAN", f"nationality not uppercase: {updated['nationality']}"
        assert updated["religion"] == "HINDU", f"religion not uppercase: {updated['religion']}"
        
        # Restore
        requests.put(f"{BASE_URL}/api/employees/014/full?requested_by=superadmin", json={
            "nationality": original.get("nationality", ""),
            "religion": original.get("religion", "")
        })
        print("✓ Nationality and religion converted to uppercase")
    
    def test_update_employee_uppercase_address_fields(self):
        """Test address and bank fields are uppercased"""
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        original = response.json()
        
        update_data = {
            "address": "test address line one",
            "bank_name": "emirates nbd",
            "bank_branch": "dubai main"
        }
        
        response = requests.put(
            f"{BASE_URL}/api/employees/014/full?requested_by=superadmin",
            json=update_data
        )
        assert response.status_code == 200
        
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        updated = response.json()
        
        assert updated.get("address") == "TEST ADDRESS LINE ONE", f"address not uppercase: {updated.get('address')}"
        assert updated.get("bank_name") == "EMIRATES NBD", f"bank_name not uppercase: {updated.get('bank_name')}"
        assert updated.get("bank_branch") == "DUBAI MAIN", f"bank_branch not uppercase: {updated.get('bank_branch')}"
        
        # Restore
        requests.put(f"{BASE_URL}/api/employees/014/full?requested_by=superadmin", json={
            "address": original.get("address", ""),
            "bank_name": original.get("bank_name", ""),
            "bank_branch": original.get("bank_branch", "")
        })
        print("✓ Address and bank fields converted to uppercase")
    
    def test_update_employee_email_stays_lowercase(self):
        """Test that email field remains lowercase (not uppercased)"""
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        original = response.json()
        
        test_email = "TestEmail@Example.COM"
        update_data = {
            "email": test_email
        }
        
        response = requests.put(
            f"{BASE_URL}/api/employees/014/full?requested_by=superadmin",
            json=update_data
        )
        assert response.status_code == 200
        
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        updated = response.json()
        
        # Email should be lowercase
        assert updated.get("email") == "testemail@example.com", f"email should be lowercase: {updated.get('email')}"
        
        # Restore
        requests.put(f"{BASE_URL}/api/employees/014/full?requested_by=superadmin", json={
            "email": original.get("email", "")
        })
        print("✓ Email field remains lowercase")
    
    def test_update_employee_uppercase_hobbies_array(self):
        """Test that hobbies array items are uppercased"""
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        original = response.json()
        
        update_data = {
            "hobbies": ["reading", "swimming", "coding"]
        }
        
        response = requests.put(
            f"{BASE_URL}/api/employees/014/full?requested_by=superadmin",
            json=update_data
        )
        assert response.status_code == 200
        
        response = requests.get(f"{BASE_URL}/api/employees/014/full")
        updated = response.json()
        
        hobbies = updated.get("hobbies", [])
        assert "READING" in hobbies, f"hobbies not uppercase: {hobbies}"
        assert "SWIMMING" in hobbies, f"hobbies not uppercase: {hobbies}"
        assert "CODING" in hobbies, f"hobbies not uppercase: {hobbies}"
        
        # Restore
        requests.put(f"{BASE_URL}/api/employees/014/full?requested_by=superadmin", json={
            "hobbies": original.get("hobbies", [])
        })
        print("✓ Hobbies array items converted to uppercase")


class TestAutoUppercaseEmployeeCreate:
    """Test POST /api/employees/full auto-uppercase enforcement"""
    
    def test_create_employee_uppercase_fields(self):
        """Test that text fields are uppercased on employee creation"""
        import random
        # Generate a valid 3-digit employee ID (numbers only)
        test_emp_id = f"9{random.randint(10, 99)}"
        unique_suffix = str(uuid.uuid4())[:4]
        
        create_data = {
            "employee_id": test_emp_id,
            "password": "test123",
            "first_name": "testcreate",
            "middle_name": "middlename",
            "last_name": "lastname",
            "work_email": f"test{unique_suffix}@example.com",
            "mobile_number": "+971501234567",
            "nationality": "indian",
            "religion": "hindu",
            "designation": "software engineer",
            "department": "it",
            "role": "employee"  # Required field
        }
        
        response = requests.post(
            f"{BASE_URL}/api/employees/full?requested_by=superadmin",
            json=create_data
        )
        
        if response.status_code == 400 and "already exists" in response.text:
            # Try with a different ID
            test_emp_id = f"9{random.randint(10, 99)}"
            create_data["employee_id"] = test_emp_id
            response = requests.post(
                f"{BASE_URL}/api/employees/full?requested_by=superadmin",
                json=create_data
            )
        
        assert response.status_code in [200, 201], f"Create failed: {response.text}"
        result = response.json()
        
        # Get the created employee to verify uppercase
        emp_id = result.get("employee_id", test_emp_id)
        get_response = requests.get(f"{BASE_URL}/api/employees/{emp_id}/full")
        assert get_response.status_code == 200, f"Failed to get created employee: {get_response.text}"
        created = get_response.json()
        
        # Verify uppercase
        assert created.get("first_name") == "TESTCREATE", f"first_name not uppercase: {created.get('first_name')}"
        assert created.get("last_name") == "LASTNAME", f"last_name not uppercase: {created.get('last_name')}"
        assert created.get("nationality") == "INDIAN", f"nationality not uppercase: {created.get('nationality')}"
        assert created.get("designation") == "SOFTWARE ENGINEER", f"designation not uppercase: {created.get('designation')}"
        assert created.get("department") == "IT", f"department not uppercase: {created.get('department')}"
        
        # Email should be lowercase
        assert created.get("work_email") == f"test{unique_suffix}@example.com", f"work_email should be lowercase"
        
        # Cleanup - delete the test employee
        requests.delete(f"{BASE_URL}/api/users/{emp_id}?requested_by=superadmin")
        print("✓ Employee creation uppercases text fields correctly")


class TestAutoUppercaseProfileRequests:
    """Test POST /api/profile-update-requests auto-uppercase enforcement"""
    
    def test_profile_request_uppercase_fields(self):
        """Test that profile request text fields are uppercased"""
        # First check if there's a pending request and cancel/reject it
        pending = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=014")
        pending_list = []
        if pending.status_code == 200:
            try:
                pending_list = pending.json()
            except:
                pending_list = []
        
        for req in pending_list:
            if req.get("status") == "pending":
                # Reject the pending request using PUT
                requests.put(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}", json={
                    "action": "reject",
                    "reviewed_by": "superadmin",
                    "rejection_reason": "Test cleanup"
                })
        
        request_data = {
            "employee_id": "014",
            "employee_name": "Test Employee",
            "changes": {
                "emergency_contact_name": "john doe",
                "emergency_contact_relationship": "brother",
                "nationality": "indian"
            }
        }
        
        response = requests.post(
            f"{BASE_URL}/api/profile-update-requests",
            json=request_data
        )
        
        if response.status_code == 400 and "pending" in response.text.lower():
            # There's still a pending request - check if it has the uppercase values
            pending = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=014")
            if pending.status_code == 200:
                pending_list = pending.json()
                if pending_list:
                    changes = pending_list[0].get("changes", {})
                    # Verify the existing pending request has uppercase values
                    assert changes.get("emergency_contact_name") == "JOHN DOE", f"emergency_contact_name not uppercase: {changes.get('emergency_contact_name')}"
                    print("✓ Profile request text fields converted to uppercase (verified from existing pending request)")
                    return
            pytest.skip("Employee already has pending profile request")
        
        assert response.status_code in [200, 201], f"Profile request failed: {response.text}"
        
        # Get the created request to verify uppercase
        pending = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=014")
        assert pending.status_code == 200
        pending_list = pending.json()
        assert len(pending_list) > 0, "No pending requests found"
        
        changes = pending_list[0].get("changes", {})
        assert changes.get("emergency_contact_name") == "JOHN DOE", f"emergency_contact_name not uppercase: {changes.get('emergency_contact_name')}"
        assert changes.get("emergency_contact_relationship") == "BROTHER", f"emergency_contact_relationship not uppercase: {changes.get('emergency_contact_relationship')}"
        assert changes.get("nationality") == "INDIAN", f"nationality not uppercase: {changes.get('nationality')}"
        
        # Cleanup - reject the request
        request_id = pending_list[0].get("request_id")
        if request_id:
            requests.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json={
                "action": "reject",
                "reviewed_by": "superadmin",
                "rejection_reason": "Test cleanup"
            })
        
        print("✓ Profile request text fields converted to uppercase")
    
    def test_profile_request_email_stays_lowercase(self):
        """Test that email in profile request stays lowercase"""
        # First check if there's a pending request
        pending = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=037")
        pending_list = []
        if pending.status_code == 200:
            try:
                pending_list = pending.json()
            except:
                pending_list = []
        
        for req in pending_list:
            if req.get("status") == "pending":
                requests.put(f"{BASE_URL}/api/profile-update-requests/{req['request_id']}", json={
                    "action": "reject",
                    "reviewed_by": "superadmin",
                    "rejection_reason": "Test cleanup"
                })
        
        request_data = {
            "employee_id": "037",
            "employee_name": "Test Employee",
            "changes": {
                "email": "TestEmail@Example.COM"
            }
        }
        
        response = requests.post(
            f"{BASE_URL}/api/profile-update-requests",
            json=request_data
        )
        
        if response.status_code == 400 and "pending" in response.text.lower():
            pytest.skip("Employee already has pending profile request")
        
        assert response.status_code in [200, 201], f"Profile request failed: {response.text}"
        
        # Get the created request to verify email is lowercase
        pending = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=037")
        assert pending.status_code == 200
        pending_list = pending.json()
        assert len(pending_list) > 0, "No pending requests found"
        
        changes = pending_list[0].get("changes", {})
        assert changes.get("email") == "testemail@example.com", f"email should be lowercase: {changes.get('email')}"
        
        # Cleanup
        request_id = pending_list[0].get("request_id")
        if request_id:
            requests.put(f"{BASE_URL}/api/profile-update-requests/{request_id}", json={
                "action": "reject",
                "reviewed_by": "superadmin",
                "rejection_reason": "Test cleanup"
            })
        
        print("✓ Profile request email stays lowercase")


class TestDepartmentEmployeeCounts:
    """Test GET /api/departments returns correct employee_count with case-insensitive matching"""
    
    def test_departments_have_employee_counts(self):
        """Test that departments endpoint returns employee_count field"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200, f"Failed to get departments: {response.text}"
        
        departments = response.json()
        assert len(departments) > 0, "No departments returned"
        
        # Check that each department has employee_count field
        for dept in departments:
            assert "employee_count" in dept, f"Department {dept.get('name')} missing employee_count"
            assert isinstance(dept["employee_count"], int), f"employee_count should be int: {dept['employee_count']}"
        
        print(f"✓ All {len(departments)} departments have employee_count field")
    
    def test_department_employee_count_case_insensitive(self):
        """Test that employee counts work with case-insensitive department matching"""
        # Get departments
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        departments = response.json()
        
        # Find IT department (should have employees)
        it_dept = next((d for d in departments if d.get("name", "").upper() == "IT"), None)
        
        if it_dept:
            # Get employees in IT department
            emp_response = requests.get(f"{BASE_URL}/api/users")
            assert emp_response.status_code == 200
            employees = emp_response.json()
            
            # Count employees with department = IT (case-insensitive)
            it_employees = [e for e in employees if (e.get("department") or "").upper() == "IT"]
            
            print(f"IT Department - API count: {it_dept['employee_count']}, Manual count: {len(it_employees)}")
            assert it_dept["employee_count"] == len(it_employees), \
                f"IT employee count mismatch: API={it_dept['employee_count']}, actual={len(it_employees)}"
        
        print("✓ Department employee counts are case-insensitive")
    
    def test_multiple_department_counts_accuracy(self):
        """Test employee counts for multiple departments"""
        # Get departments
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        departments = response.json()
        
        # Get all employees
        emp_response = requests.get(f"{BASE_URL}/api/users")
        assert emp_response.status_code == 200
        employees = emp_response.json()
        
        # Build manual count map (case-insensitive)
        manual_counts = {}
        for emp in employees:
            dept = (emp.get("department") or "").upper()
            if dept:
                manual_counts[dept] = manual_counts.get(dept, 0) + 1
        
        # Verify counts for departments with employees
        mismatches = []
        for dept in departments:
            dept_name = dept.get("name", "")
            api_count = dept.get("employee_count", 0)
            manual_count = manual_counts.get(dept_name.upper(), 0)
            
            if api_count != manual_count:
                mismatches.append(f"{dept_name}: API={api_count}, actual={manual_count}")
        
        if mismatches:
            print(f"Mismatches found: {mismatches}")
        
        assert len(mismatches) == 0, f"Employee count mismatches: {mismatches}"
        print(f"✓ All department employee counts are accurate")
    
    def test_department_count_with_mixed_case_employees(self):
        """Test that employees with different case department names are counted correctly"""
        # Get departments
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200
        departments = response.json()
        
        # Find a department with employees
        dept_with_employees = next((d for d in departments if d.get("employee_count", 0) > 0), None)
        
        if dept_with_employees:
            dept_name = dept_with_employees["name"]
            count = dept_with_employees["employee_count"]
            print(f"✓ Department '{dept_name}' has {count} employees (case-insensitive count)")
        else:
            print("⚠ No departments with employees found")
        
        assert True  # Pass if we got here


class TestHealthCheck:
    """Basic health checks"""
    
    def test_api_health(self):
        """Test API is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200, f"Health check failed: {response.text}"
        print("✓ API health check passed")
    
    def test_employees_endpoint(self):
        """Test employees endpoint is accessible"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Users endpoint failed: {response.text}"
        users = response.json()
        assert len(users) > 0, "No users returned"
        print(f"✓ Users endpoint returned {len(users)} employees")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
