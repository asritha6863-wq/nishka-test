# Career Compass - Test Credentials

## 🔐 Test User Accounts

The following test accounts have been created for testing:

### HR Account
- **Employee ID**: HR001
- **Password**: test123
- **Role**: HR Administrator
- **Access**: Can create users, view all assessments, system-wide reports

### Manager Account
- **Employee ID**: MGR001
- **Password**: test123
- **Role**: Manager
- **Access**: Can review team assessments, approve/reject submissions

### Employee Account
- **Employee ID**: EMP001
- **Password**: test123
- **Role**: Employee
- **Manager**: Sarah Manager (MGR001)
- **Access**: Create and submit monthly assessments, view personal performance

---

## 📱 How to Test the App

### 1. **Login Screen**
   - Open the app
   - Enter one of the employee IDs above
   - Enter password: test123
   - Click Login

### 2. **Employee Flow** (Login as EMP001)
   - View dashboard with performance overview
   - Go to Assessments tab
   - Click + button to create new assessment
   - Fill in scores for:
     - **Quantitative (70 marks total)**:
       - Gold Jewellery Sales (0-15)
       - Studded Jewellery Sales (0-15)
       - Investment Scheme (0-15)
       - Converting Sales (0-15)
       - After Sales Service (0-10)
     - **Qualitative (30 marks total)**:
       - Team Player (0-10)
       - Behavior (0-10)
       - Communication (0-10)
   - Add comments about achievements
   - Click "Submit for Review"
   - AI will generate performance insights

### 3. **Manager Flow** (Login as MGR001)
   - View team dashboard
   - See pending reviews count
   - Go to Team tab
   - Review submitted assessments
   - Add manager feedback
   - Approve or reject assessments

### 4. **HR Flow** (Login as HR001)
   - View organization-wide statistics
   - See total employees, managers, assessments
   - Access HR Panel for user management
   - View all performance data across the company

---

## 🎯 Key Features to Test

✅ **Monthly Performance Tracking**
   - Create assessments for different months
   - Track quantitative sales metrics
   - Evaluate qualitative soft skills

✅ **AI-Powered Insights**
   - Automatic performance analysis using GPT-5.2
   - Promotion/increment recommendations
   - Strengths and improvement areas

✅ **Approval Workflow**
   - Employee submits → Manager reviews → Final approval
   - Comments and feedback at each stage

✅ **Dashboard Analytics**
   - Real-time performance scores
   - Year-over-year comparisons
   - Team performance for managers
   - Organization metrics for HR

✅ **Annual Reports**
   - Yearly performance summaries
   - Average score calculations
   - Performance grade assignments

---

## 🏆 Performance Grading

- **Excellent**: 85+ points
- **Good**: 70-84 points
- **Average**: 50-69 points
- **Needs Improvement**: Below 50 points

---

## 🌐 Access URLs

- **Web Preview**: Check your Expo console for the web URL
- **Mobile**: Scan QR code with Expo Go app
- **Backend API**: https://performance-tracker-34.preview.emergentagent.com/api

---

## 💡 Testing Tips

1. Create assessments for multiple months to see trends
2. Test the complete workflow: Draft → Submit → Review → Approve
3. Check AI insights generation (may take a few seconds)
4. Try creating duplicate assessments (should be rejected)
5. Test logout and login with different roles
6. View dashboards with different user types

---

## 🎨 App Theme

The app uses a premium jewelry retail theme:
- Primary Color: Gold (#D4AF37)
- Background: Dark Navy (#1a1a2e)
- Accent: Deep Blue (#16213e)

Designed for UAE jewelry retail environment with professional aesthetics.
