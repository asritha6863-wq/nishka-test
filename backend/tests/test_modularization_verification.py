"""
Modularization Verification Tests
=================================
This test file verifies that all API endpoints continue to work correctly
after the server.py monolith (11,000 lines) was split into:
- 21 route files in /app/backend/routes/
- 7 helper files in /app/backend/helpers/
- 81-line server.py

Tests cover all major endpoints across all route modules.
"""

import pytest
import requests
import os
from datetime import datetime

# Get BASE_URL from environment
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    # Fallback for local testing
    BASE_URL = "https://employee-mgmt-portal-1.preview.emergentagent.com"


class TestHealthCheck:
    """Test health endpoint - server.py"""
    
    def test_api_health(self):
        """GET /api/health - returns status=healthy database=connected"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200, f"Health check failed: {response.text}"
        data = response.json()
        assert data.get("status") == "healthy", f"Expected healthy status, got: {data}"
        assert data.get("database") == "connected", f"Expected connected database, got: {data}"
        print(f"✓ Health check passed: {data}")


class TestAuthRoutes:
    """Test auth endpoints - routes/auth.py"""
    
    def test_login_superadmin(self):
        """POST /api/login with superadmin/test123 - returns user data with role=superadmin"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "test123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "user" in data, f"No user in response: {data}"
        assert data["user"].get("role") == "superadmin", f"Expected superadmin role, got: {data['user'].get('role')}"
        print(f"✓ Superadmin login passed: role={data['user'].get('role')}")
    
    def test_login_hr(self):
        """POST /api/login with HR001/test123 - login works for non-admin"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "HR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"HR login failed: {response.text}"
        data = response.json()
        assert "user" in data, f"No user in response: {data}"
        print(f"✓ HR login passed: role={data['user'].get('role')}")
    
    def test_login_invalid_credentials(self):
        """POST /api/login with invalid credentials - returns error"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "invalid_user",
            "password": "wrong_password"
        })
        assert response.status_code == 401, f"Expected 401 for invalid credentials, got: {response.status_code}"
        print(f"✓ Invalid login correctly rejected with 401")


class TestUserRoutes:
    """Test user endpoints - routes/users.py"""
    
    def test_get_all_users(self):
        """GET /api/users - returns list of users (expect 52+)"""
        response = requests.get(f"{BASE_URL}/api/users")
        assert response.status_code == 200, f"Get users failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        assert len(data) >= 50, f"Expected 50+ users, got: {len(data)}"
        print(f"✓ Get users passed: {len(data)} users found")
    
    def test_get_user_by_id(self):
        """GET /api/users/EMP001 - returns specific user"""
        response = requests.get(f"{BASE_URL}/api/users/EMP001")
        assert response.status_code == 200, f"Get user failed: {response.text}"
        data = response.json()
        assert data.get("employee_id") == "EMP001", f"Expected EMP001, got: {data.get('employee_id')}"
        print(f"✓ Get user by ID passed: {data.get('name')}")


class TestBranchRoutes:
    """Test branch endpoints - routes/branches.py"""
    
    def test_get_branches(self):
        """GET /api/branches - returns list of branches (expect 10)"""
        response = requests.get(f"{BASE_URL}/api/branches")
        assert response.status_code == 200, f"Get branches failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        assert len(data) >= 8, f"Expected 8+ branches, got: {len(data)}"
        print(f"✓ Get branches passed: {len(data)} branches found")


class TestDepartmentRoutes:
    """Test department endpoints - routes/departments.py"""
    
    def test_get_departments(self):
        """GET /api/departments - returns list of departments (expect 14)"""
        response = requests.get(f"{BASE_URL}/api/departments")
        assert response.status_code == 200, f"Get departments failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        assert len(data) >= 10, f"Expected 10+ departments, got: {len(data)}"
        print(f"✓ Get departments passed: {len(data)} departments found")


class TestDesignationRoutes:
    """Test designation endpoints - routes/designations.py"""
    
    def test_get_designations(self):
        """GET /api/designations - returns designations list (expect 24+)"""
        response = requests.get(f"{BASE_URL}/api/designations")
        assert response.status_code == 200, f"Get designations failed: {response.text}"
        data = response.json()
        assert "designations" in data, f"No designations key in response: {data.keys()}"
        assert len(data["designations"]) >= 20, f"Expected 20+ designations, got: {len(data['designations'])}"
        print(f"✓ Get designations passed: {len(data['designations'])} designations found")


