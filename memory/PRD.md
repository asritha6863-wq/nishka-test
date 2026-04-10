# Nishka One - Product Requirements Document

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management, complete attendance/leave workflows, a full payroll processing module, CRM module, and an automated Notification Center. Plus a "Walk-In Analytics" tracker module for retail stores.

## User Personas
- **SuperAdmin**: Full system access, configuration
- **COO/MD/Chairman**: Operational oversight, all branches, analytics
- **HR**: Employee management, attendance, payroll
- **Manager/HOD**: Branch-level management, team oversight
- **Employee**: Self-service, task completion, walk-in entry

## Core Architecture
- **Backend**: FastAPI (Python) with MongoDB
- **Frontend**: React Native Expo (mobile + web)
- **Auth**: JWT-based with role-based access control
- **LLM**: Emergent LLM Key (GPT-5.2 via emergentintegrations)

## Implemented Features

### Phase 1 - Core Platform (Complete)
- RBAC with unified Permission Center
- Employee profile management
- Helpdesk/ticketing system
- SOP Platform
- Form builder & scoring
- Sales dashboard with 4-level drill-down
- CRM module
- Attendance & leave management (BioTime integration)
- Payroll processing
- Notification center (Email/Push)
- Branch performance analytics

### Walk-In Analytics Module (Complete)
- **Live Walk-In Counter** (NEW - Apr 10, 2026)
  - Calculator-style number pad (0-9, Clear, Backspace)
  - 2 categories: Purchase (green), Scheme (blue)
  - Real-time timestamp, employee ID, branch auto-detection
  - Quick-tap mode (tap category = 1 person)
  - Live feed of recent entries
  - Undo last entry
  - Shift summary (Groups, People, Purchase, Scheme)
  - Employee leaderboard (managers)
  - Bulk Entry modal (managers, for historical data)
- Daily/Weekly/Monthly/Yearly analytics
- Branch comparison
- 7-day Heatmap visualization
- AI Staffing Insights (GPT-5.2)

## Known Issues
- **P0**: "UNKNOWN CATEGORY" in old production data (old Excel uploads before parser update)
- **WhatsApp/SMS**: Framework built, pending Meta Cloud API credentials

## Backlog (Prioritized)
- P1: WhatsApp / SMS Notifications (pending user API keys)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB default, force change)
- P3: Historical BioTime backfill (30-day)
- P4: Level 4 drill-down (Category → Individual Invoices)
- P4: Walk-In Admin Portal (web dashboard)

## Key API Endpoints
- `/api/walk-ins/live-entry` (POST) - Record real-time walk-in
- `/api/walk-ins/live-entry/{id}` (DELETE) - Undo entry
- `/api/walk-ins/live-feed` (GET) - Today's entries feed
- `/api/walk-ins/shift-summary` (GET) - Today's stats + employee breakdown
- `/api/walk-ins/analytics/daily|weekly|monthly|yearly` (GET)
- `/api/walk-ins/analytics/heatmap` (GET)
- `/api/walk-ins/analytics/ai-insights` (GET)
- `/api/walk-ins/analytics/branch-comparison` (GET)

## Database Collections
- `walk_in_live_entries`: Real-time individual entries `{employee_id, employee_name, branch, group_size, category, timestamp, date, hour_slot}`
- `walk_ins`: Hourly aggregates `{branch, date, hour_slot, walk_in_count, conversion_count}` (auto-synced from live entries)

## 3rd Party Integrations
- OpenAI GPT-5.2 (Emergent LLM Key) - AI Insights
- Microsoft SMTP - Email notifications
- ZKTeco BioTime 9.5 - Attendance sync
- Expo Push Notifications
- WhatsApp Cloud API (framework only, pending keys)
