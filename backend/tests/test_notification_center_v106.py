"""
Test Notification Center APIs - Iteration 106
Tests for:
- 15 events including birthday_wishes, work_anniversary_wishes, joining_anniversary_wishes
- 45 templates (15 events x 3 channels)
- Pre-filled templates for new HR events
- Email channel configuration
- Seed defaults endpoint
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNotificationCenterEvents:
    """Test notification events API - should return 15 events"""
    
    def test_get_events_returns_15_events(self):
        """GET /api/notification-config/events should return 15 events"""
        response = requests.get(f"{BASE_URL}/api/notification-config/events")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        events = response.json()
        assert isinstance(events, list), "Events should be a list"
        assert len(events) == 15, f"Expected 15 events, got {len(events)}"
        
        # Verify event structure
        for event in events:
            assert "event_type" in event, "Event should have event_type"
            assert "label" in event, "Event should have label"
            assert "category" in event, "Event should have category"
    
    def test_birthday_wishes_event_exists(self):
        """Verify birthday_wishes event exists under HR category"""
        response = requests.get(f"{BASE_URL}/api/notification-config/events")
        assert response.status_code == 200
        
        events = response.json()
        birthday_event = next((e for e in events if e["event_type"] == "birthday_wishes"), None)
        
        assert birthday_event is not None, "birthday_wishes event not found"
        assert birthday_event["label"] == "Birthday Wishes", f"Expected 'Birthday Wishes', got '{birthday_event['label']}'"
        assert birthday_event["category"] == "HR", f"Expected 'HR' category, got '{birthday_event['category']}'"
    
    def test_work_anniversary_wishes_event_exists(self):
        """Verify work_anniversary_wishes event exists under HR category"""
        response = requests.get(f"{BASE_URL}/api/notification-config/events")
        assert response.status_code == 200
        
        events = response.json()
        work_anniv_event = next((e for e in events if e["event_type"] == "work_anniversary_wishes"), None)
        
        assert work_anniv_event is not None, "work_anniversary_wishes event not found"
        assert work_anniv_event["label"] == "Work Anniversary Wishes", f"Expected 'Work Anniversary Wishes', got '{work_anniv_event['label']}'"
        assert work_anniv_event["category"] == "HR", f"Expected 'HR' category, got '{work_anniv_event['category']}'"
    
    def test_joining_anniversary_wishes_event_exists(self):
        """Verify joining_anniversary_wishes event exists under HR category"""
        response = requests.get(f"{BASE_URL}/api/notification-config/events")
        assert response.status_code == 200
        
        events = response.json()
        joining_anniv_event = next((e for e in events if e["event_type"] == "joining_anniversary_wishes"), None)
        
        assert joining_anniv_event is not None, "joining_anniversary_wishes event not found"
        assert joining_anniv_event["label"] == "Joining Anniversary Wishes", f"Expected 'Joining Anniversary Wishes', got '{joining_anniv_event['label']}'"
        assert joining_anniv_event["category"] == "HR", f"Expected 'HR' category, got '{joining_anniv_event['category']}'"
    
    def test_hr_category_has_all_expected_events(self):
        """Verify HR category has all expected events"""
        response = requests.get(f"{BASE_URL}/api/notification-config/events")
        assert response.status_code == 200
        
        events = response.json()
        hr_events = [e for e in events if e["category"] == "HR"]
        hr_event_types = [e["event_type"] for e in hr_events]
        
        expected_hr_events = [
            "leave_approved", "leave_rejected", "birthday_wishes", 
            "work_anniversary_wishes", "joining_anniversary_wishes", "document_expiry_alert"
        ]
        
        for expected in expected_hr_events:
            assert expected in hr_event_types, f"HR category missing event: {expected}"


class TestNotificationCenterTemplates:
    """Test notification templates API - should return 45 templates"""
    
    def test_get_all_templates_returns_45(self):
        """GET /api/notification-config/templates should return 45 templates (15 events x 3 channels)"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        templates = response.json()
        assert isinstance(templates, list), "Templates should be a list"
        assert len(templates) == 45, f"Expected 45 templates, got {len(templates)}"
    
    def test_birthday_wishes_templates_prefilled(self):
        """GET /api/notification-config/templates/birthday_wishes should have pre-filled templates"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates/birthday_wishes")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        templates = response.json()
        
        # Check email template
        assert "email" in templates, "Missing email template"
        email_tpl = templates["email"]
        assert email_tpl.get("subject"), "Email subject should not be empty"
        assert "Happy Birthday" in email_tpl.get("subject", ""), f"Email subject should contain 'Happy Birthday', got: {email_tpl.get('subject')}"
        assert email_tpl.get("body"), "Email body should not be empty"
        assert "{{employee_name}}" in email_tpl.get("body", ""), "Email body should contain {{employee_name}} placeholder"
        
        # Check WhatsApp template
        assert "whatsapp" in templates, "Missing whatsapp template"
        wa_tpl = templates["whatsapp"]
        assert wa_tpl.get("body"), "WhatsApp body should not be empty"
        assert "Happy Birthday" in wa_tpl.get("body", ""), "WhatsApp body should contain 'Happy Birthday'"
        
        # Check SMS template
        assert "sms" in templates, "Missing sms template"
        sms_tpl = templates["sms"]
        assert sms_tpl.get("body"), "SMS body should not be empty"
    
    def test_work_anniversary_wishes_templates_prefilled(self):
        """GET /api/notification-config/templates/work_anniversary_wishes should have pre-filled templates"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates/work_anniversary_wishes")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        templates = response.json()
        
        # Check email template
        assert "email" in templates, "Missing email template"
        email_tpl = templates["email"]
        assert email_tpl.get("subject"), "Email subject should not be empty"
        assert "Work Anniversary" in email_tpl.get("subject", ""), f"Email subject should contain 'Work Anniversary', got: {email_tpl.get('subject')}"
        assert email_tpl.get("body"), "Email body should not be empty"
        assert "{{years}}" in email_tpl.get("body", ""), "Email body should contain {{years}} placeholder"
        
        # Check WhatsApp template
        assert "whatsapp" in templates, "Missing whatsapp template"
        wa_tpl = templates["whatsapp"]
        assert wa_tpl.get("body"), "WhatsApp body should not be empty"
        
        # Check SMS template
        assert "sms" in templates, "Missing sms template"
        sms_tpl = templates["sms"]
        assert sms_tpl.get("body"), "SMS body should not be empty"
    
    def test_joining_anniversary_wishes_templates_prefilled(self):
        """GET /api/notification-config/templates/joining_anniversary_wishes should have pre-filled templates"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates/joining_anniversary_wishes")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        templates = response.json()
        
        # Check email template
        assert "email" in templates, "Missing email template"
        email_tpl = templates["email"]
        assert email_tpl.get("subject"), "Email subject should not be empty"
        assert "Joining Anniversary" in email_tpl.get("subject", ""), f"Email subject should contain 'Joining Anniversary', got: {email_tpl.get('subject')}"
        assert email_tpl.get("body"), "Email body should not be empty"
        assert "{{joining_date}}" in email_tpl.get("body", ""), "Email body should contain {{joining_date}} placeholder"
        
        # Check WhatsApp template
        assert "whatsapp" in templates, "Missing whatsapp template"
        wa_tpl = templates["whatsapp"]
        assert wa_tpl.get("body"), "WhatsApp body should not be empty"
        
        # Check SMS template
        assert "sms" in templates, "Missing sms template"
        sms_tpl = templates["sms"]
        assert sms_tpl.get("body"), "SMS body should not be empty"
    
    def test_all_templates_have_non_empty_body(self):
        """Verify all 45 templates have non-empty body content"""
        response = requests.get(f"{BASE_URL}/api/notification-config/templates")
        assert response.status_code == 200
        
        templates = response.json()
        empty_body_templates = []
        
        for tpl in templates:
            if not tpl.get("body"):
                empty_body_templates.append(f"{tpl.get('event_type')}/{tpl.get('channel')}")
        
        assert len(empty_body_templates) == 0, f"Templates with empty body: {empty_body_templates}"


class TestNotificationCenterSeedDefaults:
    """Test seed defaults endpoint"""
    
    def test_seed_defaults_endpoint(self):
        """POST /api/notification-config/templates/seed-defaults should seed default templates"""
        response = requests.post(f"{BASE_URL}/api/notification-config/templates/seed-defaults")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        assert "message" in data, "Response should contain message"
        # Message should mention seeded or skipped count
        assert "seeded" in data["message"].lower() or "skipped" in data["message"].lower(), f"Unexpected message: {data['message']}"


class TestNotificationCenterChannels:
    """Test notification channels API"""
    
    def test_get_channels(self):
        """GET /api/notification-config/channels should return channel configs"""
        response = requests.get(f"{BASE_URL}/api/notification-config/channels")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        channels = response.json()
        assert "email" in channels, "Missing email channel"
        assert "whatsapp" in channels, "Missing whatsapp channel"
        assert "sms" in channels, "Missing sms channel"


class TestEmailConfiguration:
    """Test email configuration API"""
    
    def test_email_config_is_configured(self):
        """GET /api/email/config should show is_configured:true with smtp.office365.com"""
        response = requests.get(f"{BASE_URL}/api/email/config")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        config = response.json()
        assert config.get("is_configured") == True, f"Expected is_configured=True, got {config.get('is_configured')}"
        assert config.get("smtp_server") == "smtp.office365.com", f"Expected smtp.office365.com, got {config.get('smtp_server')}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
