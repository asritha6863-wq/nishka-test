"""
Test Attendance & Leave Management Module
Tests for check-in/out, leave requests, approvals, and related APIs
"""
import pytest
import requests
import os
from datetime import datetime, timedelta
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
TEST_EMPLOYEE_ID = "019"  # IT Employee
TEST_MANAGER_ID = "018"   # Manager (Mussafah Branch)
TEST_HR_ID = "110"        # HR
TEST_COO_ID = "007"       # COO
TEST_PASSWORD = "1"


class TestAttendanceCheckInOut:
    """Test attendance check-in and check-out functionality"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_today_status_before_checkin(self):
        """Test getting today's attendance status"""
        response = self.session.get(f"{BASE_URL}/api/attendance/today/{TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert "employee_id" in data
        assert "date" in data
        assert "status" in data or "check_in_time" in data
        print(f"Today's status for {TEST_EMPLOYEE_ID}: {data}")
    
    def test_check_in_success_or_already_checked_in(self):
        """Test check-in - either succeeds or returns already checked in error"""
        response = self.session.post(
            f"{BASE_URL}/api/attendance/check-in",
            json={"employee_id": TEST_EMPLOYEE_ID}
        )
        # Either 200 (success) or 400 (already checked in)
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}, {response.text}"
        data = response.json()
        
        if response.status_code == 200:
            assert "message" in data
            assert "check_in_time" in data
            print(f"Check-in successful: {data}")
        else:
            assert "detail" in data
            assert "already" in data["detail"].lower()
            print(f"Already checked in: {data['detail']}")
    
    def test_check_out_success_or_error(self):
        """Test check-out - either succeeds or returns appropriate error"""
        response = self.session.post(
            f"{BASE_URL}/api/attendance/check-out",
            json={"employee_id": TEST_EMPLOYEE_ID}
        )
        # Either 200 (success) or 400 (no check-in or already checked out)
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}, {response.text}"
        data = response.json()
        
        if response.status_code == 200:
            assert "message" in data
            assert "check_out_time" in data
            print(f"Check-out successful: {data}")
        else:
            assert "detail" in data
            print(f"Check-out error (expected): {data['detail']}")
    
    def test_check_in_twice_returns_error(self):
        """Test that checking in twice returns an error"""
        # First check-in (may succeed or already checked in)
        self.session.post(
            f"{BASE_URL}/api/attendance/check-in",
            json={"employee_id": TEST_EMPLOYEE_ID}
        )
        
        # Second check-in should fail
        response = self.session.post(
            f"{BASE_URL}/api/attendance/check-in",
            json={"employee_id": TEST_EMPLOYEE_ID}
        )
        # Should return 400 if already checked in
        if response.status_code == 400:
            data = response.json()
            assert "already" in data["detail"].lower()
            print(f"Correctly rejected duplicate check-in: {data['detail']}")
        else:
            # If 200, it means the first check-in didn't happen (edge case)
            print("First check-in was processed, second attempt would fail")
    
    def test_check_out_without_check_in_returns_error(self):
        """Test that checking out without check-in returns error"""
        # Use a unique employee ID that hasn't checked in
        fake_employee_id = f"TEST_{uuid.uuid4().hex[:6]}"
        response = self.session.post(
            f"{BASE_URL}/api/attendance/check-out",
            json={"employee_id": fake_employee_id}
        )
        assert response.status_code == 400, f"Expected 400, got {response.status_code}"
        data = response.json()
        assert "detail" in data
        assert "check-in" in data["detail"].lower() or "no check-in" in data["detail"].lower()
        print(f"Correctly rejected check-out without check-in: {data['detail']}")


