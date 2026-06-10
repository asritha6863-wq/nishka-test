// Centralised date formatting helper — DD/MM/YYYY across the Admin Portal.
// Loaded before any module that needs it. Idempotent.
//
// User request (14/05/2026): "I want only DD/MM/YYYY across everywhere —
// backend, frontend, PDF, Excel, email."
//
// This file owns the WEB ADMIN PORTAL side. Anything in /app/backend/static/.
// React Native frontend has its own helper at /app/frontend/utils/dateFormat.ts.
// Backend PDF/Excel uses the Python helper in /app/backend/helpers/date_fmt.py.

(function (global) {
  function pad2(n) { return n < 10 ? '0' + n : '' + n; }

  // YYYY-MM-DD (or ISO with time) → DD/MM/YYYY. Empty / falsy → ''.
  function ddmmyyyy(value) {
    if (!value) return '';
    // Accept Date objects, ISO strings, YYYY-MM-DD, or DD/MM/YYYY (idempotent).
    if (value instanceof Date && !isNaN(value)) {
      return pad2(value.getDate()) + '/' + pad2(value.getMonth() + 1) + '/' + value.getFullYear();
    }
    const s = String(value).trim();
    if (!s) return '';
    // already DD/MM/YYYY → return as-is.
    if (/^\d{2}\/\d{2}\/\d{4}$/.test(s)) return s;
    // YYYY-MM-DD with optional time tail.
    const m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (m) return m[3] + '/' + m[2] + '/' + m[1];
    // Last-resort: parse via Date.
    const d = new Date(s);
    if (!isNaN(d)) {
      return pad2(d.getDate()) + '/' + pad2(d.getMonth() + 1) + '/' + d.getFullYear();
    }
    return s;
  }

  // ── All datetime helpers render in UAE time (Asia/Dubai, UTC+4) ──
  // Backend timestamps are stored in UTC (BSON dates, naive ISO strings, or
  // "+00:00"). We parse as UTC when no offset is present, then read the UAE
  // wall-clock. Idempotent: a value already carrying "+04:00" is respected
  // (no double shift). Root-cause fix for the "09:21 vs 13:21" 4-hour gap.
  function _parseAsUTC(value) {
    if (value instanceof Date) return isNaN(value) ? null : value;
    let s = String(value || '').trim();
    if (!s) return null;
    if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(s) && !/([zZ]|[+\-]\d{2}:?\d{2})$/.test(s)) {
      s = s.replace(' ', 'T') + 'Z';
    }
    const d = new Date(s);
    return isNaN(d) ? null : d;
  }
  function _uaeParts(d) {
    const u = new Date(d.getTime() + 4 * 3600 * 1000); // → UAE wall-clock
    return {
      dd: pad2(u.getUTCDate()), mm: pad2(u.getUTCMonth() + 1), yyyy: u.getUTCFullYear(),
      hh: pad2(u.getUTCHours()), mi: pad2(u.getUTCMinutes())
    };
  }

  // ISO/Date → "DD/MM/YYYY, HH:MM" in UAE time (audit log / "Uploaded" cols).
  function ddmmyyyyHHmm(value) {
    if (!value) return '';
    const d = _parseAsUTC(value);
    if (!d) return ddmmyyyy(value);
    const p = _uaeParts(d);
    return p.dd + '/' + p.mm + '/' + p.yyyy + ', ' + p.hh + ':' + p.mi;
  }

  // ISO/Date → "DD/MM/YYYY HH:MM" in UAE time (Created/Updated cols, CSV).
  function ddmmyyyyHHmmStr(value) {
    if (!value) return '';
    const d = _parseAsUTC(value);
    if (!d) return ddmmyyyy(value);
    const p = _uaeParts(d);
    return p.dd + '/' + p.mm + '/' + p.yyyy + ' ' + p.hh + ':' + p.mi;
  }

  // ISO/Date → "DD/MM/YYYY HH:MM GST" — explicit UAE label.
  function ddmmyyyyHHmmGST(value) {
    if (!value) return '';
    const d = _parseAsUTC(value);
    if (!d) return ddmmyyyyHHmmStr(value);
    const p = _uaeParts(d);
    return p.dd + '/' + p.mm + '/' + p.yyyy + ' ' + p.hh + ':' + p.mi + ' GST';
  }

  // Branch-name normalizer — mirrors backend helpers/branch_scope.normalize_branch
  // so the portal folds every store-name spelling/casing ("Al Karama","AL KARAMA",
  // "karama","Mussafah") to ONE canonical key ("KARAMA","MUSAFFAH"). Fixes dropdowns
  // and filters that compared an UPPERCASE users.branch_id against a title-case
  // branches.branch_id (e.g. the Employee-Edit Branch field showing blank).
  var _BRANCH_ALIAS_MAP = {
    'BARSHA': 'BARSHA', 'AL BARSHA': 'BARSHA',
    'KARAMA': 'KARAMA', 'AL KARAMA': 'KARAMA',
    'MUSAFFAH': 'MUSAFFAH', 'MUSSAFAH': 'MUSAFFAH', 'MUSSAFFAH': 'MUSAFFAH', 'MUSAFAH': 'MUSAFFAH',
    'AL MUSAFFAH': 'MUSAFFAH', 'AL MUSSAFAH': 'MUSAFFAH', 'AL MUSSAFFAH': 'MUSAFFAH',
    'HAMDAN': 'HAMDAN', 'AL HAMDAN': 'HAMDAN',
    'HEAD OFFICE': 'HO', 'HO': 'HO'
  };
  function normalizeBranch(name) {
    if (!name) return '';
    var s = String(name).trim().replace(/^al[\s-]+/i, '');
    var upper = s.toUpperCase().trim();
    if (_BRANCH_ALIAS_MAP[upper]) return _BRANCH_ALIAS_MAP[upper];
    var fullUpper = String(name).trim().toUpperCase();
    if (_BRANCH_ALIAS_MAP[fullUpper]) return _BRANCH_ALIAS_MAP[fullUpper];
    return upper;
  }

  global.fmtDate = ddmmyyyy;
  global.fmtDateTime = ddmmyyyyHHmm;
  global.fmtDateTimeStr = ddmmyyyyHHmmStr;
  global.fmtDateTimeGST = ddmmyyyyHHmmGST;
  global.normalizeBranch = normalizeBranch;
})(window);
