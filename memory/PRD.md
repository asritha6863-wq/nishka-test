> **pt.220 (2026-06 fork) — BUG FIX: "6-month trend" modal on Performance Review showed "Couldn't load history".** FIXED & VERIFIED (testing_agent iter393, 100% PASS). ROOT CAUSE (iter392): `GET /api/sales-dashboard/targets/salesperson-history` computed the N-month history for ALL salespeople (~34s) via `aggregate_month_history`, exceeding the frontend axios 30s timeout (services/api.ts) → aborted + retried → red "Couldn't load history" banner. (On PRODUCTION it fails differently: the endpoint isn't deployed there yet, so the route returns the SPA index.html instead of JSON.) FIX: `aggregate_month_history(...)` in `routes/sales_dashboard/core.py` now takes `only_sales_persons: Optional[List[str]]` and adds `{$match:{sales_person:{$in:...}}}` to scope the pipeline; `get_salesperson_history` in `routes/sales_dashboard/targets.py` resolves the requested person's raw `sales_person` spellings (via `db.sales_invoices.distinct(...)` in the window + `resolve_salesperson_codes`) and passes them, so it aggregates only that person's ~hundreds of lines. Response time **34s → ~2.7s**; modal renders 6-month NET BILLS + GP% charts. The inline 3-month sparkline path (targets.py ~2719, unscoped) is unchanged. ⚠️ FIX IS IN CODE/PREVIEW ONLY — the user's live site (nishkaone.nishkajewellery.com) still runs the OLD backend and will keep failing until a **Render backend redeploy**. Known follow-up (not the reported bug): the Performance Review LIST endpoint itself is slow (~15-25s all-branches) — candidate for later optimisation/caching.


> **pt.219 (2026-06 fork) — Staff List re-import (Excel → live DB).** DONE & VERIFIED. Imported the user's corrected "Staff List - New updated.xlsx" (125 active staff, 48 cols; PassportNo is the alphanumeric passport — NOT a login). Matched by Employee ID normalised to the app's 3-digit format (file drops leading zeros, so "62"→"062"). Result: **123 existing staff UPDATED** and **2 new joiners CREATED (004 Roshan Fawaz / Group Director / India; 181 Dambar Kumari Khadka / Trainee-Guest Relations / MUSAFFAH)** — both log in with DOB DDMMYYYY (verified: `POST /api/login` "Login successful"). Fields written (choice 1b, Contact + HR core, **never blanking** when the source cell is empty): `work_email`(=Official Email, lowercased) + `email` mirror + `personal_email` + `official_mobile` (`+{PREFIX}{OFFICIAL MOBILE}`) + `personal_mobile` (+ legacy `mobile_number` = official||personal) + Designation + Branch + Department + Division + DOB + DOJ. Branch mapping: Mussafah→MUSAFFAH, Meena Bazar KEPT as MEENA BAZAR (app still has that live branch — not merged), India kept as-is (Roshan). Blank source cells skipped: 14 official emails, 9 personal emails (existing values preserved). NOT done (deliberate): passwords were NOT reset for existing staff; the 44 app users absent from the file were left ACTIVE (user chose "leave as-is"); no other fields (passport/bank/emirates/labour/emergency) touched. Flags: 181's official email is a PLACEHOLDER (`dambar.khadka@nishkajewellery.com`, file had none); some existing staff (e.g. 062) now carry a personal gmail as their "official email" because that's what the file's Official Email column held (direct-DB update path doesn't enforce the company-domain rule that the create API does). Importer script (re-runnable): `backend/scripts/_staff_import/import_staff.py` (`--go` to write); PII xlsx/json deleted after the run. Backend cache refreshed (restart) so the app reflects the direct-DB updates. See `test_credentials.md` pt.219 for the 2 new accounts.

> **pt.218 (2026-06 fork) — Contact fields consolidated to exactly TWO emails + TWO mobiles, everywhere (frontend + backend).** DONE & VERIFIED (headless-Playwright screenshots of all 5 form surfaces + curl create/update logic). Replaced the generic single "Email" with **Official Email** (`work_email`) + **Personal Email** (`personal_email`); replaced the 3 mobile fields with **Official Mobile (Company)** (`official_mobile`, now the required one) + **Personal Mobile** (`personal_mobile`), removing the generic "Mobile Number" (`mobile_number`). Backend keeps legacy `email`/`mobile_number` as HIDDEN fallbacks (official→personal) so OTP login + notifications keep working. Files: `routes/users.py` (mobile_number optional; create sets email=work_email.lower() + mobile_number fallback; update_user + update_employee_full sync work_email→lower, email=work_email, mobile_number=official||personal), `routes/profile_requests.py` + profile-direct allowed_fields (+work_email/personal_email, lower, email sync), `routes/employee_import.py` (reads Official/Business/Company Email + Official/Company Mobile aliases → work_email/official_mobile/personal_mobile + legacy fallback), `hr/create-employee.tsx`, `hr/user-detail.tsx`, `static/js/employees.js` (create+edit+detail+table+fields array; removed duplicate Personal Email + generic Mobile), `edit-profile.tsx` (self-service Official+Personal email). Verified: web create/edit, mobile create/edit, self-service profile all show 2 emails + 2 mobiles, no generic fields; curl proved create/update fallback+sync. Test users 9985/9986/9987 hard-deleted.

