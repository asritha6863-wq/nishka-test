# Nishka One - Performance Management System

## Overview
Multi-level employee performance management system for Nishka Jewellery (UAE). Features include performance assessments, Helpdesk with SLA management, Web Admin Portal, scheme incentive tracking, and role-based dashboards.

## Tech Stack
- **Frontend**: React Native (Expo Web), Zustand state management
- **Backend**: FastAPI (Python), modular route architecture
- **Database**: MongoDB (Motor async driver)
- **Web Admin**: Vanilla JS/HTML portal (`portal.html`)
- **AI**: OpenAI GPT-5.2 via Emergent LLM Key (for PDF parsing/summaries)

## Architecture (Post-Modularization - March 2026)

```
/app/backend/
├── server.py              # 81 lines - App init, middleware, router includes
├── database.py            # MongoDB connection (db, client)
├── helpers/
│   ├── auth.py            # Password hashing, validation, generation
│   ├── scoring.py         # Score calculation, weights, AI summary
│   ├── notifications.py   # create_notification, create_bulk_notifications
│   ├── audit.py           # IP geolocation, audit logging
│   ├── permissions.py     # RBAC/module permission constants & enforcement
│   └── serialize.py       # MongoDB document serialization
├── routes/
│   ├── auth.py            # Login + password management
│   ├── users.py           # User/Employee CRUD, celebrations, documents
│   ├── branches.py        # Branch CRUD
│   ├── departments.py     # Department CRUD + entity audit logs
│   ├── designations.py    # Designation CRUD
│   ├── forms.py           # Form CRUD, approval, publish, questions
│   ├── responses.py       # Form responses, reviews, assessment routing
│   ├── permissions.py     # Module permissions + RBAC roles
│   ├── schemes.py         # Scheme incentives + bulk payments
│   ├── notifications.py   # Notifications + SLA check
│   ├── settings.py        # Score weights + SLA settings
│   ├── sops.py            # SOP CRUD, approval, daily tasks, AI PDF
│   ├── tasks.py           # Manual task management
│   ├── tickets.py         # Support tickets (full workflow)
│   ├── targets.py         # Store/Employee target management
│   ├── scores.py          # Score calculation
│   ├── sales.py           # Sales, categories, metrics, sales targets, HR dashboard
│   ├── reports.py         # Reports, Excel upload/download, admin stats
│   └── portal.py          # Portal HTML endpoint
├── static/
│   └── portal.html        # Web Admin Portal
├── models/                # Legacy model files (not actively used)
└── server_original.py     # Backup of original 11,000-line monolith
```

## Implemented Features

### Core Modules
- [x] User authentication with password strength validation
- [x] Role-based access control (RBAC) with module permissions
- [x] Multi-tier performance assessment workflow
- [x] Form builder with complex question types
- [x] Score calculation with configurable weights
- [x] Scheme incentive tracking with bulk payments
- [x] Helpdesk/Ticketing with SLA management
- [x] SOP Management with daily task tracking
- [x] Sales dashboard with targets
- [x] Reports and Excel export/import
- [x] Employee soft-delete (disable/enable)
- [x] Backend-only audit logging with IP geolocation

### Web Admin Portal (`portal.html`)
- [x] Full employee/branch/department CRUD
- [x] Roles & Permissions matrix
- [x] Helpdesk/SLA settings
- [x] Score weights configuration
- [x] SOP management list view
- [x] Forms management list view
- [x] Audit dashboard with login reports
- [x] Create SOP modal (NEEDS VERIFICATION)
- [x] Create Form modal (NEEDS VERIFICATION)

## Key API Endpoints
- `POST /api/login` - Auth with IP audit logging
- `GET /api/users`, `POST /api/users` - User CRUD
- `DELETE /api/users/{id}` - Soft-deactivate
- `POST /api/users/{id}/reactivate` - Restore access
- `GET /api/forms`, `POST /api/forms` - Form management
- `GET /api/sops`, `POST /api/sops` - SOP management
- `GET /api/tickets`, `POST /api/tickets` - Ticket system
- `GET /api/portal` - Web Admin Portal
- `GET /api/audit-log` - Activity/location logs

## DB Collections
- `users` (has `is_active` boolean for soft-delete)
- `forms`, `form_assignments`, `form_responses`
- `sops`, `sop_acknowledgments`
- `tickets`
- `scheme_incentives`, `bulk_payments`
- `notifications`
- `rbac_permissions`, `module_permissions`
- `audit_log` (with lat/lon, city, country)
- `settings` (score weights, SLA config)
- `branches`, `departments`, `designations`
- `sales`, `product_categories`
- `tasks`, `daily_tasks`

## Test Credentials
- `superadmin/test123` - SuperAdmin
- `HR001/test123` - HR
- `COO001/test123` - COO
- `MGR001/test123` - Manager
- `EMP001/test123` - Employee

## Backlog (Priority Order)
### P0 - Verification Pending
- [ ] Verify SOP/Form creation modals in portal.html

### P1 - Upcoming
- [ ] HRMS Expansion: Attendance & Leave management

### P2 - Future
- [ ] Email Integration (Outlook)
- [ ] Custom Workflow Builder
- [ ] Reports & Analytics Dashboard
- [ ] Incident Reporting System
