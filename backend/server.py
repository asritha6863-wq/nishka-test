"""
Nishka One - Seamless Operations & Workforce Engine
Main application entry point.
All routes are organized in /app/backend/routes/
"""
from fastapi import FastAPI, HTTPException, Request
# (StaticFiles no longer needed — pt.438)
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from starlette.middleware.cors import CORSMiddleware
import logging
import os
import traceback
import asyncio

from database import client

# Import all route modules
from routes import (
    auth, permissions, audit, users, branches, departments, designations,
    forms, responses, schemes, notifications, settings, sops, tasks,
    tickets, targets, scores, sales, reports, portal, backup, incentive_settings,
    incentive_pool,
    profile_requests, masters, attendance, shifts, payroll,
    erp_integration, sales_entries, excel_upload, sales_dashboard,
    email_service, performance_reports, notification_center,
    hr_scheduler, employee_import, crm, crm_meta, crm_store_idle_scheduler, crm_wishing_report_scheduler, crm_wisher_nudge_scheduler, crm_wisher_escalation_scheduler, salesperson_aliases, gp_distribution
)
from routes import analytics_dashboard, alert_scheduler, analytics_pdf, biotime_sync, walk_ins, scheduled_reports, customers, scheduled_audits, incentive_nudge_scheduler, special_duty, system_status, release_notes, unassigned_director_reminder, email_settings, morning_brief_scheduler, sop_knowledge_base, weekly_radar_scheduler, whatsapp_engati, sales_report_scheduler, data_hygiene, ai_search, otp_auth, incentive_exemptions, incentive_settlements, trusted_devices, category_remap, security, doc_expiry_scheduler, staff_reminders, security_digest_scheduler

# API documentation metadata
tags_metadata = [
    {"name": "Health", "description": "System health and status checks"},
    {"name": "Auth", "description": "Login and password management"},
    {"name": "Users", "description": "Employee/User CRUD, teams, celebrations, documents"},
    {"name": "Branches", "description": "Branch management"},
    {"name": "Departments", "description": "Department management and entity audit logs"},
    {"name": "Designations", "description": "Designation (job title) management"},
    {"name": "Permissions", "description": "Module visibility and RBAC role permissions"},
    {"name": "Forms", "description": "Performance form builder - create, approve, publish"},
    {"name": "Responses", "description": "Form responses, reviews, assessment routing"},
    {"name": "Schemes", "description": "Scheme incentive tracking and bulk payments"},
    {"name": "Notifications", "description": "Notification system and SLA monitoring"},
    {"name": "Settings", "description": "Score weights and SLA configuration"},
    {"name": "SOPs", "description": "Standard Operating Procedures - CRUD, approval, daily tasks"},
    {"name": "Tasks", "description": "Manual task management"},
    {"name": "Tickets", "description": "Helpdesk ticketing with SLA workflow"},
    {"name": "Targets", "description": "Store and employee target management"},
    {"name": "Scores", "description": "Score calculation engine"},
    {"name": "Sales", "description": "Sales recording, dashboard, categories, metrics"},
    {"name": "Reports", "description": "Reports, Excel uploads/downloads, admin statistics"},
    {"name": "Audit", "description": "Audit log with IP geolocation tracking"},
    {"name": "Portal", "description": "Web Admin Portal"},
    {"name": "Attendance", "description": "Check-in/out tracking and leave management"},
    {"name": "Shifts & Roster", "description": "Shift master, weekly off rules, holidays, roster, leave accrual"},
    {"name": "Payroll", "description": "Salary grades, employee salary, advances, payroll processing, payslips"},
    {"name": "ERP Integration", "description": "JewelStep ERP connection, config, and data sync"},
    {"name": "Sales Entries", "description": "Manual and ERP-synced sales data for incentive calculation"},
]

