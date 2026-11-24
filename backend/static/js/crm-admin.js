// ==================== CRM ADMIN MANAGEMENT ====================
let _crmView = 'dashboard'; // dashboard | leads | contacts
let _crmAccess = 'full';    // pt.149 — 'full' | 'wishing' (wishing-only = Occasions tab only)
function _crmWishingOnly() { return _crmAccess === 'wishing'; }
// pt.395 — store head: view-only, FILTERED window into their own store's customers (Contacts + Occasions only)
let _crmAccessInfo = null;
let _crmFilterRequired = false;
function _crmStoreHead() { return !!(_crmAccessInfo && _crmAccessInfo.store_head); }
function _crmCanUpload() { return !!((_crmMyScope && _crmMyScope.can_upload) || (_crmAccessInfo && _crmAccessInfo.can_upload)); }
function _crmCanManage() { return !_crmStoreHead() && !!(_crmMyScope ? _crmMyScope.can_manage : true); }
let _crmDash = {};
let _crmLeads = [];
let _crmContacts = [];
let _crmLeadsTotal = 0;
let _crmContactsTotal = 0;

const CRM_STAGES = {mql:'#6366F1',sql:'#3B82F6',hot:'#EF4444',cold:'#0EA5E9',converted:'#10B981',lost:'#94A3B8'};
const CRM_STAGE_LABELS = {mql:'MQL',sql:'SQL',hot:'Hot',cold:'Cold',converted:'Converted',lost:'Lost'};
const CRM_STAGE_FULL = {mql:'Marketing Qualified Lead',sql:'Sales Qualified Lead',hot:'Hot',cold:'Cold',converted:'Converted',lost:'Lost'};
const CRM_STORE_STAGES = {designs_sent:'Designs Sent',visit_scheduled:'Visit Scheduled',pricing:'Pricing',closing:'Closing'};
const CRM_STORE_ORDER = ['designs_sent','visit_scheduled','pricing','closing'];
const CRM_PRIORITIES = {hot:'#EF4444',warm:'#F59E0B',cold:'#6B7280'};
const CRM_SOURCES = ['Walk-in','Referral','Website','Social Media','WhatsApp','Instagram','Facebook','Meta Ads','Exhibition','Phone Call','Other'];
let _crmConfig = null;   // /crm/config — stages, store stages, jewelry qualification option lists
function crmStageLabel(s){ return CRM_STAGE_LABELS[s] || (s?s.charAt(0).toUpperCase()+s.slice(1):'-'); }
function crmIsTerminal(s){ return s==='converted' || s==='lost'; }
function crmScoreColor(v){ v=v||0; var c=(_crmConfig&&_crmConfig.score_cutoffs)||{hot:70,warm:40}; return v>=c.hot?'#10B981':(v>=c.warm?'#F59E0B':'#EF4444'); }
function crmCanTransfer(){ return true; }  // any CRM user who can see the lead (per user 2026-06)

