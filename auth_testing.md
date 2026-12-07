# Auth testing — Nishka One (custom session auth, kept as is)

The app has ONE login system: employee ID + password → session JWT (`helpers/session_auth.py`). Staff app = `Authorization: Bearer`;
admin portal = HttpOnly cookie sent only with `X-Portal-Session: 1`. Never add a second login. Test accounts and the password
variable are in `/app/memory/test_credentials.md` (QA accounts 9001 / 9011 / 9012 / 9013 only — never sign in as real staff).

## View As Staff (pt.617) + reason + one-click hand-over (pt.619)
- Who: Super Admin and 007 only (`helpers/view_as.can_use`). A QA admin may only view QA accounts.
- Every view needs a reason (`reason`, 3–200 letters): `POST /api/view-as/start {employee_id, surface, reason}` → 400 without it.
- Normal view: the viewer's own session + header `X-View-As: <grant>` → answered as the person, reads only (403 `view_only` on changes).
- One click from the portal: `POST /api/view-as/handoff {employee_id, reason}` → `{code, seconds: 60}` (only the SHA-256 of the code is
  stored). The staff app opens `/view-as?code=…` and calls **public** `POST /api/view-as/redeem {code}` → `{token, grant, user}`.
  - the code works once, for 60 seconds, and only while the view is not ended;
  - `token` carries claim `vo` = the view id: it is NOT a sign-in. Without the matching grant every call is 403 `view_as_ended`;
    the viewer's own calls (`/api/view-as/*` except `me` and `stop`, `/api/auth/logout`) are 403 `view_only`; it is never renewed
    (no `X-Refreshed-Token`) and expires with the view (≤ 60 min).
- Security Log: `GET /api/security/view-as` rows carry `reason`, `one_click`, `state` (`not_opened` / `open` / `ended`); `handoff_hash`
  never leaves the server.

## Suites (run ONE at a time, with nohup)
- `python3 /app/tests/t619_one_click_reason_export.py` — 60 checks, HTTP (~60 s)
- `python3 /app/tests/ui619_one_click.py` — 34 checks, portal + Expo web (~2.5 min)
- `python3 /app/tests/t617_view_as_training_admin.py` — 103 · `python3 /app/tests/ui617_view_as.py` — 48 · `python3 /app/tests/ui609_portal_cookie.py` — 18
