import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import Colors from '../../constants/Colors';
import { Task, STATUS_COLOR, STATUS_LABEL, PRIORITY_COLOR, dueText } from '../../services/tasksApi';

/** One task in a list: status stripe, title, status / priority / due date, and who it is with. */
export function TaskCard({ task, today, nameOf, onPress, compact, unread }: {
  task: Task; today?: string; nameOf: (id: string) => string; onPress: () => void; compact?: boolean; unread?: boolean;
}) {
  const sc = STATUS_COLOR[task.status] || '#999';
  const pc = PRIORITY_COLOR[task.priority] || '#999';
  const due = dueText(task.due_date, today, task.is_overdue);
  const subs = task.subtasks || [];
  const done = subs.filter(s => s.completed).length;
  const who = (task.assignees || (Array.isArray(task.assigned_to) ? task.assigned_to : [task.assigned_to])).filter(Boolean).map(nameOf).join(', ');
  return (
    <TouchableOpacity style={[s.card, compact && s.compact]} onPress={onPress} activeOpacity={0.75} testID={`task-card-${task.task_id}`}
      accessibilityRole="button" accessibilityLabel={`${task.title}, ${STATUS_LABEL[task.status]}${due ? ', ' + due : ''}`}>
      <View style={[s.stripe, { backgroundColor: task.is_overdue ? '#C62828' : sc }]} />
      <View style={s.body}>
        {task.parent_title ? <Text style={s.parent} numberOfLines={1}>↳ Subtask of {task.parent_title}</Text> : null}
        <View style={s.top}>
          <Text style={s.title} numberOfLines={2}>{task.title}</Text>
          {task.series_id ? <Text style={s.repeat} accessibilityLabel="Repeating task">↻</Text> : null}
          {unread && <View style={s.dot} accessibilityLabel="New comments" />}
        </View>
        <View style={s.meta}>
          <View style={[s.pill, { backgroundColor: sc + '1A' }]}><Text style={[s.pillTxt, { color: sc }]}>{STATUS_LABEL[task.status]}</Text></View>
          <View style={[s.pill, { backgroundColor: pc + '14' }]}><Text style={[s.pillTxt, { color: pc, textTransform: 'capitalize' }]}>{task.priority}</Text></View>
          {due && <Text style={[s.due, task.is_overdue && s.overdue]}>{due}</Text>}
          {subs.length > 0 && <Text style={s.small}>{done}/{subs.length} checked</Text>}
          {(task.open_children || 0) > 0 && <Text style={s.small}>{task.open_children} open subtask{task.open_children === 1 ? '' : 's'}</Text>}
          {(task.attachments || []).length > 0 && <Text style={s.small}>{(task.attachments || []).length} files</Text>}
        </View>
        {!compact && (who || task.branch_id) ? (
          <Text style={s.who} numberOfLines={1}>{who}{task.branch_id ? `${who ? ' · ' : ''}${task.branch_id}` : ''}</Text>
        ) : null}
      </View>
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  card: { flexDirection: 'row', backgroundColor: Colors.cardBackground, borderRadius: 12, marginBottom: 10, overflow: 'hidden', borderWidth: 1, borderColor: '#F0E4E7' },
  compact: { marginBottom: 8 },
  stripe: { width: 4 },
  body: { flex: 1, paddingVertical: 12, paddingHorizontal: 14 },
  top: { flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  title: { flex: 1, fontSize: 15, fontWeight: '700', color: Colors.deepPlum, lineHeight: 20 },
  dot: { width: 9, height: 9, borderRadius: 5, backgroundColor: Colors.primary, marginTop: 5 },
  parent: { fontSize: 11.5, color: '#9A8A90', marginBottom: 2, fontWeight: '600' },
  repeat: { fontSize: 15, color: Colors.primary, fontWeight: '800', marginTop: 1 },
  meta: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginTop: 6 },
  pill: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 6 },
  pillTxt: { fontSize: 11.5, fontWeight: '700' },
  due: { fontSize: 12, color: '#7A6A70', fontWeight: '600' },
  overdue: { color: '#C62828', fontWeight: '800' },
  small: { fontSize: 11.5, color: '#9A8A90' },
  who: { fontSize: 12, color: '#7A6A70', marginTop: 6 },
});
