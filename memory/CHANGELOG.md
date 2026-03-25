# Nishka One - Changelog

## March 25, 2026 - Real Employee Data Import + Portal Enhancements

### Employee Data Import
- Imported **112 real employees** from password-protected Excel file (Employee profile Active List.xlsx)
- Mapped all 38 Excel columns to MongoDB user documents: name, designation, department, section, division, grade, DOJ, nationality, gender, age, employment category/type, visa type/company, passport, Emirates ID, bank/IBAN, blood group, mother tongue, religion, labour card, MOL number, personal contacts
- Created 6 real branches: Head Office, Al Barsha, Al Karama, Hamdan, Meena Bazar, Mussafah
- Created 12 new departments from Excel data
- Default password for all imported employees: `test123` (must_change_password: true)

### Employee Profile Modal Upgrade
- Added all new fields to profile view: Section, Division, Grade, Employment Category, Years of Service, Payroll Group, Age, Country, Mother Tongue, Blood Group, Religion, Visa Type, Visa Company, Labour ID, Labour Card Issue/Expiry, MOL Number

### Form Creation - Enhanced Question Types
- Added `custom_choice` type with editable option labels + marks percentages
- Added `number` type
- Type-specific config: `scoring`/`sales_target`/`gp_target` show Cap % + Product Category + Unit; `expense_target` shows Optimal Min/Max/Overspend settings; `multiple_choice` shows auto-generated choices info; `rating` shows scale selector

### Data Upload - Branch-wise Filtering
- Added branch dropdown filter at top of Data Upload page
- Template downloads pre-populate with employees from selected branch
- Upload sends branch_id filter parameter
- Backend template endpoint updated: `GET /api/excel/template/{type}?branch_id=X`

### API/Model Fixes
- Fixed Pydantic model validation errors for Branch, Department, Form, User models
- Made `email` optional on User model (some employees have no email)
- All list/get endpoints now return raw MongoDB documents (excluding _id and password) instead of strict Pydantic model validation

## March 24, 2026 - Server Modularization + API Docs + Portal Fixes
- Split `server.py` from 10,999 lines to ~110 lines (21 route files + 7 helper modules + database.py)
- Added FastAPI auto-docs at `/api/docs` (Swagger UI) and `/api/redoc`
- Renamed "App User List" to "Employee Management" with full profile viewer
- Fixed duplicate `isActive` JS variable in portal.html
- Fixed missing `DESIGNATIONS` constant in sops.py and designations.py

## Previous Session Highlights
- Helpdesk Store Confirmation UI, Render Deployment Fix, Admin Score Weights UI
- RBAC Permissions Fix, Ticket Submission UX, Web Admin Portal Overhaul
- Backend-Only Audit Logging & IP Geolocation, Employee CRUD & Soft-Delete
