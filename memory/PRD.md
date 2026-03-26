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
- [x] Searchable dropdown (inline combobox) in User Permission Control
- [x] Quick actions: Grant Full, View Only, Reset to Defaults

### Ticket Routing & Escalation
- [x] 3-level escalation per ticket category
- [x] Inline searchable dropdown (combobox) for employee selection
- [x] Inventory split into sub-categories: Gold, Diamond, General (separate routing each)
- [x] Image compression (60% JPEG) for ticket attachments

### Employee Profile Edit
- [x] Full profile edit in mobile app (`user-detail.tsx`) — all fields
- [x] Full profile edit in admin portal (`portal.html`) — Basic, Personal, Employment, Documents, Emergency, Salary, Bank, Reporting
- [x] DD/MM/YYYY date format with auto-conversion
- [x] Backend date normalization safety net

### Admin Portal Features
- [x] General Settings (saveable: company name, currency, perf cap, rating scale)
- [x] Password Management page (view all, search, reset)
- [x] Task Management module tile (Coming Soon)
- [x] Removed image quality selector from ticket creation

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

## Ticket Categories (11 total)
1. IT & Hardware
2. Store Operations
3. Maintenance
4. **Inventory - Gold** (new)
5. **Inventory - Diamond** (new)
6. **Inventory - General** (new)
7. HR & Admin
8. Finance
9. Marketing
10. Investment Support
11. General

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
- [ ] Task Management Module (frontend tile exists, Coming Soon)

### Refactoring
- [ ] portal.html modularization (3000+ lines)
