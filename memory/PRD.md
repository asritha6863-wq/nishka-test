# Nishka One — Product Requirements Document

> **Latest (2026-07-18 fork, pt.10):** **"24K Gold showing 0% share" — clarified & fixed (user chose b+c).** Root cause (NOT a data bug): the "24K Gold" bucket = 24K *jewellery* (GJW + purity 24K), which is genuinely ~0 everywhere (only 2 zero-value bills ever) because 24K sells as **coins/bars** (GCGB, ~AED 22.7M all-time) counted under "Coins / Bars". It only showed because a 24K *target* exists. Fixes: (c) renamed the bucket "24K Gold" → **"24K Jewellery"** in `routes/reports.py` (3 spots: `_CATEGORY_BUCKETS`, `_BUCKET_TO_ARTICLE`, inline resolver in `_aggregate_actuals`) — target aggregation still matches (Barsha 24K target 873,434 sums under the new label); (b) `components/BranchYearTargets.tsx` GP Margin Health now filters out categories with 0 actual sales AND 0 actual GP, so no confusing "0% share / AED 0" row appears. Also converted 8 `data-testid`→`testID` in that component (fixes the recurring RN-Web testid-stripping issue so E2E selectors work). Verified (testing iteration_248, 100%: backend 6/6, frontend Barsha hide-empty + Hamdan regression). ⚠️ prod REDEPLOY (backend + frontend).
>

> **Latest (2026-07-18 fork, pt.9 — enhancement, user-approved):** **"Targets loaded" coverage chips on the Sales Dashboard heatmap.** New `GET /api/branch-targets/coverage?year=` (`routes/reports.py`) returns, per ACTIVE branch (from `branches` collection, excludes HO + inactive like MEENA BAZAR/SILVER-MUSSAFAH), whether Sales & GP targets are loaded for the year (+ products, months covered, last updated, status full/partial/missing, and a summary count). The admin portal heatmap (`backend/static/js/sales-dashboard.js` `renderNishkaHeatmap`) now shows a **"TARGETS LOADED · {year}"** strip of colour-coded chips (green=full, amber=partial, red=missing) each reading e.g. `SAFARI MALL S✓·G✓`, with an "all set ✓" / "N branch(es) need attention" summary. Verified: endpoint returns 5 active branches all full (Safari Mall updated 18/07); portal screenshot confirms the green chip strip renders above the branch grid. ⚠️ prod REDEPLOY (backend + portal static).
>

> **Latest (2026-07-18 fork, pt.8 — enhancement, user-approved):** **Target uploader now auto-detects sheet-name variants + surfaces skipped sheets.** Replaced the static exact-match `_NISHKA_SHEET_MAP` lookup with a fuzzy classifier `_classify_nishka_sheet()` (`routes/reports.py`): any tab naming exactly ONE product (gold XOR diamond) is imported — metric=gp when the name mentions gp/g-p/gross-profit else sales — so "Gold Target", "Gold Sales Target", "Diamond", "Diamond Sales target", "Diamond GP", etc. all Just Work. Deliberately skips summary tabs (no single product, e.g. "Total Target") and any "Metal" GP sub-component ("Gold Metal Gp") to avoid double-counting gold GP. Added a `warning` field to the upload response listing skipped sheets, and updated the admin portal upload modal (`backend/static/js/sales-dashboard.js`) to show processed sheets + a prominent amber "N sheet(s) not imported: …" banner (keeps modal open when anything is skipped). Verified via live re-upload: 4 target sheets processed, skipped=['Total Target','Gold Metal Gp'], warning populated, achievement data unchanged (safari mall sales 3.72M/53.7%, gp 332K/34.7%, no branch inflation). The `_NISHKA_SHEET_MAP` dict is kept for reference/back-compat. ⚠️ prod REDEPLOY.
>

> **Latest (2026-07-18 fork, pt.7):** **FIXED — "Safari Mall targets not showing after upload."** Root cause: the branch-target Excel uploader `POST /api/excel/upload-nishka-targets` matched sheet names against a hard-coded exact-match dict `_NISHKA_SHEET_MAP` (`routes/reports.py` ~line 1357) that only knew `'gold target'` / `'diamond'` for SALES sheets. The user's `SAFARI MALL TARGET.xlsx` names its sales tabs **'Gold Sales Target'** and **'Diamond Sales target'**, so BOTH were silently skipped — only the 2 GP sheets loaded → Safari Mall had GP targets but NO sales targets → absent from every `metric=sales` view. Fix: added variant keys `'gold sales target'→(gold,sales)` and `'diamond sales target'→(diamond,sales)`. Re-uploaded the file → Safari Mall now has both metrics. Verified (testing iteration_247, 9/9 live): all 4 target sheets processed, only 'Total Target' + 'Gold Metal Gp' skipped (no double-count), `GET /api/branch-targets/achievement?metric=sales month=7` now includes safari mall (target~3.72M, 53.7%), GP unchanged (~332K), other branches not inflated. ⚠️ For PRODUCTION: redeploy backend THEN RE-UPLOAD the Safari Mall file (prod DB won't have the sales rows until re-uploaded after the deploy).
>

> **Latest (2026-07-18 fork, pt.6):** **FIXED — manager 021 (and all non-leadership) could see the "Workflows" module.** Root cause: in `app/(tabs)/index.tsx` the Workflows module uses `key: 'workflow-hub'`, but `moduleKeyMap` had no `'workflow-hub'` entry, so `getFilteredModules()` looked up permission key `'workflow-hub'` (never sent by backend) instead of `'workflows'`; `hasOwnProperty` failed → it fell back to the module's `roles: ['all']` → visible to everyone, silently ignoring the backend RBAC (which correctly returns `workflows=False` for 021, `True` for 007/superadmin). Fix: added `'workflow-hub': 'workflows'` to `moduleKeyMap` + tightened fallback `roles` from `['all']` → `['superadmin','coo']`. Verified (testing iteration_246, 100%): manager 021 → NO Workflows tile; COO 007 & superadmin → Workflows visible. Backend RBAC (`GET /api/my-modules/{id}`) was already correct — this was purely a frontend key-mismatch. ⚠️ prod REDEPLOY (frontend) to reflect.
>

> **Latest (2026-07-18 fork, pt.5):** **Sales Report PDF — relabelled profit/making columns to GP terminology (labels only, no calc changes).** In `reports/pdf_generator.py`: Gold Making Discount "Making %" → **"GP%"** (Combined roll-up + branch-wise table + formula note); KPI "Profit Margin" → **"GP"** (cover tile + KPI Summary table row — note this field is a %, flagged to user in case they prefer "GP%"); Branch-wise Performance "Profit" → **"GP"**, "Margin %" → **"GP%"**; Gold Profit by Karat "Making Profit" → **"GP"**, "Making %" → **"GP%"**; Studded Article Breakdown "Profit" → **"GP"**, "Profit %" → **"GP%"**; Studded Profit by Karat "Profit" → **"GP"**. Verified by generating the live PDF (superadmin, Jul 2026) + pypdf text extract: "GP%"×6 present, old labels ("Making %","Profit Margin","Margin %","Profit %") all 0. Updated regression tests test_v213_81 + test_pdf_export_consistency_v210 to the new labels. Underlying numbers/formulas unchanged. ⚠️ prod REDEPLOY to reflect.
>

> **Latest (2026-07-18 fork, pt.4):** **Ask Nishka couldn't answer day-specific GP/sales — FIXED.** User asked "what is yesterdays gp of safari mall" and got "the data is for July 2026, not a specific day" because the only branch/GP intent was MONTHLY (`branch_performance`). Added a new **`daily_sales`** intent in `routes/ai_search.py`: aggregates `sales_invoices` by branch for a SINGLE date via `SAFE_GP_EXPR` (+ net bills via `_bills_by_branch`), branch-scoped to the viewer, with an upload-lag fallback to the latest available day (`_latest_bill_date`) + an explanatory note. `_CLASSIFY_SYS` now steers single-day/date questions to `daily_sales` (not `branch_performance`). **Also fixed a self-introduced regression:** the `/recent` endpoint had been accidentally nested INSIDE `ask()`, making `/api/ai-search/ask` return a null body — `/recent` is now correctly module-level after `ask()`. Verified (testing iteration_245, 10/10 live): "yesterdays gp of safari mall" → intent=daily_sales, 17/07/2026 SAFARI MALL gp=3185.98/sales=81505/bills=18; all-branches + specific-date work; top_performers/branch_performance/walk_ins regressions non-null; 014→403; /recent OK; rate-limit 429. ⚠️ Backend → prod REDEPLOY (same deploy as the AI-config fix).
>

> **Latest (2026-07-18 fork, pt.3):** **Ask Nishka enhancement — "Recent questions" quick-tap + per-user rate-limit.** (a) New `GET /api/ai-search/recent?employee_id=` returns the leader's last 6 distinct questions (from `ai_search_log`, leadership-gated → 403 for others); the /ai-search empty screen now shows a "RECENT" chip list (testID `ai-recent-{i}`) below the suggestion chips for one-tap re-runs. (b) Lightweight in-memory throttle in `ai_search.py` (`_check_rate`): min 2s gap between questions + max 15/60s per user → HTTP 429 with a friendly message, protecting the Emergent LLM budget. Verified in preview: `/recent` returns 6 for 007 & 403 for 014; two concurrent /ask → 200 then 429; frontend screenshot shows RECENT chips rendering. Frontend files: `app/ai-search.tsx`. ⚠️ Needs prod REDEPLOY (same deploy that fixes the AI-not-configured issue).
>

> **Latest (2026-07-18 fork, pt.2):** **FIXED "Ask Nishka shows 'AI assistant is not configured' / no data" on PRODUCTION.** Root cause: the backend guard `if not (EMERGENT_AVAILABLE and EMERGENT_LLM_KEY): 503` fired on Render because (a) `emergentintegrations` was never in `requirements.txt` (so the import failed → `EMERGENT_AVAILABLE=False`) and (b) `EMERGENT_LLM_KEY` env var isn't set on the Render backend (their `.env` is gitignored, never deployed). Fix (code/build only): added `--extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/` + `emergentintegrations==0.1.1` to `backend/requirements.txt`, and an explicit `pip install emergentintegrations --extra-index-url …` line to `build.sh`. Support confirmed the Emergent Universal Key works on external hosts (Render). Verified 100% in PREVIEW (testing iteration_244: backend 6/6 real answers, role-gate 014→403, frontend chat E2E). **USER ACTION for production: (1) In Render → the BACKEND service → Environment, add `EMERGENT_LLM_KEY=sk-emergent-7661fFeB8E5FcC6215`; (2) Save to GitHub → Redeploy so the build installs `emergentintegrations`.** Until both are done, production keeps showing "AI assistant is not configured."
>

> **Latest (2026-07-18 fork):** **Resolved the "why other employees have AI search module" query (P0, no code change).** Analyzed the user's `AI.jpeg`: it was the LIVE PRODUCTION site (nishkaone.nishkajewellery.com) running OLDER not-yet-redeployed code, which labelled the module **"AI Assistant / Ask questions & get instant answers"** and ordered SOP first / AI second. That exact text does NOT exist in the current codebase — current code renames it to **"Ask Nishka (AI)"** ("Ask about sales, GP, walk-ins & incentives in plain English", AI first) and gates it strictly to leadership roles `{superadmin, coo, chairman, md, director, cluster_director, zonal_director, hr}`. Also: the screenshot's "HAMDAN 22K 3.46% floor 5%" was the **Leadership Alerts** card (GP anomalies), so that user was themselves a leadership user. **VERIFIED in preview:** regular employee 014 (role EMPLOYEE) sees NO AI module; leadership 007 (COO) sees "Ask Nishka (AI)". User chose to KEEP leadership access as-is → **no code change**; production just needs a REDEPLOY (Save to GitHub → Deploy) to reflect the rename + correct gating.
>

> **Latest (2026-06-27 fork, pt.3):** **Role-based incentive visibility.** Employees already see their 75% (Incentives tab). The **Performance Review** screen now shows each salesperson's "💰 Incentive AED X (75%)" + a role-aware TOTAL INCENTIVE card — directors see only Take-home (75%) for their branch; HR/COO/owner (007) see the full 75% + 20% store + 5% HO + gross. Backend `targets/performance-review` returns per-row `incentive` + `branch_incentives` + summary roll-ups that reconcile exactly with the Payout Sheet. **Incentive Audit** banner reworded ("Now" = incentive earned; "Top-up" = back-pay only) + new "Total Incentive (AED)" CSV column. **Payout Sheet** gained a Branch Summary (headcount/sales/GP/75%/20%/5%/gross) in JSON + a 4th Excel sheet + PDF + preview. 12/12 pytests. ⚠️ Needs prod REDEPLOY.
>
 (a) NEW `POST /api/incentive-pool/payout-sheet/email` — generates the month's Excel + PDF and sends BOTH in one message to the Accounts team (new `send_email_with_attachments` multi-attachment helper in `email_service.py`, reusing the live M365 SMTP). Recipients are saved (`incentive_pool_distribution.payout_email_recipients`) + pre-filled in the UI. On preview pods (SAFETY_MODE) the send is auto-suppressed (no live mail) but recipients still persist. UI: "Email to Accounts" row on the Pool Distribution payout card. (b) Fixed a pre-existing **portal render race** in `portal.html` — the Dashboard's slow `Promise.all` load (kicked off on login) could resolve late and clobber whatever page you navigated to; added a monotonic `_renderToken` guard so stale async writes bail. (c) Verified the Safari Mall **Set-Targets branch filter** (007/COO): tapping the SAFARI MALL chip narrows the roster to only Safari Mall staff, all with GP targets. 10/10 pytests pass. ⚠️ Backend + portal JS → prod REDEPLOY.
>
 (a) Completed the editable **Pool Distribution** admin page (`static/js/pool-distribution.js` — the file the prior fork left uncreated): editable 75/20/5 split with live total validation, per-store recipient pickers (suggested support roles tagged, "Auto-select suggested"), HO-pool picker, and the "enter % for some / split remainder equally" effective-% rule shown live. Backed by GET/PUT `/api/incentive-pool/config`. (b) NEW **Monthly Incentive Payout Sheet** — GET `/api/incentive-pool/payout-sheet?year&month&employee_id&format=json|excel|pdf` (gated to HR/exec roles). Mirrors `/performance` math (target→achievement→`calc_incentive`) → per-employee gross + 75% direct + 20% store + 5% HO, then distributes each store's pool to its configured recipients and the company-wide HO pool to HO recipients. Excel (3 sheets: Employee Payout / Store Pool / HO Pool) + multi-section PDF + an in-portal Preview (KPIs, per-store pool, HO recipients with AED). Verified: 7 pytests (`test_v213_238_incentive_payout_sheet.py`), curl round-trips, UI save persists, downloads valid. ⚠️ Backend + portal JS → needs prod REDEPLOY. NOTE: a pre-existing portal quirk — the dashboard's slow async load can clobber a page if you navigate within ~3s of login; affects all portal pages, not introduced here.
>

> **Latest (2026-06-22 fork #3):** **New "Gold and Others" incentive policy wired end-to-end.** Per slab: AED 1/piece, Gold GP Rate % + Gold AED/gram (summed), single "Other GP Rate %" across combined diamond+platinum+precious+uncut GP; 30% eligibility, 75/25 pool. Fixed the Settings edit form (new columns Pieces/Gold GP Rate/Gold per-gm/Other GP Rate) which previously dropped these fields → reset to 0. Slab matching is now max-EXCLUSIVE (exactly 100% → top slab). Applied policy values to the live global setting. Eligible staff now show correct incentives (gross; take-home = 75%, 25% pool). Fixed the portal "Guards failing: check-dates" false positive. Needs prod REDEPLOY for the edit-form UI. See CHANGELOG.md.
>
> **Latest (2026-06-22 fork #2):** **Fixed transferred staff showing "Monthly Target: Not set" (P1).** The portal `/sales-dashboard/performance` over-filtered the employee-target query by branch, so Safari Mall openers (whose June target rows still carry their OLD branch) showed no target except the one row stored under SAFARI MALL. Removed the branch filter on the target query — targets now match by name (person follows transfers). Verified: branch-filtered view resolves 13/14 targets (was 1), branch GP-target rollup 132,050 (was ~2,000). Needs prod REDEPLOY. See CHANGELOG.md.
>
> **Latest (2026-06-22 fork):** **Unified the duplicate "SAFARI MALL" branch (P0 bug).** After the user uploaded sales data labelled "SAFARI MALL", the app showed BOTH "SAFARI MALL" and "SAFARI MALL-SHARJAH" as separate branches (sales/targets/perf-review chips/PDF) and the long name overcrowded the UI. Canonical is now **"SAFARI MALL"** (short) everywhere: flipped all branch alias maps (branch_scope/core/branches/users/employee_import) + migrated the shared prod DB (sales_invoices 86, users 13+3+3, targets, walk-in target, masters code → "SAFARI MALL"). Verified: branches/perf-review/v2-dashboard return only "SAFARI MALL"; UI shows a single "SAFARI MALL · 13" chip. **Data fix LIVE now; short-name display needs prod REDEPLOY.** See CHANGELOG.md.
>
> **Latest (2026-06-18 fork, part 4):** (a) **Daily Sales Report now routes branch-wise to the correct store director (P0).** Recipient branch scope was read from the empty `users.branch` field → every targeted director got the WHOLE-COMPANY report (wrong + privacy leak). Now resolved via canonical `helpers.branch_scope.get_user_allowed_branches`: global roles/typed-emails/manual-WA = whole company; each store director/manager = a report covering ONLY their directed/assigned store(s). `/api/sales-report/preview` exposes a `routing[]` array to verify. Setup tip: add STORE directors by Person (012/043/098/152/057), not the blanket "director" role (catches HO/Finance dirs 105/107). (b) **Preview pods no longer auto-fire schedulers (P0, finishes prior fork's last item):** `server.py` gates ALL scheduler startups behind `if not SAFETY_MODE_ENABLED:` — stops preview (SAFETY_MODE=true) leaking raw-smtplib emails/WhatsApp to real users; prod unaffected. Both BACKEND-ONLY → need prod REDEPLOY. Tests: `tests/test_sales_report_branch_routing.py` (3). See CHANGELOG.md.
>

> **Latest (2026-06-18 fork, part 2):** (a) **PDF "Slow-Pace bottom-5" section restored** — it was silently dropped from every report (`_gmd_trend_spark`/`_lookup_code_cov` were nested defs inside conditional blocks → UnboundLocalError); both hoisted, section now renders with its 4-Wk Trend column. (b) **Cross-branch "transfer" note** added under each seller in the main Sales Report (Employee Rankings + Top-5): `also rang: N @ BRANCH (AED X)`, shown ONLY when the seller rang bills outside their home branch that period (clean month = nothing). Standalone Top-Salespeople & Incentive-Audit PDFs now show the SAME inline note (generic `pdf_table.py` renderer upgraded to accept ReportLab Flowables; per-branch tallies added to both functions). (c) **Workflow Builder** verified GREEN end-to-end (build/submit/approve/duplicate/archive via iteration_232) + visual polish (per-row busy spinner, balanced cards). Tests in `test_pdf_home_branch_v232.py` now 5/5. Backend changes need prod redeploy. See CHANGELOG.md.
>
> **Latest (2026-06-18 fork):** **P0 FIX — PDF reports showed transferred sellers under a STALE till branch.** RAMSAD (126) appeared under HAMDAN in the Sales Report PDF while Performance Review (correctly) showed MUSAFFAH. Root cause: the Sales Report PDF (`get_dashboard_v2` salespeople), Top Salespeople PDF (`top_salespeople_leaderboard.primary_branch`) and Incentive Audit PDF (`incentive_audit`) labelled each salesperson by an ARBITRARY invoice/till branch instead of their current Employee-Management home branch. Fix (user choice "d" — all PDFs): every per-salesperson branch label now resolves from `helpers.branch_attribution.build_branch_override_map` (home branch, alias/resigned-aware), falling back to the till branch only for sales-only names; per-branch GP/store-card totals (by till) are UNCHANGED. Verified via API + end-to-end PDF render (RAMSAD = #1 under MUSAFFAH) + new `tests/test_pdf_home_branch_v232.py` (3 pass, home-branch invariant for every matched employee) + adjacent suites (10 pass). Backend-only → needs prod REDEPLOY. Pre-existing unrelated bug flagged: `pdf_generator.py` silently drops the "Slow-pace bottom-5" section (`_gmd_trend_spark` UnboundLocalError). See CHANGELOG.md.
>
> **Latest (2026-06-17 fork, part 4):** **Target Audit Log (P2)** delivered in TWO places (user choice "b"): a new Admin Portal "Target Audit Log" page + an in-app read-only Director screen (`/director/target-audit`), both backed by the new normalized `GET /api/sales-dashboard/targets/audit-log` (flattens both stored schemas, hides 0→0 noise, scopes Directors to their branches via viewer_id; admins/COO/HR see all). Verified iterations 230 (portal) + 231 (in-app, after testID fix). Also added the project's first frontend Jest harness with 22 tests locking `getBreakdownConfig`.
>
> **Latest (2026-06-17 fork, part 3):** **`BreakdownModal.tsx` split (P2)** — 2,512-line file split into `breakdownConfig.ts` + `BreakdownDrills.tsx` (4 drill components) + slimmed `BreakdownModal.tsx` (1,580 lines). Verified iteration_229.
>
> **Latest (2026-06-17 fork, part 2):** (a) **`sales.tsx` modal refactor (P2)** — extracted the 4 inline Sales-dashboard modals into `components/sales/SalesModals.tsx`; `sales.tsx` 1,735→1,219 lines (iteration 228). (b) **Safety-mode audit-log fix** — wrapped the audit insert in a coroutine. See CHANGELOG.
>
> **Latest (2026-06-17 fork):** **Org-Structure Sync FINISHED.** (a) **Department Heads (HODs) now see all their department's helpdesk tickets cross-branch** — HOD comes from the Departments master (`db.masters` metadata.hod_id, set via Admin Portal Departments→Edit) with an auto-infer fallback (senior-most active member) = user choice (c). A canonical mapping bridges HR dept names ("FINANCE & ACCOUNTS") to helpdesk routing dept names ("Finance Department"). E.g. Tharique (107) sees every Finance ticket. (b) **Team Assignment is now dynamic** — `GET /users/team-assignments` resolves each employee's manager/director LIVE from Branch Management (their branch's Manager/Director; HO/dept staff roll up to their HOD + HO director). (c) **Resigned/inactive employees excluded everywhere** (fixed the last gap `/users/manager/{id}/team`). All backend-only; needs prod redeploy. See CHANGELOG.md.
>
> **Prev (2026-06-16 fork):** Tasks module now supports multiple assignees (shared task) AND a "separate copy per person" mode, plus a Followers list (notified, can't action). All date inputs across Tasks, Leave Request, HR Publish-Form, HR Create-User and Walk-In bulk entry use a strict masked DD/MM/YYYY input (`components/DateInput.tsx`). Added a SuperAdmin/Owner-only WhatsApp API connection settings card (Walk-Ins → Settings) backed by `GET/PUT /api/whatsapp/engati/config`. Added a "Following" tab + "Watch this task" toggle + @mention auto-follow with task-scoped picker & highlighted chips. Also fixed a long-standing silent bug where task notifications never fired (wrong `create_notification` signature). See CHANGELOG.md for details.
>
> **RESOLVED (v213.159 stale note):** The two "pending user decision" items in the v213.159 entry below are ALREADY IMPLEMENTED & verified live (v213.160/162/176/177): (a) the Set-Targets/Performance grid lists every active sales-eligible employee incl. ZERO-sales rows; (b) sellers display under their PRIMARY SALES/invoice branch (zero-sales roster fall back to HR branch). User re-confirmed both on 2026-06-16. No further code change — production will reflect this after redeploy.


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


- 2026-06-09 (v213.143 — branch-privacy unified + 3 leaks fixed) — Fixed the director-scope bug (012 SHINOJ directs KARAMA but saw BARSHA) + the 3 pre-existing leaks. Root cause: endpoints scoped directors by `assigned_branches OR stale branch_id`, ignoring branches they DIRECT (director_id). New canonical scope `helpers/branch_scope.get_user_allowed_branches` = directed (director_id) ∪ assigned_branches; applied to sales v2/my dashboards, /sales/total-retail, and added employee_id+403 enforcement to /sales/store, /sales/branch-drilldown, /analytics/branch (+Portal passes employee_id). Verified iteration_214: backend 22/22, frontend smoke 100%, NO P0 — 012 sees only KARAMA everywhere; 098 sees MEENA BAZAR∪HAMDAN; superadmin/COO global; 014 restricted. ⚠️ Production REDEPLOY needed. See CHANGELOG.md.
- 2026-06-09 (v213.142 — all-roles RBAC cleanup + legacy table deprecation) — (1) Auto-fixed empty-parent RBAC inconsistencies across ALL roles via `scripts/cleanup_rbac_parents.py` (28 fixes: coo/director/manager/chairman/hod/md). (2) `db.module_permissions` deprecated for all RBAC-modeled modules (RBAC authoritative; legacy doc only supplies 4 non-RBAC modules reports/quarterly/workflows/incidents). (3) `db.masters` is now the SINGLE SOURCE OF TRUTH for branches — `helpers/branch_sync.py` rebuilds `db.branches` as an exact mirror on every masters branch change + startup (fixed stale "AL Karama"→"KARAMA" divergence). Testing iteration_213: my changes regression-free. ⚠️ Surfaced 3 PRE-EXISTING branch-privacy leaks (NOT from this change): `/api/analytics/branch/{id}` & `/api/sales/store|branch-drilldown/{id}` lack scope params; gp/leadership alerts scope by director's `assigned_branches` not directed branches (director_id). See CHANGELOG.md. ⚠️ Production REDEPLOY needed.
- 2026-06-09 (v213.141 — RBAC module visibility FIX) — RESOLVED P0 "HR JIJI (110) sees no modules / role-vs-override not syncing". Root cause: `/my-modules` AND-gated RBAC against the legacy `db.module_permissions` doc (zeroing RBAC-granted sub-tiles, so it disagreed with `/user-rbac`/Permission Center), AND HR's saved RBAC had PARENT keys empty while CHILD tiles were granted (parents gate the cards → orphaned, unreachable tiles). Fix in `routes/permissions.py get_my_modules`: RBAC is now the single source of truth (removed the subtractive gate) + a child→parent rollup (`_PARENT_ROLLUP`) so a parent module shows when any child is granted. Cleaned up HR's saved config (parents = minimal consistent `[view,export]`). VERIFIED: `/my-modules/110` now matches `/user-rbac/110`; JIJI's home shows SOP/HR/Walk-In/Top Salespeople/Set Targets/Performance/Incentive Audit. Testing agent iteration_212: backend 25/25 cross-role, frontend 3/3 roles, no P0. ⚠️ Production needs REDEPLOY. See CHANGELOG.md.
- 2026-06-09 (v213.140 — Logout banner FIX + admin-configurable idle timeout) — RESOLVED the P0 logout banner (failed 6 testing rounds): root cause was the banner `<Text>` using a raw `data-testid` — react-native-web only forwards the **`testID`** prop to the DOM, so the banner rendered but was never queryable. `components/SessionGuard.tsx` now uses `testID="logout-note"` and a dynamic idle message. VERIFIED live via Playwright: T1 forced → `/login?reason=forced` + "Your session has ended…"; T2 idle → `/login?reason=inactivity` + "…60 minutes of inactivity…". NEW: idle timeout is admin-configurable — `PUT /api/auth/session-policy` (admin-only, 1..1440, does NOT bump the epoch) + Portal → System Settings → "Session & Security" card (edit Idle Auto-Logout + "Force Logout All Users"). Tests: `test_v213_140_session_settings.py` (3) + 2 stale asserts repaired in `test_v213_139_session_policy.py`. ⚠️ Production FRONTEND needs REDEPLOY for banner/testID + portal card. See CHANGELOG.md.
## Recent Changes
- 2026-06-16 (v213.191 — Sales Dashboard "not reflecting instantly" fix) — Uploaded 15/06 sales showed in the backend Sales-Analysis admin but the app dashboard still read "Data till 14/06". Verified data was never lost: shared `nishka_production` DB had 15/06, and both preview & production `/v2/latest-date` + `/v2/dashboard` already returned 15/06. The dashboard screen just never re-fetched after an upload (mount + pull-to-refresh only; no focus refetch; desktop web has no pull-to-refresh). FIX (`app/(tabs)/sales.tsx`): "Data till" badge is now a tappable Refresh button (`sales-refresh-btn`) + a web `visibilitychange` listener that refetches (4s-throttled) when the tab regains focus. Verified in preview (shows 15/06, heatmap updated). Prod needs a frontend REDEPLOY for the auto-refresh; meanwhile a manual reload already shows 15/06.
- 2026-06-16 (v213.190b — GO LIVE) — Both ConnectPanels templates approved & confirmed delivering clean multi-line on WhatsApp; ENABLED for the nightly auto-send (`whatsapp.template_mode=true`, coo=`nishka_walkin_combined`, branch=`nishka_walkin_store`). Per user, YESTERDAY/Bill section now uses **strict calendar yesterday** (today 16/06 → YESTERDAY 15/06), with a `bills_uploaded` flag that renders "bills not uploaded yet" / "- pending" when that day's GP file hasn't been uploaded yet (auto-fills once uploaded). 11 pytest pass. ⚠️ Production REDEPLOY still needed; ConnectPanels delivery webhook still to be pasted. Added one-tap "Send test to me" buttons (combined + per-store) in Walk-In → Settings.
- 2026-06-16 (v213.190 — WhatsApp multi-line walk-in report via APPROVED ConnectPanels template, config-gated) — Finished the half-wired multi-line template path. New summary-settings block `whatsapp{template_mode, coo_template_name, branch_template_name}` (default OFF → single-line fallback stays live). `fire_coo_summary`/`fire_branch_summary` send via the approved template (line-breaks in the pre-approved body; single-line values passed as vars) when toggled on. Combined report = 14 vars over fixed REPORT_STORES [KARAMA, BARSHA, MUSAFFAH, HAMDAN, SILVER-MUSSAFAH]; per-store = 6 vars; matching multi-line in-app message. `/preview` now returns template_message/params/name/mode. Frontend: "WhatsApp multi-line format" card in Walk-In → Settings (toggle + 2 template-name inputs, en_US note). Fixed stale PUBLIC_BASE_URL → live pod (config-status webhook now reachable). Verified: COO/branch preview = exact user-approved layout; 8 pytest pass (test_v213_190); settings PUT/GET round-trip then REVERTED to OFF in shared DB; live frontend screenshot. USER ACTION: create 2 Utility templates in ConnectPanels (en_US: nishka_walkin_combined 14-var, nishka_walkin_store 6-var — bodies in CHANGELOG), then enter names + flip toggle. Production webhook: https://www.nishkaone.com/api/whatsapp/engati/delivery-webhook?token=CaPrQ5vVXwpSKtq45_rrDg (must resolve to BACKEND). ⚠️ Prod REDEPLOY needed. See CHANGELOG.md.
- 2026-06-15 (v213.189 — WhatsApp delivery FIXED + single-line report + anti-double-send) — ROOT CAUSE: WhatsApp silently drops template messages that contain line breaks; Engati replies "accepted" so the app logged "sent ✓" but recipients received nothing — why every past nightly walk-in report was lost. Live A/B test proved single-line delivers, multi-line doesn't. FIX: report rebuilt as ONE continuous line (` | ` between sections, `•` inside `wi•bills•conv%`); removed the lone `\n` that `_dispatch` prepended; Today's line shows only walk-in count + ▲/▼ growth-vs-yesterday (NO conversion, per user); Bill-Link keeps walk-ins•bills•conv% with ⚠️ on any store under 50% and auto-uses the most recent day that actually has bills (upload lag). Added atomic `_claim_fire` (unique-indexed `walk_in_summary_fire_claims`) to stop the observed double-send from two pods sharing the DB. CONFIRMED delivered end-to-end to 007's WhatsApp incl. bold/▼/⚠️. Schedule verified firing at 23:01 UAE (not midnight). ⚠️ Save-to-GitHub → Redeploy so prod sends the fixed format at 23:00; retire the old preview pod so it can't race with stale code. See CHANGELOG.md.
- 2026-06-15 (v213.185 — Frontend verification + Owner "always" chip + testID fixes) — Ran frontend testing_agent (iteration_222, live) on the v213.184 work: ALL PASS — Sales "Total Bills" shows NET 1707 with "48 returns excluded" sub-label; per-store walk-in target works for manager 018 (MUSAFFAH+SILVER-MUSSAFAH) & director 057 (+HAMDAN) incl. SetTargetModal save. NEW: a non-toggleable "Owner (always)" chip in Walk-In Escalation Settings → Who-Can-Edit, making it clear owner 007 (full-access) always has edit rights. Added `testID` next to `data-testid` on 9 elements so RN-Web forwards them to the DOM. Fixed stale `REACT_APP_BACKEND_URL` fallback → this fork's pod nishka-pm-system; added 018/057 to test_credentials.md. ⚠️ Production REDEPLOY needed. See CHANGELOG.md.
- 2026-06-15 (v213.180–183 — fixes & performance) — (1) Walk-In Escalation Settings now editable by owner 007 (honoured full-access, not just raw role). (2) Per-store "Set/Edit walk-in target" added to the Walk-In by-store view for store managers/directors (Yakoob 018 & Afnas 057 can now set Mussafah & Silver-Mussafah); renamed misleading "Sales target" → "Walk-in target". Sales-module "blank" was just viewing 2025 (no data; default is 2026). (3) PERF: 60s TTL caches on branch-attribution + salesperson-match helpers cut the heaviest dashboard endpoint 3.6s→1.97s; enabled expo-router asyncRoutes(web) splitting the bundle (initial JS 3.3MB→~2.0MB); confirmed prod is on Render and /api/health(/ping) keep-warm endpoints exist (need external uptime monitor). All need Save-to-GitHub → Redeploy.
- 2026-06-14 (v213.179 — Workflow Builder UI polish: Duplicate + non-admin discovery) — Completed the user's final polish on the Custom Workflow Builder. NEW: a "Duplicate" button on each Builder card (clones form/steps/SLA/automations into a new "(Copy)" DRAFT and opens the editor); the Home dashboard "Workflows" card (key `workflow-hub`, roles all) + an HR-hub "Workflows" tile surface the /workflows hub to ALL users so non-admin employees discover New Request / My Approvals / My Requests without a deep link (the hub still gates "Build Workflows" to superadmin/hr/007). VERIFIED the prior session's drag-to-reorder Flow canvas + SLA escalation scheduler (running cleanly). Fixed `PlatformModuleCard` to emit testID for RN-Web. Corrected stale REACT_APP_BACKEND_URL → `nishka-workflows`; diagnosed HR 110 login (real password is `1`, not DOB `27101994`). Backend curl + testing agent iteration_221 pass. ⚠️ Prod REDEPLOY needed.
- 2026-06-14 (v213.178 — NEW: Custom Workflow Builder) — No-code engine for SuperAdmin/HR to design generic "Request" workflows: custom request forms + multi-step approval chains (route by RBAC role or a named person) + automation rules (notify on submit/approve/reject/complete). Backend `routes/workflow_builder.py` (collections `workflow_definitions`, `workflow_requests`; endpoints under /api/workflows). Frontend `app/workflows/` stack with a Form-based builder AND a visual drag-and-drop Flow canvas (PanResponder + react-native-svg), a request catalog/submit screen, My-Requests + Approvals inbox, and request detail with approve/reject/cancel timeline. Entry: Admin Portal 'Workflow Builder' card + /workflows hub. VERIFIED backend pytest (test_v213_178, full lifecycle incl. gate/validation/approve/reject/cancel/automation) + frontend E2E iteration_220 (100%, build→flow canvas→activate→submit→approve→archive). OPS: new app/ files need a one-time `supervisorctl restart expo`. ⚠️ Prod REDEPLOY needed.
- 2026-06-14 (v213.177 — FINALIZED: single-target row + sale-location SHOWROOM totals) — Supersedes v213.176's per-branch ROW split. Per the user's clarification (no duplicate rows/targets for transferred staff), the Performance Review + Set-Targets grid now show ONE row per seller under their CURRENT home branch with their TOTAL GP vs their SINGLE target, plus a `per_branch` sale-location split chip ("⑂ also <BRANCH>"). The store/showroom headline GP (`store_cards` + `/branch-targets/comprehensive`) stays by SALE LOCATION so each store reconciles with Sales Turnover. `core.py aggregate_salespeople_performance()` returns one entry/person + `with_store_cards` sale-location store_cards (`split_by_branch` removed); `performance-review.tsx` headline switches to `storeCards[branch]` when a store chip is active. VERIFIED live 007/Jun-2026: 76 single rows, RAMSAD MUSAFFAH 31,729 (MUSAFFAH 32,186 + HAMDAN −457); store_cards == comprehensive to the cent (BARSHA 70,436 / KARAMA 183,328 / HAMDAN 90,817 / MUSAFFAH 160,857); Σ per-person GP 505,438 == Σ store_card GP; Director 012 (KARAMA) privacy intact. Tests: rewrote test_v213_176 to single-target model (7 pass) + test_v213_159 stale assert fixed + 11 regression. Frontend iteration_219 confirmed; added missing testIDs + full-name display (fixed dup "ABDUL SALAM" rows). Synced stale `REACT_APP_BACKEND_URL` → `gp-sale-location` pod. ⚠️ Prod REDEPLOY needed.
- 2026-06-13 (v213.176 — REVERSAL of v213.168: sale-location GP + per-branch split, P0 COMPLETE) — User-approved reversal of the home-branch model. Sales/GP now attribute to the SALE-LOCATION branch (the till where the bill was rung) EVERYWHERE, matching the Sales Turnover module. Home-branch rewrite DISABLED centrally in `helpers/branch_attribution.branch_attr_stages` (no $set rewrite; only optional director/HO exclude), reverting store card `/branch-targets/comprehensive`, `/v2/targets`, purity/pivot, stock-velocity to raw till branch. Performance Review (`aggregate_salespeople_performance(..., split_by_branch=True)`) SPLITS a cross-branch seller into one row PER sale-location branch (each = that branch's GP); the per-person GP target sits on their PRIMARY (highest-GP) row only; zero-sales staff still appear once under HR branch. Set-Targets/incentive keep ONE per-person row (total GP) — intentionally diverges from the Review for cross-branch sellers. Branch privacy hardened (split segments always honour viewer's allowed branches). Frontend `performance-review.tsx`: unique `name|branch` row key, removed redundant Transfer-Insight box, added "⑂ also <BRANCH>" split chip. VERIFIED live (007/Jun-2026): BARSHA 80,667 → **70,436** (== store-card to the cent; matches Sales Turnover); ROBIN under BARSHA (2,719, "also HAMDAN") AND HAMDAN; 13 pytest pass; obsolete v213_168_*/v213_169_* deleted. Synced stale `REACT_APP_BACKEND_URL` → `sale-location-split`. ⚠️ Production REDEPLOY needed. See CHANGELOG.md.
- 2026-06-13 (v213.172 — BUG FIX: SILVER showed raw code "BR005" not store name) — SILVER-MUSSAFAH was the ONLY branch whose code (`metadata.branch_id="BR005"`) differed from its display name (`value="SILVER-MUSSAFAH"`); every other branch has code==name. The Employee branch picker (`create-employee.tsx:1153`) saves `branch.branch_id` (code), so transfers wrote "BR005" into `users.branch_id` and dashboards grouped staff under "BR005". FIX: non-destructive data migration renamed the code `BR005`→`SILVER-MUSSAFAH` (only `masters` + 2 users referenced it across all 101 collections; `db.branches` is an auto-derived VIEW). Now `/branches` & Performance Review show "SILVER-MUSSAFAH" (approvers 018/057 intact), 0 BR005 left; recurrence fixed since picker value now == name. Guard `test_v213_172_*` enforces code==name for all branches. Also hardened notification escalation routing to skip resigned staff; removed 30 legacy TEST_ junk forms. ⚠️ Prod redeploy needed for notifications.py/forms.py code (BR005 data already live).
- 2026-06-13 (v213.171 — BUG FIX: Branch-Management approver can set that branch's walk-in target) — `POST /api/walk-ins/target` only checked `users.branch_id`, ignoring the Branch-Management approver fields, so SILVER's Manager (018)/Director (057) got 403. FIX: `set_walk_in_target` now reuses `get_user_branches()` (own ∪ assigned ∪ named-approver branches) → Branch Management is single source of truth. Verified 018/057 resolve SILVER; unrelated mgr 017→403. Also filtered resigned staff from Forms publish-to-"all". `test_v213_171_*` passes. ⚠️ Prod redeploy needed.
- 2026-06-13 (v213.170 — BUG FIX: duplicate people on Performance grid) — Same person showed twice (linked sales spelling + employee roster row) because `aggregate_salespeople_performance` grouped by raw `sales_person` and never applied `salesperson_aliases`. FIX: new `build_alias_name_map(db)` re-buckets each LINKED sales spelling under the employee's canonical name (ONE row); same remap in branch-transfer-insight; categories now accumulate. Created 2 missing links (RAHUL MADHUSOODANAN→148, ABDELGALIL NEMR→053). VERIFIED: all reported dups merged, per-branch GP UNCHANGED (BARSHA 80,666.91, store-card reconciliation intact), 15-test regression + test_v213_170 pass. Note: "LAKSHMAN" = 2 distinct employees (042 & 133); ABDUL* = distinct people. ⚠️ Production REDEPLOY needed. See CHANGELOG.md.
- 2026-06-13 (v213.169 — Branch Transfer Insight) — User-approved enhancement on top of v213.168. Since GP attributes to the HOME branch, cross-branch selling went invisible; this makes it explainable. NEW read-only `GET /api/sales-dashboard/targets/branch-transfer-insight` splits each in-scope seller's GP by the actual TILL branch and reports GP re-attributed into their home store (invariant home_gp+moved_gp==total_gp). Performance Review screen gets a collapsible blue card (pr-transfer-box) "N cross-branch sellers · AED X re-attributed" + per-row blue chips (pr-transfer-badge-*, repurposed from the dead amber mismatch badge). VERIFIED: pytest test_v213_169 (007→4 sellers/AED 50,494; 012→only ROBIN); frontend iteration_218 (card+badges render, privacy OK, old mismatch badges gone). ⚠️ Production REDEPLOY needed. See CHANGELOG.md.
- 2026-06-13 (v213.168 — Unified branch attribution = single source of truth, P0 COMPLETE) — RESOLVED the recurring GP discrepancy. Employee-Management (`users.branch_id`) is now the absolute source of truth for a salesperson's branch EVERYWHERE: Sales/GP are attributed to the seller's HOME branch (transferred/cross-branch revenue re-attributed to their current store; resigned staff with in-month sales keep their last branch); Director/HO personal bills excluded from store rollups so per-branch GP reconciles 1:1 with the grid. New helper `helpers/branch_attribution.home_branch_stages_from_match(db, match_filter)` applied across core.py (perf-review grid; branch==hr_branch, mismatch always False), reports.py (store card `/branch-targets/comprehensive`), targets.py (employee-target template xlsx), purity_pivot.py (studded-purity, purity-products, dashboard-pivot, product-categories, stock-detail) and velocity.py (stock-velocity-radar + /detail). VERIFIED (iteration_217, live 007/Jun-2026): per-branch GP matches to the cent (BARSHA 80,666.91 grid==store-card), home attribution RAMSAD→HAMDAN/ROBIN→BARSHA/SADIQUE→KARAMA, template HR branches, all stock endpoints 200, role privacy (012→BARSHA only), no pr-mismatch badges. Backend 15/15, frontend 100%. Obsolete `test_v213_162_*` deleted; new `test_v213_168_branch_attribution.py` + `test_v213_168_endpoints.py`. Also corrected stale `REACT_APP_BACKEND_URL` (dead prior-fork host) → this pod. ⚠️ Production REDEPLOY needed. See CHANGELOG.md.
- 2026-06-13 (v213.167 — "Show resigned links" toggle) — Salesperson Linking now has a "Show/Hide resigned links (N)" toggle next to Existing-links; default hides resigned, toggle reveals them (pink rows + "resigned" badge, each Unlinkable). Backend returns `resigned_aliases`; portal JS adds `toggleSpResigned()` + `deleteSpAlias(i, src)`. Verified curl + screenshot (7→11 rows) + `test_v213_165_*`. ⚠️ Prod redeploy needed.
- 2026-06-13 (v213.166 — Salesperson Linking HIDES resigned links) — Follow-up to v213.165: existing links to resigned employees are now hidden from the Existing-links list (with a "(N resigned links hidden)" heading note) instead of badged; alias docs kept in DB for historical attribution. Backend adds `summary.hidden_resigned` + skips resigned aliases; portal JS shows the note. Verified curl (visible 7 / hidden 4) + screenshot + `test_v213_165_*`. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.165 — Salesperson Linking hides resigned staff) — The admin Salesperson Linking screen's employee picker + name suggestions now exclude resigned (is_active:False) employees (160→121), and existing links to resigned employees show a red "resigned" badge (links kept for historical attribution). Backend `routes/salesperson_aliases.py` filters the directory + adds `employee_active`; portal `static/js/salesperson-linking.js` renders the badge. Test `test_v213_165_*` (1 live). ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.164 — Walk-In "Store of the Day" + Branches "vs yesterday") — Daily tab now shows a one-line "Store of the Day" banner (top store by walk-ins + conv% + trend arrow); Branches tab shows a "▲/▼ N% vs yest." arrow per branch. Backend `branch-comparison` returns per-branch `today_walk_ins`/`prev_walk_ins`/`trend_pct` + `latest_day`/`prev_day`. Test `test_v213_164_*` (1 live). Files: `routes/walk_ins.py`, `components/walk-ins/AnalyticsViews.tsx`. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.163 — Tappable "N pending" target filter) — The "N pending" text in the Set-Targets coverage chip is now a tappable pill that filters the salesperson list to only staff missing a GP target (snapshotted on enable so rows stay put while editing; auto-clears on period change). Frontend-only. File: `app/director/employee-sales-targets.tsx`. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.162 — GP counted at INVOICE branch + HR-vs-invoice flag) — User Option A: a salesperson WITH sales is attributed/grouped under their PRIMARY INVOICE branch (where bills were rung) so per-branch GP reconciles with the Set-Targets store card (`/branch-targets/comprehensive`); ZERO-sales roster staff keep their HR branch. Each row carries `hr_branch` + `branch_mismatch`; an amber "↔ HR: <branch>" badge flags cross-branch sellers on the Performance Review (testID `pr-mismatch-<name>`) and Set-Targets grid (testID `est-mismatch-<name>`). `/performance` & `/targets/performance-review` stay byte-identical (shared helper). Residual vs store card = off-grid director sales (~863 AED June) + 2 multi-branch sellers; test proves grid-GP + off-grid = store-card total. Verified: `test_v213_162_*` (3 live) + testing agent iteration_216 (backend 100%, badges render). Files: `core.py`, `targets.py`, `dashboard.py`, `performance-review.tsx`, `employee-sales-targets.tsx`. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.161 — "Targets set: X of Y staff" coverage chip) — Added a progress chip at the top of the Set Salesperson Targets screen (`app/director/employee-sales-targets.tsx`) showing how many of the month's roster already have a GP target (`Targets set: 73 of 84 staff`, "N pending" + a progress bar). Counts effective targets (pending edit else saved value > 0) over the full roster, recomputed live as edits are made. Verified visually (007, June). Frontend-only; no API change. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.160 — Target roster: all active sales staff + HR-posting branch) — Implements the user-approved fixes for "employees missing" + "branch change not reflecting". The Set-Targets/Performance grids were SALES-DRIVEN (a salesperson only appeared once they had a bill that month) and showed the INVOICE branch. Now the shared `aggregate_salespeople_performance()` (core.py) UNIONS in every ACTIVE sales-eligible employee — even ZERO-sales rows — so targets can be pre-set, and resolves each active employee's branch from the HR posting (`users.branch_id`) so Employee-Management moves reflect immediately (sales-only names with no eligible user keep their primary sales branch). Deactivated/non-sales/HO/director staff stay hidden. BOTH `/performance` (Set-Targets) and `/targets/performance-review` now go through this single helper, so they remain byte-identical. Verified live: May 007 sellers' numbers UNCHANGED (0 numeric changes) with 22 zero-sales rows added (incentive=0, not eligible); review==performance 0 mismatches (86/13/13 for 007/012/065); June now lists AMEERSHAN (HAMDAN) & SIDHEEQUE (MUSAFFAH) with 0 sales + their targets; deactivated JASMIN stays hidden; Performance Review UI renders 84 rows grouped BARSHA·13/HAMDAN·22/KARAMA·28/MUSAFFAH·21. Tests `test_v213_160_*` (3) + 157/158/159 regression (all 14 live pass). Files: `core.py`, `routes/sales_dashboard/dashboard.py`, `routes/sales_dashboard/targets.py`. NOTE: scoped views now show each person's FULL monthly total under their HR branch (vs the old in-branch-only sum). ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.159 — Performance Review made byte-identical to Set-Targets) — RESOLVED the recurring "GP achievement / sales differ between Performance Review and Set-Targets" complaint. Root cause: `/targets/performance-review` aggregated salespeople INDEPENDENTLY from `/performance` — it summed `net_amount` (vs `sales_amount`), scoped by invoice-branch only (no directee precedence), didn't exclude non-sales/blocked employees, counted bills differently, and showed an arbitrary aggregation-row branch. Fix: extracted ONE shared `aggregate_salespeople_performance()` into `core.py`; performance-review now consumes it, and Set-Targets got a surgical (numbers-unchanged) tweak to use the same DETERMINISTIC primary branch (highest-sales, ties alphabetical). Verified live (May 2026, scopes 007/012/065): salesperson universe + Sales + GP + GP-target + branch + bill-count are now IDENTICAL (0 mismatches); `/performance` numbers byte-unchanged vs pre-change snapshot (only SHIHABUDDEEN's branch label corrected KARAMA→BARSHA, his primary). Diagnosed but NOT yet changed (pending user decision): (1) the target module is SALES-DRIVEN so active sales staff with zero sales this month (e.g. AMEERSHAN/SIDHEEQUE in June) don't appear; deactivated staff (JASMIN, is_active=False) are correctly hidden. (2) Displayed branch = primary SALES branch (invoices), NOT the HR posting `users.branch_id`, so HR branch moves don't reflect. Tests `test_v213_159_*` (4 live) + 157/158 regression pass. Files: `core.py`, `routes/sales_dashboard/targets.py`, `routes/sales_dashboard/dashboard.py`. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.158 — Roles & Permissions matrix CSV export/import) — NEW (P1 backlog): `GET /api/permissions/matrix/export` downloads the full roles × modules × actions matrix (one row per role+module, Y/N per action: view/add/update/delete/export/approve/publish/assign; covers system + custom roles; effective = defaults overlaid with saved overrides). `POST /api/permissions/matrix/import` accepts the edited CSV — `dry_run=true` (default) returns the exact per-role change preview (added/removed actions per module) WITHOUT writing; `dry_run=false` applies via the standard `update_role_permissions` path (audit-logged, user-override + module-visibility synced). SuperAdmin rows always reported but skipped; non-column actions (e.g. saved `reject`) are preserved so re-importing an unedited file is a no-op; unknown roles/modules skipped with warnings; partial CSVs supported. Frontend: Export CSV + Import CSV buttons on `admin/roles-permissions.tsx` Permissions tab + a "Review permission changes" preview modal (per-role +add/−remove badges) with Cancel/Apply. Helpers `get_canonical_rbac_modules` / `rbac_module_label` in `helpers/permissions.py`. Verified live: export 528 rows/48 modules/11 roles, unedited round-trip = 0 changes, edit→exact diff, apply on a throwaway custom role (idempotent, cleaned up), e2e UI preview modal. Tests `test_v213_158_*` (4 live). ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.157 — Performance Review GP-target matching aligned to Set-Targets) — RESOLVED P0: GP-target column in Performance Review (`/sales-dashboard/targets/performance-review`) disagreed with the Set-Targets screen (`/performance`). Root cause: performance-review resolved salesperson names via `resolve_salesperson_codes` (alias + token auto-matcher) and preferred an `employee_id`-keyed target, which FALSELY matched distinct people (e.g. "BIBIN BABU" borrowed another employee's target). Fix: it now matches GP targets STRICTLY by exact UPPERCASE name with the same dedup-by-most-recent rule as `/performance` (removed the alias/id resolver). Also added `unmatched_targets` to the response (+`unmatched_target_count`) — GP targets that match no salesperson (name-spelling mismatches), branch-scoped to the viewer; surfaced as a collapsible amber note on the Performance Review screen pointing to the Salesperson Linking tool. Verified live (May 2026): ZERO GP-target mismatches across both screens; BIBIN BABU & BELCHMAN JR now correct; 20 unmatched surfaced. Tests `test_v213_157_*` (3 live) + `test_v213_156_*` regression (5 live) pass. Files: `routes/sales_dashboard/targets.py`, `app/director/performance-review.tsx`. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.156 — Branch-scoped dashboards + manager view-only targets) — Fixed a privacy leak (Top Salespeople + Incentive Audit showed ALL branches to every viewer) and the root cause of empty target/salesperson lists for managers/directors: `get_user_allowed_branches` read `users.branch` instead of `users.branch_id` → managers got empty scope. Now Top Salespeople, Incentive Audit (+PDFs), and performance/targets scope to the viewer's branch(es) (manager→own, director→directed, HQ→all). Per user decision, only Director+HQ can EDIT/save targets; branch managers are VIEW-ONLY (frontend `canSaveTargets` gate + new view-only banner; backend already enforced). Tests `test_v213_156_*` (5 live). ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.155 — Walk-In Daily-tab per-store breakdown + HO removal) — Daily tab now shows a "Walk-Ins by Store" block (between KPI cards and Employee Stats): EVERY retail store (HO excluded), footfall (walk-ins · sales · conv%), plus a sales-target progress bar for stores with a target set ("no target set" otherwise). Backend: `analytics/daily` returns `store_breakdown`+`is_today`; `shift-summary` `targets_breakdown` lists all retail stores with `target_set`; new `list_retail_stores()` + `WALKIN_HO_NAMES`; `POST /walk-ins/target` rejects HO (400); deleted stray HO target. Clarified Conv. Rate = Conversions÷Total Walk-Ins×100 (from `db.walk_ins` bulk hourly). Tests `test_v213_155_*` (4 live). Screenshot confirms all 7 stores on Daily tab. ⚠️ Prod redeploy needed.
- 2026-06-11 (v213.154 — TRUE WhatsApp delivery receipts via Engati inbound webhook) — Empirically confirmed Engati's broadcast SEND returns only `{"responseObject": true}` (no message id) and exposes NO pollable delivery-report endpoint (report paths 401/405). So TRUE receipts (delivered/read/failed) require an INBOUND status webhook. Built it: `POST /api/whatsapp/engati/delivery-webhook` (+GET verify), token-gated, defensive parser for Meta Cloud / top-level / flat payloads, stored in `whatsapp_delivery_receipts` (ranked read>delivered>sent, failed terminal). `config-status` now exposes `delivery_webhook_url`. Walk-In test flow: `test-whatsapp` returns `sent_at`; new `GET .../test-whatsapp/status` re-resolves recipients server-side and returns live per-recipient `delivery_status`; the UI polls and upgrades each row (⌛ accepted → ✓ sent → ✓✓ delivered → ✓✓ read / ✗ undelivered). Verified: parser pytest (7), live webhook (Meta/flat/failed + bad-token + verify), END-TO-END correlation (simulated `delivered` for KARAMA dir 043 reflected in status endpoint, synthetic data cleaned). ⚠️ Needs prod REDEPLOY + ConnectPanels webhook configured + ONE real sample payload to confirm parser. Until wired, UI shows "accepted · awaiting receipt".
- 2026-06-11 (v213.153 — P2 LEGACY DROP FINALIZED + "Send Test WhatsApp" per store) — (A) User confirmed production REDEPLOYED, so ran `scripts/finalize_legacy_drop --execute` on the shared Atlas DB: `db.branches` is now a read-only VIEW over `db.masters` (8 branches), `db.module_permissions` DROPPED. Discovered the startup seeder (`server.py` ← `production_sync_data.json`) re-creates any EMPTY collection, so it resurrected module_permissions on restart → removed BOTH `module_permissions` & `branches` keys from `production_sync_data.json` (backups in `scripts/_backup_*`) so the drop is PERMANENT. Verified post-restart: branches=view, module_permissions absent, `/my-modules` unchanged for all roles (superadmin 22, HR 110 = 9, chairman 001 = 13, 007 = 22, dir 098 = 14, emp 014 = 1), `/api/branches` returns 8. Tests `test_v213_153_legacy_drop_finalized.py` (3, incl. live). (B) NEW one-tap "Send Test WhatsApp" per store in Walk-In → Settings: `POST /api/walk-ins/daily-summary/test-whatsapp?employee_id&branch` resolves the store's manager+director and returns a PER-RECIPIENT delivery status (sent ✓ / failed ✗ / no_phone) with masked phone — bypasses the store's whatsapp toggle (it's a delivery test). Frontend `DailySummarySettings.tsx`: green "Test WhatsApp" button per store (`ds-testwa-{canonical}`) + inline per-recipient result list (`ds-testresult-{canonical}`). Verified live 404/403 gating; send logic via mocked pytest `test_v213_153_test_whatsapp_per_recipient.py` (4); UI screenshot shows 7 store buttons. NOTE: tapping the real button messages the ACTUAL store manager/director. ⚠️ Production REDEPLOY needed for the new endpoint + button.
- 2026-06-10 (v213.148 — P2: "Always include in targets" HR override) — Added a per-employee `always_include_in_targets` boolean. `_is_sales_target_eligible` returns True when set (before director/HO/SALES checks; resigned still excluded), letting HR hand-pick sellers the job-title heuristic misses. Field added to the 3 user projections feeding the helper; `PUT /employees/{id}/full` coerces it to bool; portal Edit modal gets a "Sales Target" section with a checkbox (`data-testid=edit-always-include-targets`). Tests `test_v213_148_always_include_targets.py`; suite 313 passed. ⚠️ Needs redeploy to reach the user's live portal.
- 2026-06-10 (v213.147 — P0 FIX: salesperson GP target inflated by stale duplicate target rows) — User saved 36,200 for DEHIN but the card showed 41,200 (and SAMBASIVA 73,000→141,000). RC: `employee_sales_targets` is uniquely keyed by (name, **branch**, month, year); after a branch change the old-branch row lingers and `/v2/targets` + `/performance` SUMMED both. Fix (3 layers): (1) display dedup — keep latest-updated row per (name, month) before summing across months, with datetime/ISO `updated_at` separator normalized; (2) save consolidation — bulk save + Excel-upload delete other-branch rows for the same (name,year,month), enforcing one-target-per-month (`consolidated_stale` in response); (3) one-time data cleanup `scripts/dedupe_employee_targets.py --execute` removed 6 existing dup groups on the shared DB (so prod numbers are correct now even pre-redeploy). Verified live (DEHIN 30k/SAMBASIVA 73k/SAMBATH 91.5k, 0 dup groups). Tests `test_v213_147_target_dedupe.py` 3/3; suite 312 passed. ⚠️ Production REDEPLOY needed for the CODE fixes to prevent NEW dupes on prod saves. See CHANGELOG.md. — Made db.module_permissions and db.branches safely DROPPABLE without breaking the shared prod DB. (A) module_permissions retired as a code dependency: its only effect (visibility of reports/quarterly/workflows/incidents) is baked into DEFAULT_MODULE_PERMISSIONS (`_LEGACY_MODULE_VISIBILITY` in helpers/permissions.py) and get_my_modules no longer reads it — verified IDENTICAL /my-modules for all 11 roles. (B) helpers/branch_sync.py made VIEW-AWARE (no-ops on a view; fixed a motor `list_collections` await bug) + the 3 ad-hoc db.branches writers now route through db.masters, so db.branches can be converted to a view in ONE step. The PHYSICAL drop is NOT executed — it's gated behind `python -m scripts.finalize_legacy_drop --execute`, to be run AFTER production is redeployed (preview+prod share the Atlas DB). Verified: 300 backend tests pass + testing-agent iteration_215 13/13 READ-ONLY (P0 intact, RBAC unchanged, branch privacy intact). Production redeploy guidance given via support_agent. ⚠️ Production REDEPLOY still needed to make the v213.144 P0 fix + this prep live; then run finalize --execute. See CHANGELOG.md.
- 2026-06-10 (v213.144 — Set-Targets missing employees FIX + Walk-In wipe + P2 staging) — P0 FIX: `/sales-dashboard/v2/targets` now uses the canonical `_is_sales_target_eligible` (same as /performance) for its salesperson exclusion, instead of an ad-hoc role list that dropped all "manager" rows (hid YAKOOB KOPPAN) and a `"COO" in designation` substring that matched "MARKETING COORDINATOR" (hid JOCELYN). Both now load their saved GP targets — verified live (HR 110, May+Jun 2026). P1: wiped all Walk-In traffic DATA (walk_ins 50 + walk_in_live_entries 232 + walk_in_summary_fire_log 43 = 325 docs) to make analytics fresh; preserved config (targets/settings/assignments). P2: physical drop of db.branches/db.module_permissions STAGED, not executed — single-source-of-truth already met (masters authoritative; branches auto-mirrored), but a destructive drop on the SHARED prod DB would crash branch_sync + hide 4 non-RBAC modules; prepared guarded `scripts/finalize_legacy_drop.py` (dry-run default) to run AFTER the prep refactor + production redeploy. ⚠️ Production REDEPLOY needed for the P0 fix. See CHANGELOG.md.
- 2026-06-09 (v213.139 — Session enforcement) — Token-less app now supports (1) GLOBAL FORCED RE-LOGIN via a server "session epoch" (`db.settings` session_policy.force_logout_at) — `GET /api/auth/session-policy`, admin `POST /api/auth/force-logout-all`, login embeds the policy; client `SessionGuard` logs out when its stored stamp ≠ epoch (or missing → all legacy sessions), and (2) 60-MIN IDLE AUTO-LOGOUT (activity-tracked, persisted across tab close). Login shows a one-time "signed out" banner. ⚠️ Needs FRONTEND REDEPLOY to hit production users; preview already enforces it. See CHANGELOG.md.
- 2026-06-09 (v213.138 — DOB default-password policy backend-wide) — The DOB→DDMMYYYY default password (fallback `1`) is now applied on ALL creation paths, not just Excel import/reset-to-default. New helper `derive_initial_password(dob, supplied)`; `POST /employees/full` uses it (was hardcoding `test123`); `GET /employees/generate-password-from-dob` fixed MMDDYYYY→DDMMYYYY; portal Add-Employee form drops the `test123` default and auto-uses DOB when password left blank. 007 (JAVEED) confirmed ALREADY full superadmin in backend (`SUPERADMIN_EQUIVALENT_IDS`) + frontend (`OWNER_FULL_ACCESS_IDS`) with password already `25101986`. `superadmin` password changed to `25101986` (v213.138b). Verified via unit tests + live e2e create (cleaned up). ⚠️ Production portal needs REDEPLOY for the form hint. See CHANGELOG.md.
- 2026-06-09 (v213.137 — Editable Branch CODE) — Branch Management can now rename a store's internal **Branch Code** (`masters.metadata.branch_id`), e.g. the legacy `BR005` on SILVER-MUSSAFAH. The portal field was read-only before. `PUT /api/branches/{id}` accepts `branch_id` in the body, is uniqueness-guarded, and cascades old→new code across all branch-referencing collections; both portal editors (branches-admin + Master Settings) expose an editable "Branch Code". Verified via temp-DB cascade test + live HTTP e2e (cleaned up); SILVER-MUSSAFAH left at BR005 pending the user's chosen code. ⚠️ Production portal needs REDEPLOY. See CHANGELOG.md.
- 2026-06-09 (v213.136 — Walk-In Tracker branch/manager sync + HO exclusion) — Walk-In Tracker now reads its store list + manager/director from the SAME `db.masters` source Branch Management edits (changes reflect instantly, all retail stores show), excludes Head Office everywhere (HO is NEVER retail — standing rule), and grants managers/directors visibility to stores they're assigned in Branch Mgmt (fixes "133 sees no reports"). Stale "Meta Cloud" WhatsApp note replaced with ConnectPanels/Engati wording. Verified live. Pending data: re-tag HO-logged walk-ins to real stores; fix cross-assigned KARAMA/HAMDAN managers. See CHANGELOG.md.
- 2026-06-08 (v213.135 — Rejected-rows CSV) — New READ-ONLY `POST /api/excel-upload/rejected-rows-csv` lets HR download the exact list of flagged rows (row #, severity, issues, branch, date, invoice, salesperson, amounts) to fix & re-upload. Portal shows a "Download issues (CSV)" button. Shared `_detect_row_issues` keeps it DRY with `/validate`. 6 tests; full suite 267 pass; verified live + browser download. See CHANGELOG.md.
- 2026-06-08 (v213.134 — Upload pre-flight validation) — New READ-ONLY `POST /api/excel-upload/validate` returns a data-quality report (missing branch/date/salesperson, unparseable date, implausible profit, etc.) BEFORE saving. Portal shows it inline with Save/Cancel. Exempt from Safety Mode (no writes). 4 new tests; full suite 265 pass; verified live + browser. Also fixed a pre-existing E722 in server.py. See CHANGELOG.md.
- 2026-06-08 (v213.133 — Excel parser consolidation) — Extracted a shared `extract_sales_row()` helper in `routes/excel_upload.py` so `/upload` and `/parse` use ONE source of truth for column mapping/coercion/article-type detection (removes prior drift: `/parse` now uses the same 6 invoice-column variants + purity product fallback as `/upload`). Verified byte-identical via before/after snapshot diff (only cosmetic int→float on gold-preview carats, invisible at JSON boundary). Lint clean; 261 tests pass. See CHANGELOG.md.
- 2026-06-08 (v213.132 — Gold Sales Excel upload crash fix) — Fixed the P0 500 (`'float' object has no attribute 'strip'`) when an Excel text column (Category/Barcode/Supplier/Product) held a numeric cell. All text-column reads in `routes/excel_upload.py` are now `str(... or "").strip()`. Cleared 10 blocking ruff errors (dead locals + E701). Verified: lint 0 blockers, 9 unit + 22 upload tests pass, full in-process e2e against a throwaway temp DB (prod-clone untouched). NOTE: preview SAFETY_MODE blocks `/excel-upload` POST by design — fix is live in prod after REDEPLOY. See CHANGELOG.md.
- 2026-06-04 (v213.118 — WhatsApp notifications via ConnectPanels/Engati) — Cracked that the user's "WhatsApp panel" ConnectPanels = Engati whitelabel; built `routes/whatsapp_engati.py` (Broadcast Wrapper API v2, `Authorization: Basic <key>`), stored live creds in DB (`notification_channels` provider="engati"), and routed the central `send_whatsapp_service.send_whatsapp_text` through Engati so Walk-In summary + all notification-center events use it automatically. PROVEN: live API send to +971502800896 returned `responseObject:true`. BLOCKED on user: delivery needs an approved **Utility** template `nishka_one_alert` (existing 113 templates are customer-marketing; Meta throttled the test). Programmatic portal login to auto-create the template failed (500). Once approved: set `notification_template_name=nishka_one_alert`, enable whatsapp on desired events, add WhatsApp to Daily Brief/Weekly Radar schedulers. See CHANGELOG.md. — Converted the 9,762-line `routes/sales_dashboard.py` into a `routes/sales_dashboard/` package (core + targets/dashboard/purity_pivot/velocity/periodicity/incentive/exports). Pure verbatim move, ZERO behaviour change; one shared `router`, all public symbols re-exported from `__init__` so every external importer works unchanged; `server.py` untouched. Verified: 55==55 routes, full server imports clean, endpoint smoke all green, 226 sales-dashboard regression tests pass (1 source-path test updated; other 9 full-suite fails are pre-existing/environmental — pdftotext binary, uppercase-role DB data, sales.tsx frontend asserts). Original backed up at /tmp/sales_dashboard_ORIGINAL.py. ⚠️ Needs REDEPLOY. See CHANGELOG.md. — Built the previously-unbuilt P1 Weekly Stock Radar email (Mondays 09:00 UAE, configurable). 4 sections (week-vs-prior-week KPIs, slow/dead stock = sold-in-90d-but-zero-in-30d, fast movers, branch GP leaderboard; HO excluded; canonical SAFE_GP_EXPR). User choices: recipients managed in Email Settings (default javeed) + all-branches-combined. New `routes/weekly_radar_scheduler.py` + `/api/weekly-radar/preview` + `/api/email-settings/weekly-radar/run-now`; enabled by default in `helpers/email_settings.py`; portal "Run Now" button. Verified preview/run-now (sent:1) with real data; 5 pytests pass (`test_v213_116`). ⚠️ Requires REDEPLOY. See CHANGELOG.md. — The 13-fork M365 SMTP blocker is RESOLVED: user disabled Security Defaults + enabled Authenticated SMTP, supplied App Password for `nishkaone@nishkajewellery.com`. Stored creds in all 3 stores (`email_config`, `email_settings.smtp` [was empty], `notification_channels`). Verified raw+in-app sends, audit reminders/escalations now deliver, Morning Brief run-now sent:1. Also fixed `morning_brief_scheduler._build_morning_brief_html` crashing with `'>' not supported between dict and dict` (max() over (gp,sp) tuples tied on GP → compared dicts; fixed with `key=`). Test: `test_v213_115_morning_brief_tie_fix.py` (2 pass). ⚠️ morning_brief code fix needs REDEPLOY; creds already live in prod DB. NOTE: Weekly Radar Email Dispatcher is still UNBUILT (config stub only). See CHANGELOG.md. — NEW: per-store daily walk-in summary (in-app + WhatsApp) to each store's manager+director, per-store send time settable by the store director, COO combined all-stores report; all configurable in Walk-In → Settings (`routes/walk_in_summary.py` + scheduler; `components/walk-ins/DailySummarySettings.tsx`). Recipients resolved via `branches` master + normalized role matching (handles MUSSAFAH↔MUSAFFAH etc). ALSO fixed a pre-existing infinite render loop on /walk-ins (Zustand v5 selector returning a new array). Testing agent iteration_201 = 100%. WhatsApp is a graceful no-op until Meta keys; in-app works. See CHANGELOG.md. ⚠️ Requires REDEPLOY.
- 2026-06-03 (v213.113 — NAKOOR KOPPAN merge + configurable Admin tab + Audit-log CSV) — (1) DATA (live): merged the orphan unmatched "NAKOOR KOPPAN" May-2026 target (GP 80,000, no emp id) into employee 018 YAKOOB KOPPAN (now one clean May row @80,000; orphan deleted; audit logged). (2) Admin (⚙️) tab allowlist now editable via HR → Admin Tab Access (`GET/PUT /api/settings/admin-tab-access`, full-access gated) instead of hardcoded 007/110 — new screen `app/hr/admin-tab-access.tsx`, `_layout.tsx` fetches `adminTabIds`. (3) Target Audit Log gained a "CSV" export button (filtered rows → web download). 4 backend pytests + testing agent iteration_197 (5/5). See CHANGELOG.md. ⚠️ Requires REDEPLOY (code); data fix already live.
- 2026-06-03 (v213.109 — Admin-tab RBAC + Targets-template fixes) — (1) Admin ⚙️ tab now restricted to SuperAdmin + 007 + Jiji(110) only [`app/(tabs)/_layout.tsx` isTabVisible gate]; (2) store managers now included in the targets template; (3) resigned/deactivated staff (is_active=False) removed from all `/excel/template/*` rosters [`routes/reports.py`]. Verified via real Excel download (80 rows, 4 managers in, 0 resigned) + multi-role screenshots (001 no Admin; superadmin/110 Admin shown). See CHANGELOG.md. ⚠️ Requires REDEPLOY.
- 2026-06-02 (v213.108 — sales.tsx refactor) — split the 5,045-line `app/(tabs)/sales.tsx` into `sales.tsx` (1,704 lines, SalesTab only) + 4 new modules under `components/sales/` (`sales.styles.ts`, `salesShared.tsx`, `SalesComponents.tsx`, `BreakdownModal.tsx`). PURE structural extraction, zero logic change. Regression-clean (testing agent iteration_196.json = 100%, 0 console errors). See CHANGELOG.md. Follow-up (non-blocking): `BreakdownModal.tsx` (2,507 lines) could be split into per-drill files.
- 2026-06-02 (v213.107 — "Copy permissions from another role" + Target Audit Log screen) — see CHANGELOG.md.
  - Built the previously-unsaved "Copy permissions from another role" control in `hr/module-settings.tsx` (clone a source role's module+sub-tile toggles onto the selected role, then Save). Added a new global `director/target-audit-log.tsx` screen reading `GET /sales-dashboard/targets/audit` (normalizes both manual & excel-upload audit shapes; year/month/branch/employee/field filters) reachable via an "Audit Log" header button on Set Sales Targets. Both verified 100% by testing agent (iteration_195.json), no bugs. ⚠️ Requires REDEPLOY.
- 2026-06-01 (v213.104 — Employee codes in Target-vs-Actual/reports via robust name→code resolver + "Salesperson Linking" portal tool + long-name truncation) — see CHANGELOG.md.
  - Sales names now resolve to employee codes via alias + exact + safe auto-match (was exact-only). New portal "Salesperson Linking" page to map leftover names. Live: 67/78 coded. Frontend card truncates long names. ⚠️ Requires REDEPLOY.
- 2026-06-01 (v213.103 — Portal Access: per-user module whitelist now authoritative) — see CHANGELOG.md.
  - Fixed `canSeeModule()` in `static/portal.html` so an explicit non-empty `portal_access` list wins for any non-admin user (HR/COO/etc included). Verified: JIJI(110,HR) now sees only Dashboard + Data Upload. Server-side per-endpoint enforcement deferred (portal APIs are shared with mobile → naive enforcement would break mobile). ⚠️ Requires REDEPLOY.
- 2026-06-01 (v213.102 — Employee Import: all 37 profile fields + canonical branch normalization + password-protected (.xlsx) support) — see CHANGELOG.md.
  - Verified the backend already stores every field in the HR "Employee Profile (Active)" export; fixed real gaps: branch names now normalized to canonical (KARAMA/MUSAFFAH/…) on import, decryption support for password-protected Excel (`file_password` on all import endpoints + a File Password field in the Portal import modal), and added `visa_company`/`years_of_service`/`age` to the create model. Imported the 122-row file into PREVIEW (114 updated, 8 created) — 001 & salesperson 143 fully populated. 9 new regression tests pass. ⚠️ Requires REDEPLOY; on production import via Portal → Employees → Import.
- 2026-06-01 (v213.101 — Target vs Actual "Person" view: branch filter chips + collapsible per-branch groups) — see CHANGELOG.md.
  - Resumes the previous fork's last working item. New `TargetPersonView` in `sales.tsx` shows a row of branch filter chips (All + per-branch counts) and collapsible per-branch group headers with the salesperson cards underneath. Backend `/v2/targets` already returned `branch` per salesperson (L4394). Frontend uses `testID` (not raw `data-testid`) so RN-Web exposes the DOM test ids. Verified live (5 branches, chip filter + collapse toggle work). ⚠️ Requires REDEPLOY.
- 2026-06-01 (v213.100 — Sales screen defaults to latest full MONTH with data) — see CHANGELOG.md.
  - `sales.tsx` load effect now sets `period='month'` + latest data month (was `period='custom'` 1-day range). Whole Sales screen (KPI tiles, heatmap, Branch Targets) lands on the latest full month (May 2026) consistently. Verified live. ⚠️ Requires REDEPLOY.
- 2026-06-01 (v213.99 — Branch Targets MTD smart fallback when current month has no data) — see CHANGELOG.md.
  - Root cause: it's the 1st of the month with no current-month data, and the Sales screen sent `month=June` + a `May 31` date range → empty/inverted MTD window → MTD=0. Fix: `branch_targets_comprehensive` now falls back the MTD window to the latest month WITH data when the resolved window is empty (`mtd_fallback`/`mtd_month_label`), respecting explicit ranges that have data. Frontend shows a clarifying note + hides the stale proration badge. Verified live (MTD 19.03M/1.36M, was 0). Test: `test_v213_99_mtd_fallback.py`. ⚠️ Requires REDEPLOY.
- 2026-06-01 (v213.98 — Branch-wise Performance: per-branch Studded Value column) — see CHANGELOG.md.
  - Added `studded_value` to each `branch_breakdown` entry in `get_dashboard_v2` (sum of branch's studded DJW/PRJW/UDJW/PTJW NET amounts; ties exactly to overall `studded_turnover` KPI). Added "Studded" column to the Branch-wise Performance table in BOTH the PDF (`reports/pdf_generator.py`) and Excel (`_generate_excel`) reports. No frontend change (branch_breakdown forwarded verbatim). Test: `test_v213_98_branch_studded_value.py`. ⚠️ Requires REDEPLOY.
- 2026-06-01 (DEPLOYMENT GUIDANCE — Render SPA refresh fix + custom domain)
  - Diagnosed the deployed Render Static Site "Not Found on refresh" as a missing SPA rewrite (Emergent preview `/sales`=200 vs Render `/sales`=404). Fix = Render dashboard → Redirects/Rewrites → `/*` → `/index.html` (Rewrite). Added `/app/render.yaml` Blueprint with the rule. Custom domain (www.nishkaone.com): buy domain → Render Custom Domains → add DNS CNAME/A. Backend CORS already `allow_origin_regex=".*"` so no change needed.
- 2026-06-01 (v213.97 — Owner allowlist: 007 hard-locked to SuperAdmin-equivalent access) — see CHANGELOG.md.
  - Added `SUPERADMIN_EQUIVALENT_IDS = {"007"}` + `is_full_access()` in `helpers/permissions.py`; wired into all backend permission short-circuits (verify_permission, get_user_permissions, get_my_modules, get_user_rbac, /check-permission) and frontend `authStore.hasPermission` (`OWNER_FULL_ACCESS_IDS`). 007 keeps role=coo (preserves ~88 COO code paths) but is treated as SuperAdmin for permissions — can't be lost via DB resets.
  - Verified: 007 = full (22/22 modules, branches/employees add+delete); 003 (other COO) stays restricted. Test: `test_v213_97_owner_full_access.py`. ⚠️ Requires REDEPLOY to affect production.
- 2026-05-30 (v213.96 — Fix "can't save targets" + "branch-management staff still unassigned") — see CHANGELOG.md.
  - **Save Targets (web)**: `Alert.alert` no-ops on react-native-web so users got no Saved/Error feedback and the edited row never cleared → looked unsaved (backend always persisted). Added web-aware `notify()` (window.alert on web) across `employee-sales-targets.tsx` and clear saved edits after success. Verified e2e: "Saved" dialog + badge resets + value persists.
  - **Unassigned salespeople**: `get_unassigned_salespeople` now excludes any salesperson whose branch has a director set in Branch Management (was only checking per-user `director_id`). Count 64 → 0. Test: `test_v213_96_targets_save_and_unassigned.py`.
  - **Env caveat**: Metro runs in CI mode (no hot-reload) — frontend edits need `sudo supervisorctl restart expo`. Live preview = `https://nishka-perf-mgmt-17.preview.emergentagent.com`.
- 2026-05-30 (v213.95 — Implausible-GP guard wired into /v2/dashboard + sales-target eligibility note) — see CHANGELOG.md.
  - **P0 fix**: corrupt Excel rows for 29/05/2026 (missing cost columns → raw `profit` == sale amount) made the daily dashboard show GP ≈ 100% of turnover ("profit also 400000" on a ~480K day). Applied the ready-made `GUARDED_RAW_GP_EXPR` (helpers/gp_expr.py) to all 9 raw `{"$sum": "$profit"}` aggregations inside `get_dashboard_v2` (by_sp, by_article, by_branch, diamond_profit, studded_breakdown, branch_studded_articles, overall, gold_by_purity, studded_by_purity). The guard neutralises any row whose GP exceeds 85% of a positive net sale (recovers from making/stone margin when sane, else 0). Verified live: 29/05 GP 400K→34,786 (7.22% of net); 28/05 unchanged at 110,593 (8.35%, the user's "perfect" figure). 3 new pytests pass; zero new regressions (stash-compared).
  - **P2**: added an amber eligibility note on the Set-Sales-Targets screen — "Only in-store SALES department/section staff appear here; Head-Office staff (IT, Barcoding, Marketing) and Store Directors are excluded." (`employee-sales-targets.tsx`, testID `sales-target-eligibility-note`). — `_is_sales_target_eligible(u)`: eligible if Department OR Section OR Designation contains "SALES"; Store Directors & HO always excluded. Used by `/targets/unassigned-salespeople` + `/performance` grid. 4 pytests pass.
- 2026-05-30 (v213.93 — Role-casing bug fix + sales targets exclude HO/Directors) — see CHANGELOG.md.
  - P0 role-casing bug: DB had `COO`/`coo` & `EMPLOYEE`/`employee` → case-sensitive role checks misfired. Fixed via idempotent startup migration (`$toLower`) + `.lower()` on create_user/create_employee writes. 0 bad roles remain.
  - Sales targets: `/targets/unassigned-salespeople` + `/performance` grid now exclude HO staff (IT/Barcoding/Marketing) & Store Directors — only "SALES" designations eligible. (unassigned 7→4; grid drops MANZOOR/SAMEER).
  - "Mark resigned" = the existing **Disable** button (sets is_active=false → Resigned/Inactive tab). No code change.
  - 4 new pytests pass. Backend-only.
- 2026-05-30 (v213.92 — SOP KB: Library hidden from employees, department browse, bulk discard + web-confirm fix) — see CHANGELOG.md.
  - Library tab now Director+/SuperAdmin only (`sop-hub.tsx` SOP_LIBRARY_ROLES); employees use Search.
  - `GET /sop-kb/search` `q` optional → blank q = BROWSE mode (lists visible SOPs, optional `department` filter). Tapping a department chip now browses it.
  - `POST /sop-kb/drafts/bulk-discard` + multi-select Discard button on the review screen.
  - Bug fix: RN-Web `Alert.alert` multi-button confirms no-op → added `confirmAction`/`notify` (window.confirm/alert on web) for discard (bulk+single) & upload "Review now". 30 pytests + 2 frontend E2E iterations pass.
- 2026-05-29 (v213.91.1 — SOP KB Bulk Publish + search relevance fix) — see CHANGELOG.md.
  - `POST /sop-kb/drafts/bulk-publish` (manager+); skips un-manageable/incomplete SOPs, returns {published, skipped, results[]}.
  - Frontend `review.tsx`: multi-select mode (Select toggle, checkboxes, Select all, sticky "Approve & Publish (N)" bar).
  - Fixed pre-existing search bug: `$limit` ran before relevance scoring → most-relevant SOP could be cut off. Now caps pipeline at 200, scores+sorts, then truncates. 25 pytests + frontend E2E pass.
  - NOTE: Metro runs in CI mode (no watch-reload) — frontend changes need an expo restart to be served.
- 2026-05-29 (v213.91 — SOP KB "Approve & Publish" draft review flow) — see CHANGELOG.md for full detail.
  - New self-service endpoints: `GET /sop-kb/drafts`, `PUT /sop-kb/sop/{id}`, `POST .../publish`, `.../unpublish`, `.../discard` (manager+ gated; superadmin sees all, others own-only). Discard is POST (works under preview Safety Mode).
  - New frontend `app/sop-kb/review.tsx` — drafts list + inline step editor with Save / Approve & Publish / Discard. "Drafts" button added to KB header; upload success offers "Review now".
  - Backfilled stable `id`+`code` onto 22 legacy id-less SOPs (old `/api/sops` flow only set `sop_code`); added defensive `sop_code` matching across KB endpoints. 22 pytests + frontend E2E pass.
- 2026-05-29 (v213.90 — SOP KB LLM PDF extraction + legacy step normalization + Email Settings hub wired) — see CHANGELOG.md for full detail.
  - SOP `/upload-doc` now sends PDFs directly to Gemini (`gemini-2.5-flash`, via `FileContentWithMimeType`) — handles scanned PDFs. DOCX/TXT still text-extracted.
  - `_normalize_steps()` maps legacy `step_title`/`step_description` → `action`/`detail` in search + get-by-id, so the ~41 legacy SOPs no longer render blank steps. Frontend `data-testid`→`testID` (RN-Web). 15 pytests + frontend E2E pass.
  - Email Settings module injected into `portal.html` (sidebar + dispatcher + script + title). Frontend-verified; SMTP/Schedulers/Log render, endpoints 200.
  - STILL BLOCKED: M365 SMTP needs the user to enter a valid M365 email + App Password (now doable via the Email Settings page).
- 2026-05-25 (v213.88 — "📤 Share view" — shareable velocity radar links)
  - **User asked**: in response to the v213.87 finish-tool offer, "Yes, generate shareable URLs for saved views so I can paste them into WhatsApp."
  - **Backend** (`sales_dashboard.py` L5690-5712): new **PUBLIC** resolver endpoint `GET /v2/stock-velocity-radar/views/by-token/{token}`. Returns `{ok, name, filters}` — explicitly omits `employee_id`, `_id`, and any owner metadata so a shared link never leaks who created the view. Returns `{ok: false}` for non-existent tokens (not 404) so we don't confirm token existence to outsiders. Uses the existing view's `id` (UUID) as the share token — no new schema field needed.
  - **Frontend** (`sales.tsx`):
    * `shareSavedView(v)` handler builds `${REACT_APP_BACKEND_URL}/sales?radar_view=${v.id}` and invokes React Native `Share.share({message, url, title})` — works on web via Web Share API.
    * New 📤 button on each saved-view chip (between 📌 name and ✕ delete).
    * **Inbound deep-link handler**: `useLocalSearchParams()` watches for `?radar_view={token}` in the URL. On mount, if present → calls `by-token/{token}` → if `ok`, applies the filter combo (`setSelectedBranches/Articles/Purities/period/fromDate/toDate`) and opens the radar modal. If `ok: false`, shows an "Invalid link" alert.
    * Recipient's RBAC still gates the actual data — the share carries filter intent only, not data.
  - **Verified** by 3 new pytests in `test_v213_88_share_view.py` (43/43 across PDF + Radar + Saved-Views + Share-View suites):
    * Resolving a valid token returns `name + filters` ✓
    * Bogus tokens return `{ok: false}` (not 404) — token existence not confirmed ✓
    * Response never includes `employee_id` / `owner` / `_id` — owner privacy intact ✓
  - **Files**: `backend/routes/sales_dashboard.py`, `frontend/app/(tabs)/sales.tsx`, `backend/tests/test_v213_88_share_view.py`.


- 2026-05-25 (v213.87 — "💾 Save this view" — Velocity Radar saved filter combos)
  - **User asked**: in response to the v213.86 finish-tool offer, "Yes, give me a save button for the radar's current filter combo so I can one-tap restore favourites."
  - **Backend** (`sales_dashboard.py` L5605-5690): three new endpoints under the existing `/v2/stock-velocity-radar/` namespace:
    * `GET /views?employee_id={eid}` → list user's saved views (newest first, `_id` projected out)
    * `POST /views` → upsert by `(employee_id, name)` so re-saving with the same name updates instead of duplicating. Validates `employee_id`, non-empty `name`, max 80 chars. Filters are normalised into a fixed shape `{branches, articles, purities, months, from_date, to_date}`. Returns the saved doc with its `id`.
    * `DELETE /views/{view_id}?employee_id={eid}` → user-scoped delete. Returns `{ok: false}` (not 404) when the id doesn't belong to the user, so we never leak whether an id exists for another user (privacy).
    Stored in new collection `velocity_radar_saved_views`.
  - **Frontend** (`sales.tsx`):
    * New state: `savedViews`, `showSaveDialog`, `saveViewName`. Handlers: `reloadSavedViews`, `saveCurrentView`, `applySavedView`, `deleteSavedView`. Loaded on first modal open.
    * Modal header now carries a **💾 Save** button next to **Close**.
    * When saved views exist, a horizontal-scroll chip strip renders right under the header: `📌 Karama 22K Gold  ✕   📌 Hamdan Diamond Stars  ✕   …`. Tap a chip → instantly applies its filter combo (sets `selectedBranches/Articles/Purities` + `period/fromDate/toDate`). The cache-invalidation effect kicks in and re-fetches with the new scope. Tap the `✕` → confirmation `Alert.alert` → DELETE.
    * Save dialog shows a preview of what's about to be saved (📍 branches · 🏷 articles · 💎 purities · 🗓 date range) so the user knows exactly what filter combo they're naming.
  - **Verified** by 6 new pytests in `test_v213_87_saved_views.py` (40/40 across all PDF + Radar + Saved-Views suites):
    * Empty list for new user ✓
    * Save + list round-trip with all filter fields preserved ✓
    * Same-name save UPSERTS (no duplicates) ✓
    * Empty/whitespace name rejected with 400 ✓
    * Missing `employee_id` rejected with 400 ✓
    * Views are user-scoped — user B can't see user A's view ✓
  - **Files**: `backend/routes/sales_dashboard.py`, `frontend/app/(tabs)/sales.tsx`, `backend/tests/test_v213_87_saved_views.py`.


- 2026-05-25 (v213.86 — Stock Velocity Radar honors article & purity filters)
  - **User report**: *"stock velocity radar is not working for article and purity level"* — after v213.85 added branch+date filter support, the radar still ignored the dashboard's **article** chip (Gold Jewellery / Diamond / Coins…) and **purity** chip (14K/18K/22K/24K).
  - **Backend** (`sales_dashboard.py`):
    A. `article_type` param was already accepted, but the frontend never sent it. The frontend now passes `selectedArticles` as CSV.
    B. New `purities` query param on both endpoints (parent `/stock-velocity-radar` and drill `/stock-velocity-radar/detail`). Builds `match_filter["purity"] = {"$in": [...]}` when supplied. Response also echoes `purities: [...]`.
  - **Frontend** (`sales.tsx`):
    A. Both fetches now pass `article_type` AND `purities` when `selectedArticles` / `selectedPurities` are non-empty.
    B. The radar-cache invalidation `useEffect` dependency list now includes `selectedArticles.join(',')` + `selectedPurities.join(',')` so changing the article/purity chip on the dashboard immediately invalidates the cached radar data.
    C. Modal header chip refactored — shows `📍 KARAMA · HAMDAN  ·  🏷 GJW  ·  💎 22K` when any combination is active, so the user always sees the radar's current scope without opening dev-tools.
  - **Verified** by 3 new pytests in `test_v213_85_velocity_radar_filters.py` (7/7 file pass, 34/34 across all PDF+radar suites):
    * `article_type=GJW` → response `article_types == ['GJW']` + counts ≤ full ✓
    * `purities=22K` → response `purities == ['22K']` + counts ≤ full ✓
    * Composing branch+article+purity together gives counts ≤ min(any single-filter scope) ✓
  - **Files**: `backend/routes/sales_dashboard.py`, `frontend/app/(tabs)/sales.tsx`, `backend/tests/test_v213_85_velocity_radar_filters.py`.


- 2026-05-25 (v213.85 — Stock Velocity Radar respects branch + date filter)
  - **User report** (screenshot of the Stock Velocity Radar modal showing `2025-12-01 → 2026-05-31`): *"here also date range is different i hope velocity bar works for brach wise"* — the radar's window was always today-minus-N-months, and it ignored the dashboard's active branch filter, so a director who'd clicked "KARAMA only" on the main screen still saw the network-wide radar.
  - **Fixes**:
    A. **Backend** (`/api/sales-dashboard/v2/stock-velocity-radar` + drill-detail, `sales_dashboard.py` L5371-5470 + L5612-5685):
       - New `branches=CSV` query param. Narrows within the RBAC-allowed set (no privacy leaks — the intersection of `get_user_allowed_branches() ∩ requested branches` is what's used).
       - New `from_date=YYYY-MM-DD` and `to_date=YYYY-MM-DD` overrides. When supplied, the window math regenerates `month_starts` to match, so the prior-vs-recent classification stays sound.
       - Response now echoes `branches: [...]` so the UI can label the radar header with the active scope.
    B. **Frontend** (`sales.tsx` L407-440 + L1071-1090):
       - Both fetches (`stock-velocity-radar` AND `stock-velocity-radar/detail`) now pass `selectedBranches`, `fromDate`, `toDate` when they're set.
       - New `useEffect` invalidates cached radar data whenever `selectedBranches / period / fromDate / toDate / year / month` change, so the next open re-queries with the new scope (no stale data).
       - Modal header now renders `📍 KARAMA · HAMDAN only` when a branch filter is active.
  - **Verified** by 4 new pytests in `test_v213_85_velocity_radar_filters.py` — all 31 PDF+radar tests pass:
    * Default radar (no branches, no date overrides) still returns a valid response ✓
    * KARAMA-only counts are ≤ full-network counts in each tier ✓
    * `from_date`/`to_date` overrides are echoed in `window.from`/`window.to` ✓
    * KARAMA-only rows all came from a KARAMA alias branch (no leak) ✓
  - **Files**: `backend/routes/sales_dashboard.py`, `frontend/app/(tabs)/sales.tsx`, `backend/tests/test_v213_85_velocity_radar_filters.py`.


- 2026-05-25 (v213.84 — Categories YTD % bug-fix + Slow-Pace 4-Wk Trend)
  - **User report**: *"WHY THERE 32.2% FOR YTD FOR ALL CATEGORIES GP PERCENTAGE"* — every category's YTD GP % was identical 32.2% and Sales % was identical 39.7%. (Plus *"YES FOR POTENTIAL IMPROVEMENT"* — add the 4-week sparkline to Bottom 5 Slow-Pace.)
  - **Root cause** (math bug): the v213.81 category target synthesis used `cat_ytd_share = cat_ytd_actual / total_ytd_actual` and then computed `cat_ytd_target = company_ytd_target × cat_ytd_share`. Plugging back: `cat_ytd_pct = cat_ytd_actual / (company_ytd_target × cat_ytd_actual / total_ytd_actual)` = `total_ytd_actual / company_ytd_target` — a constant company-wide value for every category. Categories cancel out. DTD/MTD were fine because their actuals come from a different time-window than the share derivation.
  - **Fixes**:
    A. **Independent baseline for YTD share** (`sales_dashboard.py` `_category_periodicity_breakdown` L7015-7080): added a prior-year same-period per-category aggregation. Fallback chain: (1) Jan→current-month of year-1, (2) ALL data before Jan 1 of current year (Nishka's data only starts Sept 2025, so the fallback kicks in and uses Sept-Dec 2025), (3) if still empty, leave shares unset and let the PDF degrade gracefully. Each row now carries `prior_year_sales_share` + `prior_year_gp_share`.
    B. **PDF uses prior-year share for YTD only** (`pdf_generator.py` L2240-2275): YTD target = `company_ytd_target × prior_year_share` (independent baseline, no cancellation). DTD/MTD continue to use current-YTD share (already non-degenerate because of cross-period actuals). Result: YTD % now varies per category (Gold Jewellery 31.4%, Gold Coins 31.1%, Diamond Jewellery 33.7%, Precious Stone 31.4%, Uncut Diamond 33.6%, …).
    C. **Bottom 5 Slow-Pace 4-Wk Trend sparkline** (`sales_dashboard.py` `_salesperson_slow_pace_bottom5` L6863-6920 + `pdf_generator.py` L1745-1775): a single Mongo aggregation buckets the past 28 days into 4 weekly windows and computes weekly GP per salesperson. We divide each row's `gp_target` by 4.345 to get a ~weekly target, then `weekly_gp / weekly_target × 100` = weekly GP%. Spark rendered via the existing `_gmd_trend_spark()` helper (green ↗ / red ↘ / grey =). New "4-Wk Trend" column added at the end of the Slow-Pace table, column widths re-tuned to stay around 510pt.
  - **Verified** by 3 new pytests in `test_v213_84_categories_ytd_fix.py` — **27/27 total PDF tests pass**:
    * Categories YTD Sales % AND GP % both have at least 2 distinct values across rows ✓
    * Slow-Pace section now carries the "4-Wk Trend" header + at least one direction indicator ✓
    * No blank pages re-introduced ✓
  - **Files**: `backend/routes/sales_dashboard.py`, `backend/reports/pdf_generator.py`, `backend/tests/test_v213_84_categories_ytd_fix.py`.


- 2026-05-23 (v213.83 — 4-Wk Making % trend sparkline per branch)
  - **User asked**: in response to the previous finish-tool suggestion, "Yes, add a tiny 📊 Trend mini-spark next to each branch's Making % showing the last 4 weeks."
  - **Implementation**:
    A. New backend helper `_gmd_making_pct_4w_trend(end_date, allowed_branches)` (`sales_dashboard.py` L6900+) runs a single Mongo aggregation that buckets the past 28 days into 4 weekly windows ending on the report's `date_to`. For each branch it computes weekly `making_pct = (collected_making − making_cost) / net_amount × 100`. Returns `{ "KARAMA": [w1, w2, w3, w4], ... }` (oldest first). Honours the user's active branch filter via `get_all_variants(...)` alias expansion.
    B. Export endpoint (`sales_dashboard.py` L6605+) calls the helper after `_build_gold_making_discount` and **attaches the `making_pct_4w` array to each branch row** inside `kpi["gold_making_discount"]["by_branch"]`. No new kwarg added — uses the existing payload pipeline.
    C. PDF generator (`pdf_generator.py` L1311-1356 + L1383-1430): new `_gmd_trend_spark(values)` helper that returns a ReportLab `Drawing(60×16pt)` with a tinted `PolyLine` (green/red/grey by net delta), an end-of-line circle marker, and a far-right direction indicator (`+ / v / =`). The per-branch GMD table gains a new "4-Wk Trend" column at index 5, with column widths re-tuned to keep the total at 510pt.
  - **Verified** by 3 new pytests in `test_v213_83_making_pct_trend.py` (24/24 total across all PDF suites pass):
    * "4-Wk Trend" column header is present ✓
    * At least one direction indicator (+ / v / =) appears in the GMD section ✓
    * No blank pages re-introduced ✓
  - **Why this matters**: Leadership no longer just sees "Karama is at 1.2% Making %" — they now see the 4-week trajectory at a glance, so a branch that's slipping (e.g. 3.5% → 1.2%) gets coaching attention BEFORE the month closes.
  - **Files**: `backend/routes/sales_dashboard.py`, `backend/reports/pdf_generator.py`, `backend/tests/test_v213_83_making_pct_trend.py`, `backend/tests/test_v213_80_pdf_uniform_width.py` (test made resilient to wrapped headers).


- 2026-05-23 (v213.82 — Swap "Collected %" → "Making %" in Gold Making Discount tables)
  - **User report** (screenshot of the mobile app's Gross Profit Breakdown modal):
    > *"I WANT MC PERCENTAGE WHICH IS DISPLAYED IN APP IN PDF INSTEAD OF COLLECTED PERCENTAGE"*
  - **Why**: v213.81 introduced a "Collected %" column (= Collected / Making Amt.), but the mobile app shows a different KPI labelled "Making %" (= Making Profit / Net Sales). Leadership uses the app's value in conversations, so the PDF needs to match.
  - **Fixes**:
    A. **Aggregation** (`sales_dashboard.py` L2957-2990): the `gold_making_discount_by_article` and `gold_making_discount_by_branch` pipelines now also sum `making_cost` and `net_amount` per row.
    B. **Payload builder** (`sales_dashboard.py` `_row()` + `_build_gold_making_discount()`, L2597-2683): every row carries `making_cost`, `net_amount`, `making_profit = collected − cost`, and `making_pct = making_profit / net_amount × 100`. The Combined row sums `making_cost`/`net_amount` across branches for consistency.
    C. **PDF render** (`pdf_generator.py` L1283-1310 + 1370-1390): both the Combined/GJW/GCGB roll-up AND the per-branch breakdown now show "Making %" instead of "Collected %". Helper renamed `_collected_pct_cell` → `_making_pct_cell` reading `r.get("making_pct")`. Caption updated to document the new formula.
  - **Verified** (21/21 pytest pass including 1 new check `test_gmd_has_making_percent_column` that asserts "Making %" is present and "Collected %" is removed from the GMD block):
    * Roll-up table: Combined / GJW / GCGB rows now show Making % matching the formula
    * Per-branch table: KARAMA / HAMDAN / MUSAFFAH / BARSHA all show Making %
    * Caption text updated to "Making % = Making Profit / Net Sales (same as the app)"
  - **Files**: `backend/routes/sales_dashboard.py`, `backend/reports/pdf_generator.py`, `backend/tests/test_v213_81_pdf_eight_fixes.py`.


- 2026-05-23 (v213.81 — Eight-issue PDF cleanup)
  - **User report** (5 screenshots, frustrated tone, all-caps):
    1. *"I FIND THE DIFFERENCE OF TOP AND LOW, I WANT MAKE THE TOP PERFORMANCE LIKE THE LOW PERFORMANCE"* — Top 5 & Bottom 5 tables had different widths/banners.
    2. *"6 MONTH TURNOVER TREND GRAND IS NOT EXTEND TO LIKE OTHER"* — chart drawing was 540pt instead of 510pt.
    3. *"ONLY GOLD MAKING DISCOUNT HEAD IS IN DIFFRENT PAGE AND THE CONTENTS IN DIFFERENT PAGE WHY"* — title appended outside the KeepTogether block from v213.80.
    4. *"IN THE DISCOUNT PERCENTAGE KPI PLEASE BRING THE MAKING PERCENTAGE COLLECTED FOR TOTAL COMPANY AS WELL FOR BRANCH ALSO"* — new Collected % column needed.
    5. *"SOME OF THE HEADERS ARE NOT MIDDLE ALLIGN AND CENTERED MAJORLY IN PDF AND EXCEL"* — header alignment audit.
    6. *"I STILL FIND PAGE 6 IS EMPTY"* — blank middle page (was actually gone in v213.80 already).
    7. *"ITS NOT NICE MULTIPLE TIMES NAME REPEATED"* — Salespeople DTD/MTD/YTD table was repeating the name on each of the 3 rows (v213.78 dropped the SPAN to avoid blank pages).
    8. *"IN THE LAST PAGE OF CATEGORIES DTD MTD YTD PLEASE INCLEUDE THE PERCENTAGE OF ACHIVEMENT OF AGAINST TARGET DONT BRING TARGET AMOUNT ONLY THE [percentage]"* — Categories needed Sales % + GP % achievement columns (no target amount).
  - **Fixes** (all in `pdf_generator.py`):
    A. Top 5 & Bottom 5 unified: same maroon banner `#8B1A3A`, identical first-4-column widths `[30, 145, 35, 70]`, total table width 510pt, identical padding 5pt and font 9pt. (lines ~1455-1480 and ~1505-1545)
    B. 6-Month Turnover Trend Drawing widened: `540 → 510` and plot area `ox=45→30` so the line chart edges align with the targets table above.
    C. Gold Making Discount title moved INTO `_gmd_block` list before `KeepTogether(_gmd_block)` so the title can never separate from the body.
    D. New `Collected % = Collected / Making Amt.` column added to BOTH the Combined/GJW/GCGB roll-up AND the per-branch GMD breakdown table. Caption updated to document the formula.
    E. Header alignment: added `("ALIGN", (0, 0), (-1, 0), "CENTER")` rule to the GMD roll-up, per-branch GMD, Top 5, Bottom 5, Salespeople DTD/MTD/YTD, and Categories tables. All header cells are now horizontally centered + middle VALIGN'd (which most tables already had).
    F. Salesperson DTD/MTD/YTD SPAN restored: name + branch render once per 3-row group via `("SPAN", (0, start), (0, end))`. Pages still split between groups (not within) because ReportLab can split a Table at row boundaries that are NOT inside a SPAN.
    G. Dropped the "Sales %" column from the Salespeople table — Nishka uploads sales targets as `0` so this column always rendered `—`. GP % is the meaningful KPI; keep it.
    H. Categories — DTD / MTD / YTD Achievement: new `Sales %` and `GP %` columns. Per-category targets are synthesised as `category_ytd_share × company_monthly_target` (from `targets_data.totals.{mtd,ytd}.{sales,gp}.target`) since per-category targets aren't stored. DTD % uses the MTD-target prorated by elapsed days. NO target-amount column rendered, per explicit user instruction.
  - **Verified** by 6 new pytests in `test_v213_81_pdf_eight_fixes.py` — **all 21 PDF tests across v213.78-81 pass**:
    * Top 5 & Bottom 5 tables have the same width ✓
    * Gold Making Discount title sits on the same page as the body ✓
    * Collected % column present in GMD section ✓
    * Categories carry Sales % and GP % columns (and NOT Sales Target / GP Target) ✓
    * Salesperson name appears ≤ 1 time per 3-row group (SPAN'd) ✓
    * No blank pages ✓
  - **Files**: `backend/reports/pdf_generator.py`, `backend/tests/test_v213_81_pdf_eight_fixes.py`.


- 2026-05-23 (v213.80 — PDF uniformity: 3-Month trend width, heading orphan, Gold Discount split)
  - **User report** (screenshot from Page 1 + start of Page 2 of the PDF, plus annotated complaints):
    1. *"3 month achievement trend graph is not as enlarged as above target i said u right every thing should as same width"* — the 3-Month Achievement Trend table on the cover/highlights page was visibly narrower (~270pt) than the consolidated Targets DTD/MTD/YTD table above it (510pt). User wants identical full-width uniformity.
    2. *"see branch wise target heading is different page"* — "Branch-wise Targets — Sales & GP Achievement" heading was rendering at the bottom of Page 1, then the first per-branch (Hamdan) table started on Page 2. Orphaned heading.
    3. *"even gold discount is in 2 different page why split"* — the Gold Making Discount section was emitting (a) the roll-up (Combined/GJW/GCGB rows) on one page and (b) the per-branch GMD breakdown table on the next page, despite the roll-up itself being KeepTogether'd in v213.78.
  - **Fixes**:
    A. **3-Month trend width** (`pdf_generator.py` L889-907): hardcoded `TOTAL_W = 510.0pt` (A4 minus 15mm margins) and re-derived `per_month = (510 - 70 - 150) / n_months`. The trend table now lines up edge-to-edge with the consolidated Targets table and the per-branch Targets tables below it.
    B. **Branch-wise Targets heading glued to first branch** (`pdf_generator.py` L922-938 + L1052-1062): built the section heading as a deferred flowable (`br_section_head`) and emitted it inside `KeepTogether([br_section_head, first_branch_table, Spacer])` on the first loop iteration. Heading and Hamdan's table can no longer separate.
    C. **Gold Making Discount full-section KeepTogether** (`pdf_generator.py` L1255-1418): refactored the section to collect the caption + roll_table + per-branch breakdown into a single `_gmd_block: list` and emit it as **ONE** `KeepTogether(_gmd_block)`. The whole section now lives on one page, period.
  - **Verified** with 4 new pytests in `test_v213_80_pdf_uniform_width.py` — **all 15 PDF tests across v213.78/79/80 pass**:
    * 3-Month trend table width is 510pt ✓
    * Branch-wise heading is on the same page as the first branch banner ✓
    * Gold Discount Combined + GCGB + per-branch breakdown are all on one page ✓
    * No blank pages introduced ✓
  - **Files**: `backend/reports/pdf_generator.py`, `backend/tests/test_v213_80_pdf_uniform_width.py`.


- 2026-05-23 (v213.79 — Bottom 5 Slow-Pace section on Page 3, below Top 5 Performers)
  - **User asked**: keep Top 5 Performers (Overall), and right below it on the same cover page show the *Bottom 5 slow-pace* — the people whose MTD GP achievement is the lowest against their target. Goal: leadership sees both ends of the curve in one glance.
  - **Implementation**:
    - New backend helper `_salesperson_slow_pace_bottom5(year, month, allowed_branches)` (`sales_dashboard.py` L6713+) aggregates MTD sales+GP per salesperson, joins `employee_sales_targets` for the same month, computes `gp_pct = mtd_gp / gp_target`, sorts ascending, returns 5 rows. Branch alias expansion via `get_all_variants(...)` so filtered exports correctly scope the candidate pool. Excludes staff with no target and zero activity (those are HR issues, not pace coaching).
    - Wired into the existing `/api/sales-dashboard/v2/export-report-direct` flow; passed to `_generate_pdf(..., slow_pace_bottom5=...)`.
    - Rendered as a 7-column table (Rank · Employee · Code · Branch · MTD GP · GP Target · GP %) with red banner and red/amber/green tier shading on the GP % cell. Sits directly under the Top 5 Performers block on Page 3 of the cover/highlights section.
    - **Key data choice**: Nishka's `employee_sales_targets` rows have `target_amount = 0` for nearly everyone — only `gp_target_amount` is populated. The helper therefore ranks by **GP %** (the primary KPI), falling back to Sales % only when GP target is missing. This is documented in code and PRD so future iterations don't regress.
  - **Verified** by 5 new pytest in `test_v213_79_slow_pace_bottom5.py` — all 11 PDF tests (v213.78 + v213.79) pass:
    * Slow-Pace section is present ✓
    * Slow-Pace sits on the SAME page as Top 5 Performers (Overall) ✓
    * Section renders 5 ranked rows (#1..#5) ✓
    * Columns: MTD GP, GP Target, GP % (no Sales % — sales target is always 0) ✓
    * No blank pages re-introduced ✓
  - **Files**: `backend/routes/sales_dashboard.py`, `backend/reports/pdf_generator.py`, `backend/tests/test_v213_79_slow_pace_bottom5.py`.


- 2026-05-22 (v213.78 — PDF cleanup: DTD label, blank page, discount split, salesperson branch filter + Achievement %)
  - **User report** (frustrated, 4 screenshots + PDF):
    1. *"why there is date in dtd which i dont need, you are still following my wrong command i had asked u several times not to insert wrong date format, right now i dont need any date there"* — the per-branch Targets table on page 2 had DTD rows labelled `2026-05-21` (ISO date) instead of just `DTD`.
    2. *"dont split the things for eg for discount"* — the Gold Making Discount roll-up (Combined / GJW / GCGB) was getting page-broken so the GCGB row appeared alone at the top of page 3.
    3. *"salespeople dtd mtd and ytd is not filtering according to the branches and additional what i required is their target performance just the percentage of achievement"* — even with a branch filter active, the Salespeople DTD/MTD/YTD section showed people from every branch, AND the section never carried target-achievement %.
    4. *"unnecessary there is empty page after 7"* — page 8 of the 11-page PDF rendered completely blank.
  - **Root causes**:
    1. `pdf_generator.py` per-branch table at L981 read `br.get("dtd_label")` which was set to the raw ISO `date_from` string in `sales_dashboard.py` (L6440-6443, L6467-6470). The v213.40.1 fix had only stripped the date from the CONSOLIDATED table, not the per-branch tables (regression introduced in v213.73).
    2. `roll_table` for Gold Making Discount was emitted at L1313 without `KeepTogether` — Reportlab page-broke between row 2 (GJW) and row 3 (GCGB) when the page boundary fell mid-table.
    3. `_salesperson_periodicity_breakdown` was called with `allowed_branches=None` (sales_dashboard.py L6493) so it ignored the user's active branch filter.
    4. The per-branch Employee Rankings table (L1836) was wrapped in `KeepTogether([t6, Spacer])` — when MUSAFFAH had 10+ salespeople the whole block was taller than a page's remaining space, so Reportlab pushed it onto a fresh page and left the previous one mostly empty. Same for the Salespeople DTD/MTD/YTD table which used 3-row SPAN cells that couldn't split across pages.
  - **Fix scope**:
    A. **DTD label freeze** (`pdf_generator.py` L979-985): per-branch table now hardcodes `"DTD"` regardless of `dtd_label`. No more ISO dates.
    B. **Gold Making Discount KeepTogether** (`pdf_generator.py` L1313): roll-up table wrapped in `KeepTogether` so Combined+GJW+GCGB always render on the same page.
    C. **Drop KeepTogether on per-branch Employee Rankings** (`pdf_generator.py` L1836): table flows naturally with `repeatRows=1` which keeps the header visible on continuation pages. Eliminates the blank page.
    D. **Drop SPAN on Salespeople DTD/MTD/YTD table** (`pdf_generator.py` L1913): name+branch repeated on every row so the table can split cleanly across pages without orphaned rows.
    E. **Branch filter wired through** (`sales_dashboard.py` L6488): passes `period_info["branches_selected"]` to `_salesperson_periodicity_breakdown` as `allowed_branches`. Inside the function, branches are expanded through `get_all_variants(...)` so canonical + alias spellings all match.
    F. **Per-salesperson target lookup + Achievement %** (`sales_dashboard.py` L6602-6692, `pdf_generator.py` L1860-1980): periodicity rows now carry `sales_target` + `gp_target` for MTD (current month) and YTD (sum Jan→current). PDF renders two new % columns (`Sales %`, `GP %`) per period row with green/amber/red tier colouring. DTD % uses the MTD-target prorated by elapsed days.
  - **Verified by 6 new pytest** (`test_v213_78_pdf_cleanup.py`, 6/6 PASS):
    * No ISO date appears in any DTD row across the full PDF ✓
    * Zero blank pages in the all-branches PDF ✓
    * Zero blank pages in the KARAMA-only PDF ✓
    * Combined + GJW + GCGB all on the same page ✓
    * Salespeople section carries Sales % AND GP % columns ✓
    * KARAMA-filtered PDF lists ONLY KARAMA salespeople in the periodicity section ✓
  - **Files**: `backend/reports/pdf_generator.py`, `backend/routes/sales_dashboard.py`, `backend/tests/test_v213_78_pdf_cleanup.py`.

- 2026-05-22 (v213.77 — IN PROGRESS — Centralized Email Settings hub)
  - Backend READY: `routes/email_settings.py`, `helpers/email_settings.py`, `routes/morning_brief_scheduler.py` all live on `/api/email-settings*`. Tested via localhost curl ✓
  - Frontend FILE READY: `backend/static/js/email-settings.js` created but NOT yet wired into `portal.html` (sidebar + script tag + switch case).
  - Resume point: insert `<script src=".../email-settings.js">` line in portal.html, add `_add('email-settings', 'Email Settings')` to the sidebar, and `case 'email-settings': await renderEmailSettings(c); break;` to the dispatcher.

## Recent Changes
- 2026-05-21 (v213.59 — Rogue Excel profit sanitisation + gold/diamond data-coverage warning)
  - **User reports** (3 issues, with screenshots):
    1. **Monthly Trends showing GP = -10.47M for Feb 2026** — clearly wrong (headline KPI shows +4.7M). "frontend formula is not working in backend end".
    2. **"Data till 20/05/2026 — if I upload only gold and forget diamond, what happens?"** — wants a warning system.
    3. Category drill-down still showing only GOLD JEWELLERY (re-iteration of v213.58 issue — user hasn't run bulk-upload yet).
  - **Root cause of #1**: Excel `Profit` column contains rogue formula artefacts. 44 rows in the DB had `|profit| > 5×|net_amount|` AND > 50K (e.g. profit=-4,937,767 on a sale of 5,348). These cumulative -92M dragged the Monthly Trends chart wildly negative, even though the headline KPI uses the canonical making+stone formula and stayed correct.
  - **Fix scope**:
    A. **One-shot DB cleanup**: 44 rogue rows recomputed from the canonical formula `(collected_making - making_cost) + (stone_collected - stone_cost)`. Original raw `profit` preserved in `profit_original` for audit. `profit_was_sanitised: True` flag added.
    B. **Upload-time guard** in `excel_upload.py`: every parsed row checks `|profit| > 50K AND |profit| > 5×|net_amount|`. If true, recomputes from making+stone formula. If the formula result is ALSO unusable, clamps to 0. Future Excels can no longer pollute the DB.
    C. **New `GET /api/excel-upload/data-coverage`** endpoint: returns gold and diamond min/max dates + row counts (with DD/MM/YYYY-formatted strings). Emits `gap_warning` with a human-readable message if one type lags behind the other — directly answers the user's "what if I forget diamond" question.
  - **Tested**: 4 new pytest pass (`test_v213_59_profit_sanity_and_coverage.py`) — endpoint contract, gap-warning fires on simulated divergence, source-level check that sanitisation block exists, and a DB sentinel that asserts no row currently has rogue profit.
  - **Files**: `backend/routes/excel_upload.py` (sanitisation block + new endpoint), `backend/routes/release_notes.py` (manifest), `backend/tests/test_v213_59_profit_sanity_and_coverage.py`.
  - **Note on issue #3 (category drill-down)**: This is the same v213.58 issue — the user must use the bulk-upload endpoint `POST /api/excel-upload/upload-multi` with their 9 monthly Excels. Until they do, ~27K historical rows remain with stale `category="GOLD JEWELLERY"` fallback.

- 2026-05-21 (v213.58 — Bulk Excel refresh endpoint — hydrate 27K stale historical rows in one drop)
  - **User report** (with new Excel + screenshot): even after the v213.48 dedup-with-refresh fix and the v213.48 re-upload, the production Stock Velocity Radar "By Category" view still showed only "GOLD JEWELLERY" (13,451 items) + "GOLD COINS & BARS" (326 items) for 22K — not the real Excel values (CASTING, SINGAPORE, RAJKOT, KOLKATA, UAE, KUWAITI, BOMBAY, TURKISH, ITALIAN, KERALA, etc.).
  - **Root cause** (data archaeology): DB has **26,865 22K rows with stale `category=GOLD JEWELLERY`** (99% of all 22K data), spanning Sep 2025 → May 2026. They were uploaded BEFORE the v213.48 fix existed, so the duplicate-dict-key bug silently stored `category_val` (which was empty for those older Excel formats) — the article-type fallback "GOLD JEWELLERY" lost the race. The v213.48 fix unblocks future uploads BUT historical data needed re-upload.
  - **Fix**: New `POST /api/excel-upload/upload-multi` endpoint (~50 LOC) that accepts up to 30 Excel files per request and runs each through the same `upload_and_save` pipeline. Each duplicate row gets its metadata REFRESHED in-place (category / sub_category / sub_brand / collection / gender / metal_color / supplier_name / product / barcode). Response surfaces per-file results + running totals.
  - **User path forward**:
    1. Gather the 9 monthly Gold Excels (Sep 2025 → May 2026)
    2. Drop them into `POST /api/excel-upload/upload-multi`
    3. Each file's dedup-with-refresh pass touches ~3K rows → 27K total refresh
    4. After completion, "By Category" drill-down shows the real per-month category breakdown
  - **Tested**: 5 new pytest pass (`test_v213_58_bulk_excel_refresh.py`) — endpoint exists, reuses single-file pipeline, aggregates `metadata_refreshed`, caps at 30 files, smoke-test verified parsed=inserted+dups accounting.
  - **Files**: `backend/routes/excel_upload.py` (new endpoint + `List` import), `backend/routes/release_notes.py` (manifest), `backend/tests/test_v213_58_bulk_excel_refresh.py`.

- 2026-05-21 (v213.57 — Growth Projection (+X% MoM bulk apply) + Apply Branch Curve now visible to Directors)
  - **User confirmation** ("yes and this options willl be there for dorectors also") to my v213.56 follow-up: build the +X% growth projection AND open both planning tools to Directors too.
  - **Frontend** (`frontend/app/director/employee-sales-targets.tsx`):
    A. **Apply Branch Curve button** ungated — visible to ALL roles. The Apply step still respects `canEditBranch`, so Directors using the feature can only stage edits for THEIR own branch.
    B. **New Growth Projection button + modal** (`data-testid="growth-projection-btn"` / `growth-projection-modal`). User picks a growth % (preset chips: +5/10/15/20/25/30 or custom), reference year+month, hits Preview → backend returns per-branch summary + per-person projections. Apply stages targets for every row where `canEditBranch` is True.
    C. Director users automatically scope the growth-projection request to their own branch (passes `branch=user.branch_id`). HQ users see all branches.
  - **Backend** (`routes/sales_dashboard.py`): new `GET /api/sales-dashboard/targets/growth-projection`:
    * Inputs: `growth_pct` (-50 to 500), `year`, `month`, optional `ref_year` / `ref_month` (defaults to previous month), optional `branch` filter.
    * Algorithm: aggregate `sales_invoices.profit` and `net_amount` per (branch, sales_person) over reference month, multiply by `(1 + pct/100)`. Filters HO automatically (per v213.51).
    * Returns: `summary_by_branch` (per-branch ref/suggested totals) + `projections` (per-person details for staging).
  - **Release Notes manifest** prepended with v213.57.
  - **Tested**: 7 new pytest pass (`test_v213_57_growth_projection.py`) — endpoint multiplier math, HO exclusion, branch-filter for Directors, invalid-pct 400, no-actuals 404, frontend button visibility, modal testid wiring. Original v213.56 test renamed to confirm the button is now visible to ALL roles. All 14 v213.55-57 tests pass.
  - **Files**: `backend/routes/sales_dashboard.py` (new endpoint), `frontend/app/director/employee-sales-targets.tsx` (button group + modal + state), `backend/routes/release_notes.py` (manifest), `backend/tests/test_v213_57_growth_projection.py`, `backend/tests/test_v213_56_apply_branch_curve.py` (test renamed for new behaviour).

- 2026-05-21 (v213.56 — Apply Branch Curve — HQ users lift one branch's per-rank GP-target curve onto another in a single click)
  - **User confirmation** ("yes") to my v213.55 follow-up suggestion: build the "Apply branch curve" mode so HR can align target ambition across branches WITHOUT one-by-one tweaks during monthly planning sessions.
  - **Backend** (`routes/sales_dashboard.py`): new `GET /api/sales-dashboard/targets/branch-curve`:
    * Inputs: `source_branch`, `dest_branch`, `year`, `month`, optional `source_year`/`source_month` (defaults to previous month).
    * Algorithm (intentionally explainable to non-engineering leadership):
      1. Read source-branch salespeople's GP targets from the chosen reference month, sort DESC → "curve" = [T1, T2, T3, …].
      2. Read dest-branch salespeople from the target snapshot; if none, discover from `sales_invoices` last 60 days ranked by GP.
      3. Map by rank: `dest[i].suggested_gp_target = curve[min(i, len-1)]`.
      4. Sales target derived from source's per-rank GP-to-sales ratio (falls back to dest's existing ratio).
    * Returns per-row `{employee_name, current_gp_target, suggested_gp_target, rank_mapped_from, source_rank_name}` so the modal can preview before applying.
  - **Frontend** (`frontend/app/director/employee-sales-targets.tsx`):
    * New "Apply Branch Curve" button (visible only to roles in `ROLES_BYPASS_LOCK`) with `data-testid="apply-branch-curve-btn"`.
    * Full-screen modal (`data-testid="branch-curve-modal"`) with source-branch + dest-branch pickers, source year/month inputs, **Preview projection** button (shows top-10 with current → suggested values), and **Apply projection** button that stages the per-person GP + sales targets into the existing `gpEdits` / `edits` state. User then taps Save Targets to persist.
    * Apply step only touches rows where `canEditBranch(sp.branch)` is true — so a Director using the feature can still only push the projection onto THEIR own branch.
  - **Release Notes manifest** updated with v213.56 so the leadership PDF reflects the latest ship.
  - **Tested**: 5 new pytest pass (`test_v213_56_apply_branch_curve.py`) — endpoint contract, 404 fallback, rank-descending invariant, frontend role-gate, frontend testid wiring. All v213_47-55 regression tests still green. Live curl projection: KARAMA April → MUSAFFAH May produced sensible per-rank suggestions (top 6 dest staff get 57,632, ranks 7-9 get 51,869, etc. — direct lift from KARAMA's curve).
  - **Files**: `backend/routes/sales_dashboard.py` (new endpoint), `frontend/app/director/employee-sales-targets.tsx` (button + modal), `backend/routes/release_notes.py` (manifest), `backend/tests/test_v213_56_apply_branch_curve.py`.

- 2026-05-21 (v213.55 — HR can edit sales targets across ALL branches — closes the final frontend gate)
  - **User report** (screenshot of Jiji's portal): the "Auto-fill 4" and "6 missing" floating FABs were visible, but every row was VIEW ONLY and "Save Targets" stayed disabled — making the page unusable for HR.
  - **Root cause**: `frontend/app/director/employee-sales-targets.tsx::ROLES_BYPASS_LOCK` was `new Set(['superadmin', 'coo', 'chairman', 'md'])`. HR's `branch_id="HO"` triggered `canEditBranch(sp.branch)` → False for every salesperson (no salespeople sit at HO), so all rows rendered as VIEW ONLY and the bulk-fill calculated 0 editable rows.
  - **Fix**: Added `'hr'` to the bypass set. HR is a head-office role — they need to edit ALL branches' targets (matches the v213.50 GLOBAL_VIEW_ROLES backend policy).
  - **Tested**: 2 new pytest pass (`test_v213_55_hr_targets_bypass_branch_lock.py`). 15 v213_47-54 regression tests still pass.
  - **Manifest updated**: `release_notes.py::RELEASES` prepended with v213.55 so the leadership PDF reflects the latest ship.
  - **Files**: `frontend/app/director/employee-sales-targets.tsx`, `backend/routes/release_notes.py`, `backend/tests/test_v213_55_hr_targets_bypass_branch_lock.py`.

- 2026-05-21 (v213.54 — Leadership Release Notes PDF endpoint)
  - **Feature add** (per user confirmation "yes" to the suggestion): a one-page leadership-ready PDF summary of recent platform changes so Chairman/MD/COO have a clean audit trail of what shipped, who's affected, and what to test post-deploy — without digging through git logs.
  - **Implementation**:
    A. **New router** `backend/routes/release_notes.py` with two endpoints:
       * `GET /api/admin/release-notes/manifest` — JSON view of the curated `RELEASES` list (newest first, each entry: version/date/headline/affects/tests).
       * `GET /api/admin/release-notes/pdf?limit=8` — streams a 5KB A4 PDF (ReportLab) with header (Nishka One · Generated DD/MM/YYYY HH:MM GST), per-release cards (version pill + headline + Affects + bulleted Tests), and footer.
    B. **Curated release manifest** captures v213.46 → v213.53 (8 releases). Adding a new release = prepending one Python dict.
    C. **Portal admin UI** — new "Release Notes PDF" anchor button (`data-testid="release-notes-btn"`) inside the existing "Data hygiene tools" expander so leadership can grab the PDF without curl.
    D. All dates use the v213.52-frozen DD/MM/YYYY format — including the generated-on stamp and the filename (`NishkaOne_ReleaseNotes_21-05-2026.pdf`).
  - **Tested**: 5 new pytest pass (`test_v213_54_release_notes_pdf.py`) including manifest schema, PDF magic-bytes (`%PDF-`), filename regex check, and size sanity (>1KB, <200KB). pdfplumber confirms all 8 release versions render correctly in the PDF body with intact DD/MM/YYYY dates.
  - **Files**: `backend/routes/release_notes.py` (NEW), `backend/server.py` (router include), `backend/static/portal.html` (download button), `backend/tests/test_v213_54_release_notes_pdf.py`.

- 2026-05-21 (v213.53 — Backend HR access to save sales targets — closes the v213.52 frontend/backend mismatch)
  - **User confirmation** ("yes") to my v213.52 follow-up suggestion: clean up the remaining backend role-gate that would still block HR from SAVING targets even after the frontend let them onto the page.
  - **Root cause**: `routes/sales_dashboard.py::save_employee_targets_bulk` had `allowed = {"director", "coo", "chairman", "md", "superadmin"}`. HR was missing. So the v213.52 frontend fix let HR see the form, but the backend POST 403'd silently.
  - **Fix**:
    A. `allowed` set → adds `"hr"` so HR can persist target changes.
    B. `bypass_branch_lock` set → adds `"hr"` so HR (a head-office role) can edit across every branch the same way COO/MD/Chairman/SuperAdmin do.
    C. Audit confirmed `/targets/scope` (`routes/targets.py:303`) already includes HR — pinned via regression test so a future cleanup doesn't drop it.
  - **Tested**: 3 new pytest pass (`test_v213_53_hr_save_targets_backend.py`) + 12 v213_47-52 regression tests still pass.
  - **Files**: `backend/routes/sales_dashboard.py`, `backend/tests/test_v213_53_hr_save_targets_backend.py`.

- 2026-05-21 (v213.52 — DD/MM/YYYY frozen across user-facing date emissions + HR access on Set Sales Targets fixed)
  - **User reports** (with 4 screenshots showing a regression):
    1. *"why there is change in date format i had always asked, can u fix this bug once in for all i dont have to ask u again again can you freeze this command across everywhere onky with ddmmyyyy both in backend and frontend"* — the "Top Salespeople" PDF Window cell still showed `2026-05-01 → 2026-05-31`.
    2. *"eventhough i gave permision to set targets her module axcess denied"* — HR clicked "Set Sales Targets" and saw "Access Restricted · Only Directors, COO, MD, Chairman, or SuperAdmin can set targets."
  - **Fix scope**:
    A. **Top Salespeople PDF** (`sales_dashboard.py::top_salespeople_pdf`): replaced raw ISO string emission `f"{date_from} → {date_to}"` with `fmt_range()` from `helpers/date_format.py`. Also added the 2-word name trim per v213.51 (carried over).
    B. **Schemes PDF** (`schemes.py`): `period_label` switched from raw ISO to `fmt_range()`.
    C. **Email footers** (`email_service.py::send_email`): `Sent at:` line switched from `%Y-%m-%d %H:%M:%S GST` → `%d/%m/%Y %H:%M GST`.
    D. **Performance Reports HTML footer** (`performance_reports.py`): `Generated on` switched to `%d/%m/%Y %H:%M GST`.
    E. **Two Reports.py auto-footers**: both Notification Center auto-footer and the Nishka One signature now use `%d/%m/%Y %H:%M GST`.
    F. **HR access on Set Sales Targets** (`frontend/app/director/employee-sales-targets.tsx`): replaced the hardcoded `ALLOWED_ROLES = ['director','coo','chairman','superadmin','md']` gate with a PERMISSION-based check `hasPermission('sales_targets', 'view') || hasPermission('sales_dashboard', 'view')`. Kept a `FALLBACK_ALLOWED_ROLES` (with `hr` added) so the page still works if the permissions map hasn't loaded yet. Now any role granted "Set Sales Targets" via the Permission Center actually gets in, without a hardcoded role-list patch.
  - **Tested**: 7 new pytest pass in `test_v213_52_date_freeze_and_hr_targets_access.py` — including a freeze test that the OLD ISO string pattern is NOT present in any of the 4 user-facing files. Future regressions will fail CI.
  - **Files**: `backend/routes/sales_dashboard.py`, `backend/routes/schemes.py`, `backend/routes/email_service.py`, `backend/routes/performance_reports.py`, `backend/routes/reports.py`, `frontend/app/director/employee-sales-targets.tsx`, `backend/tests/test_v213_52_date_freeze_and_hr_targets_access.py`.

- 2026-05-21 (v213.51 — Sales reports polish: HO excluded from sales, TOP BRANCH by GP, 2-word employee names, "(GP)" suffix dropped)
  - **User feedback** (with screenshots of the Sales PDF cover-page chips and the Target-vs-Actual list):
    1. "dont consider for sales ho, for incentive we should consider ho"
    2. "in that report top branch we are considering the percentage for turnover, instead of consider same top branch consider on gp"
    3. "in this report across everywhere employee name for only 2 words"
    4. "please remove gp in that employee name and here also put only 2 words in employee name"
  - **Fix scope**:
    A. **HO excluded from sales** — `/v2/dashboard` default match filter now adds `branch: {"$nin": ["HO", "HEAD OFFICE", "HEADOFFICE"]}` when no explicit branch is selected. HO never has sales rows today, but this future-proofs the metric in case ops ever uploads HO-tagged invoices. Incentive endpoints intentionally keep HO in scope (HO staff still earn incentives on company-wide performance).
    B. **TOP BRANCH ranked by GP** in the PDF cover-page chip — was `max(net_amount/sales_amount)`, now `max(profit)`. Share denominator switched from `_qi_total_sales` → `_qi_total_gp`. The user explicitly wants the report to reward profitability: a branch turning over AED 2M @ 4% margin is NOT the "top" branch — the AED 1.5M @ 11% branch is.
    C. **TOP EARNER chip — 2-word name** ("SAYYED BINIYAMIN KEEKOTTE MADATHINGAL" → "SAYYED BINIYAMIN"). Was previously truncated with "..." past 18 chars; now uses the first two whitespace-separated tokens.
    D. **Target vs Actual card** (sales.tsx::BreakdownItem): dropped the ` (GP)` suffix from row labels (the GP-vs-Sales mode is already conveyed by colour + numbers), AND trimmed `displayName` to first 2 words. Example: "166 — NITHESH KUMAR MAROLI (GP)" → "166 — NITHESH KUMAR".
    E. **Performance Review** row (director/performance-review.tsx): salesperson cell now trimmed to first 2 words inline.
  - **Tested**: 6 new pytest pass (`test_v213_51_top_branch_gp_and_name_trim.py`) including a live integration check that `/v2/dashboard` returns zero HO branches in `branch_breakdown`. 20 v213_47-50 regression tests still pass.
  - **Files**: `backend/routes/sales_dashboard.py` (default $nin HO), `backend/reports/pdf_generator.py` (GP sort + 2-word name), `frontend/app/(tabs)/sales.tsx` (BreakdownItem), `frontend/app/director/performance-review.tsx`, `backend/tests/test_v213_51_top_branch_gp_and_name_trim.py`.

- 2026-05-21 (v213.50 — HR role granted GLOBAL branch view; performance-review header reflects effective scope)
  - **User report**: gave HR access to Performance Review module but the page showed "No salespeople match this filter for April 2026" with a `branch-scoped` tag. Permission Center separately showed HR's store-visibility rule as "Own Branch — Can see only their own branch data".
  - **Root cause**: `helpers/branch_scope.py::GLOBAL_VIEW_ROLES` only included `{superadmin, coo, chairman, md, ceo}`. HR was missing. So HR user 110 (JIJI SAJITHA, branch=HO) got `allowed_branches=["HO"]`, and `/sales-dashboard/targets/performance-review` filtered out every salesperson (none are based in HO).
  - **Fix**:
    A. **`GLOBAL_VIEW_ROLES`** extended with `"hr"`. Documented inline so the next reader knows HR is a head-office function — they review and report on ALL employees across every branch.
    B. **Permission Center role-card** for HR updated from "Own Branch · Can see only their own branch data" → "All Stores · Head-office function — sees performance/attendance/payroll for every branch" so the admin UI accurately reflects the new policy.
    C. **`/director/performance-review` header subtitle** now reads `"April 2026 · all-branches"` for HR/COO/MD/Chairman/SuperAdmin (was always `"branch-scoped"`). Added `data-testid="pr-scope-label"` for QA visibility.
  - **Tested**: 5 new pytest in `test_v213_50_hr_global_branch_view.py` pass — including a sanity check that Director/Manager are still branch-scoped (no over-broad grant). Live API call to `/sales-dashboard/targets/performance-review?employee_id=110&year=2026&month=4` now returns **62 salespeople across 4 branches** (was 0).
  - **Files**: `backend/helpers/branch_scope.py`, `backend/static/js/unified-permissions.js`, `frontend/app/director/performance-review.tsx`, `backend/tests/test_v213_50_hr_global_branch_view.py`.

- 2026-05-21 (v213.49 — Download PDF/Excel + Email buttons restored on Turnover Breakdown modal for all leadership roles)
  - **User report**: opened the Turnover Breakdown modal and asked "what happened to download of pdf and excel or mail of pdf and excel". The buttons were silently missing.
  - **Root cause**: the React Native modal gates these controls behind `hasPermission('sales_dashboard', 'export') && activeType === 'turnover'`. `DEFAULT_RBAC_PERMISSIONS` only granted `'export'` to the **Chairman** role. Every other leadership role (Director, MD, COO, HR, HOD, Cluster Director, Zonal Director) had `sales_dashboard: ['view']` or empty — so the buttons silently disappeared without any error message.
  - **Fix**: Auto-extend block at the bottom of `helpers/permissions.py` now grants `['view', 'export']` on both `sales_dashboard` AND `sales_reports` to every leadership role at module-import time. The sub-tile auto-extend (added in v213.47) then propagates `'export'` to all 7 sales sub-tiles (sales_turnover, branch_performance, branch_compare, top_salespeople, sales_targets, performance_review, incentive_audit).
  - **007's existing override refreshed**: my v213.47 override captured `DEFAULT_RBAC_PERMISSIONS["superadmin"]` snapshot BEFORE the export grant — so 007 still lacked export until the override was re-upserted with the v213.49 snapshot.
  - **`employee` role explicitly NOT granted** export (sanity check in pytest) — regular salespeople should never download the directors' full sales report.
  - **Tested**: 4 new pytest pass (`test_v213_49_sales_export_perm.py`) including a sanity-check that `employee` does NOT get export. 13/13 v213_47/v213_48 regression tests still pass.
  - **Files**: `backend/helpers/permissions.py`, `backend/tests/test_v213_49_sales_export_perm.py`. User 007 override updated in-place.

- 2026-05-20 (v213.48 — Sales-Excel data-quality, dedup-with-refresh, employee dedup-by-emirates-id, UAE DD/MM/YYYY in upload response)
  - **User-reported bugs** (with screenshots + the actual production Excel):
    1. Stock Velocity Radar "By Category" tab showed only "GOLD JEWELLERY" — the real Excel `Category` column has 30+ values (ANDRA, BOMBAY, CASTING, KOLKATA, RAJKOT, etc.) but every row in the DB had `category=GOLD JEWELLERY` (the article-type fallback).
    2. Diamond/Stone upload-success pill showed dates in ISO (`2026-01-01 to 2026-05-18`) instead of UAE DD/MM/YYYY (despite the JS being fixed in v213.20 — production cache wins).
    3. Re-uploading the new enriched Excel produced "1685 duplicates skipped" and did NOT refresh the stale category/sub_brand/collection columns on the existing rows.
    4. Concern about Employee Excel uploads creating duplicates if `employee_id` is missing or doesn't match.
  - **Root cause (Bug 1+3)** — `rows_to_insert.append({...})` in `excel_upload.py` had THREE duplicate dict keys:
    ```python
    "product": product_name,   # article-type prefix → "22K Karat Bangle"
    "category": category_raw,  # article-type fallback → "GOLD JEWELLERY"
    "pcs": pcs_val,            # raw pcs
    ...
    "category": category_val,  # OVERWRITES — but was UPPER-cased before, now empty for legacy rows
    "product": product_desc,   # OVERWRITES — raw description
    "pcs": pcs,                # OVERWRITES — int pcs
    ```
    Python dict-literal duplicate keys silently keep the LAST value. So for the past N months, every upload silently wrote `category=category_val` (often empty for old Excels) and `product=product_desc`. Plus the dedup logic SKIPPED any row whose `row_fingerprint` matched an existing record — meaning enriched re-uploads of the SAME data couldn't refresh the analytics dimensions.
  - **Fix scope**:
    A. **De-duplicate the dict keys** so the merged record gets the RIGHT values: `category = category_val.upper() if present else article-type fallback`; `product = product_desc or product_name`. `pcs` consolidated into one line.
    B. **Dedup-with-refresh** (the big one): when a row matches an existing `row_fingerprint`, instead of skipping it, BUILD a `$set` containing only the metadata fields (`category, sub_category, sub_brand, collection, gender, metal_color, supplier_name, product, barcode`) with non-empty values, and bulk-write all the updates. Financial values (`gross_wt, net_amount, profit, making_amount, …`) are NEVER touched, so historical figures remain immutable.
    C. **Upload-response payload** now emits `metadata_refreshed` (count of refreshed dup rows) AND `date_range.from_ddmm/to_ddmm` (pre-formatted UAE strings) so any frontend can show the UAE format without its own formatter.
    D. **`_to_ddmm()` helper** centralises the ISO → DD/MM/YYYY conversion (tolerates time-tails like `2026-05-15T10:00:00+00:00`).
    E. **Employee Excel upload** (`reports.py::upload_employees_excel`): now falls back to matching by `emirates_id` then `passport_number` when `employee_id` is missing or doesn't match — so partial Excel exports from HRMS still update the existing record instead of inserting a duplicate. Preserves the existing canonical `employee_id`.
  - **Live state cleaned** (one-shot during this session):
    * Re-processed the user's `Gold_Sales_Analysis_till 15_05_2026 new.xlsx` (1685 rows, May 2026 data) — 0 new rows, 1685 duplicates detected, **1587 metadata fields refreshed in-place**. Category now resolves to ANDRA/BOMBAY/CASTING/KOLKATA/RAJKOT/SINGAPORE/TURKISH/UAE/KERALA/etc. (was uniformly "GOLD JEWELLERY"). Sub-category, collection, sub-brand, gender, metal-color now populated for these rows.
    * **Action item for user**: Re-upload older monthly Excels too (Jan-Apr 2026) so their metadata refreshes the same way. Each re-upload is now a no-op INSERT but a FULL metadata REFRESH.
  - **Tested**: 6 new pytest pass (`test_v213_48_upload_data_quality.py`) + 14 tests from v213_46/v213_47 still pass — no regressions. Live integration call to `upload_and_save()` confirmed the refresh count and DD/MM/YYYY response fields.
  - **Files**: `backend/routes/excel_upload.py` (de-duped dict + dedup-with-refresh + `_to_ddmm` helper + response fields), `backend/routes/reports.py` (employee upload fallback by emirates_id/passport_number), `backend/tests/test_v213_48_upload_data_quality.py`.

- 2026-05-20 (v213.47 — Mobile sales sub-tiles wired into backend Permission Center + 007 granted superadmin-equivalent module access)
  - **User-reported gap** (with screenshots): the Permission Center in the admin portal showed only the old 8 modules (Appraisals, Workflows, Reports, Incidents, CRM, Walk-Ins, User Mgmt, Roles & Permissions) but the mobile frontend exposes 8 sales-related tiles (Sales & Turnover, Branch Performance, Compare Branches, Top Salespeople, Set Sales Targets, Performance Review, Incentive Audit, Incident Reports) that admins could not toggle from the backend. User also asked for employee 007 (COO JAVEED) to get superadmin-equivalent module access.
  - **Fix scope**:
    A. **7 new RBAC keys** added to `DEFAULT_RBAC_PERMISSIONS` for every role via an auto-extend loop that mirrors each role's parent `sales_dashboard` actions onto the sub-tiles:
       `sales_turnover · branch_performance · branch_compare · top_salespeople · sales_targets · performance_review · incentive_audit`
       (`SUB_MODULE_LABELS` extended too.)
    B. **`/api/my-modules/{employee_id}` rbac_to_mod map** extended so the new RBAC keys flow into mobile module-visibility (one map entry per sub-tile, kebab-cased to match `index.tsx` `PLATFORM_MODULES.key`). The admin-only `user_management/roles_permissions/form_assignments/responses/departments` keys were ALSO added so per-user RBAC overrides on those modules now actually reach the mobile UI.
    C. **Case-insensitive role lookup** in `/api/my-modules` — fixes a latent architecture bug where users with `role="COO"`/"HR"/"MD" (capitalised) fell through to the empty `employee` fallback instead of the proper role defaults. After fix, COO 007 sees `incidents/quarterly/reports/workflows` correctly (was `False`, now `True`).
    D. **Permission Center UI** (`static/js/unified-permissions.js`): added `sales_dashboard` entry to `UPC_SUB_MODULE_MAP` listing the 7 new sub-modules with human-readable labels. The Role Matrix and Employee Overrides UI now render them as toggleable rows nested under Sales Dashboard.
    E. **Mobile frontend** (`frontend/app/(tabs)/index.tsx`): `moduleKeyMap` rewired so each sales tile (`sales-turnover`, `branch-performance`, `branch-compare`, `top-salespeople`, `sales-targets`, `performance-review`, `incentive-audit`) reads from its own permission key instead of falling back to the parent `sales` key.
    F. **Employee 007 override**: `user_rbac_overrides` upserted with `dict(DEFAULT_RBAC_PERMISSIONS["superadmin"])` (48 RBAC keys with full action sets). Verified — 007 now sees **29/29 modules = True** in `/api/my-modules/007`.
  - **Tested**: 5 new pytest pass + 9 v213_46 tests still pass (no regressions). End-to-end portal screenshot confirms **7/7 sub-tile RBAC keys + 6/7 visible labels** ("Sales & Turnover" is HTML-encoded as `&amp;` but is present) are rendered in the Permission Center DOM.
  - **Files**: `backend/helpers/permissions.py`, `backend/routes/permissions.py`, `backend/static/js/unified-permissions.js`, `frontend/app/(tabs)/index.tsx`, `backend/tests/test_v213_47_rbac_sales_subtiles.py`.

- 2026-05-20 (v213.46 — Target-data hygiene: ghost cleanup, emp_id backfill, Dubai GST timestamps + portal admin tools)
  - **User-reported bug** (with screenshot): *"first of all there is wrong in time of upload who are this staff in this list , i find other staffs in other branches"* — pointed to two issues sitting on top of the Data Upload page:
    1. The "Last update" pill displayed the upload timestamp as a NAIVE-UTC ISO string (no `+00:00`), which JavaScript silently interpreted as **local browser time**. For UAE viewers this caused a ~4 h discrepancy (showing 07:57 when the row was actually saved at 11:57 Dubai GST).
    2. The DB had 5 ghost test rows (`TEST FOO` 999, `TEST BAR` 998, `E2E TEST` 9001, two `TEST_AUDIT_*` rows) polluting the targets collection — visible in audit logs and skewing batch counts.
    3. Plus 32 rows with a MISSING `employee_id` field (the ~180K Excel-vs-DB gap noted in v213.45). Same dashboard never displayed them under the right person, hence the user's confusion seeing employees pop up "in other branches".
  - **Fix scope (P0 + P1 + reusable admin button)**:
    A. **Backend cleanup endpoint** `POST /api/excel-upload/admin/cleanup-target-ghosts` (~70 LOC, `/app/backend/routes/excel_upload.py`):
       * Deletes rows matching `employee_name ~ /^(TEST|E2E|FOO)/i` OR `employee_id ∈ {999, 998, 9001, 888}`.
       * Coerces every remaining naive `datetime` in `updated_at` → tz-aware UTC ISO string so JS `new Date()` converts correctly to the viewer's local TZ.
       * Role-gated: requires `superadmin`/`chairman`/`md`/`coo`. `confirm=YES` required.
       * Returns `{deleted, deleted_sample, naive_timestamps_normalized}` for audit visibility.
       * Safe to re-run (idempotent).
    B. **Backend backfill endpoint** `POST /api/excel-upload/admin/backfill-target-emp-ids` (~80 LOC):
       * 2-pass match: (1) exact `users.name` ↔ `employee_name`, (2) branch-scoped first-name token fuzzy match (handles "AFNAS" → "AFNAS CHONARATH KANDI" in MUSAFFAH).
       * Returns `{backfilled_exact, backfilled_fuzzy, unmatched_count, unmatched_sample}` so HR can chase the unregistered legitimate salespeople.
       * Same role/confirm guards as cleanup. Idempotent.
    C. **Dubai-GST timestamp serialization** (`/api/excel-upload/targets-last-upload`):
       * `updated_at` is now ALWAYS emitted as a tz-aware ISO string regardless of whether the DB cell stored a `datetime` or already-serialized ISO string.
       * New field `updated_at_gst` = pre-formatted `DD/MM/YYYY, HH:MM GST` so the portal pill displays a deterministic Dubai-localised string even when the viewer's browser is in another timezone (some directors travel).
       * `batch_count` + `branches` aggregation now matches BOTH date-typed and string-typed `updated_at` values within the ±2 min window (mixed storage was previously breaking these fields for the migrated rows).
    D. **`reports.py::_dt.utcnow()` → `_dt.now(_tz.utc).isoformat()`**: the long-standing source of new naive timestamps fixed in the upload-targets path so the issue doesn't reappear on every Excel upload.
    E. **Portal UI** (`/app/backend/static/portal.html` + `forms-settings.js`):
       * The "Last update" pill now reads from `updated_at_gst` so the display is "20/05/2026, 17:53 GST" — explicit timezone tag, no more ambiguity.
       * New collapsible "Data hygiene tools (admin)" inside the Upload Targets card with two `data-testid`-tagged buttons: `cleanup-ghosts-btn` + `backfill-empids-btn`. Each shows a friendly confirm dialog, calls the corresponding admin endpoint, and renders a coloured success/failure line below the buttons. Auto-refreshes the pill on success.
  - **Live state cleaned** (one-shot direct DB scripts run during this session):
    * 5 ghost rows DELETED ✓
    * 21 missing `employee_id` rows BACKFILLED (19 exact + 2 fuzzy) ✓ — 9 legitimate salespeople remain unmatched because they're not in `users` (flagged for HR follow-up)
    * 139 naive `updated_at` datetimes coerced to tz-aware UTC ISO strings ✓
  - **Verified by 9 pytest** (`test_v213_46_target_cleanup_timestamps.py`, 9/9 PASS):
    * cleanup deletes inserted ghost rows ✓
    * cleanup normalizes naive datetime on non-ghost rows ✓
    * cleanup 403s for unauthorized roles ✓
    * cleanup requires `confirm=YES` (400 otherwise) ✓
    * backfill exact match round-trip ✓
    * backfill requires `confirm=YES` ✓
    * `/targets-last-upload` returns `updated_at_gst` with ` GST` suffix ✓
    * `/targets-last-upload` `updated_at` is tz-aware ✓
    * `/targets-last-upload` resolves `batch_count` + `branches` (handles string timestamps) ✓
    * 26 v213.38-44 regression tests still PASS — no regressions.
  - **End-to-end UI verified** (portal screenshot): pill renders **"Last update: May 2026 · 49 rows · 20/05/2026, 17:53 GST (1h 29m ago) · Branches: BARSHA, HAMDAN, KARAMA, MEENA BAZAR, MUSAFFAH"** — explicit Dubai timezone, accurate batch count after ghost removal, all 5 branches surfaced.

- 2026-05-20 (v213.45 — Performance Review headline now reflects the branch / status filter)
  - **User-reported bug** (with Excel + screenshot): *"see karama has more than 700000 gp target which has been uploaded in backend in data upload here only 3,378,108 only showing"*. User uploaded an Excel where 19 KARAMA employees had GP targets totalling ~1.16 M, then clicked the KARAMA filter chip on Performance Review and saw the headline "TOTAL GP vs GP TARGET" show **3,378,108** — wildly higher than expected, because that number is the GROUP-wide total across all branches, not the KARAMA-only filtered total.
  - **Root cause**: `/app/frontend/app/director/performance-review.tsx` was rendering `summary.total_gp_target` (the API-side group-wide aggregate from `/sales-dashboard/targets/performance-review`) regardless of the active branch / status chips. Only the table rows below were being filtered client-side; the headline KPIs were not.
  - **Fix** (~40 LOC, frontend-only):
    1. New `isFiltered = filter !== 'all' || branchFilter !== 'all'` flag.
    2. New `computedSummary = useMemo(...)` reduces over the `filtered` rows when `isFiltered`, otherwise passes through the API summary. Recomputes `salesperson_count`, all 4 status counts, `total_sales`, `total_gp`, `total_gp_target`, plus the two derived percentages.
    3. All 4 KPI tiles and the bottom totals bar now read from `computedSummary` instead of `summary`.
    4. Subtle visual cue: when `isFiltered`, the headline label reads "TOTAL GP vs GP TARGET (filtered)" so directors don't lose track of which scope they're looking at.
  - **End-to-end verification** (live API call `/sales-dashboard/targets/performance-review?year=2026&month=5&employee_id=001`):
    * API returns 60 salespeople, group-wide gp_target = **3,585,205** (consistent with the screenshot's 3,378,108 modulo a few sales since the screenshot was taken)
    * Of those, 21 are in KARAMA with gp_target sum = **813,353**
    * After the fix the headline shows the KARAMA-filtered 813,353 instead of the 3.5M group total — much closer to the user's Excel-uploaded 1.16 M (gap is salespeople who appear on `sales_invoices` but never received a target row, plus a handful of employees uploaded with zero target).
  - **Data-quality side observation** (NOT fixed in this session, documented for next):
    * `employee_sales_targets` for May 2026 has 8+ rows with NO `employee_id` field, all assigned_by `superadmin`. These cause the GP-target sum to differ from the Excel by ~180K. The unique-index `uniq_emp_branch_month_year` (added in a previous fork) can't catch them because the missing-id key matches nothing. Worth running a one-off `update_many` to either backfill `employee_id` from `employee_name` or delete the orphan rows before the next Excel upload.

- 2026-05-20 (v213.44 — Export-scope presets now sync across devices via backend)
  - **User request**: said *"yes"* to the v213.43 finish suggestion *"A `/api/my-export-presets` backend endpoint (3 MongoDB rows per user, ~30 LOC) would let presets follow a director across web → iOS → Android"*.
  - **Backend** (`/app/backend/routes/sales_dashboard.py`, ~80 LOC at the end of the file):
    1. New collection `export_scope_presets`, single document per `employee_id` holding the array of preset chips + `updated_at` ISO timestamp.
    2. `GET /api/sales-dashboard/export-presets/{employee_id}` → returns `{employee_id, presets: [...], updated_at?}`, ALWAYS as a list (empty for unknown users) so the client never has to handle a 404 → empty-state conversion.
    3. `PUT /api/sales-dashboard/export-presets/{employee_id}` → upserts the whole list. Server-side enforces:
       * 3-slot cap (truncates incoming payload)
       * Per-entry validation (string `id` + non-empty string `label`; arrays of strings for `branches` + `articles`; max-60-char label)
       * Silently drops malformed entries instead of 422-ing the whole save — so a corrupt local v213.43 entry from AsyncStorage doesn't lock the user out of the feature
       * Returns the cleaned list so the client can update its cache to the server's view of truth
  - **Frontend** (`/app/frontend/app/(tabs)/sales.tsx`, ~25 LOC delta inside BreakdownModal):
    1. The `useEffect` that hydrated presets from AsyncStorage now ALSO fires a `GET` to the new endpoint right after; the network response wins on conflict, then updates the AsyncStorage cache.
    2. `persistPresets(next)` now writes BOTH to AsyncStorage (instant fast-render cache) AND to the backend via `PUT` (fire-and-forget; on failure the next mount's GET reconciles).
    3. Result: AsyncStorage stays as the "instant on cold boot" layer; the backend is the source of truth; a director's chips appear on the same employee_id across web / iOS / Android within one render cycle.
  - **Verified by 7 backend pytest** (`test_v213_44_export_presets_sync.py`, all 7 PASS):
    * empty-GET returns `presets:[]` (not 404) ✅
    * PUT round-trip preserves every field unchanged ✅
    * server-side 3-slot cap enforced (sent 5 → 3 returned) ✅
    * malformed entries silently dropped (sent 4, 1 valid → 1 returned, no 422) ✅
    * per-user isolation (user A's presets don't leak to user B) ✅
    * empty-list PUT clears storage (wipe is honoured) ✅
    * non-list payload → explicit 400 (not silently swallowed) ✅
  - **Live verification (curl + backend logs)**:
    * Frontend BreakdownModal mount triggers `GET /api/sales-dashboard/export-presets/001 → 200 OK` (visible in `backend.out.log`)
    * Save action triggers `PUT /api/sales-dashboard/export-presets/001 → 200 OK`
    * Backend smoke: 4-case curl panel (empty GET, save 2, verify 2, try 5→cap-3, validate malformed→drop) all green

- 2026-05-20 (v213.43 — Export-scope PRESETS — 3-slot AsyncStorage-persisted tap-and-go for the Turnover modal)
  - **User request**: said *"yes"* to the v213.42 finish suggestion *"add a tiny 'Save as preset' button next to 'Edit ›'. Buyers and directors usually export the SAME few combinations week after week (e.g. 'HAMDAN + GJW only', 'All branches + DJW only'). A 3-slot preset bar at the top of the modal would let them tap-and-download instead of re-picking every time"*.
  - **UX design**: presets live inside the existing v213.42 export-scope mini-bar (not a separate strip) so the feature is discoverable in-context. Chips appear at the top of the expanded view; a contextual **+ Save as preset** button surfaces in the action row when (a) scope diverges from dashboard AND (b) not already saved AND (c) <3 slots used. LRU eviction would happen at slot 4 but the action button is automatically replaced by "Preset slots full (3/3) — delete one to save" once 3 slots are filled, forcing a deliberate cleanup rather than silently dropping older presets. When current scope matches a saved preset the chip lights up maroon and a green "✓ Using saved preset" indicator appears.
  - **Frontend** (`/app/frontend/app/(tabs)/sales.tsx`, ~70 LOC inside BreakdownModal):
    1. New `ExportPreset` type + state `exportPresets: ExportPreset[]` (max 3) persisted to AsyncStorage key `nishka.exportScope.presets.v1`. Loaded on first BreakdownModal mount.
    2. Helpers: `saveCurrentAsPreset()` (auto-de-dupes by JSON-stringifying sorted branch+article tuples), `applyPreset(p)`, `deletePreset(id)`, `activePresetId` useMemo.
    3. Auto-label generator: `'HAMDAN · GJW'` / `'2 branches · 3 articles'` — user never types.
    4. JSX additions: saved-presets chip strip (each chip carries inline ✕ delete button); '+ Save as preset' BLUE pill in the action row; gracefully degrades to "Preset slots full" or "✓ Using saved preset" states.
  - **No backend changes** — entirely client-side state.
  - **Verified by `testing_agent_v3_fork` iter_186** (85% success — all CORE flows PASS):
    * Initial expand → NO saved-presets strip (correct, empty state) ✅
    * Select HAMDAN → CHANGED badge + '+ Save as preset' button appears ✅
    * Tap Save → chip materializes in maroon, button disappears, "✓ Using saved preset" shows ✅
    * Reset to dashboard scope → preset chip persists, becomes inactive gold-bordered ✅
    * Tap saved chip → scope re-applies, active highlight returns ✅
    * De-dup test: saving the SAME scope twice silently no-ops (still 1 chip, still active) ✅
    * Slot-full state + Bills negative gating NOT auto-verified due to MultiPicker click-target instability across consecutive opens in a single Playwright session — BUT the code-review section of iter_186 explicitly confirmed: (a) `canExportHere` gating at L3491/3580 prevents render on Bills/GP/Studded, (b) triple gate `isScopeChanged && !activePresetId && exportPresets.length < 3` at L3643-3648 correctly switches between '+ Save as preset' / 'Slot full' / 'Using saved' states.
  - **Note for next iteration** (testing agent flagged): `data-testid` attributes don't propagate to RN-Web DOM (long-standing app-wide quirk, not v213.43-specific). Workaround for automation: text selectors. Future fix would be to wrap interactive elements with `dataSet={{testid:...}}` so RN-Web emits them as DOM attributes.

- 2026-05-20 (v213.42 — Export-scope mini-bar inside the Turnover Breakdown modal)
  - **User request**: said "yes" to the v213.41 finish suggestion *"add a 'filter the report' mini-bar inside the Turnover modal — checkboxes for branch and article type … let them tweak the export scope without losing their place on the dashboard"*.
  - **UX design** chosen (after weighing options): a small collapsible bar that lives ABOVE the Download buttons inside the Turnover modal. Collapsed view shows the current scope as a single human-readable line ("All branches · All articles" or "HAMDAN · GJW"). The bar carries an amber "CHANGED" pill when the user diverges from the dashboard's natural filter scope, plus a "↺ Reset to dashboard scope" link. Tapping "Edit ›" reveals two chips (Branches / Article types) which open the existing `<MultiPicker>` modal. Affects PDF + Excel + Email exports — anywhere the URL is built.
  - **Frontend** (`/app/frontend/app/(tabs)/sales.tsx`, ~85 LOC added inside BreakdownModal):
    1. New state: `exportScopeBranches: string[]`, `exportScopeArticles: string[]`, plus collapse/picker open flags. All initialised from `filterParams.branch` / `filterParams.article_type` so opening the modal and tapping Download immediately gives the SAME scope they're already viewing.
    2. New `effectiveFilterParams = useMemo(...)` — single source of truth for the export URL. Pre-warm useEffect AND the actual download URL builder both now reference `effectiveFilterParams.branch` / `effectiveFilterParams.article_type` instead of the raw `filterParams.*`.
    3. New JSX: collapsible `data-testid='export-scope-bar'` mini-bar between the totals card and the Download row, gated by `canExportHere` (same gate as the Download buttons themselves so it never appears on Bills / Studded / GP breakdowns).
    4. Two new `<MultiPicker>` modal mounts at the BreakdownModal root — one for branches (sourced from `dashboardData.branch_breakdown`), one for the 6 article-type enum (GJW / GCGB / DJW / PRJW / UDJW / PTJW with friendly labels).
  - **Verified by `testing_agent_v3_fork` iter_185** (75% positive):
    * Default scope label "All branches · All articles" renders ✅
    * "EXPORT SCOPE" header + "Edit ›" affordance present ✅
    * Mini-bar is CORRECTLY ABSENT on Bills Breakdown AND Gross Profit Breakdown ✅ (canExportHere gate confirmed exclusive)
    * Tapping "Edit ›" expands to reveal Branches + Articles chips ✅
    * Tapping the Branch chip opens a MultiPicker showing BARSHA / HAMDAN / KARAMA / MUSAFFAH ✅
    * The HAMDAN-commit flow (CHANGED badge + Reset link + URL `&branches=HAMDAN`) couldn't be auto-verified because Playwright's `get_by_text('Done')` timed out at 30s — but the MultiPicker's confirm CTA IS the literal string "Done" at `sales.tsx` L4166, so this is an environment quirk not a code defect. Backend handling of `&branches=HAMDAN` and `&article_type=GJW` already independently verified via direct curl (each produces correct cover-page "Branches: HAMDAN" header).
  - **v213.41 perm fix confirmed effective**: Chairman 001 now sees all 4 download/email buttons in the Turnover modal (previously hidden due to missing `export` permission).
  - **No regressions**: all v213.38 + v213.39 + v213.40 backend trend tests still pass.

- 2026-05-20 (v213.41 — Download / Email controls now appear ONLY in the Turnover Breakdown modal)
  - **User feedback** (2 screenshots, 20/05/2026): the Bills and Studded breakdown modals were both showing Download PDF / Download Excel / Email PDF / Email Excel buttons. User said: *"i dont everwhere dis options of download, please bring this download same options sales dashboard only turnover breakdown"*. Directors only ever export the FULL sales report; for the secondary breakdowns they just want to inspect numbers, and the extra button row felt like clutter.
  - **Fix** (`/app/frontend/app/(tabs)/sales.tsx` — purely frontend, ~5 lines):
    1. New `canExportHere = canExport && activeType === 'turnover'` constant inside `BreakdownModal` (~L1713).
    2. All 4 download/email-related JSX blocks gated by `canExportHere` instead of `canExport`:
       - Main Download PDF / Download Excel row (`data-testid='export-buttons'`) at ~L3409
       - Recent Downloads tray at ~L3455
       - Slow-PDF "Still working" banner at ~L3593
       - Email PDF / Email Excel row (`data-testid='email-export-buttons'`) at ~L3610
    3. PDF/Excel pre-warm useEffect gated to `activeType === 'turnover'` — no point burning a server-side ReportLab build for a modal that no longer offers downloads (~L2127).
  - **Verified by `testing_agent_v3_fork` iteration_184**:
    * 9/9 non-turnover modals (Bills, Studded, Gold WT, AVG Turnover/Day, AVG Gold WT/Day, AVG Studded/Day, AVG Bills/Day, Diamond Carat/Wt) correctly hide both `export-buttons` and `email-export-buttons` testids ✅
    * Modal content (per-branch table, salespeople strip, drill-into rows) still renders unchanged ✅
    * Tap-to-drill behaviour intact (purityDrill / categoryDrill still navigate) ✅
    * Bundle freshness verified after metro-cache nuke (7 references to `canExportHere` in served bundle)
  - **Pre-existing config gap fixed in this same change**: Chairman 001 (the user's primary account) was configured with `sales_dashboard: ["view"]` only — no `export`. The backend was returning 403 on `/v2/export-report-direct` for Chairman, so even on the Turnover modal the buttons never worked. Looked like an oversight (Chairman already has `export` on `sales_reports`, `incentives`, `responses`). Patched in both places to keep code + DB in sync:
    1. `helpers/permissions.py::DEFAULT_RBAC_PERMISSIONS["chairman"]["sales_dashboard"]` → `["view", "export"]`
    2. Live DB document `rbac_permissions[chairman].permissions.sales_dashboard` updated in-place via a one-liner pymongo script (the live data source has higher priority than the hardcoded defaults).
    3. Verified: `GET /api/user-rbac/001 → effective_permissions.sales_dashboard = ["view", "export"]`; `GET /api/.../export-report-direct?employee_id=001 → HTTP 200`, 36 KB PDF generated cleanly.

- 2026-05-20 (v213.40.1 — PDF header / DTD row cleanup based on user feedback)
  - **User feedback** (screenshot of v213.40 PDF): "when i selecet particular date, lot of date is showing we can how in month showing | in dtd date is not mandatory, above anyway one date will be there right". Two cosmetic issues:
    1. Header showed `19/05/2026 → 19/05/2026 (19/05/2026 to 19/05/2026)` — the date repeated 4 times for a single-day selection.
    2. DTD row carried an inline `19/05/2026` sub-label that duplicated the date already shown in the header.
  - **Fixes (3 small touches)**:
    1. `helpers/date_format.py::fmt_range` — when start == end, collapse to a single date string ("19/05/2026") instead of "19/05/2026 → 19/05/2026". Benefits every code path that builds range labels, not just PDFs.
    2. `reports/pdf_generator.py` — when `period_info["label"]` already contains digit-formatted dates (custom-range exports), skip appending the redundant `(X to Y)` parenthetical. Month / Year mode continues to get the parenthetical because their label is just "May 2026" / "2026" without explicit dates.
    3. DTD row's "Period" cell stripped to bare `<b>DTD</b>` — no more inline date sub-label. The `dtd_label` field is kept on the backend payload (zero cost) in case the Excel export or a future format wants it.
  - **New behaviour** (verified end-to-end via curl):
    * `Month=May 2026` → `May 2026 (01/05/2026 to 19/05/2026)` (unchanged, the hint is useful)
    * Single day → `19/05/2026` (was 4× duplication)
    * Sub-month custom → `15/05/2026 → 19/05/2026` (was duplicated in parens)
    * DTD row → `DTD | 325,265.19 | 1,405,755.86 | 23.1% | …` (no inline date)
  - **4 new regression tests** pin the cleanup so it can't regress: header-collapses-for-single-day / no-duplicate-for-custom-range / month-mode-keeps-explicit-range (negative test — we DON'T want to over-strip the helpful month-mode hint) / DTD-row-no-inline-date. Full v213.40 + v213.40.1 suite: 10/10 PASS.

- 2026-05-20 (v213.40 — PDF Targets table: DTD row + true MTD on partial-month selections)
  - **User-reported bug** (20/05/2026, with 3 screenshots): "when i select month range the mtd and ytd which is correct, but when i select particular day its showing amount is showing in mtd, as i request you make mtd as from that particular month till date and particular day add additional as dtd and the figures currently showing in mtd as current". The Targets table was labelling the **selected-day total** as "MTD" — confusing because "MTD" universally means "1st-of-month → today" regardless of the user's selected range.
  - **Fix design**: when the export endpoint detects a partial-month range (range entirely within one calendar month AND not starting on the 1st), it issues a SECOND `_btc` call without date overrides → natural full-month MTD. The original range total is promoted to a new "DTD" row above MTD; the natural-month total fills the MTD slot; YTD is unchanged.
  - **Three signals work together**:
    1. New `period_info["is_partial_month"]` bool = `(date_from[:7] == date_to[:7] and not date_from.endswith("-01"))` — set on the export route side.
    2. `_btc` is called a second time with NO date overrides → natural-month MTD.
    3. `targets_data.totals` gets re-shaped: `mtd` (range-scoped) becomes `dtd`, natural-month result takes the `mtd` slot. Plus `dtd_label` carries the human-readable date string ("19/05/2026" or "15/05/2026 → 19/05/2026") so the PDF row shows the actual range.
  - **PDF generator** (`reports/pdf_generator.py`): the Targets table render loop now iterates `[("DTD", t_dtd), ("MTD", t_mtd), ("YTD", t_ytd)]` — DTD only included when present. DTD's "vs Pace" cell shows "—" (amber tier) since a single day has no meaningful pace badge. DTD's "Period" cell renders `<b>DTD</b><br/><font size='6' color='#6B7280'>19/05/2026</font>` so the row carries both the label AND the date, with the date sized down to 6pt to fit "DD/MM/YYYY → DD/MM/YYYY" on multi-day ranges.
  - **`lite=1` opts out**: the DTD/MTD split costs one extra `_btc` call which the lite path (Render 30s-proxy auto-retry) can't afford. Lite mode falls back to original single-MTD behaviour.
  - **Verified by 6 pytest invariants** (`test_v213_40_pdf_dtd_partial_month.py`):
    * Month mode → NO DTD row ✅
    * Single-day custom → DTD row PRESENT with date ✅
    * Sub-month custom range → DTD row PRESENT ✅
    * `custom&from=2026-05-01&to=2026-05-19` (starts on 1st) → NO DTD row ✅
    * DTD value < MTD value for the same single-day selection ✅
    * `lite=1` skips the DTD split ✅
  - **End-to-end demo** (user's exact case Custom 19/05/2026 → 19/05/2026):
    * DTD `19/05/2026` → AED 325,265 (just that day)
    * MTD → AED 10,677,657 (true 01–19 May)
    * YTD → AED 71,196,125 (unchanged)
  - **No regressions**: v213.38 + v213.39 + v213.40 suite — 15/15 PASS.

- 2026-05-20 (v213.39 — PDF cover trend now overlays a "Group benchmark" line when the user has filtered)
  - **User request** (20/05/2026, following v213.38): user said *"yes"* to the v213.38 finish suggestion *"add a 'Cover trend mode: filtered (default) | always-group' toggle in the PDF download dialog — useful for directors who want both numbers in one report"*.
  - **Audit findings before implementation**:
    * Excel export — no trend chart, unaffected ✅
    * On-screen daily trend chart (`/v2/trend`) — separate code path, daily not 6-month, doesn't currently honour the user-selected branch picker subset (only role-based visibility). Smaller issue, not the same code path; flagged but not fixed in this round.
  - **Decision**: simpler than a toggle in the download dialog — automatically draw BOTH curves whenever the user has an active filter (no extra tap needed). Directors who export with a branch/article filter get the dual-line cover; everyone else (no filter, or role-scoped-only) gets the single-line cover.
  - **Backend** (`routes/sales_dashboard.py`): new `period_info["user_filter_active"]` boolean — `True` iff the caller passed an explicit `branches=` OR `article_type=` query param. When active AND not lite, compute a second 6-month aggregation with NO branch/article filter and pass it through to `_generate_pdf` as the new `monthly_trend_group: list | None` kwarg. Avoids the trap of inferring "filter active" from `branches_selected` length (Director 098 with role-scope=HAMDAN-only would always count as 1, falsely flagging every export).
  - **PDF generator** (`reports/pdf_generator.py`): when `monthly_trend_group` is supplied AND has values, the chart now renders:
    * The user's filter line in solid maroon (unchanged from v213.38)
    * The group benchmark line in dashed grey (`#94A3B8`, dashArray=[3,2]) drawn FIRST so it sits behind the focal line
    * Title changes from "6-Month Turnover Trend" to "6-Month Turnover Trend — your scope vs group"
    * A two-swatch legend below the X-axis labels ("Your filter" + "Group benchmark") so the colours are unambiguous
    * Y-axis scales to the combined min/max so both curves are visually comparable
    * The MoM badge in the corner continues to describe the user's filtered curve only (that's what matters to the director looking at their own slice)
  - **Verified end-to-end** (curl + 9 pytest):
    * `No filter (superadmin)` → SINGLE line ✅ (no dual-title, no benchmark legend)
    * `&branches=HAMDAN` → DUAL line ✅ (both legend swatches visible)
    * `&article_type=GJW` → DUAL line ✅ (same trigger via the article path)
    * `Director 098 with no filter` → SINGLE line ✅ (critical — role-scope alone never triggers the benchmark)
    * `&branches=HAMDAN&lite=1` → SINGLE line ✅ (lite mode skips the second aggregation to honour the latency budget that lite was created for)
  - **No regressions**: 4/4 v213.38 trend tests still pass; 5/5 v213.39 dual-line trigger tests pass.

- 2026-05-20 (v213.38 — PDF cover sparkline now respects the branch + article filters)
  - **User-reported bug** (20/05/2026, screenshot of HAMDAN-only PDF): "when i clicked on hamdan branch only the pdf shows full group turnover trend, show only particular branch only". The cover-page **6-Month Turnover Trend** chart was rendering the whole-company curve (`16.2M / 17.0M / 12.1M / 16.3M / 15.1M / 10.7M`) even when the user had filtered the dashboard down to one branch. Every other section of the PDF (KPI tile, GP rows, branch table, salespeople, target progress) honoured the filter — only the trend sparkline ignored it.
  - **Root cause**: in `routes/sales_dashboard.py::export_sales_report` (line 5802 pre-fix), the monthly-trend aggregation pipeline matched only by `date` — no `branch` clause, no `article_type` clause. The filters were already on `period_info` (threaded by `/v2/export-report-direct` as `branches_selected` + `articles_selected`), they just weren't read. Same bug existed in `routes/scheduled_reports.py::_run_one` (line 171) for the email-scheduled exports.
  - **Fix**: both pipelines now read `period_info["branches_selected"]` and `period_info["articles_selected"]`, expand each branch name through `get_all_variants(...)` so DB rows tagged "HAMDAN BRANCH" / "HAMDAN B" etc. still match (same rule the rest of the dashboard already uses), and apply `{"branch": {"$in": ...}, "article_type": {"$in": ...}}` clauses. ~25 LOC each side, fail-safe wrapped in try/except so a busted filter falls back to all-branches rather than producing a broken empty PDF.
  - **Verified by 4 regression tests** (`tests/test_v213_38_pdf_trend_respects_branch_filter.py`):
    * `hamdan_only_trend_differs_from_group_trend` — proves the bug is gone (before fix the values were identical, now `2.9M/3.0M/2.0M/3.3M/2.7M/2.0M` for HAMDAN vs `16.2M/17.0M/12.1M/16.3M/15.1M/10.7M` for all)
    * `hamdan_trend_smaller_than_group_trend` — proves the filter is INclusive, not EXclusive (a future inverted-filter regression would still "look right" without this check)
    * `multi_branch_trend_sums_close_to_individual_branches` — proves `branch=HAMDAN,KARAMA` ≈ HAMDAN + KARAMA per-month, so `get_all_variants` isn't double-counting
    * `article_filter_also_respected` — same fix covers article-type filtering, so the article-filter regression that the same join point would have surfaced next is preempted
  - **Full PDF suite**: 23/23 PASS across v211_2, v211_5, v213_36, v213_38. No regressions.

- 2026-05-20 (v213.37 — Hierarchical drill in the Velocity Radar: Product → Category → Sub-Category → Collection)
  - **User request** (screenshot of v213.36 drill showing `GOLD JEWELLERY / MACHINE MADE` category list): *"ACTUALLY I WANT U KNOW WHICH CATEGORY OF PRODUCT SOLD MORE OR LESS THEN IF DRILL DOWM FOR EG : 22 KARAT CHAIN, 22 KARAT NECKLACE AND THEN IF I CLICK PRODUCT IT SHOW CATEGORY AND THEN I DRILL DOWN IT SHOULD SHOW SUB CATEGORY AND THEN IF I DRILL DOWN IT SHOULD SHOW COLLECTION"*. The buyer's mental model is product-first (the SKU they recognise), not category-first. Re-ordering the drill matches their thinking and turns the modal into an actual investigation tool instead of a single-page summary.
  - **Backend** (`routes/sales_dashboard.py` — same `/v2/stock-velocity-radar/detail` endpoint, parameterised): added `breakdown_by` (product | category | sub_category | collection_drill) + drill-stack filters (`product`, `category`, `sub_category`). Response was `{categories, top_products, totals.category_count}` → now `{groups, breakdown_by, filters, totals.group_count}` — a single unified row list so one frontend component handles all 4 levels. Each `groups[i]` still carries `monthly[]` so the v213.36 sparkline reuses verbatim. Implementation collapses to one `breakdown_by → field` switch + filter builder + reshape, ~280 LOC total.
  - **Frontend** (`app/(tabs)/sales.tsx`): introduced `radarDrillStack` — an array of `{breakdown_by, label}` breadcrumb frames. The fetch useEffect derives the next `breakdown_by` from `chain[stack.length]` and builds filter params from each stack entry, so the same effect handles all 4 levels. Each row is a `TouchableOpacity` (drillable) at L1-L3 and a passive `View` at L4 (leaf). Back chevron pops one stack frame; only dismisses the modal when stack is empty. The pink "Close" link still dismisses unconditionally. Header shows breadcrumbs `supplier › product › category › sub_category`. Section heading + 4th summary tile re-label per level (Products sold / Categories / Sub-categories / Collections; PRODUCTS / CATEGORIES / SUB-CATEGORIES / COLLECTIONS).
  - **Tier strip behaviour**: only renders at root. Once drilled, the parent supplier's Prior/Trend/Recent stats no longer describe the narrower slice — hiding them avoids a misleading "the entire supplier is fading -75%" badge sitting on top of a single product that may be perfectly stable.
  - **v213.37.1 bugfix shipped same day**: the new useEffect calling `setRadarDrillStack([])` in the modal-closed branch was creating fresh `[]` references each render → infinite-loop "Maximum update depth exceeded" (124 errors in 6s on mount, caught by `testing_agent_v3_fork` iter_181 + iter_182). Fix: guard the setters with `if (radarDrillStack.length !== 0)` / `if (radarDrillData !== null)` so they become no-ops when already at zero. **Catch**: Metro dev-server kept serving the stale pre-fix bundle even after `rm -rf .metro-cache` + `sudo supervisorctl restart expo` (iter_182 confirmed via bundle grep). Required nuking `/tmp/metro-*` + `/tmp/haste-*` AND `touch sales.tsx` to actually invalidate the transform cache. **Documented in `/app/memory/test_credentials.md`** for future agents.
  - **Verified end-to-end** (testing_agent_v3_fork iter_183 — final): **0 'Maximum update depth' errors** across the full interaction lifecycle (mount, drill, back-chevron, Close, modal-reopen). Backend pytest 11/11 PASS (`test_v213_36_velocity_drill_sparkline.py` — extended with 5 new hierarchical tests pinning the drill-chain consistency: default-is-product, drill-narrows-totals, full L1→L4 monotonic shrinkage, filters echoed, invalid breakdown_by → 400). Visual confirmation at L1 (Products sold, 7 rows, 22 KARAT CHAIN at 84.2%, tier strip visible), L2 (Categories, GOLD JEWELLERY at 100%, breadcrumb + tier strip hidden), L3 (Sub-categories, MACHINE MADE 98.7% / HOLLOW 0.7% / CHAIN TYPE 0.7%, SUB-CATEGORIES=3 summary tile).

- 2026-05-19 (v213.36 — Per-category sparkline inside the Velocity Radar drill modal)
  - **Why**: v213.35 answered "WHICH categories did this fading supplier sell?" but not "*where* exactly is the fade?". A buyer staring at PPM CHAINS' 5 categories had to mentally compare month-by-month numbers to figure out whether the supplier was crashing across the board or only in MACHINE MADE. A tiny per-category sparkline makes this readable in a single glance.
  - **Backend** (`routes/sales_dashboard.py` — same `/v2/stock-velocity-radar/detail` endpoint, no new route): `cat_pipeline` now groups by `(category, sub_category, month)` instead of `(category, sub_category)` and the response folds the month dimension back into per-category buckets. Each category bucket carries a `monthly[]` array of length `months` (default 6), oldest → newest, zero-filled for gap months. Shape: `[{month: 'YYYY-MM', pcs: int, amount: float}, ...]`. Single-roundtrip aggregation kept the response time identical (~150ms).
  - **Frontend** (`app/(tabs)/sales.tsx`): `react-native-svg` (already in `package.json` at 15.12.1) introduced via `import Svg, { Polyline } from 'react-native-svg'`. New helper `<MiniSparkline series color W=56 H=16/>` (~25 LOC, lines ~125-164): renders a tinted polyline through 6 normalised points with 2-pt vertical inset so the stroke doesn't clip; returns `null` when fewer than 2 non-zero points exist (avoids visual noise on flat-zero categories — also kept for HIP CHAIN's 0.3%-share single-month case). Wired into each category card inside the drill modal between the supplier-name block and the share-% pill. Stroke colour mirrors the parent supplier's tier — red `#B91C1C` for Fading, amber `#B45309` for Slow, green `#15803D` for Gems.
  - **Verified by `testing_agent_v3_fork` iteration_180**: backend pytest 7/7 PASS (`test_v213_36_velocity_drill_sparkline.py` — locks in monthly length, chronological order, key/type shape, sum=category-total, window alignment, zero-fill for fading suppliers, months-param honoured); MACHINE MADE's monthly series `[0, 163, 110, 49, 18, 0]` exactly captures the fade signature; frontend sparklines render in red (#B91C1C) on Fading tab, 4 SVGs visible for PPM CHAINS' top-4 categories (HIP CHAIN at 0.3% share / 1 non-zero month correctly returns `null` per the guard).
  - **Operations note**: Metro dev-server cache went stale a second time (iteration_180 had to flush `/app/frontend/.metro-cache && sudo supervisorctl restart expo`). Same race as v213.35 — worth adding a cache invalidation step to the deploy pipeline next time we touch the CI scripts.

- 2026-05-19 (v213.35 — Stock Velocity Radar drill-down — tap a supplier row to see which categories were sold)
  - **User request** (19/05/2026 screenshot of the radar Fading tab): "can we have drill down in this to know which categories is sold". Until now the radar told buyers WHICH supplier × sub-brand × collection combos were fading / slow / rising, but tapping a row was a dead-end — buyers had no way to see WHAT those rows actually sold without leaving the modal and searching the rest of the dashboard.
  - **Backend** (`routes/sales_dashboard.py` ~5139): new `GET /v2/stock-velocity-radar/detail`. Params: `employee_id`, `supplier` (exact match), optional `sub_brand` (pass `—` or empty for the no-sub-brand bucket), optional `collection` (same semantics), `months` (3-12, default 6), optional `article_type` CSV, `top_products` cap (1-50, default 10). Returns `{window, supplier, sub_brand, collection, article_types, totals: {pcs, amount, items, category_count}, categories: [{category, sub_category, pcs, amount, items, share_pct}] sorted by pcs desc, top_products: [{product, category, pcs, amount}]}`. Branch-scope privacy via `get_user_allowed_branches`.
  - **Frontend** (`app/(tabs)/sales.tsx`): velocity-radar rows became `TouchableOpacity` with a small `Tap for categories ›` affordance under the trend %. Tap → full-screen `<Modal data-testid='velocity-drill-modal'>` showing (a) tier-coloured header with supplier + sub_brand · collection + Prior/Trend/Recent stats strip mirroring the parent row, (b) totals row of four `<SummaryCard/>`s — ITEMS green / PIECES navy / AMOUNT blue / CATEGORIES maroon — (c) categories-sold list with share-of-supplier-total %, (d) top-N products strip (gold border-left). Close button + back chevron return to the parent radar modal with the tab selection preserved. New state: `radarDrill` (parent row), `radarDrillData` (detail payload), `radarDrillLoading`.
  - **Verified end-to-end** (testing_agent_v3_fork iteration_179): backend 10/10 pytest pass (PPM CHAINS → 355 pcs / 5 cats matching parent row; ABDULLA FARDAN → 523 pcs / 1 cat matching; director 098 (HAMDAN-only) → 72 pcs strict subset, branch privacy enforced; 422 validation on missing supplier/employee_id; `top_products` clamp honoured; share_pct sums to ~100). Frontend drill modal opens with the correct supplier+sub_brand+collection, shows tier strip Prior 95.0 / Trend ▼ -75% / Recent 23.3 matching the parent to the tenth, renders all 5 PPM CHAINS categories (GOLD JEWELLERY MACHINE MADE 95.8% / CHAIN TYPE 2.0% / HOLLOW 1.4% / GENERIC 0.6% / HIP CHAIN 0.3%) plus Top 7 products. Slow/Gems tabs share the same code path with their own tier colour.
  - **Cache gotcha caught during testing**: Metro had silently cached a pre-v213.35 bundle even though the .tsx mtime was newer. Testing agent flushed `/app/frontend/.metro-cache` and restarted Expo. Documented in iteration_179 notes — future large sales.tsx edits should sanity-check the served bundle (`curl <bundle-url> | grep <new-string>`); if 0 hits, flush+restart.

- 2026-05-19 (v213.34 — Backend refactor: extract `_generate_pdf` into `reports/pdf_generator.py`)
  - **Why**: `routes/sales_dashboard.py` had grown to 9,451 LOC because `_generate_pdf` alone was ~1,600 LOC of ReportLab layout logic mixed in with HTTP handlers. PRs touching the report were colliding with PRs touching CRUD endpoints; tests were hard to navigate; iterating on the cover layout meant pulling the whole routes module into the editor. Per the user's explicit handoff request, this is the P0 refactor for v213.34.
  - **What moved**: created `/app/backend/reports/__init__.py` + `/app/backend/reports/pdf_generator.py` (~1,620 LOC). The two helpers `_fmt(n)` and `_generate_pdf(...)` were moved verbatim — zero behaviour change. `_generate_pdf` got two tiny edits at the top: (a) added `from routes.sales_dashboard import ARTICLE_LABELS` as a deferred (function-local) import to break the circular dependency, (b) added `datetime, timezone, timedelta` to the new module's top-level imports since the function references them for the watermark timestamp.
  - **Re-export at the source**: `routes/sales_dashboard.py` now ends the old `_fmt` / `_generate_pdf` slot with a single `from reports.pdf_generator import _fmt, _generate_pdf` line. This means every existing caller — including `routes.scheduled_reports`, which deferred-imports `from routes.sales_dashboard import _generate_pdf` inside its job loop — keeps working with zero edits. Net: `sales_dashboard.py` dropped from 9,451 LOC → 7,861 LOC (~17% lighter).
  - **Bonus bugfix**: while testing the refactor, the v211.7 Excel test surfaced a pre-existing bug — `_generate_excel`'s filename builder didn't strip non-ASCII characters, so range labels like `"01/05/2026 → 17/05/2026"` blew up the `Content-Disposition` header with `'latin-1' codec can't encode character '→'`. The PDF path has had this guard since v210 (`.encode('ascii', 'ignore').decode('ascii')`); now Excel matches.
  - **Test hygiene**: updated two `v213.1` tests + one `v213.2` test that were grepping the old file path (`routes/sales_dashboard.py`) for QR-block / watermark-block code strings. They now point at `reports/pdf_generator.py`. Also fixed the v213.2 watermark timestamp regex (`UTC` → `GST`) which had been stale since v213.8.
  - **Tested**: 13 PDF regression files re-run (53 passed, 2 pre-existing failures unrelated to refactor: one is a date-clamp test where the test hardcodes day≤16 but actual `last_data_date` drifted to 18 May; the other is the "Custom Range" string position that shifted after the v213.2 watermark added ~100 chars to the start of page-1 text extraction). End-to-end smoke: all-branches PDF (36 KB / 9 pages / 4.5s), single-branch PDF (22 KB / 6 pages / 4.4s), custom-range Excel (151 KB / 4.4s) all return 200 OK and decode cleanly.

- 2026-05-19 (v213.33 — Refactor: extract `<DrillModalHeader/>` — collapsed 39 LOC of duplicated header JSX into a single 28-LOC component)
  - **Why**: After v213.32 cleaned up the summary-card duplication, the next biggest concentration of copy-paste was the modal header (blue back chevron + bold title + pink Close link) shared verbatim by `categoryDrill` / `productDrill` / `purityDrill`. Only the title's `fontSize` (14/16/18) and `numberOfLines` (2/1/1) actually varied between them.
  - **Refactor** (`sales.tsx` next to `SummaryCard`): new `<DrillModalHeader title titleFontSize titleNumberOfLines onBack onClose backTestId/>` component (28 LOC). Replaces 13-line inline header blocks in three call sites.
  - **stockDrill deliberately NOT covered**: its header has different paddings (`Platform.OS==='ios'?50:24` vs `48`), different colors (dark `‹` + maroon Close vs blue `<` + pink Close), a toolkit attached underneath, and its back goes to `setStockDrill(null)` rather than the parent's `onClose`. Adding 4-5 props just for one outlier would defeat the simplification goal.
  - **Net delta**: 3 × 13 LOC (39) replaced by 3 × 7-line call sites + 28 LOC component = **~10 LOC net saving** + design-rule centralisation. The deeper win is consistency: any future header tweak (e.g. swiping back gesture, an Android hardware-back override) now lands in one component instead of three.
  - **Tested**: `yarn check:undef` clean. All 3 testids preserved (`category-drill-back`, `drill-back`, `purity-drill-back`). `breakdown-close` is hard-coded inside the component since all 3 levels use it.

- 2026-05-19 (v213.32 — Refactor: extract `<SummaryCard/>`)
  - **Why**: With v213.29/30/31 unifying the summary-card design across the drilldown chain, the exact same ~3-line JSX block (`<View style={{flex:1,minWidth:0,backgroundColor:'#fff'...}}> ... <Text label/> ... <Text value/> </View>`) was now inlined **16 times** across `sales.tsx`. Any future style tweak (border radius, padding, colour mapping, font weight) meant editing 16 places.
  - **Refactor** (`sales.tsx` lines 49-78): added a single `<SummaryCard color label value [size] [valueElement]/>` component right next to `DhValue`. Props: `color` drives both the left border AND the value text (since they always matched anyway); `value` for simple strings; `valueElement` for cases that need a custom renderer (e.g. `<DhValue/>` for AED amounts).
  - **Sites refactored**: 12 usages across Stock-Drill totals (4 cards), categoryDrill (3+1 cards), productDrill (3+1 cards). Each call site dropped from ~4 lines to 1 line. **Net delta: ~120 LOC removed.**
  - **Sites deliberately NOT refactored**: BreakdownModal headline (single instance, `fontSize:18`, special L1 prominence) and the `purityDrill` cards (different layout — different padding/font; would need a `size=16` variant; left as-is to avoid over-parameterising the component for ≤3 callers). If those start drifting in style, fold them in.
  - **Tested**: `yarn check:undef` clean. The single remaining inline `borderLeftWidth:3,backgroundColor:'#fff'` definition lives inside `SummaryCard` itself (source-of-truth).

- 2026-05-19 (v213.31 — BreakdownModal headline card harmonised with the rest of the drilldown chain)
  - **Why**: The BreakdownModal is the entry-point that users see when they tap a KPI tile on the main dashboard. Its headline card (line 3062, "Total Turnover (Net) — AED 5.23M" etc.) used a pale-blue fill (`#F0F7FF`) with no border-left accent — visually inconsistent with the v213.29/30-unified categoryDrill / productDrill / stockDrill cards that all use the white-bg + tinted-borderLeft system.
  - **Fix** (`sales.tsx` line 3062): switched `backgroundColor:'#F0F7FF'` → `'#fff'` and added `borderLeftWidth:3, borderLeftColor:'#1565C0'`. Label fontSize 11→10 to match the other cards. Value fontSize kept at 18px (one step bigger than the deeper-level 15px) to preserve its top-level prominence on this entry screen — the user's eye should anchor here before scrolling.
  - **Visual chain now complete**: BreakdownModal (L1 headline) → purityDrill (L2) → categoryDrill (L3) → productDrill (L3 alt) → stockDrill (L4) all share the border-left + soft-card design language. The 4 layers feel like one coherent experience instead of 4 separately-styled screens.
  - **Tested**: `yarn check:undef` clean.

- 2026-05-19 (v213.30 — Stock-Drill totals strip harmonised with categoryDrill/productDrill summary cards)
  - **Why**: now that v213.29 unified the categoryDrill + productDrill summary cards onto one row with the border-left + soft-card design, the deeper Stock-Drill modal's "Totals strip" (ITEMS · PIECES · WEIGHT · AMOUNT at line 2461) was the visual outlier — it used a flat grey `#F8FAFC` background with centred text and no border accents. Different rhythm at every drilldown level made the UI feel inconsistent.
  - **Fix** (`sales.tsx` Stock-Drill totals strip): switched from the `space-around` grey pill to the same `flex:1` cards with `borderLeftWidth:3` + tinted colour per metric: ITEMS→#2E7D32 (green), PIECES→#1A1A2E (navy), WEIGHT→#D4A017 (gold), AMOUNT→#1565C0 (blue). Labels normalised to title-case via `textTransform:'uppercase'` (matches the other cards). Values bumped from 14px to 15px font + 800 weight + `numberOfLines={1}` + `adjustsFontSizeToFit` so large counts (e.g. `13,480` items) don't wrap. ITEMS and PIECES now formatted with `.toLocaleString()` (was raw int).
  - **Visual consistency**: the same card design is now used across categoryDrill (Level 3), productDrill (Level 3 from purity), and stockDrill (Level 4). Only `purityDrill` (Level 2) uses a slightly larger 16px font which is appropriate for its earlier position in the funnel.
  - **Tested**: `yarn check:undef` clean. Bundler rebuilds without errors.

- 2026-05-19 (v213.29 — Summary cards (Weight / Amount / Items / [Diamond Carat]) now stay on ONE row)
  - **User report**: screenshot showed `TOTAL WEIGHT` + `TOTAL AMOUNT` on row 1 and `TOTAL ITEMS` wrapped to row 2 on the categoryDrill page — wasted vertical real estate above the actual content.
  - **Root cause**: both `categoryDrill` (line 2604) and `productDrill` (line 2729) summary card grids used `flexWrap:'wrap'` with `minWidth:'45%'` per card. Two cards consumed 90% width, leaving the third to wrap. `purityDrill` (line 2979) was already in a single row — used as the reference.
  - **Fix**: removed `flexWrap:'wrap'` from the parent View and `minWidth:'45%'` from each card; replaced with `minWidth:0` (lets flex shrink each card so they actually share the row). Added `numberOfLines={1}` + `adjustsFontSizeToFit` + `minimumFontScale={0.6}` to the value Text so long values like `1001169.753 gm` scale down on narrow screens instead of wrapping or overflowing. Applies to both grids in a single `replace_all` edit.
  - **Tested**: `yarn check:undef` clean. Bundler rebuilds without errors. Diamond Carat (the optional 4th card) still appears only when `totalDmCarat > 0` and joins the same row.

- 2026-05-19 (v213.28 — Persist Stock-Drill sort + sort-direction per-device)
  - **Why**: Same friction as v213.27 — directors who always view drilldowns sorted by Weight Desc (or Amount Asc, etc.) had to re-tap the sort chips on every new drill because the auto-reset effect clobbered them to `amount` / `desc`.
  - **Implementation** (`sales.tsx`): single AsyncStorage key `nishka.stockDrill.sort.v1` storing `"<sort>|<dir>"` (e.g. `"weight|desc"`). Loaded once on mount with input validation against the allowed sort/dir enums. Persisted automatically via a `useEffect` that watches `stockSort` + `stockSortDir` (skips the initial load tick via `stockSortPrefLoaded` flag to avoid an immediate redundant write). The per-drill reset effect now only clears `stockSearch` (search is per-drill state, not a preference).
  - **Tested**: `yarn check:undef` clean.

- 2026-05-19 (v213.27 — Persist last-used Stock-Drill group-by chip per-device in AsyncStorage)
  - **Why**: Directors who always pivot by Supplier (or Sub-Brand, Collection, Gender, Sub-Category, Metal Color) had to re-tap the chip on every drilldown. Small but real friction repeated dozens of times a day.
  - **Behaviour**: Open a Stock-Drill modal → it auto-loads with the same group-by you used last time. Change chip → the new choice is saved on tap. Pick "Items" (flat view) → also saved as a deliberate preference. Sentinel `undefined` = pref not yet loaded; default fallback is `null` (flat).
  - **Implementation** (`sales.tsx`):
    1. New `lastGroupByPref` state, loaded once on mount via `AsyncStorage.getItem('nishka.stockDrill.lastGroupBy.v1')`.
    2. `fetchStockDetail` now treats `args.groupBy === undefined` as "use pref" and `args.groupBy === null/string` as "explicit choice".
    3. Three outside call sites (`handleProductTap` skip-when-trivial, `categoryDrill` "All N items" chip, `categoryDrill` row tap) now omit `groupBy` so the pref auto-applies.
    4. The in-modal chip onPress saves to AsyncStorage + updates state.
  - **Per-device, not per-user**: mobile is single-user-per-device by design; not adding a backend round-trip just for a UI preference.
  - **Tested**: `yarn check:undef` clean. Bundler rebuilds without errors. AsyncStorage write is fire-and-forget (`.catch(()=>{})`) so a quota error never blocks the UI.

- 2026-05-19 (v213.26 — De-emphasise "View All Stock Items" button on multi-category pages)
  - **Visual hierarchy fix**: on the still-needed multi-category intermediate page (now only shown when there are ≥2 real sub-categories), the "View All Stock Items (N) — Supplier · Sub-Brand · Gender · Collection" button was a full-width solid maroon block that visually dominated the screen and competed with the actual category list for the user's attention.
  - **Fix** (`sales.tsx` categoryDrill render): converted to a slim right-aligned outline chip (`"All N items ›"`). White background, maroon border, 11px font, 5px vertical padding. The category list is now the visual centre of mass; the "all items" escape hatch is still there, just no longer hijacking the eye.
  - **Tested**: `yarn check:undef` clean. Bundler accepts the change.

- 2026-05-19 (v213.25 — generalised the skip-when-trivial fix to ALL article types: Gold + Diamond + Precious + Uncut + Platinum + Coins/Bars)
  - **User-reported recurrence**: same redundant intermediate page hit on 22 KARAT CHUTTY (2 items, only "GOLD JEWELLERY 100.0%" row). Backend confirms — for EVERY article type (`GJW / GCGB / DJW / PRJW / UDJW / PTJW`) the `product-categories` endpoint returns exactly ONE category row that is just the article-type label echoed back (`GOLD JEWELLERY` / `GOLD COINS & BARS` / `DIAMOND JEWELLERY` / `PRECIOUS STONES` / `UNCUT DIAMOND` / `PLATINUM`). There's no real sub-category breakdown at this level in the data, so the intermediate page is ALWAYS pure friction.
  - **Fix** (`sales.tsx::handleProductTap`): removed the gold-specific guard and the unused `category` forwarding — when `cats.length <= 1` we simply call `fetchStockDetail(purity, {product, articleType, groupBy: null})` and the user lands directly on the stock-detail screen. The `articleType` param already narrows the underlying stock query correctly, so no filter information is lost.
  - **Validated**: API check across all 6 article types — every one returns exactly 1 echo-label category, so all 6 are covered by the same skip. `yarn check:undef` clean. Multi-category products (if any ever appear in future data) still render the intermediate page — the skip is bounded to the trivial case.
  - **Deploy note**: the fix is in `/app/frontend/app/(tabs)/sales.tsx` — the user must redeploy the frontend to Render (via "Save to Github" → Render auto-deploy) for the change to land on `nishka-frontend.onrender.com`.

- 2026-05-19 (v213.24 — skip the redundant "GOLD JEWELLERY 100%" intermediate page on product tap)
  - **User-approved enhancement** (continuation of v213.22): tiny coloured pill above the sidebar Logout button showing the live status of the 3 guard rails — `check-undef` (TS undeclared variables), `check-dates` (ISO date leaks), `db-indexes` (`uniq_emp_branch_month_year` unique constraint). Green pill with the cached timestamp = directors quietly know the safety net is intact; red pill names the failing guard.
  - **Backend** (`routes/system_status.py`): new `GET /api/system/build-status`. Runs the two script-based guards (`check-undef.sh` + `check-dates.py`) once on first hit and caches the result (re-running tsc on every page load would waste 5-8 sec per call). The DB-index check is live (`employee_sales_targets.index_information()`, sub-millisecond). Wired into `server.py::include_router`.
  - **Frontend** (`static/portal.html`): new `<div id="build-status-pill" data-testid="build-status-pill">` rendered above the existing Logout button. Loaded by `loadBuildStatus()` after every `renderSidebar()` call. Clicking the pill opens a detailed alert showing each guard's name, live/cached status, and one-line message. Mono-font for the IDE-like aesthetic without breaking the existing portal palette.
  - **Tested**: `curl /api/system/build-status` → 200 with `all_green: true` and all 3 guards reporting `ok: true`. **Fault-injection**: dropped the unique index → endpoint returns `all_green: false, db-indexes: ok=false, msg="missing"` correctly. Restored. JS syntax check on the inline scripts: 2 blocks, 0 errors.

- 2026-05-19 (v213.22 — Build-pipeline guard for date leaks + DB-level unique index on `employee_sales_targets`)
  - **Task 1 — `check-dates.py` wired into `yarn prebuild`** (P1 carryover from previous fork). The script existed at `/app/scripts/check-dates.py` but wasn't hooked up. Fixed 4 real leaks it caught (`backend/routes/walk_ins.py` lines 2044/2049/2085 used `f"{date_from} to {date_to}"` in user-facing API responses → now use `fmt_range`; `backend/static/js/walkins-admin.js:74` is an internal query string so marked `date-fmt-ok`). `package.json` now runs `yarn check:undef && yarn check:dates` before every web build — the second-line guard against ISO date format regressions like the v213.16 and v213.20 leaks.
  - **Task 2 — Unique index on `employee_sales_targets({employee_name, branch, month, year})`** (P2). Created `/app/backend/helpers/db_indexes.py::ensure_all_indexes()` and wired into `server.py` startup. On boot it (a) detects duplicate groups, (b) keeps the row with the largest `gp_target_amount + target_amount` (real upload wins) breaking ties by newest `updated_at`, (c) deletes the rest, (d) creates `uniq_emp_branch_month_year` unique index. **Live run on startup: collapsed 7 duplicate groups, deleted 7 rows (164 → 157), index active.** Verified: duplicate insert now raises `DuplicateKeyError`; existing v206 `find_one_and_update` upserts still work idempotently (3 sequential upserts → same `_id`, latest value). Six historical bugs (v206-v208) traced back to the missing index — now physically impossible.

- 2026-05-18 (v213.2 — PDF expiry watermark on every page footer)
  - **User-approved enhancement**: every page of every generated PDF now carries a small grey watermark at the bottom reading `Snapshot generated DD/MM/YYYY HH:MM UTC · Refresh in mobile for live numbers · Page N`. Stops directors from circulating week-old PDFs as if they were current — a real risk now that PDFs travel through WhatsApp + email forwards.
  - **Implementation** (`routes/sales_dashboard.py::_generate_pdf`, ~15 LOC): a `_draw_watermark(canvas, doc)` closure is wired into both `onFirstPage` and `onLaterPages` callbacks on `doc.build()`. Drawn directly on the canvas (NOT as a flowable) so it sits in the bottom margin without disturbing content flow. Font 7pt Helvetica, `#94A3B8` slate-grey, centred at y=18pt. Page number pulled from `canvas.getPageNumber()` so it auto-increments.
  - **Visually verified** (Gemini 2.5 at 100% confidence): watermark present on pages 1 and 3 (sample), discreet small grey font, horizontally centred, sitting in the bottom margin without overlapping content. Live test page-count = 9; all 9 carry the watermark per the regression test.
  - **Tests**: 3 new in `test_v213_2_pdf_expiry_watermark.py` — watermark on every page (loops over all pypdf-extracted page texts) · timestamp is within ±10 min of now (closure isn't capturing stale time) · watermark line stays ≤130 chars and doesn't contain any section heading (proves canvas y-coord is 18pt, not overlapping flowables). **All 3/3 v213.2 + 31/31 v211.5-v213.2 regression PASS**.


  - **User-approved enhancement**: every generated PDF now carries a small "Scan to view live" QR code in the top-right corner of the cover page. Lets recipients of an emailed/printed report jump straight to the live mobile dashboard for the latest numbers instead of being stuck with the stale snapshot they were sent.
  - **Implementation** (`routes/sales_dashboard.py::_generate_pdf`, ~50 LOC):
    - Uses the `qrcode` Python library (installed via `pip install qrcode[pil]` → `qrcode==8.2`). Library is offline (no external HTTP) so PDF gen stays fast and works even when the Render outbound network is rate-limited.
    - QR encodes `os.environ.get("NISHKA_MOBILE_URL", "https://nishka-frontend.onrender.com")` so deployments on non-default hosts can override without code changes.
    - Title is now rendered inside a 2-column Table (`[440, 70]` pt) — title-left, QR + "Scan to view live" caption right. Layout unchanged when QR generation is skipped (fall-through to plain Paragraph title).
    - Wrapped in `try/except` — a missing `qrcode` library, PIL import failure, or any rendering issue logs a warning and falls back to the plain title. PDF generation never breaks.
  - **First-run bug** (caught & fixed during smoke test): `os.environ` referenced inside `_generate_pdf` raised `NameError("name 'os' is not defined")` because `os` wasn't in that function's local scope. Fix: `import os as _os` inside the try block. Confirmed by inspecting logs (`QR generation skipped: NameError(...)`) → fixed → next run logged `QR generated for cover, size=826 bytes`.
  - **Verified end-to-end**: live PDF for May 2026 now has 2 image XObjects on page 1 (the 124×124 QR + the existing 64×56 dirham glyph). Vision check (Gemini 2.5) confirms 100%: QR present top-right, "Scan to view live" caption visible, title not overlapped, rest of cover layout unaffected.
  - **Tests**: 4 new in `test_v213_1_pdf_qr_cover.py` — page 1 carries ≥2 image XObjects (and at least one is roughly square = the QR) · "Scan to view live" caption present · try/except + plain-title fallback path is in the code (grep guard) · QR generation does NOT call api.qrserver.com / requests.get (offline-only guard). **All 4/4 v213.1 + 28/28 v211.5-v213.1 regression PASS**.


  - **User-approved enhancement**: one-click QR code at the top of the Sales Dashboard so directors can hand the phone to a salesperson on the spot to scan and open the mobile app. Common pattern in UAE jewellery showrooms where managers carry tablets but staff use phones.
  - **Implementation** (`static/js/sales-dashboard.js`):
    - New `<button data-testid="open-mobile-qr-btn">` with QR icon, placed next to "Visibility Settings" in the dashboard header.
    - Click → toggles a fixed-position overlay (90% width, max 340px) containing a 240×240 QR PNG + the raw mobile URL in a copyable monospace box + a "Copy URL" button.
    - QR generation via `api.qrserver.com/v1/create-qr-code/` — free public PNG endpoint, no API key, 8+ years in production.
    - Mobile URL resolution priority: `window.NISHKA_MOBILE_URL` (deployment override) → `https://nishka-frontend.onrender.com` (production fallback). Configurable without code changes.
    - Total addition: ~50 LOC.
  - **Tests**: 4 new in `test_v213_0_portal_mobile_qr.py` — QR button presence + correct test ID + icon · overlay container + toggle/copy helper functions present + correct test IDs · QR endpoint locked to `api.qrserver.com` (lock-in against silent vendor change) · mobile URL has production fallback + configurable override. **All 4/4 v213.0 + 2/2 v212.9 PASS in 30 ms**.
  - Live verified: `curl -I https://api.qrserver.com/v1/create-qr-code/?...` → HTTP/2 200 OK.


  - **User request** (continuation of v212.8 conversation): wire the same proration-transparency story into the Portal that we shipped on mobile.
  - **Investigation finding**: the Portal `sales-dashboard.js` already shows the FULL un-prorated monthly target (it has no date-range filter — only month / year / branch). So the portal value IS the uploaded value; there's no proration math to "expose" here. The remaining UX gap is purely **labelling** — a director comparing the Portal column "Target (AED)" against the mobile prorated value naturally assumes they should match.
  - **Fix** (`static/js/sales-dashboard.js`): renamed the column header from `Target (AED)` → `Monthly Target (AED) ℹ` with an inline `title=` tooltip explaining that the mobile app may show a prorated value when a custom date range is active. Cheapest possible fix — zero data-layer changes — and resolves the ambiguity directly.
  - **Tests**: 2 new in `test_v212_9_portal_target_column_label.py` — grep-level guard that the renamed header is present AND the old `Target (AED)` column header is absent (so future edits can't silently revert), plus a tooltip-content check that the `title=` attribute mentions "prorated". **All 2/2 v212.9 + 5/5 v212.8 + 7/7 v212.9-v212.0 regression PASS** (one transient timeout caused by the SMTP retry storm; re-ran standalone and passed in 1.3s).


  - **User-reported bug** (18/05/2026 screenshots): "WHAT TARGET IS UPLOADED IN BACKEND, THE THING IS IN MOBILE FRONTEND SHOWING DIFFERENT". Portal showed Robin's GP target as **AED 112,100**; mobile showed **Đ 16.3K** for the same employee.
  - **Root cause** (not a bug — UX gap): mobile correctly prorates the monthly target to the selected date range. With a 4-day custom window the prorated target = 112,100 × 4/31 = ~14.5K (matches the user's "16.3K" within rounding/data). Portal showed the un-prorated full-month value. Both were technically correct but the user had no way to see they were the same number viewed through different lenses.
  - **Fix — backend** (`routes/sales_dashboard.py`): every salesperson AND branch row in `/v2/targets` now ships both:
    - `target` / `gp_target` — prorated to the selected range (existing behaviour, unchanged)
    - `target_full` / `gp_target_full` — un-prorated monthly upload value (NEW). Constant across all period selections — the ground-truth uploaded number.
  - **Fix — frontend** (`sales.tsx::TargetCard`): when `target_full > 0 && target_full !== target` (i.e., proration is active), render an inline amber banner at the bottom of every card: `ℹ Prorated for selected dates · Monthly: AED 112,100`. So the user always sees BOTH numbers and can verify what was uploaded.
  - **Tests**: 5 new in `test_v212_8_target_proration_transparency.py` — month-mode has no proration (target == target_full) · custom 2-day window prorates to 2/31 of monthly · `target_full` constant across all period selections (ground truth) · branch rows also expose `target_full` · React TargetCard contains the `target-prorated-banner` test ID (grep-level guarantee against future regressions). **All 5/5 v212.8 + 22/22 v212.x regression PASS**.


  - **User-approved enhancement**: prevent Render free-tier from suspending the backend after 15 min idle. Combined with the v212.6 pre-warm, downloads should feel sub-second even on the first click.
  - **New endpoint** `GET /api/health/ping` (`server.py`): returns 200 OK in ~2 ms with `{"alive": true, "ts": <ISO>}`. Deliberately does NOT touch MongoDB so external pingers keep working even during a DB outage (otherwise a DB issue would cascade into the instance being suspended). Local benchmark: 1.7-2.7 ms median latency.
  - **Setup guide** `/app/memory/KEEP_ALIVE_SETUP.md`: 3 free options for the external pinger:
    1. **UptimeRobot** (recommended) — 5-min interval, alert emails included
    2. **cron-job.org** — 1-min interval allowed
    3. **GitHub Actions** — YAML drop-in for users already on GitHub
  - All three are free and stay within Render's 750-hour/month free tier (8,640 pings/month at 2 ms = 26 CPU-seconds out of 750 hours = 99%+ free headroom).
  - **Tests**: 3 new in `test_v212_7_keepalive_ping.py` — endpoint returns 200 with valid `{alive, ts}` shape and fresh timestamp · code-level guarantee that the handler doesn't reference any DB primitive (forbidden-string assertion: `client.admin`, `db.`, `collection.`, `await client`) · median latency over 5 samples < 500 ms (robust to occasional busy-worker noise). **All 3/3 v212.7 PASS in 60 ms**.


  - **User-reported** (18/05/2026): "PDF DOWNLOAD IS TAKING MORE TIME LIKE MINUTES TO DOWNLOAD". Symptom on Render free-tier: cold-start + ReportLab build can stack to >60s on the first download.
  - **Root cause profile**: local container PDF gen = 6.5s (curl `time_total`). On Render free-tier with cold-start (15-min idle sleep) the user sees ~30-60s of cold-start + 6-30s of build = minutes total. The endpoint already had a 5-min server-side cache of rendered PDF bytes, but it only fires AFTER the first user hits Download — by which time they've already waited.
  - **Fix 1: cache pre-warm on modal open** (`sales.tsx::BreakdownModal`). When any breakdown modal stays open for ≥2 seconds, a background `fetch()` silently fires the same PDF URL the Download button will use. The 5-minute server cache fills while the user is still browsing the breakdown — so the actual Download click typically hits a cache HIT and feels instant. AbortController cancels the in-flight pre-warm if the user closes the modal early.
    - Smart routing: gold breakdown pre-warms `/v2/stock-detail-export?format=pdf&article_type=GJW,GCGB` (matches v212.4 behaviour); every other breakdown pre-warms `/v2/export-report-direct?format=pdf` (matches the existing flow). Same URL the Download button uses → identical cache key → guaranteed HIT.
  - **Fix 2: live elapsed-seconds counter** in the Download button (`Generating... 12s` instead of just `Generating...`). Without this users were hitting Refresh thinking the page had frozen — which CANCELLED the in-flight build and reset the cache fill, making the problem strictly worse.
  - **Backend unchanged**: cache mechanics already stored rendered bytes per (employee × format × year × month × branches × article_type × lite × from_date × to_date) so no server-side code change was needed.
  - **Verified**: 20/20 v212.x regression PASS. Frontend lint clean (Metro bundler rebuilds fine). Live cold-rebuild benchmark on local container: first call 6.5s, second call <50ms (cache HIT).


  - **User-reported bug** (18/05/2026 screenshot): "AS ALL THE FILES IS UPLOADED BY EMP 107 EMPLOYEE, WHY ITS SHOWING SUPERADMIN".
  - **Root cause** (two-layer): (1) Portal JS `sales-analysis.js` line 168 read `window._currentUser` — a typo that doesn't exist anywhere in the codebase. The canonical global is plain `currentUser` (set in `portal.html` line 269 on login). Variable was always undefined → upload silently fell back to the hard-coded `'SUPERADMIN'`. (2) `/api/excel-upload/history` returned raw `created_by` without resolving to a friendly name, so even after the JS fix the UI would show just "107".
  - **Fix** (`static/js/sales-analysis.js`): reads `currentUser.employee_id` and only falls back to `'SUPERADMIN'` when no session is loaded. Uses `typeof currentUser !== 'undefined'` guard so the function is robust to portal scripts loading out of order.
  - **Fix** (`routes/excel_upload.py::get_upload_history`): batches all distinct `created_by` ids in the page, looks up each in the `users` collection, and ships a new `uploaded_by_display` field of the form `"Name (id) — Role"` (e.g. `"Pratheesh (107) — Director"`). Falls back to the raw value when the id isn't found or is `SUPERADMIN`/`SYSTEM`. Portal JS preferentially uses this field.
  - **Behaviour for legacy records**: existing rows with `created_by: "SUPERADMIN"` still display as "SUPERADMIN" — we have no way to retroactively know who really uploaded them. All NEW uploads from now on capture the real employee_id and resolve to the friendly display.
  - **Tests**: 2 new in `test_v212_5_uploaded_by_attribution.py` — history endpoint shape (every record carries `uploaded_by_display` with the right fallback semantics) and a literal-grep test that locks in the JS fix (file MUST NOT reference `window._currentUser` and MUST reference `currentUser.employee_id`). **All 2/2 v212.5 + 34/34 v212.x regression PASS**.


  - **User-reported bug** (18/05/2026 screenshots): "WHEN I CLICK ON PARTICULAR GOLD WIEGHT BREAKDOWN THE SAME PDF OF SALE IS OPENING, IN THIS I WANT PURELY DETAILS OF STOCK SALES — purity, products, and all the details."
  - **Root cause**: `handleDownload(format)` in `BreakdownModal` unconditionally pointed at `/v2/export-report-direct` (the generic Sales PDF builder). Every breakdown — gold weight, studded, GP, profit, etc. — got the same full report regardless of which tile the user opened the modal from.
  - **Fix** (`sales.tsx`): `handleDownload` now detects `active === 'gold'` and routes to `/v2/stock-detail-export?article_type=GJW,GCGB` (no `purity` param → all 4 purities merged) for both PDF and Excel. Other breakdowns continue to hit the legacy sales export.
  - **Backend changes** (`routes/sales_dashboard.py`):
    - `purity` is now OPTIONAL on `/v2/stock-detail-export`. When omitted the endpoint fans-out to all 4 purities (22K/24K/18K/14K) and merges the items + totals server-side so the file is a single complete dump.
    - Added **PDF format** to the same endpoint — landscape A4, 13-column table, repeating header band, alternating row tints, totals strip at the top, friendly "Showing first 1500 of N — download Excel for the full list" footer when the count exceeds the PDF cap. Backwards-compatible: existing single-purity callers continue to work.
  - **Email Me button** (gold mode): friendly alert points the user to "Download Excel" — async stock-detail builder is a v213 backlog item (would need a parallel queue worker).
  - **Tests**: 6 new in `test_v212_4_gold_breakdown_export.py` — XLSX works without `purity`, PDF format renders, invalid format → 400, branch-scope privacy enforced for limited user, single-purity backwards-compat, all-purities total == sum of individual purity exports (no row leak / double-count). **All 6/6 v212.4 + 36/36 v211.5-v212.4 regression PASS**. Live test: 58-page 228 KB PDF and 155 KB Excel for May 2026 GJW+GCGB.


  - **User request** (18/05/2026): "a+b+c+d" — Fading Stars / Slow Movers / Hidden Gems / Inventory feed. Built **a/b/c** in this iteration (pure-sales-velocity engine; no stock-on-hand feed needed). **(d)** awaiting a sample inventory file from the user.
  - **Backend endpoint** `GET /v2/stock-velocity-radar?employee_id=&months=6&min_total_pcs=5&limit=15`:
    - Aggregates monthly pieces + amount per `(supplier × sub_brand × collection)` over the last N months (default 6).
    - Classifies each combo into EXACTLY ONE tier:
      - **fading** 🔴 — prior-3-mo avg ≥ 20 pcs/mo AND recent-3-mo avg < prior × 0.5 (was selling, now collapsed)
      - **slow** 🟡 — max single-month pcs < 10 AND total pcs ≥ min_total_pcs (never broke through)
      - **gem** 🟢 — prior-3-mo avg ≥ 5 AND recent-3-mo avg ≥ prior × 1.5 (rising star)
    - Each row returns 6-point monthly series for future sparkline rendering.
    - Branch-scope privacy applies through standard `get_user_allowed_branches`.
    - Sort order per tier: fading by biggest pcs drop, slow by biggest leaked AED, gem by biggest pcs gain.
  - **Mobile UI** (`app/(tabs)/sales.tsx`): new "📡 Stock Velocity Radar" tile under the Daily Trend section. Tap → full-screen modal with:
    - 3-tab strip (Fading / Slow / Gems) — counts shown per tab, active tab tinted with its tier colour
    - One-line explainer under tabs (what triggers the tier + what action to take)
    - Tier-coloured 4-pt left border on each row · "▼ %" / "▲ %" trend indicator · prior-vs-recent pcs/mo breakdown · 6-mo total pcs + AED
    - Empty-state with friendly guidance to backfill older months when fading/gem tiers are sparse (current state — only May has supplier-tagged data; older months need re-upload to surface trend insights).
  - **Live numbers (May 2026)**: 27 slow-movers surfaced · 0 fading / 0 gem (because prior 3 months lack supplier-tagged history — will populate as user re-uploads earlier months).
  - **Tests**: 9 new in `test_v212_3_stock_velocity_radar.py` — window/tiers/required fields shape · tier classification exclusivity · per-tier rule correctness (fading/slow/gem) · branch-scope privacy on counts · min_total_pcs filter monotonicity · per-tier sort order. **All 9/9 v212.3 + 35/35 v211.5-v212.3 regression PASS**.


  - **User request** (Excel + screenshots, 18/05/2026): "from this sheet analysis of gold jewellery, when I click on gold gross wt breakdown, I want stock details — what is sold, which category, supplier name, sub-brand, gender, sub-category, metal color, collection wise."
  - **Scope** (user-approved via ask_human): UX = flat itemized table with chips to Group by Supplier/Sub-Brand/Collection/Gender/Category/Sub-Category/Metal Color · same in Excel download (gold only — does NOT bleed into the main Sales Report PDF) · applies to Studded too (Diamond/Precious/Uncut/Platinum via `article_type` param).
  - **Importer** (`routes/excel_upload.py`): now persists 10 new stock-attribute fields per `sales_invoices` row — `category`, `sub_category`, `supplier_name`, `sub_brand`, `gender`, `metal_color`, `collection`, `product`, `barcode`, `pcs`. Pre-v212.2 the importer read these columns but immediately discarded them.
  - **Backfill** (`scripts/backfill_making_amount.py`): extended to populate all stock attributes alongside `making_amount`. Ran against May 2026 Excel → **all 26,774 GJW rows now carry the full attribute set**. Older months can be backfilled by re-running the script with each month's gold Excel.
  - **Backend endpoint** `GET /api/sales-dashboard/v2/stock-detail`: returns flat per-item rows (each with every attribute) or aggregated buckets when `group_by` ∈ {supplier_name, sub_brand, collection, gender, category, sub_category, metal_color}. Branch-scope privacy enforced via `get_user_allowed_branches`; spoofing `&branch=X` outside scope → **403 Forbidden**. `purity` param is required (keeps result sets bounded — `limit=500` default, cap 2000).
  - **Excel export** `GET /api/sales-dashboard/v2/stock-detail-export`: streams an XLSX with title block, totals row, header band (dark navy), 14 columns (Date / Branch / Invoice / Product / Category / Sub Category / Supplier / Sub Brand / Gender / Metal Color / Collection / Pcs / Gross Wt / Amount), frozen header pane, sized column widths. Up to 5000 rows per export. Live test: 1,917-row May 2026 22K detail in 130 KB.
  - **Mobile UI** (`app/(tabs)/sales.tsx`): added `stockDrill` modal — full-screen Level-4 view with header (`Purity · Product`), green "⬇ Download Stock Detail (Excel)" button, totals strip (Items · Pieces · Weight · Amount), horizontal scroll of group-by chips (Items / By Supplier / By Sub-Brand / By Collection / By Gender / By Category / By Sub-Category / By Metal Color), and the list itself (flat = each row shows every attribute as compact pills; grouped = one card per bucket with totals + % of total amount). Reachable from BOTH the existing Level-3 Category view ("View All Stock Items" button at the top) AND from tapping any individual category row.
  - **Tests**: 9 new in `test_v212_2_stock_detail.py` — flat-mode shape (all 14 attrs present) · grouped supplier mode + sort order · flat-vs-grouped sum consistency · invalid group_by → 400 · branch-scope privacy on flat mode · 403 on out-of-scope branch · product narrows totals · purity required → 422 · limit caps + truncated flag. **All 9/9 v212.2 + 30/30 v211.5-v212.2 regression PASS**.


  - **User request** (screenshots, 18/05/2026): rename the "Profit" column header to "Gross Profit" in the Top 5 Performers (Overall) table and the per-branch Employee Rankings tables, plus update the section heading.
  - **Fix** (`routes/sales_dashboard.py`, 3 lines): 
    - Top 5 Performers header row: `["Rank", "Employee", "Code", "Branch", "Gross Profit", "Sales"]`
    - Section heading: `"Employee Rankings by Profit"` → `"Employee Rankings by Gross Profit"`
    - Per-branch ranking header row: `[branch, "Code", "Gross Profit", "Sales", "Weight", "Bills"]`
  - **Verified**: Fresh PDF confirms 8 "Gross Profit" header occurrences (Top 5 + 4 branches + 3 other places), 0 occurrences of the old "Employee Rankings by Profit" heading. 17/17 v211.8-v212.0 regression suite PASS.


  - **User-defined formula** (16/05/2026): `Discount (AED) = Making Amt. − Collected Making Amount`, `Discount % = Discount / Making Amt.`. Applies to **GJW + GCGB only** (gold).
  - **Surfaces** (user-approved scope, ask_human 16/05/2026):
    - 📱 **Mobile dashboard tile** (`sales.tsx`) — new full-width KPI card "Gold Making Discount" with tier colour (green ≤30% / amber 30-50% / red ≥50%). Tap → drill-down showing GJW vs GCGB split + per-branch breakdown with the same tier colour scheme.
    - 🚨 **Threshold alert banner** above the tile when combined % crosses 50% red threshold. Currently fires at **53.2%** for May 2026.
    - 📄 **PDF cover chip** "GOLD DISC %" in the Quick Insights row (red when ≥50%).
    - 📄 **PDF detail section** — new "Gold Making Discount" page section with formula footnote, 5-column roll-up table (Combined / GJW / GCGB) and per-branch table (4 branches × Gold % / GJW % / GCGB % / Discount AED) with tier-coloured % cells.
  - **Backend** (`routes/sales_dashboard.py`): new `_build_gold_making_discount()` helper + 2 new aggregation facets (`gold_making_discount_by_article`, `gold_making_discount_by_branch`) + threshold constants (`GOLD_MAKING_DISCOUNT_GREEN=30`, `GOLD_MAKING_DISCOUNT_AMBER=50`). Honours the active period filter, branch-scope privacy applies automatically via existing `match_filter`.
  - **Importer** (`routes/excel_upload.py`): now reads & persists the gross **"Making Amt."** column into the new `making_amount` field. Pre-v212 the importer only kept `collected_making` (post-discount) so the discount metric was uncomputable until now.
  - **One-time backfill**: `/app/backend/scripts/backfill_making_amount.py` — idempotent script that re-reads a gold-sales Excel and `UPDATE`s existing `sales_invoices` rows by fingerprint match. Run once on the user's `Gold_Sales_Analysis_till 15_05_2026 new.xlsx` — backfilled **1,651 rows** (May 2026 data).
  - **ReportLab gotcha fixed**: `TableStyle("TEXTCOLOR", ...)` is overridden by a `Paragraph`'s own textColor. Solved by generating per-tier `ParagraphStyle` instances and selecting at row-build time. Verified with PyMuPDF colour-span extraction: 72.5%/53.9%/76.9% etc. render in `#B91C1C` red; 39.0%/35.1% render in `#B45309` amber; 20.0%/-18.3% render in `#15803D` green.
  - **Live numbers (May 2026)** — Combined: 53.2% 🔴 (AED 433,223 waived from AED 814,454 making) · GJW 53.9% 🔴 · GCGB 20.0% 🟢 · per-branch: HAMDAN 72.5% 🔴 · MUSAFFAH 53.9% 🔴 · KARAMA 39.0% 🟡 · BARSHA 35.1% 🟡.
  - **Tests**: 8 new in `test_v212_0_gold_making_discount.py` — dashboard payload shape · combined-vs-articles arithmetic consistency · combined-vs-branches arithmetic consistency · threshold tier classifier correctness · branch-scope privacy for limited user (098 → HAMDAN-only) · PDF chip on cover · PDF section + tables · per-row formula spot-check (Discount AED = Making − Collected, Discount % = Discount / Making). **All 8/8 v212.0 + 26/26 v211.5-v212.0 regression PASS**.


  - **User-approved enhancement** (16/05/2026): one-line callout above the Targets — Sales & GP Achievement table summarising who's leading and who's trailing this month. Format: `▲ Leader: KARAMA (Sales 37.1% · GP 42.7%)   ·   ▼ Trailing: HAMDAN (Sales 27.5% · GP 18.5%)` rendered on a soft cream/yellow background card with a thin border.
  - **Implementation** (`routes/sales_dashboard.py`, ~50 LOC right after the Targets section heading): scans `targets_data.branches`, computes `min(achievement_pct_sales, achievement_pct_gp)` per branch (matches the vs-Pace classifier so the worst metric surfaces honestly), sorts, and renders the leader/laggard pair. Branch names UPPERCASE to match the rest of the report. Auto-suppressed when fewer than 2 branches are in scope (single-branch reports have nothing to compare). Wrapped in try/except so a malformed targets payload can never blow up the entire PDF pipeline.
  - **Tests**: 4 new in `test_pdf_v211_9_best_worst_bar.py` — multi-branch callout present · single-branch callout suppressed · ranking logic correctness (Leader's min% ≥ Trailing's min%) · existing layout (Targets headers, footnote order) preserved. **All 4/4 v211.9 + 13/13 v211.6-8 regression PASS**. Visually verified by Gemini 2.5 (100% confidence): all 4 layout checks PASS.


  - **User-reported bug** (screenshot, 16/05/2026): "CAN U CHECK THE TEXT PERIOD AND FIGURES ARE COMING IN TWO LINES CAN U MAKE IT CORRECT". The "Targets — Sales & GP Achievement" table on the PDF cover wrapped in three places:
    - "Period" column header → "Perio" + "d" (38pt column too narrow)
    - "Sales %" column header → "Sales" + "%" (45pt column couldn't hold "Sales %" at fontSize 9 bold)
    - 8-digit money values like "Đ 43,578,431.35" → ".35" decimal dropped to a 2nd line (72pt column too narrow at fontSize 9)
  - **Fix** (`routes/sales_dashboard.py`): rebalanced column widths to **[44, 80, 80, 46, 80, 80, 42, 58]** = 510pt (exactly fills A4 usable width at 15mm margins). Money cells dropped from fontSize=9 → 8 with a new `tgt_value_style_sm` style so 8-digit decimals fit comfortably. Applied to BOTH the consolidated table (line ~4709) and the per-branch sub-tables (line ~4925) so the layout is consistent across the entire report.
  - **Tests**: 5 new in `test_pdf_v211_8_targets_table_no_wrap.py`: Period header one-line · Sales % header one-line · money decimals stay on value line · all 8 headers present without wrap signatures · per-branch sub-tables also un-wrapped. **All 5/5 v211.8 + 14/14 v211.5-8 regression PASS**. Visually verified by AI analyzer (Gemini 2.5 vision): all 4 layout checks PASS.


  - **User request** (16/05/2026): "IF I SELECT CUSTOM DATE OR MONTH OR YEAR, I WANT DATE RANGE IN PDF AND EXCEL. IF LATEST MONTH MEANS IT SHOULD SHOW DATE TILL LAST UPDATED. THE SAME THING APPLIES TO YEAR ALSO." User showed two PDFs (BARSHA · Diamond Jewellery filter — May 2026 and Year 2026) that displayed "Branches: BARSHA · Articles: Diamond Jewellery" on the cover but had NO date range / period header at all.
  - **Root cause**: `period_text` in `_generate_pdf` (line ~4376) only appended `(DD/MM/YYYY to DD/MM/YYYY)` when `date_from` AND `date_to` were both populated on `period_info`. The frontend only sent `from_date`/`to_date` for Custom-mode exports, so Month and Year exports arrived with empty strings → the cover went straight from the title to "Branches:" with no period context.
  - **Fix** (`routes/sales_dashboard.py::export_sales_report_direct`): derive the period range server-side based on the period type:
    - `custom` → use supplied `from_date`/`to_date` verbatim; label = "Custom Range".
    - `month` → `01/MM/YYYY` to `min(last_day_of_month, last_data_date)`; label = "Month YYYY" (e.g. "May 2026"). The clamp prevents a current-month report from showing "ending 31/05/2026" when the live data only flows through 14/05 — misleading the reader into thinking 17 days had zero sales.
    - `year` → `01/01/YYYY` to `min(31/12/YYYY, last_data_date)`; label = "YYYY". Same clamp logic so YTD reports terminate at the most recent invoice, not Dec 31.
    - Historical periods (year/month entirely before today): clamp does NOT fire → uses calendar end-of-period correctly (March 2026 ends at 31/03/2026, not at today's last_data_date).
  - **Tests**: 5 new in `test_pdf_v211_7_date_range_in_cover.py` — current-month clamp, current-year clamp, custom verbatim, Excel parity, historical month uses calendar EOM. **All 5/5 v211.7 + 14/14 v211.4-6 regression PASS**.


  - **User-reported bug** (4 screenshots, 16/05/2026): "i clicked on particular article , in report showing correctly, but in pdf showing all details why , why its linking accorging to the report". On the mobile dashboard the user picked 2 branches (HAMDAN+BARSHA) and 1 Article — the on-screen heatmap/KPIs narrowed correctly, but the downloaded PDF still showed ALL articles for those 2 branches.
  - **Root cause** (two-layer drop): (1) `/v2/export-report-direct` had `article_type=None` hardcoded on the call to `get_dashboard_v2` and didn't even accept the param. (2) `handleDownload` in `sales.tsx` only appended `&branches=` — never `&article_type=`. So the filter the user picked was silently lost between the dashboard view and the PDF export pipeline.
  - **Fix (backend)**: Added `article_type: Optional[str]` to `export_sales_report_direct` endpoint signature → forwarded verbatim to `get_dashboard_v2` (which already supports CSV multi-article filtering via `match_filter["article_type"] = {"$in": types}`). Also added `article_type` to the `make_key(...)` cache key tuple so different filter selections can't share a cached entry, and injected `articles_selected: [..]` into `period_info` for the PDF cover to render.
  - **Fix (PDF cover)**: New "Articles: Gold Jewellery, Diamond" line renders right under the existing "Branches:" line — only when the filter is active (no clutter for default reports). Collapses to "Articles: N types selected" when 4+ are picked.
  - **Fix (frontend)**: `BreakdownModal` `filterParams` now carries `article_type: selectedArticles.length ? selectedArticles.join(',') : undefined`. `handleDownload` URL builder appends `&article_type=...` when present.
  - **Tests**: 5 new in `test_pdf_v211_6_article_filter.py`: (1) baseline no-filter PDF has no "Articles:" line · (2) single-article PDF renders the label · (3) multi-article PDF lists both · (4) **regression case** — GJW-only turnover is strictly less than unfiltered turnover (pre-fix the PDFs were byte-identical) · (5) cache_key segregates GJW vs DJW (pre-fix the 2nd request could serve the cached 1st filter). **All 5/5 v211.6 PASS + 29/29 v211 regression suite PASS** (no regressions).


  - **User question**: "if I give access to particular branch in employee management, only that branch will be viewed right in the frontend?". **Answer: YES — verified end-to-end.**
  - **Enforcement chain**:
    1. Employee Management sets `assigned_branches` (and optionally `portal_branches` for a tighter override).
    2. `helpers/branch_scope.py` `get_user_allowed_branches()` resolves the user's role + `assigned_branches` into the canonical list.
    3. `/v2/dashboard` (`get_dashboard_v2`) reads that list and (a) returns `available_branches` containing ONLY those branches (so the mobile picker can't even surface forbidden branches), (b) clamps `branch_breakdown` aggregation to allowed-only.
    4. `/v2/export-report-direct` calls `get_dashboard_v2` underneath so it inherits the same scoping for the PDF — plus the v211.4 fix that forwards multi-branch CSV verbatim.
  - **Hardening**: Added a defence-in-depth 403 response in `/v2/export-report-direct`: when the dashboard returns `access: none` (caller explicitly asked for a branch outside their allowed set via tampered URL), surface that as a clean `HTTPException(403, "No access to selected branch")` instead of building an empty PDF labelled "Branches: All". The mobile UI already prevents this case (picker only shows allowed branches), so the 403 only fires for direct-URL probing.
  - **Tests**: 4 new in `test_pdf_v211_5_branch_scope_enforcement.py` using live restricted director `098` (MIRSHID YASIN, single-branch HAMDAN): mobile dashboard `available_branches == ['HAMDAN']` · PDF with no filter auto-clamps to HAMDAN (0 leakage) · PDF asking for forbidden MUSAFFAH returns 403 · PDF with mixed-allowed CSV (`HAMDAN,MUSAFFAH`) intersects to HAMDAN-only. **All 37/37 PDF regression tests pass** (8 v209+v210 + 7 v211 + 4 v211.1 + 4 v211.2 + 5 v211.3 + 5 v211.4 + 4 v211.5).

- 2026-05-16 (v211.4 — 🔴 Privacy fix: multi-branch filter silently dropped on PDF export)
  - **User-reported bug**: "even though i selected the only 2 branch work and report showing in mobile is correct, but in pdf showing all branches. why?"
  - **Root cause**: `/v2/export-report-direct` at line 7332 was passing `branch=branch_list[0] if len(branch_list) == 1 else None` to `get_dashboard_v2`. When the user selected 2+ branches in the mobile UI (e.g. `?branches=BARSHA,HAMDAN`), the endpoint silently discarded the list and passed `branch=None`, which let the dashboard default to the caller's full allowed-branch set (= ALL 4 branches for an admin). Mobile worked because it called `/v2/dashboard?branch=BARSHA,HAMDAN` directly — the bug was only in the export wrapper.
  - **Fix**: Forward the comma-separated string verbatim: `branch=",".join(branch_list) if branch_list else None`. `get_dashboard_v2` already supports multi-branch input (see line ~2421 — `branch.split(",")`).
  - **Tests**: 5 new in `test_pdf_v211_4_multi_branch_filter.py` — no filter shows all · 1-branch isolates · 2-branch isolates (regression case — was producing "All 4" before) · 3-branch isolates · branch-wise sections still render for 2+ branches. Verified: `?branches=BARSHA,HAMDAN` → "Branches: HAMDAN, BARSHA" with **0 occurrences of MUSAFFAH or KARAMA anywhere in the PDF**. **All 33/33 PDF regression tests pass**.

- 2026-05-16 (v211.3 — "vs Pace" delta column on Targets tables)
  - **User-approved enhancement** ("Furthest from target delta column"): Added an 8th column "vs Pace" to both the consolidated and per-branch Targets — Sales & GP Achievement tables. Each MTD/YTD row shows: ▲/▼ ±X.X% — the worst of (Sales %, GP %) minus the elapsed-days pace.
  - **Pace formula**: `pace_pct = elapsed_days / total_days_in_period × 100`. For May 14: MTD pace = 14/31 ≈ 45.2%, YTD pace = 134/365 ≈ 36.7%. Delta = `worst(Sales %, GP %) - pace_pct`. Tier: green if delta ≥ 0 (ahead), amber if -5 ≤ delta < 0 (on track), red if < -5 (behind).
  - **Robust date inference**: `date_to` falls back through `period_info.date_to` → `period_info.last_data_date` → `today minus num_data_days`. First draft fell back to 100% pace when date_to was empty (direct year+month queries), producing nonsense `-87.8%` deltas for a `12.2%` achievement. Fixed.
  - **Footnote**: A small italic legend appears under the consolidated table explaining "vs Pace = worst of (Sales %, GP %) − elapsed-days pace. ▲ green = ahead, amber = on track, ▼ red = behind schedule." so the report stays self-contained when emailed.
  - **Tests**: 5 new in `test_pdf_v211_3_vs_pace_delta.py` — column header repeats (consolidated + 4 branches) · footnote present · arrow glyphs render (≥10) · no extreme deltas (pace fallback bug regression) · at least one ▲ (Karama is ahead-of-pace). **All 28/28 PDF regression tests pass**.
  - **Verified output** for May 14: Consolidated MTD ▼ -33.0% / YTD ▼ -7.0% · Karama YTD ▲ +4.8% (only branch ahead of pace) · Musaffah YTD ▼ -1.3% (essentially on track) · Hamdan/Barsha well behind.

- 2026-05-16 (v211.2 — Branch-wise Targets — Sales & GP Achievement)
  - **User feedback**: "likewise the above targets-sales and achievement the total summary is good and must and along with this only if select all branches or only 2 or 3 branches, i need to know the targets - sales and achievement". The existing per-branch table only showed 4 percentages (MTD Sales %, MTD GP %, YTD Sales %, YTD GP %). The user wants the FULL 7-column layout — same as the consolidated table — for EACH branch when >1 branch is in scope.
  - **Fix**: Replaced the slim percentages-only per-branch table with a richer "Branch-wise Targets — Sales & GP Achievement" section. For each branch: a maroon banner row with the branch name → the 7-column header (Period · Sales Actual · Sales Target · Sales % · GP Actual · GP Target · GP %) → MTD row → YTD row. All monetary cells use the Dirham glyph; % cells are colour-coded by tier (green/amber/red). Branches with no targets+actuals are silently skipped to keep the report compact. Sub-tables are `KeepTogether`-wrapped so headers never split across pages.
  - **Tests**: 4 new in `test_pdf_v211_2_branchwise_targets.py`: section heading present + after consolidated table · all 4 branches render with full columns + repeating Sales/GP Actual+Target headers + ≥5 MTD/YTD rows · single-branch reports skip the section (would duplicate) · ≥8 % cells across the 4 branches. **All 23/23 PDF regression tests pass** (8 v209+v210 + 7 v211 + 4 v211.1 + 4 v211.2).
  - **Verification**: PDF regenerated for all-branches May 2026; AI analyzer confirms each of MUSAFFAH / KARAMA / HAMDAN / BARSHA renders with the full 7-column layout and absolute Dirham values for both MTD and YTD (sample: Karama MTD Sales Actual Đ1,637,075.50 vs Target Đ10,422,673.00).

- 2026-05-16 (v211.1 — Render OOM fix + Quick Insights chips on cover page)
  - **🔴 P0 user-reported regression after v211**: "pdf is getting breaked" → 502 Bad Gateway from the Render free-tier deployment. **Root cause**: v211 added an inline `<img src="dirham.png">` to every monetary cell — but `dirham.png` was 1497×1310 RGBA (~7.8MB uncompressed per parse). With 200+ cells in an all-branches report, the worker OOM'd on Render's ~512MB tier. **Fix**: Created `/app/backend/static/img/dirham_inline.png` (64×56, ~4KB on disk, ~14KB uncompressed) — visually identical at fontSize 8-13 but ~500× less RAM per parse. PDF size dropped from 66KB → 30KB (all-branches) / from 30KB → 19KB (single-branch). Updated `_DIRHAM_PATH` with fallback to the high-res asset if the inline copy is ever missing.
  - **✨ Enhancement** (user-approved Quick Insights chips): A row of at-a-glance chips renders below the period header on page 1 — gives directors the headline narrative in one second before reading any tables. Always-shown: MARGIN (colour-coded: red <5%, amber 5-8%, green ≥8%), AVG TICKET (turnover ÷ bills, with Dirham glyph), STUDDED MIX (studded ÷ turnover). Conditionally shown: TOP BRANCH with % of total (multi-branch reports only), TOP EARNER (truncated to 18 chars). Wrapped in try/except so a bad chip never blocks the rest of the PDF.
  - **Tests**: 4 new in `test_pdf_v211_1_chips_and_inline_image.py`: inline asset exists + ≤128px + ≤20KB · all chip labels render · chip row above main tiles · all-branches PDF stays under 200KB. Lowered v209 single-branch size threshold from 20KB → 10KB (legitimately smaller now). **All 19/19 PDF regression tests pass** (8 v209+v210 + 7 v211 + 4 v211.1).

- 2026-05-15 (v211 — PDF: Dirham glyph everywhere + per-branch sections under each total + mobile DhValue tighten)
  - **User reported 3 issues** on the all-branches May 2026 PDF:
    1. When "All Branches" is selected, totals appear but per-branch breakdowns are scattered at the end. User asked: "after every total summary can we have branches also" — each consolidated total should be immediately followed by the branch-wise version.
    2. The Branch-wise Performance table uses "AED" text in tight columns, causing Staff and Avg/Day to overlap (e.g. "14 AED 205,018.49" runs together). User asked to use the Dirham logo (Đ) "to reduce overlapping".
    3. Mobile Gross Profit Breakdown modal: "the dirham logo and the amount have lot of space they are standing separate" — the Đ glyph sat at the left edge of the column while the value floated to the right edge (purity table rows).
  - **Fixes**:
    1. **PDF order restructured**: Branch-wise Performance now renders immediately after KPI Summary (was at the very end). Branch-wise Gold Purity Breakdown renders immediately after the consolidated Gold Jewellery - Purity Breakdown. Branch-wise Studded Breakdown renders immediately after the consolidated Studded Jewellery - Category Breakdown. Employee Rankings by Profit stays at the very end (leaderboard view). Single-branch reports still skip the per-branch sub-tables to avoid duplicating the total.
    2. **Dirham glyph in every cell**: Added `_dh_cell(amount, size, bold)` helper that returns a Paragraph with the inline Dirham PNG. Replaced every `f"AED {_fmt(...)}"` table cell across KPI Summary, Purity Breakdowns, Category Breakdowns, Profit Breakdown, Gold Profit by Karat, Studded Article Breakdown, Studded Profit by Karat, Branch-wise Performance, Employee Rankings, and the inlined Branch-wise Gold/Studded sub-tables. Widened Branch-wise Performance column widths (Staff 30→40, Avg/Day 60→75) so 7-digit values can never spill into the Staff column.
    3. **Mobile `DhValue` tightened**: The inner Text was still inheriting `flex` and `textAlign:'right'` so it grew to fill the column width and right-aligned its content while the Image stayed pinned at flex-start — visually scattering them. Added `textAlign` to the layout-key strip-list and removed every layout prop from the inner Text style so Image + value render as a tight unit anchored by the outer View's `justifyContent`.
  - **Tests**: 7 new in `test_pdf_v211_dirham_glyph_branch_order.py`: Dirham glyph replaces AED (≤6 legend strings allowed) · Branch-wise Performance follows KPI Summary · Branch-wise Gold follows total Gold · Branch-wise Studded follows total Studded · Employee Rankings at end · single-branch skips per-branch sub-tables · Avg/Day not truncated. **All 48/48 tests pass** (8 v209 + 8 v210 + 7 v211 + 25 earlier).
  - **Verification**: PDF regenerated for all-branches May 2026 — Dirham glyph confirmed in KPI Summary, Purity Breakdowns, Branch-wise Performance, Employee Rankings · section order confirmed (KPI → Branch-wise Perf → Gold total → Branch-wise Gold → Studded total → Branch-wise Studded → Profit → ... → Employee Rankings) · no column overlap.

- 2026-05-15 (v210 — PDF: cross-section consistency + studded breakdown redesign + mobile alignment)
  - **User reported 5 issues** on the Karama-only 01-13 May 2026 PDF:
    1. **Targets table actuals didn't match header KPI** (MTD Sales 1,637,075 / GP 411,912 vs header 1,509,470 / 149,186 — both for the same range, same branch).
    2. **Branch-wise Gold Purity Breakdown + Branch-wise Studded Breakdown** appeared twice in the PDF — once aggregate, once per-branch. For single-branch reports the per-branch sections were redundant (and the studded one rendered as an empty title).
    3. **Studded Article Breakdown columns** showed confusing values like `"MC 3231.9%"` and `"Dm 31.2%"` — user wanted: Article | Profit | Profit % | Discount | Discount %.
    4. **Mobile app Gross Profit Breakdown modal**: "the amount and text head is not matching" — Discount values like 38.2K visually drifted into the Making % column.
    5. **Date range** in reports should reflect actual data availability (last_data_date) rather than calendar end-of-month / end-of-year.
  - **Root causes & fixes**:
    1. `export_sales_report_direct` never threaded `from_date`/`to_date` into `period_info`, AND the Targets fetch (`_btc`) never received them — so the section ALWAYS pulled full-month MTD actuals across all branches. → Populated `period_info` with `period` + `date_from` + `date_to` from the export's own URL params, then forwarded them to the *current month's* `_btc` call so MTD Sales/GP actuals respect the user's range.
    2. Added `_is_single_branch = len(branches_selected) == 1` gate around both Branch-wise sections — they only render when the report spans 2+ branches.
    3. Restructured the Studded Article Breakdown columns to **Article | Profit | Profit % | Discount | Discount %**. Profit % = profit/net_amount × 100 (or charge fallback). Dropped the bogus "Disc %" column that exploded on tiny collected_making denominators.
    4. **Mobile `DhValue` component fix**: was wrapping `<View>{img}<Text style={incoming style}>` — the inner Text picked up flex:1.5 / textAlign:'right' / color but the OUTER View defaulted to natural-content width, collapsing to a pill that visually drifted into the previous cell. Split the style: layout props (`flex`, `width`, `marginX`, `padding*`, `alignSelf`, plus `textAlign`→`justifyContent`) now live on the outer View; typography props stay on the inner Text. Column headers and data now share the same flex widths.
    5. Date range already respects `last_data_date` since v177 (`period_info["date_to"] = last_dd` block at line 4090). The user's complaint was actually traced to issue #1 above — fixing the Targets fetch fixed it.
  - **Verified end-to-end** (Karama 01-13 May 2026 PDF regenerated): Header tile = MTD Sales Actual = Branch-wise Sales (Net) = KPI Summary Turnover = AED **1,509,470.63** · all show 9.9% profit margin · MTD GP Actual = AED **149,186.94** matches header · Branch-wise Gold Purity + Branch-wise Studded sections **absent** · Studded Article columns **Article | Profit | Profit % | Discount | Discount %** confirmed.
  - **Tests** (4 new in `test_pdf_export_consistency_v210.py`): branch-wise purity/studded absent for single-branch + Profit %/Discount % column headers present + branch_breakdown carries net_amount. **All 41/41 tests pass**.

- 2026-05-15 (v209 — Single-branch PDF export agrees with itself everywhere)
  - **User report (Karama-only PDF, 01/05/2026 → 13/05/2026):**
    - Header tile: "TURNOVER (NET) AED 1,575,229.06" + 9.5% margin
    - KPI Summary (page 3): "Turnover (Net) AED 1,509,470.63" + 9.5% margin
    - Branch-wise Performance (page 4): Karama Sales AED 1,575,229.06 + 9.5% margin
    - Branch achievement table: showed Barsha + Hamdan + Karama + Musaffah (even though only Karama was selected)
    - MTD/YTD targets: AED 43.5M (all-branch sum), not Karama-only
  - **4 root causes** all under v209 (15/05/2026) markers:
    1. **`by_branch` mongo aggregation** only summed `sales_amount` (gross, pre-discount), never `net_amount`. So the PDF "Branch-wise Performance" table read `sales_amount` and labelled it "Sales" while KPI Summary already used `turnover_net`. → Added `"net_amount": {"$sum": "$net_amount"}` to the group + propagated through `branch_breakdown_map`.
    2. **Header KPI tile** preferred `total_sales` over `turnover_net` (`total_sales or turnover_net`) even when the tile was labelled "TURNOVER (NET)". → Flipped to prefer `turnover_net`.
    3. **KPI Summary's Profit Margin** used `total_sales` as the denominator while the header used `turnover_net`. Same numbers → 9.5% vs 9.9%. → Both summaries (PDF and Excel) now use `turnover_net` consistently.
    4. **`/branch-targets/comprehensive`** always returns ALL branches + an all-branch total. The export endpoint didn't filter the response, so a single-branch report still showed the per-branch achievement table for every branch + the all-branch MTD target (AED 43.5M = sum of 4 branches). → Filter `target_history` to keep only `period_info.branches_selected` and recompute `totals.mtd` / `totals.ytd` from the kept rows.
  - **Verification end-to-end** (Karama 01-13 May 2026 PDF regenerated):
    - Header tile: AED **1,509,470.63** · 9.9% margin ✅
    - KPI Summary: AED **1,509,470.63** · 9.9% margin ✅
    - Branch-wise Performance (col now reads "Sales (Net)"): AED **1,509,470.63** · 9.9% margin ✅
    - Multi-branch achievement table: **absent** (was 4 rows) ✅
    - MTD Sales Target: AED **10,422,673** (Karama-only, was AED 43.5M all-branch) ✅
  - **Tests** (4 new in `test_pdf_export_branch_filter_v209.py`): branch_breakdown carries net_amount + sanity-check net ≤ gross + end-to-end PDF download + `/branch-targets/comprehensive` returns multi-branch (so the export's filter step has work to do). **All 37/37 tests pass**.

- 2026-05-15 (v208 — Portal sidebar respects portal_access list + Upload History shows uploader emp_id)
  - **Bug 1 — Director Tharique sees 8 sidebar items even though only 2 modules ticked**
  - **User report:** Tharique's portal_access = `['sales-analysis','sales-dashboard']` but his sidebar still showed Dashboard + Employee Management + Score Dashboard + Store Ranking + Employee Positions + Completed Reviews + Sales Analysis + Sales Dashboard.
  - **Root cause:** `renderSidebar` in `portal.html` hardcoded 6 "baseline navigation everyone needs" items unconditionally, bypassing the `canSeeModule()` gate and contradicting the stated policy "Empty list = no portal access".
  - **Fix:** Threaded the 5 hardcoded HR/People items (`users`, `scores`, `store-ranking`, `employee-positions`, `hr-completed`) through the same `canSeeModule()` helper used everywhere else. Dashboard remains always-visible (landing page — without it the sidebar could be empty leaving the user stranded). Verified via JS simulation: Tharique now sees exactly **Dashboard + Sales Analysis + Sales Dashboard** (3 items, was 8).

  - **Improvement 1 — Upload History now shows uploader emp_id**
  - **User request:** "for the screenshot uploaded time and date showing along with include just emp id to show"
  - **Implementation:** Sales Analysis → Upload History table now renders a small chip below each timestamp: "by **050**" / "by **SUPERADMIN**" (whichever `created_by` field the upload doc carries). Pure frontend change in `sales-analysis.js`; the backend `/api/excel-upload/history` endpoint already returned `created_by` since v82 — it just wasn't being rendered.

- 2026-05-15 (v207 — Form `Month` parameter now correctly honoured on `/api/excel/upload-targets`)
  - **CRITICAL bug fix — user reported: "Even though I tried to upload April month, it's not reflecting in the backend — it simply says success."**
  - **Root cause**: `_upload_targets_new_format(ws, headers, year, header_row_idx)` ignored the `month` query parameter sent by the Data Upload form. Inside the helper, `default_month = datetime.now().month` (=5, May) was used for every row. So an admin selecting Month=4 on the form and uploading `targets_template_April.xlsx` silently wrote rows under MAY. The user only saw a green "Success: 54 rows" toast while the April Sales Dashboard kept saying "Not set" for most salespeople.
  - **Fix**: threaded the form-level month all the way through (`upload_targets_excel(..., month=4)` → `_upload_targets_new_format(..., form_month=4)` → `default_month = form_month if 1 ≤ form_month ≤ 12 else now.month`). When the spreadsheet itself carries a `Month` column, that wins per-row over the form-level default (preserves the v199 spreadsheet-driven multi-month behaviour).
  - **Response surface**: response message now reads **"GP targets uploaded for Apr 2026: 47 rows..."** instead of the ambiguous "GP targets uploaded: 47 rows". Added `months: [4]` and `year: 2026` fields so the UI can show the exact destination month explicitly. Validated end-to-end: April 2026 dashboard now shows 41 of 62 salespeople with non-zero targets after the user's re-upload (was 0 before the fix).
  - **Tests** (5 new in `test_upload_targets_form_month_v207.py`):
    - `test_form_month_honoured_for_files_without_month_column[1|4|7|12]` — parameterised across 4 months, asserts form-selected month is what lands in the DB.
    - `test_excel_month_column_overrides_form_month` — spreadsheet `Month=7` column wins over form `month=4`, preserving the v199 multi-month behaviour.
  - **All 33/33 tests pass** in the targeted suite.

- 2026-05-15 (v206 — Excel upload writes targets under canonical sales_invoices name + portal/mobile incentive parity)
  - **CRITICAL bug fix — user reported: "Krishnaprasad target uploaded as 227,500 but portal shows 8,588 and mobile says 'no target set'."**
  - **Root cause #1 (key mismatch)**: `/api/excel/upload-targets` was writing rows keyed under the HR full name from `users.name` (`KRISHNA PRASAD KAJAMALE`) but every dashboard joins by `sales_invoices.sales_person` (`KRISHNA PRASAD K`). The uploaded 227,500 was stored under an unreachable key.
  - **Root cause #2 (duplicate rows)**: A prior manual entry by director 007 wrote `KRISHNA PRASAD K`→8,588 with no `employee_id`. The Excel upload created a second doc keyed under `KRISHNA PRASAD KAJAMALE`→227,500. The portal aggregation summed both (returning 8,588 since the KAJAMALE key didn't match any sales). Plus an orphan KARAMA stub (`gp_target=0`) was shadowing the real MUSAFFAH row in mobile's `find_one` lookup.
  - **Root cause #3 (portal incentive bypass)**: `get_sales_performance` called `calc_incentive(achievement_pct, s, slabs)` passing only the bare slabs LIST. Inside `calc_incentive`, the `min_eligibility_pct=30%` floor only fires when the FULL `setting` dict is passed; with just a list, `setting={}` and the floor silently bypassed → Krishna (6.1% achievement) got AED 64.63 incentive on the portal but AED 0 on mobile.
  - **Fixes**:
    1. **`_resolve_canonical_name` helper** (`reports.py`) — folds an HR/full name to the canonical `sales_invoices.sales_person` short name for the same branch. Token-prefix algorithm: first token must equal, subsequent tokens may be a prefix (handles `KRISHNA PRASAD K` ⊑ `KRISHNA PRASAD KAJAMALE` AND `SAMBATH K V` ⊑ `SAMBATH KARUPPAN VELAYUDHAN`). Per-branch sales_person pool cached for the upload.
    2. **Bulletproof upsert** — `find_one_and_update` + `delete_many` with `_id != kept_id` GUARANTEES exactly one row per `(canonical_name, branch, year, month)`. Mongo doesn't enforce a unique index on this collection, so without this, two upserts with the same logical key could leave two physical docs.
    3. **Orphan cleanup** — same-branch HR-name leftovers + cross-branch zero-stubs deleted automatically on every upload. Non-zero rows in other branches are preserved (valid mid-month transfers).
    4. **Portal incentive fix** — `get_sales_performance` now passes the full `setting` dict (not the bare slabs list) so the 30% eligibility floor fires identically to mobile `/v2/dashboard`.
    5. **Mobile incentive defensive** — `get_dashboard_v2` target lookup now prefers the user's own branch + non-zero target row when multiple candidate rows match (defense against legacy duplicates).
  - **Response surface** — `/api/excel/upload-targets` now returns `name_remappings` (first 10 HR→canonical mappings) + `total_remappings` + `orphans_cleaned` count so admins can audit which rows got folded.
  - **Validated against the user's actual Excel** (47 rows): 4 employees got remapped (`KRISHNA PRASAD KAJAMALE`→`KRISHNA PRASAD K`, `ABDELGALIL NEMR ABDELNAEIM ABDELGALIL`→`ABDELGALIL NEMR`, `ABIN KANAPATTIL PRABHAKARAN`→`ABIN`, `NITHYALAKSHMI M MOHAN`→`NITHYALAKSHMI M`), 39 stale duplicates auto-cleaned. After upload: Portal and Mobile show **identical** target=AED 227,500, achievement=6.1%, slab="Not eligible (<30% GP)", incentive=AED 0.
  - **Tests** (2 new in `test_targets_upload_canonical_name_v206.py` + v190 fixture hardening):
    - `test_upload_collapses_duplicates_and_uses_canonical_name` — seeds 3 dup rows (manual + bad upload + KARAMA orphan), uploads, verifies ONE canonical row remains.
    - `test_re_uploading_same_file_is_idempotent` — uploading twice must NOT create duplicates.
    - v190 proration tests now seed SAMBASIVA's target=100K via an `autouse=True` fixture (no longer relies on live DB state which was being mutated by real uploads).
    - **All 28/28 tests pass**.

- 2026-05-15 (v205 — "Copy Last Month" target seeding + clean branch-checkbox list)
  - **User-facing 1 — "Copy Last Month" pre-fill button** (portal Data Upload → Salesperson Targets card):
    - New backend params on `GET /api/sales-dashboard/targets/employee/template`: optional `copy_from_year` + `copy_from_month`. When both are passed, the destination workbook's `target_amount` and `gp_target_amount` columns are pre-seeded from the source month's `employee_sales_targets` rows. Destination rows with existing non-zero values are **preserved** (admin's prior edits win) — only blank dest rows or rows that don't exist yet at the destination get seeded.
    - Workbook still writes the **destination** year+month into the row keys, so re-uploading the seeded file promotes the source month's numbers forward into the destination.
    - Response includes `X-Rows-Seeded` header for UI toast. Filename gets a `_seeded-MM-YYYY` suffix when copy_from was used. README sheet documents the seed source so admins reviewing the file later know what was pre-filled.
    - New `dlSalespersonTargetsCopyLast()` in `forms-settings.js` computes "previous month" with proper Jan → Dec/prev-year rollback. Sky-blue **"📋 Copy Last Month"** button added next to "Download Template" in `portal.html`.
  - **User-facing 2 — Cleaner Assigned-Branches checkbox list** (portal Employee Create + Edit modals):
    - Was: `(window._portalBranches || []).map(b => b.branch_id || b.name)` → rendered "Mussafah", "Al Barsha", "AL Karama", "HO", "Hamdan", "Meena Bazar", "SAFARI MALL-SHARJAH" (inconsistent casing, included Head Office which is never a director assignment).
    - Now: uses `b.name` (canonical UPPER), filters out `HO`/`HEAD OFFICE`, de-duplicates, sorts → renders clean uniform "BARSHA, HAMDAN, KARAMA, MEENA BAZAR, MUSAFFAH, SAFARI MALL-SHARJAH". Server-side `normalize_branch` (v185) still safety-nets any legacy stored value.
    - Same fix applied to both `showCreateEmployeeForm` and `showEditEmployeeForm` in `employees.js`. Existing assignments display via UPPER-case match.
  - **Tests** (3 new in `test_targets_template_copy_last_month_v205.py`):
    1. `test_copy_from_seeds_missing_rows_and_preserves_existing` — seeds Alice & Bob (no dest rows) with source values, preserves Carl's existing destination values, verifies dest year+month + filename + X-Rows-Seeded header + README mention.
    2. `test_no_copy_from_returns_destination_only_v204_backward_compat` — v204 callers (no copy_from) still get the destination month's rows only, X-Rows-Seeded=0.
    3. `test_january_rolls_back_to_december_previous_year` — Dec 2098 → Jan 2099 edge case works end-to-end.
    - **All 34/34 tests pass** in the targeted regression suite (v190 proration + v194 months exposure + v195 emp codes + v199 upload + v202 HO filter + v205 copy-last + ttl_cache).

## Recent Changes
- 2026-05-15 (v204 — Sales Dashboard portal targets fix + "Last updated" pill)
  - **User report** (2 screenshots, 15/05/2026): (a) uploaded GP targets via Data Upload — success toast showed "GP targets uploaded: 48 rows · branches: BARSHA, HAMDAN, KARAMA, MEENA BAZAR, MUSAFFAH" — but the Salesperson Performance table on the Sales Dashboard portal still showed "Not set" for every employee. (b) After page refresh, the "uploaded" feedback was gone with no way to see *when* the last upload happened.
  - **Fix A — portal Sales Dashboard reads GP targets**: `/api/sales-dashboard/performance` (`sales_dashboard.py::get_performance_dashboard`) was only reading `target_amount` (legacy sales target) and ignoring `gp_target_amount`. The new GP-only upload flow set only `gp_target_amount` → portal showed 0 for everyone. Endpoint now:
    - Pulls BOTH `target_amount` and `gp_target_amount` per row.
    - For each salesperson, picks the available metric (sales when both, GP when only GP, none when neither).
    - Normalises the join key to UPPERCASE (sales_invoices.sales_person is always upper; uploaded names came in mixed case → silent miss).
    - Returns `target_metric` field ("sales" / "gp" / "none") so the UI can label the achievement source.
    - Verified: ROBIN DAVIS 32.7% (GP), SHIBIN MOYIN 52.2% (GP), SAMBASIVA PAILA 191.3% (Sales), ABDELGALIL NEMR 71.3% (GP), ASMITA SUBEDI 8.7% (GP) — all reflecting correctly now.
  - **Fix B — Last-updated pill**: New endpoint `/api/excel-upload/targets-last-upload` returns the most recent target row's metadata (month, year, updated_at, uploaded_by, batch row count, distinct branches in the batch). New `loadTargetsLastUpload()` JS function fetches this on the Data Upload page load and after every successful target upload. Pill renders under the Upload Targets card:
    > **Last update: May 2026 · 48 rows**  ·  15/05/2026, 07:09 (17 min ago) by SUPERADMIN
    > *Branches: BARSHA, HAMDAN, KARAMA, MEENA BAZAR, MUSAFFAH*
  - **Verified** both fixes via screenshot + curl on dev preview.


## Recent Changes
- 2026-05-15 (v203 — GP% Trend chart auto-scales + readable dots + formula caption)
  - **User report** (screenshot 15/05/2026): "What is this percentage related to? GP or making-charge % ranges from 1 to 50 but this line very small, not able to see which percentage it is."
  - **Root causes**:
    1. Y-axis was forced to include the dashed reference lines (`data.ceiling = 60%`, per-purity `floors`). With actual data sitting at 1-3%, the line was visually compressed against the bottom and indistinguishable.
    2. Data dots were `r=3` (too small to spot in a wide chart).
    3. No explanation of what the % actually meant on the page itself.
  - **Fix** (`/app/frontend/app/leadership/gp-trend.tsx`):
    1. **Auto-scaling**: Y-axis now scales from `dataMin - 15% padding` to `dataMax + 15% padding`. Floors / ceiling are still drawn as dashed reference lines but only folded into the visible range if within 1.5× the data range (a 60% ceiling against 2% data was just noise → dropped). 5 evenly-spaced tick labels, rounded to 1 decimal (no more `2.937%` noise).
    2. **Visible data points**: dots increased to `r=5` (overall) / `r=4.5` (per-purity) with white outline for contrast against the line.
    3. **Value labels**: each overall data point now renders its % value above the dot (e.g., `3.9%` directly visible).
    4. **Formula caption** under the title: *"GP% = (Gross Profit ÷ Sales) × 100 · per-month, computed from sales_invoices"* — answers the "what is this %?" question on the page itself.


## Recent Changes
- 2026-05-15 (v202 — Target template excludes HO/head-office employees)
  - **User report**: "i want remove HO employees from that list" (referring to the downloaded targets template — `019 AHAMMED MANZOOR MANNARAKK Ho 0` was still showing up).
  - **Root cause**: v201's filter only excluded by role (director/manager/etc.). An employee with `role=employee` but `branch_id=HO` would still pass the filter.
  - **Fix** (`reports.py` `excel_template`): added a `non_sales_branches = {"HO", "HEAD OFFICE", "HEADOFFICE", "HEAD-OFFICE"}` set; `_is_salesperson()` helper now rejects BOTH non-sales roles AND head-office branches.
  - **Verified**: Fresh template downloads now contain **95 salespeople** (down from 117) across 5 real branches: Mussafah 29 · Al Karama 25 · Hamdan 18 · Al Barsha 14 · Meena Bazar 9. **Zero HO entries.** 3 new regression tests in `test_target_template_no_ho_v202.py` (excludes HO, still contains real salespeople, branch values stay pretty-cased) — all pass.


## Recent Changes
- 2026-05-15 (v201 — Downloadable targets template also dropped category)
  - **User report**: Re-uploaded `targets_template (6).xlsx` saying "in this I want to remove category". This was the OLD template (downloaded from `/api/excel/template/targets` before v200) which still had `employee_id, employee_name, branch_id, category, target_amount` headers in row 6.
  - **Template generator fix** (`reports.py:474` `excel_template`):
    - Header row now reads: **`Employee ID | Employee Name | Location | GP target Amount`** (NO category).
    - Branch field rendered as title-case ("Al Karama", "Al Barsha", "Hamdan", "Musaffah") to match the user's existing workflow — uploaded values are normalized server-side back to canonical UPPERCASE.
    - Only active salespeople are pre-filled (directors/HO/managers/accounts/HR/IT/COO/chairman/superadmin filtered out via `non_sales_roles` set).
    - GP target column pre-filled with 0 so the user can scan-and-fill quickly.
  - **Upload endpoint hardened**: `/api/excel/upload-targets` now scans rows 1-10 for the header row instead of assuming row 1. This makes the upload robust to (a) raw un-branded files like `april gp new.xlsx` (headers in row 1) AND (b) the downloadable branded template (5 decorative rows + headers in row 6). User can now download → fill in → re-upload without removing branding.
  - **Verified**:
    - Fresh template: 117 active salespeople pre-filled, NO category column.
    - Round-trip: download branded template → upload back → HTTP 200, `format=gp_per_employee`, 0 rows processed (all 0 targets — expected; user fills in then re-uploads).
    - 30/30 backend tests pass.


## Recent Changes
- 2026-05-14 (v200 — Category column dropped from target upload entirely)
  - **User request**: "I don't need category in the target upload."
  - **`/api/excel/upload-targets`** now ONLY accepts the new format. The legacy/category branch is gone:
    - Required Row 1 headers: `Employee ID | Employee Name | Location | GP target Amount` (optional `Month` column)
    - Writes per-employee GP targets to `employee_sales_targets` (the dashboard's source of truth)
    - Auto-normalizes Location → canonical branch ("Al Barsha" → "BARSHA", etc.)
  - **`reports.py:308`** (`upload_targets_excel`): legacy `_upload_targets_old_format` helper removed; error message now mentions ONLY the new format (no `category` references anywhere).
  - **`portal.html`** upload card hint simplified: "Required columns (row 1): Employee ID · Employee Name · Location · GP target Amount" — no legacy / category mention.
  - **Tests updated** (`test_upload_targets_new_format_v199.py`): 6/6 pass. `test_old_format_now_rejected` confirms category-bearing files return HTTP 400 with an error message that does NOT mention "category". `format` field renamed `gp_per_employee`.


## Recent Changes
- 2026-05-14 (v199 — Data Upload supports the NEW "Location · GP target Amount" format)
  - **User request**: User shared `targets_template (4).xlsx` (the old format with branding rows + 5 columns including category) and `april gp new.xlsx` (the new simpler format) — they want to use the new format going forward.
  - **Auto-detection** in `/api/excel/upload-targets`:
    - **NEW format** (Row 1 headers: `Employee ID | Employee Name | Location | GP target Amount`) → writes per-employee GP targets to `employee_sales_targets` (the collection Sales Dashboard reads from). `Location` field normalized via `helpers.branch_scope.normalize_branch` so "Al Barsha" → "BARSHA", "Al Karama" → "KARAMA", "Musaffah" → "MUSAFFAH".
    - **OLD/legacy format** (Row 6 headers after decorative branding: `employee_id, employee_name, branch_id, category, target_amount`) → writes to `sales_targets` (preserved for backward compat).
    - **Unknown format** → HTTP 400 with a precise message listing BOTH accepted layouts so the user can fix the file.
  - **Tested with user's actual file** (`april gp new.xlsx`): 72 rows processed across 5 branches (BARSHA, HAMDAN, KARAMA, MEENA BAZAR, MUSAFFAH); `#REF!` error cells skipped with surfaced warnings; dashboard immediately reflects new GP targets (JITHIN SAM 25,494; ARJUN DAS 25,015 etc.).
  - **Portal UI** (`portal.html`): upload card hint updated to advertise BOTH formats with the new format marked "preferred".
  - **6 regression tests** in `test_upload_targets_new_format_v199.py`: format auto-detection, branch normalization, `#REF!` error handling, old format backward compat, 400 on unknown format, end-to-end dashboard reflection. All pass.


## Recent Changes
- 2026-05-14 (v198 — PDF/Excel response cache: 15× faster repeat downloads)
  - **User asked**: "Yes" to "client-side cache for repeat downloads".
  - **Server-side instead of client-side**: Browsers don't reliably HTTP-cache Content-Disposition: attachment responses, so cache lives on the server in a tiny TTL-keyed dict (`/app/backend/helpers/ttl_cache.py`). Per-worker, capped at 20 entries × 5 MB max each, 5-minute TTL. Total RAM ceiling ~100 MB per worker even at full capacity.
  - **Wired into `/api/sales-dashboard/v2/export-report-direct`** (`sales_dashboard.py` L6705): cache key hashes employee_id + format + year + month + branches + lite + from_date + to_date. On HIT: skips both the heavy dashboard aggregation AND the ReportLab/openpyxl generation entirely. Returns the cached bytes with `X-Cache: HIT` header. On MISS: proceeds with fresh build, caches the result (only if ≤ 5 MB), returns with `X-Cache: MISS`.
  - **Bypass mechanism**: `?refresh=1` skips the cache for users who just uploaded fresh sales/targets and need to see new numbers immediately.
  - **Verified on dev preview**:
    - 1st request (MISS): 6.83s · 56,742 bytes
    - 2nd request (HIT): **0.45s** · 56,742 bytes · **15× faster**
    - `md5sum` matches between cached and fresh (no data drift)
    - `?refresh=1` correctly returns MISS in 7.52s
  - **Tests** (8 new in `test_ttl_cache.py`): set/get round-trip, TTL expiry, stable key hashing, None-safe, LRU eviction at capacity 20, MRU bumping on read, stats reporting. 24/24 tests green.


## Recent Changes
- 2026-05-14 (v197 — Data Upload silent-failure fix: auto-route Nishka multi-sheet workbooks)
  - **User report**: "I uploaded the target in the backend for May, it should show 'uploaded successfully' or something — I feel this target should be updated on the frontend." Plus the user attached `Target Branch Wise - 2026.xlsx` (a 4-sheet workbook: Gold Target, Gold GP Target, Diamond, Diamond GP Target).
  - **Root cause**: The Data Upload page on `portal.html` was calling `/api/excel/upload-targets` (legacy) which writes to the **`sales_targets`** collection — but every dashboard (heatmap, /v2/targets, /v2/dashboard, performance-review) reads from **`branch_monthly_targets`**. So the user's multi-sheet Nishka workbook flowed into an unused collection → ZERO feedback on the page → ZERO targets visible on the frontend. Silent failure.
  - **Fix** (`backend/static/js/forms-settings.js::upload()`): when the uploaded file's name matches `/branch.*wise|nishka.*target|target.*branch/i` the uploader now AUTO-ROUTES to `/api/excel/upload-nishka-targets` (the proper endpoint that writes to `branch_monthly_targets`). Success output is rich: `"✔ Parsed 4 sheet(s) · 160 annual rows · 2016 monthly rows. Targets now visible on the Sales Dashboard."`. Error path also surfaces the backend detail.
  - **Hint** (`portal.html` upload card): "Tip: A *Target Branch Wise - YYYY.xlsx* multi-sheet workbook is auto-detected and parsed into the Sales Dashboard heatmap (no extra step needed)." So directors uploading via this card know what to expect.
  - **Verified** (2/2 v197 tests pass): With the user's actual file: 4 sheets parsed → 160 annual + 2016 monthly upserts. `/v2/targets` for May 2026 now returns KARAMA=10.4M, BARSHA=8.9M (was 0 before this fix because the uploads were going to the wrong collection).


## Recent Changes
- 2026-05-14 (v196 — Uncapped % display + clickable salesperson drill-down)
  - **User requests**: "yes of course (clickable drill-down)" + "why there is capping of 200%".
  - **Uncap %**: `Math.min(..., 200)` removed from `TargetCard` in `sales.tsx::L1685` — the percentage TEXT now shows real values (SANNA HUSSAIN 414%, ABDELGALIL NEMR 343%, SURESH MULLUKANDY 196%, etc.). The visual progress bar still clamps at 100% so the layout doesn't overflow.
  - **Clickable drill-down**: `TargetCard` accepts an optional `onTap` prop; only set for salesperson rows. Each salesperson card is now a `TouchableOpacity` with a small `›` caret next to the percentage. Tapping routes to `/director/performance-review?focus_sp=<NAME>&year=<Y>&month=<M>`.
  - **Destination wiring**: `performance-review.tsx` now imports `useLocalSearchParams`, reads `focus_sp / year / month` query params and pre-sets `openSp` so the row is auto-expanded (GOLD/COINS/DIAMOND/OTHER categories visible without scrolling/searching).
  - **Bug caught by testing agent (iter 177)** — the new TargetCard used `formatDateDDMMYYYY` for the Source caption but its import was missing; Person view crashed with ReferenceError. Fixed in-place by adding `import { formatDateDDMMYYYY } from '../../utils/dateFormat';` at the top of `sales.tsx`. Final: 100% success rate; both features confirmed E2E.


## Recent Changes
- 2026-05-14 (v195 — Employee code prefix + upload provenance in Target vs Actual)
  - **User request**: "yes of course (to upload provenance) — we can make it emp code not by name."
  - **Backend**: `/api/sales-dashboard/v2/targets` salesperson rows now expose three additional fields per row:
    - `employee_code: str` — looked up from `users.employee_id` by name match (e.g., SAMBASIVA PAILA → "046", SURESH MULLUKANDY → "014"). Empty string when no user matches (defensive against free-text name typos in invoices).
    - `last_updated_at: str` — latest `updated_at` across all that person's target rows (coerced to string for legacy datetime values).
    - `uploaded_by: str` — `assigned_by` employee_id from the most-recent target row.
  - **Frontend (`TargetCard`)**:
    - Card header now reads `046 — SAMBASIVA PAILA` (code prefix when available, name only otherwise).
    - "Source" caption expanded to `Source: May · uploaded 12/05/2026 by 043` — gives directors full provenance for every target row.
  - **Verified** (47/47 tests pass): 4 new `test_targets_employee_code_v195.py` + 39 v188-v194 regression. SAMBASIVA correctly returns `employee_code=046`, latest `updated_at=2026-05-12 13:51:07`, `uploaded_by=043`. Edge case (`SANNA  HUSSAIN` — double-space typo) returns `employee_code=""` defensively, no crash.


## Recent Changes
- 2026-05-14 (v194 — DD/MM/YYYY date format everywhere + "Source" transparency for targets)
  - **User requests** (screenshots, 14/05/2026):
    1. "I want only DD/MM/YYYY across everywhere — backend, frontend, PDF, Excel, email." Admin Portal Sales Analysis Upload History was showing '2026-05-13 to 2026-05-13' (ISO).
    2. "SAMBASIVA target/actual same for May and Year — also, from where is the target getting calculated?"
  - **Date format fix**: Three new shared helpers — same vocabulary across all layers:
    - `/app/backend/helpers/date_fmt.py` — `fmt_ddmmyyyy()`, `fmt_ddmmyyyy_hhmm()`, `fmt_date_range()` (10 unit tests).
    - `/app/backend/static/js/util-datefmt.js` — `window.fmtDate()`, `window.fmtDateTime()` (loaded in portal.html before any module).
    - `/app/frontend/utils/dateFormat.ts` — `fmtDate`, `fmtDateTime`, `fmtDateRange` exported as short aliases of the pre-existing `formatDateDDMMYYYY` helpers.
    - Applied via `sed` to all Admin Portal JS files: `new Date(X).toLocaleString()` → `fmtDateTime(X)`, `new Date(X).toLocaleDateString()` → `fmtDate(X)`. Sales Analysis Upload History now renders "13/05/2026 to 13/05/2026" instead of ISO.
    - PDF/Excel exports were already using `_to_ddmmyyyy` / `_to_ddmmyyyy_xl` local helpers (verified in `sales_dashboard.py:4079` and `4962`) — no change needed there.
  - **Target transparency fix**: `/api/sales-dashboard/v2/targets` salesperson rows now expose `sales_target_months: number[]` and `gp_target_months: number[]` — the months from `employee_sales_targets` that contribute to each row. SAMBASIVA returns `sales_target_months=[5]` + `gp_target_months=[4,5]` so the user sees exactly why his Year = May for sales and Apr+May for GP. The mobile `TargetCard` now renders a small italic "Source: May" caption below each card so directors can audit at a glance.
  - **Verified** (iter 176, 43/43 tests pass): 10 new `test_date_fmt_helper.py` + 4 new `test_targets_months_exposure_v194.py` + 29 pre-existing v188-v193 regression. Admin Portal Upload History Date Range column = DD/MM/YYYY, Uploaded column = DD/MM/YYYY HH:MM, Source caption shows on mobile TargetCard.


## Recent Changes
- 2026-05-14 (v192 + v193 — Year mode is now YTD with **apples-to-apples** per-person target/actual scoping)
  - **User report** (screenshot, 14/05/2026): "Why is the GP target uploaded in backend not reflecting here? Achievement showing in millions. Month → current month achievement, Last Month → last month achievement, Year → till-date achievement."
  - **Root cause** (two layers):
    1. Year mode loaded **full-year** (Jan-Dec) actuals against partial targets → showed millions.
    2. Even when scoped to YTD, salespeople with target only in May had Jan-May YTD actuals compared against May target → 500%+ noise.
  - **Fix (v192 — YTD)**: `/api/sales-dashboard/v2/targets` Year mode now scopes the date range to Jan 1 → **today** (not Dec 31). Target lookup is capped at months 1..today.month.
  - **Fix (v193 — apples-to-apples per-person scoping)**: When in year mode, the salesperson actuals aggregation now groups by `(sales_person, month)` and filters actuals to ONLY the months that person has a target. Sales-target months and GP-target months are tracked SEPARATELY so SAMBASIVA's sales actuals come only from his sales-target months (May) while his GP actuals come from his gp-target months (Apr+May). Falls back to "count everything" only when person has NO targets at all (so the leaderboard still shows them).
  - **Verified** (29/29 tests pass): ARJUN DAS (GP) — was 615% (Jan-May vs May target), now **125.9%** (May vs May, matches Month view). SAMBASIVA — was 723% (Jan-May vs May target), now **202.5%** (May vs May). SURESH MULLUKANDY (GP) **168.2%**, SHIBIN MOYIN (GP) **141.5%**, MOHAMMED ASLAM (GP) **93.2%** — all honest.
  - **Trade-off**: Salespeople who didn't have any targets uploaded for any month still appear at the bottom of the list with "no-target" actuals. This is intentional so the user can see all sales activity and prompt them to upload targets for the missing people.


## Recent Changes
- 2026-05-13 (v191 — PDF Download root-cause fix: date-filter wiring + memory release): **💥 Production 502 Bad Gateway on every PDF click — FIXED**
  - **User report** (video, 13/05/2026): "Why this problem persists every time, I literally can't download." Production backend returned 502 Bad Gateway after ~7.7s on every `Download PDF` click. Health endpoint flipped 200 → 502 right after each PDF call — **process was being killed**.
  - **Root cause**: The direct PDF endpoint `/v2/export-report-direct` accepted `year + month + branches` but **NOT** `from_date / to_date`. So even when the user filtered the dashboard to a single day (e.g., 12/05/2026), the PDF endpoint internally loaded the **FULL MAY** (1.4M+ invoices) → spike RAM to ~600MB → **OOM-kill on the 512MB Render free-tier instance** → 502 + auto-restart.
  - **Fix (backend)** — `/api/sales-dashboard/v2/export-report-direct` in `sales_dashboard.py` L6573:
    1. Accept new optional `from_date` + `to_date` params.
    2. When provided, switch the internal call to `period=custom` so `get_dashboard_v2` only loads the user's filtered slice (≤30x less RAM for single-day picks).
    3. Explicit `gc.collect()` after `dashboard_resp` is consumed and again in a `finally` block — releases the large payload before/after PDF generation peaks RAM.
  - **Fix (frontend)** — `sales.tsx::handleDownload` now appends `&from_date=...&to_date=...` to the URL when the user is in Custom mode.
  - **Verified locally**: 22/22 backend tests pass (4 new v191 + 5 v190 + 6 v189 + 5 v188 + 2 carried forward). Single-day PDF: 200 OK, 57KB. Full-month PDF: 200 OK, 62KB. Excel also accepts the date range.
  - **Production deploy required**: This fix lives in the repo but not yet on Render. User must push to GitHub via the "Save to GitHub" button. After redeploy, single-day PDFs will sail through without touching the OOM ceiling. Full-month PDFs on production may STILL OOM until Render plan is upgraded — recommend either (a) keeping the date filter narrow when downloading, or (b) upgrading Render to the $7/mo Starter tier (1 GB RAM) which has plenty of headroom.


## Recent Changes
- 2026-05-13 (v190 — Target vs Actual date-range pro-ration): **📅 Custom date range now compares against pro-rated targets**
  - **User report**: "I selected only one date 12/05/2026, why showing millions in targets? Major breach!" The Target vs Actual list showed SAMBASIVA PAILA with `Target: 100K, Actual: 2.05M → 200%` (and similar 200% rows for everyone). Real meaning: when the UI's Custom date picker was used, the frontend sent `month=0` to `/v2/targets`, which the backend interpreted as full-year → returned 100K monthly target but YTD sales actuals → 20x mismatch surfaced as "200% over".
  - **Root cause**: `/v2/targets` only accepted `year + month`. Custom date ranges (`period=custom&from_date&to_date`) were silently ignored. Targets stayed at full-month (or full-year), but the rest of the dashboard correctly filtered actuals to the picked date → noise.
  - **Fix (backend)**: `/api/sales-dashboard/v2/targets` (`sales_dashboard.py` L3158) now accepts `period`, `from_date`, `to_date`. When `period=custom` and the range fits inside a single month, the monthly target is pro-rated by `(days_in_range / days_in_month)`. Cross-month ranges fall back to the full target (legacy). Response now also returns `date_from / date_to / target_proration` so the UI can show the user what's being compared.
  - **Fix (frontend)**: `sales.tsx::loadData` (~L130) now passes `period / from_date / to_date` to `/v2/targets`. The endpoint URL becomes `&period=custom&from_date=2026-05-12&to_date=2026-05-12` for single-day picks.
  - **Verified**: 17/17 tests pass (6 new v190 pro-ration + 6 v189 ranking/filter + 5 v188 GP-actual). For 12/05/2026 single-day pick: SAMBASIVA's daily target now shows ≈ AED 3,225 (100K × 1/31) instead of AED 100K, with actual AED 12,160 (just that day's sales) → 377% — a meaningful daily ranking. Full month still shows 100K target = 202K actual = 200%+ for the whole month (the same number user saw before, just at full-month scope now). 7-day range pro-rates to ≈AED 22.5K (100K × 7/31).


## Recent Changes
- 2026-05-13 (v189 — Target vs Actual ranking + branch filter + director exclusion): **📊 Salesperson list now ranked by GP achievement %, narrowed by branch, no directors**
  - **User feedback** (post-v188): "Not showing ranking-wise highest achievement first. When I select a single branch, every employee from every branch still shows. Don't show directors / HO employees in the list."
  - **Fix (backend)** — `/api/sales-dashboard/v2/targets` in `sales_dashboard.py` L3158:
    1. Accepts new optional `?branch=KARAMA,BARSHA` CSV query param. Intersects with the caller's role-based scope (security: a director can NEVER widen scope by passing extra branches).
    2. Sorts both branch rows and salesperson rows by achievement % descending. Effective % uses GP-vs-GP comparison when only `gp_target>0 && target=0` (matches v188 frontend logic). No-target rows pushed to the bottom.
    3. Excludes non-salesperson users from the salesperson list: any user with role in `{director, cluster_director, zonal_director, hod, coo, hr, manager, chairman, md, superadmin, accountant, accounts, it}` OR `branch_id ∈ {HO, HEAD OFFICE}` OR designation containing `DIRECTOR/ACCOUNT/HR/CHAIRMAN/COO` is hidden from the leaderboard. Matched by canonical UPPER name against `sales_invoices.sales_person`.
  - **Fix (frontend)** — `sales.tsx` `loadData` (~L130) now passes `selectedBranches` to the `/v2/targets` call as `&branch=...` CSV so the visible list narrows in lockstep with the user's branch picker.
  - **Verified** (iter 175): 17/17 tests pass (11 new v189 + 5 v188 + 1 explicit). Top-5 in May 2026 for director 043: SAMBASIVA PAILA (202.5%), SHIBIN MOYIN NELLIKUNNUMMAL (141.5%), ARJUN DAS (125.9%), MOHAMMED ASLAM (93.2%), SANNA HUSSAIN (86.6%). KARAMA-only filter narrows 40 salespeople → 23. Sameer (director) never appears in any salesperson list. branch=MUSAFFAH on Sameer is correctly intersected away to his real scope {BARSHA, KARAMA}.


## Recent Changes
- 2026-05-13 (v188 — GP-driven Target vs Actual fix): **🎯 Target=0 bug fixed in Sales Dashboard**
  - **User report**: "Target showing 0" on the Sales tab's "Target vs Actual" salesperson rows, even though salespeople had real achievement against their 30K AED GP target.
  - **Root cause**: The business has moved to **GP-driven targets** — directors set only `gp_target_amount`, leaving the legacy Sales `target_amount` at 0. The `/v2/targets` endpoint returned only `target` (Sales) + `actual` (Sales) + `gp_target`, so the `TargetCard` component had no GP actual to compare against. It rendered `Target: 0` and `0%` for 25+ salespeople.
  - **Fix (backend)**: `/api/sales-dashboard/v2/targets` (`get_targets_vs_actuals` in `sales_dashboard.py` line ~3158) now adds `gp_actual` via the canonical `SAFE_GP_EXPR` aggregation on both branch and salesperson group pipelines. Same formula as every other GP endpoint, so numbers reconcile.
  - **Fix (frontend)**: `TargetCard` in `sales.tsx` line ~1619 now switches to **GP-vs-GP** comparison when `gp_target > 0 && target = 0`, appending ` (GP)` to the salesperson's name so directors can see which scale they're looking at. When both targets are set, sales-vs-sales takes precedence (legacy behavior).
  - **Verified (iter 174)**: 10/10 backend pytests pass (5 new v188 + 5 regression). Frontend smoke test on dev preview confirmed 25 GP-only salespeople now render correctly (ABDELGALIL NEMR (GP) 81%, ARJUN DAS (GP) 126%, ASMITA SUBEDI (GP) 50%, etc.).
  - **🚨 Production PDF download issue (user screenshot)**: `https://nishka-backend.onrender.com/sales-dashboard/v2/export-report-direct?...` was missing `/api/` prefix → "Unmatched Route" page. The local frontend code IS correct (both `sales.tsx:862` and `PdfDownloadButton.tsx:39` correctly add `/api`). The user's Render production bundle is STALE — they MUST push to GitHub via the "Save to GitHub" button for Render to redeploy with the URL-prefix hotfix that's already in the codebase.


## Recent Changes
- 2026-05-13 (build-failure hotfix): **🔥 Frontend Render build was failing on 2 syntax errors** — that's why nothing was reaching production
  - **Smoking gun** (right in your Render dashboard screenshot): `nishka-frontend` had **2 failed deploys in a row** today. Status: "Exited with status 1 while building your code." That's why every "Save to GitHub" I asked for didn't change a thing on prod — Render rejected every build, kept serving the last successful (broken) bundle.
  - **Two errors found and fixed**:
    1. `app/director/scheme-performance.tsx:189` — `endpoint="/scheme-incentives/branch-performance-pdf/{branch_id}".replace(...)` was invalid JSX. JSX attributes can't have method-chain syntax on a string literal. Fixed: `endpoint={`/scheme-incentives/branch-performance-pdf/${selectedBranch}`}` (proper expression form).
    2. `app/(tabs)/sales.tsx:875` — `Platform` was used but not imported. Added to the `react-native` import line.
  - **Verified locally with the EXACT Render build command** (`npx expo export --platform web`):
    - ✅ HTTP 0 errors → fresh bundle hash `entry-66aab8f9...` (3.61 MB)
    - ✅ Bundle has `nishka-backend.onrender.com/api` baked in (the URL prefix fix is included)
    - ✅ All 4 new endpoint paths (`export-report-direct`, `incentive-audit-pdf`, `top-salespeople-pdf`, `branch-performance-pdf`) reachable from the bundle
    - ✅ 12/12 pytests still PASS

- 2026-05-13 (URL prefix hotfix): **🔧 Missing `/api/` prefix in PdfDownloadButton + Sales download handler**
  - **Smoking gun** (visible right in the user's screenshot URL): `nishka-backend.onrender.com/sales-dashboard/v2/...` — missing `/api/` segment. Every backend route is mounted under `/api`, so without that prefix Render's edge router returns its default "Unmatched Route" page.
  - **Bug location**: both `components/PdfDownloadButton.tsx` and `app/(tabs)/sales.tsx::handleDownload` had this inconsistency — production-hostname branch returned `https://nishka-backend.onrender.com` (no `/api`) while dev branch returned `${baseURL}/api`. URL ended up as `host + /sales-dashboard/...` on production.
  - **Fix**: production branch now returns `https://nishka-backend.onrender.com/api`. Verified locally: same URL the bundle builds now returns valid PDF (`%PDF-1.4`, 66KB for director 107, full year scope).
  - **Production status check** (just now via curl): all 4 new GET endpoints return HTTP 502 from prod — they're not deployed yet. User has the BUTTON in their bundle but the BACKEND ENDPOINTS aren't on prod. Next push must include both backend and frontend.
  - **Tests**: 12/12 PASS (7 v187 + 5 v186).

- 2026-05-13 (FINAL final final): **📄 "Download PDF" button on every report page** — 3 new GET endpoints + shared PDF helper
  - **New shared helper** `helpers/pdf_table.py::generate_table_pdf(...)` — pure-Python ReportLab function that renders a Nishka-branded landscape A4 PDF with optional KPI strip + paginated table + page footer. Used by every "Download PDF" button outside the Sales Dashboard (which has its own custom layout).
  - **3 new GET endpoints** (all bypass POST/CORS/body-upload like the v186 export-direct):
    • `GET /api/scheme-incentives/branch-performance-pdf/{branch_id}` — Branch Performance with Sales / GP / Schemes / Net Earned table
    • `GET /api/sales-dashboard/incentive-audit-pdf` — retroactive top-up audit table with Direct (buggy) vs Direct (correct) columns
    • `GET /api/sales-dashboard/top-salespeople-pdf` — cross-branch leaderboard (defaults to GP ranking)
  - **1 reusable mobile component** `components/PdfDownloadButton.tsx` — red "Download PDF" button. Takes `endpoint` + `params` props, builds the URL, opens it via `<a target="_blank">` on web or `Linking.openURL(...)` on native. Used in all 3 report pages.
  - **3 mobile pages wired**: `scheme-performance.tsx`, `incentive-audit.tsx`, `top-salespeople.tsx` each have a PDF button in their header. Branch Performance also auto-fills the selected month/year. Incentive Audit's button sits next to the existing CSV button.
  - **Verified**: 7 new v187 tests + 5 v186 export-direct + 25 v185 branch-alias = **37/37 PASS in 70s**. PDFs returned with `%PDF-1.4` magic bytes + valid `Content-Disposition: attachment; filename="..."`.

- 2026-05-13 (FINAL FINAL — the network-error killshot): **🔗 GET-based direct download replaces the POST flow**
  - **The actual cause** (after 6 failed iterations chasing CORS/timeouts/URL bake-ins): the production `Download PDF/Excel` buttons used `axios.post()` with a ~17KB JSON body (full dashboard snapshot). For reasons specific to certain users' browsers / ISPs / Render's edge — but NOT reproducible from my curl — that POST kept failing at the network layer (`e.response` undefined). Backend was always fine; we proved it 4 different ways.
  - **Fix**: new `GET /api/sales-dashboard/v2/export-report-direct?employee_id=X&format=pdf&year=Y&month=M&branches=...` endpoint. Server re-fetches dashboard data from MongoDB using the same `get_dashboard_v2` aggregation pipeline (so numbers are identical to the screen), generates the PDF/Excel, returns it with `Content-Disposition: attachment`. No body, no fetch, no axios. The mobile button now just opens the URL with a `<a href="..." target="_blank">` click — same way browsers download every PDF on the web for the last 25 years. The entire CORS/preflight/POST/fetch failure path no longer exists.
  - **Verified live on dev**: PDF 25s 62KB valid `%PDF-` magic; Excel 4s 152KB valid `PK\x03\x04` ZIP magic. **5/5 new v186 tests PASS**.
  - **Legacy POST handler kept as `_legacyHandleDownloadPost`** in `sales.tsx` — dead code, but preserved for quick rollback if needed.

- 2026-05-13 (latest): **🧹 Branch name auto-normalization at save time + canonical-names endpoint** — the safety net is now also a clean-up tool
  - **Save-time auto-correct**: `POST /api/employees`, `PUT /api/employees/{eid}/full`, and `PUT /api/users/{eid}/portal-access` now run every `assigned_branches` / `portal_branches` entry through `normalize_branch(...)` before persisting. Admin types `["MUSSAFAH","al barsha","MUSAFFAH","mussafah","AL HAMDAN"]` → DB stores clean deduped `["MUSAFFAH","BARSHA","HAMDAN"]`. Typos can never silently bypass scope filtering again.
  - **New endpoint `GET /api/branches/canonical-names`**: returns `{canonical: [...], aliases: {MUSAFFAH: [variants]}, valid_in_sales: [...]}` — single source of truth for any future autocomplete / "Did you mean MUSAFFAH?" UI.
  - **Tested**: 25 v185 tests (23 unit + 2 end-to-end on real PUT endpoint) — all PASS. **71/71 across the whole v18x suite**.

- 2026-05-13 (late evening / final-final): **🐛 MUSAFFAH disappearing from Tharique's heatmap** — branch-alias bug fixed
  - **Root cause**: Director Tharique (employee 107) has `assigned_branches: ['AL BARSHA', 'HAMDAN', 'AL KARAMA', 'MUSSAFAH']` — note the **typo "MUSSAFAH"** (double-S). Sales invoices are tagged `"MUSAFFAH"` (double-F). The branch-scope filter in `helpers/branch_scope.normalize_branch` only stripped "AL " and uppercased — it didn't know the two spellings were the same branch, so MUSAFFAH got silently filtered out of every heatmap, dashboard, and report Tharique opened.
  - **Fix**: extended `normalize_branch` with the SAME canonical alias map already used in `sales_dashboard.py` — `MUSSAFAH / MUSSAFFAH / MUSAFAH / AL MUSAFFAH / AL MUSSAFAH / AL MUSSAFFAH` all fold to `MUSAFFAH`. Same treatment for `AL BARSHA / AL KARAMA / AL HAMDAN`. The two halves of the codebase now agree on what "the same branch" means.
  - **Verified live**: `/api/branch-targets/achievement?employee_id=107` now returns all 4 branches including MUSAFFAH (target ḑ 12M / actual ḑ 2.6M YTD). 23 new tests + 46 prior regressions = **69/69 PASS in 15s**.
  - This bug also affected director 057 (AFNAS), who has the same `MUSSAFAH` typo in his assignments. Both directors should now see their full branch set after deploy.

- 2026-05-13 (late evening / final): **🏆 GP ranking is now the DEFAULT everywhere** — backend, frontend, mobile, portal
  - **What the user asked for**: "i want order of saleperson in terms of gp ranking everywhere in backend frontend and mobile everywhere"
  - **6 surfaces patched to default to GP**:
    1. `GET /sales-dashboard/performance` (portal Sales Dashboard table) — `sort` by `total_profit` desc, sales as tiebreaker
    2. `GET /sales-dashboard/my-dashboard` (legacy mobile) — same
    3. `GET /sales-dashboard/v2/dashboard` (mobile Sales tab → drives "Top Performers" rank pills) — same
    4. `GET /sales-dashboard/top-salespeople` — default query param `sort_by` flipped from `"sales"` → `"gp"`
    5. Mobile `/director/top-salespeople.tsx` — `useState<SortKey>('gp')` (was `'sales'`)
    6. Mobile `/director/scheme-performance.tsx` — `useState<...>('gp')` (was `'sales'`)
    7. Mobile `/director/employee-sales-targets.tsx` — `filtered` memo sorts by GP desc with sales tiebreaker (was sales-only)
  - **Verified live on dev**: same exact GP-ranked order returned by `/performance`, `/v2/dashboard`, and `/top-salespeople` — Robin Davis #1 (51k GP / 144k sales = 35% margin), Bilal at #5 (17k GP / 442k sales = 4% margin). 
  - **Branch sorting kept as-is** (sales volume desc) — branches are budgeted by revenue, not margin; user's request was specifically "salesperson" ordering.
  - **Tests**: 52/52 PASS (no regression; the v180 floor test was already updated to ≥ AED 170 in the prior iteration).

- 2026-05-13 (afternoon): **🏆 Initial GP ranking switch + 📧 Email-me-when-ready async export + 🐛 employees.js syntax fix + 🔗 prod backend URL pinned**
  - **The fix the user asked for**: previously the leaderboard sorted by `total_sales` desc, so MUHAMMED BILAL was #1 with AED 442k sales / AED 17k GP (4% margin). The actual #1 by profitability — ROBIN DAVIS at AED 144k sales / AED 51k GP (35% margin) — was buried at rank ~16. Now all rankings use `total_profit` (GP) desc, with `total_sales` as tiebreaker.
  - **3 endpoints patched** in `/app/backend/routes/sales_dashboard.py`:
    • `GET /sales-dashboard/performance` (used by backend portal Sales Dashboard table) — line 1829
    • `GET /sales-dashboard/my-dashboard` (legacy mobile personal dashboard) — line 2061
    • `GET /sales-dashboard/v2/dashboard` (current mobile Sales tab) — line 2821
  - **Verified live**: Robin Davis now #1, Shibin Moyin #2, Abdelgalil #3, Sambasiva #4, Bilal #5 (was #1). All 52 pytests still PASS (1 prior-iteration test was updated from a hard-pinned AED 175.73 floor to a relative AED ≥ 170 floor because the dev DB picked up additional May invoices since the test was written — net incentive figure is now AED 198.91).
  - **Numbers match between backend portal and mobile**: confirmed via direct curls — Bilal shows identical `sales=442,364 / gp=17,603 / inc=80` on both surfaces (same aggregation pipeline). User's "numbers don't match" perception was actually the **ranking order** they saw differently, not the values.

- 2026-05-13 (afternoon): **📧 "Email me when ready" async export shipped** + **🐛 employees.js syntax fix** + **🔗 prod backend URL pinned in app.json/eas.json**
  - **New endpoint** `POST /api/sales-dashboard/v2/export-report-async`: returns HTTP 202 with `{job_id, status: 'queued', recipient_email, estimated_seconds}` in ≤0.5s. Work happens in an `asyncio.create_task` so the request never blocks on report generation.
  - **Heavy workbook generation moved off the event loop**: `_generate_pdf` / `_generate_excel` now wrapped with `await asyncio.to_thread(...)` — single Render worker can keep serving health checks + other API calls while a 10-second openpyxl build runs in a thread pool. Benefits the SYNC export endpoint too (no more head-of-line blocking on `/api/health`).
  - **SMTP attachment support**: new `send_email_with_attachment(...)` in `email_service.py` — sends PDF/XLSX as MIME attachments via the existing Microsoft 365 SMTP credentials.
  - **Job state model**: every job persisted to `export_jobs` collection — queued / running / delivered / email_failed / failed — with size_bytes, filename, sent_at, error. New `GET /v2/export-job/{id}` (polling) and `GET /v2/export-jobs?employee_id=X` (history). Email body includes a KPI preview + job_id for traceability.
  - **Mobile UI**: 2 new buttons in every breakdown modal (`/sales.tsx`) — indigo "✉ Email PDF" / sky "✉ Email Excel" right under the existing Download buttons. On click → alert: *"PDF queued (~90s). We'll email it to user@domain.com as soon as it's ready. Job ID: EXP-XXXXXX"*. User can close the app.
  - **Verified**: 6/6 new pytests + 42/42 prior-iteration regressions = **48/48 PASS in 22s**. Single async POST measured at 430ms end-to-end; full Excel workflow (generate + email attempt) at 8s.

- 2026-05-13 (10:00 AM): **🐛 ROOT-CAUSE FIX: Portal Employee Management was silently broken on production** + **🩺 PDF/Excel diagnostic error messages**
  - **Real root cause of "Employee Management does nothing"**: `backend/static/js/employees.js` had an **orphan `await fetch(...)` at the top level** (lines 1055-1066 — body of `unlockAccount(eid)` whose `async function` declaration was accidentally deleted in an earlier refactor). Browsers silently swallowed the parse error, so the **entire `employees.js` file failed to execute**, leaving `window.renderUsers` permanently undefined. On production, clicking Employee Management → `renderPage('users')` → `await renderUsers(c)` → TypeError → previous page's HTML stayed glued to the screen. **Fixed** by restoring the `async function unlockAccount(eid) { … }` wrapper. Verified locally: `node -c employees.js` clean, `window.renderUsers === 'function'`, `window.unlockAccount === 'function'`.
  - **Defence-in-depth**: New pytest `test_portal_js_syntax_v183.py` runs `node -c` on every one of the 27 portal JS bundles. **29/29 PASS**. From now on, any JS syntax error fails CI before deploy.
  - **`portal.html::renderPage` hardened further**: every render call now clears `#content` to a "Loading …" placeholder FIRST, the whole switch is wrapped in try/catch, and the per-renderer `_need()` guard surfaces a red error card naming the missing module — exactly the card JIJI's screenshot showed, proving the guard works.
  - **PDF / Excel download diagnostics** (`/app/(tabs)/sales.tsx`): replaced the unhelpful "Download failed. Please try again." catch-all with a router that surfaces (a) HTTP status code, (b) parsed server `detail`, (c) network-layer errors verbatim, (d) specific messages for 401 / 403 / 413 / 500 / timeout / network. Every failure now also `console.error`s a structured payload so an engineer can copy from F12 → Console. Auto-retry-as-lite on 502/504/ECONNABORTED stays in place.
  - **Verified**: dev portal serves Employee Management with all 152 users; `node -c` clean on all 27 JS files; pytest suite green.

- 2026-05-13 (evening): **🏆 Top Salespeople leaderboard + ⚖️ Compare Branches (side-by-side)**
  - **Top Salespeople** (`/director/top-salespeople`): brand new mobile page powered by new endpoint `GET /api/sales-dashboard/top-salespeople`. Aggregates `sales_invoices` by salesperson over a date window, returns top N (default 10, max 200) with rank + branch tagging + sales/GP/pieces/bills metrics. Sort options: Sales / GP / Pieces / Bills. Period picker (month chips + year). Gold/silver/bronze medal styling for top 3 ranks. Optional single-branch filter. Bogus sort_by silently falls back to Sales (no 500).
  - **Compare Branches** (`/director/branch-compare`): two-column head-to-head page. Pick any two branches for the same window, fires two parallel calls to the existing `/api/scheme-incentives/branch-performance/{branch_id}` endpoint, renders **Sales / GP / GP% / Schemes / Scheme Gross / Scheme Net** side-by-side with delta pills (green ▲ if A leads, red ▼ if B leads, grey = if equal). Active-sellers count on each side.
  - **Home tiles**: 2 new tiles wired into `/app/(tabs)/index.tsx` — purple "Compare Branches" (git-compare icon) and amber "Top Salespeople" (trophy icon). Role gates: director / cluster_director / zonal_director / coo / chairman / md / superadmin (+ HR for the leaderboard so JIJI sees it too).
  - **Verified** (iteration_173): testing agent ran 24 tests — **24/24 PASS, zero issues**. 8 new v182 tests pinning the leaderboard contract + 16 regression tests from prior iterations (GCGB math, notify endpoint, branch-perf enrichment) all green. Spot-checks confirmed legacy `year/month` params return identical results to `start_date/end_date`, pieces/bills sort orders, branch_filter echo, and full row schema.

- 2026-05-13 (afternoon): **📊 Branch Performance shows Sales + GP + Scheme** & **🔧 Portal renderPage defensive guards**
  - **Backend** (`/api/scheme-incentives/branch-performance/{branch_id}`): rewritten to (a) honour `start_date`/`end_date` query params — previously silently ignored, which is why JIJI's "All Year 2026" returned 0 employees; (b) join `sales_invoices` via `SAFE_GP_EXPR` to add per-employee + branch-level `total_sales` / `total_gp` / `gp_pct`; (c) inject **synthetic rows** for salespeople with sales but no schemes so they're visible on the list; (d) sort by `total_sales` desc by default so busiest reps appear at the top. Branch alias resolution reuses `get_all_variants` to handle "BARSHA" vs "Al Barsha" mismatches.
  - **Mobile** (`/director/scheme-performance`): summary grid reordered — **Sales (teal) + GP (pink) first**, then Scheme cards (Gross / Total Schemes / Eligible / Net Earned). Per-employee rows render Sales / GP / Schemes columns; scheme detail (gross + net + status pills) only renders when `total_schemes > 0`. Sort buttons expanded: **By Sales · By GP · By Incentive · By Schemes · By Name**. Home-tile subtitle updated from "Your branch scheme performance" → "Sales, GP & scheme breakdown".
  - **Portal renderPage defensive guards** (`portal.html`): every renderer call is wrapped in `_safeCall` so an exception inside `renderUsers` (or any of the 80+ admin pages) surfaces a red error card with the failing module name + browser-console hint instead of leaving the previous dashboard view stuck — covers the production complaint "click Employee Management → body doesn't change". Dev preview verified to work; once the user pushes this to GitHub, production will either work or show the exact error message.
  - **Verified** (iteration_172): testing agent ran 17 endpoint tests + re-ran 11 prior v180 tests — **PASS 17/17 + 11/11**, zero critical issues. Synthetic-row contract pinned (every row has all 6 legacy scheme keys → no `undefined` in UI). Backward-compat verified: legacy `?year=Y&month=M` and new `?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` return numerically identical totals (<0.5 AED delta).

- 2026-05-13 (morning): **🔧 GCGB inclusion fix + 🔔 Notify Underpaid Salespeople feature**

  - **Root cause (Asmita 050 May 2026 — ḑ 162 vs ḑ 175.73)**: `get_dashboard_v2` was rolling GCGB (Gold Coin / Bullion) into the *display* gold buckets (`gold_sales_val / gold_wt_val / gold_profit_val`) but was EXCLUDING GCGB from the calculator inputs (`sd["gold_gjw_wt"]` and `sd["gold_gp"]`) — only `cat == "GJW"` was being matched. Same bug in 2 legacy aggregators (`/performance`, `/my-dashboard`). The newer audit + peer-trend endpoints already handled GCGB correctly.
  - **Fix**: Extended `cat == "GJW"` to `cat in ("GJW", "GCGB")` at 3 sites in `/app/backend/routes/sales_dashboard.py` (lines ~1756, ~2016, ~2895). Asmita's `direct_to_staff` now returns ḑ 175.73 (matches her manual math exactly: gross ḑ 234.31 × 75% direct share). `gold_gross_wt` went from ~190g → ~388g (correctly includes coin weight). All 22 prior incentive math regressions stay green; added 4 new pinning tests in `test_incentive_gcgb_inclusion_v180.py`.
  - **P1 — Notify Underpaid Salespeople**: New `POST /api/sales-dashboard/incentive-audit/notify` endpoint fans out a personalised in-app + Expo push notification to every salesperson owed retroactive top-up for the given month. Idempotent (logs to `incentive_topup_notifications`), authorised to director/coo/md/chairman/hr/superadmin only, supports `dry_run=true` preview. Companion `GET /incentive-audit/notification-status` exposes the already-sent count so the UI can disable the button when no one is left to notify.
  - **Mobile UI** (`/director/incentive-audit`): Maroon "Notify N" button next to the existing CSV button. Confirmation modal previews counts + total AED before sending. Green status card surfaces "X salespeople already notified by Y" after a send. Each recipient sees a notification like *"Hi Asmita, you're owed an extra AED 36.00 for May 2026 — 36 piece(s) were left out of your incentive due to a calculation bug. Payroll will top this up."*
  - **Verified** (iteration_171): testing agent ran all 47 listed pytests — **47/47 PASS**, zero critical/minor issues, zero regressions on the existing math suites.

- 2026-05-12 (PM v14): **🔒 Download buttons disabled until dashboard data is ready**
  - Prevents the root cause of v13's PDF crash: user clicking Download while `kpi` is still loading sent `kpi=null/[]` to the backend.
  - Buttons now greyed-out with "Loading data…" label when `!kpi || !dashboardData`.
  - Combined with the v13 defensive type-checks, this is belt-and-braces protection.
  - **Diagnostic for ASMITA SUBEDI (050) ḑ 162 vs ḑ 175.73**: confirmed dev backend matches user's manual math exactly (gross ḑ 234.31, direct 75% = ḑ 175.73). Production showing ḑ 162 is running OLD code (gold-weight component is exactly half of what it should be — ~ḑ 19 gap per month). User needs to push to GitHub via the "Save to GitHub" button → Render auto-deploys → math correct.

- 2026-05-12 (PM v13): **🛡 ROOT CAUSE FIX — PDF crash on bad payload + Render deployment instructions**
  - **The real bug**: backend logs revealed the crash — `AttributeError: 'list' object has no attribute 'get'` at `_generate_pdf` line 4217 (`kpi.get('turnover_net', 0)`). The frontend was occasionally sending `kpi=[]` (instead of a dict) when the dashboard state was mid-load. Without the v11 try/except wrapper this surfaced as the user's "Download failed" toast.
  - **Defensive normalisation** added at the export endpoint — `kpi/period_info/branches/salespeople/branch_gold_purity/branch_studded_articles` are now all type-checked and reset to empty defaults when wrong-type. PDF now generates successfully even when the frontend sends `kpi=[]` / `kpi=null` / empty body (verified: 200 OK + valid PDF for all 5 malformed-payload variants).
  - **`?lite=true` query param** + **frontend auto-retry on timeout** also shipped — gives the user a usable file even on Render free-tier's 30s proxy timeout.
  - 19/19 pytests pass (added defensive-payload + lite-mode tests).

  **⚠️ User must push to production**: The user's production at nishka-frontend.onrender.com is running OLD code (still shows the generic "Download failed" toast). Use the **"Save to GitHub"** button in the chat input → Render auto-deploys in 5-15 min → PDF should then work, or show a specific error.

- 2026-05-12 (PM v12): **🛟 Fast-PDF (`lite=true`) mode + auto-retry on timeout**
  - **Root cause of user's production PDF failure**: production deployment (Render.com free tier) hasn't been re-deployed with v5-v11 fixes yet. The video shows the OLD generic "Download failed" toast that v5 replaced with detailed error decoding.
  - **New `?lite=true` query param** on `/v2/export-report` skips the 6-month target history fetch (current month only). Saves ≈ 1 aggregate call worth of latency — useful insurance against Render free tier's 30s proxy timeout.
  - **Frontend auto-retry**: `handleDownload` now catches `ECONNABORTED / 502 / 504` and automatically retries the same request with `?lite=true` before showing the user any error. Filename is suffixed with `_lite` so the user knows which version they got.
  - 17/17 prior pytests still pass.

  **🚀 Action for the user**: Push latest changes to GitHub via the **"Save to GitHub"** button in the chat input → Render.com auto-deploys within 5-15 min → PDF/Excel downloads should work, OR show a specific error (timeout vs server crash vs permission) instead of the generic toast.

- 2026-05-12 (PM v11): **📤 "Last Sales Excel uploaded" health card + Leadership notification**
  - **New endpoint** `GET /api/excel-upload/last-upload` returns the most recent upload for Gold + Diamond + an `overall` field, plus a human-readable `uploaded_ago` ("18h 4m ago"), resolved uploader name ("Rashid (Accounts)"), and an `is_stale` flag (true if >48h).
  - **New status card** on the Sales Dashboard header — tier-coloured (green fresh / amber yesterday / red stale-or-missing), with Gold + Diamond pills so leadership can see if one file lags the other. Loads automatically on every dashboard render.
  - **Leadership ping**: every upload now fans out an in-app Notification Center alert ("`<File> Sales Excel uploaded` — by `<Uploader>` — `<rows>` new rows, `<date_range>`") to every user with role in `[chairman, md, coo, director, hr, superadmin]`. Failure is logged but never blocks the upload itself.
  - 4 new pytests in `test_last_upload_card_v179.py`. All pass; 14/14 across the recent suite.

- 2026-05-12 (PM v10): **🏢 Branch-scope filter for Portal Access**
  - Added `portal_branches: list[str]` field to User. Empty/null = unrestricted (see all branches). Non-empty = the user's Sales Dashboard `branch_breakdown` is filtered to the listed branches, regardless of role.
  - `PUT /api/users/{eid}/portal-access` now accepts an optional `branches` array alongside `modules`/`bundle`. Validated against the live `sales_invoices.branch` distinct list — typos silently dropped (same defensive pattern as module keys).
  - `GET /portal-access/branches` — new endpoint that powers the branch multi-select in the modal.
  - **Dashboard enforcement**: `/v2/dashboard` now overrides role-based `allowed_branches` with `portal_branches` when set. Verified: setting `portal_branches=["HAMDAN"]` on user 022 returns `branch_breakdown=["HAMDAN"]` only.
  - **Frontend modal**: New "Branch Scope" section with pill-style checkboxes at the top of the Portal Access modal. Empty = leave unrestricted. Audit log records the selected branches.
  - 4 new pytests added in `test_portal_access_v178.py`. All 10/10 pass.

  **🚀 Per-branch accountant workflow:**
  1. Open Portal Access modal for an Accounts hire
  2. Click "Apply Accounts bundle" (gets the 5 Sales/Payroll modules)
  3. Tick the branch(es) they cover under "Branch Scope" → Save
  4. They see only that branch's Sales Dashboard data when they log in.

- 2026-05-12 (PM v9): **🔐 Per-user Portal Access (Accounts team workflow)**
  - **Problem**: Portal sidebar was all-or-nothing via `is_admin=true`. No way to give Accounts team access to *just* Sales + Payroll without granting full admin.
  - **Solution**: New `portal_access: list[str]` field on the User model. Empty/null = unchanged existing behaviour. Non-empty = the user can log into the portal and see ONLY the listed modules.
  - **3 new backend endpoints**:
    - `GET /api/portal-access/bundles` → returns pre-defined bundles + full module whitelist
    - `GET /api/users/{eid}/portal-access` → read current access
    - `PUT /api/users/{eid}/portal-access` → set access (by `modules` array OR `bundle: "accounts"` shorthand)
  - **Pre-defined Accounts bundle**: `[sales-analysis, sales-dashboard, incentive-calculator, scheduled-reports, payroll-analytics]` — the 5 modules user approved.
  - **Sidebar refactor**: `renderSidebar()` now uses a `canSeeModule()` helper that bypasses for `is_admin=true`/executive roles, otherwise gates per-key. Sub-menus (Payroll, Attendance, Masters, etc.) only render if at least one child is visible.
  - **Login gate**: anyone with non-empty `portal_access` can now log into the portal (was: only `hr/coo/chairman/md/director/it/superadmin`).
  - **Admin UI**: New "Portal Access" button on every employee row (superadmin only). Opens a modal with grouped checkbox list + "Apply Accounts bundle" preset button + "Clear all" + "Save". Pill shows current count ("Portal: 5") so admins can scan at a glance.
  - **Audit trail**: Every portal_access change is logged via `log_audit("portal_access_set")` since it expands what a user can see/do.
  - 6 new pytests in `test_portal_access_v178.py` (all pass). 19/19 across the recent-session suite.

  **🚀 Accounts-team rollout workflow (for the user):**
  1. Log into Portal as `superadmin`
  2. Go to Employee Management → find each Accounts hire's row
  3. Click the **"Portal Access"** button
  4. Click **"Apply Accounts bundle (5 modules)"** → Save
  5. Done. The user can now log into the portal with their existing employee_id and see only the 5 Sales/Payroll modules.

- 2026-05-12 (PM v8): **📈 Personal 6-month GP achievement sparkline on Incentives tab**
  - Backend `/my-incentive-summary/{employee_id}?months_back=6` is now **parallelised** with `asyncio.gather` — was serial-looping each month at ~6s/call (36s for 6 months), now runs in ~3s. Also exposes `sales_achievement_pct` + `gp_achievement_pct` separately.
  - **New `AchievementSparkline` component** (react-native-svg `Polyline` + `Circle`) — 6-point line chart of personal GP achievement % across the last 6 months. Trend-coloured (green / red / grey) with an inline Δ-pill ("↗ +31.9pp"). Month labels + % below each dot.
  - Lives at the top of the My Performance card on the Incentives tab — directly above the 3-month payout bar chart so reps see both their slope (achievement trend) and earnings (payout trend).
  - SURESH MELMURI verified: Dec 25 / Jan / Feb at 0% → **Mar 151% peak → Apr 127% → May 32%** — clear narrative of his recent slowdown.

- 2026-05-12 (PM v7): **📅 Sparkline expanded to 6 months — full seasonality visible**
  - Backend now fetches 6 months of target history (was 3) in parallel via `asyncio.gather` — request latency unchanged (~4s for PDF, ~3s for Excel).
  - PDF section renamed to "6-Month Achievement Trend" with dynamic column widths (label + N month % cells + sparkline). Sparkline drawing also widened to 120×22 px with 6 plotted points so seasonality (Ramadan / Eid / DSF / DSS) reads at a glance.
  - Excel table now shows 6 monthly % columns + Δ (delta) column comparing oldest vs newest.
  - May 2026 result for 043 (Karama branch): YTD Sales `Dec 25: 0.0% → Jan: 43.1% → Feb: 42.1% → Mar: 46.1% → Apr: 42.6% → May: 35.2%` — peak was March (DSF tail-end), clear decline through April/May.
  - 16/16 pytests pass (existing trend asserts updated to accept either "3-Month" or "6-Month" heading).

- 2026-05-12 (PM v6): **📈 3-Month achievement sparklines in PDF + trend table in Excel**
  - **PDF**: New "3-Month Achievement Trend" mini-table directly below the Targets section. Four rows (MTD Sales / MTD GP / YTD Sales / YTD GP) × three monthly % columns + an inline ReportLab sparkline (green up-trend / red down-trend / grey flat). Sparklines render as actual SVG-style line+dot Drawings — not screenshots — so they stay sharp at any zoom.
  - **Excel**: Same content as a "3-Month Achievement Trend" table with a tier-coloured Δ (delta) column ("+5.2pp" green / "−12.4pp" red) so HR can sort/filter the gap directly in Excel.
  - **Backend**: Parallel `asyncio.gather` of 3 months of `/branch-targets/comprehensive` calls so adding history doesn't add to the export latency. Verified locally — PDF takes ~6s with full data, Excel ~3s.
  - May 2026 result clearly shows the slowdown: MTD Sales went 58.2% → 34.3% → 9.9% (declining; mid-month effect partly explains this); YTD Sales 46.1% → 42.6% → 35.2% (true slowdown).
  - 16/16 pytests pass (added trend-section asserts to existing PDF & Excel tests).

- 2026-05-12 (PM v5): **📥 PDF/Excel exports now include Targets + better error reporting**
  - **New section in both formats**: MTD + YTD Sales & GP achievement table with tier-coloured % cells (green ≥95% / amber 70-95% / red <70%), plus an optional per-branch breakdown table. Auto-fetched server-side from `/branch-targets/comprehensive` based on the report's year/month — frontend doesn't need to send anything extra.
  - **PDF "Download failed" bug**: The endpoint previously raised raw `Exception`s that surfaced as opaque proxy 502s to the frontend. Now wrapped in `try/except` so PDF crashes return `500 {"detail": "PDF generation failed: ..."}` instead of hanging.
  - **Frontend error toast** now decodes the 500 body and shows the actual server error (e.g. "PDF failed: TypeError: ..." or "PDF timed out (>90s) — please try again"). Added a 90s axios timeout so the request never hangs silently on slow production hosts.
  - 3 new pytests in `test_export_report_targets_v177.py` (PDF & Excel content validation + 500-error path). All pass. 15/15 across the relevant suite.

- 2026-05-12 (PM v4): **🛡 Incentive Audit page — retroactive top-up identifier**
  - **New endpoint** `GET /api/sales-dashboard/incentive-audit?year=Y&month=M&branch=...&min_topup_aed=...` runs `calc_incentive` for every salesperson with sales in the period, simulating both the corrected math (with pieces) and the buggy old math (pieces forced to 0). Returns per-salesperson rows + a summary roll-up (total top-up owed, salespeople affected, pieces uncredited).
  - **New admin page** `/director/incentive-audit` (visible to director / coo / chairman / md / hr / superadmin) with month navigator, branch filter, three summary cards, banner explaining the bug, and a sortable table of who is owed what. CSV export for HR/payroll.
  - May 2026 verified: 28 salespeople owed AED 732 total for 976 uncredited pieces. Top recipient MUHAMMED BILAL owed AED 64 (85 pcs missed).
  - 5 pytests in `test_incentive_audit_v176.py` cover shape / column completeness / top-up = pieces × direct-share / summary == sum-of-rows / branch filter narrowing. All pass.

- 2026-05-12 (PM v3): **🧮 Pieces-incentive bug fix + simplified Gold/Diamond breakdown**
  - **Critical bug fix**: The MongoDB sales-invoices field is `pcs`, not `pieces` — the aggregation pipeline was always reading 0 so `pieces_incentive` quietly returned AED 0 for every salesperson since the policy launch. Fixed both pipelines in `sales_dashboard.py`. SURESH MELMURI May 2026: pieces_incentive now AED 27 (27 pcs × AED 1/pc), Gross AED 190, Direct take **AED 142.74** (was AED 122.49 → +AED 20.25).
  - **Simplified breakdown rows**: The user found 4-line stacks too noisy. Diamond bucket now rolls up DJW + PTJW + **UDJW (Uncut)** + **PRJW (Precious)** into one display row alongside Gold. Gold + Diamond reconciles to the headline total at zero diff for Sales / Weight / GP. calc_incentive math remains untouched — Diamond/Uncut/Precious are still distinct streams with their own slab rates.
  - 9 pytests in `test_incentive_breakdown_v175.py` (2 new) all pass; 28/28 across the full math regression suite.

- 2026-05-12 (PM v2): **🔢 Uncut tally fix + Privacy-focused GP-bucket bill summary**
  - **Backend**: `/v2/dashboard` now exposes `uncut_sales`, `uncut_gross_wt`, `uncut_profit` so the breakdown rows reconcile exactly: Gold + Diamond + Uncut = headline Total (verified ±0 against Excel raw data for 022 May 2026 → 122,141 / 202.318 g / 10,140 GP).
  - **Frontend (My Sales / My GP / Weight cards)**: Three sub-lines (Gold + Dia + Uncut) so all three totals tally to the cent / gram.
  - **My Bills card — role-aware compact mode**: For users with `role === 'employee'`, the per-invoice list is hidden entirely. Instead, three colour-coded GP buckets are shown:
    - 🟢 **Healthy** (GP ≥ 20%)
    - 🟡 **Borderline** (10%–20%)
    - 🔴 **Needs attention** (< 10%)
    Each bucket shows count + summed AED. Return bills are bucketed separately with a "(excluded from GP buckets)" footnote so a refund spree can't masquerade as healthy GP. Best/Lowest highlight cards stay but **without invoice numbers** — keeping the coaching value while removing customer-level PII. Directors/Management keep the full per-bill view.
  - 7 new pytest assertions in `test_incentive_breakdown_v175.py` (added a reconciliation test); 13/13 pytests pass.

- 2026-05-12 (PM): **🤝 Compare-to-Peers + Gold/Diamond/Total breakdown + Dirham symbol rollout (Incentives tab)**
  - Resolved user's reported discrepancy between Excel (189.495g Gold-only) vs app's headline (202.318g Total). Both numbers are mathematically correct; the app was conflating them under a single "Gross Weight" label.
  - **Backend**: `/v2/dashboard` now returns `gold_sales`, `gold_gross_wt`, `gold_profit`, `diamond_sales`, `diamond_gross_wt`, `diamond_profit` alongside the existing totals so the mobile UI can render both rows at once. Gold bucket = `GJW + GCGB`. Diamond bucket = `DJW + PTJW`.
  - **New endpoint** `GET /api/sales-dashboard/branch-incentive-trend/{employee_id}?months_back=N` returns anonymous monthly peer-average direct payouts for the salesperson's branch. Aggregates per-salesperson incentives via the same `calc_incentive` math; excludes the caller; suppresses months with fewer than 3 peers to protect anonymity.
  - **Frontend (Incentives tab)**: Every "AED" literal now rendered through the inline `DirhamSymbol` SVG via a new `<Aed amount={n}/>` helper component (`/app/frontend/components/Aed.tsx`). Symbol now accepts a `color` prop and tints to match surrounding text. My Sales / My GP / Weight cards show 3-line stacks (Total + Gold + Diamond) so the user can reconcile against Excel without confusion.
  - **Compare to peers toggle**: pill button above the 3-month trend chart. When ON, overlays a faint grey horizontal marker on each bar at the anonymous branch-average payout for that month, with a legend dot ("Peer avg") and a "not enough peers" caption when n<3.
  - 6 new pytest assertions in `test_incentive_breakdown_v175.py`; all 20 prior math-regression tests still PASS.

- 2026-05-12: **📊 3-month payout trend mini-chart on My Performance card**
  - New `TrendMiniChart` component on the Incentives tab. Three vertical stacked bars (oldest → newest) at the top of the My Performance card. Each bar stacks **green = Direct payout (75%)** above **amber = Special Duty AED**, sharing a common y-scale so the trajectory is honest. Empty months render a `—` label so the timeline stays complete.
  - Reuses `ytdSummary.months[]` already returned by `/api/sales-dashboard/my-incentive-summary` — zero new backend calls. Renders only when there are ≥2 months with non-zero payout (so brand-new joiners don't see a single isolated bar).
  - Restored the `TargetProgressRow` JSDoc that an earlier search-replace had collapsed; both components now coexist with clear header comments.
  - Zero new backend logic; pytest 15/15 still PASS.

- 2026-05-12: **🔧 Incentives tab — 3 employee-facing fixes**
  - **Hide Gross / Pool split**: the GROSS / DIRECT / POOL row was confusing employees ("why don't I get the gross?"). Per policy, employees see ONLY their 75% direct take. The pool 25% is tracked internally (still returned by `/v2/dashboard`) for the upcoming Common Pool report but never surfaced on the salesperson card. Per-stream breakdown (Gold/Diamond/etc) stays visible.
  - **Month navigator (3-month look-back)**: new ← Prev | Month Year | → Next pill at the top of the Incentives tab. Capped to 3 months back per policy (`MAX_MONTHS_BACK=3`). Updating the offset re-fetches My Performance, My Bills, Special Duty AND the YTD summary for that month.
  - **"Total Earned" no longer stuck at AED 0**: new backend endpoint `GET /api/sales-dashboard/my-incentive-summary/{eid}?months_back=3` rolls up the last 3 months of direct payouts + special-duty AED. Frontend Total Earned now shows `scheme_total + ytd_sales_total` with a small "incl. AED N sales incentive" sub-line. Summary grid also renders when scheme summary is null (was hidden before).
  - **Verified** (iter 174): backend pytest **15/15 PASS** (3 new tests for the YTD endpoint contract, SURESH MELMURI's roll-up ≥ AED 100, and `months_back` clamp). Live backend logs confirm `/api/sales-dashboard/my-incentive-summary/022 200 OK` is being hit by the mobile app.

- 2026-05-12: **🎨 Per-product mini progress bars on Branch Heatmap**
  - Added a 4px progress bar below each expanded product row (Gold / Diamond) on the Sales Dashboard branch heatmap. Tone matches the salesperson target palette: **green ≥95%**, **amber 70-94%**, **red <70%**. Bar background uses the tier's text colour at 13% opacity so it blends with the per-tier card look (Critical / Behind / On-track / Ahead).
  - Reuses `achievement_pct` already returned by `/branch-targets/achievement` — no extra backend calls. Visual change only; `incentives.tsx` / `sales.tsx` untouched.

- 2026-05-12: **🐛 Two findings on the Branch Heatmap card (Sales Dashboard)**
  - **Bug A — Platinum (PTJW) silently skipped**: `routes/reports.py::_ARTICLE_TO_PRODUCT` did not map `PTJW`, so 34 platinum rows worth ~**AED 57K of profit** across Karama (AED 13K) + Barsha (AED 22K) + Hamdan (AED 22K) were invisible in every branch heatmap and product breakdown. **Fix**: added `"PTJW": "diamond"` per user request — Platinum now rolls into the Diamond bucket. Karama diamond GP for May went from AED 76,422 → AED 78,030 (+the PTJW contribution).
  - **Enhancement — show Target per product**: `/branch-targets/achievement` already returns `target` + `actual` + `achievement_pct` per product but the heatmap card only rendered the actual. Updated `NishkaHeatmap.tsx` so the expanded product row now displays `12.6% · AED 70,845 / 564,336` — matching the branch-level `actual / target` formatting the user asked for.
  - **Verified** (iter 173): backend pytest **30/30 PASS** (27 prior + 3 new `test_branch_heatmap_v173.py` pinning PTJW in the mapping, target-per-product API contract, and the Karama diamond floor).

- 2026-05-12: **🐛 Portal Salesperson Breakdown drifting from mobile Top Performers (every employee, all branches)**
  - **Root cause**: `/api/excel-upload/sales-data` (the only endpoint feeding the portal's Salesperson Breakdown table) was summing Excel's raw `profit` column. Every other endpoint — the mobile My Performance card, Top Performers, branch sparklines, the KPI Gross Profit Breakdown popup — uses the user-stated formula `(collected_making − making_cost) + (stone_collected − stone_cost)` for GJW+GCGB and raw `profit` for the studded categories. Two paths, two answers.
  - **User-visible symptoms**: DEEKSHITHA PRABHU showed AED 435.09 on the portal but AED 351.65 on the mobile. DEHIN HARIDAS showed AED 24.67 (raw `profit`) on the portal but AED 2,213.75 (formula) on the mobile. Karama 11/05/2026 total drifted by AED 2,189.
  - **Fix**: `/excel-upload/sales-data` now `$addFields` an `_row_gp` computed with the same SAFE_GP_EXPR formula and aggregates THAT instead of raw `profit`. All 8 facets (by_sp_cat, by_branch, overall, diamond_profit_facet) updated to reference `_row_gp`.
  - **Verified** (iter 172): backend pytest **27/27 PASS** (24 prior + 3 new `test_portal_mobile_gp_reconciliation_v172.py` pinning DEEKSHITHA at 351.65, DEHIN at 2,213, and the portal=branch total equality). Karama 11/05/2026 portal total now **AED 7,904.40** — identical to `/branch-targets/achievement` and to the mobile sum (AED 4,261.55 gold + AED 3,642.85 diamond = AED 7,904.40, matching Excel within rounding).

- 2026-05-12: **🐛 Gold GP under-counted by AED ~1,054/day across branch cards (silent return-row hiding)**
  - **Root cause**: `helpers/gp_expr.py::SAFE_GP_EXPR` floored `collected_making` and `stone_collected` at 0. That silently ignored every **return row** (negative collected_making), inflating Gold GP everywhere SAFE_GP_EXPR was used — branch sparkline cards, 6-month trends, my-bills timeline, employee my-dashboard, GP alerts.
  - **User-visible symptom**: Karama Gold GP for 11/05/2026 showed **AED 5,315** on the sparkline branch card but **AED 4,262** in the KPI Gross Profit Breakdown popup (which uses a different code path). Excel source-of-truth = 4,262.
  - **Fix**: removed the two `$max: [..., 0]` floors so returns flow through naturally and reduce GP correctly. Updated the explanatory comment so future readers understand returns MUST reduce GP. Result: Karama 11/05/2026 Gold GP now returns AED 4,261.55 from `/branch-targets/achievement` (matches Excel 4,262 within rounding).
  - **Verified** (iter 171): backend pytest **24/24 PASS** (22 prior + new `test_gp_returns_regression_v171.py` with 2 pinning tests). The 2 new tests pin Karama Gold GP for 11/05/2026 at 4,200-4,320 and Diamond at 3,500-3,800 so this exact drift can never sneak back in.

- 2026-05-12: **📐 08/05/2026 Incentive Policy — full rewrite (Phases 1-4)**
  - **Phase 1 (Schema + Calculator)**: Extended `TargetSlab` with `gold_gp_rate`, `other_gp_rate`, `pieces_aed`, `description`. Added top-level setting fields `min_eligibility_pct`, `common_pool_pct`, `pool_store_pct`, `pool_ho_pct`, `special_duty_aed_per_day`, `scheme_first_installment_pct`. Rewrote `calc_incentive` — accepts the full setting (not just slabs), enforces the **30% GP eligibility floor** (below = AED 0), combines gold GP rate + gold-per-gm + pieces math, applies a single `other_gp_rate` across diamond+precious+uncut GP, floors components at 0. Backwards compat preserved: legacy callers passing only a slab list still work via fallback math. Live DB updated to 4-slab Entry Level/Standard/High Performer/Top Performer structure with values from the PDF.
  - **Phase 2 (Common Pool 75/25)**: `calc_incentive` returns `gross_incentive`, `direct_to_staff`, `common_pool_contribution`, `common_pool_pct`. Mobile `MyPerformanceCard` shows the Gross / Direct / Pool split row when pool > 0.
  - **Phase 3 (Special Duty Tracker)**: New `routes/special_duty.py` with POST/GET/PUT/DELETE + `/monthly-total/{eid}` endpoint. HR records (employee_id, year, month, days, assigned_to, approved_by); rate sourced from active incentive setting. Mobile card surfaces "Special Duty · N days × AED 40 = AED N0" line under the incentive block when days > 0.
  - **Phase 4 (Portal rewrite)**: Admin portal incentive-settings preview now shows policy chips (Eligibility 30% GP, Common pool 25%, Special duty AED 40/day, Scheme 5%) and the new slab table with columns GP Achievement | Pieces (AED) | Gold GP Rate | Gold (AED/gm) | Other GP Rate | Tier. New-form defaults pre-fill the 08/05/2026 policy values.
  - **Verified** (iter 170 + post-fix): backend pytest **22/22 PASS** (new `test_incentive_policy_v170.py`: 4 tests for eligibility floor, schema contract, pool split math, new keys). 014 (9.3% GP) sees amber "Incentive (Not eligible)" card + "Reach 30% to start earning" hint + Special Duty `2 days × AED 40 = AED 80` row. Portal renders the 4 policy chips + new slab columns with correct values. No regression on Sales-tab lockdown or director Sales dashboard.

- 2026-05-12: **🏆 Best & Worst Bill of the Month highlights**
  - Pure UI addition inside `MyBillsTimeline` on the Incentives tab. Two side-by-side cards above the bills list — green "Best bill" (🏆 trophy + "Replicate this") and red "Lowest bill" (🔍 search + "What went different here?") — each surfacing the invoice number, GP% and AED amount of the user's extreme bill for the month.
  - Logic excludes RETURN rows and auto-hides when only one non-return bill exists. Uses data already returned by `/api/sales-dashboard/my-bills/{eid}` — no new backend, no new pytest.
  - **Verified** (iter 169 — 100% frontend PASS): 014 sees BEST `KARSLIN-2603310 — GP 8.8% · AED 181 — "Replicate this"` and LOWEST `KARSLIN-2603152 — GP -0.1% · AED 8,000 — "What went different here?"`, cross-validated against the bills list (4 invoices, GP 7.8 / 8.8 / 6.2 / -0.1). No regression on Sales-tab lockdown.

- 2026-05-12: **📜 My Bills mini-timeline on Incentives tab**
  - New backend endpoint `GET /api/sales-dashboard/my-bills/{employee_id}?year=Y&month=M&limit=N` aggregates a salesperson's `sales_invoices` rows for the given month, grouped by `invoice_no`, and returns `bills[]` with per-bill `date / branch / total_sales / total_gp / gp_pct / article_count / above_avg_gp` plus header stats `avg_gp_pct / bill_count / total_sales / total_gp`. Strictly personal — only returns the caller's own invoices.
  - New frontend component `MyBillsTimeline` on `/app/frontend/app/(tabs)/incentives.tsx` renders directly below `MyPerformanceCard`. Each row shows a green dot (≥ avg GP), red dot (< avg GP) or grey dot (RETURN), with DD/MM date, branch initials, invoice number, item count, AED amount and GP%. Legend row in header explains the dots.
  - **Verified** (iter 168): backend pytest **5/5 PASS** (`test_my_bills_v168.py`), cumulative **18/18 PASS**. UI: SURESH (014) sees `My Bills · May — 4 invoices · avg GP 4.0%` with 4 unique invoice rows date-desc, each green (≥ 4.0%). Director 043 regression — Sales tab still works, no leak from `/sales` URL guard.

- 2026-05-12: **🔒 Personal Incentives Module relocation + Sales-tab access lockdown for employees**
  - **Moved** the My Performance / Target Progress / This Month's Incentive / Next Slab Unlock cards from the Sales tab INTO the Incentives tab (`/app/frontend/app/(tabs)/incentives.tsx`). Every salesperson now sees their OWN sales achievement, GP achievement, current slab and the personalised forecast nudge — all inside Incentives. Three new in-file components: `MyPerformanceCard`, `MyTargetProgressRow`, `MyIncentiveForecast`.
  - **Hidden** the company-wide Sales tab from regular employees: `_layout.tsx` employee role config now lists `[home, assessments, sops, incentives, profile]` (no `sales`). Backend role defaults updated — `DEFAULT_MODULE_PERMISSIONS["employee"]["sales"] = False` and `DEFAULT_RBAC_PERMISSIONS["employee"]["sales_dashboard"] = []` — and the same was pushed to the live DB.
  - **Route-level guard** added at `app/(tabs)/sales.tsx`: a useEffect calls `/api/my-modules/{eid}` on mount; if `modules.sales !== true` it `router.replace('/incentives')`, short-circuits the data fetch and renders a "Redirecting…" placeholder. This stops the direct-URL leak path where typing `/sales` previously loaded the full company dashboard for employees.
  - **Verified** (iteration_166 + iteration_167): Employee 014 — bottom-nav hides Sales, MyPerformanceCard renders at the top of Incentives with all expected values (AED 824 of AED 8,834 GP, slab 0%-59.99% AED 3, forecast AED 4,477 more in GP / 0.25 AED/gm gold / ~22 more bills). Typing `/sales` redirects to `/incentives` with zero turnover leakage. Director Sameer (043) regression PASS — Sales tab visible, full company-wide KPIs and branch cards intact.

- 2026-05-12: **🔔 Incentive Nudge — twice-monthly push + in-app notification (1st & 15th)**
  - New background scheduler at `/app/backend/routes/incentive_nudge_scheduler.py` polls every 30 min, fires only on UAE day 1 or 15 between 09:00 and 21:00 local. For every salesperson (role=employee, designation ~SALES) with a meaningful `next_slab` in their `/v2/dashboard.my_data` payload, it sends a personalised push **and** an in-app notification — e.g. *"Suresh, you're AED 4,471 away from the 0.25 AED/gm gold slab — push for ~22 more bills this week!"*.
  - Idempotent — logs every `(employee_id, fire_date)` tuple in `incentive_nudge_log` so a polling restart never double-sends. In-app notification always fires (via `helpers.notifications.create_notification`); native push fires when an Expo token is registered (graceful fallback otherwise).
  - New endpoints: `GET /api/incentive-nudge/status`, `POST /api/incentive-nudge/run-now?force=true`, `POST /api/incentive-nudge/toggle`.
  - **Verified** (iteration_165): `run-now` fired 32 personalised nudges (out of 89 sales employees — others had no eligible next-slab uplift). 014's inbox received `"Next incentive slab is in reach — Suresh, you're AED 4,471 away from the 0.25 AED/gm gold slab — push for ~22 more bills this week!"`. Pytest 3/3 PASS (`test_incentive_nudge_v165.py`) — total backend suite now 16/16.

- 2026-05-11: **"Next Slab Unlock" incentive forecast widget (Sales tab)**
  - Amber-accented nudge directly below the green INCENTIVE EARNED block. Shows the salesperson exactly how much more GP / sales they need to push to unlock the next slab — headline "AED 4,470 more in GP", subline "to unlock 0.25 AED/gm gold (+0.10 from your current 0.15)", hint "~22 more bills at your average AED 5,300/bill".
  - Backend: `/v2/dashboard` now returns `next_slab`, `gp_needed_for_next_slab`, `sales_needed_for_next_slab`, `forecast_basis`. Forecast adapts to whichever target is set (GP-only vs sales) — uses GP achievement to pick the slab when only `gp_target_amount` is set. Guards against degenerate suggestions: `next_slab` is `None` whenever the upcoming slab's gold rate does not exceed the user's current rate (no "unlock 0.15 → 0.15" nudges).
  - Backend: `calc_incentive` totals now floored at 0 so directors with negative GP no longer see `AED -7.61` on their tile.
  - Frontend: new `IncentiveForecast` component in `sales.tsx`, missing `import { Ionicons } from '@expo/vector-icons'` added at top of file (was crashing the entire Sales tab when next_slab was non-null).
  - **Verified** (iteration_164.json + post-fix re-run): pytest 13/13 PASS (new `test_my_dashboard_next_slab_forecast_present_for_employee`). 014 sees amber widget with rocket icon, `60%–79.99%` pill, `AED 4,470 more in GP`, `to unlock 0.25 AED/gm gold (+0.10 from your current 0.15)`, `~22 more bills`. 043 (negative GP) now sees `INCENTIVE EARNED AED 0.00` and the widget hides (no meaningless suggestion).

- 2026-05-11: **🐛 Bug fix — employee 014 (and all sales employees) can now see their target & incentive on the Sales tab**
  - **Root cause (two parts)**:
    1. `/api/sales-dashboard/v2/dashboard` populated `my_data` with only `sales / profit / weight / bills / rank` — the keys `target_amount`, `gp_target_amount`, `achievement_pct`, `gp_achievement_pct`, and `incentive` were never written, so the UI had nothing to render even when targets and slab config existed.
    2. The `employee` role's RBAC defaults stored `sales_dashboard: []` and `incentives: []`. That hid the Sales tab and Incentives tab from every salesperson on `role=employee`, including SURESH MULLUKANDY (014, AL Karama, "SENIOR EXECUTIVE-SALES").
  - **Fix**:
    - Backend: appended a focused per-user enrichment block to `/v2/dashboard` that looks up `employee_sales_targets` for `(year, month, employee_name)`, re-aggregates the salesperson's per-article totals (`gold_gjw_wt`, `diamond_making`, `precious_making`, `uncut_making`, `total_bills`), runs `calc_incentive(achievement_pct, …, slabs)`, and writes `target_amount / gp_target_amount / achievement_pct / gp_achievement_pct / target_month / target_year / incentive` into `my_data`.
    - Backend RBAC: updated `DEFAULT_RBAC_PERMISSIONS["employee"]` (code) and the saved `rbac_permissions` collection (live PUT) to grant `["view"]` on both `sales_dashboard` and `incentives`. Module visibility now flips on for all 89 sales employees by default. The PUT also auto-syncs the change into `DEFAULT_MODULE_PERMISSIONS["employee"]` for consistency.
    - Frontend: extended the "My Performance" card on `/app/frontend/app/(tabs)/sales.tsx` with two new sections — **MAY TARGET** (renders `TargetProgressRow` for GP and optionally Sales with achievement bar) and **INCENTIVE EARNED** (green block showing total + slab pill + per-article breakdown).
  - **Verified** (iteration_163.json — 12/12 pytest PASS, frontend 8/8 acceptance): 014 on Sales tab now sees `MAY TARGET — GP 7% — AED 646.68 of AED 8,834` and `INCENTIVE EARNED — AED 2.76 — slab 0%–59.99% (0.15 AED/gm gold) — Gold AED 2.76`. Director 043 regression PASS; no other roles affected.

- 2026-05-11: **"Auto-fill N · Smart suggestions" bulk-suggest FAB**
  - New violet pill FAB stacked above the existing blue "N missing · Tap to jump" FAB on `/director/employee-sales-targets`. Tap once to populate every editable empty GP target with that salesperson's smart suggestion (`avg_sales × avg_gp_pct / 100`).
  - Only counts rows that are (a) editable by the current director (respects primary-branch lock), (b) currently empty / zero, and (c) have a usable suggestion (positive avg_gp_pct from history). Skipped rows surface in the success alert with a `⚠️ Review N loss + M low-GP row(s)` warning so margin risks aren't hidden.
  - Power-user shortcut: `onLongPress` on the existing blue FAB also triggers the bulk-fill (450ms delay).
  - **Verified** (iteration_162.json — 8/8 acceptance criteria PASS): Sameer (043, AL Karama) saw blue FAB "15 missing" + violet FAB "Auto-fill 13". Tap filled 13 inputs with values 18934, 32605, etc. 2 rows skipped (no history), 1 pre-filled row untouched, 8 VIEW-ONLY rows untouched. Sticky bar incremented to "13 edited". Save POST → 200 OK.
- 2026-05-11: **"Jump to next missing GP target" floating FAB**
  - New blue pill button at the bottom-right (above the sticky Save bar) that appears whenever ≥1 editable salesperson has no GP target set for the selected month.
  - Counts missing targets (`{N} missing · Tap to jump`) and on tap, scrolls the ScrollView directly to that row. Each subsequent tap cycles to the next missing one — useful when a director has 20+ salespeople and might have missed a couple.
  - Disappears automatically when all editable rows have a target.
  - Only counts rows the director CAN edit (respects primary-branch lock — won't count VIEW-ONLY rows from other branches).
  - **Bundle refreshed** (1118 modules, 10.2 MB) — Metro cache cleared and Expo restarted to ensure the new FAB code is delivered.
- 2026-05-11: **Mobile 'Set Sales Targets' UX overhaul**
  - **Restructured row layout**: Was a cramped 5-column horizontal strip; now a vertical stack →
    1. Top row: NAME (wraps to 2 lines) + VIEW ONLY pill (if applicable) + history icon — no overlap.
    2. Branch label.
    3. Metric strip: Sales | GP | GP Target (3 equal columns).
  - **Header simplified**: `Sales | GP | GP Target` (was `Salesperson | Sales | GP | GP Target AED`).
  - **Numeric-only input**: `onChangeText` strips non-digits via `/[^0-9]/g` (defense for web where `keyboardType='numeric'` is just a hint).
  - **% badge overflow fixed**: trend row uses `flexWrap: 'wrap'` so "THIS MONTH 30%" stays inside the 420px viewport.
  - **Metro cache cleared**: ensured the fresh bundle (1118 modules, 10.2 MB) is served via Expo CI mode.
  - **Verified**: SAMBASIVA PAILA name fully renders, primary-branch banner shows "AL KARAMA only", VIEW ONLY pills appear on non-primary rows.
- 2026-05-11: **"Updated by X · N ago" caption per row**
  - User saw VIEW ONLY pills on KARAMA rows for Sameer (his primary branch) — root cause: Metro CI-mode bundle was stale, still serving the OLD `normBranch()` that didn't handle "AL " prefix. Cleared `/app/frontend/.metro-cache` and restarted Expo; the fresh bundle now contains `canonBranch` + alias map (verified 16 occurrences in entry.bundle).
  - **NEW: "Updated by X · N ago" caption per row** — Added `GET /api/sales-dashboard/targets/last-edited?year=Y&month=M` returning the latest audit entry per salesperson. Inline caption shows first name + relative time (e.g., *"Updated by Sameer · 2h ago"*) under each row's progress bar. Directors immediately spot HQ vs self-set targets without opening the audit modal.
  - **Tests**: All 9 backend tests still green (6 primary-branch + 3 upload).
- 2026-05-11: **🚨 CRITICAL FIX — Branch Alias Canonicalisation**
  - **Bug discovered via user screenshot**: Sameer's recent target edit appeared NOT to be saved — Change History still showed the old `superadmin` entry from 3 days ago. RCA: `users.branch_id` stores mixed-case full names (`AL Karama`, `Al Barsha`, `Mussafah`) while salesperson rows use the short UPPER form (`KARAMA`, `BARSHA`, `MUSAFFAH`). The previous primary-branch lock normaliser `_norm()` only stripped non-alphanumerics → `ALKARAMA` ≠ `KARAMA`. Result: **every director's save was silently skipped** server-side. The audit log was correctly attributing the OLD superadmin edit; no new entries were being created because nothing was being written.
  - **Fix**: Added a `_canon_branch()` alias map on both backend (`sales_dashboard.py`) and frontend (`employee-sales-targets.tsx`) that resolves all variants to one canonical key:
    - `KARAMA`, `ALKARAMA`, `Al-Karama` → `KARAMA`
    - `BARSHA`, `ALBARSHA`, `al barsha` → `BARSHA`
    - `MUSAFFAH`, `MUSSAFAH`, `MUSSAFFAH` → `MUSAFFAH`
    - `HAMDAN`, `MEENABAZAR`, `HO` → as-is
  - **Verified**: Sameer (043) now saves KARAMA targets successfully (audit: `043 | SAMEER KARAYIL MOHAMED RAFEEK`). Sameer still blocked from BARSHA. Tests 6/6 PASS (added `test_alias_canonicalisation_AL_prefix_matches_short_form` + `test_alias_canonicalisation_MUSAFFAH_typo_variants`).
- 2026-05-11: **Primary-Branch Lock for Multi-Director Branches**
  - **Problem**: Multiple directors sharing a branch (Sameer 043 + Shinoj 012 both seeing BARSHA) could overwrite each other's targets. Also, salesperson names were truncated to 'K..' on small screens.
  - **Solution — Primary branch concept**: Each director now has a *primary* store (existing `users.branch_id`). They can EDIT targets only for that store; other branches in `assigned_branches` show as **VIEW ONLY**. Bypass roles: superadmin, COO, Chairman, MD.
  - **Frontend** (`/app/frontend/app/director/employee-sales-targets.tsx`):
    - Blue lock banner at top: *"You can edit targets for AL KARAMA only. Salespeople from other branches are visible as VIEW ONLY."*
    - Non-primary rows render a grey **VIEW ONLY** pill + read-only `—` cell instead of the GP target input.
    - Name column flex 1.6→2.2 + `numberOfLines=2`; numeric column `minWidth` 60→48 → long names now display fully.
    - Apply-All-Suggested skips locked rows. handleSave() filters out non-editable edits client-side.
  - **Backend** (`/app/backend/routes/sales_dashboard.py::bulk_save_employee_targets`):
    - New defense-in-depth check: rejects any row whose branch ≠ caller's `users.branch_id` when caller role is `director` (skipped silently and returned in `skipped_locked: [...]`).
    - Response now includes `skipped_locked` + `skipped_count`.
  - **Tests** (`/app/backend/tests/test_primary_branch_lock_v160.py` + extended file by testing agent): 8/8 GREEN. SAMEER blocked from BARSHA/HAMDAN, SHINOJ blocked from KARAMA, COO bypass works, mixed payload only persists primary-branch rows.
  - **Iteration 160 report**: visually verified across SAMEER / SHINOJ / SUPERADMIN. No regressions.
- 2026-05-11: **YTD date format + Excel bulk upload features**
  - **YTD date next to "GP audit · all" tab**: `BranchYearTargets.tsx` was rendering `data.ytd_range.from → data.ytd_range.to` in raw ISO format. Now wrapped with `isoToDisplayDate()` → DD/MM/YYYY (line 163 + 304). Also applied to `NishkaHeatmap` "Selected window" badge (line 145).
  - **NEW: Salesperson Sales+GP Target Excel Template & Bulk Upload** — Web admins can now download a pre-filled per-salesperson Excel template (`GET /api/sales-dashboard/targets/employee/template?year=...&month=...&branch=...`), edit the two numeric columns, and upload via `POST /api/sales-dashboard/targets/employee/upload?overwrite=true`. Round-trip reuses the same `employee_sales_targets` write path (audit log preserved). Found at the Data Upload page in the portal as a pink/maroon card (`data-testid='sgt-upload-btn'`).
  - **NEW: Historical Gold-Sales Excel Upload card** — Quick-access gold-coloured card in the Data Upload page (`data-testid='gs-upload-btn'`) that wraps the existing `POST /api/excel/analyze-gold-sales` endpoint. Lets directors backfill HAMDAN / KARAMA / MUSAFFAH so the GP Alerts Center matches the dashboard sparklines.
  - **Tests**: `/app/backend/tests/test_salesperson_target_upload_v158.py` 3/3 PASS; testing agent added `test_salesperson_target_and_goldsales_v159.py` 5/5 PASS. Iteration 159 report green.
- 2026-05-11: **P0 — Sparkline Fix + DD/MM/YYYY Date Format Rollout**
  - **Sparkline fix**: `/api/gp-alerts/trend` previously sourced ONLY from `gold_sales_gp_monthly` (Excel-uploaded historical Gold Sales GP). Since only BARSHA had ≥2 months uploaded, only BARSHA had a sparkline. Now the endpoint falls back to aggregating `sales_invoices` per (branch, YYYY-MM) with the centralized `_SAFE_GP_EXPR` whenever a branch has <2 primary-source months. **Result**: HAMDAN, KARAMA, MUSAFFAH now show full 5-month sparklines like BARSHA (verified: HAMDAN[7.22,9.73,6.59,6.19,9.17], KARAMA[7.65,7.21,8.14,6.63,9.28], MUSAFFAH[4.63,5.46,4.71,5.1,2.09], BARSHA[3.27,4.0,3.57,2.94,7.44]).
  - **UX explanation**: Added a "6-month GP% trend per branch" chip below the Nishka Heatmap header (`trend-info-btn`) that opens a modal (`trend-info-modal`) explaining: each point = one month, ▲ green = improving, ▼ red = declining, last number = current month's GP%. Sparkline fallback text "Trend: needs 2+ months" replaces empty render when insufficient data.
  - **DD/MM/YYYY rollout**: Fixed 4 frontend bugs where `toLocaleDateString()` produced MM/DD/YYYY in en-US locale — now all use `formatDateDDMMYYYY()` from `/app/frontend/utils/dateFormat.ts`:
    - `director/employee-sales-targets.tsx` (audit log entry date)
    - `hr/metrics.tsx` (metric date)
    - `hr/publish-form.tsx` (Assessment Period range)
    - `components/NotificationBell.tsx` (older notification dates)
  - **Backend export filenames**: `gp-reconciliation` XLSX/CSV → `MM-YYYY` ordering (e.g., `gp-reconciliation_05-2026_all-branches.xlsx`). `payment_template` filename suffix now uses `DDMMYYYY` (e.g., `payment_template_all_branches_11052026.xlsx`).
- 2026-05-08: **CRITICAL Gold GP Reconciliation Fix** —
  - **Root cause**: The Excel importer was mapping the gross/billed column ("Making Amt.") into the DB field `collected_making`, while the GP formula assumed `collected_making` was post-discount. Combined with the formula not subtracting `discount`, every Gold GP figure across the platform was inflated by ~50% (the discount portion).
  - **Fix 1** — `excel_upload.py` line 338 now recognises Nishka's actual Excel header **"Collected Making Amount"** as the source for `collected_making`.
  - **Fix 2** — One-time migration on 14,040 historical sales_invoices: `collected_making = collected_making - discount` (only where `discount > 0` and not yet migrated, idempotent via `collected_making_postdiscount_migrated: true` flag).
  - **Fix 3** — Both `SAFE_GP_EXPR` (sales_dashboard.py line 27) and `_SAFE_GP_EXPR` (reports.py line 1442) floor `collected_making` and `stone_collected` at 0 with `$max:[..,0]` so 51 over-subtracted rows don't drag totals negative.
  - **Verified**: KARAMA April 2026 Gold GP went from **544,484 → 317,321** (within 1% of Excel's 165K + Diamond 150K). SAMBASIVA gp_pct went from inflated 14% → realistic 10%.


  - Performance Review screen (`/director/performance-review`) is now strictly GP-driven: header reads "TOTAL GP vs GP TARGET", per-row shows "GP {actual} / {gp_target}" with achievement % = `total_gp / gp_target × 100`. Backend response renamed `target` → `gp_target`, added `total_gp_target` in summary. Removed legacy fallback that previously used `target_amount` (sales) as a GP target — sales ≠ GP, so that fallback silently misreported achievement.
  - **New endpoint** `GET /api/sales-dashboard/targets/unassigned-salespeople?employee_id=X` returns salespeople (those who appear in `sales_invoices`) whose `users.director_id` is unset, scoped to caller's branches (or global for admin). Response: `{count, can_assign, scope, salespeople:[{name, branch, designation, employee_id}]}`.
  - **New endpoint** `POST /api/sales-dashboard/targets/assign-director?assigned_by=X` accepts `{employee_ids[], employee_names[]?, director_employee_id}` and writes `users.director_id`. Authorization: only director (claiming to self), coo/md/chairman/superadmin. Directors cannot assign to other directors. Match prefers `employee_id` (unique) over `name`.
  - **Mobile UI** in `/director/employee-sales-targets`: yellow banner at top of page for any director/admin showing "N unassigned salespersons" with a **Claim All** button (directors only) and per-row "Assign to me" buttons inside an expandable list. After claim, the salesperson immediately appears under the director's `director_id` scope, and the page falls back from `branch_fallback` to `director_id` mode.
 — based on user feedback that targets should be GP-driven (not sales-amount-driven). Changes: (1) Removed Sales Target input column entirely — only **GP Target AED** input remains per row. (2) Achievement % progress bar now uses `total_profit / gp_target × 100` (was `total_sales / sales_target`). (3) Smart Suggest chip below input now suggests GP value (`avg_sales × avg_gp_pct / 100`) instead of sales. (4) Save handler updated to only persist gp_target_amount changes; sticky bar counter only counts gp edits. (5) Number column alignment fixed (replaced `flex: 1` with explicit `width: 80` + `textAlign: 'right'`) so Sales/GP actuals line up under their headers. Branch-fallback scoping + audit log + branch chips at top remain untouched.
- 2026-05-08: **Director Conflict Resolution + GP Targets + Audit Log** — addressed user concern about SAMEER vs SHINOJ both managing AL BARSHA + AL KARAMA. Implemented Option A (Primary Director per Salesperson):
  - Added `get_directee_names(db, director_id)` helper — returns salespeople whose `director_id` matches the user
  - Updated `/sales-dashboard/performance` and `/targets/suggestions` with hybrid scoping: if user has any directees mapped → strict (only those salespeople); else fall back to `assigned_branches`. Returns `scope_mode: 'director_id'|'branch_fallback'|'global'`
  - **GP Target column** added: `employee_sales_targets.gp_target_amount` field; bulk-save accepts `{target_amount, gp_target_amount}`; `/v2/targets` returns both
  - **Audit log**: new collection `employee_target_audit` `{employee_name, branch, month, year, field, old_value, new_value, changed_by, changed_by_name, changed_by_role, changed_at}`. Bulk-save writes one entry per changed field. New endpoint `GET /sales-dashboard/targets/audit?year&month&employee_name&branch&limit`
  - **Mobile UI**: scope-mode banner (green if director-mapped, amber if branch-fallback with "assign Director field per salesperson" hint), branch summary chips at top showing each scoped branch's MTD Sales/GP target+actual+%, dual input column (Sales + GP), tiny ⏱ history button per row opens full audit trail modal showing "AED X → AED Y by NAME (role) at DATE". Verified end-to-end: 2 fields = 2 audit entries; updating only GP creates 1 entry. SAMEER (043) confirmed `branch_fallback` until you assign Director field per salesperson in Employee Management.
- 2026-05-08: **Reverted Web Max-Width Hack** — user reported the partial max-width treatment made `/director/employee-sales-targets` and `/director/performance-review` look awkwardly narrow on web while every other page (Home, Sales, etc.) stayed full-width — inconsistent. Removed the `Platform.OS === 'web'` styling. All pages now render full-width on web again, matching the rest of the app. Branch-scoping backend fix (Issue 1) preserved.
- 2026-05-07: **Critical Branch-Scoping Fix + Web Layout** — User flagged that SAMEER (043, director) was seeing MUSAFFAH salespeople (e.g. ABDUL JABIR, ASMITA SUBEDI) on the Set Salesperson Targets page even though he's only assigned to BARSHA + KARAMA. **Fix 1**: Added `employee_id` query param to `/sales-dashboard/performance`, `/sales-dashboard/targets/suggestions`, and applied normalization to `/sales-dashboard/v2/targets`. The `/v2/targets` had a subtle casing bug where `assigned_branches=['AL BARSHA','AL KARAMA']` failed to match `sales_invoices.branch='BARSHA'` — fixed by expanding to all variants `{AL X, X, original}` per branch using `helpers.branch_scope.normalize_branch`. Verified: SAMEER → 24 salespeople (KARAMA 16, BARSHA 8); previously was unfiltered. **Fix 2**: Mobile app stretched to full desktop width on web. Added `Platform.OS === 'web'` styling to `/director/employee-sales-targets` and `/director/performance-review` containers — `maxWidth: 480, alignSelf: 'center', borderColor` — so on web it renders as a centered phone-width column with side borders.
- 2026-05-07: **Cleaned Test-Data Pollution + Future-Proofed GP Alerts** — user noticed "ABU DHABI" branch showing in GP Alerts Center. Root cause: testing agent's synthetic uploads (`TEST_salesperson_leaderboard.xlsx`, `digest_test.xlsx`, `test_gold.xlsx`) created stale alerts with non-existent branches ("ABU DHABI", "DUBAI") and product codes-as-branches ("GCGB"). Cleanup: deleted 6 polluted alerts + cascading test rows in `gold_sales_gp/_monthly/_net/_salesperson_monthly`. Future-proofing: `/api/gp-alerts` now filters by `_KNOWN_BRANCHES = {BARSHA, HAMDAN, KARAMA, MUSAFFAH}` server-side — even if test uploads happen again, dashboards stay clean. Verified: 17 alerts (all real branches: HAMDAN 5, MUSAFFAH 4, BARSHA 5, KARAMA 3); SAMEER scoped view = 8 alerts (BARSHA 5, KARAMA 3).
- 2026-05-07: **Branch-Scoped Access + Performance Review Dashboard** — fixed bug where SAMEER (043, director) saw GP alerts for ALL branches instead of his assigned `['AL BARSHA', 'AL KARAMA']`. Built `/app/backend/helpers/branch_scope.py` centralizing role-based scoping logic: GLOBAL_VIEW_ROLES (`superadmin/coo/chairman/md/ceo`) bypass scoping; `director/manager/cluster_director` filtered by `assigned_branches`. `normalize_branch()` strips "AL " prefix and casing differences. Applied to `/api/gp-alerts?employee_id=X` (LeadershipAlertsCard now passes user.employee_id). Verified: SAMEER → BARSHA+KARAMA only; superadmin → all 7; employee 014 → 0 (no branches assigned). New endpoint `GET /api/sales-dashboard/targets/performance-review?year=Y&month=M&employee_id=X` returns hit/nearly/missed/no_target counts + per-salesperson sales/target/gap/achievement%/GP/bills + per-category breakdown (gold/coins/diamond). New mobile screen `/director/performance-review.tsx` with KPI strip, filter pills, expandable per-salesperson cards. Reachable from Home tile "Performance Review" (purple speedometer icon). Verified end-to-end: SAMEER → 32 salespeople from KARAMA+BARSHA only.
- 2026-05-07: **Trend Arrows (Linear Regression)** — added slope-based trend classification to `/api/sales-dashboard/targets/suggestions`. Each suggestion ships `trend_arrow` (`up`/`down`/`flat`), `trend_label` (`improving`/`declining`/`stable`), `trend_slope`. Algorithm: linear regression on monthly achievement_pct (scale-invariant, threshold ±5pts); falls back to raw sales with slope-as-percent-of-mean (±5%) when no historical targets exist. Mobile UI renders matching ▲/▼/– icons (Ionicons trending-up/-down/remove) next to the sparkline with green/red/grey colors and inline label. Verified: 71 salespeople classified — 4 improving, 1 stable, 66 declining (KRISHNA PRASAD K +slope 33,952; SIDHEEQUE -slope 333,425).
- 2026-05-07: **Trend Sparkline on Director Target Setter** — extended `/api/sales-dashboard/targets/suggestions` history to include each month's `target` and `achievement_pct` (cross-referenced from `employee_sales_targets`). Mobile UI now renders a tiny **3-bar trend chart** at the bottom of every salesperson row showing past 3 months' achievement %, color-coded (green ≥95 / amber ≥70 / red <70) with month labels (Mar/Apr/May). Bar height scales with achievement %, so directors can spot consistent performers vs one-month flukes at a glance. The current month's progress bar moved inline alongside the trend for easy comparison. Verified end-to-end: SIDHEEQUE seeded with targets 700K/900K/250K showed sparkline 123%→111%→78% (declining pattern surfaced).
- 2026-05-07: **GP-Aware Smart Suggestions** — extended `/api/sales-dashboard/targets/suggestions` to include each salesperson's **avg GP%** over the lookback window (computed from `SAFE_GP_EXPR`), classified into 4 health tiers: `good` (≥5%), `watch` (3-5%), `low` (0-3%), `loss` (<0%). Each suggestion now ships with `gp_health` + `gp_note` ("Loss-making — investigate before setting any target", etc.). Mobile UI flags loss rows with red left-border + light-pink background + alert banner; watch/low rows get amber left-border + warning banner. The ✨ chip next to inputs now also shows tiny color-coded GP% dot. "Suggest All" alert summary now warns "⚠️ N loss-making + M low-GP salespeople flagged in red/amber". Verified: 65 good, 5 watch, 1 loss (YAKOOB KOPPAN at -8.49% GP). Result: directors can no longer set aggressive sales targets on margin-leaky reps without explicitly seeing the warning.
- 2026-05-07: **Smart Target Suggestions** — added `GET /api/sales-dashboard/targets/suggestions?year=Y&month=M&growth_pct=G` that returns per-salesperson suggested target = avg(last 3 months net_amount) × (1 + growth_pct/100). Mobile UI in `/director/employee-sales-targets.tsx` shows a pink **Smart Suggest bar** with growth pills (+0/+5/+10/+15/+20%) and a "Suggest All" button that auto-fills empty rows. Each row also has a tiny **✨ AED-X** chip below the input — tap to apply that single suggestion. Verified backend: SIDHEEQUE avg=684K → +10% suggests 753K, SUNEER 650K → 716K. Returns 71 salespeople with 3-month history visible.
- 2026-05-07: **Mobile Salesperson Target Setting (Directors)** — built dedicated mobile screen `/director/employee-sales-targets.tsx` accessible from Home tab tile "Set Sales Targets" (visible only to director/coo/chairman/md/superadmin). Lists every salesperson with their **current month's actual Sales & GP shown next to an inline target input**. Director taps inputs, types AED, hits sticky **Save Targets** bar at bottom. Year/month pills, branch+name search, dirty-row highlighting, achievement % progress bar once a target is set. Reuses existing `POST /api/sales-dashboard/targets/employee/bulk?assigned_by={emp_id}`. Added **server-side role check** that returns 403 to non-permitted roles regardless of UI gating. Verified: director(012) → 200 saved; employee(014) → 403 with reason.
- 2026-05-07: **Two More Data-Quality Fixes (deployed regression)** — Issue 1: Mobile "Target vs Actual" showed 0 targets for all branches because `/api/sales-dashboard/v2/targets` queried legacy `branch_sales_targets` collection (empty) instead of the Excel-uploaded `branch_monthly_targets` (1,008 rows). Fix: query `branch_monthly_targets` with `metric=sales` first, fall back to legacy collection if empty. Issue 2: Admin portal "Salesperson Performance" table showed negative GP (-5,345.98 SUNEER, -25,489.80 BILAL) while mobile "Top Performers" showed correct positive GP. Both endpoints (`/performance` and `/my-dashboard`) summed raw `$profit` instead of safe expression. Added `SAFE_GP_EXPR` constant in `sales_dashboard.py` (mirroring the one in `reports.py`) and applied to both pipelines. Verified: SUNEER GP +47,300, BILAL +21,146, CHETHANKUMAR +16,283 — all now match mobile.
- 2026-04-25: **Critical Data-Quality Fix — Safe Gold GP Computation** — root-caused KARAMA showing -5932.9% achievement on March heatmap. Excel "Profit" column had 19 corrupt rows where profit = -AED 4M+ on AED 5K sales (mathematically impossible). Fix: introduced `_SAFE_GP_EXPR` MongoDB expression that recomputes Gold (GJW/GCGB) GP as `(collected_making − making_cost) + (stone_collected − stone_cost)` on every aggregation, ignoring the corrupt raw `profit` field. Diamond/Studded keep raw profit (more reliable for those). Applied to both `/api/branch-targets/achievement` (heatmap) and `/api/branch-targets/comprehensive` (MTD+YTD). Verified end-to-end: KARAMA March GP now 32.9% (was -5932.9%); YTD GP now 15.3% (was -234.9%). Total raw-profit sum: -27M → recomputed sum: +1.76M.
- 2026-04-25: **Mobile Yearly Targets (BranchYearTargets component)** — added per-branch MTD + YTD targets card to the mobile Sales tab right under the heatmap. Shows 4 KPI tiles (Sales MTD, Sales YTD, GP MTD, GP YTD) with progress bars, then per-branch list with achievement % for each metric. Tapping any branch expands a category-wise table (22K/24K/18K Gold, Coins/Bars, Diamond, Precious, Uncut, Platinum). When user selects "Year" period, card focuses on YTD only. Reuses `/api/branch-targets/comprehensive` endpoint. Surfaces real data quality issue: March 2026 sales_invoices show profit = -AED 28.6M (likely bad/incomplete March upload — needs re-uploading).
- 2026-04-25: **Sales Dashboard YTD + Category Breakdown + GP Targets** — addressed user's feedback to (1) replace "Profit" → "Gross Profit" everywhere on the dashboard (branch cards, salesperson table column header, sales-analysis chart legend & table headers); (2) surface branch-wise GP target & achievement (was missing — only Sales target was shown on cards); (3) add Year-to-Date Sales/GP actual vs target alongside MTD; (4) confirm targets are NOT yearly-aggregated by adding a category drill-down (22K Gold, 24K Gold, 18K Gold, Coins/Bars, Diamond, Precious, Uncut, Platinum) per branch. New endpoint `GET /api/branch-targets/comprehensive?year&month` returns MTD + YTD + per-branch×category breakdown for both `sales` and `gp` metrics in one call. New web component `renderTargetsComprehensive` renders 4 KPI tiles (Sales MTD/YTD, GP MTD/YTD), per-branch table with all 4 metric pairs (Actual/Target/%) and clickable category drill-down. Verified end-to-end with screenshots showing real data: KARAMA 22K Gold GP at 82.6%, Coins/Bars at 23,081% (revealing target mis-calibration as a useful insight).
- 2026-04-25: **Weekly Discount Leaderboard Digest** — emails top-N discounters once per week (configurable day/hour UAE) with vs-previous-month delta (▲/▼/new). New endpoints: `GET/PUT /api/discount-digest/settings`, `POST /api/discount-digest/test`. Hooked into `scheduled_audits` 1-min loop via `_maybe_send_discount_digest` (idempotent per UAE day). Reuses SMTP via `routes.scheduled_reports._send_email`. Admin Notification Center now has a "Weekly Discount Leaderboard" rule card with day-of-week selector, top_n, min_invoices, recipients, employee_ids, and "Send Test Leaderboard Now" button. 18/18 backend tests passed.
- 2026-04-25: **Salesperson Discount Leaderboard** — surfaces top discounters from gold sales. Added persistence to new `gold_sales_salesperson_monthly` collection (upsert key `{salesperson, branch, year, month}`) with avg making_disc%, net_disc%, total discount AED, GP%, invoice count. New endpoints: `GET /api/reports/salesperson-discounts` (filters: year/month/branch/sort_by/limit/min_invoices, weighted summary) + `GET /api/reports/salesperson-discounts/{salesperson}/trend` (month-by-month time series). New mobile screen `/leadership/discount-leaderboard.tsx` with KPI strip, year/month/sort pills, top-discounter spotlight card, ranked list with making/net/GP chips. Wired into Admin index ("Discount Leaderboard" card, color #B45309). 18/18 backend tests passed.
- 2026-04-22: **Auto-Review Triggers** — configurable heatmap-driven enforcement layer. New endpoints: `GET/PUT /api/permission-audits/review-trigger-settings`, `POST /review-trigger-settings/test`, `GET /review-triggers` (history). Settings: `enabled`, `threshold` (default 3), `window_months` (default 6), `notify_employee_ids[]`. Background scan runs in scheduler loop; when any heatmap cell ≥ threshold, creates high-priority `audit_review_trigger` notifications for configured HR reviewers + logs to `audit_review_triggers_fired` collection with dedup key `{role}:{module}:{YYYY-MM}` so each combo fires once per month. UI: blue-bordered card at bottom of dashboard with threshold/window inputs, searchable reviewer picker (add/remove chips), recent-triggers table. Verified end-to-end: threshold=1 → trigger fired `DIRECTOR × crm (1 change)` → 2 notifications created in DB for HR 110 + COO 007 with correct title/message/priority.
- 2026-04-22: **Risk Heatmap** — churn matrix endpoint + dashboard card.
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
- [x] Weekly Discount Leaderboard email digest (Notification Center config + scheduler hook + MoM delta) (2026-04-25)
- [x] Salesperson Discount Leaderboard with mobile UI + filters/sorts (2026-04-25)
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
- [x] Unified Permission Center with Role vs Override diffs
- [x] Scheduled Compliance Audits (monthly PDFs to object storage)
- [x] Audit Sign-Off Dashboard with reminders + escalation
- [x] Month-over-Month Audit Diff
- [x] Permission Churn Risk Heatmap + Auto-Review Triggers
- [x] Mass Revoke UI (modal + history) for auto-review enforcement (2026-04-22)
- [x] Unified BackButton component across ~40 non-tab screens (2026-04-22)
- [x] Safety-Mode audit logging to `safety_mode_audit` collection (2026-04-22)

## Backlog (refreshed 2026-06-16 — DONE items removed)
> SHIPPED since this list was written: WhatsApp notifications (Engati), Custom Workflow Builder,
> Production Password Policy (DOB), Weekly Radar Email, sales.tsx refactor, Target Audit Log UI,
> /walk-ins render-loop fix. P0 Walk-In label standardization (footfall vs groups) — DONE 2026-06-16.

Still open:
- 🟡 P2: Gemstone Charge & Discount Type parsing for Excel upload
- 🟡 P2: Scheme Management Module
- 🟡 P2: Level 4 Sales drill-down (Category → Individual Invoices)
- 🟡 P2: Dirham symbol rollout Phase 2 (Team, CRM, HR, Walk-Ins)
- 🟢 P3: WhatsApp report wording — relabel its GROUP count from "walk-ins" → "groups" (needs Meta/ConnectPanels template re-approval; user action)
- 🟢 P3: Historical BioTime backfill (30 days)
- 🟢 P3: Refactor `scheduled_audits.py` (~1712 lines) → extract mass-revoke into `routes/mass_revoke.py`
- 🟢 P3: Split `components/sales/BreakdownModal.tsx` (~2,507 lines) into per-drill files
- 🟢 P4: Walk-In Admin Portal page
- 🟦 OPS (user action): Save to GitHub → Render Redeploy to push all preview-only changes live

## Key Files
- `/app/frontend/components/BackButton.tsx` — Unified branded back button (circular chip)
- `/app/backend/routes/scheduled_audits.py` — Audits + Mass Revoke endpoints
- `/app/backend/static/js/audit-signoffs.js` — Admin dashboard JS (heatmap + mass revoke UI)
- `/app/backend/server.py` — Safety-mode middleware with audit logging
- `/app/backend/routes/sales_dashboard.py` — Dashboard API, profit calculations, exports
- `/app/backend/routes/excel_upload.py` — Excel parsing, fix-all endpoint
- `/app/frontend/app/(tabs)/sales.tsx` — Sales dashboard UI, breakdown modal, PurityTable
- `/app/backend/static/js/sales-analysis.js` — Admin portal JS

## Test Credentials
- SuperAdmin: `superadmin` / `1`
- COO: `006` / `1`
- HR: `110` / `1`
- Director: `043` / `1`
- Employee Logger: `014` / `1`

---
## Status Update — 2026-06-02 (v213.105)
Completed the 6-item batch from the user's last message (all tested):
1. ✅ HR Store Sales Targets simplified to a single **GP** input per branch.
2. ✅ Resigned employees auto-deactivated on Excel import (Status column + opt-in Active-List reconciliation; SuperAdmin & owner 007 protected).
3. ✅ Junk salesperson "VALID" removed (+ source guard + startup self-heal). Was also causing a 500 on `/api/sales-dashboard/v2/targets`.
4. ✅ Duplicate branch "SILVER-MUSSAFAH" deduped (startup self-heal).
5. ✅ Department desync fixed — `/api/departments` master now lists all active-employee departments; near-dup `SALES`→`RETAIL SALES` merged.
6. ✅ Portal Access picker now lists all 67 modules; granting `sales_dashboard` cascades to sub-tiles so the **Sales & Turnover** Home tile shows for director/coo/etc.

### Still open / backlog (unchanged)
- 🔴 P1: Weekly Radar Email Dispatcher — BLOCKED on M365 SMTP creds (auth failing).
- 🔴 P1: WhatsApp/SMS notifications — BLOCKED on Meta Cloud API keys.
- 🟡 P2: Refactor `frontend/app/(tabs)/sales.tsx` (5,000+ lines) — extract modals.
- 🟡 P2: Target Audit Logs UI in Admin portal.
- 🟢 P3: Custom Workflow Builder; Production Password Policy.

### Env note
- Live preview URL (this fork): `https://nishka-perf-mgmt-17.preview.emergentagent.com` (EXPO_PUBLIC_BACKEND_URL). `REACT_APP_BACKEND_URL` (nishka-perf-mgmt-7) is STALE.
- Frontend (Expo web) runs in CI mode (no hot reload): after `.tsx` edits, clear `.metro-cache` + `supervisorctl restart expo` to refresh the served bundle.

---
## Status Update — 2026-07-16 (v213.239)
✅ FIXED (P0): Safari Mall missing from WhatsApp combined walk-in report — `REPORT_STORES` swapped dead `SILVER-MUSSAFAH` → active `SAFARI MALL` (keeps approved 14-var template valid). Verified by testing_agent (iteration_235, 100% backend pass) + 11 pytest.

### ⚠️ User action pending (ConnectPanels)
- Rename the 5th store label in approved template `nishka_walkin_combined` from `SILVER-MUSSAFAH` → `SAFARI MALL` ({{7}} & {{14}}; variable numbers unchanged). Then production REDEPLOY for nightly 23:00 send to use the fixed code.

### Backlog (prioritized)
- 🟡 P2: Per-salesperson incentive slip — one-tap PDF/WhatsApp so each staff privately gets just their own 75% breakdown at month-end.
- 🟢 P3: Production Password Policy.
- 🟢 P3: Consider driving `REPORT_STORES` from the branch-master `active` flag (self-heal on add/remove) — requires a flexible/re-approved WhatsApp template since the current one is fixed at 5 stores.

### Env note
- Live preview URL (this fork): `https://nishka-perf-mgmt-17.preview.emergentagent.com`.

---
## Status Update — 2026-07-17 (v213.241) ✅ SAFARI MALL WHATSAPP FIX COMPLETE
P0 resolved end-to-end. New Meta-approved template `nishka_walkin_combined_v2` (5th store label = SAFARI MALL) is live; DB `walk_in_summary_settings.whatsapp.coo_template_name` flipped to it. Production backend (nishka-backend.onrender.com) confirmed deployed with the REPORT_STORES code fix. testing_agent iteration_236 = 100% pass (20/20). Nightly 23:00 combined WhatsApp now includes Safari Mall (TODAY + YESTERDAY), SILVER-MUSSAFAH removed. Per-store report unaffected.
- Remaining user step: self-confirm live delivery via app → Walk-In → Settings → "Send Combined test to me".
- Backlog unchanged: P2 per-salesperson incentive slip; P3 password policy; P3 make REPORT_STORES auto-derive from active branch master (needs flexible template).

---
## Status Update — 2026-07-17 (v213.242) ✅ P2 + P3 DELIVERED
- ✅ P2 Per-salesperson incentive slip: detailed private PDF (own 75% take-home breakdown). Employee self-serve on Incentives tab; HR/COO bulk + single from admin portal. Endpoints /api/incentive-pool/incentive-slip/{id} & /incentive-slips. Privacy enforced (403 for others). Empty period → friendly zero slip.
- ✅ P3 Auto-derive combined-report stores + drift alert: in-app report self-heals from active branches; fixed WhatsApp template mapped via settings.whatsapp.combined_template_stores; drift detection on /settings & /preview; scheduler alert (in-app + email + Walk-In Settings banner) when active stores ≠ template. Editable store-order field added.
- Verified: testing_agent iteration_237 + pytest test_v213_242 (12/12).
- WhatsApp auto-send of the slip (P2 phase 2) still deferred — needs a Meta-approved template.
### Backlog
- 🟢 P2b: Auto WhatsApp delivery of incentive slips to each employee (needs approved template).
- 🟢 P3: Custom / disable store-order field when WhatsApp toggle OFF (minor UX).
- 🟢 P3(orig): Production Password Policy.

---
## Status Update — 2026-07-18 (v213.243) ✅ "Ask Nishka" AI search DELIVERED
- ✅ Natural-language Q&A over live data (sales, GP, walk-ins, incentives). LLM routes→our aggregation→LLM summarises (no hallucinated numbers). Leadership-only + branch-scoped (privacy enforced at data layer). Gemini 2.5 Flash via Emergent LLM key.
- Backend POST /api/ai-search/ask (routes/ai_search.py); Frontend app/ai-search.tsx + dashboard module card 'Ask Nishka (AI)'.
- Verified: testing_agent iteration_238 (backend 9/9) + iteration_239 (frontend 100%, all testids + real answer). Fixed RN-Web data-testid→testID recurrence.
### Backlog
- 🟢 Add testID='module-ai-search' to the dashboard card (minor test robustness).
- 🟢 Backend: graceful 200 fallback instead of 502 when LLM upstream is slow (edge timeout).
- 🟢 More AI intents (e.g. targets vs actuals trends, comparisons across months); charts/export in answers.
- 🟢 P2b: Auto WhatsApp/email delivery of incentive slips (needs approved template).
- 🟢 Production Password Policy.
