"""pt.332 one-off — Edition 2 of the in-portal Manual: Procurement (requisition chain, lifecycle, money), Helpdesk v2
(approvals, escalation engine, rating + follow-up), payment-mode corrections, IT assets, WhatsApp delivery, passwords,
Danger zone + technical notes. Edits backend/static/js/manual.js in place."""
import re

P = "/app/backend/static/js/manual.js"
s = open(P, encoding="utf-8").read()

s = s.replace("const MANUAL_VERSION = 'Edition 1 · June 2026';", "const MANUAL_VERSION = 'Edition 2 · October 2026';")

WHATS_NEW = """  {
    id: 'whats-new', part: 'intro', title: "What's New",
    html: `
      <p class="m-muted">Recent updates to Nishka One — newest first. Edition 2 adds the whole Procurement module and the Helpdesk v2 engine.</p>
      <div class="m-changelog">
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Store Head rule fixed.</strong> When a store Director raises his own requisition it no longer drops down to his store manager — the Store Head step is skipped and the request goes straight to Technical validation; the zonal / cluster director above him gets an FYI. <em>See “How a requisition travels”.</em></div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Cashier coaching note.</strong> On a repeat-corrections alert the Store Head records what was discussed with the cashier; Finance is told and marks it <em>Reviewed</em>. Shows on the ticket, both registers and the Excel.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>“Called the store” on low ratings</strong> — one tap for IT Level 2 / the ticket owner logs the follow-up call; the requester is told. <strong>Danger zone</strong> (SuperAdmin): reset Helpdesk + Procurement test data while keeping the records you tick.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>One-tap store rating + scorecard.</strong> When IT marks a ticket fixed the store gets five star links on WhatsApp; ≤2 stars copies IT Level 2. Monthly store scorecard with month-on-month ▲▼ (app, portal, WhatsApp, Excel).</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Payment-mode corrections (JewelStep).</strong> Structured ticket, Store Head / Director approval by age of the invoice, fixed IT owner, Finance register with month · store · cashier filters, weekly Excel and a repeat-offender alert.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Helpdesk engine.</strong> Real escalations (Level 2 / Level 3 by day count, emergency 1 / 2 days), reply nudges on silent emergencies, SLA-breach alerts, store-confirmation reminders with auto-close, reopen within 2 days or a linked follow-up ticket, repeat-issue alerts, weekly digest, 09:00 daily plan per assignee, Escalation Board in the app and the portal, quick replies for IT.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>IT setup tickets &amp; sealed hand-over.</strong> An approved IT purchase automatically opens a Helpdesk setup ticket with a checklist; credentials are handed over encrypted and the user confirms receipt and “I changed my password”. New Joiner Kit requisitions from a role profile.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Procurement — approval chain &amp; lifecycle.</strong> Line Manager → Store Head → Tech check → Category &amp; Dept Heads → Budget → Operations (→ Finance for bills, → MD above AED 25,000) → Approved → PO → goods → invoice → bill cleared, all in one request. Per-category PO owners (IT buys IT; gold / diamond buyers for stock). Approval-aging reminders that copy the approver's manager and then Javeed.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Budgets, Spend &amp; Overheads.</strong> Monthly category budgets with an over-budget flag on every request, the Spend card with drill-downs, and an Overheads box (salary · incentive · rent · your own heads) that gives the total month cost; months lock after the 10th.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Forgot password via WhatsApp code</strong>, a Password-policy switch for go-live, the WhatsApp delivery board (ticks per message once ConnectPanels receipts are connected) and the IT Assets register.</div></div>
        <div class="m-cl"><span class="m-cl-date">Sep 2026</span><div><strong>Gold GP by karat trend, Stock Turn group-row fix, rename history, roster exclusions</strong> — see the Sales &amp; Stock chapters.</div></div>
        <div class="m-cl"><span class="m-cl-date">Jun 2026</span><div><strong>Edition 1</strong> — this manual, dynamic branches, “Matches Excel” badge, per-store gold rates, scrap on the phone.</div></div>
      </div>
      <p class="m-muted" style="font-size:11px">Older changes are tracked in the technical changelog (pt.NNN entries).</p>
    `,
  },
"""
s = re.sub(r"  \{\n    id: 'whats-new'.*?\n  \},\n", WHATS_NEW, s, count=1, flags=re.S)

