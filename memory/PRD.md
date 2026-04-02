# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, and dynamic master settings.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile)
- **Admin Portal**: Modular JS architecture (core portal.html + 6 JS modules)
- **DB Sync**: `build.sh` exports preview DB to `production_sync_data.json`

### Core Modules Implemented
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA, **visibility settings**)
4. Role-Based Access Control (RBAC) + Module Permissions
5. SOP Management + Incentive Settings
6. Database Backup & Restore
7. Attendance & Leave Management
8. Shift Master + Weekly Off Rules + Leave Accrual Rules
9. Holiday Master + Roster Management
10. Monthly Leave Accrual Auto-Run
11. Payroll Module (Complete: settings, grades, salary, advances, processing, approval workflow, payslips)
12. Payroll Reminders & Escalation
13. Payroll Analytics Dashboard (Monthly trends, branch costs, overtime patterns, YoY, Chart.js)
14. **Ticket Visibility Settings** (Role-based + employee-specific overrides, Admin UI)
15. **Priority Filter** (Clickable dashboard stats, filter banner with clear)

### Bug Fixes (Current Session - Apr 2, 2026)
1. Email Display Bug — `email` field null, falling back to `personal_email`/`work_email`
2. Ticket Timezone Bug — `getTimeAgo` showing UTC instead of UAE time
3. Missing Creator Timestamp — "Created by" now shows date/time
4. **Ticket Visibility** — Employee 006 could see all tickets. Now enforced via `viewer_id` param + configurable visibility settings (All/Branch/Own)
5. **Priority Filter** — Dashboard stats (Critical/Medium etc.) are now clickable and filter the ticket list

### Ticket Visibility Rules
| Priority | Check | Visibility |
|----------|-------|-----------|
| 1st | Employee-specific override in `ticket_visibility_settings` | As configured |
| 2nd | Role-based default in `ticket_visibility_settings` | As configured |
| 3rd | Hardcoded fallback: COO/HR/SuperAdmin=All, Directors=Branch, IT=Assigned+Queue, Others=Own | Built-in |

### Pending Tasks
- 🔴 P1: Incentive Auto-Calculator UI
- 🟡 P2: AI SOP Generator
- 🟡 P2: Email & WhatsApp Notifications
- 🟢 P3: Custom Workflow Builder
- 🟢 P3: Reports & Analytics Dashboard
- 🟢 P3: Production Password Policy (DOB DDMMYYYY)
- ⚪ P4: Consolidate Product Categories into Masters
