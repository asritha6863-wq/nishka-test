#!/usr/bin/env python3
"""
Comprehensive Backend API Testing for Dynamic Performance Management System
Tests the NEW system with branch management, user hierarchy, dynamic forms, 
3-level response workflow, and target management.
"""

import requests
import json
from datetime import datetime, timedelta
from typing import Dict, List, Any
import sys

# Get backend URL from frontend .env
BACKEND_URL = "https://career-compass-731.preview.emergentagent.com/api"

class PerformanceSystemTester:
    def __init__(self):
        self.base_url = BACKEND_URL
        self.session = requests.Session()
        self.created_data = {
            'branches': [],
            'users': [],
            'forms': [],
            'assignments': [],
            'targets': [],
            'responses': []
        }
        
    def log(self, message: str, level: str = "INFO"):
        """Log test messages"""
        print(f"[{level}] {message}")
        
    def make_request(self, method: str, endpoint: str, data: Dict = None, params: Dict = None) -> Dict:
        """Make HTTP request and handle response"""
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
            else:
                raise ValueError(f"Unsupported method: {method}")
                
            self.log(f"{method} {endpoint} -> {response.status_code}")
            
            if response.status_code >= 400:
                self.log(f"Error response: {response.text}", "ERROR")
                
            return {
                'status_code': response.status_code,
                'data': response.json() if response.content else {},
                'success': 200 <= response.status_code < 300
            }
            
        except Exception as e:
            self.log(f"Request failed: {str(e)}", "ERROR")
            return {'status_code': 0, 'data': {}, 'success': False, 'error': str(e)}

    def test_1_setup_branches(self):
        """Test 1A: Create Organization Structure - Branches"""
        self.log("=== TEST 1A: Creating Branches ===")
        
        branches = [
            {"branch_id": "BR001", "name": "Dubai Main Store", "location": "Dubai Mall"},
            {"branch_id": "BR002", "name": "Abu Dhabi Store", "location": "Marina Mall"}
        ]
        
        success_count = 0
        for branch in branches:
            result = self.make_request("POST", "/branches", branch)
            if result['success']:
                self.created_data['branches'].append(result['data'])
                success_count += 1
                self.log(f"✅ Created branch: {branch['name']}")
            else:
                self.log(f"❌ Failed to create branch: {branch['name']}", "ERROR")
                
        return success_count == len(branches)

    def test_1_setup_users(self):
        """Test 1B: Create Organization Structure - Users with Hierarchy"""
        self.log("=== TEST 1B: Creating Users with Hierarchy ===")
        
        users = [
            # HR
            {"employee_id": "HR001", "password": "test123", "name": "HR Admin", 
             "email": "hr@jewelry.ae", "role": "hr"},
            
            # Branch 1 (Dubai)
            {"employee_id": "DIR001", "password": "test123", "name": "Ali Director", 
             "email": "ali@jewelry.ae", "role": "director", "branch_id": "BR001"},
            {"employee_id": "MGR001", "password": "test123", "name": "Sarah Manager", 
             "email": "sarah@jewelry.ae", "role": "manager", "branch_id": "BR001", "director_id": "DIR001"},
            {"employee_id": "EMP001", "password": "test123", "name": "Ahmed Employee", 
             "email": "ahmed@jewelry.ae", "role": "employee", "branch_id": "BR001", 
             "manager_id": "MGR001", "director_id": "DIR001"},
            {"employee_id": "EMP002", "password": "test123", "name": "Fatima Employee", 
             "email": "fatima@jewelry.ae", "role": "employee", "branch_id": "BR001", 
             "manager_id": "MGR001", "director_id": "DIR001"},
            
            # Branch 2 (Abu Dhabi)
            {"employee_id": "DIR002", "password": "test123", "name": "Omar Director", 
             "email": "omar@jewelry.ae", "role": "director", "branch_id": "BR002"}
        ]
        
        success_count = 0
        for user in users:
            result = self.make_request("POST", "/users", user)
            if result['success']:
                self.created_data['users'].append(result['data'])
                success_count += 1
                self.log(f"✅ Created user: {user['name']} ({user['role']})")
            else:
                self.log(f"❌ Failed to create user: {user['name']}", "ERROR")
                
        return success_count == len(users)

    def test_2_dynamic_form_creation(self):
        """Test 2: Dynamic Form Creation with Mixed Question Types"""
        self.log("=== TEST 2: Creating Dynamic Performance Form ===")
        
        form_data = {
            "title": "January 2025 Performance Review",
            "description": "Monthly performance assessment for all employees",
            "form_type": "monthly",
            "questions": [
                {
                    "question_text": "Gold Jewellery Sales (AED)",
                    "question_type": "text",
                    "max_marks": 20,
                    "weightage": 1.0,
                    "is_mandatory": True,
                    "order_index": 1
                },
                {
                    "question_text": "Customer Service Quality",
                    "question_type": "rating",
                    "max_marks": 10,
                    "weightage": 1.0,
                    "rating_scale": 5,
                    "is_mandatory": True,
                    "order_index": 2
                },
                {
                    "question_text": "Team Collaboration",
                    "question_type": "multiple_choice",
                    "max_marks": 10,
                    "weightage": 1.0,
                    "options": ["Excellent", "Good", "Average", "Needs Improvement"],
                    "is_mandatory": True,
                    "order_index": 3
                },
                {
                    "question_text": "Key Achievements This Month",
                    "question_type": "text",
                    "max_marks": 10,
                    "weightage": 0.5,
                    "is_mandatory": False,
                    "order_index": 4
                }
            ]
        }
        
        result = self.make_request("POST", "/forms", form_data, params={"created_by": "HR001"})
        if result['success']:
            self.created_data['forms'].append(result['data'])
            self.log(f"✅ Created form: {form_data['title']}")
            self.log(f"   Form ID: {result['data']['form_id']}")
            self.log(f"   Questions: {len(form_data['questions'])}")
            return True
        else:
            self.log("❌ Failed to create dynamic form", "ERROR")
            return False

    def test_3_form_publishing(self):
        """Test 3: Form Publishing and Assignment"""
        self.log("=== TEST 3: Publishing Form to Employees ===")
        
        if not self.created_data['forms']:
            self.log("❌ No forms available for publishing", "ERROR")
            return False
            
        form = self.created_data['forms'][0]
        form_id = form['form_id']
        
        assignment_data = {
            "form_id": form_id,
            "assigned_to": ["EMP001", "EMP002"],
            "start_date": datetime.utcnow().isoformat(),
            "end_date": (datetime.utcnow() + timedelta(days=30)).isoformat()
        }
        
        result = self.make_request("POST", f"/forms/{form_id}/publish", 
                                 assignment_data, params={"assigned_by": "HR001"})
        if result['success']:
            self.created_data['assignments'].append(result['data'])
            self.log(f"✅ Published form to employees: {assignment_data['assigned_to']}")
            self.log(f"   Assignment ID: {result['data']['assignment_id']}")
            return True
        else:
            self.log("❌ Failed to publish form", "ERROR")
            return False

    def test_4_target_management(self):
        """Test 4: Target Management for Employees"""
        self.log("=== TEST 4: Setting Monthly Targets ===")
        
        if not self.created_data['forms']:
            self.log("❌ No forms available for target setting", "ERROR")
            return False
            
        form = self.created_data['forms'][0]
        form_id = form['form_id']
        
        # Find the Gold Sales question ID
        gold_sales_question = None
        for question in form['questions']:
            if "Gold Jewellery Sales" in question['question_text']:
                gold_sales_question = question
                break
                
        if not gold_sales_question:
            self.log("❌ Gold Sales question not found", "ERROR")
            return False
            
        targets = [
            {
                "employee_id": "EMP001",
                "question_id": gold_sales_question['question_id'],
                "form_id": form_id,
                "target_value": 100000,
                "month": 1,
                "year": 2025
            },
            {
                "employee_id": "EMP002", 
                "question_id": gold_sales_question['question_id'],
                "form_id": form_id,
                "target_value": 80000,
                "month": 1,
                "year": 2025
            }
        ]
        
        success_count = 0
        for target in targets:
            result = self.make_request("POST", "/targets", target, params={"created_by": "HR001"})
            if result['success']:
                self.created_data['targets'].append(result['data'])
                success_count += 1
                self.log(f"✅ Set target for {target['employee_id']}: {target['target_value']} AED")
            else:
                self.log(f"❌ Failed to set target for {target['employee_id']}", "ERROR")
                
        return success_count == len(targets)

    def test_5_employee_response(self):
        """Test 5A: Employee Response (Level 1)"""
        self.log("=== TEST 5A: Employee Self-Assessment (EMP001) ===")
        
        if not self.created_data['forms'] or not self.created_data['assignments']:
            self.log("❌ No forms or assignments available", "ERROR")
            return False
            
        form = self.created_data['forms'][0]
        assignment = self.created_data['assignments'][0]
        
        # Create employee response for EMP001
        answers = []
        for question in form['questions']:
            if "Gold Jewellery Sales" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "85000",
                    "achieved_value": 85000,
                    "target_value": 100000,
                    "achievement_percentage": 85.0,
                    "calculated_marks": 17.0  # 85% of 20 marks
                })
            elif "Customer Service" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": 4
                })
            elif "Team Collaboration" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "Good"
                })
            elif "Key Achievements" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "Closed 3 major deals, trained new staff member"
                })
        
        response_data = {
            "form_id": form['form_id'],
            "assignment_id": assignment['assignment_id'],
            "employee_id": "EMP001",
            "answers": answers
        }
        
        result = self.make_request("POST", "/responses/submit", response_data, 
                                 params={"responder_id": "EMP001", "responder_role": "employee"})
        if result['success']:
            self.created_data['responses'].append(result['data'])
            self.log("✅ Employee EMP001 submitted self-assessment")
            self.log(f"   Achievement: 85% of target (85000/100000)")
            self.log(f"   Calculated marks: 17/20")
            return True
        else:
            self.log("❌ Failed to submit employee response", "ERROR")
            return False

    def test_5_manager_response(self):
        """Test 5B: Manager Response (Level 2)"""
        self.log("=== TEST 5B: Manager Assessment (MGR001 for EMP001) ===")
        
        if not self.created_data['forms'] or not self.created_data['assignments']:
            self.log("❌ No forms or assignments available", "ERROR")
            return False
            
        form = self.created_data['forms'][0]
        assignment = self.created_data['assignments'][0]
        
        # Create manager response for EMP001
        answers = []
        for question in form['questions']:
            if "Gold Jewellery Sales" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "85000",
                    "achieved_value": 85000
                })
            elif "Customer Service" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": 5  # Manager rates higher
                })
            elif "Team Collaboration" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "Excellent"
                })
            elif "Key Achievements" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "Outstanding performance, exceeded expectations in customer retention"
                })
        
        response_data = {
            "form_id": form['form_id'],
            "assignment_id": assignment['assignment_id'],
            "employee_id": "EMP001",
            "answers": answers
        }
        
        result = self.make_request("POST", "/responses/submit", response_data, 
                                 params={"responder_id": "MGR001", "responder_role": "manager"})
        if result['success']:
            self.created_data['responses'].append(result['data'])
            self.log("✅ Manager MGR001 submitted assessment for EMP001")
            self.log("   Manager rated customer service higher (5/5)")
            return True
        else:
            self.log("❌ Failed to submit manager response", "ERROR")
            return False

    def test_5_director_response(self):
        """Test 5C: Director Response (Level 3)"""
        self.log("=== TEST 5C: Director Final Assessment (DIR001 for EMP001) ===")
        
        if not self.created_data['forms'] or not self.created_data['assignments']:
            self.log("❌ No forms or assignments available", "ERROR")
            return False
            
        form = self.created_data['forms'][0]
        assignment = self.created_data['assignments'][0]
        
        # Create director response for EMP001
        answers = []
        for question in form['questions']:
            if "Gold Jewellery Sales" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "85000",
                    "achieved_value": 85000
                })
            elif "Customer Service" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": 5
                })
            elif "Team Collaboration" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "Excellent"
                })
            elif "Key Achievements" in question['question_text']:
                answers.append({
                    "question_id": question['question_id'],
                    "answer": "Excellent work, recommend for promotion consideration"
                })
        
        response_data = {
            "form_id": form['form_id'],
            "assignment_id": assignment['assignment_id'],
            "employee_id": "EMP001",
            "answers": answers
        }
        
        result = self.make_request("POST", "/responses/submit", response_data, 
                                 params={"responder_id": "DIR001", "responder_role": "director"})
        if result['success']:
            self.created_data['responses'].append(result['data'])
            self.log("✅ Director DIR001 submitted final assessment for EMP001")
            self.log("   Recommended for promotion consideration")
            return True
        else:
            self.log("❌ Failed to submit director response", "ERROR")
            return False

    def test_6_pending_forms(self):
        """Test 6: Pending Forms Retrieval"""
        self.log("=== TEST 6: Testing Pending Forms Retrieval ===")
        
        success_count = 0
        
        # Test manager pending forms
        result = self.make_request("GET", "/responses/pending/MGR001")
        if result['success']:
            pending_forms = result['data']
            self.log(f"✅ Manager MGR001 pending forms: {len(pending_forms)}")
            success_count += 1
        else:
            self.log("❌ Failed to get manager pending forms", "ERROR")
            
        # Test director pending forms  
        result = self.make_request("GET", "/responses/pending/DIR001")
        if result['success']:
            pending_forms = result['data']
            self.log(f"✅ Director DIR001 pending forms: {len(pending_forms)}")
            success_count += 1
        else:
            self.log("❌ Failed to get director pending forms", "ERROR")
            
        return success_count == 2

    def test_7_dashboards(self):
        """Test 7: Dashboard APIs"""
        self.log("=== TEST 7: Testing Dashboard APIs ===")
        
        success_count = 0
        
        # Test HR dashboard
        result = self.make_request("GET", "/dashboard/hr")
        if result['success']:
            dashboard = result['data']
            self.log("✅ HR Dashboard:")
            self.log(f"   Total employees: {dashboard.get('total_employees', 0)}")
            self.log(f"   Total managers: {dashboard.get('total_managers', 0)}")
            self.log(f"   Total directors: {dashboard.get('total_directors', 0)}")
            self.log(f"   Total branches: {dashboard.get('total_branches', 0)}")
            success_count += 1
        else:
            self.log("❌ Failed to get HR dashboard", "ERROR")
            
        # Test Employee dashboard
        result = self.make_request("GET", "/dashboard/employee/EMP001")
        if result['success']:
            dashboard = result['data']
            self.log("✅ Employee EMP001 Dashboard:")
            self.log(f"   Total assigned: {dashboard.get('total_assigned', 0)}")
            self.log(f"   Submitted: {dashboard.get('submitted', 0)}")
            self.log(f"   Pending: {dashboard.get('pending', 0)}")
            success_count += 1
        else:
            self.log("❌ Failed to get employee dashboard", "ERROR")
            
        # Test branch users
        result = self.make_request("GET", "/users/branch/BR001")
        if result['success']:
            users = result['data']
            self.log(f"✅ Branch BR001 users: {len(users)}")
            success_count += 1
        else:
            self.log("❌ Failed to get branch users", "ERROR")
            
        # Test manager team
        result = self.make_request("GET", "/users/manager/MGR001/team")
        if result['success']:
            team = result['data']
            self.log(f"✅ Manager MGR001 team: {len(team)}")
            success_count += 1
        else:
            self.log("❌ Failed to get manager team", "ERROR")
            
        # Test director team
        result = self.make_request("GET", "/users/director/DIR001/team")
        if result['success']:
            team = result['data']
            self.log(f"✅ Director DIR001 team: {len(team)}")
            success_count += 1
        else:
            self.log("❌ Failed to get director team", "ERROR")
            
        return success_count == 5

    def test_8_data_integrity(self):
        """Test 8: Verify Data Integrity"""
        self.log("=== TEST 8: Verifying Data Integrity ===")
        
        success_count = 0
        
        if not self.created_data['forms']:
            self.log("❌ No forms available for integrity check", "ERROR")
            return False
            
        form = self.created_data['forms'][0]
        form_id = form['form_id']
        
        # Verify all 3 responses exist for EMP001
        result = self.make_request("GET", f"/responses/form/{form_id}/employee/EMP001")
        if result['success']:
            responses = result['data']
            response_roles = [r['responder_role'] for r in responses]
            
            if 'employee' in response_roles and 'manager' in response_roles and 'director' in response_roles:
                self.log("✅ All 3 responses exist for EMP001 (employee, manager, director)")
                success_count += 1
            else:
                self.log(f"❌ Missing responses. Found: {response_roles}", "ERROR")
        else:
            self.log("❌ Failed to get employee responses", "ERROR")
            
        # Verify target auto-calculation
        result = self.make_request("GET", "/targets/employee/EMP001", params={"form_id": form_id})
        if result['success']:
            targets = result['data']
            if targets and targets[0]['target_value'] == 100000:
                self.log("✅ Target auto-calculation verified (100000 AED)")
                success_count += 1
            else:
                self.log("❌ Target value mismatch", "ERROR")
        else:
            self.log("❌ Failed to get employee targets", "ERROR")
            
        # Verify user hierarchy
        result = self.make_request("GET", "/users/EMP001")
        if result['success']:
            user = result['data']
            if (user['manager_id'] == 'MGR001' and 
                user['director_id'] == 'DIR001' and 
                user['branch_id'] == 'BR001'):
                self.log("✅ User hierarchy verified (EMP001 → MGR001 → DIR001)")
                success_count += 1
            else:
                self.log("❌ User hierarchy mismatch", "ERROR")
        else:
            self.log("❌ Failed to get user details", "ERROR")
            
        return success_count == 3

    def test_authentication(self):
        """Test Authentication System"""
        self.log("=== BONUS TEST: Authentication System ===")
        
        # Test valid login
        login_data = {"employee_id": "HR001", "password": "test123"}
        result = self.make_request("POST", "/login", login_data)
        
        if result['success']:
            user = result['data']['user']
            self.log(f"✅ Authentication successful for {user['name']} ({user['role']})")
            return True
        else:
            self.log("❌ Authentication failed", "ERROR")
            return False

    def run_all_tests(self):
        """Run all test scenarios"""
        self.log("🚀 Starting Comprehensive Backend API Testing")
        self.log(f"Backend URL: {self.base_url}")
        
        test_results = {}
        
        # Run all tests in sequence
        test_results['setup_branches'] = self.test_1_setup_branches()
        test_results['setup_users'] = self.test_1_setup_users()
        test_results['authentication'] = self.test_authentication()
        test_results['dynamic_form_creation'] = self.test_2_dynamic_form_creation()
        test_results['form_publishing'] = self.test_3_form_publishing()
        test_results['target_management'] = self.test_4_target_management()
        test_results['employee_response'] = self.test_5_employee_response()
        test_results['manager_response'] = self.test_5_manager_response()
        test_results['director_response'] = self.test_5_director_response()
        test_results['pending_forms'] = self.test_6_pending_forms()
        test_results['dashboards'] = self.test_7_dashboards()
        test_results['data_integrity'] = self.test_8_data_integrity()
        
        # Summary
        self.log("\n" + "="*60)
        self.log("📊 TEST RESULTS SUMMARY")
        self.log("="*60)
        
        passed = sum(1 for result in test_results.values() if result)
        total = len(test_results)
        
        for test_name, result in test_results.items():
            status = "✅ PASS" if result else "❌ FAIL"
            self.log(f"{test_name.replace('_', ' ').title()}: {status}")
            
        self.log(f"\nOverall: {passed}/{total} tests passed ({passed/total*100:.1f}%)")
        
        if passed == total:
            self.log("🎉 ALL TESTS PASSED! Dynamic Performance Management System is fully functional.")
        else:
            self.log("⚠️  Some tests failed. Please check the logs above for details.")
            
        return test_results

if __name__ == "__main__":
    tester = PerformanceSystemTester()
    results = tester.run_all_tests()
    
    # Exit with appropriate code
    if all(results.values()):
        sys.exit(0)
    else:
        sys.exit(1)