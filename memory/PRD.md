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

### Recent Features (Apr 3, 2026)
- **Live SMTP Email**: Configured Microsoft 365 SMTP (nishkaone@nishkajewellery.com) — emails now send live
- **3 New HR Event Types**: Birthday Wishes, Work Anniversary Wishes, Joining Anniversary Wishes
- **45 Pre-built Notification Templates**: All 15 events x 3 channels (Email/WhatsApp/SMS) with professional HTML email templates, WhatsApp messages, and SMS texts using {{variable}} placeholders
- **Seed Templates Endpoint**: POST /api/notification-config/templates/seed-defaults with "Reset to Defaults" button in admin portal
- **Real-time Notification Badges**: Global unread notification count displayed on Home tab and bell icon
  - Zustand store (`notificationStore.ts`) manages unread count globally
  - 30-second background polling + visibility change refresh
  - Badge on Home tab in bottom tab bar (red dot with count)
  - Badge on bell icon in dashboard header
  - Count decreases when notifications are marked as read
  - Fixed duplicate route bug: consolidated GET/POST notification routes, unified `recipient_employee_id` / `recipient_id` field query via `$or`
- **Notification Center**: JewelStep-style 4-tab notification management
  - Credentials: SMS, WhatsApp, Email channel configuration with test message functionality
  - Enable/Disable: 12 event types × 3 channels matrix (Reports, Payroll, HR, Performance, Helpdesk, Sales, System)
  - Templates: Per-event per-channel message templates with {{variable}} placeholders
  - Log: Unified notification send history
- **Performance Reports**: Monthly AI-powered report generation
  - Generate: Month/year selector, preview & send
  - Settings: Schedule, recipients, AI summary toggle, content toggles
  - History: Past report tracking
- **Email Service**: Microsoft SMTP backend ready (awaiting user credentials for nishkaone@nishkajewellery.com)

### Key API Endpoints
- Notification Config: `/api/notification-config/channels`, `/api/notification-config/events`, `/api/notification-config/templates`, `/api/notification-config/log`
- Reports: `/api/reports/generate`, `/api/reports/settings`, `/api/reports/history`
- Email: `/api/email/config`, `/api/email/send-test`, `/api/email/log`
- Sales: `/api/excel-upload/*`, `/api/sales-dashboard/*`
- SOPs: `/api/sops/*`, `/api/sops/ai-generate-from-text`
- Auth: `/api/auth/*`
- Payroll: `/api/payroll/*`

### Pending Tasks
- ~~P1: Connect real Microsoft SMTP credentials~~ **DONE (Apr 3, 2026)** — Live SMTP configured and verified
- P1: WhatsApp integration (requires 3rd party API provider selection)
- P1: SMS integration (requires provider selection - Twilio/MSG91/TextLocal)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard (store ranking, consolidated)
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Consolidate Product Categories into Masters
- P4: Refactor admin-masters.js (3000+ lines, needs splitting)

### Key Files
- `/app/backend/routes/notification_center.py` — Channel credentials, event matrix, templates, log
- `/app/backend/routes/email_service.py` — Email sending via SMTP
- `/app/backend/routes/performance_reports.py` — Report generation with AI summary
- `/app/backend/routes/notifications.py` — User notification CRUD + SLA check + badge count
- `/app/frontend/store/notificationStore.ts` — Global unread notification count (Zustand)
- `/app/frontend/app/(tabs)/_layout.tsx` — Tab layout with notification badge + polling
- `/app/frontend/app/(tabs)/index.tsx` — Dashboard with bell icon badge
- `/app/frontend/app/notifications.tsx` — Notification list page
- `/app/backend/static/js/notification-center.js` — Notification Center UI (4 tabs)
- `/app/backend/static/js/performance-reports.js` — Performance Reports UI (3 tabs)
- `/app/backend/routes/excel_upload.py` — Sales upload, query, trends
- `/app/backend/routes/sales_dashboard.py` — Performance API, targets, visibility
- `/app/backend/routes/sops.py` — SOP CRUD + AI generation
- `/app/backend/static/js/sales-analysis.js` — Analysis UI + Trends chart
- `/app/backend/static/js/sales-dashboard.js` — Dashboard UI + Target management
- `/app/backend/static/portal.html` — Admin portal navigation
- `/app/backend/server.py` — Route registration

### DB Collections (Notification/Reports)
- `notification_channels` — Email/WhatsApp/SMS credentials
- `notification_event_config` — Event × channel enable/disable matrix
- `notification_templates` — Message templates per event per channel
- `notification_log` — Send history
- `email_config` — Email SMTP config (synced from notification_channels)
- `report_settings` — Schedule, recipients, content preferences
- `report_history` — Generated report archive
