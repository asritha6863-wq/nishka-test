import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, Modal, ActivityIndicator, RefreshControl, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, usePathname, useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { useTaskBadgeStore } from '../../store/taskBadgeStore';
import { useT } from '../../i18n';
import { MyTasks, Task, TaskFilters, TimeEntry, tasksApi, workApi, errText, hm } from '../../services/tasksApi';
import { TaskCard } from '../../components/tasks/TaskCard';
import { TaskDetail } from '../../components/tasks/TaskDetail';
import { CreateTask } from '../../components/tasks/CreateTask';
import { KanbanBoard } from '../../components/tasks/KanbanBoard';
import { RecurringList } from '../../components/tasks/RecurringList';
import { CalendarView } from '../../components/tasks/CalendarView';
import { TimesheetView } from '../../components/tasks/TimesheetView';
import { ReportsView } from '../../components/tasks/ReportsView';

/** Tasks (phase 1): My Tasks (Today / Overdue / Upcoming …) and a filtered list. The server limits every list to what
 *  the signed-in person may see (own · team + branch · everything for Admin / HR). */
const MY_TABS: { key: keyof Omit<MyTasks, 'counts' | 'today_date'>; label: string; empty: string }[] = [
  { key: 'today', label: 'Today', empty: 'Nothing due today.' },
  { key: 'overdue', label: 'Overdue', empty: 'Nothing overdue. Well done.' },
  { key: 'upcoming', label: 'Upcoming', empty: 'Nothing coming up.' },
  { key: 'in_review', label: 'In review', empty: 'Nothing waiting for review.' },
  { key: 'following', label: 'Following', empty: 'You are not following any open task.' },
  { key: 'done_today', label: 'Done today', empty: 'Nothing finished yet today.' },
];
type FilterKey = 'status' | 'priority' | 'branch_id' | 'assignee';
const PAGE = 100;

