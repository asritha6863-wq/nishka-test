/** Pink gradient header: page title in the middle with "Back" and "Home" pills (module pages), or a greeting with buttons on the right (Home).
 *  compact — the header of a screen inside a module (no card overlapping its lower edge). Screen buttons go in `right` (shown before Home;
 *  on small phones on their own row under the title). */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, useWindowDimensions } from 'react-native';
import { useHeaderBand } from './pageFrame';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { LinearGradient } from 'expo-linear-gradient';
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

/** A screen's own header buttons on a white chip, so icons drawn for a light header stay visible; nothing when none is shown. */
export function HeaderActions({ children }: { children?: React.ReactNode }) {
  const kids = React.Children.toArray(children).filter((c) => c !== '');
  if (!kids.length) return null;
  return <View style={s.actions} testID="topbar-actions">{kids}</View>;
}

export type NavLink = { label: string; onPress: () => void; testID?: string };
type Props = { title?: React.ReactNode; greeting?: string; name?: string; right?: React.ReactNode; back?: boolean; home?: boolean; onBack?: () => void;
  children?: React.ReactNode; full?: boolean; nav?: NavLink[]; sub?: React.ReactNode; compact?: boolean };

/** full — wide screens: the header spans the page (left-aligned) instead of the centred column; nav — a row of text links under the name. */
export function TopBar({ title, greeting, name, right, back = true, home = true, onBack, children, full, nav, sub, compact }: Props) {
  const router = useRouter();
  const { t } = useT();
  const insets = useSafeAreaInsets();
  const narrow = useWindowDimensions().width < 420;   // small phones: the line under the title is left out, screen buttons get their own row
  const goBack = onBack || (() => { if (router.canGoBack()) router.back(); else router.replace('/(tabs)' as any); });
  // back to the Home that is already open (no second Home on top); opened straight from a link → Home replaces this page
  const goHome = () => { try { router.dismissTo('/(tabs)' as any); } catch { router.replace('/(tabs)' as any); } };
  const homePill = home ? <Pill label={t('Home')} onPress={goHome} testID="topbar-home" /> : null;
  const [h, setH] = useState(0);
  useHeaderBand(h, !!compact);
  return (
    <LinearGradient colors={[UI.header, UI.headerEnd]} start={{ x: 0, y: 0.3 }} end={{ x: 1, y: 0.7 }}
      style={[s.bar, { paddingTop: insets.top + 30 }, full && s.barFull, compact && s.barCompact]} onLayout={compact ? (e) => setH(Math.round(e.nativeEvent.layout.height)) : undefined}>
      <View style={[s.inner, full && s.innerFull, compact && s.innerPage]}>
        {greeting !== undefined ? (
          <View style={s.row}>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={s.greet} numberOfLines={1}>{greeting}</Text>
              <Text style={s.name} numberOfLines={1} testID="topbar-name">{name}</Text>
            </View>
            <View style={s.rightRow}>{right}</View>
          </View>
        ) : (
          <>
            <View style={s.row}>
              <View style={[s.side, narrow && s.sideNarrow]}>{back && <Pill label={t('Back')} onPress={goBack} testID="topbar-back" />}</View>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={[s.title, narrow && s.titleNarrow]} numberOfLines={1} testID="topbar-title">{title}</Text>
                {!!sub && !narrow && <Text style={s.titleSub} numberOfLines={1}>{sub}</Text>}
              </View>
              <View style={[s.side, s.sideRight, narrow && s.sideNarrow]}>{!narrow && right}{homePill}</View>
            </View>
            {narrow && !!right && <View style={s.underRow}>{right}</View>}
          </>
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
    </LinearGradient>
  );
}

const s = StyleSheet.create({
  bar: { backgroundColor: UI.header, paddingBottom: 44, paddingHorizontal: 16 },
  barCompact: { paddingBottom: 16 },
  inner: { width: '100%', maxWidth: UI.maxWidth, alignSelf: 'center' },
  innerPage: { maxWidth: UI.pageWidth },
  barFull: { paddingHorizontal: 28, paddingBottom: 48 },
  innerFull: { maxWidth: UI.wideWidth },
  nav: { flexDirection: 'row', flexWrap: 'wrap', gap: 4, marginTop: 12, marginLeft: -10 },
  navItem: { paddingHorizontal: 10, paddingVertical: 8, borderRadius: 8 },
  navTxt: { color: UI.headerText, fontSize: 14, fontWeight: '600' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  side: { minWidth: 96 },
  sideNarrow: { minWidth: 0 },
  titleNarrow: { fontSize: 18 },
  sideRight: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 8 },
  underRow: { flexDirection: 'row', justifyContent: 'flex-end', marginTop: 10 },
  rightRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, paddingHorizontal: 4, paddingVertical: 3 },
  title: { textAlign: 'center', color: UI.headerText, fontSize: 21, fontWeight: '800' },
  titleSub: { textAlign: 'center', color: UI.headerSub, fontSize: 13, marginTop: 2 },
  greet: { color: UI.headerSub, fontSize: 12, fontWeight: '700', letterSpacing: 1.2, textTransform: 'uppercase' },
  name: { color: UI.headerText, fontSize: 26, fontWeight: '800', marginTop: 2 },
  pill: { borderWidth: 1, borderColor: UI.pillBorder, backgroundColor: 'rgba(255,255,255,0.12)', borderRadius: 999, paddingHorizontal: 16, minHeight: 40, justifyContent: 'center', alignSelf: 'flex-start' },
  pillTxt: { color: UI.headerText, fontSize: 14.5, fontWeight: '600' },
  pillSm: { paddingHorizontal: 11, minHeight: 36 },
  pillTxtSm: { fontSize: 13 },
});
