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
- **Revamped Sales Dashboard V2** (Mobile):
  - KPI Cards: Turnover, Average Sale, Gold Weight (GJW+GCGB), Gross Profit
  - Date Filters: Custom (default: today-to-today) / Month / Year
  - Multi-select Branch & Article Type filters (comma-separated backend support)
  - Role-based drill-down (Management sees all, Director sees assigned, Manager sees own branch)
  - My Performance card with rank
  - Article breakdown, Branch breakdown, Top Performers ranking
  - **Daily Sales Trend Charts** (bar chart via /v2/trend endpoint)
  - **Targets vs Actuals Comparison** (branch & salesperson toggle via /v2/targets endpoint)
- Admin Portal (static HTML/JS) with modular pages
- Task Management, CRM, Attendance, Payroll, SOP, Helpdesk, Forms, Appraisals
- Analytics Dashboard with PDF Export
- Notification Center (Email active, WhatsApp/SMS placeholder)
- Alert Scheduler for SLA breaches

## Recent Changes (Apr 2026)
- **Fixed PTJW article detection** — PTJW (Platinum Jewellery) was being classified as "OTHER" and excluded from dashboard totals. Added PTJW + prefix-based detection (DMD→DJW, PR→PRJW, UD→UDJW, PT→PTJW)
- **Fixed return handling** — Returns (negative sales_amount) are now INCLUDED in sums (negative values naturally offset totals) instead of being filtered out. Dashboard totals now match Excel AE (Net Amount) column exactly.
- **Added "SLRT" to return detection pattern** (Sales Return invoices like BARSLRT, HAMSLRT)
- **Added "Fix Article Types" button** in Sales Analysis for reclassifying existing OTHER records (`/api/excel-upload/reclassify-articles`)
- **Added PTJW category styling** in salesperson breakdown table
- **Improved secondary fallback** for diamond article detection (checks Category column too, handles PLATINUM→PTJW)
- RBAC Permission Resolution Bug Fix
- Unified Permission Center (replaced 3 separate pages)
- Permission Audit Log
- Sales Dashboard V2 with enhanced filtering, trend charts, and targets vs actuals
- Store Visibility settings in Permission Center
- Added /v2/trend and /v2/targets backend endpoints
- Frontend rewritten with custom date default, multi-select filters

## Upcoming Tasks
- P1: WhatsApp/SMS Notifications (real integration)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB DDMMYYYY)

## Key Date Standard
All dates: DD/MM/YYYY format

## Key Technical Notes
- DB Name: `nishka_one` (production), `test_database` (local dev)
- Expo build required: Run `bash /app/build.sh` after modifying React Native files
- Sales returns are included in totals (negative values net out) — NOT filtered out
- Article type detection supports: GJW, GCGB, DJW, PRJW, UDJW, PTJW + prefix patterns
