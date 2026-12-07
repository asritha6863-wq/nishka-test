"""pt.620 — Head Left Alert (a store's Director / Manager is marked as left → HR and 007 are told) · Reason List Editor (the ready
reasons of View As Staff are the admins' own list).
QA only. Fixtures (kept between runs, switched off at the end — nothing is deleted): staff records QA620H (named Director +
Manager of the QA store) and QA620S (heads nothing), Branch Management row 'QA620 STORE' (parked under another type when off).
A QA account's alert goes to the QA admin's bell only (9001) — no real person is switched off, alerted or messaged; the real-staff
wording is checked with every send faked. The ready reasons are put back as they were. Run:  python3 /app/tests/t620_head_left_reasons.py   (HTTP + in-process, ~2 min; one suite at a time)."""
import asyncio
import io
import sys
import time
import types
from datetime import datetime, timezone

import openpyxl
import requests

sys.path.insert(0, "/app/tests")
import t617_view_as_training_admin as t  # noqa: E402

db, env, BASE, OK = t.db, t.env, t.BASE, []
get, post, js, login = t.get, t.post, t.js, t.login
HEAD, STAFF, STORE = "QA620H", "QA620S", "QA620 STORE"
KEY = "view_as_reasons"
START = datetime.now(timezone.utc).isoformat()
STD = ["Staff complaint or issue reported", "Helping the person use the app", "Checking access and permissions", "Audit or compliance check", "Training or demonstration"]


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:600]}"), flush=True)


def put(path, h, body=None):
    return requests.put(BASE + path, headers=h, json=body or {}, timeout=60)


def save(h, items):
    return put("/view-as/reasons", h, {"reasons": items})


