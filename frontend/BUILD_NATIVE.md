# Building the Native App (hardware screenshot blocking)

Screenshots can only be truly blocked in a **native** build. The code is already
wired (`expo-screen-capture`: Android FLAG_SECURE blocks screenshots + screen
recording; iOS detects screenshots and logs them). Emergent does not build
native apps — run the build yourself with a free Expo account.

## One-time setup
```bash
npm install -g eas-cli
cd /app/frontend        # or your local copy of the frontend
eas login               # create/sign in to your Expo account
eas build:configure     # already configured here via eas.json — just confirm
```
`eas.json` already has three profiles:
- **development** – dev client APK, points at the preview backend
- **preview** – installable **APK**, points at the production backend (`EXPO_PUBLIC_BACKEND_URL`)
- **production** – Play Store **AAB** / App Store build

> Update the `EXPO_PUBLIC_BACKEND_URL` in `eas.json` if your production API URL changes.

## Build an installable Android APK (hand to staff directly)
```bash
eas build --profile preview --platform android
```
When it finishes, EAS gives you a download link to the **APK**. Share that link
with staff; they install it directly (enable "Install unknown apps"). Screenshots
and screen recording are **blocked at the OS level** in this build.

## Build for the stores
```bash
eas build --profile production --platform android   # AAB for Google Play
eas build --profile production --platform ios       # needs an Apple Developer account
```
Then submit: `eas submit --profile production --platform android|ios`
(fill in the `submit` section of `eas.json` first).

## Verify blocking after install
- **Android:** try a screenshot inside the app → the system shows "Can't take
  screenshot due to security policy". The app also hides its preview in the app
  switcher.
- **iOS:** screenshots aren't blockable by the OS, but each one is detected and
  logged to the Security Log as `native-screenshot`.
