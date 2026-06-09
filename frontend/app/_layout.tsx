import { Stack } from 'expo-router';
import { useEffect, useState, useCallback } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator, Image, StyleSheet, Platform, Text, Pressable, ScrollView, FlatList, SectionList } from 'react-native';
import { useFonts } from 'expo-font';
import { Ionicons } from '@expo/vector-icons';
import * as SplashScreen from 'expo-splash-screen';
import * as ScreenCapture from 'expo-screen-capture';
import Colors from '../constants/Colors';
import { formatDateTimeDDMMYYYY } from '../utils/dateFormat';
import { SessionGuard } from '../components/SessionGuard';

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
  const [currentTime, setCurrentTime] = useState(new Date());
  const [safetyMode, setSafetyMode] = useState(false);
  
  // Load Ionicons font
  const [fontsLoaded, fontError] = useFonts({
    ...Ionicons.font,
  });

  useEffect(() => {
    loadUser();
  }, []);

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

  // Screenshot Prevention for Mobile (Android & iOS)
  useEffect(() => {
    if (Platform.OS !== 'web') {
      const enableProtection = async () => {
        try {
          await ScreenCapture.preventScreenCaptureAsync();
          console.log('Screenshot protection enabled');
        } catch (error) {
          console.log('Screen capture prevention not available:', error);
        }
      };
      enableProtection();

      // Listen for screenshot attempts
      const subscription = ScreenCapture.addScreenshotListener(() => {
        console.log('Screenshot attempt blocked!');
      });

      return () => {
        ScreenCapture.allowScreenCaptureAsync();
        subscription.remove();
      };
    }
  }, []);

  // Web protection: Disable right-click, print, etc.
  useEffect(() => {
    if (Platform.OS === 'web') {
      // Disable right-click
      const handleContextMenu = (e: Event) => {
        e.preventDefault();
        return false;
      };
      document.addEventListener('contextmenu', handleContextMenu);

      // Disable print & PrintScreen
      const handleKeyDown = (e: KeyboardEvent) => {
        if ((e.ctrlKey || e.metaKey) && e.key === 'p') {
          e.preventDefault();
          alert('Printing is disabled for security reasons.');
        }
        if (e.key === 'PrintScreen') {
          e.preventDefault();
        }
      };
      document.addEventListener('keydown', handleKeyDown);

      // Add print protection CSS
      const style = document.createElement('style');
      style.innerHTML = `
        @media print {
          body { display: none !important; }
        }
      `;
      document.head.appendChild(style);

      return () => {
        document.removeEventListener('contextmenu', handleContextMenu);
        document.removeEventListener('keydown', handleKeyDown);
        document.head.removeChild(style);
      };
    }
  }, []);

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
    <View style={{ flex: 1 }}>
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
        <Stack.Screen name="director/incentive-audit" />
        <Stack.Screen name="admin/index" />
        <Stack.Screen name="admin/roles-permissions" />
        <Stack.Screen name="leadership/gp-alerts" />
        <Stack.Screen name="leadership/gold-analysis" />
        <Stack.Screen name="leadership/discount-leaderboard" />
        <Stack.Screen name="leadership/gp-trend" />
        <Stack.Screen name="modules/tickets-hub" />
        <Stack.Screen name="modules/sop-hub" />
        <Stack.Screen name="modules/hr-hub" />
        <Stack.Screen name="modules/forms-hub" />
        <Stack.Screen name="tickets/create" />
        <Stack.Screen name="tickets/[ticket_id]" />
        <Stack.Screen name="employee-feedback" />
        <Stack.Screen name="change-password" />
        <Stack.Screen name="faq" />
      </Stack>

      {/* Enforces global forced re-login (session epoch) + 60-min idle logout */}
      <SessionGuard />
      
      {/* Safety Mode banner — only shown in preview environment */}
      {safetyMode && (
        <View style={styles.safetyBanner} pointerEvents="none">
          <Text style={styles.safetyText}>🛡️ PREVIEW — Read-only Safety Mode (deletes &amp; bulk uploads disabled)</Text>
        </View>
      )}

      {/* Employee ID + Timestamp Watermark (Web only) - Subtle scattered marks */}
      {Platform.OS === 'web' && user && (
        <View style={styles.userWatermarkContainer} pointerEvents="none">
          {/* Top-left watermark */}
          <View style={[styles.watermarkItem, styles.watermarkTopLeft]}>
            <Text style={styles.watermarkText}>{user.employee_id}</Text>
            <Text style={styles.watermarkTime}>{formatTimestamp()}</Text>
          </View>
          {/* Center watermark */}
          <View style={[styles.watermarkItem, styles.watermarkCenter]}>
            <Text style={styles.watermarkText}>{user.employee_id}</Text>
            <Text style={styles.watermarkTime}>{formatTimestamp()}</Text>
          </View>
          {/* Bottom-right watermark */}
          <View style={[styles.watermarkItem, styles.watermarkBottomRight]}>
            <Text style={styles.watermarkText}>{user.employee_id}</Text>
            <Text style={styles.watermarkTime}>{formatTimestamp()}</Text>
          </View>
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
  // User Employee ID + Timestamp Watermark - Subtle scattered
  userWatermarkContainer: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    zIndex: 9999,
    overflow: 'hidden',
  },
  watermarkItem: {
    position: 'absolute',
    alignItems: 'center',
    transform: [{ rotate: '-25deg' }],
    opacity: 0.04,
  },
  watermarkTopLeft: {
    top: '15%',
    left: '10%',
  },
  watermarkCenter: {
    top: '45%',
    left: '40%',
  },
  watermarkBottomRight: {
    bottom: '20%',
    right: '15%',
  },
  watermarkText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#666',
    letterSpacing: 1,
  },
  watermarkTime: {
    fontSize: 8,
    color: '#666',
    marginTop: 2,
  },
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