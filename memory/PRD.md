# Nishka One - Performance Management System

## Overview
Multi-level employee performance management system for Nishka Jewellery (UAE). Features include performance assessments, Helpdesk with SLA management, Web Admin Portal, scheme incentive tracking, and role-based dashboards.

## Tech Stack
- **Frontend**: React Native (Expo Web), Zustand state management
- **Backend**: FastAPI (Python), modular route architecture
- **Database**: MongoDB (Motor async driver)
- **Web Admin**: Vanilla JS/HTML portal (`portal.html`)
- **AI**: OpenAI GPT-5.2 via Emergent LLM Key (for PDF parsing/summaries)

## Architecture (Post-Modularization - March 2026)

```
/app/backend/
├── server.py              # ~110 lines - App init, middleware, router includes, API docs metadata
├── database.py            # MongoDB connection (db, client)
├── helpers/
│   ├── auth.py            # Password hashing, validation, generation
│   ├── scoring.py         # Score calculation, weights, AI summary
│   ├── notifications.py   # create_notification, create_bulk_notifications
│   ├── audit.py           # IP geolocation, audit logging
│   ├── permissions.py     # RBAC/module permission constants & enforcement
│   └── serialize.py       # MongoDB document serialization
├── routes/ (21 files, ~10,500 lines total)
│   ├── auth.py            # Login + password management
│   ├── users.py           # User/Employee CRUD, celebrations, documents
│   ├── branches.py        # Branch CRUD
│   ├── departments.py     # Department CRUD + entity audit logs
│   ├── designations.py    # Designation CRUD
│   ├── forms.py           # Form CRUD, approval, publish, questions
│   ├── responses.py       # Form responses, reviews, assessment routing
│   ├── permissions.py     # Module permissions + RBAC roles
│   ├── schemes.py         # Scheme incentives + bulk payments
│   ├── notifications.py   # Notifications + SLA check
│   ├── settings.py        # Score weights + SLA settings
│   ├── sops.py            # SOP CRUD, approval, daily tasks, AI PDF
│   ├── tasks.py           # Manual task management
│   ├── tickets.py         # Support tickets (full workflow)
│   ├── targets.py         # Store/Employee target management
│   ├── scores.py          # Score calculation
│   ├── sales.py           # Sales, categories, metrics, sales targets, HR dashboard
│   ├── reports.py         # Reports, Excel upload/download, admin stats (branch-filtered templates)
│   └── portal.py          # Portal HTML endpoint
├── static/
│   └── portal.html        # Web Admin Portal (fully featured)
├── models/                # Legacy model files
└── server_original.py     # Backup of original 11,000-line monolith
```

## API Documentation
- **Swagger UI**: `/api/docs` - Interactive API documentation with 21 tag groups
- **ReDoc**: `/api/redoc` - Alternative documentation view
- **OpenAPI JSON**: `/api/openapi.json` - Machine-readable spec
- **195 total endpoints** organized by module tags

## Implemented Features

### Core Modules
- [x] User authentication with password strength validation
- [x] Role-based access control (RBAC) with module permissions
- [x] Multi-tier performance assessment workflow
- [x] Form builder with all question types (rating, scoring, sales_target, gp_target, expense_target, multiple_choice, custom_choice, text, number)
- [x] Score calculation with configurable weights
- [x] Scheme incentive tracking with bulk payments
- [x] Helpdesk/Ticketing with SLA management
- [x] SOP Management with daily task tracking
- [x] Sales dashboard with targets
- [x] Reports and Excel export/import
- [x] Employee soft-delete (disable/enable)
- [x] Backend-only audit logging with IP geolocation

### Web Admin Portal (`portal.html`)
- [x] Employee Management with full profile viewer
- [x] Full employee/branch/department CRUD (Add/Edit/Delete)
- [x] Roles & Permissions matrix
- [x] Helpdesk/SLA settings
- [x] Score weights configuration
- [x] SOP Management + Create SOP modal
- [x] Form Management + Create Form modal (all question types with type-specific config)
- [x] Audit dashboard with login reports
- [x] Branch-wise Data Upload filtering (templates pre-populated per branch)

## Key API Endpoints
- `POST /api/login` - Auth with IP audit logging
- `GET /api/users`, `POST /api/users` - User CRUD
- `DELETE /api/users/{id}` - Soft-deactivate
- `POST /api/users/{id}/reactivate` - Restore access
- `GET /api/forms`, `POST /api/forms` - Form management
- `GET /api/sops`, `POST /api/sops` - SOP management
- `GET /api/tickets`, `POST /api/tickets` - Ticket system
- `GET /api/portal` - Web Admin Portal
- `GET /api/audit-log` - Activity/location logs
- `GET /api/docs` - Swagger UI Documentation
- `GET /api/excel/template/{type}?branch_id=X` - Branch-filtered Excel templates

