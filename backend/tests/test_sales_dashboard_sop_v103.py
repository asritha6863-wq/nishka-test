"""
Test Suite for Iteration 103: Sales Dashboard, Monthly Trends, and AI SOP Generator
Tests:
- GET /api/excel-upload/monthly-trends - Monthly aggregated data for chart
- POST /api/sales-dashboard/targets/branch - Upsert branch target
- POST /api/sales-dashboard/targets/employee - Upsert employee target
- GET /api/sales-dashboard/performance - Performance with rankings and incentives
- GET /api/sales-dashboard/visibility - Visibility settings
- PUT /api/sales-dashboard/visibility - Update visibility
- POST /api/sops/ai-generate-from-text - AI generates SOP from topic (GPT-5.2)
- POST /api/sops/ai-save - Save AI-generated SOP to database
"""
import pytest
import requests
import os
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    BASE_URL = "https://employee-mgmt-portal-1.preview.emergentagent.com"


class TestMonthlyTrends:
    """Test GET /api/excel-upload/monthly-trends endpoint"""
    
    def test_monthly_trends_returns_data(self):
        """Test monthly trends returns aggregated data for Jan-Mar 2026"""
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/monthly-trends",
            params={"from_date": "2026-01-01", "to_date": "2026-03-31"}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "months" in data, "Response should have 'months' key"
        # Should have data for Jan-Mar 2026 based on seed data
        print(f"Monthly trends returned {len(data['months'])} months")
        if data['months']:
            month = data['months'][0]
            assert "month" in month
            assert "sales_amount" in month
            assert "profit" in month
            assert "branches" in month
            print(f"First month: {month['month']}, sales: {month['sales_amount']}")
    
    def test_monthly_trends_with_branch_filter(self):
        """Test monthly trends with branch filter"""
        response = requests.get(
            f"{BASE_URL}/api/excel-upload/monthly-trends",
            params={"from_date": "2026-01-01", "to_date": "2026-03-31", "branch": "BARSHA"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "months" in data
        # When filtered by branch, branches dict should only have that branch
        if data['months']:
            for m in data['months']:
                if m['branches']:
                    assert "BARSHA" in m['branches'], f"Expected BARSHA in branches: {m['branches'].keys()}"


class TestBranchTargets:
    """Test branch target CRUD endpoints"""
    
    def test_set_branch_target(self):
        """Test POST /api/sales-dashboard/targets/branch - upsert branch target"""
        response = requests.post(
            f"{BASE_URL}/api/sales-dashboard/targets/branch",
            params={
                "branch": "TEST_BRANCH",
                "month": 1,
                "year": 2026,
                "target_amount": 1500000,
                "created_by": "TEST"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert data.get("branch") == "TEST_BRANCH"
        assert data.get("target_amount") == 1500000
        print(f"Branch target set: {data}")
    
    def test_get_branch_targets(self):
        """Test GET /api/sales-dashboard/targets/branch"""
        response = requests.get(
            f"{BASE_URL}/api/sales-dashboard/targets/branch",
            params={"month": 1, "year": 2026}
        )
        assert response.status_code == 200
        data = response.json()
        assert "targets" in data
        print(f"Found {len(data['targets'])} branch targets for Jan 2026")


class TestEmployeeTargets:
    """Test employee target CRUD endpoints"""
    
    def test_set_employee_target(self):
        """Test POST /api/sales-dashboard/targets/employee - upsert employee target"""
        response = requests.post(
            f"{BASE_URL}/api/sales-dashboard/targets/employee",
            params={
                "employee_name": "TEST_EMPLOYEE",
                "branch": "BARSHA",
                "month": 1,
                "year": 2026,
                "target_amount": 300000,
                "assigned_by": "TEST"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert data.get("employee_name") == "TEST_EMPLOYEE"
        assert data.get("target_amount") == 300000
        print(f"Employee target set: {data}")
    
    def test_get_employee_targets(self):
        """Test GET /api/sales-dashboard/targets/employee"""
        response = requests.get(
            f"{BASE_URL}/api/sales-dashboard/targets/employee",
            params={"month": 1, "year": 2026}
        )
        assert response.status_code == 200
        data = response.json()
        assert "targets" in data
        print(f"Found {len(data['targets'])} employee targets for Jan 2026")


class TestPerformanceDashboard:
    """Test performance dashboard endpoint with rankings and incentives"""
    
    def test_performance_returns_data(self):
        """Test GET /api/sales-dashboard/performance returns data with rankings"""
        response = requests.get(
            f"{BASE_URL}/api/sales-dashboard/performance",
            params={"month": 1, "year": 2026}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify structure
        assert "salespeople" in data, "Response should have 'salespeople'"
        assert "branch_summary" in data, "Response should have 'branch_summary'"
        assert "slabs_used" in data, "Response should have 'slabs_used'"
        
        # Verify salespeople have rankings and incentives
        if data['salespeople']:
            sp = data['salespeople'][0]
            assert "rank" in sp, "Salesperson should have rank"
            assert "sales_person" in sp
            assert "total_sales" in sp
            assert "achievement_pct" in sp
            assert "incentive" in sp
            assert "total_incentive" in sp["incentive"]
            print(f"Top salesperson: {sp['sales_person']}, rank: {sp['rank']}, sales: {sp['total_sales']}")
        
        # Verify branch summary
        if data['branch_summary']:
            bs = data['branch_summary'][0]
            assert "branch" in bs
            assert "total_sales" in bs
            assert "achievement_pct" in bs
            print(f"Branch summary: {bs['branch']}, sales: {bs['total_sales']}")
    
    def test_performance_with_branch_filter(self):
        """Test performance endpoint with branch filter"""
        response = requests.get(
            f"{BASE_URL}/api/sales-dashboard/performance",
            params={"month": 1, "year": 2026, "branch": "BARSHA"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("branch_filter") == "BARSHA"
        # All salespeople should be from BARSHA
        for sp in data.get("salespeople", []):
            assert sp["branch"] == "BARSHA", f"Expected BARSHA, got {sp['branch']}"
    
    def test_performance_with_employee_filter(self):
        """Test performance endpoint with employee_name filter"""
        response = requests.get(
            f"{BASE_URL}/api/sales-dashboard/performance",
            params={"month": 1, "year": 2026, "employee_name": "JITHIN SAM"}
        )
        assert response.status_code == 200
        data = response.json()
        # Should only return JITHIN SAM
        if data.get("salespeople"):
            assert len(data["salespeople"]) == 1
            assert data["salespeople"][0]["sales_person"] == "JITHIN SAM"


class TestVisibilitySettings:
    """Test visibility settings endpoints"""
    
    def test_get_visibility_settings(self):
        """Test GET /api/sales-dashboard/visibility"""
        response = requests.get(f"{BASE_URL}/api/sales-dashboard/visibility")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "roles" in data, "Response should have 'roles'"
        
        # Verify role structure
        roles = data["roles"]
        expected_roles = ["employee", "manager", "director", "coo", "hr", "md", "chairman", "superadmin"]
        for role in expected_roles:
            if role in roles:
                assert "own_sales" in roles[role]
                assert "team_sales" in roles[role]
                assert "all_branches" in roles[role]
        print(f"Visibility settings has {len(roles)} roles configured")
    
    def test_update_visibility_settings(self):
        """Test PUT /api/sales-dashboard/visibility"""
        # First get current settings
        get_response = requests.get(f"{BASE_URL}/api/sales-dashboard/visibility")
        current = get_response.json().get("roles", {})
        
        # Update a setting
        updated_roles = current.copy() if current else {}
        updated_roles["test_role"] = {
            "own_sales": True,
            "own_target": True,
            "own_incentive": True,
            "own_ranking": True,
            "team_sales": False,
            "branch_sales": False,
            "all_branches": False
        }
        
        response = requests.put(
            f"{BASE_URL}/api/sales-dashboard/visibility",
            json=updated_roles
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print("Visibility settings updated successfully")


class TestAISOPGenerator:
    """Test AI SOP generation endpoints (GPT-5.2 via Emergent LLM)"""
    
    def test_ai_generate_sop_from_text(self):
        """Test POST /api/sops/ai-generate-from-text - AI generates SOP from topic"""
        payload = {
            "topic": "Daily store opening procedure for jewellery showroom",
            "category": "store_operations",
            "department": "Operations",
            "detail_level": "standard",
            "created_by": "TEST"
        }
        
        # AI generation takes 15-30 seconds
        response = requests.post(
            f"{BASE_URL}/api/sops/ai-generate-from-text",
            json=payload,
            timeout=60  # Extended timeout for AI response
        )
        
        # Check if AI service is available
        if response.status_code == 503:
            pytest.skip("AI service not available (Emergent LLM not configured)")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert data.get("success") == True, f"Expected success=True, got: {data}"
        assert "sop_draft" in data, "Response should have 'sop_draft'"
        
        sop = data["sop_draft"]
        assert "sop_code" in sop, "SOP should have sop_code"
        assert "title" in sop, "SOP should have title"
        assert "steps" in sop, "SOP should have steps"
        assert len(sop["steps"]) > 0, "SOP should have at least one step"
        assert sop.get("ai_generated") == True, "SOP should be marked as ai_generated"
        
        print(f"AI generated SOP: {sop['sop_code']} - {sop['title']}")
        print(f"Steps: {len(sop['steps'])}")
        
        # Store for save test
        TestAISOPGenerator.generated_sop = sop
    
    def test_ai_save_generated_sop(self):
        """Test POST /api/sops/ai-save - Save AI-generated SOP to database"""
        # Use the SOP from previous test or create a mock one
        sop_data = getattr(TestAISOPGenerator, 'generated_sop', None)
        
        if not sop_data:
            # Create a mock SOP for testing save functionality
            sop_data = {
                "sop_code": "SOP-TEST-SAVE",
                "title": "Test SOP for Save Functionality",
                "category": "store_operations",
                "department": "Operations",
                "description": "Test SOP description",
                "steps": [
                    {"step_no": 1, "step_title": "Step 1", "step_description": "First step"},
                    {"step_no": 2, "step_title": "Step 2", "step_description": "Second step"}
                ],
                "roles_applicable": ["employee", "manager"],
                "status": "draft",
                "ai_generated": True
            }
        
        response = requests.post(
            f"{BASE_URL}/api/sops/ai-save",
            json=sop_data
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert "sop" in data
        print(f"SOP saved: {data['sop'].get('sop_code')}")
    
    def test_ai_generate_sop_validation(self):
        """Test AI SOP generation with invalid input"""
        payload = {
            "topic": "ab",  # Too short (min 5 chars)
            "category": "store_operations"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/sops/ai-generate-from-text",
            json=payload,
            timeout=10
        )
        
        # Should return 422 for validation error
        assert response.status_code == 422, f"Expected 422 for validation error, got {response.status_code}"


class TestCleanup:
    """Cleanup test data"""
    
    def test_cleanup_test_targets(self):
        """Clean up TEST_ prefixed targets"""
        # This is a placeholder - in production you'd have a cleanup endpoint
        # For now, just verify we can query without errors
        response = requests.get(
            f"{BASE_URL}/api/sales-dashboard/targets/branch",
            params={"branch": "TEST_BRANCH"}
        )
        assert response.status_code == 200
        print("Cleanup verification passed")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
