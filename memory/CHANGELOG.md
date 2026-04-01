# Nishka One - Changelog

## 2026-04-01: Bug Fixes (4 Issues Resolved)
- **Profile Approval Fix**: Replaced `window.confirm` (blocked in iframe) with 2-click inline confirmation. Click Approve -> Shows "Confirm Approve" + "Cancel" -> Click Confirm to apply changes. Backend allowed_fields expanded to include bank, passport, visa, emirates_id fields.
- **Ticket Approval Message Fix**: Dynamic message based on user role/branch. Senior roles (hr, manager, director, etc.) see "directly assigned". HO staff see "Department Head". Store staff see "Branch Manager/Director". Success message also context-aware.
- **UAE Timezone Fix**: `formatDateTime` in ticket detail uses `timeZone: 'Asia/Dubai'` (UTC+4). Backend `datetime.utcnow()` replaced with `datetime.now(timezone.utc)` throughout tickets.py. Label changed from "Store" to "Location".
- **Ticket Categories Management**: Moved from hardcoded `TICKET_CATEGORIES` dict to MongoDB `ticket_categories` collection. Added CRUD APIs (POST/PUT/DELETE /api/ticket-categories). Added admin portal "Ticket Categories" page with Add/Edit/Deactivate/Reactivate and issue type management. Categories auto-seed from defaults on first load. Added to build.sh export list for production sync.

## Previous Changes (Pre-Fork)
- Production Icons Fix (font extraction + preloader)
- DB Auto-Sync Mechanism (preview -> production via JSON)
- Ticket Routing Config Fix (corrected wrong assignee)
- "My Tickets" Visibility & RBAC Fix (helpdesk_my_tickets permission)
- Module Permissions, RBAC, Helpdesk SLA Settings
- Form Management, Score Dashboard, Store Ranking
- Incentive Settings, SOP Management
- Employee CRUD, Profile Requests, Audit Logging
