"""pt.634 — (1) Documents on leave: sick leave needs the medical certificate, annual leave the ticket — no document, no request and
no approval (app, e-mail / WhatsApp one-tap alike); HR sets the rule per leave type. (2) My Duty for every employee, with its own
line in the Permission Center ('View' + 'Swap duty'). (3) Weekly off is locked on Saturday + Sunday only — Friday is allowed.
QA only: 9001 Super Admin, 9011 manager (HAMDAN), 9012 director, 9013 employee. The role matrix of the Permission Center is only
READ (never click a role cell — it switches a whole role on / off; the suite checks at the end that no role changed). 9013's manager is set to 9011 for the run and put
back; leave requests are in 2031 and end cancelled (their 'on leave' days are marked cancelled, the sick notes withdrawn the way a
rejected leave withdraws them); the QA roster (June 2031, draft, 9011's own row only) and 9011's weekly off are removed through the
app's own remove actions (a copy stays in the roster trash); the QA ticks and the document rule end as they were.
THE SUITE DELETES NOTHING ITSELF and writes to no real person, leave, roster or tick.
Run:  nohup python3 /app/tests/t634_leave_docs_my_duty_friday.py > /tmp/t634.log 2>&1 &   (~5 min; alone)."""
import asyncio
import base64
import json
import sys
from datetime import date, datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/634_", u.ok
API = BASE + "/api"
login = t5.login
QA = ["9001", "9011", "9012", "9013"]
START = datetime.now(timezone.utc).replace(tzinfo=None)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
OLD, UIOLD = "LV-QA634-OLD", "LV-QA634-UIOLD"
SICK = {"need": "send", "label": "Medical certificate"}
MON = date(2031, 6, 2)                                  # a Monday
WEEK = [(MON + timedelta(days=i)).isoformat() for i in range(7)]
FRI, SAT, SUN = WEEK[4], WEEK[5], WEEK[6]
ROLES = ["employee", "manager", "hod", "director", "hr", "coo", "md", "chairman", "cluster_director", "zonal_director"]


def get(path, h, **kw):
    return requests.get(API + path, headers=h, timeout=120, **kw)


def post(path, h, body=None):
    return requests.post(API + path, headers=h, json=body or {}, timeout=120)


def put(path, h, body):
    return requests.put(API + path, headers=h, json=body, timeout=120)


def up(h, name="certificate.png", data=PNG, ctype="image/png", leave_id=None):
    return requests.post(API + "/leave/files" + (f"?leave_id={leave_id}" if leave_id else ""), headers=h, files={"file": (name, data, ctype)}, timeout=180)


def ask(h, eid, lt, a, b=None, ids=None, reason="QA634 test request"):
    return post("/leave/request", h, {"employee_id": eid, "leave_type": lt, "start_date": a, "end_date": b or a, "reason": reason, "attachment_ids": ids})


def act(h, lid, action, reason=None):
    return post(f"/leave/{lid}/action", h, {"action": action, "reason": reason})


def tick(Ad, eid, perms):
    """What the Permission Center saves for one person."""
    return requests.put(f"{API}/user-rbac/{eid}?updated_by=9001", headers=Ad, json={"permissions": perms}, timeout=120)


def rules(h):
    return {x["leave_type"]: x["need"] for x in get("/leave/document-rules", h).json()["rules"]}


def mine(h, lid, eid="9013"):
    return next((x for x in get(f"/leave/my-requests/{eid}", h).json().get("requests", []) if x["leave_id"] == lid), None)


def waiting(h, lid, eid="9011"):
    return next((x for x in get(f"/leave/pending-approvals/{eid}", h).json().get("requests", []) if x["leave_id"] == lid), None)


def detail(r):
    try:
        d = r.json().get("detail")
    except Exception:  # noqa: BLE001
        return r.text[:200]
    return d if isinstance(d, str) else json.dumps(d)


def leave_doc(lid, day, lt="sick"):
    now = datetime.now(timezone.utc)
    return {"leave_id": lid, "employee_id": "9013", "employee_name": "QA-STAFF (TEST)", "branch_id": "AL QUOZ", "department": "RETAIL SALES", "leave_type": lt, "start_date": day, "end_date": day,
            "days_count": 1, "reason": "QA634 — a request sent before the document rule", "contact_number": None, "status": "pending", "approver_id": "9011", "approved_by": None, "approved_at": None,
            "rejection_reason": None, "created_at": now, "updated_at": now, "qa": "t634"}


def qa_leave_ids():
    return [x["leave_id"] for x in db.leave_requests.find({"employee_id": {"$in": QA}, "start_date": {"$gte": "2031-01-01"}}, {"leave_id": 1})]


async def clean():
    """The QA accounts' 2031 leave requests end cancelled, their 'on leave' days marked cancelled, their sick notes withdrawn (the app's
    own path for a rejected leave); QA files are taken off (soft); the QA roster goes to the roster trash through the app's remove."""
    from routes import duty_roster as R
    from routes import duty_roster_cover as C
    now = datetime.now(timezone.utc)
    ids = qa_leave_ids()
    db.leave_requests.update_many({"leave_id": {"$in": ids}}, {"$set": {"status": "cancelled", "updated_at": now, "qa": "t634"}})
    db.attendance.update_many({"employee_id": {"$in": QA}, "leave_id": {"$in": ids}, "date": {"$gte": "2031-01-01"}},
                              {"$set": {"status": "leave_cancelled", "updated_at": now, "qa": "t634"}, "$unset": {"leave_id": "", "leave_type": ""}})
    for lid in ids:
        await C.cancel_for_leave(lid)
    db.leave_files.update_many({"by": {"$in": QA}, "employee_id": {"$in": QA}, "removed_at": None}, {"$set": {"removed_at": now.isoformat(), "removed_by": "t634"}})
    db.leave_files.update_many({"by": {"$in": QA}, "leave_id": None}, {"$set": {"leave_id": "qa634-dropped"}})
    for r in db.duty_rosters.find({"branch": "HAMDAN", "date_from": WEEK[0], "created_by": "9011", "status": "draft"}, {"roster_id": 1}):
        await R.delete_roster(r["roster_id"], employee_id="9011", reason="QA634 — test roster")


