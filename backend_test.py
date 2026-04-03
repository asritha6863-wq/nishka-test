#!/usr/bin/env python3
"""
Backend Testing Script for Profile Picture Feature
Tests the following endpoints:
1. POST /api/users (with profile_picture)
2. GET /api/users/{employee_id} (verify profile_picture inclusion)
3. GET /api/sales/store/{branch_id} (verify profile_picture in employee_breakdown)
"""

import requests
import json
import base64
import uuid
from datetime import datetime

# Base URL for API testing
BASE_URL = "https://employee-mgmt-portal-1.preview.emergentagent.com/api"

class ProfilePictureTests:
    def __init__(self):
        self.session = requests.Session()
        self.test_results = []
        self.created_users = []  # Track users created during testing
        
    def log_result(self, test_name, success, details=""):
        """Log test results"""
        status = "✅ PASS" if success else "❌ FAIL"
        self.test_results.append({
            "test": test_name,
            "status": status,
            "details": details
        })
        print(f"{status}: {test_name}")
        if details:
            print(f"   Details: {details}")
        print()
    
    def generate_test_image_base64(self):
        """Generate a small test image in base64 format (1x1 pixel PNG)"""
        # This is a minimal 1x1 pixel transparent PNG in base64
        return "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
    
    def login_hr_user(self):
        """Login as HR user to get authentication"""
        try:
            response = self.session.post(f"{BASE_URL}/login", json={
                "employee_id": "HR001",
                "password": "test123"
            })
            
            if response.status_code == 200:
                self.log_result("HR Login", True, "Successfully logged in as HR001")
                return True
            else:
                self.log_result("HR Login", False, f"HTTP {response.status_code}: {response.text}")
                return False
        except Exception as e:
            self.log_result("HR Login", False, f"Exception: {str(e)}")
            return False
    
    def test_create_user_with_profile_picture(self):
        """Test POST /api/users with profile_picture field"""
        test_name = "POST /api/users with profile_picture"
        
        try:
            # Generate unique employee ID for testing
            test_employee_id = f"TESTPROF{uuid.uuid4().hex[:6].upper()}"
            test_image_base64 = self.generate_test_image_base64()
            
            user_data = {
                "employee_id": test_employee_id,
                "name": "Profile Test User", 
                "email": f"{test_employee_id.lower()}@jewelry.com",
                "password": "testpass123",
                "role": "employee",
                "branch_id": "BRANCH_001",
                "manager_id": "MGR001",
                "director_id": "DIR001",
                "department": "Retail Sales",
                "profile_picture": test_image_base64
            }
            
            response = self.session.post(f"{BASE_URL}/users", json=user_data)
            
            if response.status_code == 200:
                response_data = response.json()
                
                # Verify the response contains the profile_picture
                if "profile_picture" in response_data and response_data["profile_picture"] == test_image_base64:
                    self.created_users.append(test_employee_id)
                    self.log_result(test_name, True, 
                                  f"User created successfully with profile_picture. Employee ID: {test_employee_id}")
                    return test_employee_id
                else:
                    self.log_result(test_name, False, 
                                  "User created but profile_picture missing or incorrect in response")
                    return None
            else:
                self.log_result(test_name, False, 
                              f"HTTP {response.status_code}: {response.text}")
                return None
                
        except Exception as e:
            self.log_result(test_name, False, f"Exception: {str(e)}")
            return None
    
    def test_get_user_with_profile_picture(self, employee_id):
        """Test GET /api/users/{employee_id} includes profile_picture"""
        test_name = f"GET /api/users/{employee_id} (profile_picture inclusion)"
        
        try:
            response = self.session.get(f"{BASE_URL}/users/{employee_id}")
            
            if response.status_code == 200:
                user_data = response.json()
                
                if "profile_picture" in user_data and user_data["profile_picture"]:
                    self.log_result(test_name, True, 
                                  f"Profile picture field present and populated")
                    return True
                else:
                    self.log_result(test_name, False, 
                                  "Profile picture field missing or empty in response")
                    return False
            else:
                self.log_result(test_name, False, 
                              f"HTTP {response.status_code}: {response.text}")
                return False
                
        except Exception as e:
            self.log_result(test_name, False, f"Exception: {str(e)}")
            return False
    
    def test_sales_store_employee_breakdown(self):
        """Test GET /api/sales/store/{branch_id} includes profile_picture in employee_breakdown"""
        test_name = "GET /api/sales/store/BRANCH_001 (employee_breakdown profile_picture)"
        
        try:
            # Test with the specified branch_id and parameters
            response = self.session.get(f"{BASE_URL}/sales/store/BRANCH_001", 
                                      params={"period": "month"})
            
            if response.status_code == 200:
                sales_data = response.json()
                
                if "employee_breakdown" in sales_data:
                    employee_breakdown = sales_data["employee_breakdown"]
                    
                    if len(employee_breakdown) > 0:
                        # Check if any employee has profile_picture field
                        has_profile_picture_field = any(
                            "profile_picture" in emp for emp in employee_breakdown
                        )
                        
                        if has_profile_picture_field:
                            # Count employees with actual profile pictures
                            employees_with_pics = [
                                emp for emp in employee_breakdown 
                                if emp.get("profile_picture") is not None
                            ]
                            
                            self.log_result(test_name, True, 
                                          f"Employee breakdown includes profile_picture field. "
                                          f"Found {len(employees_with_pics)} employees with profile pictures "
                                          f"out of {len(employee_breakdown)} total employees")
                            return True
                        else:
                            self.log_result(test_name, False, 
                                          "Employee breakdown missing profile_picture field")
                            return False
                    else:
                        self.log_result(test_name, True, 
                                      "No employees in breakdown (empty branch), but endpoint working")
                        return True
                else:
                    self.log_result(test_name, False, 
                                  "Response missing employee_breakdown field")
                    return False
            else:
                self.log_result(test_name, False, 
                              f"HTTP {response.status_code}: {response.text}")
                return False
                
        except Exception as e:
            self.log_result(test_name, False, f"Exception: {str(e)}")
            return False
    
    def test_existing_user_profile_picture(self):
        """Test existing users to see if any have profile pictures"""
        test_name = "Check existing users for profile pictures"
        
        try:
            # Try to get some existing users
            existing_employee_ids = ["EMP001", "MGR001", "DIR001", "HR001"]
            
            users_with_pics = 0
            total_checked = 0
            
            for emp_id in existing_employee_ids:
                try:
                    response = self.session.get(f"{BASE_URL}/users/{emp_id}")
                    if response.status_code == 200:
                        user_data = response.json()
                        total_checked += 1
                        
                        if user_data.get("profile_picture"):
                            users_with_pics += 1
                            
                except Exception:
                    continue  # Skip if user doesn't exist
            
            if total_checked > 0:
                self.log_result(test_name, True, 
                              f"Checked {total_checked} existing users. "
                              f"{users_with_pics} have profile pictures")
                return True
            else:
                self.log_result(test_name, False, "No existing users found to check")
                return False
                
        except Exception as e:
            self.log_result(test_name, False, f"Exception: {str(e)}")
            return False
    
    def run_all_tests(self):
        """Run all profile picture tests"""
        print("🧪 PROFILE PICTURE FEATURE TESTING")
        print("=" * 50)
        
        # Step 1: Login as HR
        if not self.login_hr_user():
            print("❌ Cannot proceed without HR authentication")
            return
        
        # Step 2: Test user creation with profile picture
        created_employee_id = self.test_create_user_with_profile_picture()
        
        # Step 3: Test retrieving user with profile picture
        if created_employee_id:
            self.test_get_user_with_profile_picture(created_employee_id)
        
        # Step 4: Test existing users for profile pictures
        self.test_existing_user_profile_picture()
        
        # Step 5: Test sales store endpoint
        self.test_sales_store_employee_breakdown()
        
        # Print summary
        self.print_summary()
    
    def print_summary(self):
        """Print test summary"""
        print("\n" + "=" * 50)
        print("📋 TEST SUMMARY")
        print("=" * 50)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results if "✅" in result["status"])
        failed_tests = total_tests - passed_tests
        
        for result in self.test_results:
            print(f"{result['status']}: {result['test']}")
            
        print(f"\n📊 RESULTS: {passed_tests}/{total_tests} tests passed")
        
        if failed_tests > 0:
            print(f"❌ {failed_tests} tests failed")
            print("\n🔧 FAILED TEST DETAILS:")
            for result in self.test_results:
                if "❌" in result["status"] and result["details"]:
                    print(f"- {result['test']}: {result['details']}")
        else:
            print("✅ All tests passed!")
        
        if self.created_users:
            print(f"\n🗑️  Test users created: {', '.join(self.created_users)}")
            print("   (These can be cleaned up if needed)")

def main():
    """Main test execution"""
    tester = ProfilePictureTests()
    tester.run_all_tests()

if __name__ == "__main__":
    main()