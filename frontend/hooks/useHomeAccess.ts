/** What this person may open from Home and the module pages: the server's module answer (shared, cached store), the Internal Control
 *  capability, the Admin-tab allow-list and the admin-portal pages — the same rules the old Home, sidebar and tab bar used. */
import { useEffect, useMemo, useState } from 'react';
import { useAuthStore } from '../store/authStore';
import { useModulesStore } from '../store/modulesStore';
import { api } from '../services/api';
import { icApi } from '../services/icApi';
import { PLATFORM_MODULES, PlatformModule, allowedModules } from '../constants/platformModules';
import { MODULE_GROUPS, ModuleGroup, TILE_LABEL } from '../constants/moduleGroups';
import { PortalAccess, loadPortalAccess, visiblePortalGroups } from '../components/home/portalSections';
import { hrApi, HrAccess } from '../services/hrApi';

export type Entry = { key: string; title: string; label: string; description: string; icon: string; route: string };

const INTERNAL = PLATFORM_MODULES.find((m) => m.key === 'internal-control')!;

export function useHomeAccess() {
  const user = useAuthStore((s) => s.user);
  const eid = String(user?.employee_id || '');
  const perms = useModulesStore((s) => s.modules);
  const loaded = useModulesStore((s) => s.loaded);
  const error = useModulesStore((s) => s.error);
  const attempt = useModulesStore((s) => s.attempt);
  const load = useModulesStore((s) => s.load);
  const [ic, setIc] = useState(false);
  const [adminIds, setAdminIds] = useState<string[]>(['007', '110']);
  const [portal, setPortal] = useState<PortalAccess | null>(null);
  const [hr, setHr] = useState<HrAccess | null>(null);

  useEffect(() => { if (eid) load(eid); }, [eid, load]);
  useEffect(() => {
    if (!eid) return;
    icApi.me().then((m: any) => setIc(!!(m?.is_ic || m?.is_viewer))).catch(() => {});
    api.get('/settings/admin-tab-access').then((r) => { const ids = r.data?.employee_ids; if (Array.isArray(ids)) setAdminIds(ids.map(String)); }).catch(() => {});
    loadPortalAccess(eid).then(setPortal).catch(() => setPortal(null));
    hrApi.me().then(setHr).catch(() => setHr(null));
  }, [eid]);

  const isSuper = String(user?.role || '').toLowerCase() === 'superadmin';
  const adminTab = isSuper || adminIds.some((id) => id.toLowerCase() === eid.toLowerCase());
  // the HR module's own rules (same as its sidebar, components/hr/HrShell.tsx); the server checks again on every screen
  const hrRule = (k: string): boolean => {
    const a = hr;
    if (!a) return false;
    const head = (a.departments_headed || []).length > 0;
    const staff = a.is_admin || a.is_hr_manager || a.is_recruiter;
    const roles = a.hr_roles || [];
    switch (k) {
      case 'hr:vacancies': return head || a.is_admin || a.is_internal_controller || a.is_chairman || a.is_hr_manager || a.is_recruiter;
      case 'hr:interviews': return head || a.is_md || a.is_chairman || a.is_admin || a.is_hr_manager || a.is_recruiter;
      case 'hr:staff': return staff;
      case 'hr:positions': return staff || head;
      case 'hr:people': return a.is_admin || a.is_hr_manager;
      case 'hr:any': return true;
      case 'hr:approvals': return a.is_admin || a.is_hr_manager || a.is_post_approver;
      case 'hr:admin': return a.is_admin;
      case 'hr:ic': return a.is_admin || a.is_internal_controller || roles.includes('senior_internal_auditor');
      case 'hr:ic-budget': return a.is_admin || a.is_internal_controller || a.is_chairman || a.is_md || head;
      case 'hr:books': return a.is_admin || a.is_internal_controller || !!a.is_accountant || a.is_chairman || a.is_md || roles.includes('senior_internal_auditor') || roles.includes('finance_director');
      case 'hr:journal': return a.is_admin || a.is_internal_controller || !!a.is_accountant;
    }
    return false;
  };
  const hasModule = (key: string) => key === 'admin-tab' ? adminTab : key.startsWith('hr:') ? hrRule(key) : !!(perms[key] ?? perms[key.replace(/-/g, '_')]);

  const modules = useMemo(() => {
    const list = loaded ? allowedModules(perms) : [];
    return ic && !list.some((m) => m.key === 'internal-control') ? [...list, INTERNAL] : list;
  }, [perms, loaded, ic]);
  const byKey = useMemo(() => Object.fromEntries(modules.map((m) => [m.key, m])), [modules]);
  const portalGroups = useMemo(() => visiblePortalGroups(portal, eid), [portal, eid]);

  /** Everything inside one group this person may open, links first, then modules (sorted as on the old Home). */
  const entriesOf = (g: ModuleGroup): Entry[] => {
    const out: Entry[] = [];
    const seen = new Set<string>();
    for (const l of g.links || []) {
      if (!hasModule(l.needs) || seen.has(l.route)) continue;
      seen.add(l.route);
      out.push({ key: l.key, title: l.title, label: l.title, description: '', icon: l.icon, route: l.route });
    }
    const mods = g.modules.map((k) => byKey[k]).filter((m): m is PlatformModule => !!m && !!m.route && !m.comingSoon).sort((a, b) => a.priority - b.priority);
    for (const m of mods) {
      if (seen.has(m.route!)) continue;
      seen.add(m.route!);
      out.push({ key: m.key, title: m.title, label: TILE_LABEL[m.key] || m.title, description: m.description, icon: m.icon, route: m.route! });
    }
    return out;
  };

  /** The groups on Home: the fixed ones that have something in them, then "More" with whatever the server granted outside them. */
  const groups = useMemo(() => {
    const covered = new Set<string>();
    const routes = new Set<string>();
    MODULE_GROUPS.forEach((g) => { g.modules.forEach((k) => covered.add(k)); (g.links || []).forEach((l) => routes.add(l.route)); });
    const visible = MODULE_GROUPS.map((g) => ({ group: g, entries: entriesOf(g) }))
      .filter(({ group, entries }) => entries.length > 0 || (group.portal && portalGroups.length > 0));
    const rest = modules.filter((m) => !covered.has(m.key) && m.route && !m.comingSoon && !routes.has(m.route));
    if (rest.length) {
      const more: ModuleGroup = { key: 'more', title: 'More', icon: 'apps-outline', modules: rest.map((m) => m.key) };
      visible.push({ group: more, entries: entriesOf(more) });
    }
    return visible;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modules, byKey, perms, adminTab, portalGroups, hr]);

  return { user, eid, perms, loaded, error, attempt, reload: () => eid && load(eid), modules, hasModule, adminTab, isSuper, portalGroups, groups, entriesOf };
}
