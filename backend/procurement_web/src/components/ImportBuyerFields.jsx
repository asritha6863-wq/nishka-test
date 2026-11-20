import React from 'react';
import { Field, Input } from '../ui';

/** pt.554 — Buyer / importer block of the import PO (blank box = the default shown in grey) */
export function ImportBuyerFields({ form, setForm, ro }) {
  const b = form.import_buyer || {};
  const set = (k) => (e) => setForm({ ...form, import_buyer: { ...b, [k]: e.target.value } });
  return (
    <div className="rounded-xl bg-paper p-3 space-y-3" data-testid="settings-import-buyer">
      <div className="label mb-0">Import PO · buyer / importer details</div>
      <p className="text-[12px] text-ink/55 -mt-2">Printed on POs to suppliers outside the UAE (Buyer / importer of record box and the header).</p>
      <Field label="Address on import POs"><Input value={b.address || ''} onChange={set('address')} disabled={ro} maxLength={160} data-testid="settings-import-address" /></Field>
      <div className="grid sm:grid-cols-3 gap-3">
        <Field label="Contact person"><Input value={b.contact || ''} onChange={set('contact')} disabled={ro} maxLength={160} data-testid="settings-import-contact" /></Field>
        <Field label="Contact no."><Input value={b.phone || ''} onChange={set('phone')} disabled={ro} maxLength={40} data-testid="settings-import-phone" /></Field>
        <Field label="E-mail"><Input type="email" value={b.email || ''} onChange={set('email')} disabled={ro} maxLength={160} data-testid="settings-import-email" /></Field>
      </div>
    </div>
  );
}
