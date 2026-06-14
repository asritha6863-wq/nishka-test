import { Colors } from './Colors';

/** Format a backend ISO/UTC timestamp as DD/MM/YYYY HH:MM in UAE time. */
export const fmtGst = (iso?: string): string => {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Dubai',
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit', hour12: false,
    }).format(d).replace(',', '');
  } catch {
    return iso;
  }
};

export const STATUS_COLOR: Record<string, string> = {
  pending: Colors.warning,
  waiting: Colors.dustyLavender,
  approved: Colors.success,
  rejected: Colors.error,
  cancelled: Colors.dustyLavender,
  draft: Colors.dustyLavender,
  active: Colors.success,
  archived: Colors.dustyLavender,
  skipped: Colors.dustyLavender,
};

export const statusColor = (s?: string) => STATUS_COLOR[(s || '').toLowerCase()] || Colors.dustyLavender;

export const prettyRole = (r?: string) =>
  (r || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());

export interface FormField {
  key: string;
  label: string;
  type: 'text' | 'textarea' | 'number' | 'date' | 'select' | 'checkbox';
  required?: boolean;
  options?: string[];
  placeholder?: string;
}

export interface Step {
  id?: string;
  name: string;
  approver_type: 'role' | 'user';
  approver_role?: string;
  approver_user_id?: string;
  approver_user_name?: string;
  sla_hours?: number | null;
  escalate_to_type?: 'none' | 'role' | 'user';
  escalate_to_role?: string;
  escalate_to_user_id?: string;
  allow_reject?: boolean;
}

export interface AutomationAction {
  type: 'notify' | 'assign' | 'set_status' | 'set_user_field' | 'create_ticket';
  target_type: 'role' | 'user' | 'submitter';
  target_role?: string;
  target_user_id?: string;
  message?: string;
  status_label?: string;
  field?: string;
  value?: string;
  value_from?: string;
  ticket_category?: string;
  ticket_priority?: string;
  ticket_title?: string;
}

export interface AutomationRule {
  id?: string;
  name: string;
  trigger: 'on_submit' | 'on_approve' | 'on_reject' | 'on_complete';
  actions: AutomationAction[];
}

export const TRIGGER_LABELS: Record<string, string> = {
  on_submit: 'When submitted',
  on_approve: 'When a step is approved',
  on_reject: 'When rejected',
  on_complete: 'When fully approved',
};
