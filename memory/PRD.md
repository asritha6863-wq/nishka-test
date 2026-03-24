# Nishka Jewellery - Performance Management System PRD

## Original Problem Statement
Multi-level employee performance management system for Nishka Jewellery (UAE). COO Javeed requires comprehensive assessment workflow with role-based access.

## Architecture
- **Mobile App**: Expo React Native Web (port 3000)
- **Backend**: FastAPI (port 8001)
- **Database**: MongoDB (test_database)
- **Web Portal**: HTML served at /api/portal

## What's Been Implemented

### Form Submission Flow Fix (March 20, 2026)
**Problem**: Forms could be submitted unlimited times, and submitted forms still showed "Fill Form" button
**Solution Implemented**:
1. **MyFormsContent (hr-hub.tsx)** now categorizes forms into:
   - **To Fill**: `pending`, `assigned` statuses
   - **In Review**: `pending_manager_review`, `pending_director_review`, `pending_coo_review`
   - **Completed**: `approved`, `completed`
2. **fill-form.tsx** checks if user has already submitted and shows:
   - Progress Timeline with status steps (Submitted → Manager Review → Director Review → Final Approval)
   - Status message (e.g., "Your assessment is being reviewed by the Director")
   - Prevents re-submission with message "You have already submitted this form"
3. All form cards are now clickable - pending shows fill form, submitted shows progress

### CRITICAL BUG FIX: Employee Form Filling (March 20, 2026)
- **Issue**: Employees clicking "Fill Form" saw "Form not found" error
- **Root Cause**: `/app/frontend/app/fill-form.tsx` expected `formId` param but navigation passed `form_id`
- **Fix**: Line 43 now accepts both: `const formId = (params.formId || params.form_id) as string;`

### Form Module Workflow (VERIFIED WORKING - March 20, 2026)

### Complete Flow:
1. **Create Form** → `/hr/forms` → "+" button → Status: DRAFT
2. **Edit Draft** → `/hr/forms` → "Edit" button → Make changes before submission
3. **Submit for Approval** → `/hr/forms` → "Submit for Approval" button → Status: PENDING_APPROVAL
4. **COO Reviews** → `/coo/form-approvals` → View form details, questions, Edit if needed
5. **COO Approves/Rejects** → Status: APPROVED or REJECTED
6. **HR Publishes** → `/hr/publish-form?form_id=xxx` → Select departments/employees → Status: PUBLISHED
7. **View Responses** → `/hr/forms` → "Download" button on published forms → Excel report

### API Endpoints:
- `GET /api/forms` - List all forms
- `GET /api/forms/pending-approval?coo_id=xxx` - COO pending forms
- `POST /api/forms/{form_id}/submit-for-approval?submitted_by=xxx` - Submit for COO
- `POST /api/forms/{form_id}/approval?coo_id=xxx` - Approve/reject
- `POST /api/forms/{form_id}/publish?assigned_by=xxx` - Publish to employees
- `GET /api/reports/download-submissions/{form_id}` - Download Excel

### Pages:
- `/hr/forms` - All Forms list with Edit/Submit/Download buttons
- `/hr/create-form` - Create new form
- `/hr/edit-form?form_id=xxx` - Edit existing form
- `/hr/publish-form?form_id=xxx` - Publish to employees (select department)
- `/coo/form-approvals` - COO approval dashboard
- `/hr/form-responses?form_id=xxx` - View individual responses

---

## Comprehensive Employee Creation System (UPDATED - March 20, 2026)
A complete multi-step employee onboarding form for HR to capture extensive personal, documentary, employment, and salary information for UAE-based operations.

- [x] **Complete UI/UX Overhaul** - Addressed the "half white screen" layout issue with proper full-width design
- [x] **Phone Number Fields with Country Code Validation**:
  - Mobile Number, Alternate Phone, Emergency Contact all have country code dropdowns
  - Pre-populated options: UAE (+971, 9 digits), India (+91, 10 digits), Pakistan (+92, 10 digits), Philippines (+63, 10 digits), etc.
  - Validation hint shows required digit count based on selected country
  - Flags displayed next to country codes for easy identification
- [x] **DD-MM-YYYY Date Format** - All date fields (DOB, document issue/expiry dates) now use DD-MM-YYYY format with auto-formatting
- [x] **Emirates ID Formatting**:
  - Input enforces `xxx-xxxx-xxxxxxx-x` format (15 digits total)
  - Only numeric characters accepted
  - Auto-formatting as user types
  - Clear format hint displayed below field
- [x] **Passport Auto-Capitalize** - Passport number field automatically converts to uppercase for alphanumeric input
- [x] **Document Issue Dates** - Added Issue Date fields for:
  - Passport (with Issue Country dropdown)
  - Emirates ID
  - Visa
- [x] **Religion Dropdown** - Pre-filled options: Islam, Hinduism, Christianity, Buddhism, Sikhism, Judaism, Other
- [x] **Structured UAE Address**:
  - House/Flat No., Building Name, Street, Area/District
  - **Emirates Dropdown** (Abu Dhabi, Dubai, Sharjah, Ajman, Umm Al Quwain, Ras Al Khaimah, Fujairah)
  - Landmark (Optional), P.O. Box / Postal Code
- [x] **Structured Home Country Address**:
  - House/Flat No., Building Name, Street, Area/Locality
  - City, State/Province
  - **Country Dropdown** (20+ countries)
  - Landmark (Optional), Postal/ZIP Code

- [x] **8-Section Multi-Step Form** (`/app/hr/create-employee.tsx`):
  - **Personal**: Employee ID (with generator), Password (with generator), Name, Email, Phone, DOB, Gender, Nationality, Blood Group, Marital Status, Religion
  - **Address**: Current Address, City, Country, Postal Code, Permanent Address, Home Country Address
  - **Documents (UAE)**: Passport (number, expiry, issue country), Emirates ID (number, expiry), Visa (number, type, expiry), Labour Card (number, expiry)
  - **Employment**: Branch, Department, Designation, Role, Date of Joining, Employment Type, Probation, Manager, Director, Work Schedule
  - **Salary**: Basic Salary, Housing Allowance, Transport Allowance, Food Allowance, Phone Allowance, Other Allowances, Payment Mode, Pay Frequency + Auto-calculated Gross Salary
  - **Bank**: Bank Name, Account Number, IBAN, Branch, SWIFT Code, WPS Person ID
  - **Emergency**: Contact Name, Relationship, Phone, Email, Address
  - **Other**: Medical Insurance, Insurance Provider, Company Laptop/Phone, Locker, Uniform Size, Access Card

