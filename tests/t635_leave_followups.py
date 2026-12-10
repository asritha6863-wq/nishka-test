"""pt.635 — (1) Return ticket: HR may ask for it while a leave request waits for approval ('ask + remind daily' / 'ask once'); never
mandatory, not the leave's own document. (2) Daily 11:00 UAE reminder to employees whose pending leave has no certificate / ticket
(or an asked return ticket with 'remind daily'): once per request per day, not on the day it was sent, until uploaded or decided.
(3) Leave Documents report (portal): every leave with its documents, open / download each, ZIP of all, Excel list — a tick in the
Permission Center (HR by default). (4) My Duty → Swap history with who decided.
QA only: 9001 Super Admin (HR rights), 9011 manager, 9012 director, 9013 employee. 9013's manager is 9011 for the run and put back.
Leave requests are in 2031 and end cancelled; the swap rows are five fixed QA rows (DRS-QA635A…E, store 'QA635 STORE', kept, never
listed for real people); reminders run in-process for QA accounts only (never the real 11:00 run). THE SUITE DELETES NOTHING and
writes to no real person, leave, swap, roster or tick. The role matrix of the Permission Center is only READ.
Run:  nohup python3 /app/tests/t635_leave_followups.py > /tmp/t635.log 2>&1 &   (~6 min; alone)."""
import asyncio
import io
import json
import sys
import zipfile
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t634_leave_docs_my_duty_friday as t4  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/635_", u.ok
API = BASE + "/api"
get, post, up, ask, act, tick, mine, waiting, detail, PNG, PDF = t4.get, t4.post, t4.up, t4.ask, t4.act, t4.tick, t4.mine, t4.waiting, t4.detail, t4.PNG, t4.PDF
QA = ["9001", "9011", "9012", "9013"]
START = datetime.now(timezone.utc).replace(tzinfo=None)
OLD = "LV-QA635-OLD"
SW = {k: f"DRS-QA635{k}" for k in "ABCDE"}
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
D0, D1, D2, D3 = [(UAE_TODAY + timedelta(days=i)).isoformat() for i in range(4)]
REPORT = "/leave/documents-report"


def up_rt(h, leave_id, name="return-ticket.pdf", data=PDF, ctype="application/pdf"):
    return requests.post(f"{API}/leave/files?leave_id={leave_id}&kind=return_ticket", headers=h, files={"file": (name, data, ctype)}, timeout=180)


def ask_rt(h, leave_id, remind=True):
    return post(f"/leave/{leave_id}/return-ticket", h, {"remind": remind})


def bells(eid, kind, ref=None):
    q = {"recipient_employee_id": eid, "notification_type": kind, "created_at": {"$gte": START}}
    return db.notifications.count_documents({**q, **({"reference_id": ref} if ref else {})})


def send(h, lt, day, files=None, reason="QA635 test request"):
    """A new pending request of 9013 (with its ticket when the type needs one) → leave_id."""
    ids = [up(h, n, d, c).json()["file_id"] for n, d, c in (files or [])]
    r = ask(h, "9013", lt, day, ids=ids or None, reason=reason)
    assert r.status_code == 200, (r.status_code, detail(r))
    return r.json()["leave_id"]


TICKET = [("ticket.pdf", PDF, "application/pdf")]


