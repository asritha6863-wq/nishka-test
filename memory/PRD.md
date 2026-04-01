# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, and dynamic master settings for system-wide dropdowns across both mobile and admin portals.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile)
- **Admin Portal**: Vanilla JS `portal.html` served by FastAPI
- **DB Sync**: `build.sh` exports preview DB to `production_sync_data.json` for production sync on startup

### Core Modules Implemented
1. Employee Management (CRUD, Profile Requests, Audit Logging)
2. Form Management & Score Dashboard
3. Ticketing System (categories, routing, SLA, team tickets)
4. Role-Based Access Control (RBAC) + Module Permissions
5. Store Ranking & Employee Positions
6. SOP Management + Incentive Settings
7. Admin Management + Database Backup & Restore
8. Profile Approvals + Team Assignment
9. **Attendance & Leave Management** (Check-in/out, leave requests, approvals)
10. **Shift Master** (Morning Split, Afternoon, Direct Full Day)
11. **Weekly Off Rules** (HO=Sunday fixed, Retail=rotating via roster)
12. **Leave Accrual Rules** (2.5 days/month, proportional if <24 days, Annual/Sick/Emergency)
13. **Holiday Master** (National/Public/Religious/Company with compensation rules)
14. **Roster Management** (Assign shifts + weekly off per employee/month, bulk assignment)
15. **Monthly Leave Accrual Auto-Run** (idempotent, proportional calculation, direct shift bonus)
16. **Payroll Module** (Complete)
    - Payroll Settings (overtime 1.5x, holiday 2x, configurable components)
    - Salary Grades (with min/max/default component ranges)
    - Employee Salary Assignment (grade-based or individual, history preserved)
    - Advances/Loans (auto-deduct monthly installments, payment tracking)
    - Payroll Processing (auto-calculate from attendance/overtime/holidays/leaves/advances)
    - Approval Workflow (HR generates draft → Finance approves → COO final submit)
    - Payslips (detailed breakdown, downloadable HTML/PDF)
    - Employee payslips visible only after COO approval
    - Payroll Dashboard stats

### Key DB Collections
- `users`, `attendance`, `leave_requests`, `shifts`, `weekly_off_rules`, `leave_accrual_rules`
- `holidays`, `roster`, `holiday_compensations`, `leave_accrual_log`
- `payroll_settings`, `salary_grades`, `employee_salaries`, `salary_history`
- `advances`, `payroll_runs`, `payslips`

### Admin Portal Sections
- Dashboard, Employee Management, Score Dashboard, Store Ranking, Employee Positions
- Completed Reviews, Data Upload, Reports & Download, Form Management
- **Masters** (Designations, Departments, Branches, Categories)
- **Attendance Settings** (Shift Master, Weekly Off Rules, Leave Accrual Rules, Holiday Master, Roster Management, Leave Accrual Run)
- **Payroll** (Payroll Settings, Salary Grades, Employee Salary, Advances/Loans, Payroll Processing, Payslips)
- External Integration

### Pending Tasks
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Refactor portal.html monolith
- P4: Consolidate Product Categories into Masters
