"""pt.619 — View As: the reason (required) · the one-click hand-over from the portal to the staff app (single-use 60 s code →
view-only token) · Download Log as Excel for chosen months · Branch Management head check.
QA accounts only (9001 Super Admin views as 9013 / 9012; 9011 manager may not). Nothing is deleted; every view is closed at the end.
Run:  python3 /app/tests/t619_one_click_reason_export.py   (HTTP, ~60 s; one suite at a time)."""
import hashlib
import io
import sys
import time
from datetime import datetime, timedelta, timezone

import jwt
import requests
from openpyxl import load_workbook

sys.path.insert(0, "/app/tests")
import t617_view_as_training_admin as t  # noqa: E402

db, env, BASE, OK = t.db, t.env, t.BASE, []
get, post, js, login = t.get, t.post, t.js, t.login
WHY = "QA619 checking a staff complaint"


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:500]}"), flush=True)


def row(vid):
    return db.security_events.find_one({"id": vid}, {"_id": 0}) or {}


def listed(A, vid):
    return next((v for v in js(get("/security/view-as", A)).get("views") or [] if v["id"] == vid), {})


def reason_tests(A, M):
    acc = js(get("/view-as/access", A))
    check("access: gives the ready reasons to pick from", len(acc.get("reasons") or []) >= 4 and all(isinstance(r, str) and len(r) > 5 for r in acc["reasons"]), acc)
    for label, body in (("no reason", {}), ("an empty reason", {"reason": "   "}), ("a 2-letter reason", {"reason": "ok"})):
        r = post("/view-as/start", A, {"employee_id": "9013", "surface": "app", **body})
        check(f"start: refused with {label}", r.status_code == 400 and "why you are viewing" in js(r).get("detail", ""), js(r))
    before = db.security_events.count_documents({"type": "view_as", "employee_id": "9001"})
    post("/view-as/start", A, {"employee_id": "9013", "surface": "portal"})
    check("…and a refused start leaves no view behind", db.security_events.count_documents({"type": "view_as", "employee_id": "9001"}) == before)
    check("start: a manager is refused before the reason is even looked at", post("/view-as/start", M, {"employee_id": "9013", "reason": WHY}).status_code == 403)
    r = post("/view-as/start", A, {"employee_id": "9013", "surface": "portal", "reason": "  Staff   complaint or issue reported  "})
    d = js(r)
    check("start: with a ready reason", r.status_code == 200 and d.get("grant"), d)
    check("security log: the reason is kept with the view (tidied)", row(d["vid"]).get("reason") == "Staff complaint or issue reported", row(d["vid"]).get("reason"))
    v = listed(A, d["vid"])
    check("security log list: shows why, where and 'open'", v.get("reason") == "Staff complaint or issue reported" and v.get("state") == "open" and v.get("surface") == "portal" and not v.get("one_click"), v)
    post("/view-as/stop", A, {"grant": d["grant"]})
    long = "QA619 " + "x" * 400
    d = js(post("/view-as/start", A, {"employee_id": "9013", "reason": long}))
    check("start: own words are kept, cut at 200 letters", len(row(d["vid"]).get("reason") or "") == 200 and row(d["vid"])["reason"].startswith("QA619 x"))
    post("/view-as/stop", A, {"grant": d["grant"]})


