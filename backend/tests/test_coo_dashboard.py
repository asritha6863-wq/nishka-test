"""
Test suite for COO Dashboard APIs
Tests sales endpoints required for COO dashboard with Dirham symbol display
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', os.environ.get('REACT_APP_BACKEND_URL', 'https://performance-tracker-34.preview.emergentagent.com'))
if BASE_URL:
    BASE_URL = BASE_URL.rstrip('/')


class TestCOODashboardAPIs:
    """Tests for COO Dashboard sales endpoints"""

    def test_login_as_coo(self):
        """Test COO user login"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "COO001", "password": "test123"}
        )
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data, "Response missing 'user' field"
        assert data["user"]["role"] == "coo", f"Expected role 'coo', got '{data['user']['role']}'"
        assert data["user"]["name"] == "Javeed - COO", f"Unexpected COO name: {data['user']['name']}"

    def test_total_retail_sales_month(self):
        """Test total retail sales API for month period (used in COO dashboard)"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month")
        assert response.status_code == 200, f"API failed: {response.text}"
        data = response.json()
        
        # Verify required fields for dashboard display
        assert "total_sales" in data, "Missing total_sales field"
        assert "total_incentive" in data, "Missing total_incentive field"
        assert "store_breakdown" in data, "Missing store_breakdown field"
        assert isinstance(data["total_sales"], (int, float)), "total_sales should be numeric"
        assert isinstance(data["total_incentive"], (int, float)), "total_incentive should be numeric"
        
    def test_total_retail_sales_day(self):
        """Test total retail sales API for day period"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=day")
        assert response.status_code == 200, f"API failed: {response.text}"
        data = response.json()
        assert "total_sales" in data
        assert "store_breakdown" in data

    def test_total_retail_sales_year(self):
        """Test total retail sales API for year period"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=year")
        assert response.status_code == 200, f"API failed: {response.text}"
        data = response.json()
        assert "total_sales" in data
        assert "store_breakdown" in data

    def test_store_breakdown_structure(self):
        """Test store breakdown data structure for All Stores Performance section"""
        response = requests.get(f"{BASE_URL}/api/sales/total-retail?period=month")
        assert response.status_code == 200
        data = response.json()
        
        store_breakdown = data.get("store_breakdown", [])
        assert len(store_breakdown) > 0, "No stores in breakdown"
        
        # Check first store has required fields
        first_store = store_breakdown[0]
        assert "branch_id" in first_store, "Store missing branch_id"
        assert "branch_name" in first_store, "Store missing branch_name"
        assert "sales" in first_store, "Store missing sales"
        assert isinstance(first_store["sales"], (int, float)), "Store sales should be numeric"

    def test_category_breakdown(self):
        """Test category breakdown API for Total Sales by Category section"""
        response = requests.get(f"{BASE_URL}/api/sales/by-category?period=month")
        assert response.status_code == 200, f"API failed: {response.text}"
        data = response.json()
        
        assert "breakdown" in data, "Missing breakdown field"
        assert "total_sales" in data, "Missing total_sales field"
        
        breakdown = data.get("breakdown", [])
        assert len(breakdown) > 0, "No categories in breakdown"
        
        # Check first category has required fields
        first_cat = breakdown[0]
        assert "category" in first_cat, "Category missing 'category' field"
        assert "display_name" in first_cat, "Category missing 'display_name' field"
        assert "sales" in first_cat, "Category missing 'sales' field"
        assert "percentage" in first_cat, "Category missing 'percentage' field"
        assert isinstance(first_cat["sales"], (int, float)), "Category sales should be numeric"

    def test_category_breakdown_all_types(self):
        """Verify all expected jewelry categories are present"""
        response = requests.get(f"{BASE_URL}/api/sales/by-category?period=month")
        assert response.status_code == 200
        data = response.json()
        
        expected_categories = {"studded", "gold", "investment", "platinum", "silver", "diamond"}
        actual_categories = {cat["category"] for cat in data.get("breakdown", [])}
        
        missing = expected_categories - actual_categories
        assert len(missing) == 0, f"Missing categories: {missing}"


class TestHRDashboard:
    """Tests for HR Dashboard (no sales data, org overview only)"""

    def test_login_as_hr(self):
        """Test HR user login"""
        response = requests.post(
            f"{BASE_URL}/api/login",
            json={"employee_id": "HR001", "password": "test123"}
        )
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "hr"

    def test_hr_dashboard_api(self):
        """Test HR dashboard endpoint"""
        response = requests.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200, f"API failed: {response.text}"
        data = response.json()
        
        # HR dashboard should have employee stats and organization info
        assert "employee_stats" in data or "organization" in data, "Missing expected HR dashboard data"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
