# Nishka One - Employee Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, specific employee-level admin controls, dynamic master settings for system-wide dropdowns, and robust, synchronized employee profile management across both mobile and admin portals.

## Architecture
- **Backend**: FastAPI + MongoDB
- **Frontend**: Expo React Native (Web/Mobile)
- **Admin Portal**: Monolithic vanilla HTML/JS (`portal.html`)

## Core Data Rules
1. **Strict Uppercase**: All text fields (except email/passwords/dates/numbers) auto-converted to UPPERCASE
2. **No-Numbers in Names**: Regex validation strips digits from name fields (frontend + backend)
3. **Dependent Masters**: `state_province` stored as `STATE|COUNTRY`, dynamically filtered by country selection
4. **Role values**: Stored lowercase with underscores internally

## Permission System Architecture
- **Module Permissions** (`/api/module-permissions`): Module-level ON/OFF per role
- **RBAC Permissions** (`/api/permissions`): Action-level per module per role (view, add, update, delete, approve, publish, export, assign)
- **User RBAC Overrides** (`/api/user-rbac`): Per-user action-level overrides
- **Employee Module Overrides** (`/api/employee-permissions`): Per-user module ON/OFF overrides
- **Enforcement**: Backend (verify_permission), Frontend (hasPermission in authStore), Admin Portal (granular matrix)

## Profile Edit Approval Workflow
- Employee submits profile changes via `/edit-profile` → creates request via `POST /api/profile-update-requests`
- HR views pending requests at `/hr/profile-requests` with Approve/Reject buttons
- On Approve: changes applied to employee profile in DB
- On Reject: reason stored, employee notified
- Admin Portal also has "Profile Approvals" section

## Implemented Features (Completed)
- Granular RBAC with expandable sub-permissions matrix (13 modules x 8 roles x 2-6 actions each)
- **Profile Edit Approval Workflow** - Employee submits, HR approves/rejects with frontend page
- Dynamic Master Modules: 20 types with auto-seed on startup
- Employee CRUD with rich profile management
- Score Dashboard, Store Ranking, Employee Positions
- Form Management, Completed Reviews, Data Upload, Reports
- External Integration (OpenAI GPT-4o)
- Helpdesk/SLA, Ticketing, Login Audit, Admin Management
- Incentive Settings, System Settings
- Dependent dropdowns, phone validation, name validation

## Recent Changes (31 Mar 2026)
### Bug Fixes
- Role (0) in Master Settings → auto-seed on startup
- Chairman missing from HOD dropdown → fixed filter + sort
- Country/State tabs missing → auto-seed resolves
- HR Panel Quick Actions empty → added permissions fetch on mount

### Granular Sub-Permissions Feature
- Redesigned Module Permissions page with expandable sub-action rows
- 13 modules x 8 roles, each with 2-6 sub-actions
- Color coding: green=all, yellow=partial, grey=none

### HR Profile Requests Page
- New page `/hr/profile-requests` with filter tabs (Pending/Approved/Rejected)
- Shows employee name, ID, department, requested changes
- Approve button applies changes immediately
- Reject button requires reason input
- Added to HR Panel quick actions and HR Hub

## Upcoming Tasks
- P0: Attendance & Leave Management Module
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Task Management Module
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P3: Fix UAE Timezone Display
- P4: Refactor portal.html monolith
- P4: Consolidate Product Categories into Masters

## Key API Endpoints
- `POST /api/profile-update-requests` - Employee submits profile edit request
- `GET /api/profile-update-requests?status=pending` - Get requests by status
- `PUT /api/profile-update-requests/{id}` - Approve/reject (action=approve|reject)
- `GET /api/permissions` - All RBAC permissions by role
- `PUT /api/permissions/{role}` - Update RBAC for a role
- `GET /api/module-permissions` - Module ON/OFF by role
- `GET /api/check-permission/{emp_id}/{module}/{action}` - Check permission
- `POST /api/masters/seed` - Seeds all default master data
- `GET /api/masters` - All masters grouped by type
