# Nishka One - Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE).

## Architecture
- **Backend**: FastAPI (Python) serving REST APIs + Static HTML/JS admin portal
- **Frontend**: React Native Expo (Mobile + Web)
- **Database**: MongoDB
- **Auth**: JWT-based with RBAC

## Key Formulas
- **Turnover (Net)** = Sum of `net_amount` for all article types (Gold + Diamond)
  - Gold turnover = net_amount of GJW + GCGB
  - Diamond turnover = net_amount of DJW + PRJW + UDJW + PTJW
- **Gross Profit** = Gold GP + Diamond GP
  - Gold GP = `collected_making` - `making_cost` (for GJW + GCGB records)
  - Diamond GP = sum of `profit` field (from Excel Profit column for DJW+PRJW+UDJW+PTJW)
- **Gold Gross Weight** = gross_wt of GJW + GCGB only
- **Studded Value** = net_amount of DJW + PRJW + UDJW + PTJW (renamed from "Diamond/Silver" on frontend only)
- Returns (negative sales_amount) are INCLUDED in totals — they naturally offset positive amounts
- Bills = unique invoice count (no duplicates)

## Recent Changes (Apr 2026)
- Fixed PTJW article detection (Platinum was classified as OTHER)
- Fixed return handling — returns included in sums (not excluded)
- Fixed Gold Excel parsing — DD-MM-YYYY HH:MM:SS AM/PM date format, synthetic invoice IDs, UNASSIGNED salesperson
- **Fixed critical dedup bug** — dedup now filters by file_type (gold vs diamond_stone separately)
- **Aligned Admin Portal + Mobile Dashboard** — both show identical 8 KPI metrics
- Added "Fix Article Types" reclassify button
- Added Avg Sale/Day and Profit Margin to dashboard cards
- **Renamed "Diamond/Silver" KPI to "Studded"** (frontend only) on both Mobile + Admin Portal
- **Studded KPI now sums ALL 4 non-gold article types** (DJW + PRJW + UDJW + PTJW net_amount), not just DJW
- **Studded Breakdown tooltip/popup** — tap the Studded card on Mobile or click it on Admin Portal to see per-type values with percentages
- **Removed single-letter icon badges** (S, T, G, D, P, A, B, %) from KPI cards; labels now highlighted with matching accent colors and colored left borders
- **Fixed Total Bills KPI visibility** — color changed from #fff (invisible on white) to #374151
- **Fixed Calendar scrolling** — set fixed minHeight on calendar grid (6 rows) to prevent layout jumps when navigating months
- **Fixed Clear/Done button spacing** — increased gap from 8px to 20px in multi-select pickers
- **Fixed Avg Sale/Day calculation** — now divides by actual data days (distinct dates with data) instead of full calendar period. Year 2026 with Jan+Feb+Mar data = 90 days, not 365
- **Added Avg Turnover/Day and Avg Weight/Day** — shown as sub-text on Total Sales, Turnover (Net), and Gold Gross Wt KPI cards on both Mobile and Admin Portal
- **Restructured KPI Dashboard Layout (5 rows)** — Removed Total Sales & Avg Sale/Day standalone cards. New layout:
  - Row 1: Turnover (Net) | Avg Turnover (tap → Gold + Studded breakdown)
  - Row 2: Gold Gross Wt | Avg Gold Wt (tap → Gold Jewellery + Gold Coins & Bars)
  - Row 3: Studded | Avg Studded (tap → Diamond Jewellery, Precious Stone, Uncut Diamond, Platinum Jewellery)
  - Row 4: Gross Profit | Profit Margin (tap Gross Profit → Gold Jewellery Profit + Studded Profit)
  - Row 5: Total Bills | Avg Bills (tap → Gold Bills + Studded Bills)
- **Generic Breakdown Modal** — all KPI cards now tappable with consistent bottom-sheet breakdown showing totals, sub-items, and percentages
- **Backend: Added breakdown data** — gold_turnover, studded_turnover, gjw_weight, gcgb_weight, gold_bills, studded_bills, avg_studded, avg_bills, and all corresponding averages per data day