## Test Credentials
- `superadmin/test123` - SuperAdmin
- `HR001/test123` - HR
- `COO001/test123` - COO
- `MGR001/test123` - Manager
- `EMP001/test123` - Employee

## Recent Changes (March 2026)
- [x] Employee Import UI added to portal Data Upload page (Import Employee Profiles card)
- [x] `uploadEmployees()` JS function calls `POST /api/excel/upload-employees`
- [x] Deleted one-time scripts: `import_employees.py`, `server_original.py`, `extract_routes.py`
- [x] `requirements.txt` verified with xlrd, pandas, msoffcrypto-tool
- [x] Added eye toggle (show/hide password) to Change Password modal fields
- [x] Role selector (8 roles) added to Edit Employee modal in mobile app
- [x] Backend UserUpdate model accepts 'role' field
- [x] Hierarchy validation relaxed during user updates (admin can assign hierarchy later)
- [x] Database cleanup: removed 10 test users, 11 duplicate departments (113 users, 15 departments remain)
- [x] Fixed stat card navigation bug: Overview stat cards now switch tabs correctly instead of all going to Forms
- [x] Auto-generate Employee ID: GET /api/employees/next-id returns next sequential numeric ID (e.g., 165), pre-fills create form
- [x] Fixed "User not found" bug on user-detail page (wrong import: default vs named export)
- [x] Added Branch/Location chip selector to Edit Employee modal
- [x] Reduced dashboard greeting name font (fontSize 18, fontWeight 600)
- [x] Module Permissions system: role-based defaults + employee-specific overrides
  - Backend: GET/PUT/DELETE /api/employee-permissions/{employee_id}, modified /api/my-modules to merge overrides
  - Mobile App: Module Permissions toggles in Edit Employee modal with CUSTOM badges
  - Web Portal: New "Module Permissions" page with role×module grid + employee override dropdown
- [x] Replaced all chip selectors with SearchableDropdown component (bottom-sheet modal with search input)
- [x] Edit pencil on Employee Profile opens inline edit modal (no page navigation)
- [x] Edit pencil restricted to HR, COO, MD, Chairman, SuperAdmin roles only
- [x] Added MD (Managing Director) role across the entire system
- [x] Portal: Changed "#" column header to "SI No" in Employee table (Feb 2026)
- [x] Portal: Added "Export Excel" button for full employee details download as CSV (Feb 2026)
- [x] Portal: Fixed JS crash in navigate() when saving employee edits (event.target undefined) (Feb 2026)
- [x] Document Expiry Notification System (Feb 2026):
  - Backend: Configurable expiry thresholds per document type (GET/PUT/POST /api/settings/document-expiry)
  - Default thresholds: Passport=120 days, Emirates ID=60, Visa=60, Labour Card=60, Insurance=60
  - Added passport_issue_date, emirates_id_issue_date, visa_issue_date fields to employee model
  - Portal Dashboard: Expiring Documents stat card + Document Expiry Alerts table
  - Portal System Settings: Document Expiry Notification Settings card with editable fields
  - Portal Create Employee: Reorganized Identity Docs into 3 rows (Number | Issue Date | Expiry per doc)
  - Portal View Employee: Added issue dates to Identity Documents section
  - Mobile Dashboard: Document Expiry Alerts card for HR/Admin users
  - Mobile Employee Profile: Issue dates shown in Documents section
  - Dynamic thresholds loaded from DB settings across all expiry check functions
  - Filtered placeholder dates (before 2000) from expiry alerts
- [x] Full Data Import from Excel files (Feb 2026):
  - Imported 112 employees + superadmin (113 total) from "nishka employees list.xlsx" 
  - Merged salary data from "Salary Structure Report ACTIVE List.xlsx" (encrypted, password-protected)
  - Created 11 departments and 6 branches from Excel data
  - All fields mapped: personal, employment, identity docs, labour card, salary, bank details
  - Password "1" set for all users using bcrypt (matching auth.py hashing)
  - Role mapping: Chairman→chairman, MD→md, COO→coo, Directors/Heads→director, Managers→manager, HR→hr, Others→staff
  - Edit permission restricted to: superadmin, 007 (COO), 110 (HR) only
