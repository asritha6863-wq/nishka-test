p = '/app/backend/static/js/employees.js'
s = open(p).read()

def rep(old, new, count=1):
    global s
    assert s.count(old) == count, (s.count(old), old[:90])
    s = s.replace(old, new)

# A. Add form — employment type onchange + new status row
rep("""  html += '<div class="form-group"><label>Employment Type</label><select id="emp-employment_type"><option value="">--</option>'+(empTypes.length>0?empTypes:['FULL-TIME','PART-TIME','CONTRACT','TEMPORARY','INTERN']).map(t=>'<option value="'+t+'">'+t+'</option>').join('')+'</select></div></div>';""",
    """  html += '<div class="form-group"><label>Employment Type</label><select id="emp-employment_type" onchange="_empTypeChanged(\\'emp-\\')"><option value="">--</option>'+(empTypes.length>0?empTypes:['FULL-TIME','PART-TIME','CONTRACT','TEMPORARY','INTERN']).map(t=>'<option value="'+t+'">'+t+'</option>').join('')+'</select></div></div>';
  html += _empStatusRow('emp-', '', '');""")

# Visa expiry label ids (add + edit)
rep("""<div class="form-group"><label>Visa Expiry</label>'+_dateField('emp-visa_expiry','')+'</div></div>';""",
    """<div class="form-group"><label id="emp-visa_expiry_label">Visa Expiry</label>'+_dateField('emp-visa_expiry','')+'<div id="emp-visa_expiry_note" style="display:none;font-size:11px;color:#B45309;margin-top:3px" data-testid="emp-visa-expiry-note"><i class="fas fa-exclamation-triangle" style="margin-right:4px"></i>Required for Visit Visa (60 / 90 / 100-day validity)</div></div></div>';""")
rep("""  html += '<div class="form-row"><div class="form-group"><label>Visa Expiry</label>'+_dateField('edit-visa_expiry', u.visa_expiry_iso, true)+'</div>""",
    """  html += '<div class="form-row"><div class="form-group"><label id="edit-visa_expiry_label">Visa Expiry</label>'+_dateField('edit-visa_expiry', u.visa_expiry_iso, true)+'<div id="edit-visa_expiry_note" style="display:none;font-size:11px;color:#B45309;margin-top:3px" data-testid="edit-visa-expiry-note"><i class="fas fa-exclamation-triangle" style="margin-right:4px"></i>Required for Visit Visa (60 / 90 / 100-day validity)</div></div>""")

# B. Edit form — onchange + status row
rep("""<div class="form-group"><label>Employment Type</label><select id="edit-employment_type"><option value="">--</option>'+_empTypes.map(t=>'<option value="'+t+'"'+((u.employment_type||'').toLowerCase()===(t||'').toLowerCase()?' selected':'')+'>'+t+'</option>').join('')+'</select></div></div>';""",
    """<div class="form-group"><label>Employment Type</label><select id="edit-employment_type" onchange="_empTypeChanged(\\'edit-\\')"><option value="">--</option>'+_empTypes.map(t=>'<option value="'+t+'"'+((u.employment_type||'').toLowerCase()===(t||'').toLowerCase()?' selected':'')+'>'+t+'</option>').join('')+'</select></div></div>';
  html += _empStatusRow('edit-', u.employment_category || '', u.probation_end_date_iso || u.probation_end_date || '');""")

# C. field lists
rep("""'visa_expiry','basic_salary',""", """'visa_expiry','employment_category','probation_end_date','basic_salary',""")
rep("""'visa_expiry','visa_type','labour_id',""", """'visa_expiry','visa_type','employment_category','probation_end_date','labour_id',""")

# D. date-id lists (validation) — two occurrences of the ids array
rep("""    'labour_card_expiry','insurance_card_expiry'];
  const bad = [];""", """    'labour_card_expiry','insurance_card_expiry','probation_end_date'];
  const bad = [];""")

