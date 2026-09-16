// pt.150 — Portal screenshot guard. Browsers/OS can't truly block screenshots,
// but we detect the common attempts (PrintScreen, print/save shortcuts,
// right-click/copy), warn the user, blur the screen, and log every attempt to
// the backend so admins get a notification. Respects the admin on/off toggle.
(function () {
  var API_BASE = ((typeof API !== 'undefined' && API) ? API : '').replace(/\/api\/?$/, '');
  var enabled = true;
  var wmOpacity = 0.11;

  function eid() {
    try { return (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) ? currentUser.employee_id : ''; } catch (e) { return ''; }
  }
  function ename() {
    try { return (typeof currentUser !== 'undefined' && currentUser && currentUser.name) ? currentUser.name : ''; } catch (e) { return ''; }
  }

  function ensureNodes() {
    if (!document.getElementById('ss-blur-overlay')) {
      var ov = document.createElement('div');
      ov.id = 'ss-blur-overlay';
      ov.setAttribute('data-testid', 'ss-blur-overlay');
      ov.style.cssText = 'position:fixed;inset:0;background:rgba(10,10,20,0.92);z-index:2147483000;display:none;align-items:center;justify-content:center;flex-direction:column;color:#fff;font-family:sans-serif;pointer-events:none';
      ov.innerHTML = '<div style="font-size:40px">🛡️</div><div style="margin-top:10px;font-weight:700;font-size:16px;letter-spacing:.5px">Protected content</div>';
      document.body.appendChild(ov);
    }
    if (!document.getElementById('ss-warn-banner')) {
      var wb = document.createElement('div');
      wb.id = 'ss-warn-banner';
      wb.setAttribute('data-testid', 'ss-warn-banner');
      wb.style.cssText = 'position:fixed;top:0;left:0;right:0;background:#B91C1C;color:#fff;z-index:2147483001;display:none;align-items:center;justify-content:center;gap:8px;padding:11px 14px;font-family:sans-serif;font-size:13px;font-weight:700;text-align:center';
      wb.innerHTML = '<span>⚠️</span><span>Screenshots are not allowed. This attempt has been logged.</span>';
      document.body.appendChild(wb);
    }
  }

  var warnT, blurT;
  function warn() {
    ensureNodes();
    var wb = document.getElementById('ss-warn-banner');
    var ov = document.getElementById('ss-blur-overlay');
    if (wb) { wb.style.display = 'flex'; clearTimeout(warnT); warnT = setTimeout(function () { wb.style.display = 'none'; }, 3500); }
    if (ov) { ov.style.display = 'flex'; clearTimeout(blurT); blurT = setTimeout(function () { ov.style.display = 'none'; }, 1000); }
  }
  function blurNow(on) {
    ensureNodes();
    var ov = document.getElementById('ss-blur-overlay');
    if (ov) ov.style.display = on ? 'flex' : 'none';
  }

  function log(method) {
    warn();
    postEvent(method);
  }

  // Silent backend log (no warning banner) — used for the best-effort
  // "possible capture" trail on focus loss.
  function postEvent(method) {
    try {
      fetch(API_BASE + '/api/security/screenshot-attempt', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ employee_id: eid(), name: ename(), method: method, platform: 'web-portal', page: location.pathname + location.hash })
      }).catch(function () {});
    } catch (e) {}
  }
  var _lastCap = 0;
  function logPossibleCapture() {
    if (!enabled || !eid()) return;
    var now = Date.now();
    if (now - _lastCap < 20000) return;   // throttle: focus loss is common
    _lastCap = now;
    postEvent('possible-capture');
  }

  // pt.275 — Focus that merely moves between the portal page and one of its
  // same-origin embedded frames (e.g. the Procurement app) is NOT a capture:
  // the browser tab still has system focus. window 'blur' fires on the parent
  // every time the user clicks inside the iframe, which used to raise the
  // "Protected content" overlay on every click and log false possible-captures.
  var EMBEDDED = (function () { try { return window.top !== window.self; } catch (e) { return true; } })();
  function focusStillInBrowser() {
    try { var td = window.top.document; if (td && td.hasFocus && td.hasFocus()) return true; } catch (e) {}
    var ae = document.activeElement;
    return !!(ae && ae.tagName === 'IFRAME');
  }
  function onWindowBlur() {
    setTimeout(function () {
      if (focusStillInBrowser()) return;
      blurNow(true);
      logPossibleCapture();
    }, 0);
  }
  function healOverlay() {
    var ov = document.getElementById('ss-blur-overlay');
    if (ov && ov.style.display !== 'none' && !document.hidden && focusStillInBrowser()) blurNow(false);
  }

  // Visible tiled watermark (ID + name + timestamp) so any leaked screenshot —
  // including OS snip tools we can't block — is traceable to the person.
  function fmtNow() {
    var d = new Date(); function p(n){ return (n < 10 ? '0' : '') + n; }
    return p(d.getDate()) + '/' + p(d.getMonth() + 1) + '/' + d.getFullYear() + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }
  function ensureWatermark() {
    var id = eid();
    var wm = document.getElementById('ss-watermark');
    if (!id) { if (wm) wm.remove(); return; }
    var label = (id + ' \u00b7 ' + (ename() || '') + ' \u00b7 ' + fmtNow()).replace(/[&<>"']/g, '');
    if (wm && wm.getAttribute('data-label') === label) return;   // unchanged → skip rebuild
    if (!wm) {
      wm = document.createElement('div');
      wm.id = 'ss-watermark';
      wm.setAttribute('data-testid', 'ss-watermark');
      wm.style.cssText = 'position:fixed;top:-25%;left:-25%;right:-25%;bottom:-25%;z-index:2147482000;pointer-events:none;overflow:hidden;display:flex;flex-wrap:wrap;align-content:flex-start;justify-content:space-around;transform:rotate(-24deg)';
      document.body.appendChild(wm);
    }
    wm.setAttribute('data-label', label);
    var cell = '<span style="width:320px;text-align:center;margin:30px 8px;font:700 11px sans-serif;letter-spacing:.5px;color:#7A7A7A;opacity:' + wmOpacity + ';white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + label + '</span>';
    var cells = ''; for (var i = 0; i < 120; i++) cells += cell;
    wm.innerHTML = cells;
  }

  function onKeyDown(e) {
    var k = (e.key || '').toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === 'p') { e.preventDefault(); log('print'); }
    else if ((e.ctrlKey || e.metaKey) && k === 's') { e.preventDefault(); log('save-page'); }
    else if ((e.ctrlKey || e.metaKey) && e.shiftKey && (k === 's' || k === '3' || k === '4' || k === '5')) { e.preventDefault(); log('screenshot-shortcut'); }
    else if (e.key === 'PrintScreen' || k === 'printscreen') { log('printscreen'); }
  }
  function onKeyUp(e) {
    if (e.key === 'PrintScreen') {
      try { if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText('').catch(function () {}); } catch (x) {}
      log('printscreen');
    }
  }
  function onCtx(e) { e.preventDefault(); log('right-click'); return false; }

  function start() {
    document.addEventListener('keydown', onKeyDown, true);
    document.addEventListener('keyup', onKeyUp, true);
    document.addEventListener('contextmenu', onCtx, true);
    var st = document.createElement('style');
    st.innerHTML = '@media print { body { display:none !important; } } body { -webkit-user-select:none; user-select:none; } input,textarea,[contenteditable] { -webkit-user-select:text; user-select:text; }';
    document.head.appendChild(st);
    // Inside an embedded frame the parent portal already owns the watermark and
    // the focus-loss overlay (both are fixed layers covering the frame) — only
    // the keyboard / right-click / print guards are needed here.
    if (EMBEDDED) return;
    window.addEventListener('blur', onWindowBlur);
    window.addEventListener('focus', function () { blurNow(false); });
    document.addEventListener('visibilitychange', function () { blurNow(document.hidden); });
    setInterval(healOverlay, 1000);
    ensureWatermark();
    setInterval(ensureWatermark, 2500);
  }

  // Honour the admin toggle, then arm.
  try {
    fetch(API_BASE + '/api/security/config').then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (d && typeof d.watermark_opacity === 'number') wmOpacity = d.watermark_opacity;
      if (d && d.screenshot_protection_enabled === false) { enabled = false; return; }
      start();
    }).catch(function () { start(); });
  } catch (e) { start(); }

  // Admin notification — surface logged attempts to admins as a dismissible toast.
  function adminToast(count, last) {
    var t = document.createElement('div');
    t.setAttribute('data-testid', 'ss-admin-toast');
    t.style.cssText = 'position:fixed;bottom:20px;right:20px;background:#1A1A2E;color:#fff;z-index:2147483002;border-radius:12px;padding:14px 16px;font-family:sans-serif;font-size:13px;box-shadow:0 8px 24px rgba(0,0,0,0.3);max-width:320px;border-left:4px solid #EF4444';
    var who = last ? ((last.name || 'Someone') + ' · ' + (last.method || '')) : 'Someone';
    t.innerHTML = '<div style="font-weight:800;margin-bottom:4px">\uD83D\uDEE1\uFE0F Screenshot attempt logged</div><div style="opacity:.85">' + count + ' attempt(s) in the last 24h. Latest: ' + who + '.</div><div style="margin-top:8px;text-align:right"><button style="background:#EF4444;border:none;color:#fff;border-radius:6px;padding:5px 12px;font-weight:700;cursor:pointer" onclick="var p=this.closest(\'[data-testid=ss-admin-toast]\');if(p)p.remove()">Dismiss</button></div>';
    document.body.appendChild(t);
    setTimeout(function () { if (t.parentNode) t.remove(); }, 15000);
  }
  function adminCheck() {
    if (!eid()) return;
    var isAdmin = false;
    try { isAdmin = !!(currentUser && (currentUser.is_admin || currentUser.role === 'superadmin' || currentUser.role === 'admin')); } catch (e) {}
    if (!isAdmin) return;
    fetch(API_BASE + '/api/security/screenshot-attempts?employee_id=' + encodeURIComponent(eid()) + '&limit=1')
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return;
        var last24 = d.last_24h || 0;
        var prev = parseInt(sessionStorage.getItem('ss_seen_count') || '-1', 10);
        if (last24 > 0 && last24 !== prev) { sessionStorage.setItem('ss_seen_count', String(last24)); adminToast(last24, (d.attempts && d.attempts[0]) || null); }
      }).catch(function () {});
  }
  if (!EMBEDDED) { setTimeout(adminCheck, 8000); setInterval(adminCheck, 300000); }
})();
