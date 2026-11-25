"""pt.601 checks — Travel settings locked (admins + Operations Head + named people) · Permission Center "Copy access from…".
QA data only: temp user QA601T (copied from Bimal 081), settings lists restored to their exact previous values; self-cleaning."""
import asyncio
import re
import sys

import httpx

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
T = "QA601T"
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def login(c, eid):
    return {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})).json()["access_token"]}


async def travel(c, A, M, S):
    r = await c.get(f"{BASE}/api/travel/settings", headers=A)
    before = r.json().get("people", {}).get("settings_access_ids", [])
    ok("admin opens Travel settings (can grant)", r.status_code == 200 and r.json()["can_edit"] and r.json()["can_grant"], r.status_code)
    for who, h in (("staff 9013", S), ("manager 9011", M)):
        r = await c.get(f"{BASE}/api/travel/settings", headers=h)
        ok(f"{who} cannot open Travel settings", r.status_code == 403, r.status_code)
    r = await c.get(f"{BASE}/api/travel/me", headers=S)
    ok("travel/me: settings cap off for staff", r.status_code == 200 and r.json()["caps"]["settings"] is False)
    r = await c.put(f"{BASE}/api/travel/settings", headers=A, json={"settings_access_ids": ["9013"]})
    ok("admin names 9013", r.status_code == 200, r.text[:150])
    r = await c.get(f"{BASE}/api/travel/settings", headers=S)
    d = r.json()
    ok("named person opens + edits, cannot grant", r.status_code == 200 and d["can_edit"] and not d["can_grant"], r.text[:150])
    ok("travel/me: settings cap on", (await c.get(f"{BASE}/api/travel/me", headers=S)).json()["caps"]["settings"] is True)
    r = await c.put(f"{BASE}/api/travel/settings", headers=S, json={"settings_access_ids": ["9013", "9011"]})
    ok("named person cannot add others", r.status_code == 403, r.status_code)
    r = await c.put(f"{BASE}/api/travel/settings", headers=S, json={"settings_access_ids": ["9013"], "desk_contact": d.get("desk_contact") or ""})
    ok("named person can save other settings", r.status_code == 200, r.text[:150])
    r = await c.put(f"{BASE}/api/travel/settings", headers=A, json={"settings_access_ids": ["NOPE999"]})
    ok("unknown ID refused", r.status_code == 400)
    await c.put(f"{BASE}/api/travel/settings", headers=A, json={"settings_access_ids": [p["employee_id"] for p in before]})
    ok("restored", (await c.get(f"{BASE}/api/travel/settings", headers=S)).status_code == 403)


async def copy(c, A, S):
    from routes.procurement import get_settings as ps
    from routes.travel import get_settings as ts
    tpl = await db.users.find_one({"employee_id": "9013"}, {"_id": 0})
    u = {**tpl, "employee_id": T, "name": "QA601 COPY TARGET", "portal_access": []}
    for k in ("mobile", "phone", "whatsapp_number", "email", "official_email", "personal_email"):
        u.pop(k, None)
    await db.users.insert_one(u)
    p0, t0 = await ps(), await ts()
    r = await c.get(f"{BASE}/api/permission-copy/preview?from_id=081&to_id={T}", headers=A)
    d = r.json()
    ids = [x["id"] for x in d.get("lists", [])]
    ok("preview: Bimal's lists + modules", r.status_code == 200 and "procurement:procurement_ids" in ids and "travel:accounts_ids" in ids and len(d["modules"]["keys"]) > 3, str(d)[:300])
    ok("preview: authority lists flagged", all(x["authority"] == (x["id"].split(":")[1] in ("budget_ids", "operations_ids", "finance_ids", "pay_approver_ids", "md_ids", "senior_signer_ids", "po_date_editor_ids", "operations_head_ids", "finance_head_ids")) for x in d["lists"]))
    r = await c.get(f"{BASE}/api/permission-copy/preview?from_id=9001&to_id={T}", headers=A)
    ok("cannot copy from an admin account", r.status_code == 400, r.status_code)
    r = await c.get(f"{BASE}/api/permission-copy/preview?from_id=081&to_id=081", headers=A)
    ok("cannot copy to the same person", r.status_code == 400)
    r = await c.get(f"{BASE}/api/permission-copy/preview?from_id=081&to_id={T}", headers=S)
    ok("staff cannot use it", r.status_code == 403, r.status_code)
    r = await c.post(f"{BASE}/api/permission-copy", headers=A, json={"from_id": "081", "to_id": T, "lists": ["procurement:procurement_ids", "travel:accounts_ids", "procurement:md_ids_fake"]})
    ok("copy applied", r.status_code == 200 and r.json()["ok"], r.text[:300])
    src = (await c.get(f"{BASE}/api/user-rbac/081", headers=A)).json()["effective_permissions"]
    dst = (await c.get(f"{BASE}/api/user-rbac/{T}", headers=A)).json()["effective_permissions"]
    nx = lambda v: sorted(a for a in (v or []) if a != 'export')   # export follows the person's own download rule (pt.576)
    diff = [(k, src.get(k), dst.get(k)) for k in set(src) | set(dst) if nx(src.get(k)) != nx(dst.get(k))]
    ok("modules identical to Bimal (export follows the download rule)", not diff, diff[:10])
    bim = await db.users.find_one({"employee_id": "081"}, {"_id": 0, "portal_access": 1})
    me = await db.users.find_one({"employee_id": T}, {"_id": 0, "portal_access": 1})
    ok("portal modules copied", (me.get("portal_access") or []) == (bim.get("portal_access") or []))
    p1, t1 = await ps(), await ts()
    ok("added to Procurement team + Travel Accounts only", T in p1["procurement_ids"] and T in t1["accounts_ids"] and T not in (p1.get("payer_ids") or []) and T not in (p1.get("md_ids") or []))
    from routes.procurement import scoped_actor
    _a, _s, caps = await scoped_actor(dict(await db.users.find_one({"employee_id": T}, {"_id": 0})))
    ok("target is in the Procurement team now", caps["procurement"])
    log = await db.permission_audit_log.find_one({"target_id": T, "action_type": "access_copied"}) if "permission_audit_log" in await db.list_collection_names() else True
    ok("audited", bool(log))
    # restore the two lists exactly
    await db.proc_settings.update_one({"key": "main"}, {"$set": {"procurement_ids": p0["procurement_ids"]}})
    await db.travel_settings.update_one({"key": "main"}, {"$set": {"accounts_ids": t0["accounts_ids"]}})
    p2, t2 = await ps(), await ts()
    ok("lists restored", p2["procurement_ids"] == p0["procurement_ids"] and t2["accounts_ids"] == t0["accounts_ids"])


async def clean():
    await db.users.delete_one({"employee_id": T})
    await db.user_rbac_overrides.delete_one({"employee_id": T})
    await db.proc_page_access.delete_one({"employee_id": T})


async def main():
    await clean()
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            A, M, S = await login(c, "9001"), await login(c, "9011"), await login(c, "9013")
            for part in (travel(c, A, M, S), copy(c, A, S)):
                try:
                    await part
                except Exception as e:  # noqa: BLE001
                    import traceback
                    traceback.print_exc()
                    ok("part crashed", False, repr(e))
    finally:
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
