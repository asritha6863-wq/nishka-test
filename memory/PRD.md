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
- Employee Management (CRUD, Profile Requests, Audit Logging)
- Form Management & Score Dashboard
- Ticketing System (with categories, routing, SLA, team tickets for managers)
- Role-Based Access Control (RBAC)
- Module Permissions
- Store Ranking & Employee Positions
- SOP Management
- Incentive Settings
- Admin Management
- Database Backup & Restore
- Profile Approvals
- Team Assignment (Bulk assign manager/director/HOD to employees)
- **Attendance & Leave Management** (Check-in/out, leave requests, approvals)
- **Shift Master** (Morning Split, Afternoon, Direct Full Day)
- **Weekly Off Rules** (HO = Sunday fixed, Retail = rotating via roster)
- **Leave Accrual Rules** (2.5 days/month, proportional if <24 working days, applies to Annual/Sick/Emergency)
- **Holiday Master** (National/Public/Religious/Company holidays with compensation rules)
- **Roster Management** (Assign shifts + weekly off to employees per month, bulk assignment)
- **Holiday Compensation** (Default: leave, HR can convert to payment per employee)
- **Direct Shift Bonus** (2+ direct shift days/month = 1 extra leave day)

### Key Endpoints

**Shift & Roster (NEW)**
- `GET /api/shifts` - List all shifts
- `POST /api/shifts` - Create shift
- `PUT /api/shifts/{shift_id}` - Update shift
- `DELETE /api/shifts/{shift_id}` - Delete shift
- `POST /api/shifts/seed` - Seed default data
- `GET /api/weekly-off-rules` - List weekly off rules
- `POST /api/weekly-off-rules` - Create rule
- `PUT /api/weekly-off-rules/{rule_id}` - Update rule
- `GET /api/leave-accrual-rules` - List accrual rules
- `POST /api/leave-accrual-rules` - Create rule
- `PUT /api/leave-accrual-rules/{rule_id}` - Update rule
- `GET /api/holidays` - List holidays
- `POST /api/holidays` - Create holiday
- `PUT /api/holidays/{holiday_id}` - Update holiday
- `DELETE /api/holidays/{holiday_id}` - Delete holiday
- `GET /api/roster` - List roster (by year/month)
- `POST /api/roster` - Assign single roster
- `POST /api/roster/bulk` - Bulk assign roster
- `DELETE /api/roster/{roster_id}` - Delete roster entry
- `POST /api/holiday-compensation` - Override compensation type
- `GET /api/holiday-compensation` - List compensation overrides
- `GET /api/leave-accrual/calculate/{employee_id}` - Calculate accrual
- `GET /api/direct-shift-bonus/{employee_id}` - Check bonus eligibility

**Attendance & Leave**
- `POST /api/attendance/check-in` - Employee check-in
- `POST /api/attendance/check-out` - Employee check-out
- `GET /api/attendance/today/{employee_id}` - Today's status
- `GET /api/attendance/history/{employee_id}` - History
- `GET /api/attendance/summary/{employee_id}` - Summary with accrual-based leave balance
- `GET /api/attendance/team/{manager_id}` - Team attendance
- `POST /api/leave/request` - Submit leave
- `GET /api/leave/my-requests/{employee_id}` - My leaves
- `GET /api/leave/pending-approvals/{approver_id}` - Pending approvals
- `POST /api/leave/{leave_id}/action` - Approve/reject
- `DELETE /api/leave/{leave_id}/cancel` - Cancel leave
- `GET /api/leave/team-calendar/{manager_id}` - Team calendar

### Pending Tasks
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Refactor portal.html monolith
- P4: Consolidate Product Categories into Masters
- P5: Payroll Module (Basic + HRA + Transport + Allowances, auto-calc from attendance/overtime/holiday/leave, monthly cycle, HR initiates > Finance approves > COO final submit, payslip in mobile app)
