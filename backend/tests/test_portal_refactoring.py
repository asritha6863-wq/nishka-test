"""
Test Portal Refactoring - Iteration 96
Tests:
1. JS module files loading via /api/portal-assets/{filename}.js
2. Payroll reminders endpoint structure
3. Portal HTML loads correctly
4. All payroll pages APIs work
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestJSModuleLoading:
    """Test that all 5 JS module files load successfully"""
    
    def test_employees_js_loads(self):
        """Test employees.js module loads"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/employees.js")
        assert response.status_code == 200, f"employees.js failed: {response.status_code}"
        assert "renderUsers" in response.text, "employees.js missing renderUsers function"
        assert response.headers.get('content-type', '').startswith('application/javascript'), "Wrong content type"
        print(f"employees.js: {len(response.text)} bytes loaded")
    
    def test_forms_settings_js_loads(self):
        """Test forms-settings.js module loads"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/forms-settings.js")
        assert response.status_code == 200, f"forms-settings.js failed: {response.status_code}"
        assert "renderForms" in response.text or "renderScores" in response.text, "forms-settings.js missing expected functions"
        print(f"forms-settings.js: {len(response.text)} bytes loaded")
    
    def test_admin_masters_js_loads(self):
        """Test admin-masters.js module loads"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/admin-masters.js")
        assert response.status_code == 200, f"admin-masters.js failed: {response.status_code}"
        assert "renderAdminManagement" in response.text or "renderMasterSettings" in response.text, "admin-masters.js missing expected functions"
        print(f"admin-masters.js: {len(response.text)} bytes loaded")
    
    def test_attendance_settings_js_loads(self):
        """Test attendance-settings.js module loads"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/attendance-settings.js")
        assert response.status_code == 200, f"attendance-settings.js failed: {response.status_code}"
        assert "renderShiftMaster" in response.text or "renderHolidayMaster" in response.text, "attendance-settings.js missing expected functions"
        print(f"attendance-settings.js: {len(response.text)} bytes loaded")
    
    def test_payroll_js_loads(self):
        """Test payroll.js module loads"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/payroll.js")
        assert response.status_code == 200, f"payroll.js failed: {response.status_code}"
        assert "renderPayrollSettings" in response.text or "renderPayrollProcess" in response.text, "payroll.js missing expected functions"
        print(f"payroll.js: {len(response.text)} bytes loaded")
    
    def test_invalid_js_returns_404(self):
        """Test that non-existent JS file returns 404"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/nonexistent.js")
        assert response.status_code == 404, f"Expected 404 for nonexistent file, got {response.status_code}"


class TestPayrollRemindersAPI:
    """Test the new payroll reminders endpoint"""
    
    def test_reminders_endpoint_returns_correct_structure(self):
        """Test GET /api/payroll/reminders returns correct structure"""
        response = requests.get(f"{BASE_URL}/api/payroll/reminders")
        assert response.status_code == 200, f"Reminders endpoint failed: {response.status_code}"
        
        data = response.json()
        # Check required fields
        assert "month" in data, "Missing 'month' field"
        assert "year" in data, "Missing 'year' field"
        assert "month_name" in data, "Missing 'month_name' field"
        assert "reminders" in data, "Missing 'reminders' array"
        assert "reminder_count" in data, "Missing 'reminder_count' field"
        assert "current_payroll" in data, "Missing 'current_payroll' field"
        
        # Validate types
        assert isinstance(data["reminders"], list), "reminders should be a list"
        assert isinstance(data["reminder_count"], int), "reminder_count should be int"
        
        print(f"Reminders: {data['reminder_count']} for {data['month_name']} {data['year']}")
        print(f"Current payroll status: {data['current_payroll']}")
    
    def test_current_payroll_has_correct_fields(self):
        """Test current_payroll object has expected fields when payroll exists"""
        response = requests.get(f"{BASE_URL}/api/payroll/reminders")
        assert response.status_code == 200
        
        data = response.json()
        if data["current_payroll"]:
            cp = data["current_payroll"]
            assert "run_id" in cp, "Missing run_id in current_payroll"
            assert "status" in cp, "Missing status in current_payroll"
            assert "employee_count" in cp, "Missing employee_count in current_payroll"
            assert "total_net" in cp, "Missing total_net in current_payroll"
            assert "currency" in cp, "Missing currency in current_payroll"
            print(f"Current payroll: {cp['status']} - {cp['employee_count']} employees - {cp['currency']} {cp['total_net']}")


class TestPortalHTML:
    """Test portal.html loads and has correct structure"""
    
    def test_portal_html_loads(self):
        """Test portal.html is accessible"""
        response = requests.get(f"{BASE_URL}/api/portal")
        assert response.status_code == 200, f"Portal failed to load: {response.status_code}"
        assert "<!DOCTYPE html>" in response.text, "Not valid HTML"
        assert "NISHKA" in response.text, "Missing NISHKA branding"
    
    def test_portal_has_js_script_tags(self):
        """Test portal.html includes all 5 JS module script tags"""
        response = requests.get(f"{BASE_URL}/api/portal")
        assert response.status_code == 200
        
        html = response.text
        assert '/api/portal-assets/employees.js' in html, "Missing employees.js script tag"
        assert '/api/portal-assets/forms-settings.js' in html, "Missing forms-settings.js script tag"
        assert '/api/portal-assets/admin-masters.js' in html, "Missing admin-masters.js script tag"
        assert '/api/portal-assets/attendance-settings.js' in html, "Missing attendance-settings.js script tag"
        assert '/api/portal-assets/payroll.js' in html, "Missing payroll.js script tag"
        print("All 5 JS module script tags present in portal.html")
    
    def test_portal_html_line_count_reduced(self):
        """Test portal.html is now ~810 lines (reduced from 6692)"""
        response = requests.get(f"{BASE_URL}/api/portal")
        assert response.status_code == 200
        
        line_count = len(response.text.split('\n'))
        # Allow some variance (800-900 lines)
        assert 700 < line_count < 1000, f"Portal HTML has {line_count} lines, expected ~810"
        print(f"Portal HTML: {line_count} lines (reduced from 6692)")


class TestPayrollAPIs:
    """Test payroll-related APIs that are used by the portal pages"""
    
    def test_payroll_settings_api(self):
        """Test GET /api/payroll/settings"""
        response = requests.get(f"{BASE_URL}/api/payroll/settings")
        assert response.status_code == 200
        data = response.json()
        assert "overtime_rate" in data
        assert "currency" in data
        print(f"Payroll settings: {data.get('currency')} currency, {data.get('overtime_rate')}x overtime")
    
    def test_salary_grades_api(self):
        """Test GET /api/payroll/grades"""
        response = requests.get(f"{BASE_URL}/api/payroll/grades")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Salary grades: {len(data)} grades found")
    
    def test_employee_salary_api(self):
        """Test GET /api/payroll/employee-salary"""
        response = requests.get(f"{BASE_URL}/api/payroll/employee-salary")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Employee salaries: {len(data)} employees with salary assigned")
    
    def test_advances_api(self):
        """Test GET /api/payroll/advances"""
        response = requests.get(f"{BASE_URL}/api/payroll/advances")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Advances: {len(data)} advances found")
    
    def test_payroll_runs_api(self):
        """Test GET /api/payroll/runs"""
        response = requests.get(f"{BASE_URL}/api/payroll/runs")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Payroll runs: {len(data)} runs found")
    
    def test_payslips_api(self):
        """Test GET /api/payroll/payslips"""
        response = requests.get(f"{BASE_URL}/api/payroll/payslips")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Payslips: {len(data)} payslips found")


class TestAttendanceSettingsAPIs:
    """Test attendance settings APIs used by attendance-settings.js"""
    
    def test_shifts_api(self):
        """Test GET /api/shifts"""
        response = requests.get(f"{BASE_URL}/api/shifts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Shifts: {len(data)} shifts found")
    
    def test_holidays_api(self):
        """Test GET /api/holidays"""
        response = requests.get(f"{BASE_URL}/api/holidays")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Holidays: {len(data)} holidays found")
    
    def test_leave_accrual_rules_api(self):
        """Test GET /api/leave-accrual-rules"""
        response = requests.get(f"{BASE_URL}/api/leave-accrual-rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Leave accrual rules: {len(data)} rules found")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
