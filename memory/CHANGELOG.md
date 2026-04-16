# Nishka One - Changelog

## April 16, 2026

### Feature — Fix Everything (Advanced Matching)
- **New**: `POST /api/excel-upload/fix-all?confirm=YES` endpoint that re-scans ALL existing sales records and fixes:
  - Article type reclassification (OTHER → correct type using article_raw + product name + file_type)
  - Category assignment (derive from article_type → GOLD JEWELLERY, DIAMOND JEWELLERY, etc.)
  - Purity values (re-derive from product name when missing)
  - Missing numeric fields backfill (diamond_charge, stone_cost, etc.)
  - Fingerprint backfill for dedup
- **Optimized with bulk_write**: 0.4 seconds for 1,448 records (was 5+ minutes with individual updates)
- **Admin Portal**: Replaced "Fix Article Types" button with "Fix Everything" button (wrench icon, amber "Fixing..." spinner, green "Fixed X records!" on completion, detailed results alert)
- Files changed: `excel_upload.py`, `static/js/sales-analysis.js`

### Improvement — PDF/Excel Export RBAC Removed
- **Removed**: `sales_reports: ["export"]` RBAC gating from both frontend and backend
- Download PDF and Download Excel buttons now visible to ALL users with Sales Dashboard access
- Backend `POST /api/sales-dashboard/v2/export-report` no longer checks for export permission
- Files changed: `sales.tsx`, `sales_dashboard.py`

### Improvement — Purity Table Totals Row
- **Added**: TOTAL row at bottom of all purity tables in Gross Profit Breakdown modal
- Gold purity table: Sums Making Profit, weighted avg Making %, total Discount, weighted avg Disc. %
- Studded article table: Sums Profit and Discount across all article types
- TOTAL row styled with thicker top border and grey background for visual distinction
- Files changed: `sales.tsx`

## April 15, 2026

### UI Improvement — Gross Profit Breakdown Purity Table
- **Changed**: Karat-level profit/discount data in the Gross Profit Breakdown modal now displays as a **clean table** with columns (Purity | Making Profit | Making % | Discount | Disc. %) instead of confusing flat rows with separate "Discount" entries
- **Gold table**: Shows Making Profit amount, Making %, Discount amount, Discount % per karat (22K, 24K, 18K)
- **Studded table**: Shows Profit, Discount, Discount % per karat (18K, 22K, 14K, OTHER)
- New `PurityTable` component in `sales.tsx` renders both table types
- File changed: `/app/frontend/app/(tabs)/sales.tsx`

### Feature — Sales Report Export (PDF & Excel)
- **New**: Download PDF and Download Excel buttons in ALL breakdown modals
- **RBAC-gated**: Controlled by `sales_reports` module with `export` action. Buttons only visible to users with this permission (SuperAdmin has it by default). You decide who gets access via the Permission Center.
- **Report content**: Full KPI Summary (Turnover, Gold Weight, Studded, Profit, Bills, Data Days) + Profit Breakdown + Gold Purity Table (Making Profit & Discount by karat) + Studded Purity Table (Profit & Discount by karat) + **Branch-wise Performance** (Sales, Profit, Margin %, Gold Wt, Bills, Staff, Avg/Day) + **Top 3 Performers per Branch** (Name, Sales, Profit, Bills)
- **Backend**: `POST /api/sales-dashboard/v2/export-report?employee_id=X&format=pdf|excel` — accepts KPI data + branch breakdown + salespeople, generates professional report
- **Libraries**: reportlab (PDF), openpyxl (Excel) — both already in requirements.txt
- Files changed: `/app/backend/routes/sales_dashboard.py`, `/app/frontend/app/(tabs)/sales.tsx`

## April 13, 2026

### CRITICAL Bug Fix - RBAC ↔ Module Visibility Desync
- **Root Cause**: `my-modules` endpoint used 3 desynced data sources (code defaults, saved module_permissions, employee overrides). When RBAC permissions were changed/reset, module_permissions data wasn't always synced, causing stale module tiles to appear despite empty RBAC.
- **Fix**: Made RBAC the authoritative source for module visibility in `/api/my-modules/{employee_id}`. After building the initial modules dict, RBAC permissions (role defaults → saved role RBAC → user RBAC overrides) are cross-checked and override the module visibility for ALL mapped modules.
- **Also fixed**: `reset_role_permissions` endpoint now syncs `module_permissions` when resetting RBAC to defaults (was previously a fire-and-forget delete).
- **Impact**: Modules like Sales & Turnover and CRM no longer appear when their RBAC permissions are empty, regardless of stale DB data.

### UI Fix - Rush Detected Banner Pinned to Top
- Moved the "Rush Detected" alert from inside scrollable EntryView to a fixed position in walk-ins.tsx between tab bar and ScrollView
- Now stays visible at top when scrolling through numpad/content
- Removed duplicate rush strip from EntryView.tsx

