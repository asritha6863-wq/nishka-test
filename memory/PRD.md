# Nishka One - Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, detailed document expiry tracking, extensive security/audit logging, and specific employee-level admin controls bypassing standard role definitions.

## Architecture
- **Backend**: FastAPI (Python) + MongoDB
- **Frontend**: Expo React Native (Mobile/Web)  
- **Admin Portal**: Vanilla HTML/JS (`portal.html`)
- **Database**: MongoDB with 113 employees, 11 departments, 6 branches

## What's Been Implemented

### Core Features
- [x] Employee management (CRUD, import, bulk operations)
- [x] Form builder for performance assessments
- [x] Multi-level review workflow (Manager → Director → COO)
- [x] Role-based dashboards and module permissions
- [x] Branch and department management
- [x] SOP management with approval workflows
- [x] Helpdesk ticketing with SLA
- [x] Score calculation engine
- [x] Sales tracking and store ranking

### Security & Admin
- [x] Pure bcrypt password hashing
- [x] 3-strike configurable account lockout
- [x] Admin privilege via `is_admin` boolean flag
- [x] Audit trails for login, admin changes
- [x] Real-time security alerts for failed logins
- [x] Emergency reset endpoint for production recovery

### Recent Changes (March 2026)
- [x] Fixed HR Hub Overview stat mismatch (26 → 113 employees)
- [x] Removed Document Expiry Alerts from Home page (kept in HR Hub & Team)
- [x] Added Emergency Reset endpoint with data migration support
- [x] Profile page shows full designation, department, branch
- [x] Employee Feedback system routed to COO 007
- [x] Change Password page in mobile app
- [x] FAQ page with Nishka-specific content (5 categories)
- [x] Admin Password Reset from portal (Reset Pwd button per employee)
- [x] Edit Employee modal includes Role dropdown
- [x] Ticketing Dashboard in admin portal (stats, by-department, all tickets)
- [x] Team tab shows actual team members (role-based filtering)
- [x] Added staff & md role tab configurations
- [x] Fixed blank pages bug (Employee Feedback, Change Password, FAQ) — wrong auth import
- [x] Data migration endpoint for Render production sync

## Key API Endpoints
- POST /api/login - Auth with lockout
- POST /api/feedback - Employee feedback → COO 007
- GET /api/feedback?employee_id=007 - Retrieve feedback
- POST /api/admin-reset-password - Admin resets any user's password
- POST /api/emergency-reset - Emergency unlock + password reset
- POST /api/migrate-data - Full database migration
- PUT /api/users/{id}/toggle-admin - Grant/revoke admin
- GET /api/dashboard/hr - HR stats (dynamic role counting)

## Test Credentials
- superadmin / 1
- 007 / 1 (COO - Admin)
- 110 / 1 (HR - Admin)

## Backlog (Priority Order)
### P1 - Upcoming
- [ ] Attendance & Leave Management Module

### P2 - Future
- [ ] Email Integration (Outlook)
- [ ] Custom Workflow Builder
- [ ] Reports & Analytics Dashboard
- [ ] Incident Reporting System

### Refactoring
- [ ] portal.html modularization (2700+ lines)
- [ ] Consolidate legacy models/ directory
