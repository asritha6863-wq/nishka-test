/* ==========================================================================
   Nishka One — In-App Manual / Help  (pt.214)
   A browsable + printable operations & technical manual for the whole app.
   Rendered inside the Admin Portal via renderManual(container). All content
   lives in MANUAL_SECTIONS so the table-of-contents, live search and the
   printable/PDF version are all built from one source of truth.
   ========================================================================== */

const MANUAL_VERSION = 'Edition 2.1 · October 2026';

// Each section: { id, part('intro'|'ops'|'tech'), title, html }
const MANUAL_SECTIONS = [
  /* ---------------------------------------------------------------- INTRO */
  {
    id: 'overview', part: 'intro', title: 'Welcome & Overview',
    html: `
      <p><strong>Nishka One</strong> is the performance, inventory and customer-management platform for Nishka Jewellery (UAE). It has two faces that share one database:</p>
      <ul>
        <li><strong>Mobile app</strong> — for directors, managers and sales staff (dashboards, targets, walk-ins, stock turn, CRM on the phone).</li>
        <li><strong>Web Admin Portal</strong> — for the head office / admins (uploads, deep analysis, settings, HR, tickets, security). You are reading this manual inside the portal.</li>
      </ul>
      <div class="m-callout m-info"><strong>House rules baked into the whole app:</strong>
        <ul>
          <li><strong>Dates</strong> are always shown as <code>DD/MM/YYYY</code>.</li>
          <li>All times/aggregations use the <strong>UAE timezone</strong>.</li>
          <li>Money is in <strong>AED</strong>; gold weight in <strong>grams</strong>; diamonds in <strong>carats</strong>.</li>
          <li><strong>Role-based privacy</strong> is strict — people only ever see the branches and staff they are entitled to (see the next section).</li>
          <li><strong>Screenshot protection</strong> is active on sensitive screens.</li>
        </ul>
      </div>
      <p class="m-muted">This manual has two parts. <strong>Part 1 — How to use</strong> is plain-English, step-by-step, for everyday staff. <strong>Part 2 — Technical reference</strong> is for developers (APIs, database, files, rules). Use the search box at the top to jump to anything.</p>
    `,
  },
  {
    id: 'whats-new', part: 'intro', title: "What's New",
    html: `
      <p class="m-muted">Recent updates to Nishka One — newest first. Edition 2 adds the whole Procurement module and the Helpdesk v2 engine.</p>
      <div class="m-changelog">
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Purchase order PDF — supplier block, Dirham sign, words · Brand &amp; Model on requests.</strong> The supplier block now prints Address line 1 + line 2, Contact person, Email, Phone, TRN and Website on their own labelled lines; the company phone comes only from Settings (blank = not printed); amounts carry the new UAE Dirham sign instead of “AED” and the words read “Four thousand two hundred dirhams only”. Requests have Brand and Model no. per item — they print in the PO's Brand column and under the item. In the app, admins can now set the store × category turn target too (pencil next to the category).</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Stock Turn — downloads fixed · targets from the app · target history.</strong> Export Excel / PDF no longer fails with “download link has expired” after the tab sat idle (the link is refreshed just before it opens) and the file now follows the <em>store</em> you selected. In the app, SuperAdmin &amp; co. tap the pencil next to a product type or karat in Stock Turn → Value to set or clear its turn target (optionally for every store). The Turn Goals &amp; Targets window gains a <em>Target history</em> — who changed which goal / target and when — with a one-tap <em>Restore to before</em>.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Stock Turn — karat presets · Monday trailing digest · type keyword preview · drill-down in the app.</strong> In <em>Turn Goals &amp; Targets</em> type one 22K / 18K / 14K set (coins 24K / 22K) and <em>Apply to every type &amp; every store</em> — blanks only, or tick <em>Overwrite</em>. Every Monday 10:30 UAE each store Director gets a WhatsApp + in-app <em>trailing digest</em> of their stores' lines turning more than 25 % below target (threshold, time, worst-N and extra chain-wide recipients are set in the same window; <em>Preview</em> / <em>Send me a test</em> buttons). Click any product-type chip to see the real product names it catches (and what lands in <em>Other</em>); a new custom type previews its matches live as you type. The app's Stock Turn → Value view now opens product-type and karat rows with the same <em>Target … · −% trailing</em> notes.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Stock Turn — one “Turn Goals &amp; Targets” window · every type &amp; karat · how far you trail.</strong> The two buttons (top of Stock Turn and inside Value Turn) now open the <em>same</em> window; the Value Turn one lands straight on the product-type targets. Every product type always shows its karat boxes — <em>jewellery 22K · 18K · 14K, coins &amp; bars 24K · 22K</em> — for every store, stock or not. New built-in types: Chain Pendant, Anklet, Mogappu, Black Beads, Nosepin, Chutty / Tikka, Armlet, Matty (+ <em>Other</em> for anything unmatched), and admins can add their own types with the words found in product names. In the Value Turn drill-down every type and karat row shows <em>Target 1.10× · −85% trailing</em> (red) or <em>+12% ✓</em> (green); the “Below target” panel now names the karat. Fixed: “22 KARAT …” names were being read as <em>Bangle</em> (KARA) and ear rings as <em>Ring</em> — chains / earrings are classified correctly now.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Signatures — status board, one-tap sign links, draw for others.</strong> Home (app) and the Procurement dashboard show which draft POs still wait on a signature and who is missing, with <em>Remind</em>. Reminders carry a one-tap link that opens the signature pad for that PO. Admins / HR / Procurement can draw or upload a signature on a missing signer's behalf (recorded in the PO history). The pad records pen pressure for a natural stroke.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Official logo on the PO · e-mail the PO to the supplier · signature guard · supplier history.</strong> The PO PDF now carries the <em>Nishka logo</em> top-right (SuperAdmin can replace it under Procurement → Settings → Company details). On an issued PO, <em>E-mail to supplier</em> sends the PDF to the supplier's address in one tap — sender and the category's PO owners are copied, and the PO shows <em>✉ PO e-mailed</em> with date and version. A PO cannot be <em>issued</em> or <em>e-mailed</em> while any of the three signature boxes is blank: the signers are nudged (WhatsApp + in-app, daily at 10:00 UAE, Mon–Sat) and the PO page shows who is missing with a <em>Remind signers</em> button. Click a supplier to open its page — contact, scorecard and every PO with PDF version, delivery and e-mail status.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>New purchase-order PDF.</strong> “Generate PO” now produces the approved Nishka layout — company header, pink band, Delivery-to / Invoice-to / Supplier blocks, item table with brand, VAT, amount in words, payment terms, REF # and three signature boxes with uploaded signatures. Print details (brand, valid till, credit period, quotation ref) are edited on the PO; signatures under Profile → Signature.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>“Where is my request?” timeline · spare reservation · HR kit editor &amp; preview.</strong> Every ticket now opens with one <em>Where is my request?</em> strip — ticket hops, each Procurement approval (who / when), PO, goods received, ready for collection, received. IT can <em>Reserve</em> a spare for a ticket while it is being prepared (other tickets see it locked; released on close / hand-back / after 7 days). HR gets a <em>New-joiner kits</em> editor on Employee Management and, on the Add-employee form, a live preview of what Save will raise — with a tick-box to skip it for re-hires.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>Spare device check · new-joiner automation · request tracker.</strong> On a device request IT now sees the <em>spares already in IT stock</em> and hands one over from the ticket (or registers a spare on the spot). When HR saves a new employee the <em>kit for that designation</em> is raised automatically (laptop + mobile for store leadership, laptop + monitor + headset for HO office staff, IDs-only setup ticket for the sales floor). The requester is <em>kept posted</em>: in-app at every step, WhatsApp at the big moments (sent to Procurement · fully approved · arrived / spare ready). This edition also adds <strong>annotated screenshots</strong> to the Procurement and Helpdesk chapters.</div></div>
        <div class="m-cl"><span class="m-cl-date">Oct 2026</span><div><strong>“Request new laptop / mobile / device” + “For whom”.</strong> Staff with the app only raise a device request in the Helpdesk (device type + who it is for); IT gets it with <em>Replace (buy)</em> already set and sends it to Procurement in one tap. Tickets and requisitions now carry a proper <em>For whom</em> person, which pre-fills the IT setup &amp; hand-over ticket.</div></div>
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
  {
    id: 'roles-privacy', part: 'intro', title: 'Roles & Privacy Model',
    html: `
      <p>Every person has a <strong>role</strong> and a <strong>branch scope</strong>. Together they decide what data is visible.</p>
      <table class="m-tbl">
        <thead><tr><th>Role</th><th>Typical person</th><th>Sees</th></tr></thead>
        <tbody>
          <tr><td><strong>SuperAdmin</strong></td><td>System owner</td><td>Everything, all branches, all settings.</td></tr>
          <tr><td><strong>Chairman / MD / COO</strong></td><td>Leadership</td><td>All branches, company-wide analytics &amp; settings.</td></tr>
          <tr><td><strong>HR</strong></td><td>HR team</td><td>All staff records, HR modules, reviews, scheduler.</td></tr>
          <tr><td><strong>Director</strong></td><td>Store head</td><td>Only their assigned branch(es) — staff, targets, sales, stock, walk-ins for those stores.</td></tr>
          <tr><td><strong>Manager</strong></td><td>Store manager</td><td>Their store's operational views (some admin actions hidden).</td></tr>
          <tr><td><strong>Employee</strong></td><td>Sales staff</td><td>Their own performance + their store leaderboard; extra views only if explicitly granted.</td></tr>
        </tbody>
      </table>
      <div class="m-callout m-info"><strong>Portal Access whitelist:</strong> beyond the role, a person can be granted specific portal modules (e.g. a CRM incharge who only sees the CRM module). Leadership/admins bypass the whitelist and see all permitted modules.</div>
      <p><strong>Why this matters:</strong> a HAMDAN director cannot see BARSHA's numbers; a store employee cannot see another store's leaderboard. Privacy is enforced on the <em>server</em>, not just hidden in the UI.</p>
    `,
  },
  {
    id: 'getting-started', part: 'intro', title: 'Logging In & Getting Around',
    html: `
      <h4>Logging in</h4>
      <ol>
        <li>Open the app (mobile) or the portal (web).</li>
        <li>Enter your <strong>Employee ID</strong> and <strong>password</strong>. (Default password is your date of birth as <code>DDMMYYYY</code> unless changed.)</li>
        <li>Optionally use the <strong>WhatsApp OTP</strong> login tab (enter your Employee ID; a one-time code is sent to your registered number).</li>
      </ol>
      <h4>Getting around the portal</h4>
      <ul>
        <li>The <strong>left sidebar</strong> lists every module you're allowed to open. Click one to load it in the main panel.</li>
        <li>Modules are colour-grouped (Sales in gold, Stock in teal, Security in red, etc.).</li>
        <li>This <strong>Manual / Help</strong> item is always at the top — come back any time.</li>
      </ul>
      <div class="m-callout m-warn"><strong>Preview vs Live:</strong> the test/preview site runs in <strong>Safety Mode</strong> — bulk uploads and deletes are disabled so nothing real is changed. The live site (Render) has them enabled. After code changes, the backend must be <strong>redeployed on Render</strong> for staff to see them.</div>
    `,
  },

  /* --------------------------------------------------- PART 1 — HOW TO USE */
  {
    id: 'ops-stock-turn', part: 'ops', title: 'Stock Turn (Inventory Velocity)',
    html: `
      <p><strong>What it is:</strong> shows how fast each store's inventory is selling, by category. A high "turn" means stock is moving; a low turn means it's sitting.</p>
      <p><strong>Who uses it:</strong> directors (their store) and leadership/admins (all stores). Open it from the sidebar → <em>Stock Turn</em>, or on the phone under the director tools.</p>

      <h4>Two ways to look at turn</h4>
      <ul>
        <li><strong>Weight Turn</strong> (default) — turn measured by grams sold vs average grams in stock. Best for gold.</li>
        <li><strong>Value Turn</strong> — tap <em>Value Turn</em> to switch to AED value sold vs AED stock. Best for studded/diamond. It also shows dead-stock and overstock flags and a <em>proposed stock</em> level per line.</li>
      </ul>

      <h4>Reading the colours</h4>
      <ul>
        <li><span class="m-pill" style="background:#d1fae5;color:#047857">Green</span> — meeting or beating the target turn.</li>
        <li><span class="m-pill" style="background:#fef3c7;color:#92400e">Amber</span> — slow, watch it.</li>
        <li><span class="m-pill" style="background:#fee2e2;color:#b91c1c">Red / Dead / Overstocked</span> — not moving; act (promote, transfer, reduce buying).</li>
      </ul>

      <h4>Setting the target turn (Turn Goals)</h4>
      <p>Click <strong>Turn Goals</strong> (also called <em>Targets</em> in Value Turn). You can set targets at three levels:</p>
      <ol>
        <li><strong>Company defaults</strong> — Gold/Other Jewellery (×), Gold Coins &amp; Bars (×), Diamond Jewellery (×), and a Diamond value rate.</li>
        <li><strong>Per-store grid</strong> — a table of every store × the 6 categories; type a number to override the default for that store + category (blank = use default).</li>
        <li><strong>Product-type targets</strong> — the finest level: pick a store + category, then set a target per product type (Chain / Bangle / Ring…).</li>
      </ol>
      <p>Then click <strong>Save goals &amp; targets</strong>.</p>

      <h4>Uploading stock</h4>
      <p>Stock Turn needs a <strong>Daily Current Stock</strong> file (per branch &amp; date). Use <em>Upload</em> in Stock Turn (admins). Category &amp; branch average stock is auto-filled from your daily uploads; per-product diamond weight still needs the stock template.</p>
      <div class="m-callout m-tip"><strong>Tip:</strong> alerts (dead / slow / overstocked counts) sit at the top — tap them to jump straight to the problem lines.</div>
    `,
  },
  {
    id: 'ops-scrap', part: 'ops', title: 'Scrap & Dust + Gold Rates',
    html: `
      <p><strong>What it is:</strong> "Scrap &amp; Dust" is the old / exchanged gold each store is holding for melting. It is tracked <em>separately</em> and is <strong>never</strong> counted in stock turn. The panel estimates the pure gold in that scrap and its AED melt value.</p>

      <h4>Estimated Fine Gold (24K)</h4>
      <p>ERP net-weight for scrap is unreliable, so the app estimates the pure gold from the <em>karat mix × gross weight</em> (e.g. 22K contributes 22/24 of its gross). "Unmarked" grams (no karat) are shown separately.</p>

      <h4>The daily 24K gold rate</h4>
      <ul>
        <li><strong>Default rate</strong> — set the shop's 24K AED/gram in the panel header ("Default 24K AED/g"). It values every store's scrap.</li>
        <li><strong>Per-store override</strong> — each store row has its own rate box. Enter a rate to override the default for that store (blank/0 = use the default). The panel shows the effective rate and whether it's the <em>store</em> or <em>default</em> rate.</li>
        <li><strong>Set from the phone too</strong> — admins get a <em>Rate</em> button on the mobile Scrap card that opens a modal to set the default + each store's rate.</li>
        <li><strong>On upload</strong> — when Tharique uploads gold sales, the app prompts for "Today's 24K gold rate" so it's never forgotten.</li>
      </ul>
      <div class="m-callout m-info"><strong>Who can set the rate:</strong> admins only (leadership + the named uploader). Everyone else sees the values read-only.</div>

      <h4>Rate change log</h4>
      <p>Every rate change is recorded. On the web, click <strong>Rate log</strong> in the panel header; on the phone, open the <em>Rate</em> modal and tap <strong>Change log</strong>. Each entry shows the scope (default / store), the old → new value, when, and who changed it.</p>

      <h4>Nudging a store</h4>
      <p>Each store row has a <strong>Send</strong> (WhatsApp) button to nudge that branch to send its scrap for melting; <strong>Send All</strong> pushes every store. Admins can <strong>Clear</strong> a store's scrap once melted (with an Undo and a clear-history log).</p>
    `,
  },
  {
    id: 'ops-sales-gp', part: 'ops', title: 'Sales Analysis & Gross Profit',
    html: `
      <p><strong>What it is:</strong> upload the daily/period sales Excel and get sales, gross profit, margins, and per-salesperson / per-branch breakdowns. Open <em>Sales Analysis</em> in the sidebar.</p>

      <h4>Uploading</h4>
      <ol>
        <li>Upload the <strong>Gold</strong> sales file and (separately) the <strong>Diamond/studded</strong> file.</li>
        <li>Pick a date range and click <strong>Load Data</strong>.</li>
        <li>After a gold upload you'll be asked for <strong>today's 24K gold rate</strong> (used by Stock Turn scrap).</li>
      </ol>

      <h4>Gross Profit safeguards (reclaim &amp; caps)</h4>
      <p>Some invoice rows show an implausibly high profit (data quirks). The app auto-<strong>caps</strong> such rows so totals aren't inflated. If a high-profit row is genuine, an authorised user (Tharique / Javeed / SuperAdmin) can <strong>reclaim</strong> its barcode so its profit counts in full again.</p>

      <h4>The "Matches Excel" badge <span class="m-pill" style="background:#059669;color:#fff">✓</span></h4>
      <p>On the Gross Profit card:</p>
      <ul>
        <li>A green <strong>✓ Matches Excel</strong> means the reported profit (including everything you've reclaimed) reconciles <strong>1:1 with the raw uploaded Excel</strong> — nothing is being capped away.</li>
        <li>An amber <strong>"N rows capped · AED X vs Excel — View GP exclusions"</strong> means some profit is still being held back. Click it to review the flagged rows and reclaim any that are genuine — the badge turns green once it all reconciles.</li>
      </ul>
      <div class="m-callout m-tip"><strong>Tip:</strong> use the green tick as your "reconciliation done" signal for the day's numbers.</div>

      <h4>GP alerts</h4>
      <p>The app watches Gross-Profit % against floors/ceilings per purity and flags branches that fall outside. Recipients and thresholds are configured in the GP-alert settings; alerts also appear in-app for leadership.</p>
    `,
  },
  {
    id: 'ops-dashboard-leaderboard', part: 'ops', title: 'Sales Dashboard & Leaderboards',
    html: `
      <p><strong>What it is:</strong> the day-to-day sales picture — turnover, gross profit, bills, targets and rankings.</p>
      <ul>
        <li><strong>KPI cards</strong> — turnover (net), gross profit, average sale/day, bills. Tap a card for its breakdown.</li>
        <li><strong>Targets &amp; incentive forecast</strong> — how you're tracking against the month's target and the incentive it implies.</li>
        <li><strong>Leaderboard / Store Ranking</strong> — staff and stores ranked by performance. Staff see their own store; leadership see all.</li>
        <li><strong>Stock Velocity Radar</strong> — a visual of which categories are moving vs stuck, with save-able views and drill-downs.</li>
        <li><strong>Trends &amp; pivots</strong> — compare periods, pivot by branch/category/salesperson, export to Excel.</li>
      </ul>
      <div class="m-callout m-info">Everything here respects your branch scope automatically.</div>
    `,
  },
  {
    id: 'ops-crm', part: 'ops', title: 'CRM (Customers, Occasions & Wishes)',
    html: `
      <p><strong>What it is:</strong> the customer book — contacts, their special occasions (birthdays, anniversaries) and wish-lists, so stores can reach out at the right time.</p>
      <ul>
        <li><strong>Contacts</strong> — customer directory with purchase history and notes.</li>
        <li><strong>Occasions</strong> — upcoming birthdays/anniversaries to trigger a friendly message.</li>
        <li><strong>Wishes</strong> — items a customer is interested in.</li>
        <li><strong>Import / Sync</strong> — bring customers in from your source; store-scoped users only import their own store.</li>
        <li><strong>Wishing reports</strong> — scheduled reminders so no occasion is missed.</li>
      </ul>
      <div class="m-callout m-info"><strong>Scope:</strong> "view-all" CRM users see every store; store-scoped CRM users (e.g. a branch coordinator) see and manage only their branch's customers.</div>
    `,
  },
  {
    id: 'ops-hr', part: 'ops', title: 'HR, Team & Performance Reviews',
    html: `
      <p><strong>What it is:</strong> managing people — records, positions, targets, reviews and scheduling.</p>
      <ul>
        <li><strong>Employee Management</strong> — staff records (role, branch, contact, work email, DOB). New hires auto-inherit their branch's director.</li>
        <li><strong>Team Assignment</strong> — set who reports to which director. Staff with no Director / Manager of their own automatically follow their store's heads in <strong>Branches</strong>.</li>
        <li><strong>Sales Targets</strong> — directors set a single monthly Gross-Profit target per branch, then distribute it across the team.</li>
        <li><strong>Performance Reviews / Score Dashboard</strong> — periodic reviews and scores; a director only sees their own branch's roster.</li>
        <li><strong>HR Scheduler</strong> — shifts, weekly-offs, holidays, leave accrual.</li>
      </ul>
    `,
  },
  {
    id: 'ops-walkins', part: 'ops', title: 'Walk-Ins',
    html: `
      <p><strong>What it is:</strong> capturing store footfall — how many people walked in, how many bills, and the conversion %. This powers the daily WhatsApp store summary.</p>
      <ul>
        <li>Staff log walk-ins for the day; the app computes conversion (bills ÷ walk-ins).</li>
        <li><strong>Walk-Ins Admin</strong> (portal) manages the data and the combined report.</li>
        <li>A <strong>daily combined WhatsApp report</strong> lists each store's walk-ins / bills / conversion for today and yesterday.</li>
      </ul>
    `,
  },
  {
    id: 'ops-nudges', part: 'ops', title: 'WhatsApp & Email Nudges',
    html: `
      <p><strong>What it is:</strong> automated messages that keep everyone on track without manual chasing.</p>
      <ul>
        <li><strong>WhatsApp</strong> (via ConnectPanels/Engati): scrap-for-melting nudges, daily walk-in summary, morning brief, target/leaderboard pushes.</li>
        <li><strong>Email</strong> (via Microsoft 365): target digests, GP-alert emails, scheduled reports.</li>
      </ul>
      <div class="m-callout m-info"><strong>Email Settings</strong> (portal) controls who receives target digests &amp; GP alerts, and the <strong>allowed company email domains</strong> (so only real company mailboxes are used). <strong>Scheduled Reports</strong> controls timing.</div>
      <div class="m-callout m-warn">WhatsApp delivery depends on the ConnectPanels account being configured on your side. The approved "combined" WhatsApp template has fixed store slots — adding a store to that specific template needs re-approval with the provider.</div>
    `,
  },
  {
    id: 'ops-incentives', part: 'ops', title: 'Incentives',
    html: `
      <p><strong>What it is:</strong> turning performance into payouts.</p>
      <ul>
        <li><strong>Incentive Settings</strong> — the slabs/rules that convert achievement into incentive.</li>
        <li><strong>Incentive Calculator</strong> — preview what a given performance earns.</li>
        <li><strong>Pool Distribution</strong> — share a pool across a team; the sidebar shows a red badge for outstanding payouts.</li>
        <li><strong>Zero-Making Exemptions</strong> — items excluded from making-charge based incentive.</li>
      </ul>
    `,
  },
  {
    id: 'ops-procurement', part: 'ops', title: 'Procurement — Raising a requisition',
    html: `
      <p><strong>What it is:</strong> one place to ask for anything the company buys (IT &amp; electronics, stationery, gold / diamond stock, services), to get a <em>supplier bill</em> approved, or to have the HO store <em>issue</em> stock to a shop. Every request gets a number <code>PR-YYYY-NNNN</code> and travels through a fixed approval chain (next chapter).</p>
      <h4>Who can raise one, and from where</h4>
      <ul>
        <li><strong>Store managers &amp; store directors</strong> for their own store(s); <strong>HO staff</strong> for their department; the <strong>procurement team</strong>, <strong>category heads</strong> and admins for anyone.</li>
        <li><strong>Everyone else (app only, no “New” button):</strong> Helpdesk → IT &amp; Hardware → <strong>Request new laptop / mobile / device</strong> — pick the device type and <em>for whom</em>. Your store manager approves the need, IT checks for a spare, and with one tap sends it to Procurement as a purchase request in your name. The full chain then runs as below.</li>
        <li><strong>For whom</strong> — on the request form pick the colleague the item is for; the IT setup &amp; hand-over ticket is opened in their name and they tap <em>Received</em> when it arrives.</li>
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
      <h4>New joiners — the kit raises itself</h4>
      <ul>
        <li>When HR saves a new employee record, Nishka One looks up the <strong>role profile</strong> for that designation (Procurement → Settings → Role profiles) and acts at once — nobody has to open Procurement:</li>
        <li><strong>Store leadership</strong> (directors, managers) → a <em>New joiner kit</em> requisition for <strong>Laptop + Mobile phone</strong>, raised in HR's name <em>for</em> the joiner, needed by the joining date, and sent into the normal chain. <strong>HO office staff</strong> → Laptop + 24" Monitor + Headset. <strong>IT team</strong> → Laptop.</li>
        <li><strong>Sales floor</strong> (sales, guest relations, cashiers, barcoding, drivers) → no hardware; an <strong>IT setup ticket</strong> (user IDs: JewelStep, Nishka One login, store WhatsApp group) is opened straight to IT in the joiner's name.</li>
        <li>Unknown designation → HR and the IT head get a one-tap <em>“pick the kit”</em> alert; add the designation to a role profile and it is automatic next time. HR is told in-app whenever a kit or setup ticket was raised.</li>
        <li><strong>Editing the kits (HR / IT)</strong> — Portal → Employee Management → <em>🧰 New-joiner kits</em>: each kit's name, the designations and roles it covers, the hardware items with quantities (from the Procurement catalogue, with the estimate) and the access steps IT performs. Admins can also edit the same kits in Procurement → Settings.</li>
        <li><strong>Preview before you save</strong> — on the Add-employee form, as you pick role / designation / joining date, the “On Save, Nishka One will raise…” box shows the exact kit lines, the approval chain and the IT setup steps. Untick <em>Raise the kit automatically on save</em> for a re-hire who keeps their device — nothing is raised, and you can still use New requisition → New joiner kit later.</li>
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
      <h4>Did the approver get it?</h4>
      <ul>
        <li>While a request waits for approval, its page (portal and phone app) shows <strong>What the approver was sent</strong>: when the request reached them, each time it was sent again or reminded, and for WhatsApp / e-mail / app bell whether it went (or why not — e.g. no mobile number on their profile). <em>Resend approval link</em> sends a fresh one.</li>
      </ul>
      <h4>Raised it for someone else — Hand over</h4>
      <ul>
        <li>Open the request → <strong>Hand over</strong> → type the person's name → (optional note) → <strong>Hand over to …</strong>. The request <em>and its purchase order</em> move into that person's name: it shows under their own requests, they get the reminders, ask Accounts for the payment and confirm the goods.</li>
        <li>Who can: the person the request is under, and admins (Javeed / Super Admin). The person who gave it away can still open it and gets the in-app updates. The Timeline keeps who handed it to whom; the PO keeps who created it.</li>
        <li>Not possible: a closed / cancelled / rejected request · a person without Procurement (turn it on in Permission Center first) · one of the request's own approvers while it is still waiting for approval.</li>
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
      <h4>The PO document (Generate PO)</h4>
      <ul>
        <li>Open the purchase order → <strong>Generate PO (PDF)</strong>. The PDF follows the approved Nishka layout: date + company header with the NISHKA wordmark, the pink <em>PURCHASE ORDER</em> band, <strong>Delivery to</strong> (the ordering store's address and phone from Branch Management; HO when the store has none) and <strong>Invoice to</strong> (always HO), <strong>Supplier information</strong> with PO number · PO date · Valid till · Version · Credit period · Currency, the item table (SI NO · Item · Brand · Price/Unit · Quantity · Amount), Total / VAT / Total incl. VAT, the amount in words, the payment terms, REF # (winning quotation) and the three signature boxes.</li>
        <li><strong>Print details</strong> (procurement / admin, on the PO) — brand name and exact wording per line, Valid till, Credit period, REF # and date. Saving on an already-issued PO raises the <em>Version number</em>.</li>
        <li><strong>Signatures</strong> — <em>Prepared by</em> is whoever created the PO; <em>Checked and Verified by</em> is the Category Head who approved the request (else the Technical Validator); <em>Approved by</em> is the Operations Head, or the MD when that step applied. Settings → Categories can fix named people per category instead. Each signer uploads a signature image once (app: Profile → Signature; admins: Employee Management → edit) and it prints in their box — otherwise the box stays blank for a wet signature.</li>
        <li>Company name, address, phone, TRN, the PO validity (days) and the payment-terms lines are edited in Procurement → Settings → <em>Company details (on PO PDF)</em>.</li>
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
  {
    id: 'ops-tickets', part: 'ops', title: 'Helpdesk — Raising & approving a ticket',
    html: `
      <p><strong>What it is:</strong> the internal support desk. Staff raise tickets; each goes to the right department (IT &amp; Hardware, Finance, HR, Maintenance…) and to the people named in that category's routing. Ticket numbers look like <code>TKT-2026-00004</code>.</p>
      <h4>Raising a ticket (phone app → Helpdesk)</h4>
      <ul>
        <li>Pick the <strong>category</strong> and <strong>type</strong> (each type has a priority and an SLA — e.g. “ERP / JewelStep data issue” 6 h). Add title, description, store and photos.</li>
        <li><strong>Need a new laptop / mobile / device?</strong> Type <em>Request new laptop / mobile / device</em>: choose the device, who it is for (you or a colleague) and why. IT receives it with <em>Replace (buy)</em> pre-set, can switch to <em>Reuse spare</em>, or taps <strong>Send to Procurement</strong> — the purchase request is raised in the requester's name and the ticket mirrors every approval step.</li>
        <li><strong>Staff tickets need the store manager's approval</strong> first — the manager gets WhatsApp + in-app “Approval needed”. <strong>Managers, directors and HODs skip approval</strong> and may flag a ticket <strong>Emergency</strong> (must be resolved within 24 h; the escalation clock runs in days 1 / 2 instead of 2 / 3).</li>
        <li><strong>Approving:</strong> every approver gets WhatsApp, the e-mail with Approve / Reject and the app bell. In the app the approver can also decide <strong>straight from the notification list</strong>: <em>Approve</em> asks “Approve this ticket?” first, <em>Reject</em> asks for the reason. While it waits, the ticket shows <em>What the approver was sent</em> (each time, and whether WhatsApp / e-mail / bell went). If WhatsApp or the e-mail could not reach the approver, the person who raised the ticket is told in the app and by WhatsApp.</li>
        <li>On approval the <strong>Level 1</strong> owner (IT: Mansoor) is pinged on WhatsApp + in-app <strong>+ e-mail</strong>. If they do nothing on the ticket, a <strong>reminder e-mail follows every 24 hours</strong> (inside the helpdesk working hours; several tickets of one person go in one e-mail) until they reply — anything they do on the ticket in the app or the portal, or the <em>Checking now</em> button in the e-mail (no sign-in; it posts “Checking now”, marks the ticket In progress and tells the requester). The ticket's Activity shows each e-mail and whether it went. The ticket page shows the <em>escalation plan</em> (“resolve by …, Level 2 Shanbacker on …, Level 3 Javeed on …”).</li>
        <li><strong>“Where is my request?”</strong> — the strip at the top of every ticket. It shows the current step expanded (e.g. “Budget approval — waiting for the budget approver”) with a progress bar; tap it for the whole trail: raised → manager approval → with IT → repair or buy → sent to Procurement → each approval with the approver's name and time → purchase order → goods received → ready for collection → received. Steps that were not needed are struck through.</li>
        <li><strong>You are kept posted (request tracker).</strong> In-app at every hop — approved by your manager, “step 2 of 5: now with Shamnas (Budget)”, PO raised, goods received — and a <strong>WhatsApp</strong> only at the big moments: <em>sent to Procurement</em>, <em>fully approved</em>, <em>your device has arrived / a spare is ready</em>. The person the request is <em>for</em> follows along in-app too.</li>
      </ul>
      <h4>Working a ticket (IT / department side)</h4>
      <ul>
        <li><strong>Spares in IT stock</strong> (device requests &amp; hardware tickets) — the ticket shows the IT Assets that are <em>In stock</em> for that device type, same store first. <strong>Hand over</strong> gives it to the person the ticket is for: the asset waits for their receipt, the ticket becomes <em>Ready for collection</em> with the decision <em>Reuse spare</em>, and the requester gets a WhatsApp. They tap <em>Received</em> in My Assets → the ticket closes. <strong>Register a spare that is not in IT Assets yet</strong> adds it (type, brand / model, serial, condition) and hands it over in one go. No spare → keep <em>Replace (buy)</em> and Send to Procurement. <strong>Reserve</strong> sets a spare aside while it is wiped / set up: other tickets see it greyed “Reserved for TKT-… (Mansoor, 08/10)” and cannot hand it over, IT Assets shows a 🔖 badge, and the requester is told in-app that a spare is being prepared. The reservation is released automatically when the ticket closes, goes to Procurement or after <strong>7 days</strong> without a hand-over — or tap <em>Release</em>.</li>
        <li><strong>Quick replies</strong> — <em>Checking now</em> (→ In progress) · <em>Need more info from store</em> (→ Waiting on store, requester gets WhatsApp) · <em>Fixed, please confirm</em> (→ resolve flow). Comments and status changes stop the “silent ticket” clock.</li>
        <li><strong>Send to Procurement</strong> — a hardware / software need becomes a linked purchase request; the ticket waits as <em>pending procurement</em> and mirrors the PR's progress. <strong>Which tickets have the button:</strong> only tickets where something can be bought — IT, gold, diamond, marketing, maintenance and general inventory. HR, Finance, Operations, Investment and General tickets never have it, for anyone. <strong>Who has it:</strong> on an IT ticket the IT team handling it (the person it is assigned to and IT staff); <strong>Vibin</strong> on gold and diamond tickets; <strong>Nithin</strong> on marketing tickets; <strong>Javeed</strong> on all of these (maintenance and general inventory: Javeed only). The line manager who approved the ticket, other management accounts and Super Admin do not have it.</li>
        <li><strong>Resolve</strong> → the store gets “Is it fixed?” with one-tap stars (next chapter). If the store does not answer, reminders go out after 24 h (requester + store manager) and the ticket auto-closes after 3 days as <em>confirmed by timeout</em>.</li>
        <li>Setup tickets (from IT purchases) have a checklist and a sealed hand-over instead of the plain Resolve button.</li>
      </ul>
      <h4>Where to see tickets</h4>
      <ul>
        <li><strong>App:</strong> Helpdesk list (yours / your store / your department), the Home <em>Escalation board</em> card for leaders and IT, the ticket page with activity and alerts sent.</li>
        <li><strong>Portal:</strong> Ticketing Dashboard, Escalation Board, Ticket Routing (Level 1 / 2 / 3 per category, emergency days, engine settings), Categories, Visibility.</li>
        <li><strong>Portal → Approver Contacts</strong> (under Employee Management, HR / admins): every approver — line managers, store heads, purchase / payment / travel approvers — whose profile has no e-mail or no mobile, so their alerts cannot reach them. Type the missing detail on the line and press Save; the number on the menu item is how many are left.</li>
      </ul>
    `,
  },
  {
    id: 'ops-helpdesk-engine', part: 'ops', title: 'Helpdesk — Escalation, SLA, reminders, reopen & reports',
    html: `
      <p>Everything below runs automatically every hour between 09:00 and 21:00 UAE; every knob is editable in Portal → Ticket Routing → <em>Helpdesk engine</em>.</p>
      <table class="m-tbl"><thead><tr><th>Rule</th><th>What happens</th><th>Default</th></tr></thead><tbody>
        <tr><td><strong>A person per issue type</strong></td><td>Portal → Ticket Categories → Edit: each issue type line has <em>Goes to</em> (new tickets of that line go to this person instead of the category's Level 1) and <em>Backup</em>. When the first person has done nothing on the ticket within the line's SLA hours it moves to the backup (WhatsApp + app + e-mail; the first person and the requester are told in the app) and Level 2 / Level 3 count their days from then. Tickets already open stay with whoever has them; payment-mode corrections keep their fixed owner.</td><td>Empty: every line goes to Level 1, no backup</td></tr>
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
        <li><strong>Flagged numbers</strong> (latest message failed / undelivered / awaiting) are listed on top and in a 10:00 (Mon–Sat) daily digest to IT + the board.</li>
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
  {
    id: 'ops-security', part: 'ops', title: 'Security & Screenshot Protection',
    html: `
      <p><strong>What it is:</strong> protecting sensitive business data.</p>
      <ul>
        <li><strong>Screenshot protection</strong> — sensitive screens block/deter screenshots; attempts are recorded.</li>
        <li><strong>Security Log</strong> — a record of screenshot attempts and other security events.</li>
        <li><strong>Login Audit</strong> — who logged in, when, from where; repeated failures lock an account.</li>
        <li><strong>Trusted Devices</strong> — manage which devices are recognised.</li>
        <li><strong>Alert Mute List</strong> — silence specific security alerts where appropriate.</li>
      </ul>
    `,
  },
  {
    id: 'ops-branches', part: 'ops', title: 'Branch Management',
    html: `
      <p><strong>What it is:</strong> the master list of stores. Open <em>Branches</em> in the sidebar.</p>
      <ul>
        <li><strong>Add / edit / deactivate</strong> a store, set its manager and director.</li>
        <li>Deactivating a store stops it polluting company aggregations (a soft delete) while keeping history.</li>
      </ul>
      <div class="m-callout m-tip"><strong>Adding a store now needs zero developer steps.</strong> When you add a branch, the app automatically:
        <ul>
          <li>starts including it in stock/scrap and report lists;</li>
          <li>recognises its name in uploaded Excel files, including spacing/punctuation variants (e.g. "AL QUSAIS" / "Al-Qusais");</li>
          <li>accepts any extra spellings you list as <em>aliases</em> on the branch, so odd Excel names map correctly.</li>
        </ul>
        The only thing still needing provider action is the fixed combined-WhatsApp template (see WhatsApp &amp; Email Nudges).
      </div>
    `,
  },

  {
    id: 'ops-ai', part: 'ops', title: 'Ask Nishka (AI Assistant)',
    html: `
      <p><strong>What it is:</strong> a built-in assistant you can chat with in plain English. Ask about performance, sales, walk-ins, incentives or a colleague, and it answers from <em>live data</em> — always within the branches you're allowed to see. Open <em>Ask Nishka</em> from the phone home screen.</p>
      <h4>How to use</h4>
      <ol>
        <li>Type a question the way you'd say it out loud, then tap send.</li>
        <li>It replies with the numbers plus a short, plain explanation.</li>
        <li>Your recent questions are saved so you can tap to re-run them.</li>
      </ol>
      <h4>Things you can ask</h4>
      <ul>
        <li>"Who are the top performers this month?"</li>
        <li>"Walk-ins today at HAMDAN" · "Yesterday's sales"</li>
        <li>"What's my incentive so far?" · "How is BARSHA doing this month?"</li>
        <li>"Show me &lt;staff name&gt;'s numbers"</li>
      </ul>
      <div class="m-callout m-tip"><strong>Tips:</strong> be specific — name a store and a month for the sharpest answer. It only answers about data your role can see, and it's fair-use rate-limited.</div>
      <div class="m-callout m-warn">It's an AI helper — for anything you'll act on financially, double-check against the dashboards.</div>
    `,
  },
  {
    id: 'ops-sop', part: 'ops', title: 'SOP Platform (Procedures & Checklists)',
    html: `
      <p><strong>What it is:</strong> the "how we do things" library — your Standard Operating Procedures. Each role/designation is automatically assigned the SOPs that apply to it, plus any daily checklists. Open <em>SOPs</em> from the phone tab bar.</p>
      <h4>For staff</h4>
      <ol>
        <li>Open <strong>SOPs</strong> to see the procedures assigned to you and today's checklist.</li>
        <li>Tap one to read it.</li>
        <li><strong>Acknowledge</strong> that you've read it — this is recorded for compliance.</li>
      </ol>
      <h4>For HR / managers</h4>
      <ul>
        <li><strong>Create / edit</strong> SOPs and route them through a <strong>submit → approve</strong> workflow.</li>
        <li><strong>Assign by role/designation</strong> using the assignment matrix, so the right people get the right SOPs.</li>
        <li><strong>Acknowledgement reports</strong> show who has and hasn't read each SOP.</li>
        <li><strong>Knowledge Base:</strong> upload documents/PDFs — they're turned into searchable, department-scoped SOPs with a draft → review → publish flow.</li>
      </ul>
      <div class="m-callout m-tip"><strong>Tip:</strong> use the acknowledgement report before an audit to prove every staff member has read the required procedures.</div>
    `,
  },

  /* ------------------------------------------- PART 2 — TECHNICAL REFERENCE */
  {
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
  {
    id: 'tech-architecture', part: 'tech', title: 'Architecture & Stack',
    html: `
      <ul>
        <li><strong>Backend:</strong> FastAPI (Python), MongoDB (Motor/PyMongo async).</li>
        <li><strong>Mobile app:</strong> React Native (Expo), also served as web build.</li>
        <li><strong>Admin Portal:</strong> a Vanilla-JS single-page app served by the backend at <code>/api/portal</code> (and at <code>/</code> on the API host). Module scripts load from <code>/api/portal-assets/&lt;name&gt;.js</code>.</li>
        <li><strong>Serving:</strong> the backend runs on <code>0.0.0.0:8001</code>; the frontend dev server on <code>3000</code>. All backend routes are prefixed <code>/api</code> and reached via <code>REACT_APP_BACKEND_URL</code>.</li>
      </ul>
      <h4>Repository layout</h4>
      <table class="m-tbl"><tbody>
        <tr><td><code>/app/backend/</code></td><td>FastAPI app, routes, helpers.</td></tr>
        <tr><td><code>/app/backend/routes/</code></td><td>API routers (one area per file/folder).</td></tr>
        <tr><td><code>/app/backend/routes/sales_dashboard/</code></td><td>Sales/stock package (<code>core.py</code>, <code>stock_turn.py</code>, <code>targets.py</code>, …).</td></tr>
        <tr><td><code>/app/backend/static/</code></td><td>Admin Portal (<code>portal.html</code> + <code>js/*.js</code> + <code>img/*</code>).</td></tr>
        <tr><td><code>/app/frontend/app/</code></td><td>Expo/React-Native screens (e.g. <code>director/stock-turn.tsx</code>).</td></tr>
      </tbody></table>
      <div class="m-callout m-info"><strong>Config &amp; deploy:</strong> all URLs/keys come from <code>.env</code> only. The preview pod runs with <code>SAFETY_MODE=true</code> (schedulers off, bulk-upload/delete blocked). Production is on <strong>Render</strong>; code changes require a Render redeploy. Use "Save to GitHub" from the chat to push.</div>
    `,
  },
  {
    id: 'tech-auth', part: 'tech', title: 'Authentication & Access Control',
    html: `
      <ul>
        <li><strong>Login:</strong> Employee ID + password. Default password = DOB (<code>DDMMYYYY</code>). A WhatsApp-OTP login is available (ID → one-time code).</li>
        <li><strong>Brute-force:</strong> repeated failures record to a login-failure store and lock the account; cleared by admin reset.</li>
        <li><strong>RBAC:</strong> role + a per-user <code>portal_access</code> whitelist and module/permission overrides. Leadership/admin roles bypass the whitelist.</li>
        <li><strong>Branch scope:</strong> enforced server-side in every aggregation (directors → assigned branches; employees → own store).</li>
      </ul>
      <div class="m-callout m-warn"><strong>Any change to auth logic must go through the integration playbook.</strong> Do not hand-roll password hashing, tokens, or seeding.</div>
    `,
  },
  {
    id: 'tech-stock-turn', part: 'tech', title: 'Technical — Stock Turn, Scrap & Gold Rate',
    html: `
      <p><strong>Files:</strong> <code>routes/sales_dashboard/stock_turn.py</code> (backend), <code>static/js/stock-turn.js</code> (portal), <code>frontend/app/director/stock-turn.tsx</code> (mobile).</p>
      <h4>Key endpoints (prefix <code>/api/sales-dashboard/stock-turn</code>)</h4>
      <table class="m-tbl"><tbody>
        <tr><td><code>GET /report</code></td><td>Weight-turn report (per branch × category), with previous-period comparison.</td></tr>
        <tr><td><code>GET /value-report</code></td><td>Value-turn report (AED), dead/overstock flags, proposed stock.</td></tr>
        <tr><td><code>GET /daily-stock/scrap</code></td><td>Scrap &amp; Dust per store: gross wt, <code>fine_gold_est</code>, and AED values.</td></tr>
        <tr><td><code>GET/PUT /gold-rate</code></td><td>Read/set the 24K AED/g rate. PUT with <code>&branch=</code> sets a store override (rate 0 clears it). Admins only (403 otherwise).</td></tr>
        <tr><td><code>GET /gold-rate/history</code></td><td>Rate change log (newest first).</td></tr>
        <tr><td><code>GET /purity-audit</code>, <code>GET /scrap/whatsapp</code></td><td>Data-purity mismatches; per-store scrap WhatsApp payloads.</td></tr>
        <tr><td><code>POST /upload</code>, <code>GET /upload-status</code></td><td>Daily current-stock upload + freshness.</td></tr>
      </tbody></table>
      <h4>Gold-rate model &amp; business rules</h4>
      <ul>
        <li><strong>Storage:</strong> <code>app_settings</code> singleton <code>{key:'gold_rate'}</code> holds <code>rate_24k_aed_per_g</code> (global default) + <code>by_branch:{BRANCH:{rate_24k_aed_per_g,updated_at,updated_by}}</code>.</li>
        <li><strong>Effective rate</strong> = store override if set, else global default. Each scrap row returns <code>fine_gold_value_aed</code>, <code>gold_rate_used</code>, <code>gold_rate_source</code> ('branch'|'global').</li>
        <li><strong>Fine gold estimate</strong> = derived from karat mix × gross weight (ERP net wt is treated as 0 for scrap).</li>
        <li><strong>Caching:</strong> scrap/value/report responses are cached (~5 min); a rate change clears the caches and rates are re-applied on cache hits, so a new rate reflects immediately.</li>
        <li><strong>Rate log:</strong> each changing PUT appends to <code>gold_rate_history</code> {scope, branch, rate, prev_rate, updated_by, updated_by_name, updated_at}; unchanged values are not logged.</li>
        <li><strong>Auth gate:</strong> setting a rate requires the admin/uploader permission (<code>_can_delete_stock_upload</code>).</li>
      </ul>
      <h4>Collections</h4>
      <p><code>stock_scrap_snapshots</code>, daily-stock snapshots, <code>app_settings</code> (gold_rate), <code>gold_rate_history</code>.</p>
    `,
  },
  {
    id: 'tech-sales-gp', part: 'tech', title: 'Technical — Sales Analysis & Gross Profit',
    html: `
      <p><strong>Files:</strong> <code>routes/excel_upload.py</code>, <code>routes/reports.py</code>, <code>static/js/sales-analysis.js</code>.</p>
      <h4>Key endpoints</h4>
      <table class="m-tbl"><tbody>
        <tr><td><code>GET /api/excel-upload/sales-data</code></td><td>Period summary + rows (params <code>from_date,to_date,cap_gold</code>). Feeds the portal card &amp; tables.</td></tr>
        <tr><td><code>GET /api/excel-upload/gp-exclusions</code></td><td>Auto-capped high-GP rows with <code>raw_profit</code> / <code>capped_gp</code> / <code>excluded_profit</code> (overall + by branch/category). Drives the Excel-match badge.</td></tr>
        <tr><td><code>GET /api/reports/gold-sales-gp</code></td><td>Stored GP rows per branch × purity.</td></tr>
        <tr><td><code>GET/PUT /api/reports/gp-alerts/settings</code>, <code>GET /gp-alerts</code></td><td>GP-alert floors/ceilings, recipients; current violations.</td></tr>
        <tr><td><code>POST /api/sales-report/confirm-send</code> …</td><td>Daily sales-report publishing flow.</td></tr>
      </tbody></table>
      <h4>Business rules</h4>
      <ul>
        <li><strong>Cap &amp; reclaim:</strong> rows whose primary GP exceeds the cap % of net are capped unless the barcode is on the reclaim whitelist. Studded is always capped; gold only when the cap toggle is on.</li>
        <li><strong>Excel-match badge:</strong> green when the applied <code>excluded_profit</code> ≈ 0 (≤ AED 1) — reported GP (incl. reclaimed) reconciles with the raw upload; otherwise amber with the AED gap.</li>
        <li><strong>Recipients</strong> are validated against allowed company email domains.</li>
      </ul>
      <h4>Collections</h4>
      <p>Sales invoices (<code>SALES_COLLECTION</code>), <code>gold_sales_gp</code>, <code>gold_sales_gp_monthly</code>, <code>gp_alerts</code>, GP thresholds/whitelist in <code>settings</code>.</p>
    `,
  },
  {
    id: 'tech-branches', part: 'tech', title: 'Technical — Dynamic Branches & Canonicalisation',
    html: `
      <p><strong>Files:</strong> <code>routes/branches.py</code>, <code>routes/sales_dashboard/core.py</code>, startup hook in <code>server.py</code>.</p>
      <h4>Branch master</h4>
      <ul>
        <li>Branches live in the <code>masters</code> collection as <code>master_type='branch'</code> docs (<code>value</code> = display name; <code>metadata</code> = branch_id, manager/director, is_active, <code>aliases</code>).</li>
        <li>Endpoints: <code>GET/POST/PUT/DELETE /api/branches</code>, plus <code>POST /api/branches/relearn-aliases</code> (rebuilds + returns the maps).</li>
      </ul>
      <h4>Canonicalisation (<code>normalize_branch</code>) — resolution order</h4>
      <ol>
        <li><strong>Hardcoded <code>BRANCH_CANONICAL_MAP</code></strong> — always wins (existing sales attribution never changes).</li>
        <li><strong>Learned aliases</strong> — from branch <code>metadata.aliases</code>, branch_id, and the <code>branch_aliases</code> collection.</li>
        <li><strong>Active-branch alnum-key match</strong> — auto-handles spacing/punctuation spellings of any active store.</li>
        <li>Identity (unchanged input).</li>
      </ol>
      <p><code>refresh_branch_aliases()</code> builds the in-memory maps (<code>_DYN_BRANCH_ALIASES</code>) from the master + learned store; it runs on <strong>startup</strong> and after <strong>every branch write</strong> (via <code>_bump_branches_cache</code>). <code>learn_branch_alias(raw)</code> persists a spelling→canonical mapping when a raw name alnum-matches an active branch. The design is purely additive and safe.</p>
      <div class="m-callout m-warn"><strong>Constraint:</strong> the ConnectPanels-approved combined WhatsApp template has fixed store slots and cannot auto-reorder without re-approval; other report lists (<code>_active_report_stores()</code>) are already dynamic.</div>
    `,
  },
  {
    id: 'tech-crm-hr-others', part: 'tech', title: 'Technical — CRM, HR, Walk-Ins, Tickets, Security',
    html: `
      <table class="m-tbl">
        <thead><tr><th>Area</th><th>Backend</th><th>Notes</th></tr></thead>
        <tbody>
          <tr><td>CRM</td><td><code>routes/crm_*</code>, <code>crm_wishing_report_scheduler.py</code></td><td>Contacts / occasions / wishes; view-all vs branch-scoped via <code>crm_view_all</code> / <code>crm_branches</code>.</td></tr>
          <tr><td>Walk-Ins</td><td><code>routes/walk_ins.py</code>, <code>walk_in_summary.py</code></td><td>Footfall + conversion; combined WhatsApp report (fixed store slots).</td></tr>
          <tr><td>HR / Team</td><td><code>routes/users.py</code>, performance/review routes, HR scheduler</td><td>Staff records, branch-director backfill, targets, reviews, shifts.</td></tr>
          <tr><td>Tickets</td><td><code>routes/tickets*</code> — see “Technical — Helpdesk v2”</td><td>Routing Level 1 / 2 / 3, escalation engine, rating, payment corrections, setup tickets.</td></tr>
          <tr><td>Security</td><td>screenshot-guard, security-log routes</td><td>Screenshot attempts, login audit, trusted devices, alert mute list.</td></tr>
          <tr><td>Incentives</td><td>incentive settings/pool/calculator routes</td><td>Slabs, pool distribution, zero-making exemptions.</td></tr>
        </tbody>
      </table>
    `,
  },
  {
    id: 'tech-ai-sop', part: 'tech', title: 'Technical — Ask Nishka AI & SOP Platform',
    html: `
      <h4>Ask Nishka (AI)</h4>
      <p><strong>Files:</strong> <code>routes/ai_search.py</code>, <code>frontend/app/ai-search.tsx</code>.</p>
      <ul>
        <li><code>POST /api/ai-search/ask</code> — the LLM (Emergent LLM key) parses the question into an <em>intent</em> + spec, then runs the matching data query: top performers, branch performance, walk-ins, daily sales, employee incentive, employee lookup. Answers are composed from real data and constrained to the caller's branch scope; per-user rate-limited.</li>
        <li><code>GET /api/ai-search/recent</code> — recent questions for the user.</li>
        <li>Requires <code>EMERGENT_AVAILABLE</code> + <code>EMERGENT_LLM_KEY</code>; returns a clear message if the assistant is unavailable.</li>
      </ul>
      <h4>SOP Platform</h4>
      <p><strong>Files:</strong> <code>routes/sops.py</code>, <code>routes/sop_knowledge_base.py</code>; <code>frontend/app/(tabs)/sops.tsx</code>, <code>app/sop-kb/*</code>, <code>app/hr/sop-*.tsx</code>.</p>
      <table class="m-tbl"><tbody>
        <tr><td><code>GET /api/sops</code>, <code>/sops/{code}</code></td><td>List / fetch SOPs.</td></tr>
        <tr><td><code>GET /sops/assignment-matrix</code>, <code>PUT /sops/{code}/assignments</code></td><td>Role/designation → SOP mapping.</td></tr>
        <tr><td><code>GET /sops/for-employee/{id}</code></td><td>SOPs + daily checklist for a person.</td></tr>
        <tr><td><code>POST /sops/submit-for-approval</code>, <code>/sops/approval-action</code>, <code>GET /sops/pending-approvals/{id}</code></td><td>Draft → approve workflow.</td></tr>
        <tr><td><code>POST /sops/acknowledge</code>, <code>GET /sops/{code}/acknowledgment-report</code></td><td>Read-acknowledgement + compliance report.</td></tr>
        <tr><td><code>GET /kb/search</code>, <code>POST /kb/upload-batch</code>, <code>/kb/upload-doc</code>, <code>/kb/sop/{id}/publish</code></td><td>Knowledge Base: upload docs/PDFs → searchable, department-scoped SOPs (draft → review → publish).</td></tr>
      </tbody></table>
      <p><strong>Collections:</strong> <code>sops</code> and related assignment/acknowledgement stores; KB document store.</p>
    `,
  },
  {
    id: 'tech-procurement', part: 'tech', title: 'Technical — Procurement',
    html: `
      <p><strong>Files:</strong> <code>routes/procurement.py</code> (requisitions, chain, lifecycle, inbox, dashboard), <code>procurement_alerts.py</code> (who is told, aging, delivery, PO-owner nudges, Store Head rule), <code>procurement_catalog.py</code> (categories · items · suppliers · PO owners), <code>procurement_budget.py</code>, <code>procurement_overheads.py</code>, <code>procurement_setup.py</code> (IT setup tickets), <code>procurement_joiner.py</code> (New Joiner Kit), <code>procurement_reorders.py</code> (holds / digest). SPA: <code>backend/procurement_web/</code> (Vite, served inside the portal); app card <code>frontend/components/MyRequisitionsCard.tsx</code> + <code>app/procurement/new-requisition.tsx</code>.</p>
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
  {
    id: 'tech-integrations', part: 'tech', title: 'Technical — Integrations',
    html: `
      <table class="m-tbl">
        <thead><tr><th>Integration</th><th>Used for</th><th>Needs</th></tr></thead>
        <tbody>
          <tr><td><strong>ConnectPanels / Engati</strong> (WhatsApp)</td><td>Scrap nudges, walk-in summary, morning brief, leaderboard pushes.</td><td>Provider API key/config on the client side; approved templates for fixed-slot messages.</td></tr>
          <tr><td><strong>Microsoft 365 SMTP</strong> (Email)</td><td>Target digests, GP-alert emails, scheduled reports.</td><td>Licensed mailbox credentials; sender must be an allowed company domain.</td></tr>
          <tr><td><strong>Object Storage</strong></td><td>Any file/image uploads.</td><td>Configured storage bucket (never store binaries in Mongo).</td></tr>
        </tbody>
      </table>
      <div class="m-callout m-info">All third-party integrations are implemented via verified playbooks; keys live in <code>.env</code> only.</div>
    `,
  },
  {
    id: 'tech-conventions', part: 'tech', title: 'Technical — Data & Conventions',
    html: `
      <ul>
        <li><strong>Dates:</strong> stored ISO; displayed <code>DD/MM/YYYY</code>. Timestamps use <code>datetime.now(timezone.utc)</code>.</li>
        <li><strong>Mongo:</strong> never return raw ObjectIds; models coerce <code>_id</code>→<code>id</code> as string.</li>
        <li><strong>Env:</strong> backend uses <code>MONGO_URL</code>/<code>DB_NAME</code>; frontend uses <code>REACT_APP_BACKEND_URL</code>. No hardcoded URLs/keys.</li>
        <li><strong>Test IDs:</strong> interactive elements carry <code>data-testid</code> for automated testing.</li>
        <li><strong>Change history:</strong> the running technical changelog lives in <code>/app/memory/PRD.md</code> (referenced as pt.NNN).</li>
      </ul>
    `,
  },
];

/* ------------------------------------- Per-role access + module screenshots */

// Which portal module(s) each Part-1 section documents. A viewer sees the
// section if they can see any of those modules (mirrors the sidebar), or if
// they're an admin. Sections not listed here (intro) are shown to everyone;
// all Part-2 (tech) sections are admin/developer only.
const MANUAL_ACCESS = {
  'ops-stock-turn': ['stock-turn'],
  'ops-scrap': ['stock-turn'],
  'ops-sales-gp': ['sales-analysis'],
  'ops-dashboard-leaderboard': ['sales-dashboard', 'store-ranking', 'scores'],
  'ops-crm': ['crm-admin'],
  'ops-hr': ['users', 'team-assignment', 'hr-scheduler', 'scores'],
  'ops-walkins': ['walkins-admin'],
  'ops-nudges': ['email-settings', 'notification-center', 'scheduled-reports'],
  'ops-incentives': ['incentive-settings', 'incentive-pool', 'incentive-calculator'],
  'ops-procurement': ['procurement'],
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
  'ops-security': ['security-log', 'login-audit', 'trusted-devices-admin'],
  'ops-branches': ['branches-admin'],
};

// One illustrative screenshot per section (prepended to the body). onerror hides
// any that haven't been captured yet, so the manual never breaks.
const MANUAL_SHOTS = {
  'overview': { src: 'manual-portal.png', cap: 'The Admin Portal — modules are listed in the left sidebar; each opens in the main panel.' },
  'getting-started': { src: 'manual-mobile-home.png', cap: 'The phone app — where directors and sales staff work day-to-day.' },
  'ops-stock-turn': { src: 'manual-stock-turn.png', cap: 'Stock Turn — each branch card breaks turn down by category with a colour band (green healthy · amber slow · red dead/overstocked).' },
  'ops-scrap': { src: 'manual-value-scrap.png', cap: 'The Scrap & Dust panel — estimated fine gold (24K eq) and AED value per store, with a per-store 24K rate column.' },
  'ops-sales-gp': { src: 'manual-sales-gp.png', cap: 'The Gross Profit card — the line under it shows the Excel-match status.' },
  'ops-dashboard-leaderboard': { src: 'manual-sales-dashboard.png', cap: 'Sales Dashboard — KPIs, targets and the leaderboard.' },
  'ops-crm': { src: 'manual-crm.png', cap: 'CRM — customer contacts, occasions and wishes.' },
  'ops-hr': { src: 'manual-hr.png', cap: 'Employee Management — staff records, roles and branches.' },
  'ops-walkins': { src: 'manual-walkins.png', cap: 'Walk-Ins Admin — footfall, bills and conversion.' },
  'ops-ai': { src: 'manual-ai.png', cap: 'Ask Nishka — chat in plain English; answers come from live, scoped data.' },
  'ops-sop': { src: 'manual-sop.png', cap: 'SOP Platform — procedures assigned by role, with checklists and acknowledgements.' },
  'ops-incentives': { src: 'manual-incentives.png', cap: 'Incentive Settings — the slabs that turn performance into payouts.' },
  'ops-tickets': { src: 'manual-ticket-device-request.png', cap: 'Phone app → Helpdesk → IT & Hardware → “Request new laptop / mobile / device” — the device-request form. Title and description are optional; the app writes “New laptop for …” for you.' },
  'ops-security': { src: 'manual-security.png', cap: 'Security Log — screenshot attempts and security events.' },
  'ops-branches': { src: 'manual-branches.png', cap: 'Branch Management — the master list of stores.' },
  // pt.337 — Edition 2.1: Procurement + Helpdesk chapters illustrated
  'ops-procurement': { src: 'manual-pr-new.png', cap: 'New requisition (phone app: Home → My store requisitions → New). The chain the request will travel is printed under the title before you start.' },
  'ops-procurement-chain': { src: 'manual-pr-chain.png', cap: 'A requisition in the portal — PR-2026-0088 waiting at the Tech check step. The strip across the top is the whole journey; the highlighted pill is where it is now.' },
  'ops-helpdesk-engine': { src: 'manual-helpdesk-engine.png', cap: 'Portal → Ticket Routing → Helpdesk engine settings — every automatic rule with its knob, plus Preview / Send-now buttons so you can see what a job would do before it runs.' },
  'ops-pm-corrections': { src: 'manual-pm-register.png', cap: 'Payment-mode corrections register (phone app, Finance + Store Heads) — month · store · cashier filters, the repeat-corrections panel and the Excel download. Names are blurred in this picture.' },
  'ops-it-assets': { src: 'manual-it-assets.png', cap: 'IT Assets (portal) — the register of laptops, phones, SIMs and licences: who holds what, which spares are in stock, what it is worth.' },
  'ops-whatsapp-delivery': { src: 'manual-wa-delivery.png', cap: 'WhatsApp delivery board (phone app, IT) — every message Nishka One sent, with its tick once ConnectPanels receipts are connected.' },
};

// pt.216 — numbered ①②③ callouts drawn OVER a section's screenshot (percent
// coordinates) plus a matching legend. Best-effort positions per fixed image.
const MANUAL_CALLOUTS = {
  'ops-scrap': [
    { n: 1, x: 61.5, y: 11.3, label: 'Per-store 24K rate — type a rate and press Set (blank = use the default)' },
    { n: 2, x: 60, y: 14.5, label: 'Effective rate & source — shows "store" if overridden, else "default"' },
    { n: 3, x: 54.5, y: 10.6, label: 'AED melt value of that store\'s fine gold at the current rate' },
    { n: 4, x: 82.5, y: 10.6, label: 'Send nudges the store to melt · Clear removes scrap once melted' },
  ],
  'ops-sales-gp': [
    { n: 1, x: 24.5, y: 53.5, label: 'Gross Profit for the selected period — Gold + Diamond combined' },
    { n: 2, x: 24.5, y: 57.8, label: 'Matches Excel — green ✓ when it reconciles 1:1 with the raw upload' },
  ],
  'ops-stock-turn': [
    { n: 1, x: 25.9, y: 21.5, label: 'Turn Goals — set your target turn per store & category' },
    { n: 2, x: 81.4, y: 17.7, label: 'Value Turn — switch to AED value (best for studded/diamond)' },
    { n: 3, x: 27.4, y: 37.9, label: 'Dead · slow · overstocked counts — tap to jump to those lines' },
    { n: 4, x: 85.9, y: 88.5, label: 'Turn multiplier per category — green healthy · amber slow · red dead' },
  ],
  'ops-walkins': [
    { n: 1, x: 30, y: 20, label: "Pick a date & store, then Apply to see that day's walk-ins" },
    { n: 2, x: 85, y: 20, label: 'Export CSV — download the walk-in log' },
    { n: 3, x: 38, y: 33.6, label: "Check Routing — see who gets each store's walk-in alert before it sends" },
    { n: 4, x: 30, y: 46.2, label: 'Daily Logger — who logs walk-ins for each store' },
  ],
  'ops-crm': [
    { n: 1, x: 24, y: 8.8, label: 'Tabs — Dashboard · Leads · Contacts · Occasions' },
    { n: 2, x: 88, y: 8.8, label: 'Add a customer — New Lead · From WhatsApp · New Contact' },
    { n: 3, x: 30, y: 20, label: 'Reach out today — birthdays & anniversaries with Call/Wish (VIP flagged)' },
    { n: 4, x: 30, y: 50.3, label: 'VIP / Elite tier upgrades — flagged from lifetime spend after each upload' },
  ],
  'ops-dashboard-leaderboard': [
    { n: 1, x: 22, y: 15.5, label: 'Data freshness — when the latest Gold & Diamond sales Excel was uploaded (green = fresh). Figures are only as current as this.' },
    { n: 2, x: 31, y: 25.5, label: 'Pick Month · Year · Branch, then Load Dashboard to refresh the view for that period/store.' },
    { n: 3, x: 33, y: 42, label: 'Per-store cards — achievement %, sales, bills, team size, gross profit vs GP target, and incentive earned.' },
    { n: 4, x: 22, y: 70.5, label: 'Salesperson leaderboard — ranked by sales, with each person\'s GP target, achievement %, gross profit and incentive.' },
  ],
  'ops-incentives': [
    { n: 1, x: 37, y: 17, label: 'The ACTIVE policy — only one incentive policy applies at a time (with its effective date).' },
    { n: 2, x: 19, y: 21, label: 'Key rules at a glance — GP eligibility floor, common-pool %, special-duty daily rate and scheme %.' },
    { n: 3, x: 49, y: 24, label: 'GP-achievement slabs — the rates applied to Gold GP %, Gold AED/gm and Other GP % at each performance tier.' },
    { n: 4, x: 91, y: 11, label: 'Add a New Incentive Setting, or Edit / Deactivate the active one.' },
  ],
  'ops-sop': [
    { n: 1, x: 26, y: 8.5, label: 'Daily Checklist — the SOP tasks assigned to you to tick off and acknowledge each day.' },
    { n: 2, x: 74, y: 8.5, label: 'All SOPs — browse every procedure assigned to your role (count shown on the tab).' },
    { n: 3, x: 50, y: 31, label: 'View SOPs — open the full library to read a procedure and acknowledge it.' },
  ],
  'ops-tickets': [
    { n: 1, x: 11.4, y: 19.1, label: 'Type — “Request new laptop / mobile / device” under IT & Hardware. Other types (printer jam, ERP data issue, payment-mode correction…) have their own forms.' },
    { n: 2, x: 3.5, y: 29.3, label: 'Device / software — Laptop · Mobile · SIM card · Tablet · Printer · POS · Software · Other. IT uses it to look for a matching spare (software is bought, never a spare).' },
    { n: 3, x: 3.5, y: 35.5, label: 'What happens next — your store manager approves the need, IT checks the spare stock, then Procurement.' },
    { n: 4, x: 3.5, y: 41.3, label: 'For whom — you by default, or a colleague. The setup & hand-over ticket is opened in that person\'s name.' },
  ],
  'ops-procurement': [
    { n: 1, x: 5.9, y: 4.9, label: 'The approval chain this request will travel — printed before you start.' },
    { n: 2, x: 3.5, y: 16.6, label: 'Request type — Purchase (default) · Issue from HO store · Bill approval.' },
    { n: 3, x: 3.5, y: 32.6, label: 'Category — suggested from what you type; the 👤 marks categories with a named owner / tech check.' },
    { n: 4, x: 3.5, y: 46.1, label: 'For whom (optional) — the colleague the item is for; their IT setup ticket opens automatically on approval.' },
    { n: 5, x: 3.5, y: 73.9, label: 'Needed-by date (DD/MM/YYYY) — drives the delivery reminders.' },
    { n: 6, x: 3.5, y: 85, label: 'Items — catalogue item or free text · qty · unit · estimated price; the budget check uses the estimate.' },
    { n: 7, x: 43.6, y: 96, label: 'Submit for approval — or Save as draft (left) to finish later.' },
  ],
  'ops-procurement-chain': [
    { n: 1, x: 16.6, y: 16.6, label: 'The journey — Requester → Store Head → Tech check → Category & Dept Heads → Budget → Operations → Approved → PO created → Goods received → Invoice → Bill cleared → Closed. Skipped steps are simply missing from the strip.' },
    { n: 2, x: 23, y: 21.4, label: 'Approver actions — Approve (or “Approve on behalf” for admins, recorded as such) · Return for changes · Reject · Record quotation · Attach · Cancel.' },
    { n: 3, x: 17.5, y: 28.2, label: 'Who the step is waiting on right now — the same person was told on WhatsApp + in-app, and is reminded when it ages.' },
    { n: 4, x: 17.5, y: 36.7, label: 'Over-budget flag — this month\'s category spend + this request vs the budget. A warning, not a block.' },
    { n: 5, x: 78.4, y: 51.9, label: 'Details — status, who is waiting, type, category.' },
    { n: 6, x: 78.4, y: 65.1, label: 'Category heads · tech check · “PO raised by” — the named people from Procurement → Settings.' },
  ],
  'ops-helpdesk-engine': [
    { n: 1, x: 19, y: 27.8, label: 'Reply nudge after N working hours · working hours · escalation window · store reopen window.' },
    { n: 2, x: 18.5, y: 41, label: 'Monday Helpdesk digest — hour, WhatsApp + in-app recipients, Excel e-mail recipients, Preview / Send now / Download last week\'s Excel.' },
    { n: 3, x: 18.5, y: 62.5, label: 'Daily 09:00 plan per assignee (days of the week) · repeat-issue alert threshold · store-confirmation reminder & auto-close.' },
    { n: 4, x: 18.5, y: 77.6, label: 'SLA-breach alerts — copy Level 2 after N hours; Preview / Send now.' },
    { n: 5, x: 18.5, y: 84.1, label: 'Monthly store scorecard — day, hour, Preview / Download Excel / Send now.' },
    { n: 6, x: 19, y: 94, label: 'JewelStep payment-mode corrections — fixed IT owner, Finance copied, weekly register recipients, day & hour.' },
  ],
  'ops-pm-corrections': [
    { n: 1, x: 44.8, y: 9.8, label: 'Month — ‹ › to move; the register always shows one calendar month.' },
    { n: 2, x: 3.5, y: 14.6, label: 'Store and cashier filters (cashiers listed with their count).' },
    { n: 3, x: 3.5, y: 22.4, label: 'Totals — corrections · amount · late / open / corrected.' },
    { n: 4, x: 3.5, y: 36.3, label: 'Repeat corrections — cashiers at or one away from the threshold, with the Store Head\'s coaching note and Finance\'s review.' },
    { n: 5, x: 94.1, y: 3, label: 'Excel — download the register with the same filters.' },
  ],
  'ops-it-assets': [
    { n: 1, x: 72.8, y: 10.5, label: '+ Add asset · Import Excel · Export Excel · Print labels (QR tags).' },
    { n: 2, x: 16.5, y: 20.7, label: 'Live assets · in stock (spares) · assigned · awaiting receipt · purchase value · book value today.' },
    { n: 3, x: 17.6, y: 33.5, label: 'Type chips and search (tag, serial, IMEI, model, person) · status · branch · holder filters.' },
    { n: 4, x: 17.6, y: 45.3, label: 'The register — tap a row for history, hand-over, transfer, repair, retire. Spares shown as “In stock” are what IT sees on a device-request ticket.' },
  ],
  'ops-whatsapp-delivery': [
    { n: 1, x: 3.5, y: 10.5, label: 'Connection — ticks appear once ConnectPanels posts status callbacks; admins see the webhook URL to paste.' },
    { n: 2, x: 5.5, y: 32.9, label: 'Filters — days · kind of message · search by name or number.' },
    { n: 3, x: 3.5, y: 37.9, label: 'Flagged numbers — people whose latest message failed / was not delivered.' },
    { n: 4, x: 3.6, y: 42.1, label: '10:00 (Mon–Sat) flagged-numbers digest — “Send now” to IT + the board.' },
    { n: 5, x: 3.5, y: 50.7, label: 'Messages — every send with its tick: who, what kind, when.' },
  ],
  'getting-started': [
    { n: 1, x: 25, y: 68, label: 'Module cards — tap to open a tool (Ask Nishka, SOPs, Sales…)' },
    { n: 2, x: 50, y: 97, label: 'Bottom tabs — Home · My Incentives · Sales · Team · Admin · Profile' },
  ],
};

// pt.221 — extra annotated figures (beyond the one MANUAL_SHOTS image) for a
// section, e.g. a modal/window close-up. Same dot+legend treatment.
const MANUAL_FIGURES = {
  // pt.337 — Edition 2.1 figures
  'ops-tickets': [
    {
      src: 'manual-ticket-approve.png',
      cap: 'The store manager\'s view of a staff ticket (phone app) — “Pending approval” with Approve / Reject at the bottom. Managers\' own tickets skip this step.',
      callouts: [
        { n: 1, x: 3.5, y: 21.7, label: 'What happens next — “Waiting for DEHIN HARIDAS\'s approval — the IT clock starts the moment it is approved”.' },
        { n: 2, x: 49.3, y: 49.2, label: 'For — the person the device is for (here the cashier himself).' },
        { n: 3, x: 3.5, y: 94.5, label: 'Approve → IT Level 1 is pinged on WhatsApp + in-app and the requester is told. Reject asks for a reason.' },
      ],
    },
    {
      src: 'manual-ticket-spares.png',
      cap: 'IT\'s view of the same kind of ticket — the “Spares in IT stock” block. Hand a spare over instead of buying, or register one on the spot.',
      callouts: [
        { n: 1, x: 5.5, y: 47.2, label: 'Spares in IT stock — IT Assets with status “In stock” of the requested device type; the ticket\'s own store sorts first.' },
        { n: 2, x: 3.6, y: 52.7, label: 'Each spare — tag · brand / model · store · condition · serial · purchase date.' },
        { n: 3, x: 89.4, y: 53.8, label: 'Hand over — the asset goes to “awaiting receipt”, the ticket to “Ready for collection”, the decision becomes “Reuse spare”, the requester gets a WhatsApp. The person taps Received in My Assets → ticket closes.' },
        { n: 4, x: 3.6, y: 64.9, label: 'Register a spare that is not in IT Assets yet — type, brand / model, serial, condition — and hand it over in one go.' },
        { n: 5, x: 3.5, y: 69.7, label: 'Repair or Buy — device requests arrive with “Replace (buy)” pre-set; “Send to Procurement” raises the purchase request in the requester\'s name.' },
      ],
    },
  ],
  'ops-procurement-chain': [
    {
      src: 'manual-pr-inbox.png',
      cap: 'Approving from the phone — the Home “My requisitions” card of the Tech-check validator (Mansoor): the request waiting for him with Approve / Return / Reject. Every approver in the chain gets the same card for their own step.',
      callouts: [
        { n: 1, x: 4, y: 27, label: 'My requisitions — your open requests + anything waiting for YOUR approval.' },
        { n: 2, x: 4.9, y: 35.7, label: 'The request — number, over-budget flag, store, requester, items, amount.' },
        { n: 3, x: 5, y: 41.6, label: 'Your step — e.g. “Technical validation”; the ticket / PR page shows the whole chain.' },
        { n: 4, x: 5.8, y: 44.9, label: 'Approve · Return (comes back to the requester as a draft) · Reject — a note is asked for Return / Reject and for the Tech check.' },
        { n: 5, x: 4, y: 55.2, label: 'Open Procurement in the portal — the full page with quotations, attachments and history.' },
        { n: 6, x: 4, y: 65.5, label: 'Escalation board card (leaders, IT and anyone in a routing chain) — open emergency / escalated tickets at a glance.' },
      ],
    },
  ],
  'ops-helpdesk-engine': [
    {
      src: 'manual-escalation-board.png',
      cap: 'Portal → Escalation Board — the same board the app shows on Home, plus admin buttons to preview / run the engine jobs, the store scorecard, low ratings and the payment-corrections register.',
      callouts: [
        { n: 1, x: 18.1, y: 20.1, label: 'Tiles — Open · Emergency · Overdue · Level 2 · Level 3 · Silent 4 h+ · SLA breached · Closed 7 d.' },
        { n: 2, x: 18.1, y: 28.3, label: 'Admin buttons — Preview escalations · Run escalation check now · Preview / Send reply nudges.' },
        { n: 3, x: 18.1, y: 36, label: 'Open now — every emergency / escalated ticket with who was informed and when; then the last 7 days closed.' },
        { n: 4, x: 18.1, y: 49.2, label: 'Repeat-issue alerts — same store + same type reopened / followed-up N times.' },
        { n: 5, x: 18.1, y: 79, label: 'Store scorecard month-on-month (▲ ▼ vs the previous month) with Excel; below it low ratings and the payment-corrections register.' },
      ],
    },
  ],
  'ops-stock-turn': [
    {
      src: 'manual-turn-goals.png',
      cap: 'The Turn Goals & Targets window (Stock Turn → Turn Goals) — this is exactly where you set the target turns that drive every colour band, alert and template.',
      callouts: [
        { n: 1, x: 50, y: 8.4, label: 'Target turn per category (× per year) — GOLD/other jewellery, gold COINS & bars, and DIAMOND jewellery. This is your core goal; it drives the colour bands and below-target alerts.' },
        { n: 2, x: 50, y: 23.4, label: 'Value Turn — global health colours. Fallback green/amber cut-offs used when a store has no specific target set below.' },
        { n: 3, x: 50, y: 54.4, label: 'Per-store turn targets — give each store its own target turn per category. A cell turns 🟢 at/above target, 🟡 at half, 🔴 below (blank = use the global colours). Upload stock first to populate the store rows.' },
        { n: 4, x: 50, y: 96.4, label: 'Save goals & targets — applies your changes everywhere (colours, alerts and template prefill).' },
      ],
    },
  ],
};

// pt.216 — animated GIF walkthroughs for the trickiest flows. A section may
// carry one or more walkthroughs (array).
const MANUAL_VIDEOS = {
  'ops-scrap': [{ src: 'manual-vid-goldrate.gif', cap: 'Walkthrough: setting the daily 24K rate (default + a store override).' }],
  'ops-sales-gp': [
    { src: 'manual-vid-upload.gif', cap: "Walkthrough: uploading the day's Gold + Diamond sales files." },
    { src: 'manual-vid-reclaim.gif', cap: 'Walkthrough: reviewing GP exclusions to reconcile with Excel.' },
  ],
};

const _MANUAL_ADMIN_ROLES = ['superadmin', 'coo', 'chairman', 'md', 'it'];
let _manualShowAll = false;      // "Show all modules" toggle (portal)

// True if THIS viewer may see a section. Works in the portal (uses currentUser +
// canSeeModule) and in standalone/mobile mode (uses ?role=/?admin=/?modules=).
function _manualCanSee(section) {
  if (_manualShowAll) return true;
  const standalone = (typeof window !== 'undefined' && window.__MANUAL_STANDALONE__);
  if (standalone) {
    const p = new URLSearchParams(location.search);
    const isAdmin = p.get('all') === '1' || p.get('admin') === '1'
      || _MANUAL_ADMIN_ROLES.indexOf((p.get('role') || '').toLowerCase()) >= 0;
    if (section.part === 'intro') return true;
    if (section.part === 'tech') return isAdmin;
    if (isAdmin) return true;
    const mods = (p.get('modules') || '').split(',').map(function (s) { return s.trim(); }).filter(Boolean);
    if (!mods.length) return true;              // no filter → show all how-to
    const acc = MANUAL_ACCESS[section.id];
    if (!acc) return true;
    return acc.some(function (k) { return mods.indexOf(k) >= 0; });
  }
  // Portal mode.
  const cu = (typeof currentUser !== 'undefined') ? currentUser : null;
  const isAdmin = !!(cu && (cu.is_admin === true || _MANUAL_ADMIN_ROLES.indexOf((cu.role || '').toLowerCase()) >= 0));
  if (section.part === 'intro') return true;
  if (section.part === 'tech') return isAdmin;
  if (isAdmin) return true;
  const acc = MANUAL_ACCESS[section.id];
  if (!acc) return true;
  if (typeof canSeeModule === 'function') return acc.some(function (k) { return canSeeModule(k); });
  return true;
}

function _manualToggleAll(on) {
  _manualShowAll = !!on;
  if (window.__manualContainer) renderManual(window.__manualContainer);
}

/* ------------------------------------------------- Usage analytics (pt.216) */

const _manualTracked = {};
function _manualRole() {
  const cu = (typeof currentUser !== 'undefined') ? currentUser : null;
  if (cu && cu.role) return String(cu.role).toLowerCase();
  if (typeof window !== 'undefined' && window.__MANUAL_STANDALONE__) {
    try { return (new URLSearchParams(location.search).get('role') || '').toLowerCase(); } catch (e) { return ''; }
  }
  return '';
}
function _manualIsAdmin() {
  if (typeof window !== 'undefined' && window.__MANUAL_STANDALONE__) {
    const p = new URLSearchParams(location.search);
    return p.get('admin') === '1' || p.get('all') === '1' || _MANUAL_ADMIN_ROLES.indexOf((p.get('role') || '').toLowerCase()) >= 0;
  }
  const cu = (typeof currentUser !== 'undefined') ? currentUser : null;
  return !!(cu && (cu.is_admin === true || _MANUAL_ADMIN_ROLES.indexOf((cu.role || '').toLowerCase()) >= 0));
}
function _manualTrack(section) {
  if (!section || _manualTracked[section]) return;
  _manualTracked[section] = true;
  try {
    fetch('/api/manual/track', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ section: section, role: _manualRole() }), keepalive: true,
    });
  } catch (e) { /* non-blocking */ }
}
function _manualTitle(id) {
  const s = MANUAL_SECTIONS.filter(function (x) { return x.id === id; })[0];
  return s ? s.title : id;
}
async function _manualInsights() {
  let data = { sections: [], total: 0 };
  try {
    const r = await fetch('/api/manual/analytics');
    if (r.ok) data = await r.json();
  } catch (e) { /* ignore */ }
  const old = document.getElementById('m-insights-dialog');
  if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'm-insights-dialog';
  ov.setAttribute('data-testid', 'manual-insights-dialog');
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:100000;display:flex;align-items:center;justify-content:center;padding:16px';
  const max = (data.sections[0] && data.sections[0].count) || 1;
  const rows = data.sections.length ? data.sections.map(function (s) {
    const pct = Math.max(4, Math.round((s.count / max) * 100));
    return '<div style="margin:7px 0"><div style="display:flex;justify-content:space-between;font-size:12px;color:#334155"><span>' + _manualTitle(s.section) + '</span><b>' + s.count + '</b></div>'
      + '<div style="height:8px;background:#f1f5f9;border-radius:6px;overflow:hidden"><div style="width:' + pct + '%;height:100%;background:#C04365"></div></div></div>';
  }).join('') : '<div style="padding:16px;text-align:center;color:#94a3b8">No views recorded yet.</div>';
  ov.innerHTML = '<div style="background:#fff;border-radius:14px;max-width:560px;width:100%;max-height:80vh;overflow:auto;padding:20px;box-sizing:border-box">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><h3 style="margin:0;font-size:16px;color:#1A1A2E"><i class="fa fa-chart-simple" style="color:#C04365"></i> Manual usage — most opened</h3>'
    + '<button onclick="document.getElementById(\'m-insights-dialog\').remove()" data-testid="manual-insights-close" style="border:0;background:#F1F5F9;border-radius:8px;padding:6px 12px;cursor:pointer;font-weight:600;color:#475569">Close</button></div>'
    + '<div style="font-size:11px;color:#94a3b8;margin-bottom:8px">' + (data.total || 0) + ' section opens tracked · shows what staff read most.</div>'
    + rows + '</div>';
  ov.addEventListener('click', function (e) { if (e.target === ov) ov.remove(); });
  document.body.appendChild(ov);
}

/* -------------------------------------------------------- Render + search */

function _manualPartMeta(part) {
  return {
    intro: { label: 'Getting Started', color: '#C04365' },
    ops: { label: 'Part 1 · How to use', color: '#0D9488' },
    tech: { label: 'Part 2 · Technical reference', color: '#4361ee' },
  }[part] || { label: part, color: '#334155' };
}

function _manualToc() {
  let html = '';
  ['intro', 'ops', 'tech'].forEach(function (part) {
    const meta = _manualPartMeta(part);
    const items = MANUAL_SECTIONS.filter(function (s) { return s.part === part && _manualCanSee(s); });
    if (!items.length) return;
    html += '<div class="m-toc-group" style="border-left:3px solid ' + meta.color + '">'
      + '<div class="m-toc-head" style="color:' + meta.color + '">' + meta.label + '</div>';
    items.forEach(function (s) {
      html += '<a class="m-toc-link" data-target="' + s.id + '" onclick="_manualGo(\'' + s.id + '\')">' + s.title + '</a>';
    });
    html += '</div>';
  });
  return html;
}

function _manualShotHtml(id) {
  const shot = MANUAL_SHOTS[id];
  const vids = MANUAL_VIDEOS[id];
  const cos = MANUAL_CALLOUTS[id];
  let out = '';
  if (shot) {
    const img = '<img class="m-shot" src="/api/portal-assets/img/' + shot.src + '" loading="lazy" onerror="var w=this.closest(\'.m-shot-wrap\');(w||this).style.display=\'none\';" alt="' + id + '">';
    if (cos && cos.length) {
      let dots = '';
      cos.forEach(function (c) { dots += '<span class="m-dot" style="left:' + c.x + '%;top:' + c.y + '%">' + c.n + '</span>'; });
      out += '<div class="m-shot-wrap" style="position:relative;display:inline-block;max-width:100%;line-height:0">' + img + dots + '</div>';
      out += '<div class="m-cap">' + shot.cap + '</div>';
      out += '<ol class="m-legend">' + cos.map(function (c) { return '<li><span class="m-dot-mini">' + c.n + '</span><span>' + c.label + '</span></li>'; }).join('') + '</ol>';
    } else {
      out += img + '<div class="m-cap">' + shot.cap + '</div>';
    }
  }
  const figs = MANUAL_FIGURES[id];
  if (figs) {
    figs.forEach(function (f) {
      const fimg = '<img class="m-shot" src="/api/portal-assets/img/' + f.src + '" loading="lazy" onerror="var w=this.closest(\'.m-shot-wrap\');(w||this).style.display=\'none\';" alt="' + id + ' figure">';
      const fcos = f.callouts;
      if (fcos && fcos.length) {
        let fdots = '';
        fcos.forEach(function (c) { fdots += '<span class="m-dot" style="left:' + c.x + '%;top:' + c.y + '%">' + c.n + '</span>'; });
        out += '<div class="m-shot-wrap" style="position:relative;display:inline-block;max-width:100%;line-height:0;margin-top:14px">' + fimg + fdots + '</div>';
        out += '<div class="m-cap">' + f.cap + '</div>';
        out += '<ol class="m-legend">' + fcos.map(function (c) { return '<li><span class="m-dot-mini">' + c.n + '</span><span>' + c.label + '</span></li>'; }).join('') + '</ol>';
      } else {
        out += fimg + '<div class="m-cap">' + f.cap + '</div>';
      }
    });
  }
  if (vids) {
    (Array.isArray(vids) ? vids : [vids]).forEach(function (vid) {
      out += '<div class="m-vid"><span class="m-vid-tag"><i class="fa fa-circle-play"></i> Walkthrough</span>'
        + '<img class="m-shot m-vid-img" src="/api/portal-assets/img/' + vid.src + '" loading="lazy" onerror="this.closest(\'.m-vid\').style.display=\'none\'" alt="' + id + ' walkthrough">'
        + '<div class="m-cap">' + vid.cap + '</div></div>';
    });
  }
  return out;
}

function _manualBody() {
  let html = '';
  let lastPart = null;
  MANUAL_SECTIONS.forEach(function (s) {
    if (!_manualCanSee(s)) return;
    if (s.part !== lastPart) {
      const meta = _manualPartMeta(s.part);
      html += '<h2 class="m-part" style="color:' + meta.color + ';border-color:' + meta.color + '">' + meta.label + '</h2>';
      lastPart = s.part;
    }
    html += '<section class="m-sec" id="m-sec-' + s.id + '" data-title="' + s.title.toLowerCase() + '">'
      + '<h3 class="m-sec-title">' + s.title + '</h3>'
      + '<div class="m-sec-body">' + _manualShotHtml(s.id) + s.html + '</div></section>';
  });
  return html;
}

function _manualGo(id) {
  const el = document.getElementById('m-sec-' + id);
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  _manualTrack(id);
}

function _manualSearch(q) {
  q = (q || '').trim().toLowerCase();
  const secs = document.querySelectorAll('#manual-root .m-sec');
  let shown = 0;
  secs.forEach(function (sec) {
    const hay = (sec.getAttribute('data-title') || '') + ' ' + (sec.textContent || '').toLowerCase();
    const match = !q || hay.indexOf(q) >= 0;
    sec.style.display = match ? '' : 'none';
    if (match) shown++;
  });
  // Dim TOC links that have no visible section
  document.querySelectorAll('#manual-root .m-toc-link').forEach(function (a) {
    const sec = document.getElementById('m-sec-' + a.getAttribute('data-target'));
    a.style.opacity = (sec && sec.style.display !== 'none') ? '1' : '0.35';
  });
  const parts = document.querySelectorAll('#manual-root .m-part');
  parts.forEach(function (p) { p.style.display = q ? 'none' : ''; });
  const empty = document.getElementById('m-empty');
  if (empty) empty.style.display = shown ? 'none' : 'block';
}

function _manualPrint() {
  const w = window.open('', '_blank');
  if (!w) { alert('Please allow pop-ups to open the printable manual.'); return; }
  const css = `
    *{box-sizing:border-box} body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1f2937;line-height:1.55;margin:0;padding:32px 40px;max-width:900px}
    h1{font-size:26px;color:#C04365;margin:0 0 4px} .sub{color:#6b7280;margin:0 0 24px;font-size:13px}
    h2{font-size:19px;margin:34px 0 8px;padding-bottom:6px;border-bottom:2px solid #C04365}
    h3{font-size:15px;margin:20px 0 6px;color:#111827} h4{font-size:13px;margin:14px 0 4px;color:#374151}
    p,li{font-size:12.5px} code{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:11.5px}
    table{width:100%;border-collapse:collapse;margin:8px 0;font-size:11.5px} th,td{border:1px solid #e5e7eb;padding:5px 8px;text-align:left;vertical-align:top} th{background:#f8fafc}
    .m-callout{border-radius:8px;padding:9px 12px;margin:10px 0;font-size:11.5px;border:1px solid #e5e7eb;background:#f8fafc}
    .m-pill{display:inline-block;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700}
    .m-shot{max-width:100%;border:1px solid #e5e7eb;border-radius:8px;margin:8px 0;display:block} .m-cap{font-size:10.5px;color:#6b7280;margin:-2px 0 10px}
    .m-muted{color:#6b7280} section{page-break-inside:avoid}
    .m-changelog{border-left:2px solid #f1d0da;padding-left:12px} .m-cl{display:flex;gap:10px;padding:5px 0;border-bottom:1px dashed #e5e7eb;font-size:11.5px} .m-cl-date{flex:0 0 60px;font-weight:700;color:#C04365}
  `;
  let body = '<h1>Nishka One — Operations &amp; Technical Manual</h1><p class="sub">' + MANUAL_VERSION + ' · Print with your browser to save as PDF.</p>';
  let lastPart = null;
  MANUAL_SECTIONS.forEach(function (s) {
    if (!_manualCanSee(s)) return;
    if (s.part !== lastPart) { body += '<h2>' + _manualPartMeta(s.part).label + '</h2>'; lastPart = s.part; }
    const shot = MANUAL_SHOTS[s.id];
    let shotHtml = '';
    if (shot) {
      shotHtml += '<img class="m-shot" src="' + location.origin + '/api/portal-assets/img/' + shot.src + '" onerror="this.style.display=\'none\'"><div class="m-cap">' + shot.cap + '</div>';
      const cos = MANUAL_CALLOUTS[s.id];
      if (cos && cos.length) {
        shotHtml += '<ol class="m-legend">' + cos.map(function (c) { return '<li><b>' + c.n + '.</b> ' + c.label + '</li>'; }).join('') + '</ol>';
      }
    }
    const figs = MANUAL_FIGURES[s.id];
    if (figs) {
      figs.forEach(function (f) {
        shotHtml += '<img class="m-shot" src="' + location.origin + '/api/portal-assets/img/' + f.src + '" onerror="this.style.display=\'none\'"><div class="m-cap">' + f.cap + '</div>';
        if (f.callouts && f.callouts.length) {
          shotHtml += '<ol class="m-legend">' + f.callouts.map(function (c) { return '<li><b>' + c.n + '.</b> ' + c.label + '</li>'; }).join('') + '</ol>';
        }
      });
    }
    const vids = MANUAL_VIDEOS[s.id];
    if (vids) {
      (Array.isArray(vids) ? vids : [vids]).forEach(function (vid) {
        shotHtml += '<img class="m-shot" src="' + location.origin + '/api/portal-assets/img/' + vid.src + '" onerror="this.style.display=\'none\'"><div class="m-cap">Walkthrough: ' + vid.cap + '</div>';
      });
    }
    body += '<h3>' + s.title + '</h3>' + shotHtml + s.html;
  });
  w.document.write('<!doctype html><html><head><meta charset="utf-8"><title>Nishka One Manual</title><style>' + css + '</style></head><body>' + body + '</body></html>');
  w.document.close();
  setTimeout(function () { try { w.focus(); w.print(); } catch (e) {} }, 500);
}

function renderManual(container) {
  window.__manualContainer = container;
  const styleId = 'manual-style';
  if (!document.getElementById(styleId)) {
    const st = document.createElement('style');
    st.id = styleId;
    st.textContent = `
      #manual-root{display:flex;gap:22px;align-items:flex-start}
      #manual-root .m-toc{position:sticky;top:12px;flex:0 0 240px;max-height:calc(100vh - 40px);overflow:auto;padding-right:6px}
      #manual-root .m-toc-group{padding:2px 0 8px 10px;margin-bottom:10px}
      #manual-root .m-toc-head{font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:.4px;margin:6px 0 4px}
      #manual-root .m-toc-link{display:block;font-size:12.5px;color:#334155;padding:4px 6px;border-radius:6px;cursor:pointer;text-decoration:none}
      #manual-root .m-toc-link:hover{background:#f1f5f9;color:#0f172a}
      #manual-root .m-content{flex:1;min-width:0}
      #manual-root .m-part{font-size:18px;margin:26px 0 10px;padding-bottom:6px;border-bottom:2px solid}
      #manual-root .m-sec{background:#fff;border:1px solid #eef0f4;border-radius:12px;padding:16px 18px;margin-bottom:14px;scroll-margin-top:12px}
      #manual-root .m-sec-title{font-size:16px;margin:0 0 8px;color:#111827}
      #manual-root .m-sec-body p,#manual-root .m-sec-body li{font-size:13px;line-height:1.6;color:#374151}
      #manual-root .m-sec-body h4{font-size:13px;margin:14px 0 4px;color:#0f172a;font-weight:800}
      #manual-root code{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px;color:#9a3412}
      #manual-root .m-tbl{width:100%;border-collapse:collapse;margin:8px 0;font-size:12.5px}
      #manual-root .m-tbl th,#manual-root .m-tbl td{border:1px solid #e5e7eb;padding:6px 9px;text-align:left;vertical-align:top}
      #manual-root .m-tbl th{background:#f8fafc;color:#334155}
      #manual-root .m-callout{border-radius:9px;padding:10px 13px;margin:12px 0;font-size:12.5px}
      #manual-root .m-callout ul{margin:6px 0 0 0}
      #manual-root .m-info{background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a}
      #manual-root .m-tip{background:#ecfdf5;border:1px solid #a7f3d0;color:#065f46}
      #manual-root .m-warn{background:#fff7ed;border:1px solid #fed7aa;color:#9a3412}
      #manual-root .m-pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;font-weight:700}
      #manual-root .m-shot{max-width:100%;border:1px solid #e5e7eb;border-radius:10px;margin:10px 0;display:block}
      #manual-root .m-cap{font-size:11px;color:#94a3b8;margin:-4px 0 8px}
      #manual-root .m-muted{color:#64748b}
      #manual-root .m-changelog{border-left:2px solid #f1d0da;margin:6px 0 4px;padding-left:14px}
      #manual-root .m-cl{display:flex;gap:12px;padding:8px 0;border-bottom:1px dashed #eef0f4}
      #manual-root .m-cl:last-child{border-bottom:0}
      #manual-root .m-cl-date{flex:0 0 66px;font-size:11px;font-weight:800;color:#C04365}
      #manual-root .m-cl div{font-size:13px;color:#374151}
      #manual-root .m-shot-wrap .m-dot{position:absolute;transform:translate(-50%,-50%);width:24px;height:24px;border-radius:50%;background:#C04365;color:#fff;font-size:12px;font-weight:800;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 3px rgba(192,67,101,.28);border:2px solid #fff;z-index:2}
      #manual-root .m-legend{list-style:none;margin:6px 0 12px;padding:0}
      #manual-root .m-legend li{display:flex;gap:8px;align-items:flex-start;font-size:12.5px;color:#475569;padding:3px 0}
      #manual-root .m-dot-mini{flex:0 0 19px;height:19px;border-radius:50%;background:#C04365;color:#fff;font-size:11px;font-weight:800;display:inline-flex;align-items:center;justify-content:center;margin-top:1px}
      #manual-root .m-vid{margin:10px 0}
      #manual-root .m-vid-tag{display:inline-flex;align-items:center;gap:5px;font-size:11px;font-weight:800;color:#C04365;background:#fdeef2;border:1px solid #f1d0da;border-radius:999px;padding:3px 10px;margin-bottom:6px}
      #manual-root .m-vid-img{border:2px solid #f1d0da}
      @media(max-width:900px){#manual-root{flex-direction:column}#manual-root .m-toc{position:static;flex:none;max-height:none;width:100%}}
    `;
    document.head.appendChild(st);
  }

  container.innerHTML =
    '<div style="background:#fff;border:1px solid #eef0f4;border-radius:12px;padding:14px 16px;margin-bottom:14px;display:flex;gap:12px;align-items:center;flex-wrap:wrap">'
    + '<div style="flex:1;min-width:220px">'
    + '<div style="font-size:20px;font-weight:800;color:#1A1A2E">Nishka One — Manual &amp; Help</div>'
    + '<div style="font-size:12px;color:#94a3b8">' + MANUAL_VERSION + ' · everything the app does, in one place.</div>'
    + '</div>'
    + '<input id="m-search" data-testid="manual-search" placeholder="Search the manual… (e.g. gold rate, GP, walk-ins)" oninput="_manualSearch(this.value)" '
    + 'style="flex:1;min-width:200px;padding:9px 12px;border:1px solid #E2E8F0;border-radius:9px;font-size:13px">'
    + '<label data-testid="manual-showall" style="display:inline-flex;align-items:center;gap:5px;font-size:12px;color:#475569;cursor:pointer;white-space:nowrap">'
    + '<input type="checkbox" ' + (_manualShowAll ? 'checked' : '') + ' onchange="_manualToggleAll(this.checked)"> Show all modules</label>'
    + (_manualIsAdmin() ? ('<button data-testid="manual-insights-btn" onclick="_manualInsights()" title="See which sections staff open most" style="padding:9px 14px;border:1px solid #f1d0da;border-radius:9px;background:#fff;color:#C04365;font-weight:700;font-size:13px;cursor:pointer"><i class="fa fa-chart-simple" style="margin-right:6px"></i>Insights</button>') : '')
    + '<button data-testid="manual-print-btn" onclick="_manualPrint()" style="padding:9px 16px;border:0;border-radius:9px;background:#C04365;color:#fff;font-weight:700;font-size:13px;cursor:pointer"><i class="fa fa-print" style="margin-right:6px"></i>Print / Save as PDF</button>'
    + '</div>'
    + '<div id="manual-root">'
    + '<aside class="m-toc" data-testid="manual-toc">' + _manualToc() + '</aside>'
    + '<div class="m-content" data-testid="manual-content">'
    + '<div id="m-empty" style="display:none;padding:24px;text-align:center;color:#94a3b8">No sections match your search.</div>'
    + _manualBody()
    + '</div></div>';

  _manualTrack('manual:opened');
}

// Expose for the portal's renderPage switch + inline handlers.
window.renderManual = renderManual;
window._manualGo = _manualGo;
window._manualSearch = _manualSearch;
window._manualPrint = _manualPrint;
window._manualToggleAll = _manualToggleAll;
window._manualInsights = _manualInsights;