> **pt.217 (2026-06 fork) — 4 items: (1) 3rd manual GIF (sales upload), (2) callouts on Stock Turn/CRM/Walk-Ins, (3) mobile Store WhatsApp Numbers, (4) mobile clear-log filters.** DONE & VERIFIED (testing_agent iter391 100%). GIF generator `backend/scripts/gen_manual_gifs.py` (3 GIFs: goldrate, upload, reclaim); re-capture script `backend/scripts/recapture_portal_shot.py` (fixed broken manual-crm.png). Mobile Stock Turn: "Numbers" button → per-branch scrap WhatsApp editor (`PUT /stock-turn/settings/whatsapp`, full-dict merge); clear-log store+date filters (backend `branch`/`from_date`/`to_date`/`all_branches`).

> **pt.216 (2026-06 fork) — In-App Manual v2 finish: annotated ①②③ callouts + animated GIF walkthroughs + usage analytics.** DONE & VERIFIED. `MANUAL_CALLOUTS`/`MANUAL_VIDEOS` in `static/js/manual.js`; `/api/manual/track` + `/api/manual/analytics`; standalone `/api/manual`.

---

## Product: Nishka One — Nishka Jewellery (UAE)
Multi-level employee performance & inventory management. Strict role-based privacy, DD/MM/YYYY, UAE timezone. Robust CRM, WhatsApp quick-adds, leaderboards, screenshot protection, Stock Turn (live AED, per-store 24K rates), Fine-gold melt, AI Search ("Ask Nishka AI"), SOP platform, role-filtered In-App Manual.

## Architecture
- `/app/backend/` — FastAPI (MongoDB via Motor/PyMongo). API prefixed `/api`.
- `/app/frontend/` — React Native Expo (mobile; also served as Expo-web).
- `/app/backend/static/` — Vanilla-JS web Admin Portal (served at `/api/portal`).
- Preview & PRODUCTION share ONE MongoDB Atlas DB. SAFETY_MODE=true in preview disables schedulers/bulk-upload API + is "read-only" banner, but direct DB writes still hit live data.

## Key models / fields (users)
- Contact (canonical, pt.218): `work_email` (Official), `personal_email` (Personal), `official_mobile`, `personal_mobile`. Hidden legacy fallbacks: `email` (=work_email), `mobile_number` (=official||personal).
- Login: employee_id (3-digit string, e.g. "062") + password (bcrypt; default = DOB DDMMYYYY). OTP login keys off employee_id; code delivered official→personal→legacy mobile.
- Branches (branch_id): HO, BARSHA, KARAMA, HAMDAN, MUSAFFAH, SAFARI MALL, MEENA BAZAR, SILVER-MUSSAFAH (+ dynamic e.g. "India").

## Key files
- `backend/routes/users.py` — employee CRUD (`/employees/full` create, `/users/{id}` + `/employees/{id}/full` update), UserUpdate/EmployeeCreateFull models.
- `backend/routes/employee_import.py` — Excel import mapping.
- `backend/routes/profile_requests.py` + `edit-profile.tsx` — self-service profile change/approval.
- `backend/routes/otp_auth.py` — OTP login (`_choose_otp_mobile` official→personal→legacy).
- `backend/routes/sales_dashboard/stock_turn.py` — Stock Turn, scrap, gold rates, clear-history.
- `backend/static/js/employees.js`, `manual.js` — web portal Employee Mgmt + Manual.
- `frontend/app/hr/create-employee.tsx`, `hr/user-detail.tsx`, `director/stock-turn.tsx`, `edit-profile.tsx`.
- `backend/scripts/gen_manual_gifs.py`, `recapture_portal_shot.py`, `_staff_import/import_staff.py`.

## Integrations
- Engati/ConnectPanels (WhatsApp) — user API key. Microsoft 365 SMTP — user creds. Emergent Universal LLM key — AI Search. (WhatsApp delivery-receipt webhook is MOCKED.)

## Credentials
See `/app/memory/test_credentials.md` (superadmin/25101986; 149/12121999; 004/17021992; 181/22022002).

## Backlog (P2)
- Excel import: finalise employee_id generation for future new joiners; optional one-time migration to backfill official/personal mobile for staff not in this file.
- Contact-completeness badge on Employee Management list (amber when no Official Mobile).
- Clear-log filters on web portal; tap-to-expand mobile trend chart.
- Manual: "most-read this week" strip; callouts on remaining modules.
- Deploy: pt.217/218/219 need a Render backend redeploy + frontend build to go live.
