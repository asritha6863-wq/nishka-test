"""
Test suite for Notification Badges feature - Iteration 105
Tests:
- GET /api/notifications/{employee_id}?unread_only=true returns correct unread_count
- POST /api/notifications creates a notification correctly
- POST /api/notifications/{notification_id}/read marks notification as read
- POST /api/notifications/{employee_id}/read-all marks all notifications as read
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNotificationBadges:
    """Notification badge API tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test data"""
        self.test_employee_id = "superadmin"
        self.test_notification_ids = []
    
    def test_01_get_notifications_returns_unread_count(self):
        """GET /api/notifications/{employee_id} returns unread_count field"""
        response = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "notifications" in data, "Response should contain 'notifications' field"
        assert "unread_count" in data, "Response should contain 'unread_count' field"
        assert isinstance(data["unread_count"], int), "unread_count should be an integer"
        print(f"✓ GET notifications returns unread_count: {data['unread_count']}")
    
    def test_02_get_notifications_unread_only_filter(self):
        """GET /api/notifications/{employee_id}?unread_only=true filters correctly"""
        response = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}?unread_only=true")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "notifications" in data, "Response should contain 'notifications' field"
        assert "unread_count" in data, "Response should contain 'unread_count' field"
        
        # All returned notifications should be unread
        for notif in data["notifications"]:
            assert notif.get("is_read") == False, f"Notification {notif.get('notification_id')} should be unread"
        
        print(f"✓ GET notifications with unread_only=true returns {len(data['notifications'])} unread notifications")
    
    def test_03_create_notification(self):
        """POST /api/notifications creates a notification correctly"""
        unique_id = str(uuid.uuid4())[:8]
        payload = {
            "recipient_id": self.test_employee_id,
            "title": f"TEST_Notification_{unique_id}",
            "message": f"This is a test notification message {unique_id}",
            "type": "test_notification",
            "priority": "normal"
        }
        
        response = requests.post(f"{BASE_URL}/api/notifications", json=payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "notification_id" in data, "Response should contain 'notification_id'"
        assert data["title"] == payload["title"], "Title should match"
        assert data["message"] == payload["message"], "Message should match"
        assert data["is_read"] == False, "New notification should be unread"
        assert data["recipient_employee_id"] == self.test_employee_id, "Recipient should match"
        
        # Store for cleanup
        self.test_notification_ids.append(data["notification_id"])
        print(f"✓ Created notification: {data['notification_id']}")
        return data["notification_id"]
    
    def test_04_create_notification_increases_unread_count(self):
        """Creating a notification increases unread_count"""
        # Get initial count
        response1 = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        initial_count = response1.json()["unread_count"]
        
        # Create a new notification
        unique_id = str(uuid.uuid4())[:8]
        payload = {
            "recipient_id": self.test_employee_id,
            "title": f"TEST_Count_Notification_{unique_id}",
            "message": f"Test message for count verification {unique_id}",
            "type": "test_notification",
            "priority": "normal"
        }
        
        create_response = requests.post(f"{BASE_URL}/api/notifications", json=payload)
        assert create_response.status_code == 200
        notification_id = create_response.json()["notification_id"]
        
        # Get new count
        response2 = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        new_count = response2.json()["unread_count"]
        
        assert new_count == initial_count + 1, f"Unread count should increase by 1. Was {initial_count}, now {new_count}"
        print(f"✓ Unread count increased from {initial_count} to {new_count}")
        
        # Cleanup - delete the test notification
        requests.delete(f"{BASE_URL}/api/notifications/{notification_id}")
    
    def test_05_mark_notification_as_read(self):
        """POST /api/notifications/{notification_id}/read marks notification as read"""
        # First create a notification
        unique_id = str(uuid.uuid4())[:8]
        payload = {
            "recipient_id": self.test_employee_id,
            "title": f"TEST_MarkRead_{unique_id}",
            "message": f"Test message for mark as read {unique_id}",
            "type": "test_notification",
            "priority": "normal"
        }
        
        create_response = requests.post(f"{BASE_URL}/api/notifications", json=payload)
        assert create_response.status_code == 200
        notification_id = create_response.json()["notification_id"]
        
        # Get initial unread count
        response1 = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        initial_count = response1.json()["unread_count"]
        
        # Mark as read
        mark_response = requests.post(f"{BASE_URL}/api/notifications/{notification_id}/read")
        assert mark_response.status_code == 200, f"Expected 200, got {mark_response.status_code}: {mark_response.text}"
        
        # Verify unread count decreased
        response2 = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        new_count = response2.json()["unread_count"]
        
        assert new_count == initial_count - 1, f"Unread count should decrease by 1. Was {initial_count}, now {new_count}"
        print(f"✓ Marked notification as read, unread count decreased from {initial_count} to {new_count}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/notifications/{notification_id}")
    
    def test_06_mark_all_notifications_as_read(self):
        """POST /api/notifications/{employee_id}/read-all marks all notifications as read"""
        # Create multiple test notifications
        created_ids = []
        for i in range(3):
            unique_id = str(uuid.uuid4())[:8]
            payload = {
                "recipient_id": self.test_employee_id,
                "title": f"TEST_MarkAllRead_{i}_{unique_id}",
                "message": f"Test message {i} for mark all as read {unique_id}",
                "type": "test_notification",
                "priority": "normal"
            }
            create_response = requests.post(f"{BASE_URL}/api/notifications", json=payload)
            if create_response.status_code == 200:
                created_ids.append(create_response.json()["notification_id"])
        
        # Verify we have unread notifications
        response1 = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}?unread_only=true")
        initial_unread = len(response1.json()["notifications"])
        assert initial_unread >= 3, f"Should have at least 3 unread notifications, got {initial_unread}"
        
        # Mark all as read
        mark_all_response = requests.post(f"{BASE_URL}/api/notifications/{self.test_employee_id}/read-all")
        assert mark_all_response.status_code == 200, f"Expected 200, got {mark_all_response.status_code}: {mark_all_response.text}"
        
        data = mark_all_response.json()
        assert "message" in data, "Response should contain 'message'"
        print(f"✓ Mark all response: {data['message']}")
        
        # Verify unread count is now 0
        response2 = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        final_count = response2.json()["unread_count"]
        
        assert final_count == 0, f"Unread count should be 0 after mark all, got {final_count}"
        print(f"✓ All notifications marked as read, unread count is now {final_count}")
        
        # Cleanup
        for nid in created_ids:
            requests.delete(f"{BASE_URL}/api/notifications/{nid}")
    
    def test_07_mark_nonexistent_notification_returns_404(self):
        """POST /api/notifications/{notification_id}/read returns 404 for non-existent notification"""
        fake_id = f"nonexistent-{uuid.uuid4()}"
        response = requests.post(f"{BASE_URL}/api/notifications/{fake_id}/read")
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print(f"✓ Non-existent notification returns 404")
    
    def test_08_existing_test_notifications_for_superadmin(self):
        """Verify existing test notifications for superadmin user"""
        response = requests.get(f"{BASE_URL}/api/notifications/{self.test_employee_id}")
        assert response.status_code == 200
        
        data = response.json()
        notifications = data["notifications"]
        
        print(f"✓ Found {len(notifications)} total notifications for superadmin")
        print(f"✓ Unread count: {data['unread_count']}")
        
        # List first few notifications
        for notif in notifications[:5]:
            print(f"  - {notif.get('title', 'No title')} (read: {notif.get('is_read', 'N/A')})")


class TestNotificationBadgesForOtherUsers:
    """Test notification badges for other user types"""
    
    def test_01_manager_notifications(self):
        """GET /api/notifications/018 returns notifications for manager"""
        response = requests.get(f"{BASE_URL}/api/notifications/018")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "notifications" in data
        assert "unread_count" in data
        print(f"✓ Manager (018) has {data['unread_count']} unread notifications")
    
    def test_02_employee_notifications(self):
        """GET /api/notifications/019 returns notifications for employee"""
        response = requests.get(f"{BASE_URL}/api/notifications/019")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "notifications" in data
        assert "unread_count" in data
        print(f"✓ Employee (019) has {data['unread_count']} unread notifications")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
