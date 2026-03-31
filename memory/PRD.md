# Nishka One - Performance Management System

## Original Problem Statement
Multi-level employee performance management system named "Nishka One" for Nishka Jewellery (UAE). The platform requires complex form creation, assessment workflows, role-based dashboards, granular module permissions, detailed document expiry tracking, extensive security/audit logging, custom ticket routing, and specific employee-level admin controls bypassing standard role definitions.

## Tech Stack
- **Backend**: FastAPI + MongoDB
- **Frontend**: Expo React Native (Web/Mobile)
- **Admin Portal**: Monolithic vanilla HTML/JS (`portal.html`)
- **3rd Party**: OpenAI GPT-4o (user API key)

## Architecture
```
/app
  backend/
    routes/          # API routes (sales.py, permissions.py, tickets.py)
    helpers/         # Shared logic (permissions.py - RBAC schemas)
    static/portal.html  # Monolithic Admin Web Portal
    database.py
    server.py
  frontend/
    app/(tabs)/      # Bottom navigation (index.tsx - dashboard tiles)
    app/hr/          # HR pages
    app/modules/     # Hub pages (hr-hub, sop-hub, tickets-hub)
    components/      # Reusable UI
    store/authStore.ts  # Zustand state
    services/api.ts  # Axios client
```

## Key DB Collections
- `sales_data`: `{ month, category, employee_id, year, branch_id, sales_amount }` (Excel uploads)
- `sales_achievements`: Real-time sales records with date, incentive_earned
- `user_rbac_overrides`: Custom JSON permissions at employee level
- `rbac_permissions`: Role-level RBAC action permissions (view, add, update, delete per module)
- `module_permissions`: Role-level module tile visibility (on/off)
- `employee_module_overrides`: Per-employee module tile visibility overrides

## Completed Features
1. Nested sub-module RBAC with frontend mapping (Tickets hub, SOP hub, HR hub, Branches)
2. Automated ticket routing with custom routing rules
3. Complex form management with scoring and approvals
4. SOP time window compliance heatmaps
5. Data-driven visibility for Incentives/Sales dashboards
6. **Branch Drill-down for Executives (Chairman/MD/COO)** - Completed March 2026
7. **RBAC Interlink Fix** - Completed March 2026
   - Fixed portal RBAC display bug (`allPerms[role]?.permissions` → `allPerms[role]`)
   - Added bidirectional sync: RBAC save → module_permissions, module_permissions save → RBAC
   - Added per-user RBAC → employee_module_overrides sync
   - RBAC "view" now ENABLES module tiles (not just disables)
   - Default RBAC fallback when no DB entry exists
   - Portal RBAC save includes all modules (even empty arrays)
8. **Database Backup & Export** - Completed March 2026
   - SuperAdmin-only MongoDB backup via admin portal
   - Export All (ZIP with all collections + manifest)
   - Export Selected collections as ZIP
   - Single collection JSON export
   - Collection listing with document counts
   - Role-gated: only `superadmin` role can access
9. **Incentive Structure Settings** - Completed March 2026
   - Configurable slab-based incentive rates for Gold (Fils/GM), Diamond (%), Precious (%), Uncut (%)
   - **Bills (Customer Count)** incentive: AED per bill based on target achievement slab
   - Target Achievement slabs: Below 60%, 60-80%, 80-100%, 100%+
   - GP (Gross Profit) bonus slabs with additional percentage on total sales
   - **Category Configuration**: Each category (Gold, Diamond, Precious, Uncut, Bills, GP Bonus) has Enabled/Mandatory toggles
   - **Zero-skip logic**: If slab value = 0 or input = 0, that category is excluded from calculation
   - **Mandatory validation**: If category marked mandatory, non-zero values required
   - Global settings (all branches) or per-branch customization with checkbox toggle
   - Full CRUD: create, edit, activate/deactivate, delete
   - **RBAC**: SuperAdmin + HR roles can manage incentive settings
   - Calculation engine: `/api/incentive-settings/calculate/{employee_id}` with full breakdown per category
10. **Server Offline Fix** - Completed March 2026
    - Fixed stale Metro cache causing frontend to point to old backend URL
    - Updated `api.ts` to prioritize `process.env` over `app.json` config
11. **Login & Branding Refresh** - Completed March 2026
    - Dynamic greeting: "Good Morning/Afternoon/Evening" based on UAE time (GMT+4)
    - "Sign in to continue" → "Ready to shine?"
    - "Employee ID" → "Your ID" placeholder
    - "Login" → "Enter the Hub" button
    - Tagline "All-in-One Business Operations" → "Simply Seamless" across all pages (login, dashboard, profile, FAQ)