app = FastAPI(
    title="Nishka One API",
    description="Nishka One - Seamless Operations & Workforce Engine for Nishka Jewellery (UAE). Covers Sales, CRM, Attendance, HR, Assessments, Helpdesk/SLA, Scheme Incentives, SOPs, Payroll, and a full Web Admin Portal.",
    version="2.0.0",
    openapi_tags=tags_metadata,
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# Include all routers
app.include_router(auth.router)
app.include_router(otp_auth.router)
app.include_router(permissions.router)
from routes import permission_copy as _permission_copy  # pt.601 — Permission Center: copy a colleague's access
app.include_router(_permission_copy.router)
from routes import shared_mobiles as _shared_mobiles  # pt.604 — staff records sharing one mobile number
app.include_router(_shared_mobiles.router)
from routes import store_head_hold as _store_head_hold  # pt.605 — store heads' Monday messages → Tuesday 10:00
app.include_router(_store_head_hold.router)
from routes import team_chat as _team_chat  # pt.606 — Nishka Chat
app.include_router(_team_chat.router)
from routes import chat_templates as _chat_templates  # pt.611 — saved wordings for channel notices
app.include_router(_chat_templates.router)
app.include_router(audit.router)
app.include_router(users.router)
app.include_router(branches.router)
app.include_router(departments.router)
app.include_router(designations.router)
from routes import form_recall as _form_recall  # pt.482 — recall (keep/reopen/reset) + HR send-back; registered BEFORE forms.router
app.include_router(_form_recall.router)
from routes import form_private_answers as _form_private_answers  # pt.509 — sealed answers (007 only); BEFORE forms.router (/forms/{form_id})
app.include_router(_form_private_answers.router)
app.include_router(forms.router)
from routes import form_routes as _form_routes  # pt.479 — review routes ("the chain")
app.include_router(_form_routes.router)
app.include_router(responses.router)
app.include_router(schemes.router)
app.include_router(notifications.router)
app.include_router(settings.router)
app.include_router(sops.router)
app.include_router(sop_knowledge_base.router)
from routes import task_work   # Tasks phase 3 — must come before tasks.router so /api/tasks/projects etc. beat /api/tasks/{task_id}
app.include_router(task_work.router)
app.include_router(tasks.router)
app.include_router(tickets.router)
from routes import hr_vacancy  # HR module step 1: vacancy request -> approval -> open job
app.include_router(hr_vacancy.router)
from routes import hr_careers  # HR module step 2: public Careers page + Apply (no login)
app.include_router(hr_careers.router)
from routes import hr_recruitment  # HR module step 3A: candidates, CV bank, ranking, talent pool, position master
app.include_router(hr_recruitment.router)
from routes import hr_portal, hr_hiring  # HR module step 3B: candidate portal, invitation, interviews, offer, joining
app.include_router(hr_portal.router)
app.include_router(hr_hiring.router)
from routes import hr_people  # HR module step 4: employee register, ERP logins, company structure, post approvals
app.include_router(hr_people.router)
app.include_router(hr_people.public)
from routes import hr_onboarding  # HR module step 5: onboarding, probation, induction, L&D
app.include_router(hr_onboarding.router)
from routes import hr_assets  # HR module step 6: company assets
app.include_router(hr_assets.router)
from routes import hr_complaints  # HR module step 7: complaints
app.include_router(hr_complaints.router)
from routes import hr_exits  # HR module step 9: exits with clearance, intern conversion
app.include_router(hr_exits.router)
from routes import ic_budget  # Internal Controller module: financial year and budget
app.include_router(ic_budget.router)
from routes import ic_purchase  # Internal Controller: purchase review queue and budget panel
app.include_router(ic_purchase.router)
# Internal Controller projects are switched off (the owner removed the Projects module); routes/ic_projects.py and its data are kept
from routes import ic_audit  # Internal Controller: dashboard, units, employee activity, Excel backup
app.include_router(ic_audit.router)
from routes import ic_books  # Internal Controller: books imported from the accounting software, trial balance, ledger, P&L, balance sheet
app.include_router(ic_books.router)
from routes import chairman_report  # the Chairman's report: text + spoken script
app.include_router(chairman_report.router)
from routes import my_work  # Home: what waits for me today
app.include_router(my_work.router)
from routes import hr_dashboard  # HR module: dashboard numbers
app.include_router(hr_dashboard.router)
from routes import ticket_delete  # pt.585 — SuperAdmin / 007 delete (backup kept, number reused) + restore
app.include_router(ticket_delete.router)
from routes import ticket_edit  # pt.588 — raiser edits · approver / IT fix the type within the department
app.include_router(ticket_edit.router)
from routes import salary_upload  # pt.592 — upload salaries (Excel) into Employee Management
app.include_router(salary_upload.router)
from routes import ticket_store_confirm  # pt.593 — store confirms + rates a finished ticket from e-mail
from routes import ticket_desk  # pt.594 — portal ticket desk: remind / escalate / approve on behalf / reassign
from routes import ticket_extra_approval, mistake_fines  # pt.595 — IT asks one more leader · mistake fines + Monday store-head e-mail
app.include_router(ticket_store_confirm.router)
from routes import ticket_handler_mail  # pt.627 — e-mail to the ticket handler + 24-hourly reminders until they react ('Checking now' page)
app.include_router(ticket_handler_mail.router)
app.include_router(ticket_desk.router)
app.include_router(ticket_extra_approval.router)
app.include_router(mistake_fines.router)
from routes import tutorials  # pt.597 — step-by-step module tutorials (in-app only) · PDF / PowerPoint · send + who opened
app.include_router(tutorials.router)
app.include_router(targets.router)
app.include_router(scores.router)
app.include_router(sales.router)
app.include_router(reports.router)
app.include_router(portal.router)
app.include_router(backup.router)
app.include_router(incentive_settings.router)
app.include_router(incentive_pool.router)
app.include_router(incentive_exemptions.router)
app.include_router(incentive_settlements.router)
app.include_router(trusted_devices.router)
app.include_router(category_remap.router)
app.include_router(ai_search.router)
app.include_router(profile_requests.router)
app.include_router(masters.router)
app.include_router(attendance.router)
app.include_router(shifts.router)
from routes import duty_roster as _duty_roster  # noqa: E402  pt.414
from routes import duty_roster_ops as _duty_roster_ops  # noqa: E402  pt.485 — nudge + Monday digest (literal paths, before the main router)
app.include_router(_duty_roster_ops.router)
from routes import leave_documents as _leave_documents  # noqa: E402  pt.634 — medical certificate / ticket on leave requests
app.include_router(_leave_documents.router)
from routes import leave_doc_report as _leave_doc_report  # noqa: E402  pt.635 — Leave Documents report (portal)
app.include_router(_leave_doc_report.router)
from routes import leave_doc_reminder as _leave_doc_reminder  # noqa: E402  pt.636 — reminder limit + manager list settings
app.include_router(_leave_doc_reminder.router)
from routes import leave_ticket_check as _leave_ticket_check  # noqa: E402  pt.636 — travel dates read from the ticket
app.include_router(_leave_ticket_check.router)
from routes import duty_roster_cover as _duty_roster_cover  # noqa: E402  pt.535 — emergency cover + sick notes
app.include_router(_duty_roster_cover.router)
app.include_router(_duty_roster.router)
app.include_router(payroll.router)
app.include_router(erp_integration.router)
app.include_router(sales_entries.router)
app.include_router(excel_upload.router)
from routes import target_gap_ops as _target_gap_ops  # noqa: E402  pt.488 — missing-GP-target WhatsApp + opening pack (literal paths, before the main router)
app.include_router(_target_gap_ops.router)
from routes import upload_checklist as _upload_checklist  # noqa: E402  pt.488 — monthly upload checklist
app.include_router(_upload_checklist.router)
app.include_router(sales_dashboard.router)
app.include_router(email_service.router)
app.include_router(performance_reports.router)
app.include_router(notification_center.router)
app.include_router(hr_scheduler.router)
app.include_router(employee_import.router)
app.include_router(salesperson_aliases.router)
from routes import alert_routing_preview
app.include_router(alert_routing_preview.router)
app.include_router(gp_distribution.router)
from routes import approval_digest as _approval_digest  # pt.521 — morning approvals WhatsApp
app.include_router(_approval_digest.router)
from routes import attendance_sheet as _attendance_sheet  # pt.523 — monthly attendance sheet for salary
app.include_router(_attendance_sheet.router)
from routes import salary_sheet as _salary_sheet  # pt.526 — salaries from one Excel sheet
app.include_router(_salary_sheet.router)
from routes import payroll_flow as _payroll_flow  # pt.527 — payroll approval steps (007 sets them) + payslip hold
app.include_router(_payroll_flow.router)
from routes import late_warning as _late_warning  # pt.527 — WhatsApp late warnings + 25th salary reminder to HR
app.include_router(_late_warning.router)
from routes import portal_login as _portal_login  # pt.528 — admin portal: password + WhatsApp code, one-time password change
app.include_router(_portal_login.router)
from routes import signin_security as _signin_security  # pt.529 — sign-in code channels, trusted computers, Password Progress Board
app.include_router(_signin_security.router)
from routes import missed_punch_alert as _missed_punch  # pt.524 — Monday 10:30 missing punch-ins WhatsApp
app.include_router(_missed_punch.router)
app.include_router(crm.router)
app.include_router(security.router)
app.include_router(crm_meta.router)
app.include_router(crm_store_idle_scheduler.router)
app.include_router(crm_wishing_report_scheduler.router)
app.include_router(crm_wisher_nudge_scheduler.router)
app.include_router(crm_wisher_escalation_scheduler.router)
app.include_router(analytics_dashboard.router)
app.include_router(alert_scheduler.router)
app.include_router(analytics_pdf.router)
app.include_router(biotime_sync.router)
app.include_router(walk_ins.router)
app.include_router(scheduled_reports.router)
app.include_router(scheduled_audits.router)
app.include_router(customers.router)
app.include_router(incentive_nudge_scheduler.router)
app.include_router(special_duty.router)
app.include_router(system_status.router)
app.include_router(data_hygiene.router)  # v213.173 — Admin Data Hygiene scan
app.include_router(release_notes.router)  # v213.54 — Leadership release notes PDF
from routes import app_update as _app_update  # noqa: E402
app.include_router(_app_update.router)  # pt.401 — App Update Nudge (build policy + fleet)
from routes import module_audit as _module_audit  # noqa: E402
app.include_router(_module_audit.router)  # pt.402 — Module Audit Report (who sees which module, per store)
app.include_router(unassigned_director_reminder.router)  # v213.63 — Stale-unassigned reminder
app.include_router(email_settings.router)  # v213.77 — Centralized email settings hub
app.include_router(morning_brief_scheduler.router)  # v213.77 — Morning Spotlight Brief
app.include_router(weekly_radar_scheduler.router)  # v213.116 — Weekly Stock Radar
app.include_router(whatsapp_engati.router)  # v213.118 — WhatsApp via Engati (ConnectPanels)
from routes import whatsapp_nexus  # pt.459 — e& enterprise Nexus (primary WhatsApp / SMS provider)
app.include_router(whatsapp_nexus.router)
from routes import ai_assistant  # pt.460 — Claude assistant chat + upload summaries
app.include_router(ai_assistant.router)
from routes import ai_briefing  # pt.461 — 10:00 UAE morning AI briefing (company + per-store) + cron
app.include_router(ai_briefing.router)
app.include_router(ai_briefing.cron_router)
from routes import scheduled_jobs as _scheduled_jobs  # pt.531 — the server's own clock for the platform-cron jobs (trial → 007 only)
app.include_router(_scheduled_jobs.router)
from routes import weekly_backup  # pt.577 — Sunday 02:00 UAE backup → file storage, restore check, last 8 kept, WhatsApp to admins
app.include_router(weekly_backup.router)
from routes import employee_welcome  # pt.579 — 'Send welcome' WhatsApp for new joiners (Employee Management)
app.include_router(employee_welcome.router)
from routes import ai_voice  # pt.462 — voice questions + spoken answers for the assistant
app.include_router(ai_voice.router)
from routes import whatsapp_inbound  # pt.463 — WhatsApp replies to the briefing → Claude answers
app.include_router(whatsapp_inbound.router)
app.include_router(sales_report_scheduler.router)  # v213.125 — Daily Sales Report (PDF)
from routes import overstock_alerts_scheduler  # pt.271 — Monday overstock alerts + six-store template reminder
app.include_router(overstock_alerts_scheduler.router)
app.include_router(overstock_alerts_scheduler.reminder_router)
app.include_router(doc_expiry_scheduler.router)  # pt.224 — Document Expiry digest
app.include_router(security_digest_scheduler.router)  # pt.248 — Weekly Security Digest
from routes import hr_expiry_alerts  # pt.261 — HR expiry milestone alerts
app.include_router(hr_expiry_alerts.router)
from routes import keep_warm, unassigned_sales, zero_cost_sales  # pt.251/252
app.include_router(keep_warm.router)  # pt.251 — self-ping + dashboard pre-warm
app.include_router(unassigned_sales.router)  # pt.251 — UNASSIGNED sales fix-up
app.include_router(zero_cost_sales.router)  # pt.252 — zero-cost gold rows report + inline fix
app.include_router(staff_reminders.router)  # pt.224 — Bulk "missing info" reminders
from routes import walk_in_summary  # v213.114 — Walk-In Daily Summary (manager/director/COO)
from routes import direct_messages  # pt.289 — "Message on Nishka" colleague DMs
from routes import workflow_builder  # v213.178 — Custom Workflow Builder
app.include_router(walk_in_summary.router)
app.include_router(direct_messages.router)
app.include_router(workflow_builder.router)  # v213.178 — Custom Workflow Builder
from routes import procurement  # pt.273 — ERP Procurement module
app.include_router(procurement.router)
from routes import procurement_ack_score, procurement_spend_export  # pt.583 — supplier acceptance scoreboard · branch × category spend sheet (before /suppliers/{id})
app.include_router(procurement_ack_score.router)
app.include_router(procurement_spend_export.router)
from routes import procurement_resend  # pt.572 — "Resend approval link" on a waiting request
app.include_router(procurement_resend.router)
from routes import procurement_handover  # pt.624 — "Hand over" a request to another person
app.include_router(procurement_handover.router)
from routes import approver_contacts  # pt.626 — Missing Contact List: approvers without an e-mail / mobile
app.include_router(approver_contacts.router, prefix="/api")
from routes import approval_speed_report  # pt.572 — weekly approval speed report (working time only)
app.include_router(approval_speed_report.router)
from routes import procurement_catalog  # pt.283 — categories, catalogue chips, attachments (object storage)
app.include_router(procurement_catalog.router)
from routes import procurement_billscan  # pt.284 — bill photo scan (gpt-5.4-mini)
app.include_router(procurement_billscan.router)
from routes import procurement_quotescan  # pt.434 — quotation scan → PO (web · app · WhatsApp)
app.include_router(procurement_quotescan.router)
from routes import procurement_grnscan  # pt.435 — receive by photo (delivery note → GRN lines)
app.include_router(procurement_grnscan.router)
from routes import procurement_grnproof  # pt.436 — delivery note signature · proof of delivery to the supplier
app.include_router(procurement_grnproof.router)
from routes import procurement_budget, procurement_recurring  # pt.285 — category budgets, recurring bills
app.include_router(procurement_budget.router)
app.include_router(procurement_recurring.router)
from routes import procurement_setup  # pt.316 — IT setup tickets from approved IT purchases
app.include_router(procurement_setup.router)
from routes import procurement_overheads  # pt.323 — Salary / Incentive / Rent overheads next to procurement spend
app.include_router(procurement_overheads.router)
from routes import procurement_suppliers_import  # pt.378 — supplier master import (xlsx / csv); before po_docs so /suppliers/import-template.xlsx beats /suppliers/{id}
app.include_router(procurement_suppliers_import.router)
from routes import procurement_po_docs  # pt.343 — PO logo, signature readiness, e-mail PO to supplier, supplier PO history
app.include_router(procurement_po_docs.router)
from routes import procurement_supplier_dedupe  # pt.643 — one company, one supplier card (same-company check, merge, 'not a supplier' names)
app.include_router(procurement_supplier_dedupe.router)
from routes import procurement_subscriptions  # pt.645 — subscriptions: listed once, the monthly bill raised by itself or with one tap
app.include_router(procurement_subscriptions.router)
from routes import procurement_po_signed  # pt.554 — supplier's signed & stamped PO copy (kept on record; counts as acceptance)
app.include_router(procurement_po_signed.router)
from routes import procurement_bankcheck, procurement_topups, procurement_import_dash  # pt.556 — bank check on bills · budget top-ups · import PO dashboard
app.include_router(procurement_bankcheck.router)
app.include_router(procurement_topups.router)
app.include_router(procurement_import_dash.router)
from routes import approver_access  # pt.559 — Permission Center: approvers who cannot open Procurement
app.include_router(approver_access.router)
from routes import procurement_docs  # pt.560 — supplier card + PO documents
app.include_router(procurement_docs.router)
from routes import procurement_pages  # pt.564 — who sees which Procurement page
app.include_router(procurement_pages.router)
from routes import ticket_sim  # pt.560 — SIM package + monthly cost check
app.include_router(ticket_sim.router)
from routes import procurement_po_approval, procurement_inbox  # pt.516 — PO approval boxes · supplier e-mail replies read from the mailbox
app.include_router(procurement_po_approval.router)
app.include_router(procurement_inbox.router)
from routes import procurement_payreq  # pt.443 — ask Accounts to pay (advance / balance / full) from the PO
app.include_router(procurement_payreq.router)
from routes import procurement_payments_board  # pt.518 — paid vs unpaid board + supplier payment statement
app.include_router(procurement_payments_board.router)
from routes import procurement_paydue  # pt.567 — payment board · payment due dates · Monday 'nobody asked' summary
app.include_router(procurement_paydue.router)
from routes import procurement_bulk  # pt.569 — Approve all on every procurement approval list (requests / POs / payments)
app.include_router(procurement_bulk.router)
from routes import procurement_backdate_report  # pt.550 — monthly Back-Date Report (who / how many days / why)
app.include_router(procurement_backdate_report.router)
from routes import gold_karat_rates  # pt.550 — the day's 24K / 22K / 18K / 14K rates entered on the sales upload
app.include_router(gold_karat_rates.router)
from routes import account_unlock  # pt.345 — self-unlock with a code, admin one-tap unlock links
app.include_router(account_unlock.router)
from routes import not_me  # pt.408 — "This wasn't me — sign out all devices" link in the sign-in e-mail
app.include_router(not_me.router)
from routes import ticket_setup, whatsapp_delivery  # pt.317 — setup checklist + sealed hand-over · WhatsApp delivery board
from routes import build_status  # pt.367 — live-build vs saved-code banner
app.include_router(ticket_setup.router)
from routes import ticket_escalation  # pt.324 — helpdesk assignment pings · Emergency tickets · escalation engine
app.include_router(ticket_escalation.router)
from routes import ticket_actions  # pt.326 — quick replies · store reopen · follow-up tickets
app.include_router(ticket_actions.router)
from routes import ticket_handoff  # noqa: E402  pt.538 — loop in another department / hand over
app.include_router(ticket_handoff.router)
from routes import service_desk  # noqa: E402  Service Desk phase 1 — support groups, availability, incident / request, SLA by priority, canned replies
app.include_router(service_desk.router)
from routes import ticket_purchase_gate  # noqa: E402  pt.650 — Supply Chain purchase: the SCM head approves → Procurement takes it over
app.include_router(ticket_purchase_gate.router)
from routes import ticket_item_handover  # noqa: E402  pt.650 — an item was handed over: who received it · confirm or close
app.include_router(ticket_item_handover.router)
from routes import ticket_training  # noqa: E402  pt.612 — training tickets: escalate to the L&D planner · training date + plan
app.include_router(ticket_training.router)
from routes import ticket_training_after  # noqa: E402  pt.614 — training feedback · monthly attendance report · rebook the staff who missed
app.include_router(ticket_training_after.router)
from routes import ticket_training_admin  # noqa: E402  pt.617 — training access (Permission Center) · training status page
app.include_router(ticket_training_admin.router)
from routes import ticket_training_own  # noqa: E402  pt.628 — Training module on Home: the planner starts a training himself · my trainings
app.include_router(ticket_training_own.router)
from routes import ticket_training_cert  # noqa: E402  pt.629 — training certificate (PDF) · the signatures on it
app.include_router(ticket_training_cert.router)
from routes import ticket_training_verify  # noqa: E402  pt.631 — the page behind the QR code on a training certificate (no sign-in)
app.include_router(ticket_training_verify.router)
from routes import view_as as view_as_routes  # noqa: E402  pt.617 — View As Staff (Super Admin / 007, view only)
app.include_router(view_as_routes.router)
from routes import download_log as download_log_routes  # noqa: E402  pt.617 — who downloaded which attendance file
app.include_router(download_log_routes.router)
from routes import target_upload_log  # noqa: E402  pt.540 — target upload change log + restore
app.include_router(target_upload_log.router)
from routes import ticket_jobs  # pt.327 — digest Excel e-mail · daily plan · trend alerts · confirmation nudges
app.include_router(ticket_jobs.router)
from routes import ticket_payment  # pt.329 — JewelStep payment-mode correction tickets + weekly register
app.include_router(ticket_payment.router)
from routes import ticket_rating  # pt.330 — one-tap store rating (confirm & rate) · low-rating copy to Level 2
app.include_router(ticket_rating.router)
from routes import ticket_spares  # pt.334 — spare device check + hand-over from the ticket
app.include_router(ticket_spares.router)
from routes import admin_test_data  # pt.331 — SuperAdmin test-data reset (helpdesk + procurement)
app.include_router(admin_test_data.router)
from routes import procurement_joiner  # pt.329 — New Joiner Kit
app.include_router(procurement_joiner.router)
app.include_router(whatsapp_delivery.router)
from routes import message_log as _message_log  # pt.532 — Message Log (WhatsApp · e-mail · in-app per person)
app.include_router(_message_log.router)
from routes import whatsapp_credit as _wa_credit  # pt.633 — WhatsApp credit ran out: warning + resend of what was refused
app.include_router(_wa_credit.router)
from routes import whatsapp_po_copy  # pt.379 — PO copy from WhatsApp (inbound message webhook → attachment)
app.include_router(whatsapp_po_copy.router)
from routes import scheme_targets  # noqa: E402  — pt.380 scheme targets · POS instalment report importer · overdue reminders
app.include_router(scheme_targets.router)
app.include_router(scheme_targets.cron_router)
from routes import scheme_payouts  # noqa: E402  — pt.381 scheme policy · Monday payout runs · customer CRM · customer nudges
app.include_router(scheme_payouts.router)
app.include_router(scheme_payouts.cron_router)
from routes import scheme_crm  # noqa: E402  — pt.385 materialised CRM states · follow-up desk · overdue nudges · store trend
app.include_router(scheme_crm.router)
from routes import scheme_reminders  # noqa: E402  — pt.489 one-click WhatsApp payment reminders (Nexus template)
app.include_router(scheme_reminders.router)
from routes import crm_whatsapp  # noqa: E402  — pt.490 CRM WhatsApp buttons send from Nishka's number
app.include_router(crm_whatsapp.router)
from routes import scheme_auto_reminders, customer_wa_history  # noqa: E402  — pt.491 automatic reminders + monthly summary · per-customer WhatsApp history
app.include_router(scheme_auto_reminders.router)
app.include_router(customer_wa_history.router)
from routes import scheme_part_payments  # noqa: E402  — pt.492 part payments (not a whole number of instalments)
app.include_router(scheme_part_payments.router)
from routes import branch_docs  # noqa: E402  — pt.493 store licences (Trade licence / Ejari / labour card) + renewal alerts
app.include_router(branch_docs.router)
from routes import branch_docs_export  # noqa: E402  — pt.495 renewal calendar Excel / PDF + fill-in sheet import
app.include_router(branch_docs_export.router)
from routes import customer_access  # noqa: E402  — pt.395 store-head view-only customer access · customer-data uploaders
app.include_router(customer_access.router)
app.include_router(customer_access.cron_router)
from routes import upload_alerts  # noqa: E402  — pt.388 21:00 pending sales-upload WhatsApp to uploaders
app.include_router(upload_alerts.router)
app.include_router(upload_alerts.cron_router)
app.include_router(build_status.router)
from routes import password_reset  # pt.318 — forgot password (WhatsApp OTP)
app.include_router(password_reset.router)
from routes import procurement_statements  # pt.286 — supplier statements PDF
app.include_router(procurement_statements.router)
from routes import procurement_alerts  # pt.276 — approval notifications + aging alerts
app.include_router(procurement_alerts.router)
app.include_router(procurement_alerts.deliveries_router)  # pt.277 — PO delivery reminders
from routes import stock_turn_trailing_digest  # pt.348 — Monday trailing digest (Stock Turn)
app.include_router(stock_turn_trailing_digest.router)
from routes import gp_flag_alerts  # pt.358 — capped-bill (profit warning) alerts
app.include_router(gp_flag_alerts.router)
from routes import gp_flag_review  # pt.359 — review / accept / nudge capped bills from the app + one-tap links
app.include_router(gp_flag_review.router)
from routes import assets  # pt.308 — IT asset register (hand-over, receipt confirmation, import/export)
app.include_router(assets.router)
app.include_router(procurement_alerts.links_router)  # pt.280 — short links for WhatsApp deep links
from routes import travel, travel_desk  # pt.353 — Travel requests (approvals · travel desk · bill to Accounts)
app.include_router(travel.router)
app.include_router(travel_desk.router)
from routes import travel_reports  # pt.354 — travel spend reports · trip calendar · passport-nudge cron
app.include_router(travel_reports.router)
app.include_router(travel_reports.cron_router)
from routes import travel_claims  # pt.355 — expense claims against a trip (traveler → line manager → Accounts)
app.include_router(travel_claims.router)
from routes import mobile_punch  # pt.432 — mobile punch-in for all staff: rules, readiness, announcement, punch reminders
app.include_router(mobile_punch.router)
from routes import travel_desk_tools  # pt.372 — desk booking helpers: quote reader · e-ticket reader · RFQ · checklist · fare memory · links
app.include_router(travel_desk_tools.router)
from routes import travel_quick_confirm  # pt.376 — requester one-tap confirm link (public page, hashed single-use token)
app.include_router(travel_quick_confirm.router)
from routes import travel_hotel  # pt.509 — hotel booking loop: ask hotels → hotel reply link → options → booking request → Accounts pay → confirmation
app.include_router(travel_hotel.router)
from routes import travel_hotels, travel_hotel_inbox  # pt.511 — hotel list + scorecard + check-in WhatsApp · hotel replies read from the mailbox (MS Graph)
app.include_router(travel_hotels.router)
app.include_router(travel_hotel_inbox.router)
from routes import travel_hotel_stay  # pt.512 — check-out WhatsApp + 1-tap hotel rating + share card
app.include_router(travel_hotel_stay.router)
from routes import procurement_quick_decide  # pt.425 — approver one-tap decide link from the approval alert
app.include_router(procurement_quick_decide.router)
from routes import punch_approval  # pt.502 — manager punch at another store → one-tap approve / reject by their manager
app.include_router(punch_approval.router)
from routes import ticket_quick_decide  # pt.507 — one-tap Approve / Reject of ticket approvals from WhatsApp
app.include_router(ticket_quick_decide.router)
from routes import approval_engine  # pt.508 — one approval engine: WhatsApp once (24 h) + e-mail buttons (48 h) + e-mail reminders
app.include_router(approval_engine.router)
from routes import wa_links  # pt.547 — short uniform WhatsApp links (/l/<code>) + who gets one-tap approve links (management)
app.include_router(wa_links.router)
from routes import ticket_approval_speed  # pt.508 — Helpdesk approval speed (manager / director steps, slowest first)
app.include_router(ticket_approval_speed.router)
from routes import ticket_workload  # pt.639 — open tickets per person and issue type · 'Spread the load' between the Level 1 people
app.include_router(ticket_workload.router)
from routes import ticket_mistakes  # pt.516 — Helpdesk "who made the most mistakes" report
app.include_router(ticket_mistakes.router)
from routes import push_web  # pt.425 — browser / phone push subscriptions + storage health
app.include_router(push_web.router)
from routes import region_check  # pt.282 — backend ⇄ MongoDB region diagnostics
app.include_router(region_check.router)
from routes import attendance_board  # pt.505 — Today's Attendance board (all stores, machine + app punches, Excel)
app.include_router(attendance_board.router)

# pt.273 — Procurement portal SPA · pt.438 — lives INSIDE the backend (backend/procurement_web) and is compiled by the backend
# (build.sh at deploy, helpers/proc_web_build at start-up when missing / stale); served under /api/procurement-portal so it shares the JWT.
PROC_PORTAL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "procurement_web", "dist")
APP_PUBLIC_URL = (os.environ.get("APP_PUBLIC_URL") or "https://nishkaone.nishkajewellery.com").rstrip("/")


