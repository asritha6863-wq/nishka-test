# Nishka One - Changelog

## April 1, 2026
### Team Assignment & Manager Visibility
- Built "Team Assignment" page in Admin Portal for bulk assigning manager/director/HOD/reviewers to employees
- Added backend APIs: `bulk-assign`, `clear-assign`, `team-assignments`, `managers-list`
- Added Team Tickets API (`GET /api/tickets/team/{employee_id}`) for managers to see their team's tickets
- Updated ticket tab-counts to include `team-tickets` count for manager roles
- Added "Team Tickets" tab in mobile/web Tickets Hub for managers/directors
- Fixed route ordering: all new routes placed before `/users/{employee_id}` catch-all
- Icons verified working (not squares) in current preview

## March 31, 2026
### Profile Approval & Ticket Improvements
- Fixed Profile Approval iframe `window.confirm` block with inline React UI
- Hidden "Store Director" approval warning for Head Office employees
- Standardised ticket timestamps to UTC via `datetime.now(timezone.utc)`
- Changed "Store" label to "Location" for HO tickets
- Migrated Ticket Categories from hardcoded dict to `ticket_categories` DB collection
- Added Ticket Categories Management screen in Admin Portal
- Added ticket_categories to DB auto-sync export in build.sh

## Earlier
- Full Employee Management (CRUD, bulk upload, profile editing with HR approval)
- Form Management, Score Dashboard, Store Ranking
- RBAC & Module Permissions
- Ticketing System with routing, SLA, categories
- SOP Management
- Incentive Settings
- Admin Management, Login Audit, DB Backup
- Employee CRUD, Profile Requests, Audit Logging
