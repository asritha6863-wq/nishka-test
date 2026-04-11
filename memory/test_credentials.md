# Test Credentials

## User Accounts
| Role | Employee ID | Password | Branch |
|------|------------|----------|--------|
| SuperAdmin | superadmin | 1 | ALL |
| COO | 006 | 1 | HO |
| Manager | 012 | 1 | Branch |

## API Testing
- Base URL: Check REACT_APP_BACKEND_URL in /app/frontend/.env
- Health check: GET /api/health
- Login: POST /api/login with {"employee_id": "006", "password": "1"}

## Walk-In Testing
- Live entry: POST /api/walk-ins/live-entry {"employee_id":"006","group_size":3,"category":"purchase"}
- Live feed: GET /api/walk-ins/live-feed?employee_id=006
- Shift summary: GET /api/walk-ins/shift-summary?employee_id=006
- Mobile check-in: POST /api/attendance/mobile-checkin-toggle with {employee_id, allow_mobile: true}
