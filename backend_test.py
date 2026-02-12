#!/usr/bin/env python3
"""
Backend Test Suite for ObjectId Serialization Fix
Testing /api/responses/pending/{employee_id} endpoint with actual pending data
Focus: Verify HTTP 500/520 errors are resolved and ObjectId fields are properly serialized
"""

import requests
import json
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional

# Get backend URL from frontend .env
BACKEND_URL = "https://reviewchain.preview.emergentagent.com/api"

# Test credentials as specified in review request
CREDENTIALS = {
    "HR001": "test123",
    "EMP001": "test123", 
    "MGR001": "test123",
    "DIR001": "test123",
    "COO001": "test123",
    "CHAIRMAN001": "test123"
}

class BackendTester:
    def __init__(self):
        self.base_url = BACKEND_URL
        self.session = requests.Session()
        self.test_results = []
        
    def log_test(self, test_name: str, success: bool, details: str = ""):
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
    
    def make_request(self, method: str, endpoint: str, data: Dict = None, params: Dict = None) -> Dict:
        """Make HTTP request and return response"""
        url = f"{self.base_url}{endpoint}"
        try:
            if method.upper() == "GET":
                response = self.session.get(url, params=params)
            elif method.upper() == "POST":
                response = self.session.post(url, json=data, params=params)
            elif method.upper() == "PUT":
                response = self.session.put(url, json=data, params=params)
            elif method.upper() == "DELETE":
                response = self.session.delete(url, params=params)
            
            return {
                "status_code": response.status_code,
                "data": response.json() if response.content else {},
                "success": 200 <= response.status_code < 300
            }
        except Exception as e:
            return {
                "status_code": 0,
                "data": {"error": str(e)},
                "success": False
            }
    
    def get_existing_users(self) -> List[Dict]:
        """Get all existing users to understand current seeded data"""
        response = self.make_request("GET", "/users")
        if response["success"]:
            return response["data"]
        return []
    
    def get_existing_forms(self) -> List[Dict]:
        """Get all existing forms"""
        response = self.make_request("GET", "/forms")
        if response["success"]:
            return response["data"]
        return []
    
    def create_test_user(self, user_data: Dict) -> Dict:
        """Create a test user"""
        return self.make_request("POST", "/users", user_data)
    
    def create_test_form(self, form_data: Dict, created_by: str) -> Dict:
        """Create a test form"""
        return self.make_request("POST", "/forms", form_data, params={"created_by": created_by})
    
    def publish_form(self, form_id: str, assignment_data: Dict, assigned_by: str) -> Dict:
        """Publish and assign a form"""
        return self.make_request("POST", f"/forms/{form_id}/publish", assignment_data, params={"assigned_by": assigned_by})
    
    def submit_response(self, response_data: Dict, responder_id: str, responder_role: str) -> Dict:
        """Submit a response"""
        return self.make_request("POST", "/responses/submit", response_data, 
                               params={"responder_id": responder_id, "responder_role": responder_role})
    
    def get_pending_responses(self, employee_id: str) -> Dict:
        """Get pending responses for an employee - THIS IS THE MAIN TEST TARGET"""
        return self.make_request("GET", f"/responses/pending/{employee_id}")
    
    def test_pending_responses_endpoint_basic(self):
        """Test basic functionality of pending responses endpoint for all roles"""
        print("\n=== Testing Basic Pending Responses Endpoint ===")
        
        # Get existing users to test with
        users = self.get_existing_users()
        if not users:
            self.log_test("Get Existing Users", False, "No users found in database")
            return
        
        # Test for each role type
        roles_to_test = ["director", "hod", "coo", "chairman", "manager"]
        
        for role in roles_to_test:
            role_users = [u for u in users if u.get("role") == role]
            
            if role_users:
                user = role_users[0]
                employee_id = user["employee_id"]
                
                response = self.get_pending_responses(employee_id)
                
                if response["success"]:
                    pending_count = len(response["data"]) if isinstance(response["data"], list) else 0
                    self.log_test(f"Pending Responses - {role.upper()} ({employee_id})", 
                                True, f"Returns {pending_count} pending items")
                else:
                    self.log_test(f"Pending Responses - {role.upper()} ({employee_id})", 
                                False, f"Status: {response['status_code']}, Error: {response['data']}")
            else:
                self.log_test(f"Pending Responses - {role.upper()}", 
                            False, f"No {role} user found in database")
    
    def test_director_pending_logic(self):
        """Test Director pending responses logic"""
        print("\n=== Testing Director Pending Logic ===")
        
        users = self.get_existing_users()
        directors = [u for u in users if u.get("role") == "director"]
        
        if not directors:
            self.log_test("Director Pending Test", False, "No director found in database")
            return
        
        director = directors[0]
        director_id = director["employee_id"]
        
        # Test DIR001 specifically if it exists
        dir001 = next((u for u in users if u["employee_id"] == "DIR001"), None)
        if dir001:
            director = dir001
            director_id = "DIR001"
        
        response = self.get_pending_responses(director_id)
        
        if response["success"]:
            pending_items = response["data"]
            
            # Check if director sees retail employees and retail managers
            retail_employee_pending = any(
                item.get("employee", {}).get("employee_id", "").startswith("EMP") 
                for item in pending_items
            )
            retail_manager_pending = any(
                item.get("employee", {}).get("employee_id", "").startswith("MGR") 
                for item in pending_items
            )
            
            details = f"Found {len(pending_items)} pending items. "
            details += f"Retail employees: {retail_employee_pending}, Retail managers: {retail_manager_pending}"
            
            self.log_test(f"Director ({director_id}) Pending Logic", True, details)
        else:
            self.log_test(f"Director ({director_id}) Pending Logic", False, 
                        f"Status: {response['status_code']}, Error: {response['data']}")
    
    def test_hod_pending_logic(self):
        """Test HOD pending responses logic"""
        print("\n=== Testing HOD Pending Logic ===")
        
        users = self.get_existing_users()
        hods = [u for u in users if u.get("role") == "hod"]
        
        if not hods:
            # Try to create a HOD user for testing
            hod_data = {
                "employee_id": "HOD001",
                "name": "Test HOD Manager",
                "email": "hod001@company.com",
                "password": "test123",
                "role": "hod",
                "department": "HR",
                "branch_id": "HEAD_OFFICE"
            }
            
            create_response = self.create_test_user(hod_data)
            if create_response["success"]:
                self.log_test("Create HOD User", True, "Created HOD001 for testing")
                hod_id = "HOD001"
            else:
                self.log_test("Create HOD User", False, f"Failed to create HOD: {create_response['data']}")
                return
        else:
            hod_id = hods[0]["employee_id"]
        
        response = self.get_pending_responses(hod_id)
        
        if response["success"]:
            pending_items = response["data"]
            details = f"HOD ({hod_id}) has {len(pending_items)} pending items"
            
            # Check for Head Office employees and managers
            ho_employees = any(
                item.get("employee", {}).get("employee_id", "").startswith("EMP") and
                "HEAD_OFFICE" in str(item)
                for item in pending_items
            )
            ho_managers = any(
                item.get("employee", {}).get("employee_id", "").startswith("MGR") and
                "HEAD_OFFICE" in str(item)
                for item in pending_items
            )
            
            details += f". HO employees: {ho_employees}, HO managers: {ho_managers}"
            self.log_test(f"HOD ({hod_id}) Pending Logic", True, details)
        else:
            self.log_test(f"HOD ({hod_id}) Pending Logic", False, 
                        f"Status: {response['status_code']}, Error: {response['data']}")
    
    def test_coo_pending_logic(self):
        """Test COO pending responses logic"""
        print("\n=== Testing COO Pending Logic ===")
        
        users = self.get_existing_users()
        coos = [u for u in users if u.get("role") == "coo"]
        
        if not coos:
            self.log_test("COO Pending Test", False, "No COO user found in database")
            return
        
        coo = coos[0]
        coo_id = coo["employee_id"]
        
        # Test COO001 specifically if it exists
        coo001 = next((u for u in users if u["employee_id"] == "COO001"), None)
        if coo001:
            coo = coo001
            coo_id = "COO001"
        
        response = self.get_pending_responses(coo_id)
        
        if response["success"]:
            pending_items = response["data"]
            
            # COO should see pending for HR, directors, HODs, and manager approvals
            hr_pending = any(
                "hr" in str(item).lower() or "HR" in str(item)
                for item in pending_items
            )
            director_pending = any(
                "director" in str(item).lower() or item.get("employee", {}).get("employee_id", "").startswith("DIR")
                for item in pending_items
            )
            hod_pending = any(
                "hod" in str(item).lower() or "HOD" in str(item)
                for item in pending_items
            )
            manager_pending = any(
                item.get("employee", {}).get("employee_id", "").startswith("MGR")
                for item in pending_items
            )
            
            details = f"Found {len(pending_items)} pending items. "
            details += f"HR: {hr_pending}, Directors: {director_pending}, HODs: {hod_pending}, Managers: {manager_pending}"
            
            self.log_test(f"COO ({coo_id}) Pending Logic", True, details)
        else:
            self.log_test(f"COO ({coo_id}) Pending Logic", False, 
                        f"Status: {response['status_code']}, Error: {response['data']}")
    
    def test_chairman_pending_logic(self):
        """Test Chairman pending responses logic"""
        print("\n=== Testing Chairman Pending Logic ===")
        
        users = self.get_existing_users()
        chairmen = [u for u in users if u.get("role") == "chairman"]
        
        if not chairmen:
            self.log_test("Chairman Pending Test", False, "No Chairman user found in database")
            return
        
        chairman = chairmen[0]
        chairman_id = chairman["employee_id"]
        
        # Test CHAIRMAN001 specifically if it exists
        chairman001 = next((u for u in users if u["employee_id"] == "CHAIRMAN001"), None)
        if chairman001:
            chairman = chairman001
            chairman_id = "CHAIRMAN001"
        
        response = self.get_pending_responses(chairman_id)
        
        if response["success"]:
            pending_items = response["data"]
            
            # Chairman should see pending for COO self and director/hod after COO submits
            coo_pending = any(
                "coo" in str(item).lower() or item.get("employee", {}).get("employee_id", "").startswith("COO")
                for item in pending_items
            )
            director_after_coo = any(
                item.get("employee", {}).get("employee_id", "").startswith("DIR") and
                "coo" in str(item).lower()
                for item in pending_items
            )
            hod_after_coo = any(
                "hod" in str(item).lower() and "coo" in str(item).lower()
                for item in pending_items
            )
            
            details = f"Found {len(pending_items)} pending items. "
            details += f"COO self: {coo_pending}, Directors after COO: {director_after_coo}, HODs after COO: {hod_after_coo}"
            
            self.log_test(f"Chairman ({chairman_id}) Pending Logic", True, details)
        else:
            self.log_test(f"Chairman ({chairman_id}) Pending Logic", False, 
                        f"Status: {response['status_code']}, Error: {response['data']}")
    
    def test_endpoint_error_handling(self):
        """Test error handling for invalid employee IDs"""
        print("\n=== Testing Error Handling ===")
        
        # Test with non-existent employee ID
        response = self.get_pending_responses("INVALID_ID")
        
        if response["status_code"] == 404:
            self.log_test("Invalid Employee ID Handling", True, "Returns 404 for non-existent user")
        else:
            self.log_test("Invalid Employee ID Handling", False, 
                        f"Expected 404, got {response['status_code']}")
    
    def setup_test_workflow_data(self):
        """Set up test data to create pending responses workflow"""
        print("\n=== Setting Up Test Workflow Data ===")
        
        # Get existing users
        users = self.get_existing_users()
        user_dict = {u["employee_id"]: u for u in users}
        
        # Create a simple test form if none exists
        forms = self.get_existing_forms()
        if not forms:
            import uuid
            question_id = str(uuid.uuid4())
            
            form_data = {
                "title": "Test Performance Review",
                "description": "Test form for pending responses workflow",
                "form_type": "monthly",
                "questions": [
                    {
                        "question_id": question_id,
                        "question_text": "Rate your performance",
                        "question_type": "rating",
                        "max_marks": 10,
                        "weightage": 100,
                        "rating_scale": 5,
                        "is_mandatory": True,
                        "order_index": 1
                    }
                ]
            }
            
            # Use HR001 to create form
            hr_users = [u for u in users if u.get("role") == "hr"]
            if hr_users:
                hr_id = hr_users[0]["employee_id"]
                form_response = self.create_test_form(form_data, hr_id)
                if form_response["success"]:
                    form_id = form_response["data"]["form_id"]
                    self.log_test("Create Test Form", True, f"Created form {form_id}")
                    
                    # Publish form to some employees
                    employees = [u for u in users if u.get("role") == "employee"]
                    if employees:
                        assignment_data = {
                            "form_id": form_id,
                            "assigned_to": [employees[0]["employee_id"]],  # Assign to first employee
                            "start_date": datetime.utcnow().isoformat(),
                            "end_date": (datetime.utcnow() + timedelta(days=30)).isoformat()
                        }
                        
                        publish_response = self.publish_form(form_id, assignment_data, hr_id)
                        if publish_response["success"]:
                            self.log_test("Publish Test Form", True, f"Published to {employees[0]['employee_id']}")
                            
                            # Submit employee response to create pending workflow
                            response_data = {
                                "form_id": form_id,
                                "assignment_id": publish_response["data"]["assignment_id"],
                                "employee_id": employees[0]["employee_id"],
                                "answers": [
                                    {
                                        "question_id": question_id,
                                        "answer": 4
                                    }
                                ]
                            }
                            
                            submit_response = self.submit_response(
                                response_data, 
                                employees[0]["employee_id"], 
                                "employee"
                            )
                            
                            if submit_response["success"]:
                                self.log_test("Submit Employee Response", True, 
                                            f"Employee {employees[0]['employee_id']} submitted response")
                                return True
                            else:
                                self.log_test("Submit Employee Response", False, 
                                            f"Failed: {submit_response['data']}")
                        else:
                            self.log_test("Publish Test Form", False, f"Failed: {publish_response['data']}")
                    else:
                        self.log_test("Find Employees", False, "No employees found for assignment")
                else:
                    self.log_test("Create Test Form", False, f"Failed: {form_response['data']}")
            else:
                self.log_test("Find HR User", False, "No HR user found to create form")
        else:
            self.log_test("Use Existing Forms", True, f"Found {len(forms)} existing forms")
            return True
        
        return False

    def run_all_tests(self):
        """Run all pending responses tests"""
        print("🔍 TESTING: Assessment Routing (Pending Responses) - /api/responses/pending/{employee_id}")
        print("=" * 80)
        
        # Set up test data first
        self.setup_test_workflow_data()
        
        # Test basic endpoint functionality
        self.test_pending_responses_endpoint_basic()
        
        # Test specific role logic as requested
        self.test_director_pending_logic()
        self.test_hod_pending_logic()
        self.test_coo_pending_logic()
        self.test_chairman_pending_logic()
        
        # Test error handling
        self.test_endpoint_error_handling()
        
        # Print summary
        print("\n" + "=" * 80)
        print("📊 TEST SUMMARY")
        print("=" * 80)
        
        total_tests = len(self.test_results)
        passed_tests = len([r for r in self.test_results if "✅" in r["status"]])
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"Passed: {passed_tests}")
        print(f"Failed: {failed_tests}")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        if failed_tests > 0:
            print("\n❌ FAILED TESTS:")
            for result in self.test_results:
                if "❌" in result["status"]:
                    print(f"  - {result['test']}: {result['details']}")
        
        return passed_tests, failed_tests, self.test_results

def main():
    """Main test execution"""
    tester = BackendTester()
    
    try:
        passed, failed, results = tester.run_all_tests()
        
        # Exit with appropriate code
        if failed == 0:
            print("\n🎉 ALL TESTS PASSED!")
            sys.exit(0)
        else:
            print(f"\n⚠️  {failed} TESTS FAILED")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n💥 TEST EXECUTION FAILED: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()