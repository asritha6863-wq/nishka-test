# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, and dynamic master settings for system-wide dropdowns across both mobile and admin portals.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile)
- **Admin Portal**: Modular JS architecture (core portal.html + 6 JS modules)
- **DB Sync**: `build.sh` exports preview DB to `production_sync_data.json` for production sync on startup

### Admin Portal Architecture (Refactored)
- `portal.html` — Core (845 lines): HTML, CSS, login, navigation, sidebar, dashboard with payroll reminders
- `employees.js` — Employee management (882 lines)
- `forms-settings.js` — Forms, scores, ranking, settings (1,124 lines)
- `admin-masters.js` — Admin management, teams, masters (2,959 lines)
- `attendance-settings.js` — Shifts, weekly off, holidays, roster (599 lines)
- `payroll.js` — Payroll settings, grades, salary, advances, processing, payslips, accrual run, **payroll analytics dashboard** (~530 lines)
- JS files served via `/api/portal-assets/{filename}.js`

### Core Modules Implemented
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA)
4. Role-Based Access Control (RBAC) + Module Permissions
5. SOP Management + Incentive Settings
6. Database Backup & Restore
7. **Attendance & Leave Management** (Check-in/out, leave requests, approvals)
8. **Shift Master** (Morning Split, Afternoon, Direct Full Day)
9. **Weekly Off Rules** + **Leave Accrual Rules** (2.5 days/month, proportional)
10. **Holiday Master** + **Roster Management** (bulk shift + weekly off assignment)
11. **Monthly Leave Accrual Auto-Run** (idempotent, proportional, direct shift bonus)
12. **Payroll Module** (Complete: settings, grades, salary, advances, processing, approval workflow, payslips with PDF download)
13. **Payroll Reminders & Escalation** (Auto-reminder on 25th for HR, escalation to Finance/COO after 2 days)
14. **Payroll Analytics Dashboard** (Monthly salary trends, branch-wise cost breakdown, overtime patterns, YoY comparison, Chart.js charts)

### Pending Tasks
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Consolidate Product Categories into Masters
