import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { MyTasks, Task, tasksApi, STATUS_COLOR, STATUS_LABEL } from '../../services/tasksApi';
import { useT } from '../../i18n';

/** Home: "My tasks today" — counts for today / overdue / in review and the first few tasks. One tap opens Tasks. */
export function TasksTodayCard({ flat }: { flat?: boolean }) {
  const router = useRouter();
  const [data, setData] = useState<MyTasks | null>(null);
  const [failed, setFailed] = useState(false);
  const { t } = useT();
  const tr = t;
  const load = useCallback(() => { tasksApi.mine().then(d => { setData(d); setFailed(false); }).catch(() => setFailed(true)); }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));   // also refreshes when coming back to Home

  // /task is a page of its own (the hidden "tasks" tab cannot stay open)
  const open = (q = '') => router.push(`/task${q}` as any);
  const list: Task[] = data ? [...data.overdue, ...data.today].slice(0, 3) : [];
  const c = data?.counts || {};
  return (
    <View style={[s.card, flat && s.flat]} testID="tasks-today-card">
      <View style={s.head}>
        <Ionicons name="checkbox-outline" size={20} color={Colors.primary} />
        <Text style={s.title}>{t("My tasks today")}</Text>
        <TouchableOpacity onPress={() => open()} testID="tasks-today-open" accessibilityLabel="Open Tasks"><Text style={s.link}>{t("Open →")}</Text></TouchableOpacity>
      </View>
      {!data && !failed && <ActivityIndicator color={Colors.primary} style={{ marginVertical: 12 }} />}
      {failed && <TouchableOpacity onPress={load}><Text style={s.muted}>{t("Could not load your tasks. Tap to try again.")}</Text></TouchableOpacity>}
      {data && (
        <>
          <View style={s.stats}>
            <Stat n={c.today || 0} label={t("Due today")} color={Colors.primary} onPress={() => open('?tab=today')} testID="tasks-today-n-today" />
            <Stat n={c.overdue || 0} label={t("Overdue")} color="#C62828" onPress={() => open('?tab=overdue')} testID="tasks-today-n-overdue" />
            <Stat n={c.in_review || 0} label={t("In review")} color="#7C3AED" onPress={() => open('?tab=in_review')} testID="tasks-today-n-review" />
            <Stat n={c.done_today || 0} label={t("Done today")} color="#2E7D32" onPress={() => open('?tab=done_today')} testID="tasks-today-n-done" />
          </View>
          {list.length === 0 ? (
            <Text style={s.muted}>{(c.upcoming || 0) > 0 ? t('Nothing due today. {n} coming up.', { n: c.upcoming }) : t('Nothing due today.')}</Text>
          ) : list.map(t => (
            <TouchableOpacity key={t.task_id} style={s.row} onPress={() => open(`/${encodeURIComponent(t.task_id)}`)} testID={`tasks-today-${t.task_id}`}>
              <View style={[s.dot, { backgroundColor: t.is_overdue ? '#C62828' : STATUS_COLOR[t.status] }]} />
              <Text style={s.rowTxt} numberOfLines={1}>{t.title}</Text>
              <Text style={[s.rowTag, t.is_overdue && { color: '#C62828' }]}>{t.is_overdue ? tr('Overdue') : tr(STATUS_LABEL[t.status])}</Text>
            </TouchableOpacity>
          ))}
        </>
      )}
    </View>
  );
}

const Stat = ({ n, label, color, onPress, testID }: { n: number; label: string; color: string; onPress: () => void; testID: string }) => (
  <TouchableOpacity style={s.stat} onPress={onPress} testID={testID} accessibilityLabel={`${n} ${label}`}>
    <Text style={[s.statN, { color }]}>{n}</Text><Text style={s.statL}>{label}</Text>
  </TouchableOpacity>
);

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 16, marginHorizontal: 16, marginBottom: 12, borderWidth: 1, borderColor: '#F0E4E7' },
  flat: { marginHorizontal: 0, marginBottom: 0, borderWidth: 0, borderRadius: 0 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 10 },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.deepPlum },
  link: { color: Colors.primary, fontWeight: '700', fontSize: 13, paddingVertical: 10 },
  stats: { flexDirection: 'row', gap: 6, marginBottom: 8 },
  stat: { flex: 1, alignItems: 'center', paddingVertical: 8, borderRadius: 10, backgroundColor: '#FBF6F7', minHeight: 56 },
  statN: { fontSize: 22, fontWeight: '800' },
  statL: { fontSize: 11.5, color: '#7A6A70', marginTop: 1 },
  muted: { color: '#7A6A70', fontSize: 13, paddingVertical: 6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 40, borderTopWidth: 1, borderTopColor: '#F8EEF1' },
  dot: { width: 8, height: 8, borderRadius: 4 },
  rowTxt: { flex: 1, fontSize: 14, color: Colors.deepPlum, fontWeight: '600' },
  rowTag: { fontSize: 11.5, fontWeight: '700', color: '#7A6A70' },
});
