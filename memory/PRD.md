# Nishka One - Product Requirements Document

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, custom ticket routing, robust employee profile management, complete attendance/leave workflows, a full payroll processing module, CRM module, and an automated Notification Center. Plus a "Walk-In Analytics" tracker module for retail stores with AI-powered insights.

## Core Architecture
- **Backend**: FastAPI (Python) with MongoDB
- **Frontend**: React Native Expo (mobile + web)
- **Auth**: JWT-based with RBAC
- **LLM**: Emergent LLM Key (GPT-5.2 via emergentintegrations)

## Implemented Features

### Walk-In Analytics Module (Complete)
- **Live Walk-In Counter** (Apr 10, 2026)
  - Calculator-style number pad (0-9, Clear, Backspace)
  - 2 categories: Purchase (green), Scheme (blue) — No "Window" option
  - Real-time timestamp, employee ID, branch auto-detection
  - Quick-tap mode (tap category = 1 person)
  - Live feed, Undo last, Shift summary, Employee leaderboard
  - Bulk Entry modal for managers (historical data)
- **Bill Linking** (Apr 10, 2026)
  - Compares walk-in purchase groups vs actual sales invoices
  - Daily and date-range analysis
  - Branch-level breakdown with match rates
  - Employee-level breakdown with gap detection
  - Color-coded: Green (good match), Yellow (moderate), Red (gap)
- Daily/Weekly/Monthly/Yearly analytics with charts
- Branch comparison
- 7-day Heatmap visualization
- AI Staffing Insights (GPT-5.2)

### Phase 1 - Core Platform (Complete)
- RBAC with unified Permission Center
- Employee profile management, Helpdesk, SOP Platform
- Form builder & scoring, Sales dashboard with 4-level drill-down
- CRM module, Attendance/leave (BioTime), Payroll, Notifications

## Known Issues
- **P0**: "UNKNOWN CATEGORY" in old production data (before parser update)
- **WhatsApp/SMS**: Framework built, pending Meta Cloud API credentials

## Backlog (Prioritized)
- P1: WhatsApp / SMS Notifications (pending user API keys)
- P2: Scheme Management Module
- P3: Custom Workflow Builder
- P3: Production Password Policy (DOB default, force change)
- P3: Historical BioTime backfill (30-day)
- P4: Level 4 drill-down (Category -> Individual Invoices)
- P4: Walk-In Admin Portal (web dashboard)

## Key API Endpoints
- `/api/walk-ins/live-entry` (POST/DELETE) - Record/undo walk-in
- `/api/walk-ins/live-feed` (GET) - Today's entries feed
- `/api/walk-ins/shift-summary` (GET) - Today's stats + employee breakdown
- `/api/walk-ins/bill-linking/daily` (GET) - Walk-ins vs invoices for a date
- `/api/walk-ins/bill-linking/range` (GET) - Walk-ins vs invoices over date range
- `/api/walk-ins/analytics/*` (GET) - Daily/weekly/monthly/yearly/heatmap/ai-insights

## Database Collections
- `walk_in_live_entries`: `{employee_id, employee_name, branch, group_size, category, timestamp, date, hour_slot}`
- `walk_ins`: Hourly aggregates (auto-synced from live entries)
- `sales_invoices`: Uploaded Excel sales data (used by Bill Linking)