def one_click_tests(A, M, S):
    hand = lambda h, eid="9013", why=WHY: post("/view-as/handoff", h, {"employee_id": eid, "reason": why})  # noqa: E731
    check("hand-over: refused for a manager / staff", hand(M).status_code == 403 and hand(S, "9011").status_code == 403)
    check("hand-over: refused without a reason", hand(A, why="").status_code == 400)
    check("hand-over: unknown person / real staff / yourself", hand(A, "NOBODY-619").status_code == 404 and hand(A, "165").status_code == 400 and hand(A, "9001").status_code == 400)
    r = hand(A)
    d = js(r)
    code, vid = d.get("code") or "", d.get("vid")
    check("hand-over: Super Admin gets a code that lives 60 seconds — and nothing else", r.status_code == 200 and len(code) >= 40 and d.get("seconds") == 60 and not ({"grant", "token", "user"} & set(d)), sorted(d))
    ev = row(vid)
    check("the code itself is never stored — only its hash", ev.get("handoff_hash") == hashlib.sha256(code.encode()).hexdigest() and code not in str(ev) and ev.get("one_click") is True and ev.get("reason") == WHY and ev.get("surface") == "app", {k: ev.get(k) for k in ("one_click", "reason", "surface")})
    v = listed(A, vid)
    check("security log list: 'not opened' until the staff app opens it; the hash never leaves the server", v.get("state") == "not_opened" and v.get("open") is False and "handoff_hash" not in v and v.get("one_click") is True, v)
    check("redeem: a wrong code is refused", requests.post(f"{BASE}/view-as/redeem", json={"code": code[:-2] + "zz"}, timeout=30).status_code == 400)
    r = requests.post(f"{BASE}/view-as/redeem", json={"code": code}, timeout=30)   # no sign-in at all
    k = js(r)
    check("redeem: without any sign-in the code opens the view as 9013", r.status_code == 200 and k.get("token") and k.get("grant") and k["user"]["employee_id"] == "9013" and k["by"]["employee_id"] == "9001" and k.get("vid") == vid, {x: k.get(x) for x in ("vid", "by", "detail")})
    check("redeem: the profile carries no password / session fields", not ({"password", "session_epoch", "_id"} & set(k.get("user") or {})))
    r2 = requests.post(f"{BASE}/view-as/redeem", json={"code": code}, timeout=30)
    check("redeem: the code works once only", r2.status_code == 400 and "already used" in js(r2).get("detail", ""), js(r2))
    ev = row(vid)
    check("…the hash is gone and the opening is written down", "handoff_hash" not in ev and ev.get("opened_at") and ev.get("ended_at") is None)
    claims = jwt.decode(k["token"], options={"verify_signature": False})
    exp = datetime.fromisoformat(ev["expires_at"]).timestamp()
    check("token: marked view-only for this one view, never longer than the view (60 min)", claims.get("vo") == vid and claims.get("sub") == "9001" and abs(claims["exp"] - exp) < 2 and claims["exp"] - time.time() <= 3600, claims)
    T = {"Authorization": "Bearer " + k["token"]}
    V = {**T, "X-View-As": k["grant"]}

    # the token alone is NOT a sign-in of the admin
    alone = [get("/users/9001", T), get("/training-admin/access", T), get("/security/view-as", T), get("/download-log", T), get("/user-rbac/9001", T)]
    check("token alone: no page opens as the admin himself", all(x.status_code == 403 and js(x).get("code") == "view_as_ended" for x in alone), [(x.status_code, js(x).get("code")) for x in alone])
    own = [get("/view-as/access", T), get("/view-as/people", T, q="QA"), post("/view-as/start", T, {"employee_id": "9012", "reason": WHY}), post("/view-as/handoff", T, {"employee_id": "9012", "reason": WHY}),
           post("/auth/logout", T), get("/view-as/people", V, q="QA"), post("/view-as/start", V, {"employee_id": "9012", "reason": WHY})]
    check("token: cannot search staff, start another view, hand over or sign the admin out", all(x.status_code == 403 and js(x).get("code") == "view_only" for x in own), [(x.status_code, js(x).get("code")) for x in own])
    check("token alone: no change either", requests.put(f"{BASE}/users/9001/display-name", headers=T, json={"display_name": "QA619 MUST NOT SAVE"}, timeout=30).status_code == 403
          and post("/auth/download-token", T, {"path_prefix": "/api/"}).status_code == 403)
    check("the admin's own sign-in is untouched", get("/users/9001", A).status_code == 200 and get("/training-admin/access", A).status_code == 200)

    # with the grant: exactly the person, view only
    me = get("/view-as/me", V)
    check("me: names the person being viewed", me.status_code == 200 and js(me)["user"]["employee_id"] == "9013" and js(me)["by"]["employee_id"] == "9001", js(me))
    check("viewing: reads answer as 9013", js(get("/users/9013", V)).get("employee_id") == "9013")
    rb, real = js(get("/user-rbac/9013", V)), js(get("/user-rbac/9013", S))
    check("viewing: same permissions as 9013 himself gets", rb.get("effective_permissions") == real.get("effective_permissions") and rb.get("can_download") == real.get("can_download"))
    check("viewing: admin pages are closed, as for 9013", all(get(p, V).status_code == 403 for p in ("/training-admin/access", "/security/view-as", "/download-log")))
    before = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1, "updated_at": 1})
    w = [requests.put(f"{BASE}/users/9013/display-name", headers=V, json={"display_name": "QA619 MUST NOT SAVE"}, timeout=30), post("/tickets", V, {"title": "QA619 must not exist", "description": "x"}),
         requests.patch(f"{BASE}/users/9013", headers=V, json={"name": "x"}, timeout=30)]
    check("view only: PUT / POST / PATCH are refused and nothing changed", all(x.status_code == 403 and js(x).get("code") == "view_only" for x in w)
          and db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1, "updated_at": 1}) == before and not db.tickets.find_one({"title": "QA619 must not exist"}), [(x.status_code, js(x)) for x in w])
    tk = post("/auth/download-token", V, {"path_prefix": "/api/"})
    dl = jwt.decode(js(tk).get("download_token") or "", options={"verify_signature": False}) if tk.status_code == 200 else {}
    check("download link from the view carries the view (answered as 9013)", (dl.get("va") or {}).get("sub") == "9013" and "vo" not in dl, dl)
    r = requests.get(f"{BASE}/attendance/board/export", params={"employee_id": "9013", "_tk": js(tk).get("download_token")}, timeout=90)
    check("…downloads are off for 9013, so the file is refused", r.status_code == 403, r.status_code)

    # the token cannot be stretched or re-used for another view
    other = js(post("/view-as/start", A, {"employee_id": "9012", "reason": WHY}))
    r = get("/users/9012", {**T, "X-View-As": other["grant"]})
    check("token: useless with the grant of another view", r.status_code == 403 and js(r).get("code") == "view_as_ended", js(r))
    r = get("/users/9013", {**A, "X-View-As": k["grant"]})
    check("grant: useless with the admin's own sign-in (tied to the one-click token)", r.status_code == 403 and js(r).get("code") == "view_as_ended", js(r))
    post("/view-as/stop", A, {"grant": other["grant"]})
    old = {**claims, "iat": int(time.time()) - 45 * 60, "jti": "qa619-old-view"}
    r = get("/users/9013", {"Authorization": "Bearer " + jwt.encode(old, env["JWT_SECRET"], algorithm="HS256"), "X-View-As": k["grant"]})
    plain = {x: claims[x] for x in ("sub", "ver", "iss", "exp")} | {"sid": "qa619-" + claims["sid"], "jti": "qa619-old-plain", "iat": old["iat"]}
    r_plain = get("/users/9001", {"Authorization": "Bearer " + jwt.encode(plain, env["JWT_SECRET"], algorithm="HS256")})
    check("token: never renewed (an ordinary sign-in of that age is)", r.status_code == 200 and not r.headers.get("x-refreshed-token") and bool(r_plain.headers.get("x-refreshed-token")),
          (r.status_code, bool(r.headers.get("x-refreshed-token")), r_plain.status_code, bool(r_plain.headers.get("x-refreshed-token"))))
    forged = jwt.encode({**claims, "vo": other["vid"]}, "not-the-secret", algorithm="HS256")
    check("token: a forged one is refused", get("/users/9013", {"Authorization": "Bearer " + forged, "X-View-As": k["grant"]}).status_code == 401)

    v = listed(A, vid)
    check("security log list: open now, one click, with the reason and the pages opened", v.get("state") == "open" and v.get("open") is True and v.get("one_click") is True and v.get("reason") == WHY and v.get("target_id") == "9013", v)
    r = post("/view-as/stop", T, {"grant": k["grant"]})
    check("Exit view from the tab ends the view", js(r).get("ended") is True, js(r))
    time.sleep(0.3)
    after = [get("/users/9013", V), get("/view-as/me", V)]
    check("after Exit the token and the grant are dead", all(x.status_code == 403 and js(x).get("code") == "view_as_ended" for x in after), [(x.status_code, js(x)) for x in after])
    v = listed(A, vid)
    check("security log list: ended, with the calls counted", v.get("state") == "ended" and (v.get("requests") or 0) >= 5 and v.get("minutes") is not None, v)

    # a code nobody opened in time
    d = js(hand(A, "9012"))
    db.security_events.update_one({"id": d["vid"], "type": "view_as", "employee_id": "9001"}, {"$set": {"handoff_until": (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()}})
    r = requests.post(f"{BASE}/view-as/redeem", json={"code": d["code"]}, timeout=30)
    check("redeem: refused after 60 seconds", r.status_code == 400 and "expired" in js(r).get("detail", ""), js(r))
    v = listed(A, d["vid"])
    check("security log list: that one stays 'not opened'", v.get("state") == "not_opened" and v.get("minutes") is None, v)
    d = js(hand(A, "9012"))
    post("/view-as/stop", A, {"grant": "x"})
    db.security_events.update_one({"id": d["vid"], "type": "view_as", "employee_id": "9001"}, {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}})
    check("redeem: refused once the view was ended", requests.post(f"{BASE}/view-as/redeem", json={"code": d["code"]}, timeout=30).status_code == 400)
    check("redeem: an empty code is refused", requests.post(f"{BASE}/view-as/redeem", json={"code": ""}, timeout=30).status_code == 400)


