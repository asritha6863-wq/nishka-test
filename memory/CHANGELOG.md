# CHANGELOG

## 2026-04-16 — Gold & Studded Profit Calculation Overhaul
- **Gold Profit**: Changed to Making Profit + Stone Profit only (metal margin excluded) across all views: KPI, article breakdown, branch breakdown, salesperson rankings, PDF/Excel exports
- **DJW**: Profit = raw Profit (Making Profit unreliable). Disc % = Diamond Discount / Diamond Charge ("Dm")
- **PRJW/UDJW/PTJW**: Profit = raw Profit (Net - Cost). Disc % = Net Discount % (Discount / Net Amount)
- Backend facets updated with conditional gold/studded aggregation fields
- Files changed: `/app/backend/routes/sales_dashboard.py`

## 2026-04-16 (Earlier Session) — Fix Everything + Export + Totals
- "Fix Everything" endpoint optimized with MongoDB `bulk_write` (5min → 0.4s)
- PDF/Excel export RBAC removed — all users with Sales Dashboard access can download
- Purity Table totals row added to Making Profit table
- Files: `excel_upload.py`, `sales-analysis.js`, `sales.tsx`, `sales_dashboard.py`

## Previous Sessions
- Full Sales Dashboard V2 with drill-down (Purity → Products → Categories)
- Role-based access control (RBAC) with granular module permissions
- Walk-In Tracker, Attendance/Leave, Payroll modules
- Excel upload with article type detection and fix-all backfill
- BioTime 9.5 integration, Expo Push Notifications
- Admin Portal with vanilla JS web UI
