# Nishka One - Employee Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, specific employee-level admin controls, dynamic master settings for system-wide dropdowns, and robust, synchronized employee profile management across both mobile and admin portals.

## Architecture
- **Backend**: FastAPI + MongoDB
- **Frontend**: Expo React Native (Web/Mobile)
- **Admin Portal**: Monolithic vanilla HTML/JS (`portal.html`)

## Profile Edit Approval Workflow (FULLY IMPLEMENTED)
1. Employee opens `/edit-profile` → sees "Changes will be sent to HR for approval"
2. Employee fills fields, clicks "Submit for Approval"
3. Backend creates profile-update-request (auto-fills department & branch from user record)
4. HR (110) navigates to `/hr/profile-requests` → sees pending requests with Approve/Reject buttons
5. HR clicks Approve → changes applied to employee profile in DB
6. HR clicks Reject → enters reason → rejection stored
7. Notification sent to employee after approve/reject
8. Admin Portal also has "Profile Approvals" section with same functionality

## Permission System Architecture
- **Module Permissions**: Module-level ON/OFF per role
- **RBAC Permissions**: Action-level per module per role (view, add, update, delete, approve, publish, export, assign)
- **Granular Sub-Permissions UI**: Expandable matrix in Admin Portal
- **Enforcement**: Backend (verify_permission), Frontend (hasPermission), Admin Portal

## Core Data Rules
1. Strict Uppercase (except email/passwords/dates/numbers)
2. No-Numbers in Names regex
3. Dependent Masters (State filtered by Country)
4. Role values lowercase with underscores

## Implemented Features
- Granular RBAC with expandable sub-permissions matrix
- Profile Edit Approval Workflow (Employee→HR→Approve/Reject)
- Dynamic Master Modules: 20 types with auto-seed
- Employee CRUD, Score Dashboard, Store Ranking
- Form Management, Completed Reviews
- Data Upload, Reports & Download
- Helpdesk/SLA, Ticketing, Login Audit
- Incentive Settings, System Settings
- Dependent dropdowns, phone/name validation

## Recent Changes (31 Mar 2026)
- Bug Fixes: Role (0), Chairman HOD, Country/State tabs, HR Panel permissions
- Granular Sub-Permissions Feature
- HR Profile Requests Page with Approve/Reject
- Full cycle: Employee edit → HR approve → profile updated → notification sent

## Upcoming Tasks
- P0: Attendance & Leave Management Module
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator, Task Management, Email & WhatsApp
- P3: Workflow Builder, Reports Dashboard, Password Policy, UAE Timezone
- P4: Refactor portal.html, Consolidate Product Categories
