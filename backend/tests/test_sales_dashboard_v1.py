"""
Sales Dashboard API Tests - Iteration 102
Tests for:
- Monthly Trends endpoint
- Branch Target CRUD (single and bulk)
- Employee Target CRUD (single and bulk)
- Performance Dashboard with filters
- Visibility Settings CRUD
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestMonthlyTrends:
    """Monthly Trends endpoint tests"""
    
    def test_monthly_trends_returns_data(self):
        """GET /api/excel-upload/monthly-trends returns monthly aggregated data"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/monthly-trends", params={
            "from_date": "2026-01-01",
            "to_date": "2026-03-31"
        })
        assert response.status_code == 200
        data = response.json()
        assert "months" in data
        assert len(data["months"]) >= 1
        # Verify structure of first month
        month = data["months"][0]
        assert "month" in month
        assert "sales_amount" in month
        assert "profit" in month
        assert "branches" in month
        print(f"Monthly trends: {len(data['months'])} months returned")
    
    def test_monthly_trends_with_branch_filter(self):
        """GET /api/excel-upload/monthly-trends with branch filter"""
        response = requests.get(f"{BASE_URL}/api/excel-upload/monthly-trends", params={
            "from_date": "2026-01-01",
            "to_date": "2026-03-31",
            "branch": "BARSHA"
        })
        assert response.status_code == 200
        data = response.json()
        assert "months" in data
        # When filtered by branch, branches dict should only have that branch
        if data["months"]:
            for month in data["months"]:
                assert "BARSHA" in month["branches"]
        print(f"Branch-filtered trends: {len(data['months'])} months")