def _proc_portal_response(rel_path: str = ""):
    import mimetypes
    from starlette.responses import Response as _Resp
    if not os.path.isfile(os.path.join(PROC_PORTAL_DIR, "index.html")):
        from helpers.proc_web_build import ensure_built
        from html import escape as _esc
        st = ensure_built()
        failed = st.get("status") in ("failed", "no-node", "no-source")
        body = ("<h3>Procurement screens are missing on this server</h3><p>They ship pre-compiled with the backend — redeploy the backend from the latest saved code (Save to GitHub → Render).</p>"
                if failed else "<h3>Procurement screens are being compiled…</h3><p>The backend builds them itself when they are missing — this page refreshes every few seconds.</p>")
        return HTMLResponse(f"{'' if failed else chr(60) + 'meta http-equiv=refresh content=8' + chr(62)}<div style='font-family:sans-serif;max-width:640px;margin:80px auto;text-align:center' data-testid='proc-portal-unavailable'>{body}"
                            f"<p style='color:#888;font-size:12px;word-break:break-word'>state: {_esc(str(st.get('status')))} {('· ' + _esc(str(st.get('log'))[-600:])) if st.get('status') == 'failed' else ''}</p></div>", status_code=503,
                            headers={"Cache-Control": "no-store", "Retry-After": "10"})
    file_path = os.path.normpath(os.path.join(PROC_PORTAL_DIR, rel_path)) if rel_path else ""
    if rel_path and file_path.startswith(PROC_PORTAL_DIR) and os.path.isfile(file_path):
        mime, _ = mimetypes.guess_type(file_path)
        with open(file_path, "rb") as fh:
            return _Resp(content=fh.read(), media_type=mime or "application/octet-stream", headers={"Cache-Control": "public, max-age=31536000, immutable" if "/assets/" in file_path else "no-cache"})
    with open(os.path.join(PROC_PORTAL_DIR, "index.html"), "r", encoding="utf-8") as fh:
        return HTMLResponse(fh.read(), headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/api/procurement-portal", include_in_schema=False)
async def serve_proc_portal_root():
    return _proc_portal_response()


@app.get("/api/procurement-portal/build-info", include_in_schema=False)
async def proc_portal_build_info():
    """pt.437 — when the served procurement bundle was built, and whether it matches the source in this deploy (no secrets)."""
    from helpers.build_info import proc_portal_build
    from helpers.proc_web_build import STATE as _bs
    from starlette.responses import JSONResponse as _J
    return _J({**proc_portal_build(), "self_build": {**{k: _bs.get(k) for k in ("status", "reason", "started_at", "finished_at")},
                                                     "log": str(_bs.get("log") or "")[-800:] if _bs.get("status") == "failed" else ""}}, headers={"Cache-Control": "no-store"})


@app.get("/api/procurement-portal/{rel_path:path}", include_in_schema=False)
async def serve_proc_portal(rel_path: str):
    return _proc_portal_response(rel_path)

# Health check (on main app, not a router)
@app.get("/api/health", tags=["Health"])
async def health_check():
    """Health check endpoint for deployment readiness"""
    try:
        await client.admin.command('ping')
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": "disconnected", "error": str(e)}


# v212.7 (18/05/2026): Lightweight keep-alive ping — for external uptime
# pingers (UptimeRobot / cron-job.org / etc) hitting us every 5-14 min so
# Render's free-tier doesn't spin the instance down. Deliberately does
# NOT touch Mongo so the round-trip stays under ~3 ms — keep-alive
# traffic should never push compute usage above free-tier limits even
# at a 5-minute cadence (≈8,640 hits/month at 3 ms = ~26 CPU-seconds).
@app.get("/api/health/ping", tags=["Health"])
async def keepalive_ping():
    """Tiny no-DB ping for external uptime services. Returns 200 instantly
    so Render keeps the instance warm. NOT a substitute for /api/health
    which validates MongoDB connectivity — use this ONLY for keep-alive
    pingers, dashboards should still hit /api/health."""
    from datetime import datetime as _dt, timezone as _tz
    return {"alive": True, "ts": _dt.now(_tz.utc).isoformat()}

# Global exception handler — ensures ALL unhandled errors return JSON (not plain text)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger = logging.getLogger("server")
    logger.error(f"Unhandled error on {request.method} {request.url.path}: {exc}\n{traceback.format_exc()}")
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc), "path": request.url.path}
    )

