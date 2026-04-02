"""
Test Payroll Analytics API - Iteration 97
Tests the new Payroll Analytics Dashboard API endpoint.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestPayrollAnalyticsAPI:
    """Tests for GET /api/payroll/analytics endpoint"""

    def test_analytics_with_year_2026(self):
        """Test analytics endpoint with year=2026 returns full data structure"""
        response = requests.get(f"{BASE_URL}/api/payroll/analytics?year=2026")
        assert response.status_code == 200
        
        data = response.json()
        
        # Verify top-level structure
        assert "year" in data
        assert data["year"] == 2026
        assert "summary" in data
        assert "monthly_trends" in data
        assert "department_breakdown" in data
        assert "overtime_patterns" in data
        
        # Verify summary structure
        summary = data["summary"]
        assert "total_annual_gross" in summary
        assert "total_annual_net" in summary
        assert "total_annual_deductions" in summary
        assert "months_processed" in summary
        assert "avg_monthly_cost" in summary
        assert "yoy_change_pct" in summary
        assert "prev_year_total" in summary
        
        # Verify summary values for 2026 (6 months processed)
        assert summary["months_processed"] == 6
        assert summary["total_annual_gross"] > 0
        assert summary["total_annual_net"] > 0
        print(f"Summary: Gross={summary['total_annual_gross']}, Net={summary['total_annual_net']}, Months={summary['months_processed']}")

    def test_analytics_monthly_trends_structure(self):
        """Test monthly_trends has 12 items with correct structure"""
        response = requests.get(f"{BASE_URL}/api/payroll/analytics?year=2026")
        assert response.status_code == 200
        
        data = response.json()
        monthly_trends = data["monthly_trends"]
        
        # Must have exactly 12 months
        assert len(monthly_trends) == 12
        
        # Verify each month structure
        for i, month in enumerate(monthly_trends):
            assert month["month"] == i + 1
            assert "month_name" in month
            assert "total_gross" in month
            assert "total_deductions" in month
            assert "total_net" in month
            assert "employee_count" in month
            assert "status" in month
        
        # Verify month names
        expected_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        for i, month in enumerate(monthly_trends):
            assert month["month_name"] == expected_names[i]
        
        # Verify April 2026 has data (COO approved)
        april = monthly_trends[3]
        assert april["month"] == 4
        assert april["status"] == "coo_approved"
        assert april["total_gross"] > 0
        assert april["employee_count"] == 2
        print(f"April 2026: Gross={april['total_gross']}, Net={april['total_net']}, Status={april['status']}")

    def test_analytics_department_breakdown(self):
        """Test department_breakdown has branch data"""
        response = requests.get(f"{BASE_URL}/api/payroll/analytics?year=2026")
        assert response.status_code == 200
        
        data = response.json()
        dept_breakdown = data["department_breakdown"]
        
        # Should have 2 branches: HO and Mussafah
        assert len(dept_breakdown) == 2
        
        branches = {d["branch"]: d for d in dept_breakdown}
        assert "HO" in branches
        assert "Mussafah" in branches
        
        # Verify structure
        for dept in dept_breakdown:
            assert "branch" in dept
            assert "total_gross" in dept
            assert "total_net" in dept
            assert "employee_payslips" in dept
            assert "overtime_cost" in dept
        
        print(f"HO: Gross={branches['HO']['total_gross']}, Payslips={branches['HO']['employee_payslips']}")
        print(f"Mussafah: Gross={branches['Mussafah']['total_gross']}, Payslips={branches['Mussafah']['employee_payslips']}")

    def test_analytics_overtime_patterns(self):
        """Test overtime_patterns has 12 items"""
        response = requests.get(f"{BASE_URL}/api/payroll/analytics?year=2026")
        assert response.status_code == 200
        
        data = response.json()
        overtime = data["overtime_patterns"]
        
        # Must have exactly 12 months
        assert len(overtime) == 12
        
        # Verify structure
        for i, ot in enumerate(overtime):
            assert ot["month"] == i + 1
            assert "month_name" in ot
            assert "total_hours" in ot
            assert "total_cost" in ot
            assert "employees_with_overtime" in ot
        
        print(f"Overtime patterns: {len(overtime)} months")

    def test_analytics_default_year(self):
        """Test analytics without year param defaults to current year (2026)"""
        response = requests.get(f"{BASE_URL}/api/payroll/analytics")
        assert response.status_code == 200
        
        data = response.json()
        # Current year is 2026
        assert data["year"] == 2026
        assert data["summary"]["months_processed"] == 6
        print(f"Default year: {data['year']}")

    def test_analytics_non_existent_year(self):
        """Test analytics for year with no data returns zero values"""
        response = requests.get(f"{BASE_URL}/api/payroll/analytics?year=2025")
        assert response.status_code == 200
        
        data = response.json()
        assert data["year"] == 2025
        
        # Summary should be all zeros
        summary = data["summary"]
        assert summary["total_annual_gross"] == 0
        assert summary["total_annual_net"] == 0
        assert summary["months_processed"] == 0
        assert summary["avg_monthly_cost"] == 0
        
        # Monthly trends should all be not_generated
        for month in data["monthly_trends"]:
            assert month["status"] == "not_generated"
            assert month["total_gross"] == 0
        
        # Department breakdown should be empty
        assert len(data["department_breakdown"]) == 0
        
        print(f"Year 2025: No data, months_processed=0")


class TestExistingPayrollFeatures:
    """Verify existing payroll features still work"""

    def test_payroll_settings(self):
        """Test payroll settings endpoint"""
        response = requests.get(f"{BASE_URL}/api/payroll/settings")
        assert response.status_code == 200
        
        data = response.json()
        assert "overtime_rate" in data
        assert "holiday_pay_rate" in data
        assert "working_days_per_month" in data
        assert "currency" in data
        print(f"Settings: OT Rate={data['overtime_rate']}, Currency={data['currency']}")

    def test_salary_grades(self):
        """Test salary grades endpoint"""
        response = requests.get(f"{BASE_URL}/api/payroll/grades")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        if len(data) > 0:
            grade = data[0]
            assert "grade_id" in grade
            assert "name" in grade
            assert "components" in grade
            print(f"Grades: {len(data)} found, first={grade['name']}")

    def test_employee_salary(self):
        """Test employee salary endpoint"""
        response = requests.get(f"{BASE_URL}/api/payroll/employee-salary")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        if len(data) > 0:
            sal = data[0]
            assert "employee_id" in sal
            assert "components" in sal
            assert "gross_salary" in sal
            print(f"Employee salaries: {len(data)} found")

    def test_payslips(self):
        """Test payslips endpoint"""
        response = requests.get(f"{BASE_URL}/api/payroll/payslips")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        if len(data) > 0:
            ps = data[0]
            assert "payslip_id" in ps
            assert "employee_id" in ps
            assert "net_pay" in ps
            print(f"Payslips: {len(data)} found")

    def test_payroll_runs(self):
        """Test payroll runs endpoint"""
        response = requests.get(f"{BASE_URL}/api/payroll/runs?year=2026")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 6  # 6 months processed
        
        # Verify run structure
        if len(data) > 0:
            run = data[0]
            assert "run_id" in run
            assert "month" in run
            assert "year" in run
            assert "status" in run
            assert "total_net" in run
            print(f"Payroll runs: {len(data)} found for 2026")


class TestChartJSCDN:
    """Test Chart.js CDN loads correctly"""

    def test_chartjs_cdn_in_portal(self):
        """Verify Chart.js CDN script tag is present in portal.html"""
        response = requests.get(f"{BASE_URL}/api/portal")
        assert response.status_code == 200
        
        html = response.text
        assert "chart.js" in html.lower() or "Chart" in html
        assert "cdn.jsdelivr.net/npm/chart.js" in html
        print("Chart.js CDN found in portal.html")

    def test_payroll_js_module_loads(self):
        """Verify payroll.js module loads"""
        response = requests.get(f"{BASE_URL}/api/portal-assets/payroll.js")
        assert response.status_code == 200
        
        js = response.text
        assert "renderPayrollAnalytics" in js
        assert "renderAnalyticsCharts" in js
        assert "_analyticsYear" in js
        print("payroll.js module loads with analytics functions")