export default function TasksScreen() {
  const user = useAuthStore(s => s.user);
  const myId = String(user?.employee_id || '');
  const router = useRouter();
  const { t: tr } = useT();
  const pathname = usePathname();
  // /tasks?open=ID (in-app links) or /task/ID (alerts and links that start the app: a page of its own, not a hidden tab)
  const raw = useLocalSearchParams<{ tab?: string; open?: string; view?: string; filter?: string; task_id?: string }>();
  const params = { ...raw, open: raw.open || raw.task_id };
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const unreadIds = useTaskBadgeStore(s => s.unreadIds);

  type View4 = 'my' | 'list' | 'board' | 'calendar' | 'repeat' | 'time' | 'reports';   // Projects removed by the owner
  const [view, setView] = useState<View4>((['list', 'board', 'calendar', 'repeat', 'time', 'reports'] as string[]).includes(String(params.view)) ? (params.view as View4) : 'my');
  // the timer that is running for me (one at a time), shown as a bar on every Tasks view
  const [timer, setTimer] = useState<{ running: boolean; entry?: TimeEntry; minutes?: number } | null>(null);
  const [timerAt, setTimerAt] = useState(Date.now());
  const loadTimer = useCallback(() => { workApi.timer().then(r => { setTimer(r); setTimerAt(Date.now()); }).catch(() => {}); }, []);
  useEffect(() => { loadTimer(); const i = setInterval(loadTimer, 30000); return () => clearInterval(i); }, [loadTimer]);
  const [, setNowTick] = useState(0);
  useEffect(() => { if (!timer?.running) return; const i = setInterval(() => setNowTick(x => x + 1), 15000); return () => clearInterval(i); }, [timer?.running]);
  const timerMin = (timer?.minutes || 0) + Math.floor((Date.now() - timerAt) / 60000);
  const [reloadKey, setReloadKey] = useState(0);
  const [subParent, setSubParent] = useState<{ task_id: string; title: string } | null>(null);
  const [banner, setBanner] = useState('');
  const [tab, setTab] = useState<string>(MY_TABS.some(t => t.key === params.tab) ? String(params.tab) : 'today');
  const [mine, setMine] = useState<MyTasks | null>(null);
  const [filters, setFilters] = useState<TaskFilters | null>(null);
  const [people, setPeople] = useState<Record<string, string>>({});
  const [rows, setRows] = useState<Task[]>([]);
  const [total, setTotal] = useState(0);
  const [today, setToday] = useState<string>('');
  const [q, setQ] = useState('');
  const [f, setF] = useState<Partial<Record<FilterKey, string>>>({});
  const [picker, setPicker] = useState<FilterKey | null>(null);
  const [loading, setLoading] = useState(true);
  const [listLoading, setListLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [openId, setOpenId] = useState<string | null>(params.open ? String(params.open) : null);
  const [creating, setCreating] = useState(false);

  // a link like /tasks?open=TASK-1 (notification, Home card) opens that task
  useEffect(() => { if (params.open) setOpenId(String(params.open)); }, [params.open]);
  useEffect(() => { if (params.tab && MY_TABS.some(t => t.key === params.tab)) { setView('my'); setTab(String(params.tab)); } }, [params.tab]);

  const nameOf = useCallback((id: string) => people[id] || id, [people]);

  const loadMine = useCallback(async () => {
    try { const d = await tasksApi.mine(); setMine(d); setToday(d.today_date); setError(''); }
    catch (e) { setError(errText(e, 'Your tasks could not be loaded.')); }
  }, []);
  const loadList = useCallback(async (more = false) => {
    setListLoading(true);
    try {
      const d = await tasksApi.list({ search: q.trim() || undefined, status: f.status, priority: f.priority, branch_id: f.branch_id,
        assignee: f.assignee, include_closed: f.status ? undefined : false, skip: more ? rows.length : 0, limit: PAGE });
      setRows(more ? [...rows, ...d.tasks] : d.tasks); setTotal(d.total); setToday(d.today); setError('');
    } catch (e) { setError(errText(e, 'The task list could not be loaded.')); }
    finally { setListLoading(false); }
  }, [q, f, rows]);

  const loadAll = useCallback(async () => {
    await Promise.all([
      loadMine(),
      tasksApi.filters().then(setFilters).catch(() => {}),
      api.get('/users').then(r => {
        const map: Record<string, string> = {};
        (r.data || []).forEach((u: any) => { if (u?.employee_id) map[u.employee_id] = u.name || u.employee_id; });
        setPeople(p => ({ ...map, ...p }));
      }).catch(() => {}),
    ]);
    if (myId) useTaskBadgeStore.getState().fetchUnread(myId);
    setLoading(false); setRefreshing(false);
  }, [loadMine, myId]);
  useEffect(() => { loadAll(); }, [loadAll]);
  useEffect(() => { // names the filter bar already knows (people outside /users still get a name)
    if (filters?.assignees?.length) setPeople(p => ({ ...Object.fromEntries(filters.assignees.map(a => [a.employee_id, a.name])), ...p }));
  }, [filters]);

  // the list reloads when filters change, and 300 ms after typing stops
  const firstList = useRef(true);
  useEffect(() => {
    if (view !== 'list') return;
    const t = setTimeout(() => loadList(false), firstList.current ? 0 : 300);
    firstList.current = false;
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, q, f]);

  const refresh = () => { setRefreshing(true); loadAll(); if (view === 'list') loadList(false); setReloadKey(k => k + 1); };
  const changed = () => {
    loadMine(); loadTimer(); if (view === 'list') loadList(false);
    if (['calendar', 'time', 'reports'].includes(view)) setReloadKey(k => k + 1);
    if (view === 'board' || view === 'repeat') setReloadKey(k => k + 1);
    if (myId) useTaskBadgeStore.getState().fetchUnread(myId);
  };
  useEffect(() => { if (!banner) return; const t = setTimeout(() => setBanner(''), 5000); return () => clearTimeout(t); }, [banner]);
  const closeDetail = () => {
    setOpenId(null);
    if (raw.task_id) return;   // on /task/ID the list stays on screen under the closed task
    if (raw.open) router.setParams({ open: undefined } as any);
  };

  const scopeName = filters?.scope === 'all' ? 'All tasks' : filters?.scope === 'team' ? 'Team tasks' : 'My list';
  const counts = mine?.counts || {};
  const shown: Task[] = (mine && (mine as any)[tab]) || [];
  const filterOpts = useMemo(() => ({
    status: (filters?.statuses || []).map(s => ({ v: s.key, l: s.label })),
    priority: (filters?.priorities || ['low', 'medium', 'high', 'critical']).map(p => ({ v: p, l: p[0].toUpperCase() + p.slice(1) })),
    branch_id: (filters?.branches || []).map(b => ({ v: b, l: b })),
    assignee: (filters?.assignees || []).map(a => ({ v: a.employee_id, l: `${a.name} (#${a.employee_id})` })),
  }), [filters]);
  const filterLabel: Record<FilterKey, string> = { status: 'Status', priority: 'Priority', branch_id: 'Branch', assignee: 'Assignee' };
  const chipValue = (k: FilterKey) => {
    const v = f[k];
    if (!v) return filterLabel[k];
    return filterOpts[k].find(o => o.v === v)?.l.replace(/ \(#.*\)$/, '') || v;
  };
  const showFilter = (k: FilterKey) => (k === 'branch_id' || k === 'assignee') ? filters?.scope !== 'own' && filterOpts[k].length > 0 : true;

  if (loading) {
    return <SafeAreaView style={s.screen}><View style={s.center}><ActivityIndicator size="large" color={Colors.primary} /><Text style={s.muted}>Loading tasks…</Text></View></SafeAreaView>;
  }
  return (
    <SafeAreaView style={s.screen} edges={['top']}>
      <View style={[s.wrap, wide && s.wrapWide]}>
        <View style={s.header}>
          {pathname !== '/tasks' ? (   // /task and /task/ID have no tab bar: give a way back
            <TouchableOpacity onPress={() => (router.canGoBack() ? router.back() : router.replace('/' as any))} style={s.back} testID="tasks-home" accessibilityLabel="Back">
              <Ionicons name="chevron-back" size={24} color={Colors.primary} />
            </TouchableOpacity>
          ) : null}
          <View style={{ flex: 1 }}>
            <Text style={s.h1} testID="tasks-header">{tr("Tasks")}</Text>
            <Text style={s.sub}>{counts.overdue ? tr('{n} overdue · ', { n: counts.overdue }) : ''}{tr('{n} due today · {m} upcoming', { n: counts.today || 0, m: counts.upcoming || 0 })}</Text>
          </View>
          {filters?.can_create && (
            <TouchableOpacity style={s.create} onPress={() => setCreating(true)} testID="tasks-create" accessibilityLabel="New task">
              <Ionicons name="add" size={20} color="#fff" /><Text style={s.createTxt}>{tr("New task")}</Text>
            </TouchableOpacity>
          )}
        </View>

        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.switchScroll} contentContainerStyle={[s.switch, wide && { flexGrow: 1 }]} accessibilityRole="tablist">
          {([['my', 'My Tasks'], ['list', scopeName], ['board', 'Board'], ['calendar', 'Calendar'],
             ['repeat', 'Repeating'], ['time', 'Timesheet'], ['reports', 'Reports']] as [View4, string][]).map(([k, l]) => (
            <TouchableOpacity key={k} style={[s.switchBtn, wide && { flex: 1 }, view === k && s.switchOn]} onPress={() => setView(k)} testID={`tasks-view-${k}`}
              accessibilityRole="tab" accessibilityState={{ selected: view === k }}>
              <Text style={[s.switchTxt, view === k && s.switchOnTxt]} numberOfLines={1}>{tr(l)}</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
        {timer?.running && timer.entry ? (
          <View style={s.timerBar} testID="tasks-timer-bar">
            <Ionicons name="timer-outline" size={18} color="#fff" />
            <TouchableOpacity style={{ flex: 1 }} onPress={() => setOpenId(timer.entry!.task_id)} testID="tasks-timer-open">
              <Text style={s.timerTxt} numberOfLines={1}>{timer.entry.task_title || timer.entry.task_id} · {hm(timerMin)}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={s.timerStop} onPress={async () => { try { await workApi.stopTimer(); } catch {} loadTimer(); changed(); }} testID="tasks-timer-stop">
              <Text style={s.timerStopTxt}>{tr('Stop')}</Text>
            </TouchableOpacity>
          </View>
        ) : null}
        {banner ? <Text style={s.banner} testID="tasks-banner">{banner}</Text> : null}

        {['repeat', 'time', 'reports'].includes(view) ? null : view === 'my' ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.tabs} contentContainerStyle={s.tabsIn}>
            {MY_TABS.map(t => (
              <TouchableOpacity key={t.key} style={[s.tab, tab === t.key && s.tabOn, t.key === 'overdue' && (counts.overdue || 0) > 0 && tab !== t.key && s.tabWarn]}
                onPress={() => setTab(t.key)} testID={`tasks-tab-${t.key}`}>
                <Text style={[s.tabTxt, tab === t.key && s.tabOnTxt, t.key === 'overdue' && (counts.overdue || 0) > 0 && tab !== t.key && { color: '#C62828' }]}>
                  {tr(t.label)}{counts[t.key] ? ` ${counts[t.key]}` : ''}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        ) : (
          <View>
            <View style={s.search}>
              <Ionicons name="search" size={18} color="#9A8A90" />
              <TextInput style={s.searchIn} value={q} onChangeText={setQ} placeholder="Search by title, ID or description" testID="tasks-search" returnKeyType="search" />
              {q ? <TouchableOpacity onPress={() => setQ('')} accessibilityLabel="Clear search"><Ionicons name="close-circle" size={18} color="#9A8A90" /></TouchableOpacity> : null}
            </View>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.tabsIn} style={s.tabs}>
              {(['status', 'priority', 'branch_id', 'assignee'] as FilterKey[]).filter(showFilter)
                .filter(k => !((view === 'board' || view === 'calendar') && k === 'status') && !(view === 'calendar' && k === 'priority')).map(k => (
                <TouchableOpacity key={k} style={[s.tab, !!f[k] && s.tabOn]} onPress={() => setPicker(k)} testID={`tasks-filter-${k}`}>
                  <Text style={[s.tabTxt, !!f[k] && s.tabOnTxt]}>{chipValue(k)} ▾</Text>
                </TouchableOpacity>
              ))}
              {Object.values(f).some(Boolean) && (
                <TouchableOpacity style={s.tab} onPress={() => setF({})} testID="tasks-filter-clear"><Text style={[s.tabTxt, { color: Colors.primary }]}>Clear</Text></TouchableOpacity>
              )}
            </ScrollView>
          </View>
        )}

        {error ? <TouchableOpacity onPress={refresh} style={s.errBox}><Text style={s.errTxt}>{error} Tap to try again.</Text></TouchableOpacity> : null}

        {view === 'board' ? (
          <KanbanBoard params={{ search: q.trim() || undefined, priority: f.priority, branch_id: f.branch_id, assignee: f.assignee }}
            nameOf={nameOf} onOpen={setOpenId} reloadKey={reloadKey} onChanged={() => { loadMine(); if (myId) useTaskBadgeStore.getState().fetchUnread(myId); }} />
        ) : view === 'calendar' ? (
          <CalendarView params={{ assignee: f.assignee, branch_id: f.branch_id }} nameOf={nameOf} onOpenTask={setOpenId} reloadKey={reloadKey} />
        ) : view === 'time' ? (
          <TimesheetView myId={myId} onOpenTask={setOpenId} reloadKey={reloadKey} />
        ) : view === 'reports' ? (
          <ReportsView branch={f.branch_id} reloadKey={reloadKey} />
        ) : view === 'repeat' ? (
          <RecurringList nameOf={nameOf} isAdmin={filters?.scope === 'all'} reloadKey={reloadKey} onChanged={loadMine}
            onNew={filters?.can_create ? () => { setSubParent(null); setCreating(true); } : undefined} />
        ) : (
        <ScrollView style={{ flex: 1 }} contentContainerStyle={s.listIn} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} />}>
          {view === 'my' ? (
            shown.length === 0 ? <Empty text={MY_TABS.find(t => t.key === tab)?.empty || 'No tasks.'} /> : (
              <View style={wide ? s.gridWide : undefined}>
                {shown.map(t => (
                  <View key={t.task_id} style={wide ? s.cell : undefined}>
                    <TaskCard task={t} today={today} nameOf={nameOf} onPress={() => setOpenId(t.task_id)} unread={unreadIds.includes(t.task_id)} />
                  </View>
                ))}
              </View>
            )
          ) : (
            <>
              <Text style={s.count} testID="tasks-list-count">{listLoading && !rows.length ? 'Loading…' : `${total} task${total === 1 ? '' : 's'}${!f.status ? ' (open)' : ''}`}</Text>
              {rows.length === 0 && !listLoading ? <Empty text="No tasks match these filters." /> : (
                <View style={wide ? s.gridWide : undefined}>
                  {rows.map(t => (
                    <View key={t.task_id} style={wide ? s.cell : undefined}>
                      <TaskCard task={t} today={today} nameOf={nameOf} onPress={() => setOpenId(t.task_id)} unread={unreadIds.includes(t.task_id)} />
                    </View>
                  ))}
                </View>
              )}
              {rows.length < total && (
                <TouchableOpacity style={s.more} onPress={() => loadList(true)} disabled={listLoading} testID="tasks-load-more">
                  {listLoading ? <ActivityIndicator color={Colors.primary} /> : <Text style={s.moreTxt}>Show more ({total - rows.length} left)</Text>}
                </TouchableOpacity>
              )}
            </>
          )}
          <View style={{ height: 90 }} />
        </ScrollView>
        )}
      </View>

      {/* filter options */}
      <Modal visible={!!picker} transparent animationType="fade" onRequestClose={() => setPicker(null)}>
        <TouchableOpacity style={s.sheetBg} activeOpacity={1} onPress={() => setPicker(null)}>
          <View style={[s.sheet, wide && s.sheetWide]}>
            <Text style={s.sheetH}>{picker ? filterLabel[picker] : ''}</Text>
            <ScrollView style={{ maxHeight: 420 }}>
              {picker && [{ v: '', l: `Any ${filterLabel[picker].toLowerCase()}` }, ...filterOpts[picker]].map(o => (
                <TouchableOpacity key={o.v || 'any'} style={s.sheetRow} onPress={() => { setF(prev => ({ ...prev, [picker]: o.v || undefined })); setPicker(null); }} testID={`tasks-opt-${picker}-${o.v || 'any'}`}>
                  <Text style={[s.sheetTxt, (f[picker] || '') === o.v && { color: Colors.primary, fontWeight: '800' }]}>{o.l}</Text>
                  {(f[picker] || '') === o.v && <Ionicons name="checkmark" size={18} color={Colors.primary} />}
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        </TouchableOpacity>
      </Modal>

      <TaskDetail taskId={creating ? null : openId} today={today} nameOf={nameOf} myId={myId} onClose={closeDetail} onChanged={changed}
        onOpenTask={(id) => setOpenId(id)}
        onAddSubtask={(p) => { setSubParent({ task_id: p.task_id, title: p.title }); setCreating(true); }} />
      <CreateTask visible={creating} onClose={() => { setCreating(false); setSubParent(null); }} myId={myId} canAssignOthers={!!filters?.can_assign_others}
        parent={subParent}
        everyone={Object.entries(people).map(([employee_id, name]) => ({ employee_id, name })).sort((a, b) => a.name.localeCompare(b.name))}
        onCreated={(id, msg) => {
          const back = subParent?.task_id;
          setCreating(false); setSubParent(null); changed(); setReloadKey(k => k + 1);
          if (msg) setBanner(msg);
          if (back) setOpenId(back); else if (id) setOpenId(id);
        }} />
    </SafeAreaView>
  );
}

const Empty = ({ text }: { text: string }) => (
  <View style={s.empty}><Ionicons name="checkmark-done-outline" size={44} color="#D9C6CC" /><Text style={s.muted}>{text}</Text></View>
);

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: Colors.background },
  wrap: { flex: 1, width: '100%' as any },
  wrapWide: { maxWidth: 1100, alignSelf: 'center', paddingHorizontal: 12 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingTop: 14, paddingBottom: 8, gap: 10 },
  h1: { fontSize: 26, fontWeight: '800', color: Colors.deepPlum },
  back: { width: 40, height: 44, alignItems: 'center', justifyContent: 'center', marginLeft: -8 },
  sub: { fontSize: 13, color: '#7A6A70', marginTop: 2 },
  create: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primary, paddingHorizontal: 14, minHeight: 44, borderRadius: 12 },
  createTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  switchScroll: { flexGrow: 0, marginHorizontal: 16, marginBottom: 8 },
  switch: { flexDirection: 'row', backgroundColor: '#F1E6E9', borderRadius: 12, padding: 3 },
  switchBtn: { minHeight: 40, paddingHorizontal: 14, alignItems: 'center', justifyContent: 'center', borderRadius: 10 },
  timerBar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 16, marginBottom: 8, backgroundColor: '#C62828', borderRadius: 10, paddingLeft: 12, paddingRight: 4, minHeight: 44 },
  timerTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  timerStop: { backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 14, minHeight: 36, justifyContent: 'center' },
  timerStopTxt: { color: '#C62828', fontWeight: '800' },
  switchOn: { backgroundColor: '#fff' },
  switchTxt: { fontSize: 13, fontWeight: '700', color: '#7A6A70' },
  banner: { marginHorizontal: 16, marginBottom: 6, backgroundColor: Colors.deepPlum, color: '#fff', borderRadius: 10, padding: 10, fontSize: 13, overflow: 'hidden' },
  switchOnTxt: { color: Colors.primary },
  tabs: { maxHeight: 52, flexGrow: 0 },
  tabsIn: { paddingHorizontal: 16, gap: 8, paddingVertical: 6, alignItems: 'center' },
  tab: { paddingHorizontal: 14, minHeight: 38, justifyContent: 'center', borderRadius: 19, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1' },
  tabOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  tabWarn: { borderColor: '#F2B8B8' },
  tabTxt: { fontSize: 13, fontWeight: '700', color: '#7A6A70' },
  tabOnTxt: { color: '#fff' },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 16, backgroundColor: '#fff', borderRadius: 12, paddingHorizontal: 12, borderWidth: 1, borderColor: '#EADDE1', minHeight: 44 },
  searchIn: { flex: 1, fontSize: 14, color: Colors.deepPlum, paddingVertical: 10 },
  errBox: { marginHorizontal: 16, marginTop: 6, backgroundColor: '#FDECEC', borderRadius: 10, padding: 10 },
  errTxt: { color: '#B71C1C', fontSize: 13 },
  listIn: { paddingHorizontal: 16, paddingTop: 6 },
  gridWide: { flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -5 },
  cell: { width: '50%' as any, paddingHorizontal: 5 },
  count: { fontSize: 12, color: '#7A6A70', marginBottom: 8, fontWeight: '600' },
  empty: { alignItems: 'center', paddingTop: 50, gap: 10 },
  muted: { color: '#7A6A70', fontSize: 14, textAlign: 'center' },
  more: { minHeight: 46, alignItems: 'center', justifyContent: 'center', borderRadius: 12, borderWidth: 1, borderColor: Colors.primaryLighter, backgroundColor: '#fff', marginTop: 4 },
  moreTxt: { color: Colors.primary, fontWeight: '700' },
  sheetBg: { flex: 1, backgroundColor: 'rgba(43,15,24,0.4)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 30 },
  sheetWide: { alignSelf: 'center', width: 420, borderRadius: 16, marginBottom: '20%' as any },
  sheetH: { fontSize: 16, fontWeight: '800', color: Colors.deepPlum, marginBottom: 8 },
  sheetRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 46, borderBottomWidth: 1, borderBottomColor: '#F8EEF1' },
  sheetTxt: { fontSize: 14, color: Colors.deepPlum },
});