## Recent Changes (Apr 8, 2026)
- **BioTime 9.5 Integration** — Connected to BioTime punching machines at `nishkahq.dyndns.org:8081`. Background sync runs every 10 minutes pulling attendance transactions. Terminal-to-branch mapping: Abudhabi=MUSAFFAH, Office/HO=HO, KARAMA SHOP=KARAMA, Abudhabi Hamdan=HAMDAN, BARSHA=BARSHA.
- **Mobile Check-in Toggle** — Per-employee setting to allow/disallow mobile self check-in. Default: DISABLED (BioTime machine only). Admin can enable mobile for specific employees (e.g., field staff). Mobile requires GPS + Face verification.
- **Admin Portal: BioTime Dashboard** — Shows connection status, synced records, live BioTime transactions, terminal mapping editor, and sync history.
- **Admin Portal: Mobile Check-in Config** — Lists all 154 employees with enable/disable toggle for mobile check-in.
- **Out-Pass (Going Out) System** — Employees can tap "Going Out" while checked in to create an out-pass. Heartbeat skips geofence validation during active out-pass. "Return" button closes the pass with duration tracking. Warning: auto check-out if outside geofence >1 hour without out-pass.
- **Out-Pass Duration Bug Fix** — Fixed timezone mismatch in duration calculation. MongoDB stores datetimes as UTC; code now correctly marks retrieved timestamps as UTC before computing duration (was showing 240min offset).
- **Backend APIs**: `POST /api/attendance/out-pass`, `POST /api/attendance/out-pass/return`, `GET /api/attendance/out-passes/{id}`, `POST /api/attendance/heartbeat`, `GET /api/biotime/status`, `POST /api/biotime/sync-now`, `GET/POST /api/biotime/terminal-mapping`, `GET /api/biotime/today-transactions`, `GET /api/biotime/employees`, `POST /api/biotime/mobile-checkin-toggle`, `GET /api/biotime/mobile-checkin-list`, `GET /api/biotime/sync-history`, `PUT /api/users/{id}/display-name`
- **Display Name Feature** — Employees can set a custom display name shown on the home screen greeting and profile. Does NOT change official employee name. Changes are audited. Profile page shows "Display Name" section with inline edit + official name reference.

## Recent Changes (Apr 7, 2026)
- **Attendance Time Fix** — All attendance timestamps now use UAE timezone (UTC+4). Check-in/out times show correct local time instead of UTC.
- **Geo-Attendance** — GPS coordinates captured during check-in/out. Haversine distance validation against configured branch locations. Admin portal page to manage branch GPS coordinates with geofence radius.
- **Facial Recognition System** — Bank-style liveness detection (blink 3 times) for face registration. HR approval workflow. Selfie face matching at check-in using face-api.js. Admin portal page for face registration approvals.
- **Branch Name Normalization** — All branch names in API responses normalized to canonical names: KARAMA, BARSHA, MUSAFFAH, HAMDAN. `BRANCH_CANONICAL_MAP` in `sales_dashboard.py`.
- **Inactive Branch Filtering** — Branch dropdown only shows branches with actual sales data in the selected period. HO, MEENA BAZAR, SAFARI MALL excluded when no data.
- **Studded Profit Expanded** — Gross Profit drill-down now expands Studded Profit into 4 sub-rows: Diamond Jewellery, Precious Stone, Uncut Diamond, Platinum Jewellery.
- **Gold Profit + Stone Charges** — Gold Gross Profit formula updated: (Making Collected - Making Cost) + (Stone Collected - Stone Cost). Excel upload now parses `stone_collected` and `stone_cost` fields.
- **Frontend timezone hardcoded** — All attendance pages force `timeZone: 'Asia/Dubai'` in all `toLocaleTimeString`/`toLocaleDateString` calls. Permanent fix regardless of browser/server timezone.

