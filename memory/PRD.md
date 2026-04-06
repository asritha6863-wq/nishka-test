# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system "Nishka One" for Nishka Jewellery (UAE). Complex form creation, assessment workflows, role-based dashboards, module permissions, ticket routing, employee profiles, attendance/leave, payroll module, JewelStep ERP Sales Analysis, role-based sales dashboards, AI SOP generation, and configurable sales visibility.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile) + Admin Portal (Modular JS)
- **AI**: GPT-5.2 via Emergent LLM Key (emergentintegrations)
- **Deployment**: Render.com (nishka-backend) + MongoDB Atlas

### Core Modules (20+)
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA, visibility, priority)
4. RBAC + Module Permissions + User Permission Control
5. SOP Management + AI SOP Generator (GPT-5.2)
6. Database Backup & Restore
7. Attendance & Leave Management (Shifts, Weekly Off, Holiday, Roster, Accrual)
8. Payroll Module (Complete: HR > Finance > COO, Analytics, Reminders)
9. Incentive Auto-Calculator + Incentive Slab Settings
10. JewelStep ERP Integration Config
11. Sales Entries CRUD
12. Sales Analysis v2 — Persistent Monthly Data + Monthly Trends Chart
13. Sales Dashboard — Role-based Performance + Target Management
14. Sales Visibility Settings (Per-role configurable)
15. Mobile App Sales Tab (personalized per role)
16. **Notification Center** — Email/WhatsApp/SMS credentials, Enable/Disable matrix, Templates, Log
17. **Performance Reports** — Monthly AI-summarized reports, configurable settings, report history
18. **HR Scheduler** — Automated daily birthday/anniversary email notifications (8:00 AM UAE)

### Recent Fixes & Features (Apr 4, 2026)

**FIX: Render Deployment Build Failure (Apr 4, 2026)**
- Root cause: Stale Python `requirements.txt` in `frontend/` directory + missing Node version specification + corrupted `.gitignore` with 170+ duplicate lines + 93 test files and 2000+ metro cache files committed to git causing noisy 50+ file commits
- Fix: Removed `frontend/requirements.txt` from git, created `.node-version` (20.20.1), added `"build": "expo export --platform web"` script and `engines` field to `package.json`, cleaned `.gitignore`, removed test files/metro cache/test reports from git tracking
- Result: Render `nishka-frontend` Static Site now deploys successfully

**FIX: 5 Employee Management Bugs (Apr 4, 2026)**
1. Role dropdown showing "--" in edit form — Fixed case-insensitive comparison for role selection
2. COO badge color inconsistency — Fixed lowercase lookup in `roleColors` map
3. Default tab was "All" instead of "Active" — Changed default to Active tab with auto-filter on load
4. Alternate Phone missing country code + digit validation — Added country code dropdown and digit count hint to both Create and Edit forms
5. Emergency Contact validation — Already had letter-only name validation and phone country code (confirmed working)

**FIX: 5 Employee Management Bugs (Apr 4, 2026)**
1. Role dropdown showing "--" in edit form — Fixed case-insensitive comparison for role selection
2. COO badge color inconsistency — Fixed lowercase lookup in `roleColors` map
3. Default tab was "All" instead of "Active" — Changed default to Active tab with auto-filter on load
4. Alternate Phone missing country code + digit validation — Added country code dropdown and digit count hint to both Create and Edit forms
5. Emergency Contact validation — Confirmed already working (letters-only name, phone with country code)

**FIX: Render Deployment Build Failure (Apr 4, 2026)**
- Root cause: Stale Python `requirements.txt` in `frontend/` directory + missing Node version specification + corrupted `.gitignore` with 170+ duplicate lines
- Fix: Removed `frontend/requirements.txt` from git, created `.node-version` (20.20.1), added `build` script and `engines` field to `package.json`, cleaned `.gitignore`, removed test files/metro cache from git tracking
- Result: Render `nishka-frontend` Static Site deploys successfully

