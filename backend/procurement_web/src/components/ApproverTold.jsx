/* pt.626 — a request waiting for approval: what each approver of the present step was sent (WhatsApp / e-mail / app bell),
   when, and whether it went — the same block a helpdesk ticket has. */
import React from 'react';
import { Card } from '../ui';
import { fmtDateTime } from '../format';

const tone = (r) => (r?.ok ? 'text-moss border-moss/30' : r?.ok === false ? 'text-rust border-rust/30' : 'text-ink/55 border-ink/15');

function Chip({ label, res, testId }) {
  if (!res) return null;
  return <span className={`inline-block rounded-full border bg-white px-2.5 py-0.5 text-[11.5px] mr-1.5 mb-1 ${tone(res)}`} data-testid={testId}><span className="text-ink/60">{label}: </span><b>{res.text}</b></span>;
}

export function ApproverTold({ told }) {
  const people = told?.people || [];
  if (!people.length) return null;
  const one = people.length === 1;
  return (
    <Card title={one ? `What ${people[0].name} was sent` : 'What the approvers were sent'} className="mb-4" testId="pr-approver-told">
      {people.map((p) => { const id = p.employee_id; return (
        <div key={id} className={one ? '' : 'mb-3'} data-testid={`pr-told-${id}`}>
          {!one && <div className="text-[13px] font-extrabold mt-1">{p.name}</div>}
          <div className={`text-[13.5px] font-bold ${p.ok ? 'text-moss' : 'text-rust'}`} data-testid={`pr-told-headline-${id}`}>{p.ok ? '✓ ' : '⚠ '}{p.headline}</div>
          {(p.rows || []).map((r, i) => (
            <div key={r.at + i} className="border-t border-ink/5 mt-1.5 pt-1.5" data-testid={`pr-told-row-${id}-${i}`}>
              <div className="text-[12px] font-bold text-ink/80">{fmtDateTime(r.at)} <span className="font-medium text-ink/50">· {r.what}</span></div>
              <div className="mt-1">
                <Chip label="WhatsApp" res={r.whatsapp} testId={`pr-told-wa-${id}-${i}`} />
                <Chip label="E-mail" res={r.email} testId={`pr-told-mail-${id}-${i}`} />
                <Chip label="App bell" res={r.bell} testId={`pr-told-bell-${id}-${i}`} />
              </div>
            </div>
          ))}
          {p.bell && <div className="text-[11.5px] text-ink/50 mt-1.5" data-testid={`pr-told-bell-summary-${id}`}>App bell: {p.bell.count} note{p.bell.count === 1 ? '' : 's'} · latest {fmtDateTime(p.bell.last_at)} · {p.bell.opened ? 'opened' : 'not opened yet'}</div>}
        </div>); })}
    </Card>
  );
}