class TestBranchTargets:
    """Branch Target CRUD tests"""
    
    def test_set_branch_target(self):
        """POST /api/sales-dashboard/targets/branch - Set single branch target"""
        response = requests.post(f"{BASE_URL}/api/sales-dashboard/targets/branch", params={
            "branch": "TEST_BRANCH",
            "month": 1,
            "year": 2026,
            "target_amount": 1000000,
            "created_by": "TEST"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["branch"] == "TEST_BRANCH"
        assert data["target_amount"] == 1000000
        print(f"Branch target set: {data}")
    
    def test_get_branch_targets(self):
        """GET /api/sales-dashboard/targets/branch - Get branch targets"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/targets/branch", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        assert "targets" in data
        assert isinstance(data["targets"], list)
        print(f"Branch targets: {len(data['targets'])} found")
    
    def test_bulk_branch_targets(self):
        """POST /api/sales-dashboard/targets/branch/bulk - Bulk save branch targets"""
        payload = [
            {"branch": "TEST_BULK_1", "month": 2, "year": 2026, "target_amount": 500000},
            {"branch": "TEST_BULK_2", "month": 2, "year": 2026, "target_amount": 600000}
        ]
        response = requests.post(
            f"{BASE_URL}/api/sales-dashboard/targets/branch/bulk",
            params={"created_by": "TEST"},
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["updated"] == 2
        print(f"Bulk branch targets: {data}")


class TestEmployeeTargets:
    """Employee Target CRUD tests"""
    
    def test_set_employee_target(self):
        """POST /api/sales-dashboard/targets/employee - Set single employee target"""
        response = requests.post(f"{BASE_URL}/api/sales-dashboard/targets/employee", params={
            "employee_name": "TEST_EMPLOYEE",
            "branch": "BARSHA",
            "month": 1,
            "year": 2026,
            "target_amount": 300000,
            "assigned_by": "TEST"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["employee_name"] == "TEST_EMPLOYEE"
        assert data["target_amount"] == 300000
        print(f"Employee target set: {data}")
    
    def test_get_employee_targets(self):
        """GET /api/sales-dashboard/targets/employee - Get employee targets"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/targets/employee", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        assert "targets" in data
        assert isinstance(data["targets"], list)
        print(f"Employee targets: {len(data['targets'])} found")
    
    def test_bulk_employee_targets(self):
        """POST /api/sales-dashboard/targets/employee/bulk - Bulk save employee targets"""
        payload = [
            {"employee_name": "TEST_EMP_1", "branch": "KARAMA", "month": 2, "year": 2026, "target_amount": 200000},
            {"employee_name": "TEST_EMP_2", "branch": "MUSSAFAH", "month": 2, "year": 2026, "target_amount": 250000}
        ]
        response = requests.post(
            f"{BASE_URL}/api/sales-dashboard/targets/employee/bulk",
            params={"assigned_by": "TEST"},
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["updated"] == 2
        print(f"Bulk employee targets: {data}")


class TestPerformanceDashboard:
    """Performance Dashboard API tests"""
    
    def test_performance_returns_data(self):
        """GET /api/sales-dashboard/performance - Returns performance data"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        assert "salespeople" in data
        assert "branch_summary" in data
        assert "slabs_used" in data
        assert data["month"] == 1
        assert data["year"] == 2026
        print(f"Performance: {len(data['salespeople'])} salespeople, {len(data['branch_summary'])} branches")
    
    def test_performance_with_branch_filter(self):
        """GET /api/sales-dashboard/performance with branch filter"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026,
            "branch": "BARSHA"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["branch_filter"] == "BARSHA"
        # All salespeople should be from BARSHA
        for sp in data["salespeople"]:
            assert sp["branch"] == "BARSHA"
        print(f"Branch-filtered performance: {len(data['salespeople'])} salespeople")
    
    def test_performance_with_employee_filter(self):
        """GET /api/sales-dashboard/performance with employee_name filter"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026,
            "employee_name": "JITHIN SAM"
        })
        assert response.status_code == 200
        data = response.json()
        # Should return only JITHIN SAM
        assert len(data["salespeople"]) == 1
        assert data["salespeople"][0]["sales_person"] == "JITHIN SAM"
        print(f"Employee-filtered performance: {data['salespeople'][0]['sales_person']}")
    
    def test_performance_includes_incentive_calculation(self):
        """Performance data includes incentive calculation"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        if data["salespeople"]:
            sp = data["salespeople"][0]
            assert "incentive" in sp
            assert "total_incentive" in sp["incentive"]
            assert "slab_applied" in sp["incentive"]
            assert "gold_incentive" in sp["incentive"]
            assert "diamond_incentive" in sp["incentive"]
            print(f"Incentive for {sp['sales_person']}: AED {sp['incentive']['total_incentive']}")
    
    def test_performance_includes_ranking(self):
        """Performance data includes ranking"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        if data["salespeople"]:
            # First person should have rank 1
            assert data["salespeople"][0]["rank"] == 1
            # Verify ranking is sequential
            for i, sp in enumerate(data["salespeople"]):
                assert sp["rank"] == i + 1
            print(f"Rankings verified for {len(data['salespeople'])} salespeople")
    
    def test_performance_includes_achievement_pct(self):
        """Performance data includes achievement percentage"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        if data["salespeople"]:
            sp = data["salespeople"][0]
            assert "achievement_pct" in sp
            assert "target_amount" in sp
            # If target is set, achievement should be calculated
            if sp["target_amount"] > 0:
                expected_pct = round((sp["total_sales"] / sp["target_amount"]) * 100, 1)
                assert sp["achievement_pct"] == expected_pct
            print(f"Achievement for {sp['sales_person']}: {sp['achievement_pct']}%")


class TestVisibilitySettings:
    """Visibility Settings CRUD tests"""
    
    def test_get_visibility_settings(self):
        """GET /api/sales-dashboard/visibility - Returns role visibility settings"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/visibility")
        assert response.status_code == 200
        data = response.json()
        assert "roles" in data
        # Should have default roles
        roles = data["roles"]
        assert isinstance(roles, dict)
        print(f"Visibility settings: {len(roles)} roles configured")
    
    def test_update_visibility_settings(self):
        """PUT /api/sales-dashboard/visibility - Update role visibility settings"""
        payload = {
            "test_role": {
                "own_sales": True,
                "own_target": True,
                "own_incentive": False,
                "own_ranking": True,
                "team_sales": False,
                "branch_sales": False,
                "all_branches": False
            }
        }
        response = requests.put(
            f"{BASE_URL}/api/sales-dashboard/visibility",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "roles" in data
        assert "test_role" in data["roles"]
        assert data["roles"]["test_role"]["own_incentive"] == False
        print(f"Visibility updated: {data['roles']}")
    
    def test_visibility_persists(self):
        """Verify visibility settings persist after update"""
        # First update
        payload = {
            "persist_test_role": {
                "own_sales": True,
                "own_target": False,
                "own_incentive": True,
                "own_ranking": False,
                "team_sales": True,
                "branch_sales": False,
                "all_branches": True
            }
        }
        requests.put(f"{BASE_URL}/api/sales-dashboard/visibility", json=payload)
        
        # Then get and verify
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/visibility")
        assert response.status_code == 200
        data = response.json()
        assert "persist_test_role" in data["roles"]
        assert data["roles"]["persist_test_role"]["own_target"] == False
        assert data["roles"]["persist_test_role"]["all_branches"] == True
        print("Visibility persistence verified")


class TestBranchSummary:
    """Branch Summary in Performance Dashboard tests"""
    
    def test_branch_summary_includes_totals(self):
        """Branch summary includes total sales, profit, bills"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/performance", params={
            "month": 1,
            "year": 2026
        })
        assert response.status_code == 200
        data = response.json()
        if data["branch_summary"]:
            bs = data["branch_summary"][0]
            assert "branch" in bs
            assert "total_sales" in bs
            assert "total_profit" in bs
            assert "total_bills" in bs
            assert "salespeople_count" in bs
            assert "target_amount" in bs
            assert "achievement_pct" in bs
            assert "total_incentive" in bs
            print(f"Branch summary for {bs['branch']}: Sales={bs['total_sales']}, Incentive={bs['total_incentive']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
