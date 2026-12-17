import React, { useState, useEffect, useCallback, useRef } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, Platform, ActivityIndicator, Switch, PanResponder, Animated } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Svg, { Line } from 'react-native-svg';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { workflowAPI } from '../../services/api';
import { Step, FormField, AutomationRule, AutomationAction, prettyRole, TRIGGER_LABELS } from '../../constants/workflowHelpers';
import { BackButton } from '../../components/BackButton';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
const OWNER_IDS = ['007'];
const genId = () => Math.random().toString(36).slice(2, 10);
const keyFromLabel = (l: string) => l.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || `field_${genId()}`;

const NODE_W = 170;
const NODE_H = 64;

export default function WorkflowEditor() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const user = useAuthStore((s) => s.user);
  const canBuild = !!user && (user.role === 'superadmin' || user.role === 'hr' || OWNER_IDS.includes(user.employee_id));

  const [loading, setLoading] = useState(!!id);
  const [saving, setSaving] = useState(false);
  const [view, setView] = useState<'form' | 'flow'>('form');
  const [roles, setRoles] = useState<string[]>([]);
  const [fieldTypes, setFieldTypes] = useState<string[]>(['text', 'textarea', 'number', 'date', 'select', 'checkbox']);
  const [triggers, setTriggers] = useState<string[]>(['on_submit', 'on_approve', 'on_reject', 'on_complete']);
  const [actionTypes, setActionTypes] = useState<string[]>(['notify', 'assign', 'set_status', 'set_user_field', 'create_ticket']);
  const [actionLabels, setActionLabels] = useState<Record<string, string>>({ notify: 'Notify', assign: 'Assign', set_status: 'Set status', set_user_field: 'Update field', create_ticket: 'Open ticket' });
  const [ticketCategories, setTicketCategories] = useState<string[]>(['IT', 'Operations', 'Maintenance']);
  const [ticketPriorities, setTicketPriorities] = useState<string[]>(['critical', 'high', 'medium', 'low']);

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [requestType, setRequestType] = useState('General Request');
  const [formFields, setFormFields] = useState<(FormField & { _id: string })[]>([]);
  const [steps, setSteps] = useState<(Step & { _id: string })[]>([]);
  const [rules, setRules] = useState<(AutomationRule & { _id: string })[]>([]);
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});

  useEffect(() => {
    workflowAPI.getMeta().then((r) => {
      if (r.data?.roles) setRoles(r.data.roles);
      if (r.data?.field_types) setFieldTypes(r.data.field_types);
      if (r.data?.triggers) setTriggers(r.data.triggers);
      if (r.data?.action_types) setActionTypes(r.data.action_types);
      if (r.data?.action_labels) setActionLabels(r.data.action_labels);
      if (r.data?.ticket_categories) setTicketCategories(r.data.ticket_categories);
      if (r.data?.ticket_priorities) setTicketPriorities(r.data.ticket_priorities);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (!id || !user) { setLoading(false); return; }
    workflowAPI.getDefinition(id, user.employee_id).then((r) => {
      const d = r.data;
      setName(d.name || '');
      setDescription(d.description || '');
      setRequestType(d.request_type || 'General Request');
      setFormFields((d.form_fields || []).map((f: FormField) => ({ ...f, _id: genId() })));
      setSteps((d.steps || []).map((s: Step) => ({ ...s, _id: s.id || genId() })));
      setRules((d.automation_rules || []).map((ru: AutomationRule) => ({ ...ru, _id: ru.id || genId() })));
      setPositions((d.canvas && d.canvas.positions) || {});
    }).catch(() => {}).finally(() => setLoading(false));
  }, [id, user]);

  // ---- field ops ----
  const addField = () => setFormFields((p) => [...p, { _id: genId(), key: '', label: '', type: 'text', required: false, options: [], placeholder: '' }]);
  const updField = (i: number, patch: Partial<FormField>) => setFormFields((p) => p.map((f, idx) => idx === i ? { ...f, ...patch } : f));
  const delField = (i: number) => setFormFields((p) => p.filter((_, idx) => idx !== i));

  // ---- step ops ----
  const addStep = () => setSteps((p) => [...p, { _id: genId(), id: genId(), name: `Step ${p.length + 1}`, approver_type: 'role', approver_role: roles[0] || 'manager', allow_reject: true }]);
  const updStep = (i: number, patch: Partial<Step>) => setSteps((p) => p.map((s, idx) => idx === i ? { ...s, ...patch } : s));
  const delStep = (i: number) => setSteps((p) => p.filter((_, idx) => idx !== i));
  const moveStep = (i: number, dir: -1 | 1) => setSteps((p) => {
    const j = i + dir; if (j < 0 || j >= p.length) return p;
    const n = [...p]; [n[i], n[j]] = [n[j], n[i]]; return n;
  });
  const reorderSteps = (from: number, to: number) => setSteps((p) => {
    if (from === to || from < 0 || to < 0 || from >= p.length || to >= p.length) return p;
    const n = [...p]; const [m] = n.splice(from, 1); n.splice(to, 0, m); return n;
  });

  // ---- rule ops ----
  const addRule = () => setRules((p) => [...p, { _id: genId(), id: genId(), name: `Rule ${p.length + 1}`, trigger: 'on_submit', actions: [{ type: 'notify', target_type: 'submitter', message: '' }] }]);
  const updRule = (i: number, patch: Partial<AutomationRule>) => setRules((p) => p.map((r, idx) => idx === i ? { ...r, ...patch } : r));
  const delRule = (i: number) => setRules((p) => p.filter((_, idx) => idx !== i));
  const updAction = (ri: number, ai: number, patch: Partial<AutomationAction>) =>
    setRules((p) => p.map((r, idx) => idx !== ri ? r : { ...r, actions: r.actions.map((a, aIdx) => aIdx === ai ? { ...a, ...patch } : a) }));
  const addAction = (ri: number) => setRules((p) => p.map((r, idx) => idx !== ri ? r : { ...r, actions: [...r.actions, { type: 'notify', target_type: 'submitter', message: '' }] }));
  const delAction = (ri: number, ai: number) => setRules((p) => p.map((r, idx) => idx !== ri ? r : { ...r, actions: r.actions.filter((_, aIdx) => aIdx !== ai) }));

  const save = async (activate: boolean) => {
    if (!user) return;
    if (!name.trim()) { if (Platform.OS === 'web') window.alert('Workflow name is required'); return; }
    if (steps.length === 0) { if (Platform.OS === 'web') window.alert('Add at least one approval step'); return; }
    const body = {
      employee_id: user.employee_id,
      name: name.trim(),
      description,
      request_type: requestType.trim() || 'General Request',
      status: activate ? 'active' : (id ? undefined : 'draft'),
      form_fields: formFields.map(({ _id, ...f }) => ({ ...f, key: f.key.trim() || keyFromLabel(f.label), options: f.options || [] })),
      steps: steps.map(({ _id, ...s }) => ({ ...s, id: s.id || _id })),
      automation_rules: rules.map(({ _id, ...r }) => ({ ...r, id: r.id || _id })),
      canvas: { positions },
      submit_roles: [],
    };
    setSaving(true);
    try {
      let savedId = id;
      if (id) await workflowAPI.updateDefinition(id, body);
      else { const res = await workflowAPI.createDefinition(body); savedId = res.data?.id; }
      if (activate && savedId) await workflowAPI.setStatus(savedId, user.employee_id, 'active');
      if (Platform.OS === 'web') window.alert(activate ? 'Workflow saved & activated!' : 'Workflow saved!');
      router.replace('/workflows/builder' as any);
    } catch (e: any) {
      if (Platform.OS === 'web') window.alert(e?.response?.data?.detail || 'Could not save workflow');
    } finally {
      setSaving(false);
    }
  };

  if (!canBuild) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.empty}><Ionicons name="lock-closed" size={28} color={Colors.error} /><Text style={styles.emptyText}>Only SuperAdmin or HR can build workflows.</Text></View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title={<>{id ? 'Edit Workflow' : 'New Workflow'}</>} onBack={() => router.back()} right={<HeaderActions><View style={styles.viewToggle}>
          {(['form', 'flow'] as const).map((v) => (
            <TouchableOpacity key={v} style={[styles.toggleBtn, view === v && styles.toggleBtnActive]} onPress={() => setView(v)} testID={`wf-view-${v}`} data-testid={`wf-view-${v}`}>
              <Ionicons name={v === 'form' ? 'list' : 'git-network'} size={15} color={view === v ? Colors.white : Colors.textSecondary} />
              <Text style={[styles.toggleText, view === v && styles.toggleTextActive]}>{v === 'form' ? 'Form' : 'Flow'}</Text>
            </TouchableOpacity>
          ))}
        </View></HeaderActions>} />

      {loading ? (
        <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />
      ) : view === 'flow' ? (
        <FlowCanvas steps={steps} rules={rules} positions={positions} setPositions={setPositions}
          onTapStep={(i) => { setView('form'); }} onReorderStep={reorderSteps} requestType={requestType} />
      ) : (
        <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 80 }}>
          {/* DETAILS */}
          <Section title="Details" icon="information-circle">
            <Label text="Workflow Name *" />
            <Input value={name} onChangeText={setName} placeholder="e.g. Asset Request" testID="wf-name" />
            <Label text="Request Type" />
            <Input value={requestType} onChangeText={setRequestType} placeholder="e.g. IT Asset" testID="wf-request-type" />
            <Label text="Description" />
            <Input value={description} onChangeText={setDescription} placeholder="What is this workflow for?" multiline testID="wf-description" />
          </Section>

          {/* FORM FIELDS */}
          <Section title="Request Form" icon="create" onAdd={addField} addLabel="Add Field" addTestId="wf-add-field">
            {formFields.length === 0 && <Text style={styles.hint}>No fields yet — the requester will only enter a title.</Text>}
            {formFields.map((f, i) => (
              <View key={f._id} style={styles.subCard} testID={`wf-field-row-${i}`}>
                <View style={styles.subTop}>
                  <TextInput style={styles.inlineInput} value={f.label} onChangeText={(t) => updField(i, { label: t, key: f.key || keyFromLabel(t) })} placeholder="Field label" placeholderTextColor={Colors.textDisabled} testID={`wf-field-label-${i}`} />
                  <TouchableOpacity onPress={() => delField(i)} testID={`wf-del-field-${i}`}><Ionicons name="trash-outline" size={18} color={Colors.error} /></TouchableOpacity>
                </View>
                <PillRow options={fieldTypes} value={f.type} onPick={(t) => updField(i, { type: t as any })} testPrefix={`wf-field-type-${i}`} />
                {f.type === 'select' && (
                  <Input value={(f.options || []).join(', ')} onChangeText={(t) => updField(i, { options: t.split(',').map((s) => s.trim()).filter(Boolean) })} placeholder="Options, comma separated" testID={`wf-field-options-${i}`} />
                )}
                <View style={styles.switchRow}>
                  <Text style={styles.switchLabel}>Required</Text>
                  <Switch value={!!f.required} onValueChange={(v) => updField(i, { required: v })} trackColor={{ true: Colors.primary }} testID={`wf-field-required-${i}`} />
                </View>
              </View>
            ))}
          </Section>

          {/* STEPS */}
          <Section title="Approval Chain" icon="git-branch" onAdd={addStep} addLabel="Add Step" addTestId="wf-add-step">
            {steps.length === 0 && <Text style={styles.hint}>Add at least one approval step.</Text>}
            {steps.map((s, i) => (
              <View key={s._id} style={styles.subCard} testID={`wf-step-row-${i}`}>
                <View style={styles.subTop}>
                  <View style={styles.stepNum}><Text style={styles.stepNumText}>{i + 1}</Text></View>
                  <TextInput style={styles.inlineInput} value={s.name} onChangeText={(t) => updStep(i, { name: t })} placeholder="Step name" placeholderTextColor={Colors.textDisabled} testID={`wf-step-name-${i}`} />
                  <TouchableOpacity onPress={() => moveStep(i, -1)} testID={`wf-step-up-${i}`}><Ionicons name="chevron-up" size={18} color={Colors.dustyLavender} /></TouchableOpacity>
                  <TouchableOpacity onPress={() => moveStep(i, 1)} testID={`wf-step-down-${i}`}><Ionicons name="chevron-down" size={18} color={Colors.dustyLavender} /></TouchableOpacity>
                  <TouchableOpacity onPress={() => delStep(i)} testID={`wf-del-step-${i}`}><Ionicons name="trash-outline" size={18} color={Colors.error} /></TouchableOpacity>
                </View>
                <PillRow options={['role', 'user']} labels={{ role: 'By Role', user: 'By Person' }} value={s.approver_type} onPick={(t) => updStep(i, { approver_type: t as any })} testPrefix={`wf-step-atype-${i}`} />
                {s.approver_type === 'role' ? (
                  <PillRow options={roles} value={s.approver_role || ''} onPick={(r) => updStep(i, { approver_role: r })} label={prettyRole} testPrefix={`wf-step-role-${i}`} />
                ) : (
                  <Input value={s.approver_user_id || ''} onChangeText={(t) => updStep(i, { approver_user_id: t })} placeholder="Approver employee ID (e.g. 007)" testID={`wf-step-user-${i}`} />
                )}
                <View style={styles.slaRow}>
                  <Text style={styles.miniLabel}>SLA hours (optional)</Text>
                  <TextInput
                    style={styles.slaInput}
                    value={s.sla_hours ? String(s.sla_hours) : ''}
                    onChangeText={(t) => updStep(i, { sla_hours: t ? (parseInt(t.replace(/[^0-9]/g, '')) || null) : null })}
                    placeholder="—" keyboardType="numeric"
                    placeholderTextColor={Colors.textDisabled}
                    testID={`wf-step-sla-${i}`}
                  />
                </View>
                {!!s.sla_hours && (
                  <>
                    <Text style={styles.miniLabel}>If overdue, escalate to</Text>
                    <PillRow options={['none', 'role', 'user']} labels={{ none: 'No one', role: 'A Role', user: 'A Person' }} value={s.escalate_to_type || 'none'} onPick={(t) => updStep(i, { escalate_to_type: t as any })} testPrefix={`wf-step-esc-${i}`} />
                    {s.escalate_to_type === 'role' && <PillRow options={roles} value={s.escalate_to_role || ''} onPick={(r) => updStep(i, { escalate_to_role: r })} label={prettyRole} testPrefix={`wf-step-escrole-${i}`} />}
                    {s.escalate_to_type === 'user' && <Input value={s.escalate_to_user_id || ''} onChangeText={(t) => updStep(i, { escalate_to_user_id: t })} placeholder="Escalation employee ID" testID={`wf-step-escuser-${i}`} />}
                  </>
                )}
              </View>
            ))}
          </Section>

          {/* AUTOMATION */}
          <Section title="Automation" icon="flash" onAdd={addRule} addLabel="Add Rule" addTestId="wf-add-rule">
            {rules.length === 0 && <Text style={styles.hint}>Optional — notify people automatically when things happen.</Text>}
            {rules.map((r, ri) => (
              <View key={r._id} style={styles.subCard} testID={`wf-rule-row-${ri}`}>
                <View style={styles.subTop}>
                  <TextInput style={styles.inlineInput} value={r.name} onChangeText={(t) => updRule(ri, { name: t })} placeholder="Rule name" placeholderTextColor={Colors.textDisabled} testID={`wf-rule-name-${ri}`} />
                  <TouchableOpacity onPress={() => delRule(ri)} testID={`wf-del-rule-${ri}`}><Ionicons name="trash-outline" size={18} color={Colors.error} /></TouchableOpacity>
                </View>
                <PillRow options={triggers} value={r.trigger} onPick={(t) => updRule(ri, { trigger: t as any })} label={(t) => TRIGGER_LABELS[t] || t} testPrefix={`wf-rule-trigger-${ri}`} />
                {r.actions.map((a, ai) => (
                  <View key={ai} style={styles.actionCard}>
                    <Text style={styles.actionTitle}>Action</Text>
                    <PillRow options={actionTypes} value={a.type || 'notify'} onPick={(t) => updAction(ri, ai, { type: t as any })} label={(t) => actionLabels[t] || t} testPrefix={`wf-action-type-${ri}-${ai}`} />
                    {(a.type === 'notify' || a.type === 'assign') && (
                      <>
                        <PillRow
                          options={a.type === 'assign' ? ['role', 'user'] : ['submitter', 'role', 'user']}
                          labels={{ submitter: 'Requester', role: 'A Role', user: 'A Person' }}
                          value={a.target_type} onPick={(t) => updAction(ri, ai, { target_type: t as any })}
                          testPrefix={`wf-action-target-${ri}-${ai}`} />
                        {a.target_type === 'role' && <PillRow options={roles} value={a.target_role || ''} onPick={(v) => updAction(ri, ai, { target_role: v })} label={prettyRole} testPrefix={`wf-action-role-${ri}-${ai}`} />}
                        {a.target_type === 'user' && <Input value={a.target_user_id || ''} onChangeText={(t) => updAction(ri, ai, { target_user_id: t })} placeholder="Employee ID" testID={`wf-action-user-${ri}-${ai}`} />}
                        {a.type === 'notify' && <Input value={a.message || ''} onChangeText={(t) => updAction(ri, ai, { message: t })} placeholder="Message" testID={`wf-action-msg-${ri}-${ai}`} />}
                      </>
                    )}
                    {a.type === 'set_status' && (
                      <Input value={a.status_label || ''} onChangeText={(t) => updAction(ri, ai, { status_label: t })} placeholder="Status label (e.g. Provisioned)" testID={`wf-action-status-${ri}-${ai}`} />
                    )}
                    {a.type === 'set_user_field' && (
                      <>
                        <Input value={a.field || ''} onChangeText={(t) => updAction(ri, ai, { field: t })} placeholder="Employee field name (e.g. designation)" testID={`wf-action-field-${ri}-${ai}`} />
                        <Input value={a.value || ''} onChangeText={(t) => updAction(ri, ai, { value: t })} placeholder="New value" testID={`wf-action-value-${ri}-${ai}`} />
                        <Text style={styles.miniLabel}>…or copy from a form field (optional)</Text>
                        <Input value={a.value_from || ''} onChangeText={(t) => updAction(ri, ai, { value_from: t })} placeholder="form field key" testID={`wf-action-valuefrom-${ri}-${ai}`} />
                      </>
                    )}
                    {a.type === 'create_ticket' && (
                      <>
                        <Text style={styles.miniLabel}>Category</Text>
                        <PillRow options={ticketCategories} value={a.ticket_category || 'IT'} onPick={(t) => updAction(ri, ai, { ticket_category: t })} testPrefix={`wf-action-tcat-${ri}-${ai}`} />
                        <Text style={styles.miniLabel}>Priority</Text>
                        <PillRow options={ticketPriorities} value={a.ticket_priority || 'medium'} onPick={(t) => updAction(ri, ai, { ticket_priority: t })} testPrefix={`wf-action-tpri-${ri}-${ai}`} />
                        <Input value={a.ticket_title || ''} onChangeText={(t) => updAction(ri, ai, { ticket_title: t })} placeholder="Ticket title (optional)" testID={`wf-action-ttitle-${ri}-${ai}`} />
                      </>
                    )}
                    {r.actions.length > 1 && <TouchableOpacity onPress={() => delAction(ri, ai)} style={styles.removeAction}><Text style={styles.removeActionText}>Remove action</Text></TouchableOpacity>}
                  </View>
                ))}
                <TouchableOpacity onPress={() => addAction(ri)} style={styles.addActionBtn} testID={`wf-add-action-${ri}`}><Ionicons name="add" size={14} color={Colors.primary} /><Text style={styles.addActionText}>Add action</Text></TouchableOpacity>
              </View>
            ))}
          </Section>
        </ScrollView>
      )}

      {/* Save bar */}
      <View style={styles.saveBar}>
        <TouchableOpacity style={[styles.saveBtn, styles.draftBtn]} disabled={saving} onPress={() => save(false)} testID="wf-save-draft" data-testid="wf-save-draft">
          <Text style={styles.draftText}>{saving ? 'Saving…' : 'Save'}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[styles.saveBtn, styles.activateBtn]} disabled={saving} onPress={() => save(true)} testID="wf-save-activate" data-testid="wf-save-activate">
          <Ionicons name="rocket" size={16} color={Colors.white} />
          <Text style={styles.activateText}>Save & Activate</Text>
        </TouchableOpacity>
      </View>
    </SafeAreaView>
  );
}

