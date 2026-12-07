/* Salesperson Linking (v213.104)
 * Lets an admin map leftover sales-upload names (short / misspelt / initialled)
 * to the correct employee so the Target-vs-Actual view and PDF/Excel reports
 * can show a compact "<code> — <name>". Backed by /api/salesperson-aliases.
 */
function _spEsc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

async function renderSalespersonLinking(c) {
  c.innerHTML = '<div class="card"><h2 style="margin:0 0 6px">Salesperson Linking</h2>'
    + '<p style="color:#666;font-size:13px">Loading…</p></div>';
  try {
    const res = await fetch(API + '/salesperson-aliases');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to load');
    window._spLinkData = data;
    c.innerHTML = spLinkingHTML(data);
    _renderSpAutoLinkLog();
    _spRenderMismatches();
    // pt.251 — rows saved as UNASSIGNED (blank salesperson) → one-tap fix-up
    if (typeof uaRenderPanel === 'function') {
      var uaCard = document.createElement('div');
      uaCard.className = 'card';
      uaCard.setAttribute('data-testid', 'sp-unassigned-card');
      uaCard.innerHTML = '<h3 style="margin:0 0 4px;color:#B45309"><i class="fas fa-user-slash" style="margin-right:8px"></i>Unassigned sales rows</h3>'
        + '<p style="color:#666;font-size:13px;margin:0 0 10px">Sales or returns uploaded with a blank Sales Person are saved as <b>UNASSIGNED</b> and credited to nobody. Tick the rows and credit them to the right person — dashboards, targets and incentives update immediately.</p>'
        + '<div id="sp-unassigned-host"></div>';
      c.appendChild(uaCard);
      uaRenderPanel('sp-unassigned-host');
    }
  } catch (e) {
    c.innerHTML = '<div class="card"><h2>Salesperson Linking</h2>'
      + '<p style="color:#c0392b">Could not load: ' + _spEsc(e.message || e) + '</p></div>';
  }
}