# ───────────────────────── 1 · the rule ─────────────────────────
def rules_part(Ad, Mg, St):
    r = get("/leave/document-rules", St).json()
    by = {x["leave_type"]: x for x in r["rules"]}
    ok("the rule to start with: sick leave needs the medical certificate and annual leave the ticket BEFORE the request is sent; emergency and unpaid leave need none",
       {k: v["need"] for k, v in by.items()} == {"annual": "send", "sick": "send", "emergency": "none", "unpaid": "none"} and by["sick"]["label"] == "Medical certificate"
       and by["annual"]["label"] == "Ticket or travel document" and [c["key"] for c in r["choices"]] == ["send", "approve", "none"] and r["max_files"] == 5 and r["max_mb"] == 10, r)
    ok("only HR / Super Admin may change it: an employee and a store manager see it read-only and get 403 on saving; a wrong value is refused (400) and nothing changes",
       r["can_edit"] is False and get("/leave/document-rules", Mg).json()["can_edit"] is False and get("/leave/document-rules", Ad).json()["can_edit"] is True
       and [put("/leave/document-rules", h, {"rules": {"sick": "none"}}).status_code for h in (St, Mg)] == [403, 403]
       and [put("/leave/document-rules", Ad, {"rules": b}).status_code for b in ({"sick": "whenever"}, {"maternity": "send"}, {})] == [400, 400, 400]
       and rules(Ad) == {"annual": "send", "sick": "send", "emergency": "none", "unpaid": "none"})
    ok("signed out: the rule, an upload and a file all answer 401", requests.get(API + "/leave/document-rules", timeout=60).status_code == 401
       and requests.post(API + "/leave/files", files={"file": ("a.png", PNG, "image/png")}, timeout=60).status_code == 401 and requests.get(API + "/leave/files/LF-NOPE", timeout=60).status_code == 401)


# ───────────────────────── 2 · send, see, approve ─────────────────────────
def docs_part(Ad, Mg, Dr, St):
    n0 = db.leave_requests.count_documents({"employee_id": "9013"})
    r1, r2 = ask(St, "9013", "sick", "2031-03-03", "2031-03-04"), ask(St, "9013", "annual", "2031-05-05", "2031-05-06")
    ok("sick leave without a medical certificate is refused (400, says why) and annual leave without a ticket too — no request is made",
       r1.status_code == 400 and "needs the medical certificate" in detail(r1) and r2.status_code == 400 and "needs the ticket or travel document" in detail(r2)
       and db.leave_requests.count_documents({"employee_id": "9013"}) == n0, (r1.status_code, detail(r1), r2.status_code, detail(r2)))
    bad = [up(St, "notes.exe", b"MZ", "application/octet-stream"), up(St, "empty.png", b"", "image/png"), up(St, "big.jpg", b"\xff\xd8" + b"0" * (10 * 1024 * 1024 + 10), "image/jpeg")]
    ok("only a photo or a PDF up to 10 MB is taken: a program file 400, an empty file 400, an 11 MB photo 413", [x.status_code for x in bad] == [400, 400, 413], [(x.status_code, detail(x)[:80]) for x in bad])
    f1 = up(St).json()
    row = db.leave_files.find_one({"file_id": f1.get("file_id")}) or {}
    ok("the photo picked on the form is uploaded and waits for the request (no leave yet), kept under the person's own folder",
       str(f1.get("file_id", "")).startswith("LF-") and f1.get("leave_id") is None and f1["name"] == "certificate.png" and f1["content_type"] == "image/png" and f1["size"] == len(PNG)
       and row.get("by") == "9013" and "/leave-documents/9013/" in row.get("path", "") and "path" not in f1, f1)
    fid = f1["file_id"]
    seen = {k: get(f"/leave/files/{fid}", h) for k, h in (("9013", St), ("9011", Mg), ("9012", Dr), ("9001", Ad))}
    ok("before it is on a request only the person (and HR / Super Admin) can open it — a manager and a director get 404",
       seen["9013"].status_code == 200 and seen["9013"].content == PNG and seen["9013"].headers["content-type"].startswith("image/png")
       and seen["9011"].status_code == 404 and seen["9012"].status_code == 404 and seen["9001"].status_code == 200, {k: v.status_code for k, v in seen.items()})
    r = ask(Mg, "9011", "sick", "2031-03-03", ids=[fid])
    ok("someone else's file does not count: the manager cannot send his own sick leave with the employee's certificate (400)",
       r.status_code == 400 and db.leave_files.find_one({"file_id": fid})["leave_id"] is None and not db.leave_requests.find_one({"employee_id": "9011", "start_date": "2031-03-03"}), (r.status_code, detail(r)))
    r = ask(St, "9013", "sick", "2031-03-03", "2031-03-04", [fid], "QA634 fever")
    d = r.json()
    lid = d.get("leave_id")
    note = db.duty_sick_notes.find_one({"leave_id": lid}) or {}
    ok("with the certificate the sick leave is sent: 1 file on it, nothing missing, waiting for the approver",
       r.status_code == 200 and d["status"] == "pending" and d["approver_id"] == "9011" and d["document"] == {**SICK, "count": 1, "missing": False}
       and [a["file_id"] for a in d["attachments"]] == [fid] and db.leave_files.find_one({"file_id": fid})["leave_id"] == lid, d)
    ok("…and that certificate is the sick note of My Duty: the 48-hour sick-note request is already answered (nobody is asked again)",
       note.get("status") == "uploaded" and (note.get("file") or {}).get("path") == row["path"] and db.duty_sick_notes.count_documents({"leave_id": lid}) == 1, {k: note.get(k) for k in ("status", "file")})
    r = ask(St, "9013", "sick", "2031-03-06", ids=[fid])
    ok("a file that is already on a request cannot be used for a second one (400)", r.status_code == 400 and "needs the medical certificate" in detail(r), (r.status_code, detail(r)))
    m, w = mine(St, lid), waiting(Mg, lid)
    ok("My Leaves shows the file to the person (can add more); the approver's list shows it too (cannot add)",
       bool(m) and bool(w) and [a["file_id"] for a in m["attachments"]] == [fid] and m["document"]["missing"] is False and m["can_upload"] is True
       and [a["name"] for a in w["attachments"]] == ["certificate.png"] and w["can_upload"] is False and "path" not in w["attachments"][0], (m, w))
    tk = post("/auth/download-token", Mg, {"path_prefix": "/api/"}).json().get("download_token", "")
    seen = {"9011": get(f"/leave/files/{fid}", Mg).status_code, "9012": get(f"/leave/files/{fid}", Dr).status_code,
            "link": requests.get(f"{API}/leave/files/{fid}?_tk={tk}", timeout=60).status_code if tk else "no token"}
    ok("now the approver of that leave can open the certificate (also through the app's download link); a director who is not the approver still cannot",
       seen == {"9011": 200, "9012": 404, "link": 200}, seen)
    other = [get("/leave/my-requests/9013", Dr).status_code, get("/leave/my-requests/9011", St).status_code, get("/leave/my-requests/9013", Mg).status_code, get("/leave/my-requests/9013", Ad).status_code]
    ok("leave lists (they carry the documents now) open only for the person, their manager and HR / Super Admin — anyone else gets 403", other == [403, 403, 200, 200], other)
    r1, r2 = post(f"/leave/files/{fid}/remove", Mg), up(Mg, "extra.png", leave_id=lid)
    f2 = up(St, "ticket.pdf", PDF, "application/pdf", leave_id=lid)
    r3 = post(f"/leave/files/{f2.json().get('file_id')}/remove", St)
    ok("the approver can neither remove a file (403) nor add one (404); the person adds a PDF while it is pending and can take it off again",
       r1.status_code == 403 and r2.status_code == 404 and f2.status_code == 200 and f2.json()["leave_id"] == lid and r3.status_code == 200
       and [a["file_id"] for a in mine(St, lid)["attachments"]] == [fid], (r1.status_code, r2.status_code, f2.status_code, r3.status_code))
    r0, r = act(St, lid, "approve"), act(Mg, lid, "approve")
    att = sorted(x["date"] for x in db.attendance.find({"employee_id": "9013", "leave_id": lid}))
    ok("the approver approves it (the person cannot approve their own): leave approved, both days marked on leave",
       r0.status_code == 403 and r.status_code == 200 and r.json()["status"] == "approved" and att == ["2031-03-03", "2031-03-04"], (r0.status_code, r.status_code, detail(r), att))
    r = post(f"/leave/files/{fid}/remove", St)
    ok("the documents of a decided request are kept: removing answers 400 and the file still opens", r.status_code == 400 and "kept" in detail(r) and get(f"/leave/files/{fid}", St).status_code == 200
       and db.duty_sick_notes.count_documents({"leave_id": lid, "status": {"$ne": "cancelled"}}) == 1, (r.status_code, detail(r)))
    return lid