/* ───────────────── Visual flow canvas (draggable nodes + SVG connectors) ───────────────── */
function FlowCanvas({ steps, rules, positions, setPositions, onTapStep, onReorderStep, requestType }: any) {
  const nodes: { id: string; label: string; sub: string; color: string; kind: string; defX: number; defY: number; stepIndex?: number }[] = [];
  nodes.push({ id: 'start', label: 'Submit', sub: requestType || 'Request', color: Colors.primary, kind: 'start', defX: 30, defY: 20 });
  steps.forEach((s: any, i: number) => nodes.push({
    id: s._id, label: s.name || `Step ${i + 1}`, kind: 'step', stepIndex: i,
    sub: s.approver_type === 'role' ? prettyRole(s.approver_role) : `@${s.approver_user_id || '—'}`,
    color: '#2196F3', defX: 30, defY: 120 + i * 96,
  }));
  nodes.push({ id: 'end', label: 'Completed', sub: 'Fully approved', color: Colors.success, kind: 'end', defX: 30, defY: 120 + steps.length * 96 });
  rules.forEach((r: any, i: number) => nodes.push({
    id: r._id, label: r.name || `Rule ${i + 1}`, kind: 'rule',
    sub: (TRIGGER_LABELS[r.trigger] || r.trigger), color: Colors.warning, defX: 240, defY: 60 + i * 96,
  }));

  const posOf = (n: any) => positions[n.id] || { x: n.defX, y: n.defY };
  const chain = nodes.filter((n) => n.kind === 'start' || n.kind === 'step' || n.kind === 'end');
  const ruleNodes = nodes.filter((n) => n.kind === 'rule');
  const start = nodes.find((n) => n.kind === 'start')!;
  const maxY = Math.max(...nodes.map((n) => posOf(n).y + NODE_H)) + 40;
  const canvasH = Math.max(420, maxY);

  const onDropNode = (n: any, _x: number, y: number) => {
    if (n.kind !== 'step') return;
    const target = Math.max(0, Math.min(steps.length - 1, Math.round((y - 120) / 96)));
    if (target !== n.stepIndex) onReorderStep(n.stepIndex, target);
    // clear chain positions so all chain nodes reflow into the (new) ordered layout
    setPositions((p: any) => {
      const np = { ...p }; delete np['start']; delete np['end'];
      steps.forEach((s: any) => { delete np[s._id]; });
      return np;
    });
  };

  return (
    <ScrollView style={styles.content} contentContainerStyle={{ minHeight: canvasH + 20 }}>
      <Text style={styles.flowHint}>Drag a step up/down to reorder · drag any node to arrange · tap a step to edit.</Text>
      <View style={[styles.canvas, { height: canvasH }]} testID="wf-flow-canvas">
        <Svg style={StyleSheet.absoluteFill} height={canvasH} width={2000}>
          {chain.slice(0, -1).map((n, i) => {
            const a = posOf(n); const b = posOf(chain[i + 1]);
            return <Line key={`c-${i}`} x1={a.x + NODE_W / 2} y1={a.y + NODE_H} x2={b.x + NODE_W / 2} y2={b.y} stroke={Colors.primaryLight} strokeWidth={2} />;
          })}
          {ruleNodes.map((n) => {
            const a = posOf(start); const b = posOf(n);
            return <Line key={`r-${n.id}`} x1={a.x + NODE_W} y1={a.y + NODE_H / 2} x2={b.x} y2={b.y + NODE_H / 2} stroke={Colors.warning} strokeWidth={1.5} strokeDasharray="5,4" />;
          })}
        </Svg>
        {nodes.map((n) => (
          <DraggableNode key={n.id} node={n} pos={posOf(n)}
            onMove={(x, y) => setPositions((p: any) => ({ ...p, [n.id]: { x, y } }))}
            onTap={() => { if (n.kind === 'step') onTapStep(n.stepIndex); }}
            onDrop={(x: number, y: number) => onDropNode(n, x, y)} />
        ))}
      </View>
    </ScrollView>
  );
}