12. **Incentive Currency Display** - Completed March 2026
    - Values >= 1 shown as "X AED", values < 1 shown as "X Fils" across admin portal
    - Applied to Gold (per GM), Bills (per Bill) columns in incentive slab tables
    - Neutral column headers: "Gold (per GM)", "Bills (per Bill)" instead of fixed unit labels
13. **RBAC Module Leak Fix (Staff/Manage Users)** - Completed March 2026
    - Added RBAC permission filtering to HR Control Panel actions — each tile gated by `[module, action]` permission
    - Added `staff` role to `DEFAULT_MODULE_PERMISSIONS` (was missing, caused fallback to empty `{}`)
    - Staff users (e.g., 036) can no longer see or access "Manage Users", "Add Employee", or other admin-only HR actions
14. **HR Department Employee Listing Fix** - Completed March 2026
    - Fixed import name mismatch in `departments.tsx`: `usersAPI` → `userAPI` (matching the actual api.ts export)
    - Clicking a department (e.g., "IT") now correctly lists employees instead of showing the "Add Department" form
15. **COO Incentives/Sales Visibility Fix** - Completed March 2026
    - Removed data-driven `_check_has_sales_data` override that auto-enabled/disabled incentives based on sales data
    - Module Permissions is now the single source of truth for tile visibility
    - Updated COO defaults: `sales: False`, `incentives: False` (Head Office is NOT a branch/store)
    - Cleaned COO DB RBAC to remove `sales_dashboard` and `incentive_reports` entries
16. **Staff Module Visibility Fix (5 tiles)** - Completed March 2026
    - Staff role now inherits `employee` module_permissions from DB (`lookup_role = "employee" if role == "staff"`)
    - Updated DB employee module_permissions to include `incentives: True`
    - Staff user 036 now correctly sees 5 module tiles: SOP, Incentives, Attendance, Tasks, Helpdesk
17. **Attendance Module Tile Added** - Completed March 2026
    - Added "Attendance & Leave" tile (COMING SOON) to PLATFORM_MODULES in frontend dashboard
    - Added `task-management: tasks` mapping to moduleKeyMap to fix Task Management tile visibility
    - Module permission key `attendance` now has a corresponding frontend tile
18. **Smart Ticket Routing** - Completed March 2026
    - Store staff tickets → pending_approval by branch Manager/Director → then auto-assigned to configured Level 1 assignee
    - Manager/Director/Senior roles → skip approval, directly assigned to configured Level 1 assignee
    - HO staff tickets → pending_approval by HOD (manager/director in same department at HO) → then auto-assigned
    - Approval endpoint auto-routes to routing settings Level 1 after approval
    - `pending_approval_by` and `pending_approval_by_name` fields added to ticket documents
19. **Director Team Visibility Fix** - Completed March 2026
    - Directors now see ALL employees in their branch (was incorrectly filtering by department)
    - HODs continue to see their department employees
    - Manager/Staff see their branch colleagues
20. **Branch Edit Form - Manager/Director Dropdowns** - Completed March 2026
    - COO, MD, Chairman, HR, SuperAdmin now have `branch_assign: ['view', 'update']` RBAC permission
    - User 007 (COO) can now see and use Manager/Director dropdowns in branch edit form
    - Updated both DB RBAC and code defaults
21. **Department HOD Configuration** - Completed March 2026
    - Added `hod_id` / `hod_name` fields to departments collection and API
    - Departments page shows HOD per department (or "No HOD assigned" warning)
    - Edit modal includes HOD picker dropdown (filtered to managers/directors/HODs)
    - Ticket routing for HO employees uses configured `departments.hod_id` first, then falls back to dynamic lookup
    - API supports: GET /api/departments (with hod_name resolved), PUT /api/departments/{id} (with hod_id)
22. **Module Permissions Portal-Frontend Sync Fix** - Completed March 2026
    - **Root cause**: RBAC-to-modules mapping in `my-modules` endpoint was overriding Module Permissions (portal saves)
    - **Fix**: Removed RBAC-to-modules override. Module Permissions (saved via admin portal) is now the single source of truth for tile visibility
    - RBAC now only controls action-level access (view/add/update/delete) WITHIN a module, not tile visibility
    - Cleaned stale `employee_module_overrides` causing COO/Director sync issues
    - When saving role-level module permissions via portal, all per-employee overrides for that role are auto-cleared
    - Verified: Portal and Frontend now show identical enabled modules for all roles (COO, Employee, Director)
23. **Profile Picture Upload** - Completed March 2026
    - Backend: `POST /api/users/{employee_id}/profile-picture` — accepts image file, stores as base64 data URI in MongoDB (2MB max)
    - Frontend: Profile tab shows "Tap to change photo" — opens file picker (web), uploads to backend, displays immediately
    - Admin Portal: Employee edit form has "Profile Picture" section with preview + file upload