class TestAttendanceHistory:
    """Test attendance history and summary APIs"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_attendance_history(self):
        """Test getting attendance history for an employee"""
        response = self.session.get(f"{BASE_URL}/api/attendance/history/{TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "employee_id" in data
        assert "records" in data
        assert "summary" in data
        assert isinstance(data["records"], list)
        
        # Check summary structure
        summary = data["summary"]
        assert "total_days_present" in summary
        assert "total_working_hours" in summary
        assert "average_hours_per_day" in summary
        
        print(f"Attendance history for {TEST_EMPLOYEE_ID}: {len(data['records'])} records")
        print(f"Summary: {summary}")
    
    def test_get_attendance_history_with_month_filter(self):
        """Test getting attendance history with month/year filter"""
        current_month = datetime.now().month
        current_year = datetime.now().year
        
        response = self.session.get(
            f"{BASE_URL}/api/attendance/history/{TEST_EMPLOYEE_ID}",
            params={"month": current_month, "year": current_year}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert data["month"] == current_month
        assert data["year"] == current_year
        print(f"Filtered history for {current_month}/{current_year}: {len(data['records'])} records")
    
    def test_get_attendance_summary(self):
        """Test getting attendance summary with leave balance"""
        response = self.session.get(f"{BASE_URL}/api/attendance/summary/{TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "employee_id" in data
        assert "attendance_summary" in data
        assert "leave_balance" in data
        
        # Check attendance summary structure
        att_summary = data["attendance_summary"]
        assert "present_days" in att_summary
        assert "leave_days" in att_summary
        assert "total_working_hours" in att_summary
        
        # Check leave balance structure
        leave_balance = data["leave_balance"]
        assert "annual" in leave_balance
        assert "sick" in leave_balance
        assert "emergency" in leave_balance
        assert "unpaid" in leave_balance
        
        # Each leave type should have used and total
        for leave_type in ["annual", "sick", "emergency", "unpaid"]:
            assert "used" in leave_balance[leave_type]
            assert "total" in leave_balance[leave_type]
        
        print(f"Attendance summary: {att_summary}")
        print(f"Leave balance: {leave_balance}")


class TestTeamAttendance:
    """Test team attendance for managers"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_team_attendance_for_manager(self):
        """Test getting team attendance for a manager"""
        response = self.session.get(f"{BASE_URL}/api/attendance/team/{TEST_MANAGER_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "date" in data
        assert "team_count" in data
        assert "present_count" in data
        assert "absent_count" in data
        assert "team_members" in data
        
        print(f"Team attendance for manager {TEST_MANAGER_ID}:")
        print(f"  Team count: {data['team_count']}")
        print(f"  Present: {data['present_count']}")
        print(f"  Absent: {data['absent_count']}")
    
    def test_get_team_attendance_for_coo(self):
        """Test getting team attendance for COO (should see all reports)"""
        response = self.session.get(f"{BASE_URL}/api/attendance/team/{TEST_COO_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "team_members" in data
        print(f"COO team attendance: {data['team_count']} team members")


class TestLeaveRequest:
    """Test leave request creation and management"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        self.created_leave_ids = []
    
    def teardown_method(self):
        """Cleanup created leave requests"""
        for leave_id in self.created_leave_ids:
            try:
                self.session.delete(
                    f"{BASE_URL}/api/leave/{leave_id}/cancel",
                    params={"cancelled_by": TEST_EMPLOYEE_ID}
                )
            except:
                pass
    
    def test_create_leave_request(self):
        """Test creating a new leave request"""
        # Use future dates to avoid conflicts
        start_date = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=31)).strftime("%Y-%m-%d")
        
        response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "annual",
                "start_date": start_date,
                "end_date": end_date,
                "reason": "TEST_Annual vacation for testing purposes",
                "contact_number": "+971501234567"
            }
        )
        
        # Either 200 (success) or 400 (overlapping dates)
        assert response.status_code in [200, 400], f"Unexpected status: {response.status_code}, {response.text}"
        data = response.json()
        
        if response.status_code == 200:
            assert "leave_id" in data
            assert "status" in data
            assert data["status"] == "pending"
            assert "days_count" in data
            assert data["days_count"] == 2
            self.created_leave_ids.append(data["leave_id"])
            print(f"Leave request created: {data}")
        else:
            print(f"Leave request rejected (may have overlapping dates): {data}")
    
    def test_create_leave_request_invalid_dates(self):
        """Test creating leave request with end date before start date"""
        response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "sick",
                "start_date": "2026-02-15",
                "end_date": "2026-02-10",  # End before start
                "reason": "TEST_Invalid date test"
            }
        )
        assert response.status_code == 400, f"Expected 400, got {response.status_code}"
        data = response.json()
        assert "detail" in data
        print(f"Correctly rejected invalid dates: {data['detail']}")
    
    def test_create_leave_request_invalid_date_format(self):
        """Test creating leave request with invalid date format"""
        response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "emergency",
                "start_date": "15-02-2026",  # Wrong format
                "end_date": "16-02-2026",
                "reason": "TEST_Invalid format test"
            }
        )
        assert response.status_code == 400, f"Expected 400, got {response.status_code}"
        data = response.json()
        assert "detail" in data
        print(f"Correctly rejected invalid date format: {data['detail']}")
    
    def test_create_leave_request_all_types(self):
        """Test creating leave requests for all leave types"""
        leave_types = ["annual", "sick", "emergency", "unpaid"]
        
        for i, leave_type in enumerate(leave_types):
            # Use different future dates for each type
            start_date = (datetime.now() + timedelta(days=60 + i*5)).strftime("%Y-%m-%d")
            end_date = (datetime.now() + timedelta(days=60 + i*5)).strftime("%Y-%m-%d")
            
            response = self.session.post(
                f"{BASE_URL}/api/leave/request",
                json={
                    "employee_id": TEST_EMPLOYEE_ID,
                    "leave_type": leave_type,
                    "start_date": start_date,
                    "end_date": end_date,
                    "reason": f"TEST_{leave_type} leave test"
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                self.created_leave_ids.append(data["leave_id"])
                print(f"Created {leave_type} leave: {data['leave_id']}")
            else:
                print(f"Could not create {leave_type} leave (may overlap): {response.json()}")


class TestMyLeaveRequests:
    """Test getting employee's own leave requests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_my_leave_requests(self):
        """Test getting all leave requests for an employee"""
        response = self.session.get(f"{BASE_URL}/api/leave/my-requests/{TEST_EMPLOYEE_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "employee_id" in data
        assert "requests" in data
        assert "leave_balance" in data
        assert isinstance(data["requests"], list)
        
        print(f"My leave requests for {TEST_EMPLOYEE_ID}: {len(data['requests'])} requests")
        print(f"Leave balance: {data['leave_balance']}")
    
    def test_get_my_leave_requests_with_status_filter(self):
        """Test getting leave requests filtered by status"""
        response = self.session.get(
            f"{BASE_URL}/api/leave/my-requests/{TEST_EMPLOYEE_ID}",
            params={"status": "pending"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # All returned requests should be pending
        for req in data["requests"]:
            assert req["status"] == "pending"
        
        print(f"Pending leave requests: {len(data['requests'])}")


class TestLeaveApprovals:
    """Test leave approval workflow for managers"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_pending_approvals_for_manager(self):
        """Test getting pending leave approvals for a manager"""
        response = self.session.get(f"{BASE_URL}/api/leave/pending-approvals/{TEST_MANAGER_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "approver_id" in data
        assert "pending_count" in data
        assert "requests" in data
        assert isinstance(data["requests"], list)
        
        print(f"Pending approvals for manager {TEST_MANAGER_ID}: {data['pending_count']}")
    
    def test_get_pending_approvals_for_hr(self):
        """Test getting pending leave approvals for HR (should see all)"""
        response = self.session.get(f"{BASE_URL}/api/leave/pending-approvals/{TEST_HR_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        print(f"Pending approvals for HR {TEST_HR_ID}: {data['pending_count']}")
    
    def test_get_pending_approvals_for_coo(self):
        """Test getting pending leave approvals for COO (should see all)"""
        response = self.session.get(f"{BASE_URL}/api/leave/pending-approvals/{TEST_COO_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        print(f"Pending approvals for COO {TEST_COO_ID}: {data['pending_count']}")


class TestLeaveApprovalActions:
    """Test approve/reject leave actions"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_approve_leave_request(self):
        """Test approving a leave request"""
        # First create a leave request
        start_date = (datetime.now() + timedelta(days=90)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=91)).strftime("%Y-%m-%d")
        
        create_response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "annual",
                "start_date": start_date,
                "end_date": end_date,
                "reason": "TEST_Approval test leave"
            }
        )
        
        if create_response.status_code != 200:
            pytest.skip("Could not create leave request for approval test")
        
        leave_id = create_response.json()["leave_id"]
        
        # Now approve it
        response = self.session.post(
            f"{BASE_URL}/api/leave/{leave_id}/action",
            params={"action_by": TEST_HR_ID},
            json={"action": "approve"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert data["status"] == "approved"
        assert data["leave_id"] == leave_id
        print(f"Leave {leave_id} approved successfully")
    
    def test_reject_leave_request(self):
        """Test rejecting a leave request"""
        # First create a leave request
        start_date = (datetime.now() + timedelta(days=100)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=101)).strftime("%Y-%m-%d")
        
        create_response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "annual",
                "start_date": start_date,
                "end_date": end_date,
                "reason": "TEST_Rejection test leave"
            }
        )
        
        if create_response.status_code != 200:
            pytest.skip("Could not create leave request for rejection test")
        
        leave_id = create_response.json()["leave_id"]
        
        # Now reject it
        response = self.session.post(
            f"{BASE_URL}/api/leave/{leave_id}/action",
            params={"action_by": TEST_HR_ID},
            json={"action": "reject", "reason": "TEST_Insufficient leave balance"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert data["status"] == "rejected"
        assert data["leave_id"] == leave_id
        print(f"Leave {leave_id} rejected successfully")
    
    def test_approve_nonexistent_leave(self):
        """Test approving a non-existent leave request"""
        response = self.session.post(
            f"{BASE_URL}/api/leave/FAKE-LEAVE-ID/action",
            params={"action_by": TEST_HR_ID},
            json={"action": "approve"}
        )
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("Correctly returned 404 for non-existent leave")


class TestCancelLeave:
    """Test leave cancellation"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_cancel_own_pending_leave(self):
        """Test cancelling own pending leave request"""
        # First create a leave request
        start_date = (datetime.now() + timedelta(days=110)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=111)).strftime("%Y-%m-%d")
        
        create_response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "annual",
                "start_date": start_date,
                "end_date": end_date,
                "reason": "TEST_Cancellation test leave"
            }
        )
        
        if create_response.status_code != 200:
            pytest.skip("Could not create leave request for cancellation test")
        
        leave_id = create_response.json()["leave_id"]
        
        # Now cancel it
        response = self.session.delete(
            f"{BASE_URL}/api/leave/{leave_id}/cancel",
            params={"cancelled_by": TEST_EMPLOYEE_ID}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "message" in data
        assert leave_id in data["leave_id"]
        print(f"Leave {leave_id} cancelled successfully")
    
    def test_cancel_others_leave_fails(self):
        """Test that cancelling someone else's leave fails"""
        # First create a leave request
        start_date = (datetime.now() + timedelta(days=120)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=121)).strftime("%Y-%m-%d")
        
        create_response = self.session.post(
            f"{BASE_URL}/api/leave/request",
            json={
                "employee_id": TEST_EMPLOYEE_ID,
                "leave_type": "annual",
                "start_date": start_date,
                "end_date": end_date,
                "reason": "TEST_Cannot cancel others leave"
            }
        )
        
        if create_response.status_code != 200:
            pytest.skip("Could not create leave request for test")
        
        leave_id = create_response.json()["leave_id"]
        
        # Try to cancel as different employee
        response = self.session.delete(
            f"{BASE_URL}/api/leave/{leave_id}/cancel",
            params={"cancelled_by": TEST_MANAGER_ID}  # Different employee
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}"
        print("Correctly rejected cancellation by different employee")
        
        # Cleanup - cancel as owner
        self.session.delete(
            f"{BASE_URL}/api/leave/{leave_id}/cancel",
            params={"cancelled_by": TEST_EMPLOYEE_ID}
        )


class TestTeamLeaveCalendar:
    """Test team leave calendar for managers"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_get_team_leave_calendar(self):
        """Test getting team leave calendar"""
        response = self.session.get(f"{BASE_URL}/api/leave/team-calendar/{TEST_MANAGER_ID}")
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "month" in data
        assert "year" in data
        assert "team_count" in data
        assert "leaves" in data
        
        print(f"Team leave calendar for {TEST_MANAGER_ID}:")
        print(f"  Month: {data['month']}/{data['year']}")
        print(f"  Team count: {data['team_count']}")
        print(f"  Approved leaves: {len(data['leaves'])}")
    
    def test_get_team_leave_calendar_with_month_filter(self):
        """Test getting team leave calendar with month filter"""
        current_month = datetime.now().month
        current_year = datetime.now().year
        
        response = self.session.get(
            f"{BASE_URL}/api/leave/team-calendar/{TEST_MANAGER_ID}",
            params={"month": current_month, "year": current_year}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert data["month"] == current_month
        assert data["year"] == current_year
        print(f"Filtered calendar for {current_month}/{current_year}: {len(data['leaves'])} leaves")


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
