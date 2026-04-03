"""
Test Notification Center and Performance Reports APIs - Iteration 104
Tests all CRUD operations for notification config and report settings.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNotificationChannels:
    """Notification Center - Credentials/Channels API tests"""
    
    def test_get_all_channels(self):
        """GET /api/notification-config/channels - returns all 3 channel configs"""
        response = requests.get(f"{BASE_URL}/api/notification-config/channels")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        # Should have email, whatsapp, sms
        assert "email" in data, "Missing email channel"
        assert "whatsapp" in data, "Missing whatsapp channel"
        assert "sms" in data, "Missing sms channel"
        # Email should have default SMTP settings
        email = data["email"]
        assert email.get("smtp_server") == "smtp.office365.com", f"Expected smtp.office365.com, got {email.get('smtp_server')}"
        assert email.get("smtp_port") == 587, f"Expected port 587, got {email.get('smtp_port')}"
        print(f"✓ GET /api/notification-config/channels - All 3 channels returned with defaults")
    
    def test_get_email_channel(self):
        """GET /api/notification-config/channels/email - returns email config"""
        response = requests.get(f"{BASE_URL}/api/notification-config/channels/email")
        assert response.status_code == 200
        data = response.json()
        assert data.get("channel") == "email" or "smtp_server" in data
        print(f"✓ GET /api/notification-config/channels/email - Email config returned")
    
    def test_save_email_config(self):
        """PUT /api/notification-config/channels/email - saves email config and syncs to email_config"""
        payload = {
            "smtp_server": "smtp.office365.com",
            "smtp_port": 587,
            "sender_email": "test@nishkajewellery.com",
            "sender_password": "testpassword123",
            "sender_name": "Nishka One Test",
            "use_tls": True,
            "enabled": True
        }
        response = requests.put(
            f"{BASE_URL}/api/notification-config/channels/email",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print(f"✓ PUT /api/notification-config/channels/email - Email config saved")
        
        # Verify password is masked on GET
        get_response = requests.get(f"{BASE_URL}/api/notification-config/channels/email")
        get_data = get_response.json()
        assert get_data.get("sender_password") == "********", "Password should be masked"
        print(f"✓ Password masked on GET")
    
    def test_save_whatsapp_config(self):
        """PUT /api/notification-config/channels/whatsapp - saves WhatsApp config"""
        payload = {
            "provider": "whatsapp_business",
            "account_id": "TEST_ACCOUNT_123",
            "bot_id": "TEST_BOT_456",
            "access_token": "test_token_xyz",
            "sandbox": True,
            "enabled": True
        }
        response = requests.put(
            f"{BASE_URL}/api/notification-config/channels/whatsapp",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"✓ PUT /api/notification-config/channels/whatsapp - WhatsApp config saved")
    
    def test_save_sms_config(self):
        """PUT /api/notification-config/channels/sms - saves SMS config"""
        payload = {
            "provider": "twilio",
            "api_key": "test_api_key_abc",
            "sender_id": "NISHKA",
            "api_url": "https://api.twilio.com/test",
            "enabled": True
        }
        response = requests.put(
            f"{BASE_URL}/api/notification-config/channels/sms",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"✓ PUT /api/notification-config/channels/sms - SMS config saved")


class TestNotificationEvents:
    """Notification Center - Enable/Disable Events API tests"""
    
    def test_get_events(self):
        """GET /api/notification-config/events - returns all 12 event types"""
        response = requests.get(f"{BASE_URL}/api/notification-config/events")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list), "Expected list of events"
        assert len(data) >= 12, f"Expected at least 12 events, got {len(data)}"
        
        # Check event structure
        event = data[0]
        assert "event_type" in event
        assert "label" in event
        assert "category" in event
        
        # Check categories exist
        categories = set(e.get("category") for e in data)
        expected_categories = {"Reports", "Payroll", "HR", "Performance", "Helpdesk", "System", "Sales"}
        assert categories.intersection(expected_categories), f"Missing expected categories. Got: {categories}"
        print(f"✓ GET /api/notification-config/events - {len(data)} events returned with correct structure")
    
    def test_save_event_configs(self):
        """PUT /api/notification-config/events - bulk saves event configs"""
        payload = [
            {"event_type": "monthly_performance_report", "sms": False, "whatsapp": True, "email": True},
            {"event_type": "payroll_processed", "sms": True, "whatsapp": False, "email": True},
            {"event_type": "leave_approved", "sms": False, "whatsapp": True, "email": True}
        ]
        response = requests.put(
            f"{BASE_URL}/api/notification-config/events",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert "Updated 3 event configurations" in data.get("message", "")
        print(f"✓ PUT /api/notification-config/events - Bulk event configs saved")
        
        # Verify changes persisted
        get_response = requests.get(f"{BASE_URL}/api/notification-config/events")
        events = get_response.json()
        perf_event = next((e for e in events if e["event_type"] == "monthly_performance_report"), None)
        assert perf_event is not None
        assert perf_event.get("email") == True
        assert perf_event.get("whatsapp") == True
        print(f"✓ Event config changes persisted correctly")


class TestNotificationTemplates:
    """Notification Center - Templates API tests"""
    
    def test_get_all_templates(self):
        """GET /api/notification-config/templates - returns all templates"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # Should have templates for each event x channel combination
        assert len(data) >= 12, f"Expected at least 12 templates, got {len(data)}"
        print(f"✓ GET /api/notification-config/templates - {len(data)} templates returned")
    
    def test_get_event_templates(self):
        """GET /api/notification-config/templates/{event_type} - returns templates for specific event"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates/monthly_performance_report")
        assert response.status_code == 200
        data = response.json()
        # Should have email, whatsapp, sms templates
        assert "email" in data
        assert "whatsapp" in data
        assert "sms" in data
        print(f"✓ GET /api/notification-config/templates/monthly_performance_report - 3 channel templates returned")
    
    def test_save_template(self):
        """PUT /api/notification-config/templates/{event_type}/{channel} - saves template"""
        payload = {
            "subject": "Nishka One - Monthly Performance Report for {{month}}",
            "body": "<p>Dear {{employee_name}},</p><p>Your performance report for {{month}} is ready.</p><p>Total Sales: AED {{total_sales}}</p>"
        }
        response = requests.put(
            f"{BASE_URL}/api/notification-config/templates/monthly_performance_report/email",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"✓ PUT /api/notification-config/templates/monthly_performance_report/email - Template saved")
        
        # Verify template persisted
        get_response = requests.get(f"{BASE_URL}/api/notification-config/templates/monthly_performance_report")
        templates = get_response.json()
        email_tpl = templates.get("email", {})
        assert "Monthly Performance Report" in email_tpl.get("subject", "")
        print(f"✓ Template changes persisted correctly")


class TestNotificationLog:
    """Notification Center - Log API tests"""
    
    def test_get_notification_log(self):
        """GET /api/notification-config/log - returns notification log"""
        response = requests.get(f"{BASE_URL}/api/notification-config/log?limit=50")
        assert response.status_code == 200
        data = response.json()
        assert "logs" in data
        assert "count" in data
        assert isinstance(data["logs"], list)
        print(f"✓ GET /api/notification-config/log - Log returned with {data['count']} entries")


class TestReportSettings:
    """Performance Reports - Settings API tests"""
    
    def test_get_report_settings(self):
        """GET /api/reports/settings - returns report settings"""
        response = requests.get(f"{BASE_URL}/api/reports/settings")
        assert response.status_code == 200
        data = response.json()
        # Check default fields exist
        assert "enabled" in data or "schedule_day" in data
        print(f"✓ GET /api/reports/settings - Settings returned")
    
    def test_save_report_settings(self):
        """PUT /api/reports/settings - saves report settings"""
        payload = {
            "enabled": True,
            "schedule_day": 5,
            "schedule_hour": 9,
            "recipients": ["director@nishkajewellery.com", "coo@nishkajewellery.com"],
            "cc_recipients": ["hr@nishkajewellery.com"],
            "include_ai_summary": True,
            "include_branch_comparison": True,
            "include_top_performers": True,
            "include_incentive_summary": True,
            "top_performers_count": 10
        }
        response = requests.put(
            f"{BASE_URL}/api/reports/settings",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"✓ PUT /api/reports/settings - Settings saved")
        
        # Verify settings persisted
        get_response = requests.get(f"{BASE_URL}/api/reports/settings")
        settings = get_response.json()
        assert settings.get("schedule_day") == 5
        assert settings.get("schedule_hour") == 9
        assert "director@nishkajewellery.com" in settings.get("recipients", [])
        print(f"✓ Settings changes persisted correctly")


class TestReportHistory:
    """Performance Reports - History API tests"""
    
    def test_get_report_history(self):
        """GET /api/reports/history - returns report history"""
        response = requests.get(f"{BASE_URL}/api/reports/history?limit=20")
        assert response.status_code == 200
        data = response.json()
        assert "reports" in data
        assert isinstance(data["reports"], list)
        print(f"✓ GET /api/reports/history - History returned with {len(data['reports'])} entries")


class TestReportGeneration:
    """Performance Reports - Generation API tests"""
    
    def test_generate_report_preview(self):
        """POST /api/reports/generate - generates report preview"""
        # Use January 2026 which has sales data from previous iterations
        response = requests.post(
            f"{BASE_URL}/api/reports/generate?month=1&year=2026&preview_only=true&send_email=false"
        )
        # May return 404 if no sales data, or 200 with report
        if response.status_code == 404:
            data = response.json()
            assert "No sales data" in data.get("detail", "")
            print(f"✓ POST /api/reports/generate - Returns 404 when no sales data (expected)")
        else:
            assert response.status_code == 200
            data = response.json()
            assert data.get("success") == True
            assert "html" in data
            assert "data" in data
            print(f"✓ POST /api/reports/generate - Report preview generated successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
