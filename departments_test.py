#!/usr/bin/env python3
"""
Backend API Testing for Departments Master APIs
Tests the new department management endpoints with HR-only access control
"""

import requests
import json
import sys
from datetime import datetime
from typing import Dict, Any, List

# Backend URL from frontend/.env
BASE_URL = "https://retail-analytics-hub-18.preview.emergentagent.com/api"

# Test credentials from TEST_CREDENTIALS.md and setup script
TEST_USERS = {
    "hr": {"employee_id": "HR001", "password": "test123", "role": "hr"},
    "coo": {"employee_id": "COO001", "password": "test123", "role": "coo"},
    "director": {"employee_id": "DIR001", "password": "test123", "role": "director"},
}

class DepartmentAPITester:
    def __init__(self):
        self.session = requests.Session()
        self.test_results = []
        self.created_departments = []  # Track created departments for cleanup
        
    def log_test(self, test_name: str, success: bool, message: str, details: Dict = None):
        """Log test results"""
        result = {
            "test": test_name,
            "success": success,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "details": details or {}
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name}: {message}")
        if details and not success:
            print(f"    Details: {details}")
    
    def login_user(self, user_type: str) -> Dict[str, Any]:
        """Login and return user info"""
        user_creds = TEST_USERS[user_type]
        try:
            response = self.session.post(f"{BASE_URL}/login", json=user_creds)
            if response.status_code == 200:
                user_data = response.json()["user"]
                self.log_test(f"Login {user_type.upper()}", True, f"Successfully logged in as {user_data['name']}")
                return user_data
            else:
                self.log_test(f"Login {user_type.upper()}", False, f"Login failed: {response.text}")
                return {}
        except Exception as e:
            self.log_test(f"Login {user_type.upper()}", False, f"Login error: {str(e)}")
            return {}
    
    def test_list_departments(self, include_inactive: bool = False):
        """Test GET /api/departments"""
        try:
            params = {"include_inactive": str(include_inactive).lower()}
            response = self.session.get(f"{BASE_URL}/departments", params=params)
            
            if response.status_code == 200:
                departments = response.json()
                active_count = len([d for d in departments if d.get("is_active", True)])
                inactive_count = len([d for d in departments if not d.get("is_active", True)])
                
                self.log_test(
                    f"List Departments (include_inactive={include_inactive})",
                    True,
                    f"Retrieved {len(departments)} departments (Active: {active_count}, Inactive: {inactive_count})",
                    {"total": len(departments), "active": active_count, "inactive": inactive_count}
                )
                return departments
            else:
                self.log_test(
                    f"List Departments (include_inactive={include_inactive})",
                    False,
                    f"Failed to list departments: {response.text}",
                    {"status_code": response.status_code}
                )
                return []
        except Exception as e:
            self.log_test(
                f"List Departments (include_inactive={include_inactive})",
                False,
                f"Error: {str(e)}"
            )
            return []
    
    def test_create_department_as_hr(self, dept_name: str):
        """Test POST /api/departments as HR user"""
        try:
            params = {"created_by": "HR001"}
            data = {"name": dept_name}
            response = self.session.post(f"{BASE_URL}/departments", params=params, json=data)
            
            if response.status_code == 200:
                department = response.json()
                self.created_departments.append(department["department_id"])
                self.log_test(
                    f"Create Department as HR",
                    True,
                    f"Successfully created department '{dept_name}' with ID {department['department_id']}",
                    {"department_id": department["department_id"], "name": dept_name}
                )
                return department
            else:
                self.log_test(
                    f"Create Department as HR",
                    False,
                    f"Failed to create department: {response.text}",
                    {"status_code": response.status_code, "dept_name": dept_name}
                )
                return None
        except Exception as e:
            self.log_test(
                f"Create Department as HR",
                False,
                f"Error: {str(e)}"
            )
            return None
    
    def test_create_department_as_non_hr(self, user_type: str, dept_name: str):
        """Test POST /api/departments as non-HR user (should fail with 403)"""
        try:
            user_id = TEST_USERS[user_type]["employee_id"]
            params = {"created_by": user_id}
            data = {"name": dept_name}
            response = self.session.post(f"{BASE_URL}/departments", params=params, json=data)
            
            if response.status_code == 403:
                self.log_test(
                    f"Create Department as {user_type.upper()} (403 Expected)",
                    True,
                    f"Correctly rejected {user_type.upper()} user with 403 Forbidden",
                    {"user_id": user_id, "status_code": response.status_code}
                )
                return True
            else:
                self.log_test(
                    f"Create Department as {user_type.upper()} (403 Expected)",
                    False,
                    f"Expected 403 but got {response.status_code}: {response.text}",
                    {"user_id": user_id, "status_code": response.status_code}
                )
                return False
        except Exception as e:
            self.log_test(
                f"Create Department as {user_type.upper()} (403 Expected)",
                False,
                f"Error: {str(e)}"
            )
            return False
    
    def test_update_department_as_hr(self, department_id: str, new_name: str):
        """Test PUT /api/departments/{department_id} as HR user"""
        try:
            params = {"updated_by": "HR001"}
            data = {"name": new_name}
            response = self.session.put(f"{BASE_URL}/departments/{department_id}", params=params, json=data)
            
            if response.status_code == 200:
                department = response.json()
                self.log_test(
                    f"Update Department as HR",
                    True,
                    f"Successfully updated department to '{new_name}'",
                    {"department_id": department_id, "new_name": new_name}
                )
                return department
            else:
                self.log_test(
                    f"Update Department as HR",
                    False,
                    f"Failed to update department: {response.text}",
                    {"status_code": response.status_code, "department_id": department_id}
                )
                return None
        except Exception as e:
            self.log_test(
                f"Update Department as HR",
                False,
                f"Error: {str(e)}"
            )
            return None
    
    def test_update_department_as_non_hr(self, user_type: str, department_id: str, new_name: str):
        """Test PUT /api/departments/{department_id} as non-HR user (should fail with 403)"""
        try:
            user_id = TEST_USERS[user_type]["employee_id"]
            params = {"updated_by": user_id}
            data = {"name": new_name}
            response = self.session.put(f"{BASE_URL}/departments/{department_id}", params=params, json=data)
            
            if response.status_code == 403:
                self.log_test(
                    f"Update Department as {user_type.upper()} (403 Expected)",
                    True,
                    f"Correctly rejected {user_type.upper()} user with 403 Forbidden",
                    {"user_id": user_id, "status_code": response.status_code}
                )
                return True
            else:
                self.log_test(
                    f"Update Department as {user_type.upper()} (403 Expected)",
                    False,
                    f"Expected 403 but got {response.status_code}: {response.text}",
                    {"user_id": user_id, "status_code": response.status_code}
                )
                return False
        except Exception as e:
            self.log_test(
                f"Update Department as {user_type.upper()} (403 Expected)",
                False,
                f"Error: {str(e)}"
            )
            return False
    
    def test_deactivate_department_as_hr(self, department_id: str):
        """Test POST /api/departments/{department_id}/deactivate as HR user"""
        try:
            params = {"updated_by": "HR001"}
            response = self.session.post(f"{BASE_URL}/departments/{department_id}/deactivate", params=params)
            
            if response.status_code == 200:
                department = response.json()
                self.log_test(
                    f"Deactivate Department as HR",
                    True,
                    f"Successfully deactivated department (is_active: {department.get('is_active')})",
                    {"department_id": department_id, "is_active": department.get("is_active")}
                )
                return department
            else:
                self.log_test(
                    f"Deactivate Department as HR",
                    False,
                    f"Failed to deactivate department: {response.text}",
                    {"status_code": response.status_code, "department_id": department_id}
                )
                return None
        except Exception as e:
            self.log_test(
                f"Deactivate Department as HR",
                False,
                f"Error: {str(e)}"
            )
            return None
    
    def test_deactivate_department_as_non_hr(self, user_type: str, department_id: str):
        """Test POST /api/departments/{department_id}/deactivate as non-HR user (should fail with 403)"""
        try:
            user_id = TEST_USERS[user_type]["employee_id"]
            params = {"updated_by": user_id}
            response = self.session.post(f"{BASE_URL}/departments/{department_id}/deactivate", params=params)
            
            if response.status_code == 403:
                self.log_test(
                    f"Deactivate Department as {user_type.upper()} (403 Expected)",
                    True,
                    f"Correctly rejected {user_type.upper()} user with 403 Forbidden",
                    {"user_id": user_id, "status_code": response.status_code}
                )
                return True
            else:
                self.log_test(
                    f"Deactivate Department as {user_type.upper()} (403 Expected)",
                    False,
                    f"Expected 403 but got {response.status_code}: {response.text}",
                    {"user_id": user_id, "status_code": response.status_code}
                )
                return False
        except Exception as e:
            self.log_test(
                f"Deactivate Department as {user_type.upper()} (403 Expected)",
                False,
                f"Error: {str(e)}"
            )
            return False
    
    def test_audit_logs(self, entity_type: str = "department", limit: int = 50):
        """Test GET /api/audit-logs"""
        try:
            params = {"entity_type": entity_type, "limit": limit}
            response = self.session.get(f"{BASE_URL}/audit-logs", params=params)
            
            if response.status_code == 200:
                logs = response.json()
                create_logs = [log for log in logs if log.get("action") == "create"]
                update_logs = [log for log in logs if log.get("action") == "update"]
                deactivate_logs = [log for log in logs if log.get("action") == "deactivate"]
                
                self.log_test(
                    f"Audit Logs ({entity_type})",
                    True,
                    f"Retrieved {len(logs)} audit logs (Create: {len(create_logs)}, Update: {len(update_logs)}, Deactivate: {len(deactivate_logs)})",
                    {
                        "total_logs": len(logs),
                        "create_count": len(create_logs),
                        "update_count": len(update_logs),
                        "deactivate_count": len(deactivate_logs)
                    }
                )
                return logs
            else:
                self.log_test(
                    f"Audit Logs ({entity_type})",
                    False,
                    f"Failed to retrieve audit logs: {response.text}",
                    {"status_code": response.status_code}
                )
                return []
        except Exception as e:
            self.log_test(
                f"Audit Logs ({entity_type})",
                False,
                f"Error: {str(e)}"
            )
            return []
    
    def run_comprehensive_test(self):
        """Run all department API tests"""
        print("\n" + "="*80)
        print("🧪 DEPARTMENTS MASTER APIs - COMPREHENSIVE TESTING")
        print("="*80)
        
        # Step 1: Login as HR user
        print("\n[Step 1] Authentication Testing")
        print("-" * 50)
        hr_user = self.login_user("hr")
        if not hr_user:
            print("❌ Cannot proceed without HR login")
            return False
        
        # Step 2: Test listing departments (initial state)
        print("\n[Step 2] Initial Department Listing")
        print("-" * 50)
        initial_active_depts = self.test_list_departments(include_inactive=False)
        initial_all_depts = self.test_list_departments(include_inactive=True)
        
        # Step 3: Test creating department as HR
        print("\n[Step 3] Department Creation (HR User)")
        print("-" * 50)
        test_dept_name = f"Test Department {datetime.now().strftime('%H%M%S')}"
        created_dept = self.test_create_department_as_hr(test_dept_name)
        
        if created_dept:
            # Verify it appears in the list
            updated_depts = self.test_list_departments(include_inactive=False)
            if len(updated_depts) > len(initial_active_depts):
                self.log_test("Department Creation Verification", True, "New department appears in active list")
            else:
                self.log_test("Department Creation Verification", False, "New department not found in active list")
        
        # Step 4: Test creating department as non-HR users (should fail)
        print("\n[Step 4] Department Creation (Non-HR Users - Should Fail)")
        print("-" * 50)
        self.test_create_department_as_non_hr("coo", f"Unauthorized Dept COO {datetime.now().strftime('%H%M%S')}")
        self.test_create_department_as_non_hr("director", f"Unauthorized Dept DIR {datetime.now().strftime('%H%M%S')}")
        
        # Step 5: Test updating department as HR
        print("\n[Step 5] Department Update (HR User)")
        print("-" * 50)
        if created_dept:
            updated_name = f"Updated {test_dept_name}"
            self.test_update_department_as_hr(created_dept["department_id"], updated_name)
        
        # Step 6: Test updating department as non-HR users (should fail)
        print("\n[Step 6] Department Update (Non-HR Users - Should Fail)")
        print("-" * 50)
        if created_dept:
            self.test_update_department_as_non_hr("coo", created_dept["department_id"], "Unauthorized Update COO")
            self.test_update_department_as_non_hr("director", created_dept["department_id"], "Unauthorized Update DIR")
        
        # Step 7: Test deactivating department as HR
        print("\n[Step 7] Department Deactivation (HR User)")
        print("-" * 50)
        if created_dept:
            self.test_deactivate_department_as_hr(created_dept["department_id"])
            
            # Verify it disappears from active list but appears in include_inactive=true
            active_after_deactivate = self.test_list_departments(include_inactive=False)
            all_after_deactivate = self.test_list_departments(include_inactive=True)
            
            active_has_dept = any(d["department_id"] == created_dept["department_id"] for d in active_after_deactivate)
            all_has_dept = any(d["department_id"] == created_dept["department_id"] for d in all_after_deactivate)
            
            if not active_has_dept and all_has_dept:
                self.log_test("Deactivation Verification", True, "Deactivated department correctly filtered from active list but present in full list")
            else:
                self.log_test("Deactivation Verification", False, f"Deactivation filtering issue - Active: {active_has_dept}, All: {all_has_dept}")
        
        # Step 8: Test deactivating department as non-HR users (should fail)
        print("\n[Step 8] Department Deactivation (Non-HR Users - Should Fail)")
        print("-" * 50)
        if created_dept:
            self.test_deactivate_department_as_non_hr("coo", created_dept["department_id"])
            self.test_deactivate_department_as_non_hr("director", created_dept["department_id"])
        
        # Step 9: Test audit logs
        print("\n[Step 9] Audit Logs Verification")
        print("-" * 50)
        audit_logs = self.test_audit_logs("department", 50)
        
        # Check if our operations are logged
        if created_dept and audit_logs:
            dept_id = created_dept["department_id"]
            create_log = any(log.get("entity_id") == dept_id and log.get("action") == "create" for log in audit_logs)
            update_log = any(log.get("entity_id") == dept_id and log.get("action") == "update" for log in audit_logs)
            deactivate_log = any(log.get("entity_id") == dept_id and log.get("action") == "deactivate" for log in audit_logs)
            
            if create_log:
                self.log_test("Audit Log - Create", True, "Create operation properly logged")
            else:
                self.log_test("Audit Log - Create", False, "Create operation not found in audit logs")
            
            if update_log:
                self.log_test("Audit Log - Update", True, "Update operation properly logged")
            else:
                self.log_test("Audit Log - Update", False, "Update operation not found in audit logs")
            
            if deactivate_log:
                self.log_test("Audit Log - Deactivate", True, "Deactivate operation properly logged")
            else:
                self.log_test("Audit Log - Deactivate", False, "Deactivate operation not found in audit logs")
        
        return True
    
    def print_summary(self):
        """Print test summary"""
        print("\n" + "="*80)
        print("📊 TEST SUMMARY")
        print("="*80)
        
        total_tests = len(self.test_results)
        passed_tests = len([r for r in self.test_results if r["success"]])
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"✅ Passed: {passed_tests}")
        print(f"❌ Failed: {failed_tests}")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        if failed_tests > 0:
            print(f"\n🚨 FAILED TESTS:")
            for result in self.test_results:
                if not result["success"]:
                    print(f"  • {result['test']}: {result['message']}")
        
        print("\n" + "="*80)
        return failed_tests == 0

def main():
    """Main test execution"""
    tester = DepartmentAPITester()
    
    try:
        success = tester.run_comprehensive_test()
        all_passed = tester.print_summary()
        
        # Return appropriate exit code
        sys.exit(0 if all_passed else 1)
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Testing interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n💥 Unexpected error during testing: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()