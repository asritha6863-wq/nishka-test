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
- **Unified Permission Center** (4 tabs)
- **Revamped Sales Dashboard V2** (Mobile + Admin Portal)
- Admin Portal (static HTML/JS) with modular pages
- Task Management, CRM, Attendance, Payroll, SOP, Helpdesk, Forms, Appraisals
- Analytics Dashboard with PDF Export
- Notification Center (Email active, WhatsApp/SMS placeholder)
- Alert Scheduler for SLA breaches

## Recent Changes (Apr 2026)
- **Fixed PTJW article detection** — Added PTJW + prefix-based detection (DMD→DJW, PR→PRJW, UD→UDJW, PT→PTJW)
- **Fixed return handling** — Returns included in sums (negative values offset totals) instead of being filtered out
- **Fixed Gold Excel parsing** — Added DD-MM-YYYY HH:MM:SS AM/PM date format support; synthetic invoice numbers for Excel files without Invoice No column; "UNASSIGNED" salesperson for rows without Sales Person
- **Added "SLRT" to return detection pattern** (Sales Return invoices)
- **Added "Fix Article Types" button** in Sales Analysis (`/api/excel-upload/reclassify-articles`)
- **Added PTJW category styling** in salesperson breakdown table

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
- Gold Excel has header on row 5 (not row 1), no Invoice No column, dates in DD-MM-YYYY HH:MM:SS AM/PM format
- Rows without Sales Person are assigned "UNASSIGNED" (not skipped)