### Bug Fix - Walk-In "New Day" Data Not Refreshing
- **Root Cause**: Frontend date initialization used UTC (`new Date().toISOString()`) while backend uses UAE time (UTC+4). No mechanism existed to refresh data on screen/tab focus.
- **Fixed**: Added `getUAEDate()`, `getUAEYear()`, `getUAEMonth()` utilities in `constants.ts` — all dates now UAE-aligned
- **Fixed**: Added web `visibilitychange` listener in `walk-ins.tsx` for auto-refresh when browser tab regains focus
- **Fixed**: Zustand infinite re-render loop by adding `shallow` comparison to `useAuthStore` selectors
- **Fixed**: `WalkInWidget.tsx` home screen widget with UAE dates + visibility listener
- Backend 13/13 tests passed (iteration 152), frontend verified working

### Global Date Format Change: DD/MM/YYYY
- Changed all date displays across the app from YYYY-MM-DD / en-US locale to DD/MM/YYYY format
- Updated files: walk-ins.tsx, AnalyticsViews.tsx, attendance (index, my-leaves, team, holidays, approve, request-leave), tickets, forms-hub, tasks, assessments, sop-report
- Added `isoToDisplayDate()`, `formatDateWithDay()` utilities to `utils/dateFormat.ts`
- Internal storage remains YYYY-MM-DD for API/DB compatibility

### Employee 014 Permissions Sync
- Updated RBAC override for employee 014 in Emergent preview DB to match production: only `walk_ins: ["add"]`
- All other module permissions (crm, attendance, sop, tasks, etc.) cleared to empty arrays
- Home screen now shows only Walk-In Tracker tile for 014 (matching Render production)

### Feature — Studded Diamond Discount Analysis
- **New**: Studded article table now shows **Diamond Discount %** and **Net Discount %** per article type (DJW, PRJW, UDJW, PTJW)
- **Excel parser**: Now captures `diamond_charge` and `diamond_charge_collected` columns
- **Backend**: `studded_profit_breakdown` now returns `diamond_discount`, `diamond_discount_pct`, `net_discount_pct`
- **Frontend**: Studded article table with columns: Article | Profit | Discount | Dm Disc% | Net Disc%
- **PDF/Excel exports**: Updated to include Studded Article Breakdown table
- **NOTE**: Existing data needs re-upload to populate `diamond_charge` fields
- Files changed: `excel_upload.py`, `sales_dashboard.py`, `sales.tsx`

## April 13, 2026 (Earlier Session)
### BioTime 9.5 Integration — All 3 Phases Complete
- **Phase 1: Auto-Sync** — Connected to BioTime 9.5 at `nishkahq.dyndns.org:8081`. Background sync every 10 min pulls attendance transactions. 50 records synced on first run. Terminal→Branch mapping: Abudhabi→MUSAFFAH, Office/HO→HO, KARAMA SHOP→KARAMA, Abudhabi Hamdan→HAMDAN. Fixed punch_state string→int conversion bug.
- **Phase 2: Mobile Check-in Toggle** — Per-employee `allow_mobile_checkin` flag (default: false). Mobile check-in returns 403 if disabled. Admin can enable via portal or API. Backend enforces BioTime-primary, mobile-secondary.
- **Phase 3: Face Registration** — Verified existing face-register/face-approve flow works. Face-api.js CDN-based liveness detection with 3-blink requirement.
- **Admin Portal** — Two new pages: "BioTime Integration" (sync status, terminal mapping, live transactions) and "Mobile Check-in Config" (per-employee toggle). Both fully tested.
- All 18 tests passed (iteration 134: 100% backend, 100% frontend)

### Display Name Feature
- **Display Name** — Employees can set a custom display name (cosmetic) from Profile tab. Shown on home greeting, profile header, and sales page. Official HR name unchanged. Backend audits every change via `display_name_changed` action. API: `PUT /api/users/{id}/display-name`.

### Out-Pass (Going Out) System — Verified & Bug Fixed
- **Verified** "Going Out" button renders correctly on Attendance page after check-in (amber button with walk icon)
- **Verified** "Return" button (green) replaces "Going Out" when out-pass is active, with warning banner about auto check-out
- **Fixed** out-pass duration calculation bug — MongoDB stores datetimes as UTC; code was labeling naive UTC as UAE (UTC+4), causing a 4-hour (240-minute) offset. Now correctly marks as `timezone.utc` at `/app/backend/routes/attendance.py` line 630
- **Verified** complete flow: check-in → going out → heartbeat (geofence skipped) → return → check-out
- **Verified** GPS is mandatory for all attendance actions (check-in, check-out, return from out-pass)
- All 14 backend tests passed (iteration 133)

