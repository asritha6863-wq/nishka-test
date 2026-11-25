import React from 'react';
import { Text, TouchableOpacity, ScrollView, StyleSheet, TextStyle, StyleProp } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import Colors from '../../constants/Colors';

export type TutorialLang = { code: string; label: string; name: string };
export const LANG_KEY = 'tutorial_lang';
export const DEFAULT_LANGS: TutorialLang[] = [
  { code: 'en', label: 'English', name: 'English' }, { code: 'ml', label: 'മലയാളം', name: 'Malayalam' },
  { code: 'tl', label: 'Tagalog', name: 'Tagalog' }, { code: 'hi', label: 'हिन्दी', name: 'Hindi' },
];
export const loadLang = async () => (await AsyncStorage.getItem(LANG_KEY).catch(() => null)) || 'en';
export const saveLang = (c: string) => AsyncStorage.setItem(LANG_KEY, c).catch(() => {});

/** pt.597 — app labels arrive as [[Label]] — shown bold, never translated. */
export const LabelText = ({ text, style, testID }: { text: string; style?: StyleProp<TextStyle>; testID?: string }) => (
  <Text style={style} testID={testID}>
    {(text || '').split(/\[\[(.+?)\]\]/g).map((part, i) => (i % 2 ? <Text key={i} style={styles.label}>{part}</Text> : part))}
  </Text>
);

export const LangChips = ({ langs, value, onChange, small }: { langs: TutorialLang[]; value: string; onChange: (c: string) => void; small?: boolean }) => (
  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row} testID="tutorial-lang-chips">
    {langs.map((l) => (
      <TouchableOpacity key={l.code} onPress={() => onChange(l.code)} style={[styles.chip, small && styles.chipSmall, value === l.code && styles.chipOn]}
        testID={`tutorial-lang-${l.code}`} accessibilityRole="button">
        <Text style={[styles.chipText, small && { fontSize: 12 }, value === l.code && styles.chipTextOn]}>{l.label}</Text>
      </TouchableOpacity>
    ))}
  </ScrollView>
);

const styles = StyleSheet.create({
  label: { fontWeight: '800', color: Colors.primaryDark },
  row: { gap: 8, paddingVertical: 2 },
  chip: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipSmall: { paddingHorizontal: 11, paddingVertical: 5 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 13, fontWeight: '700', color: Colors.primaryDark },
  chipTextOn: { color: '#fff' },
});