# ───────────────────────── 1 · return ticket ─────────────────────────
async def return_ticket_part(Ad, Mg, Dr, St):
    from routes import approval_adapters as AA
    L1 = send(St, "annual", "2031-08-04", TICKET)
    m = mine(St, L1)
    ok("a leave request starts with no return ticket asked; HR sees 'can ask', the employee and the approver do not",
       m["return_ticket"] == {"asked": False, "asked_at": None, "asked_by_name": None, "remind": False, "uploaded": False, "can_ask": False}
       and waiting(Mg, L1)["return_ticket"]["can_ask"] is False and waiting(Ad, L1, "9001")["return_ticket"]["can_ask"] is True, m.get("return_ticket"))
    r = [ask_rt(h, L1).status_code for h in (St, Mg, Dr)]
    ok("only HR can ask for a return ticket: the employee, the approving manager and a director get 403; signed out 401; an unknown request 404",
       r == [403, 403, 403] and requests.post(f"{API}/leave/{L1}/return-ticket", json={"remind": True}, timeout=60).status_code == 401 and ask_rt(Ad, "LV-NOPE").status_code == 404
       and "return_ticket" not in db.leave_requests.find_one({"leave_id": L1}), r)
    r0 = up_rt(St, L1)
    r = ask_rt(Ad, L1, True)
    d = r.json().get("return_ticket") or {}
    saved = db.leave_requests.find_one({"leave_id": L1}).get("return_ticket") or {}
    bell = db.notifications.find_one({"recipient_employee_id": "9013", "notification_type": "leave_return_ticket_asked", "reference_id": L1}) or {}
    ok("before HR asks, a return ticket cannot be uploaded (400); HR asks with 'remind daily': saved with who and when, the employee gets ONE app note that says it is not mandatory",
       r0.status_code == 400 and "has not asked" in detail(r0) and r.status_code == 200 and d["asked"] is True and d["remind"] is True and d["uploaded"] is False and d["can_ask"] is False
       and saved.get("asked_by") == "9001" and saved.get("remind") is True and bells("9013", "leave_return_ticket_asked", L1) == 1
       and "not mandatory" in str(bell.get("message")) and "reminder every day" in str(bell.get("message")) and bell.get("title") == "Return ticket requested", (r0.status_code, r.status_code, d, bell.get("message")))
    r = ask_rt(Ad, L1, False)
    m = mine(St, L1)
    ok("asking twice is refused (400 'already asked'); the employee sees it asked by HR, the leave's own document is still complete",
       r.status_code == 400 and "already asked" in detail(r) and bells("9013", "leave_return_ticket_asked", L1) == 1 and m["return_ticket"]["asked"] is True
       and m["return_ticket"]["asked_by_name"] == "QA-ADMIN (TEST)" and m["document"] == {"need": "send", "label": "Ticket or travel document", "count": 1, "missing": False}, (r.status_code, m.get("return_ticket")))
    s = await AA._l_sum(await AA._l_load(L1, ""), "")
    ok("the approver's one-tap page (e-mail / WhatsApp) says the return ticket is asked, not uploaded and not mandatory",
       ("Return ticket", "asked by HR, not uploaded yet (not mandatory)") in s["rows"] and ("Ticket or travel document", "1 file attached — open the app to view") in s["rows"], s["rows"])

    L2 = send(St, "annual", "2031-08-11", TICKET)
    r1, r2 = ask_rt(Ad, L2, False), act(Mg, L2, "approve")
    bell = db.notifications.find_one({"recipient_employee_id": "9013", "notification_type": "leave_return_ticket_asked", "reference_id": L2}) or {}
    ok("NOT mandatory: asked once (no 'reminder every day' in the note) and the request is approved without the return ticket",
       r1.status_code == 200 and r1.json()["return_ticket"]["remind"] is False and "reminder every day" not in str(bell.get("message")) and r2.status_code == 200
       and r2.json()["status"] == "approved", (r1.status_code, r2.status_code, detail(r2)))
    L4 = send(St, "unpaid", "2031-08-12")                              # a leave type with no document of its own
    r1, r2 = up_rt(St, L2), ask_rt(Ad, L4, True)
    f = r1.json()
    m = mine(St, L2)
    ok("the employee can still upload it after approval: the file is marked 'return ticket', the request shows it uploaded, the HR person who asked gets one app note (no WhatsApp)",
       r1.status_code == 200 and f["kind"] == "return_ticket" and m["return_ticket"]["uploaded"] is True and m["document"]["count"] == 1 and len(m["attachments"]) == 2
       and bells("9001", "leave_return_ticket_uploaded", L2) == 1 and r2.status_code == 200, (r1.status_code, f, m.get("return_ticket")))
    r = [ask_rt(Ad, L2, True).status_code, get(f"/leave/files/{f['file_id']}", Mg).status_code, get(f"/leave/files/{f['file_id']}", Dr).status_code]
    ok("a decided request cannot be asked any more (400); the return ticket opens for the approver, not for another director", r == [400, 200, 404], r)

    db.leave_requests.replace_one({"leave_id": OLD}, t4.leave_doc(OLD, "2031-08-06", "annual"), upsert=True)
    r1, r2 = ask_rt(Ad, OLD, False), up_rt(St, OLD)
    w = waiting(Mg, OLD)
    r3 = act(Mg, OLD, "approve")
    ok("a return ticket is not the leave's own document: an annual leave with only the return ticket still shows 'ticket missing' and cannot be approved (400)",
       r1.status_code == 200 and r2.status_code == 200 and w["document"] == {"need": "send", "label": "Ticket or travel document", "count": 0, "missing": True}
       and w["return_ticket"]["uploaded"] is True and r3.status_code == 400 and "No ticket or travel document is attached" in detail(r3), (r1.status_code, r2.status_code, w.get("document"), r3.status_code))
    return L1, L2, L4