# E. submit guards
rep("""  const _dateLogicC = _validateDateLogic('emp-');
  if(_dateLogicC.length){ alert('Please fix these date issues:\\n• '+_dateLogicC.join('\\n• ')); return; }
""", """  const _dateLogicC = _validateDateLogic('emp-');
  if(_dateLogicC.length){ alert('Please fix these date issues:\\n• '+_dateLogicC.join('\\n• ')); return; }
  const _visaErrC = _empVisaRuleError('emp-'); if(_visaErrC){ alert(_visaErrC); return; }
""")
rep("""  const _dateLogicE = _validateDateLogic('edit-');
  if(_dateLogicE.length){ alert('Please fix these date issues:\\n• '+_dateLogicE.join('\\n• ')); return; }
""", """  const _dateLogicE = _validateDateLogic('edit-');
  if(_dateLogicE.length){ alert('Please fix these date issues:\\n• '+_dateLogicE.join('\\n• ')); return; }
  const _visaErrE = _empVisaRuleError('edit-'); if(_visaErrE){ alert(_visaErrE); return; }
""")

# F. table status cell badge
rep("""      html += '<td>'+(isActive?'<span style="color:#10B981;font-weight:600">Active</span>':'<span style="color:#EF4444;font-weight:600">Disabled</span>')+'</td>';""",
    """      html += '<td style="white-space:nowrap">'+(isActive?'<span style="color:#10B981;font-weight:600">Active</span>':'<span style="color:#EF4444;font-weight:600">Disabled</span>')+_empStatusBadge(u)+'</td>';""")

# G. view rows
rep("""      ['Employment Category', u.employment_category],""",
    """      ['Employment Status', u.employment_category],
      ['Probation Ends', (u.employment_category||'').toUpperCase()==='PROBATION' ? (window.fmtDate ? fmtDate(u.probation_end_date||'') : u.probation_end_date) : ''],""")

# H. export button + checkbox
rep("""    html += '<button class="btn" onclick="exportEmployees(\\'pdf\\')" data-testid="export-employees-pdf-btn" style="font-size:12px;background:#7A1E38;color:#fff">Export PDF</button>';""",
    """    html += '<button class="btn" onclick="exportEmployees(\\'pdf\\')" data-testid="export-employees-pdf-btn" style="font-size:12px;background:#7A1E38;color:#fff">Export PDF</button>';
    html += '<label style="font-size:12px;color:#555;display:inline-flex;align-items:center;gap:4px;cursor:pointer;margin-left:2px" title="Resigned / disabled staff are left out by default. Tick to add them on a separate Resigned sheet (Excel) / after the active list (PDF)."><input type="checkbox" id="emp-export-inactive" data-testid="export-include-inactive"> Include resigned/disabled</label>';""")

open(p, 'w').write(s)

