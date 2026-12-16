import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, Modal, ActivityIndicator, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { DateInput } from '../DateInput';
import { Person, Repeat, TaskPriority, tasksApi, PRIORITY_COLOR, WEEKDAYS, errText } from '../../services/tasksApi';

type Opt = { employee_id: string; name: string };

/** People picker: type to search, tap to add, tap a chip to remove. */
function PeoplePicker({ options, selected, onChange, exclude = [], placeholder, testID }: {
  options: Opt[]; selected: string[]; onChange: (v: string[]) => void; exclude?: string[]; placeholder: string; testID: string;
}) {
  const [q, setQ] = useState('');
  const nameOf = (id: string) => options.find(o => o.employee_id === id)?.name || id;
  const hits = options.filter(o => !selected.includes(o.employee_id) && !exclude.includes(o.employee_id)
    && (!q || o.name.toLowerCase().includes(q.toLowerCase()) || o.employee_id.includes(q))).slice(0, 30);
  return (
    <View>
      {selected.length > 0 && (
        <View style={s.chips}>
          {selected.map(id => (
            <TouchableOpacity key={id} style={[s.chip, s.chipOn]} onPress={() => onChange(selected.filter(x => x !== id))} testID={`${testID}-sel-${id}`} accessibilityLabel={`Remove ${nameOf(id)}`}>
              <Text style={s.chipOnTxt} numberOfLines={1}>{nameOf(id)}</Text><Ionicons name="close" size={12} color="#fff" />
            </TouchableOpacity>
          ))}
        </View>
      )}
      <TextInput style={s.input} placeholder={placeholder} value={q} onChangeText={setQ} testID={`${testID}-search`} />
      {q.length > 0 && (
        <ScrollView style={s.list} keyboardShouldPersistTaps="handled" nestedScrollEnabled>
          {hits.length === 0 ? <Text style={s.none}>No matches</Text> : hits.map(o => (
            <TouchableOpacity key={o.employee_id} style={s.opt} onPress={() => { onChange([...selected, o.employee_id]); setQ(''); }} testID={`${testID}-opt-${o.employee_id}`}>
              <Ionicons name="person-circle-outline" size={18} color="#9A8A90" />
              <Text style={s.optTxt} numberOfLines={1}>{o.name} <Text style={s.small}>#{o.employee_id}</Text></Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}
    </View>
  );
}

type RepeatKind = 'never' | 'daily' | 'weekly' | 'monthly';

export function CreateTask({ visible, onClose, onCreated, myId, canAssignOthers, everyone, parent, project }: {
  visible: boolean; onClose: () => void; onCreated: (taskId?: string, message?: string) => void; myId: string; canAssignOthers: boolean; everyone: Opt[];
  parent?: { task_id: string; title: string } | null;   // set = this form makes a subtask of that task
  project?: { project_id: string; title: string; milestones: { milestone_id: string; title: string }[]; milestone_id?: string | null } | null;
}) {
  const [milestone, setMilestone] = useState<string | null>(null);
  useEffect(() => { if (visible) setMilestone(project?.milestone_id || null); }, [visible, project?.milestone_id]);
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [assignable, setAssignable] = useState<Person[]>([]);
  const [templates, setTemplates] = useState<any[]>([]);
  const [tpl, setTpl] = useState('');
  const [title, setTitle] = useState('');
  const [desc, setDesc] = useState('');
  const [priority, setPriority] = useState<TaskPriority>('medium');
  const [start, setStart] = useState('');
  const [due, setDue] = useState('');
  const [assignees, setAssignees] = useState<string[]>([]);
  const [followers, setFollowers] = useState<string[]>([]);
  const [copies, setCopies] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [repeat, setRepeat] = useState<RepeatKind>('never');
  const [weekdays, setWeekdays] = useState<number[]>([]);
  const [everyOther, setEveryOther] = useState(false);
  const [dom, setDom] = useState('');
  const [endDate, setEndDate] = useState('');

  useEffect(() => {
    if (!visible) return;
    setErr('');
    tasksApi.assignable().then(setAssignable).catch(() => setAssignable([]));
    tasksApi.templates().then(setTemplates).catch(() => setTemplates([]));
  }, [visible]);
  const reset = () => {
    setTpl(''); setTitle(''); setDesc(''); setPriority('medium'); setStart(''); setDue(''); setAssignees([]); setFollowers([]); setCopies(false); setErr('');
    setRepeat('never'); setWeekdays([]); setEveryOther(false); setDom(''); setEndDate('');
  };
  const useTpl = (id: string) => {
    setTpl(id);
    const t = templates.find(x => x.template_id === id);
    if (!t) return;
    setTitle(t.name); setDesc(t.description || ''); setPriority(t.priority || 'medium');
    if (t.is_recurring && !parent) {   // a template such as "Daily opening" or "Inventory check" repeats by itself
      const p = String(t.recurrence_pattern || 'daily');
      setRepeat(p === 'monthly' ? 'monthly' : p === 'daily' ? 'daily' : 'weekly');
      setEveryOther(p === 'biweekly');
    } else setRepeat('never');
  };
  const toggleDay = (d: number) => setWeekdays(w => (w.includes(d) ? w.filter(x => x !== d) : [...w, d].sort()));

  const save = async () => {
    setErr('');
    if (!title.trim()) return setErr('Write a title for the task.');
    if (repeat === 'never' && start && due && start > due) return setErr('The start date is after the due date.');
    if (repeat === 'weekly' && weekdays.length === 0) return setErr('Pick at least one weekday.');
    const domN = dom ? Number(dom) : undefined;
    if (repeat === 'monthly' && dom && !(domN && domN >= 1 && domN <= 31)) return setErr('Day of the month must be 1 to 31.');
    if (repeat !== 'never' && endDate && start && endDate < start) return setErr('The end date is before the start date.');
    const t = tpl ? templates.find(x => x.template_id === tpl) : null;
    const rep: Repeat | null = repeat === 'never' ? null : {
      pattern: repeat, interval: repeat === 'weekly' && everyOther ? 2 : 1,
      weekdays: repeat === 'weekly' ? weekdays : undefined, day_of_month: repeat === 'monthly' ? domN : undefined, end_date: endDate || null,
    };
    setBusy(true);
    try {
      const r = await tasksApi.create({
        title: title.trim(), description: desc.trim() || null, assignees: assignees.length ? assignees : [myId], followers,
        priority, start_date: start || null, due_date: rep ? null : (due || null), category: t?.category || 'general',
        subtasks: t?.subtasks?.length ? t.subtasks.map((x: any) => ({ title: x.title })) : null, tags: t?.tags || null,
        separate_copies: copies, repeat: project ? null : rep, parent_task_id: parent?.task_id || null,
        project_id: project?.project_id || null, milestone_id: project ? milestone : null,
      });
      reset();
      onCreated(r?.task_id || r?.tasks?.[0]?.task_id || undefined, r?.message);
    } catch (e) { setErr(errText(e, 'The task could not be created.')); }
    finally { setBusy(false); }
  };

  const assignOpts: Opt[] = assignable.map(p => ({ employee_id: p.employee_id, name: p.name || p.employee_id }));
  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={[s.bg, wide && s.bgWide]}>
        <View style={[s.box, wide && s.boxWide]} testID="task-create">
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingBottom: 30 }}>
            <View style={s.head}>
              <View style={{ flex: 1 }}>
                <Text style={s.h}>{parent ? 'New subtask' : 'New task'}</Text>
                {parent ? <Text style={s.small} numberOfLines={1} testID="task-new-parent">Part of: {parent.title}</Text> : null}
                {project ? <Text style={s.small} numberOfLines={1} testID="task-new-project">Project: {project.title}</Text> : null}
              </View>
              <TouchableOpacity onPress={onClose} accessibilityLabel="Close"><Ionicons name="close" size={24} color="#7A6A70" /></TouchableOpacity>
            </View>

            {templates.length > 0 && !parent && (
              <Field label="Start from a template (optional)">
                <View style={s.chips}>
                  {[{ template_id: '', name: 'Blank task' }, ...templates].map(t => (
                    <TouchableOpacity key={t.template_id || 'blank'} style={[s.chip, tpl === t.template_id && s.chipOn]} onPress={() => (t.template_id ? useTpl(t.template_id) : setTpl(''))}>
                      <Text style={tpl === t.template_id ? s.chipOnTxt : s.chipTxt}>{t.name}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </Field>
            )}
            <Field label="Title *">
              <TextInput style={s.input} value={title} onChangeText={setTitle} placeholder="What needs to be done?" maxLength={200} testID="task-new-title" />
            </Field>
            <Field label="Description">
              <TextInput style={[s.input, { minHeight: 80, textAlignVertical: 'top' }]} value={desc} onChangeText={setDesc} placeholder="Details, steps or links" multiline testID="task-new-desc" />
            </Field>
            {canAssignOthers ? (
              <Field label={`Assign to ${assignees.length ? `(${assignees.length})` : '(empty = yourself)'}`}>
                <PeoplePicker options={assignOpts} selected={assignees} onChange={setAssignees} placeholder="Search your team or branch" testID="task-assignee" />
              </Field>
            ) : <Text style={s.hint}>This task will be assigned to you.</Text>}
            {assignees.length > 1 && (
              <TouchableOpacity style={s.toggle} onPress={() => setCopies(v => !v)} testID="task-new-copies">
                <Ionicons name={copies ? 'checkbox' : 'square-outline'} size={22} color={copies ? Colors.primary : '#C9B8BE'} />
                <View style={{ flex: 1 }}>
                  <Text style={s.toggleT}>A separate copy for each person</Text>
                  <Text style={s.small}>{copies ? 'Each person gets their own task to finish.' : 'One shared task; everyone sees the same status.'}</Text>
                </View>
              </TouchableOpacity>
            )}
            <Field label="Followers (get updates, cannot change the task)">
              <PeoplePicker options={everyone} selected={followers} onChange={setFollowers} exclude={assignees} placeholder="Search people" testID="task-follower" />
            </Field>
            <Field label="Priority">
              <View style={s.chips}>
                {(['low', 'medium', 'high', 'critical'] as TaskPriority[]).map(p => (
                  <TouchableOpacity key={p} style={[s.chip, priority === p && { backgroundColor: PRIORITY_COLOR[p], borderColor: PRIORITY_COLOR[p] }]} onPress={() => setPriority(p)} testID={`task-new-prio-${p}`}>
                    <Text style={[s.chipTxt, { textTransform: 'capitalize' }, priority === p && { color: '#fff' }]}>{p}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </Field>
            {project && project.milestones.length > 0 && (
              <Field label="Milestone">
                <View style={s.chips}>
                  {[{ milestone_id: '', title: 'No milestone' }, ...project.milestones].map(m => (
                    <TouchableOpacity key={m.milestone_id || 'none'} style={[s.chip, (milestone || '') === m.milestone_id && s.chipOn]}
                      onPress={() => setMilestone(m.milestone_id || null)} testID={`task-new-ms-${m.milestone_id || 'none'}`}>
                      <Text style={(milestone || '') === m.milestone_id ? s.chipOnTxt : s.chipTxt}>{m.title}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </Field>
            )}
            {!parent && !project && (
              <Field label="Repeat">
                <View style={s.chips}>
                  {([['never', 'Does not repeat'], ['daily', 'Daily'], ['weekly', 'Weekly'], ['monthly', 'Monthly']] as [RepeatKind, string][]).map(([k, l]) => (
                    <TouchableOpacity key={k} style={[s.chip, repeat === k && s.chipOn]} onPress={() => setRepeat(k)} testID={`task-new-repeat-${k}`}>
                      <Text style={repeat === k ? s.chipOnTxt : s.chipTxt}>{l}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
                {repeat === 'weekly' && (
                  <>
                    <View style={s.chips}>
                      {WEEKDAYS.map((d, i) => (
                        <TouchableOpacity key={d} style={[s.day, weekdays.includes(i) && s.chipOn]} onPress={() => toggleDay(i)} testID={`task-new-day-${i}`}
                          accessibilityLabel={d} accessibilityState={{ selected: weekdays.includes(i) }}>
                          <Text style={weekdays.includes(i) ? s.chipOnTxt : s.chipTxt}>{d}</Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                    <TouchableOpacity style={s.inlineToggle} onPress={() => setEveryOther(v => !v)} testID="task-new-every-other">
                      <Ionicons name={everyOther ? 'checkbox' : 'square-outline'} size={20} color={everyOther ? Colors.primary : '#C9B8BE'} />
                      <Text style={s.toggleT}>Every other week</Text>
                    </TouchableOpacity>
                  </>
                )}
                {repeat === 'monthly' && (
                  <TextInput style={[s.input, { width: 180 }]} value={dom} onChangeText={v => setDom(v.replace(/\D/g, '').slice(0, 2))} keyboardType="numeric"
                    placeholder="Day of month (1–31)" testID="task-new-dom" />
                )}
                {repeat !== 'never' && <Text style={s.small}>A new task is made on each of these days, due the same day. {repeat === 'monthly' ? 'Day 29–31 falls on the last day in shorter months.' : ''}</Text>}
              </Field>
            )}
            <View style={[s.dates, !wide && width < 420 && { flexDirection: 'column' }]}>
              <View style={{ flex: 1 }}><Field label={repeat === 'never' ? 'Start date' : 'Starts on (empty = today)'}><DateInput style={s.input} value={start} onChangeISO={setStart} testID="task-new-start" /></Field></View>
              {repeat === 'never'
                ? <View style={{ flex: 1 }}><Field label="Due date"><DateInput style={s.input} value={due} onChangeISO={setDue} testID="task-new-due" /></Field></View>
                : <View style={{ flex: 1 }}><Field label="Ends on (optional)"><DateInput style={s.input} value={endDate} onChangeISO={setEndDate} testID="task-new-end" /></Field></View>}
            </View>
            {err ? <Text style={s.err} testID="task-new-error">{err}</Text> : null}
            <TouchableOpacity style={s.save} onPress={save} disabled={busy} testID="task-new-save">
              {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.saveTxt}>{parent ? 'Add subtask' : repeat === 'never' ? 'Create task' : 'Save repeating task'}</Text>}
            </TouchableOpacity>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const Field = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <View style={{ marginBottom: 14 }}><Text style={s.label}>{label}</Text>{children}</View>
);

const s = StyleSheet.create({
  bg: { flex: 1, backgroundColor: 'rgba(43,15,24,0.45)', justifyContent: 'flex-end' },
  bgWide: { justifyContent: 'center', alignItems: 'center', padding: 24 },
  box: { backgroundColor: Colors.background, borderTopLeftRadius: 20, borderTopRightRadius: 20, maxHeight: '94%', paddingHorizontal: 18, paddingTop: 16 },
  boxWide: { width: 640, maxWidth: '100%' as any, borderRadius: 16, maxHeight: '90%' },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 },
  h: { fontSize: 19, fontWeight: '800', color: Colors.deepPlum },
  label: { fontSize: 12, fontWeight: '700', color: '#7A6A70', marginBottom: 6 },
  input: { backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 11, fontSize: 14, color: Colors.deepPlum, borderWidth: 1, borderColor: '#EADDE1' },
  hint: { fontSize: 13, color: '#7A6A70', marginBottom: 14 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 12, minHeight: 36, borderRadius: 18, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1', maxWidth: 260 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 13, fontWeight: '600', color: '#7A6A70' },
  chipOnTxt: { fontSize: 13, fontWeight: '700', color: '#fff' },
  list: { maxHeight: 180, marginTop: 6, borderWidth: 1, borderColor: '#EADDE1', borderRadius: 10, backgroundColor: '#fff' },
  none: { padding: 10, color: '#9A8A90', fontSize: 12 },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 42, paddingHorizontal: 10, borderBottomWidth: 1, borderBottomColor: '#F8EEF1' },
  optTxt: { flex: 1, fontSize: 13, color: Colors.deepPlum },
  small: { fontSize: 11.5, color: '#9A8A90' },
  toggle: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: '#EADDE1', marginBottom: 14 },
  toggleT: { fontSize: 13, fontWeight: '700', color: Colors.deepPlum },
  day: { minWidth: 46, minHeight: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center', backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1' },
  inlineToggle: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 40, marginBottom: 4 },
  dates: { flexDirection: 'row', gap: 10 },
  err: { color: '#C62828', fontSize: 13, marginBottom: 10, fontWeight: '600' },
  save: { backgroundColor: Colors.primary, minHeight: 50, borderRadius: 12, alignItems: 'center', justifyContent: 'center', marginTop: 4 },
  saveTxt: { color: '#fff', fontSize: 15, fontWeight: '800' },
});
