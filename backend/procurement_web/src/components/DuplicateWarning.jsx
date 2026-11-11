// pt.502 — while a new request is filled in: open requests (any store) that already carry the same items
import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Copy } from 'lucide-react';
import { get } from '../api';

export default function DuplicateWarning({ texts, exclude }) {
  const [matches, setMatches] = useState([]);
  const q = texts.map((t) => String(t || '').trim()).filter((t) => t.length >= 3).join('|');

  useEffect(() => {
    if (!q) { setMatches([]); return undefined; }
    const t = setTimeout(() => {
      get(`/api/procurement/requisitions/similar?q=${encodeURIComponent(q)}&exclude=${encodeURIComponent(exclude || '')}`)
        .then((d) => setMatches(d?.matches || [])).catch(() => {});
    }, 600);
    return () => clearTimeout(t);
  }, [q, exclude]);

  if (!matches.length) return null;
  return (
    <div className="mt-3 rounded-xl border border-orange-300 bg-orange-50 p-3 text-[12.5px] text-orange-900" data-testid="pr-duplicate-warning">
      <div className="flex items-center gap-1.5 font-extrabold"><Copy size={14} /> Already requested? {matches.length} open request{matches.length === 1 ? '' : 's'} with the same item{matches.length === 1 ? '' : 's'}</div>
      <ul className="mt-1.5 space-y-0.5">
        {matches.map((m) => (
          <li key={m.pr_id}>• <Link to={`/requisitions/${m.pr_id}`} className="font-bold underline" data-testid={`pr-duplicate-${m.number}`}>{m.number}</Link> · {m.branch} · {m.status_label} — “{m.item}”{m.qty ? ` × ${m.qty}` : ''}{m.requested_by ? ` (${m.requested_by})` : ''}</li>
        ))}
      </ul>
      <div className="mt-1.5 text-[11.5px] text-orange-800">Check these first so the same items are not ordered twice. You can still submit if this is a new need.</div>
    </div>
  );
}