function spLinkingHTML(data) {
  const emps = data.employees || [];
  const s = data.summary || {};
  const empOptions = emps.map(function (e) {
    return '<option value="' + _spEsc(e.employee_id) + '">' + _spEsc(e.employee_id) + ' — ' + _spEsc(e.name) + '</option>';
  }).join('');

  // Unmatched names that still need linking
  const unmatched = data.unmatched || [];
  const _confBadge = function (c) {
    if (c === 'high') return '<span style="display:inline-block;background:#DCFCE7;border:1px solid #86EFAC;color:#166534;font-size:11px;font-weight:700;border-radius:999px;padding:1px 8px;margin-left:6px">high confidence</span>';
    if (c === 'low') return '<span style="display:inline-block;background:#FEF3C7;border:1px solid #FCD34D;color:#92400E;font-size:11px;font-weight:600;border-radius:999px;padding:1px 8px;margin-left:6px">review</span>';
    return '';
  };
  let unmatchedRows = unmatched.map(function (u, i) {
    const sug = u.suggestion;
    const sel = '<select id="sp-sel-' + i + '" style="padding:7px;border:1px solid #d1d5db;border-radius:6px;min-width:240px">'
      + '<option value="">— pick employee —</option>' + empOptions + '</select>';
    const sugCell = sug
      ? _spEsc(sug.employee_id + ' — ' + sug.name) + _confBadge(u.confidence)
      : '<span style="color:#999">no close match</span>';
    const useSugBtn = sug
      ? ' <button class="btn" style="padding:6px 10px" onclick="saveSpAlias(' + i + ',' + JSON.stringify(sug.employee_id).replace(/"/g, '&quot;') + ')" data-testid="sp-use-suggestion-' + i + '">Use suggestion</button>'
      : '';
    return '<tr>'
      + '<td style="font-weight:600">' + _spEsc(u.sales_name) + '</td>'
      + '<td>' + sugCell + '</td>'
      + '<td>' + sel + '</td>'
      + '<td style="white-space:nowrap">'
      + '<button class="btn btn-primary" style="padding:6px 12px" onclick="saveSpAlias(' + i + ')" data-testid="sp-link-' + i + '">Link</button>'
      + useSugBtn + '</td></tr>';
  }).join('');
  if (!unmatchedRows) {
    unmatchedRows = '<tr><td colspan="4" style="color:#16a34a;padding:14px">✓ Every salesperson name is matched to an employee.</td></tr>';
  }

  // Existing manual links
  const aliases = data.aliases || [];
  const resigned = data.resigned_aliases || [];
  const showResigned = !!window._spShowResigned;
  let aliasRows = aliases.map(function (a, i) {
    return '<tr>'
      + '<td style="font-weight:600">' + _spEsc(a.sales_name) + '</td>'
      + '<td>' + _spEsc((a.employee_id || '') + ' — ' + (a.employee_name || '')) + '</td>'
      + '<td>' + _spEsc(a.branch_id || '') + '</td>'
      + '<td><button class="btn" style="padding:6px 12px;color:#c0392b" onclick="deleteSpAlias(' + i + ')" data-testid="sp-unlink-' + i + '">Unlink</button></td>'
      + '</tr>';
  }).join('');
  let resignedRows = '';
  if (showResigned) {
    resignedRows = resigned.map(function (a, j) {
      var tag = ' <span style="display:inline-block;background:#fee2e2;color:#b91c1c;font-size:11px;font-weight:700;border-radius:999px;padding:1px 8px;margin-left:6px">resigned</span>';
      return '<tr style="background:#fff7f7" data-testid="sp-resigned-row-' + j + '">'
        + '<td style="font-weight:600">' + _spEsc(a.sales_name) + '</td>'
        + '<td>' + _spEsc((a.employee_id || '') + ' — ' + (a.employee_name || '')) + tag + '</td>'
        + '<td>' + _spEsc(a.branch_id || '') + '</td>'
        + '<td><button class="btn" style="padding:6px 12px;color:#c0392b" onclick="deleteSpAlias(' + j + ',\'resigned\')" data-testid="sp-unlink-resigned-' + j + '">Unlink</button></td>'
        + '</tr>';
    }).join('');
  }
  let combinedRows = aliasRows + resignedRows;
  if (!combinedRows) {
    combinedRows = '<tr><td colspan="4" style="color:#999;padding:14px">No manual links yet.</td></tr>';
  }

  return ''
    + '<div class="card" style="margin-bottom:16px">'
    + '  <h2 style="margin:0 0 4px">Salesperson Linking</h2>'
    + '  <p style="color:#666;font-size:13px;margin:0 0 12px">Sales uploads sometimes use short or misspelt names that don\'t match the employee list, so the Target&nbsp;vs&nbsp;Actual view and reports can\'t show an employee code. Link those names here once — the code then appears everywhere.</p>'
    + '  <div style="display:flex;gap:18px;flex-wrap:wrap;font-size:13px">'
    + '    <span><b style="color:#16a34a">' + (s.matched || 0) + '</b> matched</span>'
    + '    <span><b style="color:#c0392b">' + (s.unmatched || 0) + '</b> still unmatched</span>'
    + '    <span><b>' + (s.manual_aliases || 0) + '</b> manual links</span>'
    + '    <span style="color:#999">' + (s.total_sales_names || 0) + ' total sales names</span>'
    + '  </div>'
    + '</div>'
    + '<div class="card" style="margin-bottom:16px">'
    + '  <h3 style="margin:0 0 10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">Unmatched names'
    + ((s.high_confidence || 0) > 0
        ? '<button class="btn btn-primary" style="padding:5px 12px;font-size:12px" onclick="autoLinkSpAliases()" data-testid="sp-auto-link-btn">⚡ Auto-link ' + s.high_confidence + ' high-confidence</button>'
        : '')
    + '  </h3>'
    + ((s.high_confidence || 0) > 0 ? '<p style="color:#666;font-size:12px;margin:0 0 10px">One click links every <b>high-confidence</b> name (unique match, same first name, ≥2 matching name parts). Review the rest manually.</p>' : '')
    + '  <div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse" data-testid="sp-unmatched-table">'
    + '    <thead><tr style="text-align:left;border-bottom:2px solid #eee;font-size:12px;color:#666">'
    + '      <th style="padding:8px">Sales name</th><th style="padding:8px">Suggested employee</th>'
    + '      <th style="padding:8px">Link to employee</th><th style="padding:8px"></th></tr></thead>'
    + '    <tbody>' + unmatchedRows + '</tbody></table></div>'
    + '</div>'
    + '<div id="sp-mismatch-host" data-testid="sp-mismatch-host"></div>'
    + '<div class="card">'
    + '  <h3 style="margin:0 0 10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">Existing links'
    + (resigned.length ? '<button class="btn" style="padding:4px 10px;font-size:12px;font-weight:400;color:' + (showResigned ? '#c0392b' : '#666') + '" onclick="toggleSpResigned()" data-testid="sp-toggle-resigned">' + (showResigned ? 'Hide' : 'Show') + ' resigned links (' + resigned.length + ')</button>' : '')
    + '</h3>'
    + '  <div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse" data-testid="sp-alias-table">'
    + '    <thead><tr style="text-align:left;border-bottom:2px solid #eee;font-size:12px;color:#666">'
    + '      <th style="padding:8px">Sales name</th><th style="padding:8px">Employee</th>'
    + '      <th style="padding:8px">Branch</th><th style="padding:8px"></th></tr></thead>'
    + '    <tbody>' + combinedRows + '</tbody></table></div>'
    + '</div>'
    + '<div class="card" style="margin-top:16px"><h3 style="margin:0 0 4px">Auto-link history</h3>'
    + '<p style="color:#666;font-size:12px;margin:0 0 10px">Every auto/manual link and unlink — who did it and when — so a wrong link can be traced and undone (use the Unlink button in Existing links).</p>'
    + '<div id="sp-autolink-log" data-testid="sp-autolink-log" style="font-size:12px;color:#666">Loading history…</div>'
    + '</div>';
}

// pt.622 — bill names that differ from the HR name and are matched only by a guess (part of the name / first name): nothing is
// saved, so a new joiner with a similar name would detach the bills. One tap saves the link; 'Link all' saves every one.
async function _spRenderMismatches() {
  const host = document.getElementById('sp-mismatch-host');
  if (!host) return;
  let d;
  try {
    const res = await fetch(API + '/salesperson-aliases/mismatches');
    d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP ' + res.status);
  } catch (e) { host.innerHTML = ''; return; }
  window._spMismatch = d;
  if (typeof _loadSpLinkNavBadge === 'function') _loadSpLinkNavBadge(d.can_link ? (d.count || 0) : 0);
  const rows = d.rows || [];
  const body = rows.map(function (r, i) {
    return '<tr data-testid="sp-mismatch-row-' + i + '">'
      + '<td style="padding:8px;font-weight:600">' + _spEsc(r.sales_name) + '</td>'
      + '<td style="padding:8px">' + _spEsc(r.employee_id + ' — ' + r.employee_name) + '</td>'
      + '<td style="padding:8px;color:#92400E">' + _spEsc(r.how) + '</td>'
      + '<td style="padding:8px">' + r.bills + '</td>'
      + '<td style="padding:8px;color:#666">' + _spEsc((r.stores || []).join(', ')) + '</td>'
      + '<td style="padding:8px">' + (d.can_link ? '<button class="btn btn-primary" style="padding:6px 12px" onclick="spLinkMismatch(' + i + ')" data-testid="sp-mismatch-link-' + i + '">Link</button>' : '') + '</td></tr>';
  }).join('') || '<tr><td colspan="6" data-testid="sp-mismatch-none" style="color:#16a34a;padding:14px">✓ No bill name is matched by a guess — every differing name is a saved link.</td></tr>';
  host.innerHTML = '<div class="card" style="margin-bottom:16px" data-testid="sp-mismatch-card">'
    + '<h3 style="margin:0 0 4px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">Bill name differs from the HR name'
    + (rows.length > 1 && d.can_link ? '<button class="btn btn-primary" style="padding:5px 12px;font-size:12px" onclick="spLinkMismatch()" data-testid="sp-mismatch-link-all">Link all ' + rows.length + '</button>' : '') + '</h3>'
    + '<p style="color:#666;font-size:12px;margin:0 0 10px" data-testid="sp-mismatch-info">'
    + (rows.length ? '<b style="color:#B45309">' + rows.length + '</b> name' + (rows.length === 1 ? ' is' : 's are') + ' matched only by a guess — today the bills reach the person because nobody else has a similar name. <b>Link</b> saves it for good. ' : '')
    + '<b>' + (d.linked || 0) + '</b> differing name' + (d.linked === 1 ? ' is' : 's are') + ' a saved link already (see Existing links). Bills of the last 6 months, active staff.'
    + (d.can_link ? '' : ' Only 007, JIJI (110) and SuperAdmin can link.') + '</p>'
    + '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse" data-testid="sp-mismatch-table">'
    + '<thead><tr style="text-align:left;border-bottom:2px solid #eee;font-size:12px;color:#666"><th style="padding:8px">Name on bills</th><th style="padding:8px">Employee (HR name)</th>'
    + '<th style="padding:8px">Matched by</th><th style="padding:8px">Bills</th><th style="padding:8px">Stores</th><th style="padding:8px"></th></tr></thead>'
    + '<tbody>' + body + '</tbody></table></div>'
    + '<p id="sp-mismatch-msg" data-testid="sp-mismatch-msg" style="font-size:12.5px;font-weight:600;color:#166534;margin:8px 0 0;min-height:16px"></p></div>';
}

async function spLinkMismatch(i) {
  const d = window._spMismatch || {};
  const r = i === undefined ? null : (d.rows || [])[i];
  if (i !== undefined && !r) return;
  try {
    const res = await fetch(API + '/salesperson-aliases/mismatches/link', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(r ? { sales_name: r.sales_name } : {}),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(typeof out.detail === 'string' ? out.detail : 'Failed to link');
    window._spMismatchDone = out.count === 1 ? 'Linked: ' + out.linked[0].sales_name + ' → ' + out.linked[0].employee_name + ' (' + out.linked[0].employee_id + ')' : 'Linked ' + out.count + ' names';
    await renderSalespersonLinking(document.getElementById('content'));
    setTimeout(function () { const m = document.getElementById('sp-mismatch-msg'); if (m) m.textContent = window._spMismatchDone || ''; }, 1500);
  } catch (e) {
    const m = document.getElementById('sp-mismatch-msg');
    if (m) { m.style.color = '#B91C1C'; m.textContent = 'Could not link: ' + e.message; }
  }
}

async function _renderSpAutoLinkLog() {
  const el = document.getElementById('sp-autolink-log');
  if (!el) return;
  try {
    const res = await fetch(API + '/salesperson-aliases/auto-link-log?limit=100');
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Failed');
    const ev = d.events || [];
    window._spLogEvents = ev;
    if (!ev.length) { el.innerHTML = '<span style="color:#999">No link activity recorded yet.</span>'; return; }
    const actIcon = { auto_link: '⚡ Auto-linked', link: '🔗 Linked', unlink: '↩ Unlinked' };
    let h = '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse">'
      + '<thead><tr style="text-align:left;border-bottom:2px solid #eee;font-size:12px;color:#666">'
      + '<th style="padding:8px">Action</th><th style="padding:8px">Sales name</th><th style="padding:8px">Employee</th>'
      + '<th style="padding:8px">By</th><th style="padding:8px">When</th><th style="padding:8px">Now</th></tr></thead><tbody>';
    ev.forEach(function (e, idx) {
      const when = e.at ? new Date(e.at).toLocaleString('en-GB') : '';
      const linkedTag = e.action === 'unlink'
        ? '<span style="color:#999;font-size:11px">removed</span>'
        : (e.still_linked
            ? '<span style="background:#DCFCE7;border:1px solid #86EFAC;color:#166534;font-size:11px;font-weight:700;border-radius:999px;padding:1px 8px">active</span>'
            : '<span style="background:#F3F4F6;border:1px solid #D1D5DB;color:#6B7280;font-size:11px;border-radius:999px;padding:1px 8px">unlinked</span>');
      // Undo From Log (pt.65): one-click Unlink directly on any still-active row.
      const undoBtn = (e.still_linked && e.action !== 'unlink')
        ? ' <button class="btn" style="padding:3px 9px;font-size:11px;color:#c0392b;margin-left:6px" onclick="undoAutoLink(' + idx + ')" data-testid="sp-log-unlink-' + idx + '">↩ Unlink</button>'
        : '';
      h += '<tr style="border-bottom:1px solid #f2f2f2">'
        + '<td style="padding:8px;font-weight:600">' + (actIcon[e.action] || e.action) + (e.confidence ? ' <span style="color:#999;font-weight:400">(' + e.confidence + ')</span>' : '') + '</td>'
        + '<td style="padding:8px;font-weight:600">' + _spEsc(e.sales_name || '') + '</td>'
        + '<td style="padding:8px">' + _spEsc((e.employee_id || '') + (e.employee_name ? ' — ' + e.employee_name : '')) + '</td>'
        + '<td style="padding:8px">' + _spEsc(e.actor_name || e.actor || '—') + '</td>'
        + '<td style="padding:8px;color:#666">' + when + '</td>'
        + '<td style="padding:8px;white-space:nowrap">' + linkedTag + undoBtn + '</td></tr>';
    });
    h += '</tbody></table></div>';
    el.innerHTML = h;
  } catch (e) {
    el.innerHTML = '<span style="color:#c0392b">Could not load history: ' + _spEsc(e.message || e) + '</span>';
  }
}

async function autoLinkSpAliases() {
  const data = window._spLinkData || {};
  const high = (data.unmatched || []).filter(function (u) { return u.confidence === 'high' && u.suggestion; });
  if (!high.length) { alert('No high-confidence suggestions to auto-link.'); return; }
  const preview = high.map(function (u) { return '• ' + u.sales_name + '  →  ' + u.suggestion.name + ' (' + u.suggestion.employee_id + ')'; }).join('\n');
  if (!confirm('Auto-link these ' + high.length + ' name(s)?\n\n' + preview + '\n\nYou can Unlink any of them afterwards.')) return;
  try {
    const res = await fetch(API + '/salesperson-aliases/auto-link', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requester_id: (window.currentUser || {}).employee_id }),
    });
    const r = await res.json();
    if (!res.ok) { alert(r.detail || 'Auto-link failed'); return; }
    alert('Linked ' + r.linked_count + ' name(s). They now resolve everywhere.');
    renderSalespersonLinking(document.getElementById('content'));
  } catch (e) {
    alert('Auto-link failed: ' + e);
  }
}

