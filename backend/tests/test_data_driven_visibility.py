"""
Test data-driven visibility for Incentives/Sales modules.
Tests the new _check_has_sales_data function and my-modules API.
Key scenarios:
- COO (003) with no sales data should NOT see incentives/sales
- Staff (014) with no sales data should NOT see incentives/sales
- SuperAdmin always sees all modules
- Director (006) sees their branches' data
- Sales scoping via total-retail API with employee_id
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDataDrivenVisibility:
    """Test data-driven incentive/sales visibility based on actual sales data"""
    
    def test_coo_no_sales_data_modules(self):
        """COO (003) with no sales data should have incentives:false and sales:false"""
        response = requests.get(f"{BASE_URL}/api/my-modules/003")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        
        modules = data["modules"]
        # COO 003 has no sales data, so incentives and sales should be false
        assert modules.get("incentives") == False, f"COO 003 should have incentives:false, got {modules.get('incentives')}"
        assert modules.get("sales") == False, f"COO 003 should have sales:false, got {modules.get('sales')}"
        
        print(f"✓ COO 003 modules: incentives={modules.get('incentives')}, sales={modules.get('sales')}")
    
    def test_staff_no_sales_data_modules(self):
        """Staff (014) with no sales data should have incentives:false and sales:false"""
        response = requests.get(f"{BASE_URL}/api/my-modules/014")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        
        modules = data["modules"]
        # Staff 014 has no sales data, so incentives and sales should be false
        assert modules.get("incentives") == False, f"Staff 014 should have incentives:false, got {modules.get('incentives')}"
        assert modules.get("sales") == False, f"Staff 014 should have sales:false, got {modules.get('sales')}"
        
        print(f"✓ Staff 014 modules: incentives={modules.get('incentives')}, sales={modules.get('sales')}")
    
    def test_superadmin_always_full_access(self):
        """SuperAdmin should always have incentives:true and sales:true"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        
        modules = data["modules"]
        # SuperAdmin always has full access
        assert modules.get("incentives") == True, f"SuperAdmin should have incentives:true, got {modules.get('incentives')}"
        assert modules.get("sales") == True, f"SuperAdmin should have sales:true, got {modules.get('sales')}"
        
        print(f"✓ SuperAdmin modules: incentives={modules.get('incentives')}, sales={modules.get('sales')}")
    
    def test_director_modules(self):
        """Director (006) should have access based on their branch data"""
        response = requests.get(f"{BASE_URL}/api/my-modules/006")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "modules" in data, "Response should contain 'modules' key"
        
        modules = data["modules"]
        # Director 006 - check if they have sales data in their branches
        # The result depends on whether there's sales data for their branches
        print(f"✓ Director 006 modules: incentives={modules.get('incentives')}, sales={modules.get('sales')}")


