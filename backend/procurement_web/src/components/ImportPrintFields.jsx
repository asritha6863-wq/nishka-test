import React from 'react';
import { Field, Input, Notice } from '../ui';
import { DateInput } from './DateInput';

/** pt.553 — extra Print-details fields of a jewellery import PO (landscape 'Import of … Jewellery' PDF). Blank = worked out by the system. */
export function ImportPrintFields({ po, pd, setPd }) {
  const line = (id) => pd.lines[id] || {};
  const setLine = (id, k, v) => setPd({ ...pd, lines: { ...pd.lines, [id]: { ...line(id), [k]: v } } });
  const cell = (l, k, ph, type) => (
    <td className="td"><Input type={type || 'text'} min="0" step="any" value={line(l.line_id)[k] ?? ''} placeholder={ph} onChange={(e) => setLine(l.line_id, k, e.target.value)} data-testid={`po-print-imp-${k}-${l.line_id}`} /></td>
  );
  return (
    <div className="mt-5" data-testid="po-print-import">
      <Notice tone="info" testId="po-print-import-note">Import PO — the PDF uses the ‘Import of Gold Jewellery’ layout. Leave a box blank to print the worked-out value shown in grey (stone = gross − net, purity from the item name).</Notice>
      <div className="grid sm:grid-cols-4 gap-3 mt-3">
        <Field label="Dispatch by" hint="Blank = expected delivery"><DateInput value={pd.dispatch_by || ''} onChange={(e) => setPd({ ...pd, dispatch_by: e.target.value })} data-testid="po-print-dispatch" /></Field>
        <Field label={`Gold rate (${po.currency} per ounce)`} hint="Blank = not printed"><Input type="number" min="0" step="any" value={pd.gold_rate ?? ''} onChange={(e) => setPd({ ...pd, gold_rate: e.target.value })} placeholder="e.g. 3550" data-testid="po-print-gold-rate" /></Field>
      </div>
      <div className="mt-3 overflow-x-auto"><table className="w-full text-[13px]"><thead><tr><th className="th">Item</th><th className="th w-32">Metal</th><th className="th w-28">Purity</th><th className="th w-24">Stone wt (g)</th><th className="th w-24">Pure wt (g)</th><th className="th w-24">HS code</th></tr></thead>
        <tbody>{po.lines.map((l) => (
          <tr key={l.line_id}><td className="td font-semibold">{l.description}</td>
            {cell(l, 'metal', l.import?.metal)}{cell(l, 'purity', l.import?.purity || 'e.g. 22K / 916')}
            {cell(l, 'stone_weight', l.import?.stone_weight ?? '', 'number')}{cell(l, 'pure_weight', l.import?.pure_weight ?? '', 'number')}{cell(l, 'hs_code', l.import?.hs_code)}</tr>))}</tbody></table></div>
    </div>
  );
}

/** what openPrint seeds + what savePrint sends for the import fields */
export const importSeed = (po) => (po.import_layout ? { dispatch_by: po.import_details?.dispatch_by || '', gold_rate: po.import_details?.gold_rate ?? '' } : {});
export const importLineSeed = (l) => ({ metal: l.metal || '', purity: l.purity || '', stone_weight: l.stone_weight ?? '', pure_weight: l.pure_weight ?? '', hs_code: l.hs_code || '' });
export const importLineBody = (v) => ({ metal: v.metal ?? '', purity: v.purity ?? '', hs_code: v.hs_code ?? '', stone_weight: v.stone_weight === '' ? 0 : Number(v.stone_weight), pure_weight: v.pure_weight === '' ? 0 : Number(v.pure_weight) });
export const importBody = (pd) => ({ dispatch_by: pd.dispatch_by || '', gold_rate: pd.gold_rate === '' || pd.gold_rate == null ? 0 : Number(pd.gold_rate) });
