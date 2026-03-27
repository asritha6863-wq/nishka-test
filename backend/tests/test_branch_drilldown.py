"""
Test Branch Drill-down Feature for Executive Roles
Tests:
- GET /api/my-modules/{employee_id} returns sales:true and incentives:true for executives
- GET /api/sales/total-retail returns store_breakdown with data
- GET /api/sales/branch-drilldown/{branch_id} returns employee_breakdown with names
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from review request
TEST_CREDENTIALS = {
    "chairman": {"employee_id": "001", "password": "1"},
    "md": {"employee_id": "002", "password": "1"},
    "coo": {"employee_id": "003", "password": "1"},
    "standard_sales": {"employee_id": "110", "password": "1"},
    "superadmin": {"employee_id": "superadmin", "password": "1"},
}


class TestMyModulesForExecutives:
    """Test that executive roles have sales and incentives modules enabled"""
    
    def test_chairman_001_has_sales_and_incentives(self):
        """Chairman (001) should have sales:true and incentives:true"""
        response = requests.get(f"{BASE_URL}/api/my-modules/001")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        modules = data.get("modules", {})
        
        # Chairman should have sales and incentives enabled
        print(f"Chairman modules: {modules}")
        assert modules.get("sales") == True, f"Expected sales:true, got {modules.get('sales')}"
        assert modules.get("incentives") == True, f"Expected incentives:true, got {modules.get('incentives')}"
        print("PASS: Chairman 001 has sales:true and incentives:true")
    
    def test_md_002_has_sales_and_incentives(self):
        """MD (002) should have sales:true and incentives:true"""
        response = requests.get(f"{BASE_URL}/api/my-modules/002")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        modules = data.get("modules", {})
        
        print(f"MD modules: {modules}")
        assert modules.get("sales") == True, f"Expected sales:true, got {modules.get('sales')}"
        assert modules.get("incentives") == True, f"Expected incentives:true, got {modules.get('incentives')}"
        print("PASS: MD 002 has sales:true and incentives:true")
    
    def test_coo_003_has_sales_and_incentives(self):
        """COO (003) should have sales:true and incentives:true (even without personal sales)"""
        response = requests.get(f"{BASE_URL}/api/my-modules/003")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        modules = data.get("modules", {})
        
        print(f"COO modules: {modules}")
        assert modules.get("sales") == True, f"Expected sales:true, got {modules.get('sales')}"
        assert modules.get("incentives") == True, f"Expected incentives:true, got {modules.get('incentives')}"
        print("PASS: COO 003 has sales:true and incentives:true")


class TestTotalRetailSalesAPI:
    """Test total-retail API returns store_breakdown with data"""
    
    def test_total_retail_returns_store_breakdown_for_chairman(self):
        """GET /api/sales/total-retail should return store_breakdown for Chairman"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month&employee_id=001")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        print(f"Total retail response keys: {data.keys()}")
        
        # Should have store_breakdown
        assert "store_breakdown" in data, "Response should contain store_breakdown"
        store_breakdown = data.get("store_breakdown", [])
        print(f"Store breakdown count: {len(store_breakdown)}")
        
        # If there's data, verify structure
        if len(store_breakdown) > 0:
            first_store = store_breakdown[0]
            assert "branch_id" in first_store, "Store should have branch_id"
            assert "branch_name" in first_store, "Store should have branch_name"
            assert "sales" in first_store, "Store should have sales"
            print(f"First store: {first_store}")
        
        print(f"PASS: total-retail returns store_breakdown with {len(store_breakdown)} stores")
    
    def test_total_retail_scope_is_all_for_executives(self):
        """Executives should see all stores (scope: all)"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month&employee_id=001")
        assert response.status_code == 200
        
        data = response.json()
        scope = data.get("scope", "")
        print(f"Scope for Chairman: {scope}")
        assert scope == "all", f"Expected scope 'all', got '{scope}'"
        print("PASS: Chairman sees all stores (scope: all)")


class TestBranchDrilldownAPI:
    """Test branch-drilldown API returns employee_breakdown with names"""
    
    def test_branch_drilldown_br001(self):
        """GET /api/sales/branch-drilldown/BR001 should return employee_breakdown"""
        response = requests.get(f"{BASE_URL}/api/sales/branch-drilldown/BR001?period=month")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        print(f"Branch drilldown response keys: {data.keys()}")
        
        # Should have branch info
        assert "branch_id" in data, "Response should contain branch_id"
        assert "branch_name" in data, "Response should contain branch_name"
        assert "employee_breakdown" in data, "Response should contain employee_breakdown"
        
        employee_breakdown = data.get("employee_breakdown", [])
        print(f"Employee breakdown count: {len(employee_breakdown)}")
        
        # If there's data, verify structure and names are resolved
        if len(employee_breakdown) > 0:
            first_emp = employee_breakdown[0]
            assert "employee_id" in first_emp, "Employee should have employee_id"
            assert "name" in first_emp, "Employee should have name"
            assert "total_sales" in first_emp, "Employee should have total_sales"
            
            # Name should be resolved (not just employee_id)
            name = first_emp.get("name", "")
            emp_id = first_emp.get("employee_id", "")
            print(f"First employee: {first_emp}")
            
            # Name should ideally be different from employee_id (resolved)
            if name == emp_id:
                print(f"WARNING: Name not resolved for {emp_id}, name is same as employee_id")
        
        print(f"PASS: branch-drilldown/BR001 returns employee_breakdown with {len(employee_breakdown)} employees")
    
    def test_branch_drilldown_headoffice(self):
        """GET /api/sales/branch-drilldown/HEADOFFICE should return employee_breakdown"""
        response = requests.get(f"{BASE_URL}/api/sales/branch-drilldown/HEADOFFICE?period=month")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        print(f"HEADOFFICE drilldown response: {data}")
        
        assert "branch_id" in data, "Response should contain branch_id"
        assert "employee_breakdown" in data, "Response should contain employee_breakdown"
        
        employee_breakdown = data.get("employee_breakdown", [])
        print(f"HEADOFFICE employee breakdown count: {len(employee_breakdown)}")
        print(f"PASS: branch-drilldown/HEADOFFICE returns employee_breakdown with {len(employee_breakdown)} employees")
    
    def test_branch_drilldown_nonexistent_branch(self):
        """GET /api/sales/branch-drilldown/NONEXISTENT should return empty breakdown"""
        response = requests.get(f"{BASE_URL}/api/sales/branch-drilldown/NONEXISTENT?period=month")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        employee_breakdown = data.get("employee_breakdown", [])
        print(f"Nonexistent branch employee breakdown: {employee_breakdown}")
        assert len(employee_breakdown) == 0, "Nonexistent branch should have empty employee_breakdown"
        print("PASS: Nonexistent branch returns empty employee_breakdown")


class TestLoginCredentials:
    """Verify all test credentials work"""
    
    def test_chairman_login(self):
        """Chairman (001/1) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "001",
            "password": "1"
        })
        assert response.status_code == 200, f"Chairman login failed: {response.status_code} - {response.text}"
        data = response.json()
        assert "user" in data, "Login response should contain user"
        assert data["user"].get("role") == "chairman", f"Expected role 'chairman', got {data['user'].get('role')}"
        print("PASS: Chairman 001 login successful")
    
    def test_md_login(self):
        """MD (002/1) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "002",
            "password": "1"
        })
        assert response.status_code == 200, f"MD login failed: {response.status_code} - {response.text}"
        data = response.json()
        assert "user" in data, "Login response should contain user"
        assert data["user"].get("role") == "md", f"Expected role 'md', got {data['user'].get('role')}"
        print("PASS: MD 002 login successful")
    
    def test_coo_login(self):
        """COO (003/1) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "003",
            "password": "1"
        })
        assert response.status_code == 200, f"COO login failed: {response.status_code} - {response.text}"
        data = response.json()
        assert "user" in data, "Login response should contain user"
        assert data["user"].get("role") == "coo", f"Expected role 'coo', got {data['user'].get('role')}"
        print("PASS: COO 003 login successful")
    
    def test_standard_sales_login(self):
        """Standard sales user (110/1) should be able to login"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "110",
            "password": "1"
        })
        assert response.status_code == 200, f"Standard sales login failed: {response.status_code} - {response.text}"
        data = response.json()
        assert "user" in data, "Login response should contain user"
        print(f"PASS: Standard sales user 110 login successful, role: {data['user'].get('role')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
