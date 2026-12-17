import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Platform, TextInput } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { useNotificationStore } from '../../store/notificationStore';
import { useTaskBadgeStore } from '../../store/taskBadgeStore';
import { api } from '../../services/api';
import { PasswordGoLiveBanner } from '../../components/home/PasswordGoLiveBanner';
import { PushAlertsCard } from '../../components/PushAlertsCard';
import { AppUpdateBanner } from '../../components/home/AppUpdateBanner';
import { PunchCard } from '../../components/PunchCard';
import { MyWorkCard } from '../../components/home/MyWorkCard';
import { LanguageSwitch } from '../../components/LanguageSwitch';
import { TopBar, Pill } from '../../components/ui/TopBar';
import { TileGrid } from '../../components/ui/Tiles';
import { useHomeAccess } from '../../hooks/useHomeAccess';
import { GroupCards } from '../../components/home/GroupCards';
import { MODULE_GROUPS } from '../../constants/moduleGroups';
import UI from '../../constants/ui';
import { useT } from '../../i18n';

// The tile Home (phones and wide screens alike): dark header with the greeting and Alerts / Profile, the punch-in strip, a module
// search and one tile per module group (constants/moduleGroups.ts). The cards that used to be here moved to their module pages
// (components/home/GroupCards.tsx); "My work today" stays under the tiles. Who sees what = the server's module answer, as before.
export default function Home() {
  const router = useRouter();
  const { t } = useT();
  const a = useHomeAccess();
  const user = a.user;
  const [refreshing, setRefreshing] = useState(false);
  const [celebrations, setCelebrations] = useState<any>(null);
  const [q, setQ] = useState('');
  const globalUnreadCount = useNotificationStore((state) => state.unreadCount);
  const fetchGlobalUnreadCount = useNotificationStore((state) => state.fetchUnreadCount);
  const tasksUnread = useTaskBadgeStore((state) => state.unread);
  const fetchTasksUnread = useTaskBadgeStore((state) => state.fetchUnread);
  // pt.264 — tiles first: the cards and their API calls wait until modules are in, or 1.2 s at most
  const [deferReady, setDeferReady] = useState(false);
  useEffect(() => { if (a.loaded) setDeferReady(true); }, [a.loaded]);
  useEffect(() => { const tm = setTimeout(() => setDeferReady(true), 1200); return () => clearTimeout(tm); }, []);

  const loadCelebrations = useCallback(() => { api.get('/celebrations/today').then((r) => setCelebrations(r.data)).catch(() => {}); }, []);
  const loadCounts = useCallback(async () => {
    if (!user?.employee_id) return;
    try { await fetchGlobalUnreadCount(user.employee_id); } catch { /* silent */ }
    try { await fetchTasksUnread(user.employee_id); } catch { /* silent */ }
  }, [user?.employee_id, fetchGlobalUnreadCount, fetchTasksUnread]);
  const loadRbac = useCallback(() => {
    if (!user?.employee_id) return;
    api.get(`/user-rbac/${user.employee_id}`).then((res) => {
      if (res.data?.effective_permissions) useAuthStore.getState().setPermissions(res.data.effective_permissions);
    }).catch(() => {});
  }, [user?.employee_id]);

  // pt.419 — Attendance tile badge = rosters + change requests + swaps waiting for this person's decision
  const [dutyPending, setDutyPending] = useState(0);
  useEffect(() => {
    if (!deferReady || !user?.employee_id || !a.perms?.duty_roster) return;
    api.get('/duty-roster/me', { params: { employee_id: user.employee_id } })
      .then((res) => { const p = res.data?.pending || {}; setDutyPending((p.rosters || 0) + (p.changes || 0) + (p.swaps || 0)); })
      .catch(() => setDutyPending(0));
  }, [deferReady, user?.employee_id, a.perms?.duty_roster]);

  useEffect(() => { if (deferReady) { loadCounts(); loadCelebrations(); loadRbac(); } }, [deferReady, loadCounts, loadCelebrations, loadRbac]);
  useEffect(() => {
    // Web: refresh modules + counts + permissions when the tab comes back, and modules every 60 s
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const h = () => { if (document.visibilityState === 'visible') { loadCounts(); a.reload(); loadRbac(); } };
    document.addEventListener('visibilitychange', h);
    const iv = setInterval(() => { a.reload(); }, 60000);
    return () => { document.removeEventListener('visibilitychange', h); clearInterval(iv); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadCounts, loadRbac, user?.employee_id]);

  const onRefresh = () => {
    setRefreshing(true);
    loadCelebrations(); a.reload(); loadCounts(); loadRbac();
    setTimeout(() => setRefreshing(false), 1000);
  };

  const hour = new Date().getHours();
  const greeting = t(hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening');
  const badge = (key: string) => (key === 'tasks' ? tasksUnread : key === 'attendance' ? dutyPending : 0);
  const openGroup = (g: (typeof a.groups)[number]) => {
    const direct = g.entries.length === 1 && !g.group.cards?.length && !(g.group.portal && a.portalGroups.length);
    router.push((direct ? g.entries[0].route : `/m/${g.group.key}`) as any);
  };
  // Admin is a header button (only admins have it), so the tiles are the 12 everyday modules
  const adminGroup = a.groups.find((g) => g.group.key === 'admin');
  const tileGroups = a.groups.filter((g) => g.group.key !== 'admin');
  const initials = String(user?.display_name || user?.name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  const homeCards = useMemo(() => (a.loaded ? MODULE_GROUPS.filter((g) => !a.groups.some((v) => v.group.key === g.key)).flatMap((g) => g.cards || []) : []),
    [a.loaded, a.groups]);
  const needle = q.trim().toLowerCase();
  const found = useMemo(() => {
    if (!needle) return [];
    const seen = new Set<string>();
    const out: { key: string; label: string; icon: string; route: string }[] = [];
    for (const g of a.groups) {
      if (t(g.group.title).toLowerCase().includes(needle) || g.group.title.toLowerCase().includes(needle)) {
        const r = `/m/${g.group.key}`;
        if (!seen.has(r)) { seen.add(r); out.push({ key: `g-${g.group.key}`, label: t(g.group.title), icon: g.group.icon, route: r }); }
      }
      for (const e of g.entries) {
        const hay = `${e.label} ${e.title} ${e.description} ${t(e.label)}`.toLowerCase();
        if (hay.includes(needle) && !seen.has(e.route)) { seen.add(e.route); out.push({ key: `e-${g.group.key}-${e.key}`, label: t(e.label), icon: e.icon, route: e.route }); }
      }
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [needle, a.groups]);

  return (
    <View style={styles.page}>
      {/* the header scrolls with the page, so the punch-in strip can sit over its lower edge */}
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 60 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={UI.accent} />}>
      <TopBar greeting={greeting} name={user?.display_name || user?.name} right={<>
        {!!adminGroup && <Pill label={t('Admin')} onPress={() => openGroup(adminGroup)} testID="home-admin" />}
        <Pill label={globalUnreadCount > 0 ? `${t('Alerts')} ${globalUnreadCount > 99 ? '99+' : globalUnreadCount}` : t('Alerts')} onPress={() => router.push('/notifications')} testID="home-alerts" />
        <TouchableOpacity style={styles.avatar} onPress={() => router.push('/(tabs)/profile' as any)} testID="home-profile" accessibilityLabel={t('Profile')}>
          <Text style={styles.avatarTxt}>{initials}</Text>
        </TouchableOpacity>
      </>} />
      <View style={styles.body}>
        <View style={styles.col}>
          {/* pt.432 — today's punch-in status (hidden for BioTime-only staff) */}
          <View style={styles.punch}>{deferReady ? <PunchCard strip /> : <View style={{ height: 8 }} />}</View>
          {/* pt.401 / pt.322 — app update and password go-live nudges */}
          <AppUpdateBanner employeeId={user?.employee_id} />
          <PasswordGoLiveBanner employeeId={user?.employee_id} />
          <TextInput style={styles.search} value={q} onChangeText={setQ} placeholder={t('Search a module')} placeholderTextColor={UI.muted} testID="home-search" />

          <Text style={styles.h2}>{needle ? t('Results') : t('Modules')}</Text>
          {!a.loaded && !a.error ? (
            <View style={styles.box} testID="modules-loading">
              <ActivityIndicator size="small" color={UI.accent} />
              <Text style={styles.boxTxt}>{a.attempt > 1 ? t('Server is slow — retrying ({n}/3)…', { n: a.attempt }) : t('Loading modules…')}</Text>
            </View>
          ) : !a.loaded && a.error ? (
            <View style={styles.box} testID="modules-error">
              <Text style={[styles.boxTxt, { color: '#B91C1C', fontWeight: '700' }]}>{t("Couldn't load your modules")}</Text>
              <TouchableOpacity onPress={() => a.reload()} style={styles.retry} testID="modules-retry-btn"><Text style={styles.retryTxt}>{t('Retry')}</Text></TouchableOpacity>
            </View>
          ) : needle ? (
            found.length ? <TileGrid testID="home-results" items={found.map((f) => ({ key: f.key, label: f.label, icon: f.icon, onPress: () => router.push(f.route as any) }))} />
              : <View style={styles.box}><Text style={styles.boxTxt}>{t('Nothing matches your search.')}</Text></View>
          ) : tileGroups.length === 0 ? (
            <View style={styles.box} testID="modules-empty"><Text style={styles.boxTxt}>{t('No modules are enabled for you yet. Your admin controls this in the Permission Center.')}</Text></View>
          ) : (
            <>
              {a.error && (
                <TouchableOpacity onPress={() => a.reload()} style={styles.stale} testID="modules-stale-notice">
                  <Text style={styles.staleTxt}>{t("Couldn't refresh your modules — showing the last known list. Tap to retry.")}</Text>
                </TouchableOpacity>
              )}
              <TileGrid testID="home-tiles" items={tileGroups.map((g) => ({ key: g.group.key, label: t(g.group.title), icon: g.group.icon, badge: badge(g.group.key), onPress: () => openGroup(g), testID: `home-tile-${g.group.key}` }))} />
            </>
          )}

          {/* Tasks phase 1 — what needs me today (stays on Home) */}
          {deferReady && !needle && <View style={{ marginTop: 18 }}><MyWorkCard tiles /></View>}
          {/* cards whose module tile this person does not have stay here, so nothing they saw before is lost */}
          {deferReady && !needle && homeCards.length > 0 && <GroupCards ids={homeCards} access={{ user, hasModule: a.hasModule }} />}

          {!needle && celebrations && celebrations.total_celebrations > 0 && (
            <View style={styles.celeb} testID="home-celebrations">
              <Ionicons name="gift-outline" size={26} color={UI.gold} />
              <View style={{ flex: 1 }}>
                <Text style={styles.celebTitle}>{t("Today's celebrations")}</Text>
                {celebrations.birthdays?.map((b: any, i: number) => <Text key={`b-${i}`} style={styles.celebItem}>🎂 {b.name} - {b.message}</Text>)}
                {celebrations.work_anniversaries?.map((w: any, i: number) => <Text key={`w-${i}`} style={styles.celebItem}>🏆 {w.name} - {w.message}</Text>)}
                {celebrations.wedding_anniversaries?.map((w: any, i: number) => <Text key={`wd-${i}`} style={styles.celebItem}>💒 {w.name} - {w.message}</Text>)}
              </View>
            </View>
          )}
          {/* pt.425 — phone alerts opt-in (hidden once on / blocked / unsupported) */}
          {!needle && <View style={{ marginTop: 14 }}><PushAlertsCard compact tiles showPrefsLink={false} /></View>}
          {/* the language switch (it used to sit in the My work card) */}
          <View style={styles.lang}><Text style={styles.langTxt}>{t('Language')}</Text><LanguageSwitch /></View>
        </View>
      </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: UI.page },
  body: { paddingHorizontal: 16, marginTop: -30 },
  col: { width: '100%', maxWidth: UI.maxWidth, alignSelf: 'center' },
  punch: { marginBottom: 12 },
  avatar: { width: 40, height: 40, borderRadius: 20, backgroundColor: 'rgba(255,255,255,0.14)', borderWidth: 1, borderColor: UI.pillBorder, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  lang: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, marginTop: 22 },
  langTxt: { color: UI.muted, fontSize: 13 },
  search: { backgroundColor: UI.tile, borderWidth: 1, borderColor: UI.tileBorder, borderRadius: 12, paddingHorizontal: 14, minHeight: 46, fontSize: 15, color: UI.ink, marginTop: 4 },
  h2: { color: UI.ink, fontSize: 16, fontWeight: '800', marginTop: 20, marginBottom: 10 },
  box: { backgroundColor: UI.tile, borderRadius: 14, borderWidth: 1, borderColor: UI.tileBorder, padding: 22, alignItems: 'center', gap: 10 },
  boxTxt: { color: UI.muted, fontSize: 13.5, textAlign: 'center' },
  retry: { backgroundColor: UI.accent, borderRadius: 10, paddingHorizontal: 22, minHeight: 44, justifyContent: 'center' },
  retryTxt: { color: '#fff', fontWeight: '700' },
  stale: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 10, padding: 10, marginBottom: 10 },
  staleTxt: { color: '#92400E', fontSize: 12.5 },
  celeb: { flexDirection: 'row', gap: 12, backgroundColor: UI.tile, borderRadius: 14, borderWidth: 1, borderColor: UI.tileBorder, padding: 14, marginTop: 14 },
  celebTitle: { color: UI.ink, fontSize: 15, fontWeight: '800', marginBottom: 6 },
  celebItem: { color: UI.ink, fontSize: 13, marginBottom: 3 },
});