# I. helpers appended
s2 = r"""

// ── pt.260 — Employment Status (Visit Visa / Probation / Confirmed / Notice Period) + visit-visa rule ──
var EMP_STATUS_OPTIONS = ['VISIT VISA', 'PROBATION', 'CONFIRMED', 'NOTICE PERIOD'];
function _empStatusRow(prefix, current, probationIso) {
  var cur = (current || '').toUpperCase();
  var extra = ((mastersData && mastersData.employment_category) || []).map(function (i) { return (i.value || '').toUpperCase(); })
    .filter(function (v) { return v && EMP_STATUS_OPTIONS.indexOf(v) < 0; });
  var opts = EMP_STATUS_OPTIONS.concat(extra);
  if (cur && opts.indexOf(cur) < 0) opts.push(cur);
  var h = '<div class="form-row"><div class="form-group"><label>Employment Status <span style="color:#94A3B8;font-weight:400;font-size:11px">(visit visa / probation / confirmed)</span></label>';
  h += '<select id="' + prefix + 'employment_category" data-testid="' + prefix + 'employment-status" onchange="_empStatusChanged(\'' + prefix + '\')"><option value="">--</option>' + opts.map(function (o) { return '<option value="' + o + '"' + (o === cur ? ' selected' : '') + '>' + o.charAt(0) + o.slice(1).toLowerCase() + '</option>'; }).join('') + '</select></div>';
  h += '<div class="form-group" id="' + prefix + 'probation_wrap" style="' + (cur === 'PROBATION' ? '' : 'display:none') + '"><label>Probation ends on <span style="color:#94A3B8;font-weight:400;font-size:11px">(default: joining + 6 months)</span></label>' + _dateField(prefix + 'probation_end_date', probationIso || '', true) + '</div></div>';
  return h;
}
function _empStatusBadge(u) {
  var st = (u.employment_category || '').toUpperCase();
  if (!st || st === 'CONFIRMED') return '';
  var col = st === 'PROBATION' ? '#B45309;background:#FEF3C7' : st === 'VISIT VISA' ? '#6D28D9;background:#EDE9FE' : st === 'NOTICE PERIOD' ? '#B91C1C;background:#FEE2E2' : '#475569;background:#F1F5F9';
  var extra = st === 'PROBATION' && u.probation_end_date ? ' · ends ' + (window.fmtDate ? fmtDate(u.probation_end_date) : u.probation_end_date) : '';
  return ' <span data-testid="emp-status-badge-' + u.employee_id + '" style="display:inline-block;color:' + col + ';padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;vertical-align:middle">' + st + extra + '</span>';
}
function _empTypeChanged(prefix) {
  var t = ((document.getElementById(prefix + 'employment_type') || {}).value || '').toUpperCase();
  var st = document.getElementById(prefix + 'employment_category');
  var lbl = document.getElementById(prefix + 'visa_expiry_label');
  var note = document.getElementById(prefix + 'visa_expiry_note');
  var inp = document.getElementById(prefix + 'visa_expiry');
  var isVisit = t === 'VISIT VISA';
  if (st) {
    if (isVisit) st.value = 'VISIT VISA';
    else if (st.value === 'VISIT VISA') st.value = 'PROBATION';
  }
  if (lbl) lbl.innerHTML = 'Visa Expiry' + (isVisit ? ' <span style="color:#DC2626">*</span>' : '');
  if (note) note.style.display = isVisit ? '' : 'none';
  if (inp) inp.style.borderColor = isVisit && !inp.value ? '#F59E0B' : '#F0D4DB';
  _empStatusChanged(prefix);
}
function _empStatusChanged(prefix) {
  var st = ((document.getElementById(prefix + 'employment_category') || {}).value || '').toUpperCase();
  var wrap = document.getElementById(prefix + 'probation_wrap');
  if (wrap) wrap.style.display = st === 'PROBATION' ? '' : 'none';
  if (st === 'PROBATION') {
    var pe = document.getElementById(prefix + 'probation_end_date');
    var doj = (document.getElementById(prefix + 'date_of_joining') || {}).value || '';
    var m = doj.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (pe && !pe.value && m) {
      var d = new Date(Date.UTC(+m[3], +m[2] - 1 + 6, +m[1]));
      if (d.getUTCDate() !== +m[1]) d = new Date(Date.UTC(+m[3], +m[2] + 6, 0));
      var iso = d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' + String(d.getUTCDate()).padStart(2, '0');
      pe.value = window.fmtDate ? fmtDate(iso) : iso;
      var pick = document.getElementById(prefix + 'probation_end_date_pick'); if (pick) pick.value = iso;
    }
  }
}
function _empVisaRuleError(prefix) {
  var t = ((document.getElementById(prefix + 'employment_type') || {}).value || '').toUpperCase();
  var exp = ((document.getElementById(prefix + 'visa_expiry') || {}).value || '').trim();
  if (t === 'VISIT VISA' && !exp) {
    var inp = document.getElementById(prefix + 'visa_expiry'); if (inp) { inp.style.borderColor = '#DC2626'; try { inp.focus(); } catch (e) {} }
    return 'Visa Expiry is required when Employment Type is VISIT VISA (visit visas run 60 / 90 / 100 days and must be tracked).';
  }
  var st = ((document.getElementById(prefix + 'employment_category') || {}).value || '').toUpperCase();
  if (st === 'VISIT VISA' && t && t !== 'VISIT VISA') return 'Employment Status "Visit Visa" only applies when Employment Type is VISIT VISA — choose Probation or Confirmed.';
  return '';
}
"""
s = open(p).read() + s2
open(p, 'w').write(s)
print('patched js')
