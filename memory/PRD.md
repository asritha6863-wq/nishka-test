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
- **Live Walk-In Counter** (Apr 10)
  - Calculator numpad (0-9, Clear, Backspace), 2 categories: Purchase/Scheme
  - Real-time timestamp, employee ID, branch auto-detection
  - Live feed, Undo, Shift summary, Employee leaderboard, Bulk Entry (managers)
- **Bill Linking** (Apr 10)
  - Walk-in purchase groups vs actual sales invoices comparison
  - Daily + date-range analysis, branch/employee breakdown, gap detection
- **Rush Hour Alerts** (Apr 10)
  - Tiered escalation: 3 groups/10min→Manager+Director, 5/15min→COO, 10→Chairman
  - Linked to attendance module: shows staff present count
  - Frontend: Rush banner + Staff status bar on Entry view
  - Configurable settings via PUT /api/walk-ins/rush/settings
- Daily/Weekly/Monthly/Yearly analytics, Branch comparison
- 7-day Heatmap + AI Staffing Insights (GPT-5.2)

### UNKNOWN CATEGORY Fix (Apr 10)
- **Parser fix**: Derives category from article_type when Category column is empty
- **Migration endpoint**: POST /api/excel-upload/migrate-unknown-categories (fixes old data)
- **Category audit**: GET /api/excel-upload/category-audit

### Phase 1 - Core Platform (Complete)
- RBAC, Permission Center, Employee profiles, Helpdesk, SOP Platform
- Form builder, Sales dashboard (4-level drill-down), CRM
- Attendance/leave (BioTime), Payroll, Notifications (Email/Push)

## Known Issues
- None currently blocking

## Backlog (Prioritized)
- P1: WhatsApp / SMS Notifications (pending Meta Cloud API keys)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB default, force change)
- P3: Historical BioTime backfill (30-day)
- P4: Level 4 drill-down (Category → Individual Invoices)
- P4: Walk-In Admin Portal (web dashboard)

## Key API Endpoints
### Walk-In Counter
- POST/DELETE `/api/walk-ins/live-entry` — Record/undo walk-in
- GET `/api/walk-ins/live-feed`, `/shift-summary` — Feed + stats
### Bill Linking
- GET `/api/walk-ins/bill-linking/daily`, `/range` — Walk-ins vs invoices
### Rush Hour Alerts
- GET/PUT `/api/walk-ins/rush/settings` — Configurable thresholds
- GET `/api/walk-ins/rush/status` — Current rush status + staff count
- GET `/api/walk-ins/rush/history` — Alert history
### Analytics
- GET `/api/walk-ins/analytics/daily|weekly|monthly|yearly|heatmap|ai-insights`
### Category Fix
- POST `/api/excel-upload/migrate-unknown-categories`
- GET `/api/excel-upload/category-audit`

## Database Collections
- `walk_in_live_entries`: Real-time entries
- `walk_ins`: Hourly aggregates
- `rush_alerts`: Rush alert history
- `rush_alert_settings`: Configurable thresholds
- `sales_invoices`: Uploaded sales data (Bill Linking source)
