import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import Colors from '../constants/Colors';
import { useLangStore, useT } from '../i18n';

/** English | عربي switch (kept on this device). Arabic turns the page right-to-left on the web. */
export function LanguageSwitch() {
  const { lang } = useT();
  const setLang = useLangStore((s) => s.setLang);
  const restart = useLangStore((s) => s.needsRestart);
  const { t } = useT();
  return (
    <View>
    <View style={s.wrap} accessibilityRole="radiogroup" accessibilityLabel="Language">
      {([['en', 'EN'], ['ar', 'عربي']] as const).map(([k, l]) => (
        <TouchableOpacity key={k} style={[s.opt, lang === k && s.on]} onPress={() => setLang(k)} testID={`lang-${k}`} accessibilityRole="radio" accessibilityState={{ selected: lang === k }}>
          <Text style={[s.txt, lang === k && { color: '#fff' }]}>{l}</Text>
        </TouchableOpacity>))}
    </View>
    {restart && <Text style={s.note} testID="lang-restart">{t('Close the app and open it again to finish switching the layout.')}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { flexDirection: 'row', borderWidth: 1, borderColor: '#EAD9DE', borderRadius: 18, overflow: 'hidden' },
  opt: { paddingHorizontal: 12, minHeight: 34, justifyContent: 'center', backgroundColor: '#fff' }, on: { backgroundColor: Colors.primary },
  note: { fontSize: 11.5, color: '#B45309', marginTop: 4, maxWidth: 220 },
  txt: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
});
