# Nishka One — Product Requirements Document

## Original Problem Statement
Multi-level employee performance management system for Nishka Jewellery (UAE). Features: complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, employee profile management, attendance/leave workflows, payroll processing, CRM, Notification Center, Walk-In Analytics tracker, and a Sales Dashboard with Excel upload and profit analytics.

## Architecture
- **Backend**: FastAPI + MongoDB (async motor)
- **Frontend**: React Native Expo (mobile/web)
- **Admin Portal**: Vanilla JS served from FastAPI static files
- **Database**: MongoDB Atlas (via MONGO_URL)

## Key Business Rules — Profit Calculation
### Gold Jewellery (GJW, GCGB)
- **Gold Gross Profit = Making Profit + Stone Profit** (metal margin EXCLUDED)
- Making Profit = Collected Making - Making Cost
- Stone Profit = Stone Collected - Stone Cost

### Studded Jewellery
- **DJW (Diamond)**: Profit = raw Profit column (Making Profit NOT reliable). Key metric: Diamond Disc % = Diamond Discount / Diamond Charge
- **PRJW (Precious Stone)**: Profit = raw Profit (Net - Cost). Disc % = Net Disc %
- **UDJW (Uncut Diamond)**: Profit = raw Profit (Net - Cost). Disc % = Net Disc %
- **PTJW (Platinum)**: Profit = raw Profit (Net - Cost). Disc % = Net Disc %

## Recent Changes
- 2026-04-22: Walk-In Entry page simplified — Employee Stats + Hourly Groups moved out of Entry tab and into the Daily tab (backend `/walk-ins/analytics/daily` extended with `employees` + `hourly_groups` fields).

## Completed Features
- [x] Sales Dashboard V2 with flexible date filtering (Custom/Month/Year)
- [x] Drill-down: Purity → Products → Categories (3 levels)
- [x] Gross Profit Breakdown modal with purity tables
- [x] PDF/Excel export (no RBAC gating)
- [x] Excel upload with article type detection + Fix-All bulk operation
- [x] Gold profit calculation (Making + Stone, no metal margin)
- [x] Studded profit with per-article discount logic (Dm/Net)
- [x] Role-based access control with module permissions
- [x] Walk-In Tracker
- [x] Attendance/Leave workflows
- [x] Payroll processing
- [x] BioTime 9.5 integration
- [x] Expo Push Notifications
- [x] Admin Portal (vanilla JS)

## Backlog
- 🔴 P1: WhatsApp/SMS Notifications (pending Meta Cloud API keys)
- 🟡 P2: Gemstone Charge & Discount Type parsing for Excel upload
- 🟡 P2: Scheme Management Module
- 🟢 P3: Custom Workflow Builder
- 🟢 P3: Production Password Policy (DOB DDMMYYYY, force change on first login)
- 🟢 P3: Historical BioTime backfill (30 days)
- 🟢 P4: Level 4 drill-down (Category → Individual Invoices)
- 🟢 P4: Walk-In Admin Portal page

## Key Files
- `/app/backend/routes/sales_dashboard.py` — Dashboard API, profit calculations, exports
- `/app/backend/routes/excel_upload.py` — Excel parsing, fix-all endpoint
- `/app/frontend/app/(tabs)/sales.tsx` — Sales dashboard UI, breakdown modal, PurityTable
- `/app/backend/static/js/sales-analysis.js` — Admin portal JS

## Test Credentials
- SuperAdmin: `superadmin` / `1`
- COO: `006` / `1`
- Employee Logger: `014` / `1`
- Director: `043` / `1`