class TestFormRoutes:
    """Test form endpoints - routes/forms.py"""
    
    def test_get_forms(self):
        """GET /api/forms - returns list of forms"""
        response = requests.get(f"{BASE_URL}/api/forms")
        assert response.status_code == 200, f"Get forms failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get forms passed: {len(data)} forms found")


class TestSOPRoutes:
    """Test SOP endpoints - routes/sops.py"""
    
    def test_get_sops(self):
        """GET /api/sops - returns list of SOPs"""
        response = requests.get(f"{BASE_URL}/api/sops")
        assert response.status_code == 200, f"Get SOPs failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get SOPs passed: {len(data)} SOPs found")
    
    def test_get_daily_tasks(self):
        """GET /api/sops/daily-tasks/EMP001 - returns daily tasks"""
        response = requests.get(f"{BASE_URL}/api/sops/daily-tasks/EMP001")
        assert response.status_code == 200, f"Get daily tasks failed: {response.text}"
        data = response.json()
        assert "tasks" in data, f"No tasks key in response: {data.keys()}"
        print(f"✓ Get daily tasks passed: {len(data.get('tasks', []))} tasks found")


class TestTicketRoutes:
    """Test ticket endpoints - routes/tickets.py"""
    
    def test_get_tickets(self):
        """GET /api/tickets - returns list of tickets"""
        response = requests.get(f"{BASE_URL}/api/tickets")
        assert response.status_code == 200, f"Get tickets failed: {response.text}"
        data = response.json()
        assert "tickets" in data, f"No tickets key in response: {data.keys()}"
        print(f"✓ Get tickets passed: {data.get('total', len(data.get('tickets', [])))} tickets found")
    
    def test_get_ticket_categories(self):
        """GET /api/ticket-categories - returns 9 categories"""
        response = requests.get(f"{BASE_URL}/api/ticket-categories")
        assert response.status_code == 200, f"Get ticket categories failed: {response.text}"
        data = response.json()
        assert isinstance(data, dict), f"Expected dict, got: {type(data)}"
        assert len(data) >= 9, f"Expected 9 categories, got: {len(data)}"
        print(f"✓ Get ticket categories passed: {len(data)} categories found")
    
    def test_get_ticket_tab_counts(self):
        """GET /api/tickets/tab-counts/EMP001 - returns tab counts"""
        response = requests.get(f"{BASE_URL}/api/tickets/tab-counts/EMP001?role=employee")
        assert response.status_code == 200, f"Get tab counts failed: {response.text}"
        data = response.json()
        assert "my-tickets" in data, f"No my-tickets key in response: {data.keys()}"
        print(f"✓ Get ticket tab counts passed: {data}")


class TestSchemeRoutes:
    """Test scheme incentive endpoints - routes/schemes.py"""
    
    def test_get_scheme_incentives(self):
        """GET /api/scheme-incentives - returns scheme records"""
        response = requests.get(f"{BASE_URL}/api/scheme-incentives")
        assert response.status_code == 200, f"Get scheme incentives failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get scheme incentives passed: {len(data)} records found")


class TestPermissionRoutes:
    """Test permission endpoints - routes/permissions.py"""
    
    def test_get_my_modules(self):
        """GET /api/my-modules/superadmin - returns role and modules (13 modules)"""
        response = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert response.status_code == 200, f"Get my modules failed: {response.text}"
        data = response.json()
        assert "modules" in data, f"No modules key in response: {data.keys()}"
        assert data.get("role") == "superadmin", f"Expected superadmin role, got: {data.get('role')}"
        modules = data.get("modules", {})
        enabled_count = sum(1 for v in modules.values() if v)
        assert enabled_count >= 10, f"Expected 10+ enabled modules, got: {enabled_count}"
        print(f"✓ Get my modules passed: {enabled_count} modules enabled for superadmin")
    
    def test_get_permissions(self):
        """GET /api/permissions - returns RBAC roles list (8 roles)"""
        response = requests.get(f"{BASE_URL}/api/permissions")
        assert response.status_code == 200, f"Get permissions failed: {response.text}"
        data = response.json()
        assert isinstance(data, dict), f"Expected dict, got: {type(data)}"
        assert len(data) >= 8, f"Expected 8 roles, got: {len(data)}"
        print(f"✓ Get permissions passed: {len(data)} roles found")
    
    def test_get_roles(self):
        """GET /api/roles - returns roles list (8 roles)"""
        response = requests.get(f"{BASE_URL}/api/roles")
        assert response.status_code == 200, f"Get roles failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        assert len(data) >= 8, f"Expected 8 roles, got: {len(data)}"
        print(f"✓ Get roles passed: {len(data)} roles found")