PROC = """  {
    id: 'ops-procurement', part: 'ops', title: 'Procurement — Raising a requisition',
    html: `
      <p><strong>What it is:</strong> one place to ask for anything the company buys (IT &amp; electronics, stationery, gold / diamond stock, services), to get a <em>supplier bill</em> approved, or to have the HO store <em>issue</em> stock to a shop. Every request gets a number <code>PR-YYYY-NNNN</code> and travels through a fixed approval chain (next chapter).</p>
      <h4>Who can raise one, and from where</h4>
      <ul>
        <li><strong>Store managers &amp; store directors</strong> for their own store(s); <strong>HO staff</strong> for their department; the <strong>procurement team</strong>, <strong>category heads</strong> and admins for anyone.</li>
        <li><strong>Phone app:</strong> Home → <em>My store requisitions</em> card → <strong>New</strong> (top-right of the card). The card lists every open request with its chain (Submitted → Store Head → Tech check → …) and “Awaiting … approval”. Approvers also get <em>Approve / Return / Reject</em> right on this card.</li>
        <li><strong>Web portal:</strong> Procurement → <em>New requisition</em> (full form with attachments, catalogue search and budget preview). The app's “Open Procurement in the portal” link opens the same request there.</li>
      </ul>
      <h4>Three request types</h4>
      <table class="m-tbl"><thead><tr><th>Type</th><th>Use it for</th><th>Ends as</th></tr></thead><tbody>
        <tr><td><strong>Purchase</strong> (default)</td><td>Buying something new — laptop, printer, display stands, gold stock…</td><td>Approved → purchase order → goods → invoice → bill cleared</td></tr>
        <tr><td><strong>Bill approval</strong></td><td>A supplier bill you already have (e.g. a repair done on the spot)</td><td>Finance approves → lands in Invoices as approved, ready to pay</td></tr>
        <tr><td><strong>Issue from HO store</strong></td><td>Stock that HO already holds (carry bags, packaging, tags)</td><td>HO store-keeper issues it → stock movement HO → your store</td></tr>
      </tbody></table>
      <h4>The form</h4>
      <ul>
        <li><strong>Store</strong>, <strong>category</strong> (suggested automatically from what you type — “22K gold bangle” → Gold Stock, “A4 paper” → Stationery), <strong>lines</strong> (item from the catalogue or free text · qty · estimated price), <strong>priority</strong>, <strong>needed-by</strong> date, <strong>justification</strong>, optional <em>for department</em> and <em>recurring</em>, <strong>attachments</strong> (quotes, photos).</li>
        <li><strong>Reorder holds</strong> — if the procurement team has put a category on hold for your store (over-stocked), the form warns you and the request carries the warning.</li>
        <li><strong>Over budget</strong> — every category has a monthly budget. If your request pushes this month's spend above it, the request is flagged <span class="m-pill" style="background:#FEE2E2;color:#B91C1C">⚠ over budget</span> for every approver. It is a warning, not a block; Finance records an override note when it is their step.</li>
        <li><strong>Save as draft</strong> or <strong>Submit</strong>. A request that is <em>returned</em> for changes comes back to you as a draft — edit and re-submit. You can cancel your own request while it is still in the chain.</li>
      </ul>
      <div class="m-callout m-tip"><strong>Tip:</strong> IT &amp; Electronics requests do not need a separate IT ticket — when the purchase is approved the system raises the IT setup ticket for you (see “After approval”).</div>
    `,
  },
  {
    id: 'ops-procurement-chain', part: 'ops', title: 'Procurement — How a requisition travels (the approval chain)',
    html: `
      <p>The chain is <strong>built the moment you submit</strong>, from the request type + category + store + amount. Each step has a named person (or people) taken from Branch Management, the category set-up and Procurement → Settings. The steps, in order:</p>
      <table class="m-tbl">
        <thead><tr><th>#</th><th>Step</th><th>Who approves</th><th>When it applies / when it is skipped</th></tr></thead>
        <tbody>
          <tr><td>1</td><td><strong>Line Manager / HOD</strong></td><td>The requester's own manager or department head (HR record)</td><td>Plain employees only — their <em>need</em> is approved first. Skipped when the line manager is also the Store Head (one approval covers both).</td></tr>
          <tr><td>2</td><td><strong>Store Head</strong></td><td>The store's <strong>Director</strong> (Branch Management → Director). The store <strong>Manager</strong> only where a store has no Director.</td><td>Store requests. <strong>Skipped</strong> for HO requests, and <strong>skipped when the Store Head raised the request himself</strong> — it never drops down to his own manager; it goes straight to the next step and the zonal / cluster director above him gets an FYI.</td></tr>
          <tr><td>3</td><td><strong>Technical validation (Tech check)</strong></td><td>The category's validator — for IT &amp; Electronics: <em>Mansoor (IT)</em></td><td>Only categories with a validator. He checks specs / spare stock and writes a recommendation; he can also <em>hand back to IT</em> (repair instead of buy).</td></tr>
          <tr><td>4</td><td><strong>Category &amp; Dept Heads</strong></td><td>The category owner (IT: <em>Shanbacker</em>; Gold / Diamond: <em>Vibin</em>) + the department head when the request is “for department X”</td><td>Skipped when the requester is the category owner himself.</td></tr>
          <tr><td>5</td><td><strong>Budget Controller</strong></td><td>Procurement → Settings → Budget (currently <em>Shamnas</em>)</td><td>Every purchase.</td></tr>
          <tr><td>6</td><td><strong>Operations</strong></td><td>Procurement → Settings → Operations (currently <em>Javeed</em>)</td><td>Every purchase; bills can skip it by setting.</td></tr>
          <tr><td>7</td><td><strong>Finance</strong></td><td>Procurement → Settings → Finance (currently <em>Tharique</em>)</td><td>Bill approvals always; purchases only if “purchases need Finance” is switched on. Finance writes the over-budget override note.</td></tr>
          <tr><td>8</td><td><strong>Managing Director</strong></td><td>Procurement → Settings → MD</td><td>Only when the total is above the MD threshold (AED 25,000).</td></tr>
          <tr><td>✓</td><td><strong>Approved</strong></td><td>—</td><td>The category's PO owner is told to raise the purchase order (next chapter).</td></tr>
        </tbody>
      </table>
      <h4>Who is told, and when</h4>
      <ul>
        <li><strong>Strictly one step at a time.</strong> Only the person whose step it is receives the “Approval needed” alert — WhatsApp + e-mail + in-app, with a one-tap link. Nobody later in the chain sees the request in their inbox until it actually reaches them. <em>Example: a Tech-check validator is not pinged while the request is still with the Store Head.</em></li>
        <li>After every approval the <strong>requester</strong> gets “approved by X — now waiting for Y”; on return or rejection they get the reason.</li>
        <li>A person who holds <strong>consecutive</strong> steps (e.g. Line Manager + Budget) approves once.</li>
        <li>The request page shows <em>History</em> (every hop, who, when, note) and <em>Notifications sent</em> (who was alerted, with WhatsApp delivery ticks once receipts are connected).</li>
      </ul>
      <h4>What an approver can do</h4>
      <ul>
        <li><strong>Approve</strong> (optional note) · <strong>Return for changes</strong> (goes back to the requester as a draft with your note) · <strong>Reject</strong> (closes it) · at Tech check: <strong>Hand back to IT</strong>.</li>
        <li>From the phone: Home card quick actions or the portal Approvals inbox (<em>My steps</em>). Admins see only their own steps by default; <strong>Approve on behalf</strong> is available on the request itself and is recorded as such.</li>
      </ul>
      <h4>If nobody acts — aging reminders</h4>
      <p>After <strong>2 working days</strong> (Mon–Sat) at one step the approver gets a reminder and the requester is told. The <strong>2nd</strong> reminder also copies the approver's manager / HOD; the <strong>3rd and later</strong> copy Javeed. Reminders repeat every 2 working days until someone decides.</p>
      <div class="m-callout m-info"><strong>Worked example — PR-2026-0088 (Laptop, AED 4,000, MUSAFFAH, raised by the store Director):</strong> Store Head step skipped (he is the Store Head) → <strong>Tech check</strong> Mansoor → <strong>Category &amp; Dept Heads</strong> Shanbacker + Retail Sales head → <strong>Budget</strong> Shamnas → <strong>Operations</strong> Javeed → <strong>Approved</strong> → Shanbacker raises the PO. Flagged over budget (IT budget AED 5,000 this month) — visible to every approver, not blocking. Had the store <em>manager</em> raised it, step 1 would have been the Director as Store Head, then the same chain.</div>
    `,
  },
  {
    id: 'ops-procurement-after', part: 'ops', title: 'Procurement — After approval: PO → goods → invoice → bill cleared',
    html: `
      <p>Once the last approver says yes the <em>same request</em> carries on through the buying lifecycle, so everyone sees one story from need to payment.</p>
      <table class="m-tbl"><thead><tr><th>Status</th><th>Who acts</th><th>What happens</th></tr></thead><tbody>
        <tr><td><strong>Approved → PO created</strong></td><td>The category's <strong>PO owner</strong> (“Raises the PO” on the category: IT → Shanbacker; Gold Stock → Dinesh + Jeby; Diamond Stock → Jeby; others → procurement team)</td><td>Records quotations, picks the supplier, creates the PO in Nishka One or enters an <em>external PO number</em> with a copy. The requester is told “PO issued”.</td></tr>
        <tr><td><strong>Goods received</strong></td><td>Requester / store</td><td>Confirms the delivery (date, note, optional delivery note). Accounts are told the bill can now be matched.</td></tr>
        <tr><td><strong>Invoice submitted</strong></td><td>Requester / store</td><td>Uploads the supplier invoice (number, amount, date). Accounts are told to do the three-way check (request · PO · delivery).</td></tr>
        <tr><td><strong>Bill cleared → Closed</strong></td><td>Finance</td><td>Records the payment reference and date. Everyone is told; the request is closed.</td></tr>
      </tbody></table>
      <ul>
        <li><strong>Delivery reminders</strong> — due / overdue nudges to the PO owner and store around the expected date. <strong>PO-owner nudges</strong> — if an approved request still has no PO after 3 working days the owner is reminded; after 8 the IT head / procurement head and Javeed are copied.</li>
        <li><strong>IT purchases open an IT setup ticket automatically</strong> (Helpdesk → IT &amp; Hardware → “New user ID / software access” or “New device setup &amp; hand-over”). It carries a checklist built from the items and the person's role profile; IT ticks it off, then <em>hands over</em> the credentials sealed (encrypted, visible only to the new user), who taps <em>Received</em> and later <em>I changed my password</em>. “Goods received” on the PR nudges IT to finish the setup.</li>
        <li><strong>New Joiner Kit</strong> — HR / the manager picks the role profile and the system raises one requisition with every item the role needs, plus the IT setup. Portal → Procurement → <em>New Joiner Kit</em>.</li>
        <li>Attachments are tagged by kind (quotation, PO copy, delivery note, invoice, payment proof) and listed on the request.</li>
      </ul>
    `,
  },
  {
    id: 'ops-procurement-money', part: 'ops', title: 'Procurement — Budgets, Spend & Overheads',
    html: `
      <ul>
        <li><strong>Budgets</strong> (Portal → Procurement → Settings): a monthly amount per category (company-wide or per store). Every submitted request is checked against the month of its <em>needed-by</em> date; over-budget requests are flagged for all approvers and Finance records an override note at its step.</li>
        <li><strong>Spend card</strong> (Dashboard): approved spend by category, department and store with drill-down to the requests; previous-month comparison.</li>
        <li><strong>Overheads box</strong> (inside the Spend card — Finance edits): Salary, Incentive, Rent plus your own heads (up to 10), company total or per store, with ✨ suggestions from payroll and incentive settlements. The dark strip shows <em>Procurement spend + Overheads = Total month cost</em> with ▲▼ versus last month. A month <strong>locks on the 10th of the following month</strong>; only SuperAdmin can unlock it for 24 hours.</li>
        <li><strong>Reorders &amp; holds</strong>: from Stock Turn the procurement team raises a PR for a slow / out-of-stock category in one tap or puts a category <em>on hold</em> for a store; a Monday overstock digest lists what to hold.</li>
        <li><strong>Settings</strong> also hold the approver lists (Budget, Operations, Finance, MD + threshold), the procurement team, PO owners per category, aging limits and cc list, auto-setup tickets, per-item setup steps and role profiles.</li>
      </ul>
    `,
  },
"""

