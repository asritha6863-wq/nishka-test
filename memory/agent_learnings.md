
## 13/10/2026 — pt.362 lesson
- NEVER delete with a broad `$regex` on free-text fields (e.g. "Kochi") in shared prod collections (`notifications`). Match on ids (trip_id / reference_id / number) only. Two security notifications were deleted by accident and restored from `security_events`.

- pt.525: when adding a query param to an existing FastAPI route, grep the function body for a loop/local with the same name (e.g. `for branch, ... in`) — it silently overwrites the param.
- pt.525: attendance late → half-day rule lives in `attendance_sheet.LATE_DEFAULTS` unless HR saved `attendance_sheet_settings{key:'late'}`.
- pt.526: salary / attendance-sheet rights = Permission Center keys `payroll_salary` / `attendance_sheet` (registry + hr defaults). Portal Access ticks write the same override via `_PORTAL_ACTION_MODULES` (sensitive → unticked = []). Salary import tests must never save real employees — use the in-process path with `salary_sheet.employees` monkeypatched to QA 9013.

- pt.561: Render's frontend static build auto-runs `npm install` from `frontend/package-lock.json` (yarn.lock is NOT in git). After ANY frontend dependency change (`yarn add` / `npx expo install`), regenerate the lock: copy package.json + yarn.lock to a temp dir → `npm install --package-lock-only --ignore-scripts` → copy package-lock.json back; check with `npm ci --ignore-scripts --dry-run`. A stale lock makes Render re-resolve fresh versions every build (E404 on just-published packages).

- pt.580: quote-scan numbers — net = list price × qty − discount; est_total / PO total are INCL. VAT (fx.request_totals). Never add VAT on top of est_total in the UI (Lifecycle poPrefill bug). Data fixes for live go in an idempotent boot function guarded by the old values (fix_vat_pos_580) — the preview DB is a frozen copy, live is only reachable read-only.

- pt.634: in portal tests NEVER click a Permission Center matrix row (`row-<key>`) — only its first cell (`row-<key>` td:first-child) expands the lines; every other cell is a role switch (`_upcToggleAll`) and saves the whole role (a stray click switched My Duty off for the chairman role for a few minutes; restored from `permission_audit_log.before` through PUT /permissions/chairman + /module-permissions/chairman). Suites snapshot `rbac_permissions` + `module_permissions` and compare at the end.
- pt.634: `verify_permission` in-process costs ~2.5 s per call (remote DB) — never loop it over all staff; sample + `asyncio.gather`.
- pt.634: test suites must not hard-delete: cancel / mark rows, or call the app's own remove actions in-process (`duty_roster.delete_roster`, `clear_weekly_off` keep a copy in `duty_roster_trash`; `duty_roster_cover.cancel_for_leave` withdraws sick notes).
