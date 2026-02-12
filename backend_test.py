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
BACKEND_URL = "https://hr-portal-49.preview.emergentagent.com/api"

# Test credentials as specified in review request
CREDENTIALS = {
    "HR001": "test123",
    "EMP001": "test123", 
    "MGR001": "test123",
    "DIR001": "test123",
    "COO001": "test123",
    "CHAIRMAN001": "test123"
}

class ObjectIdSerializationTester:
    def __init__(self):
        self.base_url = BACKEND_URL
        self.session = requests.Session()
        self.test_results = []
        self.created_form_id = None
        self.created_assignment_id = None
        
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
    
    def login(self, employee_id: str, password: str) -> Optional[Dict]:
        """Login and return user data"""
        try:
            response = self.session.post(f"{self.base_url}/login", json={
                "employee_id": employee_id,
                "password": password
            })
            
            if response.status_code == 200:
                data = response.json()
                self.log_test(f"Login {employee_id}", True, f"Role: {data['user']['role']}")
                return data["user"]
            else:
                self.log_test(f"Login {employee_id}", False, f"Status: {response.status_code}")
                return None
        except Exception as e:
            self.log_test(f"Login {employee_id}", False, f"Error: {str(e)}")
            return None
    
    def create_assessment_form(self, hr_user: Dict) -> Optional[str]:
        """Create a test form for assessment workflow"""
        try:
            form_data = {
                "title": "ObjectId Serialization Test Form",
                "description": "Testing ObjectId serialization fix in pending responses",
                "form_type": "monthly",
                "department": None,
                "questions": [
                    {
                        "question_text": "Rate your overall performance this month",
                        "question_type": "rating",
                        "max_marks": 10.0,
                        "weightage": 60.0,
                        "rating_scale": 5,
                        "is_mandatory": True,
                        "order_index": 1
                    },
                    {
                        "question_text": "Describe your key achievements",
                        "question_type": "text", 
                        "max_marks": 10.0,
                        "weightage": 40.0,
                        "is_mandatory": True,
                        "order_index": 2
                    }
                ]
            }
            
            response = self.session.post(
                f"{self.base_url}/forms?created_by={hr_user['employee_id']}", 
                json=form_data
            )
            
            if response.status_code == 200:
                form = response.json()
                form_id = form["form_id"]
                self.created_form_id = form_id
                self.log_test("Create Assessment Form", True, f"Form ID: {form_id}")
                return form_id
            else:
                self.log_test("Create Assessment Form", False, f"Status: {response.status_code}, Response: {response.text}")
                return None
        except Exception as e:
            self.log_test("Create Assessment Form", False, f"Error: {str(e)}")
            return None
    
    def publish_form_to_employee(self, form_id: str, hr_user: Dict, employee_id: str = "EMP001") -> Optional[str]:
        """Publish form and assign to employee"""
        try:
            start_date = datetime.utcnow()
            end_date = start_date + timedelta(days=30)
            
            assignment_data = {
                "form_id": form_id,
                "assigned_to": [employee_id],
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
            
            response = self.session.post(
                f"{self.base_url}/forms/{form_id}/publish?assigned_by={hr_user['employee_id']}", 
                json=assignment_data
            )
            
            if response.status_code == 200:
                assignment = response.json()
                assignment_id = assignment["assignment_id"]
                self.created_assignment_id = assignment_id
                self.log_test("Publish Form", True, f"Assignment ID: {assignment_id}, Assigned to: {employee_id}")
                return assignment_id
            else:
                self.log_test("Publish Form", False, f"Status: {response.status_code}, Response: {response.text}")
                return None
        except Exception as e:
            self.log_test("Publish Form", False, f"Error: {str(e)}")
            return None
    
    def submit_employee_response(self, form_id: str, assignment_id: str, emp_user: Dict) -> bool:
        """Submit employee response to create pending workflow"""
        try:
            # Get form details to get actual question IDs
            form_response = self.session.get(f"{self.base_url}/forms/{form_id}")
            if form_response.status_code != 200:
                self.log_test("Get Form for Response", False, f"Status: {form_response.status_code}")
                return False
            
            form_data = form_response.json()
            questions = form_data.get("questions", [])
            
            if len(questions) < 2:
                self.log_test("Validate Form Questions", False, "Form doesn't have expected questions")
                return False
            
            # Create answers using actual question IDs
            answers = []
            for i, question in enumerate(questions):
                if question["question_type"] == "rating":
                    answers.append({
                        "question_id": question["question_id"],
                        "answer": 4  # Rating 4/5
                    })
                elif question["question_type"] == "text":
                    answers.append({
                        "question_id": question["question_id"],
                        "answer": "Exceeded monthly sales targets by 15% and improved customer satisfaction scores"
                    })
            
            response_data = {
                "form_id": form_id,
                "assignment_id": assignment_id,
                "employee_id": emp_user["employee_id"],
                "answers": answers
            }
            
            response = self.session.post(
                f"{self.base_url}/responses/submit?responder_id={emp_user['employee_id']}&responder_role=employee",
                json=response_data
            )
            
            if response.status_code == 200:
                self.log_test("Submit Employee Response", True, f"Employee {emp_user['employee_id']} submitted response")
                return True
            else:
                self.log_test("Submit Employee Response", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("Submit Employee Response", False, f"Error: {str(e)}")
            return False
    
    def test_pending_endpoint_serialization(self, employee_id: str, role_name: str) -> Dict:
        """Test the pending responses endpoint for ObjectId serialization"""
        try:
            response = self.session.get(f"{self.base_url}/responses/pending/{employee_id}")
            
            result = {
                "employee_id": employee_id,
                "role": role_name,
                "status_code": response.status_code,
                "success": False,
                "has_pending": False,
                "serialization_issues": [],
                "data": None
            }
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    result["data"] = data
                    result["success"] = True
                    result["has_pending"] = len(data) > 0 if isinstance(data, list) else False
                    
                    # Check for ObjectId serialization issues
                    serialization_issues = self._check_objectid_serialization(data)
                    result["serialization_issues"] = serialization_issues
                    
                    if serialization_issues:
                        self.log_test(f"Pending Endpoint {role_name} ({employee_id})", False, 
                                    f"ObjectId serialization issues: {serialization_issues}")
                    else:
                        self.log_test(f"Pending Endpoint {role_name} ({employee_id})", True, 
                                    f"Returns {len(data) if isinstance(data, list) else 0} pending items, all IDs properly serialized")
                    
                except json.JSONDecodeError as e:
                    result["serialization_issues"].append(f"Invalid JSON response: {str(e)}")
                    self.log_test(f"Pending Endpoint {role_name} ({employee_id})", False, 
                                f"Invalid JSON response: {str(e)}")
            
            elif response.status_code == 404:
                self.log_test(f"Pending Endpoint {role_name} ({employee_id})", True, 
                            "Returns 404 for non-existent user (expected)")
                result["success"] = True
            
            elif response.status_code in [500, 520]:
                self.log_test(f"Pending Endpoint {role_name} ({employee_id})", False, 
                            f"HTTP {response.status_code} - ObjectId serialization bug still exists!")
                result["serialization_issues"].append(f"HTTP {response.status_code} error - likely ObjectId serialization issue")
            
            else:
                self.log_test(f"Pending Endpoint {role_name} ({employee_id})", False, 
                            f"Unexpected status code: {response.status_code}")
            
            return result
            
        except Exception as e:
            self.log_test(f"Pending Endpoint {role_name} ({employee_id})", False, f"Error: {str(e)}")
            return {
                "employee_id": employee_id,
                "role": role_name,
                "success": False,
                "error": str(e)
            }
    
    def _check_objectid_serialization(self, data: Any) -> List[str]:
        """Recursively check for ObjectId serialization issues"""
        issues = []
        
        def check_recursive(obj, path=""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    
                    # Check for non-serialized _id fields
                    if key == "_id":
                        issues.append(f"Found non-serialized _id field at {current_path}")
                    
                    # Check for ObjectId string representations
                    if isinstance(value, str) and value.startswith("ObjectId("):
                        issues.append(f"Found ObjectId string representation at {current_path}")
                    
                    # Check for BSON ObjectId objects (would appear as dict with special structure)
                    if isinstance(value, dict) and "$oid" in value:
                        issues.append(f"Found BSON ObjectId at {current_path}")
                    
                    check_recursive(value, current_path)
                    
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    check_recursive(item, f"{path}[{i}]")
        
        check_recursive(data)
        return issues
    
    def verify_response_structure(self, data: List[Dict], role: str) -> bool:
        """Verify the response structure has proper field names and types"""
        try:
            if not data:
                self.log_test(f"Response Structure {role}", True, "Empty response (no pending items)")
                return True
            
            # Check first item structure
            item = data[0]
            
            # Verify required fields exist
            required_fields = ["form", "employee", "assignment"]
            missing_fields = [f for f in required_fields if f not in item]
            
            if missing_fields:
                self.log_test(f"Response Structure {role}", False, f"Missing fields: {missing_fields}")
                return False
            
            # Verify form has proper ID field (should be "id", not "_id")
            form = item.get("form", {})
            if "_id" in form:
                self.log_test(f"Response Structure {role}", False, "Form contains non-serialized _id field")
                return False
            
            if "id" not in form or not isinstance(form["id"], str):
                self.log_test(f"Response Structure {role}", False, "Form missing string id field")
                return False
            
            # Verify employee has proper structure
            employee = item.get("employee", {})
            if isinstance(employee, dict) and "_id" in employee:
                self.log_test(f"Response Structure {role}", False, "Employee contains non-serialized _id field")
                return False
            
            # Verify assignment has proper structure
            assignment = item.get("assignment", {})
            if "_id" in assignment:
                self.log_test(f"Response Structure {role}", False, "Assignment contains non-serialized _id field")
                return False
            
            if "id" not in assignment or not isinstance(assignment["id"], str):
                self.log_test(f"Response Structure {role}", False, "Assignment missing string id field")
                return False
            
            self.log_test(f"Response Structure {role}", True, "All fields properly structured with string IDs")
            return True
            
        except Exception as e:
            self.log_test(f"Response Structure {role}", False, f"Error: {str(e)}")
            return False

    def run_complete_objectid_test(self):
        """Run the complete ObjectId serialization test workflow"""
        print("=" * 80)
        print("🔍 TESTING OBJECTID SERIALIZATION FIX")
        print("Testing /api/responses/pending/{employee_id} endpoint")
        print("=" * 80)
        
        # Step 1: Create complete assessment workflow with actual pending data
        print("\n1️⃣ CREATING ASSESSMENT WORKFLOW WITH ACTUAL PENDING DATA")
        print("-" * 60)
        
        # Login as HR001 to create/publish form
        hr_user = self.login("HR001", CREDENTIALS["HR001"])
        if not hr_user:
            print("❌ Cannot proceed without HR user")
            return False
        
        # Create assessment form
        form_id = self.create_assessment_form(hr_user)
        if not form_id:
            print("❌ Cannot proceed without form")
            return False
        
        # Publish form and assign to EMP001
        assignment_id = self.publish_form_to_employee(form_id, hr_user, "EMP001")
        if not assignment_id:
            print("❌ Cannot proceed without assignment")
            return False
        
        # Login as EMP001 and submit response
        emp_user = self.login("EMP001", CREDENTIALS["EMP001"])
        if not emp_user:
            print("❌ Cannot proceed without employee user")
            return False
        
        # Submit employee response to create pending workflow
        if not self.submit_employee_response(form_id, assignment_id, emp_user):
            print("❌ Cannot proceed without employee response")
            return False
        
        print("✅ Assessment workflow created successfully - MGR001 should now have pending reviews")
        
        # Step 2: Test pending endpoints for each role
        print("\n2️⃣ TESTING PENDING ENDPOINTS FOR OBJECTID SERIALIZATION")
        print("-" * 60)
        
        test_roles = [
            ("MGR001", "Manager"),
            ("DIR001", "Director"), 
            ("COO001", "COO"),
            ("CHAIRMAN001", "Chairman")
        ]
        
        all_results = []
        
        for employee_id, role_name in test_roles:
            result = self.test_pending_endpoint_serialization(employee_id, role_name)
            all_results.append(result)
        
        # Step 3: Test error handling
        print("\n3️⃣ TESTING ERROR HANDLING")
        print("-" * 60)
        
        # Test non-existent user (should return 404, not 500)
        nonexistent_result = self.test_pending_endpoint_serialization("NONEXISTENT", "Non-existent User")
        all_results.append(nonexistent_result)
        
        # Step 4: Verify response structure for successful cases
        print("\n4️⃣ VERIFYING RESPONSE STRUCTURE")
        print("-" * 60)
        
        for result in all_results:
            if result.get("success") and result.get("has_pending") and result.get("data"):
                self.verify_response_structure(result["data"], result["role"])
        
        # Step 5: Summary and analysis
        print("\n5️⃣ OBJECTID SERIALIZATION TEST SUMMARY")
        print("=" * 80)
        
        total_tests = len(self.test_results)
        passed_tests = len([r for r in self.test_results if "✅" in r["status"]])
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"Passed: {passed_tests}")
        print(f"Failed: {failed_tests}")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        # Analyze ObjectId serialization issues
        serialization_issues = []
        http_500_errors = []
        
        for result in all_results:
            if result.get("serialization_issues"):
                serialization_issues.extend(result["serialization_issues"])
            if result.get("status_code") in [500, 520]:
                http_500_errors.append(f"{result['role']} ({result['employee_id']})")
        
        if http_500_errors:
            print(f"\n❌ CRITICAL: HTTP 500/520 ERRORS DETECTED")
            print("The ObjectId serialization fix is NOT working for:")
            for error in http_500_errors:
                print(f"  - {error}")
            print("These endpoints are still returning server errors when pending data exists.")
        
        if serialization_issues:
            print(f"\n⚠️  SERIALIZATION ISSUES DETECTED:")
            for issue in set(serialization_issues):  # Remove duplicates
                print(f"  - {issue}")
        
        if not http_500_errors and not serialization_issues:
            print(f"\n🎉 OBJECTID SERIALIZATION FIX VERIFIED!")
            print("✅ All endpoints return HTTP 200 (not 500/520)")
            print("✅ All ObjectId fields properly converted to string IDs")
            print("✅ No raw BSON ObjectId in JSON responses")
        
        # Show failed tests details
        failed_test_results = [r for r in self.test_results if "❌" in r["status"]]
        if failed_test_results:
            print(f"\n❌ FAILED TESTS DETAILS:")
            for test in failed_test_results:
                print(f"  - {test['test']}: {test['details']}")
        
        return failed_tests == 0 and not http_500_errors

def main():
    """Main test execution"""
    tester = ObjectIdSerializationTester()
    
    try:
        success = tester.run_complete_objectid_test()
        
        if success:
            print("\n🎉 OBJECTID SERIALIZATION FIX VERIFICATION: SUCCESS")
            print("The serialize_doc() helper function is working correctly!")
            sys.exit(0)
        else:
            print("\n⚠️  OBJECTID SERIALIZATION FIX VERIFICATION: FAILED")
            print("The ObjectId serialization issues may still persist.")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n💥 TEST EXECUTION FAILED: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()