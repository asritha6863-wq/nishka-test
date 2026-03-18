"""
Test Suite for Admin Password Reset Feature
- Password validation API
- Admin password reset API
- User password change API
- Login returns must_change_password flag
"""
import pytest
import requests
import os
import re

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', '').rstrip('/')

class TestPasswordValidation:
    """Test password validation endpoint"""
    
    def test_password_validate_weak_password(self):
        """Test validating a weak password"""
        response = requests.post(f"{BASE_URL}/api/password/validate", json={
            "password": "weak"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["is_valid"] == False
        assert data["strength"] == "weak"
        assert len(data["errors"]) > 0
        print(f"Weak password validation: {data}")
    
    def test_password_validate_medium_password(self):
        """Test validating a medium strength password"""
        response = requests.post(f"{BASE_URL}/api/password/validate", json={
            "password": "Password1"  # Missing special char
        })
        assert response.status_code == 200
        data = response.json()
        assert data["is_valid"] == False
        assert data["strength"] in ["weak", "medium"]
        print(f"Medium password validation: {data}")
    
    def test_password_validate_strong_password(self):
        """Test validating a strong password"""
        response = requests.post(f"{BASE_URL}/api/password/validate", json={
            "password": "Test@123!"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["is_valid"] == True
        assert data["strength"] == "strong"
        assert len(data["errors"]) == 0
        print(f"Strong password validation: {data}")
    
    def test_password_validate_missing_uppercase(self):
        """Test password missing uppercase"""
        response = requests.post(f"{BASE_URL}/api/password/validate", json={
            "password": "test@123!"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["is_valid"] == False
        assert any("uppercase" in e.lower() for e in data["errors"])
        print(f"Missing uppercase validation: {data}")
    
    def test_password_validate_missing_special_char(self):
        """Test password missing special character"""
        response = requests.post(f"{BASE_URL}/api/password/validate", json={
            "password": "TestPass123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["is_valid"] == False
        assert any("special" in e.lower() for e in data["errors"])
        print(f"Missing special char validation: {data}")


class TestPasswordReset:
    """Test admin password reset functionality"""
    
    def test_password_reset_by_hr(self):
        """Test HR can reset employee password"""
        response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "EMP001",
            "reset_by": "HR001"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "temporary_password" in data
        temp_pass = data["temporary_password"]
        # Verify temp password meets requirements
        assert len(temp_pass) >= 8
        assert re.search(r'[A-Z]', temp_pass)
        assert re.search(r'[a-z]', temp_pass)
        assert re.search(r'\d', temp_pass)
        assert re.search(r'[!@#$%^&*()_+\-=]', temp_pass)
        print(f"HR password reset successful, temp password: {temp_pass}")
        return temp_pass
    
    def test_password_reset_by_superadmin(self):
        """Test SuperAdmin can reset employee password"""
        response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "EMP001",
            "reset_by": "superadmin"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "temporary_password" in data
        print(f"SuperAdmin password reset successful")
    
    def test_password_reset_by_regular_employee_fails(self):
        """Test regular employee cannot reset passwords"""
        response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "HR001",  # Try to reset HR password
            "reset_by": "EMP001"  # As employee
        })
        assert response.status_code == 403
        data = response.json()
        assert "HR, COO, or SuperAdmin" in data["detail"]
        print(f"Employee reset correctly blocked: {data}")
    
    def test_password_reset_nonexistent_user(self):
        """Test reset for non-existent user returns 404"""
        response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "NONEXISTENT123",
            "reset_by": "HR001"
        })
        assert response.status_code == 404
        print("Non-existent user reset correctly returns 404")


class TestLoginMustChangePassword:
    """Test login returns must_change_password flag"""
    
    def test_login_with_must_change_password_flag(self):
        """Test that login returns must_change_password flag after reset"""
        # First, reset the password as HR
        reset_response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "EMP001",
            "reset_by": "HR001"
        })
        assert reset_response.status_code == 200
        temp_password = reset_response.json()["temporary_password"]
        
        # Now login with the temp password
        login_response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": temp_password
        })
        assert login_response.status_code == 200
        data = login_response.json()
        assert "must_change_password" in data
        assert data["must_change_password"] == True
        print(f"Login correctly shows must_change_password: {data['must_change_password']}")


