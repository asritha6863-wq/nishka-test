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
- [x] Multi-level review workflow (Manager -> Director -> COO)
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

### Permission System (NEW - March 2026)
- [x] Per-user RBAC override system (granular: per module, per action, per user)
- [x] Priority chain: SuperAdmin > Per-user override > is_admin flag > Role defaults
- [x] User Permission Control page in admin portal with full checkbox matrix
- [x] Quick actions: Grant Full Access, Set View Only, Reset to Defaults
- [x] 16 modules x 8 actions (view, add, update, delete, export, approve, publish, assign)
- [x] Audit logging for all permission changes

### Recent Changes (March 2026)
- [x] Fixed HR Hub Overview stat mismatch (26 -> 113 employees)
- [x] Removed Document Expiry Alerts from Home page (kept in HR Hub & Team)
- [x] Emergency Reset + Data Migration endpoints
- [x] Profile page shows full designation, department, branch
- [x] Employee Feedback system routed to COO 007
- [x] Change Password page in mobile app
- [x] FAQ page with Nishka-specific content (5 categories)
- [x] Admin Password Reset from portal (Reset Pwd button per employee)
- [x] Edit Employee modal includes Role dropdown
- [x] Ticketing Dashboard in admin portal
- [x] Team tab shows actual team members (role-based filtering)
- [x] Added staff & md role tab configurations
- [x] Fixed blank pages bug (wrong auth import)
- [x] Per-user granular permission control system

## Key API Endpoints
- POST /api/login - Auth with lockout
- POST /api/feedback - Employee feedback -> COO 007
- GET /api/feedback?employee_id=007 - Retrieve feedback
- POST /api/admin-reset-password - Admin resets any user's password
- POST /api/emergency-reset - Emergency unlock + password reset
- POST /api/migrate-data - Full database migration
- GET /api/user-rbac/{employee_id} - Get per-user permissions
- PUT /api/user-rbac/{employee_id} - Set per-user permissions
- DELETE /api/user-rbac/{employee_id} - Reset to role defaults
- GET /api/user-rbac-list - Get all users with custom permissions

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
- [ ] portal.html modularization (2800+ lines)
- [ ] Consolidate legacy models/ directory
