// One Home tile opened: the dark header with Back / Home, the tiles of everything in that group the person may use, then the
// cards that belong to it (they used to be on Home). Admin also lists the admin-portal pages the person holds.
import React from 'react';
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, Linking, Platform, TouchableOpacity } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { TopBar } from '../../components/ui/TopBar';
import { TileGrid } from '../../components/ui/Tiles';
import { GroupCards } from '../../components/home/GroupCards';
import { portalUrl } from '../../components/home/portalSections';
import { useHomeAccess } from '../../hooks/useHomeAccess';
import { useFullPage } from '../../components/ui/pageFrame';
import UI from '../../constants/ui';
import { useT } from '../../i18n';

const openPortal = (key: string) => {
  const url = portalUrl(key);
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, 'nishka-portal');
  else Linking.openURL(url).catch(() => {});
};

export default function ModuleGroupScreen() {
  const { group } = useLocalSearchParams<{ group: string }>();
  const router = useRouter();
  const { t } = useT();
  const a = useHomeAccess();
  useFullPage();
  const found = a.groups.find((g) => g.group.key === group);
  const title = found ? t(found.group.title) : '';
  return (
    <View style={s.page}>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 60 }}>
      <TopBar title={title} />
      <View style={s.body}>
        <View style={s.col}>
          {!a.loaded ? (
            <View style={s.box}><ActivityIndicator color={UI.accent} /></View>
          ) : !found ? (
            <View style={s.box} testID="group-missing">
              <Text style={s.msg}>{t('This page is not available for you.')}</Text>
              <TouchableOpacity onPress={() => router.replace('/(tabs)' as any)} style={s.btn}><Text style={s.btnTxt}>{t('Home')}</Text></TouchableOpacity>
            </View>
          ) : (
            <>
              {found.entries.length > 0 && (
                <TileGrid testID="group-tiles" items={found.entries.map((e) => ({ key: e.key, label: t(e.label), icon: e.icon, onPress: () => router.push(e.route as any) }))} />
              )}
              {found.group.portal && a.portalGroups.length > 0 && (
                <View style={{ marginTop: 22 }} testID="group-portal">
                  <Text style={s.head}>{t('Admin portal')}</Text>
                  <Text style={s.sub}>{t('Settings and admin pages. Each opens in the portal; sign in there once if asked.')}</Text>
                  {a.portalGroups.map((pg) => (
                    <View key={pg.title} style={{ marginTop: 12 }}>
                      <Text style={s.small}>{pg.title}</Text>
                      <TileGrid items={pg.items.map((p) => ({ key: `portal-${p.key}`, label: p.label, icon: 'open-outline', onPress: () => openPortal(p.key) }))} />
                    </View>
                  ))}
                </View>
              )}
              {!!found.group.cards?.length && <GroupCards ids={found.group.cards} access={{ user: a.user, hasModule: a.hasModule }} />}
            </>
          )}
        </View>
      </View>
      </ScrollView>
    </View>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: UI.page },
  body: { paddingHorizontal: 16, marginTop: -30 },
  col: { width: '100%', maxWidth: UI.maxWidth, alignSelf: 'center' },
  box: { backgroundColor: UI.tile, borderRadius: 14, borderWidth: 1, borderColor: UI.tileBorder, padding: 24, alignItems: 'center', gap: 12 },
  msg: { color: UI.ink, fontSize: 15 },
  btn: { backgroundColor: UI.accent, borderRadius: 10, paddingHorizontal: 20, minHeight: 44, justifyContent: 'center' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
  head: { color: UI.ink, fontSize: 17, fontWeight: '800' },
  sub: { color: UI.muted, fontSize: 13, marginTop: 2 },
  small: { color: UI.muted, fontSize: 13, fontWeight: '700', marginBottom: 8 },
});
