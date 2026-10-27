/* pt.374 — printable one-page IT guide: connecting quotes@ to the inbound-quote endpoint (Power Automate · Mailgun · SendGrid) */
import React from 'react';
import { Link } from 'react-router-dom';
import { Printer, ArrowLeft, Copy } from 'lucide-react';
import { get } from '../api';
import { useAsync, useToast, Spinner } from '../ui';
import { useTravel } from './shared';

const Code = ({ children, testId }) => <pre className="rounded-lg bg-ink text-paper text-[11.5px] leading-relaxed p-3 overflow-x-auto whitespace-pre-wrap break-all print:bg-paper-2 print:text-ink print:border print:border-ink/20" data-testid={testId}>{children}</pre>;
const H = ({ n, children }) => <h2 className="text-[15px] font-black mt-5 mb-1 flex items-center gap-2"><span className="w-6 h-6 rounded-full bg-ink text-white text-[12px] inline-flex items-center justify-center print:bg-paper-2 print:text-ink print:border print:border-ink/30">{n}</span>{children}</h2>;

export default function InboundGuide() {
  const toast = useToast();
  const { caps } = useTravel();
  const allowed = caps.admin || caps.ops_head || caps.desk || caps.accounts;
  const { data, loading, error } = useAsync(() => (allowed ? get('/api/travel/settings') : Promise.resolve(null)), [allowed]);
  if (loading) return <Spinner />;
  if (!allowed || error || !data?.inbound_quote) return <div className="card p-6 text-[13px] text-rust" data-testid="inbound-guide-error">Only the travel desk, Travel admins, Accounts or the Operations Head can open this guide.</div>;
  const info = data.inbound_quote;
  const url = `${window.location.origin}${info.path}`;
  const secret = info.secret || '<secret — ask a Travel admin: Travel → Settings → Quote inbox → Show>';
  const copy = async (v) => { try { await navigator.clipboard.writeText(v); toast('Copied', 'success'); } catch { toast('Could not copy', 'error'); } };
  const curl = `curl -X POST "${url}" \\\n  -H "X-Inbound-Secret: ${secret}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"subject":"FW: RFQ · TR-2026-0001","from":"quotes@agency.com","text":"Option 1: Emirates EK500 economy AED 1,250 per person + taxes AED 190. Hotel: Taj Santacruz AED 520 per night x 5 nights."}'`;
  return (
    <div className="max-w-4xl mx-auto" data-testid="inbound-guide">
      <div className="flex items-center gap-2 mb-3 print:hidden">
        <Link to="/travel/settings" className="btn-ghost btn-sm" data-testid="inbound-guide-back"><ArrowLeft size={13} /> Travel settings</Link>
        <span className="flex-1" />
        <button className="btn-primary btn-sm" onClick={() => window.print()} data-testid="inbound-guide-print"><Printer size={13} /> Print / save as PDF</button>
      </div>
      <div className="card p-6 text-[12.5px] leading-relaxed print:shadow-none print:border-0">
        <div className="eyebrow">Nishka One · Travel desk · IT setup</div>
        <h1 className="text-2xl font-black mt-1">Connect <span className="text-brand-deep">quotes@nishkajewellery.com</span> to the travel desk</h1>
        <p className="text-ink/65 mt-1">Goal: when the travel desk <b>forwards an agency's quote e-mail</b> to the quotes mailbox, the options are read automatically and land on the right trip as <b>"Quotes received"</b> — no pasting. The mailbox just has to POST every incoming e-mail to one Nishka One endpoint. Pick <b>one</b> of the three ways below (A is the usual choice for Microsoft 365).</p>

        <div className="grid sm:grid-cols-[auto_1fr_auto] gap-x-3 gap-y-1 items-center rounded-xl bg-paper-2/70 p-3 mt-3">
          <span className="label">Endpoint</span><code className="break-all" data-testid="inbound-guide-url">POST {url}</code><span><button className="btn-ghost btn-sm print:hidden" onClick={() => copy(url)} data-testid="inbound-guide-url-copy"><Copy size={12} /></button></span>
          <span className="label">Auth header</span><code className="break-all">{info.header}: {secret}</code><span>{info.secret && <button className="btn-ghost btn-sm print:hidden" onClick={() => copy(info.secret)} data-testid="inbound-guide-secret-copy"><Copy size={12} /></button>}</span>
          <span className="label">Alternative</span><code>?secret=&lt;secret&gt;</code><span className="text-ink/50">query parameter — for Mailgun / SendGrid, which cannot set headers</span>
          <span className="label">Trip match</span><span className="sm:col-span-2 text-ink/70">the trip number <b>TR-YYYY-NNNN</b> must appear in the subject or body. Replies / forwards of the RFQ that Nishka One sends keep it in the subject automatically.</span>
          <span className="label">Limits</span><span className="sm:col-span-2 text-ink/70">12 MB per attachment · PDF / JPG / PNG / WEBP attachments are read · each e-mail counts once on the Receipt OCR monthly cap · HTTPS only</span>
        </div>

        <H n="A">Microsoft 365 — Power Automate flow (recommended)</H>
        <ol className="list-decimal pl-5 space-y-1">
          <li><b>Mailbox</b>: Exchange admin center → Recipients → Mailboxes → <i>Add a shared mailbox</i> <code>quotes@nishkajewellery.com</code>. Give the travel desk members <i>Read and manage</i> (so they can see what arrived).</li>
          <li><b>Flow</b>: <a href="https://make.powerautomate.com" target="_blank" rel="noreferrer" className="underline">make.powerautomate.com</a> → Create → <i>Automated cloud flow</i> → name <i>Travel quotes → Nishka One</i> → trigger <b>"When a new email arrives in a shared mailbox (V2)"</b> (Office 365 Outlook). Set <i>Mailbox Address</i> = quotes@…, <i>Folder</i> = Inbox, <i>Include Attachments</i> = Yes, <i>Only with Attachments</i> = No.</li>
          <li><b>Attachments → JSON</b>: add a <b>Select</b> action (Data Operation). <i>From</i> = <code>{"triggerOutputs()?['body/attachments']"}</code>. Switch <i>Map</i> to text mode and paste:
            <Code testId="inbound-guide-select">{`{
  "name": @{item()?['name']},
  "content_type": @{item()?['contentType']},
  "content_base64": @{item()?['contentBytes']}
}`}</Code></li>
          <li><b>HTTP</b> action (premium connector — needs a Power Automate Premium / per-user licence on the flow owner): <i>Method</i> POST · <i>URI</i> <code>{url}</code> · <i>Headers</i> <code>{info.header}</code> = the secret, <code>Content-Type</code> = <code>application/json</code> · <i>Body</i>:
            <Code testId="inbound-guide-body">{`{
  "subject": @{triggerOutputs()?['body/subject']},
  "from": @{triggerOutputs()?['body/from']},
  "html": @{triggerOutputs()?['body/body']},
  "attachments": @{body('Select')}
}`}</Code>
            <span className="text-ink/60">Tip: wrap the three expressions in <code>string(...)</code> if the designer complains about types, e.g. <code>{"@{string(triggerOutputs()?['body/subject'])}"}</code>.</span></li>
          <li><b>Save</b> and <b>Test</b> → manually → forward any e-mail containing a trip number (e.g. <code>TR-2026-0001</code>) to quotes@. The run should show HTTP <b>200</b> with <code>{'{"matched": true, "stored": true, …}'}</code>.</li>
          <li>No premium licence? Use the mailbox's <i>Forward to</i> (Exchange → mailbox → Manage mail flow settings) to send everything to the Mailgun / SendGrid address from option B or C instead.</li>
        </ol>

        <H n="B">Mailgun — Receiving route</H>
        <ol className="list-decimal pl-5 space-y-1">
          <li>Mailgun → Sending → Domains → <i>Add domain</i> <code>mg.nishkajewellery.com</code> and add the DNS records it shows, <b>including the two MX records</b> (<code>mxa.mailgun.org</code>, <code>mxb.mailgun.org</code>, priority 10) on <code>mg.nishkajewellery.com</code>.</li>
          <li>Mailgun → Receiving → <i>Create route</i>: Expression type <i>Match recipient</i> = <code>quotes@mg.nishkajewellery.com</code>; Actions: tick <i>Forward</i> and enter
            <Code testId="inbound-guide-mailgun">{`${url}?secret=${secret}`}</Code>
            Tick <i>Stop</i>. Mailgun posts <code>subject</code>, <code>from</code>, <code>body-plain</code>, <code>stripped-text</code>, <code>body-html</code> and the attachments as multipart form data — all understood by the endpoint.</li>
          <li>Exchange: make <code>quotes@nishkajewellery.com</code> a mail contact / forwarding mailbox that forwards to <code>quotes@mg.nishkajewellery.com</code> (or let the desk forward straight to the mg address).</li>
        </ol>

        <H n="C">SendGrid — Inbound Parse</H>
        <ol className="list-decimal pl-5 space-y-1">
          <li>DNS: add an MX record on a sub-domain, e.g. <code>quotes.nishkajewellery.com</code> → <code>mx.sendgrid.net</code>, priority 10.</li>
          <li>SendGrid → Settings → <i>Inbound Parse</i> → <i>Add Host &amp; URL</i>: Receiving domain <code>quotes.nishkajewellery.com</code>, Destination URL
            <Code testId="inbound-guide-sendgrid">{`${url}?secret=${secret}`}</Code>
            Tick <b>"POST the raw, full MIME message"</b> (the endpoint also accepts the default parsed fields).</li>
          <li>The desk forwards to <code>anything@quotes.nishkajewellery.com</code>, or Exchange forwards quotes@ there.</li>
        </ol>

        <H n="D">Test from a terminal</H>
        <Code testId="inbound-guide-curl">{curl}</Code>
        <p className="text-ink/65">Expected: <code>{'{"matched": true, "number": "TR-2026-0001", "stored": true, "inbox_id": "…", "flight": 1, "hotel": 1}'}</code> — and on that trip the desk sees <b>Desk tools → "1 quote received by e-mail"</b> and, in the Options editor, <b>Quotes received → Use these options</b>. The desk handler gets a WhatsApp / e-mail / in-app notification.</p>

        <H n="E">Troubleshooting</H>
        <table className="w-full text-[12px]">
          <tbody>
            <tr className="border-b border-ink/[0.06]"><td className="py-1 pr-3 font-bold whitespace-nowrap">401 Bad or missing X-Inbound-Secret</td><td className="py-1">Header / <code>?secret=</code> missing or wrong. The secret is <code>TRAVEL_INBOUND_SECRET</code> on the server; admins can see it under Travel → Settings → Quote inbox → Show.</td></tr>
            <tr className="border-b border-ink/[0.06]"><td className="py-1 pr-3 font-bold whitespace-nowrap">200 but "matched": false</td><td className="py-1">No trip number in subject or body. Ask the desk to keep the RFQ subject (it contains TR-…) or add the number before forwarding. The desk gets an in-app "could not be matched" note.</td></tr>
            <tr className="border-b border-ink/[0.06]"><td className="py-1 pr-3 font-bold whitespace-nowrap">200 but "stored": false</td><td className="py-1">The trip is rejected / withdrawn / cancelled / paid — nothing to quote.</td></tr>
            <tr className="border-b border-ink/[0.06]"><td className="py-1 pr-3 font-bold whitespace-nowrap">429 monthly cap reached</td><td className="py-1">The Receipt OCR monthly cap is used up — raise it under Travel → Settings → Receipt OCR usage.</td></tr>
            <tr className="border-b border-ink/[0.06]"><td className="py-1 pr-3 font-bold whitespace-nowrap">Options empty</td><td className="py-1">The e-mail had no readable quote (e.g. only "see attached" with an unsupported attachment type). PDF / images are read; Word / Excel are not — ask the agency for PDF.</td></tr>
            <tr><td className="py-1 pr-3 font-bold whitespace-nowrap">Rotate the secret</td><td className="py-1">Change <code>TRAVEL_INBOUND_SECRET</code> on the server (Render → Environment) → redeploy → update the flow / route. Old value stops working immediately.</td></tr>
          </tbody>
        </table>
        <p className="text-ink/45 mt-4 text-[11px]">Audit: every inbound e-mail is logged (travel_inbound_log: stored / unmatched / closed trip); attachments are stored as "Agency quote" files visible to the travel desk only; the trip timeline shows "quote_received".</p>
      </div>
    </div>
  );
}
