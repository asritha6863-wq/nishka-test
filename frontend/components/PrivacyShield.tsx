import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Platform, AppState, AppStateStatus } from 'react-native';
import * as ScreenCapture from 'expo-screen-capture';
import { useAuthStore } from '../store/authStore';
import Colors from '../constants/Colors';
import { formatDateTimeDDMMYYYY } from '../utils/dateFormat';
import { isScreenProtectionOn } from '../utils/screenProtection';

interface PrivacyShieldProps {
  children: React.ReactNode;
  showWatermark?: boolean;
}

export const PrivacyShield: React.FC<PrivacyShieldProps> = ({ 
  children, 
  showWatermark = true 
}) => {
  const user = useAuthStore((state) => state.user);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [isBlurred, setIsBlurred] = useState(false);

  useEffect(() => {
    // Update timestamp every minute
    const interval = setInterval(() => {
      setCurrentTime(new Date());
    }, 60000);

    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    // Screenshot prevention for native apps (Android & iOS): only when the server switches protection on
    if (Platform.OS !== 'web' && isScreenProtectionOn()) {
      const enableProtection = async () => {
        try {
          // Prevent screenshots on native platforms
          await ScreenCapture.preventScreenCaptureAsync();
        } catch (error) {
          console.log('Screen capture prevention not available:', error);
        }
      };

      enableProtection();

      // Also add listener for screen capture attempts
      const subscription = ScreenCapture.addScreenshotListener(() => {
        console.log('Screenshot attempt detected!');
        // You could log this to your backend for audit
      });

      return () => {
        ScreenCapture.allowScreenCaptureAsync();
        subscription.remove();
      };
    }
  }, []);

  useEffect(() => {
    // Web: blur / right-click / print blocking: only when the server switches protection on
    if (Platform.OS === 'web' && isScreenProtectionOn()) {
      const handleVisibilityChange = () => {
        setIsBlurred(document.hidden);
      };

      document.addEventListener('visibilitychange', handleVisibilityChange);

      // Disable right-click context menu
      const handleContextMenu = (e: Event) => {
        e.preventDefault();
        return false;
      };
      document.addEventListener('contextmenu', handleContextMenu);

      // Disable print
      const handleKeyDown = (e: KeyboardEvent) => {
        if ((e.ctrlKey || e.metaKey) && e.key === 'p') {
          e.preventDefault();
          alert('Printing is disabled for security reasons.');
        }
        // Disable PrintScreen key
        if (e.key === 'PrintScreen') {
          e.preventDefault();
        }
      };
      document.addEventListener('keydown', handleKeyDown);

      // Disable text selection on sensitive elements
      const style = document.createElement('style');
      style.innerHTML = `
        .privacy-protected {
          -webkit-user-select: none;
          -moz-user-select: none;
          -ms-user-select: none;
          user-select: none;
        }
        @media print {
          body { display: none !important; }
        }
      `;
      document.head.appendChild(style);

      return () => {
        document.removeEventListener('visibilitychange', handleVisibilityChange);
        document.removeEventListener('contextmenu', handleContextMenu);
        document.removeEventListener('keydown', handleKeyDown);
        document.head.removeChild(style);
      };
    }
  }, []);

  useEffect(() => {
    // Native: blur when the app goes to the background: only when the server switches protection on
    if (Platform.OS !== 'web' && isScreenProtectionOn()) {
      const handleAppStateChange = (nextAppState: AppStateStatus) => {
        if (nextAppState === 'background' || nextAppState === 'inactive') {
          setIsBlurred(true);
        } else {
          setIsBlurred(false);
        }
      };

      const subscription = AppState.addEventListener('change', handleAppStateChange);
      return () => subscription?.remove();
    }
  }, []);

  const formatTimestamp = () => {
    return formatDateTimeDDMMYYYY(currentTime);
  };

  return (
    <View style={styles.container}>
      {/* Main Content */}
      <View style={[styles.content, isBlurred && styles.blurred]}>
        {children}
      </View>

      {/* Watermark Overlay (Web) */}
      {showWatermark && isScreenProtectionOn() && user && Platform.OS === 'web' && (
        <View style={styles.watermarkContainer} pointerEvents="none">
          {/* Multiple watermarks across the screen */}
          {[...Array(6)].map((_, rowIndex) => (
            <View key={rowIndex} style={styles.watermarkRow}>
              {[...Array(4)].map((_, colIndex) => (
                <View key={colIndex} style={styles.watermarkItem}>
                  <Text style={styles.watermarkText}>
                    {user.employee_id}
                  </Text>
                  <Text style={styles.watermarkTime}>
                    {formatTimestamp()}
                  </Text>
                </View>
              ))}
            </View>
          ))}
        </View>
      )}

      {/* Blur Overlay when tab is inactive */}
      {isBlurred && (
        <View style={styles.blurOverlay}>
          <Text style={styles.blurText}>Content Hidden</Text>
          <Text style={styles.blurSubtext}>Return to app to view</Text>
        </View>
      )}
    </View>
  );
};

// Simpler watermark component for specific pages
export const Watermark: React.FC = () => {
  const user = useAuthStore((state) => state.user);
  const [currentTime, setCurrentTime] = useState(new Date());

  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentTime(new Date());
    }, 60000);
    return () => clearInterval(interval);
  }, []);

  if (!user || Platform.OS !== 'web') return null;

  const formatTimestamp = () => {
    return formatDateTimeDDMMYYYY(currentTime);
  };

  return (
    <View style={styles.singleWatermark} pointerEvents="none">
      <Text style={styles.singleWatermarkText}>
        {user.employee_id} | {user.name} | {formatTimestamp()}
      </Text>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    position: 'relative',
  },
  content: {
    flex: 1,
  },
  blurred: {
    opacity: 0.1,
  },
  watermarkContainer: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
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
    opacity: 0.08,
  },
  watermarkText: {
    fontSize: 14,
    fontWeight: '700',
    color: Colors.textPrimary,
    letterSpacing: 2,
  },
  watermarkTime: {
    fontSize: 10,
    color: Colors.textPrimary,
    marginTop: 2,
  },
  blurOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: Colors.background,
    justifyContent: 'center',
    alignItems: 'center',
  },
  blurText: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  blurSubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
  },
  // Single watermark for bottom of specific pages
  singleWatermark: {
    position: 'absolute',
    bottom: 80,
    left: 0,
    right: 0,
    alignItems: 'center',
    opacity: 0.15,
  },
  singleWatermarkText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textPrimary,
    letterSpacing: 1,
  },
});

export default PrivacyShield;
