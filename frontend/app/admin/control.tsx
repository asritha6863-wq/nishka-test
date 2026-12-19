import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet, Platform, Linking } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { ScreenShell } from '../../components/ui/ScreenShell';
import { useHomeAccess } from '../../hooks/useHomeAccess';
import { portalUrl } from '../../components/home/portalSections';
import UI from '../../constants/ui';
import { tr } from '../../i18n';

/** The Admin module in one place: users (create, manage, import), who may open which module, and the masters.
 *  Each line opens the screen that already does the job; every screen still checks the person's rights on the server. */
type Line = { key: string; title: string; sub: string; icon: string; route?: string; portal?: string };
const SECTIONS: { title: string; sub: string; lines: Line[] }[] = [
  { title: 'Users', sub: 'Create logins, change details, switch people off, bring in existing staff.', lines: [
    { key: 'create', title: 'Create a user', sub: 'New employee and login', icon: 'person-add-outline', route: '/hr/create-employee' },
    { key: 'manage', title: 'Manage users', sub: 'Search, edit, reset password, deactivate', icon: 'people-outline', route: '/hr/users' },
    { key: 'import', title: 'Import existing users', sub: 'Upload the staff Excel file', icon: 'cloud-upload-outline', route: '/admin/import-users' },
  ] },
  { title: 'Module access', sub: 'Who may open which module, and what they may do there.', lines: [
    { key: 'person', title: 'Access for one person', sub: 'Manage users → open the person → Permissions', icon: 'key-outline', route: '/hr/users' },
    { key: 'roles', title: 'Access by role', sub: 'Tick the modules each role may open (view / add / edit / delete)', icon: 'shield-checkmark-outline', route: '/admin/roles-permissions' },
    { key: 'hr-roles', title: 'HR roles', sub: 'Internal Controller, Recruiter, Finance Director', icon: 'ribbon-outline', route: '/hr/module-access' },
    { key: 'admin-tab', title: 'Admin tab access', sub: 'Who sees the Admin settings', icon: 'settings-outline', route: '/hr/admin-tab-access' },
    { key: 'permission-center', title: 'Permission Center', sub: 'Full matrix in the web admin portal', icon: 'grid-outline', portal: 'permission-center' },
  ] },
  { title: 'Masters', sub: 'The lists the rest of the app picks from.', lines: [
    { key: 'departments', title: 'Departments', sub: 'Add, edit, set the department head', icon: 'business-outline', route: '/hr/departments' },
    { key: 'branches', title: 'Branches / stores', sub: 'Stores, head office, their heads', icon: 'storefront-outline', route: '/hr/branches' },
    { key: 'positions', title: 'Positions', sub: 'Job titles and their grades', icon: 'list-outline', route: '/hr/position-master' },
    { key: 'master-settings', title: 'Master settings', sub: 'Designations, categories and other lists (web admin portal)', icon: 'albums-outline', portal: 'master-settings' },
    { key: 'categories', title: 'Categories', sub: 'Product categories (web admin portal)', icon: 'pricetags-outline', portal: 'categories' },
  ] },
];

export default function AdminControl() {
  const router = useRouter();
  const a = useHomeAccess();
  const open = (l: Line) => {
    if (l.route) { router.push(l.route as any); return; }
    const url = portalUrl(l.portal!);
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, 'nishka-portal');
    else Linking.openURL(url);
  };
  if (a.loaded && !a.hasModule('admin-tab')) {
    return (
      <ScreenShell title={tr('Admin')} testID="admin-control">
        <View style={s.card}><Text style={s.sub}>{tr('The Admin module is only for administrators. Ask the Super Admin for access.')}</Text></View>
      </ScreenShell>
    );
  }
  return (
    <ScreenShell title={tr('Admin')} sub={tr('Users, module access and masters')} testID="admin-control">
      {SECTIONS.map((sec) => (
        <View key={sec.title} style={s.card} testID={`admin-sec-${sec.title.replace(/\W+/g, '-').toLowerCase()}`}>
          <Text style={s.h2}>{tr(sec.title)}</Text>
          <Text style={s.sub}>{tr(sec.sub)}</Text>
          {sec.lines.map((l) => (
            <TouchableOpacity key={l.key} style={s.line} onPress={() => open(l)} testID={`admin-${l.key}`} accessibilityRole="button">
              <View style={s.icon}><Ionicons name={l.icon as any} size={20} color={UI.gold} /></View>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={s.title}>{tr(l.title)}{l.portal ? ' ↗' : ''}</Text>
                <Text style={s.lineSub} numberOfLines={2}>{tr(l.sub)}</Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={UI.muted} />
            </TouchableOpacity>
          ))}
        </View>
      ))}
    </ScreenShell>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: UI.tile, borderRadius: 16, borderWidth: 1, borderColor: UI.tileBorder, padding: 18, marginBottom: 14 },
  h2: { color: UI.ink, fontSize: 18, fontWeight: '800' },
  sub: { color: UI.muted, fontSize: 13, marginTop: 4, marginBottom: 8 },
  line: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, borderTopWidth: 1, borderTopColor: UI.tileBorder },
  icon: { width: 40, height: 40, borderRadius: 12, backgroundColor: UI.iconBox, alignItems: 'center', justifyContent: 'center' },
  title: { color: UI.ink, fontSize: 15, fontWeight: '700' },
  lineSub: { color: UI.muted, fontSize: 12.5, marginTop: 2 },
});