// pt.129 — Store (branch) + owner assignment for leads.
let _crmBranches = [];      // active stores for the Store picker / branch filter
let _crmMyScope = null;     // pt.142 — current user's CRM scope (all | branch)
let _crmAssignStaff = [];   // staff of the currently-selected store (assignee picker)
// pt.130 — idle-lead alerts + monthly leaderboard + WhatsApp quick-add
let _crmAlerts = [];
let _crmLeaderboard = null;
let _crmWaText = '';
// pt.131 — leaderboard period switch (month/quarter) + aging board + WA reply link
// pt.132 — store-idle nudge + admin settings
let _crmLbPeriod = 'month';
let _crmLbOffset = 0;
let _crmStoreIdle = [];
// pt.139 — VIP outreach + spend milestones + store VIP leaderboard + unmatched cleanup
let _crmMilestones = null;
let _crmVipLb = null;
let _crmVipLbMonth = '';
let _crmVipOfferQueue = [];
let _crmVipOfferIdx = 0;
let _crmUnmatched = [];
let _crmUnmatchedSkip = 0;
let _crmUnmatchedTotal = 0;
let _crmOfferTemplate = '';
let _crmTierChanges = null;
let _crmAutoLinkPct = 90;
let _crmOfferCampaign = null;
let _crmFollowupsDue = null;
// Customer Master — birthday/anniversary "reach out today" occasions
let _crmOccasions = null;
let _crmMissed = null;
let _crmWisherLb = null;
let _crmNudge = null;
// Contacts server-side search + paging
let _crmContactSearch = '';
let _crmContactOccasion = '';
let _crmContactBranchFilter = '';
let _crmContactSkip = 0;
const _CRM_CONTACT_PAGE = 50;
let _crmContactSearchTimer = null;
let _crmContactSort = 'recent';
let _crmContactSegment = '';
let _crmContactCountry = '', _crmContactGender = '', _crmCountries = null, _crmGenderCounts = null;   // pt.415
async function crmLoadCountries() {
  try { var r = await fetch(API+'/crm/contacts-countries?employee_id='+encodeURIComponent(_crmEid())); var d = await r.json(); _crmCountries = d.countries || []; _crmGenderCounts = d.genders || {}; }
  catch(e) { _crmCountries = []; _crmGenderCounts = {}; }
  var sel = document.getElementById('crm-contact-country');
  if (sel) { sel.innerHTML = '<option value="">All countries</option>' + _crmCountries.map(function(c){ return '<option value="'+c.replace(/"/g,'&quot;')+'" '+(_crmContactCountry===c?'selected':'')+'>'+c+'</option>'; }).join(''); }
  var g = document.getElementById('crm-contact-gender');
  if (g) { Array.from(g.options).forEach(function(o){ var n = _crmGenderCounts[o.value || 'Unknown']; if (o.value && n) o.textContent = o.textContent.replace(/ \(\d+\)$/, '') + ' ('+n+')'; }); }
}
let _crmImportReport = [];
function _crmEid() { return (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : ''; }
function _crmIsAdmin() { return (typeof currentUser !== 'undefined' && currentUser) ? !!(currentUser.is_admin || ['superadmin','admin'].indexOf(String(currentUser.role||'').toLowerCase())>=0) : false; }

// pt.490 — WhatsApp buttons send from Nishka's business number in one click (e& Nexus templates).
// While a message is still waiting for Meta approval the old "open my WhatsApp" link is offered instead.
var _crmWaFb = {};
async function crmWaSend(btn, kind, payload, fbKey, onOk, onFallback) {
  var orig = btn ? btn.innerHTML : '';
  if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>'; }
  var restore = function () { if (btn) { btn.disabled = false; btn.innerHTML = orig; } };
  try {
    var res = await fetch(API + '/crm/whatsapp/send', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ kind: kind }, payload)) });
    var d = await res.json().catch(function () { return {}; });
    if (res.ok) {
      if (onOk) onOk(d); else if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fas fa-check"></i> Sent'; btn.title = 'Sent from Nishka\'s WhatsApp'; }
      return true;
    }
    restore();
    var det = d.detail || {};
    if (res.status === 409 && det.code === 'recent') { if (confirm(det.message + '\n\nSend it again now?')) return crmWaSend(btn, kind, Object.assign({}, payload, { force: true }), fbKey, onOk, onFallback); return false; }
    if (res.status === 409 && det.code === 'template') {
      var fb = _crmWaFb[fbKey];
      if (fb && confirm(det.message + '\n\nOpen your own WhatsApp with the message instead?')) { window.open(fb, '_blank'); if (onFallback) onFallback(); }
      else if (!fb) alert(det.message);
      return false;
    }
    alert(typeof det === 'string' ? det : (det.message || 'The message was not sent'));
  } catch (e) { restore(); alert('Could not reach the server — try again.'); }
  return false;
}
function crmWishSentLocal(contactId, otype, d) {
  var by = (d && d.wished && d.wished.by_name) || ((typeof currentUser !== 'undefined' && currentUser && currentUser.name) || '');
  if (_crmOccasions) {
    ['today', 'upcoming'].forEach(function (k) { (_crmOccasions[k] || []).forEach(function (it) { if (it.contact_id === contactId && it.occasion_type === otype) { it.wished = true; it.wished_by_name = by; } }); });
    _crmOccasions.today_wished = (_crmOccasions.today || []).filter(function (i) { return i.wished; }).length;
    _crmOccasions.today_pending = (_crmOccasions.today || []).filter(function (i) { return !i.wished; }).length;
  }
  crmRenderPage(document.getElementById('content'));
}
function crmLeadWa(btn, leadId) {
  var text = prompt('Message from Nishka\'s WhatsApp.\n\nType your reply (works if the customer wrote to us in the last 24 hours), or leave it empty to send the standard lead reply:', '');
  if (text === null) return;
  crmWaSend(btn, 'lead', { lead_id: leadId, text: text }, 'lead-' + leadId, function (d) { if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fas fa-check"></i>'; btn.title = d.sent_as === 'text' ? 'Your message was sent' : 'Lead reply sent'; } });
}

// Build a WhatsApp click-to-chat link from a phone number (UAE-aware), with an optional prefilled message.
function crmWaLink(phone, text) {
  var d = (phone || '').replace(/\D/g, '');
  if (!d) return '';
  if (d.indexOf('00') === 0) d = d.slice(2);
  if (d.length === 10 && d.indexOf('0') === 0) d = '971' + d.slice(1);   // 05xxxxxxxx
  else if (d.length === 9 && d.indexOf('5') === 0) d = '971' + d;        // 5xxxxxxxx
  if (d.length < 8) return '';
  var url = 'https://wa.me/' + d;
  if (text) url += '?text=' + encodeURIComponent(text);
  return url;
}

// Days a lead has been open (since created).
function crmLeadAgeDays(l) {
  var c = l.created_at || l.updated_at;
  if (!c) return 0;
  var t = new Date(c).getTime();
  if (isNaN(t)) return 0;
  return Math.max(0, Math.floor((Date.now() - t) / 86400000));
}

async function _crmLoadExtras() {
  const eid = encodeURIComponent(_crmEid());
  try {
    const [alertRes, lbRes, idleRes, occRes] = await Promise.all([
      fetch(API+'/crm/stale-leads?days=3&employee_id='+eid),
      fetch(API+'/crm/leaderboard?employee_id='+eid+'&period='+_crmLbPeriod+'&offset='+_crmLbOffset),
      fetch(API+'/crm/store-idle?employee_id='+eid),
      fetch(API+'/crm/occasions?employee_id='+eid+'&days=7'),
    ]);
    const a = await alertRes.json(); _crmAlerts = a.stale || [];
    _crmLeaderboard = await lbRes.json();
    try { const si = await idleRes.json(); _crmStoreIdle = si.leads || []; } catch(e) { _crmStoreIdle = []; }
    try { _crmOccasions = await occRes.json(); } catch(e) { _crmOccasions = null; }
    try { const mRes = await fetch(API+'/crm/occasions/missed?employee_id='+eid+'&days=3'); _crmMissed = await mRes.json(); } catch(e) { _crmMissed = null; }
    try { const wlRes = await fetch(API+'/crm/wisher-leaderboard?employee_id='+eid); _crmWisherLb = await wlRes.json(); } catch(e) { _crmWisherLb = null; }
    try { const ndRes = await fetch(API+'/crm/wisher-nudge?employee_id='+eid); _crmNudge = await ndRes.json(); } catch(e) { _crmNudge = null; }
    try {
      const [msRes, vlbRes] = await Promise.all([
        fetch(API+'/crm/milestones?employee_id='+eid),
        fetch(API+'/crm/vip-leaderboard?employee_id='+eid+(_crmVipLbMonth?'&month='+_crmVipLbMonth:'')),
      ]);
      _crmMilestones = await msRes.json();
      _crmVipLb = await vlbRes.json();
      if (_crmVipLb && _crmVipLb.month) _crmVipLbMonth = _crmVipLb.month;
      try { const tcRes = await fetch(API+'/crm/tier-changes?employee_id='+eid); _crmTierChanges = await tcRes.json(); } catch(e) { _crmTierChanges = null; }
      try { const fdRes = await fetch(API+'/crm/followups-due?employee_id='+eid); _crmFollowupsDue = await fdRes.json(); } catch(e) { _crmFollowupsDue = null; }
    } catch(e) { _crmMilestones = null; _crmVipLb = null; _crmTierChanges = null; _crmFollowupsDue = null; }
  } catch(e) { _crmAlerts = []; _crmLeaderboard = null; _crmStoreIdle = []; _crmOccasions = null; _crmMilestones = null; _crmVipLb = null; }
}

async function crmSetLbPeriod(p) {
  if (_crmLbPeriod === p) return;
  _crmLbPeriod = p; _crmLbOffset = 0;
  await _crmLoadExtras();
  crmRenderPage(document.getElementById('content'));
}
async function crmLbNav(delta) {
  var next = _crmLbOffset + delta;
  if (next > 0) next = 0;   // never go into the future
  if (next === _crmLbOffset) return;
  _crmLbOffset = next;
  await _crmLoadExtras();
  crmRenderPage(document.getElementById('content'));
}

// Date formatting helper: YYYY-MM-DD → DD/MM/YYYY
function crmFmtDate(dateStr) {
  if (!dateStr || dateStr === '-') return '-';
  var d = dateStr.split('T')[0].split('-');
  if (d.length === 3) return d[2]+'/'+d[1]+'/'+d[0];
  return dateStr;
}
// Validation helpers
function crmIsNameValid(name) { return /^[A-Za-z\s\.\,\-\']+$/.test(name); }
function crmIsPhoneValid(phone) { return /^\+\d{1,4}\d{6,14}$/.test(phone.replace(/\s/g,'')); }
function crmAutoPhone(phone) { var p = phone.trim().replace(/\s/g,''); if (p && !p.startsWith('+')) p = '+971' + p.replace(/^0+/,''); return p; }

async function renderCRMAdmin(c) {
  c.innerHTML = '<div style="text-align:center;padding:40px"><div class="spinner"></div><p>Loading CRM...</p></div>';
  try {
    const [dashRes, leadsRes, contactsRes, brRes, cfgRes, scopeRes, accRes] = await Promise.all([
      fetch(API+'/crm/dashboard?employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/leads?limit=200&employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/contacts?limit='+_CRM_CONTACT_PAGE+'&skip=0&employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/branches'),
      fetch(API+'/crm/config'),
      fetch(API+'/crm/my-scope?employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/access?employee_id='+encodeURIComponent(_crmEid()))
    ]);
    try { const acc = await accRes.json(); _crmAccessInfo = acc || null; _crmAccess = acc && acc.wishing_only ? 'wishing' : 'full'; } catch(e) { _crmAccess = 'full'; _crmAccessInfo = null; }
    if (_crmWishingOnly()) _crmView = 'occasions';
    if (_crmStoreHead() && _crmView !== 'occasions') _crmView = 'contacts';
    _crmDash = await dashRes.json();
    const ld = await leadsRes.json();
    _crmLeads = ld.leads || [];
    _crmLeadsTotal = ld.total || 0;
    const ct = await contactsRes.json();
    _crmContacts = ct.contacts || [];
    _crmContactsTotal = ct.total || 0;
    _crmFilterRequired = !!ct.filter_required;
    try { _crmBranches = await brRes.json(); } catch(e) { _crmBranches = []; }
    if (!Array.isArray(_crmBranches)) _crmBranches = [];
    try { _crmConfig = await cfgRes.json(); } catch(e) { _crmConfig = null; }
    try { _crmMyScope = await scopeRes.json(); } catch(e) { _crmMyScope = null; }
    // pt.142 — a store-scoped CRM user only ever works with their own store(s):
    // restrict every store dropdown (import / clear / filters) to those stores.
    if (_crmMyScope && _crmMyScope.scope === 'branch') {
      var _allow = (_crmMyScope.branches || []).map(function(b){ return String(b).toUpperCase(); });
      _crmBranches = _crmBranches.filter(function(b){ return _allow.indexOf(String(b.branch_id||'').toUpperCase()) >= 0; });
    }
    await _crmLoadExtras();
  } catch(e) {
    c.innerHTML = '<div class="card"><h3 style="color:red">Error loading CRM</h3><p>'+e.message+'</p></div>';
    return;
  }
  crmRenderPage(c);
}

function crmRenderPage(c) {
  let html = '<div data-testid="crm-admin-page">';

  // pt.149 — wishing-only users (CRM executives / managers) see ONLY the
  // Occasions view (birthday/anniversary wishing for their store). No contact
  // directory, no lead pipeline, no dashboard analytics.
  if (_crmWishingOnly()) {
    _crmView = 'occasions';
    html += '<div style="display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap;align-items:center">';
    var _occTodayW = (_crmOccasions && _crmOccasions.total_today) || 0;
    html += '<button class="btn btn-primary" data-testid="crm-tab-occasions" style="padding:7px 16px;font-size:13px" onclick="return false">Occasions'+(_occTodayW>0?' <span style="background:#DC2626;color:#fff;border-radius:999px;padding:1px 7px;font-size:11px;margin-left:4px">'+_occTodayW+'</span>':'')+'</button>';
    html += '<span data-testid="crm-wishing-only-note" style="font-size:12px;color:#94A3B8;margin-left:8px"><i class="fas fa-gift" style="margin-right:5px;color:#A855F7"></i>Birthday &amp; anniversary wishes for your store</span>';
    html += '</div>';
    html += crmOccasionsView();
    html += '</div>';
    c.innerHTML = html;
    return;
  }

  // pt.395 — store head: Contacts (filtered, view-only) + Occasions only
  var sh = _crmStoreHead();
  if (sh && _crmView !== 'occasions') _crmView = 'contacts';
  // Tab bar
  html += '<div style="display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap;align-items:center">';
  if (!sh) html += '<button class="btn '+(_crmView==='dashboard'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-dash" onclick="_crmView=\'dashboard\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Dashboard</button>';
  if (!sh) html += '<button class="btn '+(_crmView==='leads'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-leads" onclick="_crmView=\'leads\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Leads ('+_crmLeadsTotal+')</button>';
  html += '<button class="btn '+(_crmView==='contacts'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-contacts" onclick="_crmView=\'contacts\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Contacts ('+_crmContactsTotal+')</button>';
  var _occToday = (_crmOccasions && _crmOccasions.total_today) || 0;
  html += '<button class="btn '+(_crmView==='occasions'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-occasions" onclick="_crmView=\'occasions\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Occasions'+(_occToday>0?' <span style="background:#DC2626;color:#fff;border-radius:999px;padding:1px 7px;font-size:11px;margin-left:4px">'+_occToday+'</span>':'')+'</button>';
  html += '<div style="margin-left:auto;display:flex;gap:6px">';
  if (!sh) html += '<button class="btn btn-primary" data-testid="crm-add-lead" onclick="crmShowLeadModal()" style="padding:7px 16px;font-size:13px">+ New Lead</button>';
  if (!sh) html += '<button class="btn" data-testid="crm-wa-quickadd" onclick="crmShowWhatsApp()" style="padding:7px 14px;font-size:13px;background:#25D366;color:#fff;border:none"><i class="fab fa-whatsapp" style="margin-right:5px"></i>From WhatsApp</button>';
  if (!sh) html += '<button class="btn btn-outline" data-testid="crm-add-contact" onclick="crmShowContactModal()" style="padding:7px 16px;font-size:13px">+ New Contact</button>';
  if (_crmView === 'leads') {
    html += '<button class="btn btn-outline" data-testid="crm-export-leads" onclick="crmExportLeadsCSV()" style="padding:7px 14px;font-size:13px;border-color:#10B981;color:#10B981" title="Export leads as CSV">Export Leads</button>';
  } else if (_crmView === 'contacts') {
    if (_crmCanUpload()) html += '<button class="btn btn-outline" data-testid="crm-import-contacts" onclick="crmShowImportModal()" style="padding:7px 14px;font-size:13px;border-color:#8B5CF6;color:#8B5CF6" title="Import customers from Excel/CSV"><i class="fas fa-file-import" style="margin-right:5px"></i>Import</button>';
    if (_crmCanUpload()) html += '<button class="btn btn-outline" data-testid="crm-merge-review" onclick="crmShowMergeReview()" style="padding:7px 14px;font-size:13px;border-color:#F59E0B;color:#B45309" title="Possible same customer entered twice (same name, different phone)"><i class="fas fa-people-arrows" style="margin-right:5px"></i>Merge review</button>';
    if (_crmCanUpload() || (currentUser && String(currentUser.role || '').toLowerCase() === 'hr')) html += '<button class="btn btn-outline" data-testid="crm-gender-sheet" onclick="crmShowGenderModal()" style="padding:7px 14px;font-size:13px;border-color:#BE185D;color:#BE185D" title="Upload a Name + Gender sheet so wishes greet Mr / Ms"><i class="fas fa-venus-mars" style="margin-right:5px"></i>Gender sheet</button>';
    if (_crmCanManage()) html += '<button class="btn btn-outline" data-testid="crm-sync-purchases" onclick="crmSyncPurchases(this)" style="padding:7px 14px;font-size:13px;border-color:#059669;color:#059669" title="Recalculate purchase totals from the sales upload"><i class="fas fa-rotate" style="margin-right:5px"></i>Sync purchases</button>';
    if (!sh) html += '<button class="btn btn-outline" data-testid="crm-vip-offer-btn" onclick="crmShowVipOffer()" style="padding:7px 14px;font-size:13px;border-color:#D4AF37;color:#B45309" title="Send a WhatsApp offer to VIP customers"><i class="fas fa-crown" style="margin-right:5px"></i>VIP Offer</button>';
    if (!sh) html += '<button class="btn btn-outline" data-testid="crm-fix-matches-btn" onclick="crmShowUnmatched()" style="padding:7px 14px;font-size:13px;border-color:#4361EE;color:#4361EE" title="Review &amp; link unmatched customers to sales records"><i class="fas fa-link" style="margin-right:5px"></i>Fix matches</button>';
    html += '<button class="btn btn-outline" data-testid="crm-export-contacts" onclick="crmExportContactsCSV()" style="padding:7px 14px;font-size:13px;border-color:#10B981;color:#10B981" title="' + (sh ? 'Export the filtered customers as CSV' : 'Export contacts as CSV') + '">Export ' + (sh ? 'filtered' : 'Contacts') + '</button>';
    if (false && _crmCanUpload()) html += '<button class="btn btn-outline" data-testid="crm-clear-contacts" onclick="crmShowClearModal()" style="padding:7px 14px;font-size:13px;border-color:#EF4444;color:#EF4444" title="Delete customers"><i class="fas fa-trash" style="margin-right:5px"></i>Clear</button>';
  }
  html += '</div></div>';
  if (sh) html += '<div data-testid="crm-store-head-banner" style="display:flex;align-items:center;flex-wrap:wrap;gap:8px;background:#1A1A2E;color:#fff;border-radius:10px;padding:9px 14px;margin-bottom:14px;font-size:12.5px"><i class="fas fa-store" style="color:#F59E0B"></i><b>Store head view — ' + ((_crmAccessInfo.store_branches || []).join(', ') || 'your store') + '</b><span style="opacity:.85">View-only: pick a filter (birthday · anniversary · occasion in 7 days · VIP · buyers) or search to list customers. Export downloads only the filtered rows. Uploads are done by head office.</span></div>';

  if (_crmView === 'dashboard') html += crmDashboardView();
  else if (_crmView === 'leads') html += crmLeadsView();
  else if (_crmView === 'occasions') html += crmOccasionsView();
  else html += crmContactsView();

  html += '</div>';
  c.innerHTML = html;
}

// ==================== DASHBOARD VIEW ====================
function crmDashboardView() {
  const d = _crmDash;
  let html = '';

  // Customer Master — "Reach out today" (birthdays/anniversaries) panel
  html += crmOccasionsPanel();

  // pt.139/140/141 — VIP leaderboard + spend milestones + tier alerts + follow-up reminders
  html += crmFollowupsDuePanel();
  html += crmTierChangesPanel();
  html += crmVipLbPanel();
  html += crmMilestonesPanel();

  // pt.130 — Idle Leads alert: assigned leads untouched 3+ days
  const alerts = _crmAlerts || [];
  if (alerts.length > 0) {
    html += '<div data-testid="crm-idle-alert" style="background:#FEF2F2;border:1px solid #FECACA;border-radius:12px;padding:16px;margin-bottom:20px">';
    html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><i class="fas fa-triangle-exclamation" style="color:#DC2626;font-size:18px"></i>';
    html += '<span style="font-size:16px;font-weight:800;color:#B91C1C">'+alerts.length+' lead'+(alerts.length>1?'s':'')+' need follow-up</span></div>';
    html += '<div style="font-size:12px;color:#7F1D1D;margin-bottom:10px">Assigned but untouched for 3+ days — nudge the owner before it slips.</div>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    alerts.slice(0,8).forEach(l => {
      html += '<tr data-testid="crm-idle-row-'+l.lead_id+'" style="border-top:1px solid #FDE2E2">';
      html += '<td style="padding:6px 8px"><div style="font-weight:700;color:#1A1A2E">'+(l.title||l.contact_name||'-')+'</div><div style="font-size:11px;color:#94A3B8">'+(l.assigned_to_name||'Unassigned')+' · '+(l.branch||'—')+'</div></td>';
      html += '<td style="padding:6px 8px;text-align:right"><span style="background:#DC2626;color:#fff;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:800">'+(l.idle_days||0)+'d idle</span></td></tr>';
    });
    html += '</tbody></table>';
    if (alerts.length > 8) html += '<div style="font-size:12px;color:#B91C1C;font-weight:700;margin-top:6px">+'+(alerts.length-8)+' more</div>';
    html += '</div>';
  }

  // pt.132 — Store-Idle Nudge: transferred leads stuck at a store step past its limit
  const sIdle = _crmStoreIdle || [];
  if (sIdle.length > 0) {
    const escCount = sIdle.filter(l => l.escalated).length;
    html += '<div data-testid="crm-store-idle-alert" style="background:#FFF7ED;border:1px solid #FED7AA;border-radius:12px;padding:16px;margin-bottom:20px">';
    html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><i class="fas fa-store" style="color:#EA580C;font-size:18px"></i>';
    html += '<span style="font-size:16px;font-weight:800;color:#9A3412">'+sIdle.length+' transferred lead'+(sIdle.length>1?'s':'')+' going cold at a store</span>';
    if (escCount > 0) html += '<span data-testid="crm-store-overdue-count" style="background:#DC2626;color:#fff;border-radius:999px;padding:2px 10px;font-size:11px;font-weight:800;margin-left:4px">'+escCount+' OVERDUE</span>';
    html += '</div>';
    html += '<div style="font-size:12px;color:#7C2D12;margin-bottom:10px">Stuck at one store step past its limit — move them forward (send designs, schedule the visit, quote, or close). <b style="color:#B91C1C">OVERDUE</b> leads (past twice the limit) auto-notify the store director.</div>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    sIdle.slice(0,8).forEach(l => {
      var esc = !!l.escalated;
      html += '<tr data-testid="crm-store-idle-row-'+l.lead_id+'" style="border-top:1px solid #FDE7CE;'+(esc?'background:#FEF2F2':'')+'">';
      html += '<td style="padding:6px 8px;'+(esc?'border-left:3px solid #DC2626':'')+'"><a href="#" onclick="crmShowLeadModal(\''+l.lead_id+'\');return false;" style="font-weight:700;color:#1A1A2E;text-decoration:none">'+(l.title||l.contact_name||'-')+'</a>'+(esc?' <span data-testid="crm-overdue-badge-'+l.lead_id+'" style="background:#DC2626;color:#fff;border-radius:4px;padding:1px 6px;font-size:9px;font-weight:800;vertical-align:middle">OVERDUE</span>':'')+'<div style="font-size:11px;color:#94A3B8">'+(l.store_stage_label||'-')+' · '+(l.branch||'—')+' · '+(l.assigned_to_name||'Unassigned')+'</div></td>';
      html += '<td style="padding:6px 8px;text-align:right"><span style="background:'+(esc?'#DC2626':'#EA580C')+';color:#fff;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:800">'+(l.idle_days||0)+'d</span><div style="font-size:9px;color:#9A3412">limit '+(l.idle_threshold||0)+'d</div></td></tr>';
    });
    html += '</tbody></table>';
    if (sIdle.length > 8) html += '<div style="font-size:12px;color:#9A3412;font-weight:700;margin-top:6px">+'+(sIdle.length-8)+' more</div>';
    html += '</div>';
  }

  // Admin: CRM Settings entry (scoring weights, cutoffs, idle thresholds, digest)
  if (_crmIsAdmin()) {
    html += '<div style="display:flex;justify-content:flex-end;margin-bottom:12px"><button data-testid="crm-settings-btn" onclick="crmShowSettingsModal()" style="padding:7px 14px;font-size:12px;font-weight:700;background:#1A1A2E;color:#fff;border:none;border-radius:8px;cursor:pointer"><i class="fas fa-sliders" style="margin-right:6px"></i>CRM Settings</button></div>';
  }

  // Stats cards
  html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:20px">';
  html += crmStatCard('Total Leads', d.total_leads||0, '#C04365');
  html += crmStatCard('Open Leads', d.open_leads||0, '#3B82F6');
  html += crmStatCard('Won Deals', d.won_leads||0, '#10B981');
  html += crmStatCard('Won Value', (d.won_value||0).toLocaleString()+' AED', '#D4AF37');
  html += crmStatCard('Total Contacts', d.total_contacts||0, '#8B5CF6');
  html += '</div>';

  // Pipeline + Sources
  html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px">';

  // Pipeline
  html += '<div class="card"><h3 style="font-size:15px;margin-bottom:12px;color:#C04365">Lead Pipeline</h3>';
  const stages = d.stages || {};
  const totalLeads = d.total_leads || 1;
  Object.entries(stages).forEach(([stage, data]) => {
    const count = data.count || 0;
    const value = data.value || 0;
    const pct = Math.round(count/totalLeads*100);
    const color = CRM_STAGES[stage] || '#999';
    html += '<div style="display:flex;align-items:center;margin-bottom:8px">';
    html += '<span style="width:100px;font-size:12px;font-weight:600;color:'+color+'">'+crmStageLabel(stage)+'</span>';
    html += '<div style="flex:1;background:#f0f0f0;border-radius:4px;height:22px;margin:0 10px;position:relative"><div style="background:'+color+';height:100%;border-radius:4px;width:'+pct+'%;min-width:2px"></div></div>';
    html += '<span style="font-size:12px;font-weight:600;width:30px;text-align:right">'+count+'</span>';
    html += '<span style="font-size:11px;color:#888;width:80px;text-align:right">'+value.toLocaleString()+' AED</span>';
    html += '</div>';
  });
  if (Object.keys(stages).length === 0) html += '<p style="color:#999;font-size:13px">No leads in pipeline</p>';
  html += '</div>';

  // Sources + Priorities
  html += '<div class="card"><h3 style="font-size:15px;margin-bottom:12px;color:#C04365">Sources & Priorities</h3>';
  const sources = d.sources || {};
  Object.entries(sources).sort((a,b)=>b[1]-a[1]).forEach(([src, count]) => {
    html += '<div style="display:flex;justify-content:space-between;padding:4px 0;font-size:13px"><span>'+src+'</span><span style="font-weight:600">'+count+'</span></div>';
  });
  html += '<hr style="margin:10px 0;border:none;border-top:1px solid #f0f0f0">';
  html += '<h4 style="font-size:13px;margin-bottom:8px">By Priority</h4>';
  const priorities = d.priorities || {};
  ['hot','warm','cold'].forEach(p => {
    const count = priorities[p] || 0;
    if (count > 0) {
      html += '<div style="display:flex;justify-content:space-between;padding:3px 0;font-size:13px"><span style="color:'+CRM_PRIORITIES[p]+';font-weight:600;text-transform:capitalize">'+p+'</span><span style="font-weight:600">'+count+'</span></div>';
    }
  });
  html += '</div></div>';

  // pt.130/131 — Store & Salesperson Leaderboard (Won) with month/quarter switch
  const lb = _crmLeaderboard || {};
  const stores = lb.stores || [];
  const people = lb.salespeople || [];
  const _mBtn = (p, lbl) => '<button data-testid="crm-lb-'+p+'" onclick="crmSetLbPeriod(\''+p+'\')" style="padding:4px 12px;font-size:12px;font-weight:700;border:1px solid #E5E7EB;cursor:pointer;background:'+(_crmLbPeriod===p?'#C04365':'#fff')+';color:'+(_crmLbPeriod===p?'#fff':'#555')+'">'+lbl+'</button>';
  html += '<div class="card" data-testid="crm-leaderboard" style="margin-bottom:20px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px">';
  html += '<h3 style="font-size:15px;color:#C04365;margin:0"><i class="fas fa-trophy" style="color:#D4AF37;margin-right:6px"></i>Leaderboard — Won</h3>';
  html += '<div style="display:flex;align-items:center;gap:10px">';
  html += '<div style="display:inline-flex;border-radius:6px;overflow:hidden">'+_mBtn('month','Month')+_mBtn('quarter','Quarter')+'</div>';
  html += '<div style="display:inline-flex;align-items:center;gap:6px">';
  html += '<button data-testid="crm-lb-prev" onclick="crmLbNav(-1)" style="width:28px;height:28px;border:1px solid #E5E7EB;background:#fff;border-radius:6px;cursor:pointer">‹</button>';
  html += '<span data-testid="crm-lb-label" style="font-size:13px;font-weight:700;color:#1A1A2E;min-width:74px;text-align:center">'+(lb.label||lb.month||'')+'</span>';
  html += '<button data-testid="crm-lb-next" onclick="crmLbNav(1)" '+(_crmLbOffset>=0?'disabled':'')+' style="width:28px;height:28px;border:1px solid #E5E7EB;background:'+(_crmLbOffset>=0?'#F3F4F6':'#fff')+';border-radius:6px;cursor:'+(_crmLbOffset>=0?'not-allowed':'pointer')+'">›</button>';
  html += '</div></div></div>';
  if (stores.length === 0) {
    html += '<p style="color:#999;font-size:13px">No leads won in this period.</p>';
  } else {
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">';
    // Stores
    html += '<div><h4 style="font-size:12px;text-transform:uppercase;color:#888;margin-bottom:8px">Top Stores</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    stores.forEach((s,i) => {
      html += '<tr data-testid="crm-lb-store-'+s.branch+'" style="border-bottom:1px solid #f0f0f0">';
      html += '<td style="padding:6px 4px;width:22px;font-weight:800;color:#D4AF37">'+(i+1)+'</td>';
      html += '<td style="padding:6px 4px;font-weight:700">'+s.branch+'</td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#10B981;font-weight:700">'+s.won_count+' won</td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#666">'+Math.round(s.won_value).toLocaleString()+' AED</td></tr>';
    });
    html += '</tbody></table></div>';
    // Salespeople
    html += '<div><h4 style="font-size:12px;text-transform:uppercase;color:#888;margin-bottom:8px">Top Salespeople</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    people.forEach((p,i) => {
      html += '<tr data-testid="crm-lb-person-'+p.employee_id+'" style="border-bottom:1px solid #f0f0f0">';
      html += '<td style="padding:6px 4px;width:22px;font-weight:800;color:#D4AF37">'+(i+1)+'</td>';
      html += '<td style="padding:6px 4px"><div style="font-weight:700">'+p.name+'</div><div style="font-size:11px;color:#94A3B8">'+p.branch+'</div></td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#10B981;font-weight:700">'+p.won_count+' won</td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#666">'+Math.round(p.won_value).toLocaleString()+' AED</td></tr>';
    });
    html += '</tbody></table></div>';
    html += '</div>';
  }
  html += '</div>';

  // pt.131 — Lead Aging Board: open leads grouped by how long they've been open
  const _openLeads = (_crmLeads || []).filter(l => !crmIsTerminal(l.stage));
  const _ageBuckets = [
    { key: 'fresh', label: 'Fresh', sub: '0–2 days', color: '#10B981', min: 0, max: 2 },
    { key: 'watch', label: 'Watch', sub: '3–7 days', color: '#F59E0B', min: 3, max: 7 },
    { key: 'aging', label: 'Aging', sub: '8–14 days', color: '#F97316', min: 8, max: 14 },
    { key: 'cold', label: 'Going Cold', sub: '15+ days', color: '#EF4444', min: 15, max: 99999 },
  ];
  html += '<div class="card" data-testid="crm-aging-board" style="margin-bottom:20px"><h3 style="font-size:15px;margin-bottom:12px;color:#C04365"><i class="fas fa-hourglass-half" style="margin-right:6px;color:#F59E0B"></i>Lead Aging Board <span style="font-size:12px;font-weight:400;color:#888">— open leads by how long they\'ve been open</span></h3>';
  html += '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px">';
  _ageBuckets.forEach(b => {
    const items = _openLeads.filter(l => { const d = crmLeadAgeDays(l); return d >= b.min && d <= b.max; })
                            .sort((a, c) => crmLeadAgeDays(c) - crmLeadAgeDays(a));
    html += '<div data-testid="crm-aging-col-'+b.key+'" style="background:#F8FAFC;border-radius:10px;border-top:3px solid '+b.color+';padding:10px;min-height:80px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><span style="font-weight:800;font-size:13px;color:'+b.color+'">'+b.label+'</span><span style="font-weight:800;font-size:15px;color:'+b.color+'">'+items.length+'</span></div>';
    html += '<div style="font-size:10px;color:#94A3B8;margin-bottom:6px">'+b.sub+'</div>';
    items.slice(0, 6).forEach(l => {
      html += '<div style="background:#fff;border:1px solid #EEF2F7;border-radius:6px;padding:6px 8px;margin-bottom:5px">';
      html += '<div style="font-size:12px;font-weight:700;color:#1A1A2E;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'+(l.title||l.contact_name||'-')+'</div>';
      html += '<div style="font-size:10px;color:#94A3B8">'+(l.assigned_to_name||'Unassigned')+' · '+(l.branch||'—')+' · '+crmLeadAgeDays(l)+'d</div></div>';
    });
    if (items.length > 6) html += '<div style="font-size:10px;color:'+b.color+';font-weight:700">+'+(items.length-6)+' more</div>';
    if (items.length === 0) html += '<div style="font-size:11px;color:#CBD5E1">None</div>';
    html += '</div>';
  });
  html += '</div></div>';

  return html;
}

function crmStatCard(label, value, color) {
  return '<div style="background:#fff;border-radius:10px;padding:18px;border-top:3px solid '+color+';box-shadow:0 1px 3px rgba(0,0,0,0.06)"><div style="font-size:26px;font-weight:700;color:'+color+'">'+value+'</div><div style="font-size:12px;color:#888;margin-top:4px">'+label+'</div></div>';
}

// ==================== LEADS VIEW ====================
function crmLeadsView() {
  let html = '';

  // Search + filters
  html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;align-items:center">';
  html += '<input type="text" id="crm-lead-search" data-testid="crm-lead-search" placeholder="Search leads..." oninput="crmFilterLeads()" style="padding:7px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px;width:200px">';
  html += '<select id="crm-lead-stage" onchange="crmFilterLeads()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Stages</option>';
  Object.keys(CRM_STAGES).forEach(s => { html += '<option value="'+s+'">'+crmStageLabel(s)+'</option>'; });
  html += '</select>';
  html += '<select id="crm-lead-priority" onchange="crmFilterLeads()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Priorities</option>';
  ['hot','warm','cold'].forEach(p => { html += '<option value="'+p+'">'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>'; });
  html += '</select>';
  html += '<select id="crm-lead-branch" data-testid="crm-lead-branch-filter" onchange="crmFilterLeads()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Stores</option>';
  _crmBranches.forEach(b => { html += '<option value="'+b.branch_id+'">'+b.name+'</option>'; });
  html += '</select>';
  html += '<span style="font-size:12px;color:#888;margin-left:auto" id="crm-lead-count">'+_crmLeads.length+' leads</span>';
  html += '</div>';

  // Table
  html += '<div class="card" style="overflow-x:auto"><table id="crm-leads-table" style="width:100%;border-collapse:collapse;font-size:13px" data-testid="crm-leads-table">';
  html += '<tr style="background:#FDF2F4"><th style="padding:10px 8px;text-align:left">Lead</th><th style="padding:10px 8px;text-align:left">Contact</th><th style="padding:10px 8px;text-align:left">Store</th><th style="padding:10px 8px;text-align:left">Owner</th><th style="padding:10px 8px;text-align:left">Source</th><th style="padding:10px 8px;text-align:left">Stage</th><th style="padding:10px 8px;text-align:left">Priority</th><th style="padding:10px 8px;text-align:left">Value</th><th style="padding:10px 8px;text-align:left">Score</th><th style="padding:10px 8px;text-align:left">Follow-up</th><th style="padding:10px 8px;text-align:left">Actions</th></tr>';
  _crmLeads.forEach(l => {
    const sColor = CRM_STAGES[l.stage] || '#999';
    const pColor = CRM_PRIORITIES[l.priority] || '#999';
    const overdue = l.next_follow_up && l.next_follow_up < new Date().toISOString().slice(0,10) && !crmIsTerminal(l.stage);
    html += '<tr data-search="'+((l.title||'')+' '+(l.contact_name||'')+' '+(l.contact_phone||'')+' '+(l.source||'')+' '+(l.stage||'')+' '+(l.priority||'')+' '+(l.branch||'')+' '+(l.assigned_to_name||'')).toLowerCase()+'" data-stage="'+(l.stage||'')+'" data-priority="'+(l.priority||'')+'" data-branch="'+(l.branch||'')+'" style="border-bottom:1px solid #f0f0f0">';
    html += '<td style="padding:8px"><div style="font-weight:600">'+l.title+'</div><div style="font-size:11px;color:#888">'+l.lead_id+'</div></td>';
    html += '<td style="padding:8px"><div>'+l.contact_name+'</div><div style="font-size:11px;color:#888">'+(l.contact_phone||'-')+'</div></td>';
    html += '<td style="padding:8px;font-size:12px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:#EEF2FF;color:#4361EE;font-weight:600">'+(l.branch||'-')+'</span></td>';
    html += '<td style="padding:8px;font-size:12px">'+(l.assigned_to_name || '<span style="color:#EF4444">Unassigned</span>')+'</td>';
    html += '<td style="padding:8px;font-size:12px">'+(l.source||'-')+'</td>';
    var _ss = (l.store_stage && CRM_STORE_STAGES[l.store_stage]) ? '<div style="font-size:9px;color:#64748B;margin-top:3px">'+CRM_STORE_STAGES[l.store_stage]+'</div>' : '';
    html += '<td style="padding:8px"><span title="'+(CRM_STAGE_FULL[l.stage]||l.stage)+'" style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+sColor+'20;color:'+sColor+';font-weight:700">'+crmStageLabel(l.stage)+'</span>'+_ss+'</td>';
    html += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+pColor+'15;color:'+pColor+';font-weight:600;text-transform:capitalize">'+l.priority+'</span></td>';
    html += '<td style="padding:8px;font-weight:600">'+(l.estimated_value?l.estimated_value.toLocaleString()+' AED':'-')+'</td>';
    var _sc = (typeof l.lead_score==='number')?l.lead_score:0; var _scC = crmScoreColor(_sc);
    html += '<td style="padding:8px"><span data-testid="crm-lead-score-'+l.lead_id+'" title="'+(l.lead_score_override?'Manual override':'Auto score')+'" style="display:inline-block;min-width:30px;text-align:center;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:800;background:'+_scC+'22;color:'+_scC+'">'+_sc+(l.lead_score_override?'*':'')+'</span></td>';
    html += '<td style="padding:8px;font-size:12px;'+(overdue?'color:#EF4444;font-weight:600':'')+'">'+crmFmtDate(l.next_follow_up)+'</td>';
    html += '<td style="padding:8px"><div style="display:flex;gap:4px">';
    var _wa = crmWaLink(l.contact_phone);
    if (_wa) { _crmWaFb['lead-'+l.lead_id] = _wa; html += '<button onclick="crmLeadWa(this,\''+l.lead_id+'\')" data-testid="crm-wa-reply-'+l.lead_id+'" title="Send from Nishka\'s WhatsApp" style="padding:3px 8px;font-size:11px;background:#25D366;color:#fff;border:none;border-radius:4px;cursor:pointer;display:inline-flex;align-items:center"><i class="fab fa-whatsapp"></i></button>'; }
    html += '<button class="btn btn-info" onclick="crmShowLeadModal(\''+l.lead_id+'\')" style="padding:3px 8px;font-size:11px">Open</button>';
    html += '<button onclick="crmDeleteLead(\''+l.lead_id+'\')" style="padding:3px 8px;font-size:11px;background:#FEE2E2;color:#EF4444;border:none;border-radius:4px;cursor:pointer">Del</button>';
    html += '</div></td></tr>';
  });
  if (_crmLeads.length === 0) html += '<tr><td colspan="11" style="padding:30px;text-align:center;color:#999">No leads found</td></tr>';
  html += '</table></div>';

  return html;
}

function crmFilterLeads() {
  const q = (document.getElementById('crm-lead-search').value||'').toLowerCase().trim();
  const stage = document.getElementById('crm-lead-stage').value;
  const priority = document.getElementById('crm-lead-priority').value;
  const branchEl = document.getElementById('crm-lead-branch');
  const branch = branchEl ? branchEl.value : '';
  let count = 0;
  document.querySelectorAll('#crm-leads-table tr[data-search]').forEach(row => {
    const text = row.getAttribute('data-search');
    const rs = row.getAttribute('data-stage');
    const rp = row.getAttribute('data-priority');
    const rb = row.getAttribute('data-branch');
    const show = (!q || text.includes(q)) && (!stage || rs === stage) && (!priority || rp === priority) && (!branch || rb === branch);
    row.style.display = show ? '' : 'none';
    if (show) count++;
  });
  const el = document.getElementById('crm-lead-count');
  if (el) el.textContent = count + ' of ' + _crmLeads.length + ' leads';
}

// ==================== CONTACTS VIEW (server-side search + paging) ====================
function crmContactRowsHtml() {
  if (_crmFilterRequired) return '<tr><td colspan="8" data-testid="crm-filter-required" style="padding:28px;text-align:center;color:#475569;background:#F8FAFC"><i class="fas fa-filter" style="color:#9D174D;margin-right:6px"></i><b>Choose a filter to see your store\'s customers</b><div style="font-size:12px;color:#64748b;margin-top:4px">Has birthday · Has anniversary · Occasion in 7 days · VIP · Buyers · or type a name / phone. Only the filtered list is shown and exported (' + _crmContactsTotal.toLocaleString() + ' customers on record).</div></td></tr>';
  if (!_crmContacts.length) return '<tr><td colspan="8" style="padding:30px;text-align:center;color:#999">No contacts found</td></tr>';
  var catColors = {regular:'#6B7280',vip:'#D4AF37',wholesale:'#8B5CF6',corporate:'#3B82F6',other:'#999'};
  var h = '';
  _crmContacts.forEach(function(ct){
    var cColor = catColors[ct.category] || '#999';
    h += '<tr data-testid="crm-contact-row-'+ct.contact_id+'" style="border-bottom:1px solid #f0f0f0">';
    h += '<td style="padding:8px"><div style="font-weight:600">'+(ct.name||'-')+(ct.vip_tier?' <span data-testid="crm-vip-badge-'+ct.contact_id+'" style="background:linear-gradient(135deg,#FBBF24,#D4AF37);color:#4A2F00;border-radius:999px;padding:1px 8px;font-size:10px;font-weight:800;vertical-align:middle;box-shadow:0 1px 2px rgba(212,175,55,.4)">★ '+ct.vip_tier+'</span>':'')+'</div><div style="font-size:11px;color:#888">'+(ct.nationality||'—')+'</div></td>';
    h += '<td style="padding:8px">'+(ct.phone||'-')+'</td>';
    h += '<td style="padding:8px;font-size:12px">'+(ct.email||'-')+'</td>';
    h += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+cColor+'20;color:'+cColor+';font-weight:600;text-transform:capitalize">'+(ct.category||'regular')+'</span></td>';
    h += '<td style="padding:8px;font-size:12px">'+(ct.branch||'-')+'</td>';
    h += '<td style="padding:8px;text-align:center;font-weight:600">'+(ct.total_purchases||0)+'</td>';
    h += '<td style="padding:8px;font-weight:600">'+(ct.total_value?ct.total_value.toLocaleString()+' AED':'0 AED')+'</td>';
    h += '<td style="padding:8px"><div style="display:flex;gap:4px">';
    if (_crmStoreHead()) h += '<span data-testid="crm-view-only-'+ct.contact_id+'" style="font-size:11px;color:#94A3B8">view only</span>';
    else {
      h += '<button class="btn btn-info" onclick="crmShowContactModal(\''+ct.contact_id+'\')" style="padding:3px 8px;font-size:11px">Edit</button>';
      h += '<button onclick="crmDeleteContact(\''+ct.contact_id+'\')" style="padding:3px 8px;font-size:11px;background:#FEE2E2;color:#EF4444;border:none;border-radius:4px;cursor:pointer">Del</button>';
    }
    h += '</div></td></tr>';
  });
  return h;
}

function crmContactPagerHtml() {
  if (_crmFilterRequired) return '<span data-testid="crm-pager-filter-hint" style="font-size:12px;color:#94A3B8">Pick a filter to list customers</span>';
  var from = _crmContactsTotal ? _crmContactSkip + 1 : 0;
  var to = Math.min(_crmContactSkip + _CRM_CONTACT_PAGE, _crmContactsTotal);
  var prevOff = _crmContactSkip <= 0;
  var nextOff = to >= _crmContactsTotal;
  var h = '<span style="font-size:12px;color:#888">'+from+'–'+to+' of '+_crmContactsTotal+'</span>';
  h += '<button data-testid="crm-contact-prev" onclick="crmContactsPage(-1)" '+(prevOff?'disabled':'')+' style="margin-left:10px;padding:5px 12px;font-size:12px;border:1px solid #ddd;border-radius:6px;background:'+(prevOff?'#F3F4F6':'#fff')+';cursor:'+(prevOff?'not-allowed':'pointer')+'">‹ Prev</button>';
  h += '<button data-testid="crm-contact-next" onclick="crmContactsPage(1)" '+(nextOff?'disabled':'')+' style="margin-left:6px;padding:5px 12px;font-size:12px;border:1px solid #ddd;border-radius:6px;background:'+(nextOff?'#F3F4F6':'#fff')+';cursor:'+(nextOff?'not-allowed':'pointer')+'">Next ›</button>';
  return h;
}

function crmContactsView() {
  var html = '';
  html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;align-items:center">';
  html += '<input type="text" id="crm-contact-search" data-testid="crm-contact-search" value="'+(_crmContactSearch||'').replace(/"/g,'&quot;')+'" placeholder="Search name, phone, email, ID…" oninput="crmContactsSearchInput(this.value)" style="padding:7px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px;width:230px">';
  html += '<select id="crm-contact-branch" data-testid="crm-contact-branch-filter" onchange="crmContactsFilter()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">' + (_crmStoreHead() && _crmBranches.length === 1 ? '' : '<option value="">All Stores</option>');
  _crmBranches.forEach(function(b){ html += '<option value="'+b.branch_id+'" '+(_crmContactBranchFilter===b.branch_id?'selected':'')+'>'+b.name+'</option>'; });
  html += '</select>';
  html += '<select id="crm-contact-occasion" data-testid="crm-contact-occasion" onchange="crmContactsFilter()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  [['',_crmStoreHead() ? '— Choose a filter —' : 'All customers'],['birthday','Has birthday'],['anniversary','Has anniversary'],['upcoming','Occasion in 7 days']].forEach(function(o){ html += '<option value="'+o[0]+'" '+(_crmContactOccasion===o[0]?'selected':'')+'>'+o[1]+'</option>'; });
  html += '</select>';
  html += '<select id="crm-contact-segment" data-testid="crm-contact-segment" onchange="crmContactsFilter()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  [['','All segments'],['vip','⭐ VIP customers'],['buyers','Buyers (have purchases)'],['unmatched','Unmatched (no sales yet)']].forEach(function(o){ html += '<option value="'+o[0]+'" '+(_crmContactSegment===o[0]?'selected':'')+'>'+o[1]+'</option>'; });
  html += '</select>';
  // pt.415 — country-wise + gender filters (export follows them)
  html += '<select id="crm-contact-country" data-testid="crm-contact-country" onchange="crmContactsFilter()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;max-width:190px"><option value="">All countries</option>' + (_crmCountries || []).map(function(c){ return '<option value="'+c.replace(/"/g,'&quot;')+'" '+(_crmContactCountry===c?'selected':'')+'>'+c+'</option>'; }).join('') + '</select>';
  html += '<select id="crm-contact-gender" data-testid="crm-contact-gender" onchange="crmContactsFilter()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  [['','All genders'],['Male','Male'],['Female','Female'],['Unknown','Gender not known']].forEach(function(o){ var n = _crmGenderCounts && _crmGenderCounts[o[0]||'x']; html += '<option value="'+o[0]+'" '+(_crmContactGender===o[0]?'selected':'')+'>'+o[1]+(n ? ' ('+n+')' : '')+'</option>'; });
  html += '</select>';
  if (!_crmCountries) setTimeout(crmLoadCountries, 0);
  html += '<select id="crm-contact-sort" data-testid="crm-contact-sort" onchange="crmContactsFilter()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  [['recent','Recently updated'],['value','Highest value'],['visits','Most visits'],['name','Name A–Z'],['country','Country']].forEach(function(o){ html += '<option value="'+o[0]+'" '+(_crmContactSort===o[0]?'selected':'')+'>Sort: '+o[1]+'</option>'; });
  html += '</select>';
  html += '<span data-testid="crm-contact-count" id="crm-contact-count" style="font-size:12px;color:#888;margin-left:auto">'+_crmContactsTotal+(_crmFilterRequired ? ' customers on record' : ' contacts')+'</span>';
  html += '</div>';
  html += '<div id="crm-import-recency" data-testid="crm-import-recency" style="font-size:12px;color:#475569;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:8px 12px;margin-bottom:12px">Checking when customer data was last uploaded…</div>';
  setTimeout(crmRenderImportRecency, 0);

  html += '<div class="card" style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="crm-contacts-table">';
  html += '<thead><tr style="background:#FDF2F4"><th style="padding:10px 8px;text-align:left">Name</th><th style="padding:10px 8px;text-align:left">Phone</th><th style="padding:10px 8px;text-align:left">Email</th><th style="padding:10px 8px;text-align:left">Category</th><th style="padding:10px 8px;text-align:left">Branch</th><th style="padding:10px 8px;text-align:left">Purchases</th><th style="padding:10px 8px;text-align:left">Total Value</th><th style="padding:10px 8px;text-align:left">Actions</th></tr></thead>';
  html += '<tbody id="crm-contacts-tbody">'+crmContactRowsHtml()+'</tbody></table></div>';
  html += '<div id="crm-contact-pager" style="display:flex;align-items:center;justify-content:flex-end;margin-top:12px">'+crmContactPagerHtml()+'</div>';
  return html;
}

async function crmLoadContactsPage() {
  var p = new URLSearchParams({ employee_id: _crmEid(), limit: _CRM_CONTACT_PAGE, skip: _crmContactSkip });
  if (_crmContactSearch) p.set('search', _crmContactSearch);
  if (_crmContactBranchFilter) p.set('branch', _crmContactBranchFilter);
  if (_crmContactOccasion) p.set('occasion', _crmContactOccasion);
  if (_crmContactSegment) p.set('segment', _crmContactSegment);
  if (_crmContactCountry) p.set('country', _crmContactCountry);
  if (_crmContactGender) p.set('gender', _crmContactGender);
  if (_crmContactSort) p.set('sort', _crmContactSort);
  try {
    var r = await fetch(API+'/crm/contacts?'+p.toString());
    var d = await r.json();
    _crmContacts = d.contacts || [];
    _crmContactsTotal = d.total || 0;
    _crmFilterRequired = !!d.filter_required;
  } catch(e) { _crmContacts = []; _crmContactsTotal = 0; }
  var tb = document.getElementById('crm-contacts-tbody'); if (tb) tb.innerHTML = crmContactRowsHtml();
  var pg = document.getElementById('crm-contact-pager'); if (pg) pg.innerHTML = crmContactPagerHtml();
  var cc = document.getElementById('crm-contact-count'); if (cc) cc.textContent = _crmContactsTotal + (_crmFilterRequired ? ' customers on record' : ' contacts');
}

function crmContactsSearchInput(v) {
  _crmContactSearch = v; _crmContactSkip = 0;
  clearTimeout(_crmContactSearchTimer);
  _crmContactSearchTimer = setTimeout(crmLoadContactsPage, 350);
}
function crmContactsFilter() {
  var occ = document.getElementById('crm-contact-occasion'); var br = document.getElementById('crm-contact-branch');
  var seg = document.getElementById('crm-contact-segment'); var srt = document.getElementById('crm-contact-sort');
  var ctry = document.getElementById('crm-contact-country'); var gen = document.getElementById('crm-contact-gender');
  _crmContactOccasion = occ ? occ.value : '';
  _crmContactBranchFilter = br ? br.value : '';
  _crmContactSegment = seg ? seg.value : '';
  _crmContactCountry = ctry ? ctry.value : '';
  _crmContactGender = gen ? gen.value : '';
  _crmContactSort = srt ? srt.value : 'recent';
  _crmContactSkip = 0;
  crmLoadContactsPage();
}
function crmContactsPage(dir) {
  var ns = _crmContactSkip + dir * _CRM_CONTACT_PAGE;
  if (ns < 0) ns = 0;
  if (ns >= _crmContactsTotal) return;
  _crmContactSkip = ns;
  crmLoadContactsPage();
}

// ==================== WHATSAPP QUICK-ADD (pt.130) ====================
function crmParseWhatsApp(text) {
  var t = (text || '').trim();
  var m = t.match(/(\+?\d[\d\s\-]{6,16}\d)/);
  var phone = m ? m[0].replace(/[\s\-]/g, '') : '';
  if (phone && phone.indexOf('+') !== 0 && phone.length >= 9) phone = '+' + phone.replace(/^0+/, '');
  var requirement = t.replace(m ? m[0] : '', '').replace(/\s+/g, ' ').trim().slice(0, 200);
  return { phone: phone, requirement: requirement };
}
function crmShowWhatsApp() {
  _crmWaText = '';
  var html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseWa()" id="crm-wa-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:500px;max-width:95vw;padding:26px" data-testid="crm-wa-modal">';
  html += '<h3 style="margin-bottom:6px;color:#128C7E"><i class="fab fa-whatsapp" style="margin-right:6px"></i>New Lead from WhatsApp</h3>';
  html += '<p style="font-size:12px;color:#888;margin-bottom:12px">Paste the enquiry — we\'ll auto-fill the phone and requirement.</p>';
  html += '<textarea id="crm-wa-text" data-testid="crm-wa-text" rows="5" placeholder="e.g. Hi, I want a 22K gold bangle set. My number is +971 50 123 4567" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical"></textarea>';
  html += '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px">';
  html += '<button class="btn btn-outline" onclick="crmCloseWa()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-wa-continue" onclick="crmStartWaLead()">Continue</button>';
  html += '</div></div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}
function crmCloseWa() { var m = document.getElementById('crm-wa-modal'); if (m) m.remove(); }
function crmStartWaLead() {
  var text = (document.getElementById('crm-wa-text') || {}).value || '';
  var parsed = crmParseWhatsApp(text);
  crmCloseWa();
  crmShowLeadModal(null, {
    title: parsed.requirement ? parsed.requirement.slice(0, 60) : 'WhatsApp enquiry',
    contact_phone: parsed.phone,
    source: 'WhatsApp',
    product_interest: parsed.requirement,
    notes: text.trim(),
  });
}

// ==================== LEAD MODAL ====================
// ---- qualification form helpers (options come from /crm/config) ----
function _crmOpts(field){ return (_crmConfig && _crmConfig.options && _crmConfig.options[field]) ? _crmConfig.options[field] : []; }
function _crmSel(id, field, val, blank){
  var o = _crmOpts(field); val = val || '';
  var h = '<select id="'+id+'" data-testid="'+id+'" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  if (blank!==false) h += '<option value="">—</option>';
  o.forEach(function(x){ h += '<option value="'+x.replace(/"/g,'&quot;')+'" '+((val===x)?'selected':'')+'>'+x+'</option>'; });
  h += '</select>';
  return h;
}
function _crmChips(field, cls, arr){
  arr = arr||[]; var o = _crmOpts(field);
  var h = '<div style="display:flex;flex-wrap:wrap;gap:6px">';
  o.forEach(function(x){
    var on = arr.indexOf(x)>=0;
    h += '<label class="'+cls+(on?' on':'')+'" data-val="'+x.replace(/"/g,'&quot;')+'" onclick="crmChipToggle(this)" style="cursor:pointer;user-select:none;padding:5px 10px;border:1px solid #ddd;border-radius:999px;font-size:12px;background:'+(on?'#C04365':'#fff')+';color:'+(on?'#fff':'#555')+'">'+x+'</label>';
  });
  return h + '</div>';
}
function crmChipToggle(el){ el.classList.toggle('on'); var on=el.classList.contains('on'); el.style.background=on?'#C04365':'#fff'; el.style.color=on?'#fff':'#555'; }
function _crmChipVals(cls){ var v=[]; document.querySelectorAll('.'+cls+'.on').forEach(function(el){ v.push(el.getAttribute('data-val')); }); return v; }
function _crmLbl(t){ return '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">'+t+'</label>'; }

function crmShowLeadModal(editId, prefill) {
  const lead = editId ? _crmLeads.find(l => l.lead_id === editId) : null;
  const pf = prefill || {};
  const q = (lead && lead.qualification) ? lead.qualification : {};
  const esc = function(s){ return (s||'').replace(/"/g,'&quot;'); };

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:680px;max-width:96vw;max-height:92vh;overflow-y:auto;padding:26px" data-testid="crm-lead-modal">';

  // Header + score
  html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:16px">';
  html += '<h3 style="margin:0;color:#C04365">'+(lead?'Lead — '+crmStageLabel(lead.stage):'Create New Lead')+'</h3>';
  if (lead) { var sc=lead.lead_score||0, scC=crmScoreColor(sc);
    html += '<div style="text-align:center"><div data-testid="crm-modal-score" style="font-size:22px;font-weight:800;color:'+scC+'">'+sc+'<span style="font-size:12px;color:#94A3B8">/100</span></div><div style="font-size:10px;color:#94A3B8">'+(lead.lead_score_override?'Manual':'Auto')+' score</div></div>'; }
  html += '</div>';

  // Basic
  html += '<div style="margin-bottom:12px">'+_crmLbl('Lead Title *')+'<input type="text" id="crm-l-title" data-testid="crm-l-title" value="'+(lead?esc(lead.title):esc(pf.title||''))+'" placeholder="e.g. Gold necklace inquiry" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px;box-sizing:border-box"></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:12px">';
  html += '<div style="flex:1">'+_crmLbl('Contact Name *')+'<input type="text" id="crm-l-name" data-testid="crm-l-contact" value="'+(lead?esc(lead.contact_name):'')+'" placeholder="Customer name" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1">'+_crmLbl('Phone')+'<input type="text" id="crm-l-phone" data-testid="crm-l-phone" value="'+(lead?(lead.contact_phone||''):(pf.contact_phone||''))+'" placeholder="+971..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:12px">';
  html += '<div style="flex:1">'+_crmLbl('WhatsApp Number')+'<input type="text" id="crm-l-wa" value="'+(lead?(lead.whatsapp_number||''):'')+'" placeholder="+971..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1">'+_crmLbl('Email')+'<input type="email" id="crm-l-email" value="'+(lead?esc(lead.contact_email):'')+'" placeholder="Email" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:12px">';
  html += '<div style="flex:1">'+_crmLbl('Source')+'<select id="crm-l-source" data-testid="crm-l-source" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  var _srcSel = lead ? lead.source : (pf.source || ''); (_crmConfig&&_crmConfig.lead_sources?_crmConfig.lead_sources:CRM_SOURCES).forEach(s => { html += '<option value="'+s+'" '+((_srcSel===s)?'selected':'')+'>'+s+'</option>'; });
  html += '</select></div>';
  html += '<div style="flex:1">'+_crmLbl('Status')+'<select id="crm-l-stage" data-testid="crm-l-stage" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  Object.keys(CRM_STAGES).forEach(s => { html += '<option value="'+s+'" '+((lead?lead.stage:'mql')===s?'selected':'')+'>'+CRM_STAGE_FULL[s]+'</option>'; });
  html += '</select></div></div>';

  // Store + owner
  var _defBranch = (lead && lead.branch) ? lead.branch : ((typeof currentUser!=='undefined'&&currentUser) ? (currentUser.branch_id||'') : '');
  html += '<div style="display:flex;gap:12px;margin-bottom:12px">';
  html += '<div style="flex:1">'+_crmLbl('Store')+'<select id="crm-l-branch" data-testid="crm-l-branch" onchange="crmOnLeadBranchChange()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">— Not transferred —</option>';
  var _brSeen = {}; _crmBranches.forEach(function(b){ _brSeen[b.branch_id]=1; html += '<option value="'+b.branch_id+'" '+(_defBranch===b.branch_id?'selected':'')+'>'+b.name+'</option>'; });
  if (_defBranch && !_brSeen[_defBranch]) html += '<option value="'+_defBranch+'" selected>'+_defBranch+'</option>';
  html += '</select></div>';
  html += '<div style="flex:1">'+_crmLbl('Store Executive (owner)')+'<select id="crm-l-assignee" data-testid="crm-l-assignee" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">Loading staff…</option></select></div></div>';

  // Transfer + store stage (existing lead only)
  if (lead) {
    var tr = lead.transfer || {};
    html += '<div style="background:#F8FAFC;border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:14px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">';
    html += '<div style="font-size:12px;font-weight:800;color:#334155"><i class="fas fa-store" style="margin-right:6px;color:#C04365"></i>Store hand-off</div>';
    html += '<button data-testid="crm-transfer-btn" onclick="crmTransferLead(\''+lead.lead_id+'\')" style="padding:6px 14px;font-size:12px;font-weight:700;background:#C04365;color:#fff;border:none;border-radius:8px;cursor:pointer">'+(tr.transferred?'Re-transfer':'Transfer to Store')+'</button>';
    html += '</div>';
    if (tr.transferred) html += '<div style="font-size:11px;color:#64748B;margin-top:6px">Transferred to <b>'+(tr.transferred_to_branch||lead.branch||'-')+'</b>'+(tr.transferred_by_name?(' by '+tr.transferred_by_name):'')+' · '+crmFmtDate(tr.transferred_at)+'</div>';
    else html += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">Pick a Store + Store Executive above, then Transfer. Store team can then progress the lead.</div>';
    // store-stage tracker
    html += '<div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap" data-testid="crm-store-stage-tracker">';
    CRM_STORE_ORDER.forEach(function(ss){ var on = lead.store_stage===ss;
      html += '<button data-testid="crm-store-stage-'+ss+'" onclick="crmSetStoreStage(\''+lead.lead_id+'\',\''+ss+'\')" style="padding:5px 10px;font-size:11px;font-weight:700;border:1px solid '+(on?'#10B981':'#ddd')+';border-radius:999px;cursor:pointer;background:'+(on?'#10B981':'#fff')+';color:'+(on?'#fff':'#555')+'">'+CRM_STORE_STAGES[ss]+'</button>';
    });
    html += '</div></div>';
  }

  // Deal basics
  html += '<div style="display:flex;gap:12px;margin-bottom:12px">';
  html += '<div style="flex:1">'+_crmLbl('Priority')+'<select id="crm-l-priority" data-testid="crm-l-priority" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  ['hot','warm','cold'].forEach(p => { html += '<option value="'+p+'" '+((lead?lead.priority:'warm')===p?'selected':'')+'>'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div style="flex:1">'+_crmLbl('Estimated Value (AED)')+'<input type="number" id="crm-l-value" value="'+(lead?lead.estimated_value||'':'')+'" placeholder="0" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1">'+_crmLbl('Next Follow-up')+dmyDate('crm-l-followup', (lead?(lead.next_follow_up||''):''), {block:true, style:'padding:10px;padding-right:34px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box'})+'</div></div>';

  // Qualification section
  html += '<details '+(lead?'open':'')+' style="margin-bottom:12px;border:1px solid #EEF2F7;border-radius:10px;padding:10px 12px"><summary style="cursor:pointer;font-weight:800;color:#C04365;font-size:13px">Jewelry Qualification</summary><div style="margin-top:12px">';
  html += '<div style="margin-bottom:10px">'+_crmLbl('Jewelry Type')+_crmChips('jewelry_type','crm-chip-jt',q.jewelry_type)+'</div>';
  html += '<div style="margin-bottom:10px">'+_crmLbl('Product Category')+_crmChips('product_category','crm-chip-pc',q.product_category)+'</div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:10px"><div style="flex:1">'+_crmLbl('Occasion')+_crmSel('crm-q-occasion','occasion',q.occasion)+'</div><div style="flex:1">'+_crmLbl('Budget Range')+_crmSel('crm-q-budget_range','budget_range',q.budget_range)+'</div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:10px"><div style="flex:1">'+_crmLbl('Purchase Timeline')+_crmSel('crm-q-purchase_timeline','purchase_timeline',q.purchase_timeline)+'</div><div style="flex:1">'+_crmLbl('Customer Type')+_crmSel('crm-q-customer_type','customer_type',q.customer_type)+'</div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:10px"><div style="flex:1">'+_crmLbl('Preferred Metal')+_crmSel('crm-q-preferred_metal','preferred_metal',q.preferred_metal)+'</div><div style="flex:1">'+_crmLbl('Preferred Purity')+_crmSel('crm-q-preferred_purity','preferred_purity',q.preferred_purity)+'</div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:10px"><div style="flex:1">'+_crmLbl('Preferred Contact Method')+_crmSel('crm-q-preferred_contact_method','preferred_contact_method',q.preferred_contact_method)+'</div><div style="flex:1">'+_crmLbl('Preferred Time to Contact')+_crmSel('crm-q-preferred_contact_time','preferred_contact_time',q.preferred_contact_time)+'</div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:10px"><div style="flex:1">'+_crmLbl('Preferred Language')+_crmSel('crm-q-preferred_language','preferred_language',q.preferred_language)+'</div><div style="flex:1">'+_crmLbl('Investment Plan?')+_crmSel('crm-q-has_investment_plan','has_investment_plan',q.has_investment_plan)+'</div></div>';
  html += '<div style="display:flex;gap:12px;margin-bottom:10px"><div style="flex:1">'+_crmLbl('Wants Us to Send Designs?')+_crmSel('crm-q-wants_us_to_send_designs','wants_us_to_send_designs',q.wants_us_to_send_designs)+'</div><div style="flex:1">'+_crmLbl('Has Existing Jewellery?')+_crmSel('crm-q-has_existing_jewellery','has_existing_jewellery',q.has_existing_jewellery)+'</div></div>';
  html += '<div style="margin-bottom:10px">'+_crmLbl('Nearest Store / Location')+'<input type="text" id="crm-q-nearest_store_location" value="'+esc(q.nearest_store_location)+'" placeholder="e.g. Karama" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="margin-bottom:10px">'+_crmLbl('Design Preference')+'<input type="text" id="crm-q-design_preference" value="'+esc(q.design_preference)+'" placeholder="e.g. Antique, minimal" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div>'+_crmLbl('Special Notes')+'<textarea id="crm-q-special_notes" rows="2" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+(q.special_notes||'')+'</textarea></div>';
  html += '</div></details>';

  // Product interest + score override + notes
  html += '<div style="display:flex;gap:12px;margin-bottom:12px"><div style="flex:2">'+_crmLbl('Product Interest')+'<input type="text" id="crm-l-product" value="'+(lead?esc(lead.product_interest):esc(pf.product_interest||''))+'" placeholder="e.g. Gold necklace" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1">'+_crmLbl('Lead Score (override)')+'<input type="number" min="0" max="100" id="crm-l-score" data-testid="crm-l-score" value="'+((lead&&lead.lead_score_override)?lead.lead_score:'')+'" placeholder="'+(lead?('auto '+(lead.lead_score||0)):'auto')+'" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';
  html += '<div style="margin-bottom:14px">'+_crmLbl('Notes')+'<textarea id="crm-l-notes" data-testid="crm-l-notes" rows="2" placeholder="Additional notes..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+(lead?(lead.notes||''):(pf.notes||''))+'</textarea></div>';

  // Attachments (existing lead only)
  if (lead) {
    html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:14px" data-testid="crm-attachments">';
    html += '<div style="font-size:12px;font-weight:800;color:#334155;margin-bottom:8px"><i class="fas fa-paperclip" style="margin-right:6px;color:#C04365"></i>Customer-shared designs</div>';
    html += '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px" data-testid="crm-attach-thumbs">';
    (lead.attachments||[]).forEach(function(a){ var au = (typeof authUrl === 'function') ? authUrl(a.url) : a.url; html += '<a href="'+au+'" target="_blank" title="'+esc(a.filename)+'"><img src="'+au+'" style="width:64px;height:64px;object-fit:cover;border-radius:8px;border:1px solid #E5E7EB"></a>'; });
    (lead.design_links||[]).forEach(function(u){ html += '<a href="'+u+'" target="_blank" style="display:inline-flex;align-items:center;gap:5px;padding:8px 10px;background:#EEF2FF;color:#4361EE;border-radius:8px;font-size:12px;text-decoration:none;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><i class="fas fa-link"></i>'+u.replace(/^https?:\/\//,'')+'</a>'; });
    if (!(lead.attachments||[]).length && !(lead.design_links||[]).length) html += '<span style="font-size:12px;color:#94A3B8">No photos or links yet.</span>';
    html += '</div>';
    html += '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">';
    html += '<input type="file" id="crm-att-file" data-testid="crm-att-file" accept="image/*" style="font-size:12px">';
    html += '<button data-testid="crm-att-upload" onclick="crmUploadAttachment(\''+lead.lead_id+'\')" style="padding:6px 12px;font-size:12px;font-weight:700;background:#334155;color:#fff;border:none;border-radius:8px;cursor:pointer">Upload Photo</button>';
    html += '<input type="text" id="crm-att-link" data-testid="crm-att-link" placeholder="Paste design link (URL)" style="flex:1;min-width:160px;padding:8px;border:1px solid #ddd;border-radius:8px;font-size:12px">';
    html += '<button data-testid="crm-att-addlink" onclick="crmAddLink(\''+lead.lead_id+'\')" style="padding:6px 12px;font-size:12px;font-weight:700;background:#4361EE;color:#fff;border:none;border-radius:8px;cursor:pointer">Add Link</button>';
    html += '</div></div>';

    // Status history timeline
    var hist = lead.status_history || [];
    if (hist.length) {
      html += '<details style="margin-bottom:14px"><summary style="cursor:pointer;font-weight:800;color:#334155;font-size:12px">Status history ('+hist.length+')</summary><div style="margin-top:8px">';
      hist.slice().reverse().forEach(function(h){ html += '<div style="font-size:12px;padding:5px 0;border-bottom:1px solid #F1F5F9"><b>'+(h.to_label||h.to_stage)+'</b> <span style="color:#94A3B8">'+(h.from_label?('← '+h.from_label):'')+'</span><div style="font-size:10px;color:#94A3B8">'+(h.changed_by_name||h.changed_by||'')+' · '+crmFmtDate(h.changed_at)+(h.reason?(' · '+h.reason):'')+'</div></div>'; });
      html += '</div></details>';
    }
  }

  html += '<div style="display:flex;justify-content:flex-end;gap:8px">';
  html += '<button class="btn btn-outline" onclick="crmCloseModal()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-l-save" onclick="crmSaveLead('+(editId?'\''+editId+'\'':'null')+')">'+(lead?'Save Changes':'Create Lead')+'</button>';
  html += '</div></div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  crmLoadAssignStaff(_defBranch, lead ? (lead.assigned_to||'') : '');
}

// pt.129 — load assignable staff for the chosen store into the assignee picker
async function crmLoadAssignStaff(branch, selectedId) {
  const sel = document.getElementById('crm-l-assignee');
  if (sel) sel.innerHTML = '<option value="">Loading staff…</option>';
  try {
    const p = new URLSearchParams({ employee_id: _crmEid() });
    if (branch) p.set('branch', branch);
    const res = await fetch(API+'/crm/assignable-staff?'+p.toString());
    const d = await res.json();
    _crmAssignStaff = d.staff || [];
  } catch(e) { _crmAssignStaff = []; }
  const s2 = document.getElementById('crm-l-assignee');
  if (!s2) return;
  let opts = '<option value="">— Unassigned —</option>';
  _crmAssignStaff.forEach(function(st){
    const nm = (st.name||st.employee_id||'').replace(/"/g,'&quot;');
    opts += '<option value="'+st.employee_id+'" data-name="'+nm+'" '+(String(st.employee_id)===String(selectedId||'')?'selected':'')+'>'+(st.name||st.employee_id)+' ('+st.employee_id+')</option>';
  });
  s2.innerHTML = opts;
}
function crmOnLeadBranchChange() {
  const b = document.getElementById('crm-l-branch');
  crmLoadAssignStaff(b ? b.value : '', '');
}

function _crmGatherQual() {
  var g = function(id){ var e=document.getElementById(id); return e?e.value.trim():''; };
  return {
    jewelry_type: _crmChipVals('crm-chip-jt'),
    product_category: _crmChipVals('crm-chip-pc'),
    occasion: g('crm-q-occasion'),
    budget_range: g('crm-q-budget_range'),
    purchase_timeline: g('crm-q-purchase_timeline'),
    customer_type: g('crm-q-customer_type'),
    preferred_metal: g('crm-q-preferred_metal'),
    preferred_purity: g('crm-q-preferred_purity'),
    preferred_contact_method: g('crm-q-preferred_contact_method'),
    preferred_contact_time: g('crm-q-preferred_contact_time'),
    preferred_language: g('crm-q-preferred_language'),
    has_investment_plan: g('crm-q-has_investment_plan'),
    wants_us_to_send_designs: g('crm-q-wants_us_to_send_designs'),
    has_existing_jewellery: g('crm-q-has_existing_jewellery'),
    nearest_store_location: g('crm-q-nearest_store_location'),
    design_preference: g('crm-q-design_preference'),
    special_notes: g('crm-q-special_notes'),
  };
}

async function crmSaveLead(editId) {
  const title = document.getElementById('crm-l-title').value.trim();
  const name = document.getElementById('crm-l-name').value.trim();
  if (!title || !name) return alert('Title and contact name are required');
  if (!crmIsNameValid(name)) return alert('Contact Name must contain only letters (no numbers)');
  var phone = document.getElementById('crm-l-phone').value.trim();
  if (phone) { phone = crmAutoPhone(phone); if (!crmIsPhoneValid(phone)) return alert('Phone must be valid with country code (e.g. +971501234567)'); }
  var wa = document.getElementById('crm-l-wa').value.trim(); if (wa) wa = crmAutoPhone(wa);
  var valStr = document.getElementById('crm-l-value').value;
  if (valStr && isNaN(parseFloat(valStr))) return alert('Estimated Value must be a number');
  var scEl = document.getElementById('crm-l-score'); var scoreStr = scEl ? scEl.value.trim() : '';

  const brSel = document.getElementById('crm-l-branch');
  const aSel = document.getElementById('crm-l-assignee');
  const aId = aSel ? aSel.value : '';
  const aName = (aSel && aSel.selectedOptions[0]) ? (aSel.selectedOptions[0].getAttribute('data-name') || '') : '';

  const body = {
    title: title,
    contact_name: name,
    contact_phone: phone || null,
    whatsapp_number: wa || '',
    contact_email: document.getElementById('crm-l-email').value.trim() || null,
    source: document.getElementById('crm-l-source').value,
    stage: document.getElementById('crm-l-stage').value,
    priority: document.getElementById('crm-l-priority').value,
    estimated_value: parseFloat(document.getElementById('crm-l-value').value) || 0,
    next_follow_up: dateISO('crm-l-followup') || null,
    product_interest: document.getElementById('crm-l-product').value.trim() || null,
    notes: document.getElementById('crm-l-notes').value.trim() || null,
    qualification: _crmGatherQual(),
    created_by: currentUser.employee_id,
    created_by_name: currentUser.name,
    updated_by: currentUser.employee_id,
    updated_by_name: currentUser.name,
    branch: (brSel ? brSel.value : (currentUser.branch_id || '')) || '',
    assigned_to: aId || '',
    assigned_to_name: aName || ''
  };
  if (scoreStr !== '') body.lead_score = parseInt(scoreStr, 10);

  try {
    let res;
    if (editId) {
      res = await fetch(API+'/crm/leads/'+editId, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    } else {
      res = await fetch(API+'/crm/leads', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    }
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    crmCloseModal();
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

// ---- store hand-off + store-stage + attachments ----
async function crmTransferLead(leadId) {
  const brSel = document.getElementById('crm-l-branch');
  const aSel = document.getElementById('crm-l-assignee');
  const branch = brSel ? brSel.value : '';
  const aId = aSel ? aSel.value : '';
  const aName = (aSel && aSel.selectedOptions[0]) ? (aSel.selectedOptions[0].getAttribute('data-name') || '') : '';
  if (!branch) return alert('Pick a Store above before transferring.');
  if (!aId) return alert('Pick a Store Executive (owner) above before transferring.');
  if (!confirm('Transfer this lead to '+branch+' → '+(aName||aId)+'?')) return;
  try {
    const res = await fetch(API+'/crm/leads/'+leadId+'/transfer', {method:'PUT', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({branch:branch, assigned_to:aId, assigned_to_name:aName, updated_by:currentUser.employee_id, updated_by_name:currentUser.name})});
    if (!res.ok) { const d = await res.json(); return alert('Error: '+(d.detail||'Failed')); }
    crmCloseModal(); await crmReload(); crmShowLeadModal(leadId);
  } catch(e) { alert('Error: '+e.message); }
}
async function crmSetStoreStage(leadId, stage) {
  try {
    const res = await fetch(API+'/crm/leads/'+leadId+'/store-stage', {method:'PUT', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({store_stage:stage, updated_by:currentUser.employee_id})});
    if (!res.ok) { const d = await res.json(); return alert('Error: '+(d.detail||'Failed')); }
    crmCloseModal(); await crmReload(); crmShowLeadModal(leadId);
  } catch(e) { alert('Error: '+e.message); }
}
async function crmUploadAttachment(leadId) {
  const f = document.getElementById('crm-att-file');
  if (!f || !f.files || !f.files[0]) return alert('Choose an image first.');
  const fd = new FormData();
  fd.append('file', f.files[0]);
  fd.append('added_by', currentUser.employee_id);
  fd.append('added_by_name', currentUser.name || '');
  try {
    const res = await fetch(API+'/crm/leads/'+leadId+'/attachments', {method:'POST', body: fd});
    if (!res.ok) { const d = await res.json(); return alert('Error: '+(d.detail||'Upload failed')); }
    crmCloseModal(); await crmReload(); crmShowLeadModal(leadId);
  } catch(e) { alert('Error: '+e.message); }
}
async function crmAddLink(leadId) {
  const el = document.getElementById('crm-att-link');
  const url = el ? el.value.trim() : '';
  if (!url) return alert('Paste a link first.');
  try {
    const res = await fetch(API+'/crm/leads/'+leadId+'/links', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({url:url})});
    if (!res.ok) { const d = await res.json(); return alert('Error: '+(d.detail||'Failed')); }
    crmCloseModal(); await crmReload(); crmShowLeadModal(leadId);
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== CONTACT MODAL ====================
function crmShowContactModal(editId) {
  const ct = editId ? _crmContacts.find(c => c.contact_id === editId) : null;

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:520px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="crm-contact-modal">';
  html += '<h3 style="margin-bottom:18px;color:#C04365">'+(ct?'Edit Contact':'Create New Contact')+'</h3>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Name *</label>';
  html += '<input type="text" id="crm-c-name" data-testid="crm-c-name" value="'+(ct?ct.name.replace(/"/g,'&quot;'):'')+'" placeholder="Customer name" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px;box-sizing:border-box"></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Phone *</label>';
  html += '<input type="text" id="crm-c-phone" value="'+(ct?ct.phone||'':'')+'" placeholder="+971..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Email</label>';
  html += '<input type="email" id="crm-c-email" value="'+(ct?ct.email||'':'')+'" placeholder="Email" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Category</label>';
  html += '<select id="crm-c-cat" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  ['regular','vip','wholesale','corporate','other'].forEach(c => { html += '<option value="'+c+'" '+((ct?ct.category:'regular')===c?'selected':'')+'>'+c.charAt(0).toUpperCase()+c.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Branch</label>';
  html += '<input type="text" id="crm-c-branch" value="'+(ct?ct.branch||'':'')+'" placeholder="Branch name" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Address</label>';
  html += '<input type="text" id="crm-c-address" value="'+(ct?ct.address||'':'')+'" placeholder="Address" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';

  html += '<div style="margin-bottom:18px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Notes</label>';
  html += '<textarea id="crm-c-notes" rows="2" placeholder="Notes..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+(ct?ct.notes||'':'')+'</textarea></div>';

  if (ct) {
    html += '<div id="crm-c-trend" data-testid="crm-c-trend" style="margin-bottom:18px;border:1px solid #EEF2F7;border-radius:10px;padding:12px;min-height:40px"><div style="font-size:12px;color:#999">Loading purchase trend…</div></div>';
    if (ct.phone && typeof waHistoryOpen === 'function') html += '<button type="button" onclick="waHistoryOpen(\'/customer-wa-history?contact_id=' + encodeURIComponent(ct.contact_id) + '\', \'' + String(ct.name || '').replace(/['"\\<>]/g, '') + '\')" data-testid="crm-c-wa-history" style="margin:-8px 0 16px;background:#F0FDF4;color:#128C7E;border:1px solid #BBF7D0;padding:6px 12px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700"><i class="fab fa-whatsapp"></i> WhatsApp history — every message Nishka sent this customer</button>';
  }

  html += '<div style="display:flex;justify-content:flex-end;gap:8px">';
  html += '<button class="btn btn-outline" onclick="crmCloseModal()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-c-save" onclick="crmSaveContact('+(editId?'\''+editId+'\'':'null')+')">'+(ct?'Update':'Create Contact')+'</button>';
  html += '</div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  if (editId) crmLoadContactTrend(editId);
}

async function crmLoadContactTrend(contactId) {
  var el = document.getElementById('crm-c-trend'); if (!el) return;
  try {
    var r = await fetch(API+'/crm/contacts/'+encodeURIComponent(contactId)+'/detail');
    var d = await r.json();
    var c = d.contact || {};
    var h = crmTrendHtml(d.purchase_trend, d.purchase_summary, c.vip_tier);
    h += crmOfferHistoryHtml(c.offer_history);
    h += crmFollowupsHtml(c.followups);
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div style="font-size:12px;color:#999">Purchase trend unavailable</div>'; }
}
function crmOfferHistoryHtml(hist) {
  hist = hist || [];
  if (!hist.length) return '';
  var h = '<div data-testid="crm-c-offer-history" style="margin-top:12px;border-top:1px dashed #E5E7EB;padding-top:10px"><div style="font-weight:800;font-size:12px;color:#334155;margin-bottom:6px">VIP Offer History</div>';
  hist.slice(0,8).forEach(function(o){
    var when = (o.at||'').slice(0,10);
    h += '<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0"><span style="color:#475569">'+when+' · '+(o.by_name||'')+'</span><span style="font-weight:700;color:'+(o.replied?'#2563EB':'#16A34A')+'">'+(o.replied?'✓ replied':'sent')+'</span></div>';
  });
  h += '</div>';
  return h;
}
function crmFollowupsHtml(fups) {
  fups = fups || [];
  if (!fups.length) return '';
  var h = '<div data-testid="crm-c-followups" style="margin-top:12px;border-top:1px dashed #E5E7EB;padding-top:10px"><div style="font-weight:800;font-size:12px;color:#334155;margin-bottom:6px">Follow-ups</div>';
  fups.slice(0,6).forEach(function(f){
    var when = (f.at||'').slice(0,10);
    h += '<div style="font-size:12px;padding:4px 0;border-bottom:1px solid #F1F5F9"><div style="color:#1A1A2E">'+((f.note||'').replace(/</g,'&lt;'))+'</div><div style="font-size:11px;color:#94A3B8">'+when+' · '+(f.by_name||'')+(f.date?' · reminder '+f.date:'')+'</div></div>';
  });
  h += '</div>';
  return h;
}

function crmTrendHtml(pt, ps, vipTier) {
  pt = pt || {}; ps = ps || {};
  if (!ps.total_purchases) return '<div style="font-size:12px;color:#94A3B8">No purchases matched from the sales upload yet. Run <b>Sync purchases</b> after the latest sales file to link this customer.</div>';
  var months = pt.monthly || [];
  var maxV = 0; months.forEach(function(m){ if ((m.value||0) > maxV) maxV = m.value; });
  var mlabels = ['J','F','M','A','M','J','J','A','S','O','N','D'];
  var bars = '';
  months.forEach(function(m,i){
    var v = m.value||0;
    var ht = maxV>0 ? Math.max(2, Math.round((Math.max(v,0)/maxV)*58)) : 2;
    var col = v>0 ? '#C04365' : '#E5E7EB';
    bars += '<div style="flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:3px" title="'+mlabels[i]+': AED '+Math.round(v).toLocaleString()+'"><div style="width:68%;height:'+ht+'px;background:'+col+';border-radius:3px 3px 0 0"></div><span style="font-size:9px;color:#94A3B8">'+mlabels[i]+'</span></div>';
  });
  var ty = pt.this_year||0, ly = pt.last_year||0;
  var delta = ly>0 ? Math.round(((ty-ly)/ly)*100) : (ty>0?100:0);
  var dcol = delta>=0 ? '#16A34A' : '#DC2626';
  var h = '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px"><span style="font-weight:800;font-size:12px;color:#334155">Purchase Trend <span style="font-weight:500;color:#94A3B8">('+(pt.monthly_year||'')+')</span></span>'+(vipTier?'<span style="background:linear-gradient(135deg,#FBBF24,#D4AF37);color:#4A2F00;border-radius:999px;padding:2px 10px;font-size:10px;font-weight:800">★ '+vipTier+'</span>':'')+'</div>';
  h += '<div style="display:flex;align-items:flex-end;gap:2px;height:74px;margin-bottom:8px">'+bars+'</div>';
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
  h += '<div style="flex:1;min-width:80px;background:#F8FAFC;border-radius:8px;padding:8px"><div style="font-size:10px;color:#94A3B8;text-transform:uppercase">'+(pt.this_year_label||'This yr')+'</div><div style="font-size:14px;font-weight:800;color:#1A1A2E">AED '+Math.round(ty).toLocaleString()+'</div></div>';
  h += '<div style="flex:1;min-width:80px;background:#F8FAFC;border-radius:8px;padding:8px"><div style="font-size:10px;color:#94A3B8;text-transform:uppercase">'+(pt.last_year_label||'Last yr')+'</div><div style="font-size:14px;font-weight:800;color:#1A1A2E">AED '+Math.round(ly).toLocaleString()+'</div></div>';
  h += '<div style="flex:1;min-width:70px;background:#F8FAFC;border-radius:8px;padding:8px"><div style="font-size:10px;color:#94A3B8;text-transform:uppercase">YoY</div><div style="font-size:14px;font-weight:800;color:'+dcol+'">'+(delta>=0?'+':'')+delta+'%</div></div>';
  h += '</div>';
  h += '<div style="margin-top:8px;font-size:11px;color:#64748B">Lifetime: <b style="color:#1A1A2E">AED '+Math.round(ps.total_value||0).toLocaleString()+'</b> · '+(ps.total_purchases||0)+' visit(s)</div>';
  return h;
}

async function crmSaveContact(editId) {
  const name = document.getElementById('crm-c-name').value.trim();
  var phone = document.getElementById('crm-c-phone').value.trim();
  if (!name) return alert('Name is required');
  if (!crmIsNameValid(name)) return alert('Name must contain only letters (no numbers)');
  if (phone) { phone = crmAutoPhone(phone); if (!crmIsPhoneValid(phone)) return alert('Phone must be valid with country code (e.g. +971501234567)'); }

  const body = {
    name: name,
    phone: phone || '',
    email: document.getElementById('crm-c-email').value.trim() || null,
    category: document.getElementById('crm-c-cat').value,
    branch: document.getElementById('crm-c-branch').value.trim() || null,
    address: document.getElementById('crm-c-address').value.trim() || null,
    notes: document.getElementById('crm-c-notes').value.trim() || null,
    created_by: currentUser.employee_id
  };

  try {
    let res;
    if (editId) {
      res = await fetch(API+'/crm/contacts/'+editId, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    } else {
      res = await fetch(API+'/crm/contacts', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    }
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    crmCloseModal();
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== CUSTOMER OCCASIONS (birthdays / anniversaries) ====================
let _crmOccNeedsOnly = false;
let _crmOccVipOnly = false;
let _crmBulkQueue = [];
let _crmBulkIdx = 0;
let _crmBulkStore = '';

async function crmSetWished(contactId, otype, wished, channel) {
  try {
    var res = await fetch(API + '/crm/occasions/wish', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ contact_id: contactId, occasion_type: otype, employee_id: _crmEid(), wished: wished, channel: channel }) });
    var d = await res.json();
    if (_crmOccasions) {
      ['today', 'upcoming'].forEach(function(k){
        (_crmOccasions[k] || []).forEach(function(it){
          if (it.contact_id === contactId && it.occasion_type === otype) { it.wished = d.wished; it.wished_by_name = d.by_name || ''; }
        });
      });
      _crmOccasions.today_wished = (_crmOccasions.today || []).filter(function(i){ return i.wished; }).length;
      _crmOccasions.today_pending = (_crmOccasions.today || []).filter(function(i){ return !i.wished; }).length;
    }
    crmRenderPage(document.getElementById('content'));
  } catch (e) {}
}
function crmMarkWished(contactId, otype, channel) { crmSetWished(contactId, otype, true, channel); }
function crmToggleWished(contactId, otype, curStr) { crmSetWished(contactId, otype, curStr !== 'true', 'manual'); }
// pt.131 — Call/Wish OPEN the channel (via the link) then confirm before marking
// green, so a customer is only "wished" when a message was actually sent.
function crmConfirmWish(contactId, otype, channel) {
  setTimeout(function(){
    var name = 'this customer';
    if (_crmOccasions) {
      ['today', 'upcoming'].forEach(function(k){
        (_crmOccasions[k] || []).forEach(function(it){
          if (it.contact_id === contactId && it.occasion_type === otype && it.name) name = it.name;
        });
      });
    }
    var msg = channel === 'call'
      ? ('Did you reach ' + name + ' to wish them?\n\nTap OK to mark them as wished.')
      : ('Did you send the wish to ' + name + ' on WhatsApp?\n\nTap OK to mark them as wished.');
    if (confirm(msg)) crmSetWished(contactId, otype, true, channel);
  }, 500);
  return true;
}

// pt.149 — 3-way call outcome: Reached / No answer / Cancel. Opens after the
// dialer so a call that never connects is tracked (amber) instead of lost.
function crmOccLookupName(contactId, otype) {
  var name = 'this customer';
  ['today', 'upcoming'].forEach(function(k){ if (_crmOccasions) (_crmOccasions[k] || []).forEach(function(it){ if (it.contact_id === contactId && it.occasion_type === otype && it.name) name = it.name; }); });
  ((_crmMissed && _crmMissed.missed) || []).forEach(function(it){ if (it.contact_id === contactId && it.occasion_type === otype && it.name) name = it.name; });
  return name;
}
function crmCallOutcome(contactId, otype) {
  setTimeout(function(){
    var name = crmOccLookupName(contactId, otype);
    var ex = document.getElementById('crm-call-outcome-modal'); if (ex) ex.remove();
    var h = '<div id="crm-call-outcome-modal" data-testid="crm-call-outcome-modal" style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:10000;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)this.remove()">';
    h += '<div style="background:#fff;border-radius:14px;width:380px;max-width:92vw;padding:22px">';
    h += '<h3 style="margin-bottom:6px;color:#1A1A2E;font-size:16px"><i class="fas fa-phone" style="margin-right:6px;color:#3B82F6"></i>Call to <b>'+name+'</b></h3>';
    h += '<div style="font-size:13px;color:#64748B;margin-bottom:16px">Calling doesn\'t mark the wish — tap the green <b>Mark</b> tick when you\'ve actually wished them. If the call didn\'t connect, log it below.</div>';
    h += '<button data-testid="crm-call-noanswer" onclick="crmCallAttempt(\''+contactId+'\',\''+otype+'\',\'no_answer\')" style="width:100%;padding:11px;margin-bottom:8px;border:1px solid #FED7AA;border-radius:9px;background:#FFF7ED;color:#C2410C;font-weight:800;font-size:13px;cursor:pointer"><i class="fas fa-phone-slash" style="margin-right:6px"></i>No answer / didn\'t connect</button>';
    h += '<button data-testid="crm-call-cancel" onclick="var m=document.getElementById(\'crm-call-outcome-modal\');if(m)m.remove()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:9px;background:#fff;color:#555;font-weight:700;font-size:13px;cursor:pointer">Close</button>';
    h += '</div></div>';
    document.body.insertAdjacentHTML('beforeend', h);
  }, 450);
  return true;
}
async function crmCallAttempt(contactId, otype, outcome) {
  var m = document.getElementById('crm-call-outcome-modal'); if (m) m.remove();
  try {
    var res = await fetch(API+'/crm/occasions/call-attempt', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ contact_id: contactId, occasion_type: otype, employee_id: _crmEid(), outcome: outcome }) });
    var d = await res.json();
    var upd = function(it){
      if (it.contact_id === contactId && it.occasion_type === otype) {
        if (outcome === 'reached') { it.wished = true; it.wished_by_name = d.by_name || ''; it.attempt_count = 0; it.attempt_outcome = ''; }
        else { it.attempt_count = d.attempt_count || ((it.attempt_count || 0) + 1); it.attempt_outcome = 'no_answer'; }
      }
    };
    ['today', 'upcoming'].forEach(function(k){ if (_crmOccasions) (_crmOccasions[k] || []).forEach(upd); });
    if (_crmMissed && _crmMissed.missed) _crmMissed.missed.forEach(upd);
    if (_crmOccasions) {
      _crmOccasions.today_wished = (_crmOccasions.today || []).filter(function(i){ return i.wished; }).length;
      _crmOccasions.today_pending = (_crmOccasions.today || []).filter(function(i){ return !i.wished; }).length;
    }
    crmRenderPage(document.getElementById('content'));
  } catch (e) {}
}

function crmTierBadge(t) {
  if (t === 'Elite') return ' <span data-testid="crm-tier-elite" style="background:#FEF3C7;color:#B45309;border:1px solid #FCD34D;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:800"><i class="fas fa-crown" style="margin-right:3px"></i>Elite</span>';
  if (t === 'VIP') return ' <span data-testid="crm-tier-vip" style="background:#EDE9FE;color:#6D28D9;border:1px solid #C4B5FD;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:800"><i class="fas fa-star" style="margin-right:3px"></i>VIP</span>';
  return '';
}

// pt.148 — "Spend on Card": lifetime value + visit count beside the tier badge.
function crmSpendChip(x) {
  if (!x || !x.total_value || x.total_value <= 0) return '';
  var v = Math.round(x.total_value).toLocaleString();
  var n = x.total_purchases || 0;
  return ' <span data-testid="crm-spend-chip-'+x.contact_id+'" title="Lifetime spend on card" style="background:#ECFDF5;color:#047857;border:1px solid #A7F3D0;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:700"><i class="fas fa-wallet" style="margin-right:3px"></i>AED '+v+' · '+n+' visit'+(n===1?'':'s')+'</span>';
}
// pt.149 — flag that a warmer "priority" greeting is auto-applied for VIP/Elite.
function crmPriorityTag(x) {
  if (!x || !x.is_priority_wish) return '';
  return ' <span data-testid="crm-priority-tag-'+x.contact_id+'" title="A warmer priority greeting is pre-filled for this valued customer" style="background:#FDF2F8;color:#BE185D;border:1px solid #FBCFE8;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:800"><i class="fas fa-wand-magic-sparkles" style="margin-right:3px"></i>Priority greeting</span>';
}
// pt.149 — "tried but didn't connect" amber flag (call no-answer). Prompts a WhatsApp fallback.
function crmTriedTag(x) {
  if (!x || x.wished || !(x.attempt_count > 0)) return '';
  return ' <span data-testid="crm-tried-tag-'+x.contact_id+'" title="Called but did not connect — try WhatsApp" style="background:#FFF7ED;color:#C2410C;border:1px solid #FED7AA;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:800"><i class="fas fa-phone-slash" style="margin-right:3px"></i>Tried '+x.attempt_count+'× · no answer</span>';
}

function crmOccasionRow(x) {
  var isB = x.occasion_type === 'birthday';
  var icon = isB ? 'fa-cake-candles' : 'fa-heart';
  var col = isB ? '#8B5CF6' : '#EC4899';
  var wa = crmWaLink(x.phone, x.wish_message);
  var tel = (x.phone || '').replace(/[^\d+]/g, '');
  var cid = "'" + x.contact_id + "','" + x.occasion_type + "'";
  var h = '<tr data-testid="crm-occasion-row-'+x.contact_id+'" style="border-top:1px solid #F1E8EC;'+(x.wished?'background:#F0FDF4':'')+'">';
  h += '<td style="padding:8px"><div style="font-weight:700;color:#1A1A2E">'+(x.name||'-')+crmTierBadge(x.vip_tier)+crmSpendChip(x)+crmPriorityTag(x)+crmTriedTag(x)+(x.wished?' <span style="color:#16A34A;font-size:11px;font-weight:700">✓ Wished'+(x.wished_by_name?' by '+x.wished_by_name:'')+'</span>':'')+'</div><div style="font-size:11px;color:#94A3B8">'+(x.branch||'—')+(x.nationality?' · '+x.nationality:(x.city?' · '+x.city:''))+'</div></td>';
  h += '<td style="padding:8px"><span style="background:'+col+'18;color:'+col+';border-radius:999px;padding:3px 10px;font-size:11px;font-weight:700"><i class="fas '+icon+'" style="margin-right:5px"></i>'+(isB?'Birthday':'Anniversary')+'</span></td>';
  h += '<td style="padding:8px;font-size:12px;color:#94A3B8"><i class="fas fa-eye-slash" style="margin-right:4px;opacity:0.6"></i><span data-testid="crm-occasion-phone-hidden-'+x.contact_id+'">Tap Call/Wish to reveal</span></td>';
  h += '<td style="padding:8px"><span style="font-weight:700;font-size:12px;color:'+(x.days_until===0?'#DC2626':'#B45309')+'">'+x.when+'</span></td>';
  h += '<td style="padding:8px;text-align:right;white-space:nowrap">';
  if (tel) h += '<a href="tel:'+tel+'" onclick="crmCallOutcome('+cid+')" data-testid="crm-occasion-call-'+x.contact_id+'" style="background:#3B82F6;color:#fff;padding:4px 10px;border-radius:6px;font-size:11px;font-weight:700;text-decoration:none;margin-right:6px"><i class="fas fa-phone" style="margin-right:4px"></i>Call</a>';
  if (wa) {
    var fk = 'occ-'+x.contact_id+'-'+x.occasion_type; _crmWaFb[fk] = wa;
    h += '<button onclick="crmWaSend(this,\'wish\',{contact_id:'+"\'"+x.contact_id+"\'"+',occasion_type:'+"\'"+x.occasion_type+"\'"+'},\''+fk+'\',function(d){crmWishSentLocal('+cid+',d)},function(){crmConfirmWish('+cid+',\'whatsapp\')})" data-testid="crm-occasion-wa-'+x.contact_id+'" title="Send the wish from Nishka\'s WhatsApp" style="background:#25D366;color:#fff;padding:4px 10px;border:none;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer;margin-right:6px"><i class="fab fa-whatsapp" style="margin-right:4px"></i>Wish</button>';
  }
  h += '<button onclick="crmToggleWished(\''+x.contact_id+'\',\''+x.occasion_type+'\',\''+(x.wished?'true':'false')+'\')" data-testid="crm-occasion-wished-'+x.contact_id+'" title="'+(x.wished?'Mark as not wished':'Mark as wished')+'" style="background:'+(x.wished?'#16A34A':'#fff')+';color:'+(x.wished?'#fff':'#16A34A')+';border:1px solid #16A34A;padding:4px 9px;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-check" style="margin-right:3px"></i>'+(x.wished?'Wished':'Mark')+'</button>';
  h += '</td>';
  h += '</tr>';
  return h;
}

// ==================== VIP LEADERBOARD + SPEND MILESTONES + OUTREACH + CLEANUP (pt.139) ====================
function crmMoney(v){ return 'AED ' + Math.round(v||0).toLocaleString(); }
function crmMonthLabel(m){ if(!m) return ''; var p=m.split('-'); var names=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']; return (names[parseInt(p[1],10)-1]||'')+' '+p[0]; }

function crmVipLbPanel() {
  var lb = _crmVipLb;
  if (!lb || !(lb.stores && lb.stores.length)) return '';
  var h = '<div data-testid="crm-vip-lb-panel" style="background:#FFFBEB;border:1px solid #FCE7B0;border-radius:12px;padding:16px;margin-bottom:20px">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px">';
  h += '<div style="display:flex;align-items:center;gap:8px"><i class="fas fa-crown" style="color:#D4AF37;font-size:18px"></i><span style="font-size:16px;font-weight:800;color:#92400E">Store VIP Leaderboard</span><span style="font-size:12px;color:#B45309">'+lb.total_vips+' VIP customers</span></div>';
  h += '<div style="display:flex;align-items:center;gap:6px"><button data-testid="crm-viplb-prev" onclick="crmVipLbNav(-1)" style="padding:4px 9px;font-size:12px;border:1px solid #F1D08A;border-radius:6px;background:#fff;cursor:pointer">‹</button>';
  h += '<span data-testid="crm-viplb-month" style="font-size:12px;font-weight:700;color:#92400E;min-width:78px;text-align:center">'+crmMonthLabel(lb.month)+'</span>';
  h += '<button data-testid="crm-viplb-next" onclick="crmVipLbNav(1)" style="padding:4px 9px;font-size:12px;border:1px solid #F1D08A;border-radius:6px;background:#fff;cursor:pointer">›</button></div></div>';
  h += '<div style="font-size:12px;color:#92400E;margin-bottom:10px">Ranked by <b>new-active VIPs in '+crmMonthLabel(lb.month)+'</b> (customers whose latest purchase was that month), then all-time VIP count.</div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="text-align:left;color:#92400E"><th style="padding:6px 8px">#</th><th style="padding:6px 8px">Store</th><th style="padding:6px 8px;text-align:center">New this month</th><th style="padding:6px 8px;text-align:center">VIP total</th><th style="padding:6px 8px;text-align:center">Elite</th><th style="padding:6px 8px;text-align:right">VIP value</th></tr></thead><tbody>';
  lb.stores.forEach(function(s,i){
    h += '<tr data-testid="crm-viplb-store-'+(s.branch||'').replace(/\s+/g,'_')+'" style="border-top:1px solid #FCE7B0">';
    h += '<td style="padding:6px 8px;font-weight:800;color:#B45309">'+(i+1)+'</td>';
    h += '<td style="padding:6px 8px;font-weight:700;color:#1A1A2E">'+(s.branch||'—')+'</td>';
    h += '<td style="padding:6px 8px;text-align:center"><span style="background:'+(s.month_count>0?'#16A34A':'#E5E7EB')+';color:'+(s.month_count>0?'#fff':'#6B7280')+';border-radius:999px;padding:2px 9px;font-size:11px;font-weight:800">+'+s.month_count+'</span></td>';
    h += '<td style="padding:6px 8px;text-align:center;font-weight:700">'+s.vip_count+'</td>';
    h += '<td style="padding:6px 8px;text-align:center;color:#B45309;font-weight:700">'+s.elite_count+'</td>';
    h += '<td style="padding:6px 8px;text-align:right;font-weight:700">'+crmMoney(s.total_value)+'</td></tr>';
  });
  h += '</tbody></table></div>';
  return h;
}
async function crmVipLbNav(delta){
  var m = _crmVipLbMonth || (_crmVipLb && _crmVipLb.month); if(!m) return;
  var p = m.split('-'); var dt = new Date(parseInt(p[0],10), parseInt(p[1],10)-1+delta, 1);
  if (dt > new Date()) return;   // no future
  _crmVipLbMonth = dt.getFullYear()+'-'+String(dt.getMonth()+1).padStart(2,'0');
  await _crmLoadExtras();
  crmRenderPage(document.getElementById('content'));
}

function crmMilestonesPanel() {
  var ms = _crmMilestones;
  if (!ms || !(ms.milestones && ms.milestones.length)) return '';
  var items = ms.milestones;
  var h = '<div data-testid="crm-milestones-panel" style="background:#EFFDF5;border:1px solid #BBF7D0;border-radius:12px;padding:16px;margin-bottom:20px">';
  h += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><i class="fas fa-bullseye" style="color:#059669;font-size:18px"></i><span style="font-size:16px;font-weight:800;color:#065F46">'+ms.total+' customer'+(ms.total>1?'s':'')+' near the next VIP tier</span></div>';
  h += '<div style="font-size:12px;color:#047857;margin-bottom:10px">Within '+crmMoney(ms.gap)+' of the next tier — one more purchase gets them there. Reach out with a reason to visit.</div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
  items.slice(0,8).forEach(function(m){
    var wa = crmWaLink(m.phone,'');
    var nm = (m.name||'').replace(/\\/g,'\\\\').replace(/'/g,"\\'");
    h += '<tr data-testid="crm-milestone-row-'+m.contact_id+'" style="border-top:1px solid #C6F0D6">';
    h += '<td style="padding:6px 8px"><div style="font-weight:700;color:#1A1A2E">'+(m.name||'-')+(m.has_followup?' <span title="Follow-up logged" style="color:#059669"><i class="fas fa-clipboard-check"></i></span>':'')+'</div><div style="font-size:11px;color:#94A3B8">'+(m.branch||'—')+(m.nationality?' · '+m.nationality:'')+'</div></td>';
    h += '<td style="padding:6px 8px;text-align:right"><div style="font-size:12px;color:#065F46;font-weight:700">'+crmMoney(m.total_value)+' → '+m.next_tier+'</div><div style="font-size:11px;color:#DC2626;font-weight:800">'+crmMoney(m.gap)+' to go</div></td>';
    h += '<td style="padding:6px 8px;text-align:right;white-space:nowrap">';
    h += '<button onclick="crmLogFollowup(\''+m.contact_id+'\',\''+nm+'\')" data-testid="crm-followup-btn-'+m.contact_id+'" title="Log a follow-up" style="background:#065F46;color:#fff;padding:4px 9px;border:none;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer;margin-right:5px"><i class="fas fa-clipboard-list"></i></button>';
    if (wa) _crmWaFb['ms-'+m.contact_id] = wa;
    h += (wa?'<button onclick="crmWaSend(this,\'milestone\',{contact_id:\''+m.contact_id+'\'},\'ms-'+m.contact_id+'\')" data-testid="crm-milestone-wa-'+m.contact_id+'" title="Send the new-collection message from Nishka\'s WhatsApp" style="background:#25D366;color:#fff;padding:4px 10px;border:none;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer"><i class="fab fa-whatsapp"></i></button>':'');
    h += '</td></tr>';
  });
  h += '</tbody></table>';
  if (items.length > 8) h += '<div style="font-size:12px;color:#065F46;font-weight:700;margin-top:6px">+'+(items.length-8)+' more</div>';
  h += '</div>';
  return h;
}

// ---- Follow-up Reminders (today's / overdue to-do) ----
function crmFollowupsDuePanel() {
  var fd = _crmFollowupsDue;
  if (!fd || !(fd.due && fd.due.length)) return '';
  var h = '<div data-testid="crm-followups-due-panel" style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:12px;padding:16px;margin-bottom:20px">';
  h += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><i class="fas fa-bell" style="color:#2563EB;font-size:18px"></i><span style="font-size:16px;font-weight:800;color:#1E40AF">'+fd.total+' follow-up'+(fd.total>1?'s':'')+' due today</span></div>';
  h += '<div style="font-size:12px;color:#1D4ED8;margin-bottom:10px">Reminders you set on customers that are due or overdue. Reach out, then mark done.</div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
  fd.due.slice(0,10).forEach(function(m){
    var wa = crmWaLink(m.phone,'');
    h += '<tr data-testid="crm-followup-due-'+m.contact_id+'" style="border-top:1px solid #DBEAFE">';
    h += '<td style="padding:6px 8px"><div style="font-weight:700;color:#1A1A2E">'+(m.name||'-')+(m.vip_tier?' <span style="background:#D4AF37;color:#4A2F00;border-radius:999px;padding:0 6px;font-size:9px;font-weight:800">'+m.vip_tier+'</span>':'')+'</div><div style="font-size:11px;color:#64748B">'+(m.note||'').replace(/</g,'&lt;')+'</div></td>';
    h += '<td style="padding:6px 8px;text-align:right;white-space:nowrap"><span style="font-size:11px;font-weight:700;color:'+(m.overdue?'#DC2626':'#2563EB')+'">'+(m.overdue?'Overdue · ':'')+(m.next_followup||'')+'</span></td>';
    h += '<td style="padding:6px 8px;text-align:right;white-space:nowrap">';
    if (wa) _crmWaFb['fu-'+m.contact_id] = wa;
    h += (wa?'<button onclick="crmWaSend(this,\'followup\',{contact_id:\''+m.contact_id+'\'},\'fu-'+m.contact_id+'\')" data-testid="crm-followup-wa-'+m.contact_id+'" title="Send the follow-up message from Nishka\'s WhatsApp" style="background:#25D366;color:#fff;padding:4px 9px;border:none;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer;margin-right:5px"><i class="fab fa-whatsapp"></i></button>':'');
    h += '<button onclick="crmFollowupDone(\''+m.contact_id+'\')" data-testid="crm-followup-done-'+m.contact_id+'" style="background:#2563EB;color:#fff;padding:4px 10px;border:none;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer">Done</button>';
    h += '</td></tr>';
  });
  h += '</tbody></table>';
  if (fd.due.length > 10) h += '<div style="font-size:12px;color:#1E40AF;font-weight:700;margin-top:6px">+'+(fd.due.length-10)+' more</div>';
  h += '</div>';
  return h;
}
async function crmFollowupDone(cid) {
  try {
    await fetch(API+'/crm/contacts/'+cid+'/followup-done', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:_crmEid()})});
    await _crmLoadExtras();
    crmRenderPage(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

// ---- Tier Change Alerts ----
function crmTierChangesPanel() {
  var tc = _crmTierChanges;
  if (!tc || !(tc.changes && tc.changes.length)) return '';
  var h = '<div data-testid="crm-tier-changes-panel" style="background:#FDF2F8;border:1px solid #FBCFE8;border-radius:12px;padding:16px;margin-bottom:20px">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px"><div style="display:flex;align-items:center;gap:8px"><i class="fas fa-arrow-up-right-dots" style="color:#DB2777;font-size:18px"></i><span style="font-size:16px;font-weight:800;color:#9D174D">'+tc.changes.length+' new VIP/Elite tier upgrade'+(tc.changes.length>1?'s':'')+'</span></div>';
  h += '<button onclick="crmAckTierChanges()" data-testid="crm-tier-ack-all" style="padding:4px 12px;font-size:12px;font-weight:700;border:1px solid #F9A8D4;background:#fff;color:#9D174D;border-radius:6px;cursor:pointer">Dismiss all</button></div>';
  h += '<div style="font-size:12px;color:#9D174D;margin-bottom:10px">Customers who crossed into a higher tier after the latest sales upload — welcome or reward them.</div>';
  tc.changes.slice(0,12).forEach(function(e){
    h += '<div data-testid="crm-tier-change-'+(e.contact_id||'')+'" style="display:flex;justify-content:space-between;align-items:center;padding:7px 8px;border-top:1px solid #FBCFE8">';
    h += '<div><span style="font-weight:700;color:#1A1A2E">'+(e.name||'-')+'</span> <span style="font-size:11px;color:#94A3B8">'+(e.branch||'—')+'</span></div>';
    h += '<div style="display:flex;align-items:center;gap:8px"><span style="font-size:12px;color:#64748B">'+(e.from_tier||'—')+' → <b style="color:#DB2777">'+(e.to_tier||'')+'</b></span><span style="font-size:12px;color:#059669;font-weight:700">'+crmMoney(e.value)+'</span>';
    h += '<button onclick="crmAckTierChanges(\''+(e.event_key||'')+'\')" data-testid="crm-tier-dismiss-'+(e.contact_id||'')+'" title="Dismiss" style="border:none;background:transparent;color:#9D174D;cursor:pointer;font-size:14px">✕</button></div></div>';
  });
  h += '</div>';
  return h;
}
async function crmAckTierChanges(key) {
  try {
    var body = key ? {employee_id:_crmEid(), event_key:key} : {employee_id:_crmEid(), all:true};
    await fetch(API+'/crm/tier-changes/ack', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    var tcRes = await fetch(API+'/crm/tier-changes?employee_id='+encodeURIComponent(_crmEid())); _crmTierChanges = await tcRes.json();
    crmRenderPage(document.getElementById('content'));
  } catch(e) {}
}

// ---- Milestone follow-up ----
function crmLogFollowup(cid, name) {
  var html = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:9999;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseFollowup()" id="crm-followup-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:420px;max-width:94vw;padding:24px" data-testid="crm-followup-modal">';
  html += '<h3 style="margin:0 0 4px;color:#065F46"><i class="fas fa-clipboard-list" style="margin-right:6px"></i>Log follow-up</h3>';
  html += '<div style="font-size:12px;color:#64748B;margin-bottom:14px">'+(name||'')+'</div>';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Note</label>';
  html += '<textarea id="crm-fu-note" data-testid="crm-followup-note" rows="3" placeholder="e.g. Call about the new bridal collection" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical;margin-bottom:10px"></textarea>';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Reminder date (optional)</label>';
  html += dmyDate('crm-fu-date','',{block:true, testid:'crm-followup-date', style:'padding:9px;padding-right:34px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box', wrapStyle:'margin-bottom:16px'});
  html += '<div style="display:flex;justify-content:flex-end;gap:8px"><button class="btn btn-outline" onclick="crmCloseFollowup()">Cancel</button><button class="btn btn-primary" data-testid="crm-followup-save" onclick="crmSaveFollowup(\''+cid+'\',this)">Save follow-up</button></div>';
  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}
function crmCloseFollowup(){ var m=document.getElementById('crm-followup-modal'); if(m) m.remove(); }
async function crmSaveFollowup(cid, btn) {
  var note = (document.getElementById('crm-fu-note')||{}).value || '';
  var date = dateISO('crm-fu-date') || '';
  if (!note.trim()) { alert('Please enter a note.'); return; }
  if (btn) { btn.disabled = true; btn.textContent = 'Saving…'; }
  try {
    var r = await fetch(API+'/crm/contacts/'+cid+'/followup', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:_crmEid(),note:note,date:date})});
    var d = await r.json();
    if (!r.ok) { alert('Error: '+(d.detail||'Failed')); if(btn){btn.disabled=false;btn.textContent='Save follow-up';} return; }
    crmCloseFollowup();
    await _crmLoadExtras();
    crmRenderPage(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}


// ---- VIP Outreach (guided one-at-a-time WhatsApp offer queue) ----
async function crmShowVipOffer() {
  var eid = encodeURIComponent(_crmEid());
  var camp = null;
  try { var r = await fetch(API+'/crm/offer-campaign?employee_id='+eid); camp = await r.json(); } catch(e) {}
  if (!camp) return alert('Could not load VIP customers.');
  _crmOfferCampaign = camp;
  try { var sr = await fetch(API+'/crm/settings'); var s = await sr.json(); _crmOfferTemplate = s.offer_template || ''; } catch(e) {}
  var pending = (camp.pending||[]).filter(function(c){ return c.phone; });
  _crmVipOfferQueue = pending; _crmVipOfferIdx = 0;
  var html = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:540px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:26px" data-testid="crm-vip-offer-modal">';
  html += '<h3 style="margin:0 0 6px;color:#C04365"><i class="fas fa-crown" style="color:#D4AF37;margin-right:6px"></i>VIP Offer Outreach <span style="font-size:12px;color:#94A3B8;font-weight:500">('+camp.vip_total+' VIPs · '+crmMonthLabel(camp.month)+')</span></h3>';
  html += '<div data-testid="crm-offer-stats" style="display:flex;gap:8px;margin-bottom:12px">';
  html += '<div style="flex:1;background:#F0FDF4;border-radius:8px;padding:8px;text-align:center"><div style="font-size:16px;font-weight:800;color:#16A34A">'+camp.sent_count+'</div><div style="font-size:10px;color:#065F46;text-transform:uppercase">Messaged</div></div>';
  html += '<div style="flex:1;background:#EFF6FF;border-radius:8px;padding:8px;text-align:center"><div style="font-size:16px;font-weight:800;color:#2563EB">'+camp.replied_count+'</div><div style="font-size:10px;color:#1E40AF;text-transform:uppercase">Replied</div></div>';
  html += '<div style="flex:1;background:#FEF3C7;border-radius:8px;padding:8px;text-align:center"><div style="font-size:16px;font-weight:800;color:#B45309">'+camp.pending_count+'</div><div style="font-size:10px;color:#92400E;text-transform:uppercase">Pending</div></div>';
  html += '</div>';
  html += '<div style="display:flex;gap:6px;margin-bottom:12px"><button id="crm-offer-tab-send" data-testid="crm-offer-tab-send" onclick="crmOfferTab(\'send\')" style="flex:1;padding:8px 4px;border-radius:8px;border:none;background:#C04365;color:#fff;font-size:12px;font-weight:700;cursor:pointer">Send queue ('+pending.length+')</button>';
  html += '<button id="crm-offer-tab-log" data-testid="crm-offer-tab-log" onclick="crmOfferTab(\'log\')" style="flex:1;padding:8px 4px;border-radius:8px;border:1px solid #ddd;background:#fff;color:#64748B;font-size:12px;font-weight:700;cursor:pointer">Campaign log</button>';
  html += '<button id="crm-offer-tab-analytics" data-testid="crm-offer-tab-analytics" onclick="crmOfferTab(\'analytics\')" style="flex:1;padding:8px 4px;border-radius:8px;border:1px solid #ddd;background:#fff;color:#64748B;font-size:12px;font-weight:700;cursor:pointer">Analytics</button></div>';
  html += '<div id="crm-offer-send-wrap">';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Offer message (<code>{name}</code> = first name)</label>';
  html += '<textarea id="crm-vip-offer-text" data-testid="crm-vip-offer-text" rows="3" oninput="crmVipOfferRender()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical;margin-bottom:12px">'+((_crmOfferTemplate||'').replace(/</g,'&lt;'))+'</textarea>';
  html += '<div id="crm-vip-offer-body"></div></div>';
  html += '<div id="crm-offer-log-wrap" style="display:none"></div>';
  html += '<div id="crm-offer-analytics-wrap" style="display:none"></div>';
  html += '<div style="display:flex;justify-content:flex-end;margin-top:14px"><button class="btn btn-outline" onclick="crmCloseModal()">Close</button></div>';
  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  crmVipOfferRender();
}
function crmOfferTab(which) {
  var wraps={send:'crm-offer-send-wrap',log:'crm-offer-log-wrap',analytics:'crm-offer-analytics-wrap'};
  var btns={send:'crm-offer-tab-send',log:'crm-offer-tab-log',analytics:'crm-offer-tab-analytics'};
  Object.keys(wraps).forEach(function(k){
    var w=document.getElementById(wraps[k]); if(w) w.style.display=(k===which?'block':'none');
    var b=document.getElementById(btns[k]); if(b){ if(k===which){ b.style.background='#C04365'; b.style.color='#fff'; b.style.border='none'; } else { b.style.background='#fff'; b.style.color='#64748B'; b.style.border='1px solid #ddd'; } }
  });
  if (which==='log') crmOfferLogRender();
  else if (which==='analytics') crmOfferAnalyticsRender();
}
async function crmOfferAnalyticsRender() {
  var el = document.getElementById('crm-offer-analytics-wrap'); if (!el) return;
  el.innerHTML = '<div style="text-align:center;padding:18px;color:#94A3B8">Loading analytics…</div>';
  var data = null;
  try { var r = await fetch(API+'/crm/campaign-analytics?employee_id='+encodeURIComponent(_crmEid())+'&months=12'); data = await r.json(); } catch(e) {}
  if (!data || !data.months || !data.months.length) {
    el.innerHTML = '<div data-testid="crm-analytics-empty" style="text-align:center;padding:24px;color:#94A3B8">No campaign activity yet. Once you start messaging VIPs, each month\'s reply-rate and revenue will show here.</div>';
    return;
  }
  var maxRev = Math.max.apply(null, data.months.map(function(m){return m.revenue||0;}).concat([1]));
  var h = '<div data-testid="crm-analytics-summary" style="display:flex;gap:8px;margin-bottom:12px">';
  h += '<div style="flex:1;background:#EFF6FF;border-radius:8px;padding:8px;text-align:center"><div style="font-size:16px;font-weight:800;color:#2563EB">'+data.overall_reply_rate+'%</div><div style="font-size:10px;color:#1E40AF;text-transform:uppercase">Overall reply rate</div></div>';
  h += '<div style="flex:1;background:#F0FDF4;border-radius:8px;padding:8px;text-align:center"><div style="font-size:16px;font-weight:800;color:#16A34A">'+Math.round(data.total_revenue||0).toLocaleString()+' AED</div><div style="font-size:10px;color:#065F46;text-transform:uppercase">Total revenue</div></div>';
  h += '</div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="color:#64748B"><th style="padding:4px 6px;text-align:left">Month</th><th style="padding:4px 6px;text-align:right">Msg</th><th style="padding:4px 6px;text-align:right">Rep</th><th style="padding:4px 6px;text-align:right">Reply rate</th><th style="padding:4px 6px;text-align:right">Revenue</th></tr></thead><tbody>';
  data.months.slice().reverse().forEach(function(m){
    var rr = m.reply_rate||0; var rrColor = rr>=50?'#16A34A':(rr>=25?'#B45309':'#DC2626');
    var revW = Math.max(2, Math.round((m.revenue||0)/maxRev*100));
    h += '<tr data-testid="crm-analytics-row-'+m.month+'" style="border-top:1px solid #F1F5F9">';
    h += '<td style="padding:6px">'+crmMonthLabel(m.month)+'</td>';
    h += '<td style="padding:6px;text-align:right">'+m.messaged+'</td>';
    h += '<td style="padding:6px;text-align:right">'+m.replied+'</td>';
    h += '<td style="padding:6px;text-align:right" data-testid="crm-analytics-reply-rate-'+m.month+'"><span style="font-weight:800;color:'+rrColor+'">'+rr+'%</span></td>';
    h += '<td style="padding:6px;text-align:right" data-testid="crm-analytics-revenue-'+m.month+'"><div style="display:flex;align-items:center;justify-content:flex-end;gap:6px"><span style="height:6px;width:'+revW+'px;max-width:60px;background:#16A34A;border-radius:3px;display:inline-block"></span><span>'+Math.round(m.revenue||0).toLocaleString()+'</span></div></td>';
    h += '</tr>';
  });
  h += '</tbody></table>';
  h += '<div style="font-size:10px;color:#94A3B8;margin-top:8px">Revenue = net sales from the messaged VIPs during that campaign month.</div>';
  el.innerHTML = h;
}
function crmOfferLogRender() {
  var el = document.getElementById('crm-offer-log-wrap'); if (!el || !_crmOfferCampaign) return;
  var camp = _crmOfferCampaign;
  var h = '<div style="display:flex;justify-content:flex-end;margin-bottom:6px"><button onclick="crmExportCampaign()" data-testid="crm-campaign-export" style="padding:6px 12px;font-size:12px;font-weight:700;border:1px solid #C04365;background:#fff;color:#C04365;border-radius:6px;cursor:pointer"><i class="fas fa-download" style="margin-right:5px"></i>Export CSV</button></div>';
  function grp(title, list, color, withReply) {
    if (!list.length) return '';
    var s = '<div style="font-size:12px;font-weight:800;color:'+color+';margin:8px 0 4px">'+title+' ('+list.length+')</div>';
    list.forEach(function(c){
      var lo = c.offer || {};
      s += '<div data-testid="crm-offer-log-'+c.contact_id+'" style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border-top:1px solid #F1F5F9">';
      s += '<div><div style="font-weight:700;color:#1A1A2E;font-size:13px">'+(c.name||'-')+' <span style="background:#D4AF37;color:#4A2F00;border-radius:999px;padding:0 6px;font-size:9px;font-weight:800">'+(c.vip_tier||'VIP')+'</span></div><div style="font-size:11px;color:#94A3B8">'+(lo.by_name?'by '+lo.by_name:'')+(lo.replied?' · replied':'')+'</div></div>';
      if (withReply) {
        if (c.offer && c.offer.replied) s += '<button onclick="crmToggleReplied(\''+c.contact_id+'\',false)" data-testid="crm-offer-unreply-'+c.contact_id+'" style="padding:4px 9px;font-size:11px;font-weight:700;border:1px solid #ddd;background:#fff;color:#64748B;border-radius:6px;cursor:pointer">Undo reply</button>';
        else s += '<button onclick="crmToggleReplied(\''+c.contact_id+'\',true)" data-testid="crm-offer-reply-'+c.contact_id+'" style="padding:4px 9px;font-size:11px;font-weight:700;border:none;background:#2563EB;color:#fff;border-radius:6px;cursor:pointer">Mark replied</button>';
      }
      s += '</div>';
    });
    return s;
  }
  h += grp('✓ Replied', camp.replied, '#2563EB', true);
  h += grp('Messaged — awaiting reply', camp.sent, '#16A34A', true);
  h += grp('Not yet messaged', camp.pending.slice(0,50), '#B45309', false);
  if (!h) h = '<div style="text-align:center;padding:20px;color:#94A3B8">No VIP customers in your view yet.</div>';
  el.innerHTML = h;
}
function crmExportCampaign() {
  var camp = _crmOfferCampaign; if (!camp) return;
  var rows = [['Name','Phone','Store','Tier','Status','Sent by','Sent at','Month']];
  function push(list, status){ (list||[]).forEach(function(c){ var o=c.offer||{}; rows.push([c.name||'', "'"+(c.phone||''), c.branch||'', c.vip_tier||'', status, o.by_name||'', (o.at||'').slice(0,10), o.month||camp.month||'']); }); }
  push(camp.replied, 'Replied');
  push(camp.sent, 'Messaged');
  push(camp.pending, 'Pending');
  var csv = rows.map(function(r){ return r.map(function(x){ return '"'+String(x).replace(/"/g,'""')+'"'; }).join(','); }).join('\n');
  var blob = new Blob([csv], {type:'text/csv'});
  var a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'crm-vip-campaign-'+(camp.month||'')+'.csv';
  document.body.appendChild(a); a.click(); a.remove();
}
async function crmToggleReplied(cid, replied) {
  try {
    await fetch(API+'/crm/contacts/offer-replied', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({contact_id:cid,employee_id:_crmEid(),replied:replied})});
    var r = await fetch(API+'/crm/offer-campaign?employee_id='+encodeURIComponent(_crmEid())); _crmOfferCampaign = await r.json();
    // refresh stat cards
    var stats = document.querySelector('[data-testid="crm-offer-stats"]');
    if (stats) stats.querySelectorAll('div > div:first-child').forEach(function(el,i){ el.textContent = [_crmOfferCampaign.sent_count,_crmOfferCampaign.replied_count,_crmOfferCampaign.pending_count][i]; });
    crmOfferLogRender();
  } catch(e) {}
}
function crmVipOfferMsg(c){ var t = (document.getElementById('crm-vip-offer-text')||{}).value || _crmOfferTemplate || ''; var first = ((c.name||'').trim().split(/\s+/)[0]||''); first = first ? first.charAt(0)+first.slice(1).toLowerCase() : ''; return t.replace(/\{name\}/g, first); }
function crmVipOfferRender() {
  var el = document.getElementById('crm-vip-offer-body'); if (!el) return;
  var q = _crmVipOfferQueue, i = _crmVipOfferIdx;
  if (!q.length) { el.innerHTML = '<div style="text-align:center;padding:20px;color:#16A34A;font-weight:700"><i class="fas fa-circle-check" style="font-size:24px;margin-bottom:8px;display:block"></i>Every VIP has already been messaged this month. Nice work!</div>'; return; }
  if (i >= q.length) { el.innerHTML = '<div style="text-align:center;padding:20px;color:#16A34A;font-weight:700"><i class="fas fa-circle-check" style="font-size:24px;margin-bottom:8px;display:block"></i>All done — reached '+q.length+' VIP customers!</div>'; return; }
  var c = q[i];
  var msg = crmVipOfferMsg(c);
  var wa = crmWaLink(c.phone, msg);
  var h = '<div data-testid="crm-vip-offer-card" style="border:1px solid #EEF2F7;border-radius:10px;padding:14px;background:#FCFCFD">';
  h += '<div style="font-size:12px;color:#94A3B8;margin-bottom:6px">Customer '+(i+1)+' of '+q.length+' pending</div>';
  h += '<div style="font-weight:800;font-size:15px;color:#1A1A2E">'+(c.name||'-')+' <span style="background:#D4AF37;color:#4A2F00;border-radius:999px;padding:1px 8px;font-size:10px;font-weight:800">★ '+(c.vip_tier||'VIP')+'</span></div>';
  h += '<div style="font-size:12px;color:#64748B;margin-bottom:2px">'+(c.phone||'')+' · '+(c.branch||'—')+'</div>';
  h += '<div style="font-size:12px;color:#059669;font-weight:700;margin-bottom:10px">'+crmMoney(c.total_value)+' lifetime</div>';
  h += '<div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;padding:10px;font-size:13px;color:#166534;margin-bottom:12px;white-space:pre-wrap">'+msg.replace(/</g,'&lt;')+'</div>';
  h += '<div style="display:flex;gap:8px">';
  if (wa) { _crmWaFb['vip-'+c.contact_id] = wa; h += '<button onclick="crmWaSend(this,\'offer\',{contact_id:\''+c.contact_id+'\'},\'vip-'+c.contact_id+'\',crmVipOfferNext,crmVipOfferSent)" data-testid="crm-vip-offer-send" title="Sends the approved VIP offer message from Nishka\'s WhatsApp" style="flex:1;text-align:center;background:#25D366;color:#fff;border:none;padding:10px;border-radius:8px;font-size:13px;font-weight:700;cursor:pointer"><i class="fab fa-whatsapp" style="margin-right:5px"></i>Send &amp; next</button>'; }
  h += '<button onclick="crmVipOfferSkip()" data-testid="crm-vip-offer-skip" style="padding:10px 16px;border-radius:8px;font-size:13px;font-weight:700;border:1px solid #ddd;background:#fff;cursor:pointer">Skip</button>';
  h += '</div></div>';
  el.innerHTML = h;
}
async function crmVipOfferSent() {
  var c = _crmVipOfferQueue[_crmVipOfferIdx];
  if (c) { try { await fetch(API+'/crm/contacts/offer-sent', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({contact_id:c.contact_id,employee_id:_crmEid()})}); c.last_offer = true; } catch(e){} }
  setTimeout(function(){ _crmVipOfferIdx++; crmVipOfferRender(); }, 400);
}
function crmVipOfferSkip() { _crmVipOfferIdx++; crmVipOfferRender(); }
function crmVipOfferNext() { var c = _crmVipOfferQueue[_crmVipOfferIdx]; if (c) c.last_offer = true; _crmVipOfferIdx++; crmVipOfferRender(); }  // pt.490 — the server already marked it sent

// ---- Unmatched Cleanup (link customers to sales records) ----
async function crmShowUnmatched() {
  _crmUnmatchedSkip = 0;
  var html = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:720px;max-width:97vw;max-height:92vh;overflow-y:auto;padding:26px" data-testid="crm-unmatched-modal">';
  html += '<h3 style="margin:0 0 6px;color:#C04365"><i class="fas fa-link-slash" style="margin-right:6px"></i>Unmatched Customers</h3>';
  html += '<div style="font-size:12px;color:#64748B;margin-bottom:14px">These customers have no purchases linked from the sales upload — usually a small name spelling difference. Pick the correct sales record to link their spend, or mark as no match.</div>';
  html += '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;background:#EEF2FF;border:1px solid #C7D2FE;border-radius:10px;padding:10px;margin-bottom:14px">';
  html += '<i class="fas fa-wand-magic-sparkles" style="color:#4361EE"></i><span style="font-size:13px;font-weight:700;color:#3730A3">Auto-link strong matches at</span>';
  html += '<select id="crm-autolink-pct" data-testid="crm-autolink-pct" style="padding:5px 8px;border:1px solid #C7D2FE;border-radius:6px;font-size:13px">';
  [95,90,85,80].forEach(function(p){ html += '<option value="'+p+'" '+(p===_crmAutoLinkPct?'selected':'')+'>'+p+'%+</option>'; });
  html += '</select>';
  html += '<button onclick="crmAutoLink(this)" data-testid="crm-autolink-btn" style="padding:6px 14px;font-size:13px;font-weight:700;border:none;background:#4361EE;color:#fff;border-radius:6px;cursor:pointer">Auto-link all</button>';
  html += '<span style="font-size:11px;color:#64748B">Links as aliases (keeps real names). You confirm the count first.</span></div>';
  html += '<div id="crm-unmatched-body"><div style="text-align:center;padding:20px;color:#999"><div class="spinner"></div>Loading…</div></div>';
  html += '<div style="display:flex;justify-content:flex-end;margin-top:14px"><button class="btn btn-outline" onclick="crmCloseModal()">Close</button></div>';
  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  crmUnmatchedLoad();
}
async function crmUnmatchedLoad() {
  var el = document.getElementById('crm-unmatched-body'); if (!el) return;
  el.innerHTML = '<div style="text-align:center;padding:20px;color:#999"><div class="spinner"></div>Loading…</div>';
  try { var r = await fetch(API+'/crm/contacts/unmatched?employee_id='+encodeURIComponent(_crmEid())+'&skip='+_crmUnmatchedSkip+'&limit=15'); var d = await r.json(); _crmUnmatched = d.contacts || []; _crmUnmatchedTotal = d.total || 0; } catch(e) { _crmUnmatched = []; _crmUnmatchedTotal = 0; }
  crmUnmatchedRender();
}
function crmUnmatchedRender() {
  var el = document.getElementById('crm-unmatched-body'); if (!el) return;
  if (!_crmUnmatched.length) { el.innerHTML = '<div style="text-align:center;padding:20px;color:#16A34A;font-weight:700">Nothing left to review — every customer is linked or dismissed. 🎉</div>'; return; }
  var h = '<div style="font-size:12px;color:#888;margin-bottom:10px">'+_crmUnmatchedTotal+' unmatched · showing '+(_crmUnmatchedSkip+1)+'–'+(_crmUnmatchedSkip+_crmUnmatched.length)+'</div>';
  _crmUnmatched.forEach(function(c){
    h += '<div data-testid="crm-unmatched-row-'+c.contact_id+'" style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:10px">';
    h += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><div><div style="font-weight:800;color:#1A1A2E">'+(c.name||'-')+'</div><div style="font-size:11px;color:#94A3B8">'+(c.phone||'—')+' · '+(c.branch||'—')+(c.nationality?' · '+c.nationality:'')+'</div></div>';
    h += '<button onclick="crmUnmatchedDismiss(\''+c.contact_id+'\')" data-testid="crm-unmatched-dismiss-'+c.contact_id+'" style="padding:4px 10px;font-size:11px;font-weight:700;border:1px solid #ddd;background:#fff;border-radius:6px;cursor:pointer;color:#64748B">No match</button></div>';
    if (c.suggestions && c.suggestions.length) {
      c.suggestions.forEach(function(s,si){
        var sn = (s.sales_name||'').replace(/\\/g,'\\\\').replace(/'/g,"\\'");
        h += '<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;background:#F8FAFC;border-radius:8px;margin-top:6px">';
        h += '<div style="font-size:13px"><span style="font-weight:700;color:#1A1A2E">'+s.sales_name+'</span> <span style="background:#EEF2FF;color:#4361EE;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:700">'+s.match_pct+'% match</span><div style="font-size:11px;color:#059669;font-weight:700">'+crmMoney(s.total_value)+' · '+s.visits+' visit(s)</div></div>';
        h += '<div style="display:flex;gap:6px">';
        h += '<button onclick="crmUnmatchedLink(\''+c.contact_id+'\',\''+sn+'\',\'alias\',this)" data-testid="crm-unmatched-link-'+c.contact_id+'-'+si+'" style="padding:5px 10px;font-size:11px;font-weight:700;border:none;background:#C04365;color:#fff;border-radius:6px;cursor:pointer">Link</button>';
        h += '<button onclick="crmUnmatchedLink(\''+c.contact_id+'\',\''+sn+'\',\'rename\',this)" data-testid="crm-unmatched-rename-'+c.contact_id+'-'+si+'" title="Rename this customer to the sales name" style="padding:5px 10px;font-size:11px;font-weight:700;border:1px solid #C04365;background:#fff;color:#C04365;border-radius:6px;cursor:pointer">Rename</button>';
        h += '</div></div>';
      });
    } else {
      h += '<div style="font-size:12px;color:#94A3B8;font-style:italic;margin-top:4px">No likely sales match found — mark as no match.</div>';
    }
    h += '</div>';
  });
  h += '<div style="display:flex;justify-content:center;gap:10px;margin-top:6px">';
  h += '<button data-testid="crm-unmatched-prev" onclick="crmUnmatchedPage(-1)" '+(_crmUnmatchedSkip<=0?'disabled':'')+' style="padding:5px 12px;font-size:12px;border:1px solid #ddd;border-radius:6px;background:'+(_crmUnmatchedSkip<=0?'#F3F4F6':'#fff')+'">‹ Prev</button>';
  h += '<button data-testid="crm-unmatched-next" onclick="crmUnmatchedPage(1)" '+((_crmUnmatchedSkip+15>=_crmUnmatchedTotal)?'disabled':'')+' style="padding:5px 12px;font-size:12px;border:1px solid #ddd;border-radius:6px;background:'+((_crmUnmatchedSkip+15>=_crmUnmatchedTotal)?'#F3F4F6':'#fff')+'">Next ›</button>';
  h += '</div>';
  el.innerHTML = h;
}
function crmUnmatchedPage(dir){ var ns=_crmUnmatchedSkip+dir*15; if(ns<0)ns=0; if(ns>=_crmUnmatchedTotal)return; _crmUnmatchedSkip=ns; crmUnmatchedLoad(); }
async function crmUnmatchedLink(cid, salesName, mode, btn) {
  if (mode==='rename' && !confirm('Rename this customer to "'+salesName+'"? This changes the customer\'s display name.')) return;
  if (btn) { btn.disabled = true; btn.textContent = '…'; }
  try {
    var r = await fetch(API+'/crm/contacts/'+cid+'/link-sales', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:_crmEid(),sales_name:salesName,mode:mode})});
    var d = await r.json();
    if (!r.ok) { alert('Error: '+(d.detail||'Failed')); if(btn){btn.disabled=false;btn.textContent='Link';} return; }
    crmUnmatchedLoad();
  } catch(e) { alert('Error: '+e.message); }
}
async function crmUnmatchedDismiss(cid) {
  try { await fetch(API+'/crm/contacts/'+cid+'/dismiss-unmatched', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:_crmEid(),ignored:true})}); crmUnmatchedLoad(); } catch(e) { alert('Error: '+e.message); }
}
async function crmAutoLink(btn) {
  var sel = document.getElementById('crm-autolink-pct');
  var pct = sel ? parseInt(sel.value,10) : 90; _crmAutoLinkPct = pct;
  if (btn) { btn.disabled = true; btn.textContent = 'Checking…'; }
  try {
    var pr = await fetch(API+'/crm/contacts/auto-link', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:_crmEid(),preview:true,threshold:pct})});
    var pd = await pr.json();
    if (btn) { btn.disabled = false; btn.textContent = 'Auto-link all'; }
    if (!pd.count) { alert('No customers have a '+pct+'%+ confident match right now.'); return; }
    var sample = (pd.sample||[]).slice(0,5).map(function(s){ return '• '+s.name+'  →  '+s.sales_name+' ('+s.match_pct+'%)'; }).join('\n');
    if (!confirm(pd.count+' customer(s) have a '+pct+'%+ match. Link them all (as aliases, keeping their real names)?\n\n'+sample+(pd.count>5?'\n…and more':''))) return;
    if (btn) { btn.disabled = true; btn.textContent = 'Linking…'; }
    var cr = await fetch(API+'/crm/contacts/auto-link', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:_crmEid(),preview:false,threshold:pct})});
    var cd = await cr.json();
    alert('Linked '+cd.linked+' customer(s)'+(cd.tier_upgrades?' · '+cd.tier_upgrades+' new VIP/Elite':'')+'.');
    _crmUnmatchedSkip = 0; crmUnmatchedLoad();
  } catch(e) { if (btn) { btn.disabled = false; btn.textContent = 'Auto-link all'; } alert('Error: '+e.message); }
}

function crmOccasionsPanel() {
  var o = _crmOccasions;
  if (!o) return '';
  var today = o.today || [], up = o.upcoming || [];
  if (today.length === 0 && up.length === 0) return '';
  var h = '<div data-testid="crm-occasions-panel" style="background:#FDF4FF;border:1px solid #F0D9FA;border-radius:12px;padding:16px;margin-bottom:20px">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">';
  h += '<div style="display:flex;align-items:center;gap:8px"><i class="fas fa-gift" style="color:#A855F7;font-size:18px"></i><span style="font-size:16px;font-weight:800;color:#7E22CE">Reach out today</span></div>';
  h += '<button data-testid="crm-occasions-viewall" onclick="_crmView=\'occasions\';crmRenderPage(document.getElementById(\'content\'))" style="background:none;border:none;color:#A855F7;font-weight:700;font-size:12px;cursor:pointer">View all &rarr;</button></div>';
  h += '<div style="font-size:12px;color:#6B21A8;margin-bottom:10px">Customer birthdays &amp; anniversaries today and over the next 7 days — send a wish and start a conversation.</div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
  var rows = today.concat(up).slice(0, 6);
  rows.forEach(function(x){ h += crmOccasionRow(x); });
  h += '</tbody></table>';
  var extra = (today.length + up.length) - rows.length;
  if (extra > 0) h += '<div style="font-size:12px;color:#7E22CE;font-weight:700;margin-top:6px">+'+extra+' more</div>';
  h += '</div>';
  return h;
}

function crmWishingReportCard() {
  var today = (_crmOccasions && _crmOccasions.today) || [];
  if (!today.length) return '';
  var stores = {};
  today.forEach(function(x){
    var b = x.branch || '—';
    var s = stores[b] || (stores[b] = { total: 0, wished: 0, pending: 0, wishers: {} });
    s.total++;
    if (x.wished) { s.wished++; var w = x.wished_by_name || '—'; s.wishers[w] = (s.wishers[w] || 0) + 1; }
    else s.pending++;
  });
  var branches = Object.keys(stores).sort();
  var tot = today.length, totWished = today.filter(function(x){ return x.wished; }).length;
  var h = '<div class="card" style="margin-bottom:16px;border-left:4px solid #9D174D" data-testid="crm-wishing-report-card">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:10px">';
  h += '<div><h3 style="font-size:15px;color:#9D174D;margin-bottom:2px"><i class="fas fa-clipboard-check" style="margin-right:6px"></i>Daily Wishing Report — Today</h3><div style="font-size:12px;color:#888">Did we wish everyone today? Progress by store. Store directors also get this by email each evening.</div></div>';
  h += '<div style="text-align:right"><div style="font-size:18px;font-weight:800;color:#9D174D" data-testid="crm-wish-total">'+totWished+' / '+tot+'</div><div style="font-size:10px;color:#888;text-transform:uppercase">wished today</div></div>';
  h += '</div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#64748B;text-align:left"><th style="padding:6px 8px">Store</th><th style="padding:6px 8px">Progress</th><th style="padding:6px 8px;text-align:right">Wished</th><th style="padding:6px 8px;text-align:right">Pending</th><th style="padding:6px 8px">Wished by</th></tr></thead><tbody>';
  branches.forEach(function(b){
    var s = stores[b];
    var pct = s.total ? Math.round(s.wished / s.total * 100) : 0;
    var col = pct >= 90 ? '#16A34A' : (pct >= 50 ? '#D97706' : '#DC2626');
    var wishers = Object.keys(s.wishers).map(function(k){ return k + ' (' + s.wishers[k] + ')'; }).join(', ') || '—';
    h += '<tr data-testid="crm-wish-store-'+b+'" style="border-top:1px solid #F1F5F9">';
    h += '<td style="padding:6px 8px;font-weight:700">'+b+(s.pending === 0 ? ' <span style="color:#16A34A" title="All wished">✓</span>' : '')+'</td>';
    h += '<td style="padding:6px 8px"><div style="height:8px;width:110px;background:#F3F4F6;border-radius:6px;overflow:hidden;display:inline-block;vertical-align:middle"><div style="height:8px;width:'+pct+'%;background:'+col+'"></div></div> <span style="font-weight:700;color:'+col+';font-size:12px;margin-left:6px">'+pct+'%</span></td>';
    h += '<td style="padding:6px 8px;text-align:right;font-weight:700;color:#16A34A">'+s.wished+'</td>';
    h += '<td style="padding:6px 8px;text-align:right;font-weight:700;color:'+(s.pending ? '#DC2626' : '#16A34A')+'">'+s.pending+'</td>';
    h += '<td style="padding:6px 8px;color:#64748B;font-size:11px">'+wishers+'</td>';
    h += '</tr>';
  });
  h += '</tbody></table></div>';
  return h;
}

function crmOccasionsView() {
  var o = _crmOccasions;
  var today = (o && o.today) || [], up = (o && o.upcoming) || [];
  var wishedCount = (o && o.today_wished) || 0, pendingCount = (o && o.today_pending) || today.length;
  var _vipF = function(arr){ return _crmOccVipOnly ? arr.filter(function(x){ return (x.vip_tier || '').trim(); }) : arr; };
  var todayShown = _vipF(_crmOccNeedsOnly ? today.filter(function(x){ return !x.wished; }) : today);
  var upShown = _vipF(up);
  var h = '<div data-testid="crm-occasions-view">';
  h += crmNudgeBanner();
  h += '<div class="card" style="margin-bottom:16px"><div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">';
  h += '<div><h3 style="font-size:15px;color:#C04365;margin-bottom:4px"><i class="fas fa-gift" style="margin-right:6px;color:#A855F7"></i>Reach out today</h3><div style="font-size:12px;color:#888">Customer birthdays &amp; anniversaries — today and the next 7 days. Numbers stay hidden; tap Call or Wish to reach them. Calling/WhatsApp never marks the wish — tap the green <b>Mark</b> tick only after you\'ve actually wished them.</div></div>';
  h += '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">';
  h += '<span data-testid="crm-occ-wished-count" style="font-size:12px;color:#16A34A;font-weight:700">'+wishedCount+' wished</span><span style="color:#ccc">·</span><span data-testid="crm-occ-pending-count" style="font-size:12px;color:#DC2626;font-weight:700">'+pendingCount+' pending</span>';
  h += '<button data-testid="crm-occ-vip-toggle" onclick="_crmOccVipOnly=!_crmOccVipOnly;crmRenderPage(document.getElementById(\'content\'))" style="padding:6px 12px;font-size:12px;font-weight:700;border-radius:7px;border:1px solid '+(_crmOccVipOnly?'#B45309':'#ddd')+';background:'+(_crmOccVipOnly?'#FEF3C7':'#fff')+';color:'+(_crmOccVipOnly?'#B45309':'#555')+';cursor:pointer"><i class="fas fa-crown" style="margin-right:5px"></i>'+(_crmOccVipOnly?'Showing VIP/Elite':'VIP/Elite only')+'</button>';
  h += '<button data-testid="crm-occ-needs-toggle" onclick="_crmOccNeedsOnly=!_crmOccNeedsOnly;crmRenderPage(document.getElementById(\'content\'))" style="padding:6px 12px;font-size:12px;font-weight:700;border-radius:7px;border:1px solid '+(_crmOccNeedsOnly?'#DC2626':'#ddd')+';background:'+(_crmOccNeedsOnly?'#FEF2F2':'#fff')+';color:'+(_crmOccNeedsOnly?'#DC2626':'#555')+';cursor:pointer">'+(_crmOccNeedsOnly?'Showing needs-greeting':'Needs greeting only')+'</button>';
  h += '<button data-testid="crm-bulk-wish-btn" onclick="crmShowBulkWish()" style="padding:6px 14px;font-size:12px;font-weight:700;border-radius:7px;border:none;background:#25D366;color:#fff;cursor:pointer"><i class="fab fa-whatsapp" style="margin-right:5px"></i>Bulk Wish</button>';
  h += '</div></div></div>';
  h += crmWishingReportCard();
  h += crmWisherLbCard();
  h += crmMissedCard();
  h += '<div class="card" style="margin-bottom:16px"><h4 style="font-size:13px;text-transform:uppercase;color:#DC2626;margin-bottom:8px">Today ('+todayShown.length+(_crmOccNeedsOnly?' pending':'')+(_crmOccVipOnly?' VIP/Elite':'')+')</h4>';
  if (todayShown.length === 0) h += '<p style="color:#999;font-size:13px">'+(_crmOccVipOnly && (today.length) ? 'No VIP/Elite customers to wish today.' : (_crmOccNeedsOnly && today.length ? 'All done — everyone today has been wished! 🎉' : 'No birthdays or anniversaries today.'))+'</p>';
  else { h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>'; todayShown.forEach(function(x){ h += crmOccasionRow(x); }); h += '</tbody></table>'; }
  h += '</div>';
  h += '<div class="card"><h4 style="font-size:13px;text-transform:uppercase;color:#B45309;margin-bottom:8px">Next 7 days ('+upShown.length+(_crmOccVipOnly?' VIP/Elite':'')+')</h4>';
  if (upShown.length === 0) h += '<p style="color:#999;font-size:13px">'+(_crmOccVipOnly && up.length ? 'No VIP/Elite customers coming up in the next 7 days.' : 'Nothing coming up in the next 7 days.')+'</p>';
  else { h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>'; upShown.forEach(function(x){ h += crmOccasionRow(x); }); h += '</tbody></table>'; }
  h += '</div></div>';
  return h;
}

// pt.151 — Wisher Nudge banner: afternoon reminder for still-unwished VIP/Elite.
function crmNudgeBanner() {
  var n = _crmNudge;
  if (!n || !(n.total > 0) || !(n.nudge_active || n.escalation_active)) return '';
  var names = (n.items || []).slice(0, 6).map(function(x){ return x.name; }).join(', ');
  var more = (n.items || []).length > 6 ? ' +' + ((n.items || []).length - 6) + ' more' : '';
  // pt.153 — 6 PM escalation switches the banner to the stronger red variant.
  if (n.escalation_active) {
    var he = '<div class="card" data-testid="crm-wisher-escalation" style="margin-bottom:16px;background:#FEF2F2;border:1px solid #FCA5A5;border-left:4px solid #DC2626">';
    he += '<div style="display:flex;align-items:center;gap:8px;color:#B91C1C;font-weight:800;font-size:13px;margin-bottom:4px"><i class="fas fa-triangle-exclamation"></i>Escalation — ' + n.total + ' VIP/Elite still unwished at 6 PM</div>';
    he += '<div style="font-size:12px;color:#991B1B">Store directors have been alerted. Please ensure they are wished before end of day: ' + names + more + '</div></div>';
    return he;
  }
  var h = '<div class="card" data-testid="crm-wisher-nudge" style="margin-bottom:16px;background:#FFFBEB;border:1px solid #FDE68A;border-left:4px solid #F59E0B">';
  h += '<div style="display:flex;align-items:center;gap:8px;color:#B45309;font-weight:800;font-size:13px;margin-bottom:4px"><i class="fas fa-bell"></i>Wisher nudge — ' + n.total + ' VIP/Elite still to wish today</div>';
  h += '<div style="font-size:12px;color:#92400E">Please reach out before end of day: ' + names + more + '</div></div>';
  return h;
}

// pt.149 — Wisher Leaderboard: rank staff this month by on-time wishes (gamify).
function crmWisherLbCard() {
  var lb = _crmWisherLb;
  if (!lb || !(lb.wishers && lb.wishers.length)) return '';
  var h = '<div class="card" data-testid="crm-wisher-lb-card" style="margin-bottom:16px;border-left:4px solid #A855F7">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px">';
  h += '<h4 style="font-size:13px;text-transform:uppercase;color:#7E22CE;margin:0"><i class="fas fa-trophy" style="margin-right:6px;color:#D4AF37"></i>Wisher Leaderboard · '+crmMonthLabel(lb.month)+'</h4>';
  h += '<span style="font-size:11px;color:#94A3B8">'+((lb.totals&&lb.totals.on_time)||0)+' on-time of '+((lb.totals&&lb.totals.wished)||0)+' wishes</span></div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
  lb.wishers.forEach(function(r){
    var medal = r.rank===1?'🥇':(r.rank===2?'🥈':(r.rank===3?'🥉':'#'+r.rank));
    h += '<tr data-testid="crm-wisher-row-'+(r.by||r.rank)+'" style="border-top:1px solid #F1E8EC">';
    h += '<td style="padding:6px 8px;width:34px;font-weight:800;color:#7E22CE;font-size:15px">'+medal+'</td>';
    h += '<td style="padding:6px 8px;font-weight:700;color:#1A1A2E">'+(r.by_name||'—')+((r.branches&&r.branches.length)?'<div style="font-size:11px;color:#94A3B8">'+r.branches.join(', ')+'</div>':'')+'</td>';
    h += '<td style="padding:6px 8px;text-align:right"><span style="background:#F3E8FF;color:#7E22CE;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:800">'+r.on_time+' on-time</span>'+(r.late>0?' <span style="color:#C2410C;font-size:11px;font-weight:700">'+r.late+' late</span>':'')+'<div style="font-size:11px;color:#64748B">'+r.total+' total · '+r.on_time_pct+'%</div></td>';
    h += '</tr>';
  });
  h += '</tbody></table></div>';
  return h;
}

// pt.149 — Missed-Wish Catch-Up: last 3 days' birthdays/anniversaries no one
// wished. Same Wish/Call actions so the team can greet belatedly.
function crmMissedCard() {
  var m = (_crmMissed && _crmMissed.missed) || [];
  var shown = _crmOccVipOnly ? m.filter(function(x){ return (x.vip_tier || '').trim(); }) : m;
  if (!shown.length) return '';
  var h = '<div class="card" data-testid="crm-missed-card" style="margin-bottom:16px;border-left:4px solid #F59E0B">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px">';
  h += '<h4 style="font-size:13px;text-transform:uppercase;color:#B45309;margin:0"><i class="fas fa-clock-rotate-left" style="margin-right:6px"></i>Missed — wish belatedly ('+shown.length+')</h4>';
  h += '<span style="font-size:11px;color:#94A3B8">Birthdays/anniversaries in the last few days no one wished yet</span></div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
  shown.forEach(function(x){ h += crmOccasionRow(x); });
  h += '</tbody></table></div>';
  return h;
}
function crmBulkPending() {
  var today = (_crmOccasions && _crmOccasions.today) || [];
  return today.filter(function(x){ return !x.wished && x.phone && (!_crmBulkStore || (x.branch || '') === _crmBulkStore); });
}
function crmShowBulkWish() {
  _crmBulkStore = ''; _crmBulkIdx = 0;
  var h = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  h += '<div style="background:#fff;border-radius:14px;width:460px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:26px" data-testid="crm-bulk-wish-modal">';
  h += '<h3 style="margin-bottom:4px;color:#128C7E"><i class="fab fa-whatsapp" style="margin-right:6px"></i>Bulk Wish — Today</h3>';
  h += '<div style="font-size:12px;color:#888;margin-bottom:14px">Pick a store (or all), then send every pending greeting from Nishka\'s WhatsApp in one click — each customer is marked wished as it goes out.</div>';
  var stores = {};
  ((_crmOccasions && _crmOccasions.today) || []).forEach(function(x){ if (!x.wished && x.phone) stores[x.branch || '—'] = (stores[x.branch || '—'] || 0) + 1; });
  h += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Store</label>';
  h += '<select id="crm-bulk-store" data-testid="crm-bulk-store" onchange="crmBulkStoreChange()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;margin-bottom:14px"><option value="">All stores</option>';
  Object.keys(stores).sort().forEach(function(s){ h += '<option value="'+s+'">'+s+' ('+stores[s]+' pending)</option>'; });
  h += '</select>';
  h += '<div id="crm-bulk-body"></div>';
  h += '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px"><button class="btn btn-outline" onclick="crmCloseModal()">Close</button></div>';
  h += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
  crmBulkRender();
}
function crmBulkStoreChange() {
  _crmBulkStore = document.getElementById('crm-bulk-store').value;
  _crmBulkIdx = 0;
  crmBulkRender();
}
function crmBulkRender() {
  var el = document.getElementById('crm-bulk-body'); if (!el) return;
  var q = crmBulkPending();
  if (q.length === 0) { el.innerHTML = '<div data-testid="crm-bulk-done" style="text-align:center;padding:24px;color:#16A34A;font-weight:700"><i class="fas fa-circle-check" style="font-size:26px;display:block;margin-bottom:8px"></i>All caught up — no pending greetings'+(_crmBulkStore?' for '+_crmBulkStore:'')+'.</div>'; return; }
  if (_crmBulkIdx >= q.length) _crmBulkIdx = 0;
  // pt.490 — one click sends every pending wish from Nishka's WhatsApp (approved birthday / anniversary messages, VIP version for VIP & Elite)
  var h = '<div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:10px;padding:14px;margin-bottom:12px">';
  h += '<div style="font-size:13px;color:#15803D;font-weight:800;margin-bottom:6px" data-testid="crm-bulk-progress">'+q.length+' customer'+(q.length===1?'':'s')+' to wish today'+(_crmBulkStore?' at '+_crmBulkStore:'')+'</div>';
  h += '<div style="font-size:12px;color:#334155;line-height:1.6">'+q.slice(0,8).map(function(x){ return '· '+(x.name||'-')+' <span style="color:#94A3B8">('+(x.occasion_type==='birthday'?'Birthday':'Anniversary')+(x.is_priority_wish?' · VIP':'')+(x.branch?' · '+x.branch:'')+')</span>'; }).join('<br>')+(q.length>8?'<br>+'+(q.length-8)+' more':'')+'</div>';
  h += '</div>';
  h += '<button data-testid="crm-bulk-send-all" onclick="crmBulkSendAll(this)" style="width:100%;padding:11px;border:none;border-radius:8px;background:#25D366;color:#fff;font-weight:800;font-size:13px;cursor:pointer"><i class="fab fa-whatsapp" style="margin-right:6px"></i>Send all '+q.length+' wishes from Nishka\'s WhatsApp</button>';
  h += '<div style="text-align:center;margin-top:8px"><a href="#" data-testid="crm-bulk-send" onclick="crmBulkSend();return false" style="font-size:11px;color:#64748B">or open my own WhatsApp one by one</a></div>';
  el.innerHTML = h;
}
async function crmBulkSendAll(btn) {
  var post = function (b) { return fetch(API + '/crm/whatsapp/bulk-wish', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); };
  try {
    var res = await post({ branch: _crmBulkStore || '', dry_run: true }); var d = await res.json().catch(function () { return {}; });
    if (!res.ok) { alert((d.detail && (d.detail.message || d.detail)) || 'Could not check the list'); return; }
    if (!d.pending) { alert('Nobody left to wish today.'); return; }
    if (!d.ready) { alert('The birthday / anniversary messages are still waiting for Meta approval (usually minutes to a day). Use "open my own WhatsApp one by one" for now.'); return; }
    if (!confirm('Send ' + d.ready + ' wish' + (d.ready === 1 ? '' : 'es') + ' from Nishka\'s WhatsApp now?' + (d.pending > d.ready ? '\n' + (d.pending - d.ready) + ' wait for Meta approval of their message and stay pending.' : ''))) return;
    res = await post({ branch: _crmBulkStore || '', dry_run: false }); d = await res.json().catch(function () { return {}; });
    if (!res.ok) { alert((d.detail && (d.detail.message || d.detail)) || 'Wishes were not sent'); return; }
    if (btn) btn.disabled = true;
    var started = Date.now();
    var poll = async function () {
      var j = await (await fetch(API + '/crm/whatsapp/jobs/' + d.job_id)).json().catch(function () { return {}; });
      if (btn) btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> ' + ((j.sent || 0) + (j.failed || 0)) + ' / ' + (j.total || d.queued);
      if (j.status === 'done' || j.status === 'interrupted' || Date.now() - started > 15 * 60000) {
        var errs = Object.keys(j.errors || {}).map(function (k) { return '· ' + k + ' (' + j.errors[k] + ')'; }).join('\n');
        alert('Wishes: ' + (j.sent || 0) + ' sent' + (j.failed ? ', ' + j.failed + ' not sent\n' + errs : '') + '.' + (j.status !== 'done' ? '\nStopped before the end — open Bulk Wish again to send the rest.' : ''));
        await _crmLoadExtras(); crmCloseModal(); crmRenderPage(document.getElementById('content')); return;
      }
      setTimeout(poll, 3000);
    };
    poll();
  } catch (e) { alert('Could not reach the server — try again.'); }
}
function crmBulkSkip() { _crmBulkIdx += 1; crmBulkRender(); }
async function crmBulkSend() {
  var q = crmBulkPending();
  if (!q.length) { crmBulkRender(); return; }
  var x = q[_crmBulkIdx] || q[0];
  var wa = crmWaLink(x.phone, x.wish_message);
  if (wa) window.open(wa, '_blank');
  // pt.148 — Gate: only mark wished after the user confirms it was actually sent
  // (matches the single-wish "Did you send it?" pattern to keep the report accurate).
  setTimeout(async function(){
    if (confirm('Did you send the wish to ' + (x.name || 'this customer') + ' on WhatsApp?\n\nTap OK to mark them as wished and move to the next. Tap Cancel to keep them pending.')) {
      await crmSetWishedQuiet(x.contact_id, x.occasion_type, 'whatsapp');
    } else {
      _crmBulkIdx += 1; // keep pending but advance so the queue doesn't stall
    }
    crmBulkRender();
  }, 500);
}
async function crmSetWishedQuiet(contactId, otype, channel) {
  try {
    var res = await fetch(API + '/crm/occasions/wish', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ contact_id: contactId, occasion_type: otype, employee_id: _crmEid(), wished: true, channel: channel }) });
    var d = await res.json();
    (_crmOccasions.today || []).forEach(function(it){ if (it.contact_id === contactId && it.occasion_type === otype) { it.wished = true; it.wished_by_name = d.by_name || ''; } });
    _crmOccasions.today_wished = (_crmOccasions.today || []).filter(function(i){ return i.wished; }).length;
    _crmOccasions.today_pending = (_crmOccasions.today || []).filter(function(i){ return !i.wished; }).length;
  } catch (e) {}
}

// ==================== CUSTOMER IMPORT (branch-wise, dedup by phone / ID) ====================
// ───────── pt.417 — Gender sheet (Name + Gender backfill) ─────────
function crmShowGenderModal() {
  var h = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  h += '<div style="background:#fff;border-radius:14px;width:520px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:26px" data-testid="crm-gender-modal">';
  h += '<h3 style="margin-bottom:6px;color:#BE185D">Gender sheet</h3>';
  h += '<div style="font-size:12px;color:#64748b;margin-bottom:12px">Upload a simple sheet with <b>Name</b> + <b>Gender</b> (Male / Female). Only the gender is written on the matching customers — nothing else changes — so birthday &amp; anniversary wishes start with <b>Mr</b> / <b>Ms</b>. Optional columns: <b>Contact</b> (picks the exact customer) and <b>Branch</b>. <a href="' + API + '/crm/import/gender-template" data-testid="crm-gender-template" download style="color:#BE185D;font-weight:700">Download the template</a></div>';
  h += '<input type="file" id="crm-gender-file" data-testid="crm-gender-file" accept=".xlsx,.csv" onchange="document.getElementById(\'crm-gender-result\').innerHTML=\'\';var b=document.querySelector(\'[data-testid=crm-gender-apply]\');if(b)b.style.display=\'none\'" style="width:100%;font-size:13px;margin-bottom:12px">';
  h += '<label style="display:flex;gap:8px;align-items:flex-start;font-size:12px;color:#334155;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:8px 10px;margin-bottom:12px;cursor:pointer"><input type="checkbox" id="crm-gender-shared" data-testid="crm-gender-shared" checked style="margin-top:2px"><span><b>Apply to every customer with the same name</b> (when the row has no Contact). Untick to list shared names for review instead.</span></label>';
  h += '<div id="crm-gender-result" style="font-size:12px;margin-bottom:12px"></div>';
  h += '<div style="display:flex;justify-content:flex-end;gap:8px;align-items:center"><span style="font-size:11px;color:#64748b;margin-right:auto">Step 1: preview — nothing is saved until you confirm</span>';
  h += '<button class="btn btn-outline" onclick="crmCloseModal()">Close</button><button class="btn btn-outline" data-testid="crm-gender-preview" onclick="crmDoGenderImport(true)">Preview</button><button class="btn btn-primary" data-testid="crm-gender-apply" onclick="crmDoGenderImport(false)" style="display:none;background:#BE185D;border-color:#BE185D">Apply</button></div></div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
}
async function crmDoGenderImport(dryRun) {
  var f = document.getElementById('crm-gender-file'), res = document.getElementById('crm-gender-result');
  if (!f.files.length) { res.innerHTML = '<span style="color:#DC2626">Choose the sheet first.</span>'; return; }
  var fd = new FormData(); fd.append('file', f.files[0]);
  res.innerHTML = '<span style="color:#888">' + (dryRun ? 'Matching names…' : 'Writing genders…') + '</span>';
  try {
    var r = await fetch(API + '/crm/import/gender?employee_id=' + encodeURIComponent(_crmEid()) + '&dry_run=' + (dryRun ? 'true' : 'false') + '&apply_shared=' + (document.getElementById('crm-gender-shared').checked ? 'true' : 'false'), { method: 'POST', body: fd });
    var d = await r.json();
    if (!r.ok) { res.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Upload failed') + '</span>'; return; }
    var tile = function (n, l, c) { return '<div style="flex:1;min-width:90px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:8px;text-align:center"><div style="font-size:18px;font-weight:800;color:' + c + '">' + n + '</div><div style="font-size:10.5px;color:#64748b">' + l + '</div></div>'; };
    var h = '<div data-testid="crm-gender-summary" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">' + tile(d.rows, 'rows', '#334155') + tile(d.updated, dryRun ? 'will update' : 'updated', '#047857') + tile(d.unchanged, 'already set', '#64748b') + tile(d.not_found, 'not found', '#B45309') + tile(d.ambiguous.length, 'shared names', '#7C3AED') + tile(d.invalid, 'invalid', '#B42318') + '</div>';
    if (d.ambiguous.length) h += '<div data-testid="crm-gender-ambiguous" style="background:#F5F3FF;border:1px solid #DDD6FE;border-radius:8px;padding:8px 10px;margin-bottom:8px;max-height:140px;overflow:auto"><b>Shared names not applied</b> (tick the box above to apply to all): ' + d.ambiguous.slice(0, 40).map(function (a) { return a.name + ' → ' + a.gender + ' (' + a.count + ' customers: ' + a.stores.join(', ') + ')'; }).join('; ') + '</div>';
    h += '<div style="max-height:200px;overflow:auto;border:1px solid #E2E8F0;border-radius:8px"><table style="width:100%;border-collapse:collapse;font-size:11.5px"><thead><tr style="background:#F8FAFC;color:#64748b"><th style="text-align:left;padding:5px 8px">Name</th><th style="text-align:left;padding:5px 8px">Gender</th><th style="text-align:left;padding:5px 8px">Result</th></tr></thead><tbody>' + (d.report || []).slice(0, 200).map(function (x) { return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px 8px">' + (x.name || '') + '</td><td style="padding:4px 8px">' + (x.gender || '') + '</td><td style="padding:4px 8px;color:' + (/updated/.test(x.status) ? '#047857' : /not found|invalid/.test(x.status) ? '#B42318' : '#64748b') + '">' + x.status + (x.stores && x.stores.length ? ' · ' + x.stores.join(', ') : '') + '</td></tr>'; }).join('') + '</tbody></table></div>';
    if (!dryRun) h += '<div data-testid="crm-gender-done" style="margin-top:8px;color:#047857;font-weight:700">Done — ' + d.updated + ' customer(s) now have a gender.</div>';
    res.innerHTML = h;
    var b = document.querySelector('[data-testid=crm-gender-apply]'); if (b) b.style.display = (dryRun && d.updated) ? '' : 'none';
    if (!dryRun) crmLoadCountries();
  } catch (e) { res.innerHTML = '<span style="color:#DC2626">' + e.message + '</span>'; }
}

function crmShowImportModal() {
  var now = new Date();
  var monthDefault = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0');
  var h = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  h += '<div style="background:#fff;border-radius:14px;width:460px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="crm-import-modal">';
  h += '<h3 style="margin-bottom:6px;color:#C04365">Import Customers</h3>';
  h += '<div style="font-size:12px;color:#888;margin-bottom:12px" data-testid="crm-import-merge-note">Upload customer Excel/CSV files as often as you like — one store at a time, or <b>one combined file for all stores</b> (it is segregated by the file\'s <b>Branch / Store</b> column). <b>Every upload is MERGED</b>: new customer names are added with their date of birth; repeat customers (same phone, Identity / National ID, or the same name + DOB) are kept and only refreshed where the file has newer details. Nothing is removed. Phones are auto-cleaned: 971… → <b>+971…</b>, 05x… → +9715x…, and 10-digit Indian mobiles → <b>+91…</b>. Their bills are linked from the sales uploads automatically (Sync purchases).</div>';
  h += crmImportModalHistoryHtml();
  h += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Store / Branch *</label>';
  h += '<select id="crm-import-branch" data-testid="crm-import-branch" onchange="crmImportBranchChanged()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">— Select a store —</option>';
  if (!(_crmMyScope && _crmMyScope.scope === 'branch')) h += '<option value="__FILE__" data-testid="crm-import-branch-file">All stores — use the Branch / Store column in the file</option>';
  _crmBranches.filter(function(b){ return b.is_active !== false; }).forEach(function(b){ h += '<option value="'+b.branch_id+'">'+b.name+'</option>'; });
  h += '</select><div id="crm-import-branch-hint" data-testid="crm-import-branch-hint" style="display:none;font-size:11px;color:#0C4A6E;background:#F0F9FF;border:1px solid #BAE6FD;border-radius:8px;padding:6px 10px;margin-top:6px">Each row goes to the store named in its <b>Branch</b> / <b>Store</b> column (e.g. KARAMA, BARSHA, HAMDAN, MUSAFFAH, SAFARI MALL, MEENA BAZAR). Rows with a blank or unknown store are skipped and listed in the report.</div></div>';
  h += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Source month</label>';
  h += '<input type="month" id="crm-import-month" data-testid="crm-import-month" onchange="crmImportResetPreview()" value="'+monthDefault+'" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  h += '<div style="margin-bottom:16px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">File (.xlsx or .csv) *</label>';
  h += '<input type="file" id="crm-import-file" data-testid="crm-import-file" onchange="crmImportResetPreview()" oninput="crmImportResetPreview()" accept=".xlsx,.xls,.csv" style="width:100%;font-size:13px"><div style="margin-top:6px;font-size:12px"><a href="'+API+'/crm/import/template" data-testid="crm-import-template" download style="color:#7C3AED;font-weight:700"><i class="fas fa-file-excel" style="margin-right:4px"></i>Download the Excel template</a> <span style="color:#888">— exact columns (Name, Contact, Email, DOB, Gender, Nationality, IDs, Address, City, Country, Special Day, Branch) with sample rows</span></div></div>';
  h += '<label style="display:flex;align-items:flex-start;gap:8px;font-size:12px;color:#991B1B;background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;padding:8px 10px;margin-bottom:14px;cursor:pointer"><input type="checkbox" id="crm-import-replace" data-testid="crm-import-replace" onchange="crmImportResetPreview()" style="margin-top:2px"><span><b>Replace this store\'s entire customer list</b> — wipes the selected store\'s existing customers first (only for a corrected master file). Leave OFF for normal uploads.</span></label>';
  h += '<div id="crm-import-result" style="font-size:12px;margin-bottom:12px"></div>';
  h += '<div style="display:flex;justify-content:flex-end;gap:8px;align-items:center">';
  h += '<span data-testid="crm-import-step-hint" style="font-size:11px;color:#64748b;margin-right:auto"><i class="fas fa-eye" style="margin-right:4px"></i>Step 1: preview — nothing is saved until you confirm</span>';
  h += '<button class="btn btn-outline" data-testid="crm-import-close" onclick="crmCloseModal()">Close</button>';
  h += '<button class="btn btn-primary" data-testid="crm-import-submit" onclick="crmDoImportContacts(true)">Preview changes</button>';
  h += '</div></div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
  _crmImportPreview = null;
}

// pt.394 — two-step import: a dry run shows new / refreshed / unchanged first; only "Confirm import" writes.
var _crmImportPreview = null;
function crmImportResetPreview() {
  _crmImportPreview = null;
  var btn = document.querySelector('[data-testid="crm-import-submit"]');
  if (btn) { btn.textContent = 'Preview changes'; btn.disabled = false; btn.classList.add('btn-primary'); btn.classList.remove('btn-outline'); btn.onclick = function(){ crmDoImportContacts(true); }; }
  var hint = document.querySelector('[data-testid="crm-import-step-hint"]');
  if (hint) hint.innerHTML = '<i class="fas fa-eye" style="margin-right:4px"></i>Step 1: preview — nothing is saved until you confirm';
  var resEl = document.getElementById('crm-import-result'); if (resEl) resEl.innerHTML = '';
}
function _crmImportTile(testid, label, value, color, bg) {
  return '<div data-testid="' + testid + '" style="flex:1;min-width:90px;background:' + bg + ';border-radius:10px;padding:10px 12px;text-align:center"><div style="font-size:22px;font-weight:800;color:' + color + ';line-height:1">' + (value || 0) + '</div><div style="font-size:10.5px;font-weight:700;color:' + color + ';text-transform:uppercase;letter-spacing:.04em;margin-top:4px">' + label + '</div></div>';
}
var _CRM_FIELD_LABELS = {email:'Email', dob:'DOB', special_day:'Special day', identity_no:'Identity No.', national_id:'National ID', trade_no:'Trade No.', nominee:'Nominee', address:'Address', city:'City', state:'State', country:'Country', nationality:'Nationality', customer_type:'Customer type', category:'Customer type', first_name:'First name', last_name:'Last name', branch:'Store'};
function crmImportPreviewHtml(d) {
  var dupInFile = Math.max(0, (d.existing || 0) - (d.updated || 0) - (d.unchanged || 0));
  var h = '<div data-testid="crm-import-preview" style="border:1px solid #E2E8F0;border-radius:12px;padding:12px;background:#F8FAFC">';
  h += '<div style="font-weight:800;color:#1A1A2E;margin-bottom:8px"><i class="fas fa-eye" style="color:#4361EE;margin-right:6px"></i>Preview — nothing has been saved yet <span style="font-weight:500;color:#64748b">(' + (d.total_rows || 0) + ' rows in file)</span></div>';
  h += '<div style="display:flex;gap:8px;margin-bottom:10px">' + _crmImportTile('crm-import-preview-new', 'New', d.created, '#047857', '#ECFDF5') + _crmImportTile('crm-import-preview-updated', 'Refreshed', d.updated, '#1D4ED8', '#EFF6FF') + _crmImportTile('crm-import-preview-unchanged', 'Unchanged', d.unchanged, '#475569', '#F1F5F9') + '</div>';
  var notes = [];
  if (dupInFile) notes.push(dupInFile + ' duplicate' + (dupInFile === 1 ? '' : 's') + ' within the file (skipped)');
  if (d.invalid) notes.push(d.invalid + ' row' + (d.invalid === 1 ? '' : 's') + ' without a name (skipped)');
  if (d.unknown_store) notes.push('<span data-testid="crm-import-preview-unknown-store" style="color:#B42318;font-weight:700">' + d.unknown_store + ' row' + (d.unknown_store === 1 ? '' : 's') + ' with a blank / unknown store (skipped' + (d.unknown_stores ? ': ' + Object.keys(d.unknown_stores).map(function(k){ return '"' + k + '"'; }).join(', ') : '') + ')</span>');
  if (d.phone_missing) notes.push(d.phone_missing + ' new customer' + (d.phone_missing === 1 ? '' : 's') + ' without a valid phone');
  if (notes.length) h += '<div data-testid="crm-import-preview-notes" style="color:#64748b;margin-bottom:6px">' + notes.join(' · ') + '</div>';
  if (d.mode === 'replace') h += '<div data-testid="crm-import-preview-replace-warn" style="color:#991B1B;background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;padding:6px 10px;margin-bottom:6px;font-weight:700"><i class="fas fa-triangle-exclamation" style="margin-right:5px"></i>REPLACE mode: ' + (d.replaced || 0) + ' existing customer' + (d.replaced === 1 ? '' : 's') + ' of this store will be REMOVED and the file loaded as the new list.</div>';
  else h += '<div style="color:#047857;margin-bottom:6px"><i class="fas fa-shield-halved" style="margin-right:5px"></i>Merge mode — no existing customer will be removed.</div>';
  var fc = Object.keys(d.field_changes || {}).sort(function(a,b){ return d.field_changes[b] - d.field_changes[a]; });
  if (fc.length) h += '<div data-testid="crm-import-preview-fields" style="margin-bottom:6px"><span style="color:#64748b">Details that will be refreshed:</span> ' + fc.map(function(k){ return '<span style="display:inline-block;background:#EFF6FF;color:#1D4ED8;border-radius:999px;padding:1px 8px;margin:1px 2px;font-size:11px;font-weight:700">' + (_CRM_FIELD_LABELS[k] || k) + ' ×' + d.field_changes[k] + '</span>'; }).join('') + '</div>';
  var sample = function(label, arr, testid) { if (!arr || !arr.length) return ''; return '<div data-testid="' + testid + '" style="color:#475569;margin-bottom:3px"><b>' + label + ':</b> ' + arr.slice(0, 8).join(', ') + (arr.length > 8 ? ' … +' + (arr.length - 8) + ' more' : '') + '</div>'; };
  h += sample('New', d.new_sample, 'crm-import-preview-new-sample') + sample('Refreshed', d.updated_sample, 'crm-import-preview-updated-sample');
  h += crmImportByBranchHtml(d);
  if (!d.created && !d.updated) h += '<div data-testid="crm-import-preview-nochange" style="color:#B45309;font-weight:700;margin-top:4px">This file would change nothing — every customer is already up to date.</div>';
  h += '</div>';
  return h;
}

// pt.413 — per-store breakdown (all-stores files are segregated by their Branch / Store column)
function crmImportByBranchHtml(d) {
  var bb = d.by_branch || {}; var keys = Object.keys(bb);
  if (!keys.length || (keys.length === 1 && !d.branch_from_file)) return '';
  keys.sort(function(a, b){ return (bb[b].new + bb[b].updated) - (bb[a].new + bb[a].updated); });
  var rows = keys.map(function(k){ var t = bb[k]; var unknown = (k === '—' || k === '' || k === '(no store)'); return '<tr data-testid="crm-import-branch-row-' + (unknown ? 'unknown' : k) + '"' + (unknown ? ' style="color:#B42318"' : '') + '><td style="padding:3px 6px;font-weight:700">' + (unknown ? 'Unknown / blank store' + (d.unknown_stores ? ' <span style="font-weight:500">(' + Object.keys(d.unknown_stores).join(', ') + ')</span>' : '') : _crmBranchName(k)) + '</td><td style="padding:3px 6px;text-align:right;color:#047857;font-weight:700">' + (t.new || 0) + '</td><td style="padding:3px 6px;text-align:right;color:#1D4ED8">' + (t.updated || 0) + '</td><td style="padding:3px 6px;text-align:right;color:#64748b">' + (t.unchanged || 0) + '</td><td style="padding:3px 6px;text-align:right;color:#B45309">' + (t.skipped || 0) + '</td></tr>'; }).join('');
  return '<div data-testid="crm-import-by-branch" style="margin-top:8px;font-size:11.5px;background:#fff;border:1px solid #E2E8F0;border-radius:8px;padding:8px 10px"><div style="font-weight:700;color:#475569;margin-bottom:4px"><i class="fas fa-store" style="margin-right:5px"></i>Per store' + (d.branch_from_file ? ' <span style="font-weight:500;color:#64748b">(from the file\'s Branch / Store column)</span>' : '') + '</div><table style="width:100%;border-collapse:collapse"><thead><tr style="color:#64748b"><th style="text-align:left;padding:3px 6px">Store</th><th style="text-align:right;padding:3px 6px">New</th><th style="text-align:right;padding:3px 6px">Refreshed</th><th style="text-align:right;padding:3px 6px">Up to date</th><th style="text-align:right;padding:3px 6px">Skipped</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
}

function crmImportBranchChanged() {
  var sel = document.getElementById('crm-import-branch');
  var fromFile = sel && sel.value === '__FILE__';
  var hint = document.getElementById('crm-import-branch-hint'); if (hint) hint.style.display = fromFile ? 'block' : 'none';
  var rep = document.getElementById('crm-import-replace'); if (rep) { if (fromFile) rep.checked = false; rep.disabled = fromFile; }
  crmImportResetPreview();
}

// ───────── pt.415 — Merge review: "possible same customer" (same name, different phone) ─────────
var _crmMergeGroups = [];
async function crmShowMergeReview() {
  var old = document.getElementById('crm-merge-modal'); if (old) old.remove();
  var h = '<div id="crm-merge-modal" data-testid="crm-merge-modal" style="position:fixed;inset:0;background:rgba(15,23,42,.45);display:flex;align-items:center;justify-content:center;z-index:9999"><div style="background:#fff;border-radius:14px;padding:18px;width:900px;max-width:96vw;max-height:92vh;overflow:auto">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px"><h3 style="margin:0">Merge review — possible same customer</h3><button class="btn btn-outline" onclick="document.getElementById(\'crm-merge-modal\').remove()" style="padding:5px 10px">Close</button></div>';
  h += '<div style="font-size:12px;color:#64748b;margin:6px 0 12px">Same name entered more than once with a different phone / record. <b>Merge</b> keeps the suggested record (highest value), fills its blanks from the others, adds up purchases and keeps the old numbers as previous phones. <b>Keep both</b> marks them as different people so the pair stops appearing.</div>';
  h += '<div style="display:flex;gap:8px;align-items:center;margin-bottom:10px"><select id="crm-merge-branch" data-testid="crm-merge-branch" onchange="crmLoadMergeGroups()" style="padding:6px 10px;border:1px solid #ddd;border-radius:6px;font-size:12.5px"><option value="">All stores</option>' + _crmBranches.map(function(b){ return '<option value="'+b.branch_id+'">'+b.name+'</option>'; }).join('') + '</select><span id="crm-merge-count" data-testid="crm-merge-count" style="font-size:12px;color:#64748b"></span></div>';
  h += '<div id="crm-merge-list" data-testid="crm-merge-list"><p style="color:#888">Looking for repeated names…</p></div></div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
  await crmLoadMergeGroups();
}
async function crmLoadMergeGroups() {
  var br = (document.getElementById('crm-merge-branch') || {}).value || '';
  var el = document.getElementById('crm-merge-list'); if (!el) return;
  try { var r = await fetch(API+'/crm/duplicates?employee_id='+encodeURIComponent(_crmEid())+(br ? '&branch='+encodeURIComponent(br) : '')); var d = await r.json(); if (!r.ok) throw new Error(d.detail || r.status); _crmMergeGroups = d.groups || []; var c = document.getElementById('crm-merge-count'); if (c) c.textContent = d.total_groups + ' possible duplicate' + (d.total_groups === 1 ? '' : 's'); }
  catch(e) { el.innerHTML = '<div style="color:#B42318">'+e.message+'</div>'; return; }
  if (!_crmMergeGroups.length) { el.innerHTML = '<div data-testid="crm-merge-empty" style="padding:18px;background:#F0FDF4;border:1px solid #BBF7D0;border-radius:10px;color:#166534;font-size:13px">No repeated names found — the directory is clean.</div>'; return; }
  el.innerHTML = _crmMergeGroups.map(crmMergeGroupHtml).join('');
}
function crmMergeGroupHtml(g, gi) {
  var h = '<div data-testid="crm-merge-group-'+gi+'" style="border:1px solid #E2E8F0;border-radius:10px;padding:10px 12px;margin-bottom:10px;background:'+(g.same_dob ? '#FFFBEB' : '#fff')+'">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><div><b style="font-size:13.5px">'+g.name+'</b> <span style="font-size:11px;color:#64748b">· '+g.contacts.length+' records'+(g.same_dob ? ' · <b style="color:#B45309">same DOB</b>' : '')+(g.different_phones ? ' · different phones' : '')+'</span></div>';
  h += '<div style="display:flex;gap:6px"><button class="btn btn-primary" data-testid="crm-merge-btn-'+gi+'" onclick="crmMergeGroup('+gi+')" style="padding:5px 12px;font-size:12px;background:#B45309;border-color:#B45309">Merge into ★</button><button class="btn btn-outline" data-testid="crm-keep-btn-'+gi+'" onclick="crmKeepBoth('+gi+')" style="padding:5px 12px;font-size:12px">Keep both</button></div></div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:8px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:4px">Keep</th><th style="text-align:left;padding:4px">Phone</th><th style="text-align:left;padding:4px">Store</th><th style="text-align:left;padding:4px">DOB</th><th style="text-align:left;padding:4px">Email</th><th style="text-align:right;padding:4px">Purchases</th><th style="text-align:right;padding:4px">Value</th></tr></thead><tbody>';
  g.contacts.forEach(function(c){ h += '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px"><label style="display:flex;gap:4px;align-items:center;cursor:pointer"><input type="radio" name="crm-keep-'+gi+'" value="'+c.contact_id+'" '+(c.contact_id===g.suggested_keep?'checked':'')+'>'+(c.contact_id===g.suggested_keep?'★':'')+'</label></td><td style="padding:4px">'+(c.phone||'<span style="color:#CBD5E1">—</span>')+'</td><td style="padding:4px">'+(c.branch||'')+'</td><td style="padding:4px">'+(c.dob||'')+'</td><td style="padding:4px">'+(c.email||'')+'</td><td style="padding:4px;text-align:right">'+(c.total_purchases||0)+'</td><td style="padding:4px;text-align:right">'+crmMoney(c.total_value||0)+'</td></tr>'; });
  return h + '</tbody></table></div>';
}
async function crmMergeGroup(gi) {
  var g = _crmMergeGroups[gi]; var keep = (document.querySelector('input[name="crm-keep-'+gi+'"]:checked') || {}).value || g.suggested_keep;
  var ids = g.contacts.map(function(c){ return c.contact_id; }).filter(function(id){ return id !== keep; });
  if (!confirm('Merge '+ids.length+' record(s) of "'+g.name+'" into the selected one? Purchases are added up and the other phone numbers are kept as previous numbers.')) return;
  try { var r = await fetch(API+'/crm/duplicates/merge', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ employee_id: _crmEid(), keep_id: keep, merge_ids: ids }) }); var d = await r.json(); if (!r.ok) throw new Error(d.detail || r.status); await crmLoadMergeGroups(); crmLoadContactsPage(); }
  catch(e) { alert('Merge failed: '+e.message); }
}
async function crmKeepBoth(gi) {
  var g = _crmMergeGroups[gi];
  try { var r = await fetch(API+'/crm/duplicates/dismiss', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ employee_id: _crmEid(), contact_ids: g.contacts.map(function(c){ return c.contact_id; }) }) }); var d = await r.json(); if (!r.ok) throw new Error(d.detail || r.status); await crmLoadMergeGroups(); }
  catch(e) { alert(e.message); }
}

async function crmDoImportContacts(dryRun) {
  var branch = document.getElementById('crm-import-branch').value;
  var fromFile = branch === '__FILE__';
  if (fromFile) branch = '';
  var month = document.getElementById('crm-import-month').value || '';
  var fileEl = document.getElementById('crm-import-file');
  var resEl = document.getElementById('crm-import-result');
  if (!branch && !fromFile) { resEl.innerHTML = '<span style="color:#DC2626">Please select a store (or "All stores — use the Branch column in the file").</span>'; return; }
  if (!fileEl.files || !fileEl.files[0]) { resEl.innerHTML = '<span style="color:#DC2626">Please choose a file.</span>'; return; }
  var replaceEl = document.getElementById('crm-import-replace');
  var doReplace = !!(replaceEl && replaceEl.checked) && !fromFile;
  if (!dryRun && doReplace && !confirm('This will DELETE every existing customer of the selected store and load the file as the new list. Continue?')) return;
  var fd = new FormData(); fd.append('file', fileEl.files[0]);
  var btn = document.querySelector('[data-testid="crm-import-submit"]');
  var hint = document.querySelector('[data-testid="crm-import-step-hint"]');
  if (btn) { btn.disabled = true; btn.textContent = dryRun ? 'Checking file…' : 'Importing…'; }
  resEl.innerHTML = '<span style="color:#888">' + (dryRun ? 'Checking the file against the directory…' : 'Uploading &amp; processing…') + '</span>';
  try {
    var url = API + '/crm/import/contacts?created_by=' + encodeURIComponent(_crmEid()) + '&branch=' + encodeURIComponent(branch) + '&branch_from_file=' + (fromFile ? 'true' : 'false') + '&source_month=' + encodeURIComponent(month) + '&replace=' + (doReplace ? 'true' : 'false') + '&dry_run=' + (dryRun ? 'true' : 'false');
    var res = await fetch(url, { method: 'POST', body: fd });
    var d = await res.json();
    if (!res.ok) { resEl.innerHTML = '<span style="color:#DC2626">Error: ' + (d.detail || 'Import failed') + '</span>'; if (btn) { btn.disabled = false; btn.textContent = dryRun ? 'Preview changes' : 'Confirm import'; } return; }
    _crmImportReport = d.report || [];
    var dlBtn = _crmImportReport.length ? '<div style="margin-top:8px"><button data-testid="crm-import-report-dl" onclick="crmDownloadImportReport()" style="padding:5px 12px;font-size:12px;font-weight:700;background:#EEF2FF;color:#4361EE;border:none;border-radius:7px;cursor:pointer"><i class="fas fa-download" style="margin-right:5px"></i>Download ' + (dryRun ? 'preview' : 'report') + ' (' + _crmImportReport.length + ' rows)</button></div>' : '';
    if (dryRun) {
      _crmImportPreview = d;
      resEl.innerHTML = crmImportPreviewHtml(d) + dlBtn;
      if (hint) hint.innerHTML = '<i class="fas fa-check-double" style="margin-right:4px;color:#047857"></i>Step 2: confirm to save these changes';
      if (btn) { btn.disabled = false; btn.textContent = d.mode === 'replace' ? 'Confirm REPLACE' : 'Confirm import' + ((d.created || d.updated) ? ' (' + d.created + ' new · ' + d.updated + ' refreshed)' : ''); btn.onclick = function(){ crmDoImportContacts(false); }; if (d.mode === 'replace') { btn.style.background = '#DC2626'; btn.style.borderColor = '#DC2626'; } }
      return;
    }
    var dupInFile = Math.max(0, (d.existing || 0) - (d.updated || 0) - (d.unchanged || 0));
    resEl.innerHTML = '<span data-testid="crm-import-summary" style="color:#059669;font-weight:700">' + (d.mode === 'replace' ? 'Replaced the store list: ' : 'Merged: ') + d.created + ' new customer' + (d.created === 1 ? '' : 's') + (d.mode === 'replace' ? '' : ' added') + '</span> <span style="color:#555">· ' + (d.updated || 0) + ' existing refreshed · ' + (d.unchanged || 0) + ' already up to date' + (dupInFile ? ' · ' + dupInFile + ' duplicate' + (dupInFile === 1 ? '' : 's') + ' within the file' : '') + (d.replaced ? ' · ' + d.replaced + ' old records removed' : '') + ' · ' + (d.phone_missing || 0) + ' without a valid phone (of ' + (d.total_rows || 0) + ' rows). ' + (d.mode === 'replace' ? '' : '<b>Nothing was removed.</b>') + '</span>' + crmImportByBranchHtml(d) + dlBtn;
    if (hint) hint.innerHTML = '<i class="fas fa-circle-check" style="margin-right:4px;color:#047857"></i>Saved';
    if (btn) { btn.textContent = 'Done'; btn.disabled = false; btn.style.background = ''; btn.style.borderColor = ''; btn.classList.remove('btn-primary'); btn.classList.add('btn-outline'); btn.onclick = crmCloseModal; }
    await crmReload();
  } catch (e) { resEl.innerHTML = '<span style="color:#DC2626">Error: ' + e.message + '</span>'; if (btn) { btn.disabled = false; btn.textContent = dryRun ? 'Preview changes' : 'Confirm import'; } }
}

// pt.389 — "when was the customer data last uploaded?" strip + per-store table in the import modal.
var _crmImportHist = null;
function _crmAgo(iso) {
  if (!iso) return '';
  var d = (Date.now() - new Date(iso).getTime()) / 86400000;
  if (d < 1) return 'today'; if (d < 2) return 'yesterday'; return Math.floor(d) + ' days ago';
}
function _crmBranchName(id) { var b = _crmBranches.find(function(x){ return x.branch_id === id; }); return b ? b.name : id; }
async function crmLoadImportHistory() {
  try { var r = await fetch(API + '/crm/import/history?limit=10'); if (r.ok) _crmImportHist = await r.json(); } catch (e) { _crmImportHist = null; }
  return _crmImportHist;
}
async function crmRenderImportRecency() {
  var el = document.getElementById('crm-import-recency'); if (!el) return;
  var h = await crmLoadImportHistory();
  if (!h) { el.innerHTML = ''; return; }
  var importBtn = _crmCanUpload() ? '<button onclick="crmShowImportModal()" data-testid="crm-import-now" style="margin-left:10px;background:#1A1A2E;color:#fff;border:0;padding:5px 14px;border-radius:999px;cursor:pointer;font-size:11.5px;font-weight:700"><i class="fas fa-file-import" style="margin-right:4px"></i>Import now</button>' : ' <span data-testid="crm-import-ho-note" style="color:#64748b;font-weight:500">(uploads are done by head office)</span>';
  if (!h.last) {
    el.style.background = '#FFFBEB'; el.style.borderColor = '#FDE68A';
    el.innerHTML = '<i class="fas fa-circle-info" style="color:#B45309;margin-right:5px"></i><b>No customer upload recorded yet.</b> ' + (_crmCanUpload() ? 'Uploads made from today onwards are tracked here — use <b>Import</b> after every billing day, week or whenever you have new customers.' : 'Uploads made from today onwards are tracked here.') + importBtn;
    return;
  }
  var days = h.days_since_last, col = days >= 10 ? '#B42318' : days >= 3 ? '#B45309' : '#166534';
  // pt.390 — gentle stale-data nudge: 10+ days without a customer upload
  if (days >= 10) {
    el.style.background = '#FEF2F2'; el.style.borderColor = '#FECACA';
    var nudge = '<div data-testid="crm-stale-nudge" style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px;color:#991B1B;font-weight:700"><i class="fas fa-triangle-exclamation"></i> Customer data is ' + days + ' days old — new customers billed since ' + fmtDate(h.last.at.slice(0,10)) + ' are not in CRM yet.' + importBtn + '</div>';
  } else { el.style.background = '#F8FAFC'; el.style.borderColor = '#E2E8F0'; var nudge = ''; }
  var stores = Object.keys(h.per_branch || {}).sort().map(function(b){ var p = h.per_branch[b]; return '<span data-testid="crm-import-last-' + b + '" style="display:inline-block;background:#fff;border:1px solid #E2E8F0;border-radius:999px;padding:1px 9px;margin:2px 2px;font-size:11px"><b>' + _crmBranchName(b) + '</b> ' + fmtDate(p.at.slice(0,10)) + ' <span style="color:#64748b">(' + _crmAgo(p.at) + ', ' + (p.created||0) + ' new)</span></span>'; }).join('');
  el.innerHTML = nudge + '<i class="fas fa-cloud-arrow-up" style="color:' + col + ';margin-right:5px"></i><b>Customer data last uploaded:</b> <span data-testid="crm-import-last-at" style="color:' + col + ';font-weight:700">' + fmtDateTime(h.last.at) + ' (' + _crmAgo(h.last.at) + ')</span>' +
    ' — ' + _crmBranchName(h.last.branch) + (h.last.by_name || h.last.by ? ' by ' + (h.last.by_name || h.last.by) : '') + ' · ' + (h.last.created||0) + ' new customer' + ((h.last.created||0)===1?'':'s') + (h.last.updated ? ' · ' + h.last.updated + ' refreshed' : '') + (h.last.mode === 'replace' ? ' · <span style="color:#B42318">store list replaced</span>' : '') + (h.last.file_name ? ' · <span style="color:#64748b">' + h.last.file_name.replace(/</g,'&lt;') + '</span>' : '') +
    (stores ? '<div style="margin-top:5px"><span style="color:#64748b">Per store:</span> ' + stores + '</div>' : '');
}
function crmImportModalHistoryHtml() {
  var h = _crmImportHist; if (!h || !h.last) return '<div data-testid="crm-import-modal-history" style="font-size:11px;color:#B45309;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;margin-bottom:14px">No previous customer upload is on record yet.</div>';
  var rows = Object.keys(h.per_branch || {}).sort().map(function(b){ var p = h.per_branch[b]; return '<tr><td style="padding:3px 6px;font-weight:600">' + _crmBranchName(b) + '</td><td style="padding:3px 6px">' + fmtDateTime(p.at) + '</td><td style="padding:3px 6px;color:#64748b">' + _crmAgo(p.at) + '</td><td style="padding:3px 6px;color:#64748b">' + (p.by_name || p.by || '') + '</td><td style="padding:3px 6px;text-align:right">' + (p.created||0) + '</td></tr>'; }).join('');
  return '<div data-testid="crm-import-modal-history" style="font-size:11px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:8px 10px;margin-bottom:14px"><div style="font-weight:700;color:#475569;margin-bottom:4px">Last upload per store</div><table style="width:100%;border-collapse:collapse"><thead><tr style="color:#64748b"><th style="text-align:left;padding:3px 6px">Store</th><th style="text-align:left;padding:3px 6px">Uploaded</th><th style="text-align:left;padding:3px 6px"></th><th style="text-align:left;padding:3px 6px">By</th><th style="text-align:right;padding:3px 6px">New</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
}

// ==================== CLEAR CUSTOMERS (bulk delete — all or one store) ====================
function crmShowClearModal() {
  var h = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  h += '<div style="background:#fff;border-radius:14px;width:460px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="crm-clear-modal">';
  h += '<h3 style="margin-bottom:6px;color:#DC2626"><i class="fas fa-triangle-exclamation" style="margin-right:6px"></i>Clear Customers</h3>';
  h += '<div style="font-size:12px;color:#888;margin-bottom:16px">Permanently delete customers from the directory. This cannot be undone.</div>';
  h += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#333;margin-bottom:8px"><input type="radio" name="crm-clr-mode" value="branch" checked onchange="crmClearModeToggle()" data-testid="crm-clear-mode-branch"> Delete a specific store\'s customers</label>';
  h += '<select id="crm-clear-branch" data-testid="crm-clear-branch" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;margin-bottom:14px"><option value="">— Select a store —</option>';
  _crmBranches.filter(function(b){ return b.is_active !== false; }).forEach(function(b){ h += '<option value="'+b.branch_id+'">'+b.name+'</option>'; });
  h += '</select>';
  if (!_crmMyScope || _crmMyScope.can_clear_all) {
    h += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#B91C1C;margin-bottom:8px"><input type="radio" name="crm-clr-mode" value="all" onchange="crmClearModeToggle()" data-testid="crm-clear-mode-all"> Delete ALL customers</label>';
    h += '<div id="crm-clear-all-box" style="display:none;margin-bottom:14px"><input type="text" id="crm-clear-confirm" data-testid="crm-clear-confirm" placeholder="Type YES-CLEAR-ALL to confirm" style="width:100%;padding:10px;border:1px solid #EF4444;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  }
  h += '<div id="crm-clear-result" style="font-size:12px;margin-bottom:12px"></div>';
  h += '<div style="display:flex;justify-content:flex-end;gap:8px">';
  h += '<button class="btn btn-outline" onclick="crmCloseModal()">Cancel</button>';
  h += '<button class="btn" data-testid="crm-clear-submit" onclick="crmDoClear()" style="background:#EF4444;color:#fff;border:none">Delete</button>';
  h += '</div></div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
}

function crmClearModeToggle() {
  var mode = document.querySelector('input[name="crm-clr-mode"]:checked').value;
  var allBox = document.getElementById('crm-clear-all-box');
  if (allBox) allBox.style.display = (mode === 'all') ? 'block' : 'none';
  var brBox = document.getElementById('crm-clear-branch');
  if (brBox) brBox.style.display = (mode === 'branch') ? 'block' : 'none';
}

async function crmDoClear() {
  var mode = document.querySelector('input[name="crm-clr-mode"]:checked').value;
  var resEl = document.getElementById('crm-clear-result');
  var body = { employee_id: _crmEid() };
  if (mode === 'branch') {
    body.branch = document.getElementById('crm-clear-branch').value;
    if (!body.branch) { resEl.innerHTML = '<span style="color:#DC2626">Please select a store.</span>'; return; }
    if (!confirm('Delete ALL customers for ' + body.branch + '? This cannot be undone.')) return;
  } else {
    body.confirm = document.getElementById('crm-clear-confirm').value.trim();
    if (body.confirm !== 'YES-CLEAR-ALL') { resEl.innerHTML = '<span style="color:#DC2626">Type YES-CLEAR-ALL to confirm.</span>'; return; }
    if (!confirm('Delete the ENTIRE customer directory? This cannot be undone.')) return;
  }
  var btn = document.querySelector('[data-testid="crm-clear-submit"]');
  if (btn) { btn.disabled = true; btn.textContent = 'Deleting…'; }
  resEl.innerHTML = '<span style="color:#888">Deleting…</span>';
  try {
    var res = await fetch(API + '/crm/contacts/clear', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await res.json();
    if (!res.ok) { resEl.innerHTML = '<span style="color:#DC2626">Error: ' + (d.detail || 'Failed') + '</span>'; if (btn) { btn.disabled = false; btn.textContent = 'Delete'; } return; }
    resEl.innerHTML = '<span style="color:#059669;font-weight:700">Deleted ' + d.deleted + ' customer' + (d.deleted === 1 ? '' : 's') + ' (' + d.scope + ').</span>';
    if (btn) { btn.textContent = 'Done'; btn.disabled = false; btn.classList.remove('btn-danger', 'btn-primary'); btn.classList.add('btn-outline'); btn.onclick = crmCloseModal; }
    await crmReload();
  } catch (e) { resEl.innerHTML = '<span style="color:#DC2626">Error: ' + e.message + '</span>'; if (btn) { btn.disabled = false; btn.textContent = 'Delete'; } }
}

// ==================== HELPERS ====================
function crmCloseModal() {
  const modal = document.getElementById('crm-modal');
  if (modal) modal.remove();
}

async function crmReload() {
  try {
    var _cp = new URLSearchParams({ employee_id: _crmEid(), limit: _CRM_CONTACT_PAGE, skip: _crmContactSkip });
    if (_crmContactSearch) _cp.set('search', _crmContactSearch);
    if (_crmContactBranchFilter) _cp.set('branch', _crmContactBranchFilter);
    if (_crmContactOccasion) _cp.set('occasion', _crmContactOccasion);
    const [dashRes, leadsRes, contactsRes] = await Promise.all([
      fetch(API+'/crm/dashboard?employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/leads?limit=200&employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/contacts?'+_cp.toString())
    ]);
    _crmDash = await dashRes.json();
    const ld = await leadsRes.json();
    _crmLeads = ld.leads || [];
    _crmLeadsTotal = ld.total || 0;
    const ct = await contactsRes.json();
    _crmContacts = ct.contacts || [];
    _crmContactsTotal = ct.total || 0;
    _crmFilterRequired = !!ct.filter_required;
    await _crmLoadExtras();
  } catch(e) {}
  crmRenderPage(document.getElementById('content'));
}

async function crmDeleteLead(leadId) {
  if (!confirm('Delete this lead?')) return;
  try {
    await fetch(API+'/crm/leads/'+leadId, {method:'DELETE'});
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

async function crmDeleteContact(contactId) {
  if (!confirm('Delete this contact?')) return;
  try {
    await fetch(API+'/crm/contacts/'+contactId, {method:'DELETE'});
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== EXPORT CSV ====================
function crmExportLeadsCSV() {
  if (_crmLeads.length === 0) return alert('No leads to export');
  const headers = ['Lead ID','Title','Contact Name','Phone','Email','Source','Stage','Priority','Estimated Value (AED)','Product Interest','Next Follow-up','Branch','Notes','Created By','Created At'];
  const rows = _crmLeads.map(l => [
    l.lead_id,
    '"'+(l.title||'').replace(/"/g,'""')+'"',
    '"'+(l.contact_name||'').replace(/"/g,'""')+'"',
    l.contact_phone||'',
    l.contact_email||'',
    l.source||'',
    l.stage||'',
    l.priority||'',
    l.estimated_value||0,
    '"'+(l.product_interest||'').replace(/"/g,'""')+'"',
    l.next_follow_up?crmFmtDate(l.next_follow_up):'',
    l.branch||'',
    '"'+(l.notes||'').replace(/"/g,'""')+'"',
    l.created_by||'',
    l.created_at?crmFmtDate(l.created_at):''
  ].join(','));
  const csv = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'crm_leads_'+new Date().toISOString().slice(0,10)+'.csv';
  a.click();
  URL.revokeObjectURL(url);
}

function crmDownloadImportReport() {
  if (!_crmImportReport || !_crmImportReport.length) return;
  var headers = ['Row','Store','Name','Phone (source)','Phone (cleaned)','Identity No','National ID','Status','Reason'];
  var rows = _crmImportReport.map(function(r){
    return [r.row, r.branch||'', '"'+(r.name||'').replace(/"/g,'""')+'"', '"'+(r.phone||'').replace(/"/g,'""')+'"',
            r.cleaned_phone||'', r.identity_no||'', r.national_id||'', r.status||'', '"'+(r.reason||'').replace(/"/g,'""')+'"'].join(',');
  });
  var csv = [headers.join(',')].concat(rows).join('\n');
  var blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  var url = URL.createObjectURL(blob);
  var a = document.createElement('a');
  a.href = url; a.download = 'crm_import_report_'+new Date().toISOString().slice(0,10)+'.csv';
  a.click(); URL.revokeObjectURL(url);
}


async function crmSyncPurchases(btn) {
  var orig = btn ? btn.innerHTML : '';
  if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fas fa-spinner fa-spin" style="margin-right:5px"></i>Syncing…'; }
  try {
    var res = await fetch(API + '/crm/contacts/recompute-purchases', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _crmEid() }) });
    var d = await res.json();
    if (!res.ok) { alert('Sync failed: ' + (d.detail || 'error')); }
    else { alert('Purchase totals synced.\n' + d.matched + ' of ' + d.contacts_updated + ' customers matched to sales · total AED ' + (d.total_value || 0).toLocaleString()); await crmLoadContactsPage(); }
  } catch (e) { alert('Sync failed: ' + e.message); }
  if (btn) { btn.disabled = false; btn.innerHTML = orig; }
}

async function crmExportContactsCSV() {
  // Export ALL customers matching the current search + store + occasion filters (across all pages).
  if (_crmFilterRequired) return alert('Pick a filter first (Has birthday / Has anniversary / Occasion in 7 days / VIP / Buyers) or type a search — only the filtered customers are exported.');
  var p = new URLSearchParams({ employee_id: _crmEid(), limit: 100000, skip: 0, export: 'true' });  // pt.396 — audit trail
  if (_crmContactSearch) p.set('search', _crmContactSearch);
  if (_crmContactBranchFilter) p.set('branch', _crmContactBranchFilter);
  if (_crmContactOccasion) p.set('occasion', _crmContactOccasion);
  if (_crmContactSegment) p.set('segment', _crmContactSegment);
  if (_crmContactCountry) p.set('country', _crmContactCountry);
  if (_crmContactGender) p.set('gender', _crmContactGender);
  if (_crmContactSort) p.set('sort', _crmContactSort);
  var list = [];
  try { var r = await fetch(API+'/crm/contacts?'+p.toString()); var d = await r.json(); list = d.contacts || []; } catch(e) { return alert('Export failed: '+e.message); }
  if (list.length === 0) return alert('No contacts match the current filters');
  const headers = ['Contact ID','Name','Phone','Email','Gender','Nationality','Category','Branch','Identity No','DOB','Special Day','City','Country','Total Purchases','Total Value (AED)','Created At'];
  const rows = list.map(ct => [
    ct.contact_id,
    '"'+(ct.name||'').replace(/"/g,'""')+'"',
    ct.phone||'',
    ct.email||'',
    ct.gender||'',
    '"'+(ct.nationality||'').replace(/"/g,'""')+'"',
    ct.category||'regular',
    ct.branch||'',
    ct.identity_no||'',
    ct.dob||'',
    ct.special_day||'',
    '"'+(ct.city||'').replace(/"/g,'""')+'"',
    '"'+(ct.country||'').replace(/"/g,'""')+'"',
    ct.total_purchases||0,
    ct.total_value||0,
    ct.created_at?crmFmtDate(ct.created_at):''
  ].join(','));
  const csv = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'crm_contacts_'+new Date().toISOString().slice(0,10)+'.csv';
  a.click();
  URL.revokeObjectURL(url);
}


// ===== pt.132 — Admin CRM Settings (scoring weights, cutoffs, store idle days, digest) =====
async function crmShowSettingsModal() {
  let s = {};
  try { const r = await fetch(API+'/crm/settings'); s = await r.json(); } catch(e) { s = {}; }
  const w = s.score_weights || {budget:35,timeline:25,customer_type:15,investment_occasion:15,contactability:10};
  const c = s.score_cutoffs || {hot:70,warm:40};
  const idle = s.store_idle_days || {designs_sent:2,visit_scheduled:3,pricing:1,closing:2};
  const dg = s.store_idle_digest || {enabled:true,hour_uae:9};
  const num = (id,val,min,max) => '<input type="number" id="'+id+'" data-testid="'+id+'" value="'+val+'" min="'+(min||0)+'" max="'+(max||100)+'" style="width:70px;padding:7px;border:1px solid #ddd;border-radius:7px;font-size:13px;text-align:center">';
  const rowW = (k,lbl) => '<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0"><span style="font-size:13px;color:#444">'+lbl+'</span>'+num('set-w-'+k,w[k])+'</div>';
  const rowI = (k,lbl) => '<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0"><span style="font-size:13px;color:#444">'+lbl+'</span>'+num('set-i-'+k,idle[k],0,60)+'</div>';

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:560px;max-width:96vw;max-height:92vh;overflow-y:auto;padding:26px" data-testid="crm-settings-modal">';
  html += '<h3 style="margin:0 0 16px;color:#C04365">CRM Settings <span style="font-size:12px;color:#94A3B8;font-weight:500">(admin)</span></h3>';

  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:14px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:6px">Lead Score Weights <span id="set-w-total" style="float:right;color:#64748B;font-weight:600"></span></div>';
  html += rowW('budget','Budget range')+rowW('timeline','Purchase timeline')+rowW('customer_type','Customer type')+rowW('investment_occasion','Investment / occasion')+rowW('contactability','Contactability');
  html += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">Weights are the max points each factor can add. They should total ~100.</div></div>';

  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:14px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:6px">Score Colours (Hot / Warm / Cold)</div>';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0"><span style="font-size:13px;color:#444"><b style="color:#10B981">Hot</b> when score &ge;</span>'+num('set-c-hot',c.hot)+'</div>';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0"><span style="font-size:13px;color:#444"><b style="color:#F59E0B">Warm</b> when score &ge;</span>'+num('set-c-warm',c.warm)+'</div>';
  html += '<div style="font-size:11px;color:#94A3B8">Below Warm = Cold (red).</div></div>';

  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:14px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:6px">Store-Idle Nudge — days per step</div>';
  html += rowI('designs_sent','Designs Sent')+rowI('visit_scheduled','Visit Scheduled')+rowI('pricing','Pricing')+rowI('closing','Closing');
  html += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">A transferred lead stuck at a step longer than this is flagged & emailed.</div></div>';

  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:16px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:8px">Daily Store-Idle Email Digest</div>';
  html += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;color:#444;margin-bottom:8px"><input type="checkbox" id="set-dg-enabled" data-testid="set-dg-enabled" '+(dg.enabled?'checked':'')+'> Send a daily recap email to owners + oversight</label>';
  html += '<div style="display:flex;justify-content:space-between;align-items:center"><span style="font-size:13px;color:#444">Send at (UAE hour, 0&ndash;23)</span>'+num('set-dg-hour',dg.hour_uae,0,23)+'</div>';
  html += '<div style="display:flex;gap:8px;margin-top:10px"><button data-testid="crm-digest-preview" onclick="crmPreviewDigest()" style="padding:6px 12px;font-size:12px;font-weight:700;background:#EEF2FF;color:#4361EE;border:none;border-radius:8px;cursor:pointer">Preview recipients</button>';
  html += '<button data-testid="crm-digest-send" onclick="crmSendDigestNow()" style="padding:6px 12px;font-size:12px;font-weight:700;background:#334155;color:#fff;border:none;border-radius:8px;cursor:pointer">Send digest now</button></div>';
  html += '<div id="crm-digest-result" style="font-size:12px;color:#64748B;margin-top:8px"></div></div>';

  var wn = s.wisher_nudge || {enabled:true,hour_uae:16};
  var we = s.wisher_escalation || {enabled:true,hour_uae:18};
  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:16px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:8px">Wisher Reminders <span style="font-size:11px;color:#94A3B8;font-weight:500">(VIP/Elite birthdays &amp; anniversaries)</span></div>';
  html += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;color:#444;margin-bottom:6px"><input type="checkbox" id="set-wn-enabled" data-testid="set-wn-enabled" '+(wn.enabled!==false?'checked':'')+'> 1st nudge to the wishing team (in-app + email)</label>';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><span style="font-size:13px;color:#444">Nudge at (UAE hour, 0&ndash;23)</span>'+num('set-wn-hour',(wn.hour_uae!=null?wn.hour_uae:16),0,23)+'</div>';
  html += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;color:#444;margin-bottom:6px"><input type="checkbox" id="set-we-enabled" data-testid="set-we-enabled" '+(we.enabled!==false?'checked':'')+'> Escalate still-unwished to store directors + oversight</label>';
  html += '<div style="display:flex;justify-content:space-between;align-items:center"><span style="font-size:13px;color:#444">Escalate at (UAE hour, 0&ndash;23)</span>'+num('set-we-hour',(we.hour_uae!=null?we.hour_uae:18),0,23)+'</div>';
  html += '<div style="display:flex;gap:8px;margin-top:10px"><button data-testid="crm-esc-preview" onclick="crmPreviewEscalation()" style="padding:6px 12px;font-size:12px;font-weight:700;background:#FEF2F2;color:#B91C1C;border:none;border-radius:8px;cursor:pointer">Preview escalation</button>';
  html += '<button data-testid="crm-esc-send" onclick="crmSendEscalationNow()" style="padding:6px 12px;font-size:12px;font-weight:700;background:#334155;color:#fff;border:none;border-radius:8px;cursor:pointer">Send escalation now</button></div>';
  html += '<div id="crm-esc-result" style="font-size:12px;color:#64748B;margin-top:8px"></div>';
  html += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">The escalation is the stronger 2nd reminder (email + red in-app banner) for VIP/Elite still unwished by the escalation hour. Set the escalation hour after the nudge hour.</div></div>';

  var wt = s.wish_templates || {};
  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:16px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:8px">Occasion Auto-Wish messages</div>';
  html += '<div style="font-size:11px;color:#94A3B8;margin-bottom:8px">Pre-filled WhatsApp greeting for the one-tap "Wish" button. Use <code>{name}</code> for the customer\'s first name — it becomes <b>Mr</b> / <b>Ms</b> + first name when the customer\'s gender is known.</div>';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Birthday</label>';
  html += '<textarea id="set-wish-birthday" data-testid="set-wish-birthday" rows="3" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical;margin-bottom:10px">'+((wt.birthday||'').replace(/</g,'&lt;'))+'</textarea>';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Anniversary</label>';
  html += '<textarea id="set-wish-anniversary" data-testid="set-wish-anniversary" rows="3" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical;margin-bottom:14px">'+((wt.anniversary||'').replace(/</g,'&lt;'))+'</textarea>';
  html += '<div style="font-weight:800;font-size:12px;color:#B45309;margin-bottom:4px"><i class="fas fa-crown" style="margin-right:5px"></i>Priority greetings <span style="font-size:11px;color:#94A3B8;font-weight:500">(auto-used for VIP &amp; Elite customers)</span></div>';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Birthday — VIP/Elite</label>';
  html += '<textarea id="set-wish-birthday-priority" data-testid="set-wish-birthday-priority" rows="3" style="width:100%;padding:9px;border:1px solid #FCD34D;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical;margin-bottom:10px;background:#FFFBEB">'+((wt.birthday_priority||'').replace(/</g,'&lt;'))+'</textarea>';
  html += '<label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Anniversary — VIP/Elite</label>';
  html += '<textarea id="set-wish-anniversary-priority" data-testid="set-wish-anniversary-priority" rows="3" style="width:100%;padding:9px;border:1px solid #FCD34D;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical;background:#FFFBEB">'+((wt.anniversary_priority||'').replace(/</g,'&lt;'))+'</textarea>';
  html += '</div>';

  var vt = (s.vip_tiers && s.vip_tiers.length) ? s.vip_tiers : [{label:'VIP',min_value:25000},{label:'Elite',min_value:50000}];
  window._crmVipTierCount = vt.length;
  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:16px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:6px">VIP Tiers <span style="font-size:11px;color:#94A3B8;font-weight:500">(by lifetime purchase value, AED)</span></div>';
  vt.forEach(function(t,i){
    html += '<div style="display:flex;gap:8px;align-items:center;padding:4px 0">';
    html += '<span style="color:#D4AF37;font-size:14px">★</span>';
    html += '<input type="text" id="set-vip-label-'+i+'" data-testid="set-vip-label-'+i+'" value="'+((t.label||'').replace(/"/g,'&quot;'))+'" placeholder="Tier name" style="flex:1;padding:7px;border:1px solid #ddd;border-radius:7px;font-size:13px">';
    html += '<span style="font-size:12px;color:#64748B">&ge; AED</span>';
    html += '<input type="number" id="set-vip-min-'+i+'" data-testid="set-vip-min-'+i+'" value="'+(t.min_value||0)+'" min="0" step="1000" style="width:120px;padding:7px;border:1px solid #ddd;border-radius:7px;font-size:13px;text-align:right">';
    html += '</div>';
  });
  html += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">Customers are auto-tagged with the highest tier they qualify for the next time you run <b>Sync purchases</b> (Contacts tab).</div></div>';

  var mgap = (typeof s.milestone_gap === 'number') ? s.milestone_gap : 5000;
  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:16px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:6px">Spend Milestone Nudge</div>';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 0"><span style="font-size:13px;color:#444">Flag customers within (AED) of the next tier</span><input type="number" id="set-milestone-gap" data-testid="set-milestone-gap" value="'+mgap+'" min="0" step="500" style="width:120px;padding:7px;border:1px solid #ddd;border-radius:7px;font-size:13px;text-align:right"></div>';
  html += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">Shows on the Dashboard so the team can nudge one more purchase to reach the next VIP tier.</div></div>';

  html += '<div style="border:1px solid #EEF2F7;border-radius:10px;padding:12px;margin-bottom:16px">';
  html += '<div style="font-weight:800;font-size:13px;color:#334155;margin-bottom:6px">VIP Offer Message</div>';
  html += '<div style="font-size:11px;color:#94A3B8;margin-bottom:8px">Default WhatsApp message for the VIP Offer outreach queue. Use <code>{name}</code> for the customer\'s first name.</div>';
  html += '<textarea id="set-offer-template" data-testid="set-offer-template" rows="3" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+((s.offer_template||'').replace(/</g,'&lt;'))+'</textarea></div>';

  html += '<div style="display:flex;justify-content:flex-end;gap:8px"><button class="btn btn-outline" onclick="crmCloseModal()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-settings-save" onclick="crmSaveSettings()">Save Settings</button></div>';
  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  crmUpdateWeightTotal();
  ['budget','timeline','customer_type','investment_occasion','contactability'].forEach(function(k){ var el=document.getElementById('set-w-'+k); if(el) el.oninput = crmUpdateWeightTotal; });
}
function crmUpdateWeightTotal() {
  var t = ['budget','timeline','customer_type','investment_occasion','contactability'].reduce(function(a,k){ var el=document.getElementById('set-w-'+k); return a + (el?(parseInt(el.value,10)||0):0); }, 0);
  var el = document.getElementById('set-w-total'); if (el) { el.textContent = 'Total: '+t; el.style.color = (t===100)?'#10B981':'#EA580C'; }
}
async function crmSaveSettings() {
  var gv = function(id){ var e=document.getElementById(id); return e?parseInt(e.value,10)||0:0; };
  const body = {
    employee_id: currentUser.employee_id,
    score_weights: {budget:gv('set-w-budget'),timeline:gv('set-w-timeline'),customer_type:gv('set-w-customer_type'),investment_occasion:gv('set-w-investment_occasion'),contactability:gv('set-w-contactability')},
    score_cutoffs: {hot:gv('set-c-hot'),warm:gv('set-c-warm')},
    store_idle_days: {designs_sent:gv('set-i-designs_sent'),visit_scheduled:gv('set-i-visit_scheduled'),pricing:gv('set-i-pricing'),closing:gv('set-i-closing')},
    store_idle_digest: {enabled: document.getElementById('set-dg-enabled').checked, hour_uae: gv('set-dg-hour')},
    wisher_nudge: {enabled: (document.getElementById('set-wn-enabled')||{}).checked, hour_uae: gv('set-wn-hour')},
    wisher_escalation: {enabled: (document.getElementById('set-we-enabled')||{}).checked, hour_uae: gv('set-we-hour')},
    wish_templates: {
      birthday: (document.getElementById('set-wish-birthday')||{}).value || '',
      anniversary: (document.getElementById('set-wish-anniversary')||{}).value || '',
      birthday_priority: (document.getElementById('set-wish-birthday-priority')||{}).value || '',
      anniversary_priority: (document.getElementById('set-wish-anniversary-priority')||{}).value || ''
    }
  };
  var vipTiers = [];
  for (var vi = 0; vi < (window._crmVipTierCount || 0); vi++) {
    var lbl = ((document.getElementById('set-vip-label-'+vi)||{}).value || '').trim();
    var mv = parseFloat((document.getElementById('set-vip-min-'+vi)||{}).value || 0) || 0;
    if (lbl && mv > 0) vipTiers.push({ label: lbl, min_value: mv });
  }
  if (vipTiers.length) body.vip_tiers = vipTiers;
  var mg = document.getElementById('set-milestone-gap'); if (mg) body.milestone_gap = parseFloat(mg.value || 0) || 0;
  var ot = document.getElementById('set-offer-template'); if (ot) body.offer_template = ot.value || '';
  try {
    const res = await fetch(API+'/crm/settings', {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    if (!res.ok) { const d = await res.json(); return alert('Error: '+(d.detail||'Failed')); }
    const d = await res.json();
    crmCloseModal();
    alert('Settings saved.' + (d.rescored ? ' Re-scored '+d.rescored+' lead(s).' : ''));
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}
async function crmPreviewEscalation() {
  const el = document.getElementById('crm-esc-result'); if (el) el.textContent = 'Loading…';
  try {
    const r = await fetch(API+'/crm/wisher-escalation/preview?employee_id='+encodeURIComponent(currentUser.employee_id));
    const d = await r.json();
    if (!r.ok) { if(el) el.textContent = 'Error: '+(d.detail||'Failed'); return; }
    var recips = (d.recipients||[]).map(function(x){ return x.kind+' ('+x.branch+')'; }).join(', ') || 'none';
    if (el) el.innerHTML = (d.total||0)+' still-unwished VIP/Elite across '+((d.stores||[]).length)+' store(s). Would alert: '+recips+'.';
  } catch(e) { if(el) el.textContent = 'Error: '+e.message; }
}
async function crmSendEscalationNow() {
  if(!confirm('Send the escalation email now to store directors + oversight?')) return;
  const el = document.getElementById('crm-esc-result'); if (el) el.textContent = 'Sending…';
  try {
    const r = await fetch(API+'/crm/wisher-escalation/send-now', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({employee_id: currentUser.employee_id})});
    const d = await r.json();
    if (!r.ok) { if(el) el.textContent = 'Error: '+(d.detail||'Failed'); return; }
    if (el) el.textContent = d.reason ? d.reason : ('Sent '+(d.sent||0)+' email(s) for '+(d.total||0)+' unwished VIP/Elite.');
  } catch(e) { if(el) el.textContent = 'Error: '+e.message; }
}
async function crmPreviewDigest() {
  const el = document.getElementById('crm-digest-result'); if (el) el.textContent = 'Loading…';
  try {
    const r = await fetch(API+'/crm/store-idle/digest/preview?employee_id='+encodeURIComponent(currentUser.employee_id));
    const d = await r.json();
    if (el) el.innerHTML = d.total_idle===0 ? 'No store-idle leads right now — nothing to send.' : (d.total_idle+' idle lead(s) &rarr; '+d.recipients.length+' recipient(s): '+d.recipients.map(function(x){return x.email+' ('+x.kind+')';}).join(', '));
  } catch(e) { if (el) el.textContent = 'Error: '+e.message; }
}
async function crmSendDigestNow() {
  const el = document.getElementById('crm-digest-result'); if (el) el.textContent = 'Sending…';
  try {
    const r = await fetch(API+'/crm/store-idle/send-digest', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({employee_id:currentUser.employee_id})});
    const d = await r.json();
    if (el) {
      if (d.total_idle===0) el.textContent = 'No store-idle leads to email right now.';
      else if (d.sent>0) el.textContent = 'Sent to '+d.sent+' recipient(s).';
      else el.innerHTML = 'Attempted '+(d.recipients||0)+' — not delivered here (email is suppressed in the preview environment; it will send on the live site).';
    }
  } catch(e) { if (el) el.textContent = 'Error: '+e.message; }
}
