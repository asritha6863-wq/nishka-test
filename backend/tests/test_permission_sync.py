"""
Test Module Permissions Sync and Profile Picture Upload
Tests for:
1. Module Permissions Sync: Portal GET /api/module-permissions/{role} should match Frontend GET /api/my-modules/{employee_id}
2. Profile Picture Upload: POST /api/users/{employee_id}/profile-picture
"""
import pytest
import requests
import os
import base64

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_USERS = {
    'superadmin': {'employee_id': 'superadmin', 'password': '1', 'role': 'superadmin'},
    'coo': {'employee_id': '003', 'password': '1', 'role': 'coo'},
    'staff': {'employee_id': '036', 'password': '1', 'role': 'staff'},  # staff inherits from employee
    'director': {'employee_id': '057', 'password': '1', 'role': 'director'},
}


class TestModulePermissionsSync:
    """Test that module permissions from admin portal match frontend my-modules endpoint"""
    
    def test_employee_role_permissions_sync(self):
        """Portal GET /api/module-permissions/employee should match Frontend GET /api/my-modules/036"""
        # Get portal module permissions for employee role
        portal_res = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        assert portal_res.status_code == 200, f"Portal permissions failed: {portal_res.text}"
        portal_data = portal_res.json()
        portal_modules = portal_data.get('modules', {})
        
        # Get frontend my-modules for staff user 036 (staff inherits from employee)
        frontend_res = requests.get(f"{BASE_URL}/api/my-modules/036")
        assert frontend_res.status_code == 200, f"Frontend my-modules failed: {frontend_res.text}"
        frontend_data = frontend_res.json()
        frontend_modules = frontend_data.get('modules', {})
        
        print(f"Portal employee modules: {portal_modules}")
        print(f"Frontend 036 modules: {frontend_modules}")
        print(f"Frontend 036 role: {frontend_data.get('role')}")
        print(f"Frontend 036 has_overrides: {frontend_data.get('has_overrides')}")
        
        # If no overrides, modules should match
        if not frontend_data.get('has_overrides'):
            # Compare common keys
            for key in portal_modules:
                if key in frontend_modules:
                    assert portal_modules[key] == frontend_modules[key], \
                        f"Module '{key}' mismatch: portal={portal_modules[key]}, frontend={frontend_modules[key]}"
        
        print("PASS: Employee role permissions sync verified")
    
    def test_coo_role_permissions_sync(self):
        """Portal GET /api/module-permissions/coo should match Frontend GET /api/my-modules/003"""
        # Get portal module permissions for coo role
        portal_res = requests.get(f"{BASE_URL}/api/module-permissions/coo")
        assert portal_res.status_code == 200, f"Portal permissions failed: {portal_res.text}"
        portal_data = portal_res.json()
        portal_modules = portal_data.get('modules', {})
        
        # Get frontend my-modules for COO user 003
        frontend_res = requests.get(f"{BASE_URL}/api/my-modules/003")
        assert frontend_res.status_code == 200, f"Frontend my-modules failed: {frontend_res.text}"
        frontend_data = frontend_res.json()
        frontend_modules = frontend_data.get('modules', {})
        
        print(f"Portal COO modules: {portal_modules}")
        print(f"Frontend 003 modules: {frontend_modules}")
        print(f"Frontend 003 role: {frontend_data.get('role')}")
        print(f"Frontend 003 has_overrides: {frontend_data.get('has_overrides')}")
        
        # If no overrides, modules should match
        if not frontend_data.get('has_overrides'):
            for key in portal_modules:
                if key in frontend_modules:
                    assert portal_modules[key] == frontend_modules[key], \
                        f"Module '{key}' mismatch: portal={portal_modules[key]}, frontend={frontend_modules[key]}"
        
        print("PASS: COO role permissions sync verified")
    
    def test_director_role_permissions_sync(self):
        """Portal GET /api/module-permissions/director should match Frontend GET /api/my-modules/057"""
        # Get portal module permissions for director role
        portal_res = requests.get(f"{BASE_URL}/api/module-permissions/director")
        assert portal_res.status_code == 200, f"Portal permissions failed: {portal_res.text}"
        portal_data = portal_res.json()
        portal_modules = portal_data.get('modules', {})
        
        # Get frontend my-modules for Director user 057
        frontend_res = requests.get(f"{BASE_URL}/api/my-modules/057")
        assert frontend_res.status_code == 200, f"Frontend my-modules failed: {frontend_res.text}"
        frontend_data = frontend_res.json()
        frontend_modules = frontend_data.get('modules', {})
        
        print(f"Portal Director modules: {portal_modules}")
        print(f"Frontend 057 modules: {frontend_modules}")
        print(f"Frontend 057 role: {frontend_data.get('role')}")
        print(f"Frontend 057 has_overrides: {frontend_data.get('has_overrides')}")
        
        # If no overrides, modules should match
        if not frontend_data.get('has_overrides'):
            for key in portal_modules:
                if key in frontend_modules:
                    assert portal_modules[key] == frontend_modules[key], \
                        f"Module '{key}' mismatch: portal={portal_modules[key]}, frontend={frontend_modules[key]}"
        
        print("PASS: Director role permissions sync verified")
    
    def test_save_module_permissions_reflects_in_my_modules(self):
        """Saving via PUT /api/module-permissions/employee should immediately reflect in GET /api/my-modules/036"""
        # First get current employee permissions
        current_res = requests.get(f"{BASE_URL}/api/module-permissions/employee")
        assert current_res.status_code == 200
        current_modules = current_res.json().get('modules', {})
        
        # Toggle a module (forms) - save the original value
        original_forms_value = current_modules.get('forms', True)
        new_forms_value = not original_forms_value
        
        # Update the modules
        updated_modules = dict(current_modules)
        updated_modules['forms'] = new_forms_value
        
        update_res = requests.put(
            f"{BASE_URL}/api/module-permissions/employee",
            json={'modules': updated_modules}
        )
        assert update_res.status_code == 200, f"Update failed: {update_res.text}"
        
        # Verify the change reflects in my-modules for user 036
        frontend_res = requests.get(f"{BASE_URL}/api/my-modules/036")
        assert frontend_res.status_code == 200
        frontend_modules = frontend_res.json().get('modules', {})
        
        print(f"Updated forms to: {new_forms_value}")
        print(f"Frontend 036 forms value: {frontend_modules.get('forms')}")
        
        # Verify the change
        assert frontend_modules.get('forms') == new_forms_value, \
            f"Module change not reflected: expected {new_forms_value}, got {frontend_modules.get('forms')}"
        
        # Restore original value
        updated_modules['forms'] = original_forms_value
        restore_res = requests.put(
            f"{BASE_URL}/api/module-permissions/employee",
            json={'modules': updated_modules}
        )
        assert restore_res.status_code == 200
        
        print("PASS: Module permissions save reflects immediately in my-modules")


