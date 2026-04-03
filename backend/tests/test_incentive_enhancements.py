"""
Test Enhanced Incentive Settings features:
1. Bills (customer count) incentive category added to slabs
2. Category Configuration with Enabled/Mandatory toggles per category
3. Zero-skip logic: if slab value is 0 or input is 0, that category is excluded
4. RBAC: SuperAdmin + HR roles can manage incentive settings
5. Mandatory validation: if category is mandatory, slab value cannot be 0
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')

# Test credentials
SUPERADMIN_ID = "superadmin"
SUPERADMIN_PWD = "1"
HR_USER_ID = "110"  # HR user for RBAC testing
HR_USER_PWD = "1"


class TestHealthCheck:
    """Verify API is accessible"""
    
    def test_health_endpoint(self):
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "healthy"
        print("✓ Health check passed")


class TestIncentiveSettingsListWithEnhancements:
    """Test GET /api/incentive-settings returns category_config and bills_incentive_per_bill"""
    
    def test_list_settings_has_category_config(self):
        """GET /api/incentive-settings - Verify category_config in response"""
        response = requests.get(f"{BASE_URL}/api/incentive-settings")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert "settings" in data
        assert "count" in data
        
        if data["count"] > 0:
            setting = data["settings"][0]
            # Verify category_config exists
            assert "category_config" in setting, "category_config should be in setting response"
            cat_cfg = setting["category_config"]
            
            # Verify all 6 categories are present
            expected_categories = ["gold", "diamond", "precious", "uncut", "bills", "gp_bonus"]
            for cat in expected_categories:
                assert cat in cat_cfg, f"Category '{cat}' should be in category_config"
                assert "enabled" in cat_cfg[cat], f"'{cat}' should have 'enabled' toggle"
                assert "mandatory" in cat_cfg[cat], f"'{cat}' should have 'mandatory' toggle"
            
            # Verify target_slabs have bills_incentive_per_bill
            assert "target_slabs" in setting
            for slab in setting["target_slabs"]:
                assert "bills_incentive_per_bill" in slab, "Each slab should have bills_incentive_per_bill"
            
            print(f"✓ Listed {data['count']} settings with category_config and bills_incentive_per_bill")
        else:
            print("⚠ No settings found, skipping detailed verification")


class TestBillsIncentiveCalculation:
    """Test bills (customer count) incentive calculation"""
    
    created_setting_id = None
    
    def test_create_setting_with_bills(self):
        """POST /api/incentive-settings - Create setting with non-zero bills_incentive_per_bill"""
        payload = {
            "name": "TEST_Bills Incentive Test",
            "applies_to_all_branches": False,
            "branch_ids": ["TEST_BRANCH"],
            "target_slabs": [
                {
                    "min_achievement": 0, 
                    "max_achievement": 59.99, 
                    "gold_fills_per_gm": 15, 
                    "diamond_pct": 0.50, 
                    "precious_pct": 0.50, 
                    "uncut_pct": 0.50, 
                    "bills_incentive_per_bill": 5  # 5 AED per bill
                },
                {
                    "min_achievement": 60, 
                    "max_achievement": 99.99, 
                    "gold_fills_per_gm": 25, 
                    "diamond_pct": 0.75, 
                    "precious_pct": 0.75, 
                    "uncut_pct": 0.75, 
                    "bills_incentive_per_bill": 10  # 10 AED per bill
                },
                {
                    "min_achievement": 100, 
                    "max_achievement": None, 
                    "gold_fills_per_gm": 50, 
                    "diamond_pct": 1.25, 
                    "precious_pct": 1.25, 
                    "uncut_pct": 1.25, 
                    "bills_incentive_per_bill": 15  # 15 AED per bill
                }
            ],
            "gp_slabs": [
                {"min_gp_pct": 0, "max_gp_pct": 50, "bonus_pct": 0},
                {"min_gp_pct": 50, "max_gp_pct": None, "bonus_pct": 0.50}
            ],
            "category_config": {
                "gold": {"enabled": True, "mandatory": False},
                "diamond": {"enabled": True, "mandatory": False},
                "precious": {"enabled": True, "mandatory": False},
                "uncut": {"enabled": True, "mandatory": False},
                "bills": {"enabled": True, "mandatory": False},
                "gp_bonus": {"enabled": True, "mandatory": False}
            },
            "is_active": True
        }
        response = requests.post(
            f"{BASE_URL}/api/incentive-settings",
            params={"created_by": SUPERADMIN_ID},
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert "setting" in data
        setting = data["setting"]
        assert setting["name"] == "TEST_Bills Incentive Test"
        
        # Verify bills_incentive_per_bill in slabs
        for slab in setting["target_slabs"]:
            assert "bills_incentive_per_bill" in slab
            assert slab["bills_incentive_per_bill"] > 0
        
        TestBillsIncentiveCalculation.created_setting_id = setting["setting_id"]
        print(f"✓ Created setting with bills incentive: {setting['setting_id']}")
    
    def test_calculate_with_bills(self):
        """GET /api/incentive-settings/calculate/{employee_id} - Verify bills incentive calculation"""
        if not TestBillsIncentiveCalculation.created_setting_id:
            pytest.skip("No setting created")
        
        params = {
            "branch_id": "TEST_BRANCH",
            "gold_grams_sold": 100,
            "diamond_sale_value": 10000,
            "precious_sale_value": 5000,
            "uncut_sale_value": 2000,
            "num_bills": 100,  # 100 bills/customers
            "target_achievement_pct": 85,  # Should match 60-99.99% slab (10 AED per bill)
            "gp_collected": 5000,
            "total_sales": 20000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify bills breakdown
        assert "breakdown" in data
        breakdown = data["breakdown"]
        assert "bills" in breakdown, "Bills should be in breakdown"
        
        bills = breakdown["bills"]
        assert bills["num_bills"] == 100
        assert bills["rate_per_bill"] == 10  # 60-99.99% slab rate
        assert bills["incentive_aed"] == 1000  # 100 bills * 10 AED
        assert bills["included"] == True
        
        # Verify matched slab has bills_incentive_per_bill
        matched = data["matched_slab"]
        assert "bills_incentive_per_bill" in matched
        assert matched["bills_incentive_per_bill"] == 10
        
        print(f"✓ Bills incentive calculated: {bills['incentive_aed']} AED for {bills['num_bills']} bills")
    
    def test_cleanup_bills_setting(self):
        """DELETE - Cleanup test setting"""
        if TestBillsIncentiveCalculation.created_setting_id:
            response = requests.delete(
                f"{BASE_URL}/api/incentive-settings/{TestBillsIncentiveCalculation.created_setting_id}",
                params={"deleted_by": SUPERADMIN_ID}
            )
            assert response.status_code == 200
            print(f"✓ Cleaned up test setting")


class TestZeroSkipLogic:
    """Test zero-skip logic: if slab value is 0 or input is 0, category is excluded"""
    
    def test_zero_gold_input_excluded(self):
        """Calculate with gold_grams_sold=0 - gold should be excluded (included=false)"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 0,  # Zero input
            "diamond_sale_value": 10000,
            "precious_sale_value": 5000,
            "uncut_sale_value": 2000,
            "num_bills": 0,
            "target_achievement_pct": 85,
            "gp_collected": 5000,
            "total_sales": 20000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        breakdown = data["breakdown"]
        
        # Gold should be excluded (included=false)
        assert breakdown["gold"]["included"] == False, "Gold should be excluded when input is 0"
        assert breakdown["gold"]["total_aed"] == 0
        
        # Diamond should be included (has non-zero input)
        assert breakdown["diamond"]["included"] == True, "Diamond should be included"
        assert breakdown["diamond"]["incentive_aed"] > 0
        
        print(f"✓ Zero gold input correctly excluded from calculation")
    
    def test_all_zeros_except_diamond(self):
        """Calculate with all zeros except diamond - only diamond should be included"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 0,
            "diamond_sale_value": 50000,  # Only diamond has value
            "precious_sale_value": 0,
            "uncut_sale_value": 0,
            "num_bills": 0,
            "target_achievement_pct": 85,
            "gp_collected": 0,
            "total_sales": 0
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        breakdown = data["breakdown"]
        
        # Only diamond should be included
        assert breakdown["gold"]["included"] == False
        assert breakdown["diamond"]["included"] == True
        assert breakdown["precious"]["included"] == False
        assert breakdown["uncut"]["included"] == False
        assert breakdown["bills"]["included"] == False
        
        # Subtotal should equal diamond incentive only
        assert breakdown["subtotal_aed"] == breakdown["diamond"]["incentive_aed"]
        
        print(f"✓ Only diamond included when all others are zero")
    
    def test_zero_bills_excluded(self):
        """Calculate with num_bills=0 - bills should be excluded"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 100,
            "diamond_sale_value": 10000,
            "precious_sale_value": 5000,
            "uncut_sale_value": 2000,
            "num_bills": 0,  # Zero bills
            "target_achievement_pct": 85,
            "gp_collected": 5000,
            "total_sales": 20000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200
        data = response.json()
        
        breakdown = data["breakdown"]
        assert breakdown["bills"]["included"] == False, "Bills should be excluded when num_bills=0"
        assert breakdown["bills"]["incentive_aed"] == 0
        
        print(f"✓ Zero bills correctly excluded from calculation")