def export_tests(A, M):
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    month = now.strftime("%Y-%m")
    prev = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    url = "/download-log/export.xlsx"
    check("Excel: closed to a manager", get(url, M, start=month, end=month).status_code == 403)
    check("Excel: months must be YYYY-MM", get(url, A, start="2026", end=month).status_code == 422 and get(url, A, start="2026-13", end="2026-13").status_code == 400)
    check("Excel: 24 months at most", get(url, A, start="2020-01", end=month).status_code == 400)
    get("/attendance/board/export", A, employee_id="9001")   # one fresh attendance file in this month's log
    first = datetime(now.year, now.month, 1, tzinfo=timezone.utc) - timedelta(hours=4)
    want = db.download_log.count_documents({"qa": True, "at": {"$gte": first.isoformat()}})
    r = get(url, A, start=month, end=month)
    check("Excel: this month's log downloads as a file", r.status_code == 200 and "spreadsheetml" in r.headers.get("content-type", "") and f"Download_Log_{month}.xlsx" in r.headers.get("content-disposition", ""), (r.status_code, r.headers.get("content-disposition")))
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb["Downloads"]
    rows = list(ws.iter_rows(min_row=3, values_only=True))
    head = [c.value for c in ws[2]]
    check("Excel: three sheets — every file, per person, per file", wb.sheetnames == ["Downloads", "By person", "By file"], wb.sheetnames)
    check("Excel: who / which file / when / from where, one row per download", head[:4] == ["When (UAE)", "Name", "Employee ID", "Role"] and "While viewing as" in head and "File" in head and len(rows) == want and want >= 1, (head, len(rows), want))
    check("Excel: the title names the month and the number of files", now.strftime("%B %Y") in str(ws["A1"].value) and f"{want} file" in str(ws["A1"].value), ws["A1"].value)
    check("Excel: times are UAE dd/mm/yyyy hh:mm, oldest first", all(len(str(x[0])) == 16 and str(x[0])[2] == "/" for x in rows) and [datetime.strptime(x[0], "%d/%m/%Y %H:%M") for x in rows] == sorted(datetime.strptime(x[0], "%d/%m/%Y %H:%M") for x in rows))
    check("Excel: QA downloads only for a QA admin (real staff stay apart)", all(str(x[2]).startswith("90") for x in rows), {x[2] for x in rows})
    per = {x[1]: x[3] for x in wb["By person"].iter_rows(min_row=3, values_only=True)}
    check("Excel: 'By person' adds up to the same number", sum(per.values()) == want and sum(x[1] for x in wb["By file"].iter_rows(min_row=3, values_only=True)) == want, per)
    time.sleep(0.5)
    last = db.download_log.find_one({"kind": "download_log", "employee_id": "9001"}, {"_id": 0}, sort=[("at", -1)]) or {}
    check("taking the log out is written in the log too", last.get("file") == "Download Log (Excel)" and last.get("what") == now.strftime("%B %Y") and last.get("format") == "Excel" and last.get("filename") == f"Download_Log_{month}.xlsx", last)
    r = get(url, A, start=month, end=prev)   # the two months given the wrong way round
    wb = load_workbook(io.BytesIO(r.content))
    check("Excel: two months in one file (either order)", r.status_code == 200 and f"Download_Log_{prev}_to_{month}.xlsx" in r.headers.get("content-disposition", "") and " to " in str(wb["Downloads"]["A1"].value)
          and len(list(wb["Downloads"].iter_rows(min_row=3, values_only=True))) >= want + 1, r.headers.get("content-disposition"))
    lst = js(get("/download-log", A, days=1))
    check("Download Log page: lists the Excel of the log as a file of its own", "download_log" in lst.get("kinds", {}) and lst["by_kind"].get("download_log", 0) >= 2 and any(x["kind"] == "download_log" and " to " in x["what"] for x in lst["rows"]), lst.get("by_kind"))