# ───────────────────────── 2 · the 11:00 reminder ─────────────────────────
async def reminder_part(Ad, Mg, St, L1, L2, L4):
    from routes import leave_doc_reminder as R
    at = lambda h, m: datetime(2031, 3, 4, h, m)   # noqa: E731  (UAE wall clock)
    ok("the reminder is due from 11:00 UAE (up to 3 hours late after a restart), not before and not after",
       [R.due(at(10, 59)), R.due(at(11, 0)), R.due(at(13, 59)), R.due(at(14, 0)), R.due(at(9, 0)), R.due(at(23, 0))] == [False, True, True, False, False, False] and R.REMIND_AT == (11, 0))
    r = await R.tick(now=datetime(2031, 3, 4, 5, 0, tzinfo=timezone.utc))   # 09:00 UAE
    src = open("/app/backend/routes/scheduled_jobs.py").read()
    ok("the server's own clock calls it every minute; outside the window it does nothing", r is None and R._done_day == "" and "leave_doc_reminder.tick()" in src)
    L3 = send(St, "annual", "2031-08-18", TICKET)                      # complete, nothing asked → never reminded
    real0 = db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "doc_reminder": {"$exists": True}})
    r = await R.send_reminders(D0, test_only=True)
    ok("not on the day the request was sent / the ticket was asked: today's run reminds nobody", r == {"day": D0, "reminded": 0, "leaves": []}, r)
    n0 = bells("9013", "leave_document_reminder")
    r = await R.send_reminders(D1, test_only=True)
    got = {x["leave_id"]: (x["document"], x["return_ticket"]) for x in r["leaves"]}
    b_old = db.notifications.find_one({"recipient_employee_id": "9013", "notification_type": "leave_document_reminder", "reference_id": OLD}) or {}
    b_l1 = db.notifications.find_one({"recipient_employee_id": "9013", "notification_type": "leave_document_reminder", "reference_id": L1}) or {}
    ok("next day: the request without its ticket is reminded (document), the two with 'remind daily' are reminded for the return ticket; "
       "'asked once', complete and approved requests are left alone — one app note each",
       got == {OLD: (True, False), L1: (False, True), L4: (False, True)} and bells("9013", "leave_document_reminder") == n0 + 3 and L2 not in got and L3 not in got, (got, n0))
    ok("the words: 'still waiting: the ticket or travel document is missing … cannot be approved without it' / 'HR asked for your return ticket … not mandatory', both say where to upload",
       b_old.get("title") == "Leave document reminder" and "annual leave 06/08/2031 → 06/08/2031 is still waiting: the ticket or travel document is missing, and it cannot be approved without it." in str(b_old.get("message"))
       and b_l1.get("title") == "Return ticket reminder" and "HR asked for your return ticket for your annual leave 04/08/2031 → 04/08/2031. It is not mandatory" in str(b_l1.get("message"))
       and all("app → Attendance → My Leaves" in str(b.get("message")) for b in (b_old, b_l1)), (b_old.get("message"), b_l1.get("message")))
    r = await R.send_reminders(D1, test_only=True)
    stamp = db.leave_requests.find_one({"leave_id": OLD})["doc_reminder"]
    ok("once per request per day: a second run the same day sends nothing", r["reminded"] == 0 and bells("9013", "leave_document_reminder") == n0 + 3 and stamp["day"] == D1 and stamp["count"] == 1, (r, stamp))
    r = await R.send_reminders(D2, test_only=True)
    ok("every day until it is there: the day after all three are reminded again (2nd reminder counted on the request)",
       {x["leave_id"] for x in r["leaves"]} == {OLD, L1, L4} and db.leave_requests.find_one({"leave_id": OLD})["doc_reminder"] == {**stamp, "day": D2, "count": 2, "at": db.leave_requests.find_one({"leave_id": OLD})["doc_reminder"]["at"]}
       and bells("9013", "leave_document_reminder") == n0 + 6, r)
    r1, r2, r3 = up(St, "ticket.pdf", PDF, "application/pdf", leave_id=OLD), up_rt(St, L1), up_rt(St, L4)
    r = await R.send_reminders(D3, test_only=True)
    ok("uploaded → no more reminders (the ticket on one, the return ticket on the others)", [r1.status_code, r2.status_code, r3.status_code] == [200, 200, 200] and r["reminded"] == 0
       and bells("9013", "leave_document_reminder") == n0 + 6, (r1.status_code, r2.status_code, r3.status_code, r))
    db.leave_requests.update_one({"leave_id": L3}, {"$set": {"return_ticket": {"asked_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(), "asked_by": "9001", "asked_by_name": "QA-ADMIN (TEST)", "remind": True}}})
    r = act(Mg, L3, "reject", "QA635 — test")
    r2 = await R.send_reminders(D3, test_only=True)
    ok("decided → no more reminders: a rejected request with an open 'remind daily' return ticket is not reminded", r.status_code == 200 and r2["reminded"] == 0, (r.status_code, r2))
    ok("the QA run touched no real person's request (the real run at 11:00 is the only one that does, and it skips QA accounts)",
       db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "doc_reminder": {"$exists": True}}) == real0
       and not db.notifications.count_documents({"notification_type": "leave_document_reminder", "created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}}))
    return L3


# ───────────────────────── 3 · Leave Documents report ─────────────────────────
def report_part(Ad, Mg, Dr, St, L1, L2):
    from openpyxl import load_workbook
    reg = next((m for m in get("/modules-registry", Ad).json()["modules"] if m["key"] == "leave_documents"), {})
    ok("the Permission Center has a 'Leave Documents Report' line (HR Management) with View and Export, on for HR only to start with",
       reg.get("label") == "Leave Documents Report" and reg.get("actions") == ["view", "export"] and reg.get("category") == "HR Management" and reg.get("default_roles") == ["hr"], reg)
    code = [get(REPORT, h).status_code for h in (St, Mg, Dr)] + [requests.get(API + REPORT, timeout=60).status_code, get(REPORT + "/export.xlsx", Mg).status_code, get(REPORT + "/export.zip", St).status_code]
    ok("the report and its downloads are closed to an employee, a manager and a director (403) and to anybody signed out (401)", code == [403, 403, 403, 401, 403, 403], code)
    d = get(REPORT, Ad).json()
    by = {r["leave_id"]: r for r in d["rows"]}
    ok("HR / Super Admin open it: every leave request with its documents; a QA account sees QA requests only (real requests are never mixed in, and real HR never sees QA ones)",
       d["total"] >= 5 and {r["employee_id"] for r in d["rows"]} <= set(QA) and d["can_export"] is True and d["can_ask"] is True and d["summary"]["leaves"] == d["total"]
       and {L1, L2, OLD} <= set(by) and d["branches"] == ["AL QUOZ"], (d["total"], d["summary"], d["branches"]))
    r1, r2 = by[L1], by[L2]
    ok("a row shows the person, the leave, the approver, each file (the return ticket marked) and the reminders sent",
       r1["employee_name"] == "QA-STAFF (TEST)" and r1["leave_name"] == "Annual leave" and r1["approver_name"] == "QA-MANAGER (TEST)" and r1["status"] == "pending"
       and sorted((f["name"], f["kind"]) for f in r1["attachments"]) == [("return-ticket.pdf", "return_ticket"), ("ticket.pdf", "document")] and "path" not in r1["attachments"][0]
       and r1["return_ticket"]["uploaded"] is True and r1["reminders"] == {"count": 2, "last_day": D2} and r2["status"] == "approved" and by[OLD]["reminders"]["count"] == 2, r1)
    f = lambda **kw: get(REPORT, Ad, params=kw).json()   # noqa: E731
    ids = lambda x: {r["leave_id"] for r in x["rows"]}   # noqa: E731
    chk = {"status": L2 in ids(f(status="approved")) and L1 not in ids(f(status="approved")), "type": not ids(f(leave_type="sick", date_from="2031-08-01")),
           "dates": ids(f(date_from="2031-08-04", date_to="2031-08-05", status="pending")) == {L1} and L1 in ids(f(date_from="2031-08-04", date_to="2031-08-05")),   # earlier runs' cancelled ones stay listed "search": ids(f(q=L1)) == {L1} and {L1, L2, OLD} <= ids(f(q="qa-staff")) and ids(f(q="nobody-like-this")) == set(),
           "with": {L1, L2, OLD} <= ids(f(docs="with")) and all(r["attachments"] for r in f(docs="with")["rows"]),
           "asked": {L1, L2, OLD} <= ids(f(docs="return_ticket")) and all(r["return_ticket"]["asked"] for r in f(docs="return_ticket")["rows"]),
           "missing": all(r["status"] == "pending" and r["document"]["missing"] for r in f(docs="missing")["rows"]) and not ({L1, L2, OLD} & ids(f(docs="missing"))),
           "none": all(not r["attachments"] for r in f(docs="none")["rows"]) and not ({L1, L2, OLD} & ids(f(docs="none")))}
    ok("filters: status, leave type, leave dates, name / ID / leave ID search, 'with documents', 'return ticket asked', 'pending — document missing', 'no documents'", all(chk.values()), chk)
    bad = [get(REPORT, Ad, params=p).status_code for p in ({"date_from": "04/08/2031"}, {"docs": "everything"}, {"status": "open"}, {"leave_type": "maternity"})]
    ok("a wrong filter value is refused (400)", bad == [400, 400, 400, 400], bad)
    x = get(REPORT + "/export.xlsx", Ad, params={"date_from": "2031-08-01", "date_to": "2031-08-31"})
    rows = list(load_workbook(io.BytesIO(x.content)).active.iter_rows(values_only=True))
    n = f(date_from="2031-08-01", date_to="2031-08-31")["total"]
    row = next(r for r in rows if r[0] == L1)
    ok("the list as Excel: one line per request of the filtered list, with dates as DD/MM/YYYY, the file names and the return ticket",
       x.status_code == 200 and "spreadsheetml" in x.headers["content-type"] and ".xlsx" in x.headers["content-disposition"] and len(rows) == n + 1 and rows[0][:3] == ("Leave ID", "Emp ID", "Name")
       and row[6] == "04/08/2031" and row[9] == "Pending" and row[13] == 2 and "Return ticket: return-ticket.pdf" in row[14] and "ticket.pdf" in row[14] and "uploaded" in row[16] and row[17] == 2, row)
    z = get(REPORT + "/export.zip", Ad, params={"date_from": "2031-08-04", "date_to": "2031-08-11"})
    zf = zipfile.ZipFile(io.BytesIO(z.content))
    names = zf.namelist()
    folder = f"QA-STAFF (TEST) (9013)/Annual leave 2031-08-04 to 2031-08-04 {L1}/"
    ok("all documents of the list in one ZIP: a folder per person and per leave, the return ticket named so, plus the Excel list; the files are the uploaded ones",
       z.status_code == 200 and z.headers["content-type"] == "application/zip" and ".zip" in z.headers["content-disposition"] and folder + "1-ticket.pdf" in names
       and folder + "2-return-ticket-return-ticket.pdf" in names and "leave-documents.xlsx" in names and zf.read(folder + "1-ticket.pdf") == PDF and len(names) == 7, names)
    z = get(REPORT + "/export.zip", Ad, params={"docs": "none"})
    log = db.download_log.find_one({"employee_id": "9001", "kind": "leave_documents", "format": "ZIP"}, sort=[("at", -1)]) or {}
    ok("a list without documents gives no ZIP (400, says why); every download is written in the Download Log (who, which list, ZIP / Excel)",
       z.status_code == 400 and "no document" in detail(z) and log.get("file") == "Leave Documents (Excel list / ZIP of documents)" and "04/08/2031 to 11/08/2031" in str(log.get("what"))
       and db.download_log.count_documents({"employee_id": "9001", "kind": "leave_documents", "format": "Excel"}) >= 1, (z.status_code, log.get("what")))

    fid = next(a["file_id"] for a in r2["attachments"] if a["kind"] == "document")
    p0 = (db.user_rbac_overrides.find_one({"employee_id": "9012"}, {"_id": 0}) or {}).get("permissions") or {}
    before = [get(f"/leave/files/{fid}", Dr).status_code, get(REPORT, Dr).status_code]
    r = tick(Ad, "9012", {**p0, "leave_documents": ["view"]})
    held = get("/users/9012/portal-access?requester_id=9012", Dr).json().get("held_actions", {}).get("leave_documents")
    seen = [get(REPORT, Dr).status_code, get(f"/leave/files/{fid}", Dr).status_code, get(REPORT + "/export.xlsx", Dr).status_code, get(REPORT + "/export.zip", Dr).status_code, ask_rt(Dr, L1).status_code]
    ok("ticked for one person in the Permission Center (View): the director opens the report and every document in it — no downloads of the list, and still cannot ask for a return ticket",
       before == [404, 403] and r.status_code == 200 and held == ["view"] and seen == [200, 200, 403, 403, 403] and get(REPORT, Dr).json()["can_export"] is False, (before, held, seen))
    tick(Ad, "9012", {**p0, "leave_documents": ["view", "export"]})
    seen = [get(REPORT + "/export.xlsx", Dr).status_code, get(REPORT + "/export.zip", Dr, params={"q": L2}).status_code]
    r = tick(Ad, "9012", p0)
    after = [get(REPORT, Dr).status_code, get(f"/leave/files/{fid}", Dr).status_code, get("/users/9012/portal-access?requester_id=9012", Dr).json().get("held_actions", {}).get("leave_documents")]
    ok("…with Export ticked too the Excel list and the ZIP download; unticked again the report and the documents are closed at once",
       seen == [200, 200] and r.status_code == 200 and after == [403, 404, []] and ((db.user_rbac_overrides.find_one({"employee_id": "9012"}) or {}).get("permissions") or {}) == p0, (seen, after))
    return p0


# ───────────────────────── 4 · swap history ─────────────────────────
def swap_fixtures(shift):
    """Five fixed QA rows (kept between runs, never listed for real people): approved, not approved, declined, withdrawn and one still open."""
    who = {"9013": "QA-STAFF (TEST)", "9011": "QA-MANAGER (TEST)", "9012": "QA-DIRECTOR (TEST)"}
    day = {"A": "2031-06-03", "B": "2031-06-04", "C": "2031-06-05", "D": "2031-06-06", "E": "2031-06-10"}
    step = lambda s, by, n: {"step": s, "by": by, "name": who[by], "at": f"2025-01-0{n}T08:00:00+00:00"}   # noqa: E731
    end = {"A": ("approved", {"approved_by": "9012", "approved_by_name": who["9012"], "approved_at": "2025-01-03T08:00:00+00:00"}, [step("accepted", "9011", 2), step("approved", "9012", 3)]),
           "B": ("rejected", {"rejected_by": "9012", "rejected_at": "2025-01-03T08:00:00+00:00", "reject_reason": "QA635 not enough staff that day"}, [step("accepted", "9011", 2), step("rejected", "9012", 3)]),
           "C": ("declined", {"declined_at": "2025-01-02T08:00:00+00:00", "decline_reason": "QA635 cannot that day"}, [step("declined", "9011", 2)]),
           "D": ("cancelled", {"cancelled_at": "2025-01-02T08:00:00+00:00"}, [step("cancelled", "9013", 2)]),
           "E": ("pending_colleague", {}, [])}
    for i, k in enumerate("ABCDE"):
        st, extra, trail = end[k]
        plan = {"my_date": {"9013": shift, "9011": "OFF"}, "their_date": {"9013": shift, "9011": "OFF"}}
        swapped = {"my_date": {"9013": "OFF", "9011": shift}, "their_date": {"9013": "OFF", "9011": shift}}
        db.duty_roster_swaps.replace_one({"swap_id": SW[k]}, {
            "swap_id": SW[k], "branch": "QA635 STORE", "requester": "9013", "requester_name": who["9013"], "colleague": "9011", "colleague_name": who["9011"], "my_date": day[k], "their_date": day[k],
            "roster_ids": ["DR-QA635"], "before": plan, "after": swapped, "reason": "QA635 family visit", "status": st, "requested_at": f"2025-01-01T0{9 - i}:00:00+00:00",
            "trail": [step("requested", "9013", 1)] + trail, "qa": "t635", **extra}, upsert=True)


async def swap_part(Ad, Mg, Dr, St):
    from routes import duty_roster as R
    me = get("/duty-roster/me?employee_id=9011", Mg).json()
    shift, label = me["shifts"][0]["shift_id"], None
    swap_fixtures(shift)
    hist = lambda h, eid, **kw: get("/duty-roster/swaps", h, params={"employee_id": eid, "status": "history", **kw})   # noqa: E731
    d = hist(St, "9013").json()["swaps"]
    by = {s["swap_id"]: s for s in d}
    label = by[SW["A"]]["labels_before"]["my_date"]["9013"]
    ok("Swap history lists the person's past swaps, newest first — not the one still open",
       [s["swap_id"] for s in d] == [SW[k] for k in "ABCD"] and all(s["role"] == "requester" and not any(s["can"].values()) for s in d), [s["swap_id"] for s in d])
    dec = {k: by[SW[k]]["decision"] for k in "ABCD"}
    ok("…each with who decided it and when: approved by the store manager / director, not approved (with the reason), declined by the colleague (reason), withdrawn by the requester",
       dec["A"] == {"step": "approved", "by": "9012", "by_name": "QA-DIRECTOR (TEST)", "at": "2025-01-03T08:00:00+00:00", "reason": ""}
       and dec["B"] == {"step": "rejected", "by": "9012", "by_name": "QA-DIRECTOR (TEST)", "at": "2025-01-03T08:00:00+00:00", "reason": "QA635 not enough staff that day"}
       and dec["C"] == {"step": "declined", "by": "9011", "by_name": "QA-MANAGER (TEST)", "at": "2025-01-02T08:00:00+00:00", "reason": "QA635 cannot that day"}
       and dec["D"] == {"step": "cancelled", "by": "9013", "by_name": "QA-STAFF (TEST)", "at": "2025-01-02T08:00:00+00:00", "reason": ""}, dec)
    ok("…and what changed: the duty the person had and the one taken", by[SW["A"]]["labels"]["my_date"]["9013"] == "Weekly off" and label not in ("—", "OFF", "Weekly off", None), (label, by[SW["A"]]["labels"]))
    open_ = get("/duty-roster/swaps", St, params={"employee_id": "9013", "status": "pending"}).json()["swaps"]
    ok("the open swap stays in the list above (waiting for the colleague, can be withdrawn) and has no decision yet",
       [s["swap_id"] for s in open_] == [SW["E"]] and open_[0]["decision"] is None and open_[0]["can"]["cancel"] is True)
    theirs = hist(Mg, "9011").json()["swaps"]
    other = [hist(Dr, "9012").json()["swaps"], hist(St, "9011").status_code, requests.get(f"{API}/duty-roster/swaps?employee_id=9013&status=history", timeout=60).status_code]
    ok("the colleague sees the same swaps in their own history; a person who took no part sees none; nobody can read another person's history (403), signed out 401",
       [s["swap_id"] for s in theirs] == [SW[k] for k in "ABCD"] and all(s["role"] == "colleague" for s in theirs) and other == [[], 403, 401], other)
    p0 = (db.user_rbac_overrides.find_one({"employee_id": "9013"}, {"_id": 0}) or {}).get("permissions") or {}
    tick(Ad, "9013", {**p0, "my_duty": []})
    r = hist(St, "9013")
    tick(Ad, "9013", p0)
    ok("My Duty unticked for the person: the history is closed too (403 'switched off'); ticked again it is back",
       r.status_code == 403 and "My Duty is switched off for you" in detail(r) and len(hist(St, "9013").json()["swaps"]) == 4, (r.status_code, detail(r)))
    real = await R.list_swaps(employee_id="017", scope="manage", status=None, branch=None, limit=200)
    mine_ = await R.list_swaps(employee_id="9001", scope="manage", status="history", branch=None, limit=200)
    ok("QA test swaps are never listed for a real store manager; a QA administrator sees them",
       not [s for s in real["swaps"] if s["swap_id"].startswith("DRS-QA635")] and {SW[k] for k in "ABCD"} <= {s["swap_id"] for s in mine_["swaps"]})
    return p0


# ───────────────────────── 5 · screens ─────────────────────────
async def staff_screens(b, errs, Ad, St, L5):
    ctx, pg = await u.app(b, "9013", errs)
    await pg.goto(BASE + "/attendance/my-roster", wait_until="domcontentloaded")
    await pg.locator(T("swap-history-toggle")).first.wait_for(state="visible", timeout=120000)
    ok("app · My Duty has a 'Swap history' line with the number of past swaps — also when no roster is published", await t4.txt(pg, "swap-history-count") == "4" and await t4.n_of(pg, T("no-roster")) == 1
       and not await t4.n_of(pg, "[data-testid^='swap-history-row-']"))
    await pg.locator(T("swap-history-toggle")).first.click()
    await pg.locator(T(f"swap-history-row-{SW['A']}")).first.wait_for(state="visible", timeout=30000)
    said = {k: await t4.txt(pg, f"swap-history-decision-{SW[k]}") for k in "ABCD"}
    row = await t4.txt(pg, f"swap-history-row-{SW['A']}")
    ok("…opened: 'Approved by QA-DIRECTOR · 03/01/2025', 'Not approved by … — reason', 'Declined by QA-MANAGER … — reason', 'Withdrawn by you'; the row says what was taken",
       said["A"] == "Approved by QA-DIRECTOR (TEST) · 03/01/2025" and said["B"] == "Not approved by QA-DIRECTOR (TEST) · 03/01/2025 — QA635 not enough staff that day"
       and said["C"] == "Declined by QA-MANAGER (TEST) · 02/01/2025 — QA635 cannot that day" and said["D"] == "Withdrawn by you · 02/01/2025"
       and "You ↔ QA-MANAGER (TEST) · Tue 03/06" in row and "You took Weekly off (was " in row and not await t4.n_of(pg, T(f"swap-history-row-{SW['E']}")), (said, row))
    await pg.screenshot(path=SS + "swap_history.jpg", quality=40, type="jpeg")

    async def duty(route):
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(t4.fake_duty(True)))
    await ctx.route("**/api/duty-roster/my-duty**", duty)
    await pg.reload(wait_until="domcontentloaded")
    await pg.locator(T(f"swap-row-{SW['E']}")).first.wait_for(state="visible", timeout=120000)
    ok("…with a published roster the open swap is in 'Shift swaps' (can be withdrawn) and the decided ones are only in the history",
       await t4.n_of(pg, "[data-testid^='swap-row-']") == 1 and await pg.locator(T(f"swap-cancel-{SW['E']}")).first.is_visible() and await t4.txt(pg, "swap-history-count") == "4")
    await ctx.unroute("**/api/duty-roster/my-duty**")

    await pg.goto(BASE + "/attendance/my-leaves", wait_until="domcontentloaded")
    await pg.locator(T(f"leave-rt-{L5}-asked")).first.wait_for(state="visible", timeout=120000)
    asked = await t4.txt(pg, f"leave-rt-{L5}-asked")
    ok("My Leaves · the request HR asked a return ticket for says who asked, that it is not mandatory, 'Not uploaded yet', and has the upload button",
       "Return ticket asked by QA-ADMIN (TEST) on " in asked and "It is not mandatory — the leave can be approved without it." in asked
       and await t4.txt(pg, f"leave-rt-{L5}-state") == "Not uploaded yet" and await pg.locator(T(f"leave-rt-{L5}-upload")).first.is_visible(), asked)
    await pg.locator(T(f"leave-rt-{L5}-asked")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "my_leaves_rt.jpg", quality=40, type="jpeg")
    async with pg.expect_file_chooser(timeout=60000) as fc:
        await pg.locator(T(f"leave-rt-{L5}-upload")).first.click()
    await (await fc.value).set_files({"name": "return.png", "mimeType": "image/png", "buffer": PNG})
    await pg.locator("text=Uploaded >> visible=true").first.wait_for(state="visible", timeout=120000)
    for _ in range(40):
        if await t4.txt(pg, f"leave-rt-{L5}-state") == "Uploaded":
            break
        await pg.wait_for_timeout(500)
    f = db.leave_files.find_one({"leave_id": L5, "kind": "return_ticket", "removed_at": None}) or {}
    ok("…uploaded from there: 'Uploaded', the upload button is gone, the file is listed as 'Return ticket'",
       await t4.txt(pg, f"leave-rt-{L5}-state") == "Uploaded" and not await t4.n_of(pg, T(f"leave-rt-{L5}-upload")) and f.get("name") == "return.png"
       and "Return ticket · " in await t4.txt(pg, f"leave-docs-{L5}-file-{f.get('file_id')}"), f.get("name"))
    await ctx.close()


async def hr_app_screens(b, errs, L6):
    ctx, pg = await u.app(b, "9001", errs)
    await pg.goto(f"{BASE}/attendance/approve/{L6}", wait_until="domcontentloaded")
    await pg.locator(T("approve-rt-ask-once")).first.wait_for(state="visible", timeout=120000)
    card = await t4.txt(pg, "return-ticket-card")
    ok("app · HR opening a waiting request sees 'Return ticket' with two buttons — 'Ask + remind daily' and 'Ask once' — and that it does not hold up the approval",
       await pg.locator(T("approve-rt-ask-remind")).first.is_visible() and "not mandatory and does not hold up the approval" in card and "Ask + remind daily" in card and "Ask once" in card, card)
    await pg.screenshot(path=SS + "hr_ask.jpg", quality=40, type="jpeg")
    await pg.locator(T("approve-rt-ask-once")).first.click()
    await pg.locator(T("approve-rt-asked")).first.wait_for(state="visible", timeout=120000)
    rt = (db.leave_requests.find_one({"leave_id": L6}) or {}).get("return_ticket") or {}
    ok("…'Ask once' asks: the card now says asked by HR and 'Not uploaded yet', the buttons are gone, Approve stays on",
       rt.get("asked_by") == "9001" and rt.get("remind") is False and await t4.txt(pg, "approve-rt-state") == "Not uploaded yet" and not await t4.n_of(pg, T("approve-rt-ask-once"))
       and await pg.locator(T("approve-btn")).first.get_attribute("aria-disabled") != "true", rt)
    await ctx.close()
    ctx, pg = await u.app(b, "9011", errs)
    await pg.goto(f"{BASE}/attendance/approve/{L6}", wait_until="domcontentloaded")
    await pg.locator(T("approve-rt-asked")).first.wait_for(state="visible", timeout=120000)
    ok("…the approving manager sees that HR asked (no ask buttons, no upload button) and can approve", not await t4.n_of(pg, T("approve-rt-upload")) and not await t4.n_of(pg, T("approve-rt-ask-once"))
       and await pg.locator(T("approve-btn")).first.get_attribute("aria-disabled") != "true")
    await ctx.close()


async def portal_screens(b, errs, Ad, L1, L7, p12):
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_selector(T("nav-leave-documents"), state="attached", timeout=120000)   # the menu is painted again once the person's rights are read
    ok("portal · the menu has 'Leave Documents' (Attendance Settings)", await t4.n_of(pg, T("nav-leave-documents")) == 1 and await t4.n_of(pg, T("nav-group-attendance-settings")) == 1)
    await u.go(pg, "leave-documents", T("ld-table"))
    emp = await pg.evaluate("() => [...document.querySelectorAll(\"[data-testid^='ld-row-']\")].map(r => r.children[0].innerText)")
    ok("…the page lists the leave requests with their documents (a QA account: QA requests only) and the totals on top",
       len(emp) >= 5 and all("QA-STAFF (TEST)" in e or "QA-MANAGER (TEST)" in e for e in emp) and "leave requests" in await t4.txt(pg, "ld-summary")
       and await pg.locator(T("ld-excel")).first.is_visible() and await pg.locator(T("ld-zip")).first.is_visible(), emp[:3])
    L2 = db.leave_requests.find_one({"employee_id": "9013", "status": "approved", "start_date": "2031-08-11"})["leave_id"]
    await pg.select_option(T("ld-status"), "pending")
    await pg.wait_for_selector(T(f"ld-row-{L2}"), state="detached", timeout=60000)   # the approved one leaves the list
    await pg.wait_for_selector(T(f"ld-ask-remind-{L7}"), timeout=60000)
    row = await t4.txt(pg, f"ld-row-{L1}")
    f1 = db.leave_files.find_one({"leave_id": L1, "kind": {"$ne": "return_ticket"}, "removed_at": None})
    ok("…filtered to Pending: a row shows the files with Open and Download, the return ticket ('Asked … Uploaded · reminded daily · not mandatory') and the reminders sent",
       "ticket.pdf" in row and "Return ticket · return-ticket.pdf" in row and "Uploaded" in row and "reminded daily" in row and "not mandatory" in row and "2 sent" in row
       and await pg.locator(T(f"ld-open-{f1['file_id']}")).first.is_visible() and await pg.locator(T(f"ld-download-{f1['file_id']}")).first.is_visible()
       and not await t4.n_of(pg, T(f"ld-row-{L2}")), row)
    await pg.screenshot(path=SS + "portal_report.jpg", quality=40, type="jpeg")
    async with ctx.expect_page(timeout=60000) as pop:
        await pg.click(T(f"ld-open-{f1['file_id']}"))
    tab = await pop.value
    url = tab.url
    await tab.close()
    async with pg.expect_download(timeout=120000) as dl:
        await pg.click(T(f"ld-download-{f1['file_id']}"))
    one = (await dl.value).suggested_filename
    ok("…Open shows the document in a new tab, Download saves it under its own name", url.startswith("blob:") and one == "ticket.pdf", (url[:30], one))
    await pg.click(T(f"ld-ask-remind-{L7}"))
    await pg.wait_for_selector(T(f"ld-rt-{L7}"), timeout=60000)
    rt = (db.leave_requests.find_one({"leave_id": L7}) or {}).get("return_ticket") or {}
    ok("…'Ask + remind daily' on a waiting request asks the employee: the row says asked by HR, 'Not uploaded yet · reminded daily'; the message under the filters confirms it",
       rt.get("asked_by") == "9001" and rt.get("remind") is True and "Not uploaded yet" in await t4.txt(pg, f"ld-rt-{L7}") and "reminded daily" in await t4.txt(pg, f"ld-rt-{L7}")
       and "will be reminded every day" in await t4.txt(pg, "ld-msg") and not await t4.n_of(pg, T(f"ld-ask-once-{L7}")), rt)
    async with pg.expect_download(timeout=120000) as dl:
        await pg.click(T("ld-excel"))
    xl = (await dl.value).suggested_filename
    async with pg.expect_download(timeout=180000) as dl:
        await pg.click(T("ld-zip"))
    zp = await dl.value
    names = zipfile.ZipFile(await zp.path()).namelist()
    ok("…'Excel list' and 'All documents (ZIP)' download the filtered list (the ZIP holds the pending requests' files and the Excel list)",
       xl.startswith("leave-documents-") and xl.endswith(".xlsx") and zp.suggested_filename.endswith(".zip") and "leave-documents.xlsx" in names and any(n.endswith("1-ticket.pdf") for n in names)
       and "Downloaded leave-documents-" in await t4.txt(pg, "ld-msg"), (xl, zp.suggested_filename, len(names)))
    await pg.select_option(T("ld-docs"), "missing")
    await pg.wait_for_selector(T("ld-empty"), timeout=60000)
    ok("…'Pending — document missing' with nothing missing says 'No leave request matches these filters'", "No leave request matches" in await t4.txt(pg, "ld-empty"))
    await u.go(pg, "permission-center", T("perm-matrix"))
    await pg.locator(T("row-leave_documents")).first.scroll_into_view_if_needed()
    row = await pg.inner_text(T("row-leave_documents"))
    ok("portal · the Permission Center lists 'Leave Documents Report' (only read here)", "Leave Documents Report" in row, row[:80])
    await pg.screenshot(path=SS + "portal_perms.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await u.portal(b, "9012", errs)
    await pg.wait_for_timeout(3500)
    no_nav = await t4.n_of(pg, T("nav-leave-documents"))
    seen0 = await pg.evaluate("() => canSeeModule('leave-documents')")
    tick(Ad, "9012", {**p12, "leave_documents": ["view"]})
    await pg.reload(wait_until="domcontentloaded")
    await pg.wait_for_function(u.SHOWN, timeout=120000)
    await pg.wait_for_selector(T("nav-leave-documents"), state="attached", timeout=120000)
    await u.go(pg, "leave-documents", T("ld-table"))
    ok("portal · a director does not have the page; ticked in the Permission Center (View only) it is in the menu and opens — without the Excel / ZIP buttons and without 'Ask'",
       no_nav == 0 and seen0 is False and not await t4.n_of(pg, T("ld-excel")) and not await t4.n_of(pg, T("ld-zip")) and not await t4.n_of(pg, "[data-testid^='ld-ask-']")
       and await t4.n_of(pg, "[data-testid^='ld-open-']") >= 1)
    tick(Ad, "9012", p12)
    await pg.evaluate("navigate('leave-documents')")
    await pg.wait_for_selector(T("ld-denied"), timeout=60000)
    ok("…unticked again the page answers that it is for HR, Super Admin and the people ticked in the Permission Center", "ticked for it in the Permission Center" in await t4.txt(pg, "ld-denied"))
    await ctx.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    errs = []
    mgr0 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "manager_id": 1}).get("manager_id")
    rbac0 = {e: db.user_rbac_overrides.find_one({"employee_id": e}) for e in QA}
    real = lambda: (db.leave_requests.count_documents({"employee_id": {"$nin": QA}}), db.leave_files.count_documents({"employee_id": {"$nin": QA}}),   # noqa: E731
                    db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "$or": [{"doc_reminder": {"$exists": True}}, {"return_ticket": {"$exists": True}}]}),
                    db.duty_roster_swaps.count_documents({"qa": {"$ne": "t635"}}), db.user_rbac_overrides.count_documents({"employee_id": {"$nin": QA}, "updated_at": {"$gte": START.isoformat()}}),
                    json.dumps([list(db[c].find({}, {"_id": 0}).sort("role", 1)) for c in ("rbac_permissions", "module_permissions")], default=str, sort_keys=True),
                    json.dumps(list(db.users.find({"is_test_account": {"$ne": True}, "portal_access": {"$exists": True}}, {"_id": 0, "employee_id": 1, "portal_access": 1}).sort("employee_id", 1)), default=str))
    real0 = real()
    await t4.clean()
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
    try:
        Ad, Mg, Dr, St = t4.login("9001"), t4.login("9011"), t4.login("9012"), t4.login("9013")
        L1, L2, L4 = await return_ticket_part(Ad, Mg, Dr, St)
        await reminder_part(Ad, Mg, St, L1, L2, L4)
        p12 = report_part(Ad, Mg, Dr, St, L1, L2)
        await swap_part(Ad, Mg, Dr, St)
        L5, L6, L7 = send(St, "unpaid", "2031-09-01"), send(St, "unpaid", "2031-09-03"), send(St, "annual", "2031-09-08", TICKET)
        assert ask_rt(Ad, L5, True).status_code == 200
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await staff_screens(b, errs, Ad, St, L5)
                await hr_app_screens(b, errs, L6)
                await portal_screens(b, errs, Ad, L1, L7, p12)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:500])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        ids = t4.qa_leave_ids()
        kinds = ["leave_document_reminder", "leave_return_ticket_asked", "leave_return_ticket_uploaded", "leave_document_added"]
        told = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "$or": [{"reference_id": {"$in": ids}}, {"notification_type": {"$in": kinds}}]})
        await t4.clean()
        now = datetime.now(timezone.utc).isoformat()
        db.duty_roster_swaps.update_one({"swap_id": SW["E"], "status": "pending_colleague"}, {"$set": {"status": "cancelled", "cancelled_at": now},
                                                                                              "$push": {"trail": {"step": "cancelled", "by": "9013", "name": "QA-STAFF (TEST)", "at": now}}})
        db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": mgr0}})
        for e, doc in rbac0.items():
            if doc:
                db.user_rbac_overrides.replace_one({"employee_id": e}, doc, upsert=True)
            else:   # no ticks before the run → none after it (the empty QA line stays; nothing is deleted)
                db.user_rbac_overrides.update_one({"employee_id": e}, {"$set": {"permissions": {}}})
        ok("clean-up: the QA leave requests are cancelled, the open QA swap is withdrawn, 9013's manager and the QA ticks are as before; no real person was asked, reminded, told or changed "
           "(real leave requests, swaps, ticks, role tables and portal access are exactly as they were)",
           not db.leave_requests.count_documents({"employee_id": {"$in": QA}, "status": {"$in": ["pending", "approved"]}})
           and not db.duty_roster_swaps.count_documents({"qa": "t635", "status": {"$in": ["pending_colleague", "pending_manager"]}})
           and db.users.find_one({"employee_id": "9013"})["manager_id"] == mgr0
           and {e: ((db.user_rbac_overrides.find_one({"employee_id": e}) or {}).get("permissions") or {}) for e in QA} == {e: ((d or {}).get("permissions") or {}) for e, d in rbac0.items()}
           and told == 0 and real() == real0, (told, [a == b for a, b in zip(real(), real0)]))
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
