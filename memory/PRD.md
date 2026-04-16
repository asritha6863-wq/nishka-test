# Nishka One - Product Requirements Document

## Original Problem Statement
Multi-level employee performance management system "Nishka One" for Nishka Jewellery (UAE). Features RBAC, sales analytics, CRM, attendance, payroll, walk-in tracking with AI insights, and automated notifications.

## Core Architecture
- **Backend**: FastAPI (Python) with MongoDB
- **Frontend**: React Native Expo (mobile + web)
- **Auth**: JWT-based with RBAC
- **LLM**: Emergent LLM Key (GPT-5.2 via emergentintegrations)

## Implemented Features

### Walk-In Analytics Module (Complete)
- **Live Walk-In Counter**: Calculator numpad, Sales/Scheme categories, auto-timestamp/branch
- **Compact Employee Entry View**: No-scroll layout for basic employees. Only Entry tab visible. No target/staff/leaderboard/hourly chart. Last 2 entries shown inline as compact chips. Undo limited to 1-minute window.
- **Daily Target Tracker**: Manager/Director sets daily groups target per branch, COO+ can set any branch. Progress bar with percentage on Entry view (managers+ only).
- **Logger Assignment**: Manager/Director assigns 1-3 daily loggers per branch.
- **Bill Linking**: Walk-in groups vs sales invoices comparison with gap detection
- **Rush Hour Alerts**: Tiered escalation + attendance staff count
- **Escalation Settings** (Apr 2026): Full backend + frontend for managing rush tiers, auto-escalation (rush persists → next tier), unattended walk-in SLA (groups unattended > X min → alert manager), RBAC-gated editing (superadmin/COO configurable). Settings tab in Walk-Ins for COO+.
- **Analytics**: Daily/Weekly/Monthly/Yearly, Branch comparison, Heatmap, AI Insights (GPT-5.2)
- **Hourly Groups Bar Chart**: Managers+ see bar chart of groups by hour (managers only)
- **Single Undo with 1-min limit**: Only undo entries within last 60 seconds, resets on new entry
- **Role-Based Tabs**: Employee=Entry, Manager=Entry+Daily+BillLink, Director=all analytics, Operational=everything
- **Permission Refinement**: Bulk Entry & Assign Logger restricted to branch Manager/Director only
- **Renamed "Purchase" to "Sales"** across all UI labels
- **Entry UI Sizing Adjustments** (Apr 2026): Enlarged numpad buttons (h52→62, font 26→30), reduced display number (font 48→36), compacted SALES/SCHEME buttons (padding 12→8, font 15→13)

### Phase 1 - Core Platform (Complete)
- RBAC, Permission Center, Employee profiles, Helpdesk, SOP, Forms, Sales dashboard, CRM, Attendance, Payroll, Notifications

## Key API Endpoints
- POST/DELETE `/api/walk-ins/live-entry` — Record/undo walk-in
- POST/GET/DELETE `/api/walk-ins/logger-assignment` — Manage daily loggers
- GET/POST `/api/walk-ins/target` — Get/set daily walk-in target
- GET `/api/walk-ins/shift-summary` — Today stats with hourly + target
- GET `/api/walk-ins/rush/status|settings|history`
- GET `/api/walk-ins/bill-linking/daily|range`
- GET `/api/walk-ins/analytics/*`

## Database Collections
- `walk_in_live_entries`, `walk_ins`, `walk_in_logger_assignments`, `walk_in_targets`, `rush_alerts`, `rush_alert_settings`

## Backlog
- P1: WhatsApp/SMS Notifications (pending API keys)
- P2: Scheme Management Module
- P3: Workflow Builder, Password Policy
- P3: Historical BioTime Backfill (one-time 30-day sync)
- P4: Level 4 drill-down (Category -> Individual Invoices)
- P4: Walk-In Admin Portal (web analytics dashboard)
- Refactor: Break walk-ins.tsx into smaller components

## Recent Changes (April 16, 2026)
- **FEATURE**: Fix Everything (Advanced Matching) — `POST /api/excel-upload/fix-all` endpoint re-scans ALL existing sales records and fixes article types, categories, purity values, missing numeric fields, and fingerprints in one pass. Optimized with `bulk_write` (0.4s for 1,448 records vs 5+ min before). Admin Portal button replaces old "Fix Article Types".
- **IMPROVEMENT**: PDF/Excel Export RBAC removed — Download buttons now visible to ALL users (no longer requires `sales_reports: ["export"]` permission). Backend check also removed.
- **IMPROVEMENT**: Purity Table Totals Row — TOTAL row added to gold purity table (sums Making Profit, Discount) and studded article table (sums Profit, Discount) in Gross Profit Breakdown modal.