**FIX: Mobile "Add New Employee" Form (Apr 4, 2026)**
- Verified that `create-employee.tsx` already has comprehensive 8-tab form (Personal, Address, Documents, Employment, Salary, Bank, Emergency, Other) matching the admin portal
- Features: auto-generated employee ID, DOB/random password, country code phone validation, document uploads, gross salary calculator, approval chain auto-fill from branch
- User's deployed Render version was showing old code due to previous deploy failures (now fixed)

**BUG FIX: Role vs Designation Display in Mobile App (Apr 4, 2026)**
- Fixed mobile app where `designation` was overriding `role` in UI badges
- Updated `authStore.ts` to store `designation` and `is_admin` on reload
- Fixed HR Hub to count only active users, added missing Branches tab
- Fixed Admin Portal login to respect `is_admin` flag

**FEATURE: Employee Excel Import System (Apr 4, 2026)**
- Built `POST /api/employees/import-excel` endpoint for bulk employee import from .xlsx files
- Handles ERP-style Excel with merged header rows, auto-detects column headers
- Maps 35+ fields: name, designation, department, branch, nationality, passport, emirates_id, bank, IBAN, employment_type, visa details, religion, etc.
- Upsert logic: updates existing employees, creates new ones with hashed password
- `mark_as_inactive` flag for resigned employee lists
- Frontend: Import Excel modal with file upload, inactive checkbox, default password field, progress bar
- Auto-increment: GET /api/employees/next-id correctly returns 170 (max employee_id = 169)
- Imported: 119 active employees (7 new + 112 updated), 34 resigned employees (all new, marked inactive)
- Total employees in DB: 154 (120 active + 34 resigned)
- Testing: 100% backend (14/14), 100% frontend (iteration_111.json)

**CRITICAL BUG FIX: Null-safe user fields in backend + frontend (Apr 4, 2026)**
- Root cause: Backend `GET /api/users` used `setdefault()` which only handles *missing* keys, not explicit `null` values. Production DB had records with `role: null` or `name: null`, causing `toUpperCase()` crash in Employee Management.
- Fix (Backend): Changed `setdefault()` to `u.get("field") or "default"` pattern in `GET /api/users` and `GET /api/users/{employee_id}`. Covers: role, name, employee_id, designation, department, branch_id, is_admin, is_active.
- Fix (Frontend): Added defensive null guards in `employees.js` (renderUsers, viewEmployee) and `admin-masters.js` (admin management, permission selector, password management) for all `u.role.toUpperCase()`, `u.name.toLowerCase()`, and `u.designation` usages.
- Testing: 100% backend (13/13), 100% frontend verified (iteration_110.json)

**CRITICAL BUG FIX: RBAC → Module Permissions Sync**
- Root cause: When saving RBAC permissions via mobile app's Roles & Permissions page (POST /api/permissions), Module Permissions were NOT updated. Only the admin portal's PUT endpoint had the sync.
- Fix: Added RBAC→Module sync to POST /permissions. Now when HR gets `employees: ["view"]` in RBAC, `hr_team: true` is automatically set in Module Permissions.
- Also fixed `hr_departments` → `departments` key mismatch in hr.tsx Admin tab

**Bug Fix: Dashboard "undefined" Total Users**
- Removed strict `response_model=List[User]` from GET /users
- Added defensive Array.isArray() checks in dashboard JS

**Bug Fix: Employee Management "users.forEach is not a function"**
- Added HTTP status checking and error handling for API responses

**Feature: Mobile Tab Visibility from Module Permissions**
- Updated _layout.tsx to fetch /my-modules/{employee_id} and dynamically show/hide tabs based on admin-configured module permissions

**Feature: HR Notification Scheduler**
- Background cron job runs daily at 8:00 AM UAE time
- Checks employee DOB/joining dates and sends birthday/anniversary emails via SMTP
- Admin portal page: status, preview, dry run, toggle, run history

### Key API Endpoints
- HR Scheduler: `/api/hr-scheduler/status`, `/preview-today`, `/run-now`, `/toggle`, `/log`
- Permissions: `POST /api/permissions` (bulk save + sync), `PUT /api/permissions/{role}`, `GET /api/my-modules/{emp_id}`
- Notification: `/api/notification-config/*`, `/api/email/*`
- Reports: `/api/reports/*`
- Sales: `/api/excel-upload/*`, `/api/sales-dashboard/*`
- SOPs: `/api/sops/*`
- Auth: `/api/auth/*`
- Payroll: `/api/payroll/*`

