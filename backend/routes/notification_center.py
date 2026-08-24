"""
Notification Center - Unified notification management for Nishka One.
Manages credentials for Email/WhatsApp/SMS channels,
event-based enable/disable matrix, message templates, and notification log.
"""
from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
import logging
import re

from database import db

router = APIRouter(prefix="/api/notification-config", tags=["Notification Center"])
logger = logging.getLogger(__name__)

# pt.205 — matches an unresolved {{placeholder}} left in a template.
_PLACEHOLDER_RE = re.compile(r"\{\{\s*[\w.]+\s*\}\}")


def _fill(text: str, data: Optional[Dict[str, Any]]) -> str:
    """Substitute {{key}} tokens from `data`, then STRIP any placeholder we
    couldn't fill so recipients never see raw '{{years}}'-style text (this was
    the cause of the broken Work Anniversary email)."""
    if not text:
        return text or ""
    if data:
        for k, v in data.items():
            text = text.replace(f"{{{{{k}}}}}", "" if v is None else str(v))
    return _PLACEHOLDER_RE.sub("", text)


CHANNEL_COL = "notification_channels"
EVENT_CONFIG_COL = "notification_event_config"
TEMPLATE_COL = "notification_templates"
NOTIF_LOG_COL = "notification_log"
EMAIL_CONFIG_COL = "email_config"  # Shared with email_service.py

# Default event types for Nishka One
DEFAULT_EVENTS = [
    {"event_type": "monthly_performance_report", "label": "Monthly Performance Report", "category": "Reports"},
    {"event_type": "payroll_processed", "label": "Payroll Processed", "category": "Payroll"},
    {"event_type": "salary_slip_generated", "label": "Salary Slip Generated", "category": "Payroll"},
    {"event_type": "leave_approved", "label": "Leave Approved", "category": "HR"},
    {"event_type": "leave_rejected", "label": "Leave Rejected", "category": "HR"},
    {"event_type": "new_leave_request", "label": "New Leave Request (to approver)", "category": "HR"},
    {"event_type": "birthday_wishes", "label": "Birthday Wishes", "category": "HR"},
    {"event_type": "work_anniversary_wishes", "label": "Work Anniversary Wishes", "category": "HR"},
    {"event_type": "joining_anniversary_wishes", "label": "Joining Anniversary Wishes", "category": "HR"},
    {"event_type": "new_form_assignment", "label": "New Form Assignment", "category": "Performance"},
    {"event_type": "assessment_due_reminder", "label": "Assessment Due Reminder", "category": "Performance"},
    {"event_type": "ticket_created", "label": "Ticket Created", "category": "Helpdesk"},
    {"event_type": "ticket_resolved", "label": "Ticket Resolved", "category": "Helpdesk"},
    {"event_type": "document_expiry_alert", "label": "Document Expiry Alert", "category": "HR"},
    {"event_type": "password_reset", "label": "Password Reset", "category": "System"},
    {"event_type": "target_achievement_alert", "label": "Target Achievement Alert", "category": "Sales"},
    {"event_type": "task_assigned", "label": "New Task Assigned", "category": "Tasks"},
    {"event_type": "task_overdue", "label": "Task Overdue", "category": "Tasks"},
    {"event_type": "crm_lead_assigned", "label": "CRM Lead Assigned", "category": "CRM"},
    {"event_type": "crm_followup_reminder", "label": "CRM Follow-up Reminder", "category": "CRM"},
    {"event_type": "attendance_irregularity", "label": "Attendance Irregularity (Late/Absent)", "category": "Attendance"},
    {"event_type": "profile_updated", "label": "Profile/Info Updated", "category": "HR"},
    {"event_type": "form_response_submitted", "label": "Form Response Submitted", "category": "Performance"},
    {"event_type": "announcement", "label": "Urgent Announcement", "category": "System"},
]

# Pre-built default templates for all events (used when no custom template exists)
_NISHKA_STYLE = """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto">
  <div style="background:#1a1a2e;color:#fff;padding:20px;border-radius:10px 10px 0 0;text-align:center">
    <h2 style="margin:0;font-size:20px">Nishka One</h2>
    <p style="margin:4px 0 0;opacity:0.7;font-size:12px">{{subtitle}}</p>
  </div>
  <div style="background:#fff;padding:24px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 10px 10px">
    {{content}}
    <p style="color:#999;font-size:11px;margin-top:24px;border-top:1px solid #eee;padding-top:12px">This is an automated message from Nishka One. Please do not reply directly.</p>
  </div>
</div>"""

def _tpl(subtitle, content):
    return _NISHKA_STYLE.replace("{{subtitle}}", subtitle).replace("{{content}}", content)