## New Collections
- `branch_locations`: `{branch_name, latitude, longitude, radius_meters, updated_at}`
- `face_registrations`: `{employee_id, face_descriptor, reference_image, status, submitted_at, approved_at, approved_by, notes}`

## New API Endpoints
- `GET /api/admin/branch-locations` - List branch GPS locations
- `POST /api/admin/branch-locations` - Create/update branch location
- `DELETE /api/admin/branch-locations/{name}` - Delete branch location
- `POST /api/attendance/face-register` - Submit face registration
- `GET /api/attendance/face-status/{id}` - Check face registration status
- `GET /api/admin/face-registrations` - List face registrations (HR)
- `POST /api/admin/face-approve` - Approve/reject face registration
- `GET /api/attendance/geo-settings` - Get geo/face settings for frontend

## Recent Changes (Apr 8, 2026 - Notification Engine + Bug Fixes)
### Bug Fixes
- **Render Deployment Fix** — Cleaned `requirements.txt` (139→74 packages), removed pip.conf from git, cleaned .gitignore.
- **Edit Profile Save** — Fixed phone validation blocking saves for numbers without country codes.
- **Phone Number Country Code Dropdown** — Both Edit Profile and CRM forms now have country code selector with silent digit-limit enforcement.
- **Capital Letters & Calendar** — All name/address fields auto-uppercase. Date fields have interactive calendar popup.
- **Attendance "Coming Soon" Removed** — HR Hub Attendance tab now shows navigation links.
- **Branch Management Deduplication** — Removed from Platform Modules, HR Hub Overview uses square card tiles.
- **CRM Leads Form** — Fixed phone validation, added country code dropdown, contact names auto-capitalize.
- **CRM Date Format** — Replaced raw ISO date inputs with DD/MM/YYYY calendar picker. Added time picker for follow-up reminders.

### Notification Engine (NEW)
- **Push Notification Service** — Expo Push API integration for native mobile banners (Android/iOS). Token registration, batch sending, auto-deactivation of invalid tokens.
- **WhatsApp Service** — Meta Cloud API v21.0 integration for text and template messages. Ready to connect with 3 credentials (Business Account ID, Phone Number ID, Access Token).
- **Notification Center Dispatcher** — Routes notifications to push/email/whatsapp based on per-event config. 23 event types configured including tasks, CRM, attendance, HR, system.
- **Admin Portal** — Updated notification events grid with Push column. WhatsApp config form updated with Meta Cloud API labels and setup instructions.
- **API Endpoints**: POST /api/push-tokens/register, DELETE /api/push-tokens/{token}, GET /api/push-tokens/{employee_id}, POST /api/notification-center/dispatch, POST /api/whatsapp/test-send

### App Branding & Bug Fixes (Apr 8, 2026)
- **Updated App Tagline** — Changed "Performance Management System" to "Seamless Operations & Workforce Engine" across backend server description and PDF reports.
- **Fixed Sales & Turnover for COO role** — Employee 007 (COO) couldn't see Sales module because `sales: false` was set in module permissions. Updated COO role to have all modules enabled.

## Recent Changes (Apr 8, 2026 — Gold Purity Drill-down)
- **Gold Turnover Purity Drill-down** — Tapping the Turnover (Net) KPI card now shows a breakdown modal with Gold Turnover split by purity (22K, 24K, 18K) as indented sub-rows with amounts and percentages.
- **Gold Weight Multi-Level Drill-down** — Tapping Gold Gross Wt KPI card shows Level 1: purity breakdown (22K, 24K, 18K) with weights. Tapping a purity shows Level 2: product list (22 KARAT CHAIN, 22 KARAT BANGLE, etc.) with weights and amounts. Back button returns to Level 1.
- **Backend**: Added `gold_by_purity` facet to dashboard aggregation. New endpoint `/api/sales-dashboard/v2/purity-products` returns product-level data per purity.
- **Fix**: `product` field was missing from `excel_upload.py` document storage — now saved correctly. Gold data re-uploaded with correct purity and product fields (9,809 records).

