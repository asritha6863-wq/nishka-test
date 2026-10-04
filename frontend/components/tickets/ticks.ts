/** pt.317 — WhatsApp delivery ticks shared by the ticket page, the PR card and the IT delivery board. */
export type Tick = 'read' | 'delivered' | 'sent' | 'awaiting' | 'failed' | 'undelivered' | 'rejected' | 'suppressed';

export const TICK: Record<string, { glyph: string; color: string; label: string; hint: string }> = {
  read: { glyph: '✓✓', color: '#0EA5E9', label: 'Read', hint: 'Opened on the phone' },
  delivered: { glyph: '✓✓', color: '#6B7280', label: 'Delivered', hint: 'Reached the phone' },
  sent: { glyph: '✓', color: '#9CA3AF', label: 'Sent', hint: 'Accepted by WhatsApp — no receipt yet' },
  awaiting: { glyph: '⏳', color: '#D97706', label: 'No receipt', hint: 'Sent hours ago, nothing came back — check the number' },
  failed: { glyph: '✗', color: '#DC2626', label: 'Failed', hint: 'WhatsApp refused the send' },
  undelivered: { glyph: '✗', color: '#DC2626', label: 'Undelivered', hint: 'Could not be delivered' },
  rejected: { glyph: '✗', color: '#DC2626', label: 'Rejected', hint: 'Rejected by the provider' },
  suppressed: { glyph: '◌', color: '#94A3B8', label: 'Preview', hint: 'Not sent — preview/test environment' },
};

export const tickOf = (t?: string | null) => TICK[t || ''] || TICK.sent;

export const uaeTime = (iso?: string | null) => {
  if (!iso) return '';
  try { return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }); } catch { return ''; }
};
export const uaeDate = (iso?: string | null) => {
  if (!iso) return '';
  try { return new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Asia/Dubai' }); } catch { return ''; }
};
export const shortName = (n?: string | null) => { const p = String(n || '').trim().split(/\s+/); return p.length > 2 ? `${p[0]} ${p[1]}` : p.join(' '); };
