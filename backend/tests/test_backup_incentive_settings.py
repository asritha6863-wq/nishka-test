"""
Test Database Backup and Incentive Settings features.
- Database Backup: SuperAdmin-only export of MongoDB collections as ZIP/JSON
- Incentive Settings: Configurable slab-based incentive structure for jewellery sales
"""
import pytest
import requests
import os
import json
import zipfile
import io

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')

# Test credentials
SUPERADMIN_ID = "superadmin"
SUPERADMIN_PWD = "1"
STANDARD_USER_ID = "110"
STANDARD_USER_PWD = "1"


class TestHealthCheck:
    """Verify API is accessible"""
    
    def test_health_endpoint(self):
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "healthy"
        print("✓ Health check passed")


class TestDatabaseBackup:
    """Database Backup endpoints - SuperAdmin only"""
    
    def test_list_collections_superadmin(self):
        """GET /api/backup/collections - SuperAdmin should get collection list"""
        response = requests.get(
            f"{BASE_URL}/api/backup/collections",
            params={"requested_by": SUPERADMIN_ID}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "collections" in data
        assert "total_collections" in data
        assert "total_documents" in data
        assert isinstance(data["collections"], list)
        assert data["total_collections"] > 0
        
        # Verify each collection has name and document_count
        for col in data["collections"]:
            assert "name" in col
            assert "document_count" in col
            assert isinstance(col["document_count"], int)
        
        print(f"✓ SuperAdmin can list {data['total_collections']} collections with {data['total_documents']} total documents")
    
    def test_list_collections_non_superadmin_forbidden(self):
        """GET /api/backup/collections - Non-superadmin should get 403"""
        response = requests.get(
            f"{BASE_URL}/api/backup/collections",
            params={"requested_by": STANDARD_USER_ID}
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}: {response.text}"
        data = response.json()
        assert "SuperAdmin" in data.get("detail", "")
        print("✓ Non-superadmin correctly denied access (403)")
    
    def test_export_single_collection_json(self):
        """GET /api/backup/export-single/{collection} - Export single collection as JSON"""
        response = requests.get(
            f"{BASE_URL}/api/backup/export-single/branches",
            params={"requested_by": SUPERADMIN_ID}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Verify it's a JSON file download
        content_type = response.headers.get("content-type", "")
        assert "application/json" in content_type
        
        # Verify Content-Disposition header
        content_disp = response.headers.get("content-disposition", "")
        assert "attachment" in content_disp
        assert "branches_" in content_disp
        assert ".json" in content_disp
        
        # Verify content is valid JSON array
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Single collection export returned {len(data)} documents as JSON")
    
    def test_export_single_collection_non_superadmin_forbidden(self):
        """GET /api/backup/export-single/{collection} - Non-superadmin should get 403"""
        response = requests.get(
            f"{BASE_URL}/api/backup/export-single/branches",
            params={"requested_by": STANDARD_USER_ID}
        )
        assert response.status_code == 403
        print("✓ Non-superadmin correctly denied single collection export (403)")
    
    def test_export_zip_specific_collections(self):
        """GET /api/backup/export - Export specific collections as ZIP"""
        response = requests.get(
            f"{BASE_URL}/api/backup/export",
            params={"requested_by": SUPERADMIN_ID, "collections": "branches"}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Verify it's a ZIP file
        content_type = response.headers.get("content-type", "")
        assert "application/zip" in content_type
        
        # Verify Content-Disposition header
        content_disp = response.headers.get("content-disposition", "")
        assert "attachment" in content_disp
        assert "nishka_backup_" in content_disp
        assert ".zip" in content_disp
        
        # Verify ZIP content
        zip_buffer = io.BytesIO(response.content)
        with zipfile.ZipFile(zip_buffer, 'r') as zf:
            file_list = zf.namelist()
            assert "branches.json" in file_list
            assert "_manifest.json" in file_list
            
            # Verify manifest
            manifest = json.loads(zf.read("_manifest.json"))
            assert "export_date" in manifest
            assert "requested_by" in manifest
            assert manifest["requested_by"] == SUPERADMIN_ID
            assert "collections_exported" in manifest
        
        print(f"✓ ZIP export contains {len(file_list)} files including manifest")
    
    def test_export_zip_non_superadmin_forbidden(self):
        """GET /api/backup/export - Non-superadmin should get 403"""
        response = requests.get(
            f"{BASE_URL}/api/backup/export",
            params={"requested_by": STANDARD_USER_ID, "collections": "branches"}
        )
        assert response.status_code == 403
        print("✓ Non-superadmin correctly denied ZIP export (403)")
    
    def test_export_invalid_collection(self):
        """GET /api/backup/export - Invalid collection name should return 400"""
        response = requests.get(
            f"{BASE_URL}/api/backup/export",
            params={"requested_by": SUPERADMIN_ID, "collections": "nonexistent_collection_xyz"}
        )
        assert response.status_code == 400
        data = response.json()
        assert "Unknown collections" in data.get("detail", "")
        print("✓ Invalid collection name correctly returns 400")
    
    def test_export_single_invalid_collection(self):
        """GET /api/backup/export-single/{collection} - Invalid collection should return 404"""
        response = requests.get(
            f"{BASE_URL}/api/backup/export-single/nonexistent_collection_xyz",
            params={"requested_by": SUPERADMIN_ID}
        )
        assert response.status_code == 404
        print("✓ Invalid single collection correctly returns 404")


class TestIncentiveSettings:
    """Incentive Settings CRUD and calculation endpoints"""
    
    def test_list_incentive_settings(self):
        """GET /api/incentive-settings - List all incentive settings"""
        response = requests.get(f"{BASE_URL}/api/incentive-settings")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert "settings" in data
        assert "count" in data
        assert isinstance(data["settings"], list)
        print(f"✓ Listed {data['count']} incentive settings")
    
    def test_get_incentive_for_branch(self):
        """GET /api/incentive-settings/for-branch/{branch_id} - Get applicable setting for branch"""
        response = requests.get(f"{BASE_URL}/api/incentive-settings/for-branch/Al%20Barsha")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert "setting" in data
        setting = data["setting"]
        
        # Verify setting structure
        assert "name" in setting
        assert "target_slabs" in setting
        assert isinstance(setting["target_slabs"], list)
        assert len(setting["target_slabs"]) > 0
        
        # Verify target slab structure
        slab = setting["target_slabs"][0]
        assert "min_achievement" in slab
        assert "gold_fills_per_gm" in slab
        assert "diamond_pct" in slab
        assert "precious_pct" in slab
        assert "uncut_pct" in slab
        
        print(f"✓ Got incentive setting '{setting['name']}' for Al Barsha with {len(setting['target_slabs'])} target slabs")
    
    def test_calculate_employee_incentive(self):
        """GET /api/incentive-settings/calculate/{employee_id} - Calculate incentive"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 500,
            "diamond_sale_value": 50000,
            "precious_sale_value": 20000,
            "uncut_sale_value": 10000,
            "target_achievement_pct": 85,
            "gp_collected": 15000,
            "total_sales": 80000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert data["employee_id"] == "110"
        assert data["branch_id"] == "Al Barsha"
        assert "setting_used" in data
        assert "target_achievement_pct" in data
        assert "matched_slab" in data
        assert "breakdown" in data
        assert "total_incentive_aed" in data
        
        # Verify breakdown structure
        breakdown = data["breakdown"]
        assert "gold" in breakdown
        assert "diamond" in breakdown
        assert "precious" in breakdown
        assert "uncut" in breakdown
        assert "subtotal_aed" in breakdown
        assert "gp_bonus" in breakdown
        
        # Verify gold breakdown
        gold = breakdown["gold"]
        assert gold["grams_sold"] == 500
        assert "fills_per_gm" in gold
        assert "total_fils" in gold
        assert "total_aed" in gold
        
        # Verify GP bonus breakdown
        gp_bonus = breakdown["gp_bonus"]
        assert gp_bonus["gp_collected"] == 15000
        assert "gp_pct" in gp_bonus
        assert "bonus_pct" in gp_bonus
        assert "bonus_aed" in gp_bonus
        
        # Verify matched slab (85% achievement should be in 80-99.99 slab)
        matched = data["matched_slab"]
        assert matched["min"] == 80
        assert matched["max"] == 99.99
        assert matched["gold_fills_per_gm"] == 40  # Per default slabs
        assert matched["diamond_pct"] == 1.00
        
        print(f"✓ Calculated incentive: {data['total_incentive_aed']} AED for employee 110")
        print(f"  - Matched slab: {matched['min']}-{matched['max']}% achievement")
        print(f"  - Gold: {breakdown['gold']['total_aed']} AED")
        print(f"  - Diamond: {breakdown['diamond']['incentive_aed']} AED")
        print(f"  - GP Bonus: {breakdown['gp_bonus']['bonus_aed']} AED")
    
    def test_calculate_incentive_low_achievement(self):
        """Test incentive calculation with low target achievement (0-59.99%)"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 100,
            "diamond_sale_value": 10000,
            "precious_sale_value": 5000,
            "uncut_sale_value": 2000,
            "target_achievement_pct": 45,  # Low achievement
            "gp_collected": 2000,
            "total_sales": 20000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify matched slab is the lowest tier
        matched = data["matched_slab"]
        assert matched["min"] == 0
        assert matched["max"] == 59.99
        assert matched["gold_fills_per_gm"] == 15  # Lowest tier
        
        print(f"✓ Low achievement (45%) correctly matched to 0-59.99% slab")
    
    def test_calculate_incentive_high_achievement(self):
        """Test incentive calculation with high target achievement (100%+)"""
        params = {
            "branch_id": "Al Barsha",
            "gold_grams_sold": 1000,
            "diamond_sale_value": 100000,
            "precious_sale_value": 50000,
            "uncut_sale_value": 25000,
            "target_achievement_pct": 120,  # High achievement
            "gp_collected": 50000,
            "total_sales": 200000
        }
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/calculate/110",
            params=params
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify matched slab is the highest tier
        matched = data["matched_slab"]
        assert matched["min"] == 100
        assert matched["max"] is None  # Unlimited
        assert matched["gold_fills_per_gm"] == 50  # Highest tier
        assert matched["diamond_pct"] == 1.25
        
        print(f"✓ High achievement (120%) correctly matched to 100%+ slab")


class TestIncentiveSettingsCRUD:
    """Test Create, Update, Delete operations for incentive settings"""
    
    created_setting_id = None
    
    def test_create_branch_specific_setting(self):
        """POST /api/incentive-settings - Create branch-specific setting"""
        payload = {
            "name": "TEST_Al Barsha Q1 2026",
            "applies_to_all_branches": False,
            "branch_ids": ["Al Barsha"],
            "target_slabs": [
                {"min_achievement": 0, "max_achievement": 50, "gold_fills_per_gm": 10, "diamond_pct": 0.25, "precious_pct": 0.25, "uncut_pct": 0.25},
                {"min_achievement": 50, "max_achievement": 100, "gold_fills_per_gm": 30, "diamond_pct": 0.75, "precious_pct": 0.75, "uncut_pct": 0.75},
                {"min_achievement": 100, "max_achievement": None, "gold_fills_per_gm": 60, "diamond_pct": 1.50, "precious_pct": 1.50, "uncut_pct": 1.50}
            ],
            "gp_slabs": [
                {"min_gp_pct": 0, "max_gp_pct": 50, "bonus_pct": 0},
                {"min_gp_pct": 50, "max_gp_pct": None, "bonus_pct": 0.75}
            ],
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
        assert setting["name"] == "TEST_Al Barsha Q1 2026"
        assert setting["applies_to_all_branches"] == False
        assert "Al Barsha" in setting["branch_ids"]
        assert len(setting["target_slabs"]) == 3
        assert len(setting["gp_slabs"]) == 2
        assert "setting_id" in setting
        
        TestIncentiveSettingsCRUD.created_setting_id = setting["setting_id"]
        print(f"✓ Created branch-specific incentive setting: {setting['setting_id']}")
    
    def test_get_created_setting(self):
        """GET /api/incentive-settings/{setting_id} - Verify created setting"""
        if not TestIncentiveSettingsCRUD.created_setting_id:
            pytest.skip("No setting created")
        
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/{TestIncentiveSettingsCRUD.created_setting_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert data["setting"]["name"] == "TEST_Al Barsha Q1 2026"
        print(f"✓ Retrieved created setting by ID")
    
    def test_update_incentive_setting(self):
        """PUT /api/incentive-settings/{setting_id} - Update setting"""
        if not TestIncentiveSettingsCRUD.created_setting_id:
            pytest.skip("No setting created")
        
        payload = {
            "name": "TEST_Al Barsha Q1 2026 Updated",
            "target_slabs": [
                {"min_achievement": 0, "max_achievement": 60, "gold_fills_per_gm": 12, "diamond_pct": 0.30, "precious_pct": 0.30, "uncut_pct": 0.30},
                {"min_achievement": 60, "max_achievement": None, "gold_fills_per_gm": 55, "diamond_pct": 1.40, "precious_pct": 1.40, "uncut_pct": 1.40}
            ]
        }
        response = requests.put(
            f"{BASE_URL}/api/incentive-settings/{TestIncentiveSettingsCRUD.created_setting_id}",
            params={"updated_by": SUPERADMIN_ID},
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert data["setting"]["name"] == "TEST_Al Barsha Q1 2026 Updated"
        assert len(data["setting"]["target_slabs"]) == 2
        print(f"✓ Updated incentive setting name and slabs")
    
    def test_delete_incentive_setting(self):
        """DELETE /api/incentive-settings/{setting_id} - Delete setting"""
        if not TestIncentiveSettingsCRUD.created_setting_id:
            pytest.skip("No setting created")
        
        response = requests.delete(
            f"{BASE_URL}/api/incentive-settings/{TestIncentiveSettingsCRUD.created_setting_id}",
            params={"deleted_by": SUPERADMIN_ID}
        )
        assert response.status_code == 200
        
        # Verify deletion
        response = requests.get(
            f"{BASE_URL}/api/incentive-settings/{TestIncentiveSettingsCRUD.created_setting_id}"
        )
        assert response.status_code == 404
        print(f"✓ Deleted incentive setting and verified 404 on GET")


class TestAdminPortalLogin:
    """Test admin portal login for superadmin"""
    
    def test_superadmin_login(self):
        """POST /api/login - SuperAdmin login"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": SUPERADMIN_ID, "password": SUPERADMIN_PWD}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert "user" in data
        assert data["user"]["employee_id"] == SUPERADMIN_ID
        assert data["user"]["role"] == "superadmin"
        assert data["user"]["is_admin"] == True
        print(f"✓ SuperAdmin login successful")
    
    def test_standard_user_login(self):
        """POST /api/login - Standard user login"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": STANDARD_USER_ID, "password": STANDARD_USER_PWD}
        )
        assert response.status_code == 200
        data = response.json()
        
        assert data["user"]["employee_id"] == STANDARD_USER_ID
        assert data["user"]["role"] != "superadmin"
        print(f"✓ Standard user login successful (role: {data['user']['role']})")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
