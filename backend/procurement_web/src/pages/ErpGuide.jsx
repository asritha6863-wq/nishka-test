import React, { useMemo } from 'react';
import { Download, Copy } from 'lucide-react';
import { api } from '../api';
import { Card, PageHeader, Spinner, useAsync, useToast } from '../ui';

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const inline = (s) => esc(s)
  .replace(/`([^`]+)`/g, '<code>$1</code>')
  .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  .replace(/\*([^*]+)\*/g, '<em>$1</em>')
  .replace(/\[ \]/g, '☐').replace(/\[x\]/gi, '☑');

// Minimal Markdown → HTML for the spec (headings, tables, fenced code, lists, quotes, hr, paragraphs).
export function mdToHtml(md) {
  const lines = md.split('\n');
  let out = '', i = 0;
  const flushList = (items, ordered) => `<${ordered ? 'ol' : 'ul'}>${items.map((x) => `<li>${inline(x)}</li>`).join('')}</${ordered ? 'ol' : 'ul'}>`;
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith('```')) { const buf = []; i++; while (i < lines.length && !lines[i].startsWith('```')) buf.push(lines[i++]); i++; out += `<pre><code>${esc(buf.join('\n'))}</code></pre>`; continue; }
    const h = /^(#{1,3})\s+(.*)$/.exec(l);
    if (h) { out += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`; i++; continue; }
    if (/^---+$/.test(l.trim())) { out += '<hr/>'; i++; continue; }
    if (l.startsWith('|')) {
      const rows = []; while (i < lines.length && lines[i].startsWith('|')) rows.push(lines[i++]);
      const cells = (r) => r.slice(1, r.endsWith('|') ? -1 : undefined).split('|').map((c) => c.trim());
      const head = cells(rows[0]); const body = rows.slice(2).map(cells);
      out += `<table><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`; continue;
    }
    if (/^\s*[-*]\s+/.test(l)) { const items = []; while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*]\s+/, '')); out += flushList(items, false); continue; }
    if (/^\s*\d+\.\s+/.test(l)) { const items = []; while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+\.\s+/, '')); out += flushList(items, true); continue; }
    if (l.startsWith('>')) { out += `<blockquote>${inline(l.replace(/^>\s?/, ''))}</blockquote>`; i++; continue; }
    if (!l.trim()) { i++; continue; }
    const para = []; while (i < lines.length && lines[i].trim() && !/^(#{1,3}\s|```|\||---|\s*[-*]\s|\s*\d+\.\s|>)/.test(lines[i])) para.push(lines[i++]);
    out += `<p>${inline(para.join(' '))}</p>`;
  }
  return out;
}

export default function ErpGuide() {
  const toast = useToast();
  const { data, loading } = useAsync(() => api('/api/procurement/erp-guide'), []);
  const html = useMemo(() => (typeof data === 'string' ? mdToHtml(data) : ''), [data]);
  const download = () => { const blob = new Blob([data], { type: 'text/markdown' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'Nishka-One-JewelStep-Sales-API-Spec.md'; a.click(); URL.revokeObjectURL(a.href); };
  const copy = async () => { try { await navigator.clipboard.writeText(data); toast('Specification copied — paste it into an email to JewelStep', 'success'); } catch { toast('Copy failed', 'error'); } };
  return (
    <>
      <PageHeader eyebrow="Integration" title="JewelStep live-sales API guide" sub="Hand this to the JewelStep team. When they expose the endpoint exactly as specified, Nishka One can pull sales automatically instead of Excel uploads."
        actions={<><button className="btn-ghost" onClick={copy} disabled={!data} data-testid="guide-copy"><Copy size={15} /> Copy as text</button><button className="btn-primary" onClick={download} disabled={!data} data-testid="guide-download"><Download size={15} /> Download .md</button></>} />
      <Card className="rise" testId="guide-card">
        {loading ? <Spinner /> : <article className="md max-w-none" data-testid="guide-body" dangerouslySetInnerHTML={{ __html: html }} />}
      </Card>
    </>
  );
}
