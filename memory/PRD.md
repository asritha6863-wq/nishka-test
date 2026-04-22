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
- 2026-04-22: **Risk Heatmap — Permission Churn** — new endpoint `GET /api/permission-audits/churn-heatmap?months={N}` analyzes all archived audits in a rolling window, walks consecutive pairs, counts `(role × module)` access changes, and returns a full matrix + top 5 volatile combinations. Dashboard card (🔥 amber border) renders: "Top 5 Volatile Combos" yellow banner with `ROLE × MODULE — Nx` pills, full scrollable heat-grid (ROLE sticky-left, modules as columns), 4-step color scale (0 / Low-yellow / Med-orange / High-red), window selector (3/6/12/24 months). Verified with 4 archived audits → correctly detected `DIRECTOR × crm: 1 change` from the earlier Sameer test.
- 2026-04-22: **Month-over-Month Diff view** — permissions_snapshot per audit + diff endpoint + modal.
- 2026-04-22: **Audit Snapshot Archive** — Emergent Object Storage upload, download endpoint, dashboard PDF link.
- 2026-04-22: **Escalation Rule** — default escalator + per-role overrides, zero-touch compliance safety net.
- 2026-04-22: **Auto-Reminder Rule** — configurable day markers + background scan.
- 2026-04-22: **Audit Sign-Off Dashboard** — admin listing with 4 stat cards, search, filters, and Remind button on pending rows.
- 2026-04-22: **Compliance Sign-Off for audits** — unique audit ref + signoff token + branded public sign-off page + email CTA + audit trail.
- 2026-04-22: **Scheduled Monthly Permission Audit** — backend scheduler + PDF gen + email delivery (firing 1st of each month at 08:00 UAE starting 1 May).
- 2026-04-22: **Role vs Override — Bulk Audit Export added** (client-side, on-demand).
- 2026-04-22: **Role vs Override — CSV + PDF export added** (single employee).
- 2026-04-22: **NEW — "Role vs Override" diff tab in Permission Center**. Pick any employee to see exactly which permissions are inherited from their role, added by override, removed by override, or partially overridden. Features a summary card, per-module search, and traffic-light status pills.
- 2026-04-22: **Permission Center UI consistency fix**. Role Permissions matrix now renders sub-module rows (e.g. `HR & Team → Employee Directory / Departments / Create Employee / Forms Management`, `SOP → SOP Library / Daily SOP Checklist / Generate SOP`, `Helpdesk → My Tickets / Pending Approval / IT Queue / All Tickets`, `Task Management → My Tasks / Assign / All`, `Reports → Store Ranking / Consolidated / HR Completed / Task Compliance`, `Appraisals → Self / Manager / Director`), mirroring Employee Overrides tab.
- 2026-04-22: **CRITICAL BUG FIX — Role casing mismatch wiping permissions**. `users.role` was stored as uppercase (e.g. `DIRECTOR`) while `rbac_permissions`/`DEFAULT_RBAC_PERMISSIONS` use lowercase keys (`director`), causing role-level permissions to silently return empty for 12 users (Directors, COOs, Chairman, etc.). Fixed in 3 lookup sites (`routes/permissions.py::get_user_rbac`, `helpers/permissions.py::verify_permission` + `get_user_permissions`) to `.lower()` role before querying. Also migrated 12 user docs to lowercase role. PUT `/user-rbac/{eid}` now prunes override entries that match role defaults. Cleaned up 13 polluted override docs; removed 6 all-empty overrides.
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