## April 1, 2026
### Bug Fix - Ticket Submission from Emergent Preview & Attachment Handling
- **Fixed** `compressionValues[compressionQuality]` undefined variable crash in Gallery image picker (`create.tsx` line 175) — changed to use `compressionValue` (0.6 constant)
- **Fixed** PDF document upload on web — PDFs picked via DocumentPicker now read as base64 via FileReader for proper upload in web/iframe contexts
- **Fixed** `Alert.alert` blocked in iframe — replaced with visible red error banner (`formError` state) so users see validation errors and API failures on-screen
- **Fixed** attachment download button — added `onPress` handler to open file download URL (was a no-op button previously)
- **Fixed** web fallback for attachments without base64 — added fetch→blob→base64 conversion for FormData fallback on web platform
- Rebuilt web build via `build.sh` and verified ticket creation end-to-end from Emergent preview

### Bug Fix - Calendar Overflow & Year Picker + Ticket Resolve Visibility
- **Fixed** calendar overflowing screen — removed `aspectRatio: 1` from day cells, constrained container to `maxWidth: 420`, centered in modal overlay with `alignItems: 'center'`
- **Added** year picker grid — tap "January 1990 ▾" to open a scrollable 4-column year grid (1950–2026) for instant year selection
- **Added** month chip row — 12 compact month buttons (Jan–Dec) for quick month navigation
- **Fixed** ticket creator seeing "Resolve" button — added `created_by !== user.employee_id` check to `canResolve` condition

### Bug Fix - Ticket Resolve Not Working + Activity Timestamps
- **CRITICAL FIX**: Resolve API call was broken — frontend sent `engineer_id` query param but backend expected `resolved_by`; also `resolution` and `root_cause` were sent as body JSON but backend reads them as query params. Fixed parameter names and encoding in `api.ts`
- **Fixed** activity timestamps showing "4h ago" — now shows full date/time format ("Apr 1, 2026, 5:54 PM")
- **Fixed** `Alert.alert` not showing on web — replaced with `window.alert` for web platform in resolve handler

## April 1, 2026
### Bug Fixes - Ticket Scoping & Team Dashboard Widget
- Fixed "My Tickets" tab showing ALL system tickets for senior roles (COO, HR, SuperAdmin etc.) — now only shows tickets where user is creator, assigned, pending approver, or approved_by
- Fixed "Pending Approval" tab showing ALL pending tickets — now scoped to tickets pending THIS user's approval via `pending_approval_by` filter
- Added "My Team" dashboard widget for managers/directors/COO showing: team member count, open tickets, escalated tickets, SLA breached tickets per team member
- New backend endpoint: `GET /api/tickets/team-dashboard/{employee_id}` returns team stats, escalated tickets list, and SLA breached tickets list
- Updated tab-counts endpoint to scope pending approval count to the specific user
- Tested: 16/16 backend tests passed, all frontend verifications passed (iteration 92)

## April 1, 2026
### Bug Fixes - Module Visibility & Ticket Start Work
- Fixed employee (019) seeing "Branch Management" on dashboard — backend now merges default module permissions with DB-saved data so new keys (like `branches`) are always present
- Fixed "Start Work" button not working on tickets — frontend was sending `engineer_id` param but backend expected `started_by` (parameter name mismatch in `api.ts`)
- Added `branches` to frontend `moduleKeyMap` for explicit permission mapping
- All 3 module permission endpoints (`/my-modules`, `/module-permissions`, `/module-permissions/{role}`) now consistently merge defaults

## April 1, 2026
### Team Assignment & Manager Visibility
- Built "Team Assignment" page in Admin Portal for bulk assigning manager/director/HOD/reviewers to employees
- Added backend APIs: `bulk-assign`, `clear-assign`, `team-assignments`, `managers-list`
- Added Team Tickets API (`GET /api/tickets/team/{employee_id}`) for managers to see their team's tickets
- Updated ticket tab-counts to include `team-tickets` count for manager roles
- Added "Team Tickets" tab in mobile/web Tickets Hub for managers/directors
- Fixed route ordering: all new routes placed before `/users/{employee_id}` catch-all
- Icons verified working (not squares) in current preview

## March 31, 2026
### Profile Approval & Ticket Improvements
- Fixed Profile Approval iframe `window.confirm` block with inline React UI
- Hidden "Store Director" approval warning for Head Office employees
- Standardised ticket timestamps to UTC via `datetime.now(timezone.utc)`
- Changed "Store" label to "Location" for HO tickets
- Migrated Ticket Categories from hardcoded dict to `ticket_categories` DB collection
- Added Ticket Categories Management screen in Admin Portal
- Added ticket_categories to DB auto-sync export in build.sh

## Earlier
- Full Employee Management (CRUD, bulk upload, profile editing with HR approval)
- Form Management, Score Dashboard, Store Ranking
- RBAC & Module Permissions
- Ticketing System with routing, SLA, categories
- SOP Management
- Incentive Settings
- Admin Management, Login Audit, DB Backup
- Employee CRUD, Profile Requests, Audit Logging
