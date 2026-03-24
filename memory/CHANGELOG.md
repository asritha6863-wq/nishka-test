# Nishka One - Changelog

## March 24, 2026 - Server Modularization + API Docs + Portal Fixes

### Server Modularization (MAJOR REFACTORING)
- **Split `server.py`**: 10,999 lines to 110 lines (21 route files + 7 helper modules + database.py)
- **Created `/app/backend/routes/`**: auth, users, branches, departments, designations, forms, responses, permissions, schemes, notifications, settings, sops, tasks, tickets, targets, scores, sales, reports, portal
- **Created `/app/backend/helpers/`**: auth, scoring, notifications, audit, permissions, serialize
- **Created `/app/backend/database.py`**: Centralized MongoDB connection module
- **Testing**: 35 API endpoints verified (100% pass rate) via testing agent (iteration_38.json)
- **Backup**: Original monolith preserved as `server_original.py`

### API Documentation
- Added FastAPI auto-docs at `/api/docs` (Swagger UI) and `/api/redoc` (ReDoc)
- 21 tag groups covering all 195 endpoints with descriptions
- OpenAPI 3.1 spec available at `/api/openapi.json`

### Portal Verification (P0 Complete)
- **Create Form modal**: VERIFIED - renders correctly, submits to POST /api/forms
- **Create SOP modal**: VERIFIED - renders correctly, submits to POST /api/sops
- **Fixed**: Duplicate `isActive` variable declaration in portal.html that was breaking all JS functions
- **Fixed**: Missing `DESIGNATIONS` constant in sops.py and designations.py route files

## Previous Session Highlights
- Helpdesk Store Confirmation UI (Reject/Confirm modals)
- Render Deployment Fix (removed emergentintegrations/litellm from requirements)
- Admin Score Weights UI (sliders in mobile settings + portal)
- RBAC Permissions Fix (default permissions override bug)
- Ticket Submission UX (visual success screen)
- Web Admin Portal Overhaul (Helpdesk/SLA Settings, Roles & Permissions Matrix, SOP Management)
- Backend-Only Audit Logging & IP Geolocation
- Employee CRUD & Soft-Delete in portal
- Create SOP / Create Form modals added to portal