# CORS Middleware
# v213.71 — Use `allow_origin_regex` instead of wildcard `["*"]` so that
# credentialed requests work without violating the CORS spec rule that
# `Access-Control-Allow-Origin` may never be `*` when
# `Access-Control-Allow-Credentials: true`. The regex matches every
# origin so any deployment / dev port works.
# Session-token gate (JWT) — registered BEFORE CORS so CORS wraps it and its
# 401/403 responses still carry the CORS headers for cross-origin clients.
from helpers.session_auth import session_auth_middleware, ensure_indexes as _ensure_session_indexes
app.middleware("http")(session_auth_middleware)


@app.middleware("http")
async def _resp_cache_middleware(request: Request, call_next):
    """pt.571 — heavy read endpoints keep a short-lived answer; any successful write clears its area at once."""
    from helpers import resp_cache
    token = resp_cache.CURRENT_REQUEST.set(request)
    try:
        resp = await call_next(request)
    finally:
        resp_cache.CURRENT_REQUEST.reset(token)
    if request.method not in ("GET", "HEAD", "OPTIONS") and resp.status_code < 400:
        resp_cache.invalidate_path(request.url.path)
    return resp

from helpers.db_guard import InRequestMiddleware  # pt.586 — test tickets stay out of what requests read (reports / dashboards)
app.add_middleware(InRequestMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origin_regex=".*",
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Cache", "X-Refreshed-Token"],
)


@app.on_event("startup")
async def _session_auth_startup():
    await _ensure_session_indexes()

# ============ SAFETY MODE (preview-only protection) ============
# When SAFETY_MODE=true, this middleware blocks destructive writes (DELETE,
# bulk Excel uploads) so the preview environment cannot accidentally damage
# production data. Live traffic via nishka-backend.onrender.com is unaffected.
SAFETY_MODE_ENABLED = os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")

