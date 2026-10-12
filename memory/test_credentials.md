# Test Credentials

> **pt.246 SESSIONS (2026-09):** every `/api/*` call now needs `Authorization: Bearer <access_token>` (from `POST /api/login` → `access_token`), or `?_tk=<token>` on GET downloads. Identity params (`requested_by`, `employee_id`, …) must match the token user (management may pass a subordinate's `employee_id`). For curl: `TOKEN=$(curl -s -X POST $API/api/login -H 'Content-Type: application/json' -d '{"employee_id":"superadmin","password":"25101986"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")`. Passwords below are unchanged. Preview `.env` `EMERGENCY_RESET_SECRET` was rotated to a random value (old default no longer works). NEVER call /api/emergency-reset with the real secret — it resets superadmin/007/110 passwords in the LIVE DB.

> **pt.177 OTP login (Model B):** the 'WhatsApp OTP' login tab now takes an **Employee ID** (not a phone number). In the SAFETY_MODE preview the backend returns `dev_otp` and the login screen auto-fills it — so testers can log in via OTP with e.g. ID `149` (ZEBA NAFEESA) + auto-filled code. OTP is sent to official_mobile→personal_mobile→legacy mobile_number.

## User Accounts
> **UPDATED 2026-06-08:** All 122 active employees were imported from the HR "Staff details updated" Excel and had their passwords reset to **DOB as DDMMYYYY**. `superadmin` now uses **`25101986`** (manually set 2026-06-09; previously `1`, no DOB). Passwords below are the current values.

> **pt.104 (2026-06 fork) — Branch-director backfill:** 52 active non-senior retail staff with an empty `director_id` were assigned to their branch's configured Store Director (KARAMA→012 incl. PRADEEP 180 + SUSHMITA 184, BARSHA→178, SAFARI MALL→043, MUSAFFAH→057, HAMDAN→152; HO skipped). New hires/transfers now auto-inherit the branch director via `routes/users.py` (`auto_fill_branch_director`). So a director's Set-Targets roster now includes ALL their branch's retail staff — e.g. Shinoj (012) now sees 17 KARAMA staff (was 15).


> **pt.219 (2026-06 fork) — Staff List re-import (contact split + HR core).** Imported "Staff List - New updated.xlsx" (125 active staff): **123 existing updated** (Official Email `work_email` + Personal Email + Official/Personal Mobile with +country-code, plus Designation/Branch/Department/Division/DOB/DOJ) — matched by Employee ID normalised to 3-digit (file drops leading zeros). **Passwords were NOT reset** in this import (existing staff keep their prior DOB password; note some DOB *fields* were refreshed from the file, so a person's stored password may reflect their OLD DOB, not the new field value). **2 new joiners created**, login = DOB DDMMYYYY, verified working:
> - **004 — ROSHAN FAWAZ (Group Director), pwd `17021992`**, branch "India", roshan@morickapgroup.com
> - **181 — DAMBAR KUMARI KHADKA (Trainee-Guest Relations), pwd `22022002`**, branch MUSAFFAH. (pt.221) Official email is now BLANK — the placeholder `dambar.khadka@nishkajewellery.com` was cleared per user request; personal = namithanamu2002@gmail.com (preserved). Login still works via employee_id + DOB.
> No one was deactivated (44 app users not in the file were left active per user's choice). Import script kept at `backend/scripts/_staff_import/import_staff.py`; PII xlsx deleted after run.


| Role | Employee ID | Password (DOB DDMMYYYY) | Branch | Notes |
|------|------------|----------|--------|-------|
| SuperAdmin | superadmin | 25101986 | ALL | Manually set 2026-06-09 (was `1`, no DOB). Same account for frontend + portal. Email: javeed@nishkajewellery.com |
| Chairman | 001 | 21051983 | HO | NISHIN THASLIM — DOB 21/05/1983 |
| CRM Incharge | 149 | 12121999 | HO | ZEBA NAFEESA — role=employee, `crm_view_all=True` → sees ALL branches' leads. DOB 12/12/1999. pt.130: now has `portal_access=['crm-admin']` → can log into the WEB PORTAL (CRM module only) AND use the mobile app. |
| CRM Incharge | 064 | 14051991 | HO | KEERTHI MOHAN — role=employee, `crm_view_all=True` → all-branch CRM view. DOB 14/05/1991. pt.130: `portal_access=['crm-admin']` (web portal CRM). |
| CRM Store-Scoped (KARAMA) | 038 | 30031996 | KARAMA | DEEKSHITHA PRABHU — role=employee. **pt.142:** `crm_branches=['KARAMA']` + `portal_access=['crm-admin']` → in CRM she sees ONLY KARAMA customers/occasions/wishes and can import/sync/clear only KARAMA. DOB 30/03/1996 → `30031996` (earlier docs wrongly said `19061999`). |
| CRM Store-Scoped (BARSHA) | 142 | 07102003 | BARSHA | SANNA — role=employee. **pt.142:** `crm_branches=['BARSHA']` + `portal_access=['crm-admin']` → CRM scoped to BARSHA only. DOB 07/10/2003 → `07102003`. |
| COO | 006 | 01061985 | HO | VIBIN — DOB 01/06/1985 |
| COO | 007 | 25101986 | HO | JAVEED — DOB 25/10/1986 (was `1`) |
| Director | 043 | 30101990 | KARAMA | DOB 30/10/1990 (branch now KARAMA per HR sheet) |
| Director | 098 | 01061994 | SAFARI MALL | MIRSHID YASIN — role=director. Branch moved MEENA BAZAR→SAFARI MALL (2026-08); now scopes to SAFARI MALL (in addition to existing director 043). DOB 01/06/1994 |
| HR | 110 | 27101994 | HO | JIJI SAJITHA — role=hr, active. Reset to DOB default `27101994` on 2026-06-14 via `POST /api/admin-reset-to-default` (was the no-DOB fallback `1`; lockout cleared). Verified login 200. |
| Director | 012 | 08121981 | KARAMA | SHINOJ PATHICKAL JOY — role=director, posted/directs **KARAMA** (branch_id=KARAMA). NOTE: earlier docs wrongly said BARSHA. Performance-Review privacy scopes him to KARAMA only. DOB 08/12/1981 |
| Employee (sales) | 014 | 28021978 | KARAMA | SURESH — DOB 28/02/1978 |
| Manager (Deputy Manager-Sales) | 017 | 17071989 | HAMDAN | DEHIN HARIDAS — role=manager (HAMDAN per HR, confirmed by user 06/10). pt.324: managers skip helpdesk approval and may flag a ticket **Emergency** (`ticket-emergency-toggle`). DOB 17/07/1989 |
| Manager (KARAMA store) | 133 | 22071986 | KARAMA | LAKSHMANAN PUTHEN VEEDU — `branches.KARAMA.manager_id` → approves staff helpdesk tickets from KARAMA (gets `ticket_approval_needed` WhatsApp + in-app). DOB 22/07/1986 |
| IT Level 2 (helpdesk) / IT head | 113 | 02061998 | HO | SHANBACKER CHONDRATH KANDY — `is_it_head`; Level 2 for it_hardware; portal_access procurement, it-assets, **escalation-board** (pt.325). Sees the Home Escalation board card. DOB 02/06/1998 |
| IT Level 1 (helpdesk) | 019 | 22021993 | HO | AHAMMED MANZOOR ("Mansur") — `ticket_routing_settings.it_hardware.level_1`; pinged `ticket_assigned` on every IT ticket; pt.326: sees Quick replies (`quick-reply-checking/-need_info/-fixed`) on open tickets. Level 2 = 113 Shanbacker (after 2 days · emergency 1), Level 3 = 007 Javeed (after 3 · emergency 2). DOB 22/02/1993 |
| External (Akons) stock uploader | 192 | DOB unknown here | — | AKHIL KUMAR — no branch/department; `portal_access` sales-analysis/sales-dashboard/stock-turn; pt.324: RBAC override `stock_turn: [view, add, view_all]` → may upload stock for EVERY store incl. HO. |
| Employee (sales) | 022 | 05051987 | KARAMA | DOB 05/05/1987 |
| Employee (sales) | 050 | 06071998 | MUSAFFAH | Asmita — DOB 06/07/1998 |
| Employee (sales) | 173 | 10111983 | SAFARI MALL | AKHILESH PERUVANGATTU — DOB 10/11/1983. **pt.304:** has 4 zero-making promo bills in Sep 2026 (true GP negative, incentive GP positive) → ideal for testing the Promo Loss Flag on the Incentives tab (`my-bills-promo-summary`, `gp-bucket-losing-promo`). |
| Manager | 018 | ~~13111983~~ **UNKNOWN — user changed his own password on 17/09/2026 07:32 UTC (real Abu Dhabi session, /change-password). Do NOT reset; use 057 / 114 / superadmin instead.** | MUSAFFAH | YAKOOB KOPPAN — role=manager. Manages MUSAFFAH + SILVER-MUSSAFAH (`branches.manager_id`; procurement scope derives from it since pt.274). `portal_access` is EMPTY (no portal login) — grant `['procurement']` via `PUT /api/users/018/portal-access` to test the embedded Procurement as a store manager, then revert to `[]`. pt.276: he can raise requisitions from the APP (Home → My store requisitions → **+ New** → `/procurement/new-requisition`) without any portal grant; PR-2026-0001 (MUSAFFAH) is the seeded aging example (backdated 4 days, already nudged). DOB 13/11/1983 |
| Manager (Procurement, HO) | 114 | 31101987 | HO | JEBY VARGHESE — role=manager, dept SUPPLY CHAIN MANAGEMENT. **pt.278:** RBAC override `stock_turn: [view, export, view_all]` → Stock Turn tile on Home + chain-wide report (view_all lifts branch scope for Stock Turn only); `portal_access=['stock-turn','procurement']` → web portal login with Stock Turn + Procurement. pt.279: in `procurement_ids` (procurement team → Raise PR / Hold reorders buttons on Stock Turn rows, PO raising, delivery/aging alerts). His Set Sales Targets roster is EMPTY by design (no sales staff at HO). DOB 31/10/1987 |
| Manager | 021 | 15111990 | SAFARI MALL | AMEERSHAN NASARUDEEN — role=manager, SENIOR EXECUTIVE-SALES. Used to verify Workflows module is HIDDEN for managers (RBAC workflows=False). DOB 15/11/1990 |
| Director (Finance HO) | 107 | 31051988 | HO | THARIQUE — Head Finance & Accounts. pt.279: Budget Controller + Finance approver (`budget_ids`/`finance_ids`), portal_access now includes `procurement`. |

> **pt.288 (2026-09) privacy allow-lists — extra test accounts:** `170 / 08022003` MAZZIN (director, BARSHA — directory-only profile view, store-scoped Security Log, CAN create tasks via Assign-Tasks sub-module), `178 / 07111996` AHAMMED AFREEDY (zonal_director BARSHA+MUSAFFAH — store-scoped Security Log), `107 / 31051988` THARIQUE (Compare Branches allow-list). Full employee records: only 007 / 110 / superadmin (+ own record). 'Security today' card + /security/events: only 007 / 110 / superadmin. Compare Branches: 007 / 107 / chairman 001 / superadmin. Whole-company Security Log: 007 / 110 / superadmin / chairman / md.
| Manager (Procurement, HO) | 058 | 19041986 | HO | DINESH — pt.279 procurement team (`procurement_ids`), portal_access `['procurement']`; pt.321 PO owner of `gold_stock` (Dashboard 'Reorder Gold Stock' shortcut). DOB 19/04/1986 |
| Director | 057 | 05081988 | MUSAFFAH | AFNAS CHONARATH KANDI — role=director. assigned_branches HAMDAN/MUSAFFAH/SILVER-MUSSAFAH. **pt.277: Store Head approver for MUSAFFAH / SILVER-MUSSAFAH requisitions** (branch director → first stage of the PR chain); his Home card shows the approver inbox with Approve/Return/Reject quick actions. DOB 05/08/1988 |
| Director / Finance HOD | 107 | 31051988 | HO | THARIQUE PONNAMBATH MADOLIL — role=director, department=FINANCE & ACCOUNTS, **HOD of Finance** (masters.metadata.hod_id). Sees ALL Finance-routed helpdesk tickets cross-branch. DOB 31/05/1988 |
| Employee / IT HOD | 113 | 02061998 | HO | SHANBACKER CHONDRATH KANDY — role=employee, department=IT, **HOD of IT**. Sees ALL IT-routed helpdesk tickets. **pt.307/pt.310: `portal_access=['procurement','it-assets']`** (web Procurement + IT Assets portal modules; 107 THARIQUE also has `it-assets`) — as Category Head of IT & Electronics he gets Edit / Record quotation / Create PO / Hand back to IT on IT requests (`pr.can_source`). DOB 02/06/1998 |
| Employee (Stock Upload Monitor) | 081 | 19061999 | HO | BIMAL KALARICKAL CHANDY — role=employee, portal_access=['stock-turn']. DOB 19/06/1999. pt.127: sees the Stock Turn **Upload History for ALL branches** (cross-branch monitor allowlist `STOCK_UPLOAD_HISTORY_ALL_IDS`) but **CANNOT delete** a snapshot (delete restricted to `STOCK_UPLOAD_DELETE_IDS={107}` + admins). Delete button hidden in the portal for him (`can_delete:false`). |
| Employee (Budget Controller, pt.306) | 172 | 19101996 | HO | SHAMNAS AYYAR — role=employee, dept R&D. **Procurement `budget_ids=['172']`** (Budget Controller stage) since 2026-10-02. Sees the Procurement tile (team member). DOB 19/10/1996 |
| Employee (IT engineer) | 019 | 22021993 | HO | AHAMMED MANZOOR — role=employee, dept IT. Assignee of Bimal's TKT-2026-00004 (now `pending_procurement`, linked PR-2026-0087). Can "Send to Procurement" on IT tickets (IT team / assignee). DOB 22/02/1993. **pt.316:** helpdesk `it_hardware.level_1` → every auto IT **setup ticket** (ITH014 user-ID/software · ITH015 device setup) lands on him; 113 is level_2. |

> **⚠ pt.316 (04/10/2026) — Helpdesk tickets & QA cleanups.** `TKT-2026-00004` (Bimal's laptop → PR-2026-0087) was deleted by a QA cleanup after the old count-based numbering re-issued its number to a test ticket; it was **re-created** by `backend/scripts/restore_tkt_2026_00004.py` (content from the PR, pre-02/10 timestamps approximate, `restored{}` block). Ticket numbers now come from `ticket_counters` (`TKT-<year>`, seeded from the highest existing number, never reused) and `tickets.ticket_id` has a unique index. **Rules for tests:** never delete tickets by number alone — match the QA marker (`setup_for_pr.pr_id` in your created PR ids, or a `QA…` prefix in title/description); reset `ticket_counters.TKT-2026.seq` to the highest REAL number after cleanup (currently 4). The helpdesk in production holds ONE real ticket (TKT-2026-00004) — leave it alone.
| (pt.308) IT Assets module | 113 / 019 (manage) · 081 (own only) · 107 (view all) | see above | — | Route `/it-assets` (API `/api/assets`). Assign body uses `to_employee_id`, list filter `holder` (session guard treats `employee_id` as identity). Register is EMPTY in production — do not leave test assets (shared DB); `it_asset_counters` reset to start at NJ-XXX-0001. |


| Director (KARAMA) | 012 | 08121981 | KARAMA | SHINOJ PATHICKAL JOY — role=director, leads KARAMA. Target Audit Log scopes to KARAMA only. DOB 08/12/1981 |
| Director (HAMDAN) | 152 | 28011991 | HAMDAN | SUNAND THUNDIKANDY PEETAKANDY — role=director, leads HAMDAN (assigned_branches=[HAMDAN]). Used to verify Sales-Dashboard drill-down branch scoping (24K products, gold-weight breakdown). DOB 28/01/1991 |
| Marketing (CRM view-all) | 064 | 14051991 | HO | KEERTHI MOHAN — role=employee, `crm_view_all:true` (sees all stores' CRM). DOB 14/05/1991 → **`14051991`**. ⚠️ pt.121 handoff wrongly listed `14121995` — that WRONG value locked this account during testing (2026-06-07); unlocked by clearing the test `login_failed` entries. Use `14051991`. |
| Marketing (CRM view-all) | 149 | — | HO | ZEBA NAFEESA — role=employee, Marketing Coordinator, `crm_view_all:true`. Password = her DOB DDMMYYYY (not verified here). |

> **Default-password scheme (P3):** Default password = employee **DOB as DDMMYYYY** (e.g. 007 DOB 1986-10-25 → `25101986`). Employees with **no DOB default to `1`**. As of 2026-06-08 all 122 active employees (DOB on record) were bulk-reset to their DOB password; the 38 resigned/not-in-file accounts are unchanged. `must_change_password=False` (DOB IS the working password, no forced change).

> **pt.143 (2026-06) — Password Policy (go-live DOB enforcement):** New admin switch in Portal → **System Settings → Password Policy** (`GET/PUT /api/settings/password-policy`, `db.settings` doc `setting_type='password_policy'`, `config.enforce_dob_change`). **Currently OFF** (default; flip ON at go-live only). When ON: any user who logs in still using their DOB default is auto-detected (`helpers/auth.still_on_dob_default` bcrypt-verifies the DOB default against the stored hash) and forced to change (`must_change_password=True` → existing change-password modal on both frontends). New passwords must pass strength (min 8 + UPPER + lower + digit + special) and are NEVER allowed to be the DOB default or all-numeric (`is_weak_new_password`). PUT gated to `is_admin` OR role∈{superadmin,hr}; needs `requested_by` employee_id. All test-account passwords in the table above are UNCHANGED (DOB defaults still valid while enforcement is OFF). During pt.143 self-test, 038's password was briefly changed then **reset back to `30031996`** — still valid.

## Mobile OTP Login (NEW 2026-07-20) — WhatsApp-delivered one-time passcode
- **Additional** login path alongside Employee ID + password (both still work). Login screen has a toggle: **Employee ID** | **Mobile OTP**.
- Endpoints: `POST /api/auth/otp/request {mobile_number}` → `POST /api/auth/otp/verify {mobile_number, code}` (returns the SAME `{user, session_policy}` payload as `/login`).
- OTP is 6 digits, single-use, expires 5 min; resend cooldown 45s; max 5 verify attempts; bcrypt-hashed at rest; TTL-purged (`login_otps` collection).
- **PREVIEW TESTING:** SAFETY_MODE suppresses the real WhatsApp send, so `/request` returns the code as **`dev_otp`** in the JSON (and the login UI auto-fills it + shows "Preview code (test only): …"). On production `dev_otp` is NEVER returned; the code arrives on WhatsApp.
- Test mobiles (active staff, from `users.mobile_number`): **025** `+971545495242` (NIKHILDAS), **067** `+971547495824` (CHARLENE), **058** `+971507980093` (DINESH), **003** `+971562456916` (SAMEER). Accepts local formats too (e.g. `0545495242`) — normalized to +971 (UAE default).
- Edge cases: unknown number → 404; number linked to >1 ACTIVE user → 409 (use ID+password); too-soon resend → 429.
- **Remember me** checkbox (password mode) + prefill of last-used ID/mobile via AsyncStorage `last_login_id` / `last_login_mobile`.
- **Biometric (Face ID / Fingerprint)**: NATIVE ONLY (`expo-local-authentication` + `expo-secure-store`). Hidden on web (preview) — CANNOT be tested in the web preview; needs a real device build. After any successful login on native, the app offers to enable it; stores only the employee_id in the OS secure enclave.



## Velocity Radar Drill (v213.35-37) — fixture supplier
The May-2026 seed reliably surfaces **PPM CHAINS  GOLD AND JEWELLERY AND DIAMOND TR** as
the top-fading row (sub_brand `—`, collection `GENERIC`).
- Window: 2025-12-01 → 2026-05-31
- Totals: 355 pcs · AED 3,035,808 (Chairman 001 scope, all branches)
- L1 top product: `22 KARAT CHAIN` 299 pcs (84.2%)
- L2 only category: `GOLD JEWELLERY` 100%
- L3 sub-categories: MACHINE MADE 295 pcs (98.7%), HOLLOW 2 pcs (0.7%), CHAIN TYPE 2 pcs (0.7%)
- L4 collection: `GENERIC` 295 pcs (100%)
- Under Director 098 (HAMDAN-only scope): drops to 72 pcs — proves branch privacy

## API Testing
- Base URL: Check EXPO_PUBLIC_BACKEND_URL in /app/frontend/.env
- **IMPORTANT (fork env, 2026-06-18 part 4):** This fork's LIVE preview URL is **`https://nishka-one-preview-5.preview.emergentagent.com`** (matches `EXPO_TUNNEL_SUBDOMAIN` + the pod's `preview_endpoint`; verified `/api/health`=200, `/api/branches`=200). `EXPO_PUBLIC_BACKEND_URL` in `frontend/.env` correctly points here and the app uses it. (`REACT_APP_BACKEND_URL` still shows the dead old-fork `nishka-pdf-debug` but is only a fallback and unused since EXPO_PUBLIC is set.) Each fork gets a new subdomain — re-read `frontend/.env` `EXPO_PUBLIC_BACKEND_URL` / pod `preview_endpoint` if unsure.

> **SAFARI BRANCH CANONICAL NAME (2026-06-22):** The Safari branch is now ONE canonical name **"SAFARI MALL"** (short) everywhere — data + alias maps + masters code all migrated from the legacy "SAFARI MALL-SHARJAH". Director 043 / Manager 021. If any "SAFARI MALL-SHARJAH" resurfaces, re-run `python scripts/migrate_safari_canonical.py --commit`. Short-name display on production requires a REDEPLOY.

> **BRANCHES TEMPORARILY OFF (2026-06-18, user request):** **MEENA BAZAR** and **SILVER-MUSSAFAH** are set `metadata.is_active=false` (Branch Management → Active toggle). They are hidden from the Sales dashboard, Walk-Ins, Set Targets/Performance, all branch pickers, and the Daily Sales Report. SAFARI MALL-SHARJAH stays ON (opening). Reversible: flip Active back ON in Branch Management. Daily Sales Report recipient 098 (MEENA BAZAR director) was removed while it's off.

## Notification Schedules — CONFIGURED LIVE (2026-06-04, shared prod DB)
- **Daily Sales Brief (morning_brief)**: 12:00 PM UAE, daily. Email → javeed@nishkajewellery.com + chairman@morickapgroup.com (Chairman 001). WhatsApp → +971564562916 (Chairman, auto-resolved). channels {email:true, whatsapp:true}.
- **Weekly Stock Radar (weekly_radar)**: Mondays 09:00 UAE. Email → javeed@nishkajewellery.com + vibin@nishkajewellery.com (Vibin 006). WhatsApp → +971509276916 (Vibin, MANUAL OVERRIDE — his stored mobile `9739090916` was missing country code). channels {email:true, whatsapp:true}.
- NOTE: schedule config lives in shared MongoDB Atlas (preview+prod share it) so it's already live; but the WhatsApp DISPATCH CODE only runs in prod after a Render redeploy.

## WhatsApp (ConnectPanels / Engati) — WORKING & DELIVERING as of 2026-06-04
- Template `nishka_one_alert` (Utility) is APPROVED by Meta. Live delivery to +971502800896 CONFIRMED by user (screenshot).
- **ROOT-CAUSE FIX**: template's registered language is **`en_US`** (NOT `en`). Config `notification_channels.template_lang` was `en` → Engati reported "template no longer available". Updated to `en_US` → delivers. ALWAYS match the template's WABA language exactly.
- Namespace (shared, customer-level): `48802c7b_aafe_4620_98d8_ff8df912f76e` (currently NOT sent; v2 resolves by name+lang — works without it).
- List all WABA templates + their exact language via Engati v1.0 endpoint:
  `GET {api_base}/bot-api/v1.0/customer/{customer_id}/bot/{bot_key}/templates?limit=500` (Authorization: Basic <api_key>). Returns `waba_templates[]` with name/language/status/components.
- Body of `nishka_one_alert`: `🔔 *Nishka One*\n\n{{1}}\n\nAutomated notification - please do not reply` (single {{1}} body var).
- Test endpoint: `POST /api/whatsapp/engati/send-notification {phone, message, title}`. Central app router `routes.whatsapp_service.send_whatsapp_text` routes through Engati automatically.

## SMTP / Email (M365) — WORKING as of 2026-06-04
- Mailbox `nishkaone@nishkajewellery.com` via `smtp.office365.com:587` STARTTLS now AUTHENTICATES successfully (App Password "smtpapp"). The user disabled M365 Security Defaults + enabled Authenticated SMTP, which cleared the long-standing `535 5.7.139` block.
- App Password is stored in DB (`email_config`, `email_settings.smtp`, `notification_channels`) — NOT in this file (it's a secret).
- Verified: raw socket AUTH+send OK, in-app `send_email()` OK, audit reminder/escalation emails sending, Morning Brief `/api/email-settings/morning-brief/run-now` → `sent:1, failures:[]`.
- Health check: GET /api/health
- Login: POST /api/login with {"employee_id": "006", "password": "1"}

## Walk-In Testing
- Live entry: POST /api/walk-ins/live-entry {"employee_id":"006","group_size":3,"category":"purchase"}
- Live feed: GET /api/walk-ins/live-feed?employee_id=006
- Shift summary: GET /api/walk-ins/shift-summary?employee_id=006
- Set target: POST /api/walk-ins/target?employee_id=006 {"branch":"HO","daily_target":50}
- Get target: GET /api/walk-ins/target?branch=HO

## Test Targets Set
- HO branch: 50 groups/day (set by COO 006)
- BARSHA branch: 40 groups/day (set by Manager 012)

## Incentive Audit / Notify (13/05/2026 - GCGB fix + P1 notify feature)
- Audit page route (mobile): /director/incentive-audit
- Audit endpoint: GET /api/sales-dashboard/incentive-audit?year=2026&month=5
- Notify endpoint (auth: director/coo/md/chairman/hr/superadmin):
  POST /api/sales-dashboard/incentive-audit/notify?year=Y&month=M&notified_by=EID&dry_run=true|false
- Status endpoint: GET /api/sales-dashboard/incentive-audit/notification-status?year=Y&month=M
- Asmita (050) May 2026 — pin direct_to_staff = AED 175.73 (was AED 162 pre-GCGB-fix)

## Metro Bundle Cache (debugging tip)
The dev-server's Metro cache can persist stale code through `.metro-cache` clears (seen in
v213.37). If a `data-testid` or guard added in sales.tsx is missing from the served bundle,
run:
```
rm -rf /app/frontend/.metro-cache /tmp/metro-* /tmp/haste-*
sudo supervisorctl restart expo
sleep 25
touch /app/frontend/app/\(tabs\)/sales.tsx
```
Then re-curl `http://localhost:3000/node_modules/expo-router/entry.bundle?platform=web&dev=true&hot=false&lazy=true&transform.engine=hermes&transform.routerRoot=app&unstable_transformProfile=hermes-stable`
and grep for the new code string to confirm freshness.


- Upload operator (Daily Sales publish allow-list, pt.292): `192` / `16091997` — AKHIL KUMAR (role employee, portal Sales Analysis access)

> **pt.318 (05/10/2026):** Forgot-password (WhatsApp OTP) tests must use the throw-away account created by `python backend/scripts/qa_reset_user.py create` → `9901 / 01011990` (mobile +971500009901, dept IT, flagged `qa_throwaway`) and `… delete` afterwards — never reset a real employee's password (shared DB). Password-policy enforcement switch is still OFF (user will flip it). All passwords above unchanged.

> **pt.333 (08/10/2026):** ITH018 "Request new laptop / mobile / device" — POST /api/tickets needs `device_kind` (400 otherwise); `for_employee {employee_id}` must be an active user (400 otherwise); cashier 101 → approval by 017 → assigned 019 → `send-to-procurement` works immediately (hardware_decision pre-set to buy). Requisition `for_employee` as 057 → PR for 018; approving to `approved` (superadmin override loop) creates the auto setup ticket with `created_by` = 018. Branch Management: MUSAFFAH director is now **178** (user change) — 057's PRs wait at Store Head 178.

> **pt.332 (08/10/2026):** Store Head rule — a Director raising his own PR skips the Store Head step (057 Afnas / MUSAFFAH → straight to Tech check 019); a manager-raised PR (018) still goes to the Director 057. Zonal director 178 (BARSHA+HAMDAN+MUSAFFAH) gets the FYI unless already in the chain. Coaching note `POST /api/payment-corrections/repeat-offenders/{alert_id}/coaching` — 017 (HAMDAN manager), 152 (HAMDAN director), admins; 101 / 107 → 403. Review `…/review` — 107 / admins; 017 → 403. Live data now: tickets TKT-2026-00004 (Bimal) + **TKT-2026-00005 (Yakoob's real closed PM correction, 06/10)**; PRs PR-2026-0087 + **PR-2026-0088 (Afnas' laptop, at Tech check with 019)** — never act on them in QA. Counters TKT-2026 → 5, PR-2026 → 88.

> **pt.331 (06/10/2026):** Low-rating follow-up `POST /api/tickets/{id}/low-rating/follow-up` — Shan 113 (Level 2), owner 019, IT head, admins; requester 101 / Finance 107 get 403. `GET /api/tickets/escalation/low-ratings` = board access (101 → 403). Test-data reset `GET /api/admin/test-data/inventory` + `POST …/reset` — superadmin / 007 only (107, 113 → 403); non-dry-run needs `confirm:"RESET"`. Portal Danger zone = System Settings bottom card (superadmin). QA rule unchanged: prefix `QA…`, clean by ticket_id, counter TKT-2026 → 4, PR-2026 → 87. Never click the real reset in the portal during QA — use the API dry run or pytest.

> **pt.330 (06/10/2026):** PM register `/tickets/pm-register` (Expo) + portal Escalation Board card — viewers = board access (directors/management/IT chain) ∪ `pm_finance_ids` (107) ∪ the PM owner; cashier 101 gets 403. One-tap rating: requester or the store's `branches.manager_id`/`director_id` (HAMDAN → 017 / 152) may `POST /api/tickets/{id}/rate`; IT (019/113) gets 403. Low rating (≤2) copies Level 2 113. QA rule unchanged: prefix test tickets `QA…`, clean `pm_repeat_alerts` by `trigger_ticket`, reset `ticket_counters.TKT-2026.seq` to the highest real number (4).

> **pt.334–337 (08/10/2026):** Spares — `GET /api/tickets/{id}/spares` IT side only (019/113/admins; 101/017 → 403); `POST …/spares/register {type, brand|model, hand_over}` and `…/spares/{asset_id}/handover` as 019 → ticket `ready_for_collection`, asset `pending_receipt`; beneficiary (ticket `for_employee`, e.g. 101) confirms via `POST /api/assets/{asset_id}/confirm-receipt` (ticket page `ticket-asset-confirm-<TAG>`, `/it-assets/<id>` `asset-confirm-btn`, or Home `my-assets-card`) → ticket closed. Joiner automation fires from `POST /api/employees/full?requested_by=110` (HR 110 / **27101994** — the earlier handoff's `02091994` was WRONG and cost a failed-login strike; a QA-caused `login_failed` audit row was removed). QA users for joiner tests: 9801 / 9802 (delete afterwards + `proc_joiner_log`). IT Assets register must stay EMPTY in prod: after QA delete `it_assets` with your marker and set every `it_asset_counters.seq` to 0 when the collection is empty. Counters now TKT-2026 → 5, PR-2026 → 88.

> **pt.338–341 (08/10/2026):** Kit editor `GET/PUT /api/procurement/joiner-kit/profiles` — HR 110 / 27101994 may PUT (cashier 101 → 403); preview `GET /api/procurement/joiner-kit/preview?designation=STORE+DIRECTOR&role=director&start_date=15/10/2026`. Reservation: `POST /api/tickets/{id}/spares/{asset_id}/reserve|release` as 019; a second ticket's handover of a reserved spare → 409. Timeline is in `GET /api/tickets/{id}` → `ticket.timeline`. Portal "+ Add Employee" is visible to 110 now (`emp-add-btn`). After QA always restore `seeded: true` on `starter-*` profiles if you PUT the kit list, delete QA users 98xx + `proc_joiner_log`, and reset counters (TKT-2026 → 5, PR-2026 → 88, `it_asset_counters` → 0 when `it_assets` is empty).

> **pt.342 (10/10/2026):** PO PDF — `GET /api/procurement/purchase-orders/{po_id}/pdf` (any PO viewer), `GET …/print-preview` (JSON ctx incl. signers), `PUT …/print-details` (procurement / admin / PO creator; 101 → 403). Signatures: `POST /api/users/{eid}/signature` multipart `file` (self or admin; 101 for 019 → 403), `GET /api/users/{eid}/signature` → png, `POST …/signature/remove` (DELETE blocked in preview). Settings `PUT /api/procurement/settings {company_phone, po_valid_days, po_terms[]}`; category `PUT /api/procurement/categories/it {…, po_checked_by_id, po_approved_by_id}`. 019 is in the Procurement team (can convert PR → PO). After QA: delete QA POs/PRs/suppliers, reset `proc_counters` PR-2026 → 88 / PO-2026 → 0 / SUP-2026 → 1, unset `users.signature` for test users, restore `po_terms` null / `po_valid_days` 30 / IT category signer ids "".

> **pt.345 (10/10/2026):** Signature pad everywhere — Expo Profile → Signature (`signature-draw-btn`, modal `signature-pad`, SVG canvas `signature-pad-canvas`; wait ≥1.5 s for the slide animation before reading its bounding box), Vite SPA `/my-signature` (`nav-my-signature`, `<canvas data-testid=signature-pad-canvas>`), PO page `po-signatures-sign-now` for a missing signer who is the logged-in user, portal shell `proc-sub-my-signature`, Employee Management `edit-signature-draw`. API `POST /api/users/{eid}/signature/draw {strokes, width, height}` (self or admin; ≥6 points). QA rule: 019 / superadmin must end with `signature: None`; remove via `POST …/signature/remove`. The Vite `Modal` is now a body portal (fixes the clipped modal inside `.rise` cards).

> **pt.346 (10/10/2026):** Signature board + one-tap links — `GET /api/procurement/signatures/board` (any signed-in procurement user; `manager` view for admins / procurement / finance / ops / 007 / HR), `GET /api/procurement/signatures/sign-link/{token}` (tokens come from `POST /api/procurement/purchase-orders/{po_id}/signatures/remind` → `proc_sign_tokens`), Expo `/sign?t=<token>` (works logged out → login → resumes). Draw on behalf: superadmin / admins / 007 / HR 110 / Procurement team (incl. 019) may `POST /api/users/{eid}/signature/draw` for another signer (cashier 101 → 403). QA rule: only ever set signatures for 019 / superadmin and remove them afterwards; **007 has a REAL signature — never remove it**. Delete `proc_sign_tokens` + `proc_signature_nudge_log` rows of QA POs. Counters after QA: PR-2026 88 / PO-2026 0 / SUP-2026 1 / TKT-2026 18 (TKT-2026-00018 is a real auto setup ticket for PR-2026-0088 — leave it). Portal sidebar items now have `data-testid="nav-<key>"` (e.g. `nav-users`).

> **pt.347 (10/10/2026):** Stock Turn targets — `PUT /api/sales-dashboard/stock-turn/settings/targets?employee_id=superadmin` (admin roles only; 101 → 403) accepts `custom_product_types [{label, keywords}]`, `branch_type_targets`, `branch_type_karat_targets` (type codes incl. new built-ins CHAINPENDANT/ANKLET/MOGAPPU/BLACKBEADS/NOSEPIN/CHUTTY/ARMLET/MATTY/OTHER and custom `C_<SLUG>`). Settings doc `app_settings._id='stock_turn_settings'`. QA rule: after tests restore `custom_product_types: []`, `branch_type_targets: {}`, `branch_type_karat_targets: {}` (all empty in prod as of 10/10). Portal: sidebar `nav-stock-turn`, modal `st-goals-modal`, section `st-types-section`; the page scrolls inside a container — use `page.evaluate("_stvToggleTypes('BARSHA','GJW')")` etc. Value-report ≈10 s cold.

> **pt.348 (10/10/2026):** Trailing digest — `GET/POST /api/sales-dashboard/stock-turn/trailing-digest/{status,run}?employee_id=superadmin` (admin roles; `run?dry_run=true` = preview, `only_me=true` = real send to the caller only — NEVER run `dry_run=false` without `only_me` on the shared DB). Settings key `stock_turn_settings.trailing_digest` (defaults enabled/25 %/10:30 UAE/top 10/30 days/extra_ids []) — restore after QA; also `$unset trailing_digest.last_sent` if a run set it; delete QA rows in `stock_turn_trailing_digest_log` and `notifications.type='stock_turn_trailing_digest'`. Keyword preview `GET …/stock-turn/product-type-preview?employee_id=…`. Expo Stock Turn: `/director/stock-turn` → `st-value-toggle` → `st-value-expand-<BRANCH>-<CODE>`.

> **pt.349 (10/10/2026):** Target history `GET /api/sales-dashboard/stock-turn/settings/history?employee_id=superadmin`, restore `POST …/settings/history/{id}/restore?to=before|after`; single-cell targets `PUT …/settings/targets/cell` {branch, code, type, karat?, value, all_stores}. QA rule: wipe `stock_turn_target_history` after tests (prod log should only hold real changes) and restore branch_type_targets/branch_type_karat_targets to {}. Portal download links use a 5-min `?_tk=` token — `_dlStale()` → `_openWithFreshToken()`; to force the stale path in Playwright: `page.evaluate("_dlTokenAt = Date.now()-10*60*1000")`. Expo: `openAuthedUrl()` in services/api.ts.

> **pt.350 (11/10/2026):** PO PDF — `proc_settings.company_phone` must stay '' unless Javeed enters the office landline (his mobile 971 50 280 0896 must NOT reappear). Supplier `address2`, PR lines `brand`/`model`. Live user test docs: PO-2026-0002 (po_id 8f0cbff6-237e-41a7-8f58-83100473d527, supplier JAVEED KERNDOLLY AZEEZ) — read-only for QA. Stock Turn cell endpoint without `type` edits `branch_targets` (prod has KARAMA GJW 1.5 — keep it).

> **pt.353 (12/10/2026) — Travel module.** Roles from `GET /api/travel/settings`: Ops Head **007 / 25101986**; travel desk **187 / 15101998** (AMINA, portal_access `travel`; also 081 Bimal / 19061999); Accounts 081/192/111/140 + finance head **107 / 31051988**. Requester/traveler for QA: **014 / 28021978** (line manager = **133 / 22071986**), colleague for group trips **022 / 05051987**. Expo: `/travel`, `/travel/new`, `/travel/profile`, `/travel/<trip_id>`; portal: `<base>/api/portal?page=travel&route=/travel` (desk) · `/travel/accounts` (bills). Home tile = RBAC key `travel` (Permission Center). QA rule: reason must start with `QA`; clean with `python backend/tests/qa353_cleanup.py` (also resets `travel_counters`); never DELETE on preview. Production travel data is EMPTY as of 12/10 (first real trip = TR-2026-0001).
> **pt.354 (12/10/2026)** — Travel phase 2: desk/Accounts fully in-app (Expo `/travel/desk`, trip page desk panel), `/travel/calendar`, `/travel/reports`; portal `/travel/calendar`, `/travel/reports`. Passport-nudge cron: `POST /api/cron/travel-passport-nudges` with `Authorization: Bearer $WEBHOOK_CRON_SECRET` (backend/.env) + `X-Webhook-Id` → 202 (needs a LIVE trip with passport/visa expiring within 6 months of departure). Identity guard: pass colleague ids as `traveler` (query/body), never `employee_id`. Pytest: `RUN_LIVE_DATA=1 python -m pytest backend/tests/test_iter502_pt354_travel.py`.
