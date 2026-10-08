/* pt.338 / pt.340 — New-joiner kits (HR + IT editor) and the "what Save will raise" preview on the Add-employee form.
   Data: GET/PUT /api/procurement/joiner-kit/profiles · GET /api/procurement/joiner-kit/preview */
(function () {
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const T = '#0F6E9E';
  const S = { data: null, draft: [], dirty: false, busy: false };

  async function fetchJson(url, opts) {
    const res = await fetch(url, opts);
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    return d;
  }

  // ───────────── kits editor modal ─────────────
  async function open() {
    let modal = document.getElementById('jk-modal');
    if (!modal) {
      modal = document.createElement('div');
      modal.id = 'jk-modal';
      modal.className = 'modal';
      modal.setAttribute('data-testid', 'jk-modal');
      modal.style.cssText = 'display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9000;overflow:auto;padding:30px 16px';
      modal.innerHTML = '<div class="modal-content" style="max-width:980px;margin:0 auto;background:#fff;border-radius:12px;padding:22px 24px;position:relative"><div id="jk-body"></div></div>';
      document.body.appendChild(modal);
      modal.addEventListener('click', (e) => { if (e.target === modal) close(); });
    }
    modal.style.display = 'block';
    document.getElementById('jk-body').innerHTML = '<div style="color:#64748B;padding:30px;text-align:center">Loading kits…</div>';
    try {
      S.data = await fetchJson(API + '/procurement/joiner-kit/profiles');
      S.draft = JSON.parse(JSON.stringify(S.data.profiles || []));
      S.dirty = false;
      render();
    } catch (e) {
      document.getElementById('jk-body').innerHTML = '<div style="color:#DC2626;padding:20px">' + esc(e.message) + '</div><button class="btn" onclick="JoinerKits.close()">Close</button>';
    }
  }
  function close() { const m = document.getElementById('jk-modal'); if (m) m.style.display = 'none'; }

  function itemName(id) { const it = (S.data.items || []).find((i) => i.item_id === id); return it ? it.name : id; }
  function itemPrice(id) { const it = (S.data.items || []).find((i) => i.item_id === id); return it ? Number(it.default_price || 0) : 0; }
  function kitTotal(p) { return (p.kit || []).reduce((a, k) => a + Number(k.qty || 1) * itemPrice(k.item_id), 0); }
  const aed = (n) => n ? 'AED ' + Number(n).toLocaleString('en-AE', { maximumFractionDigits: 0 }) : '';

  function render() {
    const ro = !S.data.can_edit;
    const upd = S.data.updated;
    let h = '<button onclick="JoinerKits.close()" style="position:absolute;top:12px;right:14px;border:none;background:none;font-size:22px;cursor:pointer;color:#64748B" aria-label="Close" data-testid="jk-close">&times;</button>';
    h += '<h3 style="margin:0 0 4px;color:' + T + '">New-joiner kits</h3>';
    h += '<p style="font-size:12.5px;color:#475569;margin:0 0 12px;line-height:1.5">What each designation gets on day one. When HR saves a new employee, the matching kit is raised automatically — <b>hardware</b> as a requisition in HR\'s name for the joiner, <b>access steps</b> as the IT setup ticket. Designations not listed here fall back to the starter kit of their family (leadership · sales floor · HO office · IT).' + (upd && upd.at ? ' <span style="color:#94A3B8">Last saved ' + esc(String(upd.at).slice(0, 10).split('-').reverse().join('/')) + (upd.name ? ' by ' + esc(upd.name) : '') + '</span>' : '') + '</p>';
    if ((S.data.uncovered || []).length) h += '<div style="font-size:12px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;margin-bottom:12px" data-testid="jk-uncovered"><b>Not in any kit yet:</b> ' + S.data.uncovered.map(esc).join(' · ') + '</div>';
    h += '<div id="jk-list">';
    S.draft.forEach((p, i) => { h += profileHtml(p, i, ro); });
    if (!S.draft.length) h += '<div style="color:#94A3B8;font-style:italic;padding:14px" data-testid="jk-empty">No kits yet.</div>';
    h += '</div>';
    h += '<div style="display:flex;gap:8px;justify-content:space-between;align-items:center;margin-top:14px;flex-wrap:wrap">';
    h += ro ? '<span style="font-size:12px;color:#64748B" data-testid="jk-readonly">Read-only — HR, the IT head or an admin can change kits.</span>' : '<button class="btn" style="font-size:12px" onclick="JoinerKits.addProfile()" ' + (S.draft.length >= 20 ? 'disabled' : '') + ' data-testid="jk-add-profile">+ Add kit</button>';
    h += '<div style="display:flex;gap:8px"><button class="btn" onclick="JoinerKits.close()" data-testid="jk-cancel">Close</button>' + (ro ? '' : '<button class="btn btn-primary" onclick="JoinerKits.save()" ' + (!S.dirty || S.busy ? 'disabled' : '') + ' data-testid="jk-save">' + (S.busy ? 'Saving…' : 'Save kits') + '</button>') + '</div></div>';
    document.getElementById('jk-body').innerHTML = h;
  }

  function profileHtml(p, i, ro) {
    const t = 'jk-p' + i;
    const kit = p.kit || [];
    const total = kitTotal(p);
    let h = '<div style="border:1px solid #E2E8F0;border-radius:10px;padding:12px 14px;margin-bottom:10px;background:#F8FAFC" data-testid="' + t + '">';
    h += '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">';
    h += '<input value="' + esc(p.name) + '" placeholder="Kit name (e.g. Store leadership kit)" ' + (ro ? 'disabled' : '') + ' oninput="JoinerKits.set(' + i + ',\'name\',this.value)" style="flex:1;min-width:220px;font-weight:700;padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px" data-testid="' + t + '-name">';
    h += '<span style="font-size:12px;color:#64748B">' + (kit.length ? kit.length + ' item' + (kit.length === 1 ? '' : 's') + (total ? ' · ' + aed(total) : '') : 'IDs only — no hardware') + '</span>';
    if (!ro) h += '<button class="btn" style="font-size:12px;color:#DC2626" onclick="JoinerKits.removeProfile(' + i + ')" data-testid="' + t + '-remove">Remove</button>';
    h += '</div>';
    // designations
    h += '<div style="margin-top:10px"><div style="font-size:11px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:.04em">Designations</div><div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px" data-testid="' + t + '-desigs">';
    (p.designations || []).forEach((d) => { h += '<span style="background:#E0F2FE;color:#075985;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600">' + esc(d) + (ro ? '' : ' <a href="#" onclick="JoinerKits.rmDesig(' + i + ',\'' + esc(d).replace(/'/g, "\\'") + '\');return false" style="color:#075985;text-decoration:none;margin-left:3px">&times;</a>') + '</span>'; });
    if (!ro) {
      const free = (S.data.designations || []).filter((d) => !(p.designations || []).includes(d));
      h += '<select onchange="JoinerKits.addDesig(' + i + ',this.value);this.value=\'\'" style="font-size:12px;padding:3px 6px;border:1px solid #CBD5E1;border-radius:6px" data-testid="' + t + '-desig-select"><option value="">+ add designation…</option>' + free.map((d) => '<option value="' + esc(d) + '">' + esc(d) + '</option>').join('') + '</select>';
    }
    h += '</div>';
    h += '<div style="font-size:11px;color:#64748B;margin-top:4px">Roles: ' + ((p.roles || []).length ? (p.roles || []).map(esc).join(', ') : '—') + (ro ? '' : ' <input value="' + esc((p.roles || []).join(', ')) + '" placeholder="roles (comma separated, e.g. manager, director)" onchange="JoinerKits.setRoles(' + i + ',this.value)" style="font-size:11px;padding:2px 6px;border:1px solid #CBD5E1;border-radius:5px;width:260px;margin-left:6px" data-testid="' + t + '-roles">') + '</div></div>';
    // kit items
    h += '<div style="margin-top:10px"><div style="font-size:11px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:.04em">Hardware kit</div>';
    h += '<table style="width:100%;font-size:12.5px;margin-top:4px;border-collapse:collapse" data-testid="' + t + '-kit">';
    kit.forEach((k, j) => {
      h += '<tr data-testid="' + t + '-kit-' + j + '"><td style="padding:4px 0">' + esc(itemName(k.item_id)) + '</td><td style="width:90px">' + (ro ? '× ' + esc(k.qty) : '× <input type="number" min="1" max="50" value="' + esc(k.qty) + '" oninput="JoinerKits.setQty(' + i + ',' + j + ',this.value,this)" onchange="JoinerKits.setQty(' + i + ',' + j + ',this.value,this)" style="width:56px;padding:3px 6px;border:1px solid ' + (k._bad ? '#DC2626' : '#CBD5E1') + ';border-radius:5px" data-testid="' + t + '-kit-' + j + '-qty">' + (k._bad ? '<div style="font-size:10.5px;color:#DC2626" data-testid="' + t + '-kit-' + j + '-qty-error">1–50 only</div>' : '')) + '</td><td style="width:110px;text-align:right;color:#64748B">' + (itemPrice(k.item_id) ? aed(itemPrice(k.item_id) * Number(k.qty || 1)) : '') + '</td><td style="width:70px;text-align:right">' + (ro ? '' : '<a href="#" onclick="JoinerKits.rmItem(' + i + ',' + j + ');return false" style="color:#DC2626;font-size:12px" data-testid="' + t + '-kit-' + j + '-rm">remove</a>') + '</td></tr>';
    });
    if (!kit.length) h += '<tr><td colspan="4" style="padding:4px 0;color:#94A3B8;font-style:italic">No hardware — only the IT setup ticket is raised.</td></tr>';
    h += '</table>';
    if (!ro) {
      const groups = {};
      (S.data.items || []).forEach((it) => { (groups[it.category || 'other'] = groups[it.category || 'other'] || []).push(it); });
      h += '<div style="display:flex;gap:6px;align-items:center;margin-top:6px"><select id="' + t + '-pick" style="flex:1;font-size:12px;padding:4px 6px;border:1px solid #CBD5E1;border-radius:6px" data-testid="' + t + '-item-select"><option value="">Add a catalogue item…</option>' + Object.keys(groups).sort((a, b) => (a === 'it' ? -1 : b === 'it' ? 1 : a.localeCompare(b))).map((g) => '<optgroup label="' + esc(g.toUpperCase()) + '">' + groups[g].map((it) => '<option value="' + it.item_id + '">' + esc(it.name) + (it.default_price ? ' — ' + aed(it.default_price) : '') + '</option>').join('') + '</optgroup>').join('') + '</select>';
      h += '<input id="' + t + '-qty" type="number" min="1" max="50" value="1" style="width:60px;padding:4px 6px;border:1px solid #CBD5E1;border-radius:6px" data-testid="' + t + '-item-qty"><button class="btn" style="font-size:12px" onclick="JoinerKits.addItem(' + i + ')" data-testid="' + t + '-item-add">Add</button></div>';
    }
    h += '</div>';
    // steps
    h += '<div style="margin-top:10px"><div style="font-size:11px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:.04em">Access steps for IT (one per line)</div>';
    h += ro ? '<ul style="margin:4px 0 0 18px;font-size:12.5px;color:#334155">' + (p.steps || []).map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      : '<textarea rows="' + Math.max(3, (p.steps || []).length + 1) + '" onchange="JoinerKits.setSteps(' + i + ',this.value)" style="width:100%;font-size:12.5px;padding:6px 8px;border:1px solid #CBD5E1;border-radius:6px;margin-top:4px;font-family:inherit" data-testid="' + t + '-steps">' + esc((p.steps || []).join('\n')) + '</textarea>';
    h += '</div></div>';
    return h;
  }

  const mark = () => { S.dirty = true; render(); };
  function set(i, k, v) { S.draft[i][k] = v; S.dirty = true; const b = document.querySelector('[data-testid="jk-save"]'); if (b) b.disabled = false; }
  function setRoles(i, v) { S.draft[i].roles = String(v || '').split(',').map((x) => x.trim().toLowerCase()).filter(Boolean); mark(); }
  function addDesig(i, d) { if (!d) return; S.draft[i].designations = Array.from(new Set([...(S.draft[i].designations || []), d])).sort(); mark(); }
  function rmDesig(i, d) { S.draft[i].designations = (S.draft[i].designations || []).filter((x) => x !== d); mark(); }
  function setQty(i, j, v, el) {
    // no full re-render here (keeps the caret in the box); Save is blocked while a quantity is out of range
    const n = Number(v);
    const bad = !(v !== '' && Number.isFinite(n) && n >= 1 && n <= 50);
    S.draft[i].kit[j].qty = bad ? v : n;
    S.draft[i].kit[j]._bad = bad;
    S.dirty = true;
    if (el) { el.style.borderColor = bad ? '#DC2626' : '#CBD5E1'; let err = el.parentElement.querySelector('[data-testid$="-qty-error"]'); if (bad && !err) { err = document.createElement('div'); err.style.cssText = 'font-size:10.5px;color:#DC2626'; err.setAttribute('data-testid', 'jk-p' + i + '-kit-' + j + '-qty-error'); err.textContent = '1–50 only'; el.parentElement.appendChild(err); } else if (!bad && err) err.remove(); }
    const b = document.querySelector('[data-testid="jk-save"]'); if (b) b.disabled = false;
  }
  function rmItem(i, j) { S.draft[i].kit.splice(j, 1); mark(); }
  function addItem(i) {
    const pick = document.getElementById('jk-p' + i + '-pick'); const qty = document.getElementById('jk-p' + i + '-qty');
    if (!pick || !pick.value) return;
    const q = Math.max(1, Math.min(50, Number(qty && qty.value) || 1));
    S.draft[i].kit = [...(S.draft[i].kit || []).filter((k) => k.item_id !== pick.value), { item_id: pick.value, qty: q }];
    mark();
  }
  function setSteps(i, v) { S.draft[i].steps = String(v || '').split('\n').map((x) => x.trim()).filter(Boolean).slice(0, 15); mark(); }
  function addProfile() { S.draft.push({ name: '', designations: [], roles: [], steps: ['Nishka One login — default password set, WhatsApp number verified'], kit: [] }); mark(); }
  function removeProfile(i) { if (!confirm('Remove this kit? Designations in it fall back to their family starter kit.')) return; S.draft.splice(i, 1); mark(); }
  async function save() {
    const bad = S.draft.find((p) => (p.kit || []).some((k) => k._bad));
    if (bad) { alert('Kit "' + (bad.name || 'untitled') + '": quantities must be 1–50.'); return; }
    S.busy = true; render();
    try {
      const body = { role_profiles: S.draft.map((p) => ({ profile_id: p.profile_id || null, name: p.name, designations: p.designations || [], roles: p.roles || [], steps: p.steps || [], kit: (p.kit || []).map((k) => ({ item_id: k.item_id, qty: k.qty })) })) };
      S.data = await fetchJson(API + '/procurement/joiner-kit/profiles', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      S.draft = JSON.parse(JSON.stringify(S.data.profiles || [])); S.dirty = false;
      if (typeof showToast === 'function') showToast('New-joiner kits saved', 'success'); else alert('New-joiner kits saved');
    } catch (e) { alert('Could not save: ' + e.message); }
    finally { S.busy = false; render(); }
  }

  // ───────────── preview on the Add-employee form ─────────────
  let _pt = null;
  let _seq = 0;
  function previewHtml() {
    return '<div id="emp-joiner-preview" data-testid="emp-joiner-preview" style="margin:6px 0 10px;border:1px solid #BAE6FD;background:#F0F9FF;border-radius:10px;padding:10px 12px">'
      + '<div style="display:flex;justify-content:space-between;gap:10px;align-items:center;flex-wrap:wrap"><div style="font-size:12px;font-weight:800;color:' + T + '">🧰 On Save, Nishka One will raise…</div>'
      + '<label style="font-size:12px;display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="emp-raise_joiner_kit" checked data-testid="emp-raise-joiner-kit"> Raise the kit automatically on save</label></div>'
      + '<div id="emp-joiner-preview-body" data-testid="emp-joiner-preview-body" style="font-size:12.5px;color:#334155;margin-top:6px;line-height:1.5">Pick a role / designation to see what will be raised.</div>'
      + '<div style="margin-top:6px"><a href="#" onclick="JoinerKits.open();return false" style="font-size:12px;color:' + T + ';font-weight:700" data-testid="emp-joiner-edit-kits">Edit the kits</a></div></div>';
  }
  function bindPreview() {
    ['emp-role', 'emp-designation', 'emp-date_of_joining', 'emp-branch_id', 'emp-first_name', 'emp-last_name'].forEach((id) => {
      const el = document.getElementById(id);
      if (!el || el._jkBound) return;
      el._jkBound = true;
      el.addEventListener('change', () => { clearTimeout(_pt); refreshPreview(); });
      if (el.tagName !== 'SELECT') el.addEventListener('input', () => { clearTimeout(_pt); _pt = setTimeout(refreshPreview, 500); });
    });
    const cb = document.getElementById('emp-raise_joiner_kit');
    if (cb && !cb._jkBound) { cb._jkBound = true; cb.addEventListener('change', refreshPreview); }
    refreshPreview();
  }
  async function refreshPreview() {
    const body = document.getElementById('emp-joiner-preview-body');
    if (!body) return;
    const v = (id) => ((document.getElementById(id) || {}).value || '').trim();
    const cb = document.getElementById('emp-raise_joiner_kit');
    if (cb && !cb.checked) { body.innerHTML = '<span style="color:#92400E">Nothing will be raised — you can still raise the kit later from Procurement → New requisition → New joiner kit.</span>'; return; }
    const role = v('emp-role'), desig = v('emp-designation');
    if (!role && !desig) { body.textContent = 'Pick a role / designation to see what will be raised.'; return; }
    const name = [v('emp-first_name'), v('emp-last_name')].filter(Boolean).join(' ').toUpperCase();
    body.innerHTML = '<span style="color:#94A3B8">Checking the kit…</span>';
    const my = ++_seq;
    try {
      const q = new URLSearchParams({ role, designation: desig, start_date: v('emp-date_of_joining'), branch: v('emp-branch_id'), name });
      const d = await fetchJson(API + '/procurement/joiner-kit/preview?' + q.toString());
      if (my !== _seq) return;  // a newer selection superseded this answer
      let h = '<div data-testid="emp-joiner-preview-summary" data-outcome="' + esc(d.outcome) + '">' + esc(d.summary) + '</div>';
      if (d.profile) h += '<div style="font-size:11.5px;color:#64748B;margin-top:3px">Kit: <b>' + esc(d.profile.name) + '</b>' + (d.chain ? ' · chain: ' + esc(d.chain) : '') + '</div>';
      if ((d.lines || []).length) h += '<ul style="margin:4px 0 0 18px" data-testid="emp-joiner-preview-lines">' + d.lines.map((l) => '<li>' + esc(l.description) + ' × ' + esc(Number(l.qty) % 1 ? l.qty : Math.round(l.qty)) + (l.est_unit_price ? ' — ' + aed(l.est_unit_price * l.qty) : '') + '</li>').join('') + '</ul>';
      if ((d.steps || []).length) h += '<div style="margin-top:4px;font-size:12px"><b>IT setup steps:</b> ' + d.steps.map(esc).join(' · ') + '</div>';
      body.innerHTML = h;
    } catch (e) { if (my === _seq) body.innerHTML = '<span style="color:#DC2626">Could not load the preview: ' + esc(e.message) + '</span>'; }
  }

  window.JoinerKits = { open, close, set, setRoles, addDesig, rmDesig, setQty, rmItem, addItem, setSteps, addProfile, removeProfile, save, previewHtml, bindPreview, refreshPreview };
})();