24. **Staff → Employee Role Merge** - Completed March 2026
    - Merged duplicate "staff" (83 users) and "employee" (0 users) roles into single **"employee"** role
    - Updated all 83 DB user records from `role: "staff"` to `role: "employee"`
    - Removed `staff` from: DEFAULT_RBAC_PERMISSIONS, DEFAULT_MODULE_PERMISSIONS, tab layout config, role dropdowns, ticket routing defaults
    - System roles are now: employee, manager, hod, director, hr, coo, md, chairman, superadmin
    - Cleaned up stale DB entries (staff RBAC, staff module_permissions)
25. **User Role Live-Sync** - Completed March 2026
    - Frontend now auto-refreshes user data from backend on each app open
    - When admin changes a user's role/name/department in the portal, the frontend picks it up immediately (no re-login required)
    - Updated user 006 (VIBIN BABY) from director → coo as requested by user
26. **FAQ & Change Password Bug Fix** - Completed March 2026
    - Fixed uncaught error on FAQ page (missing BackButton import)
    - Fixed uncaught error on Change Password page (missing BackButton import + wrong API endpoint `/change-password` → `/password/change`)
    - Added live password requirement indicators while typing (8+ chars, uppercase, lowercase, number, special char, match confirmation)
27. **Employee Feedback Overhaul** - Completed March 2026
    - **Root cause fix**: `import api from` was wrong — `api` is a named export (`export const api`), not default. Changed to `import { api } from`
    - Removed "sent directly to COO" text — replaced with welcoming message: "Your valuable input helps us improve and build a better workplace for everyone"
    - Success message updated to be encouraging without mentioning COO
    - Backend stores feedback with employee details (department, branch, role, designation)
    - All 5 categories tracked: general, suggestion, complaint, appreciation, concern
    - Added `GET /api/feedback/stats` — category breakdown and status summary
    - Added `PUT /api/feedback/{feedback_id}` — admin can mark reviewed/resolved
    - Added "Employee Feedback" management page in Admin Portal with stats cards, category/status filters, and action buttons
    - **Notifications**: Submitter receives "Feedback Received" confirmation notification; all admins receive "New [Category] Feedback" notification
    - Uses correct `recipient_employee_id` field for notification delivery
28. **New Corporate UI Rebrand** - Completed March 2026
    - Profile: "Account Information" → "Personal File", "Branch" → "Location", "Email: Not set" → "Add your email", "Quick Actions" → "Shortcuts", "Employee Feedback" → "Share Your Thoughts", "Change Password" → "Security Settings", "FAQ" → "Help Center", "Logout" → "Sign Out"
    - Designation badge: pill-shaped with border (transparent bg, borderRadius:20, borderWidth:1.5) instead of solid fill
    - Change Password: subtitle "Update your security", placeholder "Current password", button "Save Changes"
    - Employee Feedback: header "We're Listening", subtitle "Help us build a better Nishka", subject "What's on your mind?", message "Tell us more...", button "Share with Team"
    - Profile Photo Upload Fix: removed explicit `Content-Type: multipart/form-data` header that broke boundary detection; added camera overlay icon on avatar
29. **Notification System Overhaul** - Completed March 2026
    - Bell badge refreshes on tab visibility (web-compatible visibilitychange event)
    - Backend notification limit increased to 100 (was 50)
    - Bell shows "99+" cap for >99 unread
    - Added `GET /api/notifications-report` — per-employee read/unread stats (handles mixed field names)
    - Added "Notification Report" page in Admin Portal (table with Employee, Dept, Total, Read, Unread, Read %)
30. **Employee Profile Edit with Approval** - Completed March 2026
    - Employee can edit: name, email, phone, address, nationality, DOB, emergency contact/phone
    - Changes submitted as "profile update request" to HR (110) and SuperAdmin
    - Backend: `POST/GET/PUT /api/profile-update-requests` with approve/reject workflow
    - On approval, changes applied to user document; rejection includes reason
    - Prevents duplicate pending requests per employee
    - "Profile Approvals" page in Admin Portal with Pending/Approved/Rejected filters and Approve/Reject buttons
    - Notifications sent to HR/superadmin on submission, and to employee on approval/rejection