# Paths that are always allowed (never blocked) even in safety mode
_SAFETY_ALLOW_LIST_SUBSTRINGS = [
    "/api/login",
    "/api/logout",
    "/api/health",
    "/api/change-password",
    "/api/auth",
    "/api/audit-log",
    "/api/sales-dashboard/preview-report",
    "/api/sales-dashboard/schedule-report",
    "/api/sales-dashboard/scheduled-report",
    "/api/safety-mode",
    "/api/customers",
    # v213.134 — pre-flight Excel validation is READ-ONLY (parses, never
    # writes), so it must work in preview even though it lives under the
    # /excel-upload/ POST-block namespace.
    "/api/excel-upload/validate",
    "/api/excel-upload/rejected-rows-csv",
    # pt.319 — single-row "Count full profit" flag (not a bulk write) must work in preview too.
    "/api/excel-upload/rows/gp-trust",
    # pt.388 — pending-upload alert status / dry-run preview / on-off switch (not a bulk write)
    "/api/excel-upload/pending-alert",
    # pt.389 — Silver counter manual target (one month, management only) — set / remove from the portal
    "/api/branch-targets/silver",
    # pt.444 — Duty roster deletes are soft (copy kept in duty_roster_trash) and owner / HR / manager scoped
    "/api/duty-roster/rosters/",
    "/api/duty-roster/weekly-off/",
    # pt.449 — scheme upload history deletes are soft (copy kept in scheme_trash), uploaders only
    "/api/scheme-enrolments/batches/",
    # pt.460 — AI assistant conversations: soft delete (flag only), owner-scoped
    "/api/ai/assistant/sessions/",
    # pt.481 — ending a stand-in (form approval delegation) — owner / HR scoped, nothing else is removed
    "/api/form-routes/delegations/",
    # pt.484 — form delete is SOFT (full copy kept in forms_trash) and HR / SuperAdmin / COO only
    "/api/forms/",
    # pt.511 — removing a saved hotel is SOFT (copy kept in travel_hotels_trash), travel desk / Ops Head / admins only
    "/api/travel/hotels/",
    # Service Desk — removing a support group or a canned reply is SOFT (is_active=False), admins / the owner only
    "/api/service-desk/groups/",
    "/api/service-desk/canned/",
]

# Tasks phase 2 — removing ONE checklist line or ONE comment inside a task (permission-checked, the task itself stays).
# Deleting a whole task is still blocked in Safety Mode.
import re as _re_safety
_SAFETY_ALLOW_RE = [_re_safety.compile(r"^/api/tasks/[^/]+/(subtasks/\d+|comments/[^/]+)$"),
                    # phase 3: one own time entry, or one milestone (its tasks stay in the project)
                    _re_safety.compile(r"^/api/tasks/time/[^/]+$"),
                    _re_safety.compile(r"^/api/tasks/projects/[^/]+/milestones/[^/]+$")]

# Specific destructive POST endpoints (bulk Excel uploads) that we also block
_SAFETY_BLOCK_POST_SUBSTRINGS = [
    "/excel-upload/",
    "/api/reports/upload",
    "/api/employees/import",
    "/api/employee-import/",
    "/api/sales-entries/bulk",
    "/api/backup/restore",
    "/api/scheme-enrolments/wipe",  # pt.449 — full scheme restart: production only
]

@app.middleware("http")
async def safety_mode_middleware(request: Request, call_next):
    if SAFETY_MODE_ENABLED:
        method = request.method.upper()
        path = request.url.path or ""
        # Always allow safe paths
        allowed = any(sub in path for sub in _SAFETY_ALLOW_LIST_SUBSTRINGS) or any(r.match(path) for r in _SAFETY_ALLOW_RE)
        block = False
        reason = ""
        if not allowed:
            if method == "DELETE":
                block, reason = True, "DELETE requests are disabled in preview Safety Mode"
            elif method == "POST" and any(sub in path for sub in _SAFETY_BLOCK_POST_SUBSTRINGS):
                block, reason = True, "Bulk upload/restore is disabled in preview Safety Mode"
        if block:
            # Log the blocked attempt for audit (fire-and-forget, never let it crash the response)
            try:
                import uuid as _uuid
                from datetime import datetime as _dt
                from database import db as _db
                doc = {
                    "id": str(_uuid.uuid4()),
                    "method": method,
                    "path": path,
                    "query": str(request.url.query or ""),
                    "reason": reason,
                    "client_host": (request.client.host if request.client else None),
                    "user_agent": request.headers.get("user-agent", ""),
                    "actor_employee_id": request.headers.get("x-actor-employee-id") or request.headers.get("x-user-id") or None,
                    "blocked_at": _dt.utcnow().isoformat(),
                }
                # Non-blocking insert — don't add latency to the 403 response.
                # Wrap in an explicit coroutine so asyncio.create_task always
                # receives a coroutine (Motor can otherwise hand back a Future,
                # which raised "a coroutine was expected" intermittently).
                async def _safety_audit_insert(document):
                    try:
                        await _db.safety_mode_audit.insert_one(document)
                    except Exception:
                        pass
                asyncio.create_task(_safety_audit_insert(doc))
            except Exception as _e:
                logger.warning(f"Safety mode audit log failed: {_e}")
            return JSONResponse(
                status_code=403,
                content={
                    "detail": reason,
                    "safety_mode": True,
                    "hint": "Perform this action on the live Render site (https://nishka-backend.onrender.com) instead, or ask the admin to disable Safety Mode.",
                }
            )
    return await call_next(request)


