import { api } from './api';

/** Service Desk (phase 1): support groups, availability, incident or request, first-reply time by priority, canned replies.
 *  The server checks who may do what; the app only shows the buttons it is told the person can use. */
export type MemberState = 'available' | 'away' | 'on_leave' | 'inactive';
export interface GroupMember { employee_id: string; name: string; state: MemberState; away_note?: string }
export interface SupportGroup {
  group_id: string; name: string; description?: string; categories: string[]; members: GroupMember[];
  round_robin: boolean; next_member?: string | null;
}
export type Kind = 'incident' | 'request';
export interface DeskCategory { category_id: string; name: string; types: { code: string; name: string; priority?: string; sla_hours?: number; kind: Kind }[] }
export interface SlaRow { label: string; color?: string; response_hours: number; resolution_hours: number }
export interface DeskSetup {
  groups: SupportGroup[]; categories: DeskCategory[]; sla: Record<string, SlaRow>; can_admin: boolean; can_edit_sla: boolean;
}
export interface CannedReply { reply_id: string; title: string; body: string; shared: boolean; can_edit: boolean; created_by_name?: string }

export const serviceDeskAPI = {
  setup: () => api.get<DeskSetup>('/service-desk/setup').then((r) => r.data),
  saveGroup: (g: { group_id?: string; name: string; description?: string; categories: string[]; member_ids: string[]; round_robin: boolean }) =>
    (g.group_id ? api.put(`/service-desk/groups/${g.group_id}`, g) : api.post('/service-desk/groups', g)).then((r) => r.data as SupportGroup),
  removeGroup: (id: string) => api.delete(`/service-desk/groups/${id}`).then((r) => r.data),
  setKind: (category_id: string, code: string, kind: Kind) => api.put('/service-desk/type-kind', { category_id, code, kind }).then((r) => r.data),
  setSla: (response_hours: Record<string, number>) => api.put('/service-desk/sla', { response_hours }).then((r) => r.data),
  myAvailability: () => api.get('/service-desk/my-availability').then((r) => r.data as { member: boolean; can_admin?: boolean; groups?: string[]; state?: MemberState; note?: string }),
  setAvailability: (employee_id: string, available: boolean, note = '') =>
    api.put(`/service-desk/availability/${employee_id}`, { available, note }).then((r) => r.data),
  canned: () => api.get('/service-desk/canned').then((r) => r.data as { replies: CannedReply[]; can_share: boolean }),
  saveCanned: (c: { reply_id?: string; title: string; body: string; shared?: boolean }) =>
    (c.reply_id ? api.put(`/service-desk/canned/${c.reply_id}`, c) : api.post('/service-desk/canned', c)).then((r) => r.data as CannedReply),
  removeCanned: (id: string) => api.delete(`/service-desk/canned/${id}`).then((r) => r.data),
  fillCanned: (id: string, ticket_id: string) => api.post(`/service-desk/canned/${id}/fill`, { ticket_id }).then((r) => (r.data as { text: string }).text),
};

export const errText = (e: any, fallback = 'Something went wrong') => {
  const d = e?.response?.data?.detail;
  return typeof d === 'string' ? d : fallback;
};
