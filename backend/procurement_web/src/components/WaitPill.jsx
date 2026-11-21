import React from 'react';

/** pt.567 — working days a payment has waited at its step: amber from 3, red from 5 */
export const waitLevel = (wd, amber = 3, red = 5) => (wd >= red ? 'red' : wd >= amber ? 'amber' : 'ok');
const CLS = { red: 'bg-rust-soft text-rust', amber: 'bg-amber-soft text-amber', ok: 'bg-paper-2 text-ink/60' };

export function WaitPill({ wd, amber, red, testId }) {
  if (wd == null) return <span className="text-ink/35">—</span>;
  return <span className={`pill !py-0.5 !px-2 text-[11px] font-bold ${CLS[waitLevel(wd, amber, red)]}`} title="Working days (Mon–Sat) at this step" data-testid={testId}>{wd === 0 ? 'today' : `${wd} working day${wd === 1 ? '' : 's'}`}</span>;
}
