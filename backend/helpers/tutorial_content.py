"""pt.597 — English source of the module tutorials (translated on demand, see routes/tutorials.py).
[[...]] marks an app label (button / tab / field) — shown bold and never translated, because the app itself is in English.
`modules` = the /my-modules keys that unlock the tutorial · `who: "managers"` marks a step meant for managers / store heads.
pt.598 — every guide ends with a 3-question `quiz` (`answer` = index of the right option; the options are translated, the answer is not)."""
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
     ],
     "quiz": [
         {"q": "Who approves your ticket first?", "options": ["IT, as soon as you submit", "Your store manager, then the store director", "Mr. Javeed"], "answer": 1},
         {"q": "When does the repair clock (SLA) start?", "options": ["When you submit the ticket", "Only after the ticket is approved", "When IT calls you"], "answer": 1},
         {"q": "IT finished the job but it still does not work. What do you do?", "options": ["Tap No, Still Broken and say why", "Give it 5 stars anyway", "Wait and say nothing"], "answer": 0},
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
     ],
     "quiz": [
         {"q": "How many late minutes are allowed per pay period before half a day is cut?", "options": ["10 minutes", "30 minutes", "60 minutes"], "answer": 1},
         {"q": "You step out during your shift. What do you tap?", "options": ["Check Out", "Going Out, then I'm Back (Return)", "Request Leave"], "answer": 1},
         {"q": "Where do you see your shifts for the next two weeks?", "options": ["My Duty", "Holidays", "My Leaves"], "answer": 0},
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
     ],
     "quiz": [
         {"q": "You need packaging bags that HO already keeps in stock. Which request is it?", "options": ["Purchase", "Issue from HO", "Bill approval"], "answer": 1},
         {"q": "Who gets the alert to approve your request?", "options": ["Everyone in the chain at once", "Only the person whose turn it is", "Only Finance"], "answer": 1},
         {"q": "The goods have arrived. What do you do in the request?", "options": ["Tap Received", "Raise a new request", "Nothing"], "answer": 0},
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
     ],
     "quiz": [
         {"q": "A group of 3 people walks in to shop. What do you log?", "options": ["3 on the keypad, who attends them, then SALES", "Three entries of 1 as SCHEME", "Nothing until they buy"], "answer": 0},
         {"q": "A customer leaves without buying. Where do you note it?", "options": ["Walk-Outs → Log Walk-Out", "Helpdesk", "CRM → Occasions"], "answer": 0},
         {"q": "When do you tap the green tick on a birthday or anniversary?", "options": ["As soon as you tap Call", "Only after you really wished the customer", "At the end of the month"], "answer": 1},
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
     ],
     "quiz": [
         {"q": "How many mistakes are only warnings?", "options": ["The first 1", "The first 3", "The first 5"], "answer": 1},
         {"q": "What is the fine for the 4th mistake?", "options": ["AED 50", "AED 100", "AED 150"], "answer": 0},
         {"q": "What does the Branch Leaderboard show about you?", "options": ["Your sales amounts", "Only your GP achievement %", "Your fines"], "answer": 1},
     ]},
    {"key": "travel", "icon": "airplane-outline", "color": "#1D4ED8", "modules": ["travel"],
     "title": "Request business travel",
     "summary": "Ask for a flight, a hotel or a local trip, get it approved and claim your expenses.",
     "steps": [
         {"title": "Open Travel", "image": "tr1-travel.jpg",
          "body": "Home → [[Travel]]. Your open trips are listed under [[My trips]]. Tap [[New travel request]] for a flight, [[Local travel]] for a taxi or "
                  "intercity trip, or [[Hotel booking (stay only)]] when you only need a hotel."},
         {"title": "Fill your traveler profile once", "image": "",
          "body": "The first time, tap the orange box and fill in your gender, date of birth, nationality, passport number and expiry. It is filled in for "
                  "every request after that. Passport and ID numbers are encrypted — other travelers only see them masked."},
         {"title": "Who is travelling", "image": "tr2-new.jpg",
          "body": "Pick [[Air travel]], [[Local travel]] or [[Hotel only]] at the top. You are added as the traveler; tap [[Add colleague]] when a group "
                  "travels together — it is one request, approved, booked and billed as one trip. Fill [[Advance]] and [[Per diem days]] only if needed."},
         {"title": "See who will approve", "image": "",
          "body": "The [[Who will approve]] box shows the chain before you submit — for example your line manager, the store director, the Operations Head "
                  "and then the travel desk. Each approver gets a 09:00 summary of what waits for them. Travel above your grade or at short notice may "
                  "need the Operations Head's confirmation."},
         {"title": "Trip details", "image": "tr3-trip.jpg",
          "body": "Choose the [[Reason for travel]] and write a [[Short description]]. Set the [[Trip type]] ([[One-way]], [[Return]] or [[Multi-city]]), "
                  "the [[From city]] and [[To city]], the [[Departure]] and [[Return]] dates and your preferred time. A [[Purchase]] trip also needs the "
                  "supplier and the expected purchase value."},
         {"title": "Flight, hotel and extras", "image": "tr4-extras.jpg",
          "body": "Under [[Flight]] pick the class — the app shows what your grade allows. Tick [[Hotel needed]] for a stay, [[Airport transfer / local "
                  "transport needed]] for a car, and urgent travel only when it really is urgent. Tap [[Submit for approval]], or [[Save as draft]] to "
                  "finish later."},
         {"title": "Managers: approve or reject", "image": "", "who": "managers",
          "body": "When a trip waits for you, open it from the alert and tap [[Approve]], [[Reject]] or [[Send back]] with a comment. Approved trips go "
                  "to the travel desk."},
         {"title": "Pick your option", "image": "",
          "body": "The travel desk sends flight and hotel options. Open the trip, choose one and tap [[Select these options]]. If none fits, tap "
                  "[[Ask the desk for alternatives]]. An option above the limit goes back to the Operations Head."},
         {"title": "Tickets and changes", "image": "",
          "body": "When it is booked, your e-tickets and hotel voucher are in the trip, and [[Download trip pack (PDF)]] keeps everything in one file. "
                  "Need a date change, a name correction or a cancellation? Tap [[Raise a change / cancellation]]."},
         {"title": "Claim your expenses", "image": "",
          "body": "After the trip, tap [[File an expense claim]]. Add each expense and snap a photo of every receipt — the app reads the amount, so check "
                  "it. Tap [[Submit claim]]: your store head or HOD approves and Accounts pays you."},
     ],
     "quiz": [
         {"q": "Three colleagues travel to the same meeting. How many requests?", "options": ["One request — add the colleagues", "Three separate requests", "No request, just tell the travel desk"], "answer": 0},
         {"q": "None of the flight options from the travel desk suits you. What do you do?", "options": ["Book one yourself", "Tap Ask the desk for alternatives", "Cancel the trip"], "answer": 1},
         {"q": "How do you get your money back for a taxi or a meal on the trip?", "options": ["Give the bills to HR next month", "File an expense claim with a photo of each receipt", "Add it to the advance"], "answer": 1},
     ]},
    {"key": "sops", "icon": "document-text-outline", "color": "#3949AB", "modules": ["sop"],
     "title": "Read and follow SOPs",
     "summary": "Find the right SOP, acknowledge it and finish your daily checklist.",
     "steps": [
         {"title": "Open SOPs", "image": "s1-sops.jpg",
          "body": "Tap [[SOPs]] at the bottom of the app. There are two tabs: [[Daily Checklist]] for today's tasks and [[All SOPs]] for the SOP library."},
         {"title": "Find an SOP", "image": "s2-search.jpg",
          "body": "Open [[All SOPs]] and type what you need, or tap a quick search such as [[Sales]], [[Discount]], [[Offer]], [[Greeting]], [[Grooming]] "
                  "or [[Customer]]. Each card shows the SOP code, the title and who it is for."},
         {"title": "Read the steps", "image": "s3-sop.jpg",
          "body": "Open the SOP. Check the version and [[Applicable to]], then tap each of the [[Procedure Steps]] to read it. If there is a form or a "
                  "picture, tap [[View Attachment]]."},
         {"title": "Acknowledge it", "image": "s4-ack.jpg",
          "body": "At the bottom, tap [[I Acknowledge]]. This confirms you have read and understood the SOP and records the date. Acknowledge only "
                  "after you have read every step."},
         {"title": "Your daily checklist", "image": "",
          "body": "SOPs with daily tasks appear in [[Daily Checklist]] after you acknowledge them. Tick each task when it is done; [[Today's Progress]] "
                  "shows how much is complete. Finish the list every day."},
         {"title": "Your SOP compliance", "image": "",
          "body": "Home → [[SOP Platform]] shows your [[SOP Compliance]]: how many of the SOPs for your job you have acknowledged and how many are still "
                  "pending. Keep it at 100%."},
     ],
     "quiz": [
         {"q": "When should you tap I Acknowledge?", "options": ["As soon as the SOP opens", "Only after reading every step", "At the end of the month"], "answer": 1},
         {"q": "Where do you find today's SOP tasks?", "options": ["Daily Checklist", "Helpdesk", "Incentives"], "answer": 0},
         {"q": "You need the rule for giving a discount. What is the quickest way?", "options": ["Ask a colleague", "All SOPs → tap Discount", "Raise a ticket"], "answer": 1},
     ]},
    {"key": "assessments", "icon": "clipboard-outline", "color": "#6A1B9A", "modules": ["appraisals", "assessments"],
     "title": "Fill your assessment",
     "summary": "Rate yourself honestly, submit on time and follow the review.",
     "steps": [
         {"title": "Open Assessments", "image": "",
          "body": "Tap [[Assessments]] at the bottom of the app. The forms HR sends you are listed under [[My Forms]] with their status: [[NOT FILLED]], "
                  "[[IN PROGRESS]], [[SUBMITTED]], [[UNDER REVIEW]], [[APPROVED]] or [[REJECTED]]. You get a WhatsApp when a new form is published and a "
                  "reminder before it closes."},
         {"title": "Open your form", "image": "as1-form.jpg",
          "body": "Tap the form. The top explains what it is about and shows your name and ID. Each question shows the most marks you can get."},
         {"title": "Rate each question", "image": "as2-rate.jpg",
          "body": "Under [[Select your rating]] tap the answer that is true for you — [[Excellent]], [[Very Good]], [[Good]], [[Average]] or [[Poor]]. "
                  "The marks for each answer are shown next to it. Some questions ask for a number, such as your achievement %."},
         {"title": "Be honest", "image": "",
          "body": "Answer for yourself, the way you really work. Questions about your store manager and store head help the company improve its "
                  "leadership — answer them truthfully too."},
         {"title": "Comments and submit", "image": "",
          "body": "Add [[Additional Comments (Optional)]] if you want to explain anything. Check [[YOUR TOTAL SCORE]], then tap [[Submit for Review]]. "
                  "After submitting you cannot change your answers, so check them first."},
         {"title": "Follow the review", "image": "",
          "body": "Open the form again to see the [[Progress Timeline]] and [[Next Approval By:]] — who has it now. If it comes back as "
                  "[[RETURNED – UPDATE]], read the comment, fix your answers and submit again."},
         {"title": "Managers: review your team", "image": "", "who": "managers",
          "body": "Open [[Pending Review]] and tap a form. Read each answer. If you are a middle step, tap [[Approve & forward]] — or send it back with a "
                  "comment so the person can fix it (they see [[RETURNED – UPDATE]]). The last reviewer gives the rating, writes the comments and submits."},
     ],
     "quiz": [
         {"q": "Where do you find the forms HR sent you?", "options": ["Assessments → My Forms", "SOPs → All SOPs", "Profile → Edit profile"], "answer": 0},
         {"q": "Can you change your answers after Submit for Review?", "options": ["Yes, any time", "No — check them before you submit", "Only on Fridays"], "answer": 1},
         {"q": "Where do you see who has your form now?", "options": ["Progress Timeline → Next Approval By", "Ask a colleague", "SOPs → Daily Checklist"], "answer": 0},
     ]},
]

_BY_KEY = {t["key"]: t for t in TUTORIALS}


def by_key(key: str):
    return _BY_KEY.get(key)


def source_text(t: dict) -> dict:
    return {"title": t["title"], "summary": t["summary"], "steps": [{"title": s["title"], "body": s["body"]} for s in t["steps"]],
            "quiz": [{"q": x["q"], "options": x["options"]} for x in t.get("quiz") or []]}


def source_hash(t: dict) -> str:
    return hashlib.sha1(json.dumps(source_text(t), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