- [x] Employee-Level Admin Permission System (is_admin flag) (Feb 2026):
  - Added `is_admin` boolean field to user documents (only 007, 110, superadmin have true)
  - Portal sidebar rendered dynamically: admins see 22 menu items, non-admins see only 6 (Dashboard, Employee Mgmt, Score Dashboard, Store Ranking, Employee Positions, Completed Reviews)
  - Portal Employee table: Edit, Disable, +Add Employee buttons hidden for non-admin users
  - Portal ADMIN badge displayed next to admin users in employee table
  - Mobile app: canEditUser checks `user.is_admin === true` instead of role-based check
  - Backend User model updated to include `is_admin`, `is_active`, `status` fields
  - Admin actions controlled: form creation/editing, employee CRUD, department/branch management, SOP publishing, system settings, module permissions — all restricted to is_admin users
- [x] Admin Toggle Feature (Feb 2026):
  - Backend: PUT /api/users/{employee_id}/toggle-admin endpoint
  - Portal: Superadmin sees "Admin ON/OFF" toggle button per employee in the table
  - One-click grant/revoke admin access with confirmation dialog
- [x] Admin Management Page (Feb 2026):
  - Dedicated page under System Settings showing current admins as cards
  - Dropdown to grant admin access to any non-admin employee
  - Revoke button per admin (superadmin cannot be revoked)
  - "What Admin Access Includes" summary with 10 listed capabilities
- [x] Admin Audit Trail (Feb 2026):
  - Every grant/revoke action logged to audit_log collection with timestamp, performer, details, IP, location
  - Audit trail table displayed on Admin Management page with GRANTED/REVOKED badges
  - Uses existing audit infrastructure (helpers/audit.py)
- [x] Login Audit Report Page (Feb 2026):
  - Dedicated page showing login activity for last 30 days
  - Summary stats: total logins, failed attempts, unique users, screenshot attempts
  - Per-employee login summary table with login count, failures, last login, location, IPs
  - Recent login activity log (last 50) with SUCCESS/FAILED badges, timestamps, IP, geo-location
- [x] Real-Time Security Alerts (Feb 2026):
  - Backend: GET /api/security-alerts endpoint (configurable threshold and time window)
  - Dashboard: Security Alerts stat card (red, only shown when alerts exist)
  - Dashboard: Security Alerts table with employee details, failed attempts count, severity (critical/high/medium), IPs, user existence check
  - Flags users with 5+ failed login attempts in the last 24 hours
- [x] Automatic Account Lockout (Feb 2026):
  - Account locks after 3 failed login attempts within 1 hour
  - Progressive warnings: "2 attempts remaining" → "WARNING: 1 attempt remaining" → "Account locked"
  - Locked accounts show HTTP 423 with "Contact your administrator" message
  - Even correct password is rejected while locked
  - Admin unlock endpoint: POST /api/unlock-account/{employee_id}
  - Portal login shows styled warnings: yellow for remaining attempts, red for lockout
  - Dashboard Security Alerts table includes "Unlock" button for admins
  - Unlock action logged to audit trail
- [x] Configurable Lockout Settings (Feb 2026):
  - Backend: GET/PUT /api/settings/lockout endpoints
  - Portal: "Account Lockout Settings" card in System Settings with 4 fields:
    - Max Failed Attempts (default 3)
    - Lockout Time Window in hours (default 1)
    - Security Alert Threshold (default 5)
    - Auto-Unlock After hours (default 0 = manual only)
  - Login endpoint reads settings dynamically from DB on each attempt

## Recent Bug Fixes (March 2026)
- [x] Fixed HR Hub Overview stat mismatch: Was showing 26 employees instead of 113. Root cause: `/dashboard/hr` endpoint in `routes/responses.py` only counted 6 hardcoded roles (employee, manager, director, hod, hr, coo), missing staff (84), chairman (1), md (1), superadmin (1). Fixed by dynamically counting all users from DB.
- [x] Removed Document Expiry Alerts from Home page (kept only in HR Hub & Team sections)
- [x] Added Emergency Reset endpoint (`POST /api/emergency-reset`) with secret key protection to unlock superadmin + reset password on Render production

## Backlog (Priority Order)
### P1 - Upcoming
- [ ] HRMS Expansion: Attendance & Leave management

### P2 - Future
- [ ] Email Integration (Outlook)
- [ ] Custom Workflow Builder
- [ ] Reports & Analytics Dashboard
- [ ] Incident Reporting System

### Refactoring
- [ ] Consolidate legacy `models/` directory with actual Pydantic models in routes
