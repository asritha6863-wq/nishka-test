# Nishka One - Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management, complete attendance/leave workflows, a full payroll processing module, CRM module, and an automated Notification Center (Email/WhatsApp/SMS) with customizable templates and event triggers.

## Architecture
- **Backend**: FastAPI (Python) serving REST APIs + Static HTML/JS admin portal
- **Frontend**: React Native Expo (Mobile + Web)
- **Database**: MongoDB
- **Auth**: JWT-based with role-based access control (RBAC)

## What's Been Implemented
- Full RBAC system with role-based + per-user permission overrides
- **Unified Permission Center** (replaces 3 old pages)
  - Tab 1: Role Permissions Matrix (16 modules x 8 roles, expandable sub-actions, quick actions)
  - Tab 2: Employee Overrides (per-user permission customization with search)
  - Tab 3: **Permission Audit Log** (tracks who changed what permission when, with before/after state, timeline UI, filters, pagination)
- Admin Portal (static HTML/JS) with modular pages
- Mobile App (React Native Expo) with task management, SOPs, analytics, CRM
- Task Management (CRUD, templates, bulk assign, recurring, subtasks, comments)
- CRM (leads, contacts, validations)
- Attendance & Leave Management
- Payroll Module
- SOP Management with daily checklists
- Helpdesk/Ticketing with SLA
- Performance Forms & Appraisals
- Sales Dashboard & Analytics
- Notification Center (Email active, WhatsApp/SMS placeholder)
- HR Scheduler (birthday/anniversary emails)
- Alert Scheduler (overdue tasks & SLA breach notifications)
- PDF Export for Analytics
- Reports & Excel import/export

## Recent Changes (Apr 2026)
- **RBAC Permission Resolution Bug Fix**: Fixed critical bug where saved permissions caused missing modules to get empty permissions instead of falling back to defaults
- **Unified Permission Center**: Replaced 3 confusing pages with single Permission Center
- **Permission Audit Log**: Added full audit trail for all permission changes with timeline UI, filters, and change details

## Upcoming Tasks
- P1: WhatsApp/SMS Notifications (real integration via integration_playbook_expert_v2)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB DDMMYYYY, forced change on first login)

## Key Date Standard
All dates across the platform: DD/MM/YYYY format

## Credentials
See /app/memory/test_credentials.md