# ── Reason List Editor ────────────────────────────────────────────────
def reasons_tests(A, M, S):
    d = js(get("/view-as/reasons", A))
    check("list: the editor gets the ready reasons, the standard list and the limit", d.get("reasons") == d.get("standard") == STD and d.get("max") == 12 and d.get("is_standard") is True, d)
    check("list: only Super Admin / 007 — a manager, a member of staff and nobody signed in are refused",
          [get("/view-as/reasons", M).status_code, get("/view-as/reasons", S).status_code, requests.get(BASE + "/view-as/reasons", timeout=30).status_code] == [403, 403, 401])
    check("save: a manager and a member of staff are refused, nothing changes", save(M, ["QA620 not allowed"]).status_code == 403 and save(S, ["QA620 not allowed"]).status_code == 403
          and requests.put(BASE + "/view-as/reasons", json={"reasons": []}, timeout=30).status_code == 401 and js(get("/view-as/reasons", A))["reasons"] == STD)

    new = ["QA620 Staff complaint (reworded)", STD[1], STD[3], STD[4], "QA620 store visit follow-up"]   # 1 reworded · 1 removed · 1 added
    r = save(A, ["  QA620   Staff complaint (reworded) ", STD[1], "", STD[3], STD[4], "QA620 store visit follow-up", "   "])
    d = js(r)
    check("save: reword one, remove one, add one — kept in that order, tidied, blank rows dropped", r.status_code == 200 and d.get("reasons") == new and d.get("is_standard") is False, d)
    check("save: says who changed the list and when", d.get("changed_by") == "9001" and "QA-ADMIN" in (d.get("changed_by_name") or "") and (d.get("changed_at") or "")[:10] == datetime.now(timezone.utc).date().isoformat(), d)
    check("the View As page (portal + staff app) now offers the new list", js(get("/view-as/access", A)).get("reasons") == new)
    aud = db.audit_log.find_one({"action": "view_as_reasons_changed", "employee_id": "9001"}, {"_id": 0}, sort=[("timestamp", -1)]) or {}
    check("audit log: the change is written down with the old and the new list", "QA620 store visit follow-up" in aud.get("details", "") and STD[2] in aud.get("details", ""), aud)

    bad = [("a 2-letter reason", new + ["ok"], "3 to 80"), ("an 81-letter reason", new + ["x" * 81], "3 to 80"), ("the same reason twice (capitals ignored)", new + [STD[1].upper()], "twice"),
           ("13 reasons", [f"QA620 reason number {i}" for i in range(13)], "At most 12")]
    for label, items, word in bad:
        r = save(A, items)
        check(f"save: refused with {label}", r.status_code == 400 and word in js(r).get("detail", ""), js(r))
    check("…and a refused save leaves the list as it was", js(get("/view-as/reasons", A))["reasons"] == new)
    check("save: 12 reasons of 80 letters are fine", save(A, [("QA620 " + str(i) + " ").ljust(80, "x") for i in range(12)]).status_code == 200)
    save(A, new)

    # a view keeps the reason it was given, whatever happens to the list later
    v = js(post("/view-as/start", A, {"employee_id": "9013", "surface": "portal", "reason": new[4]}))
    check("a view starts with the added reason", bool(v.get("grant")), v)
    r = requests.put(BASE + "/view-as/reasons", headers={**A, "X-View-As": v["grant"]}, json={"reasons": STD}, timeout=60)
    check("the list cannot be changed in the middle of a view", r.status_code == 403 and "Exit view" in js(r).get("detail", "") and js(get("/view-as/reasons", A))["reasons"] == new, js(r))
    post("/view-as/stop", A, {"grant": v["grant"]})
    save(A, [new[0], "QA620 store visit (new wording)"])
    row = db.security_events.find_one({"id": v["vid"]}, {"_id": 0, "reason": 1}) or {}
    lst = next((x for x in js(get("/security/view-as", A)).get("views") or [] if x["id"] == v["vid"]), {})
    check("Security Log: the view keeps the reason it was given after the list is reworded", row.get("reason") == new[4] == lst.get("reason"), (row, lst.get("reason")))

    # the one-click token (a view, never a sign-in) cannot read or change the list
    k = js(post("/view-as/redeem", {}, {"code": js(post("/view-as/handoff", A, {"employee_id": "9013", "reason": "QA620 automatic test"})).get("code")}))
    T = {"Authorization": "Bearer " + (k.get("token") or "")}
    V = {**T, "X-View-As": k.get("grant") or ""}
    codes = [get("/view-as/reasons", T).status_code, save(T, ["QA620 MUST NOT SAVE"]).status_code, get("/view-as/reasons", V).status_code, save(V, ["QA620 MUST NOT SAVE"]).status_code]
    check("a one-click view can neither read nor change the list", bool(k.get("token")) and all(c in (401, 403) for c in codes) and "QA620 MUST NOT SAVE" not in js(get("/view-as/reasons", A))["reasons"], codes)
    post("/view-as/stop", V, {"grant": k.get("grant")})

    r = save(A, [])
    check("save: an empty list is allowed (everyone types their own reason)", r.status_code == 200 and js(r)["reasons"] == [] and js(get("/view-as/access", A))["reasons"] == [])
    r = post("/view-as/start", A, {"employee_id": "9013", "surface": "app"})
    check("…a view still needs a reason", r.status_code == 400 and "why you are viewing" in js(r).get("detail", ""), js(r))
    v = js(post("/view-as/start", A, {"employee_id": "9013", "surface": "app", "reason": "QA620 my own words"}))
    check("…and starts with the viewer's own words", bool(v.get("grant")) and (db.security_events.find_one({"id": v.get("vid")}, {"_id": 0, "reason": 1}) or {}).get("reason") == "QA620 my own words", v)
    post("/view-as/stop", A, {"grant": v.get("grant")})
    d = js(save(A, STD))
    check("save: the standard list can be put back", d.get("reasons") == STD and d.get("is_standard") is True, d)
    before = db.audit_log.count_documents({"action": "view_as_reasons_changed", "employee_id": "9001"})
    save(A, STD)
    check("save: saving the same list again writes nothing new", db.audit_log.count_documents({"action": "view_as_reasons_changed", "employee_id": "9001"}) == before)


# ── Head Left Alert ───────────────────────────────────────────────────
def fixtures(on):
    """The QA fixtures are kept between runs and only switched on / off — nothing is deleted. Off = both staff records inactive
    (without a 'switched off today' stamp, so the 5-a-day safety lock is not used up) and the store row parked under another
    type, where no branch list looks."""
    now = datetime.now(timezone.utc).isoformat()
    for eid, name, role in ((HEAD, "QA620 STORE HEAD (TEST)", "director"), (STAFF, "QA620 STAFF (TEST)", "employee")):
        db.users.update_one({"employee_id": eid, "is_test_account": True},
                            {"$set": {"name": name, "first_name": name.split(" (")[0], "last_name": "(TEST)", "role": role, "designation": "QA", "department": "QA", "branch_id": STORE,
                                      "is_active": bool(on), "status": "active" if on else "inactive", "exclude_from_targets": True, "notifications_opt_out": True},
                             "$unset": {"deactivated_at": "", "deactivated_reason": ""},
                             "$setOnInsert": {"created_at": now, "created_by": "t620_head_left_reasons"}}, upsert=True)
    db.masters.update_one({"item_id": "qa620-store"},
                          {"$set": {"master_type": "branch" if on else "qa_fixture", "value": STORE,
                                    "metadata": {"branch_id": STORE, "location": "QA", "manager_id": HEAD, "director_id": HEAD, "is_active": bool(on), "is_test": True}},
                           "$setOnInsert": {"created_at": datetime.now(timezone.utc)}}, upsert=True)


