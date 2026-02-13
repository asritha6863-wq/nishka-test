# Nishka Jewellery - Employee Performance Management System

## Original Problem Statement
Build a comprehensive, multi-level employee performance management system for Nishka Jewellery with the following requirements:

1. **Graphical Dashboards (Role-Based):** Dashboards for Employee, Store Director, COO/HOD/Chairman showing relevant sales data, broken down by product category. HR requires a dedicated non-sales dashboard.
2. **User Management:** HR can upload profile pictures, manage users (view, search, filter, edit)
3. **Assessment Workflow:** Multi-level review chain for form submissions
4. **Additional Metrics:** HR can manually enter non-ERP metrics like Google Reviews, Leads, etc.
5. **Permissions & Usability:** Role-based navigation, reliable logout

---

## What's Been Implemented

### Session: Feb 12, 2026 (Current)

**P0 - Score Dashboard Build & HR Dashboard Fix (COMPLETED)**

1. **Score Dashboard (COMPLETED)**
   - Full-featured Score Dashboard at `/hr/score-dashboard.tsx`
   - Features:
     - Form selector showing all published assessment forms
     - Store/Branch selector (HR/COO see all, Directors see own branch only)
     - Month and Year selectors with navigation
     - Employee leaderboard with:
       - Color-coded rank badges (Gold/Silver/Bronze for top 3)
       - Progress bars with performance-based colors (green ≥100%, yellow ≥60%, red <40%)
       - Score display (Score: X.X / Y.Y)
       - Status indicators: "No targets assigned" or "Pending submission"
     - Legend showing status dot meanings
   - Backend scoring formula: `Score = (Achievement / Target) * Weightage`, capped at 120%

2. **HR Dashboard Stats Fix (COMPLETED)**
   - Fixed `/api/dashboard/hr` endpoint response structure
   - Changed from flat structure to nested structure:
     ```json
     {
       "employee_stats": { "total": 40, "by_role": {...} },
       "organization": { "branches": 8, "departments": 12 },
       "assessment_stats": { "total_forms": 16, "published_forms": 11, ... }
     }
     ```
   - Updated both HR Dashboard (Home tab) and HR Control Panel to use new structure
   - Fixed Metro cache issue causing stale code to be served

3. **Employee Assessment Form UI Fix (COMPLETED - Feb 12, 2026)**
   - **Bug**: Question text was invisible (white text on light background)
   - **Root Cause**: `fill-form.tsx` was using `Colors.white` for text on a light pink theme
   - **Fix**: Changed all white text colors to `Colors.textPrimary` for proper visibility:
     - `questionText` style
     - `headerTitle` style  
     - `infoText` style
     - `textInput` style
     - `sectionTitle` style
     - `commentsInput` style
     - Back button icon color
   - **Verified**: Questions now display correctly (e.g., "Sales Target Achievement", "Customer Service Quality")
   - **Submission working**: API `POST /api/responses` successfully creates responses

4. **Testing Results:**
   - Backend: 100% (14/14 tests passed)
   - Frontend: All pages load correctly with expected data
   - Form submission: Working via API