# ============ FORCE OFFICIAL DOMAIN (block raw onrender.com page access) ============
# The app is reached via the white-labeled custom domains
# (nishkaone.nishkajewellery.com / api.nishkaone.nishkajewellery.com). Users must
# NOT browse the raw Render URLs. We hard-block ONLY browser PAGE requests
# (GET + Accept: text/html) to the onrender hosts — all /api/* data endpoints,
# health checks and link-preview assets keep working so the production app and
# its API are never affected.
_RENDER_BLOCK_HOSTS = {"nishka-backend.onrender.com", "nishka-frontend.onrender.com"}
_OFFICIAL_PORTAL_URL = "https://api.nishkaone.nishkajewellery.com"
_RENDER_BLOCK_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Nishka One — Use the official address</title></head>
<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:-apple-system,'Segoe UI',Roboto,sans-serif;background:#FDF5F7;color:#1A1A1A;text-align:center;padding:24px">
<div style="max-width:520px">
<img src="%s/api/portal-assets/img/nishka-icon-512.png" alt="Nishka One" style="width:96px;height:96px;border-radius:22px;margin:0 auto 22px;display:block;box-shadow:0 8px 24px rgba(192,67,101,.18)">
<h1 style="color:#C04365;font-size:26px;margin:0 0 12px;font-weight:800">This address has moved</h1>
<p style="font-size:16px;line-height:1.6;margin:0 0 28px;color:#555">Nishka One is now available only at the official secure address.</p>
<a href="%s" style="display:inline-block;background:#C04365;color:#fff;text-decoration:none;font-weight:700;padding:14px 30px;border-radius:999px;font-size:16px">Go to api.nishkaone.nishkajewellery.com</a>
</div></body></html>""" % (_OFFICIAL_PORTAL_URL, _OFFICIAL_PORTAL_URL)


@app.middleware("http")
async def force_official_domain_middleware(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0].strip().lower()
    if host in _RENDER_BLOCK_HOSTS:
        path = request.url.path or ""
        accept = (request.headers.get("accept") or "").lower()
        # Block only real browser navigations (HTML page loads); never APIs/assets/health.
        is_page = (
            request.method == "GET"
            and "text/html" in accept
            and (not path.startswith("/api/") or path == "/api/portal" or path.startswith("/api/procurement-portal"))
        )
        if is_page:
            return HTMLResponse(content=_RENDER_BLOCK_HTML, status_code=403)
    return await call_next(request)


@app.get("/api/safety-mode")
async def get_safety_mode():
    """Check if preview safety mode is enabled."""
    return {"safety_mode": SAFETY_MODE_ENABLED, "enabled": SAFETY_MODE_ENABLED}


@app.get("/api/safety-mode/audit")
async def list_safety_mode_blocks(limit: int = 100):
    """Return recent blocked safety-mode requests (most recent first)."""
    from database import db as _db
    out = []
    async for r in _db.safety_mode_audit.find({}, {"_id": 0}).sort("blocked_at", -1).limit(max(1, min(limit, 500))):
        out.append(r)
    return {"count": len(out), "blocks": out}


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_db_client():
    """Verify MongoDB connection, then hand the slow boot chores (seeding,
    production auto-sync checks, role normalisation, indexes, hygiene,
    schedulers) to a background task so the port starts serving within
    seconds instead of ~45s (pt.263 — Render restarts / free-tier wake-ups
    were surfacing as "server took too long" on the Home screen)."""
    try:
        await client.admin.command('ping')
        logger.info("MongoDB connection established successfully")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB on startup: {e}")
    try:
        from helpers.migrations import run_migrations
        await run_migrations()
    except Exception as e:
        logger.error(f"[migrations] could not run: {e}")
    asyncio.create_task(_deferred_boot())


async def _deferred_boot():
    try:
        # pt.438 — compile the procurement web screens if dist is missing / older than the source (background thread, Node required)
        try:
            from helpers.proc_web_build import ensure_built
            _pw = ensure_built()
            logger.info("[proc-web] start-up check: %s%s", _pw.get("status"), f" ({_pw.get('reason')})" if _pw.get("reason") else "")
        except Exception as _e:  # noqa: BLE001
            logger.warning("[proc-web] start-up check failed: %s", _e)
        try:   # security review 02/12/2026 — once: everyone still on a default password must set their own (changed passwords stay)
            from routes.settings import flag_default_passwords_once
            app.state.default_password_sweep = asyncio.create_task(flag_default_passwords_once())
        except Exception as _e:  # noqa: BLE001
            logger.warning("[security] default-password sweep not started: %s", _e)
        # pt.367 — record this build's code stamp (feeds the portal "build is behind" banner)
        try:
            from routes.procurement import backfill_vat_totals   # pt.580 — request amounts include VAT
            _n = await backfill_vat_totals()
            if _n:
                logger.info("[procurement] %s request(s) moved to amounts incl. VAT", _n)
            from routes.procurement import fix_vat_pos_580   # pt.580 — AFRA / Voshka POs: VAT + discount corrected (once)
            _fixed = await fix_vat_pos_580()
            if _fixed:
                logger.info("[procurement] VAT corrected on %s", ", ".join(_fixed))
        except Exception as _e:  # noqa: BLE001
            logger.warning("[procurement] VAT backfill skipped: %s", _e)
        try:
            from routes.duty_roster import open_friday_634   # pt.634 — weekly off locked on Saturday + Sunday only (once)
            if await open_friday_634():
                logger.info("[duty-roster] weekly off is now allowed on Fridays (locked: Saturday, Sunday)")
        except Exception as _e:  # noqa: BLE001
            logger.warning("[duty-roster] Friday weekly-off change skipped: %s", _e)
        try:
            from routes.ticket_delete import remove_test_ticket_585, fill_ticket_gaps_586   # pt.585 / pt.586 — owner requests
            if await remove_test_ticket_585():
                logger.info("[tickets] test ticket TKT-2026-00018 removed (backup in tickets_deleted, number freed)")
            _gaps = await fill_ticket_gaps_586()
            if _gaps:
                logger.info("[tickets] %s missing ticket numbers queued for reuse: %s", len(_gaps), ", ".join(_gaps[:20]))
        except Exception as _e:  # noqa: BLE001
            logger.warning("[tickets] test-ticket clean-up skipped: %s", _e)
        try:
            from routes.procurement_pt591 import run_once as _pt591   # pt.591 — PO boxes Sinan / Vibin / Javeed · tech check by the sender · MD paused
            for _m in await _pt591():
                logger.info("[procurement] %s", _m)
        except Exception as _e:  # noqa: BLE001
            logger.warning("[procurement] pt.591 fixes skipped: %s", _e)
        try:
            from routes.procurement_pt600 import ishan_like_bimal as _pt600   # pt.600 — Ishan (140) gets Bimal's (081) Procurement rights
            for _m in await _pt600():
                logger.info("[procurement] pt.600 %s", _m)
        except Exception as _e:  # noqa: BLE001
            logger.warning("[procurement] pt.600 fix skipped: %s", _e)
        try:
            from routes.mistake_fines_pt605 import run_once as _pt605   # pt.605 — Cash / Card mistake tickets · count from 27/11 · Tuesday report
            for _m in await _pt605():
                logger.info("[mistake-fines] pt.605 %s", _m)
        except Exception as _e:  # noqa: BLE001
            logger.warning("[mistake-fines] pt.605 fix skipped: %s", _e)
        try:
            from helpers.build_info import heartbeat_loop, register_build
            _b = await register_build()
            logger.info(f"[build] {_b['env']} running {_b['label']} ({_b['stamp']})")
            app.state.build_heartbeat = asyncio.create_task(heartbeat_loop())  # pt.440 — dashboard "alive x min ago" (kept referenced)
        except Exception as _e:
            logger.warning(f"[build] registry skipped: {_e}")
        # pt.211 — prime the allowed-email-domains cache for sync validators.
        try:
            from helpers.email_settings import get_settings as _es_prime
            await _es_prime(force=True)
        except Exception as _e:
            logger.warning(f"[email-domains] cache prime skipped: {_e}")
        # Auto-seed master data if empty
        from routes.masters import seed_masters
        try:
            result = await seed_masters()
            if result.get("count", 0) > 0:
                logger.info(f"Auto-seeded {result['message']}")
        except Exception as se:
            logger.warning(f"Auto-seed skipped: {se}")
        
        # v213.142 — keep legacy db.branches mirrored from the single source of
        # truth (db.masters) so branch data can never drift out of sync again.
        try:
            from helpers.branch_sync import sync_branches_from_masters
            res = await sync_branches_from_masters()
            logger.info(f"Branch mirror sync: {res['synced']} branches from masters")
        except Exception as be:
            logger.warning(f"Branch mirror sync skipped: {be}")
        
        # Auto-seed shift/roster default data
        from routes.shifts import seed_shift_data
        try:
            result = await seed_shift_data()
            seeded = result.get("seeded", {})
            total = sum(seeded.values())
            if total > 0:
                logger.info(f"Auto-seeded shifts: {seeded}")
        except Exception as se:
            logger.warning(f"Shift seed skipped: {se}")
        
        # Auto-sync production data from exported JSON
        # ONLY seeds EMPTY collections — never overwrites existing production data
        sync_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "production_sync_data.json")
        if os.path.exists(sync_file):
            try:
                import json
                from database import db
                with open(sync_file, 'r') as f:
                    sync_data = json.load(f)
                
                total_synced = 0
                for collection_name, documents in sync_data.items():
                    if not documents:
                        continue
                    existing_count = await db[collection_name].count_documents({})
                    # Only seed if the collection is completely empty (first deployment)
                    if existing_count == 0:
                        for doc in documents:
                            for key, value in list(doc.items()):
                                if isinstance(value, str) and len(value) >= 19:
                                    try:
                                        if 'T' in value and ('+' in value or value.endswith('Z') or '.' in value):
                                            from dateutil.parser import parse
                                            doc[key] = parse(value)
                                    except Exception:
                                        pass
                        await db[collection_name].insert_many(documents)
                        total_synced += len(documents)
                        logger.info(f"  Seeded {collection_name}: {len(documents)} documents")
                    else:
                        logger.info(f"  Skipped {collection_name}: already has {existing_count} documents")
                
                if total_synced > 0:
                    logger.info(f"Auto-seed complete: {total_synced} documents seeded into empty collections")
                else:
                    logger.info("Auto-sync: all collections already populated, no changes made")
                
                # Populate legacy `email` mirror from the OFFICIAL email only
                # (never the personal one) for users missing it.
                no_email_users = await db.users.find(
                    {"$or": [{"email": None}, {"email": ""}, {"email": {"$exists": False}}]},
                    {"_id": 1, "work_email": 1}
                ).to_list(None)
                email_fixed = 0
                for u in no_email_users:
                    new_email = u.get("work_email")
                    if new_email:
                        await db.users.update_one({"_id": u["_id"]}, {"$set": {"email": new_email}})
                        email_fixed += 1
                if email_fixed > 0:
                    logger.info(f"  Populated email for {email_fixed} users from work_email")
            except Exception as sync_err:
                logger.warning(f"Auto-sync skipped: {sync_err}")

        # v213.93 — Normalize role casing. Some user records stored roles as
        # "COO"/"Coo"/"EMPLOYEE" while role checks across the app are
        # case-sensitive (e.g. `role in ["hr","coo",...]`, `{"role": {"$in": [...]}}`),
        # which silently gave those users the wrong permissions. Lowercasing
        # the canonical `role` field fixes it. Idempotent — only touches rows
        # where role != lower(role), and `_normalize_role` (in routes/users.py)
        # keeps new writes lowercase so this never recurs.
        try:
            from database import db as _db
            role_fix = await _db.users.update_many(
                {"$expr": {"$ne": ["$role", {"$toLower": "$role"}]}},
                [{"$set": {"role": {"$toLower": "$role"}}}],
            )
            if role_fix.modified_count:
                logger.info(f"  Normalized role casing on {role_fix.modified_count} users")
        except Exception as role_err:
            logger.warning(f"Role normalization skipped: {role_err}")

        # ============ BACKGROUND SCHEDULERS ============
        # SAFETY: On preview/staging pods (SAFETY_MODE=true) we must NOT start
        # ANY background scheduler. Several (morning_brief, weekly_radar,
        # scheduled_reports) send live email via RAW smtplib and others fire
        # WhatsApp/push to REAL recipients, BYPASSING the central service-level
        # SAFETY_MODE guards. Gating the startup is the only reliable way to stop
        # a preview pod from leaking duplicate/stale notifications to production
        # users (this is what caused the broken WhatsApp daily-sales link).
        try:   # pt.628 — once: people locked to "ticked only" keep Team Chat, their trainings and the helpdesk boards they had
            from helpers.module_gate import keep_for_locked
            logger.info("[module-gate] locked overrides: %s", await keep_for_locked())
            from helpers.module_gate import keep_my_duty_for_locked   # pt.634 — My Duty is for every employee
            logger.info("[module-gate] My Duty for locked overrides: %s", await keep_my_duty_for_locked())
        except Exception as _mg:  # noqa: BLE001
            logger.warning("[module-gate] keep_for_locked failed: %s", _mg)
        try:   # Tasks phase 1 — once: old task statuses → To Do / In Progress / In Review / Done (a backup copy is kept)
            from helpers.task_access import migrate_legacy_statuses
            logger.info("[tasks] status migration: %s", await migrate_legacy_statuses())
            from routes.tasks import migrate_legacy_recurring   # Tasks phase 2 — old "recurring" tasks become repeating series
            logger.info("[tasks] recurring migration: %s", await migrate_legacy_recurring())
        except Exception as _tm:  # noqa: BLE001
            logger.warning("[tasks] status migration failed: %s", _tm)
        try:   # pt.644 — requests changed while they waited (a store issue turned into a bill …): approval steps + approver put right once
            from routes.procurement import repair_routes
            await repair_routes()
        except Exception as _rr:  # noqa: BLE001
            logger.warning("[procurement] route repair failed: %s", _rr)
        if SAFETY_MODE_ENABLED:
            logger.warning(
                "[safety-mode] SAFETY_MODE=true — ALL background schedulers are "
                "DISABLED on this pod (HR, alerts, BioTime sync, scheduled "
                "reports/audits, incentive nudge, unassigned-director, morning "
                "brief, weekly radar, sales report, walk-in summary, workflow SLA)."
            )
        else:
            # Start HR notification scheduler (daily birthday/anniversary emails)
            from routes.hr_scheduler import start_scheduler
            start_scheduler()

            # Start alert scheduler (overdue tasks & SLA breach notifications)
            from routes.alert_scheduler import start_alert_scheduler
            start_alert_scheduler()

            # Tasks — "due tomorrow" reminders (09:00 UAE)
            from routes.task_reminders import start_task_reminder_scheduler
            start_task_reminder_scheduler()

            # Start CRM Store-Idle daily digest scheduler (polls every minute)
            from routes.crm_store_idle_scheduler import start_store_idle_scheduler
            start_store_idle_scheduler()

            # Start CRM Daily Wishing Report scheduler (evening, polls every minute)
            from routes.crm_wishing_report_scheduler import start_wishing_report_scheduler
            start_wishing_report_scheduler()

            # Start CRM Wisher Nudge scheduler (afternoon VIP/Elite reminder, polls every minute)
            from routes.crm_wisher_nudge_scheduler import start_wisher_nudge_scheduler
            start_wisher_nudge_scheduler()

            # pt.224 — Start Document Expiry digest scheduler (daily HR warning, polls every minute)
            from routes.doc_expiry_scheduler import start_doc_expiry_scheduler
            start_doc_expiry_scheduler()
            # pt.261 — HR expiry milestone alerts (09:00 UAE daily, each milestone once)
            from routes.hr_expiry_alerts import start_hr_expiry_scheduler
            start_hr_expiry_scheduler()
            from routes.branch_docs import start_branch_doc_scheduler  # pt.493 — store licence renewals (09:00 UAE)
            start_branch_doc_scheduler()

            # pt.248 — Weekly Security Digest (Monday 09:00 UAE, polls every minute)
            from routes.security_digest_scheduler import start_security_digest_scheduler
            start_security_digest_scheduler()
            from routes.security_digest_scheduler import start_monthly_security_report_scheduler
            start_monthly_security_report_scheduler()
            # pt.251 — travel "ends today" nudge (09:00 UAE) + keep-warm self-ping / dashboard pre-warm
            from routes.security_digest_scheduler import start_travel_nudge_scheduler
            start_travel_nudge_scheduler()
            from routes.travel_hotel_inbox import start_hotel_inbox_poller  # pt.511 — every 3 min once the Microsoft codes are set
            start_hotel_inbox_poller()
            from routes.procurement_inbox import start_po_reply_poller  # pt.516 — supplier PO replies (confirmed / query) from the same mailbox
            start_po_reply_poller()
            from routes.tutorials import start_tutorial_jobs  # pt.598 — new-joiner guide pack on day one + background translations
            start_tutorial_jobs()
            from routes.keep_warm import start_keep_warm_scheduler
            start_keep_warm_scheduler()
            from routes.whatsapp_nexus import start_nexus_watch_scheduler  # pt.465 — template approvals + auto "Nexus only"
            start_nexus_watch_scheduler()
            # pt.254 — Daily Sign-in Digest (COO, 08:00 UAE)
            from routes.security_digest_scheduler import start_daily_signin_digest_scheduler
            start_daily_signin_digest_scheduler()
            # pt.257 — remind HR about locks still open after 24h
            from routes.security_digest_scheduler import start_lock_reminder_scheduler
            start_lock_reminder_scheduler()
            # pt.276 — hourly requisition aging nudges (Procurement)
            from routes.procurement_alerts import start_procurement_aging_scheduler
            start_procurement_aging_scheduler()
            from helpers.wa_retry import start_retry_worker  # pt.532 — WhatsApp provider outage → 3 tries over ~15 min
            start_retry_worker()
            from routes.stock_turn_trailing_digest import start_trailing_digest_scheduler  # pt.348 — Monday trailing digest
            start_trailing_digest_scheduler()
            from routes.gp_flag_alerts import start_gp_flag_alert_scheduler  # pt.358 — capped-bill pre-payout reminder
            start_gp_flag_alert_scheduler()
            from routes.ticket_escalation import start_ticket_escalation_scheduler  # pt.324 — helpdesk Level 2 / 3 escalations
            start_ticket_escalation_scheduler()

            # Start CRM Wisher Escalation scheduler (6 PM director + oversight
            # second reminder for still-unwished VIP/Elite, polls every minute)
            from routes.crm_wisher_escalation_scheduler import start_wisher_escalation_scheduler
            start_wisher_escalation_scheduler()

            # Ensure CRM occasion-query indexes exist (dob_md / special_day_md)
            from routes.crm import ensure_crm_indexes
            await ensure_crm_indexes()

            # Start BioTime sync scheduler (every 10 minutes)
            from routes.biotime_sync import biotime_sync_loop
            asyncio.create_task(biotime_sync_loop())
            asyncio.create_task(_approval_digest.digest_loop())  # pt.521 — 10:00 UAE, Mon–Sat
            asyncio.create_task(_missed_punch.weekly_loop())  # pt.524 — Monday 10:30 UAE
            asyncio.create_task(_late_warning.late_loop())  # pt.527 — late-time WhatsApp (09:00–21:00 UAE, every 30 min)
            asyncio.create_task(_late_warning.salary_reminder_loop())  # pt.527 — 25th 10:00 UAE: staff with no salary → HR
            asyncio.create_task(_scheduled_jobs.scheduler_loop())  # pt.531 — briefing / scheme / upload / digest jobs (Render runs no platform cron)

            # Start Scheduled Sales Reports scheduler (polls every minute)
            from routes.scheduled_reports import start_scheduler as start_scheduled_reports
            start_scheduled_reports()

            # Start Scheduled Permission Audits scheduler (polls every minute)
            from routes.scheduled_audits import start_scheduler as start_scheduled_audits
            start_scheduled_audits()

            # Start Incentive Nudge scheduler (fires on the 1st & 15th of every
            # month, sends a personalised push + in-app notification to every
            # salesperson with a meaningful next-slab target to chase).
            from routes.incentive_nudge_scheduler import start_incentive_nudge_scheduler
            start_incentive_nudge_scheduler()

            # v213.63 — Start the Unassigned-Director Reminder scheduler.
            # Daily at 08:30 UAE: scans for active salespeople whose
            # `director_id` has been empty for 7+ days post-joining and
            # notifies HR + SuperAdmin + the branch's existing directors so
            # someone closes the loop.
            from routes.unassigned_director_reminder import start_unassigned_director_reminder_scheduler
            start_unassigned_director_reminder_scheduler()

            # pt.477 — assessment-form WhatsApp reminder the day before the deadline (10:00 UAE)
            from helpers.form_whatsapp import start_form_reminder_scheduler
            start_form_reminder_scheduler()

            # v213.77 — Start Morning Spotlight Brief scheduler. Reads its
            # configuration (enabled, fire-time UAE, recipients) from the
            # centralized email_settings store so SuperAdmin can change the
            # schedule from the portal without redeploy.
            from routes.morning_brief_scheduler import start_morning_brief_scheduler
            start_morning_brief_scheduler()

            # pt.414 — Duty Roster: 8 pm UAE WhatsApp reminder of tomorrow's duty (time configurable in Duty Roster settings)
            from routes.duty_roster import start_duty_reminder_scheduler
            start_duty_reminder_scheduler()
            # pt.485 — Duty Roster: Monday 09:00 UAE status digest to HR / owner (which stores published this week)
            from routes.duty_roster_ops import start_roster_digest_scheduler
            start_roster_digest_scheduler()
            # pt.488 — 3rd of the month 10:00 UAE: WhatsApp each Store Director whose staff GP targets are still empty
            from routes.target_gap_ops import start_missing_target_scheduler
            start_missing_target_scheduler()
            from routes.scheme_auto_reminders import start_scheme_auto_scheduler  # pt.491 — 7 pm scheme reminders + monthly collection summary
            start_scheme_auto_scheduler()

            # pt.432 — mobile punch-in reminders (not punched in N min after shift start · still in M min after shift end)
            from routes.mobile_punch import start_punch_reminder_scheduler
            start_punch_reminder_scheduler()

            # v213.116 — Start Weekly Stock Radar scheduler (Mondays 09:00 UAE by
            # default). Config (enabled, fire-time, days, recipients) read from the
            # centralized email_settings store under key 'weekly_radar'.
            from routes.weekly_radar_scheduler import start_weekly_radar_scheduler
            start_weekly_radar_scheduler()

            # v213.125 — Daily Sales Report (PDF) — Email Settings key 'sales_report'
            from routes.sales_report_scheduler import start_sales_report_scheduler
            start_sales_report_scheduler()

            from routes.walk_in_summary import start_walk_in_summary_scheduler
            start_walk_in_summary_scheduler()

            # pt.269 — Stock Turn cache warmer starts at boot (not on first open)
            from routes.sales_dashboard.stock_turn import _ensure_warmer_started
            _ensure_warmer_started()

            # v213.178 — Workflow Builder SLA escalation poller
            from routes.workflow_builder import start_workflow_sla_scheduler
            start_workflow_sla_scheduler()

        # Initialize Emergent Object Storage for audit archives
        try:
            from helpers.object_storage import init_storage
            init_storage()
        except Exception as _se:
            logger.warning(f"Object storage init skipped: {_se}")

        # Ensure DB-level data integrity indexes (v213.22).
        # Currently only `employee_sales_targets({employee_name, branch,
        # month, year})` — see helpers/db_indexes.py for the canonical
        # spec. Idempotent: dedups any pre-existing duplicates before
        # creating the unique index.
        try:
            from helpers.db_indexes import ensure_all_indexes
            from database import db as _db
            await ensure_all_indexes(_db)
        except Exception as _ie:
            logger.warning(f"Index ensure skipped: {_ie}")

        # Idempotent data-hygiene cleanup (junk salesperson targets, duplicate
        # branch masters). Safe to run on every boot — no-op once clean.
        try:
            from helpers.data_hygiene import run_data_hygiene
            from database import db as _db2
            _hy = await run_data_hygiene(_db2)
            if _hy.get("junk_targets_deleted") or _hy.get("duplicate_branches_deleted") or _hy.get("branches_merged") or _hy.get("names_tidied"):
                logger.info(f"[data-hygiene] {_hy}")
        except Exception as _he:
            logger.warning(f"Data hygiene skipped: {_he}")

        # pt.301 — strip category-label "group" lines from stored daily stock snapshots (idempotent)
        try:
            from routes.sales_dashboard.stock_turn import purge_group_rows_from_snapshots
            _pg = await purge_group_rows_from_snapshots()
            if _pg.get("snapshots_fixed"):
                logger.info(f"[stock-hygiene] {_pg}")
        except Exception as _pge:
            logger.warning(f"Stock group-row purge skipped: {_pge}")

        # pt.324 — ERP / JewelStep data-issue helpdesk type (idempotent)
        try:
            from routes.ticket_escalation import ensure_erp_type
            await ensure_erp_type()
            from routes.ticket_payment import ensure_pm_type  # pt.329
            await ensure_pm_type()
            from routes.tickets import ensure_device_request_type  # pt.333
            await ensure_device_request_type()
            from routes.procurement_joiner import ensure_starter_role_profiles  # pt.335
            await ensure_starter_role_profiles()
        except Exception as _te:
            logger.warning(f"ERP ticket type seed skipped: {_te}")

        try:
            from routes.scheme_targets import fix_report_dates  # pt.598 — 'report as of' = never the upload day itself
            _rd = await fix_report_dates()
            if _rd:
                logger.info(f"[scheme] report dates moved to the day before the upload: {_rd}")
        except Exception as _rde:
            logger.warning(f"scheme report date fix skipped: {_rde}")

        try:
            await ai_voice.ensure_indexes()  # pt.462 — TTS cache (7-day TTL)
        except Exception as _ve:
            logger.warning(f"ai voice indexes skipped: {_ve}")

        logger.info("[boot] deferred startup chores complete")
    except Exception as e:
        logger.error(f"[boot] deferred startup failed: {e}")


@app.on_event("startup")
async def _load_gp_thresholds():
    """pt.112 — restore the saved implausible-GP auto-cap ratio so a director's
    Settings change survives restarts/redeploys. Defaults to 0.85 if unset."""
    try:
        from database import db as _db
        from helpers.gp_expr import set_gp_plausible_ratio
        cfg = await _db.settings.find_one({"setting_type": "gp_thresholds"}, {"_id": 0})
        cap = (cfg or {}).get("auto_cap_gp_pct")
        if cap:
            if set_gp_plausible_ratio(float(cap) / 100.0):
                logger.info(f"GP auto-cap ratio loaded from settings: {cap}%")
        # pt.297 — per-karat Gold GP % colour tiers (purity tables: app / PDF / Excel)
        tiers = (cfg or {}).get("gold_gp_tiers")
        if tiers:
            from helpers.gold_gp_tiers import set_gold_gp_tiers
            try:
                set_gold_gp_tiers(tiers)
                logger.info(f"Gold GP % tiers loaded from settings: {sorted(tiers)}")
            except ValueError as ve:
                logger.warning(f"Ignoring invalid gold_gp_tiers in settings: {ve}")
        from helpers.gp_expr import set_gp_whitelist
        wl = await _db.settings.find_one({"setting_type": "gp_cap_whitelist"}, {"_id": 0})
        barcodes = (wl or {}).get("barcodes") or []
        if barcodes:
            n = set_gp_whitelist(barcodes)
            logger.info(f"GP reclaim whitelist loaded from settings: {n} barcode(s)")
    except Exception as e:
        logger.warning(f"Could not load GP thresholds at startup: {e}")


@app.on_event("startup")
async def _load_branch_aliases():
    """pt.213 — Dynamic Branches: build the branch-alias maps from the branch
    master on boot so a store added in Branch Management canonicalises across the
    app with zero code changes."""
    try:
        from routes.sales_dashboard import refresh_branch_aliases
        counts = await refresh_branch_aliases()
        logger.info(f"Branch aliases loaded: {counts}")
    except Exception as e:
        logger.warning(f"Could not load branch aliases at startup: {e}")


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

# pt.438 — the old copy of the app's web version (backend/web-build) is gone: the app lives on its own Render site
# (APP_PUBLIC_URL); app paths that reach this domain are redirected there (see the catch-all at the end).

# Serve portal static JS files via explicit routes (not mount)
_portal_js_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "js")

_LOCKED_PORTAL_JS = {"manual.js"}   # pt.598 — served only through /api/portal-manual.js to a signed-in admin


@app.get("/api/portal-manual.js", include_in_schema=False)
async def serve_locked_manual(request: Request):
    """pt.598 — the full manual opens only after an admin signs in to the portal."""
    from helpers.session_auth import actor_rank
    from starlette.responses import Response
    import pathlib
    if actor_rank(getattr(request.state, "auth_user", None)) < 1000:
        raise HTTPException(status_code=403, detail="The full manual opens only for an admin signed in to the portal")
    return Response(content=pathlib.Path(os.path.join(_portal_js_dir, "manual.js")).read_bytes(), media_type="application/javascript",
                    headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"})


@app.get("/api/portal-assets/{filename}", include_in_schema=False)
async def serve_portal_js(filename: str):
    """Serve portal JS module files with no-cache headers"""
    file_path = os.path.join(_portal_js_dir, filename)
    if os.path.exists(file_path) and filename.endswith('.js') and filename not in _LOCKED_PORTAL_JS:
        from starlette.responses import Response
        import pathlib
        content = pathlib.Path(file_path).read_bytes()
        return Response(
            content=content,
            media_type="application/javascript",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            }
        )
    raise HTTPException(status_code=404, detail="File not found")


# Serve portal images (e.g. dirham.png) via the same prefix
_portal_img_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img")

# pt.215 — standalone Manual page (no portal login needed). Powers the mobile
# app's "Manual / Help" link and doubles as a printable/shareable document.
# Per-role filtering via query params: ?role=&admin=1&modules=key1,key2&all=1
@app.get("/api/manual", include_in_schema=False)
async def serve_manual_page():
    """pt.597 — the full manual is no longer an open link: staff read their module guides inside the app (Profile → User Manual),
    admins read the full manual inside the portal (Manual / Help)."""
    from starlette.responses import HTMLResponse
    return HTMLResponse('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nishka One — User Manual</title>'
                        '<div style="font-family:system-ui,sans-serif;max-width:420px;margin:18vh auto;padding:24px;text-align:center;color:#2D1B23">'
                        '<h2 style="color:#C04365">The manual is now inside the app</h2><p>Open Nishka One → <b>Profile → User Manual</b> to see the '
                        'step-by-step guides for your modules.</p></div>', headers={"Cache-Control": "no-cache"})


# pt.216 — Manual usage analytics: track which sections staff open most.
@app.post("/api/manual/track", include_in_schema=False)
async def manual_track(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    section = str((payload or {}).get("section") or "").strip()[:80]
    role = str((payload or {}).get("role") or "").strip()[:40].lower()
    if not section:
        return {"ok": False}
    from database import db as _db
    from datetime import datetime, timezone
    update = {
        "$inc": {"count": 1},
        "$set": {"last_viewed": datetime.now(timezone.utc).isoformat()},
        "$setOnInsert": {"section": section},
    }
    if role:
        update["$inc"]["roles." + role.replace(".", "_")] = 1
    await _db.manual_analytics.update_one({"section": section}, update, upsert=True)
    return {"ok": True}


@app.get("/api/manual/analytics", include_in_schema=False)
async def manual_analytics():
    from database import db as _db
    rows = []
    async for r in _db.manual_analytics.find({}, {"_id": 0}).sort("count", -1).limit(200):
        rows.append(r)
    return {"sections": rows, "total": sum(r.get("count", 0) for r in rows)}

@app.get("/api/portal-assets/img/{filename}", include_in_schema=False)
async def serve_portal_image(filename: str):
    file_path = os.path.join(_portal_img_dir, filename)
    if os.path.exists(file_path):
        return FileResponse(file_path, headers={"Cache-Control": "public, max-age=86400"})
    raise HTTPException(status_code=404, detail="Image not found")

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(os.path.join(_portal_img_dir, "favicon.ico"), headers={"Cache-Control": "public, max-age=86400"})

# Backend root (/) serves the Admin Portal directly so the bare api subdomain
# (e.g. https://api.nishkaone.nishkajewellery.com) opens the Portal without the
# /api/portal suffix. Registered BEFORE the SPA catch-all so it wins for "/".
@app.get("/", include_in_schema=False)
async def serve_root_portal(request: Request):
    # careers.<company-domain> must open the public Careers page, never the staff portal or login
    if (request.headers.get("host") or "").lower().startswith("careers."):
        from starlette.responses import RedirectResponse as _R
        return _R(f"{APP_PUBLIC_URL}/careers", status_code=302)
    return portal.render_portal_html()

# pt.438 — catch-all (last): anything that is not an API route is an app screen (e.g. /procurement/<id>?act=approve from a
# WhatsApp alert, /it-assets, /tickets/<id>) → send the browser to the app's own site, path and query preserved.
@app.get("/{full_path:path}", include_in_schema=False)
async def redirect_to_app(full_path: str, request: Request):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    from starlette.responses import RedirectResponse as _Redir
    q = ("?" + request.url.query) if request.url.query else ""
    return _Redir(f"{APP_PUBLIC_URL}/{full_path}{q}", status_code=302, headers={"Cache-Control": "no-store"})
