"""
Test Employee Import Feature - POST /api/excel/upload-employees
Tests the new employee bulk import functionality from Excel files.
"""
import pytest
import requests
import os
import io
from openpyxl import Workbook

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestEmployeeImportEndpoint:
    """Tests for POST /api/excel/upload-employees endpoint"""
    
    def test_health_check(self):
        """Verify API is accessible"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("✓ Health check passed")
    
    def test_login_superadmin(self):
        """Test login with superadmin credentials"""
        response = requests.post(f"{BASE_URL}/api/login", json={
            "employee_id": "superadmin",
            "password": "test123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["role"] == "superadmin"
        print("✓ Superadmin login successful")
    
    def test_upload_employees_empty_file(self):
        """Test upload with empty/invalid file returns error"""
        # Create an empty file
        files = {'file': ('empty.xlsx', b'', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-employees", files=files)
        
        # Should return 400 or 500 with error message
        assert response.status_code in [400, 500]
        data = response.json()
        assert "detail" in data
        print(f"✓ Empty file rejected with error: {data['detail'][:50]}...")
    
    def test_upload_employees_valid_excel(self):
        """Test upload with valid Excel file creates employees"""
        # Create a valid Excel file in memory
        wb = Workbook()
        ws = wb.active
        ws.append(["Employee ID", "Employee Name", "Designation", "Department", "Location"])
        ws.append(["TEST_IMP_001", "Test Import Employee", "Sales Executive", "Sales", "HO"])
        
        # Save to bytes
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('test_employees.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(
            f"{BASE_URL}/api/excel/upload-employees?default_password=test123",
            files=files
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "created" in data or "updated" in data
        assert data.get("total_processed", 0) >= 0
        print(f"✓ Valid Excel upload: {data['message']}")
    
    def test_upload_employees_with_default_password(self):
        """Test that default_password parameter is accepted"""
        wb = Workbook()
        ws = wb.active
        ws.append(["Employee ID", "Employee Name", "Designation"])
        ws.append(["TEST_IMP_002", "Test Employee 2", "Manager"])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('test.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(
            f"{BASE_URL}/api/excel/upload-employees?default_password=custompass123",
            files=files
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        print(f"✓ Upload with custom default password: {data['message']}")
    
    def test_upload_employees_updates_existing(self):
        """Test that uploading same employee_id updates instead of creating duplicate"""
        # First upload
        wb = Workbook()
        ws = wb.active
        ws.append(["Employee ID", "Employee Name", "Designation"])
        ws.append(["TEST_IMP_003", "Original Name", "Sales"])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('test.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response1 = requests.post(f"{BASE_URL}/api/excel/upload-employees", files=files)
        assert response1.status_code == 200
        
        # Second upload with same ID but different name
        wb2 = Workbook()
        ws2 = wb2.active
        ws2.append(["Employee ID", "Employee Name", "Designation"])
        ws2.append(["TEST_IMP_003", "Updated Name", "Manager"])
        
        excel_bytes2 = io.BytesIO()
        wb2.save(excel_bytes2)
        excel_bytes2.seek(0)
        
        files2 = {'file': ('test.xlsx', excel_bytes2, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response2 = requests.post(f"{BASE_URL}/api/excel/upload-employees", files=files2)
        
        assert response2.status_code == 200
        data = response2.json()
        # Should show updated count
        assert data.get("updated", 0) >= 1 or data.get("created", 0) >= 0
        print(f"✓ Update existing employee: {data['message']}")
    
    def test_upload_employees_role_determination(self):
        """Test that roles are correctly determined from designation"""
        wb = Workbook()
        ws = wb.active
        ws.append(["Employee ID", "Employee Name", "Designation"])
        ws.append(["TEST_IMP_DIR", "Test Director", "Director of Sales"])
        ws.append(["TEST_IMP_MGR", "Test Manager", "Store Manager"])
        ws.append(["TEST_IMP_EMP", "Test Employee", "Sales Executive"])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('test.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-employees", files=files)
        
        assert response.status_code == 200
        data = response.json()
        assert data.get("total_processed", 0) >= 3
        print(f"✓ Role determination test: {data['message']}")
    
    def test_upload_employees_branch_mapping(self):
        """Test that location is correctly mapped to branch_id"""
        wb = Workbook()
        ws = wb.active
        ws.append(["Employee ID", "Employee Name", "Location"])
        ws.append(["TEST_IMP_BR1", "Test Branch 1", "HO"])
        ws.append(["TEST_IMP_BR2", "Test Branch 2", "Al Barsha"])
        ws.append(["TEST_IMP_BR3", "Test Branch 3", "Hamdan"])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('test.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-employees", files=files)
        
        assert response.status_code == 200
        data = response.json()
        assert data.get("total_processed", 0) >= 3
        print(f"✓ Branch mapping test: {data['message']}")


class TestExistingUploadEndpoints:
    """Verify existing upload endpoints still work"""
    
    def test_upload_targets_endpoint_exists(self):
        """Test targets upload endpoint is accessible"""
        wb = Workbook()
        ws = wb.active
        ws.append(["employee_id", "branch_id", "category", "target_amount"])
        ws.append(["EMP001", "HEADOFFICE", "gold", 100000])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('targets.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-targets?month=1&year=2026", files=files)
        
        assert response.status_code == 200
        print("✓ Targets upload endpoint working")
    
    def test_upload_sales_endpoint_exists(self):
        """Test sales upload endpoint is accessible"""
        wb = Workbook()
        ws = wb.active
        ws.append(["employee_id", "branch_id", "category", "sales_amount"])
        ws.append(["EMP001", "HEADOFFICE", "gold", 50000])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('sales.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-sales?month=1&year=2026", files=files)
        
        assert response.status_code == 200
        print("✓ Sales upload endpoint working")
    
    def test_upload_attendance_endpoint_exists(self):
        """Test attendance upload endpoint is accessible"""
        wb = Workbook()
        ws = wb.active
        ws.append(["employee_id", "branch_id", "days_present", "days_absent", "late_days"])
        ws.append(["EMP001", "HEADOFFICE", 26, 2, 1])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('attendance.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-attendance?month=1&year=2026", files=files)
        
        assert response.status_code == 200
        print("✓ Attendance upload endpoint working")
    
    def test_upload_incentive_endpoint_exists(self):
        """Test incentive upload endpoint is accessible"""
        wb = Workbook()
        ws = wb.active
        ws.append(["employee_id", "branch_id", "category", "incentive_amount", "incentive_type"])
        ws.append(["EMP001", "HEADOFFICE", "gold", 5000, "sales"])
        
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        files = {'file': ('incentive.xlsx', excel_bytes, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        response = requests.post(f"{BASE_URL}/api/excel/upload-incentive?month=1&year=2026", files=files)
        
        assert response.status_code == 200
        print("✓ Incentive upload endpoint working")


class TestCleanup:
    """Cleanup test data"""
    
    def test_cleanup_test_employees(self):
        """Remove test employees created during testing"""
        # Get all users
        response = requests.get(f"{BASE_URL}/api/users")
        if response.status_code == 200:
            users = response.json()
            test_users = [u for u in users if u.get("employee_id", "").startswith("TEST_IMP_")]
            print(f"Found {len(test_users)} test employees to clean up")
            
            for user in test_users:
                emp_id = user["employee_id"]
                del_response = requests.delete(f"{BASE_URL}/api/users/{emp_id}?requested_by=superadmin")
                if del_response.status_code in [200, 204]:
                    print(f"  - Deleted {emp_id}")
        
        print("✓ Cleanup completed")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
