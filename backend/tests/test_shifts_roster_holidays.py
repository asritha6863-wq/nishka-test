"""
Test Suite for Shift Master, Weekly Off Rules, Leave Accrual Rules, Holiday Master, and Roster Management.
Tests all CRUD operations and business logic for the new attendance settings features.
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://employee-mgmt-portal-1.preview.emergentagent.com')

@pytest.fixture(scope="module")
def api_client():
    """Shared requests session"""
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


# ============ SHIFT MASTER TESTS ============

class TestShiftMaster:
    """Shift Master CRUD tests"""
    
    def test_list_shifts(self, api_client):
        """GET /api/shifts - List all shifts"""
        response = api_client.get(f"{BASE_URL}/api/shifts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} shifts")
        # Verify default shifts exist (seeded on startup)
        shift_names = [s.get('name', '') for s in data]
        assert any('MORNING' in name for name in shift_names), "Morning shift should exist"
        assert any('AFTERNOON' in name for name in shift_names), "Afternoon shift should exist"
        assert any('DIRECT' in name for name in shift_names), "Direct shift should exist"
    
    def test_get_shift_by_id(self, api_client):
        """GET /api/shifts/{shift_id} - Get single shift"""
        # First get list to find a shift_id
        list_res = api_client.get(f"{BASE_URL}/api/shifts")
        shifts = list_res.json()
        if len(shifts) > 0:
            shift_id = shifts[0].get('shift_id')
            response = api_client.get(f"{BASE_URL}/api/shifts/{shift_id}")
            assert response.status_code == 200
            data = response.json()
            assert data.get('shift_id') == shift_id
            assert 'name' in data
            assert 'shift_type' in data
            assert 'slots' in data
            print(f"Got shift: {data.get('name')}")
        else:
            pytest.skip("No shifts found to test")
    
    def test_get_shift_not_found(self, api_client):
        """GET /api/shifts/{shift_id} - 404 for non-existent shift"""
        response = api_client.get(f"{BASE_URL}/api/shifts/SH-NONEXISTENT")
        assert response.status_code == 404
    
    def test_create_shift(self, api_client):
        """POST /api/shifts - Create new shift"""
        payload = {
            "name": "TEST NIGHT SHIFT",
            "shift_type": "continuous",
            "slots": [{"start": "22:00", "end": "06:00"}],
            "break_minutes": 30,
            "description": "Test night shift for testing",
            "is_active": True
        }
        response = api_client.post(f"{BASE_URL}/api/shifts", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('name') == "TEST NIGHT SHIFT"
        assert data.get('shift_type') == "continuous"
        assert 'shift_id' in data
        print(f"Created shift: {data.get('shift_id')}")
        # Store for cleanup
        TestShiftMaster.created_shift_id = data.get('shift_id')
    
    def test_create_duplicate_shift_fails(self, api_client):
        """POST /api/shifts - Duplicate name should fail"""
        payload = {
            "name": "TEST NIGHT SHIFT",  # Same name as above
            "shift_type": "continuous",
            "slots": [{"start": "22:00", "end": "06:00"}],
        }
        response = api_client.post(f"{BASE_URL}/api/shifts", json=payload)
        assert response.status_code == 400
        assert "already exists" in response.json().get('detail', '').lower()
    
    def test_update_shift(self, api_client):
        """PUT /api/shifts/{shift_id} - Update shift"""
        shift_id = getattr(TestShiftMaster, 'created_shift_id', None)
        if not shift_id:
            pytest.skip("No shift created to update")
        
        payload = {
            "description": "Updated test night shift description",
            "break_minutes": 45
        }
        response = api_client.put(f"{BASE_URL}/api/shifts/{shift_id}", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('description') == "Updated test night shift description"
        assert data.get('break_minutes') == 45
        print(f"Updated shift: {shift_id}")
    
    def test_delete_shift(self, api_client):
        """DELETE /api/shifts/{shift_id} - Delete shift"""
        shift_id = getattr(TestShiftMaster, 'created_shift_id', None)
        if not shift_id:
            pytest.skip("No shift created to delete")
        
        response = api_client.delete(f"{BASE_URL}/api/shifts/{shift_id}")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Deleted shift: {shift_id}")
        
        # Verify deletion
        get_res = api_client.get(f"{BASE_URL}/api/shifts/{shift_id}")
        assert get_res.status_code == 404
    
    def test_seed_shifts(self, api_client):
        """POST /api/shifts/seed - Seed default shifts"""
        response = api_client.post(f"{BASE_URL}/api/shifts/seed")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        assert 'seeded' in data
        print(f"Seed result: {data.get('seeded')}")


# ============ WEEKLY OFF RULES TESTS ============

class TestWeeklyOffRules:
    """Weekly Off Rules CRUD tests"""
    
    def test_list_weekly_off_rules(self, api_client):
        """GET /api/weekly-off-rules - List all rules"""
        response = api_client.get(f"{BASE_URL}/api/weekly-off-rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} weekly off rules")
        # Verify default rules exist
        rule_names = [r.get('name', '') for r in data]
        assert any('HO' in name for name in rule_names), "HO weekly off rule should exist"
        assert any('RETAIL' in name for name in rule_names), "Retail weekly off rule should exist"
    
    def test_create_weekly_off_rule(self, api_client):
        """POST /api/weekly-off-rules - Create new rule"""
        payload = {
            "name": "TEST CUSTOM RULE",
            "applies_to": "custom",
            "fixed_day": "friday",
            "rotating": False,
            "description": "Test custom weekly off rule",
            "is_active": True
        }
        response = api_client.post(f"{BASE_URL}/api/weekly-off-rules", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('name') == "TEST CUSTOM RULE"
        assert data.get('fixed_day') == "friday"
        assert 'rule_id' in data
        print(f"Created rule: {data.get('rule_id')}")
        TestWeeklyOffRules.created_rule_id = data.get('rule_id')
    
    def test_update_weekly_off_rule(self, api_client):
        """PUT /api/weekly-off-rules/{rule_id} - Update rule"""
        rule_id = getattr(TestWeeklyOffRules, 'created_rule_id', None)
        if not rule_id:
            pytest.skip("No rule created to update")
        
        payload = {
            "description": "Updated test rule description",
            "fixed_day": "saturday"
        }
        response = api_client.put(f"{BASE_URL}/api/weekly-off-rules/{rule_id}", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('fixed_day') == "saturday"
        print(f"Updated rule: {rule_id}")
    
    def test_delete_weekly_off_rule(self, api_client):
        """DELETE /api/weekly-off-rules/{rule_id} - Delete rule"""
        rule_id = getattr(TestWeeklyOffRules, 'created_rule_id', None)
        if not rule_id:
            pytest.skip("No rule created to delete")
        
        response = api_client.delete(f"{BASE_URL}/api/weekly-off-rules/{rule_id}")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Deleted rule: {rule_id}")


# ============ LEAVE ACCRUAL RULES TESTS ============

class TestLeaveAccrualRules:
    """Leave Accrual Rules CRUD tests"""
    
    def test_list_leave_accrual_rules(self, api_client):
        """GET /api/leave-accrual-rules - List all rules"""
        response = api_client.get(f"{BASE_URL}/api/leave-accrual-rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} leave accrual rules")
        # Verify default rules exist
        leave_types = [r.get('leave_type', '') for r in data]
        assert 'annual' in leave_types, "Annual leave accrual rule should exist"
        assert 'sick' in leave_types, "Sick leave accrual rule should exist"
        assert 'emergency' in leave_types, "Emergency leave accrual rule should exist"
    
    def test_create_leave_accrual_rule(self, api_client):
        """POST /api/leave-accrual-rules - Create new rule"""
        payload = {
            "name": "TEST SPECIAL LEAVE ACCRUAL",
            "leave_type": "annual",  # Using existing type for test
            "accrual_days": 3.0,
            "min_working_days": 20,
            "proportional": True,
            "credit_timing": "end",
            "description": "Test special leave accrual rule",
            "is_active": False  # Inactive so it doesn't affect real calculations
        }
        response = api_client.post(f"{BASE_URL}/api/leave-accrual-rules", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('name') == "TEST SPECIAL LEAVE ACCRUAL"
        assert data.get('accrual_days') == 3.0
        assert 'rule_id' in data
        print(f"Created rule: {data.get('rule_id')}")
        TestLeaveAccrualRules.created_rule_id = data.get('rule_id')
    
    def test_update_leave_accrual_rule(self, api_client):
        """PUT /api/leave-accrual-rules/{rule_id} - Update rule"""
        rule_id = getattr(TestLeaveAccrualRules, 'created_rule_id', None)
        if not rule_id:
            pytest.skip("No rule created to update")
        
        payload = {
            "accrual_days": 3.5,
            "min_working_days": 22
        }
        response = api_client.put(f"{BASE_URL}/api/leave-accrual-rules/{rule_id}", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('accrual_days') == 3.5
        assert data.get('min_working_days') == 22
        print(f"Updated rule: {rule_id}")
    
    def test_delete_leave_accrual_rule(self, api_client):
        """DELETE /api/leave-accrual-rules/{rule_id} - Delete rule"""
        rule_id = getattr(TestLeaveAccrualRules, 'created_rule_id', None)
        if not rule_id:
            pytest.skip("No rule created to delete")
        
        response = api_client.delete(f"{BASE_URL}/api/leave-accrual-rules/{rule_id}")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Deleted rule: {rule_id}")


# ============ HOLIDAY MASTER TESTS ============

class TestHolidayMaster:
    """Holiday Master CRUD tests"""
    
    def test_list_holidays(self, api_client):
        """GET /api/holidays - List all holidays"""
        response = api_client.get(f"{BASE_URL}/api/holidays")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} holidays")
    
    def test_list_holidays_by_year(self, api_client):
        """GET /api/holidays?year=2026 - List holidays for specific year"""
        response = api_client.get(f"{BASE_URL}/api/holidays?year=2026")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # All returned holidays should be in 2026
        for h in data:
            assert h.get('date', '').startswith('2026'), f"Holiday {h.get('name')} not in 2026"
        print(f"Found {len(data)} holidays for 2026")
    
    def test_create_holiday(self, api_client):
        """POST /api/holidays - Create new holiday"""
        payload = {
            "name": "TEST HOLIDAY",
            "date": "2026-12-25",
            "holiday_type": "public",
            "compensation": "leave",
            "description": "Test holiday for testing",
            "is_active": True
        }
        response = api_client.post(f"{BASE_URL}/api/holidays", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('name') == "TEST HOLIDAY"
        assert data.get('date') == "2026-12-25"
        assert data.get('holiday_type') == "public"
        assert data.get('compensation') == "leave"
        assert 'holiday_id' in data
        print(f"Created holiday: {data.get('holiday_id')}")
        TestHolidayMaster.created_holiday_id = data.get('holiday_id')
    
    def test_create_holiday_invalid_date(self, api_client):
        """POST /api/holidays - Invalid date format should fail"""
        payload = {
            "name": "INVALID DATE HOLIDAY",
            "date": "25-12-2026",  # Wrong format
            "holiday_type": "public",
        }
        response = api_client.post(f"{BASE_URL}/api/holidays", json=payload)
        assert response.status_code == 400
        assert "date" in response.json().get('detail', '').lower()
    
    def test_update_holiday(self, api_client):
        """PUT /api/holidays/{holiday_id} - Update holiday"""
        holiday_id = getattr(TestHolidayMaster, 'created_holiday_id', None)
        if not holiday_id:
            pytest.skip("No holiday created to update")
        
        payload = {
            "compensation": "payment",
            "description": "Updated test holiday - now with payment"
        }
        response = api_client.put(f"{BASE_URL}/api/holidays/{holiday_id}", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('compensation') == "payment"
        print(f"Updated holiday: {holiday_id}")
    
    def test_delete_holiday(self, api_client):
        """DELETE /api/holidays/{holiday_id} - Delete holiday"""
        holiday_id = getattr(TestHolidayMaster, 'created_holiday_id', None)
        if not holiday_id:
            pytest.skip("No holiday created to delete")
        
        response = api_client.delete(f"{BASE_URL}/api/holidays/{holiday_id}")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Deleted holiday: {holiday_id}")


# ============ ROSTER MANAGEMENT TESTS ============

class TestRosterManagement:
    """Roster Management tests"""
    
    def test_get_roster_empty(self, api_client):
        """GET /api/roster - Get roster for a month"""
        response = api_client.get(f"{BASE_URL}/api/roster?year=2026&month=4")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} roster entries for April 2026")
    
    def test_assign_roster(self, api_client):
        """POST /api/roster - Assign roster to employee"""
        # First get a valid shift_id
        shifts_res = api_client.get(f"{BASE_URL}/api/shifts")
        shifts = shifts_res.json()
        if not shifts:
            pytest.skip("No shifts available for roster assignment")
        
        shift_id = shifts[0].get('shift_id')
        
        payload = {
            "employee_id": "019",  # Test employee
            "year": 2026,
            "month": 4,
            "shift_id": shift_id,
            "weekly_off_day": "sunday",
            "assigned_by": "superadmin",
            "notes": "Test roster assignment"
        }
        response = api_client.post(f"{BASE_URL}/api/roster", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert 'roster_id' in data
        print(f"Assigned roster: {data.get('roster_id')}")
        TestRosterManagement.created_roster_id = data.get('roster_id')
    
    def test_get_roster_with_employee_filter(self, api_client):
        """GET /api/roster - Get roster filtered by employee"""
        response = api_client.get(f"{BASE_URL}/api/roster?year=2026&month=4&employee_id=019")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        if len(data) > 0:
            assert data[0].get('employee_id') == "019"
            print(f"Found roster for employee 019: {data[0].get('shift_name', 'N/A')}")
    
    def test_bulk_assign_roster(self, api_client):
        """POST /api/roster/bulk - Bulk assign roster"""
        # Get a valid shift_id
        shifts_res = api_client.get(f"{BASE_URL}/api/shifts")
        shifts = shifts_res.json()
        if not shifts:
            pytest.skip("No shifts available for roster assignment")
        
        shift_id = shifts[0].get('shift_id')
        
        payload = {
            "employee_ids": ["018", "019"],  # Manager and employee
            "year": 2026,
            "month": 5,
            "shift_id": shift_id,
            "weekly_off_day": "friday",
            "assigned_by": "superadmin"
        }
        response = api_client.post(f"{BASE_URL}/api/roster/bulk", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('count', 0) >= 1
        print(f"Bulk assigned roster to {data.get('count')} employees")
    
    def test_assign_roster_invalid_employee(self, api_client):
        """POST /api/roster - Invalid employee should fail"""
        shifts_res = api_client.get(f"{BASE_URL}/api/shifts")
        shifts = shifts_res.json()
        if not shifts:
            pytest.skip("No shifts available")
        
        payload = {
            "employee_id": "NONEXISTENT",
            "year": 2026,
            "month": 4,
            "shift_id": shifts[0].get('shift_id'),
            "assigned_by": "superadmin"
        }
        response = api_client.post(f"{BASE_URL}/api/roster", json=payload)
        assert response.status_code == 404
        assert "employee" in response.json().get('detail', '').lower()
    
    def test_assign_roster_invalid_shift(self, api_client):
        """POST /api/roster - Invalid shift should fail"""
        payload = {
            "employee_id": "019",
            "year": 2026,
            "month": 4,
            "shift_id": "SH-NONEXISTENT",
            "assigned_by": "superadmin"
        }
        response = api_client.post(f"{BASE_URL}/api/roster", json=payload)
        assert response.status_code == 404
        assert "shift" in response.json().get('detail', '').lower()
    
    def test_delete_roster(self, api_client):
        """DELETE /api/roster/{roster_id} - Delete roster entry"""
        roster_id = getattr(TestRosterManagement, 'created_roster_id', None)
        if not roster_id:
            pytest.skip("No roster created to delete")
        
        response = api_client.delete(f"{BASE_URL}/api/roster/{roster_id}")
        assert response.status_code == 200
        data = response.json()
        assert data.get('success') == True
        print(f"Deleted roster: {roster_id}")


# ============ HOLIDAY COMPENSATION TESTS ============

class TestHolidayCompensation:
    """Holiday Compensation tracking tests"""
    
    def test_list_holiday_compensations(self, api_client):
        """GET /api/holiday-compensation - List compensations"""
        response = api_client.get(f"{BASE_URL}/api/holiday-compensation")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} holiday compensations")
    
    def test_update_holiday_compensation(self, api_client):
        """POST /api/holiday-compensation - Update compensation for employee"""
        # First create a test holiday
        holiday_payload = {
            "name": "TEST COMP HOLIDAY",
            "date": "2026-11-15",
            "holiday_type": "company",
            "compensation": "leave",
            "is_active": True
        }
        holiday_res = api_client.post(f"{BASE_URL}/api/holidays", json=holiday_payload)
        if holiday_res.status_code != 200:
            pytest.skip("Could not create test holiday")
        
        holiday_id = holiday_res.json().get('holiday_id')
        TestHolidayCompensation.test_holiday_id = holiday_id
        
        # Now update compensation for an employee
        payload = {
            "employee_id": "019",
            "holiday_id": holiday_id,
            "compensation_type": "payment",
            "updated_by": "110"  # HR
        }
        response = api_client.post(f"{BASE_URL}/api/holiday-compensation", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data.get('compensation_type') == "payment"
        assert data.get('employee_id') == "019"
        print(f"Updated compensation: {data.get('comp_id')}")
    
    def test_get_compensation_by_employee(self, api_client):
        """GET /api/holiday-compensation?employee_id=019 - Filter by employee"""
        response = api_client.get(f"{BASE_URL}/api/holiday-compensation?employee_id=019")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        for comp in data:
            assert comp.get('employee_id') == "019"
        print(f"Found {len(data)} compensations for employee 019")
    
    def test_cleanup_test_holiday(self, api_client):
        """Cleanup - Delete test holiday"""
        holiday_id = getattr(TestHolidayCompensation, 'test_holiday_id', None)
        if holiday_id:
            api_client.delete(f"{BASE_URL}/api/holidays/{holiday_id}")
            print(f"Cleaned up test holiday: {holiday_id}")


# ============ LEAVE ACCRUAL CALCULATION TESTS ============

class TestLeaveAccrualCalculation:
    """Leave Accrual Calculation tests"""
    
    def test_calculate_leave_accrual(self, api_client):
        """GET /api/leave-accrual/calculate/{employee_id} - Calculate accrual"""
        response = api_client.get(f"{BASE_URL}/api/leave-accrual/calculate/019?month=4&year=2026")
        assert response.status_code == 200
        data = response.json()
        assert data.get('employee_id') == "019"
        assert data.get('month') == 4
        assert data.get('year') == 2026
        assert 'accruals' in data
        assert 'working_days' in data
        print(f"Accrual calculation: {len(data.get('accruals', []))} rules, {data.get('working_days')} working days")
        
        # Verify accrual structure
        for accrual in data.get('accruals', []):
            assert 'leave_type' in accrual
            assert 'earned_days' in accrual
            assert 'accrual_days' in accrual


# ============ DIRECT SHIFT BONUS TESTS ============

class TestDirectShiftBonus:
    """Direct Shift Bonus calculation tests"""
    
    def test_check_direct_shift_bonus(self, api_client):
        """GET /api/direct-shift-bonus/{employee_id} - Check bonus eligibility"""
        response = api_client.get(f"{BASE_URL}/api/direct-shift-bonus/019?month=4&year=2026")
        assert response.status_code == 200
        data = response.json()
        assert 'eligible' in data
        assert 'direct_shift_days' in data
        assert 'message' in data
        # bonus_leave_days may not be present if no roster found
        print(f"Direct shift bonus: eligible={data.get('eligible')}, days={data.get('direct_shift_days')}, message={data.get('message')}")


# ============ CLEANUP ============

class TestCleanup:
    """Cleanup test data"""
    
    def test_cleanup_bulk_roster(self, api_client):
        """Cleanup bulk roster assignments"""
        # Delete roster for May 2026 (bulk assigned)
        roster_res = api_client.get(f"{BASE_URL}/api/roster?year=2026&month=5")
        for entry in roster_res.json():
            roster_id = entry.get('roster_id')
            if roster_id:
                api_client.delete(f"{BASE_URL}/api/roster/{roster_id}")
        print("Cleaned up bulk roster assignments")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