def alerts(eid=HEAD):
    """This run's alerts for the QA record (earlier runs' rows stay in the log)."""
    return list(db.head_left_alerts.find({"employee_id": eid, "at": {"$gte": START}}, {"_id": 0}).sort("at", 1))


def wait_alerts(n, eid=HEAD, secs=20):
    end = time.time() + secs
    while time.time() < end and len(alerts(eid)) < n:
        time.sleep(0.5)
    return alerts(eid)


def back_on(eid=HEAD):
    """Enable the QA record again (as the portal's Enable button does) so the next way of switching it off can be tried."""
    db.users.update_one({"employee_id": eid, "is_test_account": True}, {"$set": {"is_active": True, "status": "active"}, "$unset": {"deactivated_at": "", "deactivated_reason": ""}})


def http_tests(A, M):
    off_today = lambda: db.users.count_documents({"is_active": False, "employee_id": {"$in": [HEAD, STAFF]}})  # noqa: E731
    r = put(f"/employees/{HEAD}/full", M, {"is_active": False})
    check("a manager cannot switch a store head off", r.status_code == 403 and off_today() == 0, (r.status_code, js(r)))
    r = put(f"/employees/{STAFF}/full", A, {"is_active": False})
    time.sleep(4)
    check("somebody who heads no store is marked as left → nobody is alerted", r.status_code == 200 and off_today() == 1 and not alerts(STAFF) and not alerts(HEAD), (r.status_code, js(r), alerts(STAFF)))

    bells = db.notifications.count_documents({"notification_type": "store_head_left"})
    r = put(f"/employees/{HEAD}/full", A, {"is_active": False})
    got = wait_alerts(1)
    a = got[0] if got else {}
    check("employee edit: a store head is marked as left → one alert, at once", r.status_code == 200 and len(got) == 1, (r.status_code, js(r), got))
    check("alert: names the person, both posts, the store and who marked it", a.get("name") == "QA620 STORE HEAD (TEST)" and a.get("posts") == [{"slot": "Director", "store": STORE}, {"slot": "Manager", "store": STORE}]
          and a.get("by") == "9001" and "QA-ADMIN" in (a.get("by_name") or ""), a)
    check("alert for a QA account: the QA admin's bell only — no WhatsApp, no e-mail, no real person", a.get("qa") is True and [(x["employee_id"], x["inapp"], x["whatsapp"], x["email"]) for x in a.get("rows") or []] == [("9001", "sent", None, None)], a.get("rows"))
    n = db.notifications.find_one({"notification_type": "store_head_left", "recipient_employee_id": "9001", "reference_id": STORE}, {"_id": 0}, sort=[("created_at", -1)]) or {}
    msg = n.get("message") or ""
    check("bell: 'Store head has left — <store>' with what to do", n.get("title") == f"Store head has left — {STORE}" and "QA620 STORE HEAD (TEST) (QA620H)" in msg and f"Director of {STORE} and Manager of {STORE}" in msg
          and "was marked as left on" in msg and "by QA-ADMIN" in msg and f"Choose a new Director for {STORE} and a new Manager for {STORE} in the Admin Portal → Branch Management." in msg, n)
    check("bell: exactly one, and none for anybody else", db.notifications.count_documents({"notification_type": "store_head_left"}) == bells + 1
          and db.notifications.count_documents({"notification_type": "store_head_left", "recipient_employee_id": {"$ne": "9001"}}) == 0)
    hc = [(x["branch"], x["slot"], x["employee_id"], x["why"]) for x in js(get("/branches/head-check", A)).get("issues") or [] if x.get("branch") == STORE]
    check("Branch Management shows the same warning for the store", sorted(hc) == [(STORE, "Director", HEAD, "left"), (STORE, "Manager", HEAD, "left")], hc)
    r = put(f"/employees/{HEAD}/full", A, {"is_active": False, "designation": "QA"})
    time.sleep(4)
    check("saving a record that is already switched off does not alert again", r.status_code == 200 and len(alerts()) == 1, len(alerts()))