class TestNotificationRoutes:
    """Test notification endpoints - routes/notifications.py"""
    
    def test_get_notifications(self):
        """GET /api/notifications/superadmin - returns notifications"""
        response = requests.get(f"{BASE_URL}/api/notifications/superadmin")
        assert response.status_code == 200, f"Get notifications failed: {response.text}"
        data = response.json()
        assert "notifications" in data or "unread_count" in data, f"Unexpected response format: {data.keys()}"
        print(f"✓ Get notifications passed: {data.get('unread_count', 0)} unread")


class TestSettingsRoutes:
    """Test settings endpoints - routes/settings.py"""
    
    def test_get_score_weights(self):
        """GET /api/settings/score-weights - returns score weights for roles"""
        response = requests.get(f"{BASE_URL}/api/settings/score-weights")
        assert response.status_code == 200, f"Get score weights failed: {response.text}"
        data = response.json()
        assert "weights" in data, f"No weights key in response: {data.keys()}"
        print(f"✓ Get score weights passed: {list(data.get('weights', {}).keys())}")
    
    def test_get_sla_settings(self):
        """GET /api/settings/sla - returns SLA priorities config"""
        response = requests.get(f"{BASE_URL}/api/settings/sla")
        assert response.status_code == 200, f"Get SLA settings failed: {response.text}"
        data = response.json()
        assert "priorities" in data, f"No priorities key in response: {data.keys()}"
        print(f"✓ Get SLA settings passed: {list(data.get('priorities', {}).keys())}")


class TestAuditRoutes:
    """Test audit endpoints - routes/audit.py"""
    
    def test_get_audit_log(self):
        """GET /api/audit-log?limit=3 - returns audit log entries"""
        response = requests.get(f"{BASE_URL}/api/audit-log?limit=3")
        assert response.status_code == 200, f"Get audit log failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get audit log passed: {len(data)} entries found")
    
    def test_get_login_report(self):
        """GET /api/audit-log/login-report?days=7 - returns login report with total_logins"""
        response = requests.get(f"{BASE_URL}/api/audit-log/login-report?days=7")
        assert response.status_code == 200, f"Get login report failed: {response.text}"
        data = response.json()
        assert "total_logins" in data, f"No total_logins key in response: {data.keys()}"
        print(f"✓ Get login report passed: {data.get('total_logins')} total logins")


class TestReportRoutes:
    """Test report/admin endpoints - routes/reports.py"""
    
    def test_get_admin_stats(self):
        """GET /api/admin/stats - returns totalUsers and totalForms"""
        response = requests.get(f"{BASE_URL}/api/admin/stats")
        assert response.status_code == 200, f"Get admin stats failed: {response.text}"
        data = response.json()
        assert "totalUsers" in data, f"No totalUsers key in response: {data.keys()}"
        assert "totalForms" in data, f"No totalForms key in response: {data.keys()}"
        print(f"✓ Get admin stats passed: {data.get('totalUsers')} users, {data.get('totalForms')} forms")


