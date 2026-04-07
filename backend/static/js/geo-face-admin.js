// ============ BRANCH GPS LOCATIONS ============
async function renderBranchLocations(container) {
  container.innerHTML = '<h2>Branch GPS Locations</h2><p>Loading...</p>';
  try {
    const res = await fetch(API+'/admin/branch-locations');
    const data = await res.json();
    const locations = data.locations || [];
    
    let html = '<h2>Branch GPS Locations</h2>';
    html += '<p style="color:#666;margin-bottom:16px;">Set GPS coordinates and geofence radius for each branch. Employees must be within the radius to check in.</p>';
    
    // Add form
    html += '<div class="card" style="margin-bottom:24px;padding:20px;">';
    html += '<h3 style="margin:0 0 12px;">Add / Update Branch Location</h3>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr auto;gap:12px;align-items:end;">';
    html += '<div><label style="font-size:12px;font-weight:600;">Branch Name</label><input id="bl-name" placeholder="e.g. KARAMA" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;">Latitude</label><input id="bl-lat" type="number" step="any" placeholder="25.2485" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;">Longitude</label><input id="bl-lng" type="number" step="any" placeholder="55.3095" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;">Radius (m)</label><input id="bl-radius" type="number" value="200" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;"></div>';
    html += '<button onclick="saveBranchLocation()" style="padding:8px 20px;background:#2563EB;color:#fff;border:none;border-radius:6px;cursor:pointer;height:38px;">Save</button>';
    html += '</div></div>';
    
    // Table
    html += '<div class="card" style="padding:20px;">';
    html += '<table style="width:100%;border-collapse:collapse;">';
    html += '<thead><tr style="border-bottom:2px solid #e5e7eb;"><th style="text-align:left;padding:10px;">Branch</th><th style="text-align:left;padding:10px;">Latitude</th><th style="text-align:left;padding:10px;">Longitude</th><th style="text-align:left;padding:10px;">Radius (m)</th><th style="text-align:left;padding:10px;">Actions</th></tr></thead><tbody>';
    
    if (locations.length === 0) {
      html += '<tr><td colspan="5" style="padding:20px;text-align:center;color:#999;">No branch locations configured yet.</td></tr>';
    }
    
    for (const loc of locations) {
      html += `<tr style="border-bottom:1px solid #f0f0f0;">`;
      html += `<td style="padding:10px;font-weight:600;">${loc.branch_name}</td>`;
      html += `<td style="padding:10px;">${loc.latitude}</td>`;
      html += `<td style="padding:10px;">${loc.longitude}</td>`;
      html += `<td style="padding:10px;">${loc.radius_meters}</td>`;
      html += `<td style="padding:10px;"><button onclick="deleteBranchLocation('${loc.branch_name}')" style="padding:4px 12px;background:#EF4444;color:#fff;border:none;border-radius:4px;cursor:pointer;">Delete</button></td>`;
      html += '</tr>';
    }
    
    html += '</tbody></table></div>';
    container.innerHTML = html;
  } catch (e) {
    container.innerHTML = `<h2>Branch GPS Locations</h2><p style="color:red;">Error: ${e.message}</p>`;
  }
}

async function saveBranchLocation() {
  const name = document.getElementById('bl-name').value.trim();
  const lat = parseFloat(document.getElementById('bl-lat').value);
  const lng = parseFloat(document.getElementById('bl-lng').value);
  const radius = parseFloat(document.getElementById('bl-radius').value) || 200;
  
  if (!name || isNaN(lat) || isNaN(lng)) {
    alert('Please fill all fields');
    return;
  }
  
  try {
    await fetch(API+'/admin/branch-locations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ branch_name: name, latitude: lat, longitude: lng, radius_meters: radius })
    });
    navigate('branch-locations');
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function deleteBranchLocation(name) {
  if (!confirm(`Delete location for ${name}?`)) return;
  try {
    await fetch(API+`/admin/branch-locations/${name}`, { method: 'DELETE' });
    navigate('branch-locations');
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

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
        
        html += `<div style="font-size:12px;color:#666;margin-bottom:12px;">Submitted: ${reg.submitted_at ? new Date(reg.submitted_at).toLocaleString() : 'N/A'}</div>`;
        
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
