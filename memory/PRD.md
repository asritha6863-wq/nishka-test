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
- **Team Assignment** (Bulk assign manager/director/HOD to employees)
- **Attendance & Leave Management** (NEW: Check-in/out, leave requests, approvals)

### Key Endpoints
**Attendance & Leave (NEW)**
- `POST /api/attendance/check-in` - Employee check-in
- `POST /api/attendance/check-out` - Employee check-out  
- `GET /api/attendance/today/{employee_id}` - Today's attendance status
- `GET /api/attendance/history/{employee_id}` - Attendance history with month/year filter
- `GET /api/attendance/summary/{employee_id}` - Monthly summary with leave balance
- `GET /api/attendance/team/{manager_id}` - Team attendance for managers
- `POST /api/leave/request` - Submit leave request
- `GET /api/leave/my-requests/{employee_id}` - Employee's leave requests
- `GET /api/leave/pending-approvals/{approver_id}` - Pending approvals for managers
- `POST /api/leave/{leave_id}/action` - Approve/reject leave
- `DELETE /api/leave/{leave_id}/cancel` - Cancel pending leave request
- `GET /api/leave/team-calendar/{manager_id}` - Team leave calendar

**Other Key Endpoints**
- `GET /api/users/team-assignments` - List employees with assignment fields
- `GET /api/users/managers-list` - List eligible managers/directors/HODs
- `PUT /api/users/bulk-assign` - Bulk assign manager_id/director_id/hod_id
- `PUT /api/users/clear-assign` - Clear assignments
- `GET /api/tickets/team/{employee_id}` - Team tickets for managers
- `GET /api/users/my-team/{employee_id}` - Get manager's team

### Completed Features
- Profile Approval fix (inline UI for iframe)
- Ticket Creation flow (HO employees)
- Ticket Timezone standardization (UTC)
- DB-backed Ticket Categories with Admin UI
- Team Assignment admin page with bulk operations
- Team Tickets visibility for managers in ticket hub
- Team ticket counts in tab-counts API for managers
- **Module visibility fix** — defaults always merged with DB-saved permissions
- **Ticket Start Work fix** — frontend `started_by` param corrected
- **My Tickets scoping fix** — senior roles now only see their own tickets, not all system tickets
- **Pending Approval scoping fix** — only shows tickets pending THIS user's approval
- **My Team dashboard widget** — managers/directors/COO see team members with ticket stats (open, escalated, SLA breached), escalated tickets list, and SLA breached tickets list
- **Ticket submission from Emergent Preview fix** — fixed `compressionValues` crash, PDF base64 conversion for web, visible error banner replacing blocked `Alert.alert`, attachment download handler
- **Calendar overflow fix** — compact calendar with year grid picker, month chips, proper modal centering
- **Ticket resolve visibility fix** — ticket creator no longer sees "Resolve" button on their own tickets
- **Ticket resolve API integration fix** — aligned frontend to send query params instead of JSON body
- **Absolute timestamps** — replaced relative ("4h ago") with absolute dates across the app
- **Attendance & Leave Module (P0)** — NEW
  - Manual check-in/check-out with working hours calculation
  - Leave types: Annual (21 days), Sick (15 days), Emergency (5 days), Unpaid (unlimited)
  - Leave request workflow with manager/HR approval
  - Attendance Hub UI with Today's Status, Leave Balance, Quick Actions
  - Request Leave form with date validation and submission
  - My Leaves page with filters and cancel functionality
  - Attendance History with month navigation
  - Team Attendance for managers with Present/Absent counts
  - Leave Approval page for managers
- **Ticket resolve API fix** — frontend was sending wrong parameter names (`engineer_id` vs `resolved_by`, body vs query params), now correctly sends `resolved_by`, `resolution_notes`, `root_cause` as query params
- **Activity timestamps** — changed from relative ("4h ago") to actual date/time ("Apr 1, 2026, 5:54 PM")

### Pending Tasks
- P0: Attendance & Leave Management Module
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Refactor portal.html monolith
- P4: Consolidate Product Categories into Masters