### Recent Fixes (Apr 4, 2026 - Session 2)

**BUG FIX: Sales Analysis Delete "Upload not found" (Apr 4, 2026)**
- Root cause 1: Delete endpoint only looked up uploads by `upload_id` field — fails if production DB records were created by older code or have mismatched IDs
- Fix: Added fallback lookup by MongoDB `_id` (ObjectId). History endpoint now returns `_id` as string `id` field for reliable identification
- Root cause 2: Delete used `{"upload_id": ...}` to find sales records, but sales records use `upload_batch_id` — associated sales data was never actually deleted
- Fix: Changed to `{"upload_batch_id": actual_upload_id}` for correct sales record cleanup
- Files: `backend/routes/excel_upload.py`, `backend/static/js/sales-analysis.js`

**FEATURE: 15-Second Undo Timer for Sales Data Deletion (Apr 4, 2026)**
- Added undo bar with 15-second countdown for both "Delete upload" and "Clear All Sales Data" actions
- Row/table immediately dims visually; actual API call fires only after countdown ends
- Undo button restores the UI state and cancels the deletion
- Dark bottom bar with countdown badge, progress bar, and Undo button
- Files: `backend/static/js/sales-analysis.js`

**BUG FIX: Sales Analysis "No branch data found" — Date Parsing (Apr 4, 2026)**
- Root cause: Date parser didn't handle Excel serial dates (numeric), Python date objects, or alternative date column names ("Inv Date", "Invoice Date", etc.)
- Fix: Enhanced `parse_excel_date()` to handle Excel serial dates, Python date objects, and 15+ string formats
- Fix: Expanded header detection to accept Date column variants: "Inv Date", "Invoice Date", "Trans Date"
- Fix: All query filters now include `$or: [{date range}, {date: null}]` so null-dated records still appear
- Fix: `get_date_range` now uses `$facet` to compute min/max from non-null dates only while still counting all records
- Added `GET /api/excel-upload/debug-dates` diagnostic endpoint
- Upload response now returns `null_date_rows` count and `detected_columns` for debugging
- Files: `backend/routes/excel_upload.py`

**FEATURE: Article Type Multi-Select Filter + Separated Gross Weight + Profit (Apr 5, 2026)**
- Added Article Type multi-select filter (All, GJW, GCGB, DJW, PRJW, UDJW) next to Branch filter
- Backend accepts `article_types` comma-separated query parameter for filtering
- Summary cards now show 6 metrics: Total Sales, Gold Gross Wt (GJW + GCGB only), Diamond/Silver Value (DJW net value), Turnover Net, Profit (with margin %), Total Bills
- Backend pipeline uses `$facet` to compute gold_gross_wt and diamond_silver_value separately
- Files: `backend/routes/excel_upload.py`, `backend/static/js/sales-analysis.js`

**FEATURE: Gold Gross Weight Fix + Last Data Date + Assigned Branches + Role-Based Sales Dashboard (Apr 5, 2026)**
- **Gold Gross Weight**: Changed GOLD_WEIGHT_TYPES from {GJW, GCGB, PRJW, UDJW} to {GJW, GCGB} only. Updated frontend label to "GJW + GCGB"
- **Last Data Date**: Added "Data till DD/MM/YYYY" label in Sales Analysis info bar and "Data available till" badge in Sales Dashboard
- **Assigned Branches (Create Form)**: Added multi-select branch checkboxes in Create Employee form for Directors/Zonal/Cluster roles (was already in Edit form)
- **Role-Based Sales Dashboard (Backend)**: New `GET /api/sales-dashboard/my-dashboard` endpoint with role-based access:
  - Management (superadmin, coo, chairman, md, hr, hod): Full access to all branches
  - Directors/Zonal/Cluster: Access to their assigned_branches only
  - Managers: Access to their branch only
  - Employees: Own sales data + ranking (HO employees = no dashboard)
