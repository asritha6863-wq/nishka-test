// ============ BRANCH GPS LOCATIONS ============
// pt.433 — map with a draggable pin + 50–150 m radius slider per store (Leaflet / OpenStreetMap, no key needed),
// store list with "No pin yet" first, address search (Nominatim) and "use my location" for HR standing in the store.
let _blMap = null, _blMarker = null, _blCircle = null, _blSel = null, _blPins = {}, _blStores = [];

function _ensureLeaflet() {
  if (window.L) return Promise.resolve();
  return new Promise((resolve, reject) => {
    if (!document.getElementById('leaflet-css')) {
      const css = document.createElement('link'); css.id = 'leaflet-css'; css.rel = 'stylesheet'; css.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'; document.head.appendChild(css);
    }
    const s = document.createElement('script'); s.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'; s.onload = () => { L.Icon.Default.prototype.options.imagePath = 'https://unpkg.com/leaflet@1.9.4/dist/images/'; resolve(); }; s.onerror = () => reject(new Error('Map library could not load')); document.head.appendChild(s);
  });
}

async function renderBranchLocations(container) {
  container.innerHTML = '<h2>Store GPS pins</h2><p>Loading...</p>';
  try {
    const [locRes, brRes] = await Promise.all([fetch(API + '/admin/branch-locations'), fetch(API + '/branches')]);
    const locations = (await locRes.json()).locations || [];
    const branches = await brRes.json();
    _blPins = {}; locations.forEach(l => { _blPins[_blKey(l.branch_name)] = l; });
    const names = new Map();
    (Array.isArray(branches) ? branches : []).forEach(b => { const k = _blKey(b.name); if (k && !names.has(k)) names.set(k, (b.name || '').toUpperCase()); });
    locations.forEach(l => { const k = _blKey(l.branch_name); if (!names.has(k)) names.set(k, l.branch_name); });
    _blStores = [...names.entries()].map(([k, name]) => ({ key: k, name, pin: _blPins[k] || null })).sort((a, b) => (a.pin ? 1 : 0) - (b.pin ? 1 : 0) || a.name.localeCompare(b.name));
    const missing = _blStores.filter(s => !s.pin).length;
    let html = '<h2 style="margin-bottom:2px">Store GPS pins</h2>';
    html += `<p style="color:#666;margin-bottom:14px" data-testid="bl-intro">Drop the pin on the store entrance and set how far away staff may stand when they punch in. ${missing ? `<b style="color:#B45309">${missing} store${missing === 1 ? '' : 's'} still without a pin.</b>` : '<b style="color:#166534">Every store has a pin.</b>'}</p>`;
    html += '<div style="display:grid;grid-template-columns:300px 1fr;gap:16px;align-items:start">';
    html += '<div class="card" style="padding:12px" data-testid="bl-store-list">';
    _blStores.forEach(s => {
      html += `<div data-testid="bl-store-${s.key}" onclick="blSelect('${s.key}')" style="padding:10px 12px;border-radius:10px;cursor:pointer;border:1px solid ${s.pin ? '#E5E7EB' : '#FDE68A'};background:${s.pin ? '#fff' : '#FFFBEB'};margin-bottom:8px" id="bl-row-${s.key}">
        <div style="font-weight:700;font-size:13.5px">${s.name}</div>
        <div style="font-size:11.5px;color:${s.pin ? '#166534' : '#B45309'}">${s.pin ? `✓ pinned · ${Math.round(s.pin.radius_meters || 50)} m radius` : 'No pin yet — tap to place one'}</div></div>`;
    });
    html += '</div>';
    html += `<div class="card" style="padding:14px">
      <div id="bl-editor-empty" data-testid="bl-editor-empty" style="color:#6b7280;font-size:13px;padding:30px;text-align:center">Pick a store on the left to place or move its pin.</div>
      <div id="bl-editor" style="display:none">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
          <div><div style="font-weight:700;font-size:16px" id="bl-title" data-testid="bl-title"></div><div style="font-size:12px;color:#6b7280" id="bl-sub"></div></div>
          <div style="display:flex;gap:8px"><button data-testid="bl-my-location" onclick="blUseMyLocation()" style="background:#fff;border:1px solid #cbd5e1;padding:7px 12px;border-radius:8px;cursor:pointer;font-size:12.5px">📍 Use my location</button>
          <button data-testid="bl-delete" id="bl-delete" onclick="blDelete()" style="background:#fff;border:1px solid #FCA5A5;color:#B91C1C;padding:7px 12px;border-radius:8px;cursor:pointer;font-size:12.5px">Remove pin</button></div>
        </div>
        <div style="display:flex;gap:8px;margin-bottom:10px"><input id="bl-search" data-testid="bl-search" placeholder="Search a mall / street / area in the UAE…" style="flex:1;padding:8px 12px;border:1px solid #d1d5db;border-radius:8px;font-size:13px" onkeydown="if(event.key==='Enter')blSearch()"><button data-testid="bl-search-btn" onclick="blSearch()" style="background:#111827;color:#fff;border:0;padding:8px 14px;border-radius:8px;cursor:pointer;font-size:12.5px">Find</button></div>
        <div id="bl-results" data-testid="bl-results" style="font-size:12.5px;margin-bottom:6px"></div>
        <div id="bl-map" data-testid="bl-map" style="height:380px;border-radius:12px;overflow:hidden;border:1px solid #e5e7eb"></div>
        <div style="display:grid;grid-template-columns:1fr 1fr 2fr;gap:12px;margin-top:12px;align-items:end">
          <div><label style="font-size:11px;font-weight:700;color:#6b7280">LATITUDE</label><input id="bl-lat" data-testid="bl-lat" type="number" step="0.000001" oninput="blFromInputs()" style="width:100%;padding:8px;border:1px solid #d1d5db;border-radius:8px"></div>
          <div><label style="font-size:11px;font-weight:700;color:#6b7280">LONGITUDE</label><input id="bl-lng" data-testid="bl-lng" type="number" step="0.000001" oninput="blFromInputs()" style="width:100%;padding:8px;border:1px solid #d1d5db;border-radius:8px"></div>
          <div><label style="font-size:11px;font-weight:700;color:#6b7280">RADIUS · <span id="bl-radius-val" data-testid="bl-radius-val">50</span> m</label><input id="bl-radius" data-testid="bl-radius" type="range" min="50" max="150" step="10" value="50" oninput="blRadius(this.value)" style="width:100%"><div style="display:flex;justify-content:space-between;font-size:10.5px;color:#9ca3af"><span>50 m · tight</span><span>150 m · mall GPS drift</span></div></div>
        </div>
        <div style="display:flex;gap:10px;align-items:center;margin-top:12px"><button data-testid="bl-save" onclick="saveBranchLocation()" style="padding:9px 22px;background:#2563EB;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:700">Save pin</button><span id="bl-msg" data-testid="bl-msg" style="font-size:12.5px;color:#166534"></span></div>
      </div></div></div>`;
    container.innerHTML = html;
    await _ensureLeaflet();
    const first = _blStores.find(s => !s.pin) || _blStores[0];
    if (first) blSelect(first.key);
  } catch (e) {
    container.innerHTML = `<h2>Store GPS pins</h2><p style="color:red;">Error: ${e.message}</p>`;
  }
}

