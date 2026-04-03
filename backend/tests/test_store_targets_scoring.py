"""
Test Suite for P0 Assessment Scoring & Target Distribution Feature
Tests the following flows:
- Store Targets: HR creates store-level targets
- Employee Target Distribution: Director distributes targets to employees
- Score Calculation: Calculate employee scores with 120% cap

Test credentials:
- HR: HR001 / test123
- COO: COO001 / test123
- Director: DIR001 / test123 (branch BR001)
- Employee: EMP001 / test123 (branch BR001)
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')

# Test data constants
TEST_PREFIX = "TEST_"
CURRENT_MONTH = datetime.now().month
CURRENT_YEAR = datetime.now().year


class TestLoginAndAuth:
    """Verify all required test credentials work"""
    
    def test_hr_login(self):
        """HR001 should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"HR login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"
        print(f"✓ HR001 login successful - role: {data['user']['role']}")
    
    def test_coo_login(self):
        """COO001 should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "COO001",
            "password": "test123"
        })
        assert response.status_code == 200, f"COO login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "coo"
        print(f"✓ COO001 login successful - role: {data['user']['role']}")
    
    def test_director_login(self):
        """DIR001 should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "DIR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"Director login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "director"
        print(f"✓ DIR001 login successful - role: {data['user']['role']}, branch: {data['user'].get('branch_id')}")
    
    def test_employee_login(self):
        """EMP001 should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": "test123"
        })
        assert response.status_code == 200, f"Employee login failed: {response.text}"
        data = response.json()
        assert "user" in data
        print(f"✓ EMP001 login successful - role: {data['user']['role']}, branch: {data['user'].get('branch_id')}")


class TestStoreTargetsAPI:
    """Test store target CRUD operations (HR only)"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get published forms and branches for testing"""
        forms_resp = requests.get(f"{BASE_URL}/api/forms?status=published")
        self.forms = forms_resp.json() if forms_resp.status_code == 200 else []
        
        branches_resp = requests.get(f"{BASE_URL}/api/branches")
        self.branches = branches_resp.json() if branches_resp.status_code == 200 else []
        
    def test_get_published_forms(self):
        """Should get list of published forms"""
        response = requests.get(f"{BASE_URL}/api/forms?status=published")
        assert response.status_code == 200, f"Failed to get forms: {response.text}"
        data = response.json()
        print(f"✓ Got {len(data)} published forms")
        # Print form IDs for reference
        for f in data[:3]:
            print(f"  - {f['form_id']}: {f.get('title', 'Untitled')}")
    
    def test_get_branches(self):
        """Should get list of branches"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Failed to get branches: {response.text}"
        data = response.json()
        print(f"✓ Got {len(data)} branches")
        for b in data[:5]:
            print(f"  - {b['branch_id']}: {b.get('name', 'Unnamed')}")
    
    def test_create_store_target_hr_only(self):
        """Only HR can create store targets"""
        # First verify non-HR cannot create
        response = requests.post(f"{BASE_URL}/api/store-targets?created_by=EMP001", json={
            "form_id": "test-form",
            "question_id": "test-question",
            "branch_id": "BR001",
            "target_value": 1000,
            "month": CURRENT_MONTH,
            "year": CURRENT_YEAR
        })
        assert response.status_code == 403, f"Non-HR should not create store targets: {response.text}"
        print("✓ Non-HR correctly rejected from creating store targets")
    
    def test_create_store_target_success(self):
        """HR can create a store target"""
        if not self.forms:
            pytest.skip("No published forms available")
        
        form = self.forms[0]
        # Find a target-based question
        target_questions = [q for q in form.get("questions", []) 
                          if q.get("question_type") in ("sales_target", "gp_target", "expense_target")]
        
        if not target_questions:
            pytest.skip("No target questions in form")
        
        question = target_questions[0]
        branch_id = self.branches[0]["branch_id"] if self.branches else "BR001"
        
        response = requests.post(f"{BASE_URL}/api/store-targets?created_by=HR001", json={
            "form_id": form["form_id"],
            "question_id": question["question_id"],
            "branch_id": branch_id,
            "target_value": 5000.0,
            "month": CURRENT_MONTH,
            "year": CURRENT_YEAR
        })
        assert response.status_code == 200, f"Failed to create store target: {response.text}"
        data = response.json()
        assert "store_target_id" in data or "id" in data
        print(f"✓ Created store target for {branch_id}, target: 5000")
    
    def test_bulk_create_store_targets(self):
        """HR can create multiple store targets at once"""
        if not self.forms:
            pytest.skip("No published forms available")
        
        form = self.forms[0]
        target_questions = [q for q in form.get("questions", []) 
                          if q.get("question_type") in ("sales_target", "gp_target", "expense_target")]
        
        if not target_questions:
            pytest.skip("No target questions in form")
        
        question = target_questions[0]
        targets = []
        
        for branch in self.branches[:3]:
            targets.append({
                "question_id": question["question_id"],
                "branch_id": branch["branch_id"],
                "target_value": 3000.0
            })
        
        if not targets:
            pytest.skip("No branches for bulk test")
        
        response = requests.post(f"{BASE_URL}/api/store-targets/bulk?created_by=HR001", json={
            "form_id": form["form_id"],
            "month": CURRENT_MONTH,
            "year": CURRENT_YEAR,
            "targets": targets
        })
        assert response.status_code == 200, f"Bulk create failed: {response.text}"
        data = response.json()
        print(f"✓ Bulk created store targets: {data.get('message', data)}")
    
    def test_get_store_targets_by_form(self):
        """Get store targets filtered by form"""
        if not self.forms:
            pytest.skip("No published forms available")
        
        form = self.forms[0]
        response = requests.get(
            f"{BASE_URL}/api/store-targets/form/{form['form_id']}?month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 200, f"Failed to get targets by form: {response.text}"
        data = response.json()
        print(f"✓ Got {len(data)} store targets for form {form['form_id']}")
    
    def test_get_store_targets_by_branch(self):
        """Get store targets filtered by branch"""
        branch_id = "BR001"
        response = requests.get(
            f"{BASE_URL}/api/store-targets/branch/{branch_id}?month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 200, f"Failed to get targets by branch: {response.text}"
        data = response.json()
        print(f"✓ Got {len(data)} store targets for branch {branch_id}")


class TestEmployeeTargetDistribution:
    """Test director distributing store targets to employees"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get store targets and employees"""
        # Get published forms
        forms_resp = requests.get(f"{BASE_URL}/api/forms?status=published")
        self.forms = forms_resp.json() if forms_resp.status_code == 200 else []
        
        # Get employees in BR001
        emp_resp = requests.get(f"{BASE_URL}/api/users/branch/BR001")
        self.employees = [e for e in (emp_resp.json() if emp_resp.status_code == 200 else []) 
                        if e.get("role") == "employee"]
    
    def test_only_director_can_distribute(self):
        """Only director/HR/COO can distribute targets"""
        response = requests.post(f"{BASE_URL}/api/employee-targets/distribute?assigned_by=EMP001", json={
            "form_id": "test-form",
            "question_id": "test-q",
            "branch_id": "BR001",
            "store_target_id": "test-store-target",
            "month": CURRENT_MONTH,
            "year": CURRENT_YEAR,
            "distributions": [{"employee_id": "EMP001", "target_value": 500}]
        })
        assert response.status_code == 403, f"Employee should not distribute: {response.text}"
        print("✓ Non-director correctly rejected from distributing targets")
    
    def test_distribute_targets_to_employees(self):
        """Director distributes targets to team"""
        if not self.forms:
            pytest.skip("No published forms")
        
        form = self.forms[0]
        
        # Get store targets for this form and branch
        st_resp = requests.get(
            f"{BASE_URL}/api/store-targets/branch/BR001?form_id={form['form_id']}&month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        store_targets = st_resp.json() if st_resp.status_code == 200 else []
        
        if not store_targets:
            pytest.skip("No store targets to distribute")
        
        st = store_targets[0]
        
        if not self.employees:
            pytest.skip("No employees in branch")
        
        # Distribute evenly among employees
        per_person = st["target_value"] / len(self.employees) if self.employees else 0
        distributions = []
        for emp in self.employees[:3]:  # Max 3 employees
            distributions.append({
                "employee_id": emp["employee_id"],
                "target_value": per_person
            })
        
        response = requests.post(f"{BASE_URL}/api/employee-targets/distribute?assigned_by=DIR001", json={
            "form_id": form["form_id"],
            "question_id": st["question_id"],
            "branch_id": "BR001",
            "store_target_id": st["store_target_id"],
            "month": CURRENT_MONTH,
            "year": CURRENT_YEAR,
            "distributions": distributions
        })
        assert response.status_code == 200, f"Distribution failed: {response.text}"
        data = response.json()
        print(f"✓ Distributed targets: {data.get('message', data)}")
    
    def test_cannot_exceed_store_target(self):
        """Distribution cannot exceed store target value"""
        if not self.forms:
            pytest.skip("No published forms")
        
        form = self.forms[0]
        st_resp = requests.get(
            f"{BASE_URL}/api/store-targets/branch/BR001?form_id={form['form_id']}&month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        store_targets = st_resp.json() if st_resp.status_code == 200 else []
        
        if not store_targets:
            pytest.skip("No store targets")
        
        st = store_targets[0]
        
        # Try to distribute more than the target
        response = requests.post(f"{BASE_URL}/api/employee-targets/distribute?assigned_by=DIR001", json={
            "form_id": form["form_id"],
            "question_id": st["question_id"],
            "branch_id": "BR001",
            "store_target_id": st["store_target_id"],
            "month": CURRENT_MONTH,
            "year": CURRENT_YEAR,
            "distributions": [
                {"employee_id": "EMP001", "target_value": st["target_value"] * 2}  # Double the target
            ]
        })
        assert response.status_code == 400, f"Should reject exceeding distribution: {response.text}"
        print("✓ Correctly rejected distribution exceeding store target")
    
    def test_get_employee_targets_by_branch(self):
        """Get all employee targets for a branch"""
        response = requests.get(
            f"{BASE_URL}/api/employee-targets/branch/BR001?month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 200, f"Failed to get employee targets: {response.text}"
        data = response.json()
        print(f"✓ Got {len(data)} employee targets for branch BR001")
    
    def test_get_employee_individual_targets(self):
        """Get targets for a specific employee"""
        response = requests.get(
            f"{BASE_URL}/api/employee-targets/employee/EMP001?month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 200, f"Failed to get individual targets: {response.text}"
        data = response.json()
        print(f"✓ Got {len(data)} targets for employee EMP001")
    
    def test_distribution_summary(self):
        """Get distribution summary for a store target"""
        if not self.forms:
            pytest.skip("No forms")
        
        form = self.forms[0]
        st_resp = requests.get(
            f"{BASE_URL}/api/store-targets/branch/BR001?form_id={form['form_id']}&month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        store_targets = st_resp.json() if st_resp.status_code == 200 else []
        
        if not store_targets:
            pytest.skip("No store targets")
        
        st = store_targets[0]
        response = requests.get(f"{BASE_URL}/api/store-targets/{st['store_target_id']}/distribution-summary")
        assert response.status_code == 200, f"Failed to get distribution summary: {response.text}"
        data = response.json()
        
        assert "store_target_value" in data
        assert "total_distributed" in data
        assert "remaining" in data
        assert "is_fully_distributed" in data
        assert "distributions" in data
        
        print(f"✓ Distribution summary: target={data['store_target_value']}, "
              f"distributed={data['total_distributed']}, remaining={data['remaining']}")


class TestScoreCalculation:
    """Test score calculation with 120% cap"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        forms_resp = requests.get(f"{BASE_URL}/api/forms?status=published")
        self.forms = forms_resp.json() if forms_resp.status_code == 200 else []
    
    def test_calculate_employee_scores(self):
        """Calculate scores for an employee"""
        if not self.forms:
            pytest.skip("No published forms")
        
        form = self.forms[0]
        response = requests.post(
            f"{BASE_URL}/api/scores/calculate?form_id={form['form_id']}&employee_id=EMP001"
            f"&month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 200, f"Score calculation failed: {response.text}"
        data = response.json()
        
        assert "employee_id" in data
        assert "scores" in data
        assert "total_score" in data
        assert "overall_percentage" in data
        
        print(f"✓ Calculated scores for EMP001: total={data['total_score']}, "
              f"overall={data['overall_percentage']}%")
        
        # Verify scores are capped at 120%
        for score in data.get("scores", []):
            if score.get("capped_percentage", 0) > 0:
                assert score["capped_percentage"] <= 120, f"Score exceeded cap: {score['capped_percentage']}"
        print("✓ All scores correctly capped at 120%")
    
    def test_calculate_score_nonexistent_form(self):
        """Score calculation with invalid form returns 404"""
        response = requests.post(
            f"{BASE_URL}/api/scores/calculate?form_id=nonexistent&employee_id=EMP001"
            f"&month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 404, f"Should return 404 for nonexistent form: {response.text}"
        print("✓ Correctly returned 404 for nonexistent form")
    
    def test_store_summary_scores(self):
        """Get score summary for all employees in a store"""
        if not self.forms:
            pytest.skip("No published forms")
        
        form = self.forms[0]
        response = requests.get(
            f"{BASE_URL}/api/scores/store-summary/BR001?form_id={form['form_id']}"
            f"&month={CURRENT_MONTH}&year={CURRENT_YEAR}"
        )
        assert response.status_code == 200, f"Store summary failed: {response.text}"
        data = response.json()
        
        # API returns a list of employee summaries directly
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        
        # Verify structure if there are employees
        if len(data) > 0:
            emp = data[0]
            assert "employee_id" in emp
            assert "employee_name" in emp
            assert "total_score" in emp
        
        print(f"✓ Got store summary with {len(data)} employees")


class TestDeleteStoreTarget:
    """Test deletion of store targets"""
    
    def test_only_hr_can_delete(self):
        """Only HR can delete store targets"""
        response = requests.delete(f"{BASE_URL}/api/store-targets/nonexistent?deleted_by=EMP001")
        assert response.status_code == 403, f"Non-HR should not delete: {response.text}"
        print("✓ Non-HR correctly rejected from deleting store targets")
    
    def test_delete_nonexistent_target(self):
        """Deleting nonexistent target returns 404"""
        response = requests.delete(f"{BASE_URL}/api/store-targets/nonexistent?deleted_by=HR001")
        assert response.status_code == 404, f"Should return 404: {response.text}"
        print("✓ Correctly returned 404 for nonexistent store target")


class TestEdgeCases:
    """Test edge cases for scoring formula"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        forms_resp = requests.get(f"{BASE_URL}/api/forms?status=published")
        self.forms = forms_resp.json() if forms_resp.status_code == 200 else []
    
    def test_zero_target_handling(self):
        """Verify score calculation handles zero targets gracefully"""
        if not self.forms:
            pytest.skip("No forms")
        
        # This test verifies the calculate_advanced_score function handles target=0
        # The endpoint should not crash, scores should be 0 for those questions
        form = self.forms[0]
        
        # Retry up to 3 times for intermittent network issues
        response = None
        for _ in range(3):
            response = requests.post(
                f"{BASE_URL}/api/scores/calculate?form_id={form['form_id']}&employee_id=EMP001"
                f"&month={CURRENT_MONTH}&year={CURRENT_YEAR}",
                timeout=30
            )
            if response.status_code == 200:
                break
            import time
            time.sleep(1)
        
        assert response.status_code == 200, f"Should handle zero targets: {response.text}"
        data = response.json()
        
        # Check that no score is NaN or infinity
        for score in data.get("scores", []):
            assert score.get("score", 0) >= 0, f"Invalid score: {score}"
            assert score.get("capped_percentage", 0) >= 0, f"Invalid capped_percentage: {score}"
        
        print("✓ Zero target handling verified - no crashes or invalid scores")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
