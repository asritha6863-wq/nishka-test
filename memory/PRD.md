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

## Implemented Features (Completed)
- Role-based access control (RBAC) with granular permissions
- Dynamic Master Modules: Branches, Departments, Role, Employment Type, Designation, Grade, Section, Religion, Mother Tongue, Nationality, Blood Group, Employment Category, Payroll Group, Visa Type, Payment Mode, Hobbies, Country, State/Province, Relationship, Bank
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

## Bug Fixes (31 Mar 2026)
- **Role (0) in Master Settings**: Added auto-seed on server startup. Roles now show (11) correctly
- **Chairman missing from HOD dropdown**: Added 'chairman' to role filter in both `editDeptFull()` and `editDeptMaster()`. Fixed JS sort order using 1-based indexing (chairman:1) to avoid `0||5` falsy bug
- **Country/State tabs missing**: Tabs were in MASTER_LABELS but production DB needed seeding. Auto-seed on startup resolves this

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
- `GET /api/masters/{master_type}` - Returns masters for a specific type
- `POST /api/login` - Admin portal authentication
- `GET /api/users` - List all employees
- `POST /api/users` - Create employee
- `PUT /api/users/{id}` - Update employee
