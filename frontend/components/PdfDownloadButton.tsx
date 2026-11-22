/**
 * <PdfDownloadButton>
 *
 * Drops a "Download PDF" button on any report page. Calls the supplied
 * GET endpoint via `window.location.href` / Linking.openURL — same
 * browser-native pattern as the bulletproof Sales Dashboard download.
 * No axios, no CORS, no body upload.
 *
 * Usage:
 *   <PdfDownloadButton
 *     endpoint="/sales-dashboard/incentive-audit-pdf"
 *     params={{ year: 2026, month: 5 }}
 *     label="Download PDF"
 *   />
 */
import React, { useState } from 'react';
import { TouchableOpacity, Text, ActivityIndicator, Platform, Alert, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api, authedUrl } from '../services/api';
import { useCanDownload } from '../store/authStore';

type Props = {
  endpoint: string;                             // e.g. "/sales-dashboard/incentive-audit-pdf"
  params?: Record<string, string | number | undefined | null>;
  label?: string;                               // button label, defaults to "Download PDF"
  disabled?: boolean;
  testID?: string;
};

export const PdfDownloadButton: React.FC<Props> = ({
  endpoint, params = {}, label = 'Download PDF', disabled = false, testID,
}) => {
  const [busy, setBusy] = useState(false);
  const canDownload = useCanDownload();   // pt.576

  const handlePress = async () => {
    if (busy) return;
    setBusy(true);
    try {
      // api.defaults.baseURL is already `${BACKEND_URL}/api` — use it as-is.
      // Only the raw EXPO_PUBLIC_BACKEND_URL fallback needs `/api` appended.
      const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
        ? 'https://nishka-backend.onrender.com/api'
        : (((api.defaults as any).baseURL) || (((process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '')) + '/api')).replace(/\/$/, '');

      const qs = Object.entries(params)
        .filter(([_, v]) => v !== undefined && v !== null && v !== '')
        .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
        .join('&');

      const url = authedUrl(`${baseUrl}${endpoint}${qs ? '?' + qs : ''}`);

      if (Platform.OS === 'web' && typeof window !== 'undefined') {
        const a = document.createElement('a');
        a.href = url;
        a.target = '_blank';
        a.rel = 'noopener';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      } else {
        const { Linking } = require('react-native');
        await Linking.openURL(url);
      }
    } catch (e: any) {
      Alert.alert('Download failed', e?.message || 'Could not start PDF download.');
    } finally {
      setTimeout(() => setBusy(false), 1500);
    }
  };

  if (!canDownload) return null;
  return (
    <TouchableOpacity
      onPress={handlePress}
      disabled={disabled || busy}
      testID={testID || 'pdf-download-btn'}
      style={{
        flexDirection: 'row', alignItems: 'center', gap: 6,
        backgroundColor: disabled ? '#94A3B8' : '#DC2626',
        paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8,
        opacity: disabled ? 0.5 : 1,
      }}
    >
      {busy
        ? <ActivityIndicator size="small" color="#FFF" />
        : <Ionicons name="document-text" size={14} color="#FFF" />}
      <Text style={{ color: '#FFF', fontWeight: '700', fontSize: 12 }}>
        {busy ? 'Opening…' : label}
      </Text>
    </TouchableOpacity>
  );
};
