# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system "Nishka One" for Nishka Jewellery (UAE). Complex form creation, assessment workflows, role-based dashboards, module permissions, ticket routing, employee profiles, attendance/leave, payroll module, JewelStep ERP Sales Analysis integration, and role-based sales performance dashboards.

### Architecture
- **Backend**: FastAPI + MongoDB (Motor async)
- **Frontend**: Expo React Native (Web + Mobile) + Admin Portal (Modular JS)
- **Deployment**: Render.com (nishka-backend) + MongoDB Atlas

### Core Modules Implemented
1. Employee Management + Profile Approvals + Team Assignment
2. Form Management + Score Dashboard
3. Ticketing System (categories, routing, SLA, visibility, priority)
4. RBAC + Module Permissions + User Permission Control
5. SOP Management + Incentive Settings
6. Database Backup & Restore
7. Attendance & Leave Management (Shifts, Weekly Off, Holiday, Roster, Accrual)
8. Payroll Module (Complete: HR > Finance > COO workflow, Analytics, Reminders)
9. Incentive Auto-Calculator (Manual Entry)
10. JewelStep ERP Integration Config
11. Sales Entries CRUD (per employee/branch/month)
12. **Sales Analysis v2 — Persistent Monthly Data** (Apr 3, 2026)
13. **Monthly Trends Chart** (Apr 3, 2026)
14. **Sales Dashboard — Role-based Performance** (Apr 3, 2026)
15. **Sales Target Management** (Branch + Employee monthly targets) (Apr 3, 2026)
16. **Sales Visibility Settings** (Per-role configurable permissions) (Apr 3, 2026)

### Sales Analysis v2 (Completed)
- Persistent monthly data storage in `sales_invoices` collection
- Invoice deduplication by invoice_no
- Date range calendar filter, branch filter, 3 view modes
- Summary cards: Total Sales, Gross Weight, Turnover (Net), Profitability, Bills
- Monthly Trends Chart (Chart.js line chart with per-branch breakdowns)
- Upload History tracking

### Sales Dashboard (Completed)
- **Performance View**: Salesperson rankings with Rank, Sales, Target, Achievement %, Profit, Incentive
- **Branch Summary Cards**: Per-branch achievement %, sales vs target, profit, team count, total incentive
- **Target Management**: Set monthly AED targets per branch and per employee
- **Incentive Auto-Calculation**: Uses existing incentive slab settings (0-60%, 60-80%, 80-100%, 100%+)
- **Visibility Settings**: Admin-configurable per-role permissions (own_sales, own_target, own_incentive, own_ranking, team_sales, branch_sales, all_branches)

### Key API Endpoints
- `POST /api/excel-upload/upload` — Parse & save Excel to DB
- `GET /api/excel-upload/sales-data` — Query aggregated sales
- `GET /api/excel-upload/monthly-trends` — Monthly trend data for charts
- `GET /api/sales-dashboard/performance` — Role-based performance with incentives
- `POST/GET /api/sales-dashboard/targets/branch` — Branch target CRUD
- `POST/GET /api/sales-dashboard/targets/employee` — Employee target CRUD
- `GET/PUT /api/sales-dashboard/visibility` — Visibility settings

### Pending Tasks
- P2: AI SOP Generator (requires OpenAI integration)
- P2: Email & WhatsApp Notifications
- P2: Mobile App Sales Dashboard (Expo frontend - employee/manager personalized views)
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard (store ranking, consolidated)
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Consolidate Product Categories into Masters

### Key Files
- `/app/backend/routes/excel_upload.py` — Sales upload, query, trends, dedup
- `/app/backend/routes/sales_dashboard.py` — Performance API, targets, visibility
- `/app/backend/static/js/sales-analysis.js` — Analysis UI + Monthly Trends chart
- `/app/backend/static/js/sales-dashboard.js` — Dashboard UI + Target management
- `/app/backend/static/portal.html` — Admin portal navigation
- `/app/backend/server.py` — Route registration
- `/app/backend/requirements.txt` — Production-clean (54 packages)
