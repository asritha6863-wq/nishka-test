import React, { useCallback, useState } from 'react';
import { ScrollView, Text, ActivityIndicator, StyleSheet } from 'react-native';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { OnboardingFile } from '../../../components/hr/OnboardingFile';
import { onboardingApi, errText } from '../../../services/hrApi';

export default function OnboardingDetail() {
  const { code } = useLocalSearchParams<{ code: string }>();
  const [rec, setRec] = useState<any>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => { try { setErr(''); setRec(await onboardingApi.get(String(code))); } catch (e) { setErr(errText(e)); } }, [code]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        {!!err && <Text style={s.err}>{err}</Text>}
        {!rec && !err && <ActivityIndicator />}
        {rec && <OnboardingFile rec={rec} reload={load} />}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({ page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, err: { color: '#C62828', fontWeight: '700' } });