- **Admin Portal Sales Dashboard Drill-Down**: Branch cards now expandable — click to reveal team members with individual performance metrics. `toggleBranchDrill()` expand/collapse.
- **Mobile App Sales Tab**: Complete rewrite with role-based drill-down (BranchDrillDown component), month navigation, "My Performance" card, incentive breakdown, expandable branch cards
- Files: `backend/routes/excel_upload.py`, `backend/routes/sales_dashboard.py`, `backend/static/js/sales-analysis.js`, `backend/static/js/sales-dashboard.js`, `backend/static/js/employees.js`, `frontend/app/(tabs)/sales.tsx`
- Testing: 100% backend (11/11), 100% frontend verified (iteration_112.json)

**FEATURE: Home Tab Cleanup + UI Restructuring (Apr 5, 2026)**
- **Home Tab (index.tsx)**: Stripped to show ONLY greeting, Nishka One brand card, quick stats (HR/SuperAdmin), and Platform Modules grid. Removed all team, SLA, sales content — went from 3188 lines to ~280 lines.
- **Team Tab (team.tsx)**: Enhanced with My Team stats (Members, Open Tickets, Escalated, SLA Breach), SLA Breached Tickets section, Escalated Tickets section, Team Members list with ticket badges (open/SLA/escalated). Moved from Home tab.
- **Sales Tab (sales.tsx)**: Already had role-based dashboard from previous feature. No changes needed.
- **Result**: Clean separation of concerns — Home=navigation hub, Team=ticket/team management, Sales=performance data
- Files: `frontend/app/(tabs)/index.tsx`, `frontend/app/(tabs)/team.tsx`
- Testing: 100% backend (14/14), 100% frontend verified (iteration_113.json)

**FEATURE: 6 Issues Fixed + CRM Module (Apr 5, 2026)**
1. **Payslips merged**: Removed separate "Payslips" tile, merged into "Attendance, Leave & Payslips"
2. **Sales & Turnover module**: Added dedicated "Sales & Turnover" module tile visible to COO, Directors, Managers, HR
3. **CRM module (Advanced)**: Full CRM backend (`/api/crm/*`) with Contacts, Leads pipeline (7 stages), Activities logging, Dashboard, config. Frontend at `/crm` with Dashboard/Leads/Contacts tabs, lead creation, stage management, priority tracking
4. **Assigned Branches**: Added multi-select branch assignment to Expo Create Employee + Edit form for director/cluster_director/zonal_director roles
5. **Auto employee ID**: Fixed - removed 3-4 digit restriction and zero-padding. Added "Auto" button in admin portal
6. **Emergency contact conditions**: Removed all "LETTERS ONLY", "DIGITS ONLY" placeholders and "X digits required" hints from phone inputs in both admin portal and Expo app
- Files: `backend/routes/crm.py` (new), `backend/server.py`, `backend/static/js/employees.js`, `frontend/app/(tabs)/index.tsx`, `frontend/app/crm.tsx` (new), `frontend/app/hr/create-employee.tsx`, `frontend/app/hr/user-detail.tsx`
- Testing: 100% backend (13/13), 100% frontend verified (iteration_114.json)

### Completed: Bug Fixes — Task Management & CRM Integration (Apr 5, 2026)
- **Task Management "Coming Soon" fix**: Removed comingSoon flag, set route to '/tasks' on mobile home screen
- **CRM Admin Portal**: Built full CRM management page with Dashboard (5 stat cards, pipeline chart, sources/priorities), Leads table (search/stage/priority filters, CRUD modal), Contacts table (search/category filter, CRUD modal)
- **CRM in RBAC**: Added CRM to module permissions with 5 actions (view/add/update/delete/export)
- **CRM in navigation**: Sidebar nav, Ctrl+K command palette, title mapping, script tag
- Testing: 16/16 frontend tests passed (iteration_119)

