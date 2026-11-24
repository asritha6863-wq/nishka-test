"""pt.594b checks — employee upload branch check (stop on unknown, fold known spellings) + before/after gallery.
Temp employees 9594-9596 and QA ticket TKT-QA594-G1 are removed at the end."""
import asyncio
import base64
import io
import re
import sys

import httpx
import openpyxl

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
EMPS = ["9594", "9595", "9596"]
TID = "TKT-QA594-G1"
PNG1 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


def xlsx(rows, headers=("Employee ID", "Employee Name", "Branch", "Designation", "Department")):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(list(headers))
    for r in rows:
        ws.append(list(r))
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


async def clean():
    await db.users.delete_many({"employee_id": {"$in": EMPS}})
    for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens"):
        await db[col].delete_many({"ticket_id": TID})
    await db.notifications.delete_many({"reference_id": TID})


async def main():
    from routes.employee_import import apply_branch, branch_book, check_branches, known_branch
    await clean()
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PWD})
            A = {"Authorization": f"Bearer {r.json()['access_token']}"}
            r = await c.post(f"{BASE}/api/login", json={"employee_id": "9013", "password": PWD})
            S = {"Authorization": f"Bearer {r.json()['access_token']}"}
            # the preview blocks bulk uploads over HTTP (Safety Mode) → call the endpoint in-process, importer check stubbed
            import json as _json
            import routes.employee_import as EI
            from starlette.datastructures import UploadFile

            async def _ok(req):
                return {"employee_id": "9001"}
            EI.require_importer = _ok

            class R:
                status_code = 200

                def __init__(self, res):
                    if hasattr(res, "body"):
                        self.status_code, self._d = res.status_code, _json.loads(res.body)
                    else:
                        self._d = res
                    self.text = str(self._d)

                def json(self):
                    return self._d

            async def up(data):
                return R(await EI.import_employees_from_excel(None, UploadFile(file=io.BytesIO(data), filename="staff.xlsx"), mark_as_inactive=False, default_password="test123",
                                                              file_password=None, deactivate_missing=False, only_new=False))
            # 1 · unknown branch stops everything
            r = await up(xlsx([("9594", "QA594 TEMP ONE", "AL QUOZ", "SALES EXECUTIVE", "RETAIL SALES"), ("9595", "QA594 TEMP TWO", "QUOZZ MALL", "SALES EXECUTIVE", "RETAIL SALES")]))
            d = r.json()
            ok("unknown branch → 400", r.status_code == 400 and "nothing was saved" in d.get("detail", ""), (r.status_code, str(d)[:200]))
            p = (d.get("branch_problems") or [{}])[0]
            ok("problem lists the branch + row + employee", p.get("branch") == "QUOZZ MALL" and p.get("rows") == 1 and p["employees"][0]["employee_id"] == "9595" and p["employees"][0]["row"] == 2, p)
            ok("branch list returned", "AL QUOZ" in (d.get("branches") or []) and "HO" in d["branches"], d.get("branches"))
            ok("nothing saved", await db.users.count_documents({"employee_id": {"$in": EMPS}}) == 0)
            # 2 · known spellings fold, exact names pass
            r = await up(xlsx([("9594", "QA594 TEMP ONE", "Al Quoz", "SALES EXECUTIVE", "RETAIL SALES"), ("9595", "QA594 TEMP TWO", "HEAD OFFICE", "ACCOUNTANT", "FINANCE"),
                               ("9596", "QA594 TEMP THREE", "MEENABAZAR", "SALES EXECUTIVE", "RETAIL SALES")]))
            d = r.json()
            ok("known spellings import", r.status_code == 200 and d.get("created") == 3, (r.status_code, str(d)[:300]))
            got = {u["employee_id"]: u.get("branch_id") async for u in db.users.find({"employee_id": {"$in": EMPS}}, {"_id": 0, "employee_id": 1, "branch_id": 1})}
            ok("saved under the Branch-list names", got == {"9594": "AL QUOZ", "9595": "HO", "9596": "MEENA BAZAR"}, got)
            fold = {(x["from"], x["to"]) for x in d.get("branch_folded") or []}
            ok("folded spellings reported", ("HEAD OFFICE", "HO") in fold and ("MEENABAZAR", "MEENA BAZAR") in fold and not any(f == "AL QUOZ" for f, _ in fold), d.get("branch_folded"))
            # 3 · QUOZ alias (saved on AL QUOZ by the merge) is accepted
            r = await up(xlsx([("9594", "QA594 TEMP ONE", "QUOZ", "SALES EXECUTIVE", "RETAIL SALES")]))
            u = await db.users.find_one({"employee_id": "9594"}, {"_id": 0, "branch_id": 1})
            ok("alias QUOZ → AL QUOZ", r.status_code == 200 and u["branch_id"] == "AL QUOZ", (r.status_code, r.text[:200], u))
            # 4 · staff cannot import
            r = await c.post(f"{BASE}/api/employees/import-excel", files={"file": ("s.xlsx", xlsx([("9594", "X", "HO", "X", "X")]), "application/octet-stream")}, headers=S)
            ok("staff cannot import", r.status_code in (401, 403), r.status_code)
            # 5 · in-process rules
            book = await branch_book()
            ok("exact / alias / long-standing / spacing", [known_branch(x, book) for x in ("karama", "QUOZ", "AL KARAMA", "Mussafah", "SAFARI MALL-SHARJAH", "meena  bazar", "SAFARIMALL")]
               == ["KARAMA", "AL QUOZ", "KARAMA", "MUSAFFAH", "SAFARI MALL", "MEENA BAZAR", "SAFARI MALL"])
            ok("generic guesses refused", [known_branch(x, book) for x in ("AL QUOZZ", "DUBAI MALL", "SALES", "")] == [None, None, None, None])
            h = ["Employee ID", "Employee Name", "Branch"]
            _, _, ref = await check_branches([(h, [["9594", "QA594 TEMP ONE", "OLD STORE"]], True)])
            ok("resigned list with an old store is not stopped", ref is None)
            e = apply_branch({"employee_id": "9594", "branch_id": "OLD STORE"}, h, ["9594", "X", "OLD STORE"], book)
            ok("…and the old store is not written", "branch_id" not in e, e)
            hs = ["Employee ID", "Employee Name", "Section"]
            _, _, ref = await check_branches([(hs, [["9594", "QA594 TEMP ONE", "SALES"]], False)])
            e = apply_branch({"employee_id": "9594", "branch_id": "SALES"}, hs, ["9594", "X", "SALES"], book)
            ok("Section 'SALES' is never a branch and never stops", ref is None and "branch_id" not in e, e)
            # 6 · gallery
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            await db.tickets.insert_one({"ticket_id": TID, "title": "QA594 gallery", "description": "QA", "category": "it_hardware", "type_code": "ITH001", "type_name": "PRINTER ISSUE",
                                         "priority": "medium", "status": "in_progress", "is_test": True, "created_by": "9013", "created_by_name": "QA-STAFF (TEST)", "assigned_to": "9001",
                                         "assigned_to_name": "QA-ADMIN (TEST)", "routed_to_department": "IT", "store_id": "BARSHA", "store_name": "BARSHA", "created_at": now, "updated_at": now,
                                         "started_at": now, "attachments": []})
            ids = []
            for n in (1, 2):
                r = await c.post(f"{BASE}/api/tickets/{TID}/attachments/base64?uploaded_by=9001", json={"filename": f"p{n}.png", "content_type": "image/png", "base64_data": PNG1}, headers=A)
                ids.append(r.json()["attachment"]["attachment_id"])
            r = await c.post(f"{BASE}/api/tickets/{TID}/resolve?resolved_by=9001&resolution_notes=Fixed&before_photo={ids[0]}&after_photo={ids[1]}", headers=A)
            ok("gallery ticket finished", r.status_code == 200, r.text[:150])
            r = await c.get(f"{BASE}/api/ticket-desk/gallery?store=barsha", headers=A)
            d = r.json()
            it = next((x for x in d.get("items") or [] if x["ticket_id"] == TID), None)
            ok("gallery shows the fix with both photos", r.status_code == 200 and d["store"] == "BARSHA" and it and it["before"] == ids[0] and it["after"] == ids[1], str(d)[:300])
            ok("gallery stores list", any(x["store"] == "BARSHA" and x["count"] >= 1 for x in d.get("stores") or []), d.get("stores"))
            r = await c.get(f"{BASE}/api/tickets/{TID}/attachments/{ids[0]}", headers=A)
            ok("photo opens", r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"), r.status_code)
            r = await c.get(f"{BASE}/api/ticket-desk/gallery", headers=S)
            ok("staff cannot open the gallery", r.status_code == 403, r.status_code)
            import helpers.session_auth as SA
            from routes.ticket_desk import fix_gallery
            real = SA.current_actor
            SA.current_actor = lambda req: {"employee_id": "170", "role": "director", "name": "MAZZIN"}
            try:
                g = await fix_gallery(None, "BARSHA", 50)
            finally:
                SA.current_actor = real
            ok("real directors never see QA tickets", all(x["ticket_id"] != TID for x in g["items"]))
            ok("limit is capped", (await c.get(f"{BASE}/api/ticket-desk/gallery?limit=500", headers=A)).json()["limit"] == 50)
    finally:
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
