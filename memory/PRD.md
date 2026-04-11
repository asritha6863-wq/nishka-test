# Nishka One - Product Requirements Document

## Original Problem Statement
Multi-level employee performance management system "Nishka One" for Nishka Jewellery (UAE). Features RBAC, sales analytics, CRM, attendance, payroll, walk-in tracking with AI insights, and automated notifications.

## Core Architecture
- **Backend**: FastAPI (Python) with MongoDB
- **Frontend**: React Native Expo (mobile + web)
- **Auth**: JWT-based with RBAC
- **LLM**: Emergent LLM Key (GPT-5.2 via emergentintegrations)

## Implemented Features

### Walk-In Analytics Module (Complete)
- **Live Walk-In Counter**: Calculator numpad (larger buttons fontSize 36, height 72), Sales/Scheme categories, auto-timestamp/branch
- **Daily Target Tracker**: Manager/Director sets daily groups target per branch, COO+ can set any branch. Progress bar with percentage on Entry view. Target persists, progress auto-resets daily.
- **Logger Assignment**: Manager/Director assigns 1-3 daily loggers per branch. Only assigned loggers see Entry tab. Managers+ always have access.
- **Bill Linking**: Walk-in groups vs sales invoices comparison with gap detection
- **Rush Hour Alerts**: Tiered escalation (3/10min->Manager, 5/15min->COO, 10->Chairman) + attendance staff count
- **Analytics**: Daily/Weekly/Monthly/Yearly, Branch comparison, Heatmap, AI Insights (GPT-5.2)
- **Hourly Groups Bar Chart**: Entry view shows bar chart of groups by hour (10-11, 11-12, etc.)
- **Single Undo**: Only one undo allowed per entry session (resets on new entry)
- **Role-Based Tabs**: Employee=Entry, Manager=Entry+Daily+BillLink, Director=all analytics, Operational=everything
- **Permission Refinement**: Bulk Entry & Assign Logger restricted to branch Manager/Director only (not COO/Chairman)
- **Renamed "Purchase" to "Sales"** across all UI labels
- **Summary shows groups/people**: Format "6/17 Sales" (groups/customers)

### Phase 1 - Core Platform (Complete)
- RBAC, Permission Center, Employee profiles, Helpdesk, SOP, Forms, Sales dashboard, CRM, Attendance, Payroll, Notifications

## Key API Endpoints
### Walk-In Counter & Logger
- POST/DELETE `/api/walk-ins/live-entry` — Record/undo walk-in
- POST/GET/DELETE `/api/walk-ins/logger-assignment` — Manage daily loggers
- GET `/api/walk-ins/is-logger` — Check if user is assigned logger
- GET `/api/walk-ins/branch-employees` — Employees for assignment dropdown
- GET `/api/walk-ins/shift-summary` — Today stats with hourly breakdown + target
### Target
- GET `/api/walk-ins/target?branch=X` — Get daily target for branch
- POST `/api/walk-ins/target?employee_id=X` — Set/update daily target
### Rush, Bill Linking, Analytics
- GET `/api/walk-ins/rush/settings|status|history`
- GET `/api/walk-ins/bill-linking/daily|range`
- GET `/api/walk-ins/analytics/*`

## Database Collections
- `walk_in_live_entries`, `walk_ins`, `walk_in_logger_assignments`, `walk_in_targets`, `rush_alerts`, `rush_alert_settings`

## Backlog
- P1: WhatsApp/SMS Notifications (pending API keys)
- P2: Scheme Management Module
- P3: Workflow Builder, Password Policy, BioTime backfill
- P4: Level 4 drill-down, Walk-In Admin Portal
- Refactoring: Break walk-ins.tsx into smaller components
