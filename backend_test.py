#!/usr/bin/env python3
"""
Backend API Testing for HOD Hierarchy Implementation
Tests the new Head Office HOD hierarchy backend changes in /app/backend/server.py
"""

import requests
import json
import sys
from datetime import datetime

# Backend URL from frontend/.env
BACKEND_URL = "https://reviewhub-43.preview.emergentagent.com/api"

class BackendTester:
    def __init__(self):
        self.session = requests.Session()
        self.test_results = []
        
    def log_test(self, test_name, success, details=""):
        """Log test result"""
        status = "✅ PASS" if success else "❌ FAIL"
        self.test_results.append({
            "test": test_name,
            "success": success,
            "details": details
        })
        print(f"{status}: {test_name}")
        if details:
            print(f"   Details: {details}")
    
    def test_create_head_office_hod(self):
        """Test Case 1: Create a Head Office HOD"""
        test_name = "Create Head Office HOD"
        
        try:
            # Test with HR department (non-retail = head office)
            hod_data = {
                "employee_id": "HODTEST001",
                "name": "Sarah Johnson",
                "email": "sarah.johnson@company.com",
                "password": "test123",
                "role": "hod",
                "department": "HR",
                "branch_id": ""  # Should be normalized to HEAD_OFFICE
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=hod_data)
            
            if response.status_code == 200:
                user_data = response.json()
                # Verify branch_id was normalized to HEAD_OFFICE
                if user_data.get("branch_id") == "HEAD_OFFICE":
                    self.log_test(test_name, True, f"HOD created successfully, branch_id normalized to HEAD_OFFICE")
                else:
                    self.log_test(test_name, False, f"Branch ID not normalized. Got: {user_data.get('branch_id')}")
            else:
                self.log_test(test_name, False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_head_office_manager_without_hod_id(self):
        """Test Case 2: Create Head Office Manager without hod_id should fail 400"""
        test_name = "Head Office Manager without hod_id (should fail)"
        
        try:
            manager_data = {
                "employee_id": "HOMGRTEST001",
                "name": "Michael Chen",
                "email": "michael.chen@company.com", 
                "password": "test123",
                "role": "manager",
                "department": "Finance",  # Non-retail = head office
                "branch_id": ""
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=manager_data)
            
            if response.status_code == 400:
                self.log_test(test_name, True, "Correctly rejected manager without hod_id")
            else:
                self.log_test(test_name, False, f"Expected 400, got {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_head_office_manager_with_hod_id(self):
        """Test Case 3: Create Head Office Manager with hod_id should succeed"""
        test_name = "Head Office Manager with hod_id (should succeed)"
        
        try:
            manager_data = {
                "employee_id": "HOMGRTEST002",
                "name": "Lisa Wang",
                "email": "lisa.wang@company.com",
                "password": "test123", 
                "role": "manager",
                "department": "IT",  # Non-retail = head office
                "hod_id": "HODTEST001"  # Reference to HOD created earlier
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=manager_data)
            
            if response.status_code == 200:
                user_data = response.json()
                if user_data.get("branch_id") == "HEAD_OFFICE" and user_data.get("hod_id") == "HODTEST001":
                    self.log_test(test_name, True, "Head Office manager created successfully with hod_id")
                else:
                    self.log_test(test_name, False, f"Incorrect data: branch_id={user_data.get('branch_id')}, hod_id={user_data.get('hod_id')}")
            else:
                self.log_test(test_name, False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_head_office_employee_missing_manager_id(self):
        """Test Case 4: Create Head Office Employee with hod_id but missing manager_id should fail 400"""
        test_name = "Head Office Employee missing manager_id (should fail)"
        
        try:
            employee_data = {
                "employee_id": "HOEMPTEST001",
                "name": "David Kumar",
                "email": "david.kumar@company.com",
                "password": "test123",
                "role": "employee", 
                "department": "Marketing",  # Non-retail = head office
                "hod_id": "HODTEST001"
                # Missing manager_id
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=employee_data)
            
            if response.status_code == 400:
                self.log_test(test_name, True, "Correctly rejected employee without manager_id")
            else:
                self.log_test(test_name, False, f"Expected 400, got {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_head_office_employee_with_both_ids(self):
        """Test Case 5: Create Head Office Employee with hod_id + manager_id should succeed"""
        test_name = "Head Office Employee with hod_id + manager_id (should succeed)"
        
        try:
            employee_data = {
                "employee_id": "HOEMPTEST002", 
                "name": "Emma Rodriguez",
                "email": "emma.rodriguez@company.com",
                "password": "test123",
                "role": "employee",
                "department": "Legal",  # Non-retail = head office
                "hod_id": "HODTEST001",
                "manager_id": "HOMGRTEST002"  # Reference to manager created earlier
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=employee_data)
            
            if response.status_code == 200:
                user_data = response.json()
                if (user_data.get("branch_id") == "HEAD_OFFICE" and 
                    user_data.get("hod_id") == "HODTEST001" and
                    user_data.get("manager_id") == "HOMGRTEST002"):
                    self.log_test(test_name, True, "Head Office employee created successfully")
                else:
                    self.log_test(test_name, False, f"Incorrect hierarchy data in response")
            else:
                self.log_test(test_name, False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_retail_manager_missing_director_id(self):
        """Test Case 6: Create retail manager missing director_id fails 400"""
        test_name = "Retail Manager missing director_id (should fail)"
        
        try:
            manager_data = {
                "employee_id": "RETMGRTEST001",
                "name": "Ahmed Hassan",
                "email": "ahmed.hassan@company.com",
                "password": "test123",
                "role": "manager",
                "department": "Retail Sales",  # Retail department
                "branch_id": "BR001"
                # Missing director_id
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=manager_data)
            
            if response.status_code == 400:
                self.log_test(test_name, True, "Correctly rejected retail manager without director_id")
            else:
                self.log_test(test_name, False, f"Expected 400, got {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_retail_employee_missing_director_id(self):
        """Test Case 7: Create retail employee missing director_id fails 400"""
        test_name = "Retail Employee missing director_id (should fail)"
        
        try:
            employee_data = {
                "employee_id": "RETEMPTEST001",
                "name": "Fatima Al-Zahra",
                "email": "fatima.alzahra@company.com",
                "password": "test123",
                "role": "employee",
                "department": "Retail Sales",  # Retail department
                "branch_id": "BR001",
                "manager_id": "MGR001"
                # Missing director_id
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=employee_data)
            
            if response.status_code == 400:
                self.log_test(test_name, True, "Correctly rejected retail employee without director_id")
            else:
                self.log_test(test_name, False, f"Expected 400, got {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_update_user_department_normalization(self):
        """Test Case 8: Update user department to non-retail and ensure branch_id normalized to HEAD_OFFICE"""
        test_name = "Update user department normalization"
        
        try:
            # First create a retail employee
            employee_data = {
                "employee_id": "UPDATETEST001",
                "name": "Omar Khalil",
                "email": "omar.khalil@company.com",
                "password": "test123",
                "role": "employee",
                "department": "Retail Sales",
                "branch_id": "BR001",
                "director_id": "DIR001",
                "manager_id": "MGR001"
            }
            
            create_response = self.session.post(f"{BACKEND_URL}/users", json=employee_data)
            
            if create_response.status_code != 200:
                self.log_test(test_name, False, f"Failed to create test user: {create_response.status_code}")
                return
            
            # Now update to non-retail department
            update_data = {
                "department": "Accounting",  # Non-retail = head office
                "hod_id": "HODTEST001",  # Required for head office employee
                "manager_id": "HOMGRTEST002"  # Required for employee
            }
            
            update_response = self.session.put(f"{BACKEND_URL}/users/UPDATETEST001", json=update_data)
            
            if update_response.status_code == 200:
                user_data = update_response.json()
                if user_data.get("branch_id") == "HEAD_OFFICE":
                    self.log_test(test_name, True, "Department update correctly normalized branch_id to HEAD_OFFICE")
                else:
                    self.log_test(test_name, False, f"Branch ID not normalized on update. Got: {user_data.get('branch_id')}")
            else:
                self.log_test(test_name, False, f"Update failed: HTTP {update_response.status_code}: {update_response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def test_branch_id_head_office_detection(self):
        """Test Case 9: Test branch_id = HEAD_OFFICE detection"""
        test_name = "Branch ID HEAD_OFFICE detection"
        
        try:
            # Create user with explicit HEAD_OFFICE branch_id
            hod_data = {
                "employee_id": "HODTEST002",
                "name": "Jennifer Smith",
                "email": "jennifer.smith@company.com",
                "password": "test123",
                "role": "hod",
                "department": "Operations",
                "branch_id": "HEAD_OFFICE"  # Explicit HEAD_OFFICE
            }
            
            response = self.session.post(f"{BACKEND_URL}/users", json=hod_data)
            
            if response.status_code == 200:
                user_data = response.json()
                if user_data.get("branch_id") == "HEAD_OFFICE":
                    self.log_test(test_name, True, "Explicit HEAD_OFFICE branch_id handled correctly")
                else:
                    self.log_test(test_name, False, f"Branch ID changed unexpectedly: {user_data.get('branch_id')}")
            else:
                self.log_test(test_name, False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test(test_name, False, f"Exception: {str(e)}")
    
    def run_all_tests(self):
        """Run all HOD hierarchy tests"""
        print("=" * 60)
        print("TESTING HOD HIERARCHY BACKEND IMPLEMENTATION")
        print("=" * 60)
        
        # Run tests in order
        self.test_create_head_office_hod()
        self.test_head_office_manager_without_hod_id()
        self.test_head_office_manager_with_hod_id()
        self.test_head_office_employee_missing_manager_id()
        self.test_head_office_employee_with_both_ids()
        self.test_retail_manager_missing_director_id()
        self.test_retail_employee_missing_director_id()
        self.test_update_user_department_normalization()
        self.test_branch_id_head_office_detection()
        
        # Summary
        print("\n" + "=" * 60)
        print("TEST SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for result in self.test_results if result["success"])
        total = len(self.test_results)
        
        print(f"Total Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {total - passed}")
        print(f"Success Rate: {(passed/total)*100:.1f}%")
        
        if total - passed > 0:
            print("\nFAILED TESTS:")
            for result in self.test_results:
                if not result["success"]:
                    print(f"❌ {result['test']}: {result['details']}")
        
        return passed == total

if __name__ == "__main__":
    tester = BackendTester()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)