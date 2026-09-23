import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, TextInput, Alert, Modal, Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { isoToDisplayDateTime } from '../../utils/dateFormat';
import { DateInput } from '../../components/DateInput';
import { useTaskBadgeStore } from '../../store/taskBadgeStore';
import { useLocalSearchParams } from 'expo-router';

const notify = (title: string, msg: string) => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert(`${title}\n\n${msg}`);
  else Alert.alert(title, msg);
};

const STATUS_COLORS: Record<string,string> = {created:'#6B7280',accepted:'#3B82F6',in_progress:'#F59E0B',under_review:'#8B5CF6',approved:'#10B981',rejected:'#EF4444',cancelled:'#9CA3AF'};
const STATUS_LABELS: Record<string,string> = {created:'New',accepted:'Accepted',in_progress:'In Progress',under_review:'Under Review',approved:'Approved',rejected:'Rejected',cancelled:'Cancelled'};
const PRIORITY_COLORS: Record<string,string> = {low:'#6B7280',medium:'#3B82F6',high:'#F59E0B',critical:'#EF4444'};
const TRANSITIONS: Record<string,string[]> = {created:['accepted'],accepted:['in_progress'],in_progress:['under_review'],rejected:['in_progress']};
const ACTION_LABELS: Record<string,string> = {accepted:'Accept Task',in_progress:'Start Working',under_review:'Submit for Review'};

interface Task {
  task_id: string; title: string; description?: string; status: string;
  priority: string; category: string; due_date?: string; assigned_by: string;
  assigned_to: string | string[]; followers?: string[]; is_recurring: boolean; recurrence_pattern?: string;
  subtasks?: {idx:number;title:string;completed:boolean;completed_at?:string;completed_by?:string}[];
  comments?: {id:string;employee_id:string;employee_name:string;text:string;created_at:string}[];
  dependencies?: string[]; tags?: string[];
  created_at?: string; accepted_at?: string; completed_at?: string;
  activity_log?: {action:string;by:string;at:string;details:string}[];
}

const MultiUserSelect = ({ users, selected, onChange, exclude = [], placeholder, testIDPrefix }: {
  users: {employee_id:string;name:string}[];
  selected: string[];
  onChange: (v: string[]) => void;
  exclude?: string[];
  placeholder?: string;
  testIDPrefix: string;
}) => {
  const [q, setQ] = useState('');
  const nameOf = (id:string) => users.find(u=>u.employee_id===id)?.name || id;
  const avail = users.filter(u =>
    !selected.includes(u.employee_id) && !exclude.includes(u.employee_id) &&
    (!q || u.name.toLowerCase().includes(q.toLowerCase()) || u.employee_id.includes(q)));
  return (
    <View>
      {selected.length > 0 && (
        <View style={{flexDirection:'row',flexWrap:'wrap',gap:6,marginBottom:8}}>
          {selected.map(id => (
            <TouchableOpacity key={id} style={[s.chip,s.chipActive,{flexDirection:'row',alignItems:'center',gap:4}]} onPress={()=>onChange(selected.filter(x=>x!==id))} testID={`${testIDPrefix}-sel-${id}`} data-testid={`${testIDPrefix}-sel-${id}`}>
              <Text style={[s.chipTxt,s.chipTxtActive]} numberOfLines={1}>{nameOf(id)}</Text>
              <Ionicons name="close" size={12} color="#fff" />
            </TouchableOpacity>
          ))}
        </View>
      )}
      <TextInput style={s.formInput} placeholder={placeholder||'Search people...'} value={q} onChangeText={setQ} testID={`${testIDPrefix}-search`} data-testid={`${testIDPrefix}-search`} />
      {q.length > 0 && (
        <ScrollView style={s.userList} keyboardShouldPersistTaps="handled" nestedScrollEnabled>
          {avail.length === 0 ? <Text style={{padding:10,color:'#999',fontSize:12}}>No matches</Text> :
            avail.slice(0,30).map(u => (
              <TouchableOpacity key={u.employee_id} style={s.userRow} onPress={()=>{onChange([...selected,u.employee_id]);setQ('');}} testID={`${testIDPrefix}-opt-${u.employee_id}`} data-testid={`${testIDPrefix}-opt-${u.employee_id}`}>
                <Ionicons name="person-circle-outline" size={18} color={Colors.textSecondary} />
                <Text style={{fontSize:13,color:Colors.text,flex:1}} numberOfLines={1}>{u.name} <Text style={{color:'#aaa',fontSize:11}}>#{u.employee_id}</Text></Text>
              </TouchableOpacity>
            ))}
        </ScrollView>
      )}
    </View>
  );
};