async function undoAutoLink(idx) {
  const ev = (window._spLogEvents || [])[idx];
  if (!ev || !ev.sales_name) return;
  if (!confirm('Unlink "' + ev.sales_name + '"' + (ev.employee_name ? '  →  ' + ev.employee_name + ' (' + (ev.employee_id || '') + ')' : '') + '?\n\nThis removes the salesperson → employee link. You can re-link it anytime.')) return;
  try {
    const res = await fetch(API + '/salesperson-aliases?sales_name=' + encodeURIComponent(ev.sales_name) + '&requester_id=' + encodeURIComponent((window.currentUser || {}).employee_id || ''), { method: 'DELETE' });
    const r = await res.json();
    if (!res.ok) { alert(r.detail || 'Failed to unlink'); return; }
    renderSalespersonLinking(document.getElementById('content'));
  } catch (e) {
    alert('Failed to unlink: ' + e);
  }
}

async function saveSpAlias(i, forcedEid) {
  const data = window._spLinkData || {};
  const u = (data.unmatched || [])[i];
  if (!u) return;
  const eid = forcedEid || (document.getElementById('sp-sel-' + i) || {}).value;
  if (!eid) { alert('Pick an employee from the dropdown first.'); return; }
  try {
    const res = await fetch(API + '/salesperson-aliases', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sales_name: u.sales_name, employee_id: eid, requester_id: (window.currentUser || {}).employee_id }),
    });
    const r = await res.json();
    if (!res.ok) { alert(r.detail || 'Failed to link'); return; }
    renderSalespersonLinking(document.getElementById('content'));
  } catch (e) {
    alert('Failed to link: ' + e);
  }
}

function toggleSpResigned() {
  window._spShowResigned = !window._spShowResigned;
  const data = window._spLinkData;
  const c = document.getElementById('content');
  if (data && c) c.innerHTML = spLinkingHTML(data);
}

async function deleteSpAlias(i, src) {
  const data = window._spLinkData || {};
  const list = src === 'resigned' ? (data.resigned_aliases || []) : (data.aliases || []);
  const a = list[i];
  if (!a) return;
  if (!confirm('Unlink "' + a.sales_name + '"?')) return;
  try {
    const res = await fetch(API + '/salesperson-aliases?sales_name=' + encodeURIComponent(a.sales_name) + '&requester_id=' + encodeURIComponent((window.currentUser || {}).employee_id || ''), { method: 'DELETE' });
    const r = await res.json();
    if (!res.ok) { alert(r.detail || 'Failed to unlink'); return; }
    renderSalespersonLinking(document.getElementById('content'));
  } catch (e) {
    alert('Failed to unlink: ' + e);
  }
}