## Recent Changes (Apr 8, 2026 — Studded Multi-Level Drill-down)
- **Studded Purity Drill-down (Level 1)** — Tapping a category in the Studded Breakdown modal (Diamond Jewellery, Precious Stone, Uncut Diamond, Platinum Jewellery) now opens a full-screen purity breakdown showing each purity (18K, 22K, 14K, OTHER) with net_amount, gross_wt, profit, count, bills, and percentages.
- **Studded Product Drill-down (Level 2)** — Tapping a purity in the purity breakdown opens a full-screen product list (e.g., "18 KARAT DMD FINGER RING") with weight%, amount%, items%.
- **Backend**: New endpoint `/api/sales-dashboard/v2/studded-purity` returns purity breakdown per article type. Modified `/api/sales-dashboard/v2/purity-products` to accept optional `article_type` parameter (backward-compatible: defaults to gold types when omitted).
- **Data**: Uploaded 1,448 Diamond & Stone sales records (Q1 2026) with proper `product` and `purity` fields. Old records without product field were cleared and re-uploaded.
- **Navigation**: 4-level drill-down: Level 0 (bottom sheet) → Level 1 (full-screen purity) → Level 2 (full-screen products) → Level 3 (full-screen categories). Back/Close buttons work correctly at each level.

## Category Drill-down (Apr 8, 2026 — Level 3)
- **Category field added to Excel parser**: Both Gold (column M) and Diamond (column H) category fields are now extracted using header-based mapping (not position-based, so future column changes are handled). Empty categories fall back to "UNKNOWN CATEGORY".
- **Re-uploaded data**: Both Gold (9,809 records) and Diamond (1,448 records) Excel files re-uploaded with the new `category` field. All records have valid categories.
- **Backend**: New endpoint `/api/sales-dashboard/v2/product-categories` returns category breakdown for a given product+purity combination, including gross_wt, net_amount, diamond_carat, and count per category.
- **Frontend**: Product rows are now tappable (with ">" indicator and "Tap a product to see categories" hint). Tapping opens a full-screen category breakdown showing weight%, amount%, items%, and diamond carat (for diamond products).
- **Key categories**: Gold (UAE, SINGAPORE, CASTING, KOLKATA, KERALA, ITALIAN, ELECTRO FORMING, etc.), Diamond (JEBY, GENERIC, CELESTE CLUSTER, BLISS, ILLUSIA, BORN RARE, etc.)

## Bug Fixes (Apr 8, 2026 — Post drill-down)
- **Background Color Fix**: Changed dark navy (#1A1A2E) headers on drill-down screens to white (#FFFFFF) with dark text and light border.
- **Diamond Carat Added**: Product drill-down (Level 2) now shows diamond carat per product (purple, `ct`) and total Diamond Carat summary card. Backend `/v2/purity-products` endpoint now includes `diamond_carat` field in aggregation.
- **Data Consistency Verified**: Mobile dashboard and admin portal produce identical numbers (turnover 45.39M, gold_wt 74,226.821 gm, studded 3.74M, bills 7702) when no article filter is active. User's mismatch was caused by "1 Article" filter being active on mobile.
- **Employee Name Protection (043 fix)**: Restored employee 043's official `name` to "SAMEER KARAYIL MOHAMED RAFEEK" from first/middle/last parts. Protected all 3 user update endpoints (`update_user`, `update_employee_full`, `direct_profile_update`) to never allow direct `name` field override — official name is always auto-computed from first_name/middle_name/last_name. The `display_name` field remains cosmetic-only (affects only the user's own logged-in window display).
- **Data Sync Verified**: Admin portal and mobile frontend both query the same MongoDB `branches` and `users` collections. Branch manager/director references resolve via `employee_id` → `name` lookup. Data is synchronized.

## Upcoming Tasks
- P1: WhatsApp/SMS Notifications
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB DDMMYYYY)
- P3: Historical BioTime backfill (one-time 30-day sync)
- P4: Level 4 drill-down (Category -> Individual Invoices)