31. **Comprehensive Input Validation** - Completed March 2026
    - DOB: Calendar picker modal with month/year navigation, year selector (1950-present), day grid
    - Email: Must contain @ — live warning shown while typing, server-side rejection with 400
    - Phone: +971 prefix auto-applied, only 9 digits accepted after prefix (UAE format)
    - Nationality: Searchable dropdown modal with 70+ countries (not free text)
    - Name fields: Alpha-only filtering (letters, spaces, dots, hyphens, apostrophes)
    - Employee ID: Numeric-only input (digits only)
    - Emergency Contact Name: Alpha-only, Emergency Phone: +971 + 9 digits
    - Applied across: Edit Profile, Create User (HR), User Detail (HR edit), Backend profile_requests.py
    - Backend server-side validation in profile_requests.py for email/@, phone/+971, name/alpha
32. **HR Control Panel Stat Cards Clickable** - Completed March 2026
    - Employees card navigates to /hr/users
    - Branches card navigates to /hr/branches
    - Active Forms card navigates to /hr/forms
33. **Name Split (As Per Passport)** - Completed March 2026
    - Single "name" field split into first_name, middle_name, last_name across Edit Profile, Create User, User Detail (HR)
    - Auto-computes full "name" field from parts for backward compatibility
    - Section header "Name (As Per Passport)" on forms
34. **Profile Personal Details Expansion** - Completed March 2026
    - Religion: Searchable dropdown (Islam, Christianity, Hinduism, Buddhism, Sikhism, Judaism, Zoroastrianism, Jainism, Bahai, Other)
    - Mother Tongue: Searchable dropdown (Arabic, Hindi, Malayalam, Tamil, Urdu, Tagalog, Bengali, Telugu, +20 more)
    - Hobbies: Free text field
    - All new fields stored in user document and available via profile update requests
35. **Searchable Dropdowns & Button Fixes** - Completed March 2026
    - Department edit modal: Cancel and Save buttons now equal size (both flex:1)
    - HOD dropdown: Added search input ("Search by name or ID...") inside the list
    - Nationality, Religion, Mother Tongue: All use SearchableDropdown component with search input
    - Calendar picker: Full month/year navigation with year selector scroll and day grid
36. **SuperAdmin Direct Profile Edit** - Completed March 2026
    - SuperAdmin sees "Save & Publish" button (saves directly via PUT /api/users/{id}/profile-direct)
    - Regular employees see "Submit for Approval" (goes through HR approval workflow)
    - SuperAdmin subtitle: "Changes will be saved directly" vs "Changes will be sent to HR for approval"
37. **Department Edit UI Fix** - Completed March 2026
    - Removed red dot bullet (`•`) characters next to department edit buttons
    - Replaced with proper "Edit" and "Deactivate" text buttons (Deactivate has pink background chip)
38. **Multi-Select Branch & Role-Based Form Publishing** - Completed March 2026
    - Publish Form page now uses a 3-step audience targeting flow: Department (required) → Role filter (optional multi-select) → Branch filter (optional multi-select)
    - Role chips show all roles present in the selected department with counts (Employee, Manager, Director, COO, etc.)
    - Branch chips show all branches present in the selected department with counts
    - Both role and branch filters support multi-select with green checkmark chips
    - "Clear role filter" and "Clear branch filter" links to reset individual filters
    - Active filters bar shows summary (e.g., "2 branch(es), 1 role(s)")
    - Employee list dynamically filters based on the intersection of department + selected roles + selected branches
    - Summary card shows department, targeted roles, targeted branches, selected employees, and assessment period
    - Backend `FormAssignmentCreate` model extended with `target_departments`, `target_roles`, `target_branches` fields
    - Backend stores all targeting metadata in the `form_assignments` collection
    - Backend `get_assigned_forms` endpoint checks `target_roles` and `target_branches` for assignment lookup
39. **Publishing Audience Templates (Save as Template)** - Completed March 2026
    - HR can save audience configurations (department + roles + branches) as reusable templates
    - "Saved Templates (N)" yellow bar appears when templates exist, with Show/Hide toggle
    - Template cards show name, department, roles, and branches at a glance
    - Clicking a template auto-fills department, role, and branch filters instantly
    - X button deletes templates; count updates in real-time
    - "Save as Template" button appears after department selection; opens modal with filter preview and name input
    - Backend: `POST/GET/DELETE /api/publishing-templates` endpoints using `publishing_templates` MongoDB collection
    - Templates persist across sessions and are sorted newest-first

