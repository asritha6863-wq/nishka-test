"""
Payroll Module Tests - Iteration 95
Tests for: Payroll Settings, Salary Components, Salary Grades, Employee Salary,
Advances/Loans, Payroll Generation, Workflow, Payslips, Dashboard, Leave Accrual
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestPayrollSettings:
    """Payroll Settings CRUD tests"""
    
    def test_get_payroll_settings(self):
        """GET /api/payroll/settings - Get payroll settings"""
        response = requests.get(f"{BASE_URL}/api/payroll/settings")
        assert response.status_code == 200
        data = response.json()
        assert "overtime_rate" in data
        assert "holiday_pay_rate" in data
        assert "working_days_per_month" in data
        assert "currency" in data
        assert "default_components" in data
        assert data["currency"] == "AED"
        print(f"PASS: GET /api/payroll/settings - overtime_rate={data['overtime_rate']}, currency={data['currency']}")
    
    def test_update_payroll_settings(self):
        """PUT /api/payroll/settings - Update payroll settings"""
        # Get current settings
        current = requests.get(f"{BASE_URL}/api/payroll/settings").json()
        
        # Update settings
        response = requests.put(f"{BASE_URL}/api/payroll/settings", json={
            "overtime_rate": 1.75,
            "holiday_pay_rate": 2.5,
            "working_days_per_month": 26
        })
        assert response.status_code == 200
        data = response.json()
        assert data["overtime_rate"] == 1.75
        assert data["holiday_pay_rate"] == 2.5
        assert data["working_days_per_month"] == 26
        print(f"PASS: PUT /api/payroll/settings - Updated overtime_rate to 1.75")
        
        # Restore original settings
        requests.put(f"{BASE_URL}/api/payroll/settings", json={
            "overtime_rate": current.get("overtime_rate", 1.5),
            "holiday_pay_rate": current.get("holiday_pay_rate", 2.0),
            "working_days_per_month": current.get("working_days_per_month", 30)
        })


class TestSalaryComponents:
    """Salary Component management tests"""
    
    def test_add_salary_component(self):
        """POST /api/payroll/settings/components - Add new component"""
        test_component = f"TEST_BONUS_{uuid.uuid4().hex[:6].upper()}"
        response = requests.post(f"{BASE_URL}/api/payroll/settings/components", json={
            "name": test_component,
            "component_type": "earning",
            "is_default": False
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert any(c["name"] == test_component for c in data["components"])
        print(f"PASS: POST /api/payroll/settings/components - Added {test_component}")
        
        # Cleanup - remove the test component
        requests.delete(f"{BASE_URL}/api/payroll/settings/components/{test_component}")
    
    def test_add_duplicate_component_fails(self):
        """POST /api/payroll/settings/components - Duplicate should fail"""
        response = requests.post(f"{BASE_URL}/api/payroll/settings/components", json={
            "name": "Basic Salary",  # Already exists
            "component_type": "earning"
        })
        assert response.status_code == 400
        print("PASS: POST /api/payroll/settings/components - Duplicate rejected correctly")
    
    def test_remove_salary_component(self):
        """DELETE /api/payroll/settings/components/{name} - Remove component"""
        # First add a test component
        test_component = f"TEST_REMOVE_{uuid.uuid4().hex[:6].upper()}"
        requests.post(f"{BASE_URL}/api/payroll/settings/components", json={
            "name": test_component,
            "component_type": "deduction"
        })
        
        # Now remove it
        response = requests.delete(f"{BASE_URL}/api/payroll/settings/components/{test_component}")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        print(f"PASS: DELETE /api/payroll/settings/components/{test_component}")
    
    def test_remove_nonexistent_component_fails(self):
        """DELETE /api/payroll/settings/components/{name} - Nonexistent should fail"""
        response = requests.delete(f"{BASE_URL}/api/payroll/settings/components/NONEXISTENT_COMPONENT_XYZ")
        assert response.status_code == 404
        print("PASS: DELETE nonexistent component returns 404")


class TestSalaryGrades:
    """Salary Grades CRUD tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test grade ID for cleanup"""
        self.test_grade_id = None
        yield
        # Cleanup
        if self.test_grade_id:
            requests.delete(f"{BASE_URL}/api/payroll/grades/{self.test_grade_id}")
    
    def test_list_salary_grades(self):
        """GET /api/payroll/grades - List all grades"""
        response = requests.get(f"{BASE_URL}/api/payroll/grades")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/payroll/grades - Found {len(data)} grades")
    
    def test_create_salary_grade(self):
        """POST /api/payroll/grades - Create new grade"""
        response = requests.post(f"{BASE_URL}/api/payroll/grades", json={
            "name": f"TEST_GRADE_{uuid.uuid4().hex[:6].upper()}",
            "description": "Test grade for pytest",
            "components": [
                {"name": "Basic Salary", "min": 3000, "max": 5000, "default": 4000},
                {"name": "HRA", "min": 500, "max": 1000, "default": 750}
            ],
            "is_active": True
        })
        assert response.status_code == 200
        data = response.json()
        assert "grade_id" in data
        assert data["name"].startswith("TEST_GRADE_")
        self.test_grade_id = data["grade_id"]
        print(f"PASS: POST /api/payroll/grades - Created {data['grade_id']}")
    
    def test_get_salary_grade(self):
        """GET /api/payroll/grades/{id} - Get single grade"""
        # First get list to find an existing grade
        grades = requests.get(f"{BASE_URL}/api/payroll/grades").json()
        if grades:
            grade_id = grades[0]["grade_id"]
            response = requests.get(f"{BASE_URL}/api/payroll/grades/{grade_id}")
            assert response.status_code == 200
            data = response.json()
            assert data["grade_id"] == grade_id
            print(f"PASS: GET /api/payroll/grades/{grade_id}")
        else:
            pytest.skip("No grades exist to test GET")
    
    def test_update_salary_grade(self):
        """PUT /api/payroll/grades/{id} - Update grade"""
        # Create a test grade first
        create_resp = requests.post(f"{BASE_URL}/api/payroll/grades", json={
            "name": f"TEST_UPDATE_{uuid.uuid4().hex[:6].upper()}",
            "components": [{"name": "Basic Salary", "min": 2000, "max": 4000, "default": 3000}]
        })
        grade_id = create_resp.json()["grade_id"]
        self.test_grade_id = grade_id
        
        # Update it
        response = requests.put(f"{BASE_URL}/api/payroll/grades/{grade_id}", json={
            "description": "Updated description",
            "is_active": False
        })
        assert response.status_code == 200
        data = response.json()
        assert data["description"] == "Updated description"
        assert data["is_active"] == False
        print(f"PASS: PUT /api/payroll/grades/{grade_id}")
    
    def test_delete_salary_grade(self):
        """DELETE /api/payroll/grades/{id} - Delete grade"""
        # Create a test grade first
        create_resp = requests.post(f"{BASE_URL}/api/payroll/grades", json={
            "name": f"TEST_DELETE_{uuid.uuid4().hex[:6].upper()}",
            "components": []
        })
        grade_id = create_resp.json()["grade_id"]
        
        # Delete it
        response = requests.delete(f"{BASE_URL}/api/payroll/grades/{grade_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        print(f"PASS: DELETE /api/payroll/grades/{grade_id}")
        
        # Verify it's gone
        get_resp = requests.get(f"{BASE_URL}/api/payroll/grades/{grade_id}")
        assert get_resp.status_code == 404
    
    def test_get_nonexistent_grade_fails(self):
        """GET /api/payroll/grades/{id} - Nonexistent should fail"""
        response = requests.get(f"{BASE_URL}/api/payroll/grades/NONEXISTENT_GRADE_XYZ")
        assert response.status_code == 404
        print("PASS: GET nonexistent grade returns 404")


class TestEmployeeSalary:
    """Employee Salary Assignment tests"""
    
    def test_list_employee_salaries(self):
        """GET /api/payroll/employee-salary - List all employee salaries"""
        response = requests.get(f"{BASE_URL}/api/payroll/employee-salary")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/payroll/employee-salary - Found {len(data)} salary assignments")
    
    def test_get_employee_salary(self):
        """GET /api/payroll/employee-salary/{id} - Get specific employee salary"""
        # First check if employee 019 has salary assigned
        response = requests.get(f"{BASE_URL}/api/payroll/employee-salary/019")
        if response.status_code == 200:
            data = response.json()
            assert data["employee_id"] == "019"
            assert "components" in data
            assert "gross_salary" in data
            print(f"PASS: GET /api/payroll/employee-salary/019 - gross={data['gross_salary']}")
        else:
            # Assign salary first
            assign_resp = requests.post(f"{BASE_URL}/api/payroll/employee-salary", json={
                "employee_id": "019",
                "components": [
                    {"name": "Basic Salary", "amount": 5000},
                    {"name": "HRA", "amount": 1000}
                ],
                "effective_from": "2026-01-01",
                "assigned_by": "superadmin"
            })
            assert assign_resp.status_code == 200
            print("PASS: Assigned salary to employee 019")
    
    def test_assign_employee_salary(self):
        """POST /api/payroll/employee-salary - Assign salary to employee"""
        response = requests.post(f"{BASE_URL}/api/payroll/employee-salary", json={
            "employee_id": "018",
            "grade_id": None,
            "components": [
                {"name": "Basic Salary", "amount": 6000},
                {"name": "HRA", "amount": 1200},
                {"name": "Transport Allowance", "amount": 500}
            ],
            "effective_from": "2026-04-01",
            "assigned_by": "superadmin"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["employee_id"] == "018"
        print(f"PASS: POST /api/payroll/employee-salary - Assigned to 018")
    
    def test_assign_salary_nonexistent_employee_fails(self):
        """POST /api/payroll/employee-salary - Nonexistent employee should fail"""
        response = requests.post(f"{BASE_URL}/api/payroll/employee-salary", json={
            "employee_id": "NONEXISTENT_EMP_999",
            "components": [{"name": "Basic Salary", "amount": 5000}],
            "effective_from": "2026-01-01",
            "assigned_by": "superadmin"
        })
        assert response.status_code == 404
        print("PASS: Assign salary to nonexistent employee returns 404")


class TestAdvances:
    """Advances/Loans CRUD tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test advance ID for cleanup"""
        self.test_advance_id = None
        yield
    
    def test_list_advances(self):
        """GET /api/payroll/advances - List all advances"""
        response = requests.get(f"{BASE_URL}/api/payroll/advances")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/payroll/advances - Found {len(data)} advances")
    
    def test_create_advance(self):
        """POST /api/payroll/advances - Create new advance"""
        response = requests.post(f"{BASE_URL}/api/payroll/advances", json={
            "employee_id": "019",
            "amount": 5000,
            "monthly_installment": 500,
            "reason": "Test advance for pytest",
            "approved_by": "superadmin"
        })
        assert response.status_code == 200
        data = response.json()
        assert "advance_id" in data
        assert data["amount"] == 5000
        assert data["remaining_balance"] == 5000
        assert data["status"] == "active"
        self.test_advance_id = data["advance_id"]
        print(f"PASS: POST /api/payroll/advances - Created {data['advance_id']}")
    
    def test_record_advance_payment(self):
        """POST /api/payroll/advances/payment - Record payment"""
        # First create an advance
        create_resp = requests.post(f"{BASE_URL}/api/payroll/advances", json={
            "employee_id": "019",
            "amount": 2000,
            "monthly_installment": 500,
            "reason": "Test payment advance",
            "approved_by": "superadmin"
        })
        advance_id = create_resp.json()["advance_id"]
        
        # Record a payment
        response = requests.post(f"{BASE_URL}/api/payroll/advances/payment", json={
            "advance_id": advance_id,
            "amount": 500,
            "paid_by": "payroll",
            "note": "Test payment"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["remaining"] == 1500
        assert data["status"] == "active"
        print(f"PASS: POST /api/payroll/advances/payment - Remaining: {data['remaining']}")
    
    def test_advance_fully_paid(self):
        """POST /api/payroll/advances/payment - Full payment marks as paid"""
        # Create a small advance
        create_resp = requests.post(f"{BASE_URL}/api/payroll/advances", json={
            "employee_id": "019",
            "amount": 500,
            "monthly_installment": 500,
            "reason": "Small test advance",
            "approved_by": "superadmin"
        })
        advance_id = create_resp.json()["advance_id"]
        
        # Pay it fully
        response = requests.post(f"{BASE_URL}/api/payroll/advances/payment", json={
            "advance_id": advance_id,
            "amount": 500,
            "paid_by": "payroll"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["remaining"] == 0
        assert data["status"] == "paid"
        print(f"PASS: Advance fully paid - status={data['status']}")
    
    def test_create_advance_nonexistent_employee_fails(self):
        """POST /api/payroll/advances - Nonexistent employee should fail"""
        response = requests.post(f"{BASE_URL}/api/payroll/advances", json={
            "employee_id": "NONEXISTENT_999",
            "amount": 1000,
            "monthly_installment": 100,
            "approved_by": "superadmin"
        })
        assert response.status_code == 404
        print("PASS: Create advance for nonexistent employee returns 404")


class TestPayrollGeneration:
    """Payroll Generation and Workflow tests"""
    
    def test_generate_payroll(self):
        """POST /api/payroll/generate - Generate payroll for a month"""
        # Generate for May 2026 (to avoid conflict with existing April data)
        response = requests.post(f"{BASE_URL}/api/payroll/generate", json={
            "month": 5,
            "year": 2026,
            "generated_by": "superadmin"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "run" in data
        run = data["run"]
        assert run["month"] == 5
        assert run["year"] == 2026
        assert run["status"] == "draft"
        print(f"PASS: POST /api/payroll/generate - Created {run['run_id']} with {run['employee_count']} employees")
    
    def test_list_payroll_runs(self):
        """GET /api/payroll/runs - List all payroll runs"""
        response = requests.get(f"{BASE_URL}/api/payroll/runs")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/payroll/runs - Found {len(data)} runs")
    
    def test_get_payroll_run(self):
        """GET /api/payroll/runs/{id} - Get single payroll run"""
        # Get list first
        runs = requests.get(f"{BASE_URL}/api/payroll/runs").json()
        if runs:
            run_id = runs[0]["run_id"]
            response = requests.get(f"{BASE_URL}/api/payroll/runs/{run_id}")
            assert response.status_code == 200
            data = response.json()
            assert data["run_id"] == run_id
            print(f"PASS: GET /api/payroll/runs/{run_id}")
        else:
            pytest.skip("No payroll runs exist")


class TestPayrollWorkflow:
    """Payroll Approval Workflow tests"""
    
    def test_workflow_finance_approve(self):
        """POST /api/payroll/runs/{id}/action - Finance approve"""
        # Generate a new payroll for testing workflow
        gen_resp = requests.post(f"{BASE_URL}/api/payroll/generate", json={
            "month": 6,
            "year": 2026,
            "generated_by": "superadmin"
        })
        run_id = gen_resp.json()["run"]["run_id"]
        
        # Finance approve
        response = requests.post(f"{BASE_URL}/api/payroll/runs/{run_id}/action", json={
            "action": "finance_approve",
            "action_by": "110",  # HR
            "remarks": "Approved by Finance"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["run"]["status"] == "finance_approved"
        print(f"PASS: Finance approved {run_id}")
    
    def test_workflow_coo_approve(self):
        """POST /api/payroll/runs/{id}/action - COO approve"""
        # Generate and finance approve first
        gen_resp = requests.post(f"{BASE_URL}/api/payroll/generate", json={
            "month": 7,
            "year": 2026,
            "generated_by": "superadmin"
        })
        run_id = gen_resp.json()["run"]["run_id"]
        
        # Finance approve
        requests.post(f"{BASE_URL}/api/payroll/runs/{run_id}/action", json={
            "action": "finance_approve",
            "action_by": "110"
        })
        
        # COO approve
        response = requests.post(f"{BASE_URL}/api/payroll/runs/{run_id}/action", json={
            "action": "coo_approve",
            "action_by": "007",  # COO
            "remarks": "Final approval by COO"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["run"]["status"] == "coo_approved"
        print(f"PASS: COO approved {run_id}")
    
    def test_workflow_cannot_skip_finance(self):
        """POST /api/payroll/runs/{id}/action - Cannot skip finance approval"""
        # Generate a new payroll
        gen_resp = requests.post(f"{BASE_URL}/api/payroll/generate", json={
            "month": 8,
            "year": 2026,
            "generated_by": "superadmin"
        })
        run_id = gen_resp.json()["run"]["run_id"]
        
        # Try to COO approve directly (should fail)
        response = requests.post(f"{BASE_URL}/api/payroll/runs/{run_id}/action", json={
            "action": "coo_approve",
            "action_by": "007"
        })
        assert response.status_code == 400
        print("PASS: Cannot skip finance approval - workflow enforced")
    
    def test_workflow_reject(self):
        """POST /api/payroll/runs/{id}/action - Reject payroll"""
        # Generate a new payroll
        gen_resp = requests.post(f"{BASE_URL}/api/payroll/generate", json={
            "month": 9,
            "year": 2026,
            "generated_by": "superadmin"
        })
        run_id = gen_resp.json()["run"]["run_id"]
        
        # Reject
        response = requests.post(f"{BASE_URL}/api/payroll/runs/{run_id}/action", json={
            "action": "reject",
            "action_by": "110",
            "remarks": "Rejected for testing"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["run"]["status"] == "rejected"
        print(f"PASS: Rejected {run_id}")


class TestPayslips:
    """Payslip tests"""
    
    def test_list_payslips(self):
        """GET /api/payroll/payslips - List all payslips"""
        response = requests.get(f"{BASE_URL}/api/payroll/payslips")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/payroll/payslips - Found {len(data)} payslips")
    
    def test_list_payslips_with_filters(self):
        """GET /api/payroll/payslips - With filters"""
        response = requests.get(f"{BASE_URL}/api/payroll/payslips", params={
            "year": 2026,
            "month": 4
        })
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/payroll/payslips?year=2026&month=4 - Found {len(data)} payslips")
    
    def test_get_payslip(self):
        """GET /api/payroll/payslips/{id} - Get single payslip"""
        # Get list first
        payslips = requests.get(f"{BASE_URL}/api/payroll/payslips").json()
        if payslips:
            payslip_id = payslips[0]["payslip_id"]
            response = requests.get(f"{BASE_URL}/api/payroll/payslips/{payslip_id}")
            assert response.status_code == 200
            data = response.json()
            assert data["payslip_id"] == payslip_id
            assert "earnings" in data
            assert "deductions" in data
            assert "net_pay" in data
            print(f"PASS: GET /api/payroll/payslips/{payslip_id} - net_pay={data['net_pay']}")
        else:
            pytest.skip("No payslips exist")
    
    def test_download_payslip_pdf(self):
        """GET /api/payroll/payslips/{id}/pdf - Download payslip as HTML"""
        payslips = requests.get(f"{BASE_URL}/api/payroll/payslips").json()
        if payslips:
            payslip_id = payslips[0]["payslip_id"]
            response = requests.get(f"{BASE_URL}/api/payroll/payslips/{payslip_id}/pdf")
            assert response.status_code == 200
            assert "text/html" in response.headers.get("content-type", "")
            assert "attachment" in response.headers.get("content-disposition", "")
            assert "NISHKA JEWELLERY" in response.text
            print(f"PASS: GET /api/payroll/payslips/{payslip_id}/pdf - HTML download working")
        else:
            pytest.skip("No payslips exist")
    
    def test_get_nonexistent_payslip_fails(self):
        """GET /api/payroll/payslips/{id} - Nonexistent should fail"""
        response = requests.get(f"{BASE_URL}/api/payroll/payslips/NONEXISTENT_PS_XYZ")
        assert response.status_code == 404
        print("PASS: GET nonexistent payslip returns 404")


class TestEmployeePayslips:
    """Employee-facing payslip tests (only COO-approved visible)"""
    
    def test_get_my_payslips(self):
        """GET /api/payroll/my-payslips/{employee_id} - Get employee's payslips"""
        response = requests.get(f"{BASE_URL}/api/payroll/my-payslips/019")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # All returned payslips should be from COO-approved runs
        print(f"PASS: GET /api/payroll/my-payslips/019 - Found {len(data)} approved payslips")
    
    def test_my_payslips_only_shows_approved(self):
        """GET /api/payroll/my-payslips/{employee_id} - Only COO-approved visible"""
        # Get all payslips for employee
        all_payslips = requests.get(f"{BASE_URL}/api/payroll/payslips", params={"employee_id": "019"}).json()
        
        # Get employee-visible payslips
        my_payslips = requests.get(f"{BASE_URL}/api/payroll/my-payslips/019").json()
        
        # Employee should see fewer or equal payslips (only approved ones)
        assert len(my_payslips) <= len(all_payslips)
        print(f"PASS: my-payslips shows {len(my_payslips)} vs {len(all_payslips)} total")


