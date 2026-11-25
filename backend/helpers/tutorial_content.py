"""pt.597 — English source of the module tutorials (translated on demand, see routes/tutorials.py).
[[...]] marks an app label (button / tab / field) — shown bold and never translated, because the app itself is in English.
`modules` = the /my-modules keys that unlock the tutorial · `who: "managers"` marks a step meant for managers / store heads."""
import hashlib
import json

LANGS = [{"code": "en", "label": "English", "name": "English"}, {"code": "ml", "label": "മലയാളം", "name": "Malayalam"},
         {"code": "tl", "label": "Tagalog", "name": "Tagalog (Filipino)"}, {"code": "hi", "label": "हिन्दी", "name": "Hindi"}]
LANG_CODES = [x["code"] for x in LANGS]

TUTORIALS = [
    {"key": "tickets", "icon": "ticket-outline", "color": "#9C27B0", "modules": ["tickets"],
     "title": "Raise and follow a Helpdesk ticket",
     "summary": "Report a problem, get it approved, follow it and confirm the fix.",
     "steps": [
         {"title": "Open Helpdesk", "image": "t1-home.jpg",
          "body": "On the Home screen, tap [[Helpdesk]] (Support tickets & requests)."},
         {"title": "Start a new ticket", "image": "t1-hub.jpg",
          "body": "Helpdesk opens on the [[Dashboard]]. Tap the [[+]] button at the top right to raise a new ticket. [[My Tickets]] lists every ticket you raised."},
         {"title": "Pick the category", "image": "t2-category.jpg",
          "body": "Step 1 of 3: choose what kind of problem it is — for example [[IT & Hardware]], [[Inventory - Gold]], [[HR & Admin]] or [[Store Operations]]."},
         {"title": "Pick the exact issue", "image": "t3-type.jpg",
          "body": "Step 2 of 3: tap the issue that matches best. The coloured tag shows how urgent it is, and SLA shows how fast it should be fixed."},
         {"title": "Describe the problem", "image": "t4-details.jpg",
          "body": "Step 3 of 3: write a short [[Title]] and a clear [[Description]] — what you see, any error message and what you already tried. "
                  "If the ticket is for a colleague, pick their name under [[For whom]]. Your store is filled in for you."},
         {"title": "Add a photo and submit", "image": "t4b-details.jpg",
          "body": "Write the device or counter (for example POS Counter 2) and add a photo or PDF with [[Camera]], [[Gallery]] or [[PDF]]. "
                  "Tap [[Submit Ticket]]. You get a ticket number like TKT-2026-00123."},
         {"title": "Approval comes first", "image": "t5-waiting.jpg",
          "body": "Your store manager approves first, then the store director. The box [[Where is my request?]] shows who it is waiting for. "
                  "The repair clock starts only after approval, so remind your manager if it waits too long."},
         {"title": "Managers: approve or reject", "image": "t8-approve.jpg", "who": "managers",
          "body": "When a ticket from your team needs you, you get an app alert and a WhatsApp with a one-tap link. Open the ticket and tap [[Approve]] "
                  "or [[Reject]] with a reason. The ticket cannot move until you decide."},
         {"title": "Follow your ticket", "image": "",
          "body": "Open [[My Tickets]] to see all your tickets. Inside a ticket, use [[Comments]] to answer questions or add photos, and [[Activity]] "
                  "to see every step. You get an alert each time it moves."},
         {"title": "Confirm the fix", "image": "t7-confirm.jpg",
          "body": "When IT finishes, check it in the store. If it works, tap a star to confirm and rate. If not, tap [[No, Still Broken]] and say why. "
                  "The store has 3 days, then the store head has 3 days. If nobody confirms, the store manager and the store head are each fined AED 50 "
                  "and Mr. Javeed confirms it instead."},
         {"title": "Problem came back?", "image": "",
          "body": "A closed ticket can be reopened for a few days — the ticket shows the last date. After that, raise a follow-up ticket; "
                  "it is linked to the old one so IT sees the history."},
     ]},
    {"key": "attendance", "icon": "time-outline", "color": "#0277BD", "modules": ["attendance", "duty_roster", "duty-roster"],
     "title": "Attendance, leave and duty roster",
     "summary": "Punch in and out, check your month, ask for leave and see your duty.",
     "steps": [
         {"title": "Open Attendance and punch in", "image": "a1-attendance.jpg",
          "body": "On the Home screen, tap [[Attendance, Leave…]]. At your store, tap [[Punch In]] when you start and [[Check Out]] when you leave. "
                  "The app checks your location, and a selfie if your face is registered. [[Today's Status]] shows your times and hours."},
         {"title": "Breaks and other stores", "image": "",
          "body": "Stepping out during the shift? Tap [[Going Out]], then [[I'm Back (Return)]] when you return. Punching at another store needs your "
                  "manager's approval. Fingerprint machine punches appear in the app within about an hour."},
         {"title": "Quick actions", "image": "a1b-attendance.jpg",
          "body": "Below your status are the quick actions: [[Request Leave]], [[My Leaves]], [[History]], [[My Month]], [[My Duty]], [[Holidays]] "
                  "and [[Register Face]]."},
         {"title": "My Month", "image": "a2-month.jpg",
          "body": "[[My Month]] is your calendar: P present, A absent, HD half day, WO week off, L leave, H holiday. The yellow box shows your late "
                  "minutes: 30 minutes late are allowed per pay period, then half a day is cut, and another half day for every further 30 minutes."},
         {"title": "Request leave", "image": "a3-leave.jpg",
          "body": "Tap [[Request Leave]], choose the type ([[Annual Leave]], [[Sick Leave]], [[Emergency Leave]] or [[Unpaid Leave]]), pick the start "
                  "and end dates, write the reason and tap [[Submit Request]]. Your manager approves it in the app."},
         {"title": "Follow your leave", "image": "a4-myleaves.jpg",
          "body": "[[My Leaves]] shows every request as Pending, Approved or Rejected, with your leave balance at the top. You can cancel a request "
                  "while it is still pending."},
         {"title": "My Duty", "image": "a5-myduty.jpg",
          "body": "[[My Duty]] shows your shifts for the next two weeks. Your store manager plans the roster and the store director approves it. "
                  "You get a WhatsApp as soon as it is published."},
         {"title": "Managers: plan the roster", "image": "a6-roster.jpg", "who": "managers",
          "body": "Home → [[Duty Roster]] → [[New roster]]. Plan the two weeks and submit it; the store director approves it in [[Approvals inbox]]. "
                  "A change after publishing needs a reason and two approvals. [[Weekly offs]] and [[Fairness]] help you share days off evenly."},
     ]},
    {"key": "procurement", "icon": "cart-outline", "color": "#2E7D32", "modules": ["procurement"],
     "title": "Raise a procurement request",
     "summary": "Ask to buy something, get a bill approved or take stock from HO — and follow it to the PO.",
     "steps": [
         {"title": "Open Procurement", "image": "p1-procurement.jpg",
          "body": "Home → [[Procurement]]. Store managers, store directors and HO teams raise requests here. Other staff ask for a laptop, mobile or "
                  "device through Helpdesk → IT & Hardware, and IT passes it to Procurement. Tap [[+ New]] to start."},
         {"title": "Choose the kind of request", "image": "p2-new.jpg",
          "body": "[[Purchase]]: buy something new. [[Issue from HO]]: stock HO already has, like bags, packaging or tags. [[Bill approval]]: a supplier "
                  "bill you already received. Then choose [[Goods]] or [[Service]], the [[Category]] and, under [[For whom]], the colleague it is for."},
         {"title": "Priority, date and VAT", "image": "p3-new.jpg",
          "body": "Set the [[Priority]] and the [[Needed by]] date. Choose [[Local purchase]] or [[Import]], keep VAT ticked if the quotation has VAT, "
                  "and pick the payment condition that is printed on the PO."},
         {"title": "Add the items", "image": "p4-new.jpg",
          "body": "Under [[Items]], write what you need, the brand and model if you know them, the quantity, the unit and the estimated price. "
                  "Tap [[Add another item]] for more lines."},
         {"title": "Attach the quote and submit", "image": "p5-new.jpg",
          "body": "Attach the quotation with [[Photo]] or [[PDF / file]], fill in [[Why is this needed?]] and check the [[Estimated total]]. "
                  "Tap [[Submit for approval]], or [[Save as draft]] to finish later."},
         {"title": "How it gets approved", "image": "",
          "body": "The request moves one step at a time: line manager or HOD → store head → technical check for IT items → category head → budget → "
                  "operations → finance, and the MD above AED 25,000. Only the person whose turn it is gets the alert, with a one-tap link."},
         {"title": "Follow it to the PO", "image": "p6-requests.jpg",
          "body": "The [[Requests]] tab shows [[Open]], [[Awaiting approval]] and [[Approved & ordered]]. Open a request to see where it is, read the "
                  "comments and see the PO. When the goods arrive, tap [[Received]]."},
     ]},
    {"key": "walkins_crm", "icon": "people-outline", "color": "#E65100", "modules": ["walk_ins", "walk-ins", "crm"],
     "title": "Walk-ins and CRM",
     "summary": "Count every customer who walks in, record lost sales and wish customers on their special days.",
     "steps": [
         {"title": "Open the Walk-In Tracker", "image": "w1-entry.jpg",
          "body": "Home → [[Walk-In Tracker]] → [[Entry]]. The top row shows today's groups, people, sales and scheme visits for your store."},
         {"title": "Log each group", "image": "",
          "body": "When customers walk in, type how many people are in the group on the keypad, tap who is attending them under [[Attended by]], "
                  "then tap [[SALES]] if they came to shop or [[SCHEME]] if they came for a scheme. Made a mistake? Undo your last entry straight away."},
         {"title": "Record a walk-out", "image": "w2-walkouts.jpg",
          "body": "If a customer leaves without buying, open [[Walk-Outs]] → [[Log Walk-Out]] and note what they wanted and why they left. "
                  "Follow up later and move it to [[Contacted]] or [[Converted]]."},
         {"title": "Wish your customers", "image": "c1-crm.jpg",
          "body": "Home → [[CRM]] → [[Occasions]] lists customers' birthdays and anniversaries today and in the next 7 days. Tap Call or WhatsApp to "
                  "wish them. Calling does not mark the wish — tap the green tick only after you really wished them."},
         {"title": "Leads and follow-ups", "image": "",
          "body": "If you have [[Leads]] and [[Follow-ups]] in CRM, record every call or visit with [[Log follow-up]] so no customer is forgotten. "
                  "Phone numbers stay hidden — always call through the app."},
     ]},
    {"key": "incentives", "icon": "trophy-outline", "color": "#B8860B", "modules": ["incentives"],
     "title": "My incentives and fines",
     "summary": "See what you earned, how mistakes and fines work, and how your slip matches the app.",
     "steps": [
         {"title": "Open My Incentives", "image": "i2-fines.jpg",
          "body": "Tap [[Incentives]] at the bottom of the app and use the arrows to change the month. [[Total Earned]], [[Paid]], [[Pending]] and "
                  "[[Balance]] show your money for that month; [[My Schemes]] shows the scheme customers you signed."},
         {"title": "Branch leaderboard", "image": "",
          "body": "[[Branch Leaderboard]] ranks your store's team by GP achievement %. Only percentages are shown — nobody sees your sales amounts."},
         {"title": "Mistakes and fines", "image": "i1-incentives.jpg",
          "body": "Every approved mistake ticket, for example a VAT invoice correction, counts. The first 3 mistakes are warnings. From the 4th: AED 50, "
                  "then AED 100, AED 150 and so on. The card shows the fines this month, what was taken from this month's incentive and what carries "
                  "to next month."},
         {"title": "The alert after a mistake", "image": "",
          "body": "After each mistake you get a short WhatsApp that tells you how many mistakes you made in the last 3 months. Your store head gets the "
                  "full details. Check your work before you bill."},
         {"title": "Your incentive slip", "image": "",
          "body": "Your incentive slip from payroll shows the same lines — fines this month, the amount taken from your incentive and the amount "
                  "carried forward — so it always matches the app."},
         {"title": "Managers and store heads", "image": "", "who": "managers",
          "body": "If a finished ticket is not confirmed in time, the store manager and the store head are each fined AED 50. Confirm finished tickets "
                  "within 3 days to avoid it."},
     ]},
]

_BY_KEY = {t["key"]: t for t in TUTORIALS}


def by_key(key: str):
    return _BY_KEY.get(key)


def source_text(t: dict) -> dict:
    return {"title": t["title"], "summary": t["summary"], "steps": [{"title": s["title"], "body": s["body"]} for s in t["steps"]]}


def source_hash(t: dict) -> str:
    return hashlib.sha1(json.dumps(source_text(t), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
