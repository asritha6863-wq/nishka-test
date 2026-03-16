import { Stack } from 'expo-router';
import { useEffect, useState } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator, Image, StyleSheet } from 'react-native';
import * as Font from 'expo-font';
import Colors from '../constants/Colors';

const LOGO_URL = 'https://static.prod-images.emergentagent.com/jobs/ad7d127f-61b2-44cb-83dc-c1a69c0808ed/images/6f20e9035025f77bda4fc6860180523c062cd5111dc6c3519ec0e4020e167f7b.png';

export default function RootLayout() {
  const loadUser = useAuthStore((state) => state.loadUser);
  const [fontsLoaded, setFontsLoaded] = useState(false);

  useEffect(() => {
    async function loadFonts() {
      try {
        setFontsLoaded(true);
      } catch (e) {
        console.warn('Font loading error:', e);
        setFontsLoaded(true); // Continue anyway
      }
    }
    loadUser();
    loadFonts();
  }, []);

  if (!fontsLoaded) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: Colors.background }}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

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
});