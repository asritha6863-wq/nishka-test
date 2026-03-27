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

### RBAC UI Enforcement (Completed 2026-03-26)
- [x] Frontend fetches RBAC permissions on login, stores in Zustand (authStore.ts)
- [x] Branch Management: Add/Edit buttons hidden for view-only users
- [x] Departments: Add/Rename/Deactivate buttons hidden for view-only users
- [x] HR Hub header buttons ("+") hidden per module permission
- [x] HR Hub Quick Actions filtered by permissions (Add Employee, Create Form, etc.)
- [x] Fixed JSX compilation errors in departments.tsx, BackButton.tsx, create.tsx

### SOP Time Windows Configuration (Completed 2026-03-26)
- [x] Backend APIs: POST /api/sops/time-windows, POST /api/sops/time-windows/bulk, GET /api/sops/{code}/time-windows, DELETE /api/sops/{code}/time-windows/{step_no}, GET /api/sops/time-windows/all
- [x] Admin Portal: "Time Windows" button on SOPs with daily checklist enabled
- [x] Admin Portal: Modal to configure start/end times (24h UAE format) per SOP step
- [x] Daily tasks API response now includes time_window field with status (upcoming/active/overdue/on_time/late)
- [x] MongoDB collection: sop_time_windows

### Custom Date Filtering for Reports (Completed 2026-03-26)
- [x] Backend: _build_date_filter() helper supports weekly/monthly/quarterly/yearly presets + custom date range
- [x] /api/reports/consolidated - added start_date, end_date, period params
- [x] /api/reports/store-ranking - added start_date, end_date, period params
- [x] /api/reports/hr-completed - added start_date, end_date, period params
- [x] Admin Portal: Store Ranking page has date filter dropdown (All Time, This Week, This Month, This Quarter, This Year, Custom Range)
- [x] Admin Portal: Completed Reviews page has same date filter dropdown

### Daily Task Compliance Dashboard (Completed 2026-03-26)
- [x] Backend: GET /api/reports/task-compliance with start_date, end_date, branch_id params
- [x] Aggregates on_time/late/missed per employee and branch based on time window configuration
- [x] Admin Portal: "Task Compliance" nav item with full dashboard UI
- [x] Summary cards (Overall On-Time Rate, Employees Tracked, On Time, Late, Missed)
- [x] Branch heatmap with color-coded compliance levels and progress bars
- [x] Employee compliance table sorted by worst compliance first
- [x] Period filters (7/14/30/90 days, custom range) + branch filter
- [x] Empty state when no daily completions exist yet

### RBAC System Update (Completed 2026-03-27)
- [x] Added `task_management` module to DEFAULT_RBAC_PERMISSIONS for ALL roles (superadmin through employee)
- [x] Added `task_management` → `tasks` mapping in rbac_to_module (permissions.py)
- [x] Updated all 3 allModules arrays in portal.html (User Permission Control, Roles & Permissions pages)
- [x] Added moduleLabels entry: task_management → 'Task Management'
- [x] Now any new frontend module must also be added to the backend RBAC system for proper permission control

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
- [ ] Reports & Analytics Dashboard (advanced visualizations)
- [ ] Production Password Policy (DOB-based, forced change on first login)

### P3
- [ ] UAE Timezone (GMT+4) display fix
- [ ] Incident Reporting System
- [ ] Task Management Module (Coming Soon tile)

### Refactoring
- [ ] portal.html modularization (3000+ lines)
- [ ] Frontend RBAC stabilization (router guards vs in-component checks)
