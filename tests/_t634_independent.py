"""pt.634 independent verification — focused on user-facing flows + authorization holes.
Read-mostly: QA accounts 9001/9011/9012/9013 only; all leaves in 2031; nothing deleted.
Reuses helpers from ui617/t625/t634. Run: python3 /app/tests/_t634_independent.py
"""
import base64
import json
import sys
from datetime import datetime, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

BASE, db = u.BASE, u.db
API = BASE + "/api"
login = t5.login
PASS, FAIL = [], []
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def ok(label, cond, extra=""):
    (PASS if cond else FAIL).append(label + ("" if cond else f"  [{extra}]"))
    print(("PASS " if cond else "FAIL ") + label + ("" if cond else f"  [{extra}]"))


def get(p, h):
    return requests.get(API + p, headers=h, timeout=60)


def post(p, h, body=None, files=None):
    kw = {"headers": h, "timeout": 120}
    if files is not None:
        kw["files"] = files
    else:
        kw["json"] = body or {}
    return requests.post(API + p, **kw)


def put(p, h, body):
    return requests.put(API + p, headers=h, json=body, timeout=60)


def ask(h, eid, lt, a, b=None, ids=None, reason="QA634-indep"):
    return post("/leave/request", h, {"employee_id": eid, "leave_type": lt, "start_date": a,
                                       "end_date": b or a, "reason": reason, "attachment_ids": ids})


