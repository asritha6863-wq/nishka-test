# Nishka One - Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, detailed document expiry tracking, extensive security/audit logging, custom ticket routing, and specific employee-level admin controls bypassing standard role definitions.

## Tech Stack
- **Backend**: FastAPI + MongoDB
- **Frontend**: Expo React Native (Web/Mobile)
- **Admin Portal**: Monolithic vanilla HTML/JS (`portal.html`)
- **3rd Party**: OpenAI GPT-4o (user API key)

## Architecture
```
/app
  backend/
    routes/          # API routes (sales.py, permissions.py, tickets.py)
    helpers/         # Shared logic (permissions.py - RBAC schemas)
    static/portal.html  # Monolithic Admin Web Portal
    database.py
    server.py
  frontend/
    app/(tabs)/      # Bottom navigation (index.tsx - dashboard tiles)
    app/hr/          # HR pages
    app/modules/     # Hub pages (hr-hub, sop-hub, tickets-hub)
    components/      # Reusable UI
    store/authStore.ts  # Zustand state
    services/api.ts  # Axios client
```

## Key DB Collections
- `sales_data`: `{ month, category, employee_id, year, branch_id, sales_amount }` (Excel uploads)
- `sales_achievements`: Real-time sales records with date, incentive_earned
- `user_rbac_overrides`: Custom JSON permissions at employee level
- `rbac_permissions`: Default role-based permissions

## Completed Features
1. Nested sub-module RBAC with frontend mapping (Tickets hub, SOP hub, HR hub, Branches)
2. Automated ticket routing with custom routing rules
3. Complex form management with scoring and approvals
4. SOP time window compliance heatmaps
5. Data-driven visibility for Incentives/Sales dashboards
6. **Branch Drill-down for Executives (Chairman/MD/COO)** - Completed March 2026
   - Backend: `/api/sales/branch-drilldown/{branch_id}` with name resolution
   - Backend: Updated `/api/sales/total-retail` to include both `sales_achievements` + `sales_data`
   - Backend: Updated `_check_has_sales_data` for executive roles (company-wide check)
   - Frontend: Clickable store rows in "All Stores Performance" section
   - Frontend: Bottom-sheet modal showing employee-level sales breakdown
   - RBAC-gated: Only visible for chairman, md, coo roles with sales module enabled

## Key API Endpoints
- `GET /api/sales/branch-drilldown/{branch_id}` - Employee sales for a branch
- `GET /api/sales/total-retail` - Total retail with store breakdown
- `GET /api/my-modules/{employee_id}` - Dynamic tile visibility
- `GET /api/user-rbac/{employee_id}` - Sub-module permissions

## Upcoming Tasks (Prioritized)
### P1
- Attendance & Leave Management Module

### P2
- Email Notifications/Outlook Integration
- Custom Workflow Builder
- Reports & Analytics Dashboard
- Production Password Policy (DOB-based defaults)

### P3
- Incident Reporting System
- UAE Timezone Fix (UTC -> GMT+4)
- Refactoring `portal.html` (3,400+ lines)

## Test Credentials
- SuperAdmin: `superadmin` / `1`
- Chairman: `001` / `1`
- MD: `002` / `1`
- COO: `003` / `1`
- Director: `006` / `1`
- Standard User (Sales): `110` / `1`
