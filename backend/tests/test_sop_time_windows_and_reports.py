"""
Test SOP Time Windows and Custom Date Filtering for Reports APIs
Tests for iteration 50 features:
1. SOP Time Windows API (POST /api/sops/time-windows, POST /api/sops/time-windows/bulk, GET /api/sops/{code}/time-windows, DELETE /api/sops/{code}/time-windows/{step_no}, GET /api/sops/time-windows/all)
2. Custom Date Filtering for Reports (GET /api/reports/store-ranking, GET /api/reports/hr-completed, GET /api/reports/consolidated with period/start_date/end_date params)
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestSOPTimeWindows:
    """Test SOP Time Windows API endpoints"""
    
    def test_create_single_time_window(self):
        """POST /api/sops/time-windows - create single time window"""
        response = requests.post(f"{BASE_URL}/api/sops/time-windows", json={
            "sop_code": "SOP-STORE-001",
            "step_no": 1,
            "start_time": "09:00",
            "end_time": "10:00",
            "is_strict": True
        })
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "message" in data
        assert data.get("sop_code") == "SOP-STORE-001"
        assert data.get("step_no") == 1
        print(f"✓ Single time window created: {data}")
    
    def test_create_bulk_time_windows(self):
        """POST /api/sops/time-windows/bulk - create bulk time windows"""
        response = requests.post(f"{BASE_URL}/api/sops/time-windows/bulk", json={
            "sop_code": "SOP-STORE-001",
            "time_windows": [
                {"step_no": 2, "start_time": "10:00", "end_time": "11:00", "is_strict": True},
                {"step_no": 3, "start_time": "11:00", "end_time": "12:00", "is_strict": False}
            ]
        })
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "message" in data
        assert data.get("count") >= 2
        print(f"✓ Bulk time windows created: {data}")
    
    def test_get_time_windows_for_sop(self):
        """GET /api/sops/SOP-STORE-001/time-windows - should return configured windows"""
        response = requests.get(f"{BASE_URL}/api/sops/SOP-STORE-001/time-windows")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "sop_code" in data
        assert "time_windows" in data
        assert data["sop_code"] == "SOP-STORE-001"
        assert isinstance(data["time_windows"], list)
        print(f"✓ Time windows retrieved: {len(data['time_windows'])} windows for SOP-STORE-001")
    
    def test_get_all_time_windows(self):
        """GET /api/sops/time-windows/all - should return all configured time windows grouped by SOP code"""
        response = requests.get(f"{BASE_URL}/api/sops/time-windows/all")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "time_windows" in data
        assert "total" in data
        assert isinstance(data["time_windows"], dict)
        print(f"✓ All time windows retrieved: {data['total']} total windows across {len(data['time_windows'])} SOPs")
    
    def test_delete_time_window(self):
        """DELETE /api/sops/SOP-STORE-001/time-windows/1 - should delete a window"""
        # First create a time window to delete
        requests.post(f"{BASE_URL}/api/sops/time-windows", json={
            "sop_code": "SOP-STORE-001",
            "step_no": 99,  # Use a high step number for test
            "start_time": "23:00",
            "end_time": "23:59",
            "is_strict": False
        })
        
        # Now delete it
        response = requests.delete(f"{BASE_URL}/api/sops/SOP-STORE-001/time-windows/99")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "message" in data
        print(f"✓ Time window deleted: {data}")
    
    def test_time_window_invalid_time_format(self):
        """POST /api/sops/time-windows - should reject invalid time format"""
        response = requests.post(f"{BASE_URL}/api/sops/time-windows", json={
            "sop_code": "SOP-STORE-001",
            "step_no": 1,
            "start_time": "25:00",  # Invalid hour
            "end_time": "10:00",
            "is_strict": True
        })
        assert response.status_code == 400, f"Expected 400 for invalid time, got {response.status_code}"
        print(f"✓ Invalid time format correctly rejected")
    
    def test_time_window_nonexistent_sop(self):
        """POST /api/sops/time-windows - should reject nonexistent SOP"""
        response = requests.post(f"{BASE_URL}/api/sops/time-windows", json={
            "sop_code": "SOP-NONEXISTENT-999",
            "step_no": 1,
            "start_time": "09:00",
            "end_time": "10:00",
            "is_strict": True
        })
        assert response.status_code == 404, f"Expected 404 for nonexistent SOP, got {response.status_code}"
        print(f"✓ Nonexistent SOP correctly rejected")


class TestCustomDateFilteringReports:
    """Test Custom Date Filtering for Reports APIs"""
    
    def test_store_ranking_with_period_monthly(self):
        """GET /api/reports/store-ranking?period=monthly - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/store-ranking?period=monthly")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Store ranking with monthly period: {len(data)} stores")
    
    def test_store_ranking_with_custom_dates(self):
        """GET /api/reports/store-ranking?start_date=2026-01-01&end_date=2026-12-31 - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/store-ranking?start_date=2026-01-01&end_date=2026-12-31")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Store ranking with custom dates: {len(data)} stores")
    
    def test_store_ranking_with_period_quarterly(self):
        """GET /api/reports/store-ranking?period=quarterly - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/store-ranking?period=quarterly")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Store ranking with quarterly period: {len(data)} stores")
    
    def test_store_ranking_with_period_yearly(self):
        """GET /api/reports/store-ranking?period=yearly - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/store-ranking?period=yearly")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Store ranking with yearly period: {len(data)} stores")
    
    def test_hr_completed_with_period_yearly(self):
        """GET /api/reports/hr-completed?period=yearly - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/hr-completed?period=yearly")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ HR completed reviews with yearly period: {len(data)} reviews")
    
    def test_hr_completed_with_custom_dates(self):
        """GET /api/reports/hr-completed?start_date=2026-01-01&end_date=2026-12-31 - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/hr-completed?start_date=2026-01-01&end_date=2026-12-31")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ HR completed reviews with custom dates: {len(data)} reviews")
    
    def test_consolidated_with_period_quarterly(self):
        """GET /api/reports/consolidated?period=quarterly - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/consolidated?period=quarterly")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Consolidated report with quarterly period: {len(data)} submissions")
    
    def test_consolidated_with_custom_dates(self):
        """GET /api/reports/consolidated?start_date=2026-01-01&end_date=2026-12-31 - should work"""
        response = requests.get(f"{BASE_URL}/api/reports/consolidated?start_date=2026-01-01&end_date=2026-12-31")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Consolidated report with custom dates: {len(data)} submissions")
    
    def test_store_ranking_no_filter(self):
        """GET /api/reports/store-ranking - should work without any filter (all time)"""
        response = requests.get(f"{BASE_URL}/api/reports/store-ranking")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Store ranking without filter (all time): {len(data)} stores")


class TestSOPsWithDailyChecklist:
    """Test SOPs with daily checklist enabled"""
    
    def test_get_sops_with_daily_checklist(self):
        """GET /api/sops/with-daily-checklist - should return SOPs with daily checklist enabled"""
        response = requests.get(f"{BASE_URL}/api/sops/with-daily-checklist")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ SOPs with daily checklist: {len(data)} SOPs")
    
    def test_toggle_daily_checklist(self):
        """PUT /api/sops/SOP-STORE-001/toggle-daily-checklist - should toggle daily checklist"""
        # Enable daily checklist
        response = requests.put(f"{BASE_URL}/api/sops/SOP-STORE-001/toggle-daily-checklist?enable=true")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "message" in data
        print(f"✓ Daily checklist toggled: {data}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
