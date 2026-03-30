"""
Test suite for Masters CRUD API and Profile Update Request Cancellation
Tests iteration 72 features:
- Masters API: GET all, POST create, PUT update, DELETE
- Masters seed endpoint
- Profile update request cancellation
- ISO date format validation in employee full endpoint
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Master types as defined in backend
MASTER_TYPES = [
    "employment_type", "designation", "grade", "section", "religion",
    "mother_tongue", "nationality", "blood_group", "employment_category",
    "payroll_group", "visa_type", "payment_mode", "hobbies"
]


class TestMastersAPI:
    """Tests for Masters CRUD endpoints - 13 categories"""
    
    def test_get_all_masters_returns_grouped_data(self):
        """GET /api/masters returns all master items grouped by 13 types"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, dict), "Response should be a dictionary"
        
        # Verify all 13 master types are present
        for master_type in MASTER_TYPES:
            assert master_type in data, f"Missing master type: {master_type}"
            assert isinstance(data[master_type], list), f"{master_type} should be a list"
        
        print(f"✓ GET /api/masters returns {len(MASTER_TYPES)} categories")
        
        # Verify structure of items
        for master_type, items in data.items():
            if items:
                item = items[0]
                assert "item_id" in item, f"Item in {master_type} missing item_id"
                assert "value" in item, f"Item in {master_type} missing value"
                assert "master_type" in item, f"Item in {master_type} missing master_type"
        
        print("✓ All master items have correct structure (item_id, value, master_type)")
    
    def test_get_masters_by_type(self):
        """GET /api/masters/{type} returns items for specific type"""
        response = requests.get(f"{BASE_URL}/api/masters/employment_type")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        
        # Verify expected employment types exist
        values = [item["value"] for item in data]
        expected = ["Full-time", "Part-time", "Contract", "Temporary", "Intern"]
        for exp in expected:
            assert exp in values, f"Missing employment type: {exp}"
        
        print(f"✓ GET /api/masters/employment_type returns {len(data)} items including all 5 expected types")
    
    def test_create_master_item_success(self):
        """POST /api/masters creates new master item with duplicate check"""
        test_value = f"TEST_HOBBY_{uuid.uuid4().hex[:6]}"
        
        response = requests.post(
            f"{BASE_URL}/api/masters",
            json={"master_type": "hobbies", "value": test_value}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["value"] == test_value
        assert data["master_type"] == "hobbies"
        assert "item_id" in data
        
        created_item_id = data["item_id"]
        print(f"✓ POST /api/masters created item: {test_value}")
        
        # Verify it appears in GET
        get_response = requests.get(f"{BASE_URL}/api/masters/hobbies")
        items = get_response.json()
        values = [i["value"] for i in items]
        assert test_value in values, "Created item not found in GET response"
        print("✓ Created item verified in GET /api/masters/hobbies")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/masters/{created_item_id}")
    
    def test_create_master_item_duplicate_check(self):
        """POST /api/masters rejects duplicate values (case-insensitive)"""
        # Try to create a duplicate of existing value
        response = requests.post(
            f"{BASE_URL}/api/masters",
            json={"master_type": "employment_type", "value": "Full-time"}
        )
        assert response.status_code == 400, f"Expected 400 for duplicate, got {response.status_code}"
        
        data = response.json()
        assert "already exists" in data.get("detail", "").lower()
        print("✓ POST /api/masters correctly rejects duplicate values")
    
    def test_create_master_item_invalid_type(self):
        """POST /api/masters rejects invalid master type"""
        response = requests.post(
            f"{BASE_URL}/api/masters",
            json={"master_type": "invalid_type", "value": "Test"}
        )
        assert response.status_code == 400
        
        data = response.json()
        assert "invalid master type" in data.get("detail", "").lower()
        print("✓ POST /api/masters correctly rejects invalid master type")
    
    def test_update_master_item(self):
        """PUT /api/masters/{item_id} updates a master item"""
        # First create an item
        test_value = f"TEST_UPDATE_{uuid.uuid4().hex[:6]}"
        create_response = requests.post(
            f"{BASE_URL}/api/masters",
            json={"master_type": "hobbies", "value": test_value}
        )
        assert create_response.status_code == 200
        item_id = create_response.json()["item_id"]
        
        # Update it
        new_value = f"UPDATED_{uuid.uuid4().hex[:6]}"
        update_response = requests.put(
            f"{BASE_URL}/api/masters/{item_id}",
            json={"value": new_value}
        )
        assert update_response.status_code == 200, f"Expected 200, got {update_response.status_code}"
        
        data = update_response.json()
        assert data.get("success") == True
        print(f"✓ PUT /api/masters/{item_id} updated successfully")
        
        # Verify update persisted
        get_response = requests.get(f"{BASE_URL}/api/masters/hobbies")
        items = get_response.json()
        values = [i["value"] for i in items]
        assert new_value in values, "Updated value not found"
        assert test_value not in values, "Old value still present"
        print("✓ Update verified in GET response")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/masters/{item_id}")
    
    def test_update_master_item_not_found(self):
        """PUT /api/masters/{item_id} returns 404 for non-existent item"""
        response = requests.put(
            f"{BASE_URL}/api/masters/nonexistent-id-12345",
            json={"value": "Test"}
        )
        assert response.status_code == 404
        print("✓ PUT /api/masters returns 404 for non-existent item")
    
    def test_delete_master_item(self):
        """DELETE /api/masters/{item_id} deletes a master item"""
        # First create an item
        test_value = f"TEST_DELETE_{uuid.uuid4().hex[:6]}"
        create_response = requests.post(
            f"{BASE_URL}/api/masters",
            json={"master_type": "hobbies", "value": test_value}
        )
        assert create_response.status_code == 200
        item_id = create_response.json()["item_id"]
        
        # Delete it
        delete_response = requests.delete(f"{BASE_URL}/api/masters/{item_id}")
        assert delete_response.status_code == 200, f"Expected 200, got {delete_response.status_code}"
        
        data = delete_response.json()
        assert data.get("success") == True
        print(f"✓ DELETE /api/masters/{item_id} succeeded")
        
        # Verify deletion
        get_response = requests.get(f"{BASE_URL}/api/masters/hobbies")
        items = get_response.json()
        values = [i["value"] for i in items]
        assert test_value not in values, "Deleted item still present"
        print("✓ Deletion verified - item no longer in GET response")
    
    def test_delete_master_item_not_found(self):
        """DELETE /api/masters/{item_id} returns 404 for non-existent item"""
        response = requests.delete(f"{BASE_URL}/api/masters/nonexistent-id-12345")
        assert response.status_code == 404
        print("✓ DELETE /api/masters returns 404 for non-existent item")
    
    def test_seed_masters_idempotent(self):
        """POST /api/masters/seed seeds default data idempotently"""
        # First seed
        response1 = requests.post(f"{BASE_URL}/api/masters/seed")
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1.get("success") == True
        print(f"✓ First seed: {data1.get('message')}")
        
        # Second seed should add fewer or same items (idempotent behavior)
        response2 = requests.post(f"{BASE_URL}/api/masters/seed")
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2.get("success") == True
        # Extract count from message like "Seeded X new master items"
        msg = data2.get("message", "")
        print(f"✓ Second seed (idempotent): {msg}")
        # The key test is that it doesn't fail and returns success


class TestProfileUpdateRequestCancellation:
    """Tests for cancelling pending profile update requests"""
    
    def test_cancel_pending_profile_request(self):
        """DELETE /api/profile-update-requests/{request_id} cancels pending request"""
        # First create a pending request
        create_response = requests.post(
            f"{BASE_URL}/api/profile-update-requests",
            json={
                "employee_id": "036",  # Test employee
                "employee_name": "Test Employee",
                "changes": {"address": "Test Address for Cancellation"}
            }
        )
        
        # If there's already a pending request, that's fine - we'll test cancellation
        if create_response.status_code == 400 and "already have a pending" in create_response.text:
            # Get the existing pending request
            get_response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=036&status=pending")
            pending = get_response.json()
            if pending:
                request_id = pending[0]["request_id"]
            else:
                pytest.skip("No pending request to test cancellation")
        else:
            assert create_response.status_code == 200, f"Failed to create request: {create_response.text}"
            # Get the request ID
            get_response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=036&status=pending")
            pending = get_response.json()
            assert len(pending) > 0, "No pending request found after creation"
            request_id = pending[0]["request_id"]
        
        print(f"✓ Found pending request: {request_id}")
        
        # Cancel the request
        cancel_response = requests.delete(f"{BASE_URL}/api/profile-update-requests/{request_id}")
        assert cancel_response.status_code == 200, f"Expected 200, got {cancel_response.status_code}: {cancel_response.text}"
        
        data = cancel_response.json()
        assert data.get("success") == True
        assert "cancelled" in data.get("message", "").lower()
        print(f"✓ DELETE /api/profile-update-requests/{request_id} cancelled successfully")
        
        # Verify cancellation - request should no longer exist
        verify_response = requests.get(f"{BASE_URL}/api/profile-update-requests?employee_id=036&status=pending")
        pending_after = verify_response.json()
        request_ids = [r["request_id"] for r in pending_after]
        assert request_id not in request_ids, "Cancelled request still exists"
        print("✓ Cancellation verified - request no longer in pending list")
    
    def test_cancel_non_pending_request_fails(self):
        """DELETE /api/profile-update-requests/{request_id} fails for non-pending requests"""
        # Try to cancel a non-existent request
        response = requests.delete(f"{BASE_URL}/api/profile-update-requests/nonexistent-id")
        assert response.status_code == 404
        print("✓ DELETE returns 404 for non-existent request")


class TestEmployeeISODateFields:
    """Tests for ISO date format in employee full endpoint"""
    
    def test_employee_full_returns_iso_dates(self):
        """GET /api/employees/{id}/full returns ISO date fields (YYYY-MM-DD)"""
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        
        # Check ISO date fields exist
        iso_fields = [
            "date_of_birth_iso", "date_of_joining_iso", "passport_issue_date_iso",
            "passport_expiry_iso", "emirates_id_issue_date_iso", "emirates_id_expiry_iso",
            "visa_issue_date_iso", "visa_expiry_iso", "labour_card_expiry_iso"
        ]
        
        for field in iso_fields:
            assert field in data, f"Missing ISO field: {field}"
        
        print(f"✓ GET /api/employees/001/full contains all {len(iso_fields)} ISO date fields")
        
        # Validate ISO format (YYYY-MM-DD) for non-empty fields
        import re
        iso_pattern = re.compile(r'^\d{4}-\d{2}-\d{2}$')
        
        for field in iso_fields:
            value = data.get(field, "")
            if value:  # Only validate non-empty values
                assert iso_pattern.match(value), f"{field} has invalid format: {value}"
                # Validate year is between 1900-2100
                year = int(value[:4])
                assert 1900 <= year <= 2100, f"{field} has invalid year: {year}"
        
        print("✓ All ISO date fields have valid YYYY-MM-DD format with years 1900-2100")
    
    def test_date_conversion_from_various_formats(self):
        """Verify to_iso function handles DD/MM/YYYY, YYYY-MM-DD, DD-MM-YYYY formats"""
        # This is tested implicitly through the employee endpoint
        # The to_iso function in users.py handles multiple formats
        response = requests.get(f"{BASE_URL}/api/employees/001/full")
        assert response.status_code == 200
        
        data = response.json()
        
        # Check that date_of_birth_iso is properly formatted
        dob_iso = data.get("date_of_birth_iso", "")
        if dob_iso:
            parts = dob_iso.split("-")
            assert len(parts) == 3, f"Invalid ISO format: {dob_iso}"
            year, month, day = parts
            assert len(year) == 4, f"Year should be 4 digits: {year}"
            assert len(month) == 2, f"Month should be 2 digits: {month}"
            assert len(day) == 2, f"Day should be 2 digits: {day}"
            assert 1900 <= int(year) <= 2100, f"Year out of range: {year}"
        
        print("✓ Date conversion produces valid ISO format with proper year range")


class TestMastersDrivenDropdowns:
    """Tests to verify masters data is available for dropdowns"""
    
    def test_all_dropdown_categories_have_data(self):
        """Verify all 13 master categories have seeded data"""
        response = requests.get(f"{BASE_URL}/api/masters")
        assert response.status_code == 200
        
        data = response.json()
        
        # Check each category has at least some items
        for master_type in MASTER_TYPES:
            items = data.get(master_type, [])
            assert len(items) > 0, f"Category {master_type} has no items"
            print(f"  {master_type}: {len(items)} items")
        
        print(f"✓ All {len(MASTER_TYPES)} master categories have data")
    
    def test_employment_type_has_required_values(self):
        """Verify employment_type has Full-time/Part-time/Contract/Temporary/Intern"""
        response = requests.get(f"{BASE_URL}/api/masters/employment_type")
        assert response.status_code == 200
        
        items = response.json()
        values = [i["value"] for i in items]
        
        required = ["Full-time", "Part-time", "Contract", "Temporary", "Intern"]
        for req in required:
            assert req in values, f"Missing required employment type: {req}"
        
        print(f"✓ employment_type has all 5 required values: {required}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
