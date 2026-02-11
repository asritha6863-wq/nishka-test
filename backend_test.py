#!/usr/bin/env python3
"""
Backend API Test Suite for Jewelry Retail Performance Management System
Tests all backend functionality including authentication, user management, assessments, and dashboards.
"""

import requests
import json
from datetime import datetime
import sys
import os

# Backend URL from environment
BACKEND_URL = "https://career-compass-731.preview.emergentagent.com/api"

class JewelrySystemTester:
    def __init__(self):
        self.base_url = BACKEND_URL
        self.test_users = {}
        self.test_assessments = {}
        self.session = requests.Session()
        self.session.headers.update({'Content-Type': 'application/json'})
        
    def log(self, message, level="INFO"):
        """Log test messages"""
        print(f"[{level}] {message}")
        
    def test_api_connection(self):
        """Test basic API connectivity"""
        try:
            response = self.session.get(f"{self.base_url}/users")
            self.log(f"API Connection Test - Status: {response.status_code}")
            return response.status_code in [200, 404, 422]  # Any of these means API is responding
        except Exception as e:
            self.log(f"API Connection Failed: {str(e)}", "ERROR")
            return False
    
    def create_test_users(self):
        """Create test users for HR, Manager, and Employee"""
        users_to_create = [
            {
                "employee_id": "HR001",
                "password": "test123",
                "name": "HR Admin",
                "email": "hr@jewelry.ae",
                "role": "hr",
                "department": "Human Resources"
            },
            {
                "employee_id": "MGR001", 
                "password": "test123",
                "name": "Sarah Manager",
                "email": "manager@jewelry.ae",
                "role": "manager",
                "department": "Sales"
            },
            {
                "employee_id": "EMP001",
                "password": "test123", 
                "name": "Ahmed Employee",
                "email": "ahmed@jewelry.ae",
                "role": "employee",
                "department": "Sales",
                "manager_id": "MGR001"
            }
        ]
        
        success_count = 0
        for user_data in users_to_create:
            try:
                response = self.session.post(f"{self.base_url}/users", json=user_data)
                if response.status_code == 201 or response.status_code == 200:
                    self.test_users[user_data["employee_id"]] = user_data
                    self.log(f"✅ Created user: {user_data['name']} ({user_data['employee_id']})")
                    success_count += 1
                elif response.status_code == 400 and "already exists" in response.text:
                    self.test_users[user_data["employee_id"]] = user_data
                    self.log(f"ℹ️  User already exists: {user_data['name']} ({user_data['employee_id']})")
                    success_count += 1
                else:
                    self.log(f"❌ Failed to create user {user_data['employee_id']}: {response.status_code} - {response.text}", "ERROR")
            except Exception as e:
                self.log(f"❌ Exception creating user {user_data['employee_id']}: {str(e)}", "ERROR")
        
        return success_count == len(users_to_create)
    
    def test_authentication(self):
        """Test login functionality for all user types"""
        auth_results = {}
        
        for employee_id, user_data in self.test_users.items():
            try:
                login_data = {
                    "employee_id": employee_id,
                    "password": user_data["password"]
                }
                response = self.session.post(f"{self.base_url}/login", json=login_data)
                
                if response.status_code == 200:
                    result = response.json()
                    if "user" in result and result["user"]["employee_id"] == employee_id:
                        auth_results[employee_id] = {"success": True, "user": result["user"]}
                        self.log(f"✅ Login successful for {user_data['name']} ({employee_id})")
                    else:
                        auth_results[employee_id] = {"success": False, "error": "Invalid response format"}
                        self.log(f"❌ Login failed for {employee_id}: Invalid response format", "ERROR")
                else:
                    auth_results[employee_id] = {"success": False, "error": f"Status {response.status_code}"}
                    self.log(f"❌ Login failed for {employee_id}: {response.status_code} - {response.text}", "ERROR")
                    
            except Exception as e:
                auth_results[employee_id] = {"success": False, "error": str(e)}
                self.log(f"❌ Exception during login for {employee_id}: {str(e)}", "ERROR")
        
        # Test invalid credentials
        try:
            invalid_login = {"employee_id": "INVALID", "password": "wrong"}
            response = self.session.post(f"{self.base_url}/login", json=invalid_login)
            if response.status_code == 401:
                self.log("✅ Invalid credentials properly rejected")
                auth_results["invalid_test"] = {"success": True}
            else:
                self.log(f"❌ Invalid credentials not properly rejected: {response.status_code}", "ERROR")
                auth_results["invalid_test"] = {"success": False}
        except Exception as e:
            self.log(f"❌ Exception testing invalid credentials: {str(e)}", "ERROR")
            auth_results["invalid_test"] = {"success": False}
        
        return auth_results
    
    def test_assessment_creation(self):
        """Test assessment creation as employee"""
        try:
            current_date = datetime.now()
            assessment_data = {
                "employee_id": "EMP001",
                "month": current_date.month,
                "year": current_date.year,
                "quantitative": {
                    "gold_jewellery_sales": 12.5,
                    "studded_jewellery_sales": 13.0,
                    "investment_scheme": 11.5,
                    "converting_sales": 14.0,
                    "after_sales_service": 8.5
                },
                "qualitative": {
                    "team_player": 8.5,
                    "behavior": 9.0,
                    "communication": 8.0
                },
                "employee_comments": "Good performance this month with strong sales in studded jewellery."
            }
            
            response = self.session.post(f"{self.base_url}/assessments", json=assessment_data)
            
            if response.status_code in [200, 201]:
                result = response.json()
                expected_total = 59.5 + 25.5  # quantitative + qualitative
                
                if abs(result.get("total_score", 0) - expected_total) < 0.1:
                    self.test_assessments["EMP001"] = result
                    self.log(f"✅ Assessment created successfully. Total score: {result.get('total_score')}")
                    return {"success": True, "assessment": result}
                else:
                    self.log(f"❌ Score calculation incorrect. Expected: {expected_total}, Got: {result.get('total_score')}", "ERROR")
                    return {"success": False, "error": "Score calculation error"}
            elif response.status_code == 400 and "already exists" in response.text:
                self.log("ℹ️  Assessment already exists for this month")
                # Try to get existing assessment
                existing_response = self.session.get(f"{self.base_url}/assessments/employee/EMP001")
                if existing_response.status_code == 200:
                    assessments = existing_response.json()
                    if assessments:
                        self.test_assessments["EMP001"] = assessments[0]
                        return {"success": True, "assessment": assessments[0]}
                return {"success": True, "note": "Assessment already exists"}
            else:
                self.log(f"❌ Assessment creation failed: {response.status_code} - {response.text}", "ERROR")
                return {"success": False, "error": f"Status {response.status_code}"}
                
        except Exception as e:
            self.log(f"❌ Exception during assessment creation: {str(e)}", "ERROR")
            return {"success": False, "error": str(e)}
    
    def test_duplicate_assessment(self):
        """Test that duplicate assessments are properly rejected"""
        try:
            current_date = datetime.now()
            duplicate_data = {
                "employee_id": "EMP001",
                "month": current_date.month,
                "year": current_date.year,
                "quantitative": {
                    "gold_jewellery_sales": 10.0,
                    "studded_jewellery_sales": 10.0,
                    "investment_scheme": 10.0,
                    "converting_sales": 10.0,
                    "after_sales_service": 5.0
                },
                "qualitative": {
                    "team_player": 5.0,
                    "behavior": 5.0,
                    "communication": 5.0
                }
            }
            
            response = self.session.post(f"{self.base_url}/assessments", json=duplicate_data)
            
            if response.status_code == 400 and "already exists" in response.text:
                self.log("✅ Duplicate assessment properly rejected")
                return {"success": True}
            else:
                self.log(f"❌ Duplicate assessment not properly rejected: {response.status_code}", "ERROR")
                return {"success": False, "error": f"Status {response.status_code}"}
                
        except Exception as e:
            self.log(f"❌ Exception testing duplicate assessment: {str(e)}", "ERROR")
            return {"success": False, "error": str(e)}
    
    def test_assessment_submission(self):
        """Test assessment submission and AI insights generation"""
        try:
            if "EMP001" not in self.test_assessments:
                self.log("❌ No assessment found to submit", "ERROR")
                return {"success": False, "error": "No assessment to submit"}
            
            assessment_id = self.test_assessments["EMP001"]["id"]
            response = self.session.post(f"{self.base_url}/assessments/{assessment_id}/submit")
            
            if response.status_code == 200:
                result = response.json()
                if result.get("status") == "submitted" and result.get("ai_insights"):
                    self.log("✅ Assessment submitted successfully with AI insights")
                    self.test_assessments["EMP001"] = result
                    return {"success": True, "assessment": result}
                elif result.get("status") == "submitted":
                    self.log("⚠️  Assessment submitted but no AI insights generated", "WARNING")
                    self.test_assessments["EMP001"] = result
                    return {"success": True, "assessment": result, "warning": "No AI insights"}
                else:
                    self.log(f"❌ Assessment submission failed: Status not updated", "ERROR")
                    return {"success": False, "error": "Status not updated"}
            elif response.status_code == 400 and "already submitted" in response.text:
                self.log("ℹ️  Assessment already submitted")
                return {"success": True, "note": "Already submitted"}
            else:
                self.log(f"❌ Assessment submission failed: {response.status_code} - {response.text}", "ERROR")
                return {"success": False, "error": f"Status {response.status_code}"}
                
        except Exception as e:
            self.log(f"❌ Exception during assessment submission: {str(e)}", "ERROR")
            return {"success": False, "error": str(e)}
    
    def test_manager_review(self):
        """Test manager review functionality"""
        try:
            # First get pending assessments for manager
            response = self.session.get(f"{self.base_url}/assessments/manager/MGR001")
            
            if response.status_code != 200:
                self.log(f"❌ Failed to get manager assessments: {response.status_code}", "ERROR")
                return {"success": False, "error": f"Status {response.status_code}"}
            
            assessments = response.json()
            submitted_assessments = [a for a in assessments if a.get("status") == "submitted"]
            
            if not submitted_assessments:
                self.log("ℹ️  No submitted assessments found for manager review")
                return {"success": True, "note": "No submitted assessments"}
            
            # Review the first submitted assessment
            assessment_id = submitted_assessments[0]["id"]
            review_data = {
                "status": "approved",
                "manager_comments": "Excellent performance this month. Ahmed has shown great improvement in sales and customer service."
            }
            
            review_response = self.session.post(
                f"{self.base_url}/assessments/{assessment_id}/review?reviewer_id=MGR001",
                json=review_data
            )
            
            if review_response.status_code == 200:
                result = review_response.json()
                if result.get("status") == "approved" and result.get("manager_comments"):
                    self.log("✅ Assessment approved by manager successfully")
                    return {"success": True, "assessment": result}
                else:
                    self.log(f"❌ Manager review failed: Status or comments not updated", "ERROR")
                    return {"success": False, "error": "Review not properly saved"}
            else:
                self.log(f"❌ Manager review failed: {review_response.status_code} - {review_response.text}", "ERROR")
                return {"success": False, "error": f"Status {review_response.status_code}"}
                
        except Exception as e:
            self.log(f"❌ Exception during manager review: {str(e)}", "ERROR")
            return {"success": False, "error": str(e)}
    
    def test_dashboards(self):
        """Test all dashboard endpoints"""
        dashboard_results = {}
        
        # Test Employee Dashboard
        try:
            response = self.session.get(f"{self.base_url}/dashboard/employee/EMP001")
            if response.status_code == 200:
                result = response.json()
                required_fields = ["recent_assessments", "year_average", "quantitative_average", "qualitative_average"]
                if all(field in result for field in required_fields):
                    self.log("✅ Employee dashboard working correctly")
                    dashboard_results["employee"] = {"success": True, "data": result}
                else:
                    self.log(f"❌ Employee dashboard missing fields: {result}", "ERROR")
                    dashboard_results["employee"] = {"success": False, "error": "Missing fields"}
            else:
                self.log(f"❌ Employee dashboard failed: {response.status_code}", "ERROR")
                dashboard_results["employee"] = {"success": False, "error": f"Status {response.status_code}"}
        except Exception as e:
            self.log(f"❌ Exception in employee dashboard: {str(e)}", "ERROR")
            dashboard_results["employee"] = {"success": False, "error": str(e)}
        
        # Test Manager Dashboard
        try:
            response = self.session.get(f"{self.base_url}/dashboard/manager/MGR001")
            if response.status_code == 200:
                result = response.json()
                required_fields = ["team_size", "pending_reviews", "total_assessments"]
                if all(field in result for field in required_fields):
                    self.log("✅ Manager dashboard working correctly")
                    dashboard_results["manager"] = {"success": True, "data": result}
                else:
                    self.log(f"❌ Manager dashboard missing fields: {result}", "ERROR")
                    dashboard_results["manager"] = {"success": False, "error": "Missing fields"}
            else:
                self.log(f"❌ Manager dashboard failed: {response.status_code}", "ERROR")
                dashboard_results["manager"] = {"success": False, "error": f"Status {response.status_code}"}
        except Exception as e:
            self.log(f"❌ Exception in manager dashboard: {str(e)}", "ERROR")
            dashboard_results["manager"] = {"success": False, "error": str(e)}
        
        # Test HR Dashboard
        try:
            response = self.session.get(f"{self.base_url}/dashboard/hr")
            if response.status_code == 200:
                result = response.json()
                required_fields = ["total_employees", "total_managers", "total_assessments", "average_performance"]
                if all(field in result for field in required_fields):
                    self.log("✅ HR dashboard working correctly")
                    dashboard_results["hr"] = {"success": True, "data": result}
                else:
                    self.log(f"❌ HR dashboard missing fields: {result}", "ERROR")
                    dashboard_results["hr"] = {"success": False, "error": "Missing fields"}
            else:
                self.log(f"❌ HR dashboard failed: {response.status_code}", "ERROR")
                dashboard_results["hr"] = {"success": False, "error": f"Status {response.status_code}"}
        except Exception as e:
            self.log(f"❌ Exception in HR dashboard: {str(e)}", "ERROR")
            dashboard_results["hr"] = {"success": False, "error": str(e)}
        
        return dashboard_results
    
    def test_annual_report(self):
        """Test annual report generation"""
        try:
            current_year = datetime.now().year
            response = self.session.get(f"{self.base_url}/reports/annual/EMP001?year={current_year}")
            
            if response.status_code == 200:
                result = response.json()
                required_fields = ["employee_id", "year", "assessments"]
                if all(field in result for field in required_fields):
                    if result["assessments"]:
                        if "annual_summary" in result and result["annual_summary"]:
                            summary = result["annual_summary"]
                            if "performance_grade" in summary and "average_score" in summary:
                                self.log(f"✅ Annual report generated successfully. Grade: {summary['performance_grade']}")
                                return {"success": True, "report": result}
                            else:
                                self.log("❌ Annual report missing summary calculations", "ERROR")
                                return {"success": False, "error": "Missing summary calculations"}
                        else:
                            self.log("ℹ️  Annual report generated but no summary (no approved assessments)")
                            return {"success": True, "report": result, "note": "No approved assessments"}
                    else:
                        self.log("ℹ️  Annual report generated but no assessments found")
                        return {"success": True, "report": result, "note": "No assessments"}
                else:
                    self.log(f"❌ Annual report missing required fields: {result}", "ERROR")
                    return {"success": False, "error": "Missing required fields"}
            else:
                self.log(f"❌ Annual report failed: {response.status_code} - {response.text}", "ERROR")
                return {"success": False, "error": f"Status {response.status_code}"}
                
        except Exception as e:
            self.log(f"❌ Exception during annual report: {str(e)}", "ERROR")
            return {"success": False, "error": str(e)}
    
    def run_all_tests(self):
        """Run all backend tests"""
        self.log("=" * 60)
        self.log("STARTING JEWELRY RETAIL PERFORMANCE MANAGEMENT SYSTEM BACKEND TESTS")
        self.log("=" * 60)
        
        results = {}
        
        # Test 1: API Connection
        self.log("\n1. Testing API Connection...")
        results["api_connection"] = self.test_api_connection()
        
        if not results["api_connection"]:
            self.log("❌ API connection failed. Stopping tests.", "ERROR")
            return results
        
        # Test 2: Create Test Users
        self.log("\n2. Creating Test Users...")
        results["user_creation"] = self.create_test_users()
        
        # Test 3: Authentication
        self.log("\n3. Testing Authentication...")
        results["authentication"] = self.test_authentication()
        
        # Test 4: Assessment Creation
        self.log("\n4. Testing Assessment Creation...")
        results["assessment_creation"] = self.test_assessment_creation()
        
        # Test 5: Duplicate Assessment Prevention
        self.log("\n5. Testing Duplicate Assessment Prevention...")
        results["duplicate_prevention"] = self.test_duplicate_assessment()
        
        # Test 6: Assessment Submission
        self.log("\n6. Testing Assessment Submission...")
        results["assessment_submission"] = self.test_assessment_submission()
        
        # Test 7: Manager Review
        self.log("\n7. Testing Manager Review...")
        results["manager_review"] = self.test_manager_review()
        
        # Test 8: Dashboards
        self.log("\n8. Testing Dashboards...")
        results["dashboards"] = self.test_dashboards()
        
        # Test 9: Annual Report
        self.log("\n9. Testing Annual Report...")
        results["annual_report"] = self.test_annual_report()
        
        # Summary
        self.log("\n" + "=" * 60)
        self.log("TEST SUMMARY")
        self.log("=" * 60)
        
        total_tests = 0
        passed_tests = 0
        
        for test_name, result in results.items():
            if isinstance(result, dict):
                if test_name == "dashboards":
                    # Special handling for dashboard results
                    dashboard_passed = sum(1 for r in result.values() if r.get("success", False))
                    dashboard_total = len(result)
                    total_tests += dashboard_total
                    passed_tests += dashboard_passed
                    self.log(f"{test_name}: {dashboard_passed}/{dashboard_total} passed")
                elif test_name == "authentication":
                    # Special handling for auth results
                    auth_passed = sum(1 for r in result.values() if r.get("success", False))
                    auth_total = len(result)
                    total_tests += auth_total
                    passed_tests += auth_passed
                    self.log(f"{test_name}: {auth_passed}/{auth_total} passed")
                else:
                    total_tests += 1
                    if result.get("success", False):
                        passed_tests += 1
                        self.log(f"{test_name}: ✅ PASSED")
                    else:
                        self.log(f"{test_name}: ❌ FAILED - {result.get('error', 'Unknown error')}")
            else:
                total_tests += 1
                if result:
                    passed_tests += 1
                    self.log(f"{test_name}: ✅ PASSED")
                else:
                    self.log(f"{test_name}: ❌ FAILED")
        
        self.log(f"\nOVERALL RESULT: {passed_tests}/{total_tests} tests passed")
        
        if passed_tests == total_tests:
            self.log("🎉 ALL TESTS PASSED! Backend is working correctly.")
        else:
            self.log(f"⚠️  {total_tests - passed_tests} tests failed. Please check the errors above.")
        
        return results

def main():
    """Main test execution"""
    tester = JewelrySystemTester()
    results = tester.run_all_tests()
    
    # Return appropriate exit code
    failed_tests = []
    for test_name, result in results.items():
        if isinstance(result, dict):
            if test_name == "dashboards":
                for dashboard_name, dashboard_result in result.items():
                    if not dashboard_result.get("success", False):
                        failed_tests.append(f"{test_name}.{dashboard_name}")
            elif test_name == "authentication":
                for auth_name, auth_result in result.items():
                    if not auth_result.get("success", False):
                        failed_tests.append(f"{test_name}.{auth_name}")
            else:
                if not result.get("success", False):
                    failed_tests.append(test_name)
        else:
            if not result:
                failed_tests.append(test_name)
    
    if failed_tests:
        print(f"\n❌ FAILED TESTS: {', '.join(failed_tests)}")
        sys.exit(1)
    else:
        print(f"\n✅ ALL TESTS PASSED")
        sys.exit(0)

if __name__ == "__main__":
    main()