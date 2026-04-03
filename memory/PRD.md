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

### Recent Features (Apr 3, 2026)
- **Render Deployment Fix**: Cleaned requirements.txt (139→54 packages)
- **Sales Analysis v2**: Persistent storage, deduplication, date range filter, 3 views, trends chart
- **Sales Dashboard**: Performance rankings, achievement %, incentive calculation, branch/employee targets
- **Sales Visibility Settings**: Admin-configurable per-role matrix
- **Mobile App Sales Tab**: Employee/Manager/Director/HOD role-specific views
- **AI SOP Generator**: GPT-5.2 powered, text-to-SOP with structured steps, save as draft/publish

### Key API Endpoints
- Sales: `/api/excel-upload/*`, `/api/sales-dashboard/*`
- SOPs: `/api/sops/*`, `/api/sops/ai-generate-from-text`, `/api/sops/ai-save`
- Auth: `/api/auth/*`
- Payroll: `/api/payroll/*`

### Pending Tasks
- P2: Email & WhatsApp Notifications (requires 3rd party integration)
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard (store ranking, consolidated)
- P3: Production Password Policy (DOB DDMMYYYY)
- P3: Scheme Management (when user's format is ready)
- P4: Consolidate Product Categories into Masters

### Key Files
- `/app/backend/routes/excel_upload.py` — Sales upload, query, trends, dedup
- `/app/backend/routes/sales_dashboard.py` — Performance API, targets, visibility
- `/app/backend/routes/sops.py` — SOP CRUD + AI generation (GPT-5.2)
- `/app/backend/static/js/sales-analysis.js` — Analysis UI + Trends chart
- `/app/backend/static/js/sales-dashboard.js` — Dashboard UI + Target management
- `/app/backend/static/js/admin-masters.js` — SOP Management + AI SOP Generator modal
- `/app/backend/static/portal.html` — Admin portal navigation
- `/app/frontend/app/(tabs)/sales.tsx` — Mobile Sales Dashboard
- `/app/frontend/app/(tabs)/_layout.tsx` — Tab layout (sales for all roles)
- `/app/backend/server.py` — Route registration