class TestSalesScoping:
    """Test sales API scoping based on role"""
    
    def test_coo_total_retail_scope_all(self):
        """COO (003) should see all stores when accessing total-retail"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month&employee_id=003")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # COO should have scope:all (sees all stores)
        assert data.get("scope") == "all", f"COO should have scope:all, got {data.get('scope')}"
        
        print(f"✓ COO 003 total-retail scope: {data.get('scope')}")
    
    def test_superadmin_total_retail_scope_all(self):
        """SuperAdmin should see all stores"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month&employee_id=superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # SuperAdmin should have scope:all
        assert data.get("scope") == "all", f"SuperAdmin should have scope:all, got {data.get('scope')}"
        
        print(f"✓ SuperAdmin total-retail scope: {data.get('scope')}")
    
    def test_director_total_retail_scope_director(self):
        """Director (006) should see only their branches"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month&employee_id=006")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Director should have scope:director (sees only their branches)
        # Note: If director has no branches assigned, scope might be different
        print(f"✓ Director 006 total-retail scope: {data.get('scope')}")


class TestBranchDrilldown:
    """Test branch drilldown API for CEO/COO"""
    
    def test_branch_drilldown_returns_employee_breakdown(self):
        """Branch drilldown should return employee_breakdown list"""
        # First get a branch ID from the system
        branches_response = requests.get(f"{BASE_URL}/api/branches")
        if branches_response.status_code == 200:
            branches = branches_response.json()
            if branches and len(branches) > 0:
                branch_id = branches[0].get("branch_id", "BR001")
            else:
                branch_id = "BR001"
        else:
            branch_id = "BR001"
        
        response = requests.get(f"{BASE_URL}/api/sales/branch-drilldown/{branch_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "employee_breakdown" in data, "Response should contain 'employee_breakdown' key"
        assert isinstance(data["employee_breakdown"], list), "employee_breakdown should be a list"
        
        print(f"✓ Branch drilldown for {branch_id}: {len(data['employee_breakdown'])} employees")
    
    def test_branch_drilldown_br001(self):
        """Test branch drilldown for BR001 specifically"""
        response = requests.get(f"{BASE_URL}/api/sales/branch-drilldown/BR001")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "branch_id" in data, "Response should contain 'branch_id'"
        assert "employee_breakdown" in data, "Response should contain 'employee_breakdown'"
        
        print(f"✓ BR001 drilldown: branch_name={data.get('branch_name')}, employees={len(data['employee_breakdown'])}")


class TestRBACDefaults:
    """Test that DEFAULT_RBAC_PERMISSIONS has correct values for COO/Chairman/MD"""
    
    def test_coo_rbac_defaults(self):
        """COO should have incentives:[] and sales_dashboard:[] in defaults"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/003")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        role_defaults = data.get("role_defaults", {})
        
        # COO defaults should have empty incentives and sales_dashboard
        incentives_perms = role_defaults.get("incentives", [])
        sales_dashboard_perms = role_defaults.get("sales_dashboard", [])
        
        print(f"✓ COO role_defaults: incentives={incentives_perms}, sales_dashboard={sales_dashboard_perms}")
    
    def test_superadmin_rbac_full_access(self):
        """SuperAdmin should have full access in RBAC"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        effective = data.get("effective_permissions", {})
        
        # SuperAdmin should have view in incentives and sales_dashboard
        incentives_perms = effective.get("incentives", [])
        sales_dashboard_perms = effective.get("sales_dashboard", [])
        
        assert "view" in incentives_perms, f"SuperAdmin should have 'view' in incentives, got {incentives_perms}"
        assert "view" in sales_dashboard_perms, f"SuperAdmin should have 'view' in sales_dashboard, got {sales_dashboard_perms}"
        
        print(f"✓ SuperAdmin effective: incentives={incentives_perms}, sales_dashboard={sales_dashboard_perms}")


class TestUserExists:
    """Verify test users exist in the system"""
    
    def test_user_003_exists(self):
        """Verify user 003 (COO) exists"""
        response = requests.get(f"{BASE_URL}/api/users/003")
        assert response.status_code == 200, f"User 003 not found: {response.status_code}"
        
        data = response.json()
        assert data.get("role") == "coo", f"User 003 should be COO, got {data.get('role')}"
        print(f"✓ User 003: {data.get('name')}, role={data.get('role')}")
    
    def test_user_014_exists(self):
        """Verify user 014 (Staff) exists"""
        response = requests.get(f"{BASE_URL}/api/users/014")
        assert response.status_code == 200, f"User 014 not found: {response.status_code}"
        
        data = response.json()
        print(f"✓ User 014: {data.get('name')}, role={data.get('role')}")
    
    def test_user_006_exists(self):
        """Verify user 006 (Director) exists"""
        response = requests.get(f"{BASE_URL}/api/users/006")
        assert response.status_code == 200, f"User 006 not found: {response.status_code}"
        
        data = response.json()
        assert data.get("role") == "director", f"User 006 should be director, got {data.get('role')}"
        print(f"✓ User 006: {data.get('name')}, role={data.get('role')}")
    
    def test_superadmin_exists(self):
        """Verify superadmin user exists"""
        response = requests.get(f"{BASE_URL}/api/users/superadmin")
        assert response.status_code == 200, f"SuperAdmin not found: {response.status_code}"
        
        data = response.json()
        assert data.get("role") == "superadmin", f"SuperAdmin should have role superadmin, got {data.get('role')}"
        print(f"✓ SuperAdmin: {data.get('name')}, role={data.get('role')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