HELPDESK = """  {
    id: 'ops-tickets', part: 'ops', title: 'Helpdesk — Raising & approving a ticket',
    html: `
      <p><strong>What it is:</strong> the internal support desk. Staff raise tickets; each goes to the right department (IT &amp; Hardware, Finance, HR, Maintenance…) and to the people named in that category's routing. Ticket numbers look like <code>TKT-2026-00004</code>.</p>
      <h4>Raising a ticket (phone app → Helpdesk)</h4>
      <ul>
        <li>Pick the <strong>category</strong> and <strong>type</strong> (each type has a priority and an SLA — e.g. “ERP / JewelStep data issue” 6 h). Add title, description, store and photos.</li>
        <li><strong>Staff tickets need the store manager's approval</strong> first — the manager gets WhatsApp + in-app “Approval needed”. <strong>Managers, directors and HODs skip approval</strong> and may flag a ticket <strong>Emergency</strong> (must be resolved within 24 h; the escalation clock runs in days 1 / 2 instead of 2 / 3).</li>
        <li>On approval the <strong>Level 1</strong> owner (IT: Mansoor) is pinged on WhatsApp + in-app. The ticket page shows the <em>escalation plan</em> (“resolve by …, Level 2 Shanbacker on …, Level 3 Javeed on …”).</li>
      </ul>
      <h4>Working a ticket (IT / department side)</h4>
      <ul>
        <li><strong>Quick replies</strong> — <em>Checking now</em> (→ In progress) · <em>Need more info from store</em> (→ Waiting on store, requester gets WhatsApp) · <em>Fixed, please confirm</em> (→ resolve flow). Comments and status changes stop the “silent ticket” clock.</li>
        <li><strong>Send to Procurement</strong> — a hardware / software need becomes a linked purchase request; the ticket waits as <em>pending procurement</em> and mirrors the PR's progress.</li>
        <li><strong>Resolve</strong> → the store gets “Is it fixed?” with one-tap stars (next chapter). If the store does not answer, reminders go out after 24 h (requester + store manager) and the ticket auto-closes after 3 days as <em>confirmed by timeout</em>.</li>
        <li>Setup tickets (from IT purchases) have a checklist and a sealed hand-over instead of the plain Resolve button.</li>
      </ul>
      <h4>Where to see tickets</h4>
      <ul>
        <li><strong>App:</strong> Helpdesk list (yours / your store / your department), the Home <em>Escalation board</em> card for leaders and IT, the ticket page with activity and alerts sent.</li>
        <li><strong>Portal:</strong> Ticketing Dashboard, Escalation Board, Ticket Routing (Level 1 / 2 / 3 per category, emergency days, engine settings), Categories, Visibility.</li>
      </ul>
    `,
  },
  {
    id: 'ops-helpdesk-engine', part: 'ops', title: 'Helpdesk — Escalation, SLA, reminders, reopen & reports',
    html: `
      <p>Everything below runs automatically every hour between 09:00 and 21:00 UAE; every knob is editable in Portal → Ticket Routing → <em>Helpdesk engine</em>.</p>
      <table class="m-tbl"><thead><tr><th>Rule</th><th>What happens</th><th>Default</th></tr></thead><tbody>
        <tr><td><strong>Escalation</strong></td><td>Open ticket older than the category's Level-2 day count → Level 2 is told (WhatsApp + in-app), status <em>escalated</em>; Level-3 likewise. <strong>Level 1 stays the owner</strong>; the trail is shown on the ticket and the board.</td><td>IT: Level 2 Shanbacker after 2 days, Level 3 Javeed after 3; emergency 1 / 2</td></tr>
        <tr><td><strong>Reply nudge</strong></td><td>Emergency ticket with no reply from IT for N working hours → owner nudged; from the 2nd nudge Level 2 is copied.</td><td>4 working hours (09–21), repeats every 4 h</td></tr>
        <tr><td><strong>SLA breach</strong></td><td>Non-emergency ticket past its type SLA → owner (WhatsApp + app) and requester (app) told; still open after 24 h → Level 2 copied. Red <em>SLA breached</em> badge.</td><td>cc after 24 h</td></tr>
        <tr><td><strong>Store confirmation</strong></td><td>Resolved but not confirmed → requester + store manager reminded daily; auto-closed as <em>timeout</em>.</td><td>after 24 h · close after 3 days</td></tr>
        <tr><td><strong>Reopen / follow-up</strong></td><td>Within the window the requester, store manager or director can <strong>Reopen</strong> (same owner, clocks restart, Level 2 told). After the window → <strong>Raise follow-up</strong> creates a linked ticket.</td><td>2 days</td></tr>
        <tr><td><strong>Repeat-issue alert</strong></td><td>Same store + same type reopened / followed-up N times in the window → Level 2 and Level 3 told once per window.</td><td>3 in 30 days</td></tr>
        <tr><td><strong>Weekly digest</strong></td><td>Monday: raised · emergencies · escalations · nudges · resolved · average resolution · within-1-day % · still open, per store — WhatsApp + in-app, Excel by e-mail.</td><td>Mon 09:00 → Javeed, Shanbacker</td></tr>
        <tr><td><strong>Daily plan</strong></td><td>Each assignee gets his open tickets sorted emergency → level → age, with 🚨 / L2 / OVERDUE markers.</td><td>09:00 Mon–Sat</td></tr>
        <tr><td><strong>Monthly scorecard</strong></td><td>Per store: raised, emergencies, resolved, average hours, within-SLA %, reopens, confirmations, escalations, repeat alerts, open now, store rating — with month-on-month ▲▼. To the store manager + director; all-stores to leadership with Excel.</td><td>1st of the month 09:00</td></tr>
      </tbody></table>
      <h4>Escalation Board (app + portal)</h4>
      <p>Tiles for Open · Emergency · Overdue · Level 2 · Level 3 · Silent 4 h+ · SLA breached, every open emergency / escalated ticket with who was informed and when, the last 7 days closed, repeat-issue alerts, low ratings (next chapter), the payment-corrections register and the store scorecard. Visible to directors, management, HODs, the IT head and anyone in a routing chain. Admins can preview / run the jobs from the portal.</p>
    `,
  },
  {
    id: 'ops-helpdesk-rating', part: 'ops', title: 'Helpdesk — Store rating & “Called the store”',
    html: `
      <ul>
        <li>When IT marks a ticket <strong>fixed</strong>, the requester gets a WhatsApp with <strong>five star links</strong> (★ Poor … ★★★★★ Excellent) and “No, still broken”. <strong>One tap = confirm + rate + close.</strong> The same stars are on the ticket page; the store manager / director may rate too.</li>
        <li>A closed ticket can still be rated or changed for <strong>14 days</strong>. Confirming without stars prompts the store once.</li>
        <li><strong>Low rating (≤ 2 stars)</strong> → IT Level 2 (Shanbacker) gets WhatsApp + in-app and the resolver is told. Shanbacker (or the ticket owner / IT head / admin) taps <strong>“Called the store”</strong> — on the ticket, on the Escalation Board or straight from the WhatsApp link — adds what was agreed, and the follow-up is logged on the ticket; the requester is told in-app.</li>
        <li>Ratings feed the monthly store scorecard (average ★, rated count, low ratings) and the Excel (with the follow-up note).</li>
      </ul>
    `,
  },
  {
    id: 'ops-pm-corrections', part: 'ops', title: 'Payment-mode corrections (JewelStep)',
    html: `
      <p><strong>What it is:</strong> a special Helpdesk type (IT &amp; Hardware → <em>JewelStep payment-mode correction</em>) for a bill recorded with the wrong payment mode — Cash instead of Card, Tabby instead of Tamara… It is structured so Finance can audit it.</p>
      <table class="m-tbl"><thead><tr><th>Step</th><th>Who</th><th>Detail</th></tr></thead><tbody>
        <tr><td>Raise</td><td>Cashier / salesperson</td><td>Invoice number &amp; date, amount, <em>recorded as</em> → <em>should be</em>, reason. The form shows live who will approve.</td></tr>
        <tr><td>Approve</td><td>By age of the invoice</td><td><strong>Same day</strong> → the Store Head (store manager). <strong>1–3 days</strong> → a Director, Finance copied. <strong>Over 3 days = late</strong> → a Director, Finance copied at once. The raiser never approves his own; if the Store Head raised it a Director approves.</td></tr>
        <tr><td>Correct</td><td>Fixed IT owner (Mansoor)</td><td>Only he can press <strong>Corrected in JewelStep</strong> (the ticket cannot be re-assigned); the store then confirms, Finance is told.</td></tr>
        <tr><td>Register</td><td>Finance · IT · management</td><td>App <em>Payment-mode corrections</em> (from the Escalation Board) and the portal board card: month · store · cashier filters, totals, late / open / corrected, Excel download. A weekly Excel goes to Finance + Javeed every Monday 09:00.</td></tr>
        <tr><td>Repeat-offender alert</td><td>Automatic</td><td>The same cashier reaches <strong>3 corrections in 30 days</strong> → the Store Head (the Director when the cashier is the Store Head) + Finance are told once per window; the ticket shows <em>REPEAT ×n</em>; the registers list offenders and “one away”.</td></tr>
        <tr><td><strong>Coaching note</strong></td><td>Store Head → Finance</td><td>On the alert (ticket page or registers) the Store Head / a director of that store writes what was discussed and agreed with the cashier. Finance (and everyone the alert went to) is told, then Finance taps <strong>Mark reviewed</strong> with an optional reply. Both appear on the ticket, the registers and the Excel columns <em>Coaching note</em> / <em>Finance review</em>.</td></tr>
      </tbody></table>
    `,
  },
  {
    id: 'ops-it-assets', part: 'ops', title: 'IT Assets register',
    html: `
      <p><strong>What it is:</strong> the list of company devices (laptops, phones, printers, POS…) with a tag <code>NJ-XXX-0001</code>, who holds each one and its history.</p>
      <ul>
        <li>IT (Shanbacker, Mansoor) adds devices, <strong>assigns</strong> them to a person / store, records <strong>returns</strong> and <strong>repairs</strong>; a damage ticket in the Helpdesk puts the asset in repair and resolving the ticket returns it to <em>Assigned</em>.</li>
        <li>Everyone sees <em>their own</em> devices in the app; Finance sees all; the register is in the portal (IT Assets) and the app (IT Assets tile for IT / Finance / admins).</li>
      </ul>
    `,
  },
  {
    id: 'ops-whatsapp-delivery', part: 'ops', title: 'WhatsApp delivery check',
    html: `
      <p><strong>What it is:</strong> a board (app → <em>WhatsApp delivery</em>; IT, Javeed, Tharique, admins) that lists every WhatsApp the system tried to send — who, when, which module — and, once ConnectPanels delivery receipts are connected, the tick per message: sent ✓, delivered ✓✓, read, failed, awaiting.</p>
      <ul>
        <li><strong>Flagged numbers</strong> (latest message failed / undelivered / awaiting) are listed on top and in an 11:00 daily digest to IT + the board.</li>
        <li>Each ticket and requisition shows its own alerts with the same ticks (“Alerts sent” block / Notifications card).</li>
        <li><strong>Connecting receipts:</strong> paste the webhook URL shown on the board (admins only) into ConnectPanels → Webhooks. Until then the board says plainly that receipts are not connected.</li>
      </ul>
    `,
  },
  {
    id: 'ops-password', part: 'ops', title: 'Passwords — forgot, change & policy',
    html: `
      <ul>
        <li><strong>Forgot password?</strong> (login screen) → enter your Employee ID → a 6-digit code arrives on your WhatsApp → set a new password (minimum 8 characters with upper- and lower-case, a digit and a symbol; never your date of birth or all numbers). Other devices are signed out.</li>
        <li><strong>Change password</strong> — Profile → <em>Change password</em>.</li>
        <li><strong>WhatsApp OTP login</strong> — the second tab on the login screen: Employee ID → code on WhatsApp → in.</li>
        <li><strong>Password policy switch</strong> (Portal → System Settings → Password Policy, admin / HR): when ON, anyone still using the date-of-birth default is asked to change it at next login.</li>
      </ul>
    `,
  },
"""