# ───────────────────────── 3 · a request that has no document ─────────────────────────
async def legacy_part(Ad, Mg, St):
    from fastapi import HTTPException
    from routes import approval_adapters as AA
    db.leave_requests.replace_one({"leave_id": OLD}, leave_doc(OLD, "2031-03-10"), upsert=True)
    w = waiting(Mg, OLD)
    ok("a sick leave that was sent before the rule (no certificate) shows 'missing' to the approver", bool(w) and w["document"] == {**SICK, "count": 0, "missing": True} and w["attachments"] == [], w)
    r = act(Mg, OLD, "approve")
    ok("…and cannot be approved in the app (400, names the certificate and where to upload it); it stays pending",
       r.status_code == 400 and "No medical certificate is attached" in detail(r) and "My Leaves" in detail(r) and "You can still reject it" in detail(r)
       and db.leave_requests.find_one({"leave_id": OLD})["status"] == "pending", (r.status_code, detail(r)))
    lv = await AA._l_load(OLD, "")
    try:
        await AA._l_ok(lv, "", "9011")
        err = None
    except HTTPException as e:
        err = e
    s = await AA._l_sum(lv, "")
    ok("…nor from the e-mail / WhatsApp one-tap Approve (same answer); the one-tap page says the certificate is NOT uploaded",
       bool(err) and err.status_code == 400 and "No medical certificate is attached" in str(err.detail) and ("Medical certificate", "NOT uploaded yet — cannot be approved") in s["rows"]
       and db.leave_requests.find_one({"leave_id": OLD})["status"] == "pending" and s["test"] is True, (err, s["rows"]))
    q = {"recipient_employee_id": "9011", "notification_type": "leave_document_added", "reference_id": OLD, "created_at": {"$gte": START}}
    n0 = db.notifications.count_documents(q)
    r1 = up(St, "certificate.jpg", b"\xff\xd8\xff\xe0QA634", "image/jpeg", leave_id=OLD)
    n1 = db.notifications.count_documents(q)
    r2 = up(St, "page2.jpg", b"\xff\xd8\xff\xe0QA634-2", "image/jpeg", leave_id=OLD)
    bell = db.notifications.find_one(q) or {}
    s = await AA._l_sum(await AA._l_load(OLD, ""), "")
    ok("the person uploads it from My Leaves: the approver gets ONE app note ('Medical certificate uploaded … you can decide it'), not one per page; the one-tap page now says 2 files attached",
       r1.status_code == 200 and r2.status_code == 200 and (n0, n1, db.notifications.count_documents(q)) == (0, 1, 1) and "Medical certificate uploaded" in str(bell.get("title"))
       and ("Medical certificate", "2 files attached — open the app to view") in s["rows"], (r1.status_code, r2.status_code, n0, n1, bell.get("title"), s["rows"]))
    r = act(Mg, OLD, "approve")
    note = db.duty_sick_notes.find_one({"leave_id": OLD, "status": {"$ne": "cancelled"}}) or {}
    ok("now it is approved — and its sick note counts as handed in (the certificate), nobody is asked for a second one",
       r.status_code == 200 and db.leave_requests.find_one({"leave_id": OLD})["status"] == "approved" and note.get("status") == "uploaded" and (note.get("file") or {}).get("name") == "certificate.jpg",
       (r.status_code, detail(r), note.get("status")))
    r1, r2 = up(Ad, "hr-copy.pdf", PDF, "application/pdf", leave_id=OLD), up(Mg, "mgr.pdf", PDF, "application/pdf", leave_id=OLD)
    ok("HR / Super Admin can add a document for the person, also after approval; a manager cannot (404)", r1.status_code == 200 and r1.json()["by"] == "9001" and r2.status_code == 404
       and db.leave_files.find_one({"file_id": r1.json()["file_id"]})["employee_id"] == "9013", (r1.status_code, r2.status_code))


