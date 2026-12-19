import { Stack, router, usePathname } from 'expo-router';
import { useEffect, useState, useCallback, useRef } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator, Image, StyleSheet, Platform, Text, Pressable, ScrollView, FlatList, SectionList, useWindowDimensions } from 'react-native';
import { useFonts } from 'expo-font';
import { Ionicons } from '@expo/vector-icons';
import * as SplashScreen from 'expo-splash-screen';
import * as ScreenCapture from 'expo-screen-capture';
import { setScreenProtection } from '../utils/screenProtection';
import Colors from '../constants/Colors';
import { formatDateTimeDDMMYYYY } from '../utils/dateFormat';
import { SessionGuard } from '../components/SessionGuard';
import { usePageFrame } from '../components/ui/pageFrame';
import { AppSidebar, SIDEBAR_WIDTH } from '../components/ui/AppSidebar';
import UI from '../constants/ui';
import { ViewAsBanner } from '../components/ViewAsBanner';
import { syncPush, listenPushTaps } from '../services/push';

// Globally hide scroll indicators & disable bouncy overscroll across the entire app
// so every page feels like a clean enterprise tool. Individual screens may still
// override per-instance via explicit props.
[ScrollView, FlatList, SectionList].forEach((Comp: any) => {
  if (!Comp) return;
  Comp.defaultProps = Comp.defaultProps || {};
  if (Comp.defaultProps.showsVerticalScrollIndicator === undefined) {
    Comp.defaultProps.showsVerticalScrollIndicator = false;
  }
  if (Comp.defaultProps.showsHorizontalScrollIndicator === undefined) {
    Comp.defaultProps.showsHorizontalScrollIndicator = false;
  }
  if (Comp.defaultProps.bounces === undefined) {
    Comp.defaultProps.bounces = false;
  }
  if (Comp.defaultProps.overScrollMode === undefined) {
    Comp.defaultProps.overScrollMode = 'never';
  }
});

const LOGO_URL = 'https://static.prod-images.emergentagent.com/jobs/ad7d127f-61b2-44cb-83dc-c1a69c0808ed/images/84ed1ce9e38de5290ca99b58bd8f145d1995ceaad506b4c2e067b92d4d3dd73f.png';

// Prevent auto-hiding splash screen
SplashScreen.preventAutoHideAsync().catch(() => {});

// ===== Force official domain: hard-block the raw onrender.com frontend URL =====
// Users must reach the app only via the white-labeled custom domain. This is a
// bundle-level guard (always ships with the JS) that complements the pre-JS
// guard injected into index.html by scripts/inject-head.js.
const OFFICIAL_SITE = 'https://nishkaone.nishkajewellery.com';
const BLOCKED_HOSTS = ['nishka-frontend.onrender.com'];

function isBlockedDomain() {
  return (
    Platform.OS === 'web' &&
    typeof window !== 'undefined' &&
    BLOCKED_HOSTS.includes(window.location.hostname)
  );
}

function DomainBlockScreen() {
  return (
    <View style={blockStyles.wrap}>
      <Image
        source={{ uri: `${OFFICIAL_SITE}/nishka-icon-512.png` }}
        style={blockStyles.logo}
        resizeMode="contain"
      />
      <Text style={blockStyles.title}>This address has moved</Text>
      <Text style={blockStyles.sub}>
        Nishka One is now available only at the official secure address.
      </Text>
      <Pressable
        style={blockStyles.btn}
        onPress={() => {
          if (typeof window !== 'undefined') window.location.href = OFFICIAL_SITE;
        }}
      >
        <Text style={blockStyles.btnText}>Go to nishkaone.nishkajewellery.com</Text>
      </Pressable>
    </View>
  );
}

export default function RootLayout() {
  if (isBlockedDomain()) {
    return <DomainBlockScreen />;
  }
  return <RootLayoutInner />;
}

