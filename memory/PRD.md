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
- [x] Audit trails for login, admin changes
- [x] Emergency reset + data migration endpoints
- [x] General Settings (saveable: company name, currency, perf cap, rating scale)
- [x] Password Management page (view all, search, reset)

### Permission System
- [x] Per-user RBAC override (granular: per module, per action, per user)
- [x] Inline searchable combobox in User Permission Control & Ticket Routing

### Ticket Routing & Escalation
- [x] 3-level escalation per ticket category
- [x] Inline searchable dropdown (combobox) for employee selection
- [x] Inventory split: Gold, Diamond, General (separate routing each)

### Employee Profile Edit
- [x] Full profile edit in mobile app — all fields with DD/MM/YYYY dates
- [x] Full profile edit in admin portal — Basic, Personal, Employment, Documents, Emergency, Salary, Bank, Reporting (all sections)

### Navigation & UX (Completed 2026-03-26)
- [x] Uniform BackButton component used across all pages (arrow-back icon, consistent styling)
- [x] Smart back navigation in HR Hub: sub-tab → Overview → Home (not jumping to Home directly)
- [x] Updated 15+ pages to use the unified BackButton component
- [x] Task Management module tile (Coming Soon)

### Mobile App Features
- [x] Profile with full designation, department, branch
- [x] Employee Feedback -> COO 007
- [x] Change Password, FAQ pages

## Ticket Categories (11 total)
IT & Hardware, Store Operations, Maintenance, Inventory-Gold, Inventory-Diamond, Inventory-General, HR & Admin, Finance, Marketing, Investment Support, General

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
- [ ] Task Management Module (Coming Soon tile)

### Refactoring
- [ ] portal.html modularization (3000+ lines)
