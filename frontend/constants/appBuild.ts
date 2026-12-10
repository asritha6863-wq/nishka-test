/** pt.401 — Client build id. Bump TOGETHER with backend/helpers/app_build.py SERVER_APP_BUILD whenever employees must
 *  pick up new client logic (access rules, Home cards…). Older builds get the gentle "update your app" banner. */
import Constants from 'expo-constants';

export const APP_BUILD = '2026.12.10.1';
export const APP_VERSION: string = (Constants.expoConfig?.version as string) || '1.0.0';