ADMIN_RESET = """  {
    id: 'ops-admin-reset', part: 'ops', title: 'Admin — Danger zone (reset Helpdesk & Procurement test data)',
    html: `
      <p><strong>SuperAdmin only</strong> — Portal → System Settings → bottom card. Use it after a round of testing to wipe test tickets and requisitions while keeping the real ones.</p>
      <ol>
        <li>The card lists every ticket and every requisition. <strong>Ticked = keep.</strong> Real records (e.g. TKT-2026-00004 ↔ PR-2026-0087) are pre-ticked; linked ticket ↔ PR pairs are always kept together.</li>
        <li><strong>Preview what will be deleted</strong> shows exactly how many records go from each place (tickets, activity, comments, hand-overs, notifications, WhatsApp logs, requisitions, POs, quotations, GRNs, invoices, audit trail, job logs, short links).</li>
        <li>Type <code>RESET</code> to enable <strong>Reset test data now</strong>. Number counters fall back to the highest kept number, so the next real ticket / PR continues the sequence.</li>
      </ol>
      <div class="m-callout m-warn">Settings, catalogue, suppliers, routing, overheads and reorder holds are never touched. Every reset is written to the audit log with who, when, what was kept.</div>
    `,
  },
"""

# insert the Procurement + Helpdesk blocks in place of the old ops-tickets section
s = re.sub(r"  \{\n    id: 'ops-tickets'.*?\n  \},\n", PROC + HELPDESK, s, count=1, flags=re.S)
# admin reset chapter right before Part 2
s = s.replace("  /* ----------------------------------------------------------------- TECH */", ADMIN_RESET + "  /* ----------------------------------------------------------------- TECH */", 1) if "/* ----------------------------------------------------------------- TECH */" in s else re.sub(r"(  \{\n    id: 'tech-architecture')", ADMIN_RESET + r"\1", s, count=1)