function _blKey(n) { return String(n || '').toUpperCase().replace(/^AL[\s-]+/, '').replace(/[\s-]/g, ''); }

function blSelect(key) {
  const s = _blStores.find(x => x.key === key); if (!s) return;
  _blSel = s;
  document.querySelectorAll('[id^=bl-row-]').forEach(r => { r.style.outline = ''; });
  const row = document.getElementById('bl-row-' + key); if (row) row.style.outline = '2px solid #2563EB';
  document.getElementById('bl-editor-empty').style.display = 'none';
  document.getElementById('bl-editor').style.display = 'block';
  document.getElementById('bl-title').textContent = s.name;
  document.getElementById('bl-sub').textContent = s.pin ? `Pinned · updated ${(s.pin.updated_at || '').slice(0, 10)} — drag the pin to move it` : 'No pin yet — search the mall, use your location or drag the pin onto the entrance';
  document.getElementById('bl-delete').style.display = s.pin ? '' : 'none';
  document.getElementById('bl-msg').textContent = '';
  document.getElementById('bl-results').innerHTML = '';
  const lat = s.pin ? s.pin.latitude : 25.2048, lng = s.pin ? s.pin.longitude : 55.2708, r = s.pin ? (s.pin.radius_meters || 50) : 50;
  if (!_blMap) {
    _blMap = L.map('bl-map').setView([lat, lng], s.pin ? 17 : 10);
    // pt.489 — English map: Esri street map (bilingual, English first) + satellite with English place labels (OSM tiles were Arabic-only in the UAE)
    const esri = (svc) => `https://server.arcgisonline.com/ArcGIS/rest/services/${svc}/MapServer/tile/{z}/{y}/{x}`;
    const street = L.tileLayer(esri('World_Street_Map'), { maxZoom: 19, attribution: 'Tiles © Esri' });
    const sat = L.layerGroup([L.tileLayer(esri('World_Imagery'), { maxZoom: 19, attribution: 'Imagery © Esri' }),
      L.tileLayer(esri('Reference/World_Boundaries_and_Places'), { maxZoom: 19 })]);
    street.addTo(_blMap);
    L.control.layers({ 'Street map': street, 'Satellite': sat }, null, { position: 'topright', collapsed: false }).addTo(_blMap);
    _blMarker = L.marker([lat, lng], { draggable: true }).addTo(_blMap);
    _blCircle = L.circle([lat, lng], { radius: r, color: '#2563EB', fillOpacity: 0.12 }).addTo(_blMap);
    _blMarker.on('drag', () => { const p = _blMarker.getLatLng(); _blCircle.setLatLng(p); _blSetInputs(p.lat, p.lng); });
    _blMap.on('click', (e) => { _blMarker.setLatLng(e.latlng); _blCircle.setLatLng(e.latlng); _blSetInputs(e.latlng.lat, e.latlng.lng); });
  } else {
    _blMarker.setLatLng([lat, lng]); _blCircle.setLatLng([lat, lng]); _blCircle.setRadius(r); _blMap.setView([lat, lng], s.pin ? 17 : 10);
  }
  setTimeout(() => _blMap.invalidateSize(), 50);
  _blSetInputs(lat, lng);
  document.getElementById('bl-radius').value = Math.min(150, Math.max(50, Math.round(r)));
  document.getElementById('bl-radius-val').textContent = Math.round(r);
}

