# pt.398 — Module registry is the single source of truth (Permission Center · Override · Portal Access · mobile Home)

## Root causes found (22/10/2026)
1. `helpers/module_registry.py` BASE_MODULES only knew ~29 modules; mobile Home tiles such as Ask Nishka (AI), My Team,
   Unassigned Staff, Scheme Payouts, Scheme Customers, Target Audit, Profit Warnings, Form Scores, Procurement, IT Assets,
   Security Log, WhatsApp Delivery were NOT registered → not selectable in Permission Center / Override.
2. `/api/my-modules/{eid}` mapped RBAC → tile keys through a hand-written `rbac_to_mod` dict; unmapped tiles were never gated.
3. Mobile `(tabs)/index.tsx` fell back to the tile's hard-coded `roles` list for any key missing from the server answer, and
   `(tabs)/_layout.tsx` showed role tabs until permissions loaded → users with a lock-down override still saw many tiles.
4. `_PARENT_ROLLUP["branches"]` rolled up hidden API keys (`branch_view`, `branch_assign`) → Branches tile leaked.

## Fix
- Registry entries carry `mobile_key` (Home tile key) + `default_roles` (mirrors the tile's old `roles` list → no visibility
  regression for users without overrides). `scan_mobile_tiles()` parses `PLATFORM_MODULES` in index.tsx (preview only) and
  persists any unregistered tile to `module_registry` (Mongo) so prod picks it up. `SUB_FEATURE_KEYS` keeps the Sales
  sub-tiles as sub-rows of Sales Dashboard, not top-level modules. `sign` added to INFRA_IGNORE.
- `role_defaults_with_registry(role)` = DEFAULT_RBAC_PERMISSIONS[role] + registry-derived defaults (superadmin gets every
  action of every module). Used by `/my-modules`, `/user-rbac` GET/PUT (prune), and `helpers.permissions.verify_permission`.
- `/my-modules` emits every registry module under its registry key AND mobile key. Per-user override on a key is final
  (`_user_explicit`); otherwise the module's built-in rule still applies (procurement data-driven, IT-asset caps, WhatsApp
  allow-list, Compare-Branches allow-list, scheme follow-up for management, walk-ins HO hard rule).
- Mobile: strict gating — only server-granted keys render; Home cards (Spend, Security today, Delivery ticks, Escalation
  board, Leadership alerts, HR quick stats) require the matching module; empty-grid note `modules-empty`.
- Permission Center Override editor: amber `emp-perm-via-role-note` + per-row `VIA ROLE` tag for modules registered after the
  override was saved (they follow the role default until the admin presses Save).
- `scripts/pt398_lockdown_132.py` (idempotent) added `[]` for the 12 newly registered modules to Riyas 132's override → he now
  sees only Sales (view + export). Other legacy overrides were NOT touched (they are small grant-deltas, e.g. 007).
- Test: `tests/test_pt398_module_registry_coverage.py` fails if a Home tile or portal module is not surfaced.

## Semantics to remember
- Override docs are DELTAS (keys equal to the role default are pruned on save). Absent key = role default. Never treat an
  absent key as "revoked".
- Portal Access list = `get_portal_module_keys(VALID_PORTAL_MODULES)` ∪ portal.html CMD_MODULES scan (84 keys).

## Follow-up fixes after testing agent (iteration_539)
- `/user-rbac` full-access branch + `GET /permissions` + `/permissions/{role}` now use `role_defaults_with_registry` (Role
  Permissions matrix shows real per-role defaults for the new modules; 007/superadmin rows ticked).
- PUT /user-rbac no longer mirrors into legacy `employee_module_overrides` (and deletes it); DELETE clears it too;
  `has_overrides` derives from `user_rbac_overrides` only and is present in the full-access response.
- Mobile: MyRequisitionsCard needs `procurement`, LeadershipAlertsCard needs `profit-warnings`.
- Preview Safety Mode blocks DELETE /user-rbac → "Reset to Defaults" only works in production; restore in tests via PUT.
- Tests: tests/test_pt398_rbac_registry_api.py (live, RUN_LIVE_DATA=1) + tests/test_pt398_module_registry_coverage.py → 14 pass.

## pt.399 — Lock to ticked only
- `user_rbac_overrides.locked=True` → `override_permissions()` fills `[]` for every `lockable_keys()` entry not listed
  (registry rbac keys + SUB_MODULE_KEYS). Applied everywhere the override is read. PUT with `lock` omitted keeps the flag;
  `lock:false` prunes back to deltas. 132 is locked. Keep `SUB_MODULE_KEYS` in sync with UPC_SUB_MODULE_MAP (JS).

## pt.400 — data-driven rules as a layer + API gates
- `helpers/rbac_rules.data_driven_rbac(user, base)` / `apply_data_driven(user, base, explicit)`; keep in sync when adding a
  module with its own access rule — register the module AND express the rule here, never only in /my-modules.
- Order: role defaults → saved role matrix → data-driven → explicit override (locked = snapshot). `/user-rbac` PUT prunes
  against role+data-driven baseline.
- Module APIs gate on `verify_permission(eid, <rbac>, "view")`: procurement `_ctx`, escalation board, security today,
  gp-alerts, tick-board. Old app builds hide Home cards on 403.

## pt.401 — App Update Nudge (release checklist)
- When shipping client logic employees must have: bump `frontend/constants/appBuild.ts` APP_BUILD AND
  `backend/helpers/app_build.py` SERVER_APP_BUILD to the same new value (date-based `YYYY.MM.DD.n`). Older builds then see
  the banner; `legacy` = pre-pt.401 builds (no banner possible) → see Login Audit → App Builds.
- Policy editable in portal (Login Audit → App Builds & Update Nudge); store links optional.

## pt.402 — Module Audit + presets
- Bulk RBAC computations: set `helpers.rbac_prefetch.PREFETCH` ({users, roles, overrides}) around `get_my_modules` calls.
- Presets live in `helpers/rbac_presets.py`; keys must be Permission Center RBAC keys (registry rbac + sub-rows).
- ALL permission-mutating endpoints call `_require_admin(request)` — keep that when adding new ones.
