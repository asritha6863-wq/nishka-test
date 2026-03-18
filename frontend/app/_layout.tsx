import { Stack } from 'expo-router';
import { useEffect, useState, useCallback } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator, Image, StyleSheet, Platform, Text } from 'react-native';
import { useFonts } from 'expo-font';
import { Ionicons } from '@expo/vector-icons';
import * as SplashScreen from 'expo-splash-screen';
import * as ScreenCapture from 'expo-screen-capture';
import Colors from '../constants/Colors';

const LOGO_URL = 'https://static.prod-images.emergentagent.com/jobs/ad7d127f-61b2-44cb-83dc-c1a69c0808ed/images/84ed1ce9e38de5290ca99b58bd8f145d1995ceaad506b4c2e067b92d4d3dd73f.png';

// Prevent auto-hiding splash screen
SplashScreen.preventAutoHideAsync().catch(() => {});

export default function RootLayout() {
  const loadUser = useAuthStore((state) => state.loadUser);
  const user = useAuthStore((state) => state.user);
  const [currentTime, setCurrentTime] = useState(new Date());
  
  // Load Ionicons font
  const [fontsLoaded, fontError] = useFonts({
    ...Ionicons.font,
  });

  useEffect(() => {
    loadUser();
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
    return currentTime.toLocaleString('en-US', {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    });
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
        <Stack.Screen name="hr/create-user" />
        <Stack.Screen name="hr/departments" />
        <Stack.Screen name="hr/forms" />
        <Stack.Screen name="hr/edit-form" />
        <Stack.Screen name="hr/publish-form" />
        <Stack.Screen name="hr/comparison-preview" />
        <Stack.Screen name="hr/store-targets" />
        <Stack.Screen name="hr/score-dashboard" />
        <Stack.Screen name="director/distribute-targets" />
      </Stack>
      
      {/* Company Logo Watermark */}
      <View style={styles.watermarkContainer} pointerEvents="none">
        <Image 
          source={{ uri: LOGO_URL }}
          style={styles.watermarkImage}
          resizeMode="contain"
        />
      </View>

      {/* Employee ID + Timestamp Watermark (Web only) */}
      {Platform.OS === 'web' && user && (
        <View style={styles.userWatermarkContainer} pointerEvents="none">
          {/* Diagonal watermarks across screen */}
          {[0, 1, 2, 3, 4].map((row) => (
            <View key={row} style={styles.watermarkRow}>
              {[0, 1, 2, 3].map((col) => (
                <View key={col} style={styles.watermarkItem}>
                  <Text style={styles.watermarkText}>{user.employee_id}</Text>
                  <Text style={styles.watermarkTime}>{formatTimestamp()}</Text>
                </View>
              ))}
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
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
  // User Employee ID + Timestamp Watermark
  userWatermarkContainer: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    zIndex: 9999,
    justifyContent: 'space-around',
    overflow: 'hidden',
  },
  watermarkRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
  },
  watermarkItem: {
    alignItems: 'center',
    transform: [{ rotate: '-25deg' }],
    opacity: 0.07,
  },
  watermarkText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#333',
    letterSpacing: 2,
  },
  watermarkTime: {
    fontSize: 9,
    color: '#333',
    marginTop: 2,
  },
});