- [x] **Backend API** (`POST /api/employees/full`):
  - Creates employee with 50+ fields
  - Auto-generates display name from first/middle/last name
  - Auto-calculates gross salary from salary components
  - Document expiry alerts for passport, Emirates ID, visa, labour card, insurance (within 90 days)
  - Password hashing and secure storage

- [x] **Additional APIs**:
  - `GET /api/employees/{id}/full` - Get complete employee profile
  - `PUT /api/employees/{id}/full` - Update employee profile

- [x] **Frontend Features**:
  - Tab-based navigation between 8 sections
  - Generate Employee ID button (role-based prefix: EMP, MGR, DIR, HR, HOD)
  - Generate Password button (secure 10-char with special chars)
  - Real-time gross salary calculation display
  - Dropdown data loaded from branches, departments, designations, managers, directors APIs
  - Form validation for required fields
  - Success/error alerts with document expiry warnings

- [x] **Test Coverage**:
  - 16 backend tests created (`/app/backend/tests/test_employee_creation.py`)
  - All employee creation scenarios tested
  - Document expiry alert generation verified

### Support Ticketing System - Phase 1 MVP (NEW - March 19, 2026)
A comprehensive IT Helpdesk system for store operations, enabling staff to raise IT support tickets.

- [x] **6 Ticket Categories with 50+ Issue Types**:
  - POS & Billing (10 types: POS not starting, Invoice errors, Payment terminal, etc.)
  - Hardware (10 types: Printer, Scanner, CCTV, Biometric, Network devices, etc.)
  - Software & ERP (10 types: ERP login, Stock mismatch, Data sync, etc.)
  - Inventory (8 types: Stock correction, Tagging issues, Transfers, etc.)
  - Finance & Compliance (8 types: VAT corrections, GST export, Tax errors, etc.)
  - Store Operations (10 types: Internet, Security system, HVAC, Safe/Vault, etc.)

- [x] **Priority-based SLA System**:
  - Critical: 30min response, 2hr resolution (Red)
  - High: 1hr response, 6hr resolution (Orange)
  - Medium: 4hr response, 24hr resolution (Yellow)
  - Low: 8hr response, 48hr resolution (Blue)

- [x] **Role-Based Workflow**:
  - Store Manager: Creates tickets → Status: pending_approval
  - Store Director: Approves/Rejects tickets → Status: approved/rejected
  - IT Manager: Assigns tickets to engineers → Status: assigned
  - IT Engineer: Starts work → In Progress, Resolves → Status: resolved
  - Store Manager: Confirms resolution → Status: closed (with rating & feedback)

- [x] **Backend APIs** (`/api/tickets/*`):
  - `GET /api/ticket-categories` - All categories with types
  - `GET /api/ticket-types` - All 50+ ticket types
  - `GET /api/ticket-priorities` - Priority definitions
  - `POST /api/tickets` - Create ticket
  - `GET /api/tickets` - List with filters (status, priority, category, store, assignee)
  - `GET /api/tickets/{ticket_id}` - Get ticket with comments & activity
  - `POST /api/tickets/{id}/approve` - Director approves
  - `POST /api/tickets/{id}/reject` - Director rejects with reason
  - `POST /api/tickets/{id}/assign` - IT Manager assigns engineer
  - `POST /api/tickets/{id}/start` - Engineer starts work
  - `POST /api/tickets/{id}/resolve` - Engineer resolves with notes
  - `POST /api/tickets/{id}/confirm` - Store confirms with rating
  - `POST /api/tickets/{id}/comments` - Add comment (internal/external)
  - `GET /api/tickets/my-tickets/{employee_id}` - User's tickets
  - `GET /api/tickets/dashboard/it` - IT team dashboard
  - `GET /api/tickets/dashboard/store/{store_id}` - Store dashboard

- [x] **Frontend: Tickets Hub** (`/app/modules/tickets-hub.tsx`):
  - Role-based tabs: My Tickets, Pending Approval, IT Queue, All Tickets, Dashboard
  - Ticket cards with: Priority badge, Status badge, Store name, Device, SLA timer
  - IT Dashboard: Stats grid (Critical, High, Unassigned, SLA Breached), Status overview

- [x] **Frontend: Create Ticket Wizard** (`/app/tickets/create.tsx`):
  - Step 1: Category selection (6 categories with icons)
  - Step 2: Issue type selection (with priority & SLA info)
  - Step 3: Details form (Title, Description, Store, Device, Attachments)
  - **Auto-branch Selection**: If manager is mapped to a branch, it's auto-selected and locked
  - **File Attachments**: Camera photos, Gallery images, PDF documents
  - Progress bar shows step progress

- [x] **Frontend: Ticket Detail Page** (`/app/tickets/[ticket_id].tsx`):
  - Tabs: Details, Comments, Activity
  - Info cards: Store, Category, Device, Created date
  - People section: Creator, Approver, Assignee with timestamps
  - **Attachments section**: View uploaded files with download option
  - Resolution section (when resolved)
  - Feedback section (when closed with rating)
  - Role-based action buttons: Approve/Reject, Assign, Start, Resolve, Confirm
  - Add comment modal with internal comment option

- [x] **Data Models**:
  - `tickets` collection - Main ticket documents (includes attachments array)
  - `ticket_comments` collection - Comments on tickets
  - `ticket_activity` collection - Activity log/audit trail

- [x] **File Upload APIs (NEW)**:
  - `POST /api/tickets/{id}/attachments` - Upload file attachment (image/PDF)
  - `GET /api/tickets/{id}/attachments/{att_id}` - Download attachment

### Auth State Persistence Fix (BUG FIX - March 19, 2026)
- [x] **Fixed module hub pages** to properly check `isLoading` from authStore
- [x] **Updated pages**: tickets-hub.tsx, sop-hub.tsx, hr-hub.tsx, forms-hub.tsx, create.tsx, [ticket_id].tsx
- [x] **Pattern**: Pages now wait for auth hydration before fetching data, redirect to login if unauthenticated

### Enhanced SOP Assignment System (NEW - March 19, 2026)
- [x] **Flexible SOP Assignment** - Assign SOPs by:
  - Role (employee, manager, director, hr, coo, hod, chairman)
  - Designation (24+ designations: Store Manager, Guest Relations Executive, etc.)
  - Individual Employee (specific employee_ids)
  - Seniority Level (all, senior, junior)

- [x] **Backend APIs for Assignment**:
  - `GET /api/sops/assignment-matrix` - Get all SOPs with designations and employees for matrix view
  - `GET /api/sops/for-employee/{employee_id}` - Get SOPs applicable to a specific employee
  - `PUT /api/sops/{sop_code}/assignments` - Update SOP assignments
  - `POST /api/sops/bulk-assign` - Bulk assign SOPs to multiple designations/employees
  - `GET /api/designations` - Get all designations (default + custom)
  - `POST /api/designations` - Add custom designation
  - `DELETE /api/designations/{name}` - Delete custom designation

