# Nishka One - Employee Performance Management System
## Product Requirements Document

### Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management with HR approval cycles, and dynamic master settings for system-wide dropdowns across both mobile and admin portals.

### Architecture
- **Backend**: FastAPI (Python) on port 8001
- **Frontend**: React Native Expo (web + mobile) on port 3000
- **Admin Portal**: Vanilla JS `portal.html` served via FastAPI
- **Database**: MongoDB
- **DB Sync**: Auto-sync mechanism via JSON export/import on build (build.sh -> production_sync_data.json -> server.py startup)

### Core Modules Implemented
1. Authentication & RBAC (role-based access with granular permissions)
2. Employee Management (CRUD, soft-delete, HR approval for profile changes)
3. Form Management (dynamic forms, assignments, scoring)
4. Helpdesk / Support Tickets (categories, routing, SLA, escalation)
5. Incentive & Scheme Management
6. SOP Management
7. Task Management (compliance tracking)
8. Master Settings (branches, departments, designations, etc.)
9. Notification System
10. Admin Portal (full management dashboard)

### Key Technical Concepts
- **DB Auto-Sync**: build.sh exports preview DB to JSON; server.py imports on startup
- **Expo Web Fonts**: build.sh extracts .ttf to /fonts/, injects JS preloader into index.html
- **Ticket Categories**: DB-backed (MongoDB `ticket_categories` collection) with admin CRUD UI
- **Profile Approval**: 2-click inline confirmation (no window.confirm for iframe compatibility)
- **Timezone**: All frontend dates display in UAE timezone (Asia/Dubai, UTC+4)

### Upcoming Tasks (Priority Order)
- P0: Attendance & Leave Management Module
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator in Admin Portal
- P2: Task Management Module
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P4: Refactor portal.html monolith
- P4: Consolidate Product Categories into Masters
