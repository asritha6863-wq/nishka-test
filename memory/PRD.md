# Nishka One - Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, detailed document expiry tracking, extensive security/audit logging, custom ticket routing, and specific employee-level admin controls bypassing standard role definitions.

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
- [x] Emergency reset + data migration endpoints

### Permission System
- [x] Per-user RBAC override (granular: per module, per action, per user)
- [x] Priority: SuperAdmin > Per-user override > is_admin > Role defaults
- [x] User Permission Control page in portal (16 modules x 8 actions)
- [x] Quick actions: Grant Full, View Only, Reset to Defaults
- [x] Search bar for filtering employees in User Permission Control

### Ticket Routing & Escalation
- [x] 3-level escalation per ticket category (Level 1 immediate, Level 2/3 with timer)
- [x] Admin portal UI to configure routing per category
- [x] Search boxes on all employee dropdowns for easy filtering
- [x] Auto-assignment on ticket creation based on routing settings
- [x] Image compression (60% JPEG) for ticket attachments

### Employee Profile Edit (Completed 2026-03-26)
- [x] Full profile edit modal with ALL fields (basic, personal, employment, documents, emergency, reviewers)
- [x] DD/MM/YYYY date format display in edit form
- [x] Automatic date conversion: ISO <-> DD/MM/YYYY on load/save
- [x] Backend date normalization safety net for DD/MM/YYYY input
- [x] UserUpdate Pydantic model expanded with all profile fields

### Admin Portal Improvements (Completed 2026-03-26)
- [x] Removed `#` prefix from all employee ID displays in portal
- [x] Added search/filter inputs on Ticket Routing employee dropdowns
- [x] Added search input on User Permission Control dropdown
- [x] New Password Management page (view all passwords, search, reset buttons)

### Mobile App Features
- [x] Profile with full designation, department, branch
- [x] Employee Feedback -> COO 007
- [x] Change Password page
- [x] FAQ page (5 categories)
- [x] Team tab showing role-based team members

## Password Policy
- **Pre-production**: All employees use password `1`
- **Production**: Default password = Date of Birth, force change on first login
- **Admin**: Can view and reset all passwords via Password Management page

## Key API Endpoints
- POST /api/login - Auth with lockout
- GET/PUT/DELETE /api/user-rbac/{employee_id} - Per-user permissions
- GET /api/ticket-routing-settings - All routing configs
- PUT /api/ticket-routing-settings/{category} - Set routing for category
- POST /api/tickets - Create ticket (auto-assigns + compresses images)
- POST /api/feedback - Employee feedback -> COO 007
- POST /api/admin-reset-password - Admin password reset
- POST /api/emergency-reset - Emergency unlock
- POST /api/migrate-data - Full DB migration
- PUT /api/users/{employee_id} - Update user (all profile fields)

## Test Credentials
- superadmin / 1
- 007 / 1 (COO - Admin)
- 110 / 1 (HR - Admin)

## Backlog
### P1
- [ ] Attendance & Leave Management Module

### P2
- [ ] Email Integration (Outlook)
- [ ] Workflow Builder
- [ ] Reports & Analytics Dashboard

### P3
- [ ] UAE Timezone (GMT+4) display fix
- [ ] Incident Reporting System

### Refactoring
- [ ] portal.html modularization (3000+ lines)