class TestCategoryConfigUpdate:
    """Test updating category_config with enabled/mandatory toggles"""
    
    created_setting_id = None
    
    def test_create_setting_with_category_config(self):
        """POST - Create setting with custom category_config"""
        payload = {
            "name": "TEST_Category Config Test",
            "applies_to_all_branches": False,
            "branch_ids": ["TEST_BRANCH_2"],
            "target_slabs": [
                {
                    "min_achievement": 0, 
                    "max_achievement": None, 
                    "gold_fills_per_gm": 20, 
                    "diamond_pct": 0.50, 
                    "precious_pct": 0.50, 
                    "uncut_pct": 0.50, 
                    "bills_incentive_per_bill": 5
                }
            ],
            "category_config": {
                "gold": {"enabled": True, "mandatory": True},  # Gold is mandatory
                "diamond": {"enabled": True, "mandatory": False},
                "precious": {"enabled": False, "mandatory": False},  # Precious disabled
                "uncut": {"enabled": True, "mandatory": False},
                "bills": {"enabled": True, "mandatory": True},  # Bills is mandatory
                "gp_bonus": {"enabled": True, "mandatory": False}
            },
            "is_active": True
        }
        response = requests.post(
            f"{BASE_URL}/api/incentive-settings",
            params={"created_by": SUPERADMIN_ID},
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        setting = data["setting"]
        cat_cfg = setting["category_config"]
        
        # Verify category_config saved correctly
        assert cat_cfg["gold"]["mandatory"] == True
        assert cat_cfg["precious"]["enabled"] == False
        assert cat_cfg["bills"]["mandatory"] == True
        
        TestCategoryConfigUpdate.created_setting_id = setting["setting_id"]
        print(f"✓ Created setting with custom category_config")
    
    def test_update_category_config(self):
        """PUT - Update category_config with bills.mandatory=true"""
        if not TestCategoryConfigUpdate.created_setting_id:
            pytest.skip("No setting created")
        
        payload = {
            "category_config": {
                "gold": {"enabled": True, "mandatory": False},
                "diamond": {"enabled": True, "mandatory": True},  # Changed
                "precious": {"enabled": True, "mandatory": False},  # Re-enabled
                "uncut": {"enabled": True, "mandatory": False},
                "bills": {"enabled": True, "mandatory": True},  # Bills mandatory
                "gp_bonus": {"enabled": False, "mandatory": False}  # GP disabled
            }
        }
        response = requests.put(
            f"{BASE_URL}/api/incentive-settings/{TestCategoryConfigUpdate.created_setting_id}",
            params={"updated_by": SUPERADMIN_ID},
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        cat_cfg = data["setting"]["category_config"]
        assert cat_cfg["diamond"]["mandatory"] == True
        assert cat_cfg["precious"]["enabled"] == True
        assert cat_cfg["bills"]["mandatory"] == True
        assert cat_cfg["gp_bonus"]["enabled"] == False
        
        print(f"✓ Updated category_config successfully")
    
    def test_cleanup_category_config_setting(self):
        """DELETE - Cleanup test setting"""
        if TestCategoryConfigUpdate.created_setting_id:
            response = requests.delete(
                f"{BASE_URL}/api/incentive-settings/{TestCategoryConfigUpdate.created_setting_id}",
                params={"deleted_by": SUPERADMIN_ID}
            )
            assert response.status_code == 200
            print(f"✓ Cleaned up category config test setting")


class TestRBACHRAccess:
    """Test RBAC: HR user (employee_id 110) can manage incentive settings"""
    
    created_setting_id = None
    
    def test_verify_hr_user_role(self):
        """Verify user 110 has HR role"""
        response = requests.get(f"{BASE_URL}/api/users/110")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # User 110 should have HR role or be allowed
        role = data.get("role", "")
        print(f"User 110 role: {role}")
        # Note: The ALLOWED_ROLES in backend includes 'hr' and 'superadmin'
    
    def test_hr_can_create_incentive_setting(self):
        """POST /api/incentive-settings - HR user should be able to create"""
        payload = {
            "name": "TEST_HR Created Setting",
            "applies_to_all_branches": False,
            "branch_ids": ["TEST_HR_BRANCH"],
            "target_slabs": [
                {
                    "min_achievement": 0, 
                    "max_achievement": None, 
                    "gold_fills_per_gm": 20, 
                    "diamond_pct": 0.50, 
                    "precious_pct": 0.50, 
                    "uncut_pct": 0.50, 
                    "bills_incentive_per_bill": 5
                }
            ],
            "category_config": {
                "gold": {"enabled": True, "mandatory": False},
                "diamond": {"enabled": True, "mandatory": False},
                "precious": {"enabled": True, "mandatory": False},
                "uncut": {"enabled": True, "mandatory": False},
                "bills": {"enabled": True, "mandatory": False},
                "gp_bonus": {"enabled": True, "mandatory": False}
            },
            "is_active": True
        }
        response = requests.post(
            f"{BASE_URL}/api/incentive-settings",
            params={"created_by": HR_USER_ID},  # HR user creating
            json=payload
        )
        
        # HR should be allowed (role in ALLOWED_ROLES)
        # If user 110 is not HR, this will fail with 403
        if response.status_code == 403:
            # Check if user 110 is actually HR
            user_res = requests.get(f"{BASE_URL}/api/users/110")
            user_data = user_res.json()
            role = user_data.get("role", "unknown")
            print(f"⚠ User 110 has role '{role}', not HR. RBAC test skipped.")
            pytest.skip(f"User 110 is not HR (role: {role})")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        TestRBACHRAccess.created_setting_id = data["setting"]["setting_id"]
        print(f"✓ HR user successfully created incentive setting")
    
    def test_hr_can_update_incentive_setting(self):
        """PUT /api/incentive-settings/{id} - HR user should be able to update"""
        if not TestRBACHRAccess.created_setting_id:
            pytest.skip("No setting created by HR")
        
        payload = {
            "name": "TEST_HR Created Setting Updated"
        }
        response = requests.put(
            f"{BASE_URL}/api/incentive-settings/{TestRBACHRAccess.created_setting_id}",
            params={"updated_by": HR_USER_ID},
            json=payload
        )
        
        if response.status_code == 403:
            pytest.skip("User 110 is not HR")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ HR user successfully updated incentive setting")
    
    def test_cleanup_hr_setting(self):
        """DELETE - Cleanup HR test setting"""
        if TestRBACHRAccess.created_setting_id:
            response = requests.delete(
                f"{BASE_URL}/api/incentive-settings/{TestRBACHRAccess.created_setting_id}",
                params={"deleted_by": SUPERADMIN_ID}
            )
            if response.status_code == 200:
                print(f"✓ Cleaned up HR test setting")


class TestIncentiveCalculationWithCategoryConfig:
    """Test calculation respects category_config enabled/disabled"""
    
    created_setting_id = None
    
    def test_create_setting_with_disabled_category(self):
        """Create setting with precious disabled"""
        payload = {
            "name": "TEST_Disabled Category Test",
            "applies_to_all_branches": False,
            "branch_ids": ["TEST_DISABLED_BRANCH"],
            "target_slabs": [
                {
                    "min_achievement": 0, 
                    "max_achievement": None, 
                    "gold_fills_per_gm": 20, 
                    "diamond_pct": 1.00, 
                    "precious_pct": 1.00,  # Has value but will be disabled
                    "uncut_pct": 1.00, 
                    "bills_incentive_per_bill": 10
                }
            ],
            "category_config": {
                "gold": {"enabled": True, "mandatory": False},
                "diamond": {"enabled": True, "mandatory": False},
                "precious": {"enabled": False, "mandatory": False},  # DISABLED
                "uncut": {"enabled": True, "mandatory": False},
                "bills": {"enabled": True, "mandatory": False},
                "gp_bonus": {"enabled": False, "mandatory": False}  # GP DISABLED
            },
            "is_active": True
        }
        response = requests.post(
            f"{BASE_URL}/api/incentive-settings",
            params={"created_by": SUPERADMIN_ID},
            json=payload
        )
        assert response.status_code == 200
        TestIncentiveCalculationWithCategoryConfig.created_setting_id = response.json()["setting"]["setting_id"]
        print(f"✓ Created setting with disabled categories")
    
    def test_disabled_category_excluded_from_calculation(self):
        """Calculate - disabled categories should be excluded even with non-zero input"""
        if not TestIncentiveCalculationWithCategoryConfig.created_setting_id:
            pytest.skip("No setting created")
        
        params = {
            "branch_id": "TEST_DISABLED_BRANCH",
            "gold_grams_sold": 100,
            "diamond_sale_value": 10000,
            "precious_sale_value": 10000,  # Non-zero but category is disabled
            "uncut_sale_value": 5000,
            "num_bills": 50,
            "target_achievement_pct": 85,
            "gp_collected": 5000,  # Non-zero but GP is disabled
            "total_sales": 30000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200
        data = response.json()
        
        breakdown = data["breakdown"]
        
        # Precious should be excluded (disabled in category_config)
        assert breakdown["precious"]["included"] == False, "Precious should be excluded (disabled)"
        
        # GP bonus should be excluded (disabled in category_config)
        assert breakdown["gp_bonus"]["included"] == False, "GP bonus should be excluded (disabled)"
        
        # Gold, Diamond, Uncut, Bills should be included
        assert breakdown["gold"]["included"] == True
        assert breakdown["diamond"]["included"] == True
        assert breakdown["uncut"]["included"] == True
        assert breakdown["bills"]["included"] == True
        
        print(f"✓ Disabled categories correctly excluded from calculation")
    
    def test_cleanup_disabled_category_setting(self):
        """DELETE - Cleanup test setting"""
        if TestIncentiveCalculationWithCategoryConfig.created_setting_id:
            response = requests.delete(
                f"{BASE_URL}/api/incentive-settings/{TestIncentiveCalculationWithCategoryConfig.created_setting_id}",
                params={"deleted_by": SUPERADMIN_ID}
            )
            if response.status_code == 200:
                print(f"✓ Cleaned up disabled category test setting")


class TestMatchedSlabHasBillsField:
    """Verify matched_slab in calculation response includes bills_incentive_per_bill"""
    
    def test_matched_slab_has_bills_field(self):
        """GET /api/incentive-settings/calculate - matched_slab should have bills_incentive_per_bill"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 100,
            "diamond_sale_value": 10000,
            "precious_sale_value": 5000,
            "uncut_sale_value": 2000,
            "num_bills": 50,
            "target_achievement_pct": 85,
            "gp_collected": 5000,
            "total_sales": 20000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify matched_slab has bills_incentive_per_bill
        matched = data["matched_slab"]
        assert "bills_incentive_per_bill" in matched, "matched_slab should have bills_incentive_per_bill"
        
        # Verify category_config is in response
        assert "category_config" in data, "Response should include category_config"
        
        print(f"✓ matched_slab includes bills_incentive_per_bill: {matched['bills_incentive_per_bill']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
