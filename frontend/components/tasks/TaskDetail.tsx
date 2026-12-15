import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, Modal, ActivityIndicator, Platform, Alert, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { openAuthedUrl } from '../../services/api';
import { isoToDisplayDateTime } from '../../utils/dateFormat';
import { Task, TaskStatus, tasksApi, workApi, STATUS_COLOR, STATUS_LABEL, PRIORITY_COLOR, moveLabel, errText, dueText, hm } from '../../services/tasksApi';

const clock = (sec: number) => `${Math.floor(sec / 3600)}:${String(Math.floor((sec % 3600) / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;

const say = (title: string, msg: string) => (Platform.OS === 'web' ? window.alert(`${title}\n\n${msg}`) : Alert.alert(title, msg));
const ask = (title: string, msg: string): Promise<boolean> => new Promise(res => {
  if (Platform.OS === 'web') return res(window.confirm(`${title}\n\n${msg}`));
  Alert.alert(title, msg, [{ text: 'No', style: 'cancel', onPress: () => res(false) }, { text: 'Yes', style: 'destructive', onPress: () => res(true) }]);
});
const FILE_TYPES = ['image/jpeg', 'image/png', 'image/gif', 'image/webp', 'application/pdf', 'application/msword', 'application/vnd.ms-excel',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'];
const ACTION_NAMES: Record<string, string> = { created: 'created the task', edited: 'edited', attachment_added: 'attached', attachment_removed: 'removed a file',
  subtask_added: 'added a subtask', checklist_removed: 'removed a checklist line', comment_removed: 'removed a comment',
  auto_created: 'created automatically', status_todo: 'moved it', status_in_progress: 'moved it', status_in_review: 'moved it', status_done: 'moved it', status_cancelled: 'moved it' };

/** Full view of one task. Loads it fresh, then shows exactly what the server says this person may do. */
export function TaskDetail({ taskId, today, nameOf, myId, onClose, onChanged, onOpenTask, onAddSubtask }: {
  taskId: string | null; today?: string; nameOf: (id: string) => string; myId: string; onClose: () => void; onChanged: () => void;
  onOpenTask?: (id: string) => void; onAddSubtask?: (parent: Task) => void;
}) {
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [t, setT] = useState<Task | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState<string>('');
  const [note, setNote] = useState<{ to: TaskStatus; text: string } | null>(null);
  const [comment, setComment] = useState('');
  const [mentions, setMentions] = useState<string[]>([]);
  const [mq, setMq] = useState<string | null>(null);
  const [newItem, setNewItem] = useState('');
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [manMin, setManMin] = useState('');
  const [manNote, setManNote] = useState('');
  const [tick, setTick] = useState(0);
  useEffect(() => {   // the running timer counts up on screen
    if (!t?.time?.my_running) return;
    const i = setInterval(() => setTick(x => x + 1), 1000);
    return () => clearInterval(i);
  }, [t?.time?.my_running]);
  // worked out on every render; `tick` above re-renders once a second while the timer runs
  const runningSec = t?.time?.my_started_at ? Math.max(0, Math.floor((Date.now() - new Date(t.time.my_started_at).getTime()) / 1000)) : 0;
  void tick;
  const runningMin = Math.floor(runningSec / 60);

  const load = useCallback(async () => {
    if (!taskId) return;
    try { setT(await tasksApi.get(taskId)); setErr(''); tasksApi.seen(taskId).catch(() => {}); }
    catch (e: any) {
      const gone = 'This task could not be opened. It may have been deleted, or you do not have access to it.';
      setErr(e?.response?.status === 404 ? gone : errText(e, gone));
    }
  }, [taskId]);
  useEffect(() => { setT(null); setErr(''); setNote(null); setComment(''); setMentions([]); setNewItem(''); setEditing(null); load(); }, [taskId, load]);

  const run = async (key: string, fn: () => Promise<any>, after?: (r: any) => void) => {
    setBusy(key);
    try { const r = await fn(); after ? after(r) : await load(); onChanged(); }
    catch (e) { say('Could not save', errText(e)); }
    finally { setBusy(''); }
  };
  const move = (to: TaskStatus) => {
    if (!t) return;
    // a reviewer sending work back (or anyone cancelling) can say why; the worker taking their own task back is not asked
    const needsNote = to === 'cancelled' || (to === 'in_progress' && (t.status === 'in_review' || t.status === 'done') && !!t.my_role?.reviewer);
    if (needsNote && !note) return setNote({ to, text: '' });
    run(`move-${to}`, () => tasksApi.move(t.task_id, to, note?.text?.trim() || undefined), (r) => { setT(r); setNote(null); });
  };
  const people = t ? Array.from(new Set([...(t.assignees || []), ...(t.followers || []), t.assigned_by].filter(Boolean))) : [];
  const onComment = (v: string) => { setComment(v); const m = v.match(/@([^\s@]*)$/); setMq(m ? m[1] : null); };
  const pick = (id: string) => { setComment(c => c.replace(/@([^\s@]*)$/, `@${nameOf(id)} `)); setMentions(m => (m.includes(id) ? m : [...m, id])); setMq(null); };
  const send = () => {
    if (!t || !comment.trim()) return;
    const live = mentions.filter(id => comment.includes(`@${nameOf(id)}`));
    run('comment', () => tasksApi.comment(t.task_id, comment.trim(), live), async () => { setComment(''); setMentions([]); setMq(null); await load(); });
  };
  const attach = async () => {
    if (!t) return;
    let r: DocumentPicker.DocumentPickerResult;
    try { r = await DocumentPicker.getDocumentAsync({ type: FILE_TYPES, multiple: false, copyToCacheDirectory: true }); }
    catch { return say('Could not open files', 'Please try again.'); }
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    if (a.size && a.size > 10 * 1024 * 1024) return say('File too large', 'A file can be at most 10 MB.');
    run('attach', () => tasksApi.upload(t.task_id, a.uri, a.name, a.mimeType || ''));
  };
  const removeFile = async (attId: string, name: string) => {
    if (!t || !(await ask('Remove file?', name))) return;
    run(`rm-${attId}`, () => tasksApi.removeAttachment(t.task_id, attId));
  };
  const del = async () => {
    if (!t || !(await ask('Delete task?', `"${t.title}" will be deleted for everyone.`))) return;
    run('delete', () => tasksApi.remove(t.task_id), () => onClose());
  };

  const renderComment = (text: string, ids: string[] = []) => {
    const names = ids.map(nameOf).filter(Boolean).map(n => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).sort((a, b) => b.length - a.length);
    if (!names.length) return <Text style={s.cBody}>{text}</Text>;
    const parts = text.split(new RegExp(`(@(?:${names.join('|')}))`, 'g'));
    return <Text style={s.cBody}>{parts.map((p, i) => (p.startsWith('@') && names.some(n => new RegExp(`^@${n}$`).test(p)) ? <Text key={i} style={s.mention}>{p}</Text> : <Text key={i}>{p}</Text>))}</Text>;
  };

  const sc = t ? STATUS_COLOR[t.status] : '#999';
  const isAssignee = !!t?.my_role?.assignee;
  const canTick = !!t && (isAssignee || !!t.can_edit);
  const following = !!t?.followers?.includes(myId);
  return (
    <Modal visible={!!taskId} animationType="slide" transparent onRequestClose={onClose}>
      <View style={[s.bg, wide && s.bgWide]}>
        <View style={[s.box, wide && s.boxWide]} testID="task-detail">
          {!t ? (
            <View style={s.center}>
              {err ? <><Text style={s.err}>{err}</Text><TouchableOpacity onPress={onClose} style={s.ghostBtn}><Text style={s.ghostTxt}>Close</Text></TouchableOpacity></> : <ActivityIndicator color={Colors.primary} />}
            </View>
          ) : (
            <ScrollView contentContainerStyle={{ paddingBottom: 40 }} keyboardShouldPersistTaps="handled">
              <View style={s.head}>
                <View style={{ flex: 1 }}>
                  <Text style={s.id}>{t.task_id}{t.branch_id ? ` · ${t.branch_id}` : ''}</Text>
                  <Text style={s.title} testID="task-detail-title">{t.title}</Text>
                </View>
                {!isAssignee && (
                  <TouchableOpacity onPress={() => run('follow', () => tasksApi.follow(t.task_id, !following), r => (r?.title ? setT(r) : onClose()))}
                    style={[s.follow, following && s.followOn]} testID="task-follow" accessibilityLabel={following ? 'Stop following' : 'Follow'}>
                    <Ionicons name={following ? 'eye' : 'eye-outline'} size={15} color={following ? '#fff' : Colors.primary} />
                    <Text style={[s.followTxt, following && { color: '#fff' }]}>{following ? 'Following' : 'Follow'}</Text>
                  </TouchableOpacity>
                )}
                <TouchableOpacity onPress={onClose} style={s.close} testID="task-detail-close" accessibilityLabel="Close"><Ionicons name="close" size={24} color="#7A6A70" /></TouchableOpacity>
              </View>

              <View style={s.row}>
                <View style={[s.pill, { backgroundColor: sc + '1A' }]}><Text style={[s.pillTxt, { color: sc }]}>{STATUS_LABEL[t.status]}</Text></View>
                <View style={[s.pill, { backgroundColor: PRIORITY_COLOR[t.priority] + '14' }]}><Text style={[s.pillTxt, { color: PRIORITY_COLOR[t.priority], textTransform: 'capitalize' }]}>{t.priority}</Text></View>
                {t.is_overdue && <View style={[s.pill, { backgroundColor: '#FDECEC' }]}><Text style={[s.pillTxt, { color: '#C62828' }]}>Overdue</Text></View>}
                <View style={[s.pill, { backgroundColor: '#F3ECEE' }]}><Text style={[s.pillTxt, { color: '#7A6A70', textTransform: 'capitalize' }]}>{t.category}</Text></View>
              </View>

              {t.parent ? (
                <TouchableOpacity style={s.banner} onPress={() => onOpenTask?.(t.parent!.task_id)} testID="task-parent-link">
                  <Ionicons name="return-up-back-outline" size={16} color={Colors.primary} />
                  <Text style={s.bannerTxt} numberOfLines={1}>Subtask of <Text style={{ fontWeight: '800' }}>{t.parent.title}</Text></Text>
                </TouchableOpacity>
              ) : null}
              {t.project ? (
                <View style={s.banner} testID="task-project-label">
                  <Ionicons name="folder-open-outline" size={16} color={Colors.primary} />
                  <Text style={s.bannerTxt} numberOfLines={1}>Project: <Text style={{ fontWeight: '800' }}>{t.project.title}</Text>{t.project.milestone ? ` · ${t.project.milestone}` : ''}</Text>
                </View>
              ) : null}
              {t.series ? (
                <View style={s.banner} testID="task-series-label">
                  <Ionicons name="repeat" size={16} color={Colors.primary} />
                  <Text style={s.bannerTxt}>{t.series.label}{t.series.active ? '' : ' (stopped)'}</Text>
                </View>
              ) : null}
              {(t.open_children || 0) > 0 && t.my_role?.reviewer && t.status !== 'done' && (
                <Text style={s.hint} testID="task-open-children-hint">Finish or cancel its {t.open_children} open subtask{t.open_children === 1 ? '' : 's'} before marking it done.</Text>
              )}
              {(t.allowed_moves || []).length > 0 && (
                <View style={s.actions}>
                  {(t.allowed_moves || []).map(to => (
                    <TouchableOpacity key={to} style={[s.act, { backgroundColor: to === 'cancelled' ? '#fff' : STATUS_COLOR[to], borderColor: STATUS_COLOR[to] }]}
                      onPress={() => move(to)} disabled={!!busy} testID={`task-move-${to}`}>
                      {busy === `move-${to}` ? <ActivityIndicator color={to === 'cancelled' ? STATUS_COLOR[to] : '#fff'} size="small" />
                        : <Text style={[s.actTxt, to === 'cancelled' && { color: STATUS_COLOR[to] }]}>{moveLabel(t.status, to, !!t.my_role?.reviewer)}</Text>}
                    </TouchableOpacity>
                  ))}
                </View>
              )}
              {note && (
                <View style={s.noteBox}>
                  <Text style={s.label}>{note.to === 'cancelled' ? 'Why is it cancelled? (optional)' : 'What needs to change? (optional)'}</Text>
                  <TextInput style={s.input} value={note.text} onChangeText={v => setNote({ ...note, text: v })} multiline placeholder="Add a short note" testID="task-move-note" />
                  <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
                    <TouchableOpacity style={[s.act, { backgroundColor: Colors.primary, borderColor: Colors.primary }]} onPress={() => move(note.to)} testID="task-move-confirm"><Text style={s.actTxt}>{moveLabel(t.status, note.to, !!t.my_role?.reviewer)}</Text></TouchableOpacity>
                    <TouchableOpacity style={s.ghostBtn} onPress={() => setNote(null)}><Text style={s.ghostTxt}>Back</Text></TouchableOpacity>
                  </View>
                </View>
              )}

              <View style={[s.grid, wide && { flexWrap: 'nowrap' }]}>
                <Info label="Start" value={t.start_date ? cap(dueText(t.start_date, today)?.replace(/^Due /, '') || '') : 'Not set'} />
                <Info label="Due" value={cap(dueText(t.due_date, today, t.is_overdue)?.replace(/^Due /, '') || '') || 'Not set'} danger={!!t.is_overdue} />
                <Info label="Assigned by" value={nameOf(t.assigned_by)} />
                <Info label="Assigned to" value={(t.assignees || []).map(nameOf).join(', ') || 'Nobody'} testID="task-detail-assignees" />
              </View>
              {(t.followers || []).length > 0 && <Text style={s.muted}>Followers: {(t.followers || []).map(nameOf).join(', ')}</Text>}
              {t.description ? <Text style={s.desc}>{t.description}</Text> : null}

              {((t.subtasks || []).length > 0 || canTick) && (
                <Section title={`Checklist (${(t.subtasks || []).filter(x => x.completed).length}/${(t.subtasks || []).length})`}>
                  {(t.subtasks || []).map(st => (
                    <View key={st.idx} style={s.subRow}>
                      <TouchableOpacity style={s.sub} disabled={!canTick || !!busy} onPress={() => run(`st-${st.idx}`, () => tasksApi.toggleSubtask(t.task_id, st.idx))} testID={`task-subtask-${st.idx}`}>
                        <Ionicons name={st.completed ? 'checkbox' : 'square-outline'} size={22} color={st.completed ? '#2E7D32' : '#C9B8BE'} />
                        <Text style={[s.subTxt, st.completed && { textDecorationLine: 'line-through', color: '#9A8A90' }]}>{st.title}</Text>
                      </TouchableOpacity>
                      {canTick && (
                        <TouchableOpacity style={s.iconBtn} onPress={() => run(`rmst-${st.idx}`, () => tasksApi.removeChecklist(t.task_id, st.idx))} disabled={!!busy}
                          testID={`task-checklist-remove-${st.idx}`} accessibilityLabel={`Remove ${st.title}`}>
                          <Ionicons name="close" size={16} color="#9A8A90" />
                        </TouchableOpacity>
                      )}
                    </View>
                  ))}
                  {canTick && t.status !== 'done' && t.status !== 'cancelled' && (
                    <View style={s.addRow}>
                      <TextInput style={[s.input, { minHeight: 44, flex: 1 }]} value={newItem} onChangeText={setNewItem} placeholder="Add a checklist line"
                        onSubmitEditing={() => newItem.trim() && run('additem', () => tasksApi.addChecklist(t.task_id, newItem.trim()), async () => { setNewItem(''); await load(); })}
                        testID="task-checklist-input" maxLength={200} />
                      <TouchableOpacity style={[s.ghostBtn, { paddingHorizontal: 16 }]} disabled={!newItem.trim() || !!busy}
                        onPress={() => run('additem', () => tasksApi.addChecklist(t.task_id, newItem.trim()), async () => { setNewItem(''); await load(); })} testID="task-checklist-add">
                        <Text style={s.ghostTxt}>Add</Text>
                      </TouchableOpacity>
                    </View>
                  )}
                </Section>
              )}

              {((t.children || []).length > 0 || t.can_add_subtask) && (
                <Section title={`Subtasks (${(t.children || []).filter(k => k.status === 'done').length}/${(t.children || []).length} done)`}>
                  {(t.children || []).map(k => (
                    <TouchableOpacity key={k.task_id} style={s.child} onPress={() => onOpenTask?.(k.task_id)} testID={`task-child-${k.task_id}`}>
                      <View style={[s.childDot, { backgroundColor: k.is_overdue ? '#C62828' : STATUS_COLOR[k.status] }]} />
                      <View style={{ flex: 1 }}>
                        <Text style={[s.fileName, k.status === 'done' && { textDecorationLine: 'line-through', color: '#9A8A90' }]} numberOfLines={1}>{k.title}</Text>
                        <Text style={s.small}>{STATUS_LABEL[k.status]} · {(k.assignees || []).map(nameOf).join(', ')}{k.due_date ? ` · ${dueText(k.due_date, today, k.is_overdue)}` : ''}</Text>
                      </View>
                      <Ionicons name="chevron-forward" size={16} color="#C9B8BE" />
                    </TouchableOpacity>
                  ))}
                  {t.can_add_subtask && onAddSubtask && (
                    <TouchableOpacity style={s.ghostBtn} onPress={() => onAddSubtask(t)} testID="task-add-subtask">
                      <Text style={s.ghostTxt}>+ Add subtask (its own person and due date)</Text>
                    </TouchableOpacity>
                  )}
                </Section>
              )}

              {t.time && (t.time.total_minutes > 0 || t.time.can_log) && (
                <Section title={`Time (${hm(t.time.total_minutes + (t.time.my_running ? runningMin : 0))} logged)`}>
                  {t.time.can_log && (
                    <>
                      <TouchableOpacity style={[s.act, t.time.my_running ? s.stopBtn : { backgroundColor: Colors.primary, borderColor: Colors.primary }]} disabled={!!busy}
                        testID={t.time.my_running ? 'task-timer-stop' : 'task-timer-start'}
                        onPress={() => run('timer', () => (t.time!.my_running ? workApi.stopTimer() : workApi.startTimer(t.task_id)))}>
                        {busy === 'timer' ? <ActivityIndicator color="#fff" size="small" /> :
                          <Text style={s.actTxt}>{t.time.my_running ? `Stop timer · ${clock(runningSec)}` : 'Start timer'}</Text>}
                      </TouchableOpacity>
                      <Text style={s.small}>One timer runs at a time; starting this one stops any other.</Text>
                      <View style={s.addRow}>
                        <TextInput style={[s.input, { minHeight: 44, width: 110 }]} value={manMin} onChangeText={v => setManMin(v.replace(/\D/g, '').slice(0, 3))}
                          keyboardType="numeric" placeholder="Minutes" testID="task-time-minutes" />
                        <TextInput style={[s.input, { minHeight: 44, flex: 1 }]} value={manNote} onChangeText={setManNote} placeholder="What you did (optional)" testID="task-time-note" maxLength={300} />
                        <TouchableOpacity style={[s.ghostBtn, { paddingHorizontal: 14 }]} disabled={!manMin || !!busy} testID="task-time-add"
                          onPress={() => run('addtime', () => workApi.addTime(t.task_id, Number(manMin), manNote.trim() || undefined), async () => { setManMin(''); setManNote(''); await load(); })}>
                          <Text style={s.ghostTxt}>Add</Text>
                        </TouchableOpacity>
                      </View>
                      <Text style={s.small}>Forgot the timer? Add the minutes for today here.</Text>
                    </>
                  )}
                </Section>
              )}

              <Section title={`Files (${(t.attachments || []).length})`}>
                {(t.attachments || []).map(a => (
                  <View key={a.attachment_id} style={s.file}>
                    <Ionicons name={a.content_type.startsWith('image/') ? 'image-outline' : 'document-text-outline'} size={20} color={Colors.primary} />
                    <TouchableOpacity style={{ flex: 1 }} onPress={() => openAuthedUrl(tasksApi.attachmentUrl(t.task_id, a.attachment_id), true)} testID={`task-file-${a.attachment_id}`}>
                      <Text style={s.fileName} numberOfLines={1}>{a.filename}</Text>
                      <Text style={s.small}>{Math.max(1, Math.round(a.size / 1024))} KB · {nameOf(a.uploaded_by)}</Text>
                    </TouchableOpacity>
                    {(a.uploaded_by === myId || t.can_edit) && (
                      <TouchableOpacity onPress={() => removeFile(a.attachment_id, a.filename)} disabled={!!busy} accessibilityLabel={`Remove ${a.filename}`}>
                        <Ionicons name="trash-outline" size={18} color="#9A8A90" />
                      </TouchableOpacity>
                    )}
                  </View>
                ))}
                {t.can_attach && (
                  <TouchableOpacity style={s.ghostBtn} onPress={attach} disabled={!!busy} testID="task-attach">
                    {busy === 'attach' ? <ActivityIndicator color={Colors.primary} size="small" /> : <Text style={s.ghostTxt}>+ Attach file (photo, PDF, Word, Excel · max 10 MB)</Text>}
                  </TouchableOpacity>
                )}
              </Section>

              <Section title={`Comments (${(t.comments || []).length})`}>
                {(t.comments || []).map(c => (
                  <View key={c.id} style={s.comment} testID={`task-comment-${c.id}`}>
                    <View style={s.cHead}>
                      <Text style={s.cName}>{c.employee_name || nameOf(c.employee_id)}</Text>
                      <Text style={s.small}>{isoToDisplayDateTime(c.created_at)}{(c as any).edited_at ? ' · edited' : ''}</Text>
                    </View>
                    {editing?.id === c.id ? (
                      <View>
                        <TextInput style={s.input} value={editing.text} onChangeText={v => setEditing({ id: c.id, text: v })} multiline testID="task-comment-edit-input" />
                        <View style={{ flexDirection: 'row', gap: 8, marginTop: 6 }}>
                          <TouchableOpacity style={[s.ghostBtn, { flex: 1 }]} disabled={!editing.text.trim() || !!busy} testID="task-comment-edit-save"
                            onPress={() => run('editc', () => tasksApi.editComment(t.task_id, c.id, editing.text.trim()), async () => { setEditing(null); await load(); })}>
                            <Text style={s.ghostTxt}>Save</Text>
                          </TouchableOpacity>
                          <TouchableOpacity style={[s.ghostBtn, { flex: 1 }]} onPress={() => setEditing(null)}><Text style={s.ghostTxt}>Cancel</Text></TouchableOpacity>
                        </View>
                      </View>
                    ) : renderComment(c.text, c.mentions)}
                    {editing?.id !== c.id && (c.employee_id === myId || t.can_edit) && (
                      <View style={s.cActions}>
                        {c.employee_id === myId && (
                          <TouchableOpacity onPress={() => setEditing({ id: c.id, text: c.text })} testID={`task-comment-edit-${c.id}`}><Text style={s.cLink}>Edit</Text></TouchableOpacity>
                        )}
                        <TouchableOpacity testID={`task-comment-delete-${c.id}`} onPress={async () => {
                          if (await ask('Delete comment?', c.text.slice(0, 80))) run(`rmc-${c.id}`, () => tasksApi.removeComment(t.task_id, c.id));
                        }}><Text style={[s.cLink, { color: '#C62828' }]}>Delete</Text></TouchableOpacity>
                      </View>
                    )}
                  </View>
                ))}
                {mq !== null && (
                  <View style={s.mBox} testID="task-mention-list">
                    {people.filter(id => id !== myId && (!mq || nameOf(id).toLowerCase().includes(mq.toLowerCase()) || id.includes(mq))).slice(0, 8).map(id => (
                      <TouchableOpacity key={id} style={s.mRow} onPress={() => pick(id)} testID={`task-mention-${id}`}>
                        <Ionicons name="at" size={14} color={Colors.primary} /><Text style={s.mTxt}>{nameOf(id)} <Text style={s.small}>#{id}</Text></Text>
                      </TouchableOpacity>
                    ))}
                    <Text style={[s.small, { padding: 8 }]}>You can mention the people on this task.</Text>
                  </View>
                )}
                <View style={s.cInput}>
                  <TextInput style={s.cField} value={comment} onChangeText={onComment} placeholder="Write a comment. Type @ to mention someone." multiline testID="task-comment-input" />
                  <TouchableOpacity onPress={send} disabled={!comment.trim() || !!busy} style={{ padding: 8 }} testID="task-comment-send" accessibilityLabel="Send comment">
                    {busy === 'comment' ? <ActivityIndicator color={Colors.primary} size="small" /> : <Ionicons name="send" size={18} color={comment.trim() ? Colors.primary : '#C9B8BE'} />}
                  </TouchableOpacity>
                </View>
              </Section>

              {(t.activity_log || []).length > 0 && (
                <Section title="History">
                  {(t.activity_log || []).slice().reverse().slice(0, 15).map((l, i) => (
                    <View key={i} style={s.log}>
                      <Text style={s.logTime}>{isoToDisplayDateTime(l.at)}</Text>
                      <Text style={s.logTxt}><Text style={{ fontWeight: '700' }}>{l.by === 'system' ? 'System' : nameOf(l.by)}</Text> {ACTION_NAMES[l.action] || l.action.replace(/_/g, ' ')}{l.details ? `: ${l.details}` : ''}</Text>
                    </View>
                  ))}
                </Section>
              )}

              {t.can_delete && (
                <TouchableOpacity style={[s.ghostBtn, { borderColor: '#E7B4B4', marginTop: 8 }]} onPress={del} disabled={!!busy} testID="task-delete">
                  <Text style={[s.ghostTxt, { color: '#C62828' }]}>Delete task</Text>
                </TouchableOpacity>
              )}
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
}

const cap = (v: string) => (v ? v[0].toUpperCase() + v.slice(1) : v);
const Info = ({ label, value, danger, testID }: { label: string; value: string; danger?: boolean; testID?: string }) => (
  <View style={s.info}><Text style={s.infoL}>{label}</Text><Text style={[s.infoV, danger && { color: '#C62828' }]} testID={testID}>{value}</Text></View>
);
const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <View style={s.section}><Text style={s.sTitle}>{title}</Text>{children}</View>
);

const s = StyleSheet.create({
  bg: { flex: 1, backgroundColor: 'rgba(43,15,24,0.45)', justifyContent: 'flex-end' },
  bgWide: { justifyContent: 'center', alignItems: 'center', padding: 24 },
  box: { backgroundColor: Colors.background, borderTopLeftRadius: 20, borderTopRightRadius: 20, maxHeight: '94%', minHeight: 240, paddingHorizontal: 18, paddingTop: 16 },
  boxWide: { width: 760, maxWidth: '100%' as any, borderRadius: 16, maxHeight: '90%' },
  center: { padding: 40, alignItems: 'center', gap: 14 },
  err: { color: '#7A6A70', textAlign: 'center', fontSize: 14 },
  head: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, marginBottom: 10 },
  id: { fontSize: 11.5, color: '#9A8A90', fontWeight: '600' },
  title: { fontSize: 19, fontWeight: '800', color: Colors.deepPlum, marginTop: 2 },
  close: { padding: 2 },
  follow: { flexDirection: 'row', alignItems: 'center', gap: 5, borderWidth: 1, borderColor: Colors.primary, borderRadius: 18, paddingHorizontal: 11, paddingVertical: 6 },
  followOn: { backgroundColor: Colors.primary },
  followTxt: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 },
  pill: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 7 },
  pillTxt: { fontSize: 12, fontWeight: '700' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 },
  act: { minHeight: 44, paddingHorizontal: 16, borderRadius: 10, alignItems: 'center', justifyContent: 'center', borderWidth: 1, flexGrow: 1 },
  actTxt: { color: '#fff', fontWeight: '700', fontSize: 14 },
  noteBox: { backgroundColor: '#fff', borderRadius: 12, padding: 12, marginBottom: 12, borderWidth: 1, borderColor: '#F0E4E7' },
  label: { fontSize: 12, fontWeight: '700', color: '#7A6A70', marginBottom: 6 },
  input: { backgroundColor: Colors.background, borderRadius: 10, padding: 10, minHeight: 60, textAlignVertical: 'top', fontSize: 14, color: Colors.deepPlum },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 },
  info: { backgroundColor: '#fff', borderRadius: 10, padding: 10, flexGrow: 1, flexBasis: '45%' as any, borderWidth: 1, borderColor: '#F0E4E7' },
  infoL: { fontSize: 11.5, color: '#9A8A90' },
  infoV: { fontSize: 13, fontWeight: '700', color: Colors.deepPlum, marginTop: 2 },
  muted: { fontSize: 12, color: '#7A6A70', marginBottom: 8 },
  desc: { fontSize: 14, color: Colors.deepPlum, lineHeight: 21, backgroundColor: '#fff', padding: 12, borderRadius: 10, marginBottom: 6, borderWidth: 1, borderColor: '#F0E4E7' },
  section: { marginTop: 14 },
  sTitle: { fontSize: 15, fontWeight: '800', color: Colors.deepPlum, marginBottom: 8 },
  sub: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 44, borderBottomWidth: 1, borderBottomColor: '#F3ECEE' },
  subTxt: { flex: 1, fontSize: 14, color: Colors.deepPlum },
  subRow: { flexDirection: 'row', alignItems: 'center' },
  iconBtn: { width: 40, height: 44, alignItems: 'center', justifyContent: 'center' },
  addRow: { flexDirection: 'row', gap: 8, marginTop: 8, alignItems: 'center' },
  child: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 10, padding: 10, marginBottom: 6, borderWidth: 1, borderColor: '#F0E4E7', minHeight: 52 },
  childDot: { width: 10, height: 10, borderRadius: 5 },
  banner: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FBEFF2', borderRadius: 10, paddingHorizontal: 10, minHeight: 36, marginBottom: 8 },
  bannerTxt: { flex: 1, fontSize: 13, color: Colors.deepPlum },
  hint: { fontSize: 12, color: '#7A6A70', marginBottom: 8 },
  stopBtn: { backgroundColor: '#C62828', borderColor: '#C62828', marginBottom: 6 },
  file: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 10, padding: 10, marginBottom: 6, borderWidth: 1, borderColor: '#F0E4E7' },
  fileName: { fontSize: 13, fontWeight: '700', color: Colors.deepPlum },
  small: { fontSize: 11.5, color: '#9A8A90' },
  ghostBtn: { minHeight: 44, borderWidth: 1, borderColor: Colors.primaryLighter, borderRadius: 10, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 14, backgroundColor: '#fff' },
  ghostTxt: { color: Colors.primary, fontWeight: '700', fontSize: 13 },
  comment: { backgroundColor: '#fff', borderRadius: 10, padding: 10, marginBottom: 6, borderWidth: 1, borderColor: '#F0E4E7' },
  cHead: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 4 },
  cName: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  cBody: { fontSize: 14, color: Colors.deepPlum, lineHeight: 20 },
  cActions: { flexDirection: 'row', gap: 16, marginTop: 6 },
  cLink: { fontSize: 12, fontWeight: '700', color: Colors.primary, paddingVertical: 4 },
  mention: { color: Colors.primary, fontWeight: '700', backgroundColor: '#FBEFF2' },
  mBox: { backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: Colors.primaryLighter, marginTop: 6 },
  mRow: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 40, paddingHorizontal: 10, borderBottomWidth: 1, borderBottomColor: '#F8EEF1' },
  mTxt: { fontSize: 13, color: Colors.deepPlum, flex: 1 },
  cInput: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 12, marginTop: 8, borderWidth: 1, borderColor: '#F0E4E7' },
  cField: { flex: 1, paddingVertical: 10, fontSize: 14, color: Colors.deepPlum, maxHeight: 100 },
  log: { flexDirection: 'row', gap: 8, paddingVertical: 5, borderBottomWidth: 1, borderBottomColor: '#F8EEF1' },
  logTime: { fontSize: 11.5, color: '#9A8A90', width: 112 },
  logTxt: { fontSize: 12, color: '#5E4E54', flex: 1 },
});