class TestPasswordChange:
    """Test user password change functionality"""
    
    def test_password_change_after_reset(self):
        """Test user can change password after admin reset"""
        # First reset the password
        reset_response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "EMP001",
            "reset_by": "HR001"
        })
        assert reset_response.status_code == 200
        temp_password = reset_response.json()["temporary_password"]
        
        # Change to new password (forced change - no current_password needed)
        new_password = "NewTest@123!"
        change_response = requests.post(f"{BASE_URL}/api/password/change", json={
            "employee_id": "EMP001",
            "new_password": new_password
        })
        assert change_response.status_code == 200
        data = change_response.json()
        assert data["success"] == True
        print(f"Password change successful: {data}")
        
        # Verify login works with new password
        login_response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": new_password
        })
        assert login_response.status_code == 200
        login_data = login_response.json()
        # After changing, must_change_password should be False
        assert login_data.get("must_change_password", False) == False
        print(f"Login with new password successful, must_change_password: {login_data.get('must_change_password')}")
    
    def test_password_change_weak_password_rejected(self):
        """Test changing to a weak password is rejected"""
        # First reset to ensure must_change_password is True
        requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "EMP001",
            "reset_by": "HR001"
        })
        
        # Try to change to weak password
        change_response = requests.post(f"{BASE_URL}/api/password/change", json={
            "employee_id": "EMP001",
            "new_password": "weak"
        })
        assert change_response.status_code == 400
        data = change_response.json()
        assert "errors" in data["detail"] or "requirement" in str(data).lower()
        print(f"Weak password correctly rejected: {data}")
    
    def test_password_change_for_nonexistent_user(self):
        """Test password change for non-existent user"""
        response = requests.post(f"{BASE_URL}/api/password/change", json={
            "employee_id": "NONEXISTENT123",
            "new_password": "Test@123!"
        })
        assert response.status_code == 404
        print("Non-existent user password change correctly returns 404")


class TestFullPasswordResetFlow:
    """Test the complete password reset flow end-to-end"""
    
    def test_complete_flow(self):
        """
        Test complete flow:
        1. HR resets employee password
        2. Employee logs in with temp password
        3. Login shows must_change_password flag
        4. Employee changes password
        5. Employee logs in with new password
        6. must_change_password is now False
        """
        print("\n=== TESTING COMPLETE PASSWORD RESET FLOW ===")
        
        # Step 1: HR resets employee password
        print("\n1. HR resets EMP001 password...")
        reset_response = requests.post(f"{BASE_URL}/api/password/reset", json={
            "employee_id": "EMP001",
            "reset_by": "HR001"
        })
        assert reset_response.status_code == 200
        temp_password = reset_response.json()["temporary_password"]
        print(f"   Temp password generated: {temp_password}")
        
        # Step 2 & 3: Employee logs in with temp password
        print("\n2. Employee logs in with temp password...")
        login_response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": temp_password
        })
        assert login_response.status_code == 200
        login_data = login_response.json()
        assert login_data["must_change_password"] == True
        print(f"   Login successful, must_change_password: {login_data['must_change_password']}")
        
        # Step 4: Employee changes password
        print("\n3. Employee changes password...")
        new_password = "Test@123"  # Strong password meeting all requirements
        change_response = requests.post(f"{BASE_URL}/api/password/change", json={
            "employee_id": "EMP001",
            "new_password": new_password
        })
        assert change_response.status_code == 200
        print(f"   Password changed successfully")
        
        # Step 5 & 6: Login with new password
        print("\n4. Employee logs in with new password...")
        final_login = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": new_password
        })
        assert final_login.status_code == 200
        final_data = final_login.json()
        assert final_data.get("must_change_password", False) == False
        print(f"   Login successful, must_change_password: {final_data.get('must_change_password')}")
        
        print("\n=== COMPLETE FLOW TEST PASSED ===")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
