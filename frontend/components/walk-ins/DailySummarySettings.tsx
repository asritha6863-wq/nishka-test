import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Switch, Alert, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { WColors } from './constants';

const notify = (title: string, msg: string) => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert(`${title}\n\n${msg}`);
  else Alert.alert(title, msg);
};

const COO_MODES = ['combined', 'per_store', 'both'];

const statusColor = (s: string) => {
  if (s === 'read' || s === 'delivered') return WColors.success;
  if (s === 'failed' || s === 'undelivered' || s === 'rejected') return WColors.danger;
  return WColors.textLight;
};

export const DailySummarySettings: React.FC<{ user: any }> = ({ user }) => {
  const eid = user?.employee_id;
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [candidates, setCandidates] = useState<any[]>([]);
  const [testResults, setTestResults] = useState<Record<string, any>>({});
  const [testingBranch, setTestingBranch] = useState<string | null>(null);
  const [deliveryStatus, setDeliveryStatus] = useState<Record<string, Record<string, any>>>({});
  const pollRef = React.useRef<Record<string, boolean>>({});
  const [log, setLog] = useState<any>(null);
  const [logLoading, setLogLoading] = useState(false);
  const [waApi, setWaApi] = useState<any>(null);
  const [waEdits, setWaEdits] = useState<Record<string, string>>({});
  // pt.268 — 6-store combined template proposal + verified adopt
  const [proposal, setProposal] = useState<any>(null);
  const [proposalLoading, setProposalLoading] = useState(false);
  const [proposalOpen, setProposalOpen] = useState(false);
  const [adoptName, setAdoptName] = useState('');
  const loadProposal = async () => {
    setProposalLoading(true);
    try {
      const r = await api.get(`/walk-ins/daily-summary/combined-template/proposal?employee_id=${eid}`);
      setProposal(r.data);
      const ready = r.data?.waba?.ready || [];
      setAdoptName((prev) => (ready.includes(prev) ? prev : (ready[0] || '')));
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not load the template proposal'); }
    setProposalLoading(false);
  };
  const copyBody = async () => {
    const txt = proposal?.body_text || '';
    if (Platform.OS === 'web' && typeof navigator !== 'undefined' && (navigator as any).clipboard) {
      try { await (navigator as any).clipboard.writeText(txt); notify('Copied', 'Template body copied — paste it into ConnectPanels → Message Templates.'); return; } catch { /* fall through */ }
    }
    notify('Template body', txt);
  };
  const adoptTemplate = async () => {
    const name = adoptName.trim();
    if (!name) return;
    const go = async () => {
      setSaving(true);
      try {
        const r = await api.post(`/walk-ins/daily-summary/combined-template/adopt-active?employee_id=${eid}`, { coo_template_name: name });
        notify('Switched', r.data?.note || `Combined report now uses ${name}.`);
        await load();
        await loadProposal();
      } catch (e: any) { notify('Not switched', e?.response?.data?.detail || 'Adopt failed'); }
      setSaving(false);
    };
    const msg = `Switch the nightly combined WhatsApp report to "${name}" covering ${(proposal?.recommended_stores || []).length} stores?\n\nThe template is verified as approved with ${proposal?.expected_param_count} variables before the switch.`;
    if (Platform.OS === 'web') { if (window.confirm(msg)) go(); }
    else Alert.alert('Adopt template', msg, [{ text: 'Cancel', style: 'cancel' }, { text: 'Adopt', onPress: go }]);
  };
  const loadWaApi = async () => {
    try { const r = await api.get(`/whatsapp/engati/config?employee_id=${eid}`); setWaApi(r.data); }
    catch { setWaApi(null); }
  };
  const saveWaApiPatch = async (patch: any = {}) => {
    setSaving(true);
    try {
      const cfg = waApi || {};
      const body: any = {
        api_base: waEdits.api_base ?? cfg.api_base,
        customer_id: waEdits.customer_id ?? cfg.customer_id,
        bot_key: waEdits.bot_key ?? cfg.bot_key,
        sender_number: waEdits.sender_number ?? cfg.sender_number,
        notification_template_name: waEdits.notification_template_name ?? cfg.notification_template_name,
        enabled: cfg.enabled,
        ...patch,
      };
      if (waEdits.api_key) body.api_key = waEdits.api_key;
      await api.put(`/whatsapp/engati/config?employee_id=${eid}`, body);
      setWaEdits({});
      await loadWaApi();
      notify('Saved', 'WhatsApp API settings updated.');
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to save WhatsApp API settings'); }
    setSaving(false);
  };
  const loadLog = async () => {
    setLogLoading(true);
    try { const r = await api.get(`/walk-ins/daily-summary/delivery-log?employee_id=${eid}`); setLog(r.data); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to load delivery log'); }
    setLogLoading(false);
  };

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get(`/walk-ins/daily-summary/settings?employee_id=${eid}`);
      setData(r.data);
      loadWaApi();
      if (r.data?.can_edit_global) {
        try {
          const cr = await api.get(`/walk-ins/daily-summary/recipient-candidates?employee_id=${eid}`);
          setCandidates(cr.data?.candidates || []);
        } catch { /* non-fatal */ }
      }
    } catch { notify('Error', 'Failed to load daily-summary settings'); }
    setLoading(false);
  };
  useEffect(() => { load(); }, [eid]);

  const saveGlobal = async (patch: any) => {
    setSaving(true);
    try { await api.put(`/walk-ins/daily-summary/settings?employee_id=${eid}`, patch); await load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to save'); }
    setSaving(false);
  };

  const saveBranchTime = async (canonical: string, time: string) => {
    setSaving(true);
    try { await api.put(`/walk-ins/daily-summary/branch-time?employee_id=${eid}`, { branch: canonical, send_time: time }); await load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to save time'); }
    setSaving(false);
  };

  const saveBranchChannels = async (canonical: string, patch: { in_app?: boolean; whatsapp?: boolean }) => {
    setSaving(true);
    try { await api.put(`/walk-ins/daily-summary/branch-channels?employee_id=${eid}`, { branch: canonical, ...patch }); await load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to save channels'); }
    setSaving(false);
  };

  const sendNow = async (branch?: string, label?: string) => {
    setSaving(true);
    const key = branch || 'COO';
    const sentAt = new Date().toISOString();
    try {
      const q = branch ? `&branch=${encodeURIComponent(branch)}` : '';
      const r = await api.post(`/walk-ins/daily-summary/send-now?employee_id=${eid}${q}`);
      const d = r.data || {};
      notify('Summary sent', `${label || 'COO report'} sent to ${d.recipients ?? d.in_app_sent ?? 0} recipient(s).\nIn-app: ${d.in_app_sent ?? 0} · WhatsApp: ${d.whatsapp_sent ?? 0}${(d.whatsapp_failed ? ` (failed ${d.whatsapp_failed})` : '')}`);
      setDeliveryStatus(p => ({ ...p, [key]: {} }));
      pollDeliveryStatus(key, sentAt, 0);  // auto-pull TRUE receipts for a few seconds
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to send'); }
    setSaving(false);
  };

  // One-line summary badge of the most recent send's live receipts (COO or a
  // store) for display under the "Send now" buttons.
  const sendBadge = (key: string) => {
    const map = deliveryStatus[key];
    if (!map || !Object.keys(map).length) return null;
    const rows = Object.values(map) as any[];
    const best = (r: any) => deliveryView({ status: 'sent' }, r);
    const tally: Record<string, number> = {};
    rows.forEach((r: any) => { const t = best(r).text.split(' ·')[0]; tally[t] = (tally[t] || 0) + 1; });
    const text = Object.entries(tally).map(([k, v]) => `${v} ${k}`).join('  •  ');
    const anyFail = rows.some((r: any) => ['failed', 'undelivered'].includes(r.delivery_status));
    const allRead = rows.every((r: any) => ['read', 'delivered'].includes(r.delivery_status));
    const color = anyFail ? '#DC2626' : allRead ? '#16A34A' : '#D97706';
    return (
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6 }} testID={`ds-sendbadge-${key}`}>
        <Ionicons name={anyFail ? 'alert-circle' : allRead ? 'checkmark-done-circle' : 'time-outline'} size={14} color={color} />
        <Text style={{ fontSize: 12, color, fontWeight: '600' }}>{text}</Text>
      </View>
    );
  };

  const pollDeliveryStatus = async (canonical: string, since: string | null, attempt: number) => {
    if (attempt === 0) pollRef.current[canonical] = true;
    if (!pollRef.current[canonical] || attempt > 6) return;
    try {
      const q = since ? `&since=${encodeURIComponent(since)}` : '';
      const r = await api.get(`/walk-ins/daily-summary/test-whatsapp/status?employee_id=${eid}&branch=${encodeURIComponent(canonical)}${q}`);
      const map: Record<string, any> = {};
      (r.data?.results || []).forEach((rr: any) => { map[rr.employee_id] = rr; });
      setDeliveryStatus(p => ({ ...p, [canonical]: map }));
      // Stop early once every recipient reached a terminal state.
      const terminal = (r.data?.results || []).every((rr: any) =>
        ['read', 'failed', 'undelivered', 'no_phone'].includes(rr.delivery_status));
      if (!terminal) setTimeout(() => pollDeliveryStatus(canonical, since, attempt + 1), 4000);
    } catch { /* polling is best-effort */ }
  };

  const testWhatsApp = async (canonical: string, label?: string) => {
    setTestingBranch(canonical);
    setDeliveryStatus(p => ({ ...p, [canonical]: {} }));
    try {
      const r = await api.post(`/walk-ins/daily-summary/test-whatsapp?employee_id=${eid}&branch=${encodeURIComponent(canonical)}`);
      const d = r.data || {};
      setTestResults(p => ({ ...p, [canonical]: d }));
      if (!d.results?.length) notify('Test WhatsApp', d.message || `No recipients to test for ${label || canonical}.`);
      else pollDeliveryStatus(canonical, d.sent_at || null, 0);  // poll TRUE receipts
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to send test WhatsApp'); }
    setTestingBranch(null);
  };

  const sendTemplateTest = async (scope: 'coo' | 'branch') => {
    setSaving(true);
    try {
      const template_name = scope === 'coo'
        ? (edits.__cooTpl ?? (st.whatsapp?.coo_template_name || ''))
        : (edits.__branchTpl ?? (st.whatsapp?.branch_template_name || ''));
      const body: any = { scope, template_name };
      if (scope === 'branch') body.branch = 'KARAMA';
      const r = await api.post(`/walk-ins/daily-summary/test-template?employee_id=${eid}`, body);
      const d = r.data || {};
      notify(d.accepted ? 'Test sent ✓' : 'Not delivered',
        `${scope === 'coo' ? 'Combined' : 'Per-store (KARAMA)'} template "${d.template_name}" → ${d.to}.\n\n${d.note || d.detail || ''}`); // date-fmt-ok (recipient, not a date)
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to send test'); }
    setSaving(false);
  };

  if (loading) return <View style={{ padding: 40, alignItems: 'center' }}><ActivityIndicator size="large" color={WColors.primary} /></View>;
  if (!data) return <Text style={{ padding: 20, color: WColors.textLight }}>Failed to load daily-summary settings</Text>;

  const st = data.settings || {};
  const canGlobal = !!data.can_edit_global;
  const roles: string[] = st.recipient_roles || [];
  const channels = st.channels || {};
  const coo = st.coo || {};
  const wa = st.whatsapp || {};

  const toggleRole = (role: string) => {
    if (!canGlobal) return;
    saveGlobal({ recipient_roles: roles.includes(role) ? roles.filter(r => r !== role) : [...roles, role] });
  };

  // Combine send-acceptance (rr.status) with the live WhatsApp receipt (dlv) into
  // one badge: no #, send failed, read, delivered, undelivered, sent, or
  // "accepted · awaiting receipt" (queued by Engati; no receipt yet / webhook off).
  const deliveryView = (rr: any, dlv: any) => {
    if (rr.status === 'no_phone') return { icon: 'remove-circle-outline', color: WColors.textLight, text: 'no WhatsApp #' };
    if (rr.status === 'failed') return { icon: 'close-circle', color: '#DC2626', text: `send failed${rr.detail ? ` · ${rr.detail}` : ''}` };
    const st = dlv?.delivery_status;
    if (st === 'read') return { icon: 'checkmark-done-circle', color: '#16A34A', text: 'read ✓✓' };
    if (st === 'delivered') return { icon: 'checkmark-done', color: '#16A34A', text: 'delivered ✓✓' };
    if (st === 'failed' || st === 'undelivered') return { icon: 'close-circle', color: '#DC2626', text: `undelivered${dlv?.error ? ` · ${dlv.error}` : ''}` };
    if (st === 'sent') return { icon: 'checkmark-circle', color: '#D97706', text: 'sent ✓' };
    return { icon: 'time-outline', color: '#D97706', text: 'accepted · awaiting receipt' };
  };

  return (
    <View style={{ flex: 1, marginTop: 4 }} data-testid="daily-summary-settings" testID="daily-summary-settings">
      <View style={s.divider} />

      {data.template_drift?.has_drift && (
        <View style={{ backgroundColor: '#FEF2F2', borderColor: '#FCA5A5', borderWidth: 1, borderRadius: 10, padding: 12, marginBottom: 12 }} testID="ds-template-drift-banner" data-testid="ds-template-drift-banner">
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 }}>
            <Ionicons name="warning" size={16} color="#DC2626" />
            <Text style={{ color: '#B91C1C', fontWeight: '800', fontSize: 13 }}>WhatsApp combined report is out of date</Text>
          </View>
          {data.template_drift.missing_from_template?.length > 0 && (
            <Text style={{ color: '#7F1D1D', fontSize: 12, marginBottom: 2 }} data-testid="ds-drift-missing">
              Active but hidden from WhatsApp: {data.template_drift.missing_from_template.join(', ')}
            </Text>
          )}
          {data.template_drift.extra_in_template?.length > 0 && (
            <Text style={{ color: '#7F1D1D', fontSize: 12, marginBottom: 2 }} data-testid="ds-drift-extra">
              In template but no longer active: {data.template_drift.extra_in_template.join(', ')}
            </Text>
          )}
          <Text style={{ color: '#7F1D1D', fontSize: 11, marginTop: 4 }}>
            Update + re-approve the combined template on ConnectPanels, then set the store list below to match. The in-app report already shows all active stores.
          </Text>
          {canGlobal && (
            <TouchableOpacity style={[s.testBtn, { marginTop: 8, alignSelf: 'flex-start', backgroundColor: '#fff', borderColor: '#B91C1C' }]}
              onPress={() => { setProposalOpen(true); if (!proposal) loadProposal(); }} testID="ds-open-adopt" data-testid="ds-open-adopt">
              <Ionicons name="git-branch-outline" size={13} color="#B91C1C" />
              <Text style={[s.testBtnText, { color: '#B91C1C' }]}>Fix it: adopt {data.template_drift.recommended_template_stores?.length || ''}-store template</Text>
            </TouchableOpacity>
          )}
        </View>
      )}

      {canGlobal && proposalOpen && (
        <View style={[s.section, { borderColor: '#FDBA74' }]} testID="ds-adopt-card" data-testid="ds-adopt-card">
          <View style={s.rowBetween}>
            <Text style={s.sectionTitle}>Switch combined report to {proposal?.recommended_stores?.length || '…'} stores</Text>
            <TouchableOpacity onPress={() => setProposalOpen(false)} testID="ds-adopt-close"><Ionicons name="close" size={18} color={WColors.textLight} /></TouchableOpacity>
          </View>
          {proposalLoading && !proposal && <ActivityIndicator color={WColors.primary} style={{ marginTop: 10 }} />}
          {proposal && (
            <>
              <Text style={s.desc}>
                Current: <Text style={{ fontWeight: '700' }}>{proposal.current?.coo_template_name || '—'}</Text> ({proposal.current?.stores?.length} stores · {proposal.current?.param_count} variables).
                Needed: <Text style={{ fontWeight: '700' }}>{proposal.recommended_stores.join(', ')}</Text> → {proposal.expected_param_count} variables.
              </Text>
              <Text style={[s.fieldLabel, { marginTop: 10 }]}>1 · Create this template in ConnectPanels</Text>
              {(proposal.steps || []).map((st: string, i: number) => (
                <Text key={i} style={[s.desc, { marginTop: 2 }]}>{i + 1}. {st}</Text>
              ))}
              <View style={{ backgroundColor: '#F8FAFC', borderRadius: 8, borderWidth: 1, borderColor: '#E2E8F0', padding: 10, marginTop: 8 }}>
                <Text selectable style={{ fontFamily: Platform.OS === 'web' ? 'monospace' : undefined, fontSize: 11, color: '#0F172A', lineHeight: 16 }} testID="ds-adopt-body" data-testid="ds-adopt-body">{proposal.body_text}</Text>
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
                <TouchableOpacity style={s.testBtn} onPress={copyBody} testID="ds-adopt-copy" data-testid="ds-adopt-copy">
                  <Ionicons name="copy-outline" size={13} color="#16A34A" />
                  <Text style={s.testBtnText}>Copy body text</Text>
                </TouchableOpacity>
                <TouchableOpacity style={s.testBtn} onPress={() => notify('Sample values (in order)', (proposal.example_values || []).map((v: string, i: number) => `{{${i + 1}}} = ${v}`).join('\n'))} testID="ds-adopt-samples" data-testid="ds-adopt-samples">
                  <Ionicons name="list-outline" size={13} color="#16A34A" />
                  <Text style={s.testBtnText}>Show sample values</Text>
                </TouchableOpacity>
              </View>
              <Text style={s.note}>Name suggestion: <Text style={{ fontWeight: '700' }}>{proposal.suggested_name}</Text> · Category Utility · Language English (US) en_US.</Text>

              <Text style={[s.fieldLabel, { marginTop: 14 }]}>2 · Adopt once Meta approves it</Text>
              {!proposal.waba?.checked && (
                <Text style={[s.note, { color: '#B91C1C' }]} testID="ds-adopt-waba-error">Could not read the WhatsApp account&apos;s template list{proposal.waba?.error ? ` (${proposal.waba.error})` : ''}. Check the WhatsApp API connection below.</Text>
              )}
              {proposal.waba?.checked && (
                <View style={{ marginTop: 6 }} testID="ds-adopt-status" data-testid="ds-adopt-status">
                  {(proposal.waba.templates || []).map((t: any) => (
                    <Text key={t.name} style={[s.desc, { marginTop: 1 }]}>
                      • {t.name} — {t.var_count} vars · <Text style={{ fontWeight: '700', color: t.status === 'approved' ? '#16A34A' : t.status === 'rejected' ? '#DC2626' : '#D97706' }}>{t.status}</Text>
                      {t.name === proposal.current?.coo_template_name ? '  (current)' : ''}
                      {t.var_count === proposal.expected_param_count && t.status === 'approved' && t.name !== proposal.current?.coo_template_name ? '  ✓ ready' : ''}
                    </Text>
                  ))}
                  {proposal.waba.suggested_status === 'not_found' && !proposal.waba.ready?.length && (
                    <Text style={s.note} testID="ds-adopt-not-found">{proposal.suggested_name} is not on the WhatsApp account yet — create it (step 1), then press Check again.</Text>
                  )}
                  {!!proposal.waba.pending?.length && (
                    <Text style={s.note} testID="ds-adopt-pending">Waiting for Meta approval: {proposal.waba.pending.join(', ')}</Text>
                  )}
                </View>
              )}
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10, alignItems: 'center' }}>
                <TouchableOpacity style={s.testBtn} onPress={loadProposal} disabled={proposalLoading} testID="ds-adopt-recheck" data-testid="ds-adopt-recheck">
                  <Ionicons name="refresh" size={13} color="#16A34A" />
                  <Text style={s.testBtnText}>{proposalLoading ? 'Checking…' : 'Check again'}</Text>
                </TouchableOpacity>
                {(proposal.waba?.ready || []).length > 1 && (
                  <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
                    {proposal.waba.ready.map((n: string) => (
                      <TouchableOpacity key={n} style={[s.roleChip, adoptName === n && s.roleChipActive]} onPress={() => setAdoptName(n)} testID={`ds-adopt-pick-${n}`}>
                        <Text style={[s.roleChipText, adoptName === n && { color: '#fff' }]}>{n}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                )}
                <TouchableOpacity
                  style={[s.sendBtn, { opacity: proposal.can_adopt && adoptName ? 1 : 0.45 }]}
                  disabled={!proposal.can_adopt || !adoptName || saving}
                  onPress={adoptTemplate} testID="ds-adopt-now" data-testid="ds-adopt-now">
                  <Ionicons name="checkmark-done" size={15} color="#FFF" />
                  <Text style={s.sendBtnText}>{proposal.can_adopt && adoptName ? `Adopt ${adoptName}` : 'Adopt (waiting for approval)'}</Text>
                </TouchableOpacity>
              </View>
              <Text style={[s.note, { color: WColors.textLight }]}>Adopt is enabled only when an approved template with exactly {proposal.expected_param_count} variables exists. It switches the store slots + template name together, so the nightly send can never mismatch.</Text>
            </>
          )}
        </View>
      )}

      <View style={s.section}>
        <View style={s.rowBetween}>
          <Text style={s.sectionTitle}>Daily Walk-In Summary</Text>
          <Switch value={st.enabled !== false} disabled={!canGlobal} onValueChange={(v) => saveGlobal({ enabled: v })} testID="ds-enabled" />
        </View>
        <Text style={s.desc}>Each store&apos;s walk-in &amp; bill report (today + yesterday, with bill count and conversion) is sent to the recipients you select below (store manager and/or director). Leadership (Chairman, MD &amp; COO) get a combined all-stores report. Send times are per store and can be set by the store director.</Text>
        {!canGlobal && <Text style={s.note}>You can edit only your store&apos;s send time below. Global options are managed by SuperAdmin / COO.</Text>}
      </View>

      <View style={s.section}>
        <Text style={s.sectionTitle}>Channels</Text>
        <View style={s.rowBetween}>
          <Text style={s.fieldLabel}>In-app notification</Text>
          <Switch value={channels.in_app !== false} disabled={!canGlobal} onValueChange={(v) => saveGlobal({ channels: { ...channels, in_app: v } })} testID="ds-channel-inapp" />
        </View>
        <View style={s.rowBetween}>
          <Text style={s.fieldLabel}>WhatsApp</Text>
          <Switch value={!!channels.whatsapp} disabled={!canGlobal} onValueChange={(v) => saveGlobal({ channels: { ...channels, whatsapp: v } })} testID="ds-channel-whatsapp" />
        </View>
        {!!channels.whatsapp && <Text style={s.note}>WhatsApp is delivered via the approved ConnectPanels/Engati template to each recipient with a saved number. Tap Send now on a store to deliver immediately; otherwise it goes automatically at the scheduled time.</Text>}
      </View>

      <View style={s.section}>
        <Text style={s.sectionTitle}>Who gets each store&apos;s summary</Text>
        <View style={s.chipWrap}>
          {['manager', 'director'].map(role => (
            <TouchableOpacity key={role} onPress={() => toggleRole(role)} style={[s.roleChip, roles.includes(role) && s.roleChipActive, !canGlobal && { opacity: 0.6 }]} testID={`ds-role-${role}`} data-testid={`ds-role-${role}`}>
              <Text style={[s.roleChipText, roles.includes(role) && { color: '#FFF' }]}>{role}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <Text style={s.note} data-testid="ds-role-hint">
          Tap to select one or BOTH. “manager” = the store&apos;s own manager. “director” = the store&apos;s director plus any cluster/zonal director assigned to that store. Both filled = manager and directors all receive it.
        </Text>
        {roles.length === 0 && (
          <Text style={[s.note, { color: '#DC2626' }]} data-testid="ds-role-warning">
            ⚠ No role selected — no one will receive the per-store summary. Select at least one.
          </Text>
        )}
      </View>

      <View style={s.section}>
        <Text style={s.sectionTitle}>Daily send time (UAE)</Text>
        <View style={s.rowBetween}>
          <Text style={s.fieldLabel}>Default (all stores)</Text>
          <TextInput
            style={[s.input, { width: 84 }]} placeholder="21:30" editable={canGlobal}
            value={edits.__default ?? st.default_send_time}
            onChangeText={(v) => setEdits(p => ({ ...p, __default: v }))}
            onBlur={() => { if (canGlobal) { const v = edits.__default ?? st.default_send_time; if (v && v !== st.default_send_time) saveGlobal({ default_send_time: v }); } }}
            testID="ds-default-time"
          />
        </View>

        <Text style={[s.fieldLabel, { marginTop: 12, marginBottom: 4 }]}>Per-store override</Text>
        {(data.branches || []).map((b: any) => (
          <View key={b.canonical} style={s.branchBlock} testID={`ds-branch-${b.canonical}`}>
            <View style={s.branchRow}>
              <View style={{ flex: 1 }}>
                <Text style={s.branchName}>{b.name}</Text>
                <Text style={s.branchMeta}>{b.is_custom ? 'custom time' : 'default time'} · mgr {b.manager_id || '—'} · dir {b.director_id || '—'}</Text>
                <Text style={[s.branchMeta, { color: (b.recipients || []).length ? '#0F766E' : '#DC2626', fontWeight: '600' }]} testID={`ds-who-${b.canonical}`} data-testid={`ds-who-${b.canonical}`}>
                  Who will receive: {(b.recipients || []).length ? (b.recipients || []).map((r: any) => `${(r.name || r.employee_id).split(' ')[0]} (${r.employee_id})${r.has_phone ? '' : ' · no #'}`).join(', ') : '⚠ nobody — set a manager/director in Branch Management'}
                </Text>
              </View>
              <TextInput
                style={[s.input, { width: 70, opacity: b.can_edit ? 1 : 0.5 }]} editable={!!b.can_edit}
                value={edits[b.canonical] ?? b.send_time}
                onChangeText={(v) => setEdits(p => ({ ...p, [b.canonical]: v }))}
                onBlur={() => { if (b.can_edit) { const v = edits[b.canonical] ?? b.send_time; if (v && v !== b.send_time) saveBranchTime(b.canonical, v); } }}
                testID={`ds-time-${b.canonical}`}
              />
              {!!b.can_edit && (
                <TouchableOpacity style={s.sendBtn} onPress={() => sendNow(b.canonical, b.name)} testID={`ds-sendnow-${b.canonical}`} data-testid={`ds-sendnow-${b.canonical}`}>
                  <Ionicons name="paper-plane" size={13} color="#FFF" />
                  <Text style={s.sendBtnText}>Now</Text>
                </TouchableOpacity>
              )}
            </View>
            {!!b.can_edit && (
              <View style={s.channelToggleRow}>
                <View style={s.miniToggle}>
                  <Ionicons name="logo-whatsapp" size={14} color={b.channels?.whatsapp ? '#16A34A' : WColors.textLight} />
                  <Text style={s.miniToggleLabel}>WhatsApp</Text>
                  <Switch value={!!b.channels?.whatsapp} onValueChange={(v) => saveBranchChannels(b.canonical, { whatsapp: v })} testID={`ds-bch-wa-${b.canonical}`} />
                </View>
                <View style={s.miniToggle}>
                  <Ionicons name="notifications-outline" size={14} color={b.channels?.in_app !== false ? WColors.primary : WColors.textLight} />
                  <Text style={s.miniToggleLabel}>In-app</Text>
                  <Switch value={b.channels?.in_app !== false} onValueChange={(v) => saveBranchChannels(b.canonical, { in_app: v })} testID={`ds-bch-ia-${b.canonical}`} />
                </View>
                <TouchableOpacity
                  style={[s.testBtn, testingBranch === b.canonical && { opacity: 0.6 }]}
                  disabled={testingBranch === b.canonical}
                  onPress={() => testWhatsApp(b.canonical, b.name)}
                  testID={`ds-testwa-${b.canonical}`} data-testid={`ds-testwa-${b.canonical}`}
                >
                  {testingBranch === b.canonical
                    ? <ActivityIndicator size="small" color="#16A34A" />
                    : <Ionicons name="logo-whatsapp" size={13} color="#16A34A" />}
                  <Text style={s.testBtnText}>Test WhatsApp</Text>
                </TouchableOpacity>
              </View>
            )}
            {!!b.can_edit && !testResults[b.canonical] && sendBadge(b.canonical)}
            {!!b.can_edit && testResults[b.canonical] && (
              <View style={s.testResultBox} testID={`ds-testresult-${b.canonical}`} data-testid={`ds-testresult-${b.canonical}`}>
                <Text style={s.testResultHead}>
                  Last test: ✓ {testResults[b.canonical].sent || 0} sent · ✗ {testResults[b.canonical].failed || 0} failed{testResults[b.canonical].no_phone ? ` · ${testResults[b.canonical].no_phone} no #` : ''}
                </Text>
                {(testResults[b.canonical].results || []).map((rr: any) => {
                  const dlv = deliveryStatus[b.canonical]?.[rr.employee_id];
                  const v = deliveryView(rr, dlv);
                  return (
                    <View key={rr.employee_id} style={s.testResultRow}>
                      <Ionicons name={v.icon as any} size={14} color={v.color} />
                      <Text style={s.testResultName}>{rr.name || rr.employee_id}</Text>
                      <Text style={[s.testResultStatus, { color: v.color }]}>
                        {v.text}{rr.phone ? `  ${rr.phone}` : ''}
                      </Text>
                    </View>
                  );
                })}
                <Text style={s.testResultNote}>Live WhatsApp receipts (delivered/read) update automatically when the ConnectPanels delivery webhook is configured.</Text>
              </View>
            )}
          </View>
        ))}
      </View>

      {canGlobal && (
        <View style={s.section}>
          <View style={s.rowBetween}>
            <Text style={s.sectionTitle}>COO — combined all-stores report</Text>
            <Switch value={coo.enabled !== false} onValueChange={(v) => saveGlobal({ coo: { ...coo, enabled: v } })} testID="ds-coo-enabled" />
          </View>
          <View style={s.rowBetween}>
            <Text style={s.fieldLabel}>Send time (UAE)</Text>
            <TextInput
              style={[s.input, { width: 84 }]} placeholder="22:00"
              value={edits.__coo ?? coo.send_time}
              onChangeText={(v) => setEdits(p => ({ ...p, __coo: v }))}
              onBlur={() => { const v = edits.__coo ?? coo.send_time; if (v && v !== coo.send_time) saveGlobal({ coo: { ...coo, send_time: v } }); }}
              testID="ds-coo-time"
            />
          </View>
          <Text style={[s.fieldLabel, { marginTop: 8, marginBottom: 4 }]}>Report mode</Text>
          <View style={s.chipWrap}>
            {COO_MODES.map(m => (
              <TouchableOpacity key={m} onPress={() => saveGlobal({ coo: { ...coo, mode: m } })} style={[s.roleChip, coo.mode === m && s.roleChipActive]} testID={`ds-coo-mode-${m}`}>
                <Text style={[s.roleChipText, coo.mode === m && { color: '#FFF' }]}>{m.replace('_', ' ')}</Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={[s.fieldLabel, { marginTop: 14, marginBottom: 2 }]}>Recipients — today&apos;s totals go to these people</Text>
          <Text style={s.desc}>{(coo.recipient_ids || []).length ? `${(coo.recipient_ids || []).length} selected.` : 'None selected — defaults to Chairman 001 · MD 002 · 007.'} Tap to add or remove anyone.</Text>
          <Text style={[s.desc, { color: '#0F766E', fontWeight: '600' }]} testID="ds-coo-who" data-testid="ds-coo-who">
            Who will receive: {(data.coo_recipients || []).length ? (data.coo_recipients || []).map((r: any) => `${(r.name || r.employee_id).split(' ')[0]} (${r.employee_id})${r.has_phone ? '' : ' · no #'}`).join(', ') : '⚠ nobody'}
          </Text>
          <View style={{ marginTop: 6 }} testID="ds-coo-recipients">
            {candidates.map((c: any) => {
              const sel = (coo.recipient_ids || []).includes(c.employee_id);
              return (
                <TouchableOpacity
                  key={c.employee_id}
                  onPress={() => {
                    const cur: string[] = coo.recipient_ids || [];
                    const next = sel ? cur.filter(x => x !== c.employee_id) : [...cur, c.employee_id];
                    saveGlobal({ coo: { ...coo, recipient_ids: next } });
                  }}
                  style={s.recipientRow}
                  testID={`ds-coo-rec-${c.employee_id}`} data-testid={`ds-coo-rec-${c.employee_id}`}
                >
                  <Ionicons name={sel ? 'checkbox' : 'square-outline'} size={18} color={sel ? WColors.primary : WColors.textLight} />
                  <View style={{ flex: 1, marginLeft: 8 }}>
                    <Text style={s.recipientName}>{c.name}</Text>
                    <Text style={s.recipientMeta}>{c.role} · {c.employee_id}{c.has_phone ? '' : ' · no WhatsApp #'}</Text>
                  </View>
                </TouchableOpacity>
              );
            })}
          </View>

          <TouchableOpacity style={s.sendBtnWide} onPress={() => sendNow(undefined, 'COO report')} testID="ds-coo-sendnow" data-testid="ds-coo-sendnow">
            <Ionicons name="paper-plane" size={15} color="#FFF" />
            <Text style={s.sendBtnText}>Send COO report now</Text>
          </TouchableOpacity>
          {sendBadge('COO')}
        </View>
      )}

      {canGlobal && (
        <View style={s.section} testID="ds-wa-template-card" data-testid="ds-wa-template-card">
          <View style={s.rowBetween}>
            <Text style={s.sectionTitle}>WhatsApp multi-line format</Text>
            <Switch
              value={!!wa.template_mode}
              onValueChange={(v) => saveGlobal({ whatsapp: { ...wa, template_mode: v } })}
              testID="ds-wa-template-mode"
            />
          </View>
          <Text style={s.desc}>
            WhatsApp silently drops line-breaks inside message variables, so the readable
            multi-line report can only be sent through an APPROVED ConnectPanels template.
            Create the two templates, get them approved by Meta, enter their exact names
            below and turn this ON. While OFF, the WhatsApp-safe single-line report is sent.
          </Text>
          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Combined report template (Leadership / COO)</Text>
          <TextInput
            style={[s.input, { textAlign: 'left', marginTop: 4 }]}
            placeholder="e.g. nishka_walkin_combined" autoCapitalize="none"
            value={edits.__cooTpl ?? (wa.coo_template_name || '')}
            onChangeText={(v) => setEdits(p => ({ ...p, __cooTpl: v }))}
            onBlur={() => { const v = (edits.__cooTpl ?? (wa.coo_template_name || '')).trim(); if (v !== (wa.coo_template_name || '')) saveGlobal({ whatsapp: { ...wa, coo_template_name: v } }); }}
            testID="ds-wa-coo-template" data-testid="ds-wa-coo-template"
          />
          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Combined template store order (must match the approved template)</Text>
          <TextInput
            style={[s.input, { textAlign: 'left', marginTop: 4 }]}
            placeholder="KARAMA, BARSHA, MUSAFFAH, HAMDAN, SAFARI MALL" autoCapitalize="characters"
            value={edits.__cooStores ?? ((wa.combined_template_stores || []).join(', '))}
            onChangeText={(v) => setEdits(p => ({ ...p, __cooStores: v }))}
            onBlur={() => {
              if (edits.__cooStores == null) return;
              const arr = edits.__cooStores.split(',').map((x: string) => x.trim().toUpperCase()).filter(Boolean);
              const cur = wa.combined_template_stores || [];
              if (JSON.stringify(arr) !== JSON.stringify(cur)) saveGlobal({ whatsapp: { ...wa, combined_template_stores: arr } });
            }}
            testID="ds-wa-coo-stores" data-testid="ds-wa-coo-stores"
          />
          <Text style={s.note}>List the store labels EXACTLY as they appear in the approved combined template, in the same order — this maps live numbers to each template slot. A mismatch with your active stores raises the alert above.</Text>
          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Per-store report template (Directors)</Text>
          <TextInput
            style={[s.input, { textAlign: 'left', marginTop: 4 }]}
            placeholder="e.g. nishka_walkin_store" autoCapitalize="none"
            value={edits.__branchTpl ?? (wa.branch_template_name || '')}
            onChangeText={(v) => setEdits(p => ({ ...p, __branchTpl: v }))}
            onBlur={() => { const v = (edits.__branchTpl ?? (wa.branch_template_name || '')).trim(); if (v !== (wa.branch_template_name || '')) saveGlobal({ whatsapp: { ...wa, branch_template_name: v } }); }}
            testID="ds-wa-branch-template" data-testid="ds-wa-branch-template"
          />
          <Text style={s.note}>Both templates must be registered in language en_US (matching your existing nishka_one_alert). Combined template uses {2 * (wa.combined_template_stores || []).length + 4 || 14} variables ({(wa.combined_template_stores || []).length || 5} stores); per-store uses 6.</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
            <TouchableOpacity style={s.testBtn} onPress={() => sendTemplateTest('coo')} testID="ds-wa-test-coo" data-testid="ds-wa-test-coo">
              <Ionicons name="logo-whatsapp" size={13} color="#16A34A" />
              <Text style={s.testBtnText}>Send Combined test to me</Text>
            </TouchableOpacity>
            <TouchableOpacity style={s.testBtn} onPress={() => sendTemplateTest('branch')} testID="ds-wa-test-branch" data-testid="ds-wa-test-branch">
              <Ionicons name="logo-whatsapp" size={13} color="#16A34A" />
              <Text style={s.testBtnText}>Send Per-store (KARAMA) test to me</Text>
            </TouchableOpacity>
          </View>
          <Text style={[s.note, { color: WColors.textLight }]}>Sends the real template (with today&apos;s live numbers) to YOUR WhatsApp only — verify the layout before the nightly auto-send relies on it.</Text>
        </View>
      )}

      {waApi?.can_edit && (
        <View style={s.section} testID="ds-wa-api-card" data-testid="ds-wa-api-card">
          <View style={s.rowBetween}>
            <Text style={s.sectionTitle}>WhatsApp API connection</Text>
            <Switch value={waApi.enabled !== false} onValueChange={(v) => saveWaApiPatch({ enabled: v })} testID="ds-wa-api-enabled" />
          </View>
          <Text style={s.desc}>
            ConnectPanels / Engati Broadcast API credentials used to deliver WhatsApp reports & alerts.
            {waApi.configured ? ' Currently configured.' : ' Not configured yet.'} Edit here instead of the database.
          </Text>

          <Text style={[s.fieldLabel, { marginTop: 10 }]}>API base URL</Text>
          <TextInput style={[s.input, { textAlign: 'left', marginTop: 4 }]} autoCapitalize="none" placeholder="https://app.connectpanels.com"
            value={waEdits.api_base ?? (waApi.api_base || '')} onChangeText={(v) => setWaEdits(p => ({ ...p, api_base: v }))}
            testID="ds-wa-api-base" data-testid="ds-wa-api-base" />

          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Customer ID</Text>
          <TextInput style={[s.input, { textAlign: 'left', marginTop: 4 }]} autoCapitalize="none" placeholder="customer_id"
            value={waEdits.customer_id ?? (waApi.customer_id || '')} onChangeText={(v) => setWaEdits(p => ({ ...p, customer_id: v }))}
            testID="ds-wa-api-customer" data-testid="ds-wa-api-customer" />

          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Bot key</Text>
          <TextInput style={[s.input, { textAlign: 'left', marginTop: 4 }]} autoCapitalize="none" placeholder="bot_key"
            value={waEdits.bot_key ?? (waApi.bot_key || '')} onChangeText={(v) => setWaEdits(p => ({ ...p, bot_key: v }))}
            testID="ds-wa-api-botkey" data-testid="ds-wa-api-botkey" />

          <Text style={[s.fieldLabel, { marginTop: 10 }]}>API key (secret){waApi.api_key_set ? `  •  saved: ${waApi.api_key_masked}` : ''}</Text>
          <TextInput style={[s.input, { textAlign: 'left', marginTop: 4 }]} autoCapitalize="none" secureTextEntry
            placeholder={waApi.api_key_set ? 'Leave blank to keep current key' : 'Enter API key'}
            value={waEdits.api_key ?? ''} onChangeText={(v) => setWaEdits(p => ({ ...p, api_key: v }))}
            testID="ds-wa-api-key" data-testid="ds-wa-api-key" />

          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Sender number</Text>
          <TextInput style={[s.input, { textAlign: 'left', marginTop: 4 }]} autoCapitalize="none" placeholder="+9715..."
            value={waEdits.sender_number ?? (waApi.sender_number || '')} onChangeText={(v) => setWaEdits(p => ({ ...p, sender_number: v }))}
            testID="ds-wa-api-sender" data-testid="ds-wa-api-sender" />

          <Text style={[s.fieldLabel, { marginTop: 10 }]}>Default notification template</Text>
          <TextInput style={[s.input, { textAlign: 'left', marginTop: 4 }]} autoCapitalize="none" placeholder="e.g. nishka_one_alert"
            value={waEdits.notification_template_name ?? (waApi.notification_template_name || '')} onChangeText={(v) => setWaEdits(p => ({ ...p, notification_template_name: v }))}
            testID="ds-wa-api-template" data-testid="ds-wa-api-template" />

          <TouchableOpacity style={s.sendBtnWide} onPress={() => saveWaApiPatch()} disabled={saving} testID="ds-wa-api-save" data-testid="ds-wa-api-save">
            <Ionicons name="save" size={15} color="#FFF" />
            <Text style={s.sendBtnText}>{saving ? 'Saving…' : 'Save WhatsApp API settings'}</Text>
          </TouchableOpacity>
          <Text style={[s.note, { color: WColors.textLight }]}>Only SuperAdmin / Owner can view & edit these credentials.</Text>
        </View>
      )}

      {canGlobal && (
        <View style={s.section} testID="ds-delivery-log-card" data-testid="ds-delivery-log-card">
          <View style={s.rowBetween}>
            <Text style={s.sectionTitle}>WhatsApp delivery log</Text>
            <TouchableOpacity style={s.testBtn} onPress={loadLog} testID="ds-delivery-log-refresh" data-testid="ds-delivery-log-refresh">
              <Ionicons name="refresh" size={13} color={WColors.primary} />
              <Text style={s.testBtnText}>{logLoading ? 'Loading…' : 'Refresh'}</Text>
            </TouchableOpacity>
          </View>
          <Text style={s.desc}>True delivered / read / failed receipts per recipient, from ConnectPanels&apos; status webhook. Stays empty until the webhook is configured.</Text>
          {!log && <Text style={s.note}>Tap Refresh to load the last 7 days of receipts.</Text>}
          {log && !log.has_receipts && (
            <Text style={[s.note, { color: WColors.warning }]} testID="ds-log-empty">
              No receipts yet. In ConnectPanels → Settings → Webhooks, set the message-status callback to your backend URL +{'\n'}
              {`${log.webhook_path}?token=${log.webhook_token}`}
            </Text>
          )}
          {log && log.has_receipts && (
            <View style={{ marginTop: 4 }} testID="ds-log-list">
              <Text style={[s.note, { marginBottom: 8 }]}>
                {Object.entries(log.counts || {}).map(([k, v]) => `${k}: ${v}`).join('    ')}
              </Text>
              {(log.items || []).map((it: any, i: number) => (
                <View key={i} testID={`ds-log-row-${i}`} style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: 'rgba(0,0,0,0.06)' }}>
                  <Text style={{ flex: 1, fontSize: 13, color: WColors.text }} numberOfLines={1}>{it.name}</Text>
                  <Text style={{ fontSize: 11, color: WColors.textLight, marginHorizontal: 8 }}>{it.phone}</Text>
                  <Text style={{ fontSize: 12, fontWeight: '700', color: statusColor(it.status) }}>{it.status}{it.error ? ' ⚠' : ''}</Text>
                </View>
              ))}
            </View>
          )}
        </View>
      )}

      {saving && <View style={s.overlay}><ActivityIndicator size="large" color={WColors.primary} /></View>}
    </View>
  );
};

const s = {
  divider: { height: 1, backgroundColor: '#E5E7EB', marginVertical: 12 } as any,
  section: { backgroundColor: '#FFF', borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB' } as any,
  sectionTitle: { fontSize: 14, fontWeight: '700' as const, color: WColors.text },
  desc: { fontSize: 11, color: WColors.textLight, marginTop: 6, lineHeight: 16 },
  note: { fontSize: 11, color: '#B45309', marginTop: 6 },
  rowBetween: { flexDirection: 'row' as const, justifyContent: 'space-between' as const, alignItems: 'center' as const, marginTop: 4 },
  fieldLabel: { fontSize: 12, fontWeight: '600' as const, color: WColors.text },
  input: { backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 6, padding: 8, fontSize: 13, textAlign: 'center' as const } as any,
  chipWrap: { flexDirection: 'row' as const, flexWrap: 'wrap' as const, gap: 6, marginTop: 8 },
  roleChip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 12, backgroundColor: '#F3F4F6', borderWidth: 1, borderColor: '#E5E7EB' } as any,
  roleChipActive: { backgroundColor: WColors.primary, borderColor: WColors.primary },
  roleChipText: { fontSize: 11, fontWeight: '600' as const, color: WColors.textLight },
  branchBlock: { borderTopWidth: 1, borderTopColor: '#F3F4F6', paddingVertical: 8 } as any,
  branchRow: { flexDirection: 'row' as const, alignItems: 'center' as const, gap: 8 },
  channelToggleRow: { flexDirection: 'row' as const, gap: 18, marginTop: 6, paddingLeft: 2 },
  miniToggle: { flexDirection: 'row' as const, alignItems: 'center' as const, gap: 4 },
  miniToggleLabel: { fontSize: 11, color: WColors.textLight, fontWeight: '600' as const },
  recipientRow: { flexDirection: 'row' as const, alignItems: 'center' as const, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  recipientName: { fontSize: 12, fontWeight: '600' as const, color: WColors.text },
  recipientMeta: { fontSize: 10, color: WColors.textLight, marginTop: 1 },
  branchName: { fontSize: 13, fontWeight: '600' as const, color: WColors.text },
  branchMeta: { fontSize: 10, color: WColors.textLight, marginTop: 1 },
  sendBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, gap: 3, backgroundColor: WColors.primary, paddingHorizontal: 8, paddingVertical: 7, borderRadius: 8 },
  testBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, gap: 4, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#16A34A', paddingHorizontal: 9, paddingVertical: 5, borderRadius: 8 } as any,
  testBtnText: { color: '#16A34A', fontSize: 11, fontWeight: '700' as const },
  testResultBox: { backgroundColor: '#F9FAFB', borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB', padding: 8, marginTop: 8 } as any,
  testResultHead: { fontSize: 11, fontWeight: '700' as const, color: WColors.text, marginBottom: 4 },
  testResultRow: { flexDirection: 'row' as const, alignItems: 'center' as const, gap: 6, paddingVertical: 2 },
  testResultName: { fontSize: 11, fontWeight: '600' as const, color: WColors.text, flex: 1 },
  testResultStatus: { fontSize: 10, fontWeight: '600' as const },
  testResultNote: { fontSize: 9, color: WColors.textLight, marginTop: 6, fontStyle: 'italic' as const },
  sendBtnWide: { flexDirection: 'row' as const, alignItems: 'center' as const, justifyContent: 'center' as const, gap: 6, backgroundColor: WColors.primary, paddingVertical: 11, borderRadius: 8, marginTop: 12 },
  sendBtnText: { color: '#FFF', fontSize: 12, fontWeight: '700' as const },
  overlay: { position: 'absolute' as const, top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.1)', justifyContent: 'center' as const, alignItems: 'center' as const },
};