# ───────────────────────── 4 · HR changes the rule ─────────────────────────
def rule_switch_part(Ad, Mg, St):
    r = put("/leave/document-rules", Ad, {"rules": {"emergency": "approve"}})
    saved = db.leave_settings.find_one({"_id": "documents"}) or {}
    ok("HR sets emergency leave to 'can be sent, not approved without it': saved with who and when, the other leave types stay",
       r.status_code == 200 and rules(St) == {"annual": "send", "sick": "send", "emergency": "approve", "unpaid": "none"} and saved.get("updated_by") == "9001"
       and (saved.get("history") or [{}])[-1].get("to", {}).get("emergency") == "approve", (r.status_code, r.text[:200]))
    r = ask(St, "9013", "emergency", "2031-03-17")
    d = r.json()
    le = d.get("leave_id")
    r1 = act(Mg, le, "approve")
    r2 = act(Mg, le, "reject", "QA634 — no document")
    r3 = up(St, leave_id=le)
    ok("…then it can be sent without a document (shown as missing) but not approved (400); it can still be rejected, and a rejected request takes no more files (400)",
       r.status_code == 200 and d["document"] == {"need": "approve", "label": "Supporting document", "count": 0, "missing": True} and r1.status_code == 400
       and "No supporting document is attached" in detail(r1) and r2.status_code == 200 and r2.json()["status"] == "rejected" and r3.status_code == 400 and "rejected" in detail(r3),
       (r.status_code, d.get("document"), r1.status_code, detail(r1), r2.status_code, r3.status_code))
    put("/leave/document-rules", Ad, {"rules": {"emergency": "send"}})
    r = ask(St, "9013", "emergency", "2031-03-18")
    ok("set to 'before the request can be sent', emergency leave without a document is refused like sick leave (400)", r.status_code == 400 and "needs the supporting document" in detail(r), (r.status_code, detail(r)))
    r0 = put("/leave/document-rules", Ad, {"rules": {"emergency": "none"}})
    r = ask(St, "9013", "emergency", "2031-03-18")
    ln = r.json().get("leave_id")
    ups = [up(St, f"page{i}.png", leave_id=ln).status_code for i in range(1, 7)]
    m = mine(St, ln) or {}
    ok("back to 'not needed': sent without a document, nothing missing; a request holds up to 5 files — the 6th is refused (400) and the add button goes away",
       r0.status_code == 200 and r.status_code == 200 and r.json()["document"] == {"need": "none", "label": "Supporting document", "count": 0, "missing": False}
       and ups == [200, 200, 200, 200, 200, 400] and len(m.get("attachments") or []) == 5 and m.get("can_upload") is False, (r.status_code, ups, m.get("can_upload")))
    r1 = act(Mg, ln, "reject", "QA634 — test")
    r = ask(St, "9013", "unpaid", "2031-03-19")
    r2 = act(Mg, r.json().get("leave_id"), "approve")
    ok("leave that needs no document is approved without one (unpaid leave)", r1.status_code == 200 and r.status_code == 200 and r2.status_code == 200 and r2.json()["status"] == "approved", (r.status_code, r2.status_code, detail(r2)))
    f = up(St, "ticket.pdf", PDF, "application/pdf").json()
    r = ask(St, "9013", "annual", "2031-05-05", "2031-05-06", [f["file_id"]], "QA634 home visit")
    w = waiting(Mg, r.json().get("leave_id")) or {}
    ok("annual leave with the ticket (a PDF) is sent; the approver sees 'Ticket or travel document' with the file and can open it",
       r.status_code == 200 and r.json()["document"] == {"need": "send", "label": "Ticket or travel document", "count": 1, "missing": False} and [a["name"] for a in w.get("attachments") or []] == ["ticket.pdf"]
       and get(f"/leave/files/{f['file_id']}", Mg).content == PDF, (r.status_code, w.get("document")))