40. **Admin Portal & Mobile App Form Field Upgrades** - Completed March 2026
    **Admin Portal (Edit + Add Employee):**
    - Name split into First Name / Middle Name / Last Name (as per passport) — replaces single "Name" field
    - ALL date fields converted to `type="date"` calendar pickers: DOB, Date of Joining, Passport Issue/Expiry, Emirates ID Issue/Expiry, Visa Issue/Expiry, Labour Card Expiry
    - Religion → Dropdown (12 options: Islam, Christianity, Hinduism, etc.)
    - Nationality → Dropdown (68+ nationalities)
    - Mother Tongue → Dropdown (30+ languages)
    - Employment Type → Dropdown (Full-time, Part-time, Contract, Temporary, Intern)
    - Mobile Number → Country code selector (17 countries: UAE, India, Saudi, Oman, Bahrain, Qatar, Kuwait, UK, US/CA, Philippines, Pakistan, Bangladesh, Nepal, Sri Lanka, Indonesia, Egypt, China) + digit validation per country
    - Save function composes full name from parts and mobile with country code
    **Backend:**
    - `GET /api/employees/{id}/full` returns ISO date fields (`date_of_birth_iso`, `passport_issue_date_iso`, etc.) for HTML `type="date"` compatibility
    - Stores `first_name`, `middle_name`, `last_name`, `employment_type`, `religion`, `mother_tongue`, `nationality` properly
    **Mobile App (Edit Profile):**
    - PhoneField upgraded from hardcoded +971 to country code selector dropdown (17 countries)
    - Documents section added: Passport Number, Passport Issue Date (calendar), Passport Expiry (calendar), Visa Number, Visa Issue Date (calendar), Visa Expiry (calendar)
    - CalendarPicker component now supports `label`, `startYear`, `futureYears` props for document dates
    - International phone validation: validates digit count per country code

41. **Master Settings Page** - Completed March 2026
    - New admin portal page under **Masters → Master Settings** for managing ALL dropdown options
    - 13 master categories: Employment Type, Designation, Grade, Section, Religion, Mother Tongue, Nationality, Blood Group, Employment Category, Payroll Group, Visa Type, Payment Mode, Hobbies
    - CRUD operations: Add new values, inline edit (Save), delete (X) for each item
    - Seeded 160+ default values across all categories
    - Edit Employee form now loads dropdowns dynamically from masters API (no more hardcoded lists)
    - Dynamic dropdowns: Designation, Nationality, Religion, Mother Tongue, Employment Type, Blood Group, Grade, Visa Type, Payment Mode
    - Backend: `/app/backend/routes/masters.py` with `GET /api/masters`, `POST /api/masters`, `PUT /api/masters/{id}`, `DELETE /api/masters/{id}`, `POST /api/masters/seed`

42. **Bug Fixes (March 2026)**
    - Fixed 6-digit year bug in date fields: `to_iso()` function now validates years 1900-2100 and handles DD/MM/YYYY, YYYY-MM-DD, DD-MM-YYYY formats
    - Fixed "Pending Review" blocking re-edits: Added "Cancel Request & Re-edit" button with `DELETE /api/profile-update-requests/{id}` endpoint
    - Fixed PhoneField unlimited digits: Now enforces maxLength per country code

## Key API Endpoints
- `GET /api/sales/branch-drilldown/{branch_id}` - Employee sales for a branch
- `GET /api/sales/total-retail` - Total retail with store breakdown
- `GET /api/my-modules/{employee_id}` - Dynamic tile visibility (reads module_permissions + RBAC + overrides)
- `GET /api/user-rbac/{employee_id}` - Sub-module permissions
- `PUT /api/permissions/{role}` - Save RBAC permissions (syncs to module_permissions)
- `PUT /api/module-permissions/{role}` - Save module visibility (syncs to RBAC)
- `PUT /api/user-rbac/{employee_id}` - Save per-user RBAC (syncs to employee_module_overrides)
- `GET /api/backup/collections?requested_by=` - List all collections with doc counts (SuperAdmin only)
- `GET /api/backup/export?requested_by=&collections=` - Export collections as ZIP (SuperAdmin only)
- `GET /api/backup/export-single/{name}?requested_by=` - Export single collection as JSON (SuperAdmin only)
- `GET /api/incentive-settings` - List all incentive settings
- `GET /api/incentive-settings/for-branch/{branch_id}` - Get applicable setting for a branch
- `POST /api/incentive-settings?created_by=` - Create new incentive setting
- `PUT /api/incentive-settings/{id}?updated_by=` - Update incentive setting
- `GET /api/incentive-settings/calculate/{employee_id}` - Calculate incentive with full breakdown
- `POST /api/feedback` - Submit employee feedback (general/suggestion/complaint/appreciation/concern)
- `GET /api/feedback` - List all feedback (optional: ?category=&status=)
- `GET /api/feedback/stats` - Category + status breakdown for admin dashboard
- `PUT /api/feedback/{feedback_id}` - Update feedback status/notes
- `POST /api/password/change` - Change password with strength validation

