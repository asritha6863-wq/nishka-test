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
- Unified Permission Center (4 tabs)
- Revamped Sales Dashboard V2 (Mobile + Admin Portal) - ALIGNED
- Admin Portal (static HTML/JS) with modular pages
- Task Management, CRM, Attendance, Payroll, SOP, Helpdesk, Forms, Appraisals
- Analytics Dashboard with PDF Export
- Notification Center (Email active, WhatsApp/SMS placeholder)
- Alert Scheduler for SLA breaches

## Recent Changes (Apr 2026)
- Fixed PTJW article detection (Platinum Jewellery was classified as OTHER)
- Fixed return handling — returns included in sums (negative values offset totals)
- Fixed Gold Excel parsing — DD-MM-YYYY HH:MM:SS AM/PM date format, synthetic invoice IDs, UNASSIGNED salesperson
- Added "SLRT" to return detection pattern
- Added "Fix Article Types" button in Sales Analysis
- **ALIGNED Admin Portal and Mobile Dashboard KPIs** — both now show identical 8 metrics:
  1. Total Sales, 2. Turnover (Net), 3. Gold Gross Wt (GJW+GCGB), 4. Diamond/Silver Value (DJW net)
  5. Gross Profit (Gold Making + Diamond), 6. Avg Sale/Day, 7. Total Bills, 8. Profit Margin
- Added `turnover_net`, `diamond_silver_value`, `total_collected_making`, `gold_making_profit`, `diamond_profit`, `total_salespeople` to V2 mobile API
- Added `average_sale_per_day` to admin portal API

## Upcoming Tasks
- P1: WhatsApp/SMS Notifications (real integration)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB DDMMYYYY)

## Key Technical Notes
- DB Name: `nishka_one` (production), `test_database` (local dev)
- Expo build required: Run `bash /app/build.sh` after modifying React Native files
- Sales returns are INCLUDED in totals (negative values net out) — NOT filtered out
- Article type detection supports: GJW, GCGB, DJW, PRJW, UDJW, PTJW + prefix patterns
- Gold Excel may have header on row 5 (not row 1), may lack Invoice No column
- Rows without Sales Person are assigned "UNASSIGNED" (not skipped)
- Admin Portal uses `/api/excel-upload/sales-data`, Mobile uses `/api/sales-dashboard/v2/dashboard` — both return identical metrics