- [x] **Frontend: SOP Assignment Matrix** (`/app/hr/sop-designation-matrix.tsx`)
  - List all SOPs with assignment summary badges (Roles, Designations, Individual)
  - Category filter (Store Operations, Sales, Inventory, Security, Finance, HR, Customer Service)
  - Search functionality
  - Tap SOP to open assignment modal with:
    - Seniority level selector (All, Senior, Junior)
    - Designation multi-select chips (24+ options)
    - Employee search and multi-select
  - Add new designation button (+)
  - Accessible from HR Control Panel > Quick Actions > SOP Assignment Matrix

### AI-Powered PDF to SOP Generation (NEW - March 19, 2026)
- [x] **PDF to SOP API** (`POST /api/sops/generate-from-pdf`)
  - Upload PDF document containing procedure
  - AI extracts text using pdfplumber
  - GPT-4o-mini structures content into SOP format
  - Returns title, description, steps, suggested roles, key points
  - Auto-generates SOP code with category prefix (STORE, SALES, INV, etc.)
  - Uses emergentintegrations library v0.1.1 with EMERGENT_LLM_KEY

- [x] **Save Generated SOP** (`POST /api/sops/save-generated`)
  - Saves AI-generated SOP as draft
  - Validates required fields (sop_code, title, category, department, description, steps)
  - Handles duplicate SOP codes by appending UUID suffix

- [x] **Frontend: AI SOP Generator Page** (`/app/hr/sop-from-pdf.tsx`)
  - PDF file upload with drag-and-drop support
  - Category selection chips (Store Operations, Sales, Inventory, Security, Finance, HR, Customer Service)
  - Department selection chips (Retail, Sales, Inventory, Security, Finance, HR, Customer Service, Operations, Warehouse, Head Office)
  - AI processing indicator with status messages
  - Generated SOP preview with editable fields (title, description, steps)
  - Add/remove steps functionality
  - Key points display from AI analysis
  - Save as Draft button
  - Accessible from HR Control Panel > Quick Actions > AI SOP Generator

### SOP Approval Workflow (NEW - March 2026)
- [x] **SOP Submission for Approval** (`POST /api/sops/submit-for-approval`)
  - HR creates SOP as Draft → Submits to COO/Chairman/Director for approval
  - Configurable approver selection (not hardcoded)
  - Creates notification for approver
  - SOP status changes to `pending_approval`

- [x] **SOP Approval/Rejection** (`POST /api/sops/approval-action`)
  - Approver can approve → status becomes `active` (published)
  - Approver can reject → status becomes `rejected` with reason
  - Notifies HR of the decision

- [x] **Pending Approvals View** (`GET /api/sops/pending-approvals/{approver_id}`)
  - COO/Chairman/Director can view all SOPs pending their approval

- [x] **Frontend: SOP Edit Page Updates**
  - "Save as Draft" button for creating/updating
  - "Submit for Approval" button (only for draft/rejected SOPs)
  - Approver selection modal with COO/Chairman/Director options
  - Approval status banner showing current status and approver info
  - Rejection reason displayed for rejected SOPs

### Watermark System (UPDATED - March 2026)
- [x] **Subtle Scattered Watermarks**
  - Reduced from 20 dense marks to 3 subtle marks
  - Positions: top-left (15%, 10%), center (45%, 40%), bottom-right (20% from bottom, 15% from right)
  - Opacity: 0.04 (very light)
  - Shows employee_id and timestamp
  - Rotation: -25 degrees
  - Only visible on web platform

### Mock Email System (NEW - March 2026)
- [x] **Email Queue Collection** (`db.email_queue`)
  - Password reset emails stored in database
  - Ready for future Outlook integration
  - Fields: type, to_email, to_name, subject, body, status, created_at
  - Flag: `mock_email: true`

### Password Management System (NEW - March 2026)
- [x] **Admin Password Reset** (`POST /api/password/reset`)
  - HR/COO/SuperAdmin can reset any user's password
  - Generates secure temporary password (12 chars, all requirements met)
  - Sets `must_change_password` flag on user account
  - Returns temporary password for admin to share with employee
  
- [x] **Password Change** (`POST /api/password/change`)
  - User changes their own password
  - Validates password strength before accepting
  - Clears `must_change_password` flag after successful change
  - If forced reset, doesn't require current password
  
- [x] **Password Validation** (`POST /api/password/validate`)
  - Validates password strength without saving
  - Returns is_valid, errors array, and strength level
  