def head_check_tests(A):
    d = js(get("/branches/head-check", A))
    users = {u["employee_id"]: u for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "status": 1})}
    want = []
    for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0}):
        meta = m.get("metadata") or {}
        for key, slot in (("director_id", "Director"), ("manager_id", "Manager")):
            eid = str(meta.get(key) or "").strip()
            u = users.get(eid)
            if eid and (not u or u.get("is_active") is False or (u.get("status") or "") == "inactive"):
                want.append((str(meta.get("branch_id") or m["value"]).upper(), slot, eid))
    got = [(x["branch_id"], x["slot"], x["employee_id"]) for x in d.get("issues") or []]
    check(f"head check: exactly the store heads who have left ({len(want)} now)", sorted(got) == sorted(want) and d.get("total") == len(want), (got, want))
    check("head check: every one names the store, the post, the person and why", all(x.get("branch") and x["slot"] in ("Director", "Manager") and x["why"] in ("left", "missing") for x in d.get("issues") or []))


def main():
    try:
        A, M, S = login("9001"), login("9011"), login("9013")
        reason_tests(A, M)
        one_click_tests(A, M, S)
        export_tests(A, M)
        head_check_tests(A)
    finally:
        left = db.security_events.update_many({"type": "view_as", "employee_id": "9001", "ended_at": None}, {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}}).modified_count
        print(f"cleanup: QA views closed {left} · real staff ever viewed {db.security_events.count_documents({'type': 'view_as', 'target_id': {'$not': {'$regex': '^90'}}})}")
    print(f"\n{sum(OK)}/{len(OK)} passed")
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    main()