### Completed: Kanban Drag-and-Drop + Task Templates (Apr 5, 2026)
- **Kanban Drag-and-Drop**: HTML5 drag API on task cards, visual feedback (green=allowed, red=blocked), workflow transition enforcement on drop, rejection reason prompt
- **Task Templates**: 4 pre-loaded system templates (Employee Onboarding 8 subtasks, Store Audit 9, Inventory Check 8, Daily Ops 9), full CRUD for custom templates, "Create from Template" flow with preview, category/priority/recurring config
- Testing: 16/16 backend + 21/21 frontend tests passed (iteration_118)

### Completed: Advanced Task Management System (Apr 5, 2026)
- **Backend API** (`/api/tasks`): Full CRUD, status workflow (created->accepted->in_progress->under_review->approved/rejected), subtasks/checklists, comments, activity log, analytics, recurring task generation, dependency enforcement, backward-compatible endpoints for mobile
- **Admin Portal** (Kanban + List + Analytics): 6-column Kanban board, task creation modal with subtasks/dependencies/recurring config, detail panel with full workflow controls, filters (search/priority/category/assignee), analytics dashboard with completion rates and team performance
- **Mobile App** (tasks.tsx): Rewritten with status workflow, task detail modal with accept/start/submit actions, subtask toggle, comments, activity log, stats cards
- Testing: 18/18 backend + 21/21 frontend tests passed (iteration_117). Fixed analytics crash with legacy data.

### Completed: Quick Search & Admin Portal Enhancements (Apr 5, 2026)
- **Ctrl+K Command Palette**: 52 modules with category badges, keyboard nav (Arrow/Enter/Escape), topbar button, overlay with backdrop blur
- **Team Assignment Search**: Filters employees by name, ID, department, role, or branch in real-time
- **SOP Management Search**: Filters SOPs by code, title, or department
- **admin-masters.js Refactoring**: Split 3237-line file into 5 modules (admin-masters 1519, admin-sop 422, admin-rbac 386, admin-tickets 496, admin-incentives 416)
- Testing: 21/21 frontend tests passed (iteration_116)

### Completed: Export CSV + RBAC Fix + Mobile Task Permissions (Apr 6, 2026)
- **Export CSV — Task Management**: Added "Export CSV" button to admin portal Task Management header. Exports all filtered tasks with 18 columns (ID, title, status, priority, category, assignee, due date, subtasks, comments, timestamps, etc.)
- **Export CSV — CRM**: Added "Export Leads" button on CRM Leads tab (15 columns) and "Export Contacts" button on CRM Contacts tab (12 columns). Buttons conditionally appear only on their respective tabs.
- **RBAC Save Fix**: Fixed critical bug where `saveRBAC()` in `admin-rbac.js` had hardcoded `allModules` and `allActions` arrays missing `crm` module and `export`/`assign` actions. Saving permissions was silently dropping these. Now includes all 17 modules and 7 actions.
- **Mobile Task Create — RBAC Gating**: Create Task button on mobile `tasks.tsx` now checks RBAC `task_management.add` permission via `/user-rbac/{employee_id}` API. Button hidden for users without 'add' permission.
- **Mobile Task Create — Missing Styles**: Added 11 missing StyleSheet entries (createBtn, formGroup, formLabel, formInput, pickerWrap, chip, chipActive, chipTxt, chipTxtActive, submitBtn, submitBtnTxt) that were injected in previous session but never defined.
- Testing: 14/14 features verified (iteration_120)

### Completed: Bulk Task Assignment (Apr 6, 2026)
- **Backend endpoint** `POST /api/tasks/bulk-assign`: Accepts template_id or manual task details + list of employee_ids. Creates individual task copies for each employee with unique task_id, sends notifications, logs "Bulk assigned" in activity. Validates empty employees, missing title/template.
- **Admin Portal modal**: "Bulk Assign" button on Task Management page opens full-featured modal with template selector (auto-fills title/description), manual fields (title, due date, priority, category, description), employee multi-select (search, branch/department filters, Select All/Clear), dynamic count display, and submit button.
- Testing: 9/9 backend + 18/18 frontend verified (iteration_121)

