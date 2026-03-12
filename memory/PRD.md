# Nishka Jewellery - Performance Management System PRD

## Original Problem Statement
Multi-level employee performance management system for Nishka Jewellery (UAE). COO Javeed requires comprehensive assessment workflow with role-based access.

## Architecture
- **Mobile App**: Expo React Native Web (port 3000)
- **Backend**: FastAPI (port 8001)
- **Database**: MongoDB (test_database)
- **Web Portal**: HTML served at /api/portal

## What's Been Implemented

### Core System
- [x] Role-based login (employee, manager, director, hr, coo, chairman, hod, superadmin)
- [x] Super Admin profile with full access
- [x] All Ionicons replaced with emojis (24 files)
- [x] Light pink/white Nishka theme across entire app
- [x] Department management (create, edit, deactivate)
- [x] Branch management
- [x] User management (CRUD)

### Form Builder (HR)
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
- [x] Dashboard with stats
- [x] Data Upload (Targets, Sales, Attendance, Incentive Excel)
- [x] Reports & Download (Submission tracking, Consolidated report, Excel data)
- [x] Form Management with Download & Delete per form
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

## Fixed Issues (December 2025)
1. ✅ **Custom Options Feature** - Fixed missing CustomOption interface and custom_options field in edit-form.tsx Question interface. Now correctly loads and displays custom options when editing forms.
2. ✅ **Edit Form Missing Features** - Added weightage summary badges (Quant/Qual/Questions) to Edit Form to match Create Form
3. ✅ **Answer Type Buttons Overflow** - Added flexWrap to typeButtons style so buttons wrap on mobile screens
4. ✅ **Weightage Validation** - Added validation to prevent saving forms when Quantitative + Qualitative ≠ 100%
5. ✅ **Back Button Consistency** - Updated back button styling across 20+ pages for better visibility

## Known Issues / Pending
1. Mobile Excel download button broken (uses window.open instead of Linking.openURL)
2. Department edit/deactivate confirmation fails on web (Alert.alert doesn't work)
3. Score calculation at all levels needs end-to-end verification
4. After COO approves, HR should see completed report

## Credentials
- superadmin / test123
- HR001 / test123
- COO001 / test123
- CHAIRMAN001 / test123
- DIR001 / test123
- MGR001 / test123
- EMP001 / test123

## URLs
- App: https://employee-review-hub-1.preview.emergentagent.com
- Web Portal: https://employee-review-hub-1.preview.emergentagent.com/api/portal
