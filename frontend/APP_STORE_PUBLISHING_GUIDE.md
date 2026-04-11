# Nishka One - App Store Publishing Guide

## 📱 App Information

**App Name:** Nishka One  
**Tagline:** All-in-One Business Operations  
**Bundle ID (iOS):** `com.nishka.one`  
**Package (Android):** `com.nishka.one`

### What is Nishka One?
A comprehensive business operations platform for Nishka Jewellery covering:
- 📊 Sales Targets & Incentives
- 📈 Performance Reviews  
- 💰 Fund Requests
- 🏖️ Leave Management
- 📋 Task Management
- 📑 Reporting & Analytics

---

## 📱 Configuration Files Created

### 1. app.json (Updated)
- **App Name**: Nishka One
- **iOS Bundle ID**: `com.nishka.one`
- **Android Package**: `com.nishka.one`
- **Scheme**: `nishka-one`

### 2. eas.json (Created)
Three build profiles configured:
- **development**: For testing on simulators/devices
- **preview**: For internal distribution (TestFlight/Internal Testing)
- **production**: For App Store/Play Store submission

### 3. App Assets (Generated)
- **icon.png** - Gold "N1" elegant app icon (1024x1024)
- **adaptive-icon.png** - Android adaptive icon
- **splash-image.png** - Pink gradient with Nishka One branding

---

## 🚀 Step-by-Step Publishing Guide

### Prerequisites

1. **Install EAS CLI** (on your local machine):
   ```bash
   npm install -g eas-cli
   ```

2. **Create Expo Account** (if you don't have one):
   - Go to https://expo.dev
   - Sign up for a free account

3. **Create Developer Accounts**:
   - **Apple**: https://developer.apple.com ($99/year)
   - **Google**: https://play.google.com/console ($25 one-time)

---

## 📲 Building for iOS (App Store)

### Step 1: Login to EAS
```bash
cd frontend
eas login
```

### Step 2: Configure Project (First time only)
```bash
eas build:configure
```
This will update app.json with your Expo project ID.

### Step 3: Build for App Store
```bash
eas build --platform ios --profile production
```
- EAS will handle certificates and provisioning profiles
- Build takes ~15-30 minutes
- You'll get a download link for the .ipa file

### Step 4: Submit to App Store
```bash
eas submit --platform ios --profile production
```

**Before submitting, update eas.json with your Apple credentials:**
```json
"ios": {
  "appleId": "your-apple-id@email.com",
  "ascAppId": "your-app-store-connect-app-id",
  "appleTeamId": "YOUR_TEAM_ID"
}
```

---

## 🤖 Building for Android (Play Store)

### Step 1: Build for Play Store
```bash
eas build --platform android --profile production
```
- Generates an .aab (Android App Bundle) file
- Build takes ~10-20 minutes

### Step 2: Create Google Service Account
1. Go to Google Play Console → Setup → API Access
2. Create a service account with "Release Manager" permissions
3. Download the JSON key file
4. Save it as `google-service-account.json` in the frontend folder

### Step 3: Submit to Play Store
```bash
eas submit --platform android --profile production
```

---

## 📋 App Store Listing Requirements

### Apple App Store
- [ ] App Icon (1024x1024 PNG, no alpha)
- [ ] Screenshots (6.5" iPhone, 5.5" iPhone, iPad Pro)
- [ ] App Description (up to 4000 characters)
- [ ] Keywords (up to 100 characters)
- [ ] Privacy Policy URL
- [ ] Support URL
- [ ] Category: Business

### Google Play Store
- [ ] App Icon (512x512 PNG)
- [ ] Feature Graphic (1024x500 PNG)
- [ ] Screenshots (phone, 7" tablet, 10" tablet)
- [ ] Short Description (80 characters)
- [ ] Full Description (4000 characters)
- [ ] Privacy Policy URL
- [ ] Category: Business

---

## 🎨 App Assets to Create

### Icon Specifications
Save to `frontend/assets/images/`:

| File | Size | Purpose |
|------|------|---------|
| `icon.png` | 1024x1024 | Main app icon |
| `adaptive-icon.png` | 1024x1024 | Android adaptive icon |
| `splash-image.png` | 1284x2778 | Splash screen |
| `favicon.png` | 48x48 | Web favicon |

---

## 🔧 Environment Configuration

Your production backend URL is already configured:
```
EXPO_PUBLIC_BACKEND_URL=https://retail-analytics-hub-18.preview.emergentagent.com
```

**Important**: Once you deploy the backend to production, update this URL in:
1. `frontend/.env`
2. `frontend/eas.json` (all profiles)
3. `frontend/app.json` (extra section)

---

## 📝 Recommended App Description

**Short Description (80 chars):**
```
Nishka One - All-in-One Business Operations for Nishka Jewellery
```

**Full Description:**
```
Nishka One is your complete business operations platform - everything you need in one powerful app.

🎯 SALES & TARGETS
• Set and track sales targets by store
• Monitor daily, weekly, monthly performance
• Real-time sales dashboards

💰 INCENTIVES & REWARDS
• Track incentive programs
• View earnings and bonuses
• Performance-based rewards

📊 PERFORMANCE REVIEWS
• Multi-level review workflow (Employee → Manager → Director → COO)
• Quantitative and qualitative assessments
• 360-degree feedback system

📋 TASK MANAGEMENT
• Assign and track tasks
• Set priorities and deadlines
• Team collaboration

🏖️ LEAVE & ATTENDANCE
• Request time off
• Track leave balances
• Attendance monitoring

💵 FUND REQUESTS
• Submit expense requests
• Approval workflows
• Track request status

📈 REPORTS & ANALYTICS
• Store rankings and comparisons
• Employee performance scores
• Annual and quarterly summaries

Built exclusively for Nishka Jewellery UAE.
```

---

## ⚠️ Important Notes

1. **Test Before Production**: Always test with `preview` profile first
2. **Version Numbers**: Increment version in app.json before each release
3. **Backend URL**: Ensure your production backend is deployed and stable
4. **Privacy Policy**: Create a privacy policy page (required by both stores)

---

## 🆘 Troubleshooting

### Build Fails
```bash
eas build --platform [ios/android] --clear-cache
```

### Credentials Issues
```bash
eas credentials
```

### Check Build Status
```bash
eas build:list
```

---

## 📞 Support

For Expo/EAS issues: https://docs.expo.dev
For App Store issues: https://developer.apple.com/support
For Play Store issues: https://support.google.com/googleplay/android-developer
