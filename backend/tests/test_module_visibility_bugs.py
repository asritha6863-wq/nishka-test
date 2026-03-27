"""
Test module visibility bugs for Nishka One Performance Management System
Bug 1: COO (003) should NOT see sales or incentives modules
Bug 2: Staff (036) should see exactly 5 modules: SOP, Incentives, Attendance, Tasks, Helpdesk
Bug 3: Module permissions are now the source of truth (no data-driven override)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestCOOModuleVisibility:
    """Bug 1: COO (003) should NOT see sales or incentives modules"""
    
    def test_coo_my_modules_sales_false(self):
        """COO should have sales: false in /api/my-modules/003"""
        response = requests.get(f"{BASE_URL}/api/my-modules/003")
        assert response.status_code == 200
        data = response.json()
        
        assert data["employee_id"] == "003"
        assert data["role"] == "coo"
        assert data["modules"]["sales"] == False, "COO should NOT have sales module access"
        print("✅ COO sales module is False")
    
    def test_coo_my_modules_incentives_false(self):
        """COO should have incentives: false in /api/my-modules/003"""
        response = requests.get(f"{BASE_URL}/api/my-modules/003")
        assert response.status_code == 200
        data = response.json()
        
        assert data["modules"]["incentives"] == False, "COO should NOT have incentives module access"
        print("✅ COO incentives module is False")
    
    def test_coo_user_branch_is_head_office(self):
        """Verify COO is assigned to Head Office (HO) branch"""
        response = requests.get(f"{BASE_URL}/api/users/003")
        assert response.status_code == 200
        data = response.json()
        
        assert data["branch_id"] == "HO", "COO should be in Head Office branch"
        assert data["role"] == "coo"
        print("✅ COO is in Head Office (HO) branch")
    
    def test_coo_default_module_permissions(self):
        """Verify COO role default module permissions have sales=False, incentives=False"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/coo")
        assert response.status_code == 200
        data = response.json()
        
        assert data["role"] == "coo"
        assert data["modules"]["sales"] == False, "COO default should have sales=False"
        assert data["modules"]["incentives"] == False, "COO default should have incentives=False"
        print("✅ COO default module permissions are correct")


class TestStaffModuleVisibility:
    """Bug 2: Staff (036) should see exactly 5 modules"""
    
    def test_staff_my_modules_returns_5_enabled(self):
        """Staff should have exactly 5 modules enabled: sop, incentives, attendance, tasks, tickets"""
        response = requests.get(f"{BASE_URL}/api/my-modules/036")
        assert response.status_code == 200
        data = response.json()
        
        assert data["employee_id"] == "036"
        assert data["role"] == "staff"
        
        # Check the 5 expected modules are enabled
        assert data["modules"]["sop"] == True, "Staff should have SOP access"
        assert data["modules"]["incentives"] == True, "Staff should have Incentives access"
        assert data["modules"]["attendance"] == True, "Staff should have Attendance access"
        assert data["modules"]["tasks"] == True, "Staff should have Tasks access"
        assert data["modules"]["tickets"] == True, "Staff should have Tickets (Helpdesk) access"
        
        print("✅ Staff has all 5 expected modules enabled")
    
    def test_staff_my_modules_hr_team_false(self):
        """Staff should NOT have hr_team access (no Admin tab)"""
        response = requests.get(f"{BASE_URL}/api/my-modules/036")
        assert response.status_code == 200
        data = response.json()
        
        assert data["modules"]["hr_team"] == False, "Staff should NOT have HR Team access"
        print("✅ Staff does NOT have HR Team access")
    
    def test_staff_my_modules_sales_false(self):
        """Staff should NOT have sales access"""
        response = requests.get(f"{BASE_URL}/api/my-modules/036")
        assert response.status_code == 200
        data = response.json()
        
        assert data["modules"]["sales"] == False, "Staff should NOT have Sales access"
        print("✅ Staff does NOT have Sales access")
    
    def test_staff_user_role_is_staff(self):
        """Verify user 036 has role=staff"""
        response = requests.get(f"{BASE_URL}/api/users/036")
        assert response.status_code == 200
        data = response.json()
        
        assert data["role"] == "staff", "User 036 should have role=staff"
        print("✅ User 036 has role=staff")


class TestModulePermissionsConsistency:
    """Bug 3: Module permissions are now the source of truth"""
    
    def test_employee_module_permissions_match_defaults(self):
        """Verify employee role module permissions are consistent"""
        response = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        assert response.status_code == 200
        data = response.json()
        
        # Employee should have limited access
        assert data["modules"]["sop"] == True
        assert data["modules"]["tickets"] == True
        assert data["modules"]["attendance"] == True
        assert data["modules"]["tasks"] == True
        assert data["modules"]["hr_team"] == False
        assert data["modules"]["sales"] == False
        print("✅ Employee module permissions are consistent")
    
    def test_coo_rbac_permissions_no_sales_dashboard(self):
        """Verify COO RBAC permissions do not include sales_dashboard view"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/003")
        assert response.status_code == 200
        data = response.json()
        
        # Check effective permissions
        effective = data.get("effective_permissions", {})
        sales_dashboard_perms = effective.get("sales_dashboard", [])
        
        # sales_dashboard should be empty or not have "view"
        assert "view" not in sales_dashboard_perms, "COO should NOT have sales_dashboard view permission"
        print("✅ COO RBAC does not have sales_dashboard view")
    
    def test_coo_rbac_permissions_no_incentives(self):
        """Verify COO RBAC permissions do not include incentives view"""
        response = requests.get(f"{BASE_URL}/api/user-rbac/003")
        assert response.status_code == 200
        data = response.json()
        
        effective = data.get("effective_permissions", {})
        incentives_perms = effective.get("incentives", [])
        
        assert "view" not in incentives_perms, "COO should NOT have incentives view permission"
        print("✅ COO RBAC does not have incentives view")


class TestNoDataDrivenOverride:
    """Verify data-driven override is removed"""
    
    def test_coo_modules_not_affected_by_sales_data(self):
        """COO modules should be based on permissions, not sales data existence"""
        # First check if there's any sales data
        sales_response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month&employee_id=003")
        
        # Regardless of sales data, COO should NOT see sales/incentives
        modules_response = requests.get(f"{BASE_URL}/api/my-modules/003")
        assert modules_response.status_code == 200
        data = modules_response.json()
        
        # Even if sales data exists, COO should not have access
        assert data["modules"]["sales"] == False
        assert data["modules"]["incentives"] == False
        print("✅ COO modules are permission-based, not data-driven")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