TECH = """  {
    id: 'tech-procurement', part: 'tech', title: 'Technical — Procurement',
    html: `
      <p><strong>Files:</strong> <code>routes/procurement.py</code> (requisitions, chain, lifecycle, inbox, dashboard), <code>procurement_alerts.py</code> (who is told, aging, delivery, PO-owner nudges, Store Head rule), <code>procurement_catalog.py</code> (categories · items · suppliers · PO owners), <code>procurement_budget.py</code>, <code>procurement_overheads.py</code>, <code>procurement_setup.py</code> (IT setup tickets), <code>procurement_joiner.py</code> (New Joiner Kit), <code>procurement_reorders.py</code> (holds / digest). SPA: <code>erp-procurement-frontend/</code> (Vite, served inside the portal); app card <code>frontend/components/MyRequisitionsCard.tsx</code> + <code>app/procurement/new-requisition.tsx</code>.</p>
      <table class="m-tbl"><tbody>
        <tr><td><code>POST /api/procurement/requisitions</code> <code>{submit}</code> · <code>PUT …/{id}</code> · <code>POST …/{id}/submit</code></td><td>Create / edit / submit. <code>_submit_fields()</code> → <code>_build_stages()</code> computes <code>stages[]</code>, <code>skipped_stages[]</code>, owners / validators / line managers, budget snapshot; <code>_after_submit()</code> alerts the first stage and (pt.332) sends the Store-Head FYI.</td></tr>
        <tr><td><code>POST …/{id}/approve | return | reject | hand-back</code></td><td><code>_can_act()</code> per stage; <code>_finish_stage()</code> advances (<code>_next_stage()</code>), auto-clears consecutive stages held by one person, records the Finance override, triggers setup tickets and the Ready-for-PO alert.</td></tr>
        <tr><td><code>store_head_ids(pr, heads)</code></td><td>Director; manager only when no director; <strong>[] when the director is the requester</strong> → stage skipped (<code>store_head_self_raised()</code>, <code>above_store_head()</code> → FYI to director_id / manager_id / hod_id of the requester else zonal / cluster directors covering the branch, minus people already in the chain).</td></tr>
        <tr><td><code>POST …/{id}/external-po · goods-received · invoice-submitted · bill-cleared</code></td><td>Post-approval lifecycle (<code>POST_APPROVAL</code> statuses, <code>DOC_KIND</code> attachment tags).</td></tr>
        <tr><td><code>GET /approvals/inbox</code> · <code>GET /my-summary</code></td><td>Inbox by caps + <code>_inbox_filter()</code>; the app card payload (<code>_pr_steps()</code> chain, <code>can_raise</code>).</td></tr>
        <tr><td>Jobs</td><td><code>run_aging_check</code> (2 wd, cc managers then <code>aging_cc_ids</code>), <code>run_po_owner_reminders</code> (3 / 8 wd), <code>run_delivery_reminders</code>, Monday overstock digest — all SAFETY_MODE-gated.</td></tr>
      </tbody></table>
      <p><strong>Collections:</strong> <code>proc_requisitions</code>, <code>proc_purchase_orders</code>, <code>proc_quotations</code>, <code>proc_grns</code>, <code>proc_invoices</code>, <code>proc_stock_movements</code>, <code>proc_files</code>, <code>proc_categories</code> (<code>owner_ids</code>, <code>validator_ids</code>, <code>po_issuer_ids</code>), <code>proc_items</code>, <code>proc_suppliers</code>, <code>proc_settings</code> (approver lists, thresholds, aging, item steps, role profiles), <code>proc_budgets</code>, <code>proc_overheads</code>, <code>proc_counters</code> (PR / PO / GRN / SINV per year), <code>proc_audit</code>, <code>proc_notify_log</code>, <code>proc_aging_log</code>, <code>proc_delivery_log</code>, <code>proc_po_nudge_log</code>, <code>proc_digest_log</code>, <code>proc_short_links</code>.</p>
    `,
  },
  {
    id: 'tech-helpdesk', part: 'tech', title: 'Technical — Helpdesk v2 (escalation engine, rating, payment corrections)',
    html: `
      <p><strong>Files:</strong> <code>routes/tickets.py</code> (CRUD, approve, assign, resolve / confirm, send-to-procurement), <code>ticket_escalation.py</code> (engine settings, escalations, reply nudges, Escalation Board, <code>_ping()</code>), <code>ticket_jobs.py</code> (digest Excel, daily plan, trend, confirmation nudges, SLA, scorecard), <code>ticket_actions.py</code> (quick replies, reopen, follow-up), <code>ticket_rating.py</code> (stars, low-rating alert + “Called the store”), <code>ticket_payment.py</code> (ITH017 corrections, register, repeat-offender alert, coaching note / Finance review), <code>ticket_setup.py</code> (checklists, sealed hand-over), <code>admin_test_data.py</code> (Danger zone). Expo: <code>app/tickets/*</code>, <code>components/tickets/*</code>, <code>components/home/EscalationBoardCard.tsx</code>. Portal: <code>static/js/admin-tickets.js</code>.</p>
      <table class="m-tbl"><tbody>
        <tr><td><code>GET/PUT /api/tickets/escalation/settings</code></td><td><code>helpdesk_engine_settings</code> — nudge hours, working window, digest, quick replies, reopen days, daily plan, trend, confirmation, SLA cc, scorecard, PM owner / Finance / register / repeat threshold, rating days / low-rating max.</td></tr>
        <tr><td><code>GET …/escalation/board</code> · <code>/status</code> · <code>POST …/run-now</code> (escalations, nudges, digest, daily-plan, confirm-nudges, sla, scorecard)</td><td>Board payload + manual job runs (admins / IT head). Hourly <code>_loop</code> runs all jobs 09–21 UAE.</td></tr>
        <tr><td><code>POST /api/tickets/{id}/rate</code> · <code>…/low-rating/follow-up</code> · <code>GET …/escalation/low-ratings</code></td><td>Requester or store manager / director rates; <code>after_rated()</code> copies Level 2 on ≤ <code>low_rating_max</code>; follow-up by Level 2 / owner / IT head / admins (idempotent).</td></tr>
        <tr><td><code>GET /api/payment-corrections</code> (<code>month · store · cashier</code>) · <code>/excel</code> · <code>/repeat-offenders</code></td><td>Register (board access ∪ Finance ∪ PM owner). <code>check_repeat_offender()</code> on create; <code>repeat_summary(now, actor)</code> adds <code>alert_id · coaching · review · can_coach · can_review</code>.</td></tr>
        <tr><td><code>POST /api/payment-corrections/repeat-offenders/{alert_id}/coaching | review</code></td><td>pt.332 — Store Head group (branch manager / director, directors covering the store, alert recipients minus Finance, admins) writes the note (≥ 5 chars, history kept); Finance (<code>pm_finance_ids</code> / admins) marks reviewed. Mirrored to <code>tickets.payment_correction.repeat_alert</code>, activity <code>coaching_note</code> / <code>coaching_reviewed</code>, log kinds <code>pm_coaching</code> / <code>pm_review</code>, in-app types <code>pm_coaching_note</code> / <code>pm_coaching_reviewed</code>; <code>ticket.repeat</code> on GET /tickets/{id}.</td></tr>
        <tr><td><code>GET /api/admin/test-data/inventory</code> · <code>POST …/reset</code></td><td>SuperAdmin; closure of kept tickets ↔ PRs; <code>confirm:"RESET"</code>; counters → highest kept; <code>test_data_resets</code> + <code>audit_log</code>.</td></tr>
      </tbody></table>
      <p><strong>Collections:</strong> <code>tickets</code> (<code>escalation_history</code>, <code>reply_nudges</code>, <code>sla_breach</code>, <code>reopen_history</code>, <code>store_rating</code>, <code>low_rating_alert</code>, <code>payment_correction</code>, <code>setup_checklist</code>, <code>handover_meta</code>), <code>ticket_activity</code>, <code>ticket_comments</code>, <code>ticket_escalation_log</code> (every job run), <code>ticket_trend_alerts</code>, <code>pm_repeat_alerts</code>, <code>ticket_handovers</code> (Fernet-encrypted), <code>ticket_counters</code>, <code>ticket_routing_settings</code>, <code>ticket_categories</code>, <code>whatsapp_send_log</code> + <code>whatsapp_delivery_receipts</code>.</p>
    `,
  },
"""
s = re.sub(r"(  \{\n    id: 'tech-integrations')", TECH + r"\1", s, count=1)
s = s.replace("<tr><td>Tickets</td><td><code>routes/tickets*</code> / helpdesk routes</td><td>Routing to department HOD, categories, SLA, visibility.</td></tr>",
              "<tr><td>Tickets</td><td><code>routes/tickets*</code> — see “Technical — Helpdesk v2”</td><td>Routing Level 1 / 2 / 3, escalation engine, rating, payment corrections, setup tickets.</td></tr>")

ACCESS_OLD = "  'ops-tickets': ['ticket-dashboard', 'helpdesk-settings'],\n"
ACCESS_NEW = """  'ops-procurement': ['procurement'],
  'ops-procurement-chain': ['procurement'],
  'ops-procurement-after': ['procurement'],
  'ops-procurement-money': ['procurement'],
  'ops-tickets': ['ticket-dashboard', 'helpdesk-settings', 'escalation-board', 'ticket-routing'],
  'ops-helpdesk-engine': ['ticket-dashboard', 'helpdesk-settings', 'escalation-board', 'ticket-routing'],
  'ops-helpdesk-rating': ['ticket-dashboard', 'helpdesk-settings', 'escalation-board', 'ticket-routing'],
  'ops-pm-corrections': ['ticket-dashboard', 'escalation-board', 'ticket-routing', 'procurement'],
  'ops-it-assets': ['it-assets'],
  'ops-whatsapp-delivery': ['escalation-board', 'ticket-routing', 'notification-center'],
  'ops-admin-reset': ['settings'],
"""
assert ACCESS_OLD in s
s = s.replace(ACCESS_OLD, ACCESS_NEW, 1)
open(P, "w", encoding="utf-8").write(s)
print("manual updated", len(s))
