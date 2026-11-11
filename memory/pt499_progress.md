# pt.499 / pt.500 — in-progress notes (11/11/2026)

## pt.499 Procurement fixes (user decisions)
- Links: phone → app (/procurement/<id>), computer → portal (?page=procurement&route=/requisitions/<id>) via public
  `GET /api/procurement/open/{target}` (target = pr_id | inbox | quote-scan). `alerts.pr_link/inbox_link/quote_scan_link`. DONE
- Budget step → requester's department head (HO: Departments-master HOD; store: store Director; never requester → their
  director/manager). Stored per PR as `budget_approver_ids` at submit; `_can_act`, `_inbox_filter`, `stage_approvers` honour it;
  legacy PRs keep settings/COO fallback. Skip budget when the same person already approves an earlier stage.
- PO-pending escalation + PO-copy final reminder: `alerts.po_escalation_people` = category owners + requester dept head +
  settings.aging_cc_ids (007). No more hard-coded Vibin 006. DONE
- Packaging & Display stays with Vibin (user).
- Duplicate quotation (same supplier + quote ref) on an open request or a live PO → BLOCK (409) at create_from_scan;
  GET scan shows `already_used` banner (SPA QuoteScan.jsx + app quote-scan.tsx).
- Auto-PO kept; on PO cancel → `alerts.notify_po_cancelled` tells everyone notified since PO creation + requester + creator
  (+ supplier if PO was e-mailed / WhatsApp'd). DONE (function) — hook in cancel_po pending.
- Facts: VBS quote VBSMS/2026-27/PI/3 scanned 3× → PR-0148/PO-0001 (cancelled), PR-0149/PO-0002 (live, emailed, supplier
  confirmed), PR-0150/PO-0003 (auto, cancelled 11/11 'TESTING'). PR-0150 is still 'approved' → PO-pending nudges from 12/11.

## pt.500 (next)
- Daily Sales delivery card: show the SALES date (yesterday) not today.
- Home cards Daily Sales ticks, Security today, Escalation board, Leadership alerts → only 007 + superadmin account.
- Spend / budget visibility per category: all = 007, superadmin, Finance & Accounts dept, Chairman (001), MD (002);
  others = categories they head / PO-own / validate + named viewers (Settings, per category): diamond 114, gold 058,
  packaging 016, uniforms 110, marketing → MARKETING dept staff. Vibin via owner of packaging/gold/diamond.

## pt.500 DONE (11/11/2026) — see PRD.md top entry. Pending owner decisions: cancel duplicate PR-2026-0150? correct PR-2026-0087 ERP PO number "PO" → 26PO00024?