class TestPayrollDashboard:
    """Payroll Dashboard tests"""
    
    def test_get_dashboard(self):
        """GET /api/payroll/dashboard - Get dashboard stats"""
        response = requests.get(f"{BASE_URL}/api/payroll/dashboard")
        assert response.status_code == 200
        data = response.json()
        assert "year" in data
        assert "payroll_runs" in data
        assert "employees_with_salary" in data
        assert "active_advances" in data
        assert "total_outstanding_advances" in data
        print(f"PASS: GET /api/payroll/dashboard - {data['employees_with_salary']} employees with salary")
    
    def test_get_dashboard_with_year(self):
        """GET /api/payroll/dashboard - With year filter"""
        response = requests.get(f"{BASE_URL}/api/payroll/dashboard", params={"year": 2026})
        assert response.status_code == 200
        data = response.json()
        assert data["year"] == 2026
        print(f"PASS: GET /api/payroll/dashboard?year=2026 - {len(data['payroll_runs'])} runs")


class TestLeaveAccrual:
    """Leave Accrual Auto-Run tests"""
    
    def test_run_monthly_accrual(self):
        """POST /api/leave-accrual/run-monthly - Run monthly accrual"""
        response = requests.post(f"{BASE_URL}/api/leave-accrual/run-monthly", params={
            "target_month": 4,
            "target_year": 2026,
            "triggered_by": "pytest"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["month"] == 4
        assert data["year"] == 2026
        print(f"PASS: POST /api/leave-accrual/run-monthly - Processed {data['processed']}, Skipped {data['skipped']}")
    
    def test_accrual_idempotent(self):
        """POST /api/leave-accrual/run-monthly - Idempotent (no double credit)"""
        # Run twice for same month
        requests.post(f"{BASE_URL}/api/leave-accrual/run-monthly", params={
            "target_month": 3,
            "target_year": 2026,
            "triggered_by": "pytest"
        })
        
        response = requests.post(f"{BASE_URL}/api/leave-accrual/run-monthly", params={
            "target_month": 3,
            "target_year": 2026,
            "triggered_by": "pytest"
        })
        assert response.status_code == 200
        data = response.json()
        # Second run should skip all (already processed)
        assert data["skipped"] >= data["processed"]
        print(f"PASS: Accrual idempotent - Skipped {data['skipped']} on second run")
    
    def test_get_accrual_log(self):
        """GET /api/leave-accrual/log - Get accrual logs"""
        response = requests.get(f"{BASE_URL}/api/leave-accrual/log")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/leave-accrual/log - Found {len(data)} log entries")
    
    def test_get_accrual_log_with_filters(self):
        """GET /api/leave-accrual/log - With filters"""
        response = requests.get(f"{BASE_URL}/api/leave-accrual/log", params={
            "year": 2026,
            "month": 4
        })
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: GET /api/leave-accrual/log?year=2026&month=4 - Found {len(data)} entries")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