class TestProfilePictureUpload:
    """Test profile picture upload functionality"""
    
    def test_upload_profile_picture_success(self):
        """POST /api/users/{employee_id}/profile-picture with image file returns success + base64 data URI"""
        # Create a small test image (1x1 red pixel PNG)
        # This is a minimal valid PNG file
        png_data = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=='
        )
        
        files = {
            'file': ('test_image.png', png_data, 'image/png')
        }
        
        res = requests.post(
            f"{BASE_URL}/api/users/superadmin/profile-picture",
            files=files
        )
        
        assert res.status_code == 200, f"Upload failed: {res.text}"
        data = res.json()
        
        assert data.get('success') == True, "Response should have success=true"
        assert 'profile_picture' in data, "Response should contain profile_picture"
        assert data['profile_picture'].startswith('data:image/'), \
            f"Profile picture should be a data URI, got: {data['profile_picture'][:50]}..."
        
        print(f"Upload successful, profile_picture starts with: {data['profile_picture'][:50]}...")
        print("PASS: Profile picture upload returns success + base64 data URI")
    
    def test_uploaded_picture_persists_in_user_response(self):
        """Uploaded picture persists in GET /api/users response"""
        # First upload a picture
        png_data = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=='
        )
        
        files = {
            'file': ('test_image.png', png_data, 'image/png')
        }
        
        upload_res = requests.post(
            f"{BASE_URL}/api/users/superadmin/profile-picture",
            files=files
        )
        assert upload_res.status_code == 200
        uploaded_picture = upload_res.json().get('profile_picture')
        
        # Now get the user and verify the picture is there
        user_res = requests.get(f"{BASE_URL}/api/users/superadmin")
        assert user_res.status_code == 200, f"Get user failed: {user_res.text}"
        user_data = user_res.json()
        
        assert 'profile_picture' in user_data, "User response should contain profile_picture"
        assert user_data['profile_picture'] == uploaded_picture, \
            "Profile picture in user response should match uploaded picture"
        
        print("PASS: Uploaded picture persists in GET /api/users response")
    
    def test_upload_rejects_large_files(self):
        """Upload should reject files larger than 2MB"""
        # Create a file larger than 2MB (2.1MB of zeros)
        large_data = b'\x00' * (2 * 1024 * 1024 + 100000)
        
        files = {
            'file': ('large_image.png', large_data, 'image/png')
        }
        
        res = requests.post(
            f"{BASE_URL}/api/users/superadmin/profile-picture",
            files=files
        )
        
        # Should return 400 for too large file
        assert res.status_code == 400, f"Expected 400 for large file, got {res.status_code}"
        assert 'too large' in res.text.lower() or '2mb' in res.text.lower(), \
            f"Error message should mention size limit: {res.text}"
        
        print("PASS: Upload correctly rejects files larger than 2MB")
    
    def test_upload_rejects_non_image_files(self):
        """Upload should reject non-image files"""
        files = {
            'file': ('test.txt', b'This is not an image', 'text/plain')
        }
        
        res = requests.post(
            f"{BASE_URL}/api/users/superadmin/profile-picture",
            files=files
        )
        
        # Should return 400 for non-image file
        assert res.status_code == 400, f"Expected 400 for non-image file, got {res.status_code}"
        assert 'image' in res.text.lower(), f"Error message should mention image: {res.text}"
        
        print("PASS: Upload correctly rejects non-image files")
    
    def test_upload_for_nonexistent_user_returns_404(self):
        """Upload for non-existent user should return 404"""
        png_data = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=='
        )
        
        files = {
            'file': ('test_image.png', png_data, 'image/png')
        }
        
        res = requests.post(
            f"{BASE_URL}/api/users/NONEXISTENT_USER_12345/profile-picture",
            files=files
        )
        
        assert res.status_code == 404, f"Expected 404 for non-existent user, got {res.status_code}"
        
        print("PASS: Upload for non-existent user returns 404")


class TestSuperAdminModulePermissions:
    """Test that superadmin always has full access"""
    
    def test_superadmin_has_all_modules_enabled(self):
        """SuperAdmin should have all modules enabled"""
        res = requests.get(f"{BASE_URL}/api/my-modules/superadmin")
        assert res.status_code == 200
        data = res.json()
        
        assert data.get('role') == 'superadmin'
        modules = data.get('modules', {})
        
        # SuperAdmin should have all modules enabled
        for key, value in modules.items():
            assert value == True, f"SuperAdmin should have {key} enabled, got {value}"
        
        print(f"SuperAdmin modules: {modules}")
        print("PASS: SuperAdmin has all modules enabled")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