class TestResponseRoutes:
    """Test response/dashboard endpoints - routes/responses.py"""
    
    def test_get_hr_dashboard(self):
        """GET /api/dashboard/hr - returns employee_stats, organization, assessment_stats"""
        response = requests.get(f"{BASE_URL}/api/dashboard/hr")
        assert response.status_code == 200, f"Get HR dashboard failed: {response.text}"
        data = response.json()
        assert "employee_stats" in data, f"No employee_stats key in response: {data.keys()}"
        assert "organization" in data, f"No organization key in response: {data.keys()}"
        assert "assessment_stats" in data, f"No assessment_stats key in response: {data.keys()}"
        print(f"✓ Get HR dashboard passed: {data['employee_stats'].get('total', 0)} total employees")
    
    def test_get_employee_dashboard(self):
        """GET /api/dashboard/employee/EMP001 - returns total_assigned, submitted, pending"""
        response = requests.get(f"{BASE_URL}/api/dashboard/employee/EMP001")
        assert response.status_code == 200, f"Get employee dashboard failed: {response.text}"
        data = response.json()
        assert "total_assigned" in data, f"No total_assigned key in response: {data.keys()}"
        assert "submitted" in data, f"No submitted key in response: {data.keys()}"
        assert "pending" in data, f"No pending key in response: {data.keys()}"
        print(f"✓ Get employee dashboard passed: {data.get('total_assigned')} assigned, {data.get('pending')} pending")
    
    def test_get_employee_responses(self):
        """GET /api/responses/employee/EMP001 - returns list of responses"""
        response = requests.get(f"{BASE_URL}/api/responses/employee/EMP001")
        assert response.status_code == 200, f"Get employee responses failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get employee responses passed: {len(data)} responses found")
    
    def test_get_pending_responses(self):
        """GET /api/responses/pending/MGR001 - returns pending review items"""
        response = requests.get(f"{BASE_URL}/api/responses/pending/MGR001")
        assert response.status_code == 200, f"Get pending responses failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get pending responses passed: {len(data)} pending items")


class TestSalesRoutes:
    """Test sales endpoints - routes/sales.py"""
    
    def test_get_employee_sales(self):
        """GET /api/sales/employee/EMP001 - returns sales data with keys"""
        response = requests.get(f"{BASE_URL}/api/sales/employee/EMP001")
        assert response.status_code == 200, f"Get employee sales failed: {response.text}"
        data = response.json()
        assert "employee_id" in data, f"No employee_id key in response: {data.keys()}"
        assert "total_sales" in data, f"No total_sales key in response: {data.keys()}"
        print(f"✓ Get employee sales passed: total_sales={data.get('total_sales')}")


class TestTargetRoutes:
    """Test target endpoints - routes/targets.py"""
    
    def test_get_employee_targets(self):
        """GET /api/targets/employee/EMP001 - returns targets list"""
        response = requests.get(f"{BASE_URL}/api/targets/employee/EMP001")
        assert response.status_code == 200, f"Get employee targets failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get employee targets passed: {len(data)} targets found")


class TestTaskRoutes:
    """Test task endpoints - routes/tasks.py"""
    
    def test_get_my_tasks(self):
        """GET /api/tasks/my-tasks/EMP001 - returns task list"""
        response = requests.get(f"{BASE_URL}/api/tasks/my-tasks/EMP001")
        assert response.status_code == 200, f"Get my tasks failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got: {type(data)}"
        print(f"✓ Get my tasks passed: {len(data)} tasks found")


class TestPortalRoutes:
    """Test portal endpoints - routes/portal.py"""
    
    def test_get_portal(self):
        """GET /api/portal - returns 200 HTML response"""
        response = requests.get(f"{BASE_URL}/api/portal")
        assert response.status_code == 200, f"Get portal failed: {response.status_code}"
        assert "text/html" in response.headers.get("content-type", ""), f"Expected HTML, got: {response.headers.get('content-type')}"
        print(f"✓ Get portal passed: HTML response received")


class TestAdditionalLogins:
    """Test additional login scenarios"""
    
    def test_login_employee(self):
        """POST /api/login with EMP001/test123"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "EMP001",
            "password": "test123"
        })
        assert response.status_code == 200, f"Employee login failed: {response.text}"
        data = response.json()
        assert data["user"].get("role") == "employee", f"Expected employee role, got: {data['user'].get('role')}"
        print(f"✓ Employee login passed: role={data['user'].get('role')}")
    
    def test_login_manager(self):
        """POST /api/login with MGR001/test123"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "MGR001",
            "password": "test123"
        })
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        data = response.json()
        assert data["user"].get("role") == "manager", f"Expected manager role, got: {data['user'].get('role')}"
        print(f"✓ Manager login passed: role={data['user'].get('role')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
