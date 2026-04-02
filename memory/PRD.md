# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, and dynamic master settings.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile)
- **Admin Portal**: Modular JS architecture (core portal.html + 6 JS modules)
- **DB Sync**: `build.sh` exports preview DB to `production_sync_data.json`, server auto-populates email from work_email on startup

### Core Modules Implemented
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA, **visibility settings**, **priority filter**)
4. Role-Based Access Control (RBAC) + Module Permissions — **synced between admin portal and mobile**
5. SOP Management + Incentive Settings
6. Database Backup & Restore
7. Attendance & Leave Management
8. Shift Master + Weekly Off Rules + Leave Accrual Rules
9. Holiday Master + Roster Management
10. Monthly Leave Accrual Auto-Run
11. Payroll Module (Complete)
12. Payroll Reminders & Escalation
13. Payroll Analytics Dashboard (Chart.js)
14. Ticket Visibility Settings (Admin UI)
15. **Phone validation** — UAE 9 digits, India 10, etc. across 19 country codes, ALL endpoints
16. **Email validation** — @ and domain format check, ALL endpoints
17. **RBAC Sync** — Admin portal permissions now properly enforced on mobile

### Validation Rules
**Phone**: Country-code specific digit counts (UAE +971 = 9, India +91 = 10, etc.) applied to: mobile_number, alternate_phone, emergency_contact_phone, phone, work_phone
**Email**: RFC-compliant format (user@domain.tld) applied to: email, work_email, personal_email
**Email Priority**: work_email (official) > personal_email > email field

### Bug Fixes (Current Session - Apr 2, 2026)
1. Email Display — populated from work_email/personal_email, DB migration for 110 users
2. Ticket Timezone — UTC→UAE conversion  
3. Ticket Visibility — Role-based filtering with configurable settings
4. Priority Filter — Clickable dashboard stats
5. Phone validation — Backend + Frontend everywhere
6. Email validation — Backend + Frontend silently
7. RBAC Sync — user-rbac endpoint now reads admin-configured permissions from rbac_permissions collection
8. Bulk user email — User model + GET /users now includes work_email/personal_email
9. **RBAC HR Hub Tab Bug** — HR Hub used hardcoded role arrays to show tabs (e.g., "Roles" tab). Replaced with RBAC `hasPermission` checks so admin-disabled modules are properly hidden. Also added permission guard to `admin/roles-permissions.tsx` preventing direct URL access by unauthorized users.
10. **CRITICAL: Data Wipe on Restart** — The `server.py` startup sync was deleting ALL data and replacing from snapshot whenever document counts differed. Fixed to only seed EMPTY collections (first deployment). User data now persists across all restarts.
11. **RBAC User Management Enforcement** — Manage Users page (`hr/users.tsx`) had no RBAC checks. Edit/Reset Password/Deactivate buttons were visible to ALL users regardless of permissions. Fixed: added permission guard to page, gated all action buttons by `user_management` RBAC permissions (edit=update, reset=update, deactivate=delete, add=add). User detail page (`hr/user-detail.tsx`) also fixed from `is_admin` check to RBAC-based `hasPermission`. Admin portal JS given proper HTTP error handling.

### Pending Tasks
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Consolidate Product Categories into Masters