### Completed: Reports & Analytics Dashboard (Apr 6, 2026)
- **Backend API** `GET /api/analytics/dashboard`: Aggregates data from 7+ collections (users, branches, forms, tasks, tickets, crm_leads, crm_contacts). Returns overview metrics, task analytics (status/priority/category distribution, overdue, completion rate, top 10 assignees), CRM pipeline (stage funnel, source breakdown, pipeline value, conversion rate), ticket summary, and branch rankings sorted by composite score (60% task rate + 40% CRM win rate). Supports `branch_id` query filter.
- **Admin Portal page** (`analytics-dashboard.js`): Rich dashboard with 6 overview stat cards, task status/priority bars, CRM pipeline value cards + stage funnel, branch ranking table with medal indicators + progress bars, top performers with avatar initials, task category grid, and helpdesk summary with SVG resolution rate gauge.
- **Navigation**: Added sidebar entry "Analytics Dashboard" (purple) and registered in portal routing.
- Testing: 13/13 backend + 19/19 frontend verified (iteration_122)

### Completed: Drill-Down Analytics (Apr 6, 2026)
- **Branch Drill-Down**: Click any branch row in rankings to open a slide-in panel showing task status distribution, CRM leads by stage with recent leads, recent tasks list, and employee task stats table (all employees in that branch with task metrics). Employees in the table are clickable for nested drill-down.
- **Employee Drill-Down**: Click any performer card or employee row to see avatar/initials, 4 stat cards (total tasks, completion %, acceptance %, overdue), avg completion time, status/priority breakdown, and visual task timeline with dot indicators and task cards showing assigners, dates, priorities.
- **Backend endpoints**: `GET /api/analytics/branch/{branch_id}` and `GET /api/analytics/employee/{employee_id}` with full aggregation.
- **UX**: Animated slide-in panel from right, close via X or click outside, smooth transitions.
- Testing: 14/14 backend + 30/30 frontend verified (iteration_123)

### Completed: Mobile Analytics Dashboard (Apr 6, 2026)
- **Mobile Analytics Screen** (`analytics.tsx`): Full rewrite replacing "Coming Soon" placeholder with a working analytics dashboard. Shows 6 overview stat cards (Employees, Branches, Tasks, Tickets, CRM Leads, Forms), Task Analytics (status/priority bars, completion rate, overdue count), CRM Pipeline (stage funnel, conversion rate, pipeline value), Branch Rankings (composite score, clickable rows for drill-down), Top Performers (clickable cards for drill-down), and Helpdesk summary (total/open/resolved with resolution rate bar).
- **Branch Drill-Down Modal**: Opens on branch row click showing task status distribution, CRM leads by stage, recent tasks, and team performance table with per-employee task stats. Employees are clickable for nested drill-down.
- **Employee Drill-Down Modal**: Opens on performer/employee click showing 4 stat cards (total, completion %, acceptance %, overdue), avg completion time, status/priority breakdown, and recent task timeline.
- **Home Screen Update**: Removed `comingSoon: true` and `route: null` from Reports & Analytics module card. Now routes to `/(tabs)/analytics` and is visible to HR, SuperAdmin, COO, Chairman, MD, HOD, Director, Cluster Director, Zonal Director roles.
- **API Service**: Added `analyticsAPI` (getDashboard, getBranchDrilldown, getEmployeeDrilldown) to `api.ts`.
- Files: `frontend/app/(tabs)/analytics.tsx`, `frontend/app/(tabs)/index.tsx`, `frontend/services/api.ts`
- Testing: 100% backend (17/17), 100% frontend (30/30) verified (iteration_124)

### Completed: Alert Scheduler - Overdue Tasks & SLA Breach Notifications (Apr 6, 2026)
- **Alert Scheduler Backend** (`routes/alert_scheduler.py`): Automated background job running every 2 hours (7AM-10PM UAE) with 3-level escalation for overdue tasks:
  - Level 1: Notify assignee (every 24h)
  - Level 2: Escalate to assigner after 3+ days overdue (every 48h)
  - Level 3: Escalate to HR/SuperAdmin/COO after 7+ days (every 72h)
  - SLA breach detection: Checks open tickets against SLA config and notifies assigned agent
