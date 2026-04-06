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
- **Unified Permission Center** (4 tabs):
  - Role Permissions Matrix (16 modules x 8 roles)
  - Store Visibility (role-based access rules + employee branch assignments)
  - Employee Overrides (per-user permission customization)
  - Permission Audit Log (full change history with timeline UI)
- **Revamped Sales Dashboard** (Mobile):
  - KPI Cards: Turnover, Average Sale, Gold Weight (GJW+GCGB), Gross Profit
  - Date Filters: Year (default) / Month / Custom Range
  - Branch & Article Type filters
  - Role-based drill-down (Management sees all, Director sees assigned, Manager sees own branch)
  - My Performance card with rank
  - Article breakdown, Branch breakdown, Top Performers ranking
- Admin Portal (static HTML/JS) with modular pages
- Task Management, CRM, Attendance, Payroll, SOP, Helpdesk, Forms, Appraisals
- Analytics Dashboard with PDF Export
- Notification Center (Email active, WhatsApp/SMS placeholder)
- Alert Scheduler for SLA breaches

## Recent Changes (Apr 2026)
- RBAC Permission Resolution Bug Fix
- Unified Permission Center (replaced 3 separate pages)
- Permission Audit Log
- Revamped Sales Dashboard (mobile) with filters and drill-down
- Store Visibility settings in Permission Center

## Upcoming Tasks
- P1: WhatsApp/SMS Notifications (real integration)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB DDMMYYYY)

## Key Date Standard
All dates: DD/MM/YYYY format

## Credentials
See /app/memory/test_credentials.md