**P0 - Light Theme Implementation (COMPLETED)**
- Converted entire app from dark theme to light theme
- Updated `/app/frontend/constants/Colors.ts` with new color palette:
  - Background: Light pink (#FDF5F7)
  - Cards: Pure white (#FFFFFF)
  - Text: Dark colors for readability
  - Primary accent: Rose (#C04365)
- Updated all dashboard styles in `/app/frontend/app/(tabs)/index.tsx`
- Updated login page `/app/frontend/app/login.tsx`
- Updated tab bar styling

**P0 - Branding Updates (COMPLETED)**
- Replaced diamond icon with "N" logo (company initial)
- Changed "Career Compass" to "360°" on login page
- Pink circular logo container with white "N"

**P0 - Notification Bell Feature (COMPLETED)**
- Added notification bell icon in dashboard header (next to COO badge)
- Shows unread notification count badge
- Backend endpoints:
  - `GET /api/notifications/{employee_id}` - Get notifications
  - `POST /api/notifications/{notification_id}/read` - Mark as read
  - `POST /api/notifications/{employee_id}/read-all` - Mark all as read
  - `DELETE /api/notifications/{notification_id}` - Delete notification
- Notification triggers:
  - Form published → Employees notified
  - Form approved/rejected → HR notified
  - Form pending approval → COO notified
- Created `/app/frontend/app/notifications.tsx` page

**P0 - Official UAE Dirham Symbol Integration (COMPLETED)**
- Created reusable `DirhamSymbol` component at `/app/frontend/components/DirhamSymbol.tsx`
- SVG asset at `/app/frontend/assets/svg/Dirham_Currency_Symbol_-_Black.svg`
- Integrated across entire dashboard (`/app/frontend/app/(tabs)/index.tsx`):
  - Employee Dashboard: Total Sales, Target, Incentive, Category breakdown
  - Director Dashboard: Store Sales, Target, Employee breakdown
  - COO/HOD/Chairman Dashboard: Total Retail Sales, Incentives, Store breakdown, Category breakdown
- Created `CurrencyValue` helper component for consistent currency display
- All text-based "د.إ" symbols replaced with official SVG logo
- **Per user request: Symbol color hardcoded to BLACK (#000000) - no dynamic coloring**
- Removed all `color` props from `DirhamSymbol` component calls (3 instances in chart notes fixed)
- **Testing: 100% pass rate - All Dirham symbols now display in black**

**P0 - HR Additional Metrics UI (COMPLETED)**
- Created new page `/app/frontend/app/hr/metrics.tsx`
- Features:
  - 5 metric types: Google Review, Leads Generated, Customer Feedback, Training Hours, Attendance
  - Modal-based form for adding metrics with employee selection
  - Recent Entries list showing all recorded metrics
  - Floating Action Button (FAB) for quick access
  - Added "Add Metrics" button to HR Quick Actions on dashboard
- Backend endpoints already existed: `POST /api/metrics`, `GET /api/metrics`, `GET /api/metrics/summary/{employee_id}`
- Testing: All 14 backend tests passed (100%)

**P1 - Form Publishing Verification (VERIFIED WORKING)**
- Form publishing flow tested at `/hr/publish-form`
- Features working:
  - Department selection (required before selecting employees)
  - Employee list filtering by department
  - Select All / Deselect All functionality
  - Summary card showing selected count and date range
  - Publish button with confirmation dialog
- Backend `POST /api/forms/{form_id}/publish` working correctly

**Form Creation Bug Fix (COMPLETED)**
- Fixed form creation UX issues in `/app/frontend/app/hr/create-form.tsx`
- Removed blocking `window.alert` that was causing confusion
- Added inline success/error banners with visual feedback
- Added visible loading spinner during form creation
- Auto-redirects to forms list after successful creation
- Backend API confirmed fast (< 1 second response time)
- Multiple test forms verified as saved in database

**COO Form Approval Workflow (COMPLETED)**
- Implemented full approval workflow: draft → pending_approval → approved → published
- New backend endpoints:
  - `POST /api/forms/{form_id}/submit-for-approval` - HR submits form for COO review
  - `GET /api/forms/pending-approval` - Get forms pending COO approval
  - `POST /api/forms/{form_id}/approval` - COO approves/rejects form
  - `POST /api/forms/{form_id}/recall` - COO recalls published form (deletes all submissions)
  - `POST /api/forms/{form_id}/resubmit` - HR resubmits rejected/recalled form
- New frontend pages:
  - `/app/frontend/app/coo/form-approvals.tsx` - COO approval dashboard
  - Updated `/app/frontend/app/hr/forms.tsx` - Shows approval status and appropriate actions
- COO Dashboard shows "Form Approvals" card for quick access
- Form statuses: draft, pending_approval, approved, rejected, published, recalled

### Previous Sessions (Reference)
- Profile Picture feature (upload during user creation/editing)
- Manage Users page (`/hr/users.tsx`)
- Logout bug fix (robust flag-based system using AsyncStorage)
- HR-specific non-sales dashboard
- Sales by Category breakdown on all dashboards
- Department management

### Session: Feb 12, 2026 (Current Fork)

**P0 - Assessment Scoring & Target Distribution (COMPLETED)**

**HR Panel Light Theme Fix (COMPLETED - Feb 12, 2026)**
- Rewrote `/app/frontend/app/(tabs)/hr.tsx` with full light theme using Colors.ts
- Fixed stat cards showing 0 (was due to stale Metro cache with old BACKEND_URL)
- Added `contentContainerStyle={{ paddingBottom: 100 }}` for scroll past tab bar
- Fixed `useFocusEffect` import error (was importing from `@react-navigation/native` instead of using `useEffect` with user dependency)
- Added Score Dashboard action card to HR Panel

**Score Dashboard (COMPLETED - Feb 12, 2026)**
- Created `/app/frontend/app/hr/score-dashboard.tsx` - Visual leaderboard with:
  - Form selector, branch selector (HR/COO), month/year pickers
  - Employee rankings with color-coded rank badges (gold/silver/bronze)
  - Progress bars with performance-based colors
  - Status indicators (targets set / response submitted)
  - Legend for status dots
  - Auto-selects Director's branch when accessed by Director
- Added route in `_layout.tsx`
- Added Score Dashboard button for Directors in Assessments tab
- **Backend** (`/app/backend/server.py`):
  - New models: `StoreTarget`, `StoreTargetCreate`, `StoreTargetBulkCreate`, `EmployeeTarget`, `EmployeeTargetAssign`, `ScoreResult`
  - Store Target APIs:
    - `POST /api/store-targets` - HR sets target for a store/branch/question
    - `POST /api/store-targets/bulk` - HR bulk creates/updates store targets
    - `GET /api/store-targets/form/{form_id}` - Get all targets for a form
    - `GET /api/store-targets/branch/{branch_id}` - Get targets for a branch
    - `DELETE /api/store-targets/{store_target_id}` - Delete target + distributions
  - Employee Target Distribution APIs:
    - `POST /api/employee-targets/distribute` - Director distributes to employees
    - `GET /api/employee-targets/branch/{branch_id}` - Get branch distributions
    - `GET /api/employee-targets/employee/{employee_id}` - Get individual targets
    - `GET /api/store-targets/{id}/distribution-summary` - Summary with remaining
  - Score Calculation APIs:
    - `POST /api/scores/calculate` - Calculate `(Achievement / Target) * Weightage` (capped at 120%)
    - `GET /api/scores/store-summary/{branch_id}` - All employees' scores in a store
- **Frontend**:
  - New API functions: `storeTargetAPI`, `employeeTargetAPI`, `scoresAPI` in `/app/frontend/services/api.ts`
  - New HR page: `/app/frontend/app/hr/store-targets.tsx` - Set store-level targets per form/month/branch
  - New Director page: `/app/frontend/app/director/distribute-targets.tsx` - Distribute targets to team with even-split
  - Added "Store Targets" card to HR Panel (`hr.tsx`)
  - Added "Distribute Targets" action to Director view in Assessments tab
  - Updated `_layout.tsx` with new routes
- **Scoring Logic**: `Score = (Achievement / Target) * Weightage`, achievement capped at 120%
- **Target Flow**: HR sets store total → Director splits to employees → Score auto-calculated
- **Testing**: 100% pass rate (18/18 backend, all frontend pages verified)

---

## Architecture

```
/app
├── backend/
│   ├── server.py             # FastAPI: All endpoints, models, logic
│   ├── tests/                # pytest test files
│   ├── requirements.txt
│   └── .env                  # MONGO_URL, DB_NAME, EMERGENT_LLM_KEY
└── frontend/
    ├── app/
    │   ├── (tabs)/
    │   │   ├── _layout.tsx   # Role-based tab navigation
    │   │   ├── index.tsx     # Main dashboard (role-specific)
    │   │   ├── assessments.tsx  # + Director distribute targets button
    │   │   ├── hr.tsx        # HR Control Panel + Store Targets link
    │   │   ├── team.tsx
    │   │   └── profile.tsx
    │   ├── hr/
    │   │   ├── store-targets.tsx  # NEW: HR sets store-level targets
    │   │   ├── metrics.tsx
    │   │   ├── users.tsx
    │   │   ├── create-user.tsx
    │   │   ├── forms.tsx
    │   │   ├── publish-form.tsx
    │   │   └── departments.tsx
    │   ├── director/
    │   │   └── distribute-targets.tsx  # NEW: Director distributes to team
    │   ├── coo/
    │   │   └── form-approvals.tsx
    │   ├── _layout.tsx       # Root layout with all routes
    │   └── login.tsx
    ├── services/api.ts       # API client + storeTargetAPI, employeeTargetAPI, scoresAPI
    ├── store/authStore.ts    # Zustand auth store
    └── .env                  # EXPO_PUBLIC_BACKEND_URL
```

---

## Key APIs

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/login` | POST | User authentication |
| `/api/users` | GET/POST | List/create users |
| `/api/users/{employee_id}` | GET/PUT/DELETE | User CRUD |
| `/api/forms` | GET/POST | List/create forms |
| `/api/forms/{form_id}/publish` | POST | Publish form to employees |
| `/api/metrics` | GET/POST | List/add additional metrics |
| `/api/metrics/summary/{employee_id}` | GET | Employee metrics summary |
| `/api/dashboard/hr` | GET | HR dashboard stats |
| `/api/sales/by-category` | GET | Sales breakdown by category |
| `/api/departments` | GET/POST | Department management |
| `/api/store-targets` | POST | HR sets store-level target |
| `/api/store-targets/bulk` | POST | HR bulk creates store targets |
| `/api/store-targets/form/{form_id}` | GET | Get store targets for a form |
| `/api/store-targets/branch/{branch_id}` | GET | Get store targets for a branch |
| `/api/store-targets/{id}/distribution-summary` | GET | Distribution summary |
| `/api/employee-targets/distribute` | POST | Director distributes targets |
| `/api/employee-targets/employee/{id}` | GET | Get individual employee targets |
| `/api/scores/calculate` | POST | Calculate employee scores |
| `/api/scores/store-summary/{branch_id}` | GET | Store-wide score summary |

---

## Test Credentials
- HR: `HR001 / test123`
- Employee: `EMP001 / test123`
- Director: `DIR001 / test123`
- COO: `COO001 / test123`
- Chairman: `CHAIRMAN001 / test123`

---

## Prioritized Backlog

### P0 (Critical)
- [x] HR Additional Metrics UI
- [x] Assessment Scoring & Target Distribution (Feb 12, 2026)
- [x] HR Edit Recalled Forms Bug Fix (Feb 12, 2026) - HR can now edit + resubmit recalled forms
- [x] Manager Review Status Not Updating (Dec 2025) - Fixed backend to check reviews collection
- [x] Frontend Caching Issues (Dec 2025) - Added cache-busting to all API requests
- [x] Super Admin Profile Created (Dec 2025) - `SUPERADMIN001` with full admin access
- [x] Dashboard Icon Fix (Feb 13, 2026) - Replaced all broken Ionicons with emojis across dashboard
- [x] Quantitative/Qualitative Weightage System (Feb 13, 2026) - Form-level weightage split + per-question category + auto marks + tally validation

### P1 (High)
- [x] Form Pages Light Theme (Feb 12, 2026) - Updated forms list, create-form, edit-form pages
- [x] Logout Button Removed from Dashboard (Dec 2025) - Logout only accessible from Profile page
- [x] Notification Icon Redesign (Feb 13, 2026) - Changed to bell emoji with circular styling
- [x] Edit Form Parity with Create Form (Feb 13, 2026) - Same weightage, category, auto-marks, bottom add button
- [ ] Enhanced Form Builder UI - Allow HR to dynamically create assessment forms with critical questions
- [ ] Side-by-Side Review UI - Show employee self-rating alongside reviewer rating
- [ ] Admin Portal Reports Page - Currently placeholder, needs implementation
- [ ] Admin Portal Settings Page - Needs more robust functionality

### P2 (Medium)
- [ ] Excel Export functionality for HR
- [ ] Complete pending review workflows
- [ ] Quarterly Qualitative Reviews
- [ ] Email Integration (requirements gathering needed)

### P3 (Future/Backlog)
- [ ] Incident Reporting System
- [ ] Annual Summary reports
- [ ] WhatsApp notifications (requires API keys from user)
- [ ] Role-specific progress tracking dashboards
- [ ] Company logo as watermark on every page

---

## Recent Changes (Dec 2025)

### Super Admin Profile Created (Dec 2025)
- **Credentials**: `SUPERADMIN001` / `admin123`
- **Role**: `superadmin` - Has access to everything HR has plus more
- **Access includes**:
  - Full Admin Portal access (User Management, Form Management, Settings, Reports)
  - HR Panel tab in navigation
  - Team tab for viewing all employees
  - Database Actions (Clear All Forms & Responses)
- **Admin Portal Access Restricted**: Only Super Admin can access Admin Portal (removed from HR, COO, Chairman)

### Tab Bar Icons Fixed (Dec 2025)
- **Problem**: Ionicons fonts not loading on web, showing as squares
- **Solution**: Replaced Ionicons with emoji icons for better web compatibility
- **Tab Icons**: 🏠 Home, 📋 Assessments, 👥 Team, ⚙️ HR Panel, 👤 Profile

### Logout Button Removed from Dashboard Header (Dec 2025)
- **Problem**: User requested to remove the logout symbol from the top corner of all pages
- **Solution**: Removed the logout button from the dashboard header (index.tsx)
- **Logout Location**: Now only accessible from the Profile tab
- **Files Changed**: `/app/frontend/app/(tabs)/index.tsx`

### P0 Bug Fix: Manager Review Status Not Updating After Submission (FIXED - Dec 2025)
- **Problem**: After a manager (MGR001) submits a review for an employee's form, the form's status on the manager's portal did not update - form still showed in "Pending Review" list
- **Root Cause**: Backend was checking `responses` collection for `responder_role: "manager"` but manager reviews are stored in `reviews` collection. Also, status filter was too broad.
- **Solution**: 
  1. Changed backend to check `reviews` collection for manager's review record
  2. Filter employee response status to only `["submitted", "pending_manager_review"]`
- **Files Changed**:
  - `/app/backend/server.py` - Lines 1821-1867: Fixed manager pending reviews query
- **Result**: After manager submits review, form immediately disappears from their pending list
- **Testing**: 16/16 backend tests passed, UI verified

### P0 Bug Fix: Frontend Caching Issues (FIXED - Dec 2025)
- **Problem**: Recurring issue where frontend served stale data after backend changes
- **Root Cause**: No cache-control mechanism on API calls
- **Solution**: 
  1. Added `Cache-Control: no-cache, no-store, must-revalidate` headers to axios instance
  2. Added request interceptor to append `_t=Date.now()` parameter to all GET requests
- **Files Changed**:
  - `/app/frontend/services/api.ts` - Lines 6-26: Cache-busting implementation
- **Result**: API responses are always fresh, no more stale data issues

---

## Recent Changes (Feb 12, 2026)

### P0 Bug Fix: Manager Review Form - Text Not Visible & Data Not Loading (FIXED - Feb 12, 2026)
- **Problem**: Manager couldn't review employee submissions - text invisible (white on light), questions not loading, employee answers showing "-"
- **Root Causes**:
  1. Review form styles used `Colors.white` for text on the new light theme background
  2. Navigation to review form passed wrong parameter (missing `response_id` from pending reviews API)
  3. `getEmployeeAnswer()` function looked for `.value` but data had `.answer` key
- **Solutions**:
  1. Changed all text colors from `Colors.white` to `Colors.textPrimary` 
  2. Fixed backend `/api/responses/pending/{employee_id}` to include `response_id` and `employee_response` data
  3. Updated `assessments.tsx` navigation to pass correct `employeeResponseId`
  4. Fixed `getEmployeeAnswer()` to check both `.value` and `.answer` keys
- **Files Changed**:
  - `/app/frontend/app/review-form.tsx` - Light theme styles, message banners, data loading fixes
  - `/app/frontend/app/(tabs)/assessments.tsx` - Fixed navigation params for review flow
  - `/app/backend/server.py` - Added response_id and employee_response to pending reviews API
- **Result**: Manager can now see:
  - Employee's name and info
  - Side-by-side comparison: Employee's rating vs Manager's rating input
  - Employee's text answers
  - Score comparison at bottom
  - Submit Review button works

### P0 Bug Fix: Employee Form Submission Not Working on Mobile Web (FIXED - Feb 12, 2026)
- **Problem**: Employee clicking "Submit for Review" button did nothing on mobile web preview
- **Root Cause**: `Alert.alert()` was blocking execution on mobile web browsers
- **Solution**: Replaced Alert.alert with inline banner messages that work across platforms
- **Files Changed**:
  - `/app/frontend/app/fill-form.tsx` - Added message banner state, removed Alert imports, added showMessage helper
- **Testing**: Verified working - shows green success banner and redirects after submit

### P0 Bug Fix: HR Forms List Not Refreshing After Publish (FIXED)
- **Problem**: After publishing a form, HR had to manually navigate away and back to see status change
- **Root Cause**: `useFocusEffect` was imported from `@react-navigation/native` which doesn't work with expo-router
- **Solution**: 
  1. Changed import to use `useFocusEffect` from `expo-router`
  2. Changed `router.back()` to `router.replace('/hr/forms')` in publish-form.tsx for reliable navigation
- **Files Changed**:
  - `/app/frontend/app/hr/forms.tsx` - Fixed useFocusEffect import, added useEffect for initial load
  - `/app/frontend/app/hr/publish-form.tsx` - Changed navigation to router.replace
- **Testing**: Verified working - forms list auto-refreshes with correct status after publish

### P0 Bug Fix: HR Cannot Edit Recalled Forms
- **Problem**: When COO recalled a form, HR could only see "Resubmit" button, not edit
- **Solution**: Added "Edit" button alongside "Resubmit" for recalled/rejected forms
- **Files Changed**:
  - `/app/frontend/app/hr/forms.tsx` - Added Edit button + light theme
  - `/app/frontend/app/hr/edit-form.tsx` - NEW page for editing existing forms
  - `/app/frontend/app/hr/create-form.tsx` - Updated to light theme
  - `/app/frontend/app/_layout.tsx` - Added hr/edit-form route

### P1 UI Fix: Form Pages Use Old Dark Theme
- **Problem**: Create/Edit form pages used old dark blue theme
- **Solution**: Updated all form-related pages to use light pink/white theme from Colors.ts
- **Pages Updated**: forms.tsx, create-form.tsx, edit-form.tsx

---

### Icon Rendering Fix (Feb 13, 2026)
- **Problem**: All `@expo/vector-icons/Ionicons` were rendering as empty squares on web
- **Solution**: Replaced ALL Ionicons with Unicode emojis across the entire app
- **Files Changed**:
  - `/app/frontend/app/(tabs)/index.tsx` - Dashboard stat cards, notification bell, quick actions, earnings, COO approval
  - `/app/frontend/app/(tabs)/_layout.tsx` - Tab bar (done in previous session)
  - `/app/frontend/app/(tabs)/hr.tsx` - HR Panel stat cards and quick action cards
  - `/app/frontend/app/hr/create-form.tsx` - Back arrow, add question, delete question, checkbox
  - `/app/frontend/app/hr/edit-form.tsx` - Same fixes as create-form
  - `/app/frontend/app/login.tsx` - Login fields
- **Testing**: 100% pass rate - all emojis render correctly on web

### Quantitative/Qualitative Weightage Feature (Feb 13, 2026)
- **Feature**: HR can set weightage split between measurable and non-measurable aspects
- **Form Level**: Two fields - Quantitative Weightage % and Qualitative Weightage % (default 70/30, auto-adjusts to total 100%)
- **Question Level**: Each question tagged as "Quantitative (Measurable)" or "Qualitative (Non-measurable)"
- **Auto-Calculated Marks**: HR only enters Weightage % per question. Max marks = (weightage/100) * category_total
  - Example: Quantitative=80%, Question weightage=20% → max_marks = 16 marks
  - If employee achieves 80% target → 80% of 16 = 12.8 marks. Capped at 100% = 16 marks max.
- **Add Question Button**: Moved to BOTTOM after all questions (not at top)
- **Delete Question Button**: Visible when 2+ questions exist
- **Mandatory Checkbox**: Custom checkbox that toggles properly (replaced broken Ionicons)
- **Backend**: Added `quantitative_weightage`, `qualitative_weightage` to Form/FormCreate/FormUpdate models, `question_category` to Question model
- **Frontend**: Rewritten create-form.tsx with Aspect Weightage section, Question Category selector, auto-calculated marks display
- **Testing**: Backend 6/6 tests passed, Frontend UI verified

---

## Known Issues
- Expo Go QR code fails (ERR_NGROK_32OO) - external ngrok issue, use preview URL instead
- Metro cache occasionally serves stale code - clear with: `rm -rf /app/frontend/.metro-cache /tmp/metro-*`

---

## Tech Stack
- **Backend:** FastAPI, Motor (async MongoDB), Pydantic, bcrypt
- **Frontend:** Expo (React Native), Expo Router, TypeScript, Zustand
- **Database:** MongoDB
- **Image Handling:** expo-image-picker, base64 encoding
- **Charts:** react-native-gifted-charts
