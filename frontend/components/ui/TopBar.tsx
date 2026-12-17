/** Dark plum header: page title in the middle with "Back" and "Home" pills (module pages), or a greeting with buttons on the right (Home). */
import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet, useWindowDimensions } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import UI from '../../constants/ui';
import { useT } from '../../i18n';

export function Pill({ label, onPress, testID }: { label: string; onPress: () => void; testID?: string }) {
  const narrow = useWindowDimensions().width < 420;   // small phones: smaller buttons so the name keeps its room
  return (
    <TouchableOpacity style={[s.pill, narrow && s.pillSm]} onPress={onPress} testID={testID} accessibilityRole="button">
      <Text style={[s.pillTxt, narrow && s.pillTxtSm]} numberOfLines={1}>{label}</Text>
    </TouchableOpacity>
  );
}

export type NavLink = { label: string; onPress: () => void; testID?: string };
type Props = { title?: string; greeting?: string; name?: string; right?: React.ReactNode; back?: boolean; home?: boolean; onBack?: () => void;
  children?: React.ReactNode; full?: boolean; nav?: NavLink[]; sub?: string };

/** full — wide screens: the header spans the page (left-aligned) instead of the centred column; nav — a row of text links under the name. */
export function TopBar({ title, greeting, name, right, back = true, home = true, onBack, children, full, nav, sub }: Props) {
  const router = useRouter();
  const { t } = useT();
  const insets = useSafeAreaInsets();
  const narrow = useWindowDimensions().width < 420;   // small phones: the line under the title is left out (it would be cut off)
  const goBack = onBack || (() => { if (router.canGoBack()) router.back(); else router.replace('/(tabs)' as any); });
  // back to the Home that is already open (no second Home on top); opened straight from a link → Home replaces this page
  const goHome = () => { try { router.dismissTo('/(tabs)' as any); } catch { router.replace('/(tabs)' as any); } };
  return (
    <View style={[s.bar, { paddingTop: insets.top + 30 }, full && s.barFull]}>
      <View style={[s.inner, full && s.innerFull]}>
        {greeting !== undefined ? (
          <View style={s.row}>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={s.greet} numberOfLines={1}>{greeting}</Text>
              <Text style={s.name} numberOfLines={1} testID="topbar-name">{name}</Text>
            </View>
            <View style={s.rightRow}>{right}</View>
          </View>
        ) : (
          <View style={s.row}>
            <View style={s.side}>{back && <Pill label={t('Back')} onPress={goBack} testID="topbar-back" />}</View>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={s.title} numberOfLines={1} testID="topbar-title">{title}</Text>
              {!!sub && !narrow && <Text style={s.titleSub} numberOfLines={1}>{sub}</Text>}
            </View>
            <View style={[s.side, { alignItems: 'flex-end' }]}>{right || (home && <Pill label={t('Home')} onPress={goHome} testID="topbar-home" />)}</View>
          </View>
        )}
        {!!nav?.length && (
          <View style={s.nav} testID="topbar-nav">
            {nav.map((n) => (
              <TouchableOpacity key={n.label} onPress={n.onPress} style={s.navItem} testID={n.testID} accessibilityRole="link">
                <Text style={s.navTxt}>{n.label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}
        {children}
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  bar: { backgroundColor: UI.header, paddingBottom: 44, paddingHorizontal: 16 },
  inner: { width: '100%', maxWidth: UI.maxWidth, alignSelf: 'center' },
  barFull: { paddingHorizontal: 28, paddingBottom: 48 },
  innerFull: { maxWidth: UI.wideWidth },
  nav: { flexDirection: 'row', flexWrap: 'wrap', gap: 4, marginTop: 12, marginLeft: -10 },
  navItem: { paddingHorizontal: 10, paddingVertical: 8, borderRadius: 8 },
  navTxt: { color: UI.headerText, fontSize: 14, fontWeight: '600' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  side: { width: 96 },
  rightRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { textAlign: 'center', color: UI.headerText, fontSize: 21, fontWeight: '800' },
  titleSub: { textAlign: 'center', color: UI.headerSub, fontSize: 13, marginTop: 2 },
  greet: { color: UI.headerSub, fontSize: 14 },
  name: { color: UI.headerText, fontSize: 20, fontWeight: '800', marginTop: 2 },
  pill: { borderWidth: 1, borderColor: UI.pillBorder, borderRadius: 999, paddingHorizontal: 16, minHeight: 40, justifyContent: 'center', alignSelf: 'flex-start' },
  pillTxt: { color: UI.headerText, fontSize: 14.5, fontWeight: '600' },
  pillSm: { paddingHorizontal: 11, minHeight: 36 },
  pillTxtSm: { fontSize: 13 },
});
