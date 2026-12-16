/** Screenshot protection and the on-screen watermark are OFF unless the server says so (SCREENSHOT_PROTECTION=1 on the backend).
 *  _layout.tsx sets this after reading /api/security/config; PrivacyShield reads it. */
let on = false;
export const setScreenProtection = (v: boolean) => { on = !!v; };
export const isScreenProtectionOn = () => on;
