#!/usr/bin/env python3
"""
Backend API Testing for Multi-level Assessment Review Flow
Testing the NEW endpoints as requested in the review.
"""

import requests
import json
import sys
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

# Backend URL from frontend env
BACKEND_URL = "https://retail-analytics-hub-18.preview.emergentagent.com/api"

# Test credentials
CREDENTIALS = {
    "HR001": "test123",
    "EMP001": "test123", 
    "MGR001": "test123",
    "DIR001": "test123"
}

class TestRunner:
    def __init__(self):
        self.session = requests.Session()
        self.test_results = []
        self.auth_tokens = {}
        
    def log_test(self, test_name: str, success: bool, details: str = ""):
        """Log test result"""
        status = "✅ PASS" if success else "❌ FAIL"
        self.test_results.append({
            "test": test_name,
            "status": status,
            "success": success,
            "details": details
        })
        print(f"{status}: {test_name}")
        if details:
            print(f"   Details: {details}")
    
    def login_user(self, employee_id: str) -> Dict[str, Any]:
        """Login and return user data"""
        try:
            response = self.session.post(f"{BACKEND_URL}/login", json={
                "employee_id": employee_id,
                "password": CREDENTIALS[employee_id]
            })
            
            if response.status_code == 200:
                user_data = response.json()["user"]
                self.auth_tokens[employee_id] = user_data
                self.log_test(f"Login {employee_id}", True, f"Role: {user_data.get('role')}")
                return user_data
            else:
                self.log_test(f"Login {employee_id}", False, f"Status: {response.status_code}")
                return {}
        except Exception as e:
            self.log_test(f"Login {employee_id}", False, f"Error: {str(e)}")
            return {}
    
    def test_step_1_setup_publish_form(self) -> Optional[str]:
        """Step 1: Login as HR and publish a form to employees"""
        print("\n=== STEP 1: SETUP - PUBLISH FORM ===")
        
        # Login as HR
        hr_user = self.login_user("HR001")
        if not hr_user:
            return None
        
        # Check if forms exist
        try:
            response = self.session.get(f"{BACKEND_URL}/forms")
            if response.status_code == 200:
                forms = response.json()
                self.log_test("Get existing forms", True, f"Found {len(forms)} forms")
                
                # Use existing form or create new one
                if forms:
                    form_id = forms[0]["form_id"]
                    self.log_test("Use existing form", True, f"Form ID: {form_id}")
                else:
                    # Create new form
                    form_data = {
                        "title": "January 2025 Performance Review - Multi-level Test",
                        "description": "Testing multi-level assessment review workflow",
                        "form_type": "monthly",
                        "department": None,
                        "questions": [
                            {
                                "question_text": "Rate your overall performance this month",
                                "question_type": "rating",
                                "max_marks": 10.0,
                                "weightage": 100.0,
                                "rating_scale": 10,
                                "is_mandatory": True,
                                "order_index": 1
                            }
                        ]
                    }
                    
                    response = self.session.post(f"{BACKEND_URL}/forms", 
                                               json=form_data,
                                               params={"created_by": "HR001"})
                    
                    if response.status_code == 200:
                        form_id = response.json()["form_id"]
                        self.log_test("Create new form", True, f"Form ID: {form_id}")
                    else:
                        self.log_test("Create new form", False, f"Status: {response.status_code}")
                        return None
                
                # Publish form to EMP001
                publish_data = {
                    "form_id": form_id,
                    "assigned_to": ["EMP001"],
                    "start_date": datetime.utcnow().isoformat(),
                    "end_date": (datetime.utcnow() + timedelta(days=30)).isoformat()
                }
                
                response = self.session.post(f"{BACKEND_URL}/forms/{form_id}/publish",
                                           json=publish_data,
                                           params={"assigned_by": "HR001"})
                
                if response.status_code == 200:
                    assignment = response.json()
                    self.log_test("Publish form to EMP001", True, f"Assignment ID: {assignment['assignment_id']}")
                    return form_id
                else:
                    self.log_test("Publish form to EMP001", False, f"Status: {response.status_code}, Response: {response.text}")
                    return None
            else:
                self.log_test("Get existing forms", False, f"Status: {response.status_code}")
                return None
                
        except Exception as e:
            self.log_test("Setup publish form", False, f"Error: {str(e)}")
            return None
    
    def test_step_2_assigned_forms(self, form_id: str) -> bool:
        """Step 2: Test GET /api/forms/assigned/{employee_id}"""
        print("\n=== STEP 2: TEST ASSIGNED FORMS ENDPOINT ===")
        
        try:
            response = self.session.get(f"{BACKEND_URL}/forms/assigned/EMP001")
            
            if response.status_code == 200:
                assigned_forms = response.json()
                self.log_test("GET /api/forms/assigned/EMP001", True, f"Found {len(assigned_forms)} assigned forms")
                
                # Check if our published form is in the list
                found_form = False
                for form in assigned_forms:
                    if form.get("form_id") == form_id:
                        found_form = True
                        self.log_test("Published form in assigned list", True, f"Status: {form.get('status')}")
                        break
                
                if not found_form:
                    self.log_test("Published form in assigned list", False, "Form not found in assigned list")
                
                return True
            else:
                self.log_test("GET /api/forms/assigned/EMP001", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Test assigned forms endpoint", False, f"Error: {str(e)}")
            return False
    
    def test_step_3_submit_employee_response(self, form_id: str) -> Optional[str]:
        """Step 3: Test POST /api/responses - Submit employee response"""
        print("\n=== STEP 3: SUBMIT EMPLOYEE RESPONSE ===")
        
        # Login as EMP001
        emp_user = self.login_user("EMP001")
        if not emp_user:
            return None
        
        try:
            # Get assignment ID first
            response = self.session.get(f"{BACKEND_URL}/forms/assigned/EMP001")
            if response.status_code != 200:
                self.log_test("Get assignment for response", False, f"Status: {response.status_code}")
                return None
            
            assigned_forms = response.json()
            assignment_id = None
            for form in assigned_forms:
                if form.get("form_id") == form_id:
                    assignment_id = form.get("assignment_id")
                    break
            
            if not assignment_id:
                self.log_test("Find assignment ID", False, "Assignment ID not found")
                return None
            
            self.log_test("Find assignment ID", True, f"Assignment ID: {assignment_id}")
            
            # Submit employee response
            response_data = {
                "form_id": form_id,
                "assignment_id": assignment_id,
                "employee_id": "EMP001",
                "answers": [{"question_id": "q1", "value": 8}],
                "comments": "Good performance this month, achieved most targets",
                "total_score": 8,
                "status": "pending_manager_review"
            }
            
            response = self.session.post(f"{BACKEND_URL}/responses", json=response_data)
            
            if response.status_code == 200:
                response_result = response.json()
                response_id = response_result.get("response_id") or response_result.get("id")
                self.log_test("POST /api/responses", True, f"Response ID: {response_id}")
                return response_id
            else:
                self.log_test("POST /api/responses", False, f"Status: {response.status_code}, Response: {response.text}")
                return None
                
        except Exception as e:
            self.log_test("Submit employee response", False, f"Error: {str(e)}")
            return None
    
    def test_step_4_pending_reviews(self) -> bool:
        """Step 4: Test GET /api/responses/pending/MGR001"""
        print("\n=== STEP 4: VERIFY PENDING REVIEWS FOR MANAGER ===")
        
        try:
            response = self.session.get(f"{BACKEND_URL}/responses/pending/MGR001")
            
            if response.status_code == 200:
                pending_reviews = response.json()
                self.log_test("GET /api/responses/pending/MGR001", True, f"Found {len(pending_reviews)} pending reviews")
                
                # Check if EMP001's response is in pending list
                found_pending = False
                for pending in pending_reviews:
                    employee = pending.get("employee", {})
                    if employee.get("employee_id") == "EMP001":
                        found_pending = True
                        self.log_test("EMP001 response in pending list", True, "Manager can see pending review")
                        break
                
                if not found_pending and len(pending_reviews) == 0:
                    self.log_test("EMP001 response in pending list", False, "No pending reviews found for manager")
                
                return True
            else:
                self.log_test("GET /api/responses/pending/MGR001", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Test pending reviews", False, f"Error: {str(e)}")
            return False
    
    def test_step_5_submit_manager_review(self, response_id: str) -> bool:
        """Step 5: Test POST /api/responses/{response_id}/review"""
        print("\n=== STEP 5: SUBMIT MANAGER REVIEW ===")
        
        # Login as MGR001
        mgr_user = self.login_user("MGR001")
        if not mgr_user:
            return False
        
        try:
            review_data = {
                "reviewer_id": "MGR001",
                "reviewer_role": "manager",
                "reviewer_answers": [{"question_id": "q1", "value": 7}],
                "reviewer_comments": "Good work, but there's room for improvement in customer service",
                "reviewer_total_score": 7,
                "next_status": "pending_director_review"
            }
            
            response = self.session.post(f"{BACKEND_URL}/responses/{response_id}/review", json=review_data)
            
            if response.status_code == 200:
                review_result = response.json()
                next_status = review_result.get("next_status")
                self.log_test("POST /api/responses/{response_id}/review", True, f"Next status: {next_status}")
                return True
            else:
                self.log_test("POST /api/responses/{response_id}/review", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Submit manager review", False, f"Error: {str(e)}")
            return False
    
    def test_step_6_verify_status_change(self, response_id: str) -> bool:
        """Step 6: Test GET /api/responses/{response_id} - Verify status changed"""
        print("\n=== STEP 6: VERIFY STATUS CHANGED ===")
        
        try:
            response = self.session.get(f"{BACKEND_URL}/responses/{response_id}")
            
            if response.status_code == 200:
                response_data = response.json()
                status = response_data.get("status")
                self.log_test("GET /api/responses/{response_id}", True, f"Current status: {status}")
                
                if status == "pending_director_review":
                    self.log_test("Status changed to pending_director_review", True, "Workflow progression working correctly")
                    return True
                else:
                    self.log_test("Status changed to pending_director_review", False, f"Expected 'pending_director_review', got '{status}'")
                    return False
            else:
                self.log_test("GET /api/responses/{response_id}", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Verify status change", False, f"Error: {str(e)}")
            return False
    
    def run_complete_workflow_test(self):
        """Run the complete multi-level assessment review workflow test"""
        print("🚀 STARTING MULTI-LEVEL ASSESSMENT REVIEW FLOW TESTING")
        print(f"Backend URL: {BACKEND_URL}")
        print("=" * 60)
        
        # Step 1: Setup - Publish form
        form_id = self.test_step_1_setup_publish_form()
        if not form_id:
            print("\n❌ CRITICAL: Cannot proceed without published form")
            return False
        
        # Step 2: Test assigned forms endpoint
        if not self.test_step_2_assigned_forms(form_id):
            print("\n❌ CRITICAL: Assigned forms endpoint failed")
            return False
        
        # Step 3: Submit employee response
        response_id = self.test_step_3_submit_employee_response(form_id)
        if not response_id:
            print("\n❌ CRITICAL: Cannot proceed without employee response")
            return False
        
        # Step 4: Verify pending reviews for manager
        self.test_step_4_pending_reviews()
        
        # Step 5: Submit manager review
        if not self.test_step_5_submit_manager_review(response_id):
            print("\n❌ CRITICAL: Manager review submission failed")
            return False
        
        # Step 6: Verify status changed
        if not self.test_step_6_verify_status_change(response_id):
            print("\n❌ CRITICAL: Status change verification failed")
            return False
        
        return True
    
    def print_summary(self):
        """Print test summary"""
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for result in self.test_results if result["success"])
        total = len(self.test_results)
        
        print(f"Total Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {total - passed}")
        print(f"Success Rate: {(passed/total*100):.1f}%" if total > 0 else "0%")
        
        print("\nDetailed Results:")
        for result in self.test_results:
            print(f"{result['status']}: {result['test']}")
            if result['details']:
                print(f"   {result['details']}")
        
        return passed == total

def main():
    """Main test execution"""
    tester = TestRunner()
    
    try:
        success = tester.run_complete_workflow_test()
        tester.print_summary()
        
        if success:
            print("\n🎉 ALL TESTS PASSED - Multi-level assessment review flow is working correctly!")
            return 0
        else:
            print("\n💥 SOME TESTS FAILED - Issues found in multi-level assessment review flow")
            return 1
            
    except KeyboardInterrupt:
        print("\n⚠️  Testing interrupted by user")
        return 1
    except Exception as e:
        print(f"\n💥 CRITICAL ERROR: {str(e)}")
        return 1

if __name__ == "__main__":
    sys.exit(main())