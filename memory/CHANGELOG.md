# Nishka One - Changelog

## 2026-04-20 — Bug Fixes, Permission Enforcement & Report Enhancements

### Bug Fixes
- **Role Sync Bug**: Fixed Tharique (EID 107) role mismatch — DB had `coo` but UI showed `DIRECTOR`. Root cause was `employee_import.py` mapping `HEAD-` designations to `coo`. Now maps to `hod`.
- **Import Priority Fix**: Moved `director` check above `head-` in role mapping logic to prevent future misassignments.
- **Marketing Coordinator Roles**: Fixed 5 employees (053, 054, 128, 136, 149) from `coo` → `employee`.
- **Assigned Branches Normalization**: Backend now auto-uppercases `assigned_branches` on both create and update to ensure consistent matching with sales data. Frontend checkbox comparison is now case-insensitive.

### Enhancements
- **PDF/Excel Date Format**: Report date ranges now display as DD/MM/YYYY instead of YYYY-MM-DD.
- **Export Permission Enforcement**: 
  - Frontend: Download PDF/Excel buttons hidden unless user has `export` permission for Sales Dashboard module.
  - Backend: `/v2/export-report` endpoint now checks `export` permission, returns 403 if unauthorized.
- **Purity Sales Breakdown in Reports**: Added two new sections to PDF and Excel exports:
  - "Gold Jewellery - Purity Breakdown" — Net Amount, Weight, Bills, % by karat (22K, 24K, 18K, etc.)
  - "Studded Jewellery - Category Breakdown" — Net Amount, Weight, Bills, % by category (Diamond, Precious Stone, Uncut Diamond, Platinum)

### Files Modified
- `/app/backend/routes/employee_import.py` — Role mapping fix
- `/app/backend/routes/users.py` — Assigned branches uppercase normalization
- `/app/backend/routes/sales_dashboard.py` — Date format, export permission check, purity/studded breakdown in PDF/Excel
- `/app/backend/static/js/employees.js` — Case-insensitive checkbox comparison
- `/app/frontend/app/(tabs)/sales.tsx` — Export permission gate, article_breakdown in export payload

---

## 2026-04-17 — Gold & Studded Profit Logic Overhaul (Previous Session)

### Changes
- Gold profit = Making Profit + Stone Profit (metal margin excluded)
- DJW: Making Profit ignored, uses raw profit, displays "Dm %" + "Net Disc %"
- PRJW/UDJW/PTJW: Uses raw profit, displays "Net Disc %"
