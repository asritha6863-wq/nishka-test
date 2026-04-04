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

### Recent Features (Apr 4, 2026)
- **Bug Fix: Dashboard 'undefined' Total Users** — Removed strict Pydantic response_model from GET /users, added defensive Array.isArray() checks in frontend JS
- **Bug Fix: Employee Management 'users.forEach is not a function'** — Added HTTP status checking and error handling for API responses
- **Mobile Tab Visibility from Module Permissions** — Updated _layout.tsx to fetch /my-modules/{employee_id} and dynamically show/hide tabs based on admin-configured module permissions
- **HR Notification Scheduler** — Background cron job checking employee DOB/joining dates daily at 8:00 AM UAE, auto-sending birthday/anniversary emails via configured SMTP. Admin UI with status, preview, dry run, toggle, and run history.

### Previous Features (Apr 3, 2026)
- **Live SMTP Email**: Configured Microsoft 365 SMTP (nishkaone@nishkajewellery.com)
- **3 New HR Event Types**: Birthday Wishes, Work Anniversary Wishes, Joining Anniversary Wishes
- **45 Pre-built Notification Templates**: All 15 events x 3 channels with HTML email templates
- **Real-time Notification Badges**: Global unread count with 30s polling + Zustand store
- **Notification Center**: 4-tab management (Credentials, Enable/Disable, Templates, Log)
- **Performance Reports**: Monthly AI-powered reports (Generate, Settings, History)

### Key API Endpoints
- HR Scheduler: `/api/hr-scheduler/status`, `/api/hr-scheduler/preview-today`, `/api/hr-scheduler/run-now`, `/api/hr-scheduler/toggle`, `/api/hr-scheduler/log`
- Notification Config: `/api/notification-config/channels`, `/api/notification-config/events`, `/api/notification-config/templates`, `/api/notification-config/log`
- Reports: `/api/reports/generate`, `/api/reports/settings`, `/api/reports/history`
- Email: `/api/email/config`, `/api/email/send-test`, `/api/email/log`
- Sales: `/api/excel-upload/*`, `/api/sales-dashboard/*`
- SOPs: `/api/sops/*`, `/api/sops/ai-generate-from-text`
- Auth: `/api/auth/*`
- Payroll: `/api/payroll/*`
- Module Permissions: `/api/module-permissions`, `/api/my-modules/{employee_id}`

### Pending Tasks
- P1: WhatsApp integration (requires 3rd party API provider selection)
- P1: SMS integration (requires provider selection - Twilio/MSG91/TextLocal)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard (store ranking, consolidated)
- P3: Production Password Policy (DOB DDMMYYYY, force change on first login)
- P4: Consolidate Product Categories into Masters
- P4: Refactor admin-masters.js (3000+ lines, needs splitting)

### Key Files
- `/app/backend/routes/hr_scheduler.py` — Daily HR notification scheduler with background loop
- `/app/backend/static/js/hr-scheduler.js` — Admin portal HR Scheduler UI
- `/app/backend/routes/notification_center.py` — Channel credentials, event matrix, templates, log
- `/app/backend/routes/email_service.py` — Email sending via SMTP
- `/app/backend/routes/users.py` — User CRUD (fixed response_model)
- `/app/backend/routes/permissions.py` — RBAC + Module permissions + my-modules endpoint
- `/app/backend/static/portal.html` — Admin portal navigation
- `/app/backend/static/js/employees.js` — Employee management UI (fixed array check)
- `/app/frontend/app/(tabs)/_layout.tsx` — Tab layout with module permission filtering + notification badge
- `/app/frontend/app/(tabs)/index.tsx` — Dashboard with bell icon badge
- `/app/backend/server.py` — Route registration + scheduler startup

### DB Collections
- `hr_scheduler_log` — Scheduler run history
- `notification_event_config` — Event x channel enable/disable matrix (incl. 3 HR events)
- `notification_templates` — Message templates per event per channel
- `notification_channels` — Email/WhatsApp/SMS credentials
- `notification_log` — Send history
- `email_config` — Email SMTP config
- `report_settings` — Schedule, recipients, content preferences
- `report_history` — Generated report archive
- `module_permissions` — Role-based module visibility matrix
- `employee_module_overrides` — Per-employee permission overrides
