# Test Credentials

## User Accounts
| Role | Employee ID | Password | Branch |
|------|------------|----------|--------|
| SuperAdmin | superadmin | 1 | ALL |
| COO | 006 | 1 | HO |
| Director | 043 | 1 | HO |
| HR | 110 | 1 | HO |
| Manager | 012 | 1 | BARSHA |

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