## Recent Changes (April 15, 2026)
- **UI IMPROVEMENT**: Gross Profit Breakdown modal — karat-level data now displays in a clean **table format** with proper columns (Purity | Making Profit | Making % | Discount | Disc. %) instead of confusing flat list rows with separate "Discount" entries. Both Gold and Studded sections have their own purity tables. **Studded section** now also shows an **Article-level table** (Diamond Jewellery, Precious Stone, Uncut Diamond, Platinum Jewellery) with Profit, Making %, Discount, Disc. % per article type.
- **FEATURE**: Sales Report Export (PDF & Excel) — RBAC-gated download buttons in ALL breakdown modals. Controlled by `sales_reports: ["export"]` permission. Full KPI summary + purity breakdown tables + Studded Article Breakdown with Diamond Discount % and Net Discount % + **Branch-wise Performance** (Sales, Profit, Margin%, Gold Wt, Bills, Staff, Avg/Day) + **Top 3 Performers per Branch**. Backend: `POST /api/sales-dashboard/v2/export-report`. Uses reportlab (PDF) and openpyxl (Excel).

## Recent Changes (April 13, 2026)
- **BUG FIX**: Walk-In "new day" data not refreshing — All date initialization changed from UTC (`new Date().toISOString()`) to UAE timezone (UTC+4) via new `getUAEDate()`, `getUAEYear()`, `getUAEMonth()` utility functions in `constants.ts`
- **BUG FIX**: Added web visibility change listener to `walk-ins.tsx` — When browser tab regains focus (e.g., opening app next morning), dates auto-update and live/shift data re-fetches
- **BUG FIX**: Fixed Zustand infinite re-render loop — `useAuthStore` selectors now use `shallow` comparison from `zustand/shallow` to prevent new object references on every render
- **BUG FIX**: WalkInWidget on home screen now uses UAE dates and has visibility change listener for web
- **IMPROVEMENT**: All date displays changed to DD/MM/YYYY format across the entire app:
  - Walk-ins: date nav, analytics views (daily, weekly)
  - Attendance: index, my-leaves, team, holidays, approve, request-leave (input placeholders too)
  - Tickets: ticket detail datetime, activity timestamps
  - Forms: creation dates, due dates, submission dates
  - Tasks: due date labels
  - SOP report: date formatting
  - Added `isoToDisplayDate()`, `formatDateWithDay()` utilities to `utils/dateFormat.ts`
- **FIX**: Employee 014 RBAC override in Emergent preview synced with production — only `walk_ins: ["add"]` permission, all other modules cleared
- **VERIFIED**: Previous session fixes (Walk-Ins RBAC, Permission Center, Zustand selector, home tile visibility) confirmed working by user

## Recent Changes (April 13, 2026 - Earlier Session)
- **BUG FIX**: Employee default walk_ins permissions changed from `["view", "add"]` to `["add"]` only — employees no longer get analytics "view" permission
- **BUG FIX**: Added RBAC permission auto-refresh on app load in `authStore.ts` (no re-login needed)
- **IMPROVEMENT**: Unified Permission Center — both Role Permissions and Employee Overrides now show same 21 modules with all 8 actions
- **IMPROVEMENT**: Added 4 missing modules to Role Permissions matrix: Form Assignments, Responses, Departments, Branches
- **UI**: Rush Detected banner font size increased from 13 → 15
- **BUG FIX**: Added `walk_ins` and `crm` to `DEFAULT_RBAC_PERMISSIONS` for all 11 roles in `helpers/permissions.py`
- **BUG FIX**: Fixed module tile visibility logic — any RBAC permission (add/update/etc.) enables the module tile, not just "view"
- **IMPROVEMENT**: Added cache-busting timestamps to all portal JS script tags in `routes/portal.py`
- **IMPROVEMENT**: Added no-cache headers to portal HTML and JS file responses in `server.py`
- **FEATURE**: Walk-In Dashboard Widget on home screen (`components/walk-ins/WalkInWidget.tsx`):
  - Employees/Managers: Daily groups, people, sales/scheme split + target progress
  - Directors+: Extended row with This Week, This Month, This Year, Conv. Rate
  - Only shows when user has walk_ins module access
  - Tappable — navigates to full Walk-In Tracker
  - `constants.ts` (32 lines) — Colors, types, role helpers, formatters
  - `styles.ts` (91 lines) — All StyleSheet objects
  - `EntryView.tsx` (270 lines) — Live counter entry view
  - `AnalyticsViews.tsx` (127 lines) — Daily/Weekly/Monthly/Yearly/Branch views
  - `InsightsView.tsx` (112 lines) — Heatmap + AI insights
  - `BillLinkView.tsx` (110 lines) — Bill linking view
  - `Modals.tsx` (198 lines) — Bulk entry, branch picker, logger, target modals
  - Main `walk-ins.tsx` (240 lines) — Slim orchestrator with state + API calls
