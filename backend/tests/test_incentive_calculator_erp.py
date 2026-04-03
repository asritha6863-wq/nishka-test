"""
Test Incentive Calculator and ERP Integration APIs
Tests for P1 Incentive Auto-Calculator UI with manual sales entry,
incentive calculation based on configurable slabs, and JewelStep ERP integration config.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestSalesEntriesAPI:
    """Sales Entries CRUD and calculation tests"""
    
    def test_get_sales_entries_list(self):
        """GET /api/sales-entries returns entries list"""
        response = requests.get(f"{BASE_URL}/api/sales-entries")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "entries" in data, "Response should have 'entries' key"
        assert "total" in data, "Response should have 'total' key"
        print(f"PASS: GET /api/sales-entries returns {data['total']} entries")
    
    def test_create_sales_entry(self):
        """POST /api/sales-entries creates entry with totals computed"""
        # First, clean up any existing test entry
        existing = requests.get(f"{BASE_URL}/api/sales-entries?employee_id=TEST_001&month=1&year=2026")
        if existing.status_code == 200:
            data = existing.json()
            for entry in data.get("entries", []):
                if entry.get("employee_id") == "TEST_001":
                    requests.delete(f"{BASE_URL}/api/sales-entries/{entry['entry_id']}?deleted_by=superadmin")
        
        payload = {
            "employee_id": "TEST_001",
            "branch_id": "mussafah",
            "period_month": 1,
            "period_year": 2026,
            "source": "manual",
            "gold": {
                "num_bills": 5,
                "gross_weight_gm": 100.5,
                "net_weight_gm": 95.0,
                "total_amount": 50000,
                "making_charge": 2500,
                "gross_profit": 5000
            },
            "diamond": {
                "num_bills": 3,
                "gross_weight_gm": 0,
                "net_weight_gm": 0,
                "total_amount": 30000,
                "making_charge": 0,
                "gross_profit": 6000
            },
            "target_amount": 100000,
            "notes": "Test entry for incentive calculation"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/sales-entries?created_by=superadmin",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "entry" in data, "Response should have 'entry' key"
        entry = data["entry"]
        
        # Verify totals are computed
        assert "total_bills" in entry, "Entry should have computed total_bills"
        assert "total_sales" in entry, "Entry should have computed total_sales"
        assert entry["total_bills"] == 8, f"Expected 8 total bills, got {entry['total_bills']}"
        assert entry["total_sales"] == 80000, f"Expected 80000 total sales, got {entry['total_sales']}"
        
        # Store entry_id for cleanup
        self.__class__.test_entry_id = entry["entry_id"]
        print(f"PASS: POST /api/sales-entries created entry {entry['entry_id']} with computed totals")
    
    def test_get_sales_entry_by_id(self):
        """GET /api/sales-entries/{entry_id} returns specific entry"""
        entry_id = getattr(self.__class__, 'test_entry_id', None)
        if not entry_id:
            pytest.skip("No test entry created")
        
        response = requests.get(f"{BASE_URL}/api/sales-entries/{entry_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "entry" in data, "Response should have 'entry' key"
        assert data["entry"]["entry_id"] == entry_id
        print(f"PASS: GET /api/sales-entries/{entry_id} returns correct entry")
    
    def test_quick_calculate_incentive(self):
        """POST /api/sales-entries/quick-calculate returns incentive breakdown"""
        params = {
            "branch_id": "mussafah",
            "gold_net_weight_gm": 95.0,
            "diamond_sale_value": 30000,
            "precious_sale_value": 0,
            "uncut_sale_value": 0,
            "platinum_sale_value": 0,
            "silver_sale_value": 0,
            "num_bills": 8,
            "total_sales": 80000,
            "gross_profit": 11000,
            "target_amount": 100000
        }
        
        response = requests.post(f"{BASE_URL}/api/sales-entries/quick-calculate", params=params)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "target_achievement_pct" in data, "Response should have target_achievement_pct"
        assert "breakdown" in data, "Response should have breakdown"
        assert "total_incentive_aed" in data, "Response should have total_incentive_aed"
        assert "matched_slab_range" in data, "Response should have matched_slab_range"
        
        # Verify calculation (80% achievement)
        assert data["target_achievement_pct"] == 80.0, f"Expected 80% achievement, got {data['target_achievement_pct']}"
        
        print(f"PASS: POST /api/sales-entries/quick-calculate returns breakdown with {data['total_incentive_aed']} AED incentive")
    
    def test_calculate_incentive_for_entry(self):
        """POST /api/sales-entries/{entry_id}/calculate computes and saves incentive"""
        entry_id = getattr(self.__class__, 'test_entry_id', None)
        if not entry_id:
            pytest.skip("No test entry created")
        
        response = requests.post(f"{BASE_URL}/api/sales-entries/{entry_id}/calculate")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert "breakdown" in data, "Response should have breakdown"
        assert "total_incentive_aed" in data, "Response should have total_incentive_aed"
        assert "setting_used" in data, "Response should have setting_used"
        
        print(f"PASS: POST /api/sales-entries/{entry_id}/calculate computed {data['total_incentive_aed']} AED")
    
    def test_update_sales_entry(self):
        """PUT /api/sales-entries/{entry_id} updates entry"""
        entry_id = getattr(self.__class__, 'test_entry_id', None)
        if not entry_id:
            pytest.skip("No test entry created")
        
        payload = {
            "gold": {
                "num_bills": 10,
                "gross_weight_gm": 200,
                "net_weight_gm": 190,
                "total_amount": 100000,
                "making_charge": 5000,
                "gross_profit": 10000
            },
            "notes": "Updated test entry"
        }
        
        response = requests.put(
            f"{BASE_URL}/api/sales-entries/{entry_id}?updated_by=superadmin",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["entry"]["notes"] == "Updated test entry"
        print(f"PASS: PUT /api/sales-entries/{entry_id} updated entry")
    
    def test_delete_sales_entry(self):
        """DELETE /api/sales-entries/{entry_id} removes entry"""
        entry_id = getattr(self.__class__, 'test_entry_id', None)
        if not entry_id:
            pytest.skip("No test entry created")
        
        response = requests.delete(f"{BASE_URL}/api/sales-entries/{entry_id}?deleted_by=superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Verify deletion
        get_response = requests.get(f"{BASE_URL}/api/sales-entries/{entry_id}")
        assert get_response.status_code == 404, "Entry should be deleted"
        print(f"PASS: DELETE /api/sales-entries/{entry_id} removed entry")
    
    def test_duplicate_entry_prevention(self):
        """POST /api/sales-entries returns 409 for duplicate employee/branch/month/year"""
        # Create first entry
        payload = {
            "employee_id": "TEST_DUP",
            "branch_id": "karama",
            "period_month": 2,
            "period_year": 2026,
            "source": "manual",
            "gold": {"num_bills": 1, "total_amount": 1000}
        }
        
        response1 = requests.post(f"{BASE_URL}/api/sales-entries?created_by=superadmin", json=payload)
        assert response1.status_code == 200, f"First entry should succeed: {response1.text}"
        entry_id = response1.json()["entry"]["entry_id"]
        
        # Try to create duplicate
        response2 = requests.post(f"{BASE_URL}/api/sales-entries?created_by=superadmin", json=payload)
        assert response2.status_code == 409, f"Duplicate should return 409, got {response2.status_code}"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/sales-entries/{entry_id}?deleted_by=superadmin")
        print("PASS: Duplicate entry prevention works (409 Conflict)")


class TestERPIntegrationAPI:
    """ERP Integration config and connection tests"""
    
    def test_get_erp_config_list(self):
        """GET /api/erp/config returns configs list"""
        response = requests.get(f"{BASE_URL}/api/erp/config")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "configs" in data, "Response should have 'configs' key"
        print(f"PASS: GET /api/erp/config returns {len(data['configs'])} configs")
    
    def test_create_erp_config(self):
        """POST /api/erp/config saves new config"""
        payload = {
            "erp_name": "jewelstep",
            "base_url": "https://test-api.jewelstep.com",
            "auth_method": "api_token",
            "api_token": "TEST_TOKEN_12345",
            "is_active": True
        }
        
        response = requests.post(
            f"{BASE_URL}/api/erp/config?created_by=superadmin",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "config" in data, "Response should have 'config' key"
        config = data["config"]
        
        assert config["base_url"] == "https://test-api.jewelstep.com"
        assert config["auth_method"] == "api_token"
        assert config["is_active"] == True
        
        self.__class__.test_config_id = config["config_id"]
        print(f"PASS: POST /api/erp/config created config {config['config_id']}")
    
    def test_update_erp_config(self):
        """PUT /api/erp/config/{config_id} updates config"""
        config_id = getattr(self.__class__, 'test_config_id', None)
        if not config_id:
            pytest.skip("No test config created")
        
        payload = {
            "base_url": "https://updated-api.jewelstep.com"
        }
        
        response = requests.put(
            f"{BASE_URL}/api/erp/config/{config_id}?updated_by=superadmin",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["config"]["base_url"] == "https://updated-api.jewelstep.com"
        print(f"PASS: PUT /api/erp/config/{config_id} updated config")
    
    def test_test_erp_connection(self):
        """POST /api/erp/test-connection tests connection (expected to fail with test URL)"""
        config_id = getattr(self.__class__, 'test_config_id', None)
        if not config_id:
            pytest.skip("No test config created")
        
        response = requests.post(f"{BASE_URL}/api/erp/test-connection?config_id={config_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Connection will fail since it's a test URL, but API should return proper response
        assert "status" in data, "Response should have 'status' key"
        assert data["status"] in ["connected", "error"], f"Status should be 'connected' or 'error', got {data['status']}"
        print(f"PASS: POST /api/erp/test-connection returned status: {data['status']}")
    
    def test_get_sync_log(self):
        """GET /api/erp/sync-log returns sync history"""
        response = requests.get(f"{BASE_URL}/api/erp/sync-log")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "logs" in data, "Response should have 'logs' key"
        print(f"PASS: GET /api/erp/sync-log returns {len(data['logs'])} logs")
    
    def test_delete_erp_config(self):
        """DELETE /api/erp/config/{config_id} removes config"""
        config_id = getattr(self.__class__, 'test_config_id', None)
        if not config_id:
            pytest.skip("No test config created")
        
        response = requests.delete(f"{BASE_URL}/api/erp/config/{config_id}?deleted_by=superadmin")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"PASS: DELETE /api/erp/config/{config_id} removed config")


class TestIncentiveSettingsIntegration:
    """Test incentive settings used by calculator"""
    
    def test_get_incentive_settings(self):
        """GET /api/incentive-settings returns settings list"""
        response = requests.get(f"{BASE_URL}/api/incentive-settings")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "settings" in data, "Response should have 'settings' key"
        print(f"PASS: GET /api/incentive-settings returns {data['count']} settings")
    
    def test_get_incentive_for_branch(self):
        """GET /api/incentive-settings/for-branch/{branch_id} returns applicable setting"""
        response = requests.get(f"{BASE_URL}/api/incentive-settings/for-branch/mussafah")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "setting" in data, "Response should have 'setting' key"
        setting = data["setting"]
        
        # Verify setting structure
        assert "target_slabs" in setting, "Setting should have target_slabs"
        assert "category_config" in setting, "Setting should have category_config"
        assert len(setting["target_slabs"]) > 0, "Should have at least one target slab"
        
        print(f"PASS: GET /api/incentive-settings/for-branch/mussafah returns '{setting.get('name', 'Default')}'")


class TestSupportingAPIs:
    """Test supporting APIs needed by calculator UI"""
    
    def test_get_users(self):
        """GET /api/users returns users for employee dropdown"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        users = response.json()
        assert isinstance(users, list), "Response should be a list"
        assert len(users) > 0, "Should have at least one user"
        print(f"PASS: GET /api/users returns {len(users)} users")
    
    def test_get_branches(self):
        """GET /api/branches returns branches for dropdown"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        branches = response.json()
        assert isinstance(branches, list), "Response should be a list"
        assert len(branches) > 0, "Should have at least one branch"
        print(f"PASS: GET /api/branches returns {len(branches)} branches")
    
    def test_portal_login(self):
        """POST /api/login with superadmin credentials"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "superadmin", "password": "1"}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "user" in data, "Response should have 'user' key"
        assert data["user"]["is_admin"] == True, "SuperAdmin should have is_admin=True"
        print("PASS: POST /api/login with superadmin credentials works")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
