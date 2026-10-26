import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, ActivityIndicator } from 'react-native';
import * as Location from 'expo-location';
import { Ionicons } from '@expo/vector-icons';
import { Colors } from '../constants/Colors';

// Global location store - accessible from anywhere
let _currentLocation: { latitude: number; longitude: number } | null = null;

export function getCurrentLocation() {
  return _currentLocation;
}

/** pt.432 — fresh GPS fix at tap time (the gate is no longer mounted, and a fix cached at app start goes stale on the way to the store).
 *  Resolves {latitude, longitude}; throws a friendly Error when location is off / denied / times out. */
export async function getFreshLocation(timeoutMs = 15000): Promise<{ latitude: number; longitude: number }> {
  if (Platform.OS !== 'web') {
    const enabled = await Location.hasServicesEnabledAsync().catch(() => true);
    if (!enabled) throw new Error('Location is switched off on this phone. Turn on Location (GPS) and try again.');
  }
  const { status } = await Location.requestForegroundPermissionsAsync();
  if (status !== 'granted') throw new Error('Nishka One needs your location to punch in. Allow Location for the app and try again.');
  const fix = await Promise.race([
    Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }),
    new Promise<never>((_, reject) => setTimeout(() => reject(new Error('Could not get a GPS fix. Step near a window or outside and try again.')), timeoutMs)),
  ]);
  _currentLocation = { latitude: fix.coords.latitude, longitude: fix.coords.longitude };
  return _currentLocation;
}

export function LocationGate({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<'checking' | 'granted' | 'denied' | 'unavailable'>('checking');
  const [retrying, setRetrying] = useState(false);

  const checkLocation = async () => {
    setRetrying(true);
    try {
      // On web, skip strict blocking (browsers handle it differently)
      if (Platform.OS === 'web') {
        try {
          const { status: permStatus } = await Location.requestForegroundPermissionsAsync();
          if (permStatus === 'granted') {
            const loc = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
            _currentLocation = { latitude: loc.coords.latitude, longitude: loc.coords.longitude };
            setStatus('granted');
          } else {
            // On web, allow usage but without location
            _currentLocation = null;
            setStatus('granted');
          }
        } catch {
          _currentLocation = null;
          setStatus('granted');
        }
        return;
      }

      // Mobile: strict enforcement
      const serviceEnabled = await Location.hasServicesEnabledAsync();
      if (!serviceEnabled) {
        setStatus('unavailable');
        setRetrying(false);
        return;
      }

      const { status: permStatus } = await Location.requestForegroundPermissionsAsync();
      if (permStatus !== 'granted') {
        setStatus('denied');
        setRetrying(false);
        return;
      }

      const loc = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      _currentLocation = { latitude: loc.coords.latitude, longitude: loc.coords.longitude };
      setStatus('granted');
    } catch (error) {
      console.error('Location error:', error);
      if (Platform.OS === 'web') {
        _currentLocation = null;
        setStatus('granted');
      } else {
        setStatus('unavailable');
      }
    }
    setRetrying(false);
  };

  useEffect(() => {
    checkLocation();
    // Refresh location every 5 minutes
    const interval = setInterval(async () => {
      try {
        if (Platform.OS !== 'web') {
          const loc = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
          _currentLocation = { latitude: loc.coords.latitude, longitude: loc.coords.longitude };
        }
      } catch {}
    }, 5 * 60 * 1000);
    return () => clearInterval(interval);
  }, []);

  if (status === 'checking') {
    return (
      <View style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} />
        <Text style={styles.checkingText}>Verifying location services...</Text>
      </View>
    );
  }

  if (status === 'denied' || status === 'unavailable') {
    return (
      <View style={styles.container}>
        <View style={styles.iconContainer}>
          <Ionicons name="location-outline" size={64} color={Colors.primary} />
        </View>
        <Text style={styles.title}>Location Required</Text>
        <Text style={styles.message}>
          {status === 'unavailable'
            ? 'GPS/Location services are turned off on your device. Please enable Location Services in your device settings to continue.'
            : 'Location permission is required for security and audit compliance. Please grant location access to use Nishka One.'}
        </Text>
        <TouchableOpacity
          style={styles.retryButton}
          onPress={checkLocation}
          disabled={retrying}
          data-testid="retry-location-btn"
        >
          {retrying ? (
            <ActivityIndicator size="small" color="#fff" />
          ) : (
            <>
              <Ionicons name="refresh" size={18} color="#fff" />
              <Text style={styles.retryText}>Retry</Text>
            </>
          )}
        </TouchableOpacity>
        <Text style={styles.hint}>
          Go to Settings &gt; Privacy &gt; Location Services and enable for this app
        </Text>
      </View>
    );
  }

  return <>{children}</>;
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: Colors.background,
    padding: 32,
  },
  iconContainer: {
    width: 120,
    height: 120,
    borderRadius: 60,
    backgroundColor: `${Colors.primary}15`,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 24,
  },
  title: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
    textAlign: 'center',
  },
  message: {
    fontSize: 15,
    color: Colors.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
    marginBottom: 28,
    maxWidth: 340,
  },
  checkingText: {
    marginTop: 16,
    fontSize: 15,
    color: Colors.textSecondary,
  },
  retryButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.primary,
    paddingVertical: 14,
    paddingHorizontal: 28,
    borderRadius: 12,
    marginBottom: 20,
  },
  retryText: {
    color: '#fff',
    fontWeight: '600',
    fontSize: 16,
  },
  hint: {
    fontSize: 12,
    color: Colors.textDisabled,
    textAlign: 'center',
  },
});