## Bug Fixes - March 2026 (Session 2)
1. **Forms Workflow Fix** - Draft forms no longer show "Publish" button. Corrected to: Draft → Submit for Approval → COO Approves → Publish
2. **Forms Count Mismatch** - Organization Overview "Forms" stat card now uses `total_forms` instead of `published_forms`
3. **React Error Fix** - Fixed handleApproveForm missing `action` parameter causing Pydantic validation error rendered as React child. Added safe error string conversion across all form handlers.
4. **Head Office Branch Assignment** - Branch manager/director dropdowns now show ALL active users (not just role-filtered)
5. **Approved Forms Section** - Added "Approved (Ready to Publish)" section in HR Hub FormsContent with distinct color

## Bug Fixes - March 2026 (Session 3)
6. **Frontend Dropdowns Connected to Backend Masters** - Nationality, Religion, Mother Tongue, Hobbies dropdowns in Edit Profile now fetch from `/api/masters` instead of hardcoded arrays. Falls back to defaults if API fails.
7. **Hobbies Multi-Select Dropdown** - Converted Hobbies from plain TextInput to MultiSelectDropdown component with chip-based selection UI. Connected to backend masters (`hobbies` type).
8. **Profile Picture HR Approval** - Non-superadmin users now submit profile picture changes for HR approval via `/api/profile-update-requests`. SuperAdmin still saves directly. UI shows "(requires HR approval)" hint.
9. **Email Field Tappable** - Email row in Profile tab is now a TouchableOpacity that navigates to Edit Profile. Shows "Tap to add your email" with arrow indicator.
10. **Employee Assessments Tab Visible** - Replaced hidden `assessments` tab with visible one for employee role. Employee tab layout now: Home, Assessments, SOPs, Incentives, Profile. Employees can now see and fill published forms.
11. **Form Publishing Fix** - Added missing `create_bulk_notifications` import in `forms.py` that was causing form publishing to fail with server error.
12. **Phone Validation Relaxed** - Profile update requests now accept any international phone format (`+` followed by 7-15 digits) instead of UAE-only `+971` format.

## Bug Fixes - March 2026 (Session 4)
13. **Branch Management Approval Chain Fix** - Fixed approval chain resolution for form submissions. Previously, if an employee had no `reviewer_1`/`manager_id` set, the system showed generic "Manager (Manager)". Now it resolves through: user.reviewer_1 → user.manager_id → branch.manager_id → any manager in same branch. Same cascade for director. Also fixed `staff` role not being recognized (treated same as `employee` throughout approval workflows).
    - Updated: `/api/next-approver/{employee_id}`, `POST /api/responses`, `POST /api/responses/{response_id}/review`, `POST /api/responses/fix-reviewers/{employee_id}`, `GET /api/responses/pending/{employee_id}`
    - Frontend: `fill-form.tsx` now normalizes `staff` → `employee` for status determination

14. **Masters Data Sync & UPPERCASE Enforcement** - Rebuilt masters collection with 255 UPPERCASE items synced from both seed defaults AND actual user data. All 13 categories (nationality, religion, mother_tongue, hobbies, blood_group, designation, grade, section, employment_type, employment_category, payroll_group, visa_type, payment_mode) now fully populated and consistent.
    - Frontend dropdowns (edit-profile.tsx) now show UPPERCASE values from masters API
    - Backend enforces UPPERCASE on all text fields (name, nationality, religion, etc.) and lowercase on email — across all save endpoints (users.py, profile_requests.py, masters.py)
    - Portal (portal.html) auto-uppercases master item creation and editing
    - 115 existing users normalized to UPPERCASE in DB
    - Removed email "@" validation hint while typing (only validates on submit)
    - Email field auto-lowercases, all other text fields auto-capitalize to UPPERCASE in frontend

15. **Date Format DD/MM/YYYY Everywhere** - All dates now display in DD/MM/YYYY format across frontend and portal. Added `parseDateStr()` that handles both YYYY-MM-DD (from DB) and DD/MM/YYYY formats, `formatDateDisplay()` for consistent output. Portal uses `fmtDate()` helper for employee detail views.

16. **Profile Picture Direct Upload** - Profile picture upload now works directly for ALL users via `POST /users/{id}/profile-picture` with FormData. Removed HR approval workflow for profile pictures. No more blocking from pending text change requests.

17. **Branch-Based Team Visibility** - Directors now ONLY see employees from their assigned branches (not all employees). Server-side filtering via `GET /api/users/my-team/{employee_id}`. Resolution: own branch + branches where director_id matches + explicit assigned_branches array.

18. **New Roles: Cluster Director & Zonal Director** - Added `cluster_director` and `zonal_director` to the role system with full RBAC permissions, module permissions, tab configurations (same as director), and dashboard integration. Can be assigned multiple branches via portal.

