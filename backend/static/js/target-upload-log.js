/* pt.540 — Target uploads: preview every store's yearly / YTD / MTD before saving + Target Change Log (restore / undo). */
(function () {
  const MON = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const esc = (v) => String(v ?? '').replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));
  const num = (v) => (v === null || v === undefined) ? '—' : Math.round(v).toLocaleString('en-US');
  const same = (a, b) => Math.round(a || 0) === Math.round(b || 0) && (a === null) === (b === null);
  const uaeTime = (iso) => {
    const d = new Date(iso); if (isNaN(d)) return iso || '';
    const u = new Date(d.getTime() + 4 * 3600 * 1000), p = (x) => String(x).padStart(2, '0');
    return `${p(u.getUTCDate())}/${p(u.getUTCMonth() + 1)}/${u.getUTCFullYear()} ${p(u.getUTCHours())}:${p(u.getUTCMinutes())}`;
  };

  function css() {
    if (document.getElementById('tul-css')) return;
    const s = document.createElement('style');
    s.id = 'tul-css';
    s.textContent = `
      .tul-back{position:fixed;inset:0;background:rgba(17,24,39,.55);display:flex;align-items:center;justify-content:center;z-index:10060;padding:18px;animation:tulFade .18s ease-out}
      .tul-box{background:#fff;border-radius:14px;width:100%;max-width:1040px;max-height:90vh;display:flex;flex-direction:column;box-shadow:0 24px 70px rgba(0,0,0,.32);animation:tulRise .22s ease-out}
      .tul-head{padding:18px 22px 12px;border-bottom:1px solid #F3E3E8}
      .tul-kicker{font-size:10px;font-weight:800;letter-spacing:1.2px;color:#C04365}
      .tul-title{font-size:18px;font-weight:700;color:#111827;margin-top:2px}
      .tul-sub{font-size:12px;color:#6B7280;margin-top:4px;line-height:1.5}
      .tul-body{padding:12px 22px;overflow:auto}
      .tul-foot{padding:12px 22px 16px;border-top:1px solid #F3E3E8;display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap;align-items:center}
      .tul-btn{padding:8px 16px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;border:1px solid #D1D5DB;background:#fff;color:#374151;transition:background-color .15s,transform .15s}
      .tul-btn:hover{transform:translateY(-1px)} .tul-btn:disabled{opacity:.6;cursor:wait;transform:none}
      .tul-btn.pri{background:#C04365;border-color:#C04365;color:#fff} .tul-btn.pri:hover{background:#A8304F}
      .tul-btn.warn{color:#9A3412;border-color:#FDBA74} .tul-btn.warn:hover{background:#FFF7ED}
      table.tul-t{width:100%;border-collapse:collapse;font-size:12px}
      .tul-t th{position:sticky;top:0;background:#FDF2F4;color:#6B1D33;font-weight:700;padding:7px 8px;text-align:right;border-bottom:1px solid #F3C3D0;white-space:nowrap}
      .tul-t th.l,.tul-t td.l{text-align:left}
      .tul-t th.grp{text-align:center;background:#F9E1E8}
      .tul-t td{padding:7px 8px;border-bottom:1px solid #F1F5F9;text-align:right;vertical-align:top;white-space:nowrap;font-variant-numeric:tabular-nums}
      .tul-t tr.chg td{background:#FFFBEB} .tul-t tr.chg td.l{border-left:3px solid #F59E0B}
      .tul-old{color:#9CA3AF;text-decoration:line-through;font-size:11px} .tul-new{color:#111827;font-weight:700}
      .tul-d{font-size:10px;font-weight:700} .tul-d.up{color:#15803D} .tul-d.down{color:#B91C1C}
      .tul-pill{display:inline-block;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;margin-left:6px}
      .tul-pill.c{background:#FEF3C7;color:#92400E} .tul-pill.s{background:#F1F5F9;color:#64748B}
      .tul-note{padding:8px 12px;border-radius:8px;font-size:12px;line-height:1.5;margin-bottom:10px}
      .tul-note.w{background:#FEF3C7;border:1px solid #FCD34D;color:#92400E} .tul-note.i{background:#EFF6FF;border:1px solid #BFDBFE;color:#1E3A8A}
      .tul-entry{border:1px solid #F1E4E8;border-radius:10px;padding:12px 14px;margin-bottom:10px;transition:border-color .15s}
      .tul-entry:hover{border-color:#E7B6C4}
      .tul-badge{display:inline-block;padding:2px 8px;border-radius:6px;font-size:10px;font-weight:800;letter-spacing:.5px}
      .tul-badge.upload{background:#FDF2F4;color:#C04365} .tul-badge.restore{background:#ECFDF5;color:#047857} .tul-badge.undo{background:#FFF7ED;color:#C2410C}
      @keyframes tulFade{from{opacity:0}to{opacity:1}} @keyframes tulRise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}`;
    document.head.appendChild(s);
  }

  function cell(o, n) {
    if (same(o, n)) return `<td>${num(n)}</td>`;
    const d = (n || 0) - (o || 0);
    return `<td><div class="tul-old">${num(o)}</div><div class="tul-new">${num(n)}</div><div class="tul-d ${d >= 0 ? 'up' : 'down'}">${d >= 0 ? '+' : ''}${num(d)}</div></td>`;
  }

  function storesTable(stores, asOf, testid) {
    if (!stores || !stores.length) return '<div class="tul-note i">No store figures in this file.</div>';
    const multiYear = new Set(stores.map(s => s.year)).size > 1;
    const m = asOf && asOf.month ? MON[asOf.month] : '';
    const rows = [...stores].sort((a, b) => (b.changed - a.changed) || a.store.localeCompare(b.store));
    let h = `<table class="tul-t" data-testid="${testid}"><thead><tr><th class="l" rowspan="2">Store</th><th class="grp" colspan="3">Sales target (AED)</th><th class="grp" colspan="3">GP target (AED)</th></tr>
      <tr><th>Yearly</th><th>YTD${m ? ` (Jan–${m})` : ''}</th><th>MTD${m ? ` (${m})` : ''}</th><th>Yearly</th><th>YTD</th><th>MTD</th></tr></thead><tbody>`;
    rows.forEach((r, i) => {
      h += `<tr class="${r.changed ? 'chg' : ''}" data-testid="${testid}-row-${i}"><td class="l"><b>${esc(r.store)}</b>${multiYear ? ` · ${r.year}` : ''}` +
        `<span class="tul-pill ${r.changed ? 'c' : 's'}">${r.changed ? 'Changes' : 'Same'}</span></td>`;
      ['sales', 'gp'].forEach(mt => ['year', 'ytd', 'mtd'].forEach(w => { h += cell(r.old[mt][w], r.new[mt][w]); }));
      h += '</tr>';
    });
    return h + '</tbody></table>';
  }

  function warningsHtml(d) {
    const items = [];
    (d.warnings || []).forEach(w => items.push(typeof w === 'string' ? w : (w.message || '')));
    (d.errors || []).forEach(e => items.push(String(e)));
    if (d.warning) items.push(d.warning);
    if (!items.length) return '';
    const shown = items.slice(0, 8).map(x => '• ' + esc(x)).join('<br>');
    return `<div class="tul-note w" data-testid="tul-preview-warnings"><b>${items.length} thing(s) to check</b><br>${shown}${items.length > 8 ? `<br>… ${items.length - 8} more` : ''}</div>`;
  }

  // Shows the old → new figures and resolves true (Save) / false (Cancel).
  window.tulConfirmPreview = function (data, opts) {
    css();
    opts = opts || {};
    return new Promise(resolve => {
      const total = (data.stores || []).length, changed = data.changed_stores || 0;
      const asOf = data.as_of || {};
      const back = document.createElement('div');
      back.className = 'tul-back';
      back.setAttribute('data-testid', 'tul-preview-modal');
      back.innerHTML = `<div class="tul-box">
        <div class="tul-head"><div class="tul-kicker">${esc(opts.kicker || 'PREVIEW · NOTHING SAVED YET')}</div>
          <div class="tul-title">${esc(opts.title || 'Check the new targets before saving')}</div>
          <div class="tul-sub">${opts.file ? `<b>${esc(opts.file)}</b> · ` : ''}<span data-testid="tul-preview-summary">${changed} of ${total} store(s) change</span> · YTD and MTD as of ${esc(asOf.date || '')}. Changed stores are highlighted; the struck-out figure is today's target.</div></div>
        <div class="tul-body">${opts.note ? `<div class="tul-note i" data-testid="tul-preview-note">${esc(opts.note)}</div>` : ''}${warningsHtml(data)}${(data.helper_columns_ignored || []).length ? `<div class="tul-note i" style="background:#F8FAFC;border-color:#E2E8F0;color:#475569" data-testid="tul-preview-helper-cols">Extra columns skipped (not stores, nothing wrong): <b>${esc(data.helper_columns_ignored.join(', '))}</b></div>` : ''}${(data.stores_not_in_file || []).length ? `<div class="tul-note i" data-testid="tul-preview-not-in-file">Not in this file — their current targets are kept as they are: <b>${esc(data.stores_not_in_file.join(', '))}</b></div>` : ''}${changed ? '' : '<div class="tul-note i" data-testid="tul-preview-nochange">Nothing changes for any store — saving keeps the same figures.</div>'}${storesTable(data.stores, asOf, 'tul-preview-table')}</div>
        <div class="tul-foot"><button class="tul-btn" data-testid="tul-preview-cancel">Cancel</button>
          <button class="tul-btn pri" data-testid="tul-preview-save">${esc(opts.saveLabel || 'Save these targets')}</button></div></div>`;
      const done = (v) => { back.remove(); resolve(v); };
      back.querySelector('[data-testid="tul-preview-cancel"]').onclick = () => done(false);
      back.querySelector('[data-testid="tul-preview-save"]').onclick = () => done(true);
      document.body.appendChild(back);
    });
  };

  // POST the file with ?preview=true, show the preview, then POST for real only if the user presses Save.
  // Returns {cancelled:true} | {res, data} of the real upload.
  window.tulUploadWithPreview = async function (url, formData, opts) {
    const pUrl = url + (url.includes('?') ? '&' : '?') + 'preview=true';
    const pr = await fetch(pUrl, { method: 'POST', body: formData });
    const pd = await pr.json().catch(() => ({}));
    if (!pr.ok) return { res: pr, data: pd };
    if (!(await window.tulConfirmPreview(pd, opts))) return { cancelled: true };
    if (opts && opts.onSaving) opts.onSaving();
    const res = await fetch(url, { method: 'POST', body: formData });
    return { res, data: await res.json().catch(() => ({})) };
  };

  const _access = {};  // per signed-in employee — a logout / login on the same tab re-checks
  window.tulInitLogButtons = async function () {
    const uid = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || '';
    if (!(uid in _access)) {
      try { const r = await fetch(API + '/target-upload-log/access'); _access[uid] = r.ok ? !!(await r.json()).allowed : false; } catch (e) { _access[uid] = false; }
    }
    document.querySelectorAll('.tul-log-btn').forEach(b => { b.style.display = _access[uid] ? '' : 'none'; });
  };

  const ACTION = { upload: 'UPLOAD', restore: 'RESTORED', undo: 'UNDONE' };

  function entryHtml(e, i) {
    const what = e.action === 'upload' ? '' : ` <span style="color:#6B7280">(${e.action === 'undo' ? 'figures from before' : 'figures of'} ${esc(e.restored_from || '')})</span>`;
    return `<div class="tul-entry" data-testid="tul-entry-${i}">
      <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:flex-start">
        <div><span class="tul-badge ${esc(e.action)}">${ACTION[e.action] || esc(e.action)}</span>
          <b style="margin-left:6px;color:#111827">${esc(e.kind_label)}</b>${what}
          <div class="tul-sub">${esc(uaeTime(e.at))} · by <b>${esc(e.by_name || e.by_id || '—')}</b>${e.by_id ? ` (${esc(e.by_id)})` : ''}${e.file_name ? ` · ${esc(e.file_name)}` : ''} · <span data-testid="tul-entry-${i}-changed">${e.changed_stores || 0} store(s) changed</span> · ${esc(e.log_id)}</div></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button class="tul-btn" data-testid="tul-entry-${i}-toggle" onclick="tulToggleEntry(${i})">Show figures</button>
          <button class="tul-btn pri" data-testid="tul-entry-${i}-restore" onclick="tulRestore('${esc(e.log_id)}','after')" title="Make the figures saved by this entry live again">Restore these targets</button>
          <button class="tul-btn warn" data-testid="tul-entry-${i}-undo" onclick="tulRestore('${esc(e.log_id)}','before')" title="Put back the figures that were live just before this entry">Undo (put back old)</button>
        </div></div>
      <div id="tul-entry-body-${i}" style="display:none;margin-top:10px">${storesTable(e.stores, null, 'tul-entry-' + i + '-table')}</div></div>`;
  }

  window.tulToggleEntry = function (i) {
    const el = document.getElementById('tul-entry-body-' + i);
    const btn = document.querySelector(`[data-testid="tul-entry-${i}-toggle"]`);
    if (!el) return;
    const show = el.style.display === 'none';
    el.style.display = show ? 'block' : 'none';
    if (btn) btn.textContent = show ? 'Hide figures' : 'Show figures';
  };

  async function loadLog() {
    const body = document.getElementById('tul-log-body');
    if (!body) return;
    body.innerHTML = '<div class="tul-sub"><i class="fa fa-spinner fa-spin"></i> Loading…</div>';
    try {
      const r = await fetch(API + '/target-upload-log?limit=100');
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || 'Could not load');
      body.innerHTML = (d.entries || []).length
        ? d.entries.map(entryHtml).join('')
        : '<div class="tul-note i" data-testid="tul-log-empty">No target uploads recorded yet. Every upload from now on appears here with the old and new figures.</div>';
    } catch (e) {
      body.innerHTML = `<div class="tul-note w">${esc(e.message)}</div>`;
    }
  }

  window.openTargetChangeLog = function () {
    css();
    const old = document.getElementById('tul-log-modal');
    if (old) old.remove();
    const back = document.createElement('div');
    back.className = 'tul-back';
    back.id = 'tul-log-modal';
    back.setAttribute('data-testid', 'tul-log-modal');
    back.innerHTML = `<div class="tul-box">
      <div class="tul-head" style="display:flex;justify-content:space-between;gap:10px"><div><div class="tul-kicker">TARGETS</div>
        <div class="tul-title">Target Change Log</div>
        <div class="tul-sub">Every target upload with each store's old vs new yearly / YTD / MTD. Restore or undo shows a preview first — a restore is logged too, so it can be undone.</div></div>
        <button class="tul-btn" data-testid="tul-log-close" onclick="document.getElementById('tul-log-modal').remove()" style="height:34px"><i class="fa fa-times"></i></button></div>
      <div class="tul-body" id="tul-log-body"></div>
      <div class="tul-foot" id="tul-log-msg" data-testid="tul-log-msg" style="justify-content:flex-start;font-size:12px;color:#166534;min-height:20px"></div></div>`;
    document.body.appendChild(back);
    loadLog();
  };

  window.tulRestore = async function (logId, side) {
    const msg = document.getElementById('tul-log-msg');
    const base = `${API}/target-upload-log/${encodeURIComponent(logId)}/restore?side=${side}`;
    try {
      if (msg) msg.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Working out what would change…';
      const pr = await fetch(base + '&preview=true', { method: 'POST' });
      const pd = await pr.json();
      if (!pr.ok) throw new Error(pd.detail || 'Preview failed');
      if (msg) msg.innerHTML = '';
      const ok = await window.tulConfirmPreview(pd, {
        kicker: 'PREVIEW · NOTHING CHANGED YET',
        title: side === 'after' ? `Restore the targets saved by ${logId}` : `Undo ${logId} — put back the figures from before it`,
        saveLabel: side === 'after' ? 'Restore now' : 'Undo now',
        note: 'This replaces every target for the same months / year as that entry, so any change made to those months after it is replaced too. The table below shows exactly what each store will become — and this step is logged, so it can be undone.',
      });
      if (!ok) return;
      if (msg) msg.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Saving…';
      const r = await fetch(base, { method: 'POST' });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || 'Restore failed');
      if (msg) msg.innerHTML = `✔ Done — ${d.changed_stores || 0} store(s) updated (${esc(d.log_id || '')}). Dashboards show the new figures now.`;
      loadLog();
    } catch (e) {
      if (msg) msg.innerHTML = `<span style="color:#B91C1C">✗ ${esc(e.message)}</span>`;
    }
  };
})();
