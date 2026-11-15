
## 13/10/2026 — pt.362 lesson
- NEVER delete with a broad `$regex` on free-text fields (e.g. "Kochi") in shared prod collections (`notifications`). Match on ids (trip_id / reference_id / number) only. Two security notifications were deleted by accident and restored from `security_events`.

- pt.525: when adding a query param to an existing FastAPI route, grep the function body for a loop/local with the same name (e.g. `for branch, ... in`) — it silently overwrites the param.
- pt.525: attendance late → half-day rule lives in `attendance_sheet.LATE_DEFAULTS` unless HR saved `attendance_sheet_settings{key:'late'}`.
- pt.526: salary / attendance-sheet rights = Permission Center keys `payroll_salary` / `attendance_sheet` (registry + hr defaults). Portal Access ticks write the same override via `_PORTAL_ACTION_MODULES` (sensitive → unticked = []). Salary import tests must never save real employees — use the in-process path with `salary_sheet.employees` monkeypatched to QA 9013.
