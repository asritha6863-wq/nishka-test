import React from 'react';

/* pt.352 — the ONE official UAE Dirham sign (src/assets/dirham.png ← backend/static/img/dirham_official.png).
 * `.dh` is a currentColor mask: exactly as tall as the digits (0.72em), sits on the baseline, follows the text colour. */
export const Dh = ({ className = '', testId }) => <span className={`dh ${className}`} role="img" aria-label="AED" data-testid={testId} />;

export const fmt2 = (v) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** `<Money v={1234.5} />` → [Đ]1,234.50 — every on-screen amount in the procurement app */
export const Money = ({ v, cur = 'AED', className = '', testId }) => (
  <span className={`money ${className}`} data-testid={testId}>
    {cur === 'AED' ? <Dh /> : `${cur} `}{fmt2(v)}
  </span>
);
