import React from 'react';

/* pt.352 — the ONE official UAE Dirham sign (src/assets/dirham.png ← backend/static/img/dirham_official.png).
 * `.dh` is a currentColor mask: a touch taller than the digits (0.78em, pt.488), sits on the baseline, follows the text colour. */
export const Dh = ({ className = '', testId }) => <span className={`dh ${className}`} role="img" aria-label="AED" data-testid={testId} />;

/* pt.353 — every currency shows its sign, never the code: AED → Dirham logo · INR → ₹ · USD → $ */
export const Cur = ({ cur = 'AED', className = '' }) => {
  if (cur === 'AED') return <Dh className={className} />;
  if (cur === 'INR') return <span className={`cur ${className}`} role="img" aria-label="INR">₹</span>;
  if (cur === 'USD') return <span className={`cur ${className}`} role="img" aria-label="USD">$</span>;
  return <span className={className}>{cur} </span>;
};

export const fmt2 = (v) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** `<Money v={1234.5} />` → [Đ]1,234.50 · `<Money v={900} cur="INR" />` → ₹900.00 — every on-screen amount in the app */
export const Money = ({ v, cur = 'AED', className = '', testId }) => (
  <span className={`money ${className}`} data-testid={testId}>
    <Cur cur={cur} />{fmt2(v)}
  </span>
);

/** Free text from the backend (history notes, audit lines, warnings, fx lines) — "AED 1,234.00", "26.00 INR", "1 USD = 3.67 AED" → the sign + number, never the code. */
export const DhText = ({ text }) => {
  const s = String(text ?? '').replace(/(\d[\d,.]*)\s*(AED|INR|USD)\b/g, '$2 $1');
  const parts = s.split(/(AED|INR|USD)\s*/);
  if (parts.length === 1) return <>{parts[0]}</>;
  const out = [];
  for (let i = 0; i < parts.length; i += 1) {
    if (parts[i] === 'AED' || parts[i] === 'INR' || parts[i] === 'USD') { out.push(<Cur key={i} cur={parts[i]} />); continue; }
    out.push(<React.Fragment key={i}>{parts[i]}</React.Fragment>);
  }
  return <>{out}</>;
};

export const CUR_NAME = { AED: 'UAE Dirham', INR: 'Indian Rupee', USD: 'US Dollar' };
/** Sign + name, e.g. [Đ] UAE Dirham — for "Currency" rows and labels */
export const CurName = ({ cur = 'AED', className = '' }) => <span className={className}><Cur cur={cur} /> {CUR_NAME[cur] || cur}</span>;
