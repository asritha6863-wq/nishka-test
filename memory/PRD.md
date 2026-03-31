# Nishka One - Employee Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, specific employee-level admin controls, dynamic master settings for system-wide dropdowns, and robust, synchronized employee profile management across both mobile and admin portals.

## Architecture
- **Backend**: FastAPI + MongoDB
- **Frontend**: Expo React Native (Web/Mobile)
- **Admin Portal**: Monolithic vanilla HTML/JS (`portal.html`)

## Core Data Rules
1. **Strict Uppercase**: All text fields (except email/passwords/dates/numbers) auto-converted to UPPERCASE
2. **No-Numbers in Names**: Regex validation strips digits from name fields (frontend + backend)
3. **Dependent Masters**: `state_province` stored as `STATE|COUNTRY`, dynamically filtered by country selection
4. **Role values**: Stored lowercase with underscores internally (e.g., `cluster_director`)

## Permission System Architecture
- **Module Permissions** (`/api/module-permissions`): Module-level ON/OFF per role
- **RBAC Permissions** (`/api/permissions`): Action-level per module per role (view, add, update, delete, approve, publish, export, assign)
- **User RBAC Overrides** (`/api/user-rbac`): Per-user action-level overrides
- **Employee Module Overrides** (`/api/employee-permissions`): Per-user module ON/OFF overrides
- **Enforcement**: Backend (verify_permission in routes), Frontend (hasPermission in authStore), Admin Portal (granular matrix)

## Implemented Features (Completed)
- Role-based access control (RBAC) with granular sub-permissions
- **Granular Module Permissions UI** - Expandable sub-permissions matrix (View, Create, Edit, Delete, Approve, Publish, Export, Assign) per module per role
- Frontend RBAC enforcement in forms-hub.tsx and hr-hub.tsx
- Dynamic Master Modules: 20 types (Branches, Departments, Role, Country, State/Province, Bank, etc.)
- Auto-seed on startup for all master data
- Employee CRUD with rich profile management
- Score Dashboard, Store Ranking, Employee Positions
- Form Management, Completed Reviews
- Data Upload, Reports & Download
- External Integration (OpenAI GPT-4o)
- Helpdesk/SLA, Ticketing Dashboard
- Login Audit, Admin Management
- Incentive Settings, System Settings
- Dependent dropdowns (Country -> State/Province)
- Emergency contact phone validation (+971->9 digits, +91->10 digits)
- Name field numeric character blocking

## Recent Changes (31 Mar 2026)

### Bug Fixes
- **Role (0) in Master Settings**: Added auto-seed on server startup
- **Chairman missing from HOD dropdown**: Fixed role filter + JS sort `0||5` falsy bug  
- **Country/State tabs missing**: Auto-seed resolves data absence

### Granular Sub-Permissions Feature
- Redesigned Module Permissions page with expandable sub-action rows
- 13 modules x 8 roles, each with 2-6 sub-actions (View, Create, Edit, Delete, Approve, Publish, Export, Assign)
- Parent toggle enables/disables all sub-actions; sub-toggle updates individual RBAC
- Color coding: green=all enabled, yellow=partial, grey=none
- Frontend enforcement: forms-hub.tsx uses hasPermission() to filter tabs; hr-hub.tsx FormsContent uses hasPermission() for buttons
- Backend enforcement already existed via verify_permission()

## Upcoming Tasks
- P0: Attendance & Leave Management Module
- P1: Incentive Auto-Calculator UI
- P2: AI SOP Generator
- P2: Task Management Module
- P2: Email & WhatsApp Notifications
- P3: Custom Workflow Builder
- P3: Reports & Analytics Dashboard
- P3: Production Password Policy (DOB DDMMYYYY)
- P3: Fix UAE Timezone Display
- P4: Refactor portal.html monolith
- P4: Consolidate Product Categories into Masters

## Key API Endpoints
- `POST /api/masters/seed` - Seeds all default master data
- `GET /api/masters` - Returns all masters grouped by type
- `GET /api/permissions` - Returns all RBAC permissions grouped by role
- `PUT /api/permissions/{role}` - Updates RBAC for a role
- `GET /api/module-permissions` - Returns module ON/OFF per role
- `PUT /api/module-permissions/{role}` - Updates module permissions
- `GET /api/check-permission/{employee_id}/{module}/{action}` - Check individual permission
- `GET /api/user-rbac/{employee_id}` - Get user's effective permissions
- `GET /api/my-modules/{employee_id}` - Get user's accessible modules
