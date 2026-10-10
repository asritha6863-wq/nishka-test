import React from 'react';
import { fmtDateTime } from '../format';

/** pt.277 — where the delivery stands vs the expected date (open POs only) */
export function DeliveryPill({ d, testId = 'po-delivery-state' }) {
  if (!d || d.days_to_due == null) return <span className="text-ink/40" data-testid={testId}>—</span>;
  const rem = d.reminders || {};
  const late = d.days_to_due < 0;
  const txt = late ? `⚠ ${Math.abs(d.days_to_due)} d overdue` : d.days_to_due === 0 ? '📦 due today' : `📦 due in ${d.days_to_due} d`;
  const tip = [rem.delivery_due && `Due reminder sent ${fmtDateTime(rem.delivery_due.at)}`, rem.delivery_overdue && `Overdue nudge sent ${fmtDateTime(rem.delivery_overdue.at)}`].filter(Boolean).join(' · ');
  return <span className={`pill ${late ? 'bg-rust-soft text-rust' : 'bg-sky-soft text-sky'}`} title={tip} data-testid={testId}>{txt}{d.reminded ? ' · reminded ✓' : ''}</span>;
}
