# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, dynamic master settings, complete payroll module, JewelStep ERP Sales Analysis integration, and persistent monthly sales data accumulation.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile)
- **Admin Portal**: Modular JS architecture (core portal.html + JS modules)
- **DB Sync**: `build.sh` exports preview DB to `production_sync_data.json`, server auto-populates email from work_email on startup
- **Deployment**: Render.com (nishka-backend) + MongoDB Atlas

### Core Modules Implemented
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA, visibility settings, priority filter)
4. Role-Based Access Control (RBAC) + Module Permissions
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
16. RBAC Sync
17. Incentive Auto-Calculator (Phase 1 — Manual Entry)
18. JewelStep ERP Integration Config
19. Sales Entries CRUD (per employee/branch/month)
20. **Sales Analysis v2 — Persistent Monthly Data** (NEW Apr 3, 2026)

### Sales Analysis v2 Features (Completed Apr 3, 2026)
- **Persistent Monthly Data Storage**: Upload JewelStep Excel exports, data saved to `sales_invoices` collection at row level
- **Invoice Deduplication**: Re-uploading same data = 0 new rows inserted (dedup by invoice_no)
- **Date Range Calendar Filter**: From/To date picker to query sales by any period
- **Branch Filter**: Filter by specific branch or view all branches
- **Three View Modes**:
  - **Overview**: Store performance cards by branch + salesperson rankings table
  - **Branch Comparison**: Table with per-branch Bills, Salespeople, Gross Wt, Sales, Turnover, Making Charge, Profit, Margin %
  - **By Salesperson**: Detailed category breakdown (GJW, GCGB, DJW, UDJW, PRJW) per person
- **Summary Cards**: Total Sales, Gross Weight, Turnover (Net Amount), Profitability (with margin %), Total Bills
- **Upload History**: Tracks each upload with new rows inserted, duplicates skipped, date range, branches
- **Endpoints**:
  - `POST /api/excel-upload/upload` — Parse & save to DB (dedup)
  - `GET /api/excel-upload/sales-data?from_date=&to_date=&branch=` — Query aggregated data
  - `GET /api/excel-upload/date-range` — Min/max dates in DB
  - `GET /api/excel-upload/branches` — All branches
  - `GET /api/excel-upload/history` — Upload history
  - `POST /api/excel-upload/parse` — Legacy parse-only endpoint (no save)

### Render Deployment Fix (Apr 3, 2026)
- Cleaned `requirements.txt` from 139 to 54 packages (removed emergentintegrations, jq, litellm, dev tools)
- Made OpenAI import in sops.py safe with try/except
- Deployment requires: Root Directory=backend, Start Command=uvicorn server:app --host 0.0.0.0 --port $PORT
- Environment Variables: MONGO_URL (Atlas), DB_NAME

### Pending Tasks
- P2: AI SOP Generator (requires OpenAI integration)
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Consolidate Product Categories into Masters

### Key Files
- `/app/backend/routes/excel_upload.py` - Sales data upload, query, dedup, history
- `/app/backend/static/js/sales-analysis.js` - Sales Analysis UI with 3 views
- `/app/backend/routes/sales_entries.py` - Sales entry CRUD + incentive calculation
- `/app/backend/routes/erp_integration.py` - JewelStep ERP config
- `/app/backend/routes/incentive_settings.py` - Incentive slab settings
- `/app/backend/static/js/incentive-calculator.js` - Calculator UI
- `/app/backend/static/portal.html` - Admin portal navigation
- `/app/backend/server.py` - Route registration + global error handler
- `/app/backend/requirements.txt` - Production-clean dependencies (54 packages)
