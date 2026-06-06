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

  // YYYY-MM-DD HH:MM:SS / ISO with time → DD/MM/YYYY, HH:MM. Used for
  // audit log / "Uploaded" columns.
  function ddmmyyyyHHmm(value) {
    if (!value) return '';
    let d;
    if (value instanceof Date) d = value;
    else d = new Date(value);
    if (isNaN(d)) return ddmmyyyy(value);
    return (
      pad2(d.getDate()) + '/' + pad2(d.getMonth() + 1) + '/' + d.getFullYear() +
      ', ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes())
    );
  }

  // Pure-string ISO → DD/MM/YYYY HH:MM (NO timezone re-parse). Use for
  // values that are already in the desired timezone (audit logs, "Created"
  // columns, CSV exports) so the displayed clock time is never shifted.
  function ddmmyyyyHHmmStr(value) {
    if (!value) return '';
    const s = String(value).trim();
    if (!s) return '';
    const m = s.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/);
    if (m) return m[3] + '/' + m[2] + '/' + m[1] + ' ' + m[4] + ':' + m[5];
    return ddmmyyyy(s);
  }

  // UTC ISO/Date → DD/MM/YYYY HH:MM GST. Backend stores timestamps in UTC
  // (datetime.now(timezone.utc)); the Nishka business runs on UAE time (GST,
  // UTC+4). Use this for any backend-stored "sent_at / created_at" so the
  // displayed clock matches the schedule's UAE fire-time (root-cause fix for
  // the "Last sent 08:00 vs scheduled 12:00" 4-hour discrepancy).
  function ddmmyyyyHHmmGST(value) {
    if (!value) return '';
    let d;
    if (value instanceof Date) {
      d = value;
    } else {
      let s = String(value).trim();
      if (!s) return '';
      // If the string carries no timezone designator, it is a UTC backend
      // timestamp → tag it as UTC so Date parses it correctly.
      if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(s) && !/([zZ]|[+\-]\d{2}:?\d{2})$/.test(s)) {
        s = s.replace(' ', 'T') + 'Z';
      }
      d = new Date(s);
    }
    if (isNaN(d)) return ddmmyyyyHHmmStr(value);
    const u = new Date(d.getTime() + 4 * 3600 * 1000); // shift to UAE (UTC+4)
    return (
      pad2(u.getUTCDate()) + '/' + pad2(u.getUTCMonth() + 1) + '/' + u.getUTCFullYear() +
      ' ' + pad2(u.getUTCHours()) + ':' + pad2(u.getUTCMinutes()) + ' GST'
    );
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
