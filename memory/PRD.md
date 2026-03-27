# Nishka One - Performance Management System PRD

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, detailed document expiry tracking, extensive security/audit logging, custom ticket routing, and specific employee-level admin controls bypassing standard role definitions.

## Architecture
- **Backend**: FastAPI + MongoDB
- **Frontend**: Expo React Native (Web/Mobile)
- **Admin Portal**: Monolithic vanilla HTML/JS (`portal.html`)
- **Auth**: Role-based with per-user RBAC overrides
- **DB**: MongoDB with 113 seeded users

## What's Been Implemented

### Core Features (Complete)
- Employee CRUD, department/branch management
- Complex form builder with weighted sections
- Multi-level assessment workflow (self → manager → director → COO)
- Role-based dashboards (HR Hub, COO Dashboard)
- SOP module with daily task compliance, AI generator, time windows
- Helpdesk/Ticket system with auto-routing
- Scheme & Incentive reports (merged into single module)
- Admin Portal with full RBAC matrix

### Sub-Module Granular RBAC (Complete - March 2026)
- Backend `DEFAULT_RBAC_PERMISSIONS` supports nested sub-modules (e.g., `helpdesk_my_tickets`, `helpdesk_pending`, `sop_daily`, `sop_library`)
- Admin Portal renders sub-module permission matrices with visual grouping
- Frontend ticket tabs filtered by `helpdesk_*` sub-module permissions
- Frontend SOP tabs filtered by `sop_*` sub-module permissions
- HR Hub actions mapped to `hr_create_employee`, `hr_departments`, `hr_forms`
- Branch manager/director assignment gated by `branch_assign`
- Department management gated by `hr_departments`
- Ticket approve/assign gated by `helpdesk_pending`/`helpdesk_it_queue`
- COO, Chairman, MD roles fixed to include `helpdesk_pending: ["view", "approve"]` and `helpdesk_all: ["view"]`
- Added `staff` role to backend RBAC defaults
- `useMemo` with direct permission checks for Zustand store stability
- **Form Scores tile** hidden when `forms` RBAC is unchecked (dependency enforcement in `my-modules` API)
### Data-Driven Incentive/Sales Visibility (Complete - March 2026)
- Incentives tile and sales dashboard only appear if user/team has actual sales data in DB
- Backend `_check_has_sales_data()` checks `sales_data`, `incentive_data`, `scheme_incentives`, `sales_achievements` collections
- Employee: checks personal records. Manager: checks branch. Director: checks managed branches
- RBAC override always wins — admin can force-enable/disable via User Permission Control
- Sales dashboard scoped by role: Director sees their stores, CEO/SuperAdmin sees all
- New `GET /api/sales/branch-drilldown/{branch_id}` API for CEO drill-down to employee-level sales
- `GET /api/sales/total-retail` now accepts `employee_id` param for role-based scoping
- Frontend gates all sales data loading and rendering with `modulePermissions.incentives` check

### Ticket Visibility Isolation (Complete)
- Standard users only see tickets they raised
- Elevated roles see filtered views based on RBAC

### Other Completed Features
- Custom date filtering for reports
- Daily Task Compliance Dashboard (Heatmap)
- "Branches" tile routing fix
- `my-modules` API respects per-user RBAC overrides

## Prioritized Backlog

### P1
- Attendance & Leave Management Module (check-in/out, leave requests, approvals)

### P2
- Email Notifications / Outlook integration for ticket escalations
- Custom Workflow Builder (visual approval chains)
- Reports & Analytics Dashboard (advanced data visualization)
- Production Password Policy (DOB-based default passwords, forced change on first login)

### P3
- Incident Reporting System
- Fix UAE Timezone Display (UTC → GMT+4)
- Refactor `portal.html` (~3,400 lines → modular JS files)

## Key Credentials
- SuperAdmin: `superadmin` / `1`
- COO: `003` / `1`
- HR: `110` / `1`
- Director: `006` / `1`
- Staff: `014` / `1`

## 3rd Party Integrations
- OpenAI GPT-4o (uses user API key)