19. **Assigned Branches in Admin Portal** - Employee edit form now has "Assigned Branches" checkbox section for director roles. Allows multi-branch assignment for directors, cluster directors, and zonal directors.

20. **Employee ID Validation (3-4 Digits Only)** - Completed March 2026
    - Frontend login: Input filters non-digits, limits to 4 chars, validates 3-4 digit pattern before submission. `superadmin` allowed as exception.
    - Backend login (`auth.py`): Regex validation rejects non-3-4-digit IDs with 400 status.
    - Backend employee creation (`users.py`): Validates employee_id on `POST /api/employees/full`.
    - Admin portal login: `oninput` filter strips non-digits and limits to 4 chars; `portalLogin()` validates before API call.
    - Admin portal employee form: Input has `pattern`, `maxlength`, `oninput` filter; `submitCreateEmployee()` validates.

21. **Manager Review Shows Name Instead of Employee Code** - Completed March 2026
    - Review submission now stores `reviewer_name` alongside `reviewer_id` in the `reviews` collection.
    - `GET /api/responses/{id}/reviews` enriches `reviewer_name` from users collection for existing reviews missing it.
    - Frontend `review-form.tsx`: "Reviewed by:" and score comparison sections show `reviewer_name` with fallback to `reviewer_id`.

22. **Review Status Pending Bug Fix (Cluster/Zonal Director)** - Completed March 2026
    - `reviewer_role` is now normalized via `_normalize_role()` in `submit_review` endpoint — `cluster_director` and `zonal_director` correctly map to `director` for status transition logic.
    - `get_pending_responses` now handles `cluster_director` and `zonal_director` roles (was only matching exact `director`).
    - Director review check uses `$in` query for all director variants when checking if already reviewed.
    - Branch-based pending reviews now includes director's `assigned_branches` scope.
    - `assessments.tsx`: `canReview` includes `cluster_director` and `zonal_director`.

23. **Back Button Navigation Fix** - Completed March 2026
    - `review-form.tsx` and `fill-form.tsx`: Back button now uses `router.replace('/(tabs)/assessments')` instead of `router.back()` for consistent, predictable navigation.
    - All post-action redirects (submit success, already reviewed, already approved) use `router.replace` to avoid stale navigation stack.

24. **Login Placeholder Cleaned** - Completed March 2026
    - Removed "3-4 digits" hint from login input placeholder. Shows "Your ID" on mobile and "Enter your Employee ID" on admin portal.
    - Backend still enforces 3-4 digit validation silently (except superadmin).

25. **Manager Team Visibility Fix** - Completed March 2026
    - Manager 065 was seeing directors and COO in team list.
    - Fixed `/api/users/my-team/{id}`: Managers now only see same-branch employees (excluding senior roles: director, cluster_director, zonal_director, coo, chairman, hr, superadmin) + their direct reports (`manager_id` or `reviewer_1` pointing to them).

26. **Frontend/Backend Employee Fields Sync** - Completed March 2026
    - **Backend Model Updated**: Added `uae_address` (dict), `home_address` (dict), `mobile_country_code`, `alternate_country_code`, `emergency_country_code`, `hobbies` fields to `EmployeeCreateFull` model.
    - **Mobile App Dropdowns from Masters**: Nationality, Designation, Visa Type, Employment Type, Payment Mode, Blood Group, Religion dropdowns now load dynamically from `/api/masters` instead of hardcoded arrays.
    - **Admin Portal Edit Employee**: Added 20+ missing fields: Personal Email, Alternate Phone, Marital Status, UAE Address (structured: house_no/building/street/area/emirate/postal_code/landmark), Home Country Address, Food Allowance, Phone Allowance, Bank Branch, SWIFT Code, WPS Person ID, Insurance (medical number/provider/expiry/coverage), Company Assets (laptop/phone IMEI/locker/uniform/access card).
    - **Admin Portal Create Employee**: Added Personal Email, Alternate Phone, Marital Status, UAE Address, Bank Branch, SWIFT Code, WPS Person ID, Insurance, Company Assets sections. Designation changed from text input to dropdown from masters.
    - **Admin Portal Detail View**: Added UAE Address, Home Country Address, Insurance, Company Assets, Marital Status, Alternate Phone, Bank Branch, SWIFT Code, WPS Person ID sections.
    - **Data Sync**: All fields saved from mobile app or admin portal are now visible in both interfaces.

