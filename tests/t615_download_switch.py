"""pt.615 / pt.616 — personal download switch in the Permission Center (off · attendance pages only · every screen).
QA accounts only: 9001 (admin) switches, 9013 (employee, download-locked by role) is the subject for the Monthly Attendance Sheet and
9011 (store manager, sees the Staff Attendance board of his store) for the Staff Attendance Excel. Nothing is deleted:
9013's attendance-sheet tick is $set for the run and $unset at the end, both switches end on 'off'. 165 is only LOOKED at (in-process)."""
import asyncio
import io
import os
import sys
from datetime import datetime

import requests
from dotenv import dotenv_values
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]
PWD = env["QA_ADMIN_PASSWORD"]
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
OK = []
SUBJECT, MONTH = "9013", datetime.utcnow().strftime("%Y-%m")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:500]}"), flush=True)


def login(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()


def switch(h, access, eid=SUBJECT):
    return requests.put(f"{BASE}/api/user-rbac/{eid}/download-access", headers=h, json={"access": access}, timeout=20)


def rbac(h, eid=SUBJECT):
    return requests.get(f"{BASE}/api/user-rbac/{eid}", headers=h, timeout=30).json()


def export(h):
    return requests.get(f"{BASE}/api/attendance-sheet/export", headers=h, params={"month": MONTH}, timeout=90)


def board(h, eid):
    return requests.get(f"{BASE}/api/attendance/board", headers=h, params={"employee_id": eid}, timeout=90)


def board_export(h, eid):
    return requests.get(f"{BASE}/api/attendance/board/export", headers=h, params={"employee_id": eid}, timeout=90)


def sheet_tick(acts):
    db.user_rbac_overrides.update_one({"employee_id": SUBJECT}, {"$set": {"permissions.attendance_sheet": acts}})


def unit():
    os.environ.setdefault("MONGO_URL", env["MONGO_URL"])
    os.environ.setdefault("DB_NAME", env["DB_NAME"])
    from fastapi.responses import Response
    from helpers import download_policy as DP
    from helpers import permissions as P
    emp = {"employee_id": "9990", "role": "employee", "department": "ADMINISTRATION"}
    check("rule: an employee in Administration gets no files", not P.can_download(emp) and P.download_access(emp) == "off" and not P.download_modules(emp))
    check("rule: 165 starts on the attendance sheet only", P.download_access({**emp, "employee_id": "165"}) == "attendance_sheet" and not P.can_download({**emp, "employee_id": "165"})
          and P.download_modules({**emp, "employee_id": "165"}) == {"attendance_sheet", "attendance_board"})
    check("rule: a stored 'off' wins over the start value for 165", P.download_access({**emp, "employee_id": "165", "download_access": "off"}) == "off")
    check("rule: 'all' gives downloads like the free roles", P.can_download({**emp, "download_access": "all"}) and not P.download_modules({**emp, "download_access": "all"}))
    check("rule: an unknown stored value counts as off", P.download_access({**emp, "download_access": "everything"}) == "off")
    check("rule: Jeby (114), HR and directors are unchanged", P.can_download({**emp, "employee_id": "114"}) and P.can_download({**emp, "department": "HUMAN RESOURCES"})
          and P.can_download({"employee_id": "9991", "role": "director"}) and P.role_downloads({**emp, "employee_id": "114"}) and not P.role_downloads({**emp, "download_access": "all"}))
    one = {**emp, "download_access": "attendance_sheet"}
    check("rule: Export follows View on the sheet only", P.export_rule(one, "attendance_sheet", ["view", "export"]) == ["view", "export"] and P.export_rule(one, "attendance_sheet", ["view"]) == ["view", "export"]
          and P.export_rule(one, "attendance_sheet", ["export"]) == [] and P.export_rule(one, "payroll_salary", ["view", "export"]) == ["view"] and P.export_rule(emp, "attendance_sheet", ["view", "export"]) == ["view"])

    def file(kind=XLSX):
        return Response(content=b"x", media_type=kind, headers={"Content-Disposition": 'attachment; filename="x.xlsx"'})

    async def guard(path, user):
        return await DP.guard(path, user, file())
    g = lambda path, user: asyncio.get_event_loop().run_until_complete(guard(path, user))  # noqa: E731
    check("guard: the sheet file passes for 'attendance pages only'", g("/api/attendance-sheet/export", one) is None)
    check("guard: the Staff Attendance Excel passes for 'attendance pages only'", g("/api/attendance/board/export", one) is None)
    check("guard: the Staff Attendance Excel is blocked while the switch is off", getattr(g("/api/attendance/board/export", emp), "status_code", 0) == 403)
    bushara = asyncio.get_event_loop().run_until_complete(DP.db.users.find_one({"employee_id": "165"}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "department": 1, "download_access": 1}))
    from routes.attendance_board import board_scope, can_excel
    sc = asyncio.get_event_loop().run_until_complete(board_scope("165"))
    check("Bushara (165): sees every store on Staff Attendance, the Excel passes the gate and the button is on; other files stay blocked",
          sc["allowed"] and sc["all"] and g("/api/attendance/board/export", bushara) is None and asyncio.get_event_loop().run_until_complete(can_excel("165")) is True
          and getattr(g("/api/employees/export", bushara), "status_code", 0) == 403 and not P.can_download(bushara), (sc, P.download_access(bushara)))
    check("guard: every other file stays blocked for 'attendance sheet only'", all(getattr(g(p, one), "status_code", 0) == 403 for p in
          ("/api/tickets/training/report.xlsx", "/api/payroll/salary-sheet/export", "/api/attendance-sheet/export/extra", "/api/employees/export", "/api/attendance/board/export/extra", "/api/attendance/report/export")))
    check("guard: the sheet file is blocked while the switch is off", getattr(g("/api/attendance-sheet/export", emp), "status_code", 0) == 403)
    check("guard: 'all' lets files through", g("/api/tickets/training/report.xlsx", {**emp, "download_access": "all"}) is None)