function _blSetInputs(lat, lng) { document.getElementById('bl-lat').value = Number(lat).toFixed(6); document.getElementById('bl-lng').value = Number(lng).toFixed(6); }
function blFromInputs() { const lat = parseFloat(document.getElementById('bl-lat').value), lng = parseFloat(document.getElementById('bl-lng').value); if (isNaN(lat) || isNaN(lng) || !_blMarker) return; _blMarker.setLatLng([lat, lng]); _blCircle.setLatLng([lat, lng]); _blMap.panTo([lat, lng]); }
function blRadius(v) { document.getElementById('bl-radius-val').textContent = v; if (_blCircle) _blCircle.setRadius(parseInt(v, 10)); }
function blMoveTo(lat, lng, zoom) { _blMarker.setLatLng([lat, lng]); _blCircle.setLatLng([lat, lng]); _blMap.setView([lat, lng], zoom || 17); _blSetInputs(lat, lng); }

async function blSearch() {
  const q = document.getElementById('bl-search').value.trim(); if (!q) return;
  const box = document.getElementById('bl-results'); box.textContent = 'Searching…';
  // pt.489 — Photon tolerates spelling mistakes ("MUSSFAH" → Musaffah) and answers in English; Nominatim is the fallback
  let rows = [];
  try {
    const r = await fetch(`https://photon.komoot.io/api/?q=${encodeURIComponent(q)}&lang=en&limit=8&bbox=51.6,22.6,56.4,26.1`);
    const d = await r.json();
    rows = (d.features || []).filter(f => (f.properties || {}).countrycode === 'AE').map(f => {
      const p = f.properties || {};
      const where = [p.street, p.district || p.locality, p.city, p.state].filter((v, i, a) => v && v !== p.name && a.indexOf(v) === i).join(', ');
      return { lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0], label: (p.name || p.street || q) + (where ? ' — ' + where : '') };
    }).filter((x, i, a) => a.findIndex(y => y.label === x.label) === i);
  } catch (e) { rows = []; }
  if (!rows.length) {
    try {
      const r = await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=5&countrycodes=ae&accept-language=en&q=${encodeURIComponent(q)}`, { headers: { 'Accept': 'application/json' } });
      rows = (await r.json()).map(x => ({ lat: x.lat, lon: x.lon, label: x.display_name }));
    } catch (e) { box.textContent = 'Search unavailable right now — drag the pin instead.'; return; }
  }
  if (!rows.length) { box.textContent = 'Nothing found — try the mall name or the area.'; return; }
  box.innerHTML = rows.map((x, i) => `<a href="#" data-testid="bl-result-${i}" onclick="blMoveTo(${x.lat},${x.lon},17);return false" style="display:block;padding:4px 0;color:#1d4ed8">${String(x.label).replace(/</g, '&lt;')}</a>`).join('');
}

function blUseMyLocation() {
  const msg = document.getElementById('bl-msg');
  if (!navigator.geolocation) { msg.textContent = 'This browser has no location access.'; return; }
  msg.textContent = 'Getting your position…';
  navigator.geolocation.getCurrentPosition(p => { blMoveTo(p.coords.latitude, p.coords.longitude, 18); msg.textContent = `Pin moved to your position (±${Math.round(p.coords.accuracy)} m).`; },
    () => { msg.textContent = 'Location was refused — allow it in the browser and try again.'; }, { enableHighAccuracy: true, timeout: 15000 });
}

async function saveBranchLocation() {
  if (!_blSel) return;
  const lat = parseFloat(document.getElementById('bl-lat').value), lng = parseFloat(document.getElementById('bl-lng').value), radius = parseInt(document.getElementById('bl-radius').value, 10) || 50;
  if (isNaN(lat) || isNaN(lng)) { alert('Place the pin first'); return; }
  const msg = document.getElementById('bl-msg'); msg.textContent = 'Saving…';
  try {
    const r = await fetch(API + '/admin/branch-locations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ branch_name: _blSel.name, latitude: lat, longitude: lng, radius_meters: radius }) });
    const d = await r.json();
    if (!r.ok) { msg.style.color = '#B91C1C'; msg.textContent = d.detail || 'Could not save'; return; }
    msg.style.color = '#166534'; msg.textContent = `Saved — ${_blSel.name} · ${radius} m radius.`;
    const sel = _blSel.key; _blMap = null; _blMarker = null; _blCircle = null;
    await renderBranchLocations(document.getElementById('content'));
    blSelect(sel);
    document.getElementById('bl-msg').textContent = `Saved — ${_blSel.name} · ${radius} m radius.`;
  } catch (e) { msg.textContent = 'Error: ' + e.message; }
}

async function blDelete() {
  if (!_blSel || !_blSel.pin || !confirm(`Remove the GPS pin of ${_blSel.name}? Staff there will be flagged "store pin missing" (or blocked, per the rule).`)) return;
  try {
    const r = await fetch(API + `/admin/branch-locations/${encodeURIComponent(_blSel.name)}`, { method: 'DELETE' });
    if (!r.ok) { const d = (await r.json()).detail || 'Could not remove'; const m = document.getElementById('bl-msg'); if (m) { m.style.color = '#b91c1c'; m.textContent = d; } alert(d); return; }
    _blMap = null; _blMarker = null; _blCircle = null;
    await renderBranchLocations(document.getElementById('content'));
  } catch (e) { alert('Error: ' + e.message); }
}

async function deleteBranchLocation(name) { _blSel = _blStores.find(s => s.name === name) || _blSel; return blDelete(); }

// ============ FACE REGISTRATION APPROVALS ============
async function renderFaceApprovals(container) {
  container.innerHTML = '<h2>Face Registration Approvals</h2><p>Loading...</p>';
  try {
    const res = await fetch(API+'/admin/face-registrations');
    const data = await res.json();
    const regs = data.registrations || [];
    
    let html = '<h2>Face Registration Approvals</h2>';
    html += '<p style="color:#666;margin-bottom:16px;">Review and approve/reject employee face registrations for attendance verification.</p>';
    
    // Filter tabs
    html += '<div style="display:flex;gap:8px;margin-bottom:16px;">';
    html += '<button onclick="filterFaceRegs(\'all\')" class="tab-btn active" id="face-tab-all" style="padding:6px 16px;border:1px solid #e5e7eb;border-radius:6px;cursor:pointer;background:#2563EB;color:#fff;">All</button>';
    html += '<button onclick="filterFaceRegs(\'pending\')" class="tab-btn" id="face-tab-pending" style="padding:6px 16px;border:1px solid #e5e7eb;border-radius:6px;cursor:pointer;">Pending</button>';
    html += '<button onclick="filterFaceRegs(\'approved\')" class="tab-btn" id="face-tab-approved" style="padding:6px 16px;border:1px solid #e5e7eb;border-radius:6px;cursor:pointer;">Approved</button>';
    html += '<button onclick="filterFaceRegs(\'rejected\')" class="tab-btn" id="face-tab-rejected" style="padding:6px 16px;border:1px solid #e5e7eb;border-radius:6px;cursor:pointer;">Rejected</button>';
    html += '</div>';
    
    if (regs.length === 0) {
      html += '<div class="card" style="padding:40px;text-align:center;color:#999;">No face registrations found.</div>';
    } else {
      html += '<div id="face-reg-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px;">';
      for (const reg of regs) {
        const statusColor = reg.status === 'approved' ? '#059669' : reg.status === 'rejected' ? '#DC2626' : '#D97706';
        const statusBg = reg.status === 'approved' ? '#D1FAE5' : reg.status === 'rejected' ? '#FEE2E2' : '#FEF3C7';
        
        html += `<div class="card face-reg-card" data-status="${reg.status}" style="padding:16px;border-radius:12px;">`;
        html += `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">`;
        html += `<div><strong style="font-size:15px;">${reg.employee_name}</strong><br><span style="font-size:12px;color:#666;">ID: ${reg.employee_id}</span></div>`;
        html += `<span style="padding:4px 10px;border-radius:12px;font-size:11px;font-weight:600;background:${statusBg};color:${statusColor};">${reg.status.toUpperCase()}</span>`;
        html += '</div>';
        
        // Reference image
        if (reg.reference_image) {
          html += `<div style="text-align:center;margin-bottom:12px;"><img src="${reg.reference_image}" style="max-width:200px;border-radius:8px;border:1px solid #e5e7eb;"/></div>`;
        }
        
        html += `<div style="font-size:12px;color:#666;margin-bottom:12px;">Submitted: ${reg.submitted_at ? fmtDateTimeGST(reg.submitted_at) : 'N/A'}</div>`;
        
        if (reg.status === 'pending') {
          html += '<div style="display:flex;gap:8px;">';
          html += `<button onclick="approveFaceReg('${reg.employee_id}', true)" style="flex:1;padding:8px;background:#059669;color:#fff;border:none;border-radius:6px;cursor:pointer;">Approve</button>`;
          html += `<button onclick="approveFaceReg('${reg.employee_id}', false)" style="flex:1;padding:8px;background:#DC2626;color:#fff;border:none;border-radius:6px;cursor:pointer;">Reject</button>`;
          html += '</div>';
        }
        
        if (reg.notes) {
          html += `<div style="margin-top:8px;font-size:12px;color:#666;font-style:italic;">Notes: ${reg.notes}</div>`;
        }
        
        html += '</div>';
      }
      html += '</div>';
    }
    
    container.innerHTML = html;
  } catch (e) {
    container.innerHTML = `<h2>Face Registration Approvals</h2><p style="color:red;">Error: ${e.message}</p>`;
  }
}

function filterFaceRegs(status) {
  document.querySelectorAll('.face-reg-card').forEach(card => {
    if (status === 'all' || card.dataset.status === status) {
      card.style.display = '';
    } else {
      card.style.display = 'none';
    }
  });
  // Update tab styles
  document.querySelectorAll('[id^="face-tab-"]').forEach(btn => {
    btn.style.background = '';
    btn.style.color = '';
  });
  const activeTab = document.getElementById('face-tab-' + status);
  if (activeTab) {
    activeTab.style.background = '#2563EB';
    activeTab.style.color = '#fff';
  }
}

async function approveFaceReg(employeeId, approved) {
  const action = approved ? 'approve' : 'reject';
  if (!confirm(`Are you sure you want to ${action} face registration for ${employeeId}?`)) return;
  
  const notes = approved ? '' : (prompt('Rejection reason (optional):') || '');
  
  try {
    await fetch(API+'/admin/face-approve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: employeeId, approved, notes })
    });
    navigate('face-approvals');
  } catch (e) {
    alert('Error: ' + e.message);
  }
}