27. **Branches & Departments Consolidated into Masters** - Completed March 2026
    - **Masters Schema Extended**: Added `branch` and `department` as master types with optional `metadata` field for rich data (branch: location, manager_id, director_id; department: hod_id, is_active, created_by).
    - **Migration**: Existing data from separate `branches` and `departments` collections migrated to `masters` collection via `/api/masters/migrate` endpoint.
    - **Backward-Compatible APIs**: `/api/branches` and `/api/departments` rewritten to read/write from `masters` collection — all existing code (forms, users, incentives, reports) continues to work unchanged.
    - **Admin Portal Master Settings**: Branches and Departments now appear as the first two tabs in Master Settings page with full CRUD (Add/Edit/Delete branches with location, manager, director; Add/Edit/Deactivate departments with HOD assignment).
    - **Sidebar Cleanup**: Removed standalone "Branches" and "Departments" nav items — consolidated under "Master Settings".

28. **Global UPPERCASE Enforcement & Department Data Cleanup** - Completed March 2026
    - **Admin Portal**: Added global CSS `text-transform: uppercase` and document-level `input` event listener that auto-converts all text inputs to UPPERCASE (excludes email, password, search, login ID, date, number fields).
    - **Admin Portal Submit Functions**: `submitEditEmployee` and `submitCreateEmployee` now explicitly uppercase text fields before API calls.
    - **Backend APIs**: Expanded `TEXT_FIELDS_UPPER` to ~30 fields across `users.py` (update + create), `profile_requests.py`, including: passport_number, visa_number, emirates_id, labour_id, bank_name, bank_branch, marital_status, iban, swift_code, wps_person_id, insurance_provider, coverage_type, uniform_size.
    - **Department Employee Counts**: Fixed case-insensitive matching using `$toUpper` MongoDB aggregation in both `/api/departments` endpoint and portal's `renderDepartmentMasterTab`.
    - **Mobile App**: Added `.toUpperCase()` to `onChangeText` handlers in `departments.tsx` (edit + add), `branches.tsx` (add + edit: name, location, branch_id).
    - **Data Cleanup**: Deleted 3 auto-migrated extra departments (PROJECTS, RESEARCH AND DEVELOPMENT, RETAIL SALES) — now 8 departments matching user's intended configuration.

29. **Designation & Nationality Dropdown Linkage Fix** - Completed March 2026
    - `user-detail.tsx` and `users.tsx` edit modals had plain TextInput fields for designation and nationality — replaced with SearchableDropdown components loaded from `/api/masters`
    - Added `mastersData` state and `api.get('/masters')` call to both `loadData()` and `openEdit()` functions
    - All screens now consistently use backend masters for dropdowns: create-employee, user-detail, users list, admin portal
    - Verified: Profile page correctly displays designation from user data

30. **Role + Section Master Settings & Dropdown Fixes** - Completed March 2026
    - Added "Role" as a new master type (11 system roles)
    - Section changed from text input to dropdown in Create/Edit Employee
    - All form fields now load from masters

31. **Comprehensive Form Overhaul — Masters Linking, Validation & Bug Fixes** - Completed March 2026
    - **New Master Types**: Country (25), State/Province (69 in STATE|COUNTRY format), Relationship (13), Bank (15 UAE banks) — all visible in Master Settings with full CRUD
    - **Country/State Dependent Dropdowns**: Home Country Address now has Country dropdown; State/Province auto-filters based on selected country (India→30 states, UAE→7 emirates, etc.)
    - **Emergency Contact Overhaul**: Country code dropdown (+971, +91, etc.) + phone digit validation (UAE=9 digits, India=10 digits), relationship as dropdown from masters, contact name blocks numbers
    - **Bank Name Dropdown**: Changed from text input to SELECT loaded from Bank master
    - **Name Validation**: All name fields (first, middle, last, emergency contact name) block numbers via frontend oninput + backend re.sub stripping
    - **Assigned Branches Bug Fix**: Fixed using wrong variable (_branchData→_portalBranches) causing empty checkboxes
    - Applied to both Create Employee AND Edit Employee forms
    - Backend enforces number stripping on create AND update routes

## Upcoming Tasks (Prioritized)
### P0
- Attendance & Leave Management Module

### P1
- Incentive Auto-Calculator UI

### P2
- AI SOP Generator in Admin Portal (LLM integration needed)
- Task Management Module
- Email Notifications/Outlook Integration
- Custom Workflow Builder
- Reports & Analytics Dashboard
- Production Password Policy (DOB-based defaults)

### P3
- Incident Reporting System
- UAE Timezone Fix (UTC -> GMT+4)
- Refactoring `portal.html` (4,500+ lines)

## Test Credentials
- SuperAdmin: `superadmin` / `1`
- Chairman: `001` / `1`
- MD: `002` / `1`
- COO: `003` / `1`
- Director: `006` / `1`
- Standard User (HR): `110` / `1`