async def inproc_tests():
    from helpers import head_left, notifications
    from routes import email_service, employee_import, users, whatsapp_service
    real = (notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text)

    # who is told for real staff (looked up only — nothing is sent)
    ppl = await head_left.people(False)
    ids = {p["employee_id"] for p in ppl}
    want = {u["employee_id"] for u in db.users.find({"role": "hr", "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1})} | {"007"}
    check(f"real staff: the alert goes to HR and 007 ({', '.join(sorted(ids))})", ids == want and {"007", "110"} <= ids and not any(i.startswith("90") for i in ids), (ids, want))
    check("QA account: the alert goes to the QA admin only", [p["employee_id"] for p in await head_left.people(True)] == ["9001"])
    check("a store named for nobody / an unknown person → no posts", await head_left.posts_of("NOBODY-620") == [] and await head_left.posts_of(STAFF) == [])

    # the wording for several stores and both posts
    tx = head_left.texts({"employee_id": "777", "name": "SAMPLE HEAD"}, [{"slot": "Director", "store": "ALPHA"}, {"slot": "Director", "store": "BETA"}, {"slot": "Manager", "store": "GAMMA"}],
                         {"employee_id": "110", "name": "HR PERSON"})
    check("wording: several stores and both posts in one message", tx["title"] == "Store head has left — ALPHA, BETA and GAMMA" and "SAMPLE HEAD (777), named in Branch Management as Director of ALPHA and BETA and Manager of GAMMA, was marked as left on" in tx["message"]
          and "by HR PERSON. Choose a new Director for ALPHA and BETA and a new Manager for GAMMA in the Admin Portal → Branch Management." in tx["message"], tx["message"])
    check("wording: WhatsApp carries the link to Branch Management, the e-mail a button", tx["wa"].startswith("⚠ Store head has left") and "/api/portal?page=branches" in tx["wa"] and "Open Branch Management" in tx["html"]
          and tx["subject"] == "[Nishka One] Store head has left — ALPHA, BETA and GAMMA" and "Nishka One · Branch Management" in tx["html"])
    check("wording: no 'by' when nobody is named (an automatic change)", " by " not in head_left.texts({"employee_id": "777", "name": "SAMPLE HEAD"}, [{"slot": "Manager", "store": "ALPHA"}])["message"].split("UAE")[1])

    # a real member of staff (made up, in memory only): bell + WhatsApp + e-mail to HR and 007 — every send faked
    sent = {"bell": [], "wa": [], "mail": []}

    async def bell(**kw):
        sent["bell"].append(kw)
        return {}

    async def mail(to, subject, html, **kw):
        sent["mail"].append((to, subject))
        return {"success": True}

    async def wa(mobile, text, **kw):
        sent["wa"].append((mobile, text, kw.get("context") or {}))
        return {"success": True}
    counts = lambda: (db.notifications.count_documents({}), db.whatsapp_send_log.count_documents({}), db.head_left_alerts.count_documents({}))  # noqa: E731
    before = counts()
    notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text = bell, mail, wa
    try:
        rec = await head_left.tell({"employee_id": "777", "name": "SAMPLE HEAD"}, [{"slot": "Director", "store": "ALPHA"}], {"employee_id": "110", "name": "HR PERSON"})
    finally:
        notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text = real
    with_mobile, with_mail = {p["mobile"] for p in ppl if p.get("mobile")}, {p["email"] for p in ppl if p.get("email")}
    check("real staff: every one of HR and 007 gets the bell", sorted(b["recipient_employee_id"] for b in sent["bell"]) == sorted(ids) and all(b["notification_type"] == "store_head_left" and b["title"] == "Store head has left — ALPHA" for b in sent["bell"]), sent["bell"])
    check("real staff: WhatsApp to each mobile once, e-mail to each address once", {m for m, _, _ in sent["wa"]} == with_mobile and len(sent["wa"]) == len(with_mobile) and {x[0][0] for x in sent["mail"]} == with_mail and len(sent["mail"]) == len(with_mail)
          and all(c.get("kind") == "store_head_left" for _, _, c in sent["wa"]), (sent["wa"], sent["mail"]))
    check("real staff: the record says who was told and how", rec["qa"] is False and {r["employee_id"] for r in rec["rows"]} == ids and all(r["inapp"] == "sent" for r in rec["rows"])
          and any(r["whatsapp"] == "sent" for r in rec["rows"]) == bool(with_mobile), rec["rows"])
    check("…and that made-up check wrote and sent nothing", counts() == before, (before, counts()))

    # the portal's Disable button (DELETE — blocked over HTTP in the preview's Safety Mode → called in-process)
    req = types.SimpleNamespace(state=types.SimpleNamespace(auth_user={"employee_id": "9001", "role": "superadmin", "name": "QA-ADMIN (TEST)"}), headers={})
    back_on()
    await users.deactivate_user(HEAD, req)
    for _ in range(40):
        if len(alerts()) >= 2:
            break
        await asyncio.sleep(0.5)
    got = alerts()
    check("Disable button: a store head is switched off → HR and 007 are told", len(got) == 2 and got[-1]["by"] == "9001" and got[-1]["qa"] is True and [r["employee_id"] for r in got[-1]["rows"]] == ["9001"], got[-1:] )
    await users.deactivate_user(HEAD, req)
    await asyncio.sleep(3)
    check("Disable on a record that is already off does not alert again", len(alerts()) == 2)

    # Excel resigned list (bulk uploads are blocked over HTTP in the preview → called in-process, importer check stubbed as in t594b)
    from starlette.datastructures import UploadFile
    back_on()
    back_on(STAFF)

    async def importer(_req):
        return {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}
    keep = employee_import.require_importer
    employee_import.require_importer = importer
    wb = openpyxl.Workbook()
    wb.active.append(["Employee ID", "Employee Name", "Branch", "Designation", "Department"])
    wb.active.append([HEAD, "QA620 STORE HEAD (TEST)", STORE, "QA", "QA"])
    wb.active.append([STAFF, "QA620 STAFF (TEST)", STORE, "QA", "QA"])
    buf = io.BytesIO()
    wb.save(buf)
    try:
        res = await employee_import.import_employees_from_excel(None, UploadFile(file=io.BytesIO(buf.getvalue()), filename="resigned.xlsx"), mark_as_inactive=True, default_password="test123",
                                                                file_password=None, deactivate_missing=False, only_new=False)
    finally:
        employee_import.require_importer = keep
    for _ in range(40):
        if len(alerts()) >= 3:
            break
        await asyncio.sleep(0.5)
    await asyncio.sleep(2)
    off = {u["employee_id"] for u in db.users.find({"employee_id": {"$in": [HEAD, STAFF]}, "is_active": False}, {"_id": 0, "employee_id": 1})}
    got = alerts()
    check("Excel resigned list: both are switched off, only the store head is reported", off == {HEAD, STAFF} and len(got) == 3 and not alerts(STAFF) and got[-1]["by"] == "9001", (str(res)[:300], off, len(got)))
    check("no real person was alerted in any of this", db.head_left_alerts.count_documents({"qa": {"$ne": True}}) == 0
          and db.notifications.count_documents({"notification_type": "store_head_left", "recipient_employee_id": {"$ne": "9001"}}) == 0)


def main():
    orig = db.settings.find_one({"setting_type": KEY})
    locked = db.users.count_documents({"is_active": False, "deactivated_at": {"$gte": datetime.now(timezone.utc).date().isoformat()}})
    try:
        A, M, S = login("9001"), login("9011"), login("9013")
        if orig and orig.get("reasons") != STD:   # the checks start from the standard list; the owner's own list comes back at the end
            db.settings.update_one({"setting_type": KEY}, {"$unset": {"reasons": ""}})
        reasons_tests(A, M, S)
        fixtures(True)
        http_tests(A, M)
        asyncio.run(inproc_tests())
    finally:
        fixtures(False)
        if orig:
            db.settings.replace_one({"setting_type": KEY}, orig)
        else:   # there was no list of their own before → back to the standard list (the fields are cleared, nothing is deleted)
            db.settings.update_one({"setting_type": KEY}, {"$unset": {"reasons": "", "changed_by": "", "changed_by_name": "", "changed_at": ""}})
        left = db.security_events.update_many({"type": "view_as", "employee_id": "9001", "ended_at": None}, {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}}).modified_count
        now = db.users.count_documents({"is_active": False, "deactivated_at": {"$gte": datetime.now(timezone.utc).date().isoformat()}})
        same = ((db.settings.find_one({"setting_type": KEY}) or {}).get("reasons") or STD) == ((orig or {}).get("reasons") or STD)
        print(f"cleanup: QA620 records switched off {db.users.count_documents({'employee_id': {'$in': [HEAD, STAFF]}, 'is_active': False})}/2 · QA store in the branch list "
              f"{db.masters.count_documents({'master_type': 'branch', 'value': STORE})} · ready reasons {'as before' if same else 'CHANGED'} · QA views closed {left} · switched off today {locked} → {now}")
    print(f"\n{sum(OK)}/{len(OK)} passed")
    sys.exit(0 if all(OK) and OK else 1)


if __name__ == "__main__":
    main()