function RootLayoutInner() {
  const loadUser = useAuthStore((state) => state.loadUser);
  const user = useAuthStore((state) => state.user);
  const viewAs = useAuthStore((state) => state.viewAs);   // pt.617 — looking at the app as someone else (view only)
  const [currentTime, setCurrentTime] = useState(new Date());
  const [safetyMode, setSafetyMode] = useState(false);
  const { width: winW } = useWindowDimensions();   // a narrow screen gets the short preview banner (one line, never over the page header)
  const frame = usePageFrame();
  const pathNow = usePathname();
  // the left menu: wide web only, someone signed in, never on the public pages (sign-in, careers, apply, candidate page, e-sign, activation)
  const publicPage = /^\/(login|careers|apply|candidate|activate|sign|change-password)(\/|$)/.test(pathNow || '');
  const sidebar = Platform.OS === 'web' && winW >= 1100 && !!user && !publicPage;
  const framed = Platform.OS === 'web' && winW - (sidebar ? SIDEBAR_WIDTH : 0) >= 1200 && !frame.full;   // wide web: inner screens in a centred column
  // pt.150 — screenshot protection state
  const [ssEnabled, setSsEnabled] = useState(false);          // off unless the server turns it on (SCREENSHOT_PROTECTION=1)
  const [wmOn, setWmOn] = useState(false);
  const [ssWarn, setSsWarn] = useState(false);
  const [ssBlur, setSsBlur] = useState(false);
  const [wmOpacity, setWmOpacity] = useState(0.11);

  const apiBase = process.env.EXPO_PUBLIC_BACKEND_URL || process.env.REACT_APP_BACKEND_URL || '';

  // Load whether screenshot protection is enabled (admin toggle)
  useEffect(() => {
    // pt.251 — wake the backend the instant the app opens (before login) so
    // the first real request doesn't pay Render's cold start.
    fetch(`${apiBase}/api/health/ping`).catch(() => {});
    (async () => {
      try {
        const r = await fetch(`${apiBase}/api/security/config`);
        if (r.ok) {
          const d = await r.json();
          setSsEnabled(d.screenshot_protection_enabled === true);
          setWmOn(d.watermark === true);
          setScreenProtection(d.screenshot_protection_enabled === true);
          if (typeof d.watermark_opacity === 'number') setWmOpacity(d.watermark_opacity);
        }
      } catch { /* default on */ }
    })();
  }, []);

  // Notify + blur + log a detected screenshot/capture attempt
  const postScreenshotEvent = useCallback((method: string) => {
    try {
      fetch(`${apiBase}/api/security/screenshot-attempt`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          employee_id: user?.employee_id || '', name: user?.name || '',
          method, platform: Platform.OS,
          page: (Platform.OS === 'web' && typeof window !== 'undefined') ? window.location.pathname : 'app',
        }),
      }).catch(() => {});
    } catch { /* silent */ }
  }, [user, apiBase]);

  const notifyScreenshot = useCallback((method: string) => {
    setSsWarn(true); setSsBlur(true);
    setTimeout(() => setSsWarn(false), 3500);
    setTimeout(() => setSsBlur(false), 1000);
    postScreenshotEvent(method);
  }, [postScreenshotEvent]);

  // Best-effort "possible capture" trail: browsers can't see OS snipping tools
  // (Win+Shift+S) — but they steal window focus. On focus loss we SILENTLY log
  // WHO was on screen (throttled, no warning banner) so admins can trace a
  // likely capture in the Security Log. The visible watermark does the rest.
  const lastCaptureLogRef = useRef(0);
  const logPossibleCapture = useCallback(() => {
    if (!user?.employee_id) return;   // only log when we know WHO was on screen
    const now = Date.now();
    if (now - lastCaptureLogRef.current < 20000) return;
    lastCaptureLogRef.current = now;
    postScreenshotEvent('possible-capture');
  }, [postScreenshotEvent, user]);
  
  // Load Ionicons font
  const [fontsLoaded, fontError] = useFonts({
    ...Ionicons.font,
  });

  useEffect(() => {
    loadUser();
  }, []);

  // pt.425 — re-attach phone alerts (browser push / Expo token) once the person is signed in; never prompts by itself
  useEffect(() => {
    if (user?.employee_id && !viewAs) syncPush(String(user.employee_id));
  }, [user?.employee_id, !!viewAs]);

  // pt.426 — tapping a phone notification (installed app) opens the screen it points at
  useEffect(() => {
    if (!user?.employee_id) return;
    let off = () => {};
    listenPushTaps((url) => { try { router.push(url as any); } catch { /* ignore */ } }).then((fn) => { off = fn; });
    return () => off();
  }, [user?.employee_id]);

  // Check if backend is in preview safety mode
  useEffect(() => {
    (async () => {
      try {
        const apiBase = process.env.EXPO_PUBLIC_BACKEND_URL || process.env.REACT_APP_BACKEND_URL || '';
        const r = await fetch(`${apiBase}/api/safety-mode`);
        if (r.ok) {
          const data = await r.json();
          setSafetyMode(!!data.safety_mode);
        }
      } catch (e) {
        // silent
      }
    })();
  }, []);

  // Screenshot Prevention for Mobile (Android & iOS) — real native detection
  useEffect(() => {
    if (Platform.OS !== 'web' && ssEnabled) {
      (async () => {
        try { await ScreenCapture.preventScreenCaptureAsync(); } catch { /* not available */ }
      })();
      const subscription = ScreenCapture.addScreenshotListener(() => {
        notifyScreenshot('native-screenshot');
      });
      return () => {
        ScreenCapture.allowScreenCaptureAsync().catch(() => {});
        subscription.remove();
      };
    }
  }, [ssEnabled, notifyScreenshot]);

  // Web protection: detect PrintScreen / print / save / right-click / copy + blur on focus loss
  useEffect(() => {
    if (Platform.OS === 'web' && ssEnabled) {
      const handleContextMenu = (e: Event) => { e.preventDefault(); notifyScreenshot('right-click'); return false; };
      document.addEventListener('contextmenu', handleContextMenu);

      const handleKeyDown = (e: KeyboardEvent) => {
        const k = (e.key || '').toLowerCase();
        if ((e.ctrlKey || e.metaKey) && k === 'p') { e.preventDefault(); notifyScreenshot('print'); }
        else if ((e.ctrlKey || e.metaKey) && k === 's') { e.preventDefault(); notifyScreenshot('save-page'); }
        else if ((e.ctrlKey || e.metaKey) && e.shiftKey && (k === 's' || k === '3' || k === '4' || k === '5')) { e.preventDefault(); notifyScreenshot('screenshot-shortcut'); }
        else if (e.key === 'PrintScreen' || k === 'printscreen') { notifyScreenshot('printscreen'); }
      };
      const handleKeyUp = (e: KeyboardEvent) => {
        if (e.key === 'PrintScreen') {
          // PrintScreen already captured; blank the clipboard best-effort + warn.
          try { if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText('').catch(() => {}); } catch { /* ignore */ }
          notifyScreenshot('printscreen');
        }
      };
      document.addEventListener('keydown', handleKeyDown);
      document.addEventListener('keyup', handleKeyUp);

      // Hide content whenever the window loses focus (a common moment for external
      // screenshot / snipping tools). Clears the instant focus returns. Also logs
      // a best-effort "possible capture" so admins see WHO was on screen.
      const onHide = () => { setSsBlur(true); logPossibleCapture(); };
      const onShow = () => setSsBlur(false);
      window.addEventListener('blur', onHide);
      window.addEventListener('focus', onShow);
      const onVis = () => { if (document.hidden) setSsBlur(true); else setSsBlur(false); };
      document.addEventListener('visibilitychange', onVis);

      const style = document.createElement('style');
      style.innerHTML = `@media print { body { display: none !important; } }
        * { -webkit-user-select: none; user-select: none; }
        input, textarea { -webkit-user-select: text; user-select: text; }`;
      document.head.appendChild(style);

      return () => {
        document.removeEventListener('contextmenu', handleContextMenu);
        document.removeEventListener('keydown', handleKeyDown);
        document.removeEventListener('keyup', handleKeyUp);
        window.removeEventListener('blur', onHide);
        window.removeEventListener('focus', onShow);
        document.removeEventListener('visibilitychange', onVis);
        if (style.parentNode) document.head.removeChild(style);
      };
    }
  }, [ssEnabled, notifyScreenshot, logPossibleCapture]);

  // Update watermark timestamp every minute
  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentTime(new Date());
    }, 60000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (fontsLoaded || fontError) {
      SplashScreen.hideAsync().catch(() => {});
    }
  }, [fontsLoaded, fontError]);

  if (!fontsLoaded && !fontError) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: Colors.background }}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

  const formatTimestamp = () => {
    return formatDateTimeDDMMYYYY(currentTime);
  };

  return (
    <View style={{ flex: 1, backgroundColor: framed ? UI.page : undefined }}>
      <ViewAsBanner />
      <View style={{ flex: 1, flexDirection: 'row' }}>
      {/* wide web, signed in, not a public page: the left menu (components/ui/AppSidebar.tsx) */}
      {sidebar && <AppSidebar />}
      <View style={{ flex: 1, minWidth: 0 }}>
      {/* wide screens: inner screens sit in a centred column; their dark header colour runs across the full width behind it */}
      {framed && frame.band > 0 && <View style={{ position: 'absolute', top: 0, left: 0, right: 0, height: frame.band, backgroundColor: UI.header }} pointerEvents="none" />}
      <View style={{ flex: 1, width: '100%', maxWidth: framed ? UI.pageWidth : undefined, alignSelf: 'center' }}>
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="index" />
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="login" />
        <Stack.Screen name="fill-form" />
        <Stack.Screen name="review-form" />
        <Stack.Screen name="hr/create-form" />
        <Stack.Screen name="hr/profile-requests" />
        <Stack.Screen name="hr/create-user" />
        <Stack.Screen name="hr/departments" />
        <Stack.Screen name="hr/forms" />
        <Stack.Screen name="hr/edit-form" />
        <Stack.Screen name="hr/publish-form" />
        <Stack.Screen name="hr/comparison-preview" />
        <Stack.Screen name="hr/store-targets" />
        <Stack.Screen name="hr/score-dashboard" />
        <Stack.Screen name="hr/user-detail" />
        <Stack.Screen name="hr/module-settings" />
        <Stack.Screen name="hr/admin-tab-access" />
        <Stack.Screen name="hr/form-detail" />
        <Stack.Screen name="hr/form-responses" />
        <Stack.Screen name="coo/form-approvals" />
        <Stack.Screen name="director/distribute-targets" />
        <Stack.Screen name="director/scheme-performance" />
        <Stack.Screen name="director/branch-compare" />
        <Stack.Screen name="director/top-salespeople" />
        <Stack.Screen name="director/employee-sales-targets" />
        <Stack.Screen name="director/target-audit-log" />
        <Stack.Screen name="director/performance-review" />
        <Stack.Screen name="scheme/payouts" />
        <Stack.Screen name="scheme/customers" />
        <Stack.Screen name="scheme/followup" />
        <Stack.Screen name="director/incentive-audit" />
        <Stack.Screen name="admin" />
        <Stack.Screen name="leadership" />
        <Stack.Screen name="modules/tickets-hub" />
        <Stack.Screen name="modules/sop-hub" />
        <Stack.Screen name="modules/hr-hub" />
        <Stack.Screen name="modules/forms-hub" />
        <Stack.Screen name="tickets/create" />
        <Stack.Screen name="tickets/[ticket_id]" />
        <Stack.Screen name="employee-feedback" />
        <Stack.Screen name="change-password" />
        <Stack.Screen name="security-log" />
        <Stack.Screen name="view-as" />
        <Stack.Screen name="faq" />
      </Stack>
      </View>
      </View>
      </View>

      {/* Enforces global forced re-login (session epoch) + 60-min idle logout */}
      <SessionGuard />

      {/* pt.150 — screenshot deterrent: blur overlay + "not allowed" warning */}
      {ssEnabled && ssBlur && (
        <View style={ssStyles.blurOverlay} pointerEvents="none">
          <Ionicons name="eye-off" size={40} color="#fff" />
          <Text style={ssStyles.blurText}>Protected content</Text>
        </View>
      )}
      {ssEnabled && ssWarn && (
        <View style={ssStyles.warnBanner} pointerEvents="none">
          <Ionicons name="warning" size={16} color="#fff" />
          <Text style={ssStyles.warnText}>Screenshots are not allowed. This attempt has been logged.</Text>
        </View>
      )}
      
      {/* Safety Mode banner — only shown in preview environment */}
      {safetyMode && (
        <View style={styles.safetyBanner} pointerEvents="none">
          <Text style={styles.safetyText} numberOfLines={1}>{winW < 600 ? '🛡️ PREVIEW — Safety Mode' : '🛡️ PREVIEW — Read-only Safety Mode (deletes & bulk uploads disabled)'}</Text>
        </View>
      )}

      {/* Employee ID + Timestamp Watermark (Web only) - Subtle scattered marks */}
      {Platform.OS === 'web' && user && wmOn && (
        <View style={styles.userWatermarkContainer} pointerEvents="none">
          {Array.from({ length: 96 }).map((_, i) => (
            <Text key={i} style={[styles.wmTile, { opacity: wmOpacity }]} numberOfLines={1}>
              {viewAs ? `${viewAs.by.employee_id} viewing as ` : ''}{user.employee_id} · {user.display_name || user.name} · {formatTimestamp()}
            </Text>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  safetyBanner: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    backgroundColor: '#F59E0B',
    paddingVertical: 4,
    paddingHorizontal: 8,
    alignItems: 'center',
    zIndex: 9999,
  },
  safetyText: {
    color: '#111827',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 0.2,
  },
  watermarkContainer: {
    position: 'absolute',
    bottom: 100,
    right: 20,
    zIndex: 1,
    opacity: 0.06,
  },
  watermarkImage: {
    width: 100,
    height: 100,
  },
  // User Employee ID + name + timestamp watermark — tiled across the whole
  // screen so any leaked screenshot (incl. OS snip tools we cannot block) is
  // instantly traceable to the person who took it. Web only, logged-in only.
  userWatermarkContainer: {
    position: 'absolute',
    top: '-25%',
    left: '-25%',
    right: '-25%',
    bottom: '-25%',
    zIndex: 9999,
    overflow: 'hidden',
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignContent: 'flex-start',
    justifyContent: 'space-around',
    transform: [{ rotate: '-24deg' }],
  },
  wmTile: {
    width: 320,
    textAlign: 'center',
    marginVertical: 30,
    marginHorizontal: 8,
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 0.5,
    color: '#7A7A7A',
    opacity: 0.11,
  },
});

const ssStyles = StyleSheet.create({
  blurOverlay: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
    backgroundColor: 'rgba(10,10,20,0.92)', alignItems: 'center', justifyContent: 'center',
    zIndex: 100000,
  },
  blurText: { color: '#fff', fontSize: 15, fontWeight: '700', marginTop: 10, letterSpacing: 0.5 },
  warnBanner: {
    position: 'absolute', top: 0, left: 0, right: 0,
    backgroundColor: '#B91C1C', flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
    gap: 8, paddingVertical: 10, paddingHorizontal: 14, zIndex: 100001,
  },
  warnText: { color: '#fff', fontSize: 12.5, fontWeight: '700', textAlign: 'center' },
});


const blockStyles = StyleSheet.create({
  wrap: {
    flex: 1,
    minHeight: '100%',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#FDF5F7',
    paddingHorizontal: 24,
  },
  logo: {
    width: 96,
    height: 96,
    borderRadius: 22,
    marginBottom: 22,
  },
  title: {
    color: '#C04365',
    fontSize: 26,
    fontWeight: '800',
    marginBottom: 12,
    textAlign: 'center',
  },
  sub: {
    color: '#555',
    fontSize: 16,
    lineHeight: 24,
    textAlign: 'center',
    marginBottom: 28,
    maxWidth: 420,
  },
  btn: {
    backgroundColor: '#C04365',
    paddingVertical: 14,
    paddingHorizontal: 30,
    borderRadius: 999,
  },
  btnText: {
    color: '#fff',
    fontWeight: '700',
    fontSize: 16,
  },
});