# ───────────────────────── 5 · My Duty for everyone, Swap duty as a tick ─────────────────────────
async def duty_part(Ad, Mg, Dr, St):
    from helpers.module_gate import keep_my_duty_for_locked
    from helpers.module_registry import role_defaults_with_registry
    from helpers.permissions import verify_permission
    from database import db as adb
    reg = next((m for m in get("/modules-registry", Ad).json()["modules"] if m["key"] == "my_duty"), {})
    ok("the Permission Center has a 'My Duty' line (HR Management) with two ticks — View and Swap duty — on for every role",
       reg.get("label") == "My Duty" and reg.get("actions") == ["view", "swap"] and reg.get("category") == "HR Management" and reg.get("mobile_key") == "my-duty" and reg.get("default_roles") == ["all"], reg)
    by_role = {r: (await role_defaults_with_registry(r)).get("my_duty") for r in ROLES}
    ok("every role starts with both ticks", all(v == ["view", "swap"] for v in by_role.values()), by_role)
    locked = [o["employee_id"] async for o in adb.user_rbac_overrides.find({"locked": True}, {"employee_id": 1})]
    unticked = [o["employee_id"] async for o in adb.user_rbac_overrides.find({"employee_id": {"$nin": QA}, "permissions.my_duty": {"$exists": True, "$not": {"$all": ["view", "swap"]}}}, {"employee_id": 1})]
    sample = sorted({(await adb.users.find_one({"role": r, "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"employee_id": 1}) or {}).get("employee_id") for r in ROLES} - {None}) + locked
    got = await asyncio.gather(*[verify_permission(e, "my_duty", a) for e in sample for a in ("view", "swap")])
    ok(f"real staff have My Duty and may swap (only read here: one person of every role + the people locked to 'ticked only' — {len(sample)} people); nobody has it unticked; "
       "the locked people got it once, at start-up — a second run changes nothing",
       len(sample) >= 6 and all(got) and not unticked and await keep_my_duty_for_locked() == {"skipped": "done before"}
       and all(((db.user_rbac_overrides.find_one({"employee_id": e}) or {}).get("permissions") or {}).get("my_duty") == ["view", "swap"] for e in locked), (sample, got, unticked, locked))
    mods = {e: get(f"/my-modules/{e}", h).json()["modules"] for e, h in (("9011", Mg), ("9012", Dr), ("9013", St))}
    d = get("/duty-roster/my-duty?employee_id=9013&days=14", St)
    ok("the app shows My Duty to an employee, a manager and a director; the employee's My Duty opens and says swapping is on",
       all(m.get("my_duty") is True and m.get("my-duty") is True for m in mods.values()) and d.status_code == 200 and d.json()["can_swap"] is True
       and get("/duty-roster/my-duty?employee_id=9011&days=7", St).status_code == 403, (d.status_code, {e: (m.get("my_duty"), m.get("my-duty")) for e, m in mods.items()}))
    tomorrow = (datetime.now(timezone.utc) + timedelta(hours=4, days=1)).date().isoformat()
    swap = lambda h, a, b: post("/duty-roster/swaps", h, {"employee_id": a, "my_date": tomorrow, "colleague_id": b})   # noqa: E731
    r = swap(St, "9013", "9011")
    ok("with the tick a swap request passes the permission check (here it stops later: the two are not in the same store)", r.status_code == 400 and "own store" in detail(r), (r.status_code, detail(r)))
    p0 = (db.user_rbac_overrides.find_one({"employee_id": "9013"}, {"_id": 0}) or {}).get("permissions") or {}
    r = tick(Ad, "9013", {**p0, "my_duty": ["view"]})
    d, r1, r2 = get("/duty-roster/my-duty?employee_id=9013&days=14", St), swap(St, "9013", "9011"), swap(Mg, "9011", "9013")
    ok("'Swap duty' unticked for one person: My Duty still opens but says swaps are off; asking for a swap is refused (403) and nobody can pick them as a swap partner (400)",
       r.status_code == 200 and d.status_code == 200 and d.json()["can_swap"] is False and r1.status_code == 403 and "switched off" in detail(r1) and r2.status_code == 400
       and "cannot take part in duty swaps" in detail(r2) and get("/my-modules/9013", St).json()["modules"].get("my_duty") is True
       and get("/user-rbac/9013", Ad).json()["effective_permissions"]["my_duty"] == ["view"], (r.status_code, d.status_code, r1.status_code, detail(r1), r2.status_code, detail(r2)))
    r = tick(Ad, "9013", {**p0, "my_duty": []})
    d, m = get("/duty-roster/my-duty?employee_id=9013&days=14", St), get("/my-modules/9013", St).json()["modules"]
    ok("'View' unticked too: My Duty is gone from the app for that person and the screen's data answers 403 'switched off'",
       r.status_code == 200 and d.status_code == 403 and "My Duty is switched off for you" in detail(d) and m.get("my_duty") is False and m.get("my-duty") is False
       and swap(St, "9013", "9011").status_code == 403, (d.status_code, detail(d), m.get("my_duty")))
    tick(Ad, "9013", {**p0, "my_duty": ["swap"]})
    m = get("/my-modules/9013", St).json()["modules"]
    ok("'Swap duty' alone (without View) does not open My Duty", m.get("my_duty") is False and m.get("my-duty") is False and get("/duty-roster/my-duty?employee_id=9013&days=7", St).status_code == 403, m.get("my_duty"))
    r = tick(Ad, "9013", p0)
    ok("ticks put back: both on again, nothing extra kept on the person",
       r.status_code == 200 and get("/user-rbac/9013", Ad).json()["effective_permissions"]["my_duty"] == ["view", "swap"] and get("/my-modules/9013", St).json()["modules"].get("my_duty") is True
       and ((db.user_rbac_overrides.find_one({"employee_id": "9013"}) or {}).get("permissions") or {}) == p0 and get("/duty-roster/my-duty?employee_id=9013&days=7", St).json()["can_swap"] is True)
    return p0


# ───────────────────────── 6 · weekly off: Saturday + Sunday locked, Friday open ─────────────────────────
async def weekly_off_part(Mg):
    from routes import duty_roster as R
    me = get("/duty-roster/me?employee_id=9011", Mg).json()
    wo = get("/duty-roster/weekly-off?employee_id=9011&branch=HAMDAN", Mg).json()
    ok("the lock is Saturday + Sunday only: Monday to Friday can be picked as a weekly off", me.get("off_blocked_days") == ["sat", "sun"] and wo.get("allowed_days") == ["mon", "tue", "wed", "thu", "fri"],
       (me.get("off_blocked_days"), wo.get("allowed_days")))
    set_wo = lambda dow: post("/duty-roster/weekly-off", Mg, {"employee_id": "9011", "staff_id": "9011", "dow": dow})   # noqa: E731
    r1, r2, r3 = set_wo("sat"), set_wo("sun"), set_wo("fri")
    ok("a fixed weekly off on Saturday or Sunday is refused (422); Friday is saved",
       r1.status_code == 422 and r2.status_code == 422 and r3.status_code == 200 and r3.json()["weekly_off"]["dow"] == "fri" and "Sat" in detail(r1), (r1.status_code, r2.status_code, r3.status_code, detail(r3)[:120]))
    a = me["shifts"][0]["shift_id"]
    row = {d: a for d in WEEK}
    r = post("/duty-roster/rosters", Mg, {"employee_id": "9011", "branch": "HAMDAN", "date_from": WEEK[0], "days": 7, "entries": {"9011": {**row, FRI: "OFF"}}})
    d = r.json()
    rid = d.get("roster_id")
    ok("a roster with a weekly off on a Friday is saved — no blocked item", r.status_code == 200 and d["entries"]["9011"][FRI] == "OFF" and d["validation"]["errors"] == [] and list(d["entries"]) == ["9011"],
       (r.status_code, detail(r)[:300]))
    save = lambda e: put(f"/duty-roster/rosters/{rid}", Mg, {"employee_id": "9011", "entries": {"9011": e}})   # noqa: E731
    r1, r2, r3 = save({**row, SAT: "OFF"}), save({**row, SUN: "OFF"}), save({**row, FRI: "OFF", WEEK[3]: "OFF"})
    ok("…a weekly off on Saturday or Sunday still blocks the save (422, names the day); Thursday + Friday off saves",
       r1.status_code == 422 and "Saturdays are blocked" in detail(r1) and r2.status_code == 422 and "Sundays are blocked" in detail(r2) and r3.status_code == 200 and r3.json()["validation"]["errors"] == [],
       (r1.status_code, detail(r1)[:160], r2.status_code, r3.status_code))
    doc = get(f"/duty-roster/rosters/{rid}?employee_id=9011", Mg).json()
    sug = post(f"/duty-roster/rosters/{rid}/suggest", Mg, {"employee_id": "9011"}).json()
    offs = [(e, x) for e, days in (sug.get("entries") or {}).items() for x, c in days.items() if c == "OFF"]
    ok("the planner gets the lock days with the roster (Saturday, Sunday); 'Suggest a plan' never puts a weekly off on them",
       doc.get("off_blocked_days") == ["sat", "sun"] and not [o for o in offs if o[1] in (SAT, SUN)] and sug.get("validation", {}).get("errors") == [], (doc.get("off_blocked_days"), offs[:8]))
    R._TEST_SCOPE.set(True)
    v0 = await R.validate("HAMDAN", WEEK, {"9011": {**row, FRI: "OFF"}}, {"off_blocked_days": ["fri", "sat", "sun"]})
    v1 = await R.validate("HAMDAN", WEEK, {"9011": {**row, SAT: "OFF"}}, {"off_blocked_days": []})
    s = await R.get_settings()
    ok("the days stay a setting: the change to Saturday + Sunday ran once and is not repeated; if HR locks Friday again in Duty Roster → Settings, Friday is blocked again; with no lock day nothing is blocked",
       await R.open_friday_634() is False and s.get("off_blocked_days") == ["sat", "sun"] and s.get("friday_open_634") is True
       and [e["date"] for e in v0["errors"]] == [FRI] and "Fridays are blocked" in v0["errors"][0]["msg"] and v1["errors"] == [], (v0["errors"], v1["errors"]))
    return rid


# ───────────────────────── 7 · screens ─────────────────────────
async def txt(pg, tid):
    return await pg.locator(T(tid)).first.inner_text()


async def n_of(pg, sel):
    return await pg.locator(sel).count()


async def gone(pg, sel, ms=40000):
    for _ in range(ms // 500):
        if not await n_of(pg, sel):
            return True
        await pg.wait_for_timeout(500)
    return False


def fake_duty(can_swap):
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    mon = today - timedelta(days=today.weekday())
    days = []
    for i in range(14):
        d = mon + timedelta(days=i)
        off = d.weekday() == 4
        days.append({"date": d.isoformat(), "dow": d.strftime("%a"), "is_today": d == today, "code": "OFF" if off else "SH-AFTERNOON", "label": "OFF" if off else "Afternoon",
                     "slots": None if off else [{"start": "14:00", "end": "23:00"}], "shift_name": "Weekly off" if off else "AFTERNOON SHIFT", "branch": "AL QUOZ", "published": True, "change_pending": False})
    return {"employee_id": "9013", "name": "QA-STAFF (TEST)", "branch": "AL QUOZ", "from": days[0]["date"], "to": days[-1]["date"], "days": days, "has_roster": True, "can_swap": can_swap}


async def staff_screens(b, errs, Ad, p0):
    ctx, pg = await u.app(b, "9013", errs)
    await pg.wait_for_timeout(4000)
    ok("app · an employee's Home has the My Duty tile", await n_of(pg, T("module-my-duty")) >= 1)
    await pg.goto(BASE + "/attendance", wait_until="domcontentloaded")
    await pg.locator(T("my-roster-btn")).first.wait_for(state="visible", timeout=120000)
    await pg.goto(BASE + "/attendance/my-roster", wait_until="domcontentloaded")
    await pg.locator(T("no-roster")).first.wait_for(state="visible", timeout=120000)
    ok("…Attendance has the My Duty button and the screen opens (no roster published for this person yet — it says so, it is not locked)", not await n_of(pg, T("duty-denied")))
    state = {"swap": True}

    async def duty(route):
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(fake_duty(state["swap"])))
    await ctx.route("**/api/duty-roster/my-duty**", duty)
    await pg.reload(wait_until="domcontentloaded")
    await pg.locator(T("duty-swap-hint")).first.wait_for(state="visible", timeout=120000)
    hint = await txt(pg, "duty-swap-hint")
    ok("with a published roster the screen explains how to swap and every coming duty has a Swap button", "Tap Swap next to a duty" in hint and await n_of(pg, "[data-testid^='duty-swap-20']") >= 5, hint)
    await pg.screenshot(path=SS + "my_duty.jpg", quality=40, type="jpeg")
    state["swap"] = False
    await pg.reload(wait_until="domcontentloaded")
    await pg.locator(T("duty-swap-off")).first.wait_for(state="visible", timeout=120000)
    ok("…with 'Swap duty' unticked it says 'Duty swaps are switched off for you' and the Swap buttons are gone",
       "Duty swaps are switched off for you" in await txt(pg, "duty-swap-off") and not await n_of(pg, "[data-testid^='duty-swap-20']") and await n_of(pg, "[data-testid^='duty-day-']") == 14)
    await ctx.unroute("**/api/duty-roster/my-duty**")
    tick(Ad, "9013", {**p0, "my_duty": []})
    await pg.reload(wait_until="domcontentloaded")
    await pg.locator(T("duty-denied")).first.wait_for(state="visible", timeout=120000)
    denied = await txt(pg, "duty-denied")
    await pg.goto(BASE + "/attendance", wait_until="domcontentloaded")
    await pg.locator(T("request-leave-btn") if await n_of(pg, T("request-leave-btn")) else "text=Request Leave").first.wait_for(state="visible", timeout=120000)
    hub_gone = await gone(pg, T("my-roster-btn"))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    ok("My Duty unticked for the person: the screen says it is switched off, the Attendance button and the Home tile are gone",
       "My Duty is switched off" in denied and hub_gone and await gone(pg, T("module-my-duty")) and not await n_of(pg, T("home-duty-card")), denied)
    tick(Ad, "9013", p0)

    # request leave: the certificate is asked for on the form
    await pg.goto(BASE + "/attendance/request-leave", wait_until="domcontentloaded")
    await pg.locator(T("leave-type-doc-sick")).first.wait_for(state="visible", timeout=120000)
    ok("request form · the leave types say what they need: sick — medical certificate, annual — ticket; emergency and unpaid nothing",
       await txt(pg, "leave-type-doc-sick") == "Medical certificate needed" and await txt(pg, "leave-type-doc-annual") == "Ticket or travel document needed"
       and not await n_of(pg, T("leave-type-doc-emergency")) and not await n_of(pg, T("leave-type-doc-unpaid")))
    await pg.locator(T("leave-type-annual")).first.click()
    await pg.locator(T("leave-docs-title")).first.wait_for(state="visible", timeout=30000)
    t_annual = await txt(pg, "leave-docs-title")
    await pg.locator(T("leave-type-sick")).first.click()
    await pg.wait_for_timeout(400)
    ok("…picking a type shows its upload block: 'Ticket or travel document (required)' / 'Medical certificate (required)' with a red 'cannot be sent without it'",
       t_annual == "Ticket or travel document (required)" and await txt(pg, "leave-docs-title") == "Medical certificate (required)"
       and "Medical certificate is required — the request cannot be sent without it." in await txt(pg, "leave-docs-missing") and await pg.locator(T("leave-docs-add")).first.is_visible(), t_annual)
    await pg.locator(T("start-date-input")).first.fill("07/04/2031")
    await pg.locator(T("end-date-input")).first.fill("08/04/2031")
    await pg.locator(T("reason-input")).first.fill("QA634 fever (screen)")
    await pg.locator(T("submit-leave-btn")).first.click()
    await pg.locator("text=Please attach the medical certificate").first.wait_for(state="visible", timeout=30000)
    ok("…Submit without the certificate stops on the form ('Please attach the medical certificate — sick leave cannot be sent without it'); nothing is sent",
       not db.leave_requests.find_one({"employee_id": "9013", "start_date": "2031-04-07", "status": {"$ne": "cancelled"}}))
    await pg.screenshot(path=SS + "form_missing.jpg", quality=40, type="jpeg")
    async with pg.expect_file_chooser(timeout=60000) as fc:
        await pg.locator(T("leave-docs-add")).first.click()
    await (await fc.value).set_files({"name": "certificate.png", "mimeType": "image/png", "buffer": PNG})
    await pg.locator("[data-testid^='leave-docs-file-LF-']").first.wait_for(state="visible", timeout=120000)
    ok("…the photo is attached: it is listed with View and remove, the red note is gone, the button now reads 'Add another photo or PDF'",
       not await n_of(pg, T("leave-docs-missing")) and await n_of(pg, "[data-testid^='leave-docs-view-LF-']") == 1 and await n_of(pg, "[data-testid^='leave-docs-remove-LF-']") == 1
       and "certificate.png" in await pg.locator("[data-testid^='leave-docs-file-LF-']").first.inner_text() and "Add another photo or PDF" in await txt(pg, "leave-docs-add"))
    await pg.screenshot(path=SS + "form_attached.jpg", quality=40, type="jpeg")
    await pg.locator(T("submit-leave-btn")).first.click()
    await pg.locator(T("success-modal-ok-btn")).first.wait_for(state="visible", timeout=120000)
    lv = db.leave_requests.find_one({"employee_id": "9013", "start_date": "2031-04-07", "status": {"$ne": "cancelled"}}) or {}
    files = list(db.leave_files.find({"leave_id": lv.get("leave_id"), "removed_at": None}))
    ok("…and the request is sent with the certificate on it", lv.get("status") == "pending" and lv.get("leave_type") == "sick" and lv.get("approver_id") == "9011" and [f["name"] for f in files] == ["certificate.png"], lv.get("status"))
    lid, fid = lv.get("leave_id"), files[0]["file_id"] if files else ""

    db.leave_requests.replace_one({"leave_id": UIOLD}, leave_doc(UIOLD, "2031-04-14"), upsert=True)
    await pg.goto(BASE + "/attendance/my-leaves", wait_until="domcontentloaded")
    await pg.locator(T(f"leave-docs-{lid}-file-{fid}")).first.wait_for(state="visible", timeout=120000)
    miss = await txt(pg, f"leave-docs-{UIOLD}-missing")
    ok("My Leaves · the request shows its certificate; an older request without one says 'Medical certificate missing — cannot be approved until you upload it' and has the upload button",
       await pg.locator(T(f"leave-docs-{lid}-view-{fid}")).first.is_visible() and "Medical certificate missing — this request cannot be approved until you upload it." in miss
       and await pg.locator(T(f"leave-docs-{UIOLD}-add")).first.is_visible(), miss)
    await pg.locator(T(f"leave-docs-{UIOLD}-missing")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "my_leaves.jpg", quality=40, type="jpeg")
    await ctx.close()
    return lid, fid


async def manager_screens(b, errs, lid, fid, rid):
    ctx, pg = await u.app(b, "9011", errs)
    await pg.goto(f"{BASE}/attendance/approve/{UIOLD}", wait_until="domcontentloaded")
    await pg.locator(T("approve-docs-missing")).first.wait_for(state="visible", timeout=120000)
    miss = await txt(pg, "approve-docs-missing")
    off = await pg.locator(T("approve-btn")).first.get_attribute("aria-disabled")
    ok("approver · a sick leave without a certificate: 'Medical certificate missing — cannot be approved until QA-STAFF uploads it', Approve is switched off, Reject stays",
       "Medical certificate missing — this request cannot be approved until QA-STAFF uploads it." in miss and off == "true" and await pg.locator(T("reject-btn")).first.get_attribute("aria-disabled") != "true"
       and await txt(pg, "leave-documents-title") == "Medical certificate" and not await n_of(pg, T("approve-docs-add")), (miss, off))
    await pg.screenshot(path=SS + "approve_missing.jpg", quality=40, type="jpeg")
    await pg.goto(f"{BASE}/attendance/approve/{lid}", wait_until="domcontentloaded")
    await pg.locator(T(f"approve-docs-view-{fid}")).first.wait_for(state="visible", timeout=120000)
    async with ctx.expect_page(timeout=60000) as pop:
        await pg.locator(T(f"approve-docs-view-{fid}")).first.click()
    tab = await pop.value
    for _ in range(40):
        if "/leave/files/" in tab.url:
            break
        await pg.wait_for_timeout(250)
    url = tab.url
    await tab.close()
    ok("…with the certificate: the file is listed, View opens it in a new tab, Approve is on", f"/api/leave/files/{fid}" in url and "_tk=" in url
       and await pg.locator(T("approve-btn")).first.get_attribute("aria-disabled") != "true" and not await n_of(pg, T("approve-docs-missing")), url[:120])
    await pg.screenshot(path=SS + "approve_ready.jpg", quality=40, type="jpeg")
    await pg.locator(T("approve-btn")).first.click()
    for _ in range(60):
        if (db.leave_requests.find_one({"leave_id": lid}) or {}).get("status") == "approved":
            break
        await pg.wait_for_timeout(500)
    ok("…and Approve approves it", db.leave_requests.find_one({"leave_id": lid})["status"] == "approved" and db.leave_requests.find_one({"leave_id": UIOLD})["status"] == "pending")

    # the roster planner
    await pg.goto(f"{BASE}/duty-roster/{rid}", wait_until="domcontentloaded")
    await pg.locator(T(f"dr-day-{SAT}")).first.wait_for(state="visible", timeout=120000)
    await pg.locator(T(f"dr-day-{SAT}")).first.click()
    await pg.locator(T("dr-plan-blocked")).first.wait_for(state="visible", timeout=30000)
    sat = await txt(pg, "dr-plan-blocked")
    await pg.locator(T("dr-cell-9011")).first.click()
    await pg.locator(T("code-pick-OFF")).first.wait_for(state="visible", timeout=30000)
    sat_off = await pg.locator(T("code-pick-OFF")).first.get_attribute("aria-disabled")
    await pg.locator(T("code-picker-close")).first.click()
    await pg.locator(T(f"dr-day-{SUN}")).first.click()
    await pg.wait_for_timeout(400)
    sun = await txt(pg, "dr-plan-blocked")
    await pg.locator(T(f"dr-day-{FRI}")).first.click()
    await pg.wait_for_timeout(400)
    fri_note = await n_of(pg, T("dr-plan-blocked"))
    await pg.locator(T("dr-cell-9011")).first.click()
    await pg.locator(T("code-pick-OFF")).first.wait_for(state="visible", timeout=30000)
    fri_off = await pg.locator(T("code-pick-OFF")).first.get_attribute("aria-disabled")
    await pg.screenshot(path=SS + "planner_friday.jpg", quality=40, type="jpeg")
    await pg.locator(T("code-picker-close")).first.click()
    ok("planner · Saturday and Sunday say 'No weekly off on Saturdays / Sundays' and Weekly off cannot be picked there; on Friday there is no such note and Weekly off can be picked",
       sat == "No weekly off on Saturdays." and sun == "No weekly off on Sundays." and sat_off == "true" and fri_note == 0 and fri_off != "true", (sat, sun, sat_off, fri_note, fri_off))
    await pg.goto(BASE + "/duty-roster", wait_until="domcontentloaded")
    await pg.locator(T("dr-new")).first.wait_for(state="visible", timeout=120000)
    await pg.locator(T("dr-new")).first.click()
    await pg.locator(T("dr-new-sheet")).first.wait_for(state="visible", timeout=30000)
    sheet = await txt(pg, "dr-new-sheet")
    ok("…the New roster sheet says 'Weekly off is not allowed on Saturday or Sunday' (Friday is no longer named)", "Weekly off is not allowed on Saturday or Sunday." in sheet and "Friday" not in sheet, sheet[-200:])
    await ctx.close()


async def portal_screens(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    await u.go(pg, "leave-accrual-rules", T("leave-doc-save"))
    val = {t: await pg.locator(T(f"leave-doc-need-{t}")).first.input_value() for t in ("annual", "sick", "emergency", "unpaid")}
    card = await pg.inner_text(T("leave-doc-rules"))
    ok("portal · Leave Accrual Rules has 'Documents needed for leave': annual + sick 'Before the request can be sent', emergency + unpaid 'Not needed'",
       val == {"annual": "send", "sick": "send", "emergency": "none", "unpaid": "none"} and "Documents needed for leave" in card and "Medical certificate" in card and "Ticket or travel document" in card, val)
    await pg.select_option(T("leave-doc-need-emergency"), "approve")
    await pg.click(T("leave-doc-save"))
    await pg.wait_for_function("() => (document.querySelector(\"[data-testid='leave-doc-msg']\") || {}).textContent.indexOf('Saved') === 0", timeout=60000)
    saved = (db.leave_settings.find_one({"_id": "documents"}) or {}).get("rules", {})
    await pg.screenshot(path=SS + "portal_rules.jpg", quality=40, type="jpeg")
    await pg.select_option(T("leave-doc-need-emergency"), "none")
    await pg.click(T("leave-doc-save"))
    await pg.wait_for_function("() => (document.querySelector(\"[data-testid='leave-doc-msg']\") || {}).textContent.indexOf('Saved') === 0", timeout=60000)
    back = (db.leave_settings.find_one({"_id": "documents"}) or {}).get("rules", {})
    ok("…HR changes a line and saves ('Saved — it applies to the next leave request'); changed back", saved.get("emergency") == "approve" and saved.get("sick") == "send"
       and back == {"annual": "send", "sick": "send", "emergency": "none", "unpaid": "none"}, (saved, back))
    await u.go(pg, "permission-center", T("perm-matrix"))
    await pg.locator(T("row-my_duty")).first.scroll_into_view_if_needed()
    row = await pg.inner_text(T("row-my_duty"))
    await pg.click(T("row-my_duty") + " td:first-child")   # ONLY the name cell opens the lines — the role cells of the row switch a whole role on / off
    await pg.wait_for_selector(T("subrow-my_duty-swap"), timeout=30000)
    sub = await pg.inner_text(T("subrow-my_duty-swap"))
    ticks = {r: (await pg.inner_text(T(f"sub-{r}-my_duty-swap"))).strip() for r in ("employee", "manager", "director", "hr")}
    views = {r: (await pg.inner_text(T(f"sub-{r}-my_duty-view"))).strip() for r in ("employee", "manager", "director", "hr")}
    await pg.locator(T("subrow-my_duty-swap")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_perms.jpg", quality=40, type="jpeg")
    ok("portal · the Permission Center lists 'My Duty' with the lines View and 'Swap duty', ticked for employee, manager, director and HR",
       "My Duty" in row and "Swap duty" in sub and set(ticks.values()) == {"✓"} and set(views.values()) == {"✓"}, (row[:60], sub[:60], ticks, views))
    await ctx.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    errs = []
    mgr0 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "manager_id": 1}).get("manager_id")
    rbac0 = {e: db.user_rbac_overrides.find_one({"employee_id": e}) for e in QA}
    rules0 = db.leave_settings.find_one({"_id": "documents"})
    from routes import leave_documents as LD0
    rules_before = await LD0.rules()
    wo0 = db.duty_roster_weekly_off.find_one({"employee_id": "9011"})
    real = lambda: (db.leave_requests.count_documents({"employee_id": {"$nin": QA}}), db.leave_files.count_documents({"employee_id": {"$nin": QA}}),   # noqa: E731
                    db.user_rbac_overrides.count_documents({"employee_id": {"$nin": QA}, "updated_at": {"$gte": START.isoformat()}}), db.duty_rosters.count_documents({"created_by": {"$nin": QA}}),
                    db.duty_roster_weekly_off.count_documents({"employee_id": {"$nin": QA}}), db.attendance.count_documents({"status": "on_leave", "employee_id": {"$nin": QA}}),
                    json.dumps([list(db[c].find({}, {"_id": 0}).sort("role", 1)) for c in ("rbac_permissions", "module_permissions")], default=str, sort_keys=True))
    real0 = real()
    await clean()
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
    try:
        Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
        rules_part(Ad, Mg, St)
        docs_part(Ad, Mg, Dr, St)
        await legacy_part(Ad, Mg, St)
        rule_switch_part(Ad, Mg, St)
        p0 = await duty_part(Ad, Mg, Dr, St)
        rid = await weekly_off_part(Mg)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                lid, fid = await staff_screens(b, errs, Ad, p0)
                await manager_screens(b, errs, lid, fid, rid)
                await portal_screens(b, errs)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:400])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        ids = qa_leave_ids()
        from routes import duty_roster as R
        from routes import leave_documents as LD
        told = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "$or": [{"reference_id": {"$in": ids}}, {"notification_type": "leave_document_added"}]})
        asked = [a.get("key") for a in db.approval_requests.find({"ref": {"$in": ids}}, {"key": 1}) if not str(a.get("key", "")).endswith("::9011")]
        await clean()
        db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": mgr0}})
        for e, doc in rbac0.items():   # the QA accounts' own ticks exactly as they were (the suite only ticks 9013, through the API)
            if doc:
                db.user_rbac_overrides.replace_one({"employee_id": e}, doc, upsert=True)
        if rules0:
            db.leave_settings.replace_one({"_id": "documents"}, rules0, upsert=True)
        if wo0:
            db.duty_roster_weekly_off.replace_one({"employee_id": "9011"}, wo0, upsert=True)
        else:   # the app's own HR action 'clear weekly off' (a copy goes to the roster trash)
            await R.clear_weekly_off("9011", employee_id="9001", reason="QA634 — test")
        rules_now = await LD.rules()
        ok("clean-up: the QA leave requests are cancelled (no 'on leave' day left), the QA roster is gone, 9013's manager, the QA ticks, 9011's weekly off and the document rule are as before; "
           "no real person was asked, told or changed",
           not db.leave_requests.count_documents({"employee_id": {"$in": QA}, "status": {"$in": ["pending", "approved"]}})
           and not db.attendance.count_documents({"employee_id": {"$in": QA}, "date": {"$gte": "2031-01-01"}, "status": "on_leave"})
           and not db.duty_sick_notes.count_documents({"employee_id": {"$in": QA}, "leave_id": {"$in": ids}, "status": {"$ne": "cancelled"}})
           and not db.duty_rosters.count_documents({"created_by": "9011", "date_from": WEEK[0]}) and db.users.find_one({"employee_id": "9013"})["manager_id"] == mgr0
           and {e: (db.user_rbac_overrides.find_one({"employee_id": e}) or {}).get("permissions") for e in QA} == {e: (d or {}).get("permissions") for e, d in rbac0.items()}
           and db.duty_roster_weekly_off.find_one({"employee_id": "9011"}) == wo0 and rules_now == rules_before
           and told == 0 and asked == [] and real() == real0, (told, asked, [a == b for a, b in zip(real(), real0)]))
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
