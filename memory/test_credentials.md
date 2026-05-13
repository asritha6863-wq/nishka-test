# Test Credentials

## User Accounts
| Role | Employee ID | Password | Branch |
|------|------------|----------|--------|
| SuperAdmin | superadmin | 1 | ALL |
| COO | 006 | 1 | HO |
| Director | 043 | 1 | HO |
| HR | 110 | 1 | HO |
| Manager | 012 | 1 | BARSHA |
| Employee (sales) | 014 | 1 | KARAMA |
| Employee (sales) | 022 | 1 | KARAMA |
| Employee (sales, GCGB-affected) | 050 | 1 | MUSAFFAH |

## API Testing
- Base URL: Check REACT_APP_BACKEND_URL in /app/frontend/.env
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