## Bug Fixes (Apr 2026 - Latest)
- **CRM Module Visibility Bug (FIXED)**: CRM tile was showing on frontend for employees even when CRM permissions were fully disabled in Permission Center Employee Overrides. Root cause: `"crm"` was missing from the `rbac_to_mod` sync mapping in `permissions.py` (4 locations). Added `"crm": "crm"` mapping. Also added direct RBAC-to-module visibility fallback check in `get_my_modules` endpoint.
- **Role Dropdown Display Bug (FIXED)**: Edit Profile Role dropdown showed "-- Select --" despite role being stored correctly. Root cause: potential case mismatch between stored role (e.g., "COO") and dropdown option values ("coo"). Fixed by normalizing roles to lowercase in `update_user` backend endpoint and `toLowerCase()` in frontend `openEdit` function.
- **Module Flash on Login (FIXED)**: After login, ALL modules flashed briefly before being filtered to only permitted ones. Root cause: `getFilteredModules()` fell back to role-based defaults while `/api/my-modules/` API was still loading. Fixed by adding `permissionsLoaded` state flag and showing "Loading modules..." spinner until permissions API completes.

## Key API Endpoints
- Walk-Ins: POST `/api/walk-ins`, POST `/api/walk-ins/bulk`, GET `/api/walk-ins/entries`, GET `/api/walk-ins/analytics/daily`, GET `/api/walk-ins/analytics/weekly`, GET `/api/walk-ins/analytics/monthly`, GET `/api/walk-ins/analytics/yearly`, GET `/api/walk-ins/analytics/branch-comparison`, GET `/api/walk-ins/analytics/peak-hours`, GET `/api/walk-ins/branches`

## Completed Features
- **Permission Audit Log**: Fully implemented with backend logging (`permission_audit_log` collection) and admin portal UI (Permission Center → Audit Log tab). Tracks all permission changes with timeline view, filters (target type, action type, employee/role ID), pagination, and expandable change details.
- **Walk-In Analytics Module (Apr 2026)**: Full retail foot traffic tracking system.
  - Backend: `walk_ins.py` with CRUD (single + bulk), 6 analytics endpoints (daily/weekly/monthly/yearly/branch-comparison/peak-hours), role-based branch filtering
  - Frontend: `walk-ins.tsx` with Entry form (hourly slots), Daily/Weekly/Monthly/Yearly analytics views with bar charts (react-native-gifted-charts), Branch Comparison view, date navigation, branch filter
  - Permission: `walk_ins` module added to all roles (disabled for employees, enabled for managers+)
  - Home screen: "Walk-In Tracker" tile with orange (#FF6F00) footsteps icon
- **Walk-In Heatmap + AI Insights (Apr 2026)**: 
  - Heatmap: 7-day x 24-hour color-coded grid showing avg walk-ins per hour/day slot (blue intensity scale)
  - AI Insights: GPT-5.2 analyzes walk-in patterns and generates structured staffing recommendations (categories: STAFFING/BREAKS/CONVERSION/PATTERN/ACTION, priorities: HIGH/MEDIUM/LOW)
  - Top 5 peak slots and quietest slots identified
  - Actionable insights: when to increase staff, optimal break windows, conversion coaching targets

## Key Technical Notes
- DB Name: `nishka_one` (production), `test_database` (local dev)
- Expo build: Run `bash /app/build.sh` after modifying React Native files
- Dedup is per file_type — gold and diamond invoices can share same invoice numbers
- Gold Excel may have header on row 5, may lack Invoice No column
- Rows without Sales Person assigned "UNASSIGNED"
- Admin Portal uses `/api/excel-upload/sales-data`, Mobile uses `/api/sales-dashboard/v2/dashboard`
- **Branch normalization**: `BRANCH_CANONICAL_MAP` in `/app/backend/routes/sales_dashboard.py` — add new mappings here if new branch name variants appear in production data