function DraggableNode({ node, pos, onMove, onTap, onDrop }: any) {
  const startPos = useRef({ x: pos.x, y: pos.y });
  const curPos = useRef({ x: pos.x, y: pos.y });
  curPos.current = { x: pos.x, y: pos.y };
  const moved = useRef(false);
  const pan = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: (_e, g) => Math.abs(g.dx) > 3 || Math.abs(g.dy) > 3,
      onPanResponderGrant: () => { startPos.current = { x: curPos.current.x, y: curPos.current.y }; moved.current = false; },
      onPanResponderMove: (_e, g) => {
        moved.current = true;
        const nx = Math.max(0, startPos.current.x + g.dx);
        const ny = Math.max(0, startPos.current.y + g.dy);
        curPos.current = { x: nx, y: ny };
        onMove(nx, ny);
      },
      onPanResponderRelease: () => {
        if (!moved.current) { onTap(); }
        else if (onDrop) { onDrop(curPos.current.x, curPos.current.y); }
      },
    })
  ).current;

  return (
    <Animated.View
      {...pan.panHandlers}
      style={[styles.node, { left: pos.x, top: pos.y, borderColor: node.color }]}
      // @ts-ignore web
      data-testid={`wf-node-${node.id}`}
    >
      <View style={[styles.nodeDot, { backgroundColor: node.color }]} />
      <Text style={styles.nodeLabel} numberOfLines={1}>{node.label}</Text>
      <Text style={styles.nodeSub} numberOfLines={1}>{node.sub}</Text>
    </Animated.View>
  );
}