def main():
    Ad = login("9001")
    Mg = login("9011")
    Dr = login("9012")
    St = login("9013")

    # Save 9013's current manager_id to restore later
    doc = db.users.find_one({"employee_id": "9013"}) or {}
    orig_manager = doc.get("manager_id")

    # Save 9013's current override permissions (not touching them, but noting)
    orig_rbac = db.user_rbac_overrides.find_one({"employee_id": "9013"}) or {}

    try:
        # ---- 1. document-rules visibility ----
        r = get("/leave/document-rules", St)
        rules_body = r.json() if r.ok else {}
        rules = {x["leave_type"]: x["need"] for x in rules_body.get("rules", [])}
        ok("GET /leave/document-rules as 9013 returns rules",
           r.status_code == 200 and rules.get("annual") == "send" and rules.get("sick") == "send"
           and rules.get("emergency") == "none" and rules.get("unpaid") == "none",
           f"{r.status_code} {rules}")
        ok("9013 cannot edit rules (can_edit false)", rules_body.get("can_edit") is False,
           str(rules_body.get("can_edit")))

        r2 = get("/leave/document-rules", Ad)
        ok("9001 can_edit true", r2.json().get("can_edit") is True)

        # Edit refusals
        r3 = put("/leave/document-rules", St, {"rules": {"sick": "send"}})
        ok("PUT rules as 9013 → 403", r3.status_code == 403, str(r3.status_code))
        r4 = put("/leave/document-rules", Mg, {"rules": {"sick": "send"}})
        ok("PUT rules as 9011 → 403", r4.status_code == 403, str(r4.status_code))
        r5 = put("/leave/document-rules", Ad, {"rules": {"sick": "bogus"}})
        ok("PUT rules bad value as 9001 → 400", r5.status_code == 400, str(r5.status_code))

        # ---- 2. Request without attachment refused ----
        r6 = ask(St, "9013", "sick", "2031-04-21")
        ok("sick request without attachment → 400", r6.status_code == 400, str(r6.status_code))
        msg = r6.text.lower()
        ok("message mentions medical certificate",
           "medical" in msg or "certificate" in msg, r6.text[:200])

        r7 = ask(St, "9013", "annual", "2031-04-22")
        ok("annual request without attachment → 400", r7.status_code == 400, str(r7.status_code))
        msg7 = r7.text.lower()
        ok("message mentions ticket/travel",
           "ticket" in msg7 or "travel" in msg7, r7.text[:200])

        # ---- 3. Upload + submit ----
        r8 = requests.post(API + "/leave/files", headers=St,
                           files={"file": ("cert.png", PNG, "image/png")}, timeout=60)
        file_id = r8.json().get("file_id") if r8.ok else None
        ok("POST /leave/files PNG → file_id LF-*", r8.status_code == 200 and (file_id or "").startswith("LF-"),
           f"{r8.status_code} {r8.text[:120]}")

        # Bad file types
        rbad = requests.post(API + "/leave/files", headers=St,
                             files={"file": ("x.exe", b"MZ\x00", "application/x-msdownload")}, timeout=60)
        ok(".exe rejected 400", rbad.status_code == 400, str(rbad.status_code))
        rempty = requests.post(API + "/leave/files", headers=St,
                               files={"file": ("x.png", b"", "image/png")}, timeout=60)
        ok("empty file rejected 400", rempty.status_code == 400, str(rempty.status_code))

        # Submit sick leave with attachment
        created_leave_id = None
        if file_id:
            r9 = ask(St, "9013", "sick", "2031-04-23", ids=[file_id])
            ok("submit sick w/ attachment → 200", r9.status_code == 200,
               f"{r9.status_code} {r9.text[:200]}")
            if r9.ok:
                body = r9.json()
                created_leave_id = body.get("leave_id") or body.get("request_id") or body.get("id")
                atts = body.get("attachments") or []
                dm = body.get("document", {}).get("missing")
                ok("attachments has 1 file", len(atts) == 1, f"{atts}")
                ok("document.missing is false", dm is False, f"{dm}")

                # Reuse same file_id → 400
                r10 = ask(St, "9013", "sick", "2031-04-24", ids=[file_id])
                ok("re-use of same staged file_id → 400", r10.status_code == 400, str(r10.status_code))

        # Another person's staged file
        r11 = requests.post(API + "/leave/files", headers=Mg,
                            files={"file": ("x.png", PNG, "image/png")}, timeout=60)
        other_fid = r11.json().get("file_id") if r11.ok else None
        if other_fid:
            r12 = ask(St, "9013", "sick", "2031-04-25", ids=[other_fid])
            ok("another person's staged file for 9013 → 400", r12.status_code == 400, str(r12.status_code))

        # ---- 4. File visibility ----
        if file_id and created_leave_id:
            # Need approver 9011 to be the leave's approver. Temporarily set 9013.manager_id=9011
            db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
            # Owner
            r13 = get(f"/leave/files/{file_id}", St)
            ok("owner 9013 can GET file → 200", r13.status_code == 200, str(r13.status_code))
            # Non-approver director 9012
            r14 = get(f"/leave/files/{file_id}", Dr)
            ok("non-approver director 9012 → 404", r14.status_code == 404, str(r14.status_code))
            # HR/Admin 9001
            r15 = get(f"/leave/files/{file_id}", Ad)
            ok("admin 9001 can GET file → 200", r15.status_code == 200, str(r15.status_code))
            # Signed out
            r16 = requests.get(API + f"/leave/files/{file_id}", timeout=60)
            ok("signed out → 401", r16.status_code == 401, str(r16.status_code))
            # Approver 9011 (file must be on leave with approver 9011)
            r17 = get(f"/leave/files/{file_id}", Mg)
            ok("approver 9011 can GET file → 200", r17.status_code == 200, str(r17.status_code))

            # my-requests of another employee
            r18 = get("/leave/my-requests/9013", Dr)
            ok("GET /leave/my-requests/9013 as 9012 → 403", r18.status_code == 403, str(r18.status_code))

            # ---- 5. Max files + decided no-more / no-remove ----
            # upload 4 more then try a 6th
            extra_ids = []
            for i in range(4):
                rr = requests.post(API + f"/leave/files?leave_id={created_leave_id}", headers=St,
                                   files={"file": (f"c{i}.png", PNG, "image/png")}, timeout=60)
                if rr.ok:
                    extra_ids.append(rr.json().get("file_id"))
            r6th = requests.post(API + f"/leave/files?leave_id={created_leave_id}", headers=St,
                                 files={"file": ("c6.png", PNG, "image/png")}, timeout=60)
            ok("6th file on same request → 400", r6th.status_code == 400, str(r6th.status_code))

            # Approver cannot add or remove files
            rappadd = requests.post(API + f"/leave/files?leave_id={created_leave_id}", headers=Mg,
                                    files={"file": ("mg.png", PNG, "image/png")}, timeout=60)
            ok("approver 9011 cannot add file (404 or 403)",
               rappadd.status_code in (403, 404), str(rappadd.status_code))
            if extra_ids:
                rapprm = post(f"/leave/files/{extra_ids[0]}/remove", Mg)
                ok("approver 9011 cannot remove file",
                   rapprm.status_code in (403, 404), str(rapprm.status_code))

            # ---- 6. Approval gate: approve succeeds now ----
            rapp = post(f"/leave/{created_leave_id}/action", Mg, {"action": "approve"})
            ok("approve w/ certificate → 200", rapp.status_code == 200,
               f"{rapp.status_code} {rapp.text[:200]}")

            # After approval, files cannot be removed
            if file_id:
                rrm = post(f"/leave/files/{file_id}/remove", St)
                ok("remove file on decided (approved) request → 400",
                   rrm.status_code == 400, str(rrm.status_code))

            # ---- 7. Weekly off: read endpoints + 422 ----
            r19 = get("/duty-roster/me?employee_id=9011", Mg)
            blocked = (r19.json().get("off_blocked_days") if r19.ok else None) or []
            ok("off_blocked_days = ['sat','sun']", sorted(blocked) == ["sat", "sun"],
               f"{r19.status_code} {blocked}")

            r20 = get("/duty-roster/weekly-off?employee_id=9011&branch=HAMDAN", Mg)
            allowed = (r20.json().get("allowed_days") if r20.ok else None) or []
            ok("allowed_days = mon..fri", sorted(allowed) == sorted(["mon", "tue", "wed", "thu", "fri"]),
               f"{r20.status_code} {allowed}")

            for dow in ("sat", "sun"):
                rr = post("/duty-roster/weekly-off", Mg, {"employee_id": "9011", "staff_id": "9011", "dow": dow})
                ok(f"POST weekly-off {dow} → 422", rr.status_code == 422,
                   f"{rr.status_code} {rr.text[:120]}")

            # ---- 8. My Duty ----
            r21 = get("/modules-registry", Ad)
            mods = {m.get("key"): m for m in (r21.json().get("modules", []) if r21.ok else [])}
            md = mods.get("my_duty") or {}
            ok("modules-registry my_duty label='My Duty'", md.get("label") == "My Duty", str(md))
            ok("my_duty actions include view+swap",
               set(md.get("actions", [])) >= {"view", "swap"}, str(md.get("actions")))
            ok("my_duty default_roles ['all']",
               md.get("default_roles") == ["all"], str(md.get("default_roles")))

            for eid, h in (("9011", Mg), ("9012", Dr), ("9013", St)):
                rm = get(f"/my-modules/{eid}", h)
                body = rm.json() if rm.ok else {}
                mods_map = body.get("modules") or body
                v = mods_map.get("my_duty") if isinstance(mods_map, dict) else None
                ok(f"/my-modules/{eid} my_duty true",
                   v is True or v == "true" or (isinstance(v, dict) and v.get("view")),
                   f"{rm.status_code} {str(mods_map)[:150]}")

            rmd = get("/duty-roster/my-duty?employee_id=9013", St)
            mdb = rmd.json() if rmd.ok else {}
            ok("/duty-roster/my-duty as 9013 → 200 can_swap true",
               rmd.status_code == 200 and mdb.get("can_swap") is True,
               f"{rmd.status_code} {mdb}")

    finally:
        # Restore 9013 manager_id
        if orig_manager is None:
            db.users.update_one({"employee_id": "9013"}, {"$unset": {"manager_id": ""}})
        else:
            db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": orig_manager}})
        # Cancel any QA leave requests we created (cancel, don't delete)
        db.leave_requests.update_many(
            {"employee_id": "9013", "reason": {"$regex": "^QA634-indep"}, "status": {"$in": ["pending", "approved"]}},
            {"$set": {"status": "cancelled", "cancelled_at": datetime.now(timezone.utc)}},
        )
        # Confirm rbac override unchanged
        now_rbac = db.user_rbac_overrides.find_one({"employee_id": "9013"}) or {}
        ok("9013 override not changed",
           (now_rbac.get("permissions") or {}) == (orig_rbac.get("permissions") or {}),
           "rbac mutated")
        print(f"\n{len(PASS)} PASS, {len(FAIL)} FAIL")
        if FAIL:
            for f in FAIL:
                print("  -", f)


if __name__ == "__main__":
    main()