export default function TasksPage() {
  const user = useAuthStore((s) => s.user);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const params = useLocalSearchParams<{ filter?: string }>();
  const unreadIds = useTaskBadgeStore((s) => s.unreadIds);
  const [filter, setFilter] = useState<string>(params.filter === 'unread' ? 'unread' : 'active');
  const [detail, setDetail] = useState<Task|null>(null);
  const [comment, setComment] = useState('');
  const [commentMentions, setCommentMentions] = useState<string[]>([]);
  const [mentionQuery, setMentionQuery] = useState<string|null>(null);
  const [busy, setBusy] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [newPriority, setNewPriority] = useState('medium');
  const [newDue, setNewDue] = useState('');
  const [users, setUsers] = useState<{employee_id:string;name:string}[]>([]);
  const [newAssignees, setNewAssignees] = useState<string[]>([]);
  const [newFollowers, setNewFollowers] = useState<string[]>([]);
  const [separateCopies, setSeparateCopies] = useState(false);
  const [templates, setTemplates] = useState<any[]>([]);
  const [selTemplate, setSelTemplate] = useState('');
  const [canCreate, setCanCreate] = useState(false);
  const [followingTasks, setFollowingTasks] = useState<Task[]>([]);

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const [res, fRes] = await Promise.all([
        api.get(`/tasks/my/${user.employee_id}?include_done=true`),
        api.get(`/tasks/following/${user.employee_id}`),
      ]);
      setTasks(res.data || []);
      setFollowingTasks(fRes.data || []);
      useTaskBadgeStore.getState().fetchUnread(user?.employee_id);
    } catch (e) { console.error('Load tasks error', e); }
    finally { setLoading(false); setRefreshing(false); }
  }, [user?.employee_id]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    (async () => {
      try {
        const [uRes, tRes] = await Promise.all([api.get('/users'), api.get('/tasks/templates')]);
        setUsers((uRes.data || []).filter((u:any) => u.is_active !== false));
        setTemplates(tRes.data || []);
      } catch {}
      // Check RBAC permissions for task creation — honour the parent key OR any
      // task sub-module (Assign Tasks / My Tasks) that carries "add".
      if (user?.employee_id) {
        try {
          const rbacRes = await api.get(`/user-rbac/${user.employee_id}`);
          const eff = rbacRes.data?.effective_permissions || {};
          const canAdd = ['task_management', 'task_assign', 'task_my_tasks', 'task_all'].some(k => (eff[k] || []).includes('add'));
          setCanCreate(canAdd);
        } catch { setCanCreate(true); } // fallback: allow if API fails
      }
    })();
  }, [user?.employee_id]);

  const filtered = filter === 'following'
    ? followingTasks
    : filter === 'unread'
      ? [...tasks, ...followingTasks].filter((t, i, arr) => arr.findIndex(x => x.task_id === t.task_id) === i && unreadIds.includes(t.task_id))
      : tasks.filter(t => {
          if (filter === 'active') return !['approved','cancelled'].includes(t.status);
          if (filter === 'review') return t.status === 'under_review';
          if (filter === 'done') return t.status === 'approved';
          return true;
        });

  const counts = {
    active: tasks.filter(t => !['approved','cancelled'].includes(t.status)).length,
    review: tasks.filter(t => t.status === 'under_review').length,
    done: tasks.filter(t => t.status === 'approved').length,
  };

  const changeStatus = async (task: Task, newStatus: string) => {
    setBusy(true);
    try {
      const res = await api.put(`/tasks/${task.task_id}/status`, {
        status: newStatus, employee_id: user?.employee_id
      });
      await load();
      setDetail(res.data);
    } catch (e: any) {
      notify('Error', e?.response?.data?.detail || 'Failed to update status');
    } finally { setBusy(false); }
  };

  const toggleSubtask = async (task: Task, idx: number) => {
    try {
      await api.put(`/tasks/${task.task_id}/subtasks/${idx}`, { employee_id: user?.employee_id });
      const res = await api.get(`/tasks/${task.task_id}`);
      setDetail(res.data);
      load();
    } catch (e) { console.error(e); }
  };

  const onCommentChange = (text: string) => {
    setComment(text);
    const m = text.match(/@([^\s@]*)$/);
    setMentionQuery(m ? m[1] : null);
  };
  const pickMention = (u: {employee_id:string; name:string}) => {
    setComment(prev => prev.replace(/@([^\s@]*)$/, `@${u.name} `));
    setCommentMentions(prev => prev.includes(u.employee_id) ? prev : [...prev, u.employee_id]);
    setMentionQuery(null);
  };

  const addComment = async (task: Task) => {
    if (!comment.trim()) return;
    const activeMentions = commentMentions.filter(id => {
      const u = users.find(x => x.employee_id === id);
      return u && comment.includes(`@${u.name}`);
    });
    setBusy(true);
    try {
      await api.post(`/tasks/${task.task_id}/comments`, {
        employee_id: user?.employee_id, employee_name: user?.name, text: comment.trim(), mentions: activeMentions,
      });
      setComment(''); setCommentMentions([]); setMentionQuery(null);
      const res = await api.get(`/tasks/${task.task_id}`);
      setDetail(res.data);
    } catch (e) { console.error(e); }
    finally { setBusy(false); }
  };

  const openDetail = async (task: Task) => {
    try {
      const res = await api.get(`/tasks/${task.task_id}`);
      setDetail(res.data);
    } catch { setDetail(task); }
    useTaskBadgeStore.getState().markSeen(task.task_id, user?.employee_id);
  };

  const createTask = async () => {
    if (!newTitle.trim()) return notify('Error', 'Title is required');
    const assignees = newAssignees.length ? newAssignees : (user?.employee_id ? [user.employee_id] : []);
    if (!assignees.length) return notify('Error', 'Select at least one assignee');
    const tpl = selTemplate ? templates.find((t:any)=>t.template_id===selTemplate) : null;
    setBusy(true);
    try {
      await api.post('/tasks', {
        title: newTitle.trim(),
        description: newDesc.trim()||null,
        assignees,
        followers: newFollowers,
        assigned_by: user?.employee_id,
        priority: newPriority,
        due_date: newDue || null,
        category: tpl?.category || 'general',
        subtasks: (tpl?.subtasks?.length ? tpl.subtasks.map((st:any)=>({title: st.title})) : null),
        tags: tpl?.tags || null,
        is_recurring: tpl?.is_recurring || false,
        recurrence_pattern: tpl?.recurrence_pattern || null,
        separate_copies: separateCopies,
      });
      setShowCreate(false); setNewTitle(''); setNewDesc(''); setNewPriority('medium'); setNewDue('');
      setNewAssignees([]); setNewFollowers([]); setSeparateCopies(false); setSelTemplate('');
      load();
    } catch (e:any) { notify('Error', e?.response?.data?.detail||'Failed'); }
    finally { setBusy(false); }
  };

  const nameOf = (id:string) => users.find(u=>u.employee_id===id)?.name || id;
  const assignedNames = (t:Task) => (Array.isArray(t.assigned_to)?t.assigned_to:[t.assigned_to]).filter(Boolean).map(nameOf).join(', ');
  const followerNames = (t:Task) => (t.followers||[]).map(nameOf).join(', ');
  const isAssignee = (t:Task) => (Array.isArray(t.assigned_to)?t.assigned_to:[t.assigned_to]).includes(user?.employee_id||'');

  // Mentions are scoped to the task's own people (assignees + followers + assigner)
  const taskPeople = (t:Task) => {
    const ids = Array.from(new Set([
      ...(Array.isArray(t.assigned_to)?t.assigned_to:[t.assigned_to]),
      ...(t.followers||[]),
      t.assigned_by,
    ].filter(Boolean) as string[]));
    return ids.map(id => ({ employee_id: id, name: nameOf(id) }));
  };

  // Render a comment, highlighting its @mentions as chips
  const renderComment = (cm:any) => {
    const text = cm.text || '';
    const names = (cm.mentions||[]).map((id:string)=>nameOf(id)).filter(Boolean);
    if (!names.length) return <Text style={s.commentBody}>{text}</Text>;
    const esc = names.map((n:string)=>n.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).sort((a:string,b:string)=>b.length-a.length);
    const re = new RegExp(`@(${esc.join('|')})`,'g');
    const parts:any[] = [];
    let last = 0, key = 0, m:RegExpExecArray|null;
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) parts.push(<Text key={key++}>{text.slice(last, m.index)}</Text>);
      parts.push(<Text key={key++} style={s.mentionChip}>@{m[1]}</Text>);
      last = m.index + m[0].length;
    }
    if (last < text.length) parts.push(<Text key={key++}>{text.slice(last)}</Text>);
    return <Text style={s.commentBody}>{parts}</Text>;
  };

  const toggleWatch = async (task: Task) => {
    const following = (task.followers||[]).includes(user?.employee_id||'');
    setBusy(true);
    try {
      const res = await api.post(`/tasks/${task.task_id}/${following?'unfollow':'follow'}`, { employee_id: user?.employee_id });
      setDetail(res.data);
      load();
    } catch (e:any) { notify('Error', e?.response?.data?.detail||'Failed to update watch'); }
    finally { setBusy(false); }
  };

  const fmtDate = (d?: string) => {
    if (!d) return null;
    const dt = new Date(d);
    const today = new Date(); today.setHours(0,0,0,0);
    const diff = Math.floor((dt.getTime() - today.getTime()) / 86400000);
    if (diff === 0) return 'Today';
    if (diff === 1) return 'Tomorrow';
    if (diff < 0) return `Overdue (${dt.toLocaleDateString('en-GB',{day:'numeric',month:'short'})})`;
    return dt.toLocaleDateString('en-GB',{day:'numeric',month:'short'});
  };

  if (loading) return (
    <SafeAreaView style={s.container}>
      <View style={s.center}><ActivityIndicator size="large" color={Colors.primary} /><Text style={s.loadTxt}>Loading tasks...</Text></View>
    </SafeAreaView>
  );

  return (
    <SafeAreaView style={s.container}>
      <View style={s.header}>
        <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
          <View>
            <Text style={s.headerTitle} data-testid="tasks-header">Task Management</Text>
            <Text style={s.headerSub}>{tasks.length} tasks assigned to you</Text>
          </View>
          {canCreate && (
            <TouchableOpacity style={s.createBtn} onPress={()=>setShowCreate(true)} testID="create-task-btn" data-testid="create-task-btn">
              <Ionicons name="add-circle" size={20} color="#fff" />
              <Text style={s.createBtnTxt}>Create</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>

      {/* Stats */}
      <View style={s.statsRow}>
        <View style={[s.stat,{borderTopColor:'#3B82F6'}]}><Text style={[s.statNum,{color:'#3B82F6'}]}>{counts.active}</Text><Text style={s.statLbl}>Active</Text></View>
        <View style={[s.stat,{borderTopColor:'#8B5CF6'}]}><Text style={[s.statNum,{color:'#8B5CF6'}]}>{counts.review}</Text><Text style={s.statLbl}>In Review</Text></View>
        <View style={[s.stat,{borderTopColor:'#10B981'}]}><Text style={[s.statNum,{color:'#10B981'}]}>{counts.done}</Text><Text style={s.statLbl}>Done</Text></View>
      </View>

      {/* Filter Tabs */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.filterRow} contentContainerStyle={{paddingHorizontal:16,gap:8}}>
        {[
          ...((unreadIds.length || filter==='unread') ? [{k:'unread',l:`New${unreadIds.length?` (${unreadIds.length})`:''}`}] : []),
          {k:'active',l:'Active'},{k:'review',l:'In Review'},{k:'done',l:'Done'},
          {k:'following',l:`Following${followingTasks.length?` (${followingTasks.length})`:''}`},
          {k:'all',l:'All'},
        ].map(f => (
          <TouchableOpacity key={f.k} style={[s.filterTab, filter===f.k && s.filterActive]} onPress={()=>setFilter(f.k)} testID={`filter-${f.k}`} data-testid={`filter-${f.k}`}>
            <Text style={[s.filterTxt, filter===f.k && s.filterTxtActive]}>{f.l}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <ScrollView style={{flex:1}} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>{setRefreshing(true);load()}} />}>
        {filtered.length === 0 ? (
          <View style={s.empty}>
            <Ionicons name="clipboard-outline" size={56} color="#ccc" />
            <Text style={s.emptyTxt}>No tasks in this category</Text>
          </View>
        ) : filtered.map(task => {
          const sColor = STATUS_COLORS[task.status] || '#999';
          const pColor = PRIORITY_COLORS[task.priority] || '#999';
          const due = fmtDate(task.due_date);
          const isOverdue = due?.startsWith('Overdue');
          const stDone = (task.subtasks||[]).filter(s=>s.completed).length;
          const stTotal = (task.subtasks||[]).length;

          return (
            <TouchableOpacity key={task.task_id} style={s.card} onPress={()=>openDetail(task)} activeOpacity={0.7} data-testid={`task-card-${task.task_id}`}>
              <View style={[s.cardBorder,{backgroundColor:sColor}]} />
              <View style={s.cardBody}>
                <View style={s.cardTop}>
                  <Text style={s.cardId}>{task.task_id}</Text>
                  <View style={[s.badge,{backgroundColor:sColor+'20'}]}><Text style={[s.badgeTxt,{color:sColor}]}>{STATUS_LABELS[task.status]}</Text></View>
                </View>
                <Text style={s.cardTitle} numberOfLines={2}>{task.title}</Text>
                <View style={s.cardMeta}>
                  <View style={[s.badge,{backgroundColor:pColor+'15'}]}><Text style={[s.badgeTxt,{color:pColor}]}>{task.priority}</Text></View>
                  {due && <Text style={[s.dueTxt,isOverdue&&{color:'#EF4444',fontWeight:'700'}]}>{due}</Text>}
                  {stTotal > 0 && <Text style={s.metaTxt}>{stDone}/{stTotal} subtasks</Text>}
                  {(task.comments||[]).length > 0 && <Text style={s.metaTxt}>{(task.comments||[]).length} comments</Text>}
                </View>
              </View>
            </TouchableOpacity>
          );
        })}
        <View style={{height:100}} />
      </ScrollView>

      {/* Create Task Modal */}
      <Modal visible={showCreate} animationType="slide" transparent onRequestClose={()=>setShowCreate(false)}>
        <View style={s.modalBg}>
          <View style={s.modalBox}>
            <ScrollView>
              <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:16}}>
                <Text style={{fontSize:18,fontWeight:'800',color:Colors.text}}>Create Task</Text>
                <TouchableOpacity onPress={()=>setShowCreate(false)}><Ionicons name="close" size={24} color="#999" /></TouchableOpacity>
              </View>

              {templates.length > 0 && (
                <View style={s.formGroup}>
                  <Text style={s.formLabel}>Use Template (optional)</Text>
                  <View style={s.pickerWrap}>
                    {[{v:'',l:'Blank Task'},...templates.map((t:any)=>({v:t.template_id,l:t.name}))].map(o => (
                      <TouchableOpacity key={o.v} style={[s.chip,selTemplate===o.v&&s.chipActive]} onPress={()=>{setSelTemplate(o.v);if(o.v){const t=templates.find((x:any)=>x.template_id===o.v);if(t){setNewTitle(t.name);setNewPriority(t.priority);}}}}>
                        <Text style={[s.chipTxt,selTemplate===o.v&&s.chipTxtActive]}>{o.l}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </View>
              )}

              {!selTemplate && (
                <>
                  <View style={s.formGroup}>
                    <Text style={s.formLabel}>Title *</Text>
                    <TextInput style={s.formInput} placeholder="Task title..." value={newTitle} onChangeText={setNewTitle} testID="new-task-title" data-testid="new-task-title" />
                  </View>
                  <View style={s.formGroup}>
                    <Text style={s.formLabel}>Description</Text>
                    <TextInput style={[s.formInput,{height:70,textAlignVertical:'top'}]} placeholder="Description..." value={newDesc} onChangeText={setNewDesc} multiline />
                  </View>
                </>
              )}

              <View style={s.formGroup}>
                <Text style={s.formLabel}>Assign To {newAssignees.length ? `(${newAssignees.length})` : '(leave empty = self)'}</Text>
                <MultiUserSelect users={users} selected={newAssignees} onChange={setNewAssignees} placeholder="Search employees to assign..." testIDPrefix="assignee" />
              </View>

              <View style={s.formGroup}>
                <Text style={s.formLabel}>Followers (notified, can&apos;t action){newFollowers.length?` (${newFollowers.length})`:''}</Text>
                <MultiUserSelect users={users} selected={newFollowers} onChange={setNewFollowers} exclude={newAssignees} placeholder="Search employees to follow..." testIDPrefix="follower" />
              </View>

              {newAssignees.length > 1 && (
                <View style={s.formGroup}>
                  <TouchableOpacity style={s.toggleRow} onPress={()=>setSeparateCopies(v=>!v)} testID="separate-copies-toggle" data-testid="separate-copies-toggle">
                    <Ionicons name={separateCopies?'checkbox':'square-outline'} size={22} color={separateCopies?Colors.primary:'#ccc'} />
                    <View style={{flex:1}}>
                      <Text style={{fontSize:13,fontWeight:'600',color:Colors.text}}>Separate copy per person</Text>
                      <Text style={{fontSize:11,color:Colors.textSecondary}}>{separateCopies?'Each person gets their own private task to track individually.':'One shared task — everyone sees the same task & status.'}</Text>
                    </View>
                  </TouchableOpacity>
                </View>
              )}

              <View style={s.formGroup}>
                <Text style={s.formLabel}>Priority</Text>
                <View style={{flexDirection:'row',gap:6}}>
                  {(['low','medium','high','critical'] as const).map(p => (
                    <TouchableOpacity key={p} style={[s.chip,newPriority===p&&{backgroundColor:PRIORITY_COLORS[p]}]} onPress={()=>setNewPriority(p)}>
                      <Text style={[s.chipTxt,newPriority===p&&{color:'#fff'}]}>{p}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>

              <View style={s.formGroup}>
                <Text style={s.formLabel}>Due Date (DD/MM/YYYY)</Text>
                <DateInput style={s.formInput} value={newDue} onChangeISO={setNewDue} testID="new-task-due" />
              </View>

              <TouchableOpacity style={s.submitBtn} onPress={createTask} disabled={busy} testID="submit-task-btn" data-testid="submit-task-btn">
                {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.submitBtnTxt}>{selTemplate?'Create from Template':'Create Task'}</Text>}
              </TouchableOpacity>
              <View style={{height:30}} />
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Detail Modal */}
      <Modal visible={!!detail} animationType="slide" transparent onRequestClose={()=>setDetail(null)}>
        {detail && (
          <View style={s.modalBg}>
            <View style={s.modalBox}>
              <ScrollView>
                {/* Header */}
                <View style={s.modalHeader}>
                  <View style={{flex:1}}>
                    <Text style={s.modalId}>{detail.task_id}</Text>
                    <Text style={s.modalTitle}>{detail.title}</Text>
                  </View>
                  <View style={{flexDirection:'row',alignItems:'center',gap:10}}>
                    {!isAssignee(detail) && (() => {
                      const watching = (detail.followers||[]).includes(user?.employee_id||'');
                      return (
                        <TouchableOpacity onPress={()=>toggleWatch(detail)} disabled={busy} style={[s.watchBtn, watching && s.watchBtnOn]} testID="watch-toggle" data-testid="watch-toggle">
                          <Ionicons name={watching?'eye':'eye-outline'} size={15} color={watching?'#fff':'#6366F1'} />
                          <Text style={[s.watchTxt, watching && {color:'#fff'}]}>{watching?'Following':'Watch'}</Text>
                        </TouchableOpacity>
                      );
                    })()}
                    <TouchableOpacity onPress={()=>setDetail(null)} data-testid="close-detail"><Ionicons name="close" size={24} color="#999" /></TouchableOpacity>
                  </View>
                </View>

                {/* Status + Priority */}
                <View style={s.rowWrap}>
                  <View style={[s.badge,{backgroundColor:(STATUS_COLORS[detail.status]||'#999')+'20',paddingHorizontal:12,paddingVertical:4}]}>
                    <Text style={[s.badgeTxt,{color:STATUS_COLORS[detail.status]||'#999'}]}>{STATUS_LABELS[detail.status]}</Text>
                  </View>
                  <View style={[s.badge,{backgroundColor:(PRIORITY_COLORS[detail.priority]||'#999')+'15',paddingHorizontal:12,paddingVertical:4}]}>
                    <Text style={[s.badgeTxt,{color:PRIORITY_COLORS[detail.priority]||'#999',textTransform:'uppercase'}]}>{detail.priority}</Text>
                  </View>
                  {detail.category && <View style={[s.badge,{backgroundColor:'#f0f0f0'}]}><Text style={s.badgeTxt}>{detail.category}</Text></View>}
                </View>

                {detail.description ? <Text style={s.descTxt}>{detail.description}</Text> : null}

                {!isAssignee(detail) && (detail.followers||[]).includes(user?.employee_id||'') && (
                  <View style={s.followBanner} data-testid="following-banner" testID="following-banner">
                    <Ionicons name="eye-outline" size={15} color="#6366F1" />
                    <Text style={s.followBannerTxt}>You&apos;re following this task (view only).</Text>
                  </View>
                )}

                {/* Info */}
                <View style={s.infoGrid}>
                  <View style={s.infoItem}><Text style={s.infoLbl}>Due Date</Text><Text style={s.infoVal}>{fmtDate(detail.due_date) || 'None'}</Text></View>
                  <View style={s.infoItem}><Text style={s.infoLbl}>Assigned By</Text><Text style={s.infoVal}>{nameOf(detail.assigned_by)}</Text></View>
                  <View style={s.infoItem}><Text style={s.infoLbl}>Assigned To</Text><Text style={s.infoVal} testID="detail-assignees" data-testid="detail-assignees">{assignedNames(detail) || '—'}</Text></View>
                  {followerNames(detail) ? <View style={s.infoItem}><Text style={s.infoLbl}>Followers</Text><Text style={s.infoVal} testID="detail-followers" data-testid="detail-followers">{followerNames(detail)}</Text></View> : null}
                  {detail.is_recurring && <View style={s.infoItem}><Text style={s.infoLbl}>Recurring</Text><Text style={s.infoVal}>{detail.recurrence_pattern}</Text></View>}
                </View>

                {/* Actions */}
                {isAssignee(detail) && (TRANSITIONS[detail.status] || []).length > 0 && (
                  <View style={s.actionRow}>
                    {(TRANSITIONS[detail.status]||[]).map(ns => (
                      <TouchableOpacity key={ns} style={[s.actionBtn,{backgroundColor:STATUS_COLORS[ns]}]} onPress={()=>changeStatus(detail,ns)} disabled={busy} data-testid={`action-${ns}`}>
                        {busy ? <ActivityIndicator color="#fff" size="small" /> : <Text style={s.actionTxt}>{ACTION_LABELS[ns]||STATUS_LABELS[ns]}</Text>}
                      </TouchableOpacity>
                    ))}
                  </View>
                )}
                {detail.status === 'rejected' && (
                  <View style={s.rejBox}><Ionicons name="alert-circle" size={16} color="#EF4444" /><Text style={s.rejTxt}>Task was rejected. You can restart working on it.</Text></View>
                )}

                {/* Subtasks */}
                {(detail.subtasks||[]).length > 0 && (
                  <View style={s.section}>
                    <Text style={s.sectionTitle}>Subtasks ({(detail.subtasks||[]).filter(s=>s.completed).length}/{(detail.subtasks||[]).length})</Text>
                    <View style={s.progressBar}><View style={[s.progressFill,{width:`${Math.round((detail.subtasks||[]).filter(s=>s.completed).length/(detail.subtasks||[]).length*100)}%`}]} /></View>
                    {(detail.subtasks||[]).map((st,i) => (
                      <TouchableOpacity key={i} style={s.subtaskRow} onPress={()=> isAssignee(detail) && toggleSubtask(detail,st.idx)} data-testid={`subtask-${i}`}>
                        <Ionicons name={st.completed?'checkbox':'square-outline'} size={22} color={st.completed?'#10B981':'#ccc'} />
                        <Text style={[s.subtaskTxt,st.completed&&{textDecorationLine:'line-through',color:'#999'}]}>{st.title}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                )}

                {/* Comments */}
                <View style={s.section}>
                  <Text style={s.sectionTitle}>Comments ({(detail.comments||[]).length})</Text>
                  {(detail.comments||[]).map(cm => (
                    <View key={cm.id} style={s.commentBox}>
                      <View style={s.commentHead}><Text style={s.commentName}>{cm.employee_name||cm.employee_id}</Text><Text style={s.commentTime}>{isoToDisplayDateTime(cm.created_at)}</Text></View>
                      {renderComment(cm)}
                    </View>
                  ))}
                  {mentionQuery !== null && (
                    <View style={s.mentionBox} data-testid="mention-dropdown">
                      {taskPeople(detail).filter(u => u.employee_id !== user?.employee_id && (mentionQuery==='' || u.name.toLowerCase().includes(mentionQuery.toLowerCase()) || u.employee_id.includes(mentionQuery))).slice(0,8).map(u => (
                        <TouchableOpacity key={u.employee_id} style={s.mentionRow} onPress={()=>pickMention(u)} testID={`mention-opt-${u.employee_id}`} data-testid={`mention-opt-${u.employee_id}`}>
                          <Ionicons name="at" size={14} color="#6366F1" />
                          <Text style={{fontSize:13,color:Colors.text,flex:1}} numberOfLines={1}>{u.name} <Text style={{color:'#aaa',fontSize:11}}>#{u.employee_id}</Text></Text>
                        </TouchableOpacity>
                      ))}
                      <Text style={s.mentionHint}>Mentions are limited to this task&apos;s members &amp; followers.</Text>
                    </View>
                  )}
                  <View style={s.commentInput}>
                    <TextInput style={s.commentField} placeholder="Add comment... (type @ to mention task members)" value={comment} onChangeText={onCommentChange} multiline testID="comment-input" data-testid="comment-input" />
                    <TouchableOpacity style={s.commentSend} onPress={()=>addComment(detail)} disabled={busy||!comment.trim()} testID="send-comment" data-testid="send-comment">
                      <Ionicons name="send" size={18} color={comment.trim()?Colors.primary:'#ccc'} />
                    </TouchableOpacity>
                  </View>
                </View>

                {/* Activity */}
                {(detail.activity_log||[]).length > 0 && (
                  <View style={s.section}>
                    <Text style={s.sectionTitle}>Activity</Text>
                    {(detail.activity_log||[]).slice().reverse().slice(0,5).map((log,i) => (
                      <View key={i} style={s.logRow}><Text style={s.logTime}>{isoToDisplayDateTime(log.at)}</Text><Text style={s.logTxt}>{log.by}: {log.action}{log.details?' - '+log.details:''}</Text></View>
                    ))}
                  </View>
                )}
                <View style={{height:40}} />
              </ScrollView>
            </View>
          </View>
        )}
      </Modal>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container:{flex:1,backgroundColor:Colors.background},
  center:{flex:1,justifyContent:'center',alignItems:'center'},
  loadTxt:{marginTop:12,color:Colors.textSecondary},
  header:{paddingHorizontal:20,paddingTop:16,paddingBottom:8},
  headerTitle:{fontSize:24,fontWeight:'800',color:Colors.text},
  headerSub:{fontSize:13,color:Colors.textSecondary,marginTop:2},
  statsRow:{flexDirection:'row',paddingHorizontal:16,gap:8,marginBottom:8},
  stat:{flex:1,backgroundColor:Colors.cardBackground,borderRadius:10,padding:12,borderTopWidth:3,alignItems:'center'},
  statNum:{fontSize:22,fontWeight:'800'},
  statLbl:{fontSize:11,color:Colors.textSecondary,marginTop:2},
  filterRow:{maxHeight:44,marginBottom:8},
  filterTab:{paddingHorizontal:16,paddingVertical:8,borderRadius:20,backgroundColor:Colors.cardBackground},
  filterActive:{backgroundColor:Colors.primary},
  filterTxt:{fontSize:13,fontWeight:'600',color:Colors.textSecondary},
  filterTxtActive:{color:'#fff'},
  empty:{alignItems:'center',paddingTop:60},
  emptyTxt:{fontSize:14,color:'#999',marginTop:12},
  card:{flexDirection:'row',backgroundColor:Colors.cardBackground,borderRadius:12,marginHorizontal:16,marginBottom:10,overflow:'hidden',elevation:1,shadowColor:'#000',shadowOpacity:0.05,shadowRadius:4},
  cardBorder:{width:4},
  cardBody:{flex:1,padding:14},
  cardTop:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:4},
  cardId:{fontSize:11,color:'#999',fontWeight:'600'},
  badge:{paddingHorizontal:8,paddingVertical:2,borderRadius:6},
  badgeTxt:{fontSize:11,fontWeight:'600'},
  cardTitle:{fontSize:15,fontWeight:'700',color:Colors.text,marginBottom:6,lineHeight:20},
  cardMeta:{flexDirection:'row',flexWrap:'wrap',gap:8,alignItems:'center'},
  dueTxt:{fontSize:11,color:Colors.textSecondary},
  metaTxt:{fontSize:11,color:'#aaa'},
  // Modal
  modalBg:{flex:1,backgroundColor:'rgba(0,0,0,0.4)',justifyContent:'flex-end'},
  modalBox:{backgroundColor:Colors.background,borderTopLeftRadius:20,borderTopRightRadius:20,maxHeight:'92%',paddingHorizontal:20,paddingTop:20},
  modalHeader:{flexDirection:'row',alignItems:'flex-start',marginBottom:12},
  modalId:{fontSize:11,color:'#999',fontWeight:'600'},
  modalTitle:{fontSize:18,fontWeight:'800',color:Colors.text,marginTop:2},
  rowWrap:{flexDirection:'row',flexWrap:'wrap',gap:8,marginBottom:12},
  descTxt:{fontSize:14,color:Colors.text,lineHeight:22,backgroundColor:Colors.cardBackground,padding:12,borderRadius:10,marginBottom:12},
  infoGrid:{flexDirection:'row',flexWrap:'wrap',gap:10,marginBottom:14},
  infoItem:{backgroundColor:Colors.cardBackground,borderRadius:8,padding:10,minWidth:'45%' as any},
  infoLbl:{fontSize:11,color:Colors.textSecondary},
  infoVal:{fontSize:13,fontWeight:'700',color:Colors.text,marginTop:2},
  actionRow:{flexDirection:'row',gap:10,marginBottom:14},
  actionBtn:{flex:1,paddingVertical:12,borderRadius:10,alignItems:'center'},
  actionTxt:{color:'#fff',fontSize:14,fontWeight:'700'},
  rejBox:{flexDirection:'row',alignItems:'center',gap:8,backgroundColor:'#FEE2E2',padding:12,borderRadius:10,marginBottom:14},
  rejTxt:{fontSize:13,color:'#991B1B',flex:1},
  section:{marginBottom:16},
  sectionTitle:{fontSize:15,fontWeight:'700',color:Colors.text,marginBottom:8},
  progressBar:{height:5,backgroundColor:'#E5E7EB',borderRadius:3,marginBottom:10},
  progressFill:{height:'100%',backgroundColor:'#10B981',borderRadius:3},
  subtaskRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:8,borderBottomWidth:1,borderBottomColor:'#f0f0f0'},
  subtaskTxt:{fontSize:14,color:Colors.text,flex:1},
  commentBox:{backgroundColor:Colors.cardBackground,borderRadius:10,padding:10,marginBottom:6},
  commentHead:{flexDirection:'row',justifyContent:'space-between',marginBottom:4},
  commentName:{fontSize:12,fontWeight:'700',color:Colors.primary},
  commentTime:{fontSize:10,color:'#999'},
  commentBody:{fontSize:13,color:Colors.text,lineHeight:18},
  commentInput:{flexDirection:'row',alignItems:'center',backgroundColor:Colors.cardBackground,borderRadius:10,paddingHorizontal:12,marginTop:8},
  mentionBox:{backgroundColor:Colors.cardBackground,borderRadius:10,borderWidth:1,borderColor:'#C7D2FE',marginTop:8,overflow:'hidden'},
  mentionRow:{flexDirection:'row',alignItems:'center',gap:8,paddingVertical:9,paddingHorizontal:10,borderBottomWidth:1,borderBottomColor:'#EEF2FF'},
  mentionHint:{fontSize:10,color:'#9CA3AF',paddingHorizontal:10,paddingVertical:6},
  mentionChip:{color:'#4338CA',fontWeight:'700',backgroundColor:'#EEF2FF'},
  commentField:{flex:1,paddingVertical:10,fontSize:14,color:Colors.text,maxHeight:80},
  commentSend:{padding:8},
  createBtn:{flexDirection:'row',alignItems:'center',gap:6,backgroundColor:Colors.primary,paddingHorizontal:14,paddingVertical:8,borderRadius:10},
  createBtnTxt:{color:'#fff',fontSize:13,fontWeight:'700'},
  formGroup:{marginBottom:14},
  formLabel:{fontSize:12,fontWeight:'600',color:Colors.textSecondary,marginBottom:6},
  formInput:{backgroundColor:Colors.cardBackground,borderRadius:10,padding:12,fontSize:14,color:Colors.text,borderWidth:1,borderColor:'#e5e7eb'},
  pickerWrap:{flexDirection:'row',flexWrap:'wrap',gap:6},
  chip:{paddingHorizontal:12,paddingVertical:7,borderRadius:16,backgroundColor:Colors.cardBackground,borderWidth:1,borderColor:'#e5e7eb'},
  chipActive:{backgroundColor:Colors.primary,borderColor:Colors.primary},
  chipTxt:{fontSize:12,fontWeight:'600',color:Colors.textSecondary},
  chipTxtActive:{color:'#fff'},
  userList:{maxHeight:160,marginTop:6,borderWidth:1,borderColor:'#e5e7eb',borderRadius:8,backgroundColor:Colors.cardBackground},
  userRow:{flexDirection:'row',alignItems:'center',gap:8,paddingVertical:9,paddingHorizontal:10,borderBottomWidth:1,borderBottomColor:'#f0f0f0'},
  toggleRow:{flexDirection:'row',alignItems:'center',gap:10,backgroundColor:Colors.cardBackground,borderRadius:10,padding:12,borderWidth:1,borderColor:'#e5e7eb'},
  followBanner:{flexDirection:'row',alignItems:'center',gap:8,backgroundColor:'#EEF2FF',borderRadius:8,padding:10,marginTop:10},
  followBannerTxt:{fontSize:12,color:'#4338CA',fontWeight:'600',flex:1},
  watchBtn:{flexDirection:'row',alignItems:'center',gap:5,borderWidth:1,borderColor:'#6366F1',borderRadius:20,paddingHorizontal:12,paddingVertical:6},
  watchBtnOn:{backgroundColor:'#6366F1',borderColor:'#6366F1'},
  watchTxt:{fontSize:12,fontWeight:'700',color:'#6366F1'},
  submitBtn:{backgroundColor:Colors.primary,paddingVertical:14,borderRadius:12,alignItems:'center',marginTop:8},
  submitBtnTxt:{color:'#fff',fontSize:15,fontWeight:'700'},
  logRow:{flexDirection:'row',gap:8,paddingVertical:4,borderBottomWidth:1,borderBottomColor:'#f5f5f5'},
  logTime:{fontSize:10,color:'#999',width:110},
  logTxt:{fontSize:12,color:Colors.textSecondary,flex:1},
});