def main():
    admin, _ = login("9001")
    staff, me = login(SUBJECT)
    before = (db.user_rbac_overrides.find_one({"employee_id": SUBJECT}, {"_id": 0, "permissions.attendance_sheet": 1}) or {}).get("permissions", {}).get("attendance_sheet")
    assert before is None, f"9013 already has an attendance-sheet tick: {before}"
    assert db.user_rbac_overrides.count_documents({"employee_id": SUBJECT}) == 1
    try:
        unit()
        r = switch(admin, "off")
        check("admin can set the switch to off", r.status_code == 200 and r.json()["access"] == "off", (r.status_code, r.text[:200]))
        sheet_tick(["view"])
        d = rbac(admin)
        check("Permission Center data: locked by role, switch off, no Export on the sheet", d["download"] == {"by_role": False, "access": "off"} and d["can_download"] is False
              and d["effective_permissions"]["attendance_sheet"] == ["view"], (d.get("download"), d["effective_permissions"].get("attendance_sheet")))
        check("sign-in tells the app: no downloads", me.get("user", me).get("can_download") is False, me.get("user", me).get("can_download"))
        r = export(staff)
        check("switch off: the attendance sheet Excel is refused (403)", r.status_code == 403, (r.status_code, r.text[:200]))

        check("no sign-in → 401", requests.put(f"{BASE}/api/user-rbac/{SUBJECT}/download-access", json={"access": "all"}, timeout=20).status_code == 401)
        r = switch(staff, "all")
        check("an employee cannot switch downloads on for himself (403)", r.status_code == 403, (r.status_code, r.text[:200]))
        r = switch(login("9011")[0], "all")
        check("a manager cannot switch it either (403)", r.status_code == 403, (r.status_code, r.text[:200]))
        r = switch(admin, "everything")
        check("an unknown value → 400", r.status_code == 400, (r.status_code, r.text[:200]))
        r = switch(admin, "all", "QA-NOBODY")
        check("an unknown employee → 404", r.status_code == 404, (r.status_code, r.text[:200]))
        r = switch(admin, "all", "9012")
        check("someone whose role keeps downloads → 400 (nothing to switch)", r.status_code == 400 and "already on" in r.text, (r.status_code, r.text[:200]))
        check("…and the director's record is untouched", "download_access" not in (db.users.find_one({"employee_id": "9012"}, {"_id": 0, "download_access": 1}) or {}))
        check("after the refusals the switch is still off", rbac(admin)["download"]["access"] == "off" and export(staff).status_code == 403)

        r = switch(admin, "attendance_sheet")
        d = rbac(admin)
        check("admin sets 'Monthly Attendance Sheet only'", r.status_code == 200 and d["download"] == {"by_role": False, "access": "attendance_sheet"} and d["can_download"] is False
              and sorted(d["effective_permissions"]["attendance_sheet"]) == ["export", "view"], (r.status_code, d.get("download"), d["effective_permissions"].get("attendance_sheet")))
        check("…no other module gains Export", not [m for m, a in d["effective_permissions"].items() if m != "attendance_sheet" and isinstance(a, list) and "export" in a],
              [m for m, a in d["effective_permissions"].items() if m != "attendance_sheet" and isinstance(a, list) and "export" in a])
        r = export(staff)
        ok = r.status_code == 200 and XLSX in r.headers.get("content-type", "") and ".xlsx" in r.headers.get("content-disposition", "")
        if ok:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(r.content))
            ok = wb.active.title == "Attendance" and wb.active.max_row >= 1
        check("the employee now downloads the attendance sheet — a real Excel file", ok, (r.status_code, r.headers.get("content-type"), r.text[:200] if r.status_code != 200 else ""))
        pa = requests.get(f"{BASE}/api/users/{SUBJECT}/portal-access", headers=staff, params={"requester_id": SUBJECT}, timeout=30).json()
        check("the portal shows him the 'Download to Excel' button, other download buttons stay hidden", "export" in (pa.get("held_actions") or {}).get("attendance_sheet", [])
              and pa.get("can_download") is False and "export" not in (pa.get("held_actions") or {}).get("payroll_salary", []), (pa.get("held_actions"), pa.get("can_download")))
        r = requests.get(f"{BASE}/api/tickets/training/report.xlsx", headers=staff, timeout=30)
        check("another report file is still refused for him", r.status_code == 403, r.status_code)
        log = db.permission_audit_log.find_one({"action_type": "download_access_set", "target_id": SUBJECT}, sort=[("_id", -1)]) or {}
        check("the change is in the permission audit log with who did it", log.get("changed_by") == "9001" and "attendance_sheet" in str(log.get("details")), {k: log.get(k) for k in ("changed_by", "details")})

        sheet_tick([])
        r = export(staff)
        check("without View on the sheet the switch alone gives nothing (403)", r.status_code == 403 and rbac(admin)["effective_permissions"]["attendance_sheet"] == [], (r.status_code, r.text[:200]))
        sheet_tick(["view"])

        r = switch(admin, "all")
        d = rbac(admin)
        check("admin sets 'Every screen': downloads count as on, Export ticks are shown as saved", r.status_code == 200 and d["download"]["access"] == "all" and d["can_download"] is True
              and d["effective_permissions"]["attendance_sheet"] == ["view"], (d.get("download"), d.get("can_download"), d["effective_permissions"].get("attendance_sheet")))
        check("…on 'Every screen' the sheet follows its own Export tick (not ticked → 403)", export(staff).status_code == 403)
        sheet_tick(["view", "export"])
        check("…Export ticked → the file comes", export(staff).status_code == 200)
        check("…and a new sign-in tells the app that downloads are on", login(SUBJECT)[1].get("user", {}).get("can_download") is True)

        r = switch(admin, "off")
        check("back to off: refused again at once", r.status_code == 200 and export(staff).status_code == 403 and rbac(admin)["can_download"] is False)

        # ── pt.616 — the Staff Attendance board Excel (a store manager sees his store there; downloads are off for his role)
        mgr, _ = login("9011")
        switch(admin, "off", "9011")
        b = board(mgr, "9011")
        check("Staff Attendance: the store manager opens the board, the Excel is off for him", b.status_code == 200 and b.json().get("excel") is False, (b.status_code, b.text[:200]))
        r = board_export(mgr, "9011")
        check("…and the Staff Attendance Excel is refused (403, downloads off)", r.status_code == 403 and r.json().get("code") == "download_blocked", (r.status_code, r.text[:200]))
        r = switch(admin, "attendance_sheet", "9011")
        b = board(mgr, "9011")
        check("admin sets 'Attendance pages only' for him: the board now offers the Excel", r.status_code == 200 and b.status_code == 200 and b.json().get("excel") is True, (r.status_code, b.text[:200]))
        r = board_export(mgr, "9011")
        good = r.status_code == 200 and XLSX in r.headers.get("content-type", "") and "Staff-Attendance-" in r.headers.get("content-disposition", "")
        if good:
            from openpyxl import load_workbook
            ws = load_workbook(io.BytesIO(r.content)).active
            good = ws.title == "Attendance" and "Staff attendance" in str(ws["A1"].value)
        check("…and he downloads the Staff Attendance Excel — a real file", good, (r.status_code, r.headers.get("content-type"), r.text[:200] if r.status_code != 200 else ""))
        r = board_export(mgr, "9013")
        check("…never as somebody else", r.status_code in (401, 403), r.status_code)
        check("…the Monthly Attendance Sheet stays closed for him without View ticked there", export(mgr).status_code == 403)
        check("…and sign-in still says: no downloads in general", login("9011")[1].get("user", {}).get("can_download") is False)
        r = switch(admin, "off", "9011")
        check("back to off: the Staff Attendance Excel is refused again and the button goes", r.status_code == 200 and board_export(mgr, "9011").status_code == 403 and board(mgr, "9011").json().get("excel") is False)
        b = board(admin, "9001")
        check("an admin's board offers the Excel as before", b.status_code == 200 and b.json().get("excel") is True and board_export(admin, "9001").status_code == 200, (b.status_code, b.text[:120]))
    finally:
        switch(admin, "off")
        switch(admin, "off", "9011")
        db.user_rbac_overrides.update_one({"employee_id": SUBJECT}, {"$unset": {"permissions.attendance_sheet": ""}})
        left = db.user_rbac_overrides.find_one({"employee_id": SUBJECT}, {"_id": 0, "permissions.attendance_sheet": 1}) or {}
        u = db.users.find_one({"employee_id": SUBJECT}, {"_id": 0, "download_access": 1}) or {}
        check("clean: 9013 has no attendance-sheet tick and both QA switches are off", "attendance_sheet" not in (left.get("permissions") or {}) and u.get("download_access") == "off"
              and (db.users.find_one({"employee_id": "9011"}, {"_id": 0, "download_access": 1}) or {}).get("download_access") == "off", (left, u))
        check("clean: no real employee has a stored switch", db.users.count_documents({"download_access": {"$exists": True}, "is_test_account": {"$ne": True}}) == 0)
    print(f"\n{sum(OK)}/{len(OK)} passed", flush=True)
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    main()