DEFAULT_TEMPLATES = {
    "monthly_performance_report": {
        "email": {
            "subject": "Nishka One - Monthly Performance Report ({{month}})",
            "body": _tpl("Monthly Performance Report", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your performance report for <strong>{{month}}</strong> is now available.</p>
                <p>Please review your report in the Nishka One app for detailed insights on your performance metrics, targets, and areas of improvement.</p>
                <p style="margin-top:16px"><strong>Branch:</strong> {{branch}}<br><strong>Department:</strong> {{department}}</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your Monthly Performance Report for {{month}} is ready. Please check the Nishka One app for details. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Dear {{employee_name}}, your performance report for {{month}} is ready. Check Nishka One app. - Nishka Jewellery"},
    },
    "payroll_processed": {
        "email": {
            "subject": "Nishka One - Payroll Processed for {{month}}",
            "body": _tpl("Payroll Processed", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>The payroll for <strong>{{month}}</strong> has been processed successfully.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Gross Salary</strong></td><td style="padding:8px 12px;border:1px solid #eee">AED {{gross_salary}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Net Salary</strong></td><td style="padding:8px 12px;border:1px solid #eee">AED {{net_salary}}</td></tr>
                </table>
                <p>Your salary slip is available in the Nishka One app.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your payroll for {{month}} has been processed. Net Salary: AED {{net_salary}}. Check Nishka One app for details. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Dear {{employee_name}}, payroll for {{month}} processed. Net: AED {{net_salary}}. Check Nishka One. - Nishka Jewellery"},
    },
    "salary_slip_generated": {
        "email": {
            "subject": "Nishka One - Salary Slip for {{month}}",
            "body": _tpl("Salary Slip Generated", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your salary slip for <strong>{{month}}</strong> has been generated and is now available for download.</p>
                <p>Please log in to the Nishka One app to view and download your salary slip.</p>
                <p style="margin-top:16px"><strong>Employee ID:</strong> {{employee_id}}<br><strong>Branch:</strong> {{branch}}</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your salary slip for {{month}} is ready. Download it from Nishka One app. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Dear {{employee_name}}, salary slip for {{month}} is ready. Check Nishka One app. - Nishka Jewellery"},
    },
    "leave_approved": {
        "email": {
            "subject": "Nishka One - Leave Request Approved",
            "body": _tpl("Leave Approved", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your leave request has been <span style="color:#2E7D32;font-weight:700">approved</span>.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Leave Type</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{leave_type}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>From</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{from_date}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>To</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{to_date}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Days</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{days}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Approved By</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{approved_by}}</td></tr>
                </table>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your {{leave_type}} leave from {{from_date}} to {{to_date}} ({{days}} days) has been APPROVED by {{approved_by}}. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Dear {{employee_name}}, your leave ({{from_date}}-{{to_date}}) is APPROVED. - Nishka Jewellery"},
    },
    "leave_rejected": {
        "email": {
            "subject": "Nishka One - Leave Request Rejected",
            "body": _tpl("Leave Rejected", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your leave request has been <span style="color:#C62828;font-weight:700">rejected</span>.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Leave Type</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{leave_type}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>From</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{from_date}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>To</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{to_date}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Reason</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{rejection_reason}}</td></tr>
                </table>
                <p>Please contact your manager if you need clarification.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your {{leave_type}} leave from {{from_date}} to {{to_date}} has been REJECTED. Reason: {{rejection_reason}}. Contact your manager for details. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Dear {{employee_name}}, your leave ({{from_date}}-{{to_date}}) is REJECTED. Contact your manager. - Nishka Jewellery"},
    },
    "new_leave_request": {
        "email": {
            "subject": "Nishka One - New Leave Request from {{employee_name}}",
            "body": _tpl("New Leave Request", """
                <p>Hi <strong>{{approver_name}}</strong>,</p>
                <p><strong>{{employee_name}}</strong> has submitted a new leave request awaiting your review.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Leave Type</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{leave_type}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>From</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{from_date}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>To</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{to_date}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Days</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{days}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Reason</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{reason}}</td></tr>
                </table>
                <p>Please review and action it in the Nishka One app.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "New leave request: {{employee_name}} has requested {{leave_type}} leave from {{from_date}} to {{to_date}} ({{days}} days). Reason: {{reason}}. Please review in the Nishka One app. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "New leave request from {{employee_name}} ({{from_date}}-{{to_date}}). Review in Nishka One app."},
    },
    "birthday_wishes": {
        "email": {
            "subject": "Happy Birthday, {{employee_name}}! - Nishka Jewellery",
            "body": _tpl("Birthday Wishes", """
                <div style="text-align:center;padding:16px 0">
                  <p style="font-size:28px;margin:0">&#127874;</p>
                  <h2 style="color:#C04365;margin:8px 0">Happy Birthday!</h2>
                </div>
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>On behalf of the entire <strong>Nishka Jewellery</strong> family, we wish you a very Happy Birthday!</p>
                <p>May this special day bring you joy, happiness, and wonderful memories. Thank you for being a valuable part of our team.</p>
                <p style="text-align:center;margin-top:20px;font-style:italic;color:#C04365">"Wishing you a year filled with success and happiness!"</p>
                <p style="margin-top:16px">Warm regards,<br><strong>Nishka Jewellery Team</strong></p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Happy Birthday {{employee_name}}! Wishing you a wonderful day filled with joy and happiness. Thank you for being a valued member of the Nishka Jewellery family! - Team Nishka"},
        "sms": {"subject": "", "body": "Happy Birthday {{employee_name}}! Wishing you joy & happiness. - Nishka Jewellery"},
    },
    "work_anniversary_wishes": {
        "email": {
            "subject": "Happy Work Anniversary, {{employee_name}}! - Nishka Jewellery",
            "body": _tpl("Work Anniversary", """
                <div style="text-align:center;padding:16px 0">
                  <p style="font-size:28px;margin:0">&#127881;</p>
                  <h2 style="color:#C04365;margin:8px 0">Happy Work Anniversary!</h2>
                </div>
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Congratulations on completing <strong>{{years}} year(s)</strong> with Nishka Jewellery!</p>
                <p>Your dedication, hard work, and commitment have made a significant impact on our organization. We truly appreciate everything you do.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Joining Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{joining_date}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Years Completed</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{years}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Branch</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{branch}}</td></tr>
                </table>
                <p>Here's to many more years of success together!</p>
                <p style="margin-top:16px">Warm regards,<br><strong>Nishka Jewellery Team</strong></p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Congratulations {{employee_name}} on completing {{years}} year(s) with Nishka Jewellery! Your dedication is truly appreciated. Here's to many more years! - Team Nishka"},
        "sms": {"subject": "", "body": "Congrats {{employee_name}} on {{years}} yr(s) with Nishka Jewellery! - Team Nishka"},
    },
    "joining_anniversary_wishes": {
        "email": {
            "subject": "Happy Joining Anniversary, {{employee_name}}! - Nishka Jewellery",
            "body": _tpl("Joining Anniversary", """
                <div style="text-align:center;padding:16px 0">
                  <p style="font-size:28px;margin:0">&#11088;</p>
                  <h2 style="color:#C04365;margin:8px 0">Happy Joining Anniversary!</h2>
                </div>
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Today marks <strong>{{years}} year(s)</strong> since you joined the Nishka Jewellery family on <strong>{{joining_date}}</strong>!</p>
                <p>Your journey with us has been remarkable, and we are grateful for your contribution to our success. Thank you for choosing to grow with us.</p>
                <p style="text-align:center;margin-top:20px;font-style:italic;color:#C04365">"Every great journey begins with a single step - and yours started with us!"</p>
                <p style="margin-top:16px">Best wishes,<br><strong>Nishka Jewellery Team</strong></p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Happy Joining Anniversary {{employee_name}}! {{years}} year(s) since you joined Nishka Jewellery on {{joining_date}}. Thank you for your incredible journey with us! - Team Nishka"},
        "sms": {"subject": "", "body": "Happy Joining Anniversary {{employee_name}}! {{years}} yr(s) with Nishka. Thank you! - Team Nishka"},
    },
    "new_form_assignment": {
        "email": {
            "subject": "Nishka One - New Assessment Form Assigned",
            "body": _tpl("New Form Assignment", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>A new assessment form has been assigned to you:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Form Name</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{form_name}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Due Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{due_date}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Assigned By</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{assigned_by}}</td></tr>
                </table>
                <p>Please log in to Nishka One to complete the assessment before the due date.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, a new form '{{form_name}}' has been assigned to you. Due: {{due_date}}. Please complete it in Nishka One app. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Dear {{employee_name}}, new form '{{form_name}}' assigned. Due: {{due_date}}. Check Nishka One. - Nishka Jewellery"},
    },
    "assessment_due_reminder": {
        "email": {
            "subject": "Nishka One - Assessment Due Reminder",
            "body": _tpl("Assessment Due Reminder", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p style="color:#E65100;font-weight:600">Reminder: Your assessment is due soon!</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Form Name</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{form_name}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Due Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{due_date}}</td></tr>
                </table>
                <p>Please ensure you complete the assessment before the deadline. Late submissions may affect your performance evaluation.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Reminder: Dear {{employee_name}}, your assessment '{{form_name}}' is due on {{due_date}}. Please complete it in Nishka One app. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Reminder: {{employee_name}}, assessment '{{form_name}}' due {{due_date}}. Complete in Nishka One. - Nishka Jewellery"},
    },
    "ticket_created": {
        "email": {
            "subject": "Nishka One - Ticket #{{ticket_id}} Created",
            "body": _tpl("Ticket Created", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your support ticket has been created successfully.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Ticket ID</strong></td><td style="padding:8px 12px;border:1px solid #eee">#{{ticket_id}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Category</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{category}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Priority</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{priority}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Subject</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{ticket_subject}}</td></tr>
                </table>
                <p>Our team will review and respond to your ticket as soon as possible.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your ticket #{{ticket_id}} ({{category}}) has been created. Our team will review it shortly. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Ticket #{{ticket_id}} created. We'll review it shortly. - Nishka Jewellery"},
    },
    "ticket_resolved": {
        "email": {
            "subject": "Nishka One - Ticket #{{ticket_id}} Resolved",
            "body": _tpl("Ticket Resolved", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your support ticket has been <span style="color:#2E7D32;font-weight:700">resolved</span>.</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Ticket ID</strong></td><td style="padding:8px 12px;border:1px solid #eee">#{{ticket_id}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Category</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{category}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Resolved By</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{resolved_by}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Resolution</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{resolution}}</td></tr>
                </table>
                <p>If you have further questions, please create a new ticket.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your ticket #{{ticket_id}} has been RESOLVED by {{resolved_by}}. If you need further help, create a new ticket. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Ticket #{{ticket_id}} resolved. Contact us if needed. - Nishka Jewellery"},
    },
    "document_expiry_alert": {
        "email": {
            "subject": "Nishka One - Document Expiry Alert",
            "body": _tpl("Document Expiry Alert", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p style="color:#E65100;font-weight:600">Your document is expiring soon!</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Document</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{document_name}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Expiry Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{expiry_date}}</td></tr>
                </table>
                <p>Please renew your document at the earliest and submit the updated copy to HR.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Alert: Dear {{employee_name}}, your document '{{document_name}}' expires on {{expiry_date}}. Please renew it and submit to HR. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "Alert: {{employee_name}}, document '{{document_name}}' expires {{expiry_date}}. Renew & submit to HR. - Nishka Jewellery"},
    },
    "password_reset": {
        "email": {
            "subject": "Nishka One - Password Reset",
            "body": _tpl("Password Reset", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Your password has been reset by the administrator.</p>
                <div style="background:#FFF3E0;border:1px solid #FFE0B2;border-radius:8px;padding:16px;margin:16px 0">
                  <p style="margin:0;font-weight:600;color:#E65100">Your new temporary password: <code style="background:#fff;padding:4px 8px;border-radius:4px">{{temp_password}}</code></p>
                </div>
                <p>Please log in and change your password immediately for security.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, your Nishka One password has been reset. Temp password: {{temp_password}}. Please change it after login. - Nishka Jewellery"},
        "sms": {"subject": "", "body": "{{employee_name}}, password reset. Temp: {{temp_password}}. Change after login. - Nishka Jewellery"},
    },
    "target_achievement_alert": {
        "email": {
            "subject": "Nishka One - Target Achievement Alert",
            "body": _tpl("Target Achievement", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Great news! Here is your target achievement update:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Target</strong></td><td style="padding:8px 12px;border:1px solid #eee">AED {{target_amount}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Achieved</strong></td><td style="padding:8px 12px;border:1px solid #eee">AED {{achieved_amount}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Achievement %</strong></td><td style="padding:8px 12px;border:1px solid #eee;color:#2E7D32;font-weight:700">{{percentage}}%</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Branch</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{branch}}</td></tr>
                </table>
                <p>Keep up the great work!</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "Dear {{employee_name}}, target update - Achieved: AED {{achieved_amount}} / AED {{target_amount}} ({{percentage}}%). Keep it up! - Nishka Jewellery"},
        "sms": {"subject": "", "body": "{{employee_name}}, target: {{percentage}}% achieved (AED {{achieved_amount}}/{{target_amount}}). - Nishka Jewellery"},
        "push": {"title": "Target Update", "body": "{{percentage}}% achieved - AED {{achieved_amount}} / AED {{target_amount}}"},
    },
    "task_assigned": {
        "email": {
            "subject": "Nishka One - New Task Assigned: {{task_title}}",
            "body": _tpl("New Task Assigned", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>A new task has been assigned to you:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Task</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{task_title}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Priority</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{priority}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Due Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{due_date}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Assigned By</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{assigned_by}}</td></tr>
                </table>
            """),
        },
        "whatsapp": {"subject": "", "body": "Hi {{employee_name}}, new task: {{task_title}} ({{priority}}). Due: {{due_date}}. Assigned by {{assigned_by}}. - Nishka One"},
        "push": {"title": "New Task: {{task_title}}", "body": "Priority: {{priority}} | Due: {{due_date}} | By: {{assigned_by}}"},
    },
    "task_overdue": {
        "email": {
            "subject": "Nishka One - OVERDUE Task: {{task_title}}",
            "body": _tpl("Task Overdue", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p style="color:#C62828;font-weight:700">Your task is overdue!</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#FFF3E0"><td style="padding:8px 12px;border:1px solid #FFE0B2"><strong>Task</strong></td><td style="padding:8px 12px;border:1px solid #FFE0B2">{{task_title}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Due Date</strong></td><td style="padding:8px 12px;border:1px solid #eee;color:#C62828">{{due_date}}</td></tr>
                  <tr style="background:#FFF3E0"><td style="padding:8px 12px;border:1px solid #FFE0B2"><strong>Overdue By</strong></td><td style="padding:8px 12px;border:1px solid #FFE0B2;color:#C62828;font-weight:700">{{overdue_days}} days</td></tr>
                </table>
                <p>Please complete this task as soon as possible.</p>
            """),
        },
        "whatsapp": {"subject": "", "body": "URGENT: {{employee_name}}, task '{{task_title}}' is overdue by {{overdue_days}} days! Please complete ASAP. - Nishka One"},
        "push": {"title": "OVERDUE: {{task_title}}", "body": "Overdue by {{overdue_days}} days. Please complete ASAP."},
    },
    "crm_lead_assigned": {
        "email": {
            "subject": "Nishka One - New CRM Lead: {{lead_title}}",
            "body": _tpl("New CRM Lead", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>A new CRM lead has been assigned to you:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Lead</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{lead_title}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Contact</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{contact_name}} ({{contact_phone}})</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Value</strong></td><td style="padding:8px 12px;border:1px solid #eee">AED {{estimated_value}}</td></tr>
                </table>
            """),
        },
        "whatsapp": {"subject": "", "body": "New CRM lead: {{lead_title}} - Contact: {{contact_name}} ({{contact_phone}}). Value: AED {{estimated_value}}. - Nishka One"},
        "push": {"title": "New Lead: {{lead_title}}", "body": "Contact: {{contact_name}} | Value: AED {{estimated_value}}"},
    },
    "crm_followup_reminder": {
        "email": {
            "subject": "Nishka One - Follow-up Reminder: {{lead_title}}",
            "body": _tpl("Follow-up Reminder", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>Reminder to follow up on your CRM lead:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Lead</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{lead_title}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Contact</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{contact_name}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Reminder Time</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{reminder_time}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Note</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{note}}</td></tr>
                </table>
            """),
        },
        "whatsapp": {"subject": "", "body": "Reminder: Follow up with {{contact_name}} for '{{lead_title}}' at {{reminder_time}}. {{note}} - Nishka One"},
        "push": {"title": "Follow-up: {{lead_title}}", "body": "Contact {{contact_name}} at {{reminder_time}}"},
    },
    "attendance_irregularity": {
        "email": {
            "subject": "Nishka One - Attendance Alert: {{irregularity_type}}",
            "body": _tpl("Attendance Irregularity", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>An attendance irregularity has been detected:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#FFF3E0"><td style="padding:8px 12px;border:1px solid #FFE0B2"><strong>Type</strong></td><td style="padding:8px 12px;border:1px solid #FFE0B2;color:#E65100;font-weight:700">{{irregularity_type}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{date}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Details</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{details}}</td></tr>
                </table>
            """),
        },
        "whatsapp": {"subject": "", "body": "Attendance Alert for {{employee_name}}: {{irregularity_type}} on {{date}}. {{details}} - Nishka One"},
        "push": {"title": "Attendance: {{irregularity_type}}", "body": "{{date}} - {{details}}"},
    },
    "profile_updated": {
        "push": {"title": "Profile Updated", "body": "Your profile has been updated: {{changed_fields}}"},
    },
    "form_response_submitted": {
        "email": {
            "subject": "Nishka One - Form Response: {{form_title}}",
            "body": _tpl("Form Response Submitted", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <p>A form response has been submitted:</p>
                <table style="width:100%;border-collapse:collapse;margin:16px 0">
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Form</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{form_title}}</td></tr>
                  <tr><td style="padding:8px 12px;border:1px solid #eee"><strong>Submitted By</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{submitted_by}}</td></tr>
                  <tr style="background:#f8f8f8"><td style="padding:8px 12px;border:1px solid #eee"><strong>Date</strong></td><td style="padding:8px 12px;border:1px solid #eee">{{submitted_date}}</td></tr>
                </table>
            """),
        },
        "push": {"title": "Form Response: {{form_title}}", "body": "Submitted by {{submitted_by}}"},
    },
    "announcement": {
        "email": {
            "subject": "Nishka One - {{announcement_title}}",
            "body": _tpl("Announcement", """
                <p>Dear <strong>{{employee_name}}</strong>,</p>
                <div style="background:#E3F2FD;border:1px solid #90CAF9;border-radius:8px;padding:16px;margin:16px 0">
                  <h3 style="margin:0 0 8px;color:#1565C0">{{announcement_title}}</h3>
                  <p style="margin:0">{{announcement_body}}</p>
                </div>
            """),
        },
        "whatsapp": {"subject": "", "body": "ANNOUNCEMENT: {{announcement_title}} - {{announcement_body}} - Nishka Jewellery"},
        "push": {"title": "{{announcement_title}}", "body": "{{announcement_body}}"},
    },
}

DEFAULT_CHANNEL_CONFIG = {
    "email": {
        "channel": "email",
        "enabled": False,
        "smtp_server": "smtp.office365.com",
        "smtp_port": 587,
        "sender_email": "",
        "sender_password": "",
        "sender_name": "Nishka One",
        "use_tls": True,
    },
    "whatsapp": {
        "channel": "whatsapp",
        "enabled": False,
        "provider": "",
        "account_id": "",
        "bot_id": "",
        "access_token": "",
        "sandbox": False,
    },
    "sms": {
        "channel": "sms",
        "enabled": False,
        "provider": "",
        "api_key": "",
        "sender_id": "",
        "api_url": "",
    },
}


# ==================== CHANNELS (Credentials) ====================

@router.get("/channels")
async def get_all_channels():
    """Get all channel configurations (passwords masked)."""
    channels = {}
    async for doc in db[CHANNEL_COL].find({}, {"_id": 0}):
        ch = doc["channel"]
        if ch == "email" and doc.get("sender_password"):
            doc["sender_password"] = "********"
        if ch == "whatsapp" and doc.get("access_token"):
            doc["access_token"] = "********"
        if ch == "sms" and doc.get("api_key"):
            doc["api_key"] = "********"
        channels[ch] = doc

    # Fill defaults for missing channels
    for ch in ["email", "whatsapp", "sms"]:
        if ch not in channels:
            channels[ch] = DEFAULT_CHANNEL_CONFIG[ch].copy()

    return channels


@router.get("/channels/{channel}")
async def get_channel(channel: str):
    """Get a specific channel configuration."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")
    doc = await db[CHANNEL_COL].find_one({"channel": channel}, {"_id": 0})
    if not doc:
        return DEFAULT_CHANNEL_CONFIG[channel].copy()
    # Mask secrets
    if channel == "email" and doc.get("sender_password"):
        doc["sender_password"] = "********"
    if channel == "whatsapp" and doc.get("access_token"):
        doc["access_token"] = "********"
    if channel == "sms" and doc.get("api_key"):
        doc["api_key"] = "********"
    return doc


@router.put("/channels/{channel}")
async def update_channel(channel: str, config: Dict[str, Any] = Body(...)):
    """Update channel credentials. Masked fields (********) are preserved."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")

    existing = await db[CHANNEL_COL].find_one({"channel": channel})

    # Preserve masked passwords — don't overwrite with ********
    if channel == "email" and config.get("sender_password") == "********" and existing:
        config["sender_password"] = existing.get("sender_password", "")
    if channel == "whatsapp" and config.get("access_token") == "********" and existing:
        config["access_token"] = existing.get("access_token", "")
    if channel == "sms" and config.get("api_key") == "********" and existing:
        config["api_key"] = existing.get("api_key", "")

    # v213.13 (19/05/2026): Server-side validation — REJECT obviously
    # invalid configs before they make it into MongoDB. Before this guard,
    # the form silently accepted "Nishka One" as the sender_email and a
    # 1-character password, then the scheduler hammered M365 with auth
    # failures for weeks. With this check the user gets an immediate,
    # actionable error message instead of a silent runtime failure.
    if channel == "email":
        se = (config.get("sender_email") or "").strip()
        sp = config.get("sender_password") or ""
        if "@" not in se or "." not in se.split("@")[-1]:
            raise HTTPException(
                status_code=400,
                detail=f"Sender Email must be a valid email address (got: '{se}'). It should look like 'nishkaone@nishkajewellery.com', not the display name."
            )
        if len(sp) < 6 and sp != "********":
            raise HTTPException(
                status_code=400,
                detail=f"Password is too short ({len(sp)} characters). M365 App Passwords are 16 characters. Generate one at mysignins.microsoft.com → Security info → App passwords."
            )

    config["channel"] = channel
    config["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db[CHANNEL_COL].update_one(
        {"channel": channel}, {"$set": config}, upsert=True
    )

    # Sync email credentials to email_config collection (used by email_service.py)
    if channel == "email":
        email_doc = {
            "smtp_server": config.get("smtp_server", "smtp.office365.com"),
            "smtp_port": config.get("smtp_port", 587),
            "sender_email": config.get("sender_email", ""),
            "sender_password": config.get("sender_password", ""),
            "sender_name": config.get("sender_name", "Nishka One"),
            "use_tls": config.get("use_tls", True),
            "is_configured": bool(config.get("sender_email") and config.get("sender_password")),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        await db[EMAIL_CONFIG_COL].update_one({}, {"$set": email_doc}, upsert=True)

    return {"success": True, "message": f"{channel.title()} credentials saved"}


@router.post("/channels/{channel}/test")
async def test_channel(channel: str, recipient: str = Query(...), diagnostic: bool = Query(False, description="If true, runs a 5-step SMTP preflight (DNS → TCP → TLS → AUTH → send) and returns per-step status. Default false keeps backward-compatible behavior.")):
    """Send a test message through the specified channel.

    v213.14 (19/05/2026): With `?diagnostic=true`, runs an explicit 5-step
    SMTP preflight and returns per-step results so the operator sees
    EXACTLY which step failed. Replaces the old opaque "SMTP authentication
    failed" with breadcrumb-level visibility:
      • DNS  — resolve smtp_server hostname
      • TCP  — open socket to smtp_server:port
      • TLS  — STARTTLS handshake
      • AUTH — SMTP login with sender_email + sender_password
      • SEND — MAIL FROM + RCPT TO + small DATA payload to `recipient`
    """
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")

    if channel == "email" and diagnostic:
        import socket as _sock, smtplib as _smtp, ssl as _ssl, time as _time
        from email.mime.text import MIMEText as _MT
        from routes.email_service import get_email_config
        cfg = await get_email_config()
        host = cfg.get("smtp_server") or "smtp.office365.com"
        port = int(cfg.get("smtp_port") or 587)
        user = cfg.get("sender_email") or ""
        pwd  = cfg.get("sender_password") or ""
        steps = []
        def _push(name: str, ok: bool, ms: int, detail: str = ""):
            steps.append({"step": name, "ok": ok, "ms": ms, "detail": detail})

        # Step 1 — DNS resolution.
        t = _time.time()
        try:
            ip = _sock.gethostbyname(host)
            _push("DNS", True, int((_time.time() - t) * 1000), f"{host} → {ip}")
        except Exception as e:
            _push("DNS", False, int((_time.time() - t) * 1000), f"DNS lookup failed for '{host}': {e}")
            return {"diagnostic": True, "ok": False, "failed_at": "DNS", "steps": steps,
                    "hint": "Check the SMTP server hostname. For M365 use 'smtp.office365.com'."}

        # Step 2 — TCP connect.
        t = _time.time()
        try:
            with _sock.create_connection((host, port), timeout=10):
                pass
            _push("TCP", True, int((_time.time() - t) * 1000), f"connected to {host}:{port}")
        except Exception as e:
            _push("TCP", False, int((_time.time() - t) * 1000), f"TCP connect failed: {e}")
            return {"diagnostic": True, "ok": False, "failed_at": "TCP", "steps": steps,
                    "hint": "Render may be blocking outbound port 587 or your SMTP server is down. Verify with `nc -vz smtp.office365.com 587` from a Render shell."}

        # Step 3 — STARTTLS.
        t = _time.time()
        srv = None
        try:
            srv = _smtp.SMTP(host, port, timeout=20)
            srv.starttls(context=_ssl.create_default_context())
            srv.ehlo()
            _push("TLS", True, int((_time.time() - t) * 1000), "STARTTLS handshake succeeded")
        except Exception as e:
            _push("TLS", False, int((_time.time() - t) * 1000), f"STARTTLS failed: {e}")
            if srv:
                try: srv.close()
                except Exception: pass
            return {"diagnostic": True, "ok": False, "failed_at": "TLS", "steps": steps,
                    "hint": "TLS handshake failed. Most M365 tenants require STARTTLS on 587. If you're testing port 25 or 465 this is expected."}

        # Step 4 — AUTH.
        t = _time.time()
        try:
            srv.login(user, pwd)
            _push("AUTH", True, int((_time.time() - t) * 1000), f"SMTP AUTH succeeded as {user}")
        except _smtp.SMTPAuthenticationError as e:
            code = getattr(e, "smtp_code", "?")
            msg = (e.smtp_error or b"").decode("utf-8", "ignore") if isinstance(e.smtp_error, bytes) else str(e.smtp_error or "")
            _push("AUTH", False, int((_time.time() - t) * 1000), f"M365 returned {code}: {msg.strip()}")
            try: srv.quit()
            except Exception: pass
            # M365-specific error mapping.
            hint = "M365 rejected the credentials. Most common causes:"
            if "5.7.139" in msg or "Authentication unsuccessful" in msg.lower():
                hint = (
                    "M365 returned 5.7.139 — Basic Authentication is disabled for this tenant/user. "
                    "You MUST use an App Password (NOT your regular mailbox password). "
                    "Generate one at https://mysignins.microsoft.com/security-info → Security info → 'App passwords' → Create. "
                    "Then paste the 16-character App Password into the Password field."
                )
            elif "5.7.0" in msg:
                hint = "M365 returned 5.7.0 — the user's account is blocked or the password is wrong. Reset the App Password and try again."
            elif "5.1.0" in msg or "Bad sender" in msg.lower():
                hint = f"Sender Email '{user}' is not allowed to send mail through this M365 tenant. Verify it's a real licensed mailbox (not an alias)."
            return {"diagnostic": True, "ok": False, "failed_at": "AUTH", "steps": steps, "hint": hint}
        except Exception as e:
            _push("AUTH", False, int((_time.time() - t) * 1000), f"Unexpected AUTH error: {e}")
            try: srv.quit()
            except Exception: pass
            return {"diagnostic": True, "ok": False, "failed_at": "AUTH", "steps": steps,
                    "hint": "Unexpected error during SMTP login. Check that sender_email and sender_password are non-empty and not whitespace."}

        # Step 5 — SEND a tiny test message to `recipient`.
        t = _time.time()
        try:
            mm = _MT(
                f"<p>SMTP diagnostic test passed all 5 steps.</p><p>Sent from Nishka One.</p>",
                "html",
            )
            mm["Subject"] = "Nishka One — SMTP Diagnostic Test"
            mm["From"]    = user
            mm["To"]      = recipient
            srv.sendmail(user, [recipient], mm.as_string())
            _push("SEND", True, int((_time.time() - t) * 1000), f"sent to {recipient}")
        except _smtp.SMTPRecipientsRefused as e:
            _push("SEND", False, int((_time.time() - t) * 1000), f"Recipient refused: {e.recipients}")
            try: srv.quit()
            except Exception: pass
            return {"diagnostic": True, "ok": False, "failed_at": "SEND", "steps": steps,
                    "hint": f"M365 rejected the recipient '{recipient}'. Most M365 tenants will not relay mail to external addresses unless the sender is licensed and the recipient domain is allowed. Try with another internal address first."}
        except Exception as e:
            _push("SEND", False, int((_time.time() - t) * 1000), f"Send failed: {e}")
            try: srv.quit()
            except Exception: pass
            return {"diagnostic": True, "ok": False, "failed_at": "SEND", "steps": steps, "hint": "Unexpected error during sendmail."}

        try: srv.quit()
        except Exception: pass

        # Successful run — also close the circuit breaker so the scheduler resumes.
        try:
            from routes.scheduled_audits import _smtp_cb  # type: ignore
            _smtp_cb.manual_reset()
        except Exception:
            pass

        await db[NOTIF_LOG_COL].insert_one({
            "channel": "email", "to": recipient, "subject": "SMTP Diagnostic Test",
            "status": "sent", "diagnostic": True, "ms_per_step": {s["step"]: s["ms"] for s in steps},
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"diagnostic": True, "ok": True, "steps": steps,
                "hint": "All 5 SMTP steps passed. SMTP circuit breaker has been reset; scheduled email jobs will resume on the next tick (within 1 minute)."}

    if channel == "email":
        from routes.email_service import send_email
        html = """
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:20px">
            <div style="background:#1a1a2e;color:#fff;padding:20px;border-radius:10px 10px 0 0;text-align:center">
                <h2 style="margin:0">Nishka One</h2>
                <p style="margin:5px 0 0;opacity:0.8;font-size:13px">Test Email</p>
            </div>
            <div style="background:#fff;padding:24px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 10px 10px">
                <p>This is a test email from <strong>Nishka One Notification Center</strong>.</p>
                <p>If you received this, your Email SMTP configuration is working correctly.</p>
                <p style="color:#888;font-size:12px;margin-top:20px">Sent at: """ + (datetime.utcnow() + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S GST") + """</p>
            </div>
        </div>"""
        result = await send_email([recipient], "Nishka One - Test Email", html)
        if not result["success"]:
            await db[NOTIF_LOG_COL].insert_one({
                "channel": "email", "to": recipient, "subject": "Test Email",
                "status": "failed", "error": result.get("error", "Unknown"),
                "sent_at": datetime.now(timezone.utc).isoformat(),
            })
            raise HTTPException(status_code=400, detail=result["error"])
        await db[NOTIF_LOG_COL].insert_one({
            "channel": "email", "to": recipient, "subject": "Test Email",
            "status": "sent", "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return result

    elif channel == "whatsapp":
        # Placeholder — WhatsApp integration will be connected when provider is configured
        config = await db[CHANNEL_COL].find_one({"channel": "whatsapp"}, {"_id": 0})
        if not config or not config.get("access_token") or config["access_token"] == "********":
            raise HTTPException(status_code=400, detail="WhatsApp not configured. Please enter credentials first.")
        # Log the test attempt
        await db[NOTIF_LOG_COL].insert_one({
            "channel": "whatsapp",
            "to": recipient,
            "subject": "Test Message",
            "status": "pending_integration",
            "message": "WhatsApp integration will be connected when API provider is fully set up.",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": "WhatsApp credentials saved. Integration will be activated once provider API is connected."}

    elif channel == "sms":
        config = await db[CHANNEL_COL].find_one({"channel": "sms"}, {"_id": 0})
        if not config or not config.get("api_key") or config["api_key"] == "********":
            raise HTTPException(status_code=400, detail="SMS not configured. Please enter credentials first.")
        await db[NOTIF_LOG_COL].insert_one({
            "channel": "sms",
            "to": recipient,
            "subject": "Test Message",
            "status": "pending_integration",
            "message": "SMS integration will be connected when API provider is fully set up.",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": "SMS credentials saved. Integration will be activated once provider API is connected."}


# ==================== EVENT CONFIG (Enable/Disable Matrix) ====================

@router.get("/events")
async def get_event_configs():
    """Get all event notification configs."""
    configs = {}
    async for doc in db[EVENT_CONFIG_COL].find({}, {"_id": 0}):
        configs[doc["event_type"]] = doc

    # Fill defaults for missing events
    result = []
    for ev in DEFAULT_EVENTS:
        evt = ev["event_type"]
        if evt in configs:
            entry = configs[evt]
            entry["label"] = ev["label"]
            entry["category"] = ev["category"]
            result.append(entry)
        else:
            result.append({
                "event_type": evt,
                "label": ev["label"],
                "category": ev["category"],
                "sms": False,
                "whatsapp": False,
                "email": False,
                "push": True,  # Push enabled by default (free)
            })
    return result


@router.put("/events")
async def update_event_configs(configs: List[Dict[str, Any]] = Body(...)):
    """Bulk update event notification configs."""
    for cfg in configs:
        evt = cfg.get("event_type")
        if not evt:
            continue
        doc = {
            "event_type": evt,
            "sms": bool(cfg.get("sms", False)),
            "whatsapp": bool(cfg.get("whatsapp", False)),
            "email": bool(cfg.get("email", False)),
            "push": bool(cfg.get("push", True)),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        await db[EVENT_CONFIG_COL].update_one(
            {"event_type": evt}, {"$set": doc}, upsert=True
        )
    return {"success": True, "message": f"Updated {len(configs)} event configurations"}


# ==================== TEMPLATES ====================

@router.get("/templates")
async def get_all_templates():
    """Get all notification templates."""
    templates = []
    async for doc in db[TEMPLATE_COL].find({}, {"_id": 0}):
        templates.append(doc)

    # Fill defaults for events without templates (use pre-built defaults)
    existing = {(t["event_type"], t["channel"]) for t in templates}
    for ev in DEFAULT_EVENTS:
        for ch in ["email", "whatsapp", "sms"]:
            if (ev["event_type"], ch) not in existing:
                defaults = DEFAULT_TEMPLATES.get(ev["event_type"], {}).get(ch, {})
                templates.append({
                    "event_type": ev["event_type"],
                    "label": ev["label"],
                    "channel": ch,
                    "subject": defaults.get("subject", ""),
                    "body": defaults.get("body", ""),
                })
    return templates


@router.get("/templates/{event_type}")
async def get_event_templates(event_type: str):
    """Get templates for a specific event."""
    templates = {}
    async for doc in db[TEMPLATE_COL].find({"event_type": event_type}, {"_id": 0}):
        templates[doc["channel"]] = doc

    ev_info = next((e for e in DEFAULT_EVENTS if e["event_type"] == event_type), None)
    label = ev_info["label"] if ev_info else event_type

    for ch in ["email", "whatsapp", "sms"]:
        if ch not in templates:
            defaults = DEFAULT_TEMPLATES.get(event_type, {}).get(ch, {})
            templates[ch] = {
                "event_type": event_type,
                "label": label,
                "channel": ch,
                "subject": defaults.get("subject", ""),
                "body": defaults.get("body", ""),
            }
    return templates


@router.put("/templates/{event_type}/{channel}")
async def update_template(event_type: str, channel: str, template: Dict[str, Any] = Body(...)):
    """Update a notification template."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")

    doc = {
        "event_type": event_type,
        "channel": channel,
        "subject": template.get("subject", ""),
        "body": template.get("body", ""),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[TEMPLATE_COL].update_one(
        {"event_type": event_type, "channel": channel},
        {"$set": doc},
        upsert=True,
    )
    return {"success": True, "message": "Template saved"}


@router.post("/templates/seed-defaults")
async def seed_default_templates():
    """Seed all default templates into DB. Skips events that already have templates saved."""
    seeded = 0
    skipped = 0
    for ev in DEFAULT_EVENTS:
        evt = ev["event_type"]
        defaults = DEFAULT_TEMPLATES.get(evt, {})
        for ch in ["email", "whatsapp", "sms"]:
            existing = await db[TEMPLATE_COL].find_one({"event_type": evt, "channel": ch})
            if existing:
                skipped += 1
                continue
            tpl = defaults.get(ch, {})
            doc = {
                "event_type": evt,
                "channel": ch,
                "subject": tpl.get("subject", ""),
                "body": tpl.get("body", ""),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            await db[TEMPLATE_COL].update_one(
                {"event_type": evt, "channel": ch}, {"$set": doc}, upsert=True
            )
            seeded += 1
    return {"success": True, "message": f"Seeded {seeded} templates, skipped {skipped} existing"}


# ==================== NOTIFICATION LOG ====================

@router.get("/log")
async def get_notification_log(limit: int = 50, channel: str = None):
    """Get notification send log."""
    query = {}
    if channel:
        query["channel"] = channel
    logs = []
    async for doc in db[NOTIF_LOG_COL].find(query, {"_id": 0}).sort("sent_at", -1).limit(limit):
        logs.append(doc)
    return {"logs": logs, "count": len(logs)}


# ==================== SEND NOTIFICATION (Dispatcher) ====================

async def send_notification(event_type: str, recipients: Dict[str, List[str]], data: Dict[str, Any] = None):
    """
    Dispatch notification to enabled channels for a given event.
    recipients = {
        "email": ["a@b.com"],
        "whatsapp": ["+971..."],
        "push_employee_ids": ["007", "043"],
    }
    Returns summary of send results.
    """
    # Check which channels are enabled for this event
    event_cfg = await db[EVENT_CONFIG_COL].find_one({"event_type": event_type}, {"_id": 0})
    if not event_cfg:
        # Use defaults: push enabled, email/whatsapp/sms disabled until admin configures
        event_cfg = {"event_type": event_type, "push": True, "email": False, "whatsapp": False, "sms": False}

    results = {}
    data = data or {}

    # Email
    if event_cfg.get("email") and recipients.get("email"):
        try:
            template = await db[TEMPLATE_COL].find_one(
                {"event_type": event_type, "channel": "email"}, {"_id": 0}
            )
            if not template or (not template.get("subject") and not template.get("body")):
                template = DEFAULT_TEMPLATES.get(event_type, {}).get("email", {})
            subject = (template or {}).get("subject", f"Nishka One - {event_type}")
            body = (template or {}).get("body", "")
            body = _fill(body, data)
            subject = _fill(subject, data)

            from routes.email_service import send_email
            result = await send_email(recipients["email"], subject, body)
            results["email"] = result
            await db[NOTIF_LOG_COL].insert_one({
                "channel": "email", "event_type": event_type,
                "to": recipients["email"], "subject": subject,
                "status": "sent" if result.get("success") else "failed",
                "error": result.get("error"),
                "sent_at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception as e:
            results["email"] = {"success": False, "error": str(e)}

    # WhatsApp (Meta Cloud API)
    if event_cfg.get("whatsapp") and recipients.get("whatsapp"):
        try:
            from routes.whatsapp_service import send_whatsapp_text
            template = await db[TEMPLATE_COL].find_one(
                {"event_type": event_type, "channel": "whatsapp"}, {"_id": 0}
            )
            if not template or not template.get("body"):
                template = DEFAULT_TEMPLATES.get(event_type, {}).get("whatsapp", {})
            msg_body = (template or {}).get("body", f"Nishka One notification: {event_type}")
            msg_body = _fill(msg_body, data)

            wa_results = []
            for phone in recipients["whatsapp"]:
                result = await send_whatsapp_text(phone, msg_body)
                wa_results.append(result)
                await db[NOTIF_LOG_COL].insert_one({
                    "channel": "whatsapp", "event_type": event_type,
                    "to": phone, "message": msg_body[:100],
                    "status": "sent" if result.get("success") else "failed",
                    "error": result.get("error"),
                    "message_id": result.get("message_id"),
                    "sent_at": datetime.now(timezone.utc).isoformat(),
                })
            results["whatsapp"] = {
                "success": any(r.get("success") for r in wa_results),
                "sent": sum(1 for r in wa_results if r.get("success")),
                "total": len(wa_results),
            }
        except Exception as e:
            results["whatsapp"] = {"success": False, "error": str(e)}

    # Push Notifications (Expo)
    if event_cfg.get("push") and recipients.get("push_employee_ids"):
        try:
            from routes.push_service import send_push_to_employees
            push_template = DEFAULT_TEMPLATES.get(event_type, {}).get("push", {})
            title = _fill(push_template.get("title", f"Nishka One - {event_type}"), data)
            body = _fill(push_template.get("body", ""), data)

            result = await send_push_to_employees(
                recipients["push_employee_ids"], title, body, data
            )
            results["push"] = result
            await db[NOTIF_LOG_COL].insert_one({
                "channel": "push", "event_type": event_type,
                "to": recipients["push_employee_ids"],
                "title": title, "body": body[:100],
                "status": "sent" if result.get("success") else "failed",
                "sent": result.get("sent", 0),
                "sent_at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception as e:
            results["push"] = {"success": False, "error": str(e)}

    return results
