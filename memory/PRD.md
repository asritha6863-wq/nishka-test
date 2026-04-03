# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, and dynamic master settings.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile)
- **Admin Portal**: Modular JS architecture (core portal.html + 7 JS modules)
- **DB Sync**: `build.sh` exports preview DB to `production_sync_data.json`, server auto-populates email from work_email on startup

### Core Modules Implemented
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA, visibility settings, priority filter)
4. Role-Based Access Control (RBAC) + Module Permissions — synced between admin portal and mobile
5. SOP Management + Incentive Settings
6. Database Backup & Restore
7. Attendance & Leave Management
8. Shift Master + Weekly Off Rules + Leave Accrual Rules
9. Holiday Master + Roster Management
10. Monthly Leave Accrual Auto-Run
11. Payroll Module (Complete)
12. Payroll Reminders & Escalation
13. Payroll Analytics Dashboard (Chart.js)
14. Ticket Visibility Settings (Admin UI)
15. Phone & Email validation across all endpoints
16. RBAC Sync — Admin portal permissions enforced on mobile
17. **Incentive Auto-Calculator** (Phase 1 — Manual Entry) ✅ NEW
18. **JewelStep ERP Integration Config** ✅ NEW
19. **Sales Entries CRUD** (per employee/branch/month) ✅ NEW
20. **Sales Analysis - Excel Upload** (JewelStep Gold/Diamond Excel parsing & analytics) ✅ NEW

### Incentive Calculator Features (P1 - Completed Apr 3, 2026)
- 6 sales categories: Gold, Diamond, Uncut, Precious, Platinum, Silver
- Fields per category: No. of Bills, Gross Weight (gm), Net Weight (gm), Total Amount (AED), Making Charge, Gross Profit
- Auto-computed totals row
- Target achievement % badge (real-time)
- Slab-based incentive calculation using existing incentive_settings engine
- Save/Load/Update/Delete sales entries
- Quick Calculate (no-save simulation) + Save & Calculate
- Recent saved entries table with Load/Calc/Delete actions
- Backend: `/api/sales-entries` CRUD + `/api/sales-entries/quick-calculate` + `/api/sales-entries/{id}/calculate`

### ERP Integration Features (Config Ready - Apr 3, 2026)
- JewelStep ERP connection config page (Base URL, Auth Method, API Token/JWT)
- Test Connection functionality
- Sync log tracking
- Backend: `/api/erp/config` CRUD + `/api/erp/test-connection` + `/api/erp/sync-log`
- Auth: Supports API Token (`X-API-Token` header) and JWT (two-step signIn flow)
- Base URL: `https://apinishka.jewelstep.com`
- Token "NISHKA ONE" already created by user in JewelStep

### Bug Fixes (Apr 3, 2026)
- Admin portal JSON parsing crash: Added HTTP status checks before `.json()` calls in `renderModulePermissions` and `renderTicketDashboard`
- Global exception handler: All unhandled backend errors now return JSON instead of plain text "Internal Server Error"

### Pending Tasks
- P2: AI SOP Generator (requires OpenAI integration)
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Consolidate Product Categories into Masters

### Sales Analysis - Excel Upload Features (Completed Apr 3, 2026)
- Upload JewelStep Gold and Diamond/Stone Excel exports
- Auto-detect file type (Gold vs Diamond/Stone) based on column headers
- Parse data per Sales Person with invoice deduplication (bill count = unique Sales Invoices only)
- Article type classification: GJW (Gold Jewellery), GCGB (Coins/Bars), DJW (Diamond), UDJW (Uncut), PRJW (Precious)
- Incentive eligibility: GJW/DJW/UDJW/PRJW = YES, GCGB = NO
- Purity breakdown: 14K, 18K, 22K, 24K with "All" filter option
- Store totals view: sum all employees = total store sales per category
- Summary cards: Total Store Sales, Incentive-Eligible Sales, Total Profit, Total Bills
- Branch filter, Purity filter, View toggle (Salesperson / Store Totals)
- Upload history tracking
- Backend: `/api/excel-upload/parse`, `/api/excel-upload/save-parsed`, `/api/excel-upload/history`
- Frontend: `/api/portal-assets/sales-analysis.js`

### Key Files
- `/app/backend/routes/excel_upload.py` - Excel parsing, save, history
- `/app/backend/static/js/sales-analysis.js` - Sales Analysis UI
- `/app/backend/routes/sales_entries.py` - Sales entry CRUD + incentive calculation
- `/app/backend/routes/erp_integration.py` - JewelStep ERP config + test connection
- `/app/backend/routes/incentive_settings.py` - Incentive slab settings + calculation engine
- `/app/backend/static/js/incentive-calculator.js` - Calculator UI + ERP config UI
- `/app/backend/static/portal.html` - Admin portal navigation + routing
- `/app/backend/server.py` - Route registration + global error handler