- **API Endpoints**: `/api/alerts/summary`, `/api/alerts/status`, `/api/alerts/run-now`, `/api/alerts/toggle`
- **Mobile Active Alerts Banner**: Orange warning banner at top of analytics screen showing overdue task count and SLA breach count when alerts are active
- Files: `backend/routes/alert_scheduler.py`, `backend/server.py`, `frontend/app/(tabs)/analytics.tsx`, `frontend/services/api.ts`
- Testing: 100% backend (15/15), 100% frontend (22/22) verified (iteration_125)

### Completed: 7 Bug Fixes & Features (Apr 6, 2026)
1. **Task Management for User 110** — Already fixed in codebase (roles: ['all'], no comingSoon flag). User's production build was stale.
2. **Employee Drill-Down → Profile Deep Link** — Added "View Full Profile" button in employee drill-down modal that navigates to `/hr/user-detail?id={employee_id}`.
3. **CRM Dates DD/MM/YYYY** — All dates across mobile CRM and admin portal CRM now display as DD/MM/YYYY (follow-ups, activity dates, purchase dates, CSV exports).
4. **CRM Phone with Country Code** — Phone fields default to +971 prefix (UAE), labels show "(+971)", placeholders show "+971501234567", auto-prefix on save.
5. **CRM Field Validations** — Name fields (leads/contacts): text-only regex (rejects numbers). Estimated value: numbers-only validation. Both backend (400 errors) and frontend.
6. **Alert Config Admin UI** — New admin portal page with: escalation threshold settings (3 levels), schedule settings (interval, active hours), SLA toggle, role selection, enable/disable scheduler, manual run, and last run info.
7. **Analytics PDF Export** — New endpoint `/api/analytics/export-pdf` generates a branded Nishka One PDF report with overview, task analytics, CRM pipeline, helpdesk summary, and branch rankings.
- Files: `crm.py`, `analytics_pdf.py`, `alert_scheduler.py`, `crm.tsx`, `analytics.tsx`, `index.tsx`, `api.ts`, `crm-admin.js`, `alert-config.js`, `portal.html`
- Testing: 100% backend (18/18), 100% frontend verified (iteration_126)

### Pending Tasks
- P1: WhatsApp integration (requires 3rd party API provider)
- P1: SMS integration (requires provider)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB DDMMYYYY, force change on first login)

### Key Files
- `/app/backend/routes/tasks.py` — Advanced Task Management API
- `/app/backend/static/js/task-management.js` — Admin Portal Task Management (Kanban/List/Analytics)
- `/app/frontend/app/(tabs)/tasks.tsx` — Mobile Task Management screen
- `/app/backend/routes/permissions.py` — RBAC + Module permissions + sync logic
- `/app/backend/routes/hr_scheduler.py` — Daily HR notification scheduler
- `/app/backend/static/js/hr-scheduler.js` — Admin portal HR Scheduler UI
- `/app/backend/routes/notification_center.py` — Channel credentials, events, templates
- `/app/backend/routes/email_service.py` — Email sending via SMTP
- `/app/backend/routes/users.py` — User CRUD
- `/app/backend/static/portal.html` — Admin portal navigation + script tags
- `/app/backend/static/js/admin-masters.js` — Core admin functions (1519 lines)
- `/app/backend/static/js/admin-sop.js` — SOP Management module
- `/app/backend/static/js/admin-rbac.js` — RBAC & Module Permissions
- `/app/backend/static/js/admin-tickets.js` — Ticket management functions
- `/app/backend/static/js/admin-incentives.js` — Incentive settings
- `/app/backend/static/js/employees.js` — Employee management UI
- `/app/frontend/app/(tabs)/_layout.tsx` — Tab layout with module permission filtering
- `/app/frontend/app/(tabs)/hr.tsx` — Admin tab with RBAC-gated action tiles
- `/app/frontend/app/admin/roles-permissions.tsx` — Roles & Permissions page

### DB Collections
- `rbac_permissions` — Role-based CRUD permissions
- `module_permissions` — Role-based tab visibility (auto-synced from RBAC)
- `employee_module_overrides` — Per-employee permission overrides
- `hr_scheduler_log` — Scheduler run history
- `notification_event_config` — Event x channel enable/disable matrix
- `notification_templates` — Message templates per event per channel