- [x] **Strong Password Requirements**
  - Minimum 8 characters
  - At least 1 uppercase letter (A-Z)
  - At least 1 lowercase letter (a-z)
  - At least 1 number (0-9)
  - At least 1 special character (!@#$%^&*()_+-=[]{}|;:,.<>?)

- [x] **Frontend: Password Reset Modal** (HR Manage Users)
  - Key icon button on each user card
  - Confirmation dialog with password requirements info
  - Displays temporary password after reset with copy button
  - Warning about secure sharing

- [x] **Frontend: Forced Password Change** (Login Page)
  - Modal appears when `must_change_password` is true
  - Password strength indicator (5 checks with visual feedback)
  - Confirm password validation
  - Can't proceed until password meets all requirements

### Role-Based Navigation (UPDATED - March 2026)
| Role | Tab 1 | Tab 2 | Tab 3 | Tab 4 | Tab 5 |
|------|-------|-------|-------|-------|-------|
| Employee | Home | Incentives | Assignments | SOPs | Profile |
| Manager | Home | Assignments | Team | SOPs | Profile |
| Director | Home | Assignments | Sales | Team | Profile |
| HR/Admin | Home | Team | Admin | Reports | Profile |
| COO/Chairman/HOD | Home | Analytics | Team | Admin | Profile |

### Restructured Task & SOP System (UPDATED - March 2026)

#### SOPs Tab with Sub-tabs (`/app/(tabs)/sops.tsx`)
- [x] **Daily Checklist Sub-tab**
  - Shows SOP-based daily tasks grouped by SOP
  - Today's Progress with percentage and "All done!" trophy badge
  - Task completion with timestamps (e.g., "Completed at 12:52 PM")
  - Tasks grouped by SOP (Store Opening Procedure - 5/5 completed)
  - Individual task checkboxes with step number, title, description
  
- [x] **All SOPs Sub-tab**
  - Search box: "Search SOPs..."
  - Category filter chips: All, Store Ops, Sales, Inventory, Security, Finance, HR, Customer
  - SOP cards with status dot, code, title, description, category, applicable roles
  - Daily checklist badge indicator on SOPs

#### Assignments Tab (Manual Tasks Only) (`/app/(tabs)/tasks.tsx`)
- [x] **Renamed from "Tasks" to "Assignments"**
  - Header: "Assignments - Tasks assigned by your manager"
  - Stats cards: Total, Pending, Done
  - Filter tabs: All, Pending, Completed
  - Task cards with due dates and priority badges (HIGH/MEDIUM/LOW/URGENT)
  - Recurring task indicators
  - NO SOP daily tasks - only manually assigned tasks

- [x] **Task Assignment APIs**
  - `POST /api/tasks` - Create and assign tasks
  - `GET /api/tasks/my-tasks/{employee_id}` - Get assigned tasks only
  - `POST /api/tasks/{task_id}/complete` - Complete a task
  - `GET /api/tasks/assigned-by/{manager_id}` - Manager's assigned tasks

- [x] **Today's Tasks Widget** (Dashboard)
  - Circular progress showing daily SOP checklist % completion
  - Quick stats: done/pending counts
  - Tap to navigate to SOPs page Daily Checklist

### HR SOP Admin Views (NEW - March 2026)
- [x] **SOP Role Matrix** (`/app/hr/sop-roles-matrix.tsx`)
  - Grid view: SOPs vs Roles (EMP, MAN, DIR, HR, COO, HOD, CHA)
  - Click checkboxes to toggle role assignments
  - Daily checklist toggle column
  - Legend showing Assigned/Not Assigned/Daily Checklist
  - Link to SOPs by Role view
  
- [x] **SOPs by Role** (`/app/hr/sop-by-role.tsx`)
  - Role selector chips with SOP counts per role
  - Summary card showing selected role, SOP count, Daily/Active stats
  - SOPs grouped by category (Store Operations, Sales, etc.)
  - Each SOP card shows code, title, role count, Daily badge
  - Link back to Role Matrix view

- [x] **HR Control Panel Integration**
  - Added "SOP Role Matrix" action card
  - Added "SOPs by Role" action card

### SOP Module (NEW - March 2026)
- [x] **SOP List Page** (`/app/(tabs)/sops.tsx`)
  - View all SOPs with search and category filters
  - Categories: Store Ops, Sales, Inventory, Security, Finance, HR, Customer Service
  - 15 sample SOPs seeded for jewelry retail
  - Create SOP button for HR/Admin (pink + icon)
- [x] **SOP Detail Page** (`/app/sop/[sop_code].tsx`)
  - Full SOP view with info card, steps accordion
  - Category icon, department, country scope
  - Version and status badges
  - Applicable roles display
  - Expandable procedure steps
  - SOP Acknowledgment feature for employees
- [x] **SOP Create/Edit Page** (`/app/hr/sop-edit.tsx`)
  - Create new SOPs (HR/Admin only)
  - Edit existing SOPs
  - Delete SOPs with confirmation
  - Form sections: Basic Info, Classification, Procedure Steps
  - Multi-select for categories, roles, status
  - Dynamic step management (add/remove steps)
  - **BUG FIX (March 2026)**: Added `isAuthLoading` check before role authorization to prevent "Access Denied" showing before auth completes

- [x] **SOP Compliance Tracker Widget** (Dashboard)
  - Shows completion percentage in circular progress indicator
  - Displays count of completed vs total applicable SOPs
  - Lists pending SOPs with "view more" option
  - Clickable to navigate to full SOP list
  - Auto-loads based on user's role and applicable SOPs

- [x] **SOP Acknowledgment System**
  - Employees can read and acknowledge SOPs from the detail page
  - Acknowledgment button with confirmation text
  - Tracks who acknowledged and when
  - Updates dashboard compliance tracker automatically

- [x] **SOP Acknowledgment Report** (`/app/hr/sop-report.tsx`)
  - HR/Admin can view acknowledgment status for any SOP
  - Shows total applicable employees, acknowledged count, pending count
  - Progress bar with completion percentage
  - Tab-based view: Pending vs Acknowledged users
  - Search filter by name, employee ID, or branch
  - Shows acknowledgment timestamp for completed users
- [x] **SOP Backend APIs**
  - `GET /api/sops` - List all SOPs (with auto-seed)
  - `GET /api/sops/{sop_code}` - Get single SOP
  - `POST /api/sops` - Create SOP (HR/Admin)
  - `PUT /api/sops/{sop_code}` - Update SOP
  - `DELETE /api/sops/{sop_code}` - Delete SOP
  - `POST /api/sops/acknowledge` - Employee acknowledges SOP
  - `GET /api/sops/acknowledgments/{employee_id}` - Get acknowledgments
  - `GET /api/sops/stats/dashboard` - SOP statistics

### Core System
- [x] Role-based login (employee, manager, director, hr, coo, chairman, hod, superadmin)
- [x] Super Admin profile with full access
- [x] All Ionicons replaced with emojis (24 files)
- [x] Light pink/white Nishka theme across entire app
- [x] Department management (create, edit, deactivate)
- [x] Branch management
- [x] User management (CRUD)
- [x] **Custom Approval Chain** - HR can assign Reviewer 1, 2, 3 per employee (Create & Edit User)
- [x] **Approval Flow Preview** - Visual diagram showing Employee → Reviewer 1 → Reviewer 2 → Reviewer 3 → Completed

### Form Builder (HR) (UPDATED - March 20, 2026)
- [x] **Forms List Question Count Fix**: Backend `/api/forms` now returns correct question count by checking both form document and separate `questions` collection
- [x] **Form Card Navigation**: Added "View Details →" link on each form card to navigate to form detail page
- [x] **Form Detail Page** (`/app/hr/form-detail.tsx`): Displays form title, description, type, status, and all questions with their types
- [x] Quantitative/Qualitative weightage split (e.g., 70/30)
- [x] Auto-calculated marks from weightage %
- [x] Remaining weightage tracking per category
- [x] Tally validation (must total 100% per category)
- [x] 5 Answer Types: Scoring(%), Star Rating, Rating Scale, Custom Options, Text
- [x] Custom Options with % marks per option
- [x] Add/Delete questions
- [x] Question category (Quantitative/Qualitative)
- [x] Edit form with same features as create
- [x] COO can edit forms (navigates to same edit page)

### Assessment Workflow
- [x] Employee → Manager → Director → COO approval chain
- [x] **Dynamic Approval Chain** - Uses custom reviewer_1, reviewer_2, reviewer_3 if defined
- [x] Next approver name shown before submit (all levels)
- [x] Employee scoring: Scoring(%), Stars, Rating Scale, Custom Options
- [x] Manager/Director/COO review: Same answer types with marks shown
- [x] 3-column layout: Employee | Manager | Director + Your Rating
- [x] Score calculation: percentage-based for all types
- [x] Submitted forms locked (no re-submission)
- [x] Status tracker on submitted forms
- [x] Manager's own forms go directly to Director (skip self-review)

### Dashboards
- [x] Employee: Sales graph, team ranking, category breakdown
- [x] Director: Store sales + All Stores Ranking + My Employees Ranking
- [x] COO/Chairman: Total retail sales + Store-wise chart + Store Performance Ranking
- [x] HR: Organization overview, employees by role, assessment status

### Web Admin Portal (/api/portal)
- [x] **Login & RBAC Authentication (NEW - March 23, 2026)** - Portal now requires login
  - Allowed roles: HR, COO, Chairman, Super Admin, IT
  - Denied roles: Employee, Manager, Director, HOD
  - JWT token stored in localStorage
  - Role verification on login and page load
  - Logout functionality
- [x] Dashboard with stats
- [x] Data Upload (Targets, Sales, Attendance, Incentive Excel)
- [x] Reports & Download (Submission tracking, Consolidated report, Excel data)
- [x] Form Management with Download & Delete per form
- [x] **Delete Form Confirmation** - Platform-specific dialogs (window.confirm/Alert.alert)
- [x] **Clear All Forms Confirmation** - Warning dialog before destructive action
- [x] Score Dashboard
- [x] Store Ranking (all stores comparison)
- [x] Employee Positions by store
- [x] Completed Reviews (HR report)
- [x] App User List
- [x] Masters (Branches, Departments, Categories)
- [x] API Documentation for ERP/HRMS team
- [x] System Settings

### Excel Upload/Download
- [x] Upload: Targets, Sales, Attendance, Incentive
- [x] Download templates
- [x] Download submissions per form (with remarks, color-coded)
- [x] Incentive API for app dashboard

## Fixed Issues (December 2025 / March 2026)
1. ✅ **Custom Options Feature** - Fixed missing CustomOption interface
2. ✅ **Edit Form Missing Features** - Added weightage summary badges
3. ✅ **Answer Type Buttons Overflow** - Added flexWrap to typeButtons
4. ✅ **Weightage Validation** - Added 100% validation
5. ✅ **Back Button Consistency** - Updated 20+ pages
6. ✅ **Delete Form Confirmation (Web)** - Platform-specific window.confirm for web
7. ✅ **Clear All Forms Confirmation** - Added warning dialog
8. ✅ **Edit User Approval Chain** - Added Reviewer 1, 2, 3 to Edit User modal
9. ✅ **Approval Flow Preview** - Visual diagram showing approval chain dynamically
10. ✅ **Text Question Score Display** - Shows "N/A" for employee score (text questions rated by reviewers only)

## Known Issues / Pending
1. Form weightage validation - Already comprehensive (validates Quant+Qual=100%, each category's questions sum to 100%)
2. Score calculation at all levels needs end-to-end verification

## Completed P0 Features (March 21, 2026 Session)

### RBAC Roles & Permissions System (NEW - March 21, 2026)
- [x] **Backend RBAC APIs** (14 pytest tests - all passing):
  - `GET /api/roles` - Returns all system roles (superadmin, hr, coo, director, manager, employee, chairman, hod) + custom roles
  - `POST /api/roles` - Create custom roles
  - `PUT /api/roles/{role_id}` - Update role metadata
  - `DELETE /api/roles/{role_id}` - Delete custom roles (system roles protected)
  - `GET /api/permissions` - Get module-level CRUD permissions for all roles
  - `GET /api/permissions/{role}` - Get permissions for specific role
  - `POST /api/permissions` - Save permissions for multiple roles
  - `PUT /api/permissions/{role}` - Update specific role permissions
  - `POST /api/permissions/reset/{role}` - Reset to defaults
  - `GET /api/check-permission/{employee_id}/{module}/{action}` - Check if user has permission

- [x] **Frontend Roles & Permissions Page** (`/admin/roles-permissions.tsx`):
  - Two-tab interface: Roles list | Permissions matrix
  - Role selector pills (Superadmin, HR, COO, Director, Manager, Employee, Chairman, HOD)
  - 6 module categories: Administration, HR Management, Assessment & Forms, Incentives, Support, Sales
  - 16 modules with granular CRUD toggles (View, Add, Update, Delete, Export, Approve, Publish, Assign)
  - "Add New Role" modal for custom role creation
  - Save button persists changes to MongoDB

- [x] **Permission Defaults by Role**:
  - SuperAdmin: Full access to all modules (cannot be modified)
  - HR: Full CRUD on employees, forms, appraisals; View-only on roles & permissions
  - COO/Chairman: View + Approve on forms, appraisals, incentives
  - Director/Manager: Limited view access to assigned modules
  - Employee: View + Add on helpdesk and SOPs only

- [x] **Data Storage**:
  - `custom_roles` collection: Custom role definitions
  - `rbac_permissions` collection: Persisted permission overrides

- [x] **Real-Time Permission Enforcement** (NEW - March 21, 2026):
  - `verify_permission(employee_id, module, action)` helper function in backend
  - Enforced on critical endpoints:
    - `POST /api/users` - requires `employees.add` permission
    - `POST /api/employees/full` - requires `employees.add` permission
    - `PUT /api/users/{id}` - requires `employees.update` permission
    - `DELETE /api/users/{id}` - requires `employees.delete` permission
    - `POST /api/forms` - requires `forms.add` permission
    - `PUT /api/forms/{id}` - requires `forms.update` permission
    - `DELETE /api/forms/{id}` - requires `forms.delete` permission
    - `POST /api/departments` - requires `departments.add` permission
  - Unauthorized requests return: `403 Permission denied: {role} cannot {action} {module}`
  - SuperAdmin always has full access (bypasses all checks)

### Employee Management Consolidation (March 21, 2026)
- [x] **Unified Add Employee Page** (`/hr/create-employee`):
  - Added HOD picker, 3-level Reviewer pickers (Reviewer 1/2/3)
  - Added "Auto-Fill Based on Branch" button for approval chain
  - All navigation routes now point to `/hr/create-employee`
  - Form includes: Personal, Address, Documents, Employment, Salary, Bank, Emergency, Other sections

### UI Fixes (March 21, 2026)
- [x] **Renamed misleading module**: "Sales Dashboard" → "Form Scores" (accurate description)

### Helpdesk Department Routing (March 21, 2026)
- [x] **Automatic ticket routing based on category**:
  - IT-related (POS, Hardware, Software) → IT Department
  - Finance → Finance Department, HR → HR Department, etc.
- [x] **New `routed_to_department` field** on tickets
- [x] **Filter tickets by department**: `GET /api/tickets?routed_to_department=IT%20Department`

## Dashboard Features (Already Implemented)
- ✅ **Bar Charts** - Sales bar charts for Employee, Manager, Director, COO dashboards
- ✅ **Store Ranking** - "All Stores Ranking" comparison for Directors and COO/Chairman
- ✅ **Employee Positions** - "My Employees Ranking" for Directors

## Upcoming Tasks (P1)
- ✅ All P1 tasks completed!

## Completed P1 Features (This Session)
- [x] Show "Next Approver" name on submission screen (already implemented)
- [x] Darken Tab Bar text for better visibility (changed inactive color to #333333)
- [x] Add "View" option for published forms (COO + Super Admin)

## Future Tasks (P2-P3)
- Implement Incident Reporting System (P1)
- Email Integration (P2)
- Full HRMS expansion (Attendance, Leave, Task Management)
- Custom Workflow Builder
- Support Tickets System
- Reports & Analytics Dashboard

## Completed P2-P3 Features (This Session)
- [x] **Quarterly Qualitative Reviews** - Dedicated page for 100% qualitative quarterly assessments with Q1-Q4 grid
- [x] **Annual Summary Reports** - Yearly performance overview with employee breakdown and bar charts
- [x] **Company Logo Watermark** - Nishka Jewellery gold logo displayed as subtle watermark on all pages

## Completed P0 Features (March 2026 Session)
- [x] **Branch Management System** - Complete branch management for assigning approvers:
  - **Branch Management Page** (`/hr/branches.tsx`):
    - List view of all branches with manager/director assignment status
    - Edit Branch modal with name, location, and approver dropdowns
    - Add new branch functionality
    - Web-compatible WebSelect component (replaced @react-native-picker/picker)
  - **Backend APIs**:
    - `GET /api/branches` - List all branches with manager_id/director_id
    - `POST /api/branches` - Create new branch
    - `PUT /api/branches/{branch_id}` - Update branch (name, location, manager_id, director_id)
    - `DELETE /api/branches/{branch_id}` - Delete branch
  - **Dashboard Integration**: Added "Branch Management" module card visible to HR/COO/SuperAdmin
  - **Auto-fill Approval Chain**: "Auto-fill from Branch" button in User Create/Edit pages
    - Automatically populates reviewer_1 (Branch Manager) and reviewer_2 (Branch Director)
    - Uses `getBranchApprovers()` function that checks branch.manager_id/director_id first, then falls back to users by role+branch
  - **Quick Branch Assignment** (in Users List):
    - Each user card shows their current branch with a clickable indicator
    - Clicking opens a modal to quickly change the user's branch
    - Automatically fills the approval chain when a new branch is assigned
    - Shows "No Branch" for unassigned users

- [x] **Dashboard UI Redesign** - Transformed the home screen into a modern "Nishka One" platform hub with:
  - Modern platform header with greeting, username, and role badge
  - Branded welcome card featuring "Nishka One - Your All-in-One Business Operations Hub"
  - Quick stats row showing Employees, Branches, and Active Forms counts
  - 12 platform module cards in a 2-column grid layout:
    - **Active Modules**: HR & Team, Forms & Reviews, Sales Dashboard, Incentives, Appraisals, Quarterly Reviews
    - **Coming Soon Modules**: Attendance, Task Management, Support Tickets, Workflow Builder, Reports & Analytics, Incident Reports
  - Each card features icon, title, description, and navigation arrow (or "Coming Soon" badge)
  - Consistent brand colors following the Nishka Brand Book

- [x] **Module Access Control System** - Dynamic permission management for HR/COO/SuperAdmin:
  - **Backend APIs**: CRUD for role-based module permissions stored in MongoDB
    - `GET /api/module-permissions` - Fetch all role permissions
    - `PUT /api/module-permissions/{role}` - Update permissions per role
    - `GET /api/my-modules/{employee_id}` - Get user's allowed modules
    - `POST /api/module-permissions/reset/{role}` - Reset to defaults
  - **Settings Page** (`/hr/module-settings.tsx`): 
    - Role tabs (Employee, Manager, Director, HR, HOD, COO, Chairman)
    - Toggle switches for each of 12 modules
    - Save & Reset to Defaults actions
  - **Dashboard Integration**: Modules dynamically filtered based on user's role permissions
  - SuperAdmin always has full access (cannot be modified)

- [x] **Scheme Incentives System** - Complete incentive management for Golden Bonanza & Golden Future schemes:
  - **Two Scheme Types**: Golden Bonanza (amount-based) & Golden Future (weight-based)
  - **Incentive Calculation**: 5% of first installment (if ≥ 100 AED)
  - **Eligibility Conditions**: Minimum 3 installments AND 90 days from invoice date
  - **Negative Incentive**: Early closure results in negative incentive (deducted from future)
  - **Flexible Upload**: Weekly, bi-weekly, or monthly uploads supported
  - **Branch-wise Upload**: Excel template includes store_branch column for branch-level tracking
  - **Carry Forward**: Negative amounts automatically carry forward to next period
  - **Backend APIs**:
    - `GET /api/scheme-incentives` - List all scheme records with calculated status
    - `GET /api/scheme-incentives/dashboard` - HR dashboard with employee summaries
    - `GET /api/scheme-incentives/summary/{employee_id}` - Individual employee summary
    - `GET /api/scheme-incentives/employee-report/{employee_id}` - Detailed report with monthly breakdown
    - `GET /api/scheme-incentives/branch-summary` - Branch-wise summary
    - `POST /api/scheme-incentives/upload` - Excel file upload
    - `GET /api/scheme-incentives/template` - Download Excel template
    - `POST /api/scheme-incentives/payment` - Record payment to employee
  - **Frontend Page** (`/hr/scheme-incentives.tsx`):
    - Dashboard tab: Summary cards (Total Schemes, Gross, Pending, Eligible, Deductions, Balance)
    - Records tab: Individual scheme records with status (Eligible/Pending/Negative)
    - Upload tab: Download template + Upload Excel file
    - Payment Modal: Record payments made to employees
    - **Employee Report Modal**: Shows total enrolled, early closures, monthly breakdown, payment history
  - **Employee Home Page Widget**: Shows personal incentive summary (schemes, earned, pending, balance)

## Score Calculation Settings (March 23, 2026)

### Weighted Average Final Score Calculation - IMPLEMENTED ✅

**Formula**: Final Score = (Self × weight1) + (Reviewer1 × weight2) + (Reviewer2 × weight3)

**Default Weights**:
| Role | Self | Reviewer 1 | Reviewer 2 (Final) |
|------|------|------------|---------------------|
| Employee | 20% | 30% (Manager) | 50% (Director) |
| Manager | 20% | 40% (Director) | 40% (COO) |
| Director | 20% | 40% (COO) | 40% (Chairman) |
| HOD | 20% | 40% (COO) | 40% (Chairman) |

### API Endpoints:
- `GET /api/settings/score-weights` - View current weights
- `PUT /api/settings/score-weights` - Update weights (JSON body with role weights)
- `POST /api/settings/score-weights/reset` - Reset to defaults

### Example: Update Employee Weights
```json
PUT /api/settings/score-weights
{
  "employee": {"self": 0.20, "reviewer_1": 0.30, "reviewer_2": 0.50}
}
```

---

## Score Dashboard & Branch Performance Enhancements (March 23, 2026)

### Form Scores Dashboard (`/hr/score-dashboard.tsx`) - COMPLETELY REBUILT
- **Issue**: Dashboard showed "0/240" scores and "No forms found" - was using wrong API
- **Solution**: Created new backend API `/api/scores/form-submissions/{branch_id}` that returns actual approved form assessments with all reviewer scores
- **New Features**:
  - Filter by Form (optional)
  - Filter by Store (for HR/COO/SuperAdmin)
  - Filter by Month (All, Jan-Dec)
  - Filter by Year (with selector)
  - Shows: Employee Name, Branch, Status Badge, Self Score, Manager Score, Director Score, Final Score, Percentage Progress Bar
  - Ranked leaderboard format

### Branch Performance (`/app/frontend/app/director/scheme-performance.tsx`) - ENHANCED
- **Added Filters**:
  - Branch selector (for COO/Chairman/SuperAdmin/HR)
  - Year selector with +/- navigation
  - Month filter chips (All, Jan-Dec)
  - Custom Date Range toggle with From/To date inputs
- Directors remain locked to their own branch

### Backend API Added
- `GET /api/scores/form-submissions/{branch_id}` - Returns all submitted assessments (approved + pending review) with:
  - Employee details (name, ID, branch, department)
  - Form details (title, ID)
  - All scores: self_score, manager_score, director_score, final_score
  - max_score, percentage
  - Status, submitted_at, approved_at

### Review Form Protections (`/app/frontend/app/review-form.tsx`)
- Added check: If response `status === 'approved'`, blocks access with message "This assessment has already been approved and finalized"
- Added check: If current user has already reviewed, blocks re-review

## Review Form Bug Fixes (March 22, 2026) - ALL VERIFIED ✅

### Bug Fix 1: Custom Choice Options Overflow (FIXED)
- **Issue**: "TEAM WORK" custom options were overflowing off-screen
- **Root Cause**: Custom choice options container lacked proper flex wrapping
- **Solution**: Added `flexDirection: 'column'`, `flexWrap: 'wrap'`, and `flex: 1` to Text components in `/app/frontend/app/review-form.tsx` (lines 461-480)
- **Result**: Options now display in vertical column layout without overflow

### Bug Fix 2: Manager's Comments Not Visible to Director (FIXED)
- **Issue**: Director could not see Manager's comments during review
- **Root Cause**: Manager's Review section needed enhancement to show complete review data
- **Solution**: Enhanced Manager's Review section in `/app/frontend/app/review-form.tsx` (lines 562-590) to display:
  - Reviewer comments with orange left border
  - Reviewer ID (e.g., "Reviewed by: MGR001")
  - Manager's Score (e.g., "Manager's Score: 86.3")
- **Result**: Director can now see full Manager review context

### Bug Fix 3: Incorrect COO Routing When reviewer_3 is Null (FIXED)
- **Issue**: Director's review was incorrectly routing to COO even when `reviewer_3` was null/empty
- **Root Cause**: `getNextStatus()` function hardcoded `pending_coo_review` for all director reviews
- **Solution**: Fixed `getNextStatus()` in `/app/frontend/app/review-form.tsx` (lines 177-220) to:
  - Check `employeeInfo.reviewer_3` field
  - If `reviewer_3` is null → return `'approved'`
  - If `reviewer_3` exists → return `'pending_coo_review'`
- **Backend**: Already correctly handles this logic (lines 4985-4992 in `server.py`)
- **Result**: EMP001 (with reviewer_3=null) now shows "Final Approval" and status becomes "approved" after Director review

### Test Results (iteration_35.json)
- Backend: 7/7 tests passed (100%)
- Frontend: All 3 bug fixes verified working (100%)

## Credentials
- superadmin / test123
- HR001 / test123
- COO001 / test123
- CHAIRMAN001 / test123
- DIR001 / test123
- MGR001 / test123
- EMP001 / test123

## URLs
- App: https://nishka-tickets-dev.preview.emergentagent.com
- Web Portal: https://nishka-tickets-dev.preview.emergentagent.com/api/portal

### Helpdesk Module Enhancements (March 24, 2026)

#### Ticket Categories (9 Departments)
1. **IT & Hardware** - POS, Network, Printers, ERP, Software (14 types)
2. **Store Operations** - Security, Daily operations (7 types)
3. **Maintenance** - AC, Electrical, Furniture, Glass, Shutter, Alarm, Civil Defence (12 types)
4. **Inventory** - Stock, Requirements, Transfer, Tagging (9 types)
5. **HR & Admin** - Leave, Salary, Documents, Training (10 types)
6. **Finance** - VAT, Invoices, Payments, Card swiping (9 types)
7. **Marketing** - Promotions, Standee, Flex, Creative, Events (9 types)
8. **Investment Support** - Agreements, Legal, Documentation (7 types)
9. **General** - Feedback, Suggestions, Other issues (5 types)

#### Features Implemented:
- **Dashboard as default tab** - Shows stats when opening Helpdesk
- **Tab badge counts** - Each tab shows number of open tickets
- **Store auto-selection** - Employees don't need to select store, auto-filled from profile
- **SLA Settings page** (`/admin/sla-settings`) - Configure resolution times and escalation rules

#### SLA Configuration:
- Resolution time per priority (Critical: 2hrs, High: 6hrs, Medium: 24hrs, Low: 48hrs)
- Escalation to Director after X days
- Escalation to COO after Y days
- Store confirmation required before closing
- Notifications on SLA breach and escalation

#### Ticket Workflow:
1. Employee creates ticket
2. Director approves
3. Routes to concerned department (IT, HR, Finance, etc.)
4. Department works on issue
5. Sends back for store confirmation
6. Store confirms "Fixed" → Ticket closed

#### APIs Added:
- `GET /settings/sla` - Get SLA configuration
- `PUT /settings/sla` - Update SLA settings
- `POST /settings/sla/reset` - Reset to defaults
- `GET /tickets/overdue` - Get SLA breached tickets
- `GET /tickets/escalations` - Get tickets needing escalation
- `GET /tickets/tab-counts/{employee_id}` - Get badge counts for tabs

### Notification System (March 24, 2026)

#### Features Implemented:
- **Notification Bell with Badge** - Shows unread count in app header
- **Notification Panel** - Slide-up modal showing all notifications
- **Mark as Read** - Individual or bulk mark all as read
- **Auto-navigation** - Click notification to go to related ticket/form
- **Real-time polling** - Checks for new notifications every 30 seconds

#### Notification Types:
- `sla_breach` - Ticket exceeded resolution time (red warning icon)
- `escalation` - Ticket escalated to department director (orange icon)
- `escalation_coo` - Critical escalation to COO (red alert icon)
- `ticket_update` - Ticket status changed (blue icon)
- `approval_required` - Needs approval (green checkmark icon)

#### Background SLA Check Job:
- API: `POST /notifications/run-sla-check`
- Checks all open tickets against SLA configuration
- Creates notifications for:
  - SLA breaches → notifies assigned person
  - Escalation threshold (X days) → notifies department directors
  - COO threshold (Y days) → notifies COO and Chairman
- Prevents duplicate notifications (1 per ticket per 24 hours)

#### APIs Added:
- `GET /notifications/{employee_id}` - Get notifications
- `POST /notifications` - Create notification
- `PUT /notifications/{notification_id}/read` - Mark as read
- `PUT /notifications/{employee_id}/read-all` - Mark all as read
- `DELETE /notifications/{notification_id}` - Delete notification
- `POST /notifications/run-sla-check` - Run SLA check job
- `GET /notifications/summary/{employee_id}` - Get summary by type

### Store Confirmation Workflow (March 24, 2026)

#### Ticket Lifecycle with Store Confirmation:
1. **Employee creates ticket** → Status: `pending_approval`
2. **Director approves** → Status: `approved` → Routes to department
3. **Department assigns to staff** → Status: `assigned`
4. **Staff works on issue** → Status: `in_progress`
5. **Staff marks resolved** → Status: `pending_confirmation`
   - Notification sent to store employee who raised ticket
6. **Store confirms:**
   - **"Yes, it's fixed"** → Status: `closed` → Notify IT staff
   - **"No, still broken"** → Status: `in_progress` → Reopens for IT → Notify IT staff (urgent)

#### New Ticket Status Added:
- `pending_confirmation` - Awaiting store confirmation (orange badge)

#### APIs Added:
- `POST /tickets/{id}/resolve` - Department marks as resolved (sends for confirmation)
- `POST /tickets/{id}/confirm` - Store confirms issue is fixed → closes ticket
- `POST /tickets/{id}/reject-resolution` - Store says issue not fixed → reopens ticket

### Store Confirmation UI (COMPLETED - March 24, 2026)
- **Confirm Resolution Modal**: Star rating (1-5), optional feedback, "Confirm & Close" button
- **Reject Resolution Modal**: Required reason field, "Reject & Reopen Ticket" button
- **Action Buttons**: "Yes, Issue Fixed" and "No, Still Broken" shown when status=`pending_confirmation` and logged-in user is ticket creator
- **Testing**: 21/21 backend tests passed, all frontend tests passed (iteration_37.json)

### Admin Score Weights UI (COMPLETED - March 24, 2026)
- **Frontend**: Added to `/app/frontend/app/admin/settings.tsx` - Performance Score Weights section with role tabs (Employee/Manager/Director/HOD), progress bars, percentage inputs, save and reset buttons
- **Backend APIs**: `GET/PUT /api/settings/score-weights`, `POST /api/settings/score-weights/reset`
- **Validation**: Weights must sum to 100% before saving; real-time total indicator shows valid/invalid state

### Audit Log & Login Reports - Backend Only (COMPLETED - March 24, 2026)
- **Server-side login tracking**: Every login (success + failed) automatically logged with IP address
- **Screenshot attempt reporting**: `POST /api/audit-log/screenshot-attempt` endpoint
- **Login Report API**: `GET /api/audit-log/login-report?days=30` with per-employee stats
- **Portal Audit Log page**: Summary cards (logins, failures, screenshots, active users), employee login table, screenshot attempts section, full activity log
- **No frontend changes** - all tracking is server-side via the backend

### Pending Tasks:
- **P2: HRMS Expansion** - Attendance and Leave management modules
- **Backlog: Modularize server.py** - Extract 10,800+ line monolith into /app/backend/routes/

### Web Admin Portal Enhancements (COMPLETED - March 24, 2026)
- **Helpdesk / SLA Settings**: SLA priority configuration, escalation toggles, notification settings
- **SOP Management**: Full SOP listing with View/Submit/Delete, assignment matrix
- **Roles & Permissions**: Full CRUD permission matrix for all 8 roles × 16 modules × 5 actions
- **Audit Log**: Activity viewer with GPS coordinates and Google Maps links
- **Score Weights**: Performance score weight sliders per role

### Permissions Bug Fix (COMPLETED - March 24, 2026)
- **Root cause**: `module_permissions` and `rbac_permissions` were disconnected — RBAC changes didn't affect dashboard visibility
- **Fix**: `/api/my-modules/{employee_id}` now checks both `module_permissions` AND `rbac_permissions`. If RBAC removes "view" from a module, it's hidden from dashboard
- **Default fix**: Employee default permissions now correctly hide Form Scores, HR Team, Incentives modules

### Location Enforcement & Audit System (COMPLETED - March 24, 2026)
- **LocationGate component**: Full blocking screen on mobile if GPS is off/denied
- **Audit Log service**: `logAudit()` function sends GPS coordinates with every user action
- **Backend**: `POST /api/audit-log` + `GET /api/audit-log` endpoints for recording and viewing
- **Tracked actions**: Login, ticket creation (more to be added)

### Ticket Submission UX Fix (COMPLETED - March 24, 2026)
- **Replaced `Alert.alert`** with a visible success screen showing "Ticket Created!" with View/Create Another buttons
- Camera code already uses `launchCameraAsync` on mobile (opens camera, not gallery)

#### Escalation Flow (Department-Specific):
- Each ticket category maps to specific department head roles
- SLA Breach → Notifies assigned staff member
- After X days unresolved → Notifies department head (IT Manager, HR Head, etc.)
- After Y days unresolved → Notifies COO and Chairman

#### Department Head Mapping:
- IT & Hardware → IT Manager/Director
- Operations → Operations Manager/HOD
- Maintenance → Maintenance Manager/HOD
- Inventory → Inventory Manager/HOD
- HR & Admin → HR Manager
- Finance → Finance Manager/CFO
- Marketing → Marketing Manager/HOD
- Investment → Investment Manager/HOD
- General → HOD/Manager