/* ───────────────── small building blocks ───────────────── */
const Section = ({ title, icon, children, onAdd, addLabel, addTestId }: any) => (
  <View style={styles.section}>
    <View style={styles.sectionHead}>
      <View style={styles.sectionHeadLeft}><Ionicons name={icon} size={18} color={Colors.primary} /><Text style={styles.sectionTitle}>{title}</Text></View>
      {onAdd && (
        <TouchableOpacity style={styles.addBtn} onPress={onAdd} testID={addTestId} data-testid={addTestId}>
          <Ionicons name="add" size={16} color={Colors.primary} /><Text style={styles.addBtnText}>{addLabel}</Text>
        </TouchableOpacity>
      )}
    </View>
    {children}
  </View>
);

const Label = ({ text }: { text: string }) => <Text style={styles.label}>{text}</Text>;

const Input = ({ value, onChangeText, placeholder, multiline, testID }: any) => (
  <TextInput
    style={[styles.input, multiline && { height: 70, textAlignVertical: 'top' }]}
    value={value} onChangeText={onChangeText} placeholder={placeholder}
    placeholderTextColor={Colors.textDisabled} multiline={multiline}
    testID={testID}
    // @ts-ignore web
    data-testid={testID}
  />
);

const PillRow = ({ options, value, onPick, label, labels, testPrefix }: any) => (
  <View style={styles.pillRow}>
    {options.map((o: string) => {
      const text = labels ? (labels[o] || o) : (label ? label(o) : o);
      const active = value === o;
      return (
        <TouchableOpacity key={o} style={[styles.pill, active && styles.pillActive]} onPress={() => onPick(o)} testID={`${testPrefix}-${o}`} data-testid={`${testPrefix}-${o}`}>
          <Text style={[styles.pillText, active && styles.pillTextActive]}>{text}</Text>
        </TouchableOpacity>
      );
    })}
  </View>
);

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 14, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border, gap: 8 },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 10, flexShrink: 1 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.primary },
  viewToggle: { flexDirection: 'row', backgroundColor: Colors.background, borderRadius: 10, padding: 3 },
  toggleBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingVertical: 7, paddingHorizontal: 12, borderRadius: 8 },
  toggleBtnActive: { backgroundColor: Colors.primary },
  toggleText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  toggleTextActive: { color: Colors.white },
  content: { flex: 1, padding: 16 },
  section: { backgroundColor: Colors.white, borderRadius: 14, padding: 16, marginBottom: 14, ...Platform.select({ web: { boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }, default: { elevation: 2 } }) },
  sectionHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  sectionHeadLeft: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  addBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primaryLighter + '55', paddingVertical: 6, paddingHorizontal: 12, borderRadius: 8 },
  addBtnText: { fontSize: 13, fontWeight: '700', color: Colors.primary },
  label: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary, marginBottom: 6, marginTop: 6 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary, marginBottom: 4 },
  hint: { fontSize: 13, color: Colors.dustyLavender, fontStyle: 'italic' },
  slaRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 6 },
  miniLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600', marginTop: 8, marginBottom: 4 },
  slaInput: { width: 90, backgroundColor: Colors.white, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7, fontSize: 14, color: Colors.textPrimary, textAlign: 'center' },
  subCard: { backgroundColor: Colors.background, borderRadius: 12, padding: 12, marginBottom: 10, borderWidth: 1, borderColor: Colors.border },
  subTop: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  inlineInput: { flex: 1, backgroundColor: Colors.white, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 14, color: Colors.textPrimary },
  stepNum: { width: 26, height: 26, borderRadius: 13, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
  stepNumText: { color: Colors.white, fontWeight: '800', fontSize: 13 },
  pillRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8, marginTop: 2 },
  pill: { paddingVertical: 6, paddingHorizontal: 12, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.white },
  pillActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  pillText: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  pillTextActive: { color: Colors.white },
  switchRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 4 },
  switchLabel: { fontSize: 13, color: Colors.textSecondary, fontWeight: '600' },
  actionCard: { backgroundColor: Colors.white, borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1, borderColor: Colors.border },
  actionTitle: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, marginBottom: 6 },
  removeAction: { marginTop: 4 },
  removeActionText: { fontSize: 12, color: Colors.error, fontWeight: '600' },
  addActionBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 8 },
  addActionText: { fontSize: 13, color: Colors.primary, fontWeight: '700' },
  saveBar: { flexDirection: 'row', gap: 12, padding: 16, backgroundColor: Colors.white, borderTopWidth: 1, borderTopColor: Colors.border },
  saveBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 14, borderRadius: 12 },
  draftBtn: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.primary },
  draftText: { color: Colors.primary, fontWeight: '700', fontSize: 15 },
  activateBtn: { backgroundColor: Colors.primary },
  activateText: { color: Colors.white, fontWeight: '700', fontSize: 15 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 30 },
  emptyText: { color: Colors.textSecondary, fontSize: 14, textAlign: 'center' },
  // flow
  flowHint: { fontSize: 13, color: Colors.dustyLavender, marginBottom: 10, fontStyle: 'italic' },
  canvas: { backgroundColor: Colors.white, borderRadius: 14, position: 'relative', overflow: 'hidden', borderWidth: 1, borderColor: Colors.border },
  node: { position: 'absolute', width: NODE_W, height: NODE_H, backgroundColor: Colors.white, borderRadius: 12, borderWidth: 2, paddingHorizontal: 12, paddingVertical: 8, justifyContent: 'center', ...Platform.select({ web: { boxShadow: '0 3px 10px rgba(0,0,0,0.12)', cursor: 'grab' as any }, default: { elevation: 4 } }) },
  nodeDot: { position: 'absolute', top: 8, right: 8, width: 8, height: 8, borderRadius: 4 },
  nodeLabel: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  nodeSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
});
